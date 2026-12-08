"""Launch the personal assistant or the standalone research workflow."""

import sys


def main(argv: list[str] | None = None) -> int | None:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["notion"]:
        import argparse
        import asyncio

        parser = argparse.ArgumentParser(prog="loopy notion", description="Connect Loopy to Notion's official MCP server.")
        parser.add_argument("action", choices=["login"], help="sign in to Notion in your browser")
        parser.parse_args(args[1:])
        try:
            from loopy.research.notion_auth import authorize_notion
        except ModuleNotFoundError as error:
            if error.name != "mcp":
                raise
            parser.exit(2, "Install the research tools with python -m pip install -e '.[research]'.\n")
        try:
            asyncio.run(authorize_notion(on_url=lambda url: print(f"Authorize Loopy in your browser:\n{url}", flush=True)))
        except (RuntimeError, OSError) as error:
            parser.exit(1, f"Notion sign-in failed. {error}\n")
        print("Connected to Notion’s official MCP server.")
        return 0
    if args[:1] == ["research"]:
        from loopy.research.cli import main as research_main

        return research_main(args[1:])

    if "--browser" in args:
        from loopy.app.browser import serve

        args = [arg for arg in args if arg != "--browser"]
        if not any(arg in ("-h", "--help") for arg in args):
            return serve(args)

    from loopy.app.tui import main as tui_main

    return tui_main(args)
