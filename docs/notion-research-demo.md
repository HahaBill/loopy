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

## Four-minute presentation

Give the audience one question to follow from the chat to a cited brief. Start the hosted run early. Use the time while MiniMax searches to show what GLM taught it.

| Clock | On screen | What to say or do |
| --- | --- | --- |
| 0:00–0:25 | Research TUI | “We want to pay a teacher once for a workflow a student can repeat.” Submit **Using official Notion documentation, which API endpoint reads an existing page as Markdown? Give a short answer.** |
| 0:25–1:15 | **Reused playbook** and **Web MCP · search** | Show GLM’s search limit and citation template. Point to the actual query MiniMax chose and one result ID. The teacher’s work carries over to the next question. |
| 1:15–2:25 | The verified brief | Pick the sentence naming the endpoint, open its citation and compare it with the source. Point to the separate **read back** step. In live mode, open the child page under the Notion parent. In preview, show the in-memory brief in the TUI. |
| 2:25–3:20 | Second TUI, clearly labeled **rehearsal** | The first exchange is already in this chat. Enter the prepared follow-up, then `/context`. Show the count moving from zero to one and the first page link surviving in the summary. |
| 3:20–3:40 | Brief or saved playbook | “For the next brief we keep GLM’s workflow. MiniMax does the search and writing, and Loopy checks what was saved.” |
| 3:40–4:00 | Final screen | Leave room for switching windows or a question. |

### Set up before speaking

1. **Main TUI.** Warm the hosted playbook with a preview before the talk. Keep that completed brief visible in a spare tab. In the presenting TUI select `/research mode preview`, or use `/research mode live` after a successful write and readback in your chosen workspace. Have the [actual GLM playbook](examples/notion-glm-playbook.json) open alongside it.
2. **Memory TUI.** Start `loopy --context-budget 6200`, then enter `/research How can an AI assistant connect to Notion with MCP?` followed by `/context`. Leave this window at **Compactions 0**. On stage, enter **How can I retrieve a Notion page as Markdown and verify its saved content?** followed by `/context`. This small budget makes the change visible in two questions.
3. **Set a cutoff.** If the hosted brief is still running at **1:30**, switch to the completed brief and tell the audience it came from an earlier hosted run of the same prompt. If a live write is uncertain, inspect the parent page before submitting the question again.

The hosted preview has exercised both models, live Exa search, and readback from an in-memory page. A real workspace page requires a connected Notion parent. Citation and readback checks establish that the links came from search and the page was saved as intended. Comparing one claim with its source shows the audience how to assess the answer itself.

### Replay the memory segment

Paste this command to run the two questions and inspect memory after each.

```bash
loopy research --mode rehearsal --interactive --show-playbook --context-budget 6200 --rebuild <<'QUESTIONS'
How can an AI assistant connect to Notion with MCP?
/context
How can I retrieve a Notion page as Markdown and verify its saved content?
/context
/quit
QUESTIONS
```

## What carries over

**Between runs**, the local playbook cache preserves the teacher's workflow. Restart with the same teacher and omit `--rebuild` to see **Reused playbook**. Preview and live share a default cache, and rehearsal uses its own. Use `--playbook PATH` to choose a file and `--show-playbook` to display the saved instructions and templates at startup. Both models use their existing weights.

The December 6 hosted preview asked how to connect an assistant to Notion and which page tools it gets. Full GLM-5.3 produced four section headings and a three-search limit. MiniMax made three Exa calls, cited six distinct Notion developer pages, and a separate MCP read returned the saved brief from an in-memory page. To show that exact teacher handoff, run `loopy research --mode preview --show-playbook --playbook docs/examples/notion-glm-playbook.json`. [Saved GLM playbook](examples/notion-glm-playbook.json)

**Within an interactive session**, Loopy keeps recent questions and answers. When they no longer fit, it asks the active model to summarize older exchanges and preserves recent page links and explicit decisions as space allows. The offline model uses local excerpts. The current question and its tool calls stay together. `/context` shows the budget, compaction count, and summary. The budget defaults to 16,000 estimated tokens, including tool schemas and a 2,200-token reply reserve. Use Ctrl+N for a new TUI chat or `/quit` to close the interactive research CLI.

## Where the model choice comes from

In the AppWorld analysis, MiniMax-M3.1-Flash recovered **30 of 34** eligible held-out tasks it had failed alone when it could call a Python function built by **GLM-5.3-Flash**. Eligibility required an available function and a scenario the student had also failed on the development version. This demo extrapolates from that finding to a different task, the full GLM-5.3 teacher, and a JSON playbook. The 30/34 figure describes the AppWorld function experiment. [Analysis](../results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Eligibility and protocol](../experiments/stage2/PROTOCOL_PART_A.md)
