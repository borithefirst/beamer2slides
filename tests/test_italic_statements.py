"""An italic theorem statement in beamer's sans math: CMSSI10 sets both its prose and its math
letters, so two-letter words of the statement ("If", "is", "as", "we") read as products of math
letters (`classify_text.italic_word`). Pages from the reproducers of the academic hunt (pdflatex,
beamer's default and metropolis themes), trimmed to the statement's line:

- `If $f$ is convex on $[a,b]$ then $f\\bigl(\\frac{a+b}{2}\\bigr) \\le \\frac{f(a)+f(b)}{2}$ as
  we know.`: "as we" went into the formula's picture, the text read "then  know.";
- metropolis' `If $Z$ is binary, $\\beta = \\dfrac{...}{...}$.`: the line read 0.43 mathy, a
  display left in the background, its words with it.

Real formulas stay formulas: `$ab + cd$`, `$xy$`, `$x = at$`, `$at^2$`, and an upright line's
`$is$`."""

from beamer2slides import ir
from beamer2slides.classify import Rect, Span, classify_page, new_span
from beamer2slides.classify_text import italic_word
from beamer2slides.fonts import font_info
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)"""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]


def bar(k: int, x0: float, x1: float, y: float, width: float) -> RawDrawing:
    path: list[PathItem] = [("l", [[x0, y], [x1, y]])]
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def holes(slide: ir.Slide) -> list[str]:
    return [e.get("alt", "") for e in slide["elements"] if e["kind"] == "image" and e["role"] == "math"]


LEMMA: list[Word] = [
    ("If", "CMSSI10", 10.909, 28.35, 34.7, 145.78, 154.31), ("f", "CMSSI10", 10.909, 38.35, 41.67, 145.78, 154.31),
    ("is", "CMSSI10", 10.909, 47.68, 54.46, 145.78, 154.31), ("convex", "CMSSI10", 10.909, 58.09, 88.92, 145.78, 154.31),
    ("on", "CMSSI10", 10.909, 92.56, 103.65, 145.78, 154.31), ("[", "CMSS10", 10.909, 107.32, 110.46, 145.78, 154.31),
    ("a", "CMSSI10", 10.909, 110.47, 115.71, 145.78, 154.31), (",", "CMMI10", 10.909, 115.82, 118.84, 145.78, 154.31),
    (" b", "CMSSI10", 10.909, 118.84, 126.3, 145.78, 154.31), ("]", "CMSS10", 10.909, 126.64, 129.78, 145.78, 154.31),
    ("then", "CMSSI10", 10.909, 133.43, 153.47, 145.78, 154.31), ("f", "CMSSI10", 10.909, 157.12, 160.45, 145.78, 154.31),
    ("�", "CMEX10", 10.909, 162.83, 167.82, 144.79, 145.47), ("a", "CMSSI8", 7.97, 169.02, 173.09, 143.79, 150.01),
    ("+", "CMSS8", 7.97, 173.16, 179.74, 143.79, 150.01), ("b", "CMSSI8", 7.97, 179.74, 184.11, 143.79, 150.01),
    ("2", "CMSS8", 7.97, 174.58, 178.81, 151.84, 158.07), ("�", "CMEX10", 10.909, 185.56, 190.56, 144.79, 145.47),
    ("≤", "CMSY10", 10.909, 193.59, 202.07, 145.64, 154.31), ("f", "CMSSI8", 7.97, 206.31, 210.66, 142.71, 148.94),
    ("(", "CMSS8", 7.97, 210.66, 213.95, 142.71, 148.94), ("a", "CMSSI8", 7.97, 213.95, 218.02, 142.71, 148.94),
    (")+", "CMSS8", 7.97, 218.09, 227.96, 142.71, 148.94), ("f", "CMSSI8", 7.97, 227.97, 232.32, 142.71, 148.94),
    ("(", "CMSS8", 7.97, 232.32, 235.61, 142.71, 148.94), ("b", "CMSSI8", 7.97, 235.61, 239.98, 142.71, 148.94),
    (")", "CMSS8", 7.97, 240.24, 243.53, 142.71, 148.94), ("2", "CMSS8", 7.97, 222.8, 227.03, 151.84, 158.07),
    ("as", "CMSSI10", 10.909, 248.36, 257.78, 145.78, 154.31), ("we", "CMSSI10", 10.909, 261.41, 273.41, 145.78, 154.31),
    ("know.", "CMSSI10", 10.909, 277.04, 303.62, 145.78, 154.31),
]


def test_short_italic_words_after_a_formula_stay_text() -> None:
    slide = classify_page(page(spans(LEMMA), [bar(0, 169.02, 184.37, 151.58, 0.44),
                                              bar(1, 206.31, 243.53, 151.58, 0.44)]), 10.909)
    assert any("know." in t for t in texts(slide))
    assert any(t.endswith("as we know.") for t in texts(slide))  # was "then \xa0know."
    assert holes(slide) and not any("as" in h.split() or "we" in h.split() for h in holes(slide))


WALD: list[Word] = [
    ("If", "CMSSI10", 9.963, 28.35, 34.14, 141.78, 149.57), ("Z", "CMSSI10", 9.963, 37.48, 43.57, 141.78, 149.57),
    ("is", "CMSSI10", 9.963, 48.08, 54.27, 141.78, 149.57), ("binary,", "CMSSI10", 9.963, 57.59, 84.66, 141.78, 149.57),
    ("β", "CMMI10", 9.963, 88.04, 93.67, 141.78, 149.57), ("=", "CMSS10", 9.963, 96.97, 104.71, 141.78, 149.57),
    ("E", "CMSSI10", 9.963, 108.68, 114.63, 135.04, 142.83), ("[", "CMSS10", 9.963, 115.83, 118.7, 135.04, 142.83),
    ("Y", "CMSSI10", 9.963, 118.7, 125.34, 135.04, 142.83), ("|", "CMSY10", 9.963, 129.83, 132.59, 134.91, 142.83),
    (" Z", "CMSSI10", 9.963, 132.59, 141.46, 135.04, 142.83), ("= 1]", "CMSS10", 9.963, 145.42, 163.78, 135.04, 142.83),
    (" −", "CMSY10", 9.963, 163.78, 173.75, 134.91, 142.83), (" E", "CMSSI10", 9.963, 173.75, 181.92, 135.04, 142.83),
    ("[", "CMSS10", 9.963, 183.11, 185.98, 135.04, 142.83), ("Y", "CMSSI10", 9.963, 185.99, 192.63, 135.04, 142.83),
    ("|", "CMSY10", 9.963, 197.12, 199.88, 134.91, 142.83), (" Z", "CMSSI10", 9.963, 199.88, 208.74, 135.04, 142.83),
    ("= 0]", "CMSS10", 9.963, 212.7, 231.07, 135.04, 142.83), ("E", "CMSSI10", 9.963, 109.07, 115.02, 148.62, 156.4),
    ("[", "CMSS10", 9.963, 116.21, 119.08, 148.62, 156.4), ("X", "CMSSI10", 9.963, 119.09, 125.73, 148.62, 156.4),
    ("|", "CMSY10", 9.963, 129.83, 132.59, 148.49, 156.4), (" Z", "CMSSI10", 9.963, 132.59, 141.46, 148.62, 156.4),
    ("= 1]", "CMSS10", 9.963, 145.42, 163.78, 148.62, 156.4), (" −", "CMSY10", 9.963, 163.78, 173.75, 148.49, 156.4),
    (" E", "CMSSI10", 9.963, 173.75, 181.92, 148.62, 156.4), ("[", "CMSS10", 9.963, 183.11, 185.98, 148.62, 156.4),
    ("X", "CMSSI10", 9.963, 185.99, 192.63, 148.62, 156.4), ("|", "CMSY10", 9.963, 196.73, 199.49, 148.49, 156.4),
    (" Z", "CMSSI10", 9.963, 199.49, 208.36, 148.62, 156.4), ("= 0]", "CMSS10", 9.963, 212.32, 230.68, 148.62, 156.4),
    (".", "CMSSI10", 9.963, 232.27, 235.03, 141.78, 149.57),
]


def test_a_statement_opening_on_if_and_is_is_no_display() -> None:
    slide = classify_page(page(spans(WALD), [bar(0, 108.68, 231.08, 147.08, 0.4)]), 9.963)
    assert any(t.startswith("If Z is binary,") for t in texts(slide))
    left = {i for b in slide["left_in_background"] for i in b["spans"]}
    assert not left & {"p0s0", "p0s1", "p0s2", "p0s3"}  # the words were in the display's picture


def line_spans(words: list[tuple[str, str, float, float]]) -> list[Span]:
    """Spans of one line at 10.909 pt on baseline 113.34: (text, font, x0, x1)."""
    return [new_span(id=f"s{i}", text=text, font=font, size=10.909, color="#000000",
                     rect=Rect(x0, 104.81, x1, 115.72), baseline=113.34, horizontal=True, info=font_info(font),
                     link=None, drawn=False, visual=None)
            for i, (text, font, x0, x1) in enumerate(words)]


# `If $ab + cd$ is even then $xy$ is odd, and $x = at$ holds for $at$` (the line of the guard
# reproducer; $at^2$'s script left out)
PRODUCTS = line_spans([
    ("If", "CMSSI10", 28.35, 34.7), ("ab", "CMSSI10", 38.22, 49.08), (" +", "CMSS10", 49.08, 60.07),
    (" cd", "CMSSI10", 60.07, 72.71), ("is", "CMSSI10", 77.27, 84.04), ("even", "CMSSI10", 87.54, 107.9),
    ("then", "CMSSI10", 111.4, 131.44), ("xy", "CMSSI10", 135.0, 145.05), ("is", "CMSSI10", 149.74, 156.52),
    ("odd,", "CMSSI10", 160.02, 180.06), ("and", "CMSSI10", 183.6, 200.09), ("x", "CMSSI10", 203.65, 208.68),
    ("=", "CMSS10", 212.71, 221.19), (" at", "CMSSI10", 221.19, 233.4), ("holds", "CMSSI10", 237.7, 261.19),
])


def test_two_italic_letters_are_a_word_only_by_its_evidence() -> None:
    said = {(s.text.strip(), s.rect.x0): italic_word(s, PRODUCTS) for s in PRODUCTS if len(s.text.strip()) == 2}
    assert said == {("If", 28.35): True, ("ab", 38.22): False, ("cd", 60.07): False, ("is", 77.27): True,
                    ("xy", 135.0): False, ("is", 149.74): True, ("at", 221.19): False}  # "at" after "="
    # a script touching it: $at^2$
    script = new_span(id="s2", text="2", font="CMSS8", size=7.97, color="#000000", rect=Rect(290.41, 103.15, 294.65, 111.12),
                      baseline=109.38, horizontal=True, info=font_info("CMSS8"), link=None, drawn=False, visual=None)
    at = line_spans([("at", "CMSSI10", 280.44, 289.62)])[0]
    assert not italic_word(at, PRODUCTS + [at, script])
    # an upright line of prose: its italic face holds math letters only
    upright = line_spans([("and", "CMSS10", 250.94, 267.43), ("is", "CMSSI10", 271.12, 277.9),
                          ("holds.", "CMSS10", 282.4, 308.91)])
    assert not italic_word(upright[1], upright)
