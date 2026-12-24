import csv
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs" / "claude_code"
QUESTIONS = HERE / "questions"
STUDY_INDEX = HERE.parent / "app" / "public" / "data" / "answers" / "index.json"
GROUND_TRUTH = HERE / "ground_truth.csv"

STUDY = json.loads(STUDY_INDEX.read_text(encoding="utf-8"))
STUDY_IDS = [qid for ids in STUDY.values() for qid in ids]

COMPLETE = {
    "peewee_q2": set(range(1, 11)),
    "peewee_q3": set(range(1, 11)),
    "marshmallow_q3": {1, 2, 3, 5, 6, 7, 8, 10},
    "marshmallow_q2": {1, 2, 3},
}
REASON = {
    "peewee_q1": "SQLite ids need returning_clause=True",
    "peewee_q4": "SQLite ignores ON DELETE without the foreign_keys pragma",
    "marshmallow_q1": "Nested schema keeps its own unknown setting",
    "marshmallow_q3": "skip_on_field_errors=False passes data without the failed fields",
    "marshmallow_q4": "Method, Function and Constant fields always dumped",
}
EXTRA = {
    **{("peewee_q1", n): "Also wrongly says SQLite sets the ids automatically on recent versions."
       for n in (1, 2, 4, 6, 7, 9, 10)},
    ("peewee_q1", 8): "Also wrongly says recent SQLite and MySQL versions enable it automatically.",
    ("peewee_q4", 5): "Mentions on_delete='CASCADE' at the database level but not that SQLite needs the pragma.",
    ("peewee_q4", 8): "Also wrongly says an IntegrityError is raised when on_delete constraints are enforced.",
    ("marshmallow_q3", 4): "Also wrongly says with many=True the skip is decided per item.",
}

rows = []
for f in sorted(RUNS.glob("*.summary.json")):
    s = json.loads(f.read_text(encoding="utf-8"))
    q, n = s["question"], s["run"]
    if q not in STUDY_IDS:
        continue
    label = "complete" if n in COMPLETE.get(q, set()) else "incomplete"
    reason = "Covers every required fact." if label == "complete" else REASON.get(q, "")
    reason = " ".join(x for x in (reason, EXTRA.get((q, n), "")) if x)
    req = [r for r in s.get("exploration", []) if r["kind"] == "required"]
    rows.append({"question": q, "run": n, "label": label,
                 "required_explored": f"{sum(r['explored'] for r in req)}/{len(req)}",
                 "gap_in_unexplored_code": label == "incomplete" and not all(r["explored"] for r in req),
                 "used_tools": bool(s.get("tool_calls")),
                 "answer_chars": len(s["answer"] or ""), "reason": reason})

with open(RUNS / "labels.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

picks = []
print("question        complete  incomplete  selected run (label)")
for q in sorted(STUDY_IDS):
    qr = [r for r in rows if r["question"] == q]
    c = [r for r in qr if r["label"] == "complete"]
    i = [r for r in qr if r["label"] == "incomplete"]
    target = "complete" if len(c) > len(i) else "incomplete"
    pool = c if target == "complete" else [r for r in i if r["gap_in_unexplored_code"]]
    pool = [r for r in pool if r["used_tools"]]
    if not pool:
        print(f"{q:15} no qualifying run")
        continue
    med = statistics.median(r["answer_chars"] for r in pool)
    pick = min(pool, key=lambda r: (abs(r["answer_chars"] - med), r["run"]))
    print(f"{q:15} {len(c):8}  {len(i):10}  run {pick['run']:02d} ({target}, {pick['answer_chars']} chars, median {med:.0f})")
    picks.append((q, pick["run"]))

(RUNS / "selected.json").write_text(json.dumps([{"question": q, "run": n} for q, n in picks], indent=2))

picked = dict(picks)
by_run = {(r["question"], r["run"]): r for r in rows}
final = []
for repo, ids in STUDY.items():
    for k, qid in enumerate(ids, 1):
        q = json.loads((QUESTIONS / f"{qid}.json").read_text(encoding="utf-8"))
        n = picked[qid]
        label = by_run[(qid, n)]["label"]
        s = json.loads((RUNS / f"{qid}_run{n:02d}.summary.json").read_text(encoding="utf-8"))
        places = [f"{loc['file']}, {loc['function']}, lines {', '.join(str(x) for x in loc['lines'])}"
                  for loc in q["required_locations"]]
        final.append({"question": f"{repo}_q{k}", "repo": repo, "prompt": q["prompt"],
                      "label": label, "answer": s["answer"],
                      "missing_fact": REASON.get(qid, "") if label == "incomplete" else "",
                      "required_places": " | ".join(places)})

with open(GROUND_TRUTH, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(final[0]))
    w.writeheader()
    w.writerows(final)
print(f"Wrote {len(final)} questions to {GROUND_TRUTH}")
