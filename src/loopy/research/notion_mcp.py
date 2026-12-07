"""The demo's stdio MCP server. Only this process receives the Notion token."""

from __future__ import annotations

import asyncio
import os
import re
import sqlite3
import sys
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from mcp.server.fastmcp import FastMCP

from loopy.research.page_format import leading_heading, page_structure


# Rehearsal uses these fixed summaries of the linked documentation.
SOURCES = (
    {
        "title": "Connect Notion to your AI assistant with MCP",
        "url": "https://developers.notion.com/guides/mcp/get-started-with-mcp",
        "snippet": "Add https://mcp.notion.com/mcp to a compatible assistant. Authorize the "
                   "connection to your workspace so the assistant can use Notion tools.",
    },
    {
        "title": "Understanding MCP clients",
        "url": "https://modelcontextprotocol.io/docs/learn/client-concepts",
        "snippet": "An MCP host creates a client for each connected server. The client can "
                   "discover the server's tools and invoke them on behalf of the assistant.",
    },
    {
        "title": "Supported tools in Notion MCP",
        "url": "https://developers.notion.com/guides/mcp/mcp-supported-tools",
        "snippet": "An assistant can search for Notion pages, fetch their content and create "
                   "or update pages by calling the appropriate Notion MCP tools.",
    },
    {
        "title": "Build an MCP client for Notion",
        "url": "https://developers.notion.com/guides/mcp/build-mcp-client",
        "snippet": "Notion documents OAuth discovery, PKCE authorization, session setup, "
                   "tool discovery and token refresh for clients connecting to its MCP server.",
    },
    {
        "title": "Working with markdown content",
        "url": "https://developers.notion.com/guides/data-apis/working-with-markdown-content",
        "snippet": "The Notion API can create a page with markdown and retrieve its saved "
                   "content as markdown by page ID.",
    },
)


def checked_text(value: str, label: str, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"{label} must contain 1 to {maximum} characters.")
    return value.strip()


def checked_markdown(value: str) -> str:
    # Indentation and trailing spaces can be significant in supplied Markdown.
    if value != "":  # An explicitly requested title-only page has no body.
        checked_text(value, "Markdown", 24_000)
    return value


def check_search(query: str, limit: int) -> str:
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Search limit must be an integer from 1 to 10.")
    return checked_text(query, "Search query", 600)


def recorded_search(query: str, limit: int) -> dict:
    query = check_search(query, limit)
    words = set(re.findall(r"[a-z0-9]+", query.lower())) - {
        "a", "an", "and", "can", "do", "does", "for", "how", "in", "is", "of", "the", "to", "with",
    }

    def matches(source: dict) -> int:
        title = set(re.findall(r"[a-z0-9]+", source["title"].lower()))
        snippet = set(re.findall(r"[a-z0-9]+", source["snippet"].lower()))
        return 2 * len(words & title) + len(words & snippet)

    ranked = sorted(SOURCES, key=matches, reverse=True)
    return {"sources": [source for source in ranked if matches(source)][:limit]}


def page_uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (TypeError, AttributeError, ValueError):
        raise ValueError("The Notion page ID must be a UUID.") from None


def title_query(query: str) -> str:
    if not isinstance(query, str) or len(query) > 240:
        raise ValueError("Page title search accepts up to 240 characters.")
    return query.strip().casefold()


def page_url(page_id: str) -> str:
    return f"https://www.notion.so/{page_id.replace('-', '')}"


class MemoryPages:
    """One simulated parent. A chat can reopen its private database on each turn."""

    def __init__(self, store_path: Path | None = None):
        self.db = sqlite3.connect(store_path if store_path is not None else ":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS pages (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, markdown TEXT NOT NULL,
            in_trash INTEGER NOT NULL DEFAULT 0
        )""")

    def _row(self, page_id: str, *, trashed: bool = False) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM pages WHERE id = ? AND in_trash = ?",
                              (page_uuid(page_id), trashed)).fetchone()
        if row is None:
            raise ValueError("No matching page in this session's simulated parent.")
        return row

    @staticmethod
    def _summary(row: sqlite3.Row) -> dict:
        return {"id": row["id"], "title": row["title"], "url": f"memory://notion/{row['id']}"}

    async def find_pages(self, query: str) -> list[dict]:
        query = title_query(query)
        rows = self.db.execute("SELECT id, title FROM pages WHERE in_trash = 0 ORDER BY rowid")
        return [self._summary(row) for row in rows if query in row["title"].casefold()]

    async def publish(self, title: str, markdown: str) -> dict:
        title = checked_text(title, "Title", 240)
        markdown = checked_markdown(markdown)
        page_id = str(uuid4())
        with self.db:
            self.db.execute("INSERT INTO pages(id, title, markdown) VALUES (?, ?, ?)",
                            (page_id, title, markdown))
        return {"id": page_id, "url": f"memory://notion/{page_id}"}

    async def read_page(self, page_id: str) -> dict:
        row = self._row(page_id)
        return {key: row[key] for key in ("id", "title", "markdown")}

    async def append_page(self, page_id: str, text: str) -> dict:
        page_id = page_uuid(page_id)
        text = checked_text(text, "Paragraph", 2000)
        # Escape inline Markdown and leading block markers when representing a text block.
        paragraph = re.sub(r"([\\`*_\[\]<>~|])", r"\\\1", text.replace("&", "&amp;"))
        paragraph = re.sub(r"^([#=+\-])", r"\\\1", paragraph)
        paragraph = re.sub(r"^(\d+)([.)])(?=\s)", r"\1\\\2", paragraph)
        suffix = "\n\n" + paragraph.replace("\n", "<br>")
        with self.db:
            self.db.execute("UPDATE pages SET markdown = markdown || ? WHERE id = ? AND in_trash = 0",
                            (suffix, page_id))
            row = self._row(page_id)
            if not row["markdown"].endswith(suffix):
                raise ValueError("Could not verify the saved paragraph.")
        return {**self._summary(row), "text": text}

    async def archive_page(self, page_id: str) -> dict:
        page_id = page_uuid(page_id)
        with self.db:
            changed = self.db.execute("UPDATE pages SET in_trash = 1 WHERE id = ? AND in_trash = 0", (page_id,))
            if not changed.rowcount:
                raise ValueError("No matching active page in this session's simulated parent.")
            row = self._row(page_id, trashed=True)
        return {**self._summary(row), "in_trash": True}


class NotionPages:
    def __init__(self, token: str, parent_id: str, *, transport=None):
        self.parent_id = page_uuid(parent_id)
        self.transport = transport
        self.headers = {"Authorization": f"Bearer {token}", "Notion-Version": "2026-12-01"}

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url="https://api.notion.com/v1/", headers=self.headers, transport=self.transport,
            timeout=httpx.Timeout(14, connect=5), follow_redirects=False, trust_env=False,
        )

    async def request(self, client: httpx.AsyncClient, method: str, path: str, **kwargs) -> dict:
        for attempt in range(2):
            try:
                response = await client.request(method, path, **kwargs)
            except httpx.TransportError:
                if method == "GET" and attempt == 0:
                    continue
                raise ValueError("Notion could not be reached.") from None
            if response.is_success:
                try:
                    result = response.json()
                except ValueError:
                    break
                if isinstance(result, dict):
                    return result
                break
            if method == "GET" and attempt == 0 and response.status_code in {429, 502, 503, 504}:
                delay = response.headers.get("Retry-After", "0")
                if delay.isdigit() and int(delay) <= 2:
                    await asyncio.sleep(int(delay))
                    continue
            hint = {
                401: "Check NOTION_TOKEN.",
                403: "Check the integration's content and property permissions.",
                404: "Check the page ID and share the parent page with the integration.",
                429: "Wait for Notion's request limit to reset.",
            }.get(response.status_code, "Check the page in Notion.")
            raise ValueError(f"Notion returned HTTP {response.status_code}. {hint}")
        raise ValueError("Notion returned an unreadable response.")

    async def _children(self, client: httpx.AsyncClient, block_id: str):
        params = {"page_size": 100}
        seen_cursors = set()
        while True:
            batch = await self.request(client, "GET", f"blocks/{block_id}/children", params=params)
            if not isinstance(batch.get("results"), list) or not isinstance(batch.get("has_more"), bool):
                raise ValueError("Notion returned an incomplete list of blocks.")
            for block in batch["results"]:
                if not isinstance(block, dict):
                    raise ValueError("Notion returned an unreadable block.")
                yield block
            if not batch["has_more"]:
                return
            cursor = batch.get("next_cursor")
            if not isinstance(cursor, str) or not cursor or cursor in seen_cursors:
                raise ValueError("Notion returned an invalid pagination cursor.")
            params["start_cursor"] = cursor
            seen_cursors.add(cursor)

    async def _child_pages(self, client: httpx.AsyncClient):
        # The parent listing includes recent changes before workspace search is indexed.
        async for block in self._children(client, self.parent_id):
            if block.get("type") == "child_page" and not block.get("in_trash"):
                page_id = page_uuid(block.get("id"))
                title = block["child_page"]["title"]
                if not isinstance(title, str) or page_id == self.parent_id:
                    raise ValueError("Notion returned an invalid child page.")
                yield {"id": page_id, "title": title or "Untitled", "url": page_url(page_id)}

    async def find_pages(self, query: str) -> list[dict]:
        query = title_query(query)
        async with self.client() as client:
            matches = {}
            async for page in self._child_pages(client):
                if query in page["title"].casefold():
                    matches[page["id"]] = page
            return list(matches.values())

    async def _metadata(self, client: httpx.AsyncClient, page_id: str) -> dict:
        page = await self.request(client, "GET", f"pages/{page_id}")
        parent = page.get("parent") or {}
        if (page.get("object") != "page" or page_uuid(page.get("id")) != page_id
                or not isinstance(parent, dict) or parent.get("type") != "page_id"
                or page_uuid(parent.get("page_id")) != self.parent_id):
            raise ValueError("The page is outside the configured parent.")
        try:
            title = "".join(run["plain_text"] for run in page["properties"]["title"]["title"])
        except (KeyError, TypeError):
            raise ValueError("Notion did not return the saved page title.") from None
        if type(page.get("in_trash")) is not bool:
            raise ValueError("Notion did not return the page's trash status.")
        return {"id": page_id, "title": title or "Untitled", "url": page.get("url") or page_url(page_id),
                "in_trash": page["in_trash"]}

    async def _active_page(self, client: httpx.AsyncClient, page_id: str) -> dict:
        # Prove membership before even fetching metadata for a caller-supplied ID.
        async for child in self._child_pages(client):
            if child["id"] == page_id:
                page = await self._metadata(client, page_id)
                if not page.pop("in_trash"):
                    return page
                break
        raise ValueError("No active page with that ID directly under the configured parent.")

    async def publish(self, title: str, markdown: str) -> dict:
        title = checked_text(title, "Title", 240)
        markdown = checked_markdown(markdown)
        body = {
            "parent": {"type": "page_id", "page_id": self.parent_id},
            "properties": {"title": {"type": "title", "title": [{"type": "text", "text": {"content": title}}]}},
        }
        if markdown:
            body.update(markdown=markdown, markdown_version="v2")
        async with self.client() as client:
            page = await self.request(client, "POST", "pages", json=body)
            page_id = page_uuid(page.get("id"))
            url = page.get("url") or page_url(page_id)
            heading = leading_heading(markdown)
            if heading:
                try:
                    await self._preserve_heading(client, page_id, *heading)
                except ValueError as error:
                    raise ValueError(f"Created {url}. Could not confirm the first heading. {error}") from None
        return {"id": page_id, "url": url}

    async def _preserve_heading(self, client: httpx.AsyncClient, page_id: str, heading: str, remainder: str) -> None:
        # Notion can consume an opening H1 as a title. Only insert it when the
        # complete saved body matches exactly what would remain without it.
        saved = await self._markdown(client, page_id)
        if page_structure(saved) != page_structure(remainder):
            return
        try:
            await self.request(client, "PATCH", f"pages/{page_id}/markdown", json={
                "type": "insert_content", "markdown_version": "v2",
                "insert_content": {"content": heading, "position": {"type": "start"}},
            })
        except ValueError:
            # A lost acknowledgement can still leave a saved heading. Read
            # the result once before reporting uncertainty, without replaying it.
            saved = await self._markdown(client, page_id)
            if page_structure(saved) != page_structure(heading + "\n" + remainder):
                raise

    async def _markdown(self, client: httpx.AsyncClient, page_id: str) -> str:
        content = await self.request(client, "GET", f"pages/{page_id}/markdown",
                                     params={"markdown_version": "v2"})
        if content.get("object") != "page_markdown" or page_uuid(content.get("id")) != page_id:
            raise ValueError("Notion did not return Markdown for the requested page.")
        if content.get("truncated") or content.get("unknown_block_ids"):
            raise ValueError("Notion returned an incomplete page.")
        if not isinstance(content.get("markdown"), str):
            raise ValueError("Notion did not return the saved Markdown.")
        return content["markdown"]

    async def read_page(self, page_id: str) -> dict:
        page_id = page_uuid(page_id)
        async with self.client() as client:
            page = await self._active_page(client, page_id)
            markdown = await self._markdown(client, page_id)
        return {"id": page_id, "title": page["title"], "markdown": markdown}

    async def append_page(self, page_id: str, text: str) -> dict:
        page_id = page_uuid(page_id)
        text = checked_text(text, "Paragraph", 2000)
        rich_text = [{"type": "text", "text": {"content": text}}]
        children = [{"object": "block", "type": "paragraph", "paragraph": {"rich_text": rich_text}}]
        async with self.client() as client:
            page = await self._active_page(client, page_id)
            try:
                written = await self.request(client, "PATCH", f"blocks/{page_id}/children", json={"children": children})
                block_id = page_uuid(written["results"][0]["id"])
                # Match the new block's ID, so identical text saved earlier cannot confirm this write.
                async for block in self._children(client, page_id):
                    if block.get("id") != block_id or block.get("type") != "paragraph" or block.get("in_trash"):
                        continue
                    saved = "".join(run["plain_text"] for run in block["paragraph"]["rich_text"])
                    if saved == text:
                        return {**page, "text": saved}
                    break
                raise ValueError("The new block did not contain the submitted paragraph.")
            except (ValueError, IndexError, KeyError, TypeError) as error:
                raise ValueError(f"Could not confirm the append. Check the page before retrying. {error}") from None

    async def archive_page(self, page_id: str) -> dict:
        page_id = page_uuid(page_id)
        async with self.client() as client:
            await self._active_page(client, page_id)
            write_error = None
            try:
                await self.request(client, "PATCH", f"pages/{page_id}", json={"in_trash": True})
            except ValueError as error:
                # A lost response can still be resolved by observing this page's trash state.
                write_error = error
            try:
                page = await self._metadata(client, page_id)
                if not page["in_trash"]:
                    raise write_error or ValueError("Notion still reports the page as active.")
                return page
            except ValueError as error:
                raise ValueError(f"Could not confirm the archive. Check the page before retrying. {error}") from None


def make_server(mode: str, *, store_path: Path | None = None) -> FastMCP:
    server = FastMCP("Loopy research", log_level="WARNING")
    if mode == "live":
        pages = NotionPages(os.environ["NOTION_TOKEN"], os.environ["NOTION_PARENT_PAGE_ID"])
    else:
        pages = MemoryPages(store_path)
    if mode == "rehearsal":
        server.add_tool(recorded_search, name="search", description="Find documented sources in the rehearsal.")
    server.add_tool(pages.publish, name="publish", description="Create one Markdown page under the configured parent.")
    server.add_tool(pages.find_pages, name="find_pages", description="Find active child pages by title under the configured parent.")
    server.add_tool(pages.read_page, name="read_page", description="Read the saved title and Markdown of a child page.")
    server.add_tool(pages.append_page, name="append_page", description="Append and verify one plain-text paragraph on a child page.")
    server.add_tool(pages.archive_page, name="archive_page", description="Move a child page to the trash and verify its status.")
    return server


if __name__ == "__main__":
    if len(sys.argv) not in {2, 3} or sys.argv[1] not in {"rehearsal", "preview", "live"}:
        sys.exit("Expected rehearsal, preview or live.")
    make_server(sys.argv[1], store_path=Path(sys.argv[2]) if len(sys.argv) == 3 else None).run(transport="stdio")
