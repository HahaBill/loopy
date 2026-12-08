import asyncio
import os
import re
from unittest.mock import AsyncMock, Mock, patch

import pytest
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from textual.containers import VerticalScroll
from textual.events import Paste
from textual.widgets import Static

from loopy.agent.models import ModelChoice
from loopy.agent.offline import offline_model
from loopy.app.tui import AssistantMessage, ChatPrompt, ContextMessage, ErrorMessage, LoopyApp, ResearchTrace, UserMessage


@pytest.fixture(autouse=True)
def local_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LOOPY_TASKS_PATH", str(tmp_path / "tasks.sqlite3"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))


def offline_app() -> LoopyApp:
    return LoopyApp(ModelChoice(offline_model(delay=0), "offline demo model", runs_locally=True))


async def send(app: LoopyApp, pilot, prompt: str) -> None:
    app.post_message(Paste(prompt))
    await pilot.press("enter")
    await app.workers.wait_for_complete()
    await pilot.pause()


def test_first_prompt_gets_a_model_reply():
    def reply(messages: list, info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[TextPart("Stockholm is the capital of Sweden.")])

    async def scenario() -> None:
        app = LoopyApp(ModelChoice(FunctionModel(reply), "local assistant", runs_locally=True))
        async with app.run_test() as pilot:
            assert "Add a task" in str(app.query_one("#welcome", Static).content)
            await pilot.resize_terminal(44, 24)
            status = str(app.query_one("#usage", Static).content)
            assert "Rehearsal" in status and "Worker" in status and "0 compactions" in status
            await pilot.press(*"What is the capital of Sweden?", "enter")
            await app.workers.wait_for_complete()
            assert str(app.query_one(UserMessage).content) == "What is the capital of Sweden?"
            assert "Stockholm" in app.query_one(AssistantMessage).source
            assert app.session.usage.requests == 1
            assert app.session.memory.recent_turn_count == 1
            assert app.query_one(ChatPrompt).has_focus

    asyncio.run(scenario())


def test_pasted_multiline_prompt_creates_one_page_with_the_literal_markdown():
    pytest.importorskip("mcp")
    body = ("## Release steps\n\n| Owner | Task |\n| --- | --- |\n| Kim | Ship |\n\n"
            "```python\nif ready:\n    ship()\n```\n\nKeep this hard break.  \n")
    prompt = 'Create a Notion page titled "Runbook" with the following Markdown:\n' + body

    async def scenario():
        app = offline_app()
        async with app.run_test() as pilot:
            editor = app.query_one(ChatPrompt)
            app.post_message(Paste(prompt))
            await pilot.pause()
            assert editor.text == prompt
            assert not app.query(UserMessage)
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert str(app.query_one(UserMessage).content) == prompt
            assert app.query_one(AssistantMessage).source.startswith(body + "\n\n**Page**")
            assert "memory://notion/" in app.query_one(AssistantMessage).source
            trace = str(app.query_one(ResearchTrace).content)
            assert trace.count("Notion MCP · create page") == 1 and "Notion MCP · read back" in trace
            from textual.widgets import Collapsible
            details = app.query_one(Collapsible)
            assert details.collapsed and details.title == "Activity details"
            details.collapsed = False
            await pilot.pause()
            assert app.query_one(ResearchTrace).is_on_screen
            assert app.session.memory.recent_turn_count == 1
            assert editor.text == "" and editor.has_focus

    asyncio.run(scenario())


def test_context_defaults_follow_the_chat_model_across_modes(monkeypatch):
    from loopy.agent.models import resolve_model

    monkeypatch.setenv("LOOPY_STUDENT_MODEL", "MiniMaxAI/MiniMax-M3.1-Flash")
    choice = resolve_model("zai-org/GLM-5.3", "http://localhost:9000/v1")

    async def scenario():
        app = LoopyApp(choice, mode="preview")
        async with app.run_test(size=(68, 24)) as pilot:
            status = str(app.query_one("#usage", Static).content)
            assert all(label in status for label in ("Preview", "temporary pages", "GLM-5.3", "MiniMax-M3.1-Flash"))
            assert app.session.memory.input_limit == 66_500
            assert app.session.research.memory.input_limit == 15_200
            await send(app, pilot, "/research mode preview")
            assert app.research.memory.input_limit == 15_200
            monkeypatch.setenv("LOOPY_STUDENT_MODEL", "zai-org/GLM-5.3")
            await send(app, pilot, "/research mode live")
            assert app.research.memory.input_limit == 66_500
            await send(app, pilot, "/research mode rehearsal")
            assert app.research.memory.input_limit == 13_110
            await pilot.press("ctrl+n")
            assert app.session.memory.input_limit == 66_500

    asyncio.run(scenario())


def test_context_commands_show_stored_shares_prepared_history_and_active_chat():
    async def scenario():
        app = offline_app()
        memory = app.session.memory
        async with app.run_test(size=(112, 36)) as pilot:
            async def report(command):
                await send(app, pilot, command)
                return str(app.query(ContextMessage).last().content)

            empty = await report("/context")
            assert "Personal assistant memory" in empty and "No completed turns yet." in empty
            assert "No input prepared yet." in empty and "0 folded · 0 kept verbatim" in empty
            assert "Safety buffer  690 tokens" in empty and "Reply reserve  2,200 tokens" in empty
            assert "Input compaction threshold  13,110" in empty and "Context budget  16,000" in empty
            assert re.search(r"Summary notes +0 +—", empty) and re.search(r"Verbatim chat +0 +—", empty)

            await send(app, pilot, "hello")
            before = memory.recent_tokens
            full = await report("/context")
            assert "% total" in full and re.search(rf"Verbatim chat +{before:,} +100%", full)
            assert "History included  0 note tokens · 0 verbatim tokens" in full

            folded = await report("/compact")
            notes = memory.summary_tokens
            assert re.search(rf"Summary notes +{notes:,} +100%", folded)
            assert re.search(r"Verbatim chat +0 +0%", folded) and "1 folded · 0 kept verbatim" in folded
            assert f"{before:,} → {notes:,} note tokens" in folded and "local excerpts" in folded
            assert memory.summary and memory.summary in folded
            assert (await report("/compact")).startswith("No verbatim turns to compact.")
            assert memory.compactions == 1

            await send(app, pilot, "hello again")
            messages = app.query_one("#messages", VerticalScroll)
            assert messages.scroll_y == messages.max_scroll_y
            mixed = await report("/context")
            total = notes + memory.recent_tokens
            assert f"Stored history  {total:,} est. tokens" in mixed
            assert re.search(rf"Summary notes +{notes:,} +{notes / total:.0%}", mixed)
            assert re.search(rf"Verbatim chat +{memory.recent_tokens:,} +{memory.recent_tokens / total:.0%}", mixed)
            assert re.search(r"Older  ▓+░+  Newer", mixed) and "1 folded · 1 kept verbatim" in mixed
            assert f"History included  {notes:,} note tokens · 0 verbatim tokens" in mixed

            await pilot.resize_terminal(44, 24)
            assert "History · 1 folded · 1 verbatim" in str(app.query_one("#usage", Static).content)
            worker = await report("/research context")
            assert "Research worker memory" in worker and "No completed turns yet." in worker
            assert "History · 0 folded · 0 verbatim" in str(app.query_one("#usage", Static).content)
            await send(app, pilot, "/research exit")
            assert (await report("/context")) == mixed
            assert messages.region.y <= app.query(ContextMessage).last().region.y < messages.region.bottom

    asyncio.run(scenario())


def test_live_save_confirmation_shows_the_same_link_without_reprinting_the_report(monkeypatch):
    from loopy.research.chat import BriefResult

    url = "https://www.notion.so/81046dc0b61a4e4f93ad1db3459f23d0"
    saved = BriefResult("Study notes", "An example you can work through on paper.", url, "page-id")

    async def reply(prompt, emit):
        emit("Notion MCP · read back title, Markdown and source links" if prompt == "Save your findings"
             else "Notion · returning the already verified page")
        return saved

    async def scenario():
        app = offline_app()
        app.mode = "live"
        monkeypatch.setattr(app.session, "ask", reply)
        async with app.run_test() as pilot:
            await send(app, pilot, "Save your findings")
            first = app.query(AssistantMessage).last().source
            assert first.startswith("Saved to Notion.") and url in first and saved.markdown in first
            await send(app, pilot, "Yes, create it")
            assert app.query(AssistantMessage).last().source == f"Already saved. [Open the page in Notion](<{url}>)"

    asyncio.run(scenario())


def test_long_notion_read_starts_at_the_title_and_the_next_reply_scrolls_into_view(monkeypatch):
    from loopy.research.chat import BriefResult

    page = BriefResult("Best Burger Recipe for Two",
                       "## Ingredients\n\n" + "\n\n".join(f"Recipe step {n}." for n in range(45)),
                       "https://www.notion.so/81046dc0b61a4e4f93ad1db3459f23d0", "page-id")

    async def reply(prompt, emit):
        if prompt == "Can you show the notes here":
            emit(f"Notion MCP · read page · {page.title}")
            return page
        return BriefResult("", "Your next reply.")

    async def scenario():
        app = offline_app()
        app.mode = "live"
        monkeypatch.setattr(app.session, "ask", reply)
        async with app.run_test(size=(48, 24)) as pilot:
            await send(app, pilot, "Can you show the notes here")
            messages = app.query_one("#messages", VerticalScroll)
            title = next(w for w in messages.children if type(w) is Static and str(w.content) == page.title)
            assert messages.region.y <= title.region.y < messages.region.bottom
            assert app.query_one(AssistantMessage).source.endswith(page.markdown)
            await send(app, pilot, "Thank you")
            assert app.query(AssistantMessage).last().is_on_screen
            assert messages.scroll_y == messages.max_scroll_y

    asyncio.run(scenario())


def test_new_chat_clears_the_conversation():
    async def scenario() -> None:
        app = offline_app()
        async with app.run_test() as pilot:
            await send(app, pilot, "hello")
            await pilot.press("ctrl+n")
            await pilot.pause()

            assert not app.query(AssistantMessage)
            assert app.session.memory.recent_turn_count == 0

    asyncio.run(scenario())


def test_model_errors_are_shown_in_the_chat():
    def fail(messages: list, info: AgentInfo) -> ModelResponse:
        raise RuntimeError("model server is down")

    async def scenario() -> None:
        app = LoopyApp(ModelChoice(FunctionModel(fail), "broken", runs_locally=True))
        async with app.run_test() as pilot:
            await send(app, pilot, "hello")

            assert "model server is down" in str(app.query_one(ErrorMessage).content)
            assert not app.query_one(ChatPrompt).disabled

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
            await send(app, pilot, "Add a task to review the proposal")
            await send(app, pilot, "/research How can an AI assistant connect to Notion with MCP?")
            trace = str(app.query(ResearchTrace).last().content)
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
            assert app.session.memory.recent_turn_count == 1
            await send(app, pilot, "Show my tasks")
            assert "review the proposal" in app.query(AssistantMessage).last().source
            assert app.session.memory.recent_turn_count == 2 and app.research is None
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
            await send(app, pilot, "Show my tasks")
            assert app.query(AssistantMessage).last().source

    asyncio.run(scenario())


def test_returning_from_research_cannot_confirm_a_different_chats_page_offer(monkeypatch):
    pytest.importorskip("mcp")
    from loopy.research.chat import BriefResult
    from loopy.research.tools import ResearchTools
    from loopy.research.workflow import ResearchSession

    drafts = [BriefResult("Chemistry", "A chemistry lesson."), BriefResult("History", "A history lesson.")]
    monkeypatch.setattr(ResearchSession, "draft", AsyncMock(side_effect=drafts))
    publish = AsyncMock()
    monkeypatch.setattr(ResearchTools, "publish", publish)

    async def scenario():
        app = offline_app()
        async with app.run_test() as pilot:
            for prefix, subject in (("", "Chemistry"), ("/research ", "History")):
                await send(app, pilot, prefix + f"Research {subject}")
                await send(app, pilot, f"Find {subject} 101 in Notion")
                assert f'Create “{subject} 101”' in app.query(AssistantMessage).last().source
            await send(app, pilot, "/research exit")
            await send(app, pilot, "Yes, create it")
            await send(app, pilot, "Save that")
            publish.assert_not_awaited()
            assert not app.query(ErrorMessage)

    asyncio.run(scenario())


@pytest.mark.parametrize("explicit_research", [False, True])
def test_input_new_chat_and_quit_during_publication_do_not_replay_write(tmp_path, monkeypatch, explicit_research):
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
            prompt = app.query_one(ChatPrompt)
            prefix = "/research " if explicit_research else ""
            await send(app, pilot, prefix + "Research how MCP connects to Notion")
            app.post_message(Paste("Save that to Notion as Release notes"))
            await pilot.press("enter", "enter")
            await asyncio.wait_for(started.wait(), timeout=10)
            try:
                await pilot.press("ctrl+n", "ctrl+q")
                assert prompt.disabled and app.is_running
            finally:
                release.set()
            await app.workers.wait_for_complete()
            assert writes == ["Release notes"]
            assert "memory://notion/" in app.query(AssistantMessage).last().source
            await pilot.press("ctrl+n")
            assert app.research is None and not app.query(AssistantMessage)
            await send(app, pilot, prefix + "Find Release notes in Notion")
            assert "No matching pages" in app.query(AssistantMessage).last().source

    asyncio.run(scenario())


def test_tasks_and_notion_share_the_personal_assistant_prompt():
    pytest.importorskip("mcp")

    async def scenario():
        app = offline_app()
        async with app.run_test() as pilot:
            await send(app, pilot, "Add a task to review the proposal")
            assert "review the proposal" in app.query(AssistantMessage).last().source
            await send(app, pilot, "Research how MCP connects to Notion")
            assert "## Sources" in app.query(AssistantMessage).last().source
            await send(app, pilot, "Save that to Notion as Release notes")
            saved = re.search(r"memory://notion/[\w-]+", app.query(AssistantMessage).last().source).group()
            assert app.research is None
            assert app.session.memory.recent_turn_count == 3
            await send(app, pilot, "/compact")
            await send(app, pilot, "/context")
            summary = str(app.query(ResearchTrace).last().content)
            assert "Compactions  1" in summary and saved in summary
            await send(app, pilot, "Show my tasks")
            assert "review the proposal" in app.query(AssistantMessage).last().source
            await send(app, pilot, "Find Release notes in Notion")
            assert saved in app.query(AssistantMessage).last().source
            await pilot.press("ctrl+n")
            await send(app, pilot, "Show my tasks")
            assert "review the proposal" in app.query(AssistantMessage).last().source
            assert not app.query(ErrorMessage)

    asyncio.run(scenario())


@pytest.fixture
def launch_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch.dict(os.environ):
        for name in ("NEBIUS_API_KEY", "NOTION_TOKEN", "NOTION_PARENT_PAGE_ID", "LOOPY_MODEL", "LOOPY_BASE_URL",
                     "LOOPY_API_KEY"):
            os.environ.pop(name, None)
        yield tmp_path


@pytest.mark.parametrize(("settings", "argv", "expected_model", "expected_mode"), [
    ({}, [], "offline", "rehearsal"),
    ({"NEBIUS_API_KEY": "configured"}, [], "zai-org/GLM-5.3", "preview"),
    ({"NEBIUS_API_KEY": "configured", "NOTION_TOKEN": "test", "NOTION_PARENT_PAGE_ID": "test"},
     [], "zai-org/GLM-5.3", "live"),
    ({"NEBIUS_API_KEY": "configured", "NOTION_TOKEN": "test"}, [], "zai-org/GLM-5.3", "preview"),
    ({"NEBIUS_API_KEY": "configured"}, ["--mode", "rehearsal"], "offline", "rehearsal"),
    ({"NEBIUS_API_KEY": "configured"}, ["--model", "offline"], "offline", "rehearsal"),
    ({"NEBIUS_API_KEY": "configured", "LOOPY_MODEL": "test"}, ["--mode", "rehearsal"], "test", "rehearsal"),
    ({"NEBIUS_API_KEY": "configured", "LOOPY_MODEL": "qwen", "LOOPY_BASE_URL": "http://localhost:8000/v1"},
     [], "qwen", "rehearsal"),
    ({"NEBIUS_API_KEY": "configured"}, ["--model", "qwen", "--base-url", "http://localhost:8000/v1"],
     "qwen", "rehearsal"),
    ({"NEBIUS_API_KEY": "configured", "LOOPY_MODEL": "qwen", "LOOPY_BASE_URL": "http://localhost:8000/v1"},
     ["--mode", "rehearsal"], "qwen", "rehearsal"),
])
def test_launch_configuration(launch_env, monkeypatch, settings, argv, expected_model, expected_mode):
    from loopy.app import tui
    from loopy.research.models import NEBIUS_URL

    (launch_env / ".env").write_text("\n".join(f"{key}={value}" for key, value in settings.items()))
    select = Mock(wraps=tui.resolve_model)
    app = Mock()
    monkeypatch.setattr(tui, "resolve_model", select)
    monkeypatch.setattr(tui, "LoopyApp", app)
    tui.main(argv)
    name, base_url, api_key = select.call_args.args
    assert name == expected_model
    if expected_model.startswith("zai-org/"):
        assert base_url == NEBIUS_URL and api_key == "configured"
    elif expected_model == "qwen":
        assert base_url == "http://localhost:8000/v1" and api_key is None
    assert app.call_args.kwargs["mode"] == expected_mode
    app.return_value.run.assert_called_once_with()


def test_explicit_env_file_and_cli_overrides(launch_env, monkeypatch):
    from loopy.app import tui

    (launch_env / ".env").write_text("LOOPY_MODEL=should-not-load\nNEBIUS_API_KEY=wrong-file\n")
    path = launch_env / "settings.env"
    path.write_text("LOOPY_MODEL=from-file\nLOOPY_BASE_URL=http://localhost:9000/v1\nLOOPY_API_KEY=local-key\n")
    select = Mock(wraps=tui.resolve_model)
    app = Mock()
    monkeypatch.setattr(tui, "resolve_model", select)
    monkeypatch.setattr(tui, "LoopyApp", app)
    tui.main(["--env-file", str(path), "--model", "cli-model", "--context-budget", "6000"])
    select.assert_called_once_with("cli-model", "http://localhost:9000/v1", "local-key")
    assert app.call_args.kwargs == {"mode": "rehearsal", "context_budget": 6000}
