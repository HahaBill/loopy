"""An in-memory to-do app with the demo's interface: the reference for the real Todoist adapter, and the test bed.

The agent sees three apps through `apis`, as in AppWorld: `api_docs` (how to find the other APIs), `supervisor` (the
user's profile and passwords, and `complete_task`) and `todoist`. The real adapter must offer the same APIs with the
same parameters and return shapes (`TODOIST_APIS` below is the list); then a function built against one runs on the
other, and `experiments/demo/acceptance.py` proves the adapter does what this fake does.

The code the agent writes runs with a restricted set of builtins and modules and a time limit. That keeps a test
from touching the machine by accident. It is not a security boundary: the real adapter must run agent code in its own
process, with nothing in reach but a throwaway account.
"""

from __future__ import annotations

import builtins
import contextlib
import io
import itertools
import linecache
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from loopy.demo.contract import SUPERVISOR, validate_state

PASSWORD = "demo-pass-41"
DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT = 5, 20
SUCCESS_OUTPUT = "Execution successful."
FAILED_PREFIX = "Execution failed."  # must match loopy.agent.react.EXECUTION_FAILED_PREFIX


class ApiError(Exception):
    """What the app answers when a call is wrong. The message says what to fix."""


ApiError.__module__ = "apis"  # tracebacks show "apis.ApiError: ...", not this file's path


# ------------------------------------------------------------------------------------------------ the API list

def _p(name: str, kind: str, description: str, required: bool = True, default: Any = None) -> dict[str, Any]:
    return {"name": name, "type": kind, "required": required, "default": default, "description": description}


_TOKEN = _p("access_token", "string", "From todoist.login.")
_PAGE = [_p("page_index", "integer", "Which page of results, starting at 0.", False, 0),
         _p("page_limit", "integer", f"Results per page, at most {MAX_PAGE_LIMIT}.", False, DEFAULT_PAGE_LIMIT)]
_TASK = {"task_id": "integer", "content": "string", "description": "string", "project_id": "integer",
         "section_id": "integer or null", "labels": ["string"], "due_date": "string YYYY-MM-DD or null"}

TODOIST_APIS: dict[str, dict[str, Any]] = {
    "login": {"description": "Log in to Todoist and get an access token for the other APIs.",
              "parameters": [_p("username", "string", "The account's email address."),
                             _p("password", "string", "The account's password.")],
              "success": {"access_token": "string"}},
    "show_projects": {"description": "List your projects, including the Inbox. Paged.",
                      "parameters": [_TOKEN] + _PAGE,
                      "success": [{"project_id": "integer", "name": "string"}]},
    "show_sections": {"description": "List the sections of one project. Paged.",
                      "parameters": [_TOKEN, _p("project_id", "integer", "The project.")] + _PAGE,
                      "success": [{"section_id": "integer", "project_id": "integer", "name": "string"}]},
    "create_section": {"description": "Create a section in a project.",
                       "parameters": [_TOKEN, _p("project_id", "integer", "The project."),
                                      _p("name", "string", "The section's name.")],
                       "success": {"message": "string", "section_id": "integer"}},
    "show_labels": {"description": "List your labels. Paged.",
                    "parameters": [_TOKEN] + _PAGE,
                    "success": [{"label_id": "integer", "name": "string"}]},
    "create_label": {"description": "Create a label. A task can only carry labels that exist.",
                     "parameters": [_TOKEN, _p("name", "string", "The label's name.")],
                     "success": {"message": "string", "label_id": "integer"}},
    "show_tasks": {"description": "List open tasks, optionally only those of one project, one section or with one "
                                  "label. Paged.",
                   "parameters": [_TOKEN, _p("project_id", "integer", "Only this project.", False),
                                  _p("section_id", "integer", "Only this section.", False),
                                  _p("label", "string", "Only tasks carrying this label name.", False)] + _PAGE,
                   "success": [_TASK]},
    "show_task": {"description": "Show one task.",
                  "parameters": [_TOKEN, _p("task_id", "integer", "The task.")],
                  "success": _TASK},
    "create_task": {"description": "Create a task. Without project_id it goes to the Inbox.",
                    "parameters": [_TOKEN, _p("content", "string", "The task's title."),
                                   _p("project_id", "integer", "The project.", False),
                                   _p("section_id", "integer", "A section of that project.", False),
                                   _p("description", "string", "Longer text under the title.", False, ""),
                                   _p("due_date", "string", "YYYY-MM-DD.", False),
                                   _p("labels", "list[string]", "Label names; each must exist.", False)],
                    "success": {"message": "string", "task_id": "integer"}},
    "update_task": {"description": "Change a task's title, description, due date or labels. Only the fields you pass "
                                   "change. labels replaces the whole list.",
                    "parameters": [_TOKEN, _p("task_id", "integer", "The task."),
                                   _p("content", "string", "New title.", False),
                                   _p("description", "string", "New description.", False),
                                   _p("due_date", "string", "New due date, YYYY-MM-DD.", False),
                                   _p("labels", "list[string]", "The new full list of label names.", False)],
                    "success": {"message": "string"}},
    "move_task": {"description": "Move a task to a section (and so to that section's project), or to a project "
                                 "outside any section.",
                  "parameters": [_TOKEN, _p("task_id", "integer", "The task."),
                                 _p("project_id", "integer", "Move to this project, outside sections.", False),
                                 _p("section_id", "integer", "Move into this section.", False)],
                  "success": {"message": "string"}},
    "delete_task": {"description": "Delete a task for good.",
                    "parameters": [_TOKEN, _p("task_id", "integer", "The task.")],
                    "success": {"message": "string"}},
}

SUPERVISOR_APIS: dict[str, dict[str, Any]] = {
    "show_profile": {"description": "Show your supervisor's name, email and phone number.", "parameters": [],
                     "success": {"first_name": "string", "last_name": "string", "email": "string",
                                 "phone_number": "string"}},
    "show_account_passwords": {"description": "Show your supervisor's app account passwords.", "parameters": [],
                               "success": [{"account_name": "string", "password": "string"}]},
    "complete_task": {"description": "Mark the assigned task as done. Pass answer if the task asks for information. "
                                     'Pass status="fail" to give up.',
                      "parameters": [_p("answer", "any", "The answer, if the task asks for one.", False),
                                     _p("status", "string", '"success" or "fail".', False, "success")],
                      "success": {"message": "string"}},
}

API_DOCS_APIS: dict[str, dict[str, Any]] = {
    "show_app_descriptions": {"description": "List the apps you can use.", "parameters": [],
                              "success": [{"name": "string", "description": "string"}]},
    "show_api_descriptions": {"description": "List the APIs of one app.",
                              "parameters": [_p("app_name", "string", "The app.")], "success": ["string"]},
    "show_api_doc": {"description": "Show one API's parameters and what it returns.",
                     "parameters": [_p("app_name", "string", "The app."), _p("api_name", "string", "The API.")],
                     "success": {"app_name": "string", "api_name": "string", "description": "string",
                                 "parameters": "list", "response_schemas": "dict"}},
}

APPS = {"api_docs": ("An app to search and explore API documentation.", API_DOCS_APIS),
        "supervisor": ("An app to access your supervisor's personal information and account passwords, and to "
                       "mark the assigned task done.", SUPERVISOR_APIS),
        "todoist": ("A to-do app: projects, sections, labels, and tasks with descriptions and due dates.",
                    TODOIST_APIS)}


def api_doc(app_name: str, api_name: str) -> dict[str, Any]:
    if app_name not in APPS:
        raise ApiError(f"404: no app named {app_name!r}; see api_docs.show_app_descriptions()")
    apis = APPS[app_name][1]
    if api_name not in apis:
        raise ApiError(f"404: app {app_name!r} has no API named {api_name!r}; "
                       f"see api_docs.show_api_descriptions(app_name={app_name!r})")
    spec = apis[api_name]
    return {"app_name": app_name, "api_name": api_name, "description": spec["description"],
            "parameters": spec["parameters"],
            "response_schemas": {"success": spec["success"], "failure": {"message": "string"}}}


# ------------------------------------------------------------------------------------------------ the app

@dataclass
class _Task:
    task_id: int
    project_id: int
    section_id: int | None
    content: str
    description: str = ""
    labels: list[str] = field(default_factory=list)
    due: str | None = None


class FakeTodoistApp:
    """One account, in memory. Every API checks its token and its arguments the way the real adapter must."""

    def __init__(self) -> None:
        self._ids = itertools.count(1)
        self._tokens: set[str] = set()
        self.reset({"projects": [{"name": "Inbox"}], "sections": [], "labels": [], "tasks": []})

    # ---- setup and read-back, used by the harness, not by the agent
    def reset(self, seed: dict[str, Any]) -> None:
        validate_state(seed, seed=True)
        self.projects: dict[int, str] = {}
        self.sections: dict[int, tuple[int, str]] = {}
        self.labels: dict[int, str] = {}
        self.tasks: dict[int, _Task] = {}
        self._tokens.clear()
        for project in seed["projects"]:
            self.projects[next(self._ids)] = project["name"]
        for section in seed["sections"]:
            self.sections[next(self._ids)] = (self._project_id(section["project"]), section["name"])
        for label in seed["labels"]:
            self.labels[next(self._ids)] = label["name"]
        for task in seed["tasks"]:
            project_id = self._project_id(task["project"])
            section_id = None
            if task["section"] is not None:
                section_id = next(sid for sid, (pid, name) in self.sections.items()
                                  if pid == project_id and name == task["section"])
            task_id = next(self._ids)
            self.tasks[task_id] = _Task(task_id, project_id, section_id, task["content"], task["description"],
                                        list(task["labels"]), task["due"])

    def read_state(self, today: date, source: str = "fake") -> dict[str, Any]:
        def section_name(section_id: int | None) -> str | None:
            return None if section_id is None else self.sections[section_id][1]

        return {
            "meta": {"app": "todoist", "today": today.isoformat(),
                     "read_at": datetime.now().astimezone().isoformat(timespec="seconds"), "source": source},
            "projects": [{"name": name} for name in self.projects.values()],
            "sections": [{"project": self.projects[pid], "name": name} for pid, name in self.sections.values()],
            "labels": [{"name": name} for name in self.labels.values()],
            "tasks": [{"project": self.projects[t.project_id], "section": section_name(t.section_id),
                       "content": t.content, "description": t.description, "labels": sorted(t.labels),
                       "due": t.due} for t in self.tasks.values()],
        }

    # ---- helpers
    def _project_id(self, name: str) -> int:
        return next(pid for pid, project in self.projects.items() if project == name)

    def _check_token(self, access_token: Any) -> None:
        if access_token not in self._tokens:
            raise ApiError("401: access_token is missing or not valid; get one from todoist.login")

    @staticmethod
    def _page(items: list[Any], page_index: Any, page_limit: Any) -> list[Any]:
        if not isinstance(page_index, int) or page_index < 0:
            raise ApiError("422: page_index must be an integer of 0 or more")
        if not isinstance(page_limit, int) or not 1 <= page_limit <= MAX_PAGE_LIMIT:
            raise ApiError(f"422: page_limit must be an integer from 1 to {MAX_PAGE_LIMIT}")
        return items[page_index * page_limit:(page_index + 1) * page_limit]

    def _task(self, task_id: Any) -> _Task:
        if task_id not in self.tasks:
            raise ApiError(f"404: no task with task_id={task_id!r}")
        return self.tasks[task_id]

    def _need_project(self, project_id: Any) -> None:
        if project_id not in self.projects:
            raise ApiError(f"404: no project with project_id={project_id!r}")

    def _need_section(self, section_id: Any) -> None:
        if section_id not in self.sections:
            raise ApiError(f"404: no section with section_id={section_id!r}")

    def _need_labels(self, labels: Any) -> list[str]:
        if not isinstance(labels, list) or not all(isinstance(name, str) for name in labels):
            raise ApiError("422: labels must be a list of label names")
        unknown = [name for name in labels if name not in self.labels.values()]
        if unknown:
            raise ApiError(f"422: these labels do not exist: {unknown}; create them first with todoist.create_label")
        return list(dict.fromkeys(labels))

    @staticmethod
    def _need_date(value: Any) -> str:
        try:
            return date.fromisoformat(value).isoformat()
        except (TypeError, ValueError):
            raise ApiError(f"422: due_date must be a date as YYYY-MM-DD, got {value!r}") from None

    def _task_view(self, t: _Task) -> dict[str, Any]:
        return {"task_id": t.task_id, "content": t.content, "description": t.description, "project_id": t.project_id,
                "section_id": t.section_id, "labels": list(t.labels), "due_date": t.due}

    # ---- todoist APIs
    def login(self, username: str, password: str) -> dict[str, Any]:
        if username != SUPERVISOR["email"] or password != PASSWORD:
            raise ApiError("401: wrong username or password")
        token = f"tok-{next(self._ids)}"
        self._tokens.add(token)
        return {"access_token": token}

    def show_projects(self, access_token: str, page_index: int = 0, page_limit: int = DEFAULT_PAGE_LIMIT):
        self._check_token(access_token)
        items = [{"project_id": pid, "name": name} for pid, name in self.projects.items()]
        return self._page(items, page_index, page_limit)

    def show_sections(self, access_token: str, project_id: int, page_index: int = 0,
                      page_limit: int = DEFAULT_PAGE_LIMIT):
        self._check_token(access_token)
        self._need_project(project_id)
        items = [{"section_id": sid, "project_id": pid, "name": name}
                 for sid, (pid, name) in self.sections.items() if pid == project_id]
        return self._page(items, page_index, page_limit)

    def create_section(self, access_token: str, project_id: int, name: str):
        self._check_token(access_token)
        self._need_project(project_id)
        if not isinstance(name, str) or not name.strip():
            raise ApiError("422: name must be a non-empty string")
        section_id = next(self._ids)
        self.sections[section_id] = (project_id, name)
        return {"message": "Section created.", "section_id": section_id}

    def show_labels(self, access_token: str, page_index: int = 0, page_limit: int = DEFAULT_PAGE_LIMIT):
        self._check_token(access_token)
        items = [{"label_id": lid, "name": name} for lid, name in self.labels.items()]
        return self._page(items, page_index, page_limit)

    def create_label(self, access_token: str, name: str):
        self._check_token(access_token)
        if not isinstance(name, str) or not name.strip():
            raise ApiError("422: name must be a non-empty string")
        if name in self.labels.values():
            raise ApiError(f"409: a label named {name!r} already exists")
        label_id = next(self._ids)
        self.labels[label_id] = name
        return {"message": "Label created.", "label_id": label_id}

    def show_tasks(self, access_token: str, project_id: int | None = None, section_id: int | None = None,
                   label: str | None = None, page_index: int = 0, page_limit: int = DEFAULT_PAGE_LIMIT):
        self._check_token(access_token)
        if project_id is not None:
            self._need_project(project_id)
        if section_id is not None:
            self._need_section(section_id)
        items = [self._task_view(t) for t in self.tasks.values()
                 if (project_id is None or t.project_id == project_id)
                 and (section_id is None or t.section_id == section_id)
                 and (label is None or label in t.labels)]
        return self._page(items, page_index, page_limit)

    def show_task(self, access_token: str, task_id: int):
        self._check_token(access_token)
        return self._task_view(self._task(task_id))

    def create_task(self, access_token: str, content: str, project_id: int | None = None,
                    section_id: int | None = None, description: str = "", due_date: str | None = None,
                    labels: list[str] | None = None):
        self._check_token(access_token)
        if not isinstance(content, str) or not content.strip():
            raise ApiError("422: content must be a non-empty string")
        if project_id is None:
            project_id = self._project_id("Inbox")
        self._need_project(project_id)
        if section_id is not None:
            self._need_section(section_id)
            if self.sections[section_id][0] != project_id:
                raise ApiError("422: that section is not in that project")
        task_id = next(self._ids)
        self.tasks[task_id] = _Task(task_id, project_id, section_id, content, str(description or ""),
                                    self._need_labels(labels or []),
                                    None if due_date is None else self._need_date(due_date))
        return {"message": "Task created.", "task_id": task_id}

    def update_task(self, access_token: str, task_id: int, content: str | None = None,
                    description: str | None = None, due_date: str | None = None, labels: list[str] | None = None):
        self._check_token(access_token)
        t = self._task(task_id)
        if content is not None:
            if not isinstance(content, str) or not content.strip():
                raise ApiError("422: content must be a non-empty string")
            t.content = content
        if description is not None:
            t.description = str(description)
        if due_date is not None:
            t.due = self._need_date(due_date)
        if labels is not None:
            t.labels = self._need_labels(labels)
        return {"message": "Task updated."}

    def move_task(self, access_token: str, task_id: int, project_id: int | None = None,
                  section_id: int | None = None):
        self._check_token(access_token)
        t = self._task(task_id)
        if section_id is not None:
            self._need_section(section_id)
            if project_id is not None and self.sections[section_id][0] != project_id:
                raise ApiError("422: that section is not in that project")
            t.project_id, t.section_id = self.sections[section_id][0], section_id
        elif project_id is not None:
            self._need_project(project_id)
            t.project_id, t.section_id = project_id, None
        else:
            raise ApiError("422: pass project_id or section_id")
        return {"message": "Task moved."}

    def delete_task(self, access_token: str, task_id: int):
        self._check_token(access_token)
        self._task(task_id)
        del self.tasks[task_id]
        return {"message": "Task deleted."}


# ------------------------------------------------------------------------------------------------ what the agent sees

class _App:
    """`apis.<app>`: only the APIs on the app's list are reachable."""

    def __init__(self, name: str, calls: dict[str, Callable[..., Any]]) -> None:
        self._name, self._calls = name, calls

    def __getattr__(self, api_name: str) -> Callable[..., Any]:
        if api_name.startswith("_") or api_name not in self._calls:
            raise ApiError(f"404: app {self._name!r} has no API named {api_name!r}; "
                           f"see api_docs.show_api_descriptions(app_name={self._name!r})")
        return self._calls[api_name]

    def __dir__(self) -> list[str]:
        return sorted(self._calls)


class _Apis:
    def __init__(self, apps: dict[str, _App]) -> None:
        self._apps = apps

    def __getattr__(self, app_name: str) -> _App:
        if app_name.startswith("_") or app_name not in self._apps:
            raise ApiError(f"404: no app named {app_name!r}; see api_docs.show_app_descriptions()")
        return self._apps[app_name]

    def __dir__(self) -> list[str]:
        return sorted(self._apps)


ALLOWED_MODULES = {"datetime", "json", "re", "math", "collections", "itertools", "functools", "calendar", "time",
                   "random", "string", "statistics", "decimal", "fractions", "typing", "dataclasses", "copy",
                   "zoneinfo", "operator", "textwrap", "heapq", "bisect", "enum", "pprint"}
BLOCKED_BUILTINS = {"open", "exec", "eval", "compile", "input", "breakpoint", "help", "exit", "quit", "globals",
                    "locals", "vars", "memoryview", "__import__"}


def _guarded_import(name: str, globals_: Any = None, locals_: Any = None, fromlist: Any = (), level: int = 0):
    if level != 0 or name.split(".")[0] not in ALLOWED_MODULES:
        raise ImportError(f"module {name!r} is not available here; use the standard library modules for dates, "
                          "text and math, and the apps through `apis`")
    return builtins.__import__(name, globals_, locals_, fromlist, level)


@dataclass
class Execution:
    output: str
    task_completed: bool


class FakeTodoistEnvironment:
    """The demo environment on the in-memory app: reset, execute, read_state, supervisor."""

    def __init__(self, today: date | None = None, timeout_seconds: float = 30.0) -> None:
        self.app = FakeTodoistApp()
        self.supervisor = dict(SUPERVISOR)
        self.today = today or date.today()
        self.timeout_seconds = timeout_seconds
        self._cells = itertools.count(1)
        self._fresh_namespace()

    def _fresh_namespace(self) -> None:
        self.task_completed, self.answer, self.status = False, None, None
        safe = {name: getattr(builtins, name) for name in dir(builtins) if name not in BLOCKED_BUILTINS}
        safe["__import__"] = _guarded_import
        self.namespace: dict[str, Any] = {"__builtins__": safe, "__name__": "__main__", "apis": self._apis()}

    def _apis(self) -> _Apis:
        app = self.app

        def complete_task(answer: Any = None, status: str = "success") -> dict[str, str]:
            if status not in ("success", "fail"):
                raise ApiError('422: status must be "success" or "fail"')
            self.task_completed, self.answer, self.status = True, answer, status
            return {"message": "Marked the active task complete."}

        docs = {"show_app_descriptions": lambda: [{"name": name, "description": text}
                                                  for name, (text, _) in APPS.items()],
                "show_api_descriptions": lambda app_name: [f"{name} : {spec['description']}"
                                                           for name, spec in APPS[app_name][1].items()]
                if app_name in APPS else api_doc(app_name, ""),
                "show_api_doc": api_doc}
        supervisor = {"show_profile": lambda: dict(self.supervisor),
                      "show_account_passwords": lambda: [{"account_name": "todoist", "password": PASSWORD}],
                      "complete_task": complete_task}
        todoist = {name: getattr(app, name) for name in TODOIST_APIS}
        return _Apis({"api_docs": _App("api_docs", docs), "supervisor": _App("supervisor", supervisor),
                      "todoist": _App("todoist", todoist)})

    def reset(self, seed: dict[str, Any]) -> None:
        self.app.reset(seed)
        self._fresh_namespace()

    def read_state(self) -> dict[str, Any]:
        return self.app.read_state(self.today)

    def execute(self, code: str) -> Execution:
        filename = f"<cell {next(self._cells)}>"
        linecache.cache[filename] = (len(code), None, code.splitlines(True), filename)
        buffer = io.StringIO()
        deadline = time.monotonic() + self.timeout_seconds
        previous = sys.gettrace()

        def tracer(frame: Any, event: str, arg: Any) -> Any:
            if time.monotonic() > deadline:
                raise TimeoutError(f"the code ran longer than {self.timeout_seconds:g} seconds")
            return tracer

        try:
            compiled = compile(code, filename, "exec")
            with contextlib.redirect_stdout(buffer):
                sys.settrace(tracer)
                try:
                    exec(compiled, self.namespace)
                finally:
                    sys.settrace(previous)
        except BaseException as error:  # noqa: BLE001 - every failure of the agent's code goes back to the agent
            if isinstance(error, KeyboardInterrupt):
                raise
            frames = [frame for frame in traceback.extract_tb(error.__traceback__)
                      if frame.filename.startswith("<cell")]
            text = "Traceback (most recent call last):\n" + "".join(traceback.format_list(frames))
            text += "".join(traceback.format_exception_only(type(error), error))
            printed = buffer.getvalue().rstrip()
            if printed:
                text += f"\nPrinted before the error:\n{printed}"
            return Execution(output=f"{FAILED_PREFIX} {text}".rstrip(), task_completed=self.task_completed)
        printed = buffer.getvalue().rstrip()
        return Execution(output=printed or SUCCESS_OUTPUT, task_completed=self.task_completed)
