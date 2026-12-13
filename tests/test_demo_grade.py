"""The demo grader: code checks, the judge's guard rails, and the comparison with a person. No model needed."""

import pytest

from loopy.agent.llm import ModelSpec, ScriptedChat
from loopy.eval.demo_grade import (
    CODE,
    JUDGE,
    PERSON,
    Check,
    agreement,
    evidence_is_in_state,
    grade,
    parse_judge_reply,
    render,
    task_passed,
)

STATE = {
    "playlists": [
        {"name": "Road Trip", "songs": ["Dreams", "Africa", "Heroes"], "description": "For the drive to Boston."}
    ]
}
EXISTS = Check("exists", "Is there a playlist named Road Trip?",
               test=lambda state: any(p["name"] == "Road Trip" for p in state["playlists"]))
THREE = Check("three", "Does it have 3 songs?", test=lambda state: len(state["playlists"][0]["songs"]) == 3)
ABOUT = Check("about", "Does the description say the playlist is for a drive to Boston?")

YES = 'ANSWER: yes\nEVIDENCE: "description": "For the drive to Boston."'
NO = "ANSWER: no\nEVIDENCE: The description does not mention Boston."


def judge(*replies):
    return ScriptedChat(spec=ModelSpec(key="judge", role="cloud", name="scripted"), script=list(replies))


def test_code_checks_need_no_judge():
    verdicts = grade([EXISTS, THREE], STATE)
    assert [(v.passed, v.decided_by) for v in verdicts] == [(True, CODE), (True, CODE)]
    assert task_passed(verdicts) is True


def test_a_failed_code_check_fails_the_task():
    state = {"playlists": [{"name": "Road Trip", "songs": ["Dreams"], "description": ""}]}
    verdicts = grade([EXISTS, THREE], state)
    assert [v.passed for v in verdicts] == [True, False]
    assert task_passed(verdicts) is False


def test_a_code_check_that_raises_goes_to_a_person():
    verdicts = grade([THREE], {"playlists": []})
    assert verdicts[0].passed is None and verdicts[0].decided_by == PERSON
    assert "IndexError" in verdicts[0].note
    assert task_passed(verdicts) is None


def test_judge_decides_when_it_agrees_with_itself_and_its_quote_is_in_the_state():
    model = judge(YES, YES)
    verdicts = grade([ABOUT], STATE, model)
    assert (verdicts[0].passed, verdicts[0].decided_by, verdicts[0].answers) == (True, JUDGE, ["yes", "yes"])
    assert len(model.calls) == 2


def test_judge_sees_the_state_and_the_question_only():
    model = judge(NO, NO)
    grade([ABOUT], STATE, model)
    prompt = model.calls[0][1]["content"]
    assert "For the drive to Boston." in prompt and ABOUT.question in prompt


def test_judge_no_needs_no_quote():
    verdicts = grade([ABOUT], STATE, judge(NO, NO))
    assert (verdicts[0].passed, verdicts[0].decided_by) == (False, JUDGE)


@pytest.mark.parametrize("replies, reason", [
    ((YES, NO), "different answers"),
    (("ANSWER: cannot tell\nEVIDENCE: no description shown",) * 2, "could not tell"),
    (("Looks good to me!", YES), "no ANSWER line"),
    (('ANSWER: yes\nEVIDENCE: "description": "A playlist for my Boston drive"',) * 2, "not in the state"),
    (("ANSWER: yes\nEVIDENCE:",) * 2, "not in the state"),
])
def test_an_unsure_judge_goes_to_a_person(replies, reason):
    verdicts = grade([ABOUT], STATE, judge(*replies))
    assert verdicts[0].passed is None and verdicts[0].decided_by == PERSON
    assert reason in verdicts[0].note


def test_no_judge_model_sends_judged_checks_to_a_person():
    verdicts = grade([EXISTS, ABOUT], STATE)
    assert [v.decided_by for v in verdicts] == [CODE, PERSON]
    assert task_passed(verdicts) is None


def test_a_state_too_long_for_the_judge_is_not_cut():
    model = judge(YES, YES)
    big = {"playlists": STATE["playlists"], "log": ["x" * 50] * 400}
    assert "too long" in grade([ABOUT], big, model)[0].note and model.calls == []
    narrowed = Check("about", ABOUT.question, part="playlists")
    assert grade([narrowed], big, model)[0].passed is True
    assert "the state has no part" in grade([Check("about", ABOUT.question, part="mail")], big, model)[0].note


def test_evidence_may_be_several_pieces_and_ignores_line_breaks():
    shown = '{\n  "name": "Road Trip",\n  "songs": [\n    "Dreams"\n  ]\n}'
    assert evidence_is_in_state('"name": "Road Trip" ... "Dreams"', shown)
    assert evidence_is_in_state('"songs": [ "Dreams" ]', shown)
    assert not evidence_is_in_state('"name": "Road Trip" ... "Africa"', shown)
    assert not evidence_is_in_state("...", shown)


def test_parse_judge_reply():
    assert parse_judge_reply("answer: Cannot tell\nevidence: nothing shown") == ("cannot tell", "nothing shown")
    assert parse_judge_reply("I think yes") == (None, "")


def test_agreement_counts_code_and_judge_apart():
    verdicts = grade([EXISTS, THREE, ABOUT], STATE, judge(YES, YES))
    result = agreement(verdicts, {"exists": True, "three": True, "about": False})
    assert result[CODE] == {"compared": 2, "agreed": 2, "disagreed": []}
    assert result[JUDGE] == {"compared": 1, "agreed": 0, "disagreed": ["about"]}


def test_render_and_bad_input():
    text = render(grade([EXISTS, ABOUT], STATE, judge(YES, NO)))
    assert "PASS" in text and "ASK A PERSON" in text and text.endswith("Task: ASK A PERSON")
    with pytest.raises(ValueError):
        grade([EXISTS, EXISTS], STATE)
    with pytest.raises(ValueError):
        grade([EXISTS], STATE, asks=0)
