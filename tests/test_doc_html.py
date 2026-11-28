"""Ordinary HTML read into the canonical dialect (`doc_ir._Reader`).

The dialect is what `to_html` writes and `tests/test_doc_ir.py` reads back. This file is
about the other thing a person brings to the first `docs push`: a page written by hand or
by a Markdown renderer. The rule is the reader's own - markup may be ignored, **words
never**: every character of the page is in a block, or in `stray` (which refuses the
file), and the dialect form of what was read reads back as itself.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from collections.abc import Sequence
from html.parser import HTMLParser

import pytest

from beamer2slides import doc_ir, doc_merge
from beamer2slides.doc_ir import Block, Ir
from beamer2slides.typing_compat import override

from .doc_records import rows_of, runs_of

NBSP = " "


def texts(blocks: Sequence[Block]) -> list[str]:
    return [doc_ir.runs_text(block.get("runs", [])) for block in blocks]


def kinds(blocks: Sequence[Block]) -> list[str]:
    return [block["kind"] for block in blocks]


def read(html: str) -> Ir:
    ir = doc_ir.from_html(html)
    assert "stray" not in ir, ir.get("stray")
    # What push sends and what the file is rewritten as: reading it again changes nothing.
    once = doc_ir.to_html(ir)
    assert doc_ir.to_html(doc_ir.from_html(once)) == once
    return ir


# ---------------------------------------------------------------- words that used to go

def test_an_item_holding_a_nested_list_keeps_its_own_words() -> None:
    # Valid HTML nests the <ul> inside the <li>; the dialect writes it beside. The outer
    # item was dropped when the inner one opened - in no block and in no `stray`.
    ir = read("<ul><li>outer <b>bold</b><ul><li>inner</li></ul></li><li>next</li></ul>")
    assert texts(ir["blocks"]) == ["outer bold", "inner", "next"]
    assert [b.get("level") for b in ir["blocks"]] == [0, 1, 0]


def test_a_paragraph_nobody_closed_ends_where_the_next_block_starts() -> None:
    # `</p>` is optional in HTML. The open paragraph was overwritten by the next one.
    ir = read("<body><p>first<p>second<h2>third</h2><p>fourth</body>")
    assert texts(ir["blocks"]) == ["first", "second", "third", "fourth"]
    assert kinds(ir["blocks"]) == ["paragraph", "paragraph", "heading", "paragraph"]


def test_a_script_inside_an_open_block_is_still_markup() -> None:
    ir = read("<p>words<script>alert(1)</script> and more</p>")
    assert texts(ir["blocks"]) == ["words and more"]


def test_a_chip_whose_span_never_closes_ends_with_its_block() -> None:
    ir = read('<p>Due <span class="b2s-chip" data-chip="date">Sep 25</p><p>after</p>')
    first = runs_of(ir["blocks"][0])
    assert [r.get("chip") for r in first] == [None, "date"] and first[1]["text"] == "Sep 25"
    assert texts(ir["blocks"])[1] == "after"


def test_a_run_of_nothing_but_no_break_spaces_is_words() -> None:
    # `str.strip` takes a no-break space for layout; a paragraph that opened on a styled
    # one lost it on the way back in.
    html = f"<p><b>{NBSP}{NBSP}</b>after</p>"
    assert texts(read(html)["blocks"]) == [f"{NBSP}{NBSP}after"]


def test_an_anchor_with_no_href_is_no_link() -> None:
    run, = runs_of(read('<p><a id="top">here</a></p>')["blocks"][0])
    assert "link" not in run


# ---------------------------------------------------------------- ordinary HTML

def test_a_table_written_the_ordinary_way_is_a_table() -> None:
    ir = read("<table><caption>Results</caption><thead><tr><th>Name<th>Value</tr></thead>"
              "<tbody><tr><td>alpha</td><td>1</td></tr><tr><td colspan=2>both</td></tr>"
              "</tbody></table>")
    caption, table = ir["blocks"]
    assert texts([caption]) == ["Results"]
    rows = rows_of(table)
    assert [[texts(cell) for cell in row] for row in rows] == [
        [["Name"], ["Value"]], [["alpha"], ["1"]], [["both"], [""]]]
    assert all(run.get("bold") for cell in rows[0] for block in cell for run in runs_of(block))
    assert not any(run.get("bold") for block in rows[1][0] for run in runs_of(block))
    # A span is something the file cannot say, so the filled cell is said.
    assert any("colspan" in note for note in ir.get("unsupported", []))


def test_a_table_in_a_cell_stays_in_its_cell() -> None:
    ir = read("<table><tr><td>a<table><tr><td>inner</td></tr></table></td><td>b</td></tr></table>")
    (first, second), = rows_of(ir["blocks"][0])
    assert kinds(first) == ["paragraph", "table"] and texts(second) == ["b"]
    assert texts(rows_of(first[1])[0][0]) == ["inner"]
    # The merge writes no edit inside it (it pairs a cell's paragraphs), so that is said
    # wherever such a file is read, not found out when an edit quietly comes undone.
    assert any("inside a table's cell" in note for note in ir.get("unsupported", []))


def test_loose_text_in_a_known_container_is_a_paragraph() -> None:
    ir = read("<div>in a div, <em>stressed</em></div><blockquote>quoted</blockquote>"
              "<dl><dt>term</dt><dd>meaning</dd></dl><figure><img src='f.png'>"
              "<figcaption>caption</figcaption></figure>")
    assert texts(ir["blocks"]) == ["in a div, stressed", "quoted", "term", "meaning", "", "caption"]
    assert runs_of(ir["blocks"][0])[1].get("italic") is True


def test_the_first_paragraph_of_an_item_is_the_item() -> None:
    # What a Markdown renderer writes for a "loose" list.
    ir = read("<ol><li><p>one</p></li><li><p>two</p><p>more of two</p></li></ol>")
    assert kinds(ir["blocks"]) == ["item", "item", "paragraph"]
    assert texts(ir["blocks"]) == ["one", "two", "more of two"]


def test_a_line_break_ends_the_paragraph_as_the_importer_ends_it() -> None:
    # Measured on Drive's importer, 2026-11-28: <p>a<br>b</p> is two paragraphs.
    ir = read('<p style="text-align:center" id="k">one<br>two<br></p><ul><li>a<br>b</li></ul>')
    assert texts(ir["blocks"]) == ["one", "two", "a", "b"]
    assert [b.get("align") for b in ir["blocks"][:2]] == ["center", "center"]
    assert [b.get("key") for b in ir["blocks"][:2]] == ["k", None]
    assert kinds(ir["blocks"][2:]) == ["item", "item"]


def test_a_listing_keeps_its_lines_and_its_indentation() -> None:
    ir = read("<pre><code>def f(x):\n\n    return x  # two\n</code></pre>")
    assert texts(ir["blocks"]) == ["def f(x):", "", f"{NBSP * 4}return x{NBSP} # two"]
    assert all(run.get("code") for block in ir["blocks"] for run in runs_of(block))
    assert any("<pre>" in note for note in ir.get("unsupported", []))


def test_a_wrapped_paragraph_reads_as_its_words() -> None:
    ir = read("<p>\n    A paragraph wrapped\n    over <b>indented</b>\n    lines.\n  </p>")
    assert texts(ir["blocks"]) == ["A paragraph wrapped over indented lines."]
    # While a space the file itself says, on one line, stays a space.
    assert texts(read("<p> led and trailed </p>")["blocks"]) == [" led and trailed "]


def test_text_straight_in_the_body_is_a_paragraph() -> None:
    # As it is in a browser and in Drive's importer; a mistyped tag is still caught,
    # because its words are inside a tag nobody knows (the test below).
    ir = read("<body>loose words<h1>T</h1>more<footer>the foot</footer></body>")
    assert texts(ir["blocks"]) == ["loose words", "T", "more", "the foot"]
    assert texts(read("<h1>T</h1>no body at all")["blocks"]) == ["T", "no body at all"]


def test_a_bare_section_is_no_tab() -> None:
    ir = read("<section><h2>One</h2><p>a</p></section><section><p>b</p></section>")
    assert "tabs" not in ir and texts(ir["blocks"]) == ["One", "a", "b"]
    tabbed = read('<p>first</p><section title="Appendix"><p>second</p></section>')
    assert [part.get("title") for part in tabbed.get("tabs", [])] == ["Appendix"]


def test_the_inline_tags_a_browser_styles_are_styled() -> None:
    runs = runs_of(read("<p><mark>m</mark><ins>i</ins><kbd>k</kbd><strong>s</strong></p>")["blocks"][0])
    assert [(r["text"], r.get("highlight"), r.get("underline"), r.get("code"), r.get("bold"))
            for r in runs] == [("m", doc_ir.MARK_HIGHLIGHT, None, None, None),
                               ("i", None, True, None, None), ("k", None, None, True, None),
                               ("s", None, None, None, True)]


def test_a_rule_no_request_can_draw_is_said() -> None:
    ir = read("<p>a</p><hr><p>b</p>")
    assert texts(ir["blocks"]) == ["a", "b"]
    assert any("<hr>" in note for note in ir.get("unsupported", []))


def test_words_under_nothing_known_are_still_refused() -> None:
    # The door `doc_sync.read_file` shuts: tolerance is for HTML that means something.
    assert doc_ir.from_html("<ul>loose<li>fine</li></ul>").get("stray") == ["loose"]
    assert doc_ir.from_html("<ul><it>typo</li></ul>").get("stray") == ["typo"]
    assert doc_ir.from_html("<body><pp>typo</p></body>").get("stray") == ["typo"]
    assert doc_ir.from_html("<table><tr>between cells<td>x</td></tr></table>").get("stray") \
        == ["between cells"]


@pytest.mark.parametrize("said, read_as", [
    ("red", "#ff0000"), ("#A00", "#aa0000"), ("#CC0000", "#cc0000"),
    ("rgb(170, 0, 17)", "#aa0011"), ("rebeccapurple", None), ("rgb(300,0,0)", None),
    ("var(--accent)", None)])
def test_a_colour_is_read_as_the_document_says_it_or_not_at_all(said: str, read_as: str | None) -> None:
    # `color:red` used to reach the planner as the hex digits "re", "d" and "": a
    # ValueError in the middle of a sync.
    block, = read(f'<p data-shading="{said}"><span style="color:{said};background-color:{said}">x</span></p>')["blocks"]
    run, = runs_of(block)
    assert (run.get("color"), run.get("highlight"), block.get("shading")) == (read_as,) * 3
    doc_merge.plan({"blocks": []}, doc_ir.key_blocks({"blocks": [block]}), {"blocks": []})


# ---------------------------------------------------------------- the file says the IR

def test_a_list_that_opens_on_an_indented_item_is_written_indented() -> None:
    # What is left when a reader deletes the item above an indented one. Written at the
    # top level it read back as level 0, and every sync after planned the difference.
    def item(text: str, level: int) -> Block:
        return {"kind": "item", "level": level, "ordered": False, "runs": [{"text": text}]}
    for levels in ([1], [1, 0], [0, 2, 1], [2, 2, 0, 1]):
        blocks = [item(f"item {n}", level) for n, level in enumerate(levels)]
        back = doc_ir.from_html(doc_ir.to_html({"blocks": blocks}))["blocks"]
        assert [b.get("level") for b in back] == levels and texts(back) == texts(blocks)


def test_a_space_in_front_of_a_styled_first_word_is_read() -> None:
    # A reader deleted the paragraph's first word: " both..." with "both" in bold. The
    # reader took a first run of only white space for layout, and the next sync took the
    # space out of the document.
    blocks: list[Block] = [{"kind": "paragraph", "runs": [{"text": " "}, {"text": "both", "bold": True}]}]
    back = doc_ir.from_html(doc_ir.to_html({"blocks": blocks}))["blocks"]
    assert [(r["text"], r.get("bold")) for r in runs_of(back[0])] == [(" ", None), ("both", True)]


# ---------------------------------------------------------------- no character goes

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Notes</title>
<style>body { font-family: Georgia; }</style></head>
<body>
<header><h1 id="top">Design notes</h1></header>
<main>
<section>
<h2>Goals</h2>
<p>This is <strong>important</strong> and <em>subtle</em>, with <code>inline code</code>,
a <a href="https://example.com/a?b=1&amp;c=2">link</a>, H<sub>2</sub>O and x<sup>2</sup>.<br>
A second line after a break.</p>
<div class="note">A bare div, <span style="color:#a00">red</span> and <mark>marked</mark>.</div>
<blockquote><p>A quotation someone made.</p></blockquote>
<pre><code class="language-python">def f(x):
    return x + 1
</code></pre>
<ul>
  <li>First item</li>
  <li>Second item with <b>bold</b>
    <ul>
      <li>Nested one</li>
      <li>Nested two</li>
    </ul>
  </li>
  <li><p>Item wrapped in a paragraph</p><p>and a second paragraph</p></li>
</ul>
<ol start="3">
  <li>Third</li>
  <li>Fourth</li>
</ol>
<hr>
<table>
  <caption>Results</caption>
  <thead><tr><th>Name</th><th>Value</th></tr></thead>
  <tbody>
    <tr><td>alpha</td><td>1</td></tr>
    <tr><td colspan="2">spans both</td></tr>
  </tbody>
</table>
<p><img src="https://example.com/x.png" alt="A picture" width="200"></p>
<figure><img src="fig.png" alt="fig"><figcaption>The caption</figcaption></figure>
<dl><dt>Term</dt><dd>Definition</dd></dl>
<p>Due <span class="b2s-chip" data-chip="date" data-value="2026-09-25T12:00:00Z">Sep 25</span>,
owner <span class="b2s-chip" data-chip="person" data-value="p@example.com">Ada</span>.</p>
<p>Unclosed paragraph
<p>Another <del>deleted</del> <ins>inserted</ins> <kbd>Ctrl</kbd> <small>small</small>
</section>
</main>
<script>alert(1)</script>
</body>
</html>
"""

TAGS = ("p", "li", "ul", "ol", "div", "td", "tr", "table", "th", "b", "i", "span", "pre",
        "blockquote", "h2", "section", "br", "it", "a", "code", "dl", "dt", "dd", "figure",
        "figcaption", "caption", "thead", "tbody", "main", "em", "strong", "hr", "img")
FIXED = re.compile(r"</?(title|script|style|head|meta|html)")


class Plain(HTMLParser):
    """Every character a browser would show, by a parser that knows no dialect."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.quiet = 0
        self.said: list[str] = []

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.quiet += tag in ("script", "style", "title")

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "title"):
            self.quiet = max(0, self.quiet - 1)

    @override
    def handle_data(self, data: str) -> None:
        if not self.quiet:
            self.said.append(data)


def characters(text: str) -> Counter[str]:
    return Counter("".join(text.replace(NBSP, " ").split()))


def shown(html: str) -> Counter[str]:
    plain = Plain()
    plain.feed(html)
    plain.close()
    return characters("".join(plain.said))


def read_characters(ir: Ir) -> Counter[str]:
    said: list[str] = list(ir.get("stray", []))

    def walk(blocks: Sequence[Block]) -> None:
        for block in blocks:
            said.append(doc_ir.runs_text(block.get("runs", [])))
            for row in block.get("rows", []):
                for cell in row:
                    walk(cell)

    for part in doc_ir.parts(ir):
        walk(part["blocks"])
    return characters("".join(said))


def mangled(html: str, rnd: random.Random) -> str:
    """The page after a few slips of the hand: a tag dropped, mistyped, added or moved."""
    tokens = re.split(r"(<[^>]+>)", html)
    for _ in range(rnd.randint(1, 4)):
        tags = [i for i, token in enumerate(tokens)
                if token.startswith("<") and not token.startswith("<!") and not FIXED.match(token)]
        at, how = rnd.choice(tags), rnd.random()
        if how < 0.35:
            tokens[at] = ""
        elif how < 0.6:
            tokens.insert(at, rnd.choice(["<", "</"]) + rnd.choice(TAGS) + ">")
        elif how < 0.8:
            closing = "/" if tokens[at].startswith("</") else ""
            tokens[at] = f"<{closing}{rnd.choice(TAGS)}>"
        else:
            other = rnd.choice(tags)
            tokens[at], tokens[other] = tokens[other], tokens[at]
    return "".join(tokens)


def test_the_page_reads_whole() -> None:
    ir = doc_ir.from_html(PAGE)
    assert "stray" not in ir and "tabs" not in ir
    assert read_characters(ir) == shown(PAGE)
    assert "Second item with bold" in texts(ir["blocks"])
    assert "Unclosed paragraph" in texts(ir["blocks"])


@pytest.mark.parametrize("start", range(0, 1200, 200))
def test_no_slip_of_the_hand_loses_a_character(start: int) -> None:
    """The campaign that found the six defects pinned at the top of this file, kept:
    whatever is done to the page's tags, every character it shows is in a block or in
    `stray`, and a page read whole reads the same from its dialect form. (20,000 seeds on
    each of three pages ran clean on 2026-11-28; these 1,200 are the ones kept.)"""
    for seed in range(start, start + 200):
        html = mangled(PAGE, random.Random(seed))
        ir = doc_ir.from_html(html)
        assert read_characters(ir) == shown(html), f"seed {seed}"
        if "stray" not in ir:
            once = doc_ir.to_html(ir)
            assert doc_ir.to_html(doc_ir.from_html(once)) == once, f"seed {seed}"
