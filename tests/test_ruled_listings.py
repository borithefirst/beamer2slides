"""Code between two rules, monospaced tables between rules, and a table holding an icon with no
Unicode, on pages taken from pdflatex PDFs (beamer 11 pt, 362.83 x 272.13 pt; the review's
reproducers r4c_comment, r_status and a \\ttfamily tabular, trimmed to what matters):

- fancyvrb's frame=lines and listings' frame=tb draw a rule above and below the code. Aligned
  comments two spaces or more apart made it cells: the rules were a table's
  (`table_hairlines`) and the listing a table cut at every word gap, or a picture. It is a
  listing's frame now (`GraphicsMixin.lines_frames`, `framed_listing`): rule shapes and a code
  box keeping its spaces.
- A \\ttfamily tabular between rules stays a table: its cells start \\tabcolsep inside the
  rules, and a monospaced cell's words, one column (0.525 em) apart, are one cell
  (`word_space`): read as half an em apart, "git" and "log" were cells and the table a picture.
- fontawesome5's \\faTimes reads U+FFFD: one such glyph made the whole status table a picture.
  It is a picture over its empty cell now; a math font's U+FFFD still refuses the table."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
Word = tuple[str, str, float, float, float, float, float, float]
"""(text, font, size, x0, x1, top, bottom, baseline)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, bottom], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, bottom, base) in enumerate(words)]


def rule(k: int, x0: float, x1: float, y: float, width: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def page(words: list[Word], drawings: list[RawDrawing]) -> ir.Slide:
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": [],
                    "drawings": drawings, "links": [], "frame_label": None}
    return classify_page(raw, 10.909)


def kinds(slide: ir.Slide) -> list[str]:
    return sorted(f"{e['kind']}/{e.get('role')}" for e in slide["elements"])


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def cells(slide: ir.Slide) -> list[list[str]]:
    table = next(e for e in slide["elements"] if e["kind"] == "table")
    return [["".join(r["text"] for r in cell) for cell in row] for row in table["cells"]]


def code(x: list[float], comment: str) -> list[Word]:
    """r4c_comment's two lines `x = load(path)     # read` / `y = clean(x)       # tidy`, their
    tokens starting at x (the left edges of x, =, load(, # and read)."""
    rows = [(["x", "=", "load(path)", "#", "read"], 120.25, 128.25), (["y", "=", "clean(x)", "#", "tidy"], 133.8, 141.8)]
    return [(t, comment if k >= 3 else "CMTT10", 10.909, x0, x0 + 5.727 * len(t), top, top + 10.91, base)
            for words, top, base in rows for k, (t, x0) in enumerate(zip(words, x))]


def test_code_between_fancyvrb_frame_lines_is_a_code_box_on_two_rule_shapes():
    slide = page(code([28.35, 39.8, 51.26, 137.16, 148.62], "CMTT10"),
                 [rule(16, 28.35, 334.49, 117.49, 0.4), rule(17, 28.35, 334.49, 147.41, 0.4)])
    assert kinds(slide) == ["shape/rule", "shape/rule", "text/body"]  # was a table: x | = | load(path) | # | read
    assert texts(slide) == ["x = load(path)     # read", "y = clean(x)       # tidy"]
    assert slide["left_in_background"] == []


def test_code_between_listings_frame_tb_on_fixed_columns_is_a_code_box():
    # columns=fixed: each glyph centred in a 0.63 em column, the code 0.57 pt right of the rules
    slide = page(code([28.92, 42.66, 56.76, 159.5, 173.6], "CMITT10"),
                 [rule(16, 28.35, 334.49, 109.37, 0.4), rule(17, 28.35, 334.49, 142.85, 0.4)])
    assert kinds(slide) == ["shape/rule", "shape/rule", "text/body"]
    assert texts(slide)[0].startswith("x = load(path)") and texts(slide)[0].endswith("# read")


def test_code_between_rules_in_a_narrow_column_is_a_code_box():
    # rules under half the page wide: a table's group in `analyse_graphics`, never theme hairlines
    words: list[Word] = [(t, "CMTT10", 9.963, x0, x1, top, top + 9.96, base)
                         for row, top, base in ((["x", "=", "load(p)", "#", "read"], 122.11, 129.42),
                                                (["y", "=", "clean(x)", "#", "tidy"], 134.06, 141.37))
                         for t, x0, x1 in zip(row, [29.1, 39.56, 50.02, 97.1, 107.56],
                                              [34.33, 44.79, 50.02 + 5.23 * len(row[2]), 102.33, 128.48])]
    words += [(t, "CMSS10", 10.909, x0, x1, 114.26, 125.16, 122.78)
              for t, x0, x1 in (("Some", 195.97, 220.98), ("words", 224.62, 250.45), ("here.", 254.08, 276.13))]
    slide = page(words, [rule(16, 29.1, 166.87, 119.31, 0.4), rule(17, 29.1, 166.87, 146.77, 0.4)])
    assert "table/table" not in kinds(slide) and "image/figure" not in kinds(slide)
    assert texts(slide)[:2] == ["x = load(p)  # read", "y = clean(x) # tidy"] or \
        texts(slide)[1:] == ["x = load(p)  # read", "y = clean(x) # tidy"]


GIT: list[tuple[list[str], list[float]]] = [
    (["git", "log", "--oneline", "one", "line", "per", "commit"], [60.65, 83.55, 118.42, 193.38, 216.29, 244.92, 267.83]),
    (["git", "diff", "--stat", "changed", "files", "only"], [60.65, 83.55, 118.42, 193.38, 239.19, 273.56]),
    (["git", "show", "--name-only", "names", "of", "the", "files"], [60.65, 83.55, 118.42, 193.38, 227.74, 244.92, 267.83]),
]


def tt_rows(tops: list[float]) -> list[Word]:
    return [(t, "CMTT10", 10.909, x0, x0 + 5.727 * len(t), top, top + 10.91, top + 8.0)
            for (row, xs), top in zip(GIT, tops) for t, x0 in zip(row, xs)]


def test_a_ttfamily_booktabs_table_stays_a_table_its_cells_whole():
    head: list[Word] = [(t, "CMTT10", 10.909, x0, x0 + 5.727 * len(t), 100.37, 111.28, 108.37)
                        for t, x0 in (("command", 60.65), ("flag", 118.42), ("what", 193.38), ("it", 222.01),
                                      ("does", 239.19), ("here", 267.83))]
    slide = page(head + tt_rows([119.55, 133.1, 146.65]),
                 [rule(16, 54.67, 308.17, 95.3, 0.87), rule(17, 54.67, 308.17, 114.65, 0.55),
                  rule(18, 54.67, 308.17, 161.09, 0.87)])
    assert kinds(slide) == ["table/table"]  # was a picture: "git" and "log" two cells
    assert cells(slide) == [["command", "flag", "what it does here"], ["git log", "--oneline", "one line per commit"],
                            ["git diff", "--stat", "changed files only"], ["git show", "--name-only", "names of the files"]]


def test_a_ttfamily_table_between_two_rules_alone_is_no_listing():
    # \hline above and below, no head rule: the rules of a listing but for \tabcolsep
    slide = page(tt_rows([106.83, 120.38, 133.93]), [rule(16, 54.67, 308.17, 105.15, 0.4), rule(17, 54.67, 308.17, 146.19, 0.4)])
    assert kinds(slide) == ["table/table"]
    assert cells(slide)[0] == ["git log", "--oneline", "one line per commit"]


def status(times_font: str) -> list[Word]:
    return [("Milestone", "CMSS10", 10.909, 104.28, 147.91, 99.84, 110.75, 108.37),
            ("Owner", "CMSS10", 10.909, 187.87, 217.54, 99.84, 110.75, 108.37),
            ("Status", "CMSS10", 10.909, 229.49, 258.46, 99.84, 110.75, 108.37),
            ("Schema", "CMSS10", 10.909, 104.28, 139.55, 119.03, 129.94, 127.55),
            ("alice", "CMSS10", 10.909, 187.87, 207.98, 119.03, 129.94, 127.55),
            ("✓", "FontAwesome5Free-Solid", 10.909, 238.6, 249.51, 118.01, 128.92, 127.55),
            ("Dual-write", "CMSS10", 10.909, 104.28, 151.8, 132.58, 143.49, 141.1),
            ("path", "CMSS10", 10.909, 155.43, 175.87, 132.58, 143.49, 141.1),
            ("bob", "CMSS10", 10.909, 187.82, 204.84, 132.58, 143.49, 141.1),
            ("✓", "FontAwesome5Free-Solid", 10.909, 238.6, 249.51, 131.56, 142.47, 141.1),
            ("Backfill", "CMSS10", 10.909, 104.28, 137.99, 146.13, 157.04, 154.65),
            ("job", "CMSS10", 10.909, 141.62, 155.61, 146.13, 157.04, 154.65),
            ("carol", "CMSS10", 10.909, 187.83, 209.39, 146.13, 157.04, 154.65),
            ("�", times_font, 10.909, 240.31, 247.93, 145.11, 156.02, 154.65)]


BOOKTABS = [rule(16, 98.3, 264.53, 95.3, 0.87), rule(17, 98.3, 264.53, 114.65, 0.55), rule(18, 98.3, 264.53, 161.09, 0.87)]


def test_an_icon_with_no_unicode_in_a_table_is_a_picture_over_its_cell():
    slide = page(status("FontAwesome5Free-Solid"), BOOKTABS)
    assert kinds(slide) == ["image/icon", "table/table"]  # was one picture of the whole table
    assert cells(slide)[1:] == [["Schema", "alice", "✓"], ["Dual-write path", "bob", "✓"], ["Backfill job", "carol", ""]]
    icon = next(e for e in slide["elements"] if e["kind"] == "image")
    assert icon["spans"] == ["p0s13"] and 239 < (icon["bbox"][0] + icon["bbox"][2]) / 2 < 249
    assert [e["kind"] for e in slide["elements"]].index("image") > [e["kind"] for e in slide["elements"]].index("table")
    assert slide["left_in_background"] == []


def test_a_math_glyph_with_no_unicode_still_keeps_the_table_a_picture():
    slide = page(status("CMEX10"), BOOKTABS)
    assert "table/table" not in kinds(slide)


TIGHT: list[tuple[list[str], float]] = [
    (["option", "short", "meaning"], 114.14), (["--verbose", "-v", "print-more"], 133.33),
    (["--quiet", "-q", "print-less"], 146.88), (["--output", "-o", "write-file"], 160.43),
    (["--help", "-h", "show-help"], 173.98)]


def test_a_tight_ttfamily_tables_columns_stay_apart():
    """\\setlength{\\tabcolsep}{3pt}: a \\ttfamily booktabs table's columns stand 6.0 pt apart
    (0.55 em at 11 pt), under the 0.65 em two monospaced words of a cell may stand. The head's
    'short' and 'meaning' were one cell, the last column empty. 'meaning' starts 6.044 CMTT
    columns after 'short', off the font's grid: a column of its own."""
    words: list[Word] = [(t, "CMTT10", 10.909, x0, x0 + 5.727 * len(t), base - 8.0, base + 2.91, base)
                         for row, base in TIGHT for t, x0 in zip(row, [106.71, 164.24, 198.85])]
    slide = page(words, [rule(16, 103.72, 259.11, 101.07, 0.87), rule(17, 103.72, 259.11, 120.42, 0.55),
                         rule(18, 103.72, 259.11, 180.42, 0.87)])
    assert kinds(slide) == ["table/table"]
    assert cells(slide) == [row for row, _ in TIGHT]  # the head was ['option', 'short meaning', '']


# hunt talks2-1: algorithm + algpseudocode (numbered, \Comment) in beamer 11 pt, algpx.pdf, its
# rows 1, 2, 3, 6 and 10. The float's ruled style draws three rules of one extent (0.84 W): the
# gaps after the line numbers (2.0-5.0 em) and before the flush-right comments (12.4, 14.0 em)
# were cells, the rules a table's (`table_hairlines`), the table refused and the algorithm one
# picture: 12 of 191 characters native.
ALGPX: list[Word] = [
    ("Algorithm", "CMSSBX10", 10.909, 28.35, 77.6, 65.13, 76.04, 73.66),
    ("1", "CMSSBX10", 10.909, 81.6, 87.6, 65.13, 76.04, 73.66),
    ("Binary", "CMSS10", 10.909, 91.27, 120.44, 65.13, 76.04, 73.66),
    ("search", "CMSS10", 10.909, 124.07, 152.23, 65.13, 76.04, 73.66),
    ("1:", "CMSS9", 8.966, 34.27, 41.43, 81.34, 90.3, 88.34),
    ("function", "CMSSBX10", 10.909, 46.89, 87.43, 79.82, 90.73, 88.34),
    ("Search", "CMCSC10", 10.909, 91.09, 129.98, 77.43, 88.34, 88.34),
    ("2:", "CMSS9", 8.966, 34.27, 41.43, 94.88, 103.85, 101.89),
    ("lo", "CMSSI10", 10.909, 63.26, 71.31, 93.37, 104.28, 101.89),
    ("←", "CMSY10", 10.909, 75.07, 85.98, 93.22, 104.13, 101.89),
    (" 1,", "CMSS10", 10.909, 85.98, 97.48, 93.37, 104.28, 101.89),
    ("hi", "CMSSI10", 10.909, 101.13, 109.35, 93.37, 104.28, 101.89),
    ("←", "CMSY10", 10.909, 113.46, 124.37, 93.22, 104.13, 101.89),
    (" n", "CMSSI10", 10.909, 124.37, 133.03, 93.37, 104.28, 101.89),
    ("▷", "CMMI10", 10.909, 268.67, 274.12, 93.37, 104.28, 101.89),
    ("search", "CMSS10", 10.909, 277.76, 305.91, 93.37, 104.28, 101.89),
    ("range", "CMSS10", 10.909, 309.55, 334.42, 93.37, 104.28, 101.89),
    ("3:", "CMSS9", 8.966, 34.27, 41.43, 108.43, 117.4, 115.44),
    ("while", "CMSSBX10", 10.909, 63.26, 88.63, 106.92, 117.82, 115.44),
    ("lo", "CMSSI10", 10.909, 92.29, 100.34, 106.92, 117.82, 115.44),
    ("≤", "CMSY10", 10.909, 104.1, 112.57, 106.77, 117.68, 115.44),
    (" hi", "CMSSI10", 10.909, 112.57, 123.84, 106.92, 117.82, 115.44),
    ("do", "CMSSBX10", 10.909, 128.55, 140.67, 106.92, 117.82, 115.44),
    ("6:", "CMSS9", 8.966, 34.27, 41.43, 149.08, 158.05, 156.09),
    ("return", "CMSSBX10", 10.909, 95.98, 126.32, 147.56, 158.47, 156.09),
    ("mid", "CMSSI10", 10.909, 129.97, 146.86, 147.56, 158.47, 156.09),
    ("▷", "CMMI10", 10.909, 299.7, 305.15, 147.56, 158.47, 156.09),
    ("found", "CMSS10", 10.909, 308.79, 334.46, 147.56, 158.47, 156.09),
    ("10:", "CMSS9", 8.966, 29.66, 41.42, 203.28, 212.24, 210.29),
    ("end", "CMSSBX10", 10.909, 46.89, 64.71, 201.76, 212.67, 210.29),
    ("function", "CMSSBX10", 10.909, 68.34, 108.88, 201.76, 212.67, 210.29),
]


def test_a_numbered_algorithm_in_a_ruled_float_is_text_not_a_picture():
    slide = page(ALGPX, [rule(16, 28.35, 334.49, 63.69, 0.8), rule(17, 28.35, 334.49, 77.97, 0.4),
                         rule(18, 28.35, 334.49, 214.66, 0.4)])
    assert "image/figure" not in kinds(slide) and "table/table" not in kinds(slide)  # was one picture
    assert slide["left_in_background"] == []
    assert "2:\tlo ←\u20081, hi ← n" in texts(slide) and "▷ search range" in texts(slide)


def test_a_ruled_algorithm_in_a_column_is_text_its_rules_hairlines():
    """The float in a 0.48 \\textwidth column: its rules (0.41 W) are a table's group in
    `analyse_graphics` whatever their rows, and its span was one picture. Its rows are numbered
    (`numbered_lines`) and hold no cells: hairlines, as a wide float's are."""
    words: list[Word] = [
        ("Algorithm", "CMSSBX10", 10.909, 22.98, 72.23, 101.88, 112.79, 110.4),
        ("1", "CMSSBX10", 10.909, 76.24, 82.24, 101.88, 112.79, 110.4),
        ("Search", "CMSS10", 10.909, 85.9, 115.93, 101.88, 112.79, 110.4),
        ("1:", "CMSS9", 8.966, 28.9, 36.06, 117.47, 126.44, 124.48),
        ("lo", "CMSSI10", 10.909, 41.53, 49.58, 115.96, 126.87, 124.48),
        ("←", "CMSY10", 10.909, 53.34, 64.25, 115.81, 126.72, 124.48),
        (" 1", "CMSS10", 10.909, 64.25, 72.73, 115.96, 126.87, 124.48),
        ("▷", "CMMI10", 10.909, 135.93, 141.38, 115.96, 126.87, 124.48),
        ("range", "CMSS10", 10.909, 145.02, 169.9, 115.96, 126.87, 124.48),
        ("2:", "CMSS9", 8.966, 28.9, 36.06, 131.02, 139.99, 138.03),
        ("while", "CMSSBX10", 10.909, 41.53, 66.9, 129.51, 140.41, 138.03),
        ("lo", "CMSSI10", 10.909, 70.56, 78.61, 129.51, 140.41, 138.03),
        ("≤", "CMSY10", 10.909, 82.37, 90.85, 129.36, 140.27, 138.03),
        (" hi", "CMSSI10", 10.909, 90.85, 102.11, 129.51, 140.41, 138.03),
        ("do", "CMSSBX10", 10.909, 106.82, 118.94, 129.51, 140.41, 138.03),
        ("3:", "CMSS9", 8.966, 28.9, 36.06, 144.57, 153.54, 151.58),
        ("mid", "CMSSI10", 10.909, 57.89, 74.78, 143.06, 153.96, 151.58),
        ("←", "CMSY10", 10.909, 78.86, 89.77, 142.91, 153.82, 151.58),
        (" lo", "CMSSI10", 10.909, 89.77, 100.85, 143.06, 153.96, 151.58),
        ("4:", "CMSS9", 8.966, 28.9, 36.06, 158.12, 167.09, 165.13),
        ("end", "CMSSBX10", 10.909, 41.53, 59.34, 156.6, 167.51, 165.13),
        ("while", "CMSSBX10", 10.909, 62.97, 88.35, 156.6, 167.51, 165.13),
        ("5:", "CMSS9", 8.966, 28.9, 36.06, 171.67, 180.64, 178.68),
        ("return", "CMSSBX10", 10.909, 41.53, 71.86, 170.15, 181.06, 178.68),
        ("mid", "CMSSI10", 10.909, 75.51, 92.4, 170.15, 181.06, 178.68),
    ]
    words += [(t, "CMSS10", 10.909, x0, x1, 87.13, 98.04, 95.66)
              for t, x0, x1 in (("Binary", 192.91, 222.08), ("search", 225.71, 253.87), ("halves", 257.5, 285.01))]
    slide = page(words, [rule(16, 22.98, 169.93, 100.44, 0.8), rule(17, 22.98, 169.93, 114.72, 0.4),
                         rule(18, 22.98, 169.93, 183.05, 0.4)])
    assert "image/figure" not in kinds(slide) and "table/table" not in kinds(slide)  # was one picture
    assert slide["left_in_background"] == []
    assert "3:\tmid ← lo" in texts(slide) and "▷ range" in texts(slide)


def test_an_algorithm2e_float_with_comments_is_text_not_a_picture():
    """algorithm2e [ruled,vlined,linesnumbered] in a 16:9 frame (full.pdf): its line numbers
    stand left of the rules, and \\tcp*'s comments 13.5 and 16.9 em right of their statements
    were the cells that made the rules a table's."""
    words: list[Word] = [
        ("Algorithm", "CMSSBX10", 10.909, 28.35, 77.6, 64.83, 75.74, 73.36),
        ("1:", "CMSSBX10", 10.909, 81.6, 90.93, 64.83, 75.74, 73.36),
        ("Greedy", "CMSS10", 10.909, 94.6, 125.93, 64.83, 75.74, 73.36),
        ("2", "CMSSBX10", 7.97, 18.51, 22.89, 122.26, 130.23, 128.48),
        ("while", "CMSSBX10", 10.909, 28.35, 53.72, 119.96, 130.87, 128.48),
        ("R", "CMSSI10", 10.909, 57.38, 64.41, 119.96, 130.87, 128.48),
        ("̸", "CMSY10", 10.909, 68.36, 75.32, 119.82, 130.73, 128.48),
        ("=", "CMSS10", 10.909, 68.36, 76.83, 119.96, 130.87, 128.48),
        (" ∅", "CMSY10", 10.909, 76.83, 85.33, 119.82, 130.73, 128.48),
        ("do", "CMSSBX10", 10.909, 88.96, 101.08, 119.96, 130.87, 128.48),
        ("//", "CMTT10", 10.909, 248.47, 259.93, 120.48, 131.39, 128.48),
        ("uncovered", "CMTT10", 10.909, 265.65, 317.2, 120.48, 131.39, 128.48),
        ("elements", "CMTT10", 10.909, 322.93, 368.74, 120.48, 131.39, 128.48),
        ("remain", "CMTT10", 10.909, 374.47, 408.83, 120.48, 131.39, 128.48),
        ("3", "CMSSBX10", 7.97, 18.91, 23.29, 135.81, 143.78, 142.03),
        ("pick", "CMSS10", 10.909, 45.11, 63.5, 133.51, 144.42, 142.03),
        ("S", "CMSSI10", 10.909, 67.17, 73.22, 133.51, 144.42, 142.03),
        ("∈ S", "CMSY10", 10.909, 77.26, 94.16, 133.37, 144.28, 142.03),
        ("maximising", "CMSS10", 10.909, 98.63, 149.27, 133.51, 144.42, 142.03),
        ("5", "CMSSBX10", 7.97, 18.91, 23.29, 162.9, 170.87, 169.13),
        ("R", "CMSSI10", 10.909, 45.11, 52.15, 160.61, 171.52, 169.13),
        ("←", "CMSY10", 10.909, 56.09, 67.0, 160.47, 171.37, 169.13),
        (" R", "CMSSI10", 10.909, 67.0, 77.06, 160.61, 171.52, 169.13),
        ("\\", "CMSY10", 10.909, 80.4, 85.86, 160.47, 171.37, 169.13),
        (" S", "CMSSI10", 10.909, 85.86, 94.34, 160.61, 171.52, 169.13),
        (";", "CMSS10", 10.909, 95.35, 98.37, 160.61, 171.52, 169.13),
        ("//", "CMTT10", 10.909, 282.84, 294.29, 161.13, 172.04, 169.13),
        ("update", "CMTT10", 10.909, 300.02, 334.38, 161.13, 172.04, 169.13),
        ("the", "CMTT10", 10.909, 340.11, 357.29, 161.13, 172.04, 169.13),
        ("residual", "CMTT10", 10.909, 363.02, 408.84, 161.13, 172.04, 169.13),
    ]
    raw: RawPage = {"index": 0, "label": "1", "size": [453.54, 255.12], "spans": spans(words), "images": [],
                    "drawings": [rule(16, 28.35, 425.2, 63.39, 0.8), rule(17, 28.35, 425.2, 77.87, 0.8),
                                 rule(20, 28.35, 425.2, 193.41, 0.8)],
                    "links": [], "frame_label": None}
    slide = classify_page(raw, 10.909)
    assert "image/figure" not in kinds(slide) and "table/table" not in kinds(slide)  # was one picture
    assert any(t.startswith("// uncovered") for t in texts(slide))


RANKS: list[tuple[list[str], float]] = [(["Rank", "Model", "Score"], 108.37), (["1", "Ours", "0.91"], 127.55),
                                        (["2", "Baseline", "0.85"], 141.1), (["3", "Prior", "0.80"], 154.65)]


def ranks(first: list[str]) -> list[Word]:
    return [(t, "CMSS10", 10.909, x0, x0 + 5.0 * len(t), base - 8.53, base + 2.38, base)
            for (row, base), head in zip(RANKS, first) for t, x0 in zip([head, *row[1:]], [104.28, 150.0, 229.49])]


def test_ruled_tables_numbered_down_their_first_column_stay_tables():
    """Guards for `pseudocode_rows`: a booktabs table of ranks (1, 2, 3) or of references ([1],
    [2], [3]) is a table, under half the page wide or over it."""
    wide = [rule(16, 28.35, 334.49, 95.3, 0.87), rule(17, 28.35, 334.49, 114.65, 0.55),
            rule(18, 28.35, 334.49, 161.09, 0.87)]
    for first in (["Rank", "1", "2", "3"], ["Ref.", "[1]", "[2]", "[3]"]):
        assert kinds(page(ranks(first), BOOKTABS)) == ["table/table"]
        assert kinds(page(ranks(first), wide)) == ["table/table"]


def test_a_ruled_table_of_one_gap_per_row_stays_a_table():
    words: list[Word] = [(t, "CMSS10", 10.909, x0, x0 + 5.0 * len(t), base - 8.53, base + 2.38, base)
                         for row, base in ((["Method", "Score"], 108.37), (["Ours", "0.91"], 127.55),
                                           (["Baseline", "0.85"], 141.1), (["Prior", "0.80"], 154.65))
                         for t, x0 in zip(row, [104.28, 229.49])]
    assert kinds(page(words, BOOKTABS)) == ["table/table"]


# codereview10's ps1.pdf: two-column booktabs tables (\centering, no head row) whose second
# column opens on comment marks or media triangles. Every row's only gap stands before a mark,
# its comments ragged (225.74, 248.78, 201.85), its keys one word: no pseudocode. As one, the
# rules were hairlines: the triangles' table a text box over baked rules, the comment table a
# rule-less table.
COMMENT_SYNTAX: list[Word] = [
    ("C++", "CMSS10", 10.909, 113.99, 137.9, 107.52, 118.43, 116.04),
    ("//", "CMSS10", 10.909, 149.85, 160.76, 107.52, 118.43, 116.04),
    ("line", "CMSS10", 10.909, 164.4, 180.06, 107.52, 118.43, 116.04),
    ("comment", "CMSS10", 10.909, 183.71, 225.74, 107.52, 118.43, 116.04),
    ("C", "CMSS10", 10.909, 113.99, 120.95, 121.07, 131.97, 129.59),
    ("/*", "CMSS10", 10.909, 149.87, 160.77, 121.07, 131.97, 129.59),
    ("block", "CMSS10", 10.909, 164.42, 188.57, 121.07, 131.97, 129.59),
    ("comment", "CMSS10", 10.909, 192.2, 234.24, 121.07, 131.97, 129.59),
    ("*/", "CMSS10", 10.909, 237.87, 248.78, 121.07, 131.97, 129.59),
    ("Java", "CMSS10", 10.909, 113.99, 134.64, 134.61, 145.52, 143.14),
    ("//", "CMSS10", 10.909, 149.87, 160.77, 134.61, 145.52, 143.14),
    ("also", "CMSS10", 10.909, 164.41, 181.87, 134.61, 145.52, 143.14),
    ("this", "CMSS10", 10.909, 185.52, 201.85, 134.61, 145.52, 143.14),
]
PLAY: list[Word] = [
    ("Play", "CMSS10", 10.909, 148.44, 167.96, 107.52, 118.43, 116.04),
    ("▷", "CMMI10", 10.909, 180.03, 185.49, 107.52, 118.43, 116.04),
    ("start", "CMSS10", 10.909, 189.12, 209.83, 107.52, 118.43, 116.04),
    ("Fast", "CMSS10", 10.909, 148.44, 167.69, 121.07, 131.97, 129.59),
    ("▷", "CMMI10", 10.909, 180.03, 185.49, 121.07, 131.97, 129.59),
    ("faster", "CMSS10", 10.909, 189.12, 214.37, 121.07, 131.97, 129.59),
    ("Skip", "CMSS10", 10.909, 148.44, 168.04, 134.61, 145.52, 143.14),
    ("▷", "CMMI10", 10.909, 180.03, 185.49, 134.61, 145.52, 143.14),
    ("next", "CMSS10", 10.909, 189.12, 208.56, 134.61, 145.52, 143.14),
]


def test_a_ruled_table_whose_cells_open_on_comment_marks_keeps_its_cells_and_rules():
    for words, x0, x1 in ((COMMENT_SYNTAX, 108.01, 254.83), (PLAY, 142.46, 220.37)):
        slide = page(words, [rule(1, x0, x1, 102.97, 0.87), rule(2, x0, x1, 149.58, 0.87)])
        assert kinds(slide) == ["table/table"]
        table = next(e for e in slide["elements"] if e["kind"] == "table")
        assert len(table["cells"]) == 3 and len(table["cells"][0]) == 2 and len(table["rules"]) == 2
    assert cells(page(PLAY, [rule(1, 142.46, 220.37, 102.97, 0.87), rule(2, 142.46, 220.37, 149.58, 0.87)]))[0] == \
        ["Play", "▷ start"]


# codereview11's cm.pdf: the comment-syntax table as {lr}, its comments right-aligned and so
# ending flush (248.77-248.81), as an algorithm's \Comment do; and as {ll} with keys of three
# words, a statement's length. Every row is a key and a comment: a column of them, a table's.
COMMENT_SYNTAX_RIGHT: list[Word] = [
    ("C++", "CMSS10", 10.909, 113.99, 137.9, 107.52, 118.43, 116.04),
    ("//", "CMSS10", 10.909, 172.88, 183.79, 107.52, 118.43, 116.04),
    ("line", "CMSS10", 10.909, 187.43, 203.09, 107.52, 118.43, 116.04),
    ("comment", "CMSS10", 10.909, 206.73, 248.77, 107.52, 118.43, 116.04),
    ("C", "CMSS10", 10.909, 113.99, 120.95, 121.07, 131.97, 129.59),
    ("/*", "CMSS10", 10.909, 149.87, 160.77, 121.07, 131.97, 129.59),
    ("block", "CMSS10", 10.909, 164.42, 188.57, 121.07, 131.97, 129.59),
    ("comment", "CMSS10", 10.909, 192.2, 234.24, 121.07, 131.97, 129.59),
    ("*/", "CMSS10", 10.909, 237.87, 248.78, 121.07, 131.97, 129.59),
    ("Java", "CMSS10", 10.909, 113.99, 134.64, 134.61, 145.52, 143.14),
    ("//", "CMSS10", 10.909, 216.8, 227.71, 134.61, 145.52, 143.14),
    ("also", "CMSS10", 10.909, 231.35, 248.81, 134.61, 145.52, 143.14),
]
LONG_KEYS: list[Word] = [
    ("Single", "CMSS10", 10.909, 79.43, 106.6, 107.52, 118.43, 116.04),
    ("line", "CMSS10", 10.909, 110.23, 125.9, 107.52, 118.43, 116.04),
    ("comment", "CMSS10", 10.909, 129.54, 171.57, 107.52, 118.43, 116.04),
    ("//", "CMSS10", 10.909, 231.01, 241.92, 107.52, 118.43, 116.04),
    ("text", "CMSS10", 10.909, 245.56, 263.31, 107.52, 118.43, 116.04),
    ("Block", "CMSS10", 10.909, 79.43, 105.21, 121.07, 131.97, 129.59),
    ("comment", "CMSS10", 10.909, 108.85, 150.88, 121.07, 131.97, 129.59),
    ("form", "CMSS10", 10.909, 154.52, 175.38, 121.07, 131.97, 129.59),
    ("/*", "CMSS10", 10.909, 231.03, 241.94, 121.07, 131.97, 129.59),
    ("text", "CMSS10", 10.909, 245.58, 263.33, 121.07, 131.97, 129.59),
    ("*/", "CMSS10", 10.909, 266.96, 277.87, 121.07, 131.97, 129.59),
    ("Documentation", "CMSS10", 10.909, 79.43, 149.46, 134.61, 145.52, 143.14),
    ("comment", "CMSS10", 10.909, 153.09, 195.13, 134.61, 145.52, 143.14),
    ("style", "CMSS10", 10.909, 198.77, 219.05, 134.61, 145.52, 143.14),
    ("/**", "CMSS10", 10.909, 231.01, 247.37, 134.61, 145.52, 143.14),
    ("text", "CMSS10", 10.909, 251.0, 268.75, 134.61, 145.52, 143.14),
    ("*/", "CMSS10", 10.909, 272.4, 283.31, 134.61, 145.52, 143.14),
]


def test_a_ruled_table_of_flush_or_long_keyed_comments_is_a_table():
    """Comments flush right or after a statement's words make an algorithm's only when some
    row holds none (its caption's, its other statements): the {lr} table was a math picture of
    its keys and two text boxes, the long-keyed one a table without its rules."""
    for words, x0, x1, first in ((COMMENT_SYNTAX_RIGHT, 108.01, 254.83, ["C++", "// line comment"]),
                                 (LONG_KEYS, 73.45, 289.39, ["Single line comment", "// text"])):
        slide = page(words, [rule(1, x0, x1, 102.97, 0.87), rule(2, x0, x1, 149.58, 0.87)])
        assert kinds(slide) == ["table/table"]
        table = next(e for e in slide["elements"] if e["kind"] == "table")
        assert len(table["cells"]) == 3 and len(table["rules"]) == 2 and cells(slide)[0] == first
