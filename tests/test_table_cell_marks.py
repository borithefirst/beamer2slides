"""Lists, radicals and loose justified lines in table cells, on pages taken from pdflatex PDFs
(beamer 11 pt, 362.83 x 272.13 pt; the review's reproducers celltab, celltab_madrid, sqrtcell and
r_ptable, trimmed to the table):

- An itemize in a p{} cell: its items are rows of their own, the first lowered by \\topsep. In a
  glyph theme its marks were a column of their own (beamer's \\labelsep, 5.47 pt, a hair over the
  half em that joined a cell's words) and its items rows with an empty first cell; in a ball
  theme the balls, images, made the whole table a picture. It is one cell holding the list now,
  its marks characters (`TableRows.find_items`, `TablesMixin.item_ball`); an `l` column of
  \\textbullet entries, one a row, keeps its rows, and a column of tick marks stays a column;
  a booktabs row opening on a \\textbullet entry keeps its other cells (`TableRows.chunks_of`).
- A cell's \\sqrt{x}: the √ hangs from its origin 7.93 pt above its row, and was a row of its own,
  its bar a partial rule over no cell, dropped. It is √x on its row now (`cell_radicals`), and a
  rule inside a table along no whole cell (an \\overline) keeps the table a picture; an
  arydshln dashed rule's dashes are one rule (`dashed_rules`), the table native.
- A booktabs p{} cell's justified line loosened by an unbreakable \\texttt word: its spaces,
  9.68 pt in 8.97 pt type, cut it into five columns. It is one line of the cell now
  (`TableRows.loose_line`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
Word = tuple[str, str, float, float, float, float, float, float]
"""(text, font, size, x0, x1, top, bottom, baseline)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, bottom], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, bottom, base) in enumerate(words)]


def stroke(k: int, x0: float, y0: float, x1: float, y1: float, width: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y0, x1, y1], "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y0], [x1, y1]])]}


def page(words: list[Word], drawings: list[RawDrawing], images: list[RawImage]) -> ir.Slide:
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": images,
                    "drawings": drawings, "links": [], "frame_label": None}
    return classify_page(raw, 10.909)


def kinds(slide: ir.Slide) -> list[str]:
    return sorted(f"{e['kind']}/{e.get('role')}" for e in slide["elements"])


def table(slide: ir.Slide) -> ir.TableElement:
    return next(e for e in slide["elements"] if e["kind"] == "table")


def cells(slide: ir.Slide) -> list[list[str]]:
    return [["".join(r["text"] for r in cell) for cell in row] for row in table(slide)["cells"]]


def grid(x: list[float], rows: list[tuple[float, float]]) -> list[RawDrawing]:
    """|p{3cm}|p{6cm}| ruled by \\hline: a rule above each row (y0, y1) and under the last, a
    vertical rule at each x down every row."""
    out = [stroke(0, x[0], rows[0][0] - 0.2, x[-1], rows[0][0] - 0.2, 0.4)]
    for y0, y1 in rows:
        out += [stroke(len(out), vx, y0, vx, y1, 0.4) for vx in x]
        out.append(stroke(len(out), x[0], y1 + 0.2, x[-1], y1 + 0.2, 0.4))
    return out


def sans(text: str, x0: float, x1: float, top: float, base: float) -> Word:
    return (text, "CMSS10", 10.909, x0, x1, top, top + 10.91, base)


def list_cell(left: float, mark: str, mark_font: str) -> list[Word]:
    """celltab's frame 2: 'Setup' beside an itemize of two items (Install tools, Fetch data), and
    a row 'Analysis | Run the pipeline.'; `left` the table's left rule, the marks `mark` in
    `mark_font` (an empty mark: a ball theme's, drawn as an image)."""
    d = left - 28.35
    words = [("Topic", "CMSSBX10", 10.909, 34.32 + d, 61.54 + d, 89.73, 100.64, 98.25),
             ("Notes", "CMSSBX10", 10.909, 131.32 + d, 160.56 + d, 89.73, 100.64, 98.25),
             sans("Setup", 34.32 + d, 60.42 + d, 103.67, 112.2),
             sans("Install", 153.14 + d, 180.33 + d, 114.24, 122.77), sans("tools", 183.97 + d, 205.89 + d, 114.24, 122.77),
             sans("Fetch", 153.14 + d, 178.29 + d, 130.78, 139.3), sans("data", 181.94 + d, 201.98 + d, 130.78, 139.3),
             sans("Analysis", 34.32 + d, 71.03 + d, 158.27, 166.8), sans("Run", 131.32 + d, 149.61 + d, 158.27, 166.8),
             sans("the", 153.25 + d, 167.66 + d, 158.27, 166.8), sans("pipeline.", 171.3 + d, 208.98 + d, 158.27, 166.8)]
    if mark:
        words += [(mark, mark_font, 10.909, 139.2 + d, 147.67 + d, 110.61, 121.52, 121.52),
                  (mark, mark_font, 10.909, 139.2 + d, 147.67 + d, 127.15, 138.06, 138.06)]
    return words


def test_an_itemize_in_a_cell_is_one_cell_its_marks_characters():
    slide = page(list_cell(28.35, "▶", "MSAM10"),
                 grid([28.35, 125.34, 307.38], [(88.77, 102.32), (102.72, 156.92), (157.32, 170.86)]), [])
    assert kinds(slide) == ["table/table"]
    # (was 5x3: 'Setup |  | ' / ' | ▶ | Install tools' / ' | ▶ | Fetch data', the head merged)
    assert cells(slide) == [["Topic", "Notes"], ["Setup", "▶ Install tools ▶ Fetch data"], ["Analysis", "Run the pipeline."]]
    t = table(slide)
    assert t.get("merges") == [] and t.get("row_lines") == [1, 3, 1]
    assert [(r, c) for r, c, _ in t.get("wrapped", [])] == [(1, 1)]  # (emit keeps its lines)
    assert [c["align"] for c in t["columns"]] == ["left", "left"]


def test_an_itemize_in_a_cell_of_a_ball_theme_is_a_table_its_balls_bullets():
    balls: list[RawImage] = [{"id": "p0i0", "bbox": [125.0, 118.0, 131.0, 124.0], "px": [6, 6]},
                             {"id": "p0i1", "bbox": [125.0, 135.0, 131.0, 141.0], "px": [6, 6]}]
    words = [(t, f, z, x0, x1, top + 1.05, bottom + 1.05, base + 1.05)
             for t, f, z, x0, x1, top, bottom, base in list_cell(10.91, "", "")]
    slide = page(words, grid([10.91, 107.9, 289.94], [(89.82, 103.37), (103.77, 157.97), (158.37, 171.92)]), balls)
    assert kinds(slide) == ["table/table"]  # (was one picture: the balls are images)
    assert cells(slide)[1] == ["Setup", "• Install tools • Fetch data"]
    assert all(s.startswith("p0s") and "•" not in s for s in table(slide)["spans"])


def test_an_l_column_of_bullet_entries_one_a_row_keeps_its_rows():
    # celltab's frame 3: `Setup & \textbullet\ Install tools \\ & \textbullet\ Fetch data \\`
    words = [("Topic", "CMSSBX10", 10.909, 34.32, 61.54, 100.57, 111.48, 109.09),
             ("Notes", "CMSSBX10", 10.909, 83.04, 112.27, 100.57, 111.48, 109.09),
             sans("Setup", 34.32, 60.42, 114.52, 123.04),
             ("•", "SFSS1095", 10.909, 83.04, 88.45, 113.24, 126.54, 123.04),
             sans("Install", 92.09, 119.29, 114.52, 123.04), sans("tools", 122.92, 144.85, 114.52, 123.04),
             ("•", "SFSS1095", 10.909, 83.04, 88.45, 126.79, 140.09, 136.59),
             sans("Fetch", 92.09, 117.25, 128.06, 136.59), sans("data", 120.89, 140.93, 128.06, 136.59),
             sans("Analysis", 34.32, 71.03, 142.01, 150.54), sans("Run", 83.04, 101.33, 142.01, 150.54),
             sans("the", 104.96, 119.38, 142.01, 150.54), sans("pipeline.", 123.02, 160.7, 142.01, 150.54)]
    x = [28.35, 77.06, 166.79]
    rules = [stroke(0, 28.35, 99.41, 166.79, 99.41, 0.4), stroke(1, 28.35, 113.36, 166.79, 113.36, 0.4),
             stroke(2, 28.35, 140.85, 166.79, 140.85, 0.4), stroke(3, 28.35, 154.8, 166.79, 154.8, 0.4)]
    rules += [stroke(4 + k, vx, y0, vx, y1, 0.4) for k, (vx, (y0, y1)) in enumerate(
        (vx, ys) for ys in ((99.61, 113.16), (113.56, 127.11), (127.11, 140.66), (141.05, 154.6)) for vx in x)]
    slide = page(words, rules, [])
    assert cells(slide) == [["Topic", "Notes"], ["Setup", "• Install tools"], ["", "• Fetch data"],
                            ["Analysis", "Run the pipeline."]]


def test_a_bullet_entry_of_a_booktabs_row_leaves_the_row_its_cells():
    # review 2's tab.tex frame 3: booktabs `lcc`, `\textbullet~Fast & 10 & 20` a row; the mark
    # chained to its word a \labelsep away, then every later span to the chunk ('• Fast 10 20')
    words = [sans("Feature", 34.32, 68.44, 99.84, 108.37), sans("A", 89.01, 96.28, 99.84, 108.37),
             sans("B", 111.87, 119.13, 99.84, 108.37)]
    for name, a, b, top in (("Fast", "10", "20", 119.03), ("Cheap", "30", "40", 132.58), ("Robust", "50", "60", 146.13)):
        words += [("•", "SFSS1095", 10.909, 34.32, 39.73, top - 1.27, top + 12.02, top + 8.52),
                  sans(name, 43.38, 43.38 + 5.3 * len(name), top, top + 8.52),
                  sans(a, 87.2, 98.11, top, top + 8.52), sans(b, 110.07, 120.98, top, top + 8.52)]
    rules = [stroke(0, 28.35, 95.3, 126.98, 95.3, 0.87), stroke(1, 28.35, 114.65, 126.98, 114.65, 0.55),
             stroke(2, 28.35, 161.09, 126.98, 161.09, 0.87)]
    slide = page(words, rules, [])
    assert cells(slide) == [["Feature", "A", "B"], ["• Fast", "10", "20"], ["• Cheap", "30", "40"],
                            ["• Robust", "50", "60"]]


def test_a_column_of_tick_marks_stays_a_column():
    # booktabs `lcc`: Feature | Free | Pro, a • in each ticked cell, 2 \tabcolsep between columns
    words = [sans("Feature", 100.0, 136.0, 99.84, 108.37), sans("Free", 160.0, 180.0, 99.84, 108.37),
             sans("Pro", 192.0, 208.0, 99.84, 108.37)]
    for k, (name, ticks) in enumerate((("Export", (167.3,)), ("Sync", (167.3, 197.3)), ("Teams", (197.3,)))):
        top = 119.03 + 13.55 * k
        words.append(sans(name, 100.0, 100.0 + 6 * len(name), top, top + 8.52))
        words += [("•", "CMSY10", 10.909, x0, x0 + 5.45, top, top + 10.91, top + 8.52) for x0 in ticks]
    rules = [stroke(0, 94.0, 95.3, 214.0, 95.3, 0.87), stroke(1, 94.0, 114.65, 214.0, 114.65, 0.55),
             stroke(2, 94.0, 161.09, 214.0, 161.09, 0.87)]
    slide = page(words, rules, [])
    assert cells(slide) == [["Feature", "Free", "Pro"], ["Export", "•", ""], ["Sync", "•", "•"], ["Teams", "", "•"]]


BOOKTABS = [stroke(16, 85.89, 95.3, 276.94, 95.3, 0.87), stroke(17, 85.89, 114.65, 276.94, 114.65, 0.55),
            stroke(19, 85.89, 161.09, 276.94, 161.09, 0.87)]


def math_rows(formula: list[Word]) -> list[Word]:
    """sqrtcell's table, its second row's formula `formula`."""
    return [sans("Name", 91.87, 118.33, 99.84, 108.37), sans("Formula", 148.72, 185.61, 99.84, 108.37),
            sans("Complexity", 220.42, 270.85, 99.84, 108.37),
            sans("Quadratic", 91.87, 136.73, 119.03, 127.55), ("ax", "CMSSI10", 10.909, 148.73, 159.0, 119.03, 129.94, 127.55),
            ("O", "CMSSI10", 10.909, 220.47, 228.5, 119.03, 129.94, 127.55), sans("(1)", 229.34, 243.26, 119.03, 127.55),
            sans("Root", 91.87, 114.06, 132.58, 141.1), *formula,
            ("O", "CMSSI10", 10.909, 220.49, 228.51, 132.58, 143.49, 141.1), sans("(log)", 229.34, 259.13, 132.58, 141.1),
            sans("Norm", 91.87, 117.12, 146.13, 154.65), ("v", "CMSSI10", 10.909, 154.19, 159.22, 146.13, 157.04, 154.65),
            ("O", "CMSSI10", 10.909, 220.48, 228.51, 146.13, 157.04, 154.65), sans("(n)", 229.34, 243.64, 146.13, 154.65)]


def test_a_square_root_in_a_cell_is_on_its_row():
    sqrt = [("√", "CMSY10", 10.909, 148.73, 157.82, 124.5, 135.41, 133.17),
            ("x", "CMSSI10", 10.909, 157.82, 162.85, 132.58, 143.49, 141.1)]
    slide = page(math_rows(sqrt), BOOKTABS + [stroke(18, 157.82, 132.95, 163.86, 132.95, 0.44)], [])
    assert kinds(slide) == ["table/table"]
    # (was ' | √ | ' a row of its own over 'Root | x | O(log)', the bar dropped)
    assert cells(slide) == [["Name", "Formula", "Complexity"], ["Quadratic", "ax", "O(1)"], ["Root", "√x", "O(log)"],
                            ["Norm", "v", "O(n)"]]
    assert [r["y"] for r in table(slide)["rules"]] == [95.3, 114.65, 161.09]


def test_a_square_root_over_more_than_a_letter_is_bracketed():
    sqrt = [("√", "CMSY10", 10.909, 148.73, 157.82, 124.5, 135.41, 133.17),
            ("x", "CMSSI10", 10.909, 157.82, 162.85, 132.58, 143.49, 141.1),
            ("+", "CMSS10", 10.909, 165.27, 173.75, 132.58, 143.49, 141.1),
            ("1", "CMSS10", 10.909, 176.17, 181.62, 132.58, 143.49, 141.1)]
    slide = page(math_rows(sqrt), BOOKTABS + [stroke(18, 157.82, 132.95, 181.62, 132.95, 0.44)], [])
    assert cells(slide)[2][1].replace(" ", "") == "√(x+1)"


def test_an_overline_in_a_cell_keeps_the_table_a_picture():
    # (a rule along no whole cell: no Slides border draws it, and it was dropped)
    bar = [("x", "CMSSI10", 10.909, 157.82, 162.85, 132.58, 143.49, 141.1)]
    slide = page(math_rows(bar), BOOKTABS + [stroke(18, 157.82, 132.95, 163.86, 132.95, 0.44)], [])
    assert "table/table" not in kinds(slide)


def dashes(k: int, x0: float, y: float, gap: float, n: int) -> list[RawDrawing]:
    """arydshln's dashed rule from x0 at y: n dashes 3.98 pt long `gap` apart between a first
    and a last cut to half."""
    xs = [x0] + [x0 + 1.99 + gap + (3.98 + gap) * i for i in range(n + 1)]
    return [stroke(k + i, x, y, x + (1.99 if i in (0, n + 1) else 3.98), y, 0.4) for i, x in enumerate(xs)]


def test_dashed_rules_of_a_table_are_its_rules():
    # review 2's cmid.tex frame 3: `lcc` between \hline, an \hdashline under the head and a
    # \cdashline{2-3} under 'Base': 4 pt dashes 4.6 pt apart (each dash a rule along no whole
    # cell, the table was a picture)
    words = [sans("Model", 34.32, 62.7, 106.15, 114.67), sans("Acc", 75.87, 92.82, 106.15, 114.67),
             sans("F1", 109.85, 121.51, 106.15, 114.67), sans("Base", 34.32, 55.85, 120.09, 128.62),
             sans("0.81", 74.65, 94.04, 120.09, 128.62), sans("0.77", 106.0, 125.38, 120.09, 128.62),
             sans("Ours", 34.32, 55.88, 133.64, 142.17), sans("0.93", 74.65, 94.04, 133.64, 142.17),
             sans("0.90", 106.0, 125.38, 133.64, 142.17)]
    rules = [stroke(0, 28.35, 104.99, 131.39, 104.99, 0.4), stroke(1, 28.35, 146.43, 131.39, 146.43, 0.4)]
    rules += dashes(2, 28.35, 118.94, 4.6, 11)  # (28.35 to 131.39)
    rules += dashes(len(rules), 68.7, 132.88, 4.97, 6)  # (68.7 to 131.39)
    slide = page(words, rules, [])
    assert kinds(slide) == ["table/table"]
    assert cells(slide) == [["Model", "Acc", "F1"], ["Base", "0.81", "0.77"], ["Ours", "0.93", "0.90"]]
    t = table(slide)
    assert sorted(r["y"] for r in t["rules"]) == [104.99, 118.94, 146.43]  # (the \hdashline: solid)
    assert [(b["row"], b["col"], b["position"]) for b in t.get("borders", [])] == [(2, 1, "TOP"), (2, 2, "TOP")]

def incident(loose: list[tuple[str, float, float]]) -> list[Word]:
    """r_ptable's `@{}lp{0.5\\textwidth}l@{}` booktabs table, the second row's summary `loose`
    (\\footnotesize, 8.97 pt)."""
    def w(text: str, x0: float, x1: float, top: float, base: float) -> Word:
        return (text, "CMSS9", 8.966, x0, x1, top, top + 8.97, base)
    return [w("Date", 28.35, 46.84, 99.31, 106.32), w("Summary", 61.79, 97.84, 99.31, 106.32),
            w("Ticket", 226.79, 251.03, 99.31, 106.32), w("07-02", 28.35, 49.81, 115.9, 122.91),
            w("Kafka", 61.76, 84.08, 115.9, 122.91), w("partition", 88.93, 121.39, 115.9, 122.91),
            w("stuck", 126.25, 146.45, 115.9, 122.91), w("after", 151.3, 169.1, 115.9, 122.91),
            w("the", 173.95, 186.12, 115.9, 122.91), w("broker", 190.98, 214.69, 115.9, 122.91),
            w("restart", 61.8, 86.53, 126.86, 133.87), w("ING-2231", 226.83, 263.52, 115.9, 122.91),
            w("08-15", 28.35, 49.81, 137.82, 144.83), *[w(t, x0, x1, 137.82, 144.83) for t, x0, x1 in loose],
            ("com.example.Order@v12", "CMTT9", 8.966, 61.8, 160.66, 149.21, 158.18, 155.79),
            w("ING-2290", 226.83, 263.52, 137.82, 144.83)]


INCIDENT_RULES = [stroke(16, 28.35, 95.06, 263.57, 95.06, 0.87), stroke(17, 28.35, 111.82, 263.57, 111.82, 0.55),
                  stroke(18, 28.35, 161.45, 263.57, 161.45, 0.87)]


def test_a_loose_justified_line_of_a_cell_is_one_line():
    loose = [("Schema", 61.76, 91.55), ("registry", 101.23, 129.51), ("returned", 139.19, 171.24),
             ("503", 180.92, 194.72), ("for", 204.39, 214.7)]
    slide = page(incident(loose), INCIDENT_RULES, [])
    # (was 4x7: 'Schema | registry | returned | 503 | for', the head merged over five columns)
    assert cells(slide) == [["Date", "Summary", "Ticket"],
                            ["07-02", "Kafka partition stuck after the broker restart", "ING-2231"],
                            ["08-15", "Schema registry returned 503 for com.example.Order@v12", "ING-2290"]]


def test_alike_spaces_short_of_the_column_edge_are_no_loose_line():
    # the same spaces, the line ending 20 pt short of the column's widest line: no justified line
    # (the words stay apart, and so the table stays the picture it was)
    loose = [("Schema", 61.76, 91.55), ("registry", 101.23, 129.51), ("returned", 139.19, 171.24),
             ("503", 180.92, 194.72)]
    assert kinds(page(incident(loose), INCIDENT_RULES, [])) == ["image/figure"]
