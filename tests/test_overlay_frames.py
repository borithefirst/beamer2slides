"""Which pages of a beamer PDF are steps of one frame (`extract.select_overlays`), on synthetic
pages with the geometry of the overlays2 hunt's reproducers (4:3 beamer, 362.83 x 272.13 pt):
mini frames in the headline."""

from beamer2slides.extract import navigation_frame, select_overlays
from beamer2slides.raw_types import RawDoc, RawLink, RawPage, RawSpan

W, H = 362.83, 272.13
TITLE, BODY, SMALL = 14.35, 10.91, 5.98
SANS = "LMSans10-Regular"


class Slide:
    """A page being drawn: words a word space apart, one span each, and links."""

    def __init__(self, index: int, label: str) -> None:
        self.index, self.label = index, label
        self.spans: list[RawSpan] = []
        self.links: list[RawLink] = []
        self.hidden: list[str] = []

    def words(self, text: str, x0: float, baseline: float, size: float) -> float:
        for word in text.split():
            w = 0.5 * size * len(word)
            self.spans.append({"id": f"p{self.index}s{len(self.spans)}", "text": word, "font": SANS, "size": size,
                               "color": "#000000", "alpha": 255, "origin": [x0, baseline],
                               "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
                               "dir": [1.0, -0.0], "smallcaps": False})
            x0 += w + 0.33 * size
        return x0

    def link(self, box: tuple[float, float, float, float], page: int) -> None:
        self.links.append({"bbox": list(box), "page": page})

    def raw(self) -> RawPage:
        out: RawPage = {"index": self.index, "label": self.label, "size": [W, H], "spans": self.spans,
                        "images": [], "drawings": [], "links": self.links, "frame_label": None}
        if self.hidden:
            out["hidden_text"] = self.hidden
        return out


def kept(pages: list[Slide]) -> list[int]:
    raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
                   "pages": [p.raw() for p in pages]}
    return [p["index"] for p in select_overlays(raw, "last")["pages"]]


def dots(targets: list[int], y: float) -> list[tuple[tuple[float, float, float, float], int]]:
    """A headline's mini frames (Berlin): a dot 4.8 x 4.9 pt per frame of the section, each
    overlapping the next by 0.8 pt, linking the frame's first page."""
    return [((8.5 + 4.0 * k, y, 12.5 + 4.0 * k + 0.8, y + 4.9), target) for k, target in enumerate(targets)]


def test_mini_frames_are_no_navigation_symbols():
    """overlays2-2 (r6_miniframes_appendix, Berlin, navigation symbols off): five one-page
    [noframenumbering] backups' dots link pages [1..5], and any four of them read as the frame
    symbol (b - 1, b, c, c + 1): pages 2 and 3 were one frame and 'Dataset details' was lost.
    Dresden's [0, 1, 2, 6, 7] split a four-step frame at its third step (r9)."""
    links = dots([1, 2, 3, 4, 5], 10.2)
    assert navigation_frame(links, 2, 5, H) is None
    # in the footer band too: dots whose targets never go back are no frame symbol
    footer = [((box[0], box[1] + 250.0, box[2], box[3] + 250.0), target) for box, target in links]
    assert navigation_frame(footer, 2, 5, H) is None
    # the navigation symbols themselves still say the frame: four abutting links in the footer
    symbols = [((254.4 + 5.0 * k, 253.0, 261.4 + 5.0 * k, 262.5), target) for k, target in enumerate((1, 2, 2, 3))]
    assert navigation_frame(symbols + links, 2, 5, H) == (2, 2)
    # five backups under Berlin's headline: every one is kept
    backups = [Slide(0, "1")]
    backups[0].words("Latency", 8.5, 45.8, TITLE)
    backups[0].words("Our scheduler cuts the median latency", 28.4, 140.4, BODY)
    for k, (title, words) in enumerate((("Proof of Lemma 1", "By induction on the number of tasks"),
                                        ("Dataset details", "Traces from 12 edge sites"),
                                        ("Hyperparameters", "Learning rate 0.01"),
                                        ("Energy", "Energy per request drops"),
                                        ("Failure cases", "Bursty arrivals"))):
        page = Slide(k + 1, "1")
        for box, target in links:
            page.link(box, target)
        page.words("Backup", 8.5, 9.0, SMALL)
        page.words(title, 8.5, 45.8, TITLE)
        page.words(words, 28.4, 140.4, BODY)
        backups.append(page)
    assert kept(backups) == [0, 1, 2, 3, 4, 5]
