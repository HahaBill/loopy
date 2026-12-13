"""Runs the agent's code for the demo, in a process of its own. Standard library only; started by loopy.demo.sandbox.

The parent starts this file with `python -I`, an environment that holds no keys or tokens, and a new empty folder as
the working directory. The code a model writes runs here, never in the parent. Its only way to reach an app is to ask
the parent, one API call at a time, over stdin and stdout; the parent holds the account and its credentials.

Inside, two layers hold. First, the interpreter's own audit hook (PEP 578), armed right after start-up and checked
before any code runs: every file open, process, network, native or new-import call is refused, however the code got
to it. Second, the code is kept away from those calls in the first place: a short list of standard-library modules,
each seen through a view that never hands out another module; no open, eval, exec, compile, input, getattr or
setattr; no attribute or name that leads into Python's internals (anything starting with an underscore, frames,
code objects); and a time limit. The process has no keys or tokens in its environment either way.

Protocol, one JSON object per line. Parent to worker: {"type": "exec", "code", "cell", "timeout"}, {"type": "reset"},
{"type": "result", "ok", "value" | "error"}, {"type": "quit"}. Worker to parent: {"type": "ready"}, {"type": "ok"},
{"type": "call", "app", "api", "args", "kwargs"}, {"type": "done", "output"}.
"""

import ast
import builtins
import contextlib
import importlib
import io
import json
import linecache
import sys
import time
import traceback
import types

PROTOCOL_IN, PROTOCOL_OUT = sys.stdin, sys.stdout  # taken before any agent code runs
SUCCESS_OUTPUT = "Execution successful."
FAILED_PREFIX = "Execution failed."
MAX_OUTPUT_CHARS = 100_000  # what a step's output may keep; the agent is shown far less (output_char_limit)
MAX_CALL_CHARS = 200_000  # the largest API call the worker will send; the parent refuses longer messages anyway
MAX_DONE_CHARS = 500_000  # a step's reply as sent (JSON escapes can make text up to 12 times longer)

ALLOWED_MODULES = ("datetime", "json", "re", "math", "collections", "itertools", "functools", "calendar", "time",
                   "random", "statistics", "decimal", "fractions", "copy", "textwrap", "heapq", "bisect", "enum",
                   "pprint")
PRELOADED = {name: importlib.import_module(name) for name in ALLOWED_MODULES}  # loaded before the guard is armed
# Modules the standard library imports for itself at call time (datetime.strptime and time.strptime need
# _strptime). They reach guarded_import from C code only: the agent's code cannot name an underscore module.
INTERNAL = {name: importlib.import_module(name) for name in ("_strptime",)}

# Once armed, the interpreter itself refuses these, however the code got to them (PEP 578 audit hooks cannot be
# removed). After start-up the worker needs no file, process, network or native call of its own.
DENIED_EVENTS = ("open", "os.", "subprocess.", "socket.", "ctypes.", "_winapi.", "winreg.", "msvcrt.", "shutil.",
                 "urllib.", "http.", "ftplib.", "smtplib.", "poplib.", "imaplib.", "webbrowser.", "import", "glob.",
                 "tempfile.", "mmap.", "sqlite3.", "marshal.", "pickle.", "gc.", "code.__new__", "function.__new__",
                 "sys._current_frames", "builtins.input", "cpython.")
# Not denied: "sys._getframe" (collections.namedtuple and enum's functional API use it; a frame grants no file,
# process or network call, and the agent's own code cannot name frame attributes), "exec" and "compile" (the
# worker runs the agent's code with them), "sys.settrace" (the time limit), "time.sleep".


def make_guard(denied=DENIED_EVENTS):
    """The audit hook. Its list is bound when it is made, so nothing the agent's code can reach changes it, and an
    audit hook cannot be removed once added."""
    denied = tuple(denied)

    def guard(event, args, denied=denied):
        if event.startswith(denied):
            raise PermissionError(f"{event} is not allowed here")

    return guard


# Modules the worker itself relies on show the agent only what cannot reach the worker's own machinery: the
# json classes are what the worker's messages are written with, and a class can be changed.
ONLY = {"json": {"dumps", "loads", "JSONDecodeError"}}


class ModuleView:
    """What `import <module>` gives the agent: the module's public functions, classes and values, never a module."""

    def __init__(self, module):
        object.__setattr__(self, "_module", module)

    def __getattr__(self, name):
        module = object.__getattribute__(self, "_module")
        if name.startswith("_") or (module.__name__ in ONLY and name not in ONLY[module.__name__]):
            raise AttributeError(f"{name} is not available here")
        value = getattr(module, name)
        if isinstance(value, types.ModuleType):
            raise AttributeError(f"{name} is a module; it is not available here")
        return value

    def __setattr__(self, name, value):
        raise AttributeError("modules cannot be changed here")

    def __dir__(self):
        module = object.__getattribute__(self, "_module")
        return [n for n in dir(module) if not n.startswith("_")
                and not isinstance(getattr(module, n, None), types.ModuleType)
                and (module.__name__ not in ONLY or n in ONLY[module.__name__])]

    def __repr__(self):
        return f"<module {object.__getattribute__(self, '_module').__name__!r}>"
BLOCKED_BUILTINS = {"open", "exec", "eval", "compile", "input", "breakpoint", "help", "exit", "quit", "globals",
                    "locals", "vars", "memoryview", "getattr", "setattr", "delattr", "__import__", "__build_class__",
                    "__loader__", "__spec__"}
BLOCKED_ATTRIBUTES = {"gi_frame", "gi_code", "gi_yieldfrom", "cr_frame", "cr_code", "cr_await", "ag_frame", "ag_code",
                      "f_globals", "f_locals", "f_builtins", "f_back", "f_code", "tb_frame", "tb_next", "co_code",
                      "mro", "func_globals", "func_code"}


class ApiError(Exception):
    pass


ApiError.__module__ = "apis"


class CodeRefused(Exception):
    pass


def send(message):
    PROTOCOL_OUT.write(json.dumps(message, default=str) + "\n")
    PROTOCOL_OUT.flush()


def receive():
    line = PROTOCOL_IN.readline()
    if not line:
        sys.exit(0)
    return json.loads(line)


class BoundedOutput(io.TextIOBase):
    """Captures what the code prints, keeping at most `limit` characters and counting the rest."""

    def __init__(self, limit):
        self.limit, self.kept, self.size, self.dropped = limit, [], 0, 0

    def writable(self):
        return True

    def write(self, text):
        text = str(text)
        room = self.limit - self.size
        if room > 0:
            self.kept.append(text[:room])
            self.size += min(len(text), room)
        self.dropped += max(len(text) - max(room, 0), 0)
        return len(text)

    def getvalue(self):
        text = "".join(self.kept)
        return text + (f"\n... [{self.dropped} more characters of output were not kept]" if self.dropped else "")


def bounded(text):
    return text if len(text) <= MAX_OUTPUT_CHARS else text[:MAX_OUTPUT_CHARS] + "\n... [output cut]"


def call(app, api, args, kwargs):
    message = json.dumps({"type": "call", "app": app, "api": api, "args": list(args), "kwargs": kwargs},
                         default=str)
    if len(message) > MAX_CALL_CHARS:
        raise ValueError(f"the arguments of apis.{app}.{api} are too large ({len(message)} characters)")
    PROTOCOL_OUT.write(message + "\n")
    PROTOCOL_OUT.flush()
    reply = receive()
    if not reply.get("ok"):
        raise ApiError(reply.get("error", "the call failed"))
    return reply.get("value")


class App:
    def __init__(self, name):
        self.app_name = name

    def __getattr__(self, api_name):
        if api_name.startswith("_"):
            raise AttributeError(api_name)
        app_name = self.app_name
        return lambda *args, **kwargs: call(app_name, api_name, args, kwargs)


class Apis:
    def __getattr__(self, app_name):
        if app_name.startswith("_"):
            raise AttributeError(app_name)
        return App(app_name)


def guarded_import(name, globals_=None, locals_=None, fromlist=(), level=0):
    if level == 0 and name in INTERNAL:
        return INTERNAL[name]
    if level != 0 or name not in PRELOADED:
        raise ImportError(f"module {name!r} is not available here; use the standard library modules for dates, text "
                          "and math, and the apps through `apis`")
    return ModuleView(PRELOADED[name])


def fresh_namespace():
    safe = {name: getattr(builtins, name) for name in dir(builtins) if name not in BLOCKED_BUILTINS}
    safe["__import__"] = guarded_import
    safe["__build_class__"] = builtins.__build_class__  # needed by `class` statements; not reachable by name
    return {"__builtins__": safe, "__name__": "__main__", "apis": Apis()}


def refuse_internals(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Match):  # class patterns read attributes by name, out of reach of the checks below
            raise CodeRefused(f"match statements are not allowed here (line {node.lineno})")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [alias.name for alias in node.names] + ([node.module] if getattr(node, "module", None) else [])
            if any(part.startswith("_") for name in names for part in name.split(".")):
                raise CodeRefused(f"importing {names} is not allowed here (line {node.lineno})")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr in BLOCKED_ATTRIBUTES):
            raise CodeRefused(f"attribute {node.attr!r} is not allowed here (line {node.lineno})")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise CodeRefused(f"name {node.id!r} is not allowed here (line {node.lineno})")


def run(code, cell, namespace, timeout):
    filename = f"<cell {cell}>"
    linecache.cache[filename] = (len(code), None, code.splitlines(True), filename)
    buffer = BoundedOutput(MAX_OUTPUT_CHARS)
    limit = [time.monotonic() + timeout]

    def tracer(frame, event, arg):
        if time.monotonic() > limit[0]:
            raise TimeoutError(f"the code ran longer than {timeout:g} seconds")
        return tracer

    text = None
    # Everything that can run the agent's code happens in here, with its output captured and the time limit on:
    # the code itself, and the error's message, since str() of an exception the agent defined is the agent's code.
    with contextlib.redirect_stdout(buffer):
        sys.settrace(tracer)
        try:
            try:
                tree = ast.parse(code, filename)
                refuse_internals(tree)
                exec(compile(tree, filename, "exec"), namespace)
            except BaseException as error:  # noqa: BLE001 - every failure of the agent's code goes back to it
                if isinstance(error, KeyboardInterrupt):
                    raise
                limit[0] = time.monotonic() + 2.0
                try:
                    text = describe(error)
                except BaseException:  # noqa: BLE001 - the message itself failed or ran out of time
                    text = "Traceback: the error could not be described\n"
        finally:
            sys.settrace(None)
    if text is None:
        return buffer.getvalue().rstrip() or SUCCESS_OUTPUT
    text = bounded(text)  # a huge error message; what was printed is bounded already
    printed = buffer.getvalue().rstrip()
    if printed:
        text += f"\nPrinted before the error:\n{printed}"
    return f"{FAILED_PREFIX} {text}".rstrip()


def describe(error):
    frames = [frame for frame in traceback.extract_tb(error.__traceback__) if frame.filename.startswith("<cell")]
    text = "Traceback (most recent call last):\n" + "".join(traceback.format_list(frames))
    return text + "".join(traceback.format_exception_only(type(error), error))


def arm():
    """Arm the guard, then prove it holds: a worker that can still open a file must not run anyone's code."""
    sys.addaudithook(make_guard())
    try:
        with open(sys.executable, "rb"):
            return False
    except PermissionError:
        return True


def main():
    namespace = fresh_namespace()
    send({"type": "ready", "guarded": arm()})
    while True:
        message = receive()
        kind = message.get("type")
        if kind == "exec":
            output = run(message["code"], message["cell"], namespace, float(message["timeout"]))
            while len(json.dumps(output)) > MAX_DONE_CHARS:  # the size as sent, escapes included
                output = output[: len(output) // 2] + "\n... [output cut]"
            send({"type": "done", "output": output})
        elif kind == "reset":
            namespace = fresh_namespace()
            send({"type": "ok"})
        elif kind == "quit":
            return


if __name__ == "__main__":
    main()
