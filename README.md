# Loopy

**An open-source, local-first desktop agent that learns the tasks you repeat, and gets cheaper and more private the more you use it.**

> **Status: draft / early development.** This README describes the planned design for our COMS E6998-007 final project (Columbia University, Fall 2026). Nothing below is a measured result yet.

## Why

Many people want to automate routine digital work: turning emails into to-dos, splitting bills, organizing notes. Building automations by hand takes skill. Always-on AI agents exist, but they are closed, run in the cloud, and pay for a large model on every task, which costs money and sends your data off your machine. Cheap local models are private and fast, but they fail in ways that repeat.

Loopy is for people who are not yet comfortable building agents. It notices when the same kind of task comes up again and helps automate it, using a small model locally whenever it can.

## The research question: rent, coach or compile?

When the cheap model fails a task that keeps coming back, Loopy has three options:

| Option | What happens | Upfront cost | Cost per future run |
|---|---|---|---|
| **Rent** | Send the task to a cloud frontier model every time | none | high (and the data leaves the device) |
| **Coach** | The frontier model writes a short skill once; the cheap model follows it | medium | low (plus extra prompt tokens) |
| **Compile** | Turn a successful run into a parameterized workflow; the cheap model only fills in the arguments | higher | near zero |

Choosing between these is a multislope rent-or-buy problem from online algorithms (Lotker et al., 2012), with a twist the classic theory ignores: a coached or compiled skill can fail, and can even make things worse. We study:

1. **Break-even:** after how many repeats does coaching or compiling beat renting, in dollars and in cloud calls?
2. **Teachability:** which failures can be coached or compiled, and which need the frontier model every time?
3. **Control:** does a controller that predicts teachability and recurrence beat always-rent, always-coach and always-compile, while keeping its worst-case cost bounded (in the spirit of learning-augmented algorithms; Purohit et al., 2018)?

## Planned design

- **Our own agent loop** in Python, with no LangGraph or n8n, so we control exactly when the expensive model is called and what each call costs.
- **Skills from the failure point:** coach skills are written from the step where the cheap model's run diverged from a successful one, kept short, and tested on a held-out task before use.
- **Compiled workflows:** a successful run's code is saved as a parameterized function the cheap model calls.
- **Controller:** decides rent, coach or compile per recurring task, and falls back to renting when a skill fails.
- **Desktop app + MCP server:** exposes learned automations and shows money and cloud calls saved.

## Evaluation (planned)

- **Benchmark:** [AppWorld](https://appworld.dev) (Trivedi et al., ACL 2024): everyday multi-app tasks solved in code and graded by the final app state, on a small set of recurring productivity workflows.
- **Baselines:** cheap model alone, frontier model alone, always-rent, always-coach, always-compile.
- **Metrics:** task success, cost per solved task, latency, number of cloud calls, and how much user data leaves the device.
- **Analysis:** break-even curves, ablations of the controller, and an error analysis of when skills hurt.

## Repository layout (planned)

```
loopy/
├── src/loopy/
│   ├── agent/        # our agent loop and model clients (cheap/local and frontier)
│   ├── skills/       # coach (in-context skills) and compile (parameterized workflows)
│   ├── controller/   # rent / coach / compile decision policy
│   ├── eval/         # AppWorld harness, baselines, cost and latency logging
│   └── app/          # terminal app (TUI), desktop app and MCP server
├── tests/
└── docs/             # proposal, notes, results
```

## Getting started

So far the repository has a skeleton of the terminal app. It needs Python 3.11 or newer.

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
loopy      # opens the TUI with the built-in offline model: no API key, server or download
pytest
```

The offline model only echoes, so the chat loop, streaming and usage tracking can be built and tested without a real model. To use one, pass a [PydanticAI model name](https://ai.pydantic.dev/models/) or point Loopy at any OpenAI-compatible server:

```bash
loopy --model test                                              # PydanticAI's built-in test model
loopy --model openai:<model-name>                               # needs OPENAI_API_KEY
loopy --model qwen3:8b --base-url http://localhost:11434/v1     # a local model served by Ollama
```

`LOOPY_MODEL`, `LOOPY_BASE_URL` and `LOOPY_API_KEY` set the same options from the environment.

### Web research to Notion

A teacher writes a reusable research playbook. In an interactive research chat, the student uses it to answer a question with citations. Say `Save that to Notion as Release notes` to create a page from the answer and verify it by reading it back. You can then find the page by title, ask about its contents, append a note or archive it. Use `/compact` to summarize the conversation and `/context` to inspect the notes. [Four-minute walkthrough and live setup](docs/notion-research-demo.md)

```bash
python -m pip install -e '.[research]'
loopy research --mode rehearsal --interactive "How do I read a Notion page as Markdown?"
```

In the TUI, enter `/research` for the offline rehearsal, `/research mode preview` for hosted models and live web search with temporary pages, or `/research mode live` for your configured Notion parent. The hosted defaults are GLM-5.3 for the playbook and MiniMax-M3.1-Flash for research chat and summarization. A one-shot `loopy research` command still saves and verifies the brief automatically.

When full GLM-5.3 handles the conversation, Loopy automatically summarizes older turns before a request would exceed 90,000 estimated input tokens. The default MiniMax research chat uses 13,800 estimated input tokens. Both reserve another 2,200 for the reply. Type `/context` to see the active threshold and counting method.

### Experiments on AppWorld

AppWorld pins pydantic 1 and the app needs pydantic 2, so AppWorld lives in its own environment next to the app's. The agent loop (`src/loopy/agent/react.py`) talks to it through a small bridge (`src/loopy/eval/bridge.py`).

```bash
python3.11 -m venv .venv-appworld
.venv-appworld/bin/pip install appworld            # Windows: .venv-appworld\Scripts\pip
.venv-appworld/bin/appworld install
.venv-appworld/bin/appworld download data --root .  # 178 MB into ./data (gitignored)

.venv-appworld/bin/python experiments/appworld_env_check.py   # no model, no cost; must end with ENV GATE PASSED
pytest                                                         # includes an end-to-end bridge test
```

On Windows, AppWorld's code-execution timeout needs a small shim (`src/loopy/eval/appworld_win_compat.py`), applied automatically. The environment check above runs AppWorld's own unit tests and reference solutions with the shim, so run it once per machine before trusting results.

Model keys go in `.env` (copy `.env.example`). The pilot (three dev scenarios, see `CLAUDE.md`) is run with `experiments/pilot/run_arm.py`; every run appends a line to `results/pilot/<run>/runs.jsonl` and to `LOG.md`.

AppWorld asks that its task data and anything derived from it not be republished in plain text. Full trajectories therefore stay in `results/**/raw_large/` (gitignored); only ids, counts, tokens, dollars and timings are committed.

## Roadmap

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
