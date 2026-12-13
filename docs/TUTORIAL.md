# Tutorial: from a fresh clone to every result

Follow this page from top to bottom. Parts 1 to 7, 9 and 10.1 need no API key and cost nothing. Every command
in those parts was run on the final branch on Dec 13, 2026 (Windows 11, Python 3.11.9, Git Bash). Commands
that need a paid key or a download are marked, with the cost the repository records for them.

| Part | What you do | Needs | Cost | Time on our machine |
| --- | --- | --- | --- | --- |
| 1 to 4 | Install and run the tests | Python 3.11+, internet for `pip` | $0 | Install 73 s, tests about 100 s |
| 5 to 7 | Run the assistant offline, in the browser, and from the command line | nothing | $0 | A few minutes |
| 8 | Run the hosted assistant with web search and Notion | A Nebius key, a Notion account | Paid per message | 4 minutes for the script |
| 9 | Run the real-app demo harness on its built-in to-do app | nothing | $0 | Seconds |
| 10.1 | Recompute every analysis from the committed rows | nothing | $0 | Seconds per command |
| 10.2 | Install AppWorld and check it | A 178 MB download | $0 | About 3 minutes for the check |
| 10.3 | Run one stage end to end (the pilot) | A Nebius key, AppWorld | About $0.82 | About an hour |
| 10.4 | Run the other stages | Nebius and OpenAI keys, private files | $140.04 for everything we ran | Hours per stage |

## 1. Prerequisites

- **Python 3.11 or newer.** Check with `python3 --version` (macOS, Linux) or `py --version` (Windows).
- **Git.**
- **A terminal.** On Windows use Git Bash for this tutorial. The experiment runners are Bash scripts. The
  assistant itself also runs from PowerShell.
- **No GPU.** All models are hosted. The team ran everything on laptops (Windows 11 and macOS).
- **Disk.** The app's environment takes about 230 MB. AppWorld's data adds 178 MB if you do part 10.2.
- **Optional keys.** A Nebius Token Factory key for the hosted assistant and for experiments. An OpenAI key
  for stage 3 only. A Notion account for live pages. None is needed for the free parts.

## 2. Clone

```bash
git clone https://github.com/HahaBill/loopy.git
cd loopy
```

All commands below run from this folder, the repository root.

## 3. Create the environment and install

macOS and Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,research,browser]"
```

Windows, Git Bash:

```bash
py -3.11 -m venv .venv
source .venv/Scripts/activate
python -m pip install -e ".[dev,research,browser]"
```

Windows, PowerShell: use `.venv\Scripts\Activate.ps1` in place of the `source` line. You can also skip
activation and call `.venv\Scripts\loopy.exe` and `.venv\Scripts\python.exe` directly.

There is no `requirements.txt`. Dependencies are declared in `pyproject.toml`. The extras are:

| Extra | Adds | Needed for |
| --- | --- | --- |
| `dev` | pytest | the test suite |
| `research` | mcp, httpx, jsonschema, markdown-it-py, openai | web research and Notion, also the offline rehearsal |
| `browser` | textual-serve | `loopy --browser` |
| `analysis` | matplotlib, notebook, nbclient | the report's figures and `notebooks/results_walkthrough.ipynb` |

Check the install:

```bash
loopy --help
```

Expected first lines:

```text
usage: loopy [-h] [--model MODEL] [--base-url BASE_URL]
             [--mode {rehearsal,preview,live}] [--context-budget N]
             [--env-file PATH]

Start your personal assistant for chat, tasks, web research and Notion.
```

## 4. Verify with the tests

```bash
python -m pytest -q
```

Expected last line (the time varies):

```text
665 passed, 6 skipped in 116.46s (0:01:56)
```

The tests call no paid model and need no key. The terminal UI tests (`tests/test_tui.py`) wait on screen updates;
on a busy machine one of them can fail, and passes when that file is run again on its own.
The 6 skipped tests are expected: 4 need AppWorld (part 10.2)
and 2 are opt-in tests against the live Exa and Notion services. To see the reasons, run
`python -m pytest -q -rs`.

What the tests cover: the agent loop and the note and function builders (`test_react.py`, `test_skills.py`,
`test_teach_and_log.py`), the analysis code of every stage on made-up rows (`test_stage1_analysis.py`,
`test_stage2_*.py`, `test_stage3.py`), the assistant and its interfaces (`test_assistant.py`, `test_tui.py`,
`test_browser.py`, `test_research_*.py`, `test_notion_*.py`), and the real-app demo harness with its sandbox
and grader (`test_demo_*.py`).

## 5. Run the assistant offline

```bash
loopy
```

With no key set, Loopy starts with a built-in offline model. The screen shows the chat on the left and a
status panel on the right with the memory use, the mode (`rehearsal`), the models, and the assistant's calls,
tokens and cost (`$0 (local)` offline). The welcome text reads:

```text
What would you like to work on?

Your tasks stay on this machine. Try the recorded Notion research below. Set NEBIUS_API_KEY for open-ended chat and live web search.

  Add a task to review the proposal
  Research how MCP connects to Notion
  Save that to Notion

/context shows conversation memory. /compact summarizes earlier turns.
```

Type a message and press Enter. Ctrl+N starts a new chat. Ctrl+Q quits.

### 5.1 The local to-do list

Type these four messages, one at a time. The replies below are what Loopy printed for us on a new list.

```text
You:   Add a task to buy burger buns
Loopy: Added task #1 — buy burger buns

You:   Show my tasks
Loopy: #1 [ ] buy burger buns

You:   Mark task 1 done
Loopy: Completed task #1 — buy burger buns

You:   Show all my tasks
Loopy: #1 [x] buy burger buns
```

These commands run locally with no model call. The list is a SQLite file in your user data folder, so it is
still there after a restart, and the next task gets the next number. Set `LOOPY_TASKS_PATH` to keep the list
in another file.

### 5.2 The keyless research rehearsal

```text
You:   Research how MCP connects to Notion
```

Loopy hands the question to its research worker. Offline the worker is scripted and uses recorded sources.
Open **Activity details**, the line above the reply, to see the trace:

```text
Delegated to the web research worker · Scripted rehearsal student
Web MCP · search 1/2 · Research how MCP connects to Notion primary sources
  [1] Connect Notion to your AI assistant with MCP · https://developers.notion.com/guides/mcp/get-started-with-mcp
  [2] Supported tools in Notion MCP · https://developers.notion.com/guides/mcp/mcp-supported-tools
  [3] Build an MCP client for Notion · https://developers.notion.com/guides/mcp/build-mcp-client
```

The reply is a brief with three headings, **Findings**, **Supporting detail** and **Sources**. Each of the
first two sections ends with an `Evidence:` line that links a numbered source.

```text
You:   Save that to Notion as Release notes
```

The trace now shows:

```text
Delegated to the Notion worker · Scripted rehearsal student
Notion MCP · create page · Release notes
Notion MCP · read back title, body and source links
```

The reply repeats the saved text and ends with a page link such as
`memory://notion/d198fc74-a791-431c-971a-047e4036a7cb`. Offline pages are simulated and last for the chat.
The id is new each time.

More inputs that work offline: `Find Release notes in Notion` lists the page. `Archive that page` moves it to
the simulated Trash. A pasted message with a title and Markdown creates a formatted page; the example is in
[`demo/sample_inputs.json`](../demo/sample_inputs.json).

### 5.3 Conversation memory

```text
You:   /context
```

Trimmed output, from a chat with the six turns above:

```text
Personal assistant memory
Stored history  2,799 est. tokens
▓ Summary notes      0      0%
░ Verbatim chat  2,799    100%
Turns  0 folded · 6 kept verbatim
Compactions  0
...
Context budget  16,000 tokens
```

```text
You:   /compact
```

```text
Stored history  912 est. tokens
▓ Summary notes    912    100%
░ Verbatim chat      0      0%
Turns  6 folded · 0 kept verbatim
Compactions  1
Last compaction  6 turns folded with local excerpts
Prior notes + folded turns  2,799 → 912 note tokens
```

Offline the summary is built from local excerpts. In hosted mode a model writes it. The notes keep the page
link, so a later question about the page can read it again.

## 6. Run it in the browser

```bash
loopy --browser
```

Expected output:

```text
Serving 'python -m loopy.app.browser' on http://127.0.0.1:8000

Press Ctrl+C to quit
```

Open <http://127.0.0.1:8000>. It is the same chat as in the terminal, one chat per browser tab. We typed the
to-do commands and the research example of part 5 there and got the same replies. The server listens on this
computer only. The port is fixed at 8000. Stop it with Ctrl+C.

`loopy --browser` takes the same options as `loopy`, for example `loopy --browser --mode preview`.

## 7. The research workflow from the command line

```bash
loopy research --mode rehearsal "How does MCP connect to Notion?"
```

This runs one question with no chat window, publishes the brief to a simulated page and reads it back. It
finished in about 2 seconds here. Trimmed output:

```text
Loopy research · rehearsal
Scripted models, recorded Notion/MCP sources and temporary pages for this chat
Teacher  Scripted rehearsal teacher
Student  Scripted rehearsal student
Saved playbook  <your cache folder>/loopy/research/rehearsal-playbook.json

How does MCP connect to Notion?
Web MCP · search 1/2 · How does MCP connect to Notion? primary sources
  [1] Connect Notion to your AI assistant with MCP · https://developers.notion.com/guides/mcp/get-started-with-mcp
  ...
Notion MCP · create page · How does MCP connect to Notion?
Notion MCP · read back title, body and source links
...
Verified page  memory://notion/ab60993a-421b-407c-b3d6-a21b228b9768
```

To keep asking in the same session and to see the teacher's playbook:

```bash
loopy research --mode rehearsal --interactive --show-playbook "How does MCP connect to Notion?"
```

At the `Research ›` prompt, type `Save that to Notion as Release notes`, then `/context`, then `/quit`.

## 8. Hosted mode: the live demo

**Needs a paid key. Not run for this tutorial.** The team last ran it for the class demo of Dec 7, 2026; the
rehearsals are the Dec 6 rows of [`LOG.md`](../LOG.md).

What it costs: each message is one or more paid calls to Nebius. The repository records no measured cost for a
chat. The status panel shows the assistant's calls, tokens and cost for the session. The list prices the
experiment configs recorded in November 2026 were $1.40 in and $4.40 out per million tokens for GLM-5.3
(`experiments/pilot/config.json`) and $0.15 in and $0.60 out for MiniMax-M3.1-Flash
(`experiments/stage1/config.json`). Check the provider for current prices. Web search goes through Exa's hosted
MCP server, which takes searches without a key.

1. Copy the settings file and add your key. Never commit `.env`; git ignores it.

   ```bash
   cp -n .env.example .env     # -n: an .env you already have is left as it is
   # edit .env: NEBIUS_API_KEY=<your Nebius Token Factory key>
   ```

2. For hosted chat and live web search with temporary pages, start preview mode:

   ```bash
   loopy --mode preview
   ```

3. For real Notion pages, pick an existing Notion page where you can create child pages. Copy the
   32-character id at the end of its URL into `NOTION_PARENT_PAGE_ID` in `.env`. Then sign in once:

   ```bash
   loopy notion login
   ```

   It opens Notion's consent screen in your default browser. Authorize Loopy in the workspace that holds the
   parent page, then return to the terminal. You have 10 minutes. Start `loopy` again; with both settings
   present it starts in live mode.

4. Hold this conversation. It is the four-minute script from
   [`docs/notion-research-demo.md`](notion-research-demo.md).

   | Say or type | What to look for |
   | --- | --- |
   | "I'm having someone over for dinner on Saturday. Can you help me write a casual invitation?" | GLM-5.3 writes the invitation itself. |
   | "Find a burger recipe for two first-time cooks. Give me a shopping list and steps I can follow at the stove." | A cited recipe. **Activity details** shows the handoff to MiniMax and its web searches. |
   | "Write the recipe to Notion as Saturday burgers" | The page is created and read back. The chat shows **Saved to Notion** with the link. |
   | `/context`, then `/compact` | The turns kept word for word, then the rolling notes and the token counts before and after. |
   | "What does the Saturday burgers page say about the ingredients?" | A Notion read in the trace. The answer matches the page. |

To use a model on your own machine instead, point Loopy at an OpenAI-compatible server, for example
`loopy --model qwen3:8b --base-url http://localhost:11434/v1` for Ollama. This was not tested for this
tutorial.

## 9. The real-app demo harness

This is a second, smaller demo. It runs the study's pipeline (a teacher does a chore once, its run becomes a
function, a student reuses the function) on a to-do app, and grades each run from the app's final state. It
ships with an in-memory stand-in for Todoist. No real account is touched. The three commands below call no
model.

```bash
python experiments/demo/acceptance.py
```

It checks all nine demo tasks: that a reset recreates the start state, that the reference solution passes
every coded check, and that doing nothing fails.

```text
task           reset  reference  nothing  seconds
reschedule_1   ok     ok         ok       0.1
reschedule_2   ok     ok         ok       0.1
...
section_3      ok     ok         ok       0.1
ready for the demo (9 task(s) checked)
```

```bash
python experiments/demo/run_demo.py --dry-run
```

It prints the plan and the cost estimate and sends nothing:

```text
kinds ['reschedule', 'digest', 'section'] | teacher glm-5.3-flash | students ['gpt-oss-120b', 'gemma-3-27b'] | judge none | env fake
27 model runs and up to 9 function builds; about $0.69 at list prices (at most three build attempts per kind)
keys not set (names only): ['NEBIUS_API_KEY']
```

```bash
python experiments/demo/grade_example.py
```

It grades three example runs with a scripted judge. The three verdicts are `Task: PASS`, `Task: FAIL` and
`Task: ASK A PERSON`. The last one shows the rule that a judge who answers differently when asked twice hands
the check to a person.

A paid run needs `NEBIUS_API_KEY`, a `--max-usd` hard stop and, for two of the three task kinds, a judge
model. The command and its cost (about $0.70 at list prices for all three kinds, before judge calls) are in
[`experiments/demo/README.md`](../experiments/demo/README.md). No paid run of the harness is on file in
`results/`, and none was made for this tutorial.

## 10. The experiments

The study asks: when a small model (the student) fails a task that keeps coming back, should a bigger model
(the teacher) do the task every time, write the student a checked note, or write it a checked function? The
index of stages is [`experiments/README.md`](../experiments/README.md). The story is in
[`EXPERIMENTS.md`](../EXPERIMENTS.md).

### 10.1 Recompute the analyses (no key, no cost, no AppWorld)

Every stage's result rows are committed (`results/pilot/*/runs.jsonl`, `teach.jsonl`). These commands count
them again.

The middle-strength students of stage 2A:

```bash
python experiments/stage2/posthoc/recount_part_a.py
```

```text
FIXED BEFORE THE RUN
  lower tier units 108  note  27  function  87  generic  12
  part A     units  26  note  18  function  22  generic   5
```

The function handed over as text, stage 2B:

```bash
python experiments/stage2/posthoc/recount_part_b.py
```

```text
function sources not found under .../results/pilot/stage1/raw_large/skills/shared
part B rows on file: 138; tasks: 46; scenarios: 23
...
  pooled               n= 63  note 27  function 48  text 40  R=0.619
```

The first line is expected. The function sources are private; only one extra breakdown needs them.

The full stage 3 analysis, written to a new file and compared with the committed one byte for byte. This holds on
Python 3.11, the version the stages ran on. On 3.12 and later the last digits of some numbers differ (below 1e-14)
and `cmp` says so; `python experiments/stage3/stage3.py verify-result --out results/pilot/stage3/analysis_stage3.json`
compares to nine significant digits on any version and prints nothing when the file is the result of the rows.

```bash
python experiments/stage3/stage3.py analyze --out build/recheck/stage3.json
cmp build/recheck/stage3.json results/pilot/stage3/analysis_stage3.json
```

```text
STATUS COMPLETE; written, not printed: build/recheck/stage3.json
```

`cmp` prints nothing when the files are equal. The same for the other two teachers:

```bash
LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json python experiments/stage3/stage3.py analyze --out build/recheck/stage3b.json
cmp build/recheck/stage3b.json results/pilot/stage3b/analysis_stage3.json

LOOPY_STAGE3_CONFIG=experiments/stage3c/config.json python experiments/stage3/stage3.py analyze --out build/recheck/stage3c.json
cmp build/recheck/stage3c.json results/pilot/stage3c/analysis_stage3.json
```

In PowerShell, set the variable first with `$env:LOOPY_STAGE3_CONFIG = "experiments/stage3b/config.json"`.

Stage 2A's analysis and the stage 1 cost audit work the same way:

```bash
python experiments/stage2/part_a_gate2.py analyze --out build/recheck/part_a.json
cmp build/recheck/part_a.json results/pilot/stage2a/analysis_part_a_2026-11-25.json

python experiments/stage1/ledger_vs_rows.py --out build/recheck/ledger_vs_rows.json
cmp build/recheck/ledger_vs_rows.json results/pilot/stage1/ledger_vs_rows_2026-11-24.json
```

The second prints `993 of 993 runs compared; 1 differ; ledger minus rows $0.001093`.

The two teachers' solo runs, compared task by task:

```bash
python experiments/stage3/posthoc/teacher_solo.py | tr -d '\r' | cmp - results/pilot/stage3/teacher_solo_summary.json
```

Notes:

- `build/` is ignored by git. The scripts refuse to overwrite a result, so delete `build/recheck/` before a
  second pass. A second run on the same file ends with `FileExistsError`.
- The `tr -d '\r'` step matters on Windows, where Python writes Windows line endings to a pipe.
- More commands, and the ones that cannot run from a public clone, are in
  [`experiments/README.md`](../experiments/README.md).
- The final report has its own recount of every number, `report/build/compute.py`
  ([`report/README.md`](../report/README.md)), and
  [`notebooks/results_walkthrough.ipynb`](../notebooks/results_walkthrough.ipynb) runs it. They need the
  `analysis` extra. They belong to the report and were not run for this tutorial.

### 10.2 Install AppWorld and check it (no model, no cost)

AppWorld needs its own environment, because it pins pydantic 1 and the app needs pydantic 2. The harness
talks to it through a small bridge (`src/loopy/eval/bridge.py`).

**These four commands download a package and 178 MB of data. They were not run again for this tutorial.**
The team ran them in November and December 2026.

```bash
python3.11 -m venv .venv-appworld                    # Windows: py -3.11 -m venv .venv-appworld
.venv-appworld/bin/pip install appworld              # Windows: .venv-appworld/Scripts/pip
.venv-appworld/bin/appworld install
.venv-appworld/bin/appworld download data --root .   # 178 MB into ./data, ignored by git
```

Then run the check. This one was run for this tutorial, on Windows, against an existing AppWorld install:

```bash
.venv-appworld/bin/python experiments/appworld_env_check.py                        # macOS, Linux
PYTHONUTF8=1 .venv-appworld/Scripts/python.exe experiments/appworld_env_check.py   # Windows, Git Bash
```

Expected output, trimmed:

```text
1/3 AppWorld core unit tests ...
138 passed in 61.80s (0:01:01)
2/3 reference solutions on train and dev ...
3/3 do-nothing control on dev ...
...
core unit tests: 138/138 passed; failed: []
report: results/env_gate/<timestamp>.json
ENV GATE PASSED
```

The check also writes a JSON report with 90 of 90 `train` and 57 of 57 `dev` reference solutions passing and
0 of 57 `dev` tasks passed by doing nothing. On Windows, read the two notes in
[`docs/DATA.md`](DATA.md): the check runs itself in UTF-8 mode, and the process takes a few more
minutes to exit after it prints the result.

With AppWorld installed, `python -m pytest -q tests/test_appworld_bridge.py` runs the 4 bridge tests that
part 4 skipped (`4 passed` here).

### 10.3 One stage end to end: the pilot

**Needs `NEBIUS_API_KEY` and AppWorld. Cost about $0.82 at the list prices of Nov 20, 2026**
(`results/spend_ledger.jsonl`, run `standin1`; `LOG.md`). About an hour of run time by the times in `LOG.md`.
**Only the `--dry-run` line and the last command were run for this tutorial.** The paid lines are the
commands of [`experiments/pilot/README.md`](../experiments/pilot/README.md) with a new run name.

The pilot uses 3 `dev` scenarios with 3 versions each: 9 tasks. The student is Qwen3-30B-A3B and the teacher
is GLM-5.3-Flash.

1. Put your key in `.env`. If you have no `.env` yet, make one with `cp -n .env.example .env` (the `-n` keeps an
   existing file as it is), then set `NEBIUS_API_KEY`.

2. Make a config copy with room under the spend cap. Every runner adds its spend to
   `results/spend_ledger.jsonl` and stops at the cap in its config. The committed ledger already holds
   $123.88 on Nebius, far above the pilot's $5 cap.

   ```bash
   mkdir -p build
   cp experiments/pilot/config.json build/pilot_config.json
   ```

   In `build/pilot_config.json`, change `"nebius.com": 5.0` under `ledger_caps_usd` to the ledger total plus
   your budget, for example `130.0`.

3. See the plan. No model is called.

   ```bash
   python experiments/pilot/run_arm.py --config build/pilot_config.json --run-name pilot_rerun \
       --condition small_alone --model qwen3-30b-a3b --dry-run
   ```

   ```text
   run pilot_rerun | small_alone | qwen3-30b-a3b = Qwen/Qwen3-30B-A3B-Instruct-2507 via nebius.com
   tasks: 9 to run, 0 already done -> d4e9306_1, d4e9306_2, d4e9306_3, 37a8675_1, 37a8675_2, 37a8675_3, 530b157_1, 530b157_2, 530b157_3
   cap for this invocation: $3.00 | nebius.com ledger so far: $123.8772
   ```

4. Run the arms (paid). Each line resumes where it stopped if you run it again.

   ```bash
   # the student alone on all 9 tasks
   python experiments/pilot/run_arm.py --config build/pilot_config.json --run-name pilot_rerun \
       --condition small_alone --model qwen3-30b-a3b

   # the teacher on the tasks the student failed
   python experiments/pilot/run_arm.py --config build/pilot_config.json --run-name pilot_rerun \
       --condition cloud_alone --model glm-5.3-flash \
       --only-failed-of results/pilot/pilot_rerun/runs.jsonl --failed-model qwen3-30b-a3b

   # build a note and a function from version 1 of each scenario
   python experiments/pilot/build_skills.py --config build/pilot_config.json --run-name pilot_rerun \
       --small-model qwen3-30b-a3b --cloud-model glm-5.3-flash

   # test both on versions 2 and 3
   python experiments/pilot/run_arm.py --config build/pilot_config.json --run-name pilot_rerun \
       --condition coach --model qwen3-30b-a3b --versions 2,3 \
       --skills-dir results/pilot/pilot_rerun/raw_large/skills
   python experiments/pilot/run_arm.py --config build/pilot_config.json --run-name pilot_rerun \
       --condition compile --model qwen3-30b-a3b --versions 2,3 \
       --skills-dir results/pilot/pilot_rerun/raw_large/skills
   ```

5. Read the result (free):

   ```bash
   python experiments/pilot/analyze.py --run-name pilot_rerun --small-model qwen3-30b-a3b --cloud-model glm-5.3-flash
   ```

   Our run of Nov 20: student alone 0 of 9, teacher 9 of 9, note 1 of 6, function 5 of 6. You can print that
   summary now, with no key:

   ```bash
   python experiments/pilot/analyze.py --run-name standin1 --small-model qwen3-30b-a3b --cloud-model glm-5.3-flash --no-write
   ```

What to expect to differ: hosted models are not fully deterministic, a provider can withdraw a model, and
prices change. Rows go to `results/pilot/pilot_rerun/`. Full trajectories go to its `raw_large/` folder, which
git ignores. Do not commit them: AppWorld's license asks that they stay private or encrypted.

### 10.4 The other stages

Each stage has one runner script. All are resumable: run the same command again after a stop. Costs are what
our runs spent at list prices (`results/spend_ledger.jsonl`).

| Stage | Command | Our cost | Also needs |
| --- | --- | ---: | --- |
| 1 | `bash experiments/stage1/run_stage1.sh`, then `bash experiments/stage1/run_control.sh` | $40.98 | nothing else: it builds everything itself |
| 2B | `bash experiments/stage2/run_part_b.sh` | $4.09 | stage 1's functions in `results/pilot/stage1/raw_large/` |
| 2A | `bash experiments/stage2/run_part_a_screen.sh`, then `bash experiments/stage2/run_part_a_gate2.sh` | $11.38 | stage 1's functions and trajectories |
| 3 | `bash experiments/stage3/run_stage3.sh` | $34.52 | `OPENAI_API_KEY`, the students' solo trajectories |
| 3b | `LOOPY_STAGE3_CONFIG=experiments/stage3b/config.json bash experiments/stage3/run_stage3.sh` | $20.08 | the students' solo trajectories |
| 3c | `LOOPY_STAGE3_CONFIG=experiments/stage3c/config.json bash experiments/stage3/run_stage3.sh` | $26.42 | the students' solo trajectories |

**None of these was run for this tutorial.** They are the commands recorded in `LOG.md`. Before you run one,
read "Running a stage again" in [`experiments/README.md`](../experiments/README.md): the spend caps are
cumulative, finished runs are skipped, and the later stages need private files from the earlier ones. For
stage 3, `python experiments/stage3/stage3.py preflight` lists what is missing and sends no request.

## Troubleshooting and recovery

### Installing and starting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `loopy: command not found` | The environment is not active. | Activate it (part 3), or call `.venv/bin/loopy` (Windows: `.venv\Scripts\loopy.exe`). |
| `Install the research dependencies with python -m pip install -e '.[research]'.` or a `ModuleNotFoundError` for `mcp` | The `research` extra is missing. The research worker and `loopy notion login` need it. | `python -m pip install -e ".[dev,research,browser]"` |
| `Install the browser renderer with python -m pip install -e '.[browser]'.` | The `browser` extra is missing. | The same install line. |
| `loopy: error: could not find the environment file ...` | `--env-file` points at a file that does not exist. | Fix the path, or drop the option to use `./.env`. |
| `loopy: error: --context-budget must exceed the 2,200-token reply reserve` | The budget is too small. | Give a larger number. |
| The assistant only says it is the built-in offline assistant | No key is set, so Loopy runs offline. | This is the expected offline behavior. Set `NEBIUS_API_KEY` in `.env` for hosted chat. |

### The browser

| Symptom | Cause | Fix |
| --- | --- | --- |
| `OSError: [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8000)` on Windows, or an "address already in use" error elsewhere | Another program, often a second `loopy --browser`, is using port 8000. The port is fixed in `src/loopy/app/browser.py`. | Stop the other program, then start again. Use `loopy` in the terminal if you cannot free the port. |
| The page does not load from another computer | The server accepts requests from this computer only. | Open the page on the machine that runs Loopy. |

### Windows console encoding

Loopy prints characters such as `·` and `▓`. A Windows console window shows them. When you redirect or pipe
the output, Windows uses a legacy code page. `src/loopy/cli.py` handles this: a character the code page cannot
encode is printed as `?` and the command keeps running. To get UTF-8 in a redirected file, set `PYTHONUTF8=1`
first, for example `PYTHONUTF8=1 loopy research --mode rehearsal "How does MCP connect to Notion?" > brief.txt`.
The experiment runner scripts set it themselves.

### Notion sign-in

| Symptom | Cause | Fix |
| --- | --- | --- |
| "Connect your Notion workspace by running `loopy notion login`, then retry your request." | No sign-in is stored, or it expired. | Run `loopy notion login` again. |
| `Notion sign-in failed. Could not complete sign-in with the official Notion MCP server.` | The browser step was not finished within 10 minutes, or was cancelled. | Run `loopy notion login` again and finish the consent screen. |
| Pages are not found or cannot be created | Loopy works only with direct children of the page in `NOTION_PARENT_PAGE_ID`, in the workspace you authorized. | Check the 32-character id, and authorize the workspace that holds that page. |
| The connection drops during a write | A network error. | Look at the Notion page before you retry, so you do not create it twice. |

The sign-in is stored on your computer in a `loopy/notion-oauth/` folder under your user data directory.
Web research works without it. These Notion steps need an account and were not run for this tutorial; the
messages are quoted from `src/loopy/research/notion_auth.py` and `src/loopy/cli.py`.

### AppWorld

| Symptom | Cause | Fix |
| --- | --- | --- |
| AppWorld was installed into `.venv` by mistake | AppWorld pins pydantic 1 (1.10 in our install) and the app needs pydantic 2. They cannot share an environment. | Recreate `.venv` (part 3) and install AppWorld in `.venv-appworld` (part 10.2). |
| `AppWorld's Python was not found at ...` | There is no `.venv-appworld` next to the repository root. | Create it, or set `LOOPY_APPWORLD_PYTHON` to AppWorld's Python. |
| 4 tests skipped with "AppWorld is not installed in .venv-appworld or its data is missing" | AppWorld or `data/` is missing. | Expected without part 10.2. |
| The check shows `UnicodeEncodeError`, 3 failed unit tests and then stops (Windows) | AppWorld writes a report in the Windows code page. The check reruns itself in UTF-8 mode, so this should only appear with an older copy of the script. | Update the repository, or run it with `PYTHONUTF8=1`. |
| The check printed `ENV GATE PASSED` but does not return (Windows) | The process is slow to exit. It took about five minutes here. | Wait, or press Ctrl+C. The report is already written. |
| `ENV GATE FAILED` | AppWorld does not grade correctly on this machine. | Do not trust experiment results from it. The report in `results/env_gate/` lists the failed tests. |

### A run stopped by the spend cap

Every experiment runner has two stops. `--max-usd` caps one invocation. `ledger_caps_usd` in the config caps
the total on the shared ledger, `results/spend_ledger.jsonl`.

- **What you see.** `run_arm.py` refuses to start with a line such as
  `nebius.com: $123.88 already spent of the $5.00 cap. Stopping.` A run that reaches a cap midway is recorded
  with stop reason `cost_cap`. The stage 1 runner writes `STAGE1 INCOMPLETE`. Stage 3 stops after its first 3
  teacher runs if the projected spend does not fit. `run_demo.py` prints `stopped by the spend cap` and exits
  with code 2.
- **What is kept.** Every finished run and every paid request is already on file. Nothing is lost.
- **How to continue.** Decide on the new budget, raise `ledger_caps_usd` in the config, note the change in
  `LOG.md`, and run the same command again. Finished runs are skipped. A run that a cap cut short is done
  again as a new repeat, and the earlier row stays in the file. The team did this on Nov 23 (stage 1, $25 to
  $50), on Dec 2 (stage 3) and on Dec 5 (stage 3c).
- **Do not** delete ledger rows to make room. The ledger is the spend of record.

### A stage stopped for another reason

A closed laptop, a provider outage or a crash: run the same runner command again. The runners skip what is on
file and redo runs that ended in an infrastructure error. If a result looks wrong, stop and read the stage's
protocol before changing anything. The protocols say what may change after a run has started.

## Known limitations

- The offline assistant only handles to-do commands and the recorded research example. Open-ended chat needs
  a hosted or local model.
- The assistant's reliability on the recipe and Notion workflow has not been measured. The study measured
  AppWorld tasks, not the demo conversation.
- The assistant does not choose between renting, a note and a function while you chat. That choice is what
  the study measures offline.
- The experiments ran one time per task and condition, on one benchmark.
- Raw trajectories, notes and most functions are private because of AppWorld's license, so some analysis
  commands cannot be rerun from a public clone.

The full list is in the [README](../README.md#known-limitations).
