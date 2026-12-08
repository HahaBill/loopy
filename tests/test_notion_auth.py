import asyncio
import base64
import hashlib
import json
import os
from contextlib import asynccontextmanager, closing
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

pytest.importorskip("mcp")
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from loopy.research import notion_auth as auth


def test_login_command_reports_success_after_authorization(monkeypatch, capsys):
    from loopy.cli import main

    async def authorize(*, on_url):
        on_url("https://mcp.notion.com/authorize")

    monkeypatch.setattr(auth, "authorize_notion", authorize)
    assert main(["notion", "login"]) == 0
    output = capsys.readouterr().out
    assert "https://mcp.notion.com/authorize" in output
    assert "Connected to Notion" in output


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    return auth._state_path()


def _credentials(path, *, expired=False):
    client = OAuthClientInformationFull(client_id="loopy-test", redirect_uris=["http://127.0.0.1/callback"],
                                       token_endpoint_auth_method="none")
    tokens = OAuthToken(access_token="old-access", refresh_token="old-refresh", expires_in=0 if expired else 1000)
    with closing(auth._database(path)) as db:
        auth._save(db, auth._Credentials.issued(client, tokens))


def test_chat_without_authorization_explains_setup_without_contacting_notion(store, monkeypatch):
    def unexpected(*args):
        pytest.fail("attempted a network connection or interactive login")
    monkeypatch.setattr(auth, "_session", unexpected)
    monkeypatch.setattr(auth.webbrowser, "open", unexpected)

    async def run():
        with pytest.raises(auth.NotionAuthRequired, match="loopy notion login"):
            async with auth.notion_session():
                pytest.fail("unexpected session")

    _run(run())
    assert not store.exists()


def test_oauth_pkce_registration_callback_and_persistence(store, monkeypatch):
    issuer = "https://mcp.notion.com"
    state = {}
    urls = []

    def endpoint(request):
        path = request.url.path
        if path == "/mcp":
            if request.headers.get("Authorization") == "Bearer test-access":
                return httpx.Response(200, json={})
            return httpx.Response(401, headers={"WWW-Authenticate":
                f'Bearer resource_metadata="{issuer}/.well-known/oauth-protected-resource/mcp"'})
        if path.startswith("/.well-known/oauth-protected-resource"):
            return httpx.Response(200, json={"resource": auth.NOTION_MCP, "authorization_servers": [issuer],
                                              "scopes_supported": ["default"]})
        if path.startswith("/.well-known/oauth-authorization-server"):
            return httpx.Response(200, json={"issuer": issuer, "authorization_endpoint": issuer + "/authorize",
                                             "token_endpoint": issuer + "/token", "registration_endpoint": issuer + "/register",
                                             "code_challenge_methods_supported": ["S256"]})
        if path == "/register":
            client = json.loads(request.content)
            assert client["token_endpoint_auth_method"] == "none" and "refresh_token" in client["grant_types"]
            return httpx.Response(201, json={**client, "client_id": "test-loopy"})
        if path == "/token":
            form = parse_qs(request.content.decode())
            assert form["resource"] == [auth.NOTION_MCP] and form["code"] == ["approved"]
            challenge = hashlib.sha256(form["code_verifier"][0].encode()).digest()
            assert base64.urlsafe_b64encode(challenge).decode().rstrip("=") == state["code_challenge"][0]
            return httpx.Response(200, json={"access_token": "test-access", "refresh_token": "test-refresh",
                                             "token_type": "bearer", "expires_in": 3600})
        pytest.fail(f"Unexpected MCP route {path}")

    def approve(url):
        state.update(parse_qs(urlsplit(url).query))
        assert state["code_challenge_method"] == ["S256"] and state["resource"] == [auth.NOTION_MCP]
        callback = state["redirect_uri"][0]
        # A callback from another tab must not consume this login.
        assert httpx.get(callback, params={"state": "wrong", "code": "wrong"}).status_code == 400
        assert httpx.get(callback, params={"state": state["state"][0], "code": "approved"}).status_code == 200

    @asynccontextmanager
    async def session(provider, timeout):
        class Connected:
            async def list_tools(self):
                return []
        assert timeout >= 60
        async with httpx.AsyncClient(transport=httpx.MockTransport(endpoint), auth=provider) as client:
            assert (await client.get(auth.NOTION_MCP)).status_code == 200
        yield Connected()

    monkeypatch.setattr(auth, "_session", session)
    monkeypatch.setattr(auth.webbrowser, "open", approve)
    _run(auth.authorize_notion(on_url=urls.append))
    assert len(urls) == 1 and urls[0].startswith(issuer + "/authorize?")
    with closing(auth._database(store)) as db:
        record = auth._read(db)
    assert record.tokens.refresh_token == "test-refresh" and record.fresh()
    assert record.client.client_id == "test-loopy"
    if os.name == "posix":
        assert store.stat().st_mode & 0o077 == 0
        assert store.parent.stat().st_mode & 0o077 == 0


def test_authenticated_sdk_session_initializes_and_lists_tools_over_streamable_http(store, monkeypatch):
    _credentials(store)
    methods = []

    def endpoint(request):
        assert str(request.url) == auth.NOTION_MCP and request.method == "POST"
        assert request.headers["Authorization"] == "Bearer old-access"
        payload = json.loads(request.content)
        methods.append(payload["method"])
        if payload["method"] == "notifications/initialized":
            return httpx.Response(202)
        if payload["method"] == "initialize":
            result = {"protocolVersion": payload["params"]["protocolVersion"],
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "Notion test", "version": "1"}}
        else:
            assert payload["method"] == "tools/list"
            result = {"tools": []}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload["id"], "result": result})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(endpoint), **kwargs))

    async def run():
        async with auth.notion_session() as session:
            assert not (await session.list_tools()).tools

    _run(run())
    assert methods == ["initialize", "notifications/initialized", "tools/list"]


def test_two_sessions_share_one_rotated_refresh_token_and_rejection_retries_once(store, monkeypatch):
    _credentials(store, expired=True)
    refreshes = []
    seen = []

    async def rotate(self, url, *, data):
        assert url == "https://mcp.notion.com/token" and data["resource"] == auth.NOTION_MCP
        refreshes.append(data["refresh_token"])
        await asyncio.sleep(0.01)
        count = len(refreshes)
        return httpx.Response(200, json={"access_token": f"access-{count}", "refresh_token": f"refresh-{count}",
                                         "expires_in": 3600})

    def reject_once(request):
        seen.append(request.headers["Authorization"])
        return httpx.Response(401 if len(seen) == 1 else 200)

    monkeypatch.setattr(httpx.AsyncClient, "post", rotate)

    async def run():
        first, second = auth._SavedAuthorization(store), auth._SavedAuthorization(store)
        assert await asyncio.gather(first._access_token(), second._access_token()) == ["access-1"] * 2
        async with httpx.AsyncClient(transport=httpx.MockTransport(reject_once), auth=first) as client:
            assert (await client.get(auth.NOTION_MCP)).status_code == 200
    _run(run())
    assert refreshes == ["old-refresh", "refresh-1"]
    assert seen == ["Bearer access-1", "Bearer access-2"]
    with closing(auth._database(store)) as db:
        assert auth._read(db).tokens.refresh_token == "refresh-2"


def test_refused_refresh_sends_user_to_login_without_opening_a_browser(store, monkeypatch):
    _credentials(store, expired=True)

    async def declined(*args, **kwargs):
        return httpx.Response(400, json={"error": "invalid_grant"})
    monkeypatch.setattr(httpx.AsyncClient, "post", declined)
    monkeypatch.setattr(auth.webbrowser, "open", lambda *_: pytest.fail("Unexpected interactive login"))
    with pytest.raises(auth.NotionAuthRequired, match="loopy notion login"):
        _run(auth._SavedAuthorization(store)._access_token())
    with closing(auth._database(store)) as db, pytest.raises(auth.NotionAuthRequired):
        auth._read(db)


def test_canceled_oauth_keeps_preexisting_credentials_and_closes_the_listener(store, monkeypatch):
    _credentials(store)

    def cancel(url):
        values = parse_qs(urlsplit(url).query)
        return httpx.get(values["redirect_uri"][0], params={"state": values["state"][0], "error": "access_denied"})

    @asynccontextmanager
    async def session(provider, timeout):
        redirect_uri = provider.context.client_metadata.redirect_uris[0]
        await provider.context.redirect_handler(str(httpx.URL("https://mcp.notion.com/authorize", params={
            "state": "test-state", "redirect_uri": str(redirect_uri)
        })))
        await provider.context.callback_handler()
        pytest.fail("Unexpected accepted consent")
        yield

    monkeypatch.setattr(auth, "_session", session)
    monkeypatch.setattr(auth.webbrowser, "open", cancel)
    with pytest.raises(auth.NotionAuthRequired, match="declined"):
        _run(auth.authorize_notion())
    with closing(auth._database(store)) as db:
        assert auth._read(db).tokens.access_token == "old-access"
