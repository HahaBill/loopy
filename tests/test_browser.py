import json
import os

import pytest

from loopy.cli import main


def test_browser_starts_same_assistant_and_forwards_options_as_data(monkeypatch):
    server = pytest.importorskip("textual_serve.server")
    args = ["--mode", "preview", "--env-file", "demo folder/settings.env"]
    started = []

    def record(instance):
        started.append((instance.command, instance.host, json.loads(os.environ["LOOPY_BROWSER_ARGS"])))

    monkeypatch.delenv("LOOPY_BROWSER_ARGS", raising=False)
    monkeypatch.setattr(server.Server, "serve", record)
    assert main(["--browser", *args]) == 0
    assert started == [("python -m loopy.app.browser", "127.0.0.1", args)]
    assert "LOOPY_BROWSER_ARGS" not in os.environ
