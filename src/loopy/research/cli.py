"""Command-line interface for the research assistant."""

import argparse
import asyncio
from pathlib import Path

from rich.console import Console

from loopy.agent.llm import load_env_file
from .chat import MODES, context_text, playbook_lines, playbook_path as _playbook_path, terminal_text as _text

SAMPLE_QUESTION = "How does MCP connect an AI assistant to Notion?"


def _brief(console: Console, result, *, page_label: str = "Verified page") -> None:
    console.print()
    console.print(_text(result.title, "bold cyan"))
    for line in result.markdown.splitlines():
        if line.startswith("# ") and line[2:].strip() == result.title.strip():
            continue
        if line.startswith("## "):
            console.print(_text(line[3:], "bold"))
        else:
            console.print(_text(line))
    if result.page_url:
        console.print(_text(f"{page_label}  {result.page_url}", "bold green"))


async def _run(args, console: Console) -> None:
    from .context import Conversation
    from .models import model_pair, with_context
    from .notebook import Notebook, NotebookState
    from .tools import connect_tools
    from .workflow import PublicationError, ResearchSession, load_playbook

    path = (args.playbook or _playbook_path(args.mode)).expanduser().absolute()
    console.print(_text(f"Loopy research · {args.mode}", "bold cyan"))
    console.print(_text(MODES[args.mode]))
    async with model_pair(args.mode) as models, connect_tools(args.mode) as tools:
        memory = Conversation(args.context_budget, model_name=models.student_name)
        models = with_context(models, memory)
        console.print(_text(f"Teacher  {models.teacher_name}"))
        console.print(_text(f"Student  {models.student_name}"))
        playbook, reused = await load_playbook(models, path, rebuild=args.rebuild)
        status = "Reused" if reused else "Saved"
        console.print(_text(f"{status} playbook  {path}"))
        if args.show_playbook:
            for line in playbook_lines(playbook):
                console.print(_text(line))
        session = ResearchSession(models, tools, playbook, memory, emit=lambda event: console.print(_text(event)))

        notebook = Notebook(NotebookState(), session) if args.interactive else None

        async def ask(question: str) -> None:
            console.print()
            console.print(_text(question, "bold"))
            try:
                result = await notebook.run(question) if notebook else await session.run(question)
            except PublicationError:
                raise
            except (ValueError, RuntimeError) as error:
                if not args.interactive:
                    raise
                console.print(_text(f"Question failed. {error}", "red"))
                return
            _brief(console, result, page_label="Page" if notebook else "Verified page")

        if args.question or not args.interactive:
            await ask(args.question or SAMPLE_QUESTION)
        if not args.interactive:
            return
        console.print(_text("Ask a web question or work with a Notion page. Use /compact to summarize, /context to inspect memory, or /quit to leave."))
        while True:
            try:
                question = (await asyncio.to_thread(console.input, "Research › ")).strip()
            except EOFError:
                return
            if question == "/quit":
                return
            if question in {"/compact", "/context"}:
                if question == "/compact" and not await memory.compact(models.summarize):
                    console.print(_text("No completed turns to compact."))
                console.print(_text(context_text(memory, models.student_name, conversation="Research worker")))
            elif question.startswith("/"):
                console.print(_text("Available commands are /compact, /context and /quit."))
            elif question:
                await ask(question)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="loopy research", description="Research a question and publish a cited brief.")
    parser.add_argument("question", nargs="?", help="question to research, in quotes")
    parser.add_argument("--mode", choices=MODES, default="rehearsal",
                        help="rehearsal uses fixtures, preview searches the web, live publishes to Notion")
    parser.add_argument("--interactive", action="store_true", help="continue with a research conversation")
    parser.add_argument("--context-budget", type=int, metavar="N",
                        help="override the total context budget, including the 2,200-token reply reserve and safety buffer")
    parser.add_argument("--env-file", type=Path, metavar="PATH", help="load settings from this file (default ./.env)")
    parser.add_argument("--playbook", type=Path, metavar="PATH", help="use this file for the saved teacher playbook")
    parser.add_argument("--show-playbook", action="store_true", help="print the teacher's saved playbook before researching")
    parser.add_argument("--rebuild", action="store_true", help="ask the teacher to regenerate its playbook")
    args = parser.parse_args(argv)
    if args.context_budget is not None and args.context_budget <= 2200:
        parser.error("--context-budget must exceed the 2,200-token reply reserve")
    errors = Console(stderr=True, markup=False, highlight=False)
    try:
        if args.env_file is not None:
            args.env_file = args.env_file.expanduser()
            if not args.env_file.is_file():
                parser.error(f"could not find the environment file {args.env_file}")
        load_env_file(args.env_file or Path(".env"))
        asyncio.run(_run(args, Console(markup=False, highlight=False)))
    except KeyboardInterrupt:
        return 130
    except ModuleNotFoundError as error:
        if (error.name or "").split(".")[0] not in {"mcp", "httpx", "httpx_sse", "openai", "pydantic"}:
            raise
        errors.print(_text("Install the research dependencies with python -m pip install -e '.[research]'.", "red"))
        return 1
    except Exception as error:
        errors.print(_text(f"Research failed. {error}", "red"))
        return 1
    return 0
