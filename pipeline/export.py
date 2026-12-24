import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from detector import settings
from render_rst import render_rst

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs" / "claude_code"
APP_DATA = HERE.parent / "app" / "public" / "data"
ANALYSIS = HERE.parent / "analysis"

REPOS = ("marshmallow", "peewee")

INTROS = {
    "marshmallow": "marshmallow is a Python library that checks the JSON your app receives and turns it into Python data, "
                   "and turns your Python objects into JSON you can send. You describe your data with a schema class. "
                   "Each field says what one key should hold, for example email = fields.Email(). load() checks "
                   "incoming data and returns Python data. If a field is wrong, it raises an error. dump() turns your "
                   "Python objects into data you can send as JSON.",
    "peewee": "Peewee is a small Python ORM. An ORM lets you work with database tables as Python classes. Each model "
              "class is a table, each instance is a row and each field is a column. Peewee works with SQLite, "
              "PostgreSQL and MySQL.",
}


SCENARIOS = {
    "marshmallow": {
        "first": "You want to build a social media app like Twitter, where people post short messages called tweets. "
                 "The backend is written in Python and uses marshmallow to check the JSON the mobile app sends and to "
                 "turn users and tweets back into JSON. You are new to marshmallow, so you ask the AI assistant before "
                 "you write any code.",
        "next": "Your app already stores users and their tweets with Peewee. Now you want to check the JSON the mobile "
                "app sends and turn users and tweets back into JSON, using marshmallow. You are new to marshmallow too, "
                "so you ask the AI assistant before you write any code.",
        "lead": "You want to do these things.",
        "items": [
            "Accept sign-up data from a newer version of the mobile app that sends keys your schema does not know yet.",
            "Return user profiles as JSON, where some older user objects do not have every attribute the schema lists.",
            "Check at sign-up that the password and its confirmation match, and still show useful errors when other "
            "fields are wrong.",
            "Return product prices as JSON without losing cents.",
        ],
    },
    "peewee": {
        "first": "You want to build a social media app like Twitter, where people post short messages called tweets. "
                 "The backend is written in Python and uses Peewee to store users and their tweets in a database. "
                 "You are new to Peewee, so you ask the AI assistant before you write any code.",
        "next": "Your app already checks and returns its JSON with marshmallow. Now you want to store users and their "
                "tweets in a database, using Peewee. You are new to Peewee too, so you ask the AI assistant before you "
                "write any code.",
        "lead": "You want to do these things.",
        "items": [
            "Import a list of new users from a CSV file, then email each user a link that contains their id.",
            "Let people edit their profile from two devices at the same time without losing changes.",
            "Add a nightly job that turns off accounts nobody has used for a year. The User model already has a "
            "pre_save handler that updates a last_modified time.",
            "Add a Delete account button that also removes the user's tweets.",
        ],
    },
}
DETECTOR_OUT = HERE / "detector" / "out"
PER_LABEL = settings.get_int("ANSWERS_PER_LABEL")
PANEL_SIZE = settings.get_int("PANEL_PLACES")
FORBIDDEN_KEYS = {"label", "why_chosen", "key_facts", "complete_if", "incomplete_if", "reason",
                  "required_locations", "other_facts_not_required", "missed_fact", "target"}


CITE_RE = re.compile(r"([\w.\-]+(?:[\\/][\w.\-]+)*\.(?:py|pyi|rst|md|txt|toml|cfg|ini|sql|pyx))"
                     r":(\d+)(?:\s*(?:-|–|to)\s*(\d+))?")


def git(repo, *args, data=None):
    return subprocess.run(["git", *args], cwd=repo, input=data, capture_output=True, check=True).stdout


def snapshot(repo_dir):
    paths = git(repo_dir, "ls-files", "-z").decode("utf-8").split("\0")
    paths = [p for p in paths if p]
    batch = git(repo_dir, "cat-file", "--batch", data="".join(f"HEAD:{p}\n" for p in paths).encode("utf-8"))
    files, skipped, pos = {}, {}, 0
    for p in paths:
        header_end = batch.index(b"\n", pos)
        header = batch[pos:header_end].decode()
        if header.endswith("missing"):
            skipped[p] = "missing in git"
            pos = header_end + 1
            continue
        size = int(header.split()[2])
        body = batch[header_end + 1: header_end + 1 + size]
        pos = header_end + 1 + size + 1
        if b"\0" in body:
            skipped[p] = "binary"
            continue
        try:
            files[p] = body.decode("utf-8")
        except UnicodeDecodeError:
            skipped[p] = "binary"
    return files, skipped


def final_answer_from_log(log_path):
    answer = None
    for line in log_path.read_bytes().decode("utf-8").splitlines():
        if line.startswith("{"):
            ev = json.loads(line)
            if ev.get("type") == "result":
                answer = ev.get("result")
    return answer


def resolve(path, files, preferred=()):
    path = path.replace("\\", "/").lstrip("./")
    if path in files:
        return path
    hits = [f for f in files if f.endswith("/" + path)]
    if len(hits) > 1:
        hits = [f for f in hits if f in preferred]
    return hits[0] if len(hits) == 1 else None


def parse_cites(text, files, preferred=()):
    cites, unresolved = [], []
    for m in CITE_RE.finditer(text):
        f = resolve(m.group(1), files, preferred)
        start = int(m.group(2))
        end = int(m.group(3)) if m.group(3) else start
        if f is None:
            unresolved.append(m.group(0))
            continue
        c = {"file": f, "start": start, "end": max(start, end)}
        if c not in cites:
            cites.append(c)
    return cites, unresolved


def n_lines(text):
    return len(text.splitlines())


def detector_panel(q, repo):
    short = q.rsplit("_", 1)[1]
    runs = sorted((int(m.group(1)), path) for path in (DETECTOR_OUT / repo).glob(f"{short}_r*.scores.json")
                  if (m := re.fullmatch(rf"{short}_r(\d+)\.scores\.json", path.name)))
    if not runs:
        return None, None
    n, path = runs[-1]
    points = json.loads(path.read_text(encoding="utf-8"))["points"]
    items = []
    for pt in points:
        if len(items) == PANEL_SIZE:
            break
        first = pt["pieces"][0]

        key = next((k for k in pt["key_lines"] if k["file"] == first["file"]
                    and first["start"] <= k["start"] <= first["end"]), pt["key_lines"][0])

        if any(it["file"] == key["file"] and key["start"] <= it["end"] + 2 and it["start"] <= key["end"] + 2
               for it in items):
            continue
        items.append({"name": first["name"], "file": key["file"], "start": key["start"], "end": key["end"],
                      "cue": pt["cue"]})
    return items, f"{short}_r{n}"


def main():
    problems, warnings = [], []
    selected = json.loads((RUNS / "selected.json").read_text(encoding="utf-8"))
    rows = {(r["question"], int(r["run"])): r for r in csv.DictReader(open(RUNS / "labels.csv", encoding="utf-8"))}


    snaps = {}
    for repo in REPOS:
        repo_dir = HERE / "repos" / repo
        files, skipped = snapshot(repo_dir)
        rendered = {p: html for p, text in files.items() if p.endswith(".rst") and (html := render_rst(text))}
        not_rendered = sorted(p for p in files if p.endswith(".rst") and p not in rendered)
        if not_rendered:
            warnings.append(f"{repo}: .rst files without a preview {not_rendered}")
        snaps[repo] = {"repo": repo, "intro": INTROS.get(repo, ""),
                       "scenario": SCENARIOS.get(repo), "files": files,
                       "skipped": skipped, "rendered": rendered}

    answers, key, balance = {}, [], Counter()
    for sel in selected:
        q, n = sel["question"], sel["run"]
        if q.split("_")[0] not in REPOS:
            continue
        question = json.loads((HERE / "questions" / f"{q}.json").read_text(encoding="utf-8"))
        repo = question["repo"]
        if repo not in REPOS:
            continue
        files = snaps[repo]["files"]

        summary = json.loads((RUNS / f"{q}_run{n:02d}.summary.json").read_text(encoding="utf-8"))
        answer = summary["answer"]
        if final_answer_from_log(RUNS / f"{q}_run{n:02d}.jsonl") != answer:
            problems.append(f"{q}: answer in the summary differs from the run log")

        searches = []
        for c in summary["tool_calls"]:
            pattern = c["input"].get("pattern", "") if c["tool"] in ("Grep", "Glob") else ""
            if pattern and pattern not in searches:
                searches.append(pattern)
        items, run_id = detector_panel(q, repo)
        if items is None:
            problems.append(f"{q}: no detector run found in {DETECTOR_OUT / repo}")
            items = []
        panel = {"searched_for": searches, "read": [{"file": f, "lines": r} for f, r in summary["lines_seen"].items()],
                 "not_explored": items}
        panel_source = f"detector {run_id}"

        label = rows[(q, n)]["label"]
        balance[(repo, label)] += 1

        cites, unresolved = parse_cites(answer, files, {r['file'] for r in panel['read']})
        for c in cites:
            if c["end"] > n_lines(files[c["file"]]):
                problems.append(f"{q}: citation {c['file']}:{c['start']}-{c['end']} is past the end of the file")
        if unresolved:
            warnings.append(f"{q}: citations not matched to a file and left unhighlighted {unresolved}")

        for part in ("read", "not_explored"):
            for it in panel[part]:
                if it["file"] not in files:
                    problems.append(f"{q}: panel file {it['file']} is not in the snapshot")
        for it in panel["not_explored"]:
            if it["file"] in files and it["end"] > n_lines(files[it["file"]]):
                problems.append(f"{q}: panel item {it['name']} is past the end of the file")

        answers[q] = {
            "id": q,
            "repo": repo,
            "prompt": question["prompt"],
            "terms": question.get("terms", []),
            "answer_markdown": answer,
            "cited_lines": cites,
            "panel": {"searched_for": panel["searched_for"], "read": panel["read"],
                      "not_explored": panel["not_explored"]},
        }
        key.append({
            "id": q, "repo": repo, "run": n, "label": label,
            "prompt": question["prompt"],
            "key_facts": question["key_facts"],
            "missed": rows[(q, n)]["reason"] if label == "incomplete" else "",
            "required_locations": [{"file": r["file"], "function": r["function"], "lines": r["lines"]}
                                   for r in question["required_locations"]],
            "required_explored": rows[(q, n)]["required_explored"],
            "panel_source": panel_source,
        })

    for repo in REPOS:
        for label in ("complete", "incomplete"):
            if balance[(repo, label)] != PER_LABEL:
                problems.append(f"{repo}: {balance[(repo, label)]} {label} answers, needs {PER_LABEL}")


    def keys_in(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from keys_in(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from keys_in(v)

    for q, a in answers.items():
        bad = FORBIDDEN_KEYS & set(keys_in(a))
        if bad:
            problems.append(f"{q}: public file has forbidden fields {sorted(bad)}")
        text = json.dumps(a, ensure_ascii=False)
        question = json.loads((HERE / "questions" / f"{q}.json").read_text(encoding="utf-8"))
        secrets = question["key_facts"] + question.get("other_facts_not_required", []) +\
            [question["complete_if"], question["incomplete_if"]]
        if any(s and s in text for s in secrets):
            problems.append(f"{q}: public file contains ground-truth or why-chosen text")

    for w in warnings:
        print("note:", w)
    if problems:
        print("PROBLEMS, nothing written")
        for p in problems:
            print("  -", p)
        sys.exit(1)

    (APP_DATA / "answers").mkdir(parents=True, exist_ok=True)
    (APP_DATA / "repos").mkdir(parents=True, exist_ok=True)
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    for q, a in answers.items():
        (APP_DATA / "answers" / f"{q}.json").write_text(json.dumps(a, indent=2, ensure_ascii=False), encoding="utf-8")
    (APP_DATA / "answers" / "index.json").write_text(
        json.dumps({repo: sorted(q for q, a in answers.items() if a["repo"] == repo) for repo in REPOS}, indent=2),
        encoding="utf-8")
    for repo, s in snaps.items():
        (APP_DATA / "repos" / f"{repo}.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    (ANALYSIS / "answer_key.json").write_text(json.dumps(key, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"All checks passed. Wrote {len(answers)} answer files, an index, and "
          f"{len(snaps)} repository snapshots to {APP_DATA}, and the answer key to {ANALYSIS / 'answer_key.json'}.")
    for repo, s in snaps.items():
        size = sum(len(t.encode('utf-8')) for t in s["files"].values()) / 1e6
        print(f"  {repo}: {len(s['files'])} text files ({size:.1f} MB), {len(s['skipped'])} binary files left out, "
              f"{len(s['rendered'])} .rst previews")
    for q, a in answers.items():
        source = next(k["panel_source"] for k in key if k["id"] == q)
        print(f"  {q}: {len(a['cited_lines'])} cited ranges, {len(a['panel']['read'])} files read, "
              f"{len(a['panel']['searched_for'])} searches, panel {source} with {len(a['panel']['not_explored'])} items")


if __name__ == "__main__":
    main()
