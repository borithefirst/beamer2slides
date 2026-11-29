"""Where a paragraph's lines break on synthetic pages: lines a person broke by hand stay apart (a
column measured by its neighbours beside a picture, Japanese lines, two short lines or two lines of
one word ending together),
a list's lone subitem centred on the page by chance stays a left-aligned item of its list,
a wrapped line opening on a word that looks like a label stays in its paragraph, an aligned
formula's description column is a gutter whatever paragraph lies under it, and a centred column of
contact lines stays centred with its breaks."""

from beamer2slides import ir
from beamer2slides.classify import Line, PageClassifier, Rect, Span, classify_page, new_span
from beamer2slides.fonts import font_info
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
SIZE = 11.0
FONT = "LMSans10-Regular"
BOLD = "CMSSBX10"
SANS = "CMSS10"
CJK_FONT = "HaranoAjiGothic-Medium"
VT = "\x0b"


def span(text: str, x0: float, baseline: float, w: float, font: str) -> Span:
    return new_span(id=f"s{x0:.0f}-{baseline:.0f}", text=text, font=font, size=SIZE, color="#000000",
                    rect=Rect(x0, baseline - 0.75 * SIZE, x0 + w, baseline + 0.25 * SIZE),
                    baseline=baseline, horizontal=True, info=font_info(font), link=None, drawn=False, visual=None)


def words(text: str, x0: float, baseline: float, w: float) -> Span:
    """A run of prose in the sans face, `w` wide."""
    return span(text, x0, baseline, w, FONT)


def raw(s: Span) -> RawSpan:
    return {"id": s.id, "text": s.text, "font": s.font, "size": s.size, "color": s.color, "alpha": 255,
            "origin": [s.rect.x0, s.baseline], "bbox": s.rect.as_list(), "dir": [1.0, 0.0], "smallcaps": False}


def page(spans: list[Span]) -> RawPage:
    for i, s in enumerate(spans):
        s.id = f"p0s{i}"
    return {"index": 0, "label": "1", "size": [W, H], "spans": [raw(s) for s in spans], "images": [],
            "drawings": [], "links": [], "frame_label": None}


def paragraphs(spans: list[Span]) -> list[ir.Paragraph]:
    slide = classify_page(page(spans), SIZE)
    return [p for el in slide["elements"] if el["kind"] == "text" for p in el["paragraphs"]]


def text(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"])


def texts(spans: list[Span]) -> list[str]:
    return [text(p) for p in paragraphs(spans)]


def beside(top: float, rows: int) -> list[Span]:
    """A column of text right of the page's middle, its rows between the left column's."""
    return [words("the right column runs on here", 230, top + 13.5 * i + 6, 110) for i in range(rows)]


# -- a column measured by its neighbours ---------------------------------------------------------

def test_lines_broken_by_hand_beside_a_column_stay_apart():
    """An item's two lines broken by \\\\, set in under lines of the same column that run 50 pt
    further: the column reaches that far (`column_mates`), so 'for' would have fitted after the
    first line and the second is a line of its own (real_slide-20250221 s7). By the item's own
    lines alone the column ended where its first line does."""
    column = [words("The tunnel network carries packets between", 20, 50.5 + 13.5 * i, 180) for i in range(4)]
    first = words("Malleable Mutual Tunneling Network", 30, 110, 120)
    second = words("for Experimental Technologies", 30, 123.5, 110)
    out = texts(column + [first, second] + beside(46, 7))
    assert first.text in out and second.text in out, out


def test_japanese_lines_broken_by_hand_stay_apart():
    """Chinese and Japanese join with no space: one more character fitted where the line above
    ends, so a line ending 13 pt short of its paragraph's widest one was broken by hand
    (real_slide-20250221 s24) - a Latin word space before it said it would not have fitted."""
    ja = ["日本語の文章を書きます。", "検索すると再び見つか", "外線の番号も同じです"]
    spans = [span(ja[0], 20, 100, 12 * SIZE, CJK_FONT), span(ja[1], 20, 113.5, 152 - 13 - 20, CJK_FONT),
             span(ja[2], 20, 127, 10 * SIZE, CJK_FONT)]
    out = texts(spans + beside(96, 4))
    assert ja[2] in out and not any(ja[1] in t and ja[2] in t for t in out), out


def test_two_short_lines_ending_together_are_no_measure():
    """'d = 0.1 (b),' and 'd = 0.5 (c),' end at one edge, as a justified paragraph's lines would,
    but the paragraph's first line runs 260 pt further: two lines broken by hand, ending
    together by chance (real_presentation-biore s63)."""
    spans = [words("The flow was measured at three distances from the inlet of the chamber", 20, 100, 320),
             words("d = 0.1 (b),", 20, 113.5, 60), words("d = 0.5 (c),", 20, 127, 60)]
    out = texts(spans)
    assert out[-1] == "d = 0.5 (c),", out


def test_lines_of_one_word_ending_together_are_no_measure():
    """An enumerate's empty items: '5.' over '6.', one word each, end together because the words
    are as wide, not because TeX stretched them to a measure; each is a line of its own
    (real_c-error-handling s3, s27: '5. 6.' and '▶ ▶ ▶' on one line in Slides)."""
    spans = [words("4.", 38, 100, 12), words("Embedded error indicator in data type", 57, 100, 240),
             words("5.", 38, 114, 12), words("6.", 38, 128, 12), words("7.", 38, 142, 12),
             words("Code design choices with return codes", 57, 142, 246)]
    out = texts(spans)
    assert "5." in out and "6." in out, out


# -- a lone item of a list -------------------------------------------------------------------------

def test_a_lone_subitem_centred_by_chance_stays_in_its_list():
    """A subitem's one line, ▶ and words, whose middle falls within 2 pt of the page's (by chance:
    it runs to near the right margin): its list's items left-aligned around it say it is one of
    them, not a centred line (real_postgres-on-the-wire s27, real_c-error-handling s27: written
    CENTER in a box of its own, its bullet drifting off the list's and onto its words)."""
    def item(x: float, baseline: float, said: str, w: float) -> list[Span]:
        return [span("▶", x, baseline, 8.5, "MSAM10"), words(said, x + 13.9, baseline, w)]
    spans = (item(18.8, 66.7, "the ReadyForQuery message includes transaction status", 253.3)
             + item(18.8, 83.2, "this is useful for things like prompts or, more importantly,", 287.2)
             + [words("pgbouncer", 32.7, 96.7, 47.2)]
             + item(18.8, 111.7, "the transaction status only got included in protocol 3.0", 251.2)
             + item(41.3, 125.6, "for 2.0 libpq does string comparison to try and track the status", 263.7))
    lone = spans[-1].text
    assert abs((41.3 + spans[-1].rect.x1) / 2 - W / 2) <= 2  # (centred on the page by its rect)
    slide = classify_page(page(spans), SIZE)
    boxes = [el for el in slide["elements"] if el["kind"] == "text" and any(lone in text(p) for p in el["paragraphs"])]
    assert len(boxes) == 1
    pars = boxes[0]["paragraphs"]
    assert len(pars) == 4, [text(p) for p in pars]
    assert pars[-1].get("align") != "center"


# -- a word that looks like a label ----------------------------------------------------------------

def label_page(gap: float) -> list[Span]:
    """A paragraph whose second line opens on '(a)' with `gap` before its next word."""
    return [words("The cells grew in static culture for the first twenty culture days", 20, 100, 318),
            words("(a)", 20, 113.5, 15), words("and for the last week in the perfusion reactor, as in", 35 + gap, 113.5, 300),
            words("as the figure shows.", 20, 127, 90)]


def test_a_wrapped_line_opening_on_a_lettered_word_stays_in_its_paragraph():
    """'(a)' followed by a word space (under \\labelsep, as wide as the line's other spaces) is a
    word of the sentence wrapped to open the line, not an item's label (`label_is_word`): no tab
    in the paragraph, no new item (real_presentation-biore s57)."""
    pars = paragraphs(label_page(3.3))
    assert len(pars) == 1 and "(a) and for" in text(pars[0]) and pars[0].get("tab_x0") is None, \
        [text(p) for p in pars]


def labelled_line(gap: float) -> Line:
    spans = label_page(gap)
    classifier = PageClassifier(page(spans), SIZE)
    line = next(l for l in classifier.build_lines(spans) if l.text.startswith("(a)"))
    classifier.detect_bullet(line)
    return line


def test_a_label_set_off_by_labelsep_still_opens_an_item():
    """Only the '(a)' set off by \\labelsep, wider than a word space, hangs an item: a word space
    after it makes no label at all now (`detect_bullet`, ENUM_SEP_EM), and a label set off by no
    more than the line's own spaces is still a word (`label_is_word`)."""
    word, label = labelled_line(3.3), labelled_line(6.0)
    assert word.tab is None
    assert label.tab is not None and not PageClassifier.label_is_word(label)


# -- an aligned formula's columns ------------------------------------------------------------------

def align_rows(below: float) -> tuple[list[Span], Span, Span]:
    """Two rows of an align*: a formula, a 2 em gap, its description; and a paragraph whose words
    run across the gap, `below` pt under the second row's baseline. (The pair asked about: the
    first row's formula and description.)"""
    a = words("Q[i] = X W_Q in R", 40, 100, 120)
    b = words("the query block of chunk i.", 182, 100, 120)
    rows = [words("K[i] = X W_K in R", 40, 113.5, 112), words("the key block of chunk i.", 182, 113.5, 112)]
    under = words("We define K, V, O in a similar way for every chunk of the sequence.", 30, 113.5 + below, 300)
    return [a, b] + rows + [under], a, b


def test_a_paragraph_under_an_aligned_block_does_not_close_its_gutter():
    """The words of a paragraph 2.7 em under the rows cross the gap between formula and
    description, but they are another block (`block_of`): the gap is still the rows' gutter
    (real_linear-attention-a s18, where the second row's description was joined to its formula
    and moved with the formula's narrower letters)."""
    spans, a, b = align_rows(2.7 * SIZE)
    assert PageClassifier.gutter(spans, a, b, SIZE)


def test_a_line_of_the_block_crossing_the_gap_still_closes_it():
    spans, a, b = align_rows(13.5)
    assert not PageClassifier.gutter(spans, a, b, SIZE)


# -- a centred column of contact lines -------------------------------------------------------------

def contacts() -> list[Span]:
    """Two centred columns of four contact lines each, broken by \\\\, the left one setting the
    page's leftmost edge; its third line starts 0.7 pt from its first by chance (geometry of
    real_dstalk-datascience-ta s17, words made up)."""
    left = [("Ada Lovelace,", BOLD, 51.6, 42.7, 55.3), ("PhD", BOLD, 110.9, 42.7, 22.5),
            ("Data", SANS, 60.2, 56.2, 22.3), ("Scientist", SANS, 86.1, 56.2, 38.7),
            ("ada@example.org", SANS, 52.4, 69.8, 80.2), ("@adacodes", SANS, 67.0, 83.3, 51.0)]
    right = [("Bob Byron,", BOLD, 226.5, 44.9, 61.1), ("PhD", BOLD, 291.6, 44.9, 22.5),
             ("Research", SANS, 216.2, 58.4, 40.0), ("Data", SANS, 259.8, 58.4, 22.3),
             ("Scientist", SANS, 285.7, 58.4, 38.7), ("bob.byron.science@example.org", SANS, 205.4, 72.0, 129.7),
             ("@bobby3", SANS, 251.2, 85.5, 38.2)]
    return [span(t, x, y, w, f) for t, f, x, y, w in left + right]


def test_a_centred_column_of_lines_broken_by_hand_stays_centred():
    """The lines are centred on each other, so the third starting near the first is no left
    alignment (`continues`); and the page's margin, set by this column alone, gives no measure
    (`free_width`): the column is one centred paragraph broken where the page breaks it."""
    pars = paragraphs(contacts())
    first = next(p for p in pars if text(p).startswith("Ada"))
    assert first["align"] == "center", [text(p) for p in pars]
    assert text(first).count(VT) == 3, text(first)


# -- centred lines: a wrap or a break ----------------------------------------------------------------

def centred(text: str, cx: float, baseline: float, w: float) -> list[Span]:
    """A centred line `w` wide about `cx`, one span per word as PDFium reads them: words as wide
    as their letters' share, 0.33 em apart."""
    ws = text.split()
    gap = 0.334 * SIZE
    per = (w - gap * (len(ws) - 1)) / sum(len(t) for t in ws)
    out: list[Span] = []
    x = cx - w / 2
    for t in ws:
        out.append(words(t, x, baseline, per * len(t)))
        x += per * len(t) + gap
    return out


def centred_rows(rows: list[tuple[str, float, float]]) -> list[Span]:
    """Centred lines (text, baseline, width) about the page's middle, as \\centering sets them."""
    return [s for t, y, w in rows for s in centred(t, W / 2, y, w)]


CAPTION = [("Figure 1: loss over training epochs", 181.22, 157.9),
           ("As training goes on, the loss falls and settles.", 194.77, 206.65)]


def test_two_centred_paragraphs_stay_apart():
    """A caption and the sentence under it, two paragraphs of a \\centering frame: the caption
    ends 158 pt wide where 'As' would have fitted 34 pt short of the sentence's 207, so TeX
    ended it at a \\par, not a wrap (`centred_break`). The two were one paragraph broken by a
    soft break (hunt multilingual m_cjk_axis, the English frame; the Chinese one alike)."""
    pars = paragraphs(centred_rows(CAPTION))
    assert [text(p) for p in pars] == ["Figure 1: loss over training epochs",
                                       "As training goes on, the loss falls and settles."], [text(p) for p in pars]
    assert all(p["align"] == "center" for p in pars)


WRAPPED = [("The training loss falls quickly in the first few epochs and then", 101.96, 282.34),
           ("settles near a floor that depends on the learning rate and the batch", 115.51, 305.85),
           ("size.", 129.06, 19.38),
           ("A second paragraph, also centred, that runs long enough to wrap", 142.61, 297.45),
           ("over two lines of the frame's text width here.", 156.16, 205.45),
           ("Short third one.", 169.71, 72.23)]


def test_centred_paragraphs_part_where_tex_ended_them():
    """Three paragraphs of a \\centering frame, the first two wrapped: a wrap's line is never a
    word shorter than the widest line, so 'size.' (19 pt) and 'here.' (205 of 306) end their
    paragraphs, and the wrapped lines stay with theirs. All six lines were one paragraph."""
    out = texts(centred_rows(WRAPPED))
    assert [t.replace(VT, " ") for t in out] == [
        " ".join(t for t, _, _ in WRAPPED[:3]), " ".join(t for t, _, _ in WRAPPED[3:5]), WRAPPED[5][0]], out


def test_a_wrapped_centred_paragraph_stays_whole_and_reflows():
    """The guard: a centred paragraph TeX wrapped, each line too full for the next word, is one
    paragraph joined by spaces (its lines reach the margins: the measure is known)."""
    out = texts(centred_rows(WRAPPED[:3]))
    assert out == [" ".join(t for t, _, _ in WRAPPED[:3])], out


POEM = [("Shall I compare thee to a summer's day?", 114.59, 186.19),
        ("Thou art more lovely and more temperate:", 128.14, 194.31),
        ("Rough winds do shake the darling buds of May,", 141.69, 216.21),
        ("And summer's lease hath all too short a date.", 155.24, 208.73)]


def test_a_centred_poem_keeps_every_line():
    """A \\\\-broken poem, centred: its first line is short enough for 'Thou' (a break,
    `centred_break`), the next ones each too long for the next word beside the widest line -
    and nothing on a page of centred text says how wide its measure is. Parted from the first
    line, the other three keep their breaks (soft breaks) rather than running on as one wrapped
    paragraph Slides breaks where it likes."""
    out = texts(centred_rows(POEM))
    lines = [line for t in out for line in t.split(VT)]
    assert lines == [t for t, _, _ in POEM], out


def test_centred_lines_of_a_minipage_stay_one_paragraph():
    """A centred paragraph wrapped in a minipage 0.55 \\textwidth wide, alone on its frame: the
    page's margin is its own first line's, the room it is centred in says nothing, and no line is
    a word shorter than the widest: one paragraph."""
    rows = [("A centred paragraph inside a narrow", 114.69, 165.39), ("minipage wraps at the minipage's", 128.24, 152.83),
            ("width, well short of the frame.", 141.79, 138.25)]
    out = texts([s for t, y, w in rows for s in centred(t, 112.44, y, w)])
    assert len(out) == 1, out


def test_a_centred_frame_title_broken_by_hand_stays_one_paragraph():
    """A frame title the theme centres, broken by \\\\: its short first line is no paragraph
    break - the title placeholder holds the title's lines."""
    title = [s for t, y, w in [("Results", 24.0, 52.0), ("on every benchmark we tried", 41.5, 190.0)]
             for s in centred(t, W / 2, y, w)]
    for s in title:
        s.size = 14.35
    out = texts(title + centred_rows(CAPTION))
    assert out[0].replace(VT, " ") == "Results on every benchmark we tried", out
