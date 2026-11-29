"""Arrow heads TikZ grows with their line, on pages taken from pdflatex PDFs (a hunt's tip grid:
19 tips at thin, thick, very thick and ultra thick, and its sequence diagram). arrows.meta draws a
head about 3 pt + 3.5-4 line widths across, so from `thick` on most are over `TIP_SIZE` (6 pt):

- a stroked -> head (two curves, 6.2 pt on a thick line) was read as a curve: two arcs where the
  head was, the line headless;
- a filled -latex head (7.6 pt very thick) was a shape of no kind, the flowchart a picture;
- a sequence diagram's messages, shafts over half the page, were taken for theme hairlines when
  their heads were that large (`arrow_shaft`), and lost into the background;

and two that were wrong at any width: a |-| bar read as an OPEN_ARROW (the interval a double
arrow), and ->>'s second head, at no line's end, refusing the diagram (`loose_arrow_tip`)."""

from beamer2slides import ir
from beamer2slides.classify import Rect, classify_page
from beamer2slides.classify_figures import head_on
from beamer2slides.classify_graphics import arrow_shaft
from beamer2slides.ir import DiagramElement, DiagramLine
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Point = tuple[float, float]


def spans(words: list[tuple[str, float, float, float, float]]) -> list[RawSpan]:
    """(text, x0, x1, top, baseline) in CMSS10 at BODY."""
    return [{"id": f"p0s{i}", "text": text, "font": "CMSS10", "size": BODY, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + BODY], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, top, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], width: float | None, fill: str | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill,
            "stroke": None if kind == "f" else "#000000", "width": width, "fill_opacity": 1.0,
            "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def stroke(k: int, a: Point, b: Point, width: float) -> RawDrawing:
    return drawing(k, "s", [("l", [[a[0], a[1]], [b[0], b[1]]])], width, None)


def box(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return drawing(k, "s", [("re", [[x0, y0], [x1, y1]])], 0.4, None)


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def diagrams(slide: ir.Slide) -> list[DiagramElement]:
    return [e for e in slide["elements"] if e["kind"] == "diagram"]


# Alpha -> Beta, Beta -> Gamma below it, as every frame of the tip grid draws them
WORDS = spans([("Alpha", 43.69, 70.05, 95.2, 103.73), ("Beta", 174.2, 195.48, 96.26, 104.79),
               ("Gamma", 167.3, 202.37, 153.35, 161.88)])
BOXES = [box(0, 28.55, 89.66, 85.24, 112.34), box(1, 156.5, 89.66, 213.2, 112.34), box(2, 156.5, 146.75, 213.2, 169.43)]


def to_head(k: int, tip: Point, w: float, h: float) -> RawDrawing:
    """arrows.meta's -> on a thick line: two curves back from the point, `w` deep and `h` wide,
    pointing right."""
    x, y = tip
    return drawing(k, "s", [("c", [[x - w, y - h / 2], [x - 0.82 * w, y - 0.2 * h], [x - 0.41 * w, y - 0.06 * h], [x, y]]),
                            ("c", [[x, y], [x - 0.41 * w, y + 0.06 * h], [x - 0.82 * w, y + 0.2 * h], [x - w, y + h / 2]])],
                   0.8, None)


def to_head_down(k: int, tip: Point, w: float, h: float) -> RawDrawing:
    x, y = tip
    return drawing(k, "s", [("c", [[x + h / 2, y - w], [x + 0.2 * h, y - 0.82 * w], [x + 0.06 * h, y - 0.41 * w], [x, y]]),
                            ("c", [[x, y], [x - 0.06 * h, y - 0.41 * w], [x - 0.2 * h, y - 0.82 * w], [x - h / 2, y - w]])],
                   0.8, None)


def test_a_stroked_head_grown_with_a_thick_line_is_a_tip_not_two_arcs():
    # \draw[->, thick] with arrows.meta: the head 2.55 x 6.22 pt
    arrows = [stroke(3, (85.44, 101.0), (155.51, 101.0), 0.8), to_head(4, (155.91, 101.0), 2.55, 6.22),
              stroke(5, (184.85, 112.54), (184.85, 145.76), 0.8), to_head_down(6, (184.85, 146.15), 2.55, 6.22)]
    slide = classify_page(page(WORDS, BOXES + arrows), BODY)
    (diagram,) = diagrams(slide)
    assert [(ln.get("arrow_to"), "sweep" in ln) for ln in diagram["lines"]] == [("OPEN_ARROW", False)] * 2


def latex_head(k: int, tip: Point, w: float, h: float) -> RawDrawing:
    """A filled -latex head pointing right: a curve, the straight back, a curve."""
    x, y = tip
    return drawing(k, "f", [("c", [[x, y], [x - 0.27 * w, y - 0.07 * h], [x - 0.7 * w, y - 0.27 * h], [x - w, y - h / 2]]),
                            ("l", [[x - w, y - h / 2], [x - w, y + h / 2]]),
                            ("c", [[x - w, y + h / 2], [x - 0.7 * w, y + 0.27 * h], [x - 0.27 * w, y + 0.07 * h], [x, y]])],
                   None, "#000000")


def test_a_filled_head_grown_with_a_very_thick_line_is_a_tip_not_a_shape_of_no_kind():
    # \draw[-latex, very thick]: 6.38 x 4.78 pt; it made the flowchart a picture (unknown_shape)
    arrows = [stroke(3, (85.44, 101.0), (150.57, 101.0), 1.2), latex_head(4, (156.31, 101.0), 6.38, 4.78)]
    slide = classify_page(page(WORDS[:2], BOXES[:2] + arrows), BODY)
    (diagram,) = diagrams(slide)
    (line,) = diagram["lines"]
    assert line["arrow_to"] == "FILL_ARROW" and line["to"][0] >= 156.0  # reaches the head's point


def test_a_second_head_on_a_line_is_dropped_and_the_diagram_stays_native():
    # \draw[->>]: the front head on the line's end, the other 2.5 pt behind it, on no end
    arrows = [stroke(3, (85.44, 101.0), (155.91, 101.0), 0.4), to_head(4, (153.64, 101.0), 2.08, 4.78),
              to_head(5, (156.11, 101.0), 2.08, 4.78)]
    slide = classify_page(page(WORDS[:2], BOXES[:2] + arrows), BODY)
    assert slide.get("diagram_refusals", []) == []
    (diagram,) = diagrams(slide)
    assert [(ln.get("arrow_from"), ln.get("arrow_to")) for ln in diagram["lines"]] == [(None, "OPEN_ARROW")]


def test_an_interval_bar_is_a_short_line_not_a_head():
    # \draw[|-|]: a 4.58 pt bar across each end, drawn right after the line
    bars = [stroke(3, (85.74, 101.0), (156.01, 101.0), 0.4), stroke(4, (85.64, 103.29), (85.64, 98.71), 0.4),
            stroke(5, (156.11, 98.71), (156.11, 103.29), 0.4)]
    slide = classify_page(page(WORDS[:2], BOXES[:2] + bars), BODY)
    (diagram,) = diagrams(slide)
    lines = diagram["lines"]
    assert [(ln.get("arrow_from"), ln.get("arrow_to")) for ln in lines] == [(None, None)] * 3
    assert sorted(round(abs(ln["to"][1] - ln["from"][1]), 2) for ln in lines) == [0.0, 4.58, 4.58]


def test_a_stroke_of_no_length_after_a_line_is_no_bar_and_the_page_classifies():
    # \node[draw] (a) {Router}; \draw (a.east) -- (3,0); \draw (3,0) -- (3,0); (lalic's appendix
    # footer): the point drawn right after the line, at its end, was taken for a |-| bar, whose
    # segments `straight_runs` dropped, and the page failed to classify (IndexError)
    words = spans([("Router", 133.05, 163.67, 118.31, 126.84)])
    drawings = [box(0, 129.42, 115.63, 167.34, 130.47), stroke(1, (167.54, 123.05), (233.42, 123.05), 0.4),
                stroke(2, (233.42, 123.05), (233.42, 123.05), 0.4)]
    slide = classify_page(page(words, drawings), BODY)
    (diagram,) = diagrams(slide)
    assert [(ln["from"], ln["to"]) for ln in diagram["lines"]] == [([167.54, 123.05], [233.42, 123.05])]


def test_a_sequence_diagram_keeps_its_messages_when_their_heads_grew_with_them():
    # Client and Server, their lifelines, and three \draw[->, thick] messages 226 pt long
    words = spans([("Client", 43.59, 70.15, 73.38, 81.9), ("Server", 269.54, 297.75, 73.38, 81.9),
                   ("SYN", 159.75, 180.79, 93.9, 102.43), ("SYN+ACK", 144.75, 195.76, 121.34, 129.87),
                   ("ACK", 159.52, 181.01, 150.6, 159.12)])
    actors = [drawing(k, "fs", [("re", [[x, 68.2], [x + 56.69, 88.04]])], 0.4, "#e6e6ff")
              for k, x in enumerate((28.55, 255.32))]
    lifelines = [stroke(2, (56.89, 88.24), (56.89, 201.62), 0.4), stroke(3, (283.67, 88.24), (283.67, 201.62), 0.4)]
    for d in lifelines:
        d["stroke"] = "#808080"
    back = drawing(7, "s", [("c", [[59.84, 137.92], [59.37, 136.05], [58.34, 135.17], [57.29, 134.81]]),
                            ("c", [[57.29, 134.81], [58.34, 134.45], [59.37, 133.57], [59.84, 131.7]])], 0.8, None)
    messages = [stroke(4, (56.89, 106.46), (282.87, 106.46), 0.8), to_head(5, (283.27, 106.46), 2.55, 6.22),
                stroke(6, (57.69, 134.81), (283.67, 134.81), 0.8), back,
                stroke(8, (56.89, 163.16), (282.87, 163.16), 0.8), to_head(9, (283.27, 163.16), 2.55, 6.22)]
    slide = classify_page(page(words, actors + lifelines + messages), BODY)
    (diagram,) = diagrams(slide)
    heads = [(ln.get("arrow_from"), ln.get("arrow_to")) for ln in diagram["lines"] if abs(ln["to"][0] - ln["from"][0]) > 200]
    assert heads == [(None, "OPEN_ARROW"), ("OPEN_ARROW", None), (None, "OPEN_ARROW")]
    assert slide["left_in_background"] == []


SHAFT: DiagramLine = {"from": [85.44, 101.0], "to": [155.51, 101.0], "stroke": "#000000", "width": 0.8,
                      "arrow_from": None, "arrow_to": None}


def placed(d: RawDrawing, k: int) -> str | None:
    """Where drawing `k` lies as a head of SHAFT, drawn as drawing 3."""
    return head_on(k, d["path"] or [], Rect.of(d["bbox"]), [SHAFT], {id(SHAFT): 3})


def test_a_head_is_a_path_drawn_right_after_its_line_and_shaped_as_one():
    head = to_head(0, (155.91, 101.0), 2.55, 6.22)
    assert placed(head, 4) == "end"
    assert placed(head, 6) is None  # drawn later than the line's heads: something else's
    assert placed(to_head(0, (159.5, 101.0), 2.55, 6.22), 4) == "stacked"  # ->>'s other head
    assert placed(to_head(0, (175.0, 101.0), 2.55, 6.22), 4) is None  # far past the line's end


def test_what_only_meets_a_line_end_is_no_head():
    # a curve leaving the line's end (a bend drawn on from it): lopsided, not mirrored
    bend = drawing(0, "s", [("c", [[155.51, 101.0], [158.0, 101.0], [160.0, 99.0], [161.0, 96.0]])], 0.8, None)
    assert placed(bend, 4) is None
    # a square or diamond marker on the end: mirrored both ways, it points nowhere
    square = drawing(0, "f", [("l", [[151.5, 97.0], [159.5, 97.0]]), ("l", [[159.5, 97.0], [159.5, 105.0]]),
                              ("l", [[159.5, 105.0], [151.5, 105.0]]), ("l", [[151.5, 105.0], [151.5, 97.0]])],
                     None, "#000000")
    diamond = drawing(0, "f", [("l", [[151.0, 101.0], [155.5, 96.5]]), ("l", [[155.5, 96.5], [160.0, 101.0]]),
                               ("l", [[160.0, 101.0], [155.5, 105.5]]), ("l", [[155.5, 105.5], [151.0, 101.0]])],
                      None, "#000000")
    assert placed(square, 4) is None and placed(diamond, 4) is None
    # a single stroke across it is a |-| bar; a head larger than any TikZ draws is a shape
    assert placed(stroke(0, (155.51, 95.0), (155.51, 107.0), 0.8), 4) is None
    assert placed(to_head(0, (155.91, 101.0), 6.0, 14.0), 4) is None


def test_a_long_arrow_with_a_grown_head_is_no_hairline():
    shaft = stroke(0, (56.89, 106.46), (282.87, 106.46), 0.8)
    head = to_head(1, (283.27, 106.46), 2.55, 6.22)  # 6.22 pt: over the 6 pt of a plain head
    other = stroke(2, (10.0, 20.0), (300.0, 20.0), 0.4)
    assert arrow_shaft(shaft, [shaft, head])
    assert not arrow_shaft(shaft, [shaft, other, other, head])  # drawn too long after it: no head of its
