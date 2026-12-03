# Stage 3 AppWorld results

**The Sol teacher and all four students finished on December 2, 2026.** Sol produced 23 validated functions and 33 validated notes. The students completed 372 scored trials. [Final report](FINAL_REPORT.md) · [Machine-readable results](analysis_stage3.json) · [Sol build records](teach.jsonl)

## Teacher-only baseline

GPT-6.2 Sol passed **68 of 69 AppWorld tasks (98.6%)** on December 2, 2026. The earlier GLM-5.3-Flash teacher passed **65 of the same 69 (94.2%)**. Both solved 64 tasks. Sol alone solved four and GLM alone solved one, a net gain of three tasks or **4.35 percentage points**. Sol used fewer steps per task and cost more per task at the recorded rates. [Paired summary](teacher_solo_summary.json)

## What the run measures

The teacher worked alone using AppWorld’s minimal prompt. Each step let it submit Python and see the result. AppWorld graded the final application state and any required answer. This provides the cost and success rate of **renting the teacher** to do the work directly. The full Stage 3 protocol compares that option with paying to build a note or function that a student can reuse. Those student and build outcomes are separate experiments. [Stage 3 protocol](../../../experiments/stage3/PROTOCOL.md)

There were 23 scenario families from `test_normal`, each with three versions. Stage 2A selected these families because GLM had already produced a working function on version 1. A GLM pass on version 1 was a prerequisite for building that function. **Versions 2 and 3 therefore give the more informative comparison** across task variants. Sol passed **45/46** and GLM passed **42/46**, a difference of **6.52 percentage points**. Each model solved these tasks directly, with one scored run per task. The historical GLM totals include one infrastructure retry. [Scenario manifest](../../../experiments/stage2/scenarios_part_a.json) · [Stage 2A selection](../../../experiments/stage2/PROTOCOL_PART_A.md)

## Where the teachers differed

| Task group | Tasks | Sol passed | GLM passed | Both passed | Sol only | GLM only |
|---|---:|---:|---:|---:|---:|---:|
| All versions | 69 | 68 | 65 | 64 | 4 | 1 |
| Version 1 | 23 | 23 | 23 | 23 | 0 | 0 |
| Version 2 | 23 | 22 | 22 | 21 | 1 | 1 |
| Version 3 | 23 | 23 | 20 | 20 | 3 | 0 |
| Difficulty 1 | 27 | 27 | 27 | 27 | 0 | 0 |
| Difficulty 2 | 18 | 18 | 18 | 18 | 0 | 0 |
| Difficulty 3 | 24 | 23 | 20 | 19 | 4 | 1 |

All five disagreements occurred at difficulty 3. Sol alone passed `0de03ea_2`, `0de03ea_3`, `2c544f9_3`, and `986aa4e_3`. GLM alone passed `90adc3f_2`. On that task Sol declared completion after 12 steps. The checker passed five checks and failed two, so the run received a failure. The two teachers had the same pass count on version 2 despite solving different tasks. [Sol run rows](runs.jsonl) · [GLM run rows](../stage1/runs.jsonl)

## Runtime and cost

Sol ran from **1:45:35 p.m. to 2:16:43 p.m. ET on December 2**, an elapsed **31 minutes 8 seconds** including the interval between the calibration batch and the remaining tasks. The table sums the recorded time inside individual attempts. Resource totals include all attempts, while success uses the latest scored attempt per task.

| Across the matched 69 tasks | GPT-6.2 Sol | GLM-5.3-Flash |
|---|---:|---:|
| Attempts | 69 | 70 |
| Model requests recorded in run rows | 838 | 1,283 |
| Agent steps | 769 | 1,213 |
| Mean steps per task | 11.14 | 17.58 |
| Sum of task wall time | 1,837.39 s | 4,429.78 s |
| Mean task wall time | 26.63 s | 64.20 s |
| Time spent awaiting model replies | 1,770.13 s | 4,268.77 s |
| Input tokens | 5,021,006 | 9,532,515 |
| Output tokens | 61,993 | 195,055 |
| List-price spend on provider ledger | $10.661942 | $1.528500 |
| Mean list-price spend per task on ledger | $0.15452 | $0.02215 |

Sol reported **4,344,844 cached input tokens**, or 86.5% of its inputs. At the configured rates per million tokens of $2.00 for ordinary input, $0.10 for cached input, and $10.00 for output, the **usage-based cost estimate is $2.406738**, about **$0.03488 per task**. The ledger prices all input at the ordinary rate for budget enforcement. The table covers the 838 experiment requests. A separate OpenAI setup ping cost $0.000064 at list price. [Spend ledger](../../spend_ledger.jsonl) · [Archived Sol configuration](teacher_solo_config.json)

GLM’s rows record 1,283 model requests and $1.527405. The first attempt on `0d01c76_3` omitted one paid reply worth $0.001093 from both its usage and its cost. The matched ledger total includes that reply. Rounding accounts for the remaining difference. [GLM cost audit](../stage1/ledger_vs_rows_2026-11-24.json)

## Run settings and calibration

Both teachers used a 50-step limit and recorded seed 123. Sol used the OpenAI API with the provider’s default temperature and reasoning effort and a 16,000-token output limit per reply. GLM ran on Nebius with temperature 0 and a 4,000-token output limit. The December environment check passed on AppWorld `0.1.3.post1` with data version `0.1.0`. Timing reflects each model’s serving environment on its run day. [Sol batch metadata](meta_20261202_134756_cloud_alone_gpt-6.2-sol.json) · [GLM configuration](../../../experiments/stage1/config.json) · [Environment check](../../env_gate/20261202_110244.json)

The full Stage 3 protocol sets a **$90 OpenAI ceiling** for the teacher and builds. Before the first benchmark task, Bill authorized a **$300 ceiling for this teacher-only run**, with a $5 reserve. The archived configuration is a byte-for-byte copy of the file used at launch. Its SHA-256 matches the `sha256.config` value in both the calibration and the 66-task batch manifests. [Archived configuration](teacher_solo_config.json) · [First batch manifest](meta_20261202_134533_cloud_alone_gpt-6.2-sol.json) · [Second batch manifest](meta_20261202_134756_cloud_alone_gpt-6.2-sol.json) · [Run log](../../../LOG.md)

The first three tasks, `042a9fc_1` through `042a9fc_3`, were fixed before the run and count toward the 69. Sol passed all three at a mean list price of $0.2066 per task. The calibration recorded zero action replies cut off by the output limit and projected $36.95 in additional OpenAI spend for the **full protocol**, including builds. The check passed and the remaining 66 teacher tasks ran. [Calibration record](calibration.json)

The teacher-only launch used `experiments/pilot/run_arm.py` with `--condition cloud_alone --model gpt-6.2-sol`. Each batch manifest records its full command, task IDs and settings. This arm needed only the OpenAI key. The full-study launcher also checks Nebius because it goes on to run students. [Calibration command](meta_20261202_134533_cloud_alone_gpt-6.2-sol.json) · [Remaining 66 tasks](meta_20261202_134756_cloud_alone_gpt-6.2-sol.json)

## Reproduce the comparison

From the repository root, run the offline summary command with Python. It prints JSON to standard output once all 69 required tasks have valid teacher outcomes. It reads the public run rows, scenario manifest, archived pricing configuration and spend ledger. [Summary script](../../../experiments/stage3/posthoc/teacher_solo.py) · [Saved output](teacher_solo_summary.json)

```sh
python3 experiments/stage3/posthoc/teacher_solo.py
```

To compare the regenerated JSON byte for byte with the saved file, use the command below. A match exits successfully with no output.

```sh
python3 experiments/stage3/posthoc/teacher_solo.py | cmp - results/pilot/stage3/teacher_solo_summary.json
```

Resuming the **full study** also requires the private step-by-step trajectories. The function builder uses the 23 passing Sol version-1 trajectories under `results/pilot/stage3/raw_large/`. The note builder also needs the student archive with 92 version-1 trajectories, 23 per student, from `results/pilot/stage1/raw_large/` and `results/pilot/stage2a/raw_large/`. Restore these files privately on the run machine and follow the full-study preflight. [Stage 3 runbook](../../../experiments/stage3/README.md)

The solo comparison covers one scored attempt per teacher on each of three related versions from 23 selected families. Only five task outcomes differ, and the sample favors families on which the earlier teacher could already build a function. The student trials measure how well each teacher’s notes and functions transferred to new versions. [Full teaching results](FINAL_REPORT.md)
