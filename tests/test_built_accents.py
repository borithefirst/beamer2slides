"""A mark TeX builds from a glyph of its own over or under a letter (OT1's \\accent, \\c and T1's
\\k by \\ooalign, T1's \\textcommabelow and \\textcommaabove) read as its precomposed letter
(`extract._built_accents`), from the geometry of the multilingual hunt's PDFs (pdflatex, beamer's
CMSS10 / SFSS1095 at 10.91). Synthetic characters, no PDF."""

from beamer2slides import extract
from beamer2slides.pdf import Char, char_box
from beamer2slides.pdf.api import Box

from .test_span_joining import Page, Shown


def glyph(c: str, *, x: float, y: float, advance: float, ink: Box, font: str, size: float) -> Char:
    return Char(c=c, font=font, size=size, color=0, alpha=255, origin=(x, y),
                box=char_box(x, y, 1.0, 0.0, advance, size, 0.75, -0.25), dir=(1.0, 0.0), obj=0, font_id=0,
                advance=advance, synthetic=False, ascent=0.75, descent=-0.25, exact_advance=True, ink=ink)


def cmss(c: str, x: float, y: float, advance: float, ink: Box) -> Char:
    return glyph(c, x=x, y=y, advance=advance, ink=ink, font="CMSS10", size=10.91)


def sfss(c: str, x: float, y: float, advance: float, ink: Box) -> Char:
    return glyph(c, x=x, y=y, advance=advance, ink=ink, font="SFSS1095", size=10.91)


def script_comma(x: float, y: float, ink: Box) -> Char:
    """\\textcommabelow's comma: SFSS0600 at 5.98 under its SFSS1095 letter."""
    return glyph(",", x=x, y=y, advance=1.95, ink=ink, font="SFSS0600", size=5.98)


def texts(chars: list[Char]) -> list[str]:
    read, _ = extract.page_chars(Page(chars, {}))
    return [s.text for s in extract.spans(Page(read, {}), Shown(), False, read, {})]


def test_a_cedilla_set_after_its_capital_is_on_that_capital() -> None:
    """m_ot1_ced.pdf: Şişli and Ţara. OT1 \\c puts a letter taller than 1ex first and its
    cedilla over it (\\ooalign), a short one after its cedilla (\\accent): the cedilla went on the
    next letter ('Si̧şli'), and Ţ's cedilla, its advance ending 1.3 pt before the a, made a thin
    space in 'Ţ ara'."""
    chars = [cmss("S", 50.16, 125.5, 6.05, (50.64, 117.69, 55.61, 125.73)),
             cmss("¸", 50.76, 125.5, 4.84, (52.35, 125.75, 53.82, 127.58)),
             cmss("i", 56.22, 125.5, 2.6, (57.03, 118.08, 58.0, 125.5)),
             cmss("¸", 58.48, 125.5, 4.84, (60.06, 125.75, 61.53, 127.58)),
             cmss("s", 58.81, 125.5, 4.18, (59.11, 120.47, 62.73, 125.61)),
             cmss("l", 62.98, 125.5, 2.6, (63.87, 117.93, 64.69, 125.5)),
             cmss("i", 65.58, 125.5, 2.6, (66.39, 118.08, 67.36, 125.5)),
             cmss("a", 71.81, 125.5, 5.24, (72.29, 120.47, 76.16, 125.61)),
             cmss("n", 77.05, 125.5, 5.63, (77.93, 120.54, 81.79, 125.5)),
             cmss("d", 82.67, 125.5, 5.63, (83.07, 117.93, 87.41, 125.61)),
             cmss("T", 91.95, 125.5, 7.42, (92.34, 117.99, 98.97, 125.5)),
             cmss("¸", 93.22, 125.5, 4.84, (94.81, 125.75, 96.28, 127.58)),
             cmss("a", 99.35, 125.5, 5.24, (99.83, 120.47, 103.71, 125.61)),
             cmss("r", 104.29, 125.5, 3.72, (105.18, 120.54, 107.85, 125.5)),
             cmss("a", 108.01, 125.5, 5.24, (108.49, 120.47, 112.36, 125.61))]
    assert texts(chars) == ["Şişli", "and", "Ţara"]
    read, _ = extract.page_chars(Page(chars, {}))
    assert read[0].ink == (50.64, 117.69, 55.61, 127.58)  # (the letter's and its cedilla's)


def test_an_accent_over_a_capital_is_on_it_and_leaves_the_word_space() -> None:
    """m_ot1_caps.pdf: 'Österreich' and 'and Île'. OT1's \\accent raises the accent 0.25 em over
    a capital and moves back to the letter -0.62 em, past BACK_GAP: the word split at the O and
    the ¨ landed at its end ('Osterreicḧ'); the ˆ, 0.23 em after the d (a word space is 0.34),
    joined the word before ('andÎle-de-France')."""
    chars = [cmss("m", 99.92, 142.04, 8.66, (100.81, 137.07, 107.7, 142.04)),
             cmss("¨", 113.57, 139.31, 5.45, (114.78, 131.89, 117.81, 132.8)),
             cmss("O", 112.29, 142.04, 8.03, (112.9, 134.23, 119.69, 142.27)),
             cmss("s", 120.32, 142.04, 4.18, (120.63, 137.0, 124.25, 142.15)),
             cmss("n", 205.31, 142.04, 5.63, (206.19, 137.07, 210.05, 142.04)),
             cmss("d", 210.94, 142.04, 5.63, (211.33, 134.47, 215.67, 142.15)),
             cmss("ˆ", 219.04, 139.31, 5.45, (219.88, 131.74, 223.65, 133.56)),
             cmss("I", 220.26, 142.04, 3.02, (221.28, 134.47, 222.25, 142.04)),
             cmss("l", 223.28, 142.04, 2.6, (224.17, 134.47, 224.99, 142.04))]
    assert texts(chars) == ["m", "Ös", "nd", "Îl"]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [ch.origin for ch in read if ch.c in "ÖÎ"] == [(112.29, 142.04), (220.26, 142.04)]


def test_a_ring_set_over_its_capital_is_that_capital() -> None:
    """m_ot1_caps.pdf: 3.5\\,\\AA, OT1's \\AA a ring \\rlap'd 0.17 em up at the A's own origin."""
    chars = [cmss("5", 164.69, 108.96, 5.45, (165.11, 101.81, 169.59, 109.19)),
             cmss("˚", 172.07, 107.14, 7.27, (174.5, 99.56, 176.92, 101.39)),
             cmss("A", 172.07, 108.96, 7.27, (172.38, 101.39, 179.03, 108.96))]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [ch.c for ch in read] == ["5", "Å"]


def test_t1_comma_below_and_above_make_the_baltic_and_romanian_letters() -> None:
    """m_baltic.pdf: ļoti, Ķekava, ģimene, Brâncuși. \\textcommabelow sets a script-size comma
    0.14 em down under its letter, \\textcommaabove a ‘ 0.31 em up before its g: the letter and
    its comma overprinted, and the word was a hole ('Brâncus ,')."""
    chars = [sfss("l", 95.0, 115.68, 2.55, (95.86, 107.71, 96.69, 115.67)),
             script_comma(95.35, 117.19, (96.02, 116.56, 96.63, 117.98)),
             sfss("o", 97.61, 115.68, 5.41, (97.96, 110.64, 102.67, 115.78)),
             sfss("K", 135.57, 115.68, 7.48, (136.62, 108.1, 142.6, 115.67)),
             script_comma(138.39, 117.19, (139.05, 116.56, 139.66, 117.98)),
             sfss("e", 143.11, 115.68, 4.81, (143.5, 110.64, 147.59, 115.78)),
             glyph("‘", x=176.61, y=112.29, advance=1.95, ink=(177.28, 107.95, 177.89, 109.38), font="SFSS0600",
                   size=5.98),
             sfss("g", 174.87, 115.68, 5.41, (175.18, 110.71, 180.13, 117.91)),
             sfss("i", 180.28, 115.68, 2.55, (181.07, 108.25, 182.04, 115.67)),
             sfss("u", 121.38, 148.76, 5.56, (122.22, 143.9, 126.1, 148.86)),
             sfss("s", 126.94, 148.76, 4.15, (127.26, 143.72, 130.85, 148.86)),
             script_comma(128.09, 150.26, (128.76, 149.64, 129.37, 151.06)),
             sfss("i", 131.15, 148.76, 2.55, (131.93, 141.33, 132.9, 148.75)),
             sfss(",", 133.7, 148.76, 3.01, (134.75, 147.84, 135.64, 150.1))]
    read, _ = extract.page_chars(Page(chars, {}))
    assert "".join(ch.c for ch in read) == "ļoĶeģiuși,"


def test_an_ogonek_after_its_letter_is_on_that_letter() -> None:
    """m_baltic.pdf: ųsas, įėjimas. T1 \\k{u} is the u, then its ogonek (\\ooalign): composed with
    the next letter ('us̨as'). į's ogonek reaches left of the i's ink: its advance holds it."""
    chars = [sfss("u", 170.56, 132.22, 5.56, (171.4, 127.37, 175.29, 132.32)),
             sfss("˛", 173.12, 132.22, 3.33, (172.8, 131.69, 175.34, 134.52)),
             sfss("s", 176.13, 132.22, 4.15, (176.44, 127.18, 180.03, 132.32)),
             sfss("i", 133.16, 132.22, 2.55, (133.95, 124.79, 134.92, 132.21)),
             sfss("˛", 132.7, 132.22, 3.33, (132.39, 131.69, 134.93, 134.52)),
             sfss("˙", 136.71, 132.21, 3.01, (137.88, 124.78, 138.85, 125.75)),
             sfss("e", 135.81, 132.22, 4.81, (136.2, 127.18, 140.29, 132.32))]
    read, _ = extract.page_chars(Page(chars, {}))
    assert "".join(ch.c for ch in read) == "ųsįė"


def test_a_math_accent_and_a_real_comma_stay_as_they_are() -> None:
    """codereview2 math_sans.pdf: $\\dot x$, CMSS10's ˙ over CMSSI10's x (a math accent comes from
    another font than its letter: classify's), a full-size comma after its word, a script-size
    comma between subscripts (x\\textsubscript{i,j}), and an accent standing beside letters,
    over none of them."""
    chars = [cmss("˙", 53.0, 69.0, 5.45, (53.1, 61.6, 54.1, 62.6)),
             glyph("x", x=50.2, y=69.0, advance=5.8, ink=(50.2, 64.2, 56.0, 69.0), font="CMSSI10", size=10.91),
             sfss("i", 131.15, 148.76, 2.55, (131.93, 141.33, 132.9, 148.75)),
             sfss(",", 133.7, 148.76, 3.01, (134.75, 147.84, 135.64, 150.1)),
             glyph("i", x=150.0, y=150.26, advance=1.6, ink=(150.4, 145.0, 151.0, 150.26), font="SFSS0600", size=5.98),
             script_comma(151.6, 150.26, (152.2, 149.64, 152.81, 151.06)),
             glyph("j", x=153.55, y=150.26, advance=1.8, ink=(153.4, 145.0, 154.9, 152.0), font="SFSS0600", size=5.98),
             cmss("n", 200.0, 125.5, 5.63, (200.88, 120.54, 204.74, 125.5)),
             cmss("´", 205.63, 125.5, 5.45, (206.9, 117.5, 209.2, 119.3)),
             cmss("t", 211.08, 125.5, 4.0, (211.3, 118.6, 214.5, 125.6))]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [ch.c for ch in read] == [ch.c for ch in chars]
