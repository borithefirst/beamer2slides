"""beamer's bibliography icons (`\\beamertemplatebookbibitems`, `...articlebibitems`; pdflatex, the
academic hunt's reproducer): each item's mark is a picture of the icon, never a bullet. The book is
a stroked outline, 12.3 x 9.5 pt, drawn round two images (its cover and pages): `vector_bullet`
read the outline as a grey circle bullet and put the icon's picture beside it. The article icon,
lines drawn inside its outline, was an icon already; the two icons stand on one middle, so an
article item after book items is no nested item (`levels` by an icon's centre)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import PathItem, RawDrawing, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
Word = tuple[str, str, float, float, float, float]
"""(text, font, x0, x1, top, baseline) at 10.909 pt"""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": 10.909, "color": "#3333b3", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + 10.909], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, x0, x1, top, base) in enumerate(words)]


def book(k: int, y: float) -> list[RawDrawing]:
    """The book's outline at `y` (its top), twice: a 0.8 pt grey stroke under a 0.4 pt dark one."""
    path: list[PathItem] = [
        ("l", [[34.82, y], [29.34, y + 1.0]]), ("c", [[29.34, y + 1.0], [28.94, y + 1.74], [28.94, y + 2.74], [29.34, y + 3.49]]),
        ("l", [[29.34, y + 3.49], [34.82, y + 9.47]]), ("l", [[34.82, y + 9.47], [41.3, y + 8.47]]),
        ("c", [[41.3, y + 8.47], [40.3, y + 7.47], [40.3, y + 6.48], [41.3, y + 5.48]]), ("l", [[41.3, y + 5.48], [34.82, y]]),
        ("c", [[34.82, y + 9.47], [34.32, y + 8.47], [34.32, y + 7.47], [34.82, y + 6.48]]),
        ("l", [[34.82, y + 6.48], [41.3, y + 5.48]])]
    return [{"id": f"p0d{k + i}", "type": "s", "items": "lcllclcl", "bbox": [29.04, y, 41.3, y + 9.47], "fill": None,
             "stroke": stroke, "width": width, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False,
             "corners": {"tl": 2.49, "br": 2.99, "bl": 2.99}, "path": path}
            for i, (stroke, width) in enumerate((("#808080", 0.8), ("#333333", 0.4)))]


def article(k: int) -> list[RawDrawing]:
    """The article icon at y 165.94: a page outline with a folded corner, lines of text inside it."""
    def stroke(i: int, path: list[PathItem], colour: str) -> RawDrawing:
        xs = [q[0] for _, pts in path for q in pts]
        ys = [q[1] for _, pts in path for q in pts]
        return {"id": f"p0d{k + i}", "type": "s", "items": "".join(op for op, _ in path),
                "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": None, "stroke": colour, "width": 0.4,
                "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}
    outline: list[PathItem] = [("l", [[31.33, 176.9], [39.31, 176.9]]), ("l", [[39.31, 176.9], [39.31, 167.93]]),
                               ("l", [[39.31, 167.93], [37.31, 165.94]]), ("l", [[37.31, 165.94], [31.33, 165.94]]),
                               ("l", [[31.33, 165.94], [31.33, 176.9]])]
    lines = [(32.33, 37.31, 167.43), (33.33, 37.31, 168.93), (33.33, 37.31, 169.92), (32.33, 34.82, 171.42),
             (32.33, 34.82, 172.41), (32.33, 34.82, 173.41), (32.33, 34.82, 174.4), (32.33, 34.82, 175.4),
             (35.82, 38.31, 175.4)]
    return [stroke(0, outline, "#000000")] + [stroke(1 + i, [("l", [[x0, y], [x1, y]])], "#999999")
                                              for i, (x0, x1, y) in enumerate(lines)]


def image(k: int, box: list[float], px: list[float]) -> RawImage:
    return {"id": f"p0i{k}", "bbox": box, "px": px}


def page(words: list[RawSpan], drawings: list[RawDrawing], images: list[RawImage]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": images, "drawings": drawings,
            "links": [], "frame_label": None}


ITEMS: list[Word] = [
    ("I.", "CMSS10", 47.75, 53.79, 74.47, 83.0), ("Goodfellow,", "CMSS10", 57.43, 110.83, 74.47, 83.0),
    ("Y.", "CMSS10", 114.46, 124.75, 74.47, 83.0), ("Bengio.", "CMSS10", 128.39, 162.65, 74.47, 83.0),
    ("Deep", "CMSSI10", 47.75, 70.94, 88.02, 96.55), ("Learning", "CMSSI10", 74.57, 113.28, 88.02, 96.55),
    (".", "CMSS10", 113.36, 116.38, 88.02, 96.55),
    ("MIT", "CMSS10", 47.75, 67.73, 101.57, 110.1), ("Press,", "CMSS10", 71.37, 98.27, 101.57, 110.1),
    ("2016.", "CMSS10", 101.91, 126.75, 101.57, 110.1),
    ("C.", "CMSS10", 47.75, 57.73, 120.3, 128.82), ("Bishop.", "CMSS10", 61.36, 95.14, 120.3, 128.82),
    ("Pattern", "CMSSI10", 47.75, 81.71, 133.85, 142.37), ("Recognition", "CMSSI10", 85.34, 138.83, 133.85, 142.37),
    ("Springer,", "CMSS10", 47.75, 88.11, 147.39, 155.92), ("2006.", "CMSS10", 91.75, 116.59, 147.39, 155.92),
    ("N.", "CMSS10", 47.75, 58.49, 166.88, 175.4), ("Natarajan,", "CMSS10", 62.13, 109.7, 166.88, 175.4),
    ("I.", "CMSS10", 113.35, 119.39, 166.88, 175.4), ("Dhillon.", "CMSS10", 123.02, 158.42, 166.88, 175.4),
    ("Learning", "CMSS10", 47.75, 86.45, 180.42, 188.95), ("with", "CMSS10", 90.09, 109.7, 180.42, 188.95),
    ("noisy", "CMSS10", 113.35, 136.23, 180.42, 188.95), ("labels.", "CMSS10", 139.87, 168.27, 180.42, 188.95),
]


def test_the_book_icon_is_a_picture_and_no_bullet() -> None:
    slide = classify_page(page(spans(ITEMS), book(0, 74.53) + book(2, 120.35) + article(4),
                               [image(0, [28.0, 74.0, 42.0, 84.0], [14, 10]), image(1, [34.0, 80.0, 42.0, 84.0], [8, 4]),
                                image(2, [28.0, 120.0, 42.0, 130.0], [14, 10]), image(3, [34.0, 125.0, 42.0, 130.0], [8, 5]),
                                image(4, [31.0, 165.0, 40.0, 177.0], [9, 12]), image(5, [37.0, 165.0, 40.0, 168.0], [3, 3]),
                                image(6, [35.0, 171.0, 39.0, 175.0], [4, 4])]),
                          10.909)
    paragraphs = [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]
    assert not any(p.get("bullet") for p in paragraphs)  # was a grey circle bullet for each book, beside its icon
    icons = [e for e in slide["elements"] if e["kind"] == "image" and e["role"] == "icon"]
    assert len(icons) == 3
    assert len(paragraphs) == 8 and all(p["level"] == 0 for p in paragraphs)  # the article's item was nested, from x 31 against 28


def test_an_outlined_bullet_on_no_picture_is_still_a_shape() -> None:
    # the same outline with no images under it: a drawn mark, read as its shape
    slide = classify_page(page(spans(ITEMS), book(0, 74.53) + book(2, 120.35), []), 10.909)
    marks: list[ir.Bullet] = [b for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]
                              for b in [p.get("bullet")] if b]
    assert marks and all(b["kind"] == "shape" for b in marks)
