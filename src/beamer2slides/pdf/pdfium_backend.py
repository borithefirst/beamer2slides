"""The PDFium backend (pypdfium2): the reference implementation of `api.PdfBackend`.

PDFium's handles stay in here; what leaves is plain data and object ids (api.py). Findings about
what PDFium reports and how it is read are in CLAUDE.md ("Pitfalls found so far")."""

from __future__ import annotations

import atexit
import ctypes
import gc
import io
import math
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterator, Mapping, Sequence

import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as R

from ..arrays import Pixels
from .api import (AXIS, COLOR_SPACES, LIGATURES, NO_OBJECT, OBJ_FORM, OBJ_IMAGE, OBJ_PATH, OBJ_SHADING, Box, Char,
                  Drawing, DrawingItem, EmbeddedImage, ImageInfo, Link, Mark, MarkParams, Matrix, Metadata, PageLink,
                  PageObject, PageSpace, PdfError, Point, Segment, UriLink, add_stroke, box_union, char_box, draws_stroke,
                  dropped_stroke, encoded_texts, fill_drawing, font_metrics, drawn_width, glyph_texts, actual_text,
                  with_origin, width_on_ink, MASK_FILL_SAMPLES, mask_fill, paints_its_box, is_text, join_surrogates, joins,
                  line_cap, mul,
                  image_digest, pixel_bounds, render_matrix, stretch_across, trace, transform_box, unread_text)
from .pure.painted import PLAIN, Painted, grouped_alpha

if TYPE_CHECKING:
    from ctypes import _Pointer
    from typing import TypeAlias

    # PDFium's handles as pypdfium2's bindings declare them (FPDF_PAGEOBJECT, ...): they never
    # leave this module.
    ObjHandle: TypeAlias = _Pointer[R.struct_fpdf_pageobject_t__]
    FontHandle: TypeAlias = _Pointer[R.struct_fpdf_font_t__]
    BitmapHandle: TypeAlias = _Pointer[R.struct_fpdf_bitmap_t__]
    TextPageHandle: TypeAlias = _Pointer[R.struct_fpdf_textpage_t__]
    PageHandle: TypeAlias = _Pointer[R.struct_fpdf_page_t__]

    from .pure.backend import Document as PureDocument, Page as PurePage

# A document dropped without close() may wait for the garbage collector (a cycle through a caller's
# objects), which may not have run when pypdfium2's exit hook lists what is still open ("The
# following objects are still open..."). Registered after pypdfium2's hook, so it runs first.
atexit.register(gc.collect)


def _addr(handle: ObjHandle | FontHandle | None) -> int:
    if handle is None:
        return 0
    return ctypes.cast(handle, ctypes.c_void_p).value or 0


def _obj_matrix(obj: ObjHandle) -> Matrix:
    m = R.FS_MATRIX()
    if not R.FPDFPageObj_GetMatrix(obj, m):
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    return (m.a, m.b, m.c, m.d, m.e, m.f)


def _font_program(font: FontHandle) -> bytes:
    n = ctypes.c_size_t()
    if not R.FPDFFont_GetFontData(font, None, 0, n) or not n.value:
        return b""
    buf = ctypes.create_string_buffer(n.value)
    R.FPDFFont_GetFontData(font, ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint8)), n.value, n)
    return buf.raw


def _is_active(obj: ObjHandle) -> bool:
    active = ctypes.c_int()      # FPDF_BOOL*
    return bool(R.FPDFPageObj_GetIsActive(obj, active)) and bool(active.value)


def _dash(obj: ObjHandle) -> tuple[tuple[float, ...], float]:
    """A path object's dash array and phase as its graphics state holds them (user space)."""
    phase = ctypes.c_float()
    if not R.FPDFPageObj_GetDashPhase(obj, phase):
        return (), 0.0
    count = R.FPDFPageObj_GetDashCount(obj)
    if count <= 0:
        return (), phase.value
    values = (ctypes.c_float * count)()
    if not R.FPDFPageObj_GetDashArray(obj, values, count):
        return (), phase.value
    return tuple(float(v) for v in values), phase.value


def _rgba(getter: Callable[..., int], obj: ObjHandle) -> tuple[int, int, int, int] | None:
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    if not getter(obj, r, g, b, a):
        return None
    return r.value, g.value, b.value, a.value


def _bitmap_array(bitmap: BitmapHandle) -> Pixels | None:
    """A PDFium bitmap as RGB or RGBA pixels (uint8, h x w x 3/4). Unknown formats give None."""
    if not bitmap:
        return None
    fmt = R.FPDFBitmap_GetFormat(bitmap)
    w, h = R.FPDFBitmap_GetWidth(bitmap), R.FPDFBitmap_GetHeight(bitmap)
    stride = R.FPDFBitmap_GetStride(bitmap)
    if w <= 0 or h <= 0 or stride <= 0:
        return None
    buf = R.FPDFBitmap_GetBuffer(bitmap)
    data = np.ctypeslib.as_array(ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)), shape=(h * stride,))
    rows = data.reshape(h, stride)
    if fmt == R.FPDFBitmap_Gray:
        return np.repeat(rows[:, :w, None], 3, axis=2).copy()
    if fmt == R.FPDFBitmap_BGR:
        return _swapped(rows[:, :w * 3].reshape(h, w, 3), 3)
    if fmt in (R.FPDFBitmap_BGRA, R.FPDFBitmap_BGRx):
        return _swapped(rows[:, :w * 4].reshape(h, w, 4), 4 if fmt == R.FPDFBitmap_BGRA else 3)
    return None


def _swapped(bgr: Pixels, channels: int) -> Pixels:
    """PDFium's BGR(A/x) pixels as RGB (`channels` 3) or RGBA (4), a new array. Copied channel by
    channel: one copy through a reversed or fancy-indexed last axis took three times as long,
    longer than PDFium took to render the page (1.1 s of a 86-slide deck's render stage)."""
    out = np.empty((*bgr.shape[:2], channels), np.uint8)
    out[..., 0] = bgr[..., 2]
    out[..., 1] = bgr[..., 1]
    out[..., 2] = bgr[..., 0]
    if channels == 4:
        out[..., 3] = bgr[..., 3]
    return out


def _buffer(getter: Callable[..., int], *args: object) -> bytes:
    """A PDFium byte getter called twice: once for the length, once for the data."""
    n = getter(*args, None, 0)
    if not n:
        return b""
    buf = ctypes.create_string_buffer(n)
    n = getter(*args, ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)), n)
    return buf.raw[:n]


def _wide(getter: Callable[..., int], *args: object) -> str | None:
    """A PDFium UTF-16 getter that reports the length it needs through its last argument (bytes,
    terminating NUL included); None when it refuses."""
    need = ctypes.c_ulong()
    if not getter(*args, None, 0, ctypes.byref(need)):
        return None
    if need.value < 2:
        return ""
    buf = ctypes.create_string_buffer(need.value)
    if not getter(*args, ctypes.cast(buf, ctypes.POINTER(ctypes.c_ushort)), need.value, ctypes.byref(need)):
        return None
    return join_surrogates(buf.raw[:need.value].decode("utf-16-le", "surrogatepass")[:-1])


def _marks(obj: ObjHandle) -> tuple[Mark, ...]:
    """api.PageObject.marks: FPDFPageObj_GetMark, outermost first, with each mark's string and
    number parameters."""
    n = R.FPDFPageObj_CountMarks(obj)
    if n <= 0:
        return ()
    out: list[Mark] = []
    for m in range(n):
        mark = R.FPDFPageObj_GetMark(obj, m)
        if not mark:
            continue
        params: MarkParams = {}
        for p in range(max(0, R.FPDFPageObjMark_CountParams(mark))):
            need = ctypes.c_ulong()
            if not R.FPDFPageObjMark_GetParamKey(mark, p, None, 0, ctypes.byref(need)):
                continue
            key = _wide(R.FPDFPageObjMark_GetParamKey, mark, p)
            if key is None:
                continue
            kb = key.encode("utf-8")
            kind = R.FPDFPageObjMark_GetParamValueType(mark, kb)
            if kind == R.FPDF_OBJECT_STRING:
                value = _wide(R.FPDFPageObjMark_GetParamStringValue, mark, kb)
                if value is not None:
                    params[key] = value
            elif kind == R.FPDF_OBJECT_NUMBER:
                v = ctypes.c_int()
                if R.FPDFPageObjMark_GetParamIntValue(mark, kb, ctypes.byref(v)):
                    params[key] = v.value
        out.append((_wide(R.FPDFPageObjMark_GetName, mark) or "", params))
    return tuple(out)


def _intersect(box: Box, clip: Box) -> Box:
    return max(box[0], clip[0]), max(box[1], clip[1]), min(box[2], clip[2]), min(box[3], clip[3])


@dataclass(frozen=True, kw_only=True)
class _FontInfo:
    """What chars reads of a font once per page: its page-local id (-1 for no font), base name,
    api.font_metrics, api.glyph_texts, api.encoded_texts and api.draws_stroke."""

    font_id: int
    name: str
    ascent: float
    descent: float
    texts: Mapping[int, str]
    codes: Mapping[int, str]
    stroke: bool


class Page:
    def __init__(self, doc: Document, index: int) -> None:
        # pypdfium2's document and the pure reader, not our Document: it holds its pages, and a
        # page holding it back was a cycle that kept a released page (its render cache, 36 MB a
        # page under a 2000 px background picture) until the garbage collector came by
        self.pdf = doc.pdf
        self._pure = doc.pure
        self.index = index
        try:
            page = doc.pdf[index]
        except pdfium.PdfiumError as e:  # a /Kids entry that is no page: the contract's error
            raise PdfError(f"page {index}: {e}") from e
        raw = page.raw
        if raw is None:
            raise PdfError(f"page {index}: PDFium gave no page")
        self.page: pdfium.PdfPage | None = page
        self._raw: PageHandle = raw
        box = R.FS_RECTF()  # the visible area: crop box within media box, inherited boxes included
        R.FPDF_GetPageBoundingBox(self.raw, box)
        # PDF user space (y up) -> our page space (y down, the crop box as /Rotate shows it)
        self.space = PageSpace(left=box.left, bottom=box.bottom, right=box.right, top=box.top,
                               turn=max(0, R.FPDFPage_GetRotation(self.raw)))
        self.width: float = self.space.width
        self.height: float = self.space.height
        self.turn: int = self.space.turn
        self.to_page: Matrix = self.space.to_page
        self._objects: list[PageObject] | None = None
        self._handles: list[ObjHandle] = []
        self._ids: dict[int, int] = {}      # handle address -> id
        self._bounds: list[Box] | None = None
        self._fonts: list[FontHandle] = []   # font_id -> PDFium font handle
        self._font_info: dict[int, _FontInfo] = {}  # font address -> what chars reads of it
        # (font address, Unicode value) -> FPDFFont_GetGlyphPath's points, em (`_drawn_width`)
        self._glyph_paths: dict[tuple[int, int], list[Point]] = {}
        # image masks that paint their whole box, by object id: the fill colour (`_mask_fills`)
        self._painting_masks: dict[int, tuple[int, int, int, int]] | None = None
        self._textpage: pdfium.PdfTextPage | None = None
        # a path's geometry, read once: switching objects off changes what is drawn, not where
        self._segment_cache: dict[int, list[Segment]] = {}
        self._traced: dict[tuple[int, bool], tuple[list[DrawingItem], Box] | None] = {}
        self._hairline = 0.0    # pt: the thinnest stroke `render` draws (set_hairline)
        self._strokes: list[tuple[ObjHandle, float, float]] | None = None
        self._paint: list[Painted] | None = None

    @property
    def rect(self) -> Box:
        return 0.0, 0.0, self.width, self.height

    def _live(self) -> pdfium.PdfPage:
        """pypdfium2's page; a released page refuses (its handles went with it)."""
        if self.page is None:
            raise PdfError(f"page {self.index} was released: ask the document for it again")
        return self.page

    @property
    def raw(self) -> PageHandle:
        self._live()
        return self._raw

    def release(self) -> None:
        """PDFium's page, its text page and everything read of it, freed now (`Document.release`).
        Whatever is asked of this object afterwards raises PdfError."""
        if self.page is None:
            return
        page, self.page = self.page, None
        self._objects, self._bounds, self._strokes = None, None, None
        self._painting_masks, self._paint = None, None
        for held in (self._handles, self._ids, self._fonts, self._font_info, self._glyph_paths,
                     self._segment_cache, self._traced):
            held.clear()
        if self._textpage is not None:
            self._textpage.close()
            self._textpage = None
        page.close()

    def point(self, x: float, y: float) -> Point:
        return self.space.point(x, y)

    # ------------------------------------------------------------------ objects

    def objects(self) -> list[PageObject]:
        if self._objects is None:
            out: list[PageObject] = []
            self._walk(out, None, self.to_page, None)
            self._ids = {_addr(h): k for k, h in enumerate(self._handles)}
            self._objects = out
            for po in out:  # a form comes before its contents: its clip is known
                own = self._clip_box(po)
                outer = out[po.parent].clip if po.parent is not None else None
                po.clip = own if outer is None else outer if own is None else _intersect(own, outer)
            for k, layer in self._left_out(out):
                out[k].shown, out[k].layer = False, layer
        return self._objects

    def _left_out(self, objects: list[PageObject]) -> list[tuple[int, str]]:
        """The objects an optional content group off as the document opens leaves out of the
        page, by id, each with that layer's name (`api.PageObject.shown`, `layer`). PDFium renders
        without them but its API names no group's state, so the pure parser says (`pure.optional`,
        as `_painting` asks it how paths paint): only of a page whose resources name optional
        content that is off (`names_layers_off`, read without its content), and only where its
        objects are PDFium's one for one (else every object shows, as before)."""
        try:
            pure = self._pure.page(self.index)
            if pure is None or not pure.names_layers_off():
                return []
            theirs = pure.objects()
            if [po.type for po in theirs] != [po.type for po in objects]:
                return []
            return [(po.id, po.layer) for po in theirs if not po.shown]
        except Exception:  # noqa: BLE001 - the parser's trouble with a file PDFium reads: PDFium's answers
            return []

    def _walk(self, out: list[PageObject], form: ObjHandle | None, parent_matrix: Matrix,
              parent: PageObject | None) -> None:
        """The objects of the page (form None) or of a form object, in content order, each
        followed by what it holds."""
        count = R.FPDFPage_CountObjects(self.raw) if form is None else R.FPDFFormObj_CountObjects(form)
        for i in range(count):
            obj: ObjHandle = R.FPDFPage_GetObject(self.raw, i) if form is None else R.FPDFFormObj_GetObject(form, i)
            kind = R.FPDFPageObj_GetType(obj)
            matrix = mul(_obj_matrix(obj), parent_matrix)
            po = PageObject(id=len(out), type=kind, matrix=matrix, parent=parent.id if parent is not None else None,
                            children=[], clip=None, marks=_marks(obj), shown=True,
                            layer="")  # (`_left_out` says)
            out.append(po)
            self._handles.append(obj)
            if parent is not None:
                parent.children.append(po.id)
            if kind == OBJ_FORM:
                self._walk(out, obj, matrix, po)

    def _handle(self, obj: int) -> ObjHandle:
        self.objects()
        if not isinstance(obj, int) or not 0 <= obj < len(self._handles):
            raise PdfError(f"page {self.index} has no object {obj!r}")
        return self._handles[obj]

    def set_active(self, objects: Sequence[int], active: bool) -> None:
        for obj in objects:
            R.FPDFPageObj_SetIsActive(self._handle(obj), active)

    def set_hairline(self, width: float) -> None:
        self._hairline = width

    def _stroked_paths(self) -> list[tuple[ObjHandle, float, float]]:
        """Each stroked path's handle, its stroke width as PDFium keeps it (content space) and
        the scale its matrix draws that width at (page space): read once."""
        if self._strokes is None:
            out: list[tuple[ObjHandle, float, float]] = []
            fillmode, stroke = ctypes.c_int(), ctypes.c_int()
            width = ctypes.c_float()
            for po in self.objects():
                handle = self._handles[po.id]
                if po.type != OBJ_PATH or not R.FPDFPath_GetDrawMode(handle, fillmode, stroke) or not stroke.value:
                    continue
                a, b, c, d, _, _ = po.matrix
                scale = math.sqrt(abs(a * d - b * c))
                if scale > 0 and R.FPDFPageObj_GetStrokeWidth(handle, width):
                    out.append((handle, width.value, scale))
            self._strokes = out
        return self._strokes

    def _widened(self) -> list[tuple[ObjHandle, float]]:
        """The strokes drawn thinner than the hairline, set to it for a render: (handle, its own
        width) to set back."""
        if self._hairline <= 0:
            return []
        out: list[tuple[ObjHandle, float]] = []
        for handle, own, scale in self._stroked_paths():
            if own * scale < self._hairline:
                R.FPDFPageObj_SetStrokeWidth(handle, ctypes.c_float(self._hairline / scale))
                out.append((handle, own))
        return out

    # ------------------------------------------------------------------ text

    def textpage(self) -> pdfium.PdfTextPage:
        if self._textpage is None:
            self._textpage = self._live().get_textpage()
        return self._textpage

    def _font(self, font: FontHandle | None, tp: TextPageHandle, i: int, name_buf: ctypes.Array[ctypes.c_char],
              flags: ctypes.c_int) -> _FontInfo:
        key = _addr(font)
        fonts = self._font_info
        if key not in fonts:
            length = R.FPDFText_GetFontInfo(tp, i, name_buf, 256, flags)
            name = name_buf.raw[:max(0, length - 1)].decode("utf-8", "replace")
            if len(name) > 7 and name[6] == "+":
                name = name[7:]
            if font and R.FPDFFont_GetBaseFontName(font, None, 0) <= 1:
                name = "Type3"  # no base font: a Type 3 font (glyphs drawn by procedures)
            asc, dsc = ctypes.c_float(), ctypes.c_float()
            if font:
                R.FPDFFont_GetAscent(font, ctypes.c_float(1.0), asc)
                R.FPDFFont_GetDescent(font, ctypes.c_float(1.0), dsc)
            program = _font_program(font) if font else b""
            ascent, descent = font_metrics(asc.value, dsc.value, program)
            font_id = -1
            if font:
                font_id = len(self._fonts)
                self._fonts.append(font)
            fonts[key] = _FontInfo(font_id=font_id, name=name, ascent=ascent, descent=descent,
                                   texts=glyph_texts(program), codes=encoded_texts(program),
                                   stroke=draws_stroke(program))
        return fonts[key]

    def chars(self) -> list[Char]:
        objects = self.objects()
        tp: TextPageHandle | None = self.textpage().raw
        if tp is None:
            raise PdfError(f"page {self.index}: its text page is closed")
        n = R.FPDFText_CountChars(tp)
        name_buf = ctypes.create_string_buffer(256)
        flags = ctypes.c_int()
        x, y = ctypes.c_double(), ctypes.c_double()
        loose = R.FS_RECTF()
        m = R.FS_MATRIX()
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        tl, tr, tb, tt = (ctypes.c_double() for _ in range(4))
        paints = self._painting()
        alpha = 0
        out: list[Char] = []
        space: tuple[int, Point] | None = None  # the last generated space's text object and origin
        last_loose: Box = (0.0, 0.0, 0.0, 0.0)  # out[-1]'s loose box, PDF user space (with its merged chars')
        infos: dict[int, _FontInfo] = {}  # font id -> what was read of it (api.unread_text)
        for i in range(n):
            u = R.FPDFText_GetUnicode(tp, i)
            obj = R.FPDFText_GetTextObject(tp, i)
            if R.FPDFText_IsGenerated(tp, i):
                R.FPDFText_GetCharOrigin(tp, i, x, y)
                space = (_addr(obj), self.point(x.value, y.value)) if obj else None
                continue
            font: FontHandle | None = R.FPDFTextObj_GetFont(obj) if obj else None
            info = self._font(font, tp, i, name_buf, flags)
            infos[info.font_id] = info
            name, ascent, descent = info.name, info.ascent, info.descent
            text = chr(u)
            # No Unicode for the glyph: the text page reports its character code instead
            map_error = bool(R.FPDFText_HasUnicodeMapError(tp, i))
            if R.FPDFText_IsHyphen(tp, i):
                text = "-"  # a hyphen ending a line: the text page reports it as U+0002
            elif map_error and name != "Type3" and u in info.texts:
                text = info.texts[u]  # a TeX glyph name PDFium does not know (LuaTeX's MSAM10 ▶)
            elif map_error and name != "Type3" or u == 0 and name == "Type3":
                # no Unicode for the glyph (TeX math extension fonts): not its character code; a
                # ToUnicode's U+0000 is the font's code 0 (OT1's Γ through mutool: api.unread_text)
                text = chr(0xFFFD)
            R.FPDFText_GetCharOrigin(tp, i, x, y)
            R.FPDFText_GetLooseCharBox(tp, i, loose)
            R.FPDFText_GetMatrix(tp, i, m)
            R.FPDFText_GetCharBox(tp, i, tl, tr, tb, tt)
            ink = self.space.box(tl.value, tb.value, tr.value, tt.value)
            size: float = R.FPDFText_GetFontSize(tp, i) * math.sqrt(abs(m.a * m.d - m.b * m.c))  # as drawn
            ux, uy = self.space.direction(m.a, m.b)  # baseline direction, page space (y down)
            ox, oy = self.point(x.value, y.value)
            oid = self._ids.get(_addr(obj), NO_OBJECT) if obj else NO_OBJECT
            # an /ActualText char's loose box is its slice of the object's ink (api.actual_text)
            actual = oid != NO_OBJECT and actual_text(objects[oid].marks)
            user_loose: Box = (loose.left, loose.bottom, loose.right, loose.top)
            if actual:
                user_loose = with_origin(user_loose, (x.value, y.value))
            # PDFium's loose box reaches to the advance or to the glyph's ink, whichever is
            # further (an italic f overhangs), from the origin or the ink (a y's tail:
            # PageSpace.loose_advance). Where the ink stops short of its far side, it is the
            # advance; otherwise the font's width for the character is, where the font draws one
            # glyph for it (`_drawn_width`).
            # FPDFFont_GetGlyphWidth takes a Unicode value and looks its code up again, so a
            # character with no Unicode keeps its loose box: its code (CMEX's radical 0x70) is no
            # Unicode the font maps back, and the lookup's miss is code 0's width (parenleftbig,
            # 5.0 pt for an 11.1 pt radical whose overbar then stood apart from it). A letter of a
            # joining script keeps it too: the font's width is its isolated form's, not the joined
            # one drawn, whose ink reaches both edges (api.joins). An /ActualText char keeps it too:
            # the width for its Unicode is no glyph's it draws.
            loose_advance = self.space.loose_advance(user_loose, (ox, oy), (ux, uy), ink)
            advance = loose_advance
            exact = True
            if ux > AXIS and not map_error and not joins(u) and not actual:
                if self.space.ends_together((tl.value, tb.value, tr.value, tt.value),
                                            (loose.left, loose.bottom, loose.right, loose.top)):
                    width = ctypes.c_float()
                    if font and R.FPDFFont_GetGlyphWidth(font, u, ctypes.c_float(size), width) and width.value > 0:
                        # (the font's width at the size drawn, stretched as the glyph is)
                        font_width = width.value * stretch_across(m.a, m.b, m.c, m.d)
                        advance = self._drawn_width(font, u, (x.value, y.value), R.FPDFText_GetFontSize(tp, i),
                                                    (m.a, m.b, m.c, m.d), ink, size, font_width, loose_advance)
                        exact = advance > font_width
            # A character no text object draws (a space the text page put into a right-to-left
            # run) has no colour of its own: it keeps the one before it (r, g, b, a are unchanged)
            R.FPDFText_GetFillColor(tp, i, r, g, b, a)
            color = (r.value << 16) | (g.value << 8) | b.value
            box = char_box(ox, oy, ux, uy, advance, size, ascent, descent)
            if obj:  # (as its transparency groups show it: `pure.painted.grouped_alpha`)
                alpha = grouped_alpha(a.value, paints[oid]) if oid != NO_OBJECT else a.value
            drawn = Char(c=text, font=name, size=size, color=color, alpha=alpha, origin=(ox, oy), box=box,
                         dir=(ux, uy), obj=oid, font_id=info.font_id, advance=advance, synthetic=False,
                         ascent=ascent, descent=descent, exact_advance=exact, ink=ink)
            if space is not None and info.stroke and space[0] == _addr(obj):
                stroke = dropped_stroke(drawn, space[1])
                if stroke is not None:
                    out.append(stroke)  # (api.dropped_stroke: Ł's stroke after a word space)
            space = None
            prev = out[-1] if out else None
            if prev is not None and prev.obj == oid and prev.origin == (ox, oy) and " " not in (prev.c, text):
                # One glyph for several characters (a ligature): PDFium repeats the glyph's
                # position and box for each of them. The glyph's advance is the loose box. A
                # space the text page put into a right-to-left run at a glyph's origin is no part
                # of it: merged, ' ׁ' (a shin dot) and ' لا' took the space's 10.91 and 6.55 pt for
                # their advances, and the word space after لا was gone (`bidi.visual_chars` drops it).
                # The chars of one /ActualText glyph are slices of its ink: the glyph's loose box is
                # their union (api.actual_text), and its width the font's for the ligature drawn.
                prev.c = LIGATURES.get(prev.c + text, prev.c + text)
                last_loose = box_union(last_loose, user_loose)
                prev.ink = box_union(prev.ink, ink)
                prev.advance = max(prev.advance, self.space.loose_advance(last_loose, (ox, oy), (ux, uy), prev.ink))
                prev.exact_advance = True
                ligature = LIGATURES.get(unicodedata.normalize("NFKC", prev.c)) if actual and ux > AXIS else None
                if ligature is not None and font:
                    width = self._ligature_width(font, ord(ligature), (x.value, y.value), R.FPDFText_GetFontSize(tp, i),
                                                 (m.a, m.b, m.c, m.d), prev.ink, size)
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
                font_info = infos[ch.font_id]  # (a ToUnicode's control or unassigned code point)
                ch.c = unread_text(ch.c, font_info.name, font_info.codes)
        # PDFium's text page puts the objects of a line in reading order; keep content order
        # (a big operator's limits, accents), as the span rules expect. Ids are content order.
        return [ch for _, ch in sorted(enumerate(out), key=lambda e: (e[1].obj, e[0]))]

    def _drawn_width(self, font: FontHandle, u: int, origin: Point, font_size: float,
                     matrix: tuple[float, float, float, float], ink: Box, size: float, width: float,
                     loose: float) -> float:
        """The advance of a char whose ink reaches its loose box's far side, from the font's
        `width` for its Unicode u and its `loose` advance (`api.drawn_width`): the width where
        the glyph FPDFFont_GetGlyphPath gives for u lies where the char's ink does. A font not
        embedded keeps its width: its substitute's path is bent to the /Widths width (a multiple
        master blend), and the path's lookup would move that blend. So does a glyph with no
        path: a Type 3 font's (no face), an empty or missing one (the f of an ﬀ subset without f)."""
        if R.FPDFFont_GetIsEmbedded(font) != 1:
            return width
        path = self._glyph_path(font, u, font_size)
        return drawn_width(self.space, path, origin, font_size, matrix, ink, size, width, loose) if path else width

    def _ligature_width(self, font: FontHandle, u: int, origin: Point, font_size: float,
                        matrix: tuple[float, float, float, float], ink: Box, size: float) -> float | None:
        """The font's width for the ligature u (a presentation form, LIGATURES) a run of
        /ActualText chars draws (api.actual_text), stretched as drawn, where the font has a glyph
        for u whose path lies on their `ink` (api.width_on_ink); None elsewhere, and for a font
        not embedded (`_drawn_width`)."""
        width = ctypes.c_float()
        if R.FPDFFont_GetIsEmbedded(font) != 1 or not R.FPDFFont_GetGlyphWidth(font, u, ctypes.c_float(size), width) \
                or width.value <= 0:
            return None
        return width_on_ink(self.space, self._glyph_path(font, u, font_size), origin, font_size, matrix, ink, size,
                            width.value * stretch_across(matrix[0], matrix[1], matrix[2], matrix[3]))

    def _glyph_path(self, font: FontHandle, u: int, font_size: float) -> list[Point]:
        """FPDFFont_GetGlyphPath's points (em units) for the Unicode value u, read once per font;
        empty where the font has no path for it."""
        key = (_addr(font), u)
        path = self._glyph_paths.get(key)
        if path is None:
            path = []
            handle = R.FPDFFont_GetGlyphPath(font, u, ctypes.c_float(font_size))
            if handle:
                px, py = ctypes.c_float(), ctypes.c_float()
                for k in range(R.FPDFGlyphPath_CountGlyphSegments(handle)):
                    segment = R.FPDFGlyphPath_GetGlyphPathSegment(handle, k)
                    if segment and R.FPDFPathSegment_GetPoint(segment, px, py):
                        path.append((px.value, py.value))
            self._glyph_paths[key] = path
        return path

    def glyph_widths(self, requests: Sequence[tuple[int, str, float]]) -> list[float | None]:
        self._live()  # (a released page's fonts went with it)
        out: list[float | None] = []
        w = ctypes.c_float()
        for font_id, c, size in requests:
            font = self._fonts[font_id] if isinstance(font_id, int) and 0 <= font_id < len(self._fonts) else None
            # PDFium looks the character up as a wchar_t, 16 bits on Windows: a character past
            # U+FFFF would be measured as another one (U+1D400 as U+D400), so it has no width here
            ok = font is not None and len(c) == 1 and ord(c) <= 0xFFFF and \
                bool(R.FPDFFont_GetGlyphWidth(font, ord(c), ctypes.c_float(size), w))
            out.append(w.value if ok else None)
        return out

    # ------------------------------------------------------------------ paths

    def _painting(self) -> list[Painted]:
        """How each object paints where PDFium's API does not say (`pure.painted`), by id, from
        the pure parser's objects: PDFium's one for one, which they are on every test page. Asked
        only of a page with a form PDFium calls transparent (a transparency group, a soft mask, an
        alpha or a blend mode: which, it does not say) or whose resources can paint a pattern
        (`names_patterns`, read without its content), so most pages are parsed once; PLAIN for
        each object where the parser does not read the file or names other objects than PDFium
        (PDFium's answers then stand alone)."""
        if self._paint is None:
            objects = self.objects()
            self._paint = [PLAIN] * len(objects)
            grouped = any(po.type == OBJ_FORM and R.FPDFPageObj_HasTransparency(self._handles[po.id])
                          for po in objects)
            try:
                pure = self._pure.page(self.index)
                if pure is not None and (grouped or pure.names_patterns()):
                    paint = pure.painted()
                    if [po.type for po in pure.objects()] == [po.type for po in objects]:
                        self._paint = paint
            except Exception:  # noqa: BLE001 - the parser's trouble with a file PDFium reads: PDFium's answers
                pass
        return self._paint

    def drawings(self) -> list[Drawing]:
        out: list[Drawing] = []
        masks = self._mask_fills()
        paints = self._painting()
        for po in self.objects():
            handle = self._handles[po.id]
            if po.id in masks and _is_active(handle):
                painted = mask_fill(po.matrix, masks[po.id], po.id)  # (api.paints_its_box)
                if painted is not None:
                    out.append(painted)
                continue
            if po.type != OBJ_PATH or not _is_active(handle):
                continue
            paint = paints[po.id]
            fillmode, stroke = ctypes.c_int(), ctypes.c_int()
            if not R.FPDFPath_GetDrawMode(handle, fillmode, stroke):
                continue
            if fillmode.value:
                fill = _rgba(R.FPDFPageObj_GetFillColor, handle)
                path = self._trace(po, True)
                if path:
                    items, rect = path
                    opacity = fill[3] / 255 if fill is not None else 1.0
                    out.append(fill_drawing(
                        items=items, rect=rect, even_odd=fillmode.value == 1,
                        fill=(fill[0] / 255, fill[1] / 255, fill[2] / 255) if fill is not None else None,
                        pattern=paint.fill_pattern, fill_opacity=opacity * paint.group_alpha, obj=po.id,
                        # transparency without alpha: a soft mask (or a blend mode), its own or a group's
                        soft_mask=opacity == 1.0 and bool(R.FPDFPageObj_HasTransparency(handle))
                        or paint.group_masked))
            if stroke.value:
                color = _rgba(R.FPDFPageObj_GetStrokeColor, handle)
                width = ctypes.c_float()
                R.FPDFPageObj_GetStrokeWidth(handle, width)
                a, b, c, d, _, _ = po.matrix
                path = self._trace(po, False)
                if path:
                    items, rect = path
                    scale = math.sqrt(abs(a * d - b * c))
                    dash, phase = _dash(handle)
                    add_stroke(out, items=items, rect=rect,
                               color=(color[0] / 255, color[1] / 255, color[2] / 255) if color is not None else None,
                               pattern=paint.stroke_pattern,
                               stroke_opacity=(color[3] / 255 if color is not None else 1.0) * paint.group_alpha,
                               width=width.value * scale, dash=tuple(v * scale for v in dash),
                               dash_phase=phase * scale, cap=line_cap(R.FPDFPageObj_GetLineCap(handle)), obj=po.id)
        return out

    def _mask_fills(self) -> dict[int, tuple[int, int, int, int]]:
        """The image masks that paint all of their box (api.paints_its_box), by object id, with
        their fill colour: an image with no colour space (FPDFImageObj_GetImageMetadata's
        FPDF_COLORSPACE_UNKNOWN) at 1 bpp of at most MASK_FILL_SAMPLES samples, rendered opaque
        in its fill colour."""
        if self._painting_masks is None:
            found: dict[int, tuple[int, int, int, int]] = {}
            w, h = ctypes.c_uint(), ctypes.c_uint()
            meta = R.FPDF_IMAGEOBJ_METADATA()
            for po in self.objects():
                if po.type != OBJ_IMAGE:
                    continue
                handle = self._handles[po.id]
                if not R.FPDFImageObj_GetImagePixelSize(handle, w, h) or w.value * h.value > MASK_FILL_SAMPLES \
                        or not R.FPDFImageObj_GetImageMetadata(handle, self.raw, meta) \
                        or meta.colorspace != R.FPDF_COLORSPACE_UNKNOWN or meta.bits_per_pixel != 1:
                    continue
                fill = _rgba(R.FPDFPageObj_GetFillColor, handle)
                if fill is not None and paints_its_box(self._rendered_image(handle), fill):
                    found[po.id] = fill
            self._painting_masks = found
        return self._painting_masks

    def _trace(self, po: PageObject, filled: bool) -> tuple[list[DrawingItem], Box] | None:
        """`trace` of the object's path, worked out once per way of painting it: each answer
        gets a list of its own (the items are tuples), as a fresh trace would give."""
        key = (po.id, filled)
        if key not in self._traced:
            self._traced[key] = trace(self._segments(po), filled)
        path = self._traced[key]
        return None if path is None else (list(path[0]), path[1])

    def _segments(self, po: PageObject) -> list[Segment]:
        if po.id not in self._segment_cache:
            self._segment_cache[po.id] = self._read_segments(po)
        return self._segment_cache[po.id]

    def _read_segments(self, po: PageObject) -> list[Segment]:
        handle = self._handles[po.id]
        a, b, c, d, e, f = po.matrix
        x, y = ctypes.c_float(), ctypes.c_float()
        out: list[Segment] = []
        for i in range(R.FPDFPath_CountSegments(handle)):
            seg = R.FPDFPath_GetPathSegment(handle, i)
            R.FPDFPathSegment_GetPoint(seg, x, y)
            px, py = x.value, y.value
            out.append((R.FPDFPathSegment_GetType(seg), a * px + c * py + e, b * px + d * py + f,
                        bool(R.FPDFPathSegment_GetClose(seg))))
        return out

    # ------------------------------------------------------------------ images, links

    def _container_matrix(self, po: PageObject) -> Matrix:
        return self.objects()[po.parent].matrix if po.parent is not None else self.to_page

    def object_bounds(self) -> list[Box]:
        if self._bounds is None:
            self._bounds = [self._bounds_of(po) for po in self.objects()]
        return list(self._bounds)

    def _bounds_of(self, po: PageObject) -> Box:
        handle = self._handles[po.id]
        if po.type == OBJ_PATH:
            path = self._trace(po, True)
            width = ctypes.c_float()
            if path and R.FPDFPageObj_GetStrokeWidth(handle, width):
                a, b, c, d, _, _ = po.matrix
                half = width.value * math.sqrt(abs(a * d - b * c)) / 2
                x0, y0, x1, y1 = path[1]
                return x0 - half, y0 - half, x1 + half, y1 + half
        l, b, r, t = (ctypes.c_float() for _ in range(4))
        if not R.FPDFPageObj_GetBounds(handle, l, b, r, t):
            return 0.0, 0.0, 0.0, 0.0
        return transform_box((l.value, b.value, r.value, t.value), self._container_matrix(po))

    def _clip_box(self, po: PageObject) -> Box | None:
        """Bounding box of an object's clip path in page space (paths of a clip intersect)."""
        clip = R.FPDFPageObj_GetClipPath(self._handles[po.id])
        if not clip:
            return None
        m = self._container_matrix(po)
        x, y = ctypes.c_float(), ctypes.c_float()
        box: Box | None = None
        for k in range(R.FPDFClipPath_CountPaths(clip)):
            pts: list[Point] = []
            for s in range(R.FPDFClipPath_CountPathSegments(clip, k)):
                R.FPDFPathSegment_GetPoint(R.FPDFClipPath_GetPathSegment(clip, k, s), x, y)
                pts.append((x.value, y.value))
            if not pts:
                continue
            b = transform_box((min(p[0] for p in pts), min(p[1] for p in pts),
                               max(p[0] for p in pts), max(p[1] for p in pts)), m)
            box = b if box is None else _intersect(box, b)
        return box

    def _clipped(self, po: PageObject, box: Box) -> Box:
        """The box cut by the object's clip and those of the forms around it."""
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

    def images(self) -> list[ImageInfo]:
        out: list[ImageInfo] = []
        w, h = ctypes.c_uint(), ctypes.c_uint()
        for po in self.objects():
            handle = self._handles[po.id]
            if po.type == OBJ_SHADING and _is_active(handle):
                # A shading paints its clip area. Like MuPDF, report it as an image on whole
                # points, one pixel per point.
                box = self._clipped(po, self._bounds_of(po))
                x0, y0 = math.floor(box[0] + 1e-3), math.floor(box[1] + 1e-3)
                x1, y1 = math.ceil(box[2] - 1e-3), math.ceil(box[3] - 1e-3)
                if x1 > x0 and y1 > y0:
                    out.append(ImageInfo(bbox=(x0, y0, x1, y1), width=x1 - x0, height=y1 - y0, object=po.id,
                                          digest=""))
                continue
            if po.type != OBJ_IMAGE or not _is_active(handle) or po.id in self._mask_fills():
                continue  # (an image mask painting its box is a drawing: api.paints_its_box)
            full = self._unit_box(po)
            box = self._clipped(po, full)  # \includegraphics[trim, clip]: only the clipped part shows
            if box[2] <= box[0] or box[3] <= box[1]:
                box = full
            R.FPDFImageObj_GetImagePixelSize(handle, w, h)
            out.append(ImageInfo(bbox=box, width=w.value, height=h.value, object=po.id,
                                  digest=image_digest(_buffer(R.FPDFImageObj_GetImageDataRaw, handle))))
        return out

    def embedded_image(self, obj: int) -> EmbeddedImage | None:
        handle = self._handle(obj)
        po = self.objects()[obj]
        if po.type != OBJ_IMAGE:
            return None
        w, h = ctypes.c_uint(), ctypes.c_uint()
        R.FPDFImageObj_GetImagePixelSize(handle, w, h)
        meta = R.FPDF_IMAGEOBJ_METADATA()
        R.FPDFImageObj_GetImageMetadata(handle, self.raw, meta)
        filters: list[str] = []
        for i in range(R.FPDFImageObj_GetImageFilterCount(handle)):
            size = R.FPDFImageObj_GetImageFilter(handle, i, None, 0)
            buf = ctypes.create_string_buffer(size)
            R.FPDFImageObj_GetImageFilter(handle, i, buf, size)
            filters.append(buf.raw[:max(0, size - 1)].decode("ascii", "replace"))
        a, b, c, d, _, _ = po.matrix
        full = self._unit_box(po)
        box = self._clipped(po, full)
        # In page space (y down) an upright image has a > 0 and d < 0: PDF's unit square starts
        # at the image's bottom left, so its rows run the other way. b/c turn it, a < 0 mirrors
        # it left to right, d > 0 top to bottom.
        upright = abs(b) < 1e-6 * max(1.0, abs(a)) and abs(c) < 1e-6 * max(1.0, abs(d)) and a > 0 and d < 0
        img = self._image_pixels(handle)
        # A soft mask is not in `pixels` (FPDFImageObj_GetBitmap leaves it out) and not in
        # FPDFPageObj_HasTransparency either; the rasterisation is what shows it. An opaque
        # image renders alpha 255 everywhere, even at its rim.
        drawn = self._rendered_image(handle)
        return EmbeddedImage(
            px=(w.value, h.value), box=box, matrix=po.matrix, filters=filters,
            colorspace=COLOR_SPACES.get(meta.colorspace, str(meta.colorspace)),
            bpp=meta.bits_per_pixel, dpi=(meta.horizontal_dpi, meta.vertical_dpi),
            raw=_buffer(R.FPDFImageObj_GetImageDataRaw, handle),
            decoded_size=R.FPDFImageObj_GetImageDataDecoded(handle, None, 0),
            clipped=any(abs(box[k] - full[k]) > 0.01 for k in range(4)),
            upright=upright, blended=bool(R.FPDFPageObj_HasTransparency(handle)),
            transparent=drawn is None or drawn.shape[2] == 4 and bool((drawn[..., 3] < 255).any()),
            pixels=img, rendered=drawn)

    @staticmethod
    def _image_pixels(handle: ObjHandle) -> Pixels | None:
        bitmap: BitmapHandle = R.FPDFImageObj_GetBitmap(handle)
        try:
            return _bitmap_array(bitmap)
        finally:
            if bitmap:
                R.FPDFBitmap_Destroy(bitmap)

    def _rendered_image(self, handle: ObjHandle) -> Pixels | None:
        """The image object rasterised by PDFium with its matrix, mask and colour space applied:
        upright, in page orientation, on a transparent ground where a mask makes it see-through.
        (PDFium draws it in PDF user space: turned as the page shows it, `PageSpace.shown`.)"""
        bitmap: BitmapHandle = R.FPDFImageObj_GetRenderedBitmap(self.pdf.raw, self.raw, handle)
        try:
            pixels = _bitmap_array(bitmap)
            return None if pixels is None else self.space.shown(pixels)
        finally:
            if bitmap:
                R.FPDFBitmap_Destroy(bitmap)

    def links(self) -> list[Link]:
        pdf = self.pdf.raw
        out: list[Link] = []
        pos = ctypes.c_int(0)
        link = R.FPDF_LINK()
        rect = R.FS_RECTF()
        while R.FPDFLink_Enumerate(self.raw, pos, link):
            if not R.FPDFLink_GetAnnotRect(link, rect):
                continue
            x0, y0 = self.point(rect.left, rect.top)
            x1, y1 = self.point(rect.right, rect.bottom)
            bbox = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            dest = R.FPDFLink_GetDest(pdf, link)
            action = R.FPDFLink_GetAction(link)
            if not dest and action and R.FPDFAction_GetType(action) == R.PDFACTION_GOTO:
                dest = R.FPDFAction_GetDest(pdf, action)
            if dest:
                page: int = R.FPDFDest_GetDestPageIndex(pdf, dest)
                if page >= 0:
                    out.append(PageLink(bbox=bbox, page=page))
            elif action and R.FPDFAction_GetType(action) == R.PDFACTION_URI:
                size = R.FPDFAction_GetURIPath(pdf, action, None, 0)
                buf = ctypes.create_string_buffer(size)
                R.FPDFAction_GetURIPath(pdf, action, buf, size)
                uri = buf.raw[:max(0, size - 1)].decode("utf-8", "replace")
                if uri:
                    out.append(UriLink(bbox=bbox, uri=uri))
        return out

    # ------------------------------------------------------------------ rendering

    # The contract's defaults (api.PdfPage.render): its callers are outside pdf/.
    def render(self, zoom: float, clip: Box | None, transparent: bool) -> Pixels:
        ix0, iy0, w, h = pixel_bounds(zoom, clip if clip is not None else self.rect)
        bitmap = R.FPDFBitmap_Create(w, h, 1 if transparent else 0)
        widened = self._widened()  # (the path objects draw with their graph state: no content regenerated)
        try:
            R.FPDFBitmap_FillRect(bitmap, 0, 0, w, h, 0x00000000 if transparent else 0xFFFFFFFF)
            # PDFium's display matrix turns the page by /Rotate, as our page space does (api.render_matrix)
            matrix = R.FS_MATRIX(*render_matrix(zoom, ix0, iy0))
            clipping = R.FS_RECTF(0, 0, w, h)
            # NO_NATIVETEXT: on macOS PDFium would draw text through CoreGraphics instead of its own
            # FreeType/AGG path (CFX_AggDeviceDriver::DrawDeviceText); everywhere else it changes nothing
            R.FPDF_RenderPageBitmapWithMatrix(bitmap, self.raw, matrix, clipping, R.FPDF_ANNOT | R.FPDF_NO_NATIVETEXT)
            stride = R.FPDFBitmap_GetStride(bitmap)
            buf = R.FPDFBitmap_GetBuffer(bitmap)
            data = np.ctypeslib.as_array(ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)), shape=(h * stride,))
            bgrx = data.reshape(h, stride)[:, :w * 4].reshape(h, w, 4)
            return _swapped(bgrx, 4 if transparent else 3)
        finally:
            for handle, own in widened:
                R.FPDFPageObj_SetStrokeWidth(handle, ctypes.c_float(own))
            R.FPDFBitmap_Destroy(bitmap)


class _PureReader:
    """The pure parser's reading of a document's file, opened the first time a page is asked of
    it: what PDFium's API does not say of a page (`Page._painting`). Its own object, which the
    pages hold rather than their Document (no cycle)."""

    def __init__(self, source: str | bytes) -> None:
        self._source = source
        self._doc: PureDocument | None = None
        self._read = False

    def page(self, index: int) -> PurePage | None:
        """Page `index` as the pure parser reads it, None where it does not read the file."""
        if not self._read:
            self._read = True
            from .pure.backend import Document as PureDocument
            try:
                self._doc = PureDocument(self._source)
            except PdfError:
                self._doc = None
        if self._doc is None:
            return None
        try:
            return self._doc[index]
        except PdfError:
            return None

    def release(self, index: int) -> None:
        if self._doc is not None:
            self._doc.release(index)

    def close(self) -> None:
        if self._doc is not None:
            self._doc.close()
            self._doc = None


class Document:
    def __init__(self, source: str | Path | bytes) -> None:
        self.path: Path | None
        self._source: bytes | str
        if isinstance(source, bytes):
            self.path, self._source = None, source
        else:
            self.path, self._source = Path(source), str(source)
        try:
            self.pdf = pdfium.PdfDocument(self._source)
        except pdfium.PdfiumError as e:
            raise PdfError(str(e)) from e
        self._pages: dict[int, Page] = {}
        self.pure = _PureReader(self._source)

    def pure_page(self, index: int) -> PurePage | None:
        """Page `index` as the pure parser reads this file (`_PureReader.page`)."""
        return self.pure.page(index)

    def __len__(self) -> int:
        return len(self.pdf)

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
        index = index + len(self) if index < 0 else index
        page = self._pages.pop(index, None)
        if page is not None:
            page.release()
        self.pure.release(index)  # (what `_painting` asked of it goes with the page)

    def __enter__(self) -> Document:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @property
    def metadata(self) -> Metadata:
        # FPDF_GetMetaText itself: pypdfium2's get_metadata_dict reads six more keys and decodes
        # strictly, so a lone surrogate in any of them (a UTF-16 /Author cut in half) raises
        return Metadata(title=self._utf16(R.FPDF_GetMetaText, b"Title\x00"),
                        producer=self._utf16(R.FPDF_GetMetaText, b"Producer\x00"))

    def label(self, index: int) -> str:
        return self._utf16(R.FPDF_GetPageLabel, index)

    def _utf16(self, call: Callable[..., int], arg: bytes | int) -> str:
        """A UTF-16LE answer with its terminator, errors replaced (pypdfium2 decodes strictly)."""
        size = call(self.pdf.raw, arg, None, 0)
        buf = ctypes.create_string_buffer(size)
        call(self.pdf.raw, arg, buf, size)
        return buf.raw[:max(0, size - 2)].decode("utf-16-le", "replace")

    def named_dests(self) -> list[tuple[str, int]]:
        out: list[tuple[str, int]] = []
        for i in range(R.FPDF_CountNamedDests(self.pdf.raw)):
            size = ctypes.c_long(0)
            R.FPDF_GetNamedDest(self.pdf.raw, i, None, ctypes.byref(size))
            if size.value <= 0:
                continue
            buf = ctypes.create_string_buffer(size.value)
            dest = R.FPDF_GetNamedDest(self.pdf.raw, i, buf, ctypes.byref(size))
            if dest:
                name = buf.raw[:size.value].decode("utf-16-le", "replace").rstrip("\x00")
                out.append((name, R.FPDFDest_GetDestPageIndex(self.pdf.raw, dest)))
        return out

    # The contract's defaults (api.PdfDocument.save): its callers are outside pdf/.
    def save(self, *, pages: Sequence[int] | None, boxes: Mapping[int, Box] | None) -> bytes:
        keep = set(range(len(self))) if pages is None else set(pages)
        edited = pdfium.PdfDocument(self._source)  # a copy: this document stays as it is
        try:
            for index, area in (boxes.items() if boxes is not None else ()):
                box = self[index].space.user_box(area)  # (the page keeps its /Rotate)
                raw = edited[index].raw
                R.FPDFPage_SetMediaBox(raw, *box)
                R.FPDFPage_SetCropBox(raw, *box)
            for index in reversed(range(len(self))):
                if index not in keep:
                    edited.del_page(index)
            buf = io.BytesIO()
            edited.save(buf)
            return buf.getvalue()
        finally:
            edited.close()

    def close(self) -> None:
        for page in self._pages.values():
            page.release()
        self._pages.clear()
        self.pure.close()
        self.pdf.close()


class PdfiumBackend:
    name = "pdfium"

    def open(self, source: str | Path | bytes) -> Document:
        return Document(source)
