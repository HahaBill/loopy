"""The demo's stdio MCP server. Only this process receives the Notion token."""

from __future__ import annotations

import asyncio
import os
import re
import sys
from uuid import UUID, uuid4

import httpx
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


class MemoryPages:
    def __init__(self):
        self.pages: dict[str, dict] = {}

    async def publish(self, title: str, markdown: str) -> dict:
        title = checked_text(title, "Title", 240)
        markdown = checked_text(markdown, "Markdown", 24_000)
        page_id = str(uuid4())
        self.pages[page_id] = {"id": page_id, "title": title, "markdown": markdown}
        return {"id": page_id, "url": f"memory://notion/{page_id}"}

    async def read_page(self, page_id: str) -> dict:
        page_id = page_uuid(page_id)
        if page_id not in self.pages:
            raise ValueError("Readback is limited to pages created in this session.")
        return self.pages[page_id]


class NotionPages:
    def __init__(self, token: str, parent_id: str, *, transport=None):
        self.parent_id = page_uuid(parent_id)
        self.created: set[str] = set()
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

    async def publish(self, title: str, markdown: str) -> dict:
        title = checked_text(title, "Title", 240)
        markdown = checked_text(markdown, "Markdown", 24_000)
        body = {
            "parent": {"type": "page_id", "page_id": self.parent_id},
            "properties": {"title": {"type": "title", "title": [{"type": "text", "text": {"content": title}}]}},
            "markdown": markdown,
            "markdown_version": "v2",
        }
        async with self.client() as client:
            page = await self.request(client, "POST", "pages", json=body)
        page_id = page_uuid(page.get("id"))
        self.created.add(page_id)
        return {"id": page_id, "url": page.get("url") or f"https://www.notion.so/{page_id.replace('-', '')}"}

    async def read_page(self, page_id: str) -> dict:
        page_id = page_uuid(page_id)
        if page_id not in self.created:
            raise ValueError("Readback is limited to pages created in this session.")
        async with self.client() as client:
            page = await self.request(client, "GET", f"pages/{page_id}")
            if page_uuid(page.get("parent", {}).get("page_id")) != self.parent_id:
                raise ValueError("The page is outside the configured parent.")
            content = await self.request(client, "GET", f"pages/{page_id}/markdown",
                                         params={"markdown_version": "v2"})
        if content.get("truncated") or content.get("unknown_block_ids"):
            raise ValueError("Notion returned an incomplete page.")
        title = "".join(run.get("plain_text", "") for run in page["properties"]["title"]["title"])
        if not title or not isinstance(content.get("markdown"), str):
            raise ValueError("Notion did not return the saved title and Markdown.")
        return {"id": page_id, "title": title, "markdown": content["markdown"]}


def make_server(mode: str) -> FastMCP:
    server = FastMCP("Loopy research", log_level="WARNING")
    if mode == "live":
        pages = NotionPages(os.environ["NOTION_TOKEN"], os.environ["NOTION_PARENT_PAGE_ID"])
    else:
        pages = MemoryPages()
    if mode == "rehearsal":
        server.add_tool(recorded_search, name="search", description="Find documented sources in the rehearsal.")
    server.add_tool(pages.publish, name="publish", description="Publish one research brief under the demo parent.")
    server.add_tool(pages.read_page, name="read_page", description="Read back a page created in this session.")
    return server


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"rehearsal", "preview", "live"}:
        sys.exit("Expected rehearsal, preview or live.")
    make_server(sys.argv[1]).run(transport="stdio")
