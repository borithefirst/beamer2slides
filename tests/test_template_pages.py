"""Pages of home-made beamer templates whose words went into the background, on pages taken from
pdflatex PDFs (the reproducers' geometry, trimmed to what matters):

- a 60 pt 'DRAFT' turned 30° by the background template, over the body text: its 'A' was paired
  with the body's 'We' as a superscript over a subscript, and the body line, read as turned with
  it, was baked (`build_lines`);
- a frame number on a TikZ circle in the footline: the circle, a band ornament, was its figure
  region, and the number its label, left in the background on every frame (`inside_figure_share`);
  it is the frame's footer counter (`frame_counter`, `promote_theme_text`);
- a \\large frame title (1.096x the body) in a bar under a 3 pt progress bar, or in a TikZ bar
  drawn from the text margin off the page's right edge: no title bar (`in_title_bar` asked for
  one from the page's top left corner), and the title was body text (`across_top`);
- what the counter and orientation rules took that they should not: a table's cell at the page
  foot equal to the frame number, a one-slide deck's footline year, and a sentence holding one
  turned word, cut into fragments around it (code review 11)."""

from collections.abc import Sequence

from beamer2slides import ir
from beamer2slides.classify import classify_page, promote_theme_text
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, tuple[float, float, float, float], tuple[float, float], tuple[float, float]]
"""(text, font, size, bbox, origin, direction)."""
LEVEL = (1.0, 0.0)


def spans(words: list[Word], colour: str, first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": font, "size": size, "color": colour, "alpha": 255,
             "origin": [origin[0], origin[1]], "bbox": list(bbox), "dir": [d[0], d[1]], "smallcaps": False}
            for i, (text, font, size, bbox, origin, d) in enumerate(words)]


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return numbered(0, "1", words, drawings)


def numbered(index: int, label: str, words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": index, "label": label, "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def filled(k: int, path: list[PathItem], fill: str) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": "f", "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": None, "width": None,
            "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def body_line(words: Sequence[str], x0s: list[float], x1s: list[float], top: float, base: float) -> list[Word]:
    return [(w, "CMSS10", BODY, (x0, top, x1, top + BODY), (x0, base), LEVEL) for w, x0, x1 in zip(words, x0s, x1s)]


def test_a_turned_watermark_takes_no_body_line_with_it():
    # \node[rotate=30, font=\fontsize{60}{60}\bfseries] at (current page.center) {DRAFT};
    turn = (0.866, -0.5)
    draft = spans([("D", "CMSSBX10", 51.4, (90.69, 122.5, 185.96, 207.18), (110.78, 197.46), turn),
                   ("R", "CMSSBX10", 51.4, (126.03, 104.46, 217.21, 186.77), (146.12, 177.05), turn),
                   ("A", "CMSSBX10", 51.4, (157.28, 85.62, 249.84, 168.73), (177.37, 159.01), turn),
                   ("F", "CMSSBX10", 51.4, (189.91, 69.92, 277.03, 149.9), (209.99, 140.17), turn),
                   ("T", "CMSSBX10", 51.4, (217.1, 51.08, 309.66, 134.2), (237.19, 124.47), turn)], "#dfdfdf", 0)
    first = body_line("Supply delays could push the launch to January. We keep a second".split(),
                      [28.35, 62.54, 93.36, 121.14, 145.83, 163.86, 197.03, 210.05, 252.33, 270.79, 294.75, 303.6],
                      [58.91, 89.74, 117.52, 142.2, 160.24, 193.41, 206.43, 247.49, 267.17, 291.12, 299.98, 334.18],
                      110.43, 118.95)
    second = body_line("supplier on standby and review the plan every two weeks.".split(),
                       [28.35, 66.8, 81.53, 120.12, 140.25, 172.38, 190.42, 213.15, 240.26, 260.13],
                       [63.17, 77.88, 116.49, 136.62, 168.74, 186.79, 209.51, 236.61, 256.49, 289.49],
                       123.98, 132.5)
    title = [("Risks", "CMSS12", 14.35, (8.5, 9.84, 38.42, 24.19), (8.5, 21.06), LEVEL)]
    words = draft + spans(title, "#3333b3", 5) + spans(first + second, "#000000", 6)
    slide = classify_page(page(words, []), BODY)
    text = " ".join(texts(slide))
    assert "Supply delays could push the launch to January. We keep a second supplier" in text
    baked = " ".join(str(x) for x in slide["left_in_background"])
    assert "Supply" not in baked and "January" not in baked


def badge_page(index: int, label: str, number: str) -> RawPage:
    """fn_circle.tex: \\setbeamertemplate{footline}{\\hfill\\tikz\\node[circle, fill=blue!60!black,
    text=white, minimum size=4.5ex, font=\\footnotesize\\bfseries]{\\insertframenumber};...}."""
    circle: list[PathItem] = [("c", [[351.5, 260.38], [351.5, 257.02], [348.77, 254.3], [345.42, 254.3]]),
                              ("c", [[345.42, 254.3], [342.06, 254.3], [339.34, 257.02], [339.34, 260.38]]),
                              ("c", [[339.34, 260.38], [339.34, 263.74], [342.06, 266.46], [345.42, 266.46]]),
                              ("c", [[345.42, 266.46], [348.77, 266.46], [351.5, 263.74], [351.5, 260.38]])]
    words = spans([("One", "CMSS12", 14.35, (8.5, 9.84, 32.3, 24.19), (8.5, 21.06), LEVEL)], "#3333b3", 0) + \
        spans(body_line(["Alpha", "beta", "gamma."], [28.35, 58.34, 81.92], [54.7, 78.29, 118.19], 112.55, 121.08), "#000000", 1) + \
        spans([(number, "CMSSBX10", 8.97, (342.95, 256.48, 347.88, 265.45), (342.95, 263.49), LEVEL)], "#ffffff", 4)
    ground: list[PathItem] = [("re", [[0.0, 0.0], [W, H]])]
    return numbered(index, label, words, [filled(0, ground, "#ffffff"), filled(1, circle, "#000099")])


def test_a_frame_number_on_a_footline_badge_is_the_slides_counter():
    slides = [classify_page(badge_page(i, str(i + 1), str(i + 1)), BODY) for i in range(2)]
    promote_theme_text(slides)
    assert all(s["left_in_background"] == [] for s in slides)  # the number was the circle's label
    for i, s in enumerate(slides):
        footers = [e for e in s["elements"] if e["kind"] == "text" and e["role"] == "footer"]
        assert [t for e in footers for t in texts_of(e)] == [str(i + 1)]
        assert str(i + 1) not in [t for e in s["elements"] if e["kind"] == "text" and e["role"] != "footer" for t in texts_of(e)]


def test_the_counter_of_a_one_slide_deck_is_its_footer():
    # (a deck of one slide has no layout text, but its counter is still per-slide text)
    slides = [classify_page(badge_page(0, "1", "1"), BODY)]
    promote_theme_text(slides)
    assert slides[0]["left_in_background"] == []
    assert [t for e in slides[0]["elements"] if e["kind"] == "text" and e["role"] == "footer" for t in texts_of(e)] == ["1"]


def test_a_number_in_the_footline_that_is_not_the_frames_is_no_counter():
    # (the same badge holding a 7 on frame 2: some other number, not the frame's footer counter)
    slide = classify_page(badge_page(1, "2", "7"), BODY)
    assert slide["theme_texts"] == []


def texts_of(e: ir.Element) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for p in e["paragraphs"]] if e["kind"] == "text" else []


def roles(slide: ir.Slide) -> list[tuple[str, str]]:
    return [(e["role"], t) for e in slide["elements"] if e["kind"] == "text" for t in texts_of(e)]


def box(k: int, x0: float, y0: float, x1: float, y1: float, fill: str) -> RawDrawing:
    return filled(k, [("re", [[x0, y0], [x1, y1]])], fill)


GROUND = box(0, 0.0, 0.0, W, H, "#ffffff")
NEXT_STEPS = body_line("We will run the trial in two more cities.".split(),
                       [28.35, 46.83, 65.7, 84.31, 102.36, 124.08, 135.94, 155.82, 181.84],
                       [43.18, 62.07, 80.68, 98.72, 120.45, 132.31, 152.19, 178.19, 207.86], 122.45, 130.98)


def large(words: list[str], x0s: list[float], x1s: list[float], top: float, base: float) -> list[Word]:
    return [(w, "CMSSBX10", 11.96, (x0, top, x1, top + 11.96), (x0, base), LEVEL) for w, x0, x1 in zip(words, x0s, x1s)]


def test_a_title_bar_under_a_progress_bar_holds_the_frame_title():
    # bar.tex: a 3 pt TikZ progress bar as the headline, the title's beamercolorbox under it
    title = large(["Next", "steps"], [17.01, 47.8], [43.42, 75.52], 7.34, 16.69)
    words = spans(title, "#ffffff", 0) + spans(NEXT_STEPS, "#000000", 2)
    drawings = [GROUND, box(1, 0.0, 0.0, 362.84, 2.99, "#e6e6e6"), box(2, 0.0, 0.0, 241.89, 2.99, "#ff8000"),
                box(3, 0.0, 2.99, W, 23.26, "#005959")]
    slide = classify_page(numbered(1, "2", words, drawings), BODY)
    assert ("title", "Next steps") in roles(slide)


def test_a_title_bar_drawn_from_the_text_margin_holds_the_frame_title():
    # t3_corp.tex: \\fill[corp] (0,0) rectangle (\\paperwidth,1.1cm) in a tikzpicture at the margin
    title = [("Highlights", "LMSans10-Bold", 11.96, (47.1, 9.24, 102.17, 21.19), (47.1, 18.58), LEVEL)]
    line = [(w, "LMSans10-Regular", BODY, (x0, 156.16, x1, 167.07), (x0, 164.69), LEVEL)
            for w, x0, x1 in zip(["No", "safety", "incidents"], [50.16, 66.98, 96.87], [63.34, 93.23, 136.75])]
    words = spans(title, "#ffffff", 0) + spans(line, "#242424", 1)
    slide = classify_page(numbered(2, "3", words, [GROUND, box(1, 28.35, 0.0, 391.19, 31.18, "#c8102e")]), BODY)
    assert ("title", "Highlights") in roles(slide)


def test_a_block_title_at_the_top_of_an_untitled_frame_is_no_frame_title():
    # (a block's title bar, \\large, from margin to margin: it reaches neither side of the page)
    head = large(["Definition"], [32.0], [92.0], 12.0, 21.4)
    words = spans(head, "#ffffff", 0) + spans(NEXT_STEPS, "#000000", 1)
    slide = classify_page(numbered(1, "2", words, [GROUND, box(1, 28.35, 9.0, 334.48, 25.0, "#3333b3")]), BODY)
    assert ("body", "Definition") in roles(slide)


def test_a_bar_under_the_frame_title_holds_no_second_title():
    # (a full-width bar under the title's: what it holds is no frame title, whatever its size)
    title = large(["Next", "steps"], [17.01, 47.8], [43.42, 75.52], 6.0, 15.3)
    second = large(["Plans"], [17.01], [50.0], 27.0, 36.4)
    words = spans(title, "#ffffff", 0) + spans(second, "#ffffff", 2) + spans(NEXT_STEPS, "#000000", 3)
    drawings = [GROUND, box(1, 0.0, 0.0, W, 22.0, "#005959"), box(2, 0.0, 23.0, W, 40.0, "#007a7a")]
    slide = classify_page(numbered(1, "2", words, drawings), BODY)
    assert ("title", "Next steps") in roles(slide) and ("title", "Plans") not in roles(slide)


def foot_page(index: int, label: str, words: list[RawSpan]) -> RawPage:
    return numbered(index, label, words, [GROUND])


def small(words: list[str], x0s: list[float], x1s: list[float], top: float, base: float) -> list[Word]:
    return [(w, "CMSS10", 9.96, (x0, top, x1, top + 9.96), (x0, base), LEVEL) for w, x0, x1 in zip(words, x0s, x1s)]


def footers(slide: ir.Slide) -> list[str]:
    return [t for e in slide["elements"] if e["kind"] == "text" and e["role"] == "footer" for t in texts_of(e)]


def test_a_table_at_the_page_foot_keeps_a_cell_that_is_the_frame_number():
    # fc2.tex frame 5: a \small {lr} table "Team Pts / Red 12 / Blue 5" pushed down by a
    # \vspace: its '5' stands in the bottom 13% of the page, beside 'Blue'
    head = body_line(["Final", "standings."], [28.35, 54.24], [50.61, 99.74], 33.48, 42.01)
    cells = small(["Team", "Pts"], [34.32, 69.34], [57.39, 83.11], 212.95, 220.74) + \
        small(["Red", "12"], [34.32, 73.16], [50.31, 83.12], 224.9, 232.69) + \
        small(["Blue", "5"], [34.32, 78.13], [52.89, 83.11], 236.86, 244.65)
    words = spans([("Score", "CMSS12", 14.35, (8.5, 9.84, 40.18, 24.19), (8.5, 21.06), LEVEL)], "#3333b3", 0) + \
        spans(head + cells, "#000000", 1)
    slides = [classify_page(foot_page(4, "5", words), 10.9)]
    promote_theme_text(slides)
    assert [e["kind"] for e in slides[0]["elements"] if e["kind"] == "table"] == ["table"]
    assert footers(slides[0]) == []


def counter_page(index: int, label: str) -> RawPage:
    # fc1.tex frame 3: "The answer is below." and, under a \vspace, a \normalsize "3" centred
    line = body_line(["The", "answer", "is", "below."], [28.35, 49.87, 84.27, 94.67], [46.24, 80.63, 91.04, 123.67],
                     33.48, 42.01)
    number: Word = (label, "CMSS10", 10.91, (178.69, 242.62, 184.14, 253.53), (178.69, 251.15), LEVEL)
    words = spans([("Big", "CMSS12", 14.35, (8.5, 9.84, 28.13, 24.19), (8.5, 21.06), LEVEL)], "#3333b3", 0) + \
        spans(line + [number], "#000000", 1)
    return foot_page(index, label, words)


def test_a_counter_at_the_body_size_is_the_footer():
    # (body_size rounds the 10.91 pt body to 10.9: a \normalsize counter is no larger than it)
    slides = [classify_page(counter_page(i, str(i + 3)), 10.9) for i in range(2)]
    promote_theme_text(slides)
    assert [footers(s) for s in slides] == [["3"], ["4"]]


def test_a_one_slide_decks_footline_year_is_no_counter():
    # one.tex: Madrid's footline on one slide, \date{2026}
    foot = [("A.", 37.81, 43.81), ("Author", 45.93, 64.16), ("(Inst)", 68.4, 83.09), ("One", 176.02, 186.8),
            ("2026", 290.18, 302.88), ("1 / 1", 345.87, 357.5)]
    band = spans([(t, "CMSS8", 5.98, (x0, 264.8, x1, 270.77), (x0, 269.47), LEVEL) for t, x0, x1 in foot], "#ffffff", 0)
    words = band + spans(body_line(["A", "point."], [32.73, 43.63], [39.99, 70.2], 114.72, 123.24), "#000000", len(foot))
    drawings = [GROUND, box(1, 0.0, 263.49, 120.94, H, "#191959"), box(2, 120.94, 263.49, 241.89, H, "#262686"),
                box(3, 241.89, 263.49, W, H, "#3333b3")]
    slides = [classify_page(numbered(0, "1", words, drawings), 10.9)]
    promote_theme_text(slides)
    assert footers(slides[0]) == ["1 / 1"]


Sentence = tuple[list[str], list[float], list[float], Word, list[str], list[float], list[float], float, float]
"""(words before, their x0s and x1s, the turned word, words after, their x0s and x1s, top, baseline)."""


def test_a_turned_word_in_a_sentence_is_a_hole_of_its_line():
    # rot.tex: "This is a \rotatebox{20}{very} important sentence of prose.", "An upside down
    # \rotatebox{180}{word} in a line.", "A mirrored \reflectbox{R} letter and a turned".
    rows: list[Sentence] = [
        (["This", "is", "a"], [28.35, 51.8, 62.22], [48.17, 58.58, 67.46],
         ("very", "CMSS10", 10.91, (69.88, 100.66, 96.97, 119.42), (72.79, 117.18), (0.94, -0.342)),
         ["important", "sentence", "of", "prose."], [94.67, 143.1, 185.5, 197.91], [139.47, 181.85, 194.28, 224.45],
         108.65, 117.18),
        (["An", "upside", "down"], [28.35, 44.87, 77.02], [41.24, 73.38, 100.88],
         ("word", "CMSS10", 10.91, (104.61, 128.35, 126.26, 139.25), (126.26, 130.73), (-1.0, 0.0)),
         ["in", "a", "line."], [129.89, 141.75, 150.63], [138.12, 146.99, 169.32], 122.2, 130.73),
        (["A", "mirrored"], [28.35, 39.24], [35.61, 77.3],
         ("R", "CMSS10", 10.91, (80.99, 144.49, 88.03, 155.4), (88.03, 146.88), (-1.0, 0.0)),
         ["letter", "and", "a", "turned"], [91.67, 119.18, 139.32, 148.19], [115.55, 135.67, 144.55, 177.57],
         138.35, 146.88)]
    words: list[Word] = []
    for before, bx0, bx1, turned, after, ax0, ax1, top, base in rows:
        words += body_line(before, bx0, bx1, top, base) + [turned] + body_line(after, ax0, ax1, top, base)
    title: list[Word] = [("Turned", "CMSS12", 14.35, (8.5, 9.84, 49.51, 24.19), (8.5, 21.06), LEVEL)]
    slide = classify_page(page(spans(title, "#3333b3", 0) + spans(words, "#000000", 1), []), 10.9)
    body = [" ".join(t.split()) for e in slide["elements"] if e["kind"] == "text" and e["role"] == "body"
            for t in texts_of(e)]
    # (one paragraph per sentence, each turned word a hole in it: before, the heads stood in one
    # box and each tail in its own, the turned words baked)
    assert body == ["This is a important sentence of prose.", "An upside down in a line.", "A mirrored letter and a turned"]
    assert slide["left_in_background"] == []
    assert sum(1 for e in slide["elements"] if e["kind"] == "image") == 3
