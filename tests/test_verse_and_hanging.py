"""Two ways lines broken by TeX and by hand were told apart wrongly, on synthetic pages with the
geometry of the review's academic hunt (beamer's default theme at the 11pt class, text margin
28.35 pt, measure 334.5):

- a verse whose last two lines end 0.13 pt apart (218.14, 218.01) ran together as a justified
  paragraph's, though its first line, at the same left edge, ends past that "measure" (r_verse);
- natbib's authoryear bibliography hangs each entry's next lines \\bibhang (1 em, 10.91 pt)
  right of its first: every entry split after its first line (r_hang); now one paragraph whose
  first line hangs left of its text (`text_x0`), which emit writes as an indentFirstLine short
  of the indentStart."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.emit import FontMapper, text_box_requests
from beamer2slides.emit_metrics import PAD_X
from beamer2slides.google_types import slides_json
from beamer2slides.ir import element_json
from beamer2slides.raw_types import RawPage, RawSpan

from .json_reads import jnum, jobj

W, H = 362.83, 272.13
SIZE = 10.91
Word = tuple[str, float, float]
"""(text, x0, x1)"""


def page(rows: list[tuple[float, str, list[Word]]]) -> RawPage:
    """Rows of (baseline, font, words) at SIZE."""
    spans: list[RawSpan] = []
    for baseline, font, words in rows:
        for text, x0, x1 in words:
            spans.append({"id": f"p0s{len(spans)}", "text": text, "font": font, "size": SIZE, "color": "#000000",
                          "alpha": 255, "origin": [x0, baseline], "bbox": [x0, baseline - 8.52, x1, baseline + 2.39],
                          "dir": [1.0, -0.0], "smallcaps": False})
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": [], "links": [],
            "frame_label": None}


def paragraphs(raw: RawPage) -> list[ir.Paragraph]:
    slide = classify_page(raw, SIZE)
    return [p for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]


def text(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"])


def spaced(words: str, x0: float, x1: float) -> list[Word]:
    """Words spread evenly from x0 to x1, a word space apart."""
    ws = words.split()
    gap = 0.357 * SIZE
    unit = (x1 - x0 - gap * (len(ws) - 1)) / sum(len(w) for w in ws)
    out: list[Word] = []
    for w in ws:
        out.append((w, x0, x0 + unit * len(w)))
        x0 += unit * len(w) + gap
    return out


# ---------------------------------------------------------------- a verse

VERSE = [("The slope is steep, the step is small,", 222.04), ("we wander down but never fall;", 199.24),
         ("the noise may push us left or right,", 218.14), ("yet still we reach the valley’s night.", 218.01)]


def verse(ends: list[float]) -> RawPage:
    return page([(109.56 + 13.545 * k, "CMTI10", spaced(words, 50.16, end))
                 for k, ((words, _), end) in enumerate(zip(VERSE, ends))])


def test_verse_lines_ending_together_by_chance_stay_apart():
    # (lines 3 and 4 end 0.13 pt apart, a justified measure's mark - but line 1, at the same left
    # edge one pitch above, ends 3.9 pt past it: no measure there, and "yet" would have fitted
    # 99 pt short of the page's)
    out = [text(p) for p in paragraphs(verse([end for _, end in VERSE]))]
    assert out == [words for words, _ in VERSE], out


def test_a_justified_paragraph_narrower_than_the_page_still_wraps():
    # (the guard the verse narrowed: a minipage's justified lines ending together at 218, the
    # lines above them in its column ending there too or short of it, wrap as one paragraph)
    rows = [(109.56, "CMSS10", spaced("A narrow minipage holds a paragraph of prose", 50.16, 218.1)),
            (123.1, "CMSS10", spaced("that TeX justified to its measure, each line", 50.16, 218.14)),
            (136.65, "CMSS10", spaced("stretched to the same edge, the last one ragged", 50.16, 218.01)),
            (150.2, "CMSS10", spaced("like this.", 50.16, 90.0))]
    out = [text(p) for p in paragraphs(page(rows))]
    assert len(out) == 1, out


# ---------------------------------------------------------------- natbib's hanging indent

HANG: list[tuple[float, list[Word]]] = [
    (101.47, [("Fiorina,", 28.35, 62.5), ("M.", 66.14, 78.7), ("P.", 82.35, 91.41), ("and", 95.06, 111.55),
              ("Abrams,", 115.18, 152.59), ("S.", 156.22, 165.3), ("J.", 168.94, 177.11), ("(2008).", 180.75, 214.05),
              ("Political", 218.88, 255.41), ("polarization", 259.04, 311.86), ("in", 315.5, 323.72)]),
    (115.02, [("the", 39.26, 53.67), ("American", 57.3, 100.1), ("public.", 103.74, 133.69), ("Annual", 138.64, 170.62),
              ("Review", 174.26, 206.06), ("of", 209.7, 218.48), ("Political", 222.11, 258.63), ("Science,", 262.26, 299.13)]),
    (128.57, [("11:563–588.", 39.26, 94.39)]),
    (145.1, [("Iyengar,", 28.35, 63.69), ("S.,", 67.34, 79.43), ("Sood,", 83.07, 109.28), ("G.,", 112.92, 126.23),
             ("and", 129.87, 146.36), ("Lelkes,", 149.99, 180.41), ("Y.", 184.04, 194.33), ("(2012).", 197.96, 231.27),
             ("Affect,", 236.1, 266.38), ("not", 270.02, 285.04), ("ideology:", 288.67, 328.75)]),
    (158.65, [("a", 39.26, 44.49), ("social", 48.13, 73.34), ("identity", 76.97, 110.87), ("perspective", 114.51, 165.21),
              ("on", 168.85, 179.93), ("polarization.", 183.56, 239.41), ("Public", 244.47, 272.73),
              ("Opinion", 276.36, 311.92)]),
    (172.2, [("Quarterly,", 39.26, 84.76), ("76(3):405–431.", 88.4, 157.45)])]


def test_a_hanging_indent_bibliography_keeps_each_entry_whole():
    # (each entry's next lines start 10.91 pt right of its first, and its next word would not
    # have fitted on the line above: "the" needs 341.4 of the 334.5 measure)
    found = paragraphs(page([(base, "CMSS10", words) for base, words in HANG]))
    # (TeX's wider space after a sentence's stop: U+2008 + space, `wide_gap`)
    assert [text(p).replace("\u2008", "") for p in found] == [
        "Fiorina, M. P. and Abrams, S. J. (2008). Political polarization in the American public. Annual Review "
        "of Political Science, 11:563–588.",
        "Iyengar, S., Sood, G., and Lelkes, Y. (2012). Affect, not ideology: a social identity perspective on "
        "polarization. Public Opinion Quarterly, 76(3):405–431."], [text(p) for p in found]
    for p in found:  # (the IR says the hang: the text starts at 39.26, the first line at 28.35)
        assert p["text_x0"] == 39.26 and p["lines"][0]["x0"] == 28.35


def test_a_short_line_over_a_set_in_line_is_no_hanging_indent():
    # (the guard: the next line's first word would have fitted after a short first line - a
    # heading over an indented line - so TeX broke it there: two paragraphs)
    rows = [(101.47, "CMSS10", [("Further", 28.35, 62.0), ("reading", 65.6, 101.0)]),
            (115.02, "CMSS10", spaced("the American public and its political science", 39.26, 250.0))]
    assert len(paragraphs(page(rows))) == 2


def test_emit_writes_a_hanging_indent_short_of_the_text():
    # (the box starts at the first line, 28.35; indentStart takes the next lines to 39.26)
    slide = classify_page(page([(base, "CMSS10", words) for base, words in HANG]), SIZE)
    el = next(e for e in slide["elements"] if e["kind"] == "text")
    reqs = [slides_json(r) for r in text_box_requests(element_json(el), "s", "b", 1.0, FontMapper())]
    shape = next(r for r in reqs if "createShape" in r)
    assert abs(jnum(shape, "createShape", "elementProperties", "transform", "translateX") / 12700 - (28.35 - PAD_X)) < 0.01
    styles = [jobj(r, "updateParagraphStyle", "style") for r in reqs if "updateParagraphStyle" in r]
    assert len(styles) == 2
    for style in styles:
        hang = jnum(style, "indentStart", "magnitude") - jnum(style, "indentFirstLine", "magnitude")
        assert abs(hang - 10.91) < 0.01, style


def test_a_set_in_line_flush_right_with_the_one_above_stays_right_aligned():
    # (Bergen's theorem label column: 'Definition' over '(Native' over 'element)', all ending at
    # 85.8, the second set in 1.06 em - no hang TeX wrapped, so still a right-aligned paragraph)
    rows = [(98.3, "CMSS10", [("Definition", 38.39, 85.82)]), (111.8, "CMSS10", [("(Native", 49.96, 85.81)]),
            (125.4, "CMSS10", [("element)", 43.46, 85.83)])]
    found = paragraphs(page(rows))
    assert [(text(p), p["align"]) for p in found] == [("Definition (Native element)", "right")], found


def test_centred_lines_are_no_hanging_indent():
    # (a two-line title centred on the page: the second set in 1.8 em under a first line the next
    # word would not have fitted on - centred, not hanging; talks/thesis, a title page's lines)
    rows = [(100.0, "CMSS10", spaced("Robust Model-Predictive Control of Soft Robotic", 60.0, 330.0)),
            (113.5, "CMSS10", spaced("Manipulators for Minimally Invasive Surgery", 80.0, 310.0))]
    found = paragraphs(page(rows))
    assert all(p["lines"][0]["x0"] >= p["text_x0"] - 0.5 for p in found), found
    assert all(p["align"] != "left" or len(p["lines"]) == 1 for p in found), found


def test_a_justified_column_under_a_wider_paragraph_keeps_its_lines():
    # (the verse's guard: the line ending past the column's measure is the last line of a wrapped
    # paragraph above, where its words ran out - codereview t1/just, 189.22 over lines at 135.4)
    wide = [(39.1 + 13.55 * k, "CMSS10", spaced(f"Consensus protocol {k} of throughput results experimental", 28.35, 334.3))
            for k in range(3)]
    # (the column's lines are \justifying's, their spaces stretched to end at its measure)
    rows = wide + [(79.75, "CMSS10", spaced("protocol performance learning.", 28.35, 189.22))] + \
        [(93.3 + 13.55 * k, "CMSS10", justified(words, 28.35, 135.4, unit))
         for k, (words, unit) in enumerate([("distributed protocol", 5.3), ("implementations of the", 4.9)])]
    # ("implementations" would reach 213.1 after the column's first line, past the 189.22 line
    # above it: were that line's end a measure, the column's two lines would not end together)
    found = [text(p) for p in paragraphs(page(rows))]
    assert "distributed protocol implementations of the" in found, found


# ---------------------------------------------------------------- \parindent paragraphs after one line

PARINDENT: list[tuple[float, str, list[Word]]] = [
    (117.37, "CMSSBX10", [("Why", 28.35, 51.24), ("caching", 55.25, 92.64), ("matters", 96.64, 134.85), ("for", 138.86, 152.24),
                          ("the", 156.24, 172.35), ("tail", 176.35, 192.05), ("latency", 196.04, 231.43), ("of", 235.43, 245.1),
                          ("requests", 249.1, 290.14)]),
    (130.92, "CMSS10", [("Consequently,", 44.71, 107.19), ("the", 110.82, 125.23), ("cache", 128.86, 154.26), ("now", 157.9, 176.13),
                        ("serves", 179.76, 206.56), ("most", 210.2, 232.43), ("requests", 236.07, 273.03), ("from", 276.67, 297.83)]),
    (144.47, "CMSS10", [("memory", 28.35, 64.41), ("and", 68.06, 84.55), ("the", 88.18, 102.59), ("disk", 106.23, 123.95),
                        ("stays", 127.6, 149.85), ("idle.", 153.48, 172.17)])]


def test_a_parindent_paragraph_after_a_one_line_heading_is_no_hanging_indent():
    # (codereview7 hang4: \noindent\textbf{...}\par then a \parindent 1.5 em paragraph. Its first
    # line meets every test of a hang - set in 16.4 pt, "Consequently," too long for the heading's
    # line - but the line after it returns to the heading's edge as its own wrap ("memory" would
    # reach 339.0 of 334.5): the heading ran into the paragraph, whose last line was cut off)
    found = [text(p) for p in paragraphs(page(PARINDENT))]
    assert found == ["Why caching matters for the tail latency of requests",
                     "Consequently, the cache now serves most requests from memory and the disk stays idle."], found


def justified(words: str, x0: float, x1: float, unit: float) -> list[Word]:
    """Words of `unit` pt a letter from x0 to x1, their spaces stretched to fill the measure."""
    ws = words.split()
    gap = (x1 - x0 - unit * sum(len(w) for w in ws)) / (len(ws) - 1)
    out: list[Word] = []
    for w in ws:
        out.append((w, x0, x0 + unit * len(w)))
        x0 += unit * len(w) + gap
    return out


def test_a_set_in_line_alone_under_one_line_needs_a_clear_wrap_to_hang():
    # (with no line after it nothing tells a hang from a one-line \parindent paragraph: it hangs
    # only where its first word runs half an em past the measure - "Consequently," after the
    # heading reaches 355.9 of 334.5; after a heading ending at 270, 335.8, it is a paragraph)
    assert len(paragraphs(page(PARINDENT[:2]))) == 1
    base, font, words = PARINDENT[0]
    shorter = (base, font, words[:-1] + [("requests", 249.1, 270.0)])
    assert len(paragraphs(page([shorter, PARINDENT[1]]))) == 2


def test_two_parindent_paragraphs_starting_together_stay_apart():
    # (codereview7 hang3: '... runs a long way.' and 'Notwithstanding that, ...' both start at
    # 44.71, set in 1.5 em, and the line after the second returns to the 28.35 margin as its wrap:
    # two \parindent first lines, not one paragraph's lines)
    rows = [(111.95, "CMSS10", spaced("This opening paragraph is one single line that runs a long way.", 44.71, 330.41)),
            (125.5, "CMSS10", spaced("Notwithstanding that, a second paragraph starts here, set in by", 44.71, 333.41)),
            (139.05, "CMSS10", spaced("the paragraph indent, and it wraps over several lines of text so that", 28.35, 334.19)),
            (152.6, "CMSS10", spaced("its next lines stand at the left margin again as usual.", 28.35, 268.46))]
    found = [text(p) for p in paragraphs(page(rows))]
    assert found[0] == "This opening paragraph is one single line that runs a long way.", found
    assert any(t.startswith("Notwithstanding") and t.endswith("as usual.") for t in found), found


BIB2 = [(99.41, "A. Author and B. Writer. A title that is long enough to wrap onto a", 28.35, 313.25),
        (111.37, "second line alpha beta gamma delta epsilon zeta eta theta iota.", 43.29, 308.05),
        (123.32, "A. Author and B. Writer. A title that is long enough to wrap onto a", 28.35, 313.25),
        (135.28, "second line alpha beta gamma delta epsilon zeta eta theta iota kappa.", 43.29, 334.19),
        (147.23, "A. Author and B. Writer. A title that is long enough to wrap onto a", 28.35, 313.25),
        (159.19, "second line alpha beta gamma delta epsilon zeta eta theta iota kappa", 43.29, 333.03),
        (171.14, "lambda.", 43.29, 76.46)]


def test_a_hanging_entry_whose_last_line_is_full_keeps_its_bounds():
    # (codereview8 bib2 s4, \small \hangindent=1.5em entries: the second entry's hung line ends
    # 0.3 pt short of the measure, so the next entry's first line, back at the edge, seemed to wrap
    # it - as a \parindent paragraph's next line does - and every entry ran into the next. That
    # entry's own next line is set in at the hang again: the next entry, not this one's wrap)
    raw = page([(base, "CMSS10", spaced(words, x0, x1)) for base, words, x0, x1 in BIB2])
    for s in raw["spans"]:
        s["size"] = 9.96
        s["bbox"] = [s["bbox"][0], s["origin"][1] - 7.78, s["bbox"][2], s["origin"][1] + 2.18]
    slide = classify_page(raw, 9.96)
    found = [text(p) for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]
    assert len(found) == 3 and all(t.startswith("A. Author") for t in found), found


def test_a_parindent_paragraph_followed_by_another_is_no_hanging_indent():
    # (codereview9 hang5: the hang4 frame with a second \parindent paragraph under the first. Its
    # first line, set in at the hang's x again, is no entry's wrap: the line over it, 'memory and
    # the disk stays idle.', ends 162 pt short of the measure, where a hanging entry's first line
    # wraps into its set-in line)
    rows = [(base - 10.0, font, words) for base, font, words in PARINDENT] + \
        [(148.03, "CMSS10", spaced("Moreover, the queue drains in time and nothing waits for the", 44.71, 323.18)),
         (161.58, "CMSS10", spaced("slow disk at all now.", 28.35, 120.86))]
    found = [text(p) for p in paragraphs(page(rows))]
    assert found == ["Why caching matters for the tail latency of requests",
                     "Consequently, the cache now serves most requests from memory and the disk stays idle.",
                     "Moreover, the queue drains in time and nothing waits for the slow disk at all now."], found


def coloured(rows: list[tuple[float, str, list[Word]]]) -> RawPage:
    """`page`'s rows of (baseline, colour, words) in LMSans10 at SIZE."""
    raw = page([(baseline, "LMSans10-Regular", words) for baseline, _, words in rows])
    colours = [colour for _, colour, words in rows for _ in words]
    for s, colour in zip(raw["spans"], colours):
        s["color"] = colour
    return raw


SECTION, SUBSECTION = "#3333b3", "#000000"
# (hunt templates r6_toc: \tableofcontents in the default theme, sections at the text margin,
# subsections 1.5 em in; 'Field trial' ends at 71.94 and its first subsection 'Setup' at 70.80)
TOC = [(83.04, SECTION, [("Background", 28.35, 82.53)]),
       (96.59, SUBSECTION, [("Traffic", 44.71, 73.89), ("growth", 77.52, 108.87)]),
       (136.22, SECTION, [("Field", 28.35, 50.22), ("trial", 53.85, 71.94)]),
       (149.77, SUBSECTION, [("Setup", 44.71, 70.80)]),
       (163.32, SUBSECTION, [("Results", 44.71, 77.11)]),
       (202.94, SECTION, [("Conclusion", 28.35, 77.32)])]


def test_a_toc_section_ending_with_its_first_subsection_stays_apart():
    # (with nothing beside them, 'Field trial' (43.6 pt of a 306 pt text width) is no measure
    # 'Setup' wrapped at: hung under it in the default theme, flush right with it in Dresden's,
    # where sections and subsections share one colour)
    for rows in (TOC, [(base, SUBSECTION, words) for base, _, words in TOC]):
        found = [text(p) for p in paragraphs(coloured(rows))]
        assert "Field trial" in found and "Setup" in found and "Field trial Setup" not in found, found


def test_lines_ending_together_at_a_narrow_justified_measure_still_join():
    # (the guard: a justified \parbox 0.3 \textwidth wide stretched its first line's spaces to end
    # with the second, 92 pt in from the margin, and one 0.45 \textwidth wide ends its lines
    # together at 166 pt with the font's own spaces: both still one paragraph)
    narrow = [(100.0, "CMSS10", [("alpha", 28.35, 52.0), ("beta", 59.0, 78.0), ("gamma", 85.0, 120.35)]),
              (113.55, "CMSS10", spaced("delta epsilon zeta", 28.35, 120.0))]
    assert [text(p) for p in paragraphs(page(narrow))] == ["alpha beta gamma delta epsilon zeta"]
    wide = [(100.0, "CMSS10", spaced("the cache serves most requests from", 28.35, 166.0)),
            (113.55, "CMSS10", spaced("memory and the disk stays idle", 28.35, 165.5))]
    assert [text(p) for p in paragraphs(page(wide))] == \
        ["the cache serves most requests from memory and the disk stays idle"]
    # (european hy t2: a 2.4 cm justified \parbox's 'des paramètres;' over 'c’est peut-être', its
    # one space stretched to 0.93 em, past what `line_spaces` counts as a word space; the lines end
    # 0.03 pt apart, 68 pt of a 306 pt text width)
    parbox = [(179.48, "CMR10", [("des", 28.35, 42.23), ("paramètres;", 45.36, 96.32)]),
              (191.44, "CMR10", [("c’est", 28.35, 47.75), ("peut-être", 57.95, 96.29)])]
    assert [text(p).split() for p in paragraphs(page(parbox))] == [["des", "paramètres;", "c’est", "peut-être"]]


def test_ragged_lines_ending_together_beside_a_lower_column_still_join():
    # (the guard: codereview10 fr1, a [c] columns' ragged left column, 'aaaa ... dddd' over 'eeee ...
    # hhhh' ending 0.9 pt apart, the right column's words starting 26 pt under them: a column's
    # measure, as before)
    rows = [(88.55, "CMSS10", spaced("aaaa bbbb cccc dddd", 26.04, 121.41)),
            (102.09, "CMSS10", spaced("eeee ffff gggg hhhh", 26.04, 120.48)),
            (114.58, "CMSS10", spaced("Le modèle Transformer marche", 156.72, 318.54))]
    found = [text(p) for p in paragraphs(page(rows))]
    assert "aaaa bbbb cccc dddd eeee ffff gggg hhhh" in found, found


# Pandoc's CSLReferences (--citeproc): \hangindent 1.5em (16.36 pt) on every entry, \parindent 0.
CSL = [
    (90.27, [("Gelman,", 28.35, 65.6), ("Andrew,", 69.23, 106.79), ("John", 110.44, 132.29), ("B.", 135.93, 146.22),
             ("Carlin,", 149.85, 179.31), ("Hal", 182.95, 198.51), ("S.", 202.14, 211.22), ("Stern,", 214.85, 242.06),
             ("David", 245.7, 272.07), ("B.", 275.7, 285.99), ("Dunson,", 289.62, 327.04)]),
    (103.82, [("Aki", 44.71, 59.9), ("Vehtari,", 63.53, 99.18), ("and", 102.81, 119.31), ("Donald", 122.94, 155.36),
              ("B.", 159.0, 169.29), ("Rubin.", 172.92, 202.16), ("2013.", 207.02, 231.86), ("Bayesian", 236.91, 276.31),
              ("Data", 279.96, 302.24)]),
    (117.37, [("Analysis.", 44.71, 84.49), ("3rd", 89.33, 104.14), ("ed.", 107.78, 121.28), ("Boca", 126.12, 149.22),
              ("Raton,", 152.86, 183.17), ("FL:", 186.81, 201.94), ("Chapman;", 205.58, 251.58),
              ("Hall/CRC.", 255.22, 302.8)]),
    (130.92, [("Wickham,", 28.35, 73.96), ("Hadley.", 77.59, 110.76), ("2014.", 115.61, 140.45), ("“Tidy", 145.3, 171.12),
              ("Data.”", 174.76, 203.7), ("Journal", 208.7, 242.12), ("of", 245.75, 254.53),
              ("Statistical", 258.18, 303.33)]),
    (144.47, [("Software", 44.71, 83.83), ("59", 87.5, 98.41), ("(10):", 102.04, 124.44), ("1–23.", 129.29, 154.13)])]


def test_the_next_hanging_entry_ending_with_the_last_line_stays_apart():
    # (generators hunt, csl.tex and pandoc4 s4: the first entry's last hung line ends at 302.80,
    # the next entry's first line, back at 28.35, at 303.33 - 0.53 pt apart, a flush-right pair's
    # mark - and the two entries were one paragraph. Under a hanging indent no wrapped line comes
    # back to the first line's edge)
    found = paragraphs(page([(base, "CMSS10", words) for base, words in CSL]))
    assert [text(p).split()[0] for p in found] == ["Gelman,", "Wickham,"], [text(p) for p in found]
    for p in found:
        assert p["text_x0"] == 44.71 and p["lines"][0]["x0"] == 28.35, p
