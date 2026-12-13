"""Acceptance test for a demo environment. No model is called and nothing is paid.

    py experiments/demo/acceptance.py                                   # the in-memory app
    py experiments/demo/acceptance.py --env my_adapter:TodoistBackend   # a backend class (or a callable making one)

For each of the nine demo tasks it checks the three things an environment must get right:
  1. reset: after `reset(seed)`, `read_state()` equals the seed exactly (nothing missing, nothing left over), both on
     the first reset and on a second one after the reference solution has changed the account;
  2. the APIs: the task's reference solution, run through `execute`, passes every code check;
  3. the checks bite: right after a reset, doing nothing fails.
An adapter is ready for the demo when every row says ok. The reference solutions are in loopy/demo/tasks.py.
"""

from __future__ import annotations

import argparse
import importlib
import sys
import time
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from loopy.demo.contract import StateError, differences, validate_state  # noqa: E402
from loopy.demo.fake_todoist import FAILED_PREFIX, FakeTodoistEnvironment  # noqa: E402
from loopy.demo.sandbox import SandboxedEnvironment  # noqa: E402
from loopy.demo.tasks import TASKS  # noqa: E402
from loopy.eval.demo_grade import CODE, grade, task_passed  # noqa: E402


def env_factory(spec: str):
    """'fake', or module:callable returning a backend (wrapped in the sandbox here) or a whole environment."""
    if spec == "fake":
        return FakeTodoistEnvironment
    module, _, name = spec.partition(":")
    if not name:
        raise SystemExit("--env takes 'fake' or 'module:callable'")
    sys.path.insert(0, str(Path.cwd()))
    make = getattr(importlib.import_module(module), name)

    def build():
        made = make()
        return made if hasattr(made, "execute") else SandboxedEnvironment(made)

    return build


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--env", default="fake", help="'fake' or module:callable returning an environment")
    parser.add_argument("--tasks", default=None, help="comma-separated task ids (default: all nine)")
    args = parser.parse_args()
    make_env = env_factory(args.env)
    wanted = set(args.tasks.split(",")) if args.tasks else None
    known = {task.task_id for task in TASKS}
    if wanted is not None and wanted - known:
        raise SystemExit(f"unknown task ids: {sorted(wanted - known)}; the tasks are {sorted(known)}")
    today = date.today()
    checked = 0
    bad = 0
    print(f"{'task':<14} {'reset':<6} {'reference':<10} {'nothing':<8} seconds")
    for task in TASKS:
        if wanted and task.task_id not in wanted:
            continue
        notes: list[str] = []
        started = time.monotonic()
        env = make_env()
        seed = task.seed(today)
        env.reset(seed)
        first = env.read_state()
        try:
            validate_state(first)
            reset_ok = not differences(seed, first)
            notes += differences(seed, first)
        except StateError as error:
            reset_ok = False
            notes.append(f"state format: {error}")
        execution = env.execute(task.reference)
        if execution.output.startswith(FAILED_PREFIX):
            notes.append(execution.output[:600])
        state = env.read_state()
        checks = task.checks(today)
        verdicts = grade(checks, state)
        coded = {check.id for check in checks if check.test is not None}
        # every check that has code must answer yes; one that raised went to a person and is a failure here
        failed = [v.check_id for v in verdicts if v.check_id in coded and v.passed is not True]
        reference_ok = execution.task_completed and not failed
        if failed:
            notes.append(f"code checks not passed: {failed}")
        if not execution.task_completed:
            notes.append("the reference never reached apis.supervisor.complete_task()")
        env.reset(seed)  # now from an account the reference changed: everything must come back
        after = env.read_state()
        again = differences(seed, after)
        if again:
            reset_ok = False
            notes += ["after the reference ran, reset left: " + line for line in again]
        nothing_ok = task_passed(grade(task.checks(today), after)) is False
        closer = getattr(env, "close", None)
        if callable(closer):
            closer()
        checked += 1
        word = {True: "ok", False: "FAIL"}
        print(f"{task.task_id:<14} {word[reset_ok]:<6} {word[reference_ok]:<10} {word[nothing_ok]:<8} "
              f"{time.monotonic() - started:.1f}")
        for note in notes:
            print(f"    {note}")
        bad += not (reset_ok and reference_ok and nothing_ok)
    if checked == 0:
        print("no task was checked")
        return 1
    print(f"ready for the demo ({checked} task(s) checked)" if not bad else f"{bad} of {checked} task(s) not ready")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
