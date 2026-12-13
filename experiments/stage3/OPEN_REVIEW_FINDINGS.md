# Stages 3, 3b and 3c: review findings (Dec 13, 2026)

An automated code review runs before each push. On the push that put all stages on one branch it raised, in two
rounds, the findings below about the stage 3 runner, which stages 3b and 3c also use. Items 1 to 7 were first
written up here as open and then fixed the same day. One item is still open.

The fixes came after the experiments. No run and no build was made again, and no result file changed: each stage's
`analysis_stage3.json` still rebuilds byte for byte from its rows (the commands are in `README.md`, "Recompute every
analysis"). The code each run used is still in the history: every row names its commit (`git_commit`), and every
run's meta file holds the hashes of the scripts it ran.

## Still open

| # | Where | Finding | Effect on the results on file |
|---|---|---|---|
| 8 | `docs/examples/live_coach.py` | This example of the assistant's teacher hint sends a few hosted requests that are not written to the spend ledger. | It is an example outside the experiments, added on Dec 13. No reported cost includes it. |

## Fixed on Dec 13, 2026: the runner

| # | Where | Finding | What changed | Test |
|---|---|---|---|---|
| 1 | `run_stage3.sh`, the stop | `kill 0` signalled the whole process group. Started from a launcher without job control, that group also holds the launcher and its other jobs. | Every long command now runs through `started` (`experiments/stage3/jobs.sh`), which remembers its process id. A stop signals only those ids: the command in front and each student worker, which stops its own command. | `tests/test_stage3_stop.py` sends a real TERM to a runner that shares its group with an unrelated job, and runs the whole launcher with stand-in commands. |
| 2 | `stage3.py preflight --ping` | The reserve under the provider's stop was checked once, and the ping budgets were made without it, so a ping could be sent after the cutoff. | `ping_budget` carries the reserve and reads the ledger before each ping. A ping whose provider has reached the stop is not sent. | `test_a_ping_is_not_sent_once_the_stop_less_its_reserve_is_reached` |
| 3 | `experiments/pilot/run_arm.py`, restart | A start that stopped after a run's trajectory was written and before its row was appended left the task skipped until a person recovered the row. | The trajectory is written whole or not at all, and it holds the row. The next start restores the row from it and does not run the task again. A file that cannot be read as that run's is still left for a person. | `tests/test_run_arm_restart.py` |
| 4 | `run_stage3.sh`, the last step | A result file on record was accepted after a check of its structure only, so another stage's file would have been reported as this run's. | `stage3.py verify-result` also compares the teacher, the hash of the config and the number of runs, and prints why a file is refused. The launcher reports that reason and stays incomplete. | `test_each_stage_result_on_file_is_its_own_and_not_another_stages`, `test_the_launcher_does_not_report_a_result_that_is_not_this_runs` |
| 5 | `stage3.py preflight` | A hosted model with no prices in its config entry was accepted. Its requests would have cost $0 on every row, and no spending stop would have seen them. | The preflight refuses a hosted teacher or student without a price above 0 for input and for output. | `test_a_hosted_model_needs_both_prices_and_every_stage_config_has_them` |
| 6 | `experiments/pilot/build_skills.py`, `build_coach_checked.py` | A paid teacher reply reached the disk only after its check reported an interruption. A worker killed during the check made the restart buy the reply again and left the first one's cost off the build's row. | Both builders save the build's state as soon as a reply is paid for and again after each verdict (`save_checkpoint` in `src/loopy/skills/teach.py`). A restart checks the saved reply again and buys nothing. | Two tests in `tests/test_note_build_fixes.py` kill a build inside its check and restart it. Both fail without the fix. |
| 7 | `stage3.py`, calibration | The 20% rule on replies cut by the output limit counted the steps and left out the forecast. | The forecast and any reply that was paid for and never became a step now keep their finish reason (`src/loopy/agent/react.py`) and are counted. | `test_the_cut_off_share_counts_the_forecast_and_replies_that_never_became_steps` |

What these fixes do not cover:

- **Item 3.** A start that is killed before a trajectory is whole runs that task again. Both attempts are in the spend
  ledger; the row holds the second.
- **Item 6.** A request that is cut off by a kill is in the ledger and not in the build's row, because its cost is
  only known when it returns. A kill in the instant between a passed check and the build's row repeats that check
  (for a note, one more student run).
- **Item 7.** Trajectories written before this fix hold no finish reason for the forecast. Those forecasts are left
  out of the share and counted in `replies_without_a_finish_reason`. The three `calibration.json` files on record
  were written before the fix and keep their old field, `steps_cut_by_the_output_limit`.
- **Item 1.** The stop test ran on Git Bash on Windows. It runs wherever `bash` is installed.
- We did not go back to check whether a build row on file undercounts because of item 6. The study's total cost comes
  from the ledger, which records every request as it returns.

## Fixed on Dec 13, 2026: outside the runner

- `experiments/demo/run_demo.py`: a model whose config entry has no prices is refused. Without prices its requests
  would have cost $0 on our books and never reached the `--max-usd` stop.
- `stage3.py preflight`: looks for AppWorld's own folders (`data/tasks`, `data/base_dbs`), not only for a folder
  named `data/`.
- `report/build/compute.py`: uses the private trajectories only when every function run's file is present, and the
  recorded counts otherwise. Restoring the archive of solo runs creates the folders without those files.
- `notebooks/results_walkthrough.ipynb` and Figure 6 of the report: the axis no longer says that all three marks share
  one denominator (the generic note ran only in the scenarios a teacher could teach).
- `experiments/demo/run_demo.py`: a run that ends in a provider or setup error is recorded with no verdict, and the
  command then exits with a failure status. Before, it counted as a failed task.
- `src/loopy/demo/contract.py`: the comparison of an account with its seed counts copies, so a backend that leaves a
  second copy of a task after a reset no longer passes the acceptance check.
- `report/build/compute.py`: the error split is validated before the counts on record are replaced, and the study's
  spend counts ledger rows up to Dec 5, 2026, the day the last stage ran, so a later paid run does not change it.
- `docs/TUTORIAL.md`: `cp -n .env.example .env`, so an existing `.env` is never overwritten.
- The data guide moved from `data/README.md` to `docs/DATA.md`, because AppWorld's download replaces the whole `data/`
  folder.

The findings of earlier pushes are in [`experiments/stage1/OPEN_REVIEW_FINDINGS.md`](../stage1/OPEN_REVIEW_FINDINGS.md).
