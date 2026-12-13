# Loopy

Loopy is a personal assistant for conversation, planning, a local to-do list, web research and Notion. In the hosted setup you talk to full **GLM-5.3** on Nebius. GLM answers ordinary questions and delegates to a web research specialist or a Notion specialist. Both use **MiniMax-M3.1-Flash** inside the same app and share the current draft and selected page.

## Get started

From the repository root, use Python 3.11 or newer.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[research,browser]'
loopy
```

To use the same chat in a browser, run `loopy --browser` and open [Loopy on this computer](http://127.0.0.1:8000).

| Settings in `.env` | Default experience |
| --- | --- |
| None | Offline assistant with a persistent local to-do list. Research rehearsal uses recorded sources and temporary simulated pages. |
| `NEBIUS_API_KEY` | Full GLM-5.3 for chat. MiniMax-M3.1-Flash searches the live web through Exa’s hosted MCP. Preview pages are simulated and last for this chat. |
| `NEBIUS_API_KEY` and `NOTION_PARENT_PAGE_ID` | Live mode. Loopy uses Notion’s official hosted MCP to work with direct children of the configured parent page. |

For hosted use, copy `.env.example` to `.env` or pass `--env-file PATH` to use an existing file. For live pages, run `loopy notion login` and authorize Loopy in your default browser. The terminal, browser and research CLI reuse that sign-in. Web-only research works before sign-in in both hosted modes. To practice with temporary pages, run `loopy --mode preview`. [Live setup and four-minute demo](docs/notion-research-demo.md)

To use a model on your own machine, point Loopy at an OpenAI-compatible server, for example `loopy --model qwen3:8b --base-url http://localhost:11434/v1`. You can also pass a PydanticAI model such as `--model openai:<model-name>` with that provider's credentials. [PydanticAI model names](https://ai.pydantic.dev/models/)

## Try one conversation

Start with a dinner invitation or ask what you could serve. Then try these two messages in the same hosted chat.

> Hey, can you search a recipe for a great burger for two?

> Write the recipe to Notion as Saturday burgers

The research specialist returns a cited recipe. The Notion specialist creates the named page from that recipe and reads back its title, contents and links. You can also ask in one turn, **“Find me a great burger recipe for two, save that to my Notion page.”** Type `/compact`, then ask **“What does that page say about the ingredients?”** to see Loopy retrieve the saved text.

Type `/context` to see how much conversation Loopy keeps word for word and how much space the rolling summary uses. With a 5% input buffer, automatic compaction starts when a request would exceed 66,500 estimated input tokens for GLM or 15,200 for MiniMax. Both reserve another 2,200 tokens for a reply. [Agent workflow and slide diagrams](docs/notion-research-demo.md#how-the-assistant-works)

Tell Loopy who the answer is for. For example, ask for an introduction to perceptrons with an example you can work through on paper. Then say “Save your findings to Notion, call it AI COMS4701: Perceptron.” Open the link in the reply to read the saved lesson. Expand **Activity details** in chat to inspect the searches and Notion readback.

To make a page directly, describe what it should contain or paste a single message with the title and Markdown. Tables, checklists and fenced code become editable Notion blocks. [Formatted page example](docs/notion-research-demo.md#create-a-formatted-page)

To try Loopy offline, enter `Add a task to buy burger buns`, then `Show my tasks`. Use the returned ID in a command such as `Mark task 1 done`. These commands run locally without a model call. The list persists across chats and restarts in your user's SQLite database. In a hosted conversation, task details shown in chat can be included in the history sent to the assistant model on a later turn. For a keyless research rehearsal, try `Research how MCP connects to Notion`.

## Research behind the assistant

Loopy began as a Columbia COMS E6998-007 project on recurring tasks. Its AppWorld experiments compare three ways to handle a task that a smaller model struggles with.

| Strategy | How the next task runs |
| --- | --- |
| Rent | A frontier model handles each request. |
| Coach | The smaller model follows a written skill from the teacher. |
| Compile | The smaller model calls a parameterized Python function derived from the teacher's successful run. |

MiniMax-M3.1-Flash recovered **30 of 34 eligible held-out AppWorld tasks** when given a function built by **GLM-5.3-Flash**. These were tasks MiniMax had failed alone, in scenarios where it also failed the development version and a function was available. [Results](results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Evaluation protocol](experiments/stage2/PROTOCOL_PART_A.md)

The personal assistant uses a different form of teaching. Full GLM-5.3 writes a reusable JSON playbook for web research. After an invalid tool selection, GLM can give MiniMax one correction for that turn based on the validation problem and the offered tool schemas. Learning new executable skills during chat and choosing rent, coach or compile adaptively are goals of the original research proposal. [Example playbook](docs/examples/notion-glm-playbook.json) · [Project proposal](docs/proposal-2026-10-26.pdf)

The project asks how many repeats pay back the cost of teaching, which failures a note or function can fix, and whether a per-task controller could outperform a fixed strategy. The experiments grade the final AppWorld state and track cost per solved task, latency and cloud calls. Recurring digital work such as organizing notes or splitting bills motivated the local-first design. [Full study design](docs/full-study-design-2026-11-20.md)

### Running the AppWorld experiments

Stage 3 tested GPT-6.2 Sol both alone and as a teacher for four students. Sol solved 68/69 tasks directly and GLM solved 65/69. Across 122 held-out student failures, Sol’s functions fixed 63 and GLM’s fixed 99. [Final report and cost comparison](results/pilot/stage3/FINAL_REPORT.md) · [Teacher-only baseline](results/pilot/stage3/README.md#teacher-only-baseline)

AppWorld pins pydantic 1 and the app needs pydantic 2, so AppWorld lives in its own environment next to the app's. The agent loop (`src/loopy/agent/react.py`) talks to it through a small bridge (`src/loopy/eval/bridge.py`).

```bash
python3.11 -m venv .venv-appworld
.venv-appworld/bin/pip install appworld            # Windows: .venv-appworld\Scripts\pip
.venv-appworld/bin/appworld install
.venv-appworld/bin/appworld download data --root .  # 178 MB into ./data (gitignored)

.venv-appworld/bin/python experiments/appworld_env_check.py   # no model, no cost; must end with ENV GATE PASSED
python -m pip install -e '.[dev]'
python -m pytest  # includes an end-to-end bridge test
```

On Windows, AppWorld's code-execution timeout needs a small shim (`src/loopy/eval/appworld_win_compat.py`), applied automatically. The environment check above runs AppWorld's own unit tests and reference solutions with the shim, so run it once per machine before trusting results.

Model keys go in `.env` (copy `.env.example`). The pilot (three dev scenarios, see `CLAUDE.md`) is run with `experiments/pilot/run_arm.py`; every run appends a line to `results/pilot/<run>/runs.jsonl` and to `LOG.md`.

AppWorld asks that its task data and anything derived from it not be republished in plain text. Full trajectories therefore stay in `results/**/raw_large/` (gitignored); only ids, counts, tokens, dollars and timings are committed.

## Original project schedule

| Date | Milestone |
|---|---|
| Oct 26, 2026 | Final proposal |
| Nov 2 | Agent loop + cheap and frontier baselines on an AppWorld subset |
| Nov 16 | Coach and compile |
| Nov 23 | Controller + desktop app |
| Nov 30 | Ablations and error analysis |
| Dec 7 | Demo |
| Dec 15 | Final report and repository |

## Team

- Ton Hoang Nguyen (Bill) ([@HahaBill](https://github.com/HahaBill))
- Alfredo F. Frontera Del Valle ([@AlfredoFFD](https://github.com/AlfredoFFD))
- Harsh Kumar

## Related work

- Trivedi et al. (2024). *AppWorld: A Controllable World of Apps and People for Benchmarking Interactive Coding Agents.* ACL.
- Wang, Mao, Fried, Neubig (2025). *Agent Workflow Memory.* ICML.
- Zhang et al. (2025). *Agentic Context Engineering (ACE).*
- Yang et al. (2026). *Better Harnesses, Smaller Models: Building 90% Cheaper Agents via Automated Harness Adaptation.*
- Lei & Huang (2026). *TACIT-Switch: Cost-Aware Model Escalation for LLM Agents.*
- Wang et al. (2026). *Not All Skills Help: Measuring and Repairing Agent Knowledge.*
- Lotker, Patt-Shamir, Rawitz (2012). *Rent, Lease or Buy: Randomized Algorithms for Multislope Ski Rental.* SIAM J. Discrete Math.
- Purohit, Svitkina, Kumar (2018). *Improving Online Algorithms via ML Predictions.* NeurIPS.

## License

[MIT](LICENSE)
