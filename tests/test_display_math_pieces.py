"""Display formulas that came apart, on pages taken from pdflatex PDFs in beamer's sans math (the
geometry of review reproducers, trimmed to what matters):

- a matrix of digits or a cases display: its rows of digits are CMSS, no math font nor operator,
  so the rows starting at the bracket or brace ("1 0 0", "0 0 1", a cases' "0") and the words of
  its second column ("otherwise.") stayed text while the rest was the display's picture
  (`same_formula`);
- a fraction whose denominator holds a radical (2√T) or whose numerator ends on an italic letter
  (c σ² log T): `typeset_fraction` refused the bar, which became a figure region with half the
  formula in it, the rest left in the background;
- a mark stacked over a relation (\\stackrel{\\text{iid}}{\\sim}, \\overset{!}{=}, \\doteq,
  \\stackrel{\\text{def}}{=}): a line of its own, it stayed a stray text box (`stacked_marks`), and
  \\doteq's dot also went into the picture of the hole above it."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)."""


def spans(words: list[Word], color: str) -> list[RawSpan]:
    return [{"id": "", "text": text, "font": font, "size": size, "color": color, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for text, font, size, x0, x1, top, base in words]


def rule(x0: float, x1: float, y: float, n: int) -> RawDrawing:
    """A fraction bar or radical overbar as pdflatex strokes it."""
    return {"id": f"p0d{n}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": 0.44, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    for i, s in enumerate(words):
        s["id"] = f"p0s{i}"
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[str]:
    return [e["role"] for e in slide["elements"] if e["kind"] == "image"]


def test_a_matrix_of_digits_is_one_display_picture():
    # I_3 = \begin{bmatrix} 1 & 0 & 0 \\ 0 & 1 & 0 \\ 0 & 0 & 1 \end{bmatrix}
    words = spans([("The", "CMSS10", BODY, 28.35, 46.24, 97.01, 105.53),
                   ("identity", "CMSS10", BODY, 49.87, 83.78, 97.01, 105.53),
                   ("I", "CMSSI10", BODY, 144.85, 147.87, 123.18, 131.7), ("3", "CMSS8", 7.97, 147.88, 152.11, 127.11, 133.34),
                   ("=", "CMSS10", BODY, 155.64, 164.12, 123.18, 131.7),
                   ("", "CMEX10", BODY, 167.15, 174.42, 109.09, 109.77),
                   ("", "CMEX10", BODY, 167.15, 174.42, 128.73, 129.41),
                   ("1", "CMSS10", BODY, 174.43, 179.88, 109.61, 118.13), ("0", "CMSS10", BODY, 189.84, 195.3, 109.61, 118.13),
                   ("0", "CMSS10", BODY, 205.26, 210.71, 109.61, 118.13),
                   ("0", "CMSS10", BODY, 174.43, 179.88, 123.16, 131.68), ("1", "CMSS10", BODY, 189.84, 195.3, 123.16, 131.68),
                   ("0", "CMSS10", BODY, 205.26, 210.71, 123.16, 131.68),
                   ("0", "CMSS10", BODY, 174.43, 179.88, 136.71, 145.23), ("0", "CMSS10", BODY, 189.84, 195.3, 136.71, 145.23),
                   ("1", "CMSS10", BODY, 205.26, 210.71, 136.71, 145.23),
                   ("", "CMEX10", BODY, 210.72, 217.98, 109.09, 109.77),
                   ("", "CMEX10", BODY, 210.72, 217.98, 128.73, 129.41),
                   ("has", "CMSS10", BODY, 28.35, 43.39, 155.82, 164.35),
                   ("determinant", "CMSS10", BODY, 47.02, 101.69, 155.82, 164.35),
                   ("one.", "CMSS10", BODY, 105.33, 124.28, 155.82, 164.35)], "#000000")
    slide = classify_page(page(words, []), BODY)
    assert pictures(slide) == ["math"]
    assert texts(slide) == ["The identity", "has determinant one."]  # "1  0  0" and "0  0  1" were text
    assert not slide.get("left_in_background")


def test_a_cases_display_is_one_picture_with_its_words():
    # \ell(z) = \begin{cases} 1 - z & \text{if } z < 1, \\ 0 & \text{otherwise.} \end{cases}
    words = spans([("The", "CMSS10", BODY, 28.35, 46.24, 94.0, 102.53), ("hinge", "CMSS10", BODY, 49.87, 74.02, 94.0, 102.53),
                   ("loss", "CMSS10", BODY, 77.67, 94.07, 94.0, 102.53), ("is", "CMSS10", BODY, 97.71, 104.48, 94.0, 102.53),
                   ("ℓ", "CMMI10", BODY, 119.23, 123.77, 127.17, 135.69), ("(", "CMSS10", BODY, 123.77, 128.01, 127.17, 135.69),
                   ("z", "CMSSI10", BODY, 128.02, 132.75, 127.17, 135.69), (") =", "CMSS10", BODY, 133.71, 149.46, 127.17, 135.69),
                   ("�", "CMEX10", BODY, 152.5, 161.28, 116.36, 117.04),
                   ("1", "CMSS10", BODY, 161.29, 166.74, 119.56, 128.09), (" −", "CMSY10", BODY, 166.74, 177.64, 119.42, 128.09),
                   (" z", "CMSSI10", BODY, 177.64, 184.81, 119.56, 128.09), ("if", "CMSS10", BODY, 196.68, 202.61, 119.56, 128.09),
                   ("z", "CMSSI10", BODY, 206.26, 210.99, 119.56, 128.09), ("<", "CMMI10", BODY, 214.99, 223.46, 119.56, 128.09),
                   (" 1", "CMSS10", BODY, 223.46, 231.96, 119.56, 128.09), (",", "CMMI10", BODY, 231.96, 234.98, 119.56, 128.09),
                   ("0", "CMSS10", BODY, 161.29, 166.74, 135.82, 144.35),
                   ("otherwise.", "CMSS10", BODY, 196.68, 242.37, 135.82, 144.35),
                   ("It", "CMSS10", BODY, 28.35, 35.31, 160.33, 168.86), ("is", "CMSS10", BODY, 38.94, 45.71, 160.33, 168.86),
                   ("convex", "CMSS10", BODY, 49.36, 80.19, 160.33, 168.86), ("but", "CMSS10", BODY, 83.82, 99.02, 160.33, 168.86),
                   ("not", "CMSS10", BODY, 102.65, 117.67, 160.33, 168.86),
                   ("smooth.", "CMSS10", BODY, 121.31, 157.96, 160.33, 168.86)], "#000000")
    slide = classify_page(page(words, []), BODY)
    assert pictures(slide) == ["math"]
    assert texts(slide) == ["The hinge loss is", "It is convex but not smooth."]  # "0" and "otherwise." were text


def test_a_cases_row_of_a_value_and_words_is_the_display_s():
    # f(z) = \begin{cases} 1 & \text{if } z < 1, \\ 0 & \text{otherwise.} \end{cases}: "0" and
    # "otherwise." 1 em apart are one line, mostly prose, its words under "if"
    words = spans([("f", "CMSSI10", BODY, 128.17, 133.87, 124.54, 133.07), ("(", "CMSS10", BODY, 133.87, 138.1, 124.54, 133.07),
                   ("z", "CMSSI10", BODY, 138.11, 142.84, 124.54, 133.07), (") =", "CMSS10", BODY, 143.81, 159.55, 124.54, 133.07),
                   ("�", "CMEX10", BODY, 162.59, 171.38, 113.73, 114.41),
                   ("1", "CMSS10", BODY, 171.38, 176.84, 116.94, 125.46), ("if", "CMSS10", BODY, 187.75, 193.67, 116.94, 125.46),
                   ("z", "CMSSI10", BODY, 197.32, 202.06, 116.94, 125.46), ("<", "CMMI10", BODY, 206.05, 214.53, 116.94, 125.46),
                   (" 1", "CMSS10", BODY, 214.53, 223.02, 116.94, 125.46), (",", "CMMI10", BODY, 223.02, 226.04, 116.94, 125.46),
                   ("0", "CMSS10", BODY, 171.38, 176.84, 133.19, 141.72),
                   ("otherwise.", "CMSS10", BODY, 187.75, 233.42, 133.19, 141.72)], "#000000")
    slide = classify_page(page(words, []), BODY)
    assert pictures(slide) == ["math"]  # was no picture: the display in the background, "0 otherwise." text
    assert texts(slide) == []


def test_a_block_title_over_a_display_flush_with_it_stays_text():
    # the guard the cases' column narrowed: \begin{block}{Cheeger inequality} $\frac{d-\lambda_2}{2}
    # \le h(G) \le \sqrt{2d(d-\lambda_2)}$ - the title starts where the formula does, 5.4 pt over it
    words = spans([("Cheeger", "CMSS12", 11.955, 10.91, 49.8, 88.14, 97.48),
                   ("inequality", "CMSS12", 11.955, 53.7, 99.99, 88.14, 97.48)], "#3333b3") + \
        spans([("d", "URWPalladioL-Ital", 7.97, 12.2, 16.19, 106.23, 112.08), ("−", "CMSY10", 8.305, 16.39, 22.84, 105.49, 112.08),
               ("λ", "PazoMath-Italic", 7.97, 23.04, 27.87, 107.02, 112.08), ("2", "URWPalladioL-Roma", 5.978, 27.97, 30.95, 109.14, 113.42),
               ("2", "URWPalladioL-Roma", 7.97, 19.79, 23.77, 114.89, 120.61), ("≤", "CMSY10", 11.367, 35.81, 44.65, 107.81, 116.84),
               ("h", "URWPalladioL-Ital", BODY, 48.01, 53.46, 108.83, 116.84), ("(", "CMR10", 11.367, 53.74, 58.15, 107.96, 116.84),
               ("G", "URWPalladioL-Ital", BODY, 58.52, 66.4, 108.83, 116.84), (")", "CMR10", 11.367, 66.78, 71.19, 107.96, 116.84),
               (" ≤", "CMSY10", 11.367, 71.19, 83.33, 107.81, 116.84), ("�", "CMEX10", BODY, 86.63, 97.76, 106.72, 107.4),
               ("2", "URWPalladioL-Roma", BODY, 97.68, 103.13, 109.02, 116.84), ("d", "URWPalladioL-Ital", BODY, 103.27, 108.72, 108.83, 116.84),
               ("(", "CMR10", 11.367, 109.0, 113.41, 107.96, 116.84), ("d", "URWPalladioL-Ital", BODY, 113.68, 119.13, 108.83, 116.84),
               (" −", "CMSY10", 11.367, 119.13, 130.36, 107.81, 116.84), (" λ", "PazoMath-Italic", BODY, 130.36, 139.35, 109.91, 116.84),
               ("2", "URWPalladioL-Roma", 7.97, 139.49, 143.48, 112.82, 118.53), (")", "CMR10", 11.367, 144.11, 148.52, 107.96, 116.84)],
              "#000000")
    slide = classify_page(page(words, [rule(12.11, 31.45, 114.12, 0), rule(97.68, 148.65, 107.19, 1)]), BODY)
    assert pictures(slide) == ["math"]
    assert texts(slide) == ["Cheeger inequality"]


def test_a_fraction_over_a_radical_is_one_display_picture():
    # R(\hat f) - R^\star \le \frac{\|w\|^2 + \log n}{2\sqrt{T}} + \frac{\sigma^2}{\sqrt{n}}.
    words = spans([("The", "CMSS10", BODY, 28.35, 46.24, 97.25, 105.78), ("bound", "CMSS10", BODY, 49.87, 78.15, 97.25, 105.78),
                   ("reads", "CMSS10", BODY, 81.78, 105.39, 97.25, 105.78),
                   ("R", "CMSSI10", BODY, 102.57, 109.61, 125.78, 134.3), ("(ˆ", "CMSS10", BODY, 110.52, 121.43, 123.05, 134.3),
                   ("f", "CMSSI10", BODY, 114.76, 120.47, 125.78, 134.3), (")", "CMSS10", BODY, 120.47, 124.7, 125.78, 134.3),
                   (" −", "CMSY10", BODY, 124.7, 135.61, 125.64, 134.3), (" R", "CMSSI10", BODY, 135.61, 145.08, 125.78, 134.3),
                   ("⋆", "CMMI8", 7.97, 145.99, 150.22, 123.57, 129.8), ("≤", "CMSY10", BODY, 153.75, 162.23, 125.64, 134.3),
                   ("∥", "CMSY10", BODY, 166.46, 171.92, 118.26, 126.92), ("w", "CMSSI10", BODY, 171.92, 179.37, 118.4, 126.92),
                   ("∥", "CMSY10", BODY, 180.56, 186.01, 118.26, 126.92), ("2", "CMSS8", 7.97, 186.01, 190.24, 116.74, 122.96),
                   ("+ log", "CMSS10", BODY, 193.17, 217.57, 118.4, 126.92), (" n", "CMSSI10", BODY, 217.57, 225.19, 118.4, 126.92),
                   ("2", "CMSS10", BODY, 184.21, 189.67, 134.75, 143.27), ("√", "CMSY10", BODY, 189.67, 198.76, 125.31, 133.98),
                   ("T", "CMSSI10", BODY, 198.76, 206.18, 134.75, 143.27), ("+", "CMSS10", BODY, 229.01, 237.49, 125.78, 134.3),
                   ("σ", "CMMI10", BODY, 242.9, 249.13, 118.4, 126.92), ("2", "CMSS8", 7.97, 249.52, 253.76, 116.74, 122.96),
                   ("√", "CMSY10", BODY, 241.12, 250.2, 125.31, 133.98), ("n", "CMSSI10", BODY, 250.21, 255.84, 133.38, 141.91),
                   (".", "CMMI10", BODY, 257.23, 260.25, 125.78, 134.3),
                   ("for", "CMSS10", BODY, 28.35, 40.54, 155.45, 163.98), ("all", "CMSS10", BODY, 44.19, 54.6, 155.45, 163.98),
                   ("n", "CMSSI10", BODY, 58.29, 63.92, 155.45, 163.98), (".", "CMSS10", BODY, 64.12, 67.14, 155.45, 163.98)],
                  "#000000")
    bars = [rule(166.46, 225.39, 131.58, 0), rule(198.76, 207.64, 133.76, 1), rule(241.12, 256.04, 131.58, 2),
            rule(250.21, 256.04, 133.76, 3)]
    slide = classify_page(page(words, bars), BODY)
    assert pictures(slide) == ["math"]  # was a figure picture of "2√T" and its bar, the rest in the background
    assert texts(slide) == ["The bound reads", "for all n."]
    assert not slide.get("left_in_background")


def test_a_numerator_ending_on_an_italic_letter_keeps_its_bar_a_fraction():
    # ... + \frac{c\,\sigma^2 \log T}{\sqrt{T}}: T's italic correction ends the numerator 1.5 pt
    # short of the bar, and its denominator is a radical
    words = spans([("Let", "CMSS10", BODY, 28.35, 44.7, 100.0, 108.53),
                   ("E", "MSBM10", BODY, 150.0, 157.27, 128.51, 139.42), ("≤", "CMSY10", BODY, 160.0, 168.48, 130.75, 139.42),
                   ("c", "CMSSI10", BODY, 230.79, 235.63, 123.51, 132.04), (" σ", "CMMI10", BODY, 235.63, 244.59, 123.51, 132.04),
                   ("2", "SFSS0800", 7.97, 244.99, 249.22, 121.82, 128.08), ("log", "CMSS10", BODY, 251.54, 265.04, 123.51, 132.04),
                   (" T", "CMSSI10", BODY, 265.04, 274.44, 123.51, 132.04), ("√", "CMSY10", BODY, 244.36, 253.45, 130.42, 139.09),
                   ("T", "CMSSI10", BODY, 253.45, 260.87, 139.86, 148.39), (".", "CMMI10", BODY, 277.1, 280.12, 130.89, 139.42)],
                  "#000000")
    slide = classify_page(page(words, [rule(230.79, 275.91, 136.69, 0), rule(253.45, 262.33, 138.87, 1)]), BODY)
    assert "figure" not in pictures(slide)


def test_a_numerator_ending_upright_short_of_its_bar_is_no_fraction():
    # the guard the italic correction narrowed: an upright digit has none, and a part ending 1.5 pt
    # short of the bar on one is no part TeX made the bar for
    words = spans([("Let", "CMSS10", BODY, 28.35, 44.7, 100.0, 108.53),
                   ("E", "MSBM10", BODY, 150.0, 157.27, 128.51, 139.42), ("≤", "CMSY10", BODY, 160.0, 168.48, 130.75, 139.42),
                   ("c", "CMSSI10", BODY, 230.79, 235.63, 123.51, 132.04), (" σ", "CMMI10", BODY, 235.63, 244.59, 123.51, 132.04),
                   ("2", "SFSS0800", 7.97, 244.99, 249.22, 121.82, 128.08), ("log", "CMSS10", BODY, 251.54, 265.04, 123.51, 132.04),
                   (" 2", "CMSS10", BODY, 265.04, 274.44, 123.51, 132.04), ("√", "CMSY10", BODY, 244.36, 253.45, 130.42, 139.09),
                   ("T", "CMSSI10", BODY, 253.45, 260.87, 139.86, 148.39), (".", "CMMI10", BODY, 277.1, 280.12, 130.89, 139.42)],
                  "#000000")
    slide = classify_page(page(words, [rule(230.79, 275.91, 136.69, 0), rule(253.45, 262.33, 138.87, 1)]), BODY)
    assert "figure" in pictures(slide)


def test_marks_stacked_over_relations_go_into_their_holes():
    def bullet(top: float) -> RawSpan:
        return spans([("▶", "MSAM10", BODY, 36.22, 44.7, top, top + BODY)], "#3333b3")[0]
    words = [bullet(94.88)] + spans([
        ("Draw", "CMSS10", BODY, 50.16, 74.14, 98.51, 107.03), ("samples", "CMSS10", BODY, 77.79, 113.11, 98.51, 107.03),
        ("X", "CMSSI10", BODY, 116.8, 124.07, 98.51, 107.03), ("1", "CMSS8", 7.97, 124.07, 128.31, 102.44, 108.67),
        (", . . . ,", "CMMI10", BODY, 128.81, 151.19, 98.51, 107.03), (" X", "CMSSI10", BODY, 151.19, 160.31, 98.51, 107.03),
        ("n", "CMSSI8", 7.97, 160.32, 164.69, 102.44, 108.67), ("iid", "CMSS8", 7.97, 168.39, 176.79, 94.62, 100.85),
        ("∼", "CMSY10", BODY, 168.35, 176.83, 98.37, 107.03), (" P", "CMSSI10", BODY, 176.83, 186.83, 98.51, 107.03),
        ("from", "CMSS10", BODY, 191.38, 212.54, 98.51, 107.03), ("the", "CMSS10", BODY, 216.18, 230.59, 98.51, 107.03),
        ("model.", "CMSS10", BODY, 234.23, 264.73, 98.51, 107.03)], "#000000") + [bullet(113.83)] + spans([
            ("We", "CMSS10", BODY, 50.16, 65.0, 117.46, 125.98), ("require", "CMSS10", BODY, 68.65, 99.63, 117.46, 125.98),
            ("f", "CMSSI10", BODY, 103.32, 109.02, 117.46, 125.98), ("(", "CMSS10", BODY, 109.02, 113.25, 117.46, 125.98),
            ("x", "CMSSI10", BODY, 113.26, 118.29, 117.46, 125.98), (")", "CMSS10", BODY, 119.29, 123.52, 117.46, 125.98),
            ("!", "CMSS8", 7.97, 129.46, 132.14, 113.54, 119.77), ("= 0", "CMSS10", BODY, 126.56, 143.53, 117.46, 125.98),
            ("at", "CMSS10", BODY, 147.16, 156.33, 117.46, 125.98), ("the", "CMSS10", BODY, 159.97, 174.38, 117.46, 125.98),
            ("optimum.", "CMSS10", BODY, 178.02, 221.61, 117.46, 125.98)], "#000000") + [bullet(130.37)] + spans([
                ("By", "CMSS10", BODY, 50.16, 62.46, 134.0, 142.52), ("definition", "CMSS10", BODY, 66.09, 108.26, 134.0, 142.52),
                ("c", "CMSSI10", BODY, 111.95, 116.8, 134.0, 142.52), (".", "CMMI10", BODY, 123.47, 126.49, 127.78, 136.3),
                ("=", "CMSS10", BODY, 120.74, 129.22, 134.0, 142.52), (" d", "CMSSI10", BODY, 129.22, 137.89, 134.0, 142.52),
                ("up", "CMSS10", BODY, 142.56, 153.82, 134.0, 142.52), ("to", "CMSS10", BODY, 157.45, 166.85, 134.0, 142.52),
                ("rounding.", "CMSS10", BODY, 170.49, 213.24, 134.0, 142.52)], "#000000") + [bullet(149.32)] + spans([
                    ("Hence", "CMSS10", BODY, 50.17, 78.05, 152.95, 161.47), ("a", "CMSSI10", BODY, 81.71, 86.95, 152.95, 161.47),
                    ("def", "CMSS8", 7.97, 90.09, 100.8, 149.02, 155.25), ("=", "CMSS10", BODY, 91.21, 99.69, 152.95, 161.47),
                    ("b", "CMSSI10", BODY, 103.84, 109.47, 152.95, 161.47), (" + 1", "CMSS10", BODY, 109.47, 128.59, 152.95, 161.47),
                    ("for", "CMSS10", BODY, 132.23, 144.43, 152.95, 161.47), ("every", "CMSS10", BODY, 148.06, 171.53, 152.95, 161.47),
                    ("pair.", "CMSS10", BODY, 175.16, 195.37, 152.95, 161.47)], "#000000")
    raw = page(words, [])
    said = {s["id"]: s["text"] for s in raw["spans"]}
    slide = classify_page(raw, BODY)
    held = [sorted(said[sid] for sid in e["spans"]) for e in slide["elements"] if e["kind"] == "image"]
    # (each relation with its own mark only: \doteq's dot went into the hole above it too)
    assert held == [["iid", "∼"], ["!", "= 0"], [".", "="], ["=", "def"]]
    assert all(t not in ("iid", "!", ".", "def") for t in texts(slide))  # were text boxes of their own


def test_a_short_line_a_line_above_a_relation_is_no_mark():
    # the guard: a paragraph's last word, a baselineskip (1.2 em) over the next line's "=", stays its words
    words = spans([("end.", "CMSS10", BODY, 60.0, 78.0, 97.0, 105.53),
                   ("Then", "CMSS10", BODY, 28.35, 51.88, 110.0, 118.62), ("x", "CMSSI10", BODY, 55.5, 60.5, 110.0, 118.62),
                   ("=", "CMSS10", BODY, 64.0, 72.5, 110.0, 118.62), (" y", "CMSSI10", BODY, 72.5, 81.0, 110.0, 118.62),
                   ("holds.", "CMSS10", BODY, 85.0, 113.0, 110.0, 118.62)], "#000000")
    slide = classify_page(page(words, []), BODY)
    assert pictures(slide) == [] and texts(slide)[0].startswith("end.")


def test_a_heading_pulled_over_a_line_opening_on_an_arrow_is_no_mark():
    # the guard too: \textbf{Idea}\\[-0.6em] $\Rightarrow$ follows from the above. - "Idea" at the
    # line's size, 0.64 em over the arrow's baseline and as wide as it plus 0.9 em
    words = spans([("Idea", "CMSSBX10", BODY, 28.35, 49.37, 130.06, 138.59),
                   ("⇒", "CMSY10", BODY, 28.35, 39.26, 136.93, 145.59), ("follows", "CMSS10", BODY, 42.89, 73.64, 137.07, 145.59),
                   ("from", "CMSS10", BODY, 77.29, 98.44, 137.07, 145.59), ("the", "CMSS10", BODY, 102.08, 116.5, 137.07, 145.59),
                   ("above.", "CMSS10", BODY, 120.13, 149.65, 137.07, 145.59)], "#000000")
    slide = classify_page(page(words, []), BODY)
    assert pictures(slide) == []  # "Idea" and the arrow were a hole picture
    said = [t.replace("\t", " ") for t in texts(slide)]
    assert said == ["Idea", "⇒ follows from the above."]


def test_a_fraction_bar_painted_as_a_filled_box_is_a_bar():
    # \[ E[T] = h c_h + (1-h) c_m = \sum_{i=1}^{n} \frac{c_i}{n}. \] through latex + dvips + ps2pdf
    # (hunt pipelines-4, v_dvips.pdf p3): ps2pdf paints the bar as an image mask, a filled box
    # 0.48 pt thick (pdf.api.paints_its_box), where pdflatex strokes a line. As no bar, it was a
    # figure picture of the sum and the fraction, the rest of the display another picture.
    words = spans([("For", "CMSS10", BODY, 10.92, 25.56, 95.77, 103.95), ("a", "CMSS10", BODY, 29.28, 34.52, 95.77, 103.95),
                   ("hit", "CMSS10", BODY, 38.16, 50.38, 95.77, 103.95), ("rate", "CMSS10", BODY, 54.0, 71.8, 95.77, 103.95),
                   ("E", "MSBM10", BODY, 101.04, 108.31, 125.44, 136.35), ("[", "CMSS10", BODY, 108.36, 111.5, 128.17, 136.35),
                   ("T", "CMSSI10", BODY, 111.48, 118.9, 127.82, 136.35), ("] =", "CMSS10", BODY, 120.36, 135.08, 128.17, 136.35),
                   (" h c", "CMSSI10", BODY, 135.08, 150.64, 127.82, 136.35), ("h", "CMSSI8", 7.97, 150.6, 154.97, 130.18, 138.15),
                   ("+ (1", "CMSS10", BODY, 158.04, 178.61, 128.17, 136.35), (" −", "CMSY10", BODY, 178.61, 189.56, 125.44, 136.35),
                   (" h", "CMSSI10", BODY, 189.56, 197.63, 127.82, 136.35), (")", "CMSS10", BODY, 197.88, 202.11, 128.17, 136.35),
                   (" c", "CMSSI10", BODY, 202.11, 208.72, 127.82, 136.35), ("m", "CMSSI8", 7.97, 208.68, 215.4, 130.06, 138.03),
                   ("=", "CMSS10", BODY, 219.12, 227.6, 128.17, 136.35), ("n", "CMSSI8", 7.97, 236.28, 240.65, 114.7, 122.67),
                   ("�", "CMEX10", BODY, 230.64, 246.39, 116.09, 125.91), ("i", "CMSSI8", 7.97, 231.72, 233.74, 141.58, 149.55),
                   ("=1", "CMSS8", 7.97, 234.6, 245.43, 143.57, 149.55), ("c", "CMSSI10", BODY, 249.36, 254.2, 120.38, 128.91),
                   ("i", "CMSSI8", 7.97, 254.16, 256.18, 122.62, 130.59), ("n", "CMSSI10", BODY, 250.56, 256.19, 135.26, 143.79),
                   (".", "CMMI10", BODY, 258.72, 261.74, 125.44, 136.35)], "#000000")
    bar: RawDrawing = {"id": "p0d0", "type": "f", "items": "re", "bbox": [249.35, 133.36, 257.51, 133.84],
                       "fill": "#000000", "stroke": None, "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                       "soft_mask": False, "corners": {}, "path": [("re", [[249.35, 133.36], [257.51, 133.84]])]}
    slide = classify_page(page(words, [bar]), BODY)
    assert pictures(slide) == ["math"]
    assert texts(slide) == ["For a hit rate"]
