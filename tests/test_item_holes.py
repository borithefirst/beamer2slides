"""Items whose words open on something other than a word, on pages taken from pdflatex PDFs (the
geometry of review reproducers, trimmed to what matters):

- an item opening on an inline icon in a ball theme (Madrid, `\\item \\faWind\\ Air jet`): the
  icon was taken for the item's bullet, its ball left in the background beside an item that had
  none (`detect_bullet`); the ball is the bullet, the icon a hole in the item's words;
- an item that is all formula with a text-style big operator (`\\item $\\operatorname{tr} A =
  \\sum \\lambda_i$`, enumerate's "1. tr(A) = ∑ⁿᵢ₌₁ λᵢ"): Slides' runs cannot carry the ∑, so
  the item went into a display picture with its bullet, two numbered items with their numbers
  into one (`math_kind`); the formula is one hole after the bullet. The scripts stacked on the
  ∑, "n" over "i", had read as the word "ni" (`prose_share`).

And a sentence opening on, or running through, an inline matrix (`For $A = \\begin{pmatrix} 2
& 1 \\\\ 1 & 2 \\end{pmatrix}$, the vector ...`): line building cut its row at the matrix, whose
delimiters hang from origins 1.4 em above it and whose rows stand over and under it; "For A ="
went complex, the sentence into a display picture with it, or the sentence into three boxes
(`join_inline_matrices`). The matrix is a hole in the sentence."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawImage, RawPage, RawSpan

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


def icon_items(balls: bool) -> RawPage:
    # \item \faWeightHanging\ Payload step ... / \item \faWind\ Air jet ... / \item \faHandPaper\ Human push
    words = spans([("\ufffd", ICON, BODY, 32.73, 43.91, 106.55, 116.63), ("Payload", "CMSS10", BODY, 47.27, 82.8, 108.1, 116.63),
                   ("step", "CMSS10", BODY, 86.45, 105.04, 108.1, 116.63),
                   ("\ufffd", ICON, BODY, 32.73, 43.93, 123.09, 133.17), ("Air", "CMSS10", BODY, 47.27, 60.85, 124.64, 133.17),
                   ("jet", "CMSS10", BODY, 64.49, 76.17, 124.64, 133.17),
                   ("\ufffd", ICON, BODY, 32.73, 42.37, 139.63, 149.7), ("Human", "CMSS10", BODY, 45.91, 78.79, 141.18, 149.7),
                   ("push", "CMSS10", BODY, 82.42, 103.49, 141.18, 149.7)])
    images: list[RawImage] = [{"id": f"p0i{k}", "bbox": [22.0, y, 28.0, y + 6.0], "px": [6, 6]}
                              for k, y in enumerate([111.0, 127.0, 144.0])] if balls else []
    return page(words, images)


def test_an_item_opening_on_an_icon_keeps_its_ball_as_its_bullet():
    slide = classify_page(icon_items(True), BODY)
    items = [p for p in paragraphs(slide) if p["bullet"] is not None]
    assert [words(p) for p in items] == ["Payload step", "Air jet", "Human push"]
    assert [b["kind"] for p in items if (b := p["bullet"]) is not None] == ["image"] * 3  # was icon, ball left behind
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["math"] * 3  # the icons: holes
    assert slide["left_in_background"] == []


def test_an_icon_label_with_no_ball_is_still_the_bullet():
    # the guard: \item[\faCheck] in a theme without balls, the icon is the item's label
    slide = classify_page(icon_items(False), BODY)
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
