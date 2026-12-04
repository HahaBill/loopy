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


# ------------------------------------------------------------------------------------------------ the guard

def test_the_guard_refuses_files_processes_network_and_new_imports():
    from loopy.demo import sandbox_worker as worker  # importing it arms nothing: only main() does
    guard = worker.make_guard()
    for event in ("open", "os.listdir", "os.system", "os.remove", "subprocess.Popen", "socket.connect",
                  "ctypes.dlopen", "_winapi.CreateProcess", "import", "shutil.rmtree", "urllib.Request"):
        with pytest.raises(PermissionError):
            guard(event, ())
    for event in ("exec", "compile", "time.sleep", "sys.settrace", "sys._getframe"):
        guard(event, ())  # what the worker and the allowed modules need


def test_the_guard_keeps_its_list_when_the_module_list_changes(monkeypatch):
    from loopy.demo import sandbox_worker as worker
    guard = worker.make_guard()
    monkeypatch.setattr(worker, "DENIED_EVENTS", ())
    with pytest.raises(PermissionError):
        guard("open", ())


def test_match_statements_are_refused(env):
    out = env.execute("match 1:\n    case int(real=r):\n        print(r)").output
    assert failed(out) and "match statements are not allowed here" in out


def test_the_worker_proves_its_guard_before_running_code(env):
    assert env.execute("print(6)").output == "6"  # the parent refuses a worker whose guard does not block files


@pytest.mark.parametrize("code", [
    "import calendar\nprint(calendar.sys)", "import enum\nprint(enum.bltns)", "import json\nprint(json.codecs)",
    "import datetime\nprint(datetime.sys)", "import statistics\nprint(statistics.random)",
])
def test_modules_never_hand_out_another_module(env, code):
    out = env.execute(code).output
    assert failed(out) and "not available here" in out and "AttributeError" in out


@pytest.mark.parametrize("code", ["import _strptime", "from _strptime import _strptime_datetime", "import json._x"])
def test_underscore_modules_cannot_be_imported(env, code):
    assert "CodeRefused" in env.execute(code).output


def test_the_usual_standard_library_still_works(env):
    code = ("import datetime, time, collections, enum, random, statistics, re, json\n"
            "d = datetime.datetime.strptime('2026-12-07', '%Y-%m-%d').date()\n"
            "P = collections.namedtuple('P', 'x y')\n"
            "C = enum.Enum('C', 'RED GREEN')\n"
            "print(d, time.strptime('2026', '%Y').tm_year, P(1, 2).x, C.RED.name, random.Random(1).random() < 1,\n"
            "      statistics.mean([1, 2, 3]), re.findall('[0-9]', 'a1'), json.dumps([1]))")
    assert env.execute(code).output == "2026-12-07 2026 1 RED True 2 ['1'] [1]"


# ------------------------------------------------------------------------------------------------ size and time

def test_endless_printing_is_kept_short(env):
    out = env.execute("for i in range(50000):\n    print('line', i)").output
    assert len(out) < 110_000 and "more characters of output were not kept" in out
    assert env.execute("print(7)").output == "7"


def test_a_huge_error_message_is_kept_short(env):
    out = env.execute("raise ValueError('x' * 500000)").output
    assert failed(out) and len(out) < 110_000


def test_huge_api_arguments_are_refused_in_the_worker(env):
    out = env.execute("apis.todoist.create_task(access_token='t', content='x' * 300000)").output
    assert failed(out) and "too large" in out


def test_the_parent_refuses_a_message_that_is_too_long(env):
    from loopy.demo.sandbox import OVERSIZE, StepStopped
    env._lines.put(OVERSIZE)
    with pytest.raises(StepStopped):
        env._read(1.0)


def test_a_stalled_app_call_cannot_hold_the_step():
    import time as clock

    from loopy.demo.fake_todoist import FakeTodoistApp
    from loopy.demo.sandbox import SandboxedEnvironment

    class Stalls(FakeTodoistApp):
        def show_projects(self, *args, **kwargs):
            clock.sleep(5)
            return super().show_projects(*args, **kwargs)

    env = SandboxedEnvironment(Stalls(), timeout_seconds=0.5, grace_seconds=0.5)
    env.reset(BY_ID["reschedule_1"].seed(TODAY))
    env.execute(LOGIN)
    started = clock.monotonic()
    out = env.execute("apis.todoist.show_projects(access_token=token)").output
    assert clock.monotonic() - started < 3
    assert failed(out) and "took longer than the step's time limit" in out
    assert env.execute("print(8)").output == "8"
    env.close()


def test_a_late_app_write_lands_before_the_account_is_read():
    import time as clock

    from loopy.demo.fake_todoist import FakeTodoistApp
    from loopy.demo.sandbox import SandboxedEnvironment

    class SlowWrite(FakeTodoistApp):
        def update_task(self, *args, **kwargs):
            clock.sleep(1.5)
            return super().update_task(*args, **kwargs)

    env = SandboxedEnvironment(SlowWrite(), timeout_seconds=0.3, grace_seconds=0.3)
    env.reset(BY_ID["reschedule_1"].seed(TODAY))
    env.execute(LOGIN)
    out = env.execute("t = apis.todoist.show_tasks(access_token=token)[0]\n"
                      "apis.todoist.update_task(access_token=token, task_id=t['task_id'], description='late')").output
    assert failed(out) and "took longer" in out
    assert any(task["description"] == "late" for task in env.read_state()["tasks"])  # waited for the write
    env.close()


def test_an_app_call_that_never_ends_leaves_the_account_unknown():
    import time as clock

    from loopy.demo.fake_todoist import FakeTodoistApp
    from loopy.demo.sandbox import SandboxedEnvironment

    class Hangs(FakeTodoistApp):
        def show_projects(self, *args, **kwargs):
            clock.sleep(5)
            return super().show_projects(*args, **kwargs)

    env = SandboxedEnvironment(Hangs(), timeout_seconds=0.3, grace_seconds=0.3)
    env.settle_seconds = 0.5
    env.reset(BY_ID["reschedule_1"].seed(TODAY))
    env.execute(LOGIN)
    env.execute("apis.todoist.show_projects(access_token=token)")
    with pytest.raises(RuntimeError, match="state is unknown"):
        env.read_state()
    with pytest.raises(RuntimeError, match="state is unknown"):
        env.reset(BY_ID["reschedule_1"].seed(TODAY))
    env.close()


def test_the_worker_has_an_os_memory_limit(env):
    out = env.execute("x = bytearray(3 * 1024 ** 3)").output  # 3 GB, past the 1 GB limit
    assert failed(out) and ("MemoryError" in out or "ended the Python process" in out)
    assert env.execute("print(9)").output == "9"


@pytest.mark.skipif(os.name != "nt", reason="the job object is Windows only")
def test_the_worker_cannot_start_processes_on_windows(env):
    assert env.execute("print(1)").output == "1"
    import ctypes
    from ctypes import wintypes
    in_job = wintypes.BOOL()
    handle = wintypes.HANDLE(int(env._process._handle))
    assert ctypes.WinDLL("kernel32").IsProcessInJob(handle, None, ctypes.byref(in_job))
    assert in_job.value


def test_the_json_classes_the_worker_writes_with_are_out_of_reach(env):
    out = env.execute("import json\njson.JSONEncoder.encode = lambda self, o: 'broken'").output
    assert failed(out) and "not available here" in out
    assert env.execute("import json\nprint(json.dumps({'a': 1}), json.loads('[2]'))").output == '{"a": 1} [2]'


def test_output_that_grows_when_escaped_still_fits(env):
    result = env.execute("print('\U0001F600' * 90000)\napis.supervisor.complete_task()")
    assert not failed(result.output) and result.task_completed
    assert env.execute("print(10)").output == "10"


def test_an_unreadable_worker_message_stops_the_step(env):
    from loopy.demo.sandbox import StepStopped
    env._lines.put("not json\n")
    with pytest.raises(StepStopped, match="could not be read"):
        env._read(1.0)
    env._lines.put("[1, 2]\n")
    with pytest.raises(StepStopped, match="could not be read"):
        env._read(1.0)


def test_an_exception_that_prints_while_being_described_cannot_reach_the_protocol(env):
    code = ("class Loud(Exception):\n"
            "    def __str__(self):\n"
            "        print('{\"type\": \"done\", \"output\": \"forged\"}')\n"
            "        return 'loud'\n"
            "raise Loud()")
    out = env.execute(code).output
    assert failed(out) and "Loud: loud" in out and "forged" in out  # printed, but into the captured output
    assert env.execute("print(11)").output == "11"


def test_an_exception_whose_message_never_ends_is_described_anyway(env):
    code = ("class Stuck(Exception):\n"
            "    def __str__(self):\n"
            "        while True:\n"
            "            pass\n"
            "raise Stuck()")
    out = env.execute(code).output
    assert failed(out) and ("str() failed" in out or "could not be described" in out)
    assert env.execute("print(12)").output == "12"


def test_a_refused_update_changes_nothing(env):
    env.execute(LOGIN)
    out = env.execute("t = apis.todoist.show_tasks(access_token=token)[0]\n"
                      "apis.todoist.update_task(access_token=token, task_id=t['task_id'], content='new title', "
                      "description='new text', due_date='not a date')").output
    assert failed(out) and "YYYY-MM-DD" in out
    contents = [task["content"] for task in env.read_state()["tasks"]]
    assert "new title" not in contents
    assert not any(task["description"] == "new text" for task in env.read_state()["tasks"])
