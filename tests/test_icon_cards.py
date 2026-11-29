"""Cards of an icon over a heading and a line (pdflatex, the geometry of the engineering talk's
"Q4 roadmap" page, hunt engtalk/talk2 p5): three \\hfill-separated minipages 0.32\\textwidth
wide, each `\\centering\\faDatabase\\\\[0.3em] \\textbf{Storage}\\\\ \\small Tiered retention, 90
days hot`.

The heading's font box stood 6.94 pt under its icon, within 0.8 em: it was taken for the icon's
figure label and baked into a picture with it, and the \\small lines under it came out left,
centred and right by where each card stands on the page. An icon glyph alone labels nothing
(`lone_icon`), is a picture of its own however small (`icon_figure`) and centres the lines under
it as a photo does (`centred_under_figure`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 453.54, 255.12
BODY = 10.909
ICON = "FontAwesome5Free-Solid"
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)"""

CARDS: list[Word] = [
    ("Q4", "CMSS12", 14.346, 14.05, 31.42, 4.73, 15.94), ("roadmap", "CMSS12", 14.346, 36.1, 86.81, 4.73, 15.94),
    ("�", ICON, BODY, 87.07, 96.62, 99.7, 109.25), ("Storage", "CMSSBX10", BODY, 72.79, 110.89, 117.55, 126.07),
    ("Tiered", "CMSS10", 9.963, 31.1, 57.63, 130.24, 138.03),
    ("retention,", "CMSS10", 9.963, 60.95, 100.78, 130.24, 138.03),
    ("90", "CMSS10", 9.963, 104.1, 114.07, 130.24, 138.03), ("days", "CMSS10", 9.963, 117.39, 135.44, 130.24, 138.03),
    ("hot", "CMSS10", 9.963, 138.76, 152.48, 130.24, 138.03),
    ("�", ICON, BODY, 222.0, 231.54, 99.7, 109.25), ("Security", "CMSSBX10", BODY, 206.65, 246.7, 117.55, 126.07),
    ("mTLS", "CMSS10", 9.963, 177.8, 203.41, 130.24, 138.03),
    ("between", "CMSS10", 9.963, 206.72, 240.41, 130.24, 138.03),
    ("all", "CMSS10", 9.963, 243.72, 253.25, 130.24, 138.03), ("hops", "CMSS10", 9.963, 256.57, 275.64, 130.24, 138.03),
    ("�", ICON, BODY, 356.24, 367.15, 99.7, 109.25), ("Latency", "CMSSBX10", BODY, 342.14, 381.07, 117.55, 126.07),
    ("p99", "CMSS10", 9.963, 301.02, 316.13, 130.24, 138.03),
    ("under", "CMSS10", 9.963, 319.44, 342.69, 130.24, 138.03),
    ("200 ms", "CMSS10", 9.963, 346.02, 374.34, 130.24, 138.03),
    ("end", "CMSS10", 9.963, 377.67, 392.37, 130.24, 138.03), ("to", "CMSS10", 9.963, 395.69, 404.27, 130.24, 138.03),
    ("end", "CMSS10", 9.963, 407.58, 422.29, 130.24, 138.03)]


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#23373b", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]


def fill(k: int, box: list[float], colour: str) -> RawDrawing:
    x0, y0, x1, y1 = box
    return {"id": f"p0d{k}", "type": "f", "items": "llll", "bbox": box, "fill": colour, "stroke": None,
            "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y0], [x1, y0]]), ("l", [[x1, y0], [x1, y1]]), ("l", [[x1, y1], [x0, y1]]),
                     ("l", [[x0, y1], [x0, y0]])]}


def stroke(k: int, a: tuple[float, float], b: tuple[float, float]) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]),
                                                                  max(a[1], b[1])],
            "fill": None, "stroke": "#23373b", "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": [("l", [[a[0], a[1]], [b[0], b[1]]])]}


def page(words: list[Word], drawings: list[RawDrawing]) -> RawPage:
    ground = [fill(90, [0.0, 0.0, W, H], "#ffffff"), fill(91, [0.0, 0.0, W, 23.59], "#23373b")]
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": [],
            "drawings": ground + drawings, "links": [], "frame_label": None}


def paragraphs(slide: ir.Slide) -> list[tuple[str, str]]:
    return [("".join(r["text"] for r in p["runs"]), p["align"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"] if e["role"] == "body"]


def test_an_icon_cards_heading_and_line_stay_text_centred_under_the_icon_its_own_picture():
    slide = classify_page(page(CARDS, []), BODY)
    found = paragraphs(slide)
    for words in ("Storage", "Tiered retention, 90 days hot", "Security", "mTLS between all hops", "Latency",
                  "p99 under 200 ms end to end"):
        assert (words, "center") in found, found  # (the headings were in the icons' pictures)
    icons = [e for e in slide["elements"] if e["kind"] == "image"]
    assert sorted(e["spans"] for e in icons) == [["p0s15"], ["p0s2"], ["p0s9"]]  # (each icon alone)
    assert all(e["role"] == "icon" for e in icons)
    assert [b for b in slide["left_in_background"] if b["reason"] == "figure"] == []


def test_a_word_under_an_icon_a_diagrams_arrow_leaves_is_still_its_label():
    """The guard: an icon a TikZ arrow leaves 4 pt from (a node's glyph, `\\node (db)
    {\\faDatabase}; \\draw[->] (db) -- ++(2,0);`) is part of a diagram, and the word under it its
    label, in the diagram's picture."""
    words = [w for w in CARDS[:4]]
    slide = classify_page(page(words, [stroke(0, (100.6, 104.0), (160.0, 104.0))]), BODY)
    assert "Storage" not in [t for t, _ in paragraphs(slide)]
    assert any(e["kind"] == "image" and "p0s3" in e["spans"] for e in slide["elements"])
