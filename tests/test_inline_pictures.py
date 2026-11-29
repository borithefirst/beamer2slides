"""An `\\includegraphics` TeX sets between two words of a sentence ("press the [icon] button in
the toolbar") is a hole of its line, the picture placed over it (`join_inline_pictures`): left in
the background while Slides set the words at its own widths, the icon ended up over 'button'
(an em space stood in for it), and an icon 1.4 em tall cut its sentence into two boxes.

The pages are the geometry of the review's reproducers (pdflatex, beamer's default theme,
CMSS10 at 10.91 pt on a 362.83 x 272.13 pt page), trimmed to the lines that matter; the last
test makes a PDF of its own to see the background lose the icon under its hole's picture."""

import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from beamer2slides import ir
from beamer2slides.classify import classify, classify_page
from beamer2slides.extract import extract
from beamer2slides.ir import deck_json
from beamer2slides.raw_types import RawImage, RawPage, RawSpan
from beamer2slides.render import render_backgrounds

from .json_reads import jobjs, jstr
from .test_hidden_text import pdf_page

W, H = 362.83, 272.13
BODY = 10.91
Word = tuple[str, float, float, float]
"""(text, x0, x1, baseline) in CMSS10 at BODY."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": "CMSS10", "size": BODY, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 8.53, x1, base + 2.38], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, x0, x1, base) in enumerate(words)]


def image(k: int, bbox: list[float]) -> RawImage:
    return {"id": f"p0i{k}", "bbox": bbox, "px": [400.0, 400.0]}


def page(words: list[Word], images: list[RawImage]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": images, "drawings": [],
            "links": [], "frame_label": None}


def paragraphs(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def holes(slide: ir.Slide) -> list[ir.ImageElement]:
    return [e for e in slide["elements"] if e["kind"] == "image" and e["role"] == "math"]


PRESS = [("To", 28.35, 40.31, 118.86), ("begin,", 43.95, 71.43, 118.86), ("press", 75.06, 97.3, 118.86),
         ("the", 100.95, 115.36, 118.86), ("button", 133.62, 163.84, 118.86), ("in", 167.47, 175.69, 118.86),
         ("the", 179.34, 193.75, 118.86), ("toolbar.", 197.38, 232.43, 118.86)]
ICON = [119.07, 107.95, 129.98, 118.86]  # height=1em, on the baseline, a word space each side


def test_an_icon_between_words_is_a_hole_whose_picture_is_the_image() -> None:
    slide = classify_page(page(PRESS, [image(0, ICON)]), BODY)
    assert paragraphs(slide) == ["To begin, press the \xa0button in the toolbar."]
    [hole] = holes(slide)
    text = next(e for e in slide["elements"] if e["kind"] == "text")
    # the image's own box and id (render may write the author's file), grouped with its words
    assert (hole["bbox"], hole.get("image"), hole.get("anchor"), hole["spans"]) == (ICON, "p0i0", text["id"], [])
    assert len([e for e in slide["elements"] if e["kind"] == "image"]) == 1  # (no icon picture besides)
    run = next(r for p in text["paragraphs"] for r in p["runs"] if r.get("hole"))
    assert run.get("hole_x0") == ICON[0]
    assert all(not sid.startswith("p0i") for sid in text["spans"])  # (the stand-in is no page object)
    assert slide["left_in_background"] == []


def test_an_icon_whose_gap_split_its_line_joins_the_two_halves() -> None:
    # "Click the [1 em] button ..." over "Click the [1.4 em] button ...": the taller icon's gap,
    # 22.6 pt from 'the' to 'button', is past build_lines' 2 em, and the line came apart in two
    # boxes; the icon above it at the same x is no column of bullets (words stand before it)
    words: list[Word] = []
    for base in (106.72, 137.06):
        shift = 0.0 if base < 120 else 4.36
        words += [("Click", 28.35, 50.67, base), ("the", 54.3, 68.71, base), ("button", 86.95 + shift, 117.17 + shift, base),
                  ("to", 120.8 + shift, 130.19 + shift, base), ("open", 133.84 + shift, 155.69 + shift, base),
                  ("the", 159.33 + shift, 173.74 + shift, base), ("menu.", 177.38 + shift, 205.16 + shift, base)]
    slide = classify_page(page(words, [image(0, [72.41, 95.81, 83.31, 106.72]), image(1, [72.41, 121.79, 87.68, 137.06])]),
                          BODY)
    assert paragraphs(slide) == ["Click the \xa0button to open the menu."] * 2
    assert sorted(h.get("image") or "" for h in holes(slide)) == ["p0i0", "p0i1"]


def test_an_icon_opening_an_item_is_no_hole() -> None:
    # \item[\includegraphics...] or an icon set before the words: nothing stands before it
    words: list[Word] = [("Click", 44.0, 66.3, 118.86), ("to", 69.9, 79.3, 118.86), ("open", 83.0, 104.8, 118.86)]
    slide = classify_page(page(words, [image(0, [28.35, 107.95, 39.26, 118.86])]), BODY)
    assert holes(slide) == []
    assert paragraphs(slide) == ["Click to open"]


def test_a_picture_in_a_column_of_its_own_is_no_hole() -> None:
    # words left and right of it a column gap (2.7 em) away, not a word space
    words: list[Word] = [("Left", 28.35, 48.0, 118.86), ("column", 52.0, 90.0, 118.86),
                         ("Right", 150.0, 175.0, 118.86), ("column", 179.0, 217.0, 118.86)]
    slide = classify_page(page(words, [image(0, [119.07, 107.95, 129.98, 118.86])]), BODY)
    assert holes(slide) == []


def test_an_image_with_words_on_it_is_no_hole() -> None:
    # a numbered ball or a photo under text: the words printed on it are its own
    words = PRESS[:4] + [("1", 122.0, 127.0, 118.86)] + PRESS[4:]
    slide = classify_page(page(words, [image(0, ICON)]), BODY)
    assert holes(slide) == []


@pytest.mark.parametrize("bullets", [1, 2])
def test_two_columns_ending_and_starting_at_an_icon_bullet_stay_apart(bullets: int) -> None:
    # [onlytextwidth] columns: the left one's first line ends a word space before the right
    # one's ball bullet, which stands a word space before its words. Below it the right column's
    # next item (its own ball under this one, no word before it) or the item's wrapped line
    # (starting where this one's words do): a column's edge, not a gap in one line
    base, below = 118.86, 134.0
    words: list[Word] = [("Left", 28.35, 50.0, base), ("column", 53.6, 90.0, base), ("words", 93.6, 122.0, base),
                         ("ending", 125.6, 159.0, base), ("here,", 162.6, 175.0, base),
                         ("Right", 194.0, 220.0, base), ("column", 223.6, 260.0, base), ("item", 263.6, 283.0, base),
                         ("More", 28.35, 52.0, below), ("words", 55.6, 84.0, below), ("on", 87.6, 99.0, below),
                         ("the", 102.6, 117.0, below), ("left", 120.6, 137.0, below),
                         ("Next", 194.0, 216.0, below), ("item", 219.6, 239.0, below)]
    balls = [image(k, [178.6, b - 10.91, 189.5, b]) for k, b in enumerate([base, below][:bullets])]
    slide = classify_page(page(words, balls), BODY)
    assert holes(slide) == []
    assert not any("here, Right" in t or "here,\xa0Right" in t for t in paragraphs(slide))
    assert paragraphs(slide)[0] == "Left column words ending here, More words on the left"


def test_the_background_loses_the_icon_under_its_hole(tmp_path: Path) -> None:
    # Helvetica 12 on a 400 x 200 page: "Click the" ends at x 86.0, a red 12 pt icon 3.5 pt
    # later, "button to open the menu." 3.5 pt after it
    red = zlib.compress(bytes((255, 0, 0)) * 4)
    icon = b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceRGB /BitsPerComponent 8 " \
           b"/Filter /FlateDecode /Length %d >>\nstream\n" % len(red) + red + b"\nendstream"
    content = b"BT /F1 12 Tf 40 100 Td (Click the) Tj ET\nq 12 0 0 12 89.5 100 cm /Im1 Do Q\n" \
              b"BT /F1 12 Tf 105 100 Td (button to open the menu.) Tj ET\n"
    pdf = tmp_path / "inline.pdf"
    pdf.write_bytes(pdf_page(content, {"Im1": icon}, 400, 200))
    raw = extract(pdf, None)
    deck = deck_json(classify(raw))
    render_backgrounds(pdf, raw, deck, tmp_path, frozenset())
    [slide] = jobjs(deck, "slides")
    [hole] = [e for e in jobjs(slide, "elements") if e["kind"] == "image"]
    assert hole.get("role") == "math" and hole.get("anchor")
    assert (tmp_path / jstr(hole, "file")).exists()
    bg = np.asarray(Image.open(tmp_path / jstr(slide, "background")).convert("RGB")).astype(int)
    reds = (bg[..., 0] > 200) & (bg[..., 1] < 80) & (bg[..., 2] < 80)
    assert not reds.any()  # (the icon is the hole's picture, not the background's)
