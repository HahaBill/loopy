"""Research conversation shared by the terminal interfaces."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import InitVar, dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from rich.text import Text

from .context import Conversation
from .errors import ResearchSetupRequired
from .intent import PRIVATE_SOURCE, SEARCH, match_draft_save, search_and_save, source_choice

if TYPE_CHECKING:
    from .models import Playbook
    from .notebook import NotebookState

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


def stored_history_text(memory: Conversation) -> str:
    """Show the rolling notes and verbatim turns as shares of stored history."""
    notes, verbatim = memory.summary_tokens, memory.recent_tokens
    total = notes + verbatim
    lines = [f"Stored history  {total:,} est. tokens"]
    if total:
        width = 18
        note_cells = round(width * notes / total)
        lines.append(f"Older  {'▓' * note_cells}{'░' * (width - note_cells)}  Newer")
    else:
        lines.append("No completed turns yet.")

    lines.append(f"{'':15} {'Tokens':>6} {'% total':>7}")
    for label, tokens in (("▓ Summary notes", notes), ("░ Verbatim chat", verbatim)):
        share = "—"
        if total:
            percentage = tokens * 100 / total
            if 0 < percentage < 1:
                share = "<1%"
            elif 99 < percentage < 100:
                share = ">99%"
            else:
                share = f"{percentage:.0f}%"
        lines.append(f"{label:<15} {tokens:>6,} {share:>7}")
    lines.append(f"Turns  {memory.folded_turn_count:,} folded · {memory.recent_turn_count:,} kept verbatim")
    return "\n".join(lines)


def context_text(memory: Conversation, summarizer: str = "", *, conversation: str = "") -> str:
    lines = [stored_history_text(memory), f"Compactions  {memory.compactions:,}"]
    if conversation:
        lines.insert(0, f"{conversation} memory")
    if last := memory.last_compaction:
        method = last.method.replace("model", summarizer or "model")
        turns = "turn" if last.turn_count == 1 else "turns"
        lines.extend([f"Last compaction  {last.turn_count:,} {turns} folded with {method}",
                      f"Prior notes + folded turns  {last.before_tokens:,} → {last.after_tokens:,} note tokens"])
    lines.append("")
    if prepared := memory.last_prepared:
        lines.extend([f"Last prepared input  {prepared.input_tokens:,} estimated tokens",
                      f"History included  {prepared.summary_tokens:,} note tokens · "
                      f"{prepared.recent_tokens:,} verbatim tokens"])
    else:
        lines.append("No input prepared yet.")
    lines.extend([f"Input compaction threshold  {memory.input_limit:,} estimated tokens",
                  f"Safety buffer  {memory.safety_buffer:,} tokens",
                  f"Reply reserve  {memory.response_reserve:,} tokens",
                  f"Context budget  {memory.token_budget:,} tokens",
                  f"Input counter  {memory.counter_name}"])
    if memory.summary:
        lines.extend(["", "Rolling notes", memory.summary])
    return "\n".join(lines)


@dataclass(frozen=True)
class BriefResult:
    title: str
    markdown: str
    page_url: str = ""
    page_id: str = ""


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

        self.student_name = student_model_name(self.mode)
        self.memory = Conversation(context_budget, model_name=self.student_name)

    def close(self) -> None:
        if self._store is not None:
            self._store.cleanup()
            self._store = None

    async def compact(self) -> bool:
        from .models import model_pair, with_context

        if not self.memory.recent_turn_count:
            return False
        async with model_pair(self.mode) as models:
            self.student_name = models.student_name
            return await self.memory.compact(with_context(models, self.memory).summarize)

    @contextmanager
    def expire_references_on_error(self, *, new_search: bool, save_existing: bool = False,
                                   save_search: str = "") -> Iterator[None]:
        """Expire pending actions on failure, keeping the source of a save blocked by setup."""
        state = self.notebook
        if state is None:
            yield
            return
        reading, focused, topic = state.reading, state.draft_in_focus, state.source_topic
        if topic and source_choice(save_search) == "web":
            save_search = topic.query
        try:
            yield
        except BaseException as error:
            # A compound request may already have completed its web search before sign-in.
            latest_topic = state.source_topic or topic
            state.expire_turn_references()
            before_write = isinstance(error, ResearchSetupRequired)
            if before_write and save_existing:
                state.reading, state.draft_in_focus, state.source_topic = reading, focused, topic
            elif (before_write and latest_topic and latest_topic.result and state.draft
                  and save_search.casefold() == latest_topic.query.casefold()):
                state.source_topic = latest_topic
                state.draft_in_focus = True
            elif new_search:
                state.draft = None
            raise

    async def ask(self, question: str, emit: Callable[[str], None], *, role: str | None = None,
                  direct_answer: str | None = None) -> BriefResult:
        from .models import model_pair, with_context
        from .notebook import Notebook, NotebookState, _command
        from .tools import connect_tools
        from .workflow import PublicationError, ResearchSession, load_playbook

        path = playbook_path(self.mode)
        if self.notebook is None:
            self.notebook = NotebookState()
        if self.mode != "live" and self._store is None:
            self._store = TemporaryDirectory(prefix="loopy-research-")
        store_path = Path(self._store.name, "pages.sqlite") if self._store else None
        command = _command(question)
        pair = search_and_save(command)
        subject = pair[0] if pair else command
        new_search = role == "web" or (role is None and bool(SEARCH.match(subject)) and not PRIVATE_SOURCE.search(subject))
        with self.expire_references_on_error(new_search=new_search, save_search=pair[0] if pair else "",
                                             save_existing=bool(match_draft_save(command, allow_implicit=True))):
            # Each worker opens and closes its own MCP transports in the same task.
            async with model_pair(self.mode) as models, connect_tools(self.mode, store_path=store_path) as tools:
                models = with_context(models, self.memory)
                self.student_name = models.student_name
                emit(f"Teacher  {models.teacher_name}")
                emit(f"Student  {models.student_name}")
                if self.playbook is None:
                    self.playbook, reused = await load_playbook(models, path)
                    emit(f"{'Reused' if reused else 'Saved'} playbook  {path}")
                    if role is None:
                        for line in playbook_lines(self.playbook):
                            emit(line)
                else:
                    emit(f"Reused playbook  {path}")
                session = ResearchSession(models, tools, self.playbook, self.memory, emit=emit)
                try:
                    result = await Notebook(self.notebook, session).run(question, role=role, direct_answer=direct_answer)
                except PublicationError:
                    self.ended = True
                    raise
                self.completed += 1
                return result
