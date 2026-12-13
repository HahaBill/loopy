# Experiments

Everything I ran for Loopy so far, in order. For each experiment the rules were written down and committed before it
ran. Every command is a row in `LOG.md`, and the result files are in `results/`. Full trajectories, notes and functions
stay out of git, because AppWorld asks that its task data not be republished.

When a small model fails an AppWorld task, a teacher can write it a note, give it a working Python function to call,
or do the task directly. We measure which form of help works for each student and how many repeats it takes to
recover the cost of teaching. Stages 1 and 2 used GLM-5.3-Flash on Nebius with temperature 0. Stage 3 uses GPT-6.2
Sol on OpenAI at its default temperature. Both teacher baselines used seed 123, a 50-step limit and one scored run
per task.

| When | What | Runs | Result | Files |
|---|---|---|---|---|
| Nov 19 | AppWorld install check, no model | none | 138 of 138 tests and 147 of 147 reference solutions pass; doing nothing passes 0 of 57 | `results/env_gate/` |
| Nov 20 | Smoke run | 1 | Qwen3-30B-A3B fails a practice task at the 50-step limit | `results/pilot/smoke/` |
| Nov 20 | Pilot 1: one small model, 9 dev tasks | 30 | small model alone 0 of 9, teacher 9 of 9; on failed tasks the function fixed 5 of 6, a one-shot note 1 of 6 | `results/pilot/standin1/` |
| Nov 20 | Pilot 2: three more small models, same 9 tasks | 53 | the function passed 18 of 18 test runs; a checked note passed 4 of 8, and only the strongest model passed both of its own | `results/pilot/pilot2/`, `docs/paper-direction-2026-11-20.md` |
| Nov 22 to 23 | Stage 1: 5 small models, 30 test scenarios, plus a generic-note control | 993 | weak models' failed tasks: function 69%, checked note 27%, generic note 11%. INCONCLUSIVE by the preset rule, which needed the function at 70% | `experiments/stage1/PROTOCOL.md`, `results/pilot/stage1/analysis_stage1_2026-11-23.json` |
| Nov 24 | Stage 2, part B: the function shown to the weak models as text, not loaded | 138 | code as text fixed 40 of 63, between the note (27) and the loaded function (48). MIXED | `experiments/stage2/PROTOCOL.md`, `results/pilot/stage2b/analysis_part_b_2026-11-24.json` |
| Nov 25 | Stage 2, part A screen: 4 new models alone on 12 tasks | 48 | Nemotron-3-Super-120B (7 of 12) and Qwen3-235B (8 of 12) land in the middle band and are kept | `experiments/stage2/PROTOCOL_PART_A.md`, `results/pilot/stage2a/screen_part_a_2026-11-25.json` |
| Nov 25 | Stage 2, part A: the two kept models through the stage 1 arms | 271 | their failed tasks: note 69%, function 85%, generic note 19%, against 25%, 81% and 11% for the weak models on the same scenarios. CATCHES UP | `experiments/stage2/PROTOCOL_PART_A.md`, `results/pilot/stage2a/analysis_part_a_2026-11-25.json` |
| Dec 2 | Stage 3, OpenAI teacher alone on the 23 part A scenarios | 69 | Sol passed 68/69, GLM passed 65/69 on the same tasks. On versions 2 and 3 the counts were 45/46 and 42/46. | [Teacher comparison and costs](results/pilot/stage3/README.md) |
| Dec 2 | Stage 3, four students with Sol’s teaching and a generic-note control | 372 scored student trials | Sol’s notes fixed 29/122 eligible failures and its functions fixed 63/122. At list prices, functions cost less than notes over ten uses in 43/65 eligible student–scenario pairs. | [Final report](results/pilot/stage3/FINAL_REPORT.md) · [Analysis](results/pilot/stage3/analysis_stage3.json) |

## Stage 3 results

Alfredo fixed the protocol on Nov 27. Bill completed Sol's direct baseline on Dec 2 in 31 minutes 8 seconds.
The 23 families were selected because GLM had previously built a working function on version 1. Both teachers
passed all 23 of those first versions. All five differences arose on difficulty-3 tasks in versions 2 and 3.
[Results and limitations](results/pilot/stage3/README.md)

Sol then built 23 validated functions and 33 validated student-specific notes. GPT-OSS-120B, Gemma-3-27B,
MiniMax-M3.1-Flash and Nemotron-3-Super-120B completed all 372 held-out student trials across notes, functions
and the generic-note control. The GLM reference uses the same students, tasks and solo baselines. At OpenAI’s
cached-input rate, direct Sol rental was the cheapest strategy in aggregate over ten uses.
[Final report](results/pilot/stage3/FINAL_REPORT.md) · [Build records](results/pilot/stage3/teach.jsonl)

## What it says so far

- For weak models the function is the help that works: on the 23 scenarios that have a function, it fixed 81% of
  their failed tasks and the note 25%.
- For models of middle strength the note catches up (69%), and that holds after taking out what a generic note does.
  The function still fixes a bit more (85%) and is much cheaper per use: it pays back in about 1.5 uses, while the note
  mostly never beats paying the teacher, because this teacher costs about $0.02 a run.
- Those GLM findings come from two middle-strength students on one benchmark. With Sol as teacher and Nemotron as
  the single middle-strength student, the stronger-student note advantage was inconclusive under the preset rule.

## Reading behind it

`docs/lit/next-move-2026-11-24.md` has the closest prior work and what is still open, with one note per paper read in
`docs/lit/notes-2026-11-20/` and `docs/lit/notes-2026-11-24/`. PACE (arXiv 2610.02932) already compared renting with
compiling, so we cite it.

## Check it yourself

- `pytest` runs the harness tests locally without paid model calls.
- `python experiments/stage2/posthoc/recount_part_a.py` and `recount_part_b.py` recount the stage 2 results from the
  committed rows. They are separate from the analysis code and call no model.
- `python3 experiments/stage3/posthoc/teacher_solo.py` reproduces the matched teacher comparison from public files.
- The completed Stage 3 run used $18.36 on Nebius and $16.16 on OpenAI at list prices, including the Sol baseline.
  The combined estimate with cached-input pricing is $24.20. [Spend ledger](results/spend_ledger.jsonl)
- Known open issues in the harness code are listed in `experiments/stage1/OPEN_REVIEW_FINDINGS.md`.
