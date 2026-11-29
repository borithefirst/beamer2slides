"""A background drawn under every frame's words and too faint to read on its own: concrete's
cgauss texture of FontAwesome glyphs (16.9 pt in #3d553d on #364d36, rows of them over the whole
page). Furniture only on the pages whose rows repeat whole, the rest was artwork: icons joined
into one figure over the page that held the frame's title and list."""

from beamer2slides import classify as C
from beamer2slides.ir import deck_json, slide_of
from beamer2slides.raw_types import RawDoc, RawDrawing, RawPage, RawSpan

from .json_reads import jobj, jobjs, jstr

W, H = 364.19, 272.13
BODY = 10.91
GROUND = "#364d36"
INK = "#3d553d"         # the texture's glyphs: 1.13 to the ground
ICON = "FontAwesome"
ICON_SIZE = 16.94
SANS = "CMSS10"
ROWS = [22.0 + 22.0 * k for k in range(11)]  # the texture's baselines
GLYPHS = 15                                  # per row, an em and a third apart


class Page:
    def __init__(self, index: int) -> None:
        self.index = index
        self.spans: list[RawSpan] = []
        self.drawings: list[RawDrawing] = []

    def span(self, text: str, x0: float, baseline: float, size: float, color: str, font: str) -> RawSpan:
        w = (0.95 if font == ICON else 0.46 * len(text)) * size
        s: RawSpan = {"id": f"p{self.index}s{len(self.spans)}", "text": text, "font": font, "size": size,
                      "color": color, "alpha": 255, "origin": [x0, baseline],
                      "bbox": [x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size],
                      "dir": [1.0, -0.0], "smallcaps": False}
        self.spans.append(s)
        return s

    def words(self, text: str, x0: float, baseline: float) -> list[str]:
        out: list[str] = []
        for word in text.split():
            s = self.span(word, x0, baseline, BODY, "#ffffff", SANS)
            out.append(s["id"])
            x0 = s["bbox"][2] + 0.33 * BODY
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


ITEMS = [["Dense networks spend compute on every token", "Most tokens only need a few experts"],
         ["Routing decides which experts run", "The rest stay idle"],
         ["We learn the router end to end", "Load balancing keeps experts busy"],
         ["Score each expert", "Keep the top two"]]


def frame(n: int, odd_row: int | None) -> tuple[Page, list[str], list[str]]:
    """A cgauss frame: the ground, the texture's rows (each glyph its own span, row k's glyphs
    U+F0kk...), then the frame's title and its list over the texture's middle rows. On the row
    `odd_row` the page draws two glyphs as one span, as PDFium merges some ('… �'): that row
    repeats on no other page. Returns the page, the texture's span ids and the list's."""
    page = Page(n)
    page.fill((0.0, 0.0, W, H), GROUND)
    texture: list[str] = []
    for k, base in enumerate(ROWS):
        glyphs = [chr(0xF000 + 16 * k + j) for j in range(GLYPHS)]
        if k == odd_row:
            glyphs[3:5] = [glyphs[3] + " " + glyphs[4]]
        x = 3.0
        for g in glyphs:
            texture.append(page.span(g, x, base, ICON_SIZE, INK, ICON)["id"])
            x += (1.35 if len(g) == 1 else 2.7) * ICON_SIZE
    page.words(["First", "Second", "Third", "Fourth"][n], 30.0, 26.0)
    items: list[str] = []
    for k, item in enumerate(ITEMS[n]):
        items += page.words(item, 50.0, 128.0 + 17.0 * k)
    return page, texture, items


def doc(pages: list[Page]) -> RawDoc:
    return {"version": 1, "source": {"pdf": "", "producer": "", "pages": len(pages), "title": ""},
            "pages": [p.raw() for p in pages]}


def test_a_texture_row_a_page_draws_otherwise_does_not_end_the_texture_under_the_frame() -> None:
    # (the second frame draws its third row merged: the opening of repeated words it starts
    # with ended there, and every later row of the texture was the frame's own on every page)
    built = [frame(n, 2 if n == 1 else None) for n in range(4)]
    found = C.furniture(doc([p for p, _, _ in built]), BODY)
    odd = {sid for sid in built[1][1] if any(s["id"] == sid and " " in s["text"] for s in built[1][0].spans)}
    for n, (page, texture, items) in enumerate(built):
        row = {s["id"]: k for k, base in enumerate(ROWS) for s in page.spans if s["origin"][1] == base}
        repeated = [sid for sid in texture if not (n == 1 and row[sid] == 2)]
        assert set(repeated) <= found[n], (n, sorted({row[sid] for sid in repeated if sid not in found[n]}))
        assert not set(items) & found[n]
    assert odd and not odd & found[1]


def test_a_texture_of_faint_icons_is_no_figure_over_the_frames_list() -> None:
    built = [frame(n, 2 if n == 1 else None) for n in range(4)]
    d = deck_json(C.classify(doc([p for p, _, _ in built])))
    for n, (page, texture, items) in enumerate(built):
        slide = slide_of(jobj(d, "slides", n))
        assert [e["kind"] for e in slide["elements"]] == ["text", "text"], n
        held = {sid for e in slide["elements"] for sid in e["spans"]}
        assert set(items) <= held and not set(texture) & held, n
    # (icons say nothing as text: none goes to the layout, where its glyphs left the background
    # and the layout's box wrote none of them)
    for t in jobjs(d, "layout_texts"):
        assert "".join(jstr(r, "text") for r in jobjs(t, "paragraphs", 0, "runs")).strip()


def test_a_page_whose_texture_repeats_nowhere_still_keeps_it_under_the_list() -> None:
    # (a row the picture of a frame half hides is one no other page draws: faint icons are a
    # texture's wherever they stand, `texture_glyphs`)
    page, texture, items = frame(0, None)
    slide = C.classify_page(page.raw(), BODY)
    assert [e["kind"] for e in slide["elements"]] == ["text", "text"]
    held = {sid for e in slide["elements"] for sid in e["spans"]}
    assert set(items) <= held and not set(texture) & held


def test_a_faint_icon_of_the_frames_own_is_no_texture() -> None:
    # (a traffic light's amber icons, #f9a825 on white, 1.9: three glyphs on two rows, pictures
    # of the slide; as a texture's they left it for the background)
    page = Page(0)
    page.fill((0.0, 0.0, W, H), "#ffffff")
    page.words("Status", 30.0, 26.0)
    icons = [page.span(chr(0xF111), x, base, 9.0, "#f9a825", ICON)["id"]
             for x, base in [(300.0, 116.0), (330.0, 129.0), (360.0, 129.0)]]
    assert C.texture_glyphs(page.raw()) == frozenset()
    slide = C.classify_page(page.raw(), BODY)
    held = {sid for e in slide["elements"] if e["kind"] == "image" for sid in e["spans"]}
    assert set(icons) <= held


def test_a_table_of_faint_icons_is_no_texture() -> None:
    # (codereview14 grid: an availability table, gray!30 \\faCircle for "no" - 26 on 5 rows - on
    # the baselines of the names in its first column; as a texture's the circles left the slide
    # and its header split)
    page = Page(0)
    page.fill((0.0, 0.0, W, H), "#ffffff")
    page.words("Team availability", 30.0, 26.0)
    page.words("Mo Tu We Th Fr Sa Su", 90.0, 80.0)
    icons: list[str] = []
    for k, name in enumerate(["Ann", "Bob", "Cid", "Dee", "Eve"]):
        base = 95.0 + 15.0 * k
        page.words(name, 50.0, base)
        icons += [page.span(chr(0xF111), 90.0 + 25.0 * j, base, BODY, "#b3b3b3", ICON)["id"]
                  for j in range(6 if k else 2)]
    assert len(icons) >= 20
    assert C.texture_glyphs(page.raw()) == frozenset()
