import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("mcp")

from loopy.research.context import Conversation
from loopy.research.page_authoring import PageRequest, author_page, match_create_page
from loopy.research.tools import ResearchToolError


def session(*replies):
    return SimpleNamespace(
        models=SimpleNamespace(act=AsyncMock(side_effect=list(replies)), summarize=AsyncMock()),
        memory=Conversation(),
        teacher_feedback=AsyncMock(return_value="Use the offered draft tool."),
    )


def draft_call(**args):
    return {"tool_calls": [{"function": {"name": "draft_notion_page", "arguments": json.dumps(args)}}]}


@pytest.mark.parametrize("prompt", [
    "Create a new Notion page titled Sprint plan.",
    "Make a page in my Notion workspace with the title “Sprint plan”",
    'Create a page called "Sprint plan" in Notion.',
])
def test_title_only_does_not_invent_a_body_or_consult_the_model(prompt):
    request = match_create_page(prompt)
    assert request.title == "Sprint plan"
    worker = session()
    assert asyncio.run(author_page(request, worker)) == ""
    worker.models.act.assert_not_awaited()


@pytest.mark.parametrize("prompt", [
    'Create a page titled "Life in Notion".',
    'Write a page called "Talk" with a paragraph about storing notes in Notion.',
    'Write a page called "Laptop": the words "in Notion" belong in the body.',
    'Explain how to create a Notion page called "Notes".',
])
def test_destination_must_come_from_the_create_instruction(prompt):
    assert match_create_page(prompt) is None


@pytest.mark.parametrize(("header", "body"), [
    ('Create a Notion page called "Examples" with the following Markdown:\r\n',
     '    leading indentation\r\n\r\n````xml\r\n<page>\r\n```\r\n````\r\n'),
    ("Create a Notion page named Examples: ", "    first line  \r\nlast line\t "),
    ("Make a page in Notion titled Examples\n", "\n~~~python\n    print('end  ')\n~~~\n"),
    ('Write a Notion page titled “Examples” with exact text: ', 'Use `<page>` and \\<database>.  '),
])
def test_literal_content_preserves_code_indentation_and_line_endings(header, body):
    worker = session()
    request = match_create_page(header + body)
    assert request == PageRequest("Examples", markdown=body)
    assert asyncio.run(author_page(request, worker)) == body
    worker.models.act.assert_not_awaited()


def test_formatting_instructions_and_supplied_material_reach_the_drafter_together():
    instructions = "with a table of the two tracks and this example:\n```python\nprint('  A')\n```"
    body = "| Track | Owner |\n| --- | --- |\n| App | TBD |\n| Web | TBD |\n\n```python\nprint('  A')\n```"
    worker = session(draft_call(markdown=body))
    request = match_create_page('Build a Notion page titled "Plan" ' + instructions)
    assert request == PageRequest("Plan", instructions)
    assert asyncio.run(author_page(request, worker)) == body
    messages, tools = worker.models.act.await_args.args
    assert [tool["function"]["name"] for tool in tools] == ["draft_notion_page"]
    assert json.loads(messages[-1]["content"]) == {"title": "Plan", "requested_content": instructions}


@pytest.mark.parametrize("separator", [". ", ", ", " and "])
def test_plain_title_ends_before_the_explicit_content_request(separator):
    request = match_create_page("Create a Notion page named Sprint plan" + separator
                                + "include a table with two rows.")
    assert request.title == "Sprint plan"
    assert "include a table with two rows." in request.instructions
    assert request.markdown is None


@pytest.mark.parametrize("command", [
    'Create a Notion page named "": example',
    'Create a Notion page titled "Missing ending quote: example',
    'Create a Notion page titled "' + "a" * 241 + '"',
    'Create a Notion page titled "Plan" with the following body:\n \n',
    'Create a Notion page titled "Plan": ' + "a" * 24_001,
])
def test_incomplete_or_oversized_requests_stop_before_drafting(command):
    worker = session()
    with pytest.raises(ValueError):
        asyncio.run(author_page(match_create_page(command), worker))
    worker.models.act.assert_not_awaited()


@pytest.mark.parametrize("block", [
    "<page>Child</page>",
    "<database>Child database</database>",
    '<folder url="https://example.org/folder">Folder</folder>',
    '<synced-block-reference\nurl="https://example.org/block">Changed</synced-block-reference>',
    "<quote>\n\n<synced-block>Connected</synced-block>\n</quote>",
    "<meeting-notes>Another page</meeting-notes>",
])
def test_literal_blocks_cannot_create_children_or_change_another_page(block):
    worker = session()
    with pytest.raises(ResearchToolError, match="creates one page"):
        asyncio.run(author_page(PageRequest("One", markdown=block), worker))
    worker.models.act.assert_not_awaited()


def test_invalid_draft_repair_cannot_select_a_publish_destination_or_sync_content():
    unsafe = '<synced-block-reference url="https://example.org/block">Change</synced-block-reference>'
    worker = session(draft_call(markdown="Here", title="Other page"), draft_call(markdown=unsafe))
    with pytest.raises(ResearchToolError, match="creates one page"):
        asyncio.run(author_page(PageRequest("Plan", "with a checklist"), worker))
    worker.teacher_feedback.assert_awaited_once()
    assert worker.models.act.await_count == 2


@pytest.mark.parametrize("unsafe", [False, True])
def test_generated_shopping_plan_gets_one_quantity_review_and_literal_body_bypasses_it(unsafe):
    from loopy.research.models import HostedModels

    original = "8 slices, 4 per person, leaves 2 spare for two people."
    correction = '<page url="other">Extra page</page>' if unsafe else "Buy 8 slices for 4 sandwiches."
    request = PageRequest("Picnic for two", "Include a shopping table for sandwiches.")
    models = HostedModels("teacher", "student", None, None)
    models.act = AsyncMock(return_value=draft_call(markdown=original))
    models.review_draft_json = AsyncMock(return_value=json.dumps({"decision": "revise", "markdown": correction}))
    worker = SimpleNamespace(models=models, memory=Conversation(6200), emit=lambda _: None)
    result = asyncio.run(author_page(request, worker))
    assert result == (original if unsafe else correction)
    messages, allowance = models.review_draft_json.await_args.args
    assert allowance == min(6000, worker.memory.remaining_output_tokens(messages))
    assert asyncio.run(author_page(PageRequest(request.title, markdown=original), worker)) == original
    models.act.assert_awaited_once()
    models.review_draft_json.assert_awaited_once()
