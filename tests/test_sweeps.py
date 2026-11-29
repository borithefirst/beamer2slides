"""The sweeps that stand in for pair-by-pair loops answer as those loops did: which words of a
page share a row (`overlapping_rows`, which `build_lines` pairs words through), which native
line's band a glyph meets (`render.BandGrid`), and which rectangles cluster (`cluster_apart`).
Each is checked against the loop it replaced on random pages, and each is checked to ask far
fewer pairs than that loop on the page that made it slow."""

import math
import random

import pytest

from beamer2slides import classify_lines, classify_model
from beamer2slides.classify import Line, PageClassifier, Rect, Span, new_span
from beamer2slides.classify_model import cluster_apart, overlapping_rows
from beamer2slides.fonts import font_info
from beamer2slides.raw_types import RawPage, RawSpan
from beamer2slides.render import BAND_CELL, BandGrid, _intersects, _same_dir

W, H = 362.83, 272.13
PROSE = "LMSans10-Regular"
MONO = "LMMono10-Regular"
MATH = "CMMI10"
EXTENSION = "CMEX10"
WORDS = ["Reefs", "grow", "slowly", "in", "warm", "water", "x", "=", "f(x)", "and", "1", "2", "∑", "(", ")"]


def span(n: int, text: str, x0: float, baseline: float, size: float, font: str) -> Span:
    return new_span(id=f"p0s{n}", text=text, font=font, size=size, color="#000000",
                    rect=Rect(x0, baseline - 0.75 * size, x0 + max(1.0, len(text) * 0.5 * size), baseline + 0.25 * size),
                    baseline=baseline, horizontal=True, info=font_info(font), link=None, drawn=False, visual=None)


def raw(s: Span) -> RawSpan:
    return {"id": s.id, "text": s.text, "font": s.font, "size": s.size, "color": s.color, "alpha": 255,
            "origin": [s.rect.x0, s.baseline], "bbox": s.rect.as_list(), "dir": [1.0, 0.0], "smallcaps": False}


def page(spans: list[Span]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": [raw(s) for s in spans], "images": [],
            "drawings": [], "links": [], "frame_label": None}


def random_page(seed: int) -> list[Span]:
    """Rows of words of a few sizes and faces, some rows a line pitch apart and some nearer (a
    script's, a subtitle's), words a word space to a gutter apart, a few big delimiters."""
    rng = random.Random(seed)
    out: list[Span] = []
    y = 30.0
    while y < H - 20:
        size = rng.choice([11.0, 11.0, 8.0, 6.0, 14.4, 20.0])
        x = rng.uniform(10, 40)
        while x < W - 30:
            font = rng.choice([PROSE, PROSE, PROSE, MONO, MATH, EXTENSION])
            word_size = size if rng.random() < 0.8 else rng.choice([0.6, 0.7, 1.4]) * size
            shift = 0.0 if rng.random() < 0.8 else rng.uniform(-0.6, 0.6) * size
            s = span(len(out), rng.choice(WORDS), x, y + shift, word_size, font)
            out.append(s)
            x = s.rect.x1 + rng.choice([0.3, 0.33, 0.6, 1.5, 2.5]) * size
        y += rng.choice([4.0, 9.0, 13.5, 13.5, 16.0])
    return out


def lines_of(found: list[Line]) -> list[tuple[str, list[str]]]:
    return [(l.text, [s.id for s in l.spans]) for l in found]


def every_other(rects: list[Rect]) -> list[list[int]]:
    """The pair-by-pair loop's partners: every other span."""
    return [[j for j in range(len(rects)) if j != i] for i in range(len(rects))]


@pytest.mark.parametrize("seed", range(12))
def test_build_lines_joins_what_asking_every_pair_joined(seed: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """`build_lines` pairs each span only with those its box overlaps top to bottom: every join
    asks that, so the lines are those of asking every pair of the page."""
    spans = random_page(seed)
    swept = lines_of(PageClassifier(page(spans), 11.0).build_lines(spans))
    spans = random_page(seed)
    monkeypatch.setattr(classify_lines, "overlapping_rows", every_other)
    asked = lines_of(PageClassifier(page(spans), 11.0).build_lines(spans))
    assert swept == asked
    assert len(swept) < len(spans)  # (the page has rows to join)


def overlapping_by_pairs(rects: list[Rect]) -> list[list[int]]:
    return [[j for j in range(len(rects)) if j != i and min(a.y1, rects[j].y1) > max(a.y0, rects[j].y0)]
            for i, a in enumerate(rects)]


@pytest.mark.parametrize("seed", range(20))
def test_overlapping_rows_are_the_pairs_that_overlap(seed: int) -> None:
    rng = random.Random(seed)
    rects: list[Rect] = []
    for _ in range(rng.randint(0, 120)):
        y0 = rng.choice([rng.uniform(0, 200), float(rng.randint(0, 20) * 10)])  # (shared edges too)
        h = rng.choice([rng.uniform(0, 30), 10.0, 0.0, -2.0])  # (flat and upside-down boxes too)
        rects.append(Rect(rng.uniform(0, 300), y0, rng.uniform(0, 300), y0 + h))
    assert overlapping_rows(rects) == overlapping_by_pairs(rects)
    if rects:
        rects[0] = Rect(0.0, math.nan, 1.0, 5.0)  # (off the number line: every pair is asked)
        assert overlapping_rows(rects) == every_other(rects)


def test_a_dense_page_pairs_each_word_with_its_row_alone() -> None:
    """2202 words in 40 rows (hunt perf-4's dense page): 2.4 M pairs asked pair by pair, about
    a row's worth of partners per word swept."""
    rects = [Rect(10 + 6.5 * k, 20 + 13.5 * r - 8.25, 10 + 6.5 * k + 5.5, 20 + 13.5 * r + 2.75)
             for r in range(40) for k in range(55)]
    near = overlapping_rows(rects)
    assert all(len(others) == 54 for others in near)


def test_build_lines_asks_no_pair_of_rows_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    """Counted: `build_lines` on rows a line apart asks `between` only of words of a row."""
    spans = [span(r * 30 + k, "word", 10 + 11 * k, 20 + 13.5 * r, 11.0, PROSE) for r in range(16) for k in range(30)]
    seen: list[int] = []
    real = overlapping_rows

    def counted(rects: list[Rect]) -> list[list[int]]:
        near = real(rects)
        seen.append(sum(len(others) for others in near))
        return near
    monkeypatch.setattr(classify_lines, "overlapping_rows", counted)
    found = PageClassifier(page(spans), 11.0).build_lines(spans)
    assert len(found) == 16
    assert seen == [16 * 30 * 29]


def bands_by_pairs(bands: list[tuple[tuple[float, float, float, float], tuple[float, float]]],
                   box: tuple[float, float, float, float], direction: tuple[float, float]) -> bool:
    return any(_intersects(box, b) and _same_dir(direction, d) for b, d in bands)


def random_box(rng: random.Random) -> tuple[float, float, float, float]:
    x0, y0 = rng.uniform(-50, 400), rng.uniform(-50, 300)
    kind = rng.random()
    if kind < 0.05:
        return (x0, y0, x0 - rng.uniform(0, 20), y0 + 5)  # (upside down)
    if kind < 0.1:
        return (x0, y0, x0 + 1e7, y0 + 5)  # (wider than BAND_CELLS_MAX cells)
    if kind < 0.13:
        return (x0, math.nan, x0 + 5, y0)
    if kind < 0.2:
        x0 = BAND_CELL * rng.randint(0, 12)  # (on a cell's edge)
        return (x0, y0, x0 + BAND_CELL, y0 + rng.uniform(0, 12))
    return (x0, y0, x0 + rng.uniform(0, 60), y0 + rng.uniform(0, 14))


@pytest.mark.parametrize("seed", range(20))
def test_a_band_grid_finds_what_asking_every_band_found(seed: int) -> None:
    rng = random.Random(seed)
    directions = [(1.0, 0.0), (1.0, 0.0), (0.0, -1.0), (0.97, 0.26)]
    bands = [(random_box(rng), rng.choice(directions)) for _ in range(rng.randint(0, 80))]
    grid = BandGrid(bands)
    for _ in range(300):
        box, direction = random_box(rng), rng.choice(directions)
        assert grid.hits(box, direction) == bands_by_pairs(bands, box, direction), (box, direction)


def clusters_by_pairs(rects: list[Rect], gap: float, apart: list[bool], touch: float) -> list[list[float]]:
    parent = list(range(len(rects)))

    def find(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            if rects[i].expand(gap).intersects(rects[j]) \
                    and not (apart[i] and apart[j] and not rects[i].expand(touch).intersects(rects[j])):
                parent[find(i)] = find(j)
    groups: dict[int, list[Rect]] = {}
    for i, r in enumerate(rects):
        groups.setdefault(find(i), []).append(r)
    return [classify_model.union_all(g).as_list() for g in groups.values()]


@pytest.mark.parametrize("seed", range(20))
def test_cluster_apart_groups_what_asking_every_pair_grouped(seed: int) -> None:
    rng = random.Random(seed)
    rects = []
    for _ in range(rng.randint(1, 150)):
        x, y = rng.uniform(0, 300), rng.uniform(0, 200)
        rects.append(Rect(x, y, x + rng.uniform(0, 25), y + rng.uniform(0, 25)))
    apart = [rng.random() < 0.3 for _ in rects]
    gap, touch = rng.choice([0.5, 3.0, 8.8]), rng.choice([0.0, 1.0])
    assert [r.as_list() for r in cluster_apart(rects, gap, apart, touch)] == clusters_by_pairs(rects, gap, apart, touch)


def test_marks_of_one_group_are_not_asked_again() -> None:
    """3000 overlapping scatter marks (hunt perf-5's plot, 10,000 of them): 162,463 pairs meet,
    and the sweep hands its caller only the 2999 that join two groups."""
    rng = random.Random(7)
    rects = []
    for _ in range(3000):
        x, y = rng.uniform(0, 60), rng.uniform(0, 60)
        rects.append(Rect(x, y, x + 3, y + 3))
    parent = list(range(len(rects)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    given = 0
    for i, j in classify_model._pairs_within(rects, 3.0, parent, find):
        given += 1
        assert find(i) != find(j)
        parent[find(i)] = find(j)
    assert given == len(rects) - 1  # (one group: each pair given joined two)
