"""A background template's navigation column down the left margin, on synthetic pages with the
geometry of the visual audit's reproducer (audit2/r_navicons/nav.pdf, concrete's cgauss): six
white FontAwesome glyphs at 5.98 pt, x 17.3-22.5 of a 362.83 pt page, out of the header and
footer bands, the current page number among them in cgauss. As the page's words, the arrow on
an item's row was its icon bullet and the item's own ▶ a word ('▶ One'), and the page number
joined the item beside it. They are the deck's furniture (`classify.furniture`'s margin runs)."""

from beamer2slides import classify as C
from beamer2slides import ir
from beamer2slides.raw_types import RawDoc, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.91
ICON = "FontAwesome5Free-Solid"
NAV_TOPS = [36.85, 61.25, 86.68, 136.49, 160.88, 186.29]  # nav.pdf's glyphs: tops, 25 pt apart (one gap left)
ITEMS = ["One", "Two", "Three", "Four", "Five", "Six"]


class Page:
    def __init__(self, index: int, label: str) -> None:
        self.index = index
        self.label = label
        self.spans: list[RawSpan] = []

    def span(self, text: str, font: str, x0: float, x1: float, top: float, size: float, color: str,
             direction: tuple[float, float]) -> RawSpan:
        """A span whose box is `size` tall from `top`, its baseline 0.8 of the way down."""
        s: RawSpan = {"id": f"p{self.index}s{len(self.spans)}", "text": text, "font": font, "size": size,
                      "color": color, "alpha": 255, "origin": [x0, top + 0.8 * size], "bbox": [x0, top, x1, top + size],
                      "dir": [direction[0], direction[1]], "smallcaps": False}
        self.spans.append(s)
        return s

    def words(self, text: str, x0: float, top: float) -> list[RawSpan]:
        """A line of body words a word space apart, one span each."""
        out: list[RawSpan] = []
        for word in text.split():
            w = 0.46 * BODY * len(word)
            out.append(self.span(word, "CMSS10", x0, x0 + w, top, BODY, "#000000", (1.0, 0.0)))
            x0 += w + 0.33 * BODY
        return out

    def raw(self) -> RawPage:
        return {"index": self.index, "label": self.label, "size": [W, H], "spans": self.spans, "images": [],
                "drawings": [], "links": [], "frame_label": None}


def doc(pages: list[Page]) -> RawDoc:
    return {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
            "pages": [p.raw() for p in pages]}


def mark(page: Page, x0: float, top: float) -> None:
    """An item's ▶ (MSAM10) whose words' box starts at `top`: beamer raises it 1.24 pt (nav.pdf:
    its box 84.43-95.34, its baseline 95.34; 'One' 88.05-98.96 on 96.58)."""
    s = page.span("▶", "MSAM10", x0, x0 + 8.48, top - 3.62, BODY, "#3333b3", (1.0, 0.0))
    s["origin"] = [x0, top + 0.8 * BODY - 1.24]


def nav_frame(n: int, label: str, number: bool) -> tuple[Page, list[str]]:
    """A frame: the nav column first (the background template's), with the page `number`
    under the third glyph if asked, then its title and six items, '▶' at x 36.22 and their
    words at 50.16, 16.6 pt apart: the arrows at tops 86.7 and 136.5 stand on the rows of 'One'
    and 'Four', 1.26 em left of their ▶. Returns the page and the nav's span ids."""
    page = Page(n, label)
    nav = [page.span("�", ICON, 17.31, 22.54, top, 5.98, "#ffffff", (1.0, 0.0))["id"] for top in NAV_TOPS]
    if number:  # cgauss' current page number: CMSSBX10 at 6 pt, centred on x 19.9
        w = 3.3 * len(label)
        nav.append(page.span(label, "CMSSBX10", 19.9 - w / 2, 19.9 + w / 2, 111.0, 5.98, "#ffffff", (1.0, 0.0))["id"])
    page.span(f"Frame {n + 1}", "CMSS12", 8.5, 60.0, 9.8, 14.35, "#3333b3", (1.0, 0.0))
    for k, item in enumerate(ITEMS):
        top = 88.05 + 16.55 * k
        mark(page, 36.22, top)
        page.words(f"{item} on frame {n + 1}", 50.16, top)
    return page, nav


def item_lines(slide: ir.Slide) -> list[tuple[str, str | None]]:
    """Each body paragraph's words and its bullet's text."""
    out: list[tuple[str, str | None]] = []
    for e in slide["elements"]:
        if e["kind"] == "text" and e["role"] == "body":
            for p in e["paragraphs"]:
                bullet = p["bullet"]
                out.append(("".join(r["text"] for r in p["runs"]), None if bullet is None else bullet["text"]))
    return out


def test_a_navigation_column_in_the_margin_is_furniture_and_no_items_bullet() -> None:
    built = [nav_frame(n, str(n + 1), False) for n in range(3)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    for n, (_, nav) in enumerate(built):
        assert set(nav) <= found[n], n
    deck = C.classify(doc([p for p, _ in built]))
    for n, slide in enumerate(deck["slides"]):
        assert item_lines(slide) == [(f"{item} on frame {n + 1}", "▶") for item in ITEMS], item_lines(slide)


def test_the_margin_page_number_is_the_slides_counter() -> None:
    # (cgauss p13: '13' at 16.6-23.1 under the arrows, 0.66 em left of 'cheaper inference',
    # joined that item; a different number on every page, at one place, the page's label)
    built = [nav_frame(n, str(n + 9), True) for n in range(4)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    for n, (_, nav) in enumerate(built):
        assert set(nav) <= found[n], n
    deck = C.classify(doc([p for p, _ in built]))
    for n, slide in enumerate(deck["slides"]):
        assert item_lines(slide) == [(f"{item} on frame {n + 1}", "▶") for item in ITEMS], item_lines(slide)
        footers = ["".join(r["text"] for p in e["paragraphs"] for r in p["runs"])
                   for e in slide["elements"] if e["kind"] == "text" and e["role"] == "footer"]
        assert footers == [str(n + 9)], footers


def test_a_frames_own_words_at_a_narrow_margin_are_no_margin_furniture() -> None:
    # (Madrid's text margin: frames of one 'x' each at x 10.9, the same place on every frame,
    # are the frames' words, with nothing of theirs further in)
    pages: list[Page] = []
    for n in range(4):
        page = Page(n, str(n + 1))
        page.span(f"Section {n + 1}", "CMSS12", 8.5, 80.0, 9.8, 14.35, "#3333b3", (1.0, 0.0))
        page.words("x", 10.91, 121.58)
        pages.append(page)
    assert not any(C.furniture(doc(pages), BODY).values())


def test_an_items_bullet_in_a_narrow_margin_runs_on_into_its_words() -> None:
    # (the first item of every frame at one place: its ▶ alone lies in the margin, its run not)
    pages: list[Page] = []
    for n in range(4):
        page = Page(n, str(n + 1))
        mark(page, 10.0, 88.05)
        page.words(f"Item of frame {n + 1}", 24.0, 88.05)
        pages.append(page)
    assert not any(C.furniture(doc(pages), BODY).values())


def test_turned_words_down_the_margin_are_no_margin_run() -> None:
    # (rot90's author and title turned down the left edge: as layout text they were written
    # upright, a word each; as the page's they are a turned text box)
    pages: list[Page] = []
    for n in range(4):
        page = Page(n, str(n + 1))
        y = 37.4
        for word in ["A.", "Tester", "(Some", "University)"]:
            h = 0.5 * 5.98 * len(word)
            page.span(word, "CMSS8", 1.35, 7.33, y, 5.98, "#000000", (0.0, 1.0))
            y += h + 2.0
        page.words(f"The words of frame {n + 1} are here.", 30.0, 120.0)
        pages.append(page)
    assert not any(C.furniture(doc(pages), BODY).values())


CODE = [["def load(path):", "    with open(path) as f:", "        return f.read()", "data = load('a.txt')", "print(len(data))"],
        ["def parse(text):", "    rows = text.split()", "    return [int(r) for r in rows]", "nums = parse(data)",
         "print(sum(nums))"],
        ["def mean(xs):", "    total = sum(xs)", "    return total / len(xs)", "m = mean(nums)", "print(round(m, 2))"],
        ["import json", "out = {'mean': m}", "json.dump(out, open('o.json', 'w'))", "print('done')", "exit(0)"]]


def listing_frame(n: int) -> tuple[Page, list[str]]:
    """A [t] frame of a five-line lstlisting with numbers=left (codereview17's lst.tex): the
    numbers in CMSS8 at 5.98 pt at x 19.2-22.4, each on its code line's baseline (CMTT10 at
    9.96 pt from x 29.1, 11.96 pt apart). Returns the page and the numbers' span ids."""
    page = Page(n, str(n + 1))
    page.span(f"Step {n + 1}", "CMSS12", 8.5, 60.0, 9.8, 14.35, "#3333b3", (1.0, 0.0))
    numbers: list[str] = []
    for k, line in enumerate(CODE[n]):
        baseline = 46.39 + 11.96 * k
        number = page.span(str(k + 1), "CMSS8", 19.2, 22.4, baseline - 4.7, 5.978, "#000000", (1.0, 0.0))
        number["origin"] = [19.2, baseline]
        numbers.append(number["id"])
        x0 = 29.1 + 0.525 * 9.963 * (len(line) - len(line.lstrip()))
        for word in line.split():
            w = 0.525 * 9.963 * len(word)
            s = page.span(word, "CMTT10", x0, x0 + w, baseline - 7.3, 9.963, "#000000", (1.0, 0.0))
            s["origin"] = [x0, baseline]
            x0 += w + 0.525 * 9.963
    return page, numbers


def test_a_listings_line_numbers_in_the_margin_are_its_lines_not_furniture() -> None:
    # (the same '1' to '5' at the same tops on every frame, in the margin, left of every word:
    # but each on its code line's baseline. As furniture they left the code box and became
    # footer counters, '5' a layout text)
    built = [listing_frame(n) for n in range(4)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    for n, (_, numbers) in enumerate(built):
        assert not set(numbers) & found[n], n
    deck = C.classify(doc([p for p, _ in built]))
    assert not deck["layout_texts"]
    for slide in deck["slides"]:
        assert not [e for e in slide["elements"] if e["kind"] == "text" and e["role"] == "footer"]


def test_a_turned_author_line_opening_in_the_band_keeps_its_first_word() -> None:
    # (geometry/rot90: a /Rotate 90 page, 255.12 x 453.54, its footline turned down the left
    # edge. 'A.' (y 37.4-43.4) lies in the header band and repeats: band furniture, a line of
    # its own beside 'Tester (Some University)'. Read as theme for being all furniture, it left
    # the turned box, which said 'Tester (Some University)' on every slide)
    pages: list[RawPage] = []
    for n in range(4):
        page = Page(n, str(n + 1))
        for word, y0, y1 in [("A.", 37.4, 43.4), ("Tester", 45.5, 61.8), ("(Some", 66.1, 83.1),
                             ("University)", 85.2, 113.7), (f"{n + 1} / 4", 436.6, 448.2)]:
            s = page.span(word, "CMSS8", 1.4, 7.3, y0, 5.98, "#000000", (0.0, 1.0))
            s["bbox"], s["origin"] = [1.4, y0, 7.3, y1], [2.66, y0]
        y = 120.0
        for word in f"Turned words of frame {n + 1}".split():
            s = page.span(word, "CMSS10", 126.9, 137.8, y, BODY, "#000000", (0.0, 1.0))
            s["bbox"], s["origin"] = [126.9, y, 137.8, y + 5.0 * len(word)], [129.31, y]
            y += 5.0 * len(word) + 3.6
        raw = page.raw()
        raw["size"] = [255.12, 453.54]
        pages.append(raw)
    deck = C.classify({"version": 1, "source": {"pdf": "", "producer": "", "pages": 4, "title": ""}, "pages": pages})
    for slide in deck["slides"]:
        turned = [" ".join(r["text"] for p in e["paragraphs"] for r in p["runs"]) for e in slide["elements"]
                  if e["kind"] == "text" and "rotation" in e]
        assert any(t.startswith("A.") and "Tester" in t for t in turned), turned


def ball_frame(n: int, mirrored: bool) -> tuple[RawPage, list[str]]:
    """A Madrid [t] frame opening on a three-item enumerate (codereview18's ball43d): each
    number white CMSS8 at 5.98 pt, x 20.8-24.0, on a 10 pt ball image at x 17-27, 1.7 pt above
    its item's baseline, the item's words from x 32.73; `mirrored`, a right-to-left deck's, on
    the right (rtl.pdf: the numbers at 339.6, U+FFFD where the font lacked digits). Returns the
    page and the numbers' span ids."""
    page = Page(n, str(n + 1))
    page.span(f"Frame {n + 1}", "CMSS12", 8.5, 60.0, 8.8, 14.35, "#ffffff", (1.0, 0.0))
    numbers: list[str] = []
    images: list[RawImage] = []
    for k, item in enumerate([f"Item one of frame {n + 1}", "And its sibling", "Third"]):
        top, baseline = 44.0 + 16.55 * k, 52.5 + 16.54 * k
        ball = [W - 27.0, top, W - 17.0, top + 10.0] if mirrored else [17.0, top, 27.0, top + 10.0]
        images.append({"id": f"p{n}i{k}", "bbox": ball, "px": [10.0, 10.0]})
        digit = page.span("�" if mirrored else str(k + 1), "CMSS8", ball[0] + 3.8, ball[0] + 7.0, top + 2.1, 5.98,
                          "#ffffff", (1.0, 0.0))
        digit["origin"] = [ball[0] + 3.8, baseline - 1.68]
        numbers.append(digit["id"])
        x0 = W - 32.73 - 4.6 * len(item) if mirrored else 32.73
        for word in item.split():
            s = page.span(word, "CMSS10", x0, x0 + 0.46 * BODY * len(word), top, BODY, "#000000", (1.0, 0.0))
            s["origin"] = [x0, baseline]
            x0 += 0.46 * BODY * len(word) + 0.33 * BODY
    raw = page.raw()
    raw["images"] = images
    return raw, numbers


def test_a_lists_numbers_on_balls_in_the_margin_are_no_furniture() -> None:
    # (Madrid's balls sit in the margin, each number at one place on every [t] frame and left
    # of every word, 1.7 pt off its item's baseline: as furniture they were footer counters,
    # the one equal to its page's label kept, and on the right of a Hebrew deck a layout text)
    for mirrored in (False, True):
        built = [ball_frame(n, mirrored) for n in range(4)]
        raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": 4, "title": ""},
                       "pages": [p for p, _ in built]}
        found = C.furniture(raw, BODY)
        for n, (_, numbers) in enumerate(built):
            assert not set(numbers) & found[n], (mirrored, n)
        deck = C.classify(raw)
        assert not deck["layout_texts"], mirrored
        for slide in deck["slides"]:
            assert not [e for e in slide["elements"] if e["kind"] == "text" and e["role"] == "footer"], mirrored
