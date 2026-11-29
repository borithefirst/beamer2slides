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


THREE_COLUMNS = {
    115.18: [("The", 19.53, 35.87), ("storage", 39.19, 68.9), ("team", 72.21, 92.93),
             ("The", 133.97, 150.3), ("serving", 153.62, 182.34), ("team", 185.67, 206.38),
             ("The", 248.4, 264.74), ("SRE", 268.06, 285.96), ("team", 289.29, 310.0), ("owns", 313.32, 333.78)],
    127.14: [("owns", 19.53, 39.99), ("the", 43.32, 56.48), ("quota", 59.8, 83.44), ("service", 86.76, 114.21),
             ("owns", 133.97, 154.43), ("the", 157.76, 170.92), ("frontends", 174.23, 212.91),
             ("the", 248.4, 261.56), ("alerts", 264.88, 287.26), ("and", 290.59, 305.66), ("will", 308.97, 322.89)],
    139.09: [("and", 19.53, 34.59), ("its", 37.91, 47.7), ("database", 51.02, 87.48), ("and", 90.8, 105.87),
             ("and", 133.97, 149.03), ("will", 152.35, 166.26), ("switch", 169.59, 195.74), ("reads", 199.06, 220.62),
             ("watch", 248.4, 272.87), ("the", 276.02, 289.18), ("error", 292.33, 311.65), ("budget", 314.8, 343.22)],
    151.05: [("will", 19.53, 33.45), ("run", 36.77, 50.44), ("the", 53.77, 66.93), ("migration.", 70.25, 112.54),
             ("after", 133.97, 153.2), ("the", 156.52, 169.68), ("backfill", 173.01, 202.3), ("ends.", 205.62, 226.9),
             ("during", 248.4, 274.57), ("the", 277.89, 291.05), ("cutover.", 294.38, 327.69)],
}


def test_a_right_column_line_ending_at_the_margin_is_no_hfill_piece():
    """Three \\small prose columns: the right one's line 'watch the error budget' ends at
    343.22, the margin mirroring at 343.30, short and on the rows of the other columns' lines -
    an \\hfill piece by its shape, cutting each column's paragraph after that row. Its column's
    other lines start where it starts and end short of it."""
    words = words_of(SS12, 14.346, 21.06, [("Three", 8.5, 42.52), ("teams", 47.2, 81.7)])
    for base, row in THREE_COLUMNS.items():
        words += words_of(SS10, 9.963, base, row)
    texts = paragraphs(page(PLAIN, words, []), 10.0)
    for column in ("The storage team owns the quota service and its database and will run the migration.",
                   "The serving team owns the frontends and will switch reads after the backfill ends.",
                   "The SRE team owns the alerts and will watch the error budget during the cutover."):
        assert column in texts, texts


def test_hfill_pieces_stacked_at_one_edge_are_still_pieces():
    """Two rows each with a number pushed to the margin by \\hfill, '(1)' over '(2)': the pieces
    start at one edge, but end together - no column's lines. The second row's long first word
    would not have fitted after the first row's words: only the pieces say TeX ended the row."""
    words = words_of(SS12, 14.346, 21.06, [("Claims", 8.5, 50.0)])
    words += words_of(SS10, 10.909, 100.0, [("Every", 28.35, 54.0), ("shard", 57.6, 82.0), ("is", 85.6, 92.0),
                                            ("replicated", 95.6, 145.0), ("across", 148.6, 180.0), ("three", 183.6, 208.0),
                                            ("zones", 211.6, 250.0), ("(1)", 320.0, 334.4)])
    words += words_of(SS10, 10.909, 113.55, [("Internationalisation", 28.35, 118.35), ("waits.", 121.95, 150.0),
                                             ("(2)", 320.0, 334.4)])
    texts = paragraphs(page(PLAIN, words, []), 10.9)
    assert not any("zones" in t and "Internationalisation" in t for t in texts), texts


def test_two_footnotes_beside_the_navigation_symbols_are_two_paragraphs():
    """The navigation symbols stand right of the second footnote, so the notes' column was
    measured by the first note's own line and '2Second footnote.' seemed its wrapped tail. A
    line opening on a raised mark under a line that opened on one is the next note."""
    words = words_of(SS12, 14.346, 21.06, [("Two", 8.5, 34.24), ("footnotes", 38.92, 93.59)])
    words += words_of(SS10, 10.909, 116.14, [("Structure", 28.35, 70.66), ("text", 74.3, 92.04)])
    words += [("1", "CMSS8", 5.978, 41.26, 44.43, 253.31)] + words_of("CMSS9", 8.966, 257.12, [
        ("A", 44.93, 51.08), ("footnote", 54.16, 86.52), ("at", 89.6, 97.34), ("the", 100.41, 112.58),
        ("bottom.", 115.65, 146.39)])
    words += [("2", "CMSS8", 5.978, 41.26, 44.43, 264.33)] + words_of("CMSS9", 8.966, 268.14, [
        ("Second", 44.93, 72.34), ("footnote.", 75.4, 110.33)])
    navigation = [drawing(k, [("re", [[x0, 264.64], [x1, 268.64]])], None, "#adade0", 0.4)
                  for k, (x0, x1) in enumerate(((256.73, 272.73), (278.07, 294.07), (299.4, 315.4), (340.88, 359.28)))]
    texts = paragraphs(page(PLAIN, words, navigation), 10.9)
    assert "1A footnote at the bottom." in texts and "2Second footnote." in texts, texts


def test_a_wrapped_footnote_beside_the_navigation_symbols_stays_whole():
    """beamer's footnote: the mark set in 1.44 em, the note's wrapped line at the margin. Its
    first line ends at 327.51, 'onto' (reach 347 pt) past where the margin mirrors (334.48): one
    note, its mark the \\parindent of its first line, and the next note its own paragraph."""
    words = words_of(SS12, 14.346, 21.06, [("Two", 8.5, 34.24), ("footnotes", 38.92, 93.59)])
    words += words_of(SS10, 10.909, 116.14, [("Structure", 28.35, 70.66), ("text", 74.3, 92.04)])
    words += [("1", "CMSS8", 5.978, 41.26, 44.43, 242.35)] + words_of("CMSS9", 8.966, 246.16, [
        ("A", 44.93, 51.08), ("footnote", 54.16, 86.52), ("at", 89.6, 97.34), ("the", 100.41, 112.58),
        ("bottom", 115.65, 143.83), ("of", 146.9, 154.32), ("the", 157.39, 169.56), ("frame", 172.62, 194.41),
        ("that", 197.49, 213.31), ("runs", 216.39, 232.57), ("on", 235.64, 244.99), ("long", 248.07, 264.22),
        ("enough", 267.28, 294.83), ("to", 297.9, 305.83), ("wrap", 308.9, 327.51)])
    words += words_of("CMSS9", 8.966, 257.12, [("onto", 28.35, 45.62), ("a", 48.7, 53.12), ("second", 56.19, 82.0),
                                              ("line", 85.08, 98.31), ("here.", 101.38, 120.01)])
    words += [("2", "CMSS8", 5.978, 41.26, 44.43, 264.33)] + words_of("CMSS9", 8.966, 268.14, [
        ("Second", 44.93, 72.34), ("footnote.", 75.4, 110.33)])
    navigation = [drawing(k, [("re", [[x0, 264.64], [x1, 268.64]])], None, "#adade0", 0.4)
                  for k, (x0, x1) in enumerate(((256.73, 272.73), (278.07, 294.07), (299.4, 315.4), (340.88, 359.28)))]
    texts = paragraphs(page(PLAIN, words, navigation), 10.9)
    assert "1A footnote at the bottom of the frame that runs on long enough to wrap onto a second line here." \
        in texts, texts
    assert "2Second footnote." in texts, texts


SS8 = "CMSS8"
NOTE_FIRST = [("***", 28.35, 41.04), ("p", 43.86, 48.23), ("<", 51.05, 53.73), ("0.001,", 56.55, 78.18),
              ("two-way", 81.01, 109.69), ("ANOVA", 112.52, 140.73), ("with", 143.55, 158.77), ("Tukey’s", 161.59, 188.19),
              ("post-hoc", 191.01, 221.56), ("test;", 224.38, 239.84), ("n", 242.67, 247.04), ("=", 249.86, 256.44),
              ("12", 259.26, 267.73), ("mice", 270.55, 286.81), ("per", 289.63, 300.88), ("group,", 303.7, 326.14)]
NOTE_LAST = [("three", 28.35, 46.18), ("independent", 49.0, 91.8), ("experiments,", 94.62, 139.04), ("data", 141.86, 157.41),
             ("shown", 160.24, 181.99), ("as", 184.82, 192.12), ("mean", 194.95, 213.86), ("and", 216.68, 229.48),
             ("SEM.", 232.3, 251.82)]


def note_page(first: list[tuple[str, float, float]], last: list[tuple[str, float, float]]) -> RawPage:
    """A body line, then a \\scriptsize note in a group closed before the paragraph ends
    ({\\scriptsize ...} with no \\par inside, talks r_smallpar): TeX sets its lines at the
    outer \\baselineskip, 13.55 pt at 11pt - 1.70 em of their own size."""
    words = words_of(SS12, 14.346, 21.06, [("Results", 8.5, 60.0)])
    words += words_of(SS10, 10.909, 115.33, [("Results", 28.35, 60.75), ("were", 64.38, 84.94), ("consistent", 88.58, 133.8)])
    words += words_of(SS8, 7.97, 134.55, first) + words_of(SS8, 7.97, 148.1, last)
    return page(PLAIN, words, [])


def test_a_small_note_set_at_the_body_pitch_stays_one_paragraph():
    """'three' (reach 346 pt) would not have fitted after 'group,' (326.14) before the margin
    mirrors (334.48): a wrap, 13.55 pt below - over the 1.45 em a line's own size allowed, and
    the note was two paragraphs."""
    texts = paragraphs(note_page(NOTE_FIRST, NOTE_LAST), 10.9)
    assert " ".join(w for w, _, _ in NOTE_FIRST + NOTE_LAST) in texts, texts


def test_small_lines_broken_by_hand_at_the_body_pitch_stay_apart():
    """The same note broken by hand after 'with' (\\\\): 'Tukey’s' would have fitted above."""
    texts = paragraphs(note_page(NOTE_FIRST[:7], NOTE_LAST), 10.9)
    assert "*** p < 0.001, two-way ANOVA with" in texts, texts


def test_a_tiny_credit_under_a_picture_in_a_column_stays_one_paragraph():
    """{\\tiny Image: ...} under a \\rule in a column 0.45 \\textwidth wide: 13.55 pt between its
    lines, 2.27 em of its 5.98 pt."""
    words = words_of(SS12, 14.346, 21.06, [("Credit", 8.5, 44.04)])
    words += words_of(SS10, 10.909, 99.74, [("Some", 24.0, 49.01), ("text", 52.65, 70.4), ("on", 74.04, 85.12),
                                            ("the", 88.76, 103.17), ("left.", 106.8, 124.53)])
    words += words_of(SS8, 5.978, 162.41, [("Image:", 201.07, 218.68), ("SA-beta-gal", 221.5, 252.84),
                                           ("staining,", 254.96, 277.24), ("courtesy", 279.36, 301.26),
                                           ("of", 303.38, 308.49), ("the", 310.61, 318.99)])
    words += words_of(SS8, 5.978, 175.96, [("Histology", 201.07, 225.75), ("Core", 227.86, 239.9),
                                           ("facility", 242.01, 259.4)])
    texts = paragraphs(page(PLAIN, words, [box(0, 201.07, 92.17, 338.83, 148.86, "#000000")]), 10.9)
    assert "Image: SA-beta-gal staining, courtesy of the Histology Core facility" in texts, texts


SFSS9 = "SFSS0900"
BIBLIOGRAPHY = {  # beamer's \small thebibliography at 11pt, 16:9 (talks ml p14), \itemsep apart
    95.7: [("Tim", 10.91, 26.72), ("Dettmers", 29.78, 65.25), ("and", 68.33, 82.25), ("Artidoro", 85.32, 116.99),
           ("Pagnoni.", 120.06, 153.57), ("Qlora:", 157.65, 181.13), ("Efficient", 185.22, 216.7),
           ("finetuning", 219.77, 257.92), ("of", 260.99, 268.41), ("quantized", 271.48, 308.52), ("llms.", 311.59, 329.38),
           ("NeurIPS,", 333.76, 368.42), ("2023.", 371.48, 392.44)],
    110.75: [("Alexey", 10.91, 35.92), ("Dosovitskiy", 38.99, 82.59), ("and", 85.66, 99.59), ("Lucas", 102.66, 124.47),
             ("Beyer.", 127.54, 151.55), ("An", 155.63, 166.53), ("image", 169.61, 192.23), ("is", 195.29, 201.01),
             ("worth", 204.09, 225.69), ("16x16", 228.77, 251.41), ("words.", 254.47, 278.83), ("ICLR,", 283.2, 305.21),
             ("2021.", 308.28, 329.23)],
    125.8: [("Kaiming", 10.91, 42.8), ("He,", 45.87, 59.02), ("Xiangyu", 62.1, 93.21), ("Zhang,", 96.29, 122.99),
            ("Shaoqing", 126.06, 161.5), ("Ren,", 164.57, 181.93), ("and", 185.0, 198.93), ("Jian", 201.99, 217.72),
            ("Sun.", 220.79, 237.97), ("Deep", 242.05, 261.64), ("residual", 264.7, 293.78), ("learning.", 296.86, 329.31),
            ("In", 333.39, 340.72), ("CVPR,", 344.15, 370.61), ("2016.", 373.69, 394.63)],
    140.85: [("Edward", 10.91, 39.3), ("Hu", 42.37, 53.63), ("and", 56.7, 70.63), ("Yelong", 73.7, 99.32),
             ("Shen.", 102.38, 123.64), ("Lora:", 127.73, 147.22), ("Low-rank", 151.31, 186.87), ("adaptation", 189.93, 230.9),
             ("of", 233.98, 241.39), ("large", 244.46, 262.66), ("language", 265.73, 299.56), ("models.", 302.63, 331.92),
             ("ICLR,", 336.32, 358.33), ("2022.", 361.39, 382.35)],
}


def test_bibliography_entries_a_little_further_apart_than_the_body_pitch_stay_apart():
    """\\small entries stand 15.05 pt apart, 1.38 em of the 10.9 pt body: not the outer
    \\baselineskip (1.24 em) a closed size group's lines stand at, and each is its own entry."""
    words = words_of(SS12, 14.346, 21.22, [("References", 8.5, 68.77)])
    for base, row in BIBLIOGRAPHY.items():
        words += words_of(SFSS9, 8.966, base, row)
    texts = paragraphs(page(WIDE, words, []), 10.9)
    assert len([t for t in texts if t != "References"]) == 4, texts


NOTE_MARKED = [("Baker,", 44.93, 69.54), ("D.", 72.61, 81.83), ("J.,", 84.91, 94.37), ("Childs,", 97.44, 123.31),
               ("B.", 126.38, 135.09), ("G.,", 138.16, 149.41), ("Durik,", 152.49, 176.3), ("M.", 179.37, 189.97),
               ("et", 193.05, 200.47), ("al.", 203.54, 212.7), ("Naturally", 216.8, 252.01), ("occurring", 255.09, 290.71)]
NOTE_WRAPPED = [("p16Ink4a-positive", 28.35, 95.4), ("cells", 98.47, 114.58), ("shorten", 117.64, 145.59),
                ("healthy", 148.66, 176.44), ("lifespan.", 179.51, 210.82), ("Nature", 214.91, 241.16), ("530,", 244.23, 260.58),
                ("184–189", 263.66, 295.86), ("(2016)", 298.93, 324.48)]


def footnote_page(first: list[tuple[str, float, float]], wrapped: list[tuple[str, float, float]]) -> RawPage:
    """An item with a footnote at full width (talks r_footcol frame 2): the item's bullet sets
    the text margin at 36.22, right of where the note's wrapped line starts (28.35), and the
    navigation symbols stand beside that line, under the note's first line's end."""
    words = words_of(SS12, 14.346, 21.06, [("Footnote", 8.5, 61.1)])
    words.append(("▶", "MSAM10", 10.909, 36.22, 44.7, 120.09))
    words += words_of(SS10, 10.909, 121.33, [("Clearance", 50.16, 93.77), ("improves", 97.4, 137.22),
                                             ("healthspan", 140.85, 189.4), ("in", 193.03, 201.26), ("mice", 204.9, 225.85)])
    words.append(("1", SS8, 7.97, 226.04, 230.28, 117.37))
    words += [("1", SS8, 5.978, 41.26, 44.43, 253.37)] + words_of("CMSS9", 8.966, 257.18, first)
    words += words_of("CMSS9", 8.966, 268.14, wrapped)
    navigation = [drawing(k, [("re", [[x0, 264.64], [x1, 268.64]])], None, "#adade0", 0.4)
                  for k, (x0, x1) in enumerate(((256.73, 272.73), (278.07, 294.07), (299.4, 315.4), (340.88, 359.28)))]
    return page(PLAIN, words, navigation)


def test_a_ragged_footnote_wrapped_beside_the_navigation_symbols_stays_whole():
    """beamer's footnote is ragged: its first line, set in for the mark, ends at 290.71 and
    'p16Ink4a-positive' (reach 360 pt) would not have fitted after it. Nothing said where the
    note's measure was - the navigation symbols stand beside its last line, and the margin
    was the bullet's - so the note was two boxes."""
    texts = [t.replace(" ", "") for t in paragraphs(footnote_page(NOTE_MARKED, NOTE_WRAPPED), 10.9)]  # (TeX's wide gap after 'al.')
    assert "1" + " ".join(w for w, _, _ in NOTE_MARKED + NOTE_WRAPPED) in texts, texts


def test_a_footnote_line_ended_by_hand_stays_apart():
    """The note's first line ends after 'Childs,' (123.31): 'p16Ink4a-positive' would have
    fitted after it, so TeX did not wrap there."""
    texts = paragraphs(footnote_page(NOTE_MARKED[:4], NOTE_WRAPPED), 10.9)
    assert "1Baker, D. J., Childs," in texts, texts


ITEM_FIRST = [("LoRA", 33.41, 59.07), ("(Hu", 62.7, 80.28), ("and", 83.93, 100.42), ("Shen,", 104.06, 129.23),
              ("2022)", 132.87, 158.92), ("trains", 162.55, 187.85), ("only", 191.49, 210.2)]
FORMULA_OPENING: list[Word] = [("∆", SS10, 10.909, 33.41, 42.5, 90.75), ("W", SSI10, 10.909, 42.5, 52.8, 90.75),
                               ("=", SS10, 10.909, 57.59, 66.07, 90.75), (" BA", SSI10, 10.909, 66.07, 83.64, 90.75)]
ITEM_REST = [("with", 87.29, 106.91), ("rank", 110.54, 130.45)]


def formula_item_page(first: list[tuple[str, float, float]], opening: list[Word]) -> RawPage:
    """Two items in a column beside a picture (Boadilla, 16:9, talks r_mathwrap): the column is as
    wide as its widest line, the second item's (247.75)."""
    words = words_of(SS12, 14.346, 21.06, [("Motivation", 8.5, 71.77)])
    words += words_of(SS10, 10.909, 77.2, first) + opening + words_of(SS10, 10.909, 90.75, ITEM_REST)
    words += words_of(SS10, 10.909, 107.29, [("But", 33.41, 50.24), ("rank", 53.87, 73.78), ("alone", 77.43, 101.18),
                                             ("does", 104.82, 125.23), ("not", 128.86, 143.88), ("capture", 147.52, 181.36),
                                             ("task", 185.0, 203.68), ("structure", 207.31, 247.75)])
    p = page(WIDE, words, [])
    p["images"] = [{"id": f"p0i{k}", "bbox": bbox, "px": [px, px]}
                   for k, (bbox, px) in enumerate((([22.0, 71.0, 28.0, 77.0], 6.0), ([22.0, 101.0, 28.0, 108.0], 6.0),
                                                   ([260.63, 66.03, 441.96, 190.69], 600.0)))]
    return p


def test_an_item_wrapped_before_an_inline_formula_stays_whole():
    """'∆W = BA' (50.2 pt) would not have fitted after 'only' (reach 264 pt, the column 247.75):
    TeX breaks a formula only after its relation, at a penalty a ragged line never pays. '∆W'
    alone (19.4 pt) seemed to fit, and the item was cut in two."""
    texts = paragraphs(formula_item_page(ITEM_FIRST, FORMULA_OPENING), 10.9)
    assert any(t.startswith("LoRA") and t.endswith("BA with rank") for t in texts), texts


def test_an_item_ended_by_hand_before_a_formula_that_fitted_stays_apart():
    """After '2022)' (158.92) the whole of '∆W = BA' would have fitted: the line was ended by hand."""
    texts = paragraphs(formula_item_page(ITEM_FIRST[:5], FORMULA_OPENING), 10.9)
    assert "LoRA (Hu and Shen, 2022)" in texts, texts


def test_an_arrow_between_words_is_no_formula_to_keep_whole():
    """'Input → Output' set in text: the arrow stands between word spaces, where TeX may break,
    and 'Input' alone would have fitted after 'only'."""
    opening: list[Word] = [("Input", SS10, 10.909, 33.41, 57.0, 90.75), ("→", "CMSY10", 10.909, 60.63, 71.54, 90.75),
                           ("Output", SS10, 10.909, 75.17, 108.0, 90.75)]
    texts = paragraphs(formula_item_page(ITEM_FIRST, opening), 10.9)
    assert "LoRA (Hu and Shen, 2022) trains only" in texts, texts


def test_an_hfill_line_ending_at_the_margin_keeps_the_line_under_it_apart():
    """'\\hfill\\textit{Draft prepared ... of March}\\\\' over 'Short line after.': pushed right
    to 334.06, the margin mirroring at 334.48, its start 2.83 em in. It ends at the measure as a
    \\parindent line does, but no \\parindent is that wide (`PARINDENT_EM`), and the two lines
    were one paragraph with a 31 pt indent (codereview2 t2/right.tex)."""
    draft = [("Draft", 59.2, 83.3), ("prepared", 86.93, 125.58), ("for", 129.22, 141.41), ("the", 145.05, 159.46),
             ("steering", 163.1, 198.3), ("committee", 201.94, 249.72), ("meeting", 253.36, 289.33),
             ("of", 292.96, 301.74), ("March", 305.38, 334.06)]
    words = words_of(SS12, 14.346, 21.06, [("Right", 8.5, 40.12), ("then", 44.8, 70.51), ("left", 75.2, 94.09)])
    words += words_of(SS10, 10.909, 70.0, [("Before", 28.35, 60.0), ("it.", 63.6, 75.0)])
    words += words_of(SSI10, 10.909, 123.6, draft)
    words += words_of(SS10, 10.909, 137.2, [("Short", 28.35, 52.84), ("line", 56.47, 72.14), ("after.", 75.78, 99.87)])
    texts = paragraphs(page(PLAIN, words, []), 10.9)
    assert "Draft prepared for the steering committee meeting of March" in texts and "Short line after." in texts, texts


# The academic hunt's r_eqwrap (default theme, 4:3): 'Each worker computes ... its own local loss'
# wrapped before the inline formula $g(x) = \nabla F(x;\xi)$ (77.1 pt), set in beamer's sans math.
LOSS_LINE = [("Each", 28.35, 50.57), ("worker", 54.2, 83.81), ("computes", 87.44, 130.62), ("a", 134.26, 139.5),
             ("stochastic", 143.13, 188.27), ("gradient", 191.91, 228.95), ("of", 232.6, 241.38), ("its", 245.01, 255.72),
             ("own", 259.36, 277.59), ("local", 281.23, 302.26), ("loss", 305.9, 322.3)]
G_OF_X: list[Word] = [("g", SSI10, 10.909, 28.35, 33.8, 159.53), ("(", SS10, 10.909, 34.98, 39.22, 159.53),
                      ("x", SSI10, 10.909, 39.23, 44.26, 159.53), (") =", SS10, 10.909, 45.26, 61.0, 159.53),
                      (" ∇", "CMSY10", 10.909, 61.0, 73.13, 159.53), ("F", SSI10, 10.909, 73.14, 79.34, 159.53),
                      ("(", SS10, 10.909, 80.81, 85.04, 159.53), ("x", SSI10, 10.909, 85.05, 90.08, 159.53),
                      (";", SS10, 10.909, 91.08, 94.1, 159.53), (" ξ", "CMMI10", 10.909, 94.1, 100.69, 159.53),
                      (")", SS10, 10.909, 101.2, 105.43, 159.53), ("before", SS10, 10.909, 109.07, 136.89, 159.53),
                      ("averaging.", SS10, 10.909, 140.53, 186.75, 159.53)]


def formula_line_page(first: list[tuple[str, float, float]]) -> RawPage:
    words = words_of(SS12, 14.346, 21.06, [("Setting", 8.5, 50.19)])
    return page(PLAIN, words + words_of(SS10, 10.909, 145.98, first) + G_OF_X, [])


def test_a_line_wrapped_before_an_inline_formula_in_sans_math_stays_whole():
    """'g(x) = ∇F(x; ξ)' would not have fitted after 'loss' (reach 402 pt, the measure 334.48).
    Its 'g' stands 0.108 em from its '(' (CMSSI10's italic correction, over the 0.1 em between a
    word's pieces) and its ';' a thin space from its ' ξ' (kept in the span): measured by the 'g'
    alone (5.45 pt), the formula seemed to fit and the sentence was cut in two."""
    texts = paragraphs(formula_line_page(LOSS_LINE), 10.9)
    assert any(t.startswith("Each worker") and t.endswith("before averaging.") for t in texts), texts


def test_a_line_ended_by_hand_before_an_inline_formula_that_fitted_stays_apart():
    """After 'gradient' (228.95) the formula, 77.1 pt to its word space before 'before', would
    have fitted (the measure 334.48); with 'before' (108.5 pt) it would not: the formula ends at
    its word space, and the line was ended by hand."""
    texts = paragraphs(formula_line_page(LOSS_LINE[:6]), 10.9)
    assert "Each worker computes a stochastic gradient" in texts, texts


# The academic hunt's r_enumwrap3 (Warsaw, 4:3, T1 sans): \citep[p.~407]{...} wrapped at its tie.
SFSS = "SFSS1095"
AFFECTIVE = [("Affective", 50.16, 89.51), (":", 89.51, 92.52), ("dislike", 97.34, 124.48), ("of", 128.09, 136.81),
             ("the", 140.42, 154.7), ("out-group", 158.32, 202.45), ("(Iyengar", 206.06, 242.27), ("et", 245.88, 254.59),
             ("al.,", 258.2, 271.97), ("2012,", 275.58, 300.24)]
P_407 = [("p.", 50.17, 58.74), ("407).", 62.35, 85.81)]


def cited_items_page(affective: list[tuple[str, float, float]], page_no: list[tuple[str, float, float]]) -> RawPage:
    words = words_of("SFSS1440", 14.346, 15.26, [("What", 13.06, 44.49), ("is", 49.06, 57.53), ("polarisation?", 62.1, 134.01)])
    words += words_of(SFSS, 10.909, 94.37, [("1.", 36.28, 44.7), ("Ideological", 50.16, 97.39), (":", 97.39, 100.4),
                                            ("distance", 105.23, 141.77), ("between", 145.38, 181.92), ("group", 185.53, 211.16),
                                            ("means", 214.79, 243.07), ("(Fiorina", 246.68, 281.72), ("and", 285.33, 301.65)])
    words += words_of(SFSS, 10.909, 107.91, [("Abrams,", 50.17, 87.21), ("2008).", 90.83, 119.7)])
    words += words_of(SFSS, 10.909, 124.45, [("2.", 36.28, 44.7)] + affective) + words_of(SFSS, 10.909, 138.0, page_no)
    words += words_of(SFSS, 10.909, 154.54, [("3.", 36.28, 44.7), ("Network", 50.16, 87.31), (":", 87.31, 90.32),
                                             ("segregation", 95.15, 146.05), ("of", 149.66, 158.37),
                                             ("interaction", 161.99, 209.94), ("graphs,", 213.55, 246.13), ("as", 249.75, 259.09),
                                             ("shown", 262.7, 290.45), ("by", 294.06, 304.29)])
    words += words_of(SFSS, 10.909, 168.09, [("Conover", 50.17, 86.93), ("et", 90.54, 99.26), ("al.", 102.87, 113.62),
                                             ("(2011).", 118.45, 151.52)])
    p = page(PLAIN, words, [])
    p["images"] = [{"id": "p0i0", "bbox": [0.0, 0.0, 363.0, 21.0], "px": [1500.0, 90.0]}]
    return p


def test_an_item_wrapped_at_a_tied_page_number_stays_whole():
    """'p.~407).' is one word to TeX (35.6 pt): after '2012,' (300.24) it would not have fitted
    (reach 339.1, the measure 326.55). Measured by its 'p.' (8.57 pt) it seemed to, and the item
    was cut in two."""
    texts = paragraphs(cited_items_page(AFFECTIVE, P_407), 10.9)
    assert any("2012, p. 407)." in t for t in texts), texts


def test_a_sentence_space_after_an_abbreviation_is_no_tie():
    """A space 0.444 em wide after 'p.' is a sentence's (\\nonfrenchspacing's extra space after a
    full stop; a tie is the 0.331 em of the line's word spaces): TeX could break there, 'p.'
    would have fitted after '2012,', and the line was ended by hand."""
    later = [(t, x0, x1) if t == "p." else (t, x0 + 1.24, x1 + 1.24) for t, x0, x1 in P_407]
    texts = paragraphs(cited_items_page(AFFECTIVE, later), 10.9)
    assert not any("2012, p." in t for t in texts), texts


def test_a_line_ended_by_hand_before_a_tied_page_number_that_fitted_stays_apart():
    """After 'out-group' (202.45) the tied 'p. 407).' would have fitted: the line was ended there."""
    texts = paragraphs(cited_items_page(AFFECTIVE[:6], P_407), 10.9)
    assert not any("out-group p." in t for t in texts), texts


def test_a_bibliography_entry_wrapped_at_a_tied_initial_stays_whole():
    """BibTeX ties an initial to its name: 'B.~Woodworth.' (69 pt) would not have fitted after
    'Srebro,' (282.65, the measure 332.52), its 'B.' (10.2 pt) would have, and the entry was cut
    in two (the academic hunt's d3 p8: CambridgeUS, \\bibitem with beamer's article icon)."""
    words = words_of("SFSS1440", 14.346, 31.25, [("References", 8.5, 68.77)])
    words += words_of(SFSS, 10.909, 114.27, [("Y.", 30.31, 40.5), ("Arjevani,", 44.11, 83.93), ("Y.", 87.54, 97.73),
                                             ("Carmon,", 101.35, 139.4), ("J.", 143.01, 151.12), ("Duchi,", 154.73, 184.03),
                                             ("D.", 187.65, 198.46), ("Foster,", 202.07, 232.91), ("N.", 236.53, 247.14),
                                             ("Srebro,", 250.76, 282.65)])
    words += words_of(SFSS, 10.909, 127.82, [("B.", 30.31, 40.52), ("Woodworth.", 44.13, 99.37), ("Lower", 102.98, 129.53),
                                             ("bounds", 133.14, 165.25), ("for", 168.87, 180.97),
                                             ("non-convex", 184.58, 235.25), ("stochastic", 238.86, 283.61),
                                             ("optimization.", 287.22, 346.12)])
    words += words_of("SFSI1095", 10.909, 141.37, [("Math.", 30.31, 57.4), ("Prog.", 61.01, 85.43)])
    words += words_of(SFSS, 10.909, 141.37, [(",", 85.48, 88.49), ("2023.", 92.1, 116.75)])
    words += words_of(SFSS, 10.909, 160.75, [("S.", 30.31, 39.34), ("Ghadimi,", 42.95, 83.19), ("G.", 86.8, 97.03),
                                             ("Lan.", 100.65, 120.29), ("Stochastic", 123.9, 170.51), ("first-", 174.14, 195.28),
                                             ("and", 198.89, 215.21), ("zeroth-order", 218.82, 273.37),
                                             ("methods", 276.99, 315.26), ("for", 318.87, 330.98)])
    words += words_of(SFSS, 10.909, 174.3, [("nonconvex", 30.31, 77.37), ("stochastic", 80.98, 125.73),
                                            ("programming.", 129.34, 191.68)])
    p = page(PLAIN, words, [])
    p["images"] = [{"id": f"p0i{k}", "bbox": bbox, "px": [30.0, 40.0]}
                   for k, bbox in enumerate(([13.0, 104.0, 22.0, 116.0], [13.0, 151.0, 22.0, 163.0]))]
    texts = paragraphs(p, 10.9)
    assert any("N. Srebro, B. Woodworth." in t for t in texts), texts


# Code review 7's tied.tex (default theme, 4:3): lines broken by hand at a capital and a full stop.
A_LINE = [("A.", 50.17, 60.45), ("Background", 64.09, 118.27), ("and", 121.9, 138.4), ("the", 142.04, 156.45),
          ("history", 160.09, 190.33), ("of", 193.97, 202.75), ("the", 206.38, 220.79), ("method", 224.43, 258.89),
          ("in", 262.52, 270.75), ("brief", 274.39, 294.2)]


def outline_page(a_line: list[tuple[str, float, float]]) -> RawPage:
    words = words_of(SS12, 14.346, 21.06, [("Outline", 8.5, 51.17), ("letters", 55.85, 91.9)])
    words += words_of(SS10, 10.909, 107.13, a_line)
    words += words_of(SS10, 10.909, 120.68, [("B.", 50.17, 60.45), ("Methods", 64.09, 103.61), ("we", 107.24, 119.24),
                                             ("used", 122.87, 143.15), ("for", 146.79, 158.99), ("the", 162.63, 177.04),
                                             ("analysis", 180.67, 215.35), ("of", 218.98, 227.77), ("the", 231.41, 245.82),
                                             ("samples", 249.45, 284.78)])
    words += words_of(SS10, 10.909, 137.22, [("Some", 28.35, 53.36), ("general", 56.99, 89.32), ("remarks", 92.96, 128.34),
                                             ("on", 131.97, 143.06), ("the", 146.7, 161.11), ("plan", 164.74, 183.83),
                                             ("of", 187.47, 196.25), ("the", 199.88, 214.29), ("work,", 217.94, 242.3),
                                             ("in", 245.94, 254.16), ("short:", 257.8, 283.43)])
    words += words_of(SS10, 10.909, 150.77, [("I.", 28.35, 34.39), ("Introduction", 38.02, 93.81), ("to", 97.44, 106.84),
                                             ("the", 110.48, 124.89), ("problem", 128.52, 164.75)])
    words += words_of(SS10, 10.909, 164.31, [("II.", 28.35, 37.72), ("Related", 41.35, 75.47), ("work", 79.11, 100.46),
                                             ("on", 104.09, 115.17), ("the", 118.82, 133.23), ("problem", 136.86, 173.09)])
    return page(PLAIN, words, [])


def test_lines_broken_by_hand_at_outline_letters_stay_apart():
    """'A. Background ... brief\\\\ B. Methods ...' and 'in short:\\\\ I. Introduction': the space after
    an outline's label is an ordinary one, which \\nonfrenchspacing does not widen after a capital.
    Taken for an initial tied to a name, 'B. Methods' (53.4 pt) would not have fitted after
    'brief' (294.2, the measure 334.48), and the hand-broken lines were joined; nothing on the
    page names anyone by initials, and 'B.' alone (10.3 pt) fits."""
    texts = paragraphs(outline_page(A_LINE), 10.9)
    assert "A. Background and the history of the method in brief" in texts, texts
    assert "B. Methods we used for the analysis of the samples" in texts, texts
    assert "I. Introduction to the problem" in texts, texts


def test_an_outline_letter_after_the_one_above_is_a_label_beside_names():
    """'A. Work of J. Smith ...' names someone by initials, but 'B.' opens the line under one
    opening on 'A.': a run of labels, and the lines stay apart."""
    a_line = [("A.", 50.17, 60.45), ("Work", 64.09, 88.0), ("of", 91.63, 100.41), ("J.", 104.04, 112.21),
              ("Smith", 115.84, 142.0), ("and", 145.63, 162.13), ("the", 165.76, 180.17), ("history", 183.8, 214.04),
              ("of", 217.68, 226.46), ("the", 230.09, 244.5), ("method", 248.13, 282.59), ("then", 286.22, 294.2)]
    texts = paragraphs(outline_page(a_line), 10.9)
    assert "B. Methods we used for the analysis of the samples" in texts, texts


def test_initials_tied_to_each_other_are_one_word():
    """'J.~R.~R. Tolkien,' (75.2 pt) after 'were' (287.79, the measure 334.48): two initials one
    after the other are a name's, which TeX does not break."""
    words = words_of(SS12, 14.346, 21.06, [("Authors", 8.5, 54.02), ("broken", 58.7, 97.16), ("by", 101.84, 115.07),
                                           ("hand", 119.74, 148.06)])
    words += words_of(SS10, 10.909, 112.8, [("Contributors", 28.35, 84.89), ("to", 88.52, 97.91), ("the", 101.56, 115.97),
                                            ("project", 119.6, 150.63), ("over", 154.27, 173.32), ("the", 176.95, 191.36),
                                            ("last", 194.99, 210.94), ("three", 214.59, 237.56), ("years", 241.19, 263.6),
                                            ("were", 267.23, 287.79)])
    words += words_of(SS10, 10.909, 126.35, [("J.", 28.35, 36.52), ("R.", 40.15, 50.21), ("R.", 53.85, 63.91),
                                             ("Tolkien,", 67.54, 103.52), ("and", 107.15, 123.65), ("many", 127.28, 151.84),
                                             ("other", 155.48, 179.06), ("people.", 182.7, 215.02)])
    texts = paragraphs(page(PLAIN, words, []), 10.9)
    assert any("were J. R. R. Tolkien," in t for t in texts), texts


# The talks2 hunt's r_block (Madrid, 16:9, T1 sans): a block's sentence wrapped before
# '(2$\times$\SI{150}{bp}),', whose '150 bp),' span holds siunitx's thin space (0.167 em).
MISEQ_LINE = [("Exons", 10.91, 37.46), ("2–11", 41.07, 62.72), ("of", 66.33, 75.04), ("amplified", 108.73, 149.33),
              ("from", 152.94, 173.92), ("20 ng", 177.53, 201.14), ("FFPE", 204.9, 230.62), ("DNA;", 234.24, 259.83),
              ("libraries", 263.45, 297.58), ("sequenced", 301.21, 346.85), ("on", 350.46, 361.44), ("a", 365.05, 370.24),
              ("MiSeq", 373.85, 402.21)]
BP_150: list[Word] = [("(2", SFSS, 10.909, 10.91, 20.53, 117.51), ("×", "CMSY10", 10.909, 20.54, 29.02, 117.51),
                      ("150 bp),", SFSS, 10.909, 29.03, 65.42, 117.51), ("mean", SFSS, 10.909, 69.03, 93.17, 117.51),
                      ("depth", SFSS, 10.909, 96.79, 122.19, 117.51), ("1250", SFSS, 10.909, 125.8, 147.45, 117.51),
                      ("×", "CMSY10", 10.909, 147.58, 156.06, 117.51), (".", SFSS, 10.909, 156.07, 159.08, 117.51)]


def quantity_line_page(first: list[tuple[str, float, float]]) -> RawPage:
    words = words_of("SFSS1440", 14.346, 21.06, [("Methods", 8.5, 57.98)])
    words += words_of(SFSS, 10.909, 103.96, first[:3]) + [("TP53", "SFSI1095", 10.909, 78.75, 103.87, 103.96)]
    return page(WIDE, words + words_of(SFSS, 10.909, 103.96, first[3:]) + BP_150, [])


def test_a_line_wrapped_before_a_thin_spaced_quantity_inside_its_opening_stays_whole():
    """'(2×150 bp),' is one word to TeX (54.5 pt: \\SI's \\, is a kern): after 'MiSeq' (402.21)
    it would not have fitted (reach 460, the measure 442.63). Measured to the thin space in its
    third span (34.7 pt) it seemed to - `thin_span` was asked only about the line's first span -
    and the block's sentence was cut in two."""
    texts = paragraphs(quantity_line_page(MISEQ_LINE), 10.9)
    assert any(t.startswith("Exons") and t.endswith("mean depth 1250×.") for t in texts), texts


def test_a_line_ended_by_hand_before_a_thin_spaced_quantity_that_fitted_stays_apart():
    """After 'sequenced' (346.85) the whole '(2×150 bp),' would have fitted (reach 404.6): the
    line was ended there by hand, and the quantity's unit is measured no further than its comma."""
    texts = paragraphs(quantity_line_page(MISEQ_LINE[:10]), 10.9)
    assert any(t.endswith("libraries sequenced") for t in texts), texts
