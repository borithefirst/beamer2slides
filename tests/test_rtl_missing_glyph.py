"""An Arabic word with a glyph its font lacks, on a synthetic page with the geometry of the
hunt's k_rtl/k1l slide 1 (Noto Kufi Arabic under LuaTeX, 10.91 pt): the font has no '.', so
LuaTeX draws the sentence's full stop as its .notdef and writes U+FFFD for it, and the last
word read "شخص�". That word made its line "400 مليون شخص." one word and a number - a display -
and the whole 17-word sentence went into one picture. The word is a hole of its line, and
the sentence text (`classify_text.missing_glyph_word`).

Spans carry their text as PDFium's text page gives it (visual order, left to right), which
`classify` reads back into logical order (`bidi`, `read_lines`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
SIZE = 10.909
KUFI = "NotoKufiArabic-Regular"

# (logical text, x0, x1) of each word as k1l's raw.json has it, line by line (baselines 112.01,
# 126.81): "تعد اللغة العربية من أكثر اللغات انتشاراً في العالم، إذ يتحدث بها أكثر من / 400 مليون شخص."
FIRST = [("من", 10.91, 24.82), ("أكثر", 28.29, 45.91), ("بها", 49.46, 65.19), ("يتحدث", 68.66, 98.06),
         ("إذ", 101.52, 110.23), ("العالم،", 113.79, 144.29), ("في", 147.84, 164.84), ("انتشارًا", 168.3, 199.21),
         ("اللغات", 202.78, 231.51), ("أكثر", 235.07, 252.69), ("من", 256.25, 270.16), ("العربية", 273.62, 304.7),
         ("اللغة", 308.27, 331.6), ("تعد", 335.16, 352.02)]


def second(last: str) -> list[tuple[str, float, float]]:
    return [(last, 262.46, 298.28), ("مليون", 301.89, 329.6), ("400", 333.21, 351.93)]


def raw_span(i: int, logical: str, x0: float, x1: float, baseline: float, font: str) -> RawSpan:
    return {"id": f"p0s{i}", "text": logical[::-1], "font": font, "size": SIZE, "color": "#000000", "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, baseline - 10.91, x1, baseline], "dir": [1.0, 0.0],
            "smallcaps": False}


def sentence(last: str) -> RawPage:
    spans = [raw_span(i, t, x0, x1, 112.01, KUFI) for i, (t, x0, x1) in enumerate(FIRST)]
    spans += [raw_span(len(FIRST) + i, t, x0, x1, 126.81, KUFI) for i, (t, x0, x1) in enumerate(second(last))]
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": [], "links": [],
            "frame_label": None}


def words(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def pictures(slide: ir.Slide) -> list[ir.Element]:
    return [e for e in slide["elements"] if e["kind"] == "image"]


def test_an_arabic_word_missing_its_full_stop_glyph_is_a_hole_of_its_sentence() -> None:
    slide = classify_page(sentence("شخص�"), SIZE)
    text = words(slide)
    assert len(text) == 1 and "العربية" in text[0] and "مليون" in text[0], text
    assert "�" not in text[0]
    # (the one picture is the word over its hole, 35.82 pt wide: not the sentence)
    [hole] = pictures(slide)
    x0, _, x1, _ = hole["bbox"]
    assert x0 > 255 and x1 < 305
    holes = [r for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"] for r in p["runs"]
             if r.get("hole")]
    assert len(holes) == 1


def test_the_whole_word_reads_as_the_sentence_without_one() -> None:
    """The same sentence with its full stop read (a font with '.'): text all through, no hole."""
    slide = classify_page(sentence(".شخص"), SIZE)
    assert not pictures(slide)
    assert len(words(slide)) == 1 and "مليون" in words(slide)[0]


def test_a_latin_word_with_a_glyph_of_no_unicode_is_no_word_missing_a_glyph() -> None:
    """Only a joining script's word counts (`missing_glyph_word`): Latin letters beside a U+FFFD
    leave the second line as it was before, the sentence's last line judged as a formula's."""
    from beamer2slides.classify_model import Rect, new_span
    from beamer2slides.classify_text import missing_glyph_word
    from beamer2slides.fonts import font_info

    def span(text: str, font: str) -> bool:
        return missing_glyph_word(new_span(id="s", text=text, font=font, size=SIZE, color="#000000",
                                           rect=Rect(0.0, 0.0, 30.0, SIZE), baseline=SIZE, horizontal=True,
                                           info=font_info(font), link=None, drawn=False, visual=None))
    assert span("شخص�", KUFI)
    assert not span("people�", "LMSans10-Regular")
    assert not span("人々�", "NotoSansCJKjp-Regular")
    assert not span("شخص��", KUFI)  # (one glyph missing, no more)
    assert not span("�", KUFI)
    assert not span("�", "FontAwesome5Free-Solid")
