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
