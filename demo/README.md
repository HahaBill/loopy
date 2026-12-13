# The demo

The demo is the Loopy personal assistant, shown live in class on Dec 7, 2026. You talk to it in a terminal or
in a browser. It answers ordinary questions, keeps a local to-do list, researches the web with citations, and
saves the result to a Notion page that it reads back to check.

There is no code in this folder. The demo runs the shared implementation in [`src/loopy`](../src/loopy) and is
started by the `loopy` command, which `pyproject.toml` maps to `loopy.cli:main`.

| File | What it is |
| --- | --- |
| `README.md` | This page: how to launch the demo and a four-minute script. |
| [`sample_inputs.json`](sample_inputs.json) | Inputs to type, each with the result to expect. |

Longer guides: [`docs/TUTORIAL.md`](../docs/TUTORIAL.md) walks through everything step by step.
[`docs/notion-research-demo.md`](../docs/notion-research-demo.md) explains how the assistant works inside.

## What runs where

| Part | Hosted setup | With no key |
| --- | --- | --- |
| The assistant you talk to | GLM-5.3 on Nebius | A built-in offline model. It handles to-do commands and the recorded research example. |
| Web research specialist | MiniMax-M3.1-Flash, searching through Exa's hosted MCP server | A scripted worker with recorded sources |
| Notion specialist | MiniMax-M3.1-Flash, through Notion's official hosted MCP server | Temporary simulated pages that last for the chat |
| To-do list | Local SQLite file, no model call | The same |

Code: the app is `src/loopy/app/` (`tui.py` for the terminal, `browser.py` for the browser). One conversation
is `src/loopy/agent/assistant.py`. The research and Notion workflow is `src/loopy/research/`. The to-do list is
`src/loopy/agent/tasks.py`.

## Launch

Install once, from the repository root (see the tutorial for Windows and macOS notes):

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,research,browser]"
```

Then pick one:

| Command | What it starts | Needs |
| --- | --- | --- |
| `loopy` | The assistant in your terminal | Nothing. With no key it starts offline. |
| `loopy --browser` | The same chat at <http://127.0.0.1:8000> | Nothing |
| `loopy research --mode rehearsal "How does MCP connect to Notion?"` | One research run from the command line, with recorded sources | Nothing |
| `loopy --mode preview` | Hosted chat and live web search, temporary pages | `NEBIUS_API_KEY` in `.env` |
| `loopy notion login`, then `loopy` | Hosted chat, live web search, real Notion pages | `NEBIUS_API_KEY` and `NOTION_PARENT_PAGE_ID` in `.env`, and a Notion account |

The first three were run for this guide on Dec 13, 2026 (Windows 11, Python 3.11.9) with no key set. The two
hosted rows need a paid key and were not run for this guide. The team last exercised them for the class demo
(`LOG.md`, rows of Dec 6).

Keys go in `.env`. Copy [`.env.example`](../.env.example) and fill in the values. Never commit `.env`.

In the app, press Enter to send, Ctrl+N for a new chat and Ctrl+Q to quit.

## A two-minute version with no key

1. Run `loopy`.
2. Type `Add a task to buy burger buns`. Loopy confirms the task and its number.
3. Type `Show my tasks`. You see `#1 [ ] buy burger buns` (the number is 1 on a new list).
4. Type `Mark task 1 done`, then `Show all my tasks`. The box is now `[x]`.
5. Type `Research how MCP connects to Notion`. A brief with two sections and numbered sources appears. Open
   **Activity details** to see the search and the three sources it returned.
6. Type `Save that to Notion as Release notes`. The trace shows `Notion MCP · create page · Release notes` and
   a read-back. The page link starts with `memory://notion/` because offline pages are simulated.
7. Type `/context`. It shows six turns kept word for word, about 2,800 estimated tokens.
8. Type `/compact`. The six turns are folded into summary notes of about 900 tokens. The report shows the
   counts before and after, and the notes keep the page link.

## The four-minute script (hosted)

This is the script the team used in class. It needs `NEBIUS_API_KEY`. Use live mode to open the page in
Notion, or preview mode to practice with a temporary page. Use a parent page that has no child named
**Saturday burgers** yet.

| Time | Say or type | What to show |
| --- | --- | --- |
| 0:00 to 0:35 | "I'm having someone over for dinner on Saturday. Can you help me write a casual invitation?" | GLM-5.3 drafts the invitation itself. |
| 0:35 to 1:45 | "Find a burger recipe for two first-time cooks. Give me a shopping list and steps I can follow at the stove." | A cited recipe. Expand **Activity details** to show GLM handing the search to MiniMax and the searches it ran. |
| 1:45 to 2:35 | "Write the recipe to Notion as Saturday burgers" | The Notion specialist creates the page from the recipe of the previous turn, then reads back its title, body and source links. In live mode, open the page link. |
| 2:35 to 3:10 | `/context`, then `/compact` | The turns kept word for word, then the rolling notes with the token counts before and after. |
| 3:10 to 4:00 | "What does the Saturday burgers page say about the ingredients?" | The Notion read in the trace. Compare the answer with the page. |

One-turn version: "Find me a great burger recipe for two, save that to my Notion page."

If live search is slow during a talk, keep a second chat open with the cited recipe already on screen.

## A second demo: the real-app harness

The repository also holds a harness that runs the study's teach-then-reuse pipeline on a to-do app and grades
each run from the app's final state. It ships with an in-memory Todoist stand-in, a sandbox for the agent's
code and a grader. Three commands show it without a key:

```bash
python experiments/demo/acceptance.py       # 9 tasks: reset, reference solution and do-nothing check
python experiments/demo/run_demo.py --dry-run   # the plan and its cost estimate; sends nothing
python experiments/demo/grade_example.py    # three graded example runs with a scripted judge
```

Its code is `src/loopy/demo/` and `src/loopy/eval/demo_grade.py`. Details:
[`experiments/demo/README.md`](../experiments/demo/README.md).

## If something goes wrong

See the troubleshooting table in the [main README](../README.md#troubleshooting) and the recovery section of
the [tutorial](../docs/TUTORIAL.md#troubleshooting-and-recovery).
