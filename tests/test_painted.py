"""How a path paints where PDFium's API does not say (`pdf.pure.painted`), as extract reads it.

Ghostscript (ps2pdf, gs -sDEVICE=pdfwrite) writes pgf's shadings as fills of a Pattern colour
space, where pdfTeX writes `sh` in a form: PDFium's colour for such a fill is white, so beamer's
ball bullets were opaque white squares that hid the words drawn before them, and a block's title
shading a white panel (hunt pipelines-1, m_balls_gsebook.pdf, m_balls_dvips.pdf)."""

import pytest

from beamer2slides import pdf
from beamer2slides.devtools.render_torture import pdf_bytes
from beamer2slides.extract import extract_page
from beamer2slides.pdf.pure import foxit
from beamer2slides.raw_types import RawPage

# Helvetica is not embedded: the pure reader draws it with PDFium's own faces from their cache.
needs_faces = pytest.mark.skipif(not foxit.available(),
                                 reason="no PDFium font cache: python -m beamer2slides.pdf.pure.foxit")
BACKENDS = ["pdfium", "sandbox", pytest.param("pure", marks=needs_faces)]
PAGE = (0.0, 0.0, 362.8, 272.1)  # beamer's 128 x 96 mm
FONT = b" /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>"
# beamer's ball as Ghostscript writes it: a radial shading pattern (m_balls_gsebook.pdf's R7)
BALL = (b" /Pattern << /P0 << /PatternType 2 /Matrix [1 0 0 1 22.08 148.26] /Shading << /ShadingType 3"
        b" /ColorSpace /DeviceRGB /Coords [1.67 3.67 0 2.57 2.57 2.57] /Extend [true false] /Function"
        b" << /FunctionType 2 /Domain [0 1] /C0 [0.8 0.8 1] /C1 [0.2 0.2 0.7] /N 1 >> >> >> >>")


def raw_page(content: bytes, backend: str) -> RawPage:
    with pdf.use_backend(backend):
        doc = pdf.Document(pdf_bytes([content], [], PAGE, FONT + BALL, b""))
        try:
            return extract_page(doc[0], "1")
        finally:
            doc.close()


def words(page: RawPage) -> str:
    return " ".join(s["text"].strip() for s in page["spans"])


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_pattern_fill_over_the_page_hides_no_words(backend: str) -> None:
    """dvips draws the ball as a page-size `re f` whose radial shading paints only the ball,
    after the words of its item: read as an opaque white fill it hid the frame title and the
    first item (m_balls_dvips.pdf). A pattern is no cover."""
    page = raw_page(b"BT /F1 14.3 Tf 8.5 252 Td (Why caches matter) Tj ET BT /F1 10.9 Tf 32.8 148.3 Td (Reads) Tj ET"
                    b" q /Pattern cs /P0 scn 0 0 362.8 272.1 re f Q", backend)
    assert words(page) == "Why caches matter Reads"
    assert "hidden_text" not in page


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_shading_pattern_fill_is_a_picture_as_pdftex_draws_it(backend: str) -> None:
    """Ghostscript's ball bullet is a 5.14 pt `re f` of its shading pattern: read as a white
    square, the list's bullet was a white box. It is a shading on whole points, as PDFium reports
    pdfTeX's `sh` of the same ball (m_balls.pdf: [22, 118, 28, 124]), and no drawing."""
    page = raw_page(b"BT /F1 10.9 Tf 32.8 148.3 Td (Reads dominate) Tj ET"
                    b" q /Pattern cs /P0 scn 22.08 148.26 5.14 5.14 re f Q", backend)
    assert words(page) == "Reads dominate"
    assert [(i["bbox"], i["px"]) for i in page["images"]] == [([22.0, 118.0, 28.0, 124.0], [6, 6])]
    assert page["drawings"] == []


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_plain_fill_on_a_page_of_patterns_still_covers(backend: str) -> None:
    """The guard holds: an opaque white fill painted after words hides them, also on a page whose
    resources name a pattern (and so are read by the pure parser on PDFium too)."""
    page = raw_page(b"BT /F1 10.9 Tf 32.8 148.3 Td (Reads) Tj 0 30 Td (Covered) Tj ET 1 g 30 175 80 15 re f"
                    b" q /Pattern cs /P0 scn 22.08 148.26 5.14 5.14 re f Q", backend)
    assert words(page) == "Reads"
    assert page.get("hidden_text") == ["Covered"]
    assert [(d["fill"], d["bbox"]) for d in page["drawings"]] == [("#ffffff", [30.0, 82.1, 110.0, 97.1])]
