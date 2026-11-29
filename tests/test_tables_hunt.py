"""Tables on synthetic pages, from the visual hunt: shaded grids with no rules, a heatmap under one
\\hline, white stripes on an off-white theme, \\multirow heads, double vertical rules, wrapped
p{} cells (justified, several columns at once), list continuations beside each other that are no
table, and in emit a wrapped cell's column that keeps the PDF's breaks and number cells kept at
the table's size, justified X cells, centred tables and smaller multicolumn note rows."""

from collections.abc import Sequence
from typing import TypeVar

import pytest
from pptx.shapes.graphfrm import GraphicFrame

from beamer2slides import emit as E
from beamer2slides.classify import PageClassifier, Rect, Span, classify, new_span
from beamer2slides.emit_model import SetRun, table_of
from beamer2slides.emit_tables import TableLayout, pptx_table_of
from beamer2slides.emit_widths import wrap_joins_of, wrap_window_of, wrapped_width_of
from beamer2slides.fonts import font_info
from beamer2slides.google_types import part_json
from beamer2slides.ir import (
    DiagramElement, DiagramLine, Element, Family, Node, Run, TableElement, TextElement, deck_json, element_json,
    slide_of,
)
from beamer2slides.json_types import JsonObject
from beamer2slides.raw_types import DrawingType, PathItem, RawDoc, RawDrawing, RawImage, RawPage, RawSpan

from .json_reads import jint, jnum, jobj, jstr

W, H = 453.54, 255.12
SANS = "LMSans10-Regular"
SIZE = 10.0
BLACK = "#000000"
CHAR = 0.46  # em per character: Latin Modern Sans' average

T = TypeVar("T")


def some(value: T | None) -> T:
    """A value the test needs present."""
    assert value is not None
    return value


class Page:
    def __init__(self) -> None:
        self.spans: list[RawSpan] = []
        self.drawings: list[RawDrawing] = []
        self.images: list[RawImage] = []

    def span(self, text: str, x0: float, baseline: float, size: float, color: str) -> RawSpan:
        w = len(text) * CHAR * size
        s: RawSpan = {"id": f"p0s{len(self.spans)}", "text": text, "font": SANS, "size": size, "color": color,
                      "alpha": 255, "origin": [x0, baseline],
                      "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
                      "dir": [1.0, -0.0], "smallcaps": False}
        self.spans.append(s)
        return s

    def text(self, text: str, x0: float, baseline: float) -> RawSpan:
        """A span at the body size, in black."""
        return self.span(text, x0, baseline, SIZE, BLACK)

    def sized_words(self, text: str, x0: float, baseline: float, size: float) -> float:
        """A line of words a word space apart, one span each; returns where it ends."""
        for word in text.split():
            x0 = self.span(word, x0, baseline, size, BLACK)["bbox"][2] + 0.33 * size
        return x0 - 0.33 * size

    def words(self, text: str, x0: float, baseline: float) -> float:
        """`sized_words` at the body size."""
        return self.sized_words(text, x0, baseline, SIZE)

    def fill(self, x0: float, y0: float, x1: float, y1: float, color: str) -> None:
        self._draw("f", [("re", [[x0, y0], [x1, y1]])], fill=color, stroke=None, width=None)

    def hline(self, x0: float, x1: float, y: float, width: float) -> None:
        self._draw("s", [("l", [[x0, y], [x1, y]])], fill=None, stroke=BLACK, width=width)

    def vline(self, x: float, y0: float, y1: float, width: float) -> None:
        self._draw("s", [("l", [[x, y1], [x, y0]])], fill=None, stroke=BLACK, width=width)

    def _draw(self, type: DrawingType, path: list[PathItem], *, fill: str | None, stroke: str | None,
              width: float | None) -> None:
        pts = [p for _, ps in path for p in ps]
        self.drawings.append({
            "id": f"p0d{len(self.drawings)}", "type": type, "items": "".join(op for op, _ in path),
            "bbox": [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)],
            "fill": fill, "stroke": stroke, "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": path})

    def raw(self) -> RawPage:
        return {"index": 0, "label": "1", "size": [W, H], "spans": self.spans, "images": self.images,
                "drawings": self.drawings, "links": [], "frame_label": None}

    def elements(self) -> list[Element]:
        """The page's slide as deck.json has it (read back as the contract's classified slide)."""
        self.words("Body text that sets the size of the deck", 30, 245)
        raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": 1, "title": ""},
                       "pages": [self.raw()]}
        return slide_of(jobj(deck_json(classify(raw)), "slides", 0))["elements"]


def tables(els: Sequence[Element]) -> list[TableElement]:
    out: list[TableElement] = []
    for e in els:
        if e["kind"] == "table":
            out.append(e)
    return out


def texts(els: Sequence[Element]) -> list[TextElement]:
    out: list[TextElement] = []
    for e in els:
        if e["kind"] == "text":
            out.append(e)
    return out


def cell_texts(t: TableElement) -> list[list[str]]:
    return [[" ".join("".join(r["text"] for r in c).split()) for c in row] for row in t["cells"]]


def as_json(t: TableElement) -> JsonObject:
    """The table as emit reads it (deck.json's form: a hand-made table's tuples become lists)."""
    return element_json(t)


# ---------------------------------------------------------------- shading and fills

def shaded_grid(page: Page, colors: list[str]) -> None:
    x0, col_w, top, pitch = 60, 110, 50, 18
    rows = [["Region", "Share", "Trend"], ["North", "31", "up"], ["South", "27", "flat"], ["East", "42", "down"]]
    for i, row in enumerate(rows):
        y = top + i * pitch
        for j, word in enumerate(row):
            page.fill(x0 + j * col_w, y, x0 + (j + 1) * col_w, y + pitch, colors[i % len(colors)])
            page.words(word, x0 + j * col_w + 5, y + 13)


def test_cells_shaded_edge_to_edge_are_a_table_not_a_diagram_of_boxes():
    """\\rowcolors with no rules: every cell a filled box touching its neighbours. diagram_from
    took the boxes for nodes, the words for their labels (r2_tables_v1 slide 4)."""
    page = Page()
    shaded_grid(page, ["#c8d4e8", "#eef2f8"])
    els = page.elements()
    assert not [e for e in els if e["kind"] == "diagram"]
    (t,) = tables(els)
    assert cell_texts(t) == [["Region", "Share", "Trend"], ["North", "31", "up"], ["South", "27", "flat"], ["East", "42", "down"]]
    assert {f["color"] for f in some(t.get("fills"))} == {"#c8d4e8", "#eef2f8"}


def test_a_heatmap_under_one_hline_keeps_its_header_row():
    """A heatmap's shaded body under a single \\hline, the column heads above it unshaded: one
    wide rule is no group of table rules, and it was dropped as theme decoration."""
    page = Page()
    heads = ["Model", "A", "B", "C", "D", "E"]
    for j, word in enumerate(heads):
        page.words(word, 45 + j * 60 + 5, 60)
    page.hline(45, 45 + 6 * 60, 65, 0.4)
    shades = ["#fde0dd", "#fa9fb5", "#c51b8a", "#7a0177"]
    for i, name in enumerate(["M1", "M2", "M3"]):
        y = 65 + i * 18
        page.words(name, 50, y + 13)
        for j in range(1, 6):
            page.fill(45 + j * 60, y, 45 + (j + 1) * 60, y + 18, shades[(i + j) % 4])
            page.words(f"0.{i}{j}", 45 + j * 60 + 5, y + 13)
    (t,) = tables(page.elements())
    assert cell_texts(t)[0] == heads
    assert len(t["cells"]) == 4


def test_white_stripes_on_an_off_white_page_are_kept():
    """metropolis' page is #fafafa: a \\rowcolors stripe in white is a fill of its own, not the
    page showing through (r2_tables_v3 slide 6)."""
    page = Page()
    page.fill(0, 0, W, H, "#fafafa")
    shaded_grid(page, ["#ffffff", "#e0e0e0"])
    (t,) = tables(page.elements())
    assert "#ffffff" in {f["color"] for f in some(t.get("fills"))}


# ---------------------------------------------------------------- rows and rules

def ruled_table(page: Page, rows: Sequence[Sequence[tuple[float, str]]], baselines: Sequence[float], x1: float) -> None:
    """Booktabs rules from x = 50 to `x1` around rows of (x, words) on their baselines."""
    x0 = 50
    page.hline(x0, x1, baselines[0] - 12, 0.8)
    page.hline(x0, x1, baselines[0] + 4, 0.5)
    page.hline(x0, x1, baselines[-1] + 5, 0.8)
    for row, b in zip(rows, baselines):
        for x, words in row:
            page.words(words, x, b)


def test_a_multirow_head_halfway_between_widely_spaced_rows_is_merged():
    """\\multirow{2}{*}{9:00} in rows 1.6 em apart: the head sits 0.8 em from each of its rows,
    more than the 0.75 em the halfway test allowed, and came out as a row of its own."""
    page = Page()
    rows = [[(55, "Time"), (150, "Talk"), (300, "Room")],
            [(150, "Opening words"), (300, "Hall A")],
            [(55, "9:00")],
            [(150, "Keynote on reefs"), (300, "Hall A")],
            [(55, "10:30"), (150, "Coffee"), (300, "Foyer")]]
    ruled_table(page, rows, [70, 90, 98, 106, 122], 400)
    (t,) = tables(page.elements())
    assert len(t["cells"]) == 4
    assert any(m["row"] == 1 and m["col"] == 0 and m["rows"] == 2 for m in some(t.get("merges")))
    assert cell_texts(t)[1][0] == "9:00"


def test_a_double_vertical_rule_is_one_border():
    """{l||r|r}: two vertical rules 2 pt apart at one column boundary; the second was taken for a
    rule in the middle of a cell and the table refused (r2_tables_v3 slide 4)."""
    page = Page()
    xs, top, pitch = [50, 150, 250, 350], 50, 18
    rows = [["Team", "Won", "Lost"], ["Owls", "12", "3"], ["Hawks", "9", "6"], ["Crows", "4", "11"]]
    for i, row in enumerate(rows):
        for j, word in enumerate(row):
            page.words(word, xs[j] + 6, top + i * pitch + 13)
    bottom = top + len(rows) * pitch
    for i in range(len(rows) + 1):
        page.hline(xs[0], xs[-1], top + i * pitch, 0.4)
    for x in xs:
        page.vline(x, top, bottom, 0.4)
    page.vline(xs[1] - 2, top, bottom, 0.4)
    els = page.elements()
    (t,) = tables(els)
    assert cell_texts(t) == rows


# ---------------------------------------------------------------- heads and alignment

def alignments(t: TableElement) -> dict[tuple[int, int], tuple[str, float, float]]:
    """(row, col) -> (alignment, indent start, indent end) as table_requests writes them."""
    reqs = E.table_requests(as_json(t), "s", "o", E.SLIDE_W / W, E.FontMapper(), True, W, None)
    out: dict[tuple[int, int], tuple[str, float, float]] = {}
    for r in reqs:
        u = r.get("updateParagraphStyle")
        if not u:
            continue
        style = jobj(part_json(u, "updateParagraphStyle"), "style")
        if "alignment" in style:
            loc = jobj(part_json(u, "updateParagraphStyle"), "cellLocation")
            out[(jint(loc, "rowIndex"), jint(loc, "columnIndex"))] = (
                jstr(style, "alignment"), jnum(style, "indentStart", "magnitude"), jnum(style, "indentEnd", "magnitude"))
    return out


def test_an_s_columns_numbers_stay_flush_right_under_a_wider_centred_head():
    """siunitx: numbers of different widths set flush right under a head centred over them and
    wider. The column read 'center' from all its cells, and every number came out centred - the
    shorter one out of line (r3_univ_v3 slide 4)."""
    page = Page()
    rows = [[(55, "Name"), (154.2, "Salary [EUR]")], [(55, "Ciara"), (168, "48 200")], [(55, "Zeynep"), (168, "61 750")],
            [(55, "Nadia"), (172.6, "7 450")]]
    ruled_table(page, rows, [70, 86, 100, 114], x1=230)
    (t,) = tables(page.elements())
    col = t["columns"][1]
    assert (col["align"], col.get("head")) == ("right", "center")
    got = alignments(t)
    assert got[(0, 1)][0] == "CENTER" and {got[(r, 1)][0] for r in (1, 2, 3)} == {"END"}
    assert len({got[(r, 1)][2] for r in (1, 2, 3)}) == 1


def test_a_multirow_head_centred_over_a_left_column_stays_centred():
    """\\thead{Deliverable} beside a two-line \\makecell: a multirow head centred over the
    body's left-aligned words took the column's left edge (r2_tables_v3 slide 8). A multirow
    word flush with its column's edge keeps that edge, however near the middle of its cell."""
    page = Page()
    page.hline(50, 330, 54, 0.8)
    page.words("No.", 57.3, 71)
    page.words("Deliverable", 150.95, 71)
    page.words("Due", 300, 65)
    page.words("month", 300, 77)
    page.hline(50, 330, 80, 0.5)
    for b, (no, what, due) in zip((92, 106, 120), (("D3.1", "Data harmonisation report", "M6"),
                                                   ("D3.2", "Open source aggregation library", "M12"),
                                                   ("D3.3", "Privacy accounting paper", "M18"))):
        page.words(no, 55, b)
        page.words(what, 100, b)
        page.words(due, 300, b)
    page.hline(50, 330, 125, 0.8)
    (t,) = tables(page.elements())
    # (the \makecell's lines stand 1.2 em apart, as two rows of 10 pt type can: rows still,
    # `TableCells.join_broken` wants them closer than any row can be, or a wall drawn once)
    merges = {(m["row"], m["col"]): m for m in some(t.get("merges"))}
    assert merges[(0, 1)]["align"] == "center"
    got = alignments(t)
    assert got[(0, 1)][0] == "CENTER" and got[(0, 0)][0] == "CENTER"
    assert got[(2, 1)][0] == "START"


def test_the_cells_beside_a_multirow_keep_their_rows_top_inset():
    """{9:00} over two rows with 'WP1 status' beside it: the row holding a \\multirow got no top
    inset at all, and 'WP1 status' sat against the rule above it (r2_tables_v3 slide 7). The
    row keeps its inset; the \\multirow cell alone, centred in its rows, has none."""
    from pptx import Presentation
    page = Page()
    rows = [[(55, "Time"), (150, "Track"), (300, "Room")],
            [(150, "WP1 status"), (300, "WP2 status")],
            [(55, "9:00")],
            [(150, "WP3 status"), (300, "WP4 status")],
            [(55, "10:30"), (150, "Coffee"), (300, "Foyer")]]
    ruled_table(page, rows, [70, 90, 98, 106, 122], 400)
    (t,) = tables(page.elements())
    assert any(m["row"] == 1 and m["col"] == 0 and m["rows"] == 2 for m in some(t.get("merges")))
    scale = E.SLIDE_W / W
    lay = E.table_layout(as_json(t), scale, E.FontMapper(), imported=True, page_w=W)
    assert lay.insets[1] > 1.0  # (the space under the rule above it, as every row has)
    table = E.pptx_table(as_json(t), scale, E.FontMapper(), page_w=W)
    assert table["middle"] == [[1, 0]]
    typed = pptx_table_of(table_of(as_json(t)), scale, E.FontMapper(), W)
    prs = Presentation(E.build_pptx(W, H, [], [{"layout": "BLANK", "fill": None, "pictures": [], "tables": [typed],
                                                "templates": False}], {"color": "#ffffff"}, None))
    grid = next(s for s in prs.slides[0].shapes if isinstance(s, GraphicFrame) and s.has_table).table
    assert grid.cell(1, 0).margin_top == 0 and grid.cell(1, 1).margin_top == round(table["margins"][1][1] * E.EMU_PER_PT)


def test_a_multirow_word_flush_left_in_a_narrow_column_is_not_centred():
    """'Sparse' over two rows of a narrow left column sits near its cell's middle; it is flush
    with the column's words, so it stays flush left (r2_tables_v1 slide 3)."""
    page = Page()
    rows = [[(55, "Family"), (100, "Model"), (250, "Score")],
            [(100, "BM25"), (250, "18.7")],
            [(55, "Sparse")],
            [(100, "SPLADE"), (250, "38.0")],
            [(55, "Dense"), (100, "ANCE"), (250, "33.0")]]
    ruled_table(page, rows, [70, 86, 93, 100, 114], x1=280)
    (t,) = tables(page.elements())
    merges = {(m["row"], m["col"]): m for m in some(t.get("merges"))}
    assert merges[(1, 0)]["align"] == "left"
    assert alignments(t)[(1, 0)][0] == "START"

def test_a_justified_cell_at_a_loose_pitch_is_one_cell_of_two_lines():
    """A justified p{} cell whose lines are 1.45 em apart (\\arraystretch): the second line, lower
    case, under a line that reaches the column's edge, continues the cell (r2_tables_v3 slide 1)
    - it was read as a row of its own, its words split into columns."""
    page = Page()
    rows = [[(55, "Term"), (140, "Meaning")],
            [(55, "Reef"), (140, "a ridge of rock and coral near")],
            [(140, "the surface of the sea")],
            [(55, "Atoll"), (140, "a ring shaped reef")]]
    ruled_table(page, rows, [70, 88.5, 103, 121.5], x1=320)
    # (justified: the first line of the cell reaches the column's right edge)
    (t,) = tables(page.elements())
    assert cell_texts(t) == [["Term", "Meaning"], ["Reef", "a ridge of rock and coral near the surface of the sea"],
                             ["Atoll", "a ring shaped reef"]]
    assert t.get("row_lines") == [1, 2, 1]


def spread(page: Page, text: str, x0: float, x1: float, baseline: float) -> None:
    """A justified line: its words' spaces stretched so that it ends at x1."""
    words = text.split()
    gap = (x1 - x0 - sum(len(w) * CHAR * SIZE for w in words)) / (len(words) - 1)
    for w in words:
        x0 = page.text(w, x0, baseline)["bbox"][2] + gap


def x_column(justify: bool) -> TableElement:
    page = Page()
    page.hline(50, 275, 58, 0.8)
    page.words("Term", 55, 70)
    page.words("Meaning", 140, 70)
    page.hline(50, 275, 74, 0.5)
    for b, (name, first, last) in zip((88.5, 118), (("Reef", "a ridge of rock and coral", "near the surface"),
                                                    ("Atoll", "a ring shaped reef of coral", "round a lagoon"))):
        page.words(name, 55, b)
        if justify:
            spread(page, first, 140, 265, b)
        else:
            page.words(first, 140, b)
        page.words(last, 140, b + 14.5)
    page.hline(50, 275, 138, 0.8)
    (t,) = tables(page.elements())
    return t


def test_a_justified_x_columns_cells_are_written_justified_to_the_pdfs_edge():
    """tabularx's X cells are justified: their first lines' spaces stretched out to the column's
    edge. Written START, they came out ragged, the column 8% wider than its words (r2_tables_v1
    slide 2). JUSTIFIED now, the text room the PDF's column; ragged cells stay START."""
    t = x_column(justify=True)
    assert cell_texts(t)[1][1] == "a ridge of rock and coral near the surface"
    assert t.get("justified") == [[1, 1], [2, 1]]
    fonts, scale = E.FontMapper(), E.SLIDE_W / W
    lay = E.table_layout(as_json(t), scale, fonts, imported=True, page_w=W)
    got = alignments(t)
    assert got[(1, 1)][0] == got[(2, 1)][0] == "JUSTIFIED" and got[(0, 1)][0] == "START"
    # The table no wider than the PDF's (the column's 8% room went into widening it).
    assert sum(lay.widths) <= (275 - 50) * scale + 0.01
    want = max((265 - 140) * scale, some(lay.cell_width[(1, 1)]) + E.WRAP_MARGIN,
               some(lay.cell_width[(2, 1)]) + E.WRAP_MARGIN)
    rooms = {cell_room(t, lay, r, 1) for r in (1, 2)}
    assert len(rooms) == 1 and max(rooms) <= want + 0.01  # (one edge, the PDF's where their breaks allow)
    for r in (1, 2):
        assert lines_at(lay.cells[r][1], max(rooms), scale, fonts) == 2
    ragged = x_column(justify=False)
    assert "justified" not in ragged and alignments(ragged)[(1, 1)][0] == "START"


def test_cells_wrapping_in_two_columns_at_once_stay_their_rows():
    """Two p{} cells of one row that both wrap: their second lines make a line of two phrases
    with nothing in the first column (r2_tables_v1 slide 2), each lower case under a phrase of
    words - not a row of its own."""
    page = Page()
    rows = [[(55, "Method"), (130, "Key idea"), (270, "Main limit")],
            [(55, "BM25"), (130, "term counts with a"), (270, "no notion of synonyms")],
            [(130, "length norm"), (270, "at all")],
            [(55, "DPR"), (130, "dual encoders"), (270, "needs labels")]]
    ruled_table(page, rows, [70, 86, 98, 114], 400)
    (t,) = tables(page.elements())
    assert cell_texts(t) == [["Method", "Key idea", "Main limit"],
                             ["BM25", "term counts with a length norm", "no notion of synonyms at all"],
                             ["DPR", "dual encoders", "needs labels"]]
    assert t.get("row_lines") == [1, 2, 1]


# ---------------------------------------------------------------- no table

def test_wrapped_items_of_side_by_side_lists_are_no_plain_table():
    """Two columns of bullet lists whose items wrap at the same heights: the continuation lines,
    one short phrase in each column, lined up like the rows of a rule-less table
    (r3_layout_v1 slide 8) and were taken out of their items."""
    page = Page()
    columns = [("Hardware", [["SD cards fail first"], ["Thermal throttling", "above 70 C"]]),
               ("Network", [["Wi-Fi backhaul is", "bursty"], ["NAT timeouts kill", "idle TCP"]]),
               ("Software", [["Clock skew breaks", "windows"], ["Containers too", "heavy on Pi"]]),
               ("Process", [["Test failover weekly"], ["Log everything", "centrally"]])]
    images = page.images
    for k, (head, items) in enumerate(columns):
        x = 32.7 + 109.4 * k
        page.sized_words(head, x - 22, 102.7, 10.9)
        b = 117.6
        for lines in items:
            images.append({"id": f"p0i{len(images)}", "bbox": [x - 10.7, b - 5.6, x - 4.7, b + 0.4], "px": [6, 6]})
            for line in lines:
                page.words(line, x, b)
                b += 12.0
            b += 2.9
    els = page.elements()
    assert not tables(els)
    words = " ".join("".join(r["text"] for r in p["runs"]) for e in texts(els) for p in e["paragraphs"])
    assert "Wi-Fi backhaul is bursty" in " ".join(words.split())


def test_a_node_split_by_a_vertical_line_is_no_diagram_node():
    """A record node (or a ruled table row diagram_from took) with words on both sides of a
    vertical line crossing it: one label would run them together."""
    def sp(text: str, x0: float) -> Span:
        baseline = 100.0
        return new_span(id=text, text=text, font=SANS, size=SIZE, color="#000000",
                    rect=Rect(x0, baseline - 7.5, x0 + len(text) * 5, baseline + 2.5),
                    baseline=baseline, horizontal=True, info=font_info(SANS), link=None, drawn=False, visual=None)

    def diagram(line: DiagramLine) -> DiagramElement:
        node: Node = {"bbox": [50.0, 90.0, 250.0, 106.0], "shape": "RECTANGLE", "fill": None, "stroke": "#000000",
                      "width": 0.4, "paragraphs": [], "baselines": [], "label_w": 0.0, "text": None}
        return {"id": "p0d0", "kind": "diagram", "role": "figure", "bbox": [50.0, 80.0, 250.0, 106.0], "nodes": [node],
                "lines": [line], "spans": []}

    line: DiagramLine = {"from": [150.0, 90.0], "to": [150.0, 106.0], "arrow_from": None, "arrow_to": None,
                         "stroke": "#000000", "width": 0.4}
    elbow: DiagramLine = {**line, "via": [150.0, 80.0]}
    words = [sp("left", 60), sp("right", 160)]
    assert PageClassifier.splits_cells(diagram(line), words)
    assert not PageClassifier.splits_cells(diagram(line), [sp("left", 60), sp("more", 90)])
    assert not PageClassifier.splits_cells(diagram(elbow), words)


# ---------------------------------------------------------------- emit

def run(text: str, font: str, family: Family) -> Run:
    return {"text": text, "font": font, "family": family, "size": SIZE, "color": BLACK, "bold": False,
            "italic": False, "smallcaps": False, "link": None, "script": None}


def serif(text: str) -> Run:
    """A run in Latin Modern Roman."""
    return run(text, "LMRoman10-Regular", "serif")


def starts_of(el: TableElement) -> list[int]:
    """Where the lines of the table's (first) wrapped cell start."""
    return some(el.get("wrapped"))[0][2]


def wrapped_table(font: str, family: Family) -> TableElement:
    """Two columns; the second's middle cell wraps after 'near' in the PDF."""
    cell = "a ridge of rock and coral near the surface"
    starts = [cell.index("the")]
    return {"id": "t", "kind": "table", "role": "table", "bbox": [50, 60, 300, 110], "spans": [],
            "frame": [50, 60, 300, 110], "size": SIZE,
            "row_baselines": [70, 85, 110], "row_heights": [15, 25, 15], "row_lines": [1, 2, 1],
            "wrapped": [(1, 1, starts)],
            "columns": [{"x0": 52, "x1": 90, "align": "left"}, {"x0": 100, "x1": 240, "align": "left"}],
            "bounds": [50, 95, 300],
            "cells": [[[run("Term", font, family)], [run("Meaning", font, family)]],
                      [[run("Reef", font, family)], [run(cell, font, family)]],
                      [[run("Atoll", font, family)], [run("a ring", font, family)]]],
            "merges": [], "rules": [], "borders": [], "fills": []}


def test_a_wrapped_cells_column_does_not_take_the_next_lines_first_word():
    """A wrapped p{} cell keeps its PDF pitch: its row stays two lines tall. The column had
    room for the first line and 'the' too, so Slides set the cell in one line under an empty
    one (r1_lang_v3 slide 3). The column's text room now stops short of that."""
    fonts = E.FontMapper()
    scale = E.SLIDE_W / W
    faces: tuple[tuple[str, Family], ...] = (("LMRoman10-Regular", "serif"), ("Cambria", "serif"))  # (PT Serif, Caladea)
    for font, family in faces:
        el = wrapped_table(font, family)
        lay = E.table_layout(as_json(el), scale, fonts, imported=True, page_w=W)
        _, start, end = alignments(el)[(1, 1)]
        room = lay.widths[1] - 2 * E.TABLE_CELL_PAD - start - end
        runs = lay.cells[1][1]
        joined = wrap_joins_of(runs, starts_of(el), scale, fonts)
        if joined is not None:  # measured: the first line fits, the first line and 'the' do not
            assert some(wrapped_width_of(runs, starts_of(el), scale, fonts)) < room < joined
        else:  # a font the PDF itself uses: little more than the PDF's own column
            assert room <= (240 - 100) * scale * 1.03


def test_a_number_cell_is_set_at_the_tables_size():
    """shape_ratio shrank a number-only run by Lato's digits against Computer Modern's; in a
    top-anchored cell the smaller number rode high beside its row's words."""
    fonts = E.FontMapper()
    scale = E.SLIDE_W / W
    el = wrapped_table("LMSans10-Regular", "sans")
    el["cells"][2][1] = [run("123456789012345678", "LMSans10-Regular", "sans")]
    lay = E.table_layout(as_json(el), scale, fonts, imported=True, page_w=W)
    sizes = {fonts.size_of(r, scale)[1] for row in lay.cells for c in row for r in c}
    assert len(sizes) == 1


# ---------------------------------------------------------------- wave 3: wrapped cells and width

NARROW: tuple[float, float] = (100, 240)
"""The middle column's words' extent in `three_columns`, unless a test says otherwise."""
FRAME: tuple[float, float] = (50, 305)
"""The table's left and right edges in `three_columns`, unless a test says otherwise."""


def three_columns(cell: str, second_line: str, col1: tuple[float, float], frame: tuple[float, float]) -> TableElement:
    """Term | Meaning | Note, the middle cell of row 1 wrapped where `second_line` starts (in the
    middle of a word TeX hyphenated, or at a word)."""
    starts = [cell.index(second_line)]
    fx0, fx1 = frame
    return {"id": "t", "kind": "table", "role": "table", "bbox": [fx0, 60, fx1, 110], "spans": [],
            "frame": [fx0, 60, fx1, 110], "size": SIZE,
            "row_baselines": [70, 85, 110], "row_heights": [15, 25, 15], "row_lines": [1, 2, 1],
            "wrapped": [(1, 1, starts)],
            "columns": [{"x0": fx0 + 2, "x1": fx0 + 30, "align": "left"},
                        {"x0": col1[0], "x1": col1[1], "align": "left"},
                        {"x0": col1[1] + 32, "x1": fx1 - 5, "align": "left"}],
            "bounds": [fx0, (fx0 + 30 + col1[0]) / 2, col1[1] + 16, fx1],
            "cells": [[[serif("Term")], [serif("Meaning")], [serif("Note")]],
                      [[serif("Reef")], [serif(cell)], [serif("x")]],
                      [[serif("Atoll")], [serif("a ring")], [serif("y")]]],
            "merges": [], "rules": [], "borders": [], "fills": []}


def lines_at(runs: Sequence[SetRun], room: float, scale: float, fonts: E.FontMapper) -> int:
    """How many lines Slides breaks these runs into at this text room."""
    return next(n for n in range(1, 10) if some(wrap_window_of(runs, n, scale, fonts))[0] <= room)


def cell_room(el: TableElement, lay: TableLayout, r: int, c: int) -> float:
    _, start, end = alignments(el)[(r, c)]
    return lay.widths[c] - 2 * E.TABLE_CELL_PAD - start - end


def test_a_word_hyphenated_at_a_line_end_goes_down_a_line_instead_of_widening_its_column():
    """'No notion of synonyms or para-/phrase': the column was made wide enough for the first
    line with 'paraphrase' whole, 30 pt past the PDF's, and the table ran past its frame with its
    text set 13% smaller (r2_tables_v1 slide 2). Slides breaks before 'paraphrase' in the PDF's
    column and keeps the cell's two lines."""
    fonts, scale = E.FontMapper(), E.SLIDE_W / W
    el = three_columns("No notion of synonyms or paraphrase at all", "phrase", NARROW, FRAME)
    lay = E.table_layout(as_json(el), scale, fonts, imported=True, page_w=W)
    assert lay.shrink == 1.0
    assert lay.bounds[2] <= some(el.get("bounds"))[2] + 0.5  # (the rule after the column where the PDF has it)
    assert lines_at(lay.cells[1][1], cell_room(el, lay, 1, 1), scale, fonts) == 2


def test_a_wrapped_cells_cap_keeps_the_rule_after_its_column_on_the_pdfs_boundary():
    """A justified line's words take less room in Slides than the PDF's stretched line: the column
    is held short of taking the next line's first word. Held by moving its right boundary left,
    the rule after it and the next column's words left the PDF's place (r2_tables_v1 slide 2,
    ~17 pt). The cells' indentEnd holds the room now."""
    fonts, scale = E.FontMapper(), E.SLIDE_W / W
    el = three_columns("a ridge of rock and coral near the surface", "coral", NARROW, FRAME)
    lay = E.table_layout(as_json(el), scale, fonts, imported=True, page_w=W)
    assert abs(lay.bounds[2] - some(el.get("bounds"))[2]) <= 0.5
    runs = lay.cells[1][1]
    starts = starts_of(el)
    room = cell_room(el, lay, 1, 1)
    assert some(wrapped_width_of(runs, starts, scale, fonts)) < room < some(wrap_joins_of(runs, starts, scale, fonts))
    # (the next column's words where the PDF has them)
    assert alignments(el)[(1, 2)][1] == alignments(el)[(0, 2)][1] > 0


def test_a_centred_table_grows_into_both_margins_alike():
    """A centred table whose wrapped cells need more room in Slides than the PDF's columns (a
    hyphenated word whole on no line fits): grown to the right only, it reached the slide's edge
    with its left margin whole (r2_tables_v2 slide 10). It stays centred, its words with it."""
    fonts, scale = E.FontMapper(), E.SLIDE_W / W
    el = three_columns("Needs hand-made descriptors; poor", "tors", col1=(100, 215), frame=(50, W - 50))
    lay = E.table_layout(as_json(el), scale, fonts, imported=True, page_w=W)
    width = sum(lay.widths)
    assert width > (el["frame"][2] - el["frame"][0]) * scale + 5  # (it did grow)
    left, right = lay.x, E.SLIDE_W - lay.x - width
    assert abs(left - right) <= 0.1
    # The first column's words keep their place in the table: moved with it.
    _, start, _ = alignments(el)[(1, 0)]
    text_x = lay.x + E.TABLE_CELL_PAD + start
    assert text_x == pytest.approx((el["columns"][0]["x0"] + lay.dx) * scale + E.TABLE_CELL_PAD - E.PAD_X, abs=0.05)
    assert lines_at(lay.cells[1][1], cell_room(el, lay, 1, 1), scale, fonts) == 2


def test_a_smaller_multicolumn_note_row_keeps_the_pdfs_baseline_and_indent():
    """\\multicolumn{3}{l}{\\footnotesize Late work: ...} under the body rows: the note was laid
    out at the table's size, a point and more above its PDF baseline in its top-anchored cell,
    and with no indent, a padding left of the words above it (r2_tables_v2 slide 1)."""
    page = Page()
    rows = [[(55, "Component"), (150, "Weight"), (300, "Format")],
            [(55, "Problem sets"), (150, "30 %"), (300, "Notebooks")],
            [(55, "Final exam"), (150, "20 %"), (300, "Written")]]
    ruled_table(page, rows, [70, 90, 106], 400)
    page.sized_words("Late work: ten percent off per day, up to three days.", 55, 122, 8.0)
    page.hline(50, 400, 127, 0.8)
    (t,) = tables(page.elements())
    assert cell_texts(t)[3][0].startswith("Late work")
    merges = some(t.get("merges"))
    (m,) = [m for m in merges if m["row"] == 3]
    assert m["cols"] > 1 and m["align"] == "left" and some(t.get("merge_x"))[merges.index(m)][0] == pytest.approx(55)
    got = alignments(t)
    assert got[(2, 0)][1] > 0 and got[(3, 0)][1] == pytest.approx(got[(2, 0)][1], abs=0.01)
    fonts, scale = E.FontMapper(), E.SLIDE_W / W
    lay = E.table_layout(as_json(t), scale, fonts, imported=True, page_w=W)
    z = fonts.size_of(lay.cells[3][0][0], scale)[1]
    assert z < lay.z
    top = lay.y + sum(lay.heights[:3]) + lay.insets[3]
    baseline = top + E.TABLE_TEXT_TOP + E.ASCENT_EM * z + E.extra_above(lay.ratios[3], z)
    assert baseline == pytest.approx(t["row_baselines"][3] * scale, abs=0.2)



def centred(page: Page, text: str, cx: float, baseline: float) -> None:
    """A word of the table's 9 pt set centred on cx."""
    page.span(text, cx - len(text) * CHAR * 9.0 / 2, baseline, 9.0, BLACK)


# (r_multicol's tables: the rules' left end and the four number columns' middles)
FRAME_2 = [120.09, 159.7, 183.4, 207.1, 230.8]  # (frame 2: short cells)
FRAME_1 = [81.1, 128.9, 168.97, 213.1, 259.4]  # (frame 1: wider number cells)


def head_over_cmidrules(page: Page, frame: list[float], bodies: list[list[str]],
                        rules: list[tuple[float, float]]) -> None:
    """r_multicol's booktabs lcccc: `& \\multicolumn{2}{c}{OLS fit} & \\multicolumn{2}{c}{IV}` over
    `\\cmidrule(lr)` at `rules`, a row `& (1) & (2) & (3) & (4)` and body rows, in its real
    geometry (9 pt, `frame`: where its rules start and the four number columns' middles)."""
    columns = frame[1:]
    x0, x1 = frame[0], columns[-1] + 22.3
    page.hline(x0, x1, 101.66, 0.87)
    # (the OLS head two words wide, overlapping the cells under it as the PDF's 'OLS' does in
    # its Computer Modern widths)
    page.words("OLS fit", (columns[0] + columns[1]) / 2 - 13.9, 112.92)
    centred(page, "IV", (columns[2] + columns[3]) / 2, 112.92)
    for r0, r1 in rules:
        page.hline(r0, r1, 118.31, 0.33)
    for k, cx in enumerate(columns):
        centred(page, f"({k + 1})", cx, 129.29)
    page.hline(x0, x1, 134.79, 0.55)
    for j, row in enumerate(bodies):
        page.span("Bite" if j == 0 else "SE", x0 + 6, 145.89 + 11 * j, 9.0, BLACK)
        for cx, text in zip(columns, row):
            centred(page, text, cx, 145.89 + 11 * j)
    page.hline(x0, x1, 151.55 + 11 * (len(bodies) - 1), 0.87)


def test_a_narrow_multicolumn_head_over_a_cmidrule_spans_the_rules_columns():
    """\\multicolumn{2}{c}{IV} over \\cmidrule(lr){4-5}: 'IV' (8.3 pt) overlaps no cell of the
    row under it, so nothing said it spans, and it stood in the gap between (3) and (4), a
    column of its own: six columns for a five-column tabular (hunt audit2-2, frame 2 of
    r_multicol). The rule under it says which columns it heads."""
    page = Page()
    head_over_cmidrules(page, FRAME_2, [["0.1", "0.2", "0.3", "0.4"]], [(153.28, 189.83), (200.74, 237.29)])
    (t,) = tables(page.elements())
    assert len(t["columns"]) == 5
    assert cell_texts(t)[0] == ["", "OLS fit", "", "IV", ""]
    assert [(m["row"], m["col"], m["cols"]) for m in some(t.get("merges"))] == [(0, 1, 2), (0, 3, 2)]


def test_a_multicolumn_head_inside_a_wide_columns_extent_spans_the_rules_columns():
    """The same head over a wider third column ('-0.031**' in r_multicol's frame 1): 'IV'
    started within a point of that column's extent and was its head alone, unmerged, '(4)'
    under no head."""
    page = Page()
    head_over_cmidrules(page, FRAME_1, [["-0.012", "-0.009", "-0.031***", "-0.027"]],
                        [(114.28, 183.6), (194.51, 276.28)])
    (t,) = tables(page.elements())
    assert len(t["columns"]) == 5
    assert [(m["row"], m["col"], m["cols"]) for m in some(t.get("merges"))] == [(0, 1, 2), (0, 3, 2)]


def test_a_partial_rule_under_one_columns_head_or_under_two_heads_merges_nothing():
    """\\cmidrule{2-2} under a one-column head covers one cell of every other row; a rule
    under two heads of the row (each its own column's) spans neither."""
    page = Page()
    head_over_cmidrules(page, FRAME_2, [["0.1", "0.2", "0.3", "0.4"]], [(153.28, 189.83), (200.74, 213.0)])
    (t,) = tables(page.elements())
    assert [(m["row"], m["col"], m["cols"]) for m in some(t.get("merges"))] == [(0, 1, 2)]
    page = Page()
    page.hline(120.09, 253.1, 101.66, 0.87)
    for k, cx in enumerate(FRAME_2[1:]):
        centred(page, "ab"[k % 2], cx, 112.92)
    page.hline(153.28, 237.29, 118.31, 0.33)
    for k, cx in enumerate(FRAME_2[1:]):
        centred(page, f"({k + 1})", cx, 129.29)
    page.hline(120.09, 253.1, 134.79, 0.87)
    (t,) = tables(page.elements())
    assert len(t["columns"]) == 4 and not t.get("merges")


def test_a_lone_value_over_a_cmidrule_in_the_body_spans_nothing():
    """`Ours & & 0.80 & 0.93 \\\\ \\cmidrule(lr){2-3}` under a booktabs \\midrule: '0.80' stands
    alone in its row over the rule and other rows have two cells under it, as a head over a
    \\cmidrule does, but it is a body row's value beside a blank cell: it was merged over Acc and
    F1, 'Ours | 0.80 | | 0.93' (codereview17's tab.tex frame 2, its geometry)."""
    page = Page()
    page.hline(113.2, 249.64, 93.13, 0.87)
    rows = [(106.2, ["Model", "Acc", "F1", "AUC"]), (125.39, ["Base", "0.81", "0.77", "0.90"]),
            (138.93, ["Ours", "", "0.80", "0.93"]), (157.9, ["Avg", "0.83", "0.79", "0.92"])]
    starts = [119.17, 159.5, 190.85, 223.2]
    for baseline, cells in rows:
        for x0, text in zip(starts, cells):
            if text:
                page.span(text, x0, baseline, 10.909, BLACK)
    page.hline(113.2, 249.64, 112.48, 0.55)
    page.hline(159.0, 210.79, 145.1, 0.33)
    page.hline(113.2, 249.64, 164.34, 0.87)
    (t,) = tables(page.elements())
    assert cell_texts(t)[2] == ["Ours", "", "0.80", "0.93"] and not t.get("merges")


def test_a_lone_value_in_a_grid_ruled_by_the_same_cline_under_every_row_spans_nothing():
    """`\\cline{2-3}` under every row between two \\hlines: every row but the last stood over a
    partial rule, so every row was a head row, and 'Bob & & 7' merged its 7 over Mon and Tue,
    'Bob | 7 |' (codereview18's tabs2.tex frame 1, its geometry). The rule repeats under Bob what
    it was under Name: a ruled grid, whose head ends there."""
    page = Page()
    page.hline(131.42, 231.41, 99.73, 0.4)
    rows = [(109.41, ["Name", "Mon", "Tue"]), (122.96, ["Bob", "", "7"]), (136.51, ["Ann", "3", "4"]),
            (150.06, ["Eve", "5", "6"])]
    for baseline, cells in rows:
        for x0, text in zip([137.4, 183.41, 214.19], cells):
            if text:
                page.span(text, x0 if text != "Mon" else 175.82, baseline, 10.909, BLACK)
    for y in (113.68, 127.23, 140.78):
        page.hline(169.86, 231.41, y, 0.4)
    page.hline(131.42, 231.41, 154.32, 0.4)
    (t,) = tables(page.elements())
    assert cell_texts(t)[1] == ["Bob", "", "7"] and not t.get("merges")


def test_a_two_level_head_over_cmidrules_with_no_midrule_spans_its_columns():
    """`& \\multicolumn{4}{c}{All} \\\\ \\cmidrule(lr){2-5}` over `& \\multicolumn{2}{c}{A} &
    \\multicolumn{2}{c}{B}` and their \\cmidrules, with no \\midrule under them: both head rows
    stand over partial rules, so both are heads. 'A' and 'B' stood in the gaps of the cells
    under them, columns of their own: 7 columns for 5 (codereview17's tab.tex frame 3)."""
    page = Page()
    page.hline(110.23, 252.61, 93.22, 0.87)
    page.span("All", 183.67, 106.29, 10.909, BLACK)
    page.hline(132.67, 247.15, 112.46, 0.33)
    page.span("A", 155.05, 125.26, 10.909, BLACK)
    page.span("B", 217.74, 125.26, 10.909, BLACK)
    page.hline(132.67, 184.46, 131.42, 0.33)
    page.hline(195.37, 247.15, 131.42, 0.33)
    for baseline, cells in [(144.22, ["x", "1.25", "2.50", "3.75", "4.00"]), (157.77, ["y", "5.25", "6.50", "7.75", "8.00"])]:
        for x0, text in zip([116.2, 133.19, 164.53, 195.87, 227.22], cells):
            page.span(text, x0, baseline, 10.909, BLACK)
    page.hline(110.23, 252.61, 164.21, 0.87)
    (t,) = tables(page.elements())
    assert len(t["columns"]) == 5
    assert [(m["row"], m["col"], m["cols"]) for m in some(t.get("merges"))] == [(0, 1, 4), (1, 1, 2), (1, 3, 2)]
