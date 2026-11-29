"""Visual hunt, fixer L: TikZ drawings rebuilt as native diagrams, overlay steps of one frame,
figures against theme furniture - on synthetic pages."""

import math
from pathlib import Path

import numpy as np
import numpy.typing as npt

from beamer2slides import pdf
from beamer2slides.classify import classify
from beamer2slides.emit_model import JsonMap, TemplateKey
from beamer2slides.extract import extract_page, navigation_frame, select_overlays
from beamer2slides.ir import DiagramElement, Element, Slide, deck_json, element_json
from beamer2slides.raw_types import PathItem, RawDoc, RawPage
from beamer2slides.render import load_png, render_backgrounds
from beamer2slides.google_types import slides_json

from .json_reads import jnum, jobj, jstr
from .test_charts_diagrams import H, W, Page, body_text, deck, lines, rect
from .test_hidden_text import one_page


# ---------------------------------------------------------------- overlay steps

TITLE_SIZE = 14.35


def step(index: int, label: str, title: str, words: str, extra_top: str) -> RawPage:
    """One overlay step's page: its title, `extra_top` (if any) in the top fifth, its words and a
    footline."""
    page = Page(index, label)
    page.text(title, 10, 20, size=TITLE_SIZE)
    if extra_top:
        page.text(extra_top, 200, 40, size=8)  # a label or subtitle inside the top fifth
    page.words(words, 30, 120)
    page.words("A. Author Short title 2026", 30, 250, size=6)
    return page.raw()


def kept(*pages: RawPage) -> list[int]:
    raw: RawDoc = {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
                   "pages": list(pages)}
    return [p["index"] for p in select_overlays(raw, "last")["pages"]]


def test_a_label_drawn_in_the_top_band_on_one_step_does_not_split_the_frame():
    # (Dijkstra: a distance label over a top vertex changes from step to step)
    words = "vertices s a b c t are relaxed in order of distance"
    assert kept(step(0, "4", "Dijkstra", words, "d = inf"), step(1, "4", "Dijkstra", words, "d = 3"),
                step(2, "4", "Dijkstra", words + " done", "d = 8")) == [2]


def paused() -> tuple[RawPage, RawPage]:
    """Two steps of a frame of its own number (pages 100 and 101, label "0"), the second drawing
    the first's words and more (a \\pause): the PDF shows overlay steps (`surely_a_step`), and a
    pair of pages sharing a number is judged by the word tests. A PDF that shows none (a handout:
    one page per frame) keeps every page."""
    return step(100, "0", "Intro", "Latency matters", ""), step(101, "0", "Intro", "Latency matters for users", "")


def test_a_framesubtitle_that_changes_per_step_does_not_split_the_frame():
    a = step(0, "3", "Regular expressions", "identifiers letters digits", "Identifiers")
    b = step(1, "3", "Regular expressions", "identifiers letters digits numbers", "Numbers")
    assert kept(*paused(), a, b) == [101, 1]


def test_a_step_that_swaps_most_of_its_words_under_the_same_title_is_the_same_frame():
    a = step(0, "4", "Three noise regimes", "Read noise dominated at low flux the variance is constant", "")
    b = step(1, "4", "Three noise regimes", "Shot noise grows with the signal at low flux Poisson applies", "")
    assert kept(*paused(), a, b) == [101, 1]
    # in a PDF showing no step anywhere (a handout), the two are frames
    assert kept(a, b) == [0, 1]


def test_a_title_changed_by_only_keeps_the_frame_when_nearly_everything_else_stays():
    words = "Which of these sorts is stable merge quick heap insertion selection"
    assert kept(step(0, "10", "Quiz", words, ""), step(1, "10", "Quiz: answer", words, "")) == [1]


def test_uncounted_frames_sharing_a_number_stay_apart():
    title = step(0, "1", "", "Fatigue of welded joints Maria Lindqvist University", "")
    outline = step(1, "1", "Outline", "Motivation Method Results Conclusion", "")
    assert kept(title, outline) == [0, 1]
    # the pages of a frame with allowframebreaks: beamer's continuation text on the second
    a = step(0, "9", "References", "Smith 2019 Deep sets Jones 2020 Graph networks Brown 2021", "")
    b = step(1, "9", "References (cont.)", "Kipf 2017 Semi supervised Velickovic 2018 attention Xu 2019", "")
    assert kept(a, b) == [0, 1]


def madrid_footline(page: Page, counter: str) -> None:
    """Madrid's footline as r_toc_nonum draws it: author, short title, date, frame counter."""
    for words, x0 in (("Alice Author (UoX)", 33.4), ("Edge Scheduling", 159.6), ("March 2027", 280.8)):
        page.words(words, x0, H - 1.5, size=5.98)
    page.text(counter, 345.9, H - 1.5, size=5.98)


def test_a_figure_frame_before_an_uncounted_outline_is_no_step_of_it():
    """r_toc_nonum (Madrid, an AtBeginSection outline [noframenumbering]): the outline after the
    figure-only "Architecture" frame shares its number and 10 of its 11 words, all footline;
    the frame was dropped as a step of the outline, and its note went there."""
    figure = Page(0, "1")
    figure.text("Architecture", 8.5, 20.0, size=TITLE_SIZE)
    figure.draw(rect(60, 60, 300, 200))
    madrid_footline(figure, "1 / 2")
    outline = Page(1, "1")
    outline.text("Outline", 8.5, 20.0, size=TITLE_SIZE)
    outline.words("1 Introduction", 11.2, 114.0)
    outline.words("2 Results", 11.2, 165.0)
    madrid_footline(outline, "1 / 2")
    assert kept(figure.raw(), outline.raw()) == [0, 1]
    # a step that changes its title keeps its frame, the footline left out of what it keeps
    quiz, answer = Page(0, "4"), Page(1, "4")
    for page, title in ((quiz, "Quiz"), (answer, "Quiz: answer")):
        page.text(title, 8.5, 20.0, size=TITLE_SIZE)
        page.words("Which of these sorts is stable merge quick heap", 11.2, 114.0)
        madrid_footline(page, "4 / 9")
    assert kept(quiz.raw(), answer.raw()) == [1]


# r_toc_nonum's navigation symbols on its page 1 (of 0-3): the slide, frame, subsection, section
# and document symbols' links, each (x0, target page)
NAVIGATION = ((232.4, 0), (246.4, 2), (254.4, 0), (259.4, 1), (264.4, 1), (269.4, 2), (275.4, 0), (280.4, 0),
              (285.4, 1), (290.4, 2), (296.4, 0), (301.4, 0), (306.4, 1), (311.4, 2), (318.4, 0), (327.4, 3))


def navigated(page: RawPage, frame: tuple[int, int], last: int) -> RawPage:
    """`page` with beamer's navigation symbols linking its frame's pages (`frame`: first and last
    page; the slide symbol the pages around this one, a section around the whole document)."""
    i, (first, end) = page["index"], frame
    targets = [max(i - 1, 0), min(i + 1, last), max(first - 1, 0), first, end, min(end + 1, last),
               0, 0, last, last, 0, 0, last, last, 0, last]
    page["links"] = [{"bbox": [x0, 253.0, x0 + 7.0, 262.5], "page": t} for (x0, _), t in zip(NAVIGATION, targets)]
    return page


def test_the_navigation_symbols_say_which_pages_are_one_frame():
    links = [((x0, 253.0, x0 + 7.0, 262.5), target) for x0, target in NAVIGATION]
    assert navigation_frame(links, 1, 3, H) == (1, 1)  # not the section's (0, 3) nor the slide's
    assert navigation_frame(links[:2], 1, 3, H) is None
    # two noframenumbering backups titled alike (r_backup2): their tables share a third of the words
    a, b = Page(1, "2"), Page(2, "2")
    for page, rows in ((a, "Run Error 1 0.12 2 0.15"), (b, "Run Size 1 100 2 200")):
        page.text("Extra results", 8.5, 20.0, size=TITLE_SIZE)
        page.words(rows, 60.0, 120.0)
    results = navigated(step(0, "2", "Results", "Latency drops by 30%", ""), (0, 0), 2)
    assert kept(results, navigated(a.raw(), (1, 1), 2), navigated(b.raw(), (2, 2), 2)) == [0, 1, 2]
    # steps of one frame link to the same frame, whatever \only swapped
    c = step(1, "4", "Three noise regimes", "Read noise dominated at low flux the variance is constant", "")
    d = step(2, "4", "Three noise regimes", "Shot noise grows with the signal at low flux Poisson applies", "")
    assert kept(results, navigated(c, (1, 2), 2), navigated(d, (1, 2), 2)) == [0, 2]


def titled_step(index: int, label: str, title: str, lines: tuple[str, ...]) -> Page:
    """A step under Madrid's frame title and footline, its `lines` of words 20 pt apart."""
    page = Page(index, label)
    page.words(title, 8.5, 20.0, size=TITLE_SIZE)
    for k, line in enumerate(lines):
        page.words(line, 30.0, 48.0 + 20.0 * k, size=8.97)
    madrid_footline(page, f"{label} / 3")
    return page


def test_a_frame_whose_title_changes_from_step_to_step_is_one_frame():
    """\\frametitle<1>{Question}\\frametitle<2>{Answer} over "Two plus two? \\pause Four." under
    Madrid's footline: the question kept 3 of its 4 own words, its title the one it lost (0.75 <
    0.8), and both steps became slides."""
    intro = step(0, "1", "Intro", "Some words of an intro frame to start", "")
    question = titled_step(1, "2", "Question", ("Two plus two?",)).raw()
    answer = titled_step(2, "2", "Answer", ("Two plus two? Four.",)).raw()
    end = step(3, "3", "End", "Done.", "")
    assert kept(intro, question, answer, end) == [0, 2, 3]
    # \only<1>{...}\only<2>{...} swapping the words too: one frame by its navigation symbols alone
    question = titled_step(1, "2", "Question", ("What is the sum of two and two?",)).raw()
    answer = titled_step(2, "2", "Answer", ("Four, as everyone knows.",)).raw()
    assert kept(intro, question, answer, end) == [0, 1, 2, 3]
    frames = ((0, 0), (1, 2), (1, 2), (3, 3))
    assert kept(*(navigated(p, f, 3) for p, f in zip((intro, question, answer, end), frames))) == [0, 2, 3]


def test_a_title_page_before_an_uncounted_outline_is_no_step_of_it():
    """madnonav (Madrid, navigation symbols off, an AtBeginSection outline [noframenumbering]):
    the title page's title, author and date, all 7 of its own words, are the outline's footline,
    and it was dropped as a step of the outline. On a [plain] title page too, with no footline."""
    for plain in (False, True):
        title = Page(0, "1")
        for words, x0, baseline in (("Edge Scheduling", 146.0, 93.0), ("Alice Author", 159.0, 136.0),
                                    ("(UoX)", 165.0, 150.0), ("March 2027", 154.0, 177.0)):
            title.words(words, x0, baseline, size=10.91)
        if not plain:
            madrid_footline(title, "1 / 9")
        outline = titled_step(1, "1", "Outline", ("1 Introduction", "2 Results"))
        assert kept(title.raw(), outline.raw(), step(2, "2", "Results", "Latency drops", "")) == [0, 1, 2], plain
    # a step whose words recur in the next one's body still is one
    quiz = titled_step(0, "4", "Quiz", ("Which sort is stable?",)).raw()
    answer = titled_step(1, "4", "Quiz: answer", ("Which sort is stable? Merge sort.",)).raw()
    assert kept(quiz, answer) == [1]


def backup(index: int, title: str, rows: tuple[str, ...]) -> Page:
    """A page of v5_backups (Madrid, navigation symbols off, label "1" on every page): its title,
    its `rows` of a centred table, the footline."""
    page = Page(index, "1")
    page.words(title, 8.5, 20.1, size=TITLE_SIZE)
    for k, row in enumerate(rows):
        page.words(row, 169.1, 121.2 + 13.6 * k)
    madrid_footline(page, "1 / 1")
    return page


def test_uncounted_backups_titled_alike_are_two_frames():
    """variations-5: two [noframenumbering] backups titled "Backup" after the counted "Latency",
    navigation symbols off: all three pages are labelled "1", and the backups' tables "A 1 B 2" and
    "C 3 D 4" shared 12 of their 15 words, title and footline: the first backup was lost."""
    latency = backup(0, "Latency", ("Median latency drops by a third.",)).raw()
    a = backup(1, "Backup", ("A 1", "B 2")).raw()
    b = backup(2, "Backup", ("C 3", "D 4")).raw()
    assert kept(latency, a, b) == [0, 1, 2]
    # a \pause in such a frame still is a step of it, and so is a step with no words of its own
    # (an image \only swapped) where the PDF shows steps; a third image-only backup after them
    # would be taken for one. Where it shows none (a handout), image-only backups are two.
    assert kept(latency, backup(1, "Backup", ("A 1",)).raw(), backup(2, "Backup", ("A 1", "B 2")).raw()) == [0, 2]
    assert kept(*paused(), latency, backup(1, "Backup", ()).raw(), backup(2, "Backup", ()).raw()) == [101, 0, 2]
    assert kept(latency, backup(1, "Backup", ()).raw(), backup(2, "Backup", ()).raw()) == [0, 1, 2]
    # an \only swapping its whole body there is two slides, both shown rather than one lost
    alpha = backup(1, "Backup", ("Alpha body one two three",)).raw()
    beta = backup(2, "Backup", ("Beta copy four five six",)).raw()
    assert kept(latency, alpha, beta) == [0, 1, 2]
    # where the navigation symbols put both in one frame, they are one
    frames = ((0, 0), (1, 2), (1, 2))
    assert kept(*(navigated(p, f, 2) for p, f in zip((latency, alpha, beta), frames))) == [0, 2]
    # in a frame that holds its number alone, the swap is one frame as before (t1's "Results"
    # \only<1>{x}\only<2>{y}: the title and the footline are a third of its words; t1 shows other
    # steps)
    before = backup(0, "Latency", ("Median latency drops by a third.",))
    before.label = "12"
    x, y = Page(1, "13"), Page(2, "13")
    for page, word in ((x, "x"), (y, "y")):
        page.words("Results", 8.5, 20.1, size=TITLE_SIZE)
        page.words(word, 30.0, 121.2)
        madrid_footline(page, "13 / 14")
    assert kept(*paused(), before.raw(), x.raw(), y.raw()) == [101, 0, 2]


def test_the_pages_of_an_uncounted_frame_with_breaks_stay_apart():
    """[allowframebreaks,noframenumbering] references under Madrid: both pages share the frame
    number and link to one frame, but beamer's continuation ends the same title ("References I",
    "References II"; "Literature", "Literature (cont.)") and they share 0.58 of their entries'
    words (Journal of Systems, Proc. of SysConf)."""
    first = ("A. Smith. Scheduling with deadlines. Journal of Systems, 2019.",
             "B. Jones. Load balancing at the edge. Proc. of EdgeConf, 2020.",
             "C. Brown. Failure models for small clusters. Proc. of SysConf, 2021.",
             "D. White. Latency under bursts. Journal of Networks, 2018.",
             "E. Green. Predictable systems. Proc. of SysConf, 2022.")
    second = ("L. Lime. Hourly reports. Journal of Networks, 2016.",
              "M. Plum. Small cluster failures. Proc. of SysConf, 2015.",
              "N. Rose. Queues and ticks. Journal of Systems, 2014.",
              "O. Sand. Scheduling at the edge. Proc. of EdgeConf, 2021.",
              "P. Moss. Deadline scheduling for systems. Journal of Systems, 2019.")
    results = step(0, "1", "Results", "Latency drops by 30%", "")
    for titles in (("References I", "References II"), ("Literature", "Literature (cont.)")):
        a = titled_step(1, "1", titles[0], first).raw()
        b = titled_step(2, "1", titles[1], second).raw()
        frames = ((0, 0), (1, 2), (1, 2))
        assert kept(*(navigated(p, f, 2) for p, f in zip((results, a, b), frames))) == [0, 1, 2], titles


# ---------------------------------------------------------------- diagrams

def page_slide(p: Page) -> Slide:
    """The page classified: the contract's slide, as classify returns it."""
    return deck(p)["slides"][0]


def elements(p: Page) -> list[Element]:
    return page_slide(p)["elements"]


def diagram_of(p: Page) -> DiagramElement:
    for e in elements(p):
        if e["kind"] == "diagram":
            return e
    raise AssertionError("no diagram on the page")


def node_texts(diagram: DiagramElement) -> list[str]:
    return ["".join(r["text"] for par in n["paragraphs"] for r in par) for n in diagram["nodes"] if n["paragraphs"]]


def test_edge_labels_whose_baselines_round_apart_stay_two_labels():
    """Two arrows' labels on one line, their baselines a fifth of a point apart: sorted by the
    rounded baseline the right one came first, and the one-sided gap joined the left one to it
    across the node between ("connect SYN+ACK")."""
    p = Page()
    for x0, x1, name in ((40.8, 108.8, "CLOSED"), (143.7, 211.7, "SYN_SENT"), (246.5, 318.4, "ESTABLISHED")):
        p.draw(rect(x0, 83.8, x1, 106.5), type="s", stroke="#000000", width=0.4)
        p.text(name, x0 + 6, 98, 7.97)
    p.draw(lines((109.2, 95.1), (142.1, 95.1)), type="s", stroke="#000000", width=0.8)
    p.draw(lines((212.1, 95.1), (245.0, 95.1)), type="s", stroke="#000000", width=0.8)
    p.text("connect", 113.0, 90.6, 5.98)
    p.text("SYN+ACK", 216.0, 90.4, 5.98)
    body_text(p)
    labels = node_texts(diagram_of(p))
    assert "connect" in labels and "SYN+ACK" in labels, labels


def pipeline(p: Page) -> None:
    """Two boxes and an arrow between them: a native diagram when nothing is see-through. The
    page's drawings 0 and 1 are the boxes, 2 the arrow."""
    for x0 in (62, 150):
        p.draw(rect(x0, 70, x0 + 62, 100), type="fs", fill="#ffffff", stroke="#23373b", width=0.8)
    p.text("Raw", 80, 88, 7.97)
    p.text("Model", 165, 88, 7.97)
    p.draw(lines((124, 85), (150, 85)), type="s", stroke="#23373b", width=0.8)
    body_text(p)


def test_see_through_nodes_and_lines_keep_a_diagram_a_picture():
    """opacity=0.3 on the steps still to come: native shapes came out opaque."""
    p = Page()
    pipeline(p)
    assert any(e["kind"] == "diagram" for e in elements(p))
    for key in ("fill_opacity", "stroke_opacity", "soft_mask"):
        p = Page()
        pipeline(p)
        if key == "fill_opacity":
            p.drawings[1]["fill_opacity"] = 0.302  # a box
        elif key == "stroke_opacity":
            p.drawings[2]["stroke_opacity"] = 0.302  # the arrow
        else:
            p.drawings[2]["soft_mask"] = True
        els = elements(p)
        assert not any(e["kind"] == "diagram" for e in els) and any(e["kind"] == "image" for e in els), key


def test_a_qr_code_is_one_picture_not_hundreds_of_rules():
    """426 black modules of a QR code became 426 native rectangles, the code no longer scanned
    as one piece and cost a request each."""
    p = Page()
    for i in range(12):
        for j in range(12):
            if (i + 2 * j) % 3:
                p.draw(rect(300 + 4 * j, 80 + 4 * i, 304 + 4 * j, 84 + 4 * i), fill="#000000")
    body_text(p)
    els = elements(p)
    assert not any(e.get("role") == "rule" for e in els) and any(e["kind"] == "image" for e in els)
    p = Page()  # a few swatches stay shapes
    for j in range(4):
        p.draw(rect(300 + 12 * j, 80, 310 + 12 * j, 90), fill="#1f77b4")
    body_text(p)
    assert not any(e["kind"] == "image" for e in elements(p))


def quadrants(p: Page, dividers_first: bool) -> None:
    """A 2x2 priority matrix: four tinted quadrants, grey dividers on their shared edges."""
    def dividers():
        p.draw(lines((227.85, 45.09), (227.85, 215.17)), type="s", stroke="#808080", width=0.4)
        p.draw(lines((100.29, 130.13), (355.41, 130.13)), type="s", stroke="#808080", width=0.4)
    if dividers_first:
        dividers()
    for (x0, y0, x1, y1), fill in (((100.29, 45.09, 227.85, 130.13), "#dff1df"), ((227.85, 45.09, 355.41, 130.13), "#e4eff6"),
                                   ((100.29, 130.13, 227.85, 215.17), "#f0f0f0"), ((227.85, 130.13, 355.41, 215.17), "#fae5e5")):
        p.draw(lines((x0, y0), (x1, y0), (x1, y1), (x0, y1), closed=True), fill=fill)
    if not dividers_first:
        dividers()
    p.words("Quick wins", 137, 60)
    p.words("Major projects", 255, 60)


def test_a_panel_under_lines_drawn_after_it_stays_in_the_background():
    """The matrix's dividers run on the quadrants' shared edges, drawn after them: as native
    panels the quadrants hid them (half each)."""
    p = Page()
    quadrants(p, dividers_first=False)
    assert not any(e["kind"] == "shape" for e in elements(p))
    p = Page()
    quadrants(p, dividers_first=True)  # drawn before: under the fills in the PDF too
    assert sum(e["kind"] == "shape" for e in elements(p)) == 4


def test_bars_of_an_xbar_chart_are_part_of_its_picture():
    """Three series of an xbar chart, one rectangle per bar, the long ones wider than a quarter
    of the page: they were panels, cut off the chart's picture and set on top of it."""
    p = Page()
    p.draw(lines((139.44, 98.3), (139.44, 172.0)), type="s", stroke="#000000", width=0.4)  # the y axis, no x axis
    for y0, x1 in ((101.1, 303.1), (104.7, 295.4), (108.2, 299.2), (157.8, 233.0)):
        p.draw(rect(139.4, y0, x1, y0 + 3.55), fill="#1f77b4")
    p.words("Food", 110, 108)
    p.words("Rent", 110, 161)
    body_text(p)
    slide = page_slide(p)
    els = slide["elements"]
    assert not slide["panels"] and not any(e["kind"] == "shape" for e in els), [e["kind"] for e in els]
    fig = next(e for e in els if e["kind"] in ("image", "diagram"))  # (a picture in a real chart, with its ticks)
    assert fig["bbox"][2] >= 303 and fig["bbox"][3] >= 161
    p = Page()  # a code listing's frame: its top and bottom strips are no bar series
    p.draw(rect(12.91, 71.1, 252.43, 74.49), fill="#f5f5f5")
    p.draw(lines((13.11, 71.1), (13.11, 74.49)), type="s", stroke="#b3b3b3", width=0.4)
    p.draw(rect(12.91, 184.08, 252.43, 187.47), fill="#f5f5f5")
    p.draw(lines((13.11, 184.08), (13.11, 187.47)), type="s", stroke="#b3b3b3", width=0.4)
    body_text(p)
    assert len(page_slide(p)["panels"]) == 2


def test_a_box_of_a_footline_of_boxes_is_theme_not_a_figure():
    """author | title | date | page: the date's box, too narrow to be theme artwork alone,
    was a figure and the date a label baked into the background."""
    p = Page()
    for (x0, x1), fill, text in (((0, 150), "#001f5c", "J. Miller"), ((150, 317.48), "#00307f", "Fatigue of welded joints"),
                                 ((317.48, 399.11), "#002866", "12 Nov 2026"), ((399.11, W), "#001f5c", "5 / 9")):
        p.draw(rect(x0, 246.09, x1, H), fill=fill)
        p.words(text, x0 + 6, 252.3, size=5.98)
    body_text(p, 120)
    slide = page_slide(p)
    assert not any(e["kind"] in ("image", "shape") for e in slide["elements"]), [e["kind"] for e in slide["elements"]]
    assert not any(b["reason"] == "figure" for b in slide["left_in_background"]), slide["left_in_background"]


def chart_over_footline(band_first: bool) -> Element:
    p = Page()
    footline = lambda: [p.draw(rect(x0, 246.48, x1, H), fill=fill) for x0, x1, fill in
                        ((0, 151.18, "#a30000"), (151.18, 302.36, "#ececec"), (302.36, W, "#d9d9d9"))]
    if band_first:
        footline()
    p.draw(lines((111.1, 42.8), (111.1, 235.4), (390.1, 235.4)), type="s", stroke="#000000", width=0.4)
    p.draw(lines((115, 60), (200, 150), (380, 220)), type="s", stroke="#0000ff", width=0.8)
    p.words("10", 126.6, 248.5, size=10.9)  # an x tick label reaching under the band
    p.words("10", 250.6, 248.5, size=10.9)
    if not band_first:
        footline()
    body_text(p, 30)
    return next(e for e in elements(p) if e["kind"] == "image")


def test_a_figure_ends_where_a_footline_drawn_after_it_begins():
    """The chart's tick labels reach under the footline, which the PDF draws over them: the
    picture reached into the band and showed its colours over the footline's texts."""
    assert chart_over_footline(band_first=False)["bbox"][3] == 246.48
    assert chart_over_footline(band_first=True)["bbox"][3] > 250  # the chart is drawn over it


def test_a_logo_in_the_sidebar_corner_is_not_the_first_word_of_the_title():
    """Berkeley with a \\logo of text: the logo's word on the corner square joined the frame title
    in the headline beside it ('UofT  Sensor network'), which then started at the sidebar."""
    p = Page()
    p.draw(rect(0, 44.83, 44.83, 246.75), fill="#3333b3")  # the sidebar
    p.draw(rect(0, 0, W, 44.83), fill="#adade0")         # the headline
    p.draw(rect(0, 0, 44.83, 44.83), fill="#8585d1")     # their corner, the logo on it
    p.draw(rect(7.55, 15.97, 37.28, 28.86), fill="#ffffff")
    p.text("UofT", 10.54, 26.0, size=9.96, color="#000080")
    p.words("Sensor network", 53.34, 26.0, size=14.35)
    body_text(p, 120)
    titles: list[str] = []
    for e in elements(p):
        if e.get("role") == "title":
            assert e["kind"] == "text", e["kind"]
            titles.append(" ".join("".join(r["text"] for r in par["runs"]) for par in e["paragraphs"]))
    assert titles == ["Sensor network"]


def test_a_logo_beside_the_last_line_is_no_hole_in_it():
    """Darmstadt's \\logo of words in the bottom-right corner, right of the last references
    line: it became a hole at that line's end, and the box as wide as the logo's right edge."""
    p = Page()
    body_text(p, 120)
    p.words("[8] N. Entezari, S. A. Al-Sayouri and E. E. Papalexakis. All you", 28.35, 232, size=7.97)
    end = p.words("need is low (rank): defending against adversarial attacks. WSDM, 2020.", 42.49, 241.5, size=7.97)
    p.draw(rect(end + 10, 234.2, end + 25, 241.7), fill="#cc0000")
    p.text("ETH", end + 12, 240.7, size=4.98, color="#ffffff")
    els = elements(p)
    assert not any(e["kind"] == "image" for e in els), [(e["kind"], e.get("role")) for e in els]
    last = next(e for e in els if e["kind"] == "text" and "2020." in str(e["paragraphs"]))
    assert last["bbox"][2] <= end + 1


def rounded(x0: float, y0: float, x1: float, y1: float, r: float) -> list[PathItem]:
    k = 0.448 * r
    return [("l", [[x0 + r, y0], [x1 - r, y0]]), ("c", [[x1 - r, y0], [x1 - r + k, y0], [x1, y0 + r - k], [x1, y0 + r]]),
            ("l", [[x1, y0 + r], [x1, y1 - r]]), ("c", [[x1, y1 - r], [x1, y1 - r + k], [x1 - r + k, y1], [x1 - r, y1]]),
            ("l", [[x1 - r, y1], [x0 + r, y1]]), ("c", [[x0 + r, y1], [x0 + r - k, y1], [x0, y1 - r + k], [x0, y1 - r]]),
            ("l", [[x0, y1 - r], [x0, y0 + r]]), ("c", [[x0, y0 + r], [x0, y0 + r - k], [x0 + r - k, y0], [x0 + r, y0]])]


def test_rounded_nodes_keep_their_corner_radius():
    """rounded corners=3pt: the node got Slides' default rounding (a sixth of its short side)."""
    from beamer2slides.emit import FontMapper, diagram_requests, element_template_keys

    p = Page()
    for x0, name in ((40, "Cohort"), (160, "Treatment arm")):  # the second too wide to go inside
        p.draw(rounded(x0, 80, x0 + 60, 110, 3), type="fs", fill="#eeeeee", stroke="#000000", width=0.4)["corners"] = \
            {"tl": 3.0, "tr": 3.0, "bl": 3.0, "br": 3.0}
        p.text(name, x0 + 3, 98, 7.97)
    p.draw(lines((100, 95), (160, 95)), type="s", stroke="#000000", width=0.4)
    body_text(p)
    el = diagram_of(p)
    assert [n.get("radius") for n in el["nodes"] if n["shape"]] == [3.0, 3.0]
    assert element_template_keys(element_json(el), 1.0) == [("ROUND_RECTANGLE", 0.1, None)] * 2
    asked: list[TemplateKey] = []

    def template(key: TemplateKey) -> JsonMap:
        asked.append(key)
        return {"id": "tpl", "w": 100, "h": 100}

    reqs = [slides_json(r) for r in diagram_requests(element_json(el), "s", "d", 1.0, FontMapper(), template=template)]
    assert asked == [("ROUND_RECTANGLE", 0.1, None)] * 2
    made = [jstr(r, "createShape", "shapeType") for r in reqs if "createShape" in r]
    assert made and set(made) == {"TEXT_BOX"}, made  # labels in their own boxes; both nodes copied


def test_a_horizontal_first_elbow_is_written_from_its_other_end():
    """-| as bentConnector3 at adj 1 came out with its turn halfway (three segments); the adj 0
    template draws |- right, so a -| elbow is that one run backwards, its head at its start."""
    from beamer2slides.emit import FontMapper, diagram_requests, element_template_keys

    p = Page()
    for x0, y0, name in ((20, 40, "Lexer"), (120, 100, "Parser")):
        p.draw(rect(x0, y0, x0 + 40, y0 + 20), type="s", stroke="#000000", width=0.4)
        p.text(name, x0 + 8, y0 + 13, 7.97)
    p.draw(lines((60, 50), (140, 50), (140, 97)), type="s", stroke="#000000", width=0.4)  # -| into Parser's top
    p.draw(lines((137.5, 96), (140, 100), (142.5, 96), (140, 97), closed=True), type="fs", fill="#000000",
           stroke="#000000", width=0.4)
    body_text(p)
    el = diagram_of(p)
    (ln,) = el["lines"]
    # (the head's tip, where its 0.4 pt mitred outline ends: 0.38 pt past its path)
    assert ln.get("bend") == "vh" and ln["from"] == [140, 100.38] and ln.get("via") == [140, 50] and ln["to"] == [60, 50]
    assert (ln["arrow_from"], ln["arrow_to"]) == ("STEALTH_ARROW", None)
    assert element_template_keys(element_json(el), 1.0)[-1] == ("BENT_CONNECTOR", 0.0, None)

    def template(key: TemplateKey) -> JsonMap:
        return {"id": "tpl", "w": 100, "h": 100}

    reqs = [slides_json(r) for r in diagram_requests(element_json(el), "s", "d", 1.0, FontMapper(), template=template)]
    move = next(jobj(r, "updatePageElementTransform", "transform") for r in reqs if "updatePageElementTransform" in r)
    assert (move["translateX"], move["translateY"]) == (140 * 12700, round(100.38 * 12700))
    assert move["scaleX"] == -0.8 and abs(jnum(move, "scaleY") + 0.5038) < 1e-6
    heads = next(jobj(r, "updateLineProperties", "lineProperties") for r in reqs if "updateLineProperties" in r)
    assert (heads["startArrow"], heads["endArrow"]) == ("STEALTH_ARROW", "NONE")
    ends = [jobj(r, "updateLineProperties", "lineProperties") for r in reqs if "updateLineProperties" in r][-1]
    assert (jstr(ends, "startConnection", "connectedObjectId") == "d_n1"
            and jstr(ends, "endConnection", "connectedObjectId") == "d_n0")


def test_a_turned_stamp_keeps_its_letters_where_it_crosses_native_words(tmp_path: Path) -> None:
    """A pink DRAFT turned 25 degrees over the bullets (tikz overlay): a turned glyph's box is far
    larger than its ink, and the words' x-height bands switched off the F and T it met."""
    c, s = math.cos(math.radians(25)), math.sin(math.radians(25))
    content = (b"BT /F1 12 Tf 20 150 Td (Native words run across the page under a stamp) Tj ET\n"
               b"BT /F1 12 Tf 20 120 Td (A second line of native words to make a paragraph) Tj ET\n"
               b"BT 1 0.4 0.6 rg /F1 48 Tf %.4f %.4f %.4f %.4f 90 25 Tm (DRAFT) Tj ET\n" % (c, s, -s, c))
    path = tmp_path / "stamp.pdf"
    path.write_bytes(one_page(content))
    doc = pdf.Document(path)
    try:
        page = extract_page(doc[0], "1")
    finally:
        doc.close()
    page["frame_label"] = None
    raw: RawDoc = {"version": 1, "source": {"pdf": str(path), "producer": "", "pages": 1, "title": ""},
                   "pages": [page]}
    deck = classify(raw)
    assert [e["kind"] for e in deck["slides"][0]["elements"]] == ["text"]  # both lines native, the stamp not
    [png] = render_backgrounds(path, raw, deck_json(deck), tmp_path / "bg", frozenset())
    bg = load_png(png)
    doc = pdf.Document(path)
    try:
        original = doc[0].render(bg.shape[1] / 400, clip=None, transparent=False)
    finally:
        doc.close()
    def pink(im: npt.NDArray[np.uint8]) -> int:
        return int(((im[..., 0] > 200) & (im[..., 1] < 150) & (im[..., 2] > 100) & (im[..., 2] < 200)).sum())

    assert pink(bg) >= 0.99 * pink(original)
