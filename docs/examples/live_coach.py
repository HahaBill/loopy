"""Run with `python docs/examples/live_coach.py` and NEBIUS_API_KEY in the environment or .env.

The first passage selection is staged. The hosted teacher supplies the hint and the
hosted student makes the second selection. The example only uses the two passages below.

Cost: this sends two short hosted requests (one teacher hint, one student retry), a fraction of a cent at list
prices. Like the assistant itself, it is not one of the experiments: its requests are not written to
results/spend_ledger.jsonl and the experiments' spending stops do not apply to it. Setting NEBIUS_API_KEY and
running it is the consent to those two requests.
"""

import asyncio
import json
from unittest.mock import patch

from loopy.agent.llm import load_env_file
from loopy.research.context import Conversation
from loopy.research.models import model_pair
from loopy.research.notebook import Notebook, NotebookState, _PASSAGES
from loopy.research.workflow import ResearchSession


async def run():
    events = []

    def emit(event):
        events.append(event)
        print(event, flush=True)

    async with model_pair("preview") as models:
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


if __name__ == "__main__":
    load_env_file(".env")
    asyncio.run(run())
