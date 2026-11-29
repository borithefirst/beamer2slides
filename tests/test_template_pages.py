"""Pages of home-made beamer templates whose words went into the background, on pages taken from
pdflatex PDFs (the reproducers' geometry, trimmed to what matters):

- a 60 pt 'DRAFT' turned 30° by the background template, over the body text: its 'A' was paired
  with the body's 'We' as a superscript over a subscript, and the body line, read as turned with
  it, was baked (`build_lines`);
- a frame number on a TikZ circle in the footline: the circle, a band ornament, was its figure
  region, and the number its label, left in the background on every frame (`inside_figure_share`);
  it is the frame's footer counter (`frame_counter`, `promote_theme_text`)."""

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
