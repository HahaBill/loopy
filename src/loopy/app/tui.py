import argparse
import asyncio
import os
from pathlib import Path

import pydantic_ai
from pydantic_ai.exceptions import UserError
from rich.table import Table
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Footer, Header, Input, Markdown, Static

from loopy.agent.chat import ChatSession
from loopy.agent.llm import load_env_file
from loopy.agent.models import ModelChoice, resolve_model
from loopy.research.chat import MODES, ResearchChat, context_text, terminal_text


class UserMessage(Static):
    pass


class AssistantMessage(Markdown):
    pass


class ErrorMessage(Static):
    pass


class ResearchTrace(Static):
    pass


CHAT_PROMPT = "Ask Loopy something, or type /research"


class UsagePanel(Static):
    def show_usage(self, session: ChatSession) -> None:
        usage = session.usage
        if session.choice.runs_locally:
            cost = "$0 (local)"
        elif usage.cost is None:
            cost = "unknown"
        else:
            cost = f"${usage.cost:.4f}"
        table = Table.grid(padding=(0, 1))
        table.add_column(style="bold")
        table.add_column()
        table.add_row("Model", session.choice.label)
        table.add_row("Runs", "on this machine" if session.choice.runs_locally else "in the cloud")
        table.add_row("Requests", str(usage.requests))
        table.add_row("Tokens in", f"{usage.input_tokens:,}")
        table.add_row("Tokens out", f"{usage.output_tokens:,}")
        table.add_row("Cost", cost)
        table.add_row("Cloud calls", str(session.cloud_requests))
        self.update(table)

    def show_research(self, chat: ResearchChat) -> None:
        table = Table.grid(padding=(0, 1))
        table.add_column(style="bold")
        table.add_column()
        table.add_row("Research", chat.mode)
        table.add_row("Sources", "Recorded" if chat.mode == "rehearsal" else "Exa web search")
        table.add_row("Pages", "Notion workspace" if chat.mode == "live" else "Temporary")
        table.add_row("Turns", str(chat.completed))
        table.add_row("Compactions", str(chat.memory.compactions))
        self.update(table)


class LoopyApp(App[None]):
    TITLE = "Loopy"
    CSS_PATH = "tui.tcss"
    AUTO_FOCUS = "#prompt"
    BINDINGS = [
        Binding("ctrl+n", "new_chat", "New chat"),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(self, choice: ModelChoice, *, context_budget: int | None = None) -> None:
        super().__init__()
        # PydanticAI prints a first-run banner to the terminal, which would draw over the TUI.
        pydantic_ai.BANNER_ENABLED = False
        self.context_budget = context_budget
        self.session = ChatSession(choice, token_budget=context_budget)
        self.research: ResearchChat | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="chat"):
                yield VerticalScroll(id="messages")
                yield Input(placeholder=CHAT_PROMPT, id="prompt")
            yield UsagePanel(id="usage")
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = self.session.choice.label
        self.query_one("#messages", VerticalScroll).anchor()
        self.query_one(UsagePanel).show_usage(self.session)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        prompt = event.value.strip()
        if not prompt or event.input.disabled:
            return
        event.input.clear()
        event.input.disabled = True
        await self.query_one("#messages", VerticalScroll).mount(UserMessage(terminal_text(prompt)))
        self.respond(prompt)

    def on_unmount(self) -> None:
        if self.research:
            self.research.close()

    def select_research(self, chat: ResearchChat | None) -> None:
        if self.research and self.research is not chat:
            self.research.close()
        self.research = chat
        prompt = self.query_one("#prompt", Input)
        self.sub_title = f"Research · {chat.mode}" if chat else self.session.choice.label
        prompt.placeholder = "Ask about the web or a Notion page, or type /research exit" if chat else CHAT_PROMPT
        self.refresh_usage()

    def refresh_usage(self) -> None:
        panel = self.query_one(UsagePanel)
        if self.research is None:
            panel.show_usage(self.session)
        else:
            panel.show_research(self.research)

    async def research_turn(self, prompt: str, messages: VerticalScroll) -> None:
        explicit = prompt.split(maxsplit=1)[0] == "/research"
        question = prompt.removeprefix("/research").lstrip() if explicit else prompt
        if explicit and question == "exit":
            self.select_research(None)
            await messages.mount(Static("Returned to ordinary chat."))
            return
        mode = self.research.mode if self.research else "rehearsal"
        words = question.split(maxsplit=1)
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
            return
        if (explicit and question in {"compact", "context"}) or prompt in {"/compact", "/context"}:
            if question in {"compact", "/compact"} and not await chat.compact():
                await messages.mount(Static("No completed turns to compact."))
            await messages.mount(ResearchTrace(terminal_text(context_text(chat.memory, chat.student_name))))
            return
        trace = ResearchTrace("Connecting research tools…", markup=False)
        await messages.mount(trace)
        events: list[str] = []

        def emit(event: str) -> None:
            events.append(event)
            trace.update(terminal_text("\n".join(events)))

        try:
            result = await chat.ask(question, emit)
        except Exception:
            if not events:
                trace.update("Could not start research tools.")
            raise
        body = result.markdown
        if result.page_url:
            link = f"[{result.page_url}](<{result.page_url}>)" if chat.mode == "live" else f"`{result.page_url}`"
            body += f"\n\n**Page**  \n{link}"
        await messages.mount(Static(terminal_text(result.title, "bold")), AssistantMessage(body))

    @work(exclusive=True, group="chat")
    async def respond(self, prompt: str) -> None:
        messages = self.query_one("#messages", VerticalScroll)
        try:
            if self.research is not None or prompt.split(maxsplit=1)[0] == "/research":
                await self.research_turn(prompt, messages)
            elif prompt in {"/compact", "/context"}:
                if prompt == "/compact" and not await self.session.compact():
                    await messages.mount(Static("No completed turns to compact."))
                await messages.mount(Static(terminal_text(context_text(self.session.memory, self.session.choice.label))))
            else:
                reply = AssistantMessage()
                await messages.mount(reply)
                stream = Markdown.get_stream(reply)
                try:
                    async for delta in self.session.stream(prompt):
                        await stream.write(delta)
                finally:
                    await stream.stop()
        except Exception as error:
            detail = str(error) if self.research else f"{type(error).__name__}: {error}"
            if isinstance(error, ModuleNotFoundError) and self.research and error.name == "mcp":
                detail = "Install the research tools with python -m pip install -e '.[research]'."
            if self.research and self.research.ended:
                self.select_research(None)
                detail += " Research ended. Check the destination before starting another run."
            await messages.mount(ErrorMessage(terminal_text(detail)))
        finally:
            self.refresh_usage()
            prompt_input = self.query_one("#prompt", Input)
            prompt_input.disabled = False
            prompt_input.focus()

    async def action_new_chat(self) -> None:
        if self.research and self.query_one("#prompt", Input).disabled:
            self.notify("Research is running. Start a new chat after the question finishes.")
            return
        pending = self.workers.cancel_group(self, "chat")
        await asyncio.gather(*(worker.wait() for worker in pending), return_exceptions=True)
        self.session.new_chat()
        self.select_research(None)
        await self.query_one("#messages", VerticalScroll).remove_children()
        prompt_input = self.query_one("#prompt", Input)
        prompt_input.disabled = False
        prompt_input.focus()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="loopy", description="Chat with Loopy in the terminal.")
    parser.add_argument(
        "--model",
        default=os.environ.get("LOOPY_MODEL", "offline"),
        help="'offline' (the built-in default), 'test' (PydanticAI's test model), a PydanticAI model "
        "name such as 'openai:<model>', or the name of a model served at --base-url",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("LOOPY_BASE_URL"),
        help="OpenAI-compatible endpoint, for example http://localhost:11434/v1 for Ollama",
    )
    parser.add_argument("--context-budget", type=int, metavar="N",
                        help="estimated token budget for chat and research, including the 2,200-token reply reserve")
    parser.add_argument("--env-file", type=Path, metavar="PATH",
                        help="load research credentials from this file (default ./.env)")
    args = parser.parse_args(argv)
    if args.env_file is not None:
        if not args.env_file.expanduser().is_file():
            parser.error(f"could not find the environment file {args.env_file}")
        load_env_file(args.env_file.expanduser())
    if args.context_budget is not None and args.context_budget <= 2200:
        parser.error("--context-budget must exceed the 2,200-token reply reserve")
    try:
        choice = resolve_model(args.model, args.base_url, os.environ.get("LOOPY_API_KEY"))
    except UserError as error:
        parser.exit(2, f"loopy: {error}\n")
    LoopyApp(choice, context_budget=args.context_budget).run()
