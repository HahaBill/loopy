import asyncio
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from pydantic import ValidationError

from loopy.research import models


@contextmanager
def endpoint(reply):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.headers.get("Authorization"), payload))
            message = reply(payload)
            body = json.dumps({
                "id": "response", "object": "chat.completion", "created": 1, "model": payload["model"],
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", requests
        finally:
            server.shutdown()
            thread.join()


PLAYBOOK = {"instructions": "Cite sources.", "sections": ["Findings"], "max_searches": 1,
            "search_template": "{query} official documentation",
            "section_template": "## {heading}\n\n{text} Sources: {citations}"}


@pytest.mark.parametrize("invalid", [
    {"max_searches": 0}, {"max_searches": 4}, {"sections": []}, {"sections": [" "]},
    {"sections": ["A"] * 6}, {"instructions": " "}, {"instructions": "a" * 2001},
    {"search_template": "{query.__class__}"}, {"search_template": "{query} {query}"},
    {"section_template": "## {heading}\n\n{text.__class__} {citations}"},
    {"section_template": "## {heading}\n\n{text} [elsewhere](https://example.com) {citations}"},
])
def test_invalid_playbook(invalid):
    with pytest.raises(ValidationError):
        models.Playbook.model_validate(PLAYBOOK | invalid)


def test_teacher_templates_control_search_and_rendering():
    guide = models.Playbook.model_validate(PLAYBOOK)
    assert guide.search_query("research question") == "research question official documentation"
    assert len(guide.search_query("x" * 600)) == 600
    assert guide.render_section("Topic", "Finding", "[1](link)") == "## Topic\n\nFinding Sources: [1](link)"


def test_hosted_pair_uses_native_calls_and_isolates_alternate_endpoint(monkeypatch):
    tool = {"type": "function", "function": {"name": "web_search", "parameters": {"type": "object"}}}
    question = [{"role": "user", "content": "How does MCP connect an AI assistant to Notion?"}]
    call = {"id": "one", "type": "function", "function": {"name": "web_search", "arguments": '{"query":"MCP"}'}}
    teacher_reply = {"role": "assistant", "content": json.dumps(PLAYBOOK)}

    def student_reply(payload):
        if "tools" in payload:
            return {"role": "assistant", "content": None, "tool_calls": [call]}
        return {"role": "assistant", "content": "The user prefers short research briefs."}

    async def run():
        async with models.model_pair("preview") as pair:
            assert pair.teacher_name == "test-teacher" and pair.student_name == "test-student"
            assert await pair.teach() == PLAYBOOK
            assert await pair.act(question, [tool]) == {"role": "assistant", "content": None, "tool_calls": [call]}
            assert await pair.summarize("original memory") == "The user prefers short research briefs."
        assert pair.student.is_closed() and pair.teacher.is_closed()

    with endpoint(lambda _: teacher_reply) as (teacher_url, teacher_requests), endpoint(student_reply) as student:
        student_url, student_requests = student
        monkeypatch.setattr(models, "NEBIUS_URL", teacher_url)
        monkeypatch.setenv("LOOPY_STUDENT_BASE_URL", student_url)
        monkeypatch.setenv("NEBIUS_API_KEY", "test-teacher-key")
        monkeypatch.delenv("LOOPY_STUDENT_API_KEY", raising=False)
        monkeypatch.setenv("LOOPY_TEACHER_MODEL", "test-teacher")
        monkeypatch.setenv("LOOPY_STUDENT_MODEL", "test-student")
        asyncio.run(run())
    assert teacher_requests[0][0] == "Bearer test-teacher-key"
    assert teacher_requests[0][1]["response_format"] == {"type": "json_object"}
    assert [auth for auth, _ in student_requests] == ["Bearer local", "Bearer local"]
    assert student_requests[0][1]["tools"] == [tool]
    assert student_requests[0][1]["tool_choice"] == "auto"
    assert student_requests[0][1]["messages"] == question
    assert student_requests[1][1]["messages"] == [
        {"role": "system", "content": models.SUMMARY_SYSTEM}, {"role": "user", "content": "original memory"},
    ]


def test_minimax_submits_single_offered_tool_with_compatible_provider_schema(monkeypatch):
    from loopy.research.workflow import DRAFT, SEARCH

    async def run():
        async with models.model_pair("preview") as pair:
            messages = [{"role": "user", "content": "Draft a cited result."}]
            await pair.act(messages, [DRAFT])
            await pair.act(messages, [SEARCH, DRAFT])

    with endpoint(lambda _: {"role": "assistant", "content": ""}) as (url, requests):
        monkeypatch.setattr(models, "NEBIUS_URL", url)
        monkeypatch.setenv("NEBIUS_API_KEY", "test-key")
        monkeypatch.setenv("LOOPY_STUDENT_MODEL", models.DEFAULT_STUDENT)
        monkeypatch.delenv("LOOPY_STUDENT_BASE_URL", raising=False)
        asyncio.run(run())
    forced, selectable = (req[1] for req in requests)
    assert forced["tool_choice"] == "required"
    assert "maxLength" not in json.dumps(forced["tools"])
    assert forced["tools"][0]["function"]["parameters"]["required"] == ["title", "sections"]
    assert selectable["tool_choice"] == "auto"
    assert selectable["tools"] == [SEARCH, DRAFT]
    assert DRAFT["function"]["parameters"]["properties"]["title"]["maxLength"] == 240


def test_rehearsal_uses_current_topic_and_cites_returned_evidence(monkeypatch):
    monkeypatch.delenv("NEBIUS_API_KEY", raising=False)
    first = "How does MCP connect an AI assistant to Notion?"
    second = "How are pages shared?"
    sources = [{"id": i, "title": f"Source {i}", "url": f"https://example.org/{i}", "snippet": f"Finding {i}."}
               for i in (3, 5)]

    async def run():
        async with models.model_pair("rehearsal") as pair:
            assert "scripted" in pair.student_name.lower()
            models.Playbook.model_validate(await pair.teach())
            messages = [{"role": "user", "content": first}]
            search = await pair.act(messages, [])
            request = search["tool_calls"][0]
            assert json.loads(request["function"]["arguments"]) == {"query": first}
            messages.extend([search, {"role": "tool", "tool_call_id": request["id"],
                                      "content": json.dumps({"sources": sources})}])
            publish = (await pair.act(messages, []))["tool_calls"][0]["function"]
            assert publish["name"] == "publish_brief"
            brief = json.loads(publish["arguments"])
            assert brief["title"] == first
            assert [(s["text"], s["source_ids"]) for s in brief["sections"]] == [
                ("Finding 3.", [3]), ("Finding 5.", [5]),
            ]
            messages.append({"role": "user", "content": second})
            next_search = (await pair.act(messages, []))["tool_calls"][0]["function"]
            assert next_search["name"] == "web_search"
            assert json.loads(next_search["arguments"]) == {"query": second}
    asyncio.run(run())


def test_rejects_shared_key_for_an_alternate_student(monkeypatch):
    monkeypatch.setenv("NEBIUS_API_KEY", "teacher-only")
    monkeypatch.setenv("LOOPY_STUDENT_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("LOOPY_STUDENT_API_KEY", "teacher-only")

    async def run():
        with pytest.raises(ValueError, match="its own API key"):
            async with models.model_pair("live"):
                pytest.fail("An alternate endpoint was given the teacher key.")
    asyncio.run(run())


def test_plain_student_reply_and_malformed_teacher_json(monkeypatch):
    response = {"role": "assistant", "content": "I have no supporting source."}
    with endpoint(lambda _: response) as (url, requests):
        monkeypatch.setattr(models, "NEBIUS_URL", url)
        monkeypatch.setenv("NEBIUS_API_KEY", "test-key")
        for setting in ("LOOPY_STUDENT_BASE_URL", "LOOPY_STUDENT_MODEL", "LOOPY_TEACHER_MODEL"):
            monkeypatch.delenv(setting, raising=False)

        async def run():
            async with models.model_pair("live") as pair:
                assert pair.teacher_name == "zai-org/GLM-5.3"
                assert pair.student_name == "MiniMaxAI/MiniMax-M3.1-Flash"
                assert await pair.act([{"role": "user", "content": "Any evidence?"}], []) == response
                with pytest.raises(ValueError, match="invalid research playbook"):
                    await pair.teach()
        asyncio.run(run())
    assert len(requests) == 2
