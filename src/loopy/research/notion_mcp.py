"""Temporary pages and example sources for offline rehearsal and hosted preview."""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from uuid import UUID, uuid4

from mcp.server.fastmcp import FastMCP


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


def make_server(mode: str, *, store_path: Path | None = None) -> FastMCP:
    if mode not in {"rehearsal", "preview"}:
        raise ValueError("Temporary pages support rehearsal and preview only.")
    server = FastMCP("Loopy temporary pages", log_level="WARNING")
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
    if len(sys.argv) not in {2, 3} or sys.argv[1] not in {"rehearsal", "preview"}:
        sys.exit("Expected rehearsal or preview.")
    make_server(sys.argv[1], store_path=Path(sys.argv[2]) if len(sys.argv) == 3 else None).run(transport="stdio")
