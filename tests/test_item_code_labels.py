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
