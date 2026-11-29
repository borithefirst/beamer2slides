"""xeCJK sets a full-width closing mark that ends a box at its ink, PDFium gives it its whole em:
the head '延迟（毫秒）' of a right-aligned column (ML m_tab_cjk.pdf, AR PL UMing CN at 10.91 pt)
reached 7.7 pt past the column and joined the next cell. Synthetic characters on a page that inks
what it is told; no PDF."""

from collections.abc import Sequence

import numpy as np

from beamer2slides import extract
from beamer2slides.arrays import Pixels
from beamer2slides.pdf import OBJ_PATH, Char, char_box
from beamer2slides.pdf.api import Box, PageObject, pixel_bounds
from beamer2slides.typing_compat import override

from .test_span_joining import Page, Shown

SIZE = 10.91
BASE = 109.5
RULE = (257.0, 99.0, 257.4, 112.0)    # a column rule \tabcolsep past the cell, inside the mark's em


def cjk(text: str, x: float, advances: list[float]) -> list[Char]:
    out: list[Char] = []
    for c, adv in zip(text, advances):
        out.append(Char(c=c, font="UMingCN", size=SIZE, color=0, alpha=255, origin=(x, BASE),
                        box=char_box(x, BASE, 1.0, 0.0, adv, SIZE, 0.88, -0.12), dir=(1.0, 0.0), obj=0, font_id=0,
                        advance=adv, synthetic=False, ascent=0.88, descent=-0.12, exact_advance=True,
                        ink=char_box(x, BASE, 1.0, 0.0, adv, SIZE, 0.88, -0.12)))
        x += adv
    return out


class Inked(Page):
    """A page whose render inks the given boxes, and a column rule while its path is active."""

    def __init__(self, chars: list[Char], ink: list[Box]) -> None:
        super().__init__(chars, {})
        self.ink, self.rule_on, self.asked = ink, True, 0

    @override
    def objects(self) -> list[PageObject]:
        return [PageObject(id=0, type=OBJ_PATH, matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0), parent=None, children=[],
                           clip=None, marks=(), shown=True, layer="")]

    @override
    def set_active(self, objects: Sequence[int], active: bool) -> None:
        if list(objects) == [0]:
            self.rule_on = active

    @override
    def render(self, zoom: float, clip: Box | None, transparent: bool) -> Pixels:
        self.asked += 1
        box = clip or self.rect
        ix0, iy0, w, h = pixel_bounds(zoom, box)
        img = np.zeros((h, w, 4), dtype=np.uint8)
        for x0, y0, x1, y1 in self.ink + ([RULE] if self.rule_on else []):
            c0, c1 = max(0, round(x0 * zoom) - ix0), min(w, round(x1 * zoom) - ix0)
            r0, r1 = max(0, round(y0 * zoom) - iy0), min(h, round(y1 * zoom) - iy0)
            img[r0:r1, c0:c1, 3] = 255
        return img


def test_a_closing_mark_ending_its_cell_ends_at_its_ink() -> None:
    head = cjk("延迟（毫秒）", 194.36, [SIZE] * 6) + cjk("显存占用", 264.08, [SIZE] * 4)
    page = Inked(head, [(249.68, 101.0, 252.12, 109.0)])     # the ） of the last em, its ink in its left part
    read = extract.spans(page, Shown(), False, head, {})
    assert [(s.text, round(s.bbox[2], 2)) for s in read] == [("延迟（毫秒）", 252.12), ("显存占用", 307.72)]
    assert page.rule_on and page.asked == 1          # (the rule drawn again; only the last mark measured)


def test_a_closing_mark_inside_a_line_keeps_its_advance() -> None:
    """（ opens, and a ） that the line goes on after within a word gap keeps its em: the glue
    after it is read from its advance."""
    line = cjk("（毫秒）延迟", 100.0, [SIZE] * 6)
    page = Inked(line, [])
    assert [round(ch.advance, 2) for ch in extract._closing_ink(page, line)] == [SIZE] * 6
    assert page.asked == 0
