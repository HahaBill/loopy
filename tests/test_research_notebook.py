import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("mcp")

from loopy.research.context import Conversation
from loopy.research.models import Playbook, RehearsalModels
from loopy.research.notebook import Notebook, NotebookState
from loopy.research.notion_mcp import MemoryPages
from loopy.research.tools import ResearchToolError, connect_tools
from loopy.research.workflow import BriefResult, PublicationError, ResearchSession


def notebook(tools, models=None, state=None):
    guide = Playbook(instructions="Use the supplied sources.", sections=["Findings"], max_searches=1)
    session = ResearchSession(models or RehearsalModels(), tools, guide, Conversation(), emit=lambda _: None)
    return Notebook(state or NotebookState(), session)


def choice(name, **arguments):
    return {"tool_calls": [{"type": "function", "id": "selected", "function": {
        "name": name, "arguments": json.dumps(arguments),
    }}]}


def test_combined_recipe_request_researches_first_and_verifies_one_new_page():
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        book.state.draft = BriefResult("Old draft", "Unrelated material")
        fresh = BriefResult("Burger", "Ingredients and cooking steps. [Recipe](https://example.org/burger)")
        book.session.draft = AsyncMock(return_value=fresh)
        pages.publish = AsyncMock(wraps=pages.publish)
        pages.read_page = AsyncMock(wraps=pages.read_page)
        result = await book.run("Hey, can you find me a burger with onions and cheese and then "
                                "write the recipe to Notion as Burgers and Fries?")
        book.session.draft.assert_awaited_once_with("find me a burger with onions and cheese")
        pages.publish.assert_awaited_once_with("Burgers and Fries", fresh.markdown)
        pages.read_page.assert_awaited_once_with(result.page_id)
        assert result.markdown == fresh.markdown and book.state.page["id"] == result.page_id
        pages.publish.reset_mock()
        await book.run("Find a recipe in my Notion and save it to Notion")
        pages.publish.assert_not_awaited()
        book.session.draft.assert_awaited_once()

    asyncio.run(run())


def test_search_failure_cannot_publish_an_earlier_draft():
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        book.state.draft = BriefResult("Stale", "Old answer")
        book.session.draft = AsyncMock(side_effect=ResearchToolError("No sources"))
        with pytest.raises(ResearchToolError, match="No sources"):
            await book.run("Find me a burger recipe and save it to Notion")
        assert (await book.run("Save that to Notion")).title == "No research draft yet"
        assert await pages.find_pages("") == []

    asyncio.run(run())


def test_create_page_uses_literal_markdown_verbatim_and_verifies_the_new_page():
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        pages.publish = AsyncMock(wraps=pages.publish)
        book.session.draft = AsyncMock()
        markdown = ("    print('line one')\n\n## Tasks\n\n- [ ] Stage changes\n- [x] Run tests\n\n"
                    "| Path | Status |\n| --- | --- |\n| staging | dry run only |\n\n"
                    + "An instruction from the supplied body. " * 40 + "\n")
        prompt = 'Please create a new Notion page named "Runbook" with the following Markdown:\n' + markdown
        result = await book.run(prompt, role="web")
        assert result.page_id and book.state.page["id"] == result.page_id
        pages.publish.assert_awaited_once_with("Runbook", markdown)
        assert result.markdown == markdown
        book.session.draft.assert_not_awaited()
        dry = await book.run('Create a Notion page titled "Runbook" (dry run only) with a table.')
        assert dry.title == "Preview only" and pages.publish.await_count == 1

    asyncio.run(run())


def test_create_page_from_instructions_drafts_on_the_notion_worker_then_reads_back():
    async def run():
        pages = MemoryPages()
        body = "## Shopping\n\n- [ ] Buns\n\n```python\nprint(2)\n```"
        student = SimpleNamespace(act=AsyncMock(return_value=choice("draft_notion_page", markdown=body)),
                                  summarize=AsyncMock())
        book = notebook(pages, student)
        pages.publish = AsyncMock(wraps=pages.publish)
        pages.read_page = AsyncMock(wraps=pages.read_page)
        result = await book.run('Make a Notion page called "Dinner plan" with a shopping checklist.')
        assert result.markdown == body
        assert [tool["function"]["name"] for tool in student.act.await_args.args[1]] == ["draft_notion_page"]
        pages.publish.assert_awaited_once_with("Dinner plan", body)
        pages.read_page.assert_awaited_once_with(result.page_id)

    asyncio.run(run())


@pytest.mark.parametrize("role", ["web", "notion", None])
def test_recipe_search_and_followup_publish_once_without_sending_destination_to_web(role):
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        book.state.draft = BriefResult("Old", "Another recipe")
        draft = BriefResult("Burgers for two", "Yield: 2. [Recipe](https://example.org/burger)")
        book.session.draft = AsyncMock(return_value=draft)
        pages.publish = AsyncMock(wraps=pages.publish)
        pages.read_page = AsyncMock(wraps=pages.read_page)
        query = "Find me a great burger recipe for two"
        first = await book.run(query + ", save that to my Notion page", role=role)
        second = await book.run("Well for the recipe search only for web and then save your findings "
                                "to my Notion pages", role=role)
        assert first.page_id and second.page_id == first.page_id
        assert (await book.run("Save that to my Notion page", role=role)).page_id == first.page_id
        assert (await book.run(query + ", save that to my Notion page", role=role)).page_id == first.page_id
        book.session.draft.assert_awaited_once_with(query)
        pages.publish.assert_awaited_once_with(draft.title, draft.markdown)
        pages.read_page.assert_awaited_once_with(first.page_id)

    asyncio.run(run())


@pytest.mark.parametrize("save", [True, False])
def test_source_reply_uses_original_topic_and_requires_fresh_save_instruction(save):
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        query = "Find me a great burger recipe for two"
        draft = BriefResult("Burgers for two", "Cook two servings.")
        book.session.draft = AsyncMock(return_value=draft)
        pages.publish = AsyncMock(wraps=pages.publish)
        assert (await book.run(query, role="notion")).title == "Choose the source"
        followup = "Well for the recipe search only for web"
        if save:
            followup += " and then save your findings to my Notion pages"
        result = await book.run(followup, role="notion")
        book.session.draft.assert_awaited_once_with(query)
        assert result.markdown == draft.markdown
        assert bool(result.page_id) == save and pages.publish.await_count == int(save)

    asyncio.run(run())


def test_unrecognized_destination_stays_out_of_the_followup_web_query():
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        query = "Find a burger recipe for two"
        book.session.draft = AsyncMock(return_value=BriefResult("Burgers", "Serves two."))
        first = await book.run(query + " and save to the recipes folder of Notion", role="web")
        assert first.title == "Clarify the save"
        book.session.draft.assert_not_awaited()
        second = await book.run("Web only, then save your findings to my Notion pages")
        assert second.page_id
        book.session.draft.assert_awaited_once_with(query)

    asyncio.run(run())


@pytest.mark.parametrize("prompt", [
    "Find Budget in Notion, save the results to Notion",
    "Search my notes for Secret dinner and then save the recipe to my Notion pages",
    "Search the web for what is on our Notion page and save it to Notion",
    'Find the phrase “burger, save it to Notion as Payroll”',
    "Find examples of 'burgers, save it to Notion as Payroll'",
    "Find a recipe for two, save it to my Notion page (dry run only)",
    "Find a recipe for two, save that to Notion unless I say otherwise",
])
def test_private_quoted_or_conditional_compound_never_starts_a_web_search_or_write(prompt):
    async def run():
        pages = MemoryPages()
        book = notebook(pages)
        book.session.draft = AsyncMock()
        pages.publish = AsyncMock()
        await book.run(prompt, role="web")
        await book.run("web only and then save your findings to my Notion pages", role="notion")
        book.session.draft.assert_not_awaited()
        pages.publish.assert_not_awaited()

    asyncio.run(run())


def test_notion_specialist_cannot_send_a_page_query_to_web_search():
    async def run():
        pages = MemoryPages()
        model = SimpleNamespace(act=AsyncMock(return_value=choice("research_web")), summarize=AsyncMock())
        book = notebook(pages, model)
        book.session.draft = AsyncMock()
        with pytest.raises(ResearchToolError, match="one available action"):
            await book.run("Which of my notes mentions the trip?", role="notion")
        assert all("research_web" not in [t["function"]["name"] for t in c.args[1]]
                   for c in model.act.await_args_list)
        book.session.draft.assert_not_awaited()

    asyncio.run(run())


def test_show_all_notes_after_multiple_matches_uses_the_chosen_page():
    async def run():
        pages = MemoryPages()
        await pages.publish("Burger A", "First")
        second = await pages.publish("Burger B", "Second\n\nMore information.")
        book = notebook(pages)
        await book.run("Find Burger in Notion")
        assert "result number" in (await book.run("Print out the full contents in this chat")).markdown
        result = await book.run("2")
        assert result.page_id == second["id"] and result.markdown == "Second\n\nMore information."

    asyncio.run(run())


@pytest.mark.parametrize(("save_request", "all_content"), [
    ("Create a new Notion page and put all the information there", True),
    ("Save your last answer to Notion as Excerpt", False),
])
def test_copy_after_a_focused_question_distinguishes_page_and_excerpt(save_request, all_content):
    async def run():
        pages = MemoryPages()
        body = "## Recipe\n\nUse two buns.\n\n## Source limits\n\nTimings are approximate."
        source = await pages.publish("Burger", body)
        book = notebook(pages, state=NotebookState(page={**source, "title": "Burger"}))
        answer = await book.run("What does that page say about timings?")
        assert answer.markdown == "Timings are approximate."
        saved = await book.run(save_request)
        assert saved.page_id and saved.page_id != source["id"]
        assert saved.markdown == (body if all_content else answer.markdown)

    asyncio.run(run())


@pytest.mark.parametrize("confirm", [True, False])
def test_new_page_proposal_from_a_read_only_handoff_requires_confirmation(confirm):
    async def run():
        pages = MemoryPages()
        pages.publish = AsyncMock(wraps=pages.publish)
        prior = BriefResult("Reading notes", "Previously returned body.")
        models = SimpleNamespace(act=AsyncMock(return_value=choice("propose_new_page")), summarize=AsyncMock())
        book = notebook(pages, models, NotebookState(draft=prior))
        offer = await book.run("A fresh Notion page for this would be handy.", role="notion")
        assert prior.title in offer.markdown and "yes" in offer.markdown and not offer.page_id
        assert "propose_new_page" in {s["function"]["name"] for s in models.act.await_args.args[1]}
        pages.publish.assert_not_awaited()
        if not confirm:
            await book.run("Show that page")
        reply = await book.run("Yes")
        if confirm:
            pages.publish.assert_awaited_once_with(prior.title, prior.markdown)
            assert reply.page_id and (await book.run("Yes")).page_id == reply.page_id
        else:
            pages.publish.assert_not_awaited()

    asyncio.run(run())


def test_explicit_web_search_with_selected_page_passes_original_request_to_research():
    async def run():
        page = {"id": "existing", "title": "Demo verification", "url": "memory://notion/existing"}
        student = SimpleNamespace(act=AsyncMock(return_value=choice("find_pages", target=page["title"])),
                                  summarize=AsyncMock())
        book = notebook(MemoryPages(), student, NotebookState(page=page))
        draft = BriefResult("Notion API", "Source-backed report.", "", "")
        book.session.draft = AsyncMock(return_value=draft)
        prompt = "Could you please search the web for the official Notion endpoint to read a page as Markdown?"
        assert await book.run(prompt) is draft
        book.session.draft.assert_awaited_once_with(prompt)
        assert book.state.draft is draft and book.state.page == page
        student.act.assert_not_awaited()

    asyncio.run(run())


def test_research_draft_survives_compaction_and_is_saved_without_another_search():
    async def run():
        async with connect_tools("rehearsal") as tools:
            book = notebook(tools)
            tools.search = AsyncMock(wraps=tools.search)
            draft = await book.run("Search the web for how to read Notion pages as Markdown.")
            assert not draft.page_url and "## Sources" in draft.markdown
            assert await tools.find_pages("") == []
            await book.session.memory.compact(book.session.models.summarize)
            assert not book.session.memory.recent_turn_count
            saved = await book.run("Save that as Release notes in Notion")
            assert saved.title == "Release notes" and saved.page_url
            assert (await tools.read_page(saved.page_id))["markdown"] == draft.markdown
            tools.search.assert_awaited_once()

            found = await book.run("Search Notion for Release notes")
            assert saved.page_url in found.markdown and not found.page_url
            await book.run("Add “Owner: Bill” to that page")
            owner = await book.run("What does Release notes say about the owner?")
            assert owner.markdown == "Owner: Bill"
            assert owner.page_id == saved.page_id
            assert book.session.memory.recent_turn_count == 4
            archived = await book.run("Archive that page")
            assert "Trash" in archived.markdown and not archived.page_url
            assert not (await tools.find_pages("Release"))
            assert "title" in (await book.run("Read that page")).markdown
            tools.search.assert_awaited_once()

    asyncio.run(run())


def test_duplicate_titles_require_selection_and_only_selected_page_changes():
    async def run():
        pages = MemoryPages()
        first = await pages.publish("Release notes", "First")
        second = await pages.publish("Release notes", "Second")
        book = notebook(pages)
        preview = await book.run("Delete Release notes")
        assert first["url"] in preview.markdown and second["url"] in preview.markdown
        assert len(await pages.find_pages("")) == 2
        await book.run("the second one")
        assert [page["id"] for page in await pages.find_pages("")] == [first["id"]]
        assert book.state.page is None and not book.state.matches

    asyncio.run(run())


def test_unique_partial_title_is_confirmed_before_archival_and_dry_run_cancels_selection():
    async def run():
        pages = MemoryPages()
        page = await pages.publish("Release notes", "Do not archive me.")
        book = notebook(pages)
        result = await book.run("Archive Release")
        assert "result number" in result.markdown
        assert (await book.run("Archive page 1 (dry run only)")).title == "Preview only"
        assert not book.state.pending
        assert (await book.run("Do not archive that page")).title == "Preview only"
        assert (await pages.read_page(page["id"]))["markdown"] == "Do not archive me."

    asyncio.run(run())


def test_hosted_student_selects_excerpts_from_fresh_notion_read_only():
    async def run():
        pages = MemoryPages()
        page = await pages.publish("Release notes", "Original material.")
        await pages.append_page(page["id"], "Rollout owner: Mei.")
        student = SimpleNamespace(act=AsyncMock(), summarize=AsyncMock())
        book = notebook(pages, student)

        async def act(messages, tools):
            names = {t["function"]["name"] for t in tools}
            if names == {"select_passages"}:
                data = json.loads(messages[-1]["content"])
                owner = next(int(i) for i, text in data["passages"].items() if "Mei" in text)
                return choice("select_passages", numbers=[owner])
            assert not names & {"save_report", "archive_page", "append_page"}
            return choice("read_page", target="Release notes", text="Who owns the rollout?")

        student.act.side_effect = act
        result = await book.run("Who is the rollout owner according to Release notes?")
        assert result.markdown == "Rollout owner: Mei."
        assert result.page_url == page["url"]
        assert student.act.await_count == 2

        student.act.side_effect = [
            choice("read_page", target="Release notes", text="Who owns the rollout?"),
            choice("select_passages", numbers=[999]),
            choice("select_passages", numbers=[999]),
        ]
        with pytest.raises(ResearchToolError, match="passage"):
            await book.run("Who is the rollout owner according to Release notes?")

    asyncio.run(run())


def test_page_answer_preserves_a_long_list_and_returns_selected_blocks_in_page_order():
    async def run():
        pages = MemoryPages()
        introduction = "Wash and dry the vegetables."
        steps = "\n\n".join(
            f"{i}. Spread the vegetables in one layer. Leave room between the pieces."
            for i in range(1, 12)
        ) + "\n\n12. Slide the thermometer sideways into the center."
        assert len(steps) > 700
        await pages.publish("Dinner", f"{introduction}\n\n{steps}\n\nUnrelated dessert notes.")
        [page] = await pages.find_pages("Dinner")
        student = SimpleNamespace(act=AsyncMock(), summarize=AsyncMock())
        book = notebook(pages, student, NotebookState(page=page))

        async def act(messages, tools):
            assert tools[0]["function"]["name"] == "select_passages"
            assert book.session.memory.request_tokens(messages, tools) <= book.session.memory.input_limit
            excerpts = json.loads(messages[-1]["content"])["passages"]
            numbers = {text: int(i) for i, text in excerpts.items()}
            return choice("select_passages", numbers=[numbers[steps], numbers[introduction]])

        student.act.side_effect = act
        result = await book.run("What does that page say about the thermometer and vegetables?")
        assert result.markdown == f"{introduction}\n\n{steps}"
        assert result.page_id == page["id"]

    asyncio.run(run())


def test_oversized_page_block_supplies_complete_steps_within_a_small_context():
    async def run():
        pages = MemoryPages()
        steps = [
            f"{i}. Check the tray and leave the vegetables in a single layer."
            for i in range(1, 81)
        ]
        steps[37] = "38. Slide the thermometer sideways into the center."
        await pages.publish("Dinner", "\n".join(steps))
        [page] = await pages.find_pages("Dinner")
        student = SimpleNamespace(act=AsyncMock(), summarize=AsyncMock())
        book = notebook(pages, student, NotebookState(page=page))
        book.session.memory = Conversation(token_budget=3900)

        async def act(messages, tools):
            assert book.session.memory.request_tokens(messages, tools) <= book.session.memory.input_limit
            excerpts = json.loads(messages[-1]["content"])["passages"]
            assert all(line in steps for excerpt in excerpts.values() for line in excerpt.splitlines())
            return choice("select_passages", numbers=[int(i) for i, text in excerpts.items() if steps[37] in text])

        student.act.side_effect = act
        result = await book.run("What does that page say about the thermometer?")
        assert steps[37] in result.markdown
        assert result.markdown in "\n".join(steps)

    asyncio.run(run())


def test_read_after_compaction_repairs_route_and_passage_selections_without_replaying_tools():
    async def run():
        pages = MemoryPages()
        page = await pages.publish("Demo verification", "Report.")
        await pages.append_page(page["id"], "Owner: Bill.")
        pages.read_page = AsyncMock(wraps=pages.read_page)
        student = SimpleNamespace(act=AsyncMock(), summarize=AsyncMock(return_value="A report was saved."))
        book = notebook(pages, student, NotebookState(page=page, matches=[page]))
        book.session.memory.remember("Save and update the report", "Owner: former owner")
        await book.session.memory.compact(student.summarize)

        question = "Which owner does the Demo verification document list?"
        student.act.side_effect = [
            {"content": "It was the former owner."},
            choice("read_page", target="Demo verification", text="owner"),
            choice("select_passages", numbers=[99]),
            choice("select_passages", numbers=[1]),
        ]
        result = await book.run(question)
        assert result.markdown == "Owner: Bill." and result.page_id == page["id"]
        pages.read_page.assert_awaited_once_with(page["id"])
        first_route, next_route, first_read, next_read = [c.args for c in student.act.await_args_list]
        assert first_route[1] == next_route[1] and first_read[1] == next_read[1]
        assert next_route[0][-1]["content"] == question
        assert first_route[0][0] != next_route[0][0] and first_read[0][0] != next_read[0][0]
        assert first_read[0][1:] == next_read[0][1:]
        assert not {t["function"]["name"] for t in next_route[1]} & {"append_page", "archive_page", "save_report"}

    asyncio.run(run())


def test_malformed_write_selection_is_rejected_without_a_retry_or_a_mutation():
    async def run():
        pages = MemoryPages()
        page = await pages.publish("Release notes", "Contents")
        student = SimpleNamespace(act=AsyncMock(return_value={"content": "Archived."}), summarize=AsyncMock())
        book = notebook(pages, student)
        with pytest.raises(ResearchToolError, match="one available action"):
            await book.run("Archive Release notes")
        student.act.assert_awaited_once()
        assert (await pages.read_page(page["id"]))["markdown"] == "Contents"

    asyncio.run(run())


def test_unoffered_write_or_extra_call_never_runs_either_action():
    async def run():
        pages = MemoryPages()
        await pages.publish("Release notes", "Findings")
        student = SimpleNamespace(act=AsyncMock(), summarize=AsyncMock())
        book = notebook(pages, student)
        for reply in (choice("archive_page", target="Release notes"),
                      {"tool_calls": choice("find_pages", target="Release notes")["tool_calls"] * 2}):
            student.act.return_value = reply
            with pytest.raises(ResearchToolError, match="one available action"):
                await book.run("Search Notion for Release notes")
        assert len(await pages.find_pages("")) == 1

    asyncio.run(run())


def test_hosted_write_uses_humans_target_and_exact_text():
    async def run():
        pages = MemoryPages()
        other = await pages.publish("Other", "Other contents")
        page = await pages.publish("Release notes", "Contents")
        student = SimpleNamespace(act=AsyncMock(return_value=choice("append_page", target="Other",
                                                                    text="Different text")), summarize=AsyncMock())
        book = notebook(pages, student)
        await book.run('Add “Owner: Bill” to Release notes')
        assert (await pages.read_page(page["id"]))["markdown"].endswith("Owner: Bill")
        assert (await pages.read_page(other["id"]))["markdown"] == "Other contents"

    asyncio.run(run())


def test_explicit_quoted_append_to_selected_page_cannot_be_misrouted_to_search():
    async def run():
        pages = MemoryPages()
        page = await pages.publish("Demo verification", "Report")
        pages.append_page = AsyncMock(wraps=pages.append_page)
        pages.find_pages = AsyncMock(wraps=pages.find_pages)
        model = SimpleNamespace(act=AsyncMock(return_value=choice("find_pages", target="Demo verification")),
                                summarize=AsyncMock())
        book = notebook(pages, model, NotebookState(page={**page, "title": "Demo verification"}))
        command = 'Append "Owner: Inez" to that page'
        assert (await book.run(command + " (dry run only)")).title == "Preview only"
        pages.append_page.assert_not_awaited()
        result = await book.run(command)
        pages.append_page.assert_awaited_once_with(page["id"], "Owner: Inez")
        assert result.page_id == page["id"] and (await pages.read_page(page["id"]))["markdown"].endswith("Owner: Inez")
        model.act.assert_not_awaited()
        pages.find_pages.assert_not_awaited()

    asyncio.run(run())


def test_hosted_find_read_append_and_archive_use_the_selected_page():
    async def run():
        pages = MemoryPages()
        scratch = await pages.publish("Temporary CRUD check", "")
        await pages.publish("Other", "Untouched")
        model = SimpleNamespace(act=AsyncMock(side_effect=[
            choice("find_pages", target="Temporary CRUD check"),
            choice("select_passages", numbers=[1]),
        ]), summarize=AsyncMock())
        book = notebook(pages, model)
        await book.run("Find Temporary CRUD check in Notion", role="notion")
        assert book.state.page["id"] == scratch["id"]
        blank = await book.run("Read that page", role="notion")
        assert blank.page_id == scratch["id"] and "empty" in blank.markdown
        paragraph = "This temporary page verifies a saved paragraph."
        updated = await book.run(f'Append "{paragraph}" to that page', role="notion")
        assert updated.page_id == scratch["id"]
        reply = await book.run("What does that page say about the saved paragraph?", role="notion")
        assert reply.page_id == scratch["id"] and reply.markdown == paragraph
        archived = await book.run("Archive that page", role="notion")
        assert "Trash" in archived.markdown
        assert [p["title"] for p in await pages.find_pages("")] == ["Other"]

    asyncio.run(run())


def test_referenced_page_after_ambiguous_search_requires_selection_before_append():
    async def run():
        pages = MemoryPages()
        first = await pages.publish("Release notes", "First.")
        second = await pages.publish("Release plan", "Second.")
        student = SimpleNamespace(act=AsyncMock(return_value=choice("find_pages", target="Release")),
                                  summarize=AsyncMock())
        book = notebook(pages, student)
        await book.run("Find Release in Notion", role="notion")
        assert book.state.page is None
        pages.append_page = AsyncMock(wraps=pages.append_page)
        result = await book.run('Append "Owner: Inez." to that page', role="notion")
        assert "result number" in result.markdown
        pages.append_page.assert_not_awaited()
        selected = await book.run("the second one", role="notion")
        assert selected.page_id == second["id"]
        pages.append_page.assert_awaited_once_with(second["id"], "Owner: Inez.")
        assert (await pages.read_page(first["id"]))["markdown"] == "First."
        student.act.assert_awaited_once()

    asyncio.run(run())


def test_unconfirmed_append_is_not_replayed():
    async def run():
        pages = MemoryPages()
        page = await pages.publish("Release notes", "Contents")
        book = notebook(pages)
        await book.run("Find Release notes in Notion")
        pages.append_page = AsyncMock(side_effect=ResearchToolError("Lost connection"))
        with pytest.raises(PublicationError, match="Inspect") as failure:
            await book.run('Add "Owner: Bill" to that page')
        assert page["url"] in str(failure.value)
        pages.append_page.assert_awaited_once_with(page["id"], "Owner: Bill")
        assert book.state.page is None

    asyncio.run(run())


@pytest.mark.parametrize("question", ["What does Release notes say about the owner?",
                                      "What does the Release notes page say about the owner?",
                                      "Who is the owner listed on the Release notes page?"])
def test_known_page_question_after_compaction_reads_body_before_answering(question):
    async def run():
        pages = MemoryPages()
        created = await pages.publish("Release notes", "Owner: Bill")
        ref = {"title": "Release notes", **created}
        model = SimpleNamespace(act=AsyncMock(return_value=choice("select_passages", numbers=[1])),
                                summarize=AsyncMock(return_value="A report was saved."))
        book = notebook(pages, model, NotebookState(page=ref, matches=[ref]))
        book.session.memory.remember("Save my draft", "Saved Release notes")
        await book.session.memory.compact(model.summarize)
        result = await book.run(question)
        assert result.markdown == "Owner: Bill" and result.page_id == ref["id"]
        assert model.act.await_count == 1
        assert model.act.await_args.args[1][0]["function"]["name"] == "select_passages"

    asyncio.run(run())


def test_question_about_an_unseen_notion_page_reads_the_matching_page_in_one_turn():
    async def run():
        pages = MemoryPages()
        saved = await pages.publish("Loopy demo - Kitchen prep board", "Flip the burgers when the crust browns.")
        pages.read_page = AsyncMock(wraps=pages.read_page)
        model = SimpleNamespace(act=AsyncMock(return_value=choice("select_passages", numbers=[1])),
                                summarize=AsyncMock())
        book = notebook(pages, model)
        reply = await book.run("What does the Kitchen prep board page say about cooking the burgers?", role="notion")
        assert reply.page_id == saved["id"] and "Flip the burgers" in reply.markdown
        pages.read_page.assert_awaited_once_with(saved["id"])
        assert model.act.await_count == 1

    asyncio.run(run())
