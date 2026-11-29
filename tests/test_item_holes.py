"""Items whose words open on something other than a word, on pages taken from pdflatex PDFs (the
geometry of review reproducers, trimmed to what matters):

- an item opening on an inline icon in a ball theme (Madrid, `\\item \\faWind\\ Air jet`): the
  icon was taken for the item's bullet, its ball left in the background beside an item that had
  none (`detect_bullet`); the ball is the bullet, the icon a hole in the item's words."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
Word = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, x1, top, baseline)."""
ICON = "FontAwesome5Free-Solid"


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": "", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for text, font, size, x0, x1, top, base in words]


def page(words: list[RawSpan], images: list[RawImage]) -> RawPage:
    for i, s in enumerate(words):
        s["id"] = f"p0s{i}"
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": images, "drawings": [],
            "links": [], "frame_label": None}


def paragraphs(slide: ir.Slide) -> list[ir.Paragraph]:
    return [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


def words(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"]).strip()


def icon_items(balls: bool) -> RawPage:
    # \item \faWeightHanging\ Payload step ... / \item \faWind\ Air jet ... / \item \faHandPaper\ Human push
    words = spans([("\ufffd", ICON, BODY, 32.73, 43.91, 106.55, 116.63), ("Payload", "CMSS10", BODY, 47.27, 82.8, 108.1, 116.63),
                   ("step", "CMSS10", BODY, 86.45, 105.04, 108.1, 116.63),
                   ("\ufffd", ICON, BODY, 32.73, 43.93, 123.09, 133.17), ("Air", "CMSS10", BODY, 47.27, 60.85, 124.64, 133.17),
                   ("jet", "CMSS10", BODY, 64.49, 76.17, 124.64, 133.17),
                   ("\ufffd", ICON, BODY, 32.73, 42.37, 139.63, 149.7), ("Human", "CMSS10", BODY, 45.91, 78.79, 141.18, 149.7),
                   ("push", "CMSS10", BODY, 82.42, 103.49, 141.18, 149.7)])
    images: list[RawImage] = [{"id": f"p0i{k}", "bbox": [22.0, y, 28.0, y + 6.0], "px": [6, 6]}
                              for k, y in enumerate([111.0, 127.0, 144.0])] if balls else []
    return page(words, images)


def test_an_item_opening_on_an_icon_keeps_its_ball_as_its_bullet():
    slide = classify_page(icon_items(True), BODY)
    items = [p for p in paragraphs(slide) if p["bullet"] is not None]
    assert [words(p) for p in items] == ["Payload step", "Air jet", "Human push"]
    assert [b["kind"] for p in items if (b := p["bullet"]) is not None] == ["image"] * 3  # was icon, ball left behind
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["math"] * 3  # the icons: holes
    assert slide["left_in_background"] == []


def test_an_icon_label_with_no_ball_is_still_the_bullet():
    # the guard: \item[\faCheck] in a theme without balls, the icon is the item's label
    slide = classify_page(icon_items(False), BODY)
    # (an icon bullet is a picture beside its item, `classify`'s icon bullets)
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["icon"] * 3
    assert [words(p) for p in paragraphs(slide)] == ["Payload step", "Air jet", "Human push"]
