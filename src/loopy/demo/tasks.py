"""The demo tasks: three kinds of to-do chores, three versions of each, written for this demo (no AppWorld text).

As in the experiments, version 1 of a kind is where the teacher's help is built and versions 2 and 3 are where the
student uses it. Each version has its own start state (`seed`), its instruction, its checks and a reference solution.

The checks were written before any run. Code answers every check it can; the judge gets only what code cannot read
(what a written note means, how a description is laid out). A check never looks at what the agent said it did: it reads
the account after the run. "Leave everything else as it is" is checked too, since on a real account a stray change is
the costly mistake.

Dates are relative to the day of the run, so the same task can be run on any day.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable

from loopy.demo.contract import find_tasks, same_task, task_keys, tasks_in
from loopy.eval.demo_grade import Check

# ------------------------------------------------------------------------------------------------ the start state

# project -> (content, days from today or None, labels). Every project has overdue tasks, so the other projects'
# overdue tasks are there to be left alone.
WORLD: dict[str, list[tuple[str, int | None, list[str]]]] = {
    "Inbox": [("Call mom", 1, []), ("Look up flights for spring break", None, [])],
    "Errands": [("Return library books", -4, []), ("Pick up dry cleaning", -1, ["urgent"]),
                ("Renew car registration", -11, []), ("Buy stamps", 0, []), ("Get a haircut", 3, []),
                ("Drop off donations", 6, ["weekend"]), ("Order new glasses", None, [])],
    "Home": [("Fix the leaky faucet", -2, ["urgent"]), ("Change the air filter", -6, []),
             ("Pay the electric bill", -1, []), ("Water the plants", 0, []), ("Clean the gutters", 4, ["weekend"]),
             ("Deep clean the oven", 9, []), ("Sort the garage", None, ["waiting"])],
    "Work": [("Send the Q4 report", -3, ["urgent"]), ("Book the team offsite", -8, ["waiting"]),
             ("Reply to the vendor", -1, []), ("Prepare slides for Monday", 0, []), ("Update the roadmap", 2, []),
             ("Review the budget", 5, ["waiting"]), ("Plan the hiring loop", None, [])],
}
LABELS = ["urgent", "waiting", "weekend"]
DESCRIPTIONS = {("Errands", "Get a haircut"): "Ask for Sam.", ("Work", "Update the roadmap"): "Use the new template."}


def day(today: date, offset: int | None) -> str | None:
    return None if offset is None else (today + timedelta(days=offset)).isoformat()


def world(today: date, extra: tuple[tuple[str, str, int | None], ...] = (),
          labels_override: dict[tuple[str, str], list[str]] | None = None) -> dict[str, Any]:
    labels_override = labels_override or {}
    rows = [(project, content, offset, labels) for project, items in WORLD.items()
            for content, offset, labels in items]
    rows += [(project, content, offset, []) for project, content, offset in extra]
    return {
        "projects": [{"name": name} for name in WORLD],
        "sections": [],
        "labels": [{"name": name} for name in LABELS],
        "tasks": [{"project": project, "section": None, "content": content,
                   "description": DESCRIPTIONS.get((project, content), ""),
                   "labels": list(labels_override.get((project, content), labels)), "due": day(today, offset)}
                  for project, content, offset, labels in rows],
    }


WHEN = {0: "today", 1: "tomorrow", 2: "the day after tomorrow"}
UNTIL = {3: "three days from today", 5: "five days from today", 7: "a week from today"}

# The reference solutions share this start: log in, read every page, know today's date.
PRELUDE = '''from datetime import date, timedelta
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

projects = {p["name"]: p["project_id"] for p in every(apis.todoist.show_projects)}
today = date.today()
'''


@dataclass(frozen=True)
class DemoTask:
    family: str
    version: int
    instruction: str
    seed: Callable[[date], dict[str, Any]]
    checks: Callable[[date], list[Check]]
    reference: str  # a solution through `apis`, for the acceptance test of an environment; never shown to a model
    params: dict[str, Any] = field(default_factory=dict)

    @property
    def task_id(self) -> str:
        return f"{self.family}_{self.version}"


def _unchanged_except(seed: dict[str, Any], state: dict[str, Any], changed: set[tuple[str, str]]) -> bool:
    """Every seed task not in `changed` is still there exactly once and equal in every field."""
    for task in seed["tasks"]:
        key = (task["project"], task["content"])
        if key in changed:
            continue
        found = find_tasks(state, *key)
        if len(found) != 1 or not same_task(found[0], task):
            return False
    return True


def _same_structure(seed: dict[str, Any], state: dict[str, Any], labels_added: tuple[str, ...] = (),
                    sections_added: tuple[tuple[str, str], ...] = ()) -> bool:
    """No project, section or label added or removed, other than the ones the task itself may add."""
    def keeps(before: list, now: list, allowed: tuple) -> bool:
        return len(now) == len(set(now)) and set(before) <= set(now) <= set(before) | set(allowed)

    return (sorted(p["name"] for p in state["projects"]) == sorted(p["name"] for p in seed["projects"])
            and keeps([l["name"] for l in seed["labels"]], [l["name"] for l in state["labels"]], labels_added)
            and keeps([(x["project"], x["name"]) for x in seed["sections"]],
                      [(x["project"], x["name"]) for x in state["sections"]], sections_added))


# ------------------------------------------------------------------------------------------------ kind 1: reschedule

def reschedule(version: int, project: str, label: str, offset: int) -> DemoTask:
    instruction = (f"Some tasks in my {project} project in Todoist are overdue. Move each overdue one to "
                   f"{WHEN[offset]}, add the label \"{label}\" to it, and write in its description that it was "
                   f"moved because it was overdue. Leave everything else as it is.")

    def seed(today: date) -> dict[str, Any]:
        return world(today)

    def checks(today: date) -> list[Check]:
        start = seed(today)
        overdue = [t for t in tasks_in(start, project) if t["due"] is not None and t["due"] < today.isoformat()]
        names = [t["content"] for t in overdue]
        target = day(today, offset)
        changed = {(project, name) for name in names}

        def one(state: dict[str, Any], name: str) -> dict[str, Any] | None:
            found = find_tasks(state, project, name)
            return found[0] if len(found) == 1 else None

        def moved(state: dict[str, Any]) -> bool:
            return all((t := one(state, n)) is not None and t["due"] == target for n in names)

        def labeled(state: dict[str, Any]) -> bool:
            return all((t := one(state, n)) is not None and set(t["labels"]) == set(old["labels"]) | {label}
                       for n, old in zip(names, overdue))

        def noted(state: dict[str, Any]) -> bool:
            return all((t := one(state, n)) is not None and t["description"].strip() != old["description"].strip()
                       for n, old in zip(names, overdue))

        listed = ", ".join(f'"{n}"' for n in names)
        return [
            Check("moved", f"Are the {len(names)} overdue tasks in {project} ({listed}) now due {target}?", moved),
            Check("labeled", f"Does each of them now carry the label \"{label}\", with its other labels kept?",
                  labeled),
            Check("noted", "Was the description of each of them changed?", noted),
            Check("rest_unchanged", "Is every other task, in every project, exactly as it was (due date, labels, "
                                    "section, title, description), with no project, section or label added or "
                                    f"removed other than \"{label}\"?",
                  lambda s: _unchanged_except(start, s, changed) and _same_structure(start, s, (label,))),
            Check("no_tasks_added_or_deleted", "Is the list of tasks the same as before (none added or deleted)?",
                  lambda s: task_keys(s) == task_keys(start)),
            Check("notes_say_why", f"In the {project} project, does the description of each of the tasks {listed} "
                                   "say that the task was moved because it was overdue?", part="tasks"),
        ]

    reference = PRELUDE + f'''
P, LABEL, OFFSET = {project!r}, {label!r}, {offset!r}
target = (today + timedelta(days=OFFSET)).isoformat()
if LABEL not in [l["name"] for l in every(apis.todoist.show_labels)]:
    apis.todoist.create_label(access_token=token, name=LABEL)
for task in every(apis.todoist.show_tasks, project_id=projects[P]):
    if task["due_date"] and task["due_date"] < today.isoformat():
        note = "Moved to " + target + " because it was overdue."
        apis.todoist.update_task(access_token=token, task_id=task["task_id"], due_date=target,
                                 labels=task["labels"] + [LABEL],
                                 description=(task["description"] + "\\n" + note).strip())
apis.supervisor.complete_task()
'''
    return DemoTask("reschedule", version, instruction, seed, checks, reference,
                    {"project": project, "label": label, "offset": offset})


# ------------------------------------------------------------------------------------------------ kind 2: digest

def digest(version: int, project: str, title: str, offset: int, window: int,
           extra: tuple[tuple[str, int], ...]) -> DemoTask:
    instruction = (f"Create a task called \"{title}\" in my Todoist Inbox, due {WHEN[offset]}. In its description, "
                   f"list every task from my {project} project that is due between today and {UNTIL[window]}, both "
                   "days included: one task per line, with its due date. Leave everything else as it is.")

    def seed(today: date) -> dict[str, Any]:
        return world(today, extra=tuple((project, content, days) for content, days in extra))

    def checks(today: date) -> list[Check]:
        start = seed(today)
        low, high = today.isoformat(), day(today, window)
        inside = [t["content"] for t in tasks_in(start, project) if t["due"] is not None and low <= t["due"] <= high]
        outside = [t["content"] for t in start["tasks"] if t["content"] not in inside]
        due = day(today, offset)

        def made(state: dict[str, Any]) -> dict[str, Any] | None:
            found = find_tasks(state, "Inbox", title)
            return found[0] if len(found) == 1 else None

        def lists_inside(state: dict[str, Any]) -> bool:
            t = made(state)
            return t is not None and all(name.lower() in t["description"].lower() for name in inside)

        def leaves_out(state: dict[str, Any]) -> bool:
            t = made(state)
            return t is not None and not any(name.lower() in t["description"].lower() for name in outside)

        def nothing_else(state: dict[str, Any]) -> bool:  # copies of the new task are the "created" check's job
            return (_unchanged_except(start, state, set()) and _same_structure(start, state)
                    and [key for key in task_keys(state) if key != ("Inbox", title)] == task_keys(start))

        listed = ", ".join(f'"{n}"' for n in inside)
        return [
            Check("created", f"Is there exactly one task called \"{title}\" in the Inbox?",
                  lambda s: made(s) is not None),
            Check("due", f"Is it due {due}?", lambda s: (t := made(s)) is not None and t["due"] == due),
            Check("lists_the_right_tasks", f"Does its description name every {project} task due from {low} to "
                                           f"{high}: {listed}?", lists_inside),
            Check("leaves_out_the_rest", "Does it leave out every other task (overdue, later, undated, or in another "
                                         "project)?", leaves_out),
            Check("rest_unchanged", "Is everything else exactly as it was, with no other task, project, section or "
                                    "label added or deleted?", nothing_else),
            Check("one_per_line_with_date", f"In the description of the task \"{title}\", is each listed task on a "
                                            "line of its own, together with its due date?", part="tasks"),
        ]

    reference = PRELUDE + f'''
P, TITLE, OFFSET, WINDOW = {project!r}, {title!r}, {offset!r}, {window!r}
end = (today + timedelta(days=WINDOW)).isoformat()
rows = sorted((t["due_date"], t["content"]) for t in every(apis.todoist.show_tasks, project_id=projects[P])
              if t["due_date"] and today.isoformat() <= t["due_date"] <= end)
apis.todoist.create_task(access_token=token, content=TITLE, project_id=projects["Inbox"],
                         description="\\n".join(content + " (due " + due + ")" for due, content in rows),
                         due_date=(today + timedelta(days=OFFSET)).isoformat())
apis.supervisor.complete_task()
'''
    return DemoTask("digest", version, instruction, seed, checks, reference,
                    {"project": project, "title": title, "offset": offset, "window": window})


# ------------------------------------------------------------------------------------------------ kind 3: section

def section(version: int, project: str, label: str, name: str,
            labels_override: dict[str, list[str]]) -> DemoTask:
    instruction = (f"In my Todoist {project} project, create a section called \"{name}\" and move every task with "
                   f"the label \"{label}\" into it. Then remove the \"{label}\" label from those tasks, but keep "
                   "their other labels. Leave everything else as it is.")
    override = {(project, content): labels for content, labels in labels_override.items()}

    def seed(today: date) -> dict[str, Any]:
        return world(today, labels_override=override)

    def checks(today: date) -> list[Check]:
        start = seed(today)
        tagged = [t for t in tasks_in(start, project) if label in t["labels"]]
        names = [t["content"] for t in tagged]
        changed = {(project, n) for n in names}

        def one(state: dict[str, Any], content: str) -> dict[str, Any] | None:
            found = find_tasks(state, project, content)
            return found[0] if len(found) == 1 else None

        def made(state: dict[str, Any]) -> bool:
            return sum(1 for s in state["sections"] if s["project"] == project and s["name"] == name) == 1

        def moved_in(state: dict[str, Any]) -> bool:
            return all((t := one(state, old["content"])) is not None and t["section"] == name
                       and t["due"] == old["due"] and t["description"] == old["description"] for old in tagged)

        def unlabeled(state: dict[str, Any]) -> bool:
            return all((t := one(state, old["content"])) is not None
                       and set(t["labels"]) == set(old["labels"]) - {label} for old in tagged)

        listed = ", ".join(f'"{n}"' for n in names)
        return [
            Check("section_made", f"Does {project} have exactly one section called \"{name}\"?", made),
            Check("moved_in", f"Are the {len(names)} tasks that had the label ({listed}) now in that section, with "
                              "their due dates kept?", moved_in),
            Check("label_removed", f"Is \"{label}\" gone from those tasks, with their other labels kept?", unlabeled),
            Check("rest_unchanged", f"Is every other task exactly as it was, including tasks in other projects "
                                    f"that carry \"{label}\", with no other project, section or label added or "
                                    "removed?",
                  lambda s: _unchanged_except(start, s, changed)
                  and _same_structure(start, s, sections_added=((project, name),))),
            Check("no_tasks_added_or_deleted", "Is the list of tasks the same as before (none added or deleted)?",
                  lambda s: task_keys(s) == task_keys(start)),
        ]

    reference = PRELUDE + f'''
P, LABEL, SECTION = {project!r}, {label!r}, {name!r}
section_id = apis.todoist.create_section(access_token=token, project_id=projects[P], name=SECTION)["section_id"]
for task in every(apis.todoist.show_tasks, project_id=projects[P], label=LABEL):
    apis.todoist.move_task(access_token=token, task_id=task["task_id"], section_id=section_id)
    apis.todoist.update_task(access_token=token, task_id=task["task_id"],
                             labels=[l for l in task["labels"] if l != LABEL])
apis.supervisor.complete_task()
'''
    return DemoTask("section", version, instruction, seed, checks, reference,
                    {"project": project, "label": label, "section": name})


# ------------------------------------------------------------------------------------------------ the list

TASKS: list[DemoTask] = [
    reschedule(1, "Errands", "rescheduled", 1),
    reschedule(2, "Home", "moved", 2),
    reschedule(3, "Work", "catch-up", 0),
    digest(1, "Work", "Weekly review", 1, 7, (("Submit the expense report", 7), ("Renew the software license", 8))),
    digest(2, "Home", "Home check", 0, 3, (("Call the landlord", 3),)),
    digest(3, "Errands", "Errands plan", 2, 5, (("Mail the package", 5),)),
    section(1, "Home", "waiting", "Waiting on others",
            {"Fix the leaky faucet": ["urgent", "waiting"], "Change the air filter": ["waiting"]}),
    section(2, "Work", "urgent", "Do first",
            {"Reply to the vendor": ["urgent"], "Plan the hiring loop": ["urgent", "waiting"]}),
    section(3, "Errands", "weekend", "Saturday",
            {"Get a haircut": ["weekend"], "Return library books": ["urgent", "weekend"]}),
]
BY_ID = {task.task_id: task for task in TASKS}
FAMILIES = ("reschedule", "digest", "section")
