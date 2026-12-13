"""Recount every number the report quotes from the committed result rows and check it against the analysis of record.

    python report/build/compute.py

Writes three things, and nothing else:
  report/build/data.json   what the figures draw (counts, rates, 95% intervals)
  report/numbers.tex       one LaTeX macro per number quoted in the text
  report/tables/*.tex      the tables the report inputs

Units come from the experiments' own code (`build_units` in experiments/stage1/analyze_stage1.py), so a unit means
exactly what every protocol says it means. Every recount is compared with the result file of its stage (stages 1, 2A,
2B, 3, 3b and 3c), and the script stops on the first difference. Intervals use the protocols' bootstrap: scenarios
resampled with replacement, 10,000 resamples, seed 123, percentile 2.5 to 97.5, the same draws for every estimate.

No task text is read or written. The one exception is the error split: it opens the function runs' trajectories (they
stay in gitignored raw_large folders, under AppWorld's license) and only records whether the first failed step's
traceback passes through the function. When those files are on the machine (`--raw-root`), the counts are redone and
saved in report/build/trajectory_counts.json; when they are not, the saved counts are used.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REPORT = REPO / "report"
sys.path.insert(0, str(REPO / "src"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


s1 = _load("analyze_stage1_for_report", REPO / "experiments" / "stage1" / "analyze_stage1.py")
read_jsonl = s1.read_jsonl
latest_repeats = s1.pilot.latest_repeats

GLM, SOL = "glm-5.3-flash", "gpt-6.2-sol"
DEEPSEEK, QWEN = "deepseek-v4.1-flash", "qwen3.8-27b"
# Stages 3b and 3c repeat stage 3 with another teacher: same students, scenarios, prompts and analysis code.
LATER_TEACHERS = {"deepseek": ("stage3b", DEEPSEEK), "qwen": ("stage3c", QWEN)}
TEACHER_ORDER = ("glm", "deepseek", "qwen", "sol")  # by failed tasks their functions fixed
STUDY_LAST_DAY = "2026-12-05"  # the day stage 3c, the last stage, ran; the spend total counts ledger rows up to it
TEACHER_DISPLAY = {"glm": "GLM-5.3-Flash", "sol": "GPT-6.2 Sol", "deepseek": "DeepSeek-V4.1-Flash",
                   "qwen": "Qwen3.8-27B"}
WEAK = ("gpt-oss-120b", "gemma-3-27b", "minimax-m3.1-flash")
STRONG = ("deepseek-v4.1-flash", "qwen3.8-27b")
MIDDLE = ("nemotron-3-super-120b", "qwen3-235b-instruct")
FOUR = WEAK + ("nemotron-3-super-120b",)
TEST_VERSIONS = (2, 3)
FORMS = ("note", "function", "control")

DISPLAY = {
    "gpt-oss-120b": "gpt-oss-120b", "gemma-3-27b": "Gemma 3 27B", "minimax-m3.1-flash": "MiniMax-M3.1-Flash",
    "deepseek-v4.1-flash": "DeepSeek-V4.1-Flash", "qwen3.8-27b": "Qwen3.8-27B",
    "nemotron-3-super-120b": "Nemotron-3-Super-120B", "qwen3-235b-instruct": "Qwen3-235B-A22B",
    GLM: "GLM-5.3-Flash", SOL: "GPT-6.2 Sol",
}

# Counted by Bill (Ton Hoang Nguyen) from GPT-6.2 Sol's function-run trajectories on Dec 2, 2026. Those files are on
# his machine only, so these two numbers cannot be recounted here. They are kept in one place and flagged in the report
# source until the counting script is in the repository.
SOL_FIRST_ERROR_SPLIT = {"inside": 13, "outside": 91, "source": "Bill's trajectory count, Dec 2, 2026"}


class Mismatch(SystemExit):
    pass


def same(what: str, ours, theirs, tol: float = 1e-9) -> None:
    if isinstance(ours, float) or isinstance(theirs, float):
        if abs(float(ours) - float(theirs)) > tol:
            raise Mismatch(f"recount differs from the result file: {what}: ours {ours}, on record {theirs}")
    elif ours != theirs:
        raise Mismatch(f"recount differs from the result file: {what}: ours {ours}, on record {theirs}")


def scenario_list(path: Path) -> list[str]:
    return [item["scenario_id"] for item in json.loads(path.read_text(encoding="utf-8"))["chosen"]]


# ------------------------------------------------------------------------------------------------- statistics

DRAWS_CACHE: dict[int, list[list[int]]] = {}


def draws(n: int) -> list[list[int]]:
    if n not in DRAWS_CACHE:
        DRAWS_CACHE[n] = s1.draws(n)
    return DRAWS_CACHE[n]


def by_scenario(units: list[dict], scenarios: list[str], fields: tuple[str, ...]) -> list[list[int]]:
    """scenario -> [units, then one count per field]."""
    index = {name: i for i, name in enumerate(scenarios)}
    table = [[0] * (1 + len(fields)) for _ in scenarios]
    for unit in units:
        row = table[index[unit["scenario"]]]
        row[0] += 1
        for j, field in enumerate(fields, start=1):
            row[j] += int(bool(unit[field]))
    return table


def rate_interval(units: list[dict], scenarios: list[str], field: str) -> dict:
    """Pooled share of units with `field` true, and its bootstrap interval over scenarios."""
    table = by_scenario(units, scenarios, (field,))
    values = []
    for counts in draws(len(scenarios)):
        n = sum(c * row[0] for c, row in zip(counts, table))
        k = sum(c * row[1] for c, row in zip(counts, table))
        values.append(k / n if n else None)
    iv = s1.interval(values)
    n, k = len(units), sum(bool(u[field]) for u in units)
    return {"n": n, "k": k, "rate": k / n if n else None, "low": iv["low"], "high": iv["high"],
            "undefined": iv["n_undefined_resamples"]}


def difference_interval(units: list[dict], scenarios: list[str], a: str, b: str) -> dict:
    """Pooled share(a) minus share(b) on the same units, with its bootstrap interval."""
    table = by_scenario(units, scenarios, (a, b))
    values = []
    for counts in draws(len(scenarios)):
        n = sum(c * row[0] for c, row in zip(counts, table))
        values.append((sum(c * row[1] for c, row in zip(counts, table)) -
                       sum(c * row[2] for c, row in zip(counts, table))) / n if n else None)
    iv = s1.interval(values)
    n = len(units)
    point = (sum(bool(u[a]) for u in units) - sum(bool(u[b]) for u in units)) / n
    return {"point": point, "low": iv["low"], "high": iv["high"], "undefined": iv["n_undefined_resamples"]}


def auroc(scores_failed: list[float], scores_passed: list[float]) -> float | None:
    """Probability that a failed run got a higher forecast of failure than a passed run (ties count half)."""
    if not scores_failed or not scores_passed:
        return None
    wins = sum((f > p) + 0.5 * (f == p) for f in scores_failed for p in scores_passed)
    return wins / (len(scores_failed) * len(scores_passed))


def sign_test(plus: int, minus: int) -> float:
    """Two-sided exact sign test over clusters (ties dropped)."""
    return mcnemar_exact(plus, minus)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value on the discordant pairs (binomial, p = 1/2)."""
    from math import comb
    n, k = b + c, min(b, c)
    tail = sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


# ------------------------------------------------------------------------------------------------- the recounts

def strength_of(runs: list[dict], students: tuple[str, ...], scenarios: list[str]) -> dict:
    latest = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs)}
    out = {}
    for student in students:
        v1 = sum(bool(latest[("small_alone", student, f"{s}_1")]["success"]) for s in scenarios)
        all_tasks = sum(bool(latest[("small_alone", student, f"{s}_{v}")]["success"])
                        for s in scenarios for v in (1, 2, 3))
        out[student] = {"v1_passed": v1, "v1_tasks": len(scenarios), "all_passed": all_tasks,
                        "all_tasks": 3 * len(scenarios)}
    return out


def teacher_alone(runs: list[dict], teacher: str, scenarios: list[str], prices: dict | None = None) -> dict:
    latest = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs)}
    rows = [latest[("cloud_alone", teacher, f"{s}_{v}")] for s in scenarios for v in (1, 2, 3)]
    out = {"passed": sum(bool(r["success"]) for r in rows), "tasks": len(rows),
           "v1_passed": sum(bool(latest[("cloud_alone", teacher, f"{s}_1")]["success"]) for s in scenarios),
           "mean_cost_list": statistics.fmean(r["cost_usd"] for r in rows),
           "median_steps": statistics.median(r["n_steps"] for r in rows),
           "mean_wall_seconds": statistics.fmean(r["wall_seconds"] for r in rows)}
    if prices:
        billed = [((r["input_tokens"] - r.get("cached_input_tokens", 0)) * prices["in"] +
                   r.get("cached_input_tokens", 0) * prices["cached"] + r["output_tokens"] * prices["out"]) / 1e6
                  for r in rows]
        out["mean_cost_billed"] = statistics.fmean(billed)
        out["cached_share"] = sum(r.get("cached_input_tokens", 0) for r in rows) / sum(r["input_tokens"] for r in rows)
    return out


def per_student_rates(units: list[dict], scenarios: list[str], students: tuple[str, ...]) -> dict:
    out = {}
    for student in students:
        mine = [u for u in units if u["student"] == student]
        out[student] = {form: rate_interval(mine, scenarios, f"{form}_fixed") for form in FORMS}
    return out


def pooled_rates(units: list[dict], scenarios: list[str]) -> dict:
    return {form: rate_interval(units, scenarios, f"{form}_fixed") for form in FORMS}


def function_run_errors(runs: list[dict], students: tuple[str, ...], scenarios: list[str],
                        raw_dirs: dict[str, Path] | None) -> dict:
    """What happened in the function runs on the test tasks: passes, runs with an execution error, steps, and (when the
    trajectories are on this machine) whether the first error came from inside the function."""
    latest = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs)}
    rows = [latest[("compile", st, f"{s}_{v}")] for st in students for s in scenarios for v in TEST_VERSIONS]
    out = {"runs": len(rows), "passed": sum(bool(r["success"]) for r in rows),
           "with_error": sum(r["n_execution_failures"] > 0 for r in rows),
           "mean_errors": statistics.fmean(r["n_execution_failures"] for r in rows),
           "within_three_steps": sum(r["n_steps"] <= 3 for r in rows),
           "median_steps": statistics.median(r["n_steps"] for r in rows),
           "median_steps_failed": statistics.median([r["n_steps"] for r in rows if not r["success"]] or [0]),
           "max_steps_stops": sum(r["stop_reason"] == "max_steps" for r in rows),
           "mean_cost": statistics.fmean(r["cost_usd"] for r in rows)}
    if raw_dirs is None:
        return out
    inside = outside = first_step_call = first_step_call_passed = never_called = missing = 0
    for r in rows:
        folder = raw_dirs[r["model_key"]]
        path = folder / f"compile__{r['model_key']}__{r['task_id']}__r{r.get('repeat', 1)}.json"
        if not path.exists():
            missing += 1
            continue
        steps = json.loads(path.read_text(encoding="utf-8")).get("steps")
        if (not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps)
                or ("n_steps" in r and len(steps) != r["n_steps"])):
            # Not this run's whole trajectory (no steps, or not as many as its row counts). Counting it would read
            # as "the function was never called" and could pass the checks below, so it counts as missing and the
            # recorded counts are kept.
            missing += 1
            continue
        calls = [i for i, step in enumerate(steps) if "workflow(" in (step.get("code") or "")]
        if calls and calls[0] == 0:
            first_step_call += 1
            first_step_call_passed += int(bool(r["success"]))
        if not calls:
            never_called += 1
        failed = [step for step in steps if step.get("execution_failed")]
        if failed:
            if "in workflow" in (failed[0].get("output") or ""):
                inside += 1
            else:
                outside += 1
    out.update({"first_error_inside": inside, "first_error_outside": outside, "called_on_step_one": first_step_call,
                "called_on_step_one_passed": first_step_call_passed, "never_called": never_called,
                "trajectories_missing": missing})
    return out


# ------------------------------------------------------------------------------------------------- main

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--stage3-dir", default=str(REPO / "results" / "pilot" / "stage3"),
                        help="the stage 3 results folder (runs.jsonl, teach.jsonl, analysis_stage3.json)")
    parser.add_argument("--ledger", default=None,
                        help="the spend ledger of record (default: <stage3-dir>/../../spend_ledger.jsonl)")
    parser.add_argument("--raw-root", default=str(REPO / "results" / "pilot"),
                        help="where the private trajectories are (<raw-root>/stage1/raw_large, .../stage2a/raw_large). "
                             "Without them the trajectory counts on record are used "
                             "(report/build/trajectory_counts.json)")
    args = parser.parse_args()
    stage3_dir = Path(args.stage3_dir)
    ledger_path = Path(args.ledger) if args.ledger else stage3_dir.parent.parent / "spend_ledger.jsonl"
    for needed in (stage3_dir / "runs.jsonl", stage3_dir / "teach.jsonl", stage3_dir / "analysis_stage3.json",
                   ledger_path):
        if not needed.exists():
            raise SystemExit(f"missing: {needed}")

    P = REPO / "results" / "pilot"
    s1_runs, s1_teach = read_jsonl(P / "stage1" / "runs.jsonl"), read_jsonl(P / "stage1" / "teach.jsonl")
    a_runs, a_teach = read_jsonl(P / "stage2a" / "runs.jsonl"), read_jsonl(P / "stage2a" / "teach.jsonl")
    b_runs = read_jsonl(P / "stage2b" / "runs.jsonl")
    s3_runs, s3_teach = read_jsonl(stage3_dir / "runs.jsonl"), read_jsonl(stage3_dir / "teach.jsonl")
    rec_s1 = json.loads((P / "stage1" / "analysis_stage1_2026-11-24_postreview.json").read_text(encoding="utf-8"))
    rec_a = json.loads((P / "stage2a" / "analysis_part_a_2026-11-25.json").read_text(encoding="utf-8"))
    rec_b = json.loads((P / "stage2b" / "analysis_part_b_2026-11-24.json").read_text(encoding="utf-8"))
    rec_3 = json.loads((stage3_dir / "analysis_stage3.json").read_text(encoding="utf-8"))
    screen = json.loads((P / "stage2a" / "screen_part_a_2026-11-25.json").read_text(encoding="utf-8"))
    s1_scen = scenario_list(REPO / "experiments" / "stage1" / "scenarios.json")
    a_scen = scenario_list(REPO / "experiments" / "stage2" / "scenarios_part_a.json")
    assert len(s1_scen) == 30 and len(a_scen) == 23 and set(a_scen) <= set(s1_scen)

    # ---- stage 1, 30 scenarios, the five first students
    s1_units, s1_strength = s1.build_units(s1_runs, s1_teach, s1_scen, WEAK + STRONG, GLM)
    s1_low = [u for u in s1_units if u["note_eligible"] and u["student"] in WEAK]
    s1_up = [u for u in s1_units if u["note_eligible"] and u["student"] in STRONG]
    prim = rec_s1["primary_note_eligible"]
    same("stage 1 lower note", sum(u["note_fixed"] for u in s1_low) / len(s1_low), prim["note_lower"])
    same("stage 1 lower function", sum(u["function_fixed"] for u in s1_low) / len(s1_low), prim["function_lower"])
    same("stage 1 upper note", sum(u["note_fixed"] for u in s1_up) / len(s1_up), prim["note_upper"])
    same("stage 1 units", len(s1_low) + len(s1_up), prim["n_units"])
    same("stage 1 lower control", sum(u["control_fixed"] for u in s1_low) / len(s1_low),
         prim["generic_note_control"]["control_lower"])

    # ---- part A, 23 scenarios, all seven GLM-era students
    low_all, low_strength = s1.build_units(s1_runs, s1_teach, a_scen, WEAK, GLM)
    up_all, up_strength = s1.build_units(s1_runs, s1_teach, a_scen, STRONG, GLM)
    runs_a = s1_runs + a_runs
    teach_a = [row for row in s1_teach if row["kind"] == "compile"] + a_teach
    mid_all, mid_strength = s1.build_units(runs_a, teach_a, a_scen, MIDDLE, GLM)
    low = [u for u in low_all if u["note_eligible"]]
    up = [u for u in up_all if u["note_eligible"]]
    mid = [u for u in mid_all if u["note_eligible"]]
    glm_units = low + up + mid
    strength = {**strength_of(s1_runs, WEAK + STRONG, a_scen), **strength_of(runs_a, MIDDLE, a_scen)}
    for student, rec in rec_a["per_student"].items():
        mine = [u for u in glm_units if u["student"] == student]
        same(f"part A {student} units", len(mine), rec["n"])
        for form in FORMS:
            same(f"part A {student} {form}", sum(u[f"{form}_fixed"] for u in mine), rec[f"{form}_fixed"])
        same(f"part A {student} v1", strength[student]["v1_passed"], rec["v1_passed_alone_of_23"])
    same("part A lower tier", {"n": len(low), "note": sum(u["note_fixed"] for u in low),
                               "function": sum(u["function_fixed"] for u in low),
                               "control": sum(u["control_fixed"] for u in low)},
         {"n": 108, "note": 27, "function": 87, "control": 12})

    # ---- part B: the same function handed over as text, three weak students
    latest_b = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(b_runs)}
    latest_s1 = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(s1_runs)}
    b_units = []
    for u in low_all:
        notes = s1.final_builds(s1_teach, "coach_checked", u["student"])
        built = notes.get(u["scenario"], {}).get("status") == "built"
        b_units.append({**u, "note_built": built,
                        "text_fixed": bool(latest_b[("code_note", u["student"], u["task"])]["success"]),
                        "level": latest_s1[("small_alone", u["student"], u["task"])]["difficulty"]})
    b_primary = [u for u in b_units if u["note_built"]]
    pooled_b = rec_b["pooled"]
    same("part B units", len(b_units), pooled_b["n_failed_alone"])
    same("part B primary", len(b_primary), pooled_b["n_both_built"])
    same("part B note", sum(u["note_fixed"] for u in b_primary) / len(b_primary), pooled_b["note"])
    same("part B function", sum(u["function_fixed"] for u in b_primary) / len(b_primary), pooled_b["function"])
    same("part B text", sum(u["text_fixed"] for u in b_primary) / len(b_primary), pooled_b["text"])
    same("part B text all", sum(u["text_fixed"] for u in b_units) / len(b_units), pooled_b["text_all"])

    # ---- stage 3: the same four students with GPT-6.2 Sol as the teacher
    solo = ([r for r in s1_runs if r["condition"] == "small_alone" and r["model_key"] in WEAK] +
            [r for r in a_runs if r["condition"] == "small_alone" and r["model_key"] == "nemotron-3-super-120b"])
    runs3 = solo + s3_runs
    sol_all, _ = s1.build_units(runs3, s3_teach, a_scen, FOUR, SOL)
    sol_units = [u for u in sol_all if u["note_eligible"]]
    for student, rec in rec_3["list_price"]["per_student"].items():
        mine = [u for u in sol_units if u["student"] == student]
        same(f"stage 3 {student} units", len(mine), rec["units"])
        for form in FORMS:
            same(f"stage 3 {student} {form}", sum(u[f"{form}_fixed"] for u in mine), rec[f"{form}_fixed"])
    glm_four = [u for u in glm_units if u["student"] in FOUR]
    for student, rec in rec_3["reference_glm_5_3_flash_list_price"]["per_student"].items():
        mine = [u for u in glm_four if u["student"] == student]
        same(f"stage 3 GLM reference {student}", (len(mine), *[sum(u[f"{f}_fixed"] for u in mine) for f in FORMS]),
             (rec["units"], rec["note_fixed"], rec["function_fixed"], rec["control_fixed"]))
    key = lambda u: (u["student"], u["task"])
    glm_by, sol_by = {key(u): u for u in glm_four}, {key(u): u for u in sol_units}
    if set(glm_by) != set(sol_by):
        raise Mismatch("stage 3: the two teachers' units differ")
    paired_units = [{"student": k[0], "task": k[1], "scenario": glm_by[k]["scenario"],
                     **{f"glm_{f}": glm_by[k][f"{f}_fixed"] for f in FORMS},
                     **{f"sol_{f}": sol_by[k][f"{f}_fixed"] for f in FORMS}} for k in sorted(glm_by)]
    paired = {}
    for form in FORMS:
        both = sum(u[f"glm_{form}"] and u[f"sol_{form}"] for u in paired_units)
        only_glm = sum(u[f"glm_{form}"] and not u[f"sol_{form}"] for u in paired_units)
        only_sol = sum(u[f"sol_{form}"] and not u[f"glm_{form}"] for u in paired_units)
        neither = len(paired_units) - both - only_glm - only_sol
        diff = difference_interval(paired_units, a_scen, f"sol_{form}", f"glm_{form}")
        paired[form] = {"both": both, "only_glm": only_glm, "only_sol": only_sol, "neither": neither,
                        "sol_minus_glm": diff, "mcnemar_p": mcnemar_exact(only_glm, only_sol)}

    # the same comparison with scenarios as the unit: in how many scenarios did each teacher's help fix more units
    for form in FORMS:
        per = {}
        for u in paired_units:
            per.setdefault(u["scenario"], [0, 0])
            per[u["scenario"]][0] += int(u[f"glm_{form}"])
            per[u["scenario"]][1] += int(u[f"sol_{form}"])
        glm_more = sum(g > s for g, s in per.values())
        sol_more = sum(s > g for g, s in per.values())
        paired[form]["scenarios"] = {"glm_more": glm_more, "sol_more": sol_more,
                                     "tied": len(per) - glm_more - sol_more, "sign_p": sign_test(glm_more, sol_more)}

    # harm on test tasks the student passed alone (stage 3 four students, both teachers)
    harm = {}
    for teacher, block in (("glm", rec_3["reference_glm_5_3_flash_list_price"]), ("sol", rec_3["list_price"])):
        h = [block["per_student"][s]["harm"] for s in FOUR]
        harm[teacher] = {"passed_alone": sum(x["test_tasks_passed_alone"] for x in h),
                         "broken_by_function": sum(x["broken_by_function"] for x in h),
                         "broken_by_note": sum(x["broken_by_note"] for x in h),
                         "with_a_note": sum(x["of_those_with_a_note"] for x in h)}

    # ---- stages 3b and 3c (two more teachers, run by Harsh Kumar), and all four teachers on GLM's 122 units.
    # A teacher that failed version 1 of a scenario builds nothing there, so its help fixes none of that scenario's
    # units: the count of units fixed out of 122 charges each teacher for the scenarios it could not teach.
    stage_rows, records, teacher_keys = {"sol": (s3_runs, s3_teach)}, {"sol": rec_3}, {"glm": GLM, "sol": SOL}
    for name, (folder, model_key) in LATER_TEACHERS.items():
        for needed in ("runs.jsonl", "teach.jsonl", "analysis_stage3.json"):
            if not (P / folder / needed).exists():
                raise SystemExit(f"missing: {P / folder / needed}")
        stage_rows[name] = (read_jsonl(P / folder / "runs.jsonl"), read_jsonl(P / folder / "teach.jsonl"))
        records[name] = json.loads((P / folder / "analysis_stage3.json").read_text(encoding="utf-8"))
        teacher_keys[name] = model_key
    runs_by = {"glm": runs_a, **{name: solo + rows[0] for name, rows in stage_rows.items()}}
    teach_by = {"glm": s1_teach + a_teach, **{name: rows[1] for name, rows in stage_rows.items()}}
    all_units_by = {"glm": [u for u in low_all + mid_all if u["student"] in FOUR], "sol": sol_all}
    own_units_by = {"glm": glm_four, "sol": sol_units}
    for name in LATER_TEACHERS:
        units_all, _ = s1.build_units(runs_by[name], teach_by[name], a_scen, FOUR, teacher_keys[name])
        all_units_by[name] = units_all
        own_units_by[name] = [u for u in units_all if u["note_eligible"]]
        for student, rec in records[name]["list_price"]["per_student"].items():
            mine = [u for u in own_units_by[name] if u["student"] == student]
            same(f"{name} {student} units", len(mine), rec["units"])
            for form in FORMS:
                same(f"{name} {student} {form}", sum(u[f"{form}_fixed"] for u in mine), rec[f"{form}_fixed"])
        ref = records[name]["reference_glm_5_3_flash_list_price"]["per_student"]
        for student, rec in ref.items():
            mine = [u for u in glm_four if u["student"] == student]
            same(f"{name} GLM reference {student}", (len(mine), *[sum(u[f"{f}_fixed"] for u in mine) for f in FORMS]),
                 (rec["units"], rec["note_fixed"], rec["function_fixed"], rec["control_fixed"]))

    functions_by = {name: {sc for sc, b in s1.final_builds(teach_by[name], "compile", "shared").items()
                           if sc in a_scen and b["status"] == "built"} for name in TEACHER_ORDER}
    lookups = {name: {key(u): u for u in all_units_by[name]} for name in TEACHER_ORDER if name != "glm"}
    common = []
    for k in sorted(glm_by):
        row = {"student": k[0], "task": k[1], "scenario": glm_by[k]["scenario"]}
        for name in TEACHER_ORDER:
            theirs = glm_by[k] if name == "glm" else lookups[name][k]
            for form in FORMS:
                row[f"{name}_{form}"] = bool(theirs[f"{form}_fixed"])
            row[f"{name}_taught"] = bool(theirs["note_eligible"])
            row[f"{name}_control_ran"] = bool(theirs.get("control_ran", True))
        common.append(row)

    def against(a: str, b: str, form: str) -> dict:
        """Teacher b against teacher a on the common units: discordant counts, difference (b minus a), tests."""
        both = sum(u[f"{a}_{form}"] and u[f"{b}_{form}"] for u in common)
        only_a = sum(u[f"{a}_{form}"] and not u[f"{b}_{form}"] for u in common)
        only_b = sum(u[f"{b}_{form}"] and not u[f"{a}_{form}"] for u in common)
        per: dict = {}
        for u in common:
            cell = per.setdefault(u["scenario"], [0, 0])
            cell[0] += int(u[f"{a}_{form}"])
            cell[1] += int(u[f"{b}_{form}"])
        a_more, b_more = sum(x > y for x, y in per.values()), sum(y > x for x, y in per.values())
        return {"both": both, "only_first": only_a, "only_second": only_b,
                "neither": len(common) - both - only_a - only_b,
                "second_minus_first": difference_interval(common, a_scen, f"{b}_{form}", f"{a}_{form}"),
                "mcnemar_p": mcnemar_exact(only_a, only_b),
                "scenarios": {"first_more": a_more, "second_more": b_more, "tied": len(per) - a_more - b_more,
                              "sign_p": sign_test(a_more, b_more)}}

    shared_function_scenarios = sorted(set.intersection(*functions_by.values()), key=a_scen.index)
    four_teachers = {"units": len(common), "order": list(TEACHER_ORDER), "display": TEACHER_DISPLAY,
                     "shared_function_scenarios": len(shared_function_scenarios), "teachers": {}, "pairs": {}}
    for name in TEACHER_ORDER:
        rec = records.get(name)
        own = own_units_by[name]
        entry = {
            "model_key": teacher_keys[name],
            "units_taught": sum(u[f"{name}_taught"] for u in common),
            "functions_built": len(functions_by[name]),
            "common": {form: rate_interval(common, a_scen, f"{name}_{form}") for form in FORMS},
            "control_ran": sum(u[f"{name}_control_ran"] for u in common),
            # the generic note ran only in the scenarios a teacher could teach, so its rate is over those units
            "control_where_ran": rate_interval([u for u in common if u[f"{name}_control_ran"]], a_scen,
                                               f"{name}_control"),
            "own": {form: rate_interval(own, a_scen, f"{form}_fixed") for form in FORMS},
            "per_student": {st: {form: {"n": sum(u["student"] == st for u in common),
                                        "k": sum(u[f"{name}_{form}"] for u in common if u["student"] == st)}
                                 for form in FORMS} for st in FOUR},
            "function_runs_shared": function_run_errors(runs_by[name], FOUR, shared_function_scenarios, None),
        }
        if rec is not None:
            block_lp = rec["list_price"]
            entry["accuracy"] = block_lp["accuracy"]
            entry["notes"] = rec["notes"]
            h = [block_lp["per_student"][st]["harm"] for st in FOUR]
            entry["harm"] = {"passed_alone": sum(x["test_tasks_passed_alone"] for x in h),
                             "with_a_function": sum(x["of_those_with_a_function"] for x in h),
                             "broken_by_function": sum(x["broken_by_function"] for x in h),
                             "with_a_note": sum(x["of_those_with_a_note"] for x in h),
                             "broken_by_note": sum(x["broken_by_note"] for x in h)}
        four_teachers["teachers"][name] = entry
    for a, b in (("glm", "deepseek"), ("glm", "qwen"), ("glm", "sol"), ("deepseek", "sol"), ("qwen", "sol"),
                 ("deepseek", "qwen")):
        four_teachers["pairs"][f"{a}_{b}"] = {form: against(a, b, form) for form in FORMS}

    # A teacher's function count is lower for two reasons: scenarios with no function from it (it failed version 1,
    # or its build failed), and functions the students use less well. Separate them (after the data): compare each
    # teacher with GLM only on the units where that teacher has a function, and on the scenarios all four share.
    shared_units = [u for u in common if u["scenario"] in set(shared_function_scenarios)]
    four_teachers["shared_units"] = len(shared_units)
    for name in TEACHER_ORDER:
        mine = [u for u in common if u["scenario"] in functions_by[name]]
        entry = four_teachers["teachers"][name]
        entry["units_with_function"] = len(mine)
        entry["units_without_function"] = len(common) - len(mine)
        entry["glm_fixed_where_no_function"] = sum(u["glm_function"] for u in common
                                                   if u["scenario"] not in functions_by[name])
        entry["function_where_built"] = rate_interval(mine, a_scen, f"{name}_function")
        entry["function_shared"] = rate_interval(shared_units, a_scen, f"{name}_function")
        if name != "glm":
            entry["minus_glm_where_built"] = difference_interval(mine, a_scen, f"{name}_function", "glm_function")
            entry["minus_glm_shared"] = difference_interval(shared_units, a_scen, f"{name}_function", "glm_function")
            entry["glm_function_where_built"] = rate_interval(mine, a_scen, "glm_function")

    # everything the four students passed on the 184 test tasks: alone, and with GLM's functions (the proposal's
    # yardstick: close to the teacher's own pass rate at a fraction of its cost)
    latest_glm = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs_a)}
    test_tasks = [(st, f"{sc}_{v}") for st in FOUR for sc in a_scen for v in TEST_VERSIONS]
    four_teachers["all_test_tasks"] = {
        "tasks": len(test_tasks),
        "passed_alone": sum(bool(latest_glm[("small_alone", st, t)]["success"]) for st, t in test_tasks),
        "passed_with_glm_function": sum(bool(latest_glm[("compile", st, t)]["success"]) for st, t in test_tasks)}

    # note builds of the weak students on the 23 scenarios (stage 1's build rows)
    note_builds_23 = {}
    for st in WEAK:
        final = {sc: b["status"] for sc, b in s1.final_builds(s1_teach, "coach_checked", st).items() if sc in a_scen}
        note_builds_23[st] = {"built": sum(v == "built" for v in final.values()),
                              "attempted": sum(v in ("built", "failed_validation", "cut_off") for v in final.values())}
    # run-to-run noise: the generic note's text is the same in every stage, so its reruns differ only by the day
    reruns = [name for name in TEACHER_ORDER]
    flips = {}
    for i, a in enumerate(reruns):
        for b in reruns[i + 1:]:
            both_ran = [u for u in common if u[f"{a}_control_ran"] and u[f"{b}_control_ran"]]
            flips[f"{a}_{b}"] = {"units": len(both_ran),
                                 "flipped": sum(u[f"{a}_control"] != u[f"{b}_control"] for u in both_ran),
                                 "only_first": sum(u[f"{a}_control"] and not u[f"{b}_control"] for u in both_ran),
                                 "only_second": sum(u[f"{b}_control"] and not u[f"{a}_control"] for u in both_ran)}
    four_teachers["generic_note_reruns"] = flips

    # ---- errors in the function runs (four students, 23 scenarios, 184 runs per teacher)
    raw_root = Path(args.raw_root)
    raw = {st: raw_root / "stage1" / "raw_large" for st in WEAK}
    raw["nemotron-3-super-120b"] = raw_root / "stage2a" / "raw_large"
    have_raw = all(folder.exists() for folder in raw.values())
    counts_path = REPORT / "build" / "trajectory_counts.json"
    from_trajectories = ("first_error_inside", "first_error_outside", "called_on_step_one",
                         "called_on_step_one_passed", "never_called")
    glm_errors = function_run_errors(runs_a, FOUR, a_scen, raw if have_raw else None)
    # The folders can exist without the function runs in them (the archive of solo runs that teammates restore has
    # only the solo trajectories). Recount only when every function run's trajectory is there.
    have_raw = have_raw and glm_errors["trajectories_missing"] == 0
    if have_raw:
        if glm_errors["first_error_inside"] + glm_errors["first_error_outside"] != glm_errors["with_error"]:
            raise Mismatch("GLM's error split does not add up to its runs with an error; the counts on record "
                           "were left as they were")
        counts_path.write_text(json.dumps({
            "what": "Counts that need the private trajectories (AppWorld's license keeps them out of the repository). "
                    "compute.py rewrites the GLM entry whenever the trajectories are on the machine, and reads it "
                    "when they are not.",
            "glm": {name: glm_errors[name] for name in from_trajectories},
            "sol": SOL_FIRST_ERROR_SPLIT}, indent=1) + "\n", encoding="utf-8", newline="\n")
    else:
        glm_errors = function_run_errors(runs_a, FOUR, a_scen, None)
        glm_errors.update(json.loads(counts_path.read_text(encoding="utf-8"))["glm"])
    glm_errors.pop("trajectories_missing", None)  # so data.json is the same with and without the private files
    if glm_errors["first_error_inside"] + glm_errors["first_error_outside"] != glm_errors["with_error"]:
        raise Mismatch("GLM's error split does not add up to its runs with an error")
    errors = {"glm": glm_errors,
              "sol": {**function_run_errors(runs3, FOUR, a_scen, None),
                      "first_error_inside": SOL_FIRST_ERROR_SPLIT["inside"],
                      "first_error_outside": SOL_FIRST_ERROR_SPLIT["outside"],
                      "split_source": SOL_FIRST_ERROR_SPLIT["source"]}}
    if errors["sol"]["with_error"] != SOL_FIRST_ERROR_SPLIT["inside"] + SOL_FIRST_ERROR_SPLIT["outside"]:
        raise Mismatch("Sol's error split does not add up to the runs with an error on record")

    # ---- the teachers alone, costs, and the cost question
    teachers = {"glm": teacher_alone(s1_runs, GLM, a_scen)}
    teacher_prices = {}
    for name in ("sol", "deepseek", "qwen"):
        spec = records[name]["config"]["teacher_entry"]
        teacher_prices[name] = {"in": spec["usd_per_mtok_in"], "out": spec["usd_per_mtok_out"],
                                "cached": spec.get("usd_per_mtok_cached_in", spec["usd_per_mtok_in"])}
        teachers[name] = teacher_alone(stage_rows[name][0], teacher_keys[name], a_scen, teacher_prices[name])
        on_record = records[name]["list_price"]["teacher_alone"]
        same(f"{name} alone", (teachers[name]["passed"], teachers[name]["v1_passed"]),
             (on_record["passed"], on_record["v1_passed"]))
    assert teacher_prices["sol"] == {"in": 2.0, "cached": 0.1, "out": 10.0}, teacher_prices["sol"]
    same("GLM alone", (teachers["glm"]["passed"], round(teachers["glm"]["mean_cost_list"], 6)),
         (rec_3["reference_glm_5_3_flash_list_price"]["teacher_alone"]["passed"],
          rec_3["reference_glm_5_3_flash_list_price"]["teacher_alone"]["mean_cost_usd_all_repeats"]))
    same("Sol alone", teachers["sol"]["passed"], rec_3["list_price"]["teacher_alone"]["passed"])
    cost = {}
    cost_blocks = [("glm_list", rec_3["reference_glm_5_3_flash_list_price"]["cost_question"])]
    for name in ("sol", "deepseek", "qwen"):
        cost_blocks += [(f"{name}_list", records[name]["list_price"]["cost_question"]),
                        (f"{name}_billed", records[name]["billed_with_cached_input"]["cost_question"])]
    for name, block in cost_blocks:
        cost[name] = {tier: {"pairs": b["n_pairs"], "share_saved": b["share_of_rent_saved_by_uses"],
                             "note_cheaper_share": b["note_cheaper_share"], "interval": b["interval_95"],
                             "label": b["label"], "beats_renting": b["beats_renting_note_eligible"],
                             "note_cheaper_by_uses": b["note_cheaper_share_by_uses"]}
                      for tier, b in block.items() if isinstance(b, dict) and "n_pairs" in b}

    # ---- arm costs per run on the units' tasks (GLM era, part A file; Sol era, stage 3 file)
    arm_costs = {"glm_middle": rec_a["cost_and_steps_by_arm"], "sol": rec_3["cost_and_steps_by_arm"]}

    # ---- cost relative to renting, with intervals: stage 3's own cost rows, resampled by scenario (after the data)
    def cost_rows(runs: list[dict], teach: list[dict], teacher: str) -> list[dict]:
        units_all, _ = s1.build_units(runs, teach, a_scen, FOUR, teacher)
        rows = s1.break_even_including_failures(runs, teach, units_all, FOUR, teacher)["rows"]
        by_key: dict = {}
        for row in rows:
            if row["note_eligible"]:
                by_key.setdefault((row["student"], row["scenario"]), {})[row["form"]] = row
        return [{"scenario": k[1], **forms} for k, forms in sorted(by_key.items())
                if {"note", "function"} <= set(forms)]

    def cost_of(row: dict, uses: int) -> float:
        per_use = row["cost_usd_per_use"] if row["build_status"] == "built" else row["rent_usd_per_task"]
        return row["build_usd"] + uses * per_use

    def relative(pairs: list[dict], form: str, uses: int) -> float | None:
        rent = sum(uses * p[form]["rent_usd_per_task"] for p in pairs)
        return sum(cost_of(p[form], uses) for p in pairs) / rent if rent else None

    def relative_with_interval(pairs: list[dict]) -> dict:
        index = {s: i for i, s in enumerate(a_scen)}
        by_s = [[] for _ in a_scen]
        for p in pairs:
            by_s[index[p["scenario"]]].append(p)
        out = {}
        for form in ("note", "function"):
            out[form] = {}
            for uses in (1, 3, 10, 30):
                values = []
                for counts in draws(len(a_scen)):
                    drawn = [p for c, ps in zip(counts, by_s) for _ in range(c) for p in ps]
                    values.append(relative(drawn, form, uses))
                iv = s1.interval(values)
                out[form][str(uses)] = {"point": relative(pairs, form, uses), "low": iv["low"], "high": iv["high"]}
        return out

    cost_curves = {"glm_list": relative_with_interval(cost_rows(runs_a, s1_teach + a_teach, GLM))}
    on_record = {"glm_list": rec_3["reference_glm_5_3_flash_list_price"]["cost_question"]["all_four"]}
    for name in ("sol", "deepseek", "qwen"):
        model_key, prices = teacher_keys[name], teacher_prices[name]
        cut = (prices["in"] - prices["cached"]) / 1e6  # list price minus the cached-input price, per token
        runs_billed = [{**r, "cost_usd": r["cost_usd"] - cut * r.get("cached_input_tokens", 0)}
                       if r["model_key"] == model_key else r for r in runs_by[name]]
        teach_billed = [{**r, "cost_usd": r["cost_usd"] - cut * (r.get("teacher_cached_input_tokens", 0)
                                                                 if r["kind"] == "coach_checked"
                                                                 else r.get("cached_input_tokens", 0))}
                        for r in teach_by[name]]
        cost_curves[f"{name}_list"] = relative_with_interval(cost_rows(runs_by[name], teach_by[name], model_key))
        cost_curves[f"{name}_billed"] = relative_with_interval(cost_rows(runs_billed, teach_billed, model_key))
        on_record[f"{name}_list"] = records[name]["list_price"]["cost_question"]["all_four"]
        on_record[f"{name}_billed"] = records[name]["billed_with_cached_input"]["cost_question"]["all_four"]
    for name, block in on_record.items():
        for form in ("note", "function"):
            for uses in ("1", "3", "10", "30"):
                same(f"cost curve {name} {form} {uses}", cost_curves[name][form][uses]["point"],
                     1 - block["share_of_rent_saved_by_uses"][form][uses], tol=1e-9)

    # ---- can a student tell, before it starts, that it will fail? (its own forecast; after the data)
    def forecast_block(runs: list[dict], students: tuple[str, ...]) -> dict:
        latest = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs)}
        out, pooled_units = {}, []
        for st in students:
            rows = [latest[("small_alone", st, f"{s}_{v}")] for s in a_scen for v in (1, 2, 3)]
            rows = [r for r in rows if r.get("forecast_p_fail") is not None]
            failed = [r["forecast_p_fail"] for r in rows if not r["success"]]
            passed = [r["forecast_p_fail"] for r in rows if r["success"]]
            out[st] = {"runs": len(rows), "auroc": auroc(failed, passed),
                       "mean_forecast": statistics.fmean(r["forecast_p_fail"] for r in rows),
                       "fail_rate": len(failed) / len(rows)}
            pooled_units += [{"scenario": r["scenario_id"], "student": st, "p": r["forecast_p_fail"],
                              "failed": not r["success"]} for r in rows]
        return out, pooled_units

    fc_glm_era, fc_units = forecast_block(runs_a, WEAK + MIDDLE + STRONG)
    # pooled within-student AUROC (pairs only within a student, so strength differences do not inflate it)
    def within_auroc(units: list[dict]) -> float | None:
        wins = total = 0.0
        for st in {u["student"] for u in units}:
            f = [u["p"] for u in units if u["student"] == st and u["failed"]]
            p = [u["p"] for u in units if u["student"] == st and not u["failed"]]
            wins += sum((a > b) + 0.5 * (a == b) for a in f for b in p)
            total += len(f) * len(p)
        return wins / total if total else None

    index = {s: i for i, s in enumerate(a_scen)}
    by_s = [[] for _ in a_scen]
    for u in fc_units:
        by_s[index[u["scenario"]]].append(u)
    values = []
    for counts in draws(len(a_scen))[:2000]:  # 2,000 resamples: the AUROC is a pairwise count and slow to redo
        values.append(within_auroc([u for c, us in zip(counts, by_s) for _ in range(c) for u in us]))
    iv = s1.interval(values)
    forecast = {"per_student": fc_glm_era, "within_student_auroc": within_auroc(fc_units),
                "interval": {"low": iv["low"], "high": iv["high"], "resamples": 2000},
                "runs": len(fc_units)}

    # ---- the middle students' units by AppWorld difficulty (stage 2A's exploratory split)
    latest_a = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs_a)}
    mid_by_level = {}
    for lvl in (1, 2, 3):
        us = [u for u in mid if latest_a[("small_alone", u["student"], u["task"])]["difficulty"] == lvl]
        mid_by_level[str(lvl)] = {"n": len(us), "note": sum(u["note_fixed"] for u in us),
                                  "function": sum(u["function_fixed"] for u in us)}

    # ---- seconds and dollars per run, four students, test tasks (versions 2 and 3) of the 23 scenarios
    def per_run(runs: list[dict], condition: str, students: tuple[str, ...]) -> dict:
        latest = {(r["condition"], r["model_key"], r["task_id"]): r for r in latest_repeats(runs)}
        rows = [latest[(condition, st, f"{s}_{v}")] for st in students for s in a_scen for v in TEST_VERSIONS
                if (condition, st, f"{s}_{v}") in latest]
        return {"runs": len(rows), "mean_cost": statistics.fmean(r["cost_usd"] for r in rows),
                "mean_seconds": statistics.fmean(r["wall_seconds"] for r in rows),
                "median_steps": statistics.median(r["n_steps"] for r in rows)}

    per_run_costs = {"glm": {c: per_run(runs_a, c, FOUR) for c in ("small_alone", "coach_checked", "compile",
                                                                      "generic_note")},
                     "teacher_glm": per_run(s1_runs, "cloud_alone", (GLM,))}
    for name in ("sol", "deepseek", "qwen"):
        per_run_costs[name] = {c: per_run(runs_by[name], c, FOUR) for c in ("coach_checked", "compile", "generic_note")}
        per_run_costs[f"teacher_{name}"] = per_run(stage_rows[name][0], "cloud_alone", (teacher_keys[name],))

    # ---- build outcomes and the model list
    builds = {"stage1_function": rec_s1["builds"]["function_shared"],
              "stage1_note": rec_s1["builds"]["note_by_student"],
              "partA_note": rec_a["note_builds"], "sol": rec_3["notes"]}
    models = {}
    for config_path in (REPO / "experiments" / "stage1" / "config.json",
                        REPO / "experiments" / "stage2" / "config_part_a.json",
                        REPO / "experiments" / "stage3" / "config.json",
                        REPO / "experiments" / "stage3b" / "config.json",
                        REPO / "experiments" / "stage3c" / "config.json"):
        for key_, spec in json.loads(config_path.read_text(encoding="utf-8"))["models"].items():
            if key_ in DISPLAY and key_ not in models:
                models[key_] = {"id": spec["name"], "in": spec["usd_per_mtok_in"], "out": spec["usd_per_mtok_out"],
                                "cached": spec.get("usd_per_mtok_cached_in"),
                                "provider": "OpenAI" if "openai.com" in (spec.get("base_url") or "") else "Nebius",
                                # ModelSpec's defaults apply where a config leaves a setting out
                                "max_tokens": spec.get("max_tokens", 1500),
                                "temperature": spec["temperature"] if "temperature" in spec else 0.0,
                                "context_budget": spec.get("context_budget_tokens")}

    # ---- totals
    run_files = {"smoke": P / "smoke", "pilot 1": P / "standin1", "pilot 2": P / "pilot2", "stage 1": P / "stage1",
                 "part A": P / "stage2a", "part B": P / "stage2b", "stage 3": stage3_dir,
                 "stage 3b": P / "stage3b", "stage 3c": P / "stage3c"}
    totals = {}
    for name, folder in run_files.items():
        rows = read_jsonl(folder / "runs.jsonl")
        teach_path = folder / "teach.jsonl"
        teach_rows = read_jsonl(teach_path) if teach_path.exists() else []
        totals[name] = {"runs": len(rows), "run_cost": sum(r["cost_usd"] for r in rows),
                        "builds": len(teach_rows), "build_cost": sum(r["cost_usd"] for r in teach_rows)}
    ledger = read_jsonl(ledger_path)
    by_provider = Counter()
    for row in ledger:
        if row["time"][:10] <= STUDY_LAST_DAY:  # a later paid demo or replication is not part of the study's cost
            by_provider[row["provider"]] += row["usd"]

    data = {
        "display": DISPLAY,
        "strength": strength,
        "stage1": {"lower": pooled_rates(s1_low, s1_scen), "upper": pooled_rates(s1_up, s1_scen),
                   "strength_30": {st: {"v1_passed": v["v1_passed"], "v1_tasks": v["v1_tasks"]}
                                   for st, v in s1_strength.items()},
                   "record": {k: prim[k] for k in ("D", "H2", "D_interval_95", "H2_interval_95", "label",
                                                     "function_lower", "note_lower")} |
                             {"D_net": prim["generic_note_control"]["D_net_of_control"],
                              "D_net_interval_95": prim["generic_note_control"]["D_net_interval_95"],
                              "claim": prim["claim"]}},
        "partA": {"per_student": per_student_rates(glm_units, a_scen, WEAK + MIDDLE + STRONG),
                  "weak": pooled_rates(low, a_scen), "middle": pooled_rates(mid, a_scen),
                  "strong": pooled_rates(up, a_scen),
                  "record": {"label": rec_a["label"], "quotable": rec_a["quotable_as_thesis"],
                             "point": rec_a["point"], "intervals": rec_a["bootstrap"]["intervals_95"],
                             "harm": {s: rec_a["per_student"][s]["harm"] for s in MIDDLE},
                             "break_even": rec_a["break_even_including_failures"]["summary"]},
                  "screen": screen},
        "partB": {"primary": {f: rate_interval(b_primary, a_scen, f"{f}_fixed") for f in ("note", "text", "function")},
                  "primary_differences": {
                      "text_minus_note": difference_interval(b_primary, a_scen, "text_fixed", "note_fixed"),
                      "function_minus_text": difference_interval(b_primary, a_scen, "function_fixed", "text_fixed")},
                  "all": {f: rate_interval(b_units, a_scen, f"{f}_fixed") for f in ("text", "function")},
                  "by_level": {lvl: {"n": len(us), "function": sum(u["function_fixed"] for u in us),
                                     "text": sum(u["text_fixed"] for u in us),
                                     "function_ci": rate_interval(us, a_scen, "function_fixed"),
                                     "text_ci": rate_interval(us, a_scen, "text_fixed")}
                               for lvl in (1, 2, 3) for us in [[u for u in b_units if u["level"] == lvl]]},
                  "record": {"R": pooled_b["share_recovered"], "R_interval": rec_b["intervals_95"]["share_recovered"],
                             "F_minus_T_all": pooled_b["function_minus_text_all"],
                             "F_minus_T_all_interval": rec_b["intervals_95"]["function_minus_text_all"],
                             "label": rec_b["label"], "usage": rec_b["usage"],
                             "per_student": rec_b["per_student"]}},
        "stage3": {"glm": per_student_rates(glm_four, a_scen, FOUR), "sol": per_student_rates(sol_units, a_scen, FOUR),
                   "glm_pooled": pooled_rates(glm_four, a_scen), "sol_pooled": pooled_rates(sol_units, a_scen),
                   "paired": paired, "harm": harm, "accuracy": rec_3["list_price"]["accuracy"],
                   "notes_built": rec_3["notes"], "functions_built": rec_3["functions"]["built"]},
        "four_teachers": four_teachers,
        "note_builds_23": note_builds_23,
        "teacher_prices": teacher_prices,
        "errors": errors,
        "teachers": teachers,
        "cost": cost,
        "arm_costs": arm_costs,
        "totals": totals,
        "ledger": {"by_provider": dict(by_provider), "file": ledger_path.relative_to(REPO).as_posix()
                   if ledger_path.is_relative_to(REPO) else ledger_path.name},
        "builds": builds,
        "models": models,
        "per_run": per_run_costs,
        "cost_curves": cost_curves,
        "forecast": forecast,
        "mid_by_level": mid_by_level,
        "weak_harm": {k: rec_a["per_student"][k]["harm"] for k in WEAK},
    }
    text = json.dumps(data, indent=1, sort_keys=True)
    # No timestamp and Unix line ends: running this again on unchanged rows leaves every file byte for byte the same.
    (REPORT / "build" / "data.json").write_text(text + "\n", encoding="utf-8", newline="\n")

    import emit  # report/build/emit.py: numbers.tex and the tables, from data.json only
    emit.write_all(json.loads(text), REPORT)
    print("ok: every recount matches the result files; wrote report/build/data.json, report/numbers.tex, "
          "report/tables/")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
