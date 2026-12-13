import json
import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from loopy import cli as router
from loopy.research import cli


def test_router_preserves_existing_tui_arguments(monkeypatch):
    from loopy.app import tui

    received = []
    monkeypatch.setattr(tui, "main", received.append)
    router.main([])
    router.main(["--model", "test"])
    assert received == [[], ["--model", "test"]]
    monkeypatch.setattr(cli, "main", lambda args: 20 if args == ["--mode", "live"] else 0)
    assert router.main(["research", "--mode", "live"]) == 20


def test_cache_separates_rehearsals_from_hosted_teaching(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert cli._playbook_path("rehearsal").is_relative_to(tmp_path)
    assert cli._playbook_path("rehearsal") != cli._playbook_path("preview")
    assert cli._playbook_path("preview") == cli._playbook_path("live")


@pytest.mark.parametrize("operation, initial_question", [("publish", True), ("read_page", False)])
def test_cli_publication_error_ends_interactive_session(operation, initial_question, tmp_path, monkeypatch, capsys):
    pytest.importorskip("mcp")
    from loopy.research.tools import ResearchTools

    interrupted = AsyncMock(side_effect=RuntimeError("The connection was interrupted."))
    monkeypatch.setattr(ResearchTools, operation, interrupted)
    answers = iter(["Save that to Notion as Release notes"] if initial_question else
                   [cli.SAMPLE_QUESTION, "Save that to Notion as Release notes"])

    def get_input(*args):
        try:
            return next(answers)
        except StopIteration:
            pytest.fail("The interactive session asked another question after the publication failure.")

    monkeypatch.setattr(cli.Console, "input", get_input)
    args = ["--interactive", "--playbook", str(tmp_path / "playbook.json")]
    if initial_question:
        args.append(cli.SAMPLE_QUESTION)
    assert cli.main(args) == 1
    interrupted.assert_awaited_once()
    assert "The connection was interrupted." in " ".join(capsys.readouterr().err.split())


def test_research_extra_install_hint(monkeypatch, capsys):
    async def missing(args, console):
        raise ModuleNotFoundError(name="mcp")

    monkeypatch.setattr(cli, "_run", missing)
    assert cli.main([]) == 1
    assert ".[research]" in capsys.readouterr().err


def test_manual_compaction_discloses_fallback_when_the_summarizer_fails(tmp_path, monkeypatch, capsys):
    pytest.importorskip("mcp")
    from loopy.research.models import RehearsalModels

    summarize = AsyncMock(side_effect=RuntimeError("Student unavailable"))
    monkeypatch.setattr(RehearsalModels, "summarize", summarize)
    commands = iter(["/compact", "/context", "/quit"])
    monkeypatch.setattr(cli.Console, "input", lambda *args: next(commands))
    assert cli.main(["--interactive", "--playbook", str(tmp_path / "playbook.json"), cli.SAMPLE_QUESTION]) == 0
    summarize.assert_awaited_once()
    assert "local excerpts" in capsys.readouterr().out.lower()


def test_model_text_prints_literally(capsys):
    from rich.console import Console

    result = SimpleNamespace(title="[red]topic[/red]", markdown="## [bold]Heading[/bold]\n\x1b[2Jcontent",
                             page_url="memory://notion/one")
    cli._brief(Console(), result)
    output = capsys.readouterr().out
    assert "[red]topic[/red]" in output
    assert "[bold]Heading[/bold]" in output
    assert "\x1b" not in output


def test_rehearsal_entrypoint_shows_saved_playbook_and_recovers_from_unknown_topics(tmp_path):
    pytest.importorskip("mcp")
    path = tmp_path / "playbook.json"
    command = [sys.executable, "-m", "loopy", "research", "--playbook", str(path)]
    env = dict(os.environ, COLUMNS="240")
    created = subprocess.run([*command, "--show-playbook"], text=True, capture_output=True,
                             timeout=25, env=env, check=True)
    assert "Saved playbook" in created.stdout and "Verified page" in created.stdout
    assert "memory://notion/" in created.stdout
    saved = json.loads(path.read_text(encoding="utf-8"))
    guide = saved["playbook"]
    guide["instructions"] = "Compare [primary] sources and cite them in each section."
    guide["max_searches"] = 1
    path.write_text(json.dumps(saved), encoding="utf-8")
    conversation = "\n".join(["Lunar geology", cli.SAMPLE_QUESTION, "Save that to Notion as Release notes",
                              "Add “Owner: Bill” to that page", "/compact", "/context",
                              "What does Release notes say about the owner?", "/quit", ""])
    resumed = subprocess.run([*command, "--interactive", "--show-playbook", "Axolotl longevity"],
                             input=conversation, text=True,
                             capture_output=True, timeout=25, env=env, check=True)
    assert "Reused playbook" in resumed.stdout and "Compactions" in resumed.stdout
    assert guide["instructions"] in resumed.stdout
    assert " · ".join(guide["sections"]) in resumed.stdout
    assert "Search limit  1 per question" in resumed.stdout
    assert guide["search_template"] in resumed.stdout and guide["section_template"] in resumed.stdout
    assert resumed.stdout.count("Question failed.") == 2
    assert resumed.stdout.count("Notion MCP · create page") == 1
    assert resumed.stdout.index("Save that to Notion as Release notes") < resumed.stdout.index("Notion MCP · create page")
    assert "Compactions  1" in resumed.stdout
    answer = resumed.stdout.split("What does Release notes say about the owner?")[-1]
    assert "Notion MCP · read page" in answer and "Owner: Bill" in answer
