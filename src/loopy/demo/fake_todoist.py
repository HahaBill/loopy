"""An in-memory Todoist account: the reference backend for the real adapter, and the test bed.

`FakeTodoistApp` implements every API in loopy.demo.apis.TODOIST_APIS the way the real adapter must: the same
parameters, the same return shapes, an `ApiError` that says what to fix. The real adapter is this class with its
storage replaced by calls to Todoist. `FakeTodoistEnvironment` puts it behind the sandbox, so the agent's code runs
in its own process here exactly as it will against the real account.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from loopy.demo.apis import (DEFAULT_PAGE_LIMIT, FAILED_PREFIX, MAX_PAGE_LIMIT, PASSWORD, SUCCESS_OUTPUT,  # noqa: F401
                             TODOIST_APIS, ApiError, api_doc)
from loopy.demo.contract import SUPERVISOR, validate_state
from loopy.demo.sandbox import SandboxedEnvironment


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
        # Every field is checked before any is written: a refused call changes nothing.
        if content is not None and (not isinstance(content, str) or not content.strip()):
            raise ApiError("422: content must be a non-empty string")
        due = None if due_date is None else self._need_date(due_date)
        names = None if labels is None else self._need_labels(labels)
        if content is not None:
            t.content = content
        if description is not None:
            t.description = str(description)
        if due is not None:
            t.due = due
        if names is not None:
            t.labels = names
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


class FakeTodoistEnvironment(SandboxedEnvironment):
    """The demo environment on the in-memory account. `app` is the account, for tests that change it directly."""

    def __init__(self, today: date | None = None, timeout_seconds: float = 30.0, grace_seconds: float = 5.0) -> None:
        super().__init__(FakeTodoistApp(), today=today, timeout_seconds=timeout_seconds, grace_seconds=grace_seconds)
        self.app = self.backend
