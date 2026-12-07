# From a cited answer to a Notion page in four minutes

Ask how Notion reads a page as Markdown. The student researches the question and shows a cited answer in chat. Ask it to save that answer under a name you choose, then find, read and edit the same page. A final question about the saved text gives the audience something concrete to check after you compact the conversation.

## Start a session

From the repository root on macOS or Linux, install the research dependencies and open the terminal app.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[research]'
loopy
```

Ordinary Loopy chat defaults to the built-in offline model. Enter `/research` for the offline rehearsal, `/research mode preview` for hosted research with temporary pages, or `/research mode live` for a real Notion parent. Keep the same chat open for all the steps. `/research exit` returns to ordinary chat.

| Research mode | Models and web sources | Where the page goes |
| --- | --- | --- |
| `rehearsal` | Scripted teacher and student, five recorded Notion/MCP documentation excerpts. Works offline after installation. | A temporary local store for this session. |
| `preview` | GLM-5.3 teaches. MiniMax-M3.1-Flash handles the conversation and summarization. Exa searches the web. | A temporary local store for this session. |
| `live` | Same hosted models and web search as preview by default. | A child of the Notion parent you configure. It persists after the chat ends. |

## Configure hosted research

1. Copy `.env.example` to `.env` and set `NEBIUS_API_KEY`. Both hosted modes send research queries to Exa and send the student the relevant conversation, search excerpts or page text needed to answer. Hosted model calls can incur charges. Exa offers rate-limited search without an Exa key. [Exa MCP](https://exa.ai/docs/get-started/exa-mcp)
2. For live mode, create an internal Notion connection. Enable **Read content** to find and read pages, **Insert content** to create them, and **Update content** to edit a page or move it to Trash. Put the connection token in `NOTION_TOKEN` in `.env`. [Notion developer portal](https://app.notion.com/developers/connections) · [Connection capabilities](https://developers.notion.com/reference/capabilities)
3. Choose a dedicated parent page, such as **Research demo**. On that page, open **••• → Add connections** and select your connection. Put its page ID in `NOTION_PARENT_PAGE_ID`. The ID is the 32 hexadecimal characters at the end of the page URL path, optionally separated by hyphens. Use an unused child title for the demo so you can recognize the page you create. [Notion authorization](https://developers.notion.com/guides/authorization/overview#connection-permissions)

`--env-file PATH` selects a different credentials file. The default hosted teacher is `zai-org/GLM-5.3` and the student is `MiniMaxAI/MiniMax-M3.1-Flash`. `LOOPY_TEACHER_MODEL` and `LOOPY_STUDENT_MODEL` override them. To use a different OpenAI-compatible student endpoint, set `LOOPY_STUDENT_BASE_URL`, select a model with native function calling and supply its own `LOOPY_STUDENT_API_KEY` if required.

## Four-minute walkthrough

Before the talk, open the TUI in `preview` or `live` and prepare a second hosted chat with the research answer already on screen. That gives you a completed answer to continue from if web search takes longer than the allotted minute. Use **Release notes** as the demo title under a dedicated, empty Notion parent. Have the teacher’s instructions available beside the TUI. [Saved GLM playbook](examples/notion-glm-playbook.json)

| Clock | Enter in the research chat | What to show |
| --- | --- | --- |
| 0:00–1:00 | `Search the web for the official Notion endpoint to read a page as Markdown.` | Point to GLM’s reusable search limit or section template, then the actual query MiniMax sends to Exa. Open one numbered citation and compare the answer with the source. [Notion’s Markdown guide](https://developers.notion.com/guides/data-apis/working-with-markdown-content) |
| 1:00–1:40 | `Save that to Notion as Release notes` | The requested title and the cited answer become a page. Loopy reads back the title, body and citation links. Open the returned page URL in live mode. |
| 1:40–2:20 | `Find Release notes in Notion` then `What does Release notes say about Markdown?` | The first request searches titles of the configured parent’s direct children. The second reads the selected page body to answer the specific question. |
| 2:20–2:50 | `Add “Owner: Bill” to that page` | Show the appended line on the page. The existing report and citations stay above it. |
| 2:50–3:35 | `/compact` then `/context` | MiniMax summarizes the actual completed turns in this hosted chat. Show the displayed method, compaction count, summary and saved page link. If it reports local excerpts, identify those as the fallback. |
| 3:35–4:00 | `What does Release notes say about the owner?` | Check the answer against **Owner: Bill** on the page. If demonstrating deletion, follow with `Archive that page` only while the selected page is the **Release notes** page you created for this demo. This moves it to Notion Trash. [Notion’s Trash behavior](https://developers.notion.com/reference/trash-page) |

Page discovery searches only the titles of the configured parent’s direct children. To find a fact inside a page, give its title and ask about the contents. Loopy searches the retrieved text of that page.

If the live connection drops during a write, inspect the page under the demo parent before repeating the request. The page or appended line may already be there.

### Replay in the interactive CLI

This transcript uses local rehearsal data. Change `--mode rehearsal` to `--mode preview` to run the same conversation with live web search and hosted summarization. Use `--mode live` for the dedicated Notion parent after configuring the connection.

```bash
loopy research --mode rehearsal --interactive --show-playbook <<'CHAT'
Search the web for the official Notion endpoint to read a page as Markdown.
Save that to Notion as Release notes
Find Release notes in Notion
What does Release notes say about Markdown?
Add “Owner: Bill” to that page
/compact
/context
What does Release notes say about the owner?
Archive that page
/quit
CHAT
```

A single-question CLI run without `--interactive` researches, publishes and verifies the brief in one pass. Use the TUI or `--interactive` when you want to review the answer before choosing to save.

## What carries over

**The playbook persists between runs.** On the first run the teacher writes instructions, section headings, a search limit and templates. The student follows that workflow for new research questions. Preview and live share a local playbook cache. Rehearsal has its own cache. Use `--playbook PATH` to choose a file, `--show-playbook` to display it and `--rebuild` to ask the teacher to regenerate it.

**Conversation memory belongs to the chat.** `/context` shows the estimated application budget, recent turns, compaction count and available notes. Loopy automatically summarizes older completed exchanges when history would exceed the budget. `/compact` runs the summarizer on completed turns immediately. Page links and decisions can survive in the notes. A later request for saved content reads the page again. The scripted rehearsal runs locally. In hosted research the student writes the summary, with a local excerpt fallback if summarization fails.

**The conversation model sets the default threshold.** In hosted research, GLM writes one reusable playbook. MiniMax handles subsequent turns and summarizes the chat. The GLM threshold applies when full GLM-5.3 handles ordinary chat or is selected as the research student.

| Model running the conversation | Estimated input limit | Reply reserve | Total budget |
| --- | ---: | ---: | ---: |
| MiniMax-M3.1-Flash | 16,000 | 2,200 | 18,200 |
| GLM-5.3 | 70,000 | 2,200 | 72,200 |

The input estimate includes instructions, conversation history, tool definitions and tool results. For these two models, Loopy downloads the corresponding pinned tokenizer on first use and reuses it locally. If the tokenizer is unavailable, Loopy counts UTF-8 bytes conservatively and displays that fallback in `/context`. Provider message formatting can affect the final count. [MiniMax tokenizer](https://huggingface.co/MiniMaxAI/MiniMax-M3.1-Flash/blob/ce7f4df87d2e05262f5775f373dac4772f134041/tokenizer.json) · [GLM tokenizer](https://huggingface.co/zai-org/GLM-5.3/blob/ba32f8c19c8738e2c57c71798c601d477a7bf844/tokenizer.json)

Loopy keeps complete turns at the limit and summarizes older turns when the next request would exceed it. `--context-budget N` overrides the **total**, including the reply reserve. Use `/compact` to show a real summary during the four-minute demo without filling the window.

## Where the model choice comes from

In the AppWorld analysis, MiniMax-M3.1-Flash recovered **30 of 34** eligible held-out tasks it had failed alone when it could call a Python function built by **GLM-5.3-Flash**. Eligibility required an available function and a scenario the student had also failed on the development version. The Notion demo applies that teacher–student idea to another task, using the full GLM-5.3 teacher and a JSON playbook. [Analysis](../results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Eligibility and protocol](../experiments/stage2/PROTOCOL_PART_A.md)

## Why compact a million-token conversation?

In an agent, context engineering decides which instructions, turns, sources and tool outputs the model sees next. The surrounding harness also routes tool calls and checks the resulting state. For example, reading a saved Notion page back verifies the write. Selecting relevant passages from that read for MiniMax is a context decision. [Anthropic’s 2026 description of an agent harness](https://www.anthropic.com/research/managed-agents)

The effective window depends on the task and the score you require. On Context Arena’s eight-needle MRCR v2 conversation-recall test, full GLM-5.3 at high reasoning effort scored 94.3% in the 32K bin, 89.6% at 64K, 69.3% at 128K and 41.9% at 512K. For an illustrative 80% text-match target, 64K was the longest tested bin that met it. The 70,000-token trigger is close to the upper edge of that bin (65,536 tokens). Its recall score on the Notion workflow is unknown. On a different task, Mercor measured 78.0% for GLM-5.3 at max reasoning on 100 public multi-document questions averaging about 100K tokens each. [Context Arena results](https://contextarena.ai/?needles=8&showExtra=true&models=z-ai%2Fglm-5.3%7Chigh) · [Mercor AA-LCR results](https://www.mercor.com/apex/mercor-extended/ots-held-out-aa-lcr-leaderboard/)

As of December 6, 2026, Context Arena’s full eight-needle leaderboard includes the older MiniMax-M3 and has no result for M3.1-Flash. Nebius lists up to one million tokens for M3.1-Flash, and MiniMax reports 60.3 on LOCA-Bench 256K. Loopy uses 16,000 input tokens as a starting point for short research conversations. Measuring an effective window for this task would require running the same page-selection and follow-up questions with different amounts of history and checking the answers against Notion. [Context Arena data](https://contextarena.ai/api/needle-summary?needles=8) · [Nebius MiniMax-M3.1-Flash](https://nebius.com/models/MiniMaxAI/MiniMax-M3.1-Flash) · [MiniMax model card](https://huggingface.co/MiniMaxAI/MiniMax-M3.1-Flash#benchmarks)

For the presentation, show what survived compaction, then verify the saved detail against Notion. Microsoft’s 2026 CompactionBench study analyzed 13.5 million coding-agent sessions and evaluated how compaction affects downstream work. That motivates checking the next action as well as displaying a summary. [CompactionBench](https://www.microsoft.com/en-us/research/publication/benchmarking-long-horizon-agent-context-compaction-with-compactionbench/)
