"""Launch the personal assistant or the standalone research workflow."""

import sys


def main(argv: list[str] | None = None) -> int | None:
    args = sys.argv[1:] if argv is None else argv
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
