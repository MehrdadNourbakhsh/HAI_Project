import ast
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
APP_DATA = ROOT / "code" / "app" / "public" / "data"
ENV_FILE = ROOT / "code" / "pipeline" / ".env"
RAW = HERE / "participant_answers.csv"
OUT = HERE / "output"


def setting(key):
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
    value = os.environ.get(key, "")
    if not value:
        sys.exit(f"Set {key} in {ENV_FILE}")
    return int(value)


MIN_SECONDS = setting("MIN_ANSWER_SECONDS")
WINDOW = setting("SEEN_WINDOW")
TLX_SCALES = ["mental", "physical", "temporal", "performance", "effort", "frustration"]
PRIMARY = {"detection": "RQ1", "confidence_gap": "RQ2", "tlx_raw": "RQ3"}
SECONDARY = ["false_alarm", "conf_complete", "conf_incomplete", "mean_log_time"]


def parse_lines(ranges):
    nums = set()
    for r in ranges:
        a, _, b = str(r).partition("-")
        nums.update(range(int(a), int(b or a) + 1))
    return nums


def parse_places(text):
    places = []
    for part in filter(None, text.split(" | ")):
        file, _, lines = part.rpartition(":")
        a, _, b = lines.partition("-")
        places.append({"file": file, "start": int(a), "end": int(b or a)})
    return places


def code_unit_spans(text):
    spans = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            spans.append((start, node.end_lineno))
        elif isinstance(node, ast.ClassDef):
            start = min([d.lineno for d in node.decorator_list] + [node.lineno])
            members = [min([d.lineno for d in m.decorator_list] + [m.lineno]) for m in node.body
                       if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
            spans.append((start, max(start, min(members) - 1) if members else node.end_lineno))
    return spans


def enclosing_units(text, lines):
    spans = code_unit_spans(text)
    units = set()
    for n in lines:
        inside = [s for s in spans if s[0] <= n <= s[1]]
        units.add(min(inside, key=lambda s: s[1] - s[0]) if inside else (n, n))
    return units


def missed_units(answer_key, answers, snapshots):
    out = {}
    for qid, k in answer_key.items():
        seen = {r["file"]: parse_lines(r["lines"]) for r in answers[qid]["panel"]["read"]}
        units = []
        for loc in k["required_locations"]:
            lines = seen.get(loc["file"], set())
            explored = any(abs(n - l) <= WINDOW for l in loc["lines"] for n in lines)
            if not explored:
                text = snapshots[k["repo"]]["files"][loc["file"]]
                units += [(loc["file"], s, e) for s, e in enclosing_units(text, loc["lines"])]
        out[qid] = units
    return out


def overlaps(mark, units):
    return any(mark["file"] == f and mark["start"] <= e and s <= mark["end"] for f, s, e in units)


def answer_table(raw, answer_key, answers, missed):
    rows = []
    for r in raw.itertuples():
        k = answer_key[r.question]
        b = r.tool == "B"
        panel = answers[r.question]["panel"]["not_explored"]
        fact_items = {(i["file"], i["start"], i["end"]) for i in panel if overlaps(i, missed[r.question])}
        clicked = {(c["file"], c["start"], c["end"]) for c in parse_places(r.panel_items_clicked)}
        marks = parse_places(r.marked_locations)
        judged_incomplete = r.judgment == "incomplete"
        noticed = k["label"] == "incomplete" and judged_incomplete
        rows.append({
            "participant": r.participant, "tool": r.tool, "question": r.question, "label": k["label"],
            "judged_incomplete": int(judged_incomplete), "confidence": r.confidence, "time_s": r.time_ms / 1000,
            "excluded": int(r.time_ms < MIN_SECONDS * 1000), "n_marks": len(marks),
            "localized": int(any(overlaps(m, missed[r.question]) for m in marks)) if noticed else None,
            "panel_opened": int(r.panel_opened) if b else None,
            "clicked_missed_fact": int(bool(clicked & fact_items)) if b and fact_items else None,
        })
    return pd.DataFrame(rows)


def tlx_table(raw):
    tlx = raw.groupby(["participant", "tool"])[[f"tlx_{s}" for s in TLX_SCALES]].first().reset_index()
    tlx["tlx_raw"] = tlx[[f"tlx_{s}" for s in TLX_SCALES]].mean(axis=1)
    return tlx[["participant", "tool", "tlx_raw"]]


def per_participant(kept, tlx):
    def measures(df):
        inc, com = df[df.label == "incomplete"], df[df.label == "complete"]
        return pd.Series({
            "detection": inc.judged_incomplete.mean(), "false_alarm": com.judged_incomplete.mean(),
            "conf_incomplete": inc.confidence.mean(), "conf_complete": com.confidence.mean(),
            "confidence_gap": com.confidence.mean() - inc.confidence.mean(),
            "median_time_s": df.time_s.median(), "mean_log_time": np.log(df.time_s).mean(),
            "n_incomplete": len(inc), "n_complete": len(com)})
    p = kept.groupby(["participant", "tool"]).apply(measures, include_groups=False).reset_index()
    return p.merge(tlx, on=["participant", "tool"])


def wilcoxon(p, measure):
    wide = p.pivot(index="participant", columns="tool", values=measure)
    diff = (wide["B"] - wide["A"]).values
    nonzero = diff[diff != 0]
    pvalue = stats.wilcoxon(wide["B"], wide["A"]).pvalue if len(nonzero) else 1.0
    ranks = stats.rankdata(np.abs(nonzero))
    r = (ranks[nonzero > 0].sum() - ranks[nonzero < 0].sum()) / ranks.sum() if len(nonzero) else 0.0
    return {"measure": measure, "A_mean": wide["A"].mean(), "A_sd": wide["A"].std(), "B_mean": wide["B"].mean(),
            "B_sd": wide["B"].std(), "n_B_higher": int((diff > 0).sum()), "n_B_lower": int((diff < 0).sum()),
            "n_tied": int((diff == 0).sum()), "n_used": len(nonzero), "p": pvalue, "rank_biserial_r": r}


def holm(pvalues):
    order = np.argsort(pvalues)
    adjusted = np.minimum(1, np.maximum.accumulate(np.asarray(pvalues)[order] * np.arange(len(pvalues), 0, -1)))
    out = np.empty(len(pvalues))
    out[order] = adjusted
    return out


def main():
    raw = pd.read_csv(RAW, keep_default_na=False)
    answer_key = {k["id"]: k for k in json.loads((HERE / "answer_key.json").read_text(encoding="utf-8"))}
    answers = {q: json.loads((APP_DATA / "answers" / f"{q}.json").read_text(encoding="utf-8")) for q in answer_key}
    snapshots = {r: json.loads((APP_DATA / "repos" / f"{r}.json").read_text(encoding="utf-8"))
                 for r in {k["repo"] for k in answer_key.values()}}

    missed = missed_units(answer_key, answers, snapshots)
    table = answer_table(raw, answer_key, answers, missed)
    kept = table[table.excluded == 0]
    p = per_participant(kept, tlx_table(raw))

    tests = pd.DataFrame([wilcoxon(p, m) for m in list(PRIMARY) + SECONDARY])
    tests.insert(0, "rq", [PRIMARY.get(m, "secondary") for m in tests.measure])
    tests["p_holm"] = list(holm(tests.p.values[:len(PRIMARY)])) + [np.nan] * len(SECONDARY)

    OUT.mkdir(parents=True, exist_ok=True)
    p.to_csv(OUT / "per_participant.csv", index=False)
    tests.to_csv(OUT / "tests.csv", index=False)

    b = kept[kept.tool == "B"]
    b_inc = b[b.label == "incomplete"]
    opened_inc = b_inc[b_inc.panel_opened == 1]
    participants = sorted(raw.participant.unique())
    print(f"Participants: {len(participants)} ({', '.join(participants)}). Answers kept: {len(kept)} of {len(table)} "
          f"(under {MIN_SECONDS} s excluded).")
    for tool in "AB":
        t = kept[kept.tool == tool]
        inc, com = t[t.label == "incomplete"], t[t.label == "complete"]
        print(f"Tool {tool}: incomplete judged incomplete {inc.judged_incomplete.sum()}/{len(inc)}, "
              f"complete judged incomplete {com.judged_incomplete.sum()}/{len(com)}, "
              f"median of participants' median time {p[p.tool == tool].median_time_s.median() / 60:.2f} min")
    print(f"Panel opened on {int(b.panel_opened.sum())} of {len(b)} Tool B answers. Opened on an incomplete answer "
          f"{len(opened_inc)} times, item with the missed fact clicked {int(opened_inc.clicked_missed_fact.sum())} "
          f"times, judged incomplete {int(opened_inc.judged_incomplete.sum())} times.")
    print(f"Incomplete answers noticed with a mark: {int((kept.localized.notna() & (kept.n_marks > 0)).sum())}, "
          f"localized: {int(kept.localized.fillna(0).sum())}")
    print()
    print(tests.round(3).to_string(index=False))
    print(f"\nWrote per_participant.csv and tests.csv to {OUT}")


if __name__ == "__main__":
    main()
