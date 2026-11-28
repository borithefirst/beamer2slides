"""Which paragraph is a frame's title, and which footline words are its frame counter, on
synthetic pages with the geometry of the review's hunt decks: metropolis at the 11pt class (its
\\large title in the frame-title bar, 1.097x the body), a deck whose frames say one sentence under
different titles, and a Singapore footline "Slide 3 of 4"."""

from beamer2slides import classify as C
from beamer2slides.ir import Deck, TextElement
from beamer2slides.raw_types import RawDoc, RawDrawing, RawPage, RawSpan

W, H = 362.83, 272.13
TITLE_FONT = "CMSSBX10"  # metropolis's frame title with Computer Modern Sans (no Fira installed)
BODY_FONT = "CMSS10"
CHAR = 0.5  # em per character


class Page:
    def __init__(self, index: int) -> None:
        self.index = index
        self.spans: list[RawSpan] = []
        self.drawings: list[RawDrawing] = []

    def words(self, text: str, x0: float, baseline: float, size: float, font: str) -> None:
        """A line of words a word space apart, one span each."""
        for word in text.split():
            w = len(word) * CHAR * size
            self.spans.append({"id": f"p{self.index}s{len(self.spans)}", "text": word, "font": font, "size": size,
                               "color": "#000000", "alpha": 255, "origin": [x0, baseline],
                               "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
                               "dir": [1.0, -0.0], "smallcaps": False})
            x0 += w + 0.33 * size

    def fill(self, box: tuple[float, float, float, float], color: str) -> None:
        x0, y0, x1, y1 = box
        self.drawings.append({
            "id": f"p{self.index}d{len(self.drawings)}", "type": "f", "items": "re", "bbox": [x0, y0, x1, y1],
            "fill": color, "stroke": None, "width": None, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": [("re", [[x0, y0], [x1, y1]])]})

    def raw(self) -> RawPage:
        return {"index": self.index, "label": str(self.index + 1), "size": [W, H], "spans": self.spans, "images": [],
                "drawings": self.drawings, "links": [], "frame_label": None}


def doc(pages: list[Page]) -> RawDoc:
    return {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
            "pages": [p.raw() for p in pages]}


def texts(deck: Deck, page: int) -> list[tuple[str, str]]:
    """A slide's text elements as (role, words)."""
    out: list[tuple[str, str]] = []
    for e in deck["slides"][page]["elements"]:
        if e["kind"] == "text":
            out.append((e["role"], words(e)))
    return out


def words(e: TextElement) -> str:
    return " | ".join("".join(r["text"] for r in p["runs"]) for p in e["paragraphs"])


# ---------------------------------------------------------------- metropolis at 11pt

def metropolis(index: int, title: str, bar: bool) -> Page:
    """A metropolis frame at the 11pt class (the hunt's metro_title): the page ground, the
    frame-title bar (0-29.6 pt) holding the 11.96 pt bold title, 10.91 pt body text and the
    7.97 pt frame number in the corner. `bar` False: the same title standing on the page."""
    page = Page(index)
    page.fill((0.0, 0.0, W, H), "#fafafa")
    if bar:
        page.fill((0.0, 0.0, W, 29.6), "#23373b")
    page.words(title, 10.67, 18.97, 11.96, TITLE_FONT)
    page.words(f"Some body text of frame {index + 1} here.", 28.35, 136.5, 10.91, BODY_FONT)
    page.words(f"Logs alone rarely explain failure number {index + 1}.", 28.35, 150.0, 10.91, BODY_FONT)
    page.words(str(index + 1), 350.6, 261.2, 7.97, BODY_FONT)
    return page


def test_a_title_a_size_step_above_the_body_in_the_title_bar_is_the_frame_title():
    # (11.96 / 10.9 = 1.097x, under the 1.15x a title standing on the page needs: every frame
    # title of an 11pt metropolis deck was body text)
    deck = C.classify(doc([metropolis(0, "Why this matters", True), metropolis(1, "Second frame", True)]))
    assert deck["body_size"] == 10.9
    assert ("title", "Why this matters") in texts(deck, 0)
    assert ("title", "Second frame") in texts(deck, 1)


def test_a_line_a_size_step_above_the_body_standing_on_the_page_is_no_title():
    deck = C.classify(doc([metropolis(0, "Why this matters", False), metropolis(1, "Second frame", False)]))
    assert ("body", "Why this matters") in texts(deck, 0)
    assert not any(role == "title" for role, _ in texts(deck, 1))


def test_only_the_largest_words_in_the_title_bar_are_its_title():
    page = Page(0)
    page.fill((0.0, 0.0, W, H), "#fafafa")
    page.fill((0.0, 0.0, W, 40.0), "#23373b")
    page.words("Running headline", 10.67, 10.0, 11.96, TITLE_FONT)
    page.words("The frame title", 10.67, 30.0, 14.35, TITLE_FONT)
    page.words("Some body text of the frame here.", 28.35, 136.5, 10.91, BODY_FONT)
    page.words("Logs alone rarely explain a failure.", 28.35, 150.0, 10.91, BODY_FONT)
    found = texts(C.classify(doc([page])), 0)
    assert ("title", "The frame title") in found
    assert not any(role == "title" and "Running" in w for role, w in found), found


# ---------------------------------------------------------------- the body under repeated words

def test_titles_over_one_repeated_sentence_are_titles():
    # (the hunt's r_deftitle: "Backfill skips rows." at one place on all three frames is
    # repeated, so the body came out the 14.35 pt titles' size and no frame had a title)
    pages: list[Page] = []
    for n, title in enumerate(["Bugs we found", "Bugs", "Design"]):
        page = Page(n)
        page.words(title, 8.5, 20.6, 14.35, "CMSS12")
        page.words("Backfill skips rows.", 28.35, 127.9, 10.91, BODY_FONT)
        pages.append(page)
    deck = C.classify(doc(pages))
    assert deck["body_size"] == 10.9
    for n, title in enumerate(["Bugs we found", "Bugs", "Design"]):
        assert texts(deck, n) == [("title", title), ("body", "Backfill skips rows.")]


# ---------------------------------------------------------------- frame counters in words

def test_a_frame_counter_in_words_is_per_slide_footer_text():
    # (the hunt's r6, a Singapore footline "Slide \insertframenumber\ of \inserttotalframenumber":
    # only "3" and "3 / 9" were counters, so it stayed in every slide's background)
    pages: list[Page] = []
    for n in range(4):
        page = Page(n)
        page.words(["First", "Second", "Third", "Fourth"][n], 168.2, 37.1, 14.35, "CMSS12")
        page.words(f"Some text on slide {n + 1}.", 28.35, 136.5, 10.91, BODY_FONT)
        page.words(f"Slide {n + 1} of 4", 326.0, 268.1, 5.98, "CMSS8")
        pages.append(page)
    deck = C.classify(doc(pages))
    for n in range(4):
        assert ("footer", f"Slide {n + 1} of 4") in texts(deck, n), texts(deck, n)
        assert not deck["slides"][n]["left_in_background"]


def test_frame_counters_in_words():
    for counter in ["3", "3 / 9", "3/9", "Slide 3 of 9", "Page 12 of 40", "Folie 3 von 9", "Diapositive 3 sur 9",
                    "slide 3", "3 of 9"]:
        assert C.FRAME_COUNTER_RE.match(counter), counter
    for words_ in ["Slide", "Slide of 9", "Section 3 of 9", "3 and 9", "Chapter 3", "12345"]:
        assert not C.FRAME_COUNTER_RE.match(words_), words_
