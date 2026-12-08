"""Sign in to Notion's official hosted MCP with a public OAuth client and PKCE."""

from __future__ import annotations

import asyncio
import os
import secrets
import sqlite3
import sys
import time
import webbrowser
from collections.abc import Callable
from contextlib import asynccontextmanager, closing
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata, OAuthToken
from pydantic import BaseModel

from .errors import ResearchSetupRequired

NOTION_MCP = "https://mcp.notion.com/mcp"
_LOGIN_TIMEOUT = 600
_SIGN_IN = "Connect your Notion workspace by running `loopy notion login`, then retry your request."


class NotionAuthRequired(ResearchSetupRequired):
    pass


def _state_path() -> Path:
    if state := os.environ.get("XDG_STATE_HOME"):
        base = Path(state)
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".local" / "state"
    return base / "loopy" / "notion-oauth" / "credentials.sqlite3"


class _Credentials(BaseModel):
    client: OAuthClientInformationFull
    tokens: OAuthToken
    expires_at: float | None = None

    def fresh(self) -> bool:
        return self.expires_at is None or self.expires_at > time.time() + 30

    @classmethod
    def issued(cls, client: OAuthClientInformationFull, tokens: OAuthToken) -> _Credentials:
        expiry = None if tokens.expires_in is None else time.time() + tokens.expires_in
        return cls(client=client, tokens=tokens, expires_at=expiry)


def _database(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    db = sqlite3.connect(path, timeout=1, isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS oauth (id INTEGER PRIMARY KEY, credentials TEXT NOT NULL)")
    db.execute("PRAGMA busy_timeout=0")
    return db


def _read(db: sqlite3.Connection) -> _Credentials:
    row = db.execute("SELECT credentials FROM oauth WHERE id=1").fetchone()
    if row:
        try:
            return _Credentials.model_validate_json(row[0])
        except ValueError:
            pass
    raise NotionAuthRequired(_SIGN_IN)


def _save(db: sqlite3.Connection, credentials: _Credentials) -> None:
    db.execute("INSERT OR REPLACE INTO oauth VALUES (1, ?)", (credentials.model_dump_json(),))


@asynccontextmanager
async def _write_transaction(path: Path):
    # Several terminal/browser chats may need to rotate the same single-use refresh token.
    # Other processes can still read the last committed record during the exchange.
    with closing(_database(path)) as db:
        async with asyncio.timeout(45):
            while True:
                try:
                    db.execute("BEGIN IMMEDIATE")
                    break
                except sqlite3.OperationalError as error:
                    if error.sqlite_errorname not in {"SQLITE_BUSY", "SQLITE_LOCKED"}:
                        raise
                    await asyncio.sleep(0.05)
        try:
            yield db
            db.commit()
        finally:
            db.rollback()


class _Registration:
    """Keep a pending registration in memory until Notion issues its tokens."""

    def __init__(self, path: Path):
        self.path = path
        self.client: OAuthClientInformationFull | None = None
        self.tokens: OAuthToken | None = None

    async def get_tokens(self) -> OAuthToken | None:
        return self.tokens

    async def set_tokens(self, tokens: OAuthToken) -> None:
        if self.client is None:
            raise RuntimeError("Notion issued a token without registering Loopy.")
        async with _write_transaction(self.path) as db:
            _save(db, _Credentials.issued(self.client, tokens))
        self.tokens = tokens

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self.client

    async def set_client_info(self, client: OAuthClientInformationFull) -> None:
        self.client = client


class _SavedAuthorization(httpx.Auth):
    def __init__(self, path: Path):
        self.path = path

    async def _access_token(self, rejected: str | None = None) -> str:
        with closing(_database(self.path)) as db:
            record = _read(db)
        if record.fresh() and record.tokens.access_token != rejected:
            return record.tokens.access_token

        async with _write_transaction(self.path) as db:
            record = _read(db)
            if record.fresh() and record.tokens.access_token != rejected:
                return record.tokens.access_token
            if not record.tokens.refresh_token:
                raise NotionAuthRequired(_SIGN_IN)
            async with httpx.AsyncClient(timeout=15, follow_redirects=False) as http:
                # The public client registered with token_endpoint_auth_method=none.
                # Notion publishes this grant endpoint in its OAuth server metadata.
                response = await http.post("https://mcp.notion.com/token", data={
                    "grant_type": "refresh_token", "client_id": record.client.client_id,
                    "refresh_token": record.tokens.refresh_token, "resource": NOTION_MCP,
                })
            if response.status_code in (400, 401, 403):
                try:
                    detail = response.json()
                except ValueError:
                    detail = None
                if isinstance(detail, dict) and detail.get("error") == "invalid_grant":
                    # Do not submit a grant which Notion says has already been retired.
                    db.execute("DELETE FROM oauth WHERE id=1")
                    db.commit()
                raise NotionAuthRequired(_SIGN_IN)
            if not response.is_success:
                raise RuntimeError(f"Notion token refresh returned HTTP {response.status_code}. Retry in a moment.")
            try:
                tokens = OAuthToken.model_validate_json(response.content)
            except ValueError:
                raise RuntimeError("Notion returned an unreadable token response.") from None
            if not tokens.refresh_token:
                tokens.refresh_token = record.tokens.refresh_token
            _save(db, _Credentials.issued(record.client, tokens))
            return tokens.access_token

    async def async_auth_flow(self, request: httpx.Request):
        token = await self._access_token()
        request.headers["Authorization"] = f"Bearer {token}"
        response = yield request
        if response.status_code == 401:
            request.headers["Authorization"] = "Bearer " + await self._access_token(rejected=token)
            response = yield request
            if response.status_code == 401:
                raise NotionAuthRequired(_SIGN_IN)


@asynccontextmanager
async def _session(auth: httpx.Auth, timeout: int):
    async with httpx.AsyncClient(auth=auth, timeout=httpx.Timeout(45, connect=10),
                                 follow_redirects=False) as http:
        async with streamable_http_client(NOTION_MCP, http_client=http) as streams:
            async with ClientSession(*streams[:2], read_timeout_seconds=timedelta(seconds=timeout)) as session:
                await session.initialize()
                yield session


@asynccontextmanager
async def notion_session():
    """An authenticated MCP session. Ordinary chat never opens a browser for consent."""
    path = _state_path()
    if not path.exists():
        raise NotionAuthRequired(_SIGN_IN)
    auth = _SavedAuthorization(path)
    # Surface expired or invalid credentials before the transport wraps their errors.
    await auth._access_token()
    try:
        async with _session(auth, 45) as session:
            yield session
    except BaseExceptionGroup as group:
        # Transport task groups may also wrap an application error from the caller.
        error = group
        while isinstance(error, BaseExceptionGroup) and len(error.exceptions) == 1:
            error = error.exceptions[0]
        if error is group:
            raise
        raise error from None


class _Callback:
    def __init__(self, on_url: Callable[[str], None] | None, open_browser: bool):
        self.on_url = on_url
        self.open_browser = open_browser
        self.result = asyncio.get_running_loop().create_future()
        self.state = ""
        self.host = ""

    async def redirect(self, url: str) -> None:
        target = urlsplit(url)
        self.state = parse_qs(target.query)["state"][0]
        if self.on_url is not None:
            self.on_url(url)
        if self.open_browser:
            await asyncio.to_thread(webbrowser.open, url)

    async def wait(self) -> tuple[str, str]:
        return await asyncio.wait_for(self.result, timeout=_LOGIN_TIMEOUT)

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        status, message = "400 Bad Request", "Invalid Notion sign-in callback."
        try:
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5)
            first, *headers = raw.decode("iso-8859-1").split("\r\n")
            method, path, _ = first.split(" ", 2)
            hosts = [h.split(":", 1)[1].strip() for h in headers if h.lower().startswith("host:")]
            target = urlsplit(path)
            values = parse_qs(target.query)
            states = values.get("state", [])
            if (method == "GET" and target.path == "/callback" and hosts == [self.host] and self.state
                    and len(states) == 1 and secrets.compare_digest(states[0].encode(), self.state.encode())
                    and not self.result.done()):
                if values.get("error"):
                    self.result.set_exception(NotionAuthRequired("Notion sign-in was declined. " + _SIGN_IN))
                    status, message = "200 OK", "Sign-in canceled. You may close this tab."
                elif len(values.get("code", [])) == 1:
                    self.result.set_result((values["code"][0], states[0]))
                    status, message = "200 OK", "Notion authorization received. You may return to Loopy."
        except (ValueError, OSError, TimeoutError, asyncio.LimitOverrunError, asyncio.IncompleteReadError):
            pass
        try:
            writer.write(f"HTTP/1.1 {status}\r\nContent-Type: text/plain; charset=utf-8\r\n"
                         f"Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n"
                         f"Connection: close\r\n\r\n{message}".encode())
            await writer.drain()
        except OSError:
            pass
        finally:
            writer.close()


async def authorize_notion(*, on_url: Callable[[str], None] | None = None, open_browser: bool = True) -> None:
    """Open Notion's consent page and complete an OAuth authorization-code/PKCE exchange."""
    if not open_browser and on_url is None:
        raise ValueError("Provide on_url to display the Notion sign-in link when browser opening is disabled.")
    callback = _Callback(on_url, open_browser)
    server = await asyncio.start_server(callback.handle, "127.0.0.1", 0, limit=8192)
    async with server:
        callback.host = f"127.0.0.1:{server.sockets[0].getsockname()[1]}"
        metadata = OAuthClientMetadata(client_name="Loopy", redirect_uris=[f"http://{callback.host}/callback"],
                                       token_endpoint_auth_method="none")
        auth = OAuthClientProvider(NOTION_MCP, metadata, _Registration(_state_path()),
                                   callback.redirect, callback.wait, timeout=_LOGIN_TIMEOUT)
        try:
            async with asyncio.timeout(_LOGIN_TIMEOUT):
                async with _session(auth, _LOGIN_TIMEOUT) as session:
                    await session.list_tools()
        except TimeoutError:
            raise NotionAuthRequired("Notion sign-in timed out. " + _SIGN_IN) from None
        except Exception as error:
            if callback.result.done() and not callback.result.cancelled() and callback.result.exception():
                raise callback.result.exception() from None
            raise RuntimeError("Could not complete sign-in with the official Notion MCP server. "
                               "Run `loopy notion login` again.") from error
        finally:
            if not callback.result.done():
                callback.result.cancel()
