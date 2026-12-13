"""Loopy's demo steps on the in-memory app, with scripted models: nothing is sent anywhere, nothing is paid."""

from __future__ import annotations

from datetime import date

from loopy.agent.llm import ModelSpec, ScriptedChat
from loopy.agent.react import Budget
from loopy.demo.fake_todoist import FakeTodoistEnvironment
from loopy.demo.pipeline import build_function, run_once, use_function, validate
from loopy.demo.tasks import BY_ID
from loopy.skills.compile import parse_compile_reply

TODAY = date.today()
TEACHER = ModelSpec(key="teacher", role="cloud", name="teacher")
STUDENT = ModelSpec(key="student", role="small", name="student")
# A judge that agrees and quotes text every overdue note in these tests contains, so its "yes" can be checked.
JUDGE = ScriptedChat(ModelSpec(key="judge", role="cloud", name="judge"),
                     lambda _messages: "ANSWER: yes\nEVIDENCE: because it was overdue")

WORKFLOW = '''def workflow(apis, project_name, label, days_from_today):
    """Move every overdue task of one project to a day counted from today, label it, and say why in its description.

    project_name: the project, for example "Errands".
    label: the label to add, for example "rescheduled".
    days_from_today: 0 for today, 1 for tomorrow.
    """
    from datetime import date, timedelta
    profile = apis.supervisor.show_profile()
    passwords = {a["account_name"]: a["password"] for a in apis.supervisor.show_account_passwords()}
    token = apis.todoist.login(username=profile["email"], password=passwords["todoist"])["access_token"]

    def every(api, **kwargs):
        found, page = [], 0
        while True:
            batch = api(access_token=token, page_index=page, page_limit=20, **kwargs)
            found += batch
            if len(batch) < 20:
                return found
            page += 1

    project_id = next(p["project_id"] for p in every(apis.todoist.show_projects) if p["name"] == project_name)
    if label not in [l["name"] for l in every(apis.todoist.show_labels)]:
        apis.todoist.create_label(access_token=token, name=label)
    today = date.today()
    target = (today + timedelta(days=days_from_today)).isoformat()
    for task in every(apis.todoist.show_tasks, project_id=project_id):
        if task["due_date"] and task["due_date"] OVERDUE today.isoformat():
            apis.todoist.update_task(access_token=token, task_id=task["task_id"], due_date=target,
                                     labels=task["labels"] + [label],
                                     description="Moved because it was overdue.")
    return None'''


def compile_reply(comparison: str) -> str:
    source = WORKFLOW.replace("OVERDUE", comparison)
    return (f"```python\n{source}\n```\nCALL_FOR_THIS_TASK:\n```python\n"
            'result = workflow(apis, project_name="Errands", label="rescheduled", days_from_today=1)\n```')


def make_env() -> FakeTodoistEnvironment:
    return FakeTodoistEnvironment(today=TODAY)


def teacher_run(judge=JUDGE):
    task = BY_ID["reschedule_1"]
    teacher = ScriptedChat(TEACHER, [task.reference])
    return run_once(make_env, teacher, task, TODAY, judge=judge)


def test_the_teacher_run_is_graded_from_the_state():
    result = teacher_run(judge=None)
    assert result.trace.stop_reason == "completed"
    assert result.passed is None  # every code check passed; the note check waits for a judge or a person
    assert all(passed for check, passed in result.summary()["checks"].items() if check != "notes_say_why")
    assert teacher_run().passed is True  # with a judge, confirmed


def test_nothing_is_built_on_an_unconfirmed_teacher_run():
    built = build_function(make_env, TEACHER, BY_ID["reschedule_1"], teacher_run(judge=None), TODAY,
                           budget=Budget(), make_chat=lambda _spec: ScriptedChat(TEACHER, []))
    assert built.status == "teacher_unconfirmed" and built.workflow is None


def test_nothing_is_built_on_an_unconfirmed_validation():
    chat = ScriptedChat(TEACHER, [compile_reply("<")])
    built = build_function(make_env, TEACHER, BY_ID["reschedule_1"], teacher_run(), TODAY, budget=Budget(),
                           make_chat=lambda _spec: chat)  # no judge for the validation
    assert built.status == "validation_unconfirmed" and built.workflow is None
    assert built.attempts[0]["checks"]["notes_say_why"] is None


def test_a_wrong_function_is_repaired_then_kept():
    replies = [compile_reply("<="), compile_reply("<")]  # first try also moves tasks due today
    chat = ScriptedChat(TEACHER, replies)
    built = build_function(make_env, TEACHER, BY_ID["reschedule_1"], teacher_run(), TODAY, budget=Budget(),
                           make_chat=lambda _spec: chat, judge=JUDGE)
    assert built.status == "built"
    assert [a["passed"] for a in built.attempts] == [False, True]
    assert "it ran, but the apps did not end in the right state" in chat.calls[1][-1]["content"]


def test_a_function_that_never_passes_is_not_kept():
    chat = ScriptedChat(TEACHER, [compile_reply("<=")] * 3)
    built = build_function(make_env, TEACHER, BY_ID["reschedule_1"], teacher_run(), TODAY, budget=Budget(),
                           make_chat=lambda _spec: chat, judge=JUDGE)
    assert built.status == "failed_validation" and built.workflow is None and len(built.attempts) == 3


def test_no_function_without_a_teacher_pass():
    task = BY_ID["reschedule_1"]
    failed = run_once(make_env, ScriptedChat(TEACHER, ["apis.supervisor.complete_task()"]), task, TODAY)
    assert failed.passed is False
    built = build_function(make_env, TEACHER, task, failed, TODAY, budget=Budget(),
                           make_chat=lambda _spec: ScriptedChat(TEACHER, []))
    assert built.status == "no_teacher_pass"


def test_the_student_uses_the_function_on_versions_2_and_3():
    workflow = parse_compile_reply(compile_reply("<"))
    assert validate(make_env, BY_ID["reschedule_1"], workflow, TODAY, judge=JUDGE).passed is True
    calls = {2: 'result = workflow(apis, project_name="Home", label="moved", days_from_today=2)',
             3: 'result = workflow(apis, project_name="Work", label="catch-up", days_from_today=0)'}
    for version, call in calls.items():
        student = ScriptedChat(STUDENT, [call + "\nprint(result)", "apis.supervisor.complete_task()"])
        result = use_function(make_env, student, BY_ID[f"reschedule_{version}"], workflow, TODAY, judge=JUDGE)
        assert result.trace.stop_reason == "completed" and len(result.trace.steps) == 2
        assert result.passed is True, result.summary()
        shown = student.calls[0][-2]["content"]  # the guidance sits right before the task
        assert "def workflow(apis, project_name, label, days_from_today):" in shown


def test_a_student_alone_that_gives_up_fails():
    task = BY_ID["reschedule_2"]
    student = ScriptedChat(STUDENT, ['apis.supervisor.complete_task(status="fail")'])
    result = run_once(make_env, student, task, TODAY)
    assert result.passed is False and result.summary()["checks"]["moved"] is False


def test_the_demo_cap_counts_both_providers():
    import sys
    from pathlib import Path

    import pytest

    from loopy.agent.react import CostCapReached
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "demo"))
    from run_demo import SharedCap
    nebius, openai = SharedCap(max_usd=1.0, provider="nebius.com"), SharedCap(max_usd=1.0, provider="openai.com")
    nebius.partners, openai.partners = [openai], [nebius]
    nebius.add(0.6)
    openai.check()  # 0.6 of 1.0
    openai.add(0.5)
    with pytest.raises(CostCapReached):
        nebius.check()  # 1.1 of 1.0, though each provider alone is under the cap


def test_the_demo_cap_stops_before_a_request_that_could_pass_it():
    import sys
    from pathlib import Path

    import pytest

    from loopy.agent.react import CostCapReached
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "demo"))
    from run_demo import SharedCap
    budget = SharedCap(max_usd=1.0, provider="nebius.com", next_request_usd=0.3)
    budget.add(0.6)
    budget.check()  # 0.6 spent, at most 0.9 after the next request
    budget.add(0.15)
    with pytest.raises(CostCapReached, match="would pass"):
        budget.check()  # 0.75 spent: the next request could reach 1.05


def test_a_run_the_cap_stops_says_so_instead_of_failing_quietly():
    task = BY_ID["section_2"]  # code checks only: an interrupted run would otherwise grade as a plain fail
    student = ScriptedChat(STUDENT, ["apis.supervisor.complete_task()"])
    result = run_once(make_env, student, task, TODAY, budget=Budget(max_usd=0.0))
    assert result.trace.stop_reason == "cost_cap" and not student.calls  # nothing was sent
    # run_demo.py reads this stop reason: the row is marked stopped_by_cap and the run ends with exit status 2


def test_a_run_the_cap_stops_is_kept_without_asking_the_judge():
    from loopy.agent.react import CostCapReached

    class Refuses:
        spec = ModelSpec(key="judge", role="cloud", name="judge")

        def complete(self, messages):
            raise CostCapReached("the judge's request would pass the cap")

    task = BY_ID["reschedule_2"]  # has a judged check
    student = ScriptedChat(STUDENT, ["apis.supervisor.complete_task()"])
    stopped = run_once(make_env, student, task, TODAY, judge=Refuses(), budget=Budget(max_usd=0.0))
    assert stopped.trace.stop_reason == "cost_cap" and stopped.state["tasks"]  # judge never asked
    student = ScriptedChat(STUDENT, ["apis.supervisor.complete_task()"])
    graded = run_once(make_env, student, task, TODAY, judge=Refuses())  # the cap is reached while grading
    assert graded.trace.stop_reason == "cost_cap" and "during grading" in graded.trace.error
    assert graded.state["tasks"] and graded.summary()["checks"]["notes_say_why"] is None


# ---------------------------------------------------------------- review findings fixed on Dec 13, 2026

class JudgeIsDown:
    spec = ModelSpec(key="judge", role="cloud", name="judge")

    def complete(self, messages):
        raise RuntimeError("503 from the judge's provider")


def test_a_judge_that_fails_does_not_lose_the_run_or_the_validation():
    task = BY_ID["reschedule_1"]
    result = run_once(make_env, ScriptedChat(TEACHER, [task.reference]), task, TODAY, judge=JudgeIsDown())
    assert result.trace.stop_reason == "completed" and result.state["tasks"]  # the paid run and its state are kept
    assert "503" in result.judge_error and result.summary()["judge_error"] == result.judge_error
    assert result.passed is None and result.summary()["checks"]["notes_say_why"] is None  # a person decides it
    assert "judge_error" not in teacher_run().summary()  # a run whose judge answered says nothing about one
    checked = validate(make_env, task, parse_compile_reply(compile_reply("<")), TODAY, judge=JudgeIsDown())
    assert checked.passed is None and "503" in checked.judge_error and checked.state["tasks"]
    chat = ScriptedChat(TEACHER, [compile_reply("<")])
    built = build_function(make_env, TEACHER, task, teacher_run(), TODAY, budget=Budget(), judge=JudgeIsDown(),
                           make_chat=lambda _spec: chat)
    assert built.status == "validation_unconfirmed" and built.workflow is None  # kept for a person, not lost


def test_a_run_the_provider_ended_has_no_verdict_and_nothing_is_built_on_it():
    task = BY_ID["reschedule_1"]
    edits = task.reference.replace("apis.supervisor.complete_task()", "").strip()
    replies = [edits]

    def edits_then_times_out(_messages):  # every edit is made, then the provider fails before the model can finish
        if replies:
            return replies.pop()
        raise TimeoutError("the provider timed out")

    result = run_once(make_env, ScriptedChat(TEACHER, edits_then_times_out), task, TODAY, judge=JUDGE)
    assert result.trace.stop_reason == "model_error"
    assert all(result.summary()["checks"][check] for check in result.summary()["checks"] if check != "notes_say_why")
    assert result.passed is None  # the account looks right, and still this is not a pass: the run did not end itself

    def never_asked(_spec):
        raise AssertionError("a build was paid for on a run without a verdict")

    built = build_function(make_env, TEACHER, task, result, TODAY, budget=Budget(), make_chat=never_asked)
    assert built.status == "teacher_unconfirmed" and built.workflow is None and built.cost_usd == 0.0


def test_the_demo_holds_a_provider_stop_from_the_config_before_the_request(tmp_path):
    import sys
    from pathlib import Path

    import pytest

    from loopy.agent.react import CostCapReached
    from loopy.eval.runlog import ledger_add
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "demo"))
    from run_demo import SharedCap
    ledger = tmp_path / "ledger.jsonl"
    ledger_add(ledger, "nebius.com", 9.0, "an earlier run")  # spent by other runs: this invocation has spent nothing
    def cap(**kwargs):
        return SharedCap(max_usd=5.0, ledger=ledger, provider="nebius.com", run_name="demo", **kwargs)
    cap(ledger_cap=10.0, next_request_usd=0.5).check()  # 9.00 on the ledger, at most 9.50 after the next request
    with pytest.raises(CostCapReached, match="stop in the config"):
        cap(ledger_cap=10.0, next_request_usd=1.5).check()  # the dearest request would pass the provider's stop
    with pytest.raises(CostCapReached):
        cap(ledger_cap=10.0, reserve_usd=0.75, next_request_usd=0.5).check()  # the reserve counts too
    with pytest.raises(CostCapReached):
        cap(ledger_cap=9.0, next_request_usd=0.0).check()  # a stop that is already reached authorizes nothing
    cap(next_request_usd=1.5).check()  # a config without provider stops: only --max-usd applies, as before


def test_the_student_with_the_function_gets_the_same_output_limit_as_alone(monkeypatch):
    import loopy.demo.pipeline as pipeline
    seen = {}

    def spy(*args, **kwargs):
        seen.update(kwargs)
        return "result"

    monkeypatch.setattr(pipeline, "run_once", spy)
    workflow = parse_compile_reply(compile_reply("<"))
    assert use_function(make_env, None, BY_ID["reschedule_2"], workflow, TODAY, output_char_limit=200) == "result"
    assert seen["output_char_limit"] == 200 and seen["arm"] == "function"
    source = (__import__("pathlib").Path(__file__).resolve().parents[1] / "experiments/demo/run_demo.py").read_text(
        encoding="utf-8")
    assert source.count('output_char_limit=config["output_char_limit"]') == 3  # the teacher, alone, with the function
