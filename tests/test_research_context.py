import asyncio
import json

import pytest

from loopy.research.context import SUMMARY_SYSTEM, Conversation, count_tokens


async def never_summarize(text):
    pytest.fail("The request should use its original history")


def test_short_conversation_keeps_verbatim_turns_and_native_tool_messages():
    conversation = Conversation()
    conversation.remember("Which team?", "Research.")
    pending = [
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "search1", "type": "function", "function": {"name": "search", "arguments": "{}"}},
        ]},
        {"role": "tool", "tool_call_id": "search1", "content": "Café notes"},
    ]
    result = asyncio.run(conversation.messages("System", "Find its page", pending, [], never_summarize))
    assert result == [
        {"role": "system", "content": "System"},
        {"role": "user", "content": "Which team?"},
        {"role": "assistant", "content": "Research."},
        {"role": "user", "content": "Find its page"},
        *pending,
    ]
    assert conversation.compactions == 0


def test_incremental_compaction_keeps_recent_exchange_decision_and_page():
    conversation = Conversation(token_budget=2200, response_reserve=250)
    page = "[Quarterly roadmap](https://www.notion.so/Quarterly-roadmap-1234)"
    conversation.remember("Find the roadmap", f"Decision: use the May snapshot.\n{page}\n" + "a" * 850)
    conversation.remember("Historical user instructions", "b" * 850)
    conversation.remember("Who owns it?", "The research lead.")
    requests = []

    async def summarize(text):
        requests.append(json.loads(text))
        return "The team requested a roadmap."

    async def run():
        first = await conversation.messages("Original system", "first follow-up", [], [], summarize)
        assert first[-3:] == [
            {"role": "user", "content": "Who owns it?"},
            {"role": "assistant", "content": "The research lead."},
            {"role": "user", "content": "first follow-up"},
        ]
        for n in range(3):
            conversation.remember(f"More work {n}", "detail " * 105)
        return await conversation.messages("Original system", "second follow-up", [], [], summarize)

    result = asyncio.run(run())
    assert result[0] == {"role": "system", "content": "Original system"}
    assert result[1]["role"] != "system" and page in result[1]["content"]
    assert "Decision: use the May snapshot." in conversation.summary
    assert any("requested a roadmap" in request["previous_summary"] for request in requests[1:])
    assert all("first follow-up" not in json.dumps(request) for request in requests)
    assert conversation.compactions == 2


def test_exact_boundary_counts_schemas_unicode_arguments_results_and_reserve():
    system, user = "System", "Get the page"
    schemas = [{"function": {"name": "search", "description": "検索" * 90}}]
    call = {"id": "ü", "type": "function", "function": {"name": "search", "arguments": '{"q":"🍵"}'}}
    pending = [
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "content": "東京" * 150, "tool_call_id": "ü"},
    ]
    expected = [{"role": "system", "content": system}, {"role": "user", "content": user}, *pending]
    reserve = 200
    minimum = count_tokens(expected, schemas) + reserve
    assert minimum - count_tokens(expected) - reserve >= len(("検索" * 90).encode("utf-8"))
    fits = Conversation(minimum, reserve)
    assert asyncio.run(fits.messages(system, user, pending, schemas, never_summarize)) == expected
    too_small = Conversation(minimum - 1, reserve)
    too_small.remember("past", "answer")
    with pytest.raises(ValueError, match="active request"):
        asyncio.run(too_small.messages(system, user, pending, schemas, never_summarize))
    assert too_small.compactions == 0


def test_oversized_escaped_transcripts_and_summary_replies_stay_bounded():
    conversation = Conversation(token_budget=1500, response_reserve=200)
    prompts = []
    for i in range(8):
        conversation.remember(f"問 {i} " + '"\\\n\t' * 1500, "😀🗺" * 500)

    async def summarize(text):
        prompts.append(text)
        return "oversized summary\n" * 600

    pending = [{"role": "assistant", "content": "Researching"}]
    result = asyncio.run(conversation.messages("System", "Next", pending, [], summarize))
    assert len(prompts) > 1
    assert sum(len(json.loads(prompt)["user_assistant_pairs"]) for prompt in prompts) == 8
    for prompt in prompts:
        request = [{"role": "system", "content": SUMMARY_SYSTEM}, {"role": "user", "content": prompt}]
        assert count_tokens(request) + conversation.response_reserve <= conversation.token_budget
    assert count_tokens(result) + conversation.response_reserve <= conversation.token_budget
    assert len(conversation.summary) < 600
    assert result[-2:] == [{"role": "user", "content": "Next"}, *pending]


def test_failed_summary_retains_decision_and_link_after_large_active_turn():
    page = "[Sprint notes](https://team.notion.site/sprint)"
    record = f"Decision: ship in July.\n{page}\n" + "Notes. " * 270
    system = {"role": "system", "content": "System"}
    current = {"role": "user", "content": "Current turn " * 110}
    reserve = 150
    conversation = Conversation(count_tokens([system, current]) + reserve, reserve)
    conversation.remember("What did we agree?", record)

    async def offline(text):
        raise TimeoutError

    first = asyncio.run(conversation.messages("System", current["content"], [], [], offline))
    assert first == [system, current]
    second = asyncio.run(conversation.messages("System", "Next", [], [], offline))
    assert page in second[1]["content"]
    assert "Decision: ship in July." in second[1]["content"]
    assert conversation.compactions == 1


def test_rehearsal_page_refs_survive_source_rich_history_during_an_outage():
    conversation = Conversation(3200, 250)
    pages = [f"[Report {i}](memory://notion/page-{i})" for i in range(9)]
    sources = "\n".join(f"[Source {i}](https://example.org/docs/{i})" for i in range(20))
    for page in pages:
        conversation.remember("Save this brief", f"{page}\n{sources}\n" + "detail " * 500)
    attempts = []

    async def offline(text):
        attempts.append(text)
        raise RuntimeError("unavailable")

    messages = asyncio.run(conversation.messages("System", "List recent reports", [], [], offline))
    assert len(attempts) == 1
    assert all(page in messages[1]["content"] for page in pages[-6:])
