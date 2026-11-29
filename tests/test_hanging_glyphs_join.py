"""Math-extension glyphs that came out lines of their own go back into the line of prose they
stand in (`join_hanging_operators`, `join_hanging_delimiters`), and a big operator's limit goes
to the operator it is centred on (`limit_rank`). pdflatex pages (beamer, 11 pt), the geometry
extract reads from the reproducers (hunt fonts-5, codereview6 cmex*.tex)."""

from .test_hanging_delimiter_rows import BODY, SCRIPT, Word, bar, classified, paragraphs, pictures

SUM_NEWTX: list[Word] = [
    ("▶", "txsym", BODY, 37.12, 109.89, 44.38, 120.8, 120.8),
    ("The loss", "TeXGyreTermesX-Regular", BODY, 50.16, 113.76, 86.83, 124.67, 122.04),
    (" L(", "txsys", BODY, 86.83, 113.06, 102.68, 123.97, 122.04),
    ("𝜃", "NewTXMI", BODY, 103.26, 111.35, 108.2, 122.26, 122.04),
    (")", "txsys", BODY, 108.66, 113.06, 112.29, 123.97, 122.04),
    ("=", "txmiaX", BODY, 115.87, 113.37, 122.33, 124.28, 122.04),
    ("�", "txexs", BODY, 125.36, 113.49, 134.17, 124.4, 114.4),
    ("i", "TeXGyreTermesX-Italic", SCRIPT, 134.17, 118.35, 136.39, 126.32, 124.47),
    ("ℓ", "NewTXMI", BODY, 138.66, 111.35, 143.21, 122.26, 122.04),
    ("(", "txsys", BODY, 144.11, 113.06, 147.75, 123.97, 122.04),
    ("f", "TeXGyreTermesX-Italic", BODY, 148.18, 113.66, 151.21, 124.57, 122.04),
    ("𝜃", "NewTXMI7", SCRIPT, 151.97, 115.87, 156.08, 123.84, 123.68),
    ("(", "txsys", BODY, 157.71, 113.06, 161.34, 123.97, 122.04),
    ("x", "TeXGyreTermesX-Italic", BODY, 161.77, 113.66, 166.62, 124.57, 122.04),
    ("i", "TeXGyreTermesX-Italic", SCRIPT, 166.62, 117.55, 168.83, 125.52, 123.68),
    (")", "txsys", BODY, 169.33, 113.06, 172.97, 123.97, 122.04),
    (",", "NewTXMI", BODY, 173.51, 111.35, 176.24, 122.26, 122.04),
    (" y", "TeXGyreTermesX-Italic", BODY, 176.24, 113.66, 183.27, 124.57, 122.04),
    ("i", "TeXGyreTermesX-Italic", SCRIPT, 183.02, 117.55, 185.24, 125.52, 123.68),
    (")", "txsys", BODY, 185.73, 113.06, 189.37, 123.97, 122.04),
    (" is minimised by SGD.", "TeXGyreTermesX-Regular", BODY, 189.37, 113.76, 289.29, 124.67, 122.04),
]
"""\\item The loss $\\mathcal{L}(\\theta) = \\sum_i \\ell(f_\\theta(x_i), y_i)$ is minimised by SGD.
under newtxmath: every neighbour of the ∑ is in a math font."""

MEAN: list[Word] = [
    ("and", "CMSS10", BODY, 28.35, 118.35, 44.84, 129.26, 126.87),
    ("the", "CMSS10", BODY, 48.47, 118.35, 62.88, 129.26, 126.87),
    ("mean", "CMSS10", BODY, 66.53, 118.35, 90.9, 129.26, 126.87),
    ("�", "CMEX10", BODY, 94.59, 110.81, 102.62, 121.72, 111.49),
    ("1", "CMSS8", SCRIPT, 103.95, 116.35, 108.18, 124.32, 122.58),
    ("n", "CMSSI8", SCRIPT, 103.82, 124.41, 108.18, 132.38, 130.63),
    ("�", "CMEX10", BODY, 109.52, 110.81, 117.55, 121.72, 111.49),
    ("goes", "CMSS10", BODY, 121.18, 118.35, 141.42, 129.26, 126.87),
    ("last", "CMSS10", BODY, 145.05, 118.35, 161.0, 129.26, 126.87),
    ("in", "CMSS10", BODY, 164.64, 118.35, 172.87, 129.26, 126.87),
    ("this", "CMSS10", BODY, 176.5, 118.35, 192.84, 129.26, 126.87),
    ("line.", "CMSS10", BODY, 196.48, 118.35, 215.16, 129.26, 126.87),
]
"""and the mean $\\biggl(\\frac{1}{n}\\biggr)$ goes last in this line."""

CUBED_AND_SET: list[Word] = [
    ("Then", "CMSS10", BODY, 28.35, 137.29, 51.87, 148.2, 145.81),
    ("�", "CMEX10", BODY, 55.53, 133.02, 60.68, 143.93, 133.71),
    ("1", "CMSS8", SCRIPT, 61.88, 135.29, 66.11, 143.26, 141.52),
    ("2", "CMSS8", SCRIPT, 61.88, 143.35, 66.11, 151.32, 149.58),
    ("�", "CMEX10", BODY, 67.31, 133.02, 72.45, 143.93, 133.71),
    ("3", "CMSS8", SCRIPT, 72.46, 130.19, 76.69, 138.16, 136.42),
    ("is", "CMSS10", BODY, 80.82, 137.29, 87.6, 148.2, 145.81),
    ("one", "CMSS10", BODY, 91.23, 137.29, 107.16, 148.2, 145.81),
    ("eighth", "CMSS10", BODY, 110.8, 137.29, 138.89, 148.2, 145.81),
    ("and", "CMSS10", BODY, 142.53, 137.29, 159.02, 148.2, 145.81),
    ("�", "CMEX10", BODY, 162.73, 133.02, 170.0, 143.93, 133.71),
    ("x", "CMSSI10", BODY, 170.01, 137.29, 175.04, 148.2, 145.81),
    ("�", "CMEX10", BODY, 176.04, 133.02, 183.3, 143.93, 133.71),
    ("i", "CMSSI8", SCRIPT, 183.31, 147.17, 185.33, 155.14, 153.4),
    ("a", "CMSS10", BODY, 190.25, 137.29, 195.49, 148.2, 145.81),
    ("set.", "CMSS10", BODY, 199.12, 137.29, 215.1, 148.2, 145.81),
]
"""Then $\\Bigl[\\frac{1}{2}\\Bigr]^{3}$ is one eighth and $\\Bigl\\{x\\Bigr\\}_{i}$ a set."""

PRODUCT_OVER_NORM_AND_MEAN: list[Word] = [
    ("We", "CMSS10", BODY, 28.35, 107.31, 43.18, 118.22, 115.84),
    ("add", "CMSS10", BODY, 46.83, 107.31, 63.32, 118.22, 115.84),
    ("n", "CMSSI8", SCRIPT, 72.61, 95.97, 76.98, 103.94, 102.2),
    ("�", "CMEX10", BODY, 66.98, 104.79, 82.74, 115.7, 105.48),
    ("i", "CMSSI8", SCRIPT, 68.05, 122.89, 70.06, 130.86, 129.12),
    ("=1", "CMSS8", SCRIPT, 70.86, 122.89, 81.67, 130.86, 129.12),
    ("a", "CMSSI10", BODY, 84.56, 107.31, 89.8, 118.22, 115.84),
    ("i", "CMSSI8", SCRIPT, 89.8, 111.32, 91.82, 119.29, 117.54),
    ("and", "CMSS10", BODY, 96.74, 107.31, 113.24, 118.22, 115.84),
    ("then", "CMSS10", BODY, 116.87, 107.31, 136.91, 118.22, 115.84),
    ("take", "CMSS10", BODY, 140.55, 107.31, 159.59, 118.22, 115.84),
    ("�", "CMEX10", BODY, 163.29, 104.79, 177.22, 115.7, 105.48),
    ("k", "CMSSI8", SCRIPT, 167.86, 122.96, 172.0, 130.93, 129.19),
    ("b", "CMSSI10", BODY, 179.05, 107.31, 184.68, 118.22, 115.84),
    ("k", "CMSSI8", SCRIPT, 184.68, 111.39, 188.82, 119.36, 117.62),
    ("over", "CMSS10", BODY, 193.61, 107.31, 212.66, 118.22, 115.84),
    ("the", "CMSS10", BODY, 216.29, 107.31, 230.7, 118.22, 115.84),
    ("set,", "CMSS10", BODY, 234.35, 107.31, 250.33, 118.22, 115.84),
    ("and", "CMSS10", BODY, 28.35, 138.57, 44.84, 149.48, 147.1),
    ("the", "CMSS10", BODY, 48.47, 138.57, 62.88, 149.48, 147.1),
    ("norm", "CMSS10", BODY, 66.53, 138.57, 89.69, 149.48, 147.1),
    ("�", "CMEX10", BODY, 93.38, 133.87, 99.43, 144.78, 134.55),
    ("�", "CMEX10", BODY, 93.38, 140.42, 99.43, 151.33, 141.1),
    ("�", "CMEX10", BODY, 93.38, 146.96, 99.43, 157.87, 147.64),
    ("x", "CMSSI10", BODY, 99.44, 138.57, 104.47, 149.48, 147.1),
    ("�", "CMEX10", BODY, 105.47, 133.87, 111.52, 144.78, 134.55),
    ("�", "CMEX10", BODY, 105.47, 140.42, 111.52, 151.33, 141.1),
    ("�", "CMEX10", BODY, 105.47, 146.96, 111.52, 157.87, 147.64),
    ("2", "CMSS8", SCRIPT, 111.53, 148.46, 115.76, 156.43, 154.69),
    ("with", "CMSS10", BODY, 119.9, 138.57, 139.51, 149.48, 147.1),
    ("�", "CMEX10", BODY, 143.17, 131.03, 151.2, 141.94, 131.72),
    ("1", "CMSS8", SCRIPT, 152.53, 136.57, 156.76, 144.54, 142.8),
    ("n", "CMSSI8", SCRIPT, 152.4, 144.63, 156.76, 152.6, 150.86),
    ("�", "CMEX10", BODY, 158.1, 131.03, 166.13, 141.94, 131.72),
    ("goes", "CMSS10", BODY, 169.76, 138.57, 190.0, 149.48, 147.1),
    ("last.", "CMSS10", BODY, 193.63, 138.57, 212.6, 149.48, 147.1),
]
"""We add $\\displaystyle\\sum_{i=1}^{n} a_i$ and then take $\\displaystyle\\prod_{k} b_k$ over the
set,\\\\ and the norm $\\Bigl\\lVert x \\Bigr\\rVert_2$ with $\\biggl(\\frac{1}{n}\\biggr)$ goes last.
(the \\prod's k stands 0.1 pt over the \\biggr), 1.8 pt right of it)"""

DISPLAY: list[Word] = [
    ("The", "CMSS10", BODY, 28.35, 98.23, 46.24, 109.14, 106.76),
    ("value", "CMSS10", BODY, 49.87, 98.23, 73.2, 109.14, 106.76),
    ("of", "CMSS10", BODY, 76.85, 98.23, 85.63, 109.14, 106.76),
    ("the", "CMSS10", BODY, 89.26, 98.23, 103.67, 109.14, 106.76),
    ("map", "CMSS10", BODY, 107.31, 98.23, 126.83, 109.14, 106.76),
    ("is", "CMSS10", BODY, 130.48, 98.23, 137.25, 109.14, 106.76),
    ("given", "CMSS10", BODY, 140.88, 98.23, 164.44, 109.14, 106.76),
    ("here", "CMSS10", BODY, 168.07, 98.23, 187.11, 109.14, 106.76),
    ("by", "CMSS10", BODY, 190.75, 98.23, 201.1, 109.14, 106.76),
    ("the", "CMSS10", BODY, 204.74, 98.23, 219.15, 109.14, 106.76),
    ("formula", "CMSS10", BODY, 222.79, 98.23, 257.11, 109.14, 106.76),
    ("f", "CMSSI10", BODY, 143.79, 124.85, 149.5, 135.76, 133.38),
    ("(", "CMSS10", BODY, 149.5, 124.85, 153.73, 135.76, 133.38),
    ("x", "CMSSI10", BODY, 153.74, 124.85, 158.77, 135.76, 133.38),
    (") =", "CMSS10", BODY, 159.77, 124.85, 175.51, 135.76, 133.38),
    ("�", "CMEX10", BODY, 178.56, 120.59, 185.07, 131.5, 121.27),
    ("a", "CMSSI10", BODY, 186.58, 117.47, 191.81, 128.38, 126.0),
    ("b", "CMSSI10", BODY, 186.27, 132.34, 191.9, 143.24, 140.86),
    ("�", "CMEX10", BODY, 193.43, 120.59, 199.95, 131.5, 121.27),
    ("+", "CMSS10", BODY, 202.37, 124.85, 210.85, 135.76, 133.38),
    (" c", "CMSSI10", BODY, 210.85, 124.85, 218.13, 135.76, 133.38),
    ("for", "CMSS10", BODY, 28.35, 151.87, 40.54, 162.78, 160.39),
    ("every", "CMSS10", BODY, 44.19, 151.87, 67.65, 162.78, 160.39),
    ("point", "CMSS10", BODY, 71.28, 151.87, 94.84, 162.78, 160.39),
    ("of", "CMSS10", BODY, 98.47, 151.87, 107.25, 162.78, 160.39),
    ("the", "CMSS10", BODY, 110.88, 151.87, 125.3, 162.78, 160.39),
    ("set", "CMSS10", BODY, 128.94, 151.87, 141.9, 162.78, 160.39),
    ("we", "CMSS10", BODY, 145.53, 151.87, 157.52, 162.78, 160.39),
    ("look", "CMSS10", BODY, 161.16, 151.87, 180.29, 162.78, 160.39),
    ("at.", "CMSS10", BODY, 183.93, 151.87, 196.13, 162.78, 160.39),
]
"""The value ... formula \\[ f(x) = \\Bigl(\\frac{a}{b}\\Bigr) + c \\] for every point ... at."""


def test_a_newtx_sum_among_math_letters_joins_its_line_of_prose() -> None:
    slide = classified(SUM_NEWTX, [])
    assert slide["left_in_background"] == []  # (the ∑, its words text: Slides moved them, not it)
    assert paragraphs(slide) == ["The loss\xa0 is minimised by SGD."]  # (the space is " is"'s)
    hole, = pictures(slide)
    assert hole.get("anchor") and hole["bbox"][0] <= 125.36 and hole["bbox"][2] >= 189.37


def test_big_delimiters_around_a_fraction_are_one_hole_with_it() -> None:
    cases: list[tuple[list[Word], float, float, float, str]] = [
        (MEAN, 103.82, 124.15, 94.59, "and the mean \xa0goes last in this line."),
        (PRODUCT_OVER_NORM_AND_MEAN[18:], 152.4, 144.37, 143.17, "and the norm \xa0with \xa0goes last.")]
    for words, bar_x, bar_y, x0, said in cases:
        slide = classified(words, [bar(bar_x, bar_x + 4.5, bar_y)])
        assert paragraphs(slide) == [said]  # (never the runs "1⁄n" with the parentheses behind)
        assert slide["left_in_background"] == []
        assert any(e.get("anchor") and e["bbox"][0] <= x0 and e["bbox"][2] >= x0 + 23.0 for e in pictures(slide))


def test_big_delimiters_with_their_script_are_one_hole() -> None:
    slide = classified(CUBED_AND_SET, [bar(61.88, 66.11, 143.09)])
    assert paragraphs(slide) == ["Then \xa0is one eighth and \xa0a set."]
    assert slide["left_in_background"] == []  # (the \Bigl[ \Bigr] and their 3, the braces and i)
    brackets, braces = sorted((e for e in pictures(slide)), key=lambda e: e["bbox"][0])
    assert brackets["bbox"][0] <= 55.53 and brackets["bbox"][2] >= 76.69
    assert braces["bbox"][0] <= 162.73 and braces["bbox"][2] >= 185.33


def test_a_limit_goes_to_the_operator_it_is_centred_on() -> None:
    slide = classified(PRODUCT_OVER_NORM_AND_MEAN, [bar(152.4, 156.9, 144.37)])
    assert slide["left_in_background"] == []
    product, = (e for e in pictures(slide) if e["bbox"][0] <= 163.29 and e["bbox"][2] >= 188.82)
    mean, = (e for e in pictures(slide) if e["bbox"][0] <= 143.17 and e["bbox"][2] >= 166.13)
    assert product["bbox"][3] >= 130.93  # (its k under it)
    assert mean["bbox"][1] >= 130.0       # (not the k: 0.1 pt over the \biggr), right of it)


def test_a_displays_delimiters_stay_in_the_display() -> None:
    slide = classified(DISPLAY, [bar(186.27, 192.24, 130.65)])
    assert paragraphs(slide) == ["The value of the map is given here by the formula",
                                 "for every point of the set we look at."]
    display, = pictures(slide)
    assert not display.get("anchor") and display["bbox"][0] <= 143.79 and display["bbox"][2] >= 218.13

CAUCHY_SCHWARZ: list[Word] = [
    ("Theorem", "CMSS12", 11.955, 28.35, 89.46, 71.47, 101.42, 98.8),
    ("(Cauchy–Schwarz)", "CMSS12", 11.955, 75.37, 89.46, 165.56, 101.42, 98.8),
    ("For", "CMSSI10", BODY, 28.35, 106.6, 43.13, 117.51, 115.13),
    ("all", "CMSSI10", BODY, 46.76, 106.6, 57.19, 117.51, 115.13),
    ("vectors", "CMSSI10", BODY, 60.82, 106.6, 92.52, 117.51, 115.13),
    ("u", "CMSSI10", BODY, 96.22, 106.6, 101.85, 117.51, 115.13),
    (",", "CMMI10", BODY, 102.32, 106.6, 105.34, 117.51, 115.13),
    (" v", "CMSSI10", BODY, 105.34, 106.6, 112.19, 117.51, 115.13),
    ("we", "CMSSI10", BODY, 117.01, 106.6, 129.0, 117.51, 115.13),
    ("have", "CMSSI10", BODY, 132.65, 106.6, 153.38, 117.51, 115.13),
    ("|⟨", "CMSY10", BODY, 157.04, 106.46, 164.3, 117.37, 115.13),
    ("u", "CMSSI10", BODY, 164.32, 106.6, 169.95, 117.51, 115.13),
    (",", "CMMI10", BODY, 170.41, 106.6, 173.43, 117.51, 115.13),
    (" v", "CMSSI10", BODY, 173.43, 106.6, 180.29, 117.51, 115.13),
    ("⟩| ≤", "CMSY10", BODY, 181.47, 106.46, 200.23, 117.37, 115.13),
    ("�", "CMEX10", BODY, 203.29, 105.12, 214.41, 116.03, 105.8),
    ("⟨", "CMSY10", BODY, 214.2, 106.46, 218.43, 117.37, 115.13),
    ("u", "CMSSI10", BODY, 218.44, 106.6, 224.07, 117.51, 115.13),
    (",", "CMMI10", BODY, 224.53, 106.6, 227.55, 117.51, 115.13),
    (" u", "CMSSI10", BODY, 227.55, 106.6, 235.01, 117.51, 115.13),
    ("⟩", "CMSY10", BODY, 235.47, 106.46, 239.7, 117.37, 115.13),
    ("�", "CMEX10", BODY, 239.71, 105.12, 250.84, 116.03, 105.8),
    ("⟨", "CMSY10", BODY, 250.62, 106.46, 254.85, 117.37, 115.13),
    ("v", "CMSSI10", BODY, 254.86, 106.6, 259.89, 117.51, 115.13),
    (",", "CMMI10", BODY, 261.08, 106.6, 264.1, 117.51, 115.13),
    (" v", "CMSSI10", BODY, 264.1, 106.6, 270.95, 117.51, 115.13),
    ("⟩", "CMSY10", BODY, 272.14, 106.46, 276.37, 117.37, 115.13),
    (".", "CMSSI10", BODY, 276.38, 106.6, 279.4, 117.51, 115.13),
    ("The", "CMSS10", BODY, 28.35, 123.14, 46.24, 134.05, 131.66),
    ("estimate", "CMSS10", BODY, 49.87, 123.14, 88.11, 134.05, 131.66),
    ("improves", "CMSS10", BODY, 91.75, 123.14, 131.56, 134.05, 131.66),
    ("when", "CMSS10", BODY, 135.19, 123.14, 158.74, 134.05, 131.66),
    ("the", "CMSS10", BODY, 162.39, 123.14, 176.8, 134.05, 131.66),
    ("sample", "CMSS10", BODY, 180.43, 123.14, 211.58, 134.05, 131.66),
    ("is", "CMSS10", BODY, 215.22, 123.14, 221.98, 134.05, 131.66),
    ("large.", "CMSS10", BODY, 225.63, 123.14, 250.19, 134.05, 131.66),
]
"""\\begin{theorem}[Cauchy--Schwarz] For all vectors $u, v$ we have $|\\langle u, v\\rangle| \\le
\\sqrt{\\langle u,u\\rangle}\\sqrt{\\langle v,v\\rangle}$. \\end{theorem} The estimate improves ...
(13_inline_math p3: each radical's radicand starts 0.2 pt inside its sign's box)"""


def test_a_theorems_radicals_stay_lines_of_their_own() -> None:
    # (a radical is no operator set off from what follows: its radicand stands under its bar)
    bars = [bar(214.2, 239.71, 105.58), bar(250.62, 276.38, 105.58)]
    bars[1]["id"] = "p0d2"
    slide = classified(CAUCHY_SCHWARZ, bars)
    texts = [[("".join(r["text"] for r in p["runs"])) for p in e["paragraphs"]]
             for e in slide["elements"] if e["kind"] == "text"]
    assert texts == [["Theorem (Cauchy–Schwarz)", "For all vectors u, v we have \xa0."],
                     ["The estimate improves when the sample is large."]]
