"""Write BibTeX entries for arXiv papers from arXiv's own metadata, with every author, and a refs.json to verify them.

    curl -sSL "https://export.arxiv.org/api/query?id_list=<ids>&max_results=100" -o arxiv.xml
    py report/build/bib_from_arxiv.py arxiv.xml report/build/refs_arxiv.json > report/build/arxiv.bib
    cat report/build/arxiv.bib report/build/manual.bib > report/refs.bib

Venues are added only where we know the paper appeared (VENUES below); everything else stays an arXiv preprint.
Then check every entry: py -I ~/.claude/skills/lit-sprint/lit.py verify-file report/refs.json
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

try:  # arXiv's feed is trusted, but parse it the safe way when defusedxml is installed
    import defusedxml.ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET

NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
VENUES = {  # id -> (entry type, booktitle, year, publisher, address); empty strings are left out
    "2407.18901": ("inproceedings", "Proceedings of the 62nd Annual Meeting of the Association for Computational "
                                    "Linguistics (ACL)", 2024, "Association for Computational Linguistics",
                   "Bangkok, Thailand"),
    "2210.03629": ("inproceedings", "International Conference on Learning Representations (ICLR)", 2023,
                   "OpenReview.net", "Kigali, Rwanda"),
    "2305.17126": ("inproceedings", "International Conference on Learning Representations (ICLR)", 2024,
                   "OpenReview.net", "Vienna, Austria"),
    "2510.04618": ("inproceedings", "International Conference on Learning Representations (ICLR)", 2026,
                   "OpenReview.net", ""),
    "0802.2832": ("inproceedings", "Proceedings of the 25th International Symposium on Theoretical Aspects of "
                                   "Computer Science (STACS)", 2008, "", "Bordeaux, France"),
}
TEAM_AUTHORS = {"2503.19786": "{Gemma Team}", "2508.10925": "{OpenAI}"}  # arXiv lists these with a team name first
ACCENTS = {"́": "'", "̀": "`", "̈": '"', "̂": "^", "̃": "~", "̧": "c", "̌": "v"}
MAX_AUTHORS = 12


def latex_name(name: str) -> str:
    out = []
    for ch in unicodedata.normalize("NFD", name):
        if unicodedata.combining(ch):
            mark = ACCENTS.get(ch)
            if mark and out:
                base = out.pop()
                out.append(f"{{\\{mark}{base}}}" if mark != "c" else f"{{\\c{{{base}}}}}")
            continue
        out.append(ch)
    return "".join(out)


def protect(title: str) -> str:
    """Keep acronyms and names in capitals in any bibliography style."""
    title = title.replace("$τ$", "τ")  # arXiv writes some symbols as inline math already
    words = []
    for word in title.split():
        core = re.sub(r"[^A-Za-z0-9]", "", word)
        if (sum(c.isupper() for c in core) >= 2 or re.search(r"[A-Za-z]\d|\d[A-Za-z]", core)
                or (core[:1].isupper() and words and core not in ("The", "A", "An"))):
            words.append("{" + word + "}")
        else:
            words.append(word)
    # Math in a title is wrapped in braces, or the bibliography style's case change breaks it apart.
    return " ".join(words).replace("&", "\\&").replace("%", "\\%").replace("τ", "{$\\tau$}")


def key_for(authors: list[str], year: str, title: str) -> str:
    last = re.sub(r"[^a-z]", "", unicodedata.normalize("NFD", authors[0].split()[-1].lower()))
    first_word = next((w for w in re.findall(r"[a-z]+", title.lower()) if w not in ("a", "an", "the", "when", "how")),
                      "x")
    return f"{last}{year}{first_word}"


def main() -> int:
    root = ET.parse(sys.argv[1]).getroot()
    refs, entries = [], []
    for e in root.findall("a:entry", NS):
        arxiv_id = re.sub(r"v\d+$", "", e.find("a:id", NS).text.rsplit("/", 1)[-1])
        title = " ".join(e.find("a:title", NS).text.split())
        authors = [a.find("a:name", NS).text for a in e.findall("a:author", NS)]
        year = e.find("a:published", NS).text[:4]
        names = " and ".join(latex_name(a) for a in authors[:MAX_AUTHORS]) + (" and others" if len(authors) > MAX_AUTHORS else "")
        names = TEAM_AUTHORS.get(arxiv_id, names)
        key = key_for(authors, year, title)
        kind, venue, venue_year, publisher, address = VENUES.get(arxiv_id, ("misc", None, None, "", ""))
        lines = [f"@{kind}{{{key},", f"  title = {{{protect(title)}}},", f"  author = {{{names}}},"]
        if kind == "inproceedings":
            lines += [f"  booktitle = {{{venue}}},", f"  year = {{{venue_year}}},"]
            lines += [f"  publisher = {{{publisher}}}," for _ in [0] if publisher]
            lines += [f"  address = {{{address}}}," for _ in [0] if address]
        else:
            lines += [f"  year = {{{year}}},", f"  howpublished = {{arXiv:{arxiv_id}}},"]
        lines += [f"  url = {{https://arxiv.org/abs/{arxiv_id}}},", "}"]
        entries.append("\n".join(lines))
        refs.append({"id": arxiv_id, "title": title, "author": authors[0].split()[-1], "key": key})
    sys.stdout.reconfigure(encoding="utf-8")
    print("% From arXiv's API metadata (report/build/bib_from_arxiv.py). Every author is listed up to "
          f"{MAX_AUTHORS}.\n")
    print("\n\n".join(entries))
    Path(sys.argv[2] if len(sys.argv) > 2 else "refs_arxiv.json").write_text(json.dumps(refs, indent=1),
                                                                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
