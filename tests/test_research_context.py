import asyncio
import json

import pytest

from loopy.research.context import SUMMARY_SYSTEM, Conversation, count_tokens


async def never_summarize(text):
    pytest.fail("The request should use its original history")


@pytest.mark.parametrize("model_name,input_limit", [
    ("zai-org/GLM-5.3", 70_000),
    ("MiniMaxAI/MiniMax-M3.1-Flash", 16_000),
])
def test_model_compacts_above_input_limit_with_tools_and_reserves_its_reply(monkeypatch, model_name, input_limit):
    from tokenizers import Tokenizer, models, pre_tokenizers

    # Use a local tokenizer with one token per word so CI does not require a model download.
    tokenizer = Tokenizer(models.WordLevel({"?": 0}, unk_token="?"))
    tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
    monkeypatch.setattr("loopy.research.context._model_tokenizer", lambda profile: tokenizer)
    memory = Conversation(model_name=model_name)
    schemas = [{"type": "function", "function": {"name": "read_page", "description": "Read page text"}}]
    pending = [{"role": "tool", "tool_call_id": "read1", "content": "page text"}]
    history = [{"role": "user", "content": "remember"}, {"role": "assistant", "content": "sample"}]
    system = {"role": "system", "content": "system"}
    current = {"role": "user", "content": "next"}
    prompt = [system, *history, current, *pending]
    assert memory.input_limit == input_limit and memory.token_budget == input_limit + 2200
    history[1]["content"] += " sample" * (input_limit - memory.request_tokens(prompt, schemas))
    memory.remember("remember", history[1]["content"])
    assert memory.request_tokens(prompt, schemas) == input_limit
    assert asyncio.run(memory.messages("system", "next", pending, schemas, never_summarize)) == prompt

    async def summarize(transcript):
        assert json.loads(transcript)["user_assistant_pairs"][0][0] == "remember"
        return "Earlier details summarized."

    result = asyncio.run(memory.messages("system", "next word", pending, schemas, summarize))
    assert memory.compactions == 1 and memory.last_compaction_method == "model"
    assert result[-1] == pending[0] and memory.request_tokens(result, schemas) < memory.input_limit


@pytest.mark.parametrize("model_name", ["GLM-5.3", "openai:MiniMaxAI/MiniMax-M3.1-Flash"])
def test_model_byte_fallback_is_visible_and_explicit_budget_wins(monkeypatch, model_name):
    from loopy.research.chat import context_text

    monkeypatch.setattr("loopy.research.context._model_tokenizer", lambda profile: None)
    memory = Conversation(6200, model_name=model_name)
    assert memory.input_limit == 4000 and "tokenizer unavailable" in context_text(memory)
    assert memory.serialized_tokens("東京") == 6
    assert Conversation(model_name="zai-org/GLM-5.3-Flash").token_budget == 16_000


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


def test_on_demand_compaction_replaces_one_turn_and_passes_notes_to_followup():
    conversation = Conversation()
    page = "https://team.notion.site/roadmap"
    original = f"The roadmap is at {page}.\n" + "detail " * 40

    async def summarize(text):
        assert json.loads(text) == {"previous_summary": "", "user_assistant_pairs": [["Find it", original]]}
        # A turn completed while the summary is in flight must survive verbatim.
        conversation.remember("Who owns it?", "Mina")
        return "The user located the roadmap."

    async def run():
        assert conversation.last_compaction_method is None
        assert not await conversation.compact(never_summarize)
        conversation.remember("Find it", original)
        assert await conversation.compact(summarize)
        assert conversation.last_compaction_method == "model"
        assert conversation.compactions == 1
        assert conversation.recent_turn_count == 1
        messages = await conversation.messages("System", "Where is it?", [], [], never_summarize)
        assert [msg["role"] for msg in messages] == ["system", "assistant", "user", "assistant", "user"]
        assert "The user located the roadmap." in messages[1]["content"] and page in messages[1]["content"]
        assert "detail" not in messages[1]["content"]
        assert [msg["content"] for msg in messages[2:]] == ["Who owns it?", "Mina", "Where is it?"]

        async def update(text):
            assert json.loads(text) == {"previous_summary": conversation.summary,
                                        "user_assistant_pairs": [["Who owns it?", "Mina"]]}
            return "Mina owns the roadmap."

        assert await conversation.compact(update)
        assert not await conversation.compact(never_summarize)
        assert conversation.recent_turn_count == 0 and conversation.compactions == 2
        assert "Mina owns the roadmap." in conversation.summary and page in conversation.summary

    asyncio.run(run())


def test_on_demand_compaction_reports_partial_model_outage_across_chunks():
    conversation = Conversation(1800, 200)
    conversation.remember("Find the first report", "a" * 1500)
    conversation.remember("Who owns it?", "Decision: Mina owns the report.")

    async def summarize(text):
        if json.loads(text)["previous_summary"]:
            raise TimeoutError
        return "The first report is ready."

    assert asyncio.run(conversation.compact(summarize))
    assert conversation.last_compaction_method == "model + local excerpts"
    assert "The first report is ready." in conversation.summary
    assert "Mina owns the report" in conversation.summary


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
    assert conversation.last_compaction_method == "model"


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
    assert conversation.last_compaction_method == "local excerpts"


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
