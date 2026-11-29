"""Background art too faint to see on its own, drawn before the frame's words: trigon's cyber
"network" (slidestyle=cyber, background=dark: #2e343a lines and dots on #232931, 1.16 to the
ground) was a figure of 27 nodes and 15 lines around the frame's lists, its items diagram
labels; concrete's translucent chalk panel (#808080 at 0.4 on #364d36, 1.42) one figure over
every word of the frame. It stays in the background (`classify_graphics.faint_art`)."""

import math

import pytest

from beamer2slides import pdf
from beamer2slides.classify import classify_page
from beamer2slides.classify_graphics import faint_art
from beamer2slides.classify_model import faint_paints
from beamer2slides.extract import extract_page
from beamer2slides.raw_types import PathItem, RawDrawing, RawPage, RawSpan

from .test_hidden_text import BACKENDS, SIZE, one_page, text

W, H = 453.54, 255.12
BODY = 10.909
GROUND = "#232931"
NET = "#2e343a"
FONT = "SourceSansPro-Regular"
# the network on the left of the first frame of r10 (trigon cyber): dots as (centre, radius)
# and lines between them, some running off the page
DOTS = [((15.62, 119.9), 5.14), ((42.83, 153.07), 5.14), ((30.13, 201.54), 5.14), ((115.4, 188.79), 5.14),
        ((60.97, 237.26), 5.14), ((178.9, 239.81), 5.14)]
LINES = [((-13.5, 68.43), (12.99, 115.25)), ((12.52, 124.26), (-8.5, 153.82)), ((19.01, 124.03), (39.44, 148.94)),
         ((-6.28, 157.67), (37.51, 153.57)), ((-7.89, 162.02), (26.43, 197.69)), ((41.48, 158.24), (31.48, 196.37)),
         ((47.62, 155.43), (110.61, 186.43)), ((35.41, 200.75), (110.12, 189.58)), ((26.63, 205.57), (-26.24, 266.39)),
         ((-24.72, 268.59), (55.95, 239.09)), ((33.62, 205.58), (57.48, 233.21)), ((64.96, 233.71), (111.41, 192.34)),
         ((64.64, 241.13), (93.58, 271.65)), ((114.31, 194.02), (98.35, 270.3)), ((102.15, 273.39), (174.0, 241.95)),
         ((174.73, 236.47), (119.56, 192.13)), ((183.79, 241.95), (255.64, 273.39))]
ITEMS = [("▶", "MSAM10", "Dense networks spend compute on every token", 88.67),
         ("▶", "MSAM10", "Most tokens only need a few experts", 107.24),
         ("▶", "MSAM10", "We learn the router end to end", 125.81),
         ("1.", FONT, "Score each expert", 154.07), ("2.", FONT, "Keep the top two", 172.64),
         ("3.", FONT, "Combine their outputs", 191.21)]


def drawing(k: int, kind: str, items: str, path: list[PathItem], fill: str | None, stroke: str | None,
            before: int) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": "f" if kind == "f" else "s" if kind == "s" else "fs", "items": items,
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill, "stroke": stroke,
            "width": None if stroke is None else 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": path, "words_before": before}


def circle(cx: float, cy: float, r: float) -> list[PathItem]:
    k = 0.5523 * r
    return [("c", [[cx + r, cy], [cx + r, cy - k], [cx + k, cy - r], [cx, cy - r]]),
            ("c", [[cx, cy - r], [cx - k, cy - r], [cx - r, cy - k], [cx - r, cy]]),
            ("c", [[cx - r, cy], [cx - r, cy + k], [cx - k, cy + r], [cx, cy + r]]),
            ("c", [[cx, cy + r], [cx + k, cy + r], [cx + r, cy + k], [cx + r, cy]])]


def span(k: int, word: str, font: str, x0: float, baseline: float, size: float, color: str) -> RawSpan:
    w = (0.78 if len(word) == 1 else 0.46 * len(word)) * size
    return {"id": f"p0s{k}", "text": word, "font": font, "size": size, "color": color, "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
            "dir": [1.0, -0.0], "smallcaps": False}


def network_frame(net: str, before: int) -> RawPage:
    """r10's frame: the ground, the network (in `net`, drawn after `before` of the page's words),
    then the title, three bulleted and three numbered items."""
    drawings = [drawing(0, "f", "re", [("re", [[0.0, 0.0], [W, H]])], GROUND, None, 0)]
    for (cx, cy), r in DOTS:
        drawings.append(drawing(len(drawings), "fs", "cccc", circle(cx, cy, r), GROUND, net, before))
        drawings.append(drawing(len(drawings), "fs", "cccc", circle(cx, cy, 0.5 * r), net, net, before))
    for a, b in LINES:
        drawings.append(drawing(len(drawings), "s", "l", [("l", [list(a), list(b)])], None, net, before))
    spans = [span(0, "Why sparse routing?", FONT, 22.68, 36.54, 17.215, "#eeeeee")]
    for mark, font, words, base in ITEMS:
        spans.append(span(len(spans), mark, font, 30.6, base, BODY, "#5fa4b0"))
        spans.append(span(len(spans), words, FONT, 44.5, base, BODY, "#eeeeee"))
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def test_a_faint_network_under_the_frames_words_leaves_its_lists_native() -> None:
    page = network_frame(NET, 0)
    slide = classify_page(page, BODY)
    assert [e["kind"] for e in slide["elements"]] == ["text", "text"]
    held = {sid for e in slide["elements"] for sid in e["spans"]}
    assert {s["id"] for s in page["spans"]} <= held
    assert len(faint_art(page)) == len(page["drawings"]) - 1  # (the ground is no art: the page's own)


def test_a_faint_drawing_the_frame_draws_after_its_title_is_no_background_art() -> None:
    # (a light diagram of the frame's own: drawn after its first word, a picture or a diagram)
    assert faint_art(network_frame(NET, 1)) == set()


def test_a_network_that_shows_is_no_background_art() -> None:
    # (#6b7682 on #232931 is 3.2 to the ground: art the theme means to be seen)
    assert faint_art(network_frame("#6b7682", 0)) == set()


def chalk_panel() -> RawPage:
    """concrete's chalk panel: the ground, then a translucent grey box in a white 0.4 pt
    outline, then the frame's title."""
    box: list[PathItem] = [("l", [[13.61, 12.75], [439.94, 12.75]]), ("c", [[439.94, 12.75], [440.0, 100.0],
                                                                              [439.9, 200.0], [439.94, 242.36]]),
                           ("l", [[439.94, 242.36], [13.61, 242.36]]), ("l", [[13.61, 242.36], [13.61, 12.75]])]
    ground = drawing(0, "f", "re", [("re", [[0.0, 0.0], [W, H]])], "#364d36", None, 0)
    panel = drawing(1, "fs", "lcll", box, "#808080", "#ffffff", 0)
    panel["fill_opacity"] = panel["stroke_opacity"] = 0.4
    words = [span(0, "Outline", FONT, 30.0, 26.0, BODY, "#ffffff")]
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": [ground, panel],
            "links": [], "frame_label": None}


def test_a_translucent_panel_outlined_round_the_frame_is_background_art() -> None:
    assert faint_paints(chalk_panel(), 1) == (True, False)  # (its outline shows)
    assert faint_art(chalk_panel()) == {"p0d1"}             # (a border round the page)
    small = chalk_panel()
    small["drawings"][1]["bbox"] = [100.0, 60.0, 300.0, 200.0]  # (a box in the frame)
    assert faint_art(small) == set()


@pytest.mark.parametrize("backend", BACKENDS)
def test_extract_says_how_many_words_a_drawing_comes_after(backend: str) -> None:
    content = (b"0.2 g 0 0 400 200 re f 0.25 G 10 10 m 300 150 l S\n" + text(20, 150, b"Title", SIZE) +
               text(20, 100, b"Item", SIZE) + b"0 0 1 rg 200 20 50 30 re f\n")
    with pdf.use_backend(backend):
        doc = pdf.Document(one_page(content))
        try:
            raw = extract_page(doc[0], "1")
        finally:
            doc.close()
    assert [(d["type"], d.get("words_before")) for d in raw["drawings"]] == [("f", 0), ("s", 0), ("f", 2)]
    assert not math.isnan(raw["drawings"][0]["bbox"][0])


def test_a_faint_piece_of_a_picture_that_shows_is_no_background_art() -> None:
    # (beamer's navigation symbols, drawn before the frame's words on white: a fill in #d6d6f0
    # with a stroke in #adade0 over it is one symbol; a faint arrow apart from any is art)
    def arrow(k: int, x0: float, x1: float, fill: str | None, stroke: str | None) -> RawDrawing:
        kind = "f" if stroke is None else "s"
        return drawing(k, kind, "lll", [("l", [[x1, 256.0], [x0, 258.0]]), ("l", [[x0, 258.0], [x1, 260.0]]),
                                         ("l", [[x1, 260.0], [x1, 256.0]])], fill, stroke, 0)
    page: RawPage = {"index": 0, "label": "1", "size": [W, H],
                     "spans": [span(0, "Title", FONT, 22.0, 36.0, 14.0, "#000000")], "images": [],
                     "drawings": [arrow(0, 278.0, 294.0, "#d6d6f0", None), arrow(1, 284.0, 288.0, None, "#adade0"),
                                  arrow(2, 235.0, 237.0, "#d6d6f0", None)], "links": [], "frame_label": None}
    assert faint_art(page) == {"p0d2"}


def test_faint_shapes_with_words_on_them_are_no_background_art() -> None:
    # (codereview14 faint: an untitled frame, red!30 and blue!30 circles at opacity 0.5 with
    # 'Cats', 'Both', 'Dogs' on them - drawn before every word, as the frame has no title - and
    # a gray!25 frame round a label; a faint circle with no word on it stays art)
    def disc(k: int, cx: float, fill: str) -> RawDrawing:
        d = drawing(k, "f", "cccc", circle(cx, 115.0, 35.0), fill, None, 0)
        d["fill_opacity"] = 0.5
        return d
    frame = drawing(2, "s", "llll", [("l", [[200.0, 90.0], [300.0, 90.0]]), ("l", [[300.0, 90.0], [300.0, 130.0]]),
                                      ("l", [[300.0, 130.0], [200.0, 130.0]]), ("l", [[200.0, 130.0], [200.0, 90.0]])],
                    None, "#dfdfdf", 0)
    lone = drawing(3, "f", "cccc", circle(400.0, 200.0, 20.0), "#ffb3b3", None, 0)
    lone["fill_opacity"] = 0.5
    words = [span(k, word, FONT, x, 118.0, BODY, "#000000")
             for k, (word, x) in enumerate([("Cats", 45.0), ("Both", 78.0), ("Dogs", 108.0), ("Label", 230.0)])]
    page: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [],
                     "drawings": [disc(0, 70.0, "#ffb3b3"), disc(1, 110.0, "#b3b3ff"), frame, lone], "links": [],
                     "frame_label": None}
    assert faint_art(page) == {"p0d3"}
