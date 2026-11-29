"""The PDF backend contract: what the pipeline asks of a PDF library, and nothing more.

A backend is any object with `open(source) -> PdfDocument`; `beamer2slides.pdf` holds the one in
use (`set_backend`, `use_backend`, `$B2S_PDF_BACKEND`, docs/pdf-backend.md). The PDFium backend
(`pdfium_backend`) is the reference; `sandbox` runs any backend in another process.

Everything that crosses this boundary is plain data - numbers, strings, tuples, lists, dicts with
string keys, bytes, numpy arrays and the dataclasses below - so a backend can live in another
process, container or machine (`sandbox.py` sends it through a non-executable wire format). Page
objects are named by their **id**: their index in `PdfPage.objects()`, stable for the life of the
document. No handle, pointer or library object ever leaves a backend.

Coordinates are PDF points relative to the top left corner of the page's crop box (the visible
area, inherited boxes included) as a viewer shows it, /Rotate applied, y down, as everywhere else
in the pipeline (`PageSpace`). Text boxes and path
items follow the conventions the pipeline was tuned on:

- a character's box spans from its origin to its advance, between the font's ascender and
  descender, scaled up to a full em when the two add up to less (`char_box`);
- paths are lists of items: ("l", p0, p1) line, ("c", p0, p1, p2, p3) curve, ("re", (x0, y0, x1,
  y1)) axis-aligned rectangle (a closed path of three lines plus the closing one, horizontal edge
  first), ("qu", (p0, p1, p2, p3)) quadrilateral (a stroked path of four lines ending where it
  started); a path both filled and stroked with the same items is one drawing of type "fs".
  `trace` turns move/line/curve segments into those items; a backend should use it.

`tests/test_pdf_backend.py` is the conformance suite: a backend that passes it can replace PDFium.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Literal, Mapping, Protocol, Sequence, TypedDict, Union, runtime_checkable

import numpy as np

from ..arrays import Pixels
from ..typing_compat import assert_never
from .font_aliases import FONT_ALIASES
from .tex_glyph_names import TEX_GLYPHS

Point = tuple[float, float]
Box = tuple[float, float, float, float]
Matrix = tuple[float, float, float, float, float, float]  # [a b c d e f], PDF row-vector convention
Rgb = tuple[float, float, float]  # 0-1
Segment = tuple[int, float, float, bool]  # a path segment: (SEG_* kind, x, y, closes), page space

# A drawing's items (see the module docstring), told apart by their first element.
LineItem = tuple[Literal["l"], Point, Point]
CurveItem = tuple[Literal["c"], Point, Point, Point, Point]
RectItem = tuple[Literal["re"], Box]
QuadItem = tuple[Literal["qu"], tuple[Point, Point, Point, Point]]
DrawingItem = Union[LineItem, CurveItem, RectItem, QuadItem]
DrawingKind = Literal["f", "s", "fs"]
LineCap = Literal["butt", "round", "square"]


def line_cap(code: int) -> LineCap:
    """A graphics state's line cap (`J`, an ExtGState's /LC) as PDFium's renderer draws it: 1
    round, 2 projecting square, any other number butt (`CFX_AggDriver`'s switch: 0 and the rest)."""
    return "round" if code == 1 else "square" if code == 2 else "butt"

MarkParams = dict[str, Union[str, int]]
Mark = tuple[str, MarkParams]  # (tag, {key: value}) of one marked-content sequence

OBJ_TEXT, OBJ_PATH, OBJ_IMAGE, OBJ_SHADING, OBJ_FORM = 1, 2, 3, 4, 5
SEG_LINE, SEG_BEZIER, SEG_MOVE = 0, 1, 2
LIGATURES = {"ff": "ﬀ", "fi": "ﬁ", "fl": "ﬂ", "ffi": "ﬃ", "ffl": "ﬄ", "st": "ﬆ"}
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
NO_OBJECT = -1  # Char.obj of a character no text object draws (a synthetic space)


class PdfError(Exception):
    """A PDF the backend cannot read, or a request it refuses."""


# ---------------------------------------------------------------------- data


@dataclass(kw_only=True)
class Char:
    """One character as drawn: PDFium's generated spaces and line breaks are not characters."""

    c: str              # one character, or several for one glyph (a ligature: "ﬁ", surrogates joined)
    font: str           # base font name, subset prefix removed; "Type3" for a Type 3 font
    size: float         # font size as drawn (text matrix included)
    color: int          # fill colour 0xRRGGBB
    alpha: int          # fill alpha 0-255
    origin: tuple[float, float]
    box: Box            # char_box of origin, dir, advance, size, ascent and descent
    dir: tuple[float, float]  # unit baseline direction, y down
    obj: int            # id of the text object drawing it; NO_OBJECT for synthetic characters
    font_id: int        # page-local font key for PdfPage.glyph_widths; -1 when unknown
    advance: float
    synthetic: bool     # made by the pipeline (a word space), not drawn
    ascent: float       # em, positive
    descent: float      # em, negative
    exact_advance: bool  # the advance of the glyph actually drawn (not the font's default glyph's)
    # The glyph's own box as its font gives it (FPDFText_GetCharBox: the outline's bounds, page
    # space; a ligature's glyphs together), where `box` is the font's ascent and descent: a small
    # capital ends 0.46 em above its baseline, a capital 0.67 (extract._small_caps). A synthetic
    # character's is its `box`.
    ink: Box


@dataclass(kw_only=True)
class PageObject:
    """A page object, form XObject contents included. `id` is its index in `objects()`."""

    id: int
    type: int           # OBJ_*
    matrix: Matrix      # object space -> page space (y down)
    parent: int | None  # id of the form it is drawn in
    children: list[int]  # ids, for a form (filled in as its contents are found)
    # What its clip paths and those of the forms it is drawn in leave of the page: the bounding
    # boxes of the clip paths (their points), intersected, page space; None when nothing clips it.
    # An empty box (x1 <= x0 or y1 <= y0): nothing of the object shows. (A backend finds it once
    # every object is known, and sets it then.)
    clip: Box | None
    # The marked-content sequences open around it (BMC / BDC ... EMC), outermost first, as
    # (tag, {key: value}): only string values (UTF-8, invalid bytes dropped) and numbers (as C int,
    # truncated) of the property dictionary, the rest left out. A form's contents start afresh:
    # the marks around the form are its own, not its children's (FPDFPageObj_GetMark).
    marks: tuple[Mark, ...]
    # Whether the page shows it as the document opens: no optional content (a PDF layer) that the
    # default configuration has off leaves it out - an /OC sequence around it, its own /OC (a
    # form's or an image's) or a form's it is drawn in - as a render draws the page (CPDF_OCContext,
    # `pure.optional`). An off layer's glyphs and paths are listed like any others: ocgx2's hidden
    # answer box read as an opaque cover burying the diagram under it, its word as text.
    shown: bool
    # The name of the layer that leaves it out, when not `shown`: the group's /Name (a membership
    # dictionary's: its groups that are off, joined by ', '), "" when shown - extract's warning.
    layer: str


@dataclass(kw_only=True)
class EmbeddedImage:
    """One image XObject as it is drawn on a page: its own file data and pixels, plus what
    decides whether that data may stand in for a render of the page (see render.image_file).

    `pixels` is the library's own decode of the image (its pixel grid, top row first, colour space
    converted, but *without* the image's soft mask); `rendered` applies the object's matrix,
    mask, alpha and clip, at the size the library picks (about page resolution), and is what says
    whether anything is see-through. `raw` is the stream as stored: the author's JPEG file for
    DCTDecode."""

    px: tuple[int, int]                 # the image's own pixel size
    box: Box                            # what shows of it, page space (as PdfPage.images gives it)
    matrix: Matrix                      # unit square -> page space
    filters: list[str]
    colorspace: str                     # a COLOR_SPACES value
    bpp: int
    dpi: tuple[float, float]
    raw: bytes
    decoded_size: int
    clipped: bool                       # a clip path cuts the drawn box
    upright: bool                       # axis aligned and not mirrored (a y flip is the PDF norm)
    blended: bool                       # drawn with a constant alpha or a blend mode
    transparent: bool                   # anything see-through: a soft mask, a stencil mask, `blended`
    pixels: Pixels | None           # uint8, h x w x 3 or 4
    rendered: Pixels | None         # uint8, h x w x 3 or 4

    @property
    def jpeg(self) -> bytes:
        """The embedded stream when it is a plain JPEG file (DCTDecode and nothing else)."""
        return self.raw if self.filters == ["DCTDecode"] and self.raw[:3] == JPEG_MAGIC else b""


COLOR_SPACES = {0: "unknown", 1: "DeviceGray", 2: "DeviceRGB", 3: "DeviceCMYK", 4: "CalGray",
                5: "CalRGB", 6: "Lab", 7: "ICCBased", 8: "Separation", 9: "DeviceN",
                10: "Indexed", 11: "Pattern"}


class _DrawingKeys(TypedDict):
    """What every backend writes for every path (a total base: 3.10 has no NotRequired)."""

    type: DrawingKind
    items: list[DrawingItem]
    rect: Box                   # bounds of the items' points (curves by their extremes)
    object: int                 # id of the path object


class Drawing(_DrawingKeys, total=False):
    """One painted path. "f" fill, "s" stroke, "fs" both with the same items."""

    fill: Rgb | None            # 0-1 RGB ("f", "fs"); None for a pattern
    # The fill paints a pattern (a shading or a tiling cell: Ghostscript's pgf shadings, dvips'
    # balls), not a colour: what shows is the pattern's, within its path, which it need not cover
    # (dvips fills the whole page for one 5 pt ball). PDFium's colour for it is a placeholder
    # (white for a shading), so `fill` is None (`pure.painted`).
    fill_pattern: bool
    fill_opacity: float
    even_odd: bool
    soft_mask: bool             # transparency without alpha: a soft mask or a blend mode
    color: Rgb | None           # 0-1 RGB stroke ("s", "fs"); None for a pattern
    stroke_pattern: bool        # the stroke paints a pattern, not a colour (as `fill_pattern`)
    stroke_opacity: float
    width: float                # stroke width as drawn
    # The stroke's dash pattern (`d`, or an ExtGState's /D) as drawn: on and off lengths and the
    # phase in user space scaled like `width` (by the object matrix's sqrt|det|), as PDFium keeps
    # them (floats, not checked or normalised); () and 0 for a solid line.
    dash: tuple[float, ...]
    dash_phase: float
    cap: LineCap                # how each open end of the stroke is drawn


def fill_drawing(*, items: list[DrawingItem], rect: Box, even_odd: bool, fill: Rgb | None, pattern: bool,
                 fill_opacity: float, obj: int, soft_mask: bool) -> Drawing:
    """A path's fill as every backend writes it (`fill` None where it paints a `pattern`)."""
    return {"type": "f", "items": items, "rect": rect, "even_odd": even_odd, "fill": None if pattern else fill,
            "fill_pattern": pattern, "fill_opacity": fill_opacity, "object": obj, "soft_mask": soft_mask}


# A stencil mask (an image with /ImageMask true, or no /ColorSpace: PDFium reads both alike) paints
# its fill colour where its samples say so. ps2pdf writes every rule dvips draws as one, `BI /IM
# true /W 1 /H 1 /BPC 1 ID <00> EI` scaled to the rule (latex + dvips + ps2pdf, hunt pipelines-4),
# and the theme's title band and footline too: a booktabs table's rules were images and the table
# four loose text boxes, a block's panel no panel. A mask whose every sample paints is the filled
# rectangle of its box: `PdfPage.drawings` gives it as that path's fill (the object stays an
# image), `PdfPage.images` leaves it out. Which samples paint is what the renderer shows (the
# /Decode array turns them), so it is read from the object's rendering: opaque everywhere and in
# its fill colour (a pattern-filled mask is not).
MASK_FILL_SAMPLES = 4096  # a mask of more samples is not looked at (decoding one costs; dvips's are 1)


def paints_its_box(rendered: Pixels | None, fill: tuple[int, int, int, int]) -> bool:
    """Whether an image mask's rendering (FPDFImageObj_GetRenderedBitmap, RGBA) is its fill colour
    (0-255 RGBA, FPDFPageObj_GetFillColor) on every pixel, opaque (above)."""
    if rendered is None or rendered.size == 0 or rendered.ndim != 3 or rendered.shape[2] != 4 or fill[3] != 255:
        return False
    colour = np.array(fill[:3], np.int16)
    return bool((rendered[..., 3] == 255).all() and (np.abs(rendered[..., :3].astype(np.int16) - colour) <= 1).all())


def mask_fill(matrix: Matrix, fill: tuple[int, int, int, int], obj: int) -> Drawing | None:
    """An image mask that paints its whole box (`paints_its_box`) as the fill of the path around
    its unit square, drawn by `matrix` (unit square -> page space)."""
    a, b, c, d, e, f = matrix
    corners = [(e, f), (a + e, b + f), (a + c + e, b + d + f), (c + e, d + f)]
    traced = trace([(SEG_MOVE if k == 0 else SEG_LINE, x, y, k == 3) for k, (x, y) in enumerate(corners)], True)
    if traced is None:
        return None
    items, rect = traced
    return fill_drawing(items=items, rect=rect, even_odd=False, fill=(fill[0] / 255, fill[1] / 255, fill[2] / 255),
                        pattern=False, fill_opacity=1.0, obj=obj, soft_mask=False)


def add_stroke(out: list[Drawing], *, items: list[DrawingItem], rect: Box, color: Rgb | None, pattern: bool,
               stroke_opacity: float, width: float, dash: tuple[float, ...], dash_phase: float, cap: LineCap,
               obj: int) -> None:
    """A path's stroke onto `out`: its own drawing, or - when the drawing before it is the same
    path's fill with the same items - that fill made "fs" (its keys kept, the stroke's added).
    `color` None where it paints a `pattern`."""
    color = None if pattern else color
    prev = out[-1] if out else None
    if prev is not None and prev["type"] == "f" and prev["items"] == items:
        prev["color"] = color
        prev["stroke_pattern"] = pattern
        prev["stroke_opacity"] = stroke_opacity
        prev["width"] = width
        prev["dash"] = dash
        prev["dash_phase"] = dash_phase
        prev["cap"] = cap
        prev["type"] = "fs"
    else:
        out.append({"type": "s", "items": items, "rect": rect, "color": color, "stroke_pattern": pattern,
                    "stroke_opacity": stroke_opacity, "width": width, "dash": dash, "dash_phase": dash_phase, "cap": cap, "object": obj})


class ImageInfo(TypedDict):
    """An image or a shading. A shading paints its clip area and is reported on whole points,
    one pixel per point; an image's box is what its clips let show."""

    bbox: Box
    width: int
    height: int
    object: int                 # id
    digest: str                 # `image_digest` of an image's stream as stored; "" for a shading


def image_digest(raw: bytes) -> str:
    """What names an image's content within its document (`ImageInfo.digest`): a hash of its
    stream as the file stores it, so that every backend gives the same one without decoding it.
    Two [noframenumbering] frames with one title and one caption over two different pictures
    (example-image-a and -b, 400 x 300 px at one place) differed in nothing else a page said,
    and the second took the first for an overlay step of it (overlays2-5)."""
    return hashlib.blake2b(raw, digest_size=8).hexdigest()


class PageLink(TypedDict):
    bbox: Box
    page: int                   # an internal link's target page index


class UriLink(TypedDict):
    bbox: Box
    uri: str                    # an external link


Link = Union[PageLink, UriLink]  # every backend writes one of the two, never neither


class Metadata(TypedDict):
    title: str                  # "" when absent
    producer: str


# ---------------------------------------------------------------------- the contract


@runtime_checkable
class PdfPage(Protocol):
    index: int
    width: float
    height: float
    # Quarter turns clockwise by which the page's /Rotate shows its user space (`PageSpace.turn`):
    # what TeX laid out beside the page (b2snotes' carried notes, a second screen's halves) is
    # where it put it before the turn (notes.Upright).
    turn: int

    @property
    def rect(self) -> Box:
        """(0, 0, width, height)."""

    def objects(self) -> list[PageObject]:
        """All page objects in painting order, form XObject contents included (the forms
        themselves too, before their contents), each with its clip box. The list and the ids
        never change."""

    def object_bounds(self) -> list[Box]:
        """Each object's bounding box in page space, aligned with `objects()`: stroke widths
        included, a path's curves bounded by their extremes (not their control points)."""

    def set_active(self, objects: Sequence[int], active: bool) -> None:
        """Switch objects off (or on again) for `render`, `drawings` and `images`. Nothing is
        rewritten: the page is the same once they are on again."""

    def set_hairline(self, width: float) -> None:
        """From now on `render` draws every stroked path at least `width` points wide (page
        space); 0 draws each as the PDF says. A viewer draws no stroke thinner than one of its
        pixels: a picture rendered finer and shown smaller averages a thinner one away (pale,
        broken lines). Only `render` sees it: `drawings` and `object_bounds` keep the PDF's
        widths, and nothing is rewritten."""

    def chars(self) -> list[Char]:
        """The characters drawn on the page, in content order (a big operator's limits and
        accents in the order the content stream draws them, not reading order)."""

    def glyph_widths(self, requests: Sequence[tuple[int, str, float]]) -> list[float | None]:
        """For each (font_id, character, size): the advance of the font's default glyph for that
        character (its lowest character code), or None when the font has none."""

    def drawings(self) -> list[Drawing]:
        """Active path objects as drawings, in painting order, and the image masks that paint
        their whole box as the fill of that box (`mask_fill`)."""

    def images(self) -> list[ImageInfo]:
        """Active images and shadings, in painting order: no image mask `drawings` gives."""

    def embedded_image(self, obj: int) -> EmbeddedImage | None:
        """Everything the library knows about one image object (None for anything else)."""

    def links(self) -> list[Link]:
        """Link annotations with a target page or a URI."""

    def render(self, zoom: float, clip: Box | None, transparent: bool) -> Pixels:
        """uint8 pixels of the page (or of `clip`, page space; None: the whole page), `zoom` pixels
        per point, pixel bounds rounded outwards (`pixel_bounds`): h x w x 3 on white, or h x w x 4
        on a transparent ground if `transparent`. Annotations are drawn; inactive objects are not.
        Page space is the one of every other call: the page turned by its /Rotate (`PageSpace`,
        `render_matrix`).
        A backend that cannot draw (`renders(backend)` is False) raises PdfError; one that draws
        only some pages raises it for the others."""


@runtime_checkable
class PdfDocument(Protocol):
    path: Path | None

    def __len__(self) -> int: ...

    def __getitem__(self, index: int) -> PdfPage:
        """Page `index` (negative counts from the end); the same object each time, until
        `release(index)`."""

    def __iter__(self) -> Iterator[PdfPage]: ...

    def release(self, index: int) -> None:
        """Let page `index` go now: what the backend holds of it (PDFium's page, its text page and
        its render cache, the objects and paths read) is freed, and the page object handed out
        before is not to be used again (PDFium's raises PdfError); `self[index]` reads the page
        afresh. A page kept until `close` keeps its decoded images: 36 MB a page under a 2000 px
        background picture, 1.6 GB rendering a 100-page deck. A loop that visits each page once
        releases it when done with it; one that comes back to pages (extract.Reading: the notes'
        pass, then extract's) keeps them."""

    @property
    def metadata(self) -> Metadata:
        """The title and the producer, "" when absent."""

    def label(self, index: int) -> str:
        """The page label ("" when the document has none; possibly a raw <FEFF...> string)."""

    def named_dests(self) -> list[tuple[str, int]]:
        """(name, page index) of the named destinations; -1 for a deleted page."""

    def save(self, *, pages: Sequence[int] | None, boxes: Mapping[int, Box] | None) -> bytes:
        """A new PDF file: only `pages` (original indices, in document order; all when None),
        each page in `boxes` cut to that area (page space) as its media and crop box. The
        document itself is left as it is."""

    def close(self) -> None: ...


@runtime_checkable
class PdfBackend(Protocol):
    name: str

    def open(self, source: str | Path | bytes) -> PdfDocument:
        """A PDF file by path, or its bytes. Raises PdfError for anything unreadable."""


def renders(backend: PdfBackend) -> bool:
    """Whether a backend draws pages. One that does not says so with `renders = False` (the pure
    Python reader: extract and classify run on it; render, fidelity and the checks do not);
    `render` then raises PdfError where it cannot draw, and `EmbeddedImage.pixels`/`rendered` may be
    None."""
    return bool(getattr(backend, "renders", True))


# ---------------------------------------------------------------------- helpers every backend shares


STRETCHED = 1e-3  # a glyph matrix this much wider than tall (or narrower) is stretched across


def stretch_across(a: float, b: float, c: float, d: float) -> float:
    """How much wider than tall a glyph matrix [a b c d] draws: its baseline length over the size
    `chars` reports (the square root of its determinant). An included figure scaled wider than
    tall stretches its words (1.285 on real_third-year-talk-2017 p11), and a font's width for a
    glyph at that size is that much short of the advance drawn: 'A ttach' (the capital's ink
    reaching its advance, so its width was the font's, 0.18 em short). 1.0 for a square one."""
    det = math.sqrt(abs(a * d - b * c))
    stretch = math.hypot(a, b) / det if det > 0 else 1.0
    return stretch if abs(stretch - 1.0) > STRETCHED else 1.0


AXIS = 0.999  # a baseline direction this close to a page axis runs along it

# FPDFFont_GetGlyphWidth and FPDFFont_GetGlyphPath take a Unicode value and look a code up for it
# again (CharCodeFromUnicode: the first code the ToUnicode maps to it), so where a font draws
# several glyphs for one character they measure the first: LuaTeX writes an OpenType small capital
# r.sc with ToUnicode 'r', and with the lowercase r in the same subset Fira Sans Bold's r.sc
# (0.559 em) was given r's width (0.400), the gap after it 0.159 em ('Lear ning', 'shar ing ar e
# har d'). Over the test decks and every hunt PDF, a glyph's path and its ink (FPDFText_GetCharBox)
# share their left and right edges within 0.003 em where they are one glyph; two glyphs of one
# character stood 0.01 em apart or more (a FontAwesome star, a small-capital k 0.027).
GLYPH_MATCH = 0.005  # em


def drawn_width(space: PageSpace, path: Sequence[Point], origin: Point, font_size: float,
                matrix: tuple[float, float, float, float], ink: Box, size: float, width: float,
                loose: float) -> float:
    """The advance of a glyph whose ink reaches its loose box's far side, given the font's
    `width` for its Unicode (FPDFFont_GetGlyphWidth, stretched as drawn), its `loose` advance
    from the origin (`PageSpace.loose_advance`) and the path FPDFFont_GetGlyphPath gives for the
    Unicode (em units, points), drawn at the char's `origin` (PDF user space) in its font size and
    text matrix [a b c d]. Where that path has the char's ink (page space) on the left and the
    right, within GLYPH_MATCH of its `size`, it is the glyph drawn and `width` its advance. Else
    the font draws another glyph for the character, which no backend measures: the loose box,
    less what the measured glyph's ink reaches past its own advance (two glyphs of one letter
    overhang alike), and never under `width`. Over every such glyph in the hunt PDFs: small
    capitals and icons within 0.02 em of their advance (r.sc 0.562 for 0.559, where the loose box
    alone took Alegreya's second f, whose hook overhangs 0.12 em, 0.454 em for 0.330 and 'of the'
    read 'ofthe'; the measured f's overhang keeps it at its width, 0.300)."""
    if width_on_ink(space, path, origin, font_size, matrix, ink, size, width) is not None:
        return width
    overhang = glyph_reach(space, path, origin, font_size, matrix)[1] - (space.point(origin[0], origin[1])[0] + width)
    return max(width, loose - max(overhang, 0.0))


def glyph_reach(space: PageSpace, path: Sequence[Point], origin: Point, font_size: float,
                matrix: tuple[float, float, float, float]) -> tuple[float, float]:
    """The page-space x extent (left, right) of a glyph's path (FPDFFont_GetGlyphPath's points,
    em units) drawn at `origin` (PDF user space) in its font size and text matrix [a b c d]."""
    a, b, c, d = matrix
    ox, oy = origin
    xs = [space.point(ox + font_size * (a * px + c * py), oy + font_size * (b * px + d * py))[0] for px, py in path]
    return min(xs), max(xs)


# /ActualText (PDFium's PreMarkedContent): where a text object's marked content says the text it
# shows, the text page gives that text instead of its glyphs' - one char per UTF-16 unit, all at
# the object's origin, with no character code, their boxes (loose and ink alike) cutting the
# object's rectangle, its ink, into equal slices. cairo's print to PDF (pdftocairo -pdf) puts each
# ligature in a second Type 1 subset with codes 0..2 and its letters in /Span <</ActualText (ffi)>>:
# 'f', 'f', 'i' at one origin, each a third of the glyph's ink. Merged as one glyph (a ligature),
# the advance was the loose box of a slice, or FPDFFont_GetGlyphWidth for 'f', which the subset
# has no code for (the miss is code 0's width: 5.44 pt for the ffi's 8.87), and the 3.4 pt left
# before the next letter read as a word space ('traffi c in the offi ce'). Such chars take no font
# width by their Unicode; their loose boxes are joined with the origin (`with_origin`) and the
# merged glyph's advance runs to the far side of every slice (7.99 pt there: the glyph's right
# bearing short of its advance), or is the font's width for the ligature's presentation form
# (U+FB03, which cairo's ToUnicode maps the code to) where that glyph's path lies on the slices'
# ink (`width_on_ink`): 8.84 pt, the next letter's origin.


def actual_text(marks: Sequence[Mark]) -> bool:
    """Whether a text object's chars are its marked content's /ActualText (above): the last
    /ActualText of its marks is not empty (an object after the first of its sequence gives no
    chars at all)."""
    texts = [params["ActualText"] for _, params in marks if "ActualText" in params]
    return bool(texts) and texts[-1] != ""


def with_origin(loose: Box, origin: Point) -> Box:
    """A loose box (PDF user space) joined with its char's origin: an /ActualText char's is its
    slice of the object's ink, which starts at the glyph's left bearing."""
    return min(loose[0], origin[0]), min(loose[1], origin[1]), max(loose[2], origin[0]), max(loose[3], origin[1])


def width_on_ink(space: PageSpace, path: Sequence[Point], origin: Point, font_size: float,
                 matrix: tuple[float, float, float, float], ink: Box, size: float, width: float) -> float | None:
    """The font's `width` for a glyph whose path (FPDFFont_GetGlyphPath's, `glyph_reach`) has
    the drawn `ink` (page space) on the left and the right within GLYPH_MATCH of its `size`: the
    glyph drawn is that one. None for another glyph or none."""
    if not path:
        return None
    left, right = glyph_reach(space, path, origin, font_size, matrix)
    tol = GLYPH_MATCH * size
    return width if abs(left - ink[0]) <= tol and abs(right - ink[2]) <= tol else None


# Scripts whose letters join their neighbours, so a glyph drawn is a contextual form (Unicode's
# ArabicShaping.txt joining types, block by block): Arabic with its supplements, extensions and
# presentation forms, Syriac, N'Ko, Mandaic, Mongolian, Phags-pa (not Thaana or Samaritan between
# them, which do not join). Inclusive ranges of the BMP: the text page reports a character beyond
# it as two UTF-16 halves, which name no script on their own.
JOINING_SCRIPTS = ((0x0600, 0x077F), (0x07C0, 0x07FF), (0x0840, 0x08FF), (0x1800, 0x18AF), (0xA840, 0xA87F),
                   (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


def joins(u: int) -> bool:
    """Whether code point u is a letter (or mark) of a joining script. Its glyph on the page is
    the form its neighbours ask for (a medial yeh, a lam-alef), which a font's width for u - the
    isolated form's - does not measure: a medial ي drawn 3.5 pt wide was given 10.91 (DejaVu Sans
    under LuaTeX), so an Arabic line's letters overlapped and gapped."""
    return any(lo <= u <= hi for lo, hi in JOINING_SCRIPTS)


def char_box(ox: float, oy: float, ux: float, uy: float, advance: float, size: float, ascent: float,
             descent: float) -> Box:
    vx, vy = uy, -ux  # "up" in glyph space
    xs: list[float] = []
    ys: list[float] = []
    for along in (0.0, advance):
        for up in (ascent * size, descent * size):
            xs.append(ox + ux * along + vx * up)
            ys.append(oy + uy * along + vy * up)
    return min(xs), min(ys), max(xs), max(ys)


def box_union(a: Box, b: Box) -> Box:
    """The box around both (a ligature's `Char.ink`: each of its characters gives its glyph's)."""
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def cff_font_bbox(data: bytes) -> Box | None:
    """FontBBox from the top DICT of a bare CFF font program (FontFile3/Type1C); None when the
    program is cut short or its FontBBox has fewer than four numbers."""
    try:
        pos = data[2]

        def index(pos: int) -> tuple[list[bytes], int]:  # -> (entries, position after the INDEX)
            count = int.from_bytes(data[pos:pos + 2], "big")
            if count == 0:
                return [], pos + 2
            size = data[pos + 2]
            offsets = [int.from_bytes(data[pos + 3 + i * size:pos + 3 + (i + 1) * size], "big") for i in range(count + 1)]
            base = pos + 2 + (count + 1) * size
            return [data[base + offsets[i]:base + offsets[i + 1]] for i in range(count)], base + offsets[-1]

        _, pos = index(pos)  # names
        tops, _ = index(pos)
        d, i = tops[0], 0
        operands: list[float] = []
        while i < len(d):
            b0 = d[i]
            if b0 <= 21:  # operator
                if b0 == 5:
                    if len(operands) < 4:
                        return None
                    return operands[0], operands[1], operands[2], operands[3]
                i += 2 if b0 == 12 else 1
                operands = []
            elif b0 == 28:
                operands.append(int.from_bytes(d[i + 1:i + 3], "big", signed=True)); i += 3
            elif b0 == 29:
                operands.append(int.from_bytes(d[i + 1:i + 5], "big", signed=True)); i += 5
            elif b0 == 30:  # real: nibbles up to 0xf
                i += 1
                while not (d[i] & 0x0F == 0x0F or d[i] >> 4 == 0x0F):
                    i += 1
                operands.append(0.0); i += 1
            elif b0 <= 246:
                operands.append(b0 - 139); i += 1
            elif b0 <= 250:
                operands.append((b0 - 247) * 256 + d[i + 1] + 108); i += 2
            else:
                operands.append(-(b0 - 251) * 256 - d[i + 1] - 108); i += 2
        return 0, 0, 0, 0  # not given: the default
    except (IndexError, ValueError):
        return None


def font_metrics(ascent: float, descent: float, program: bytes) -> tuple[float, float]:
    """A font's ascent and descent (em) as Char carries them, from what the font reports and its
    program: the rules every backend applies the same way."""
    bbox = cff_font_bbox(program) if program[:1] == b"\x01" else None
    if bbox and abs(ascent - bbox[3] / 1000) < 1e-3 and abs(descent - bbox[1] / 1000) < 1e-3 \
            and ascent - descent > 1.6:
        # Metrics from the bounding box of a math font (xdvipdfmx: CMSY, CMEX) would give every
        # glyph a box reaching far below the line; MuPDF uses its defaults there.
        ascent, descent = 0.8, -0.2
    if ascent < 1e-3 or ascent == descent:     # (a font may say ascent = descent: no height at all)
        ascent, descent = 0.9, -0.1
    if ascent - descent < 1:
        total = ascent - descent
        ascent, descent = ascent / total, descent / total
    return ascent, descent


PFB_SEGMENT = b"\x80\x01"  # a .pfb file's first segment header: its 6 bytes stand before the clear text
TYPE1_ENCODED = re.compile(rb"dup\s+(\d+)\s*/([^\s/\[\]{}()<>%]+)\s+put")


def type1_encoding(program: bytes) -> dict[int, str]:
    """A Type 1 font program's own encoding, code -> glyph name, read from its clear text
    (`/Encoding 256 array ... dup 73 /trianglerightsld put ... readonly def`); empty for another
    kind of program and for one encoded by StandardEncoding (what TeX writes into a font the
    PDF re-encodes with /Differences)."""
    start = len(PFB_SEGMENT) + 4 if program[:2] == PFB_SEGMENT else 0
    if program[start:start + 2] != b"%!":
        return {}
    end = program.find(b"eexec", start)
    clear = program[start:end if end >= 0 else len(program)]
    at = clear.find(b"/Encoding")
    if at < 0 or clear[at + 9:at + 40].split()[:1] == [b"StandardEncoding"]:
        return {}
    return {int(code): name.decode("latin-1") for code, name in TYPE1_ENCODED.findall(clear, at)
            if int(code) < 256}


def glyph_texts(program: bytes) -> dict[int, str]:
    """Text for the codes of a Type 1 font whose glyph names PDFium's lookup (FreeType's psnames:
    the Adobe Glyph List) misses, by TeX Live's glyphtounicode.tex (`tex_glyph_names`), code ->
    text. pdfTeX writes those names into every Type 1 font's ToUnicode (\\pdfgentounicode), LuaTeX
    writes no ToUnicode: its MSAM10's trianglerightsld, beamer's ▶ item bullet, and
    greaterorequalslant (⩾) read as U+FFFD, the bullets lost and every ⩾ a formula hole. A backend
    reads a char with no Unicode (a map error) of a font with this table as its text."""
    return {code: TEX_GLYPHS[name] for code, name in type1_encoding(program).items() if name in TEX_GLYPHS}


def encoded_texts(program: bytes) -> dict[int, str]:
    """Text for every code of a Type 1 font program's own encoding by its glyph's name: the Adobe
    Glyph List as FreeType's psnames reads it (`sfnt.ps_unicode_value`, `ff` U+FB00, `uniFF1A`),
    else TeX Live's glyphtounicode (`TEX_GLYPHS`), code -> text; codes whose name neither knows
    stay out (`unread_text`)."""
    # (here, not at the top: bidi reads this module and must not load the pure reader's tables)
    from .pure.sfnt import VARIANT_BIT, ps_unicode_value
    out: dict[int, str] = {}
    for code, name in type1_encoding(program).items():
        value = ps_unicode_value(name) & ~VARIANT_BIT
        text = chr(value) if 0 < value < 0x110000 else TEX_GLYPHS.get(name)
        if text is not None:
            out[code] = text
    return out


def is_control(c: str) -> bool:
    """Whether c is a control character (Unicode's Cc: C0, DEL, C1, a set fixed for good). A drawn
    glyph's ToUnicode never means one, tab and line ends included: the text page's own line
    breaks and spaces are generated chars, which the backends skip before asking. OT1 sets
    Γ, Ψ, Ω, fl at codes 0, 9, 10, 13: through mutool, Ψ and Ω read as a tab and a line end
    (turned into em spaces, the letters gone without a word) and fl as U+000D ('Work\\row')."""
    u = ord(c)
    return u < 0x20 or 0x7F <= u <= 0x9F


# Where Unicode assigns nothing, fixed, so the reading does not hang on the running Python's
# unicodedata (3.10's is Unicode 13: CJK Extension H, Kawi, every emoji since were Cn there): past
# CJK Extension J, plane 3's last block in Unicode 17.0 (U+323B0-3347F), through plane 13 (planes
# 4-13 hold nothing and the roadmap puts nothing there). A later Unicode that assigns more of
# plane 3 moves UNASSIGNED_FROM.
UNASSIGNED_FROM = 0x33480
UNASSIGNED_TO = 0xDFFFF


def is_text(c: str) -> bool:
    """Whether a character a font's ToUnicode gives is one of text: not a control character
    (`is_control`), a code point Unicode has assigned nothing at for good (UNASSIGNED_FROM to
    UNASSIGNED_TO) nor a noncharacter (U+FDD0-FDEF, the last two of every plane). The rest is
    text whatever this Python's unicodedata says, so a character newer than its tables stays;
    private use too (icon fonts and STIX 1.x set their glyphs there, `stix_calligraphic`)."""
    u = ord(c)
    return not (is_control(c) or UNASSIGNED_FROM <= u <= UNASSIGNED_TO or 0xFDD0 <= u <= 0xFDEF
                or u & 0xFFFE == 0xFFFE)


def unread_text(c: str, font: str, codes: Mapping[int, str]) -> str:
    """The text of a char that a font of base name `font` (subset prefix dropped) gave as no text
    (`is_text`), its other characters kept; `codes` is `encoded_texts` of its program. A code
    point the font's cmap also maps the glyph from (`FONT_ALIASES`) is that character: xdvipdfmx
    reversed WenQuanYi Zen Hei Mono's cmap into U+3AE7E for xeCJK's ：, U+3AE70 for ，, every
    slide junk and tofu in Slides (cjk20: 120 junk_text). A control character is the font's
    code, written as its Unicode by a tool that lost the glyph names (mutool's re-encoding of
    pdflatex's Type 1 fonts: ToUnicode <0002> <000E> for CMSS10's ffi, `tra\\x0ec` for traffic,
    U+0019 for CMSY10's approxequal ≈): the text of that code's glyph in the program's own
    encoding. Anything else is U+FFFD, a char with no Unicode, which classify knows (a hole
    showing its glyph). A Type 3 font's codes are its text (`type3`): the backends do not ask."""
    aliases = FONT_ALIASES.get(font, {})
    out: list[str] = []
    for ch in c:
        if is_text(ch):
            out.append(ch)
        elif ord(ch) in aliases:
            out.append(aliases[ord(ch)])
        elif is_control(ch) and ord(ch) in codes:
            out.append(codes[ord(ch)])
        else:
            out.append("\ufffd")
    return "".join(out)


# Computer Modern's slot 32: the stroke OT1 draws over l and L for ł and Ł (\l = \@xxxii l,
# \L = \hss\@xxxii L), a glyph with no Unicode.
STROKE_GLYPH = "suppress"


def draws_stroke(program: bytes) -> bool:
    """Whether a Type 1 font program's code 32 is Computer Modern's Polish stroke (STROKE_GLYPH)."""
    return type1_encoding(program).get(32) == STROKE_GLYPH


def dropped_stroke(after: Char, at: Point) -> Char | None:
    """The stroke glyph PDFium's text page dropped before `after`, a char of a font that
    `draws_stroke`, where a generated space at `at` stands in its place; None when the space is
    a word space. With no Unicode the stroke reads as its code, U+0020, and the text page keeps
    one space of two: after a word space ('and \\L ukasz') the stroke went, the generated space
    stayed at its origin, and Ł read as L. A word space lies at the origin of the glyph after it;
    the stroke's lies past the L's it overprints (169.80 against 169.58 in CMSS10 at 10.91 pt).
    The char is the stroke as the text page gives one it keeps (ł's): U+FFFD of its letter's
    font, here with no advance or ink of its own (PDFium measured none)."""
    if after.dir != (1.0, 0.0) or abs(after.origin[1] - at[1]) > 0.01 or after.origin[0] >= at[0] - 0.001:
        return None
    x, y = at
    return Char(c="�", font=after.font, size=after.size, color=after.color, alpha=after.alpha, origin=at,
                box=char_box(x, y, 1.0, 0.0, 0.0, after.size, after.ascent, after.descent), dir=after.dir,
                obj=after.obj, font_id=after.font_id, advance=0.0, synthetic=False, ascent=after.ascent,
                descent=after.descent, exact_advance=True, ink=(x, y, x, y))


def pixel_bounds(zoom: float, box: Box) -> tuple[int, int, int, int]:
    """The pixels `render` covers for a box: (ix0, iy0, width, height), rounded outwards."""
    x0, y0, x1, y1 = box
    ix0, iy0 = math.floor(x0 * zoom + 0.001), math.floor(y0 * zoom + 0.001)
    ix1, iy1 = math.ceil(x1 * zoom - 0.001), math.ceil(y1 * zoom - 0.001)
    return ix0, iy0, max(1, ix1 - ix0), max(1, iy1 - iy0)


def render_matrix(zoom: float, ix0: int, iy0: int) -> Matrix:
    """The FS_MATRIX for FPDF_RenderPageBitmapWithMatrix that draws the page in *our* page space
    (`PageSpace`: y down, the crop box as a viewer shows it), `zoom` pixels per point, pixel
    (ix0, iy0) at the origin. PDFium puts the page's display matrix first, and that one is our
    page space already: the crop box turned by /Rotate, its sides swapped on a quarter turn
    (CPDF_Page::GetDisplayMatrix, `pure.render.display_matrix`). While page space was unturned,
    this undid the turn; now a render shows the page the way every other call speaks of it.
    The backends hand the same numbers to PDFium (the pure renderer then composes them as PDFium
    does, in float32)."""
    return zoom, 0.0, 0.0, zoom, float(-ix0), float(-iy0)


def quarter_turns(rotate: float) -> int:
    """A page's /Rotate as PDFium folds it (CPDF_Page::GetPageRotation: C integer division and
    remainder): quarter turns clockwise, 0-3; 45 is 0, -90 and 270 are 3, 450 is 1."""
    quarters = math.trunc(rotate / 90) if math.isfinite(rotate) else 0
    turn = int(math.fmod(quarters, 4))
    return turn + 4 if turn < 0 else turn


@dataclass(frozen=True, kw_only=True)
class PageSpace:
    """Page space as the contract speaks it: points from the top left corner of the page as a
    viewer shows it, y down - the crop box (`left`, `bottom`, `right`, `top`, PDF user space,
    y up) turned `turn` quarter turns clockwise by its /Rotate. A landscape slide stored as a
    portrait page and /Rotate 90 (pdflscape, `qpdf --rotate`, pdftk, a viewer's "rotate pages")
    was read upright in its portrait box: a portrait deck of -90 degree lines, its lists lost and
    a block's words a reversed picture, while an upright page turned by /Rotate 90 came out
    upright. Every coordinate a backend answers goes through here (`to_page`, `point`, `box`,
    `direction`), and what it writes back (`save`'s boxes) through `user_box`. Each turn is
    written out, never composed from the unturned one, so that an unturned page gives the very
    numbers it gave before (no 0 * x terms, no -0.0)."""

    left: float
    bottom: float
    right: float
    top: float
    turn: int   # quarter turns clockwise, 0-3 (`quarter_turns`)

    @property
    def width(self) -> float:
        return self.top - self.bottom if self.turn % 2 else self.right - self.left

    @property
    def height(self) -> float:
        return self.right - self.left if self.turn % 2 else self.top - self.bottom

    @property
    def to_page(self) -> Matrix:
        """PDF user space -> page space."""
        left, bottom, right, top = self.left, self.bottom, self.right, self.top
        if self.turn == 1:      # (x, y) -> (y - bottom, x - left)
            return 0.0, 1.0, 1.0, 0.0, -bottom, -left
        if self.turn == 2:      # (right - x, y - bottom)
            return -1.0, 0.0, 0.0, 1.0, right, -bottom
        if self.turn == 3:      # (top - y, right - x)
            return 0.0, -1.0, -1.0, 0.0, top, right
        return 1.0, 0.0, 0.0, -1.0, -left, top

    def point(self, x: float, y: float) -> Point:
        """A point of PDF user space in page space."""
        if self.turn == 1:
            return y - self.bottom, x - self.left
        if self.turn == 2:
            return self.right - x, y - self.bottom
        if self.turn == 3:
            return self.top - y, self.right - x
        return x - self.left, self.top - y

    def box(self, left: float, bottom: float, right: float, top: float) -> Box:
        """A rectangle of PDF user space (normalised) in page space, normalised."""
        if self.turn == 1:
            return bottom - self.bottom, left - self.left, top - self.bottom, right - self.left
        if self.turn == 2:
            return self.right - right, bottom - self.bottom, self.right - left, top - self.bottom
        if self.turn == 3:
            return self.top - top, self.right - right, self.top - bottom, self.right - left
        return left - self.left, self.top - top, right - self.left, self.top - bottom

    def direction(self, a: float, b: float) -> Point:
        """The unit page-space direction of a user-space vector (a, b) (a text matrix's baseline)."""
        norm = math.hypot(a, b) or 1.0
        if self.turn == 1:
            return b / norm, a / norm
        if self.turn == 2:
            return -a / norm, b / norm
        if self.turn == 3:
            return -b / norm, -a / norm
        return a / norm, -b / norm

    def ends_together(self, ink: Box, loose: Box) -> bool:
        """Whether a glyph's ink (FPDFText_GetCharBox) reaches the far side of its loose box
        (FPDFText_GetLooseCharBox) along a baseline running left to right on the page: both PDF
        user space (left, bottom, right, top), within 0.01 pt. Where it does, the loose box is the
        ink's and the font's width is the advance (pdfium_backend.chars)."""
        if self.turn == 1:
            return ink[3] >= loose[3] - 0.01
        if self.turn == 2:
            return ink[0] <= loose[0] + 0.01
        if self.turn == 3:
            return ink[1] <= loose[1] + 0.01
        return ink[2] >= loose[2] - 0.01

    def loose_advance(self, loose: Box, origin: Point, direction: Point, ink: Box) -> float:
        """A glyph's advance as its loose box (FPDFText_GetLooseCharBox, PDF user space) gives
        it, along its baseline `direction` from its `origin` (page space; `ink` its page-space
        FPDFText_GetCharBox). The loose box is the advance from the origin joined with the ink,
        so where the ink starts before the origin the box does too: an italic y's tail, 0.98 pt
        left of its origin in Alegreya Italic at 10.91 pt, made its advance 5.76 pt for 4.78 and
        the word space after it 0.079 em ('Everyexpert gets manytokens, byanyrule'). There, on a
        baseline along a page axis, it runs from the origin to the box's far side. Elsewhere it
        is the box's extent along the baseline: page space's quarter turn swaps the sides and the
        direction's components alike (a sloped glyph's is its upright box's, `classify_turned`)."""
        ux, uy = direction
        l, b, r, t = loose
        if max(abs(ux), abs(uy)) > AXIS:
            x0, y0, x1, y1 = self.box(l, b, r, t)
            ox, oy = origin
            if ux > AXIS and x0 < ox and ink[0] <= x0 + 0.01:
                return x1 - ox
            if ux < -AXIS and x1 > ox and ink[2] >= x1 - 0.01:
                return ox - x0
            if uy > AXIS and y0 < oy and ink[1] <= y0 + 0.01:
                return y1 - oy
            if uy < -AXIS and y1 > oy and ink[3] >= y1 - 0.01:
                return oy - y0
        return abs((r - l) * ux) + abs((t - b) * uy) if self.turn % 2 == 0 else abs((t - b) * ux) + abs((r - l) * uy)

    def user_box(self, box: Box) -> Box:
        """A page-space box as the PDF user-space rectangle (left, bottom, right, top) that shows
        it: `box`'s inverse, for what a backend writes back (`PdfDocument.save`'s boxes)."""
        x0, y0, x1, y1 = box
        if self.turn == 1:
            return self.left + y0, self.bottom + x0, self.left + y1, self.bottom + x1
        if self.turn == 2:
            return self.right - x1, self.bottom + y0, self.right - x0, self.bottom + y1
        if self.turn == 3:
            return self.right - y1, self.top - x1, self.right - y0, self.top - x0
        return self.left + x0, self.top - y1, self.left + x1, self.top - y0

    def shown(self, pixels: Pixels) -> Pixels:
        """Pixels drawn in PDF user space's orientation (top row = largest y) as the page shows
        them: turned `turn` quarter turns clockwise."""
        return pixels if self.turn == 0 else np.ascontiguousarray(np.rot90(pixels, -self.turn))


def join_surrogates(s: str) -> str:
    """A character outside the BMP (an emoji, a mathematical alphanumeric letter) comes back from
    a UTF-16 text layer as its two surrogates. Join them into the character itself - lone
    surrogates cannot be encoded as UTF-8 and would break every JSON file downstream."""
    try:
        return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le")
    except UnicodeDecodeError:  # a surrogate without its partner: no character at all
        return "".join(chr(0xFFFD) if "\ud800" <= u <= "\udfff" else u for u in s)


def mul(m: Matrix, n: Matrix) -> Matrix:
    """m then n (PDF row-vector convention: [a b c d e f])."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D, e * A + f * C + E, e * B + f * D + F)


def transform_box(box: Box, m: Matrix) -> Box:
    x0, y0, x1, y1 = box
    pts = [(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x in (x0, x1) for y in (y0, y1)]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


# How far a box may reach past its clip and count as whole: clip boxes are float32 points, and a
# clip drawn around a box (pgf's bounding box, a form's /BBox) meets it within a rounding.
CLIP_SLACK = 0.5  # pt


def clip_cuts(box: Box, clip: Box | None) -> bool:
    """Whether `clip` (`PageObject.clip`) cuts `box` (the object's, page space): some of the box
    lies outside it by more than CLIP_SLACK."""
    return clip is not None and not (clip[0] <= box[0] + CLIP_SLACK and clip[1] <= box[1] + CLIP_SLACK
                                     and clip[2] >= box[2] - CLIP_SLACK and clip[3] >= box[3] - CLIP_SLACK)


def clipped_box(box: Box, clip: Box) -> Box | None:
    """What of `box` the clip's box lets show; None when nothing does: an empty clip, or one beside
    the box. (A clip path is known by its box only: what shows may be less. A line along an axis has
    a box of no width, which shows.)"""
    if clip[2] <= clip[0] or clip[3] <= clip[1]:
        return None
    x0, y0, x1, y1 = max(box[0], clip[0]), max(box[1], clip[1]), min(box[2], clip[2]), min(box[3], clip[3])
    return (x0, y0, x1, y1) if x1 >= x0 and y1 >= y0 else None


# What `_commands` makes of a path's segments, told apart by their first element.
_Move = tuple[Literal["m"], Point]
_LineTo = tuple[Literal["l"], Point]
_CurveTo = tuple[Literal["c"], Point, Point, Point]
_Close = tuple[Literal["h"]]
_Command = Union[_Move, _LineTo, _CurveTo, _Close]


def _commands(segments: Sequence[Segment]) -> list[_Command]:
    """Path segments (kind, x, y, closes) as move / line / curve / close commands. A subpath is
    closed with a line back to its start carrying the close flag; that line is the close itself.
    Degenerate curves become lines and lines that go nowhere are dropped."""
    out: list[_Command] = []
    start: Point | None = None
    current: Point | None = None
    bezier: list[Point] = []
    for kind, x, y, closes in segments:
        p = (x, y)
        if kind == SEG_MOVE:
            if out and out[-1][0] == "m":
                out.pop()
            out.append(("m", p))
            start = current = p
            bezier = []
            continue
        if kind == SEG_BEZIER:
            bezier.append(p)
            if len(bezier) < 3:
                continue
            p1, p2, p3 = bezier
            bezier = []
            if current is not None and ((current == p1 and (p2 == p3 or p1 == p2)) or (p2 == p3 and p1 == p2)):
                kind = SEG_LINE
            else:
                out.append(("c", p1, p2, p3))
                current = p3
                if closes:
                    out.append(("h",))
                    current = start
                continue
        if closes and p == start:
            if not (out and out[-1][0] == "h"):
                out.append(("h",))
            current = start
            continue
        if p == current and out and out[-1][0] != "m":
            if closes:
                out.append(("h",))
                current = start
            continue
        out.append(("l", p))
        current = p
        if closes:
            out.append(("h",))
            current = start
    return out


def _bezier(u: float, t: float, a: float, b: float, c: float, d: float) -> float:
    """One coordinate of a cubic Bézier curve at t (u = 1 - t)."""
    return u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * d


def curve_extremes(p0: Point, p1: Point, p2: Point, p3: Point) -> list[Point]:
    """The points bounding a cubic Bézier curve: its ends and where it turns in x or y. (Its
    control points can lie far outside: a curved arrow's reach up into the frame title.)"""
    out = [p3]
    for k in (0, 1):
        a = -p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]
        b = 2 * (p0[k] - 2 * p1[k] + p2[k])
        c = p1[k] - p0[k]
        roots: list[float]
        if abs(a) < 1e-9:
            roots = [-c / b] if abs(b) > 1e-9 else []
        else:
            disc = b * b - 4 * a * c
            roots = [(-b + s * math.sqrt(disc)) / (2 * a) for s in (1, -1)] if disc >= 0 else []
        for t in roots:
            if 0 < t < 1:
                u = 1 - t
                out.append((_bezier(u, t, p0[0], p1[0], p2[0], p3[0]), _bezier(u, t, p0[1], p1[1], p2[1], p3[1])))
    return out


def _grown(rect: Box | None, p: Point) -> Box:
    """`rect` grown to take in `p` (the point itself when there is no rect yet)."""
    if rect is None:
        return p[0], p[1], p[0], p[1]
    return min(rect[0], p[0]), min(rect[1], p[1]), max(rect[2], p[0]), max(rect[3], p[1])


def trace(segments: Sequence[Segment], filled: bool) -> tuple[list[DrawingItem], Box] | None:
    """Path items and the bounding box of their points, for one way of painting the path, from
    segments (SEG_* kind, x, y, closes) in page space. None for a path with nothing to draw."""
    items: list[DrawingItem] = []
    rect: Box | None = None
    first = last = (0.0, 0.0)
    have_move = False
    lines: list[LineItem] = []  # the lines drawn one after another since the last move, curve, close or quad

    for cmd in _commands(segments):
        if cmd[0] == "m":
            last = first = cmd[1]
            if rect is None:
                rect = _grown(rect, last)
            have_move = True
            lines = []
        elif cmd[0] == "l":
            p = cmd[1]
            # (and where the line starts: after a second move, the start is in no earlier item -
            # a battery's long plate drawn after its short one lost its far end from the box)
            rect = _grown(_grown(rect, last), p)
            line: LineItem = ("l", last, p)
            items.append(line)
            lines.append(line)
            last = p
            if len(lines) == 4 and not filled and _to_quad(items, lines):
                lines = []
        elif cmd[0] == "c":
            _, c1, c2, to = cmd
            lines = []
            for q in [last, *curve_extremes(last, c1, c2, to)]:
                rect = _grown(rect, q)
            items.append(("c", last, c1, c2, to))
            last = to
        elif cmd[0] == "h":
            closed = lines
            lines = []
            if len(closed) == 3 and _to_rect(items, closed):
                continue
            if have_move and last != first:
                items.append(("l", last, first))
                last = first
            have_move = False
        else:
            assert_never(cmd)
    if not items or rect is None:  # (a path with items has a rect: its first move is in it)
        return None
    return items, rect


def _to_rect(items: list[DrawingItem], lines: Sequence[LineItem]) -> bool:
    """The last three lines (`lines`, the last three items) plus the closing line form an
    axis-aligned rectangle drawn the way the PDF `re` operator draws one (horizontal edge first):
    one "re" item. Rectangles drawn as explicit lines starting with a vertical edge (PGF's) stay
    four lines."""
    (_, p0, p1), (_, _, p2), (_, _, p3) = lines
    if not (p0[1] == p1[1] and p1[0] == p2[0] and p2[1] == p3[1] and p3[0] == p0[0]):
        return False
    xs, ys = [p0[0], p2[0]], [p0[1], p2[1]]
    del items[-3:]
    items.append(("re", (min(xs), min(ys), max(xs), max(ys))))
    return True


def _to_quad(items: list[DrawingItem], lines: Sequence[LineItem]) -> bool:
    """Four lines of a stroked path (`lines`, the last four items) that end where they started:
    one "qu" item."""
    if lines[-1][2] != lines[0][1]:
        return False
    del items[-4:]
    items.append(("qu", (lines[0][1], lines[1][1], lines[2][1], lines[3][1])))
    return True
