"""Select the research workflow or the existing chat TUI."""

import sys


def main(argv: list[str] | None = None) -> int | None:
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["research"]:
        from loopy.research.cli import main as research_main

        return research_main(args[1:])

    from loopy.app.tui import main as tui_main

    return tui_main(args)
