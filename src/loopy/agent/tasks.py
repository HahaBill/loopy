"""A persistent, local to-do list for explicit personal assistant requests."""

from __future__ import annotations

import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


_TODO = r"to[ -]?do"
_POLITE = re.compile(r"^(?:please[, ]+)?(?P<question>(?:can|could|would) you )?(?:please[, ]+)?", re.I)
_LIST = re.compile(rf"(?:(?:list|show)(?: me)?|what are|what(?:['’]s| is) on) (?:my )?(?:(open|all|completed|done) )?"
                   rf"(?:my )?(?:tasks|{_TODO}s|{_TODO} list)[.?!]?", re.I)
_ADD_TO_LIST = re.compile(rf"add (.+) to my (?:{_TODO} list|task list|tasks)[.?!]?", re.I)
_ADD_TASK = re.compile(rf"add (?:a )?(?:task|{_TODO})(?:\s*:\s*|\s+(?:to\s+)?)(.+)", re.I)
_DONE = re.compile(r"mark (?:my )?task #?([1-9][0-9]*) (?:as )?(?:done|complete|completed)[.?!]?", re.I)
_NO_CHANGE = re.compile(r"\b(?:dry[ -]run|preview only|only if|unless|if you|"
                        r"(?:do not|don['’]t|without) (?:actually )?(?:add\w*|sav\w*|creat\w*|"
                        r"mark\w*|chang\w*|do(?:ing)? (?:it|that)))\b", re.I)
_PAGE_DESTINATION = re.compile(r"\b(?:to|on|in|into) (?:(?:my |the |this |that |our )?notion\b|"
                               r"(?:my |the |this |that |our )(?:[\w-]+ ){0,8}page\b|page\b)", re.I)


def _default_path() -> Path:
    if override := os.environ.get("LOOPY_TASKS_PATH"):
        return Path(override).expanduser()
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "loopy" / "tasks.sqlite3"


class PersonalTasks:
    def __init__(self, path: Path | None = None) -> None:
        self.path = _default_path() if path is None else path

    def handle(self, prompt: str) -> str | None:
        """Handle a clear task-list command. Leave the filesystem untouched on unrelated turns."""
        request = prompt.strip()
        prefix = _POLITE.match(request)
        command = request[prefix.end():]
        if prefix["question"]:
            command = command.removesuffix("?").rstrip()
        listing = _LIST.fullmatch(command)
        done = _DONE.fullmatch(command)
        add = _ADD_TO_LIST.fullmatch(command)
        if add is None and not _PAGE_DESTINATION.search(command):
            add = _ADD_TASK.fullmatch(command)
        if not (listing or done or add) or _NO_CHANGE.search(command):
            return None
        try:
            if add:
                title = add[1].strip()
                quote = {'"': '"', "'": "'", "“": "”", "‘": "’"}
                if len(title) >= 2 and quote.get(title[0]) == title[-1]:
                    title = title[1:-1].strip()
                if not title or title.casefold() in {"to", "a task"}:
                    return "What should the new task say?"
                self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            elif not self.path.exists():
                return f"I couldn't find task #{done[1]}." if done else "Your task list is empty."
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, "
                           "done INTEGER NOT NULL DEFAULT 0)")
                if add:
                    cursor = db.execute("INSERT INTO tasks(title) VALUES (?)", (title,))
                    return f"Added task #{cursor.lastrowid} — {title}"
                if done:
                    cursor = db.execute("UPDATE tasks SET done = 1 WHERE id = ? AND done = 0", (done[1],))
                    row = db.execute("SELECT title FROM tasks WHERE id = ?", (done[1],)).fetchone()
                    if row is None:
                        return f"I couldn't find task #{done[1]}."
                    if not cursor.rowcount:
                        return f"Task #{done[1]} was already done — {row[0]}"
                    return f"Completed task #{done[1]} — {row[0]}"
                status = (listing[1] or "open").lower()
                rows = db.execute("SELECT id, title, done FROM tasks WHERE ? = 'all' OR done = ? ORDER BY id",
                                  (status, status in {"completed", "done"})).fetchall()
                if not rows:
                    return {"open": "You have no open tasks.", "all": "Your task list is empty."}.get(
                        status, "You have no completed tasks.")
                return "\n".join(f"#{task_id} [{'x' if finished else ' '}] {name}" for task_id, name, finished in rows)
        except (OSError, sqlite3.Error) as error:
            return f"I couldn't access your local task list ({error})."
