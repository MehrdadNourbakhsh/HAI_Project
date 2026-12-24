# Is the Answer Complete? Surfacing the Negative Space of AI Coding Agents' Answers

This repository contains the code for the Human-AI Interaction course project.

## Setup

- Install the Python packages (in a venv): `pip install -r requirements.txt`
- Install Claude Code (`claude` on the PATH) for `run_agent.py` and `negative_space.py`
- Clone marshmallow and peewee into `pipeline/repos/`
- Create `pipeline/.env`. This is the `.env` example:

```
MARSHMALLOW_REPO=repos/marshmallow
PEEWEE_REPO=repos/peewee
ANSWER_MODEL=claude-sonnet-5
DETECTOR_MODEL=claude-sonnet-5
AGENT_TOOLS=Read,Grep,Glob
DETECTOR_MAX_TURNS=50
SEEN_WINDOW=2
PANEL_PLACES=3
MAX_LINES_PER_FACT=300
MAX_PROMPT_CHARS=300000
INDEX_MAX_FILE_BYTES=2000000
MAP_MAX_SIGNATURE=160
MAP_MAX_DOC=120
ANSWERS_PER_LABEL=2
MIN_ANSWER_SECONDS=10
NEGATIVE_SPACE_OUT=negative_space_out
```

## Files

### app/
The study web app (see `app/README.md`).

### pipeline/
- `negative_space.py` runs the whole system. Given a repository and a question, Claude Code (the first agent) answers it and its log is saved. The script uses that log to find what the agent explored and returns three places it did not explore.
- `detector/` holds the parts `negative_space.py` uses.
  - `index_repo.py` builds a map of the code units and doc sections.
  - `reference_agent.py` runs a second agent that finds the facts a complete answer needs.
  - `remove_seen.py` removes the facts the first agent already saw in its log.
  - `llm_score.py` scores and ranks the remaining facts.
  - `settings.py` reads `.env`.
  - `out/` holds the detector's output data.
- `run_agent.py` runs Claude Code on a study question several times and saves each run in `runs/claude_code/`.
- `make_labels.py` labels each run, picks the answer shown in the study and creates the ground truth.
- `export.py` builds the data for the study app from the selected answers and the detector output.
- `render_rst.py` turns `.rst` docs into HTML for the app (used by `export.py`).
- `ground_truth/` has one script per study question. Each runs examples, the library's tests and a docs search. These are the experiments we used to create the ground truth.
- `questions/` has the 8 study questions and their ground truth.
- `ground_truth.csv` is the final ground truth: question, label, shown answer, missing fact and required places.
- `runs/claude_code/` has the agent runs.

### analysis/
- `participant_answers.csv` is the raw participant data, one row per answer, with the NASA-TLX ratings.
- `analyze.py` computes the study measures and statistical tests.
