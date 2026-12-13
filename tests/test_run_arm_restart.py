"""A start that stops between a run's trajectory and its row loses nothing: the next start restores the row.

Finding 3 of experiments/stage3/OPEN_REVIEW_FINDINGS.md. No model, no AppWorld.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_arm_under_test", ROOT / "experiments" / "pilot" / "run_arm.py")
run_arm = importlib.util.module_from_spec(spec)
sys.modules["run_arm_under_test"] = run_arm
spec.loader.exec_module(run_arm)

ROW = {"run_name": "r", "task_id": "a_2", "condition": "compile", "model_key": "m", "repeat": 1, "success": True,
       "stop_reason": "completed", "cost_usd": 0.02, "started": "t0", "finished": "t1"}


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_a_trajectory_is_written_whole_and_never_replaced(tmp_path):
    path = run_arm.trajectory_path(tmp_path / "raw_large", "compile", "m", "a_2", 1)
    with pytest.raises(TypeError):  # a failure while writing leaves no file under the real name
        run_arm.write_trajectory(path, {"record": ROW, "not json": {object(): 1}})
    assert not path.exists() and not list(path.parent.glob(".*.tmp"))
    run_arm.write_trajectory(path, {"record": ROW, "steps": []})
    assert json.loads(path.read_text(encoding="utf-8"))["record"] == ROW
    with pytest.raises(FileExistsError):
        run_arm.write_trajectory(path, {"record": {**ROW, "success": False}, "steps": []})
    assert json.loads(path.read_text(encoding="utf-8"))["record"]["success"] is True
    assert not list(path.parent.glob(".*.tmp"))  # the temporary file is gone either way


def test_a_run_with_a_trajectory_and_no_row_gets_its_row_back_once(tmp_path):
    runs, raw = tmp_path / "runs.jsonl", tmp_path / "raw_large"
    run_arm.write_trajectory(run_arm.trajectory_path(raw, "compile", "m", "a_2", 1), {"record": ROW, "steps": []})
    # The process ended here: the trajectory is on file and its row is not.
    assert run_arm.restore_rows(runs, raw, "r", "compile", "m", 1, ["a_2", "a_3"]) == ["a_2"]
    assert rows(runs) == [ROW]
    assert run_arm.restore_rows(runs, raw, "r", "compile", "m", 1, ["a_2", "a_3"]) == []  # a second start adds nothing
    assert rows(runs) == [ROW]
    assert ("a_2", "compile", "m", 1) in run_arm.completed_keys(runs)  # so the launcher no longer lists it as missing


def test_a_trajectory_that_is_not_this_runs_is_left_for_a_person(tmp_path):
    runs, raw = tmp_path / "runs.jsonl", tmp_path / "raw_large"
    raw.mkdir()
    name = run_arm.trajectory_path(raw, "compile", "m", "a_2", 1)
    for content in ('{"record": {"task_id": "a_2"', json.dumps({"steps": []}),
                    json.dumps({"record": {**ROW, "run_name": "another-run"}}),
                    json.dumps({"record": {key: value for key, value in ROW.items() if key != "success"}})):
        name.write_text(content, encoding="utf-8")  # cut short, no row inside, another run's, not a whole row
        assert run_arm.restore_rows(runs, raw, "r", "compile", "m", 1, ["a_2"]) == [] and rows(runs) == []


# ---------------------------------------------------------------- the second review round on this code

def test_a_row_is_restored_once_for_a_task_named_twice_or_by_two_starts(tmp_path):
    from loopy.eval.runlog import append_jsonl_if_new
    runs, raw = tmp_path / "runs.jsonl", tmp_path / "raw_large"
    run_arm.write_trajectory(run_arm.trajectory_path(raw, "compile", "m", "a_2", 1), {"record": ROW, "steps": []})
    assert run_arm.restore_rows(runs, raw, "r", "compile", "m", 1, ["a_2", "a_2"]) == ["a_2"]
    assert rows(runs) == [ROW]
    assert append_jsonl_if_new(runs, ROW) is False and rows(runs) == [ROW]  # what a second start would do
    assert append_jsonl_if_new(runs, {**ROW, "repeat": 2}) is True and len(rows(runs)) == 2  # another run of it


def test_without_hard_links_a_trajectory_is_still_never_replaced(tmp_path, monkeypatch):
    def no_links(source, target):
        raise OSError("this file system has no hard links")

    import loopy.eval.runlog as runlog
    monkeypatch.setattr(runlog.os, "link", no_links)
    path = run_arm.trajectory_path(tmp_path / "raw_large", "compile", "m", "a_2", 1)
    run_arm.write_trajectory(path, {"record": ROW, "steps": []})
    assert json.loads(path.read_text(encoding="utf-8"))["record"] == ROW
    with pytest.raises(FileExistsError):  # created only if the name is free: a second writer cannot replace it
        run_arm.write_trajectory(path, {"record": {**ROW, "success": False}, "steps": []})
    assert json.loads(path.read_text(encoding="utf-8"))["record"]["success"] is True
    assert not list(path.parent.glob(".*.tmp"))


def test_a_run_the_spending_stop_ended_before_its_first_request_is_not_a_run():
    from loopy.agent.llm import ModelSpec, ScriptedChat
    from loopy.agent.react import Budget, run_task

    class Environment:
        def execute(self, code):
            raise AssertionError("nothing may run")

    spec = ModelSpec(key="m", role="small", name="m", usd_per_mtok_in=1000.0, usd_per_mtok_out=1000.0)
    supervisor = {"first_name": "A", "last_name": "B", "email": "a@example.com", "phone_number": "1"}
    model = ScriptedChat(spec, ["40", "print(1)"])
    stopped = run_task(Environment(), model, "Do it.", supervisor, max_steps=3, budget=Budget(max_usd=0.0))
    assert stopped.stop_reason == "cost_cap" and not model.calls and run_arm.paid_nothing(stopped)
    # A row for it would use up one of the task's three repeats; three such rows and the task could never run again.
    model = ScriptedChat(spec, ["40", "print(1)"])
    paid = run_task(Environment(), model, "Do it.", supervisor, max_steps=3, budget=Budget(max_usd=0.0001))
    assert paid.stop_reason == "cost_cap" and model.calls and not run_arm.paid_nothing(paid)  # the forecast was paid


def test_a_used_up_cap_does_not_keep_a_paid_run_without_its_row(tmp_path, monkeypatch):
    """The last request can use up the provider's cap. A restart then stops at the cap, but restores the row first."""
    from loopy.eval.runlog import ledger_add
    run_dir = tmp_path / "results" / "pilot" / "r"
    (tmp_path / "config.json").write_text(json.dumps({
        "ledger_caps_usd": {"example.com": 1.0},
        "models": {"m": {"role": "small", "name": "m", "base_url": "https://api.example.com/v1",
                         "usd_per_mtok_in": 1.0, "usd_per_mtok_out": 1.0}}}), encoding="utf-8")
    monkeypatch.setattr(run_arm, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(run_arm, "LEDGER", tmp_path / "ledger.jsonl")
    ledger_add(run_arm.LEDGER, "example.com", 1.25, "r")  # the request that finished the run passed the cap
    row = {**ROW, "condition": "generic_note"}
    run_arm.write_trajectory(run_arm.trajectory_path(run_dir / "raw_large", "generic_note", "m", "a_2", 1),
                             {"record": row, "steps": []})
    argv = ["run_arm.py", "--run-name", "r", "--condition", "generic_note", "--model", "m", "--tasks", "a_2",
            "--config", str(tmp_path / "config.json")]
    monkeypatch.setattr(sys, "argv", argv + ["--dry-run"])
    with pytest.raises(SystemExit):
        run_arm.main()
    assert rows(run_dir / "runs.jsonl") == []  # a dry run writes nothing
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit, match="already spent"):
        run_arm.main()
    assert rows(run_dir / "runs.jsonl") == [row]


def test_the_first_start_and_a_second_start_write_one_row_between_them(tmp_path):
    """A second start can restore a run's row in the moment between the first start's trajectory and its row."""
    from loopy.eval.runlog import append_jsonl_if_new
    runs, raw = tmp_path / "runs.jsonl", tmp_path / "raw_large"
    run_arm.write_trajectory(run_arm.trajectory_path(raw, "compile", "m", "a_2", 1), {"record": ROW, "steps": []})
    assert run_arm.restore_rows(runs, raw, "r", "compile", "m", 1, ["a_2"]) == ["a_2"]  # the second start
    assert append_jsonl_if_new(runs, ROW) is False  # the first start reaches its own append
    assert rows(runs) == [ROW]
    source = (ROOT / "experiments" / "pilot" / "run_arm.py").read_text(encoding="utf-8")
    assert "append_jsonl(" not in source  # every row this script writes goes through the one checked append
