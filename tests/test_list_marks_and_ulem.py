"""Lists whose words went into the background or into a formula picture, on pages taken from
pdflatex PDFs (the geometry of the reproducers of a lists hunt, trimmed to what matters):

- a short heading ("Steps", "Summary:") just over an enumerate whose numbers are drawn on squares
  (Berlin) or circles ([circle]): the drawn mark was a figure region, the heading its label
  (`assign_reasons`, `drawn_mark`);
- ulem's \\uuline: two rows of \\leaders pieces 2.17 pt long every 1.52 pt, each 0.65 pt into the
  one before, were never chained, and ~100 tiny rules made the item a formula
  (`text_decorations`);
- ulem's \\dashuline: dashes 3.25 pt every 6.07 pt, 2.82 pt apart, stayed stray ink
  (`dash_gap`, `dashes_on`); its first dash may start up to a pitch after its words;
- OT1's `\\_` in ulem's words (\\uline{a\\_b c}, \\sout{old\\_name}): the item was one formula
  picture until `underscores` ran before `text_decorations`.
And what must stay as it was: a dashed rule under a table row's cells, or under a cell's one word
padded by \\tabcolsep, is no underline of the words above it."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float]
"""(text, font, x0, x1, top, baseline)."""


def spans(words: list[Word], size: float, first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": font, "size": size,
             "color": "#ffffff" if font == "CMSS8" else "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, x0, x1, top, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], fill: str | None, width: float | None,
            corners: dict[str, float]) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill,
            "stroke": None if kind == "f" else "#000000", "width": width, "fill_opacity": 1.0,
            "stroke_opacity": 1.0, "soft_mask": False, "corners": corners, "path": path}


def square(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return drawing(k, "f", [("re", [[x0, y0], [x1, y1]])], "#3333b3", None, {})


def circle(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    """Four Bézier quarters round the box."""
    cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
    q = 0.5523 * r
    path: list[PathItem] = [("c", [[x1, cy], [x1, cy + q], [cx + q, y1], [cx, y1]]),
                            ("c", [[cx, y1], [cx - q, y1], [x0, cy + q], [x0, cy]]),
                            ("c", [[x0, cy], [x0, cy - q], [cx - q, y0], [cx, y0]]),
                            ("c", [[cx, y0], [cx + q, y0], [x1, cy - q], [x1, cy]])]
    return drawing(k, "f", path, "#3333b3", None, {"tr": r, "tl": r, "bl": r, "br": r})


def rule(k: int, x0: float, x1: float, y: float) -> RawDrawing:
    return drawing(k, "s", [("l", [[x0, y], [x1, y]])], None, 0.4, {})


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def underlined(slide: ir.Slide) -> list[str]:
    return [r["text"].strip() for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"] for r in p["runs"] if r.get("underline")]


def items(top: float) -> list[Word]:
    """Berlin's enumerate: '1' and '2' on squares, then the item words; the first item's
    baseline `top`."""
    second = top + 16.54
    return [("1", "CMSS8", 38.61, 42.84, top - 6.23, top), ("Collect", "CMSS10", 50.17, 81.4, top - 8.53, top),
            ("the", "CMSS10", 85.03, 99.44, top - 8.53, top), ("data", "CMSS10", 103.09, 123.13, top - 8.53, top),
            ("2", "CMSS8", 38.61, 42.84, second - 6.23, second), ("Fit", "CMSS10", 50.17, 62.91, second - 8.53, second),
            ("the", "CMSS10", 66.54, 80.95, second - 8.53, second), ("model", "CMSS10", 84.59, 112.09, second - 8.53, second)]


def numbers_of(words: list[RawSpan]) -> list[RawSpan]:
    for s in words:
        if s["font"] == "CMSS8":
            s["size"] = 7.97
    return words


def test_a_heading_over_a_list_numbered_on_squares_stays_text():
    # Berlin: \textbf{Steps} then an enumerate; "Steps" ends 6.9 pt over the first square, under
    # 0.8 em: it went into the background as the square's figure label
    words = numbers_of(spans([("Steps", "CMSSBX10", 28.35, 55.71, 103.23, 111.75)] + items(128.29), BODY, 0))
    slide = classify_page(page(words, [square(19, 36.74, 121.74, 44.71, 129.71),
                                       square(20, 36.74, 138.28, 44.71, 146.25)]), BODY)
    assert slide["left_in_background"] == []
    assert "Steps" in texts(slide)


def test_a_heading_over_a_list_numbered_on_circles_stays_text():
    # \setbeamertemplate{enumerate items}[circle]: "Summary:" 7.2 pt over the first circle
    words = items(141.52)
    for i, w in enumerate(words):
        if w[1] == "CMSS8":
            words[i] = (w[0], w[1], 39.05, 43.28, w[4], w[5])
    raw = numbers_of(spans([("Summary:", "CMSS10", 28.35, 74.06, 116.46, 124.98)] + words, BODY, 0))
    slide = classify_page(page(raw, [circle(19, 36.92, 134.61, 45.42, 143.11),
                                     circle(20, 36.92, 151.15, 45.42, 159.65)]), BODY)
    assert slide["left_in_background"] == []
    assert "Summary:" in texts(slide)


DOUBLE: list[Word] = [("Double:", "SFSS1095", 32.73, 67.44, 124.16, 132.78),
                      ("double", "SFSS1095", 72.3, 101.77, 124.16, 132.78),
                      ("underline", "SFSS1095", 105.42, 146.09, 124.16, 132.78),
                      ("then", "SFSS1095", 149.7, 169.54, 124.16, 132.78),
                      ("plain.", "SFSS1095", 173.16, 197.59, 124.16, 132.78)]


def test_a_double_underline_is_an_underline_not_a_formula():
    # \uuline{double underline}: 50 pieces 2.17 pt long every 1.517 pt on each of two rows
    pieces = [rule(row * 50 + i, 71.86 + 1.517 * i, 71.86 + 1.517 * i + 2.17, y)
              for row, y in enumerate([134.32, 135.71]) for i in range(50)]
    slide = classify_page(page(spans(DOUBLE, BODY, 0), pieces), BODY)
    assert not [e for e in slide["elements"] if e["kind"] == "image"]  # one formula picture of the item
    assert texts(slide) == ["Double: double underline then plain."]
    assert underlined(slide) == ["double underline"]


DASHED: list[Word] = [("and", "SFSS1095", 94.39, 110.71, 140.7, 149.32),
                      ("dashed", "SFSS1095", 114.36, 145.2, 140.7, 149.32),
                      ("words", "SFSS1095", 148.85, 174.43, 140.7, 149.32),
                      ("here.", "SFSS1095", 178.04, 200.5, 140.7, 149.32)]


def test_dashed_underline_is_an_underline():
    # \dashuline{dashed words}: ten dashes 3.25 pt long every 6.07 pt; the last ends 3.5 pt before
    # "words" does (the next would not fit)
    dashes = [rule(i, 113.05 + 6.07 * i, 116.3 + 6.07 * i, 152.65) for i in range(10)]
    slide = classify_page(page(spans(DASHED, BODY, 0), dashes), BODY)
    assert underlined(slide) == ["dashed words"]
    assert slide["left_in_background"] == []


def test_a_dashed_rule_under_a_table_row_underlines_nothing():
    # arydshln's \hdashline under a row of three cells: 4 pt dashes 4 pt apart from the table's
    # left edge to its right, 3.5 pt under the baseline; the cells' words are far apart
    row: list[Word] = [("Alpha", "CMSS10", 34.35, 62.0, 110.0, 118.5), ("12.5", "CMSS10", 110.0, 130.0, 110.0, 118.5),
                       ("Gamma", "CMSS10", 180.0, 214.0, 110.0, 118.5)]
    dashes = [rule(i, 28.35 + 8 * i, 32.35 + 8 * i, 122.0) for i in range(24)]
    slide = classify_page(page(spans(row, BODY, 0), dashes), BODY)
    assert underlined(slide) == []


def test_a_dashed_rule_under_one_word_with_cell_padding_underlines_nothing():
    # one cell, its word 6 pt (\tabcolsep) in from each end of the dashed rule under it
    row: list[Word] = [("Throughput", "CMSS10", 34.35, 88.0, 110.0, 118.5)]
    dashes = [rule(i, 28.35 + 8 * i, 32.35 + 8 * i, 122.0) for i in range(9)]
    slide = classify_page(page(spans(row, BODY, 0), dashes), BODY)
    assert underlined(slide) == []


def struck(slide: ir.Slide) -> list[str]:
    return [r["text"].strip() for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"] for r in p["runs"] if r.get("strike")]


def test_a_dashed_underline_over_an_underscore_starting_after_its_word_is_an_underline():
    # \dashuline{my\_var}: the dashes are leaders aligned to the enclosing box, the first 4.26 pt
    # after "my" starts; OT1's "_" is a 0.3 em rule 0.2 pt over the baseline. The item was one
    # formula picture of the dashes and the rule
    words: list[Word] = [("Rename", "CMSS10", 50.16, 86.42, 94.67, 103.2), ("my", "CMSS10", 90.09, 103.78, 94.67, 103.2),
                         ("var", "CMSS10", 107.71, 121.39, 94.67, 103.2), ("before", "CMSS10", 125.04, 152.84, 94.67, 103.2)]
    dashes = [rule(i, 94.35 + 6.11 * i, 97.62 + 6.11 * i, 106.52) for i in range(5)]
    slide = classify_page(page(spans(words, BODY, 0), dashes + [rule(5, 104.44, 107.71, 103.0)]), BODY)
    assert texts(slide) == ["Rename my_var before"]
    assert underlined(slide) == ["my_var"]
    assert not [e for e in slide["elements"] if e["kind"] == "image"]
    assert slide["left_in_background"] == []


def test_a_short_word_before_a_dashed_underline_is_not_underlined():
    # the guard: "I \dashuline{dashed words}", the dashes as in test_dashed_underline_is_an_underline;
    # "I" starts within a dash and its gap of the first dash, but ends a word space before it
    words: list[Word] = [("I", "SFSS1095", 108.12, 110.72, 140.7, 149.32), ("dashed", "SFSS1095", 114.36, 145.2, 140.7, 149.32),
                         ("words", "SFSS1095", 148.85, 174.43, 140.7, 149.32)]
    dashes = [rule(i, 113.05 + 6.07 * i, 116.3 + 6.07 * i, 152.65) for i in range(10)]
    slide = classify_page(page(spans(words, BODY, 0), dashes), BODY)
    assert underlined(slide) == ["dashed words"]


def test_underscores_in_underlined_and_struck_words_are_characters():
    # \uline{a\_b c} and \sout{old\_name}: without its "_" the words covered 79.9% of their
    # underline (pieces 76.47-100.24), and the item was one formula picture
    words: list[Word] = [("Keep", "CMSS10", 50.16, 73.05, 127.75, 136.27), ("a", "CMSS10", 76.71, 81.95, 127.75, 136.27),
                         ("b", "CMSS10", 85.88, 91.51, 127.75, 136.27), ("c", "CMSS10", 95.15, 100.0, 127.75, 136.27),
                         ("and", "CMSS10", 103.63, 120.12, 127.75, 136.27), ("old", "CMSS10", 123.79, 137.47, 127.75, 136.27),
                         ("name", "CMSS10", 141.41, 165.78, 127.75, 136.27), ("apart", "CMSS10", 169.42, 192.87, 127.75, 136.27)]
    rules = [rule(0, 76.47, 91.76, 139.2), rule(1, 82.61, 85.88, 136.07), rule(2, 91.28, 95.39, 139.2),
             rule(3, 94.91, 100.24, 139.2), rule(4, 123.55, 166.05, 133.41), rule(5, 138.14, 141.41, 136.07)]
    slide = classify_page(page(spans(words, BODY, 0), rules), BODY)
    assert texts(slide) == ["Keep a_b c and old_name apart"]
    assert underlined(slide) == ["a_b c"]
    assert struck(slide) == ["old_name"]
    assert not [e for e in slide["elements"] if e["kind"] == "image"]


def test_an_underline_piece_under_the_space_after_a_word_is_no_underscore():
    # the guard: \uline{ab cd} with \setlength\ULdepth{1pt}: its piece under the space after
    # "ab" is as long as an underscore, starts at the word's end and lies 1.2 pt, 0.11 em, under
    # the baseline, where an underscore's rule stands on it (underscores runs first now)
    words: list[Word] = [("Keep", "CMSS10", 50.16, 73.05, 127.75, 136.27), ("ab", "CMSS10", 76.71, 87.7, 127.75, 136.27),
                         ("cd", "CMSS10", 91.34, 101.7, 127.75, 136.27), ("apart", "CMSS10", 105.3, 128.7, 127.75, 136.27)]
    pieces = [rule(0, 76.47, 87.7, 137.47), rule(1, 87.7, 91.34, 137.47), rule(2, 91.34, 101.94, 137.47)]
    slide = classify_page(page(spans(words, BODY, 0), pieces), BODY)
    assert texts(slide) == ["Keep ab cd apart"]
    assert underlined(slide) == ["ab cd"]

