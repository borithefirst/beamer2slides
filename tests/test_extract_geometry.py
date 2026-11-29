"""Where extract puts a glyph and how big it says it is, when the PDF's own numbers mislead: a
Type 3 font whose size is no em (Ghostscript's CMMI at 0.12 Tf), OT1's low quotes drawn as a
lowered ” or ’, its ł and Ł drawn as l and L under a stroke. Synthetic characters, no PDF."""

import dataclasses

from beamer2slides import extract
from beamer2slides.pdf import Char, char_box

from .test_span_joining import Page, Shown


def char(c: str, *, x: float, y: float, size: float, advance: float, font_id: int, ascent: float,
         descent: float) -> Char:
    return Char(c=c, font="Type3", size=size, color=0, alpha=255, origin=(x, y),
                box=char_box(x, y, 1.0, 0.0, advance, size, ascent, descent), dir=(1.0, 0.0), obj=0,
                font_id=font_id, advance=advance, synthetic=False, ascent=ascent, descent=descent,
                exact_advance=True, ink=char_box(x, y, 1.0, 0.0, advance, size, ascent, descent))


def test_a_type3_font_at_a_pixel_size_takes_the_em_of_its_line() -> None:
    """codereview t10/t3.pdf (ps2pdf): $\\sqrt{x^2+y^2} \\leq \\sum_{i=1}^n a_i$ with CMMI at
    0.12 Tf, FontMatrix [1 0 0 -1], FontBBox [0 0 1 -1]; its letters were 0.12 pt spans 0.1 pt
    tall, left in the background as theme."""
    def cmmi(c: str, x: float, y: float, advance: float, font_id: int) -> Char:
        return char(c, x=x, y=y, size=0.12, advance=advance, font_id=font_id, ascent=1.0, descent=0.0)

    def other(c: str, x: float, y: float, size: float, advance: float) -> Char:
        return char(c, x=x, y=y, size=size, advance=advance, font_id=9, ascent=0.9, descent=-0.1)
    chars = [cmmi("x", 39.24, 149.67, 5.28, 6), other("+", 53.16, 149.67, 10.95, 8.52),
             cmmi("n", 100.32, 144.63, 5.52, 10), cmmi("i", 100.32, 152.79, 2.76, 10),
             other("=", 103.92, 152.79, 8.0, 6.6), cmmi("i", 121.32, 151.35, 2.76, 10)]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [round(ch.size, 2) for ch in read] == [10.95, 10.95, 8.0, 8.0, 8.0, 8.0]
    x = read[0]
    assert (x.ascent, x.descent) == (0.9, -0.1)
    assert round(x.box[3] - x.box[1], 2) == 10.95       # was 0.12
    spans = extract.spans(Page(read, {}), Shown(), False, read, {})
    assert [(s.text, round(s.size, 2)) for s in spans][:2] == [("x", 10.95), ("+", 10.95)]


def test_a_glyph_sized_as_its_em_keeps_its_size() -> None:
    """A wide glyph of an ordinary font (CMEX's big operators, 1.44 em; the corpus' widest 1.8 em)
    is no false em."""
    chars = [char("∑", x=50.0, y=100.0, size=10.0, advance=18.0, font_id=1, ascent=0.8, descent=-0.2),
             char("a", x=70.0, y=100.0, size=12.0, advance=6.0, font_id=2, ascent=0.8, descent=-0.2)]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [(ch.size, ch.box) for ch in read] == [(ch.size, ch.box) for ch in chars]


def test_a_false_em_font_is_scaled_as_one_font() -> None:
    """A bitmap font is drawn at one size, so its scale is the font's: a letter with no neighbour
    on its baseline (the n over a \\sum) takes its font's, and one drawn at another Tf keeps its
    proportion to it."""
    chars = [char("i", x=100.0, y=152.0, size=0.12, advance=2.76, font_id=10, ascent=1.0, descent=0.0),
             char("=", x=103.6, y=152.0, size=8.0, advance=6.6, font_id=9, ascent=0.9, descent=-0.1),
             char("n", x=100.0, y=144.0, size=0.12, advance=5.52, font_id=10, ascent=1.0, descent=0.0),
             char("k", x=140.0, y=170.0, size=0.06, advance=2.6, font_id=10, ascent=1.0, descent=0.0)]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [round(ch.size, 2) for ch in read] == [8.0, 8.0, 8.0, 4.0]


def test_an_ot1_lowered_quote_is_a_low_quote_on_its_words_baseline() -> None:
    """babel's ngerman \\glqq in OT1 (multilingual m_de_q.pdf, CMSS10 at 10.91): Er sagte „Hallo,
    the ” drawn 0.61 em down in a box of its own and kerned -0.04 em into its word, which took its
    origin and split from its line ('Er sagte' then '... Hause. ”Hallo')."""
    def cmss(c: str, x: float, y: float, advance: float) -> Char:
        return char(c, x=x, y=y, size=10.91, advance=advance, font_id=1, ascent=0.75, descent=-0.25)
    chars = [cmss("e", 82.84, 115.88, 4.84), cmss("”", 91.35, 122.55, 5.45), cmss("H", 96.36, 115.88, 7.72),
             cmss("a", 104.09, 115.88, 5.24)]
    read, _ = extract.page_chars(Page(chars, {}))
    quote = read[1]
    assert (quote.c, quote.origin) == ("„", (91.35, 115.88))
    spans = extract.spans(Page(read, {}), Shown(), False, read, {})
    assert [(s.text, s.origin[1]) for s in spans] == [("e", 115.88), ("„Ha", 115.88)]


def test_a_closing_quote_on_its_baseline_stays_one() -> None:
    """“Welt” closes on its words' baseline, and a ” before a subscript-sized glyph is no low quote."""
    def cmss(c: str, x: float, y: float, size: float) -> Char:
        return char(c, x=x, y=y, size=size, advance=0.5 * size, font_id=1, ascent=0.75, descent=-0.25)
    chars = [cmss("t", 141.05, 115.88, 10.91), cmss("”", 144.99, 115.88, 10.91), cmss("u", 154.07, 115.88, 10.91),
             cmss("”", 200.0, 122.55, 10.91), cmss("2", 205.45, 115.88, 7.97)]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [ch.c for ch in read] == ["t", "”", "u", "”", "2"]


def stroked(c: str, x: float, advance: float, ink: tuple[float, float, float, float]) -> Char:
    """A CMSS10 glyph at 10.91 pt on the baseline 137.19 (hunt european-3, m_ot1_pl.pdf), its ink
    as PDFium gives it."""
    return dataclasses.replace(char(c, x=x, y=137.19, size=10.91, advance=advance, font_id=1, ascent=0.75,
                                    descent=-0.25), font="CMSS10", ink=ink)


def test_an_ot1_stroke_over_l_or_L_is_one_letter() -> None:
    """OT1's \\l and \\L overprint l and L with CM's slot-32 stroke, U+FFFD to the backends: 'Wroc�law'
    became a hole picture. The stroke at its letter's origin and the letter are ł (both glyphs' ink,
    the l's advance); Ł's stroke, which the text page dropped after a word space, comes back with
    no ink (api.dropped_stroke) and still makes Ł."""
    chars = [stroked("c", 47.82, 4.84, (48.21, 132.16, 52.35, 137.3)),
             stroked("�", 52.66, 2.74, (52.6, 132.85, 55.34, 134.29)),
             stroked("l", 52.65, 2.6, (53.54, 129.62, 54.35, 137.19)),
             stroked("a", 55.25, 5.24, (55.73, 132.16, 59.6, 137.3)),
             stroked("�", 169.8, 0.0, (169.8, 137.19, 169.8, 137.19)),
             stroked("L", 169.58, 5.9, (170.6, 129.62, 175.02, 137.19)),
             stroked("u", 175.48, 5.63, (176.36, 132.34, 180.22, 137.3))]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [ch.c for ch in read] == ["c", "ł", "a", "Ł", "u"]
    assert (read[1].origin, read[1].advance, read[1].ink) == ((52.65, 137.19), 2.6, (52.6, 129.62, 55.34, 137.19))
    assert read[3].ink == (170.6, 129.62, 175.02, 137.19)
    spans = extract.spans(Page(read, {}), Shown(), False, read, {})
    assert [s.text for s in spans] == ["cła", "Łu"]


def test_a_glyph_without_unicode_away_from_an_l_stays_one() -> None:
    """A U+FFFD that is no stroke - a glyph of another object, of another size, or an em off the
    l's origin - is left as it is."""
    away = stroked("�", 41.75, 2.74, (41.7, 132.85, 44.4, 134.29))
    other = dataclasses.replace(stroked("�", 52.66, 2.74, (52.6, 132.85, 55.34, 134.29)), obj=7)
    small = dataclasses.replace(stroked("�", 90.0, 2.0, (90.0, 133.0, 92.0, 134.0)), size=7.97)
    chars = [away, stroked("l", 52.65, 2.6, (53.54, 129.62, 54.35, 137.19)), other,
             stroked("l", 52.65, 2.6, (53.54, 129.62, 54.35, 137.19)), small,
             stroked("l", 90.0, 2.6, (90.9, 129.62, 91.7, 137.19))]
    read, _ = extract.page_chars(Page(chars, {}))
    assert [ch.c for ch in read] == ["�", "l", "�", "l", "�", "l"]
