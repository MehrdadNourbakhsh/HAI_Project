import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from detector import settings
from detector.index_repo import build_index
from detector.llm_score import score_points
from detector.reference_agent import DEFAULT_MODEL, MAX_TURNS, reference_points
from detector.remove_seen import split_seen
from run_agent import run_once, summarize

ANSWER_MODEL = settings.get("ANSWER_MODEL")
PLACES = settings.get_int("PANEL_PLACES")
WINDOW = settings.get_int("SEEN_WINDOW")
OUT = settings.PIPELINE / settings.get("NEGATIVE_SPACE_OUT")


def answer_question(repo, question, model, log_path):
    claude = shutil.which("claude")
    if not claude:
        sys.exit("Could not find the 'claude' command on PATH.")
    with tempfile.TemporaryDirectory() as tmp:
        mcp_file = Path(tmp) / "mcp.json"
        mcp_file.write_text(json.dumps({"mcpServers": {}}))
        code = run_once(claude, question, model, repo, log_path, mcp_file)
    if code != 0:
        sys.exit(f"Claude Code stopped with exit code {code}. Its log is in {log_path}.")
    return summarize(log_path)["answer"]


def top_places(facts, n=PLACES):
    places = []
    for fact in facts:
        if len(places) == n:
            break
        first = fact["pieces"][0]
        key = next((k for k in fact["key_lines"] if k["file"] == first["file"]
                    and first["start"] <= k["start"] <= first["end"]), fact["key_lines"][0])
        if any(p["file"] == key["file"] and key["start"] <= p["end"] + WINDOW and p["start"] <= key["end"] + WINDOW
               for p in places):
            continue
        places.append({"file": key["file"], "start": key["start"], "end": key["end"], "name": first["name"],
                       "score": fact["score"], "explanation": fact["cue"]})
    return places


def main():
    ap = argparse.ArgumentParser(description="Find the negative space of an AI agent's answer about a Python codebase.")
    ap.add_argument("--repo", required=True, help="the project folder the question is about")
    ap.add_argument("--question", required=True)
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    OUT.mkdir(parents=True, exist_ok=True)

    print("1. Building the map of the codebase.", flush=True)
    index = build_index(repo)

    log = OUT / "answer.jsonl"
    print(f"2. Claude Code ({ANSWER_MODEL}) answers the question.", flush=True)
    answer = answer_question(repo, args.question, ANSWER_MODEL, log)

    print(f"3. The second agent ({DEFAULT_MODEL}) finds facts relevant to the question. This can take several minutes.",
          flush=True)
    try:
        _, facts, _, problems = reference_points(index, args.question, OUT / "reference.jsonl", DEFAULT_MODEL,
                                                 MAX_TURNS)
    except ValueError as e:
        sys.exit(str(e))
    for problem in problems:
        print("   Setup problem:", problem)

    print("4. Removing the facts the first agent already explored.", flush=True)
    unexplored, explored, _ = split_seen(facts, log)
    print(f"   {len(facts)} facts, {len(explored)} explored, {len(unexplored)} not explored.")

    places = []
    if unexplored:
        print(f"5. Scoring and ranking the remaining facts ({DEFAULT_MODEL}).", flush=True)
        scored, _, _ = score_points(index, args.question, unexplored, DEFAULT_MODEL)
        places = top_places(scored)

    result = {"repo": str(repo), "question": args.question, "answer": answer, "not_explored": places}
    path = OUT / "negative_space.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nNot explored by agent:")
    for p in places:
        print(f"  {p['file']}:{p['start']}-{p['end']}  ({p['name']}, score {p['score']})")
        print(f"      {p['explanation']}")
    if not places:
        print("  nothing, the agent explored every fact the second agent found.")
    print(f"\nWrote {path}")


if __name__ == "__main__":
    main()
