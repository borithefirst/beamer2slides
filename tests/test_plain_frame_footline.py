"""A deck whose footline is missing on a slide or two (`classify.furniture_texts`), on synthetic
pages with the geometry of plain.pdf (Madrid, 4:3, 362.83 x 272.13 pt): a title page and two
frames over the footline `A. Tester (Some University) | Footers Everywhere | 2026  1 / 4`, then
`\\begin{frame}[plain] Questions?`, with no footline at all.

No layout can carry the footline (a layout prints it on the plain frame too), and as no text on
every slide it stayed in every slide's background, where Slides set nothing over it; the date
'2026', matching FRAME_COUNTER_RE, was a frame counter on each (`counting_texts`)."""

from beamer2slides import classify as C
from beamer2slides import ir
from beamer2slides.raw_types import RawDoc, RawPage, RawSpan

W, H = 362.83, 272.13
WHITE, BLACK = "#ffffff", "#000000"
Word = tuple[str, float, float]
"""(text, x0, x1)."""

# plain.pdf's footline, CMSS8 at 5.978 pt on baseline 269.47, white on the theme's boxes
FOOTLINE: list[Word] = [("A.", 22.28, 28.27), ("Tester", 30.39, 46.72), ("(Some", 50.96, 67.99),
                        ("University)", 70.1, 98.6), ("Footers", 155.46, 175.15), ("Everywhere", 177.26, 207.32),
                        ("2026", 290.18, 302.88)]


def span(page: int, k: int, text: str, x0: float, x1: float, baseline: float, size: float, color: str) -> RawSpan:
    return {"id": f"p{page}s{k}", "text": text, "font": "CMSS8" if size < 9 else "CMSS10", "size": size,
            "color": color, "alpha": 255, "origin": [x0, baseline], "bbox": [x0, baseline - 0.78 * size, x1, baseline + 0.22 * size],
            "dir": [1.0, 0.0], "smallcaps": False}


def page(index: int, body: list[tuple[str, float, float, float]], footline: list[Word]) -> RawPage:
    """A page of body words (text, x0, x1, baseline at 10.909 pt) over a footline."""
    spans = [span(index, k, t, x0, x1, base, 10.909, BLACK) for k, (t, x0, x1, base) in enumerate(body)]
    spans += [span(index, len(spans) + k, t, x0, x1, 269.47, 5.978, WHITE) for k, (t, x0, x1) in enumerate(footline)]
    return {"index": index, "label": str(index + 1), "size": [W, H], "spans": spans, "images": [], "drawings": [],
            "links": [], "frame_label": None}


def counter(n: int) -> list[Word]:
    return FOOTLINE + [(f"{n} / 4", 345.87, 357.5)]


FRAMES = [
    page(0, [("A.", 160.42, 170.7, 133.36), ("Tester", 174.34, 202.37, 133.36)], counter(1)),
    page(1, [("First", 32.73, 53.37, 123.24), ("point", 57.0, 80.55, 123.24),
             ("Second", 32.73, 65.18, 139.78), ("point", 68.81, 92.37, 139.78)], counter(2)),
    page(2, [("Some", 10.91, 35.92, 130.11), ("words", 39.56, 65.39, 130.11), ("on", 69.02, 80.11, 130.11),
             ("the", 83.74, 98.15, 130.11), ("second", 101.79, 132.37, 130.11), ("slide.", 136.0, 158.87, 130.11)],
         counter(3)),
]


def doc(pages: list[RawPage]) -> RawDoc:
    return {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""}, "pages": pages}


def footers(slide: ir.Slide) -> list[str]:
    return [" ".join(r["text"] for p in e["paragraphs"] for r in p["runs"]).strip()
            for e in slide["elements"] if e["kind"] == "text" and e["role"] == "footer"]


def theme_left(slide: ir.Slide) -> list[str]:
    return [sid for b in slide["left_in_background"] if b["reason"] == "theme" for sid in b["spans"]]


def test_a_footline_one_plain_frame_lacks_is_a_text_box_on_each_slide_with_it():
    plain = page(3, [("Questions?", 128.42, 234.26, 117.94)], [])
    deck = C.classify(doc(FRAMES + [plain]))
    assert deck["layout_texts"] == []  # (on the layout, it would show on the plain frame)
    for n, slide in enumerate(deck["slides"][:3], 1):
        # (was the counter and '2026' alone, the author and title left in the background)
        assert sorted(footers(slide)) == sorted([f"{n} / 4", "A. Tester (Some University)", "Footers Everywhere", "2026"])
        assert theme_left(slide) == []
    assert footers(deck["slides"][3]) == []


def test_a_footline_on_every_slide_is_still_the_layouts():
    deck = C.classify(doc(FRAMES))
    assert sorted(t["key"][0] for t in deck["layout_texts"]) == ["2026", "A. Tester (Some University)", "Footers Everywhere"]
    assert [footers(s) for s in deck["slides"]] == [["1 / 4"], ["2 / 4"], ["3 / 4"]]


def test_words_standing_where_a_slide_has_other_theme_text_stay_in_the_background():
    # The last slide's footline holds other words where the author stands (a section's name in
    # another colour, as a navigation bar's current entry): the author is no deck furniture.
    other = page(3, [("Questions?", 128.42, 234.26, 117.94)], [("Backup", 22.28, 46.72)] + FOOTLINE[4:] + [("4 / 4", 345.87, 357.5)])
    deck = C.classify(doc(FRAMES + [other]))
    assert sorted(t["key"][0] for t in deck["layout_texts"]) == ["2026", "Footers Everywhere"]
    for slide in deck["slides"][:3]:
        assert "A. Tester (Some University)" not in footers(slide)
        assert len(theme_left(slide)) == 4  # A. Tester (Some University), as before


def test_a_number_that_never_changes_is_no_frame_counter():
    # A footline date on one slide of three, other theme words where it stands on the others:
    # no deck furniture, and no counter either (it was one on a deck of two slides or more).
    def dated(i: int, footline: list[Word]) -> RawPage:
        body = FRAMES[2]["spans"][:6]  # (a slide's own words: repeated on every slide, they are furniture)
        return page(i, [(s["text"], s["bbox"][0], s["bbox"][2], s["origin"][1] + 13.55 * i) for s in body], footline)
    deck = C.classify(doc([dated(0, [("2026", 290.18, 302.88)]), dated(1, [("Draft", 288.0, 304.0)]),
                           dated(2, [("Draft", 288.0, 304.0)])]))
    assert [footers(s) for s in deck["slides"]] == [[], [], []]
    assert len(theme_left(deck["slides"][0])) == 1
    # A counter whose number is no page label still counts where it changes across slides.
    counted = C.classify(doc([dated(0, [("7", 345.87, 349.0)]), dated(1, [("8", 345.87, 349.0)]),
                              dated(2, [("Draft", 288.0, 304.0)])]))
    assert [footers(s) for s in counted["slides"]] == [["7"], ["8"], []]
    # ... and so does a number out of a total, whatever the label (mixed_min's page 3: "2 / 1").
    total = C.classify(doc([dated(0, [("2 / 1", 345.87, 357.5)]), dated(1, [("Draft", 288.0, 304.0)])]))
    assert [footers(s) for s in total["slides"]] == [["2 / 1"], []]


def test_glyphs_with_no_unicode_are_no_footer_text():
    # epyt's footline icons from a symbol font read U+FFFD: shared by two slides of three, they
    # stay in the background, where they show, and the title beside them is boxed.
    icons: list[Word] = [("�", 330.0, 336.0), ("�", 338.0, 344.0)]
    title: list[Word] = [("Footers", 155.46, 175.15), ("Everywhere", 177.26, 207.32)]
    pages =[page(i, [(s["text"], s["bbox"][0], s["bbox"][2], s["origin"][1]) for s in FRAMES[i]["spans"]
                      if s["size"] > 10], title + icons) for i in (1, 2)]
    deck = C.classify(doc(pages + [page(3, [("Questions?", 128.42, 234.26, 117.94)], [])]))
    assert [footers(s) for s in deck["slides"]] == [["Footers Everywhere"], ["Footers Everywhere"], []]
