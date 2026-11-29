"""A PDF whose pages differ in size, fitted into the deck's page (`page_fit`).

A 16:9 talk with a 4:3 backup slide (`\\includepdf[pages=2,fitpaper]`, hunt geometry-2) was
emitted at the first page's one scale: the 362.8 x 272.1 pt page became 576 x 432 on a 720 x 405
deck, its footline 25 pt below the page and the right 144 pt empty, its background a page fill
stretched 1.25x wide. A page turned by /Rotate (code review 13: 01_basic with /Rotate 90 on one
page, a pdflscape frame) is a page of another size too since 299a13a turns it as shown: its
picture planned at y 465..628 on a 540 pt slide. Each such page is now fitted into the deck's page
whole and centred, its words, pictures and background alike; a deck of one size is untouched.
"""

import typing
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from beamer2slides import emit, ir, page_fit
from beamer2slides.classify import classify
from beamer2slides.extract import extract, select_overlays
from beamer2slides.google_types import slides_json
from beamer2slides.ir import deck_json
from beamer2slides.json_types import JsonObject
from beamer2slides.render import render_backgrounds

from .json_reads import jnum, jnums, jobj, jobjs, jstr

WIDE = (453.54, 255.12)    # beamer's aspectratio=169
OLD = (362.83, 272.13)     # beamer's 4:3

Page = tuple[tuple[float, float], int, bytes]
"""(MediaBox width and height, /Rotate, content)."""


def words(x: float, baseline: float, height: float, size: float, s: bytes) -> bytes:
    return b"BT 0 0 0 rg /F1 %g Tf %g %g Td (%s) Tj ET\n" % (size, x, height - baseline, s)


def picture(box: tuple[float, float, float, float], height: float) -> bytes:
    x0, top, x1, bottom = box
    return b"q %g 0 0 %g %g %g cm /Im Do Q\n" % (x1 - x0, bottom - top, x0, height - bottom)


def wide_page(n: int) -> Page:
    w, h = WIDE
    return (WIDE, 0, words(20, 30, h, 14, b"Main talk %d" % n) + words(30, 110, h, 11, b"A wide slide of the talk")
            + words(400, 250, h, 6, b"%d / 3" % n))


def old_page() -> Page:
    """The backup slide: a photo to 7 pt above its bottom edge, on its right half (taken at the 16:9
    page's scale it reached 421 pt of a 405 pt slide), words to its foot."""
    w, h = OLD
    return (OLD, 0, words(20, 30, h, 14, b"Backup slide") + words(30, 110, h, 11, b"Measured last year")
            + picture((200.0, 160.0, 340.0, 265.0), h) + words(280, 266, h, 6, b"Last year's talk"))


def turned_page() -> Page:
    """A 16:9 page shown turned (/Rotate 90): 255.12 x 453.54 as a viewer shows it."""
    w, h = WIDE
    return (WIDE, 90, words(20, 30, h, 14, b"Turned page") + words(30, 110, h, 11, b"Seen in portrait")
            + picture((300.0, 60.0, 440.0, 200.0), h))


def pdf_of(pages: list[Page]) -> bytes:
    """A PDF of `pages`, each with Helvetica as /F1 and a 2 x 2 photo as /Im."""
    data = zlib.compress(bytes((200, 40, 40, 40, 160, 40, 40, 40, 200, 220, 200, 60)))
    image = b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 " \
            b"/Filter /FlateDecode /Length %d >>\nstream\n" % len(data) + data + b"\nendstream"
    first = 5  # (catalog, pages, font, image, then each page and its contents)
    kids = b" ".join(b"%d 0 R" % (first + 2 * i) for i in range(len(pages)))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, len(pages)),
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", image]
    for i, ((w, h), turn, content) in enumerate(pages):
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %g %g] /Rotate %d /Contents %d 0 R /Resources << "
                       b"/Font << /F1 3 0 R >> /XObject << /Im 4 0 R >> >> >>" % (w, h, turn, first + 2 * i + 1))
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    out = bytearray(b"%PDF-1.7\n")
    offsets: list[int] = []
    for k, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % k + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def rendered(tmp: Path, pages: list[Page]) -> JsonObject:
    """The PDF extracted, classified and rendered into `tmp`, as convert makes deck.json."""
    path = tmp / "mixed.pdf"
    path.write_bytes(pdf_of(pages))
    raw = select_overlays(extract(path, None), "all")
    deck = deck_json(classify(raw))
    render_backgrounds(path, raw, deck, tmp, frozenset())
    return deck


def planned_boxes(off: emit.OfflinePlan, page: int) -> list[tuple[str, list[float]]]:
    """Every box emit writes for a slide, in slide pt: its .pptx pictures and text shells, and each
    shape, line or picture its requests create (unturned)."""
    plan = off["plan"]
    slide = next(s for s in plan.slides() if s["page"] == page)
    out: list[tuple[str, list[float]]] = [(jstr(e, "id"), box) for e, box in plan.pictures(slide)]
    out += [("shell", list(shell.box)) for shell in plan.shells(slide)]
    for sid, n, parts, _ in off["slides"]:
        if n != page:
            continue
        for _, requests in parts:
            for request in requests:
                r = slides_json(request)
                for kind in ("createShape", "createImage", "createLine"):
                    made = r.get(kind)
                    if made is None:
                        continue
                    props = jobj(made, "elementProperties")
                    t, size = jobj(props, "transform"), jobj(props, "size")
                    if jnum(t, "shearX") if "shearX" in t else 0.0:
                        continue
                    sx, sy = (jnum(t, "scaleX") if "scaleX" in t else 1.0), (jnum(t, "scaleY") if "scaleY" in t else 1.0)
                    x, y = jnum(t, "translateX") / 12700, jnum(t, "translateY") / 12700
                    w = jnum(jobj(size, "width"), "magnitude") / 12700 * abs(sx)
                    h = jnum(jobj(size, "height"), "magnitude") / 12700 * abs(sy)
                    out.append((f"{sid} {jstr(made, 'objectId')}", [min(x, x + w * (sx < 0)), y, x + w, y + h]))
    return out


def off_page(off: emit.OfflinePlan, page: int, deck_w: float, deck_h: float) -> list[tuple[str, list[float]]]:
    return [(name, [round(v, 1) for v in b]) for name, b in planned_boxes(off, page)
            if b[0] < -1 or b[1] < -1 or b[2] > deck_w + 1 or b[3] > deck_h + 1]


def test_a_backup_page_of_another_size_is_fitted_into_the_deck(tmp_path: Path) -> None:
    deck = rendered(tmp_path, [wide_page(1), old_page(), wide_page(3)])
    off = emit.plan_offline(deck)
    plan = off["plan"]
    deck_w, deck_h = WIDE[0] * plan.scale, WIDE[1] * plan.scale
    assert (round(deck_w), round(deck_h)) == (720, 405)
    for page in (0, 1, 2):
        assert off_page(off, page, deck_w, deck_h) == [], page
    slide = plan.slides()[1]
    fit = page_fit.slide_fit(slide)
    assert fit is not None and abs(fit.scale - WIDE[1] / OLD[1]) < 1e-9
    assert abs(fit.x - (WIDE[0] - fit.scale * OLD[0]) / 2) < 1e-9 and fit.y == 0  # (centred across)
    assert [round(v, 2) for v in jnums(slide, "size")] == [round(v, 2) for v in WIDE]
    # each picture keeps its aspect and its place on the page's own frame (the photo at x 200 pt)
    own = {jstr(e, "id"): jnums(e, "bbox") for e in jobjs(jobjs(deck, "slides")[1], "elements")}
    for e, box in plan.pictures(slide):
        x0, y0, x1, y1 = own[jstr(e, "id")]
        assert abs((box[2] - box[0]) / (box[3] - box[1]) - (x1 - x0) / (y1 - y0)) < 1e-6
        assert abs(box[0] - (fit.x + fit.scale * x0) * plan.scale) < 1e-6
    photo = min(box[0] for _, box in plan.pictures(slide))
    assert abs(photo - (fit.x + fit.scale * 200) * plan.scale) < 3
    # what it holds reaches as far right as the page's (the photo to x 340 of 363)
    right = max(b[2] for _, b in planned_boxes(off, 1))
    assert right > (fit.x + fit.scale * 330) * plan.scale
    # and its background is the page letterboxed onto the deck's page, not stretched
    background = jstr(slide, "background")
    assert background.endswith("-fit.png")
    img = np.asarray(Image.open(tmp_path / background).convert("RGB"))
    assert abs(img.shape[1] / img.shape[0] - WIDE[0] / WIDE[1]) < 0.01
    assert tuple(img[img.shape[0] // 2, 2]) == (255, 255, 255)  # (the page's white ground in the bar)
    # the other slides are what they were
    assert all("fit" not in s for s in (plan.slides()[0], plan.slides()[2]))


def test_a_deck_opening_on_a_page_of_another_size_takes_its_slides_size(tmp_path: Path) -> None:
    """The size most pages have is the deck's: a 4:3 page first put every 16:9 page at 900 x 506
    on a 720 x 540 deck."""
    deck = rendered(tmp_path, [old_page(), wide_page(2), wide_page(3)])
    off = emit.plan_offline(deck)
    plan = off["plan"]
    deck_w, deck_h = WIDE[0] * plan.scale, WIDE[1] * plan.scale
    assert (round(deck_w), round(deck_h)) == (720, 405)
    assert [n for n in (0, 1, 2) if off_page(off, n, deck_w, deck_h)] == []
    assert page_fit.slide_fit(plan.slides()[0]) is not None


def test_a_page_turned_by_rotate_is_fitted_into_the_deck(tmp_path: Path) -> None:
    """A /Rotate 90 page among 16:9 ones is a portrait page: centred, nothing past the slide."""
    deck = rendered(tmp_path, [wide_page(1), turned_page(), wide_page(3)])
    off = emit.plan_offline(deck)
    plan = off["plan"]
    deck_w, deck_h = WIDE[0] * plan.scale, WIDE[1] * plan.scale
    assert off_page(off, 1, deck_w, deck_h) == []
    fit = page_fit.slide_fit(plan.slides()[1])
    assert fit is not None and abs(fit.scale - WIDE[1] / WIDE[0]) < 1e-3 and fit.x > 100
    boxes = [b for _, b in planned_boxes(off, 1)]
    left, right = fit.x * plan.scale, (fit.x + fit.scale * WIDE[1]) * plan.scale
    assert all(left - 3 <= b[0] and b[2] <= right + 3 for b in boxes), boxes


def test_a_deck_of_one_size_is_left_as_it_is() -> None:
    slides: list[JsonObject] = [{"page": n, "size": [453.54, 255.12], "elements": []} for n in range(3)]
    slides.append({"page": 3, "size": [453.6, 255.1], "elements": []})  # (within SAME_PAGE)
    deck: JsonObject = {"slides": [*slides]}
    assert page_fit.fitted_deck(deck) is deck


def test_a_fitted_slide_is_fitted_once_and_cropped_where_its_box_is_on_the_pdf_page() -> None:
    text: JsonObject = {"id": "p1t0", "kind": "text", "role": "body", "bbox": [30.0, 100.0, 130.0, 112.0], "spans": [],
                        "paragraphs": [{"align": "left", "level": 0, "bullet": None, "size": 11.0, "text_x0": 30.0,
                                        "lines": [{"baseline": 110.0, "x0": 30.0, "x1": 130.0}], "runs": []}]}
    deck: JsonObject = {"slides": [{"page": 0, "size": list(WIDE), "elements": []},
                                   {"page": 1, "size": list(OLD), "elements": [text], "background": "backgrounds/bg-002.png",
                                    "fitted_background": "backgrounds/bg-002-fit.png"},
                                   {"page": 2, "size": list(WIDE), "elements": []}]}
    once = page_fit.fitted_deck(deck)
    assert page_fit.fitted_deck(once) is once
    slide = jobjs(once, "slides")[1]
    assert jstr(slide, "background") == "backgrounds/bg-002-fit.png" and "fitted_background" not in slide
    el = jobjs(slide, "elements")[0]
    k = WIDE[1] / OLD[1]
    x = (WIDE[0] - k * OLD[0]) / 2
    para = jobjs(el, "paragraphs")[0]
    assert abs(jnum(para, "size") - 11 * k) < 1e-9 and abs(jnum(para, "text_x0") - (x + 30 * k)) < 1e-9
    assert abs(jnum(jobjs(para, "lines")[0], "baseline") - 110 * k) < 1e-9
    back = page_fit.pdf_box(slide, jnums(el, "bbox"))
    assert [round(v, 6) for v in back] == [30.0, 100.0, 130.0, 112.0]


def _typeddicts() -> dict[type, str]:
    """ir's TypedDicts -> the `page_fit.SCHEMAS` entry that moves them."""
    return {ir.Line: "Line", ir.Run: "Run", ir.Label: "Label", ir.GlyphBullet: "Bullet", ir.NumberBullet: "Bullet",
            ir.ImageBullet: "Bullet", ir.ShapeBullet: "Bullet", ir.Paragraph: "Paragraph", ir.Part: "Part",
            ir.TextElement: "Text", ir.ThemeText: "ThemeText", ir.Mark: "Mark", ir.Number: "Number",
            ir.ImageElement: "Image", ir.RenderedImage: "Image", ir.Outline: "Outline", ir.Shadow: "Shadow",
            ir.ShapeElement: "Shape", ir.RenderedShape: "Shape", ir.Column: "Column", ir.Rule: "Rule",
            ir.Border: "Border", ir.TableElement: "Table", ir.CardBox: "CardBox", ir.Node: "Node",
            ir.DiagramLine: "DiagramLine", ir.DiagramElement: "Diagram", ir.Panel: "Panel",
            ir.LeftInBackground: "LeftInBackground", ir.Slide: "Slide", ir.RenderedSlide: "Slide"}


def test_every_key_of_the_ir_says_what_it_is_to_the_page() -> None:
    """A key `page_fit` does not know would keep a fitted page's own coordinates: every key of
    every TypedDict a slide holds has its role, and no role names a key the IR has not."""
    named: dict[str, set[str]] = {}
    for cls, schema in _typeddicts().items():
        keys = set(typing.get_type_hints(cls))
        missing = keys - set(page_fit.SCHEMAS[schema])
        assert not missing, (cls.__name__, missing)
        named.setdefault(schema, set()).update(keys)
    for schema, roles in page_fit.SCHEMAS.items():
        if schema != "Element":
            assert set(roles) <= named[schema], (schema, set(roles) - named[schema])
        for role in roles.values():
            bare = role.strip("[]")
            assert bare in page_fit.LEAVES or bare in page_fit.SCHEMAS, (schema, role)
