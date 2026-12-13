"""Stopping the stage 3 launcher ends what it started and nothing else.

Finding 1 of experiments/stage3/OPEN_REVIEW_FINDINGS.md: the launcher used to stop with `kill 0`, which signals its
whole process group. A launcher without job control shares that group with whoever started it and with their other
jobs. This test builds exactly that: one parent shell starts an unrelated job and a runner that uses the launcher's
own stop code (experiments/stage3/jobs.sh), then the runner gets a TERM. Runs bash; no model, no AppWorld.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")

# Writes its own process id to the file named by its first argument, then becomes a long sleep with that same id.
SLEEPER = """bash -c 'echo $$ > "$0"; exec sleep 300' """

RUNNER = f"""
. "$1"
trap stop_run INT TERM
student() {{ worker; started {SLEEPER} "$2/$1.pid"; }}
student one "$2" &
WORKERS+=("$!:one")
student two "$2" &
WORKERS+=("$!:two")
echo $$ > "$2/runner.pid"
started {SLEEPER} "$2/front.pid"
"""

PARENT = f"""
{SLEEPER} "$3/outsider.pid" &
bash "$1" "$2" "$3" &
wait
"""


def posix(path: Path) -> str:
    return path.as_posix()  # Git Bash on Windows takes C:/... as it is


def shell(command: str) -> subprocess.CompletedProcess:
    return subprocess.run([BASH, "-c", command], capture_output=True, text=True, timeout=30)


def alive(pid: str) -> bool:
    return shell(f"kill -0 {pid}").returncode == 0


def wait_until(condition, seconds: float = 20.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(BASH is None, reason="needs bash")
def test_a_stop_ends_the_runners_own_jobs_and_leaves_the_rest_of_its_process_group(tmp_path):
    if sys.platform == "win32" and not shell("uname -s").stdout.startswith(("MINGW", "MSYS", "CYGWIN")):
        pytest.skip("this bash is not Git Bash (it cannot signal the processes it starts here)")
    (tmp_path / "runner.sh").write_text(RUNNER, encoding="utf-8", newline="\n")
    (tmp_path / "parent.sh").write_text(PARENT, encoding="utf-8", newline="\n")
    names = ("outsider", "runner", "front", "one", "two")
    parent = subprocess.Popen([BASH, posix(tmp_path / "parent.sh"), posix(tmp_path / "runner.sh"),
                               posix(ROOT / "experiments" / "stage3" / "jobs.sh"), posix(tmp_path)])
    pids: dict[str, str] = {}
    try:
        def all_started() -> bool:
            for name in names:
                file = tmp_path / f"{name}.pid"
                if name not in pids and file.exists() and file.read_text().strip():
                    pids[name] = file.read_text().strip()
            return len(pids) == len(names)

        assert wait_until(all_started), f"not everything started: {sorted(pids)}"
        assert all(alive(pid) for pid in pids.values())

        assert shell(f"kill -TERM {pids['runner']}").returncode == 0
        assert wait_until(lambda: not any(alive(pids[name]) for name in ("runner", "front", "one", "two"))), \
            "the runner or one of its own jobs is still running after the stop"
        assert alive(pids["outsider"]), "the stop ended a job the runner did not start"
        assert parent.poll() is None, "the stop ended the shell that started the runner"
    finally:
        for pid in pids.values():
            shell(f"kill -KILL {pid}")
        try:
            parent.wait(timeout=20)
        except subprocess.TimeoutExpired:
            parent.kill()


# ---------------------------------------------------------------- the whole launcher, with stand-in commands
# The launcher cannot be run for real in a test (it buys model requests). Here it runs from a copy of its folder in
# which "python" is a stand-in that answers the helper's commands and records every call, so its control flow runs
# from the preflight to the last line: every long command through `started`, each student in its own worker.

STAND_IN = """#!/usr/bin/env bash
echo "$*" >> "$STUB_DIR/calls.log"
case "$*" in
  *"stage3.py config-path"*) echo "experiments/stage3/config.json" ;;
  *"stage3.py run-name"*) echo "stage3" ;;
  *"stage3.py label"*) echo "STAGE 3" ;;
  *"stage3.py teacher"*) echo "teacher-x" ;;
  *"stage3.py source"*) echo "stage1" ;;
  *"stage3.py retry --condition generic_note --model gemma-3-27b"*) [ -f "$STUB_DIR/ran" ] || echo "1 a_2,b_3" ;;
  *"run_arm.py"*"--condition generic_note --model gemma-3-27b"*) touch "$STUB_DIR/ran" ;;
  *"stage3.py verify-result"*) [ -z "${STUB_NOT_OURS:-}" ] || { echo "$STUB_NOT_OURS"; exit 2; } ;;
esac
exit 0
"""


def launcher_copy(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "experiments" / "stage3").mkdir(parents=True)
    (root / ".venv" / "bin").mkdir(parents=True)
    for name in ("run_stage3.sh", "jobs.sh"):
        shutil.copy(ROOT / "experiments" / "stage3" / name, root / "experiments" / "stage3" / name)
    stand_in = root / ".venv" / "bin" / "python"
    stand_in.write_text(STAND_IN, encoding="utf-8", newline="\n")
    stand_in.chmod(0o755)
    return root


def launch(root: Path, **extra: str) -> tuple[int, str, list[str]]:
    import os
    environment = {**os.environ, "STUB_DIR": posix(root), **extra}
    environment.pop("LOOPY_STAGE3_CONFIG", None)
    done = subprocess.run([BASH, posix(root / "experiments" / "stage3" / "run_stage3.sh")], capture_output=True,
                          text=True, timeout=120, env=environment)
    return done.returncode, done.stdout + done.stderr, (root / "calls.log").read_text(encoding="utf-8").splitlines()


@pytest.mark.skipif(BASH is None, reason="needs bash")
def test_the_launcher_runs_every_step_through_to_its_result(tmp_path):
    if sys.platform == "win32" and not shell("uname -s").stdout.startswith(("MINGW", "MSYS", "CYGWIN")):
        pytest.skip("this bash is not Git Bash")
    root = launcher_copy(tmp_path)
    code, said, calls = launch(root)
    assert code == 0 and "STAGE 3 FINISHED" in said, said
    assert "kill 0" not in (ROOT / "experiments" / "stage3" / "run_stage3.sh").read_text(encoding="utf-8")
    assert sum("build_skills.py" in call for call in calls) == 2
    assert sum("build_coach_checked.py" in call for call in calls) == 8  # four students, two starts each
    redone = [call for call in calls if "run_arm.py" in call]
    assert len(redone) == 1 and "--condition generic_note --model gemma-3-27b --tasks a_2,b_3 --repeat 1" in redone[0]
    assert any("stage3.py analyze --out results/pilot/stage3/analysis_stage3.json" in call for call in calls)
    assert sum("student " in line for line in (root / "results/pilot/stage3/raw_large/console.log").read_text(
        encoding="utf-8").splitlines()) == 4  # every worker reached its last line


@pytest.mark.skipif(BASH is None, reason="needs bash")
def test_the_launcher_does_not_report_a_result_that_is_not_this_runs(tmp_path):
    if sys.platform == "win32" and not shell("uname -s").stdout.startswith(("MINGW", "MSYS", "CYGWIN")):
        pytest.skip("this bash is not Git Bash")
    root = launcher_copy(tmp_path)
    result = root / "results" / "pilot" / "stage3" / "analysis_stage3.json"
    result.parent.mkdir(parents=True)
    result.write_text("{}", encoding="utf-8")
    code, said, calls = launch(root, STUB_NOT_OURS="it was written for the teacher another-teacher")
    assert code == 1 and "STAGE 3 FINISHED" not in said
    assert "is not this run's result (it was written for the teacher another-teacher)" in said
    assert not any("stage3.py analyze" in call for call in calls)  # a result on file is never replaced
    code, said, calls = launch(root)  # the same file, accepted by the check: reported as the result
    assert code == 0 and "STAGE 3 FINISHED" in said
