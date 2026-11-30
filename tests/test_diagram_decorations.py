"""A TikZ diagram's words keep the rules their words already took (a v0.16.1 bug report, the
geometry of its pdflatex reproducers): an OT1 \\_ is read as '_' and an \\underline or \\sout as
its run's style (`underscores`, `text_decorations`, `decor_ids`), but `diagram_from` read the
same rules again as its own: a node's \\_ a fraction bar (the node a math picture), an edge
label's a loose arrow tip (the whole diagram a picture), an \\underline a stray connector. And a
label's underline and strike, now no line, are written as its runs' style
(`emit_diagrams.diagram_requests_of`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.emit import FontMapper, diagram_requests
from beamer2slides.google_types import slides_json
from beamer2slides.ir import element_json
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

from .json_reads import jobj, jstr

W, H = 453.54, 255.12
BODY = 10.909
Word = tuple[str, str, float, float, float]
"""(text, font, x0, x1, baseline) at size BODY."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": BODY, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 8.53, x1, base + 2.38], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, x0, x1, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], fill: str | None, width: float) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": "#000000", "width": width,
            "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def box(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    """A `draw, rounded corners=3pt, fill=blue!5` node."""
    r, c = 2.99, 0.5523 * 2.99
    path: list[PathItem] = [
        ("l", [[x1 - r, y0], [x0 + r, y0]]), ("c", [[x0 + r, y0], [x0 + r - c, y0], [x0, y0 + r - c], [x0, y0 + r]]),
        ("l", [[x0, y0 + r], [x0, y1 - r]]), ("c", [[x0, y1 - r], [x0, y1 - r + c], [x0 + r - c, y1], [x0 + r, y1]]),
        ("l", [[x0 + r, y1], [x1 - r, y1]]), ("c", [[x1 - r, y1], [x1 - r + c, y1], [x1, y1 - r + c], [x1, y1 - r]]),
        ("l", [[x1, y1 - r], [x1, y0 + r]]), ("c", [[x1, y0 + r], [x1, y0 + r - c], [x1 - r + c, y0], [x1 - r, y0]])]
    return drawing(k, "fs", path, "#f2f2ff", 0.4)


def rule(k: int, x0: float, x1: float, y: float, width: float) -> RawDrawing:
    return drawing(k, "s", [("l", [[x0, y], [x1, y]])], None, width)


def arrow(k: int, x0: float, x1: float, y: float) -> list[RawDrawing]:
    """A thick line and its Stealth[length=3mm, width=2.2mm] head, pointing right at x1."""
    head: list[PathItem] = [("l", [[x1, y], [x1 - 6.04, y - 2.23]]), ("l", [[x1 - 6.04, y - 2.23], [x1 - 4.05, y]]),
                            ("l", [[x1 - 4.05, y], [x1 - 6.04, y + 2.23]]), ("l", [[x1 - 6.04, y + 2.23], [x1, y]])]
    return [rule(k, x0, x1 - 4.25, y, 0.8), drawing(k + 1, "fs", head, "#000000", 0.8)]


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def diagram_of(slide: ir.Slide) -> ir.Element:
    assert [e["kind"] for e in slide["elements"] if e["kind"] in ("image", "diagram")] == ["diagram"], \
        slide.get("diagram_refusals")
    [d] = [e for e in slide["elements"] if e["kind"] == "diagram"]
    return d


def node_texts(d: ir.Element) -> list[str]:
    assert d["kind"] == "diagram"
    return [" / ".join("".join(r["text"] for r in p) for p in n["paragraphs"]) for n in d["nodes"]]


def test_an_underscore_in_a_node_is_its_words_not_a_math_picture():
    # \node[box] {\texttt{SINGLE\_UNDERSCORE}}; an arrow out of it to a plain node
    words = spans([("SINGLE", "CMTT10", 51.43, 85.79, 138.95), ("UNDERSCORE", "CMTT10", 89.91, 147.18, 138.95),
                   ("Plain", "CMSS10", 59.77, 82.79, 195.43), ("node", "CMSS10", 86.42, 108.29, 195.43)])
    head: list[PathItem] = [("l", [[99.31, 174.34], [101.53, 168.3]]), ("l", [[101.53, 168.3], [99.31, 170.29]]),
                            ("l", [[99.31, 170.29], [97.08, 168.3]]), ("l", [[97.08, 168.3], [99.31, 174.34]])]
    drawings = [box(0, 39.78, 118.61, 158.83, 152.62), rule(1, 86.48, 89.91, 138.75, 0.4),
                box(2, 39.78, 175.7, 158.83, 209.72),
                drawing(3, "s", [("l", [[99.31, 152.82], [99.31, 170.09]])], None, 0.8),
                drawing(4, "fs", head, "#000000", 0.8)]
    d = diagram_of(classify_page(page(words, drawings), BODY))  # (the node was a role=math picture)
    assert "SINGLE_UNDERSCORE" in node_texts(d)
    assert d["kind"] == "diagram" and len(d["lines"]) == 1


def test_an_underscore_in_an_edge_label_keeps_the_diagram_native():
    # \draw[arr] (a) -- node[above] {\texttt{rpc\_call}} (b);
    words = spans([("Client", "CMSS10", 50.68, 77.24, 122.82), ("Server", "CMSS10", 191.99, 220.2, 122.82),
                   ("rpc", "CMTT10", 112.94, 130.12, 112.57), ("call", "CMTT10", 134.24, 157.15, 112.57)])
    drawings = [box(0, 28.55, 104.86, 99.41, 133.21), box(1, 170.68, 104.86, 241.55, 133.21),
                *arrow(2, 99.61, 169.32, 119.03), rule(4, 130.81, 134.24, 112.37, 0.4)]
    d = diagram_of(classify_page(page(words, drawings), BODY))  # (refused: loose_arrow_tip)
    assert "rpc_call" in node_texts(d)
    assert d["kind"] == "diagram" and [ln["arrow_to"] for ln in d["lines"]] == ["STEALTH_ARROW"]


def underline_and_strike() -> ir.Element:
    # \node[box] {\underline{Critical} service}; \node[box] {\sout{Legacy} path}; an arrow between
    words = spans([("Critical", "CMSS10", 40.76, 73.25, 120.29), ("service", "CMSS10", 76.95, 107.0, 120.29),
                   ("Legacy", "CMSS10", 179.82, 211.12, 120.32), ("path", "CMSS10", 214.76, 235.19, 120.32)])
    drawings = [box(0, 28.55, 103.42, 119.25, 131.77), rule(1, 40.76, 73.31, 121.82, 0.44),
                box(2, 162.17, 103.42, 252.88, 131.77), rule(3, 179.58, 211.39, 117.46, 0.4),
                *arrow(4, 119.45, 160.82, 117.6)]
    return diagram_of(classify_page(page(words, drawings), BODY))


def test_an_underline_and_a_strike_in_nodes_are_their_runs_style_not_connectors():
    d = underline_and_strike()
    assert d["kind"] == "diagram"
    assert len(d["lines"]) == 1  # (the two rules were connectors across the nodes)
    styled = [(r["text"], r.get("underline"), r.get("strike")) for n in d["nodes"] for p in n["paragraphs"]
              for r in p if r.get("underline") or r.get("strike")]
    assert styled == [("Critical", True, False), ("Legacy", False, True)]


def test_a_labels_underline_and_strike_are_written():
    d = underline_and_strike()
    reqs = [slides_json(r) for r in diagram_requests(element_json(d), "s", "d", 1.0, FontMapper(), None)]
    written = [jobj(r, "updateTextStyle", "style") for r in reqs
               if "updateTextStyle" in r and "underline" in jstr(r, "updateTextStyle", "fields").split(",")]
    said = [(s.get("underline"), s.get("strikethrough")) for s in written]
    assert (True, False) in said and (False, True) in said  # (neither was written)
