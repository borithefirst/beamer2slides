"""The deck's body size, and the text margin it sets, on synthetic pages with the geometry of
the review's academic hunt (Warsaw at the 11pt class): a page of \\footnotesize references
outweighed the talk's 10.9 pt pages by characters, the body came out 9 pt, the 8.97 pt
\\framesubtitle counted as a body line at the frame title's 13.19 pt inset, and every wrapped
item split ("(Fiorina and" | "Abrams, 2008)."; d6, r_bodysize)."""

from beamer2slides import classify as C
from beamer2slides.classify_text import body_size
from beamer2slides.ir import Slide
from beamer2slides.raw_types import RawDoc, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
CHAR = 0.5  # em per character


class Page:
    def __init__(self, index: int) -> None:
        self.index = index
        self.spans: list[RawSpan] = []
        self.images: list[RawImage] = []

    def words(self, text: str, x0: float, baseline: float, size: float, font: str) -> None:
        """A line of words a word space apart, one span each."""
        for word in text.split():
            w = len(word) * CHAR * size
            self.span(word, font, size, x0, x0 + w, baseline - 0.8 * size, baseline)
            x0 += w + 0.33 * size

    def span(self, text: str, font: str, size: float, x0: float, x1: float, top: float, baseline: float) -> None:
        self.spans.append({"id": f"p{self.index}s{len(self.spans)}", "text": text, "font": font, "size": size,
                           "color": "#000000", "alpha": 255, "origin": [x0, baseline],
                           "bbox": [x0, top, x1, top + size], "dir": [1.0, -0.0], "smallcaps": False})

    def raw(self) -> RawPage:
        return {"index": self.index, "label": str(self.index + 1), "size": [W, H], "spans": self.spans,
                "images": self.images, "drawings": [], "links": [], "frame_label": None}


def doc(pages: list[Page]) -> RawDoc:
    return {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
            "pages": [p.raw() for p in pages]}


def talk_page(index: int, lines: int) -> Page:
    """A frame of 10.91 pt items under a 14.35 pt title (in words of its own: words at one place
    on most frames are furniture)."""
    page = Page(index)
    page.words(f"Frame {index}", 13.19, 15.14, 14.35, "CMSS12")
    for k in range(lines):
        page.words(f"Item{'s' * index} {k} says something about polarisation", 50.17, 113.5 + 14 * k, 10.91, "CMSS10")
    return page


def small_page(index: int, lines: int, size: float) -> Page:
    """A frame set all in one smaller size: a bibliography, a page of code."""
    page = Page(index)
    page.words("References", 13.19, 15.14, 14.35, "CMSS12")
    for k in range(lines):
        page.words(f"Author{'s' * index}{k}, A., Writer, B., and Doer, D. (200{k}). A long title.", 39.26, 50.0 + 1.2 * size * k,
                   size, "CMSS9")
    return page


def test_a_dense_page_of_smaller_references_does_not_decide_the_body():
    # (d6: 591 characters at 9 pt, 527 on its bibliography's page, against 585 at 10.9 pt on
    # four pages: the 9 pt page wins by characters, the 10.9 pt pages by pages)
    pages = [talk_page(k, 3) for k in range(4)] + [small_page(4, 14, 8.97)]
    raw = doc(pages)
    chars = {10.9: 0, 9.0: 0}
    for page in raw["pages"]:
        for s in page["spans"]:
            if s["bbox"][1] > 0.2 * H:
                chars[round(s["size"], 1)] += len(s["text"])
    assert chars[9.0] > chars[10.9]  # (what decided it before)
    assert body_size(raw) == 10.9


def test_a_deck_mostly_of_small_pages_keeps_their_size():
    # (r_bodysize: a frame of items and a two-page bibliography; and a deck all of \small frames)
    assert body_size(doc([talk_page(0, 2), small_page(1, 10, 8.97), small_page(2, 10, 8.97)])) == 9.0
    assert body_size(doc([small_page(k, 6, 8.97) for k in range(4)])) == 9.0


def test_pages_of_a_few_small_words_do_not_outvote_the_words_of_the_deck():
    # (a single 9 pt label on each of four picture frames is their page's size, but 40
    # characters against the 300 of the one page of prose: the race is not close)
    pages = [small_page(0, 6, 10.91)] + [Page(k) for k in range(1, 5)]
    for page in pages[1:]:
        page.words("Figure", 150.0, 140.0, 8.97, "CMSS9")
    assert body_size(doc(pages)) == 10.9


def test_pages_tied_go_to_the_larger_size():
    # (hunt i1: two \footnotesize frames, two normal ones, one \scriptsize frame holding the
    # most characters: a frame is set smaller to make room, never larger)
    pages = [small_page(0, 4, 8.97), small_page(1, 4, 8.97), talk_page(2, 4), talk_page(3, 4),
             small_page(4, 12, 7.97)]
    assert body_size(doc(pages)) == 10.9


# ---------------------------------------------------------------- the subtitle is not the margin

def r_bodysize() -> Page:
    """The hunt's r_bodysize frame 1: Warsaw's frame title and \\framesubtitle at x 13.19, two
    ball-bulleted items at 50.17 (the text margin 28.35), each wrapped after its first line."""
    page = Page(0)
    for text, x0, x1 in [("What", 13.19, 45.35), ("is", 50.03, 58.71), ("polarisation?", 63.4, 136.99)]:
        page.span(text, "CMSS12", 14.35, x0, x1, 3.93, 15.14)
    for text, x0, x1 in [("Three", 13.19, 35.56), ("competing", 38.62, 78.6), ("definitions", 81.68, 120.8)]:
        page.span(text, "CMSS9", 8.97, x0, x1, 22.18, 29.19)
    rows = [[("Ideological:", 50.17, 100.91), ("distance", 105.76, 142.65), ("between", 146.3, 183.17),
             ("group", 186.8, 212.69), ("means", 216.33, 244.88), ("(Fiorina", 248.51, 283.88), ("and", 287.51, 304.01)],
            [("Abrams,", 50.17, 87.57), ("2008).", 91.21, 120.28)],
            [("Network:", 50.17, 90.74), ("segregation", 95.58, 146.93), ("of", 150.56, 159.34),
             ("interaction", 162.99, 211.41), ("graphs,", 215.05, 247.91), ("as", 251.55, 260.96),
             ("shown", 264.61, 292.64), ("by", 296.27, 306.63)],
            [("Conover", 50.17, 87.26), ("et", 90.89, 99.67), ("al.", 103.31, 114.17), ("(2011).", 119.01, 152.32)]]
    for (top, base), row in zip([(104.99, 113.51), (118.54, 127.06), (135.08, 143.6), (148.62, 157.15)], rows):
        for text, x0, x1 in row:
            page.span(text, "CMSS10", 10.91, x0, x1, top, base)
    page.images = [{"id": "p0i0", "bbox": [39.0, 108.0, 45.0, 114.0], "px": [6, 6]},
                   {"id": "p0i1", "bbox": [39.0, 138.0, 45.0, 144.0], "px": [6, 6]}]
    return page


def paragraphs(slide: Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def test_a_frame_subtitle_does_not_set_the_text_margin():
    # (the body taken to be 9 pt, as a deck mostly of 9 pt references has it: the 8.97 pt
    # subtitle was the one body line, its 13.19 inset the margin, the measure 349.6 instead of
    # 334.5, and "Abrams," (37.4 wide) seemed to fit after "and" ending at 304.01)
    found = paragraphs(C.classify_page(r_bodysize().raw(), 9.0))
    assert any("(Fiorina and Abrams, 2008)." in p for p in found), found
    assert any("shown by Conover" in p for p in found), found
    assert "Three competing definitions" in found, found  # (the subtitle is still its own)


def margin(page: RawPage, body: float) -> float:
    c = C.PageClassifier(page, body)
    c.furniture = frozenset()
    c.classify()
    return c.text_margin


def test_words_at_the_top_of_a_frame_without_a_title_still_set_the_margin():
    # (only a line right under a larger one starting where it starts is a subtitle: a plain
    # frame's first line in the title band, at 20 pt, is the margin its lines are measured by)
    page = Page(0)
    page.words("A plain frame opens high on the page with words", 20.0, 30.0, 10.91, "CMSS10")
    page.words("and goes on below them at the same margin.", 30.0, 44.0, 10.91, "CMSS10")
    assert margin(page.raw(), 10.9) == 20.0
    assert margin(r_bodysize().raw(), 9.0) != 13.19
