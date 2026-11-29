"""A table's notes and heads, on the geometry of the v0.15.1 review's pdflatex reproducers (beamer
11 pt, lmodern T1 under \\footnotesize, 362.83 x 272.13 pt; hunt talks2-4):

- a threeparttable note's sentence space, 0.92 em after 'parentheses.' on a line justified to the
  table's width, was a gutter by the column gaps of the table's rows a \\bottomrule above it, and
  '∗p<0.1,' a label baked into the table's figure (`LinesMixin.sentence_space`);
- such a note's first line ends at the table's rules, and measured at the page's margin its next
  word would have fitted: its second line was a paragraph of its own
  (`ParagraphsMixin.ends_under_figure`).

And what must hold still: two columns' gutter after a line ending on a full stop, abutting
columns after one."""

from beamer2slides import ir
from beamer2slides.classify import PageClassifier, classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

from .test_column_gutters import Word, lines, together, words

W, H = 362.83, 272.13

# r_tabnote2.tex: the last rows of a dcolumn table, its \bottomrule (63.42-299.42 at 189.55)
# and its note justified under it
TABLE_FOOT: list[Word] = [
    ('Firm', 69.39, 87.33, 143.94, 152.91, 150.95, 8.97, 'LMSans9-Regular'),
    ('FE', 90.40, 101.21, 143.94, 152.91, 150.95, 8.97, 'LMSans9-Regular'),
    ('Yes', 152.58, 165.58, 143.94, 152.91, 150.95, 8.97, 'LMSans9-Regular'),
    ('Yes', 208.73, 221.73, 143.94, 152.91, 150.95, 8.97, 'LMSans9-Regular'),
    ('Yes', 264.87, 277.87, 143.94, 152.91, 150.95, 8.97, 'LMSans9-Regular'),
    ('Year', 69.39, 86.18, 154.90, 163.87, 161.91, 8.97, 'LMSans9-Regular'),
    ('FE', 89.24, 100.05, 154.90, 163.87, 161.91, 8.97, 'LMSans9-Regular'),
    ('Yes', 152.57, 165.58, 154.90, 163.87, 161.91, 8.97, 'LMSans9-Regular'),
    ('Yes', 208.72, 221.72, 154.90, 163.87, 161.91, 8.97, 'LMSans9-Regular'),
    ('Yes', 264.86, 277.86, 154.90, 163.87, 161.91, 8.97, 'LMSans9-Regular'),
    ('Observations', 69.39, 118.79, 165.86, 174.82, 172.87, 8.97, 'LMSans9-Regular'),
    ('286,004', 143.96, 174.11, 165.86, 174.82, 172.87, 8.97, 'LMSans9-Regular'),
    ('286,004', 200.06, 230.21, 165.86, 174.82, 172.87, 8.97, 'LMSans9-Regular'),
    ('41,230', 258.47, 284.02, 165.86, 174.82, 172.87, 8.97, 'LMSans9-Regular'),
    ('R', 69.39, 75.36, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Oblique'),
    ('2', 76.09, 79.27, 175.40, 181.38, 180.08, 5.98, 'LMSans8-Regular'),
    ('0', 146.32, 150.92, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Regular'),
    ('.', 150.92, 153.48, 176.88, 185.84, 183.89, 8.97, 'LMMathItalic9-Regular'),
    ('61', 153.48, 162.68, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Regular'),
    ('0', 202.46, 207.06, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Regular'),
    ('.', 207.08, 209.64, 176.88, 185.84, 183.89, 8.97, 'LMMathItalic9-Regular'),
    ('74', 209.64, 218.84, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Regular'),
    ('0', 258.61, 263.21, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Regular'),
    ('.', 263.24, 265.79, 176.88, 185.84, 183.89, 8.97, 'LMMathItalic9-Regular'),
    ('12', 265.80, 275.00, 176.88, 185.84, 183.89, 8.97, 'LMSans9-Regular'),
    ('Standard', 77.24, 108.88, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('errors', 112.81, 132.47, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('clustered', 136.41, 167.63, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('by', 171.56, 179.59, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('firm', 183.53, 197.67, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('in', 201.60, 207.99, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('parentheses.', 211.92, 254.92, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('∗', 262.20, 266.01, 191.88, 197.86, 196.63, 5.98, 'LMMathSymbols6-Regular'),
    ('p', 266.51, 270.88, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Oblique'),
    ('<', 275.45, 282.04, 193.22, 201.19, 199.44, 7.97, 'LMMathItalic8-Regular'),
    ('0', 286.25, 290.48, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('.', 290.48, 292.83, 193.22, 201.19, 199.44, 7.97, 'LMMathItalic8-Regular'),
    ('1,', 292.83, 299.42, 193.22, 201.19, 199.44, 7.97, 'LMSans8-Regular'),
    ('∗∗', 77.24, 84.87, 201.35, 207.32, 206.10, 5.98, 'LMMathSymbols6-Regular'),
    ('p', 85.37, 89.74, 202.68, 210.65, 208.91, 7.97, 'LMSans8-Oblique'),
    ('<', 92.46, 99.04, 202.68, 210.65, 208.91, 7.97, 'LMMathItalic8-Regular'),
    (' 0', 99.04, 105.63, 202.68, 210.65, 208.91, 7.97, 'LMSans8-Regular'),
    ('.', 105.63, 107.98, 202.68, 210.65, 208.91, 7.97, 'LMMathItalic8-Regular'),
    ('05,', 107.98, 118.80, 202.68, 210.65, 208.91, 7.97, 'LMSans8-Regular'),
]


def test_a_sentence_space_in_a_table_note_is_no_gutter() -> None:
    """0.92 em after 'parentheses.' among the line's 0.49 em word spaces is \\nonfrenchspacing's
    stretched sentence space, whatever column gaps the table's rows above run across it."""
    found = lines(TABLE_FOOT)
    assert together(found, "parentheses.", "∗", "p", "<", "1,"), found
    spans = words(TABLE_FOOT)
    a, b = next(s for s in spans if s.text == "parentheses."), next(s for s in spans if s.text == "∗")
    assert not PageClassifier.gutter(spans, a, b, 7.97)


def justified(row: list[str], x0: float, x1: float, base: float, size: float, space: float) -> list[Word]:
    """A justified line of `row`'s words from x0 to x1, `space` em between them."""
    gaps = space * size * (len(row) - 1)
    pitch = (x1 - x0 - gaps) / sum(len(w) for w in row)
    out: list[Word] = []
    x = x0
    for w in row:
        out.append((w, x, x + pitch * len(w), base - 8.52, base + 2.39, base, size, 'CMSS10'))
        x += pitch * len(w) + space * size
    return out


COLUMN_ROWS = [(["Reefs", "grow", "slowly", "in", "warm"], ["water", "where", "the", "light", "reaches"]),
               (["and", "clear", "seas", "that", "hold"], ["down", "to", "the", "corals", "below"]),
               (["their", "colonies", "on", "the", "reef."], ["Surveys", "count", "them", "every", "year"]),
               (["Bleaching", "follows", "every", "long"], ["along", "diver", "transects", "on", "the"]),
               (["heatwave", "within", "a", "few", "weeks."], ["outer", "slope", "of", "each", "site"])]


def test_two_columns_after_a_full_stop_keep_their_gutter() -> None:
    """Two justified columns 1.4 em apart, the left one's lines ending on 'reef.' and 'weeks.':
    the gutter is 3.5 of the lines' 0.4 em word spaces, no sentence's."""
    rows: list[Word] = []
    for k, (left, right) in enumerate(COLUMN_ROWS):
        base = 100.0 + 13.55 * k
        rows += justified(left, 28.35, 170.0, base, 10.91, 0.4) + justified(right, 185.27, 334.48, base, 10.91, 0.4)
    found = lines(rows)
    assert not together(found, "reef.", "Surveys") and not together(found, "weeks.", "outer"), found
    spans = words(rows)
    a, b = next(s for s in spans if s.text == "reef."), next(s for s in spans if s.text == "Surveys")
    assert PageClassifier.gutter(spans, a, b, 10.91)


def raw_span(k: int, w: Word) -> RawSpan:
    text, x0, x1, y0, y1, base, size, font = w
    return {"id": f"p0s{k}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
            "origin": [x0, base], "bbox": [x0, y0, x1, y1], "dir": [1.0, 0.0], "smallcaps": False}


def rule(k: int, x0: float, x1: float, y: float, width: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def slide(rows: list[Word], drawings: list[RawDrawing], body: float) -> ir.Slide:
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": [raw_span(k, w) for k, w in enumerate(rows)],
                    "images": [], "drawings": drawings, "links": [], "frame_label": None}
    return classify_page(raw, body)


def text_of(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"])


# r_tabnote.tex frame 1: a booktabs table (rules 78.09-284.75) and its threeparttable note, whose
# first line ends at 284.74
NOTED_TABLE: list[Word] = [
    ('ROA', 152.93, 171.59, 99.88, 108.85, 106.89, 8.97, 'LMSans9-Regular'),
    ('Wage', 194.27, 215.84, 99.88, 108.85, 106.89, 8.97, 'LMSans9-Regular'),
    ('share', 218.91, 238.60, 99.88, 108.85, 106.89, 8.97, 'LMSans9-Regular'),
    ('Exit', 256.97, 272.26, 99.88, 108.85, 106.89, 8.97, 'LMSans9-Regular'),
    ('Bite', 84.07, 99.82, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('×', 102.91, 110.08, 116.36, 125.33, 123.48, 8.97, 'LMMathSymbols9-Regular'),
    ('Post', 113.15, 130.24, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('−', 142.21, 149.38, 116.36, 125.33, 123.48, 8.97, 'LMMathSymbols9-Regular'),
    ('0', 149.38, 153.98, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('.', 153.99, 156.54, 116.48, 125.44, 123.48, 8.97, 'LMMathItalic9-Regular'),
    ('021', 156.55, 170.35, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('∗∗∗', 170.37, 181.81, 114.92, 120.90, 119.67, 5.98, 'LMMathSymbols6-Regular'),
    ('0', 200.00, 204.60, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('.', 204.60, 207.16, 116.48, 125.44, 123.48, 8.97, 'LMMathItalic9-Regular'),
    ('043', 207.16, 220.96, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('∗∗∗', 220.99, 232.43, 114.92, 120.90, 119.67, 5.98, 'LMMathSymbols6-Regular'),
    ('0.004', 254.19, 275.15, 116.48, 125.44, 123.48, 8.97, 'LMSans9-Regular'),
    ('(0.006)', 148.19, 176.30, 127.43, 136.40, 134.44, 8.97, 'LMSans9-Regular'),
    ('(0.009)', 202.34, 230.45, 127.43, 136.40, 134.44, 8.97, 'LMSans9-Regular'),
    ('(0.003)', 250.51, 278.62, 127.43, 136.40, 134.44, 8.97, 'LMSans9-Regular'),
    ('Standard', 91.91, 123.55, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('errors', 126.36, 146.01, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('clustered', 148.83, 180.05, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('by', 182.85, 190.88, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('firm', 193.69, 207.83, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('in', 210.63, 217.02, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('parentheses.', 219.83, 262.82, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Regular'),
    ('∗', 266.76, 270.57, 142.44, 148.42, 147.19, 5.98, 'LMMathSymbols6-Regular'),
    ('p', 271.08, 275.44, 143.77, 151.74, 150.00, 7.97, 'LMSans8-Oblique'),
    ('<', 278.16, 284.74, 143.77, 151.74, 150.00, 7.97, 'LMMathItalic8-Regular'),
    ('0', 91.91, 96.14, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Regular'),
    ('.', 96.15, 98.50, 153.24, 161.21, 159.47, 7.97, 'LMMathItalic8-Regular'),
    ('1,', 98.50, 105.08, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Regular'),
    ('∗∗', 107.91, 115.54, 151.90, 157.88, 156.65, 5.98, 'LMMathSymbols6-Regular'),
    ('p', 116.04, 120.41, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Oblique'),
    ('<', 123.13, 129.71, 153.24, 161.21, 159.47, 7.97, 'LMMathItalic8-Regular'),
    (' 0', 129.71, 136.30, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Regular'),
    ('.', 136.30, 138.65, 153.24, 161.21, 159.47, 7.97, 'LMMathItalic8-Regular'),
    ('05,', 138.65, 149.47, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Regular'),
]
NOTED_RULES = [rule(0, 78.09, 284.75, 95.64, 0.87), rule(1, 78.09, 284.75, 112.39, 0.54),
               rule(2, 78.09, 284.75, 140.10, 0.87)]


def test_a_table_note_justified_to_the_tables_width_is_one_paragraph() -> None:
    """The note's first line ends at the rules' right edge (284.74 under 284.75): that is its
    measure, and '0.1,' (to 300.3) would not have fitted on it, short of the page's 333.8."""
    found = [text_of(p) for e in slide(NOTED_TABLE, NOTED_RULES, 10.91)["elements"] if e["kind"] == "text"
             for p in e["paragraphs"]]
    (note,) = [t for t in found if "Standard" in t]
    assert "parentheses." in note and "05," in note, found


def test_a_line_ending_short_of_the_table_above_is_measured_at_the_page() -> None:
    """A note line ending 20 pt short of the rules' edge says nothing of its measure: a next
    line whose first word would have fitted under the page's margin is a paragraph of its own."""
    rows = [w for w in NOTED_TABLE if w[5] < 140 or w[0] in ("Standard", "errors", "clustered", "by", "firm")]
    rows += [("Firms", 91.91, 113.0, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Regular'),
             ("are", 116.0, 128.0, 153.24, 161.21, 159.47, 7.97, 'LMSans8-Regular')]
    found = [text_of(p) for e in slide(rows, NOTED_RULES, 10.91)["elements"] if e["kind"] == "text"
             for p in e["paragraphs"]]
    assert not any("firm" in t and "Firms" in t for t in found), found


# variations h_columns h1: [T,onlytextwidth] columns, 'run.' ending its line 0.18 em before the
# next column's 'Hard', under their bold headings
ABUTTING: list[Word] = [
    ('Pros', 28.35, 50.66, 115.90, 126.81, 124.43, 10.91, 'CMSSBX10'),
    ('Easy', 28.35, 49.30, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('to', 52.94, 62.33, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('deploy', 65.97, 94.85, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('and', 98.48, 114.98, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('cheap', 118.62, 144.80, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('to', 148.43, 157.83, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('run.', 161.46, 179.46, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('Cons', 181.42, 205.79, 115.90, 126.81, 124.43, 10.91, 'CMSSBX10'),
    ('Hard', 181.42, 203.42, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('to', 207.06, 216.46, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('debug', 220.09, 247.28, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('when', 250.91, 274.46, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('it', 278.09, 284.63, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
    ('fails.', 288.27, 309.23, 129.45, 140.36, 137.98, 10.91, 'CMSS10'),
]


def test_abutting_columns_after_a_full_stop_stay_apart() -> None:
    """'run.' 0.18 em before the next column, narrower than its line's 0.33 em word spaces: no
    sentence's space, and the columns part there."""
    found = lines(ABUTTING)
    assert not together(found, "run.", "Hard"), found
