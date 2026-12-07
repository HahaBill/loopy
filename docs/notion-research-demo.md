# Plan dinner and save the recipe to Notion in four minutes

Open one Loopy chat. Start with an ordinary dinner-party question, ask it to find a burger recipe for two, then save the recipe and check a detail against the page. Full GLM-5.3 handles the hosted conversation. It can answer directly, call a web research specialist, or call a Notion specialist. Both specialists use MiniMax-M3.1-Flash in the same app process and share the chat’s current draft and selected page. The activity trace shows each handoff.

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
| `rehearsal` | No keys | The offline assistant supports local tasks. Its scripted worker uses five recorded Notion/MCP documentation excerpts and temporary pages. |
| `preview` | `NEBIUS_API_KEY` | Hosted conversation and live Exa web search. Pages are temporary and belong to this chat. |
| `live` | Nebius key plus both Notion settings | Hosted conversation and live web search. Pages persist under the configured Notion parent. |

The app selects the mode on startup. To choose one explicitly, use `loopy --mode preview`, for example. The browser accepts the same options, including `loopy --browser --mode preview`.

## Connect Nebius and Notion

1. For a new configuration, run `cp .env.example .env` in the repository root. Create a Nebius Token Factory key and set `NEBIUS_API_KEY` in the file. This enables the hosted assistant and live recipe search. Hosted model calls go to Nebius and can incur charges. Exa's public MCP server accepts searches without an Exa key at its free rate limit. [Nebius API key instructions](https://docs.tokenfactory.nebius.com/api-reference/introduction#authentication) · [Exa search setup](https://exa.ai/docs/get-started/exa-mcp)
2. For live pages, create an internal Notion connection for the workspace. Copy its token into `NOTION_TOKEN`. Enable **Read content** and **Insert content** for the recipe walkthrough. Enable **Update content** for appending text, archiving pages and restoring a leading heading if Notion absorbs it into the title. [Notion developer portal](https://app.notion.com/developers/connections) · [Connection capabilities](https://developers.notion.com/reference/capabilities)
3. On the parent page where the recipe should go, choose **••• → Add connections** and select your connection. Copy the page ID from its link into `NOTION_PARENT_PAGE_ID`. Use the 32 hexadecimal characters at the end of the URL path, with or without hyphens. Start Loopy and check the page destination shown in the interface. [Notion page access](https://developers.notion.com/guides/authorization/overview#connection-permissions)

Loopy reads `.env` from the current directory. To reuse another file, run `loopy --env-file /path/to/.env` or `loopy --browser --env-file /path/to/.env`.

## Four-minute walkthrough

Use the ordinary assistant chat and a parent without a child already named **Saturday burgers**. If live search latency matters during a talk, prepare a second chat with the cited recipe already on screen.

| Time | Say or type | What to show |
| --- | --- | --- |
| 0:00–0:35 | “I’m having someone over for dinner on Saturday. Can you help me write a casual invitation?” | GLM drafts the invitation. You can start with any ordinary question. |
| 0:35–1:45 | “Find a burger recipe for two first-time cooks. Give me a shopping list and steps I can follow at the stove.” | Check the quantities and cooking directions. Expand **Activity details** to show GLM delegating to MiniMax and the searches MiniMax ran. |
| 1:45–2:35 | “Write the recipe to Notion as Saturday burgers” | The Notion specialist uses the recipe from the previous turn. Look for page creation followed by readback of the title, body and source links. Open the page URL in live mode. |
| 2:35–3:10 | `/compact` then `/context` | Show the assistant’s summary, how it was produced, the compaction count and the saved page reference. |
| 3:10–4:00 | “What does the Saturday burgers page say about the ingredients?” | Show the Notion read in the trace. Compare the answer with the ingredient quantities on the saved page. |

For a **one-turn** version, say **“Find me a great burger recipe for two, save that to my Notion page.”** Loopy searches the web for the recipe, creates a child page under the configured parent, and reads it back before showing the link. Add “as Saturday burgers” to choose a title. An immediate follow-up such as “For the recipe, use the web and then save your findings to my Notion pages” returns the verified page from that search. Starting another search starts a new draft.

Other page requests work in the same chat. Try `Find Saturday burgers in Notion` or `Add “Serve with slaw” to that page`. Page search matches the titles of the configured parent’s direct children. A question about a specific page retrieves its contents. `Archive that page` moves the selected page to Trash. If the connection drops during a write, inspect the destination before retrying. [Notion Trash behavior](https://developers.notion.com/reference/trash-page)

For a class presentation, try the same flow with a study question. Start with “I'm new to machine learning. Use everyday language and give me an example I can work through on paper.” Then ask “Research how a perceptron works for my AI class.” Read the worked example together, then say “Save your findings in my Notion page, call it AI COMS4701: Perceptron as a title of the page.” Open the returned link. An immediate “Yes, create it” returns the same verified page. You can also revise an ordinary chat answer and say “Save your last answer to Notion as Study notes” to keep the revision.

You can suggest the title in a separate sentence after the lesson.

> Great, I want to learn it on my way to work. Could you save it to my new Notion page? Maybe call it "AI topic: Perceptron"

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

Open the returned page to see the editable table and checkboxes. Pasted Markdown is treated as the exact content to publish. For a technical audience you can also supply a fenced code block. The readback checks table cells, checkbox states, links, code language and indentation. [Notion Markdown reference](https://developers.notion.com/guides/data-apis/notion-flavored-markdown)

To check a new workspace before the presentation, run the live integration test below with your configured `.env`. It creates one uniquely named page, inspects its native blocks and table cells, appends a paragraph, and moves the test page to Trash. Set `LOOPY_TEST_ENV_FILE` if the configuration lives elsewhere.

```bash
LOOPY_TEST_LIVE_NOTION=1 python -m pytest -q tests/test_research_tools.py -k live_notion_formatted_page_round_trip
```

## Offline rehearsal and direct worker access

With no keys, start `loopy` and try `Add a task to buy burger buns`, `Show my tasks` and `Mark task 1 done` (use the ID Loopy returned). These explicit commands use a local SQLite database that persists across sessions. `LOOPY_TASKS_PATH` overrides its location.

For a research rehearsal, ask `Research how MCP connects to Notion`, followed by `Save that to Notion as Release notes`. The recorded sources cover Notion documentation. Use preview or live for a web recipe. [Example source used in rehearsal](https://developers.notion.com/guides/data-apis/working-with-markdown-content)

You can also talk to the worker directly. In the UI, `/research` starts a separate rehearsal conversation, `/research mode preview` or `/research mode live` switches that conversation’s mode, and `/research exit` returns to the assistant. In the standalone CLI, interactive mode lets you review a draft before saving. A one-shot invocation publishes and verifies the brief automatically in the selected destination.

```bash
loopy research --mode rehearsal --interactive --show-playbook "How does MCP connect to Notion?"
loopy research --mode rehearsal "How does MCP connect to Notion?"
```

## What Loopy keeps

**The playbook** contains research instructions, section and search templates, and a search limit. The teacher generates it on first use. Preview and live share the hosted cache. Rehearsal has its own cache. In the research CLI, use `--playbook PATH` to select a file, `--show-playbook` to inspect it and `--rebuild` to regenerate it. If tool selection fails validation, the worker can ask the teacher for one correction in that turn. The teacher receives the validation problem and offered tool schemas. The correction guides a retry and expires with the turn. Runtime teaching uses instructions and a validated JSON playbook. Adaptive rent/coach/compile selection and learning new executable skills during chat belong to the research proposal. [Saved GLM playbook](examples/notion-glm-playbook.json)

**Conversation memory** has a separate budget for each model. GLM summarizes the assistant chat. MiniMax summarizes the shared specialist history. Loopy automatically compacts older completed turns before the next request would exceed its estimated input limit. `/compact` runs that process on demand in the active conversation. `/context` shows the input limit, counter, summary and compaction method, including when Loopy fell back to local excerpts. Loopy retains recent page references and source links within the notes budget. A page-content question retrieves the page again.

| Default model and role | Estimated input limit | Reply reserve |
| --- | ---: | ---: |
| GLM-5.3, personal assistant | 70,000 tokens | 2,200 tokens |
| MiniMax-M3.1-Flash, research and Notion worker | 16,000 tokens | 2,200 tokens |

When MiniMax has finished searching, it can use spare room in the same context budget for a final draft of up to 6,000 output tokens on Nebius. If its tool reply cuts off, the worker can draft once from the sources already retrieved. Loopy checks the section structure and citation IDs before the draft can be published.

The estimate includes instructions, conversation, tool schemas and tool results. The app uses pinned tokenizers when available and a conservative UTF-8 byte counter otherwise. `--context-budget N` overrides the **total** per conversation, including the reply reserve. To change the assistant model, use `--model` or `LOOPY_MODEL`. An OpenAI-compatible endpoint can use `--base-url` or `LOOPY_BASE_URL` with `LOOPY_API_KEY`. The research models have separate settings in `.env.example`. [GLM tokenizer](https://huggingface.co/zai-org/GLM-5.3/blob/ba32f8c19c8738e2c57c71798c601d477a7bf844/tokenizer.json) · [MiniMax tokenizer](https://huggingface.co/MiniMaxAI/MiniMax-M3.1-Flash/blob/ce7f4df87d2e05262f5775f373dac4772f134041/tokenizer.json)

## Research evidence

**Why these models?** On AppWorld, MiniMax-M3.1-Flash recovered **30 of 34 eligible held-out tasks** with a Python function built by **GLM-5.3-Flash**. Each was a task MiniMax failed alone in a scenario with an available function and a failed development version. The demo uses full GLM-5.3 and a JSON playbook. Measuring reliability on the recipe and Notion workflow requires a separate evaluation. [Analysis](../results/pilot/stage2a/analysis_part_a_2026-11-25.json) · [Eligibility and protocol](../experiments/stage2/PROTOCOL_PART_A.md)

**Why compact?** The harness selects which turns, tool results and page excerpts a model sees next. Reading the page again checks whether the assistant can still use the result after compaction. [Agent harness design](https://www.anthropic.com/research/managed-agents)

On Context Arena’s eight-needle MRCR v2 conversation-recall test, full GLM-5.3 at high reasoning effort scored 94.3% at 32K, 89.6% at 64K, 69.3% at 128K and 41.9% at 512K. Loopy’s 70,000-token trigger sits near the 64K test bin. Other tasks have different recall requirements. Mercor reports 78.0% for GLM-5.3 Max on the original AA-LCR multi-document test. [Context Arena results](https://contextarena.ai/?needles=8&showExtra=true&models=z-ai%2Fglm-5.3%7Chigh) · [Mercor AA-LCR results](https://www.mercor.com/apex/mercor-extended/ots-held-out-aa-lcr-leaderboard/)

Nebius lists up to one million tokens for MiniMax-M3.1-Flash. MiniMax reports 60.3 on LOCA-Bench 256K. The Context Arena eight-needle dataset on December 7, 2026 included the older MiniMax-M3. Loopy’s 16,000-token worker limit is a starting point for short research turns. To evaluate either limit on this task, vary the amount of intervening chat and compare the post-compaction answers with the saved page. Microsoft’s CompactionBench likewise checks downstream task performance after compaction. [Context Arena data](https://contextarena.ai/api/needle-summary?needles=8) · [Nebius model listing](https://nebius.com/models/MiniMaxAI/MiniMax-M3.1-Flash) · [MiniMax benchmarks](https://huggingface.co/MiniMaxAI/MiniMax-M3.1-Flash#benchmarks) · [CompactionBench](https://www.microsoft.com/en-us/research/publication/benchmarking-long-horizon-agent-context-compaction-with-compactionbench/)
