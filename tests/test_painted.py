"""How a path paints where PDFium's API does not say (`pdf.pure.painted`), as extract reads it.

Ghostscript (ps2pdf, gs -sDEVICE=pdfwrite) writes pgf's shadings as fills of a Pattern colour
space, where pdfTeX writes `sh` in a form: PDFium's colour for such a fill is white, so beamer's
ball bullets were opaque white squares that hid the words drawn before them, and a block's title
shading a white panel (hunt pipelines-1, m_balls_gsebook.pdf, m_balls_dvips.pdf). Ghostscript and
cairo put a soft mask or an alpha on the transparency group form around a path, whose contents
start without it: beamer's shadow was an opaque black cover over its block's title (pipelines-2)."""

import pytest

from beamer2slides import pdf
from beamer2slides.classify import classify
from beamer2slides.devtools.render_torture import pdf_bytes
from beamer2slides.extract import extract_page
from beamer2slides.pdf.pure import foxit
from beamer2slides.raw_types import RawDoc, RawPage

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


# ---------------------------------------------------------------------- transparency groups

# The ExtGStates of `grouped_pdf`: a luminosity soft mask (its group form the last object), a
# constant alpha of 0.4, a blend mode. Ghostscript and cairo set the first on the form around
# beamer's shadow rectangle; TikZ's `transparency group, opacity=0.4` the second on its group.
GROUP_STATES = b"/ExtGState << /M << /SMask << /Type /Mask /S /Luminosity /G %d 0 R >> >> /H << /ca 0.4 /CA 0.4 >>" \
               b" /B << /BM /Multiply >> >>"
GROUP = b"/Group << /S /Transparency >>"


def grouped_pdf(content: bytes, forms: list[tuple[bytes, bytes]]) -> bytes:
    """A one-page PDF (beamer's size): Helvetica as /F1, `GROUP_STATES`, and the forms as /X0,
    /X1... ((dictionary entries, content); each sees the same resources)."""
    n_forms = len(forms)
    mask = 5 + n_forms  # catalog, pages, page, contents, forms, then the mask's group
    resources = b"<< %s %s /XObject << %s >> >>" % (FONT, GROUP_STATES % mask, b" ".join(
        b"/X%d %d 0 R" % (k, 5 + k) for k in range(n_forms)))
    mask_content = b"1 g 0 0 400 300 re f"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 362.8 272.1] /Resources %s /Contents 4 0 R >>" % resources,
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content)]
    objs += [b"<< /Type /XObject /Subtype /Form /BBox [0 0 362.8 272.1] %s /Resources %s /Length %d >>\nstream\n%s"
             b"\nendstream" % (entries, resources, len(body), body) for entries, body in forms]
    objs.append(b"<< /Type /XObject /Subtype /Form /BBox [0 0 400 300] /Group << /S /Transparency /CS /DeviceGray >>"
                b" /Length %d >>\nstream\n%s\nendstream" % (len(mask_content), mask_content))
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


TITLE = b"BT /F1 11.9 Tf 1 g 10.9 146 Td (Mean latency) Tj ET 0 g "
SHADOW = b"10.9 123 349 33 re f"  # beamer's shadow rectangle under the block (m_block_gsebook.pdf)


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_soft_mask_on_a_group_form_masks_its_contents(backend: str) -> None:
    """Ghostscript and cairo wrap beamer's shadow rectangle in a transparency group whose soft
    mask is set on the form (pdfTeX sets it on the path). The group's contents start with no soft
    mask of their own, and the rectangle read as an opaque black cover over the block's title,
    which was hidden (m_block_gsebook.pdf, m_block_cairo.pdf). It is soft-masked, as pdfTeX's is."""
    with pdf.use_backend(backend):
        doc = pdf.Document(grouped_pdf(TITLE + b"q /M gs /X0 Do Q", [(GROUP, SHADOW)]))
        try:
            assert [(d.get("fill"), d.get("soft_mask"), d.get("fill_opacity")) for d in doc[0].drawings()] == [
                ((0.0, 0.0, 0.0), True, 1.0)]
            page = extract_page(doc[0], "1")
        finally:
            doc.close()
    assert words(page) == "Mean latency"
    assert "hidden_text" not in page


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_group_forms_alpha_and_blend_reach_its_contents(backend: str) -> None:
    """TikZ's `transparency group, opacity=0.4`: the constant alpha is the form's, its contents
    are opaque within it. They read as opaque boxes and letters, an opaque native diagram where
    see-through drawings stay pictures (m_group.pdf); they are drawn at 0.4, letters at 102. A
    blend mode on the form is the drawing's `soft_mask` (transparency without alpha)."""
    with pdf.use_backend(backend):
        doc = pdf.Document(grouped_pdf(b"q /H gs /X0 Do Q q /B gs /X1 Do Q", [
            (GROUP, b"0.7 0.7 1 rg 20 20 80 30 re f BT /F1 10 Tf 0 g 30 30 Td (Group) Tj ET"),
            (GROUP, b"1 0 0 rg 120 20 80 30 re f")]))
        try:
            page = doc[0]
            assert [(d.get("fill_opacity"), d.get("soft_mask")) for d in page.drawings()] == [(0.4, False), (1.0, True)]
            assert {c.alpha for c in page.chars()} == {102}
        finally:
            doc.close()


@pytest.mark.parametrize("backend", BACKENDS)
def test_a_group_without_alpha_or_mask_and_a_plain_form_change_nothing(backend: str) -> None:
    """The guard: pdfpages includes each page as a form with a transparency /Group and nothing
    else, which PDFium calls transparent; its contents are as opaque as before, and a fill in it
    still hides the words drawn before it. A form without a group already hands its alpha to its
    contents as they are parsed: it is not counted twice (0.4, not 0.16)."""
    with pdf.use_backend(backend):
        doc = pdf.Document(grouped_pdf(b"BT /F1 10 Tf 30 230 Td (Covered) Tj 0 -40 Td (Seen) Tj ET /X0 Do q /H gs /X1 Do Q", [
            (GROUP, b"1 g 20 220 200 30 re f"),
            (b"", b"0 0 1 rg 120 20 80 30 re f")]))
        try:
            page = doc[0]
            assert [(d.get("fill_opacity"), d.get("soft_mask")) for d in page.drawings()] == [(1.0, False), (0.4, False)]
            raw = extract_page(page, "1")
        finally:
            doc.close()
    assert words(raw) == "Seen"
    assert raw.get("hidden_text") == ["Covered"]


def test_a_shadow_cairo_clips_is_the_blocks_shadow() -> None:
    """pdftocairo -pdf writes beamer's shadow on whole points, [11, 115, 360, 149], clipped to
    pdfTeX's [11.4, 115.5, 359.3, 148.7], in a group form carrying the soft mask: a clipped fill is
    no panel (its box is only its clip's), so the shadow was a figure that took the whole block
    with it, words and all (m_block_cairo.pdf). A soft-masked fill is a panel candidate whatever
    clips it - what shows of it is never its box, and render checks it showing - and its shadow
    pieces are read from what its clip lets show, 4 pt right of and below the body."""
    content = (b"0.15 0.15 0.53 rg 7.4 145 347.9 15.6 re f BT /F1 11.9 Tf 1 g 10.9 148.5 Td (Mean latency) Tj ET"
               b" q /M gs /X0 Do Q 0.91 0.91 0.95 rg 7.4 127.4 347.9 15.2 re f"
               b" BT /F1 10.9 Tf 0 g 10.9 131 Td (The expected cost is small.) Tj ET")
    doc = pdf.Document(grouped_pdf(content, [(GROUP, b"11.4 123.4 347.9 33.2 re W n 0 g 11 123.1 349 34 re f")]))
    try:
        page = extract_page(doc[0], "1")
    finally:
        doc.close()
    page["frame_label"] = None
    assert [i["bbox"] for i in page["images"]] == [[355.0, 115.0, 360.0, 149.0], [11.0, 144.0, 360.0, 149.0]]
    raw: RawDoc = {"version": 1, "source": {"pdf": "cairo.pdf", "producer": "", "pages": 1, "title": ""},
                   "pages": [page]}
    elements = classify(raw)["slides"][0]["elements"]
    assert [e["kind"] for e in elements if e["kind"] == "image"] == []
    assert any(e["kind"] == "shape" and e.get("shadow") for e in elements)
    assert sorted(" ".join(r["text"] for p in e["paragraphs"] for r in p["runs"]).strip()
                  for e in elements if e["kind"] == "text") == ["Mean latency", "The expected cost is small."]
