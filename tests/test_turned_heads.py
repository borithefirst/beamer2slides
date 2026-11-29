"""Column heads turned to fit many columns (\\rotatebox{90}{Accuracy}, \\rotatebox{60}): the table
stays native, its head cells empty under them (`classify_tables.column_head`). Refused for one
turned span, the whole table was one picture, its body's cells too (the hunt's odd-1, rot1.pdf: 59
of 248 characters native). The geometry is rot1.pdf's, as extract read it."""

from beamer2slides.ir import Element, ImageElement

from .test_tables_hunt import BLACK, Page, cell_texts, tables, texts

FONT, SIZE = "CMSS10", 10.91
UP = [0.0, -1.0]       # \rotatebox{90}: reading upwards
SLOPE = [0.5, -0.866]  # \rotatebox{60}

Box = tuple[float, float, float, float]


def span(page: Page, text: str, bbox: Box, origin: tuple[float, float], direction: list[float]) -> None:
    page.spans.append({"id": f"p0s{len(page.spans)}", "text": text, "font": FONT, "size": SIZE, "color": BLACK,
                       "alpha": 255, "origin": [origin[0], origin[1]], "bbox": list(bbox), "dir": direction,
                       "smallcaps": False})


def level(page: Page, text: str, x0: float, baseline: float, x1: float) -> None:
    span(page, text, (x0, baseline - 8.53, x1, baseline + 2.38), (x0, baseline), [1.0, -0.0])


def body(page: Page, xs: list[float], first: float) -> None:
    """Baseline 0.71 0.65 0.68 / Ours 0.84 0.80 0.82, one row per 13.54 pt from `first`."""
    for i, (name, values) in enumerate((("Baseline", ("0.71", "0.65", "0.68")), ("Ours", ("0.84", "0.80", "0.82")))):
        y = first + 13.54 * i
        level(page, name, xs[0], y, xs[0] + 4.6 * len(name))
        for x, v in zip(xs[1:], values):
            level(page, v, x, y, x + 19.38)


def booktabs(page: Page, x0: float, x1: float, ys: tuple[float, float, float]) -> None:
    for y, width in zip(ys, (0.87, 0.55, 0.87)):
        page.hline(x0, x1, y, width)


def upright_heads() -> Page:
    """rot1.pdf frame 1: booktabs, 'Method' and three heads turned 90 degrees standing on its baseline."""
    page = Page()
    booktabs(page, 109.79, 253.04, (87.93, 139.25, 172.15))
    level(page, "Method", 115.8, 133.0, 151.1)
    span(page, "Accuracy", (168.87, 91.56, 179.78, 132.97), (177.39, 132.97), UP)
    span(page, "Recall", (201.28, 105.82, 212.19, 132.97), (209.8, 132.97), UP)
    span(page, "F1", (232.63, 121.3, 243.54, 132.97), (241.15, 132.97), UP)
    span(page, "score", (232.63, 94.93, 243.54, 117.7), (241.15, 117.7), UP)
    body(page, [115.8, 164.9, 196.3, 227.6], 152.16)
    return page


def images(els: list[Element]) -> list[ImageElement]:
    out: list[ImageElement] = []
    for e in els:
        if e["kind"] == "image":
            out.append(e)
    return out


def test_a_table_with_heads_turned_up_is_native_its_heads_turned_text_boxes():
    els = upright_heads().elements()
    (t,) = tables(els)
    assert not images(els)
    assert cell_texts(t) == [["Method", "", "", ""], ["Baseline", "0.71", "0.65", "0.68"], ["Ours", "0.84", "0.80", "0.82"]]
    turned = {"".join(r["text"] for p in e["paragraphs"] for r in p["runs"]): e for e in texts(els) if e.get("rotation")}
    assert set(turned) == {"Accuracy", "Recall", "F1 score"}
    assert all(e.get("rotation") == -90 for e in turned.values())
    assert not set(t["spans"]) & {s for e in turned.values() for s in e["spans"]}
    # (the head row keeps the PDF's height: its rows end on the rules, the head's from the top rule)
    assert [r["y"] for r in t["rules"]][:2] == [87.93, 139.25]


def test_sloped_heads_are_pictures_over_their_empty_cells_under_the_top_rule():
    """rot1.pdf frame 3: \\rotatebox{60}, one span per glyph ('F1 score' read 'F', '1s', ...)."""
    page = Page()
    booktabs(page, 101.45, 261.39, (88.63, 138.19, 171.09))
    level(page, "Method", 107.43, 131.91, 142.77)
    glyphs: list[tuple[str, Box, tuple[float, float]]] = [
        ("A", (155.8, 114.09, 173.08, 133.1), (163.18, 131.91)), ("c", (159.43, 109.9, 175.5, 126.81), (166.82, 125.62)),
        ("c", (161.86, 105.7, 177.92, 122.62), (169.24, 121.42)), ("u", (164.28, 100.83, 180.73, 118.42), (171.66, 117.23)),
        ("r", (167.09, 97.6, 182.59, 113.55), (174.48, 112.35)), ("a", (168.95, 93.07, 185.21, 110.32), (176.34, 109.13)),
        ("c", (171.57, 88.87, 187.63, 105.79), (178.95, 104.6)), ("y", (173.99, 84.51, 190.15, 101.59), (181.38, 100.4)),
        ("R", (196.88, 114.29, 214.04, 133.1), (204.26, 131.91)), ("e", (200.4, 110.09, 216.46, 127.01), (207.78, 125.82)),
        ("c", (202.82, 105.9, 218.88, 122.81), (210.2, 121.62)), ("a", (205.24, 101.36, 221.5, 118.62), (212.63, 117.43)),
        ("l", (207.86, 99.12, 222.8, 114.08), (215.24, 112.89)), ("l", (209.16, 96.87, 224.1, 111.84), (216.54, 110.64)),
        ("F", (228.99, 115.01, 245.74, 133.1), (236.38, 131.91)), ("1s", (232.1, 103.52, 252.37, 127.73), (239.48, 126.53)),
        ("c", (238.73, 99.32, 254.79, 116.24), (246.11, 115.05)), ("o", (241.15, 94.6, 257.52, 112.04), (248.54, 110.85)),
        ("r", (243.73, 91.63, 259.23, 107.57), (251.12, 106.38)), ("e", (245.59, 87.44, 261.66, 104.35), (252.98, 103.16)),
    ]
    for text, bbox, origin in glyphs:
        span(page, text, bbox, origin, SLOPE)
    body(page, [107.43, 161.44, 198.03, 232.85], 151.1)
    els = page.elements()
    (t,) = tables(els)
    assert cell_texts(t)[0] == ["Method", "", "", ""]
    heads = sorted(images(els), key=lambda e: e["bbox"][0])
    assert [e.get("alt") for e in heads] == ["Accuracy", "Recall", "F1score"]
    assert all(e["role"] == "icon" for e in heads)
    # every glyph in one of them, each picture under the top rule (its font boxes reach 4 pt over)
    assert sorted(s for e in heads for s in e["spans"]) == sorted(s["id"] for s in page.spans if s["dir"] == SLOPE)
    assert all(e["bbox"][1] > 88.63 + 0.43 for e in heads)


def test_a_turned_label_in_a_column_of_its_own_keeps_the_table_a_picture():
    """A \\multirow{2}{*}{\\rotatebox{90}{Group}} label left of the rows: over no column's words,
    its column would be absorbed by the next and its words set over it."""
    page = upright_heads()
    span(page, "Group", (100.0, 143.0, 110.9, 168.0), (108.5, 168.0), UP)
    page.hline(98.0, 253.04, 87.93, 0.87)  # (the rules reach over it)
    page.hline(98.0, 253.04, 172.15, 0.87)
    assert not tables(page.elements())


def test_a_sideways_table_is_no_table():
    """A whole tabular turned (\\rotatebox{90}{\\begin{tabular}...}): every word turned, its rules
    upright on the page - nothing to read as cells."""
    page = Page()
    for x in (100.0, 140.0, 200.0):
        page.vline(x, 60.0, 200.0, 0.6)
    for k, (word, length) in enumerate((("Method", 35.0), ("Accuracy", 41.0), ("Recall", 27.0))):
        for j, x in enumerate((112.0, 128.0)):
            y1 = 190.0 - 50.0 * k
            text = word if j == 0 else f"0.{70 + k}"
            span(page, text, (x - 8.5, y1 - length, x + 2.4, y1), (x, y1), UP)
    assert not tables(page.elements())


def test_a_turned_picture_in_a_cell_keeps_the_table_a_picture():
    """A \\rotatebox{90}{\\includegraphics} beside turned heads: a picture in a cell, not a head."""
    page = upright_heads()
    page.images.append({"id": "p0i0", "bbox": [118.0, 92.0, 140.0, 120.0], "px": [40, 50]})
    assert not tables(page.elements())
