# Stages 3, 3b and 3c: review findings (Dec 13, 2026)

An automated code review runs before each push. On the push that put all stages on one branch it raised, in five
rounds, the findings below about the stage 3 runner, which stages 3b and 3c also use, about the demo harness and
about one example. Each round reviewed the fixes of the round before and raised about eight new findings, none of
them twice. Items 1 to 29 are fixed. **Items 30 to 33, from the fifth round, are open.**

The fixes came after the experiments. No run and no build was made again, and no result file changed: each stage's
`analysis_stage3.json` still rebuilds byte for byte from its rows on Python 3.11, the version the stages ran on
(the commands are in `README.md`, "Recompute every analysis"; item 26 says what differs on later versions). The
code each run used is still in the history: every row names its commit (`git_commit`), and every run's meta file
holds the hashes of the scripts it ran.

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

## Fixed on Dec 13, 2026: the third round

The review of the fixes above raised these. Some are about the new code, some are older.

| # | Where | Finding | What changed | Test |
|---|---|---|---|---|
| 9 | `stage3.py verify-result` (item 4) | The new check compared the teacher, the config and the number of rows. A changed outcome or build with the same number of rows still passed. | The result is computed again from the rows and builds on file and compared with the file as a whole (`result_differs`). It takes a few seconds. | `test_a_result_is_refused_when_the_rows_on_file_no_longer_give_it` |
| 10 | `stage3.py project` | Any `calibration.json` let the launcher go on to the paid runs, even an empty file or one that says it did not pass. | Only a file that holds a passed check of 3 teacher runs counts (`kept_calibration`). Anything else stops the launcher. | `test_only_a_calibration_file_that_says_it_passed_lets_the_stage_go_on` |
| 11 | `run_arm.py`, with the launcher's three tries | When a spending stop was already reached, each try wrote a `cost_cap` row with no request in it. Three such rows used up the task's repeats, and the task could never be run again. | A run that the stop ended before its first request paid nothing and is not a run: no trajectory, no row, the task stays to do (`paid_nothing`). | `test_a_run_the_spending_stop_ended_before_its_first_request_is_not_a_run` |
| 12 | `run_arm.py`, restoring a row (item 3) | The look for an existing row and the append were two steps. A task named twice, or two starts at once, could add the row twice. | One step under the file's lock (`append_jsonl_if_new` in `src/loopy/eval/runlog.py`). | `test_a_row_is_restored_once_for_a_task_named_twice_or_by_two_starts` |
| 13 | `run_arm.py`, writing a trajectory (item 3) | On a file system without hard links the fallback could let a second writer replace a finished trajectory. | The fallback creates the file only if its name is free. | `test_without_hard_links_a_trajectory_is_still_never_replaced` |
| 14 | `run_arm.py`, restart (item 3) | The check of the provider's cap came before the row was restored. If the last request used up the cap, the restart stopped there and the paid run stayed without its row. | Rows are restored first; restoring costs nothing. | `test_a_used_up_cap_does_not_keep_a_paid_run_without_its_row` |
| 15 | `build_skills.py`, `build_coach_checked.py`, `teach.py` | A teacher reply that is cut off is asked again with twice the output limit. When a spending stop interrupted that, the restart began at the first limit and paid for the same cut-off reply again. | The limit the reply had reached is kept in the build's state (`resume_limit`) and the restart asks at that limit (`start_limit` of `complete_uncut`). | Three tests in `tests/test_note_build_fixes.py` |
| 16 | `src/loopy/demo/pipeline.py` | An error from the judge's provider, after a task had run and its final state was read, lost the paid run. | The run is graded without the judge and kept, with the error (`grade_kept`). Its judged checks go to a person. The same for the check of a new function. | `test_a_judge_that_fails_does_not_lose_the_run_or_the_validation` |
| 17 | `src/loopy/demo/pipeline.py`, `experiments/demo/run_demo.py` | A run that the provider or the setup ended lost its verdict only in the row written to disk. In memory it could still count as a pass, start a paid function build, and show as a pass in the table. | Such a run has no verdict anywhere. Nothing is built on it, and the table says "error, run again". | `test_a_run_the_provider_ended_has_no_verdict_and_nothing_is_built_on_it` |
| 18 | `README.md`, `experiments/README.md` | Both said every runner stops at once because the ledger is above every cap. Stage 3c's config still has about $19 under its Nebius stop, and stage 3's about $69 under its OpenAI stop. | Both now name the two configs that have room, say what a launcher would send, and point to `stage3.py preflight` (no `--ping`), which sends nothing. | |

What these do not cover: with item 13, a stop in the middle of a write on a file system without hard links can leave a
cut trajectory under the real name; it is not read as a run and is left for a person. With item 11, a run stopped
after at least one paid request still gets its `cost_cap` row, as before, and counts as one of the task's repeats.

## Fixed on Dec 13, 2026: the fourth round

| # | Where | Finding | What changed | Test |
|---|---|---|---|---|
| 8 | `docs/examples/live_coach.py` | This example of the assistant's teacher hint sent two hosted requests that were not written to the spend ledger and were under no spending stop. (Open through three rounds.) | Each request is checked first: its dearest possible reply must fit under the example's own limit of 5 cents and under the study's latest Nebius stop (stage 3c's config). After it returns, its list-price cost is written to the ledger under the run `live_coach_example`. The example's logic is unchanged. | `tests/test_live_coach_example.py` (nothing is sent) |
| 19 | `run_arm.py` (items 3 and 12) | A second start could restore a run's row in the moment between the first start's trajectory and its own append, giving two rows for one paid run. | Every row this script writes goes through the one checked append (`append_jsonl_if_new`). | `test_the_first_start_and_a_second_start_write_one_row_between_them` |
| 20 | `experiments/demo/run_demo.py` | A provider stop in the demo's config (`ledger_caps_usd`) was not given to the budgets, so only `--max-usd` applied. | The budgets take the stop and its reserve from the config, and a request is sent only if its dearest case fits under them. | `test_the_demo_holds_a_provider_stop_from_the_config_before_the_request` |
| 21 | `stage3.py project` (item 10) | A passed `calibration.json` copied from another stage, for another teacher, still let the launcher go on. | The file counts only if this teacher's three calibration runs are on file with a result and their mean cost is the one the file records. | `test_each_calibration_on_record_is_a_passed_check_of_its_own_stage` |
| 22 | `report/build/compute.py` | A private trajectory without its `steps` was counted as a run that never called the function. | Such a file counts as missing, and the recorded counts are kept. | Checked by hand: the recount with the private files still matches. |
| 23 | `stage3.py preflight --ping` (item 2) | The ping's budget said 5 cents, but the request is sent with the model's full output limit; for the stage 3 teacher that is up to about 16 cents. | The check before the ping counts the whole output limit: the ping is sent only if its dearest reply fits under the stop less its reserve. | `test_a_ping_is_sent_only_if_its_dearest_reply_fits_under_the_stop` |
| 24 | `stage3.py`, a config under another name | The README said to raise a stop "in a copy of the config". The launcher refuses a copy of stage 3's config that does not set `name` and `teacher`. | The README and `experiments/README.md` now say to change the stage's own config, and why a copy is a new experiment. The error message says the same. | |
| 25 | `stage3.py write_once` | A calibration decision or an analysis could not be saved on a disk without hard links, after its runs were paid for. | One writer for both this and the trajectories (`write_text_once` in `src/loopy/eval/runlog.py`): where the disk cannot link, the file is created under its own name, only if that name is free. | `test_a_result_is_saved_even_where_the_disk_cannot_link` |

Item 25 also moved the fallback of item 13 into that shared writer.

## The fifth round: four fixed, four open

Fixed on Dec 13, 2026:

| # | Where | Finding | What changed | Test |
|---|---|---|---|---|
| 26 | `stage3.py verify-result` (item 9) | The new comparison asked for exact equality. From Python 3.12 on, the same rows give numbers that differ in their last digits, so a finished stage was reported as not finished there. | Numbers are compared to nine significant digits (`same_result`). Checked on Python 3.12: the three results on file differ from a rebuild by less than 1e-14 and pass. The documents now say that "byte for byte" holds on Python 3.11. | `test_the_same_result_on_a_newer_python_is_still_the_same_result` |
| 27 | `stage3.py`, calibration (item 7) | A reply with no finish reason was counted as a reply that was not cut, which lowers the share the 20% rule is about. With no finish reason at all the check passed. | Only replies with a known finish reason are counted, and a calibration with none stops the stage. | `test_a_reply_without_a_finish_reason_is_not_counted_as_not_cut` |
| 28 | `report/build/compute.py` (item 22) | A trajectory with an empty list of steps still passed as whole. | A trajectory must hold as many steps as its row counts, or it counts as missing. | Checked by hand: the recount with the private files still matches. |
| 29 | `src/loopy/demo/pipeline.py`, `run_demo.py` | The student's run with the function did not get the configured limit on tool output, so it saw more than its run alone. | The same limit is passed to both. | `test_the_student_with_the_function_gets_the_same_output_limit_as_alone` |

Open:

| # | Where | Finding | Effect on the results on file |
|---|---|---|---|
| 30 | `run_stage3.sh` | Two launchers started on the same results folder at the same time can both run the same task. One then fails to save its trajectory, and that request was paid twice. There is no lock on the folder. | Each stage was run by one launcher. To do before a new run: a lock on the results folder. |
| 31 | `build_skills.py`, `build_coach_checked.py`, `teach.py` (item 15) | A restart takes up a cut-off reply at the limit it had reached, but counts its tries at the ceiling from zero again. A build interrupted there can make up to five requests at the ceiling instead of three. | No build on file was interrupted inside a cut-off reply. |
| 32 | `experiments/demo/run_demo.py` | A model on an endpoint that is neither OpenAI nor Nebius is charged to the Nebius budget, so a spending stop set for that other provider would not apply. | The demo's config has only Nebius and OpenAI models. |
| 33 | `experiments/demo/run_demo.py` | When the check of a new function needs a person (a judged check with no judge), the candidate function and the state it left are not saved for that person. | The demo harness has not been run against the real app (see `experiments/demo/README.md`). |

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
