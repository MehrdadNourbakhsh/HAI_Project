import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from detector import settings
from detector.index_repo import is_test_file, make_map
from run_agent import TOOLS, check_setup, summarize

DEFAULT_MODEL = settings.get("DETECTOR_MODEL")
MAX_TURNS = settings.get_int("DETECTOR_MAX_TURNS")

PROMPT = """You are an expert Python developer who traces how code works across large codebases. You are checking the Python project "{project}" to find every place that matters for a developer's question. You are not answering the question. Your job is coverage: find everything a complete and correct answer depends on.

A complete answer covers every case the question is about: all the ways the situation can arise, what happens in each one, and any errors, warnings or exceptions involved. It also includes anything a developer would be surprised to learn later, such as a case that is handled differently from the others. A correct answer describes what the code actually does, not what names or comments suggest.

Question: {question}

Below is a map of the project. Each file is followed by its functions, methods, classes and documentation sections, with their line numbers, signatures and, when they have one, the first line of their docstring.

{map}

Work like this:
1. From the map, list every code unit that could be part of a complete answer. Include all the alternatives (every function that does a similar job, every way of doing the thing the question is about), and code that is reached through another library.
2. Open each one and follow what it uses, and what uses it, inside the project, as far as the question needs.
3. Read the docstrings and documentation sections related to the question.
4. Check special cases, such as errors, warnings and edge cases.
5. Before finishing, go over the parts of the map you did not open, and make sure none of them could matter.

Return only JSON in this form, with one fact for each thing a complete answer needs:
{{"facts": [{{"reason": "what this fact contributes to the answer", "key_lines": [{{"file": "...", "start": 1, "end": 2}}], "code_units": [{{"file": "...", "start": 1}}]}}]}}

For each fact, give its key lines: the few lines in the code or documentation that state the fact itself. Then list the code units that show the fact, each identified by its file and the start line shown for it in the map, with the code unit that holds the fact itself first. List the code units that show the fact, not every similar one. For code that is not in the map, such as module-level constants, give "start" and "end" lines instead."""


def run_reference_agent(index, question, log_path, model=DEFAULT_MODEL, max_turns=MAX_TURNS):
    claude = shutil.which("claude")
    if not claude:
        sys.exit("Could not find the 'claude' command on PATH.")
    root = Path(index["root"])
    prompt = PROMPT.format(project=index["repo"], question=question, map=make_map(index))
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    with tempfile.TemporaryDirectory() as tmp:
        mcp_file = Path(tmp) / "mcp.json"
        mcp_file.write_text(json.dumps({"mcpServers": {}}))

        cmd = [claude, "-p", "--output-format", "stream-json", "--verbose",
               "--tools", ",".join(TOOLS), "--allowedTools", ",".join(TOOLS),
               "--strict-mcp-config", "--mcp-config", str(mcp_file),
               "--model", model, "--max-turns", str(max_turns)]
        proc = subprocess.run(cmd, input=prompt.encode("utf-8"), cwd=root, env=env, capture_output=True)
    log_path.write_bytes(proc.stdout)
    if proc.stderr.strip():
        log_path.with_suffix(".stderr.txt").write_bytes(proc.stderr)
    return summarize(log_path)


def relative(path, root):
    p = str(path).replace("\\", "/")
    r = str(root).replace("\\", "/").rstrip("/") + "/"
    if p.lower().startswith(r.lower()):
        p = p[len(r):]
    return p.lstrip("./")


def parse_points(text, root):
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        raise ValueError("no JSON object in the answer")

    def ref(item, need_end):
        start = int(item["start"])
        end = int(item["end"]) if item.get("end") else (start if need_end else None)
        return {"file": relative(item["file"], root), "start": start, "end": end}

    points = []
    data = json.loads(match.group(0))
    for item in data.get("facts", data.get("points", [])):
        points.append({"reason": str(item.get("reason", "")).strip(),
                       "key_lines": [ref(k, True) for k in item.get("key_lines", [])],
                       "refs": [ref(r, False) for r in item.get("code_units", item.get("pieces", []))]})
    return points


def file_size(root, path, sizes):
    if path not in sizes:
        try:
            sizes[path] = len((Path(root) / path).read_text(encoding="utf-8", errors="replace").splitlines())
        except OSError:
            sizes[path] = None
    return sizes[path]


def check_lines(root, ref, sizes, include_tests):
    size = file_size(root, ref["file"], sizes)
    if size is None:
        return "file does not exist"
    if is_test_file(ref["file"]) and not include_tests:
        return "test file"
    if ref["end"] is not None and (ref["start"] < 1 or ref["end"] > size or ref["end"] < ref["start"]):
        return f"lines outside the file, which has {size} lines"
    return None


def resolve_points(index, points, include_tests=False):
    by_file, sizes = {}, {}
    for p in index["pieces"]:
        by_file.setdefault(p["file"], []).append(p)
    kept, dropped = [], []
    for k, point in enumerate(points, 1):
        keys = []
        for key in point["key_lines"]:
            why = check_lines(index["root"], key, sizes, include_tests)
            if why:
                dropped.append({"ref": f"key lines {key['file']}:{key['start']}-{key['end']}", "why": why,
                                "reason": point["reason"]})
            else:
                keys.append(key)
        pieces = []
        for ref in point["refs"]:
            where = f"{ref['file']}:{ref['start']}" + (f"-{ref['end']}" if ref["end"] else "")
            why = check_lines(index["root"], ref, sizes, include_tests)
            if why:
                dropped.append({"ref": where, "why": why, "reason": point["reason"]})
                continue
            if ref["end"]:
                piece = {"id": where, "file": ref["file"], "name": f"lines {ref['start']}-{ref['end']}",
                         "kind": "lines", "start": ref["start"], "end": ref["end"]}
            else:
                near = [p for p in by_file.get(ref["file"], []) if p["start"] <= ref["start"] <= min(p["end"], p["start"] + 3)]
                if not near:
                    dropped.append({"ref": where, "why": "no piece in the map starts at this line",
                                    "reason": point["reason"]})
                    continue
                p = max(near, key=lambda p: p["start"])
                piece = {key: p[key] for key in ("id", "file", "name", "kind", "start", "end")}
            if piece["id"] not in [q["id"] for q in pieces]:
                pieces.append(piece)
        if not keys:
            dropped.append({"ref": f"point p{k}", "why": "no valid key lines", "reason": point["reason"]})
        elif pieces:
            kept.append({"id": f"p{k}", "reason": point["reason"], "key_lines": keys, "pieces": pieces})
    return kept, dropped


def reference_points(index, question, log_path, model=DEFAULT_MODEL, max_turns=MAX_TURNS, include_tests=False):
    s = run_reference_agent(index, question, log_path, model, max_turns)
    problems = check_setup(s, model, Path(index["root"]))
    try:
        points = parse_points(s["answer"], index["root"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        hint = " It used all its turns, try a larger --max-turns." if (s["num_turns"] or 0) >= max_turns else ""
        raise ValueError(f"Could not read the points ({e}).{hint} Its log is in {log_path}. "
                         f"It answered:\n{s['answer']}")
    points, dropped = resolve_points(index, points, include_tests)
    return s, points, dropped, problems
