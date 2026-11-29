"""The PDF backend contract (beamer2slides/pdf/api.py) and its implementations.

- Contract tests run against every backend in $B2S_TEST_PDF_BACKENDS (default: pdfium, sandbox
  and pure), so a new backend is checked by naming it there (a spec as for $B2S_PDF_BACKEND).
  Rendering is checked on the backends that draw (`api.renders`). How close the pure Python
  reader comes to PDFium is tests/test_pure_pdf.py's.
- The sandbox must agree with PDFium on everything, value for value: it is PDFium, one process away.
- The wire format and the worker are tested for what they refuse and how they fail.
- The pipeline through the sandbox giving the very same files as in process was measured on all 48
  test decks when the sandbox was written (docs/pdf-backend.md); here one deck keeps it honest."""

import dataclasses
import io
import json
import os
import textwrap
import unicodedata
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from beamer2slides import interpreter, pdf
from beamer2slides.devtools import render_torture_text as T
from beamer2slides.json_types import Json
from beamer2slides.pdf import api, wire
from beamer2slides.pdf.api import (NO_OBJECT, OBJ_FORM, OBJ_IMAGE, OBJ_PATH, OBJ_SHADING, OBJ_TEXT, Char,
                                   PdfBackend, PdfDocument, PdfError, PdfPage, char_box, pixel_bounds)
from beamer2slides.pdf.pure import foxit
from beamer2slides.pdf.sandbox import SandboxBackend, Worker

pytestmark = pytest.mark.xdist_group("pdf_backend")  # one worker: the sandbox processes are shared

HERE = Path(__file__).parent
OUT = HERE / "decks" / "out"
BLOCKS = OUT / "04_theme_blocks.pdf"      # blocks: soft masks, shadings, forms; internal links
IMAGES = OUT / "23_raster_images.pdf"     # raster images every way (tests/test_raster_images.py)
BASIC = OUT / "01_basic.pdf"              # navigation links, named destinations, labels
PDFS = [BLOCKS, IMAGES, BASIC]
built = pytest.mark.skipif(not all(p.exists() for p in PDFS), reason="no test PDFs built")

SPECS = [s.strip() for s in os.environ.get("B2S_TEST_PDF_BACKENDS", "pdfium,sandbox,pure").split(",")
         if s.strip()]
_backends: dict[str, PdfBackend] = {}


def get_backend(spec: str) -> PdfBackend:
    if spec not in _backends:
        _backends[spec] = pdf.resolve(spec)
    return _backends[spec]


@pytest.fixture(params=SPECS)
def backend(request: pytest.FixtureRequest) -> PdfBackend:
    spec = request.param
    assert isinstance(spec, str)
    return get_backend(spec)


@pytest.fixture(scope="module", autouse=True)
def _shutdown() -> Iterator[None]:
    yield
    for b in _backends.values():
        if isinstance(b, SandboxBackend):
            b.shutdown()


# ---------------------------------------------------------------------- the contract


@built
@pytest.mark.parametrize("path", PDFS, ids=lambda p: p.stem)
def test_documents_and_pages_keep_the_contract(backend: PdfBackend, path: Path) -> None:
    doc = backend.open(path)
    try:
        assert isinstance(doc, PdfDocument) and len(doc) > 0
        assert doc[-1] is doc[len(doc) - 1] and doc[0] is doc[0]
        with pytest.raises(IndexError):
            doc[len(doc)]
        assert set(doc.metadata) == {"title", "producer"}
        assert all(isinstance(doc.label(i), str) for i in range(len(doc)))
        assert all(isinstance(n, str) and isinstance(p, int) for n, p in doc.named_dests())
        for page in doc:
            assert isinstance(page, PdfPage)
            check_page(page)
    finally:
        doc.close()


def check_page(page: PdfPage) -> None:
    assert page.rect == (0.0, 0.0, page.width, page.height)
    objects = page.objects()
    assert [po.id for po in objects] == list(range(len(objects)))
    for po in objects:
        assert po.type in (OBJ_TEXT, OBJ_PATH, OBJ_IMAGE, OBJ_SHADING, OBJ_FORM) and len(po.matrix) == 6
        if po.parent is not None:
            assert po.parent < po.id and objects[po.parent].type == OBJ_FORM and po.id in objects[po.parent].children
        assert not po.children or po.type == OBJ_FORM
    bounds = page.object_bounds()
    assert len(bounds) == len(objects) and all(len(b) == 4 and b[0] <= b[2] and b[1] <= b[3] for b in bounds)

    chars = page.chars()
    for ch in chars:
        assert ch.obj == NO_OBJECT or objects[ch.obj].type == OBJ_TEXT
        (ox, oy), (ux, uy) = ch.origin, ch.dir
        assert ch.box == pytest.approx(char_box(ox, oy, ux, uy, ch.advance, ch.size, ch.ascent, ch.descent))
        assert 0 <= ch.color <= 0xFFFFFF and ch.ascent > 0 >= ch.descent and not ch.synthetic
        assert not any("\ud800" <= u <= "\udfff" for u in ch.c)
        assert not any(u < " " for u in ch.c), f"a control character {ch.c!r}"
    drawn = [ch.obj for ch in chars if ch.obj != NO_OBJECT]
    assert drawn == sorted(drawn), "characters in content order"
    single = [ch for ch in chars if len(ch.c) == 1][:50]
    widths = page.glyph_widths([(ch.font_id, ch.c, ch.size) for ch in single])
    assert len(widths) == len(single) and all(w is None or w >= 0 for w in widths)

    for d in page.drawings():
        assert d["type"] in ("f", "s", "fs") and objects[d["object"]].type == OBJ_PATH
        assert d["items"] and all(item[0] in ("l", "c", "re", "qu") for item in d["items"])
        x0, y0, x1, y1 = d["rect"]
        assert x0 <= x1 and y0 <= y1
    for im in page.images():
        assert objects[im["object"]].type in (OBJ_IMAGE, OBJ_SHADING) and im["width"] > 0 and im["height"] > 0
        embedded = page.embedded_image(im["object"])
        assert (embedded is None) == (objects[im["object"]].type == OBJ_SHADING)
        # an image is named by its stream as stored, the same in every backend; a shading by nothing
        assert im["digest"] == ("" if embedded is None else api.image_digest(embedded.raw))
    text = next((po.id for po in objects if po.type == OBJ_TEXT), None)
    if text is not None:
        assert page.embedded_image(text) is None
    for link in page.links():
        assert ("page" in link) != ("uri" in link) and len(link["bbox"]) == 4


MISC = OUT / "14_misc.pdf"                # its "Hyphenation" frame breaks words at line ends


@pytest.mark.skipif(not MISC.exists(), reason="no test PDFs built")
def test_a_hyphen_ending_a_line_is_a_hyphen(backend: PdfBackend) -> None:
    """PDFium's text page marks a hyphen that ends a line and reports it as U+0002: the hyphen
    the page shows must come back, not a control character in the middle of a word."""
    doc = backend.open(MISC)
    try:
        page = next(p for p in doc if "".join(c.c for c in p.chars()).startswith("Hyphenation"))
        chars = page.chars()
        lines: dict[int, str] = {}
        for ch in chars:
            lines[round(ch.origin[1])] = lines.get(round(ch.origin[1]), "") + ch.c
        broken = [s for s in lines.values() if s.endswith("-")]
        assert len(broken) >= 3, lines
        check_page(page)
    finally:
        doc.close()


def math_extension_pdf() -> bytes:
    """A page of a CMEX10 subset as pdfTeX embeds it, rebuilt as a TrueType: code 0 parenleftbig
    (458/1000 em), code 0x70 radicalbig (1000/1000 em, its ink to 1020), neither with Unicode;
    code 0x41 an 'A' of the ToUnicode (500/1000 em, its ink to 700, an italic f's overhang)."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    from beamer2slides.devtools import render_torture_text as T

    def ink(x0: int, y0: int, x1: int, y1: int) -> object:
        pen = TTGlyphPen(None)
        pen.moveTo((x0, y0))
        pen.lineTo((x0, y1))
        pen.lineTo((x1, y1))
        pen.lineTo((x1, y0))
        pen.closePath()
        return pen.glyph()

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "parenleftbig", "radicalbig", "A"])
    fb.setupCharacterMap({})
    fb.setupGlyf({".notdef": ink(0, 0, 100, 100), "parenleftbig": ink(100, -1000, 400, 40),
                  "radicalbig": ink(110, -1160, 1020, 40), "A": ink(50, 0, 700, 700)})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "parenleftbig": (458, 100), "radicalbig": (1000, 110),
                               "A": (500, 50)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupPost()
    symbolic = CmapSubtable.newSubtable(4)  # (3, 0): a symbolic font's codes at 0xF000 + code
    symbolic.platformID, symbolic.platEncID, symbolic.language = 3, 0, 0
    symbolic.cmap = {0xF000: "parenleftbig", 0xF041: "A", 0xF070: "radicalbig"}
    fb.font["cmap"].tables = [symbolic]
    buf = io.BytesIO()
    fb.font.save(buf)
    data = buf.getvalue()
    widths = b" ".join([b"458"] + [b"0"] * 64 + [b"500"] + [b"0"] * 46 + [b"1000"])
    font = (b"<< /Type /Font /Subtype /TrueType /BaseFont /ABCDEF+CMEX10 /FirstChar 0 /LastChar 112"
            b" /Widths [%s] /Encoding << /Differences [0 /parenleftbig 65 /A 112 /radicalbig] >>"
            b" /FontDescriptor @1@ /ToUnicode @3@ >>" % widths)
    desc = (b"<< /Type /FontDescriptor /FontName /ABCDEF+CMEX10 /Flags 4 /FontBBox [-24 -2960 1454 772]"
            b" /ItalicAngle 0 /Ascent 40 /Descent -600 /CapHeight 0 /StemV 47 /FontFile2 @2@ >>")
    program = b"<< /Length %d /Length1 %d >>\nstream\n" % (len(data), len(data)) + data + b"\nendstream"
    cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /T def"
            b" 1 begincodespacerange <00> <FF> endcodespacerange 1 beginbfchar <41> <0041> endbfchar"
            b" endcmap CMapName currentdict /CMap defineresource pop end end")
    to_unicode = b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"
    spec = T.FontSpec(name="cmex", kind="truetype", objects=[font, desc, program, to_unicode],
                      codes=[0, 0x41, 0x70], two_byte=False)
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td <70> Tj ET BT /F0 10.9091 Tf 20 60 Td <00> Tj ET"
                       b" BT /F0 10.9091 Tf 20 20 Td <41> Tj ET", [spec])


def test_a_glyph_without_unicode_keeps_its_own_width(backend: PdfBackend) -> None:
    """Where a glyph's ink reaches its loose box's edge, its advance is the font's width
    (FPDFFont_GetGlyphWidth), which takes a Unicode value and looks the code up again. A glyph with
    no Unicode is reported by its code (CMEX's radicalbig 0x70), no Unicode the font maps back: the
    miss was code 0's width, parenleftbig's 4.996 pt for an 11.13 pt radical, whose overbar then
    stood 6 pt off its end as a figure of its own (a Boadilla block lost its panel and formula).
    It keeps its loose box; a glyph with Unicode still takes the font's width."""
    doc = backend.open(math_extension_pdf())
    try:
        size = 10.9091
        radical, paren, letter = sorted(doc[0].chars(), key=lambda c: c.origin[1])
        assert (radical.c, radical.font, paren.c, letter.c) == ("�", "CMEX10", "�", "A")
        assert radical.exact_advance and radical.advance == pytest.approx(1.020 * size, abs=0.01)
        assert radical.box[2] - radical.box[0] == pytest.approx(radical.advance)
        assert paren.advance == pytest.approx(0.458 * size, abs=0.01)
        assert not letter.exact_advance and letter.advance == pytest.approx(0.5 * size, abs=0.01)
    finally:
        doc.close()


def joined_letters_pdf() -> bytes:
    """A page of an Arabic face as LuaTeX embeds it, cut down: code 0x41 the isolated yeh
    (1000/1000 em), code 0x42 its medial form (320/1000 em, its ink from -20 to 340: joined on
    both sides), both U+064A in the ToUnicode; code 0x43 a Hebrew alef (600/1000 em, its ink to
    640, as an italic f's overhang). The page draws the medial yeh and the alef."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    from beamer2slides.devtools import render_torture_text as T

    def ink(x0: int, y0: int, x1: int, y1: int) -> object:
        pen = TTGlyphPen(None)
        pen.moveTo((x0, y0))
        pen.lineTo((x0, y1))
        pen.lineTo((x1, y1))
        pen.lineTo((x1, y0))
        pen.closePath()
        return pen.glyph()

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "yeh.isol", "yeh.medi", "alef"])
    fb.setupCharacterMap({})
    fb.setupGlyf({".notdef": ink(0, 0, 100, 100), "yeh.isol": ink(50, -300, 950, 400),
                  "yeh.medi": ink(-20, -300, 340, 400), "alef": ink(30, 0, 640, 700)})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "yeh.isol": (1000, 50), "yeh.medi": (320, -20),
                               "alef": (600, 30)})
    fb.setupHorizontalHeader(ascent=800, descent=-400)
    fb.setupPost()
    symbolic = CmapSubtable.newSubtable(4)  # (3, 0): a symbolic font's codes at 0xF000 + code
    symbolic.platformID, symbolic.platEncID, symbolic.language = 3, 0, 0
    symbolic.cmap = {0xF041: "yeh.isol", 0xF042: "yeh.medi", 0xF043: "alef"}
    fb.font["cmap"].tables = [symbolic]
    buf = io.BytesIO()
    fb.font.save(buf)
    data = buf.getvalue()
    font = (b"<< /Type /Font /Subtype /TrueType /BaseFont /ABCDEF+DejaVuSans /FirstChar 65 /LastChar 67"
            b" /Widths [1000 320 600] /FontDescriptor @1@ /ToUnicode @3@ >>")
    desc = (b"<< /Type /FontDescriptor /FontName /ABCDEF+DejaVuSans /Flags 4 /FontBBox [-50 -400 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -400 /CapHeight 700 /StemV 80 /FontFile2 @2@ >>")
    program = b"<< /Length %d /Length1 %d >>\nstream\n" % (len(data), len(data)) + data + b"\nendstream"
    cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /T def"
            b" 1 begincodespacerange <00> <FF> endcodespacerange 3 beginbfchar <41> <064A> <42> <064A>"
            b" <43> <05D0> endbfchar endcmap CMapName currentdict /CMap defineresource pop end end")
    to_unicode = b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"
    spec = T.FontSpec(name="arabic", kind="truetype", objects=[font, desc, program, to_unicode],
                      codes=[0x41, 0x42, 0x43], two_byte=False)
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td <42> Tj ET BT /F0 10.9091 Tf 20 60 Td <43> Tj ET", [spec])


def test_a_joined_letter_keeps_its_own_width(backend: PdfBackend) -> None:
    """Where a glyph's ink reaches its loose box's edge, its advance is the font's width
    (FPDFFont_GetGlyphWidth) for its Unicode value, which the font maps back to its first code:
    for an Arabic letter, the isolated form. A joined form's ink reaches both edges, so the swap
    fired on almost every letter of a LuaTeX Arabic line (a medial yeh drawn 3.5 pt wide was given
    10.91): its words overlapped into formula holes and gapped into false word breaks. A letter of
    a joining script keeps its loose box (api.joins); a Hebrew letter still takes the font's width."""
    doc = backend.open(joined_letters_pdf())
    try:
        size = 10.9091
        yeh, alef = sorted(doc[0].chars(), key=lambda c: c.origin[1])
        assert (yeh.c, alef.c) == ("ي", "א")
        # (the loose box from the origin: its ink reaches 340, past the medial form's 320, and
        # its 20 left of the origin are no advance; not the isolated form's 1000)
        assert yeh.exact_advance and yeh.advance == pytest.approx(0.34 * size, abs=0.001)
        assert not alef.exact_advance and alef.advance == pytest.approx(0.6 * size, abs=0.01)
    finally:
        doc.close()


def overhanging_letters_pdf() -> bytes:
    """A page of a face as LuaTeX embeds an OpenType one with small capitals, cut down: code 0x41
    an r (400/1000 em, its ink from 60 to 400, ending at its advance), code 0x42 its small capital
    r.sc (559, its ink from 65 to 562: Fira Sans Bold's), both U+0072 in the ToUnicode; code 0x43
    an italic y (440, its ink from -90 to 420: Alegreya Italic's tail left of its origin); codes
    0x44 and 0x45 two f's, both U+0066 (300 and 330, their hooks 0.12 em past them: the first's ink
    to 420, the second's to 450). The page draws r.sc, r, two y's a word space of 0.17 em apart
    and the second f."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    from beamer2slides.devtools import render_torture_text as T

    def ink(x0: int, y0: int, x1: int, y1: int) -> object:
        pen = TTGlyphPen(None)
        pen.moveTo((x0, y0))
        pen.lineTo((x0, y1))
        pen.lineTo((x1, y1))
        pen.lineTo((x1, y0))
        pen.closePath()
        return pen.glyph()

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "r", "r.sc", "y", "f", "f.alt"])
    fb.setupCharacterMap({})
    fb.setupGlyf({".notdef": ink(0, 0, 100, 100), "r": ink(60, 0, 400, 460), "r.sc": ink(65, 0, 562, 560),
                  "y": ink(-90, -230, 420, 460), "f": ink(40, 0, 420, 700), "f.alt": ink(45, 0, 450, 700)})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "r": (400, 60), "r.sc": (559, 65), "y": (440, -90),
                               "f": (300, 40), "f.alt": (330, 45)})
    fb.setupHorizontalHeader(ascent=800, descent=-400)
    fb.setupPost()
    symbolic = CmapSubtable.newSubtable(4)  # (3, 0): a symbolic font's codes at 0xF000 + code
    symbolic.platformID, symbolic.platEncID, symbolic.language = 3, 0, 0
    symbolic.cmap = {0xF041: "r", 0xF042: "r.sc", 0xF043: "y", 0xF044: "f", 0xF045: "f.alt"}
    fb.font["cmap"].tables = [symbolic]
    buf = io.BytesIO()
    fb.font.save(buf)
    data = buf.getvalue()
    font = (b"<< /Type /Font /Subtype /TrueType /BaseFont /ABCDEF+FiraSans /FirstChar 65 /LastChar 69"
            b" /Widths [400 559 440 300 330] /FontDescriptor @1@ /ToUnicode @3@ >>")
    desc = (b"<< /Type /FontDescriptor /FontName /ABCDEF+FiraSans /Flags 4 /FontBBox [-100 -300 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -400 /CapHeight 700 /StemV 80 /FontFile2 @2@ >>")
    program = b"<< /Length %d /Length1 %d >>\nstream\n" % (len(data), len(data)) + data + b"\nendstream"
    cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /T def"
            b" 1 begincodespacerange <00> <FF> endcodespacerange 5 beginbfchar <41> <0072> <42> <0072>"
            b" <43> <0079> <44> <0066> <45> <0066> endbfchar endcmap CMapName currentdict /CMap defineresource"
            b" pop end end")
    to_unicode = b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"
    spec = T.FontSpec(name="smallcaps", kind="truetype", objects=[font, desc, program, to_unicode],
                      codes=[0x41, 0x42, 0x43, 0x44, 0x45], two_byte=False)
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td <42> Tj ET BT /F0 10.9091 Tf 20 60 Td <41> Tj ET"
                       b" BT /F0 10.9091 Tf 20 20 Td [<43> -170 <43>] TJ ET BT /F0 10.9091 Tf 60 20 Td <45> Tj ET",
                       [spec])


def test_a_glyph_reaching_left_of_its_origin_advances_from_its_origin(backend: PdfBackend) -> None:
    """PDFium's loose box joins the advance from the origin with the glyph's ink, so an italic y
    whose tail reaches left of its origin had the tail in its advance (Alegreya Italic's, 0.98 pt
    at 10.91 pt): the word space after it measured 0.079 em, under JOIN_GAP, and 'Every expert'
    read 'Everyexpert'. Its advance runs from the origin to the box's far side
    (api.PageSpace.loose_advance), and the space after it is the 0.17 em the page sets."""
    from beamer2slides import extract

    doc = backend.open(overhanging_letters_pdf())
    try:
        size = 10.9091
        ys = [c for c in doc[0].chars() if c.c == "y"]
        assert len(ys) == 2
        assert ys[0].exact_advance and ys[0].advance == pytest.approx(0.44 * size, abs=0.001)
        gap = extract._gaps(ys)[1]
        assert gap is not None and gap == pytest.approx(0.17, abs=0.001)
    finally:
        doc.close()


def test_a_glyph_the_font_does_not_measure_for_its_unicode_keeps_its_own_width(backend: PdfBackend) -> None:
    """Where a glyph's ink reaches its loose box's far side, its advance is the font's width for
    its Unicode value (FPDFFont_GetGlyphWidth), which the font looks up again as the first code its
    ToUnicode maps to it. LuaTeX writes an OpenType small capital (r.sc) with ToUnicode 'r': with
    the lowercase r in the subset the small capital was given r's width, 0.400 em for 0.559, and
    a space read inside each word ('Lear ning', 'shar ing ar e har d'). The font's width is taken
    only where the glyph it measures lies where the ink does (FPDFFont_GetGlyphPath,
    api.GLYPH_MATCH); the r itself still takes it. Another glyph's advance is the loose box less
    what the measured glyph overhangs its own (api.drawn_width): Alegreya's second f, whose hook
    the loose box took in (0.454 em for 0.330), read 'of the' as 'ofthe'."""
    doc = backend.open(overhanging_letters_pdf())
    try:
        size = 10.9091
        small, lower = sorted((c for c in doc[0].chars() if c.c == "r"), key=lambda c: c.origin[1])
        assert small.exact_advance and small.advance == pytest.approx(0.562 * size, abs=0.001)
        assert not lower.exact_advance and lower.advance == pytest.approx(0.4 * size, abs=0.001)
        (f,) = [c for c in doc[0].chars() if c.c == "f"]
        assert f.exact_advance and f.advance == pytest.approx(0.33 * size, abs=0.001)
    finally:
        doc.close()


def type1_program(encoding: dict[int, str], widths: dict[str, int], subrs: int) -> tuple[bytes, int]:
    """A Type 1 font program as LuaTeX embeds a subset of MSAM10: its own encoding vector naming
    `encoding`'s codes, a triangle for every glyph of `widths` (name -> advance, 1000 em), and a
    /Subrs array of `subrs` entries of which only the first is defined (cairo's subsets keep the
    array's length and drop what no glyph calls). Returns the program and the length of its clear
    text (/Length1)."""
    from fontTools.misc import eexec
    from fontTools.misc.psCharStrings import T1CharString

    def charstring(program: T1CharString) -> bytes:
        program.compile()
        code = program.bytecode
        assert isinstance(code, bytes)  # (what compile made)
        encrypted, _ = eexec.encrypt(b"\0\0\0\0" + code, 4330)
        return encrypted

    vector = b"".join(b"dup %d /%s put\n" % (code, name.encode()) for code, name in sorted(encoding.items()))
    clear = (b"%!PS-AdobeFont-1.0: MSAM10 003.002\n11 dict begin\n/FontType 1 def\n/FontName /ABCDEF+MSAM10 def\n"
             b"/PaintType 0 def\n/FontMatrix [0.001 0 0 0.001 0 0] readonly def\n/FontBBox {0 -200 1000 800} readonly def\n"
             b"/Encoding 256 array\n0 1 255 {1 index exch /.notdef put} for\n" + vector + b"readonly def\n"
             b"currentdict end\ncurrentfile eexec\n")
    glyphs = {".notdef": 500, **widths}
    strings = b"".join(b"/%s %d RD " % (name.encode(), len(cs)) + cs + b" ND\n" for name, cs in (
        (n, charstring(T1CharString(program=[0, w, "hsbw", 50, 0, "rmoveto", 0, 700, "rlineto", w - 100, -350,
                                             "rlineto", "closepath", "endchar"]))) for n, w in glyphs.items()))
    subr = charstring(T1CharString(program=["return"]))
    private = (b"dup /Private 8 dict dup begin\n/RD{string currentfile exch readstring pop}executeonly def\n"
               b"/ND{noaccess def}executeonly def\n/NP{noaccess put}executeonly def\n/lenIV 4 def\n"
               b"/MinFeature{16 16} def\n/password 5839 def\n/BlueValues [] def\n"
               b"/Subrs %d array\ndup 0 %d RD " % (subrs, len(subr)) + subr + b" NP\nND\n"
               b"2 index /CharStrings %d dict dup begin\n" % len(glyphs) + strings +
               b"end\nend\nreadonly put\nnoaccess put\ndup /FontName get exch definefont pop\n"
               b"mark currentfile closefile\n")
    binary, _ = eexec.encrypt(b"\0\0\0\0" + private, 55665)
    trailer = (b"0" * 64 + b"\n") * 8 + b"cleartomark\n"
    return clear + binary + trailer, len(clear)


def no_tounicode_pdf() -> bytes:
    """A page of MSAM10 as lualatex embeds it: a Type 1 subset with no /ToUnicode (latex.ltx sets
    \\pdfgentounicode for pdfTeX only) and no /Encoding, its glyph names its own: code 0x49
    trianglerightsld (beamer's item bullet), 0x3E greaterorequalslant, 0x41 an AGL name (A) and
    0x42 a name nobody knows."""
    from beamer2slides.devtools import render_torture_text as T

    encoding = {0x3E: "greaterorequalslant", 0x41: "A", 0x42: "unheardof", 0x49: "trianglerightsld"}
    data, clear = type1_program(encoding, {"greaterorequalslant": 778, "A": 722, "unheardof": 500,
                                           "trianglerightsld": 778}, 1)
    widths = b" ".join(b"%d" % {0x3E: 778, 0x41: 722, 0x42: 500, 0x49: 778}.get(code, 0) for code in range(0x3E, 0x4A))
    font = (b"<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+MSAM10 /FirstChar 62 /LastChar 73"
            b" /Widths [%s] /FontDescriptor @1@ >>" % widths)
    desc = (b"<< /Type /FontDescriptor /FontName /ABCDEF+MSAM10 /Flags 4 /FontBBox [0 -200 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 40 /FontFile @2@ >>")
    program = (b"<< /Length %d /Length1 %d /Length2 %d /Length3 0 >>\nstream\n" % (len(data), clear, len(data) - clear)
               + data + b"\nendstream")
    spec = T.FontSpec(name="msam", kind="type1", objects=[font, desc, program], codes=list(encoding),
                      two_byte=False)
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td <49> Tj ET BT /F0 10.9091 Tf 20 80 Td <3E> Tj ET"
                       b" BT /F0 10.9091 Tf 20 60 Td <41> Tj ET BT /F0 10.9091 Tf 20 40 Td <42> Tj ET", [spec])


def test_a_tex_glyph_name_without_tounicode_reads_as_pdftex_maps_it(backend: PdfBackend) -> None:
    """lualatex writes no ToUnicode for a Type 1 font, so PDFium reads its glyph names, through
    FreeType's Adobe Glyph List. MSAM10's are TeX's own: beamer's ▶ item bullet (trianglerightsld)
    and ⩾ (greaterorequalslant) read as U+FFFD under lualatex, as ▶ and ⩾ under pdflatex (whose
    ToUnicode glyphtounicode.tex writes): every lualatex deck's default items lost their bullets
    and every ⩾ became a formula hole. Both read through glyphtounicode.tex now (api.glyph_texts);
    an AGL name reads as before, a name nobody knows stays U+FFFD, and the advance stays the loose
    box of a char without Unicode."""
    doc = backend.open(no_tounicode_pdf())
    try:
        chars = sorted(doc[0].chars(), key=lambda c: c.origin[1])
        assert [c.c for c in chars] == ["▶", "⩾", "A", "�"]
        assert {c.font for c in chars} == {"MSAM10"}
        bullet = chars[0]
        assert bullet.exact_advance
    finally:
        doc.close()


def stroke_pdf() -> bytes:
    """OT1's ł and Ł as pdflatex sets them in CMSS10 at 10.91 pt (hunt european-3, m_ot1_pl.pdf):
    code 32 is Computer Modern's stroke (glyph `suppress`, no Unicode, advance 0), drawn over the
    l of 'c\\l a' 0.01 pt past its origin, and over the L of 'and \\L u' after a word space,
    0.22 pt past it; 'and Lu' is the plain word space."""
    from beamer2slides.devtools import render_torture_text as T

    names = {32: "suppress", 0x4C: "L", 0x61: "a", 0x63: "c", 0x64: "d", 0x6C: "l", 0x6E: "n", 0x75: "u"}
    advances = {"suppress": 0, "L": 541, "a": 481, "c": 444, "d": 517, "l": 239, "n": 517, "u": 517}
    data, clear = type1_program(names, advances, 1)
    widths = b" ".join(b"%d" % advances.get(names.get(code, ""), 0) for code in range(32, 0x76))
    font = (b"<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+MSAM10 /FirstChar 32 /LastChar 117"
            b" /Widths [%s] /FontDescriptor @1@ >>" % widths)
    desc = (b"<< /Type /FontDescriptor /FontName /ABCDEF+MSAM10 /Flags 4 /FontBBox [0 -200 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 40 /FontFile @2@ >>")
    program = (b"<< /Length %d /Length1 %d /Length2 %d /Length3 0 >>\nstream\n" % (len(data), clear, len(data) - clear)
               + data + b"\nendstream")
    spec = T.FontSpec(name="cmss", kind="type1", objects=[font, desc, program], codes=list(names), two_byte=False)
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td [(c )1(la)] TJ ET"
                       b" BT /F0 10.9091 Tf 20 80 Td [(and)-333( )20(Lu)] TJ ET"
                       b" BT /F0 10.9091 Tf 20 60 Td [(and)-333(Lu)] TJ ET", [spec])


def test_the_ot1_stroke_a_word_space_hid_is_read(backend: PdfBackend) -> None:
    """The text page reads the stroke as its code, U+0020, and keeps one space of two: after a
    word space the stroke was gone and Ł read as L (api.dropped_stroke). Each stroke is U+FFFD at
    its own origin before its letter now, as ł's always was; a word space brings none."""
    doc = backend.open(stroke_pdf())
    try:
        lines: dict[float, list[Char]] = {}
        for c in doc[0].chars():
            lines.setdefault(round(c.origin[1], 1), []).append(c)
        texts = ["".join(c.c for c in line) for _, line in sorted(lines.items())]
        assert texts == ["c�la", "and�Lu", "andLu"]
        for line in sorted(lines.items())[:2]:
            stroke, letter = [c for c in line[1] if c.c in "�lL"][:2]
            assert stroke.c == "�" and stroke.origin[0] > letter.origin[0]
            assert stroke.obj == letter.obj and stroke.font_id == letter.font_id and stroke.size == letter.size
    finally:
        doc.close()


def unassigned_pdf() -> bytes:
    """xeCJK's punctuation as xdvipdfmx writes WenQuanYi Zen Hei Mono (hunt perf cjk20.pdf),
    rebuilt as a simple TrueType: its ToUnicode, reversed from the font's cmap, maps the
    monospaced ： and ， (glyphs uniFF1A.mono, uniFF0C.mono) to the unassigned U+3AE7E and U+3AE70
    the cmap also maps them from; code 0x43 is 一, 0x44 an unassigned code point the font has no
    glyph of its own for (U+3AC00), 0x45 a private-use one (an icon font's). /F1 is the same font
    under another name."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

    def ink(x0: int, y0: int, x1: int, y1: int) -> object:
        pen = TTGlyphPen(None)
        pen.moveTo((x0, y0))
        pen.lineTo((x0, y1))
        pen.lineTo((x1, y1))
        pen.lineTo((x1, y0))
        pen.closePath()
        return pen.glyph()

    names = {0x41: "colon", 0x42: "comma", 0x43: "one", 0x44: "other", 0x45: "icon"}
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", *names.values()])
    fb.setupCharacterMap({})
    fb.setupGlyf({".notdef": ink(0, 0, 100, 100), **{n: ink(100, 0, 400, 500) for n in names.values()}})
    fb.setupHorizontalMetrics({".notdef": (500, 0), **{n: (500, 100) for n in names.values()}})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupPost()
    symbolic = CmapSubtable.newSubtable(4)  # (3, 0): a symbolic font's codes at 0xF000 + code
    symbolic.platformID, symbolic.platEncID, symbolic.language = 3, 0, 0
    symbolic.cmap = {0xF000 + code: name for code, name in names.items()}
    fb.font["cmap"].tables = [symbolic]
    buf = io.BytesIO()
    fb.font.save(buf)
    data = buf.getvalue()
    cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /T def"
            b" 1 begincodespacerange <00> <FF> endcodespacerange 5 beginbfchar <41> <D8ABDE7E> <42> <D8ABDE70>"
            b" <43> <4E00> <44> <D8ABDC00> <45> <E000> endbfchar endcmap CMapName currentdict /CMap defineresource"
            b" pop end end")

    def spec(name: bytes) -> T.FontSpec:
        font = (b"<< /Type /Font /Subtype /TrueType /BaseFont /ABCDEF+%s /FirstChar 65 /LastChar 69"
                b" /Widths [500 500 500 500 500] /FontDescriptor @1@ /ToUnicode @3@ >>" % name)
        desc = (b"<< /Type /FontDescriptor /FontName /ABCDEF+%s /Flags 4 /FontBBox [0 -200 1000 800]"
                b" /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 /FontFile2 @2@ >>" % name)
        program = b"<< /Length %d /Length1 %d >>\nstream\n" % (len(data), len(data)) + data + b"\nendstream"
        to_unicode = b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"
        return T.FontSpec(name="wqy", kind="truetype", objects=[font, desc, program, to_unicode],
                          codes=list(names), two_byte=False)

    return T.pdf_bytes(b"BT /F0 10 Tf 20 100 Td <4341> Tj ET BT /F0 10 Tf 20 80 Td <42> Tj ET"
                       b" BT /F0 10 Tf 20 60 Td <44> Tj ET BT /F0 10 Tf 20 40 Td <45> Tj ET"
                       b" BT /F1 10 Tf 20 20 Td <41> Tj ET",
                       [spec(b"WenQuanYiZenHeiMono"), spec(b"NotoSansCJKsc-Regular")])


def test_a_code_point_unicode_has_not_assigned_is_no_text(backend: PdfBackend) -> None:
    """WenQuanYi Zen Hei Mono's cmap maps its monospaced punctuation from the character and from
    an unassigned plane-3 code point; xdvipdfmx kept the latter, so every xeCJK ：and ， read as
    U+3AE7E, U+3AE70 (cjk20: 120 junk_text, tofu in Slides). They are the characters the font
    also maps those glyphs from (api.unread_text, FONT_ALIASES). Any other unassigned code point,
    or one of another font, is U+FFFD: no text; a private-use one stays (icon fonts set there)."""
    doc = backend.open(unassigned_pdf())
    try:
        chars = sorted(doc[0].chars(), key=lambda c: (c.origin[1], c.origin[0]))
        assert [c.c for c in chars] == ["一", "：", "，", "\ufffd", "\ue000", "\ufffd"]
        assert chars[1].font == "WenQuanYiZenHeiMono" and chars[-1].font == "NotoSansCJKsc-Regular"
    finally:
        doc.close()


def test_what_is_no_text_does_not_hang_on_this_pythons_unicode_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    """The package runs on Python 3.10, whose unicodedata is Unicode 13: CJK Extension H (U+31350,
    Unicode 15), Extension J (U+323B0, Unicode 17), Kawi (U+11F00) and a 2022 emoji (U+1FAE0) are
    Cn there. They stay text however unicodedata answers; past Extension J through plane 13 and
    the noncharacters are no text, as are control characters, tab and line ends too; private use
    is text."""
    def unassigned(c: str) -> str:
        return "Cn"

    monkeypatch.setattr(unicodedata, "category", unassigned)
    for u in (0x31350, 0x323B0, 0x3347F, 0x11F00, 0x1FAE0, 0x4E00, 0xE000, 0xF0000):
        assert api.is_text(chr(u)), hex(u)
        assert api.unread_text(chr(u), "WenQuanYiZenHeiMono", {}) == chr(u)
    for u in (0x33480, 0x3AE7E, 0x40000, 0xDFFFF, 0xFDD0, 0xFFFE, 0x1FFFF, 0x10FFFF):
        assert not api.is_text(chr(u)), hex(u)
    assert api.unread_text("\U0003ae7e", "WenQuanYiZenHeiMono", {}) == "："
    assert api.unread_text("a\U0003ae7e", "NotoSansCJKsc-Regular", {}) == "a\ufffd"
    assert not any(api.is_text(c) for c in "\x00\t\n\r\x0e\x7f\x85")
    assert api.unread_text("Work\row", "CMSS10", {13: "ﬂ"}) == "Workﬂow"


def control_codes_pdf() -> bytes:
    """pdflatex's CMSS10 after `mutool convert` (hunt pipelines v_mutool.pdf), cut down to a simple
    Type 1 font: the ToUnicode mutool wrote gives each code its own value, so codes 0x0B (ff),
    0x0E (ffi) and CMSY10's 0x19 (approxequal) read as control characters U+000B, U+000E, U+0019,
    and OT1's Γ, Ψ, Ω, fl (0x00, 0x09, 0x0A, 0x0D) as U+0000, a tab, a line end and U+000D; 0x01
    is a glyph whose name nobody knows, 0x61 an a. /F1 is a Type 3 font whose ToUnicode gives its
    code 0x0E the same way, and code 0 none."""
    names = {0x00: "Gamma", 0x01: "unheardof", 0x09: "Psi", 0x0A: "Omega", 0x0B: "ff", 0x0D: "fl", 0x0E: "ffi",
             0x19: "approxequal", 0x61: "a"}
    advances = {"Gamma": 625, "unheardof": 500, "Psi": 778, "Omega": 722, "ff": 583, "fl": 556, "ffi": 833,
                "approxequal": 778, "a": 481}
    data, clear = type1_program(names, advances, 1)
    widths = b" ".join(b"%d" % advances.get(names.get(code, ""), 0) for code in range(0, 0x62))
    font = (b"<< /Type /Font /Subtype /Type1 /BaseFont /ACWNVZ+CMSS10 /FirstChar 0 /LastChar 97"
            b" /Widths [%s] /FontDescriptor @1@ /ToUnicode @3@ >>" % widths)
    desc = (b"<< /Type /FontDescriptor /FontName /ACWNVZ+CMSS10 /Flags 4 /FontBBox [0 -200 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 40 /FontFile @2@ >>")
    program = (b"<< /Length %d /Length1 %d /Length2 %d /Length3 0 >>\nstream\n" % (len(data), clear, len(data) - clear)
               + data + b"\nendstream")

    def to_unicode(codes: list[int]) -> bytes:
        cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /T def"
                b" 1 begincodespacerange <00> <FF> endcodespacerange %d beginbfchar %s endbfchar endcmap"
                b" CMapName currentdict /CMap defineresource pop end end"
                % (len(codes), b" ".join(b"<%02X> <%04X>" % (c, c) for c in codes)))
        return b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"

    type1 = T.FontSpec(name="cmss", kind="type1", objects=[font, desc, program, to_unicode(sorted(names))],
                       codes=list(names), two_byte=False)
    glyph = b"500 0 0 0 400 700 d1 0 0 400 700 re f"
    type3 = T.FontSpec(name="type3", kind="type3", codes=[0x00, 0x0E], two_byte=False, objects=[
        b"<< /Type /Font /Subtype /Type3 /FontMatrix [0.001 0 0 0.001 0 0] /FontBBox [0 0 400 700]"
        b" /CharProcs << /g0 @1@ >> /Encoding << /Type /Encoding /Differences [0 /g0 14 /g0] >> /FirstChar 0"
        b" /LastChar 14 /Widths [500 0 0 0 0 0 0 0 0 0 0 0 0 0 500] /ToUnicode @2@ >>",
        b"<< /Length %d >>\nstream\n" % len(glyph) + glyph + b"\nendstream", to_unicode([0x0E])])
    return T.pdf_bytes(b"BT /F0 10 Tf 20 100 Td <610B61> Tj ET BT /F0 10 Tf 20 80 Td <610E> Tj ET"
                       b" BT /F0 10 Tf 20 60 Td <19> Tj ET BT /F0 10 Tf 20 40 Td <01> Tj ET"
                       b" BT /F1 10 Tf 20 20 Td <000E> Tj ET BT /F0 10 Tf 20 120 Td <610009610A610D> Tj ET",
                       [type1, type3])


def test_a_control_character_of_a_tounicode_is_its_codes_glyph(backend: PdfBackend) -> None:
    """mutool's re-encoding of pdflatex's Type 1 fonts wrote each code as its own Unicode, so
    'different' read 'di\\x0berent', 'traffic' 'tra\\x0ec' and ≈ U+0019 in native text. A
    ToUnicode's control character is the font's code: the text its program's own encoding names
    for it (api.unread_text, api.encoded_texts: ﬀ, ﬃ, ≈ by the Adobe Glyph List); a code whose
    name nobody knows is U+FFFD. Tab, line ends and U+0000 are codes too (OT1's Ψ, Ω, fl and Γ:
    'Work\\row', the Greek letters em spaces; Omega is the AGL's Ohm sign, as PDFium reads
    pdflatex's own). A Type 3 font's code stays its text (type3.py reads it), code 0 U+FFFD."""
    doc = backend.open(control_codes_pdf())
    try:
        lines: dict[float, list[Char]] = {}
        for c in doc[0].chars():
            lines.setdefault(round(c.origin[1], 1), []).append(c)
        texts = ["".join(c.c for c in line) for _, line in sorted(lines.items())]
        assert texts == ["aΓΨa\u2126aﬂ", "aﬀa", "aﬃ", "≈", "\ufffd", "\ufffd\x0e"]
    finally:
        doc.close()


def eurosym_pdf() -> bytes:
    """\\EUR{8.50} as pdflatex sets it with eurosym (hunt talks2-3, r_euro.pdf): the euro is
    feymr10's letter e (code 101), its program's header comment naming its maker in UTF-8
    ('%%Creator: Thomas Schr\\xc3\\xb6der')."""
    from beamer2slides.devtools import render_torture_text as T

    data, clear = type1_program({0x65: "e"}, {"e": 768}, 1)
    head = data.index(b"\n") + 1
    comment = b"%%Creator: Thomas Schr\xc3\xb6der\n"
    data, clear = data[:head] + comment + data[head:], clear + len(comment)
    font = (b"<< /Type /Font /Subtype /Type1 /BaseFont /KCXMNX+TeX-feymr10 /FirstChar 101 /LastChar 101"
            b" /Widths [768] /FontDescriptor @1@ >>")
    desc = (b"<< /Type /FontDescriptor /FontName /KCXMNX+TeX-feymr10 /Flags 4 /FontBBox [0 -200 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 40 /FontFile @2@ >>")
    program = (b"<< /Length %d /Length1 %d /Length2 %d /Length3 0 >>\nstream\n" % (len(data), clear, len(data) - clear)
               + data + b"\nendstream")
    spec = T.FontSpec(name="feymr", kind="type1", objects=[font, desc, program], codes=[0x65], two_byte=False)
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td (e) Tj ET", [spec])


def test_a_type1_program_with_a_utf8_comment_keeps_its_characters(backend: PdfBackend) -> None:
    """FreeType reads feymr10 whatever its comments hold; the pure reader's psLib, reading tokens
    as ascii, refused the program, and every \\euro of a eurosym deck was gone from its text
    (pure 67 characters on r_euro.pdf, PDFium 70). Both read the e now (extract's `readable`
    makes it the euro)."""
    doc = backend.open(eurosym_pdf())
    try:
        chars = doc[0].chars()
        assert [(c.c, c.font) for c in chars] == [("e", "TeX-feymr10")]
    finally:
        doc.close()


def type1_font(name: bytes, encoding: dict[int, str], widths: dict[str, int], subrs: int,
               to_unicode: bytes) -> T.FontSpec:
    """A simple Type 1 font of `type1_program`'s glyphs, /BaseFont `name`, its /Widths those of
    `encoding`'s codes and a ToUnicode CMap of `to_unicode`'s bfchar lines (none if empty)."""
    data, clear = type1_program(encoding, widths, subrs)
    first, last = min(encoding), max(encoding)
    advances = b" ".join(b"%d" % widths.get(encoding.get(code, ""), 0) for code in range(first, last + 1))
    cmap = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Adobe-Identity-UCS def"
            b" /CMapType 2 def 1 begincodespacerange <00> <ff> endcodespacerange %d beginbfchar\n"
            % to_unicode.count(b"\n") + to_unicode + b"endbfchar endcmap CMapName currentdict /CMap defineresource"
            b" pop end end")
    font = (b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /FirstChar %d /LastChar %d /Widths [%s]"
            b" /FontDescriptor @1@%s >>" % (name, first, last, advances, b" /ToUnicode @3@" if to_unicode else b""))
    desc = (b"<< /Type /FontDescriptor /FontName /%s /Flags 4 /FontBBox [0 -200 1000 800]"
            b" /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 40 /FontFile @2@ >>" % name)
    program = (b"<< /Length %d /Length1 %d /Length2 %d /Length3 0 >>\nstream\n" % (len(data), clear, len(data) - clear)
               + data + b"\nendstream")
    objects = [font, desc, program] + ([b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream"]
                                       if to_unicode else [])
    return T.FontSpec(name=name.decode(), kind="type1", objects=objects, codes=list(encoding), two_byte=False)


def cairo_ligature_pdf() -> bytes:
    """'affic' as pdftocairo -pdf (poppler/cairo's print to PDF) rewrites pdflatex's CMSS10 (hunt
    pipelines-3, m_lig_cairo.pdf): the letters in one Type 1 subset, the ffi ligature in a second
    with codes 0..2 (.notdef 500, ffi 813, ff 583), ToUnicode 01 -> U+FB03, 02 -> U+FB00, and a
    /Subrs array of 18 entries of which it defines only those its glyphs call; the ligature is
    drawn inside /Span <</ActualText (ffi)>>, each font set 10.91 pt."""
    letters = type1_font(b"JYZLZI+CMSS10", {0x61: "a", 0x63: "c"}, {"a": 481, "c": 444}, 1, b"")
    ligatures = type1_font(b"MKNOKS+CMSS10", {0: ".notdef", 1: "ffi", 2: "ff"}, {"ffi": 813, "ff": 583}, 18,
                           b"<01> <fb03>\n<02> <fb00>\n")
    return T.pdf_bytes(b"BT /F0 10.9091 Tf 20 100 Td (a) Tj /Span << /ActualText <feff006600660069> >> BDC"
                       b" /F1 10.9091 Tf <01> Tj EMC /F0 10.9091 Tf (c) Tj ET", [letters, ligatures])


def test_an_actual_text_ligature_advances_as_its_glyph(backend: PdfBackend) -> None:
    """PDFium's text page gives an /ActualText's letters at the glyph's origin, each a slice of
    its ink and with no character code (api.actual_text). The ligature took FPDFFont_GetGlyphWidth
    for 'f', which the ligature subset has no code for (code 0's 5.45 pt for the ffi's 8.87), and
    the gap before the next letter read as a word space ('traffi c', 'offi ce'); the pure reader,
    whose psLib stopped at the first undefined /Subrs entry, had no program for the subset and
    skipped the ligature ('tra c', 'o ce'). The glyph is one char of the three letters now, as
    wide as the font says its ligature is, ending where the next letter starts."""
    doc = backend.open(cairo_ligature_pdf())
    try:
        chars = doc[0].chars()
        assert [unicodedata.normalize("NFKC", c.c) for c in chars] == ["a", "ffi", "c"]
        a, ffi, c = chars
        assert abs(ffi.origin[0] - (a.origin[0] + a.advance)) < 0.01
        assert abs(ffi.advance - 0.813 * 10.9091) < 0.01 and not ffi.exact_advance
        assert abs(ffi.box[2] - c.origin[0]) < 0.01
    finally:
        doc.close()


def test_a_type1_program_with_undefined_subroutines_reads() -> None:
    """FreeType loads a /Subrs array with holes and refuses only a call to one; the pure reader's
    glyph loader gets None there, the defined entries their code."""
    from beamer2slides.pdf.pure import type1

    program, _ = type1_program({1: "ffi"}, {"ffi": 813}, 18)
    _, charstrings, subrs = type1.fonttools_codes(program)
    assert sorted(charstrings) == [".notdef", "ffi"]
    assert len(subrs) == 18 and subrs[0] == b"\x0b" and subrs[1:] == [None] * 17


def stencil_pdf() -> bytes:
    """Rules as latex + dvips + ps2pdf paints them (hunt pipelines-4, m_table_dvips.pdf): a 1 x 1
    image mask whose one sample paints, scaled to a booktabs rule, in black; an 8 x 1 mask every
    sample of which paints, in red; one half of whose samples paint; and a 1 x 1 mask whose
    /Decode [1 0] makes its sample paint nothing."""
    from beamer2slides.devtools import render_torture_text as T

    def mask(fill: bytes, matrix: bytes, size: bytes, decode: bytes, data: bytes) -> bytes:
        return (b"q " + fill + b" " + matrix + b" cm BI /IM true /W " + size + b" /H 1 /BPC 1" + decode
                + b" ID " + data + b" EI Q ")
    return T.pdf_bytes(mask(b"0 g", b"140.04 0 0 0.96 30 120", b"1", b"", b"\x00")
                       + mask(b"1 0 0 rg", b"50 0 0 10 20 60", b"8", b"", b"\x00")
                       + mask(b"0 g", b"50 0 0 10 20 40", b"8", b"", b"\x0f")
                       + mask(b"0 g", b"50 0 0 10 20 20", b"1", b" /D [1 0]", b"\x00"), [])


def test_an_image_mask_painting_its_whole_box_is_a_filled_rectangle(backend: PdfBackend) -> None:
    """ps2pdf paints every rule dvips draws as a 1 x 1 image mask scaled to it: a table's rules
    were images (no table, four loose text boxes) and the theme's bands no panels. A mask whose
    every sample paints is the fill of its box in its fill colour now, the image object's own
    drawing, and no image; one that paints part of its box, or nothing, stays an image."""
    doc = backend.open(stencil_pdf())
    try:
        page = doc[0]
        objects = page.objects()
        fills = [d for d in page.drawings()]
        assert [(d["type"], d.get("fill"), d["object"]) for d in fills] == [("f", (0.0, 0.0, 0.0), 0),
                                                                            ("f", (1.0, 0.0, 0.0), 1)]
        assert all(objects[d["object"]].type == OBJ_IMAGE for d in fills)
        rule, red = fills
        assert rule["items"] == [("re", rule["rect"])]
        x0, y0, x1, y1 = rule["rect"]
        assert abs(x0 - 30) < 0.01 and abs(x1 - 170.04) < 0.01 and abs((y1 - y0) - 0.96) < 0.01
        assert abs(red["rect"][2] - red["rect"][0] - 50) < 0.01
        assert [i["object"] for i in page.images()] == [2, 3]
    finally:
        doc.close()


def test_the_eraser_takes_a_painting_mask_away_with_the_paths() -> None:
    """render switches a converted rule's objects off as paths: a mask fill too (a native table's
    rule, a panel), or the rule stayed in the background under the native one."""
    from beamer2slides.render import Eraser

    doc = pdf.Document(stencil_pdf())
    try:
        eraser = Eraser(doc[0])
        eraser.remove_paths_inside((20.0, 20.0, 180.0, 40.0))
        assert eraser.removed == {0}
    finally:
        doc.close()


def test_a_type1_programs_own_encoding_names_its_codes() -> None:
    """Its clear text's `dup code /name put` lines; nothing for StandardEncoding (TeX's for a font
    the PDF re-encodes) or for a program of another kind."""
    program, _ = type1_program({0x49: "trianglerightsld", 0x41: "A"}, {"trianglerightsld": 778, "A": 722}, 1)
    assert api.type1_encoding(program) == {0x41: "A", 0x49: "trianglerightsld"}
    assert api.glyph_texts(program) == {0x49: "▶"}
    standard = program.replace(program[program.index(b"/Encoding"):program.index(b"currentdict end")],
                               b"/Encoding StandardEncoding def\n")
    assert api.type1_encoding(standard) == {}
    assert api.type1_encoding(b"\x80\x01\x10\x00\x00\x00" + program) == {0x41: "A", 0x49: "trianglerightsld"}
    assert api.type1_encoding(b"\x01\x00\x04\x04 a CFF program") == {}


def test_joining_scripts_are_named_by_their_blocks() -> None:
    """Arabic (its presentation forms too), Syriac, N'Ko and Mongolian join; Hebrew, Thaana, Latin
    and the CJK compatibility forms beside Arabic's presentation forms do not."""
    assert all(api.joins(u) for u in (0x0627, 0x064A, 0x0710, 0x07CA, 0x1820, 0xFB50, 0xFEF5))
    assert not any(api.joins(u) for u in (0x05D0, 0x0780, 0x0041, 0xFE30, 0xFFFD))


# Marked content as adopt's slides.sty writes it (/B2S <<...>> BDC ... EMC around an element), and
# every way a mark can be opened: a dictionary in the stream, a name in /Properties, BMC, one that
# names nothing (no mark: its EMC closes the enclosing one), a form inside a mark (its contents
# start afresh), parameters that are no string or number (left out), a string as the tag.
MARKED = (b"/B2S <</k (t1) /n 7 /r 2.5 /nm /text /u <FEFF00e90041> /a [1 2] /d << /x 1 >> /t true>> BDC "
          b"0 0 1 rg 10 10 50 50 re f "
          b"/Inner /P0 BDC 1 0 0 rg 20 20 10 10 re f EMC "
          b"/Tagonly BMC 30 30 10 10 re f EMC "
          b"/X0 Do "
          b"/Missing /Nope BDC 35 35 5 5 re f EMC "
          b"40 40 5 5 re f EMC "
          b"(notname) <</k (x)>> BDC 45 45 5 5 re f BT /F0 12 Tf 10 100 Td (Hi) Tj ET EMC 50 50 5 5 re f")
MARKED_FORMS = [(b"/BBox [0 0 200 150]", b"/Form <</k (f)>> BDC 0 1 0 rg 60 60 10 10 re f EMC 70 70 5 5 re f")]
MARKED_RESOURCES = (b" /Properties << /P0 << /k (named) /z 3 >> >>"
                    b" /Font << /F0 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>")


def marked_pdf() -> bytes:
    from beamer2slides.devtools.render_torture import MEDIA, pdf_bytes
    return pdf_bytes([MARKED], MARKED_FORMS, MEDIA, MARKED_RESOURCES, b"")


def test_page_objects_carry_their_marked_content(backend: PdfBackend) -> None:
    """What PDFium says (FPDFPageObj_GetMark): the marks open around each object, outermost first,
    their string and number parameters; the /Missing mark opens nothing, so the EMC after it
    closes B2S and the rectangle after that EMC is unmarked."""
    doc = backend.open(marked_pdf())
    try:
        objs = doc[0].objects()
        b2s = ("B2S", {"k": "t1", "n": 7, "r": 2, "u": "\x00\x00A"})
        assert [(o.type, o.parent, o.marks) for o in objs] == [
            (OBJ_PATH, None, (b2s,)),
            (OBJ_PATH, None, (b2s, ("Inner", {"k": "named", "z": 3}))),
            (OBJ_PATH, None, (b2s, ("Tagonly", {}))),
            (OBJ_FORM, None, (b2s,)),
            (OBJ_PATH, 3, (("Form", {"k": "f"}),)),
            (OBJ_PATH, 3, ()),
            (OBJ_PATH, None, (b2s,)),
            (OBJ_PATH, None, ()),
            (OBJ_PATH, None, (("notname", {"k": "x"}),)),
            (OBJ_TEXT, None, (("notname", {"k": "x"}),)),
            (OBJ_PATH, None, ()),
        ]
        chars = doc[0].chars()
        assert "".join(c.c for c in chars) == "Hi"
        assert all(objs[c.obj].marks == (("notname", {"k": "x"}),) for c in chars)
    finally:
        doc.close()


@built
def test_render_follows_pixel_bounds_and_active_objects(backend: PdfBackend) -> None:
    if not api.renders(backend):
        # a backend that cannot draw everything yet draws a page as PDFium does or refuses it
        ref = pdf.resolve("pdfium")
        for path in (BLOCKS, IMAGES):
            doc, theirs = backend.open(path), ref.open(path)
            try:
                for i in range(min(len(doc), 3)):
                    try:
                        img = doc[i].render(1.0, clip=None, transparent=False)
                    except PdfError:
                        continue
                    assert np.array_equal(img, theirs[i].render(1.0, clip=None, transparent=False)), f"{path.name} page {i}"
            finally:
                doc.close()
                theirs.close()
        return
    doc = backend.open(BLOCKS)
    try:
        page = doc[1]
        full = page.render(1.0, clip=None, transparent=False)
        assert full.dtype == np.uint8 and full.shape == (pixel_bounds(1.0, page.rect)[3], pixel_bounds(1.0, page.rect)[2], 3)
        clip = (10.3, 20.7, 110.2, 60.1)
        _, _, w, h = pixel_bounds(2.0, clip)
        assert page.render(2.0, clip, transparent=False).shape == (h, w, 3)
        clear = page.render(2.0, clip, transparent=True)
        assert clear.shape == (h, w, 4)
        ids = [po.id for po in page.objects()]
        page.set_active(ids, False)
        try:
            assert (page.render(1.0, clip=None, transparent=False) == 255).all(), "every object off: a white page"
            assert page.drawings() == [] and page.images() == []
        finally:
            page.set_active(ids, True)
        assert np.array_equal(page.render(1.0, clip=None, transparent=False), full), "switched on again: the same page"
    finally:
        doc.close()


@pytest.mark.parametrize("rotate", [0, 90, 180, 270, -90])
def test_a_turned_page_reads_and_renders_as_it_is_shown(backend: PdfBackend, rotate: int) -> None:
    """/Rotate is part of page space (api.PageSpace): a page reads and renders the way a viewer
    shows it, sides swapped on a quarter turn, and a render lines up with the geometry (the PDFium
    backend once drew a /Rotate 90 page turned into a bitmap of the unturned size). A red box at
    user (10, 10)-(60, 30) of the 200 x 150 media box (5, 7)-(205, 157), near its bottom left
    corner: the top left one turned a quarter clockwise, the top right one half a turn."""
    from beamer2slides.devtools.render_torture import pdf_bytes
    data = pdf_bytes([b"1 0 0 rg 10 10 50 20 re f"], (), (5, 7, 205, 157), b"", b"/Rotate %d" % rotate)
    turned = {0: ((0.0, 0.0, 200.0, 150.0), (5.0, 127.0, 55.0, 147.0)),
              90: ((0.0, 0.0, 150.0, 200.0), (3.0, 5.0, 23.0, 55.0)),
              180: ((0.0, 0.0, 200.0, 150.0), (145.0, 3.0, 195.0, 23.0)),
              270: ((0.0, 0.0, 150.0, 200.0), (127.0, 145.0, 147.0, 195.0))}
    rect, box = turned[rotate % 360]
    doc = backend.open(data)
    try:
        page = doc[0]
        assert page.rect == rect
        (drawing,) = page.drawings()
        assert drawing["rect"] == box
        if not api.renders(backend):
            return
        img = page.render(2.0, clip=None, transparent=False)
        assert img.shape == (rect[3] * 2, rect[2] * 2, 3)
        ys, xs = np.nonzero(img[..., 1] < 128)
        x0, y0, x1, y1 = box
        assert (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1) == (x0 * 2, y0 * 2, x1 * 2, y1 * 2)
    finally:
        doc.close()


# A page of words, a link, an inline image, a filled and a stroked path and a form, and the matrix
# that stores it turned so that /Rotate shows it upright again (user (x, y) of the upright page ->
# user space of the turned one), with the media box that holds it: pdflscape, `qpdf --rotate`.
UPRIGHT = (b"BT /F0 14 Tf 20 120 Td (Rotated pages) Tj ET q 6 0 0 6 20 90 cm "
           b"BI /W 2 /H 2 /CS /RGB /BPC 8 /F /AHx ID 0000ff0000ff0000ff0000ff> EI Q "
           b"BT /F0 11 Tf 30 90 Td (read upright) Tj ET 0 0 1 rg 20 40 80 16 re f "
           b"1 0 0 RG 2 w 120 60 m 180 100 l S /X0 Do")
UPRIGHT_FORM = (b"/BBox [0 0 60 40] /Matrix [1 0 0 1 120 10]", b"0 0 0 RG 10 10 m 50 30 l S")
UPRIGHT_LINK = (28.0, 88.0, 90.0, 102.0)
STORED = {0: ((1, 0, 0, 1, 0, 0), (0, 0, 200, 150)), 90: ((0, 1, -1, 0, 150, 0), (0, 0, 150, 200)),
          180: ((-1, 0, 0, -1, 200, 150), (0, 0, 200, 150)), 270: ((0, -1, 1, 0, 0, 200), (0, 0, 150, 200))}


def stored_turned(rotate: int) -> bytes:
    """UPRIGHT as a viewer shows it under /Rotate `rotate`: its content, form and link turned the
    other way in a page box with its sides swapped on a quarter turn."""
    from beamer2slides.devtools.render_torture import pdf_bytes
    m, media = STORED[rotate]
    x0, y0, x1, y1 = api.transform_box(UPRIGHT_LINK, (float(m[0]), float(m[1]), float(m[2]), float(m[3]),
                                                      float(m[4]), float(m[5])))
    link = b"/Annots [<< /Type /Annot /Subtype /Link /Rect [%g %g %g %g] /A << /S /URI /URI (https://x.org) >> >>]" % (
        x0, y0, x1, y1)
    content = b"q %d %d %d %d %d %d cm\n" % m + UPRIGHT + b"\nQ"
    font = b" /Font << /F0 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>"
    return pdf_bytes([content], [UPRIGHT_FORM], media, font, b"/Rotate %d " % rotate + link)


def shown(page: PdfPage) -> tuple[list[Json], list[float]]:
    """What a page says - its size, chars (text, origin, box, ink, direction, advance), drawings,
    images, links and object boxes -, as (what is no measure, the measures in order)."""
    said: list[Json] = []
    measures: list[float] = [*page.rect]
    for c in page.chars():
        said.append([c.c, c.exact_advance, c.font])
        measures += [*c.origin, *c.box, *c.ink, *c.dir, c.advance, c.size]
    for d in page.drawings():
        said.append(d["type"])
        measures += d["rect"]
    for i in page.images():
        said.append([i["width"], i["height"], i["object"]])
        measures += i["bbox"]
    for link in page.links():
        measures += link["bbox"]
    for box in page.object_bounds():
        measures += box
    return said, measures


@pytest.mark.parametrize("rotate", [90, 180, 270])
def test_a_page_stored_turned_reads_as_the_upright_page(backend: PdfBackend, rotate: int) -> None:
    """A landscape slide stored as a portrait page turned back by /Rotate 90 is the landscape
    slide: every char, box, ink, direction, drawing, image, link and object bound as the upright
    page gives it, to PDFium's float32 (geometry-1: pdflscape's slides read as portrait pages of
    -90 degree lines). And the render is the upright page's."""
    if backend.name == "pure" and not foxit.available():
        pytest.skip("no PDFium font cache: python -m beamer2slides.pdf.pure.foxit")
    upright, turned = backend.open(stored_turned(0)), backend.open(stored_turned(rotate))
    try:
        (said, want), (says, got) = shown(upright[0]), shown(turned[0])
        assert says == said
        assert got == pytest.approx(want, abs=1e-3), "PDFium's float32 user space, turned"
        if api.renders(backend):
            a = upright[0].render(2.0, clip=None, transparent=False).astype(int)
            b = turned[0].render(2.0, clip=None, transparent=False).astype(int)
            assert a.shape == b.shape and np.abs(a - b).mean() < 1.0
        (image,) = upright[0].images()
        for doc in (upright, turned):
            embedded = doc[0].embedded_image(image["object"])
            assert embedded is not None and embedded.upright and not embedded.transparent
    finally:
        upright.close()
        turned.close()


def test_a_saved_area_of_a_turned_page_is_that_area_as_shown(backend: PdfBackend) -> None:
    """`save`'s boxes are page space, written back through PageSpace.user_box: the area of the
    turned page that shows the upright page's lower right part is that part, still turned, its
    red line and its form's line where they were in it."""
    doc = backend.open(stored_turned(90))
    try:
        saved = backend.open(doc.save(pages=None, boxes={0: (100.0, 40.0, 200.0, 150.0)}))
        try:
            assert saved[0].rect == pytest.approx((0.0, 0.0, 100.0, 110.0))
            rects = [d["rect"] for d in saved[0].drawings() if d["type"] == "s"]
            assert rects == [pytest.approx((20.0, 10.0, 80.0, 50.0), abs=1e-3),
                             pytest.approx((30.0, 70.0, 70.0, 90.0), abs=1e-3)]
        finally:
            saved.close()
    finally:
        doc.close()


# A 0.1 pt stroke, a 3 pt one, and a 0.4 pt one in a form drawn at half size (0.2 pt on the page).
HAIRLINES = b"0 0 0 RG 0.1 w 10 30 m 190 30 l S 3 w 10 60 m 190 60 l S /X0 Do"
HAIRLINE_FORM = (b"/BBox [0 0 400 300] /Matrix [0.5 0 0 0.5 0 0]", b"0 0 0 RG 0.4 w 20 200 m 380 200 l S")


CAPS = (b"0 0 0 RG 4 w 10 30 m 12 30 l S 1 J 10 60 m 12 60 l S 2 J 10 90 m 12 90 l S"
        b" 3 J 10 100 m 12 100 l S 0 J /L0 gs 10 120 m 12 120 l S 1 J 0 0 1 rg 20 20 5 5 re B"
        b" 30 30 5 5 re f /X0 Do")
CAPS_FORM = (b"/BBox [0 0 200 150]", b"40 40 m 60 40 l S")


def test_a_stroke_carries_its_line_cap(backend: PdfBackend) -> None:
    """A stroke's cap as PDFium draws it (`J`, an ExtGState's /LC, inherited into a form; 3 and
    any other number butt): TikZ's round dot is a 1.42 pt line 4 pt wide, no box (codereview4
    rc.pdf). A fill says none."""
    from beamer2slides.devtools.render_torture import MEDIA, pdf_bytes
    doc = backend.open(pdf_bytes([CAPS], [CAPS_FORM], MEDIA, b"", b""))
    try:
        assert [(d["type"], d.get("cap")) for d in doc[0].drawings()] == [
            ("s", "butt"), ("s", "round"), ("s", "square"), ("s", "butt"), ("s", "square"), ("fs", "round"),
            ("f", None), ("s", "round")]
    finally:
        doc.close()


SHADING = (b"/Pattern << /P0 << /PatternType 2 /Shading << /ShadingType 2 /ColorSpace /DeviceRGB"
           b" /Coords [0 0 200 0] /Function << /FunctionType 2 /Domain [0 1] /C0 [1 0 0] /C1 [0 0 1] /N 1 >>"
           b" /Extend [true true] >> >> >>")
PATTERNS = (b"/Pattern cs /P0 scn 20 20 10 10 re f 1 g 40 20 10 10 re f /Pattern CS /P0 SCN 2 w 60 20 m 80 20 l S"
            b" /Pattern cs /P0 scn /X0 Do")


def test_a_fill_or_stroke_painting_a_pattern_says_so(backend: PdfBackend) -> None:
    """Ghostscript writes a pgf shading as `/Pattern cs /R7 scn ... re f` (beamer's ball bullet,
    a block's title shading): PDFium's colour for it is white, and it read as an opaque white
    square that hid the words drawn before it. A pattern's fill or stroke has no colour and says
    it paints a pattern, in a form too (which takes its caller's colour); a plain white fill on
    the same page stays white."""
    from beamer2slides.devtools.render_torture import MEDIA, pdf_bytes
    doc = backend.open(pdf_bytes([PATTERNS], [(b"/BBox [0 0 200 150]", b"100 100 10 10 re f")], MEDIA, SHADING, b""))
    try:
        assert [(d["type"], d.get("fill"), d.get("fill_pattern"), d.get("color"), d.get("stroke_pattern"))
                for d in doc[0].drawings()] == [
            ("f", None, True, None, None), ("f", (1.0, 1.0, 1.0), False, None, None), ("s", None, None, None, True),
            ("f", None, True, None, None)]
    finally:
        doc.close()


def _dark_rows(img: np.ndarray, y: float, zoom: float) -> int:
    """How many pixels of the column at x = 100 pt are dark within 4 pt of page y `y`."""
    column = img[int((y - 4) * zoom):int((y + 4) * zoom), int(100 * zoom), 1]
    return int((column < 128).sum())


def test_a_hairline_widens_thin_strokes_in_renders_only(backend: PdfBackend) -> None:
    """A picture rendered at 8 px/pt and shown at a slide's size averaged its one-pixel hairlines
    to a pale, broken grey (real_thesis-defense-defense's network maps, a phylogenetic tree):
    `set_hairline` draws each stroke at least that wide in `render`, page space (a form's scale
    counted), and nothing else sees it - drawings, bounds, and a render after it is set back."""
    from beamer2slides.devtools.render_torture import MEDIA, pdf_bytes
    from PIL import Image
    doc = backend.open(pdf_bytes([HAIRLINES], [HAIRLINE_FORM], MEDIA, b"", b""))
    try:
        page = doc[0]
        drawings, bounds = page.drawings(), page.object_bounds()
        assert sorted(round(d.get("width", 0.0), 3) for d in drawings) == [0.1, 0.2, 3.0]
        try:
            plain = page.render(8.0, clip=None, transparent=False)
        except PdfError:
            assert not api.renders(backend)
            return
        page.set_hairline(1.0)
        wide = page.render(8.0, clip=None, transparent=False)
        assert page.drawings() == drawings and page.object_bounds() == bounds
        # (page y: 150 - 30, 150 - 60, 150 - 100)
        before = [_dark_rows(plain, y, 8.0) for y in (120, 90, 50)]
        after = [_dark_rows(wide, y, 8.0) for y in (120, 90, 50)]
        assert before[0] <= 2 and before[2] <= 2 and after[1] == before[1] == 24, (before, after)
        assert after[0] in (8, 9) and after[2] in (8, 9), after
        if backend.name != "pdfium":
            ref = pdf.resolve("pdfium").open(pdf_bytes([HAIRLINES], [HAIRLINE_FORM], MEDIA, b"", b""))
            try:
                ref[0].set_hairline(1.0)
                assert np.array_equal(wide, ref[0].render(8.0, clip=None, transparent=False))
            finally:
                ref.close()
        # shown at the hairline's scale, the picture has the ink a render at that scale draws
        coarse = page.render(1.0, clip=None, transparent=False)
        shown = np.asarray(Image.fromarray(wide).resize((coarse.shape[1], coarse.shape[0]), Image.Resampling.BOX))
        ink = [float((255 - img[..., 1].astype(float)).sum()) for img in (coarse, shown)]
        assert ink[1] == pytest.approx(ink[0], rel=0.05)
        page.set_hairline(0.0)
        assert np.array_equal(page.render(8.0, clip=None, transparent=False), plain)
    finally:
        doc.close()


@built
def test_bytes_open_like_the_file_and_save_writes_new_files(backend: PdfBackend, tmp_path: Path) -> None:
    doc = backend.open(BASIC)
    same = backend.open(BASIC.read_bytes())
    try:
        assert len(same) == len(doc) and same.path is None
        assert [c.c for c in same[1].chars()] == [c.c for c in doc[1].chars()]
        kept = backend.open(doc.save(pages=[0, 2], boxes=None))
        try:
            assert len(kept) == 2 and len(doc) == 5, "the document itself is left as it is"
            assert [c.c for c in kept[1].chars()] == [c.c for c in doc[2].chars()]
        finally:
            kept.close()
        half = backend.open(doc.save(pages=None, boxes={0: (0.0, 0.0, doc[0].width / 2, doc[0].height)}))
        try:
            assert half[0].width == pytest.approx(doc[0].width / 2) and half[1].width == pytest.approx(doc[1].width)
            if api.renders(backend):
                left = doc[0].render(1.0, (0.0, 0.0, doc[0].width / 2, doc[0].height), transparent=False)
                assert np.abs(half[0].render(1.0, clip=None, transparent=False).astype(int) - left.astype(int)).max() <= 1
            else:  # what the cut page still shows: the characters in its left half
                inside = [c.c for c in doc[0].chars() if c.box[2] <= doc[0].width / 2 - 1]
                assert set(inside) <= {c.c for c in half[0].chars()}
        finally:
            half.close()
    finally:
        doc.close()
        same.close()


def test_unreadable_files_are_pdf_errors(backend: PdfBackend) -> None:
    with pytest.raises(PdfError):
        backend.open(b"%PDF-1.4 truncated")


# ---------------------------------------------------------------------- the sandbox is PDFium


def same(a: object, b: object, where: str) -> None:
    """Equal value for value, and of the same types all the way down (an int is no float)."""
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        assert isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and a.dtype == b.dtype, where
        assert np.array_equal(a, b), where
    elif dataclasses.is_dataclass(a):
        assert type(a) is type(b), where
        for f in dataclasses.fields(a):
            same(getattr(a, f.name), getattr(b, f.name), f"{where}.{f.name}")
    elif isinstance(a, dict):
        assert isinstance(b, dict) and a.keys() == b.keys(), where
        for k in a:
            same(a[k], b[k], f"{where}[{k!r}]")
    elif isinstance(a, (list, tuple)):
        assert isinstance(b, (list, tuple)) and type(a) is type(b) and len(a) == len(b), \
            f"{where}: {type(a).__name__} {type(b).__name__}"
        for k, (x, y) in enumerate(zip(a, b)):
            same(x, y, f"{where}[{k}]")
    else:
        assert a == b and type(a) is type(b), f"{where}: {a!r} != {b!r}"


@built
@pytest.mark.parametrize("path", PDFS, ids=lambda p: p.stem)
def test_the_sandbox_answers_what_pdfium_answers(path: Path) -> None:
    ours, theirs = get_backend("pdfium").open(path), get_backend("sandbox").open(path)
    try:
        same(ours.metadata, theirs.metadata, "metadata")
        same(ours.named_dests(), theirs.named_dests(), "named_dests")
        same([ours.label(i) for i in range(len(ours))], [theirs.label(i) for i in range(len(theirs))], "labels")
        for a, b in zip(ours, theirs):
            where = f"page {a.index}"
            same((a.width, a.height), (b.width, b.height), where)
            same(a.objects(), b.objects(), f"{where} objects")
            same(a.object_bounds(), b.object_bounds(), f"{where} object_bounds")
            same(a.chars(), b.chars(), f"{where} chars")
            same(a.drawings(), b.drawings(), f"{where} drawings")
            same(a.images(), b.images(), f"{where} images")
            same(a.links(), b.links(), f"{where} links")
            queries = [(ch.font_id, ch.c, ch.size) for ch in a.chars() if len(ch.c) == 1]
            same(a.glyph_widths(queries), b.glyph_widths(queries), f"{where} glyph_widths")
            for po in a.objects():
                if po.type == OBJ_IMAGE:
                    same(a.embedded_image(po.id), b.embedded_image(po.id), f"{where} image {po.id}")
            same(a.render(0.5, clip=None, transparent=False), b.render(0.5, clip=None, transparent=False), f"{where} render")
            same(a.render(2.0, (5.5, 5.5, 60.25, 40.75), transparent=True),
                 b.render(2.0, (5.5, 5.5, 60.25, 40.75), transparent=True), f"{where} render clip")
    finally:
        ours.close()
        theirs.close()


@built
def test_the_pipeline_through_the_sandbox_writes_the_same_files(tmp_path: Path) -> None:
    from beamer2slides import render
    from beamer2slides.classify import classify
    from beamer2slides.extract import extract
    from beamer2slides.ir import deck_json

    def run(spec: str, out: Path) -> tuple[str, dict[str, bytes]]:
        with pdf.use_backend(get_backend(spec)):
            raw = extract(BLOCKS, None)
            deck = deck_json(classify(raw))
            render.render_backgrounds(BLOCKS, raw, deck, out, frozenset())
        files = {p.relative_to(out).as_posix(): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
        return json.dumps([raw, deck], sort_keys=True, default=str), files

    here, there = run("pdfium", tmp_path / "a"), run("sandbox", tmp_path / "b")
    assert here[0].replace(str(tmp_path / "a"), "") == there[0].replace(str(tmp_path / "b"), "")
    assert here[1] == there[1] and here[1]


# ---------------------------------------------------------------------- how the sandbox fails


def test_a_killed_worker_costs_its_documents_only() -> None:
    backend = SandboxBackend("pdfium", None, None)
    try:
        doc = backend.open(BLOCKS.read_bytes()) if BLOCKS.exists() else pytest.skip("no test PDFs built")
        proc = backend._proc
        assert proc is not None
        proc.kill()
        proc.wait()
        with pytest.raises(PdfError):
            doc[0].chars()
        with pytest.raises(PdfError, match="restarted"):
            doc[1]                                # a new worker does not know the old documents
        again = backend.open(BLOCKS)
        assert len(again[0].chars()) > 0
        doc.close()                               # closing a lost document is quiet
        again.close()
    finally:
        backend.shutdown()


def test_a_hanging_worker_is_killed_after_the_timeout(tmp_path: Path) -> None:
    (tmp_path / "slowpdf.py").write_text(textwrap.dedent("""
        import time
        class Slow:
            name = "slow"
            def open(self, source):
                time.sleep(60)
        backend = Slow()
    """))
    command = [interpreter.python(), "-c", f"import sys; sys.path.insert(0, {str(tmp_path)!r}); "
               "from beamer2slides.pdf.sandbox import main; main(['--backend', 'slowpdf:backend'])"]
    backend = SandboxBackend("pdfium", command, 3)
    try:
        with pytest.raises(PdfError, match="took too long"):
            backend.open(b"%PDF")
    finally:
        backend.shutdown()


def test_the_worker_serves_the_api_and_nothing_else() -> None:
    worker = Worker(get_backend("pdfium"))
    with pytest.raises(PdfError, match="no document"):
        worker.handle({"op": "chars", "doc": 7, "page": 0})
    if not BLOCKS.exists():
        pytest.skip("no test PDFs built")
    opened = worker.handle({"op": "open", "args": [BLOCKS.read_bytes()]})
    assert isinstance(opened, dict)
    doc = opened["doc"]
    assert isinstance(doc, int)
    for op, page in (("__class__", None), ("_handle", 0), ("page", 0), ("close", 0), ("textpage", 0), ("pdf", None)):
        with pytest.raises(PdfError, match="unknown"):
            worker.handle({"op": op, "doc": doc, "page": page, "args": []})
    size = worker.handle({"op": "page", "doc": doc, "page": None, "args": [0]})
    assert isinstance(size, tuple)
    width = size[0]
    assert isinstance(width, float) and width > 0
    with pytest.raises(TypeError):
        worker.handle({"op": "open", "args": ["C:/Windows/win.ini"]})  # bytes only: no paths into the worker


def test_the_worker_reads_its_requests_as_the_api_types() -> None:
    """A request's arguments are read as the method's parameters, so a wrong one is refused in
    the worker (and goes back as an error answer) instead of reaching the PDF library."""
    worker = Worker(get_backend("pdfium"))
    if not BLOCKS.exists():
        pytest.skip("no test PDFs built")
    opened = worker.handle({"op": "open", "args": [BLOCKS.read_bytes()]})
    assert isinstance(opened, dict)
    doc = opened["doc"]
    assert isinstance(doc, int)
    wrong: list[tuple[str, list[wire.Wire]]] = [("set_active", [[0], 1]), ("embedded_image", ["0"]),
                                                ("render", [1.0, (0, 0, 1), False]), ("objects", [True])]
    for op, args in wrong:
        with pytest.raises((wire.WireError, PdfError)):
            worker.handle({"op": op, "doc": doc, "page": 0, "args": args})
    widths = worker.handle({"op": "glyph_widths", "doc": doc, "page": 0, "args": [[[0, "A", 10.0]]]})
    assert isinstance(widths, list) and len(widths) == 1, "a request sent as a list reads as its tuple"


def test_an_answer_of_the_wrong_shape_is_a_pdf_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """The client reads every answer as its api type: a worker answering something else (a
    hostile PDF may own it) is a PdfError at the call, not a wrong value further on."""
    backend = SandboxBackend("pdfium", None, None)
    try:
        if not BLOCKS.exists():
            pytest.skip("no test PDFs built")
        doc = backend.open(BLOCKS.read_bytes())
        page = doc[0]
        real = wire.read_frame

        def lying(stream: wire.Reader) -> wire.Wire:
            real(stream)
            return {"ok": [{"type": "x", "items": [], "rect": (0, 0, 1, 1), "object": 0}]}

        monkeypatch.setattr(wire, "read_frame", lying)
        with pytest.raises(PdfError, match="drawings"):
            page.drawings()
        monkeypatch.setattr(wire, "read_frame", real)
        assert isinstance(page.drawings(), list), "the worker itself is still there"
        doc.close()
    finally:
        backend.shutdown()


def test_the_wire_carries_data_and_refuses_the_rest() -> None:
    array = np.arange(6, dtype=np.uint8).reshape(2, 3)
    char = api.Char(c="ﬁ", font="LMRoman10", size=10.0, color=0xFF0000, alpha=255, origin=(1.0, 2.0), box=(1, 2, 3, 4),
                    dir=(1.0, 0.0), obj=4, font_id=2, advance=0.0, synthetic=False, ascent=0.8, descent=-0.2,
                    exact_advance=True, ink=(1, 2, 3, 4))
    value = {"a": (1, 2.5, None, True), 3: [b"\x00\xff", array], "char": char, "nan": float("inf"),
             "np": np.float32(0.5)}
    buf = io.BytesIO()
    wire.write_frame(buf, value)
    buf.seek(0)
    back = wire.read_frame(buf)
    assert isinstance(back, dict)
    listed = back[3]
    assert isinstance(listed, list)
    got = listed[1]
    assert back["a"] == (1, 2.5, None, True) and listed[0] == b"\x00\xff"
    assert isinstance(got, np.ndarray) and np.array_equal(got, array)
    assert back["char"] == char and back["np"] == 0.5
    with pytest.raises(EOFError):
        wire.read_frame(buf)
    bad_values: list[Json] = [{"X": 1}, {"A": ["|O", [1], 0]}, {"C": ["Popen", {}]}, {"T": [1], "D": []}, {"B": 5},
                              {"C": ["Char", {"c": "x"}]},             # a field missing
                              {"C": ["PageObject", {"id": "0", "type": 2, "matrix": {"T": [1, 0, 0, 1, 0, 0]},
                                                    "parent": None, "children": [], "clip": None,
                                                    "marks": {"T": []}, "shown": True, "layer": ""}]}]  # a field of the wrong type
    for bad in bad_values:
        with pytest.raises(wire.WireError):
            wire.decode(bad, [b"\x00" * 8])
    with pytest.raises(wire.WireError):
        wire.encode(object(), [])
    with pytest.raises(wire.WireError):
        wire.encode(np.array([object()]), [])


def test_a_font_bbox_of_too_few_numbers_is_no_bbox() -> None:
    """A CFF top DICT whose FontBBox holds fewer than four numbers is no box: font_metrics goes on
    with what the font reports. It was the numbers there were, and font_metrics' `bbox[3]` then
    raised IndexError out of extract."""

    def cff(top: bytes) -> bytes:  # header, a name INDEX of "A", a top DICT INDEX of `top`
        return bytes([1, 0, 4, 1]) + bytes([0, 1, 1, 1, 2]) + b"A" + bytes([0, 1, 1, 1, 1 + len(top)]) + top

    assert api.cff_font_bbox(cff(bytes([139, 239, 139, 239, 5]))) == (0, 100, 0, 100)  # 0 100 0 100 FontBBox
    short = cff(bytes([139, 239, 5]))                                                   # 0 100 FontBBox
    assert api.cff_font_bbox(short) is None
    assert api.font_metrics(0.8, -0.2, short) == api.font_metrics(0.8, -0.2, b"")


# ---------------------------------------------------------------------- choosing the backend


def test_the_backend_is_chosen_from_outside(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "fakepdf.py").write_text(textwrap.dedent("""
        opened = []
        class Fake:
            name = "fake"
            def open(self, source):
                opened.append(source)
                return "a document"
        def make():
            return Fake()
        instance = Fake()
    """))
    monkeypatch.syspath_prepend(str(tmp_path))
    assert pdf.resolve("fakepdf:make").name == "fake"       # a factory
    assert pdf.resolve("fakepdf:instance").name == "fake"   # an object
    assert pdf.resolve("pdfium").name == "pdfium"
    assert pdf.resolve("sandbox").name == "sandbox:pdfium"
    assert pdf.resolve("pure").name == "pure" and not api.renders(pdf.resolve("pure"))
    assert api.renders(pdf.resolve("pdfium"))
    with pytest.raises(ValueError):
        pdf.resolve("nonsense")
    with pytest.raises(TypeError):
        pdf.resolve("fakepdf:opened")                        # a list is no backend
    with pdf.use_backend("fakepdf:instance"):
        assert pdf.Document("x.pdf") == "a document"
    assert pdf.backend().name != "fake"                      # put back
    monkeypatch.setenv(pdf.ENV, "fakepdf:make")
    old = pdf.set_backend(None)                              # None: the environment decides again
    try:
        assert pdf.Document(b"%PDF") == "a document"
    finally:
        pdf.set_backend(old)


def test_a_later_subpath_starts_inside_the_box() -> None:
    """A path of two subpaths: the second's start is in the box though no earlier item ends
    there (circuitikz's battery, short plate then long: the long one's far end was cut off and
    left out of every picture)."""
    short = [(api.SEG_MOVE, 93.0, 141.0, False), (api.SEG_LINE, 105.0, 141.0, False)]
    long = [(api.SEG_MOVE, 86.0, 145.0, False), (api.SEG_LINE, 111.0, 145.0, False)]
    traced = api.trace(short + long, False)
    assert traced is not None
    assert traced[1] == (86.0, 141.0, 111.0, 145.0)
    curved = api.trace(short + [(api.SEG_MOVE, 80.0, 150.0, False), (api.SEG_BEZIER, 81.0, 151.0, False),
                                (api.SEG_BEZIER, 82.0, 151.0, False), (api.SEG_BEZIER, 83.0, 150.0, False)], False)
    assert curved is not None and curved[1][0] == 80.0