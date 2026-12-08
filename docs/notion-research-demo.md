# Plan dinner and save the recipe to Notion in four minutes

Open one Loopy chat. Start with an ordinary dinner-party question, ask it to find a burger recipe for two, then save the recipe and check a detail against the page. Full GLM-5.3 handles the hosted conversation. It can answer directly, call a web research specialist, or call a Notion specialist. Both specialists use MiniMax-M3.1-Flash in the same app process and share the chat’s current draft and selected page. The activity trace shows each handoff.

## How the assistant works

![From a user request through GLM, MiniMax, Exa, and a verified Notion page](figures/loopy-agent-workflow.png)

1. **Receive the request.** The terminal and browser run the same chat. Explicit local task commands go straight to SQLite. For a hosted conversation, PydanticAI gives GLM-5.3 the current message, selected history and two delegation tools. GLM can answer directly. Loopy also recognizes explicit destinations such as “save this answer to Notion.”
2. **Research the question.** In the web role, MiniMax chooses a query, gets excerpts and source IDs from Exa through the Model Context Protocol (MCP), then uses those observations to decide whether to search again or submit its draft. The cached playbook allows one to three searches within an eight-step tool loop. Loopy checks the draft’s citations against the returned IDs. On supported tool validation errors, GLM can give MiniMax one corrective hint that turn.
3. **Save on request.** A web search leaves a cited draft in chat. In live mode, Loopy sends the requested title and stored draft to Notion’s official hosted MCP, then fetches the new page by its returned ID. The chat shows **Saved to Notion** after the title, contents and links pass readback. You can request the search and save in one message.

The teacher’s reusable research playbook, the rolling conversation summaries, and the exact draft each serve a different purpose. The playbook guides future research, the summaries carry earlier context into new model requests, and the exact draft is what gets saved. [Workflow slide PNG](figures/loopy-agent-workflow.png) · [Editable SVG](figures/loopy-agent-workflow.svg)

## Start Loopy

From the repository root on macOS or Linux, use Python 3.11 or newer.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[research,browser]'
```

Run `loopy` for the terminal app. For the same interface in a browser, run `loopy --browser` and open [Loopy on this computer](http://127.0.0.1:8000). Start the recipe walkthrough in **live** mode to open the result in Notion, or **preview** to practice with a temporary page.

| Default mode | What selects it | Sources and page destination |
| --- | --- | --- |
| `rehearsal` | No keys | The offline assistant supports local tasks. Its scripted worker uses five recorded Notion/MCP documentation excerpts and temporary simulated pages. |
| `preview` | `NEBIUS_API_KEY` | Hosted conversation and live Exa MCP web search. Simulated pages last for this chat. |
| `live` | `NEBIUS_API_KEY` and `NOTION_PARENT_PAGE_ID` | Hosted conversation and live Exa MCP web search. Page operations use Notion’s hosted MCP under your existing parent page. |

The app selects the mode on startup. To choose one explicitly, use `loopy --mode preview`, for example. The browser accepts the same options, including `loopy --browser --mode preview`.

## Connect Nebius and Notion

1. For a new configuration, run `cp .env.example .env` in the repository root. Set `NEBIUS_API_KEY` to your Nebius Token Factory key. You can now ask the hosted assistant to search the web. Loopy sends searches to Exa’s hosted MCP at `https://mcp.exa.ai/mcp`, which accepts keyless searches. Web-only requests work before Notion sign-in in both preview and live mode. [Nebius API key instructions](https://docs.tokenfactory.nebius.com/api-reference/introduction#authentication) · [Exa MCP](https://exa.ai/docs/get-started/exa-mcp)
2. For live pages, choose an existing Notion page where you can create child pages. Copy the 32-character page ID at the end of its URL path into `NOTION_PARENT_PAGE_ID` in `.env`. Hyphens are optional. Loopy creates, finds, reads and edits direct children of this parent.
3. Run `loopy notion login`. It opens Notion’s OAuth consent screen in your default browser for the official server at `https://mcp.notion.com/mcp`. Authorize Loopy in the workspace containing your parent page, then return to the terminal. Loopy saves the sign-in on this computer for later terminal, browser and research CLI sessions. If Loopy asks you to sign in again, rerun the same command. [Connect to Notion MCP](https://developers.notion.com/guides/mcp/get-started-with-mcp)

If you used the earlier internal Notion connection, keep your parent page ID and run `loopy notion login`. You can omit the old `NOTION_TOKEN` setting. Loopy reads `.env` from the current directory. To reuse another file, run `loopy --env-file /path/to/.env` or `loopy --browser --env-file /path/to/.env`.

In live mode, Loopy opens an authenticated MCP session on the first Notion operation in a turn. It calls `tools/list` to discover Notion’s schemas and validates the arguments before sending `tools/call`. A save calls `notion-create-pages` and then `notion-fetch` with the returned page ID. A title lookup uses `notion-search` and the configured parent’s child-page list. Appending uses `notion-update-page`, and an authorized move to Trash uses `notion-delete-pages`. Web research calls `web_search_exa` on Exa’s hosted server and passes the resulting excerpts and links to the researcher. [Notion page tools](https://developers.notion.com/guides/mcp/tools-pages-reference) · [Exa MCP](https://exa.ai/docs/get-started/exa-mcp)

## Four-minute walkthrough

Use the ordinary assistant chat and a parent without a child already named **Saturday burgers**. If live search latency matters during a talk, prepare a second chat with the cited recipe already on screen.

| Time | Say or type | What to show |
| --- | --- | --- |
| 0:00–0:35 | “I’m having someone over for dinner on Saturday. Can you help me write a casual invitation?” | GLM drafts the invitation. You can start with any ordinary question. |
| 0:35–1:45 | “Find a burger recipe for two first-time cooks. Give me a shopping list and steps I can follow at the stove.” | Check the quantities and cooking directions. Expand **Activity details** to show GLM delegating to MiniMax and the searches MiniMax ran. |
| 1:45–2:35 | “Write the recipe to Notion as Saturday burgers” | The Notion specialist uses the recipe from the previous turn. Look for page creation followed by readback of the title, body and source links. Open the page URL in live mode. |
| 2:35–3:10 | `/context`, then `/compact` | Show the verbatim turns first. Then show the rolling notes, the before-and-after token counts and the saved page reference. |
| 3:10–4:00 | “What does the Saturday burgers page say about the ingredients?” | Show the Notion read in the trace. Compare the answer with the ingredient quantities on the saved page. |

For a **one-turn** version, say **“Find me a great burger recipe for two, save that to my Notion page.”** Loopy searches the web for the recipe, creates a child page under the configured parent, and reads it back before showing the link. Add “as Saturday burgers” to choose a title. An immediate follow-up such as “For the recipe, use the web and then save your findings to my Notion pages” returns the verified page from that search. Starting another search starts a new draft.

Other page requests work in the same chat. Try `Find Saturday burgers in Notion` or `Add “Serve with slaw” to that page`. Page search matches the titles of the configured parent’s direct children. A question about a specific page retrieves its contents. `Archive that page` moves the selected page to Trash. If the connection drops during a write, inspect the destination before retrying. [Notion MCP page tools](https://developers.notion.com/guides/mcp/tools-pages-reference)

After finding the page, ask “Can you show the notes here?” to read the whole page in chat. If the search found several pages, choose one by number. Follow with “Could you create a new Notion page and put all of the information there?” Loopy copies the full page, including its source links, and opens the saved copy by ID to check it. If you leave out the title, the copy is called **Copy of Saturday burgers**.

For a class presentation, try the same flow with a study question. Start with “I'm new to machine learning. Use everyday language and give me an example I can work through on paper.” Then ask “Research how a perceptron works for my AI class.” Read the worked example together, then say “Save your findings in my Notion page, call it AI COMS4701: Perceptron as a title of the page.” Open the returned link. An immediate “Yes, create it” returns the same verified page. You can also revise an ordinary chat answer and say “Save your last answer to Notion as Study notes” to keep the revision.

You can suggest the title in a separate sentence after the lesson.

> Great, I want to learn it on my way to work. Could you save it to my new Notion page? Maybe call it "AI topic: Perceptron"

You can also name a new page first and refer back to the answer for its contents.

> Can you create a new Notion page titled with "AI topic: Perceptron" and put the information there?

Loopy creates a child page with that title and reads it back to check the lesson and its links. If the chat contains both a research brief and a later rewritten explanation, say “save the research brief” or “save your last answer” to choose which version to keep.

For a hosted introductory lesson, the teacher gets one chance to check the student's worked example against the user's question, stated preferences and source excerpts. It can keep the draft or revise it. Loopy validates the revised citation IDs. If the review is unavailable or invalid, the original cited draft remains available and **Activity details** records the outcome.

During a tool retry, **Teacher hint** shows GLM's advice to MiniMax. For example, if MiniMax omits the passage numbers when reading a page, GLM sees the missing field and the expected arguments. If GLM supplies no extra hint, MiniMax still gets Loopy's instructions for correcting the call. **Saved to Notion** appears once the page passes readback.

## Create a formatted page

For a page that needs no web research, try **“Create a Notion page titled ‘Saturday picnic for two’. Give me a shopping table with quantities for sandwiches and fruit, a packing checklist, and three things I can do the night before.”** In hosted mode MiniMax drafts the body, and GLM can check the shopping quantities and preparation steps before saving. Loopy publishes the page and checks the saved formatting. A title-only request creates an empty page.

To supply exact content, paste the whole message below into the terminal or browser chat and press Enter once. This works in rehearsal with temporary pages or in live mode under your configured parent.

~~~~text
Create a Notion page titled "Our picnic packing list" with this Markdown:
## Lunch for two

| Ingredient | Quantity |
| --- | --- |
| Sandwiches | 2 |
| Apples | 2 |
| Drinking water | 2 bottles |

- [x] Wash the apples
- [ ] Chill the water overnight
- [ ] Pack the sandwiches with an ice pack before leaving
~~~~

In live mode, open the returned Notion link to inspect the table and checkboxes. In rehearsal or preview, ask Loopy to show the simulated page in chat. Loopy uses the pasted Markdown as the exact content to publish. For a technical audience you can also supply a fenced code block. The readback checks table cells, checkbox states, links, code language and indentation. [Notion Markdown reference](https://developers.notion.com/guides/data-apis/notion-flavored-markdown)

To check your workspace, run `loopy notion login` and then the opt-in integration test below. The test creates a uniquely named child under your configured parent and fetches it again through a second official Notion MCP session. It checks the title, table cells, checkbox states, fenced code and links, appends a paragraph, and moves the test page to Trash. Set `LOOPY_TEST_ENV_FILE` if your `.env` lives elsewhere.

```bash
python -m pip install -e '.[dev,research]'
LOOPY_TEST_LIVE_NOTION=1 python -m pytest -q tests/test_research_tools.py -k live_notion_formatted_page_round_trip
```

## Offline rehearsal and direct worker access

With no keys, start `loopy` and try `Add a task to buy burger buns`, `Show my tasks` and `Mark task 1 done` (use the ID Loopy returned). These explicit commands use a local SQLite database that persists across sessions. `LOOPY_TASKS_PATH` overrides its location.

For a research rehearsal, ask `Research how MCP connects to Notion`, followed by `Save that to Notion as Release notes`. The recorded sources cover Notion documentation. Use preview or live for a web recipe. [Example source used in rehearsal](https://developers.notion.com/guides/data-apis/working-with-markdown-content)

You can also talk to the worker directly. In the UI, `/research` starts a separate rehearsal conversation, `/research mode preview` or `/research mode live` switches that conversation’s mode, and `/research exit` returns to the assistant. In the standalone CLI, interactive mode lets you review a draft before saving. A one-shot invocation publishes and reads back the brief automatically in the selected destination. Use `loopy research --mode live` with a question to save it under the same Notion parent as the chat.

```bash
loopy research --mode rehearsal --interactive --show-playbook "How does MCP connect to Notion?"
loopy research --mode rehearsal "How does MCP connect to Notion?"
```

## What Loopy keeps

**The playbook** contains research instructions, section and search templates, and a search limit. The teacher generates it on first use. Preview and live share the hosted cache. Rehearsal has its own cache. In the research CLI, use `--playbook PATH` to select a file, `--show-playbook` to inspect it and `--rebuild` to regenerate it. If tool selection fails validation, the worker can ask the teacher for one correction in that turn. The teacher receives the validation problem and offered tool schemas. The correction guides a retry and expires with the turn. Runtime teaching uses instructions and a validated JSON playbook. Adaptive rent/coach/compile selection and learning new executable skills during chat belong to the research proposal. [Saved GLM playbook](examples/notion-glm-playbook.json)

### How the context window slides

![GLM’s 72,200-token budget divided into 66,500 input, a 3,500-token buffer and 2,200 for the reply](figures/loopy-context-window.png)

GLM summarizes the assistant chat. MiniMax summarizes the shared specialist history. Before a new request, Loopy counts the instructions, tools, conversation and current input. When that estimate would exceed the usable input, Loopy folds a prefix of the oldest completed exchanges into the rolling notes. Recent exchanges that fit remain verbatim. The active user message and its in-progress tool calls and results travel together. An active request that is already too large on its own stops before the model call.

| Loopy default, in estimated tokens | Usable input | Safety buffer | Reply reserve | Total |
| --- | ---: | ---: | ---: | ---: |
| GLM-5.3 assistant | 66,500 | 3,500 | 2,200 | 72,200 |
| MiniMax-M3.1-Flash worker | 15,200 | 800 | 2,200 | 18,200 |

Loopy reserves the reply first, then sets aside 5% of the remaining input allowance, rounded down. This leaves room for differences between local token estimates and provider formatting. The estimate uses the model’s pinned tokenizer when available and a conservative UTF-8 byte counter otherwise. With `--context-budget N`, the same formula applies to the custom total. A final MiniMax research draft can use up to 6,000 output tokens when unused input space permits. The safety buffer stays reserved.

Use `/context` to see the **estimated tokens and percentage of stored history** occupied by summary notes and complete verbatim turns. The percentage describes space used. Checking whether a particular fact survived requires a follow-up question. **Last prepared input** shows the history that fit alongside the instructions, current message and tools for the most recent preparation. New replies can enter storage afterward, and a long tool result can leave less room for notes. `/compact` folds all completed turns on demand, shows the old and new token counts, and displays the resulting notes. If a model summary is unavailable, the report identifies the local-excerpt fallback. Recent page references and source links are retained within the notes budget. A question about a saved page reads it again. [Context slide PNG](figures/loopy-context-window.png) · [Editable SVG](figures/loopy-context-window.svg)

In a hosted GLM reading-group rehearsal, we lowered the total budget to 4,200 tokens so compaction would happen in six turns. Loopy folded three earlier turns from 869 estimated tokens into 135 tokens of notes. After the sixth reply, three verbatim turns occupied another 1,098 tokens. That made the stored history 11% notes and 89% verbatim conversation. A subsequent question recovered the agreed meeting place, the Juniper Room. These figures describe this rehearsal. The split changes with each conversation.

To change the assistant model, use `--model` or `LOOPY_MODEL`. An OpenAI-compatible endpoint can use `--base-url` or `LOOPY_BASE_URL` with `LOOPY_API_KEY`. The research models have separate settings in `.env.example`. [GLM tokenizer](https://huggingface.co/zai-org/GLM-5.3/blob/ba32f8c19c8738e2c57c71798c601d477a7bf844/tokenizer.json) · [MiniMax tokenizer](https://huggingface.co/MiniMaxAI/MiniMax-M3.1-Flash/blob/ce7f4df87d2e05262f5775f373dac4772f134041/tokenizer.json)

## Research evidence

**Why these models?** On AppWorld, MiniMax-M3.1-Flash recovered **30 of 34 eligible held-out tasks** with a Python function built by **GLM-5.3-Flash**. Each was a task MiniMax failed alone in a scenario with an available function and a failed development version. The demo uses full GLM-5.3 and a JSON playbook. Measuring reliability on the recipe and Notion workflow requires a separate evaluation. [Analysis](../results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Eligibility and protocol](../experiments/stage2/PROTOCOL_PART_A.md)

**Why compact?** The harness selects which turns, tool results and page excerpts a model sees next. Reading the page again checks whether the assistant can still use the result after compaction. [Agent harness design](https://www.anthropic.com/research/managed-agents)

On Context Arena’s eight-needle MRCR v2 conversation-recall test, full GLM-5.3 at high reasoning effort scored 94.3% at 32K, 89.6% at 64K, 69.3% at 128K and 41.9% at 512K. Loopy’s buffered 66,500-token input threshold sits near the 64K test bin. Other tasks have different recall requirements. Mercor reports 78.0% for GLM-5.3 Max on the original AA-LCR multi-document test. [Context Arena results](https://contextarena.ai/?needles=8&showExtra=true&models=z-ai%2Fglm-5.3%7Chigh) · [Mercor AA-LCR results](https://www.mercor.com/apex/mercor-extended/ots-held-out-aa-lcr-leaderboard/)

Nebius lists up to one million tokens for MiniMax-M3.1-Flash. MiniMax reports 60.3 on LOCA-Bench 256K. The Context Arena eight-needle dataset on December 7, 2026 included the older MiniMax-M3. Loopy sets a 16,000-token nominal worker input budget and holds 800 tokens in reserve, leaving 15,200 for short research turns. To evaluate either limit on this task, vary the amount of intervening chat and compare the post-compaction answers with the saved page. Microsoft’s CompactionBench likewise checks downstream task performance after compaction. [Context Arena data](https://contextarena.ai/api/needle-summary?needles=8) · [Nebius model listing](https://nebius.com/models/MiniMaxAI/MiniMax-M3.1-Flash) · [MiniMax benchmarks](https://huggingface.co/MiniMaxAI/MiniMax-M3.1-Flash#benchmarks) · [CompactionBench](https://www.microsoft.com/en-us/research/publication/benchmarking-long-horizon-agent-context-compaction-with-compactionbench/)
