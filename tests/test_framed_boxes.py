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


TITLED = spans([("Key", 38.71, 58.06, 122.87), ("idea", 62.06, 82.27, 122.87)], 0, "CMSSBX10", BODY) + \
    spans([("Cache", 38.71, 66.22, 142.96), ("the", 69.85, 84.26, 142.96), ("parsed", 87.91, 116.84, 142.96),
           ("tree,", 120.47, 140.84, 142.96), ("not", 144.48, 159.5, 142.96), ("the", 163.14, 177.55, 142.96),
           ("source", 181.18, 209.85, 142.96), ("text.", 213.49, 234.26, 142.96)], 2, "CMSS10", BODY)
TX0, TY0, TX1, TY1 = 28.74, 110.31, 334.09, 129.97
TITLE_BAND: list[PathItem] = [("l", [[TX0, TY1], [TX0, TY0]]), ("l", [[TX0, TY0], [TX1, TY0]]),
                              ("l", [[TX1, TY0], [TX1, TY1]])]
"""mdframed's frametitle= band: three lines from a vertical edge, closed by its fill."""


def titled_frame() -> RawDrawing:
    frame: list[PathItem] = [("l", [[28.55, 150.71], [28.55, 110.11]]), ("l", [[28.55, 110.11], [334.29, 110.11]]),
                             ("l", [[334.29, 110.11], [334.29, 150.71]]), ("l", [[334.29, 150.71], [28.55, 150.71]])]
    return drawing(0, "fs", frame, "#fffde9", "#ff8000")


def test_an_mdframed_title_band_is_a_node_in_its_frame():
    # \begin{mdframed}[frametitle={Key idea}, backgroundcolor=yellow!10, linecolor=orange]: the
    # frame 'fs llll', then the title's band 'f lll' along its top and sides (variations-7); the
    # band was no shape, and the box, its title and its words one picture
    slide = classify_page(page(TITLED, [titled_frame(), drawing(1, "f", TITLE_BAND, "#fffde9", None)]), BODY)
    assert not any(e["kind"] == "image" for e in slide["elements"])
    nodes = [n for e in slide["elements"] if e["kind"] == "diagram" for n in e["nodes"]]
    assert [n["shape"] for n in nodes] == ["RECTANGLE", "RECTANGLE"]
    said = ["".join(r["text"] for p in n["paragraphs"] for r in p) for n in nodes]
    assert said == ["Cache the parsed tree, not the source text.", "Key idea"], said
    assert nodes[1]["bbox"] == [TX0, TY0, TX1, TY1] and nodes[1]["stroke"] is None


def test_a_fill_only_box_of_three_lines_alone_is_no_node():
    # the guard: the same band with no frame around it (a \fill box, a chart's bar) is no node
    slide = classify_page(page(TITLED, [drawing(1, "f", TITLE_BAND, "#fffde9", None)]), BODY)
    assert not any(e["kind"] == "diagram" for e in slide["elements"])


def lines_of(points: list[tuple[float, float]]) -> list[PathItem]:
    """A closed path of lines through `points`, back to the first."""
    return [("l", [[x0, y0], [x1, y1]]) for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1])]


def framed(k: int, x0: float, y0: float, x1: float, y1: float, width: float) -> RawDrawing:
    d = drawing(k, "s", [("re", [[x0, y0], [x1, y1]])], None, "#000000")
    d["width"] = width
    return d


# Fills along three edges of a drawn frame that are no title band (code review 5, band.tex):
BAND_FREE: dict[str, tuple[list[RawSpan], list[RawDrawing]]] = {
    # a TikZ progress bar: its fill from the frame's left edge, its words under the frame
    "progress bar": (spans([("two", 78.38, 94.62, 139.59), ("thirds", 98.25, 123.94, 139.59),
                            ("done", 127.58, 149.13, 139.59)], 0, "CMSS10", BODY),
                     [framed(0, 28.75, 107.46, 198.83, 124.47, 0.8),
                      drawing(1, "f", lines_of([(28.75, 124.47), (28.75, 107.46), (142.13, 107.46), (142.13, 124.47)]),
                              "#009900", None)]),
    # the right half of a drawn box shaded, a curve and words over both halves
    "shaded region": (spans([("unsafe", 127.49, 156.34, 133.86), ("safe", 62.26, 79.85, 165.04)], 0, "CMSS10", BODY),
                      [framed(0, 28.55, 87.55, 170.28, 172.59, 0.4),
                       drawing(1, "f", lines_of([(113.59, 172.59), (113.59, 87.55), (170.28, 87.55), (170.28, 172.59)]),
                               "#ffcccc", None),
                       drawing(2, "s", [("l", [[28.55, 172.59], [56.89, 115.9]]), ("l", [[56.89, 115.9], [85.24, 144.24]]),
                                        ("l", [[85.24, 144.24], [141.93, 101.72]])], None, "#0000ff")]),
    # pgfplots' \addplot[fill=red!20,draw=none] region to the axis' right edge, its tick labels
    "plot region": (spans([("0", 38.54, 44.0, 180.63), ("1", 76.94, 82.4, 180.63), ("2", 115.34, 120.8, 180.63),
                           ("3", 153.74, 159.19, 180.63), ("4", 192.14, 197.59, 180.63), ("0", 31.98, 37.44, 173.22),
                           ("1", 31.98, 37.44, 145.64), ("2", 31.98, 37.44, 118.07), ("3", 31.98, 37.44, 90.49)],
                          0, "CMSS10", BODY),
                    [drawing(0, "s", lines_of([(41.27, 169.64), (41.27, 86.91), (194.87, 86.91), (194.87, 169.64)]),
                             None, "#000000"),
                     drawing(1, "f", lines_of([(156.47, 169.64), (156.47, 86.91), (194.87, 86.91), (194.87, 169.64)]),
                             "#ffcccc", None),
                     drawing(2, "s", [("l", [[41.27, 169.64], [79.67, 114.49]]), ("l", [[79.67, 114.49], [118.07, 142.07]]),
                                      ("l", [[118.07, 142.07], [194.87, 100.7]])], None, "#0000ff")]),
}


@pytest.mark.parametrize("case", list(BAND_FREE))
def test_a_fill_along_three_edges_of_a_frame_but_its_top_is_no_title_band(case: str):
    # a title band runs along the frame's top and both sides, a line of words tall, words under
    # it: these runs along other edges made a progress bar, a shaded box and a plot diagrams
    words, drawings = BAND_FREE[case]
    slide = classify_page(page(words, drawings), BODY)
    assert not any(e["kind"] == "diagram" for e in slide["elements"]), case


def test_a_fill_under_an_outline_of_its_own_box_stays_a_picture():
    # nor is a box's own fill under a separate outline along all four edges: mwe's
    # example-image-a, an included PDF (grey 'f llll', its diagonals, its frame 's llll')
    x0, y0, x1, y1 = 89.57, 60.15, 273.27, 197.92
    edges: list[PathItem] = [("l", [[x0, y1], [x0, y0]]), ("l", [[x0, y0], [x1, y0]]),
                             ("l", [[x1, y0], [x1, y1]]), ("l", [[x1, y1], [x0, y1]])]
    cross: list[PathItem] = [("l", [[x0, y1], [x1, y0]]), ("l", [[x1, y1], [x0, y0]]),
                             ("l", [[181.42, y1], [181.42, y0]]), ("l", [[x0, 129.03], [x1, 129.03]])]
    letter = spans([("A", 170.0, 192.0, 140.0)], 0, "CMSS12", 40.0)
    slide = classify_page(page(letter, [drawing(0, "f", edges, "#bfbfbf", None), drawing(1, "s", cross, None, "#999999"),
                                        drawing(2, "s", edges, None, "#000000")]), BODY)
    assert [e["kind"] for e in slide["elements"]] == ["image"]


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
