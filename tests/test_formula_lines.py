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
  (`graphic_holes`); the pieces are one relation (≠, ∉, ≇).

And a German date opening a line ("3. März 2027", "12. Juni 2027"): its day was a list number,
set off by a word space where enumerate's labels are 0.5 em off (`detect_bullet`, ENUM_SEP_EM)."""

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


def labels(slide: ir.Slide) -> list[str]:
    """Each paragraph's bullet or hanging label: '' for none."""
    return [(p["bullet"] or {}).get("text", "") + ("\t" if any("\t" in r["text"] for r in p["runs"]) else "")
            for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


def test_a_date_opening_a_line_is_no_list_number():
    # "\centering 12. Juni 2027" (TeX's sentence space, 0.445 em) and "2. Auflage erscheint bald."
    words = spans([("Der", "CMSS10", BODY, 10.91, 27.35, 95.83, 104.35), ("Vortrag", "CMSS10", BODY, 30.98, 65.17, 95.83, 104.35),
                   ("findet", "CMSS10", BODY, 68.8, 94.69, 95.83, 104.35), ("statt:", "CMSS10", BODY, 98.32, 122.57, 95.83, 104.35),
                   ("12.", "CMSS10", BODY, 149.78, 163.71, 121.33, 129.86), ("Juni", "CMSS10", BODY, 168.56, 187.56, 121.33, 129.86),
                   ("2027", "CMSS10", BODY, 191.2, 213.02, 121.33, 129.86),
                   ("2.", "CMSS10", BODY, 10.91, 19.39, 146.84, 155.36), ("Auflage", "CMSS10", BODY, 24.23, 58.51, 146.84, 155.36),
                   ("erscheint", "CMSS10", BODY, 62.15, 102.37, 146.84, 155.36), ("bald.", "CMSS10", BODY, 106.0, 128.12, 146.84, 155.36),
                   # \date{3.~März 2027} on the title page: a tie, 0.333 em
                   ("3.", "CMSS10", BODY, 151.0, 159.48, 162.8, 171.32), ("März", "CMSS10", BODY, 163.11, 186.34, 162.8, 171.32),
                   ("2027", "CMSS10", BODY, 189.99, 211.8, 162.8, 171.32)], "#000000")
    slide = classify_page(page(words), BODY)
    assert labels(slide) == ["", "", "", ""]  # each date or sentence was a list number with a tab
    said = [t.replace(" ", "") for t in texts(slide)]
    assert "12. Juni 2027" in said and "2. Auflage erscheint bald." in said and "3. März 2027" in said


def test_list_numbers_set_off_by_labelsep_or_by_hand_are_still_labels():
    # the guard the date fix narrowed: enumerate's labels 0.5 em off their items, and a list
    # typed by hand ("1. Ship it" over "2. Watch it"), its labels a sentence space off
    enumerate = spans([("1.", "CMSS10", BODY, 36.22, 44.7, 102.48, 111.01), ("First", "CMSS10", BODY, 50.16, 70.8, 102.48, 111.01),
                       ("item", "CMSS10", BODY, 74.43, 94.47, 102.48, 111.01),
                       ("2.", "CMSS10", BODY, 36.22, 44.7, 119.02, 127.54), ("Second", "CMSS10", BODY, 50.16, 82.61, 119.02, 127.54),
                       ("item", "CMSS10", BODY, 86.24, 106.28, 119.02, 127.54)], BLUE)
    by_hand = spans([("1.", "CMSS10", BODY, 28.35, 36.82, 160.0, 168.52), ("Ship", "CMSS10", BODY, 41.67, 61.0, 160.0, 168.52),
                     ("it", "CMSS10", BODY, 64.64, 71.0, 160.0, 168.52),
                     ("2.", "CMSS10", BODY, 28.35, 36.82, 176.5, 185.02), ("Watch", "CMSS10", BODY, 41.67, 70.0, 176.5, 185.02),
                     ("it", "CMSS10", BODY, 73.64, 80.0, 176.5, 185.02)], "#000000")
    slide = classify_page(page(enumerate + by_hand), BODY)
    assert all(label for label in labels(slide)) and len(labels(slide)) == 4


def test_a_lone_large_item_keeps_its_number():
    # Intro text above the list for context. {\large \begin{enumerate} \item Only one point here ...}:
    # \labelsep is 5.45 pt whatever the item's size, 0.46 em of \large, under ENUM_SEP_EM of the line
    large = 11.955
    words = spans([("Intro", "CMSS10", BODY, 28.35, 50.11, 111.87, 120.4), ("text", "CMSS10", BODY, 53.74, 71.49, 111.87, 120.4),
                   ("above", "CMSS10", BODY, 75.14, 101.62, 111.87, 120.4), ("the", "CMSS10", BODY, 105.27, 119.68, 111.87, 120.4),
                   ("list.", "CMSS10", BODY, 123.31, 140.0, 111.87, 120.4)], "#000000") + \
        spans([("1.", "CMSS12", large, 35.6, 44.7, 127.99, 137.33)], BLUE) + \
        spans([("Only", "CMSS12", large, 50.15, 72.88, 127.99, 137.33), ("one", "CMSS12", large, 76.79, 93.84, 127.99, 137.33),
               ("point", "CMSS12", large, 97.74, 122.88, 127.99, 137.33), ("here", "CMSS12", large, 126.79, 147.16, 127.99, 137.33),
               # the guard: a \large line opening on a number and a word space (frenchspacing, 0.333 em)
               ("2.", "CMSS12", large, 28.35, 37.65, 160.0, 169.34), ("Auflage", "CMSS12", large, 41.63, 79.0, 160.0, 169.34),
               ("erscheint", "CMSS12", large, 82.98, 127.0, 160.0, 169.34)], "#000000")
    slide = classify_page(page(words), BODY)
    numbered = [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"] if p["bullet"]]
    assert ["".join(r["text"] for r in p["runs"]) for p in numbered] == ["Only one point here"]  # was "1. Only ..."
    assert "2. Auflage erscheint" in [t.replace(" ", "") for t in texts(slide)]


def test_a_date_over_a_small_body_is_no_list_number():
    # the guard too: a Madrid title page alone, \today with babel's ngerman (frenchspacing): the
    # deck's body is its 6 pt footline, and the 10.9 pt date's word space (3.61 pt) is 0.6 em of it
    words = spans([("28.", "SFSS1095", BODY, 137.15, 150.98, 174.68, 183.2),
                   ("November", "SFSS1095", BODY, 154.59, 200.33, 174.68, 183.2),
                   ("2026", "SFSS1095", BODY, 203.94, 225.58, 174.68, 183.2)], "#000000")
    slide = classify_page(page(words), 5.978)
    assert labels(slide) == [""] and texts(slide) == ["28. November 2026"]


def test_an_item_formula_with_a_mark_stacked_on_a_glyph_keeps_that_glyph_in_a_hole():
    # \item $a \overset{!}{=} b$ \item $c \doteq d$ \item $\hat{a} = \tilde{b}$ \item $\bar{x} = \vec{v}$:
    # the item exemption let them through as runs, "a =! b", "c =. d" and a lone combining arrow
    # before its v; the mark and its glyph are a hole, the bullet and the rest stay text
    black = "#000000"
    words = [bullet(84.43)] + spans([("a", "CMSSI10", BODY, 50.16, 55.4, 88.05, 96.58),
                                     ("!", "CMSS8", 7.97, 61.44, 64.12, 84.13, 90.36),
                                     ("=", "CMSS10", BODY, 58.54, 67.02, 88.05, 96.58),
                                     (" b", "CMSSI10", BODY, 67.02, 75.69, 88.05, 96.58)], black) + \
        [bullet(117.5)] + spans([("c", "CMSSI10", BODY, 50.16, 55.01, 121.13, 129.66),
                                 (".", "CMMI10", BODY, 61.68, 64.7, 114.91, 123.44),
                                 ("=", "CMSS10", BODY, 58.95, 67.43, 121.13, 129.66),
                                 (" d", "CMSSI10", BODY, 67.43, 76.1, 121.13, 129.66)], black) + \
        [bullet(150.58)] + spans([("ˆ", "CMSS10", BODY, 50.98, 56.44, 154.21, 162.73),
                                  ("a", "CMSSI10", BODY, 50.16, 55.4, 154.21, 162.73),
                                  (" =", "CMSS10", BODY, 55.4, 67.02, 154.21, 162.73),
                                  ("˜", "CMSS10", BODY, 70.86, 76.32, 151.48, 160.0),
                                  ("b", "CMSSI10", BODY, 70.06, 75.69, 154.21, 162.73)], black) + \
        [bullet(167.12)] + spans([("¯", "CMSS10", BODY, 50.89, 56.34, 170.74, 179.27),
                                  ("x", "CMSSI10", BODY, 50.16, 55.19, 170.74, 179.27),
                                  ("=", "CMSS10", BODY, 59.23, 67.7, 170.74, 179.27),
                                  (" ⃗", "CMMI10", BODY, 67.7, 70.72, 170.74, 179.27),
                                  (" v", "CMSSI10", BODY, 67.7, 75.77, 170.74, 179.27)], black)
    raw = page(words)
    said = {s["id"]: s["text"] for s in raw["spans"]}
    slide = classify_page(raw, BODY)
    held = [sorted(said[sid] for sid in e["spans"]) for e in slide["elements"] if e["kind"] == "image"]
    assert held == [["!", "="], [".", "="], [" v", " ⃗"]]
    items = [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"] if p["bullet"]]
    words_of = ["".join(r["text"] for r in p["runs"] if not r.get("hole")).replace(" ", " ") for p in items]
    assert words_of == ["a  b", "c  d", "â = b̃", "x̄ ="]  # (accents a Latin letter takes stay text)
