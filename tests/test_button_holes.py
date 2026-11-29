"""A citation before a beamer button: `Thomason (1984). \\hyperlink{x}{\\beamergotobutton{Details}}`
(pdflatex, the academic hunt's reproducer). The button is a hole (`graphic_holes`); its 5.98 pt
label, 2 pt above the baseline, read as a superscript of "(1984)." 14 pt (1.28 em) before it, a
second-level script, so `formula_holes` took both for one complex formula and the citation went
into the button's picture. A span a hole holds already is a formula segment of its own; `$x_i^2$`
on the same line is still a formula hole."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)"""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], fill: str, corners: dict[str, float]) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill,
            "stroke": fill if kind == "fs" else None, "width": 0.8 if kind == "fs" else None, "fill_opacity": 1.0,
            "stroke_opacity": 1.0, "soft_mask": False, "corners": corners, "path": path}


def button(k: int, x0: float, x1: float, y0: float, y1: float) -> list[RawDrawing]:
    """beamer's \\beamergotobutton: a rounded box and the white arrow head opening it."""
    r, ym = (y1 - y0) / 2, (y0 + y1) / 2
    box: list[PathItem] = [
        ("c", [[x0 + r, y1], [x0 + 0.45 * r, y1], [x0, ym + 0.45 * r], [x0, ym]]),
        ("c", [[x0, ym], [x0, ym - 0.45 * r], [x0 + 0.45 * r, y0], [x0 + r, y0]]),
        ("l", [[x0 + r, y0], [x1 - r, y0]]),
        ("c", [[x1 - r, y0], [x1 - 0.45 * r, y0], [x1, ym - 0.45 * r], [x1, ym]]),
        ("c", [[x1, ym], [x1, ym + 0.45 * r], [x1 - 0.45 * r, y1], [x1 - r, y1]]),
        ("l", [[x1 - r, y1], [x0 + r, y1]])]
    head: list[PathItem] = [("l", [[x0 + 4.49, ym + 1.5], [x0 + 6.49, ym]]), ("l", [[x0 + 6.49, ym], [x0 + 4.49, ym - 1.5]])]
    corners = {"bl": 3.99, "tl": 3.99, "tr": 3.99, "br": 3.99}
    return [drawing(k, "fs", box, "#9999d9", corners), drawing(k + 1, "f", head, "#ffffff", {})]


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[str]:
    return [e.get("alt", "") for e in slide["elements"] if e["kind"] == "image"]


CITATION: list[Word] = [
    ("See", "CMSS10", 10.909, 28.35, 44.09, 99.04, 107.56), ("Kostochka", "CMSS10", 10.909, 47.72, 95.36, 99.04, 107.56),
    ("(1984)", "CMSS10", 10.909, 98.99, 129.28, 99.04, 107.56), ("and", "CMSS10", 10.909, 132.91, 149.4, 99.04, 107.56),
    ("Thomason", "CMSS10", 10.909, 153.04, 200.7, 99.04, 107.56), ("(1984).", "CMSS10", 10.909, 204.34, 237.65, 99.04, 107.56),
    ("Details", "CMSS8", 5.978, 251.62, 269.82, 100.9, 105.57),
    ("The", "CMSS10", 10.909, 28.35, 46.24, 150.05, 158.57), ("full", "CMSS10", 10.909, 49.87, 64.02, 150.05, 158.57),
    ("proof", "CMSS10", 10.909, 67.66, 91.25, 150.05, 158.57), ("is", "CMSS10", 10.909, 94.88, 101.66, 150.05, 158.57),
    ("in", "CMSS10", 10.909, 105.29, 113.51, 150.05, 158.57), ("the", "CMSS10", 10.909, 117.15, 131.56, 150.05, 158.57),
    ("appendix", "CMSS10", 10.909, 135.2, 175.72, 150.05, 158.57), ("(Section", "CMSS10", 10.909, 179.36, 216.95, 150.05, 158.57),
    ("5).", "CMSS10", 10.909, 220.59, 233.3, 150.05, 158.57), ("Proof", "CMSS8", 5.978, 247.34, 262.02, 151.91, 156.58),
]


def test_a_citation_before_a_button_stays_text() -> None:
    slide = classify_page(page(spans(CITATION), button(0, 242.65, 273.82, 99.59, 107.56) +
                               button(2, 238.38, 266.02, 150.6, 158.57)), 10.909)
    assert any(t.rstrip().endswith("Thomason (1984).") for t in texts(slide))  # was "... Thomason "
    assert any(t.rstrip().endswith("(Section 5).") for t in texts(slide))
    assert sorted(pictures(slide)) == ["Details", "Proof"]  # was "(1984). Details", "5). Proof"


WEIGHTS: list[Word] = [
    ("The", "CMSS10", 10.909, 28.35, 46.24, 113.05, 121.58), ("weights", "CMSS10", 10.909, 49.87, 83.67, 113.05, 121.58),
    ("x", "CMSSI10", 10.909, 87.35, 92.38, 113.05, 121.58), ("2", "CMSS8", 7.97, 93.38, 97.61, 111.39, 117.62),
    ("i", "CMSSI8", 7.97, 92.38, 94.39, 118.6, 124.83), ("add", "CMSS10", 10.909, 101.75, 118.24, 113.05, 121.58),
    ("up", "CMSS10", 10.909, 121.87, 133.13, 113.05, 121.58), ("to", "CMSS10", 10.909, 136.76, 146.16, 113.05, 121.58),
    ("one", "CMSS10", 10.909, 149.8, 165.73, 113.05, 121.58), ("(1984).", "CMSS10", 10.909, 169.36, 202.67, 113.05, 121.58),
    ("Details", "CMSS8", 5.978, 216.56, 234.76, 114.91, 119.59),
]


def test_a_formula_with_stacked_scripts_beside_a_button_is_still_a_hole() -> None:
    # `The weights $x_i^2$ add up to one (1984). \beamergotobutton{Details}`
    slide = classify_page(page(spans(WEIGHTS), button(0, 207.58, 238.77, 113.61, 121.58)), 10.909)
    assert sorted(pictures(slide)) == ["Details", "x i 2"]
    assert any(t.rstrip().endswith("add up to one (1984).") for t in texts(slide))

