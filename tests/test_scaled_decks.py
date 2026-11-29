"""Decks set large (beamerposter's PowerPoint-size trick, a [20pt] class option) measured against
limits taken at beamer's 10.95 pt body, on pages with the reproducers' geometry (the page-geometry
hunt's balls_min.pdf, t20.pdf and t11thick.pdf, trimmed to what matters):

- beamerposter `size=custom,width=33.867,height=19.05,scale=1.5` (body 37.18 pt) draws Madrid's
  itemize balls 17 x 18 pt, over the absolute `SMALL_IMAGE_PT` (12): each ball was an icon
  picture beside its item and the list had no bullets (`small_image`);
- a [20pt] deck's booktabs \\toprule and \\bottomrule are filled boxes 1.55 pt tall, an 11 pt
  deck's \\toprule[1.6pt] 1.59 pt, over the absolute 1.5 pt a table's filled rule could be: the
  first table was a picture, the second's thick rules stayed in its background (`rule_limit`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.classify_model import Rect, rule_limit, small_image
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawImage, RawPage, RawSpan

Word = tuple[str, float, float, float, float]
"""(text, x0, x1, top, baseline)."""


def spans(words: list[Word], font: str, size: float, first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, top, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], width: float | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": "#000000" if kind == "f" else None,
            "stroke": None if kind == "f" else "#000000", "width": width, "fill_opacity": 1.0,
            "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def page(size: tuple[float, float], words: list[RawSpan], images: list[RawImage], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [size[0], size[1]], "spans": words, "images": images,
            "drawings": drawings, "links": [], "frame_label": None}


def bullets(slide: ir.Slide) -> list[ir.Bullet | None]:
    return [p["bullet"] for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


POSTER_BODY = 37.181


def poster_items() -> tuple[list[RawSpan], list[RawImage]]:
    """balls_min.pdf: three items of Madrid's itemize under a 33.867 x 19.05 cm page at scale=1.5."""
    lines = [[("Slides", 76.36, 159.13), ("come", 170.8, 246.99), ("in", 258.62, 284.84), ("many", 296.51, 374.89)],
             [("Projectors", 76.36, 222.63), ("are", 234.27, 277.44), ("mostly", 289.11, 384.55), ("wide", 396.19, 461.7)],
             [("A", 76.36, 99.56), ("converter", 111.2, 245.61), ("must", 257.25, 328.89), ("keep", 340.53, 405.52)]]
    words: list[RawSpan] = []
    for k, line in enumerate(lines):
        base = 230.96 + 47.82 * k
        words += spans([(t, x0, x1, base - 29.03, base) for t, x0, x1 in line], "CMSS17", POSTER_BODY, len(words))
    images: list[RawImage] = [{"id": f"p0i{k}", "bbox": [43.0, 213.0 + 48 * k, 60.0, 231.0 + 48 * k], "px": [17, 18]}
                              for k in range(3)]
    return words, images


def test_a_poster_decks_ball_bullets_are_its_items_bullets():
    words, images = poster_items()
    slide = classify_page(page((960.01, 540.0), words, images, []), POSTER_BODY)
    marks = bullets(slide)
    assert len(marks) == 3
    assert [b["kind"] if b else None for b in marks] == ["image"] * 3
    assert [b["image"] for b in marks if b and b["kind"] == "image"] == ["p0i0", "p0i1", "p0i2"]
    assert not [e for e in slide["elements"] if e["kind"] == "image"]  # (each ball was an icon picture)


def test_a_small_image_is_one_of_a_letters_size_at_the_decks_scale():
    assert small_image(Rect(43.0, 213.0, 60.0, 231.0), POSTER_BODY)  # the poster's 17 x 18 pt ball
    assert not small_image(Rect(43.0, 213.0, 60.0, 231.0), 10.909)  # a 17 pt picture in an 11 pt deck
    assert small_image(Rect(0.0, 0.0, 300.0, 6.0), 10.909)  # a block shadow's strip, thin at any size
    assert not small_image(Rect(0.0, 0.0, 300.0, 30.0), POSTER_BODY)  # a strip of a picture, long one way


def booktabs(body: float, font: str, top: tuple[float, float], mid: tuple[float, float], bottom: tuple[float, float],
             rows: list[tuple[float, list[tuple[str, float, float]]]]) -> RawPage:
    """A three-column booktabs tabular at (28.35, ...) - (209.54 or 145.97, ...): \\toprule and
    \\bottomrule filled boxes from `top` and `bottom` (y0, y1), \\midrule a stroke at mid (y, width)."""
    x1 = 209.54 if body > 15 else 145.97
    words: list[RawSpan] = []
    for base, cells in rows:
        words += spans([(t, a, b, base - 0.78 * body, base) for t, a, b in cells], font, body, len(words))
    def box(k: int, y0: float, y1: float) -> RawDrawing:
        return drawing(k, "f", [("re", [[28.35, y0], [x1, y1]])], None)
    rules = [box(0, *top), drawing(1, "s", [("l", [[28.35, mid[0]], [x1, mid[0]]])], mid[1]), box(2, *bottom)]
    return page((453.54, 255.12), words, [], rules)


def tables(slide: ir.Slide) -> list[ir.TableElement]:
    return [e for e in slide["elements"] if e["kind"] == "table"]


def test_a_20pt_decks_booktabs_table_is_a_table():
    body = 20.663
    raw = booktabs(body, "CMSS17", (85.9, 87.45), (122.18, 0.97), (181.82, 183.38),
                   [(110.67, [("Method", 34.32, 97.08), ("Time", 109.04, 150.86), ("Error", 162.8, 203.41)]),
                    (145.88, [("A", 34.32, 47.22), ("1.2", 126.15, 150.96), ("0.3", 178.71, 203.53)]),
                    (170.79, [("B", 34.32, 47.24), ("2.4", 126.15, 150.96), ("0.1", 178.71, 203.53)])])
    found = tables(classify_page(raw, body))
    assert len(found) == 1  # (it was one picture)
    assert [round(r["weight"], 2) for r in found[0]["rules"]] == [1.55, 0.97, 1.56]


def test_an_11pt_decks_thick_toprule_is_its_tables_rule():
    body = 10.909
    raw = booktabs(body, "CMSS10", (92.9, 94.49), (113.4, 0.55), (145.87, 147.46),
                   [(107.13, [("Method", 34.32, 69.67), ("Time", 81.63, 105.15), ("Error", 117.1, 139.92)]),
                    (126.31, [("A", 34.32, 41.59), ("1.2", 91.24, 105.17), ("0.3", 126.04, 139.97)]),
                    (139.86, [("B", 34.32, 41.59), ("2.4", 91.24, 105.17), ("0.1", 126.04, 139.97)])])
    found = tables(classify_page(raw, body))
    assert len(found) == 1
    # (only the \midrule was the table's: the 1.59 pt \toprule and \bottomrule stayed baked under it)
    assert [round(r["weight"], 2) for r in found[0]["rules"]] == [1.59, 0.55, 1.59]


def test_a_theme_strip_is_no_rule_at_a_normal_size():
    # Frankfurt's and Szeged's headline strips: 2.65 to 2.99 pt at a 10.9 pt body; a [20pt]
    # deck's are as thick to its body.
    assert rule_limit(10.909) < 2.65
    assert rule_limit(7.97) == 1.5  # (an 8 pt deck keeps the 1.5 pt it had)
    assert 1.56 < rule_limit(20.663) < 20.663 / 10.909 * 2.65
