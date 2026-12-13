"""What an app environment must provide for the demo, and the state format the checks read.

An environment is one throwaway account of one app, driven the way the agent drives AppWorld. For a real app only a
backend has to be written (the account's API methods, `reset` and `read_state`); loopy.demo.sandbox wraps it into an
environment and runs the agent's code in a separate process. The environment's interface:

    env.reset(seed)        empty the account, then create exactly what `seed` describes
    env.execute(code)      run one step of the agent's Python with `apis` defined; returns an object with
                           `.output` (str: what the code printed, or "Execution successful." when it printed
                           nothing, or "Execution failed." followed by the traceback) and `.task_completed`
                           (True once the code has called `apis.supervisor.complete_task()`)
    env.read_state()       the account as it is now, in the format below
    env.supervisor         the profile the agent's prompt names (first_name, last_name, email, phone_number)

Names stand for objects. A task is known by its project and its content, a section by its project and its name, so
the state of two runs can be compared although the app gives new ids each time. Ids never appear in the state.

State (and seed, which is the same without "meta"):

    {"meta":     {"app": "todoist", "today": "2026-12-07", "read_at": "<ISO time>", "source": "fake" | "todoist"},
     "projects": [{"name": "Inbox"}, {"name": "Errands"}, ...],
     "sections": [{"project": "Home", "name": "Waiting on others"}, ...],
     "labels":   [{"name": "urgent"}, ...],
     "tasks":    [{"project": "Errands", "section": null, "content": "Buy stamps", "description": "",
                   "labels": ["urgent"], "due": "2026-12-07"}, ...]}

`due` is a date (YYYY-MM-DD) or null. Labels on a task are names, in any order. Lists may come in any order.
"""

from __future__ import annotations

import re
from typing import Any

SEED_KEYS = ("projects", "sections", "labels", "tasks")
STATE_KEYS = ("meta",) + SEED_KEYS
TASK_KEYS = {"project", "section", "content", "description", "labels", "due"}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

SUPERVISOR = {"first_name": "Alex", "last_name": "Rivera", "email": "alex.rivera@loopy-demo.test",
              "phone_number": "5550100"}


class StateError(ValueError):
    pass


def validate_state(state: dict[str, Any], *, seed: bool = False) -> None:
    """Raise StateError with a plain message if `state` does not follow the format above."""
    keys = SEED_KEYS if seed else STATE_KEYS
    missing = [key for key in keys if key not in state]
    if missing:
        raise StateError(f"missing top-level keys: {missing}")
    if not seed:
        meta = state["meta"]
        if not isinstance(meta, dict) or not _DATE.match(str(meta.get("today", ""))):
            raise StateError('meta must be a dict with "today" as YYYY-MM-DD')
    projects = [project.get("name") for project in state["projects"]]
    if len(projects) != len(set(projects)):
        raise StateError(f"project names must be unique: {projects}")
    if "Inbox" not in projects:
        raise StateError('there must be a project named "Inbox"')
    sections = {(section.get("project"), section.get("name")) for section in state["sections"]}
    for project, _ in sections:
        if project not in projects:
            raise StateError(f"section in an unknown project: {project}")
    labels = {label.get("name") for label in state["labels"]}
    for task in state["tasks"]:
        if set(task) != TASK_KEYS:
            raise StateError(f"a task must have exactly the keys {sorted(TASK_KEYS)}: {sorted(task)}")
        if task["project"] not in projects:
            raise StateError(f"task {task['content']!r} is in an unknown project {task['project']!r}")
        if task["section"] is not None and (task["project"], task["section"]) not in sections:
            raise StateError(f"task {task['content']!r} is in an unknown section {task['section']!r}")
        if task["due"] is not None and not _DATE.match(str(task["due"])):
            raise StateError(f"task {task['content']!r} has a due date that is not YYYY-MM-DD: {task['due']!r}")
        if not isinstance(task["labels"], list) or not set(task["labels"]) <= labels:
            raise StateError(f"task {task['content']!r} has labels that are not in the label list: {task['labels']}")


# ---------------------------------------------------------------------------------------------- helpers for checks

def tasks_in(state: dict[str, Any], project: str) -> list[dict[str, Any]]:
    return [task for task in state["tasks"] if task["project"] == project]


def find_tasks(state: dict[str, Any], project: str, content: str) -> list[dict[str, Any]]:
    return [task for task in state["tasks"] if task["project"] == project and task["content"] == content]


def same_task(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Equal in every field, labels compared as sets."""
    return (all(a[key] == b[key] for key in TASK_KEYS - {"labels"})
            and set(a["labels"]) == set(b["labels"]))


def task_keys(state: dict[str, Any]) -> list[tuple[str, str]]:
    """(project, content) of every task, sorted, duplicates kept: equal lists mean no task was added or deleted."""
    return sorted((task["project"], task["content"]) for task in state["tasks"])


def normalized(state: dict[str, Any]) -> dict[str, list[Any]]:
    """The seed part of a state with every list in a fixed order, so two states compare with ==."""
    def key(item: dict[str, Any]) -> str:
        return repr(sorted((k, sorted(v) if isinstance(v, list) else v) for k, v in item.items()))

    out: dict[str, list[Any]] = {}
    for name in SEED_KEYS:
        items = [dict(item, labels=sorted(item["labels"])) if name == "tasks" else dict(item)
                 for item in state.get(name, [])]
        out[name] = sorted(items, key=key)
    return out


def differences(expected: dict[str, Any], actual: dict[str, Any], limit: int = 10) -> list[str]:
    """What `actual` has or lacks compared with `expected` (seed parts only), as plain lines."""
    a, b = normalized(expected), normalized(actual)
    lines: list[str] = []
    def beyond(items: list, other: list) -> list:
        """The items that `other` does not account for, one for one, so a second copy of an item counts."""
        left, out = list(other), []
        for item in items:
            if item in left:
                left.remove(item)
            else:
                out.append(item)
        return out

    for name in SEED_KEYS:
        missing, extra = beyond(a[name], b[name]), beyond(b[name], a[name])
        lines += [f"{name}: missing {item}" for item in missing] + [f"{name}: unexpected {item}" for item in extra]
    return lines[:limit]
