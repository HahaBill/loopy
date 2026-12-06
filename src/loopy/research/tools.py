"""MCP clients used by both the teacher and the saved research workflow."""

from __future__ import annotations

import json
import os
import re
import sys
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from loopy.research.notion_mcp import check_search, checked_text, page_uuid

EXA_URL = "https://mcp.exa.ai/mcp"
TIMEOUT = timedelta(seconds=45)


class ResearchToolError(RuntimeError):
    """An external tool could not finish its part of the run."""


def _text(result, separator: str = "\n") -> str:
    return separator.join(item.text for item in result.content if item.type == "text")


async def _call(session: ClientSession, name: str, args: dict):
    try:
        result = await session.call_tool(name, args)
    except Exception:
        raise ResearchToolError(f"The MCP request for {name} did not complete.") from None
    if result.isError:
        message = _text(result) if name != "web_search_exa" else "Exa could not complete the search."
        raise ResearchToolError(message[:350] or f"The MCP tool {name} failed.")
    return result


def _object(result) -> dict:
    value = result.structuredContent
    if value is None:
        try:
            value = json.loads(_text(result))
        except ValueError:
            pass
    if not isinstance(value, dict):
        raise ResearchToolError("The MCP server returned an unreadable result.")
    return value


def _exa_sources(text: str, limit: int) -> list[dict]:
    # Exa separates records with a horizontal rule and blank lines. A Title:
    # line or horizontal rule by itself can also occur in a webpage excerpt.
    sources = []
    seen = set()
    for record in re.split(r"\n\n---\n\n(?=Title:)", text.strip().replace("\r\n", "\n")):
        if not record.startswith("Title:"):
            continue
        title, _, body = record.removeprefix("Title:").partition("\n")
        excerpt = re.search(r"(?im)^(?:Highlights?|Text|Summary|Snippet|Description|Content):[ \t]*", body)
        if not excerpt or not title.strip():
            continue
        url_line = re.search(r"(?m)^URL:[ \t]*(\S+)", body[:excerpt.start()])
        if not url_line:
            continue
        url = url_line.group(1).strip("<>")
        try:
            parts = urlsplit(url)
            if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username:
                continue
        except ValueError:
            continue
        snippet = " ".join(body[excerpt.end():].split())
        if not snippet or url in seen:
            continue
        sources.append({"title": title.strip()[:300], "url": url, "snippet": snippet[:1600]})
        seen.add(url)
        if len(sources) >= limit:
            break
    return sources


class ResearchTools:
    def __init__(self, notion: ClientSession, exa: ClientSession | None):
        self.notion = notion
        self.exa = exa

    async def search(self, query: str, limit: int = 3) -> list[dict]:
        query = check_search(query, limit)
        if self.exa is None:
            result = await _call(self.notion, "search", {"query": query, "limit": limit})
            return _object(result)["sources"]
        result = await _call(self.exa, "web_search_exa", {"query": query, "numResults": limit})
        sources = _exa_sources(_text(result, separator="\n\n---\n\n"), limit)
        if not sources:
            raise ResearchToolError("Exa returned no usable source excerpts. Try a more specific search.")
        return sources

    async def publish(self, title: str, markdown: str) -> dict:
        title = checked_text(title, "Title", 240)
        markdown = checked_text(markdown, "Markdown", 24_000)
        try:
            result = _object(await _call(self.notion, "publish", {"title": title, "markdown": markdown}))
            return {"id": page_uuid(result["id"]), "url": result["url"]}
        except (ResearchToolError, KeyError, ValueError) as error:
            raise ResearchToolError(
                f"{error} Check the destination before retrying because the page may already exist."
            ) from None

    async def read_page(self, page_id: str) -> dict:
        page_id = page_uuid(page_id)
        result = _object(await _call(self.notion, "read_page", {"page_id": page_id}))
        if result.get("id") != page_id or not all(isinstance(result.get(k), str) for k in ("title", "markdown")):
            raise ResearchToolError("Notion returned an incomplete page.")
        return {key: result[key] for key in ("id", "title", "markdown")}


async def _session(stack: AsyncExitStack, streams) -> ClientSession:
    session = await stack.enter_async_context(ClientSession(*streams[:2], read_timeout_seconds=TIMEOUT))
    await session.initialize()
    return session


@asynccontextmanager
async def connect_tools(mode: str):
    """Open the two MCP connections for one run, including its Notion readback."""
    if mode not in {"rehearsal", "preview", "live"}:
        raise ValueError("Choose rehearsal, preview or live.")
    child_env = {}
    if mode == "live":
        for key in ("NOTION_TOKEN", "NOTION_PARENT_PAGE_ID"):
            if not os.environ.get(key, "").strip():
                raise ResearchToolError(f"Set {key} before starting a live run.")
            child_env[key] = os.environ[key].strip()
        try:
            child_env["NOTION_PARENT_PAGE_ID"] = page_uuid(child_env["NOTION_PARENT_PAGE_ID"])
        except ValueError:
            raise ResearchToolError("NOTION_PARENT_PAGE_ID must be the demo parent page's UUID.") from None
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", str(Path(__file__).with_name("notion_mcp.py").resolve()), mode],
        env=child_env,
    )
    service = "local research MCP server"
    failure = None
    try:
        async with AsyncExitStack() as stack:
            # FastMCP can log error tracebacks. Return its bounded tool errors
            # through the client and keep the subprocess's stderr out of the UI.
            errlog = stack.enter_context(open(os.devnull, "w"))
            local = await _session(stack, await stack.enter_async_context(stdio_client(params, errlog=errlog)))
            exa = None
            if mode != "rehearsal":
                service = "Exa search MCP server"
                http = await stack.enter_async_context(httpx.AsyncClient(timeout=httpx.Timeout(35, connect=8)))
                streams = await stack.enter_async_context(streamable_http_client(EXA_URL, http_client=http))
                exa = await _session(stack, streams)
            # Transport task groups wrap exceptions from the caller on teardown.
            # Re-raise outside those groups so the original workflow error reaches the UI.
            try:
                yield ResearchTools(local, exa)
            except Exception as error:
                failure = error
    except Exception:
        if failure is None:
            failure = ResearchToolError(f"Could not communicate with the {service}.")
    if failure is not None:
        raise failure from None
