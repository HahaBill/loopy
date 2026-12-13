# Data

AppWorld's data goes into the folder `data/` at the repository root, on your machine only. Nothing in that folder is
committed. (This page is in `docs/` and not in `data/` because AppWorld's download replaces the whole folder.)
The experiments need the data. The assistant and the test suite do not.

## Get the data

AppWorld lives in its own virtual environment, because it pins pydantic 1 and the app needs pydantic 2.
From the repository root:

```bash
python3.11 -m venv .venv-appworld                    # Windows: py -3.11 -m venv .venv-appworld
.venv-appworld/bin/pip install appworld              # Windows: .venv-appworld/Scripts/pip
.venv-appworld/bin/appworld install
.venv-appworld/bin/appworld download data --root .   # about 178 MB, written to ./data
```

These four commands download from PyPI and from AppWorld's servers. The team ran them on its own machines
(Windows and macOS) in November and December 2026. They were not run again when this page was written. The study used AppWorld
0.1.3.post1 with data version 0.1.0. Both are written into every environment check report
(`results/env_gate/*.json`).

After the download this folder contains `api_docs/`, `base_dbs/`, `datasets/`, `tasks/`, `LICENSE`,
`README_BEFORE_SHARING.md` and `version.txt`. There is no preprocessing step. The harness reads the folder as
AppWorld wrote it, through `src/loopy/eval/bridge.py`.

## Check the install (no model, no cost)

```bash
.venv-appworld/bin/python experiments/appworld_env_check.py                        # macOS, Linux
PYTHONUTF8=1 .venv-appworld/Scripts/python.exe experiments/appworld_env_check.py   # Windows, Git Bash
```

It must end with `ENV GATE PASSED`. The check runs 138 of AppWorld's own unit tests, solves the 147 `train`
and `dev` tasks with the benchmark's reference solutions, and confirms that doing nothing passes none of the
57 `dev` tasks. It writes a report to `results/env_gate/`.

Two things to know on Windows, both seen on Dec 13, 2026 with an existing AppWorld install:

- The check runs itself in Python's UTF-8 mode, so `PYTHONUTF8=1` in the line above is optional. Without UTF-8
  mode AppWorld writes its evaluation report in the Windows code page and three of its unit tests fail with
  `UnicodeEncodeError`.
- The result appears after about three minutes. The process then took about five more minutes to exit. The
  report is already written by then, so you can wait or press Ctrl+C.

Passing reports from the team's machines are committed: `results/env_gate/20261119_235440.json` (Windows) and
`results/env_gate/20261202_110244.json` (macOS).

## Which split is used for what

| Split | Tasks | Scenarios | Used for |
| --- | ---: | ---: | --- |
| `train` | 90 | 30 | The environment check only. |
| `dev` | 57 | 19 | The environment check, the smoke run, and pilots 1 and 2. |
| `test_normal` | 168 | 56 | Stages 1, 2A, 2B, 3, 3b and 3c. |
| `test_challenge` | 417 | 139 | Not used. |

A scenario is one kind of task. Each scenario has three versions, with ids such as `a30375d_1`, `a30375d_2`
and `a30375d_3`. In every stage, help is built on version 1 and tested on versions 2 and 3.

The team's rule was to tune prompts on `dev` only and never look at test tasks while tuning (`CLAUDE.md`).

The counts come from the id lists in `data/datasets/*.txt`. The split of each experiment is the `split` field
of its config (`experiments/pilot/config.json`, `experiments/stage1/config.json`, `experiments/stage2/*.json`,
`experiments/stage3*/config.json`).

## Which scenarios

Scenarios were drawn by a seeded rule, not picked by hand. The lists are committed and hold ids and
difficulty levels only.

| File | What it lists | Rule |
| --- | --- | --- |
| `experiments/pilot/scenarios.json` | 3 `dev` scenarios, 9 tasks | One per difficulty level. Seed text `loopy-pilot-scenarios-v1`. |
| `experiments/stage1/scenarios.json` | 30 `test_normal` scenarios, 90 tasks | 10 per difficulty level. Seed text `loopy-stage1-scenarios-v1`. |
| `experiments/stage2/scenarios_part_a.json` | 23 of those 30, 69 tasks | The scenarios where the stage 1 teacher built a working function. Used by stages 2A, 2B, 3, 3b and 3c. |

Each file records its seed, its seed text, the rule and every candidate id. With the data installed you can
draw the lists again and compare. Both commands call no model. They were run on Dec 13, 2026 and gave the
same scenarios in the same order as the committed files.

```bash
python experiments/pilot/select_scenarios.py --out build/recheck/pilot_scenarios.json
python experiments/pilot/select_scenarios.py --split test_normal --seed-text loopy-stage1-scenarios-v1 --n 30 \
    --out build/recheck/stage1_scenarios.json
```

Run them with the app's environment (`.venv`), not AppWorld's. `build/` is ignored by git.

## License rule

AppWorld's protected data is released under Apache 2.0 with one added requirement: a public copy of the data,
or of anything derived from it, must be encrypted. The exact sentence is in `data/LICENSE` after the download.

What this means here:

- Task text, trajectories, and the notes and functions the teachers wrote are never committed in plain text.
- Full runs stay in `results/**/raw_large/`, which git ignores.
- The committed result files hold ids, counts, rates, tokens, dollars and timings only.
- The 23 functions GLM-5.3-Flash wrote in stage 1 are published encrypted. See
  [`results/pilot/functions_encrypted/README.md`](../results/pilot/functions_encrypted/README.md) for how to open them.

`.gitignore` ignores everything under `data/`. Please do not force-add anything from it.
