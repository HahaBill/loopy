import pytest

pytest.importorskip("markdown_it")

from loopy.research.page_format import leading_heading, page_structure


PAGE = """## Run log

| Value | Meaning |
| --- | --- |
| A \\| B | `name_id` |

1. Inspect
2. Record

- First
- Second

- [ ] Pending
- [x] Done

````python
if ready:
    print("``` **literal** <tag> &amp;")
````

Use \\*literal\\* and [instructions](https://example.com/docs).
"""


def test_format_readback_accepts_equivalent_notion_markdown():
    exported = (PAGE.replace("| --- | --- |", "|-----|-----|")
                .replace("2. Record", "1. Record")
                .replace("- First\n- Second", "* First\n\n* Second")
                .replace("- [x] Done", "- [X] Done")
                .replace("`name_id`", "<code>name_id</code>"))
    assert page_structure(exported) == page_structure(PAGE)


def test_hard_line_break_and_literal_break_tag_stay_distinct():
    assert page_structure("one\\\ntwo") == page_structure("one<br />two") == page_structure("one<br>two")
    assert page_structure(r"one\<br\>two") != page_structure("one<br />two")


def test_leading_heading_preserves_source_and_distinguishes_other_blocks():
    assert leading_heading("\r\n  # **A**\r\n\r\n# B") == ("  # **A**\r\n", "\r\n\r\n# B")
    assert leading_heading("Title\n=====\n\nRest") == ("Title\n=====\n", "\nRest")
    assert leading_heading("# Only") == ("# Only", "")
    assert leading_heading("# One\u2028line\nBody") == ("# One\u2028line\n", "Body")
    for markdown in ("", "## Subheading", "> # Quoted", "    # Code", "Body\n\n# Later"):
        assert leading_heading(markdown) is None


@pytest.mark.parametrize(("source", "exported"), [
    ("python", "py"), ("javascript", "js"), ("typescript", "ts"), ("text", "txt"),
])
def test_notion_fence_language_aliases(source, exported):
    block = "```{}\ndef portions(guests):\n    return guests * 2\n```"
    assert page_structure(block.format(source)) == page_structure(block.format(exported))
    assert page_structure(block.format(source)) != page_structure(block.format("sql"))


@pytest.mark.parametrize(("original", "changed"), [
    ("## Run log", "### Run log"),
    ("| --- | --- |", ""),
    ("A \\| B", "A or B"),
    (" `name_id` ", " name_id "),
    ("1. Inspect\n2. Record", "- Inspect\n- Record"),
    ("- First\n- Second", "First, Second"),
    ("- [x] Done", "- [ ] Done"),
    ("- [x] Done", r"- \[x\] Done"),
    ("- [ ] Pending", "- Pending"),
    ("````python", "````javascript"),
    ("    print", "  print"),
    ("    print", "\n    print"),
    ("&amp;", "&"),
    (r"\*literal\*", "*literal*"),
    ("https://example.com/docs", "https://example.com/other"),
])
def test_format_readback_detects_changed_blocks_or_literals(original, changed):
    assert original in PAGE
    assert page_structure(PAGE.replace(original, changed)) != page_structure(PAGE)
