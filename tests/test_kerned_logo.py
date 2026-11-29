"""The \\LaTeX logo in a font whose word space is narrower than extract's WORD_GAP (Biolinum's
0.25 em, as Libertine's, Palatino's and Times'): its raised small A is kerned back into the L,
and the T into the A. One span held the words before the L and one the words after the T
('Slides in L' + 'A' + 'TEX are hard to edit.'), and the logo's hole took both: the whole line
became one picture. The word on each side of the kern is a span of its own (`KERNED_BACK`), and
the hole is the logo's. Glyphs from the reproducer's PDF (pdflatex, \\usepackage{libertine}, a
frame's 'Slides in \\LaTeX{} are hard to edit.'), no PDF read."""

from beamer2slides import extract
from beamer2slides.classify import classify_page
from beamer2slides.extract import PageSpan
from beamer2slides.pdf import Char, char_box
from beamer2slides.raw_types import RawPage, RawSpan

from .test_span_joining import Page, Shown

FONT = "LinBiolinumT"
ASCENT, DESCENT = 0.743, -0.257
Glyph = tuple[str, float, float, float, float]
"""(character, origin x, baseline, size, advance) as PDFium reads them."""

LINE: list[Glyph] = [
    ("S", 28.35, 144.52, 10.909, 5.52), ("l", 33.87, 144.52, 10.909, 2.75), ("i", 36.62, 144.52, 10.909, 2.84),
    ("d", 39.45, 144.52, 10.909, 5.78), ("e", 45.23, 144.52, 10.909, 4.94), ("s", 50.18, 144.52, 10.909, 4.32),
    ("i", 57.22, 144.52, 10.909, 2.84), ("n", 60.06, 144.52, 10.909, 5.88),
    ("L", 68.67, 144.52, 10.909, 5.62), ("A", 70.36, 142.59, 7.97, 5.01), ("T", 73.73, 144.52, 10.909, 5.89),
    ("E", 77.81, 146.87, 10.909, 5.87), ("X", 82.31, 144.52, 10.909, 6.34),
    ("a", 91.38, 144.52, 10.909, 5.25), ("r", 96.62, 144.52, 10.909, 3.87), ("e", 100.41, 144.52, 10.909, 4.94),
    ("h", 108.08, 144.52, 10.909, 5.99), ("a", 114.07, 144.52, 10.909, 5.25), ("r", 119.32, 144.52, 10.909, 3.87),
    ("d", 123.1, 144.52, 10.909, 5.78), ("t", 131.61, 144.52, 10.909, 3.71), ("o", 135.32, 144.52, 10.909, 5.45),
    ("e", 143.5, 144.52, 10.909, 4.94), ("d", 148.52, 144.52, 10.909, 5.78), ("i", 154.3, 144.52, 10.909, 2.84),
    ("t", 157.14, 144.52, 10.909, 3.71), (".", 160.85, 144.52, 10.909, 2.4)]


def chars(glyphs: list[Glyph]) -> list[Char]:
    return [Char(c=c, font=FONT, size=size, color=0, alpha=255, origin=(x, y),
                 box=char_box(x, y, 1.0, 0.0, adv, size, ASCENT, DESCENT), dir=(1.0, 0.0), obj=k, font_id=0,
                 advance=adv, synthetic=False, ascent=ASCENT, descent=DESCENT, exact_advance=True,
                 ink=char_box(x, y, 1.0, 0.0, adv, size, ASCENT, DESCENT))
            for k, (c, x, y, size, adv) in enumerate(glyphs)]


def spans(glyphs: list[Glyph]) -> list[PageSpan]:
    read = chars(glyphs)
    return extract.spans(Page(read, {}), Shown(), False, read, {})


def raw(found: list[PageSpan]) -> list[RawSpan]:
    """The spans as raw.json carries them (`extract._extract_page`'s span_json, no marks)."""
    return [{"id": f"p0s{i}", "text": s.text, "font": s.font, "size": round(s.size, 3), "color": "#000000",
             "alpha": 255, "origin": [round(v, 2) for v in s.origin], "bbox": [round(v, 2) for v in s.bbox],
             "dir": [1.0, 0.0], "smallcaps": False} for i, s in enumerate(found)]


def test_the_words_beside_the_kerned_logo_are_spans_of_their_own() -> None:
    # (before: ['Slides in L', 'A', 'TEX are hard to edit.'])
    assert [s.text for s in spans(LINE)] == ["Slides in", "L", "A", "TEX", "are hard to edit."]


def test_only_the_logo_is_a_picture() -> None:
    page: RawPage = {"index": 0, "label": "1", "size": [362.83, 272.13], "spans": raw(spans(LINE)), "images": [],
                     "drawings": [], "links": [], "frame_label": None}
    slide = classify_page(page, 10.909)
    pictures = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e.get("alt") for e in pictures] == ["L A TEX"]  # (before: the whole line's words)
    words = ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
             for p in e["paragraphs"]]
    assert len(words) == 1 and words[0].startswith("Slides in") and words[0].endswith("are hard to edit.")


def test_a_line_of_narrow_word_spaces_stays_one_span() -> None:
    # The rest of the line, with no logo: its 0.25 em spaces join as before, and a smaller glyph
    # set after its word (a footnote mark's place, not kerned back) splits no word off
    tail = [g for g in LINE if g[1] > 90]
    assert [s.text for s in spans(tail)] == ["are hard to edit."]
    marked = LINE[:8] + [("1", 66.0, 141.0, 7.97, 3.98)] + [(c, x + 3.0, y, size, adv) for c, x, y, size, adv in tail]
    assert [s.text for s in spans(marked)] == ["Slides in", "1", "are hard to edit."]
