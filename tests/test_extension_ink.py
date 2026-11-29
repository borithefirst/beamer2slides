"""eulervm's EUEX10 says Ascent 0 and Descent 0, so PDFium gives its glyphs the FontBBox's, 0.771
and -2.959 em: a text-style ∑ 40.7 pt tall among 10.9 pt words (hunt fonts-5, euler.pdf). Its box
is its ink (`extract._extension_ink`). Synthetic characters on a page that inks what it is told."""

from collections.abc import Sequence

import numpy as np

from beamer2slides import extract
from beamer2slides.arrays import Pixels
from beamer2slides.pdf import OBJ_TEXT, Char, char_box
from beamer2slides.pdf.api import Box, PageObject, pixel_bounds
from beamer2slides.typing_compat import override

from .test_span_joining import Page

SIZE = 10.909
SUM_INK = (130.2, 80.76, 141.2, 91.66)    # the ∑'s ink, hanging from its origin
LIMIT_INK = (133.0, 93.0, 136.0, 99.0)    # another object's glyph inside the ∑'s font box


def glyph(font: str, x: float, y: float, advance: float, ascent: float, descent: float, obj: int) -> Char:
    box = char_box(x, y, 1.0, 0.0, advance, SIZE, ascent, descent)
    return Char(c="�", font=font, size=SIZE, color=0, alpha=255, origin=(x, y),
                box=box, dir=(1.0, 0.0), obj=obj, font_id=0,
                advance=advance, synthetic=False, ascent=ascent, descent=descent, exact_advance=True, ink=box)


class Inked(Page):
    """A page of two text objects, each inking its box while it is active."""

    def __init__(self, chars: list[Char]) -> None:
        super().__init__(chars, {})
        self.on, self.asked = {0: True, 1: True}, 0

    @override
    def objects(self) -> list[PageObject]:
        return [PageObject(id=k, type=OBJ_TEXT, matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0), parent=None, children=[],
                           clip=None, marks=(), shown=True, layer="") for k in (0, 1)]

    @override
    def set_active(self, objects: Sequence[int], active: bool) -> None:
        for k in objects:
            self.on[k] = active

    @override
    def render(self, zoom: float, clip: Box | None, transparent: bool) -> Pixels:
        self.asked += 1
        box = clip or self.rect
        ix0, iy0, w, h = pixel_bounds(zoom, box)
        img = np.zeros((h, w, 4), dtype=np.uint8)
        for k, (x0, y0, x1, y1) in ((0, SUM_INK), (1, LIMIT_INK)):
            if self.on[k]:
                c0, c1 = max(0, round(x0 * zoom) - ix0), min(w, round(x1 * zoom) - ix0)
                r0, r1 = max(0, round(y0 * zoom) - iy0), min(h, round(y1 * zoom) - iy0)
                img[r0:r1, c0:c1, 3] = 255
        return img


def test_an_extension_glyph_with_its_fonts_box_is_as_tall_as_its_ink() -> None:
    euex = glyph("EUEX10", 129.96, 80.76, 11.5, 0.771, -2.959, 0)
    page = Inked([euex])
    box = extract._extension_ink(page, [euex])[0].box
    assert round(box[1], 2) == 80.75 and round(box[3], 2) == 91.62   # (the ink, to 1/8 pt: not 72.35-113.04)
    assert (box[0], box[2]) == (euex.box[0], euex.box[2])
    assert page.on == {0: True, 1: True} and page.asked == 1          # (the limit off while drawn, then on again)


def test_an_extension_glyph_with_a_box_of_its_own_keeps_it() -> None:
    cmex = glyph("CMEX10", 129.3, 114.25, 11.5, 0.0625, -0.9375, 0)  # (CMEX10's 0.04 and -0.6, scaled to an em)
    text = glyph("CMR10", 100.0, 122.43, 5.0, 0.771, -2.959, 1)      # (no extension font)
    page = Inked([cmex, text])
    assert extract._extension_ink(page, [cmex, text]) == [cmex, text]
    assert page.asked == 0
