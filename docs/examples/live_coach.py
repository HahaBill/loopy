"""Run with `python docs/examples/live_coach.py` and NEBIUS_API_KEY in the environment or .env.

The first passage selection is staged. The hosted teacher supplies the hint and the
hosted student makes the second selection. The example only uses the two passages below.

Cost: two short hosted requests (one teacher hint, one student retry), a fraction of a cent at list prices. Both
are held to the same rules as the experiments' requests. Before each one the example checks that its dearest
possible reply still fits under EXAMPLE_MAX_USD and under the study's Nebius stop, and after it the list-price cost
is written to results/spend_ledger.jsonl under the run name "live_coach_example".
"""

import asyncio
import json
from pathlib import Path
from unittest.mock import patch

from loopy.agent.llm import load_env_file
from loopy.agent.react import Budget, CostCapReached
from loopy.eval.runlog import ledger_total
from loopy.research.context import Conversation
from loopy.research.models import model_pair
from loopy.research.notebook import Notebook, NotebookState, _PASSAGES
from loopy.research.workflow import ResearchSession


REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "results" / "spend_ledger.jsonl"
PRICES_FROM = REPO / "experiments" / "stage1" / "config.json"  # list prices of both models, as read for stage 1
STOP_FROM = REPO / "experiments" / "stage3c" / "config.json"   # the study's latest Nebius stop and its reserve
PROVIDER = "nebius.com"
EXAMPLE_MAX_USD = 0.05  # the most one run of this example may spend


def list_prices() -> dict[str, tuple[float, float]]:
    """USD per million input and output tokens, by the model id the provider expects."""
    models = json.loads(PRICES_FROM.read_text(encoding="utf-8"))["models"]
    return {entry["name"]: (entry["usd_per_mtok_in"], entry["usd_per_mtok_out"]) for entry in models.values()
            if entry.get("usd_per_mtok_in", 0) > 0 and entry.get("usd_per_mtok_out", 0) > 0}


def example_budget() -> Budget:
    stop = json.loads(STOP_FROM.read_text(encoding="utf-8"))
    return Budget(max_usd=EXAMPLE_MAX_USD, ledger=LEDGER, provider=PROVIDER, run_name="live_coach_example",
                  ledger_cap=stop["ledger_caps_usd"][PROVIDER],
                  reserve_usd=(stop.get("ledger_reserve_usd") or {}).get(PROVIDER, 0.0))


def charged(create, budget: Budget, prices: dict[str, tuple[float, float]]):
    """The client's request, checked against both stops before it is sent and written to the ledger after."""

    async def request(**call):
        model = call["model"]
        if model not in prices:
            raise RuntimeError(f"No list price on file for {model}: this example pays only for models it can price.")
        if not call.get("max_tokens"):
            raise RuntimeError("A request without max_tokens has no upper bound on its cost.")
        price_in, price_out = prices[model]
        # The dearest this request can be: every byte of its prompt as a token, and its whole output allowance.
        prompt = len(json.dumps([call.get("messages"), call.get("tools")], ensure_ascii=False).encode("utf-8"))
        most = (prompt * price_in + call["max_tokens"] * price_out) / 1_000_000
        if budget.spent_usd + most > budget.max_usd:
            raise CostCapReached(f"this run has spent ${budget.spent_usd:.4f}; a request of up to ${most:.4f} "
                                 f"would pass the example's ${budget.max_usd:.2f} limit")
        on_ledger = ledger_total(budget.ledger, budget.provider)
        if on_ledger + most > budget.ledger_cap - budget.reserve_usd:
            raise CostCapReached(f"the {budget.provider} ledger is at ${on_ledger:.2f}; a request of up to "
                                 f"${most:.4f} would pass the ${budget.ledger_cap:.2f} stop (new requests stop "
                                 f"${budget.reserve_usd:.2f} before it)")
        reply = await create(**call)
        usage = getattr(reply, "usage", None)
        budget.note = f"live_coach {model}"
        budget.add(most if usage is None else  # a reply without a usage count is charged at its upper bound
                   (usage.prompt_tokens * price_in + usage.completion_tokens * price_out) / 1_000_000)
        return reply

    return request


def charge_requests(models, budget: Budget, prices: dict[str, tuple[float, float]]) -> None:
    """Puts `charged` in front of every request the two models can send."""
    if models.student is not models.teacher:
        raise RuntimeError("This example prices and records Nebius requests only: unset LOOPY_STUDENT_BASE_URL.")
    completions = models.teacher.chat.completions
    completions.create = charged(completions.create, budget, prices)


async def run():
    events = []

    def emit(event):
        events.append(event)
        print(event, flush=True)

    async with model_pair("preview") as models:
        budget = example_budget()
        charge_requests(models, budget, list_prices())
        session = ResearchSession(models, None, None, Conversation(model_name=models.student_name), emit=emit)
        notebook = Notebook(NotebookState(), session)
        original_act = session.models.act
        attempts = 0

        async def rejection_then_real(messages, schemas):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                print("Staged first attempt: select_passages({})", flush=True)
                return {"tool_calls": [{"id": "demo", "function": {"name": "select_passages", "arguments": "{}"}}]}
            return await original_act(messages, schemas)

        question = {"question": "Who owns the rollout?",
                    "passages": {"1": "Rollout owner: Mei.", "2": "Lunch is at noon."}}
        messages = [
            {"role": "system", "content": "Select a numbered passage answering the question."},
            {"role": "user", "content": json.dumps(question)},
        ]
        with patch.object(session.models, "act", rejection_then_real):
            selected = await notebook._select(messages, [_PASSAGES], retry=True, passage_count=2)

        if not any(event.startswith("Teacher hint") and "numbers" in event for event in events):
            raise RuntimeError("The teacher did not return a hint about the missing numbers field.")
        if attempts != 2 or selected != ("select_passages", {"numbers": [1]}):
            raise RuntimeError(f"Expected the student to select passage 1 on its retry, got {selected!r}.")
        print("Verified: MiniMax selected passage 1 (Rollout owner: Mei) after the teacher's hint.")
        print(f"Spent ${budget.spent_usd:.4f} at list prices, written to {LEDGER.relative_to(REPO).as_posix()}.")


if __name__ == "__main__":
    load_env_file(".env")
    asyncio.run(run())
