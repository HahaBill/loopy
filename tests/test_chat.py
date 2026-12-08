import asyncio
import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ThinkingPart
from pydantic_ai.models.function import DeltaThinkingPart, FunctionModel

from loopy.agent.chat import ChatSession
from loopy.agent.models import ModelChoice
from loopy.agent.offline import offline_model, user_prompts
from loopy.research.context import SUMMARY_SYSTEM, count_tokens


def offline_session() -> ChatSession:
    return ChatSession(ModelChoice(offline_model(delay=0), "offline demo model", runs_locally=True))


async def collect(session: ChatSession, prompt: str) -> str:
    return "".join([delta async for delta in session.stream(prompt)])


def test_offline_session_streams_replies_and_keeps_history():
    session = offline_session()

    async def chat() -> tuple[str, str]:
        return await collect(session, "split the dinner bill"), await collect(session, "again")

    first, second = asyncio.run(chat())

    assert "split the dinner bill" in first
    assert "message 1 " in first
    assert "message 2 " in second
    assert len(session.history) == 4
    assert session.usage.requests == 2
    assert session.cloud_requests == 0


def test_help_lists_the_keys():
    reply = asyncio.run(collect(offline_session(), "help"))

    assert "Ctrl+N" in reply


def test_new_chat_forgets_history():
    session = offline_session()
    asyncio.run(collect(session, "hello"))

    session.new_chat()

    assert session.history == []
    assert session.usage.requests == 1


def test_followup_uses_rolling_summary_and_recent_native_messages():
    summaries = []
    requests = []

    def summarize(messages, info):
        assert info.instructions == SUMMARY_SYSTEM
        summaries.append(json.loads(user_prompts(messages)[0]))
        return ModelResponse(parts=[TextPart("The release month is July.")])

    async def respond(messages, info):
        requests.append(list(messages))
        prompt = user_prompts(messages)[-1]
        if prompt == "When do we release?":
            # Only the native reasoning makes this exchange exceed the budget.
            yield {0: DeltaThinkingPart(content="private reasoning " * 200)}
            yield "In July."
        elif prompt == "Who owns it?":
            yield {0: DeltaThinkingPart(content="Recent reasoning", signature="preserved")}
            yield "Mina owns it."
        else:
            notes = messages[0]
            recent = messages[-2]
            assert isinstance(notes, ModelResponse) and "release month is July" in notes.text
            assert isinstance(recent, ModelResponse) and recent.text == "Mina owns it."
            assert any(isinstance(part, ThinkingPart) and part.signature == "preserved" for part in recent.parts)
            assert user_prompts(messages) == ["Who owns it?", "When and who?"]
            yield "July, with Mina."

    model = FunctionModel(summarize, stream_function=respond)
    session = ChatSession(ModelChoice(model, "simulated hosted model", runs_locally=False),
                          token_budget=2300, response_reserve=300)

    async def chat():
        await collect(session, "When do we release?")
        memory = session.memory
        first_cost = memory.recent_tokens
        assert first_cost > len("private reasoning " * 200)
        assert memory.last_prepared.recent_tokens == 0
        await collect(session, "Who owns it?")
        assert memory.last_compaction.before_tokens == first_cost
        assert memory.last_compaction.after_tokens == memory.summary_tokens
        native_cost = memory.recent_tokens
        textual_turn = [{"role": "user", "content": "Who owns it?"},
                        {"role": "assistant", "content": "Mina owns it."}]
        assert native_cost > count_tokens(textual_turn) - count_tokens([])
        answer = await collect(session, "When and who?")
        assert memory.last_prepared.recent_tokens == native_cost
        assert memory.last_prepared.recent_turn_count == 1
        assert memory.last_prepared.summary_tokens == memory.summary_tokens
        assert memory.last_prepared.input_tokens <= memory.input_limit
        assert memory.recent_turn_count == 2 and memory.folded_turn_count == 1
        return answer

    assert asyncio.run(chat()) == "July, with Mina."
    assert summaries == [{"previous_summary": "", "user_assistant_pairs": [["When do we release?", "In July."]]}]
    assert len(requests) == 3
    assert session.memory.compactions == 1
    assert session.cloud_requests == session.usage.requests == 4


def test_builtin_echo_compacts_locally_and_new_chat_clears_notes():
    choice = ModelChoice(offline_model(delay=0), "offline demo model", runs_locally=True)
    session = ChatSession(choice, token_budget=1100, response_reserve=200)

    async def chat():
        await collect(session, "Decision: ship in June.\n" + "detail " * 65)
        await collect(session, "What did we decide?")
        assert session.memory.compactions == 1
        assert "June" in session.memory.summary
        assert session.usage.requests == 2
        session.new_chat()
        assert session.history == []
        assert session.memory.compactions == 0
        assert session.memory.folded_turn_count == session.memory.recent_tokens == session.memory.summary_tokens == 0
        assert session.memory.last_prepared is session.memory.last_compaction is None
        assert session.memory.summary == ""
        assert "message 1 " in await collect(session, "Start fresh")

    asyncio.run(chat())
    assert session.usage.requests == 3
    assert session.cloud_requests == 0


def test_oversized_prompt_keeps_history_and_sends_no_request():
    choice = ModelChoice(offline_model(delay=0), "offline demo model", runs_locally=True)
    session = ChatSession(choice, token_budget=1500, response_reserve=300)
    asyncio.run(collect(session, "First"))
    previous = session.history.copy()
    with pytest.raises(ValueError, match="active request"):
        asyncio.run(collect(session, "🧪" * 500))
    assert session.usage.requests == 1
    assert session.history == previous
    assert session.memory.compactions == 0


def test_manual_native_compaction_keeps_last_prepared_measurement():
    session = offline_session()
    asyncio.run(collect(session, "First"))
    prepared = session.memory.last_prepared
    before = session.memory.recent_tokens
    assert asyncio.run(session.compact())
    assert session.memory.last_prepared is prepared
    assert session.memory.recent_tokens == 0
    assert session.memory.last_compaction.before_tokens == before
    assert session.memory.last_compaction_method == "local excerpts"
    assert len(session.history) == 1 and session.memory.summary in session.history[0].text
