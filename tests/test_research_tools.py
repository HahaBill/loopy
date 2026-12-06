import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

pytest.importorskip("mcp")

import httpx

from loopy.research import tools as adapters
from loopy.research.notion_mcp import MemoryPages, NotionPages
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
        if request.url.path == f"/v1/blocks/{parent_id}/children":
            return httpx.Response(200, json={"has_more": False, "results": [
                {"id": page_id, "type": "child_page", "child_page": {"title": "Saved title"}},
            ]})
        if request.url.path.endswith("/markdown"):
            assert request.url.params["markdown_version"] == "v2"
            return httpx.Response(200, json={"object": "page_markdown", "id": page_id,
                                            "markdown": markdown + "\n", "truncated": False})
        return httpx.Response(200, json={
            "object": "page", "id": page_id, "in_trash": False,
            "properties": {"title": {"title": [{"plain_text": "Saved title"}]}},
            "parent": {"type": "page_id", "page_id": parent_id},
        })

    async def run():
        app = NotionPages("unit-test-value", parent_id, transport=httpx.MockTransport(handler))
        with pytest.raises(ValueError, match="configured parent"):
            await app.read_page(foreign_id)
        assert (await app.publish("Test title", markdown))["id"] == page_id
        saved = await app.read_page(page_id)
        assert saved == {"id": page_id, "title": "Saved title", "markdown": markdown + "\n"}

    asyncio.run(run())
    assert requests == [("GET", f"/v1/blocks/{parent_id}/children"), ("POST", "/v1/pages"),
                        ("GET", f"/v1/blocks/{parent_id}/children"), ("GET", f"/v1/pages/{page_id}"),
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


def test_live_existing_page_search_paginates_with_no_index_or_cross_parent_access():
    parent, page, other = (str(uuid4()) for _ in range(3))
    child_path = f"/v1/blocks/{parent}/children"

    def handler(request):
        assert request.method == "GET" and request.url.path == child_path
        if request.url.params.get("start_cursor"):
            assert request.url.params["start_cursor"] == "next"
            return httpx.Response(200, json={"results": [
                {"id": page, "type": "child_page", "child_page": {"title": "Démo notes"}},
            ], "has_more": False})
        return httpx.Response(200, json={"results": [
            {"id": other, "type": "child_database", "child_database": {"title": "Démo tasks"}},
            {"id": other, "type": "link_to_page", "link_to_page": {"page_id": other}},
            {"id": other, "type": "child_page", "child_page": {"title": "Démo trash"}, "in_trash": True},
        ], "has_more": True, "next_cursor": "next"})

    async def run():
        service = NotionPages("unit-test-value", parent, transport=httpx.MockTransport(handler))
        matches = await service.find_pages(" DÉMO ")
        assert matches == [{"id": page, "title": "Démo notes", "url": f"https://www.notion.so/{page.replace('-', '')}"}]
        assert await service.find_pages("Démoo") == []
        for target in (other, parent):
            with pytest.raises(ValueError, match="configured parent"):
                await service.read_page(target)
            with pytest.raises(ValueError, match="configured parent"):
                await service.append_page(target, "A note")
            with pytest.raises(ValueError, match="configured parent"):
                await service.archive_page(target)

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["success", "moved", "unconfirmed", "timeout", "ack_lost"])
def test_live_append_and_archive_independent_readbacks(mode):
    parent, page, old_block, new_block = (str(uuid4()) for _ in range(4))
    active = True
    writes = []
    text = "Use **literal text**."
    summary = {"id": page, "title": "Saved title", "url": "https://www.notion.so/a-page"}

    def handler(request):
        nonlocal active
        path = request.url.path
        if request.method == "PATCH":
            writes.append(path)
            if mode == "timeout":
                raise httpx.ReadTimeout("The server may have applied the write.")
            if mode == "ack_lost":
                if path == f"/v1/pages/{page}":
                    active = False
                raise httpx.ReadTimeout("The server applied the write, but the reply was lost.")
            body = json.loads(request.content)
            if path == f"/v1/blocks/{page}/children":
                assert body == {"children": [{"object": "block", "type": "paragraph", "paragraph": {
                    "rich_text": [{"type": "text", "text": {"content": text}}]}}]}
                return httpx.Response(200, json={"results": [{"id": new_block}]})
            assert path == f"/v1/pages/{page}" and body == {"in_trash": True}
            active = mode != "success"
            return httpx.Response(200, json={"id": page, "in_trash": True})
        if path == f"/v1/blocks/{parent}/children":
            return httpx.Response(200, json={"results": [
                {"id": page, "type": "child_page", "child_page": {"title": "Saved title"}},
            ], "has_more": False})
        if path == f"/v1/blocks/{page}/children":
            # The old identical paragraph must never confirm a new append.
            def paragraph(block_id, content):
                return {"id": block_id, "type": "paragraph", "paragraph": {"rich_text": [{"plain_text": content}]}}
            return httpx.Response(200, json={"results": [
                paragraph(old_block, text), paragraph(new_block, text if mode == "success" else "different"),
            ], "has_more": False})
        assert path == f"/v1/pages/{page}"
        return httpx.Response(200, json={"object": "page", "id": page, "url": summary["url"], "in_trash": not active,
                                        "parent": {"type": "page_id", "page_id": old_block if mode == "moved" else parent},
                                        "properties": {"title": {"title": [{"plain_text": "Saved title"}]}}})

    async def run():
        service = NotionPages("unit-test-value", parent, transport=httpx.MockTransport(handler))
        if mode == "success":
            assert await service.append_page(page, text) == {**summary, "text": text}
            assert await service.archive_page(page) == {**summary, "in_trash": True}
        else:
            expected = "outside" if mode == "moved" else "before retrying"
            with pytest.raises(ValueError, match=expected):
                await service.append_page(page, text)
            if mode == "ack_lost":
                assert await service.archive_page(page) == {**summary, "in_trash": True}
            else:
                with pytest.raises(ValueError, match=expected):
                    await service.archive_page(page)

    asyncio.run(run())
    assert writes == ([] if mode == "moved" else [f"/v1/blocks/{page}/children", f"/v1/pages/{page}"])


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
