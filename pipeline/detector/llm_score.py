import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from detector import settings

DEFAULT_MODEL = settings.get("DETECTOR_MODEL")
MAX_LINES = settings.get_int("MAX_LINES_PER_FACT")
MAX_PROMPT_CHARS = settings.get_int("MAX_PROMPT_CHARS")

PROMPT = """A developer asked this question about the Python project "{project}":

{question}

A complete answer covers every case the question is about: all the ways the situation can arise, what happens in each one, and any errors, warnings or exceptions involved. It also includes anything a developer would be surprised to learn later, such as a case that is handled differently from the others. A correct answer describes what the code actually does, not what names or comments suggest.

Below are {n} facts from the project's code and documentation. Each fact is a group of code units that belong together. For each fact, judge how much it helps answer the question completely and correctly.

2 = it contains information that a complete answer must include, including a case that is handled differently from the others or a setting that silently changes what happens
1 = it contains part of the answer, or a detail that makes the answer more accurate
0 = it does not help answer the question

Judge only from the code and text shown, not from names. For each fact, also write one short sentence that tells the developer what they will find there, so they can decide whether to open it.

{points}

Return only JSON in this form:
{{"scores": [{{"n": 1, "score": 0, "cue": "..."}}]}}"""


def ask_claude(prompt, model):
    claude = shutil.which("claude")
    if not claude:
        sys.exit("Could not find the 'claude' command on PATH.")
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    with tempfile.TemporaryDirectory() as empty:
        mcp_file = Path(empty) / "mcp.json"
        mcp_file.write_text(json.dumps({"mcpServers": {}}))


        cmd = [claude, "-p", "--output-format", "json", "--model", model, "--tools", "",
               "--strict-mcp-config", "--mcp-config", str(mcp_file)]
        proc = subprocess.run(cmd, input=prompt, cwd=empty, env=env, capture_output=True, text=True,
                              encoding="utf-8")
    if proc.returncode != 0:
        sys.exit(f"claude failed ({proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")
    return json.loads(proc.stdout)


def point_text(root, point, cache):
    parts, left = [], MAX_LINES
    for p in point["pieces"]:
        if left <= 0:
            parts.append(f"... ({len(point['pieces']) - len(parts)} more pieces not shown)")
            break
        if p["file"] not in cache:
            cache[p["file"]] = (root / p["file"]).read_text(encoding="utf-8", errors="replace").splitlines()
        lines = cache[p["file"]][p["start"] - 1:p["end"]]
        text = "\n".join(lines[:left])
        if len(lines) > left:
            text += f"\n... ({len(lines) - left} more lines)"
        left -= len(lines)
        parts.append(f"{p['file']} lines {p['start']}-{p['end']} ({p['name']})\n{text}")
    return "\n\n".join(parts)


def parse_scores(text, n):
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        raise ValueError("no JSON object in the answer")
    scores = {}
    for item in json.loads(match.group(0)).get("scores", []):
        k, s = int(item["n"]), int(item["score"])
        if 1 <= k <= n and 0 <= s <= 2:
            scores[k] = (s, str(item.get("cue", "")).strip())
    missing = [k for k in range(1, n + 1) if k not in scores]
    if missing:
        raise ValueError(f"no score for points {missing}")
    return scores


def score_points(index, question, points, model=DEFAULT_MODEL):
    root, cache = Path(index["root"]), {}
    texts = [point_text(root, pt, cache) for pt in points]
    batches, current, size = [], [], 0
    for pt, text in zip(points, texts):
        if current and size + len(text) > MAX_PROMPT_CHARS:
            batches.append(current)
            current, size = [], 0
        current.append((pt, text))
        size += len(text)
    if current:
        batches.append(current)

    used = set()
    for batch in batches:
        shown = "\n\n".join(f"### Fact {k}\n{text}" for k, (_, text) in enumerate(batch, 1))
        prompt = PROMPT.format(project=index["repo"], question=question, n=len(batch), points=shown)
        reply = ask_claude(prompt, model)
        used.update((reply.get("modelUsage") or {}).keys())
        try:
            scores = parse_scores(reply.get("result", ""), len(batch))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            sys.exit(f"Could not read the scores ({e}). The model answered:\n{reply.get('result')}")
        for k, (pt, _) in enumerate(batch, 1):
            pt["score"], pt["cue"] = scores[k]
            pt["lines"] = sum(p["end"] - p["start"] + 1 for p in pt["pieces"])
    points.sort(key=lambda pt: (-pt["score"], pt["lines"]))
    return points, sorted(used), len(batches)
