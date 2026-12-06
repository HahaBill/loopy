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
    answers = [] if initial_question else [cli.SAMPLE_QUESTION]

    def get_input(*args):
        if not answers:
            pytest.fail("The interactive session asked another question after the publication failure.")
        return answers.pop()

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
    resumed = subprocess.run([*command, "--interactive", "--show-playbook", "Axolotl longevity"],
                             input=f"Lunar geology\n{cli.SAMPLE_QUESTION}\n/context\n/quit\n", text=True,
                             capture_output=True, timeout=25, env=env, check=True)
    assert "Reused playbook" in resumed.stdout and "Compactions" in resumed.stdout
    assert guide["instructions"] in resumed.stdout
    assert " · ".join(guide["sections"]) in resumed.stdout
    assert "Search limit  1 per question" in resumed.stdout
    assert guide["search_template"] in resumed.stdout and guide["section_template"] in resumed.stdout
    assert resumed.stdout.count("Question failed.") == 2
    assert resumed.stdout.count("Verified page") == 1
