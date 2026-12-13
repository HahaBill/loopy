"""The demo environment: the account stays here, the agent's code runs in a separate worker process.

    env = SandboxedEnvironment(backend)   # backend: the in-memory app, or the real Todoist adapter
    env.reset(seed); env.execute(code); env.read_state(); env.supervisor; env.close()

The backend holds the account and whatever credentials it needs; it never leaves this process. The worker
(sandbox_worker.py) is started with `python -I`, an environment with no keys or tokens in it (only what Windows needs
to start Python), and a new empty working folder. It can reach the account only by asking for one API call at a time,
and only the APIs in loopy.demo.apis are served. `api_docs` and `supervisor` are answered here; `todoist` calls go to
the backend's methods of the same names.

The worker is also held by the operating system: at most 1 GB of memory and no child processes (a job object on
Windows, resource limits elsewhere); if those limits cannot be set, no code runs. A step that runs past
`timeout_seconds` is stopped inside the worker. One that does not stop (a C call such as a long
sleep) is ended by killing the worker after a further `grace_seconds`: the account keeps every change made so far, the
variables the code defined are lost, and the agent is told so.
"""

from __future__ import annotations

import itertools
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import weakref
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from loopy.demo.apis import (FAILED_PREFIX, PASSWORD, ApiError, api_descriptions, api_doc, app_descriptions,
                             need_api)
from loopy.demo.contract import SUPERVISOR

WORKER = Path(__file__).with_name("sandbox_worker.py")
MEMORY_LIMIT_BYTES = 1 << 30  # 1 GB per worker, enforced by the operating system
KEEP_FOR_PYTHON = ("SYSTEMROOT", "WINDIR")  # Windows needs these to start Python; nothing secret
MAX_MESSAGE_CHARS = 1_000_000  # the longest line read from the worker; the worker keeps its own output far shorter
OVERSIZE = "\x00oversize"  # what the reader queues instead of a line that is too long


class StepStopped(Exception):
    """The step had to be stopped by the parent: it ran out of time or sent something too large."""


@dataclass
class Execution:
    output: str
    task_completed: bool


def worker_environment() -> dict[str, str]:
    """Only what Python needs to start. No keys, no tokens, no paths into the repository."""
    return {name: os.environ[name] for name in KEEP_FOR_PYTHON if name in os.environ}


def _limit_memory_windows(process: subprocess.Popen, limit: int) -> Any:
    """Put the worker in a Windows job object: at most `limit` bytes of memory, no child processes, and killed
    when the job's handle closes. Returns the handle; raises if any step fails (the caller then refuses to run)."""
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in
                    ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount",
                     "WriteTransferCount", "OtherTransferCount")]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BasicLimits), ("IoInfo", IoCounters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
    limits = ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = 0x100 | 0x2000 | 0x8  # process memory, kill on close, process count
    limits.BasicLimitInformation.ActiveProcessLimit = 1
    limits.ProcessMemoryLimit = limit
    if not kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")
    if not kernel32.AssignProcessToJobObject(job, wintypes.HANDLE(int(process._handle))):
        raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed")
    return job


def _close_job(job: Any) -> None:
    if job:
        import ctypes
        ctypes.WinDLL("kernel32").CloseHandle(job)


def _kill(process: subprocess.Popen | None, folder: str | None, job: Any = None) -> None:
    if process is not None and process.poll() is None:
        process.kill()
        try:
            process.wait(timeout=5)
        except Exception:
            pass
    _close_job(job)
    if folder:
        shutil.rmtree(folder, ignore_errors=True)


class SandboxedEnvironment:
    def __init__(self, backend: Any, *, supervisor: dict[str, str] | None = None, today: date | None = None,
                 timeout_seconds: float = 30.0, grace_seconds: float = 5.0, python: str | None = None) -> None:
        self.backend = backend
        self.supervisor = dict(supervisor or SUPERVISOR)
        self.today = today or date.today()
        self.timeout_seconds = timeout_seconds
        self.grace_seconds = grace_seconds
        # The base interpreter, not a virtual environment's launcher (which runs Python as a child process the
        # memory limit would not cover). The worker needs only the standard library.
        self.python = python or getattr(sys, "_base_executable", None) or sys.executable
        self.worker_env = worker_environment()
        self.task_completed, self.answer, self.status = False, None, None
        self._cells = itertools.count(1)
        self._process: subprocess.Popen | None = None
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._folder: str | None = None
        self._finalizer: weakref.finalize | None = None
        self._inflight: list[threading.Thread] = []  # backend calls a stopped step left running
        self.settle_seconds = 60.0  # how long to wait for them before the account counts as unknown

    # ---- the worker
    def _start(self) -> None:
        self._folder = tempfile.mkdtemp(prefix="loopy-demo-worker-")
        self._lines = queue.Queue()
        posix_limit = None
        if os.name != "nt":
            def posix_limit() -> None:  # runs in the child before Python starts
                import resource
                resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
                resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
        self._process = subprocess.Popen(
            [self.python, "-I", str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="ascii", cwd=self._folder, env=self.worker_env,
            preexec_fn=posix_limit)
        job = None
        if os.name == "nt":
            try:  # before the worker is sent any code; if the limit cannot be set, no code runs
                job = _limit_memory_windows(self._process, MEMORY_LIMIT_BYTES)
            except Exception:
                _kill(self._process, self._folder)
                self._process = None
                raise RuntimeError("could not put the demo worker under a memory limit; refusing to run code")
        self._finalizer = weakref.finalize(self, _kill, self._process, self._folder, job)
        lines = self._lines
        stdout = self._process.stdout

        def pump() -> None:  # never holds more than one bounded line: a worker cannot fill this process's memory
            assert stdout is not None
            while True:
                line = stdout.readline(MAX_MESSAGE_CHARS + 1)
                if not line:
                    break
                if not line.endswith("\n"):
                    lines.put(OVERSIZE)
                    break
                lines.put(line)
            lines.put(None)

        threading.Thread(target=pump, daemon=True).start()
        ready = self._read(60.0)
        if ready is None or ready.get("type") != "ready":
            self._stop()
            raise RuntimeError("the demo worker did not start")
        if ready.get("guarded") is not True:  # fail closed: no agent code runs where files can still be opened
            self._stop()
            raise RuntimeError("the demo worker could still open files after arming its guard; refusing to run code")

    def _stop(self) -> None:
        if self._finalizer is not None:
            self._finalizer()  # kills the worker and removes its folder, once
        self._process, self._finalizer, self._folder = None, None, None

    def close(self) -> None:
        if self._process is not None and self._process.poll() is None and self._process.stdin is not None:
            try:
                self._send({"type": "quit"})
            except OSError:
                pass
        self._stop()

    def _send(self, message: dict[str, Any]) -> None:
        assert self._process is not None and self._process.stdin is not None
        self._process.stdin.write(json.dumps(message, default=str) + "\n")
        self._process.stdin.flush()

    def _read(self, timeout: float) -> dict[str, Any] | None:
        """The worker's next message; None if it ended. Raises queue.Empty on timeout, StepStopped if too long."""
        line = self._lines.get(timeout=max(timeout, 0.0))
        if line == OVERSIZE:
            raise StepStopped(f"the code sent a message longer than {MAX_MESSAGE_CHARS} characters")
        if line is None:
            return None
        try:
            message = json.loads(line)
        except ValueError:
            message = None
        if not isinstance(message, dict):  # a worker whose messages cannot be read is not trusted to go on
            raise StepStopped("the worker sent a message that could not be read")
        return message

    # ---- the environment
    def _settle(self) -> None:
        """Wait for backend calls that a stopped step left running. Fail closed if one never ends: a late write
        must not land after the account is graded, reset or used by the next step."""
        deadline = time.monotonic() + self.settle_seconds
        for thread in self._inflight:
            thread.join(max(deadline - time.monotonic(), 0.0))
        self._inflight = [thread for thread in self._inflight if thread.is_alive()]
        if self._inflight:
            raise RuntimeError("an app call from a stopped step is still running, so the account's state is unknown; "
                               "it is neither graded nor reset")

    def reset(self, seed: dict[str, Any]) -> None:
        self._settle()
        self.backend.reset(seed)
        self.task_completed, self.answer, self.status = False, None, None
        if self._process is not None and self._process.poll() is None:
            self._send({"type": "reset"})
            try:
                reply = self._read(30.0)
            except (queue.Empty, StepStopped):
                reply = None
            if reply is None or reply.get("type") != "ok":
                self._stop()

    def read_state(self) -> dict[str, Any]:
        self._settle()
        return self.backend.read_state(self.today)

    def execute(self, code: str) -> Execution:
        self._settle()
        if self._process is None or self._process.poll() is not None:
            self._stop()
            self._start()
        self._send({"type": "exec", "code": code, "cell": next(self._cells), "timeout": self.timeout_seconds})
        deadline = time.monotonic() + self.timeout_seconds + self.grace_seconds
        gone = "Changes it made in the apps stay; the variables it defined are gone."
        while True:
            try:
                message = self._read(deadline - time.monotonic())
                if message is None:
                    self._stop()
                    return Execution(f"{FAILED_PREFIX} the code ended the Python process. {gone}",
                                     self.task_completed)
                if message.get("type") == "call":
                    self._send(self._serve(message, deadline))
                elif message.get("type") == "done":
                    return Execution(str(message.get("output", "")), self.task_completed)
                else:  # during a step the worker only asks for calls and reports the end
                    raise StepStopped("the worker sent a message it should not send during a step")
            except queue.Empty:
                self._stop()
                return Execution(f"{FAILED_PREFIX} TimeoutError: the code ran longer than "
                                 f"{self.timeout_seconds:g} seconds and was stopped. {gone}", self.task_completed)
            except StepStopped as stopped:
                self._stop()
                return Execution(f"{FAILED_PREFIX} {stopped}, so the step was stopped. {gone}", self.task_completed)

    # ---- the APIs
    def _within(self, deadline: float, call: Any, *args: Any, **kwargs: Any) -> Any:
        """Run one backend call, but give up when the step's time is up (a stalled request cannot hold the step).

        A call given up on keeps running in its thread until the backend's own request timeout ends it, so a real
        backend must set one on every request (10 seconds is plenty). `_settle` waits for it before the account is
        read, reset or used by another step."""
        box: queue.Queue = queue.Queue(maxsize=1)

        def target() -> None:
            try:
                box.put((True, call(*args, **kwargs)))
            except BaseException as error:  # noqa: BLE001 - handed back to the caller below
                box.put((False, error))

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        try:
            ok, value = box.get(timeout=max(deadline - time.monotonic(), 0.0))
        except queue.Empty:
            self._inflight.append(thread)  # settled before the account is read, reset or used again
            raise StepStopped("an app call took longer than the step's time limit") from None
        if ok:
            return value
        raise value

    def _serve(self, message: dict[str, Any], deadline: float) -> dict[str, Any]:
        app, api = message.get("app"), message.get("api")
        args, kwargs = message.get("args") or [], message.get("kwargs") or {}
        try:
            need_api(app, api)
            if app == "api_docs":
                value = {"show_app_descriptions": app_descriptions, "show_api_descriptions": api_descriptions,
                         "show_api_doc": api_doc}[api](*args, **kwargs)
            elif app == "supervisor":
                value = self._supervisor(api, args, kwargs)
            else:
                value = self._within(deadline, getattr(self.backend, api), *args, **kwargs)
            return {"type": "result", "ok": True, "value": json.loads(json.dumps(value, default=str))}
        except StepStopped:
            raise
        except ApiError as error:
            return {"type": "result", "ok": False, "error": str(error)}
        except TypeError as error:  # wrong or missing arguments
            text = str(error).replace(f"{type(self.backend).__name__}.", "")
            return {"type": "result", "ok": False, "error": f"422: {app}.{api}: {text}"}
        except Exception as error:  # the app broke; the agent should see that, the harness should not crash
            return {"type": "result", "ok": False, "error": f"500: {app}.{api} failed: {type(error).__name__}"}

    def _supervisor(self, api: str, args: list[Any], kwargs: dict[str, Any]) -> Any:
        if api == "show_profile":
            return dict(self.supervisor)
        if api == "show_account_passwords":
            return [{"account_name": "todoist", "password": PASSWORD}]

        def complete_task(answer: Any = None, status: str = "success") -> dict[str, str]:
            if status not in ("success", "fail"):
                raise ApiError('422: status must be "success" or "fail"')
            self.task_completed, self.answer, self.status = True, answer, status
            return {"message": "Marked the active task complete."}

        return complete_task(*args, **kwargs)
