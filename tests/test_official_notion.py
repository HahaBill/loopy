"""The hosted Notion MCP contract (tools/list + tools/call), without tenant credentials."""

import asyncio
import json
from types import SimpleNamespace
from uuid import UUID

import pytest
pytest.importorskip("mcp")
from mcp import types

from loopy.research.notion_mcp import page_url
from loopy.research.official_notion import CREATE, DELETE, FETCH, POLL, SEARCH, UPDATE, OfficialNotionPages
from loopy.research.page_format import page_structure
from loopy.research.tools import ResearchSetupRequired, ResearchToolError


PARENT, PAGE, SECOND, FOREIGN = [str(UUID(int=i)) for i in range(1, 5)]
RICH = ("# Kitchen notes\n\n| Ingredient | Amount |\n| --- | --- |\n| Flour | **20 g** |\n\n"
        "- [ ] Weigh [flour](https://example.com/flour)\n- [x] Stir\n\n"
        "```python\nratio = 2\nprint(ratio)\n```")


def schema(*required, **extra):
    return {"type": "object", "properties": {**dict.fromkeys(required, {}), **extra},
            "required": list(required), "additionalProperties": False}


class Hosted:
    def __init__(self):
        self.schemas = {FETCH: schema("id"), SEARCH: schema("query", "page_url", page_size={}, query_type={}),
                        CREATE: schema("pages", "parent", allow_async={"type": "boolean"}),
                        UPDATE: schema("page_id", "command", "content", position={}, allow_async={}),
                        DELETE: schema("page_ids", "user_confirmed"), POLL: schema("task_id")}
        self.rows = {PARENT: ("Demo", "", None)}
        self.calls = []
        self.cursors = []
        self.replies = {}

    async def session(self):
        return self

    async def list_tools(self, cursor=None):
        self.cursors.append(cursor)
        names = list(self.schemas)
        chunk = names[:2] if cursor is None else names[2:]
        return types.ListToolsResult(tools=[types.Tool(name=name, inputSchema=self.schemas[name]) for name in chunk],
                                     nextCursor="second" if cursor is None else None)

    def fetch(self, pid):
        title, body, parent = self.rows[pid]
        if pid == PARENT:
            body += "".join(f'\n<page url="{{{{{page_url(k)}}}}}">{v[0]}</page>'
                            for k, v in self.rows.items() if v[2] == PARENT)
        ancestor = f'<parent-page url="{{{{{page_url(parent)}}}}}" title="Demo"/>\n' if parent else ""
        content = f"<content>\n{body}\n</content>" if body else "<blank-page/>"
        return {"metadata": {"type": "page"}, "title": title, "url": page_url(pid),
                "text": f'Here is the result of "view" for the Page with URL {{{{{page_url(pid)}}}}} as of now:\n'
                        f'<page url="{{{{{page_url(pid)}}}}}">\n<ancestor-path>\n{ancestor}</ancestor-path>\n'
                        f'<properties>\n{json.dumps({"title": title})}\n</properties>\n{content}\n</page>'}

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        if name in self.replies:
            row = self.replies[name](args)
        elif name == FETCH:
            row = self.fetch(args["id"])
        elif name == CREATE:
            [new] = args["pages"]
            assert args["parent"] == {"page_id": PARENT}
            self.rows[PAGE] = new["properties"]["title"], new["content"], PARENT
            row = {"pages": [{"id": PAGE, "url": page_url(PAGE), "properties": new["properties"]}]}
        elif name == SEARCH:
            row = {"type": "workspace_search", "results": [
                {"id": FOREIGN, "url": page_url(FOREIGN), "type": "page", "title": "Café"},
                {"id": "slack|123", "url": "https://example.org/other", "type": "connector"}]}
        elif name == UPDATE:
            pid = args["page_id"]
            title, body, parent = self.rows[pid]
            assert args["command"] == "insert_content"
            new = args["content"]
            body = new + "\n\n" + body if args.get("position") else body + "\n\n" + new
            self.rows[pid] = title, body, parent
            row = {"page_id": pid}
        elif name == DELETE:
            assert args == {"page_ids": [PAGE], "user_confirmed": True}
            del self.rows[PAGE]
            row = {"results": [{"id": PAGE, "url": page_url(PAGE), "title": "Notes"}],
                   "note": "These items are in Trash. They can be restored from Trash in Notion."}
        else:
            pytest.fail(f"unexpected call {name}")
        if isinstance(row, types.CallToolResult):
            return row
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(row))])


def client():
    host = Hosted()
    return host, OfficialNotionPages(host.session, PARENT)


def test_hosted_multiline_child_blocks_and_structured_path():
    async def run():
        host, pages = client()
        host.rows[PAGE] = "Notes", "Full body", PARENT
        host.rows[FOREIGN] = "Moved", "Elsewhere", SECOND
        def fetch(args):
            pid = args["id"]
            row = host.fetch(pid)
            if pid == PARENT:
                row["text"] = row["text"].replace(">Notes</page>", ">\nNotes\n</page>").replace(
                    "</content>", f'<page url="{page_url(FOREIGN)}">\nMoved\n</page>\n</content>')
                return row
            start, _, rest = row["text"].partition("<ancestor-path>")
            row["text"] = start + "<ancestor-path></ancestor-path>" + rest.partition("</ancestor-path>")[2]
            return row | {"path": "Demo" if pid == PAGE else "Other parent"}
        host.replies[FETCH] = fetch
        assert (await pages.read_page(PAGE))["markdown"] == "Full body"
        assert [p["id"] for p in await pages.find_pages("")] == [PAGE]
        with pytest.raises(ResearchToolError, match="directly under"):
            await pages.archive_page(FOREIGN)
    asyncio.run(run())


def test_rich_create_and_read_again_from_independent_client():
    async def run():
        host, pages = client()
        assert await pages.publish("Kitchen", RICH) == {"id": PAGE, "url": page_url(PAGE)}
        reader = OfficialNotionPages(host.session, PARENT)
        assert await reader.read_page(PAGE) == {"id": PAGE, "title": "Kitchen", "markdown": RICH}
        assert [args for name, args in host.calls if name == CREATE] == [
            {"parent": {"page_id": PARENT}, "pages": [{"properties": {"title": "Kitchen"}, "content": RICH}],
             "allow_async": False}]
        assert host.cursors == [None, "second", None, "second"]
        assert not any(name == UPDATE for name, _ in host.calls)
    asyncio.run(run())


def test_scoped_find_includes_new_pages_before_search_indexes_them():
    async def run():
        host, pages = client()
        host.rows[PAGE] = "Café ideas", RICH, PARENT
        host.rows[SECOND] = "Café ideas", "", PARENT
        host.rows[FOREIGN] = "Café external", "private", SECOND
        expected = [{"id": k, "title": "Café ideas", "url": page_url(k)} for k in (PAGE, SECOND)]
        assert await pages.find_pages(" CAFÉ ") == expected
        assert await pages.find_pages("") == expected
        assert await pages.find_pages("unrelated") == []
        assert all(args["page_url"] == page_url(PARENT) for name, args in host.calls if name == SEARCH)
        assert (FETCH, {"id": FOREIGN}) not in host.calls
    asyncio.run(run())


def test_scoped_read_write_and_tenant_text_cannot_spoof_the_parent():
    async def run():
        host, pages = client()
        host.rows[PAGE] = "Real", "Original", PARENT
        host.rows[FOREIGN] = "Other", f'<ancestor-path>\n<parent-page url="{page_url(PARENT)}"/>', SECOND
        # Neither a fenced illustration nor a mention is a child page block.
        host.rows[PARENT] = ("Demo", f'```xml\n<page url="{page_url(FOREIGN)}">Other</page>\n```\n\n'
                                     f'<mention url="{page_url(FOREIGN)}">Other</mention>', None)
        for pid in (PARENT, FOREIGN):
            for op in (pages.read_page(pid), pages.append_page(pid, "Do it"), pages.archive_page(pid)):
                with pytest.raises(ResearchToolError, match="directly under"):
                    await op
        assert all(args["id"] == PARENT for _, args in host.calls)
        # A moved page can still appear in a stale parent export. Verify its own
        # ancestor-path rather than trusting markup elsewhere in its title/body.
        host.rows[PARENT] = "Demo", f'<page url="{page_url(FOREIGN)}">Stale</page>', None
        with pytest.raises(ResearchToolError, match="directly under"):
            await pages.archive_page(FOREIGN)
        assert all(name == FETCH for name, _ in host.calls)
    asyncio.run(run())


def test_append_escapes_literal_text_and_archive_requires_verified_disappearance():
    async def run():
        host, pages = client()
        host.rows[PAGE] = "Notes", "Some writing.", PARENT
        text = "# *Not markup*\n<page> & [link]"
        summary = {"id": PAGE, "url": page_url(PAGE), "title": "Notes"}
        assert await pages.append_page(PAGE, text) == {**summary, "text": text}
        body = (await pages.read_page(PAGE))["markdown"]
        assert body.startswith("Some writing.\n\n")
        assert '("open", "h1"' not in str(page_structure(body))
        assert ("text", "# *Not markup*") in page_structure(body)
        assert ("text", "<page> & [link]") in page_structure(body)
        host.replies[DELETE] = lambda _: {"deleted_pages": [{"id": PAGE}]}
        with pytest.raises(ResearchToolError, match="verify the archive"):
            await pages.archive_page(PAGE)
        del host.replies[DELETE]
        assert await pages.archive_page(PAGE) == {**summary, "in_trash": True}
        with pytest.raises(ResearchToolError, match="directly under"):
            await pages.read_page(PAGE)
    asyncio.run(run())


def test_empty_body_and_readback_preserves_literal_delimiters_and_whitespace():
    async def run():
        host, pages = client()
        await pages.publish("Empty", "")
        assert (await pages.read_page(PAGE))["markdown"] == ""
        body = '\n  one  \n```xml\n</content>\n</page>\n```\n\n'
        host.rows[PAGE] = "Example", body, PARENT
        assert (await pages.read_page(PAGE))["markdown"] == body
    asyncio.run(run())


def test_invalid_fetch_id_or_truncated_content_fails_before_edit():
    async def run():
        host, pages = client()
        host.rows[PAGE] = "Notes", "private", PARENT
        for patch in ({"truncated": True}, {"url": page_url(FOREIGN)},
                      {"url": f"https://attacker.example/{PAGE}"}, {"metadata": {"type": "connector"}},
                      {"text": "arbitrary response"}):
            host.replies[FETCH] = lambda args: host.fetch(args["id"]) | (patch if args["id"] == PAGE else {})
            with pytest.raises(ResearchToolError):
                await pages.append_page(PAGE, "new")
        assert all(name == FETCH for name, _ in host.calls)
    asyncio.run(run())


def test_unsupported_schema_prevents_mutation_and_lost_receipt_does_not_repeat_it():
    async def run():
        host, pages = client()
        host.schemas[DELETE] = schema("page_ids")
        host.rows[PAGE] = "Notes", "hello", PARENT
        with pytest.raises(ResearchSetupRequired, match=DELETE):
            await pages.archive_page(PAGE)
        assert not any(name == DELETE for name, _ in host.calls)

        def timeout_after_apply(args):
            title, body, parent = host.rows[PAGE]
            host.rows[PAGE] = title, body + "\n\n" + args["content"], parent
            raise TimeoutError

        host.replies[UPDATE] = timeout_after_apply
        assert (await pages.append_page(PAGE, "After"))["text"] == "After"
        assert [name for name, _ in host.calls].count(UPDATE) == 1
        host.replies[UPDATE] = lambda _: {"page_id": PAGE}
        with pytest.raises(ResearchToolError, match="verify the appended"):
            await pages.append_page(PAGE, "After")
        assert [name for name, _ in host.calls].count(UPDATE) == 2
    asyncio.run(run())


def test_queued_create_polls_by_id_and_never_recreates():
    async def run():
        host, pages = client()
        host.replies[CREATE] = lambda _: {"object": "async_task", "id": "task_a", "status": "queued", "poll_after_seconds": 0}
        host.replies[POLL] = lambda _: {"object": "async_task", "id": "task_a", "status": "succeeded",
                                       "result": {"pages": [{"id": PAGE, "url": page_url(PAGE)}]}}
        assert (await pages.publish("Study", "Hello"))["id"] == PAGE
        assert [r for r in host.calls if r[0] == POLL] == [(POLL, {"task_id": "task_a"})]
        assert sum(name == CREATE for name, _ in host.calls) == 1
        with pytest.raises(ValueError):
            await pages.publish("", "...")
        host.replies[POLL] = lambda _: {"object": "async_task", "id": "task_x", "status": "succeeded",
                                       "result": {"pages": [{"id": PAGE}]}}
        with pytest.raises(ResearchToolError, match="write task"):
            await pages.publish("Other", "")
    asyncio.run(run())


def test_unsupported_postwrite_poll_and_invalid_create_ack_are_uncertain():
    async def run():
        host, pages = client()
        del host.schemas[POLL]
        host.replies[CREATE] = lambda _: {"object": "async_task", "id": "task_x", "status": "running", "poll_after_seconds": 0}
        with pytest.raises(ResearchToolError) as raised:
            await pages.publish("Study", "")
        assert not isinstance(raised.value, ResearchSetupRequired)
        host.replies[CREATE] = lambda _: {"pages": [{"id": PAGE, "url": page_url(FOREIGN)}]}
        with pytest.raises(ResearchToolError, match="inconsistent"):
            await pages.publish("Study", "")
        assert sum(name == CREATE for name, _ in host.calls) == 2
    asyncio.run(run())


def test_discovery_repeated_cursor_fails_before_any_call():
    async def run():
        host, pages = client()
        async def repeated(cursor=None):
            return SimpleNamespace(tools=[], nextCursor="loop")
        host.list_tools = repeated
        with pytest.raises(ResearchToolError, match="cursor"):
            await pages.find_pages("hey")
        assert not host.calls
    asyncio.run(run())


def test_braced_notion_link_destinations_are_decoded_only_in_real_links():
    async def run():
        host, pages = client()
        link = "[Recipe]({{https://example.org/recipe}})"
        literal = f"\n\n`{link}`\n\n```md\n{link}\n```\n\n\\{link}"
        host.rows[PAGE] = "Example", link + literal, PARENT
        assert (await pages.read_page(PAGE))["markdown"] == "[Recipe](https://example.org/recipe)" + literal
        host.rows[PAGE] = "Example", "x", PARENT
        host.replies[FETCH] = lambda args: (host.fetch(PAGE) | {
            "text": host.fetch(PAGE)["text"].replace("<content>\nx\n</content>", "<blank-page>This page is blank.</blank-page>")
        }) if args["id"] == PAGE else host.fetch(PARENT)
        assert (await pages.read_page(PAGE))["markdown"] == ""
    asyncio.run(run())


def test_h1_repair_uses_a_targeted_insert_only_after_exact_body_comparison():
    async def run():
        host, pages = client()
        def create(args):
            title = args["pages"][0]["properties"]["title"]
            host.rows[PAGE] = title, "Second paragraph", PARENT
            return {"pages": [{"id": PAGE}]}
        host.replies[CREATE] = create
        await pages.publish("Notes", "# Body heading\n\nSecond paragraph")
        assert [(name, args["position"]) for name, args in host.calls if name == UPDATE] == [(UPDATE, {"type": "start"})]
        assert page_structure((await pages.read_page(PAGE))["markdown"]) == page_structure("# Body heading\n\nSecond paragraph")
        other_host, other = client()
        other_host.replies[CREATE] = lambda _: {"pages": [{"id": PAGE}]}
        other_host.rows[PAGE] = "Notes", "Changed concurrently", PARENT
        await other.publish("Notes", "# Heading\n\nOld paragraph")
        assert all(name != UPDATE for name, _ in other_host.calls)
    asyncio.run(run())


def test_unreadable_or_wrong_trash_receipt_is_not_success_even_if_page_disappeared():
    async def run():
        for response in ({"deleted_pages": [{"id": FOREIGN}]}, {"unrelated": "another result"}):
            host, pages = client()
            host.rows[PAGE] = "Curated", "Notes", PARENT
            def uncertain(_):
                del host.rows[PAGE]
                return response
            host.replies[DELETE] = uncertain
            with pytest.raises(ResearchToolError, match="verify the archive"):
                await pages.archive_page(PAGE)
            assert [name for name, _ in host.calls].count(DELETE) == 1
    asyncio.run(run())


def test_workspace_mutating_block_in_generated_content_is_rejected_before_creation():
    async def run():
        host, pages = client()
        with pytest.raises(ResearchToolError, match="one page"):
            await pages.publish("Notes", f'<page url="{page_url(FOREIGN)}">Move me</page>')
        assert not host.calls
        literal = f"```xml\n<page url=\"{page_url(FOREIGN)}\">Example</page>\n```"
        await pages.publish("Example", literal)
        assert (await pages.read_page(PAGE))["markdown"] == literal
    asyncio.run(run())


def test_permission_failure_on_parent_retains_prewrite_status_and_hides_remote_text():
    async def run():
        host, pages = client()
        host.replies[FETCH] = lambda _: types.CallToolResult(
            isError=True, content=[], structuredContent={"object": "error", "code": "object_not_found",
                                                        "message": "sensitive tenant error text"})
        with pytest.raises(ResearchSetupRequired, match="NOTION_PARENT_PAGE_ID") as failure:
            await pages.publish("Draft", "Report")
        assert "sensitive" not in str(failure.value)
        assert host.calls == [(FETCH, {"id": PARENT})]
    asyncio.run(run())
