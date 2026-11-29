"""A math-extension glyph's row links (`build_lines`, `join_hanging`), on pdflatex pages (beamer,
11 pt, the geometry extract reads from the reproducers).

\\binom's CMEX parentheses hang from their origin, so they report a baseline of 121.64, the top
of their ink, on a line standing on 130.48. The \\frac's denominator b on the line above stands
on 120.69, its box 1.4 pt into the parenthesis': the two rows were one, and lines 1 and 2 became
one garbled line, 'TheThe ratiobinomiala⁄b is ... are.', one formula picture over words of both
(hunt emit-1). Refusing every link of such a glyph its ink did not allow cut lines instead: a
\\Bigl\\lVert's bottom piece, 0.77 em under the words' centre, is what holds its line's two
halves on one row (codereview6: "and the norm" a box of its own, the rest of the line in a
display picture)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
SCRIPT = 7.97
Word = tuple[str, str, float, float, float, float, float, float]
"""(text, font, size, x0, top, x1, bottom, baseline), as extract reads the PDF."""

FRAC_BINOM_SUM: list[Word] = [
    ("The", "CMSS10", BODY, 28.35, 108.4, 46.24, 119.31, 116.93),
    ("ratio", "CMSS10", BODY, 49.87, 108.4, 70.82, 119.31, 116.93),
    ("a", "CMSSI8", SCRIPT, 75.94, 106.41, 80.0, 114.38, 112.63),
    ("b", "CMSSI8", SCRIPT, 75.69, 114.46, 80.06, 122.43, 120.69),
    ("is", "CMSS10", BODY, 85.15, 108.4, 91.92, 119.31, 116.93),
    ("always", "CMSS10", BODY, 95.56, 108.4, 124.68, 119.31, 116.93),
    ("positive", "CMSS10", BODY, 128.32, 108.4, 162.89, 119.31, 116.93),
    ("when", "CMSS10", BODY, 166.52, 108.4, 190.07, 119.31, 116.93),
    ("both", "CMSS10", BODY, 193.72, 108.4, 214.66, 119.31, 116.93),
    ("are.", "CMSS10", BODY, 218.31, 108.4, 234.82, 119.31, 116.93),
    ("The", "CMSS10", BODY, 28.35, 121.95, 46.24, 132.86, 130.48),
    ("binomial", "CMSS10", BODY, 49.87, 121.95, 88.27, 132.86, 130.48),
    ("�", "CMEX10", BODY, 91.98, 120.96, 96.98, 131.87, 121.64),
    ("n", "CMSSI8", SCRIPT, 97.13, 119.41, 101.5, 127.38, 125.64),
    ("k", "CMSSI8", SCRIPT, 96.98, 128.01, 101.12, 135.98, 134.24),
    ("�", "CMEX10", BODY, 101.78, 120.96, 106.78, 131.87, 121.64),
    ("counts", "CMSS10", BODY, 110.42, 121.95, 140.09, 132.86, 130.48),
    ("the", "CMSS10", BODY, 143.72, 121.95, 158.13, 132.86, 130.48),
    ("subsets.", "CMSS10", BODY, 161.78, 121.95, 197.37, 132.86, 130.48),
    ("The", "CMSS10", BODY, 28.35, 135.5, 46.24, 146.41, 144.03),
    ("sum", "CMSS10", BODY, 49.87, 135.5, 68.34, 146.41, 144.03),
    ("�", "CMEX10", BODY, 72.01, 135.16, 83.52, 146.07, 135.85),
    ("i", "CMSSI8", SCRIPT, 83.53, 141.02, 85.54, 148.99, 147.25),
    ("x", "CMSSI10", BODY, 88.65, 135.5, 93.68, 146.41, 144.03),
    ("i", "CMSSI8", SCRIPT, 93.68, 139.5, 95.7, 147.47, 145.73),
    ("adds", "CMSS10", BODY, 100.62, 135.5, 121.3, 146.41, 144.03),
    ("the", "CMSS10", BODY, 124.93, 135.5, 139.34, 146.41, 144.03),
    ("terms.", "CMSS10", BODY, 142.98, 135.5, 171.35, 146.41, 144.03),
]
"""The ratio $\\frac{a}{b}$ is ... / The binomial $\\binom{n}{k}$ ... / The sum $\\sum_i x_i$ ..."""

NORM_AND_MEAN: list[Word] = [
    ("and", "CMSS10", BODY, 28.35, 118.35, 44.84, 129.26, 126.87),
    ("the", "CMSS10", BODY, 48.47, 118.35, 62.88, 129.26, 126.87),
    ("norm", "CMSS10", BODY, 66.53, 118.35, 89.69, 129.26, 126.87),
    ("�", "CMEX10", BODY, 93.38, 113.65, 99.43, 124.55, 114.33),
    ("�", "CMEX10", BODY, 93.38, 120.19, 99.43, 131.1, 120.87),
    ("�", "CMEX10", BODY, 93.38, 126.74, 99.43, 137.65, 127.42),
    ("x", "CMSSI10", BODY, 99.44, 118.35, 104.47, 129.26, 126.87),
    ("�", "CMEX10", BODY, 105.47, 113.65, 111.52, 124.55, 114.33),
    ("�", "CMEX10", BODY, 105.47, 120.19, 111.52, 131.1, 120.87),
    ("�", "CMEX10", BODY, 105.47, 126.74, 111.52, 137.65, 127.42),
    ("2", "CMSS8", SCRIPT, 111.53, 128.23, 115.76, 136.2, 134.46),
    ("with", "CMSS10", BODY, 119.9, 118.35, 139.51, 129.26, 126.87),
    ("�", "CMEX10", BODY, 143.17, 110.81, 151.2, 121.72, 111.49),
    ("1", "CMSS8", SCRIPT, 152.53, 116.35, 156.76, 124.32, 122.58),
    ("n", "CMSSI8", SCRIPT, 152.4, 124.41, 156.76, 132.38, 130.63),
    ("�", "CMEX10", BODY, 158.1, 110.81, 166.13, 121.72, 111.49),
    ("goes", "CMSS10", BODY, 169.76, 118.35, 190.0, 129.26, 126.87),
    ("last.", "CMSS10", BODY, 193.63, 118.35, 212.6, 129.26, 126.87),
]
"""and the norm $\\Bigl\\lVert x \\Bigr\\rVert_2$ with $\\biggl(\\frac{1}{n}\\biggr)$ goes last.
(each \\lVert three stacked CMEX pieces)"""

NORM_ONLY: list[Word] = [
    ("and", "CMSS10", BODY, 28.35, 117.5, 44.84, 128.41, 126.02),
    ("the", "CMSS10", BODY, 48.47, 117.5, 62.88, 128.41, 126.02),
    ("norm", "CMSS10", BODY, 66.53, 117.5, 89.69, 128.41, 126.02),
    ("�", "CMEX10", BODY, 93.38, 112.8, 99.43, 123.7, 113.48),
    ("�", "CMEX10", BODY, 93.38, 119.34, 99.43, 130.25, 120.02),
    ("�", "CMEX10", BODY, 93.38, 125.89, 99.43, 136.8, 126.57),
    ("x", "CMSSI10", BODY, 99.44, 117.5, 104.47, 128.41, 126.02),
    ("�", "CMEX10", BODY, 105.47, 112.8, 111.52, 123.7, 113.48),
    ("�", "CMEX10", BODY, 105.47, 119.34, 111.52, 130.25, 120.02),
    ("�", "CMEX10", BODY, 105.47, 125.89, 111.52, 136.8, 126.57),
    ("2", "CMSS8", SCRIPT, 111.53, 127.38, 115.76, 135.35, 133.61),
    ("with", "CMSS10", BODY, 119.9, 117.5, 139.51, 128.41, 126.02),
    ("a", "CMSS10", BODY, 143.14, 117.5, 148.38, 128.41, 126.02),
    ("mean", "CMSS10", BODY, 152.02, 117.5, 176.4, 128.41, 126.02),
    ("goes", "CMSS10", BODY, 180.03, 117.5, 200.26, 128.41, 126.02),
    ("last.", "CMSS10", BODY, 203.9, 117.5, 222.87, 128.41, 126.02),
]
"""and the norm $\\Bigl\\lVert x \\Bigr\\rVert_2$ with a mean goes last."""

PRODUCT_OVER_MEAN: list[Word] = [
    ("We", "CMSS10", BODY, 28.35, 108.37, 43.18, 119.28, 116.9),
    ("take", "CMSS10", BODY, 46.83, 108.37, 65.86, 119.28, 116.9),
    ("the", "CMSS10", BODY, 69.5, 108.37, 83.91, 119.28, 116.9),
    ("product", "CMSS10", BODY, 87.55, 108.37, 122.39, 119.28, 116.9),
    ("�", "CMEX10", BODY, 126.1, 108.03, 136.4, 118.94, 108.71),
    ("k", "CMSSI8", SCRIPT, 136.41, 113.89, 140.54, 121.86, 120.12),
    ("b", "CMSSI10", BODY, 143.52, 108.37, 149.15, 119.28, 116.9),
    ("k", "CMSSI8", SCRIPT, 149.16, 112.45, 153.29, 120.42, 118.67),
    ("over", "CMSS10", BODY, 158.09, 108.37, 177.13, 119.28, 116.9),
    ("the", "CMSS10", BODY, 180.77, 108.37, 195.18, 119.28, 116.9),
    ("set,", "CMSS10", BODY, 198.82, 108.37, 214.8, 119.28, 116.9),
    ("and", "CMSS10", BODY, 28.35, 128.41, 44.84, 139.32, 136.94),
    ("the", "CMSS10", BODY, 48.47, 128.41, 62.88, 139.32, 136.94),
    ("mean", "CMSS10", BODY, 66.53, 128.41, 90.9, 139.32, 136.94),
    ("�", "CMEX10", BODY, 94.59, 120.87, 102.62, 131.78, 121.56),
    ("1", "CMSS8", SCRIPT, 103.95, 126.41, 108.18, 134.38, 132.64),
    ("n", "CMSSI8", SCRIPT, 103.82, 134.47, 108.18, 142.44, 140.7),
    ("�", "CMEX10", BODY, 109.52, 120.87, 117.55, 131.78, 121.56),
    ("goes", "CMSS10", BODY, 121.18, 128.41, 141.42, 139.32, 136.94),
    ("last.", "CMSS10", BODY, 145.05, 128.41, 164.02, 139.32, 136.94),
]
"""We take the product $\\prod_{k} b_k$ over the set,\\\\ and the mean $\\biggl(\\frac{1}{n}\\biggr)$
goes last. (the \\biggl( reaches the k under the \\prod: 0.99 pt into its box)"""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i + 1}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, bottom], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, top, x1, bottom, base) in enumerate(words)]


def bar(x0: float, x1: float, y: float) -> RawDrawing:
    """A \\frac's bar."""
    return {"id": "p0d1", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": 0.44, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def classified(words: list[Word], drawings: list[RawDrawing]) -> ir.Slide:
    page: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": [],
                     "drawings": drawings, "links": [], "frame_label": None}
    return classify_page(page, BODY)


def paragraphs(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[ir.Element]:
    return [e for e in slide["elements"] if e["kind"] == "image"]


def test_a_binoms_parentheses_are_not_on_the_row_of_the_fraction_above():
    slide = classified(FRAC_BINOM_SUM, [bar(75.69, 80.32, 114.2)])
    assert paragraphs(slide) == ["The ratio a⁄b is always positive when both are.",
                                 "The binomial \xa0counts the subsets.", "The sum \xa0adds the terms."]  # (holes)


def test_the_binom_and_the_sum_are_still_holes_of_their_own_lines():
    # (a CMEX glyph hanging from its origin still joins its line: through its parts' rows
    # here, join_hanging_operators for the \sum)
    slide = classified(FRAC_BINOM_SUM, [bar(75.69, 80.32, 114.2)])
    sum_box, binom_box = sorted(list(e["bbox"]) for e in pictures(slide))
    assert binom_box[0] <= 91.98 and binom_box[2] >= 106.78 and binom_box[1] > 112.0  # not the \frac's
    assert sum_box[0] <= 72.01 and sum_box[2] >= 95.7 and sum_box[1] > 128.0  # not the \binom's


def test_a_stacked_norm_holds_its_line_together():
    # the \lVert's bottom pieces, centred 0.77 em under the words, are its row's link from
    # "norm" to "x" and on: one paragraph with one hole, never "and the norm" apart and the
    # rest of the line in a display picture
    cases: list[tuple[list[Word], list[RawDrawing], str | None]] = [
        (NORM_ONLY, [], "and the norm \xa0with a mean goes last."),
        (NORM_AND_MEAN, [bar(152.4, 156.9, 124.15)], None)]
    for words, drawings, said in cases:
        slide = classified(words, drawings)
        text = paragraphs(slide)
        assert len(text) == 1, text
        if said is not None:
            assert text == [said]
        assert text[0].startswith("and the norm \xa0with ") and text[0].endswith("goes last.")
        norm = [e for e in pictures(slide) if e["bbox"][0] <= 93.38 and e["bbox"][2] >= 111.52]
        assert len(norm) == 1 and norm[0].get("anchor")  # (a hole, not a display)


def test_a_big_paren_under_a_products_limit_stays_on_its_own_line():
    slide = classified(PRODUCT_OVER_MEAN, [bar(103.82, 108.32, 134.21)])
    assert paragraphs(slide) == ["We take the product \xa0over the set,", "and the mean \xa0goes last."]
    assert slide["left_in_background"] == []  # (the \biggl( \biggr) were, out of every line)
    product, mean = sorted((e for e in pictures(slide)), key=lambda e: e["bbox"][1])
    assert product["bbox"][3] < 125.0 and mean["bbox"][0] <= 94.59 and mean["bbox"][2] >= 117.55
