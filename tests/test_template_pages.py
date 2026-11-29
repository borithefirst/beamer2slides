"""Pages of home-made beamer templates whose words went into the background, on pages taken from
pdflatex PDFs (the reproducers' geometry, trimmed to what matters):

- a 60 pt 'DRAFT' turned 30° by the background template, over the body text: its 'A' was paired
  with the body's 'We' as a superscript over a subscript, and the body line, read as turned with
  it, was baked (`build_lines`)."""

from collections.abc import Sequence

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, tuple[float, float, float, float], tuple[float, float], tuple[float, float]]
"""(text, font, size, bbox, origin, direction)."""
LEVEL = (1.0, 0.0)


def spans(words: list[Word], colour: str, first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": font, "size": size, "color": colour, "alpha": 255,
             "origin": [origin[0], origin[1]], "bbox": list(bbox), "dir": [d[0], d[1]], "smallcaps": False}
            for i, (text, font, size, bbox, origin, d) in enumerate(words)]


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def body_line(words: Sequence[str], x0s: list[float], x1s: list[float], top: float, base: float) -> list[Word]:
    return [(w, "CMSS10", BODY, (x0, top, x1, top + BODY), (x0, base), LEVEL) for w, x0, x1 in zip(words, x0s, x1s)]


def test_a_turned_watermark_takes_no_body_line_with_it():
    # \node[rotate=30, font=\fontsize{60}{60}\bfseries] at (current page.center) {DRAFT};
    turn = (0.866, -0.5)
    draft = spans([("D", "CMSSBX10", 51.4, (90.69, 122.5, 185.96, 207.18), (110.78, 197.46), turn),
                   ("R", "CMSSBX10", 51.4, (126.03, 104.46, 217.21, 186.77), (146.12, 177.05), turn),
                   ("A", "CMSSBX10", 51.4, (157.28, 85.62, 249.84, 168.73), (177.37, 159.01), turn),
                   ("F", "CMSSBX10", 51.4, (189.91, 69.92, 277.03, 149.9), (209.99, 140.17), turn),
                   ("T", "CMSSBX10", 51.4, (217.1, 51.08, 309.66, 134.2), (237.19, 124.47), turn)], "#dfdfdf", 0)
    first = body_line("Supply delays could push the launch to January. We keep a second".split(),
                      [28.35, 62.54, 93.36, 121.14, 145.83, 163.86, 197.03, 210.05, 252.33, 270.79, 294.75, 303.6],
                      [58.91, 89.74, 117.52, 142.2, 160.24, 193.41, 206.43, 247.49, 267.17, 291.12, 299.98, 334.18],
                      110.43, 118.95)
    second = body_line("supplier on standby and review the plan every two weeks.".split(),
                       [28.35, 66.8, 81.53, 120.12, 140.25, 172.38, 190.42, 213.15, 240.26, 260.13],
                       [63.17, 77.88, 116.49, 136.62, 168.74, 186.79, 209.51, 236.61, 256.49, 289.49],
                       123.98, 132.5)
    title = [("Risks", "CMSS12", 14.35, (8.5, 9.84, 38.42, 24.19), (8.5, 21.06), LEVEL)]
    words = draft + spans(title, "#3333b3", 5) + spans(first + second, "#000000", 6)
    slide = classify_page(page(words, []), BODY)
    text = " ".join(texts(slide))
    assert "Supply delays could push the launch to January. We keep a second supplier" in text
    baked = " ".join(str(x) for x in slide["left_in_background"])
    assert "Supply" not in baked and "January" not in baked
