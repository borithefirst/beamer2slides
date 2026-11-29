"""Labels in a column wider than any of them (`join_label_column`): the acronym package's list
sets each \\acro's short form in a label column 2.9-3.6 em before its text, past the 2 em
build_lines joins words at, so labels and texts were lines apart - one text box of labels beside
one of descriptions, or (CambridgeUS, a QR code beside the list) three rows of a plain table whose
wrapped 'gradient' stayed a text box of its own (hunt academic-6, r_acro and r_acro2's geometry,
pdflatex). Each label now hangs its item, `label<TAB>text`, as a description's does; a tabular's
bold first column, whose widest cell is 2\\tabcolsep from the next column, stays a table."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
STRUCTURE = "#3333b3"
LABEL_WIDTHS = {"SGD": 23.32, "GD": 16.66, "SVRG": 30.32, "Adam": 29.29}  # CMSSBX10 at 10.91 pt
Word = tuple[str, float, float, float, str, str]
"""(text, x0, x1, baseline, font, colour) at BODY."""
Row = tuple[float, str | None, list[tuple[str, float]]]
"""(baseline, label or None, [(word, width)])."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": BODY, "color": colour, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 8.62, x1, base + 2.29], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, base, font, colour) in enumerate(words)]


def page(words: list[Word], images: list[RawImage]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": images, "drawings": [],
            "links": [], "frame_label": None}


def acronyms(label_x: float, text_x: float, lines: list[Row], label_font: str, text_font: str) -> list[Word]:
    """Rows (baseline, label or None, [(word, width)]): a label at `label_x` in the structure
    colour's bold, the words from `text_x` a CM sans word space (3.64 pt) apart."""
    out: list[Word] = []
    for base, label, words in lines:
        if label is not None:
            out.append((label, label_x, label_x + LABEL_WIDTHS[label], base, label_font, STRUCTURE))
        x = text_x
        for word, width in words:
            out.append((word, x, x + width, base, text_font, "#000000"))
            x += width + 3.64
    return out


def texts(slide: ir.Slide) -> list[list[str]]:
    return [["".join(r["text"] for r in p["runs"]) for p in e["paragraphs"]]
            for e in slide["elements"] if e["kind"] == "text"]


def kinds(slide: ir.Slide) -> list[str]:
    return [e["kind"] for e in slide["elements"]]


# r_acro2: \usetheme{CambridgeUS}, T1, a \column{0.6\textwidth} acronym list beside a 2 cm \qrcode
QR: RawImage = {"id": "p0i0", "bbox": [262.0, 103.5, 318.7, 160.2], "px": [21, 21]}
SFSS: list[Row] = [(105.41, "SGD", [("stochastic", 44.75), ("gradient", 36.69), ("descent", 33.61)]),
        (121.95, "GD", [("gradient", 36.69), ("descent", 33.61)]),
        (138.48, "SVRG", [("stochastic", 44.75), ("variance-reduced", 74.89)]),
        (152.04, None, [("gradient", 36.69)])]


def test_an_acronym_list_beside_a_picture_hangs_its_labels_and_keeps_its_wrapped_word():
    words = acronyms(12.95, 75.1, [(b + 8.62, label, w) for b, label, w in SFSS], "SFSX1095", "SFSS1095")
    slide = classify_page(page(words, [QR]), BODY)
    assert "table" not in kinds(slide)
    assert texts(slide) == [["SGD\tstochastic gradient descent", "GD\tgradient descent",
                             "SVRG\tstochastic variance-reduced gradient"]]


# r_acro frame 3: the list across the frame, the last description wrapped under its text
WIDE: list[Row] = [(104.49, "SGD", [("stochastic", 45.15), ("gradient", 37.05), ("descent", 33.92)]),
        (121.02, "GD", [("gradient", 37.05), ("descent", 33.92)]),
        (137.56, "SVRG", [("stochastic", 45.15), ("variance-reduced", 75.6), ("gradient", 37.05), ("method", 34.46),
                          ("for", 12.19)]),
        (151.11, None, [("finite", 22.86), ("sums", 22.65), ("with", 19.62), ("a", 5.24), ("long", 19.13),
                        ("description", 49.06), ("that", 18.74), ("wraps", 26.22)])]


def test_an_acronym_list_across_the_frame_is_one_list_of_hanging_items():
    words = acronyms(28.35, 90.49, WIDE, "CMSSBX10", "CMSS10")
    slide = classify_page(page(words, []), BODY)
    assert texts(slide) == [["SGD\tstochastic gradient descent", "GD\tgradient descent",
                             "SVRG\tstochastic variance-reduced gradient method for finite sums with a long description that wraps"]]


# r_acro frame 1: the list in a \column{0.6\textwidth} with nothing beside it, every item wrapped
NARROW: list[Row] = [(100.86, "SGD", [("stochastic", 45.14), ("gradient", 37.05)]),
          (114.41, None, [("descent", 33.9)]),
          (130.95, "GD", [("gradient", 37.04), ("descent", 33.9)]),
          (147.48, "SVRG", [("stochastic", 45.14)]),
          (161.03, None, [("variance-reduced", 75.6), ("gradient", 37.04)])]


def test_wrapped_items_in_a_narrow_column_stay_in_their_list():
    # Nothing beside the column says its lines wrapped ('descent' would have fitted on a page-wide
    # measure), but a line starting under the text of the item above is that item's: one box
    words = acronyms(24.0, 86.15, NARROW, "CMSSBX10", "CMSS10")
    slide = classify_page(page(words, []), BODY)
    [box] = texts(slide)
    assert [p.split("\t")[0] for p in box if "\t" in p] == ["SGD", "GD", "SVRG"]
    assert " ".join(p.split("\t")[-1] for p in box) == \
        "stochastic gradient descent gradient descent stochastic variance-reduced gradient"


# A tabular{ll} of settings with a bold first column: its widest cell 2\tabcolsep (12 pt) from the
# values, the shorter ones 4.5 em: rows of a table, no label column
SETTINGS: list[Word] = [
    ("Learning", 33.35, 76.0, 104.0, "CMSSBX10", "#000000"), ("rate", 79.6, 97.6, 104.0, "CMSSBX10", "#000000"),
    ("0.01", 109.6, 128.6, 104.0, "CMSS10", "#000000"),
    ("Batch", 33.35, 60.5, 117.55, "CMSSBX10", "#000000"), ("64", 109.6, 120.5, 117.55, "CMSS10", "#000000"),
    ("Epochs", 33.35, 68.2, 131.1, "CMSSBX10", "#000000"), ("100", 109.6, 125.9, 131.1, "CMSS10", "#000000"),
]


def test_a_tabular_with_a_bold_first_column_stays_a_table():
    slide = classify_page(page(SETTINGS, []), BODY)
    [table] = [e for e in slide["elements"] if e["kind"] == "table"]
    assert [["".join(r["text"] for r in c) for c in row] for row in table["cells"]] == \
        [["Learning rate", "0.01"], ["Batch", "64"], ["Epochs", "100"]]
    assert not any("\t" in p for ps in texts(slide) for p in ps)


def test_labels_in_their_texts_look_hang_nothing():
    # The same column in one face and colour: words lined up in two columns, no labels set apart
    words = [(t, x0, x1, base, "CMSS10", "#000000") for t, x0, x1, base, _, _ in
             acronyms(28.35, 90.49, WIDE[:3], "CMSS10", "CMSS10")]
    slide = classify_page(page(words, []), BODY)
    assert not any("\t" in p for ps in texts(slide) for p in ps)


# A booktabs tabular{lll} (hunt codereview3 t4): its Owner column's names stand 2.1 em before the
# Status column's '[icon] done' / '[icon] at risk', in another face (FontAwesome) - but each name
# has the Task column's word before it on its row: cells, no labels
STATUS: list[Word] = [
    ("Task", 34.32, 55.57, 103.02, "CMSS10", "#000000"), ("Owner", 80.49, 110.16, 103.02, "CMSS10", "#000000"),
    ("Status", 122.12, 151.1, 103.02, "CMSS10", "#000000"),
    ("Parser", 34.32, 62.37, 122.2, "CMSS10", "#000000"), ("Ann", 80.48, 99.0, 122.2, "CMSS10", "#000000"),
    ("\ufffd", 122.17, 133.08, 122.2, "FontAwesome5Free-Solid", "#000000"),
    ("done", 136.72, 158.28, 122.2, "CMSS10", "#000000"),
    ("Emitter", 34.32, 68.53, 135.81, "CMSS10", "#000000"), ("Bob", 80.49, 98.84, 135.81, "CMSS10", "#000000"),
    ("\ufffd", 122.17, 134.94, 135.81, "FontAwesome5Free-Solid", "#000000"),
    (" at", 134.94, 147.26, 135.81, "CMSS10", "#000000"), ("risk", 150.89, 166.71, 135.81, "CMSS10", "#000000"),
    ("Sync", 34.32, 55.88, 149.36, "CMSS10", "#000000"), ("Cy", 80.5, 92.49, 149.36, "CMSS10", "#000000"),
    ("\ufffd", 122.17, 129.8, 149.36, "FontAwesome5Free-Solid", "#000000"),
]


def test_a_tables_middle_column_hangs_nothing():
    slide = classify_page(page(STATUS, []), BODY)
    assert not any("\t" in p for ps in texts(slide) for p in ps)


def test_a_tables_middle_column_before_bold_words_hangs_nothing():
    # The same rows with the Status column in bold words: only the Task column's words say so
    words = [w for w in STATUS if w[1] < 122] + \
        [(t, 122.17, x1, base, "CMSSBX10", "#000000") for t, x1, base in
         (("done", 143.73, 122.2), ("late", 140.4, 135.81), ("done", 143.73, 149.36))]
    slide = classify_page(page(words, []), BODY)
    assert not any("\t" in p for ps in texts(slide) for p in ps)


# Tabulars the author wrote (codereview6 lab, lab2): rows a \baselineskip (13.55 pt) apart, not a
# list's \itemsep further. A p{2.2cm} schedule's widest label, 'Wednesday', ends 1.6 em before its
# text - under the 2 em lines join at, yet a line of its own - and the other rows' labels 3 em
# before theirs: the rows Monday and Tuesday hung their texts, 'Wednesday' stood bare.
def schedule(rows: list[tuple[str, float, list[tuple[str, float]]]], first: float, pitch: float) -> list[Word]:
    """Rows (label, label x1, [(word, width)]) of a p{2.2cm}l tabular: bold labels at 34.32, the
    text at 108.64, `pitch` apart from baseline `first`."""
    out: list[Word] = []
    for k, (label, x1, words) in enumerate(rows):
        base = first + k * pitch
        out.append((label, 34.32, x1, base, "CMSSBX10", "#000000"))
        x = 108.64
        for word, width in words:
            out.append((word, x, x + width, base, "CMSS10", "#000000"))
            x += width + 3.64
    return out


MONDAY = ("Monday", 74.07, [("Introduction", 55.79), ("and", 16.5), ("setup", 24.22)])
TUESDAY = ("Tuesday", 74.58, [("Linear", 27.62), ("models", 31.66)])
WEDNESDAY = ("Wednesday", 90.27, [("Trees", 24.1), ("and", 16.5), ("forests", 29.34)])


def cells(slide: ir.Slide) -> list[list[list[str]]]:
    return [[["".join(r["text"] for r in c) for c in row] for row in e["cells"]]
            for e in slide["elements"] if e["kind"] == "table"]


def test_a_schedule_whose_widest_label_is_last_stays_a_table():
    slide = classify_page(page(schedule([MONDAY, TUESDAY, WEDNESDAY], 114.75, 13.55), []), BODY)
    assert cells(slide) == [[["Monday", "Introduction and setup"], ["Tuesday", "Linear models"],
                             ["Wednesday", "Trees and forests"]]]


def test_a_schedule_whose_widest_label_is_first_stays_a_table():
    slide = classify_page(page(schedule([WEDNESDAY, MONDAY, TUESDAY], 114.75, 13.55), []), BODY)
    assert cells(slide) == [[["Wednesday", "Trees and forests"], ["Monday", "Introduction and setup"],
                             ["Tuesday", "Linear models"]]]


def test_a_stretched_schedule_keeps_its_rows_apart_by_its_widest_row():
    # \arraystretch 1.22: rows 16.53 pt apart, as far as a list's items - the 'Wednesday' row, its
    # label and text two lines 1.6 em apart, still says the columns are a tabular's
    slide = classify_page(page(schedule([MONDAY, TUESDAY, WEDNESDAY], 114.75, 16.53), []), BODY)
    assert not any("\t" in p for ps in texts(slide) for p in ps)


def test_a_key_value_tabular_stays_a_table():
    # \begin{tabular}{@{}l@{\hspace{3em}}l@{}} with \color{blue} keys: every gap 3 em or more
    words: list[Word] = []
    for k, (key, x1, value) in enumerate([("Speed", 55.65, [("300", 16.36), ("km/h", 25.07)]),
                                         ("Range", 56.55, [("500", 16.36), ("km", 13.98)]),
                                         ("Weight", 60.8, [("1.2", 13.93), ("t", 3.94)])]):
        base = 114.75 + 13.55 * k
        words.append((key, 28.35, x1, base, "CMSS10", "#0000ff"))
        x = 93.53
        for word, width in value:
            words.append((word, x, x + width, base, "CMSS10", "#000000"))
            x += width + 3.64
    slide = classify_page(page(words, []), BODY)
    assert cells(slide) == [[["Speed", "300 km/h"], ["Range", "500 km"], ["Weight", "1.2 t"]]]


# An acronym list set close (codereview7 acro2 s2: \begin{acronym}[SVRGXXXXXX] with \itemsep and
# \parsep 0pt): items a \baselineskip (13.55 pt) apart, as a tabular's rows, but under labels that
# are their texts' face and colour in bold. Refused for its pitch, its labels ran together into one
# paragraph "SGD SVRG Adam" beside a box of the descriptions.
CLOSE: list[Row] = [(113.4, "SGD", [("stochastic", 45.14), ("gradient", 37.05), ("descent", 33.92)]),
                    (126.95, "SVRG", [("stochastic", 45.14), ("variance", 36.83), ("reduced", 35.14), ("gradient", 37.05)]),
                    (140.5, "Adam", [("adaptive", 38.13), ("moment", 37.19), ("estimation", 47.07)])]


def test_a_close_set_acronym_list_hangs_its_labels():
    words = [(t, x0, x1, base, font, "#000000") for t, x0, x1, base, font, _ in
             acronyms(28.35, 112.14, CLOSE, "CMSSBX10", "CMSS10")]
    slide = classify_page(page(words, []), BODY)
    assert texts(slide) == [["SGD\tstochastic gradient descent", "SVRG\tstochastic variance reduced gradient",
                             "Adam\tadaptive moment estimation"]]


def test_close_rows_under_labels_in_a_colour_of_their_own_hang_nothing():
    # The same rows with the labels in the structure colour, or bold beside red words (codereview6
    # lab3 s1's \column{0.2\textwidth} of bold words beside red ones): a tabular's or two columns'
    for label_colour, text_colour in (("#3333b3", "#000000"), ("#000000", "#b30000")):
        words = [(t, x0, x1, base, font, label_colour if font == "CMSSBX10" else text_colour)
                 for t, x0, x1, base, font, _ in acronyms(28.35, 112.14, CLOSE, "CMSSBX10", "CMSS10")]
        slide = classify_page(page(words, []), BODY)
        assert not any("\t" in p for ps in texts(slide) for p in ps)


# Tabulars with \textbf keys in the text's colour, rows a \baselineskip apart (codereview8 lab s1,
# s2): bold keys of the text's face, as a nosep acronym list's, but every text a table cell's.
def key_rows(keys: list[tuple[str, float]], text_x: float, texts_: list[list[tuple[str, float]]]) -> list[Word]:
    out: list[Word] = []
    for k, ((key, x1), words) in enumerate(zip(keys, texts_)):
        base = 114.75 + 13.55 * k
        out.append((key, 28.35, x1, base, "CMSSBX10", "#000000"))
        x = text_x
        for word, width in words:
            out.append((word, x, x + width, base, "CMSS10", "#000000"))
            x += width + 3.64
    return out


def test_bold_keys_of_an_l_tabular_stay_a_table():
    # \begin{tabular}{@{}l@{\hspace{3em}}l@{}} \textbf{Input} & the raw sensor data \\ ...
    words = key_rows([("Input", 54.71), ("Output", 64.18), ("Loss", 49.86)], 96.92,
                     [[("the", 14.41), ("raw", 16.11), ("sensor", 27.7), ("data", 20.03)],
                      [("the", 14.41), ("predicted", 41.37), ("labels", 25.38)],
                      [("cross-entropy", 59.95), ("on", 11.08), ("the", 14.41), ("batch", 25.28)]])
    slide = classify_page(page(words, []), BODY)
    assert cells(slide) == [[["Input", "the raw sensor data"], ["Output", "the predicted labels"],
                             ["Loss", "cross-entropy on the batch"]]]


def test_bold_days_of_a_p_tabular_stay_a_table():
    # \begin{tabular}{@{}p{2.6cm}l@{}} \textbf{Monday} & Introduction and logistics \\ ...
    words = key_rows([("Monday", 68.09), ("Tuesday", 68.6), ("Friday", 58.49)], 114.0,
                     [[("Introduction", 55.79), ("and", 16.5), ("logistics", 35.84)],
                      [("Trees", 24.1), ("and", 16.5), ("forests", 29.34)], [("Boosting", 40.28)]])
    slide = classify_page(page(words, []), BODY)
    assert cells(slide) == [[["Monday", "Introduction and logistics"], ["Tuesday", "Trees and forests"],
                             ["Friday", "Boosting"]]]


def test_a_close_set_acronym_list_of_short_items_is_a_list_by_its_wrapped_item():
    # Short descriptions, every one a table cell's length - but the last wraps under its text
    rows: list[Row] = [(113.4, "SGD", [("stochastic", 45.14), ("gradient", 37.05)]),
                       (126.95, "SVRG", [("variance", 36.83), ("reduced", 35.14)]),
                       (140.5, "Adam", [("adaptive", 38.13), ("moment", 37.19)]),
                       (154.05, None, [("estimation", 47.07)])]
    words = [(t, x0, x1, base, font, "#000000") for t, x0, x1, base, font, _ in
             acronyms(28.35, 112.14, rows, "CMSSBX10", "CMSS10")]
    slide = classify_page(page(words, []), BODY)
    [box] = texts(slide)
    assert [p.split("\t")[0] for p in box if "\t" in p] == ["SGD", "SVRG", "Adam"]


# Two items of a nosep description (codereview9 nosep2 s1: enumitem [nosep,labelwidth=1.5cm,
# leftmargin=!], bold labels): short, unwrapped, a \baselineskip apart - but two rows are no plain
# table (`PLAIN_MIN_ROWS`), and left to plain_tables the labels ran together as "CPU GPU" beside a
# box of their texts. Rows plain_tables cannot take stay the list's.
def test_two_close_set_items_stay_a_list():
    words = key_rows([("CPU", 51.99), ("GPU", 52.32)], 76.32,
                     [[("Central", 32.92), ("processing", 46.52), ("unit", 17.79)],
                      [("Graphics", 39.1), ("processing", 46.53), ("unit", 17.8)]])
    slide = classify_page(page(words, []), BODY)
    assert texts(slide) == [["CPU\tCentral processing unit", "GPU\tGraphics processing unit"]]
    assert cells(slide) == []
