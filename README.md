# Loopy

Loopy is a course project for Columbia COMS E6998-007, "LLM Based Generative AI Systems" (fall 2026). It has two halves that share one Python package, `src/loopy`. The first is a **study**: when a small, cheap model keeps failing a task that comes back, a bigger model can do the task every time (rent), write the small model a checked note (coach), or write it a checked Python function to call (compile). We measured which form of help works, for which student, and at what cost, on the AppWorld benchmark with four teacher models. The second is a **personal assistant** you can run in a terminal or a browser. It was the live demo on Dec 7, 2026: a GLM-5.3 orchestrator hands web research and Notion work to MiniMax-M3.1-Flash specialists, keeps a local to-do list, and has an offline mode that needs no key.

<!-- RESULTS:BEGIN -->
## Results at a glance

Four teachers taught the same four student models on the same 23 AppWorld scenarios (69 tasks). Help was built on version 1 of each scenario and tested on versions 2 and 3. The table counts the 122 test tasks that a student had failed alone, in scenarios where it had also failed version 1 alone, and how many of them each teacher's help fixed.

| Teacher | Tasks it solved alone (of 69) | List price per task | Student failures fixed by its functions (of 122) | Fixed by its checked notes (of 122) |
| --- | ---: | ---: | ---: | ---: |
| GLM-5.3-Flash (stages 1 and 2A) | 65 | $0.022 | 99 (81%) | 37 (30%) |
| DeepSeek-V4.1-Flash (stage 3b) | 64 | $0.045 | 74 (61%) | 26 (21%) |
| Qwen3.8-27B (stage 3c) | 61 | $0.092 | 72 (59%) | 38 (31%) |
| GPT-6.2 Sol (stage 3) | 68 | $0.155 | 63 (52%) | 29 (24%) |

![Four teachers on the same 122 failed tasks: what each teacher's functions, checked notes and the generic note fixed; tasks passed alone against tasks fixed by its functions; and execution errors in the students' function runs](docs/figures/four-teachers.png)

- **A function beat a note with every teacher.** It fixed more failures, and over ten uses it was the cheaper of the two forms (label FUNCTION IS THE BETTER BUY with all four teachers, by a rule set before the runs). For the three weak students with GLM as the teacher, the function fixed 87 of 108 failed tasks, the checked note 27 and a generic note 12.
- **A note needs a stronger student.** With GLM as the teacher, a checked note fixed 18 of 26 failures of two middle-strength students, and the function 22. With the other three teachers and one middle-strength student, the same test was undecided.
- **Loading the function matters, not only what it says.** On the same 63 failed tasks, the checked note fixed 27, the function's code handed over as text 40, and the loaded function 48.
- **Teachers that solve about equally well do not teach equally well.** GPT-6.2 Sol solved the most tasks alone and costs seven times as much as GLM-5.3-Flash, and its functions fixed far fewer failures: 50 against GLM's 73 on the 82 failed tasks of the 15 scenarios where all four teachers built a function. DeepSeek and Qwen fixed fewer than GLM mostly because they built fewer functions (18 of the 23 scenarios; the 23 were chosen where GLM had built one).
- **Renting is harder to beat than notes.** Over ten uses the function cost 0.65 to 0.90 of renting the teacher at list prices, clearly below renting for two of the four teachers. At cached-input prices, renting Sol or Qwen directly was cheaper than either form of their help.
- **A student cannot tell when it will fail.** Its own forecast of failure, asked before every run, was at chance (0.51).

Every result is from one run per task and condition. Rerunning the identical generic note changed 14 to 24 of the 122 outcomes, so small gaps are within noise. These numbers are recounted from the committed rows by [`report/build/compute.py`](report/build/compute.py); the full account is the report, [`report/main.pdf`](report/main.pdf).
<!-- RESULTS:END -->

The final report is in [`report/`](report/README.md): the LaTeX source, the scripts that recount every number and draw every figure, and the PDF, [`report/main.pdf`](report/main.pdf). The slides are in [`docs/presentation/`](docs/presentation/). Every experiment in order is in [`EXPERIMENTS.md`](EXPERIMENTS.md). All runs together cost $140.04 at list prices ([`results/spend_ledger.jsonl`](results/spend_ledger.jsonl)).

## Quick start (5 minutes, no API key)

You need Python 3.11 or newer and Git. No GPU.

```bash
git clone https://github.com/HahaBill/loopy.git
cd loopy
python3.11 -m venv .venv                 # Windows: py -3.11 -m venv .venv
source .venv/bin/activate                # Windows, Git Bash: source .venv/Scripts/activate
python -m pip install -e ".[dev,research,browser]"

loopy                                    # the assistant, offline, in your terminal
python -m pytest -q                      # 665 passed, 6 skipped, about 110 seconds
```

In the chat, type `Add a task to buy burger buns`, then `Show my tasks`, then `Research how MCP connects to Notion`. Ctrl+Q quits. For the same chat in a browser, run `loopy --browser` and open [Loopy on this computer](http://127.0.0.1:8000).

These commands were run on the final branch on Dec 13, 2026, on Windows 11 with Python 3.11.9. The team also ran the project on macOS. There is no `requirements.txt`: dependencies are declared in [`pyproject.toml`](pyproject.toml), with the extras `dev` (tests), `research` (web research and Notion), `browser` (browser mode) and `analysis` (the report's figures and the notebook).

The step-by-step walkthrough, with expected output for every step, is [`docs/TUTORIAL.md`](docs/TUTORIAL.md). For graders, [`docs/rubric-map.md`](docs/rubric-map.md) lists where each rubric item is answered and how to check it.

## The demo: a personal assistant

Loopy is a personal assistant for conversation, planning, a local to-do list, web research and Notion. In the hosted setup you talk to full **GLM-5.3** on Nebius. GLM answers ordinary questions and delegates to a web research specialist or a Notion specialist. Both use **MiniMax-M3.1-Flash** inside the same app and share the current draft and selected page.

| Settings in `.env` | Default experience |
| --- | --- |
| None | Offline assistant with a persistent local to-do list. Research rehearsal uses recorded sources and temporary simulated pages. |
| `NEBIUS_API_KEY` | Full GLM-5.3 for chat. MiniMax-M3.1-Flash searches the live web through Exa’s hosted MCP. Preview pages are simulated and last for this chat. |
| `NEBIUS_API_KEY` and `NOTION_PARENT_PAGE_ID` | Live mode. Loopy uses Notion’s official hosted MCP to work with direct children of the configured parent page. |

For hosted use, copy `.env.example` to `.env` or pass `--env-file PATH` to use an existing file. For live pages, run `loopy notion login` and authorize Loopy in your default browser. The terminal, browser and research CLI reuse that sign-in. Web-only research works before sign-in in both hosted modes. To practice with temporary pages, run `loopy --mode preview`.

**Cost.** Offline mode costs nothing. In hosted mode each message is one or more paid calls to Nebius. The repository records no measured cost for a chat; the status panel shows the assistant's calls, tokens and cost for the session. The list prices our experiment configs recorded in November 2026 were $1.40 in and $4.40 out per million tokens for GLM-5.3 and $0.15 in and $0.60 out for MiniMax-M3.1-Flash. Web search goes through Exa's hosted MCP server, which takes searches without a key. The hosted commands need a paid key and were not run again for this README; the team last ran them for the class demo (`LOG.md`, Dec 6).

To use a model on your own machine, point Loopy at an OpenAI-compatible server, for example `loopy --model qwen3:8b --base-url http://localhost:11434/v1`. You can also pass a PydanticAI model such as `--model openai:<model-name>` with that provider's credentials. [PydanticAI model names](https://ai.pydantic.dev/models/)

### Try one conversation

Start with a dinner invitation or ask what you could serve. Then try these two messages in the same hosted chat.

> Hey, can you search a recipe for a great burger for two?

> Write the recipe to Notion as Saturday burgers

The research specialist returns a cited recipe. The Notion specialist creates the named page from that recipe and reads back its title, contents and links. You can also ask in one turn, **“Find me a great burger recipe for two, save that to my Notion page.”** Type `/compact`, then ask **“What does that page say about the ingredients?”** to see Loopy retrieve the saved text.

Type `/context` to see how much conversation Loopy keeps word for word and how much space the rolling summary uses. With a 5% input buffer, automatic compaction starts when a request would exceed 66,500 estimated input tokens for GLM or 15,200 for MiniMax. Both reserve another 2,200 tokens for a reply.

Tell Loopy who the answer is for. For example, ask for an introduction to perceptrons with an example you can work through on paper. Then say “Save your findings to Notion, call it AI COMS4701: Perceptron.” Open the link in the reply to read the saved lesson. Expand **Activity details** in chat to inspect the searches and Notion readback.

To make a page directly, describe what it should contain or paste a single message with the title and Markdown. Tables, checklists and fenced code become editable Notion blocks.

To try Loopy offline, enter `Add a task to buy burger buns`, then `Show my tasks`. Use the returned ID in a command such as `Mark task 1 done`. These commands run locally without a model call. The list persists across chats and restarts in your user's SQLite database. In a hosted conversation, task details shown in chat can be included in the history sent to the assistant model on a later turn. For a keyless research rehearsal, try `Research how MCP connects to Notion`.

More on the demo:

- [`demo/README.md`](demo/README.md): launch commands and the four-minute script. [`demo/sample_inputs.json`](demo/sample_inputs.json): inputs with expected results.
- [`docs/notion-research-demo.md`](docs/notion-research-demo.md): live setup, how the assistant routes a request, and how the context window slides. [Agent workflow](docs/notion-research-demo.md#how-the-assistant-works) · [Formatted page example](docs/notion-research-demo.md#create-a-formatted-page)

## The study behind the assistant

Loopy began as a project on recurring tasks. Its AppWorld experiments compare three ways to handle a task that a smaller model struggles with.

| Strategy | How the next task runs |
| --- | --- |
| Rent | A frontier model handles each request. |
| Coach | The smaller model follows a written skill from the teacher. |
| Compile | The smaller model calls a parameterized Python function derived from the teacher's successful run. |

MiniMax-M3.1-Flash recovered **30 of 34 eligible held-out AppWorld tasks** when given a function built by **GLM-5.3-Flash**. These were tasks MiniMax had failed alone, in scenarios where it also failed the development version and a function was available. The demo guide gives this result as the reason for pairing these two model families ([why these models](docs/notion-research-demo.md#research-evidence)). [Results](results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Evaluation protocol](experiments/stage2/PROTOCOL_PART_A.md)

The personal assistant uses a different form of teaching. Full GLM-5.3 writes a reusable JSON playbook for web research. After an invalid tool selection, GLM can give MiniMax one correction for that turn based on the validation problem and the offered tool schemas. Learning new executable skills during chat and choosing rent, coach or compile adaptively are goals of the original research proposal. [Example playbook](docs/examples/notion-glm-playbook.json) · [Project proposal](docs/proposal-2026-10-26.pdf) · [What changed since the proposal](docs/ta-feedback.md)

The project asks how many repeats pay back the cost of teaching, which failures a note or function can fix, and whether a per-task controller could outperform a fixed strategy. The experiments grade the final AppWorld state and track cost per solved task, latency and cloud calls. [Full study design](docs/full-study-design-2026-11-20.md)

## Experiments on AppWorld

Every stage has a protocol written before its run, a runner, committed result rows and an analysis. The index, one row per stage, is [`experiments/README.md`](experiments/README.md).

To check our numbers you need none of the setup below: skip to [Recompute every analysis](#recompute-every-analysis-no-key-no-cost). It needs no key and no AppWorld.

### Set up AppWorld and check it (no model, no cost)

AppWorld pins pydantic 1 and the app needs pydantic 2, so AppWorld lives in its own environment next to the app's. The agent loop (`src/loopy/agent/react.py`) talks to it through a small bridge (`src/loopy/eval/bridge.py`).

```bash
python3.11 -m venv .venv-appworld
.venv-appworld/bin/pip install appworld            # Windows: .venv-appworld\Scripts\pip
.venv-appworld/bin/appworld install
.venv-appworld/bin/appworld download data --root .  # 178 MB into ./data (gitignored)

.venv-appworld/bin/python experiments/appworld_env_check.py   # no model, no cost; must end with ENV GATE PASSED
python -m pytest  # now includes the end-to-end bridge tests
```

On Windows the Python is `.venv-appworld/Scripts/python.exe`. The check turns on Python's UTF-8 mode by itself there (the same as `PYTHONUTF8=1`), because without it three of AppWorld's own unit tests fail on a Windows code page. AppWorld's code-execution timeout also needs a small shim on Windows (`src/loopy/eval/appworld_win_compat.py`), applied automatically. The check runs AppWorld's own unit tests and reference solutions with the shim, so run it once per machine before trusting results.

The four install lines download a package and the data. They were not run again for this README. The check itself was run on Dec 13, 2026 against an existing install and passed: 138 of 138 unit tests, 147 of 147 reference solutions, and 0 of 57 tasks passed by doing nothing. Earlier passing reports are in [`results/env_gate/`](results/env_gate/). Details on the data: [`docs/DATA.md`](docs/DATA.md).

### Run a stage (needs keys and money)

Model keys go in `.env` (copy `.env.example`). Every run appends a line to `results/pilot/<run>/runs.jsonl`, and every command is a row in [`LOG.md`](LOG.md). Costs below are what our runs spent at list prices, summed from the spend ledger. None of these was run again for this README.

| Stage | Question | Command | Run by | Cost |
| --- | --- | --- | --- | ---: |
| Pilots 1 and 2 | Does the pipeline work? Does the form of help depend on the student? 9 `dev` tasks. | `experiments/pilot/run_arm.py`, `build_skills.py`, `build_coach_checked.py` ([commands](experiments/pilot/README.md)) | Alfredo, Nov 20 | $0.82 and $1.65 |
| Stage 1 | Note or function, for five students of different strength? 30 `test_normal` scenarios. | `bash experiments/stage1/run_stage1.sh`, then `bash experiments/stage1/run_control.sh` | Alfredo, Nov 22 to 23 | $40.98 |
| Stage 2B | Is it the code, or having it loaded? | `bash experiments/stage2/run_part_b.sh` | Alfredo, Nov 24 | $4.09 |
| Stage 2A | Does the note catch up for middle-strength students? | `bash experiments/stage2/run_part_a_screen.sh`, then `bash experiments/stage2/run_part_a_gate2.sh` | Alfredo, Nov 25 | $11.38 |
| Stage 3 | The same with an expensive teacher, GPT-6.2 Sol. | `bash experiments/stage3/run_stage3.sh` | Bill, Dec 2 | $34.52 |
| Stage 3b | The same with DeepSeek-V4.1-Flash as the teacher. | `LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json bash experiments/stage3/run_stage3.sh` | Harsh, Dec 3 | $20.08 |
| Stage 3c | The same with Qwen3.8-27B as the teacher. | `LOOPY_STAGE3_CONFIG=experiments/stage3c/config.json bash experiments/stage3/run_stage3.sh` | Harsh, Dec 5 | $26.42 |

Reproduction limits, in short:

- **Spend caps are cumulative, and two configs still have room under them.** Each runner checks the committed ledger ($123.88 on Nebius, $16.16 on OpenAI) against the cap in its config. The pilot, stage 1, stage 2 and stage 3b configs are used up on Nebius, so their runners stop at once. Stage 3c's config has about $19 left under its Nebius stop, and stage 3's has about $69 under its OpenAI stop: with keys and the private files in place those two launchers would start, beginning with paid pings of under a cent each. `python experiments/stage3/stage3.py preflight` (without `--ping`) prints what is left under each stop and sends nothing. To spend more, raise `ledger_caps_usd` in the stage's own config and note it in `LOG.md`; a copy of a config is a new experiment to the stage 3 launcher and must set its own `name` and `teacher`. The assistant is not an experiment and is not under these caps (its requests are bounded by token limits); the paid example in `docs/examples/` is held to the stage 3c stop and writes to the ledger.
- **Finished runs are skipped.** A clean replication needs a new run name.
- **Later stages need private files.** Stages 2A, 2B, 3, 3b and 3c build on trajectories and functions that AppWorld's license keeps out of the public repository. The pilots and stage 1 start from nothing.
- **Models and prices move.** Ids, endpoints and prices are in each `config.json` with the date they were read. One stage 2A student was withdrawn by the provider on Nov 27.

The tutorial walks through the pilot, the cheapest stage, end to end: [`docs/TUTORIAL.md`](docs/TUTORIAL.md#103-one-stage-end-to-end-the-pilot). The limits in full: [`experiments/README.md`](experiments/README.md#running-a-stage-again-needs-keys-and-money).

Stage 3 tested GPT-6.2 Sol both alone and as a teacher for four students. [Final report and cost comparison](results/pilot/stage3/FINAL_REPORT.md) · [Teacher-only baseline](results/pilot/stage3/README.md#teacher-only-baseline) · [Stage 3b report](results/pilot/stage3b/FINAL_REPORT.md) · [Stage 3c report](results/pilot/stage3c/FINAL_REPORT.md)

### Recompute every analysis (no key, no cost)

These read the committed rows only. They need the app's environment, not AppWorld. All were run on Dec 13, 2026.

```bash
python experiments/stage2/posthoc/recount_part_a.py          # stage 2A, independent recount
python experiments/stage2/posthoc/recount_part_b.py          # stage 2B, independent recount
python experiments/stage2/part_a_gate2.py analyze --out build/recheck/part_a.json
python experiments/stage3/stage3.py analyze --out build/recheck/stage3.json
LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json python experiments/stage3/stage3.py analyze --out build/recheck/stage3b.json
LOOPY_STAGE3_CONFIG=experiments/stage3c/config.json python experiments/stage3/stage3.py analyze --out build/recheck/stage3c.json
python experiments/stage3/posthoc/teacher_solo.py            # the Sol and GLM solo runs, task by task
python experiments/stage1/posthoc/crosstab.py                # stage 1, per student
python experiments/stage1/ledger_vs_rows.py --out build/recheck/ledger_vs_rows.json
python experiments/pilot/analyze.py --run-name standin1 --small-model qwen3-30b-a3b --cloud-model glm-5.3-flash --no-write
```

On Python 3.11, the version the stages ran on, each `--out` file is byte for byte equal to the committed analysis file of its stage: `cmp build/recheck/stage3.json results/pilot/stage3/analysis_stage3.json` prints nothing. From Python 3.12 on, sums of floats are rounded differently and some numbers differ in their last digits (below 1e-14; checked on 3.12), so `cmp` reports a difference there. `python experiments/stage3/stage3.py verify-result --out results/pilot/stage3/analysis_stage3.json` computes the result again and compares it to nine significant digits on any version; it prints nothing when the file is the result of the rows. `build/` is ignored by git. The scripts refuse to overwrite a result, so delete `build/recheck/` before a second pass.

The report has its own recount of every number, `report/build/compute.py`, and [`notebooks/results_walkthrough.ipynb`](notebooks/results_walkthrough.ipynb) runs it and shows the main tables and figures. See [`report/README.md`](report/README.md).

## Repository map

```text
loopy/
  README.md              this page
  EXPERIMENTS.md         every experiment in order, with its result and files
  LOG.md                 append-only research log: every command that was run, by whom and why
  CLAUDE.md              the team's working rules and the pilot plan of November 2026
  pyproject.toml         dependencies, extras and the `loopy` command
  .env.example           settings template; copy it to .env
  LICENSE                MIT

  src/loopy/             the shared implementation
    cli.py               entry point of the `loopy` command
    app/                 the terminal app (tui.py) and the browser server (browser.py)
    agent/               assistant.py: one conversation. react.py: the agent loop used on AppWorld.
                         llm.py: one model request with its cost. tasks.py: the local to-do list.
                         offline.py: the built-in offline model.
    research/            web research and Notion: the workflow, the MCP clients, Notion sign-in,
                         page authoring and checking, context compaction
    skills/              coach.py (notes), compile.py (functions), teach.py (teacher requests)
    eval/                the AppWorld bridge and its Windows shim, the run log and spend ledger,
                         the demo grader
    demo/                the real-app demo: tasks, an in-memory Todoist, the sandbox, the pipeline

  demo/                  how to launch the demo, and sample_inputs.json
  experiments/           one folder per stage: protocol, config, runner, analysis (index: README.md)
    appworld_env_check.py   the no-cost environment check
    pilot/               the runners every stage reuses: run_arm.py, build_skills.py, build_coach_checked.py
    stage1/ stage2/ stage3/ stage3b/ stage3c/
    demo/                the real-app demo harness: acceptance.py, run_demo.py, grade_example.py
  results/               what the runs wrote
    env_gate/            environment check reports
    pilot/<run>/         runs.jsonl and teach.jsonl (one row per run and per build), meta_*.json
                         (command, commit, settings, hashes), analysis_*.json, FINAL_REPORT.md
    pilot/functions_encrypted/   the stage 1 functions, encrypted
    spend_ledger.jsonl   every paid request, all stages
  report/                the final report: LaTeX source, build scripts, main.pdf
  notebooks/             results_walkthrough.ipynb: the main numbers and figures from the rows
  docs/
    TUTORIAL.md          step-by-step walkthrough
    notion-research-demo.md   the assistant: setup, four-minute script, how it works
    DATA.md              how to get AppWorld's data, the splits, the license rule
    ta-feedback.md       the TA's feedback and what changed since the proposal
    rubric-map.md        where each rubric item is answered, and what is not done
    proposal-2026-10-26.pdf   the final proposal
    full-study-design-2026-11-20.md, paper-direction-2026-11-20.md   dated design notes
    presentation/        the slides shown on Dec 7 (pptx and pdf)
    lit/                 literature review, verified references, one note per paper read
    figures/ examples/   diagrams of the assistant, an example playbook
  tests/                 36 test files; no paid calls, no key needed
  data/                  not in the repository: AppWorld's data goes here after the download (see docs/DATA.md)
```

## Configuration

Settings are read from `.env` in the folder you start Loopy from, or from `--env-file PATH`. Copy [`.env.example`](.env.example) and fill in what you need. With empty values Loopy starts offline. **Never commit `.env`.** Git ignores it, and no key belongs in a config, a log or a result file.

| Setting | What it does |
| --- | --- |
| `NEBIUS_API_KEY` | Nebius Token Factory key. Hosted chat (GLM-5.3) and the specialists (MiniMax-M3.1-Flash). Also every experiment model on Nebius. |
| `OPENAI_API_KEY` | Only for stage 3's teacher. A project key with a spend limit is enough. |
| `NOTION_PARENT_PAGE_ID` | With the Nebius key set, this existing Notion page selects live mode. Run `loopy notion login` once. |
| `LOOPY_MODEL`, `LOOPY_BASE_URL`, `LOOPY_API_KEY` | Optional: another assistant model, or an OpenAI-compatible endpoint. |
| `LOOPY_TEACHER_MODEL`, `LOOPY_STUDENT_MODEL`, `LOOPY_STUDENT_BASE_URL`, `LOOPY_STUDENT_API_KEY` | Optional: other research teacher and worker models. The worker needs native tool calls. |
| `LOOPY_TASKS_PATH` | Optional: the file for the local to-do list. The default is your user data folder. |
| `LOOPY_APPWORLD_PYTHON` | Optional: AppWorld's Python, if it is not in `.venv-appworld`. |

Two more variables are set in the shell, not in `.env`: `LOOPY_STAGE3_CONFIG` picks the config for stages 3b and 3c, and `PYTHONUTF8=1` gives UTF-8 output when you redirect a command on Windows (the AppWorld check sets it by itself).

Command-line options: `loopy --help` and `loopy research --help`. The models, prices and limits of each experiment are in its `experiments/*/config.json`.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `loopy: command not found` | The environment is not active. | `source .venv/bin/activate` (Windows, Git Bash: `source .venv/Scripts/activate`), or call `.venv/bin/loopy` directly. |
| `Install the research dependencies with python -m pip install -e '.[research]'.`, or `ModuleNotFoundError` for `mcp` | The `research` extra is missing. | `python -m pip install -e ".[dev,research,browser]"` |
| `Install the browser renderer with python -m pip install -e '.[browser]'.` | The `browser` extra is missing. | The same install line. |
| `OSError: [Errno 10048] ... ('127.0.0.1', 8000)` or "address already in use" when starting `loopy --browser` | Port 8000 is taken, often by a second `loopy --browser`. The port is fixed. | Stop the other program and start again. |
| The assistant only says it is the built-in offline assistant | No key is set. | Expected offline. Set `NEBIUS_API_KEY` in `.env` for hosted chat. |
| "Connect your Notion workspace by running `loopy notion login`" | No Notion sign-in is stored, or it expired. | Run `loopy notion login` again and finish the consent screen within 10 minutes. |
| A Notion page is not found | Loopy only works with direct children of the page in `NOTION_PARENT_PAGE_ID`. | Check the 32-character id and the workspace you authorized. |
| Redirected output on Windows shows `?` in place of some characters | A redirected Windows console uses a legacy code page. `src/loopy/cli.py` prints `?` and keeps going. | Set `PYTHONUTF8=1` before the command. |
| The AppWorld check fails with `UnicodeEncodeError` on Windows | AppWorld writes a report in the Windows code page. The check reruns itself in UTF-8 mode, so this should only appear with an older copy of the script. | Update the repository, or run it with `PYTHONUTF8=1`. |
| 4 tests skipped: "AppWorld is not installed in .venv-appworld or its data is missing" | AppWorld is not set up. | Expected. Only the experiments need it. |
| `nebius.com: $123.88 already spent of the $5.00 cap. Stopping.` | The spend cap in the config is below the committed ledger total. | Raise `ledger_caps_usd` in a copy of the config and pass it with `--config`. Then run the same command again. |
| An analysis script ends with `FileExistsError` | The `--out` file exists. Results are never overwritten. | Pick a new file name or delete `build/recheck/`. |

Recovery steps for a stopped run, a failed AppWorld install and Notion sign-in are in the [tutorial](docs/TUTORIAL.md#troubleshooting-and-recovery).

## Known limitations

The study:

- One benchmark, AppWorld, and one scored run per task and condition. The same generic note, rerun in each stage, changed outcome on 14 to 24 tasks between runs (`EXPERIMENTS.md`), so small gaps are within noise.
- The 23 scenarios used from stage 2A on are the ones where GLM-5.3-Flash had built a working function. That selection favors GLM in the teacher comparison.
- Stages 3, 3b and 3c have one middle-strength student. The second one was withdrawn by its provider.
- The students' solo runs are reused from earlier stages. GPT-6.2 Sol ran at the provider's default temperature, because it accepts no temperature setting.
- Costs are list prices on the day of each run. At cached-input prices, renting GPT-6.2 Sol or Qwen3.8-27B directly was cheaper than either form of their help.
- Raw trajectories, notes and most functions are private because of AppWorld's license. The stage 1 analysis script checks rows against them and cannot be rerun from a public clone.
- Stage 3c's protocol was drafted on the day of its run and committed with the results. Its header still reads as a draft.
- Review findings in the harness code, fixed and still open, are listed in [`experiments/stage1/OPEN_REVIEW_FINDINGS.md`](experiments/stage1/OPEN_REVIEW_FINDINGS.md) and [`experiments/stage3/OPEN_REVIEW_FINDINGS.md`](experiments/stage3/OPEN_REVIEW_FINDINGS.md).

The assistant:

- Offline, it handles to-do commands and one recorded research example. Open-ended chat needs a hosted or local model.
- It does not choose between renting, a note and a function during a chat. That stays a goal of the proposal.
- Its reliability on the recipe and Notion workflow has not been measured.
- Notion work is limited to direct children of one parent page. The browser mode serves this computer only, on port 8000.
- The real-app demo harness has run only on its in-memory Todoist. A real Todoist backend was planned and is not in the repository, and no paid run of the harness is on file.

## Data and license

AppWorld's data is not in this repository. Download it with `appworld download data --root .` as shown above; [`docs/DATA.md`](docs/DATA.md) explains the splits and the scenario lists.

AppWorld's protected data is released under Apache 2.0 with one added requirement: a public copy of the data, or of anything derived from it, must be encrypted. Full trajectories, notes and functions therefore stay in `results/**/raw_large/` (gitignored). Only ids, counts, rates, tokens, dollars and timings are committed.

The 23 functions GLM-5.3-Flash wrote in stage 1 are published as an encrypted archive in [`results/pilot/functions_encrypted/`](results/pilot/functions_encrypted/README.md). The password is not in the repository; ask the authors. That README has the `openssl` command to open the archive and the one to add another teacher's functions.

Our own code and documents are under the [MIT license](LICENSE).

## Team and contributions

Alphabetical by family name. The three of us share the project grade.

- **Alfredo F. Frontera Del Valle** ([@AlfredoFFD](https://github.com/AlfredoFFD)): designed the study and each of its stages (stages 3b and 3c reuse the design of stage 3 with another teacher) and wrote the protocols of the pilots and stages 1, 2A, 2B, 3 and 3b; built the agent loop on AppWorld, the note and function builders, and the experiment harness with its spend ledger and guards; ran the pilots and the core experiments (stages 1, 2A and 2B); wrote the analysis and recount scripts, the literature review, the real-app demo harness (tasks, sandbox, grader), the final report and its build system, and the study's slides.
- **Harsh Kumar** ([@HarshKumar3014](https://github.com/HarshKumar3014)): ran stage 3b (DeepSeek-V4.1-Flash as the teacher) and stage 3c (Qwen3.8-27B as the teacher) on his own account, and adapted stage 3's protocol for stage 3c.
- **Ton Hoang Nguyen, Bill** ([@HahaBill](https://github.com/HahaBill)): built the terminal and browser application and the personal assistant shown in the live demo (GLM-5.3 orchestration, web research through Exa, Notion through its hosted MCP server, context compaction, the local to-do list), with its tests; proposed the Sol, DeepSeek and Qwen teachers; ran stage 3 (GPT-6.2 Sol as the teacher) and wrote its teacher-alone analysis; wrote the result reports of stages 3, 3b and 3c, including the comparison of how the teachers wrote their functions; repository owner.

## Use of AI tools

The authors designed the study and its protocols, chose the models, set every spending limit and interpreted the results. We used AI coding assistants (Claude Code and Codex) to carry out that design: to write and review code, to run and monitor the experiments under our protocols, to recount results, and to help draft the protocols, the documentation and the report, which the authors then revised. The authors approved the protocols (stage 3c ran on a draft), checked the numbers against the result files, and are responsible for all of the content.

## Acknowledgments

We thank Himanshu Jhawar, our TA, for his feedback on the proposal, and the course staff of COMS E6998-007. The study is built on the AppWorld benchmark. The app is built with PydanticAI and Textual, and the demo uses the hosted MCP servers of Exa and Notion. Models ran through Nebius Token Factory and the OpenAI API on the authors' own accounts.

## References

- Trivedi et al. (2024). *AppWorld: A Controllable World of Apps and People for Benchmarking Interactive Coding Agents.* ACL.
- Wang, Mao, Fried, Neubig (2025). *Agent Workflow Memory.* ICML.
- Zhang et al. (2025). *Agentic Context Engineering (ACE).*
- Yang et al. (2026). *Better Harnesses, Smaller Models: Building 90% Cheaper Agents via Automated Harness Adaptation.*
- Lei & Huang (2026). *TACIT-Switch: Cost-Aware Model Escalation for LLM Agents.*
- Wang et al. (2026). *Not All Skills Help: Measuring and Repairing Agent Knowledge.*
- Ming et al. (2026). *When to Compile a Computer-Use Agent? Measuring Payback and Making Compilation Decisions for Token Efficiency* (PACE). arXiv:2610.02932. The closest prior work: it compares renting with compiling.
- Lotker, Patt-Shamir, Rawitz (2012). *Rent, Lease or Buy: Randomized Algorithms for Multislope Ski Rental.* SIAM J. Discrete Math.
- Purohit, Svitkina, Kumar (2018). *Improving Online Algorithms via ML Predictions.* NeurIPS.

The full, verified list is in [`docs/lit/refs.json`](docs/lit/refs.json) and in the report's bibliography ([`report/refs.bib`](report/refs.bib)). The reading notes are in [`docs/lit/`](docs/lit/).

## License

[MIT](LICENSE)
