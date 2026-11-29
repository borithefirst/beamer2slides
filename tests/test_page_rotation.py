"""Pages turned by /Rotate convert as a viewer shows them (api.PageSpace, geometry-1): a landscape
slide stored as a portrait page and turned back by /Rotate 90 (pdflscape, `qpdf --rotate`, pdftk,
a viewer's "rotate pages") became a portrait deck of -90 degree lines, its lists lost and a block
a picture of reversed words, while an upright slide turned by /Rotate 90 came out upright. Here
one slide - a title, a list with ball bullets, a block, a drawing and a link - is written upright
and stored turned every way, and each converts as the upright one."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from beamer2slides import ir, pdf
from beamer2slides.classify import classify
from beamer2slides.devtools.render_torture import pdf_bytes
from beamer2slides.extract import extract
from beamer2slides.json_types import JsonObject
from beamer2slides.pdf.api import Box, Matrix, transform_box
from beamer2slides.pdf.pure import foxit

from .json_reads import jarr, jnums, jobjs, jstr

WIDTH, HEIGHT = 400, 225     # the slide as shown, pt (16:9)
FONT = b" /Font << /F0 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >>"
BALL = b"q 6 0 0 6 %d %d cm BI /W 2 /H 2 /CS /RGB /BPC 8 /F /AHx ID 3050c03050c03050c03050c0> EI Q "


def words(x: float, y: float, size: int, said: bytes) -> bytes:
    return b"BT /F0 %d Tf %g %g Td (%s) Tj ET " % (size, x, y, said)


# The slide upright (PDF user space of a 400 x 225 page): a title, three items with ball images,
# a block (a title bar and a body, words on both) and a drawing (a node, a curve, an arrow).
SLIDE = b"".join([
    words(20, 195, 18, b"Rotated pages"),
    *(BALL % (24, y + 1) + words(36, y, 11, item)
      for y, item in ((165, b"Read every page as it is shown"), (149, b"Keep each list a list"),
                      (133, b"Visit the project site"))),
    b"0.2 0.3 0.75 rg 20 92 180 16 re f 0.9 0.9 0.97 rg 20 40 180 52 re f ",
    b"1 g " + words(26, 96, 11, b"Key idea") + b"0 g ",
    words(26, 74, 10, b"A box keeps its place,") + words(26, 60, 10, b"whatever the page turn."),
    b"0 0 0 RG 1 w 250 110 60 30 re S 280 125 m 330 180 360 120 380 150 c S ",
    b"0.8 0 0 RG 1.5 w 310 125 m 360 70 l S 0.8 0 0 rg 360 70 m 352 80 l 364 76 l h f ",
])
LINK = (34.0, 130.0, 160.0, 144.0)   # over the third item, upright user space
# PDF user space of the upright slide -> that of the page stored turned for /Rotate r, which shows
# it upright again, and that page's media box
STORED: dict[int, tuple[Matrix, Box]] = {
    0: ((1.0, 0.0, 0.0, 1.0, 0.0, 0.0), (0, 0, WIDTH, HEIGHT)),
    90: ((0.0, 1.0, -1.0, 0.0, HEIGHT, 0.0), (0, 0, HEIGHT, WIDTH)),
    180: ((-1.0, 0.0, 0.0, -1.0, WIDTH, HEIGHT), (0, 0, WIDTH, HEIGHT)),
    270: ((0.0, -1.0, 1.0, 0.0, 0.0, WIDTH), (0, 0, HEIGHT, WIDTH)),
}


def stored(rotate: int) -> bytes:
    """SLIDE stored turned for /Rotate `rotate`: its content under the matrix, its media box's
    sides swapped on a quarter turn, its link's /Rect turned with it."""
    m, media = STORED[rotate % 360]
    x0, y0, x1, y1 = transform_box(LINK, m)
    link = (b"/Annots [<< /Type /Annot /Subtype /Link /Rect [%g %g %g %g] /Border [0 0 0] "
            b"/A << /S /URI /URI (https://example.org) >> >>]" % (x0, y0, x1, y1))
    content = b"q %g %g %g %g %g %g cm\n" % m + SLIDE + b"\nQ"
    return pdf_bytes([content], (), media, FONT, b"/Rotate %d " % rotate + link)


@pytest.fixture(params=["pdfium", pytest.param("pure", marks=pytest.mark.skipif(
    not foxit.available(), reason="no PDFium font cache: python -m beamer2slides.pdf.pure.foxit"))])
def backend(request: pytest.FixtureRequest) -> Iterator[None]:
    """The pure reader answers as PDFium on turned pages too (tests/test_pdf_backend.py)."""
    name = request.param
    assert isinstance(name, str)
    with pdf.use_backend(name):
        yield


def deck_of(tmp_path: Path, rotate: int) -> JsonObject:
    path = tmp_path / f"r{rotate}.pdf"
    path.write_bytes(stored(rotate))
    return ir.deck_json(classify(extract(path, None)))


def elements(deck: JsonObject) -> list[tuple[str, str, list[float]]]:
    """(kind, its words or link, bbox) of each element of the deck's slide."""
    (slide,) = jobjs(deck, "slides")
    out: list[tuple[str, str, list[float]]] = []
    for e in jobjs(slide, "elements"):
        said = " | ".join(jstr(r, "text") for p in jobjs(e, "paragraphs") for r in jobjs(p, "runs")) \
            if e.get("paragraphs") else str(e.get("link") or e.get("shape") or "")
        out.append((jstr(e, "kind"), said, jnums(e, "bbox")))
    return out


def same(a: object, b: object, where: str, found: list[str]) -> None:
    """Every difference of two decks' JSON (numbers 0.5 pt apart or more), at its path."""
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        if isinstance(a, dict) and isinstance(b, dict):
            if a.keys() != b.keys():
                found.append(f"{where}: keys {sorted(a)} != {sorted(b)}")
            for k in a.keys() & b.keys():
                same(a[k], b[k], f"{where}.{k}", found)
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                found.append(f"{where}: {len(a)} items != {len(b)}")
            for k, (x, y) in enumerate(zip(a, b)):
                same(x, y, f"{where}[{k}]", found)
        elif a != b:
            found.append(f"{where}: {a!r} != {b!r}")
    elif abs(a - b) >= 0.5:
        found.append(f"{where}: {a} != {b}")


@pytest.mark.parametrize("rotate", [90, 180, 270, -90])
def test_a_slide_stored_turned_converts_as_the_upright_slide(tmp_path: Path, backend: None, rotate: int) -> None:
    """The same elements, words, bullets, link and boxes (within 0.5 pt) as the upright page:
    before, /Rotate 90 gave a 225 x 400 slide of seven -90 degree text boxes and no list."""
    upright, turned = deck_of(tmp_path, 0), deck_of(tmp_path, rotate)
    found: list[str] = []
    same(upright, turned, "deck", found)
    found.remove(f"deck.source.pdf: {str(tmp_path / 'r0.pdf')!r} != {str(tmp_path / f'r{rotate}.pdf')!r}")
    assert not found, "\n".join(found[:20])
    kinds = [kind for kind, _, _ in elements(upright)]
    assert kinds == ["shape", "shape", "image", "text", "text", "text", "text"]
    (slide,) = jobjs(upright, "slides")
    (items,) = [e for e in jobjs(slide, "elements") if "Visit" in str(e)]
    assert [jstr(p, "bullet", "kind") for p in jobjs(items, "paragraphs")] == ["image"] * 3, "a list of ball bullets"
    assert "https://example.org" in str(items), "the third item keeps its link"


def test_an_upright_slide_turned_by_its_rotate_converts_turned(tmp_path: Path, backend: None) -> None:
    """An upright slide under /Rotate 90 is shown turned a quarter clockwise, and converts so: a
    portrait slide whose title reads downwards along its right edge."""
    path = tmp_path / "turned.pdf"
    path.write_bytes(pdf_bytes([SLIDE], (), (0, 0, WIDTH, HEIGHT), FONT, b"/Rotate 90"))
    deck = ir.deck_json(classify(extract(path, None)))
    (slide,) = jobjs(deck, "slides")
    assert jarr(slide, "size") == [HEIGHT, WIDTH]
    (title,) = [e for e in jobjs(slide, "elements") if "Rotated pages" in str(e)]
    x0, y0, x1, y1 = jnums(title, "bbox")
    assert title.get("rotation") == 90 and x0 > HEIGHT - 40 and y0 == pytest.approx(20, abs=1) and y1 > 130
