"""Three ways ordinary words or a plain flowchart became pictures, on pages taken from pdflatex
PDFs (the geometry of the reproducers in a v0.15.0 bug report, trimmed to what matters):

- a heading opening on an inline icon (\\faUserPlus) whose last word TeX wrapped under the icon:
  the word was taken for the icon's figure label and left in the background, and the card's
  panel with it (`assign_reasons`, `wrapped_end`);
- an OT1 underscore (\\_, a drawn rule) on a line with another line wrapped under it: the next
  line's words were read as set under a bar, the rule became a fraction bar and the item a
  formula picture (`underscores`);
- a 3 mm Stealth head on a thick line, 6.04 pt across: over `TIP_SIZE`, a shape of no kind,
  and the whole flowchart a picture (`head_on`)."""

from beamer2slides import ir
from beamer2slides.classify import Rect, classify_page
from beamer2slides.classify_figures import head_on
from beamer2slides.ir import DiagramLine
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

W, H = 453.54, 255.12
BODY = 10.909
Word = tuple[str, str, float, float, float, float]
"""(text, font, x0, x1, top, baseline) at size BODY unless the font says otherwise."""


def spans(words: list[Word], size: float) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, x0, x1, top, base) in enumerate(words)]


def drawing(k: int, kind: DrawingType, path: list[PathItem], fill: str | None, width: float | None) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": fill,
            "stroke": None if kind == "f" else "#000000", "width": width, "fill_opacity": 1.0,
            "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def rounded(x0: float, y0: float, x1: float, y1: float, r: float) -> list[PathItem]:
    """TikZ's rounded corners: a side, then the corner's quarter circle, round the box."""
    k = 0.5523 * r
    return [("l", [[x1 - r, y0], [x0 + r, y0]]), ("c", [[x0 + r, y0], [x0 + r - k, y0], [x0, y0 + r - k], [x0, y0 + r]]),
            ("l", [[x0, y0 + r], [x0, y1 - r]]), ("c", [[x0, y1 - r], [x0, y1 - r + k], [x0 + r - k, y1], [x0 + r, y1]]),
            ("l", [[x0 + r, y1], [x1 - r, y1]]), ("c", [[x1 - r, y1], [x1 - r + k, y1], [x1, y1 - r + k], [x1, y1 - r]]),
            ("l", [[x1, y1 - r], [x1, y0 + r]]), ("c", [[x1, y0 + r], [x1, y0 + r - k], [x1 - r + k, y0], [x1 - r, y0]])]


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def test_a_word_wrapped_under_an_inline_icon_stays_text_and_its_card_a_panel():
    # \textbf{\faUserPlus\ alice@ --- Why It Matters} in a tcolorbox 0.36\textwidth wide
    heading = spans([("", "FontAwesome5Free-Solid", 42.52, 56.16, 109.61, 119.15),
                     ("alice@", "CMSSBX10", 63.09, 93.28, 110.63, 119.15),
                     ("—", "CMSSBX10", 100.22, 112.22, 110.63, 119.15),
                     ("Why", "CMSSBX10", 119.15, 142.05, 110.63, 119.15),
                     ("It", "CMSSBX10", 148.99, 157.0, 110.63, 119.15),
                     ("Matters", "CMSSBX10", 42.52, 81.95, 124.18, 132.7)], BODY)
    item = spans([("Follow-up", "CMSS10", 64.34, 104.57, 142.85, 150.64), ("action", "CMSS10", 107.88, 133.18, 142.85, 150.64),
                  ("item", "CMSS10", 136.5, 154.8, 142.85, 150.64)], 9.963)
    for i, s in enumerate(item):
        s["id"] = f"p0s{len(heading) + i}"
    card = rounded(28.35, 101.1, 171.21, 161.08, 2.83)
    slide = classify_page(page(heading + item, [drawing(0, "f", card, "#f2f2f2", None),
                                               drawing(1, "f", card, "#f2f2f2", None)]), 9.963)
    assert slide["left_in_background"] == []  # "Matters" was there, as the icon's figure label
    assert "Matters" in texts(slide)
    assert any(e["kind"] == "shape" and e["role"] == "panel" for e in slide["elements"])


def underscore(k: int, x0: float, x1: float, y: float) -> RawDrawing:
    return drawing(k, "s", [("l", [[x0, y], [x1, y]])], None, 0.4)


def test_an_underscore_above_a_wrapped_line_is_a_character_not_a_fraction_bar():
    # \item Direct check: \texttt{PERMISSION\_DENIED} (caller cannot act as service), and
    # \texttt{arbiter\_types.proto} with "codes (beyond" wrapped under it, in a 0.45\textwidth minipage
    words = spans([("Direct", "CMSS10", 50.17, 77.98, 75.94, 84.46), ("check:", "CMSS10", 81.62, 110.12, 75.94, 84.46),
                   ("PERMISSION", "CMTT10", 50.17, 107.44, 90.01, 98.01), ("DENIED", "CMTT10", 111.56, 145.92, 90.01, 98.01),
                   ("(caller", "CMSS10", 149.56, 177.63, 89.49, 98.01),
                   ("cannot", "CMSS10", 50.17, 80.9, 103.04, 111.56), ("act", "CMSS10", 84.53, 98.55, 103.04, 111.56),
                   ("as", "CMSS10", 102.19, 111.61, 103.04, 111.56), ("service)", "CMSS10", 115.24, 149.53, 103.04, 111.56),
                   ("Triage", "CMSS10", 50.17, 78.53, 119.58, 128.1), ("across", "CMSS10", 82.16, 109.77, 119.58, 128.1),
                   ("arbiter", "CMTT10", 50.17, 90.26, 133.65, 141.65), ("types.proto", "CMTT10", 94.38, 157.38, 133.65, 141.65),
                   ("error", "CMSS10", 161.01, 182.17, 133.12, 141.65),
                   ("codes", "CMSS10", 50.17, 75.42, 146.67, 155.2), ("(beyond", "CMSS10", 79.05, 115.5, 146.67, 155.2),
                   ("ACL", "CMTT10", 50.17, 67.35, 160.75, 168.75), ("SERVING", "CMTT10", 71.47, 111.56, 160.75, 168.75),
                   ("ERROR", "CMTT10", 115.68, 144.32, 160.75, 168.75), (")", "CMSS10", 144.32, 148.55, 160.22, 168.75)], BODY)
    rules = [underscore(0, 108.12, 111.56, 97.82), underscore(1, 90.94, 94.38, 141.45),
             underscore(2, 68.03, 71.47, 168.55), underscore(3, 112.25, 115.68, 168.55)]
    slide = classify_page(page(words, rules), BODY)
    assert [e for e in slide["elements"] if e["kind"] == "image"] == []  # both were formula pictures
    said = " ".join(texts(slide))
    assert "PERMISSION_DENIED" in said and "arbiter_types.proto" in said and "ACL_SERVING_ERROR" in said


def dunder_item(beside_words: bool) -> RawPage:
    # \item Every class gets \texttt{\_\_init\_\_} and \texttt{\_\_repr\_\_}: each \_\_ is two
    # rules 0.69 pt apart, the outer one 4.38 pt (0.40 em) from "gets" or touching only its twin
    words = spans([("▶", "MSAM10", 36.22, 44.7, 116.53, 127.44), ("Every", "CMSS10", 50.16, 75.3, 120.16, 128.69),
                   ("class", "CMSS10", 78.93, 99.97, 120.16, 128.69), ("gets", "CMSS10", 103.61, 122.02, 120.16, 128.69),
                   ("init", "CMTT10", 133.96, 156.87, 120.69, 128.69), ("and", "CMSS10", 168.75, 185.24, 120.16, 128.69),
                   ("repr", "CMTT10", 197.15, 220.06, 120.69, 128.69)], BODY)
    if not beside_words:
        words = words[:4]  # the same rules with no word between or after them
    ends = [(126.4, 129.83), (130.52, 133.96), (157.55, 160.99), (161.68, 165.11),
            (189.59, 193.03), (193.71, 197.15), (220.74, 224.18), (224.87, 228.3)]
    return page(words, [underscore(k, x0, x1, 128.49) for k, (x0, x1) in enumerate(ends)])


def test_a_doubled_underscore_is_two_characters_not_a_formula():
    slide = classify_page(dunder_item(True), BODY)
    # (the outer rule of each \_\_ had only its twin beside it: the item was one formula picture)
    assert [e for e in slide["elements"] if e["kind"] == "image"] == []
    assert "__init__" in " ".join(texts(slide)) and "__repr__" in " ".join(texts(slide))
    assert slide["left_in_background"] == []


def test_short_rules_beside_no_glyph_are_no_underscores():
    # the guard of the chain: rules join an underscore beside a glyph, never only each other
    slide = classify_page(dunder_item(False), BODY)
    assert "_" not in " ".join(texts(slide))


def test_an_overbar_with_its_letter_under_it_is_no_underscore():
    # the guard the underscore fix narrowed: a rule with a letter set right under it is a bar
    words = spans([("x", "CMMI10", 50.0, 55.6, 92.0, 100.0), ("y", "CMMI10", 56.0, 61.4, 92.0, 100.0)], BODY)
    bar = underscore(0, 50.4, 54.0, 94.3)  # \overline{x}, level with a raised y's baseline
    words[1]["origin"], words[1]["bbox"] = [56.0, 94.3], [56.0, 86.3, 61.4, 97.2]
    slide = classify_page(page(words, [bar]), BODY)
    assert "_" not in " ".join(texts(slide))


def stealth(k: int, x: float, y: float) -> RawDrawing:
    """arrows.meta's Stealth[length=3mm, width=2.2mm] on a thick line, its point at (x, y)."""
    return drawing(k, "fs", [("l", [[x, y], [x - 6.04, y - 2.23]]), ("l", [[x - 6.04, y - 2.23], [x - 4.05, y]]),
                             ("l", [[x - 4.05, y], [x - 6.04, y + 2.23]]), ("l", [[x - 6.04, y + 2.23], [x, y]])],
                   "#000000", 0.8)


def test_a_flowchart_with_three_millimetre_stealth_heads_is_a_native_diagram():
    words = spans([("Input", "CMSS10", 50.62, 74.47, 105.31, 113.83), ("Merger", "CMSS10", 38.23, 70.36, 118.86, 127.38),
                   ("CL", "CMSS10", 73.99, 86.85, 118.86, 127.38),
                   ("Lookup", "CMSS10", 148.14, 181.84, 106.37, 114.9), ("Zammbook", "CMSS10", 139.14, 190.84, 119.92, 128.44),
                   ("Output", "CMSS10", 251.04, 283.84, 106.37, 114.9), ("Client", "CMSS10", 245.89, 272.46, 119.92, 128.44),
                   ("CL", "CMSS10", 276.09, 288.95, 119.92, 128.44)], BODY)
    boxes = [drawing(k, "s", rounded(x, 102.29, x + 68.04, 133.47, 3.99), None, 0.4)
             for k, x in enumerate((28.54, 130.99, 233.44))]
    arrows = [drawing(3, "s", [("l", [[96.78, 117.88], [125.39, 117.88]])], None, 0.8), stealth(4, 129.63, 117.88),
              drawing(5, "s", [("l", [[199.22, 117.88], [227.83, 117.88]])], None, 0.8), stealth(6, 232.08, 117.88)]
    slide = classify_page(page(words, boxes + arrows), BODY)
    diagrams = [e for e in slide["elements"] if e["kind"] == "diagram"]
    assert len(diagrams) == 1, slide.get("diagram_refusals")
    assert [ln.get("arrow_to") for ln in diagrams[0]["lines"]] == ["STEALTH_ARROW", "STEALTH_ARROW"]


def test_a_head_over_tip_size_is_a_tip_only_on_the_end_of_the_line_drawn_before_it():
    shaft: DiagramLine = {"from": [96.78, 117.88], "to": [125.39, 117.88], "stroke": "#000000", "width": 0.8,
                          "arrow_from": None, "arrow_to": None}

    def at_end(d: RawDrawing) -> bool:
        path = d["path"] or []
        return head_on(4, path, Rect.of(d["bbox"]), [shaft], {id(shaft): 3}) == "end"
    assert at_end(stealth(0, 129.63, 117.88))
    assert not at_end(stealth(0, 160.0, 117.88))  # on no line's end
    triangle = drawing(0, "f", [("l", [[129.63, 117.88], [121.6, 113.9]]), ("l", [[121.6, 113.9], [121.6, 121.9]]),
                                ("l", [[121.6, 121.9], [129.63, 117.88]])], "#000000", None)
    assert at_end(triangle)  # a latex head grown with its line (-latex ultra thick is 7.6 pt)
    big = drawing(0, "fs", [(op, [[129.63 + 2.5 * (x - 129.63), 117.88 + 2.5 * (y - 117.88)] for x, y in pts])
                            for op, pts in stealth(0, 129.63, 117.88)["path"] or []], "#000000", 0.8)
    assert not at_end(big)  # 15 pt across: a shape, not a head
