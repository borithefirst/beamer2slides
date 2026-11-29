"""Item labels of one width start together, and the description pairing (`join_line_labels`) took
them for ordinary text, whose word edges line up the same way: \\item[RQ1] in an enumerate,
\\item[H1] in an itemize and a description's equally wide labels got no tab, and every wrapped item
split into two boxes, "RQ1 How can ... real-time" | "control?" (talks-4, Madrid 11pt, the
reproducer's geometry). A label set in a colour or face its text does not share, or shaped as a
code, pairs; ragged prose in one look whose words line up by chance still does not."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
STRUCTURE = "#3333b3"  # beamer's default structure colour, an item label's
Word = tuple[str, float, float, float, str]
"""(text, x0, x1, baseline, colour) in CMSS10 at BODY."""

FIRST = [("How", 32.72, 53.04), ("can", 56.68, 72.39), ("we", 76.03, 88.01), ("model", 91.66, 119.14), ("a", 122.78, 128.02),
         ("soft", 131.65, 148.55), ("manipulator", 152.18, 206.21), ("accurately", 209.85, 255.76),
         ("enough", 259.4, 292.04), ("for", 295.67, 307.88), ("real-time", 311.51, 351.58)]
SECOND = [("How", 32.72, 53.04), ("can", 56.68, 72.39), ("uncertainty", 76.03, 126.75), ("in", 130.4, 138.62),
          ("the", 142.25, 156.67), ("model", 160.3, 187.79), ("be", 191.42, 202.2), ("bounded", 205.83, 244.58),
          ("and", 248.21, 264.71), ("propagated?", 268.35, 323.97)]


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": "CMSS10", "size": BODY, "color": colour, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 8.52, x1, base + 2.39], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, base, colour) in enumerate(words)]


def page(words: list[Word]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": [], "drawings": [],
            "links": [], "frame_label": None}


def items(labels: tuple[tuple[str, float, float], tuple[str, float, float]], colour: str) -> list[Word]:
    """Two items, the first wrapped, under labels of one width: text black, labels in `colour`."""
    (first, x0, x1), (second, y0, y1) = labels
    return [(first, x0, x1, 117.82, colour)] + [(t, a, b, 117.82, "#000000") for t, a, b in FIRST] + \
        [("control?", 32.73, 69.51, 131.37, "#000000"), (second, y0, y1, 147.91, colour)] + \
        [(t, a, b, 147.91, "#000000") for t, a, b in SECOND]


def paragraphs(slide: ir.Slide) -> list[list[str]]:
    return [["".join(r["text"] for r in p["runs"]) for p in e["paragraphs"]]
            for e in slide["elements"] if e["kind"] == "text"]


WRAPPED = "\tHow can we model a soft manipulator accurately enough for real-time control?"
PROPAGATED = "\tHow can uncertainty in the model be bounded and propagated?"


def test_labels_in_the_structure_colour_starting_together_hang_their_items():
    # \item[RQ1] / \item[RQ2] in an enumerate: labels 6.74-27.26, \labelsep 5.46 pt before the text
    slide = classify_page(page(items((("RQ1", 6.74, 27.26), ("RQ2", 6.74, 27.26)), STRUCTURE)), BODY)
    assert paragraphs(slide) == [["RQ1" + WRAPPED, "RQ2" + PROPAGATED]]


def test_code_labels_in_the_text_colour_hang_their_items():
    # \item[H1] / \item[H2] with the item colour set to black: the label's shape alone says it
    slide = classify_page(page(items((("H1", 14.09, 27.27), ("H2", 14.09, 27.27)), "#000000")), BODY)
    assert paragraphs(slide) == [["H1" + WRAPPED, "H2" + PROPAGATED]]


def test_prose_in_one_colour_whose_words_line_up_gets_no_tabs():
    # Ragged lines whose first words end together, a sentence's space (0.5 em) after each
    slide = classify_page(page(items((("Yes.", 6.74, 27.26), ("Now.", 6.74, 27.26)), "#000000")), BODY)
    assert not any("\t" in p for ps in paragraphs(slide) for p in ps)


def test_a_coloured_glyph_starting_together_is_no_word_label():
    # lualatex's itemize ▶ (MSAM10, no ToUnicode) reads U+FFFD in the structure colour: a bullet's
    # glyph or a picture, never a tab label of unreadable text (30_speaker_notes, carried-lualatex)
    slide = classify_page(page(items((("�", 14.09, 22.57), ("�", 14.09, 22.57)), STRUCTURE)), BODY)
    assert not any("\t" in p for ps in paragraphs(slide) for p in ps)


# Run-in headings opening lines of prose (review C/t2/steps.tex, pdflatex, CMSS10 at 10.91 pt):
# `\textbf{Step 1:} load ...\\`, the bold words a look their text lacks, but set off by TeX's space
# after a colon (4.86 pt, 0.445 em), not \labelsep (0.50 em). They took a tab, and the first one's
# wrapped line, back at the margin under its label, broke off into a paragraph of its own.
Run = tuple[str, float, float, float, str, str]
"""(text, x0, x1, baseline, font, colour) at BODY."""

STEP_1 = [("load", 69.3, 88.22), ("the", 91.85, 106.26), ("data", 109.9, 129.94), ("from", 133.58, 154.74),
          ("the", 158.37, 172.78), ("warehouse", 176.43, 222.8), ("and", 226.44, 242.93), ("clean", 246.57, 269.72),
          ("it,", 273.36, 282.91), ("removing", 286.54, 327.93)]
STEP_1_WRAP = [("duplicates", 28.35, 73.47), ("and", 77.1, 93.59), ("invalid", 97.24, 126.54), ("rows", 130.18, 150.68),
               ("from", 154.31, 175.48), ("all", 179.12, 189.55), ("of", 193.18, 201.96), ("the", 205.6, 220.01),
               ("tables", 223.65, 250.07), ("we", 253.71, 265.7), ("use", 269.34, 283.99)]
STEP_2 = [("train", 69.3, 90.42), ("the", 94.05, 108.46), ("model", 112.11, 139.59), ("on", 143.23, 154.32),
          ("the", 157.95, 172.36), ("cleaned", 175.99, 209.61), ("data", 213.26, 233.3)]
STEP_3 = [("evaluate", 69.3, 106.65), ("on", 110.29, 121.37), ("held-out", 125.01, 162.37), ("data", 166.0, 186.04)]


def run_page(words: list[Run]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "links": [], "frame_label": None, "images": [], "drawings": [],
            "spans": [{"id": f"p0s{i}", "text": text, "font": font, "size": BODY, "color": colour, "alpha": 255,
                       "origin": [x0, base], "bbox": [x0, base - 8.52, x1, base + 2.39], "dir": [1.0, 0.0],
                       "smallcaps": False} for i, (text, x0, x1, base, font, colour) in enumerate(words)]}


def step(n: str, base: float, text: list[tuple[str, float, float]], shift: float) -> list[Run]:
    """`\\textbf{Step n:}` and its text in CMSS10, `shift` pt further right than TeX's natural space."""
    return [("Step", 28.35, 51.11, base, "CMSSBX10", "#000000"), (n + ":", 55.12, 64.44, base, "CMSSBX10", "#000000")] + \
        [(t, a + shift, b + shift, base, "CMSS10", "#000000") for t, a, b in text]


def line(base: float, text: list[tuple[str, float, float]]) -> list[Run]:
    return [(t, a, b, base, "CMSS10", "#000000") for t, a, b in text]


def test_bold_run_in_headings_set_off_by_a_colons_space_get_no_tabs():
    words = step("1", 111.95, STEP_1, 0) + line(125.5, STEP_1_WRAP) + step("2", 139.05, STEP_2, 0) + \
        step("3", 152.6, STEP_3, 0)
    assert paragraphs(classify_page(run_page(words), BODY)) == [[
        "Step 1: load the data from the warehouse and clean it, removing duplicates and invalid rows from all of the "
        "tables we use", "Step 2: train the model on the cleaned data", "Step 3: evaluate on held-out data"]]


def test_an_alerted_word_and_a_stops_space_is_no_label():
    # `\alert{Note.} The service ...\\` (C/t2/steps.tex slide 3): red CMSS10 on black, 4.85 pt after the stop
    red = "#ff0000"
    words = [("Note.", 28.35, 53.33, 117.37, "CMSS10", red)] + line(117.37, [
        ("The", 58.18, 76.06), ("service", 79.71, 109.76), ("is", 113.39, 120.17), ("down", 123.81, 147.67),
        ("for", 151.3, 163.5), ("maintenance", 167.14, 224.23), ("every", 227.86, 251.33), ("Sunday", 254.96, 287.86),
        ("night", 291.51, 314.75)]) + line(130.92, [
            ("from", 28.35, 49.51), ("two", 53.14, 69.39), ("until", 73.02, 93.41), ("four", 97.04, 115.17),
            ("in", 118.82, 127.04), ("the", 130.67, 145.08), ("morning.", 148.72, 188.58)]) + \
        [("Note.", 28.35, 53.33, 144.47, "CMSS10", red)] + line(144.47, [
            ("Backups", 58.18, 96.28), ("run", 99.92, 114.9), ("daily.", 118.53, 141.74)])
    assert paragraphs(classify_page(run_page(words), BODY)) == [[
        "Note. The service is down for maintenance every Sunday night from two until four in the morning.",
        "Note. Backups run daily."]]


def test_run_in_headings_whose_words_wrap_back_under_them_get_no_tabs():
    # Justified prose stretches the space after the colon to a \labelsep's width (5.46 pt), but each
    # heading's wrapped line starts back at the margin under it: a run-in heading, no hanging label
    wrap_2 = [("before", 28.35, 58.9), ("we", 62.53, 74.52), ("tune", 78.15, 99.0), ("it", 102.63, 109.4)]
    words = step("1", 111.95, STEP_1, 0.6) + line(125.5, STEP_1_WRAP) + step("2", 139.05, STEP_2, 0.6) + \
        line(152.6, wrap_2)
    assert not any("\t" in p for ps in paragraphs(classify_page(run_page(words), BODY)) for p in ps)
