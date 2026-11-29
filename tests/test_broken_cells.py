"""Table cells broken into lines by hand (makecell's \\makecell{raw\\\\pixels}, \\thead{Training\\\\data}),
on pages taken from pdflatex PDFs (beamer 11 pt, 362.83 x 272.13 pt; the geometry of the packages-8
reproducers): each such cell is one cell of several lines, written with soft breaks, and its row
one row, the cells beside it centred on its lines (`TableCells.join_broken`, ir `middle`). Every
line was a row of its own, the cells beside it \\multirow merges over them.

- booktabs, no drawing between the lines: \\thead's \\footnotesize lines stand 10.96 pt apart,
  closer than any two of the table's rows (13.55 pt), and the \\multirow{2}{*}{CNN} rows beside
  them stay two rows each;
- a |c|c| table under \\hline: the vertical rules' segments run once over both lines;
- \\cellcolor rows with vertical rules and no \\hline between rows: the segments and the shading
  run once over 'Column' and 'families';
- what stays rows: the same lines when the rules are drawn per line (two rows and a \\multirow),
  and a two-row head at the body's row pitch with nothing drawn once over it.

And in emit: a broken cell's column is as wide as its widest line, and the cells beside it are
set in the middle of their row."""

from dataclasses import replace

from beamer2slides import emit as E
from beamer2slides import ir_types
from beamer2slides.classify import classify_page
from beamer2slides.emit_model import set_table
from beamer2slides.emit_tables import lines_width_of
from beamer2slides.ir import TableElement, element_json
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float, float, float]
"""(text, font, size, x0, x1, top, bottom, baseline) as PDFium reads it."""
Line = tuple[float, float, float, float]
"""(x0, y0, x1, y1) of a stroked 0.4 pt rule."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{k}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, bottom], "dir": [1.0, 0.0], "smallcaps": False}
            for k, (text, font, size, x0, x1, top, bottom, base) in enumerate(words)]


def stroke(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y0, x1, y1], "fill": None, "stroke": "#000000",
            "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y0], [x1, y1]])]}


def rules(lines: list[Line], fills: list[tuple[float, float, float, float, str]]) -> list[RawDrawing]:
    out: list[RawDrawing] = [
        {"id": f"p0d{k}", "type": "f", "items": "re", "bbox": [x0, y0, x1, y1], "fill": color, "stroke": None,
         "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
         "path": [("re", [[x0, y0], [x1, y1]])]} for k, (x0, y0, x1, y1, color) in enumerate(fills)]
    return out + [stroke(len(fills) + k, x0, y0, x1, y1) for k, (x0, y0, x1, y1) in enumerate(lines)]


def table(words: list[Word], drawings: list[RawDrawing]) -> TableElement:
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": [],
                    "drawings": drawings, "links": [], "frame_label": None}
    slide = classify_page(raw, BODY)
    (el,) = [e for e in slide["elements"] if e["kind"] == "table"]
    assert el["kind"] == "table"
    return el


def cells(t: TableElement) -> list[list[str]]:
    return [["".join(r["text"] for r in cell) for cell in row] for row in t["cells"]]


def middle(t: TableElement) -> list[tuple[int, int]]:
    return [(r, c) for r, c in t.get("middle", [])]


def merges(t: TableElement) -> list[tuple[int, int, int, int]]:
    return [(m["row"], m["col"], m["rows"], m["cols"]) for m in t.get("merges", [])]


# t5_tables2.tex frame 1: \thead{Model} & \thead{Training\\data} & \thead{Accuracy\\(\%)} & \thead{Params}
# over \multirow{2}{*}{CNN} & ImageNet & 76.1 & 25M \\ & CIFAR & 93.4 & 11M, in booktabs.
def thead(data_base: float) -> list[Word]:
    """The head's words, its second line at `data_base` (107.18 in the PDF)."""
    mid = (96.22 + data_base) / 2
    return [("Model", "CMSS9", 8.966, 97.99, 121.94, mid - 7.01, mid + 1.96, mid),
            ("Training", "CMSS9", 8.966, 137.96, 169.54, 89.21, 98.18, 96.22),
            ("data", "CMSS9", 8.966, 145.3, 162.22, data_base - 7.01, data_base + 1.96, data_base),
            ("Accuracy", "CMSS9", 8.966, 189.63, 224.6, 89.21, 98.18, 96.22),
            ("(%)", "CMSS9", 8.966, 199.72, 214.55, data_base - 7.01, data_base + 1.96, data_base),
            ("Params", "CMSS9", 8.966, 236.61, 264.83, mid - 7.01, mid + 1.96, mid)]


BODY_ROWS: list[Word] = [
    ("CNN", "CMSS10", BODY, 97.99, 120.39, 126.82, 137.73, 135.35),
    ("ImageNet", "CMSS10", BODY, 133.91, 177.64, 120.05, 130.96, 128.57),
    ("76.1", "CMSS10", BODY, 197.42, 216.8, 120.05, 130.96, 128.57),
    ("25M", "CMSS10", BODY, 240.46, 260.92, 120.05, 130.96, 128.57),
    ("CIFAR", "CMSS10", BODY, 133.91, 163.5, 133.6, 144.51, 142.12),
    ("93.4", "CMSS10", BODY, 197.4, 216.79, 133.6, 144.51, 142.12),
    ("11M", "CMSS10", BODY, 240.45, 260.91, 133.6, 144.51, 142.12),
    ("ViT", "CMSS10", BODY, 97.99, 115.27, 159.34, 170.25, 167.87),
    ("ImageNet", "CMSS10", BODY, 133.91, 177.64, 152.56, 163.47, 161.09),
    ("81.8", "CMSS10", BODY, 197.42, 216.8, 152.56, 163.47, 161.09),
    ("86M", "CMSS10", BODY, 240.46, 260.92, 152.56, 163.47, 161.09),
    ("JFT", "CMSS10", BODY, 133.91, 152.69, 166.11, 177.02, 174.64),
    ("88.5", "CMSS10", BODY, 197.43, 216.81, 166.11, 177.02, 174.64),
    ("632M", "CMSS10", BODY, 237.76, 263.67, 166.11, 177.02, 174.64)]


def booktabs(head: list[Word], shift: float) -> TableElement:
    """The booktabs table with its body `shift` pt lower (a head at the body's pitch is taller)."""
    body = [(t, f, z, x0, x1, top + shift, bottom + shift, base + shift)
            for t, f, z, x0, x1, top, bottom, base in BODY_ROWS]
    lines = [(92.01, 81.97, 270.83, 81.97), (92.01, 115.67 + shift, 270.83, 115.67 + shift),
             (97.46, 148.29 + shift, 265.37, 148.29 + shift), (92.01, 181.08 + shift, 270.83, 181.08 + shift)]
    return table(head + body, rules(lines, []))


def test_a_thead_broken_by_hand_is_one_head_row_of_two_line_cells():
    t = booktabs(thead(107.18), 0.0)
    assert cells(t) == [["Model", "Training\x0bdata", "Accuracy\x0b(%)", "Params"],
                        ["CNN", "ImageNet", "76.1", "25M"], ["", "CIFAR", "93.4", "11M"],
                        ["ViT", "ImageNet", "81.8", "86M"], ["", "JFT", "88.5", "632M"]]
    # (were a row each: 'Model | Training | Accuracy | Params' over ' | data | (%) |')
    assert t.get("row_lines") == [2, 1, 1, 1, 1] and "wrapped" not in t
    assert middle(t) == [(0, 0), (0, 3)]  # Model and Params, centred on the head's two lines
    # (the \multirow{2}{*}{CNN} rows stand 13.55 pt apart, as every row does: rows still)
    assert merges(t) == [(1, 0, 2, 1), (3, 0, 2, 1)]


def test_a_two_row_head_at_the_rows_pitch_stays_two_rows():
    # The same words as two rows of the table (Model and Params a \multirow over them), the
    # second at the body's 13.55 pt: nothing says they are one row's lines.
    t = booktabs(thead(96.22 + 13.55), 2.59)
    assert cells(t)[:2] == [["Model", "Training", "Accuracy", "Params"], ["", "data", "(%)", ""]]
    assert "middle" not in t and merges(t)[:2] == [(0, 0, 2, 1), (0, 3, 2, 1)]


# t5_tables2.tex frame 2: |c|c| under \hline, \makecell{raw\\pixels} & label, \makecell{audio\\clip} & transcript.
HLINE_WORDS: list[Word] = [
    ("Input", "CMSSBX10", BODY, 140.31, 166.68, 142.29, 153.2, 150.82),
    ("Output", "CMSSBX10", BODY, 182.86, 218.7, 142.29, 153.2, 150.82),
    ("raw", "CMSS10", BODY, 145.44, 161.54, 156.24, 167.15, 164.77),
    ("pixels", "CMSS10", BODY, 141.04, 165.92, 169.79, 180.7, 178.32),
    ("label", "CMSS10", BODY, 190.16, 211.37, 163.03, 173.94, 171.56),
    ("audio", "CMSS10", BODY, 141.21, 165.76, 183.74, 194.65, 192.26),
    ("clip", "CMSS10", BODY, 145.65, 161.32, 197.29, 208.2, 205.81),
    ("transcript", "CMSS10", BODY, 179.04, 222.47, 190.53, 201.44, 199.06)]
WALLS = (134.13, 172.86, 228.7)


def hline_table(segments: list[tuple[float, float]]) -> TableElement:
    """The |c|c| table, its walls drawn in these segments (TeX draws one per row)."""
    lines = [(133.93, y, 228.9, y) for y in (141.14, 155.08, 182.58, 210.08)]
    lines += [(x, y0, x, y1) for y0, y1 in segments for x in WALLS]
    shade = [(134.33, 141.33, 172.66, 154.88, "#d9d9d9"), (173.06, 141.33, 228.5, 154.88, "#d9d9d9")]
    return table(HLINE_WORDS, rules(lines, shade))


def test_makecells_under_hlines_are_one_row_each():
    t = hline_table([(141.33, 154.88), (155.28, 182.38), (182.78, 209.88)])
    assert cells(t) == [["Input", "Output"], ["raw\x0bpixels", "label"], ["audio\x0bclip", "transcript"]]
    # (were 'raw | label' over 'pixels |', the label a \multirow over both)
    assert t.get("row_lines") == [1, 2, 2] and merges(t) == [] and middle(t) == [(1, 1), (2, 1)]
    assert {(b["row"], b["position"]) for b in t.get("borders", [])} == {(r, p) for r in range(3) for p in ("LEFT", "RIGHT")}


def test_lines_whose_walls_are_drawn_line_by_line_stay_rows():
    # \multirow{2}{*}{label} beside raw and pixels in two rows: TeX draws each row's walls.
    t = hline_table([(141.33, 154.88), (155.28, 168.83), (168.83, 182.38), (182.78, 196.33), (196.33, 209.88)])
    assert cells(t)[1:3] == [["raw", "label"], ["pixels", ""]]
    assert "middle" not in t and (1, 1, 2, 1) in merges(t)


# t1_tables.tex frame 4: |l|c|c|c| with \cellcolor cells, \hline under the head only, and
# \makecell{Column\\families} & yes & no & no as the last row.
FEATURE_WORDS: list[Word] = [
    ("Feature", "SFSS1095", BODY, 17.29, 51.13, 97.8, 108.71, 106.42),
    ("Engine", "SFSS1095", BODY, 135.26, 165.63, 91.02, 101.93, 99.64),
    ("RocksDB", "SFSS1095", BODY, 86.37, 128.31, 104.57, 115.48, 113.19),
    ("LMDB", "SFSS1095", BODY, 140.7, 170.98, 104.57, 115.48, 113.19),
    ("SQLite", "SFSS1095", BODY, 183.36, 214.52, 104.57, 115.48, 113.19),
    ("Transactions", "SFSS1095", BODY, 17.29, 73.95, 118.52, 129.43, 127.14),
    ("yes", "SFSS1095", BODY, 100.54, 114.15, 118.52, 129.43, 127.14),
    ("yes", "SFSS1095", BODY, 149.04, 162.65, 118.52, 129.43, 127.14),
    ("yes", "SFSS1095", BODY, 192.14, 205.75, 118.52, 129.43, 127.14),
    ("Compression", "SFSS1095", BODY, 17.29, 73.76, 132.07, 142.98, 140.69),
    ("yes", "SFSS1095", BODY, 100.54, 114.15, 132.07, 142.98, 140.69),
    ("no", "SFSS1095", BODY, 150.36, 161.33, 132.07, 142.98, 140.69),
    ("partial", "SFSS1095", BODY, 184.77, 213.11, 132.07, 142.98, 140.69),
    ("Column", "SFSS1095", BODY, 24.66, 59.24, 145.62, 156.53, 154.24),
    ("families", "SFSS1095", BODY, 25.1, 58.79, 159.17, 170.08, 167.79),
    ("yes", "SFSS1095", BODY, 100.54, 114.15, 152.41, 163.32, 161.03),
    ("no", "SFSS1095", BODY, 150.36, 161.33, 152.41, 163.32, 161.03),
    ("no", "SFSS1095", BODY, 193.47, 204.44, 152.41, 163.32, 161.03)]
GREEN, RED, ORANGE = "#bfffbf", "#ffbfbf", "#ffdfbf"
CELL_X = ((80.4, 134.32), (134.72, 176.99), (177.39, 220.53))


def test_a_makecell_among_shaded_rows_with_no_hline_between_is_one_row():
    rows = [(117.66, 131.2, (GREEN, GREEN, GREEN)), (131.2, 144.75, (GREEN, RED, ORANGE)),
            (144.75, 171.85, (GREEN, RED, RED))]
    shade = [(x0, y0, x1, y1, color) for y0, y1, colors in rows for (x0, x1), color in zip(CELL_X, colors)]
    lines = [(10.91, 89.96, 220.93, 89.96), (80.4, 103.91, 220.93, 103.91), (10.91, 117.46, 220.93, 117.46),
             (10.91, 172.05, 220.93, 172.05)]
    lines += [(x, 90.16, x, 103.71) for x in (11.11, 80.2, 220.73)]
    lines += [(x, y0, x, y1) for y0, y1 in ((103.71, 117.26), (117.66, 131.2), (131.2, 144.75), (144.75, 171.85))
              for x in (11.11, 80.2, 134.52, 177.19, 220.73)]
    t = table(FEATURE_WORDS, rules(lines, shade))
    assert cells(t)[2:] == [["Transactions", "yes", "yes", "yes"], ["Compression", "yes", "no", "partial"],
                            ["Column\x0bfamilies", "yes", "no", "no"]]
    assert middle(t) == [(4, 1), (4, 2), (4, 3)] and t.get("row_lines") == [1, 1, 1, 1, 2]
    # (the head's \multirow{2}{*}{Feature} rows have walls of their own and a \cline between)
    assert cells(t)[:2] == [["Feature", "", "Engine", ""], ["", "RocksDB", "LMDB", "SQLite"]]
    assert [f["color"] for f in t.get("fills", []) if f["row"] == 4] == [GREEN, RED, RED]


def test_emit_sizes_a_broken_cell_by_its_widest_line_and_centres_its_neighbours():
    t = hline_table([(141.33, 154.88), (155.28, 182.38), (182.78, 209.88)])
    fonts, scale = E.FontMapper(), E.SLIDE_W / W
    el = element_json(t)
    typed = ir_types.parse_element(el, "the table")
    assert isinstance(typed, ir_types.TableElement)
    (run,) = set_table(typed).cells[1][0]
    assert run.text == "raw\x0bpixels"
    # ('pixels', not 'raw pixels': Slides breaks at the soft break whatever its column's width)
    assert lines_width_of([run], scale, fonts) == lines_width_of([replace(run, text="pixels")], scale, fonts)
    reqs = E.table_requests(el, "s", "o", scale, fonts, True, W, None)
    centred = [where.get("location") for r in reqs for b in [r.get("updateTableCellProperties")]
               if b is not None and b["tableCellProperties"].get("contentAlignment") == "MIDDLE"
               for where in [b.get("tableRange", {})]]
    assert centred == [{"rowIndex": 1, "columnIndex": 1}, {"rowIndex": 2, "columnIndex": 1}]
    texts = [b["text"] for r in reqs for b in [r.get("insertText")] if b is not None]
    assert "raw\x0bpixels" in texts and "audio\x0bclip" in texts
    pptx = E.pptx_table(el, scale, fonts, W)
    assert pptx["middle"] == [[1, 1], [2, 1]]


def test_the_middle_cells_round_trip_through_the_ir():
    t = element_json(hline_table([(141.33, 154.88), (155.28, 182.38), (182.78, 209.88)]))
    typed = ir_types.parse_element(t, "the table")
    assert isinstance(typed, ir_types.TableElement) and typed.middle == ((1, 1), (2, 1))
    assert ir_types.element_json(typed) == t


def test_lines_with_words_in_every_column_stay_rows_whatever_wall_runs_over_them():
    # 'raw | label' over 'pixels | tag' under one wall: rows of their own (a longtable's side
    # rules overlap from row to row, one segment over two rows' baselines, test_tiny_body_deck)
    words = [w for w in HLINE_WORDS if w[0] != "label"] + [
        ("label", "CMSS10", BODY, 190.16, 211.37, 156.24, 167.15, 164.77),
        ("tag", "CMSS10", BODY, 194.0, 208.0, 169.79, 180.7, 178.32)]
    lines = [(133.93, y, 228.9, y) for y in (141.14, 155.08, 182.58, 210.08)]
    lines += [(x, y0, x, y1) for y0, y1 in [(141.33, 154.88), (155.28, 182.38), (182.78, 209.88)] for x in WALLS]
    t = table(words, rules(lines, []))
    assert cells(t)[1:] == [["raw", "label"], ["pixels", "tag"], ["audio\x0bclip", "transcript"]]
    assert middle(t) == [(3, 1)]  # (audio and clip beside one transcript: still one row)


# codereview9 jb2.tex: booktabs rows of their own set closer than the table's other rows.
def records(task_base: list[float], rule_ys: tuple[float, float, float]) -> TableElement:
    """Task | Owner | Due over Write | Ann | May, Review | Bob | (empty) and more rows, each on
    its baseline; booktabs rules at rule_ys."""
    rows = [("Task", "Owner", "Due"), ("Write", "Ann", "May"), ("Review", "Bob", ""), ("Ship", "Carl", "June"),
            ("Plan", "Dora", "July"), ("Test", "Eve", "Aug")]
    xs = ((34.32, 6.4), (78.09, 5.4), (119.71, 5.5))  # (x0, pt per character)
    words: list[Word] = [(text, "CMSS10", BODY, x0, x0 + per * len(text), base - 8.53, base + 2.38, base)
                         for (row, base) in zip(rows, task_base) for text, (x0, per) in zip(row, xs) if text]
    top, mid, bottom = rule_ys
    return table(words, rules([(28.35, y, 147.01, y) for y in (top, mid, bottom)], []))


def test_records_closer_than_the_tables_other_rows_stay_rows():
    # Every row ends in \\[6pt] but Write's: Write and Review 13.55 pt apart (1.24 em, a
    # \baselineskip), the others 19.53. Review's empty Due was read as a broken cell's neighbour.
    t = records([90.36, 109.54, 123.09, 142.62, 162.14, 181.67], (77.28, 96.63, 188.11))
    assert cells(t)[1:3] == [["Write", "Ann", "May"], ["Review", "Bob", ""]] and "middle" not in t
    # \arraystretch 1.4 with one \\[-4pt]: 14.99 pt (1.37 em) among 18.96 pt rows
    t = records([97.5, 122.1, 137.09, 156.05, 175.02], (80.63, 105.4, 183.09))
    assert cells(t)[1:3] == [["Write", "Ann", "May"], ["Review", "Bob", ""]] and "middle" not in t


def test_a_multirow_centred_over_a_left_column_keeps_its_centring_in_the_joined_row():
    # \thead{Deliverable} beside \thead{Due\\month} (\footnotesize lines 1.0 em apart in 10.91 pt
    # rows 13.55 apart), over a left column: the head row is one row, Deliverable a cell of it
    # set centred over its column as it was as a \multirow
    def w(text: str, x0: float, base: float, size: float) -> Word:
        return (text, "CMSS10", size, x0, x0 + 0.46 * size * len(text), base - 0.78 * size, base + 0.22 * size, base)
    small = 8.966
    words = [w("No.", 57.3, 101.7, small), w("Deliverable", 155.1, 101.7, small), w("Due", 300.0, 96.22, small),
             w("month", 300.0, 107.18, small)]
    for b, (no, what, due) in zip((128.57, 142.12, 155.67), (("D3.1", "Data harmonisation report", "M6"),
                                                             ("D3.2", "Open source aggregation library", "M12"),
                                                             ("D3.3", "Privacy accounting paper", "M18"))):
        words += [w(no, 55.0, b, BODY), w(what, 100.0, b, BODY), w(due, 300.0, b, BODY)]
    t = table(words, rules([(50.0, y, 330.0, y) for y in (82.0, 115.67, 162.0)], []))
    assert cells(t)[0] == ["No.", "Deliverable", "Due\x0bmonth"]
    assert middle(t) == [(0, 0), (0, 1)] and t["columns"][1].get("centred") == [0]
    assert t["columns"][1]["align"] == "left"


def test_a_tabularx_cell_tex_wrapped_is_a_wrapped_cell_not_a_hand_broken_one():
    # jb.tex: |l|X| under \hline, its X cell's first line out to the column's edge under the
    # row's one wall: TeX's wrap, written as a wrapped cell Slides wraps again (no soft break);
    # \makecell[l]{Line one\\Line two} beside 'Third' stays a hand break.
    first = "A long explanation that wraps onto a second line in the".split()
    xs = [73.26, 84.21, 107.03, 162.53, 184.96, 214.86, 239.02, 247.93, 282.2, 301.55, 313.47]
    ends = [80.52, 103.35, 158.84, 181.27, 211.17, 235.33, 244.26, 278.52, 297.87, 309.78, 327.88]
    words: list[Word] = [("Key", "CMSS10", BODY, 34.72, 52.17, 95.15, 106.06, 103.67)]
    words += [(t, "CMSS10", BODY, x0, x1, 95.15, 106.06, 103.67) for t, x0, x1 in zip(first, xs, ends)]
    words += [(t, "CMSS10", BODY, x0, x1, 108.7, 119.61, 117.22) for t, x0, x1 in
              [("X", 73.26, 80.52), ("column", 84.16, 116.97), ("of", 120.61, 129.4), ("the", 133.03, 147.44),
               ("table.", 151.07, 176.34)]]
    words += [("Other", "CMSS10", BODY, 34.72, 60.88, 122.65, 133.55, 131.17),
              ("Short.", "CMSS10", BODY, 73.26, 100.77, 122.65, 133.55, 131.17),
              ("Third", "CMSS10", BODY, 34.72, 59.72, 143.38, 154.29, 151.91),
              ("Line", "CMSS10", BODY, 73.26, 92.23, 136.59, 147.5, 145.12),
              ("one", "CMSS10", BODY, 95.86, 111.79, 136.59, 147.5, 145.12),
              ("Line", "CMSS10", BODY, 73.26, 92.23, 150.14, 161.05, 158.67),
              ("two", "CMSS10", BODY, 95.86, 112.11, 150.14, 161.05, 158.67)]
    lines = [(28.35, y, 334.49, y) for y in (93.99, 121.49, 135.44, 162.93)]
    lines += [(x, y0, x, y1) for y0, y1 in ((94.19, 121.29), (121.69, 135.24), (135.63, 162.73))
              for x in (28.55, 67.08, 334.29)]
    t = table(words, rules(lines, []))
    assert cells(t) == [["Key", "A long explanation that wraps onto a second line in the X column of the table."],
                        ["Other", "Short."], ["Third", "Line one\x0bLine two"]]
    assert [(r, c) for r, c, _ in t.get("wrapped", [])] == [(0, 1)] and middle(t) == [(2, 0)]
