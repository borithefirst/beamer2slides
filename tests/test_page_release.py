"""A page is let go when a loop is done with it (`PdfDocument.release`). Every page a document had
handed out was kept until `close`, and with it PDFium's render cache of the images it decoded:
36 MB a page under a 2000 px background picture, so rendering a 100-page deck of one background
template peaked at 1.6 GB (render opens the PDF twice), a deck of 25 full-page photos at 1.9 GB,
and 100 of them passed 3 GB. Render, the debug overlays, fidelity, the checks and the notes'
word pairing visit each page once and release it after; extract.Reading keeps its pages for the
extract pass after the notes' (an LRU there made extract 8x slower)."""

import gc
import weakref
import zlib
from pathlib import Path

import numpy as np
import pytest

from beamer2slides import pdf
from beamer2slides.pdf import pdfium_backend
from beamer2slides.pdf.api import PdfError
from beamer2slides.pdf.sandbox import SandboxBackend
from beamer2slides.typing_compat import override

PAGES = 4
WIDTH, HEIGHT = 400, 300  # pt
PICTURE = 64              # px: the image every page draws under its words


def deck_pdf() -> bytes:
    """PAGES pages, each an image XObject (one shared stream, as a background template draws it)
    under a line of Helvetica words of its own."""
    rows = np.arange(PICTURE, dtype=np.uint8)
    pixels = np.stack([np.tile(rows[:, None] * 4, (1, PICTURE)), np.tile(rows[None, :] * 4, (PICTURE, 1)),
                       np.full((PICTURE, PICTURE), 200, np.uint8)], axis=2)
    data = zlib.compress(pixels.tobytes())
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",  # (the page tree, below)
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB /BitsPerComponent 8 "
            b"/Filter /FlateDecode /Length %d >>\nstream\n" % (PICTURE, PICTURE, len(data)) + data + b"\nendstream"]
    kids: list[bytes] = []
    for k in range(PAGES):
        content = b"q %d 0 0 %d 0 0 cm /Im0 Do Q BT /F1 18 Tf 30 %d Td (Slide %d words) Tj ET" % (
            WIDTH, HEIGHT, 200 - 20 * k, k + 1)
        objs.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents %d 0 R "
                    b"/Resources << /Font << /F1 3 0 R >> /XObject << /Im0 4 0 R >> >> >>" % (WIDTH, HEIGHT, len(objs)))
        kids.append(b"%d 0 R" % len(objs))
    objs[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), PAGES)
    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for k, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % k + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


@pytest.mark.parametrize("spec", ["pdfium", "sandbox", "pure"])
def test_a_released_page_leaves_the_document_and_reads_again_afresh(spec: str) -> None:
    backend = pdf.resolve(spec)
    doc = backend.open(deck_pdf())
    try:
        first = doc[1]
        words = "".join(ch.c for ch in first.chars())
        objects = first.objects()
        assert words == "Slide 2 words"
        doc.release(1)
        again = doc[1]
        assert again is not first and again is doc[1]   # read afresh, then the same object again
        assert "".join(ch.c for ch in again.chars()) == words and again.objects() == objects
        doc.release(-1)   # (negative counts from the end, as for doc[i]; a page never read: nothing)
        doc.release(1)
        doc.release(1)
    finally:
        doc.close()
        if isinstance(backend, SandboxBackend):
            backend.shutdown()


def test_pdfiums_released_page_frees_its_page_now_and_refuses_to_be_used() -> None:
    doc = pdfium_backend.Document(deck_pdf())
    try:
        page = doc[0]
        page.render(2.0, clip=None, transparent=False)
        page.chars()
        page.drawings()   # (asks the pure reader how its paths paint: `Page._painting`)
        textpage = page.textpage()
        held = page.page
        pure = doc.pure._doc
        assert held is not None and pure is not None and 0 in pure._pages
        doc.release(0)
        assert page.page is None and held.raw is None and textpage.raw is None   # PDFium's page and text page closed
        assert 0 not in pure._pages and page._paint is None   # the pure reader's page went with it
        for use in (page.objects, page.chars, page.drawings, page.images, page.links):
            with pytest.raises(PdfError, match="released"):
                use()
        with pytest.raises(PdfError, match="released"):
            page.render(1.0, clip=None, transparent=False)
        with pytest.raises(PdfError, match="released"):
            page.glyph_widths([(0, "S", 18.0)])
        # Nothing of the document holds the page back: without the garbage collector it is gone
        # as its last reference goes (a page held its document, which held its pages: a cycle).
        ref = weakref.ref(doc[2])
        gc.disable()
        try:
            doc.release(2)
            assert ref() is None
        finally:
            gc.enable()
    finally:
        doc.close()


class Watched(pdfium_backend.Document):
    """PDFium's document, counting the pages it holds at once."""

    def __init__(self, source: str | Path | bytes) -> None:
        super().__init__(source)
        self.most = 0

    @override
    def __getitem__(self, index: int) -> pdfium_backend.Page:
        page = super().__getitem__(index)
        self.most = max(self.most, len(self._pages))
        return page


class Watching:
    name = "watching"

    def __init__(self) -> None:
        self.opened: list[Watched] = []

    def open(self, source: str | Path | bytes) -> Watched:
        doc = Watched(source)
        self.opened.append(doc)
        return doc


def test_render_and_the_debug_overlays_hold_one_page_at_a_time(tmp_path: Path) -> None:
    from beamer2slides.classify import classify
    from beamer2slides.debug import render_debug
    from beamer2slides.extract import extract
    from beamer2slides.ir import deck_json
    from beamer2slides.render import render_backgrounds

    path = tmp_path / "deck.pdf"
    path.write_bytes(deck_pdf())
    raw = extract(path, None)
    classified = classify(raw)
    deck = deck_json(classified)
    assert [s["page"] for s in classified["slides"]] == list(range(PAGES))
    watching = Watching()
    with pdf.use_backend(watching):
        backgrounds = render_backgrounds(path, raw, deck, tmp_path / "out", frozenset())
        debug = render_debug(path, classified, tmp_path / "debug", 1.0)
    assert len(backgrounds) == len(debug) == PAGES
    assert len(watching.opened) == 3                        # render's two, the debug overlays' one
    assert [d.most for d in watching.opened] == [1, 1, 1]   # each page let go before the next
