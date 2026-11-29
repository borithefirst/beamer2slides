"""A limit set under an operator name (\\max, \\sup, \\arg\\min) is the name's, as a CMEX operator's
limits are its glyph's (`operator_name_limits`): the display becomes one picture with it, a name in
prose a hole holding it. As text the display read 'θ⋆ = max L(θ).' over a loose line 'θ∈Θ' (hunt
templates r1_limits, t1_uni p5). pdflatex pages (beamer's sans math at 11 pt), the geometry extract
reads from the reproducers."""

from beamer2slides import ir

from .test_hanging_delimiter_rows import BODY, SCRIPT, Word, classified, paragraphs, pictures

MAX_DISPLAY: list[Word] = [
    ("We", "CMSS10", BODY, 28.35, 129.01, 43.18, 139.92, 137.54),
    ("pick", "CMSS10", BODY, 46.83, 129.01, 65.22, 139.92, 137.54),
    ("the", "CMSS10", BODY, 68.85, 129.01, 83.26, 139.92, 137.54),
    ("best", "CMSS10", BODY, 86.9, 129.01, 105.79, 139.92, 137.54),
    ("parameter", "CMSS10", BODY, 109.43, 129.01, 154.96, 139.92, 137.54),
    ("θ", "CMMI10", BODY, 145.75, 153.52, 150.86, 164.43, 162.04),
    ("⋆", "CMMI8", SCRIPT, 151.17, 151.31, 155.4, 159.28, 157.54),
    ("= max", "CMSS10", BODY, 158.93, 153.52, 189.37, 164.43, 162.04),
    ("θ", "CMMI8", SCRIPT, 171.71, 163.17, 175.66, 171.14, 169.4),
    ("∈", "CMSY8", SCRIPT, 175.9, 163.06, 181.54, 171.03, 169.4),
    ("Θ", "CMSS8", SCRIPT, 181.54, 163.17, 188.13, 171.14, 169.4),
    ("L", "CMSSI10", BODY, 194.24, 153.52, 200.14, 164.43, 162.04),
    ("(", "CMSS10", BODY, 200.15, 153.52, 204.38, 164.43, 162.04),
    ("θ", "CMMI10", BODY, 204.39, 153.52, 209.51, 164.43, 162.04),
    (")", "CMSS10", BODY, 209.81, 153.52, 214.05, 164.43, 162.04),
    (".", "CMMI10", BODY, 214.06, 153.52, 217.08, 164.43, 162.04),
]
"""We pick the best parameter \\[ \\theta^\\star = \\max_{\\theta \\in \\Theta} \\; L(\\theta) . \\]"""

SUP_DISPLAY: list[Word] = [
    ("sup", "CMSS10", BODY, 132.58, 127.53, 148.02, 138.44, 136.05),
    ("x", "CMSSI8", SCRIPT, 127.3, 139.74, 131.2, 147.71, 145.97),
    ("∈", "CMSY8", SCRIPT, 131.93, 139.64, 137.57, 147.61, 145.97),
    ("[0", "CMSS8", SCRIPT, 137.58, 139.74, 144.27, 147.71, 145.97),
    (",", "CMMI8", SCRIPT, 144.27, 139.74, 146.62, 147.71, 145.97),
    ("1]", "CMSS8", SCRIPT, 146.63, 139.74, 153.32, 147.71, 145.97),
    ("|", "CMSY10", BODY, 155.14, 127.39, 158.16, 138.3, 136.05),
    ("f", "CMSSI10", BODY, 158.17, 127.53, 163.87, 138.44, 136.05),
    ("(", "CMSS10", BODY, 163.87, 127.53, 168.1, 138.44, 136.05),
    ("x", "CMSSI10", BODY, 168.11, 127.53, 173.14, 138.44, 136.05),
    (")", "CMSS10", BODY, 174.14, 127.53, 178.38, 138.44, 136.05),
    (" −", "CMSY10", BODY, 178.38, 127.39, 189.29, 138.3, 136.05),
    (" g", "CMSSI10", BODY, 189.29, 127.53, 197.18, 138.44, 136.05),
    ("(", "CMSS10", BODY, 198.36, 127.53, 202.59, 138.44, 136.05),
    ("x", "CMSSI10", BODY, 202.6, 127.53, 207.63, 138.44, 136.05),
    (")", "CMSS10", BODY, 208.63, 127.53, 212.86, 138.44, 136.05),
    ("|", "CMSY10", BODY, 212.87, 127.39, 215.89, 138.3, 136.05),
    (" < ε", "CMMI10", BODY, 215.89, 127.53, 235.53, 138.44, 136.05),
]
"""\\[ \\sup_{x \\in [0,1]} |f(x) - g(x)| < \\varepsilon \\]: the limit 9.92 pt under the baseline,
past ξ10 + its height, by the p's depth."""

LIM_DISPLAY: list[Word] = [
    ("lim", "CMSS10", BODY, 156.93, 101.84, 170.79, 112.75, 110.37),
    ("n", "CMSSI8", SCRIPT, 153.15, 110.69, 157.52, 118.66, 116.91),
    ("→∞", "CMSY8", SCRIPT, 157.65, 110.58, 174.58, 118.55, 116.91),
    ("a", "CMSSI10", BODY, 176.41, 101.84, 181.65, 112.75, 110.37),
    ("n", "CMSSI8", SCRIPT, 181.65, 105.78, 186.02, 113.75, 112.01),
    ("= 0", "CMSS10", BODY, 189.69, 101.84, 206.65, 112.75, 110.37),
    (".", "CMMI10", BODY, 206.65, 101.84, 209.68, 112.75, 110.37),
]
"""\\[ \\lim_{n \\to \\infty} a_n = 0 . \\]: the limit ξ12 (6.55 pt) down."""

INLINE_MAX: list[Word] = [
    ("The", "CMSS10", BODY, 28.35, 108.11, 46.24, 119.01, 116.63),
    ("best", "CMSS10", BODY, 49.87, 108.11, 68.76, 119.01, 116.63),
    ("value", "CMSS10", BODY, 72.41, 108.11, 95.73, 119.01, 116.63),
    ("max", "CMSS10", BODY, 99.38, 108.11, 118.3, 119.01, 116.63),
    ("x", "CMSSI8", SCRIPT, 100.95, 117.76, 104.84, 125.73, 123.98),
    ("∈", "CMSY8", SCRIPT, 105.58, 117.65, 111.22, 125.62, 123.98),
    ("A", "CMSSI8", SCRIPT, 111.22, 117.76, 116.87, 125.73, 123.98),
    ("f", "CMSSI10", BODY, 120.19, 108.11, 125.9, 119.01, 116.63),
    ("(", "CMSS10", BODY, 125.9, 108.11, 130.13, 119.01, 116.63),
    ("x", "CMSSI10", BODY, 130.14, 108.11, 135.17, 119.01, 116.63),
    (")", "CMSS10", BODY, 136.17, 108.11, 140.4, 119.01, 116.63),
    ("is", "CMSS10", BODY, 144.03, 108.11, 150.81, 119.01, 116.63),
    ("reached", "CMSS10", BODY, 154.45, 108.11, 189.2, 119.01, 116.63),
    ("early", "CMSS10", BODY, 192.83, 108.11, 213.95, 119.01, 116.63),
    ("on.", "CMSS10", BODY, 217.59, 108.11, 231.7, 119.01, 116.63),
]
"""The best value $\\max\\limits_{x \\in A} f(x)$ is reached early on."""

PROSE_AND_TABLE: list[Word] = [
    ("We", "CMSS10", BODY, 28.35, 95.67, 43.18, 106.58, 104.19),
    ("report", "CMSS10", BODY, 46.83, 95.67, 74.13, 106.58, 104.19),
    ("the", "CMSS10", BODY, 77.76, 95.67, 92.18, 106.58, 104.19),
    ("max", "CMSS10", BODY, 95.81, 95.67, 114.74, 106.58, 104.19),
    ("load", "CMSS10", BODY, 118.38, 95.67, 137.3, 106.58, 104.19),
    ("x", "CMSSI10", BODY, 141.01, 95.67, 146.04, 106.58, 104.19),
    ("of", "CMSS10", BODY, 150.68, 95.67, 159.46, 106.58, 104.19),
    ("every", "CMSS10", BODY, 163.09, 95.67, 186.56, 106.58, 104.19),
    ("run.", "CMSS10", BODY, 190.2, 95.67, 208.2, 106.58, 104.19),
    # (made: a \footnotesize line centred under 'max', at its \baselineskip, 9.5 pt)
    ("see", "CMSS8", SCRIPT, 87.0, 107.46, 98.5, 115.43, 113.69),
    ("note", "CMSS8", SCRIPT, 101.3, 107.46, 116.7, 115.43, 113.69),
    ("4", "CMSS8", SCRIPT, 119.5, 107.46, 123.6, 115.43, 113.69),
    ("load", "CMSS10", BODY, 34.32, 144.2, 53.24, 155.11, 152.73),
    ("x", "CMSSI10", BODY, 56.9, 144.2, 61.93, 155.11, 152.73),
    ("max", "CMSS10", BODY, 74.89, 144.2, 93.81, 155.11, 152.73),
    ("min", "CMSS10", BODY, 105.77, 144.2, 122.66, 155.11, 152.73),
    ("unit", "CMSS8", SCRIPT, 34.32, 156.07, 48.13, 164.04, 162.29),
    ("ms", "CMSS8", SCRIPT, 79.35, 156.07, 89.31, 164.04, 162.29),
    ("ms", "CMSS8", SCRIPT, 109.22, 156.07, 119.18, 164.04, 162.29),
]
"""We report the max load $x$ of every run. Then a tabular whose head row 'load $x$ & max & min'
stands over \\scriptsize units, \\\\[-4pt]: the 'ms' centred under 'max' 9.56 pt down, where TeX
would hang a limit of its height 8.05 pt down at most."""


def holds(e: ir.Element, top: float, bottom: float) -> bool:
    return e["bbox"][1] <= top + 0.5 and e["bbox"][3] >= bottom - 0.5


def test_a_display_with_a_limit_under_max_is_one_picture_with_it():
    slide = classified(MAX_DISPLAY, [])
    assert paragraphs(slide) == ["We pick the best parameter"]
    assert any(holds(p, 153.52, 171.14) for p in pictures(slide)), pictures(slide)


def test_a_limit_under_sup_hangs_by_the_names_depth():
    slide = classified(SUP_DISPLAY, [])
    assert paragraphs(slide) == []
    assert any(holds(p, 127.53, 147.71) for p in pictures(slide)), pictures(slide)


def test_a_limit_display_stays_one_picture():
    slide = classified(LIM_DISPLAY, [])
    assert paragraphs(slide) == []
    assert any(holds(p, 101.84, 118.66) for p in pictures(slide)), pictures(slide)


def test_a_limit_under_max_in_prose_is_in_its_hole():
    slide = classified(INLINE_MAX, [])
    assert paragraphs(slide) == ["The best value \xa0is reached early on."]
    assert any(holds(p, 108.11, 125.73) for p in pictures(slide)), pictures(slide)


def test_a_small_line_centred_under_a_max_of_prose_or_a_table_head_is_no_limit():
    # (the guards: a \footnotesize line 0.87 em under 'max', a table's unit 0.88 em under it)
    slide = classified(PROSE_AND_TABLE, [])
    found = paragraphs(slide)
    assert "We report the max load x of every run." in found and "see note 4" in found, found
    assert "load x \u2003max \u2003min" in found and found.count("ms") == 2 and not pictures(slide), found
