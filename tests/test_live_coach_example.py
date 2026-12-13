"""docs/examples/live_coach.py pays for two hosted requests. They are held to the experiments' rules: checked against
the stops before they are sent, written to the spend ledger after. No request is sent here."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

from loopy.agent.react import CostCapReached
from loopy.eval.runlog import ledger_add, read_jsonl
from loopy.research.models import DEFAULT_STUDENT, DEFAULT_TEACHER, HostedModels

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("live_coach_example", ROOT / "docs" / "examples" / "live_coach.py")
example = importlib.util.module_from_spec(spec)
sys.modules["live_coach_example"] = example
spec.loader.exec_module(example)

ASK = {"model": DEFAULT_TEACHER, "messages": [{"role": "user", "content": "hint, please"}], "max_tokens": 2200}


def reply(prompt_tokens: int = 1000, completion_tokens: int = 100):
    message = types.SimpleNamespace(content="Add the numbers field.", tool_calls=None)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message, finish_reason="stop")],
                                 usage=types.SimpleNamespace(prompt_tokens=prompt_tokens,
                                                             completion_tokens=completion_tokens))


def setting(tmp_path, monkeypatch):
    monkeypatch.setattr(example, "LEDGER", tmp_path / "ledger.jsonl")
    sent = []

    async def create(**call):
        sent.append(call["model"])
        return reply()

    return sent, create, example.example_budget(), example.list_prices()


def test_both_models_of_the_example_have_a_list_price_and_the_stop_is_the_studys():
    prices = example.list_prices()
    assert prices[DEFAULT_TEACHER] == (1.4, 4.4) and prices[DEFAULT_STUDENT] == (0.15, 0.6)
    budget = example.example_budget()
    stop = json.loads((ROOT / "experiments" / "stage3c" / "config.json").read_text(encoding="utf-8"))
    assert budget.ledger_cap == stop["ledger_caps_usd"]["nebius.com"] and budget.max_usd == example.EXAMPLE_MAX_USD
    assert budget.reserve_usd == stop["ledger_reserve_usd"]["nebius.com"]


def test_a_request_is_written_to_the_ledger_at_its_list_price(tmp_path, monkeypatch):
    sent, create, budget, prices = setting(tmp_path, monkeypatch)
    asyncio.run(example.charged(create, budget, prices)(**ASK))
    row, = read_jsonl(example.LEDGER)
    assert sent == [DEFAULT_TEACHER] and row["run"] == "live_coach_example" and row["provider"] == "nebius.com"
    assert abs(row["usd"] - (1000 * 1.4 + 100 * 4.4) / 1_000_000) < 1e-12 and abs(budget.spent_usd - row["usd"]) < 1e-12


def test_nothing_is_sent_past_either_stop_or_without_a_price_or_a_bound(tmp_path, monkeypatch):
    sent, create, budget, prices = setting(tmp_path, monkeypatch)
    request = example.charged(create, budget, prices)
    with pytest.raises(RuntimeError, match="No list price"):
        asyncio.run(request(**{**ASK, "model": "someone/else"}))
    with pytest.raises(RuntimeError, match="max_tokens"):
        asyncio.run(request(**{**ASK, "max_tokens": None}))
    with pytest.raises(CostCapReached, match="example's"):  # one request whose dearest reply is over 5 cents
        asyncio.run(request(**{**ASK, "max_tokens": 20_000}))
    ledger_add(example.LEDGER, "nebius.com", budget.ledger_cap - budget.reserve_usd - 0.005, "an experiment")
    with pytest.raises(CostCapReached, match="stop"):  # half a cent under the study's stop: the hint could pass it
        asyncio.run(request(**ASK))
    assert sent == [] and len(read_jsonl(example.LEDGER)) == 1  # nothing was sent, nothing was added


def test_the_examples_own_requests_go_through_the_check(tmp_path, monkeypatch):
    """The patch point: a real client object and the assistant's own request path, with the network replaced."""
    from openai import AsyncOpenAI
    sent, create, budget, prices = setting(tmp_path, monkeypatch)
    client = AsyncOpenAI(api_key="not-a-key", base_url="http://localhost:9/v1")
    client.chat.completions.create = create  # the network
    models = HostedModels(DEFAULT_TEACHER, DEFAULT_STUDENT, client, client)
    example.charge_requests(models, budget, prices)
    tools = [{"type": "function", "function": {"name": "select_passages", "parameters": {"type": "object"}}}]
    hint = asyncio.run(models.coach("the numbers field is missing", tools))
    assert hint == "Add the numbers field." and sent == [DEFAULT_TEACHER]
    assert [row["note"] for row in read_jsonl(example.LEDGER)] == [f"live_coach {DEFAULT_TEACHER}"]
    other = AsyncOpenAI(api_key="another-key", base_url="http://localhost:8/v1")
    with pytest.raises(RuntimeError, match="Nebius requests only"):
        example.charge_requests(HostedModels(DEFAULT_TEACHER, DEFAULT_STUDENT, client, other), budget, prices)
