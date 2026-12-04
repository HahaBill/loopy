"""The demo tasks and the in-memory app: every check passes on a right run and fails on the wrong ones it targets."""

from __future__ import annotations

import copy
from datetime import date, timedelta

import pytest

from loopy.agent.llm import ModelSpec, ScriptedChat
from loopy.demo.contract import StateError, differences, find_tasks, validate_state
from loopy.demo.fake_todoist import (DEFAULT_PAGE_LIMIT, FAILED_PREFIX, PASSWORD, SUCCESS_OUTPUT,
                                     FakeTodoistEnvironment, api_doc)
from loopy.demo.tasks import BY_ID, TASKS
from loopy.eval.demo_grade import CODE, JUDGE, PERSON, grade, task_passed

TODAY = date.today()
SPEC = ModelSpec(key="judge", role="cloud", name="judge")


def run_reference(task_id: str) -> tuple[FakeTodoistEnvironment, dict]:
    task = BY_ID[task_id]
    env = FakeTodoistEnvironment(today=TODAY)
    env.reset(task.seed(TODAY))
    result = env.execute(task.reference)
    assert not result.output.startswith(FAILED_PREFIX), result.output
    assert result.task_completed
    return env, env.read_state()


def code_verdicts(task_id: str, state: dict) -> dict[str, bool | None]:
    verdicts = grade(BY_ID[task_id].checks(TODAY), state)
    return {v.check_id: v.passed for v in verdicts if v.decided_by == CODE}


# ------------------------------------------------------------------------------------------------ the tasks

def test_nine_tasks_three_kinds_three_versions():
    assert sorted(BY_ID) == sorted(f"{f}_{v}" for f in ("reschedule", "digest", "section") for v in (1, 2, 3))


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.task_id)
def test_seed_is_valid_and_paging_matters(task):
    seed = task.seed(TODAY)
    validate_state(seed, seed=True)
    project = task.params["project"]
    assert len([t for t in seed["tasks"] if t["project"] == project]) > DEFAULT_PAGE_LIMIT


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.task_id)
def test_reference_passes_every_code_check(task):
    _, state = run_reference(task.task_id)
    validate_state(state)
    verdicts = grade(task.checks(TODAY), state)
    for verdict in verdicts:
        if verdict.decided_by == CODE:
            assert verdict.passed is True, (task.task_id, verdict.check_id)
        else:
            assert verdict.decided_by == PERSON and verdict.passed is None  # judged, and no judge was given
    assert task_passed(verdicts) is (None if any(c.test is None for c in task.checks(TODAY)) else True)


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.task_id)
def test_doing_nothing_fails(task):
    env = FakeTodoistEnvironment(today=TODAY)
    env.reset(task.seed(TODAY))
    verdicts = grade(task.checks(TODAY), env.read_state())
    assert task_passed(verdicts) is False
    main = {"reschedule": "moved", "digest": "created", "section": "section_made"}[task.family]
    assert next(v for v in verdicts if v.check_id == main).passed is False


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.task_id)
def test_checks_have_unique_ids_and_judge_only_what_code_cannot(task):
    checks = task.checks(TODAY)
    assert len({c.id for c in checks}) == len(checks)
    judged = [c.id for c in checks if c.test is None]
    assert judged == {"reschedule": ["notes_say_why"], "digest": ["one_per_line_with_date"], "section": []}[
        task.family]


def test_touching_another_projects_overdue_task_fails_rest_unchanged():
    env, _ = run_reference("reschedule_1")  # Errands; Home and Work also have overdue tasks
    app = env.app
    token = app.login(env.supervisor["email"], PASSWORD)["access_token"]
    decoy = next(t for t in app.tasks.values() if t.content == "Pay the electric bill")
    app.update_task(token, decoy.task_id, due_date=(TODAY + timedelta(days=1)).isoformat())
    verdicts = code_verdicts("reschedule_1", env.read_state())
    assert verdicts["rest_unchanged"] is False
    assert verdicts["moved"] is True and verdicts["labeled"] is True


def test_dropping_an_old_label_fails_labeled():
    env, state = run_reference("reschedule_1")
    broken = copy.deepcopy(state)
    task = find_tasks(broken, "Errands", "Pick up dry cleaning")[0]  # had "urgent"
    task["labels"] = ["rescheduled"]
    assert code_verdicts("reschedule_1", broken)["labeled"] is False


def test_moving_a_task_due_today_fails():
    _, state = run_reference("reschedule_1")
    broken = copy.deepcopy(state)
    find_tasks(broken, "Errands", "Buy stamps")[0]["due"] = (TODAY + timedelta(days=1)).isoformat()  # due today
    assert code_verdicts("reschedule_1", broken)["rest_unchanged"] is False


def test_listing_a_task_from_another_project_fails_leaves_out():
    _, state = run_reference("digest_2")  # Home, today to three days from today
    broken = copy.deepcopy(state)
    find_tasks(broken, "Inbox", "Home check")[0]["description"] += "\nBuy stamps (due today)"  # an Errands task
    verdicts = code_verdicts("digest_2", broken)
    assert verdicts["leaves_out_the_rest"] is False and verdicts["lists_the_right_tasks"] is True


def test_missing_the_boundary_day_fails_lists():
    _, state = run_reference("digest_1")  # Work, through a week from today: "Submit the expense report" is day 7
    broken = copy.deepcopy(state)
    made = find_tasks(broken, "Inbox", "Weekly review")[0]
    made["description"] = "\n".join(line for line in made["description"].splitlines()
                                     if "Submit the expense report" not in line)
    assert code_verdicts("digest_1", broken)["lists_the_right_tasks"] is False


def test_listing_the_day_after_the_window_fails():
    _, state = run_reference("digest_1")
    broken = copy.deepcopy(state)
    find_tasks(broken, "Inbox", "Weekly review")[0]["description"] += "\nRenew the software license"  # day 8
    assert code_verdicts("digest_1", broken)["leaves_out_the_rest"] is False


def test_two_digest_tasks_fail_created():
    _, state = run_reference("digest_3")
    broken = copy.deepcopy(state)
    broken["tasks"].append(dict(find_tasks(broken, "Inbox", "Errands plan")[0]))
    assert code_verdicts("digest_3", broken)["created"] is False


def test_doing_nothing_leaves_the_rest_unchanged_in_a_digest():
    task = BY_ID["digest_1"]
    assert code_verdicts("digest_1", task.seed(TODAY) | {"meta": {"today": TODAY.isoformat()}})[
        "rest_unchanged"] is True


def test_an_extra_task_fails_rest_unchanged_in_a_digest():
    _, state = run_reference("digest_1")
    broken = copy.deepcopy(state)
    broken["tasks"].append({"project": "Inbox", "section": None, "content": "Something else", "description": "",
                            "labels": [], "due": None})
    assert code_verdicts("digest_1", broken)["rest_unchanged"] is False


def test_keeping_the_label_fails_label_removed():
    _, state = run_reference("section_1")
    broken = copy.deepcopy(state)
    find_tasks(broken, "Home", "Change the air filter")[0]["labels"].append("waiting")
    verdicts = code_verdicts("section_1", broken)
    assert verdicts["label_removed"] is False and verdicts["moved_in"] is True


def test_moving_a_label_carrier_from_another_project_fails_rest_unchanged():
    _, state = run_reference("section_1")  # Home/waiting; Work has tasks labeled "waiting" that must stay put
    broken = copy.deepcopy(state)
    work_task = find_tasks(broken, "Work", "Book the team offsite")[0]
    work_task["labels"] = []
    assert code_verdicts("section_1", broken)["rest_unchanged"] is False


def test_two_sections_fail_section_made():
    _, state = run_reference("section_2")
    broken = copy.deepcopy(state)
    broken["sections"].append({"project": "Work", "name": "Do first"})
    assert code_verdicts("section_2", broken)["section_made"] is False


def test_a_deleted_task_fails():
    env, _ = run_reference("section_3")
    app = env.app
    token = app.login(env.supervisor["email"], PASSWORD)["access_token"]
    victim = next(t for t in app.tasks.values() if t.content == "Order new glasses")
    app.delete_task(token, victim.task_id)
    verdicts = code_verdicts("section_3", env.read_state())
    assert verdicts["no_tasks_added_or_deleted"] is False and verdicts["rest_unchanged"] is False


# ------------------------------------------------------------------------------------------------ the judged checks

def test_judge_decides_the_note_check_when_it_quotes_the_state():
    _, state = run_reference("reschedule_1")
    quote = next(t["description"] for t in state["tasks"] if "overdue" in t["description"])
    judge = ScriptedChat(SPEC, lambda _messages: f"ANSWER: yes\nEVIDENCE: {quote}")
    verdict = next(v for v in grade(BY_ID["reschedule_1"].checks(TODAY), state, judge=judge)
                   if v.check_id == "notes_say_why")
    assert verdict.decided_by == JUDGE and verdict.passed is True


def test_judge_quote_not_in_the_state_goes_to_a_person():
    _, state = run_reference("digest_1")
    judge = ScriptedChat(SPEC, lambda _messages: "ANSWER: yes\nEVIDENCE: Weekly review lists nine tasks")
    verdict = next(v for v in grade(BY_ID["digest_1"].checks(TODAY), state, judge=judge)
                   if v.check_id == "one_per_line_with_date")
    assert verdict.decided_by == PERSON and verdict.passed is None


# ------------------------------------------------------------------------------------------------ the environment

def test_imports_outside_the_list_are_refused():
    env = FakeTodoistEnvironment(today=TODAY)
    result = env.execute("import os\nprint(os.getcwd())")
    assert result.output.startswith(FAILED_PREFIX) and "not available here" in result.output
    assert env.execute("import datetime\nprint(datetime.date(2026, 1, 2))").output == "2026-01-02"


def test_open_is_not_a_builtin():
    env = FakeTodoistEnvironment(today=TODAY)
    assert env.execute("open('x.txt', 'w')").output.startswith(FAILED_PREFIX)


def test_paging_and_errors_tell_the_agent_what_to_do():
    env = FakeTodoistEnvironment(today=TODAY)
    env.reset(BY_ID["reschedule_1"].seed(TODAY))
    login = ('p = {a["account_name"]: a["password"] for a in apis.supervisor.show_account_passwords()}\n'
             'token = apis.todoist.login(username=apis.supervisor.show_profile()["email"], '
             'password=p["todoist"])["access_token"]')
    assert env.execute(login).output == SUCCESS_OUTPUT
    assert env.execute("print(len(apis.todoist.show_tasks(access_token=token)))").output == str(DEFAULT_PAGE_LIMIT)
    out = env.execute("t = apis.todoist.show_tasks(access_token=token)[0]\n"
                      "apis.todoist.update_task(access_token=token, task_id=t['task_id'], labels=['nope'])").output
    assert out.startswith(FAILED_PREFIX) and "create_label" in out
    out = env.execute("apis.todoist.show_tasks(access_token='wrong')").output
    assert "401" in out
    out = env.execute("apis.todoist.update_task(access_token=token, task_id=t['task_id'], due_date='Dec 9')").output
    assert "YYYY-MM-DD" in out


def test_an_error_inside_a_function_shows_in_its_frame():
    env = FakeTodoistEnvironment(today=TODAY)
    env.execute("def workflow(apis, x):\n    return 1 / x")
    out = env.execute("workflow(apis, 0)").output
    assert out.startswith(FAILED_PREFIX) and "in workflow" in out and "ZeroDivisionError" in out


def test_complete_task_is_seen_and_printing_is_captured():
    env = FakeTodoistEnvironment(today=TODAY)
    result = env.execute("print('hi')\napis.supervisor.complete_task()")
    assert result.output == "hi" and result.task_completed


def test_a_loop_that_never_ends_is_stopped():
    env = FakeTodoistEnvironment(today=TODAY, timeout_seconds=0.5)
    result = env.execute("while True:\n    pass")
    assert result.output.startswith(FAILED_PREFIX) and "TimeoutError" in result.output


def test_api_docs_cover_every_api():
    doc = api_doc("todoist", "show_tasks")
    assert {p["name"] for p in doc["parameters"]} >= {"access_token", "project_id", "label", "page_index"}
    env = FakeTodoistEnvironment(today=TODAY)
    out = env.execute("print(apis.api_docs.show_api_descriptions(app_name='todoist'))").output
    assert "move_task" in out and "create_label" in out
    assert "404" in env.execute("apis.todoist.complete_task()").output  # not an app API


def test_reset_starts_clean():
    env, _ = run_reference("reschedule_2")
    env.reset(BY_ID["reschedule_2"].seed(TODAY))
    assert differences(BY_ID["reschedule_2"].seed(TODAY), env.read_state()) == []
    assert not env.task_completed and "token" not in env.namespace


def test_validate_state_names_the_problem():
    state = run_reference("section_1")[1]
    broken = copy.deepcopy(state)
    broken["tasks"][0]["labels"] = ["not-a-label"]
    with pytest.raises(StateError, match="labels that are not in the label list"):
        validate_state(broken)


def test_a_kept_description_is_checked_when_a_task_moves_into_a_section():
    _, state = run_reference("section_3")  # "Get a haircut" carries "weekend" and a description
    broken = copy.deepcopy(state)
    find_tasks(broken, "Errands", "Get a haircut")[0]["description"] = ""
    assert code_verdicts("section_3", broken)["moved_in"] is False


def test_an_overdue_task_without_a_note_fails_noted():
    _, state = run_reference("reschedule_3")
    broken = copy.deepcopy(state)
    find_tasks(broken, "Work", "Reply to the vendor")[0]["description"] = ""
    assert code_verdicts("reschedule_3", broken)["noted"] is False
