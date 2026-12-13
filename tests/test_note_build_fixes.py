"""Review items 4, 5 and 7 of experiments/stage1/OPEN_REVIEW_FINDINGS.md, in the note builder. No model, no AppWorld."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


builder = load("note_builder_under_test", "experiments/pilot/build_coach_checked.py")
audit = load("ledger_audit_for_note_builds", "experiments/stage1/ledger_vs_rows.py")


def write_rows(folder: Path, rows: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "runs.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_the_runs_own_row_wins_over_the_source_run(tmp_path):  # item 5
    local, source = tmp_path / "local", tmp_path / "source"
    row = {"task_id": "s_1", "condition": "small_alone", "model_key": "m", "repeat": 1}
    write_rows(local, [{**row, "success": True}])
    write_rows(source, [{**row, "success": False}, {"task_id": "s_1", "condition": "cloud_alone", "model_key": "t",
                                                    "repeat": 1, "success": True}])
    records = builder.load_records([local, source])
    picked = builder.find_record(records, "s_1", "small_alone", "m")
    assert picked["success"] is True and picked["_folder"] == str(local)
    teacher = builder.find_record(records, "s_1", "cloud_alone", "t")
    assert teacher["_folder"] == str(source)  # only the source run has it, and its file is read from there


def test_the_ledger_note_names_the_scenario_the_audit_reads(tmp_path):  # item 7
    note = builder.ledger_note("student-x", "abc1234")
    assert note.split(" ") == ["build_coach_checked", "student-x", "abc1234"]
    teach = [{"kind": "coach_checked", "small_model_key": "student-x", "scenario_id": "abc1234", "cost_usd": 0.3}]
    ledger = [{"run": "r", "note": note, "usd": 0.1}, {"run": "r", "note": note, "usd": 0.2}]
    report = audit.compare_note_builds(teach, ledger, "r")
    assert report["n_builds_compared"] == 1 and report["n_builds_that_differ"] == 0


def test_a_restart_reads_the_latest_pending_state(tmp_path):  # item 4
    assert builder.pending_state(tmp_path) is None
    state = {key: [] for key in builder.RESUME_KEYS}
    state.update(teacher_cost_usd=0.02, student_cost_usd=0.05, teacher_calls=2, student_requests=9,
                 cut_off_requests=0, first=None, attempts=[{"attempt": 1, "passed": False}])
    (tmp_path / "coach_checked_PENDING_log_20261125_010000.json").write_text(
        json.dumps({**state, "attempts": []}), encoding="utf-8")
    (tmp_path / "coach_checked_PENDING_log_20261125_020000.json").write_text(json.dumps(state), encoding="utf-8")
    found = builder.pending_state(tmp_path)
    assert found["file"].endswith("020000.json")
    assert len(found["attempts"]) == 1 and found["teacher_cost_usd"] == 0.02  # attempts and spend carry over


def test_a_pending_log_without_the_state_to_resume_stops_the_builder(tmp_path):
    (tmp_path / "coach_checked_PENDING_log_20261125_010000.json").write_text(
        json.dumps({"prompt": "p", "attempts": [], "teacher_cost_usd": 0.01}), encoding="utf-8")
    with pytest.raises(SystemExit):
        builder.pending_state(tmp_path)


skills_builder = load("function_builder_under_test", "experiments/pilot/build_skills.py")


def test_an_interrupted_function_build_resumes_with_its_attempts_and_spend(tmp_path):  # item 4, function builder
    assert skills_builder.compile_pending_state(tmp_path) is None
    state = {"messages": [{"role": "user", "content": "p"}], "attempts": [{"attempt": 1, "passed": False}],
             "usages": [{"requests": 1, "cost_usd": 0.2}], "last_error": None}
    (tmp_path / "compile_PENDING_20261127_010000.json").write_text(json.dumps({**state, "attempts": []}), encoding="utf-8")
    (tmp_path / "compile_PENDING_20261127_020000.json").write_text(json.dumps(state), encoding="utf-8")
    found = skills_builder.compile_pending_state(tmp_path)
    assert found["file"].endswith("020000.json") and len(found["attempts"]) == 1 and found["usages"][0]["cost_usd"] == 0.2
    (tmp_path / "compile_PENDING_20261127_030000.json").write_text(json.dumps({"attempts": []}), encoding="utf-8")
    with pytest.raises(SystemExit):
        skills_builder.compile_pending_state(tmp_path)


def test_a_finished_build_retires_its_checkpoints(tmp_path):
    (tmp_path / "compile_PENDING_20261127_010000.json").write_text("{}", encoding="utf-8")
    skills_builder.retire_pending(tmp_path, skills_builder.COMPILE_PENDING_GLOB)
    assert skills_builder.compile_pending_state(tmp_path) is None
    assert (tmp_path / "compile_RESUMED_20261127_010000.json").exists()


def test_two_budgets_share_one_invocation_guard_and_stop_before_the_cap(tmp_path):
    from loopy.agent.react import Budget, CostCapReached
    teacher, student = Budget(max_usd=6.0), Budget(max_usd=6.0)
    teacher.shares_cap_with, student.shares_cap_with = student, teacher
    teacher.add(4.0)
    student.add(1.5)
    teacher.check()
    student.add(1.0)
    for budget in (teacher, student):
        with pytest.raises(CostCapReached):
            budget.check()
    ledger = tmp_path / "ledger.jsonl"
    reserved = Budget(ledger=ledger, provider="openai.com", ledger_cap=90.0, reserve_usd=4.0)
    reserved.add(85.5)
    reserved.check()
    reserved.add(0.6)
    with pytest.raises(CostCapReached):
        reserved.check()


def test_a_checkpoint_is_resumed_only_by_the_same_teacher_student_and_task(tmp_path):
    state = {"messages": [], "attempts": [], "usages": [], "last_error": None, "teacher_model_key": "t",
             "small_model_key": "shared", "learn_task_id": "a_1"}
    (tmp_path / "compile_PENDING_20261127_010000.json").write_text(json.dumps(state), encoding="utf-8")
    same = {"teacher_model_key": "t", "small_model_key": "shared", "learn_task_id": "a_1"}
    assert skills_builder.compile_pending_state(tmp_path, same)["learn_task_id"] == "a_1"
    with pytest.raises(SystemExit):
        skills_builder.compile_pending_state(tmp_path, {**same, "teacher_model_key": "another"})


def test_a_request_that_fails_after_a_paid_part_reports_what_was_paid():
    from loopy.agent.llm import ModelSpec, Reply
    from loopy.agent.react import Budget
    from loopy.skills.teach import PaidRequestFailed, complete_uncut

    class Chat:
        calls = 0

        def __init__(self, spec):
            self.spec = spec

        def complete(self, messages):
            Chat.calls += 1
            if Chat.calls == 1:  # cut off by the output limit: paid for, sent again with more room
                return Reply(text="partial", input_tokens=1000, output_tokens=100, seconds=1.0, finish_reason="length")
            raise ConnectionError("provider down")

    spec = ModelSpec(key="t", role="cloud", name="t", usd_per_mtok_in=1.0, usd_per_mtok_out=1.0, max_tokens=100)
    with pytest.raises(PaidRequestFailed) as caught:
        complete_uncut(spec, [{"role": "user", "content": "x"}], Budget(), make_chat=Chat)
    assert caught.value.usage["requests"] == 1 and abs(caught.value.usage["cost_usd"] - 0.0011) < 1e-12


# ---------------------------------------------------------------- a worker killed while a paid reply is being checked
# Finding 6 of experiments/stage3/OPEN_REVIEW_FINDINGS.md: the reply used to reach the disk only after its check
# reported an interruption, so a kill during the check made the restart buy it again and left its cost off the row.

def test_a_checkpoint_replaces_the_one_before_it_and_is_read_before_any_pending_file(tmp_path):
    from loopy.skills.teach import latest_state_file, save_checkpoint
    assert latest_state_file(tmp_path, "c.json", "p_*.json") is None
    (tmp_path / "p_1.json").write_text("{}", encoding="utf-8")
    (tmp_path / "p_2.json").write_text("{}", encoding="utf-8")
    assert latest_state_file(tmp_path, "c.json", "p_*.json").name == "p_2.json"
    save_checkpoint(tmp_path / "deeper" / "c.json", {"n": 1})  # the folder is made when it is not there yet
    save_checkpoint(tmp_path / "c.json", {"n": 1})
    save_checkpoint(tmp_path / "c.json", {"n": 2})
    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8")) == {"n": 2}
    assert latest_state_file(tmp_path, "c.json", "p_*.json").name == "c.json"
    assert not list(tmp_path.glob(".*.tmp"))

    state = {"messages": [], "attempts": [], "usages": [{"requests": 1, "cost_usd": 0.2}], "last_error": None,
             "pending_reply": "paid for, not checked yet"}
    (tmp_path / "compile_PENDING_20261127_010000.json").write_text(
        json.dumps({**state, "usages": [], "pending_reply": None}), encoding="utf-8")
    save_checkpoint(tmp_path / skills_builder.COMPILE_CHECKPOINT, state)
    found = skills_builder.compile_pending_state(tmp_path)
    assert found["file"] == skills_builder.COMPILE_CHECKPOINT and found["pending_reply"] == state["pending_reply"]

    note_state = {key: [] for key in builder.RESUME_KEYS}
    note_state.update(teacher_cost_usd=0.3, student_cost_usd=0.0, teacher_calls=1, student_requests=0,
                      cut_off_requests=0, first=None, pending_reply="paid for, not checked yet")
    (tmp_path / "coach_checked_PENDING_log_20261125_010000.json").write_text(
        json.dumps({**note_state, "teacher_cost_usd": 0.0, "pending_reply": None}), encoding="utf-8")
    save_checkpoint(tmp_path / builder.CHECKPOINT, note_state)
    found = builder.pending_state(tmp_path)
    assert found["file"] == builder.CHECKPOINT and found["teacher_cost_usd"] == 0.3


USAGE = {"requests": 1, "cut_off_requests": 0, "input_tokens": 10, "output_tokens": 5, "cached_input_tokens": 0,
         "cost_usd": 0.25, "seconds": 1.0, "still_cut_off": False, "stopped_by_cap": False}


class KilledOnce:
    """A stand-in for the AppWorld bridge. `die` raises what a killed worker looks like from inside: an exit that no
    `except Exception` catches, at the moment the reply is being checked."""

    def __init__(self, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def open_task(self, *args, **kwargs):
        import types
        return types.SimpleNamespace(instruction="do it", supervisor={})

    def execute(self, code):
        import types
        self.die()
        return types.SimpleNamespace(output="ok")

    def evaluate(self):
        return {"success": True}

    def close_task(self) -> None:
        return None

    deaths = 0

    @classmethod
    def die(cls) -> None:
        if cls.deaths == 0:
            cls.deaths = 1
            raise KeyboardInterrupt


def build_setting(tmp_path, monkeypatch, module, rows):
    """A run folder with the learning runs of scenario `a`, and the module pointed at it. Returns (run folder, bought)."""
    import types
    run_dir = tmp_path / "results" / "pilot" / "r"
    (run_dir / "raw_large").mkdir(parents=True)
    (tmp_path / "scenarios.json").write_text(json.dumps({"chosen": [{"scenario_id": "a"}]}), encoding="utf-8")
    local = {"base_url": "http://localhost:1/v1", "usd_per_mtok_in": 1.0, "usd_per_mtok_out": 1.0}
    (tmp_path / "config.json").write_text(json.dumps({
        "scenario_file": "scenarios.json", "appworld_timeout_seconds": 5, "max_steps": 5, "output_char_limit": 100,
        "models": {"t": {"role": "cloud", "name": "t", **local}, "s": {"role": "small", "name": "s", **local}}}),
        encoding="utf-8")
    write_rows(run_dir, rows)
    for row in rows:
        name = f"{row['condition']}__{row['model_key']}__{row['task_id']}__r{row['repeat']}.json"
        (run_dir / "raw_large" / name).write_text(json.dumps({"instruction": "do it", "steps": []}), encoding="utf-8")
    bought = []

    def buy(spec, messages, budget, start_limit=None):
        bought.append(len(messages))
        budget.add(USAGE["cost_usd"])
        return types.SimpleNamespace(text="REPLY"), dict(USAGE)

    KilledOnce.deaths = 0
    monkeypatch.setattr(module, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(module, "LEDGER", tmp_path / "ledger.jsonl")
    monkeypatch.setattr(module, "git_state", lambda: {"commit": "c"})
    monkeypatch.setattr(module, "load_env_file", lambda path: None)
    monkeypatch.setattr(module, "AppWorldBridge", KilledOnce)
    monkeypatch.setattr(module, "complete_uncut", buy)
    return run_dir, bought


def teach_rows(run_dir: Path) -> list[dict]:
    path = run_dir / "teach.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_a_function_build_killed_during_its_check_does_not_buy_the_reply_again(tmp_path, monkeypatch):
    import types
    b = skills_builder
    run_dir, bought = build_setting(tmp_path, monkeypatch, b, [
        {"task_id": "a_1", "condition": "cloud_alone", "model_key": "t", "repeat": 1, "success": True}])
    monkeypatch.setattr(b, "build_compile_prompt", lambda instruction, steps: "PROMPT")
    monkeypatch.setattr(b, "parse_compile_reply", lambda text: types.SimpleNamespace(
        source="def f():\n    pass", validation_code=lambda: "f()", guidance=lambda: "call f"))
    monkeypatch.setattr(sys, "argv", ["build_skills.py", "--run-name", "r", "--small-model", "shared",
                                      "--cloud-model", "t", "--only", "compile", "--no-student", "--skills-dir",
                                      str(tmp_path / "skills"), "--config", str(tmp_path / "config.json"),
                                      "--max-usd", "5"])
    folder = tmp_path / "skills" / "a"
    with pytest.raises(KeyboardInterrupt):  # the worker dies inside the check of the reply it just paid for
        b.main()
    assert teach_rows(run_dir) == [] and bought == [1]
    saved = json.loads((folder / b.COMPILE_CHECKPOINT).read_text(encoding="utf-8"))
    assert saved["pending_reply"] == "REPLY" and saved["usages"][0]["cost_usd"] == 0.25

    assert b.main() == 0  # the restart
    row, = teach_rows(run_dir)
    assert bought == [1]  # nothing was bought again
    assert (row["status"], row["requests"], row["cost_usd"]) == ("built", 1, 0.25)  # and the row holds its cost
    assert row["resumed_from"] == b.COMPILE_CHECKPOINT and row["attempts"] == 1
    assert (folder / "compiled_workflow.py").exists() and not (folder / b.COMPILE_CHECKPOINT).exists()
    assert b.main() == 0 and len(teach_rows(run_dir)) == 1 and bought == [1]  # decided: a third start does nothing


def test_a_note_build_killed_during_its_check_does_not_buy_the_reply_again(tmp_path, monkeypatch):
    import types
    b = builder
    learning = {"task_id": "a_1", "repeat": 1}
    run_dir, bought = build_setting(tmp_path, monkeypatch, b, [
        {**learning, "condition": "small_alone", "model_key": "s", "success": False},
        {**learning, "condition": "cloud_alone", "model_key": "t", "success": True}])
    checks = []

    def student_run(bridge, student, instruction, supervisor, **kwargs):
        checks.append(kwargs["guidance"])
        KilledOnce.die()
        return types.SimpleNamespace(stop_reason="completed", error=None, steps=[],
                                     totals=lambda: {"cost_usd": 0.1, "requests": 2})

    monkeypatch.setattr(b, "PydanticAIChat", lambda spec: object())
    monkeypatch.setattr(b, "run_task", student_run)
    monkeypatch.setattr(b, "build_coach_prompt", lambda instruction, small, cloud: "PROMPT")
    monkeypatch.setattr(b, "parse_coach_reply", lambda text: types.SimpleNamespace(
        note="log in first", guidance=lambda: "NOTE: log in first", divergence_step=2, failure_kind="wrong_api"))
    monkeypatch.setattr(sys, "argv", ["build_coach_checked.py", "--run-name", "r", "--small-model", "s",
                                      "--cloud-model", "t", "--skills-dir", str(tmp_path / "skills"), "--config",
                                      str(tmp_path / "config.json"), "--max-usd", "5"])
    folder = tmp_path / "skills" / "a"
    with pytest.raises(KeyboardInterrupt):  # the worker dies while the student is trying the note
        b.main()
    assert teach_rows(run_dir) == [] and bought == [1] and len(checks) == 1
    saved = json.loads((folder / b.CHECKPOINT).read_text(encoding="utf-8"))
    assert saved["pending_reply"] == "REPLY" and saved["teacher_cost_usd"] == 0.25 and saved["teacher_calls"] == 1

    assert b.main() == 0  # the restart
    row, = teach_rows(run_dir)
    assert bought == [1] and len(checks) == 2  # the same reply is checked again; no second reply is bought
    assert (row["status"], row["requests"], row["teacher_cost_usd"], row["student_cost_usd"]) == ("built", 1, 0.25, 0.1)
    assert row["resumed_from"] == b.CHECKPOINT and row["attempts"] == 1 and row["divergence_step"] == 2
    assert (folder / "coach_checked_note.txt").exists() and not (folder / b.CHECKPOINT).exists()


# ---------------------------------------------------------------- a cut-off reply interrupted by a spending stop
# The request is sent again with twice the output limit each time it is cut off. When a stop came in between, the
# restart used to begin at the first limit again and pay for the same cut-off reply.

def test_an_interrupted_reply_reports_the_limit_it_reached_and_takes_it_back_on_the_restart():
    from loopy.agent.llm import ModelSpec, Reply
    from loopy.agent.react import Budget
    from loopy.skills.teach import complete_uncut

    limits = []

    class Chat:
        def __init__(self, spec):
            self.spec = spec

        def complete(self, messages):
            limits.append(self.spec.max_tokens)
            cut = self.spec.max_tokens < 400  # this reply needs 400 tokens of room
            return Reply(text="whole" if not cut else "", input_tokens=1000, output_tokens=100, seconds=1.0,
                         finish_reason="length" if cut else "stop")

    spec = ModelSpec(key="t", role="cloud", name="t", usd_per_mtok_in=1.0, usd_per_mtok_out=1.0, max_tokens=100)
    ask = [{"role": "user", "content": "x"}]
    reply, usage = complete_uncut(spec, ask, Budget(max_usd=0.002), make_chat=Chat)  # room for two requests
    assert limits == [100, 200] and usage["stopped_by_cap"] and usage["next_limit"] == 400
    reply, usage = complete_uncut(spec, ask, Budget(), make_chat=Chat, start_limit=usage["next_limit"])
    assert limits == [100, 200, 400] and reply.text == "whole" and usage["requests"] == 1  # not 100 and 200 again
    limits.clear()
    assert complete_uncut(spec, ask, Budget(), make_chat=Chat, start_limit=10 ** 9, ceiling=800)[0].text == "whole"
    assert limits == [800]  # never above the ceiling, whatever a state file says


def test_a_function_build_stopped_inside_a_cut_off_reply_restarts_at_the_limit_it_had_reached(tmp_path, monkeypatch):
    import types
    b = skills_builder
    run_dir, _ = build_setting(tmp_path, monkeypatch, b, [
        {"task_id": "a_1", "condition": "cloud_alone", "model_key": "t", "repeat": 1, "success": True}])
    asked_at = []

    def buy(spec, messages, budget, start_limit=None):
        asked_at.append(start_limit)
        if len(asked_at) == 1:  # cut off twice, then the spending stop came before the third request
            return types.SimpleNamespace(text=""), {**USAGE, "requests": 2, "cut_off_requests": 2, "cost_usd": 0.5,
                                                    "stopped_by_cap": True, "next_limit": 64000}
        return types.SimpleNamespace(text="REPLY"), dict(USAGE)

    KilledOnce.deaths = 1  # nobody is killed here
    monkeypatch.setattr(b, "complete_uncut", buy)
    monkeypatch.setattr(b, "build_compile_prompt", lambda instruction, steps: "PROMPT")
    monkeypatch.setattr(b, "parse_compile_reply", lambda text: types.SimpleNamespace(
        source="def f():\n    pass", validation_code=lambda: "f()", guidance=lambda: "call f"))
    monkeypatch.setattr(sys, "argv", ["build_skills.py", "--run-name", "r", "--small-model", "shared",
                                      "--cloud-model", "t", "--only", "compile", "--no-student", "--skills-dir",
                                      str(tmp_path / "skills"), "--config", str(tmp_path / "config.json"),
                                      "--max-usd", "5"])
    folder = tmp_path / "skills" / "a"
    assert b.main() == 0 and teach_rows(run_dir) == []  # interrupted: no row, the build stays pending
    pending, = folder.glob(b.COMPILE_PENDING_GLOB)
    assert json.loads(pending.read_text(encoding="utf-8"))["resume_limit"] == 64000
    assert not (folder / b.COMPILE_CHECKPOINT).exists()  # it became the pending file
    assert b.main() == 0
    row, = teach_rows(run_dir)
    assert asked_at == [None, 64000]  # the restart asks at the limit the reply had reached
    assert (row["status"], row["requests"], row["cut_off_requests"], row["cost_usd"]) == ("built", 3, 2, 0.75)


def test_a_note_build_stopped_inside_a_cut_off_reply_restarts_at_the_limit_it_had_reached(tmp_path, monkeypatch):
    import types
    b = builder
    learning = {"task_id": "a_1", "repeat": 1}
    run_dir, _ = build_setting(tmp_path, monkeypatch, b, [
        {**learning, "condition": "small_alone", "model_key": "s", "success": False},
        {**learning, "condition": "cloud_alone", "model_key": "t", "success": True}])
    asked_at = []

    def buy(spec, messages, budget, start_limit=None):
        asked_at.append(start_limit)
        if len(asked_at) == 1:
            return types.SimpleNamespace(text=""), {**USAGE, "requests": 2, "cut_off_requests": 2, "cost_usd": 0.5,
                                                    "stopped_by_cap": True, "next_limit": 32000}
        return types.SimpleNamespace(text="REPLY"), dict(USAGE)

    KilledOnce.deaths = 1
    monkeypatch.setattr(b, "complete_uncut", buy)
    monkeypatch.setattr(b, "PydanticAIChat", lambda spec: object())
    monkeypatch.setattr(b, "run_task", lambda *args, **kwargs: types.SimpleNamespace(
        stop_reason="completed", error=None, steps=[], totals=lambda: {"cost_usd": 0.1, "requests": 2}))
    monkeypatch.setattr(b, "build_coach_prompt", lambda instruction, small, cloud: "PROMPT")
    monkeypatch.setattr(b, "parse_coach_reply", lambda text: types.SimpleNamespace(
        note="log in first", guidance=lambda: "NOTE: log in first", divergence_step=2, failure_kind="wrong_api"))
    monkeypatch.setattr(sys, "argv", ["build_coach_checked.py", "--run-name", "r", "--small-model", "s",
                                      "--cloud-model", "t", "--skills-dir", str(tmp_path / "skills"), "--config",
                                      str(tmp_path / "config.json"), "--max-usd", "5"])
    folder = tmp_path / "skills" / "a"
    assert b.main() == 0 and teach_rows(run_dir) == []
    pending, = folder.glob(b.PENDING_GLOB)
    assert json.loads(pending.read_text(encoding="utf-8"))["resume_limit"] == 32000
    assert b.main() == 0
    row, = teach_rows(run_dir)
    assert asked_at == [None, 32000]
    assert (row["status"], row["requests"], row["cut_off_requests"], row["teacher_cost_usd"]) == ("built", 3, 2, 0.75)
