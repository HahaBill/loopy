import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import pytest

pytest.importorskip("mcp")


from loopy.research import tools as adapters
from loopy.research.notion_mcp import MemoryPages
from loopy.research.tools import ResearchToolError, _exa_sources, connect_tools


def test_rehearsal_through_stdio(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "unused")
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    captured = []
    real_stdio = adapters.stdio_client

    def record_stdio(params, **kwargs):
        captured.append(params.env)
        return real_stdio(params, **kwargs)

    monkeypatch.setattr(adapters, "stdio_client", record_stdio)

    async def run():
        async with connect_tools("rehearsal") as tools:
            sources = await tools.search("How does MCP connect an AI assistant to Notion?")
            assert len(sources) == 3
            assert "notion.com" in sources[0]["url"]
            assert await tools.search("notion MCP", 1) == (await tools.search("notion MCP", 3))[:1]
            assert await tools.search("xylophone") == []
            with pytest.raises(ValueError, match="limit"):
                await tools.search("MCP", 11)
            with pytest.raises(ValueError, match="Title"):
                await tools.publish("", "body")
            markdown = "    literal indentation\n\n## Sources\n\n" + "\n".join(
                f"- [{s['title']}]({s['url']})" for s in sources
            ) + "\n"
            page = await tools.publish("Notion research", markdown)
            assert page["url"].startswith("memory://")
            assert (await tools.read_page(page["id"])) == {
                "id": page["id"], "title": "Notion research", "markdown": markdown,
            }
            with pytest.raises(ResearchToolError, match="this session"):
                await tools.read_page(str(uuid4()))

    asyncio.run(run())
    assert captured == [{}]


def test_preserves_workflow_error_when_closing_stdio():
    async def run():
        async with connect_tools("rehearsal"):
            raise ValueError("caller failed")

    with pytest.raises(ValueError, match="caller failed"):
        asyncio.run(run())


def test_page_crud_across_stdio_connections(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("A Notion-only operation tried to open a web search connection")

    monkeypatch.setattr(adapters, "streamable_http_client", no_network)
    store_path = tmp_path / "chat.sqlite3"

    async def run():
        async with connect_tools("preview", store_path=store_path) as tools:
            page = await tools.publish("Café meeting notes", "Opening note.")
            another = await tools.publish("Café ideas", "A second page.")
        async with connect_tools("preview", store_path=store_path) as tools:
            target = {**page, "title": "Café meeting notes"}
            assert await tools.find_pages(" CAFÉ meeting ") == [target]
            assert len(await tools.find_pages("")) == 2
            assert await tools.find_pages("Caffé meeting") == []
            assert await tools.append_page(page["id"], "Review Friday.") == {**target, "text": "Review Friday."}
            assert (await tools.read_page(page["id"]))["markdown"] == "Opening note.\n\nReview Friday."
            assert await tools.archive_page(page["id"]) == {**target, "in_trash": True}
        async with connect_tools("preview", store_path=store_path) as tools:
            assert await tools.find_pages("café") == [{**another, "title": "Café ideas"}]
            with pytest.raises(ResearchToolError, match="session"):
                await tools.read_page(page["id"])
            with pytest.raises(ResearchToolError, match="session"):
                await tools.append_page(page["id"], "late edit")
        async with connect_tools("rehearsal", store_path=tmp_path / "other.sqlite3") as tools:
            assert await tools.find_pages("") == []

    asyncio.run(run())


def test_simultaneous_memory_appends_are_retained(tmp_path):
    path = tmp_path / "parallel.sqlite3"
    pages = MemoryPages(path)
    page_id = asyncio.run(pages.publish("Plan", "Original"))["id"]

    def append(index):
        writer = MemoryPages(path)
        try:
            asyncio.run(writer.append_page(page_id, f"Paragraph {index}"))
        finally:
            writer.db.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(append, range(12)))
    markdown = asyncio.run(pages.read_page(page_id))["markdown"]
    assert set(markdown.split("\n\n")) == {"Original", *(f"Paragraph {i}" for i in range(12))}
    pages.db.close()


def test_live_requires_target_before_opening_connections(monkeypatch):
    monkeypatch.delenv("NOTION_PARENT_PAGE_ID", raising=False)

    async def run():
        async with connect_tools("live"):
            pytest.fail("connections should not open")

    with pytest.raises(ResearchToolError, match="NOTION_PARENT_PAGE_ID"):
        asyncio.run(run())
    monkeypatch.setenv("NOTION_PARENT_PAGE_ID", "not-an-id")
    with pytest.raises(ResearchToolError, match="UUID"):
        asyncio.run(run())


def test_live_web_search_can_run_before_notion_sign_in(monkeypatch):
    from mcp.types import CallToolResult, TextContent
    from loopy.research import notion_auth

    def unexpected(*args, **kwargs):
        pytest.fail("Web-only research opened a Notion transport")

    async def exa(args):
        assert args["query"] == "Picnic ideas" and args["numResults"] == 1 and args["objective"]
        return CallToolResult(content=[TextContent(type="text", text="Title: Picnic\nURL: https://example.org/\nText: Lunch.")])

    monkeypatch.setenv("NOTION_PARENT_PAGE_ID", str(uuid4()))
    monkeypatch.setattr(notion_auth, "notion_session", unexpected)
    monkeypatch.setattr(adapters, "stdio_client", unexpected)
    monkeypatch.setattr(adapters, "_web_search", exa)

    async def run():
        async with connect_tools("live") as tools:
            assert (await tools.search("Picnic ideas", 1))[0]["snippet"] == "Lunch."
    asyncio.run(run())


def test_exa_excerpts_and_deduplication():
    body = "\n\n---\n\n".join([
        "Title: Official guide\nURL: https://docs.example/a\nPublished: N/A\nAuthor: N/A\nHighlights:\n"
        "The first sentence.\nMore detail.",
        "Title: Mirror\nURL: https://docs.example/a\nText: Duplicate",
        "Title: Invalid\nURL: file:///private/example\nText: Reject",
        "Title: Summary\nAuthor: Team\nURL: https://example.com/b\nSummary: Another source.",
    ])
    assert _exa_sources(body, 3) == [
        {"title": "Official guide", "url": "https://docs.example/a",
         "snippet": "The first sentence. More detail."},
        {"title": "Summary", "url": "https://example.com/b", "snippet": "Another source."},
    ]
    assert len(_exa_sources(body, 1)) == 1


def test_webpage_title_lines_remain_in_their_own_excerpt():
    body = (
        "Title: Forms guide\nURL: https://example.com/forms\nPublished: N/A\nAuthor: N/A\nHighlights:\n"
        "Use these fields.\nTitle: Event\nURL: https://example.com/calendar\nText: Example event.\n"
        "\n---\n\nFill in the rest.\n\n---\n\n"
        "Title: Second guide\nURL: https://example.com/docs\nText: Final result."
    )
    first, second = _exa_sources(body, 3)
    assert first == {"title": "Forms guide", "url": "https://example.com/forms",
                     "snippet": "Use these fields. Title: Event URL: https://example.com/calendar "
                                "Text: Example event. --- Fill in the rest."}
    assert second["url"] == "https://example.com/docs"


@pytest.mark.skipif(os.getenv("LOOPY_TEST_WEB_SEARCH") != "1", reason="opt-in live Exa search")
def test_preview_searches_the_web_and_reads_a_local_page():
    async def run():
        async with connect_tools("preview") as tools:
            sources = await tools.search("Official Notion developer docs MCP connecting an AI assistant", 2)
            assert sources
            assert all(s["url"].startswith(("https://", "http://")) and s["snippet"] for s in sources)
            markdown = f"[Source]({sources[0]['url']})"
            page = await tools.publish("Live search check", markdown)
            assert (await tools.read_page(page["id"]))["markdown"] == markdown

    asyncio.run(run())


@pytest.mark.skipif(os.getenv("LOOPY_TEST_LIVE_NOTION") != "1", reason="opt-in live Notion round trip")
def test_live_notion_formatted_page_round_trip():
    from loopy.agent.llm import load_env_file
    from loopy.research.page_format import page_structure

    async def run():
        title = f"Loopy format check {uuid4()}"
        markdown = ("# Prep\n\n| Item | Count |\n| --- | --- |\n| Buns | 2 |\n\n"
                    "- [ ] Toast\n- [x] Wash\n\n[Recipe](https://example.org/recipe)\n\n"
                    "```python\ndef buns(guests):\n    return guests\n```")
        async with connect_tools("live") as tools:
            page = await tools.publish(title, markdown)
            page_id = page["id"]
            try:
                saved = await tools.read_page(page_id)
                assert saved["title"] == title and page_structure(saved["markdown"]) == page_structure(markdown)
                # A second official MCP session independently reads the stored page by its returned ID.
                async with connect_tools("live") as other:
                    independent = await other.read_page(page_id)
                    assert page_structure(independent["markdown"]) == page_structure(markdown)
                assert (await tools.append_page(page_id, "Checked in Notion."))["text"] == "Checked in Notion."
            finally:
                await tools.archive_page(page_id)
            assert await tools.find_pages(title) == []

    with patch.dict(os.environ):
        load_env_file(os.environ.get("LOOPY_TEST_ENV_FILE", ".env"))
        asyncio.run(run())
