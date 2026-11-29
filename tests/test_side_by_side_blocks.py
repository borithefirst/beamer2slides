"""Two beamer blocks side by side in columns (Madrid with whale, `\\begin{columns}` holding a
block and an alertblock), on pages with the reproducer's geometry:

- the left block's shadow, a black rectangle under a soft mask, reaches 4.7 pt under the right
  block's body. Read as a panel the right block's shadow would fall onto, it refused the right
  block its shadow (`blocks`), and render left that block's black rectangle and its title's
  strip in the background under the native panels: a black bar and a red line the moment a
  person moved the panel (an opaque panel under a block still gets no shadow over it);
- two `\\item[\\faTimes]` labels 5.6 pt apart (under 0.8 em, `figures`' clustering gap) are each
  their item's icon picture, and their cluster was one more picture painting both again, which a
  moved icon left behind (`hole_boxes`)."""

import zlib
from pathlib import Path

from beamer2slides import pdf
from beamer2slides.classify import classify, classify_page
from beamer2slides.extract import extract_page
from beamer2slides.ir import Deck, ShapeElement, deck_json
from beamer2slides.raw_types import RawDoc, RawPage, RawSpan
from beamer2slides.render import load_png, render_backgrounds

from .json_reads import jobjs

W, H = 364, 273
Box = tuple[float, float, float, float]
"""x0, top, x1, bottom in page points (y down)."""
LEFT_TITLE, LEFT_SHADOW, LEFT_BODY = (3.27, 103.39, 181.78, 119.01), (7.27, 107.87, 185.78, 168.65), (3.27, 121.5, 181.78, 164.65)
RIGHT_TITLE, RIGHT_SHADOW, RIGHT_BODY = (181.05, 103.39, 359.56, 119.01), (185.05, 107.87, 363.56, 155.1), \
    (181.05, 121.5, 359.56, 151.1)
RIGHT_STRIP = (181.0, 118.0, 360.0, 122.0)
"""The shading between the right block's title and body (whale's red fading into the body)."""


def fill(box: Box, rgb: tuple[float, float, float], masked: bool) -> bytes:
    x0, top, x1, bottom = box
    gs = b"/SM gs " if masked else b""
    return b"q %s%g %g %g rg %g %g %g %g re f Q\n" % (gs, *rgb, x0, H - bottom, x1 - x0, bottom - top)


def words(x: float, baseline: float, s: bytes, rgb: tuple[float, float, float]) -> bytes:
    return b"BT %g %g %g rg /F1 11 Tf %g %g Td (%s) Tj ET\n" % (*rgb, x, H - baseline, s)


def blocks_page(below: bytes) -> bytes:
    """The two blocks drawn in beamer's order: title bar, shadow under its soft mask, body; the
    left block, then the right one, the strip, the words and `below`. The mask shows each shadow
    only right of and below its block (over the title bar a shadow's rectangle shows nothing)."""
    white, black = (1.0, 1.0, 1.0), (0.0, 0.0, 0.0)
    x0, top, x1, bottom = RIGHT_STRIP
    content = b"".join([
        fill(LEFT_TITLE, (0.15, 0.15, 0.53), False), fill(LEFT_SHADOW, black, True), fill(LEFT_BODY, (0.91, 0.91, 0.95), False),
        fill(RIGHT_TITLE, (0.75, 0.0, 0.0), False), fill(RIGHT_SHADOW, black, True), fill(RIGHT_BODY, (0.98, 0.9, 0.9), False),
        b"q %g 0 0 %g %g %g cm /Strip Do Q\n" % (x1 - x0, bottom - top, x0, H - bottom),
        words(7.27, 114.5, b"Advantages", white), words(185.05, 114.5, b"Challenges", white),
        words(20, 132, b"Inherently safe around humans", black), words(20, 148, b"Adapt to uncertain environments", black),
        words(206.87, 132, b"Infinite-dimensional dynamics", black), words(206.87, 148, b"Few sensors", black), below])
    return one_page(content, [(LEFT_BODY, LEFT_SHADOW), (RIGHT_BODY, RIGHT_SHADOW)])


def one_page(content: bytes, shadows: list[tuple[Box, Box]]) -> bytes:
    """A PDF of one page drawing `content`, its soft mask /SM showing each (body, shadow) pair's
    shadow right of and below the body, /Strip a 2 x 2 image (red over the body's colour)."""
    white = (1.0, 1.0, 1.0)
    seen = b"".join(fill(piece, white, False) for body, shadow in shadows
                    for piece in ((body[2], shadow[1], shadow[2], shadow[3]), (shadow[0], body[3], shadow[2], shadow[3])))
    mask = b"<< /Type /XObject /Subtype /Form /BBox [0 0 %d %d] /Group << /S /Transparency /CS /DeviceGray >> " \
           b"/Length %d >>\nstream\n%s\nendstream" % (W, H, len(seen), seen)
    data = zlib.compress(bytes((191, 0, 0, 191, 0, 0, 249, 230, 230, 249, 230, 230)))
    strip = b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 " \
            b"/Filter /FlateDecode /Length %d >>\nstream\n" % len(data) + data + b"\nendstream"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R /Resources << "
               b"/Font << /F1 5 0 R >> /ExtGState << /SM << /SMask << /Type /Mask /S /Luminosity /G 6 0 R >> >> >> "
               b"/XObject << /Strip 7 0 R >> >> >>" % (W, H),
               b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", mask, strip]
    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for k, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % k + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def classified(path: Path, below: bytes) -> tuple[RawDoc, Deck, list[ShapeElement]]:
    """The page read and classified, and its block bodies left to right."""
    path.write_bytes(blocks_page(below))
    doc = pdf.Document(path)
    try:
        p = extract_page(doc[0], "1")
    finally:
        doc.close()
    p["frame_label"] = None
    assert [d["soft_mask"] for d in p["drawings"]].count(True) == 2
    raw: RawDoc = {"version": 1, "source": {"pdf": str(path), "producer": "", "pages": 1, "title": ""}, "pages": [p]}
    deck = classify(raw)
    bodies = sorted((e for e in deck["slides"][0]["elements"] if e["kind"] == "shape" and e.get("title_bar")),
                    key=lambda e: e["bbox"][0])
    return raw, deck, bodies


def test_the_right_of_two_blocks_side_by_side_leaves_no_shadow_or_strip_behind(tmp_path: Path) -> None:
    path = tmp_path / "blocks.pdf"
    raw, deck, bodies = classified(path, b"")
    assert len(bodies) == 2 and all(e.get("shadow") for e in bodies)  # the right one had none
    [png] = render_backgrounds(path, raw, deck_json(deck), tmp_path / "bg", frozenset())
    bg = load_png(png)
    z = bg.shape[1] / W
    # Under and around the right block the background is the page: no black rectangle, no strip.
    x0, top, x1, bottom = RIGHT_TITLE[0], RIGHT_TITLE[1], RIGHT_SHADOW[2] + 1, RIGHT_SHADOW[3] + 1
    area = bg[round(top * z):round(bottom * z), round(x0 * z) + 2:round(x1 * z)].astype(int)
    assert (area.min(axis=2) >= 240).mean() > 0.995, f"{(area.min(axis=2) < 240).sum()} dark pixels"


def test_a_block_over_a_panel_still_casts_no_shadow_onto_it(tmp_path: Path) -> None:
    # (an opaque grey box starting 1.4 pt under the right block's body: its shadow would fall onto it)
    _, _, bodies = classified(tmp_path / "blocks.pdf", fill((186.0, 152.5, 359.56, 200.0), (0.85, 0.85, 0.85), False))
    assert [bool(e.get("shadow")) for e in bodies] == [True, False]


ICON = "FontAwesome5Free-Solid"
SIZE = 10.909


def span(k: int, text: str, font: str, x0: float, x1: float, top: float, baseline: float, color: str) -> RawSpan:
    return {"id": f"p0s{k}", "text": text, "font": font, "size": SIZE, "color": color, "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, top, x1, top + SIZE], "dir": [1.0, 0.0], "smallcaps": False}


def test_two_icon_item_labels_are_one_picture_each_and_no_more() -> None:
    # \item[\faTimes] Infinite-dimensional dynamics / \item[\faTimes] Few sensors, in a column
    items = [span(0, "�", ICON, 193.92, 201.55, 124.64, 134.19, "#ff0000"),
             span(1, "Infinite-dimensional", "CMSS10", 206.87, 295.06, 125.66, 134.19, "#000000"),
             span(2, "dynamics", "CMSS10", 298.69, 340.5, 125.66, 134.19, "#000000"),
             span(3, "�", ICON, 193.92, 201.55, 141.18, 150.73, "#ff0000"),
             span(4, "Few", "CMSS10", 206.87, 225.07, 142.2, 150.73, "#000000"),
             span(5, "sensors", "CMSS10", 228.71, 260.59, 142.2, 150.73, "#000000")]
    raw: RawPage = {"index": 0, "label": "1", "size": [364.19, 273.18], "spans": items, "images": [], "drawings": [],
                    "links": [], "frame_label": None}
    slide = classify_page(raw, SIZE)
    pictures = [(e["role"], e["spans"]) for e in slide["elements"] if e["kind"] == "image"]
    assert sorted(pictures) == [("icon", ["p0s0"]), ("icon", ["p0s3"])]  # and no figure over both


BLOCK_TITLE, BLOCK_SHADOW, BLOCK_BODY = (168.1, 97.91, 329.56, 113.48), (172.1, 102.39, 333.56, 149.48), \
    (168.1, 115.97, 329.56, 145.48)
BALLS = [(327.0, 93.0, 339.0, 105.0), (327.0, 113.0, 339.0, 124.0)]


def test_a_block_keeps_its_shadow_where_balls_beside_it_leave_no_flat_page(tmp_path: Path) -> None:
    """The k_rtl/k1l frame (LuaTeX, babel bidi=default): the Arabic items set in one column, the
    block drawn in the same one, over them; the items' balls stick out right of the block's
    body, over its shadow's right piece. The page around the block is not flat there, so the
    shadow's pieces are not painted out of the background - but the shadow's black rectangle
    went from it with the panels, and the body was refused its native shadow too: the shadow,
    a 4625 px band of the page, was in neither."""
    path = tmp_path / "block.pdf"
    black = (0.0, 0.0, 0.0)
    balls = b"".join(b"q %g 0 0 %g %g %g cm /Strip Do Q\n" % (x1 - x0, y1 - y0, x0, H - y1) for x0, y0, x1, y1 in BALLS)
    content = b"".join([balls, fill(BLOCK_TITLE, (0.15, 0.15, 0.53), False), fill(BLOCK_SHADOW, black, True),
                        fill(BLOCK_BODY, (0.91, 0.91, 0.95), False), words(176, 110, b"Summary", (1.0, 1.0, 1.0)),
                        words(176, 130, b"The model beats the others", black)])
    path.write_bytes(one_page(content, [(BLOCK_BODY, BLOCK_SHADOW)]))
    doc = pdf.Document(path)
    try:
        p = extract_page(doc[0], "1")
    finally:
        doc.close()
    p["frame_label"] = None
    raw: RawDoc = {"version": 1, "source": {"pdf": str(path), "producer": "", "pages": 1, "title": ""}, "pages": [p]}
    deck = deck_json(classify(raw))
    [png] = render_backgrounds(path, raw, deck, tmp_path / "bg", frozenset())
    bodies = [e for e in jobjs(deck, "slides", 0, "elements") if e["kind"] == "shape" and e.get("title_bar")]
    assert len(bodies) == 1 and bodies[0].get("shadow")
    # (and the background keeps no black rectangle under the block)
    bg = load_png(png)
    z = bg.shape[1] / W
    x0, top, x1, bottom = BLOCK_BODY[0], BLOCK_BODY[1], BALLS[0][0] - 1, BLOCK_SHADOW[3] + 1  # (left of the balls)
    area = bg[round(top * z):round(bottom * z), round(x0 * z) + 2:round(x1 * z)].astype(int)
    assert (area.min(axis=2) < 100).sum() == 0
