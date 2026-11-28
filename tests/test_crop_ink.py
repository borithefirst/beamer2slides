"""A picture's crop reaches the ink of every glyph the background loses to it (render.reach_held_ink).

Glyph boxes run from origin to advance: a slanted (italic) glyph's ink reaches left of its
origin. real_beamer-monodromy s11: the `q` beside a tikz-cd arrow had its centre inside the
figure's box, so it left the background, while the crop of the box cut its left side off."""

from pathlib import Path

import numpy as np
from PIL import Image

from beamer2slides import pdf
from beamer2slides.arrays import Mask
from beamer2slides.json_types import JsonObject
from beamer2slides.render import render_backgrounds

from .test_hidden_text import one_page
from .test_pictures_hunt import num_list, raw_of

ZOOM = 4.0
ARROW = b"0 0 0 RG 1 w 110 60 m 110 130 l S 110 60 m 170 60 l S\n"


def slanted_h(x: float) -> bytes:
    """An H at 20 pt slanted left at the top (its ink reaches ~6.7 pt left of its origin)."""
    return b"BT /F1 20 Tf 1 0 -0.6 1 %.2f 100 Tm (H) Tj ET\n" % x


def dark(path: Path) -> Mask:
    doc = pdf.Document(path)
    try:
        img = doc[0].render(ZOOM, None, False)
    finally:
        doc.close()
    return img.max(axis=2) < 128


def ink_left(path: Path) -> float:
    xs = np.nonzero(dark(path).any(axis=0))[0]
    return float(xs.min()) / ZOOM


def crop_after_render(tmp_path: Path, x: float, owned: bool) -> tuple[list[float], float, Mask]:
    """The figure's box after render, the H's ink left edge, and the dark pixels the background
    keeps left of the box the figure was given."""
    alone = tmp_path / "h.pdf"
    alone.write_bytes(one_page(slanted_h(x)))
    path = tmp_path / "figure.pdf"
    path.write_bytes(one_page(ARROW + slanted_h(x)))
    raw = raw_of(path)
    page = raw["pages"][0]
    (label,) = page["spans"]
    given = [100.0, 30.0, 175.0, 145.0]
    bx = label["bbox"]
    assert given[0] < (bx[0] + bx[2]) / 2 and ink_left(alone) < given[0] - 1  # the case: ink past the box's edge
    if owned:
        given[0] = min(given[0], bx[0])
        assert ink_left(alone) < given[0] - 1
    figure: JsonObject = {"id": "f0", "kind": "image", "role": "figure", "bbox": list(given),
                          "spans": [label["id"]] if owned else []}
    deck: JsonObject = {"slides": [{"page": 0, "size": [400, 200], "elements": [figure], "on_layout": []}]}
    [png] = render_backgrounds(path, raw, deck, tmp_path / "out", frozenset())
    bg = np.array(dark_png(png))
    left = bg[:, : int(given[0] * bg.shape[1] / 400)]
    return num_list(figure["bbox"]), ink_left(alone), left


def dark_png(png: Path) -> Mask:
    return np.array(Image.open(png).convert("L")) < 128


def test_a_label_the_figure_owns_is_cropped_whole(tmp_path: Path) -> None:
    box, ink, _ = crop_after_render(tmp_path, 104.0, True)
    assert box[0] <= ink - 0.5


def test_a_glyph_whose_centre_the_box_holds_is_cropped_whole(tmp_path: Path) -> None:
    """Not the figure's own label: its centre in the box takes it from the background all the same."""
    box, ink, left = crop_after_render(tmp_path, 92.0, False)
    assert box[0] <= ink - 0.5
    assert not left.any()  # (it left the background: the crop alone shows it)


def test_a_glyph_another_hole_owns_is_not_reached(tmp_path: Path) -> None:
    """talk2 s7: CMSY's √ of the item below hangs its font box an em over its origin, into the
    box of the hole above it. That hole's crop leaves the sign out (`others_glyphs`: the hole
    below owns it), yet its box was grown 16 pt down to the sign's ink and the crop showed that
    radical's overbar under the formula. Here a 40 pt underscore, its box's centre inside the
    first hole's box and its ink 20 pt below it, plays the sign."""
    path = tmp_path / "holes.pdf"
    path.write_bytes(one_page(b"BT /F1 20 Tf 20 150 Td (AB) Tj ET\nBT /F1 40 Tf 60 125 Td (_) Tj ET\n"))
    raw = raw_of(path)
    upper, lower = raw["pages"][0]["spans"]
    given = [15.0, 30.0, 90.0, 62.0]
    x0, y0, x1, y1 = lower["bbox"]
    assert given[1] < (y0 + y1) / 2 < given[3]  # the case: the box holds the sign's centre
    holes: list[JsonObject] = [
        {"id": "p0h0", "kind": "image", "role": "math", "bbox": list(given), "spans": [upper["id"]], "anchor": "p0t0"},
        {"id": "p0h1", "kind": "image", "role": "math", "bbox": [x0 - 1, y0 - 1, x1 + 1, y1 + 1], "spans": [lower["id"]],
         "anchor": "p0t0"}]
    deck: JsonObject = {"slides": [{"page": 0, "size": [400, 200], "elements": list(holes), "on_layout": []}]}
    render_backgrounds(path, raw, deck, tmp_path / "out", frozenset())
    assert num_list(holes[0]["bbox"])[3] <= given[3] + 1  # was grown past 80, to the underscore's ink
