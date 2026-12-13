# Experiments: index

One row per stage. Each stage has a protocol written before its run, a runner, a results folder and an
analysis that can be recomputed from the committed rows. The narrative is in [`EXPERIMENTS.md`](../EXPERIMENTS.md).
Every command that was run is a row in [`LOG.md`](../LOG.md).

All stages use AppWorld. See [`docs/DATA.md`](../docs/DATA.md) for the data and
[`docs/TUTORIAL.md`](../docs/TUTORIAL.md) for a walkthrough.

## What a stage measures

A small model (the student) fails a task that will come back. A bigger model (the teacher) can do the task
every time (rent), write a checked note for the student (coach), or write a checked Python function the
student calls (compile). Help is built on version 1 of a scenario and tested on versions 2 and 3.

## The stages

Costs are list prices summed from [`results/spend_ledger.jsonl`](../results/spend_ledger.jsonl) by run name.
"Who and when" is from `LOG.md`.

| Stage | Question | Protocol | Runner | Who and when | Results | Cost |
| --- | --- | --- | --- | --- | --- | ---: |
| Environment check | Does AppWorld grade tasks correctly on this machine? | docstring of [`appworld_env_check.py`](appworld_env_check.py) | `python experiments/appworld_env_check.py` (AppWorld's Python) | Alfredo, Nov 19 (Windows). A second report from Dec 2 (macOS) came with Bill's stage 3 baseline. | [`results/env_gate/`](../results/env_gate/) | $0 |
| Pilot 1 | Does the pipeline work, and do a one-shot note and a function fix a small model's failures? 3 `dev` scenarios, 9 tasks. | [`pilot/README.md`](pilot/README.md) | `pilot/run_arm.py`, `pilot/build_skills.py` | Alfredo, Nov 20 | [`results/pilot/standin1/`](../results/pilot/standin1/) (30 runs) | $0.82 |
| Pilot 2 | Does the form of help interact with the student's strength? Three more students, same 9 tasks, a note that is checked. | [`docs/paper-direction-2026-11-20.md`](../docs/paper-direction-2026-11-20.md), section 5 | `pilot/run_arm.py`, `pilot/build_coach_checked.py` | Alfredo, Nov 20 | [`results/pilot/pilot2/`](../results/pilot/pilot2/) (53 runs) | $1.65 |
| Stage 1 | Does a checked note fix more failures for stronger students, while a function fixes most for all? 5 students, 30 `test_normal` scenarios, plus a generic-note control. | [`stage1/PROTOCOL.md`](stage1/PROTOCOL.md) | `bash experiments/stage1/run_stage1.sh`, then `bash experiments/stage1/run_control.sh` | Alfredo, Nov 22 to 23 | [`results/pilot/stage1/`](../results/pilot/stage1/) (993 runs) | $40.98 |
| Stage 2B | Is it the code, or having it loaded? The stage 1 function handed to the weak students as text. | [`stage2/PROTOCOL.md`](stage2/PROTOCOL.md) | `bash experiments/stage2/run_part_b.sh` | Alfredo, Nov 24 | [`results/pilot/stage2b/`](../results/pilot/stage2b/) (138 runs) | $4.09 |
| Stage 2A | Does the note catch up for students of middle strength? A screen of 4 candidates (gate 1), then the 2 kept ones through the stage 1 arms (gate 2). | [`stage2/PROTOCOL_PART_A.md`](stage2/PROTOCOL_PART_A.md) | `bash experiments/stage2/run_part_a_screen.sh`, then `bash experiments/stage2/run_part_a_gate2.sh` | Alfredo, Nov 25 | [`results/pilot/stage2a/`](../results/pilot/stage2a/) (48 + 271 runs) | $11.38 |
| Stage 3 | Do the results hold with an expensive teacher? GPT-6.2 Sol teaches the same four students on the same 23 scenarios. | [`stage3/PROTOCOL.md`](stage3/PROTOCOL.md), runbook [`stage3/README.md`](stage3/README.md) | `bash experiments/stage3/run_stage3.sh` | Designed by Alfredo, Nov 27. Run by Bill, Dec 2. | [`results/pilot/stage3/`](../results/pilot/stage3/) (442 rows), [`FINAL_REPORT.md`](../results/pilot/stage3/FINAL_REPORT.md) | $34.52 |
| Stage 3b | Same as stage 3 with DeepSeek-V4.1-Flash as the teacher: a different teacher at nearly the first teacher's price. | [`stage3b/PROTOCOL.md`](stage3b/PROTOCOL.md), runbook [`stage3b/README.md`](stage3b/README.md) | `LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json bash experiments/stage3/run_stage3.sh` | Designed by Alfredo, Dec 2. Run by Harsh, Dec 3. | [`results/pilot/stage3b/`](../results/pilot/stage3b/) (385 rows), [`FINAL_REPORT.md`](../results/pilot/stage3b/FINAL_REPORT.md) | $20.08 |
| Stage 3c | Same as stage 3 with Qwen3.8-27B as the teacher: a fourth price point. | [`stage3c/PROTOCOL.md`](stage3c/PROTOCOL.md) | `LOOPY_STAGE3_CONFIG=experiments/stage3c/config.json bash experiments/stage3/run_stage3.sh` | Drafted and run by Harsh, Dec 5. | [`results/pilot/stage3c/`](../results/pilot/stage3c/) (390 rows), [`FINAL_REPORT.md`](../results/pilot/stage3c/FINAL_REPORT.md) | $26.42 |
| Demo harness | Does the same pipeline run on a to-do app that has no built-in checker, graded from the app's state? | [`demo/README.md`](demo/README.md) | `python experiments/demo/run_demo.py --dry-run` | Built by Alfredo, Dec 4 (git history). No paid run is on file. | none | $0 |

The ledger also holds a one-task smoke run (`results/pilot/smoke/`, $0.03) and $0.06 of small checks
(connectivity pings and one check of a harness fix on real models).
The total over everything is $140.04 at list prices: $123.88 on Nebius and $16.16 on OpenAI.

## Results in one line each

| Stage | Result by the rule set before the run | Result file |
| --- | --- | --- |
| Pilot 1 | Student alone 0 of 9, teacher 9 of 9. On the failed test tasks the function fixed 5 of 6 and the one-shot note 1 of 6. | `results/pilot/standin1/summary.json` |
| Pilot 2 | Functions passed 23 of 24 test runs. A checked note fixed 0, 1 and 1 of 6 failures for the three weak students and 2 of 2 for the strongest. | `results/pilot/pilot2/summary.json` |
| Stage 1 | INCONCLUSIVE. Weak students: function 87 of 126, checked note 34 of 126, generic note 14 of 126. The rule needed the function at 70%. | `results/pilot/stage1/analysis_stage1_2026-11-23.json` |
| Stage 2B | MIXED. On 63 failed tasks: note 27, function as text 40, loaded function 48. | `results/pilot/stage2b/analysis_part_b_2026-11-24.json` |
| Stage 2A | CATCHES UP. Middle students: note 18 of 26, function 22 of 26, generic note 5 of 26. Weak students on the same scenarios: 27, 87 and 12 of 108. | `results/pilot/stage2a/analysis_part_a_2026-11-25.json` |
| Stage 3 | FUNCTION IS THE BETTER BUY. Sol alone 68 of 69. Its functions fixed 63 of 122 failures and its notes 29. Note accuracy by strength: UNDECIDED. | `results/pilot/stage3/analysis_stage3.json` |
| Stage 3b | FUNCTION IS THE BETTER BUY. DeepSeek alone 64 of 69. Functions 74 of 122, notes 26. UNDECIDED. | `results/pilot/stage3b/analysis_stage3.json` |
| Stage 3c | FUNCTION IS THE BETTER BUY. Qwen alone 61 of 69. Functions 72 of 122, notes 38. UNDECIDED. | `results/pilot/stage3c/analysis_stage3.json` |

## Recompute the analyses (no key, no cost, no AppWorld install)

Run these from the repository root with the app's environment active. They read the committed rows only.
Each was run on the final branch on Dec 13, 2026.

| Stage | Command | What you should see |
| --- | --- | --- |
| Pilot 1 | `python experiments/pilot/analyze.py --run-name standin1 --small-model qwen3-30b-a3b --cloud-model glm-5.3-flash --no-write` | JSON with 9 of 9 for `cloud_alone`, 1 of 6 for `coach`, 5 of 6 for `compile`. |
| Pilot 2 | `python experiments/pilot/analyze.py --run-name pilot2 --small-model gemma-3-27b --cloud-model glm-5.3-flash --no-write` | Per-condition counts for the 53 rows. The result of record is the committed `summary.json`. |
| Stage 1 | `python experiments/stage1/posthoc/crosstab.py` | One block per student: eligible failures and how many the note, the function and the generic note fixed. |
| Stage 1 | `python experiments/stage1/posthoc/mechanism.py` and `python experiments/stage1/posthoc/policies.py` | Exploratory tables, labeled post hoc. |
| Stage 1 | `python experiments/stage1/ledger_vs_rows.py --out build/recheck/ledger_vs_rows.json` | `993 of 993 runs compared; 1 differ; ledger minus rows $0.001093`. The file equals `results/pilot/stage1/ledger_vs_rows_2026-11-24.json`. |
| Stage 2B | `python experiments/stage2/posthoc/recount_part_b.py` | `pooled n= 63  note 27  function 48  text 40  R=0.619`. A first line says the function sources were not found. That is expected without the private files. |
| Stage 2A | `python experiments/stage2/posthoc/recount_part_a.py` | `lower tier units 108  note  27  function  87  generic  12` and `part A units  26  note  18  function  22  generic   5`. |
| Stage 2A | `python experiments/stage2/part_a_gate2.py analyze --out build/recheck/part_a.json` | `STATUS COMPLETE`. The file equals `results/pilot/stage2a/analysis_part_a_2026-11-25.json`. |
| Stage 3 | `python experiments/stage3/stage3.py analyze --out build/recheck/stage3.json` | `STATUS COMPLETE`. The file equals `results/pilot/stage3/analysis_stage3.json`. |
| Stage 3 | `python experiments/stage3/posthoc/teacher_solo.py` | JSON equal to `results/pilot/stage3/teacher_solo_summary.json` (68 against 65 of 69). |
| Stage 3b | `LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json python experiments/stage3/stage3.py analyze --out build/recheck/stage3b.json` | `STATUS COMPLETE`. The file equals `results/pilot/stage3b/analysis_stage3.json`. |
| Stage 3c | `LOOPY_STAGE3_CONFIG=experiments/stage3c/config.json python experiments/stage3/stage3.py analyze --out build/recheck/stage3c.json` | `STATUS COMPLETE`. The file equals `results/pilot/stage3c/analysis_stage3.json`. |
| Demo harness | `python experiments/demo/acceptance.py`, `python experiments/demo/run_demo.py --dry-run`, `python experiments/demo/grade_example.py` | `ready for the demo (9 task(s) checked)`, the plan with its cost estimate, and three graded example runs. |

Notes on these commands:

- `build/` is ignored by git, so `build/recheck/` is a safe place for the copies. An `--out` file must not
  exist yet: the scripts refuse to overwrite a result, so delete `build/recheck/` before a second pass.
- "The file equals" was checked byte for byte on Python 3.11, the version the stages ran on, for example
  `cmp build/recheck/stage3.json results/pilot/stage3/analysis_stage3.json` prints nothing. From Python 3.12 on
  some numbers differ in their last digits (below 1e-14); `stage3.py verify-result --out <file>` compares to
  nine significant digits on any version.
- `stage3.py privacy` checks the publishable files of a stage for local home paths. It prints nothing when
  they are clean.
- The stage 1 posthoc scripts use relative paths, so run them from the repository root.
- To compare the teacher summary byte for byte, use
  `python experiments/stage3/posthoc/teacher_solo.py | tr -d '\r' | cmp - results/pilot/stage3/teacher_solo_summary.json`.
  The `tr` step matters on Windows, where Python writes Windows line endings to a pipe.
- The report's own recount, [`report/build/compute.py`](../report/README.md), recounts every number of the
  final report from the same rows. [`notebooks/results_walkthrough.ipynb`](../notebooks/results_walkthrough.ipynb)
  runs it and shows the main tables and figures.

## What cannot be recomputed from a public clone

| Command | Why | What to use instead |
| --- | --- | --- |
| `experiments/stage1/analyze_stage1.py` | It checks every row against the raw trajectory files in `results/pilot/stage1/raw_large/` first. Those files are private (AppWorld's license). It stops with `STATUS RECOUNT FAILED`. | The committed analysis files, the stage 1 posthoc scripts and the report's recount. |
| `experiments/stage2/part_b.py analyze` | It reads the function sources. | Open the encrypted archive first ([`results/pilot/functions_encrypted/README.md`](../results/pilot/functions_encrypted/README.md)), or use `recount_part_b.py`. |
| `experiments/stage2/part_a.py screen` | The screen was computed before gate 2 added its rows to the same folder. Now it reports `STATUS INCOMPLETE`. | `results/pilot/stage2a/screen_part_a_2026-11-25.json`. |
| `experiments/stage3/stage3.py preflight` | It lists what a paid run needs: keys, the AppWorld environment and the private solo trajectories. Without them it prints `PREFLIGHT FAILED: nothing was run`. It sends no request unless you add `--ping`. | Use it only before a paid run. |

## Running a stage again (needs keys and money)

Read these limits first.

1. **Keys.** Copy `.env.example` to `.env` and set `NEBIUS_API_KEY`. Stage 3 also needs `OPENAI_API_KEY`.
2. **Spend caps are cumulative.** Every runner checks `results/spend_ledger.jsonl` against the cap in its
   config (`ledger_caps_usd`). The committed ledger holds $123.88 on Nebius and $16.16 on OpenAI. That is above
   the Nebius cap of the pilot, stage 1, stage 2 and stage 3b configs, so those runners stop at once with a
   message such as `nebius.com: $123.88 already spent of the $5.00 cap. Stopping.` **Two configs still have
   room:** stage 3c's has about $19 left under its Nebius stop and stage 3's about $69 under its OpenAI stop.
   With keys and the private inputs in place those two launchers would start, beginning with paid pings of
   under a cent each. `python experiments/stage3/stage3.py preflight` (without `--ping`) prints what is left
   under each stop and sends nothing. To spend more anywhere, raise `ledger_caps_usd` in the stage's own
   config and note it in `LOG.md`, or start from an empty ledger in a fresh clone. A copy of a config under
   another name is a new experiment to the stage 3 launcher: it must set its own `name` and `teacher`, so that
   it can never write into another stage's results.
3. **Finished runs are skipped.** The runners resume from the rows on file. A clean replication needs a new
   run name or an empty results folder.
4. **Private inputs.** Stages 2A, 2B, 3, 3b and 3c build on the trajectories and functions of earlier stages
   in `results/**/raw_large/`. A public clone does not have them. Stage 1 and the pilots start from nothing.
5. **Models and prices move.** Model ids, endpoints and prices are in each `config.json` with the date they
   were read. Qwen3-235B, a stage 2A student, was withdrawn by the provider on Nov 27. GPT-6.2 Sol accepts no
   temperature setting, so it ran at the provider's default.
6. **One run per task and arm.** Runs do not repeat exactly. The identical generic note, rerun in each
   later stage, changed outcome on 14 to 24 tasks between runs (`EXPERIMENTS.md`). Expect counts close to
   ours, not identical.

The pilot is the cheapest stage to run end to end ($0.82 on Nov 20 prices). Its commands are in
[`pilot/README.md`](pilot/README.md) and in the tutorial. `--dry-run` on `pilot/run_arm.py` prints the plan
and calls no model.

## Settings shared by every stage

- Agent prompt: AppWorld's published minimal ReAct prompt, unchanged
  ([`src/loopy/agent/prompts/appworld_minimal_react.txt`](../src/loopy/agent/prompts/appworld_minimal_react.txt)).
- At most 50 steps, seed 123 and one run per task and arm. Temperature 0 for every model except GPT-6.2
  Sol, which accepts no temperature setting and ran at the provider's default.
- The note and function builders and their prompts: `src/loopy/skills/coach.py`, `src/loopy/skills/compile.py`.
  The generic note is `GENERIC_NOTE` in `coach.py`. The forecast question is `FORECAST_QUESTION` in
  `src/loopy/agent/react.py`.
- Each batch writes a `meta_*.json` next to its rows: the full command, the git commit, the model entry with
  its prices, the settings, the task ids and the SHA-256 of the config, prompt, agent loop and scenario list.
- Known open issues in the harness code: [`stage1/OPEN_REVIEW_FINDINGS.md`](stage1/OPEN_REVIEW_FINDINGS.md).
