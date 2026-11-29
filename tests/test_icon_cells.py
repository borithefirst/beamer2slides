"""A status table whose cells hold an icon and a word, and a table with a legend line of icons
under it, on pages taken from pdflatex PDFs (beamer 11 pt, 362.83 x 272.13 pt, and metropolis
10 pt 16:9, 453.54 x 255.12 pt; the review's reproducers r_statusicon and r_alt, trimmed to the
table):

- fontawesome5's `\\faCheckCircle\\ done` reads U+FFFD and a word half an em after it. The table
  was refused for it (the engtalk-1 fix kept only an icon alone in its cell): one picture of the
  whole status table. The icon is now a hole in its cell's text (`classify_tables.icon_cell`):
  Roboto Mono no-break spaces as wide as the icon and the gap to its word, under the icon's
  picture, which emit moves to where Slides sets the cell (`emit_tables.cell_picture_shifts`).
- `\\ok\\ good \\quad \\warn\\ acceptable` one line under a table: the legend's icons, 1 pt below
  the bottom rule, joined the table's rules in one figure region, which table_from's last test
  read as a graphic the table grows over - though Slides' table is shorter than the PDF's, the
  test's box upside down. Read, the region left a picture of the whole table over it
  (`FiguresMixin.beside_tables`)."""

from collections.abc import Sequence

import pytest

from beamer2slides import classify_tables, ir
from beamer2slides.classify import classify_page
from beamer2slides.emit_metrics import PAD_X, SLIDE_W, FontMapper
from beamer2slides.emit_model import table_of as set_table_of
from beamer2slides.emit_tables import TABLE_CELL_PAD, cell_picture_shifts, table_layout_of, table_requests
from beamer2slides.emit_widths import held_width_of
from beamer2slides.google_types import slides_json
from beamer2slides.json_types import JsonObject
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

from .json_reads import jat, jint, jstr

W, H = 362.83, 272.13
Word = tuple[str, str, float, float, float, float, float, float]
"""(text, font, size, x0, x1, top, bottom, baseline)."""
FA = "FontAwesome5Free-Solid"


def spans(words: Sequence[Word], color: str) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": color, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, bottom], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, bottom, base) in enumerate(words)]


def rule(k: int, x0: float, x1: float, y: float, width: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def page(words: Sequence[Word], drawings: list[RawDrawing], size: tuple[float, float], body: float) -> ir.Slide:
    raw: RawPage = {"index": 0, "label": "1", "size": [size[0], size[1]], "spans": spans(words, "#000000"),
                    "images": [], "drawings": drawings, "links": [], "frame_label": None}
    return classify_page(raw, body)


def kinds(slide: ir.Slide) -> list[str]:
    return sorted(f"{e['kind']}/{e.get('role')}" for e in slide["elements"])


def table_of(slide: ir.Slide) -> ir.TableElement:
    return next(e for e in slide["elements"] if e["kind"] == "table")


def cell_texts(slide: ir.Slide) -> list[list[str]]:
    """Each cell's text, a hole as [its width]."""
    return [["".join(f"[{r['hole']:.1f}]" if r.get("hole") else r["text"] for r in cell) for cell in row]
            for row in table_of(slide)["cells"]]


def rows(status: Sequence[Word]) -> list[Word]:
    """r_statusicon's head and first two columns, and its third column's words `status`."""
    head = [("Workstream", "CMSS10", 10.909, 94.99, 149.77, 99.82, 110.73, 108.34),
            ("Owner", "CMSS10", 10.909, 161.71, 191.38, 99.82, 110.73, 108.34),
            ("Status", "CMSS10", 10.909, 203.34, 232.32, 99.82, 110.73, 108.34)]
    first = [("SDK", 94.99, 116.49, 0), ("v2", 120.13, 130.61, 0), ("Maria", 161.76, 187.78, 0),
             ("Flink", 94.99, 117.34, 1), ("jobs", 120.98, 139.14, 1), ("Wei", 161.7, 179.14, 1),
             ("Runbooks", 94.99, 139.94, 2), ("Tom", 161.72, 182.34, 2)]
    tops = [(119.0, 129.91, 127.53), (132.61, 143.52, 141.14), (146.16, 157.07, 154.69)]
    return head + [(t, "CMSS10", 10.909, x0, x1, *tops[r]) for t, x0, x1, r in first] + list(status)


def status(cells: Sequence[tuple[str, str, float, float]], row: Sequence[int]) -> list[Word]:
    """Status words (text, font, x0, x1) on the rows `row`: an icon's box is the font's, an
    em high from 1 pt above the words' tops."""
    tops = [(119.0, 129.91, 127.53), (132.61, 143.52, 141.14), (146.16, 157.07, 154.69)]
    return [(t, f, 10.909, x0, x1, *((tops[r][0] - 1.02, tops[r][1] - 1.02, tops[r][2]) if f == FA else tops[r]))
            for (t, f, x0, x1), r in zip(cells, row)]


# \faCheckCircle\ done, \faExclamationTriangle\ at risk, \faTimesCircle\ not started in an `l`
# column; the triangle is wider, and the word space after it is in the words' span
LEFT = status([("�", FA, 203.42, 214.33), ("done", "CMSS10", 217.96, 239.52),
               ("�", FA, 203.42, 216.18), (" at", "CMSS10", 216.18, 228.5), ("risk", "CMSS10", 232.13, 247.95),
               ("�", FA, 203.42, 214.33), ("not", "CMSS10", 217.96, 232.98), ("started", "CMSS10", 236.62, 267.81)],
              [0, 0, 1, 1, 1, 2, 2, 2])
# the same in a `c` column
CENTRED = status([("�", FA, 217.57, 228.48), ("done", "CMSS10", 232.12, 253.67),
                  ("�", FA, 213.34, 226.11), (" at", "CMSS10", 226.11, 238.43), ("risk", "CMSS10", 242.06, 257.88),
                  ("�", FA, 203.42, 214.33), ("not", "CMSS10", 217.96, 232.99), ("started", "CMSS10", 236.62, 267.81)],
                 [0, 0, 1, 1, 1, 2, 2, 2])
# done \faCheckCircle\ today: an icon between words
BETWEEN = status([("done", "CMSS10", 203.06, 224.61), ("�", FA, 228.31, 239.22), ("today", "CMSS10", 242.86, 268.14),
                  ("at", "CMSS10", 203.02, 212.2), ("�", FA, 215.92, 228.68), (" risk", "CMSS10", 228.68, 247.65),
                  ("not", "CMSS10", 203.05, 218.07), ("�", FA, 221.77, 232.68), ("started", "CMSS10", 236.31, 267.49)],
                 [0, 0, 0, 1, 1, 1, 2, 2, 2])
BOOKTABS = [rule(16, 94.99, 267.84, 95.27, 0.87), rule(17, 94.99, 267.84, 114.62, 0.55),
            rule(18, 94.99, 267.84, 161.13, 0.87)]


def status_page(words: Sequence[Word]) -> ir.Slide:
    return page(rows(words), BOOKTABS, (W, H), 10.909)


def test_an_icon_beside_its_word_is_a_hole_in_its_cell():
    slide = status_page(LEFT)
    assert kinds(slide) == ["image/icon"] * 3 + ["table/table"]  # was one picture of the whole table
    # (the hole reaches the word: icon and gap; a space the word's span starts with stays its own)
    assert [row[2] for row in cell_texts(slide)] == ["Status", "[14.5]done", "[12.8] at risk", "[14.5]not started"]
    hole = table_of(slide)["cells"][1][2][0]
    assert hole.get("hole_x0") == 203.42 and hole["text"] == " "
    icons = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["spans"] for e in icons] == [["p0s11"], ["p0s13"], ["p0s16"]]
    assert not {"p0s11", "p0s13", "p0s16"} & set(table_of(slide)["spans"])
    assert slide["left_in_background"] == []


def test_an_icon_in_a_centred_cell_is_a_hole_too():
    slide = status_page(CENTRED)
    assert kinds(slide) == ["image/icon"] * 3 + ["table/table"]
    assert table_of(slide)["columns"][2]["align"] == "center"
    assert [row[2] for row in cell_texts(slide)][1:] == ["[14.6]done", "[12.8] at risk", "[14.5]not started"]


def test_an_icon_between_words_keeps_the_table_a_picture():
    assert "table/table" not in kinds(status_page(BETWEEN))


def test_a_math_glyph_with_no_unicode_beside_words_still_keeps_the_table_a_picture():
    cmex = [(t, "CMEX10" if f == FA else f, z, x0, x1, top, bottom, base) for t, f, z, x0, x1, top, bottom, base in LEFT]
    assert "table/table" not in kinds(status_page(cmex))


def requests_of(slide: ir.Slide) -> list[JsonObject]:
    return [slides_json(q) for q in table_requests(
        ir.element_json(table_of(slide)), "s", "t", SLIDE_W / W, FontMapper(), True, W, None)]


def at_cell(q: JsonObject, kind: str) -> tuple[int, int]:
    return jint(q, kind, "cellLocation", "rowIndex"), jint(q, kind, "cellLocation", "columnIndex")


def test_emit_writes_an_icons_hole_as_roboto_mono_no_break_spaces():
    reqs = requests_of(status_page(LEFT))
    inserted = {at_cell(q, "insertText"): jstr(q, "insertText", "text") for q in reqs if "insertText" in q}
    assert inserted[(1, 2)] == "\xa0\xa0\xa0done" and inserted[(2, 2)] == "\xa0\xa0 at risk"
    styles = [q for q in reqs if "updateTextStyle" in q and at_cell(q, "updateTextStyle") == (1, 2)]
    assert jat(styles[0], "updateTextStyle", "style", "fontFamily") == "Roboto Mono"
    assert jat(styles[0], "updateTextStyle", "textRange", "endIndex") == 3
    assert jat(styles[1], "updateTextStyle", "style", "fontFamily") != "Roboto Mono"


@pytest.mark.parametrize("words", [LEFT, CENTRED], ids=["left", "centred"])
def test_an_icons_picture_moves_onto_its_hole_as_slides_sets_the_cell(words: Sequence[Word]):
    slide = status_page(words)
    scale = SLIDE_W / W
    fonts = FontMapper()
    shifts = cell_picture_shifts([ir.element_json(e) for e in slide["elements"]], scale, fonts, W)
    table = set_table_of(ir.element_json(table_of(slide)))
    lay = table_layout_of(table, scale, fonts, True, W)
    assert abs(lay.dx) > 1  # (the table grew in Slides and moved to stay centred on the page)
    for e in slide["elements"]:
        if e["kind"] != "image":
            continue
        r = next(r for r, y in enumerate(table.row_baselines) if e["bbox"][1] <= y <= e["bbox"][3])
        runs = lay.cells[r][2]
        width = held_width_of(runs, scale, fonts)
        assert width is not None
        # where Slides starts the cell's text, the hole first: the PDF's start moved with the
        # table in a flush column, the middle of the column as Slides has it less half the text
        start = table.columns[2].x0 + lay.dx + (TABLE_CELL_PAD - PAD_X) / scale \
            if table.columns[2].align == "left" else (lay.bounds[2] + lay.bounds[3]) / 2 - width / scale / 2
        assert abs(e["bbox"][0] + 0.5 + shifts.get(e["id"], 0.0) - start) < 0.05


# r_alt: a metropolis tabularx of options against three columns of status icons, and under it
# the legend `\ok\ good \quad \warn\ acceptable \quad \bad\ blocking`
ALT_W, ALT_H = 453.54, 255.12
SS9, SS8 = "SFSS0900", "SFSS0800"


def alt_words(legend: bool) -> list[Word]:
    base = [97.65, 115.4, 128.0, 140.6, 153.2]
    cells = [["Option", "Notes", "Latency", "Cost", "Ops"],
             ["Spark micro-batch", "Reuses current jobs; 1-min triggers", "i", "i", "i"],
             ["Flink + Kafka", "Native streaming, 2PC sinks", "i", "i", "i"],
             ["Managed (Kinesis)", "Vendor lock-in, shard limits", "i", "i", "i"],
             ["Do nothing", "Keeps missing SLA", "i", "i", "i"]]
    xs = [28.35, 112.35, 348.9, 384.5, 413.2]
    out: list[Word] = []
    for r, row in enumerate(cells):
        y = base[r]
        for c, text in enumerate(row):
            if text == "i":
                out.append(("�", FA, 8.966, xs[c], xs[c] + 8.97, y - 7.85, y + 1.12, y))
            else:
                x = 28.35 if c == 0 else 112.35 if c == 1 else [338.82, 380.71, 409.99][c - 2]
                for word in text.split(" "):
                    w = 4.4 * len(word)
                    out.append((word, SS9, 8.966, x, x + w, y - 7.08, y + 1.89, y))
                    x += w + 3.07
    if legend:
        out += [("�", FA, 7.97, 28.35, 36.32, 160.55, 168.52, 167.52), ("good", SS8, 7.97, 39.14, 56.67, 161.26, 169.23, 167.52),
                ("�", FA, 7.97, 67.97, 77.29, 160.55, 168.52, 167.52),
                ("acceptable", SS8, 7.97, 79.76, 116.74, 161.26, 169.23, 167.52),
                ("�", FA, 7.97, 128.05, 136.02, 160.55, 168.52, 167.52),
                ("blocking", SS8, 7.97, 138.84, 168.2, 161.26, 169.23, 167.52)]
    return out


ALT_RULES = [rule(5, 28.35, 425.2, 85.55, 0.8), rule(6, 28.35, 425.2, 103.45, 0.5), rule(7, 28.35, 425.2, 159.15, 0.8)]


@pytest.mark.parametrize("legend", [False, True], ids=["alone", "legend under it"])
def test_a_table_with_a_legend_of_icons_under_it_stays_a_table(legend: bool):
    slide = page(alt_words(legend), ALT_RULES, (ALT_W, ALT_H), 8.966)
    assert "table/table" in kinds(slide)
    assert "image/figure" not in kinds(slide)  # (was the whole table, or a picture of it over it)
    assert len(table_of(slide)["cells"]) == 5


def test_a_table_slides_would_grow_over_the_words_under_it_is_still_a_picture(monkeypatch: pytest.MonkeyPatch):
    # `\small Table 1: the caption right under it` 1.4 pt under the bottom rule
    caption = [(t, "CMSS10", 9.963, x0, x1, 162.5, 172.46, 170.29) for t, x0, x1 in [
        ("Table", 109.48, 132.14), ("1:", 135.46, 143.2), ("the", 147.63, 160.79), ("caption", 164.11, 194.55),
        ("right", 197.87, 217.35), ("under", 220.67, 243.91), ("it", 247.24, 253.2)]]
    words = rows(LEFT) + caption
    assert kinds(page(words, BOOKTABS, (W, H), 10.909)) == ["image/icon"] * 3 + ["table/table", "text/body"]
    # (Slides' table 4 pt taller than the PDF's frame: it would end over the caption)
    real = classify_tables.slides_bottom

    def taller(baselines: list[float], heights: list[float], row_lines: list[int], size: float, page_w: float) -> float:
        return max(real(baselines, heights, row_lines, size, page_w), 161.13 + 1 + 4)
    monkeypatch.setattr(classify_tables, "slides_bottom", taller)
    assert kinds(page(words, BOOKTABS, (W, H), 10.909)) == ["image/figure", "text/body"]
