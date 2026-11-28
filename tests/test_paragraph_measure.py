"""Whether a line continues the paragraph above it, measured against the right end of the text
it is set in (`classify_paragraphs.continues`, `find_hfill_pieces`, the page's `text_margin`), on
pages taken from pdflatex PDFs (the review's hunt reproducers, their geometry as extract read
it, trimmed to what matters)."""

from beamer2slides.classify import classify_page
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

Word = tuple[str, str, float, float, float, float]
"""(text, font, size, x0, x1, baseline)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 0.78 * size, x1, base + 0.22 * size], "dir": [1.0, 0.0],
             "smallcaps": False}
            for i, (text, font, size, x0, x1, base) in enumerate(words)]


def drawing(k: int, path: list[PathItem], fill: str | None, stroke: str | None, width: float | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": "s" if fill is None else "f", "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": stroke, "width": width,
            "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def rule(k: int, x0: float, x1: float, y: float) -> RawDrawing:
    return drawing(k, [("l", [[x0, y], [x1, y]])], None, "#000000", 0.4)


def box(k: int, x0: float, y0: float, x1: float, y1: float, fill: str) -> RawDrawing:
    return drawing(k, [("re", [[x0, y0], [x1, y1]])], fill, None, None)


def page(size: tuple[float, float], words: list[Word], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [size[0], size[1]], "spans": spans(words), "images": [],
            "drawings": drawings, "links": [], "frame_label": None}


def paragraphs(p: RawPage, body: float) -> list[str]:
    slide = classify_page(p, body)
    return ["".join(r["text"] for r in par["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for par in e["paragraphs"]]


def words_of(font: str, size: float, baseline: float, placed: list[tuple[str, float, float]]) -> list[Word]:
    return [(text, font, size, x0, x1, baseline) for text, x0, x1 in placed]


SS10, SS12 = "CMSS10", "CMSS12"
WIDE = (453.54, 255.12)  # aspectratio=169
PLAIN = (362.83, 272.13)


def test_a_right_column_paragraph_beside_a_table_is_measured_against_the_body_margin():
    """r3_right_column_split (default theme, 16:9): a tabular in the left column, prose in the
    right. No body line starts left of 0.2 W (the table's cells are a picture's), so the margin
    was the frame title's edge, 8.5 pt (beamer sets it left of the 28.45 pt margin): 'cases.'
    seemed to fit after 'most' within 445 pt and was cut off its line."""
    words = words_of(SS12, 14.346, 21.06, [("Results", 8.5, 50.11)])
    for base, row in ((112.49, [("Deck", 24.88, 47.76), ("Native", 69.47, 98.84)]),
                      (126.44, [("Basic", 24.88, 49.0), ("100%", 73.41, 98.86)]),
                      (139.99, [("Figures", 24.88, 57.5), ("85%", 78.85, 98.85)])):
        words += words_of(SS10, 10.909, base, row)
    words += words_of(SS10, 10.909, 110.18, [
        ("Theme", 236.22, 267.62), ("content", 271.25, 305.53), ("is", 309.17, 315.94), ("handled", 319.58, 354.77),
        ("well", 358.4, 375.59), ("in", 379.23, 387.45), ("most", 391.09, 413.32)])
    words += words_of(SS10, 10.909, 123.73, [("cases.", 236.22, 262.52)])
    rules = [rule(k, 18.9, 104.87, y) for k, y in enumerate((102.81, 116.76, 144.25))]
    assert "Theme content is handled well in most cases." in paragraphs(page(WIDE, words, rules), 10.9)
