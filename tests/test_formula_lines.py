"""Three ways words with a little math became pictures, on pages taken from pdflatex PDFs (the
geometry of review reproducers, trimmed to what matters):

- a bulleted item or a numbered pseudocode line that is a short formula (`\\item $n = 10$`,
  algpseudocode's "2: while lo ≤ hi do"): beamer's sans math is italic CMSSI, so the line read as
  0.4 or more formula and went into a display picture with its bullet or number (`math_kind`);
- a frame title opening on \\faExclamationTriangle: the icon's 1.17 em advance left 0.28 em, which
  extract read as a space opening the next span, " Risks" starting at the icon's edge; with no
  gap the icon was no bullet and the title a picture of tofu (`detect_bullet`);
- \\neq, \\notin and \\not\\cong in sans math: the slash set over its relation was taken for
  glyphs printed over each other, and the relation's span ("= 0.") went into a hole picture
  (`graphic_holes`); the pieces are one relation (≠, ∉, ≇)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)."""
BLUE = "#3333b3"


def spans(words: list[Word], color: str) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": color, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]


def page(words: list[RawSpan]) -> RawPage:
    for i, s in enumerate(words):
        s["id"] = f"p0s{i}"
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": [],
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[str]:
    return [e["role"] for e in slide["elements"] if e["kind"] == "image"]


def bullet(top: float) -> RawSpan:
    return spans([("▶", "MSAM10", BODY, 36.22, 44.7, top, top + BODY)], BLUE)[0]


def test_an_item_that_is_a_short_formula_stays_a_bulleted_text_item():
    # \item $n = 10$ \item $x \in A$ \item $f(x) = 2x + 1$ \item Learning rate $\eta = 0.01$
    words = [bullet(96.81)] + spans([("n", "CMSSI10", BODY, 50.16, 55.79, 100.44, 108.96),
                                     (" = 10", "CMSS10", BODY, 55.79, 81.44, 100.44, 108.96)], "#000000") + \
        [bullet(113.35)] + spans([("x", "CMSSI10", BODY, 50.16, 55.19, 116.97, 125.5),
                                  ("∈", "CMSY10", BODY, 59.22, 66.49, 116.83, 125.5),
                                  (" A", "CMSSI10", BODY, 66.49, 76.79, 116.97, 125.5)], "#000000") + \
        [bullet(129.88)] + spans([("f", "CMSSI10", BODY, 50.16, 55.87, 133.51, 142.04),
                                  ("(", "CMSS10", BODY, 55.87, 60.1, 133.51, 142.04),
                                  ("x", "CMSSI10", BODY, 60.11, 65.14, 133.51, 142.04),
                                  (") = 2", "CMSS10", BODY, 66.14, 90.37, 133.51, 142.04),
                                  ("x", "CMSSI10", BODY, 90.38, 95.41, 133.51, 142.04),
                                  ("+ 1", "CMSS10", BODY, 98.84, 115.19, 133.51, 142.04)], "#000000") + \
        [bullet(146.42)] + spans([("Learning", "CMSS10", BODY, 50.16, 88.87, 150.05, 158.58),
                                  ("rate", "CMSS10", BODY, 92.5, 110.24, 150.05, 158.58),
                                  ("η", "CMMI10", BODY, 113.95, 119.36, 150.05, 158.58),
                                  ("= 0", "CMSS10", BODY, 122.79, 139.75, 150.05, 158.58),
                                  (".", "CMMI10", BODY, 139.76, 142.78, 150.05, 158.58),
                                  ("01", "CMSS10", BODY, 142.79, 153.7, 150.05, 158.58)], "#000000")
    slide = classify_page(page(words), BODY)
    assert pictures(slide) == []  # the first three items, bullets included, were one math picture
    items = [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"] if p["bullet"]]
    assert ["".join(r["text"] for r in p["runs"]) for p in items][:3] == ["n = 10", "x ∈ A", "f(x) = 2x + 1"]


def test_numbered_pseudocode_lines_stay_text_with_their_labels():
    # algpseudocode [1]: "1: lo ← 1, hi ← n", "2: while lo ≤ hi do", "3: lo ← lo + 1", ...
    words = spans([("1:", "CMSS9", 8.966, 34.27, 41.43, 100.81, 107.82),
                   ("lo", "CMSSI10", BODY, 46.89, 54.94, 99.29, 107.82), ("←", "CMSY10", BODY, 58.7, 69.61, 99.15, 107.82),
                   (" 1,", "CMSS10", BODY, 69.61, 81.12, 99.29, 107.82), ("hi", "CMSSI10", BODY, 84.76, 92.99, 99.29, 107.82),
                   ("←", "CMSY10", BODY, 97.1, 108.01, 99.15, 107.82), (" n", "CMSSI10", BODY, 108.01, 116.67, 99.29, 107.82),
                   ("2:", "CMSS9", 8.966, 34.27, 41.43, 114.36, 121.37),
                   ("while", "CMSSBX10", BODY, 46.89, 72.27, 112.84, 121.37), ("lo", "CMSSI10", BODY, 75.92, 83.97, 112.84, 121.37),
                   ("≤", "CMSY10", BODY, 87.74, 96.21, 112.7, 121.37), (" hi", "CMSSI10", BODY, 96.21, 107.48, 112.84, 121.37),
                   ("do", "CMSSBX10", BODY, 112.19, 124.31, 112.84, 121.37),
                   ("3:", "CMSS9", 8.966, 34.27, 41.43, 127.91, 134.92),
                   ("lo", "CMSSI10", BODY, 63.26, 71.31, 126.39, 134.92), ("←", "CMSY10", BODY, 75.07, 85.98, 126.25, 134.92),
                   (" lo", "CMSSI10", BODY, 85.98, 97.06, 126.39, 134.92), (" + 1", "CMSS10", BODY, 97.06, 116.57, 126.39, 134.92),
                   ("4:", "CMSS9", 8.966, 34.27, 41.43, 141.46, 148.46),
                   ("end", "CMSSBX10", BODY, 46.89, 64.71, 139.94, 148.46), ("while", "CMSSBX10", BODY, 68.34, 93.71, 139.94, 148.46),
                   ("5:", "CMSS9", 8.966, 34.27, 41.43, 155.01, 162.01),
                   ("return", "CMSSBX10", BODY, 46.89, 77.23, 153.49, 162.01), ("lo", "CMSSI10", BODY, 80.88, 88.93, 153.49, 162.01)],
                  "#000000")
    slide = classify_page(page(words), BODY)
    assert pictures(slide) == []  # lines 1-3 were one math picture, numbers included
    said = texts(slide)
    assert "2:\twhile lo ≤ hi do" in said and "3:\tlo ← lo + 1" in said


def test_a_flat_display_formula_is_still_a_picture():
    # the guard the item exemption narrowed: "x = y + z" centred under a paragraph, no bullet
    words = spans([("Then", "CMSS10", BODY, 28.35, 51.88, 100.44, 108.96), ("we", "CMSS10", BODY, 55.52, 68.85, 100.44, 108.96),
                   ("have", "CMSS10", BODY, 72.49, 93.7, 100.44, 108.96),
                   ("x", "CMSSI10", BODY, 160.0, 165.03, 120.44, 128.96), (" = ", "CMSS10", BODY, 165.03, 177.5, 120.44, 128.96),
                   ("y", "CMSSI10", BODY, 177.5, 182.7, 120.44, 128.96), (" + ", "CMSS10", BODY, 182.7, 195.2, 120.44, 128.96),
                   ("z", "CMSSI10", BODY, 195.2, 200.0, 120.44, 128.96)], "#000000")
    slide = classify_page(page(words), BODY)
    assert pictures(slide) == ["math"]


def test_a_title_opening_on_an_icon_set_a_narrow_space_off_keeps_its_words():
    # \frametitle{\faExclamationTriangle\ Risks}: the word space is the first character of " Risks"
    words = spans([("�", "FontAwesome5Free-Solid", 14.346, 8.5, 25.29, 8.5, 21.06),
                   (" Risks", "CMSS12", 14.346, 25.29, 59.24, 9.84, 21.06)], BLUE)
    slide = classify_page(page(words), BODY)
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["icon"]  # was a math picture
    assert texts(slide) == ["Risks"]


def test_negated_relations_in_sans_math_are_one_character_in_the_text():
    # \item Then $A$ is invertible iff $\det A \neq 0$. / If $x \ne y$ then ... /
    # The element $a \notin S$ ... / We assume ... and $G \not\cong H$.
    black = "#000000"
    words = [bullet(96.56)] + spans([("Then", "CMSS10", BODY, 50.16, 73.69, 100.19, 108.71),
                                     ("A", "CMSSI10", BODY, 77.35, 84.61, 100.19, 108.71),
                                     ("is", "CMSS10", BODY, 88.26, 95.03, 100.19, 108.71),
                                     ("invertible", "CMSS10", BODY, 98.66, 140.09, 100.19, 108.71),
                                     ("iff det", "CMSS10", BODY, 143.73, 170.73, 100.19, 108.71),
                                     (" A", "CMSSI10", BODY, 170.73, 179.92, 100.19, 108.71),
                                     (" ̸", "CMSY10", BODY, 179.92, 182.95, 100.05, 108.71),
                                     (" = 0.", "CMSS10", BODY, 179.92, 202.94, 100.19, 108.71)], black) + \
        [bullet(113.1)] + spans([("If", "CMSS10", BODY, 50.16, 56.51, 116.73, 125.25),
                                 ("x", "CMSSI10", BODY, 60.16, 65.19, 116.73, 125.25),
                                 ("̸", "CMSY10", BODY, 69.23, 76.19, 116.58, 125.25),
                                 ("=", "CMSS10", BODY, 69.23, 77.7, 116.73, 125.25),
                                 (" y", "CMSSI10", BODY, 77.7, 85.77, 116.73, 125.25),
                                 ("then", "CMSS10", BODY, 90.59, 110.63, 116.73, 125.25)], black) + \
        [bullet(129.63)] + spans([("The", "CMSS10", BODY, 50.16, 68.06, 133.26, 141.79),
                                  ("element", "CMSS10", BODY, 71.69, 107.05, 133.26, 141.79),
                                  ("a", "CMSSI10", BODY, 110.74, 115.98, 133.26, 141.79),
                                  ("/", "CMMI10", BODY, 120.33, 125.79, 133.26, 141.79),
                                  ("∈", "CMSY10", BODY, 119.12, 126.39, 133.12, 141.79),
                                  (" S", "CMSSI10", BODY, 126.39, 135.48, 133.26, 141.79),
                                  ("and", "CMSS10", BODY, 140.12, 156.62, 133.26, 141.79)], black) + \
        [bullet(146.17)] + spans([("We", "CMSS10", BODY, 50.16, 65.0, 149.8, 158.33),
                                  ("assume", "CMSS10", BODY, 68.65, 101.37, 149.8, 158.33),
                                  ("G", "CMSSI10", BODY, 105.04, 112.31, 149.8, 158.33),
                                  ("̸", "CMSY10", BODY, 116.65, 123.61, 149.66, 158.33),
                                  ("∼", "CMSY10", BODY, 116.65, 125.13, 146.62, 155.29),
                                  ("=", "CMSS10", BODY, 116.65, 125.13, 150.3, 158.83),
                                  (" H", "CMSSI10", BODY, 125.13, 135.89, 149.8, 158.83),
                                  (".", "CMSS10", BODY, 136.78, 139.8, 149.8, 158.33)], black)
    slide = classify_page(page(words), BODY)
    assert pictures(slide) == []  # " ̸ = 0.", " ̸=", "∈ /" and " ̸∼=" were hole pictures
    said = [t.replace(" ", " ").replace("\xa0", " ") for t in texts(slide)]
    assert said == ["Then A is invertible iff det A ≠ 0.", "If x ≠ y then", "The element a ∉ S and", "We assume G ≇ H."]


def test_glyphs_printed_over_each_other_are_still_one_picture():
    # the guard the negation exemption narrowed: \textcircled{1} in a sentence, a circle over a digit
    words = spans([("Press", "CMSS10", BODY, 28.35, 53.2, 100.44, 108.96), ("key", "CMSS10", BODY, 56.84, 72.6, 100.44, 108.96),
                   ("○", "CMSY10", BODY, 76.24, 87.15, 100.3, 108.96), ("1", "CMSS8", 7.97, 79.5, 83.9, 103.0, 108.96),
                   ("to", "CMSS10", BODY, 90.79, 99.9, 100.44, 108.96), ("start", "CMSS10", BODY, 103.54, 125.0, 100.44, 108.96)],
                  "#000000")
    slide = classify_page(page(words), BODY)
    assert len(pictures(slide)) == 1 and "○" not in " ".join(texts(slide))
