"""Framed boxes that became pictures or lost their panel, on pages taken from pdflatex PDFs (the
geometry of the reproducers of the odd-constructs hunt, trimmed to what matters):

- an mdframed box with framemethod=tikz: one filled and stroked path of four lines starting
  with a vertical edge ('fs llll'), which `re` does not fold: no node shape, refused
  unknown_shape, the box and its paragraph one picture (`diagram_from`)."""

import pytest

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, float, float, float]
"""(text, x0, x1, baseline) in CMSS10 at BODY."""


def spans(words: list[Word], first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": "CMSS10", "size": BODY, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 8.53, x1, base + 2.38], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], fill: str | None, stroke: str | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": stroke,
            "width": None if stroke is None else 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": path}


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


MDFRAMED = spans([("An", 38.71, 51.6, 126.6), ("mdframed", 55.07, 100.78, 126.6), ("box", 104.25, 120.36, 126.6),
                  ("with", 123.83, 143.45, 126.6), ("a", 146.9, 152.14, 126.6), ("sentence", 155.61, 194.36, 126.6),
                  ("that", 197.83, 216.57, 126.6), ("is", 220.04, 226.81, 126.6), ("long", 230.28, 249.42, 126.6),
                  ("enough", 252.89, 285.53, 126.6), ("to", 289.0, 298.39, 126.6), ("wrap", 301.86, 323.89, 126.6),
                  ("onto", 38.71, 59.18, 140.15), ("a", 62.82, 68.05, 140.15), ("second", 71.7, 102.28, 140.15),
                  ("line", 105.91, 121.57, 140.15), ("in", 125.21, 133.43, 140.15), ("the", 137.08, 151.49, 140.15),
                  ("frame.", 155.12, 183.93, 140.15)], 0)
X0, Y0, X1, Y1 = 28.55, 113.4, 334.29, 145.77

VERTICAL_FIRST: list[PathItem] = [("l", [[X0, Y1], [X0, Y0]]), ("l", [[X0, Y0], [X1, Y0]]),
                                  ("l", [[X1, Y0], [X1, Y1]]), ("l", [[X1, Y1], [X0, Y1]])]
"""mdframed's framemethod=tikz box: up the left edge, then round."""


@pytest.mark.parametrize("path", [VERTICAL_FIRST, [("re", [[X0, Y0], [X1, Y1]])]], ids=["four lines", "re"])
def test_an_mdframed_tikz_box_is_a_rectangle_node_holding_its_words(path: list[PathItem]):
    # \begin{mdframed}[backgroundcolor=green!10,linecolor=green!50!black] (framemethod=tikz); its
    # `re` spelling is a TikZ \node[draw,fill] box, which was always native
    slide = classify_page(page(MDFRAMED, [drawing(0, "fs", path, "#e6ffe6", "#008000")]), BODY)
    assert not any(e["kind"] == "image" for e in slide["elements"])
    nodes = [n for e in slide["elements"] if e["kind"] == "diagram" for n in e["nodes"]]
    assert [n["shape"] for n in nodes] == ["RECTANGLE"]
    assert nodes[0]["bbox"] == [X0, Y0, X1, Y1] and nodes[0]["fill"] == "#e6ffe6" and nodes[0]["stroke"] == "#008000"
    words = " ".join("".join(r["text"] for r in p) for p in nodes[0]["paragraphs"])
    assert words.startswith("An mdframed box") and words.endswith("in the frame.")


def test_a_filled_four_line_trapezium_is_no_rectangle():
    # the guard: a funnel's trapezium of four lines is still no box (`box_outline`: a slanted edge)
    trapezium: list[PathItem] = [("l", [[X0, Y1], [X0 + 20, Y0]]), ("l", [[X0 + 20, Y0], [X1 - 20, Y0]]),
                                 ("l", [[X1 - 20, Y0], [X1, Y1]]), ("l", [[X1, Y1], [X0, Y1]])]
    slide = classify_page(page(MDFRAMED, [drawing(0, "fs", trapezium, "#e6ffe6", "#008000")]), BODY)
    assert not any(n["shape"] == "RECTANGLE" for e in slide["elements"] if e["kind"] == "diagram" for n in e["nodes"])
