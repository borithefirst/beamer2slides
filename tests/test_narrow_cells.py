"""Narrow p{} cells whose every column wraps, on pages taken from a pdflatex PDF (beamer 11 pt,
362.83 x 272.13 pt; three p{1.6cm} columns under \\hline, with and without vertical rules):

- each cell is one cell of several lines, its TeX hyphens gone and its compounds' kept
  ('self-reported', 'COVID-19', 'feedback'). Every PDF line was a row of its own: the first
  column wraps too, so nothing stood empty left of the next lines, 'Many' is one word and
  '19' no lower-case word (`TableRows.find_wrapped`, `broken_or_full`);
- 'issues by', a justified line stretched to its column's edge, keeps 'by' (it was a column of
  its own);
- a table of lower-case one-line entries, of grades ending on a minus, or with an entry as wide
  as its column repeated (`TableRows.full`), stays a row per line."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
SIZE = 10.909
BASELINES = [87.57, 101.12, 114.67, 128.22, 141.77, 155.72, 169.27, 182.82]
# (text, x0, x1, line): tab.tex's words as PDFium reads them, on BASELINES[line]
CELLS: list[tuple[str, float, float, int]] = [
    ("Many", 34.32, 59.76, 0), ("self-", 34.32, 52.9, 1), ("reported", 34.32, 72.1, 2), ("results", 34.32, 63.41, 3),
    ("Collect", 91.63, 122.87, 0), ("user", 91.63, 110.0, 1), ("feed-", 114.66, 136.94, 1),
    ("back from", 91.63, 136.94, 2), ("interviews", 91.63, 136.46, 3),
    ("COVID-", 148.94, 185.42, 0), ("19", 148.94, 159.85, 1), ("pandemic-", 148.94, 195.64, 2),
    ("related", 148.94, 179.75, 3), ("numbers", 148.94, 187.54, 4),
    ("state-of-", 34.32, 72.51, 5), ("the-art", 34.32, 64.96, 6), ("methods", 34.32, 72.96, 7),
    ("Prioritise", 91.63, 131.93, 5), ("issues", 91.63, 117.24, 6), ("by", 126.6, 136.95, 6),
    ("impact", 91.63, 122.54, 7), ("1990–", 148.94, 176.22, 5), ("2000", 148.94, 170.76, 6),
    ("decade", 148.94, 179.97, 7)]


def span(k: int, text: str, x0: float, x1: float, base: float, font: str) -> RawSpan:
    return {"id": f"p0s{k}", "text": text, "font": font, "size": SIZE, "color": "#000000", "alpha": 255,
            "origin": [x0, base], "bbox": [x0, base - 8.52, x1, base + 2.39], "dir": [1.0, 0.0], "smallcaps": False}


def rule(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y0, x1, y1], "fill": None, "stroke": "#000000",
            "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y0], [x1, y1]])]}


def page(spans: list[RawSpan], drawings: list[RawDrawing]) -> ir.Slide:
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [],
                    "drawings": drawings, "links": [], "frame_label": None}
    return classify_page(raw, SIZE)


def cells(slide: ir.Slide) -> list[list[str]]:
    (table,) = [e for e in slide["elements"] if e["kind"] == "table"]
    return [["".join(r["text"] for r in cell) for cell in row] for row in table["cells"]]


def hlines(ys: list[float], x0: float, x1: float) -> list[RawDrawing]:
    return [rule(k, x0, y, x1, y) for k, y in enumerate(ys)]


def narrow_table(walls: bool) -> ir.Slide:
    """tab.tex (|p{1.6cm}|p{1.6cm}|p{1.6cm}| under \\hline), or tab2.tex without the walls."""
    spans = [span(k, t, x0, x1, BASELINES[line], "CMSS10") for k, (t, x0, x1, line) in enumerate(CELLS)]
    drawings = hlines([77.89, 146.04, 187.08], 28.35, 200.28)
    if walls:
        drawings += [rule(len(drawings) + k, x, y0, x, y1) for k, (x, (y0, y1)) in
                     enumerate((x, ys) for x in (28.35, 85.66, 142.97, 200.27) for ys in ((78.09, 145.84), (146.23, 186.88)))]
    return page(spans, drawings)


# ('pandemic-' over 'related' reads as TeX's hyphenation, as `line_end` cannot know 'pandemic'
# for a word of its own: only COMPOUND_HEADS are)
WHOLE = [["Many self-reported results", "Collect user feedback from interviews", "COVID-19 pandemicrelated numbers"],
         ["state-of-the-art methods", "Prioritise issues by impact", "1990–2000 decade"]]


def test_narrow_cells_between_walls_are_one_cell_each():
    slide = narrow_table(walls=True)
    assert cells(slide) == WHOLE  # was a row per line: 'self-' | 'user feed-' | '' | '19' ...
    (table,) = [e for e in slide["elements"] if e["kind"] == "table"]
    assert len(table["columns"]) == 3 and table.get("row_lines") == [5, 3]


def test_narrow_cells_under_hlines_alone_are_one_cell_each():
    assert cells(narrow_table(walls=False)) == WHOLE


def entries(rows: list[list[str]]) -> ir.Slide:
    """Rows of one-line entries in `l` columns at x = 34.32 and 92.51, \\baselineskip apart,
    under booktabs rules."""
    spans: list[RawSpan] = []
    for r, row in enumerate(rows):
        base = 102.95 + 13.55 * r
        for x0, text in zip((34.32, 92.51), row):
            spans.append(span(len(spans), text, x0, x0 + 0.48 * SIZE * len(text), base, "CMSS10"))
    bottom = 102.95 + 13.55 * (len(rows) - 1)
    return page(spans, hlines([90.0, 106.5, bottom + 4.5], 28.35, 160.0))


def test_lower_case_entries_of_l_columns_stay_a_row_each():
    rows = [["Command", "Meaning"], ["ls", "list files"], ["cd", "change dir"], ["rm", "remove file"]]
    assert cells(entries(rows)) == rows


def test_grades_ending_on_a_minus_stay_a_row_each():
    rows = [["Name", "Grade"], ["Alice", "B-"], ["Bob", "C+"], ["Carol", "A-"], ["Dan", "B"]]
    assert cells(entries(rows)) == rows


# real.tex's comparison: p{2cm}p{2.2cm}p{2.2cm} under booktabs rules (\toprule, \midrule,
# \bottomrule), its justified lines' one space stretched past an em: (text, x0, x1, baseline)
COMPARISON: list[tuple[str, float, float, float]] = [
    ("Option", 102.97, 134.25, 92.11), ("A", 137.88, 145.15, 92.11), ("Option", 177.25, 208.53, 92.11),
    ("B", 212.17, 219.44, 92.11), ("Setup", 34.32, 60.42, 111.29), ("cost", 64.05, 82.47, 111.29),
    ("low,", 102.93, 121.16, 111.29), ("one", 129.63, 145.55, 111.29), ("af-", 153.05, 165.24, 111.29),
    ("ternoon", 102.97, 137.95, 124.84), ("high,", 177.29, 199.62, 111.29), ("needs", 214.47, 239.59, 111.29),
    ("new", 177.29, 195.21, 124.84), ("hardware", 198.85, 239.41, 124.84), ("Running", 34.32, 71.93, 138.39),
    ("cost", 34.32, 52.74, 151.94), ("monthly", 102.97, 139.91, 138.39), ("li-", 156.46, 165.27, 138.39),
    ("cence", 102.97, 127.98, 151.94), ("fees", 131.61, 148.81, 151.94), ("electricity", 177.29, 220.77, 138.39),
    ("only", 177.29, 196.0, 151.94), ("Learning", 34.32, 73.03, 165.49), ("curve", 34.32, 58.39, 179.04),
    ("familiar", 102.97, 136.64, 165.49), ("to", 155.88, 165.27, 165.49), ("most", 102.97, 125.2, 179.04),
    ("users", 128.84, 151.39, 179.04), ("steep for new-", 177.29, 239.6, 165.49), ("comers", 177.29, 208.99, 179.04)]


def test_stretched_two_word_lines_of_narrow_cells_are_their_cells():
    """'high,  needs' (15 pt apart in 10.9 pt type) over 'new hardware', and 'monthly    li-'
    (16.6 pt) under 'low, one af-' end at their columns' edges: one line of their cell each
    (`TableRows.over`). Read as phrases cut at the stretched space, 'li-', 'to' and 'needs' were
    columns of their own, and every cell's next line a row."""
    spans = [span(k, t, x0, x1, base, "CMSS10") for k, (t, x0, x1, base) in enumerate(COMPARISON)]
    slide = page(spans, hlines([79.04, 98.39, 185.48], 28.35, 245.63))
    assert cells(slide) == [["", "Option A", "Option B"], ["Setup cost", "low, one afternoon", "high, needs new hardware"],
                            ["Running cost", "monthly licence fees", "electricity only"],
                            ["Learning curve", "familiar to most users", "steep for newcomers"]]


# The hunt's talks/ml ablation table (Variant | RTE | delta under booktabs rules, 9.96 pt), each
# digit of the delta column a span of its own: (text, font, size, x0, x1, baseline)
ABLATION: list[tuple[str, str, float, float, float, float]] = [
    ("Variant", "SFSS1000", 9.963, 7.27, 37.43, 98.14), ("RTE", "SFSS1000", 9.963, 91.02, 110.17, 98.14),
    ("∆", "CMSS10", 9.963, 128.41, 136.71, 98.14), ("Ours", "SFSS1000", 9.963, 7.27, 26.95, 115.72),
    ("82.3", "SFSX1000", 9.963, 90.89, 110.33, 115.72), ("–", "SFSS1000", 9.963, 130.07, 135.04, 115.72),
    ("−", "CMSY10", 9.963, 7.27, 15.01, 127.68), ("gate", "SFSS1000", 9.963, 18.34, 36.12, 127.68),
    ("(uniform)", "SFSS1000", 9.963, 39.43, 78.86, 127.68), ("80.5", "SFSS1000", 9.963, 91.7, 109.37, 127.68),
    ("−", "CMSY10", 9.963, 122.32, 130.06, 127.68), ("1", "SFSS1000", 9.963, 130.07, 135.04, 127.68),
    (".", "CMMI10", 9.963, 135.05, 137.81, 127.68), ("8", "SFSS1000", 9.963, 137.82, 142.79, 127.68),
    ("−", "CMSY10", 9.963, 7.27, 15.01, 139.63), ("warm-up", "SFSS1000", 9.963, 18.34, 54.28, 139.63),
    ("81.1", "SFSS1000", 9.963, 91.75, 109.42, 139.63), ("−", "CMSY10", 9.963, 122.32, 130.06, 139.63),
    ("1", "SFSS1000", 9.963, 130.07, 135.04, 139.63), (".", "CMMI10", 9.963, 135.05, 137.81, 139.63),
    ("2", "SFSS1000", 9.963, 137.82, 142.79, 139.63), ("r", "CMSSI10", 9.963, 7.27, 10.67, 151.59),
    ("=", "CMSS10", 9.963, 14.52, 22.26, 151.59), (" 4", "SFSS1000", 9.963, 22.26, 30.01, 151.59),
    (" →", "CMSY10", 9.963, 30.01, 42.75, 151.59), (" r", "CMSSI10", 9.963, 42.75, 48.91, 151.59),
    ("=", "CMSS10", 9.963, 52.77, 60.51, 151.59), (" 16", "SFSS1000", 9.963, 60.51, 73.23, 151.59),
    ("82.0", "SFSS1000", 9.963, 91.76, 109.43, 151.59), ("−", "CMSY10", 9.963, 122.32, 130.06, 151.59),
    ("0", "SFSS1000", 9.963, 130.07, 135.04, 151.59), (".", "CMMI10", 9.963, 135.05, 137.81, 151.59),
    ("3", "SFSS1000", 9.963, 137.82, 142.79, 151.59), ("λ", "CMMI10", 9.963, 7.27, 13.08, 163.54),
    (" =", "CMSS10", 9.963, 13.08, 23.59, 163.54), (" 10", "SFSS1000", 9.963, 23.59, 36.31, 163.54),
    ("−", "CMSY7", 6.974, 36.33, 42.55, 159.93), ("3", "SFSS0700", 6.974, 42.55, 46.41, 159.93),
    ("81.7", "SFSS1000", 9.963, 91.77, 109.45, 163.54), ("−", "CMSY10", 9.963, 122.32, 130.06, 163.54),
    ("0", "SFSS1000", 9.963, 130.07, 135.04, 163.54), (".", "CMMI10", 9.963, 135.05, 137.81, 163.54),
    ("6", "SFSS1000", 9.963, 137.82, 142.79, 163.54)]


def glyph(k: int, text: str, font: str, size: float, x0: float, x1: float, base: float) -> RawSpan:
    return {"id": f"p0s{k}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
            "origin": [x0, base], "bbox": [x0, base - 0.79 * size, x1, base + 0.21 * size], "dir": [1.0, 0.0],
            "smallcaps": False}


def test_numbers_of_one_width_are_no_justified_lines():
    """The delta column's '−0.3' over '−0.6' end together, as numbers of one width do: no
    justified line of words (`TableRows.lettered`), so the two rows stay rows (they were one
    cell each, 'r = 4 → r = 16 λ = 10−3')."""
    spans = [glyph(k, *word) for k, word in enumerate(ABLATION)]
    rows = cells(page(spans, hlines([86.18, 103.93, 169.5], 7.27, 142.8)))
    assert [r[1] for r in rows] == ["RTE", "82.3", "80.5", "81.1", "82.0", "81.7"]


# review 2's tab2.tex: booktabs `lll`, Tool A/B/C beside their formats, one entry repeated whole
# (text, x0, x1, baseline), CMSS10 10.91 pt
REPEATED: list[tuple[str, float, float, float]] = [
    ("Name", 34.32, 60.79, 108.37), ("Formats", 77.5, 114.3, 108.37), ("Free", 164.88, 184.19, 108.37),
    ("Tool", 34.32, 54.64, 127.55), ("A", 58.28, 65.55, 127.55), ("PDF", 77.5, 98.55, 127.55),
    ("and", 102.18, 118.67, 127.55), ("HTML", 122.31, 152.9, 127.55), ("yes", 164.85, 178.6, 127.55),
    ("Tool", 34.32, 54.64, 141.1), ("B", 58.28, 65.55, 141.1), ("PDF", 77.5, 98.55, 141.1),
    ("and", 102.18, 118.67, 141.1), ("HTML", 122.31, 152.9, 141.1), ("no", 164.85, 175.94, 141.1),
    ("Tool", 34.32, 54.64, 154.65), ("C", 58.28, 65.24, 154.65), ("Markdown", 77.49, 124.88, 154.65),
    ("yes", 164.86, 178.61, 154.65)]


def test_an_entry_repeated_as_wide_as_its_column_is_no_justified_line():
    """'PDF and HTML' over 'PDF and HTML' both end at their `l` column's edge, as an entry as
    wide as its column and the same entry again do: no justified line (`TableRows.full` wants
    another line of other words there). Taken for one, with 'Tool A' over 'Tool B' (one width)
    and 'yes' over 'no' (lower case) running on, the rows were one wrapped cell each: 2x3,
    'Tool A Tool B Tool C'."""
    spans = [span(k, t, x0, x1, base, "CMSS10") for k, (t, x0, x1, base) in enumerate(REPEATED)]
    assert cells(page(spans, hlines([95.3, 114.65, 161.09], 28.35, 190.24))) == [
        ["Name", "Formats", "Free"], ["Tool A", "PDF and HTML", "yes"], ["Tool B", "PDF and HTML", "no"],
        ["Tool C", "Markdown", "yes"]]
