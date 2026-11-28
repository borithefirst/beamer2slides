"""A box-and-arrow diagram set right under a paragraph (beamer's default spacing, no \\vspace)
became one overlay picture anchored to the paragraph, none of its words editable: the top
corners of its boxes lie 0.9 pt under the descenders of the line above, within `near_words`'
third of an em, so `overlay` took them for strokes meeting the words (`labelled_boxes`). The
page is the second frame of the reproducer (pdflatex, 2 boxes of 2 cm x 1 cm and an arrow under
"The model feeds a filter."); a callout's arrow ending at a word still makes an overlay."""

from beamer2slides import ir
from beamer2slides.classify import PageClassifier
from beamer2slides.raw_types import PathItem, RawDrawing

from .test_wrapped_marks_and_tips import BODY, drawing, page, spans

SENTENCE = [("The", "CMSS10", 28.35, 46.24, 108.64, 117.16), ("model", "CMSS10", 49.87, 77.36, 108.64, 117.16),
            ("feeds", "CMSS10", 81.0, 103.83, 108.64, 117.16), ("a", "CMSS10", 107.46, 112.7, 108.64, 117.16),
            ("filter.", "CMSS10", 116.33, 140.3, 108.64, 117.16)]


def box(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return drawing(k, "s", [("re", [[x0, y0], [x1, y1]])], None, 0.4)


def arrow(k: int, x0: float, x1: float, y: float) -> list[RawDrawing]:
    """A `->` line and its stroked head (two curves), pointing right or left."""
    s = 1.0 if x1 > x0 else -1.0
    head: list[PathItem] = [("c", [[x1 - 1.49 * s, y - 1.59], [x1 - 1.39 * s, y - 1.0], [x1 - 0.3 * s, y - 0.1], [x1, y]]),
                            ("c", [[x1, y], [x1 - 0.3 * s, y + 0.1], [x1 - 1.39 * s, y + 1.0], [x1 - 1.49 * s, y + 1.6]])]
    return [drawing(k, "s", [("l", [[x0, y], [x1, y]])], None, 0.4), drawing(k + 1, "s", head, None, 0.32)]


def classified(words: list[tuple[str, str, float, float, float, float]], drawings: list[RawDrawing]
               ) -> tuple[ir.Slide, PageClassifier]:
    classifier = PageClassifier(page(spans(SENTENCE + words, BODY), drawings), BODY)
    return classifier.classify(), classifier


def test_a_box_diagram_right_under_a_sentence_is_a_native_diagram_not_an_overlay():
    words = [("Model", "CMSS10", 42.69, 71.07, 127.79, 136.32), ("Filter", "CMSS10", 158.71, 182.61, 127.79, 136.32)]
    slide, _ = classified(words, [box(0, 28.55, 118.36, 85.24, 146.7), box(1, 142.33, 118.36, 199.02, 146.7),
                                  *arrow(2, 85.44, 141.67, 132.53)])
    kinds = [(e["kind"], e.get("overlay")) for e in slide["elements"]]
    assert ("diagram", None) in kinds and not any(e["kind"] == "image" for e in slide["elements"]), kinds
    diagram = next(e for e in slide["elements"] if e["kind"] == "diagram")
    assert [n["shape"] for n in diagram["nodes"]] == ["RECTANGLE", "RECTANGLE"]
    assert [ln["arrow_to"] for ln in diagram["lines"]] == ["OPEN_ARROW"]
    # (and the sentence its own text box)
    assert any(e["kind"] == "text" and "".join(r["text"] for p in e["paragraphs"] for r in p["runs"]).startswith("The model")
               for e in slide["elements"])


def test_a_callout_whose_arrow_ends_at_a_word_is_still_an_overlay_and_says_why():
    # a labelled box right of the sentence, its arrow back to "filter."
    words = [("note", "CMSS10", 214.0, 234.0, 108.0, 116.5)]
    slide, classifier = classified(words, [box(0, 200.0, 102.0, 250.0, 122.0), *arrow(1, 200.0, 141.0, 112.0)])
    overlays = [e for e in slide["elements"] if e["kind"] == "image" and e.get("overlay")]
    assert len(overlays) == 1 and overlays[0].get("anchor"), [e["kind"] for e in slide["elements"]]
    assert "at_words" in [r.reason for r in classifier.diagram_refusals]
