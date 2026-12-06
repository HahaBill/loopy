# Turn a research question into a Notion brief

Ask a question and Loopy creates a page with findings and source links. On the first run, the teacher writes a reusable JSON playbook with instructions, section headings, a search limit, and two templates. The student supplies search terms, drafts the brief, and chooses source IDs. Loopy applies the teacher’s search template before sending the query and its Markdown template to each section before publishing. Each successful follow-up creates a new page with the same playbook.

## Run it in the Loopy chat

From the repository root on macOS or Linux, install the demo and open Loopy.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[research]'
loopy
```

Enter the following messages one at a time. The first one switches the chat into research mode and asks a question. After the brief appears, ask the follow-up as an ordinary message.

```text
/research How can an AI assistant connect to Notion with MCP?
How can I retrieve a Notion page as Markdown and verify its saved content?
/context
/research exit
```

Research starts in rehearsal mode. Use `/research mode preview` for live web search or `/research mode live` to publish to your configured Notion parent. `/context` shows the active conversation’s memory in both ordinary chat and research. `/research exit` returns to your ordinary conversation. Set a smaller budget with `loopy --context-budget 6200` to demonstrate compaction with these two questions.

| Mode | Teacher and student | Web search | Page and readback |
| --- | --- | --- | --- |
| `rehearsal` | Scripted locally | Searches five fixed summaries of Notion/MCP documentation | Local MCP server holds the page in memory. Works offline after installation. |
| `preview` | Hosted models by default | Live Exa search | Local MCP server holds the page in memory. Requires a model key and network access. |
| `live` | Hosted models by default | Live Exa search | Local MCP server creates a child page through the Notion API and reads it back. Requires model and Notion credentials and network access. |

Preview and live send search queries to Exa's hosted MCP server. Search is available without an Exa key and is rate-limited. Both modes send the student the question, relevant conversation history, and source excerpts. Hosted model calls can incur charges. Loopy runs its own Notion MCP server over stdio. In live mode that server calls the Notion API for the configured parent page and returns a workspace URL. In rehearsal and preview it returns an in-memory page ID and the verified brief appears in the transcript. [Exa MCP documentation](https://exa.ai/docs/get-started/exa-mcp) · [Notion page creation](https://developers.notion.com/reference/post-page)

## Configure a live destination

1. Put `NEBIUS_API_KEY` in the repository's gitignored `.env` for preview or live. Start with `.env.example` if needed. The defaults on Nebius are `zai-org/GLM-5.3` for the teacher and `MiniMaxAI/MiniMax-M3.1-Flash` for the student. Use `--env-file PATH` to select another credentials file.
2. For live mode, have a Notion workspace owner create an internal connection. Give it **Read content** for readback and **Insert content** for page creation. Copy its token from **Configuration** into `NOTION_TOKEN` in `.env`. [Notion developer portal](https://app.notion.com/developers/connections) · [Connection capabilities](https://developers.notion.com/reference/capabilities)
3. Create or choose an ordinary parent page, such as **Research demo**. On that page open **••• → Add connections** and select your connection. Copy the page link and put its page ID in `NOTION_PARENT_PAGE_ID`. Use the 32 hexadecimal characters at the end of the URL path, or the same UUID with hyphens. [Notion authorization guide](https://developers.notion.com/guides/authorization/overview#connection-permissions)

```bash
loopy research --mode preview "How can an AI assistant connect to Notion with MCP?"
loopy research --mode live --interactive --show-playbook
```

To use an OpenAI-compatible student server, set `LOOPY_STUDENT_BASE_URL` and `LOOPY_STUDENT_MODEL`. The server must support native function calls. Supply its own `LOOPY_STUDENT_API_KEY` if it requires one. The teacher uses Nebius and can be selected with `LOOPY_TEACHER_MODEL`.

## A 90-second walkthrough

For a paced rehearsal, run the command through `--rebuild`, then type the questions and slash commands at the `Research ›` prompt. Paste the whole block to replay the same session automatically.

```bash
loopy research --mode rehearsal --interactive --show-playbook --context-budget 6200 --rebuild <<'QUESTIONS'
How can an AI assistant connect to Notion with MCP?
/context
How can I retrieve a Notion page as Markdown and verify its saved content?
/context
/quit
QUESTIONS
```

| Time | What to show |
| --- | --- |
| 0–15 s | Point to **Saved playbook** and the two templates. The teacher decides how Loopy should form a query and lay out the text and citations in each section. |
| 15–45 s | Ask the first question. Compare the terms in **Web MCP · search** with the displayed search template. In the returned brief, trace a citation to a search result with the same ID. |
| 45–65 s | Show **Verified page** and type `/context`. The first exchange fits in memory. |
| 65–90 s | Ask the second question. The student uses the same playbook and Loopy verifies a second page. Run `/context` again and find the first page’s link in the summary. |

Loopy checks that each cited ID came from the current question’s search results. It then reads the page back and compares its saved title and Markdown with what it submitted. Compare a claim with its cited source when presenting what the research found.

For a live presentation, start the interactive live command above with the default context budget. Open the chosen Notion parent page beside the terminal and follow **Verified page** to the new child page. If Loopy reports an uncertain write or a failed readback, inspect the destination before repeating the question.

## What carries over

**Between runs**, the local playbook cache preserves the teacher's workflow. Restart with the same teacher and omit `--rebuild` to see **Reused playbook**. Preview and live share a default cache, and rehearsal uses its own. Use `--playbook PATH` to choose a file and `--show-playbook` to display the saved instructions and templates at startup. Both models use their existing weights.

The December 6 hosted preview asked how to connect an assistant to Notion and which page tools it gets. Full GLM-5.3 produced four section headings and a three-search limit. MiniMax made three Exa calls, cited six distinct Notion developer pages, and a separate MCP read returned the saved brief from an in-memory page. To show that exact teacher handoff, run `loopy research --mode preview --show-playbook --playbook docs/examples/notion-glm-playbook.json`. [Saved GLM playbook](examples/notion-glm-playbook.json)

**Within an interactive session**, Loopy keeps recent questions and answers. When they no longer fit, it asks the active model to summarize older exchanges and preserves recent page links and explicit decisions as space allows. The offline model uses local excerpts. The current question and its tool calls stay together. `/context` shows the budget, compaction count, and summary. The budget defaults to 16,000 estimated tokens, including tool schemas and a 2,200-token reply reserve. Use Ctrl+N for a new TUI chat or `/quit` to close the interactive research CLI.

## Where the model choice comes from

In the AppWorld analysis, MiniMax-M3.1-Flash recovered **30 of 34** eligible held-out tasks it had failed alone when it could call a Python function built by **GLM-5.3-Flash**. Eligibility required an available function and a scenario the student had also failed on the development version. This demo extrapolates from that finding to a different task, the full GLM-5.3 teacher, and a JSON playbook. The 30/34 figure describes the AppWorld function experiment. [Analysis](../results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Eligibility and protocol](../experiments/stage2/PROTOCOL_PART_A.md)
