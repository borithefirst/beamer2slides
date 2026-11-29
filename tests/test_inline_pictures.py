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

from beamer2slides import ir, ir_types
from beamer2slides.checks import junk_characters
from beamer2slides.classify import classify, classify_page
from beamer2slides.emit_metrics import SLIDE_W, FontMapper
from beamer2slides.emit_model import set_run
from beamer2slides.emit_tables import cell_picture_shifts
from beamer2slides.extract import extract
from beamer2slides.ir import deck_json
from beamer2slides.raw_types import RawDrawing, RawImage, RawPage, RawSpan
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


def stroke(k: int, items: str, bbox: list[float], path: list[tuple[str, list[list[float]]]], width: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": items, "bbox": bbox, "fill": None, "stroke": "#000000",
            "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def rule(k: int, y: float, width: float) -> RawDrawing:
    """A booktabs rule across the c10 table (x 28.35 to 180.39)."""
    return stroke(k, "l", [28.35, y, 180.39, y], [("l", [[28.35, y], [180.39, y]])], width)


# The review's c10: a booktabs table whose Status cells hold `ok \includegraphics[height=1em]{gear}
# done`, the icon a word space after 'ok' and before 'done' (TeX's 3.6 pt each side).
TABLE: list[Word] = [
    ("Task", 34.32, 55.57, 106.66), ("Status", 80.49, 109.47, 106.66), ("Note", 143.75, 165.71, 106.66),
    ("Parser", 34.32, 62.37, 127.27), ("ok", 80.48, 91.26, 127.27), ("done", 109.49, 131.05, 127.27),
    ("first", 143.79, 161.47, 127.27),
    ("Emitter", 34.32, 68.53, 142.24), ("bad", 80.49, 96.99, 142.24), ("late", 115.22, 131.83, 142.24),
    ("second", 143.79, 174.37, 142.24),
    ("Sync", 34.32, 55.88, 157.22), ("so", 80.5, 90.13, 157.22), ("so", 108.34, 117.97, 157.22),
    ("third", 143.8, 165.32, 157.22)]
CELL_ICONS = [[94.95, 116.36, 105.85, 127.27], [100.67, 131.34, 111.58, 142.24], [93.79, 146.31, 104.7, 157.22]]
RULES = [rule(0, 93.59, 0.87), rule(1, 112.94, 0.55), rule(2, 163.66, 0.87)]


def test_an_icon_between_a_cells_words_is_a_hole_under_the_image() -> None:
    # The stand-in's character went into the cell, and the icon was read as an item's ball too:
    # "ok ￼• done". Now the cell's words with a hole from 'ok' to 'done' (both word
    # spaces and the icon), the image over it, as an icon glyph beside its words is (`icon_cell`).
    raw = page(TABLE, [image(k, b) for k, b in enumerate(CELL_ICONS)])
    raw["drawings"] = RULES
    slide = classify_page(raw, BODY)
    [table] = [e for e in slide["elements"] if e["kind"] == "table"]
    status = [[(r["text"], r.get("hole"), r.get("hole_x0")) for r in row[1]] for row in table["cells"][1:]]
    assert status == [[("ok", None, None), (" ", 18.23, 91.26), ("done", None, None)],
                      [("bad", None, None), (" ", 18.23, 96.99), ("late", None, None)],
                      [("so", None, None), (" ", 18.21, 90.13), ("so", None, None)]]
    assert not any(ir.INLINE_PICTURE in r["text"] or "•" in r["text"]
                   for row in table["cells"] for cell in row for r in cell)
    pictures = sorted((e for e in slide["elements"] if e["kind"] == "image"), key=lambda e: e["bbox"][1])
    # the image's own box and id (render may write the author's file), no page object's span
    assert [(p["role"], p["bbox"], p.get("image"), p["spans"]) for p in pictures] == \
        [("icon", b, f"p0i{k}", []) for k, b in enumerate(CELL_ICONS)]
    assert slide["left_in_background"] == []
    # emit moves each picture with its hole, to where Slides sets the cell: about a point here
    shifts = cell_picture_shifts([ir.element_json(e) for e in slide["elements"]], SLIDE_W / W, FontMapper(), W)
    assert sorted(shifts) == [p["id"] for p in pictures] and all(abs(v) < 2 for v in shifts.values())


def test_an_icon_glyph_between_a_cells_words_still_keeps_the_table_a_picture() -> None:
    # (the guard icon_cell keeps for an icon font's glyph: a hole for it between words was never measured)
    words: list[Word] = [("ok", 80.48, 91.26, 127.27), ("�", 94.95, 105.85, 127.27), ("done", 109.49, 131.05, 127.27)]
    raw = page(TABLE[:4] + words + TABLE[6:], [])
    raw["spans"][5]["font"] = "FontAwesome5Free-Solid"
    raw["drawings"] = RULES
    slide = classify_page(raw, BODY)
    assert not any(e["kind"] == "table" for e in slide["elements"])


def test_an_icon_between_a_nodes_words_keeps_the_diagram_a_picture() -> None:
    # The review's c11: `\node[draw]{Press \includegraphics[height=1em]{gear} now}` over a box it
    # points to. A label has no hole: its words set together ran under the picture the diagram
    # held over the node, and the stand-in's character went into the label ("Press ￼ now").
    # The diagram stays a picture.
    words: list[Word] = [("Press", 55.07, 78.95, 111.4), ("now", 97.16, 115.39, 111.4), ("Next", 49.84, 71.38, 155.0),
                         ("box", 75.01, 91.13, 155.0), ("words", 94.77, 120.59, 155.0)]
    raw = page(words, [image(0, [82.62, 100.5, 93.52, 111.4])])
    raw["drawings"] = [
        stroke(0, "re", [28.55, 96.86, 141.93, 115.04], [("re", [[28.55, 96.86], [141.93, 115.04]])], 0.4),
        stroke(1, "re", [28.55, 143.78, 141.93, 158.63], [("re", [[28.55, 143.78], [141.93, 158.63]])], 0.4),
        stroke(2, "l", [85.24, 115.24, 85.24, 143.13], [("l", [[85.24, 115.24], [85.24, 143.13]])], 0.4),
        stroke(3, "cc", [83.64, 141.93, 86.83, 143.43],
               [("c", [[86.83, 141.93], [86.24, 142.03], [85.34, 143.13], [85.24, 143.43]]),
                ("c", [[85.24, 143.43], [85.14, 143.13], [84.24, 142.03], [83.64, 141.93]])], 0.32)]
    slide = classify_page(raw, BODY)
    assert not any(e["kind"] == "diagram" for e in slide["elements"])
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["figure"]
    assert all(ir.INLINE_PICTURE not in t for t in paragraphs(slide))


def test_no_run_emit_writes_holds_an_inline_pictures_stand_in() -> None:
    # (a guard for every producer: its element is the picture of its region, `DeckPlan.contain`,
    # and checks' junk_text reports the character)
    run = ir_types.run({"text": "ok ￼ done", "font": "CMSS10", "family": "sans", "size": BODY, "bold": False,
                        "italic": False, "smallcaps": False, "color": "#000000", "link": None, "script": None,
                        "underline": False, "highlight": None}, ir_types.At(where="test", path=""))
    with pytest.raises(ValueError, match="stand-in"):
        set_run(run)
    assert junk_characters("ok ￼ done") == ["￼"]
