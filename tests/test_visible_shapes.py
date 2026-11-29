"""Which panels render keeps native (`render.keep_visible_shapes`): a shape is judged where it
shows, away from text, pictures and the shapes kept over it. Pages written by hand with the
geometry extract read from pdflatex PDFs (talks2 hunt r_tcb; 04_theme_blocks' Madrid block)."""

from beamer2slides import pdf
from beamer2slides.json_types import Json, JsonObject
from beamer2slides.raw_types import RawImage, RawPage, RawSpan
from beamer2slides.render import keep_visible_shapes

from .test_hidden_text import pdf_page

Box = tuple[float, float, float, float]


def fill(box: Box, rgb: tuple[float, float, float], height: int) -> bytes:
    """A filled rectangle at `box` (top-down page coordinates, as extract's)."""
    x0, y0, x1, y1 = box
    return b"%g %g %g rg %g %g %g %g re f\n" % (*rgb, x0, height - y1, x1 - x0, y1 - y0)


def panel(sid: str, box: Box, colour: str, radius: float) -> JsonObject:
    return {"id": sid, "kind": "shape", "role": "panel", "bbox": list(box), "fill": colour, "radius": radius, "spans": []}


def raw(size: tuple[int, int], words: list[Box], images: list[Box]) -> RawPage:
    spans: list[RawSpan] = [{"id": f"p0s{i}", "text": "w", "font": "CMSS10", "size": 10.909, "color": "#000000",
                             "alpha": 255, "origin": [b[0], b[3]], "bbox": list(b), "dir": [1.0, 0.0], "smallcaps": False}
                            for i, b in enumerate(words)]
    shown: list[RawImage] = [{"id": f"p0i{i}", "bbox": list(b), "px": [b[2] - b[0], b[3] - b[1]]}
                             for i, b in enumerate(images)]
    return {"index": 0, "label": "1", "size": [float(size[0]), float(size[1])], "spans": spans, "images": shown,
            "drawings": [], "links": [], "frame_label": None}


def kept(content: bytes, size: tuple[int, int], shapes: list[JsonObject], words: list[Box]) -> list[str]:
    return kept_among(content, size, shapes, words, [])


def kept_among(content: bytes, size: tuple[int, int], shapes: list[JsonObject], words: list[Box],
               images: list[Box]) -> list[str]:
    """`kept`, on a page whose raw images (shadings) are at `images`: what `content` paints there."""
    doc = pdf.Document(pdf_page(content, {}, size[0], size[1]))
    try:
        slide: JsonObject = {"elements": list(shapes)}
        keep_visible_shapes(doc[0], slide, raw(size, words, images))
        elements = slide["elements"]
        assert isinstance(elements, list)
        return [str(e["id"]) for e in elements if isinstance(e, dict)]
    finally:
        doc.close()


TCB_FRAME: Box = (28.35, 96.44, 425.2, 140.65)   # colframe=blue!60!black: title bar and border
TCB_BODY: Box = (29.76, 112.52, 423.78, 139.23)  # colback=blue!5
TCB_TITLE: Box = (43.94, 99.75, 88.35, 110.66)   # the white 'Definition' on the bar


def test_a_titled_tcolorbox_keeps_its_frame_panel_under_its_body() -> None:
    """The body covers every sample row of the frame's but the title bar's (and the one at the
    body's edge, its pixel half body): judged on all of them the frame showed its #000099 on 39%,
    was dropped, and its title bar and border stayed baked in the background (r_tcb, teach)."""
    page = fill(TCB_FRAME, (0, 0, 0.6), 255) + fill(TCB_BODY, (0.949, 0.949, 1), 255)
    shapes = [panel("p0s0", TCB_FRAME, "#000099", 4.25), panel("p0s1", TCB_BODY, "#f2f2ff", 2.83)]
    assert kept(page, (454, 255), shapes, [TCB_TITLE]) == ["p0s0", "p0s1"]


def test_a_tall_tcolorbox_keeps_its_frame_whose_title_bar_lies_above_the_sampled_rows() -> None:
    """odd tcb p2 (two tcolorboxes side by side): the title bar is the frame's top 16 pt of 71,
    above the middle 60% of rows `_fill_fraction` samples, all of them under the body: judged
    there no sample was left, and the frame was dropped. It is judged on its rows the body
    does not cross (`_uncovered`)."""
    frame: Box = (22.98, 104.6, 169.93, 175.9)
    body: Box = (24.4, 120.68, 168.51, 174.49)
    page = fill(frame, (0.6, 0, 0), 255) + fill(body, (1, 0.949, 0.949), 255)
    shapes = [panel("p0s0", frame, "#990000", 4.25), panel("p0s1", body, "#fff2f2", 2.83)]
    assert kept(page, (454, 255), shapes, [(38.6, 107.9, 67.7, 118.8)]) == ["p0s0", "p0s1"]


SHADOW: Box =(10.91, 72.66, 359.93, 108.36)     # black, under a soft mask: its strips render grey
BLOCK_BODY: Box = (6.91, 71.17, 355.93, 104.36)
BLOCK_TITLE: Box = (6.91, 67.67, 355.93, 74.16)


def test_a_block_shadow_under_its_panels_is_still_dropped() -> None:
    """Madrid's block (04_theme_blocks p0): the shadow's black rectangle shows nowhere - grey
    strips right of and under the panels, the panels over the rest."""
    page = fill((355.93, 72.66, 359.93, 108.36), (0.6, 0.6, 0.6), 272) + fill((10.91, 104.36, 359.93, 108.36), (0.6, 0.6, 0.6), 272)
    page += fill(BLOCK_TITLE, (0.851, 0.851, 0.851), 272) + fill(BLOCK_BODY, (0.851, 0.851, 0.851), 272)
    shapes = [panel("p0s0", SHADOW, "#000000", 0.0), panel("p0s1", BLOCK_BODY, "#d9d9d9", 4.0),
              panel("p0s2", BLOCK_TITLE, "#d9d9d9", 4.0)]
    assert kept(page, (363, 272), shapes, []) == ["p0s1", "p0s2"]


def test_a_panel_showing_another_colour_where_nothing_covers_it_is_dropped() -> None:
    """A candidate whose box shows the page's white, not its fill, where no kept shape lies over
    it: the 90% rule still drops it."""
    page = fill((50.0, 50.0, 150.0, 100.0), (0, 0, 0.6), 255)
    shapes = [panel("p0s0", (50.0, 50.0, 300.0, 100.0), "#000099", 0.0)]
    assert kept(page, (454, 255), shapes, []) == []


def test_a_progress_bar_keeps_its_track_under_the_bar() -> None:
    """A rule drawn over its track hides the track's colour there; the rest of the track shows."""
    track: Box = (50.0, 200.0, 300.0, 204.0)
    bar: Box = (50.0, 200.0, 150.0, 204.0)
    page = fill(track, (0.8, 0.8, 0.8), 255) + fill(bar, (1, 0, 0), 255)
    rule: JsonObject = {"id": "p0r1", "kind": "shape", "role": "rule", "bbox": list(bar), "fill": "#ff0000",
                        "radius": 0.0, "spans": []}
    assert kept(page, (454, 255), [panel("p0s0", track, "#cccccc", 0.0), rule], []) == ["p0s0", "p0r1"]


# codereview10 tcb2 / tcb (default theme, 4:3): a tcolorbox with a translucent back. `enhanced
# jigsaw` fills its frame as an even-odd ring around the body, `enhanced` as a whole fill.
JIG_FRAME: Box = (28.35, 106.19, 334.49, 152.52)
JIG_BODY: Box = (29.76, 124.39, 333.07, 151.1)
JIG_WORDS: list[Box] = [(43.94, 109.5, 127.84, 120.4), (43.94, 131.95, 189.91, 142.86)]


def rect_path(b: Box, height: int) -> bytes:
    return b"%g %g %g %g re " % (b[0], height - b[3], b[2] - b[0], b[3] - b[1])


def ring(outer: Box, inner: Box, rgb: tuple[float, float, float], height: int) -> bytes:
    """`outer` less `inner`, filled by the even-odd rule."""
    return b"%g %g %g rg " % rgb + rect_path(outer, height) + rect_path(inner, height) + b"f*\n"


def veiled(box: Box, rgb: tuple[float, float, float], height: int) -> bytes:
    """A fill at 50% opacity (`pdf_page`'s /T5)."""
    return b"q /T5 gs " + fill(box, rgb, height) + b"Q\n"


def highlight(sid: str, box: Box, colour: str) -> JsonObject:
    return {"id": sid, "kind": "shape", "role": "highlight", "bbox": list(box), "fill": colour, "radius": 2.83,
            "opacity": 0.5, "spans": []}


def test_a_ring_frame_under_a_translucent_body_stays_in_the_background() -> None:
    """The body is no cover: the page shows through it, and the frame (#404040) is judged
    there too, where it is not drawn. Kept as a panel over its whole box, it turned the body
    #7a7aa0 for the PDF's #d9d9ff (tcb2 p0)."""
    page = ring(JIG_FRAME, JIG_BODY, (0.25, 0.25, 0.25), 272) + veiled(JIG_BODY, (0.702, 0.702, 1), 272)
    shapes = [panel("p0s0", JIG_FRAME, "#404040", 4.25), highlight("p0s1", JIG_BODY, "#b3b3ff")]
    assert kept(page, (363, 272), shapes, JIG_WORDS) == ["p0s1"]


def test_a_whole_frame_under_a_translucent_body_is_kept() -> None:
    """`enhanced,opacityback` (tcb p7): the frame is filled under the body, which shows it mixed."""
    page = fill(JIG_FRAME, (0.25, 0.25, 0.25), 272) + veiled(JIG_BODY, (0.702, 0.702, 1), 272)
    shapes = [panel("p0s0", JIG_FRAME, "#404040", 4.25), highlight("p0s1", JIG_BODY, "#b3b3ff")]
    assert kept(page, (363, 272), shapes, JIG_WORDS) == ["p0s0", "p0s1"]


def test_a_panel_under_a_ring_frame_left_in_the_background_stays_there_too() -> None:
    """tcb2 p1: an orange area under the ring frame shows through the white translucent body,
    but kept native it would hide the ring and its title bar, which stay in the background."""
    orange: Box = (28.35, 102.05, 311.81, 243.78)
    frame: Box = (28.35, 114.32, 334.49, 160.65)
    body: Box = (29.76, 132.52, 333.07, 159.23)
    page = fill(orange, (1, 0.8, 0.6), 272) + ring(frame, body, (0.25, 0.25, 0.25), 272) + veiled(body, (1, 1, 1), 272)
    shapes = [panel("p1s0", orange, "#ffcc99", 0.0), panel("p1s1", frame, "#404040", 4.25),
              highlight("p1s2", body, "#ffffff")]
    words: list[Box] = [(43.94, 117.63, 99.22, 128.53), (43.94, 140.08, 217.6, 150.99)]
    assert kept(page, (363, 272), shapes, words) == ["p1s2"]


# A tcolorbox `beamer` skin (sweep tcb_beamer, codereview10 tcb p5): the frame (#404040) is one
# rounded fill over the whole box; the body is two axial shadings painted over it (a light grey
# gradient and a 4 pt dark one under the title bar), raw images that no element takes: they stay
# in the background.
BEAMER_FRAME: Box = (28.35, 106.19, 334.49, 152.52)
BEAMER_BODY: Box = (28.0, 125.0, 335.0, 153.0)
BEAMER_EDGE: Box = (28.0, 122.0, 335.0, 126.0)
BEAMER_WORDS: list[Box] = [(43.94, 109.5, 88.0, 120.4), (43.94, 131.95, 160.0, 142.86)]


def test_a_frame_under_the_shadings_of_its_body_stays_in_the_background() -> None:
    """The shadings were avoided as pictures' boxes are: the frame was judged on its title strip
    alone (all #404040), kept as a panel over the whole box, and the body's black words stood on
    #404040 (lost ink 201148 px). Judged through them, the body's rows show their grey."""
    page = fill(BEAMER_FRAME, (0.25, 0.25, 0.25), 272) + fill(BEAMER_BODY, (0.88, 0.88, 0.88), 272) + \
        fill(BEAMER_EDGE, (0.4, 0.4, 0.4), 272)
    shapes = [panel("p0s0", BEAMER_FRAME, "#404040", 5.67)]
    assert kept_among(page, (363, 272), shapes, BEAMER_WORDS, [BEAMER_BODY, BEAMER_EDGE]) == []


def test_a_panel_over_a_shading_left_in_the_background_is_kept() -> None:
    """A shading drawn under the panel (a background template's canvas over the whole page)
    shows nowhere the panel lies: the panel shows its fill there, and stays."""
    ground: Box = (0.0, 0.0, 363.0, 272.0)
    page = fill(ground, (0.9, 0.95, 1), 272) + fill(BEAMER_FRAME, (0.25, 0.25, 0.25), 272)
    shapes = [panel("p0s0", BEAMER_FRAME, "#404040", 5.67)]
    assert kept_among(page, (363, 272), shapes, BEAMER_WORDS, [ground]) == ["p0s0"]


def test_a_panel_is_judged_around_a_picture_on_it() -> None:
    """An image a picture element takes off the background is still avoided: a photo on the
    panel covers its middle, and the panel shows its fill around it."""
    photo: Box = (60.0, 112.0, 300.0, 148.0)
    page = fill(BEAMER_FRAME, (0.25, 0.25, 0.25), 272) + fill(photo, (0.9, 0.1, 0.1), 272)
    picture: JsonObject = {"id": "p0f0", "kind": "image", "role": "figure", "bbox": list(photo), "spans": []}
    shapes = [panel("p0s0", BEAMER_FRAME, "#404040", 5.67), picture]
    assert kept_among(page, (363, 272), shapes, [], [photo]) == ["p0s0", "p0f0"]


def test_a_panel_is_judged_around_its_list_balls() -> None:
    """A theme's ball bullets are images the list takes (patched out of the background): avoided,
    a column of them on a small panel does not count against it."""
    small: Box = (40.0, 100.0, 120.0, 160.0)
    balls: list[Box] = [(44.0, 100.0 + 6 * k, 64.0, 104.0 + 6 * k) for k in range(10)]
    page = fill(small, (0.25, 0.25, 0.25), 272) + b"".join(fill(b, (0.2, 0.2, 0.9), 272) for b in balls)
    paragraphs: list[Json] = [{"bullet": {"kind": "image", "image": f"p0i{k}", "text": "", "bbox": list(b)}}
                              for k, b in enumerate(balls)]
    text: JsonObject = {"id": "p0t0", "kind": "text", "role": "body", "bbox": [44.0, 100.0, 118.0, 160.0],
                        "paragraphs": paragraphs, "spans": []}
    shapes = [panel("p0s0", small, "#404040", 0.0), text]
    assert kept_among(page, (363, 272), shapes, [], balls) == ["p0s0", "p0t0"]
