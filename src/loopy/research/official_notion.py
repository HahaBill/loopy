"""Loopy's page operations on the official, user-authorized Notion MCP server."""

from __future__ import annotations

import asyncio
import html
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
from markdown_it import MarkdownIt
from mcp import ClientSession

from .notion_mcp import checked_markdown, checked_text, page_url, page_uuid, title_query
from .page_authoring import _check_workspace_blocks
from .page_format import leading_heading, page_structure
from .tools import ExaWebSearch, ResearchSetupRequired, ResearchToolError

FETCH = "notion-fetch"
SEARCH = "notion-search"
CREATE = "notion-create-pages"
UPDATE = "notion-update-page"
DELETE = "notion-delete-pages"
POLL = "notion-get-async-task"


def _id(value: object) -> str:
    """Accept a UUID or an actual Notion page URL, including fetch's {{URL}} notation."""
    if not isinstance(value, str):
        raise ResearchToolError("Notion returned an invalid page identifier.")
    if value.startswith("{{") and value.endswith("}}"):
        value = value[2:-2]
    try:
        if "://" in value:
            url = urlsplit(value)
            if url.scheme != "https" or url.netloc not in {"www.notion.so", "notion.so", "app.notion.com"}:
                raise ValueError
            last = url.path.rstrip("/").rsplit("/", 1)[-1]
            # Share links may include a title slug followed by the undashed UUID.
            if re.search(r"-[a-fA-F0-9]{32}$", last):
                last = last.rsplit("-", 1)[1]
            value = last
        return page_uuid(value)
    except ValueError:
        raise ResearchToolError("Notion returned an invalid page identifier.") from None


def _identity(row: dict) -> str:
    values = [_id(row[key]) for key in ("id", "url", "page_id") if key in row]
    if not values or len(set(values)) != 1:
        raise ResearchToolError("Notion returned inconsistent page identifiers.")
    return values[0]


@dataclass
class _Page:
    id: str
    title: str
    markdown: str
    parent: str | None
    path: str | None

    def summary(self) -> dict:
        return {"id": self.id, "title": self.title, "url": page_url(self.id)}

    def is_child_of(self, parent: _Page) -> bool:
        # Current hosted fetch omits ancestor IDs and returns a display path.
        # Callers also require an actual child-page block in the parent's export.
        if self.parent is not None:
            return self.parent == parent.id
        if not self.path:
            return False
        expected_path = f"{parent.path} / {parent.title}" if parent.path else parent.title
        return self.path == expected_path


def _parse_page(row: dict, expected: str) -> _Page:
    # Parse only the server's envelope as metadata. The content is arbitrary
    # Markdown: it can itself include tag examples and closing delimiters.
    metadata = row.get("metadata")
    if (not isinstance(metadata, dict) or metadata.get("type") != "page" or _identity(row) != expected
            or not isinstance(row.get("title"), str) or not isinstance(row.get("text"), str)
            or row.get("in_trash") or metadata.get("in_trash") or row.get("truncated")
            or row.get("unknown_block_ids") or row.get("unknown_block_count")):
        raise ResearchToolError("Notion returned an incomplete page.")
    text = row["text"]
    opening = re.match(r'(?:[^\n<]*\n)?<page\s+url="([^"]+)"[^\n]*>\r?\n', text)
    if not opening or _id(opening[1]) != expected:
        raise ResearchToolError("Notion returned an unreadable page envelope.")
    envelope = text[opening.end():]
    parent = None
    # The first ancestor is the direct parent; a matching ancestor-N is insufficient.
    direct = re.match(r'<ancestor-path>\s*<parent-page\s+url="([^"]+)"', envelope)
    if direct:
        parent = _id(direct[1])
    head, marker, contents = envelope.partition("\n<content>")
    if marker:
        body = re.fullmatch(r"(?:\r?\n(.*?))?\r?\n?</content>\s*</page>\s*", contents, re.DOTALL)
        if not body:
            raise ResearchToolError("Notion returned incomplete page content.")
        markdown = _unwrap_links(body[1] or "")
    elif re.search(r'(?:^|\n)(?:<(?:blank-page|content)\s*/>|<blank-page>[^<]*</blank-page>)\s*</page>\s*$', head):
        markdown = ""
    else:
        raise ResearchToolError("Notion did not return the saved page content.")
    path = row.get("path")
    return _Page(expected, row["title"] or "Untitled", markdown, parent, path if isinstance(path, str) else None)


def _unwrap_links(markdown: str) -> str:
    """Older fetch envelopes also use {{URL}} around Markdown destinations."""
    if "]({{" not in markdown:
        return markdown
    pattern = re.compile(r"(?<=\]\()\{\{(https?://[^\s{}]+)\}\}(?=[ \t)])")
    matches = list(pattern.finditer(markdown))
    # Mark each candidate in a disposable parse. Only unwrap actual links and
    # images, even if the same example appears in fenced code, inline code or prose.
    prefix = "https://loopy.invalid/notion-mcp-link/"
    while prefix in markdown:
        prefix += "_"
    positions = iter(range(len(matches)))
    probe = pattern.sub(lambda _: f"{prefix}{next(positions)}", markdown)
    tokens = MarkdownIt("commonmark", {"html": True}).enable("table").parse(probe)
    urls = {child.attrGet(key) for token in tokens for child in token.children or []
            for key in ("href", "src") if child.type in {"link_open", "image"}}
    positions = iter(range(len(matches)))
    return pattern.sub(lambda m: m[1] if f"{prefix}{next(positions)}" in urls else m[0], markdown)


def _children(markdown: str) -> dict[str, str]:
    # A fenced example of a <page> tag is text, never a page selection.
    code_lines = set()
    for block in MarkdownIt("commonmark", {"html": True}).parse(markdown):
        if block.type in {"code_block", "fence"}:
            code_lines.update(range(*block.map))
    children = {}
    lines = "\n".join("" if i in code_lines else line for i, line in enumerate(markdown.splitlines()))
    pattern = r'^<page[ \t]+url="([^"\n]+)"(?:[ \t]+[^>\n]*)?>[ \t]*\n?([^<\n]*)\n?</page>[ \t]*$'
    for tag in re.finditer(pattern, lines, re.MULTILINE):
        children[_id(tag[1])] = html.unescape(tag[2].strip())
    return children


def _plain_text(text: str) -> str:
    """Escape inline and block markup; preserve line breaks within a paragraph."""
    lines = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = re.sub(r"([\\`*_\[\]<>~|$!])", r"\\\1", line.replace("&", "&amp;"))
        line = re.sub(r"^([#=+\-])", r"\\\1", line)
        line = re.sub(r"^(\d+)([.)])(?=\s)", r"\1\\\2", line)
        lines.append(line)
    return "\\\n".join(lines)


def _trash_receipt(row: dict, page_id: str) -> bool:
    """Recognize success for the exact, single requested target."""
    if row.get("errors") or row.get("warnings") or row.get("success") is False:
        return False
    for key in ("deleted_page_ids", "trashed_page_ids", "deleted_pages", "trashed_pages", "deleted", "trashed"):
        targets = row.get(key)
        if isinstance(targets, list) and len(targets) == 1:
            item = targets[0]
            return (_identity(item) if isinstance(item, dict) else _id(item)) == page_id
    if row.get("in_trash") is True:
        return _identity(row) == page_id
    for key in ("pages", "results"):
        targets = row.get(key)
        if isinstance(targets, list) and len(targets) == 1 and isinstance(targets[0], dict):
            item = targets[0]
            # The hosted delete tool returns the targets and one shared Trash receipt.
            note = row.get("note")
            trashed = (item.get("in_trash") is True or item.get("status") in ("deleted", "trashed") or
                       (key == "results" and isinstance(note, str) and note.startswith("These items are in Trash.")))
            return trashed and _identity(item) == page_id
    return False


class OfficialNotionPages(ExaWebSearch):
    def __init__(self, get_session: Callable[[], Awaitable[ClientSession]], parent_id: str):
        self.get_session = get_session
        self.parent_id = page_uuid(parent_id)
        self._tools: dict | None = None

    async def _prepare(self, name: str, args: dict, **optional) -> tuple[ClientSession, dict]:
        session = await self.get_session()
        if self._tools is None:
            discovered = {}
            cursor = None
            seen = set()
            while True:
                try:
                    batch = await session.list_tools(cursor=cursor)
                    discovered.update((tool.name, tool.inputSchema) for tool in batch.tools)
                except Exception:
                    raise ResearchSetupRequired("Could not discover this connection's Notion MCP tools.") from None
                cursor = batch.nextCursor
                if cursor is None:
                    break
                if not isinstance(cursor, str) or not cursor or cursor in seen:
                    raise ResearchToolError("Notion returned an invalid tool-list cursor.")
                seen.add(cursor)
            self._tools = discovered
        schema = self._tools.get(name)
        if not isinstance(schema, dict):
            raise ResearchSetupRequired(f"The connected Notion MCP server does not expose {name}.")
        fields = schema.get("properties")
        try:
            args = {**args, **{k: v for k, v in optional.items() if k in fields}}
            valid = args.keys() <= fields.keys() and Draft202012Validator(schema).is_valid(args)
        except Exception:
            valid = False
        if not valid:
            raise ResearchSetupRequired(f"The connected Notion MCP server does not support the required {name} inputs.")
        return session, args

    async def _call(self, name: str, args: dict, **optional) -> dict:
        session, args = await self._prepare(name, args, **optional)
        try:
            reply = await session.call_tool(name, args)
            row = reply.structuredContent
            if row is None:
                # Search may append an informational text block after its JSON payload.
                first = next((v.text for v in reply.content if v.type == "text"), "")
                row = json.loads(first)
        except Exception:
            raise ResearchToolError(f"Notion did not confirm the {name} request.") from None
        if isinstance(row, dict):
            if not reply.isError and row.get("object") != "error" and not row.get("error"):
                return row
            if (name == FETCH and args["id"] == self.parent_id
                    and row.get("code") in ("object_not_found", "restricted_resource")):
                raise ResearchSetupRequired("This connection cannot open the configured Notion parent. "
                                            "Check NOTION_PARENT_PAGE_ID and your access to that page.")
        raise ResearchToolError(f"Notion did not confirm the {name} request.")

    async def _write(self, name: str, args: dict) -> dict:
        row = await self._call(name, args, allow_async=False)
        if row.get("object") != "async_task":
            return row
        task_id = row.get("id")
        if not isinstance(task_id, str) or not task_id:
            raise ResearchToolError("Notion returned an unreadable write task.")
        try:
            async with asyncio.timeout(90):
                while row.get("status") in ("queued", "running", "retrying"):
                    delay = row.get("poll_after_seconds", 1)
                    if type(delay) not in {int, float} or delay < 0:
                        break
                    await asyncio.sleep(max(delay, 0.1))
                    row = await self._call(POLL, {"task_id": task_id})
                    if row.get("id") != task_id:
                        break
                else:
                    if row.get("status") == "succeeded" and isinstance(row.get("result"), dict):
                        return row["result"]
        except (TimeoutError, ResearchToolError):
            pass
        raise ResearchToolError("Could not confirm the Notion write task. Check the page before retrying.")

    async def _fetch(self, page_id: str) -> _Page:
        return _parse_page(await self._call(FETCH, {"id": page_id}), page_id)

    async def _children(self) -> dict[str, str]:
        return _children((await self._fetch(self.parent_id)).markdown)

    async def _active(self, page_id: str) -> _Page:
        parent = await self._fetch(self.parent_id)
        if page_id != self.parent_id and page_id in _children(parent.markdown):
            page = await self._fetch(page_id)
            if page.is_child_of(parent):
                return page
        raise ResearchToolError("No active page with that ID directly under the configured Notion parent.")

    async def read_page(self, page_id: str) -> dict:
        page = await self._active(page_uuid(page_id))
        return {"id": page.id, "title": page.title, "markdown": page.markdown}

    async def find_pages(self, query: str) -> list[dict]:
        needle = title_query(query)
        parent = await self._fetch(self.parent_id)
        children = _children(parent.markdown)
        candidates = {pid for pid, title in children.items() if needle in title.casefold()}
        if needle:
            # Search indexes may lag or cap at 50. Reconcile with the actual
            # parent's child blocks so new pages and duplicate titles survive.
            args = {"query": query.strip(), "page_url": page_url(self.parent_id)}
            row = await self._call(SEARCH, args, page_size=50, query_type="internal", filters={})
            if not isinstance(row.get("results"), list):
                raise ResearchToolError("Notion returned an incomplete search result.")
            for result in row["results"]:
                if not isinstance(result, dict):
                    raise ResearchToolError("Notion returned an invalid search result.")
                if result.get("type", "page") == "page":
                    candidates.add(_identity(result))
        found = []
        for pid in children:
            if pid in candidates and pid != self.parent_id:
                page = await self._fetch(pid)
                if page.is_child_of(parent) and needle in page.title.casefold():
                    found.append(page.summary())
        return found

    async def publish(self, title: str, markdown: str) -> dict:
        title = checked_text(title, "Title", 240)
        markdown = _check_workspace_blocks(checked_markdown(markdown))
        await self._fetch(self.parent_id)  # Check the destination and read capability before creating anything.
        page = {"properties": {"title": _plain_text(title)}, "content": markdown}
        result = await self._write(CREATE, {"parent": {"page_id": self.parent_id}, "pages": [page]})
        pages = result.get("pages")
        if not isinstance(pages, list) or len(pages) != 1 or not isinstance(pages[0], dict):
            raise ResearchToolError("Could not identify the created page. Check the destination before retrying.")
        pid = _identity(pages[0])
        if pid == self.parent_id:
            raise ResearchToolError("Notion returned the parent as the new page. Check the destination before retrying.")
        url = page_url(pid)
        heading = leading_heading(markdown)
        if heading:
            # Some versions consume an opening H1 as the title. Repair only a
            # confirmed omission, using a single non-replacing insertion.
            try:
                saved = await self._active(pid)
                if saved.title == title and page_structure(saved.markdown) == page_structure(heading[1]):
                    await self._insert(pid, heading[0], position={"type": "start"})
            except ResearchToolError:
                raise ResearchToolError(f"Created {url}. Could not confirm the first heading. Inspect the page.") from None
        return {"id": pid, "url": url}

    async def _insert(self, page_id: str, content: str, **position) -> None:
        row = await self._write(UPDATE, {"page_id": page_id, "command": "insert_content",
                                         "content": content, **position})
        if _identity(row) != page_id:
            raise ResearchToolError("Notion acknowledged an update to a different page.")

    async def append_page(self, page_id: str, text: str) -> dict:
        text = checked_text(text, "Paragraph", 2000)
        previous = await self._active(page_uuid(page_id))
        paragraph = _plain_text(text)
        try:
            await self._insert(previous.id, paragraph)
        except ResearchSetupRequired:
            raise
        except ResearchToolError:
            # A missing acknowledgement can be reconciled by a read, never by replaying the insert.
            pass
        try:
            saved = await self._active(previous.id)
            if page_structure(saved.markdown) == page_structure(previous.markdown + "\n\n" + paragraph):
                return {**saved.summary(), "text": text}
        except ResearchToolError:
            pass
        raise ResearchToolError(f"Could not verify the appended paragraph. Inspect {page_url(previous.id)} before retrying.")

    async def archive_page(self, page_id: str) -> dict:
        page = await self._active(page_uuid(page_id))
        try:
            row = await self._call(DELETE, {"page_ids": [page.id], "user_confirmed": True})
        except ResearchSetupRequired:
            raise
        except ResearchToolError:
            row = {}
        try:
            if page.id not in await self._children():
                if _trash_receipt(row, page.id):
                    return {**page.summary(), "in_trash": True}
                # A lost or unknown receipt cannot be inferred from disappearance
                # alone: a concurrent move or permission change looks identical.
                status = await self._call(FETCH, {"id": page.id})
                meta = status.get("metadata")
                if (isinstance(meta, dict) and meta.get("type") == "page" and _identity(status) == page.id
                        and (meta.get("in_trash") is True or status.get("in_trash") is True)):
                    return {**page.summary(), "in_trash": True}
        except ResearchToolError:
            pass
        raise ResearchToolError(f"Could not verify the archive. Inspect {page_url(page.id)} before retrying.")
