"""Framed boxes that became pictures or lost their panel, on pages taken from pdflatex PDFs (the
geometry of the reproducers of the odd-constructs hunt, trimmed to what matters):

- an mdframed box with framemethod=tikz: one filled and stroked path of four lines starting
  with a vertical edge ('fs llll'), which `re` does not fold: no node shape, refused
  unknown_shape, the box and its paragraph one picture (`diagram_from`);
- a stroke drawn inside a panel after it (a beamer block's footnote rule, tcolorbox's \\tcblower
  line): the veto for strokes on panels' edges (a matrix's dividers) left the panel in the
  background (`shapes`, `inner_rule`)."""

import pytest

from beamer2slides import ir
from beamer2slides.classify import Rect, classify_page
from beamer2slides.classify_model import inner_rule
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, float, float, float]
"""(text, x0, x1, baseline)."""


def spans(words: list[Word], first: int, font: str, size: float) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 0.782 * size, x1, base + 0.218 * size], "dir": [1.0, 0.0],
             "smallcaps": False}
            for i, (text, x0, x1, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], fill: str | None, stroke: str | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": stroke,
            "width": None if stroke is None else 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": path}


def box(k: int, x0: float, y0: float, x1: float, y1: float, fill: str) -> RawDrawing:
    return drawing(k, "f", [("re", [[x0, y0], [x1, y1]])], fill, None)


def rule(k: int, x0: float, x1: float, y: float, stroke: str) -> RawDrawing:
    return drawing(k, "s", [("l", [[x0, y], [x1, y]])], None, stroke)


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
                  ("frame.", 155.12, 183.93, 140.15)], 0, "CMSS10", BODY)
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


# ---------------------------------------------------------------- strokes inside a panel


def shapes(slide: ir.Slide) -> list[tuple[str, list[float]]]:
    return [(e["role"], [round(v) for v in e["bbox"]]) for e in slide["elements"] if e["kind"] == "shape"]


FOOTNOTED = spans([("Claim", 10.91, 38.73, 110.61)], 0, "CMSS12", 11.955) + \
    spans([("The", 10.91, 28.8, 126.16), ("method", 32.43, 66.89, 126.16), ("is", 70.53, 77.3, 126.16),
           ("fast", 80.95, 97.63, 126.16), ("and", 105.9, 122.39, 126.16), ("simple.", 126.03, 157.55, 126.16)],
          1, "CMSS10", BODY) + \
    spans([("Measured", 27.5, 64.33, 145.91), ("on", 67.4, 76.75, 145.91), ("one", 79.82, 93.27, 145.91),
           ("GPU.", 96.34, 117.25, 145.91)], 7, "CMSS9", 8.966)


def test_a_blocks_footnote_rule_is_a_rule_over_its_body_panel():
    # Boadilla's block{Claim}: title bar, body, then \footnote's rule 136 pt long inside the body
    slide = classify_page(page(FOOTNOTED, [box(0, 6.91, 99.31, 355.93, 114.1, "#d6d6f0"),
                                           box(1, 6.91, 116.59, 355.93, 152.7, "#ebebf7"),
                                           rule(2, 10.91, 147.31, 135.45, "#000000")]), BODY)
    assert ("panel", [7, 117, 356, 153]) in shapes(slide)  # (the body: lost to the rule drawn after it)
    rules = [e for e in slide["elements"] if e["kind"] == "shape" and e["role"] == "rule"]
    assert [r["bbox"] for r in rules] == [[10.91, 135.25, 147.31, 135.65]] and rules[0]["fill"] == "#000000"
    order = [e["id"] for e in slide["elements"]]
    assert all(order.index(rules[0]["id"]) > order.index(e["id"]) for e in slide["elements"] if e["kind"] == "shape"
               and e["role"] == "panel")  # over the panels


LOWER = spans([("Definition", 43.94, 88.35, 97.35)], 0, "CMSS10", BODY) + \
    spans([("A", 43.94, 51.2, 117.68), ("graph", 55.41, 81.08, 117.68), ("is", 85.29, 92.07, 117.68),
           ("path.", 43.94, 67.39, 131.23), ("Example:", 43.94, 85.47, 157.93), ("a", 92.52, 97.75, 157.93),
           ("tree", 102.49, 119.83, 157.93), ("edges.", 43.94, 71.91, 171.48)], 1, "CMSS10", BODY)


def test_a_tcolorbox_lower_part_keeps_its_panel_and_its_dashed_line_is_a_picture_over_it():
    # tcolorbox[title=Definition] ... \tcblower ...: the frame's fill, the body's, then the dashed
    # separator end to end across the body
    dashed = rule(2, 29.76, 333.07, 141.85, "#4d4d4d")
    dashed["dash"] = [2.83, 2.83]
    slide = classify_page(page(LOWER, [box(0, 28.35, 85.52, 334.49, 183.53, "#4d4d4d"),
                                       box(1, 29.76, 101.6, 333.07, 182.11, "#f9f9f9"), dashed]), BODY)
    assert ("panel", [30, 102, 333, 182]) in shapes(slide)
    lines = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [[round(v, 2) for v in e["bbox"]] for e in lines] == [[29.76, 140.65, 333.07, 143.05]]


def test_a_stroke_on_a_panels_edge_still_keeps_it_in_the_background():
    # the guard: a rule along the body's bottom edge (an axis under it, a matrix's divider on two
    # quadrants' shared edge) is no rule inside it, and a native panel would hide it
    slide = classify_page(page(FOOTNOTED, [box(0, 6.91, 99.31, 355.93, 114.1, "#d6d6f0"),
                                           box(1, 6.91, 116.59, 355.93, 152.7, "#ebebf7"),
                                           rule(2, 6.91, 355.93, 152.7, "#808080")]), BODY)
    assert ("panel", [7, 117, 356, 153]) not in shapes(slide)


def test_which_strokes_lie_inside_a_panel():
    body = Rect(6.91, 116.59, 355.93, 152.7)
    words = [Rect.of(s["bbox"]) for s in FOOTNOTED]
    assert inner_rule(rule(0, 10.91, 147.31, 135.45, "#000000"), body, words)  # the footnote rule
    assert not inner_rule(rule(0, 6.91, 355.93, 152.7, "#000000"), body, words)  # on its bottom edge
    assert not inner_rule(rule(0, 6.91, 355.93, 117.3, "#000000"), body, words)  # 0.7 pt under its top
    assert not inner_rule(rule(0, 0.0, 200.0, 135.45, "#000000"), body, words)  # running out of it
    assert not inner_rule(rule(0, 10.91, 147.31, 123.0, "#000000"), body, words)  # through its words
    upright = drawing(0, "s", [("l", [[200.0, 140.0], [200.0, 150.0]])], None, "#000000")
    assert inner_rule(upright, body, words)
    edge = drawing(0, "s", [("l", [[6.91, 120.0], [6.91, 150.0]])], None, "#000000")
    assert not inner_rule(edge, body, words)  # an upright on its left edge
