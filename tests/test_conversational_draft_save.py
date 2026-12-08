import asyncio
from contextlib import asynccontextmanager
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

pytest.importorskip("mcp")

from loopy.agent.assistant import AssistantSession
from loopy.agent.models import ModelChoice
from loopy.agent.offline import user_prompts
from loopy.agent.tasks import PersonalTasks
from loopy.research.chat import BriefResult
from loopy.research.models import Playbook
from loopy.research.notion_auth import NotionAuthRequired
from loopy.research.notion_mcp import MemoryPages
from loopy.research.tools import ResearchToolError
from loopy.research.workflow import PublicationError, ResearchSession


QUERY = "Search the web for how a perceptron learns."
REQUEST = ("Amazing, I want to now save your findings and research in my Notion page, "
           "call it AI COMS4701: Perceptron as a title of the page")
COMMUTE_REQUEST = ("Great, I want to learn it on my way to work. Could you save it to my new Notion page? "
                   'Maybe call it "AI topic: Perceptron"')
CREATE_WITH_PRIOR_CONTENT = ("Awesome, I want to learn this later on my Notion. Can you create a new Notion "
                             'page titled with "AI topic: Perceptron" and put the information there?')
SHOW_NOTES = "Can you show the notes here"
COPY_NOTES = "Awesome, I want to learn later, could you create a new Notion page and put all of the information there?"
DRAFT = BriefResult("Learning rule", "## Findings\n\nUpdate the weights after a mistake. [Source](https://example.org/paper)")
REVISION = "## Explanation\n\nA perceptron adjusts its weights after a wrong prediction."


@pytest.fixture
def chat(tmp_path, monkeypatch):
    pages = MemoryPages()
    for name in ("find_pages", "publish", "read_page"):
        monkeypatch.setattr(pages, name, AsyncMock(wraps=getattr(pages, name)))
    lookup = {"tool_calls": [{"function": {"name": "find_pages", "arguments": '{"target": "Perceptron"}'}}]}
    student = SimpleNamespace(act=AsyncMock(return_value=lookup), summarize=AsyncMock(),
                              student_name="lookup-biased student", teacher_name="teacher")

    @asynccontextmanager
    async def workers(mode):
        yield student

    @asynccontextmanager
    async def connect(mode, *, store_path):
        yield pages

    monkeypatch.setattr("loopy.research.models.model_pair", workers)
    monkeypatch.setattr("loopy.research.tools.connect_tools", connect)
    draft = AsyncMock(return_value=DRAFT)
    monkeypatch.setattr(ResearchSession, "draft", draft)
    opened = []

    def start(decision="prose"):
        def respond(messages, info):
            prompt = user_prompts(messages)[-1]
            if prompt in {"How does a perceptron learn?", "Explain that for a first-year student."}:
                return ModelResponse(parts=[TextPart(REVISION)])
            if prompt == "Show me an example of a Notion child-page block.":
                return ModelResponse(parts=[TextPart('<page url="https://example.org/child">Child</page>')])
            if decision in {"web", "notion"}:
                tool = "delegate_web_research" if decision == "web" else "delegate_notion"
                return ModelResponse(parts=[ToolCallPart(tool, {})])
            return ModelResponse(parts=[TextPart("I can look that title up in Notion.")])

        session = AssistantSession(ModelChoice(FunctionModel(respond), "coordinator", False), mode="preview",
                                   tasks=PersonalTasks(tmp_path / "tasks"))
        session.research.playbook = Playbook(instructions="Cite sources.", sections=["Findings"], max_searches=1)
        opened.append(session)
        return session

    yield start, pages, draft, student
    for session in opened:
        session.close()
    pages.db.close()


@pytest.mark.parametrize("decision", ["web", "notion", "prose"])
@pytest.mark.parametrize(("request_text", "title"), [
    (REQUEST, "AI COMS4701: Perceptron"),
    (COMMUTE_REQUEST, "AI topic: Perceptron"),
    (CREATE_WITH_PRIOR_CONTENT, "AI topic: Perceptron"),
    ('Create a Notion page titled "Class: Reading Notes" and put the information there.', "Class: Reading Notes"),
    ("I’d like to review this before class. Would you put it in a new Notion page? "
     "Maybe name it “Perceptron: review notes!”", "Perceptron: review notes!"),
    ("Perfect! Could you please put this research in a new Notion page and title it “Weights: What changed?!”?",
     "Weights: What changed?!"),
])
def test_conversational_save_uses_exact_current_brief_and_reads_it_back(chat, decision, request_text, title):
    start, pages, draft, student = chat

    async def run():
        session = start(decision)
        existing = await pages.publish("Perceptron lecture slides", "Notes from last semester.")
        pages.publish.reset_mock()
        events = []
        assert await session.ask(QUERY, events.append) == DRAFT
        saved = await session.ask(request_text, events.append)
        assert saved.title == title and saved.markdown == DRAFT.markdown
        assert saved.page_id and saved.page_id != existing["id"]
        assert saved.page_url == f"memory://notion/{saved.page_id}"
        assert any("Delegated to the Notion worker" in event for event in events)
        pages.publish.assert_awaited_once_with(title, DRAFT.markdown)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        pages.read_page.reset_mock()
        assert await session.ask("Read that page", events.append) == saved
        pages.read_page.assert_awaited_once_with(saved.page_id)
        pages.find_pages.assert_not_awaited()
        draft.assert_awaited_once_with(QUERY)
        student.act.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("request_text", [COMMUTE_REQUEST, CREATE_WITH_PRIOR_CONTENT])
def test_save_uses_the_last_assistant_answer_without_a_research_draft(chat, request_text):
    start, pages, draft, student = chat

    async def run():
        session = start("notion")
        reply = await session.ask("How does a perceptron learn?", lambda _: None)
        assert reply.markdown == REVISION
        saved = await session.ask(request_text, lambda _: None)
        assert saved.page_id and (saved.title, saved.markdown) == ("AI topic: Perceptron", REVISION)
        pages.publish.assert_awaited_once_with("AI topic: Perceptron", REVISION)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        pages.find_pages.assert_not_awaited()
        draft.assert_not_awaited()
        student.act.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("decision", ["web", "notion", "prose"])
def test_show_notes_then_copy_the_whole_selected_page(chat, decision):
    start, pages, draft, student = chat

    async def run():
        session = start(decision)
        await session.ask(QUERY, lambda _: None)  # Earlier research should never replace the page.
        title = "Best Burger Recipe for Two"
        body = "## Ingredients\n\n- 2 buns\n\n## Directions\n\nToast them.\n\n## Notes\n\n[Source](https://example.org)"
        page = await pages.publish(title, body)
        pages.publish.reset_mock()
        found = await session.ask(f"Find {title} in Notion", lambda _: None)
        assert page["url"] in found.markdown
        shown = await session.ask(SHOW_NOTES, lambda _: None)
        assert (shown.page_id, shown.markdown) == (page["id"], body)
        saved = await session.ask(COPY_NOTES, lambda _: None)
        assert saved.page_id and saved.page_id != page["id"]
        assert (saved.title, saved.markdown) == (f"Copy of {title}", body)
        pages.publish.assert_awaited_once_with(saved.title, body)
        assert [c.args[0] for c in pages.read_page.await_args_list] == [page["id"], saved.page_id]
        draft.assert_awaited_once_with(QUERY)
        assert all("select_passages" not in [s["function"]["name"] for s in c.args[1]]
                   for c in student.act.await_args_list)

    asyncio.run(run())


@pytest.mark.parametrize("source", ["research", "answer", "none"])
def test_titleless_new_page_takes_its_body_from_the_preceding_turn(chat, source):
    start, pages, _, _ = chat

    async def run():
        session = start("notion")
        if source == "research":
            await session.ask(QUERY, lambda _: None)
        elif source == "answer":
            await session.ask("How does a perceptron learn?", lambda _: None)
        saved = await session.ask(COPY_NOTES, lambda _: None)
        if source == "none":
            assert not saved.page_id and saved.title == "Which information should I use?"
            pages.publish.assert_not_awaited()
        else:
            assert saved.title and saved.page_id and saved.markdown == (DRAFT.markdown if source == "research" else REVISION)
            pages.publish.assert_awaited_once_with(saved.title, saved.markdown)

    asyncio.run(run())


def test_request_for_another_new_page_copies_the_published_research(chat):
    start, pages, draft, _ = chat

    async def run():
        session = start()
        await session.ask(QUERY, lambda _: None)
        original = await session.ask("Save the research brief to Notion as Reading list", lambda _: None)
        copy = await session.ask(COPY_NOTES, lambda _: None)
        assert original.page_id and copy.page_id and copy.page_id != original.page_id
        assert copy.title == "Copy of Reading list" and copy.markdown == original.markdown == DRAFT.markdown
        assert (await session.ask("Yes, create it", lambda _: None)).page_id == copy.page_id
        assert pages.publish.await_count == 2 and draft.await_count == 1

    asyncio.run(run())


def test_unclear_title_keeps_the_direct_answer_available_for_a_save(chat):
    start, pages, draft, _ = chat

    async def run():
        session = start("notion")
        answer = await session.ask("How does a perceptron learn?", lambda _: None)
        reply = await session.ask("That will come in handy. Could you save it to my new Notion page, "
                                  "maybe under a different title?", lambda _: None)
        assert not reply.page_id
        assert any(word in reply.markdown.casefold() for word in ("title", "content", "which", "save "))
        pages.publish.assert_not_awaited()
        pages.find_pages.assert_not_awaited()

        saved = await session.ask("Save your last answer to Notion as Class notes", lambda _: None)
        assert saved.page_id and saved.title == "Class notes" and saved.markdown == answer.markdown == REVISION
        pages.publish.assert_awaited_once_with("Class notes", REVISION)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        pages.find_pages.assert_not_awaited()
        draft.assert_not_awaited()

    asyncio.run(run())


def test_unclear_title_in_the_research_chat_keeps_the_current_brief(chat):
    start, pages, draft, _ = chat

    async def run():
        worker = start().research
        original = await worker.ask(QUERY, lambda _: None, role="web")
        reply = await worker.ask("That will help. Could you save it to my new Notion page under a different title?",
                                 lambda _: None, role="notion")
        assert reply.title == "Clarify the save"
        pages.find_pages.assert_not_awaited()
        pages.publish.assert_not_awaited()
        saved = await worker.ask("Save it to Notion as Study notes", lambda _: None, role="notion")
        pages.publish.assert_awaited_once_with("Study notes", original.markdown)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        draft.assert_awaited_once_with(QUERY)

    asyncio.run(run())


@pytest.mark.parametrize("request_text", [
    "How would I save your findings and research in my Notion page?",
    'Explain the phrase “save your findings to Notion, call it Payroll”.',
    'Save the phrase “save your findings to Notion” as an example sentence.',
    "Amazing, I don't want to save your research to my Notion page.",
    REQUEST + " (dry run only)",
    REQUEST + ", but don't actually save it.",
    REQUEST + ", just a preview.",
    REQUEST + ", but wait for me to confirm before creating it.",
    REQUEST + ", after I approve it.",
    COMMUTE_REQUEST + " Just a preview.",
    CREATE_WITH_PRIOR_CONTENT + " Wait for me to confirm before creating it.",
    "Great, I want to learn it on my way to work. Please don't save it to my new Notion page.",
    "Great, I want to learn it on my way to work. If I wanted to save it to Notion, how would I do that?",
    "I want to learn it on my way to work, so please explain the following example. "
    'Could you save it to my new Notion page? Maybe call it "AI topic: Perceptron".',
    f"Explain the wording of this request: “{COMMUTE_REQUEST}”",
    "Save that as a PDF on my desktop",
    "Save your findings as a file in Google Drive",
])
def test_conversational_mentions_and_previews_cannot_publish(chat, request_text):
    start, pages, _, _ = chat

    async def run():
        session = start("notion")
        await session.ask(QUERY, lambda _: None)
        await session.ask(request_text, lambda _: None)
        pages.publish.assert_not_awaited()

    asyncio.run(run())


def test_failed_new_search_and_intervening_local_reply_do_not_supply_page_content(chat):
    start, pages, draft, _ = chat

    async def run():
        session = start()
        await session.ask(QUERY, lambda _: None)
        await session.ask("Show my tasks", lambda _: None)
        for request in (REQUEST, "Save your last answer to Notion as Wrong"):
            assert not (await session.ask(request, lambda _: None)).page_id
        draft.side_effect = ValueError("No sources for the next search")
        with pytest.raises(ValueError, match="No sources"):
            await session.ask("Search the web for a new topic.", lambda _: None)
        assert not (await session.ask(REQUEST, lambda _: None)).page_id
        pages.publish.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("reference", ["your last answer", "that explanation", "the revision"])
def test_explicit_answer_saves_latest_assistant_text_and_preserves_the_research_draft(chat, reference):
    start, pages, draft, _ = chat

    async def run():
        session = start()
        await session.ask(QUERY, lambda _: None)
        await session.ask("Explain that for a first-year student.", lambda _: None)
        saved = await session.ask(f"Save {reference} to Notion as Class notes", lambda _: None)
        assert saved.markdown == REVISION and saved.title == "Class notes"
        pages.publish.assert_awaited_once_with("Class notes", REVISION)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        original = await session.ask("Save the research brief to Notion as Sources", lambda _: None)
        assert original.markdown == DRAFT.markdown and original.page_id != saved.page_id
        assert session.research.notebook.draft is DRAFT
        draft.assert_awaited_once_with(QUERY)

    asyncio.run(run())


@pytest.mark.parametrize("request_text", ["Great, save that to Notion", COMMUTE_REQUEST, CREATE_WITH_PRIOR_CONTENT])
def test_answer_and_brief_can_be_disambiguated_on_the_next_turn(chat, request_text):
    start, pages, _, _ = chat

    async def run():
        session = start()
        await session.ask(QUERY, lambda _: None)
        await session.ask("Explain that for a first-year student.", lambda _: None)
        reply = await session.ask(request_text, lambda _: None)
        assert "Which draft" in reply.markdown and not reply.page_id
        pages.publish.assert_not_awaited()
        saved = await session.ask("Save your last answer to Notion as Handout", lambda _: None)
        assert saved.markdown == REVISION
        pages.publish.assert_awaited_once_with("Handout", REVISION)

    asyncio.run(run())


def test_page_lookup_does_not_make_an_old_research_draft_the_last_answer(chat):
    start, pages, _, _ = chat

    async def run():
        session = start("notion")
        await pages.publish("Existing note", "Unrelated content.")
        pages.publish.reset_mock()
        await session.ask(QUERY, lambda _: None)
        await session.ask("Find Existing note in Notion", lambda _: None)
        saved = await session.ask("Save that explanation to Notion as Handout", lambda _: None)
        assert not saved.page_id
        pages.publish.assert_not_awaited()

    asyncio.run(run())


def test_saving_an_answer_uses_the_existing_literal_page_body_validation(chat):
    start, pages, _, _ = chat

    async def run():
        session = start()
        await session.ask("Show me an example of a Notion child-page block.", lambda _: None)
        with pytest.raises(ResearchToolError, match="one page"):
            await session.ask("Save your last answer to Notion as Example", lambda _: None)
        pages.publish.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("source", ["brief", "page", "assistant"])
def test_explicit_save_after_sign_in_uses_the_same_content(chat, source):
    start, pages, _, _ = chat

    async def run():
        session = start()
        ask = partial(session.ask, emit=lambda _: None)
        await ask(QUERY)
        request, body = "Save that to Notion as Handout", DRAFT.markdown
        if source == "page":
            body = "## Notes\n\nThe exact text on the source page."
            await pages.publish("Perceptron reading", body)
            await ask("Find Perceptron reading in Notion")
            assert (await ask(SHOW_NOTES)).markdown == body
            pages.publish.reset_mock()
        elif source == "assistant":
            request, body = "Save your last answer to Notion as Handout", REVISION
            assert (await ask("Explain that for a first-year student.")).markdown == body
        pages.publish.side_effect = NotionAuthRequired("Run loopy notion login")
        with pytest.raises(NotionAuthRequired, match="loopy notion login"):
            await ask(request)
        assert not session.research.ended
        pages.publish.assert_awaited_once_with("Handout", body)
        pages.publish.reset_mock(side_effect=True)
        pages.read_page.reset_mock()

        saved = await ask(request)
        assert saved.page_id and saved.markdown == body
        pages.publish.assert_awaited_once_with("Handout", body)
        pages.read_page.assert_awaited_once_with(saved.page_id)

    asyncio.run(run())


@pytest.mark.parametrize("retry", ["repeat search and save", "save the new draft"])
def test_combined_request_keeps_the_completed_web_draft_across_sign_in(chat, retry):
    start, pages, draft, _ = chat

    async def run():
        session = start()
        ask = partial(session.ask, emit=lambda _: None)
        await ask(QUERY)
        await ask("Explain that for a first-year student.")
        fresh = BriefResult("New topic", "## Findings\n\nFresh research on a different question.")
        draft.return_value = fresh
        search = "Search the web for a different topic"
        request = search + " and save the results to Notion as New handout"
        pages.publish.side_effect = NotionAuthRequired("Run loopy notion login")
        for _ in range(2):
            with pytest.raises(NotionAuthRequired, match="loopy notion login"):
                await ask(request)
            assert session.research.notebook.draft is fresh
        pages.publish.reset_mock(side_effect=True)

        saved = await ask(request if retry == "repeat search and save" else "Save that to Notion as New handout")
        assert saved.page_id and saved.markdown == fresh.markdown
        pages.publish.assert_awaited_once_with("New handout", fresh.markdown)
        assert [entry.args[0] for entry in draft.await_args_list] == [QUERY, search]

    asyncio.run(run())


def test_sign_in_does_not_reinstate_authorization_from_an_old_confirmation(chat):
    start, pages, _, _ = chat

    async def run():
        session = start()
        ask = partial(session.ask, emit=lambda _: None)
        await ask(QUERY)
        offer = await ask("Find Perceptron in Notion")
        assert "Create" in offer.markdown
        pages.publish.side_effect = NotionAuthRequired("Run loopy notion login")
        with pytest.raises(NotionAuthRequired):
            await ask("Yes, create it")
        pages.publish.reset_mock(side_effect=True)
        assert not (await ask("Yes, create it")).page_id
        pages.publish.assert_not_awaited()
        saved = await ask("Save the research brief to Notion as Handout")
        assert saved.page_id and saved.markdown == DRAFT.markdown
        pages.publish.assert_awaited_once_with("Handout", DRAFT.markdown)

    asyncio.run(run())


def test_sign_in_prompt_during_readback_does_not_make_the_write_retryable(chat):
    start, pages, _, _ = chat

    async def run():
        session = start()
        ask = partial(session.ask, emit=lambda _: None)
        await ask(QUERY)
        pages.read_page.side_effect = NotionAuthRequired("Run loopy notion login")
        with pytest.raises(PublicationError, match="Readback failed"):
            await ask("Save that to Notion as Handout")
        assert session.research.ended
        assert not (await ask("Yes, create it")).page_id
        pages.publish.assert_awaited_once_with("Handout", DRAFT.markdown)

    asyncio.run(run())


def test_setup_failure_before_a_new_combined_search_discards_the_older_draft(chat, monkeypatch):
    start, pages, draft, _ = chat

    async def run():
        worker = start().research
        ask = partial(worker.ask, emit=lambda _: None)
        await ask(QUERY)
        with monkeypatch.context() as patch:
            patch.setattr("loopy.research.tools.connect_tools", Mock(side_effect=NotionAuthRequired("Sign in")))
            with pytest.raises(NotionAuthRequired):
                await ask("Search the web for a new topic and save the results to my Notion pages")
        assert not (await ask("Save the research brief to Notion as New topic")).page_id
        draft.assert_awaited_once_with(QUERY)
        pages.publish.assert_not_awaited()

    asyncio.run(run())
