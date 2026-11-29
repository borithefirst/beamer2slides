"""How a page object paints, where PDFium's API does not say: both backends answer from this.

PDFium gives no colour space for a path: FPDFPageObj_GetFillColor answers the colour reference,
which for a shading pattern is white and for a coloured tiling pattern 0xBFBFBF. Ghostscript
writes a pgf shading as `/Pattern cs /R7 scn ... re f` (beamer's ball bullet, a block's title
shading) and dvips' radial ball as a page-size `re f` painting one: both read as opaque white
fills, which hid the words drawn before them and made white bullets and panels. The pure parser's
objects, which are PDFium's one for one, answer it: `pure.backend` from the page it parsed,
`pdfium_backend` from a second parse of a page whose resources can paint a pattern
(`names_patterns`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

from .syntax import PdfObject, Stream

if TYPE_CHECKING:
    from .content import PObj
    from .document import PdfFile


@dataclass(frozen=True, kw_only=True)
class Painted:
    """One object's paint beyond its own colour state: whether its fill and its stroke paint a
    pattern (a shading or a tiling cell, in a Pattern colour space) rather than a colour."""

    fill_pattern: bool
    stroke_pattern: bool


PLAIN = Painted(fill_pattern=False, stroke_pattern=False)
"""What an object paints with nothing of the above: its colour."""


def painted(objects: Sequence[PObj]) -> list[Painted]:
    """`Painted` for each of a page's objects (`content.Parser`'s, in their order)."""
    out: list[Painted] = []
    for o in objects:
        fill, stroke = o.fill_pattern is not None, o.stroke_pattern is not None
        out.append(Painted(fill_pattern=fill, stroke_pattern=stroke) if fill or stroke else PLAIN)
    return out


FORM_DEPTH = 32  # forms in forms looked into for patterns (PDFium parses 512 levels; TeX writes 3)


def names_patterns(pdf: PdfFile, resources: PdfObject) -> bool:
    """Whether a page whose resources these are can paint with a pattern: a /Pattern resource
    in them or in those of a form they hold, forms within forms included. A Pattern colour space
    paints only a pattern a /Pattern dictionary names (FindResourceObj), and a form without one of
    its own looks in the page's."""
    r = pdf.resolve
    seen: set[int] = set()
    todo: list[tuple[PdfObject, int]] = [(resources, 0)]
    while todo:
        res, depth = todo.pop()
        res = r(res)
        if not isinstance(res, dict) or id(res) in seen or depth > FORM_DEPTH:
            continue
        seen.add(id(res))
        patterns = r(res.get("Pattern"))
        if isinstance(patterns, dict) and patterns:
            return True
        xobjects = r(res.get("XObject"))
        if not isinstance(xobjects, dict):
            continue
        for value in xobjects.values():
            stream = r(value)
            if isinstance(stream, Stream) and r(stream.dict.get("Subtype")) == "Form":
                todo.append((stream.dict.get("Resources"), depth + 1))
    return False
