import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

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
from loopy.research.notion_mcp import MemoryPages
from loopy.research.tools import ResearchToolError
from loopy.research.workflow import ResearchSession


QUERY = "Search the web for how a perceptron learns."
REQUEST = ("Amazing, I want to now save your findings and research in my Notion page, "
           "call it AI COMS4701: Perceptron as a title of the page")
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
            if prompt == "Explain that for a first-year student.":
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


@pytest.mark.parametrize("decision", ["web", "prose"])
@pytest.mark.parametrize(("request_text", "title"), [
    (REQUEST, "AI COMS4701: Perceptron"),
    ("Perfect! Could you please put this research in a new Notion page and title it “Weights: What changed?!”?",
     "Weights: What changed?!"),
])
def test_conversational_save_uses_exact_current_brief_and_reads_it_back(chat, decision, request_text, title):
    start, pages, draft, student = chat

    async def run():
        session = start(decision)
        events = []
        assert await session.ask(QUERY, events.append) == DRAFT
        saved = await session.ask(request_text, events.append)
        assert saved.title == title and saved.markdown == DRAFT.markdown
        assert saved.page_url == f"memory://notion/{saved.page_id}"
        assert any("Delegated to the Notion worker" in event for event in events)
        pages.publish.assert_awaited_once_with(title, DRAFT.markdown)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        pages.find_pages.assert_not_awaited()
        draft.assert_awaited_once_with(QUERY)
        student.act.assert_not_awaited()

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


def test_answer_and_brief_can_be_disambiguated_on_the_next_turn(chat):
    start, pages, _, _ = chat

    async def run():
        session = start()
        await session.ask(QUERY, lambda _: None)
        await session.ask("Explain that for a first-year student.", lambda _: None)
        reply = await session.ask("Great, save that to Notion", lambda _: None)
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
