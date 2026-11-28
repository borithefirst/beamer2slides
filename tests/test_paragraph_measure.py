"""Whether a line continues the paragraph above it, measured against the right end of the text
it is set in (`classify_paragraphs.continues`, `find_hfill_pieces`, the page's `text_margin`), on
pages taken from pdflatex PDFs (the review's hunt reproducers, their geometry as extract read
it, trimmed to what matters)."""

from beamer2slides.classify import classify_page
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

Word = tuple[str, str, float, float, float, float]
"""(text, font, size, x0, x1, baseline)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 0.78 * size, x1, base + 0.22 * size], "dir": [1.0, 0.0],
             "smallcaps": False}
            for i, (text, font, size, x0, x1, base) in enumerate(words)]


def drawing(k: int, path: list[PathItem], fill: str | None, stroke: str | None, width: float | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": "s" if fill is None else "f", "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": stroke, "width": width,
            "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def rule(k: int, x0: float, x1: float, y: float) -> RawDrawing:
    return drawing(k, [("l", [[x0, y], [x1, y]])], None, "#000000", 0.4)


def box(k: int, x0: float, y0: float, x1: float, y1: float, fill: str) -> RawDrawing:
    return drawing(k, [("re", [[x0, y0], [x1, y1]])], fill, None, None)


def page(size: tuple[float, float], words: list[Word], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [size[0], size[1]], "spans": spans(words), "images": [],
            "drawings": drawings, "links": [], "frame_label": None}


def paragraphs(p: RawPage, body: float) -> list[str]:
    slide = classify_page(p, body)
    return ["".join(r["text"] for r in par["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for par in e["paragraphs"]]


def words_of(font: str, size: float, baseline: float, placed: list[tuple[str, float, float]]) -> list[Word]:
    return [(text, font, size, x0, x1, baseline) for text, x0, x1 in placed]


SS10, SS12 = "CMSS10", "CMSS12"
WIDE = (453.54, 255.12)  # aspectratio=169
PLAIN = (362.83, 272.13)


def test_a_right_column_paragraph_beside_a_table_is_measured_against_the_body_margin():
    """r3_right_column_split (default theme, 16:9): a tabular in the left column, prose in the
    right. No body line starts left of 0.2 W (the table's cells are a picture's), so the margin
    was the frame title's edge, 8.5 pt (beamer sets it left of the 28.45 pt margin): 'cases.'
    seemed to fit after 'most' within 445 pt and was cut off its line."""
    words = words_of(SS12, 14.346, 21.06, [("Results", 8.5, 50.11)])
    for base, row in ((112.49, [("Deck", 24.88, 47.76), ("Native", 69.47, 98.84)]),
                      (126.44, [("Basic", 24.88, 49.0), ("100%", 73.41, 98.86)]),
                      (139.99, [("Figures", 24.88, 57.5), ("85%", 78.85, 98.85)])):
        words += words_of(SS10, 10.909, base, row)
    words += words_of(SS10, 10.909, 110.18, [
        ("Theme", 236.22, 267.62), ("content", 271.25, 305.53), ("is", 309.17, 315.94), ("handled", 319.58, 354.77),
        ("well", 358.4, 375.59), ("in", 379.23, 387.45), ("most", 391.09, 413.32)])
    words += words_of(SS10, 10.909, 123.73, [("cases.", 236.22, 262.52)])
    rules = [rule(k, 18.9, 104.87, y) for k, y in enumerate((102.81, 116.76, 144.25))]
    assert "Theme content is handled well in most cases." in paragraphs(page(WIDE, words, rules), 10.9)


def card_items() -> list[Word]:
    """Two itemize items in a tcolorbox 0.65 \\textwidth wide, centred, titled (r_card frame 1)."""
    words = words_of(SS12, 14.346, 21.06, [("Takeaways", 8.5, 69.88)])
    words += words_of(SS10, 10.909, 100.57, [("Key", 97.51, 114.96), ("takeaways", 118.59, 163.85)])
    for bullet, rows in ((121.77, [(123.02, [("Reservations", 119.33, 176.01), ("must", 179.65, 202.05),
                                             ("expire", 205.7, 232.36), ("on", 235.99, 247.08)]),
                                   (136.57, [("their", 119.33, 140.06), ("own", 143.69, 161.93), ("after", 165.56, 186.63),
                                             ("a", 190.26, 195.5), ("timeout", 199.13, 234.19)])]),
                         (151.86, [(153.11, [("Every", 119.33, 144.47), ("write", 148.1, 170.65), ("goes", 174.29, 194.53),
                                             ("through", 198.16, 233.61), ("one", 237.25, 253.17)]),
                                   (166.66, [("shard", 119.33, 143.42), ("per", 147.05, 161.55),
                                             ("tenant", 165.19, 194.4)])])):
        words.append(("▶", "MSAM10", 10.909, 105.39, 113.87, bullet))
        for base, row in rows:
            words += words_of(SS10, 10.909, base, row)
    return words


def test_wrapped_items_in_a_narrow_card_are_measured_against_its_inner_edge():
    """Nothing stands beside the card, so its items were measured against the page margin
    (334 pt): 'their' (reach 271 pt) seemed to fit after 'on' and every item's second line was
    a paragraph of its own. The card's text ends where its left pad mirrors: 263 pt."""
    panels = [box(0, 81.92, 88.74, 280.91, 178.7, "#000099"), box(1, 83.34, 106.94, 279.5, 177.28, "#f2f2ff")]
    texts = paragraphs(page(PLAIN, card_items(), panels), 10.9)
    assert "Reservations must expire on their own after a timeout" in texts, texts
    assert "Every write goes through one shard per tenant" in texts, texts


def test_lines_broken_by_hand_in_a_card_stay_apart():
    """The inner edge is the card's measure, not its widest line: 'one' would have fitted after
    'through' (reach 253 pt, the edge 263), so TeX's line was ended by hand (\\\\) and the next
    is a paragraph of its own."""
    words = [w for w in card_items() if w[5] < 150]
    words += words_of(SS10, 10.909, 153.11, [("Every", 119.33, 144.47), ("write", 148.1, 170.65),
                                              ("goes", 174.29, 194.53), ("through", 198.16, 233.61)])
    words += words_of(SS10, 10.909, 166.66, [("one", 119.33, 135.25), ("shard", 138.88, 162.97)])
    words.append(("▶", "MSAM10", 10.909, 105.39, 113.87, 151.86))
    panels = [box(0, 81.92, 88.74, 280.91, 178.7, "#000099"), box(1, 83.34, 106.94, 279.5, 177.28, "#f2f2ff")]
    texts = paragraphs(page(PLAIN, words, panels), 10.9)
    assert "Every write goes through" in texts and "one shard" in texts, texts


SSI10 = "CMSSI10"
QUOTE_FIRST = [("A", 66.53, 73.79), ("longer", 78.86, 106.55), ("quotation", 111.63, 155.13),
               ("environment", 160.19, 216.17), ("that", 221.24, 239.98), ("has", 245.06, 260.09), ("a", 265.16, 270.4),
               ("first-line", 275.47, 312.45)]
QUOTE_LAST = [("indent", 50.16, 78.43), ("and", 82.06, 98.56), ("goes", 102.19, 122.43), ("on", 126.07, 137.15),
              ("for", 140.79, 152.98), ("a", 156.62, 161.85), ("while", 165.5, 188.61), ("so", 192.25, 201.88),
              ("that", 205.51, 224.25), ("it", 227.9, 234.43), ("wraps.", 238.06, 267.3)]
PLAIN_FIRST = [("Plain", 50.16, 73.18), ("paragraph", 76.82, 122.0), ("with", 125.63, 145.26), ("a", 148.89, 154.13),
               ("parindent", 157.76, 200.31), ("of", 203.95, 212.73), ("two", 216.37, 232.6), ("em", 236.24, 249.75),
               ("that", 253.38, 272.12), ("goes", 275.75, 295.99), ("on", 299.62, 310.71), ("long", 314.35, 333.49)]
PLAIN_LAST = [("enough", 28.35, 60.99), ("to", 64.62, 74.01), ("wrap", 77.66, 99.69), ("onto", 103.32, 123.8),
              ("a", 127.43, 132.67), ("second", 136.31, 166.89), ("line", 170.52, 186.19), ("here.", 189.82, 211.88)]


def parindent_page(first: list[tuple[str, float, float]], last: list[tuple[str, float, float]], font: str) -> RawPage:
    """A frame title and a body line at the margin (28.35 pt) above a two-line paragraph."""
    words = words_of(SS12, 14.346, 21.06, [("Quotation", 8.5, 67.44)])
    words += words_of(SS10, 10.909, 70.0, [("Before", 28.35, 60.0), ("it.", 63.6, 75.0)])
    words += words_of(font, 10.909, 91.21, first) + words_of(font, 10.909, 104.76, last)
    return page(PLAIN, words, [])


def test_a_two_line_quotation_keeps_its_indented_first_line():
    """\\begin{quotation}: the first line set in 1.5 em, justified to 312.45 where the quotation's
    left edge (50.16) mirrors; the second, its last, ends ragged, so the two lines never end
    together and the quotation was cut in two."""
    texts = paragraphs(parindent_page(QUOTE_FIRST, QUOTE_LAST, SSI10), 10.9)
    assert "A longer quotation environment that has a first-line indent and goes on for a while so that it wraps." \
        in texts, texts


def test_a_ragged_paragraph_with_a_parindent_keeps_its_first_line():
    """\\parindent 2 em in ragged beamer text: the first line ends at 333.49, a word short of
    nothing (the margin mirrors at 334.48), the next starts at the margin."""
    texts = paragraphs(parindent_page(PLAIN_FIRST, PLAIN_LAST, SS10), 10.9)
    assert "Plain paragraph with a parindent of two em that goes on long enough to wrap onto a second line here." \
        in texts, texts


def test_an_indented_line_ending_short_of_the_measure_is_its_own_paragraph():
    """An indented line ending at 295.99, where 'on' of the line under it (reach 310 pt) would
    have fitted before the margin mirrors (334.48): ended by hand, and the line under it opens
    a paragraph of its own."""
    last = [("on", 28.35, 39.44), ("long", 43.08, 62.22), ("enough", 65.85, 98.49)]
    texts = paragraphs(parindent_page(PLAIN_FIRST[:-2], last, SS10), 10.9)
    assert "Plain paragraph with a parindent of two em that goes" in texts, texts


def test_a_line_centred_on_the_page_takes_no_line_above_for_its_parindent():
    """A matrix's rows: '1 0 0' (174.43-210.71) over a row centred on the page and wider, set in
    2.7 em less. A centred line ends where its own left edge mirrors (217.98): that is no
    measure the line above ended at, and the rows stay apart."""
    words = words_of(SS12, 14.346, 21.06, [("Identity", 8.5, 52.42)])
    words += words_of(SS10, 10.909, 70.0, [("Before", 28.35, 60.0), ("it.", 63.6, 75.0)])
    words += words_of(SS10, 10.909, 118.13, [("one", 174.43, 190.0), ("two", 194.0, 210.71)])
    words += words_of(SS10, 10.909, 131.7, [("Centred", 144.85, 180.0), ("line", 183.6, 217.98)])
    texts = paragraphs(page(PLAIN, words, []), 10.9)
    assert "one two" in texts and "Centred line" in texts, texts
