"""Display math under unicode-math (lualatex or xelatex, any OpenType math font): the display ∑, ∫
or \\left( is a larger variant glyph of the math font itself, mapped to the base glyph's
character, not a glyph of an extension font (CMEX) as under pdflatex. Read by its font's name
alone, Latin Modern Math's display ∑ (1 em box, 1.41 em ink) was a text glyph: the display was a
line of body text, its limits stray one-word boxes ('ℒ = ∑ i )) + λ ∑ pe log pe .' and 'N', 'E',
'i=1', 'e=1'), and `\\int_0^1 x^2\\,dx = \\frac13` came apart into '1', '1 | 3' and '∫ x2 dx = | 0'
(hunt ctanthemes-2). A variant is told from its base glyph by its ink (`extract.size_variant`),
a span of its own as tall as its ink, and raw `variant` makes it a big glyph (`big_glyph`).
Pages trimmed from the reproducers' raw.json (lualatex, beamer's default theme)."""

import dataclasses
import json

from beamer2slides import extract, ir
from beamer2slides.classify import classify_page
from beamer2slides.classify_model import Rect, big_glyph, new_span
from beamer2slides.fonts import font_info
from beamer2slides.pdf import Char, char_box
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan, parse_span

from .test_span_joining import Page, Shown

W, H = 362.83, 272.13
BODY = 10.909
LMM = "LatinModernMath-Regular"
Word = tuple[str, str, float, list[float], float]
"""(text, font, size, bbox, baseline)."""


def spans(words: list[Word], variants: set[int]) -> list[RawSpan]:
    """The words as raw spans; those whose index is in `variants` marked as size variants."""
    out: list[RawSpan] = []
    for i, (text, font, size, bbox, base) in enumerate(words):
        span: RawSpan = {"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
                         "origin": [bbox[0], base], "bbox": bbox, "dir": [1.0, 0.0], "smallcaps": False}
        if i in variants:
            span["variant"] = True
        out.append(span)
    return out


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[ir.Element]:
    return [e for e in slide["elements"] if e["kind"] == "image"]


# \[ \mathcal{L} = \sum_{i=1}^{N} \ell(y_i, f(x_i)) + \lambda \sum_{e=1}^{E} p_e \log p_e . \]
# between two lines of prose, Latin Modern Math: each ∑ 10.909 pt, its box its ink (1.41 em)
OBJECTIVE: list[Word] = [
    ("The", "LMSans10-Regular", BODY, [28.35, 90.82, 46.26, 106.78], 103.41),
    ("router", "LMSans10-Regular", BODY, [49.89, 90.82, 77.23, 106.78], 103.41),
    ("minimises", "LMSans10-Regular", BODY, [80.86, 90.82, 124.85, 106.78], 103.41),
    ("ℒ =", LMM, BODY, [95.18, 124.46, 115.09, 135.37], 133.25),
    ("𝑁", LMM, 7.636, [122.55, 114.55, 130.19, 122.19], 120.71),
    ("∑", LMM, BODY, [118.13, 122.73, 133.88, 138.15], 133.25),
    ("𝑖=1", LMM, 7.636, [119.32, 138.9, 132.69, 146.53], 145.05),
    ("ℓ(𝑦", LMM, BODY, [135.7, 124.46, 155.5, 135.37], 133.25),
    ("𝑖", LMM, 7.636, [149.94, 129.79, 153.02, 137.43], 135.95),
    (", 𝑓(𝑥", LMM, BODY, [153.63, 124.46, 175.29, 135.37], 133.25),
    ("𝑖", LMM, 7.636, [175.3, 129.79, 178.38, 137.43], 135.95),
    (")) + 𝜆", LMM, BODY, [178.99, 124.46, 207.17, 135.37], 133.25),
    ("𝐸", LMM, 7.636, [213.67, 114.55, 221.3, 122.19], 120.71),
    ("∑", LMM, BODY, [208.99, 122.73, 224.75, 138.15], 133.25),
    ("𝑒=1", LMM, 7.636, [209.66, 138.9, 224.08, 146.53], 145.05),
    ("𝑝", LMM, BODY, [226.57, 124.46, 232.39, 135.37], 133.25),
    ("𝑒", LMM, 7.636, [232.05, 129.79, 236.19, 137.43], 135.95),
    ("log", "LMRoman10-Regular", BODY, [238.62, 120.96, 252.56, 136.41], 133.25),
    (" 𝑝", LMM, BODY, [252.56, 124.46, 260.21, 135.37], 133.25),
    ("𝑒", LMM, 7.636, [259.87, 129.79, 264.01, 137.43], 135.95),
    (".", LMM, BODY, [264.62, 124.46, 267.65, 135.37], 133.25),
    ("where", "LMSans10-Regular", BODY, [28.35, 152.18, 54.86, 168.14], 164.77),
    ("𝑝", LMM, BODY, [58.49, 155.98, 64.31, 166.89], 164.77),
    ("𝑒", LMM, 7.636, [63.98, 161.31, 68.11, 168.95], 167.47),
    ("is", "LMSans10-Regular", BODY, [72.36, 152.18, 79.14, 168.14], 164.77),
    ("the", "LMSans10-Regular", BODY, [82.78, 152.18, 97.2, 168.14], 164.77),
    ("share", "LMSans10-Regular", BODY, [100.83, 152.18, 124.17, 168.14], 164.77),
    ("of", "LMSans10-Regular", BODY, [127.8, 152.18, 136.59, 168.14], 164.77),
    ("tokens", "LMSans10-Regular", BODY, [140.22, 152.18, 169.31, 168.14], 164.77),
]


def test_a_display_sum_of_an_opentype_math_font_is_one_picture_with_its_limits() -> None:
    slide = classify_page(page(spans(OBJECTIVE, {5, 13}), []), BODY)
    [formula] = pictures(slide)
    assert formula["role"] == "math"
    x0, y0, x1, y1 = formula["bbox"]
    assert x0 <= 95.18 and x1 >= 267.65 and y0 <= 114.55 and y1 >= 146.53   # (both limits, the full stop)
    assert texts(slide) == ["The router minimises", "where pe is the share of tokens"]


def test_without_the_variant_the_display_was_text_and_its_limits_stray_boxes() -> None:
    # (what the page read as before: the ∑ a text glyph, no picture; the guard that the test above
    # stands on `variant`, not on anything else of its page)
    slide = classify_page(page(spans(OBJECTIVE, set()), []), BODY)
    assert "i=1" in texts(slide)  # (and "N", "E", "e=1")


# \[ \int_0^1 x^2 \, dx = \frac{1}{3} \], Latin Modern Math: the ∫ 2.24 em of ink, the fraction's
# bar a 0.44 pt rule
INTEGRAL: list[Word] = [
    ("An", "LMSans10-Regular", BODY, [28.35, 70.72, 41.26, 86.68], 83.31),
    ("integral:", "LMSans10-Regular", BODY, [44.9, 70.72, 82.0, 86.68], 83.31),
    ("∫", LMM, BODY, [148.79, 88.67, 159.69, 113.13], 103.75),
    ("1", LMM, 7.636, [159.69, 85.47, 164.03, 93.11], 91.63),
    ("0", LMM, 7.636, [153.24, 109.17, 157.59, 116.8], 115.32),
    ("𝑥", LMM, BODY, [166.46, 94.95, 172.7, 105.86], 103.75),
    ("2", LMM, 7.636, [172.7, 93.63, 177.05, 101.27], 99.79),
    ("𝑑𝑥 =", LMM, BODY, [179.48, 94.95, 203.16, 105.86], 103.75),
    ("1", LMM, BODY, [207.39, 87.57, 212.85, 98.48], 96.36),
    ("3", LMM, BODY, [207.39, 102.44, 212.85, 113.35], 111.23),
    ("A", "LMSans10-Regular", BODY, [28.35, 117.9, 35.6, 133.9], 130.5),
    ("product:", "LMSans10-Regular", BODY, [39.3, 117.9, 77.2, 133.9], 130.5),
]
BAR: RawDrawing = {"id": "p0d0", "type": "s", "items": "l", "bbox": [207.39, 101.02, 212.85, 101.02], "fill": None,
                   "stroke": "#000000", "width": 0.44, "fill_opacity": 1.0, "stroke_opacity": 1.0,
                   "soft_mask": False, "corners": {}, "path": [("l", [[207.39, 101.02], [212.85, 101.02]])]}


def test_a_display_integral_with_its_fraction_is_one_picture() -> None:
    slide = classify_page(page(spans(INTEGRAL, {2}), [BAR]), BODY)
    [formula] = pictures(slide)
    x0, y0, x1, y1 = formula["bbox"]
    assert x0 <= 148.79 and x1 >= 212.85 and y0 <= 85.47 and y1 >= 116.8
    assert texts(slide) == ["An integral:", "A product:"]


def char(c: str, font: str, x: float, advance: float, ink: tuple[float, float]) -> Char:
    """A glyph at 10.909 pt on the baseline y = 100, its box the font's 0.8 and -0.2 em, its ink
    from `ink[0]` em above the baseline to `ink[1]` under it."""
    box = char_box(x, 100.0, 1.0, 0.0, advance, BODY, 0.8, -0.2)
    return Char(c=c, font=font, size=BODY, color=0, alpha=255, origin=(x, 100.0), box=box, dir=(1.0, 0.0), obj=0,
                font_id=0, advance=advance, synthetic=False, ascent=0.8, descent=-0.2, exact_advance=True,
                ink=(x, 100.0 - ink[0] * BODY, x + advance, 100.0 + ink[1] * BODY))


def test_a_size_variant_is_told_from_its_text_glyph_by_its_ink() -> None:
    # (inks in em measured in lualatex PDFs, text style and display style)
    assert extract.size_variant(char("∑", LMM, 0.0, 14.5, (0.96, 0.45)))                    # display ∑, 1.41
    assert not extract.size_variant(char("∑", LMM, 0.0, 10.3, (0.76, 0.25)))                # text ∑, 1.01
    assert extract.size_variant(char("⨁", "Garamond-Math", 0.0, 12.5, (0.84, 0.32)))        # display, 1.16
    assert not extract.size_variant(char("⋃", "STIXTwoMath-Regular", 0.0, 8.2, (0.80, 0.27)))  # text, 1.07
    assert extract.size_variant(char("∫", LMM, 0.0, 9.7, (1.38, 0.86)))                     # display ∫, 2.24
    assert not extract.size_variant(char("∫", "Asana-Math", 0.0, 7.0, (0.90, 0.44)))        # text ∫, 1.34
    assert extract.size_variant(char("(", LMM, 0.0, 3.9, (1.16, 0.65)))                     # \left(, 1.81
    assert not extract.size_variant(char("(", "FiraMath-Regular", 0.0, 2.6, (0.79, 0.21)))  # text (, 1.00
    assert not extract.size_variant(char("√", "STIXTwoMath-Regular", 0.0, 8.8, (0.94, 0.26)))  # text √, 1.20
    assert not extract.size_variant(char("√", "XITSMath-Regular", 0.0, 10.1, (0.99, 0.26)))    # text √, 1.25
    # (a \bigl stays a text glyph Slides carries: Fira's is 1.33 em, XITS's 1.25; a \Bigl is a big
    # one from Pagella's 1.40 up)
    assert not extract.size_variant(char("(", "FiraMath-Regular", 0.0, 3.1, (1.0, 0.33)))   # \bigl(, 1.33
    assert not extract.size_variant(char("[", "XITSMath-Regular", 0.0, 3.1, (0.94, 0.31)))  # \bigl[, 1.25
    assert extract.size_variant(char("(", "TeXGyrePagellaMath-Regular", 0.0, 3.5, (0.97, 0.43)))  # \Bigl(, 1.40
    # (an extension font's glyph is one by its font; a text face's tall parenthesis is no math)
    assert not extract.size_variant(char("∑", "CMEX10", 0.0, 14.5, (0.96, 0.45)))
    assert not extract.size_variant(char("(", "LMRoman17-Regular", 0.0, 3.9, (1.16, 0.65)))


def test_a_size_variant_is_a_span_of_its_own_as_tall_as_its_ink() -> None:
    # "= ∑ x" with a thin space each side of the ∑, under a word gap: one span "= ∑ x" before
    chars = [char("=", LMM, 100.0, 8.5, (0.5, 0.0)), char("∑", LMM, 110.3, 14.5, (0.96, 0.45)),
             char("𝑥", LMM, 126.6, 6.2, (0.43, 0.01))]
    found = extract.spans(Page(chars, {}), Shown(), False, chars, {})
    assert [s.text for s in found] == ["=", "∑", "𝑥"]
    assert found[1].bbox[1] == 100.0 - 0.96 * BODY and found[1].bbox[3] == 100.0 + 0.45 * BODY


def test_a_raw_variant_makes_a_big_glyph() -> None:
    raw = spans([("∑", LMM, BODY, [118.13, 122.73, 133.88, 138.15], 133.25)], {0})[0]
    assert parse_span(json.loads(json.dumps(raw)), "span") == raw   # (raw.json read back keeps it)
    s = new_span(id="p0s0", text="∑", font=LMM, size=BODY, color="#000000", rect=Rect(118.13, 122.73, 133.88, 138.15),
                 baseline=133.25, horizontal=True, info=font_info(LMM), link=None, drawn=False, visual=None)
    assert not big_glyph(s)
    s.variant = True
    assert big_glyph(s)


def test_a_radical_variant_is_boxed_by_its_ink_but_is_no_big_glyph() -> None:
    # STIX Two's √ round \tfrac{x}{y}: 1.88 em of ink, advancing its text glyph's 8.66 pt while
    # its ink reaches 11.4 pt, where its overbar starts
    sign = dataclasses.replace(char("√", "STIXTwoMath-Regular", 55.53, 8.66, (1.53, 0.35)),
                               ink=(55.86, 100.0 - 1.53 * BODY, 67.27, 100.0 + 0.35 * BODY))
    assert extract.size_variant(sign) and not extract.big_variant(sign)   # (no limits: no raw `variant`)
    [boxed] = extract._variant_ink([sign])
    assert boxed.box == (55.53, 100.0 - 1.53 * BODY, 67.27, 100.0 + 0.35 * BODY)


# "... a sentence that wraps across two lines of text, so $\sqrt{\tfrac{x}{y}}$ is the ratio we
# keep, ...", STIX Two Math: the fraction's x a line of its own 6.4 pt over the baseline, under
# the sign's overbar
RADICAL: list[Word] = [
    ("We", "LMSans10-Regular", BODY, [28.35, 102.43, 43.18, 118.39], 115.02),
    ("measure", "LMSans10-Regular", BODY, [46.82, 102.43, 83.96, 118.39], 115.02),
    ("the", "LMSans10-Regular", BODY, [87.59, 102.43, 102.02, 118.39], 115.02),
    ("spread", "LMSans10-Regular", BODY, [105.65, 102.43, 134.62, 118.39], 115.02),
    ("of", "LMSans10-Regular", BODY, [138.26, 102.43, 147.05, 118.39], 115.02),
    ("the", "LMSans10-Regular", BODY, [150.68, 102.43, 165.1, 118.39], 115.02),
    ("samples", "LMSans10-Regular", BODY, [168.74, 102.43, 204.09, 118.39], 115.02),
    ("in", "LMSans10-Regular", BODY, [207.72, 102.43, 215.97, 118.39], 115.02),
    ("a", "LMSans10-Regular", BODY, [219.6, 102.43, 224.85, 118.39], 115.02),
    ("sentence", "LMSans10-Regular", BODY, [228.48, 102.43, 267.26, 118.39], 115.02),
    ("that", "LMSans10-Regular", BODY, [270.89, 102.43, 289.65, 118.39], 115.02),
    ("wraps", "LMSans10-Regular", BODY, [293.28, 102.43, 319.53, 118.39], 115.02),
    ("across", "LMSans10-Regular", BODY, [28.35, 118.48, 55.98, 134.44], 131.07),
    ("two", "LMSans10-Regular", BODY, [59.61, 118.48, 75.84, 134.44], 131.07),
    ("lines", "LMSans10-Regular", BODY, [79.48, 118.48, 99.35, 134.44], 131.07),
    ("of", "LMSans10-Regular", BODY, [102.99, 118.48, 111.78, 134.44], 131.07),
    ("text,", "LMSans10-Regular", BODY, [115.41, 118.48, 136.19, 134.44], 131.07),
    ("so", "LMSans10-Regular", BODY, [139.83, 118.48, 149.46, 134.44], 131.07),
    ("√", "STIXTwoMath-Regular", BODY, [153.09, 118.72, 164.83, 139.2], 136.32),
    ("𝑥", "STIXTwoMath-Regular", 7.636, [165.64, 118.87, 170.49, 126.51], 124.69),
    ("𝑦", "STIXTwoMath-Regular", 7.636, [165.82, 131.64, 170.32, 139.27], 137.46),
    ("is", "LMSans10-Regular", BODY, [175.32, 118.48, 182.11, 134.44], 131.07),
    ("the", "LMSans10-Regular", BODY, [185.74, 118.48, 200.16, 134.44], 131.07),
    ("ratio", "LMSans10-Regular", BODY, [203.79, 118.48, 224.77, 134.44], 131.07),
    ("we", "LMSans10-Regular", BODY, [228.4, 118.48, 240.39, 134.44], 131.07),
    ("keep,", "LMSans10-Regular", BODY, [244.03, 118.48, 267.42, 134.44], 131.07),
    ("and", "LMSans10-Regular", BODY, [271.05, 118.48, 287.58, 134.44], 131.07),
    ("the", "LMSans10-Regular", BODY, [291.21, 118.48, 305.63, 134.44], 131.07),
    ("rest", "LMSans10-Regular", BODY, [309.26, 118.48, 325.95, 134.44], 131.07),
    ("of", "LMSans10-Regular", BODY, [28.35, 135.31, 37.14, 151.27], 147.9),
    ("the", "LMSans10-Regular", BODY, [40.77, 135.31, 55.19, 151.27], 147.9),
    ("line", "LMSans10-Regular", BODY, [58.83, 135.31, 74.52, 151.27], 147.9),
    ("is", "LMSans10-Regular", BODY, [78.16, 135.31, 84.94, 151.27], 147.9),
    ("ordinary", "LMSans10-Regular", BODY, [88.58, 135.31, 125.04, 151.27], 147.9),
    ("prose.", "LMSans10-Regular", BODY, [128.68, 135.31, 155.25, 151.27], 147.9),
]


def rule(k: int, x0: float, x1: float, y: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y, x1, y], "fill": None, "stroke": "#000000",
            "width": 0.74, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y], [x1, y]])]}


def test_a_radicands_line_under_the_overbar_goes_into_the_holes_picture() -> None:
    slide = classify_page(page(spans(RADICAL, set()), [rule(0, 164.45, 171.69, 119.36), rule(1, 165.64, 170.49, 128.26)]),
                          BODY)
    [root] = pictures(slide)
    x0, y0, x1, y1 = root["bbox"]
    assert x0 <= 153.09 and x1 >= 170.49 and y0 <= 118.72 and y1 >= 139.27 and y0 > 110.0   # (no word above)
    # (the x in no box of its own over the picture, and the words one box: the x's line, the
    # hole's, is no line between its lines)
    assert [e["kind"] for e in slide["elements"]].count("text") == 1
    assert texts(slide) == ["We measure the spread of the samples in a sentence that wraps",
                            "across two lines of text, so \xa0is the ratio we keep, and the rest",
                            "of the line is ordinary prose."]
