"""Grade one demo task run on a real app: did the app end up the way the task asked?

AppWorld has its own checker. A real app (a real mail or music account) has none, so the demo needs this instead.
Three rules keep it honest:

1. The checks for a task are written before the run, as yes/no questions about the app's final state.
2. The grader sees only that state, read back from the app after the run. It never sees what the agent said it did.
3. Code answers every check it can. A judge model answers only the rest. Whenever the judge is not clearly right
   (two askings disagree, it cannot tell, or the text it quotes is not in the state), the check goes to a person.

`grade` needs no network when every check has a `test`. With a judge it sends `asks` requests for each judged check.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from loopy.agent.llm import ChatModel

CODE, JUDGE, PERSON = "code", "judge", "person"
STATE_LIMIT_CHARS = 12_000  # a longer state is not cut: the check goes to a person, or the check names a `part`

JUDGE_SYSTEM = """You check whether a task was carried out in an app. You are shown the app's state, read from the \
app after the task ended, and one yes/no question. Answer from that state only. Do not assume anything the state \
does not show. If the state does not show enough to answer, answer "cannot tell".

Reply in exactly this form:
ANSWER: yes | no | cannot tell
EVIDENCE: for yes, copy the exact text from the state that shows it, character for character. For no or cannot \
tell, say in one sentence what is missing."""

JUDGE_USER = """App state (JSON, read from the app after the task ended):
{state}

Question: {question}"""


@dataclass(frozen=True)
class Check:
    id: str
    question: str  # a yes/no question about the final state; "yes" means the task did this part
    test: Callable[[Any], bool] | None = None  # code that answers it from the state; None sends it to the judge
    part: str | None = None  # the top-level key of the state the judge is shown; None shows all of it


@dataclass
class Verdict:
    check_id: str
    question: str
    passed: bool | None  # None: a person has to decide
    decided_by: str  # CODE, JUDGE or PERSON
    evidence: str = ""
    note: str = ""
    answers: list[str] = field(default_factory=list)  # the judge's answer each time it was asked


def state_text(state: Any, part: str | None = None) -> str:
    shown = state[part] if part is not None else state
    return json.dumps(shown, indent=2, sort_keys=True, ensure_ascii=False, default=str)


def parse_judge_reply(text: str) -> tuple[str | None, str]:
    """The answer ("yes", "no", "cannot tell", or None when the reply has no answer line) and the evidence text."""
    answer = re.search(r"^\s*ANSWER:\s*(yes|no|cannot tell)\b", text, flags=re.IGNORECASE | re.MULTILINE)
    evidence = re.search(r"^\s*EVIDENCE:\s*(.*)", text, flags=re.IGNORECASE | re.MULTILINE | re.DOTALL)
    return (answer.group(1).lower() if answer else None, evidence.group(1).strip() if evidence else "")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def evidence_is_in_state(evidence: str, shown: str) -> bool:
    """True when every piece the judge quoted appears in the state it was shown. Pieces are split on lines and "..."."""
    haystack = _squash(shown)
    pieces = [_squash(piece).strip("`") for piece in re.split(r"\n|\.\.\.|…", evidence)]
    pieces = [piece for piece in pieces if piece]
    return bool(pieces) and all(len(piece) >= 3 and piece in haystack for piece in pieces)


def _judge_check(check: Check, state: Any, judge: ChatModel | None, asks: int) -> Verdict:
    def person(note: str, answers: list[str] | None = None, evidence: str = "") -> Verdict:
        return Verdict(check.id, check.question, None, PERSON, evidence=evidence, note=note, answers=answers or [])

    if judge is None:
        return person("no judge model was given")
    try:
        shown = state_text(state, check.part)
    except (KeyError, TypeError) as error:
        return person(f"the state has no part {check.part!r} ({type(error).__name__})")
    if len(shown) > STATE_LIMIT_CHARS:
        return person(f"the state is {len(shown)} characters, too long to show the judge whole; give the check a part")

    messages = [
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": JUDGE_USER.format(state=shown, question=check.question)},
    ]
    answers: list[str] = []
    evidences: list[str] = []
    for _ in range(asks):
        answer, evidence = parse_judge_reply(judge.complete(messages).text)
        answers.append(answer or "unreadable")
        evidences.append(evidence)

    if "unreadable" in answers:
        return person("the judge's reply had no ANSWER line", answers)
    if len(set(answers)) > 1:
        return person("the judge gave different answers when asked again", answers)
    if answers[0] == "cannot tell":
        return person("the judge could not tell from the state", answers, evidences[0])
    if answers[0] == "yes" and not all(evidence_is_in_state(evidence, shown) for evidence in evidences):
        return person("the judge said yes but the text it quoted is not in the state", answers, evidences[0])
    return Verdict(check.id, check.question, answers[0] == "yes", JUDGE, evidence=evidences[0], answers=answers)


def grade(checks: Sequence[Check], state: Any, judge: ChatModel | None = None, asks: int = 2) -> list[Verdict]:
    """One verdict for each check. `state` is whatever was read back from the app, as plain JSON-like data."""
    if asks < 1:
        raise ValueError("asks must be at least 1")
    if len({check.id for check in checks}) != len(checks):
        raise ValueError("two checks share an id")
    verdicts: list[Verdict] = []
    for check in checks:
        if check.test is None:
            verdicts.append(_judge_check(check, state, judge, asks))
            continue
        try:
            passed = bool(check.test(state))
        except Exception as error:  # a check that cannot run is not a failed task: a person looks at it
            verdicts.append(Verdict(check.id, check.question, None, PERSON,
                                    note=f"the code check raised {type(error).__name__}: {error}"))
            continue
        verdicts.append(Verdict(check.id, check.question, passed, CODE))
    return verdicts


def task_passed(verdicts: Sequence[Verdict]) -> bool | None:
    """False if any check failed, None if none failed but a person still has to decide one, True otherwise."""
    if any(verdict.passed is False for verdict in verdicts):
        return False
    if any(verdict.passed is None for verdict in verdicts):
        return None
    return True


def agreement(verdicts: Sequence[Verdict], by_hand: dict[str, bool]) -> dict[str, dict[str, Any]]:
    """Compare the grader with a person's own answers (check id -> passed), separately for code and for the judge."""
    result: dict[str, dict[str, Any]] = {
        CODE: {"compared": 0, "agreed": 0, "disagreed": []},
        JUDGE: {"compared": 0, "agreed": 0, "disagreed": []},
    }
    for verdict in verdicts:
        if verdict.decided_by not in result or verdict.check_id not in by_hand:
            continue
        row = result[verdict.decided_by]
        row["compared"] += 1
        if verdict.passed == by_hand[verdict.check_id]:
            row["agreed"] += 1
        else:
            row["disagreed"].append(verdict.check_id)
    return result


def render(verdicts: Sequence[Verdict]) -> str:
    """The verdicts as plain text, one line each, then the task's result."""
    words = {True: "PASS", False: "FAIL", None: "ASK A PERSON"}
    lines = []
    for verdict in verdicts:
        line = f"{words[verdict.passed]:<12}  [{verdict.decided_by}]  {verdict.question}"
        detail = verdict.note or (f"judge: {_squash(verdict.evidence)}" if verdict.evidence else "")
        lines.append(line + (f"\n{'':<14}{detail}" if detail else ""))
    lines.append(f"Task: {words[task_passed(verdicts)]}")
    return "\n".join(lines)
