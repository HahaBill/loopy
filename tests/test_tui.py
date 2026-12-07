import asyncio
import re
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from pydantic_ai.models.function import AgentInfo, FunctionModel
from textual.widgets import Input, Static

from loopy.agent.models import ModelChoice
from loopy.agent.offline import offline_model
from loopy.app.tui import AssistantMessage, ErrorMessage, LoopyApp, ResearchTrace, UserMessage


def offline_app() -> LoopyApp:
    return LoopyApp(ModelChoice(offline_model(delay=0), "offline demo model", runs_locally=True))


async def send(app: LoopyApp, pilot, prompt: str) -> None:
    app.query_one("#prompt", Input).value = prompt
    await pilot.press("enter")
    await app.workers.wait_for_complete()
    await pilot.pause()


def test_prompt_gets_a_streamed_reply():
    async def scenario() -> None:
        app = offline_app()
        async with app.run_test() as pilot:
            await send(app, pilot, "turn these emails into to-dos")

            assert len(app.query(UserMessage)) == 1
            assert "turn these emails into to-dos" in app.query_one(AssistantMessage).source
            assert app.session.usage.requests == 1
            assert not app.query_one("#prompt", Input).disabled

    asyncio.run(scenario())


def test_context_defaults_follow_the_chat_model_across_modes(monkeypatch):
    from loopy.agent.models import resolve_model

    monkeypatch.setenv("LOOPY_STUDENT_MODEL", "MiniMaxAI/MiniMax-M3.1-Flash")
    choice = resolve_model("zai-org/GLM-5.3", "http://localhost:9000/v1")

    async def scenario():
        app = LoopyApp(choice)
        async with app.run_test() as pilot:
            assert app.session.memory.input_limit == 90_000
            await send(app, pilot, "/research mode preview")
            assert app.research.memory.input_limit == 13_800
            monkeypatch.setenv("LOOPY_STUDENT_MODEL", "zai-org/GLM-5.3")
            await send(app, pilot, "/research mode live")
            assert app.research.memory.input_limit == 90_000
            await send(app, pilot, "/research mode rehearsal")
            assert app.research.memory.input_limit == 13_800
            await pilot.press("ctrl+n")
            assert app.session.memory.input_limit == 90_000

    asyncio.run(scenario())


def test_new_chat_clears_the_conversation():
    async def scenario() -> None:
        app = offline_app()
        async with app.run_test() as pilot:
            await send(app, pilot, "hello")
            await pilot.press("ctrl+n")
            await pilot.pause()

            assert not app.query(AssistantMessage)
            assert app.session.history == []

    asyncio.run(scenario())


def test_model_errors_are_shown_in_the_chat():
    async def failing_stream(messages: list, info: AgentInfo) -> AsyncIterator[str]:
        raise RuntimeError("model server is down")
        yield ""

    async def scenario() -> None:
        app = LoopyApp(ModelChoice(FunctionModel(stream_function=failing_stream), "broken", runs_locally=True))
        async with app.run_test() as pilot:
            await send(app, pilot, "hello")

            assert len(app.query(ErrorMessage)) == 1
            assert not app.query_one("#prompt", Input).disabled

    asyncio.run(scenario())


def test_chat_research_saves_the_draft_and_reads_the_same_page_after_compaction(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from loopy.research.tools import ResearchTools

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    original = ResearchTools.publish
    writes = []

    async def publish(tools, title, markdown):
        writes.append((title, markdown))
        return await original(tools, title, markdown)

    monkeypatch.setattr(ResearchTools, "publish", publish)

    async def scenario():
        app = LoopyApp(ModelChoice(offline_model(delay=0), "offline", runs_locally=True), context_budget=6200)
        async with app.run_test() as pilot:
            await send(app, pilot, "hello")
            await send(app, pilot, "/research How can an AI assistant connect to Notion with MCP?")
            trace = str(app.query_one(ResearchTrace).content)
            assert all(term in trace for term in ["Saved playbook", "Teacher instructions",
                                                  "Search template", "Web MCP · search"])
            first = app.query(AssistantMessage).last().source
            assert "## Sources" in first and "memory://notion/" not in first
            await send(app, pilot, "How can I retrieve a Notion page as Markdown and verify its saved content?")
            assert "Reused playbook" in str(app.query(ResearchTrace).last().content)
            draft = app.query(AssistantMessage).last().source
            assert draft != first and "## Sources" in draft and writes == []
            assert app.research.memory.compactions >= 1

            await send(app, pilot, "Save that to Notion as Release notes")
            assert writes == [("Release notes", draft)]
            assert "Notion MCP · read back" in str(app.query(ResearchTrace).last().content)
            saved_url = re.search(r"memory://notion/[\w-]+", app.query(AssistantMessage).last().source).group()
            await send(app, pilot, "Find Release notes in Notion")
            assert saved_url in app.query(AssistantMessage).last().source
            await send(app, pilot, "What does Release notes say about Markdown?")
            assert "markdown" in app.query(AssistantMessage).last().source.lower()
            assert "Notion MCP · read page" in str(app.query(ResearchTrace).last().content)
            await send(app, pilot, "Add “Owner: Bill” to that page")
            assert "Owner: Bill" in app.query(AssistantMessage).last().source

            before = app.research.memory.compactions
            await send(app, pilot, "/compact")
            await send(app, pilot, "/context")
            memory = str(app.query(ResearchTrace).last().content)
            assert f"Compactions  {before + 1}" in memory and saved_url in memory
            await send(app, pilot, "What does Release notes say about the owner?")
            assert "Owner: Bill" in app.query(AssistantMessage).last().source
            await send(app, pilot, "Archive that page")
            assert "Trash" in app.query(AssistantMessage).last().source
            await send(app, pilot, "Find Release notes in Notion")
            assert "No matching pages" in app.query(AssistantMessage).last().source
            await send(app, pilot, "/research exit")
            await send(app, pilot, "/context")
            assert any("Compactions  0" in str(widget.content) for widget in app.query(Static))
            await send(app, pilot, "back to our chat")
            assert "message 2 in this chat" in app.query(AssistantMessage).last().source
            assert app.session.usage.requests == 2 and app.research is None
            assert not app.query(ErrorMessage)

    asyncio.run(scenario())


def test_research_mode_selection_and_ambiguous_write_restore_chat(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from loopy.research.tools import ResearchTools

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    interrupted = AsyncMock(side_effect=RuntimeError("Transport interrupted after write."))
    monkeypatch.setattr(ResearchTools, "publish", interrupted)

    async def scenario():
        app = offline_app()
        async with app.run_test() as pilot:
            await send(app, pilot, "/research mode preview")
            assert app.research.mode == "preview"
            await send(app, pilot, "/research mode rehearsal")
            await send(app, pilot, "Axolotl longevity")
            assert app.research.mode == "rehearsal" and app.research.completed == 0
            await send(app, pilot, "How does MCP connect an AI assistant to Notion?")
            interrupted.assert_not_awaited()
            await send(app, pilot, "Save that to Notion as Release notes")
            interrupted.assert_awaited_once()
            assert app.research is None
            assert "Check the destination" in str(app.query(ErrorMessage).last().content)
            await send(app, pilot, "hello")
            assert "hello" in app.query(AssistantMessage).last().source

    asyncio.run(scenario())


def test_second_submission_and_new_chat_during_publication_do_not_replay_write(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from loopy.research.tools import ResearchTools

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    original = ResearchTools.publish

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()
        writes = []

        async def publish(tools, title, markdown):
            writes.append(title)
            started.set()
            await release.wait()
            return await original(tools, title, markdown)

        monkeypatch.setattr(ResearchTools, "publish", publish)
        app = offline_app()
        async with app.run_test() as pilot:
            prompt = app.query_one("#prompt", Input)
            await send(app, pilot, "/research How does MCP connect to Notion?")
            prompt.value = "Save that to Notion as Release notes"
            await pilot.press("enter", "enter")
            await asyncio.wait_for(started.wait(), timeout=10)
            try:
                await pilot.press("ctrl+n")
                assert prompt.disabled and app.research is not None
            finally:
                release.set()
            await app.workers.wait_for_complete()
            assert writes == ["Release notes"]
            assert "memory://notion/" in app.query(AssistantMessage).last().source
            await pilot.press("ctrl+n")
            assert app.research is None and not app.query(AssistantMessage)
            await send(app, pilot, "/research Find Release notes in Notion")
            assert "No matching pages" in app.query(AssistantMessage).last().source

    asyncio.run(scenario())
