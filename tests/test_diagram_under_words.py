"""A box-and-arrow diagram set right under a paragraph (beamer's default spacing, no \\vspace)
became one overlay picture anchored to the paragraph, none of its words editable: the top
corners of its boxes lie 0.9 pt under the descenders of the line above, within `near_words`'
third of an em, so `overlay` took them for strokes meeting the words (`labelled_boxes`). The
page is the second frame of the reproducer (pdflatex, 2 boxes of 2 cm x 1 cm and an arrow under
"The model feeds a filter."); a callout's arrow ending at a word still makes an overlay."""

from beamer2slides import ir
from beamer2slides.classify import PageClassifier, Rect
from beamer2slides.classify_figures import DraftNode
from beamer2slides.raw_types import PathItem, RawDrawing

from .test_wrapped_marks_and_tips import BODY, drawing, page, rounded, spans, texts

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


# tcolorbox's `attach boxed title to top left` (m4_boxedtitle.tex, pdflatex): the box's frame
# colour painted round and its interior over it, 1.41 pt in, and the title in a box of its own
# on the top edge, painted the same way (1.13 pt in), 2 pt above the body's first line.
TITLE = [("Definition", "CMSS10", 46.49, 90.9, 86.83, 95.36)]
BODY_LINES = [("A quantum circuit is a sequence of gates applied to a register", "CMSS10", 43.94, 318.62, 103.34, 111.86),
              ("of", "CMSS10", 43.94, 52.72, 116.89, 125.41), ("qubits.", "CMSS10", 56.35, 86.97, 116.89, 125.41)]


def boxed_title(title_fill: str) -> list[RawDrawing]:
    return [drawing(0, "f", rounded(28.35, 94.36, 334.49, 137.45, 4.25), "#000099", None),
            drawing(1, "f", rounded(29.76, 95.78, 333.07, 136.04, 2.83), "#f2f2ff", None),
            drawing(2, "f", rounded(36.85, 83.1, 100.58, 100.04, 3.26), "#000099", None),
            drawing(3, "f", rounded(37.98, 84.24, 99.45, 98.9, 2.13), title_fill, None)]


def test_a_boxed_title_on_a_tcolorbox_is_one_outlined_node_not_an_overlay_of_its_first_line():
    for fill in ("#000099", "#808080"):  # (its own colback, or tcolorbox's default grey on a green frame)
        words = spans(TITLE + BODY_LINES, BODY)
        words[0]["color"] = "#ffffff"
        classifier = PageClassifier(page(words, boxed_title(fill)), BODY)
        slide = classifier.classify()
        assert not any(e["kind"] == "image" for e in slide["elements"]), [(e["kind"], e.get("overlay")) for e in slide["elements"]]
        assert "at_words" not in [r.reason for r in classifier.diagram_refusals]
        diagram = next(e for e in slide["elements"] if e["kind"] == "diagram")
        [node] = diagram["nodes"]
        assert node["shape"] == "ROUND_RECTANGLE" and node["fill"] == fill and node["stroke"] == "#000099"
        assert node["width"] == 1.13 and [[r["text"] for r in p] for p in node["paragraphs"]] == [["Definition"]]
        assert [round(v, 2) for v in node["bbox"]] == [37.42, 83.67, 100.01, 99.47]  # (the frame's centre line)
        # the box itself as before: a panel outlined in its frame colour, its words native
        [panel] = [e for e in slide["elements"] if e["kind"] == "shape"]
        outline = panel.get("outline")
        assert panel["role"] == "panel" and outline is not None and outline["color"] == "#000099"
        assert "A quantum circuit is a sequence of gates applied to a register of qubits." in texts(slide)


def test_only_a_frame_inset_alike_on_every_side_is_a_nodes_outline():
    def node(x0: float, y0: float, x1: float, y1: float, fill: str) -> DraftNode:
        return DraftNode(rect=Rect(x0, y0, x1, y1), shape="ROUND_RECTANGLE", spans=[], fill=fill, stroke=None,
                         width=None, radius=3.0, dash=None, adjust=None, rotation=None)
    # a drop shadow (a box of grey 2 pt down and right, the card over it): two nodes
    shadow = [node(12.0, 12.0, 82.0, 42.0, "#808080"), node(10.0, 10.0, 80.0, 40.0, "#ffffff")]
    PageClassifier.filled_frames(shadow)
    assert len(shadow) == 2
    # a box on a panel well inside it (a node in a filled group): two nodes
    group = [node(0.0, 0.0, 100.0, 60.0, "#eeeeee"), node(10.0, 10.0, 90.0, 50.0, "#ffffff")]
    PageClassifier.filled_frames(group)
    assert len(group) == 2
    # the frame painted first, the interior over it 0.8 pt in: one outlined node
    framed = [node(10.0, 10.0, 80.0, 40.0, "#000099"), node(10.8, 10.8, 79.2, 39.2, "#ffffff")]
    PageClassifier.filled_frames(framed)
    [one] = framed
    assert (one.fill, one.stroke, one.width, one.rect.as_list()) == ("#ffffff", "#000099", 0.8, [10.4, 10.4, 79.6, 39.6])
