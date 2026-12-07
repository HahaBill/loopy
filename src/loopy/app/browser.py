"""Serve the same terminal assistant to a loopback browser, with one chat per tab."""

import json
import os
from pathlib import Path
import sys


def serve(args: list[str]) -> int:
    try:
        from aiohttp import web
        from textual_serve.server import Server
    except ImportError:
        print("Install the browser renderer with python -m pip install -e '.[browser]'.", file=sys.stderr)
        return 2

    address = "127.0.0.1:8000"
    local_hosts = {address, "localhost:8000"}
    local_origins = {f"http://{host}" for host in local_hosts}

    @web.middleware
    async def local_only(request, handler):
        origin = request.headers.get("Origin")
        if request.host not in local_hosts or (origin and origin not in local_origins):
            raise web.HTTPForbidden()
        return await handler(request)

    class AssistantServer(Server):
        async def _make_app(self):
            app = await super()._make_app()
            app.middlewares.append(local_only)
            return app

    # Textual starts a subprocess through a shell. Keep the command constant and pass
    # the user's arguments as data, including model names and paths containing spaces.
    old_path = os.environ.get("PATH", "")
    old_args = os.environ.get("LOOPY_BROWSER_ARGS")
    os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + old_path
    os.environ["LOOPY_BROWSER_ARGS"] = json.dumps(args)
    try:
        AssistantServer("python -m loopy.app.browser", host="127.0.0.1", port=8000,
                        public_url=f"http://{address}", title="Loopy personal assistant").serve()
    finally:
        os.environ["PATH"] = old_path
        if old_args is None:
            os.environ.pop("LOOPY_BROWSER_ARGS", None)
        else:
            os.environ["LOOPY_BROWSER_ARGS"] = old_args
    return 0


if __name__ == "__main__":
    from loopy.app.tui import main

    main(json.loads(os.environ["LOOPY_BROWSER_ARGS"]))
