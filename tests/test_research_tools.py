import asyncio
import json
import os
from uuid import uuid4

import pytest

pytest.importorskip("mcp")

import httpx

from loopy.research import tools as adapters
from loopy.research.notion_mcp import NotionPages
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
            markdown = "## Sources\n\n" + "\n".join(f"- [{s['title']}]({s['url']})" for s in sources)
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


def test_live_requires_target_before_opening_connections(monkeypatch):
    monkeypatch.setenv("NOTION_TOKEN", "placeholder")
    monkeypatch.delenv("NOTION_PARENT_PAGE_ID", raising=False)

    async def run():
        async with connect_tools("live"):
            pytest.fail("connections should not open")

    with pytest.raises(ResearchToolError, match="NOTION_PARENT_PAGE_ID"):
        asyncio.run(run())
    monkeypatch.setenv("NOTION_PARENT_PAGE_ID", "not-an-id")
    with pytest.raises(ResearchToolError, match="UUID"):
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


def test_live_notion_fixed_parent_and_independent_readback():
    parent_id, page_id, foreign_id = (str(uuid4()) for _ in range(3))
    requests = []
    markdown = "See [source](https://example.com/source)."

    def handler(request):
        requests.append((request.method, request.url.path))
        assert request.headers["Authorization"] == "Bearer unit-test-value"
        if request.method == "POST":
            payload = json.loads(request.content)
            assert payload["parent"]["page_id"] == parent_id
            assert payload["markdown"] == markdown
            assert payload["properties"]["title"]["title"][0]["text"]["content"] == "Test title"
            return httpx.Response(200, json={"id": page_id, "url": "https://notion.so/example"})
        if request.url.path.endswith("/markdown"):
            assert request.url.params["markdown_version"] == "v2"
            return httpx.Response(200, json={"markdown": markdown + "\n", "truncated": False})
        return httpx.Response(200, json={
            "properties": {"title": {"title": [{"plain_text": "Saved title"}]}},
            "parent": {"type": "page_id", "page_id": parent_id},
        })

    async def run():
        app = NotionPages("unit-test-value", parent_id, transport=httpx.MockTransport(handler))
        with pytest.raises(ValueError, match="this session"):
            await app.read_page(foreign_id)
        assert (await app.publish("Test title", markdown))["id"] == page_id
        saved = await app.read_page(page_id)
        assert saved == {"id": page_id, "title": "Saved title", "markdown": markdown + "\n"}

    asyncio.run(run())
    assert requests == [("POST", "/v1/pages"), ("GET", f"/v1/pages/{page_id}"),
                        ("GET", f"/v1/pages/{page_id}/markdown")]


def test_uncertain_notion_write_is_not_retried():
    attempts = []

    def handler(request):
        attempts.append(request.method)
        raise httpx.ReadTimeout("raw transport details are suppressed")

    service = NotionPages("test-value", str(uuid4()), transport=httpx.MockTransport(handler))
    with pytest.raises(ValueError, match="could not be reached"):
        asyncio.run(service.publish("Example", "Example body"))
    assert attempts == ["POST"]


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
