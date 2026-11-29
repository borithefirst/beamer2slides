"""Rule-less tables of numbers (talks2-2): a Kaplan-Meier number-at-risk table, 'Months 0 6 ... 36'
over 'Pembro 154 146 ... 81' and 'Chemo 151 135 ... 52'. The description pairing
(`join_line_labels`) took two rows for labelled items, their right-aligned three-digit columns
lining up ('154<TAB>146 133 ...' over 'Chemo 151<TAB>135 ...'), and `plain_tables` takes no line
with a tab: the table came out as a text box per stray column. A line of three cells or more is a
table's row (`classify_tables.table_row`), and two rows with no third are a table when they keep
to four columns or more (`two_rows`): a two-arm risk table under a \\multicolumn head was one text
box per column. Geometry: hunt talks2 r_risk.tex (Madrid, pdflatex), frames A, C and D."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
NORMAL = 10.909  # CMSS10: a glyph box 8.52 pt above and 2.39 pt below the baseline
SCRIPT = 7.97  # CMSS8 at \scriptsize: 6.23 above, 1.74 below
Word = tuple[str, float, float, float]
"""(text, x0, x1, baseline)."""


def spans(words: list[Word], font: str, size: float) -> list[RawSpan]:
    up, down = (8.52, 2.39) if size == NORMAL else (6.23, 1.74)
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - up, x1, base + down], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, base) in enumerate(words)]


def page(words: list[Word], font: str, size: float) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(words, font, size), "images": [], "drawings": [],
            "links": [], "frame_label": None}


def tables(slide: ir.Slide) -> list[list[list[str]]]:
    return [[["".join(r["text"] for r in c) for c in row] for row in e["cells"]]
            for e in slide["elements"] if e["kind"] == "table"]


def texts(slide: ir.Slide) -> list[list[str]]:
    return [["".join(r["text"] for r in p["runs"]) for p in e["paragraphs"]]
            for e in slide["elements"] if e["kind"] == "text"]


# Frame D: \begin{tabular}{lrrrrrrr} at \normalsize
MONTHS = [("Months", 16.89, 51.26), ("0", 74.43, 79.89), ("6", 102.75, 108.21), ("12", 125.61, 136.52),
          ("18", 153.93, 164.84), ("24", 182.25, 193.16), ("30", 205.11, 216.02), ("36", 227.98, 238.89)]
PEMBRO = [("Pembro", 16.89, 51.55), ("154", 63.5, 79.87), ("146", 91.82, 108.19), ("133", 120.14, 136.51),
          ("120", 148.46, 164.83), ("108", 176.78, 193.15), ("97", 205.1, 216.01), ("81", 227.97, 238.88)]
CHEMO = [("Chemo", 16.89, 48.44), ("151", 63.51, 79.88), ("135", 91.83, 108.2), ("112", 120.15, 136.52),
         ("93", 153.93, 164.84), ("78", 182.25, 193.16), ("66", 205.1, 216.01), ("52", 227.97, 238.88)]


def rows(table: list[tuple[float, list[tuple[str, float, float]]]]) -> list[Word]:
    return [(t, x0, x1, base) for base, row in table for t, x0, x1 in row]


def test_a_number_at_risk_table_is_a_table_not_labelled_items():
    words = rows([(115.8, MONTHS), (129.35, PEMBRO), (142.9, CHEMO)])
    slide = classify_page(page(words, "CMSS10", NORMAL), NORMAL)
    assert tables(slide) == [[[w[0] for w in MONTHS], [w[0] for w in PEMBRO], [w[0] for w in CHEMO]]]
    assert texts(slide) == []


# Frame C: \begin{tabular}{l*{7}{r}} at \scriptsize, a \multicolumn{8}{l}{No.\ at risk} head
HEAD = [("No.", 16.89, 29.45), ("at", 32.27, 39.39), ("risk", 42.21, 54.49)]
PEMBRO_S = [("Pembro", 16.89, 43.79), ("154", 55.74, 68.44), ("146", 80.39, 93.09), ("133", 105.04, 117.74),
            ("120", 129.7, 142.38), ("108", 154.34, 167.04), ("97", 178.99, 187.46), ("81", 199.41, 207.87)]
CHEMO_S = [("Chemo", 16.89, 41.37), ("151", 55.75, 68.45), ("135", 80.4, 93.1), ("112", 105.05, 117.74),
           ("93", 133.94, 142.4), ("78", 158.59, 167.05), ("66", 179.01, 187.47), ("52", 199.43, 207.89)]


def test_two_arms_under_a_head_are_a_table_of_two_rows():
    words = rows([(117.85, HEAD), (127.31, PEMBRO_S), (136.78, CHEMO_S)])
    slide = classify_page(page(words, "CMSS8", SCRIPT), NORMAL)
    assert tables(slide) == [[[w[0] for w in PEMBRO_S], [w[0] for w in CHEMO_S]]]
    assert texts(slide) == [["No. at risk"]]


def test_two_rows_of_names_centred_under_photos_are_no_table():
    """Four names centred in their columns, an affiliation centred under each: the cells of a
    column share neither edge, so the two lines are no tabular's."""
    names = [("Ada", 30.5, 48.1), ("Grace", 105.2, 131.6), ("Alan", 185.0, 207.3), ("Edsger", 258.4, 291.9)]
    places = [("UCL", 29.4, 49.2), ("Yale", 107.6, 129.2), ("MIT", 187.7, 204.6), ("UT", 268.9, 281.4)]
    words = rows([(150.0, names), (163.5, places)])
    slide = classify_page(page(words, "CMSS10", NORMAL), NORMAL)
    assert tables(slide) == []


def test_a_description_list_keeps_its_labels():
    """01_basic's description list: labels ending together, \\labelsep (0.5 em) before the
    items' text; the second item's justified sentence spaces (0.92 em, talks2-4) are no column gaps."""
    term = [("Term", 61.28, 85.02), ("Its", 90.47, 101.61), ("definition", 105.25, 147.41)]
    longer = [("Longer", 29.19, 60.19), ("term", 63.83, 84.99), ("Another.", 90.45, 129.6), ("One", 139.6, 158.9),
              ("more.", 168.9, 194.1), ("Done", 204.1, 228.2)]
    words = rows([(100.0, term), (115.0, longer)])
    slide = classify_page(page(words, "CMSS10", NORMAL), NORMAL)
    assert tables(slide) == []
    (box,) = texts(slide)
    assert [p.split("\t")[0] for p in box] == ["Term", "Longer term"]
    assert box[0] == "Term\tIts definition" and box[1].startswith("Longer term\tAnother.")
