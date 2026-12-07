"""Compare the block and rich-text structure of submitted and saved Notion Markdown v2."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from io import StringIO

from markdown_it import MarkdownIt


def leading_heading(markdown: str) -> tuple[str, str] | None:
    """Split off a first-level body heading, preserving its authored Markdown."""
    tokens = MarkdownIt("commonmark").parse(markdown)
    if not tokens or tokens[0].type != "heading_open" or tokens[0].tag != "h1":
        return None
    start, end = tokens[0].map
    # Keep CR, LF and CRLF exactly as authored, matching Markdown's line rules.
    lines = StringIO(markdown, newline="").readlines()
    return "".join(lines[start:end]), "".join(lines[:start] + lines[end:])


class _PageStructure(HTMLParser):
    # Notion can spell the same rich-text annotations with Markdown or inline HTML.
    aliases = {"b": "strong", "i": "em", "del": "s"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.in_code = False

    def handle_starttag(self, tag, attrs):
        tag = self.aliases.get(tag, tag)
        self.parts.append(("open", tag, tuple(sorted(attrs))))
        if tag == "code":
            self.in_code = True

    def handle_endtag(self, tag):
        if tag == "br":
            return
        self.parts.append(("close", self.aliases.get(tag, tag)))
        if tag == "code":
            self.in_code = False

    def handle_data(self, data):
        if self.in_code:
            self.parts.append(("literal", data))
        elif data.strip() or (data and "\n" not in data):
            self.parts.append(("text", re.sub(r"\s+", " ", data)))


def page_structure(markdown: str) -> list[tuple]:
    """Keep table cells, list kinds, todo state, code language/spacing, links and styles."""
    parser = MarkdownIt("commonmark", {"html": True}).enable(["table", "strikethrough"])
    # Keep a hard line break distinct from the soft newline in the HTML renderer's output.
    parser.renderer.rules["hardbreak"] = lambda *_: "<br />"
    tokens = parser.parse(markdown)
    for i, token in enumerate(tokens):
        if token.type == "fence":
            # Notion v2 exports e.g. a native Python block with the info string "py".
            aliases = {"py": "python", "js": "javascript", "ts": "typescript", "txt": "text", "plaintext": "text"}
            language = token.info.strip()
            token.info = aliases.get(language.casefold(), language)
        # Notion stores each bullet or checkbox as a separate block. Switching
        # bullet markers can split a CommonMark list without changing those blocks.
        if token.tag == "ul":
            token.hidden = True
        if token.type != "list_item_open":
            continue
        # A loose list and a tight list produce the same Notion items. Normalize the
        # paragraph wrapping the item's label, keeping additional paragraphs/children.
        label_tokens = tokens[i + 1:i + 4]
        if [t.type for t in label_tokens] != ["paragraph_open", "inline", "paragraph_close"]:
            continue
        opening, label, closing = label_tokens
        opening.hidden = closing.hidden = True
        # Use the inline source: by the time it is rendered, an escaped literal
        # "\\[x\\]" and a real GFM checkbox would both read "[x]".
        checkbox = re.match(r"^\[([ xX])\](?:[ \t]+|$)", label.content)
        if token.markup in {"-", "+", "*"} and checkbox and label.children:
            token.attrSet("checked", "false" if checkbox[1] == " " else "true")
            label.children[0].content = label.children[0].content[checkbox.end():]
    rendered = parser.renderer.render(tokens, parser.options, {})
    page = _PageStructure()
    page.feed(rendered)
    page.close()
    return page.parts
