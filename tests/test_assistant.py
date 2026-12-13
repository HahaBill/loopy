import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from loopy.agent.assistant import AssistantSession
from loopy.agent.models import ModelChoice, resolve_model
from loopy.agent.offline import user_prompts
from loopy.agent.tasks import PersonalTasks
from loopy.research.chat import BriefResult
from loopy.research.context import SUMMARY_SYSTEM


def test_hosted_assistant_keeps_ordinary_task_and_verified_worker_turns_together(tmp_path):
    calls = []
    report = BriefResult("Release notes", "Release in July. [Source](https://docs.example.org/release)",
                         "https://team.notion.site/release", "page-17")

    def respond(messages, info):
        if info.instructions == SUMMARY_SYSTEM:
            return ModelResponse(parts=[TextPart("The team discussed the release.")])
        calls.append(user_prompts(messages)[-1])
        tool, notion = info.function_tools
        assert tool.name == "delegate_web_research" and notion.name == "delegate_notion"
        assert tool.parameters_json_schema["properties"] == {}
        if calls[-1] == "Help me plan the launch":
            return ModelResponse(parts=[TextPart("Start with a signed-off checklist.")])
        if calls[-1] == "Research the release schedule":
            # Completion runs once, even if an endpoint repeats the same call in a batch.
            return ModelResponse(parts=[ToolCallPart(tool.name, {}), ToolCallPart(tool.name, {})])
        transcript = "\n".join(msg.text or "" for msg in messages if isinstance(msg, ModelResponse))
        if calls[-1] == "Summarize our work":
            assert all(s in transcript for s in ("signed-off checklist", "review the proposal", report.markdown,
                                                 report.page_id, report.page_url))
        else:
            assert all(s in transcript for s in ("discussed the release", "https://docs.example.org/release",
                                                 report.page_id, report.page_url))
        return ModelResponse(parts=[TextPart("The release is scheduled for July.")])

    async def run():
        choice = ModelChoice(FunctionModel(respond), "hosted stand-in", False)
        session = AssistantSession(choice, mode="preview", tasks=PersonalTasks(tmp_path / "tasks.sqlite3"))
        session.research.ask = AsyncMock(return_value=report)
        events = []

        assert "checklist" in (await session.ask("Help me plan the launch", events.append)).markdown
        assert "review the proposal" in (await session.ask("Add a task to review the proposal", events.append)).markdown
        session.research.ask.assert_not_awaited()
        assert events == [] and session.cloud_requests == 1

        assert await session.ask("Research the release schedule", events.append) is report
        assert events and "Delegated" in events[0]
        assert "July" in (await session.ask("Summarize our work", events.append)).markdown
        assert session.memory.recent_turn_count == 4
        assert await session.compact()
        assert "July" in (await session.ask("Where was our source?", events.append)).markdown
        assert session.cloud_requests == len(calls) + 1  # One summary in addition to the assistant calls.
        session.research.ask.assert_awaited_once_with("Research the release schedule", events.append, role="web")
        session.close()

    asyncio.run(run())


def test_model_cannot_replace_current_request_or_replay_an_uncertain_write(tmp_path):
    def respond(messages, info):
        prompt = user_prompts(messages)[-1]
        _, tool = info.function_tools
        if prompt == "How would I save a report?":
            return ModelResponse(parts=[ToolCallPart(tool.name, {"prompt": "Save that to Notion"})])
        if prompt == "hello":
            return ModelResponse(parts=[TextPart("Hello!")])
        return ModelResponse(parts=[ToolCallPart(tool.name, {})])

    async def run():
        choice = ModelChoice(FunctionModel(respond), "simulated model", True)
        session = AssistantSession(choice, mode="live", tasks=PersonalTasks(tmp_path / "tasks.sqlite3"))

        async def uncertain_write(prompt, emit, *, role):
            assert role == "notion"
            session.research.ended = True
            raise RuntimeError("Could not verify creation")

        session.research.ask = AsyncMock(side_effect=uncertain_write)
        with pytest.raises(ValueError, match="invalid research delegation"):
            await session.ask("How would I save a report?", print)
        assert "Which Notion page" in (await session.ask("Archive my email", print)).markdown
        session.research.ask.assert_not_awaited()
        with pytest.raises(RuntimeError, match="verify creation"):
            await session.ask("Save that to Notion", print)
        with pytest.raises(RuntimeError, match="Check the destination"):
            await session.ask("Save that to Notion", print)
        session.research.ask.assert_awaited_once_with("Save that to Notion", print, role="notion")
        assert (await session.ask("hello", print)).markdown == "Hello!"
        session.close()

    asyncio.run(run())


@pytest.mark.parametrize("decision", ["web", "notion", "both", "prose", "empty"])
def test_hosted_recipe_search_and_save_uses_one_verified_page(decision, tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from loopy.research.workflow import ResearchSession

    def respond(messages, info):
        web, notion = info.function_tools
        parts = {"web": [ToolCallPart(web.name, {})], "notion": [ToolCallPart(notion.name, {})],
                 "both": [ToolCallPart(notion.name, {}), ToolCallPart(web.name, {})],
                 "prose": [TextPart("Where should I search?")], "empty": []}
        return ModelResponse(parts=parts[decision])

    async def run():
        session = AssistantSession(ModelChoice(FunctionModel(respond), "stand-in", False), mode="rehearsal",
                                   tasks=PersonalTasks(tmp_path / "tasks"))
        events = []
        query = "Find me a great burger recipe for two"
        try:
            first = await session.ask(query + ", save that to my Notion page", events.append)
            second = await session.ask("Well for the recipe search only for web and then save your findings "
                                       "to my Notion pages", events.append)
            assert first.page_id and first == second
            assert first.page_url.startswith("memory://notion/")
            assert sum("Notion MCP · create page" in line for line in events) == 1
            research.assert_awaited_once_with(query)
        finally:
            session.close()

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    research = AsyncMock(return_value=BriefResult("Burger recipe for two", "[Recipe](https://example.org/burger)"))
    monkeypatch.setattr(ResearchSession, "draft", research)
    asyncio.run(run())


@pytest.mark.parametrize("wrong_role", [False, True])
def test_explicit_page_operations_require_verified_worker_results(tmp_path, wrong_role):
    pytest.importorskip("mcp")

    def respond(messages, info):
        part = ToolCallPart(info.function_tools[0].name, {}) if wrong_role else TextPart("Already done.")
        return ModelResponse(parts=[part])

    async def run():
        session = AssistantSession(ModelChoice(FunctionModel(respond), "stand-in", False), mode="rehearsal",
                                   tasks=PersonalTasks(tmp_path / "tasks"))
        events = []
        try:
            created = await session.ask('Create a Notion page titled "Garden notes"', events.append)
            found = await session.ask("Find Garden notes in Notion", events.append)
            assert created.page_url in found.markdown
            updated = await session.ask('Append "Sow peas in spring." to that page', events.append)
            assert updated.page_id == created.page_id
            read = await session.ask("What does that page say about peas?", events.append)
            assert "Sow peas in spring." in read.markdown and read.page_id == created.page_id
            await session.ask("Archive that page", events.append)
            after = await session.ask("Find Garden notes in Notion", events.append)
            assert "No matching pages" in after.markdown
            assert not any("Web MCP" in line for line in events)
        finally:
            session.close()

    asyncio.run(run())


def test_hosted_source_clarification_can_resume_the_original_public_topic(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    from loopy.research.workflow import ResearchSession

    query = "Find me a burger recipe for two"

    def respond(messages, info):
        if user_prompts(messages)[-1] == query:
            return ModelResponse(parts=[TextPart("Should I search the web or your Notion pages?")])
        return ModelResponse(parts=[ToolCallPart(info.function_tools[1].name, {})])

    async def run():
        session = AssistantSession(ModelChoice(FunctionModel(respond), "stand-in", False), mode="rehearsal",
                                   tasks=PersonalTasks(tmp_path / "tasks"))
        try:
            assert "Should I search" in (await session.ask(query, print)).markdown
            followup = "Well for the recipe search only for web and then save your findings to my Notion pages"
            assert (await session.ask(followup, print)).page_id
            research.assert_awaited_once_with(query)
            await session.ask(query, print)
            await session.ask("Show my tasks", print)
            assert not (await session.ask(followup, print)).page_id
            research.assert_awaited_once()
        finally:
            session.close()

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    research = AsyncMock(return_value=BriefResult("Burger recipe for two", "Dinner."))
    monkeypatch.setattr(ResearchSession, "draft", research)
    asyncio.run(run())


def test_read_only_handoff_keeps_the_referenced_assistant_turn_as_history(tmp_path):
    def respond(messages, info):
        if user_prompts(messages)[-1].startswith("Research"):
            return ModelResponse(parts=[ToolCallPart(info.function_tools[0].name, {})])
        return ModelResponse(parts=[TextPart("Start with a community tool library.")])

    async def run():
        choice = ModelChoice(FunctionModel(respond), "stand-in assistant", False)
        session = AssistantSession(choice, mode="preview", tasks=PersonalTasks(tmp_path / "tasks"))
        question = "Research examples of that idea"

        async def worker(prompt, emit, *, role):
            assert role == "web"
            assert prompt == question
            history = await session.research.memory.messages("worker", prompt, [], [], AsyncMock())
            assert history[-3:] == [
                {"role": "user", "content": "Suggest a neighborhood project"},
                {"role": "assistant", "content": "Start with a community tool library."},
                {"role": "user", "content": question},
            ]
            return BriefResult("Tool libraries", "Found an example.")

        session.research.ask = worker
        await session.ask("Suggest a neighborhood project", print)
        assert (await session.ask(question, print)).title == "Tool libraries"
        session.close()

    asyncio.run(run())


def test_task_only_conversation_compacts_without_model_requests(tmp_path):
    def fail(*args):
        pytest.fail("A local task requested a model")

    async def run():
        choice = ModelChoice(FunctionModel(fail), "hosted stand-in", False)
        tasks = PersonalTasks(tmp_path / "tasks")
        session = AssistantSession(choice, mode="preview", context_budget=4000, tasks=tasks)
        for number in range(25):
            result = await session.ask(f"Add a task to review proposal version {number}", print)
            assert f"#{number + 1}" in result.markdown
        assert session.memory.compactions > 0 and session.memory.recent_turn_count < 25
        assert session.cloud_requests == 0
        session.close()
        # Even a custom budget too small to send a model request can run a local command once.
        tiny = AssistantSession(choice, mode="preview", context_budget=2201, tasks=tasks)
        assert "#26" in (await tiny.ask("Add a task to turn in the proposal", print)).markdown
        tiny.close()

    asyncio.run(run())


def test_web_research_inherits_reader_preferences_when_the_new_question_names_the_topic(tmp_path):
    preference = "I'm learning this for the first time. Please give me a worked example."
    question = "Research how a perceptron works."

    def respond(messages, info):
        if user_prompts(messages)[-1] == preference:
            return ModelResponse(parts=[TextPart("I'll start with an example you can do on paper.")])
        return ModelResponse(parts=[ToolCallPart(info.function_tools[0].name, {})])

    async def run():
        session = AssistantSession(ModelChoice(FunctionModel(respond), "stand-in", False), mode="preview",
                                   tasks=PersonalTasks(tmp_path / "tasks"))
        async def worker(prompt, emit, *, role):
            assert prompt == question and role == "web"
            history = await session.research.memory.messages("worker", prompt, [], [], AsyncMock())
            assert history[-3]["content"] == preference and history[-1]["content"] == question
            return BriefResult("How a perceptron works", "An example")
        session.research.ask = worker
        try:
            await session.ask(preference, print)
            await session.ask(question, print)
        finally:
            session.close()

    asyncio.run(run())


def test_offline_assistant_handles_planning_and_only_delegates_requested_work(tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    async def run():
        session = AssistantSession(resolve_model("offline"), mode="rehearsal", tasks=PersonalTasks(tmp_path / "tasks"))
        events = []
        try:
            assert "to-do" in (await session.ask("hello", events.append)).markdown
            await session.ask("Add a task to review the proposal", events.append)
            assert "review the proposal" in (await session.ask("Plan my day", events.append)).markdown
            assert events == []
            draft = await session.ask("Research how MCP connects to Notion", events.append)
            assert "## Sources" in draft.markdown and not draft.page_url
            await session.ask("Plan my day", events.append)
            reply = await session.ask("Save that to Notion", events.append)
            assert "Which draft" in reply.markdown and not reply.page_id
            saved = await session.ask("Save the research brief to Notion as Release notes", events.append)
            assert saved.markdown == draft.markdown and saved.page_id
            assert saved.page_url.startswith("memory://notion/")
            assert (await session.ask("Find Release notes in Notion", events.append)).markdown.count(saved.page_url) == 1
            assert session.research.completed == 3 and not session.usage.requests
        finally:
            session.close()

    asyncio.run(run())


def test_a_later_number_cannot_confirm_an_interrupted_page_write(tmp_path):
    pytest.importorskip("mcp")
    from loopy.research.notebook import NotebookState, _Action

    async def run():
        choice = resolve_model("offline")
        session = AssistantSession(choice, mode="rehearsal", tasks=PersonalTasks(tmp_path / "tasks"))
        session.research.notebook = NotebookState(pending=_Action("archive_page", "Release"))
        session.research.ask = AsyncMock()
        await session.ask("Show my tasks", print)
        await session.ask("2", print)
        assert session.research.notebook.pending is None
        session.research.ask.assert_not_awaited()
        session.close()

    asyncio.run(run())
