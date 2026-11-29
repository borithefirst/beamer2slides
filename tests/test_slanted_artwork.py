"""Theme artwork that does not fill its box, on a synthetic page with the geometry of the trigon
theme's style1 frames (ctanthemes hunt r3): a grey triangle, (0, 92.78), (0, 417.46), (281.2,
255.12) cut by the page, under the lower left of the text. Judged by its 281 x 162 pt box, it took
a list's ▶ apart from its words (`artwork_of`: words on two boxes of artwork are two lines) and a
display's limits above its slope for theme text (`on_edge_artwork`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.extract import path_paints
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

W, H = 453.54, 255.12
BODY = 10.909
SANS = "SourceSansPro-Regular"
TRIANGLE: list[PathItem] = [("l", [[281.2, 255.12], [0.0, 92.78]]), ("l", [[0.0, 92.78], [0.0, 417.46]]),
                            ("l", [[0.0, 417.46], [281.2, 255.12]])]


def word(text: str, font: str, size: float, color: str, x0: float, x1: float, baseline: float) -> RawSpan:
    return {"id": "", "text": text, "font": font, "size": size, "color": color, "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, baseline - 0.78 * size, x1, baseline + 0.22 * size],
            "dir": [1.0, 0.0], "smallcaps": False}


def page(words: list[RawSpan]) -> RawPage:
    spans: list[RawSpan] = []
    for i, w in enumerate(words):
        s = w.copy()
        s["id"] = f"p0s{i}"
        spans.append(s)
    ground: RawDrawing = {"id": "p0d0", "type": "f", "items": "re", "bbox": [0.0, 0.0, W, H], "fill": "#ffffff",
                          "stroke": None, "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                          "soft_mask": False, "corners": {}, "path": [("re", [[0.0, 0.0], [W, H]])]}
    grey: RawDrawing = {"id": "p0d1", "type": "f", "items": "lll", "bbox": [0.0, 92.78, 281.2, 255.12],
                        "fill": "#eeece8", "stroke": None, "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                        "soft_mask": False, "corners": {}, "path": TRIANGLE, "clipped": True}
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [],
            "drawings": [ground, grey], "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


TITLE = word("Results", SANS, 17.215, "#000000", 22.68, 74.7, 36.54)
TEAL = "#00707f"


def test_a_slope_under_a_list_is_no_edge_between_its_bullets_and_words() -> None:
    # the Cons column: its ▶ inside the triangle's box (x < 281.2) but above its slope, the words
    # beyond the box; and the Pros column's second ▶ on the grey, its words above the slope
    words = [TITLE,
             word("Pros", "SourceSansPro-Semibold", BODY, "#000000", 20.56, 41.57, 86.26),
             word("▶", "MSAM10", BODY, TEAL, 28.44, 36.92, 103.59),
             word("cheaper inference", SANS, BODY, "#000000", 42.38, 123.86, 104.83),
             word("▶", "MSAM10", BODY, TEAL, 28.44, 36.92, 122.16),
             word("more parameters", SANS, BODY, "#000000", 42.38, 120.68, 123.4),
             word("Cons", "SourceSansPro-Semibold", BODY, "#000000", 237.05, 260.17, 86.26),
             word("▶", "MSAM10", BODY, TEAL, 244.93, 253.41, 103.59),
             word("harder to train", SANS, BODY, "#000000", 258.87, 324.47, 104.83),
             word("▶", "MSAM10", BODY, TEAL, 244.93, 253.41, 122.16),
             word("uneven memory use", SANS, BODY, "#000000", 258.87, 351.54, 123.4)]
    got = texts(classify_page(page(words), BODY))
    assert "▶" not in got  # (before: 'Cons', '▶', 'harder to train', '▶', 'uneven memory use')
    assert {"harder to train", "uneven memory use", "cheaper inference", "more parameters"} <= set(got)


def test_small_words_above_a_slope_are_no_theme_text() -> None:
    # trigon p8: a display's \sum limits at 7.97 pt inside the triangle's box, over its slope,
    # were theme text left in the background; a source line on the grey still is
    above = word("Institute for Applied Computation", SANS, 7.97, "#000000", 170.97, 282.57, 112.0)
    on = word("Source: internal benchmark, March 2027.", SANS, 7.97, "#000000", 22.68, 158.84, 185.09)
    slide = classify_page(page([TITLE, above, on]), BODY)
    assert "Institute for Applied Computation" in texts(slide)
    assert [b["spans"] for b in slide["left_in_background"] if b["reason"] == "theme"] == [["p0s2"]]


def test_a_filled_path_paints_by_its_fill_rule() -> None:
    assert path_paints(TRIANGLE, 50.0, 200.0, False) and not path_paints(TRIANGLE, 200.0, 120.0, False)
    # a ring: a square inside a square, both drawn the same way round, holed only under even-odd
    ring: list[PathItem] = [("l", [[0.0, 0.0], [10.0, 0.0]]), ("l", [[10.0, 0.0], [10.0, 10.0]]),
                            ("l", [[10.0, 10.0], [0.0, 10.0]]), ("re", [[3.0, 3.0], [7.0, 7.0]])]
    assert path_paints(ring, 1.0, 5.0, True) and not path_paints(ring, 5.0, 5.0, True)
    assert path_paints(ring, 5.0, 5.0, False)
    # a curve's side: a quarter disc
    disc: list[PathItem] = [("l", [[0.0, 0.0], [10.0, 0.0]]), ("c", [[10.0, 0.0], [10.0, 5.52], [5.52, 10.0], [0.0, 10.0]])]
    assert path_paints(disc, 6.0, 6.0, False) and not path_paints(disc, 9.0, 9.0, False)
