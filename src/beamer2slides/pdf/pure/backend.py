"""The pure Python backend: api.py's contract over syntax/document/content/fonts/textpage.

It answers what `pdfium_backend` answers, call for call, from the same rules (each method names
the PDFium calls it stands in for); `docs/pdf-from-scratch.md` has the measurements. Rendering is
being ported (render.py, raster.py: PDFium's AGG renderer, pixel for pixel): pages of paths, clips
and forms draw exactly, anything else raises PdfError, so `renders` stays False until a beamer page
draws; `embedded_image` gives the stream and its dictionary's facts but no pixels. So extract and
classify run on it; render, fidelity and the checks need a backend that draws.

Needs nothing but the standard library, numpy (the api's types) and - for glyph boxes read from
embedded font programs - fontTools."""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Iterator, Mapping, Sequence

import numpy as np

from ...arrays import Pixels, RGBA
from ..api import (COLOR_SPACES, LIGATURES, NO_OBJECT, OBJ_IMAGE, OBJ_PATH, OBJ_SHADING, Box, Char,
                   EmbeddedImage, Link, PageLink, PageObject, PdfError, UriLink, box_union, char_box, font_metrics,
                   glyph_texts, is_text, join_surrogates, joins, mul, pixel_bounds, render_matrix, stretch_across, trace,
                   transform_box)
from ..api import Drawing, ImageInfo, Matrix, Metadata, Point, Rgb, Segment, add_stroke, draws_stroke, dropped_stroke
from ..api import AXIS, PageSpace, actual_text, fill_drawing, drawn_width, image_digest, line_cap, quarter_turns
from ..api import MASK_FILL_SAMPLES, encoded_texts, mask_fill, paints_its_box, unread_text, width_on_ink, with_origin
from .content import FontCache, Parser, PObj
from .fonts import Font
from .optional import Layers, layers_off
from .painted import Painted, grouped_alpha, names_patterns, painted
from .render import render_page
from . import navigation
from .document import PdfFile, read, write_file
from .filters import ABBREVIATIONS, decode
from .syntax import InlineImage, Name, PdfDict, PdfObject, Stream, String, float32
from .textpage import GENERATED, HYPHEN, NOT_UNICODE, TextPage

if TYPE_CHECKING:
    from .render_image import ImageCache

_CS_ABBREVIATIONS = {"G": "DeviceGray", "RGB": "DeviceRGB", "CMYK": "DeviceCMYK", "I": "Indexed"}
_CS_CODES = {name: code for code, name in COLOR_SPACES.items()}


@dataclass(frozen=True, kw_only=True)
class FontInfo:
    """What chars reads of a font once per page, as pdfium_backend._FontInfo: its page-local id,
    base name, api.font_metrics, api.glyph_texts, api.encoded_texts and api.draws_stroke."""

    font_id: int
    name: str
    ascent: float
    descent: float
    texts: Mapping[int, str]
    codes: Mapping[int, str]
    stroke: bool


NO_FONT = FontInfo(font_id=-1, name="", ascent=0.9, descent=-0.1, texts={}, codes={}, stroke=False)


def _direction_r2l(pdf: PdfFile) -> bool:
    """CPDF_ViewerPreferences::IsDirectionR2L: the catalog's /ViewerPreferences dictionary has
    /Direction R2L (GetByteStringFor: a name or a string)."""
    prefs = navigation.dict_for(pdf, pdf.catalog, "ViewerPreferences")
    if not prefs:
        return False
    d = pdf.resolve(prefs.get("Direction"))
    return (str(d) if isinstance(d, Name) else bytes(d).decode("latin-1") if isinstance(d, String)
            else "") == "R2L"


def _rgb(color: int | None) -> Rgb | None:
    """0xRRGGBB as 0-1 RGB."""
    if color is None:
        return None
    return ((color >> 16) & 0xFF) / 255, ((color >> 8) & 0xFF) / 255, (color & 0xFF) / 255


def _alpha255(a: float) -> int:
    """FXSYS_GetUnsignedAlpha."""
    return int(min(max(a, 0.0), 1.0) * 255 + 0.5)


def _intersect(box: Box, clip: Box) -> Box:
    return max(box[0], clip[0]), max(box[1], clip[1]), min(box[2], clip[2]), min(box[3], clip[3])


def _rect(pdf: PdfFile, value: PdfObject) -> Box | None:
    """A four-number array as a normalised box, or None."""
    v = pdf.resolve(value)
    if not isinstance(v, list) or len(v) != 4:
        return None
    numbers: list[float] = []
    for x in v:
        n = pdf.resolve(x)
        if not isinstance(n, (int, float)):
            return None
        numbers.append(float(n))
    x0, y0, x1, y1 = numbers
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


class Page:
    def __init__(self, doc: "Document", index: int):
        self.doc = doc
        self.index = index
        pdf = doc.pdf
        r = pdf.resolve
        found = pdf.inherited_page(index)
        # FPDF_LoadPage: no dictionary where the tree says a page is, or one typed as no page
        if found is None or ("Type" in found[1] and r(found[1]["Type"]) != "Page"):
            raise PdfError(f"page {index}: no page dictionary")
        self._ref, self.dict = found
        # CPDF_Page: the crop box within the media box (an empty one: the media box; none: Letter)
        media = _rect(pdf, self.dict.get("MediaBox"))
        if media is None or media[0] >= media[2] or media[1] >= media[3]:
            media = (0.0, 0.0, 612.0, 792.0)
        crop = _rect(pdf, self.dict.get("CropBox"))
        if crop is None or crop[0] >= crop[2] or crop[1] >= crop[3]:
            box = media
        else:
            box = _intersect(crop, media)
            if box[0] > box[2] or box[1] > box[3]:
                box = (0.0, 0.0, 0.0, 0.0)
        self.box = box
        # CPDF_Page::GetPageRotation: C integer division and remainder
        turn = r(self.dict.get("Rotate"))
        self.rotation = quarter_turns(turn) if isinstance(turn, (int, float)) else 0
        left, bottom, right, top = box
        # PDF user space (y up) -> page space (y down, the crop box as /Rotate shows it)
        self.space = PageSpace(left=left, bottom=bottom, right=right, top=top, turn=self.rotation)
        self.width, self.height = self.space.width, self.space.height
        self.turn: int = self.rotation
        self.to_page = self.space.to_page
        self._pobjs: list[PObj] | None = None
        self._painted: list[Painted] | None = None
        self._objects: list[PageObject] | None = None
        self._ids: dict[int, int] = {}           # id(PObj) -> object id, once objects() ran
        self._bounds: list[Box] | None = None
        self._textpage: TextPage | None = None
        self._fonts: list[Font] = []             # font_id -> Font
        self._font_info: dict[int, FontInfo] = {}   # id(Font) -> what chars reads of it
        # (id(Font), Unicode value) -> FPDFFont_GetGlyphPath's points, em (`_drawn_width`)
        self._glyph_paths: dict[tuple[int, int], list[Point]] = {}
        # image masks that paint their whole box, by object id: the fill colour (`_mask_fills`)
        self._painting_masks: dict[int, tuple[int, int, int, int]] | None = None
        # CPDF_PageImageCache lives as long as the page: a JPEG decoded smaller stays so
        self._image_cache: ImageCache = {}
        self._hairline = 0.0    # pt: the thinnest stroke `render` draws (set_hairline)

    @property
    def rect(self) -> Box:
        return 0.0, 0.0, self.width, self.height

    def point(self, x: float, y: float) -> tuple[float, float]:
        return self.space.point(x, y)

    # ------------------------------------------------------------------ objects

    def _parse(self) -> list[PObj]:
        if self._pobjs is None:
            pdf = self.doc.pdf
            r = pdf.resolve
            contents = r(self.dict.get("Contents"))
            parts = contents if isinstance(contents, list) else [contents]
            data = b" ".join(pdf.stream_data(s) for p in parts if isinstance(s := r(p), Stream))
            objs: list[PObj] = []
            try:
                Parser(pdf, r(self.dict.get("Resources")), objs, self.doc._font_cache, {}).parse_page(data, self.box)
            except RecursionError:
                pass  # what was parsed stands, as when PDFium gives up on a stream
            self._pobjs = objs
        return self._pobjs

    def painted(self) -> list[Painted]:
        """How each object paints beyond its colour state (`painted.painted`), by id: what
        `pdfium_backend` asks this parser where PDFium's API does not say."""
        if self._painted is None:
            self._painted = painted(self._parse())
        return self._painted

    def names_layers_off(self) -> bool:
        """Whether the page's resources name optional content that is off as the document opens
        (`optional.Layers.names_off`), without parsing its content."""
        return self.doc.layers.names_off(self.dict.get("Resources"))

    def names_patterns(self) -> bool:
        """Whether the page's resources can paint a pattern (`painted.names_patterns`), without
        parsing its content."""
        return names_patterns(self.doc.pdf, self.dict.get("Resources"))

    def objects(self) -> list[PageObject]:
        if self._objects is None:
            pobjs = self._parse()
            ids = {id(o): k for k, o in enumerate(pobjs)}
            out: list[PageObject] = []
            for k, (o, layer) in enumerate(zip(pobjs, layers_off(pobjs))):
                parent = ids[id(o.parent)] if o.parent is not None else None
                container = out[parent].matrix if parent is not None else self.to_page
                out.append(PageObject(id=k, type=o.type, matrix=mul(o.matrix, container), parent=parent,
                                      children=[], clip=None, marks=tuple(item.info() for item in o.marks),
                                      shown=layer is None, layer=layer or ""))
                if parent is not None:
                    out[parent].children.append(k)
            self._ids = ids
            self._objects = out
            for po in out:  # as pdfium_backend.Page.objects: the form's clip, then its contents'
                own = self._clip_box(po)
                outer = out[po.parent].clip if po.parent is not None else None
                po.clip = own if outer is None else outer if own is None else _intersect(own, outer)
        return self._objects

    def _obj(self, obj: int) -> PObj:
        self.objects()
        pobjs = self._parse()
        if not isinstance(obj, int) or not 0 <= obj < len(pobjs):
            raise PdfError(f"page {self.index} has no object {obj!r}")
        return pobjs[obj]

    def set_active(self, objects: Sequence[int], active: bool) -> None:
        for obj in objects:
            self._obj(obj).active = active

    def set_hairline(self, width: float) -> None:
        self._hairline = width

    def _widened(self) -> list[tuple[PObj, float]]:
        """pdfium_backend's: the strokes drawn thinner than the hairline set to it for a render,
        each with its own width to set back."""
        if self._hairline <= 0:
            return []
        pobjs = self._parse()
        out: list[tuple[PObj, float]] = []
        for po in self.objects():
            o = pobjs[po.id]
            if po.type != OBJ_PATH or not o.stroked:
                continue
            a, b, c, d, _, _ = po.matrix
            scale = math.sqrt(abs(a * d - b * c))
            if scale > 0 and o.line_width * scale < self._hairline:
                out.append((o, o.line_width))
                o.line_width = float32(self._hairline / scale)  # (PDFium's FPDFPageObj_SetStrokeWidth: a float)
        return out

    # ------------------------------------------------------------------ text

    def textpage(self) -> TextPage:
        if self._textpage is None:
            self._textpage = TextPage(self._parse(), self.width, self.height, self.to_page,
                                      _direction_r2l(self.doc.pdf))
        return self._textpage

    def _font(self, font: Font) -> FontInfo:
        """FPDFText_GetFontInfo, FPDFFont_GetAscent/Descent and FPDFFont_GetFontData, as
        pdfium_backend._font reads them."""
        key = id(font)
        if key not in self._font_info:
            name = font.base_name
            if len(name) > 7 and name[6] == "+":
                name = name[7:]
            if not font.base_name:
                name = "Type3"
            # FPDFFont_GetAscent/Descent compute in float: GetTypeAscent() * 1.0f / 1000.f
            ascent, descent = font_metrics(float32(font.ascent / 1000), float32(font.descent / 1000),
                                           font.program_data or b"")
            font_id = len(self._fonts)
            self._fonts.append(font)
            self._font_info[key] = FontInfo(font_id=font_id, name=name, ascent=ascent, descent=descent,
                                            texts=glyph_texts(font.program_data or b""),
                                            codes=encoded_texts(font.program_data or b""),
                                            stroke=draws_stroke(font.program_data or b""))
        return self._font_info[key]

    def chars(self) -> list[Char]:
        objects = self.objects()
        paints = self.painted()
        out: list[Char] = []
        color = alpha = 0
        space: tuple[int, Point] | None = None  # the last generated space's text object and origin
        last_loose: Box = (0.0, 0.0, 0.0, 0.0)  # out[-1]'s loose box, PDF user space (pdfium_backend)
        infos: dict[int, FontInfo] = {}  # font id -> what was read of it (api.unread_text)
        for ci in self.textpage().chars:
            if ci.type == GENERATED:
                space = (id(ci.obj), self.point(*ci.origin)) if ci.obj is not None else None
                continue
            obj = ci.obj
            font = obj.font if obj is not None else None
            info = self._font(font) if font is not None else NO_FONT
            infos[info.font_id] = info
            font_id, name, ascent, descent = info.font_id, info.name, info.ascent, info.descent
            u = ci.unicode
            text = chr(u) if u < 0x110000 else chr(0xFFFD)
            if ci.type == HYPHEN:
                text = "-"
            elif ci.type == NOT_UNICODE and name != "Type3" and u in info.texts:
                text = info.texts[u]  # a TeX glyph name PDFium does not know (api.glyph_texts)
            elif ci.type == NOT_UNICODE and name != "Type3" or u == 0 and name == "Type3":
                text = chr(0xFFFD)  # (pdfium_backend: a ToUnicode's U+0000 is api.unread_text's)
            m = ci.matrix
            size = ci.font_size * math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
            ux, uy = self.space.direction(m[0], m[1])
            ox, oy = self.point(*ci.origin)
            gl, gb, gr, gt = ci.box  # (FPDFText_GetCharBox)
            ink = self.space.box(gl, gb, gr, gt)
            oid = self._ids.get(id(obj), NO_OBJECT) if obj is not None else NO_OBJECT
            actual = oid != NO_OBJECT and actual_text(objects[oid].marks)  # (pdfium_backend)
            user_loose = with_origin(ci.loose, ci.origin) if actual else ci.loose
            advance = loose_advance = self.space.loose_advance(user_loose, (ox, oy), (ux, uy), ink)
            exact = True
            # (FPDFFont_GetGlyphWidth looks a Unicode value up: a character without one keeps its box,
            # as does a joined letter, which that width does not measure: api.joins, and one whose
            # font draws another glyph for its Unicode: pdfium_backend._drawn_width; and an
            # /ActualText char, which draws no glyph of its own: api.actual_text)
            if ux > AXIS and ci.type != NOT_UNICODE and not joins(u) and not actual \
                    and self.space.ends_together(ci.box, ci.loose) and font is not None:
                width = font.glyph_width(u, size)
                if width > 0:
                    font_width = width * stretch_across(m[0], m[1], m[2], m[3])
                    advance = self._drawn_width(font, u, ci.origin, ci.font_size, (m[0], m[1], m[2], m[3]), ink,
                                                size, font_width, loose_advance)
                    exact = advance > font_width
            if obj is not None:  # FPDFText_GetFillColor; without an object, the colour before it
                color = (obj.fill if obj.fill is not None else 0) & 0xFFFFFF
                alpha = _alpha255(obj.fill_alpha)
                if oid != NO_OBJECT:
                    alpha = grouped_alpha(alpha, paints[oid])
            box = char_box(ox, oy, ux, uy, advance, size, ascent, descent)
            drawn = Char(c=text, font=name, size=size, color=color, alpha=alpha, origin=(ox, oy), box=box,
                         dir=(ux, uy), obj=oid, font_id=font_id, advance=advance, synthetic=False,
                         ascent=ascent, descent=descent, exact_advance=exact, ink=ink)
            if space is not None and info.stroke and space[0] == id(obj):
                stroke = dropped_stroke(drawn, space[1])
                if stroke is not None:
                    out.append(stroke)  # (api.dropped_stroke: Ł's stroke after a word space)
            space = None
            prev = out[-1] if out else None
            # (a space at a glyph's origin is no part of it: pdfium_backend)
            if prev and prev.obj == oid and prev.origin == (ox, oy) and " " not in (prev.c, text):
                prev.c = LIGATURES.get(prev.c + text, prev.c + text)
                last_loose = box_union(last_loose, user_loose)
                prev.ink = box_union(prev.ink, ink)
                prev.advance = max(prev.advance, self.space.loose_advance(last_loose, (ox, oy), (ux, uy), prev.ink))
                prev.exact_advance = True
                ligature = LIGATURES.get(unicodedata.normalize("NFKC", prev.c)) if actual and ux > AXIS else None
                if ligature is not None and font is not None:
                    width = self._ligature_width(font, ord(ligature), ci.origin, ci.font_size, (m[0], m[1], m[2], m[3]),
                                                 prev.ink, size)
                    if width is not None:
                        prev.advance, prev.exact_advance = width, False
                prev.box = char_box(ox, oy, ux, uy, prev.advance, size, ascent, descent)
                continue
            out.append(drawn)
            last_loose = user_loose
        for ch in out:
            if any("\ud800" <= u <= "\udfff" for u in ch.c):
                ch.c = join_surrogates(ch.c)
            if ch.font != "Type3" and not all(is_text(u) for u in ch.c):
                font_info = infos[ch.font_id]  # (pdfium_backend: api.unread_text)
                ch.c = unread_text(ch.c, font_info.name, font_info.codes)
        return [ch for _, ch in sorted(enumerate(out), key=lambda e: (e[1].obj, e[0]))]

    def _drawn_width(self, font: Font, u: int, origin: Point, font_size: float,
                     matrix: tuple[float, float, float, float], ink: Box, size: float, width: float,
                     loose: float) -> float:
        """pdfium_backend._drawn_width: FPDFFont_GetIsEmbedded, then FPDFFont_GetGlyphPath
        (`render_text.unicode_glyph_path`) against the ink."""
        if not font.embedded or font.is_type3:
            return width
        path = self._glyph_path(font, u)
        return drawn_width(self.space, path, origin, font_size, matrix, ink, size, width, loose) if path else width

    def _ligature_width(self, font: Font, u: int, origin: Point, font_size: float,
                        matrix: tuple[float, float, float, float], ink: Box, size: float) -> float | None:
        """pdfium_backend._ligature_width: FPDFFont_GetGlyphWidth and FPDFFont_GetGlyphPath for
        the ligature an /ActualText run draws, against its ink."""
        width = font.glyph_width(u, size)
        if not font.embedded or font.is_type3 or width <= 0:
            return None
        return width_on_ink(self.space, self._glyph_path(font, u), origin, font_size, matrix, ink, size,
                            width * stretch_across(matrix[0], matrix[1], matrix[2], matrix[3]))

    def _glyph_path(self, font: Font, u: int) -> list[Point]:
        """FPDFFont_GetGlyphPath's points for the Unicode value u (`render_text.unicode_glyph_path`),
        read once per font."""
        key = (id(font), u)
        path = self._glyph_paths.get(key)
        if path is None:
            from .render_text import unicode_glyph_path
            points = unicode_glyph_path(font, u)
            path = self._glyph_paths[key] = [(px, py) for px, py, _, _ in points or []]
        return path

    def glyph_widths(self, requests: Sequence[tuple[int, str, float]]) -> list[float | None]:
        out: list[float | None] = []
        for font_id, c, size in requests:
            font = self._fonts[font_id] if isinstance(font_id, int) and 0 <= font_id < len(self._fonts) else None
            if font is not None and len(c) == 1 and ord(c) <= 0xFFFF:
                out.append(float(font.glyph_width(ord(c), size)))
            else:
                out.append(None)
        return out

    # ------------------------------------------------------------------ paths

    def _segments(self, k: int) -> list[Segment]:
        a, b, c, d, e, f = self.objects()[k].matrix
        return [(kind, a * x + c * y + e, b * x + d * y + f, closes) for x, y, kind, closes in self._parse()[k].points]

    def drawings(self) -> list[Drawing]:
        out: list[Drawing] = []
        pobjs = self._parse()
        masks = self._mask_fills()
        paints = self.painted()
        for po in self.objects():
            o = pobjs[po.id]
            if po.id in masks and o.active:
                painted = mask_fill(po.matrix, masks[po.id], po.id)  # (api.paints_its_box)
                if painted is not None:
                    out.append(painted)
                continue
            if po.type != OBJ_PATH or not o.active:
                continue
            paint = paints[po.id]
            segments = self._segments(po.id)
            if o.fill_type:
                path = trace(segments, filled=True)
                if path:
                    items, rect = path
                    opacity = _alpha255(o.fill_alpha) / 255 if o.fill is not None else 1.0
                    out.append(fill_drawing(items=items, rect=rect, even_odd=o.fill_type == 1, fill=_rgb(o.fill),
                                            pattern=paint.fill_pattern, fill_opacity=opacity * paint.group_alpha,
                                            obj=po.id,
                                            soft_mask=opacity == 1.0 and o.has_transparency or paint.group_masked))
            if o.stroked:
                a, b, c, d, _, _ = po.matrix
                path = trace(segments, filled=False)
                if path:
                    items, rect = path
                    scale = math.sqrt(abs(a * d - b * c))
                    add_stroke(out, items=items, rect=rect, color=_rgb(o.stroke), pattern=paint.stroke_pattern,
                               stroke_opacity=(_alpha255(o.stroke_alpha) / 255 if o.stroke is not None else 1.0)
                               * paint.group_alpha,
                               # (PDFium keeps the dash in floats)
                               width=o.line_width * scale, dash=tuple(float32(v) * scale for v in o.dash),
                               dash_phase=float32(o.dash_phase) * scale, cap=line_cap(o.line_cap), obj=po.id)
        return out

    def _mask_fills(self) -> dict[int, tuple[int, int, int, int]]:
        """pdfium_backend._mask_fills: an image CPDF_DIB loads as a mask (/ImageMask true, or no
        /ColorSpace and no JPX stream) of at most MASK_FILL_SAMPLES samples, its rendering
        (`_rendered_image`) opaque in its fill colour."""
        if self._painting_masks is None:
            found: dict[int, tuple[int, int, int, int]] = {}
            r = self.doc.pdf.resolve
            pobjs = self._parse()
            for po in self.objects():
                o = pobjs[po.id]
                if po.type != OBJ_IMAGE or o.fill is None:
                    continue
                d = self._image_dict(o)
                w, h = self._pixel_size(o)
                f = r(d.get("Filter"))
                last = r(f[-1]) if isinstance(f, list) and f else f
                if w * h > MASK_FILL_SAMPLES or not (r(d.get("ImageMask")) is True or d.get("ColorSpace") is None) \
                        or str(last) in ("JPXDecode", "JPX"):
                    continue
                fill = ((o.fill >> 16) & 0xFF, (o.fill >> 8) & 0xFF, o.fill & 0xFF, _alpha255(o.fill_alpha))
                try:
                    drawn = self._rendered_image(o)
                except PdfError:  # (a pattern-filled stencil, which render_image refuses: no fill)
                    continue
                if paints_its_box(drawn, fill):
                    found[po.id] = fill
            self._painting_masks = found
        return self._painting_masks

    # ------------------------------------------------------------------ bounds, images

    def _container_matrix(self, po: PageObject) -> Matrix:
        return self.objects()[po.parent].matrix if po.parent is not None else self.to_page

    def object_bounds(self) -> list[Box]:
        if self._bounds is None:
            self._bounds = [self._bounds_of(po) for po in self.objects()]
        return list(self._bounds)

    def _bounds_of(self, po: PageObject) -> Box:
        o = self._parse()[po.id]
        if po.type == OBJ_PATH:
            path = trace(self._segments(po.id), filled=True)
            if path:
                a, b, c, d, _, _ = po.matrix
                half = o.line_width * math.sqrt(abs(a * d - b * c)) / 2
                x0, y0, x1, y1 = path[1]
                return x0 - half, y0 - half, x1 + half, y1 + half
        return transform_box(o.rect, self._container_matrix(po))

    def _clip_box(self, po: PageObject) -> Box | None:
        clips = self._parse()[po.id].clips
        if not clips:
            return None
        m = self._container_matrix(po)
        box: Box | None = None
        for c in clips:
            b = transform_box(c, m)
            box = b if box is None else _intersect(box, b)
        return box

    def _clipped(self, po: PageObject, box: Box) -> Box:
        objects = self.objects()
        node: PageObject | None = po
        while node is not None:
            clip = self._clip_box(node)
            if clip:
                box = _intersect(box, clip)
            node = objects[node.parent] if node.parent is not None else None
        return box

    @staticmethod
    def _unit_box(po: PageObject) -> Box:
        a, b, c, d, e, f = po.matrix
        xs, ys = [e, a + e, c + e, a + c + e], [f, b + f, d + f, b + d + f]
        return min(xs), min(ys), max(xs), max(ys)

    @staticmethod
    def _image_dict(o: PObj) -> PdfDict:
        """The image's dictionary (an inline image's keys come expanded from the lexer)."""
        return o.stream.dict if isinstance(o.stream, (Stream, InlineImage)) else {}

    @staticmethod
    def _raw(o: PObj) -> bytes:
        """FPDFImageObj_GetImageDataRaw: the image's stream as stored (an inline image's data)."""
        stream = o.stream
        return stream.raw if isinstance(stream, Stream) else stream.data if isinstance(stream, InlineImage) else b""

    def _pixel_size(self, o: PObj) -> tuple[int, int]:
        r = self.doc.pdf.resolve
        d = self._image_dict(o)
        w, h = r(d.get("Width")), r(d.get("Height"))
        return (w if isinstance(w, int) and w > 0 else 0), (h if isinstance(h, int) and h > 0 else 0)

    def images(self) -> list[ImageInfo]:
        out: list[ImageInfo] = []
        pobjs = self._parse()
        for po in self.objects():
            o = pobjs[po.id]
            if po.type == OBJ_SHADING and o.active:
                box = self._clipped(po, self._bounds_of(po))
                x0, y0 = math.floor(box[0] + 1e-3), math.floor(box[1] + 1e-3)
                x1, y1 = math.ceil(box[2] - 1e-3), math.ceil(box[3] - 1e-3)
                if x1 > x0 and y1 > y0:
                    out.append({"bbox": (x0, y0, x1, y1), "width": x1 - x0, "height": y1 - y0, "object": po.id,
                                "digest": ""})
                continue
            if po.type != OBJ_IMAGE or not o.active or po.id in self._mask_fills():
                continue  # (an image mask painting its box is a drawing: api.paints_its_box)
            full = self._unit_box(po)
            box = self._clipped(po, full)
            if box[2] <= box[0] or box[3] <= box[1]:
                box = full
            w, h = self._pixel_size(o)
            out.append({"bbox": box, "width": w, "height": h, "object": po.id, "digest": image_digest(self._raw(o))})
        return out

    def embedded_image(self, obj: int) -> EmbeddedImage | None:
        """The stream, what its dictionary says, and PDFium's two bitmaps (GetBitmap, GetRenderedBitmap)
        where render_image ports what they need; else None, and `transparent` from the dictionaries."""
        o = self._obj(obj)
        po = self.objects()[obj]
        if po.type != OBJ_IMAGE:
            return None
        r = self.doc.pdf.resolve
        d = self._image_dict(o)
        f = r(d.get("Filter"))
        names: list[str] = [str(r(x)) for x in f] if isinstance(f, list) else [str(f)] if f is not None else []
        filters = [ABBREVIATIONS.get(x, x) for x in names]
        mask = bool(r(d.get("ImageMask")))
        cs = r(d.get("ColorSpace"))
        family = cs[0] if isinstance(cs, list) and cs else cs
        family = _CS_ABBREVIATIONS.get(str(r(family)), str(r(family))) if family is not None else "unknown"
        if isinstance(cs, (Name, str)) and family not in _CS_CODES:  # a named resource
            res = self.doc.pdf.resolve(self.dict.get("Resources"))
            spaces = r(res.get("ColorSpace")) if isinstance(res, dict) else None
            named = r(spaces.get(str(cs))) if isinstance(spaces, dict) else None
            family = str(r(named[0])) if isinstance(named, list) and named else str(r(named)) if named else "unknown"
        if mask or family not in _CS_CODES:
            family = "unknown"
        bpc = r(d.get("BitsPerComponent"))
        n = {"DeviceGray": 1, "CalGray": 1, "Indexed": 1, "Separation": 1, "DeviceRGB": 3, "CalRGB": 3,
             "Lab": 3, "DeviceCMYK": 4}.get(family, 3)
        # CPDF_DIB's bits per pixel: what it decodes to, not what is stored (CalculateBitsPerPixel)
        bits = 1 if mask else (bpc if isinstance(bpc, int) and bpc > 0 else 8) * n
        bpp = 1 if bits == 1 else 8 if bits <= 8 else 24
        px = self._pixel_size(o)
        # FPDFImageObj_GetImageMetadata: pixels per inch of the object's GetRect (its container's
        # space, the form around it left out), in floats: `px / width * 72`; 0 when either side is 0
        wide, high = float32(o.rect[2] - o.rect[0]), float32(o.rect[3] - o.rect[1])
        dpi = ((float32(float32(px[0] / wide) * 72), float32(float32(px[1] / high) * 72))
               if wide and high else (0.0, 0.0))
        a, b, c, dd, _, _ = po.matrix
        full = self._unit_box(po)
        box = self._clipped(po, full)
        turned = abs(b) >= 1e-6 * max(1.0, abs(a)) or abs(c) >= 1e-6 * max(1.0, abs(dd))
        upright = not turned and a > 0 and dd < 0
        raw = self._raw(o)
        try:  # FPDFImageObj_GetImageDataDecoded: through the filters, up to the image codec
            decoded, _ = decode(raw, d, r)
        except Exception:  # noqa: BLE001 - defensive: decode itself gives the stored bytes when a filter fails
            decoded = b""
        blended = o.has_transparency
        clipped = any(abs(box[k] - full[k]) > 0.01 for k in range(4))
        try:
            pixels = self._image_pixels(o)
        except PdfError:
            pixels = None
        # PDFium's backend reads this from the rasterised object's alpha (FPDFImageObj_GetRenderedBitmap)
        try:
            drawn = self._rendered_image(o)
            see_through = drawn is None or bool((drawn[..., 3] < 255).any())
        except PdfError:  # not drawable here yet: what makes that alpha < 255, as far as the dictionaries say
            drawn = None
            see_through = (mask or r(d.get("SMask")) is not None or r(d.get("Mask")) is not None or blended
                           or turned or clipped)
        return EmbeddedImage(
            px=px, box=box, matrix=po.matrix, filters=filters, colorspace=family, bpp=bpp, dpi=dpi,
            raw=raw, decoded_size=len(decoded), clipped=clipped,
            upright=upright, blended=blended, transparent=see_through, pixels=pixels, rendered=drawn)

    def _image_pixels(self, o: PObj) -> Pixels | None:
        """FPDFImageObj_GetBitmap: CPDF_Image::LoadDIBBase (CPDF_DIB::Load with no resources, so a
        named colour space doesn't load, and no mask) at the image's native size, a 1 bpp or palette
        format converted to one without a palette. As pdfium_backend gives it: 8bppRgb as gray
        repeated to RGB, kBgr as RGB, kBgra as RGBA. PdfError when the decoder is not ported."""
        from . import decode_image as DI
        stream = o.stream
        if not isinstance(stream, (Stream, InlineImage)):  # an image object always holds its stream
            return None
        try:
            dib = DI.load_unmasked(self.doc.pdf, stream, None, (0, 0))
        except DI.Unsupported as e:
            raise PdfError(f"the pure reader cannot decode {e} yet") from e
        if dib is None:
            return None
        if dib.fmt in ("mask1", "rgb1") and not (dib.fmt == "rgb1" and dib.palette):
            gray = dib.rows * np.uint8(255)  # ConvertTo(k8bppRgb): set bits white
        elif dib.fmt == "rgb8" and not dib.palette:
            gray = dib.rows
        elif dib.fmt in ("rgb1", "rgb8"):
            pal = np.array(dib.palette, np.uint32)[dib.rows]  # ConvertTo(kBgr)
            return np.stack([(pal >> 16) & 255, (pal >> 8) & 255, pal & 255], axis=-1).astype(np.uint8)
        elif dib.fmt == "bgr":
            return dib.rows[..., ::-1].copy()
        else:
            return dib.rows[..., [2, 1, 0, 3]].copy()
        return np.repeat(gray[..., None], 3, axis=2)

    def _rendered_image(self, o: PObj) -> RGBA | None:
        """FPDFImageObj_GetRenderedBitmap: the image object alone through CPDF_ImageRenderer onto a
        clear BGRA bitmap of ceil(hypot) of its own matrix's columns, flipped and moved to its
        lowest corner, under its clip matched onto that bitmap; its ExtGState soft mask and blend
        mode are not applied (no ProcessTransparency), its constant alpha is. RGBA, or None where
        PDFium gives no bitmap. PdfError when the image needs what render_image does not port."""
        from . import raster as R
        from .render import Device, Status
        from .render_image import draw, refusal
        from .render_transparency import Context
        pdf = self.doc.pdf
        ctx = Context(pdf, pdf.resolve(self.dict.get("Resources")), self.doc._font_cache, False)
        ctx.images = {}  # no page cache
        why = refusal(o, ctx)
        if why is not None:
            raise PdfError(f"the pure reader cannot render {why} yet")
        a, b, c, d, e, f = (float32(v) for v in o.matrix)
        w = math.ceil(float32(math.hypot(a, c)))
        h = math.ceil(float32(math.hypot(b, d)))
        if w <= 0 or h <= 0:
            return None
        min_x, min_y = float32(e + min(a, c)), float32(f + min(b, d))
        flip = (1.0, 0.0, 0.0, -1.0, 0.0, float(h))
        m = (1.0, 0.0, 0.0, -1.0, float32(-min_x), float32(h + min_y))
        dev = Device(w, h, True, None)
        status = Status(dev, (False, False), False, 1.0, ctx, None)
        if o.clip_paths or o.clip_texts:
            l, bt, rt, t = R.transform_rect(o.matrix, (0.0, 0.0, 1.0, 1.0))
            # CFX_Matrix::MatchRect((0, 0, w, h), the unit square's box), then the flip
            ma = 1.0 if abs(float32(l - rt)) < 0.001 else float32(float32(-w) / float32(l - rt))
            md = 1.0 if abs(float32(bt - t)) < 0.001 else float32(float32(-h) / float32(bt - t))
            match = (ma, 0.0, 0.0, md, float32(-float32(l * ma)), float32(-float32(bt * md)))
            status.process_clip(o.clip_paths, R.concat(match, flip), o.clip_texts)
        draw(status, o, m)
        return self.space.shown(dev.bgra[..., [2, 1, 0, 3]].copy())  # (drawn in user space: pdfium_backend)

    # ------------------------------------------------------------------ links

    def links(self) -> list[Link]:
        """The reference backend's loop over FPDFLink_Enumerate (navigation.links): a link's
        /Rect as written (float32, not normalised) turned into page space."""
        out: list[Link] = []
        for link in navigation.links(self.doc.pdf, self.dict):
            left, bottom, right, top = link.rect
            x0, y0 = self.point(left, top)
            x1, y1 = self.point(right, bottom)
            bbox = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            if isinstance(link, navigation.PageTarget):
                out.append(PageLink(bbox=bbox, page=link.page))
            else:
                out.append(UriLink(bbox=bbox, uri=link.uri))
        return out

    # ------------------------------------------------------------------ rendering

    def render(self, zoom: float, clip: Box | None, transparent: bool) -> Pixels:
        """FPDF_RenderPageBitmapWithMatrix as pdfium_backend calls it (render.py)."""
        ix0, iy0, w, h = pixel_bounds(zoom, clip if clip is not None else self.rect)
        fs = render_matrix(zoom, ix0, iy0)
        from .render_transparency import Context
        pdf = self.doc.pdf
        group = pdf.resolve(self.dict.get("Group"))
        page_group = isinstance(group, dict) and str(pdf.resolve(group.get("S"))) == "Transparency"
        ctx = Context(pdf, pdf.resolve(self.dict.get("Resources")), self.doc._font_cache, page_group)
        ctx.images = self._image_cache
        widened = self._widened()
        try:
            bgra = render_page(self._parse(), self.box, self.rotation, fs, w, h, transparent, ctx)
        finally:
            for o, own in widened:
                o.line_width = own
        if transparent:
            return bgra[..., [2, 1, 0, 3]].copy()
        return bgra[..., 2::-1].copy()


class Document:
    def __init__(self, source: str | Path | bytes):
        self.path = None if isinstance(source, (bytes, bytearray)) else Path(source)
        try:
            self.pdf: PdfFile = read(source)
        except Exception as e:  # noqa: BLE001 - whatever the file does, the caller sees a PdfError
            raise PdfError(f"unreadable PDF: {e}") from e
        if self.pdf.page_count < 1:
            # PDFium opens it; the reference backend (pypdfium2's PdfDocument) refuses it
            raise PdfError("a PDF without pages")
        self._pages: dict[int, Page] = {}
        from .fonts import doc_fonts
        self._font_cache: FontCache = doc_fonts(self.pdf)
        self.layers = Layers(self.pdf)   # which optional content is off (`Page.names_layers_off`)
        self._open = True

    def __len__(self) -> int:
        return self.pdf.page_count

    def __getitem__(self, index: int) -> Page:
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        if index not in self._pages:
            self._pages[index] = Page(self, index)
        return self._pages[index]

    def __iter__(self) -> Iterator[Page]:
        return (self[i] for i in range(len(self)))

    def release(self, index: int) -> None:
        # (what a page parsed is its own: dropped with it; the fonts are the document's)
        self._pages.pop(index + len(self) if index < 0 else index, None)

    def __enter__(self) -> Document:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @property
    def metadata(self) -> Metadata:
        """FPDF_GetMetaText of /Title and /Producer."""
        return {"title": navigation.meta_text(self.pdf, "Title"),
                "producer": navigation.meta_text(self.pdf, "Producer")}

    def label(self, index: int) -> str:
        """FPDF_GetPageLabel."""
        label = navigation.page_label(self.pdf, index)
        return "" if label is None else navigation.text(label)

    def named_dests(self) -> list[tuple[str, int]]:
        """FPDF_CountNamedDests, FPDF_GetNamedDest and FPDFDest_GetDestPageIndex."""
        return [(navigation.text(name).rstrip("\x00"), navigation.dest_page_index(self.pdf, dest))
                for name, dest in navigation.named_dests(self.pdf)]

    def save(self, *, pages: Sequence[int] | None, boxes: Mapping[int, Box] | None) -> bytes:
        keep = list(range(len(self))) if pages is None else sorted(set(pages))
        user = {index: self[index].space.user_box(area) for index, area in (boxes or {}).items()}
        return write_file(self.pdf, keep, user)  # (each page keeps its /Rotate)

    def close(self) -> None:
        # FPDF_CloseDocument destroys CPDF_DocPageData, and with it the document's fonts and the
        # CFX_Fonts under them: the system faces this document was the last to hold go too
        # (`fontmapper.release`, PDFium's ObservedPtr caches), so the next document opens its own
        # instead of inheriting the charmap this one's LoadGlyphMap left selected.
        self._pages.clear()
        self._font_cache.clear()
        if self._open:
            self._open = False
            from . import fontmapper
            fontmapper.document_closed(self.pdf)


class PureBackend:
    name = "pure"
    renders = False

    def open(self, source: str | Path | bytes) -> Document:
        return Document(source)
