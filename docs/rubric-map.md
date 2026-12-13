# Where to find what the rubric asks for

A map for graders, human or automated: each item of the course's rubric for the code and tutorial, the files that
answer it, and a command that checks it where one exists. It also says what is not done. Everything here can be
verified from a fresh clone without an API key.

Three commands check most of this page:

```bash
python -m pip install -e ".[dev,research,browser,analysis]"
python -m pytest -q                      # 626 passed, 6 skipped (4 need AppWorld installed)
python report/build/compute.py           # recounts every number in the report from the committed rows
```

## Code quality

| Rubric item | Where | Check |
|---|---|---|
| Clean and organized code structure | One package, `src/loopy/`, shared by the assistant and the experiments: `app/` (terminal and browser), `agent/` (assistant, agent loop, model requests, to-do list), `research/` (web research and Notion), `skills/` (notes and functions), `eval/` (AppWorld bridge, run log, spend ledger, demo grader), `demo/` (real-app harness). Map: [`README.md`](../README.md#repository-map) | |
| Comprehensive documentation | [`README.md`](../README.md), [`docs/TUTORIAL.md`](TUTORIAL.md), [`docs/notion-research-demo.md`](notion-research-demo.md), a protocol and a README per experiment stage ([index](../experiments/README.md)), module and function docstrings | |
| Unit tests and error handling | 36 test files in `tests/`, no paid calls. Error handling examples: `src/loopy/cli.py` (missing extras, Notion sign-in, console encoding), `src/loopy/eval/bridge.py` (a crash inside AppWorld comes back as a failed step), the spending stops that end a run before its budget (`Budget` in `src/loopy/agent/react.py`, the ledger caps in `experiments/pilot/run_arm.py`) | `python -m pytest -q` |
| Code optimization | Context budgeting and compaction in `src/loopy/research/context.py`; every request priced from its tokens as it returns (`src/loopy/agent/llm.py`). No profiling work was done beyond that. | |

## Functionality

| Rubric item | Where | Check |
|---|---|---|
| Implementation of proposed features | Implemented: the agent loop on AppWorld (`src/loopy/agent/react.py`); the three ways to use a teacher, rent, coach and compile (`src/loopy/skills/`); the experiment harness with a spend ledger; the assistant with web research and Notion (`src/loopy/app/`, `src/loopy/research/`). **Not implemented:** the per-task picker among the three ways that the proposal planned. The report (Sections 4.7 and 6) says why and what it would need. | `loopy` (offline, no key) |
| Robust error handling | Tool calls are checked against the server's schema before they are sent, and a written page is read back before success is reported (`src/loopy/research/official_notion.py`, `workflow.py`). Runs that end in an infrastructure error are redone under a stated rule (`experiments/pilot/run_arm.py`). Known gaps in the runner are listed, not hidden: [`experiments/stage1/OPEN_REVIEW_FINDINGS.md`](../experiments/stage1/OPEN_REVIEW_FINDINGS.md), [`experiments/stage3/OPEN_REVIEW_FINDINGS.md`](../experiments/stage3/OPEN_REVIEW_FINDINGS.md) | `python -m pytest -q tests/test_official_notion.py tests/test_demo_sandbox.py` |
| Performance | Measured in the study, not tuned: a student's run with a function took 11 s and $0.009 on average against 43 s and $0.037 alone (report, Section 5.5). | `python report/build/compute.py` |
| Integration testing | End-to-end tests of the assistant (`tests/test_assistant.py`, `tests/test_research_workflow.py`, `tests/test_tui.py`), of the command line (`tests/test_research_cli.py`), of the AppWorld bridge (`tests/test_appworld_bridge.py`, skipped without AppWorld), and of the demo pipeline (`tests/test_demo_pipeline.py`); an opt-in live Notion round trip (`LOOPY_TEST_LIVE_NOTION=1`) | `python -m pytest -q` |

## Experiment results

| Rubric item | Where | Check |
|---|---|---|
| Reproducible experiments | Every stage has a config with model ids, prices and seeds, a runner, and the rows of every run and build in `results/pilot/<stage>/`. Rerunning a stage costs money and needs keys; recomputing every analysis does not. Limits are stated in [`README.md`](../README.md#run-a-stage-needs-keys-and-money). | The ten commands under "Recompute every analysis" in the README |
| Well-documented experimental setup | A protocol per stage, written before its run (stage 3c's was a draft, as the report says): `experiments/*/PROTOCOL*.md`. The log of every command: [`LOG.md`](../LOG.md). Data access and splits: [`data/README.md`](../data/README.md) | |
| Clear presentation of results | [`README.md`](../README.md#results-at-a-glance), [`EXPERIMENTS.md`](../EXPERIMENTS.md), the report ([`report/main.pdf`](../report/main.pdf)), a result report per later stage (`results/pilot/stage3*/FINAL_REPORT.md`) | |
| Analysis scripts and notebooks | Each stage's analysis code (`experiments/stage1/analyze_stage1.py`, `experiments/stage2/part_a_gate2.py`, `part_b.py`, `experiments/stage3/stage3.py`), independent recounts (`experiments/stage2/posthoc/`), the report's recount and figures (`report/build/`), and [`notebooks/results_walkthrough.ipynb`](../notebooks/results_walkthrough.ipynb) | `python report/build/compute.py` |

## Step-by-step tutorial

| Rubric item | Where |
|---|---|
| Clear installation instructions | [`README.md`](../README.md#quick-start-5-minutes-no-api-key), [`docs/TUTORIAL.md`](TUTORIAL.md) parts 1 to 4 |
| Environment setup guide | [`docs/TUTORIAL.md`](TUTORIAL.md) part 3 (the app), part 8 (keys and Notion), part 10.2 (AppWorld's own environment); [`.env.example`](../.env.example) |
| Usage examples and demonstrations | [`demo/README.md`](../demo/README.md), [`demo/sample_inputs.json`](../demo/sample_inputs.json), [`docs/TUTORIAL.md`](TUTORIAL.md) parts 5 to 9, with the output to expect |
| Troubleshooting guide | [`README.md`](../README.md#troubleshooting), [`docs/TUTORIAL.md`](TUTORIAL.md#troubleshooting-and-recovery) |

## What is not here

- AppWorld's task text, the run trajectories, and the notes and functions the teachers wrote. AppWorld's license
  allows public copies only in encrypted form. One teacher's functions are published encrypted
  (`results/pilot/functions_encrypted/`).
- A measured evaluation of the assistant. It was demonstrated; every reported number is from AppWorld.
- The per-task picker, and a real Todoist backend for the demo harness (it runs on an in-memory one).
