"""A drawing's box is what its clip lets show (packages hunt m7b_pdfimg, m7_trim): a TikZ \\clip's
fill and the page of a PDF figure included with trim and clip were read at their paths' boxes,
a panel reaching past the page over the itemize beside it, whose ▶ bullets were cut off into a
text box of their own. On a generated PDF (both backends) and on raw pages with the reproducer's
geometry."""

import pytest

from beamer2slides import extract, ir, pdf
from beamer2slides.classify import PageClassifier, classify_page
from beamer2slides.devtools.render_torture import MEDIA, pdf_bytes
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

HELVETICA = b" /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>"
# (PDF space, y up, on a 200 x 150 page): a fill 200 x 120 clipped to 60 x 40 and a line inside
# the clip; a fill its clip lies beside; a fill unclipped
CLIPPED = (b"q 20 40 60 40 re W n 0.8 0.8 1 rg -30 10 200 120 re f 0 0 0 RG 1 w 25 45 m 75 75 l S Q"
           b" q 100 100 20 20 re W n 0 0 1 rg 150 10 20 20 re f Q 0 g 120 20 30 10 re f")
# a 30 pt 'A' standing 1 pt under the same clip, its loose box 7.7 pt past it
GLYPH = b"q 20 40 60 40 re W n 0 g BT /F1 30 Tf 30 39 Td (A) Tj ET Q"


def page_of(spec: str, content: bytes) -> RawPage:
    doc = pdf.resolve(spec).open(pdf_bytes([content], [], MEDIA, HELVETICA, b""))
    try:
        return extract.extract_page(doc[0], "1")
    finally:
        doc.close()


@pytest.mark.parametrize("spec", ["pdfium", "pure"])
def test_a_drawing_is_read_at_what_its_clip_lets_show(spec: str) -> None:
    drawings = {d["id"]: d for d in page_of(spec, CLIPPED)["drawings"]}
    # the clipped fill: the clip's box, said to be cut, its path where it goes
    fill = drawings["p0d0"]
    assert fill["bbox"] == [20.0, 70.0, 80.0, 110.0] and fill.get("clipped") is True
    assert fill["corners"] == {}
    assert fill["path"] is not None and min(p[0] for _, pts in fill["path"] for p in pts) == -30.0
    # the line the clip holds whole: as it was
    assert drawings["p0d1"]["bbox"] == [25.0, 75.0, 75.0, 105.0] and "clipped" not in drawings["p0d1"]
    # nothing of the fill beside its clip shows: no drawing, its id a gap
    assert "p0d2" not in drawings
    assert drawings["p0d3"]["bbox"] == [120.0, 120.0, 150.0, 130.0] and "clipped" not in drawings["p0d3"]


def test_a_glyph_is_read_at_what_its_clip_lets_show() -> None:
    # m7_trim: example-image-a's 98 pt 'A' reached 15 pt past the trimmed figure by its loose box,
    # and the figure grown to it ran over the caption under it. (PDFium only: the pure reader reads
    # no glyphs of a base-14 font it has no program of.)
    (a,) = page_of("pdfium", GLYPH)["spans"]
    assert a["text"] == "A" and a["bbox"] == [30.0, 82.65, 50.01, 110.0]


W, H = 362.83, 272.13
BODY = 10.909
LIST: list[tuple[str, str, list[float], list[float]]] = [
    ("▶", "MSAM10", [178.33, 101.88, 186.81, 112.79], [178.33, 112.79]),
    ("Station", "CMSS10", [192.27, 105.51, 225.12, 116.42], [192.27, 114.04]),
    ("4", "CMSS10", [228.75, 105.51, 234.21, 116.42], [228.75, 114.04]),
    ("after", "CMSS10", [237.85, 105.51, 258.91, 116.42], [237.85, 114.04]),
    ("the", "CMSS10", [262.55, 105.51, 276.96, 116.42], [262.55, 114.04]),
    ("storm", "CMSS10", [280.59, 105.51, 306.24, 116.42], [280.59, 114.04]),
    ("▶", "MSAM10", [178.33, 118.42, 186.81, 129.33], [178.33, 129.33]),
    ("Sensors", "CMSS10", [192.27, 122.05, 226.03, 132.96], [192.27, 130.57]),
    ("were", "CMSS10", [229.33, 122.05, 249.9, 132.96], [229.33, 130.57]),
    ("offline", "CMSS10", [253.2, 122.05, 280.59, 132.96], [253.2, 130.57]),
    ("for", "CMSS10", [283.9, 122.05, 296.1, 132.96], [283.9, 130.57]),
    ("two", "CMSS10", [299.4, 122.05, 315.63, 132.96], [299.4, 130.57]),
    ("days", "CMSS10", [318.94, 122.05, 338.72, 132.96], [318.94, 130.57]),
]


def spans() -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": BODY, "color": "#000000", "alpha": 255,
             "origin": origin, "bbox": bbox, "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, bbox, origin) in enumerate(LIST)]


def page(clipped: bool) -> RawPage:
    """m7b_pdfimg frame 2's TikZ picture beside its itemize, the clip widened to 120 pt (over a
    quarter of the page, as wide as a panel): \\fill (-2,-1) rectangle (6,4) under \\clip, and a
    line drawn inside the clip, the fill one rectangle (`re`, as a PDF figure's ground is: a
    rectangle outlines its box whatever its points, `box_outline`). Unclipped, the same fill
    drawn at the clip's box."""
    shown = [24.0, 103.47, 144.0, 160.16]
    path: list[PathItem] = [("re", [[-32.69, 46.78], [194.08, 188.51]])]
    if not clipped:
        path = [("re", [shown[:2], shown[2:]])]
    fill: RawDrawing = {"id": "p0d0", "type": "f", "items": "re", "bbox": shown, "fill": "#ccccff", "stroke": None,
                        "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False,
                        "corners": {}, "path": path}
    if clipped:
        fill["clipped"] = True
    line: RawDrawing = {"id": "p0d1", "type": "s", "items": "l", "bbox": [38.17, 117.64, 94.87, 145.99],
                        "fill": None, "stroke": "#000000", "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                        "soft_mask": False, "corners": {}, "path": [("l", [[38.17, 145.99], [94.87, 117.64]])]}
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(), "images": [], "drawings": [fill, line],
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def test_a_fill_its_clip_cuts_is_no_panel_and_the_list_keeps_its_bullets() -> None:
    slide = classify_page(page(True), BODY)
    assert [e["kind"] for e in slide["elements"] if e["kind"] in ("shape", "diagram")] == []
    (figure,) = [e for e in slide["elements"] if e["kind"] == "image"]
    assert figure["bbox"][0] >= 23 and figure["bbox"][2] <= 145
    assert texts(slide) == ["Station 4 after the storm", "Sensors were offline for two days"]


def test_the_same_fill_unclipped_is_still_a_panel() -> None:
    slide = classify_page(page(False), BODY)
    assert [e["kind"] for e in slide["elements"] if e["kind"] == "shape"] == ["shape"]


def word(i: int, text: str, x0: float, x1: float) -> RawSpan:
    return {"id": f"p0s{i}", "text": text, "font": "CMSS10", "size": BODY, "color": "#000000", "alpha": 255,
            "origin": [x0, 119.0], "bbox": [x0, 110.5, x1, 121.4], "dir": [1.0, 0.0], "smallcaps": False}


def rect(k: int, stroked: bool, box: list[float], path_box: list[float]) -> RawDrawing:
    x0, y0, x1, y1 = path_box
    return {"id": f"p0d{k}", "type": "fs" if stroked else "f", "items": "re", "bbox": box, "fill": "#ccccff",
            "stroke": "#000000" if stroked else None, "width": 0.4 if stroked else None, "fill_opacity": 1.0,
            "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": [("re", [[x0, y0], [x1, y1]])]}


def boxes(clipped: bool) -> RawPage:
    """Two framed boxes with a word each and a line between them, the first box's fill clipped to
    what shows from a path twice as large (a node's fill under a \\clip)."""
    left, right = [60.0, 100.0, 120.0, 130.0], [200.0, 100.0, 260.0, 130.0]
    fill = rect(0, True, left, [30.0, 85.0, 150.0, 145.0] if clipped else left)
    if clipped:
        fill["clipped"] = True
    line: RawDrawing = {"id": "p0d2", "type": "s", "items": "l", "bbox": [120.0, 115.0, 200.0, 115.0],
                        "fill": None, "stroke": "#000000", "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                        "soft_mask": False, "corners": {}, "path": [("l", [[120.0, 115.0], [200.0, 115.0]])]}
    return {"index": 0, "label": "1", "size": [W, H], "spans": [word(0, "In", 84.0, 94.0), word(1, "Out", 221.0, 239.0)],
            "images": [], "drawings": [fill, rect(1, True, right, right), line], "links": [], "frame_label": None}


def test_a_drawing_its_clip_cuts_is_no_diagram_node() -> None:
    assert [e["kind"] for e in classify_page(boxes(False), BODY)["elements"]] == ["diagram"]
    classifier = PageClassifier(boxes(True), BODY)
    assert "diagram" not in [e["kind"] for e in classifier.classify()["elements"]]
    assert [r.reason for r in classifier.diagram_refusals] == ["clipped"]
