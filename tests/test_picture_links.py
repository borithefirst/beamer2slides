"""Links on pictures (review finding mechanics-4), on pages taken from pdflatex PDFs of beamer's
buttons (the reproducers' geometry, trimmed to what matters):

- an inline `\\hyperlink{proof}{\\beamergotobutton{Proof}}` at the end of an item is a hole: its
  run was written with no link, and its picture, which covers the run, had none to carry;
- four stacked `\\hyperlink{b}{\\beamer*button{..}}` clustered as one 49 x 51 pt picture no link
  fills (`link_pieces` cuts it at its links), and a lone `\\beamerbutton{Model}`, 24.48 pt wide,
  was under `PICTURE_MIN_PT`: its word and pill stayed in the background with no element to
  carry the link (`picture_link` keeps it);
- a picture had no `link` at all: `\\href{..}{\\includegraphics..}` lost it (ir `link`, written by
  emit as updateImageProperties' `link`, a button read as a diagram node as its shape's and its
  label's)."""

from beamer2slides import emit, ir, ir_types
from beamer2slides.classify import classify_page
from beamer2slides.classify_model import Rect, link_pieces, picture_link
from beamer2slides.deck_ir import picture_link as deck_picture_link
from beamer2slides.google_types import SlidesRequest
from beamer2slides.json_types import JsonObject
from beamer2slides.raw_types import PathItem, RawDrawing, RawLink, RawPage, RawSpan

from .json_reads import jnum, jstr

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, str, float, float, float, float]
"""(text, font, size, colour, x0, top, x1, baseline)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": colour, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, colour, x0, top, x1, base) in enumerate(words)]


def pill(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    """A beamer button's rounded box: half circles at its ends, filled and stroked #9999d9."""
    r = (y1 - y0) / 2
    c, cy = 0.55 * r, (y0 + y1) / 2
    path: list[PathItem] = [
        ("c", [[x0 + r, y1], [x0 + r - c, y1], [x0, cy + c], [x0, cy]]),
        ("c", [[x0, cy], [x0, cy - c], [x0 + r - c, y0], [x0 + r, y0]]), ("l", [[x0 + r, y0], [x1 - r, y0]]),
        ("c", [[x1 - r, y0], [x1 - r + c, y0], [x1, cy - c], [x1, cy]]),
        ("c", [[x1, cy], [x1, cy + c], [x1 - r + c, y1], [x1 - r, y1]]), ("l", [[x1 - r, y1], [x0 + r, y1]])]
    return {"id": f"p0d{k}", "type": "fs", "items": "cclccl", "bbox": [x0, y0, x1, y1], "fill": "#9999d9",
            "stroke": "#9999d9", "width": 0.8, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False,
            "corners": {"bl": r, "tl": r, "tr": r, "br": r}, "path": path}


def arrow(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    """The goto button's white triangle (two sides, filled)."""
    path: list[PathItem] = [("l", [[x0, y1], [x1, (y0 + y1) / 2]]), ("l", [[x1, (y0 + y1) / 2], [x0, y0]])]
    return {"id": f"p0d{k}", "type": "f", "items": "ll", "bbox": [x0, y0, x1, y1], "fill": "#ffffff", "stroke": None,
            "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def to_page(target: int, x0: float, y0: float, x1: float, y1: float) -> RawLink:
    return {"bbox": [x0, y0, x1, y1], "page": target}


def page(words: list[RawSpan], drawings: list[RawDrawing], links: list[RawLink]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": links, "frame_label": None}


def elements(slide: ir.Slide, kind: str) -> list[JsonObject]:
    return [ir.element_json(e) for e in slide["elements"] if e["kind"] == kind]


ITEM: list[Word] = [
    ("▶", "MSAM10", BODY, "#3333b3", 36.22, 110.04, 44.7, 120.95),
    ("The", "CMSS10", BODY, "#000000", 50.16, 113.67, 68.06, 122.19),
    ("scheduler", "CMSS10", BODY, "#000000", 71.69, 113.67, 113.6, 122.19),
    ("meets", "CMSS10", BODY, "#000000", 117.25, 113.67, 143.71, 122.19),
    ("every", "CMSS10", BODY, "#000000", 147.34, 113.67, 170.81, 122.19),
    ("deadline.", "CMSS10", BODY, "#000000", 174.45, 113.67, 214.47, 122.19),
    ("Proof", "CMSS8", 5.978, "#ffffff", 228.46, 115.53, 243.14, 120.2),
]


def test_an_inline_button_s_hole_and_its_picture_go_where_its_link_does() -> None:
    # \item The scheduler meets every deadline. \hyperlink{proof}{\beamergotobutton{Proof}}
    slide = classify_page(page(spans(ITEM), [pill(16, 219.5, 114.22, 247.14, 122.19),
                                             arrow(17, 223.99, 116.7, 225.99, 119.7)],
                               [to_page(1, 218.5, 113.23, 248.14, 125.31)]), BODY)
    [text] = elements(slide, "text")
    runs = [r for e in slide["elements"] if e["kind"] == "text" for par in e["paragraphs"] for r in par["runs"]]
    hole = [r for r in runs if r.get("hole")]
    assert [r["link"] for r in hole] == ["#page=1"]  # was None
    assert [r["link"] for r in runs if not r.get("hole")] == [None] * (len(runs) - 1)
    [picture] = elements(slide, "image")
    assert picture["anchor"] == text["id"] and picture.get("link") == "#page=1"


STACK: list[Word] = [
    ("Buttons", "CMSS12", 14.346, "#3333b3", 8.5, 9.84, 54.74, 21.06),
    ("▶", "MSAM10", BODY, "#3333b3", 36.22, 90.4, 44.7, 101.31),
    ("Failures", "CMSS10", BODY, "#000000", 50.16, 94.03, 84.87, 102.56),
    ("follow", "CMSS10", BODY, "#000000", 88.51, 94.03, 115.09, 102.56),
    ("a", "CMSS10", BODY, "#000000", 118.72, 94.03, 123.95, 102.56),
    ("weekly", "CMSS10", BODY, "#000000", 127.59, 94.03, 157.38, 102.56),
    ("pattern.", "CMSS10", BODY, "#000000", 161.01, 94.03, 196.97, 102.56),
    ("Model", "CMSS8", 5.978, "#ffffff", 32.33, 112.43, 48.83, 117.1),
    ("Go", "CMSS8", 5.978, "#ffffff", 37.31, 125.98, 44.72, 130.65),
    ("to", "CMSS8", 5.978, "#ffffff", 46.84, 125.98, 52.3, 130.65),
    ("details", "CMSS8", 5.978, "#ffffff", 54.41, 125.98, 71.31, 130.65),
    ("Back", "CMSS8", 5.978, "#ffffff", 37.31, 139.53, 50.52, 144.2),
    ("Skip", "CMSS8", 5.978, "#ffffff", 39.31, 153.08, 50.72, 157.75),
    ("proof", "CMSS8", 5.978, "#ffffff", 52.84, 153.08, 66.56, 157.75),
]
STACK_LINKS = [to_page(1, 27.35, 110.13, 53.82, 120.09), to_page(1, 27.35, 123.68, 76.32, 133.64),
               to_page(1, 27.35, 137.23, 55.51, 147.19), to_page(1, 27.35, 150.78, 71.57, 160.74)]


def stack_page() -> RawPage:
    # \hyperlink{b}{\beamerbutton{Model}}, then \beamergotobutton, \beamerreturnbutton and
    # \beamerskipbutton, a paragraph each
    drawings = [pill(16, 28.35, 111.13, 52.83, 119.1), pill(17, 28.35, 124.67, 75.32, 132.65),
                arrow(18, 32.84, 127.15, 34.84, 130.15), pill(19, 28.35, 138.22, 54.51, 146.19),
                arrow(20, 34.84, 140.7, 32.84, 143.7), pill(21, 28.35, 151.77, 70.57, 159.74),
                arrow(22, 32.84, 154.25, 34.84, 157.25), arrow(23, 34.84, 154.25, 36.84, 157.25)]
    return page(spans(STACK), drawings, STACK_LINKS)


def test_stacked_buttons_are_an_element_each_and_each_keeps_its_link() -> None:
    slide = classify_page(stack_page(), BODY)
    assert slide["left_in_background"] == []
    pictures = elements(slide, "image")
    # (the goto, return and skip buttons: their arrows are no diagram's, `loose_arrow_tip`)
    assert [p.get("alt") for p in pictures] == ["Go to details", "Back", "Skip proof"]  # was one: 'Model Go to ...'
    assert [p.get("link") for p in pictures] == ["#page=1"] * 3
    # \beamerbutton{Model}, 24.48 x 7.97 pt: a node of its own, its word native and linked
    [model] = elements(slide, "diagram")
    diagram = ir_types.parse_element(model, "Model")
    assert isinstance(diagram, ir_types.DiagramElement)
    [node] = diagram.nodes
    assert [[(r.text, r.link) for r in line] for line in node.paragraphs] == [[("Model", "#page=1")]]


def test_a_lone_small_button_is_no_longer_left_in_the_background() -> None:
    words = [w for w in STACK if w[0] in ("Buttons", "Model")]
    slide = classify_page(page(spans(words), [pill(16, 28.35, 111.13, 52.83, 119.1)], STACK_LINKS[:1]), BODY)
    assert slide["left_in_background"] == []  # was 'Model', reason "figure"
    assert len(elements(slide, "diagram")) == 1
    # (a graphic that small that no link is on stays in the background, as before)
    slide = classify_page(page(spans(words), [pill(16, 28.35, 111.13, 52.83, 119.1)], []), BODY)
    assert [x["reason"] for x in slide["left_in_background"]] == ["figure"]
    assert elements(slide, "diagram") == elements(slide, "image") == []


def test_a_linked_includegraphics_carries_its_url() -> None:
    # \href{https://example.org}{\includegraphics[width=2cm]{logo.png}}
    raw = page(spans([("Some", "CMSS10", BODY, "#000000", 28.35, 100.86, 53.36, 109.39)]), [], [
        {"bbox": [27.35, 134.89, 86.04, 159.56], "uri": "https://example.org"}])
    raw["images"] = [{"id": "p0i0", "bbox": [28.35, 135.89, 85.03, 158.56], "px": [300, 120]}]
    [picture] = elements(classify_page(raw, BODY), "image")
    assert picture.get("link") == "https://example.org"


def test_a_picture_takes_a_link_only_when_each_fills_half_the_other() -> None:
    button = Rect(218.5, 113.22, 248.14, 123.19)  # a hole's picture, HOLE_PAD around the pill
    assert picture_link(button, [(Rect(218.5, 113.23, 248.14, 125.31), "#page=1")]) == "#page=1"
    # inside a long linked line (\href around words and a formula): the words' link, not its own
    assert picture_link(button, [(Rect(50.0, 113.23, 300.0, 125.31), "u")]) is None
    # four links in one picture, each a quarter of it
    stack = Rect(27.35, 110.13, 76.32, 160.74)
    assert picture_link(stack, [(Rect.of(lk["bbox"]), "#page=1") for lk in STACK_LINKS]) is None
    # ... which `link_pieces` cuts at its links, and only when everything it holds is in one
    pieces = [Rect.of(lk["bbox"]).expand(-0.5) for lk in STACK_LINKS]
    links = [(Rect.of(lk["bbox"]), "#page=1") for lk in STACK_LINKS]
    assert len(link_pieces(stack, pieces, links)) == 4
    assert link_pieces(stack, pieces + [Rect(60.0, 140.0, 75.0, 150.0)], links) == [stack]  # (unlinked art)


def test_a_button_beside_a_taller_picture_takes_its_line_high_link() -> None:
    # The review's c1 slide 6: `\href{https://example.com}{\includegraphics[width=2cm]{cloud}}
    # \hyperlink{target}{\beamergotobutton{Jump}}` on one line. hyperref's rectangles are the
    # line's height, 58.7 pt, the 2 cm picture's: the pill's 29.6 x 10 pt box is a sixth of its
    # link, which "each covers half the other" refused - a figure with no link.
    raw = page(spans([("Jump", "CMSS8", 5.978, "#ffffff", 132.16, 148.88, 146.75, 153.55)]),
               [pill(16, 123.2, 147.57, 150.75, 155.54), arrow(17, 127.68, 150.05, 129.69, 153.05)],
               [{"bbox": [27.35, 97.85, 86.04, 156.54], "uri": "https://example.com"},
                to_page(6, 122.2, 97.85, 151.75, 156.54)])
    raw["images"] = [{"id": "p0i0", "bbox": [28.35, 98.85, 85.04, 155.54], "px": [256, 256]}]
    pictures = elements(classify_page(raw, BODY), "image")
    figures = sorted((p for p in pictures if p.get("role") != "math"), key=lambda p: jnum(p, "bbox", 0))
    assert [p.get("link") for p in figures] == ["https://example.com", "#page=6"]  # was None for the pill
    # the rule itself: a link holding the picture and as wide as it, however much taller
    assert picture_link(Rect(122.2, 146.57, 151.75, 156.54), [(Rect(122.2, 97.85, 151.75, 156.54), "x")]) == "x"
    # (a picture far narrower than the link holding it is in a linked line or block, not its own)
    assert picture_link(Rect(122.2, 146.57, 151.75, 156.54), [(Rect(50.0, 97.85, 300.0, 156.54), "x")]) is None


def image_ir(eid: str, link: str) -> JsonObject:
    return {"id": eid, "kind": "image", "role": "figure", "bbox": [20.0, 30.0, 80.0, 60.0], "spans": [], "link": link}


def planned(deck: JsonObject) -> dict[str, list[SlidesRequest]]:
    """Element id -> its requests, of a plan_offline result."""
    out: dict[str, list[SlidesRequest]] = {}
    for _, _, parts, _ in emit.plan_offline(deck)["slides"]:
        for el, reqs in parts:
            if el is not None:
                out[jstr(el, "id")] = reqs
    return out


def test_emit_writes_a_picture_s_link_and_a_slide_link_to_the_slide_the_page_became() -> None:
    deck: JsonObject = {"source": {"pdf": "nowhere.pdf"}, "slides": [
        {"page": 0, "size": [W, H], "elements": [image_ir("p0f0", "#page=2"), image_ir("p0f1", "https://example.org")]},
        {"page": 2, "size": [W, H], "elements": []}]}
    reqs = planned(deck)
    written = [r["updateImageProperties"] for eid in ("p0f0", "p0f1") for r in reqs[eid] if "updateImageProperties" in r]
    assert [(w["imageProperties"], w["fields"]) for w in written] == [
        ({"link": {"pageObjectId": "b2s_s002"}}, "link"), ({"link": {"url": "https://example.org"}}, "link")]


def test_emit_links_a_button_node_and_its_label() -> None:
    slide = classify_page(page(spans([w for w in STACK if w[0] in ("Buttons", "Model")]),
                               [pill(16, 28.35, 111.13, 52.83, 119.1)], STACK_LINKS[:1]), BODY)
    deck: JsonObject = {"source": {"pdf": "nowhere.pdf"}, "slides": [ir.slide_json(slide),
                                                                      {"page": 1, "size": [W, H], "elements": []}]}
    [model] = elements(slide, "diagram")
    reqs = planned(deck)[jstr(model, "id")]
    shaped = [r["updateShapeProperties"] for r in reqs if "updateShapeProperties" in r]
    assert any(s["shapeProperties"].get("link") == {"pageObjectId": "b2s_s001"} and "link" in s["fields"].split(",")
               for s in shaped)
    styled = [r["updateTextStyle"] for r in reqs if "updateTextStyle" in r and "link" in r["updateTextStyle"]["style"]]
    assert [(s["style"].get("link"), s["style"].get("underline")) for s in styled] == [({"pageObjectId": "b2s_s001"}, False)]


def test_a_picture_s_link_is_in_the_ir_contract_and_read_back() -> None:
    el = image_ir("p0f0", "#page=1")
    typed = ir_types.parse_element(el, "p0f0")
    assert isinstance(typed, ir_types.ImageElement) and typed.link == "#page=1"
    assert ir_types.element_json(typed)["link"] == "#page=1"
    slide: JsonObject = {"page": 0, "frame": "1", "label": None, "size": [W, H], "notes": None, "elements": [el],
                         "left_in_background": [], "theme_texts": [], "panels": [], "figure_regions": [],
                         "stats": {"chars": 0, "chars_native": 0}}
    assert not [p for p in ir.problems({"slides": [slide]}, "classified", unknown_keys=True) if "link" in p]
    bad = {**slide, "elements": [{**el, "link": 3}]}
    assert any("link" in p for p in ir.problems({"slides": [bad]}, "classified", unknown_keys=True))
    # deck_ir reads a picture's link as a run's: a URL, or the slide it goes to
    assert deck_picture_link({"pageObjectId": "b2s_s001"}) == "#slide=b2s_s001"
    assert deck_picture_link({"url": "https://example.org"}) == "https://example.org"
    assert deck_picture_link({}) is None
