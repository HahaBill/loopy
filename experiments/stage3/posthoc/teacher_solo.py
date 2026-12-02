"""Compare the 69 Stage 3 teacher-only outcomes with the same GLM tasks from public records.

Run with `python experiments/stage3/posthoc/teacher_solo.py`. A complete comparison goes to stdout as JSON.
It reads the teacher-only launch config, its scenario manifest, both teachers' run rows, and the spend ledger.
No model credentials, AppWorld installation, or private trajectories are needed.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOL = "gpt-6.2-sol"
GLM = "glm-5.3-flash"
RETRYABLE = {"model_error", "cost_cap"}


def read_rows(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def task_grid(scenarios):
    tasks = {}
    for item in scenarios:
        scenario = item["scenario_id"]
        versions = {f"{scenario}_{v}": v for v in (1, 2, 3)}
        if set(item["task_ids"]) != set(versions):
            raise ValueError(f"Invalid version set for scenario {scenario}")
        for task, version in versions.items():
            tasks[task] = (version, item["difficulty"])
    if len(scenarios) != 23 or len(tasks) != 69:
        raise ValueError("Expected 23 distinct scenarios with three tasks each")
    return tasks


def teacher_attempts(rows, model, tasks):
    attempts = defaultdict(list)
    for row in rows:
        if row["condition"] == "cloud_alone" and row["model_key"] == model and row["task_id"] in tasks:
            attempts[row["task_id"]].append(row)
    for task, history in attempts.items():
        history.sort(key=lambda row: row["repeat"])
        if len({row["repeat"] for row in history}) != len(history):
            raise ValueError(f"Duplicate {model} repeat for {task}")
        if any(row["stop_reason"] not in RETRYABLE for row in history[:-1]):
            raise ValueError(f"{model} repeated a scored outcome for {task}")
        if any((row["version"], row["difficulty"]) != tasks[task] for row in history):
            raise ValueError(f"{model} row disagrees with the scenario manifest for {task}")
    ready = sum(history[-1]["stop_reason"] in {"completed", "max_steps", "context_overflow"}
                and isinstance(history[-1]["success"], bool)
                for history in attempts.values())
    if ready != len(tasks):
        raise ValueError(f"{model} has {ready}/{len(tasks)} scored teacher-only tasks")
    return dict(attempts)


def paired(tasks, sol, glm, *, show_ids=False):
    sol_only, glm_only = [], []
    both = 0
    for task in sorted(tasks):
        s, g = sol[task][-1]["success"], glm[task][-1]["success"]
        if s and g:
            both += 1
        elif s:
            sol_only.append(task)
        elif g:
            glm_only.append(task)
    result = {"tasks": len(tasks), "sol_passed": both + len(sol_only), "glm_passed": both + len(glm_only),
              "both_passed": both, "neither_passed": len(tasks) - both - len(sol_only) - len(glm_only),
              "sol_only": len(sol_only), "glm_only": len(glm_only),
              "sol_minus_glm_percentage_points": round(100 * (len(sol_only) - len(glm_only)) / len(tasks), 3)}
    if show_ids:
        result.update(sol_only_task_ids=sol_only, glm_only_task_ids=glm_only)
    return result


def resources(attempts, rates=None):
    rows = [row for task in sorted(attempts) for row in attempts[task]]
    n = len(attempts)
    total_cost = sum(row["cost_usd"] for row in rows)
    steps = sum(row["n_steps"] for row in rows)
    wall = sum(row["wall_seconds"] for row in rows)
    model_seconds = sum(row["model_seconds"] for row in rows)
    result = {"tasks": n, "attempts": len(rows), "requests": sum(row["requests"] for row in rows),
              "input_tokens": sum(row["input_tokens"] for row in rows),
              "output_tokens": sum(row["output_tokens"] for row in rows),
              "list_price_usd_from_rows": round(total_cost, 6), "mean_list_price_usd_per_task": round(total_cost / n, 6),
              "steps": steps, "mean_steps_per_task": round(steps / n, 2),
              "wall_seconds": round(wall, 2), "mean_wall_seconds_per_task": round(wall / n, 2),
              "model_seconds": round(model_seconds, 2), "mean_model_seconds_per_task": round(model_seconds / n, 2)}
    if rates is not None:
        covered = [row for row in rows if row.get("cached_input_tokens") is not None]
        result.update(attempts_with_cached_usage=len(covered), estimated_usd_with_cached_input=None)
        if len(covered) == len(rows) and rates.get("usd_per_mtok_cached_in") is not None:
            cached = sum(row["cached_input_tokens"] for row in covered)
            discount = cached * (rates["usd_per_mtok_in"] - rates["usd_per_mtok_cached_in"]) / 1_000_000
            result.update(cached_input_tokens=cached, estimated_usd_with_cached_input=round(total_cost - discount, 6))
    return result


def glm_ledger_cost(attempts, ledger):
    # Stage 1 logged one entry per teacher task attempt. A retry has the same note as the original attempt.
    expected = {f"cloud_alone {GLM} {task}": len(history) for task, history in attempts.items()}
    matched = [entry for entry in ledger if entry["run"] == "stage1" and entry["provider"] == "nebius.com"
               and entry["note"] in expected]
    counts = Counter(entry["note"] for entry in matched)
    for note, n_attempts in expected.items():
        if counts[note] != n_attempts:
            raise ValueError(f"{note}: expected {n_attempts} ledger entries, found {counts[note]}")
    return sum(entry["usd"] for entry in matched)


def summarize(scenarios, sol_rows, glm_rows, sol_rates, ledger):
    tasks = task_grid(scenarios)
    sol = teacher_attempts(sol_rows, SOL, tasks)
    glm = teacher_attempts(glm_rows, GLM, tasks)
    glm_resources = resources(glm)
    ledger_cost = glm_ledger_cost(glm, ledger)
    glm_resources["list_price_usd_from_ledger"] = round(ledger_cost, 6)
    glm_resources["mean_list_price_usd_per_task_from_ledger"] = round(ledger_cost / len(glm), 6)
    return {
        "overall": paired(tasks, sol, glm, show_ids=True),
        "held_out_versions_2_and_3": paired([t for t, (v, _) in tasks.items() if v != 1], sol, glm),
        "by_version": {v: paired([t for t, (version, _) in tasks.items() if version == v], sol, glm)
                       for v in (1, 2, 3)},
        "by_difficulty": {d: paired([t for t, (_, level) in tasks.items() if level == d], sol, glm)
                          for d in sorted({level for _, level in tasks.values()})},
        "resources_all_attempts": {SOL: resources(sol, sol_rates), GLM: glm_resources},
        "glm_cost_note": "The Stage 1 cost audit found that the first attempt on 0d01c76_3 omitted a paid "
                         "reply from its run row. The ledger totals include that reply and the retry. "
                         "The request, token and time totals come from the run rows.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sol-runs", type=Path, default=ROOT / "results/pilot/stage3/runs.jsonl")
    args = parser.parse_args()
    try:
        config = json.loads((ROOT / "results/pilot/stage3/teacher_solo_config.json").read_text(encoding="utf-8"))
        scenarios = json.loads((ROOT / config["scenario_file"]).read_text(encoding="utf-8"))["chosen"]
        result = summarize(scenarios, read_rows(args.sol_runs), read_rows(ROOT / "results/pilot/stage1/runs.jsonl"),
                           config["models"][SOL], read_rows(ROOT / "results/spend_ledger.jsonl"))
    except (OSError, ValueError, KeyError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
