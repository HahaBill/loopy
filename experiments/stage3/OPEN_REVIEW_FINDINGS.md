# Stages 3, 3b and 3c: review findings still open (Dec 13, 2026)

An automated code review runs before each push. On the push that put all stages on one branch it raised the four
findings below about the stage 3 runner, which stages 3b and 3c also use. They are **not fixed**: the experiments are
finished, and we did not want to change the runner after the fact. Each row says what was checked against the results
on file. None of them changes a reported number.

| # | Where | Finding | Effect on the results on file |
|---|---|---|---|
| 1 | `run_stage3.sh`, the Ctrl-C trap | `kill 0` signals the whole process group. Started from a non-interactive launcher, that group can include the launcher itself and unrelated jobs. | Only matters when a run is stopped by hand. The log has a `STAGE 3 FINISHED` row for each of the three stages (`LOG.md`, Dec 2, 3 and 5). |
| 2 | `stage3.py preflight --ping` | The provider's remaining reserve is checked once, and the ping budgets are then created without it, so a ping can be sent after the configured cutoff. | A ping is one short request, and every ping is a row in `results/spend_ledger.jsonl`. No run or build is affected. |
| 3 | `experiments/pilot/run_arm.py`, restart | If the process ends after a run's trajectory is written and before its row is appended to `runs.jsonl`, a restart skips that task, and the stage stays incomplete until the row is recovered by hand. | The completeness check passes for all three stages: `stage3.py analyze` reports `STATUS COMPLETE` for each (checked Dec 13). |
| 4 | `run_stage3.sh`, the last step | When an analysis file already exists, the launcher accepts it after a check of its structure that does not compare the teacher or the config. A file from another stage would be reported as finished. | Checked Dec 13: each stage's `analysis_stage3.json` is rebuilt byte for byte from its own rows with its own config (the commands are in `README.md`, "Recompute every analysis"). |

To do before any new run with this code: all four.

## Fixed on Dec 13, 2026, from the same review

- `experiments/demo/run_demo.py`: a model whose config entry has no prices is refused. Without prices its requests
  would have cost $0 on our books and never reached the `--max-usd` stop.
- `stage3.py preflight`: looks for AppWorld's own folders (`data/tasks`, `data/base_dbs`). The folder `data/` alone
  now exists in a fresh clone, because it holds our `data/README.md`.
- `report/build/compute.py`: uses the private trajectories only when every function run's file is present, and the
  recorded counts otherwise. Restoring the archive of solo runs creates the folders without those files.
- `notebooks/results_walkthrough.ipynb` and Figure 6 of the report: the axis no longer says that all three marks share
  one denominator (the generic note ran only in the scenarios a teacher could teach).

The findings of earlier pushes are in [`experiments/stage1/OPEN_REVIEW_FINDINGS.md`](../stage1/OPEN_REVIEW_FINDINGS.md).
