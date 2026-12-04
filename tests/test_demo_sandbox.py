"""The demo environment: the agent's code runs in its own process, with no keys, and reaches the account only by API."""

from __future__ import annotations

import os
from datetime import date

import pytest

from loopy.demo.apis import DEFAULT_PAGE_LIMIT, FAILED_PREFIX, SUCCESS_OUTPUT, api_doc
from loopy.demo.contract import differences
from loopy.demo.fake_todoist import FakeTodoistEnvironment
from loopy.demo.sandbox import worker_environment
from loopy.demo.tasks import BY_ID

TODAY = date.today()
LOGIN = ('p = {a["account_name"]: a["password"] for a in apis.supervisor.show_account_passwords()}\n'
         'token = apis.todoist.login(username=apis.supervisor.show_profile()["email"], '
         'password=p["todoist"])["access_token"]')


@pytest.fixture
def env():
    environment = FakeTodoistEnvironment(today=TODAY)
    environment.reset(BY_ID["reschedule_1"].seed(TODAY))
    yield environment
    environment.close()


def failed(output: str) -> bool:
    return output.startswith(FAILED_PREFIX)


# ------------------------------------------------------------------------------------------------ isolation

def test_the_worker_gets_no_keys(monkeypatch):
    monkeypatch.setenv("NEBIUS_API_KEY", "not-a-real-key")
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-real-key")
    passed = worker_environment()
    assert set(passed) <= {"SYSTEMROOT", "WINDIR"}
    assert "not-a-real-key" not in passed.values()


def test_the_worker_is_another_process(env):
    assert env.execute("print(1)").output == "1"
    assert env._process is not None and env._process.pid != os.getpid()


@pytest.mark.parametrize("code", [
    "import os", "import sys", "import subprocess", "import socket", "import urllib.request", "import string",
    "import operator", "import typing", "import importlib", "from . import x",
])
def test_imports_outside_the_list_are_refused(env, code):
    out = env.execute(code).output
    assert failed(out) and ("not available here" in out or "ImportError" in out)


@pytest.mark.parametrize("code", [
    "x = ().__class__", "x = __builtins__", "x = __import__('os')", "g = (i for i in [1]); f = g.gi_frame",
    "x = apis._apps", "x = type(apis).mro()",
])
def test_paths_into_python_internals_are_refused(env, code):
    out = env.execute(code).output
    assert failed(out) and "CodeRefused" in out and "not allowed here" in out


@pytest.mark.parametrize("name", ["open", "eval", "exec", "compile", "getattr", "setattr", "globals", "vars", "input"])
def test_dangerous_builtins_are_gone(env, name):
    out = env.execute(f"{name}('x')").output
    assert failed(out) and "NameError" in out


def test_only_listed_apis_are_served(env):
    assert "404" in env.execute("apis.todoist.complete_task()").output  # a supervisor API, not a todoist one
    assert "404" in env.execute("apis.files.read()").output
    assert "404" in env.execute("apis.todoist.reset({})").output  # a backend method, not an API


def test_a_step_that_never_stops_is_stopped(env):
    env.timeout_seconds = 0.5
    out = env.execute("while True:\n    pass").output
    assert failed(out) and "TimeoutError" in out
    assert env.execute("print(2)").output == "2"  # the same worker goes on


def test_a_stuck_worker_is_killed_and_the_account_keeps_its_changes(env):
    env.execute(LOGIN)
    env.execute("t = apis.todoist.show_tasks(access_token=token)[0]\n"
                "apis.todoist.update_task(access_token=token, task_id=t['task_id'], description='changed')")
    env.timeout_seconds, env.grace_seconds = 0.5, 0.5
    out = env.execute("import time\ntime.sleep(30)").output  # a C call: only killing the worker ends it
    assert failed(out) and "variables it defined are gone" in out
    assert any(task["description"] == "changed" for task in env.read_state()["tasks"])
    assert "NameError" in env.execute("print(token)").output  # a new worker, without the old variables
    assert env.execute("print(3)").output == "3"


def test_raising_systemexit_does_not_end_the_worker(env):
    assert failed(env.execute("raise SystemExit(1)").output)
    assert env.execute("print(4)").output == "4"


# ------------------------------------------------------------------------------------------------ behavior

def test_paging_and_errors_tell_the_agent_what_to_do(env):
    assert env.execute(LOGIN).output == SUCCESS_OUTPUT
    assert env.execute("print(len(apis.todoist.show_tasks(access_token=token)))").output == str(DEFAULT_PAGE_LIMIT)
    out = env.execute("t = apis.todoist.show_tasks(access_token=token)[0]\n"
                      "apis.todoist.update_task(access_token=token, task_id=t['task_id'], labels=['nope'])").output
    assert failed(out) and "create_label" in out and "apis.ApiError" in out
    assert "401" in env.execute("apis.todoist.show_tasks(access_token='wrong')").output
    out = env.execute("apis.todoist.update_task(access_token=token, task_id=t['task_id'], due_date='Dec 9')").output
    assert "YYYY-MM-DD" in out
    out = env.execute("apis.todoist.show_tasks(access_token=token, project='Home')").output
    assert failed(out) and "422" in out and "unexpected keyword argument 'project'" in out


def test_dates_are_sent_as_text(env):
    env.execute(LOGIN)
    out = env.execute("import datetime\nt = apis.todoist.show_tasks(access_token=token)[0]\n"
                      "apis.todoist.update_task(access_token=token, task_id=t['task_id'], "
                      "due_date=datetime.date(2030, 1, 2))\n"
                      "print(apis.todoist.show_task(access_token=token, task_id=t['task_id'])['due_date'])").output
    assert out == "2030-01-02"


def test_an_error_inside_a_function_shows_in_its_frame(env):
    env.execute("def workflow(apis, x):\n    return 1 / x")
    out = env.execute("workflow(apis, 0)").output
    assert failed(out) and "in workflow" in out and "ZeroDivisionError" in out


def test_complete_task_is_seen_and_printing_is_captured(env):
    result = env.execute("print('hi')\napis.supervisor.complete_task()")
    assert result.output == "hi" and result.task_completed


def test_api_docs_cover_every_api(env):
    doc = api_doc("todoist", "show_tasks")
    assert {p["name"] for p in doc["parameters"]} >= {"access_token", "project_id", "label", "page_index"}
    out = env.execute("print(apis.api_docs.show_api_descriptions(app_name='todoist'))").output
    assert "move_task" in out and "create_label" in out
    out = env.execute("print(apis.api_docs.show_api_doc(app_name='todoist', api_name='move_task')['parameters'])")
    assert "section_id" in out.output


def test_reset_starts_clean(env):
    env.execute(LOGIN)
    env.reset(BY_ID["reschedule_2"].seed(TODAY))
    assert differences(BY_ID["reschedule_2"].seed(TODAY), env.read_state()) == []
    assert not env.task_completed
    assert env.execute("print('token' in dir())").output == "False"
