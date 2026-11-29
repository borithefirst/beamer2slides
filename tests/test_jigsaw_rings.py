"""tcolorbox's `enhanced jigsaw` skin fills its frame as one path: the outer rounded box, then a
hole per inner part. Quarto writes every callout this way (pages from pdflatex PDFs of its exact
options): a titled callout's ring has two holes, title area and body, and a simple callout in a
0.6\\textwidth column one hole whose 2.13 pt left rule is more than 1% of its 184 pt width. Both
were refused as a box's outline (`box_outline`), the ring became a graphic over the callout's
words and the callout one picture, its words not editable."""

from beamer2slides import ir
from beamer2slides.classify import Rect, classify_page
from beamer2slides.classify_model import box_outline
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float]
"""(text, font, x0, x1, baseline) at size BODY."""

# A titled Quarto note (enhanced jigsaw, opacitybacktitle=0.6, opacityback=0): the outer box,
# the body hole (30.47..334.07 x 135.6..162.31), the title hole above it (..113.36).
TITLED_RING: list[PathItem] = [
    ("l", [[28.35, 161.32], [28.35, 114.35]]), ("c", [[28.35, 114.35], [28.35, 113.57], [28.98, 112.93], [29.76, 112.93]]),
    ("l", [[29.76, 112.93], [333.07, 112.93]]), ("c", [[333.07, 112.93], [333.86, 112.93], [334.49, 113.57], [334.49, 114.35]]),
    ("l", [[334.49, 114.35], [334.49, 161.32]]), ("c", [[334.49, 161.32], [334.49, 162.1], [333.86, 162.73], [333.07, 162.73]]),
    ("l", [[333.07, 162.73], [29.76, 162.73]]), ("c", [[29.76, 162.73], [28.98, 162.73], [28.35, 162.1], [28.35, 161.32]]),
    ("l", [[30.47, 161.32], [30.47, 135.6]]), ("l", [[30.47, 135.6], [334.07, 135.6]]),
    ("l", [[334.07, 135.6], [334.07, 161.32]]), ("c", [[334.07, 161.32], [334.07, 161.86], [333.62, 162.31], [333.07, 162.31]]),
    ("l", [[333.07, 162.31], [31.46, 162.31]]), ("c", [[31.46, 162.31], [30.92, 162.31], [30.47, 161.86], [30.47, 161.32]]),
    ("l", [[30.47, 135.6], [30.47, 114.35]]), ("c", [[30.47, 114.35], [30.47, 113.8], [30.92, 113.36], [31.46, 113.36]]),
    ("l", [[31.46, 113.36], [333.07, 113.36]]), ("c", [[333.07, 113.36], [333.62, 113.36], [334.07, 113.8], [334.07, 114.35]]),
    ("l", [[334.07, 114.35], [334.07, 135.6]]), ("l", [[334.07, 135.6], [30.47, 135.6]])]
TITLE_BAND: list[PathItem] = TITLED_RING[14:]

# A simple Quarto callout in a 0.6\textwidth column: one hole, 2.12 pt in on the left.
COLUMN_RING: list[PathItem] = [
    ("l", [[24.0, 163.86], [24.0, 104.62]]), ("c", [[24.0, 104.62], [24.0, 103.83], [24.63, 103.2], [25.42, 103.2]]),
    ("l", [[25.42, 103.2], [206.27, 103.2]]), ("c", [[206.27, 103.2], [207.05, 103.2], [207.69, 103.83], [207.69, 104.62]]),
    ("l", [[207.69, 104.62], [207.69, 163.86]]), ("c", [[207.69, 163.86], [207.69, 164.64], [207.05, 165.28], [206.27, 165.28]]),
    ("l", [[206.27, 165.28], [25.42, 165.28]]), ("c", [[25.42, 165.28], [24.63, 165.28], [24.0, 164.64], [24.0, 163.86]]),
    ("l", [[26.12, 163.86], [26.12, 104.62]]), ("c", [[26.12, 104.62], [26.12, 104.07], [26.57, 103.62], [27.12, 103.62]]),
    ("l", [[27.12, 103.62], [206.27, 103.62]]), ("c", [[206.27, 103.62], [206.82, 103.62], [207.26, 104.07], [207.26, 104.62]]),
    ("l", [[207.26, 104.62], [207.26, 163.86]]), ("c", [[207.26, 163.86], [207.26, 164.41], [206.82, 164.85], [206.27, 164.85]]),
    ("l", [[206.27, 164.85], [27.12, 164.85]]), ("c", [[27.12, 164.85], [26.57, 164.85], [26.12, 164.41], [26.12, 163.86]])]


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": BODY, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 8.52, x1, base + 2.39], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, x0, x1, base) in enumerate(words)]


def fill(k: int, path: list[PathItem], color: str, opacity: float) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": "f", "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": color, "stroke": None, "width": None,
            "fill_opacity": opacity, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> str:
    return " | ".join("".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
                      for p in e["paragraphs"])


def test_a_titled_callouts_ring_outlines_its_box():
    ring = fill(16, TITLED_RING, "#4582ec", 1.0)
    assert box_outline(ring, Rect.of(ring["bbox"]))
    column = fill(16, COLUMN_RING, "#4582ec", 1.0)
    assert box_outline(column, Rect.of(column["bbox"]))


def test_a_titled_callout_keeps_its_words_and_its_title_band():
    words = spans([("Note", "CMSS10", 48.52, 70.48, 128.57), ("All", "CMSS10", 38.98, 51.43, 151.68),
                   ("examples", "CMSS10", 55.07, 96.09, 151.68), ("use", "CMSS10", 99.73, 114.38, 151.68),
                   ("Rust", "CMSS10", 118.01, 138.79, 151.68), ("1.82", "CMSS10", 142.43, 161.81, 151.68)])
    slide = classify_page(page(words, [fill(16, TITLED_RING, "#4582ec", 1.0), fill(18, TITLE_BAND, "#e6eefc", 0.6)]), BODY)
    assert not [e for e in slide["elements"] if e["kind"] == "image"]  # (it was one picture of them all)
    assert "All examples use Rust 1.82" in texts(slide) and "Note" in texts(slide)
    # the translucent title band is a shape of its own over the ring's box
    assert any(e["kind"] == "shape" and e.get("drawing") == "p0d18" and e.get("opacity") == 0.6 for e in slide["elements"])


def test_a_callout_in_a_column_keeps_its_words():
    words = spans([("Note", "CMSSBX10", 50.22, 74.86, 120.75), ("Builds", "CMSS10", 50.22, 78.11, 142.8),
                   ("are", "CMSS10", 85.65, 99.15, 142.8), ("reproducible", "CMSS10", 106.7, 161.83, 142.8),
                   ("when", "CMSS10", 169.37, 192.92, 142.8), ("the", "CMSS10", 50.22, 64.63, 156.35),
                   ("lock", "CMSS10", 68.26, 86.79, 156.35), ("Some", "CMSS10", 231.68, 256.7, 132.61),
                   ("words", "CMSS10", 260.33, 286.16, 132.61)])
    slide = classify_page(page(words, [fill(16, COLUMN_RING, "#4582ec", 1.0)]), BODY)
    assert not [e for e in slide["elements"] if e["kind"] == "image"]
    assert "Builds are reproducible when the lock" in texts(slide)


def bar(x0: float, x1: float, top: float) -> list[PathItem]:
    return [("l", [[x0, 100.0], [x0, top]]), ("l", [[x0, top], [x1, top]]), ("l", [[x1, top], [x1, 100.0]]),
            ("l", [[x1, 100.0], [x0, 100.0]])]


def test_a_bar_series_drawn_as_one_path_outlines_no_box():
    # the first bar the tallest: its points all lie on the series' bounding box, and its mates
    # are closed outlines inside that box - side by side, not inside the first bar's
    series = fill(3, bar(10, 20, 50) + bar(25, 35, 70) + bar(40, 50, 80), "#1f77b4", 1.0)
    assert not box_outline(series, Rect.of(series["bbox"]))


def test_overlapping_inner_outlines_are_no_ring():
    outer = bar(10, 110, 0)
    overlapping = fill(4, outer + bar(20, 70, 20) + bar(50, 100, 20), "#1f77b4", 1.0)
    assert not box_outline(overlapping, Rect.of(overlapping["bbox"]))
    apart = fill(5, outer + bar(20, 55, 20) + bar(55, 100, 20), "#1f77b4", 1.0)
    assert box_outline(apart, Rect.of(apart["bbox"]))
