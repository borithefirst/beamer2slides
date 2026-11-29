"""Form fields drawn into their pages as a printed page shows them (`pdf.printed`): an `animate`
animation's poster frame (packages-5, m8_animate) is a picture of the slide, its player is not,
and the run says what was kept. The page is built here as animate writes it: the poster a printed
widget (/F 4), its frames hidden widgets (/F 2) at the same /Rect, a button screen-only (/F 0)."""

import numpy as np
import pytest

from beamer2slides import pdf
from beamer2slides.classify import classify_page
from beamer2slides.extract import extract_page, widget_warning
from beamer2slides.pdf.api import OBJ_FORM, OBJ_PATH
from beamer2slides.pdf.printed import as_printed

SPECS = ["pdfium", "pure"]

PAGE = (200.0, 150.0)
TEXT = b"BT /F0 12 Tf 20 20 Td (The disc grows with each season.) Tj ET"
# animate's frame: a TikZ disc, its appearance's box 20 pt, put on a /Rect twice that size
DISC = (b"0.7 0.7 1 rg 0 G 0.4 w 19 10 m 19 14.97 14.97 19 10 19 c 5.03 19 1 14.97 1 10 c "
        b"1 5.03 5.03 1 10 1 c 14.97 1 19 5.03 19 10 c h B")
BUTTON = b"0 0.6 0 rg 0 0 20 15 re f"
POSTER = b"[80 60 120 100]"   # page space (y down): 80 50 120 90


def widget_pdf(poster_flags: int, states: bool) -> bytes:
    """One page: a sentence, an animation of two frames (`poster_flags` on its poster; `states`:
    its appearance one state of an /AP /N dictionary, /AS naming it), a button, a link."""
    objs: list[bytes] = []

    def add(b: bytes) -> int:
        objs.append(b)
        return len(objs)

    def stream(head: bytes, content: bytes) -> int:
        return add(b"<< %s /Length %d >>\nstream\n" % (head, len(content)) + content + b"\nendstream")

    disc = stream(b"/Type /XObject /Subtype /Form /BBox [0 0 20 20]", DISC)
    button = stream(b"/Type /XObject /Subtype /Form /BBox [0 0 20 15]", BUTTON)
    normal = b"<< /N << /On %d 0 R /Off %d 0 R >> >> /AS /On" % (disc, button) if states else b"<< /N %d 0 R >>" % disc
    poster = add(b"<< /Type /Annot /Subtype /Widget /FT /Btn /F %d /T (anm0) /Rect %s /AP %s >>"
                 % (poster_flags, POSTER, normal))
    frames = [add(b"<< /Type /Annot /Subtype /Widget /FT /Btn /F 2 /T (0.%d) /Rect %s /AP << /N %d 0 R >> >>"
                  % (k, POSTER, disc)) for k in range(2)]
    play = add(b"<< /Type /Annot /Subtype /Widget /FT /Btn /F 0 /T (0.Play) /Rect [80 30 100 45] "
               b"/AP << /N %d 0 R >> >>" % button)
    link = add(b"<< /Type /Annot /Subtype /Link /Rect [20 15 60 30] /Border [0 0 0] "
               b"/A << /S /URI /URI (https://example.org/) >> >>")
    content = stream(b"", TEXT)
    pages = len(objs) + 2
    page = add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %g %g] /Contents %d 0 R "
               b"/Resources << /Font << /F0 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> "
               b"/Annots [%s] >>" % (pages, *PAGE, content,
                                      b" ".join(b"%d 0 R" % o for o in (frames[0], frames[1], poster, play, link))))
    assert add(b"<< /Type /Pages /Kids [%d 0 R] /Count 1 >>" % page) == pages
    catalog = add(b"<< /Type /Catalog /Pages %d 0 R /AcroForm << /Fields [%s] >> >>"
                  % (pages, b" ".join(b"%d 0 R" % o for o in (frames[0], frames[1], poster, play))))
    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, catalog, xref)
    return bytes(out)


@pytest.mark.parametrize("spec", SPECS)
@pytest.mark.parametrize("states", [False, True], ids=["stream", "state"])
def test_a_printed_widget_is_drawn_into_its_page_after_its_own_objects(spec: str, states: bool) -> None:
    """The poster frame is a form drawn after the page's own objects, which keep their ids, inside
    the Widget mark counting the hidden frames; the button (never printed) and the frames are not
    drawn, the link is still a link; every backend answers the same."""
    data = widget_pdf(4, states)
    with pdf.use_backend(spec):
        given, printed = pdf.backend().open(data), pdf.Document(data)
        try:
            own, objects = given[0].objects(), printed[0].objects()
            assert [(o.type, o.parent, o.matrix, o.clip, o.marks) for o in objects[:len(own)]] == \
                [(o.type, o.parent, o.matrix, o.clip, o.marks) for o in own]
            added = objects[len(own):]
            assert [(o.type, o.parent, o.marks) for o in added] == [
                (OBJ_FORM, None, (("Widget", {"b2sFrames": 2}),)), (OBJ_PATH, added[0].id, ())]
            disc = printed[0].drawings()[-1]
            assert disc["rect"] == pytest.approx((82.0, 52.0, 118.0, 88.0), abs=0.5), "radius 9 of 20, twice"
            assert len(printed[0].drawings()) == len(given[0].drawings()) + 1, "the button is no drawing"
            assert printed[0].links() == given[0].links()
            assert "".join(c.c for c in printed[0].chars()) == "".join(c.c for c in given[0].chars())
        finally:
            given.close()
            printed.close()


@pytest.mark.parametrize("flags", [0, 2 | 4, 4 | 32], ids=["screen-only", "hidden", "noview"])
def test_a_widget_no_printed_page_shows_leaves_the_file_as_it_is(flags: int) -> None:
    assert as_printed(widget_pdf(flags, False)) is None


def test_a_file_without_widgets_opens_as_it_is() -> None:
    from beamer2slides.devtools.render_torture import MEDIA, pdf_bytes
    assert as_printed(pdf_bytes([b"0 0 1 rg 10 10 50 50 re f"], [], MEDIA, b"", b"")) is None
    assert as_printed(b"not a PDF") is None


def test_the_render_shows_the_poster_frame_and_not_the_player() -> None:
    with pdf.use_backend("pdfium"):
        doc = pdf.Document(widget_pdf(4, False))
        try:
            img = doc[0].render(2.0, clip=None, transparent=False)
        finally:
            doc.close()
    assert np.abs(img[140, 200].astype(int) - (179, 179, 255)).max() <= 1, "the disc's middle, (100, 70) pt"
    assert (img[2 * 107:2 * 118, 2 * 82:2 * 98] == 255).all(), "no button at (80-100, 105-120) pt"


@pytest.mark.parametrize("spec", SPECS)
def test_the_poster_frame_is_a_picture_and_the_run_says_so(spec: str) -> None:
    """raw.json records the printed widget; classify makes its disc a picture (it was an ellipse
    node: one frame of many, which a person swaps for the animation), never a diagram; the run
    says the animation converted as its poster frame only."""
    with pdf.use_backend(spec):
        doc = pdf.Document(widget_pdf(4, False))
        try:
            raw = extract_page(doc[0], "1")
        finally:
            doc.close()
    widgets = raw.get("widgets", [])
    assert [w["frames"] for w in widgets] == [2]
    assert widgets[0]["bbox"] == pytest.approx([81.2, 51.2, 118.8, 88.8], abs=0.1), "its stroke counted"
    assert "an animation of 2 frames is converted as its poster frame only" in widget_warning(0, widgets[0])
    slide = classify_page(raw, 12.0)
    kinds = [e["kind"] for e in slide["elements"]]
    assert "diagram" not in kinds and kinds.count("image") == 1
    image = next(e for e in slide["elements"] if e["kind"] == "image")
    assert np.allclose(image["bbox"], [82, 52, 118, 88], atol=2.0)
