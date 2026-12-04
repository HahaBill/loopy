"""Runs the agent's code for the demo, in a process of its own. Standard library only; started by loopy.demo.sandbox.

The parent starts this file with `python -I`, an environment that holds no keys or tokens, and a new empty folder as
the working directory. The code a model writes runs here, never in the parent. Its only way to reach an app is to ask
the parent, one API call at a time, over stdin and stdout; the parent holds the account and its credentials.

Inside, the code also meets these limits: standard-library modules from a short list only; no open, eval, exec,
compile, input, getattr or setattr; no attribute or name that leads into Python's internals (anything starting with an
underscore, frames, code objects); and a time limit. The limits stop accidents and the usual escapes. The separate
process with nothing secret in it is what keeps the keys safe if they fail.

Protocol, one JSON object per line. Parent to worker: {"type": "exec", "code", "cell", "timeout"}, {"type": "reset"},
{"type": "result", "ok", "value" | "error"}, {"type": "quit"}. Worker to parent: {"type": "ready"}, {"type": "ok"},
{"type": "call", "app", "api", "args", "kwargs"}, {"type": "done", "output"}.
"""

import ast
import builtins
import contextlib
import io
import json
import linecache
import sys
import time
import traceback

PROTOCOL_IN, PROTOCOL_OUT = sys.stdin, sys.stdout  # taken before any agent code runs
SUCCESS_OUTPUT = "Execution successful."
FAILED_PREFIX = "Execution failed."

ALLOWED_MODULES = {"datetime", "json", "re", "math", "collections", "itertools", "functools", "calendar", "time",
                   "random", "statistics", "decimal", "fractions", "copy", "zoneinfo", "textwrap", "heapq",
                   "bisect", "enum", "pprint"}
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


def call(app, api, args, kwargs):
    send({"type": "call", "app": app, "api": api, "args": list(args), "kwargs": kwargs})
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
    if level != 0 or name.split(".")[0] not in ALLOWED_MODULES:
        raise ImportError(f"module {name!r} is not available here; use the standard library modules for dates, text "
                          "and math, and the apps through `apis`")
    return builtins.__import__(name, globals_, locals_, fromlist, level)


def fresh_namespace():
    safe = {name: getattr(builtins, name) for name in dir(builtins) if name not in BLOCKED_BUILTINS}
    safe["__import__"] = guarded_import
    safe["__build_class__"] = builtins.__build_class__  # needed by `class` statements; not reachable by name
    return {"__builtins__": safe, "__name__": "__main__", "apis": Apis()}


def refuse_internals(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr in BLOCKED_ATTRIBUTES):
            raise CodeRefused(f"attribute {node.attr!r} is not allowed here (line {node.lineno})")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise CodeRefused(f"name {node.id!r} is not allowed here (line {node.lineno})")


def run(code, cell, namespace, timeout):
    filename = f"<cell {cell}>"
    linecache.cache[filename] = (len(code), None, code.splitlines(True), filename)
    buffer = io.StringIO()
    deadline = time.monotonic() + timeout

    def tracer(frame, event, arg):
        if time.monotonic() > deadline:
            raise TimeoutError(f"the code ran longer than {timeout:g} seconds")
        return tracer

    try:
        tree = ast.parse(code, filename)
        refuse_internals(tree)
        compiled = compile(tree, filename, "exec")
        with contextlib.redirect_stdout(buffer):
            sys.settrace(tracer)
            try:
                exec(compiled, namespace)
            finally:
                sys.settrace(None)
    except BaseException as error:  # noqa: BLE001 - every failure of the agent's code goes back to the agent
        if isinstance(error, KeyboardInterrupt):
            raise
        frames = [frame for frame in traceback.extract_tb(error.__traceback__) if frame.filename.startswith("<cell")]
        text = "Traceback (most recent call last):\n" + "".join(traceback.format_list(frames))
        text += "".join(traceback.format_exception_only(type(error), error))
        printed = buffer.getvalue().rstrip()
        if printed:
            text += f"\nPrinted before the error:\n{printed}"
        return f"{FAILED_PREFIX} {text}".rstrip()
    return buffer.getvalue().rstrip() or SUCCESS_OUTPUT


def main():
    namespace = fresh_namespace()
    send({"type": "ready"})
    while True:
        message = receive()
        kind = message.get("type")
        if kind == "exec":
            send({"type": "done", "output": run(message["code"], message["cell"], namespace,
                                                float(message["timeout"]))})
        elif kind == "reset":
            namespace = fresh_namespace()
            send({"type": "ok"})
        elif kind == "quit":
            return


if __name__ == "__main__":
    main()
