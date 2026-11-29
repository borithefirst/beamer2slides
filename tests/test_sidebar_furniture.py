"""The deck's furniture off the header and footer bands, on synthetic pages modelled on the
template hunt's reproducers: a PaloAlto sidebar whose sections are set at \\small (9.96 pt of a
10.91 pt body, over the 0.78 share the page takes as theme by size), and a background template's
watermark drawn under every frame's words ('CONFIDENTIAL' at 42.83 pt). Both were a body text box
on every slide; the watermark's was made after the items, over them."""

from beamer2slides import classify as C
from beamer2slides.ir import TextElement, deck_json, slide_of
from beamer2slides.json_types import JsonObject
from beamer2slides.raw_types import RawDoc, RawDrawing, RawPage, RawSpan

from .json_reads import jobj, jobjs, jstr

W, H = 362.83, 272.13
SANS = "SFSS1000"
BODY = 10.91
SIDEBAR = (0.0, 44.8, 44.8, 272.13)  # PaloAlto's sidebar panel under the headline's corner
SECTIONS = ["Background", "Field trial", "Conclusion"]
CHAR = 0.46  # em per character


class Page:
    def __init__(self, index: int) -> None:
        self.index = index
        self.spans: list[RawSpan] = []
        self.drawings: list[RawDrawing] = []

    def words(self, text: str, x0: float, baseline: float, size: float, color: str) -> list[RawSpan]:
        """A line of words a word space apart, one span each, drawn after what the page holds."""
        out: list[RawSpan] = []
        for word in text.split():
            w = len(word) * CHAR * size
            s: RawSpan = {"id": f"p{self.index}s{len(self.spans)}", "text": word, "font": SANS, "size": size,
                          "color": color, "alpha": 255, "origin": [x0, baseline],
                          "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
                          "dir": [1.0, -0.0], "smallcaps": False}
            self.spans.append(s)
            out.append(s)
            x0 += w + 0.33 * size
        return out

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


def texts(d: JsonObject, page: int) -> list[TextElement]:
    out: list[TextElement] = []
    for e in slide_of(jobj(d, "slides", page))["elements"]:
        if e["kind"] == "text":
            out.append(e)
    return out


def words_of(e: TextElement) -> str:
    return " | ".join("".join(r["text"] for r in p["runs"]) for p in e["paragraphs"])


def layout_words(d: JsonObject) -> list[str]:
    return ["".join(jstr(r, "text") for r in jobjs(t, "paragraphs", 0, "runs")) for t in jobjs(d, "layout_texts")]


# ---------------------------------------------------------------- a sidebar at \small

def sidebar_frame(n: int, current: int, sections: list[str], panel: bool) -> tuple[Page, list[str], list[str]]:
    """A PaloAlto frame: the sidebar's short title at the body size in white, its sections at
    9.96 pt (the current one white, the others pale), then the frame's title and two body
    lines; returns the page, its sidebar title's span ids and its sections'. With no `panel`
    the same words stand in the body area: a \\tableofcontents[currentsection] repeated on
    section pages."""
    page = Page(n)
    page.fill((0.0, 0.0, W, H), "#ffffff")
    page.fill((0.0, 0.0, W, 44.8), "#3333b3")
    x = 3.0 if panel else 120.0
    if panel:
        page.fill(SIDEBAR, "#3333b3")
    short = [s["id"] for s in page.words("Edge caching", x, 66.0, BODY, "#ffffff")]
    side: list[str] = []
    for k, section in enumerate(sections):
        color = "#ffffff" if k == current else "#8585d1"
        side += [s["id"] for s in page.words(section, x, 100.0 + 25.0 * k, 9.96, color)]
    page.words(f"Frame number {n + 1}", 53.0, 26.0, 14.35, "#ffffff")
    page.words("Twelve base stations in two cities, one cache each.", 59.0 if panel else 30.0, 190.0, BODY, "#000000")
    page.words("The hit ratio was about one half of all requests.", 59.0 if panel else 30.0, 204.0, BODY, "#000000")
    return page, short, side


def test_a_sidebars_steady_words_are_furniture_and_its_changing_ones_a_box_of_their_own() -> None:
    # (a \normalsize sidebar's 'Edge caching', the same on every slide, was the title page's
    # title: it is the layout's. The sections at 9.96 / 10.91 = 0.913, over the 0.78 theme share,
    # change with the current one's highlight: theme text that changes is baked, so they stay
    # the slide's words - in a box of their own, not the frame's body or title)
    built = [sidebar_frame(n, min(n, 2), SECTIONS, True) for n in range(4)]
    found = C.furniture(doc([p for p, _, _ in built]), BODY)
    for n, (_, short, side) in enumerate(built):
        assert set(short) <= found[n] and not set(side) & found[n], n
    d = deck_json(C.classify(doc([p for p, _, _ in built])))
    assert "Edge caching" in layout_words(d)
    for n, (_, short, side) in enumerate(built):
        els = texts(d, n)
        assert not any(sid in e["spans"] for e in els for sid in short), [words_of(e) for e in els]
        holder = [e for e in els if set(side) & set(e["spans"])]
        assert len(holder) == 1 and set(side) <= set(holder[0]["spans"]), [words_of(e) for e in els]
        assert holder[0]["role"] == "body" and "Twelve" not in words_of(holder[0]), words_of(holder[0])
        assert any(e["role"] == "title" and words_of(e) == f"Frame number {n + 1}" for e in els)


def test_sections_repeated_in_the_body_area_are_no_furniture() -> None:
    # (no side artwork under them: a \tableofcontents[currentsection] on each section page stays
    # the page's list)
    built = [sidebar_frame(n, min(n, 2), SECTIONS, False) for n in range(4)]
    found = C.furniture(doc([p for p, _, _ in built]), BODY)
    assert not any(sid in found[n] for n, (_, short, side) in enumerate(built) for sid in short + side)


def test_a_sidebar_on_two_frames_is_no_furniture() -> None:
    built = [sidebar_frame(n, n, SECTIONS, True) for n in range(2)]
    assert C.furniture(doc([p for p, _, _ in built]), BODY) == {}


# ---------------------------------------------------------------- a background template's watermark

ITEMS = [["Revenue grew by 12% over the last quarter", "Two new customers signed in September"],
         ["Supply delays could push the launch to January.", "We keep a second supplier on standby."],
         ["Approve the hiring plan", "Pick the launch city"]]


def stamped(n: int, under: bool) -> tuple[Page, list[str]]:
    """A default-theme frame with 'CONFIDENTIAL' at 42.83 pt in light grey across its middle,
    drawn first (the background template, `under`) or last; its title and items, the items over
    the word's box. Returns the page and the watermark's span ids."""
    page = Page(n)
    page.fill((0.0, 0.0, W, H), "#ffffff")

    def mark() -> list[str]:
        return [s["id"] for s in page.words("CONFIDENTIAL", 13.5, 149.6, 42.83, "#e6e6e6")]
    stamp: list[str] = mark() if under else []
    page.words(["Quarterly numbers", "Risks", "Decisions needed"][n], 8.5, 20.5, 14.35, "#3333b3")
    for k, item in enumerate(ITEMS[n]):
        page.words(item, 50.2, 111.4 + 16.6 * k, BODY, "#000000")
    return page, stamp if under else mark()


def test_a_watermark_drawn_under_every_frame_is_layout_text() -> None:
    built = [stamped(n, True) for n in range(3)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    for n, (_, stamp) in enumerate(built):
        assert set(stamp) <= found[n], n
    d = deck_json(C.classify(doc([p for p, _ in built])))
    for n, (_, stamp) in enumerate(built):
        assert not any(sid in e["spans"] for e in texts(d, n) for sid in stamp), [words_of(e) for e in texts(d, n)]
    assert "CONFIDENTIAL" in layout_words(d)


def test_a_stamp_drawn_over_the_words_stays_the_slides() -> None:
    # (drawn after the items it lies over the frame: no layout text under the slide's words)
    built = [stamped(n, False) for n in range(3)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    assert not any(sid in found[n] for n, (_, stamp) in enumerate(built) for sid in stamp)


def test_a_frame_title_repeated_on_every_frame_is_no_underlay() -> None:
    # (drawn first where no headline is drawn, and larger than the body, but no word over it)
    pages: list[Page] = []
    for n in range(4):
        page = Page(n)
        page.words("Worked example", 8.5, 20.5, 14.35, "#3333b3")
        page.words(f"Step {n + 1} of the proof goes here in words", 30.0, 140.0, BODY, "#000000")
        pages.append(page)
    assert not any(C.furniture(doc(pages), BODY).values())


# ---------------------------------------------------------------- guards from codereview11

def pipeline(n: int, note: bool, label: str) -> tuple[Page, list[str]]:
    """A 'Pipeline' frame of a TikZ diagram four frames repeat (three filled boxes, their labels
    at the body size after the title, in colour `label`); with a `note`, a red 9.96 pt 'new'
    printed over the 'Model' label. Returns the page and the label's span ids."""
    page = Page(n)
    page.fill((0.0, 0.0, W, H), "#ffffff")
    for box in [(59.1, 112.0, 121.5, 140.4), (150.2, 112.0, 212.6, 140.4), (241.3, 112.0, 303.7, 140.4)]:
        page.fill(box, "#d9d9ff")
    page.words("Pipeline", 8.5, 20.6, 14.35, "#3333b3")
    page.words("Input data", 66.5, 128.6, BODY, label)
    model = [s["id"] for s in page.words("Model", 167.2, 129.7, BODY, label)]
    page.words("Output", 256.1, 128.6, BODY, label)
    if note:
        page.words("new", 190.2, 121.0, 9.96, "#ff0000")
    return page, model


def test_a_repeated_diagram_label_a_note_is_printed_over_is_no_underlay() -> None:
    # (repeated, drawn before every word but the repeated title, overprinted on frame 2: as a
    # watermark the label was baked and the diagram a picture on all four frames)
    # (and in a light grey too: a faint run is an underlay only when set larger than the body)
    for label in ["#000000", "#e0e0e0"]:
        built = [pipeline(n, n == 1, label) for n in range(4)]
        found = C.furniture(doc([p for p, _ in built]), BODY)
        assert not any(sid in found[n] for n, (_, model) in enumerate(built) for sid in model), label


def column_frame(n: int, takeaway: str) -> tuple[Page, list[str]]:
    """A frame over a background template's light fill of the page's left 42%, its left column's
    bold 'Key takeaway' heading on that fill over the frame's own sentence; returns the page and
    the heading's span ids."""
    page = Page(n)
    page.fill((0.0, 0.0, W, H), "#ffffff")
    page.fill((0.0, 0.0, 152.4, H), "#e6e6ff")
    page.words(f"Results {n + 1}", 8.5, 20.6, 14.35, "#3333b3")
    heading = [s["id"] for s in page.words("Key takeaway", 28.4, 44.4, BODY, "#000000")]
    page.words(takeaway, 28.4, 58.0, BODY, "#000000")
    page.words("We measured ten runs.", 187.9, 47.4, BODY, "#000000")
    return page, heading


def test_a_heading_repeated_in_a_coloured_column_is_no_furniture() -> None:
    # (the fill is 42% of the page wide: a column of the frame's, no sidebar; as furniture the
    # heading left the body box of every slide)
    built = [column_frame(n, t) for n, t in enumerate(["Latency drops by half.", "Memory is flat.", "Cost goes up.",
                                                       "It depends."])]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    assert not any(sid in found[n] for n, (_, heading) in enumerate(built) for sid in heading)


def test_a_watermark_after_the_templates_own_label_is_layout_text() -> None:
    # (x_CustomPanel's template prints its lab's name on a side panel before the watermark: both
    # are repeated words the page opens on, before the frame's own)
    pages: list[Page] = []
    stamps: list[list[str]] = []
    for n in range(3):
        page = Page(n)
        page.fill((0.0, 0.0, W, H), "#ffffff")
        page.words("ACME Research Lab", 4.0, 140.0, 12.0, "#003366")
        stamps.append([s["id"] for s in page.words("CONFIDENTIAL", 13.5, 149.6, 42.83, "#e6e6e6")])
        page.words(["Quarterly numbers", "Risks", "Decisions needed"][n], 8.5, 20.5, 14.35, "#3333b3")
        for k, item in enumerate(ITEMS[n]):
            page.words(item, 50.2, 111.4 + 16.6 * k, BODY, "#000000")
        pages.append(page)
    found = C.furniture(doc(pages), BODY)
    assert all(set(stamp) <= found[n] for n, stamp in enumerate(stamps))


# ---------------------------------------------------------------- guards from codereview12
WM_ITEMS = [["Latency matters for all users", "Clouds are far away from them", "Edge nodes are close"],
            ["We fit a queueing model to the traces from all users of the service."],
            ["Latency halves on every workload we tried in the lab and in", "production."],
            ["Place the work near the data, not the data near the work."]]
WM_SIZE = 17.21  # \LARGE over a 10.91 pt body: 1.58x
WM_X = 28.35 + len("production.") * CHAR * BODY + 0.1  # where 'production.' ends, on the frame 'Results'


def draft_frame(n: int, color: str) -> tuple[Page, list[str]]:
    """codereview12's wm.tex: a background template draws a \\LARGE bold 'CONFIDENTIAL DRAFT' in
    `color` at the page's centre (17.21 pt, baseline 142.04), first; then the frame's title and
    lines. On frame 0 the second item runs across it; on frame 2 the paragraph's last line,
    'production.', ends where it starts, 5.7 pt over its baseline. Returns the page and the
    watermark's span ids."""
    page = Page(n)
    stamp = [s["id"] for s in page.words("CONFIDENTIAL DRAFT", WM_X, 142.04, WM_SIZE, color)]
    page.words(["Motivation", "Method", "Results", "Summary"][n], 8.5, 21.6, 14.35, "#3333b3")
    for k, line in enumerate(WM_ITEMS[n]):
        page.words(line, 50.16 if n == 0 else 28.35, (115.3 if n == 0 else 122.79) + (16.54 if n == 0 else 13.54) * k,
                   BODY, "#000000")
    return page, stamp


def test_a_light_watermark_at_large_under_every_frame_is_layout_text() -> None:
    # (at black!12, 1.32 to the white page: under UNDERLAY_SIZE it was a body box on every slide,
    # and 'production.' a superscript of it)
    built = [draft_frame(n, "#e0e0e0") for n in range(4)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    assert all(set(stamp) <= found[n] for n, (_, stamp) in enumerate(built))
    d = deck_json(C.classify(doc([p for p, _ in built])))
    assert "CONFIDENTIAL DRAFT" in layout_words(d)
    assert [words_of(e) for e in texts(d, 2)] == [
        "Results", "Latency halves on every workload we tried in the lab and in production."]


def test_a_dark_run_at_large_a_word_is_printed_over_is_no_underlay() -> None:
    # (black!50, 3.9 to the page: readable, so only twice the body would make it one)
    built = [draft_frame(n, "#808080") for n in range(4)]
    found = C.furniture(doc([p for p, _ in built]), BODY)
    assert not any(sid in found[n] for n, (_, stamp) in enumerate(built) for sid in stamp)


def test_a_watermark_left_on_the_slide_is_no_script_of_the_words_it_touches() -> None:
    # (drawn before the title, lines away in the page's order from the 'production.' it touches)
    page, _ = draft_frame(2, "#808080")
    d = deck_json(C.classify(doc([page])))
    got = [words_of(e) for e in texts(d, 0)]
    assert "Latency halves on every workload we tried in the lab and in production." in got, got
    assert "CONFIDENTIAL DRAFT" in got, got
    assert all(r["script"] is None for e in texts(d, 0) for p in e["paragraphs"] for r in p["runs"])


def test_a_superscript_drawn_after_its_word_is_still_its_script() -> None:
    # (the guard above asks for a word of another line drawn between the two)
    page = Page(0)
    page.words("Results", 8.5, 21.6, 14.35, "#3333b3")
    page.words("Energy is E = mc", 28.35, 122.79, BODY, "#000000")
    page.words("2", 28.35 + len("Energy is E = mc") * CHAR * BODY + 0.2, 118.8, 7.97, "#000000")
    page.words("in every frame of reference.", 28.35, 136.33, BODY, "#000000")
    d = deck_json(C.classify(doc([page])))
    runs = [r for e in texts(d, 0) for p in e["paragraphs"] for r in p["runs"]]
    assert any(r["text"] == "2" and r["script"] == "super" for r in runs), [(r["text"], r["script"]) for r in runs]
