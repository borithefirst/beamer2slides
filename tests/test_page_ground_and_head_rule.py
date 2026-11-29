"""Two ways ordinary words were baked into a background or a picture, on pages with the geometry
of pdflatex reproducers (beamer, 11pt, 4:3: 362.83 x 272.13 pt):

- a page-sized picture under every frame (`\\usebackgroundtemplate{\\includegraphics...}`, or a
  shaded background canvas, which extract reports as an image) was theme decoration holding
  every line: each one under 0.78 of the body size (\\scriptsize, a title page's \\institute)
  was theme text left in the background (`analyse_graphics`' images; `on_edge_artwork`);
- a tabular whose only rule is the \\hline under its head row: no second rule of its extent, so
  no table's (`table_rules`), the rule a graphic and the table one picture (`head_rule`)."""

from beamer2slides import ir
from beamer2slides.classify import Rect, classify_page
from beamer2slides.classify_graphics import head_rule
from beamer2slides.raw_types import RawDrawing, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, float, float, float, float]
"""(text, x0, x1, top, baseline)."""


def spans(words: list[Word], size: float, first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": "CMSS10", "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, top, base) in enumerate(words)]


def image(k: int, box: list[float]) -> RawImage:
    return {"id": f"p0i{k}", "bbox": box, "px": [box[2] - box[0], box[3] - box[1]]}


def rule(k: int, x0: float, x1: float, y: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def page(words: list[RawSpan], images: list[RawImage], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": images, "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return [" ".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


# r_bgsmall.pdf page 3: "Method", two items, then {\scriptsize Source: internal measurements, 2026.}
FRAME = spans([("Method", 8.5, 53.79, 9.84, 21.06)], 14.346, 0) + \
    spans([("We", 44.7, 59.9, 106.69, 114.59), ("profile", 63.5, 96.3, 106.69, 114.59), ("every", 99.9, 125.4, 106.69, 114.59),
           ("job", 129.0, 144.1, 106.69, 114.59), ("once.", 147.7, 168.58, 106.69, 114.59),
           ("We", 44.7, 59.9, 126.86, 134.77), ("schedule", 63.5, 104.6, 126.86, 134.77), ("by", 108.2, 119.6, 126.86, 134.77),
           ("deadline.", 123.2, 165.1, 126.86, 134.77)], BODY, 1) + \
    spans([("Source:", 28.35, 54.41, 141.61, 147.71), ("internal", 58.17, 84.7, 141.61, 147.71),
           ("measurements,", 87.52, 139.82, 141.61, 147.71), ("2026.", 142.65, 161.92, 141.61, 147.71)], 7.97, 10)


def test_small_words_on_a_page_sized_background_picture_stay_text():
    slide = classify_page(page(FRAME, [image(0, [0.0, 0.0, W, H])], []), BODY)
    assert slide["left_in_background"] == []  # was reason "theme": on edge artwork, under 0.78 x body
    assert "Source: internal measurements, 2026." in texts(slide)


def test_small_words_on_a_sidebar_picture_are_still_theme():
    # A theme's sidebar as a picture down the left edge, its navigation in \tiny on it: theme.
    nav = spans([("Introduction", 6.0, 48.0, 60.0, 65.5), ("Results", 6.0, 32.0, 72.0, 77.5)], 6.0, 14)
    body = [s for s in FRAME if s["size"] >= BODY - 0.01]
    for s in body:
        s["origin"][0] += 40
        s["bbox"][0] += 40
        s["bbox"][2] += 40
    slide = classify_page(page(body + nav, [image(0, [0.0, 0.0, 56.69, H])], []), BODY)
    held = {sid for b in slide["left_in_background"] if b["reason"] == "theme" for sid in b["spans"]}
    assert {"p0s14", "p0s15"} <= held


# v6_bg43.pdf (16:9, 453.54 x 255.12 pt): \usebackgroundtemplate{\includegraphics[height=
# \paperheight,keepaspectratio]{bg43.png}}, a 4:3 picture 340.19 pt wide, under "Results", one
# line of body and {\scriptsize Source: internal measurements, 2026.}
WIDE = (453.54, 255.12)
WIDE_FRAME = spans([("Results", 8.5, 50.1, 9.8, 21.1)], 14.346, 0) + \
    spans([("Latency", 28.4, 63.8, 86.2, 94.7), ("drops", 67.4, 92.0, 86.2, 94.7), ("by", 95.7, 106.0, 86.2, 94.7),
           ("30%", 109.6, 129.6, 86.2, 94.7), ("on", 133.3, 144.4, 86.2, 94.7), ("every", 148.0, 171.5, 86.2, 94.7),
           ("cluster", 175.1, 204.8, 86.2, 94.7), ("we", 208.5, 220.5, 86.2, 94.7),
           ("tried.", 224.1, 247.9, 86.2, 94.7)], BODY, 1) + \
    spans([("Source:", 28.4, 54.4, 156.3, 162.6), ("internal", 58.2, 84.7, 156.3, 162.6),
           ("measurements,", 87.5, 139.8, 156.3, 162.6), ("2026.", 142.7, 161.9, 156.3, 162.6)], 7.97, 10)


def wide_page(words: list[RawSpan], images: list[RawImage]) -> RawPage:
    return {"index": 0, "label": "1", "size": list(WIDE), "spans": words, "images": images, "drawings": [],
            "links": [], "frame_label": None}


def test_small_words_on_a_background_picture_short_of_the_page_stay_text():
    """A 4:3 background picture on a 16:9 page covers 75% of it (no page ground, PAGE_GROUND
    0.95) and touches three edges, or two centred (l1.pdf): a decoration, and the \\scriptsize
    source line on it was theme text baked into the background."""
    w, h = WIDE
    for box in ([0.0, -0.03, 340.19, h], [56.68, -0.03, 396.86, h]):
        slide = classify_page(wide_page(list(WIDE_FRAME), [image(0, box)]), BODY)
        assert slide["left_in_background"] == [], box
        assert "Source: internal measurements, 2026." in texts(slide)
    # a footer band picture across the bottom (1.5 cm), small words on it: theme as before
    note = spans([("Draft", 380.0, 400.0, 236.0, 242.0), ("v2", 403.0, 412.0, 236.0, 242.0)], 6.0, 14)
    slide = classify_page(wide_page(list(WIDE_FRAME) + note, [image(0, [0.0, h - 42.52, w, h])]), BODY)
    held = {sid for b in slide["left_in_background"] if b["reason"] == "theme" for sid in b["spans"]}
    assert {"p0s14", "p0s15"} <= held


# r_tab2.pdf page 2: \begin{tabular}{lrr} Method & Latency & Cost\\\hline Baseline & 17 ms & 1.0\\
# Ours & 12 ms & 0.8 \end{tabular}, centred
HEAD = [("Method", 122.84, 158.19, 106.07, 114.59), ("Latency", 172.02, 207.44, 106.07, 114.59),
        ("Cost", 219.4, 239.93, 106.07, 114.59)]
ROWS = [("Baseline", 122.84, 160.03, 120.02, 128.54), ("17", 180.05, 190.96, 120.02, 128.54),
        ("ms", 194.59, 207.43, 120.02, 128.54), ("1.0", 226.0, 239.93, 120.02, 128.54),
        ("Ours", 122.84, 144.4, 133.56, 142.09), ("12", 180.08, 190.99, 133.56, 142.09),
        ("ms", 194.62, 207.46, 133.56, 142.09), ("0.8", 226.03, 239.96, 133.56, 142.09)]
TITLE = [("Header", 8.5, 49.51, 9.84, 21.06), ("rule", 54.18, 79.59, 9.84, 21.06)]
HEAD_RULE = Rect(116.86, 118.86, 245.97, 118.86)


def test_a_tabular_ruled_only_under_its_head_row_is_a_native_table():
    words = spans(TITLE, 14.346, 0) + spans(HEAD + ROWS, BODY, 2)
    slide = classify_page(page(words, [], [rule(0, HEAD_RULE.x0, HEAD_RULE.x1, HEAD_RULE.y0)]), BODY)
    tables = [e for e in slide["elements"] if e["kind"] == "table"]
    assert len(tables) == 1 and not any(e["kind"] == "image" for e in slide["elements"])  # was one picture
    assert tables[0]["row_baselines"] == [114.59, 128.54, 142.09]
    assert [r["row"] for r in tables[0]["rules"]] == [1]
    assert len(tables[0]["columns"]) == 3


def test_a_head_rule_needs_rows_of_cells_on_both_sides():
    head, rows = spans(HEAD, BODY, 0), spans(ROWS, BODY, 3)
    assert head_rule(HEAD_RULE, head + rows)
    assert not head_rule(HEAD_RULE, head + rows[:4])  # one row under it
    # A rule under a title: one cell above it.
    title = spans([("Measured", 122.84, 239.93, 106.07, 114.59)], BODY, 0)
    assert not head_rule(HEAD_RULE, title + rows)
    # A \footnoterule over footnotes, or a separator between paragraphs: prose on both sides.
    prose = [("Latency", 122.84, 158.19, 106.07, 114.59), ("drops", 161.8, 186.0, 106.07, 114.59),
             ("by", 189.6, 200.0, 106.07, 114.59), ("30%", 203.6, 222.0, 106.07, 114.59),
             ("Median", 122.84, 155.0, 120.02, 128.54), ("over", 158.6, 178.0, 120.02, 128.54),
             ("all", 181.6, 192.0, 120.02, 128.54), ("runs.", 195.6, 218.0, 120.02, 128.54),
             ("Second", 122.84, 155.0, 133.56, 142.09), ("note", 158.6, 178.0, 133.56, 142.09)]
    assert not head_rule(HEAD_RULE, spans(prose, BODY, 0))
    # The rows' words reach past the rule: it underlines part of a wider layout.
    wide = spans([("Cost", 219.4, 239.93, 106.07, 114.59), ("Total", 240.5, 262.0, 106.07, 114.59)], BODY, 20)
    assert not head_rule(HEAD_RULE, head[:2] + wide + rows)
    # Rows far below the rule (a \bigskip away) are no table's rows.
    far = [w for w in rows]
    for s in far:
        s["origin"][1] += 30
    assert not head_rule(HEAD_RULE, head + far)


def test_a_lone_rule_under_a_title_stays_out_of_tables():
    words = spans([("Results", 122.84, 239.93, 106.07, 114.59)], BODY, 0) + spans(ROWS[:1] + ROWS[4:5], BODY, 1)
    slide = classify_page(page(words, [], [rule(0, HEAD_RULE.x0, HEAD_RULE.x1, HEAD_RULE.y0)]), BODY)
    assert not any(e["kind"] == "table" for e in slide["elements"])
