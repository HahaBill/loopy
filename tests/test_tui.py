import asyncio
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


def test_chat_research_publishes_followup_compacts_and_returns_to_ordinary_history(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    async def scenario():
        app = LoopyApp(ModelChoice(offline_model(delay=0), "offline", runs_locally=True), context_budget=6200)
        async with app.run_test() as pilot:
            await send(app, pilot, "hello")
            await send(app, pilot, "/research How can an AI assistant connect to Notion with MCP?")
            trace = str(app.query_one(ResearchTrace).content)
            assert all(term in trace for term in ["Saved playbook", "Teacher instructions", "Search template",
                                                  "Web MCP · search", "Notion MCP · read back"])
            first = app.query(AssistantMessage).last().source
            assert "## Sources" in first and "**Verified page**" in first
            first_url = first.split("`")[-2]
            assert first_url.startswith("memory://notion/")
            await send(app, pilot, "How can I retrieve a Notion page as Markdown and verify its saved content?")
            assert "Reused playbook" in str(app.query(ResearchTrace).last().content)
            second = app.query(AssistantMessage).last().source
            assert "**Verified page**" in second and first_url not in second
            assert app.research.completed == 2
            await send(app, pilot, "/research context")
            memory = str(app.query(ResearchTrace).last().content)
            assert "Compactions  1" in memory and first_url in memory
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
            prompt.value = "/research How does MCP connect to Notion?"
            await pilot.press("enter", "enter")
            await asyncio.wait_for(started.wait(), timeout=10)
            try:
                await pilot.press("ctrl+n")
                assert prompt.disabled and app.research is not None
            finally:
                release.set()
            await app.workers.wait_for_complete()
            assert writes == ["How does MCP connect to Notion?"]
            assert "Verified page" in app.query_one(AssistantMessage).source
            await pilot.press("ctrl+n")
            assert app.research is None and not app.query(AssistantMessage)

    asyncio.run(scenario())
