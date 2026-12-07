"""Research conversation shared by the terminal interfaces."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable
from dataclasses import InitVar, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from rich.text import Text

from loopy.agent.llm import load_env_file
from .context import Conversation

if TYPE_CHECKING:
    from .models import Playbook
    from .notebook import NotebookState
    from .workflow import BriefResult

MODES = {
    "rehearsal": "Scripted models, recorded Notion/MCP sources and temporary pages for this chat",
    "preview": "Configured models, live Exa search and temporary pages for this chat",
    "live": "Configured models, live Exa search and your Notion workspace",
}


def playbook_path(mode: str) -> Path:
    if cache := os.environ.get("XDG_CACHE_HOME"):
        base = Path(cache)
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".cache"
    kind = "rehearsal" if mode == "rehearsal" else "hosted"
    return base / "loopy" / "research" / f"{kind}-playbook.json"


def terminal_text(value: str, style: str = "") -> Text:
    # Preserve line breaks and tabs, and display untrusted text without terminal controls or Rich markup.
    return Text(re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", value), style=style)


def playbook_lines(playbook: Playbook) -> list[str]:
    return [
        "Teacher instructions", playbook.instructions,
        f"Section headings  {' · '.join(playbook.sections)}",
        f"Search limit  {playbook.max_searches} per question",
        f"Search template  {playbook.search_template}",
        "Section template", playbook.section_template,
    ]


def context_text(memory: Conversation, summarizer: str = "") -> str:
    method = memory.last_compaction_method or ""
    if summarizer:
        method = method.replace("model", summarizer)
    source = f"Last compaction  {method}\n" if method else ""
    return (f"Input compaction threshold  {memory.input_limit:,} estimated tokens\n"
            f"Reply reserve  {memory.response_reserve:,} tokens\n"
            f"Context budget  {memory.token_budget:,} tokens\n"
            f"Input counter  {memory.counter_name}\nRecent turns  {memory.recent_turn_count}\n"
            f"Compactions  {memory.compactions}\n{source}"
            f"{memory.summary or 'No summary yet. Recent turns are retained verbatim.'}")


@dataclass
class ResearchChat:
    """Keep the playbook and conversation between turns in the Textual chat."""

    mode: str
    context_budget: InitVar[int | None] = None
    memory: Conversation = field(init=False)
    playbook: Playbook | None = None
    completed: int = 0
    ended: bool = False
    notebook: NotebookState | None = None
    student_name: str = ""
    _store: TemporaryDirectory | None = None

    def __post_init__(self, context_budget: int | None) -> None:
        from .models import student_model_name

        if self.mode != "rehearsal":
            load_env_file(".env")
        self.student_name = student_model_name(self.mode)
        self.memory = Conversation(context_budget, model_name=self.student_name)

    def close(self) -> None:
        if self._store is not None:
            self._store.cleanup()
            self._store = None

    async def compact(self) -> bool:
        from .models import model_pair

        if not self.memory.recent_turn_count:
            return False
        load_env_file(".env")
        async with model_pair(self.mode) as models:
            self.student_name = models.student_name
            return await self.memory.compact(models.summarize)

    async def ask(self, question: str, emit: Callable[[str], None]) -> BriefResult:
        from .models import model_pair
        from .notebook import Notebook, NotebookState
        from .tools import connect_tools
        from .workflow import PublicationError, ResearchSession, load_playbook

        load_env_file(".env")
        path = playbook_path(self.mode)
        if self.notebook is None:
            self.notebook = NotebookState()
        if self.mode != "live" and self._store is None:
            self._store = TemporaryDirectory(prefix="loopy-research-")
        store_path = Path(self._store.name, "pages.sqlite") if self._store else None
        # Each worker opens and closes its own MCP transports in the same task.
        async with model_pair(self.mode) as models, connect_tools(self.mode, store_path=store_path) as tools:
            self.student_name = models.student_name
            emit(f"Teacher  {models.teacher_name}")
            emit(f"Student  {models.student_name}")
            if self.playbook is None:
                self.playbook, reused = await load_playbook(models, path)
                emit(f"{'Reused' if reused else 'Saved'} playbook  {path}")
                for line in playbook_lines(self.playbook):
                    emit(line)
            else:
                emit(f"Reused playbook  {path}")
            session = ResearchSession(models, tools, self.playbook, self.memory, emit=emit)
            try:
                result = await Notebook(self.notebook, session).run(question)
            except PublicationError:
                self.ended = True
                raise
            self.completed += 1
            return result
