"""Which pages of a beamer PDF are steps of one frame (`extract.select_overlays`), on synthetic
pages with the geometry of the overlays2 hunt's reproducers (4:3 beamer, 362.83 x 272.13 pt):
theme furniture outside the header and footer bands, mini frames in the headline, a title the
document draws on every frame, handouts."""

from beamer2slides.extract import navigation_frame, overlay_steps, select_overlays
from beamer2slides.raw_types import RawDoc, RawDrawing, RawImage, RawLink, RawPage, RawSpan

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
        self.images: list[RawImage] = []
        self.drawings: list[RawDrawing] = []

    def image(self, box: tuple[float, float, float, float], digest: str) -> None:
        self.images.append({"id": f"p{self.index}i{len(self.images)}", "bbox": list(box), "px": [400, 300],
                            "digest": digest})

    def rectangle(self, box: tuple[float, float, float, float], fill: str) -> None:
        x0, y0, x1, y1 = box
        self.drawings.append({"id": f"p{self.index}d{len(self.drawings)}", "type": "f", "items": "re",
                              "bbox": list(box), "fill": fill, "stroke": None, "width": None, "fill_opacity": 1.0,
                              "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
                              "path": [("re", [[x0, y0], [x1, y1]])]})

    def words(self, text: str, x0: float, baseline: float, size: float) -> float:
        for word in text.split():
            w = 0.5 * size * len(word)
            self.spans.append({"id": f"p{self.index}s{len(self.spans)}", "text": word, "font": SANS, "size": size,
                               "color": "#000000", "alpha": 255, "origin": [x0, baseline],
                               "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
                               "dir": [1.0, -0.0], "smallcaps": False})
            x0 += w + 0.33 * size
        return x0

    def turned(self, text: str, x0: float, top: float, size: float) -> None:
        """`text` turned 90° to read upwards, one span per glyph (as PDFium reads it), from `top` down."""
        for k, letter in enumerate(reversed(text.replace(" ", ""))):
            y0 = top + 0.6 * size * k
            self.spans.append({"id": f"p{self.index}s{len(self.spans)}", "text": letter, "font": SANS, "size": size,
                               "color": "#000000", "alpha": 255, "origin": [x0 + 0.75 * size, y0 + 0.6 * size],
                               "bbox": [x0, y0, x0 + size, y0 + 0.6 * size], "dir": [0.0, -1.0], "smallcaps": False})

    def link(self, box: tuple[float, float, float, float], page: int) -> None:
        self.links.append({"bbox": list(box), "page": page})

    def raw(self) -> RawPage:
        out: RawPage = {"index": self.index, "label": self.label, "size": [W, H], "spans": self.spans,
                        "images": self.images, "drawings": self.drawings, "links": self.links, "frame_label": None}
        if self.hidden:
            out["hidden_text"] = self.hidden
        return out


def kept(pages: list[Slide]) -> list[int]:
    raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
                   "pages": [p.raw() for p in pages]}
    return [p["index"] for p in select_overlays(raw, "last")["pages"]]


def deck(frames: list[tuple[str, str, str]], furniture: "Furniture") -> list[Slide]:
    """Pages of (`label`, `title`, `words`), each drawn with `furniture`."""
    out: list[Slide] = []
    for label, title, words in frames:
        page = Slide(len(out), label)
        furniture(page)
        if title:
            page.words(title, 53.3, 26.8, TITLE)
        for k, line in enumerate(words.split("|")):
            page.words(line, 59.0, 143.1 + 14.0 * k, BODY)
        out.append(page)
    return out


class Furniture:
    """What a theme draws on every page."""

    def __call__(self, page: Slide) -> None:
        raise NotImplementedError


class Sidebar(Furniture):
    """PaloAlto's sidebar (r1_sidebar_backups): the talk's title and author, its sections, at the
    left from 53.8 to 100 pt, outside the header and footer bands."""

    def __call__(self, page: Slide) -> None:
        page.words("Scheduling at", 4.4, 58.5, SMALL)
        page.words("the Edge", 10.6, 65.5, SMALL)
        page.words("Alice Author", 5.8, 78.7, SMALL)
        page.words("Introduction", 3.0, 96.3, SMALL)
        page.words("Results", 3.0, 103.3, SMALL)


class Bare(Furniture):
    def __call__(self, page: Slide) -> None:
        pass


# a counted frame with a \pause (the document's evidence that it has overlay steps), then
# frames of their own numbers, then [noframenumbering] backups sharing the last one's
STEPPED = [("1", "", "Scheduling at the Edge|Alice Author"),
           ("2", "Motivation", "Latency matters"), ("2", "Motivation", "Latency matters|Cloud is far"),
           ("3", "Approach", "Place tasks near users"), ("4", "Latency", "Our scheduler cuts the median latency")]


def test_a_sidebar_is_no_frames_own_words():
    """overlays2-1 (x_PaloAlto, 17 frames -> 15 slides): PaloAlto's sidebar words were each
    page's own, and two [noframenumbering] backups titled "Backup" after "Latency" shared 7 of
    the first one's 11 own words (0.64 >= 0.3): the first backup was lost. What a page draws at
    one place on pages of three labels is the document's, not the frame's."""
    pages = deck(STEPPED + [("4", "Backup", "A 1|B 2"), ("4", "Backup", "C 3|D 4")], Sidebar())
    assert kept(pages) == [0, 2, 3, 4, 5, 6]
    # a figure-only frame before a noframenumbering outline: its own words were the sidebar's 8
    pages = deck(STEPPED + [("4", "Architecture", ""), ("4", "Outline", "Introduction|Results")], Sidebar())
    assert kept(pages) == [0, 2, 3, 4, 5, 6]
    # a \pause in such a backup still is a step of it
    pages = deck(STEPPED + [("4", "Backup", "A 1"), ("4", "Backup", "A 1|B 2")], Sidebar())
    assert kept(pages) == [0, 2, 3, 4, 6]


class Watermark(Furniture):
    """r4_watermark_questions: a side panel's words turned 90° and CONFIDENTIAL turned 30° over
    the page's middle, one span per glyph."""

    def __call__(self, page: Slide) -> None:
        for k, letter in enumerate("ACME"):
            page.words(letter, 22.0, 180.0 - 9.0 * k, 12.0)
        for k, letter in enumerate("CONFIDENTIAL"):
            page.words(letter, 90.0 + 16.0 * k, 190.0 - 9.0 * k, 44.0)


def test_a_watermark_turned_glyph_by_glyph_is_no_frames_own_words():
    """overlays2-1 (r4): an untitled "Questions?" frame before an appendix backup had 16 own
    words, 15 of them the watermark's and the side panel's glyphs, all in the backup's body."""
    pages = deck(STEPPED + [("4", "", "Questions?"), ("4", "Backup: dataset", "Traces from 12 sites")], Watermark())
    assert kept(pages) == [0, 2, 3, 4, 5, 6]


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


class Headline(Furniture):
    """Dresden's headline (r8_headline_title): its sections' names at the top of every page and
    three rows of dots under them, which push the frame title down to 42.9-57.2 pt."""

    def __call__(self, page: Slide) -> None:
        for name, x0 in (("Introduction", 8.5), ("Design", 174.8), ("Evaluation", 326.4)):
            page.words(name, x0, 9.0, SMALL)


def headline_deck(frames: list[tuple[str, str, str]]) -> list[Slide]:
    out: list[Slide] = []
    for label, title, words in frames:
        page = Slide(len(out), label)
        Headline()(page)
        if title:
            page.words(title, 8.5, 54.1, TITLE)
        for k, line in enumerate(words.split("|")):
            page.words(line, 28.4, 95.2 + 14.0 * k, BODY)
        out.append(page)
    return out


def test_a_headline_or_a_stamp_drawn_on_every_frame_is_no_title():
    """overlays2-3 (r8_headline_title, Dresden): the frame title ends below the top fifth (57.2 >
    54.4 pt), so the headline's words were every page's title, and the figure-only 'Architecture'
    and the [noframenumbering] 'Components' after it held their number alone under one title:
    10 of 11 words shared, one frame. A DRAFT stamp at the top right (r5) the same."""
    frames = [("1", "Outline", "Introduction|Design"), ("2", "Motivation", "Latency matters"),
              ("2", "Motivation", "Latency matters|for users"), ("3", "Architecture", ""),
              ("3", "Components", "Three tiers: device, edge node, cloud"), ("4", "Latency", "Our scheduler cuts")]
    assert kept(headline_deck(frames)) == [0, 2, 3, 4, 5]
    stamped = deck(STEPPED + [("4", "Proof of Lemma 1", "By induction"), ("4", "Dataset details", "Traces")],
                   Stamp())
    assert kept(stamped) == [0, 2, 3, 4, 5, 6]
    # steps under one title are still one frame
    frames = [("1", "Outline", "Introduction|Design"), ("2", "Motivation", "Latency matters"),
              ("2", "Motivation", "Latency matters|for users"), ("3", "Latency", "Our scheduler cuts")]
    assert kept(headline_deck(frames)) == [0, 2, 3]


class Stamp(Furniture):
    """r5_stamp_title: a \\Huge DRAFT at the top right of every page, larger than the title."""

    def __call__(self, page: Slide) -> None:
        page.words("DRAFT", 290.0, 25.0, 24.79)


def test_turned_words_are_no_title():
    """b_appx2 under a custom side panel ("ACME Research Lab" turned 90°, \\large: 14.4 pt glyphs
    down the left edge), navigation symbols off: every page carries "Latency"'s label, so nothing
    is furniture by its frames, and the panel's glyphs in the top quarter were every page's title
    "L A I T". Five two-step [noframenumbering] backups were one frame, and one slide of six; nor
    are the glyphs a backup's own words where the next page draws them at the same place."""
    pages: list[Slide] = []
    for title, words in (("Latency", "Our scheduler cuts the median latency"), ("Proof of Lemma 1", "By induction"), ("Dataset details", "Traces"),
                         ("Hyperparameters", "Learning rate"), ("Energy", "Energy drops"), ("Failure cases", "Bursts")):
        for step in ((words,) if title == "Latency" else ("Step one.", "Step one.|" + words)):
            page = Slide(len(pages), "1")
            page.turned("ACME Research Lab", 22.0, 30.0, 14.4)
            page.words(title, 68.0, 26.8, TITLE)
            for k, line in enumerate(step.split("|")):
                page.words(line, 68.0, 143.1 + 14.0 * k, BODY)
            pages.append(page)
    assert kept(pages) == [0, 2, 4, 6, 8, 10]


def test_a_handout_keeps_every_page():
    """overlays2-4 (h_PaloAlto, hij3h_Dresden...): beamer draws no navigation symbols in a
    handout, and a handout has one page per frame; its [noframenumbering] frames share their
    number with the frame before, and the word tests lost them. Where no pair of pages sharing a
    number is surely a step (one title, the later page drawing all the earlier one's words and
    more, or showing what it hid), the PDF has no steps to drop."""
    handout = [("1", "", "Scheduling at the Edge|Alice Author"), ("2", "Motivation", "Latency matters|Cloud is far"),
               ("3", "Results", "Speedup 3x"), ("3", "Results", "Speedup on all workloads")]
    assert kept(deck(handout, Bare())) == [0, 1, 2, 3]
    # one step anywhere in it and the same pages are one frame (an \only swap under one title)
    stepped = handout[:1] + [("2", "Motivation", "Latency matters")] + handout[1:]
    assert kept(deck(stepped, Bare())) == [0, 2, 4]
    # words a step draws and hides, shown on the next, are a step too
    pages = deck(handout, Bare())
    pages[2].hidden = ["on all workloads"]
    assert kept(pages) == [0, 1, 3]


def test_the_overlay_log_says_which_pages_were_steps_of_which():
    pages = deck([("1", "Motivation", "Latency"), ("1", "Motivation", "Latency|matters"),
                  ("1", "Motivation", "Latency|matters|now"), ("2", "Results", "Fast"),
                  ("3", "Plan", "Ship"), ("3", "Plan", "Ship|it")], Bare())
    raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
                   "pages": [p.raw() for p in pages]}
    assert overlay_steps(select_overlays(raw, "last")) == "1-2 -> 3, 5 -> 6"


FIGURE = (120.19, 78.52, 242.65, 170.36)  # \includegraphics[width=0.4\textwidth] centred (r10)


def figure_page(index: int, label: str, digest: str, caption: str) -> Slide:
    """r10_same_words_new_figure's backup: "Accuracy over time" over a 400 x 300 px picture of
    `digest` (none for "") and a `caption` under it."""
    page = Slide(index, label)
    page.words("Accuracy over time", 53.3, 26.8, TITLE)
    if digest:
        page.image(FIGURE, digest)
    page.words(caption, 136.4, 182.6, BODY)
    return page


def test_a_backup_of_another_picture_under_the_same_words_is_kept():
    """overlays2-5 (r10, default theme, navigation symbols off; Madrid, metropolis and 17 more of
    713 PDFs): two [noframenumbering] backups "Accuracy over time" with one caption, over
    example-image-a.png and -b.png at one place, shared every word (3 of 3) and 400 x 300 px,
    and the first was lost; under example-image-a.pdf, a grey box with its letter, 3 of 4. A
    page whose pictures (by content) or whose words on them do not recur is another frame."""
    latency = Slide(0, "1")
    latency.words("Latency", 53.3, 26.8, TITLE)
    latency.words("Our scheduler cuts the median latency", 59.0, 143.1, BODY)
    pages = [latency, figure_page(1, "1", "7e82fe9a87e7762b", "Accuracy over time."),
             figure_page(2, "1", "be71c03a8881967f", "Accuracy over time.")]
    assert kept(pages) == [0, 1, 2]
    # in a PDF that shows overlay steps elsewhere (a \pause), where the word tests decide
    stepped = deck(STEPPED, Bare())
    backups = [figure_page(5, "4", "7e82fe9a87e7762b", "Accuracy over time."),
               figure_page(6, "4", "be71c03a8881967f", "Accuracy over time.")]
    assert kept(stepped + backups) == [0, 2, 3, 4, 5, 6]
    # the vector pictures: the same grey box, its own letter on it
    for page, letter in zip(backups, "AB"):
        page.images.clear()
        page.rectangle(FIGURE, "#bfbfbf")
        page.words(letter, 172.0, 135.0, 41.0)
    assert kept(stepped + backups) == [0, 2, 3, 4, 5, 6]


def test_a_step_that_keeps_its_picture_is_still_a_step():
    """The guards: a backup whose second step adds its caption under the same picture is one
    slide, and so is an \\only<1>{\\includegraphics{a}}\\only<2>{\\includegraphics{b}} in one
    counted frame, whether its navigation symbols say so or it holds its number alone."""
    stepped = deck(STEPPED, Bare())
    paused = [figure_page(5, "4", "7e82fe9a87e7762b", ""),
              figure_page(6, "4", "7e82fe9a87e7762b", "Accuracy over time.")]
    assert kept(stepped + paused) == [0, 2, 3, 4, 6]
    # a counted frame swapping its picture, the navigation symbols linking pages 1 to 2 as its frame
    swap = [Slide(0, "1"), figure_page(1, "2", "7e82fe9a87e7762b", "Accuracy over time."),
            figure_page(2, "2", "be71c03a8881967f", "Accuracy over time."), Slide(3, "3")]
    swap[0].words("Scheduling at the Edge", 80.0, 120.0, TITLE)
    swap[3].words("Thank you!", 150.0, 140.0, TITLE)
    for page in swap[1:3]:
        for k, target in enumerate((0, 1, 2, 3)):
            page.link((254.4 + 5.0 * k, 253.0, 259.4 + 5.0 * k, 262.5), target)
    assert kept(swap) == [0, 2, 3]
    # the same frame without symbols, its number its own, in a PDF with steps
    alone = [figure_page(5, "5", "7e82fe9a87e7762b", "Accuracy over time."),
             figure_page(6, "5", "be71c03a8881967f", "Accuracy over time.")]
    assert kept(stepped + alone) == [0, 2, 3, 4, 6]
