import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock, call

import pytest
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

pytest.importorskip("mcp")

from loopy.agent.assistant import AssistantSession
from loopy.agent.models import ModelChoice
from loopy.agent.tasks import PersonalTasks
from loopy.research.chat import BriefResult
from loopy.research.notion_mcp import MemoryPages
from loopy.research.workflow import PublicationError, ResearchSession


TITLE = "AI COMS4701: Perceptron"
TOPIC = "Research the perceptron learning rule"
DRAFT = BriefResult("Perceptron learning", "A mistake updates the weights. [Notes](https://example.org/notes)")
SAVE = ("Amazing, I want to now save your findings and research in my Notion page, "
        f"call it {TITLE} as a title of the page")
LOOKUP = f"Find {TITLE} in Notion"
FIRST_YES = "Yes you need to create it"
SECOND_YES = "Yes, as I said create that new one"


@pytest.fixture
def chat(tmp_path, monkeypatch):
    pages = MemoryPages()
    pages.find_pages = AsyncMock(wraps=pages.find_pages)
    pages.publish = AsyncMock(wraps=pages.publish)
    pages.read_page = AsyncMock(wraps=pages.read_page)

    @asynccontextmanager
    async def connect(mode, *, store_path):
        assert mode == "rehearsal"
        yield pages

    def respond(messages, info):
        return ModelResponse(parts=[TextPart("Which topic did you mean?")])

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr("loopy.research.tools.connect_tools", connect)
    draft = AsyncMock(return_value=DRAFT)
    monkeypatch.setattr(ResearchSession, "draft", draft)
    choice = ModelChoice(FunctionModel(respond), "hosted stand-in", False)
    session = AssistantSession(choice, mode="rehearsal", tasks=PersonalTasks(tmp_path / "tasks"))
    try:
        yield session, lambda text: session.ask(text, lambda _: None), pages, draft
    finally:
        session.close()
        pages.db.close()


def test_both_create_confirmations_return_the_verified_named_research_page(chat):
    async def run():
        session, ask, pages, draft = chat
        await ask(TOPIC)
        saved = await ask(SAVE)
        assert (saved.title, saved.markdown) == (TITLE, DRAFT.markdown) and saved.page_id and saved.page_url
        requests = session.cloud_requests
        assert await ask(FIRST_YES) == saved
        assert await ask(SECOND_YES) == saved
        assert session.cloud_requests == requests
        pages.find_pages.assert_not_awaited()
        pages.publish.assert_awaited_once_with(TITLE, DRAFT.markdown)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        draft.assert_awaited_once_with(TOPIC)

    asyncio.run(run())


def test_confirming_the_missing_title_offer_publishes_only_the_original_draft(chat):
    async def run():
        _, ask, pages, draft = chat
        await ask(TOPIC)
        offer = await ask(LOOKUP)
        assert TITLE in offer.markdown and DRAFT.title in offer.markdown and "?" in offer.markdown
        pages.publish.assert_not_awaited()
        saved = await ask(FIRST_YES)
        assert saved.page_id and saved.markdown == DRAFT.markdown and saved.title == TITLE
        assert await ask(SECOND_YES) == saved
        assert await ask(f"Save the research to Notion as {TITLE}") == saved
        assert pages.find_pages.await_args_list == [call(TITLE), call(TITLE)]
        pages.publish.assert_awaited_once_with(TITLE, DRAFT.markdown)
        pages.read_page.assert_awaited_once_with(saved.page_id)
        draft.assert_awaited_once_with(TOPIC)

    asyncio.run(run())


def test_save_it_immediately_after_research_still_uses_the_draft(chat):
    async def run():
        _, ask, pages, _ = chat
        await ask(TOPIC)
        saved = await ask("Save it")
        assert saved.page_id and saved.title == DRAFT.title
        pages.publish.assert_awaited_once_with(DRAFT.title, DRAFT.markdown)

    asyncio.run(run())


def test_ordinary_acknowledgment_without_a_page_offer_stays_in_chat(chat):
    async def run():
        session, ask, pages, _ = chat
        for prompt in (None, TOPIC):
            if prompt:
                await ask(prompt)
            requests = session.cloud_requests
            reply = await ask("Okay")
            assert reply.markdown == "Which topic did you mean?"
            assert session.cloud_requests == requests + 1
        pages.publish.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["coordinator", "worker setup", "standalone worker setup"])
def test_failed_new_search_before_drafting_cannot_publish_an_old_brief(chat, monkeypatch, failure):
    async def run():
        session, ask, pages, _ = chat
        if failure == "standalone worker setup":
            async def ask(prompt):
                return await session.research.ask(prompt, lambda _: None)
        await ask(TOPIC)
        with monkeypatch.context() as patch:
            outage = RuntimeError("test connection timeout")
            if failure == "coordinator":
                patch.setattr(session, "_choose", AsyncMock(side_effect=outage))
            else:
                patch.setattr("loopy.research.tools.connect_tools", Mock(side_effect=outage))
            with pytest.raises(RuntimeError, match="connection timeout"):
                await ask("Research the Neolithic revolution")
        assert not (await ask("Save it")).page_id
        assert not (await ask("Save the research brief to Notion as History")).page_id
        pages.publish.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("interruption", ["Show my tasks", "No", "Yes, do not create it", "new chat"])
def test_interrupted_creation_offer_cannot_authorize_a_write(chat, interruption):
    async def run():
        session, ask, pages, _ = chat
        await ask(TOPIC)
        await ask(LOOKUP)
        if interruption == "new chat":
            session.new_chat()
        else:
            await ask(interruption)
        assert not (await ask("Yes")).page_id and not (await ask(SECOND_YES)).page_id
        pages.publish.assert_not_awaited()

    asyncio.run(run())


def test_missing_draft_or_ambiguous_lookup_never_offers_to_create(chat):
    async def run():
        _, ask, pages, _ = chat
        assert not (await ask(FIRST_YES)).page_id
        assert "No matching pages" in (await ask(LOOKUP)).markdown
        assert not (await ask("Yes")).page_id
        await ask(TOPIC)
        await ask("Show my tasks")
        assert DRAFT.title not in (await ask(LOOKUP)).markdown
        assert not (await ask(SECOND_YES)).page_id
        pages.publish.assert_not_awaited()
        first = await pages.publish(TITLE + " lecture", "Lecture notes")
        second = await pages.publish(TITLE + " lab", "Lab notes")
        await ask(TOPIC)
        matches = await ask(LOOKUP)
        assert first["url"] in matches.markdown and second["url"] in matches.markdown
        assert not (await ask(FIRST_YES)).page_id and pages.publish.await_count == 2

    asyncio.run(run())


def test_page_appearing_after_proposal_prevents_a_duplicate(chat):
    async def run():
        _, ask, pages, _ = chat
        await ask(TOPIC)
        await ask(LOOKUP)
        other = await pages.publish(TITLE, "Another writer's notes.")
        result = await ask("Yes")
        assert other["url"] in result.markdown and not result.page_id
        assert not (await ask(SECOND_YES)).page_id
        pages.publish.assert_awaited_once_with(TITLE, "Another writer's notes.")

    asyncio.run(run())


def test_failed_verification_cannot_be_replayed_by_a_confirmation(chat):
    async def run():
        session, ask, pages, _ = chat
        await ask(TOPIC)
        await ask(LOOKUP)
        pages.read_page.side_effect = RuntimeError("connection dropped")
        with pytest.raises(PublicationError, match="Readback failed"):
            await ask(FIRST_YES)
        assert session.research.ended and session.research.notebook.save_followup is None
        result = await ask(SECOND_YES)
        assert "could not be verified" in result.markdown and not result.page_id
        pages.publish.assert_awaited_once_with(TITLE, DRAFT.markdown)

    asyncio.run(run())
