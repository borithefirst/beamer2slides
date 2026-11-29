"""Raster images as figures, on synthetic pages with the geometry of the hunt's reproducers
(review figures-1, -2, -5): which images become pictures of their own (keeping the author's
file, `bare_image`), which join into one picture, which stay the ground of words, and that a
native table on a photo leaves the photo in the background under it."""

import dataclasses
from pathlib import Path

import numpy as np

from beamer2slides import checks
from beamer2slides.classify import classify_page
from beamer2slides.ir import Slide
from beamer2slides.json_types import as_objects
from beamer2slides.raw_types import RawDrawing, RawImage, RawPage, RawSpan

from .test_hidden_text import image, one_page

W, H = 362.83, 272.13
BODY = 10.95


def word(n: int, text: str, bbox: list[float], size: float) -> RawSpan:
    return {"id": f"p0s{n}", "text": text, "font": "CMSS10", "size": size, "color": "#000000", "alpha": 255,
            "origin": [bbox[0], bbox[3] - 0.25 * size], "bbox": bbox, "dir": [1.0, 0.0], "smallcaps": False}


def line(words: list[str], x0: float, y0: float, size: float, first: int) -> list[RawSpan]:
    """Words of a line from x0, top y0, each 0.5 em a letter and a 0.33 em space apart."""
    out: list[RawSpan] = []
    x = x0
    for k, w in enumerate(words):
        out.append(word(first + k, w, [x, y0, x + 0.5 * size * len(w), y0 + size], size))
        x += 0.5 * size * len(w) + 0.33 * size
    return out


def picture(n: int, bbox: list[float]) -> RawImage:
    return {"id": f"p0i{n}", "bbox": bbox, "px": [400.0, 300.0]}


def raw_page(spans: list[RawSpan], images: list[RawImage], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": images, "drawings": drawings,
            "links": [], "frame_label": None}


TITLE = line(["The", "study", "site"], 8.5, 9.84, 14.35, 0)


def figures(slide: Slide) -> list[tuple[str | None, list[float]]]:
    """The slide's pictures: (the image a picture is the file of, its box)."""
    return [(el.get("image"), el["bbox"]) for el in slide["elements"] if el["kind"] == "image"]


def texts(slide: Slide) -> str:
    return " | ".join("".join(r["text"] for p in el["paragraphs"] for r in p["runs"])
                      for el in slide["elements"] if el["kind"] == "text")


# -- a wide photo is a picture of its own (figures-2) -------------------------------------------

def test_a_photo_wider_than_most_of_the_page_is_a_picture_with_its_file() -> None:
    """wide.tex: `\\includegraphics[width=0.8\\textwidth]` (244.9 pt of 362.8) with a caption under
    it. Wider than 0.6 of the page, it was taken for an image panel (the ground of words set on
    it), which nothing emits: baked into the background, the author's JPEG lost."""
    caption = line(["The", "northern", "slope", "of", "the", "valley,", "looking", "east."], 76.68, 218.25, BODY, 3)
    slide = classify_page(raw_page(TITLE + caption, [picture(0, [58.96, 49.95, 303.88, 213.22])], []), BODY)
    assert figures(slide) == [("p0i0", [58.96, 49.95, 303.88, 213.22])]
    assert "northern slope of the valley" in texts(slide)


def test_a_wide_photo_with_words_on_it_stays_their_ground() -> None:
    """A banner photo with the frame's words set on it (a title page's picture) keeps the panel
    route: the words stay native over it, the photo in the background."""
    on_it = line(["Field", "season", "2026"], 120.0, 110.0, 20.0, 3)
    slide = classify_page(raw_page(TITLE + on_it, [picture(0, [30.0, 60.0, 332.0, 200.0])], []), 20.0)
    assert figures(slide) == []
    assert "Field season 2026" in texts(slide)


def test_a_header_image_across_the_page_stays_theme() -> None:
    """A theme's header picture on the top edge, the whole page wide: decoration, no picture."""
    body = line(["Some", "words", "of", "the", "frame"], 30.0, 120.0, BODY, 3)
    slide = classify_page(raw_page(TITLE + body, [picture(0, [0.0, 0.0, W, 36.0])], []), BODY)
    assert figures(slide) == []


# -- pictures side by side stay apart (figures-5) -----------------------------------------------

def test_a_grid_of_photos_is_one_picture_each() -> None:
    """grid.tex frame 1: four `\\includegraphics[width=0.3\\textwidth]`, two a row (`\\hfill`), the
    rows set by `\\\\` 1.0 pt apart. Clustered 3 pt apart into regions they were two pictures of
    two, and no file was kept."""
    boxes = [[28.35, 66.02, 120.19, 134.9], [242.64, 66.02, 334.48, 134.9],
             [28.35, 135.9, 120.19, 204.78], [242.64, 135.9, 334.48, 204.78]]
    slide = classify_page(raw_page(TITLE, [picture(n, b) for n, b in enumerate(boxes)], []), BODY)
    assert sorted(f for f in figures(slide)) == sorted((f"p0i{n}", b) for n, b in enumerate(boxes))


def test_two_photos_a_word_space_apart_are_two_pictures() -> None:
    """grid.tex frame 2: two photos a word space (3.65 pt) apart, within the 0.8 em a figure's
    pieces join by: one picture of both."""
    boxes = [[57.14, 95.0, 179.59, 176.63], [183.24, 84.79, 305.69, 176.63]]
    slide = classify_page(raw_page(TITLE, [picture(n, b) for n, b in enumerate(boxes)], []), BODY)
    assert sorted(f for f in figures(slide)) == sorted((f"p0i{n}", b) for n, b in enumerate(boxes))


def test_the_tiles_of_one_sliced_image_stay_one_picture() -> None:
    """An image the PDF holds in strips that touch (a big scan sliced, a heatmap's tiles) is one
    picture."""
    boxes = [[60.0, 60.0, 300.0, 120.0], [60.0, 120.0, 300.0, 180.0], [60.0, 180.0, 300.0, 230.0]]
    slide = classify_page(raw_page(TITLE, [picture(n, b) for n, b in enumerate(boxes)], []), BODY)
    assert [b for _, b in figures(slide)] == [[59.0, 59.0, 301.0, 231.0]]


def test_two_photos_an_arrow_joins_are_one_picture() -> None:
    """Photos with an arrow drawn between them (before | after) are one figure: they join through
    the drawing."""
    arrow: RawDrawing = {"id": "p0d0", "type": "s", "items": "l", "bbox": [131.0, 129.8, 169.0, 130.2],
                         "fill": None, "stroke": "#000000", "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                         "soft_mask": False, "corners": {}, "path": [("l", [[131.0, 130.0], [169.0, 130.0]])]}
    boxes = [[30.0, 90.0, 129.0, 170.0], [171.0, 90.0, 270.0, 170.0]]
    slide = classify_page(raw_page(TITLE, [picture(n, b) for n, b in enumerate(boxes)], [arrow]), BODY)
    assert len(figures(slide)) == 1


# -- a native table on a photo (figures-1) ------------------------------------------------------

PHOTO = (20, 40, 120)


def table_on_a_photo(tmp_path: Path) -> checks.Rendered:
    """bgtab.tex's case: a |l|r| table of white words and rules on a photo covering 45% of the
    page (not its ground: that is 95%)."""
    def words(x: float, y: float, s: bytes) -> bytes:
        return b"BT /F1 11 Tf %g %g Td (%s) Tj ET\n" % (x, y, s)
    content = b"q 240 0 0 150 40 30 cm /Im0 Do Q\n1 1 1 RG 1 1 1 rg 0.4 w\n"
    content += b"".join(b"120 %d m 260 %d l S\n" % (y, y) for y in (140, 120, 100, 80))
    content += b"".join(b"%d 80 m %d 140 l S\n" % (x, x) for x in (120, 190, 260))
    for i, (a, b) in enumerate([(b"Model", b"Accuracy"), (b"Baseline", b"71.2"), (b"Ours", b"84.5")]):
        content += words(124, 125 - 20 * i, a) + words(194, 125 - 20 * i, b)
    content += b"0 0 0 rg " + words(60, 10, b"Our model wins on every split.")
    path = tmp_path / "table.pdf"
    path.write_bytes(one_page(content, {"Im0": image(PHOTO)}, 400, 200))
    return checks.convert_locally(path)


def test_a_table_on_a_photo_leaves_the_photo_under_it(tmp_path: Path) -> None:
    """The table's box was cut out of every image it overlapped but a page-sized one: the photo
    under it came out white in the background, and the table's white words on it invisible."""
    rendered = table_on_a_photo(tmp_path)
    [table] = [el for s in checks.deck_slides(rendered.deck) for el in as_objects(s["elements"], "elements")
               if el["kind"] == "table"]
    bg = rendered.backgrounds[0]
    k = bg.shape[1] / 400
    x0, y0, x1, y1 = (int(round(v * k)) for v in checks.json_box(table["bbox"], "table") or (0, 0, 0, 0))
    under = bg[y0:y1, x0:x1].reshape(-1, 3).astype(int)
    photo = (np.abs(under - np.array(PHOTO)).max(axis=1) <= 8).mean()
    assert photo > 0.9, photo
    assert [f for f in checks.run_checks(rendered) if f["check"] == "lost_ink"] == []


def test_lost_ink_sees_a_photo_cut_out_under_a_table(tmp_path: Path) -> None:
    """The check sees the defect: a background with the table's box painted white is a finding
    (`carried` counts a table's whole box, which hid it)."""
    rendered = table_on_a_photo(tmp_path)
    slide = checks.deck_slides(rendered.deck)[0]
    [table] = [el for el in as_objects(slide["elements"], "elements") if el["kind"] == "table"]
    bg = rendered.backgrounds[0].copy()
    k = bg.shape[1] / 400
    x0, y0, x1, y1 = (int(round(v * k)) for v in checks.json_box(table["bbox"], "table") or (0, 0, 0, 0))
    bg[y0:y1, x0:x1] = 255
    cut = dataclasses.replace(rendered, backgrounds={0: bg})
    found = checks.lost_ink(cut, slide)
    assert any(f["element"] == table["id"] for f in found), found
