import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from detector import settings

HERE = Path(__file__).resolve().parent
TOOLS = settings.get_list("AGENT_TOOLS")
WINDOW = settings.get_int("SEEN_WINDOW")
PATH_RE = re.compile(r"((?:[A-Za-z]:)?[\w./\\-]+\.(?:py|pyi|rst|md|txt|toml|cfg|ipynb|json|yml|yaml))")


def _rel(path, repo):
    p = str(path).replace("\\", "/")
    root = str(repo).replace("\\", "/").rstrip("/") + "/"
    if p.lower().startswith(root.lower()):
        p = p[len(root):]
    return p.lstrip("./")


READ_LINE_RE = re.compile(r"^\s*(\d+)(?:\t|\u2192)")
GREP_LINE_RE = re.compile(r"^((?:[A-Za-z]:)?[^:\n]+?\.\w+)[:-](\d+)[:-]")
GREP_NOFILE_RE = re.compile(r"^(\d+)[:-]")


def _ranges(nums):
    out, nums = [], sorted(set(nums))
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(f"{nums[i]}-{nums[j]}" if j > i else str(nums[i]))
        i = j + 1
    return out


def _result_text(c):
    r = c.get("content")
    if isinstance(r, str):
        return r
    return "\n".join(x.get("text", "") for x in (r or []) if isinstance(x, dict))


def summarize(log_path, repo=None, question=None):
    events = []
    for line in Path(log_path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    root = init.get("cwd") or repo or ""

    calls, pending = [], {}
    seen = {}
    listed = set()
    for e in events:
        content = (e.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for c in content:
            if c.get("type") == "tool_use":
                call = {"tool": c["name"], "input": c.get("input", {})}
                pending[c["id"]] = call
                calls.append(call)
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in pending:
                call = pending[c["tool_use_id"]]
                call["is_error"] = bool(c.get("is_error"))
                text = _result_text(c)
                if call["is_error"]:
                    continue
                if call["tool"] == "Read":
                    f = _rel(call["input"].get("file_path", ""), root)
                    nums = [int(m.group(1)) for l in text.splitlines() if (m := READ_LINE_RE.match(l))]
                    if not nums:
                        s0 = int(call["input"].get("offset", 1))
                        nums = list(range(s0, s0 + int(call["input"].get("limit", 2000))))
                    seen.setdefault(f, set()).update(nums)
                    call["lines"] = _ranges(nums)
                elif call["tool"] == "Grep":
                    shown = 0
                    target = call["input"].get("path", "")
                    single = _rel(target, root) if Path(target.replace("\\", "/")).suffix else None
                    for l in text.splitlines():
                        m = GREP_LINE_RE.match(l)
                        m1 = GREP_NOFILE_RE.match(l) if single else None
                        if m:
                            seen.setdefault(_rel(m.group(1), root), set()).add(int(m.group(2)))
                            shown += 1
                        elif m1:
                            seen.setdefault(single, set()).add(int(m1.group(1)))
                            shown += 1
                        else:
                            for p in PATH_RE.findall(l):
                                listed.add(_rel(p, root))
                    call["lines_shown"] = shown
                elif call["tool"] == "Glob":
                    for p in PATH_RE.findall(text):
                        listed.add(_rel(p, root))

    s = {
        "log": str(log_path),
        "claude_code_version": init.get("claude_code_version"),
        "model": init.get("model"),
        "cwd": init.get("cwd"),
        "tools": init.get("tools"),
        "mcp_servers": [x.get("name") for x in init.get("mcp_servers", [])],
        "permission_mode": init.get("permissionMode"),
        "tool_calls": calls,
        "lines_seen": {f: _ranges(v) for f, v in sorted(seen.items())},
        "files_listed_without_lines": sorted(listed - set(seen)),
        "answer": final.get("result"),
        "is_error": final.get("is_error"),
        "num_turns": final.get("num_turns"),
        "duration_ms": final.get("duration_ms"),
        "permission_denials": final.get("permission_denials"),
    }
    if question:
        s["exploration"] = exploration(question, seen, repo)
    return s


def _resolve(name, repo):
    return name.replace("\\", "/")


def parse_location(text, repo=None):
    head = text.split(" (")[0]
    parts = re.split(r",\s*|\s+and\s+(?=[\w./-]+\.\w+:)", head)
    out, cur = {}, None
    for part in parts:
        m = re.match(r"\s*([\w./-]+\.\w+):(.*)", part)
        if m:
            cur, rest = _resolve(m.group(1), repo), m.group(2)
        else:
            rest = part
        if cur is None:
            continue
        for seg in re.split(r"\s+and\s+", rest):
            m2 = re.match(r"\s*(\d+)(?:\s*(?:to|-)\s*(\d+))?", seg)
            if m2:
                a = int(m2.group(1))
                b = int(m2.group(2) or a)
                out.setdefault(cur, []).extend(range(a, b + 1))
    return out


def exploration(q, seen, repo=None):
    def check(lines_by_file):
        hits = []
        for f, lines in lines_by_file.items():
            got = seen.get(f, set())
            hits += [f"{f}:{n}" for n in lines if any(abs(n - g) <= WINDOW for g in got)]
        return hits

    rows = []
    for loc in q.get("required_locations", []):
        hits = check({loc["file"]: loc["lines"]})
        rows.append({"kind": "required", "location": f"{loc['file']} {loc['function']}",
                     "explored": bool(hits), "key_lines_seen": hits})
    for loc in q.get("related_not_required", []):
        by_file = parse_location(loc["location"], repo)
        if not by_file:
            continue
        hits = check(by_file)
        rows.append({"kind": "related", "location": loc["location"], "explored": bool(hits), "key_lines_seen": hits})
    return rows


def check_setup(s, model, repo):
    problems = []
    if s["model"] != model:
        problems.append(f"model is {s['model']!r}, expected {model!r}")
    if sorted(s["tools"] or []) != sorted(TOOLS):
        problems.append(f"tools are {s['tools']}, expected only {TOOLS}")
    if s["mcp_servers"]:
        problems.append(f"MCP servers loaded: {s['mcp_servers']}")
    if s["cwd"] and os.path.normcase(os.path.normpath(s["cwd"])) != os.path.normcase(os.path.normpath(str(repo))):
        problems.append(f"ran in {s['cwd']}, expected {repo}")
    if s["is_error"]:
        problems.append(f"run ended with an error: {s['answer']!r:.200}")
    return problems


def git_status(repo):
    out = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True)
    return set(out.stdout.splitlines())


def run_once(claude, prompt, model, repo, log_path, mcp_file):
    env = dict(os.environ, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    cmd = [claude, "-p", prompt,
           "--output-format", "stream-json", "--verbose",
           "--tools", ",".join(TOOLS), "--allowedTools", ",".join(TOOLS),
           "--strict-mcp-config", "--mcp-config", str(mcp_file),
           "--model", model]
    proc = subprocess.run(cmd, cwd=repo, env=env, capture_output=True)
    log_path.write_bytes(proc.stdout)
    if proc.stderr.strip():
        log_path.with_suffix(".stderr.txt").write_bytes(proc.stderr)
    return proc.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question")
    ap.add_argument("--model", default=settings.get("ANSWER_MODEL"))
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--start", type=int)
    ap.add_argument("--repo")
    ap.add_argument("--summarize", help="only write the summary for an existing log")
    args = ap.parse_args()

    if args.summarize:
        q = None
        if args.question:
            q = json.loads((HERE / "questions" / f"{args.question}.json").read_text(encoding="utf-8"))
        s = summarize(args.summarize, args.repo, q)
        out = Path(args.summarize).with_suffix(".summary.json")
        if out.exists():
            old = json.loads(out.read_text(encoding="utf-8"))
            s.update({k: old[k] for k in ("question", "run", "exit_code", "repo_changes") if k in old})
        out.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(s, indent=2, ensure_ascii=False))
        return

    if not (args.question and args.model):
        ap.error("--question is required")
    q = json.loads((HERE / "questions" / f"{args.question}.json").read_text(encoding="utf-8"))
    repo = Path(args.repo).resolve() if args.repo else settings.get_folder(f"{q['repo'].upper()}_REPO")
    out_dir = HERE / "runs" / "claude_code"
    out_dir.mkdir(parents=True, exist_ok=True)
    claude = shutil.which("claude")
    if not claude:
        sys.exit("Could not find the 'claude' command on PATH.")

    version = subprocess.run([claude, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"Claude Code {version}, model {args.model}, repo {repo}")
    print(f"Prompt: {q['prompt']}\n")

    start = args.start or 1 + max([int(m.group(1)) for p in out_dir.glob(f"{args.question}_run*.jsonl")
                                   if (m := re.search(r"_run(\d+)\.jsonl$", p.name))] or [0])
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"mcpServers": {}}, f)
        mcp_file = f.name

    try:
        for n in range(start, start + args.runs):
            log = out_dir / f"{args.question}_run{n:02d}.jsonl"
            before = git_status(repo)
            code = run_once(claude, q["prompt"], args.model, repo, log, mcp_file)
            changed = git_status(repo) ^ before
            s = summarize(log, repo, q)
            s.update({"question": args.question, "run": n, "exit_code": code, "repo_changes": sorted(changed)})
            log.with_suffix(".summary.json").write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")

            problems = check_setup(s, args.model, repo)
            if changed:
                problems.append(f"repository changed: {sorted(changed)}")
            req = [r for r in s["exploration"] if r["kind"] == "required"]
            missed = [r["location"] for r in s["exploration"] if not r["explored"]]
            print(f"run {n:02d}  turns {s['num_turns']}  "
                  f"required locations explored {sum(r['explored'] for r in req)}/{len(req)}  "
                  f"unexplored (panel) {len(missed)}")
            if problems:
                print("STOPPED. Setup problem in run", n)
                for p in problems:
                    print("  -", p)
                sys.exit(1)
    finally:
        os.unlink(mcp_file)


if __name__ == "__main__":
    main()
