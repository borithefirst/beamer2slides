"""Monospaced words in prose and prose beside code, on synthetic pages with the geometry of
compiled beamer frames (review hunt code-4, code-5, engtalk-4): an item or paragraph wrapped onto
a line that is all \\texttt or \\url keeps it; a code box never takes another column's line; a
listing in a scaled mono face (beramono scaled=0.8) is one box at its own pitch. And the guards
that keep code and prose apart still hold: a hand-broken `Run:\\\\ \\texttt{make}`, a listing
under prose that runs to the measure, a scaled listing's lines and the next listing's."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawLink, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.91
SANS, MONO, BULLET = "CMSS10", "CMTT10", "MSAM10"
BERA = "BeraSansMono-Roman"


def word(text: str, font: str, size: float, x0: float, baseline: float, x1: float) -> RawSpan:
    """A word as extract gives it, its box from its font's ascent and descent at `size`."""
    up, down = {SANS: (0.782, 0.218), MONO: (0.733, 0.267), BULLET: (1.0, 0.0), BERA: (0.775, 0.225)}[font]
    return {"id": "", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, baseline - up * size, x1, baseline + down * size],
            "dir": [1.0, 0.0], "smallcaps": False}


def line(font: str, baseline: float, words: list[tuple[str, float, float]]) -> list[RawSpan]:
    return [word(t, font, BODY, x0, baseline, x1) for t, x0, x1 in words]


def bullet(baseline: float, x0: float) -> list[RawSpan]:
    """beamer's ▶, standing 1.25 pt above its item's baseline."""
    return [word("▶", BULLET, BODY, x0, baseline - 1.25, x0 + 8.48)]


def text_boxes(spans: list[RawSpan]) -> list[ir.TextElement]:
    return linked_boxes(spans, [])


def linked_boxes(spans: list[RawSpan], links: list[RawLink]) -> list[ir.TextElement]:
    for i, s in enumerate(spans):
        s["id"] = f"p0s{i}"
    page: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": [],
                     "links": links, "frame_label": None}
    slide = classify_page(page, BODY)
    return [el for el in slide["elements"] if el["kind"] == "text" and el["role"] == "body"]


def words_of(box: ir.TextElement) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for p in box["paragraphs"]]


def box_with(boxes: list[ir.TextElement], text: str) -> ir.TextElement:
    found = [b for b in boxes if any(text in t for t in words_of(b))]
    assert len(found) == 1, [words_of(b) for b in boxes]
    return found[0]


# r3_tt_wrap.tex: two items wrapped onto an all-\texttt and an all-\url line, then a short item.
WRAPPED_ITEMS = (
    bullet(94.75, 36.22)
    + line(SANS, 94.75, [("Our", 50.16, 67.54), ("implementation", 71.18, 141.43), ("is", 145.07, 151.85),
                         ("in", 155.48, 163.71), ("the", 167.34, 181.75), ("file", 185.39, 198.68)])
    + line(MONO, 94.75, [("sort.c", 202.47, 236.83)])
    + line(SANS, 94.75, [(",", 236.83, 239.85), ("in", 243.49, 251.71), ("the", 255.35, 269.77),
                         ("function", 273.4, 310.45)])
    + line(MONO, 108.3, [("insertion_sort(int", 50.16, 151.65), ("*a,", 157.38, 174.56),
                         ("size_t", 180.29, 213.05), ("n)", 218.77, 230.23)])
    + bullet(124.83, 36.23)
    + line(SANS, 124.83, [("The", 50.17, 68.06), ("full", 71.69, 85.84), ("sources", 89.48, 122.33),
                          ("and", 125.96, 142.46), ("the", 146.09, 160.5), ("benchmark", 164.14, 213.65),
                          ("scripts", 217.29, 246.38), ("are", 250.01, 263.5), ("on", 267.15, 278.23),
                          ("GitHub", 281.86, 314.65), ("at", 318.28, 327.45)])
    + line(MONO, 138.38, [("https://github.com/example/sorting-bench", 50.17, 279.75)])
    + bullet(154.92, 36.23)
    + line(SANS, 154.92, [("Short", 50.17, 74.66), ("item", 78.29, 98.33)])
)


def test_an_item_wrapped_onto_an_all_mono_line_keeps_it() -> None:
    """'insertion_sort(int *a, size_t n)' and the GitHub URL were bulletless code boxes of their
    own between the items: `continues` refused any line that was all monospaced."""
    boxes = text_boxes(WRAPPED_ITEMS)
    assert len(boxes) == 1, [words_of(b) for b in boxes]
    texts = words_of(boxes[0])
    assert len(texts) == 3 and all(p.get("bullet") for p in boxes[0]["paragraphs"]), texts
    assert "function insertion_sort(int *a, size_t n)" in texts[0], texts
    assert texts[1].endswith("at https://github.com/example/sorting-bench"), texts
    assert not boxes[0].get("code")


# r_ttwrap.tex: two columns; an item wrapped onto 'reserve_bytes', and the right column's
# paragraph wrapped onto 'quota_manager.reserve_bytes()' and on to 'for every write...'.
TWO_COLUMNS = (
    bullet(107.81, 36.98)
    + line(SANS, 107.81, [("30%", 50.92, 70.92), ("of", 74.42, 83.2), ("writes", 86.7, 113.43),
                          ("go", 116.93, 127.84), ("through", 131.34, 166.8)])
    + line(MONO, 121.36, [("reserve_bytes", 50.92, 123.77)])
    + bullet(137.9, 36.98)
    + line(SANS, 137.9, [("p99", 50.92, 67.46), ("latency", 71.09, 103.21), ("is", 106.85, 113.63),
                         ("1.8 s", 117.26, 137.19)])
    + bullet(154.44, 36.98)
    + line(SANS, 154.44, [("Move", 50.92, 75.79), ("the", 79.43, 93.84), ("shards", 97.48, 125.75),
                          ("to", 129.38, 138.77)])
    + line(MONO, 167.99, [("spanner://quota/v2", 50.92, 154.01)])
    + line(SANS, 104.22, [("The", 195.97, 213.86), ("quota", 217.49, 243.38), ("manager", 247.02, 285.81),
                          ("calls", 289.44, 308.89), ("the", 312.52, 326.93)])
    + line(SANS, 117.77, [("function", 195.97, 233.02)])
    + line(MONO, 131.32, [("quota_manager.reserve_bytes()", 195.97, 358.85)])
    + line(SANS, 144.87, [("for", 195.97, 208.17), ("every", 211.8, 235.27), ("write,", 238.91, 264.48),
                          ("then", 268.11, 288.15), ("logs", 291.79, 309.48), ("it.", 313.11, 322.67)])
)


def test_a_paragraph_wrapped_onto_an_identifier_keeps_it_and_its_next_line() -> None:
    """The right column lost its middle line (to a code box with the left column's
    'reserve_bytes') and was cut in two around it; each item kept its words."""
    boxes = text_boxes(TWO_COLUMNS)
    right = box_with(boxes, "The quota manager")
    assert words_of(right) == ["The quota manager calls the function quota_manager.reserve_bytes() "
                               "for every write, then logs it."], words_of(right)
    left = box_with(boxes, "30% of writes")
    assert words_of(left) == ["30% of writes go through reserve_bytes", "p99 latency is 1.8\xa0s",
                              "Move the shards to spanner://quota/v2"], words_of(left)
    assert len(boxes) == 2


def test_a_code_box_takes_no_line_of_the_column_beside_it() -> None:
    """A code line in the left column, then one in the right column a line lower: the code
    branch of `joins_box` asked only that the line start right of the box's left edge, and
    made one box of both, its second line 25 spaces in."""
    spans = line(MONO, 121.36, [("reserve_bytes", 50.92, 123.77)]) + \
        line(MONO, 131.32, [("quota_manager.reserve_bytes()", 195.97, 358.85)])
    boxes = text_boxes(spans)
    assert sorted(words_of(b)[0] for b in boxes) == ["quota_manager.reserve_bytes()", "reserve_bytes"], \
        [words_of(b) for b in boxes]


# The emit hunt's r_url.tex: an item whose \\url starts on its first line and wraps twice, then
# a short item; hyperref's link rectangles, one per line, all to the one address.
LONG_URL = "https://github.com/example-lab/robust-estimation-benchmarks/tree/main/experiments/synthetic"
URL_OVER_THREE_LINES = (
    bullet(111.32, 36.22)
    + line(SANS, 111.32, [("Code", 50.16, 73.36), ("and", 76.99, 93.49), ("data:", 97.12, 120.18)])
    + line(MONO, 111.32, [("https://github.com/example-lab/", 125.1, 303.15)])
    + line(MONO, 124.87, [("robust-estimation-benchmarks/tree/main/", 50.17, 274.52)])
    + line(MONO, 138.42, [("experiments/synthetic", 50.17, 170.44)])
    + bullet(154.96, 36.23)
    + line(SANS, 154.96, [("Slides:", 50.17, 79.09)])
    + line(MONO, 154.96, [("https://example.org/talks/2026/robust.pdf", 83.98, 318.8)])
)
URL_OVER_THREE_LINKS: list[RawLink] = [
    {"bbox": [124.11, 102.66, 335.48, 114.65], "uri": LONG_URL},
    {"bbox": [49.17, 116.21, 335.48, 127.41], "uri": LONG_URL},
    {"bbox": [49.17, 129.76, 171.43, 141.75], "uri": LONG_URL},
    {"bbox": [82.99, 146.3, 319.8, 158.29], "uri": "https://example.org/talks/2026/robust.pdf"},
]


def test_an_item_whose_url_wraps_over_two_more_lines_keeps_it() -> None:
    """'robust-estimation-benchmarks/tree/main/' over 'experiments/synthetic', both monospaced and
    one pitch apart, looked like a listing's first two lines (`opens_listing`): the address's last
    two lines were a box of their own, without the item's bullet (emit hunt, r_url)."""
    boxes = linked_boxes(URL_OVER_THREE_LINES, URL_OVER_THREE_LINKS)
    assert len(boxes) == 1, [words_of(b) for b in boxes]
    texts = words_of(boxes[0])
    assert len(texts) == 2 and all(p.get("bullet") for p in boxes[0]["paragraphs"]), texts
    assert texts[0].startswith("Code and data:") and texts[0].endswith(" " + LONG_URL), texts
    assert not boxes[0].get("code")


# r_url3.tex: a sentence, then the address TeX moved whole onto the next line and wrapped once.
ZENODO = "https://zenodo.org/records/1234567/files/benchmark_results_2026_full.tar.gz?download=1"
URL_UNDER_ITS_SENTENCE = (
    line(SANS, 117.25, [("All", 28.35, 40.8), ("data", 44.44, 64.48), ("are", 68.12, 81.62),
                        ("on", 85.25, 96.33), ("Zenodo:", 99.96, 136.97)])
    + line(MONO, 130.8, [("https://zenodo.org/records/1234567/files/benchmark_", 28.35, 320.44)])
    + line(MONO, 144.35, [("results_2026_full.tar.gz?download=1", 28.35, 228.8)])
)
URL_UNDER_ITS_SENTENCE_LINKS: list[RawLink] = [
    {"bbox": [27.35, 122.23, 335.48, 134.22], "uri": ZENODO},
    {"bbox": [27.35, 136.69, 229.79, 147.77], "uri": ZENODO},
]


def test_a_url_moved_whole_under_its_sentence_stays_in_its_paragraph() -> None:
    """The address was a box apart from 'All data are on Zenodo:': its two lines, one link,
    looked like a listing opening under the sentence (emit hunt, r_url3)."""
    boxes = linked_boxes(URL_UNDER_ITS_SENTENCE, URL_UNDER_ITS_SENTENCE_LINKS)
    assert [words_of(b) for b in boxes] == [["All data are on Zenodo: " + ZENODO]], [words_of(b) for b in boxes]


def test_a_listing_of_addresses_under_prose_stays_a_listing() -> None:
    """The guard `opens_listing` keeps: prose running to the measure, then monospaced lines each
    linked to an address of its own - a list of mirrors, no address wrapped."""
    first, second = "https://mirror-one.example.org/pub/", "https://mirror-two.example.org/pub/"
    spans = line(SANS, 171.46, [("The", 28.35, 46.24), ("benchmark", 49.88, 99.39), ("runs", 103.02, 123.04),
                                ("every", 126.67, 150.14), ("sort", 153.78, 172.06), ("on", 175.7, 186.78),
                                ("the", 190.41, 204.82), ("same", 208.46, 232.26), ("inputs", 235.9, 263.04),
                                ("from", 266.67, 288.17), ("these", 291.8, 315.06), ("hosts:", 318.7, 334.48)]) + \
        line(MONO, 185.01, [(first, 28.35, 228.85)]) + line(MONO, 198.56, [(second, 28.35, 228.85)])
    links: list[RawLink] = [{"bbox": [27.35, 176.44, 229.85, 188.43], "uri": first},
                            {"bbox": [27.35, 189.99, 229.85, 201.98], "uri": second}]
    boxes = linked_boxes(spans, links)
    prose = box_with(boxes, "The benchmark")
    assert words_of(prose) == ["The benchmark runs every sort on the same inputs from these hosts:"], words_of(prose)
    code = box_with(boxes, "mirror-one")
    assert words_of(code) == [first, second], words_of(code)


def bera(baseline: float, words: list[tuple[str, float, float]]) -> list[RawSpan]:
    return [word(t, BERA, 8.73, x0, baseline, x1) for t, x0, x1 in words]


def scaled_listing(top: float) -> list[RawSpan]:
    """r5_scaled_mono.tex: \\usepackage[scaled=0.8]{beramono}, a verbatim of three lines on the
    text's 13.55 pt baselines (1.55 em of its 8.73 pt glyphs)."""
    return bera(top, [("class", 28.35, 54.62), ("Point:", 59.87, 91.39)]) + \
        bera(top + 13.55, [("x:", 49.36, 59.87), ("float", 65.12, 91.39), ("=", 96.65, 101.9), ("0.0", 107.15, 122.92)]) + \
        bera(top + 27.1, [("y:", 49.36, 59.87), ("float", 65.12, 91.39), ("=", 96.65, 101.9), ("0.0", 107.15, 122.92)])


def test_a_listing_in_a_scaled_mono_face_is_one_box_with_its_indentation() -> None:
    """Each line was a box of its own, its indentation lost: code joined only within 1.35 em."""
    boxes = text_boxes(scaled_listing(119.45))
    assert len(boxes) == 1 and boxes[0].get("code"), [words_of(b) for b in boxes]
    assert words_of(boxes[0]) == ["class Point:", "    x: float = 0.0", "    y: float = 0.0"]


# -- the guards that keep code and prose apart --------------------------------------------------

def test_a_hand_broken_line_of_code_under_prose_stays_apart() -> None:
    """`Run:\\\\ \\texttt{make}`: 'make' would have fitted after 'Run:', so TeX did not wrap it."""
    spans = line(SANS, 171.46, [("Run:", 28.35, 49.55)]) + line(MONO, 185.01, [("make", 28.35, 51.26)])
    texts = [t for b in text_boxes(spans) for t in words_of(b)]
    assert sorted(texts) == ["Run:", "make"], texts


def test_a_listing_under_prose_running_to_the_measure_is_no_wrap() -> None:
    """Prose whose last line ends at the measure, then a listing one line pitch below: its
    first line meets every test of a wrap, but the line under it is code too."""
    spans = line(SANS, 171.46, [("The", 28.35, 46.24), ("benchmark", 49.88, 99.39), ("runs", 103.02, 123.04),
                                ("every", 126.67, 150.14), ("sort", 153.78, 172.06), ("on", 175.7, 186.78),
                                ("the", 190.41, 204.82), ("same", 208.46, 232.26), ("inputs", 235.9, 263.04),
                                ("and", 266.67, 283.17), ("then", 286.8, 306.84), ("prints:", 310.48, 334.48)]) + \
        line(MONO, 185.01, [("size", 28.35, 51.26), ("time", 57.0, 79.91)]) + \
        line(MONO, 198.56, [("1000", 28.35, 51.26), ("0.4", 57.0, 74.18)])
    boxes = text_boxes(spans)
    prose = box_with(boxes, "The benchmark")
    assert words_of(prose) == ["The benchmark runs every sort on the same inputs and then prints:"], words_of(prose)
    code = box_with(boxes, "size")
    assert code.get("code") and words_of(code) == ["size time", "1000 0.4"], words_of(code)


def test_a_scaled_listing_under_another_stays_its_own_box() -> None:
    """Two scaled listings 1.78 em apart (their \\topsep): within LISTING_PITCH_EM, but not the
    1.55 em their lines follow at, so two boxes."""
    first = scaled_listing(119.45)
    second = scaled_listing(119.45 + 27.1 + 15.5)
    boxes = text_boxes(first + second)
    assert [len(b["paragraphs"]) for b in boxes] == [3, 3], [words_of(b) for b in boxes]


# t8/json.tex, ind.tex: verbatim listings whose next line is indented past the box built so far.
JSON_LISTING = (
    line(MONO, 108.81, [("{", 28.35, 34.07)])
    + line(MONO, 122.36, [('"name":', 39.8, 79.89), ('"beamer2slides",', 85.62, 177.26)])
    + line(MONO, 135.91, [('"version":', 39.8, 97.07), ('"0.15.1",', 102.8, 154.35)])
    + line(MONO, 149.46, [('"tags":', 39.8, 79.89), ('["pdf",', 85.62, 125.71), ('"slides"]', 131.44, 182.98)])
    + line(MONO, 163.01, [("}", 28.35, 34.07)])
)
ASSEMBLY_LISTING = (
    line(MONO, 114.59, [("_start:", 28.35, 68.44)])
    + line(MONO, 128.14, [("mov", 74.16, 91.35), ("eax,", 97.07, 119.98), ("1", 125.71, 131.44)])
    + line(MONO, 141.69, [("mov", 74.16, 91.35), ("ebx,", 97.07, 119.98), ("0", 125.71, 131.44)])
    + line(MONO, 155.24, [("int", 74.16, 91.35), ("0x80", 97.07, 119.98)])
)


def test_a_listing_indented_past_its_first_line_is_one_box() -> None:
    """A JSON object opening on '{', a label then instructions 8 spaces in: the code branch's
    right-edge test (a line starting right of the box is another column's) cut each listing
    where its line was indented past the box so far, into 3 and 2 boxes, the indentation lost."""
    json_boxes = text_boxes(JSON_LISTING)
    assert len(json_boxes) == 1 and json_boxes[0].get("code"), [words_of(b) for b in json_boxes]
    assert words_of(json_boxes[0]) == ["{", '  "name": "beamer2slides",', '  "version": "0.15.1",',
                                       '  "tags": ["pdf", "slides"]', "}"]
    asm = text_boxes(ASSEMBLY_LISTING)
    assert len(asm) == 1 and asm[0].get("code"), [words_of(b) for b in asm]
    assert words_of(asm[0])[:2] == ["_start:", "        mov eax, 1"]
