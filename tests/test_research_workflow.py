import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("mcp")

from loopy.research.context import Conversation
from loopy.research.models import Playbook, RehearsalModels
from loopy.research.workflow import ResearchSession, load_playbook


QUESTION = "How does MCP connect an AI assistant to Notion?"
SOURCE = {"title": "Notion integration guide", "url": "https://example.org/guide", "snippet": "Clients discover tools."}
PAGE = {"id": "8c5b1466-0b55-4e39-a6fc-44ddce6e5794", "url": "https://www.notion.so/example"}


def playbook():
    return Playbook(instructions="Find sources and cite them in the brief.", sections=["Findings"], max_searches=2)


def call(turn, name, arguments):
    return {"role": "assistant", "content": None, "tool_calls": [{
        "id": f"call_{turn}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)},
    }]}


def local_tools():
    return SimpleNamespace(search=AsyncMock(return_value=[SOURCE]), publish=AsyncMock(return_value=PAGE),
                           read_page=AsyncMock())


def test_rehearsal_runs_search_publishes_and_verifies_saved_markdown(tmp_path):
    from loopy.research.tools import connect_tools

    async def run():
        models = RehearsalModels()
        guide, reused = await load_playbook(models, tmp_path / "playbook.json")
        assert not reused
        async with connect_tools("rehearsal") as tools:
            session = ResearchSession(models, tools, guide, Conversation(), emit=lambda _: None)
            result = await session.run(QUESTION)
            assert result.title == QUESTION
            assert result.page_url.startswith("memory://notion/")
            page_id = result.page_url.rsplit("/", 1)[1]
            saved = await tools.read_page(page_id)
        assert result.markdown == saved["markdown"]
        assert saved["title"] == result.title
        assert "https://developers.notion.com/" in result.markdown

    asyncio.run(run())


def test_unreturned_citation_never_reaches_publisher():
    models = RehearsalModels()
    tools = local_tools()
    turns = []

    async def act(messages, schemas):
        turns.append(messages)
        if len(turns) == 1:
            return call(1, "web_search", {"query": QUESTION})
        sources = json.loads(next(m["content"] for m in messages if m["role"] == "tool"))["sources"]
        assert isinstance(sources[0]["id"], int)
        assert sources[0]["url"] == SOURCE["url"]
        return call(len(turns), "publish_brief", {"title": "Invalid citation", "sections": [
            {"heading": "Findings", "text": "An unsupported claim.", "source_ids": [999]},
        ]})

    models.act = act
    session = ResearchSession(models, tools, playbook(), Conversation(), emit=lambda _: None)
    with pytest.raises((ValueError, RuntimeError)):
        asyncio.run(session.run(QUESTION))
    tools.search.assert_awaited_once()
    tools.publish.assert_not_awaited()
    tools.read_page.assert_not_awaited()


def test_followup_search_shows_new_evidence_with_the_same_citation_id():
    from loopy.research.workflow import _collect

    known = {}
    first, = _collect([SOURCE], known)
    second, = _collect([dict(SOURCE, snippet="The next step is to list resources.")], known)
    assert first["id"] == second["id"] == 1 and len(known) == 1
    assert first["snippet"] == SOURCE["snippet"]
    assert second["snippet"] == "The next step is to list resources."


def test_research_can_return_readable_paragraphs_supplies_and_steps_with_verified_links():
    from loopy.research.workflow import Draft, _render

    draft = Draft(title="Prep for two", sections=[
        {"heading": "Before you start", "text": "Allow **ten minutes**.\n\nSet out two plates.", "source_ids": [1]},
        {"heading": "What you need", "layout": "bullets", "text": "2 buns\n- 4 lettuce leaves", "source_ids": [1]},
        {"heading": "Put it together", "layout": "steps",
         "text": "1. Wash the lettuce.\n2. Toast the buns.\nServe on [plates](https://unreturned.example/).",
         "source_ids": [1]},
    ])
    markdown = _render(draft, {SOURCE["url"]: dict(SOURCE, id=1)}, playbook())
    assert "Allow ten minutes.\n\nSet out two plates." in markdown
    assert "- 2 buns\n- 4 lettuce leaves" in markdown
    assert "1. Wash the lettuce.\n2. Toast the buns.\n3. Serve on plates." in markdown
    assert "unreturned.example" not in markdown and markdown.count(f"[1]({SOURCE['url']})") == 3


def test_repetitive_student_is_bounded_by_search_and_turn_limits():
    models = RehearsalModels()
    tools = local_tools()
    guide = playbook()
    calls = 0

    async def act(messages, schemas):
        nonlocal calls
        calls += 1
        assert calls <= 20, "the student has no bounded termination"
        return call(calls, "web_search", {"query": f"Research query number {calls}"})

    models.act = act
    session = ResearchSession(models, tools, guide, Conversation(), emit=lambda _: None)
    with pytest.raises((ValueError, RuntimeError)):
        asyncio.run(session.run(QUESTION))
    assert 0 < tools.search.await_count <= guide.max_searches
    tools.publish.assert_not_awaited()


def test_prose_after_search_requires_a_cited_submission_before_any_write():
    models = RehearsalModels()
    models.act = AsyncMock(side_effect=[
        call(1, "web_search", {"query": QUESTION}),
        {"role": "assistant", "content": "Here is the answer without the required sources."},
        call(3, "draft_brief", {"title": "MCP", "sections": [
            {"heading": "Evidence", "text": "Clients discover tools.", "source_ids": [1]},
        ]}),
    ])
    tools = local_tools()
    session = ResearchSession(models, tools, playbook(), Conversation(), emit=lambda _: None)
    result = asyncio.run(session.draft(QUESTION))
    assert SOURCE["url"] in result.markdown
    assert [tool["function"]["name"] for tool in models.act.await_args.args[1]] == ["draft_brief"]
    tools.search.assert_awaited_once()
    tools.publish.assert_not_awaited()


def test_readback_failure_stops_after_one_write():
    tools = local_tools()
    tools.read_page.side_effect = RuntimeError("readback unavailable")
    session = ResearchSession(RehearsalModels(), tools, playbook(), Conversation(), emit=lambda _: None)
    with pytest.raises((ValueError, RuntimeError)) as failure:
        asyncio.run(session.run(QUESTION))
    tools.publish.assert_awaited_once()
    tools.read_page.assert_awaited_once_with(PAGE["id"])
    assert PAGE["url"] in str(failure.value)


def test_worker_receives_teacher_guidance_on_validation_without_repeating_a_write():
    async def run():
        models = RehearsalModels()
        models.coach = AsyncMock(return_value="Supply the web_search query field.")
        models.act = AsyncMock(side_effect=[
            call(1, "web_search", {"unrecognized": "private user content"}),
            call(2, "web_search", {"query": QUESTION}),
            call(3, "draft_brief", {"title": "A brief", "sections": [
                {"heading": "Findings", "text": "Clients discover tools.", "source_ids": [1]}]}),
        ])
        tools = local_tools()
        session = ResearchSession(models, tools, playbook(), Conversation(), emit=lambda _: None)
        assert (await session.draft(QUESTION)).title == "A brief"
        assert models.coach.await_count == 1
        assert "query: Field required" in models.coach.await_args.args[0]
        assert "private user content" not in str(models.coach.await_args)
        repaired = models.act.await_args_list[1].args[0][-1]
        assert json.loads(repaired["content"])["teacher_feedback"] == models.coach.return_value
        tools.search.assert_awaited_once()
        tools.publish.assert_not_awaited()

    asyncio.run(run())


def test_playbook_is_reused_for_the_same_teacher_and_can_be_rebuilt(tmp_path):
    models = RehearsalModels()
    models.teach = AsyncMock(wraps=models.teach)
    path = tmp_path / "cache" / "playbook.json"

    async def run():
        built, reused = await load_playbook(models, path)
        assert not reused
        cached, reused = await load_playbook(models, path)
        assert reused and cached == built
        models.teach.assert_awaited_once()
        rebuilt, reused = await load_playbook(models, path, rebuild=True)
        assert not reused and rebuilt == built
        assert models.teach.await_count == 2

    asyncio.run(run())


def test_old_fixed_outline_is_replaced_on_first_use(tmp_path):
    path = tmp_path / "playbook.json"
    models = RehearsalModels()
    old = dict(playbook().model_dump(), instructions="Use the same headings for every report.")
    path.write_text(json.dumps({"teacher": models.teacher_name, "version": 1, "playbook": old}))
    fresh, was_reused = asyncio.run(load_playbook(models, path))
    assert not was_reused and fresh.instructions != old["instructions"]
    assert asyncio.run(load_playbook(models, path)) == (fresh, True)


def test_notion_v2_readback_compares_clickable_links_and_block_structure():
    from loopy.research.workflow import _page_structure

    link = "[1](https://docs.example/)"
    submitted = f"## Findings\n\nUse `https://mcp.notion.com/mcp` for access. {link}\n\n- One\n- Two"
    saved = f"## Findings\n\nUse <code>https://mcp.notion.com/mcp</code> for access. {link}\n\n- One\n\n- Two\n"
    assert _page_structure(submitted) == _page_structure(saved)
    assert _page_structure(submitted) != _page_structure(saved.replace(link, r"\[1\](https://docs.example/)"))
    assert _page_structure(submitted) != _page_structure(saved.replace("https://docs.example/", "https://wrong.example/"))
    assert _page_structure(submitted) != _page_structure(saved.removeprefix("## "))
