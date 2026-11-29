"""How a page object paints, where PDFium's API does not say: both backends answer from this.

PDFium gives no colour space for a path: FPDFPageObj_GetFillColor answers the colour reference,
which for a shading pattern is white and for a coloured tiling pattern 0xBFBFBF. Ghostscript
writes a pgf shading as `/Pattern cs /R7 scn ... re f` (beamer's ball bullet, a block's title
shading) and dvips' radial ball as a page-size `re f` painting one: both read as opaque white
fills, which hid the words drawn before them and made white bullets and panels.

Nor does it say a form's soft mask or blend mode: FPDFPageObj_HasTransparency is True for a form
with a transparency /Group alone, as every page pdfpages includes is. The contents of a
transparency group start with none of the caller's (CPDF_ContentParser: blend Normal, alphas 1, no
soft mask), and Ghostscript and cairo put the soft mask, or a constant alpha, on the form around
a masked path (pdfTeX puts it on the path): beamer's block shadow read as an opaque black
rectangle drawn over the block's title, and a TikZ `transparency group, opacity=0.4` scope as
opaque shapes.

The pure parser's objects, which are PDFium's one for one, answer both: `pure.backend` from the
page it parsed, `pdfium_backend` from a second parse of a page that has such a form or whose
resources can paint a pattern (`names_patterns`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

from ..api import OBJ_FORM
from .syntax import PdfObject, Stream

if TYPE_CHECKING:
    from .content import PObj
    from .document import PdfFile


@dataclass(frozen=True, kw_only=True)
class Painted:
    """One object's paint beyond its own graphics state: whether its fill and its stroke paint a
    pattern (a shading or a tiling cell, in a Pattern colour space) rather than a colour, and what
    the transparency groups it is drawn in do to it - their constant alphas (/ca of the form, as
    /255 steps, FXSYS_GetUnsignedAlpha) multiplied, and whether one has a soft mask or a blend
    mode."""

    fill_pattern: bool
    stroke_pattern: bool
    group_alpha: float
    group_masked: bool


PLAIN = Painted(fill_pattern=False, stroke_pattern=False, group_alpha=1.0, group_masked=False)
"""What an object paints with nothing of the above: its colour, in no transparency group that
changes it."""


def alpha255(a: float) -> int:
    """FXSYS_GetUnsignedAlpha."""
    return int(min(max(a, 0.0), 1.0) * 255 + 0.5)


def grouped_alpha(alpha: int, paint: Painted) -> int:
    """A character's alpha (0-255, its own fill alpha) as its transparency groups show it: a
    letter in a TikZ `transparency group, opacity=0.4` scope is drawn at 102, not 255."""
    return alpha if paint.group_alpha == 1.0 else int(alpha * paint.group_alpha + 0.5)


def painted(objects: Sequence[PObj]) -> list[Painted]:
    """`Painted` for each of a page's objects (`content.Parser`'s, in their order). A form
    without a transparency group passes its graphics state on to its contents as they are parsed
    (they carry its alpha and soft mask already), and a group with neither alpha, soft mask nor
    blend mode (pdfpages' page, a matplotlib figure \\includegraphics'd) changes nothing."""
    out: list[Painted] = []
    for o in objects:
        alpha, masked = 1.0, False
        form = o.parent
        while form is not None:
            if form.type == OBJ_FORM and form.group:
                alpha *= alpha255(form.fill_alpha) / 255
                masked = masked or form.soft_mask or form.blend != "Normal"
            form = form.parent
        fill, stroke = o.fill_pattern is not None, o.stroke_pattern is not None
        out.append(Painted(fill_pattern=fill, stroke_pattern=stroke, group_alpha=alpha, group_masked=masked)
                   if fill or stroke or masked or alpha != 1.0 else PLAIN)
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
