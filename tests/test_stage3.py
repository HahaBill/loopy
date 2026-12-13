"""Stage 3 (OpenAI teacher, same students): costs, the buy label, completeness. Synthetic rows; no model, no AppWorld."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


import os  # noqa: E402

os.environ.pop("LOOPY_STAGE3_CONFIG", None)  # stage 3's own config, whatever the shell exports
g3 = load("stage3_helper_under_test", "experiments/stage3/stage3.py")
T = g3.TEACHER
SCEN = ["a", "b"]


def run(condition, model, task, success, repeat=1, stop="completed", cost=0.01):
    return {"condition": condition, "model_key": model, "task_id": task, "success": success, "repeat": repeat,
            "stop_reason": stop, "n_steps": 3, "cost_usd": cost, "git_commit": "c", "started": "t", "finished": "t"}


def row(form, scenario, status, build, per_use, rent, student="s", eligible=True):
    return {"student": student, "form": form, "scenario": scenario, "note_eligible": eligible,
            "build_status": status, "build_usd": build, "cost_usd_per_use": per_use, "rent_usd_per_task": rent,
            "uses_to_break_even": None}


def test_costs_rent_every_use_of_a_failed_build():
    assert g3.cost_of(row("note", "a", "built", 0.2, 0.05, 0.3), 10) == 0.2 + 10 * 0.05
    assert g3.cost_of(row("note", "a", "failed_validation", 0.2, None, 0.3), 10) == 0.2 + 10 * 0.3


def test_pairs_and_the_share_where_the_note_is_cheaper():
    rows = [row("note", "a", "built", 0.1, 0.10, 0.3), row("function", "a", "built", 0.5, 0.02, 0.3),
            row("note", "b", "built", 0.1, 0.02, 0.3), row("function", "b", "built", 0.5, 0.02, 0.3),
            row("note", "c", "built", 0.1, 0.02, 0.3, eligible=False), row("function", "c", "built", 0.5, 0.02, 0.3)]
    pairs = g3.pairs_of(rows, ("s",))
    assert [pair["scenario"] for pair in pairs] == ["a", "b"]  # c is not note-eligible
    # a: note 0.1 + 0.1k, function 0.5 + 0.02k -> the note is cheaper below 5 uses; b: the note is always cheaper
    assert g3.note_cheaper_share(pairs, 1) == 1.0 and g3.note_cheaper_share(pairs, 10) == 0.5
    assert g3.note_cheaper_share([], 10) is None


def test_buy_label():
    assert g3.buy_label(0.8, {"low": 0.6, "high": 0.9}) == "NOTE IS THE BETTER BUY"
    assert g3.buy_label(0.1, {"low": 0.0, "high": 0.3}) == "FUNCTION IS THE BETTER BUY"
    assert g3.buy_label(0.4, {"low": 0.1, "high": 0.7}) == "UNDECIDED"
    assert g3.buy_label(None, {"low": None, "high": None}) == "UNDECIDED"


def test_the_share_interval_counts_empty_draws():
    pairs = [{"student": "s", "scenario": "a", "note": row("note", "a", "built", 0.1, 0.02, 0.3),
              "function": row("function", "a", "built", 0.5, 0.02, 0.3)}]
    interval = g3.share_interval(pairs, SCEN, resamples=400, seed=1)
    assert 50 < interval["n_undefined_resamples"] < 150  # a draw of [b, b] holds no pair (about a quarter)
    assert interval["low"] == interval["high"] == 1.0


def test_billed_costs_take_the_cache_off_the_teacher_only():
    runs = [{**run("cloud_alone", T, "a_1", True, cost=0.3), "cached_input_tokens": 100_000},
            {**run("coach_checked", "s", "a_2", True, cost=0.05), "cached_input_tokens": 100_000}]
    teach = [{"kind": "compile", "cost_usd": 0.4, "cached_input_tokens": 50_000},
             {"kind": "coach_checked", "cost_usd": 0.3, "teacher_cached_input_tokens": 50_000}]
    runs_b, teach_b = g3.billed(runs, teach, price_in=2.0, price_cached=0.1)
    assert abs(runs_b[0]["cost_usd"] - (0.3 - 100_000 * 1.9 / 1e6)) < 1e-12
    assert runs_b[1]["cost_usd"] == 0.05  # a student run is billed by another provider and is not changed
    assert abs(teach_b[0]["cost_usd"] - (0.4 - 0.095)) < 1e-12 and abs(teach_b[1]["cost_usd"] - (0.3 - 0.095)) < 1e-12
    assert g3.billed(runs, teach, 2.0, None) == (runs, teach)


def test_builds_are_read_for_the_teacher_in_use(monkeypatch):
    teach = [{"kind": "compile", "small_model_key": "shared", "teacher_model_key": T, "scenario_id": "a",
              "status": "built"},
             {"kind": "compile", "small_model_key": "shared", "teacher_model_key": g3.FLASH, "scenario_id": "b",
              "status": "built"}]
    assert g3.built(teach, "compile", "shared") == {"a"}
    monkeypatch.setattr(g3, "TEACHER", g3.FLASH)
    assert g3.built(teach, "compile", "shared") == {"b"}


def test_completeness_reads_reused_solo_runs_and_flags_what_is_missing(monkeypatch):
    monkeypatch.setattr(g3, "STUDENTS", ("s",))
    solo = [run("small_alone", "s", task, ok) for task, ok in
            {"a_1": False, "a_2": False, "a_3": True, "b_1": True, "b_2": False, "b_3": False}.items()]
    own = [run("cloud_alone", T, task, True) for task in g3.all_tasks(SCEN)]
    teach = [{"kind": "compile", "small_model_key": "shared", "teacher_model_key": T, "scenario_id": s,
              "learn_task_id": f"{s}_1", "status": "built", "cost_usd": 0.1} for s in SCEN]
    teach += [{"kind": "coach_checked", "small_model_key": "s", "teacher_model_key": T, "scenario_id": "a",
               "learn_task_id": "a_1", "status": "built", "cost_usd": 0.1},
              {"kind": "coach_checked", "small_model_key": "s", "teacher_model_key": T, "scenario_id": "b",
               "learn_task_id": "b_1", "status": "skipped_small_passed", "cost_usd": 0.0}]
    assert g3.control_tasks(own + solo, "s", SCEN) == ["a_2"]
    own += [run("coach_checked", "s", t, True) for t in ("a_2", "a_3")]
    own += [run("compile", "s", t, True) for t in ("a_2", "a_3", "b_2", "b_3")]
    assert any("generic_note runs missing" in r for r in g3.incomplete_reasons(own, solo, teach, SCEN))
    assert g3.retry_lines("generic_note", "s", own + solo, teach, SCEN) == ["1 a_2"]
    own.append(run("generic_note", "s", "a_2", False))
    assert g3.incomplete_reasons(own, solo, teach, SCEN) == []
    assert any("not part of stage 3" in r for r in g3.incomplete_reasons(
        own + [run("small_alone", "s", "a_1", True)], solo, teach, SCEN))  # solo runs are reused, never rerun here
    assert any("solo" not in r and "small_alone runs missing" in r for r in g3.incomplete_reasons(
        own, solo[1:], teach, SCEN))
    assert any("cloud_alone runs missing" in r for r in g3.incomplete_reasons(own[1:], solo, teach, SCEN))


def test_the_library_sends_no_temperature_to_the_reasoning_teacher_and_zero_to_students():
    from loopy.agent.llm import ModelSpec
    import json as _json
    config = _json.loads((ROOT / "experiments/stage3/config.json").read_text(encoding="utf-8"))
    teacher = ModelSpec.from_dict(T, config["models"][T])
    assert teacher.temperature is None and "temperature" not in g3.sent_settings(teacher)
    for student in g3.STUDENTS:
        sent = g3.sent_settings(ModelSpec.from_dict(student, config["models"][student]))
        assert sent["temperature"] == 0.0 and sent["seed"] == 123
    zero = ModelSpec.from_dict(T, {**config["models"][T], "temperature": 0.0})
    assert "temperature" not in g3.sent_settings(zero)  # what the preflight refuses: configured, but never sent


def test_the_projection_stops_when_the_stage_would_pass_the_stop(tmp_path, monkeypatch):
    import json as _json
    monkeypatch.setattr(g3, "RUN_DIR", tmp_path)
    monkeypatch.setattr(g3, "LEDGER", tmp_path / "ledger.jsonl")
    config = {"ledger_caps_usd": {"openai.com": 90.0}, "ledger_reserve_usd": {"openai.com": 4.0},
              "models": {T: {"role": "cloud", "name": T, "base_url": "https://api.openai.com/v1"}}}
    assert g3.calibration_tasks(SCEN) == ["a_1", "a_2", "a_3"]  # fixed in advance, whatever ran first
    (tmp_path / "raw_large").mkdir()

    def trajectories(cut):
        steps = [{"finish_reason": "length"}] * cut + [{"finish_reason": "stop"}] * (10 - cut)
        for v in (1, 2, 3):
            (tmp_path / "raw_large" / f"cloud_alone__{T}__a_{v}__r1.json").write_text(_json.dumps({"steps": steps}))

    own = [run("cloud_alone", T, f"a_{v}", True, cost=0.3) for v in (1, 2)] + [run("cloud_alone", T, "b_1", True)]
    assert "not all on file" in g3.projection(own, config, SCEN)[0][0]  # b_1 is not a calibration task
    own.append(run("cloud_alone", T, "a_3", False, stop="model_error", cost=0.0))
    assert "not all on file" in g3.projection(own, config, SCEN)[0][0]  # an infrastructure error is not a result
    own[-1] = run("cloud_alone", T, "a_3", True, cost=0.3)
    assert "no trajectory file" in g3.projection(own, config, SCEN)[0][0]
    trajectories(cut=0)
    problems, facts = g3.projection(own, config, SCEN)
    assert problems == [] and facts["projected_more_spend_usd"] == round(0.3 * g3.RUN_EQUIVALENTS - 0.9, 2)
    assert facts["provider"] == "openai.com"
    dear = [run("cloud_alone", T, f"a_{v}", True, cost=0.6) for v in (1, 2, 3)]
    assert "would need about" in g3.projection(dear, config, SCEN)[0][0]
    trajectories(cut=3)
    assert any("cut by the output limit" in p for p in g3.projection(own, config, SCEN)[0])
    assert g3.calibration_retry_lines(own[:2], SCEN) == ["1 a_3"]


def test_a_result_file_is_written_whole_or_not_at_all(tmp_path):
    import pytest as _pytest
    with _pytest.raises(TypeError):
        g3.write_once(tmp_path / "result.json", {"not serializable": object()})
    assert not (tmp_path / "result.json").exists()
    g3.write_once(tmp_path / "result.json", {"ok": 1})
    with _pytest.raises(FileExistsError):
        g3.write_once(tmp_path / "result.json", {"ok": 2})


def test_an_existing_result_counts_only_when_it_is_whole(tmp_path):
    (tmp_path / "partial.json").write_text('{"status": "COMPL', encoding="utf-8")
    assert not g3.result_is_whole(tmp_path / "partial.json")
    g3.write_once(tmp_path / "empty.json", {"status": "COMPLETE", "list_price": {}, "billed_with_cached_input": {}})
    assert not g3.result_is_whole(tmp_path / "empty.json")
    whole = {"status": "COMPLETE", "billed_with_cached_input": {"cost_question": {"all_four": {}}},
             "list_price": {"cost_question": {"all_four": {"label": "UNDECIDED", "interval_95": {}}},
                            "accuracy": {"label": "CATCHES UP"}}}
    g3.write_once(tmp_path / "whole.json", whole)
    assert g3.result_is_whole(tmp_path / "whole.json")
    assert not list(tmp_path.glob(".*.tmp"))  # the temporary file is gone


def test_stage3b_points_the_same_code_at_deepseek_at_temperature_zero(monkeypatch):
    import json as _json
    from loopy.agent.llm import ModelSpec
    monkeypatch.setenv("LOOPY_STAGE3_CONFIG", "experiments/stage3b/config.json")
    g3b = load("stage3b_helper_under_test", "experiments/stage3/stage3.py")
    assert (g3b.TEACHER, g3b.RUN_DIR.name) == ("deepseek-v4.1-flash", "stage3b")
    assert (g3.TEACHER, g3.RUN_DIR.name) == ("gpt-6.2-sol", "stage3")  # stage 3's default is untouched
    config = _json.loads((ROOT / "experiments/stage3b/config.json").read_text(encoding="utf-8"))
    sent = g3b.sent_settings(ModelSpec.from_dict(g3b.TEACHER, config["models"][g3b.TEACHER]))
    assert sent["temperature"] == 0.0 and sent["seed"] == 123 and sent["max_completion_tokens"] == 4000
    assert config["models"][g3b.TEACHER]["role"] == "cloud" and set(config["models"]) - {g3b.TEACHER} == set(g3b.STUDENTS)


# ---------------------------------------------------------------- review findings fixed on Dec 13, 2026

def test_a_hosted_model_needs_both_prices_and_every_stage_config_has_them():
    import json as _json
    from loopy.agent.llm import ModelSpec
    hosted = {"role": "cloud", "name": "m", "base_url": "https://api.example.com/v1"}
    assert g3.unpriced(ModelSpec.from_dict("m", hosted))  # $0 on every row: no stop would ever be reached
    assert g3.unpriced(ModelSpec.from_dict("m", {**hosted, "usd_per_mtok_in": 1.0}))
    assert not g3.unpriced(ModelSpec.from_dict("m", {**hosted, "usd_per_mtok_in": 1.0, "usd_per_mtok_out": 2.0}))
    assert not g3.unpriced(ModelSpec.from_dict("m", {**hosted, "base_url": "http://localhost:8080/v1"}))
    for stage in ("stage3", "stage3b", "stage3c"):
        models = _json.loads((ROOT / "experiments" / stage / "config.json").read_text(encoding="utf-8"))["models"]
        assert not [key for key, entry in models.items() if g3.unpriced(ModelSpec.from_dict(key, entry))]


def test_a_ping_is_not_sent_once_the_stop_less_its_reserve_is_reached(tmp_path, monkeypatch):
    import pytest as _pytest
    from loopy.agent.llm import ModelSpec
    from loopy.agent.react import CostCapReached
    from loopy.eval.runlog import ledger_add
    monkeypatch.setattr(g3, "LEDGER", tmp_path / "ledger.jsonl")
    config = {"ledger_caps_usd": {"openai.com": 90.0}, "ledger_reserve_usd": {"openai.com": 4.0}}
    spec = ModelSpec.from_dict(T, {"role": "cloud", "name": T, "base_url": "https://api.openai.com/v1"})
    ledger_add(g3.LEDGER, "openai.com", 85.0, "stage3")
    g3.ping_budget(spec, config).check()
    ledger_add(g3.LEDGER, "openai.com", 1.5, "stage3")  # 86.50 of 90.00, and the last 4.00 are the reserve
    with _pytest.raises(CostCapReached):
        g3.ping_budget(spec, config).check()
    assert g3.ping_budget(spec, {"ledger_caps_usd": {"openai.com": 90.0}}).reserve_usd == 0.0


def test_an_existing_result_counts_only_when_it_is_this_runs(tmp_path):
    import hashlib
    own = [run("cloud_alone", T, "a_1", True), run("cloud_alone", T, "a_2", True)]
    ours = {"status": "COMPLETE", "billed_with_cached_input": {"cost_question": {"all_four": {}}},
            "list_price": {"cost_question": {"all_four": {"label": "UNDECIDED", "interval_95": {}}},
                           "accuracy": {"label": "CATCHES UP"}},
            "teacher": T, "config": {"sha256": hashlib.sha256(g3.CONFIG.read_bytes()).hexdigest()},
            "run_facts": {"rows": 2}}

    def reasons(name, report, rows=own):
        g3.write_once(tmp_path / name, report)
        return g3.result_reasons(tmp_path / name, rows)

    assert reasons("ours.json", ours) == []
    assert "another-teacher" in reasons("teacher.json", {**ours, "teacher": "another-teacher"})[0]
    assert "not written from" in reasons("config.json", {**ours, "config": {"sha256": "0" * 64}})[0]
    assert "counts 2 runs and 3 are on file" in reasons("rows.json", ours, own + own[:1])[0]
    structure_only = {key: value for key, value in ours.items() if key not in ("teacher", "config", "run_facts")}
    assert g3.result_is_whole(tmp_path / "ours.json") and len(reasons("structure.json", structure_only)) == 3
    (tmp_path / "partial.json").write_text('{"status": "COMPL', encoding="utf-8")
    assert g3.result_reasons(tmp_path / "partial.json", own) == ["it is not a whole result file"]


def test_each_stage_result_on_file_is_its_own_and_not_another_stages(monkeypatch):
    from loopy.eval.runlog import read_jsonl
    helpers = {"stage3": g3}
    for stage in ("stage3b", "stage3c"):
        monkeypatch.setenv("LOOPY_STAGE3_CONFIG", f"experiments/{stage}/config.json")
        helpers[stage] = load(f"{stage}_helper_for_result_check", "experiments/stage3/stage3.py")
    for stage, helper in helpers.items():
        for other in helpers:
            result = ROOT / "results" / "pilot" / other / "analysis_stage3.json"
            found = helper.result_reasons(result, read_jsonl(helper.RUN_DIR / "runs.jsonl"))
            assert (found == []) == (other == stage), (stage, other, found)


def test_the_cut_off_share_counts_the_forecast_and_replies_that_never_became_steps(tmp_path, monkeypatch):
    import json as _json
    monkeypatch.setattr(g3, "RUN_DIR", tmp_path)
    monkeypatch.setattr(g3, "LEDGER", tmp_path / "ledger.jsonl")
    config = {"ledger_caps_usd": {"openai.com": 90.0},
              "models": {T: {"role": "cloud", "name": T, "base_url": "https://api.openai.com/v1"}}}
    (tmp_path / "raw_large").mkdir()
    own = [run("cloud_alone", T, f"a_{v}", True, cost=0.01) for v in (1, 2, 3)]

    def write(trajectory):
        for v in (1, 2, 3):
            (tmp_path / "raw_large" / f"cloud_alone__{T}__a_{v}__r1.json").write_text(_json.dumps(trajectory))

    fine = [{"finish_reason": "stop"}] * 3
    write({"steps": fine, "forecast": {"finish_reason": "length"}, "unfinished_replies": []})
    problems, facts = g3.projection(own, config, SCEN)  # 1 of 4 replies a run: 25%, over the protocol's 20%
    assert any("cut by the output limit" in p for p in problems)
    assert facts["replies_cut_by_the_output_limit"] == 0.25 and facts["replies_counted"] == 12
    write({"steps": fine + fine, "forecast": {"finish_reason": "stop"}, "unfinished_replies": [{"finish_reason": "length"}]})
    problems, facts = g3.projection(own, config, SCEN)  # 1 of 8: under the rule, and the unfinished reply counts
    assert problems == [] and facts["replies_cut_by_the_output_limit"] == 0.125
    write({"steps": fine, "forecast": {"probability_of_failure": 0.1}, "unfinished_replies": []})
    problems, facts = g3.projection(own, config, SCEN)  # a forecast recorded before its finish reason was kept
    assert problems == [] and facts["replies_counted"] == 9 and facts["replies_without_a_finish_reason"] == 3
    write({"steps": fine, "forecast": None})
    assert g3.projection(own, config, SCEN)[1]["replies_counted"] == 9  # a run without a forecast


def test_a_result_is_refused_when_the_rows_on_file_no_longer_give_it():
    """The reviewer's case: the same number of rows, one outcome changed. The result on file is computed again."""
    from loopy.eval.runlog import read_jsonl
    own, teach = read_jsonl(g3.RUN_DIR / "runs.jsonl"), read_jsonl(g3.RUN_DIR / "teach.jsonl")
    scenarios = g3.scenario_ids()
    solo, result = g3.solo_rows(scenarios), g3.RUN_DIR / "analysis_stage3.json"
    assert g3.result_reasons(result, own) == [] and g3.result_differs(result, own, solo, teach, scenarios) == []
    at = next(index for index, row in enumerate(own) if row["condition"] == "compile" and row["success"])
    changed = own[:at] + [{**own[at], "success": False}] + own[at + 1:]
    assert g3.result_reasons(result, changed) == []  # the quick checks cannot see it
    assert "another result" in g3.result_differs(result, changed, solo, teach, scenarios)[0]
    rebuilt = [{**row, "status": "failed_validation"} if row["kind"] == "compile" and row["status"] == "built"
               else row for row in teach]  # a build record changed, the runs untouched
    assert g3.result_differs(result, own, solo, rebuilt, scenarios) != []
    assert "not complete" in g3.result_differs(result, own[:-1], solo, teach, scenarios)[0]


def test_only_a_passed_calibration_of_this_teachers_runs_lets_the_stage_go_on(tmp_path, monkeypatch, capsys):
    import json as _json
    from loopy.eval.runlog import read_jsonl
    scenarios = g3.scenario_ids()
    own = read_jsonl(g3.RUN_DIR / "runs.jsonl")  # stage 3's own rows, with its three calibration runs
    on_record = (ROOT / "results" / "pilot" / "stage3" / "calibration.json").read_text(encoding="utf-8")
    passed = _json.loads(on_record)
    monkeypatch.setattr(g3, "CALIBRATION_FILE", tmp_path / "calibration.json")
    monkeypatch.setattr(sys, "argv", ["stage3.py", "project"])

    def refused(text: str, rows=own) -> bool:
        g3.CALIBRATION_FILE.write_text(text, encoding="utf-8")
        return g3.kept_calibration(rows, scenarios)[0] is False

    for text in ("", "{", "[]", _json.dumps({"passed": False}), _json.dumps({"teacher_runs": 3}),
                 _json.dumps({**passed, "passed": "yes"}), _json.dumps({**passed, "teacher_runs": 0})):
        assert refused(text)
        assert g3.main() == 2 and "STOP" in capsys.readouterr().out  # the launcher stops: nothing is paid on it
    # Another stage's passed check, copied here: it is not a check of this teacher's runs.
    assert refused((ROOT / "results" / "pilot" / "stage3b" / "calibration.json").read_text(encoding="utf-8"))
    assert g3.main() == 2 and "STOP" in capsys.readouterr().out
    # This stage's own check, with no calibration run on file (a fresh results folder, or another teacher's rows).
    assert refused(on_record, rows=[row for row in own if row["condition"] != "cloud_alone"])
    assert not refused(on_record) and g3.main() == 0  # the check on record, with the runs it was made from


def test_each_calibration_on_record_is_a_passed_check_of_its_own_stage(monkeypatch):
    from loopy.eval.runlog import read_jsonl
    helpers = {"stage3": g3}
    for stage in ("stage3b", "stage3c"):
        monkeypatch.setenv("LOOPY_STAGE3_CONFIG", f"experiments/{stage}/config.json")
        helpers[stage] = load(f"{stage}_helper_for_calibration_check", "experiments/stage3/stage3.py")
    for stage, helper in helpers.items():
        own = read_jsonl(helper.RUN_DIR / "runs.jsonl")
        for other in helpers:
            monkeypatch.setattr(helper, "CALIBRATION_FILE", ROOT / "results" / "pilot" / other / "calibration.json")
            assert helper.kept_calibration(own, helper.scenario_ids())[0] is (other == stage), (stage, other)


def test_a_result_is_saved_even_where_the_disk_cannot_link(tmp_path, monkeypatch):
    import pytest as _pytest
    import loopy.eval.runlog as runlog

    def no_links(source, target):
        raise OSError("this file system has no hard links")

    monkeypatch.setattr(runlog.os, "link", no_links)
    g3.write_once(tmp_path / "calibration.json", {"passed": True})  # paid for: it must not be lost to the disk
    assert (tmp_path / "calibration.json").read_text(encoding="utf-8") == '{\n  "passed": true\n}\n'
    with _pytest.raises(FileExistsError):
        g3.write_once(tmp_path / "calibration.json", {"passed": False})
    assert '"passed": true' in (tmp_path / "calibration.json").read_text(encoding="utf-8")
    assert not list(tmp_path.glob(".*.tmp"))


def test_a_ping_is_sent_only_if_its_dearest_reply_fits_under_the_stop(tmp_path, monkeypatch):
    import pytest as _pytest
    from loopy.agent.llm import ModelSpec
    from loopy.agent.react import CostCapReached
    from loopy.eval.runlog import ledger_add
    monkeypatch.setattr(g3, "LEDGER", tmp_path / "ledger.jsonl")
    config = {"ledger_caps_usd": {"openai.com": 90.0}, "ledger_reserve_usd": {"openai.com": 4.0}}
    sol = ModelSpec.from_dict(T, {"role": "cloud", "name": T, "base_url": "https://api.openai.com/v1",
                                  "usd_per_mtok_in": 2.5, "usd_per_mtok_out": 10.0, "max_tokens": 16000})
    most = sol.cost_usd(g3.PING_PROMPT_TOKENS, 16000)
    assert 0.16 < most < 0.17  # the whole output allowance, not the one word a ping asks for
    ledger_add(g3.LEDGER, "openai.com", 85.80, "stage3")  # 20 cents under the stop less its reserve
    g3.ping_budget(sol, config).check()
    ledger_add(g3.LEDGER, "openai.com", 0.10, "stage3")  # 10 cents under: the dearest ping would pass it
    with _pytest.raises(CostCapReached):
        g3.ping_budget(sol, config).check()


def test_the_same_result_on_a_newer_python_is_still_the_same_result():
    """From Python 3.12 on the same rows give floats that differ in their last digits. Checked on 3.12: below 1e-14."""
    on_file = {"share": 0.5163934426229508, "n": 63, "label": "UNDECIDED", "interval": [0.41, 0.62], "none": None}
    assert g3.same_result(on_file, {**on_file, "share": 0.5163934426229508 + 2.3e-15})
    assert g3.same_result(on_file, {**on_file, "interval": [0.41 + 1e-15, 0.62]})
    assert not g3.same_result(on_file, {**on_file, "share": 62 / 122})  # one outcome fewer: 0.508, not 0.516
    assert not g3.same_result(on_file, {**on_file, "n": 62})
    assert not g3.same_result(on_file, {**on_file, "label": "CATCHES UP"})
    assert not g3.same_result(on_file, {**on_file, "interval": [0.41]})
    assert not g3.same_result(on_file, {key: value for key, value in on_file.items() if key != "none"})
    assert not g3.same_result({"flag": True}, {"flag": 1}) and not g3.same_result({"n": None}, {"n": 0})


def test_a_reply_without_a_finish_reason_is_not_counted_as_not_cut(tmp_path, monkeypatch):
    import json as _json
    monkeypatch.setattr(g3, "RUN_DIR", tmp_path)
    monkeypatch.setattr(g3, "LEDGER", tmp_path / "ledger.jsonl")
    config = {"ledger_caps_usd": {"openai.com": 90.0},
              "models": {T: {"role": "cloud", "name": T, "base_url": "https://api.openai.com/v1"}}}
    (tmp_path / "raw_large").mkdir()
    own = [run("cloud_alone", T, f"a_{v}", True, cost=0.01) for v in (1, 2, 3)]

    def write(steps):
        for v in (1, 2, 3):
            (tmp_path / "raw_large" / f"cloud_alone__{T}__a_{v}__r1.json").write_text(_json.dumps({"steps": steps}))

    write([{"finish_reason": "length"}] + [{"finish_reason": "stop"}] * 3 + [{"finish_reason": None}] * 2)
    problems, facts = g3.projection(own, config, SCEN)  # 1 of the 4 known: 25%, not 1 of 6
    assert facts["replies_cut_by_the_output_limit"] == 0.25 and facts["replies_without_a_finish_reason"] == 6
    assert any("cut by the output limit" in p for p in problems)
    write([{"finish_reason": None}] * 4)
    assert any("cannot be checked" in p for p in g3.projection(own, config, SCEN)[0])  # nothing known: no pass
