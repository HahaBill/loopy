import argparse
import os
from pathlib import Path
from urllib.parse import urlparse

import pydantic_ai
from pydantic_ai.exceptions import UserError
from rich.console import Group
from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Key, Resize
from textual.widgets import Collapsible, Footer, Header, Markdown, Static, TextArea

from loopy.agent.assistant import AssistantSession
from loopy.agent.llm import load_env_file
from loopy.agent.models import LOCAL_HOSTS, ModelChoice, resolve_model
from loopy.research.chat import MODES, ResearchChat, context_text, stored_history_text, terminal_text
from loopy.research.models import DEFAULT_TEACHER, NEBIUS_URL


class UserMessage(Static):
    pass


class AssistantMessage(Markdown):
    pass


class ErrorMessage(Static):
    pass


class ResearchTrace(Static):
    pass


class ContextMessage(ResearchTrace):
    pass


def _context_display(content: str) -> Text:
    display = terminal_text(content)
    display.highlight_regex(r"▓+", "bold cyan")
    display.highlight_regex(r"░+", "bold magenta")
    return display


CHAT_PROMPT = "Message Loopy…"


class ChatPrompt(TextArea):
    BINDINGS = [Binding("ctrl+shift+a", "select_all", "Select all", show=False)]

    async def on_key(self, event: Key) -> None:
        if event.key == "enter":
            event.prevent_default()
            event.stop()
            await self.run_action("app.submit_prompt")


class UsagePanel(Static):
    def show_session(self, session: AssistantSession, research: ResearchChat | None, *, narrow: bool) -> None:
        worker = research or session.research
        memory = research.memory if research else session.memory
        if narrow:
            assistant = "" if research else f"Assistant {session.choice.model.model_name.rsplit('/', 1)[-1]} · "
            pages = "Notion workspace" if worker.mode == "live" else "temporary pages"
            self.update(terminal_text(f"{worker.mode.title()} · {pages} · {memory.compactions} compactions\n"
                                      f"{assistant}Worker {worker.student_name.rsplit('/', 1)[-1]}\n"
                                      f"History · {memory.folded_turn_count} folded · {memory.recent_turn_count} verbatim"))
            return
        table = Table.grid(padding=(0, 1))
        table.add_column(style="bold")
        table.add_column(overflow="fold")
        table.add_row("Mode", worker.mode)
        if research is None:
            table.add_row("Assistant", session.choice.model.model_name if not session.choice.runs_locally else session.choice.label)
        table.add_row("Worker", worker.student_name.rsplit("/", 1)[-1])
        table.add_row("Sources", "Recorded" if worker.mode == "rehearsal" else "Exa web search")
        table.add_row("Pages", "Notion workspace" if worker.mode == "live" else "Temporary")
        table.add_row("Compactions", str(memory.compactions))
        if research:
            table.add_row("Research turns", str(research.completed))
        else:
            usage = session.usage
            cost = "$0 (local)" if session.choice.runs_locally else (
                "unknown" if usage.cost is None else f"${usage.cost:.4f}"
            )
            table.add_section()
            table.add_row("Assistant calls", str(usage.requests))
            table.add_row("Tokens in", f"{usage.input_tokens:,}")
            table.add_row("Tokens out", f"{usage.output_tokens:,}")
            table.add_row("Assistant cost", cost)
            table.add_row("Assistant cloud calls", str(session.cloud_requests))
        self.update(Group(_context_display(stored_history_text(memory)), Text(), table))


class LoopyApp(App[None]):
    TITLE = "Loopy"
    CSS_PATH = "tui.tcss"
    AUTO_FOCUS = "#prompt"
    BINDINGS = [
        Binding("ctrl+n", "new_chat", "New chat"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(self, choice: ModelChoice, *, mode: str = "rehearsal", context_budget: int | None = None) -> None:
        super().__init__()
        # PydanticAI's first-run banner would draw over the TUI.
        pydantic_ai.BANNER_ENABLED = False
        self.context_budget = context_budget
        self.mode = mode
        self.session = AssistantSession(choice, mode=mode, context_budget=context_budget)
        self.research: ResearchChat | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="body"):
            with Vertical(id="chat"):
                with VerticalScroll(id="messages"):
                    yield Static(self.welcome_text(), id="welcome", markup=False)
                yield ChatPrompt(placeholder=CHAT_PROMPT, id="prompt", highlight_cursor_line=False)
            yield UsagePanel(id="usage")
        yield Footer()

    def welcome_text(self) -> str:
        if self.session.choice.model.model_name == "loopy-offline" and self.mode == "rehearsal":
            intro = ("Your tasks stay on this machine. Try the recorded Notion research below. "
                     "Set NEBIUS_API_KEY for open-ended chat and live web search.")
        else:
            intro = "Ask a question, manage your tasks, or work with the web and Notion."
        example = ("Research how MCP connects to Notion" if self.mode == "rehearsal"
                   else "Find me a great burger recipe for two")
        return (f"What would you like to work on?\n\n{intro}\n\n  Add a task to review the proposal\n"
                f"  {example}\n  Save that to Notion\n\n"
                "/context shows conversation memory. /compact summarizes earlier turns.")

    def on_resize(self, event: Resize) -> None:
        self.set_class(event.size.width < 72, "narrow")
        if self.query(UsagePanel):
            self.refresh_usage()

    def on_mount(self) -> None:
        self.query_one("#messages", VerticalScroll).anchor()
        self.select_research(None)

    async def action_submit_prompt(self) -> None:
        editor = self.query_one(ChatPrompt)
        prompt = editor.text
        if not prompt.strip() or editor.disabled:
            return
        editor.load_text("")
        editor.disabled = True
        await self.query("#welcome").remove()
        messages = self.query_one("#messages", VerticalScroll)
        messages.scroll_end(immediate=True, animate=False)
        await messages.mount(UserMessage(terminal_text(prompt)))
        self.respond(prompt)

    def on_unmount(self) -> None:
        if self.research:
            self.research.close()
        self.session.close()

    def select_research(self, chat: ResearchChat | None) -> None:
        if chat is not None and self.research is None:
            self.session.leave_conversation()
        if self.research and self.research is not chat:
            self.research.close()
        self.research = chat
        self.sub_title = f"Research · {chat.mode}" if chat else f"Personal assistant · {self.mode}"
        self.query_one(ChatPrompt).placeholder = (
            "Ask about the web or a Notion page, or type /research exit" if chat else CHAT_PROMPT
        )
        self.refresh_usage()

    def refresh_usage(self) -> None:
        self.query_one(UsagePanel).show_session(self.session, self.research, narrow=self.has_class("narrow"))

    async def show_context(self, chat: AssistantSession | ResearchChat, compact: bool, messages: VerticalScroll) -> None:
        nothing_to_compact = compact and not await chat.compact()
        if isinstance(chat, ResearchChat):
            model, name = chat.student_name, "Research worker"
        else:
            model, name = chat.choice.label, "Personal assistant"
        report = context_text(chat.memory, model, conversation=name)
        if nothing_to_compact:
            report = "No verbatim turns to compact.\n" + report
        message = ContextMessage(_context_display(report))
        await messages.mount(message)
        message.scroll_visible(animate=False, top=True)

    async def answer(self, chat: AssistantSession | ResearchChat, question: str, messages: VerticalScroll) -> None:
        trace = ResearchTrace("Working…", markup=False)
        details = Collapsible(trace, title="Working…", collapsed=isinstance(chat, AssistantSession))
        await messages.mount(details)
        events: list[str] = []

        def emit(event: str) -> None:
            events.append(event)
            trace.update(terminal_text("\n".join(events)))
            for prefix, label in (
                ("Web MCP · search", "Searching the web…"),
                ("Notion MCP · search", "Looking for your page…"),
                ("Notion MCP · create", "Creating your Notion page…"),
                ("Notion MCP · read back", "Checking the saved page…"),
                ("Notion MCP · read page", "Reading your Notion page…"),
            ):
                if event.startswith(prefix):
                    details.title = label
                    break

        try:
            result = await chat.ask(question, emit)
        finally:
            if not events:
                await details.remove()
            else:
                details.title = "Activity details"
        body = result.markdown
        if result.page_url:
            mode = chat.mode if isinstance(chat, ResearchChat) else self.mode
            if mode == "live":
                page_link = f"[Open the page in Notion](<{result.page_url}>)"
                if "Notion · returning the already verified page" in events:
                    body = f"Already saved. {page_link}"
                else:
                    verified_create = any(e.startswith("Notion MCP · read back title") for e in events)
                    label = "Saved to Notion. " if verified_create else ""
                    body = f"{label}{page_link}\n\n{body}".rstrip()
            else:
                body += f"\n\n**Page**  \n`{result.page_url}`"
        reply = AssistantMessage(body)
        start = reply
        if result.title and not body.startswith(f"# {result.title}\n"):
            start = Static(terminal_text(result.title, "bold"))
            await messages.mount(start)
        await messages.mount(reply)
        if any(event.startswith("Notion MCP · read page ·") for event in events):
            # A long page should open at its beginning, even in a narrow browser tab.
            messages.release_anchor()
            start.scroll_visible(animate=False, top=True)

    async def research_turn(self, prompt: str, messages: VerticalScroll) -> None:
        explicit = prompt.split(maxsplit=1)[0] == "/research"
        question = prompt.lstrip().removeprefix("/research").lstrip() if explicit else prompt
        command = question.strip()
        if explicit and command == "exit":
            self.select_research(None)
            await messages.mount(Static("Returned to your personal assistant."))
            return
        mode = self.research.mode if self.research else "rehearsal"
        words = command.split(maxsplit=1)
        if explicit and words[:1] == ["mode"]:
            mode = words[1] if len(words) == 2 else ""
            if mode not in MODES:
                await messages.mount(Static("Choose /research mode rehearsal, preview, or live."))
                return
            question = ""
        chat = self.research
        if chat is None or chat.mode != mode:
            chat = ResearchChat(mode, context_budget=self.context_budget)
            self.select_research(chat)
        if not question:
            await messages.mount(Static(f"Research · {chat.mode}\n{MODES[chat.mode]}\n"
                                        "Enter a question. Use /research mode to choose a mode, "
                                        "/compact to summarize, /context for memory, or /research exit to leave."))
        elif (explicit and command in {"compact", "context"}) or command in {"/compact", "/context"}:
            await self.show_context(chat, command in {"compact", "/compact"}, messages)
        else:
            await self.answer(chat, question, messages)

    @work(group="chat")
    async def respond(self, prompt: str) -> None:
        messages = self.query_one("#messages", VerticalScroll)
        command = prompt.strip()
        try:
            if self.research is not None or command.split(maxsplit=1)[0] == "/research":
                await self.research_turn(prompt, messages)
            elif command in {"/compact", "/context"}:
                await self.show_context(self.session, command == "/compact", messages)
            elif command == "/help":
                await messages.mount(Static(self.welcome_text(), markup=False))
            else:
                await self.answer(self.session, prompt, messages)
        except Exception as error:
            detail = str(error) or type(error).__name__
            if isinstance(error, ModuleNotFoundError) and error.name == "mcp":
                detail = "Install the research tools with python -m pip install -e '.[research]'."
            if self.research and self.research.ended:
                self.select_research(None)
                detail += " Research ended. Check the destination before starting another run."
            await messages.mount(ErrorMessage(terminal_text(detail)))
        finally:
            self.refresh_usage()
            prompt_input = self.query_one(ChatPrompt)
            prompt_input.disabled = False
            prompt_input.focus()

    def turn_in_progress(self) -> bool:
        if self.query_one(ChatPrompt).disabled:
            self.notify("Wait for the current request to finish.")
            return True
        return False

    async def action_new_chat(self) -> None:
        if self.turn_in_progress():
            return
        self.session.new_chat()
        self.select_research(None)
        messages = self.query_one("#messages", VerticalScroll)
        await messages.remove_children()
        await messages.mount(Static(self.welcome_text(), id="welcome", markup=False))
        self.query_one(ChatPrompt).focus()

    async def action_quit(self) -> None:
        if not self.turn_in_progress():
            await super().action_quit()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="loopy",
        description="Start your personal assistant for chat, tasks, web research and Notion.",
        epilog="Use loopy notion login to connect to Notion. Use loopy --browser to serve this assistant at http://127.0.0.1:8000.",
    )
    parser.add_argument(
        "--model", help="assistant model (default full GLM-5.3 on Nebius with NEBIUS_API_KEY, offline otherwise). "
        "Choose offline, test, a PydanticAI name such as openai:<model>, or a model served at --base-url",
    )
    parser.add_argument(
        "--base-url", help="OpenAI-compatible endpoint, for example http://localhost:11434/v1 for Ollama",
    )
    parser.add_argument("--mode", choices=MODES, help="research tools and page destination. Defaults to rehearsal "
                        "offline, preview with Nebius, or live when Nebius and Notion are configured")
    parser.add_argument("--context-budget", type=int, metavar="N",
                        help="total tokens for chat and research, including the 2,200-token reply reserve. "
                             "Loopy keeps 5%% of the remaining input space as a safety buffer.")
    parser.add_argument("--env-file", type=Path, metavar="PATH",
                        help="load model settings and credentials from this file (default ./.env)")
    args = parser.parse_args(argv)
    if args.env_file is not None and not args.env_file.expanduser().is_file():
        parser.error(f"could not find the environment file {args.env_file}")
    if args.context_budget is not None and args.context_budget <= 2200:
        parser.error("--context-budget must exceed the 2,200-token reply reserve")
    load_env_file(args.env_file.expanduser() if args.env_file else Path(".env"))

    nebius_key = os.environ.get("NEBIUS_API_KEY")
    base_url = args.base_url or os.environ.get("LOOPY_BASE_URL")
    model = args.model or os.environ.get("LOOPY_MODEL")
    if args.mode == "rehearsal" and args.model is None:
        if model not in {"offline", "test"} and urlparse(base_url or "").hostname not in LOCAL_HOSTS:
            model = "offline"
    model = model or (DEFAULT_TEACHER if nebius_key and args.mode != "rehearsal" else "offline")
    if nebius_key and not base_url and "/" in model and ":" not in model:
        base_url = NEBIUS_URL
    api_key = os.environ.get("LOOPY_API_KEY")
    if nebius_key and base_url and base_url.rstrip("/") == NEBIUS_URL:
        api_key = nebius_key
    try:
        choice = resolve_model(model, base_url, api_key)
    except UserError as error:
        parser.exit(2, f"loopy: {error}\n")
    mode = args.mode
    if mode is None:
        if choice.runs_locally or not nebius_key:
            mode = "rehearsal"
        elif os.environ.get("NOTION_PARENT_PAGE_ID"):
            mode = "live"
        else:
            mode = "preview"
    LoopyApp(choice, mode=mode, context_budget=args.context_budget).run()
