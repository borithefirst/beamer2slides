"""A math-extension glyph is on the row where its ink is (`build_lines`), on a pdflatex page
(beamer, 11 pt) holding three one-line paragraphs: an inline \\frac, then a \\binom, then a \\sum.

\\binom's CMEX parentheses hang from their origin, so they report a baseline of 121.64, the top
of their ink, on a line standing on 130.48. The \\frac's denominator b on the line above stands
on 120.69, its box 1.4 pt into the parenthesis': the two rows were one, and lines 1 and 2 became
one garbled line, 'TheThe ratiobinomiala⁄b is ... are.', one formula picture over words of both
(hunt emit-1)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
SCRIPT = 7.97
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline), as extract reads r_frac2.pdf."""

WORDS: list[Word] = [
    ("The", "CMSS10", BODY, 28.35, 46.24, 108.4, 116.93), ("ratio", "CMSS10", BODY, 49.87, 70.82, 108.4, 116.93),
    ("a", "CMSSI8", SCRIPT, 75.94, 80.0, 106.41, 112.63), ("b", "CMSSI8", SCRIPT, 75.69, 80.06, 114.46, 120.69),
    ("is", "CMSS10", BODY, 85.15, 91.92, 108.4, 116.93), ("always", "CMSS10", BODY, 95.56, 124.68, 108.4, 116.93),
    ("positive", "CMSS10", BODY, 128.32, 162.89, 108.4, 116.93), ("when", "CMSS10", BODY, 166.52, 190.07, 108.4, 116.93),
    ("both", "CMSS10", BODY, 193.72, 214.66, 108.4, 116.93), ("are.", "CMSS10", BODY, 218.31, 234.82, 108.4, 116.93),
    ("The", "CMSS10", BODY, 28.35, 46.24, 121.95, 130.48), ("binomial", "CMSS10", BODY, 49.87, 88.27, 121.95, 130.48),
    ("�", "CMEX10", BODY, 91.98, 96.98, 120.96, 121.64), ("n", "CMSSI8", SCRIPT, 97.13, 101.5, 119.41, 125.64),
    ("k", "CMSSI8", SCRIPT, 96.98, 101.12, 128.01, 134.24), ("�", "CMEX10", BODY, 101.78, 106.78, 120.96, 121.64),
    ("counts", "CMSS10", BODY, 110.42, 140.09, 121.95, 130.48), ("the", "CMSS10", BODY, 143.72, 158.13, 121.95, 130.48),
    ("subsets.", "CMSS10", BODY, 161.78, 197.37, 121.95, 130.48),
    ("The", "CMSS10", BODY, 28.35, 46.24, 135.5, 144.03), ("sum", "CMSS10", BODY, 49.87, 68.34, 135.5, 144.03),
    ("�", "CMEX10", BODY, 72.01, 83.52, 135.16, 135.85), ("i", "CMSSI8", SCRIPT, 83.53, 85.54, 141.02, 147.25),
    ("x", "CMSSI10", BODY, 88.65, 93.68, 135.5, 144.03), ("i", "CMSSI8", SCRIPT, 93.68, 95.7, 139.5, 145.73),
    ("adds", "CMSS10", BODY, 100.62, 121.3, 135.5, 144.03), ("the", "CMSS10", BODY, 124.93, 139.34, 135.5, 144.03),
    ("terms.", "CMSS10", BODY, 142.98, 171.35, 135.5, 144.03),
]


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i + 1}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + (10.91 if font == "CMEX10" else size)],
             "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]


BAR: RawDrawing = {"id": "p0d16", "type": "s", "items": "l", "bbox": [75.69, 114.2, 80.32, 114.2], "fill": None,
                   "stroke": "#000000", "width": 0.44, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False,
                   "corners": {}, "path": [("l", [[75.69, 114.2], [80.32, 114.2]])]}
"""The \\frac's bar."""


def page(words: list[RawSpan]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": [BAR],
            "links": [], "frame_label": None}


def paragraphs(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[list[float]]:
    return [list(e["bbox"]) for e in slide["elements"] if e["kind"] == "image"]


def test_a_binoms_parentheses_are_not_on_the_row_of_the_fraction_above():
    slide = classify_page(page(spans(WORDS)), BODY)
    said = paragraphs(slide)
    assert said[0] == "The ratio a⁄b is always positive when both are."
    assert said[1:] == ["The binomial \xa0counts the subsets.", "The sum \xa0adds the terms."]  # (holes)


def test_the_binom_and_the_sum_are_still_holes_of_their_own_lines():
    # (the guard: a CMEX glyph hanging from its origin still joins its line, through its
    # parts' rows here and join_hanging_operators for the \sum)
    slide = classify_page(page(spans(WORDS)), BODY)
    boxes = sorted(pictures(slide))
    assert len(boxes) == 2
    sum_box, binom_box = boxes
    assert binom_box[0] <= 91.98 and binom_box[2] >= 106.78 and binom_box[1] > 112.0  # not the \frac's
    assert sum_box[0] <= 72.01 and sum_box[2] >= 95.7 and sum_box[1] > 128.0  # not the \binom's
