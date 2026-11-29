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
    assert overlay_steps(select_overlays(raw, "last"), list(range(6))) == "1-2 -> 3, 5 -> 6"
    # codereview12-5: read without its note pages (after pages 2, 4, 5 and 8 of the PDF given), the
    # pages are named as that PDF numbers them, a run of steps with its note pages between one range
    assert overlay_steps(select_overlays(raw, "last"), [0, 2, 3, 5, 6, 8]) == "1-3 -> 4, 7 -> 9"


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


def outline_deck(headline: bool) -> list[Slide]:
    """codereview12's outline2.tex: six counted frames in three sections, each section opening on
    an AtBeginSection outline in a [noframenumbering] frame (3 of the 6 labels), Madrid's
    footline and, with `headline`, its headline naming the section; no navigation symbols. Two
    untitled frames stand before an outline: a picture and a centred one-liner."""
    pages: list[Slide] = []

    def page(label: str, section: str) -> Slide:
        out = Slide(len(pages), label)
        if headline and section:
            out.words(section, 90.0, 6.5, SMALL)
        out.words("Alice Author", 44.0, 270.0, SMALL)
        out.words("Scheduling at the Edge", 151.0, 270.0, SMALL)
        out.words("March 2027", 281.0, 270.0, SMALL)
        out.words(f"{label} / 6", 346.0, 270.0, SMALL)
        pages.append(out)
        return out

    def outline(label: str, section: str) -> None:
        out = page(label, section)
        out.words("Outline", 8.5, 20.0, TITLE)
        for k, line in enumerate(("1 Problem", "2 Method", "3 Results")):
            out.words(line, 40.0, 110.0 + 28.0 * k, BODY)

    def frame(label: str, section: str, title: str, words: str) -> None:
        out = page(label, section)
        out.words(title, 8.5, 20.0, TITLE)
        for k, line in enumerate(words.split("|")):
            out.words(line, 20.0, 120.0 + 14.0 * k, BODY)

    frame("1", "", "Overview", "This talk places work near the data.")
    outline("1", "Problem")
    frame("2", "Problem", "Motivation", "Latency matters for users")
    frame("2", "Problem", "Motivation", "Latency matters for users|Clouds are far away")
    page("3", "Problem").image((108.85, 64.0, 253.98, 172.85), "7e82fe9a87e7762b")
    outline("3", "Method")
    frame("4", "Method", "Model", "We fit a queueing model to the traces.")
    page("5", "Method").words("Move the work, not the data.", 95.0, 114.0, TITLE)
    outline("5", "Results")
    frame("6", "Results", "Results", "Latency halves on every workload.")
    return pages


def test_an_untitled_frame_before_an_outline_on_half_the_labels_is_kept():
    """codereview12-1 (outline2.tex, Madrid, Berlin, Warsaw with symbols off; the default theme and
    metropolis too): the outline's title is drawn on 3 of 6 labels, half of them, so it was
    furniture and no title, the outline's title "" was the untitled picture's and one-liner's
    before it, whose number it shares, and both were dropped as its steps (2 of 10 pages
    lost). Only the \\pause of 'Motivation' is a step."""
    for headline in (False, True):
        assert kept(outline_deck(headline)) == [0, 1, 3, 4, 5, 6, 7, 8, 9]


def test_a_picture_added_on_a_step_shows_steps():
    """codereview12-2a (animpng.tex, symbols off): a \\pause between two pictures, the second step
    showing the first's picture and another under one title, is a step, so the PDF shows steps;
    a document showing none kept every page."""
    pages = [Slide(0, "1"), Slide(1, "2"), Slide(2, "2"), Slide(3, "3")]
    pages[0].words("Scheduling at the Edge", 80.0, 120.0, TITLE)
    for page in pages[1:3]:
        page.words("Two pictures", 53.3, 26.8, TITLE)
        page.image((40.0, 90.0, 160.0, 180.0), "7e82fe9a87e7762b")
    pages[2].image((180.0, 90.0, 300.0, 180.0), "be71c03a8881967f")
    pages[3].words("Conclusion", 53.3, 26.8, TITLE)
    assert kept(pages) == [0, 2, 3]
    # swapping the picture says nothing: two uncounted backups over two figures do too
    pages[1].images[0]["digest"] = "0123456789abcdef"
    pages[2].images.pop(0)
    assert kept(pages) == [0, 1, 2, 3]


def test_a_word_swapped_in_place_shows_steps():
    """codereview12-2b (oneword.tex, symbols off): "The cache hit rate is \\alt<2>{high}{low} under
    load." keeps 6 of 7 words, under `STEP_KEPT`, and "Median latency: \\only<1>{120}\\only<2>{40}
    ms." 3 of 4: a frame holding its number alone that swaps a word in place is stepping."""
    for before, after in (("The cache hit rate is low under load.", "The cache hit rate is high under load."),
                          ("Median latency: 120 ms.", "Median latency: 40 ms.")):
        frames = [("1", "", "Scheduling at the Edge"), ("2", "Hit rate", before), ("2", "Hit rate", after),
                  ("3", "Conclusion", "Edge placement halves the latency.")]
        assert kept(deck(frames, Bare())) == [0, 2, 3]
    # uncounted backups after a frame of another title are no such evidence
    frames = [("1", "Latency", "Our scheduler cuts the median latency"), ("1", "Backup", "Median latency: 120 ms."),
              ("1", "Backup", "Median latency: 40 ms.")]
    assert kept(deck(frames, Bare())) == [0, 1, 2]


def test_a_frame_shown_again_is_no_furniture():
    """codereview12-2c (again.tex, symbols off): \\againframe<2>{main} and \\againframe<3>{main} get
    labels of their own (3 and 5), so "Main result"'s items stood at one place on pages of 3
    labels, were furniture, and its \\item<2-> steps showed no step: 2 pages too many."""
    items = ["Latency drops by half", "Energy drops by a third", "Cost stays the same"]
    frames = [("1", "", "Scheduling at the Edge")] + [("2", "Main result", "|".join(items[:k])) for k in (1, 2, 3)] \
        + [("3", "Main result", "|".join(items[:2])), ("4", "Details", "The details are in the paper."),
           ("5", "Main result", "|".join(items)), ("6", "Summary", "We placed tasks at the edge.")]
    assert kept(deck(frames, Bare())) == [0, 3, 4, 5, 6, 7]
    # a sidebar drawn under every title is still furniture
    assert kept(deck(STEPPED + [("4", "Backup", "A 1|B 2"), ("4", "Backup", "C 3|D 4")], Sidebar())) == \
        [0, 2, 3, 4, 5, 6]


def test_a_sidebar_over_untitled_frames_is_furniture():
    """codereview13-1 (notitle2.tex, PaloAlto and Berkeley, symbols off): with no frame titled,
    the top quarter held the sidebar's own title alone, one heading under each of its spans, so
    the sidebar was no furniture: "Scheduling at the Edge" was every page's title, its words every
    page's own, and the [noframenumbering] "Thanks!" dropped "Questions?" as its step. Furniture
    is drawn under more than one heading only where frames have headings of their own."""
    frames = [("1", "", "Scheduling at the Edge|Alice Author"), ("2", "", "Latency matters for users of mobile apps."),
              ("3", "", "We fit a queueing model to the traces."), ("4", "", ""), ("4", "", "")]
    pages = deck(frames, Sidebar())
    pages[3].words("Questions?", 110.0, 145.0, 24.88)
    pages[4].words("Thanks!", 125.0, 145.0, 24.88)
    assert kept(pages) == [0, 1, 2, 3, 4]
    # a \pause in the untitled last frame is still a step of it
    pages = deck(frames, Sidebar())
    pages[3].words("Questions?", 110.0, 145.0, 24.88)
    pages[4].words("Questions?", 110.0, 145.0, 24.88)
    pages[4].words("Thanks!", 125.0, 180.0, 24.88)
    assert kept(pages) == [0, 1, 2, 4]
    # an untitled frame shown again (labels 2, 3 and 5 of 6) under the sidebar alone is still none
    items = ["Latency drops by half", "Energy drops by a third", "Cost stays the same"]
    again = [("1", "", "Scheduling at the Edge")] + [("2", "", "|".join(items[:k])) for k in (1, 2, 3)] \
        + [("3", "", "|".join(items[:2])), ("4", "", "The details are in the paper."),
           ("5", "", "|".join(items)), ("6", "", "We placed tasks at the edge.")]
    assert kept(deck(again, Sidebar())) == [0, 3, 4, 5, 6, 7]


def noted(pages: list[Slide], notes: dict[int, str]) -> list[str | None]:
    """The speaker notes of the pages `select_overlays` keeps, `notes` on the pages."""
    raws = [p.raw() for p in pages]
    for page in raws:
        page["notes"] = notes.get(page["index"])
    raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
                   "pages": raws}
    return [p.get("notes") for p in select_overlays(raw, "last")["pages"]]


def test_a_kept_page_carries_the_notes_of_its_dropped_steps():
    """codereview12-4 (two1n.tex, a handout with show notes): notes were carried to the next page
    by rules of their own, which took the uncounted second "Results" for a step of the first
    while select_overlays kept both: its slide said both notes. Notes go where the pages go."""
    handout = deck([("1", "Results", "Latency drops by half on all workloads."),
                    ("1", "Results", "Energy drops by a third on all workloads."), ("2", "Model", "One|Two")], Bare())
    assert noted(handout, {0: "Say the latency number.", 1: "Say the energy number."}) == \
        ["Say the latency number.", "Say the energy number.", None]
    # a frame's last step carries every step's note, once
    stepped = deck([("1", "Overlays", "First step"), ("1", "Overlays", "First step|Second step"),
                    ("1", "Overlays", "First step|Second step|Third"), ("2", "Elsewhere", "Something else")], Bare())
    assert noted(stepped, {0: "Every step.", 1: "Every step.\nOnly the second.", 2: "Every step.", 3: "Mine."}) == \
        ["Every step.\nOnly the second.", "Mine."]
    assert noted(stepped, {1: "Only the second."}) == ["Only the second.", None]
    # the uncounted outline after a figure-only frame takes none of its note
    pages = deck(STEPPED + [("4", "Architecture", ""), ("4", "Outline", "Introduction|Results")], Sidebar())
    assert noted(pages, {5: "Explain the three tiers."})[4:] == ["Explain the three tiers.", None]


def test_a_frame_shown_twice_shows_no_step():
    """codereview12 (questions.tex, a handout): "Questions?" after every part, the last one again
    in a [noframenumbering] copy of its number. The big "Questions?" stood under one title on 3
    labels, no furniture, so the copy kept every word of the page before: `surely_a_step`, and
    the gate dropped a page. A page drawing just what the one before drew shows no step; one
    drawing a covered item see-through does (\\setbeamercovered{transparent})."""
    frames = [("1", "", "Scheduling at the Edge"), ("2", "Problem", "Latency matters"), ("3", "Questions?", ""),
              ("4", "Method", "We fit a queueing model."), ("5", "Questions?", ""), ("6", "Results", "Latency halves."),
              ("7", "Questions?", ""), ("7", "Questions?", "")]
    pages = deck(frames, Bare())
    for page in pages:
        if page.spans[0]["text"] == "Questions?":
            page.words("Questions?", 110.0, 145.0, 24.88)
    assert kept(pages) == [0, 1, 2, 3, 4, 5, 6, 7]
    covered = deck([("7", "Summary", "Latency halves.|Energy too."), ("7", "Summary", "Latency halves.|Energy too.")],
                   Bare())
    covered[0].spans[-1]["alpha"] = covered[0].spans[-2]["alpha"] = 38
    for k, page in enumerate(covered):
        page.index = 6 + k
    assert kept(pages[:6] + covered) == [0, 1, 2, 3, 4, 5, 7]
