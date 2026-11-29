"""Optional content (PDF layers) as the PDF opens (`PageObject.shown`, `pure.optional`): an
object of a layer the default configuration has off is listed by every backend like any other,
but no render draws it. ocgx2's `\\begin{ocg}{Answer}{ans}{0}` (a white box and the word
'Answer' over a diagram) read as an opaque cover burying the diagram (gone from deck and
background, lost_ink 129372 px) and as native text the PDF never shows; animate's `method=ocg`
frames, each a form with its own /OC over a white background, buried every frame but the last,
hidden one. The states each case expects are PDFium's renders, measured."""

import zlib
from collections.abc import Mapping
from pathlib import Path

import pytest

from beamer2slides import pdf
from beamer2slides.agent import AgentContext
from beamer2slides.agent.deck_tools import deck_inspect
from beamer2slides.extract import Visibility, extract_page, layers_warning, page_warnings
from beamer2slides.pdf.pure import foxit
from beamer2slides.pdf.pure.backend import Document as PureDocument
from beamer2slides.pdf.pure.backend import Page as PurePage
from beamer2slides.pdf.pure.content import PObj

BACKENDS = ["pdfium", "sandbox", "pure"]
TEXT_BACKENDS = ["pdfium", "sandbox", pytest.param("pure", marks=pytest.mark.skipif(
    not foxit.available(), reason="no PDFium font cache: python -m beamer2slides.pdf.pure.foxit"))]
SQUARE = b"1 0 0 rg 10 10 30 30 re f"   # red, over the middle of a 50 pt page
OFF = b"<< /Type /OCG /Name (off) >>"   # object 5
ON = b"<< /Type /OCG /Name (on) >>"     # object 6
STANDARD = b"<< /OCGs [5 0 R 6 0 R] /D << /BaseState /ON /OFF [5 0 R] >> >>"
HELV = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"


def document(content: bytes, properties: Mapping[str, int], layers: bytes | None, objects: list[bytes],
             xobjects: Mapping[str, int], size: tuple[int, int]) -> bytes:
    """A one-page PDF: 1 catalog (with `layers` as its /OCProperties), 2 pages, 3 the page,
    4 its content, then `objects` from 5 on; Helvetica as /F1 (the last object)."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R%s >>" % (b" /OCProperties " + layers if layers else b""),
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>", b"",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream", *objects, HELV]
    named = b" ".join(b"/%s %d 0 R" % (k.encode(), v) for k, v in properties.items())
    xs = b" ".join(b"/%s %d 0 R" % (k.encode(), v) for k, v in xobjects.items())
    objs[2] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R /Resources << "
               b"/Properties << %s >> /XObject << %s >> /Font << /F1 %d 0 R >> >> >>" % (*size, named, xs, len(objs)))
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


def marked(name: bytes, inner: bytes) -> bytes:
    return b"/OC /%s BDC " % name + inner + b" EMC"


def form(oc: bytes, inner: bytes, resources: bytes) -> bytes:
    return (b"<< /Type /XObject /Subtype /Form /BBox [0 0 400 300] %s /Resources << %s >> /Length %d >>\n"
            b"stream\n%s\nendstream" % (oc, resources, len(inner), inner))


def image(oc: bytes) -> bytes:
    data = zlib.compress(b"\xff\x00\x00" * 4)
    return (b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 "
            b"/Filter /FlateDecode %s /Length %d >>\nstream\n" % (oc, len(data)) + data + b"\nendstream")


def ocmd(rest: bytes) -> list[bytes]:
    return [OFF, ON, b"<< /Type /OCMD %s >>" % rest]


Case = tuple[bytes, Mapping[str, int], bytes | None, list[bytes], Mapping[str, int], bool]
# name: (content, /Properties, /OCProperties, objects from 5, XObjects, PDFium draws the square)
CASES: dict[str, Case] = {
    "in /OFF": (marked(b"p", SQUARE), {"p": 5}, STANDARD, [OFF, ON], {}, False),
    "not in /OFF": (marked(b"p", SQUARE), {"p": 6}, STANDARD, [OFF, ON], {}, True),
    "BaseState OFF": (marked(b"p", SQUARE), {"p": 6}, b"<< /OCGs [5 0 R 6 0 R] /D << /BaseState /OFF >> >>",
                      [OFF, ON], {}, False),
    "BaseState OFF, in /ON": (marked(b"p", SQUARE), {"p": 6},
                              b"<< /OCGs [5 0 R 6 0 R] /D << /BaseState /OFF /ON [6 0 R] >> >>", [OFF, ON], {}, True),
    "not in /OCGs": (marked(b"p", SQUARE), {"p": 5}, b"<< /OCGs [6 0 R] /D << /OFF [5 0 R] >> >>", [OFF, ON], {}, True),
    "no /OCProperties": (marked(b"p", SQUARE), {"p": 5}, None, [OFF, ON], {}, True),
    "/Usage /View /ViewState OFF": (marked(b"p", SQUARE), {"p": 5}, b"<< /OCGs [5 0 R] /D << >> >>",
                                    [b"<< /Type /OCG /Usage << /View << /ViewState /OFF >> >> >>"], {}, False),
    "/ViewState ON beats /OFF": (marked(b"p", SQUARE), {"p": 5}, b"<< /OCGs [5 0 R] /D << /OFF [5 0 R] >> >>",
                                 [b"<< /Type /OCG /Usage << /View << /ViewState /ON >> >> >>"], {}, True),
    "/Design /State OFF": (marked(b"p", SQUARE), {"p": 5}, b"<< /OCGs [5 0 R] /D << >> >>",
                           [b"<< /Type /OCG /Usage << /Design << /State /OFF >> >> >>"], {}, True),
    "/Intent /Design": (marked(b"p", SQUARE), {"p": 5}, b"<< /OCGs [5 0 R] /D << /OFF [5 0 R] >> >>",
                        [b"<< /Type /OCG /Intent /Design >>"], {}, True),
    "a /Configs entry for View": (marked(b"p", SQUARE), {"p": 6},
                                  b"<< /OCGs [5 0 R 6 0 R] /D << >> /Configs [<< /OFF [6 0 R] >> "
                                  b"<< /Intent /View /OFF [6 0 R] >>] >>", [OFF, ON], {}, False),
    "/AS View usage OFF": (marked(b"p", SQUARE), {"p": 5}, b"<< /OCGs [5 0 R] /D << /AS [<< /Event /View "
                           b"/OCGs [5 0 R] /View << /ViewState /OFF >> >>] >> >>", [OFF], {}, False),
    "OCMD AnyOn": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/OCGs [5 0 R 6 0 R]"), {}, True),
    "OCMD AllOn": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/OCGs [5 0 R 6 0 R] /P /AllOn"), {}, False),
    "OCMD AnyOff": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/OCGs [5 0 R 6 0 R] /P /AnyOff"), {}, True),
    "OCMD AllOff": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/OCGs [5 0 R 6 0 R] /P /AllOff"), {}, False),
    "OCMD of no group": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/OCGs [] /P /AllOff"), {}, True),
    "OCMD's other entries passed over": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/OCGs [5 0 R 3]"), {}, False),
    "VE Not": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/VE [/Not 5 0 R]"), {}, True),
    "VE And": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/VE [/And 5 0 R 6 0 R]"), {}, False),
    "VE nested": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/VE [/And 6 0 R [/Not [/Or 5 0 R]]]"), {}, True),
    "VE before OCGs": (marked(b"m", SQUARE), {"m": 7}, STANDARD, ocmd(b"/VE [/Or 6 0 R] /OCGs 5 0 R"), {}, True),
    "a dictionary in the stream": (b"/OC << /Type /OCMD /OCGs 5 0 R >> BDC " + SQUARE + b" EMC", {}, STANDARD,
                                   [OFF, ON], {}, True),
    "another tag": (b"/Span /p BDC " + SQUARE + b" EMC", {"p": 5}, STANDARD, [OFF, ON], {}, True),
    "nested in an on layer": (marked(b"q", marked(b"p", SQUARE)), {"p": 5, "q": 6}, STANDARD, [OFF, ON], {}, False),
    "a form's /OC": (b"/Fm Do", {}, STANDARD, [OFF, ON, form(b"/OC 5 0 R", SQUARE, b"")], {"Fm": 7}, False),
    "a form in an off layer": (marked(b"p", b"/Fm Do"), {"p": 5}, STANDARD, [OFF, ON, form(b"", SQUARE, b"")],
                               {"Fm": 7}, False),
    "an off layer in a form": (b"/Fm Do", {}, STANDARD,
                               [OFF, ON, form(b"", marked(b"p", SQUARE), b"/Properties << /p 5 0 R >>")], {"Fm": 7},
                               False),
    "an image's /OC": (b"q 30 0 0 30 10 10 cm /Im Do Q", {}, STANDARD, [OFF, ON, image(b"/OC 5 0 R")], {"Im": 7},
                       False),
}


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("name", list(CASES))
def test_an_object_shows_as_the_render_draws_it(backend: str, name: str) -> None:
    content, properties, layers, objects, xobjects, drawn = CASES[name]
    with pdf.use_backend(backend):
        doc = pdf.Document(document(content, properties, layers, objects, xobjects, (50, 50)))
        try:
            page = doc[0]
            pixels = page.render(1.0, None, False)
            assert bool((pixels[20:30, 20:30, 1] < 128).any()) is drawn   # (green gone: the red square)
            leaf = page.objects()[-1]
            assert leaf.shown is drawn
        finally:
            doc.close()


def answer_page(layers: bytes) -> bytes:
    """ocgx2's toggled answer (codereview15 ocg.tex): a blue box with a red line over it, then, in
    layer `ans`, a white box over both and the word 'Answer'."""
    diagram = b"0.4 0.4 1 rg 150 100 85 57 re f 1 0 0 RG 2 w 155 105 m 230 152 l S\n"
    answer = b"1 g 145 95 95 67 re f BT 0 g /F1 12 Tf 175 125 Td (Answer) Tj ET"
    return document(diagram + marked(b"ans", answer), {"ans": 5}, layers, [b"<< /Type /OCG /Name (Answer) >>"],
                    {}, (400, 300))


@pytest.mark.parametrize("backend", TEXT_BACKENDS)
def test_an_off_layer_buries_nothing_and_is_no_text(backend: str) -> None:
    with pdf.use_backend(backend):
        doc = pdf.Document(answer_page(b"<< /OCGs [5 0 R] /D << /OFF [5 0 R] >> >>"))
        try:
            page = doc[0]
            assert [po.shown for po in page.objects()] == [True, True, False, False]
            assert not Visibility(page).buried_objects() & {0, 1}
            raw = extract_page(page, "1")
        finally:
            doc.close()
    assert [d["fill"] or d["stroke"] for d in raw["drawings"]] == ["#6666ff", "#ff0000"]
    assert not raw["spans"] and raw.get("hidden_text") == ["Answer"]
    assert raw.get("layers_off") == ["Answer"]
    assert page_warnings(raw) == [
        "warning: page 1: what the PDF's layer 'Answer' draws is left out, as the PDF opens with it off "
        "(a viewer can turn it on: an answer shown on a click, an animation's other frames)"]


@pytest.mark.parametrize("backend", TEXT_BACKENDS)
def test_a_layer_that_is_on_still_buries_what_it_covers(backend: str) -> None:
    """The guard `Visibility.buried_objects` keeps: the same white box shown buries the diagram."""
    with pdf.use_backend(backend):
        doc = pdf.Document(answer_page(b"<< /OCGs [5 0 R] /D << >> >>"))
        try:
            page = doc[0]
            assert all(po.shown for po in page.objects())
            assert Visibility(page).buried_objects() >= {0, 1}
            raw = extract_page(page, "1")
        finally:
            doc.close()
    assert [d["fill"] for d in raw["drawings"]] == ["#ffffff"]
    assert [s["text"] for s in raw["spans"]] == ["Answer"]
    assert "layers_off" not in raw and not page_warnings(raw)


@pytest.mark.parametrize("backend", BACKENDS)
def test_an_animation_of_layers_is_its_first_frame(backend: str) -> None:
    """animate's `method=ocg` (codereview15 anim.tex): a form per frame with its own /OC, each
    painting a white background and its ball; the first frame is on, the others off. Each white
    background buried the frames before it, and the diagram was the last, hidden frame."""
    frames = [form(b"/OC %d 0 R" % (5 + 2 * k),
                   b"1 g 0 0 200 60 re f 1 0 0 rg %d 20 20 20 re f" % (10 + 50 * k), b"")
              for k in range(3)]
    objects = [b for k in range(3) for b in (b"<< /Type /OCG /Name (0.%d) >>" % k, frames[k])]
    data = document(b"/F0 Do /F1 Do /F2 Do", {}, b"<< /OCGs [5 0 R 7 0 R 9 0 R] /D << /OFF [7 0 R 9 0 R] >> >>",
                    objects, {"F0": 6, "F1": 8, "F2": 10}, (400, 300))
    with pdf.use_backend(backend):
        doc = pdf.Document(data)
        try:
            page = doc[0]
            assert [po.shown for po in page.objects()] == [True] * 3 + [False] * 6
            assert [po.layer for po in page.objects()] == [""] * 3 + ["0.1"] * 3 + ["0.2"] * 3
            raw = extract_page(page, "1")
            pixels = page.render(1.0, None, False)
        finally:
            doc.close()
    assert [(d["fill"], d["bbox"][0]) for d in raw["drawings"]] == [("#ffffff", 0.0), ("#ff0000", 10.0)]
    assert pixels[300 - 30, 20, 1] < 128 and pixels[300 - 30, 70, 1] > 128   # frame 0's ball, not frame 1's
    assert raw.get("layers_off") == ["0.1", "0.2"]
    assert "2 layers ('0.1', '0.2') draw is left out" in page_warnings(raw)[0]


def test_a_warning_names_a_few_of_many_layers() -> None:
    warning = layers_warning(2, [f"0.{k}" for k in range(1, 100)])
    assert warning.startswith("warning: page 3: what the PDF's 99 layers ('0.1', '0.2', '0.3', '0.4', '0.5', "
                              "'0.6', 93 more) draw is left out")


def test_the_agent_tools_warn_of_a_layer_left_out(tmp_path: Path) -> None:
    (tmp_path / "talk.pdf").write_bytes(answer_page(b"<< /OCGs [5 0 R] /D << /OFF [5 0 R] >> >>"))
    result = deck_inspect(AgentContext.offline(tmp_path), pdf="talk.pdf", checks=False, debug_images=False)
    assert result.ok
    assert [d.message for d in result.diagnostics if d.where == "pdf"] == [
        "page 1: what the PDF's layer 'Answer' draws is left out, as the PDF opens with it off "
        "(a viewer can turn it on: an answer shown on a click, an animation's other frames)"]


ON_LAYERS = ("not in /OFF", "BaseState OFF, in /ON", "not in /OCGs", "/ViewState ON beats /OFF", "OCMD AnyOn",
             "OCMD AnyOff", "VE Not", "a dictionary in the stream")


def test_only_a_page_naming_a_layer_that_is_off_is_parsed_again() -> None:
    """pdfium_backend asks the pure parser only of a page whose resources name an optional
    content dictionary that is off (`names_layers_off`, read without the content): ocgx2's
    footline layer, on, on every page made objects() of a 6000-mark pgfplots page 0.04 -> 0.60 s."""
    plain = document(SQUARE, {}, None, [], {}, (50, 50))
    assert not PureDocument(plain)[0].names_layers_off()
    for name, (content, properties, layers, objects, xobjects, drawn) in CASES.items():
        page = PureDocument(document(content, properties, layers, objects, xobjects, (50, 50)))[0]
        assert page.names_layers_off() or drawn, name   # (an off group under another tag counts too)
    for name in ON_LAYERS:
        content, properties, layers, objects, xobjects, drawn = CASES[name]
        assert drawn and not PureDocument(document(content, properties, layers, objects, xobjects,
                                                   (50, 50)))[0].names_layers_off(), name


@pytest.mark.parametrize("name", ON_LAYERS)
def test_a_page_of_layers_all_on_is_read_once(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    parsed: list[int] = []
    parse = PurePage._parse

    def counted(self: PurePage) -> list[PObj]:
        parsed.append(self.index)
        return parse(self)

    monkeypatch.setattr(PurePage, "_parse", counted)
    content, properties, layers, objects, xobjects, _ = CASES[name]
    with pdf.use_backend("pdfium"):
        doc = pdf.Document(document(content, properties, layers, objects, xobjects, (50, 50)))
        try:
            assert all(po.shown for po in doc[0].objects())
        finally:
            doc.close()
    assert parsed == []
