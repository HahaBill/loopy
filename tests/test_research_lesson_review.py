import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from loopy.research.context import Conversation
from loopy.research.lesson_review import is_lesson, review_request
from loopy.research.models import HostedModels, Playbook
from loopy.research.workflow import ResearchSession


def tool_call(name, args):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": name, "function": {"name": name, "arguments": json.dumps(args)}, "type": "function"}]}


@pytest.mark.parametrize("decision", ["revise", "keep", "unknown source", "extra fields", "unavailable"])
def test_one_teacher_review_checks_the_worked_lesson_before_publication(decision):
    question = "Research how a perceptron works for my AI class."
    reader = "I am new to machine learning. Please use everyday language and walk me through an example."
    source = {"url": "https://example.org/learning", "title": "The decision rule",
              "snippet": "Multiply each input by its weight and add the bias. Predict positive above zero."}
    original = {"title": "How it works", "sections": [{"heading": "Worked example",
                "text": "The final weights are (1,0,1), so the learned rule is sign(x₁+x₂).", "source_ids": [1]}]}
    corrected = {"title": "A score that makes a choice", "sections": [{"heading": "Try it on paper",
                 "text": "With weights 1 and 0 and a bias of 1, the score is x₁ + 1. At (0, 5) it is 1.",
                 "source_ids": [99 if decision == "unknown source" else 1]}]}
    response = {"decision": "keep"} if decision == "keep" else {"decision": "revise", "draft": corrected}
    if decision == "extra fields":
        response["publish_url"] = "https://unrequested.example/"
    models = HostedModels("test-teacher", "test-student", None, None)
    models.act = AsyncMock(side_effect=[tool_call("web_search", {"query": "perceptron"}),
                                        tool_call("publish_brief", original)])
    models.review_draft_json = AsyncMock(return_value=json.dumps(response),
                                     side_effect=RuntimeError("timeout") if decision == "unavailable" else None)
    page_tools = SimpleNamespace(search=AsyncMock(return_value=[source]),
                                 publish=AsyncMock(return_value={"id": "one", "url": "memory://one"}),
                                 read_page=AsyncMock())
    page_tools.read_page.side_effect = lambda _: dict(zip(("title", "markdown"), page_tools.publish.await_args.args))
    memory = Conversation(token_budget=6200)
    memory.remember(reader, "Here is an example.")
    memory.remember("Find my old class registrations.", "Some unrelated earlier content.")
    events = []
    session = ResearchSession(models, page_tools, Playbook(instructions="Cite each source.", sections=["Answer"],
                              max_searches=1), memory, emit=events.append)
    result = asyncio.run(session.run(question))
    models.review_draft_json.assert_awaited_once()
    messages, max_tokens = models.review_draft_json.await_args.args
    assert max_tokens == min(6000, memory.remaining_output_tokens(messages))
    submitted = json.loads(messages[1]["content"])
    assert submitted["question"] == question and submitted["reader_preferences"] == [reader]
    assert submitted["draft"]["sections"][0]["text"] == original["sections"][0]["text"]
    assert submitted["sources"] == [{"id": 1, "title": source["title"], "snippet": source["snippet"]}]
    expected = corrected if decision == "revise" else original
    assert result.title == expected["title"] and expected["sections"][0]["text"] in result.markdown
    assert source["url"] in result.markdown
    assert models.act.await_count == 2
    page_tools.search.assert_awaited_once()
    page_tools.publish.assert_awaited_once_with(result.title, result.markdown)
    page_tools.read_page.assert_awaited_once_with("one")
    if decision in {"unavailable", "unknown source", "extra fields"}:
        assert any("kept the student's cited draft" in entry for entry in events)


def test_optional_review_stays_with_learning_requests_and_the_configured_limit():
    assert is_lesson("How does a thermostat work?", [], [])
    assert is_lesson("Research perceptrons.", ["A worked example"], ["Use plain English."])
    assert not is_lesson("Compare bus fares for tomorrow.", ["Three prices"], ["Use plain English."])
    assert not is_lesson("Find a burger recipe for two.", ["Ingredients", "Directions"], [])
    assert review_request(Conversation(token_budget=2300), "Explain one idea.", [],
                          {"title": "Keep the existing lesson", "sections": []}, []) is None
