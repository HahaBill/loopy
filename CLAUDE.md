# Loopy: team workspace (COMS E6998-007, Fall 2026)

Working notes for the team and for the AI coding assistants we used (see "Use of AI tools" in `README.md`). Last
updated Dec 13, 2026, when the project was submitted.

Team: Alfredo F. Frontera Del Valle, Harsh Kumar, Ton Hoang Nguyen (Bill). Who did what: `README.md`.
Final proposal (Oct 26): `docs/proposal-2026-10-26.pdf`. The final project must stay relevant to it.
Literature review and verified references: `docs/lit/novelty-lit-sprint.md`, `docs/lit/refs.json`.

## The question
When a small model fails a task that keeps coming back, Loopy can **rent** (a bigger model does it every time),
**coach** (the bigger model writes a short checked note, from the step where the small model went wrong), or
**compile** (the bigger model's working run becomes a checked function the small model calls).
- RQ1: how many repeats before coach or compile is cheaper than renting?
- RQ2: which tasks and failures can coach or compile fix, and which can't they?
- RQ3: can a per-task picker beat every fixed option? (Not built; the report says what it would need.)
- Closest prior work: PACE (arXiv 2610.02932), rent vs compile as rent-or-buy. No coach, no separate teacher, no
  self-forecast. Cite it; never claim that piece as new.

Where the answers are: `EXPERIMENTS.md` (every stage and its result), `report/main.pdf` (the final report).

## Rules
- Never invent a number. Every result comes from a file in `results/` made by a committed script with model ids and
  seeds recorded. Keep `LOG.md` append-only: date, time ET, who, command, result file, why.
- Write a stage's protocol (`experiments/<stage>/PROTOCOL.md`) before its first run: what runs, what counts, the
  decision rule, the spending stop. Anything decided later is dated in the protocol.
- Tune prompts on AppWorld's dev split only. Never look at test tasks while tuning.
- AppWorld's license: its task text, trajectories, and the notes and functions derived from them are never committed
  in plain text. They stay in `results/**/raw_large/` (gitignored).
- Cite only references in `docs/lit/refs.json` or `report/refs.bib`, each checked against arXiv or Crossref.
- No keys in the repo: use `.env` (gitignored). Every paid request goes through the spend ledger and its caps.
- Python 3.11+. AppWorld lives in its own environment (`.venv-appworld`). One branch per person, small PRs into `main`.
- Commits are authored by the person who is responsible for them.
- Plain English, short sentences, lead with the result.

## The pilot plan of November 2026 (done; kept because other files refer to it)
3 AppWorld scenarios x 3 versions each (across difficulty levels, from the dev split).
1. Small model alone on all 9 tasks. Before each run, ask it "will you fail? (probability)" and log it.
2. Cloud model on the tasks the small model failed.
3. Coach and compile built from version 1, tested on versions 2 and 3.
4. Log per run: task id, version, condition, model ids, success (AppWorld checker), tokens in/out, dollars,
   cloud calls, wall time, forecast, failure type (bug-level = run breaks; quality-level = finishes wrong).
It ran on Nov 20 (`results/pilot/standin1/`, `results/pilot/pilot2/`) and led to stage 1.
