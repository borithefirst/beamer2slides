"""A turned heading is no slide title. \\rotatebox{90}{\\Large Results overview} beside a minipage
on a frame without a \\frametitle (the robustness sweep's rot_title.pdf; geometry/rot90's pages
too) was the slide's largest text, 14.35 pt over a 10.91 pt body, so `mark_big_headings` made it
the title, and emit wrote it into the layout's TITLE placeholder - placed in the text's own turned
frame and never turned, at (-329.2, 47.4), off the slide. It stays a turned text box; and a
deck.json from before that still says `title` for a turned text is written as one too. The page
is rot_title.pdf's, as extract read it."""

from beamer2slides import emit
from beamer2slides.classify import classify, mark_big_headings, mark_title_page
from beamer2slides.google_types import slides_json
from beamer2slides.gslides import EMU_PER_PT
from beamer2slides.ir import Slide, TextElement, deck_json
from beamer2slides.json_types import JsonObject
from beamer2slides.raw_types import RawDoc, RawSpan

from .json_reads import jnum, jobj, jobjs

W, H = 362.83, 272.13
UP = [0.0, -1.0]  # \rotatebox{90}: reading upwards


def span(k: int, text: str, font: str, size: float, origin: tuple[float, float],
         bbox: tuple[float, float, float, float], direction: list[float]) -> RawSpan:
    return {"id": f"p0s{k}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
            "origin": [origin[0], origin[1]], "bbox": list(bbox), "dir": direction, "smallcaps": False}


def rot_title(title: str) -> RawDoc:
    """rot_title.pdf: the turned heading, then the minipage's two lines."""
    level = [1.0, -0.0]
    words = [("Our", 70.29, 87.67), ("method", 91.64, 126.1), ("beats", 130.07, 154.2), ("the", 158.18, 172.59),
             ("baseline", 176.57, 212.12), ("on", 216.09, 227.18), ("all", 231.15, 241.58), ("three", 245.56, 268.53)]
    spans = [span(0, "Results", "CMSS12", 14.346, (38.31, 162.5), (27.1, 120.9, 41.44, 162.5), UP),
             span(1, "overview", "CMSS12", 14.346, (38.31, 116.22), (27.1, 66.3, 41.44, 116.22), UP)]
    spans += [span(2 + k, w, "CMSS10", 10.909, (x0, 156.79), (x0, 148.26, x1, 159.17), level)
              for k, (w, x0, x1) in enumerate(words)]
    spans.append(span(10, "benchmarks.", "CMSS10", 10.909, (70.29, 170.34), (70.29, 161.81, 127.01, 172.72), level))
    return {"version": 1, "source": {"pdf": "", "producer": "", "pages": 1, "title": title},
            "pages": [{"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": [],
                       "links": [], "frame_label": None}]}


def texts(slide: Slide) -> list[TextElement]:
    out: list[TextElement] = []
    for e in slide["elements"]:
        if e["kind"] == "text":
            out.append(e)
    return out


def words(e: TextElement) -> str:
    return " ".join("".join(r["text"] for r in p["runs"]) for p in e["paragraphs"])


def test_a_turned_heading_on_an_untitled_frame_is_no_title():
    slide = classify(rot_title(""))["slides"][0]
    turned = [e for e in texts(slide) if e.get("rotation")]
    assert [(words(e), e.get("rotation"), e["role"]) for e in turned] == [("Results overview", -90, "body")]
    assert not any(e["role"] == "title" for e in texts(slide))


def test_nor_is_one_the_title_page_names():
    """The PDF's title is the turned words (`mark_title_page`): still no title."""
    slide = classify(rot_title("Results overview"))["slides"][0]
    assert not slide.get("title_page") and not any(e["role"] == "title" for e in texts(slide))


def test_an_upright_heading_beside_it_is_still_the_title():
    """(the turned text is no candidate, not a veto: the largest upright text still is one)"""
    slide = classify(rot_title(""))["slides"][0]
    body = next(e for e in texts(slide) if not e.get("rotation"))
    for p in body["paragraphs"]:
        p["size"] = 15.0
        for r in p["runs"]:
            r["size"] = 15.0
    mark_title_page([slide], "")
    mark_big_headings([slide], 10.909)
    assert [words(e) for e in texts(slide) if e["role"] == "title"] == [words(body)]


def turned_title_deck() -> JsonObject:
    """rot_title's slide as a deck.json from before the fix said it: the turned text a title."""
    deck = deck_json(classify(rot_title("")))
    for e in jobjs(deck, "slides", 0, "elements"):
        if "rotation" in e:
            e["role"] = "title"
    return deck


def test_emit_writes_a_turned_title_as_a_turned_text_box_on_the_slide():
    deck = turned_title_deck()
    slide = jobj(deck, "slides", 0)
    assert emit.title_element(slide) is None and emit.slide_layout(slide) == ("BLANK", None)
    planned = emit.plan_offline(deck)
    (_, _, parts, _), = planned["slides"]
    turned = next(reqs for el, reqs in parts if el is not None and "rotation" in el)
    create = next(jobj(slides_json(r), "createShape") for r in turned if "createShape" in r)
    transform = jobj(create, "elementProperties", "transform")
    # a quarter turn reading upwards, its box on the slide (the placeholder stood at x -329 pt)
    assert [jnum(transform, k) for k in ("scaleX", "shearX", "shearY")] == [0, 1, -1]
    assert 0 < jnum(transform, "translateX") < emit.SLIDE_W * EMU_PER_PT and 0 < jnum(transform, "translateY")
