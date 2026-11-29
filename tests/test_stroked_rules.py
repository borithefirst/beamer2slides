"""xdvipdfmx draws a rule (\\vrule) as one stroked line as wide as the rule is thick, where pdfTeX
fills its rectangle: beamer's square item bullets under xelatex (ML m_sqd_xelatex.pdf) were lines
0 pt wide, and the list lost them. A round cap inks no box: TikZ's round dots (codereview4
rc.pdf) read as boxes made their list one picture. Geometry from those pages; no PDF."""

from beamer2slides import extract
from beamer2slides.classify import classify_page
from beamer2slides.pdf.api import Drawing, LineCap, LineItem
from beamer2slides.raw_types import RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909


def stroke(a: tuple[float, float], b: tuple[float, float], width: float, cap: LineCap) -> Drawing:
    item: LineItem = ("l", a, b)
    return {"type": "s", "items": [item], "rect": (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])),
            "color": (0.2, 0.2, 0.7), "stroke_opacity": 1.0, "width": width, "dash": (), "dash_phase": 0.0,
            "cap": cap, "object": 3}


def words(line: list[tuple[str, float, float]], baseline: float, first: int) -> list[RawSpan]:
    return [{"id": f"p0s{first + i}", "text": text, "font": "LMSans10-Regular", "size": BODY, "color": "#000000",
             "alpha": 255, "origin": [x0, baseline], "bbox": [x0, baseline - 8.79, x1, baseline + 2.12],
             "dir": [1.0, 0.0], "smallcaps": False} for i, (text, x0, x1) in enumerate(line)]


def test_a_rule_drawn_as_a_thick_stroke_is_its_filled_square() -> None:
    d = extract._rule_box(stroke((42.29, 108.06), (42.29, 103.22), 4.84, "butt"))
    assert d["type"] == "f" and d.get("fill") == (0.2, 0.2, 0.7)
    assert [round(v, 2) for v in d["rect"]] == [39.87, 103.22, 44.71, 108.06]    # pdfTeX: 39.86 ... 44.71
    assert d["items"] == [("re", d["rect"])]


def test_hairlines_and_slanted_or_dashed_strokes_stay_lines() -> None:
    """A table's rules (booktabs' 0.4-0.8 pt along 20 pt and more, either way) are lines, as are a
    slanted stroke (its ink is no upright box), a dashed one and a dot of no length."""
    kept = [stroke((30.0, 100.0), (330.0, 100.0), 0.8, "butt"), stroke((60.0, 90.0), (60.0, 110.0), 0.4, "butt"),
            stroke((10.0, 10.0), (13.0, 13.0), 4.0, "butt"), stroke((5.0, 5.0), (5.0, 5.0), 3.0, "butt")]
    dashed = stroke((42.29, 108.06), (42.29, 103.22), 4.84, "butt")
    dashed["dash"] = (1.0, 1.0)
    for d in kept + [dashed]:
        assert extract._rule_box(d) is d


def test_square_item_bullets_drawn_as_strokes_are_square_bullets() -> None:
    bullets = [raw for k, d in enumerate(
        [extract._rule_box(stroke((42.29, 108.06), (42.29, 103.22), 4.84, "butt")),
         extract._rule_box(stroke((42.29, 124.6), (42.29, 119.75), 4.84, "butt"))])
        if (raw := extract._drawing(f"p0d{k}", d, d["type"], None, None, 1)) is not None]
    spans = words([("First", 50.17, 70.83), ("point", 74.45, 98.03), ("of", 101.67, 110.46),
                   ("the", 114.09, 128.51), ("talk", 132.15, 149.27)], 108.06, 0) + \
        words([("Second", 50.17, 82.65), ("point", 86.27, 109.86), ("of", 113.49, 122.29),
               ("the", 125.92, 140.34), ("talk", 143.97, 161.1)], 124.6, 5)
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": bullets,
                    "links": [], "frame_label": None}
    slide = classify_page(raw, BODY)
    bulleted = [p.get("bullet") for e in slide["elements"] if e["kind"] == "text" for p in e["paragraphs"]]
    assert [b and (b["kind"], b.get("shape")) for b in bulleted] == [("shape", "square")] * 2


def test_a_square_capped_rule_reaches_half_its_width_past_each_end() -> None:
    """A projecting square cap inks w/2 beyond each end: the box is the line plus those, along it."""
    d = extract._rule_box(stroke((40.0, 100.0), (42.0, 100.0), 3.0, "square"))
    assert d["type"] == "f" and [round(v, 2) for v in d["rect"]] == [38.5, 98.5, 43.5, 101.5]
    # 1.5 wide over 2 pt would be a box with butt caps; its ink, 2 + 1.5 = 3.5 pt long, is under
    # half as wide as long: a line
    thin = stroke((40.0, 100.0), (42.0, 100.0), 1.5, "square")
    assert extract._rule_box(thin) is thin


def test_a_round_capped_dot_is_no_box() -> None:
    """TikZ's `\\draw[line width=4pt, line cap=round] (0,0)--(0.05,0)`: a 1.42 pt line 3.99 pt wide
    inks a 5.4 x 4 pt stadium, not the 1.42 x 3.99 box the line's ends would make."""
    d = stroke((41.3, 120.05), (42.72, 120.05), 3.99, "round")
    assert extract._rule_box(d) is d


def test_a_list_of_round_dots_stays_native_text() -> None:
    """rc.pdf's itemize with round-capped dot bullets: read as boxes the dots made the list one
    picture (pdflatex and xelatex alike); as strokes its items are native text."""
    dots = [raw for k, d in enumerate(
        [extract._rule_box(stroke((41.3, 120.05), (42.72, 120.05), 3.99, "round")),
         extract._rule_box(stroke((41.3, 136.59), (42.72, 136.59), 3.99, "round"))])
        if (raw := extract._drawing(f"p0d{k}", d, d["type"], None, None, 1)) is not None]
    spans = words([("First", 50.17, 70.83), ("item", 74.45, 94.5)], 122.96, 0) + \
        words([("Second", 50.17, 82.65), ("item", 86.27, 106.33)], 139.49, 2)
    raw: RawPage = {"index": 0, "label": "1", "size": [W, H], "spans": spans, "images": [], "drawings": dots,
                    "links": [], "frame_label": None}
    slide = classify_page(raw, BODY)
    assert [e["kind"] for e in slide["elements"]] == ["text"]
    texts = ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
             for p in e["paragraphs"]]
    assert texts == ["First item", "Second item"]
