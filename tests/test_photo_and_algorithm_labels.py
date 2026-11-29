"""Short lines beside a figure are its labels (`assign_reasons`): two kinds of figure that labelled
words they do not own, on pages taken from pdflatex PDFs of the review's reproducers:

- a photo (a region of raster images alone): "Alice Smith" 5.05 pt under a headshot and "Lead"
  under that, by the chain, went into the photo's picture (review layout-1, team.tex);
- algorithm2e's [vlined,linesnumbered] block: its vline ends on a 5.5 pt foot, a region 5.7 pt
  wide, no bare rule, so the statements were its labels; as text, the numbers 2 em left of them
  were lines of their own and "i ← j − 1;" a display formula (review code-3, r2_alg2e_vlined);
- algpseudocode without line numbers: "lo ← 0" a display, its loop in its picture, and as text
  "while lo ≤ hi do" ran on into its body and its end (`pseudocode_statement`).

And what they must not change: a raster with drawn axes keeps its label, a y-axis's ticks are
no foot, a table's rank column in its rows' size and the numbers on enumerate's balls are no
line-number column."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.classify_model import Rect
from beamer2slides.classify_reasons import bare_rule
from beamer2slides.raw_types import PathItem, RawDrawing, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]


def image(k: int, bbox: list[float]) -> RawImage:
    return {"id": f"p0i{k}", "bbox": bbox, "px": [400, 300]}


def stroke(k: int, x0: float, y0: float, x1: float, y1: float, width: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y0, x1, y1], "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y0], [x1, y1]])]}


def page(words: list[RawSpan], images: list[RawImage], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": images, "drawings": drawings,
            "links": [], "frame_label": None}


def paragraphs(slide: ir.Slide) -> list[ir.Paragraph]:
    return [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


def said(p: ir.Paragraph) -> str:
    """The paragraph's words, its no-break and punctuation spaces read as spaces."""
    return "".join(r["text"] for r in p["runs"]).replace("\u00a0", " ").replace("\u2008", " ")


def texts(slide: ir.Slide) -> list[str]:
    return [said(p) for p in paragraphs(slide)]


TITLE: list[Word] = [("The", "CMSS12", 14.35, 8.5, 31.52, 9.84, 21.06), ("team", "CMSS12", 14.35, 36.19, 65.31, 9.84, 21.06)]


def test_names_under_photos_stay_text():
    # three 0.28\textwidth minipages: \includegraphics{photo.png}\\ Name\\ \small Role
    words = spans(TITLE + [
        ("Alice", "CMSS10", 10.91, 44.84, 66.99, 156.28, 164.8), ("Smith", "CMSS10", 10.91, 70.62, 97.5, 156.28, 164.8),
        ("Lead", "CMSS10", 9.96, 61.33, 81.06, 168.97, 176.76),
        ("Bob", "CMSS10", 10.91, 157.78, 176.13, 155.31, 163.83), ("Jones", "CMSS10", 10.91, 179.76, 205.02, 155.31, 163.83),
        ("Backend", "CMSS10", 9.96, 145.0, 180.13, 168.0, 175.79),
        ("engineer", "CMSS10", 9.96, 183.45, 217.75, 168.0, 175.79),
        ("Dr.", "CMSS10", 10.91, 270.64, 285.26, 149.5, 158.03), ("Carol", "CMSS10", 10.91, 288.89, 312.56, 149.5, 158.03),
        ("Whitfield", "CMSS10", 10.91, 270.92, 312.29, 163.05, 171.58),
        ("Research", "CMSS10", 9.96, 273.33, 309.88, 175.75, 183.53)])
    photos = [image(0, [28.35, 86.96, 114.07, 151.25]), image(1, [138.56, 85.99, 224.28, 150.28]),
              image(2, [248.77, 80.19, 334.49, 144.48])]
    slide = classify_page(page(words, photos, []), BODY)
    assert slide["left_in_background"] == []
    joined = " ".join(texts(slide))
    for name in ("Alice Smith", "Lead", "Bob Jones", "Dr. Carol", "Whitfield", "Research"):
        assert name in joined  # (were the photos' labels, in their pictures)
    figures = [e for e in slide["elements"] if e["kind"] == "image"]
    assert len(figures) == 3 and all(e["bbox"][3] <= 152 for e in figures)


def test_a_name_above_its_photo_stays_text():
    # variations-3: a minipage's \textbf{Alice Smith}\\ \includegraphics: TeX sets the photo a
    # \lineskip under the descenders, and the name's font box (bottom 100.84) ran 1.37 pt into
    # the photo (top 99.46): read as printed on it, the name went into its picture
    words = spans(TITLE + [("Alice", "CMSSBX10", 10.909, 152.46, 176.91, 89.94, 98.46),
                           ("Smith", "CMSSBX10", 10.909, 180.92, 210.34, 89.94, 98.46)])
    slide = classify_page(page(words, [image(0, [153.07, 99.46, 209.76, 167.49])], []), BODY)
    assert "Alice Smith" in texts(slide)
    figures = [e for e in slide["elements"] if e["kind"] == "image"]
    assert len(figures) == 1 and figures[0]["bbox"][1] > 97


def test_a_word_printed_on_a_photo_is_its_picture():
    # and a short label whose letters lie on the photo (a name tag across a headshot) is its pixels
    words = spans(TITLE + [("Alice", "CMSSBX10", 10.909, 160.0, 184.45, 140.0, 148.52)])
    slide = classify_page(page(words, [image(0, [153.07, 99.46, 209.76, 167.49])], []), BODY)
    assert "Alice" not in " ".join(texts(slide))


def test_a_raster_with_drawn_axes_keeps_its_label():
    # pgfplots' \addplot graphics: the heatmap a raster, its axis lines drawn: the cluster is
    # mixed, and "Time" under its x-axis is the plot's, as any chart's axis label
    words = spans(TITLE + [("Time", "CMSS10", 10.91, 135.0, 158.0, 157.0, 165.5)])
    axes = [stroke(0, 100.0, 152.0, 200.0, 152.0, 0.4), stroke(1, 100.0, 80.0, 100.0, 152.0, 0.4)]
    slide = classify_page(page(words, [image(0, [100.0, 80.0, 200.0, 150.0])], axes), BODY)
    assert "Time" not in " ".join(texts(slide))
    assert [s for b in slide["left_in_background"] for s in b["spans"]] == []  # (in the picture, not left behind)


ALGORITHM: list[Word] = [
    ("Insertion", "CMSS12", 14.35, 8.5, 58.5, 9.84, 21.06), ("sort", "CMSS12", 14.35, 63.2, 85.0, 9.84, 21.06),
    ("Algorithm", "CMSSBX10", 10.91, 28.35, 77.6, 74.58, 83.11), ("1:", "CMSSBX10", 10.91, 81.6, 90.93, 74.58, 83.11),
    ("InsertionSort", "CMSS10", 10.91, 94.6, 152.48, 74.58, 83.11),
    ("1", "CMSSBX10", 7.97, 18.51, 22.89, 93.27, 99.5),
    ("for", "CMSSBX10", 10.91, 28.35, 41.73, 90.97, 99.5), ("j", "CMSSI10", 10.91, 45.54, 48.44, 90.97, 99.5),
    ("←", "CMSY10", 10.91, 52.48, 63.39, 90.83, 99.5), (" 2", "CMSS10", 10.91, 63.39, 71.88, 90.97, 99.5),
    ("to", "CMSSBX10", 10.91, 75.51, 85.92, 90.97, 99.5), ("n", "CMSSI10", 10.91, 89.56, 95.19, 90.97, 99.5),
    ("do", "CMSSBX10", 10.91, 99.03, 111.15, 90.97, 99.5),
    ("2", "CMSSBX10", 7.97, 18.91, 23.29, 106.82, 113.04),
    ("key", "CMSSI10", 10.91, 45.11, 60.0, 104.52, 113.04), ("←", "CMSY10", 10.91, 64.23, 75.14, 104.38, 113.04),
    (" A", "CMSSI10", 10.91, 75.14, 85.43, 104.52, 113.04), ("[", "CMSS10", 10.91, 85.44, 88.58, 104.52, 113.04),
    ("j", "CMSSI10", 10.91, 88.59, 91.5, 104.52, 113.04), ("];", "CMSS10", 10.91, 92.5, 98.67, 104.52, 113.04),
    ("3", "CMSSBX10", 7.97, 18.91, 23.29, 120.36, 126.59),
    ("i", "CMSSI10", 10.91, 45.11, 47.71, 118.07, 126.59), ("←", "CMSY10", 10.91, 51.81, 62.71, 117.93, 126.59),
    (" j", "CMSSI10", 10.91, 62.71, 68.65, 118.07, 126.59), ("−", "CMSY10", 10.91, 72.08, 80.55, 117.93, 126.59),
    (" 1;", "CMSS10", 10.91, 80.55, 91.46, 118.07, 126.59),
    ("4", "CMSSBX10", 7.97, 18.91, 23.29, 133.91, 140.14),
    ("while", "CMSSBX10", 10.91, 45.11, 70.48, 131.62, 140.14), ("i", "CMSSI10", 10.91, 74.14, 76.74, 131.62, 140.14),
    (">", "CMMI10", 10.91, 80.84, 89.31, 131.62, 140.14), (" 0", "CMSS10", 10.91, 89.31, 97.81, 131.62, 140.14),
    ("and", "CMSSBX10", 10.91, 101.44, 119.41, 131.62, 140.14), ("A", "CMSSI10", 10.91, 123.05, 130.31, 131.62, 140.14),
    ("[", "CMSS10", 10.91, 130.32, 133.46, 131.62, 140.14), ("i", "CMSSI10", 10.91, 133.47, 136.07, 131.62, 140.14),
    ("]", "CMSS10", 10.91, 137.14, 140.28, 131.62, 140.14), (" >", "CMMI10", 10.91, 140.28, 151.8, 131.62, 140.14),
    (" key", "CMSSI10", 10.91, 151.8, 169.73, 131.62, 140.14), ("do", "CMSSBX10", 10.91, 174.56, 186.68, 131.62, 140.14),
    ("5", "CMSSBX10", 7.97, 19.31, 23.69, 147.46, 153.69),
    ("A", "CMSSI10", 10.91, 61.87, 69.14, 145.17, 153.69), ("[", "CMSS10", 10.91, 69.14, 72.29, 145.17, 153.69),
    ("i", "CMSSI10", 10.91, 72.3, 74.89, 145.17, 153.69), ("+ 1]", "CMSS10", 10.91, 78.39, 97.88, 145.17, 153.69),
    (" ←", "CMSY10", 10.91, 97.88, 111.84, 145.02, 153.69), (" A", "CMSSI10", 10.91, 111.84, 122.14, 145.17, 153.69),
    ("[", "CMSS10", 10.91, 122.14, 125.28, 145.17, 153.69), ("i", "CMSSI10", 10.91, 125.29, 127.89, 145.17, 153.69),
    ("];", "CMSS10", 10.91, 128.96, 135.12, 145.17, 153.69),
    ("6", "CMSSBX10", 7.97, 19.31, 23.69, 161.01, 167.24),
    ("i", "CMSSI10", 10.91, 61.87, 64.47, 158.72, 167.24), ("←", "CMSY10", 10.91, 68.57, 79.48, 158.57, 167.24),
    (" i", "CMSSI10", 10.91, 79.48, 85.1, 158.72, 167.24), ("−", "CMSY10", 10.91, 88.6, 97.07, 158.57, 167.24),
    (" 1;", "CMSS10", 10.91, 97.07, 107.98, 158.72, 167.24),
    ("7", "CMSSBX10", 7.97, 18.91, 23.29, 178.84, 185.07),
    ("A", "CMSSI10", 10.91, 45.11, 52.37, 176.54, 185.07), ("[", "CMSS10", 10.91, 52.38, 55.52, 176.54, 185.07),
    ("i", "CMSSI10", 10.91, 55.53, 58.13, 176.54, 185.07), ("+ 1]", "CMSS10", 10.91, 61.62, 81.12, 176.54, 185.07),
    (" ←", "CMSY10", 10.91, 81.12, 95.08, 176.4, 185.07), (" key", "CMSSI10", 10.91, 95.08, 113.0, 176.54, 185.07),
    (";", "CMSS10", 10.91, 114.2, 117.22, 176.54, 185.07)]


def ruled_vlined() -> list[RawDrawing]:
    """algorithm2e's [ruled,vlined]: the caption's rules, the block's, and two block lines, each
    an upright 0.4 pt stroke ending on a 5.5 pt foot."""
    return [stroke(0, 28.35, 73.14, 334.49, 73.14, 0.8), stroke(1, 28.35, 87.62, 334.49, 87.62, 0.8),
            stroke(2, 34.0, 103.56, 34.0, 189.53, 0.4), stroke(3, 50.76, 144.21, 50.76, 171.7, 0.4),
            stroke(4, 50.96, 171.51, 56.42, 171.51, 0.4), stroke(5, 34.2, 189.33, 39.66, 189.33, 0.4),
            stroke(6, 28.35, 195.8, 334.49, 195.8, 0.8)]


def test_a_numbered_vlined_algorithm_is_its_statements_and_a_column_of_numbers():
    slide = classify_page(page(spans(ALGORITHM), [], ruled_vlined()), BODY)
    assert slide["left_in_background"] == []  # (lines 3-6 were a formula picture)
    assert not [e for e in slide["elements"] if e["kind"] == "table"]
    statements = texts(slide)
    for statement in ("for j ← 2 to n do", "key ← A[j];", "i ← j − 1;", "while i > 0 and A[i] > key do",
                      "A[i + 1] ← A[i];", "i ← i − 1;", "A[i + 1] ← key;"):
        assert statement in statements
    by_text = {said(p): p for p in paragraphs(slide)}
    # each statement a paragraph at its own indent, as the block nests it
    assert [round(by_text[t]["text_x0"], 2) for t in ("for j ← 2 to n do", "key ← A[j];", "A[i + 1] ← A[i];")] == \
        [28.35, 45.11, 61.87]
    numbers = [by_text[str(n)] for n in range(1, 8)]
    assert all(p["align"] == "right" for p in numbers)


def test_an_upright_rule_on_a_short_foot_is_bare_and_a_ticked_axis_is_not():
    stranger = Rect(200.0, 100.0, 250.0, 150.0)  # (another graphic of the page, in no rule's region)
    foot = [Rect(34.0, 103.56, 34.0, 189.53), Rect(34.2, 189.33, 39.66, 189.33), stranger]
    assert bare_rule(Rect(34.0, 103.56, 39.66, 189.53), foot, BODY)
    # (a y-axis with 5 pt ticks: several short strokes, the axis's region as wide)
    ticks = [Rect(100.0, 80.0, 100.0, 150.0)] + [Rect(95.0, y, 100.0, y) for y in (80.0, 115.0, 150.0)]
    assert not bare_rule(Rect(95.0, 80.0, 100.0, 150.0), ticks, BODY)
    # (nor an L of axes: its x-axis is longer than a foot)
    axes = [Rect(100.0, 80.0, 100.0, 150.0), Rect(100.0, 150.0, 200.0, 150.0)]
    assert not bare_rule(Rect(100.0, 80.0, 200.0, 150.0), axes, BODY)


def test_a_ranked_table_keeps_its_rank_column():
    # 1 Alice 30 / 2 Bob 25 / 3 Carol 41 in a rule-less tabular, every cell in the body size
    rows = [(str(n), name, age) for n, name, age in ((1, "Alice", "30"), (2, "Bob", "25"), (3, "Carol", "41"))]
    words: list[Word] = list(TITLE)
    for i, (n, name, age) in enumerate(rows):
        top = 100.0 + 15.0 * i
        words += [(n, "CMSS10", 10.91, 60.0, 65.45, top, top + 8.52),
                  (name, "CMSS10", 10.91, 100.0, 125.0, top, top + 8.52),
                  (age, "CMSS10", 10.91, 160.0, 170.9, top, top + 8.52)]
    slide = classify_page(page(spans(words), [], []), BODY)
    tables = [e for e in slide["elements"] if e["kind"] == "table"]
    assert len(tables) == 1 and len(tables[0]["columns"]) == 3


def disc(k: int, x0: float, y0: float, d: float) -> RawDrawing:
    """A filled circle as TikZ draws one: four quarter arcs."""
    r, c = d / 2, 0.5523 * d / 2
    cx, cy = x0 + r, y0 + r
    path: list[PathItem] = [
        ("c", [[cx + r, cy], [cx + r, cy + c], [cx + c, cy + r], [cx, cy + r]]),
        ("c", [[cx, cy + r], [cx - c, cy + r], [cx - r, cy + c], [cx - r, cy]]),
        ("c", [[cx - r, cy], [cx - r, cy - c], [cx - c, cy - r], [cx, cy - r]]),
        ("c", [[cx, cy - r], [cx + c, cy - r], [cx + r, cy - c], [cx + r, cy]])]
    return {"id": f"p0d{k}", "type": "f", "items": "cccc", "bbox": [x0, y0, x0 + d, y0 + d], "fill": "#3333b3",
            "stroke": None, "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False,
            "corners": {}, "path": path}


def test_numbers_on_balls_are_list_labels_not_line_numbers():
    # beamer's enumerate items=circle: 7.97 pt numbers beside 10.91 pt items, as algorithm2e's
    # are, but each on its ball (19_labels_on_graphics' "Circle numbers")
    words = spans([("Circle", "CMSS12", 14.35, 8.5, 41.31, 8.85, 20.06),
                   ("1", "CMSS8", 7.97, 21.61, 25.85, 97.83, 104.06), ("One", "CMSS10", 10.91, 32.73, 51.23, 95.53, 104.06),
                   ("on", "CMSS10", 10.91, 54.86, 65.95, 95.53, 104.06),
                   ("2", "CMSS8", 7.97, 21.61, 25.85, 114.37, 120.6), ("Two", "CMSS10", 10.91, 32.73, 52.75, 112.07, 120.6),
                   ("on", "CMSS10", 10.91, 56.39, 67.47, 112.07, 120.6),
                   ("3", "CMSS8", 7.97, 21.61, 25.85, 130.91, 137.14),
                   ("Three", "CMSS10", 10.91, 32.73, 59.18, 128.61, 137.14),
                   ("on", "CMSS10", 10.91, 62.81, 73.9, 128.61, 137.14)])
    for s in words:
        if s["font"] == "CMSS8":
            s["color"] = "#ffffff"
    balls = [disc(0, 19.48, 97.15, 8.5), disc(1, 19.48, 113.69, 8.5), disc(2, 19.48, 130.23, 8.5)]
    slide = classify_page(page(words, [], balls), BODY)
    assert slide["left_in_background"] == []
    items = [p for p in paragraphs(slide) if said(p).endswith("on")]
    assert [said(p) for p in items] == ["One on", "Two on", "Three on"]
    assert all(p["bullet"] is not None for p in items)


def unnumbered_loop(bold: bool) -> RawPage:
    """algpseudocode without line numbers: \\State $lo \\gets 0$, \\While{$lo \\le hi$} \\State
    $mid \\gets lo + 1$ \\EndWhile (review variations-8). `bold`: the keywords in CMSSBX10, as
    algpseudocode sets them, or in the text face."""
    key = "CMSSBX10" if bold else "CMSS10"
    return page(spans([("Pseudocode", "CMSS12", 14.35, 8.5, 77.94, 9.84, 21.06),
                       ("lo", "CMSSI10", BODY, 39.26, 47.31, 104.71, 113.24), ("←", "CMSY10", BODY, 51.07, 61.98, 104.57, 113.24),
                       (" 0", "CMSS10", BODY, 61.98, 70.46, 104.71, 113.24),
                       ("while", key, BODY, 39.26, 64.63, 118.26, 126.79), ("lo", "CMSSI10", BODY, 68.29, 76.34, 118.26, 126.79),
                       ("≤", "CMSY10", BODY, 80.1, 88.57, 118.12, 126.79), (" hi", "CMSSI10", BODY, 88.57, 99.84, 118.26, 126.79),
                       ("do", key, BODY, 104.55, 116.67, 118.26, 126.79),
                       ("mid", "CMSSI10", BODY, 55.62, 72.51, 131.81, 140.33), ("←", "CMSY10", BODY, 76.59, 87.5, 131.67, 140.33),
                       (" lo", "CMSSI10", BODY, 87.5, 98.58, 131.81, 140.33), (" + 1", "CMSS10", BODY, 98.58, 118.09, 131.81, 140.33),
                       ("end", key, BODY, 39.26, 57.07, 145.36, 153.88), ("while", key, BODY, 60.7, 86.08, 145.36, 153.88)]),
                [], [])


def test_an_unnumbered_algorithm_is_its_statements():
    slide = classify_page(unnumbered_loop(True), BODY)
    # ("lo ← 0" was a display, "while lo ≤ hi do" and "end while" in its picture)
    assert [e for e in slide["elements"] if e["kind"] == "image"] == []
    assert slide["left_in_background"] == []
    # a statement a paragraph: "while ... do" ran on into its body and its end, one line in Slides
    assert texts(slide)[1:] == ["lo ← 0", "while lo ≤ hi do", "mid ← lo + 1", "end while"]
    assert [round(p["text_x0"], 2) for p in paragraphs(slide)[1:]] == [39.26, 39.26, 55.62, 39.26]


BOLD_OPENINGS: list[Word] = [
    # \item \textbf{Input:} a weighted graph $G$ with $n$ vertices and a source vertex in it.
    # \item \textbf{Output:} the shortest distance from the source to every other vertex.
    ("▶", "MSAM10", BODY, 36.22, 44.7, 87.16, 98.07), ("Input:", "CMSSBX10", BODY, 50.16, 79.86, 90.79, 99.32),
    ("a", "CMSS10", BODY, 84.72, 89.96, 90.79, 99.32), ("weighted", "CMSS10", BODY, 93.59, 133.69, 90.79, 99.32),
    ("graph", "CMSS10", BODY, 137.32, 162.99, 90.79, 99.32), ("G", "CMSSI10", BODY, 166.7, 173.96, 90.79, 99.32),
    ("with", "CMSS10", BODY, 178.91, 198.53, 90.79, 99.32), ("n", "CMSSI10", BODY, 202.18, 207.81, 90.79, 99.32),
    ("vertices", "CMSS10", BODY, 211.65, 245.64, 90.79, 99.32), ("and", "CMSS10", BODY, 249.28, 265.77, 90.79, 99.32),
    ("a", "CMSS10", BODY, 269.41, 274.65, 90.79, 99.32), ("source", "CMSS10", BODY, 278.28, 306.95, 90.79, 99.32),
    ("vertex", "CMSS10", BODY, 50.17, 77.57, 104.34, 112.87), ("in", "CMSS10", BODY, 81.2, 89.43, 104.34, 112.87),
    ("it.", "CMSS10", BODY, 93.07, 102.63, 104.34, 112.87), ("▶", "MSAM10", BODY, 36.23, 44.7, 117.25, 128.16),
    ("Output:", "CMSSBX10", BODY, 50.17, 89.33, 120.88, 129.41), ("the", "CMSS10", BODY, 94.2, 108.61, 120.88, 129.41),
    ("shortest", "CMSS10", BODY, 112.24, 147.82, 120.88, 129.41),
    ("distance", "CMSS10", BODY, 151.46, 188.35, 120.88, 129.41),
    ("from", "CMSS10", BODY, 191.98, 213.15, 120.88, 129.41), ("the", "CMSS10", BODY, 216.79, 231.2, 120.88, 129.41),
    ("source", "CMSS10", BODY, 234.84, 263.5, 120.88, 129.41), ("to", "CMSS10", BODY, 267.14, 276.53, 120.88, 129.41),
    ("every", "CMSS10", BODY, 280.17, 303.64, 120.88, 129.41), ("other", "CMSS10", BODY, 307.27, 330.86, 120.88, 129.41),
    ("vertex.", "CMSS10", BODY, 50.17, 80.59, 134.43, 142.96),
    # \textbf{Do} write short sentences ... \par \textbf{If} the slide ... \par \textbf{Case 1:} ...
    ("Do", "CMSSBX10", BODY, 28.35, 43.01, 163.43, 171.96), ("write", "CMSS10", BODY, 46.65, 69.2, 163.43, 171.96),
    ("short", "CMSS10", BODY, 72.83, 95.46, 163.43, 171.96), ("sentences", "CMSS10", BODY, 99.09, 142.02, 163.43, 171.96),
    ("that", "CMSS10", BODY, 145.65, 164.39, 163.43, 171.96), ("the", "CMSS10", BODY, 168.04, 182.45, 163.43, 171.96),
    ("audience", "CMSS10", BODY, 186.08, 225.33, 163.43, 171.96), ("can", "CMSS10", BODY, 228.96, 244.67, 163.43, 171.96),
    ("read", "CMSS10", BODY, 248.32, 267.74, 163.43, 171.96), ("in", "CMSS10", BODY, 271.38, 279.6, 163.43, 171.96),
    ("a", "CMSS10", BODY, 283.24, 288.47, 163.43, 171.96), ("few", "CMSS10", BODY, 292.12, 307.74, 163.43, 171.96),
    ("seconds", "CMSS10", BODY, 28.35, 63.1, 176.98, 185.51), ("at", "CMSS10", BODY, 66.74, 75.91, 176.98, 185.51),
    ("most.", "CMSS10", BODY, 79.55, 104.81, 176.98, 185.51),
    ("If", "CMSSBX10", BODY, 28.35, 35.61, 190.53, 199.06), ("the", "CMSS10", BODY, 40.09, 54.5, 190.53, 199.06),
    ("slide", "CMSS10", BODY, 58.13, 77.98, 190.53, 199.06), ("is", "CMSS10", BODY, 81.62, 88.39, 190.53, 199.06),
    ("crowded,", "CMSS10", BODY, 92.03, 132.31, 190.53, 199.06), ("split", "CMSS10", BODY, 135.96, 154.9, 190.53, 199.06),
    ("it", "CMSS10", BODY, 158.53, 165.06, 190.53, 199.06), ("into", "CMSS10", BODY, 168.7, 186.31, 190.53, 199.06),
    ("two", "CMSS10", BODY, 189.96, 206.19, 190.53, 199.06), ("slides", "CMSS10", BODY, 209.82, 233.85, 190.53, 199.06),
    ("with", "CMSS10", BODY, 237.49, 257.1, 190.53, 199.06), ("one", "CMSS10", BODY, 260.74, 276.66, 190.53, 199.06),
    ("idea", "CMSS10", BODY, 280.3, 298.6, 190.53, 199.06), ("each", "CMSS10", BODY, 302.25, 322.8, 190.53, 199.06),
    ("instead.", "CMSS10", BODY, 28.35, 63.42, 204.08, 212.61),
    ("Case", "CMSSBX10", BODY, 28.35, 51.9, 217.63, 226.16), ("1:", "CMSSBX10", BODY, 55.75, 65.08, 217.63, 226.16),
    ("the", "CMSS10", BODY, 69.88, 84.29, 217.63, 226.16), ("list", "CMSS10", BODY, 87.79, 101.1, 217.63, 226.16),
    ("is", "CMSS10", BODY, 104.6, 111.38, 217.63, 226.16), ("empty,", "CMSS10", BODY, 114.87, 144.78, 217.63, 226.16),
    ("so", "CMSS10", BODY, 148.32, 157.95, 217.63, 226.16), ("we", "CMSS10", BODY, 161.44, 173.44, 217.63, 226.16),
    ("return", "CMSS10", BODY, 176.93, 204.41, 217.63, 226.16), ("the", "CMSS10", BODY, 207.91, 222.32, 217.63, 226.16),
    ("default", "CMSS10", BODY, 225.82, 257.02, 217.63, 226.16), ("value", "CMSS10", BODY, 260.53, 283.85, 217.63, 226.16),
    ("right", "CMSS10", BODY, 287.35, 308.69, 217.63, 226.16), ("away", "CMSS10", BODY, 312.19, 334.24, 217.63, 226.16),
    ("to", "CMSS10", BODY, 28.35, 37.74, 231.18, 239.71), ("the", "CMSS10", BODY, 41.37, 55.78, 231.18, 239.71),
    ("caller.", "CMSS10", BODY, 59.43, 86.28, 231.18, 239.71)]


def test_items_and_paragraphs_opening_on_a_bold_keyword_are_no_pseudocode():
    # the guard of `pseudocode_statement` (review codereview5 kw.tex, two of its slides on one
    # page): two items and three paragraphs opening on bold "Input:", "Output:", "Do", "If",
    # "Case 1:", each wrapped onto a short line, were cut after their first lines
    slide = classify_page(page(spans(BOLD_OPENINGS), [], []), BODY)
    assert [said(p).split()[:2] for p in paragraphs(slide)] == [
        ["Input:", "a"], ["Output:", "the"], ["Do", "write"], ["If", "the"], ["Case", "1:"]]
    assert [said(p).split()[-1] for p in paragraphs(slide)] == ["it.", "vertex.", "most.", "instead.", "caller."]


def test_formula_lines_by_no_keyword_are_as_they_were():
    # the guard: with no bold keyword the block is no pseudocode, and "lo ← 0" is still a display
    slide = classify_page(unnumbered_loop(False), BODY)
    assert any(e["kind"] == "image" and e["role"] == "math" for e in slide["elements"])
