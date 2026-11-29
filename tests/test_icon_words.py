"""Inline icons among words, on pages taken from pdflatex PDFs (fontawesome5 in beamer's default
theme; the geometry of review reproducers, trimmed to what matters):

- an icon before a phone number in the middle of a line (`\\faEnvelope\\ dana@example.org \\quad
  \\faPhone\\ +1 555 0100`): the number's digits are mathish, and with the icon's tofu they were
  one complex formula, the number a picture with the icon (`formula_holes`). An icon is a hole
  of its own and the number words; so with one word before it ("Tel. \\faPhone\\ +1 555 0100"),
  which read as a display and became one picture, its word with it.
- an `\\item[\\faUser]` list whose labels are right-aligned: the wider \\faUsers starts 2.6 pt left
  of the list's box, and the list came apart into two boxes there (`joins_box`, `labels_flush`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
SCRIPT = 7.97
ICON = "FontAwesome5Free-Solid"
TOFU = "�"
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)."""


def page(words: list[Word]) -> RawPage:
    spans: list[RawSpan] = [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
                             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
                            for i, (text, font, size, x0, x1, top, base) in enumerate(words)]
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": [],
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]).strip() for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def holes(slide: ir.Slide, words: list[Word]) -> list[list[str]]:
    """What each hole's picture holds, by its spans' texts."""
    return [[words[int(s[len("p0s"):])][0] for s in e["spans"]] for e in slide["elements"]
            if e["kind"] == "image" and e["role"] == "math"]


def test_a_phone_number_after_a_mid_line_icon_stays_words():
    # \faEnvelope\ dana@example.org \quad \faPhone\ +1 555 0100 (the first icon its bullet)
    words: list[Word] = [(TOFU, ICON, BODY, 28.35, 39.26, 77.62, 87.16), ("dana@example.org", "CMSS10", BODY, 42.89, 126.07, 78.64, 87.16),
                         (TOFU, ICON, BODY, 140.71, 151.65, 77.62, 87.16), ("+1", "CMSS10", BODY, 155.26, 169.19, 78.64, 87.16),
                         ("555", "CMSS10", BODY, 172.82, 189.18, 78.64, 87.16), ("0100", "CMSS10", BODY, 192.83, 214.65, 78.64, 87.16)]
    slide = classify_page(page(words), BODY)
    assert holes(slide, words) == [[TOFU]]  # was the icon and "+1", "555", "0100": one picture
    assert any("+1 555 0100" in t for t in texts(slide))
    assert slide["left_in_background"] == []


def test_a_phone_number_after_one_word_and_an_icon_stays_words():
    # Tel. \faPhone\ +1 555 0100: one word, and the line read as a display, one picture
    words: list[Word] = [("Tel.", "CMSS10", BODY, 28.35, 45.32, 79.25, 87.78), (TOFU, ICON, BODY, 50.19, 61.14, 78.23, 87.78),
                         ("+1", "CMSS10", BODY, 64.74, 78.67, 79.25, 87.78), ("555", "CMSS10", BODY, 82.3, 98.67, 79.25, 87.78),
                         ("0100", "CMSS10", BODY, 102.31, 124.13, 79.25, 87.78)]
    slide = classify_page(page(words), BODY)
    assert holes(slide, words) == [[TOFU]]
    assert any(t.startswith("Tel.") and t.endswith("+1 555 0100") for t in texts(slide))
    assert not any(e["kind"] == "image" and e["role"] != "math" for e in slide["elements"])


def test_icons_before_numbers_in_prose_are_holes_alone():
    # the guard: Our repository has \faStar\ 4.5 rating and \faUsers\ 120 contributors so far.
    words: list[Word] = [("Our", "CMSS10", BODY, 28.35, 45.72, 109.48, 118.01), ("repository", "CMSS10", BODY, 49.36, 93.92, 109.48, 118.01),
                         ("has", "CMSS10", BODY, 97.56, 112.61, 109.48, 118.01), ("⋆", ICON, BODY, 116.32, 128.59, 108.47, 118.01),
                         ("4.5", "CMSS10", BODY, 132.23, 146.16, 109.48, 118.01), ("rating", "CMSS10", BODY, 149.79, 176.36, 109.48, 118.01),
                         ("and", "CMSS10", BODY, 180.01, 196.49, 109.48, 118.01), (TOFU, ICON, BODY, 200.2, 213.83, 108.47, 118.01),
                         ("120", "CMSS10", BODY, 217.47, 233.83, 109.48, 118.01), ("contributors", "CMSS10", BODY, 237.46, 291.89, 109.48, 118.01),
                         ("so", "CMSS10", BODY, 295.53, 305.17, 109.48, 118.01), ("far.", "CMSS10", BODY, 308.8, 323.8, 109.48, 118.01)]
    slide = classify_page(page(words), BODY)
    assert sorted(holes(slide, words)) == [["⋆"], [TOFU]]
    [text] = texts(slide)
    assert "4.5 rating and" in text and "120 contributors so far." in text


def test_a_formula_after_an_icon_is_still_a_formula():
    # the guard: We get \faStar\ $x^{2}_{i} + 10$ points. - the formula with its digits is a hole
    # (beside the icon's, the two one picture); "points." stays words
    words: list[Word] = [("We", "CMSS10", BODY, 28.35, 43.18, 130.26, 138.79), ("get", "CMSS10", BODY, 46.83, 61.06, 130.26, 138.79),
                         ("⋆", ICON, BODY, 64.71, 76.98, 129.24, 138.79), ("x", "CMSSI10", BODY, 80.62, 85.65, 130.26, 138.79),
                         ("2", "CMSS8", SCRIPT, 86.65, 90.88, 128.6, 134.83), ("i", "CMSSI8", SCRIPT, 85.65, 87.67, 135.8, 142.03),
                         ("+ 10", "CMSS10", BODY, 93.81, 115.61, 130.26, 138.79), ("points.", "CMSS10", BODY, 119.26, 150.0, 130.26, 138.79)]
    slide = classify_page(page(words), BODY)
    held = [t for h in holes(slide, words) for t in h]
    assert {"x", "2", "i", "+ 10"} <= set(held)
    assert "points." not in held
    assert any(t.endswith("points.") for t in texts(slide))


def test_digits_in_a_simple_formula_stay_runs():
    # the guard: The value $x^2 + 1$ grows with $n_k^2$ quickly. - x² + 1 is runs, n²ₖ a hole
    words: list[Word] = [("The", "CMSS10", BODY, 28.35, 46.24, 104.75, 113.28), ("value", "CMSS10", BODY, 49.87, 73.2, 104.75, 113.28),
                         ("x", "CMSSI10", BODY, 76.89, 81.92, 104.75, 113.28), ("2", "CMSS8", SCRIPT, 82.92, 87.16, 103.09, 109.32),
                         ("+ 1", "CMSS10", BODY, 90.08, 106.43, 104.75, 113.28), ("grows", "CMSS10", BODY, 110.08, 136.03, 104.75, 113.28),
                         ("with", "CMSS10", BODY, 139.66, 159.28, 104.75, 113.28), ("n", "CMSSI10", BODY, 162.96, 168.59, 104.75, 113.28),
                         ("2", "CMSS8", SCRIPT, 168.79, 173.02, 103.09, 109.32), ("k", "CMSSI8", SCRIPT, 168.59, 172.73, 110.37, 116.6),
                         ("quickly.", "CMSS10", BODY, 177.52, 211.29, 104.75, 113.28)]
    slide = classify_page(page(words), BODY)
    assert [sorted(h) for h in holes(slide, words)] == [["2", "k", "n"]]
    [text] = texts(slide)
    assert text.startswith("The value x2") and "grows with" in text


def icon_list(words_x0: list[float], icons: list[tuple[float, float]]) -> list[Word]:
    """\\item[\\faUser] Dana --- field lead / \\item[\\faUsers] Three students from the lab /
    \\item[\\faMapMarker*] Sites in Kenya and Peru / \\item[\\faCalendar] Next visit: June: each
    item's (icon x0, x1) and the x0 its words start at."""
    items = [["Dana", "—", "field", "lead"], ["Three", "students", "from", "the", "lab"],
             ["Sites", "in", "Kenya", "and", "Peru"], ["Next", "visit:", "June"]]
    tops = [99.72, 116.26, 132.8, 149.34]
    words: list[Word] = []
    for ws, x0, (i0, i1), top in zip(items, words_x0, icons, tops):
        base = top + 9.55
        words.append((TOFU, ICON, BODY, i0, i1, top, base))
        x = x0
        for w in ws:
            words.append((w, "CMSS10", BODY, x, x + 5.0 * len(w), top + 1.02, base))
            x += 5.0 * len(w) + 3.64
    return words


def test_an_icon_list_whose_labels_end_together_is_one_box():
    # \faUsers is wider: 31.07 where \faUser starts at 35.17, the labels all end at 44.71
    words = icon_list([50.17] * 4, [(35.17, 44.71), (31.07, 44.71), (36.53, 44.71), (35.17, 44.71)])
    slide = classify_page(page(words), BODY)
    [box] = [e for e in slide["elements"] if e["kind"] == "text"]
    assert [p["runs"][0]["text"].split()[0] for p in box["paragraphs"]] == ["Dana", "Three", "Sites", "Next"]


def test_an_outdented_item_is_still_its_own_box():
    # the guard: an item whose label and words both start 6 pt left of the list's is not the list's
    words = icon_list([50.17, 44.17, 50.17, 50.17], [(35.17, 44.71), (25.07, 38.71), (36.53, 44.71), (35.17, 44.71)])
    slide = classify_page(page(words), BODY)
    assert len([e for e in slide["elements"] if e["kind"] == "text"]) > 1


def test_an_enumerate_under_an_itemize_is_its_own_box():
    # the guard: \begin{itemize} two ▶ items \end{itemize} \begin{enumerate} from 10: the labels
    # all end at 44.70 and the words start at 50.17, but numbered labels under unnumbered ones
    # are another list (in one box the level code set the ▶ items a level in)
    words: list[Word] = []
    for k, (label, font, x0, text) in enumerate([("▶", "MSAM10", 36.23, "First point"), ("▶", "MSAM10", 36.23, "Second point"),
                                                 ("10.", "CMSS10", 31.98, "Tenth step"), ("11.", "CMSS10", 31.98, "Eleventh step")]):
        top = 99.72 + 16.54 * k
        base = top + 9.55
        words.append((label, font, BODY, x0, 44.70, top + (0 if font == "MSAM10" else 1.02), base))
        x = 50.17
        for w in text.split():
            words.append((w, "CMSS10", BODY, x, x + 5.0 * len(w), top + 1.02, base))
            x += 5.0 * len(w) + 3.64
    slide = classify_page(page(words), BODY)
    boxes = [[p["runs"][0]["text"].split()[0] for p in e["paragraphs"]] for e in slide["elements"] if e["kind"] == "text"]
    assert ["First", "Second"] in boxes
