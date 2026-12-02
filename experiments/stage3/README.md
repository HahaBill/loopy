# Stage 3 on AppWorld

**The teacher baseline is complete.** GPT-6.2 Sol passed 68 of 69 tasks on December 2, 2026. Running the teacher alone took 31 minutes 8 seconds and used only OpenAI. You can reproduce the comparison with GLM from the public files using Python's standard library. [Teacher results and offline recount](../../results/pilot/stage3/README.md)

## What runs next

1. Sol builds one shared Python function from each passing version-1 trajectory. All 23 families qualify.
2. Where a student failed version 1 alone, Sol writes a note and the student tries it on that version. Sol can revise the note up to twice. Only a note that helps the student pass this check advances. There are 68 eligible student–family pairs for Sol.
3. GPT-OSS-120B, Gemma-3-27B, MiniMax-M3.1-Flash and Nemotron-3-Super-120B run the eligible versions 2 and 3 with a checked note, a loaded function, or a generic note. Each arm has its own eligibility rule. The runner reuses the students' stage 1 and stage 2A solo scores for comparison.
4. Once the required builds and student trials finish, the analysis compares success rates and the cost of serving ten uses, including retries and renting Sol when a skill fails. The earlier GLM result and the outcome definitions were fixed before the Sol run. [Stage 3 protocol](PROTOCOL.md) · [GLM reference](reference_before_run.json)

## How much Nebius credit to have

**Plan for about $15 of student inference and have $25 of available Nebius Token Factory credit.** The estimate comes from the same four students on the same 23 families with GLM as teacher. Sol's notes, their validation rate and the students' response lengths can change the total. Sol's build and revision calls are billed separately by OpenAI.

| Historical student work on Nebius | Cost |
|---|---:|
| Trying notes on version 1 during validation | $4.54 |
| Running validated notes on versions 2 and 3 | $3.14 |
| Calling loaded functions on versions 2 and 3 | $1.62 |
| Running the generic-note control | $4.62 |
| **Total** | **$13.92** |

To reproduce the estimate, use the three weak students' stage 1 rows and Nemotron's stage 2A rows for the families in the part A manifest. Sum `student_cost_usd` from `coach_checked` builds in `teach.jsonl`, then `cost_usd` for every `coach_checked`, `compile` and `generic_note` attempt in `runs.jsonl`. Builds skipped because the student passed alone contribute zero. The estimate includes paid retries. The students' existing solo runs are already on file. [Stage 1 rows](../../results/pilot/stage1/) · [Stage 2A rows](../../results/pilot/stage2a/) · [Family manifest](../stage2/scenarios_part_a.json)

The runner's ledger opened this phase at $59.01 on Nebius. Its cumulative cap is $84.01, which allows about $25 more. It stops starting new requests $0.50 before that cap to allow for requests in flight. The $59.01 is project history across earlier runs. Your available account balance is shown in Token Factory. If needed, use **Top up** to bring it to $25. [Runner configuration](config.json) · [Nebius billing and top-up instructions](https://docs.tokenfactory.nebius.com/other-capabilities/billing-new)

The full protocol caps OpenAI at **$90 cumulative**, including the completed teacher run. The separate **$300** authorization applied to the teacher-only baseline. The first three tasks had already passed calibration and their $36.95 projection for the rest of the full protocol also fit under the original $90 limit at that time. [Saved calibration](../../results/pilot/stage3/calibration.json) · [Exact teacher-only configuration](../../results/pilot/stage3/teacher_solo_config.json)

## Resume on the experiment machine

1. Follow the AppWorld installation instructions in the main README. Use `.venv` for Loopy, `.venv-appworld` for AppWorld, and run `.venv-appworld/bin/python experiments/appworld_env_check.py` on a new machine. Look for `ENV GATE PASSED`. [AppWorld setup](../../README.md#experiments-on-appworld)
2. Set `OPENAI_API_KEY` and `NEBIUS_API_KEY` in the local, gitignored `.env`. Use an API key for a funded Nebius Token Factory project. The model IDs and endpoint are already in the configuration. OpenAI's standard rates per million Sol tokens were checked on Dec 2 at $2.00 for input, $0.10 for cached input and $10.00 for output. [Configuration](config.json) · [OpenAI pricing](https://developers.openai.com/api/docs/pricing)
3. On a fresh clone, restore the private trajectories at the repository root. The student archive supplies 92 version-1 trajectories across `results/pilot/stage1/raw_large/` and `results/pilot/stage2a/raw_large/`. Restore the 23 passing Sol version-1 trajectories under `results/pilot/stage3/raw_large/` from the original run as well. The local preflight checks the student archive. The builders also read the private Sol files.
4. From the repository root, run the local setup check. It reports missing inputs, settings and ledger headroom. On Windows use `.venv/Scripts/python.exe`. The command below sends no paid requests.

```sh
.venv/bin/python experiments/stage3/stage3.py preflight
```

To start paid work, run the launcher with Bash 5. It performs its own small provider pings, recognizes the completed 69 teacher tasks and continues into shared functions, checked notes and student trials. The four student workers run concurrently. Running the same command again after an interruption resumes from the saved rows and build state. [Launcher](run_stage3.sh)

```sh
bash experiments/stage3/run_stage3.sh
```

## When the student phase finishes

Look for `STAGE 3 FINISHED` in the console. The runner writes `results/pilot/stage3/analysis_stage3.json` and appends the run to `LOG.md`. The following command checks publishable result files for local home paths and prints nothing on success. Keep the private trajectories, notes and generated functions in the ignored `raw_large/` directories when sharing the summary. [Run log](../../LOG.md)

```sh
.venv/bin/python experiments/stage3/stage3.py privacy
```
