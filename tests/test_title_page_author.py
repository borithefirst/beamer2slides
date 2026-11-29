"""A title page with no subtitle: 08_serif's \\titlepage, its 14.35 pt title and the 10.91 pt
author 35.3 pt under it (no institute, \\date{}). `joins_box` allows 2.6 em of the larger size,
37.3 pt, so the author joined the title's box and `mark_title_page` made the whole box the title:
'Serif Deck | Tester' in the title placeholder. The box spelling the document's title whole takes
no more paragraphs (`spells_title`) but the rest of the title as shown, in the title's look
(`in_titles_look`). The geometry is 08_serif.pdf's and codereview17's tex2pdf.pdf's, as extract
read them."""

from beamer2slides import ir
from beamer2slides.classify import classify
from beamer2slides.ir import TextElement, deck_json, slide_of
from beamer2slides.raw_types import RawDoc, RawSpan

from .json_reads import jobj

W, H = 362.83, 272.13
TITLE = "#3333b3"  # (beamer's default title colour; the author is black)
BLACK = "#000000"


def span(k: int, text: str, x: tuple[float, float], baseline: float, size: float, font: str, color: str) -> RawSpan:
    return {"id": f"p0s{k}", "text": text, "font": font, "size": size, "color": color, "alpha": 255,
            "origin": [x[0], baseline], "bbox": [x[0], baseline - 0.78 * size, x[1], baseline + 0.22 * size],
            "dir": [1.0, -0.0], "smallcaps": False}


def first_slide(title: str, spans: list[RawSpan]) -> list[TextElement]:
    """The text boxes of the first page of a deck titled `title` (the PDF's metadata) showing
    `spans`, with a second frame after it."""
    body = [span(0, "Running", (40.0, 80.0), 120.0, 10.909, "CMR10", BLACK),
            span(1, "text", (83.0, 100.0), 120.0, 10.909, "CMR10", BLACK)]
    raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": 2, "title": title},
                   "pages": [{"index": i, "label": str(i + 1), "size": [W, H], "spans": s, "images": [],
                              "drawings": [], "links": [], "frame_label": None}
                             for i, s in enumerate([spans, body])]}
    slide: ir.Slide = slide_of(jobj(deck_json(classify(raw)), "slides", 0))
    out: list[TextElement] = []
    for e in slide["elements"]:
        if e["kind"] == "text":
            out.append(e)
    return out


def serif_title_page(title: str) -> list[TextElement]:
    """08_serif's title page in a deck titled `title`."""
    return first_slide(title, [span(0, "Serif", (150.11, 177.79), 100.51, 14.346, "CMR12", TITLE),
                               span(1, "Deck", (182.47, 212.68), 100.51, 14.346, "CMR12", TITLE),
                               span(2, "Tester", (166.68, 196.13), 135.81, 10.909, "CMR10", BLACK)])


def words(e: TextElement) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for p in e["paragraphs"]]


def test_the_author_under_a_title_with_no_subtitle_is_no_part_of_the_title():
    texts = serif_title_page("Serif Deck")
    assert [(e["role"], words(e)) for e in texts] == [("title", ["Serif Deck"]), ("body", ["Tester"])]


def test_a_subtitle_the_title_names_still_joins_the_titles_box():
    """(beamer writes the metadata title as "Title - Subtitle": the line under the title is
    the rest of it)"""
    (box,) = serif_title_page("Serif Deck - Tester")
    assert box["role"] == "title" and words(box) == ["Serif Deck", "Tester"]


def test_a_titles_second_line_the_metadata_leaves_out_stays_in_the_title():
    """`\\title{Graph Neural Networks\\texorpdfstring{\\\\[2ex] \\small Lecture 3 of the course}{}}`:
    the metadata title is the first line, the \\small line under it is the title's still, in its
    colour and face (codereview17's tex2pdf.pdf); the black author under it is not."""
    line = [(113.28, 148.51, "Graph"), (153.19, 191.25, "Neural"), (195.94, 249.43, "Networks")]
    second = [(133.17, 163.96, "Lecture"), (167.28, 172.26, "3"), (175.59, 183.61, "of"), (186.93, 200.09, "the"),
              (203.4, 229.59, "course")]
    spans = [span(k, w, (x0, x1), 89.47, 14.346, "CMSS12", TITLE) for k, (x0, x1, w) in enumerate(line)]
    spans += [span(3 + k, w, (x0, x1), 114.18, 9.963, "CMSS10", TITLE) for k, (x0, x1, w) in enumerate(second)]
    spans += [span(8, "Ada", (151.13, 169.26), 149.6, 10.909, "CMSS10", BLACK),
              span(9, "Lovelace", (172.89, 211.64), 149.6, 10.909, "CMSS10", BLACK)]
    texts = first_slide("Graph Neural Networks", spans)
    assert [(e["role"], words(e)) for e in texts] == [
        ("title", ["Graph Neural Networks", "Lecture 3 of the course"]), ("body", ["Ada Lovelace"])]
