# Experiments

Everything we ran for Loopy, in order. For each experiment the rules were written down before it ran (stage 3c's
protocol was drafted before its run and committed with its results). Every command is a row in `LOG.md`, and the result files are in `results/`. Full trajectories, notes and functions
stay out of git, because AppWorld asks that its task data not be republished.

When a small model fails an AppWorld task, a teacher can write it a note, give it a working Python function to call,
or do the task directly. We measure which form of help works for each student and how many repeats it takes to
recover the cost of teaching. Stages 1 and 2 used GLM-5.3-Flash on Nebius with temperature 0 as the teacher. Stage 3
used GPT-6.2 Sol on OpenAI at its default temperature, stage 3b DeepSeek-V4.1-Flash and stage 3c Qwen3.8-27B, both on
Nebius with temperature 0. Every run used a 50-step limit and one scored run per task, and every model except Sol
used seed 123.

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
| Dec 3 | Stage 3b: the same four students with DeepSeek-V4.1-Flash as the teacher (run by Harsh) | 385 | DeepSeek passed 64/69 alone and built 18 functions (it failed version 1 of 3 scenarios). Its functions fixed 74/122 of the same failures and its notes 26/122. FUNCTION IS THE BETTER BUY (the note cheaper in 24% of pairs over ten uses) | `experiments/stage3b/PROTOCOL.md`, [Final report](results/pilot/stage3b/FINAL_REPORT.md) · [Analysis](results/pilot/stage3b/analysis_stage3.json) |
| Dec 5 | Stage 3c: the same four students with Qwen3.8-27B as the teacher (run by Harsh) | 390 | Qwen passed 61/69 alone and built 18 functions. Its functions fixed 72/122 and its notes 38/122. FUNCTION IS THE BETTER BUY (the note cheaper in 38% of pairs) | `experiments/stage3c/PROTOCOL.md`, [Final report](results/pilot/stage3c/FINAL_REPORT.md) · [Analysis](results/pilot/stage3c/analysis_stage3.json) |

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

## Stages 3b and 3c: two more teachers

Stage 3b (designed by Alfredo on Dec 2, run by Harsh on Dec 3) and stage 3c (drafted and run by Harsh on Dec 5) are
stage 3 with only the teacher changed, so all four teachers are scored on the same 122 failed tasks of the same four
students. Bill wrote the result reports of stages 3, 3b and 3c.

| Teacher | Passed alone (of 69) | List price per task | Failures its functions fixed (of 122) | Its checked notes fixed |
|---|---|---|---|---|
| GLM-5.3-Flash | 65 | $0.022 | 99 (81%) | 37 (30%) |
| DeepSeek-V4.1-Flash | 64 | $0.045 | 74 (61%) | 26 (21%) |
| Qwen3.8-27B | 61 | $0.092 | 72 (59%) | 38 (31%) |
| GPT-6.2 Sol | 68 | $0.155 | 63 (52%) | 29 (24%) |

A scenario whose version 1 a teacher failed has no help from that teacher, so its units count as not fixed. The
identical generic note, rerun in every stage, changed outcome on 14 to 24 tasks between any two of its runs: that is
the run-to-run noise, and the gaps between the teachers' notes are about that size. The numbers in this table are
recounted from the rows by `report/build/compute.py`.

## What it says so far

- For weak models the function is the help that works: on the 23 scenarios that have a function, it fixed 81% of
  their failed tasks and the note 25%.
- For models of middle strength the note catches up (69%), and that holds after taking out what a generic note does.
  The function still fixes a bit more (85%) and is much cheaper per use: it pays back in about 1.5 uses, while the note
  mostly never beats paying the teacher, because this teacher costs about $0.02 a run.
- Those GLM findings come from two middle-strength students on one benchmark. With Sol, DeepSeek or Qwen as the
  teacher and Nemotron as the single middle-strength student, the stronger-student note advantage was undecided under
  the preset rule each time.
- With all four teachers the function fixed more failures than the note and was the better buy over ten uses. The
  teacher that solved the most tasks itself (Sol) wrote the functions students used worst, and the cheapest (GLM) wrote
  the ones they used best.
- At billed prices with cached input, renting Sol or Qwen directly was cheaper than either form of their help.
- The final report is in `report/` ([PDF](report/main.pdf)).

## Reading behind it

`docs/lit/next-move-2026-11-24.md` has the closest prior work and what is still open, with one note per paper read in
`docs/lit/notes-2026-11-20/` and `docs/lit/notes-2026-11-24/`. PACE (arXiv 2610.02932) already compared renting with
compiling, so we cite it.

## Check it yourself

- `pytest` runs the harness tests locally without paid model calls.
- `python report/build/compute.py` recounts every number of the final report from the committed rows of all stages and
  stops if any differs from a stage's analysis file. `notebooks/results_walkthrough.ipynb` runs it and shows the
  headline tables and figures.
- `python experiments/stage2/posthoc/recount_part_a.py` and `recount_part_b.py` recount the stage 2 results from the
  committed rows. They are separate from the analysis code and call no model.
- `python3 experiments/stage3/posthoc/teacher_solo.py` reproduces the matched teacher comparison from public files.
- The completed Stage 3 run used $18.36 on Nebius and $16.16 on OpenAI at list prices, including the Sol baseline.
  The combined estimate with cached-input pricing is $24.20. [Spend ledger](results/spend_ledger.jsonl)
- Known open issues in the harness code are listed in `experiments/stage1/OPEN_REVIEW_FINDINGS.md`.
