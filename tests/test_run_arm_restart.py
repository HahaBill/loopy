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
