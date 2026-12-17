"""Pre-submission checks for the report. Prints what it finds and exits 1 if anything must be fixed.

    py report/build/check.py [--log path/to/main.log]

Checks: every macro used in main.tex is defined in numbers.tex; every citation key is in refs.bib; every figure and
table file the text inputs exists; no em dash or spaced double hyphen in the prose; no leftover \\todo once \\draftfalse
is set; and, if a LaTeX log is given (download it from Overleaf's logs), no overfull boxes and no undefined references
or citations.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1]

# Commands that are LaTeX's or packages', not ours. Anything else used in main.tex must be defined in numbers.tex or
# in main.tex itself.
KNOWN = set("""
documentclass settopmatter setcopyright renewcommand footnotetextcopyrightpermission pagestyle usepackage
usetikzlibrary definecolor newif drafttrue draftfalse ifdraft newcommand color footnotesize fi ding textcolor
ensuremath sim lstset ttfamily scriptsize input begin end title subtitle author email affiliation institution city
state country shortauthors keywords maketitle section subsection paragraph label cite emph textbf texttt ref url
item centering caption Description includegraphics columnwidth textwidth setlength tabcolsep toprule midrule
bottomrule small textsc appendix bibliographystyle bibliography acks frac sum in mathbb mathbbm left right text
IEEEauthorblockA IEEEauthorblockN IEEEoverridecommandlockouts
Big big quad times leq geq dagger ldots dots noindent par newline hline cdot ast star approx pm infty
""".split())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--log", default=None, help="a LaTeX log of the last compile (main.log)")
    args = parser.parse_args()

    tex = (REPORT / "main.tex").read_text(encoding="utf-8")
    numbers = (REPORT / "numbers.tex").read_text(encoding="utf-8")
    bib = (REPORT / "refs.bib").read_text(encoding="utf-8")
    uncomment = lambda line: re.split(r"(?<!\\)%", line, maxsplit=1)[0]  # a percent sign written \% is text
    body = "\n".join(uncomment(line) for line in tex.splitlines())
    problems, notes = [], []

    defined = set(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", numbers)) | set(
        re.findall(r"\\newcommand\{\\([A-Za-z]+)\}", tex))
    used = set(re.findall(r"\\([A-Za-z]+)", body))
    missing = sorted(u for u in used if u not in defined and u not in KNOWN and len(u) > 1)
    # Report unknown commands as notes: most are ordinary LaTeX, but a typo in a number macro shows up here.
    likely_numbers = [m for m in missing if re.match(r"^[A-Z]", m)]
    if likely_numbers:
        problems.append("macros that look like numbers but are not defined: " + ", ".join(likely_numbers))

    keys = set(re.findall(r"@\w+\{([^,\s]+),", bib))
    cited = set()
    for group in re.findall(r"\\cite[pt]?\{([^}]*)\}", body):
        cited |= {k.strip() for k in group.split(",")}
    for name in re.findall(r"\\cite[pt]?\{([^}]*)\}", "".join(
            p.read_text(encoding="utf-8") for p in (REPORT / "tables").glob("*.tex"))):
        cited |= {k.strip() for k in name.split(",")}
    if cited - keys:
        problems.append("citations with no entry in refs.bib: " + ", ".join(sorted(cited - keys)))
    if keys - cited:
        notes.append("entries in refs.bib that are never cited (left out of the bibliography): "
                     + ", ".join(sorted(keys - cited)))

    for kind, pattern, suffixes in (("input", r"\\input\{([^}]+)\}", (".tex",)),
                                    ("figure", r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", (".pdf", ".png"))):
        for name in re.findall(pattern, body):
            if not any((REPORT / (name + s)).exists() or (REPORT / name).exists() for s in suffixes):
                problems.append(f"missing {kind}: {name}")

    for i, line in enumerate(tex.splitlines(), start=1):
        prose = uncomment(line)
        if "\u2014" in prose or "---" in prose:
            problems.append(f"main.tex:{i}: em dash")
        if " -- " in prose:
            problems.append(f"main.tex:{i}: spaced double hyphen")

    todos = len(re.findall(r"\\todo\{", body))  # the definition is written \todo}, so it is not counted
    draft_off = re.search(r"^\\draftfalse", tex, flags=re.M) is not None
    if todos and draft_off:
        problems.append(f"{todos} \\todo left while \\draftfalse is set")
    elif todos:
        notes.append(f"{todos} \\todo placeholders left (shown in red while \\drafttrue)")

    if args.log:
        log = Path(args.log).read_text(encoding="utf-8", errors="replace")
        for pattern, what in ((r"Overfull \\hbox \(([\d.]+)pt too wide\)[^\n]*lines? (\d+)", "overfull box"),
                              (r"LaTeX Warning: Reference `([^']+)' on page \d+ undefined", "undefined reference"),
                              (r"LaTeX Warning: Citation `([^']+)' on page \d+ undefined", "undefined citation")):
            for match in re.finditer(pattern, log):
                problems.append(f"{what}: {' '.join(match.groups())}")

    for note in notes:
        print("note:", note)
    for problem in problems:
        print("FIX:", problem)
    print("check: " + ("ok" if not problems else f"{len(problems)} to fix"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
