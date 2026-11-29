"""\\textsc in a face whose small capitals are alternate glyphs of the font itself (review fonts-1,
v0.15.1): the words were plain lowercase (newtx, newpx, XCharter, Libertine under pdflatex), came
out in capitals ('LORA', 'SMALL CAPS HEADING': Roboto under pdflatex, TeX Gyre under xelatex, and a
pull would have written them into the .tex), or the whole line was flagged ('Real small caps and
TeXsc Small Caps here.' in TeX Gyre Pagella under lualatex). Synthetic characters with the
reproducers' advances and ink, no PDF (`extract.small_caps_spans`)."""

from collections.abc import Mapping, Sequence

from beamer2slides import extract
from beamer2slides.pdf import Char, char_box
from beamer2slides.typing_compat import override

from .test_span_joining import Page, Shown

SIZE = 10.909
BASELINE = 100.0
GAP = 0.25  # em: a Times or Helvetica word space, under extract.WORD_GAP: a line is one span
LOWER = 0.53   # em: ink tops of x-height letters and of small capitals
TALL = 0.72    # capitals and ascenders
SMALL = 0.48   # TeX Gyre Termes' small capitals (0.46-0.48 em; its capitals 0.67)
Glyph = tuple[str, float, float, int]
"""(character, advance in pt, ink top in em, font id)."""


class Fonts(Page):
    """A page whose font objects answer their own default advances: (font id, character) -> pt."""

    def __init__(self, chars: list[Char], defaults: Mapping[tuple[int, str], float]) -> None:
        super().__init__(chars, {})
        self.defaults = defaults

    @override
    def glyph_widths(self, requests: Sequence[tuple[int, str, float]]) -> list[float | None]:
        return [w * size / SIZE if (w := self.defaults.get((font_id, c))) else None for font_id, c, size in requests]


def plain(c: str) -> float:
    """A regular glyph's advance (pt), the same in every font object."""
    return SIZE * (0.72 if c.isupper() else 0.3 if c in "ilt.," else 0.5)


def top(c: str) -> float:
    return TALL if c.isupper() or c in "bdhkl" else 0.66 if c in "it" else LOWER


def regular(word: str, font_id: int) -> list[Glyph]:
    return [(c, plain(c), top(c), font_id) for c in word]


def line(words: list[list[Glyph]], font: str) -> list[Char]:
    """The words on one baseline, GAP em apart, each glyph inked from its origin to its advance
    and from the baseline up to its top."""
    out: list[Char] = []
    x = 20.0
    for word in words:
        for c, adv, rise, font_id in word:
            ink = (x, BASELINE - rise * SIZE, x + adv, BASELINE)
            out.append(Char(c=c, font=font, size=SIZE, color=0, alpha=255, origin=(x, BASELINE),
                            box=char_box(x, BASELINE, 1.0, 0.0, adv, SIZE, 0.9, -0.25), dir=(1.0, 0.0), obj=1,
                            font_id=font_id, advance=adv, synthetic=False, ascent=0.9, descent=-0.25,
                            exact_advance=True, ink=ink))
            x += adv
        x += GAP * SIZE
    return out


def defaults_of(chars: list[Char]) -> dict[tuple[int, str], float]:
    """Every font object's default glyph is the regular one."""
    return {(ch.font_id, ch.c): plain(ch.c) for ch in chars}


def read(chars: list[Char], defaults: Mapping[tuple[int, str], float]) -> list[tuple[str, bool]]:
    page = Fonts(chars, defaults)
    runs = extract.spans(page, Shown(), False, chars, {})
    return [(s.text, sc) for s, sc in extract.small_caps_spans(page, runs, extract.cap_heights(chars), set())]


def test_lowercase_small_capitals_are_the_words_set_in_them() -> None:
    # lualatex, TeX Gyre Heros: \textsc{LoRA}'s o advances 6.796 pt, the font's o 6.065. The line
    # is one span (word spaces 0.25 em); before, its one vote missed or took the whole line
    words = [regular("We", 0), regular("compare", 0), regular("L", 0) + [("o", 6.796, LOWER, 0)] + regular("RA", 0),
             regular("with", 0), regular("adapters.", 0)]
    chars = line(words, "TeXGyreHeros-Regular")
    assert read(chars, defaults_of(chars)) == [("We compare", False), ("LoRA", True), ("with adapters.", False)]


def small_caps(word: str, font_id: int, *, widths: Mapping[str, float], rise: float) -> list[Glyph]:
    """\\textsc{word}: its capitals as they are, its lowercase letters small capitals that the
    text layer gives as their capitals when `rise` is SMALL (xelatex's smcp), else as themselves."""
    out: list[Glyph] = []
    for c in word:
        if c.isupper():
            out.append((c, plain(c), TALL, font_id))
        else:
            out.append((c.upper() if rise == SMALL else c, widths.get(c, plain(c.upper()) * 0.78), rise, font_id))
    return out


def test_small_capitals_mapped_to_capitals_are_written_lowercase() -> None:
    # xelatex, TeX Gyre Termes: ToUnicode gives the small capitals as capitals, 'LORA' and
    # 'SMALL CAPS HEADING', each inked 0.46 em high where a capital stands 0.67: Slides' small
    # caps draw 'LoRA' as the PDF does. (No advance tells them: a capital the page sets nowhere
    # full size, O M P E..., has the small capital as its only glyph, and so as its default.)
    sc = {"o": 6.011, "m": 7.495, "a": 6.164, "l": 5.105, "p": 4.756, "s": 4.68, "e": 5.105, "d": 6.087,
          "i": 3.044, "n": 6.164, "g": 5.924}
    words = [regular("We", 0), regular("compare", 0), small_caps("LoRA", 0, widths=sc, rise=SMALL),
             regular("with", 0), regular("adapters.", 0)]
    chars = line(words, "TeXGyreTermes-Regular")
    defaults = {(ch.font_id, ch.c): ch.advance for ch in chars}
    assert read(chars, defaults) == [("We compare", False), ("LoRA", True), ("with adapters.", False)]
    words = [small_caps(w, 0, widths=sc, rise=SMALL) for w in ("Small", "Caps", "Heading")] + \
        [regular("for", 0), regular("the", 0), regular("next", 0), regular("part.", 0)]
    chars = line(words, "TeXGyreTermes-Regular")
    defaults = {(ch.font_id, ch.c): ch.advance for ch in chars}
    assert read(chars, defaults) == [("Small Caps Heading", True), ("for the next part.", False)]


def test_a_small_caps_encoding_of_its_own_is_judged_by_the_regular_one() -> None:
    # pdflatex, newtx: the small-caps encoding is font object 1 of the same TeXGyreTermesX-Regular,
    # whose default glyph for o is the small capital (6.011 pt, object 0's o 5.455): asked of
    # itself, every letter was its default and the words plain lowercase
    sc = {"o": 6.011, "m": 7.495, "a": 6.164, "l": 5.105, "p": 4.756, "s": 4.68}
    words = [regular("We", 0), regular("compare", 0), small_caps("LoRA", 1, widths=sc, rise=LOWER),
             regular("with", 0), small_caps("Small", 1, widths=sc, rise=LOWER), small_caps("Caps", 1, widths=sc,
                                                                                         rise=LOWER)]
    chars = line(words, "TeXGyreTermesX-Regular")
    defaults = defaults_of(chars) | {(1, c): w for c, w in sc.items()}
    assert read(chars, defaults) == [("We compare", False), ("LoRA", True), ("with", False), ("Small Caps", True)]


def test_only_the_words_in_small_caps_are_flagged() -> None:
    # lualatex, TeX Gyre Pagella (review p/lpagella p4): 'Real small caps and TeXsc Small Caps
    # here.' was flagged whole; Heros' small a is its lowercase a within 0.2% (no say), its 'Caps'
    # holds one letter off by more than 3% ('s')
    sc = {"e": 4.898, "a": plain("a") * 1.0018, "l": 4.898, "s": 4.407, "m": 7.571, "c": 6.6, "p": plain("p") * 0.984}
    words = [small_caps(w, 0, widths=sc, rise=LOWER) for w in ("Real", "small", "caps")] + [regular("and", 0)] + \
        [small_caps(w, 0, widths=sc, rise=LOWER) for w in ("TeXsc", "Small", "Caps")] + [regular("here.", 0)]
    chars = line(words, "TeXGyrePagella-Regular")
    assert read(chars, defaults_of(chars)) == [("Real small caps", True), ("and", False), ("TeXsc Small Caps", True),
                                     ("here.", False)]


def test_capitals_and_plain_words_are_no_small_caps() -> None:
    # true capitals at their full height, an acronym, ordinary words: nothing to say
    chars = line([regular("NASA", 0), regular("and", 0), regular("ESA", 0), regular("flew.", 0)], "TeXGyreTermes-Regular")
    assert read(chars, defaults_of(chars)) == [("NASA and ESA flew.", False)]


def test_a_lone_letter_or_a_measure_its_box_misstates_has_no_say() -> None:
    # newtx's math y (5.095 pt where the italic's default is 4.844), Euler's η: one letter is no word
    chars = line([[("y", 5.095, LOWER, 0)]], "TeXGyreTermesX-Italic")
    assert read(chars, defaults_of(chars)) == [("y", False)]
    # lualatex's j after f (TeX Gyre Pagella): PDFium's loose box takes in the ink left of its
    # origin, 2.98 pt for its 2.55; and a ligature's default is no letter's ('fj.' read as small caps)
    j = line([regular("f", 0) + [("j", 2.978, 0.66, 0)] + regular(".", 0)], "TeXGyrePagella-Regular")
    j[0].exact_advance = False  # (the f's ink reaches past its advance: its width is the font's)
    j[1].ink = (j[1].origin[0] - 0.42, j[1].ink[1], j[1].origin[0] + 2.2, BASELINE + 2.5)
    assert read(j, defaults_of(j) | {(0, "j"): 2.553}) == [("fj.", False)]
    ff = line([regular("O", 0) + [("ﬀ", 6.5, TALL, 0)]], "Kp-Regular")
    assert read(ff, defaults_of(ff) | {(0, "ﬀ"): 5.0}) == [("Oﬀ", False)]


def test_text_scaled_across_is_no_small_caps() -> None:
    # third-year-talk p5/p10/p14: words of an included figure stretched 0.95x/1.162x/1.285x: every
    # letter off the font's advance by one factor, and Slides wrote LIKELIHOOD
    # (Likelihood's ascenders stand at their full height: a word with none)
    chars = line([regular("sources", 0)], "Helvetica")
    assert read(chars, {k: w / 0.95 for k, w in defaults_of(chars).items()}) == [("sources", False)]
    # true small caps: each letter's own advance, not one factor
    sc = {c: plain(c) * f for c, f in zip("sourc", (1.4, 1.5, 1.3, 1.2, 1.25))}
    chars = line([small_caps("sources", 0, widths=sc | {"e": plain("e") * 1.12}, rise=LOWER)], "Helvetica")
    assert read(chars, defaults_of(chars)) == [("sources", True)]


def test_a_word_with_no_say_goes_with_the_words_around_it() -> None:
    # \textsc{Rise of a Star}: a lone 'a' says nothing (one letter is no word), nor would a word
    # whose small capitals all came out at their lowercase widths: between small caps it is one
    sc = {"i": 3.3, "s": 4.4, "e": 4.9, "o": 6.0, "f": 4.6, "t": 4.5, "a": 6.1, "r": 5.6}
    words = [small_caps(w, 0, widths=sc, rise=LOWER) for w in ("Rise", "of", "a", "Star")] + [regular("rose.", 0)]
    chars = line(words, "TeXGyrePagella-Regular")
    assert read(chars, defaults_of(chars)) == [("Rise of a Star", True), ("rose.", False)]
    # between small caps and other words it stays as it is
    words = [small_caps("Rise", 0, widths=sc, rise=LOWER), regular("a", 0), regular("rose.", 0)]
    chars = line(words, "TeXGyrePagella-Regular")
    assert read(chars, defaults_of(chars)) == [("Rise", True), ("a rose.", False)]


def measured(text: str, tops: Mapping[str, float], font_id: int) -> list[Glyph]:
    """A word whose letters stand at `tops` (em; any other letter at x-height LOWER)."""
    return [(c, plain(c), tops.get(c, LOWER), font_id) for c in text]


# Gentium Plus under xelatex (review codereview8 t/sc/gx): capitals 0.62-0.65 em, at 0.81-0.85 of
# its ascenders (0.768), x-height 0.476; its small capitals 0.515-0.54, mapped to capitals
GENTIUM = {**{c: 0.624 for c in "EHINT"}, **{c: 0.639 for c in "BCOPRS"}, "A": 0.653,
           **{c: 0.768 for c in "bdhkl"}, **{c: 0.476 for c in "acemnorsuvwxz"}, "i": 0.62, "t": 0.58}
GENTIUM_SC = {"M": 0.515, "L": 0.515, "A": 0.54, "P": 0.528, "S": 0.528}


def gentium_sc(word: str) -> list[Glyph]:
    return [(word[0], plain(word[0]), GENTIUM[word[0]], 0)] + [(c, plain(c) * 0.8, GENTIUM_SC[c], 0)
                                                              for c in word[1:]]


def test_capitals_short_beside_their_ascenders_stay_capitals() -> None:
    # every capital on a line with an ascender stood under 0.84 of the tallest letter, b: 'NASA',
    # 'HTTP' and 'I/O' became small caps and were written 'nAsA', 'http', 'i/o' (the pointed A
    # cleared the bar)
    words = [measured(w, GENTIUM, 0) for w in ("The", "rover", "of", "NASA", "drives", "over", "HTTP", "links",
                                               "and", "the", "I/O", "bus.")]
    chars = line(words, "GentiumPlus")
    assert read(chars, defaults_of(chars)) == [("The rover of NASA drives over HTTP links and the I/O bus.", False)]
    # its own small capitals are still told from them
    words = [measured("Real", GENTIUM, 0), gentium_sc("SMALL"), gentium_sc("CAPS"), measured("beside", GENTIUM, 0)]
    chars = line(words, "GentiumPlus")
    assert read(chars, defaults_of(chars)) == [("Real", False), ("Small Caps", True), ("beside", False)]


def test_a_swash_capital_is_no_measure_of_the_others() -> None:
    # Playfair Display Bold Italic (codereview8 q_playfair): its T stands 0.858 em, the other
    # capitals 0.71-0.75; measured against the T they were small capitals, 'NaSa hTTp'
    playfair = {"A": 0.713, "B": 0.708, "H": 0.708, "N": 0.754, "P": 0.708, "S": 0.722, "T": 0.858,
                **{c: 0.795 for c in "dhkl"}, "o": 0.531, "e": 0.531, "s": 0.531}
    words = [measured(w, playfair, 0) for w in ("NASA", "HTTP", "Black", "holes")]
    chars = line(words, "PlyfrDisplay-BoldItalic")
    assert read(chars, defaults_of(chars)) == [("NASA HTTP Black holes", False)]


def test_small_capitals_in_a_text_object_of_their_own_are_measured_by_the_page() -> None:
    # lualatex, Roboto: {\addfontfeatures{Letters=SmallCaps}Real small} is a text object of its
    # own holding only its R and small capitals (0.577 em; Roboto's capitals 0.72): measured by
    # that object's own letters, none was small (lualatex gives them as capitals)
    words = [measured("REAL", {"R": TALL, "E": SMALL, "A": SMALL, "L": SMALL}, 0),
             measured("SMALL", {c: SMALL for c in "SMAL"}, 0), regular("and", 0), regular("TeX", 0),
             regular("here.", 0)]
    chars = line(words, "Roboto-Regular")
    for ch in chars[:9]:
        ch.obj = 2
    assert read(chars, defaults_of(chars)) == [("Real small", True), ("and TeX here.", False)]


def test_capitals_drawn_lower_than_wide_are_no_small_caps() -> None:
    # \scalebox{1}[0.6]{NASA HTTP}: its capitals stand 0.775 of their height in ems of the size
    # drawn (0.6 / sqrt 0.6), as low as small capitals, and each advances 1.29 times its width at
    # that size: text scaled across, its glyphs the font's own
    squash = 0.6 ** 0.5
    low = line([regular("NASA", 0), regular("HTTP", 0)], "TeXGyreTermes-Regular")
    for ch in low:
        rise = (ch.origin[1] - ch.ink[1]) * 0.6
        ch.size, ch.origin = SIZE * squash, (ch.origin[0], BASELINE + 30.0)
        ch.ink = (ch.ink[0], ch.origin[1] - rise, ch.ink[2], ch.origin[1])
        ch.box = char_box(ch.origin[0], ch.origin[1], 1.0, 0.0, ch.advance, ch.size, 0.9, -0.25)
    chars = line([regular("Plain", 0), regular("Words", 0), regular("Of", 0), regular("Theirs", 0)],
                 "TeXGyreTermes-Regular") + low
    assert read(chars, defaults_of(chars)) == [("Plain Words Of Theirs", False), ("NASA", False), ("HTTP", False)]


def test_capitals_are_measured_by_capitals_and_by_the_x_height() -> None:
    # either measure alone lets capitals through somewhere: a face whose capitals stand near its
    # x-height (1.2x) and at 0.8 of its ascenders is told by the capitals alone ...
    near = {**{c: 0.6 for c in "NASHTP"}, **{c: 0.75 for c in "bdhkl"}, **{c: 0.5 for c in "aeos"}}
    chars = line([measured(w, near, 0) for w in ("NASA", "HTTP", "Black", "holes")], "Near-Regular")
    assert read(chars, defaults_of(chars)) == [("NASA HTTP Black holes", False)]
    # ... and one with two swash capitals over the rest (0.86 em, the rest 0.71) by the x-height
    swash = {**{c: 0.708 for c in "ASHP"}, "N": 0.858, "T": 0.858, **{c: 0.795 for c in "dhkl"},
             **{c: 0.531 for c in "aeos"}}
    chars = line([measured(w, swash, 0) for w in ("NASA", "HTTP", "Black", "holes")], "Swash-Italic")
    assert read(chars, defaults_of(chars)) == [("NASA HTTP Black holes", False)]
    # one swash capital in a face of a high x-height (1.26x under its capitals): not their measure
    one = {**{c: 0.708 for c in "NASHP"}, "T": 0.858, **{c: 0.795 for c in "dhkl"}, **{c: 0.56 for c in "aeos"}}
    chars = line([measured(w, one, 0) for w in ("NASA", "HTTP", "Black", "holes")], "Swash-Italic")
    assert read(chars, defaults_of(chars)) == [("NASA HTTP Black holes", False)]
