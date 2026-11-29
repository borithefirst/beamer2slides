"""Items whose words open on something other than a word, on pages taken from pdflatex PDFs (the
geometry of review reproducers, trimmed to what matters):

- an item opening on an inline icon in a ball theme (Madrid, `\\item \\faWind\\ Air jet`): the
  icon was taken for the item's bullet, its ball left in the background beside an item that had
  none (`detect_bullet`); the ball is the bullet, the icon a hole in the item's words;
- an item opening on an inline picture (`\\item \\includegraphics[height=1.1em]{logo} Launch`, a
  colour emoji): the ▶ was a paragraph of literal "▶", the words a bulletless second box and
  the pictures baked into the background; in a ball theme the balls too (`item_marker`). The
  picture is a hole opening the item's words, after its bullet;
- an item that is all formula with a text-style big operator (`\\item $\\operatorname{tr} A =
  \\sum \\lambda_i$`, enumerate's "1. tr(A) = ∑ⁿᵢ₌₁ λᵢ"): Slides' runs cannot carry the ∑, so
  the item went into a display picture with its bullet, two numbered items with their numbers
  into one (`math_kind`); the formula is one hole after the bullet. The scripts stacked on the
  ∑, "n" over "i", had read as the word "ni" (`prose_share`);
- an item of an icon alone (`\\item \\faStar`): a figure by its characters, too small for a
  picture, so the item and its bullet were lost (`icon_only`, `icon_item`).

And a sentence opening on, or running through, an inline matrix (`For $A = \\begin{pmatrix} 2
& 1 \\\\ 1 & 2 \\end{pmatrix}$, the vector ...`): line building cut its row at the matrix, whose
delimiters hang from origins 1.4 em above it and whose rows stand over and under it; "For A ="
went complex, the sentence into a display picture with it, or the sentence into three boxes
(`join_inline_matrices`). The matrix is a hole in the sentence."""

import pytest

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)."""
ICON = "FontAwesome5Free-Solid"
BLUE = "#3333b3"


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": "", "text": text, "font": font, "size": size, "color": BLUE if font == "MSAM10" or text[-1:] == "." and len(text) == 2
             else "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for text, font, size, x0, x1, top, base in words]


def page(words: list[RawSpan], images: list[RawImage]) -> RawPage:
    for i, s in enumerate(words):
        s["id"] = f"p0s{i}"
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": images, "drawings": [],
            "links": [], "frame_label": None}


def paragraphs(slide: ir.Slide) -> list[ir.Paragraph]:
    return [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


def words(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"]).strip()


def icon_items(balls: bool, glyphs: str) -> RawPage:
    # \item \faWeightHanging\ Payload step ... / \item \faWind\ Air jet ... / \item \faHandPaper\ Human push
    # (`glyphs`: what extract reads for the three icons, U+FFFD for these; \faCheck reads \u2713)
    a, b, c = glyphs
    words = spans([(a, ICON, BODY, 32.73, 43.91, 106.55, 116.63), ("Payload", "CMSS10", BODY, 47.27, 82.8, 108.1, 116.63),
                   ("step", "CMSS10", BODY, 86.45, 105.04, 108.1, 116.63),
                   (b, ICON, BODY, 32.73, 43.93, 123.09, 133.17), ("Air", "CMSS10", BODY, 47.27, 60.85, 124.64, 133.17),
                   ("jet", "CMSS10", BODY, 64.49, 76.17, 124.64, 133.17),
                   (c, ICON, BODY, 32.73, 42.37, 139.63, 149.7), ("Human", "CMSS10", BODY, 45.91, 78.79, 141.18, 149.7),
                   ("push", "CMSS10", BODY, 82.42, 103.49, 141.18, 149.7)])
    images: list[RawImage] = [{"id": f"p0i{k}", "bbox": [22.0, y, 28.0, y + 6.0], "px": [6, 6]}
                              for k, y in enumerate([111.0, 127.0, 144.0])] if balls else []
    return page(words, images)


@pytest.mark.parametrize("glyphs", ["�" * 3, "✓⋆○"])
def test_an_item_opening_on_an_icon_keeps_its_ball_as_its_bullet(glyphs: str):
    # (an icon with Unicode - \faCheck's ✓, \faStar's ⋆, \faCircle's ○ - was no hole: no tofu for
    # math_kind, and graphic_holes leaves a box opening its line to detect_bullet; it stayed in
    # the background, "unsure", the item's words written over it)
    slide = classify_page(icon_items(True, glyphs), BODY)
    items = [p for p in paragraphs(slide) if p["bullet"] is not None]
    assert [words(p) for p in items] == ["Payload step", "Air jet", "Human push"]
    assert [b["kind"] for p in items if (b := p["bullet"]) is not None] == ["image"] * 3  # was icon, ball left behind
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["math"] * 3  # the icons: holes
    assert slide["left_in_background"] == []


def test_an_icon_label_with_no_ball_is_still_the_bullet():
    # the guard: \item[\faCheck] in a theme without balls, the icon is the item's label
    slide = classify_page(icon_items(False, "�" * 3), BODY)
    # (an icon bullet is a picture beside its item, `classify`'s icon bullets)
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["icon"] * 3
    assert [words(p) for p in paragraphs(slide)] == ["Payload step", "Air jet", "Human push"]


SCRIPT = 7.97


def big_operator_items(bullets: bool) -> RawPage:
    # \item $\operatorname{tr} A = \sum \lambda_i$, \quad $\det A = \prod \lambda_i$ (beamer's ▶),
    # then enumerate's \item $\operatorname{tr}(A) = \sum_{i=1}^n \lambda_i$, \item $\det(A) = ...$
    first: list[Word] = [("▶", "MSAM10", BODY, 36.23, 44.7, 119.96, 130.87)] if bullets else []
    one: list[Word] = [("1.", "CMSS10", BODY, 36.22, 44.7, 147.05, 155.58)] if bullets else []
    two: list[Word] = [("2.", "CMSS10", BODY, 36.22, 44.7, 163.59, 172.12)] if bullets else []
    return page(spans(first + [
        ("tr", "CMSS10", BODY, 50.17, 57.82, 123.59, 132.11), (" A", "CMSSI10", BODY, 57.82, 67.07, 123.59, 132.11),
        (" =", "CMSS10", BODY, 67.07, 78.58, 123.59, 132.11), ("\ufffd", "CMEX10", BODY, 81.62, 93.13, 123.25, 123.93),
        ("λ", "CMMI10", BODY, 94.95, 101.31, 123.59, 132.11), ("i", "CMSSI8", SCRIPT, 101.32, 103.33, 127.59, 133.82),
        (",", "CMSS10", BODY, 104.62, 107.64, 123.59, 132.12), ("det", "CMSS10", BODY, 122.19, 136.6, 123.59, 132.12),
        (" A", "CMSSI10", BODY, 136.6, 145.71, 123.59, 132.12), (" =", "CMSS10", BODY, 145.71, 157.22, 123.59, 132.12),
        ("\ufffd", "CMEX10", BODY, 160.26, 170.56, 123.25, 123.93), ("λ", "CMMI10", BODY, 172.38, 178.74, 123.59, 132.12),
        ("i", "CMSSI8", SCRIPT, 178.74, 180.76, 127.59, 133.82)] + one + [
        ("tr(", "CMSS10", BODY, 50.16, 62.2, 147.05, 155.58), ("A", "CMSSI10", BODY, 62.22, 69.49, 147.05, 155.58),
        (") =", "CMSS10", BODY, 69.5, 85.24, 147.05, 155.58), ("\ufffd", "CMEX10", BODY, 88.29, 99.8, 146.71, 147.4),
        ("n", "CMSSI8", SCRIPT, 99.8, 104.17, 144.32, 150.55), ("i", "CMSSI8", SCRIPT, 99.8, 101.82, 152.57, 158.8),
        ("=1", "CMSS8", SCRIPT, 102.61, 113.42, 152.57, 158.8), ("λ", "CMMI10", BODY, 115.75, 122.11, 147.05, 155.58),
        ("i", "CMSSI8", SCRIPT, 122.11, 124.13, 151.05, 157.28)] + two + [
        ("det(", "CMSS10", BODY, 50.16, 68.8, 163.59, 172.12), ("A", "CMSSI10", BODY, 68.83, 76.1, 163.59, 172.12),
        (") =", "CMSS10", BODY, 76.1, 91.85, 163.59, 172.12), ("\ufffd", "CMEX10", BODY, 94.89, 105.19, 163.25, 163.93),
        ("n", "CMSSI8", SCRIPT, 105.19, 109.56, 160.86, 167.09), ("i", "CMSSI8", SCRIPT, 105.19, 107.21, 169.11, 175.34),
        ("=1", "CMSS8", SCRIPT, 108.0, 118.82, 169.11, 175.34), ("λ", "CMMI10", BODY, 121.14, 127.5, 163.59, 172.12),
        ("i", "CMSSI8", SCRIPT, 127.5, 129.52, 167.59, 173.82)]), [])


def test_an_item_that_is_all_formula_with_a_big_operator_is_one_hole_after_its_bullet():
    slide = classify_page(big_operator_items(True), BODY)
    items = [p for p in paragraphs(slide) if p["bullet"] is not None]
    # (each a bulleted paragraph of its own; were display pictures, the bullet and numbers in them)
    assert [b["text"] for p in items if (b := p["bullet"]) is not None] == ["▶", "1.", "2."]
    holes = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["role"] for e in holes] == ["math"] * 3
    assert all(e["bbox"][0] >= 49 for e in holes)  # after the bullet, not over it


def test_the_same_formulas_without_bullets_are_still_display_pictures():
    # the guard: no bullet, no label, no paragraph around them - display formulas
    slide = classify_page(big_operator_items(False), BODY)
    assert paragraphs(slide) == []
    assert {e["role"] for e in slide["elements"] if e["kind"] == "image"} == {"math"}


def bar(x0: float, x1: float, y: float, n: int) -> RawDrawing:
    """A fraction bar as pdflatex strokes it."""
    return {"id": f"p0d{n}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": 0.44, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def integral_among_sums() -> RawPage:
    # enumerate's \item $\sum_{i=1}^n i = \frac{n(n+1)}{2}$, \item $\int_0^1 x^2\,dx = \frac13$,
    # \item $\sum_{i=1}^n i^2 = \frac{n(n+1)(2n+1)}{6}$ (review codereview3 c6 s1)
    raw = page(spans([
        ("1.", "CMSS10", BODY, 36.22, 44.7, 104.51, 113.04), ("\ufffd", "CMEX10", BODY, 50.16, 61.67, 104.18, 104.86),
        ("n", "CMSSI8", SCRIPT, 61.68, 66.05, 101.78, 108.01), ("i", "CMSSI8", SCRIPT, 61.68, 63.7, 110.04, 116.27),
        ("=1", "CMSS8", SCRIPT, 64.49, 75.3, 110.04, 116.27), ("i", "CMSSI10", BODY, 77.62, 80.22, 104.51, 113.04),
        ("=", "CMSS10", BODY, 84.32, 92.8, 104.51, 113.04), ("n", "CMSSI8", SCRIPT, 97.03, 101.4, 101.44, 107.67),
        ("(", "CMSS8", SCRIPT, 101.54, 104.83, 101.44, 107.67), ("n", "CMSSI8", SCRIPT, 104.83, 109.2, 101.44, 107.67),
        ("+1)", "CMSS8", SCRIPT, 109.33, 123.44, 101.44, 107.67), ("2", "CMSS8", SCRIPT, 108.12, 112.36, 110.57, 116.8),
        ("2.", "CMSS10", BODY, 36.22, 44.7, 123.13, 131.65), ("\ufffd", "CMEX10", BODY, 50.16, 56.81, 122.18, 122.86),
        ("1", "CMSS8", SCRIPT, 57.44, 61.67, 119.79, 126.02), ("0", "CMSS8", SCRIPT, 55.32, 59.55, 129.25, 135.48),
        ("x", "CMSSI10", BODY, 63.99, 69.02, 123.13, 131.65), ("2", "CMSS8", SCRIPT, 70.02, 74.25, 121.46, 127.69),
        ("dx", "CMSSI10", BODY, 76.57, 87.23, 123.13, 131.65), ("=", "CMSS10", BODY, 91.27, 99.74, 123.13, 131.65),
        ("1", "CMSS8", SCRIPT, 103.98, 108.21, 121.13, 127.36), ("3", "CMSS8", SCRIPT, 103.98, 108.21, 129.18, 135.41),
        ("3.", "CMSS10", BODY, 36.22, 44.7, 142.29, 150.82), ("\ufffd", "CMEX10", BODY, 50.16, 61.67, 141.96, 142.64),
        ("n", "CMSSI8", SCRIPT, 61.68, 66.05, 139.56, 145.79), ("i", "CMSSI8", SCRIPT, 61.68, 63.7, 147.82, 154.04),
        ("=1", "CMSS8", SCRIPT, 64.49, 75.3, 147.82, 154.04), ("i", "CMSSI10", BODY, 77.62, 80.22, 142.29, 150.82),
        ("2", "CMSS8", SCRIPT, 81.29, 85.52, 140.63, 146.86), ("=", "CMSS10", BODY, 89.05, 97.53, 142.29, 150.82),
        ("n", "CMSSI8", SCRIPT, 101.76, 106.13, 139.22, 145.44), ("(", "CMSS8", SCRIPT, 106.27, 109.56, 139.22, 145.44),
        ("n", "CMSSI8", SCRIPT, 109.56, 113.93, 139.22, 145.44), ("+1)(2", "CMSS8", SCRIPT, 114.07, 135.7, 139.22, 145.44),
        ("n", "CMSSI8", SCRIPT, 135.71, 140.08, 139.22, 145.44), ("+1)", "CMSS8", SCRIPT, 140.21, 154.32, 139.22, 145.44),
        ("6", "CMSS8", SCRIPT, 125.93, 130.16, 148.35, 154.58)]), [])
    raw["drawings"] = [bar(97.03, 123.45, 110.31, 0), bar(103.98, 108.21, 128.92, 1), bar(101.76, 154.33, 148.09, 2)]
    return raw


def test_an_item_holding_italic_math_words_is_a_hole_like_its_siblings():
    # beamer's sans math sets `dx` as the CMSSI10 word "dx": prose_share read the ∫ item as 0.2
    # prose, so it stayed a display while its ∑ siblings became holes - the list came apart and
    # the display, blocked by their holes, was left in the background with its "2." in no element
    slide = classify_page(integral_among_sums(), BODY)
    items = [p for p in paragraphs(slide) if p["bullet"] is not None]
    assert [b["text"] for p in items if (b := p["bullet"]) is not None] == ["1.", "2.", "3."]
    holes = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["role"] for e in holes] == ["math"] * 3
    assert all(e["bbox"][0] >= 49 for e in holes)  # after the numbers
    assert slide["left_in_background"] == []


def display_sum_under_an_integral() -> RawPage:
    # enumerate's \item $\sum_{i=1}^n i = \frac{n(n+1)}{2}$, \item $\int_0^1 x^2\,dx = \frac13$,
    # then itemize's \item $\displaystyle\sum_{i=1}^n \lambda_i$ (review codereview3 c5 s3)
    raw = page(spans([
        ("1.", "CMSS10", BODY, 36.22, 44.7, 96.31, 104.83), ("\ufffd", "CMEX10", BODY, 50.16, 61.67, 95.97, 96.65),
        ("n", "CMSSI8", SCRIPT, 61.68, 66.05, 93.58, 99.81), ("i", "CMSSI8", SCRIPT, 61.68, 63.7, 101.83, 108.06),
        ("=1", "CMSS8", SCRIPT, 64.49, 75.3, 101.83, 108.06), ("i", "CMSSI10", BODY, 77.62, 80.22, 96.31, 104.83),
        ("=", "CMSS10", BODY, 84.32, 92.8, 96.31, 104.83), ("n", "CMSSI8", SCRIPT, 97.03, 101.4, 93.23, 99.46),
        ("(", "CMSS8", SCRIPT, 101.54, 104.83, 93.23, 99.46), ("n", "CMSSI8", SCRIPT, 104.83, 109.2, 93.23, 99.46),
        ("+1)", "CMSS8", SCRIPT, 109.33, 123.44, 93.23, 99.46), ("2", "CMSS8", SCRIPT, 108.12, 112.36, 102.37, 108.6),
        ("2.", "CMSS10", BODY, 36.22, 44.7, 114.92, 123.44), ("\ufffd", "CMEX10", BODY, 50.16, 56.81, 113.97, 114.66),
        ("1", "CMSS8", SCRIPT, 57.44, 61.67, 111.58, 117.81), ("0", "CMSS8", SCRIPT, 55.32, 59.55, 121.05, 127.28),
        ("x", "CMSSI10", BODY, 63.99, 69.02, 114.92, 123.44), ("2", "CMSS8", SCRIPT, 70.02, 74.25, 113.26, 119.49),
        ("dx", "CMSSI10", BODY, 76.57, 87.23, 114.92, 123.44), ("=", "CMSS10", BODY, 91.27, 99.74, 114.92, 123.44),
        ("1", "CMSS8", SCRIPT, 103.98, 108.21, 112.92, 119.15), ("3", "CMSS8", SCRIPT, 103.98, 108.21, 120.98, 127.21),
        ("▶", "MSAM10", BODY, 36.22, 44.7, 140.36, 151.27), ("n", "CMSSI8", SCRIPT, 55.79, 60.16, 132.65, 138.88),
        ("\ufffd", "CMEX10", BODY, 50.17, 65.92, 141.47, 142.16), ("i", "CMSSI8", SCRIPT, 51.23, 53.25, 159.57, 165.8),
        ("=1", "CMSS8", SCRIPT, 54.04, 64.85, 159.57, 165.8), ("λ", "CMMI10", BODY, 67.74, 74.1, 143.99, 152.52),
        ("i", "CMSSI8", SCRIPT, 74.1, 76.12, 147.99, 154.22)]), [])
    raw["drawings"] = [bar(97.03, 123.45, 102.11, 0), bar(103.98, 108.21, 120.72, 1)]
    return raw


def test_a_display_sums_upper_limit_is_not_the_integral_items_above():
    # the display \sum's "n", 0.85 pt over its glyph and 3.6 pt under the \int item's line, went
    # into that item's hole: its picture reached over the display, which was left in the
    # background, its ▶ with it
    slide = classify_page(display_sum_under_an_integral(), BODY)
    assert slide["left_in_background"] == []
    pictures = sorted((e["bbox"] for e in slide["elements"] if e["kind"] == "image"), key=lambda b: b[1])
    assert len(pictures) == 3
    assert pictures[1][3] < 132.65  # the \int item's hole ends above the "n"
    assert pictures[2][0] <= 36.22 and pictures[2][1] <= 132.65  # the display, its ▶ and its "n"


def matrix_sentence(words: bool) -> RawPage:
    # For $A = \begin{pmatrix} 2 & 1 \\ 1 & 2 \end{pmatrix}$, the vector $v = (1,1)^\top$ gives $Av = 3v$.
    lead: list[Word] = [("For", "CMSS10", BODY, 28.35, 43.13, 118.44, 126.96)] if words else []
    tail: list[Word] = [(",", "CMSS10", BODY, 105.52, 108.54, 118.44, 126.96), ("the", "CMSS10", BODY, 112.18, 126.59, 118.44, 126.96),
                        ("vector", "CMSS10", BODY, 130.23, 157.75, 118.44, 126.96), ("v", "CMSSI10", BODY, 161.43, 166.46, 118.44, 126.96),
                        ("= (1", "CMSS10", BODY, 170.67, 191.87, 118.44, 126.96), (",", "CMMI10", BODY, 191.88, 194.91, 118.44, 126.96),
                        (" 1)", "CMSS10", BODY, 194.91, 206.42, 118.44, 126.96), ("⊤", "CMSY8", SCRIPT, 206.43, 213.01, 116.67, 123.01),
                        ("gives", "CMSS10", BODY, 217.15, 239.25, 118.44, 126.96), ("Av", "CMSSI10", BODY, 242.91, 255.2, 118.44, 126.96),
                        ("= 3", "CMSS10", BODY, 259.42, 276.39, 118.44, 126.96), ("v", "CMSSI10", BODY, 276.39, 281.42, 118.44, 126.96),
                        (".", "CMSS10", BODY, 282.61, 285.63, 118.44, 126.96)] if words else []
    return page(spans(lead + [
        ("A", "CMSSI10", BODY, 46.77, 54.04, 118.44, 126.96), (" =", "CMSS10", BODY, 54.04, 65.55, 118.44, 126.96),
        ("\ufffd", "CMEX10", BODY, 68.59, 76.62, 110.9, 111.58), ("2", "CMSS10", BODY, 76.62, 82.07, 111.65, 120.17),
        ("1", "CMSS10", BODY, 92.03, 97.49, 111.65, 120.17), ("1", "CMSS10", BODY, 76.62, 82.07, 125.2, 133.72),
        ("2", "CMSS10", BODY, 92.03, 97.49, 125.2, 133.72), ("\ufffd", "CMEX10", BODY, 97.49, 105.52, 110.9, 111.58)] + tail), [])


def matrix_mid_sentence() -> RawPage:
    # The rotation by a right angle is the matrix $B = \begin{pmatrix} 0 & 1 \\ -1 & 0 \end{pmatrix}$
    # and it has no real eigenvalues.
    row = [("The", 28.35, 46.24), ("rotation", 49.87, 85.84), ("by", 89.48, 99.83), ("a", 103.47, 108.7),
           ("right", 112.34, 133.67), ("angle", 137.32, 161.08), ("is", 164.71, 171.48), ("the", 175.12, 189.53),
           ("matrix", 193.17, 222.35)]
    return page(spans([(t, "CMSS10", BODY, x0, x1, 114.16, 122.69) for t, x0, x1 in row] + [
        ("B", "CMSSI10", BODY, 226.16, 233.43, 114.16, 122.69), ("=", "CMSS10", BODY, 237.37, 245.85, 114.16, 122.69),
        ("\ufffd", "CMEX10", BODY, 248.89, 256.92, 106.62, 107.31), ("0", "CMSS10", BODY, 261.16, 266.61, 107.37, 115.9),
        ("1", "CMSS10", BODY, 280.82, 286.27, 107.37, 115.9), ("−", "CMSY10", BODY, 256.92, 265.39, 120.78, 129.44),
        ("1", "CMSS10", BODY, 265.4, 270.86, 120.92, 129.44), ("0", "CMSS10", BODY, 280.82, 286.27, 120.92, 129.44),
        ("\ufffd", "CMEX10", BODY, 286.27, 294.3, 106.62, 107.3), ("and", "CMSS10", BODY, 297.94, 314.44, 114.16, 122.69),
        ("it", "CMSS10", BODY, 318.07, 324.6, 114.16, 122.69), ("has", "CMSS10", BODY, 28.35, 43.39, 133.56, 142.08),
        ("no", "CMSS10", BODY, 47.02, 58.11, 133.56, 142.08), ("real", "CMSS10", BODY, 61.75, 78.15, 133.56, 142.08),
        ("eigenvalues.", "CMSS10", BODY, 81.78, 135.68, 133.56, 142.08)]), [])


def matrix_display() -> RawPage:
    # We define the matrix below. / \[ M = \begin{pmatrix} a & b \\ c & d \end{pmatrix}
    # \quad\text{for all real numbers } a, b \] / And then continue. (review codereview3 c4 s1)
    return page(spans([
        ("We", "CMSS10", BODY, 28.35, 43.18, 97.1, 105.62), ("define", "CMSS10", BODY, 46.83, 73.62, 97.1, 105.62),
        ("the", "CMSS10", BODY, 77.25, 91.66, 97.1, 105.62), ("matrix", "CMSS10", BODY, 95.3, 124.48, 97.1, 105.62),
        ("below.", "CMSS10", BODY, 128.12, 157.12, 97.1, 105.62),
        ("M", "CMSSI10", BODY, 89.12, 98.67, 125.33, 133.86), ("=", "CMSS10", BODY, 102.58, 111.06, 125.33, 133.86),
        ("�", "CMEX10", BODY, 114.09, 122.12, 117.79, 118.48), ("a", "CMSSI10", BODY, 122.33, 127.57, 118.54, 127.06),
        ("b", "CMSSI10", BODY, 138.19, 143.82, 118.54, 127.06), ("c", "CMSSI10", BODY, 122.12, 126.97, 132.09, 140.61),
        ("d", "CMSSI10", BODY, 137.85, 143.47, 132.09, 140.61), ("�", "CMEX10", BODY, 144.52, 152.55, 117.79, 118.48),
        ("for", "CMSS10", BODY, 165.27, 177.47, 125.33, 133.86), ("all", "CMSS10", BODY, 181.1, 191.53, 125.33, 133.86),
        ("real", "CMSS10", BODY, 195.18, 211.57, 125.33, 133.86), ("numbers", "CMSS10", BODY, 215.2, 253.8, 125.33, 133.86),
        ("a", "CMSSI10", BODY, 257.55, 262.78, 125.33, 133.86), (",", "CMMI10", BODY, 262.9, 265.92, 125.33, 133.86),
        (" b", "CMSSI10", BODY, 265.92, 273.37, 125.33, 133.86),
        ("And", "CMSS10", BODY, 28.35, 46.87, 155.68, 164.21), ("then", "CMSS10", BODY, 50.5, 70.54, 155.68, 164.21),
        ("continue.", "CMSS10", BODY, 74.19, 115.77, 155.68, 164.21)]), [])


def test_a_display_matrix_with_text_words_stays_a_display():
    # the \text words after a display's matrix are no sentence it is in: "M = (M)" stays the
    # display's picture where TeX set it, its words text beside it (were one centred box, the
    # matrix a hole in it)
    slide = classify_page(matrix_display(), BODY)
    assert [" ".join(words(p).split()) for p in paragraphs(slide)] == [
        "We define the matrix below.", "for all real numbers a, b", "And then continue."]
    assert not any("hole" in r for p in paragraphs(slide) for r in p["runs"])
    pictures = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["role"] for e in pictures] == ["math"]
    assert 87 <= pictures[0]["bbox"][0] and pictures[0]["bbox"][2] <= 160  # "M =" and the matrix
    assert slide["left_in_background"] == []


def matrix_row(name: str, entries: str, y: float, x0: float, x: float) -> list[Word]:
    """`name = (entries)` as pdflatex sets it on the baseline `y`, the name from `x0`, its `=` ending at `x`: the
    delimiters hang 15.4 pt above it, the rows 6.8 pt over and under it."""
    a, b, c, d = entries
    return [(name, "CMSSI10", BODY, x0, x0 + 7.27, y - 8.53, y), ("=", "CMSS10", BODY, x - 8.48, x, y - 8.53, y),
            ("\ufffd", "CMEX10", BODY, x + 3.04, x + 11.07, y - 16.07, y - 15.39),
            (a, "CMSS10", BODY, x + 11.07, x + 16.52, y - 15.32, y - 6.8), (b, "CMSS10", BODY, x + 26.48, x + 31.94, y - 15.32, y - 6.8),
            (c, "CMSS10", BODY, x + 11.07, x + 16.52, y - 1.77, y + 6.75), (d, "CMSS10", BODY, x + 26.48, x + 31.94, y - 1.77, y + 6.75),
            ("\ufffd", "CMEX10", BODY, x + 31.94, x + 39.97, y - 16.07, y - 15.39)]


def matrix_items() -> RawPage:
    # \item $B = \begin{pmatrix} 1 & 0 \\ 0 & 1 \end{pmatrix}$ is the identity / \item $C = ...$
    # swaps the axes / \item $D = ...$ doubles lengths (review codereview4 m2 s1)
    out: list[Word] = []
    for (name, entries, said), y in zip((("B", "1001", "is the identity"), ("C", "0110", "swaps the axes"),
                                         ("D", "2002", "doubles lengths")), (102.7, 133.78, 164.86)):
        out += [("▶", "MSAM10", BODY, 36.22, 44.7, y - 12.16, y - 1.25)] + matrix_row(name, entries, y, 50.16, 69.85)
        x = 113.46
        for w in said.split():
            out.append((w, "CMSS10", BODY, x, x + 5.0 * len(w), y - 8.53, y))
            x += 5.0 * len(w) + 3.64
    return page(spans(out), [])


def matrix_paragraph() -> RawPage:
    # $A = \begin{pmatrix} 1 & 2 \\ 2 & 1 \end{pmatrix}$ is symmetric and has two real
    # eigenvalues. / \bigskip / Some unrelated words follow here. (review codereview4 m2 s2)
    row = [("is", 90.73, 97.51), ("symmetric", 101.14, 147.62), ("and", 151.26, 167.75), ("has", 171.38, 186.43),
           ("two", 190.06, 206.3), ("real", 209.94, 226.33), ("eigenvalues.", 229.98, 283.88)]
    after = [("Some", 28.35, 53.36), ("unrelated", 56.99, 99.06), ("words", 102.7, 128.52), ("follow", 132.16, 158.74),
             ("here.", 162.38, 184.43)]
    return page(spans(matrix_row("A", "1221", 118.75, 28.35, 47.13)
                      + [(t, "CMSS10", BODY, x0, x1, 110.23, 118.75) for t, x0, x1 in row]
                      + [(t, "CMSS10", BODY, x0, x1, 141.58, 150.1) for t, x0, x1 in after]), [])


def test_an_item_opening_on_an_inline_matrix_is_one_item_with_its_hole():
    # an item's row 31 pt (2.85 em) from its siblings, as far as the matrix pushes them: no flush
    # line within 2.2 em, the item split into "B =" with the bullet, the matrix and a bulletless
    # "is the identity", and the three matrices were one picture over all three items
    slide = classify_page(matrix_items(), BODY)
    items = paragraphs(slide)
    assert [" ".join(words(p).split()) for p in items] == ["is the identity", "swaps the axes", "doubles lengths"]
    assert all(p["bullet"] is not None for p in items)
    assert all(any(r.get("hole") for r in p["runs"]) for p in items)
    holes = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["role"] for e in holes] == ["math"] * 3
    assert all(e["bbox"][3] - e["bbox"][1] <= 30 for e in holes)  # (one item's row each)
    assert slide["left_in_background"] == []


def test_a_paragraph_opening_on_an_inline_matrix_keeps_its_words():
    # its next line 31 pt below, after a \bigskip, flush with it at the margin: the paragraph's
    # flow (was "A = (M)" a picture and the words a box beside it)
    slide = classify_page(matrix_paragraph(), BODY)
    said = [" ".join(words(p).split()) for p in paragraphs(slide)]
    assert said == ["is symmetric and has two real eigenvalues.", "Some unrelated words follow here."]
    assert any(r.get("hole") for r in paragraphs(slide)[0]["runs"])
    holes = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["role"] for e in holes] == ["math"]
    assert 26 <= holes[0]["bbox"][0] and holes[0]["bbox"][2] <= 89  # "A =" and the matrix
    assert slide["left_in_background"] == []


def test_a_sentence_opening_on_an_inline_matrix_keeps_its_words():
    slide = classify_page(matrix_sentence(True), BODY)
    # (was one display picture of the whole sentence)
    assert [" ".join(words(p).split()) for p in paragraphs(slide)] == ["For , the vector v = (1, 1)⊤ gives Av = 3v."]
    holes = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [e["role"] for e in holes] == ["math"]
    assert 45 <= holes[0]["bbox"][0] and holes[0]["bbox"][2] <= 107  # "A =" and the matrix, no "For"
    assert slide["left_in_background"] == []


def test_an_inline_matrix_mid_sentence_is_a_hole_in_one_line():
    slide = classify_page(matrix_mid_sentence(), BODY)
    said = [" ".join(words(p).split()) for p in paragraphs(slide)]
    # (were three boxes: the row before the matrix, "and it", the next line)
    assert said[0] == "The rotation by a right angle is the matrix and it"
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["math"]


def test_a_matrix_after_a_lead_with_no_words_is_still_a_display():
    # the guard: "A = (2 1; 1 2)" set alone, a display's lead and its matrix: one picture
    slide = classify_page(matrix_sentence(False), BODY)
    assert paragraphs(slide) == []
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["math"]


def picture_items(marker: str) -> RawPage:
    # \item \includegraphics[height=1.1em]{logo.png} Launch the new ... / \item ... Watch the
    # memory ... / \item Results look ...: beamer's ▶ (its baseline 1.24 pt above the words'), or
    # Madrid's balls (the items set 17.4 pt further left), or neither (an icon legend's column)
    shift = -17.44 if marker == "ball" else 0.0
    rise = 1.05 if marker == "ball" else 0.0
    triangles: list[Word] = [("▶", "MSAM10", BODY, 36.22, 44.7, top, top + BODY) for top in (102.8, 120.9, 137.44)]
    words = spans((triangles if marker == "glyph" else []) + [
        (text, "CMSS10", BODY, x0 + shift, x1 + shift, base - 8.53 + rise, base + rise)
        for text, x0, x1, base in [("Launch", 83.8, 116.67, 114.95), ("the", 120.3, 134.71, 114.95),
                                   ("new", 138.35, 156.28, 114.95), ("Watch", 83.8, 113.44, 133.06),
                                   ("the", 117.08, 131.49, 133.06), ("memory", 135.13, 171.19, 133.06),
                                   ("Results", 50.17, 82.57, 148.35), ("look", 86.2, 105.5, 148.35)]])
    pictures: list[RawImage] = [{"id": f"p0i{k}", "bbox": [50.17 + shift, top + rise, 80.16 + shift, top + 12.0 + rise],
                                 "px": [400, 160]} for k, top in enumerate([102.95, 121.06])]
    balls: list[RawImage] = [{"id": f"p0i{k + 2}", "bbox": [22.0, y, 28.0, y + 6.0], "px": [6, 6]}
                             for k, y in enumerate([110.0, 128.0, 145.0])] if marker == "ball" else []
    return page(words, pictures + balls)


@pytest.mark.parametrize("marker, kind", [("glyph", "glyph"), ("ball", "image")])
def test_an_item_opening_on_a_picture_keeps_its_bullet_and_holds_the_picture(marker: str, kind: str):
    slide = classify_page(picture_items(marker), BODY)
    items = paragraphs(slide)
    # (were "▶ | ▶ | Results look" and a bulletless box of the words, the balls in the background)
    assert [words(p) for p in items] == ["Launch the new", "Watch the memory", "Results look"]
    assert [b["kind"] for p in items if (b := p["bullet"]) is not None] == [kind] * 3
    pictures = [e for e in slide["elements"] if e["kind"] == "image"]
    assert [(e["role"], e.get("image")) for e in pictures] == [("math", "p0i0"), ("math", "p0i1")]
    assert all(e["bbox"][0] >= 32 for e in pictures)  # after the bullet, not over it
    assert slide["left_in_background"] == []


def test_pictures_opening_lines_with_no_marker_are_no_holes():
    # the guard: an icon legend's column of pictures, nothing before them - no hole, no bullet
    slide = classify_page(picture_items("none"), BODY)
    assert [e for e in slide["elements"] if e["kind"] == "image" and e["role"] == "math"] == []
    assert all(p["bullet"] is None for p in paragraphs(slide))


def icon_only_items(marker: str) -> RawPage:
    # \item First item with / \item \faStar / \item \faWind / \item Last item with, then an
    # enumerate's \item \faCheck: Madrid's balls ("ball", the "3" on a 10 pt ball), the plain
    # theme's ▶ and "3." ("glyph"), or nothing before the icons ("none")
    x = 50.16 if marker == "glyph" else 32.73
    lead: list[list[Word]] = [[("▶", "MSAM10", BODY, 36.22, 44.7, y - 10.91, y)] if marker == "glyph" else []
                              for y in (88.77, 104.06, 120.6, 137.14)]
    number: list[Word] = {"glyph": [("3.", "CMSS10", BODY, 36.22, 44.7, 182.46, 190.99)],
                          "ball": [("3", "CMSS8", 5.98, 20.84, 24.01, 185.68, 190.35)]}.get(marker, [])
    words = spans(lead[0] + [("First", "CMSS10", BODY, x, x + 20.65, 80.24, 88.77),
                             ("item", "CMSS10", BODY, x + 24.28, x + 44.32, 80.24, 88.77),
                             ("with", "CMSS10", BODY, x + 47.96, x + 67.58, 80.24, 88.77)] +
                  lead[1] + [("⋆", ICON, BODY, x, x + 12.27, 95.77, 105.31)] +
                  lead[2] + [("�", ICON, BODY, x, x + 11.21, 112.3, 121.85)] +
                  lead[3] + [("Last", "CMSS10", BODY, x, x + 19.26, 129.86, 138.38),
                             ("item", "CMSS10", BODY, x + 22.89, x + 42.93, 129.86, 138.38),
                             ("with", "CMSS10", BODY, x + 46.58, x + 66.19, 129.86, 138.38)] +
                  number + [("✓", ICON, BODY, x, x + 10.91, 181.44, 190.99)])
    balls: list[RawImage] = [{"id": f"p0i{k}", "bbox": [22.0, y, 28.0, y + 6.0], "px": [6, 6]}
                             for k, y in enumerate([84.0, 101.0, 117.0, 134.0])] + \
        [{"id": "p0i4", "bbox": [17.0, 184.0, 27.0, 194.0], "px": [10, 10]}] if marker == "ball" else []
    return page(words, balls)


@pytest.mark.parametrize("marker", ["ball", "glyph"])
def test_an_item_of_an_icon_alone_keeps_its_bullet_and_the_icon_as_a_hole(marker: str):
    # (the icon alone, or after its ▶ or number, was a figure by its characters, under
    # PICTURE_MIN_PT and so left in the background: the item and its bullet were lost; the plain
    # enumerate's "3." outnumbered its ✓, which was left in the background "unsure")
    slide = classify_page(icon_only_items(marker), BODY)
    items = paragraphs(slide)
    assert [words(p) for p in items] == ["First item with", "", "", "Last item with", ""]
    assert all(p["bullet"] is not None for p in items[:4])
    holes = [e for e in slide["elements"] if e["kind"] == "image" and e["role"] == "math"]
    assert len(holes) == 3  # the star, the wind, the check
    assert slide["left_in_background"] == []


def test_icons_on_lines_of_their_own_with_no_bullet_are_no_items():
    # the guard: nothing before the icons, no item - they are no holes of a paragraph
    slide = classify_page(icon_only_items("none"), BODY)
    assert "" not in [words(p) for p in paragraphs(slide)]
    assert [e for e in slide["elements"] if e["kind"] == "image" and e["role"] == "math"] == []


BIG = 14.35
BRANDS = "FontAwesome5Brands-Regular"


def test_a_free_row_of_icons_is_no_item():
    # review 6: under a list ending on `\item \faCheck\ \faTimes`, a row `\faArrowRight\ \faArrowRight\
    # \faArrowRight`; over a paragraph, a centred `{\Large \faGithub\quad \faTwitter\quad ...}` row.
    # detect_bullet took each row's first icon for an icon bullet: a bulleted box holding the rest
    # as a hole. They stay what they were: figures, no item
    raw = page(spans([
        ("�", BRANDS, BIG, 132.78, 146.68, 99.4, 113.74), ("�", BRANDS, BIG, 160.71, 175.06, 99.4, 113.74),
        ("�", BRANDS, BIG, 189.11, 201.66, 99.4, 113.74), ("�", ICON, BIG, 215.71, 230.05, 101.2, 113.74),
        ("Some", "CMSS10", BODY, 28.35, 53.36, 127.73, 136.26), ("words", "CMSS10", BODY, 56.99, 82.83, 127.73, 136.26),
        ("under", "CMSS10", BODY, 86.46, 111.91, 127.73, 136.26), ("the", "CMSS10", BODY, 115.54, 129.95, 127.73, 136.26),
        ("row.", "CMSS10", BODY, 133.6, 152.12, 127.73, 136.26),
        ("▶", "MSAM10", BODY, 36.22, 44.7, 140.0, 150.91), ("Words", "CMSS10", BODY, 50.16, 78.83, 142.45, 150.97),
        ("after", "CMSS10", BODY, 82.48, 103.54, 142.45, 150.97), ("it", "CMSS10", BODY, 107.18, 113.71, 142.45, 150.97),
        ("▶", "MSAM10", BODY, 36.22, 44.7, 156.54, 167.45), ("✓", ICON, BODY, 50.16, 61.07, 158.0, 167.53),
        ("�", ICON, BODY, 64.71, 72.34, 158.0, 167.53),
        ("�", ICON, BODY, 28.35, 37.94, 185.44, 194.98), ("�", ICON, BODY, 41.52, 51.11, 185.44, 194.98),
        ("�", ICON, BODY, 54.71, 64.3, 185.44, 194.98)]), [])
    slide = classify_page(raw, BODY)
    assert sorted(words(p) for p in paragraphs(slide)) == ["", "Some words under the row.", "Words after it"]
    assert [words(p) for p in paragraphs(slide) if p["bullet"] is not None] == ["Words after it", ""]
    holes = [e for e in slide["elements"] if e["kind"] == "image" and e["role"] == "math"]
    assert [round(e["bbox"][0]) for e in holes] == [49]  # the ✓ and its neighbour: one hole of the item
