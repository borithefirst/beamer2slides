"""Lines broken by TeX and by hand, on synthetic pages with the geometry of the review's academic
hunt (beamer's default theme at the 11pt class, text margin 28.35 pt, measure 334.5): a verse
whose last two lines end 0.13 pt apart (218.14, 218.01) ran together as a justified paragraph's,
though its first line, at the same left edge, ends past that "measure" (r_verse)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
SIZE = 10.91
Word = tuple[str, float, float]
"""(text, x0, x1)"""


def page(rows: list[tuple[float, str, list[Word]]]) -> RawPage:
    """Rows of (baseline, font, words) at SIZE."""
    spans: list[RawSpan] = []
    for baseline, font, words in rows:
        for text, x0, x1 in words:
            spans.append({"id": f"p0s{len(spans)}", "text": text, "font": font, "size": SIZE, "color": "#000000",
                          "alpha": 255, "origin": [x0, baseline], "bbox": [x0, baseline - 8.52, x1, baseline + 2.39],
                          "dir": [1.0, -0.0], "smallcaps": False})
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": [], "links": [],
            "frame_label": None}


def paragraphs(raw: RawPage) -> list[ir.Paragraph]:
    slide = classify_page(raw, SIZE)
    return [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


def text(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"])


def spaced(words: str, x0: float, x1: float) -> list[Word]:
    """Words spread evenly from x0 to x1, a word space apart."""
    ws = words.split()
    gap = 0.357 * SIZE
    unit = (x1 - x0 - gap * (len(ws) - 1)) / sum(len(w) for w in ws)
    out: list[Word] = []
    for w in ws:
        out.append((w, x0, x0 + unit * len(w)))
        x0 += unit * len(w) + gap
    return out


# ---------------------------------------------------------------- a verse

VERSE = [("The slope is steep, the step is small,", 222.04), ("we wander down but never fall;", 199.24),
         ("the noise may push us left or right,", 218.14), ("yet still we reach the valley’s night.", 218.01)]


def verse(ends: list[float]) -> RawPage:
    return page([(109.56 + 13.545 * k, "CMTI10", spaced(words, 50.16, end))
                 for k, ((words, _), end) in enumerate(zip(VERSE, ends))])


def test_verse_lines_ending_together_by_chance_stay_apart():
    # (lines 3 and 4 end 0.13 pt apart, a justified measure's mark - but line 1, at the same left
    # edge one pitch above, ends 3.9 pt past it: no measure there, and "yet" would have fitted
    # 99 pt short of the page's)
    out = [text(p) for p in paragraphs(verse([end for _, end in VERSE]))]
    assert out == [words for words, _ in VERSE], out


def test_a_justified_paragraph_narrower_than_the_page_still_wraps():
    # (the guard the verse narrowed: a minipage's justified lines ending together at 218, the
    # lines above them in its column ending there too or short of it, wrap as one paragraph)
    rows = [(109.56, "CMSS10", spaced("A narrow minipage holds a paragraph of prose", 50.16, 218.1)),
            (123.1, "CMSS10", spaced("that TeX justified to its measure, each line", 50.16, 218.14)),
            (136.65, "CMSS10", spaced("stretched to the same edge, the last one ragged", 50.16, 218.01)),
            (150.2, "CMSS10", spaced("like this.", 50.16, 90.0))]
    out = [text(p) for p in paragraphs(page(rows))]
    assert len(out) == 1, out


def test_a_justified_column_under_a_wider_paragraph_keeps_its_lines():
    # (the verse's guard: the line ending past the column's measure is the last line of a wrapped
    # paragraph above, where its words ran out - codereview t1/just, 189.22 over lines at 135.4)
    wide = [(39.1 + 13.55 * k, "CMSS10", spaced(f"Consensus protocol {k} of throughput results experimental", 28.35, 334.3))
            for k in range(3)]
    rows = wide + [(79.75, "CMSS10", spaced("protocol performance learning.", 28.35, 189.22))] + \
        [(93.3 + 13.55 * k, "CMSS10", spaced(words, 28.35, 135.4))
         for k, words in enumerate(["distributed protocol", "implementations of the"])]
    # ("implementations" would reach 213.1 after the column's first line, past the 189.22 line
    # above it: were that line's end a measure, the column's two lines would not end together)
    found = [text(p) for p in paragraphs(page(rows))]
    assert "distributed protocol implementations of the" in found, found
