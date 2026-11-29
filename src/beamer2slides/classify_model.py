"""The page as classify sees it: rectangles, and the spans, lines and paragraphs of its text."""

import functools
import math
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, TypedDict, Union

from . import bidi, ir
from .fonts import FontInfo
from .raw_types import PathItem, RawDrawing, RawPage, RawSpan


# Math extension fonts: big operators, big delimiters, radical signs - glyphs that hang from their
# origin (Computer Modern's CMEX, Latin Modern's LMMathExtension, txfonts/pxfonts/newtx's, kpfonts'
# Kp--M-Ex-Regular / Kp--M-Exa-Regular and their light and medium cuts: its ∑ stayed baked).
EXTENSION_FONT_RE = re.compile(r"^(CMEX|EUEX|ESINT|(NEW)?(N?TX|PX)EX|KP(LIGHT)?MEXA?(REGULAR|MEDIUM))|MATHEXTENSION")


@functools.lru_cache(maxsize=None)
def extension_font(font: str) -> bool:
    # (a deck has a few dozen font names, asked about 770,000 times on an 86-slide deck)
    return bool(EXTENSION_FONT_RE.search(re.sub(r"[^A-Z0-9]", "", font.split("+", 1)[-1].upper())))


@dataclass
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def of(cls, values: Sequence[float]) -> "Rect":
        return cls(*values)

    @property
    def w(self) -> float:
        return self.x1 - self.x0

    @property
    def h(self) -> float:
        return self.y1 - self.y0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    def expand(self, d: float) -> "Rect":
        return Rect(self.x0 - d, self.y0 - d, self.x1 + d, self.y1 + d)

    def intersects(self, o: "Rect") -> bool:
        return self.x0 < o.x1 and o.x0 < self.x1 and self.y0 < o.y1 and o.y0 < self.y1

    def contains(self, x: float, y: float) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    def contains_rect(self, o: "Rect", tol: float) -> bool:
        """`o` lies within this rectangle grown by `tol` (0.5: a stroke's half width, rounding)."""
        return self.x0 - tol <= o.x0 and self.y0 - tol <= o.y0 and o.x1 <= self.x1 + tol and o.y1 <= self.y1 + tol

    def union(self, o: "Rect") -> "Rect":
        return Rect(min(self.x0, o.x0), min(self.y0, o.y0), max(self.x1, o.x1), max(self.y1, o.y1))

    def distance(self, o: "Rect") -> float:
        dx = max(0.0, o.x0 - self.x1, self.x0 - o.x1)
        dy = max(0.0, o.y0 - self.y1, self.y0 - o.y1)
        return max(dx, dy)

    def as_list(self) -> list[float]:
        return [round(v, 2) for v in (self.x0, self.y0, self.x1, self.y1)]


def overlap(a: Rect, b: Rect) -> float:
    return max(0.0, min(a.x1, b.x1) - max(a.x0, b.x0)) * max(0.0, min(a.y1, b.y1) - max(a.y0, b.y0))


PageLink = tuple[Rect, str]
"""A link's rectangle on the page and where it goes: a URL, or '#page=N' (`LinesMixin.page_links`)."""

LINK_SHARE = 0.5  # of a picture's area a link covers, and of the link's area the picture does


def picture_link(rect: Rect, links: Sequence[PageLink]) -> str | None:
    """Where a picture links to: the link it and only it fills, each covering at least half of the
    other (`\\href{..}{\\includegraphics..}`, `\\hyperlink{x}{\\beamerbutton{..}}`: hyperref's
    rectangle is the picture's box, 30 x 12 pt over a 30 x 10 pt hole picture), or the link that
    holds it and is as wide: hyperref's rectangle is its line's height and depth, and beside a
    taller object on the line (a 2 cm `\\href{..}{\\includegraphics..}` before
    `\\hyperlink{x}{\\beamergotobutton{Jump}}`) the goto button's 29.6 x 10 pt pill lay in a 29.6 x
    58.7 pt link, a sixth of it: a figure with no link. A picture holding several links (four
    stacked buttons, each a quarter of it) or lying inside a long linked line takes none of them."""
    area = rect.w * rect.h
    for lr, uri in links:
        shared = overlap(rect, lr)
        if area > 0 and shared >= LINK_SHARE * area and shared >= LINK_SHARE * lr.w * lr.h:
            return uri
        across = min(rect.x1, lr.x1) - max(rect.x0, lr.x0)
        if area > 0 and lr.contains_rect(rect, tol=1.0) and across >= LINK_SHARE * lr.w:
            return uri  # (the link of its line's height)
    return None


def link_pieces(cluster: Rect, rects: Sequence[Rect], links: Sequence[PageLink]) -> list[Rect]:
    """A cluster of graphics and words cut at its links: one piece per link when it holds several
    and every graphic and word it holds lies in one of them (four `\\hyperlink{x}{\\beamerbutton..}`
    stacked 4 pt apart cluster as one 49 x 51 pt picture, which no link fills), else the cluster."""
    members = [r for r in rects if cluster.contains_rect(r, tol=0.01)]
    held: dict[int, list[Rect]] = {}
    for r in members:
        at = next((i for i, (lr, _) in enumerate(links) if lr.contains_rect(r, tol=1.0)), None)
        if at is None:
            return [cluster]
        held.setdefault(at, []).append(r)
    return [union_all(g) for g in held.values()] if len(held) >= 2 else [cluster]


def common_link(spans: Iterable["Span"]) -> str | None:
    """The link every one of `spans` carries, or None (some carry none, or another): an inline
    formula or button inside one `\\hyperlink` is a hole whose run and picture go where its glyphs
    do."""
    found = {s.link for s in spans}
    return next(iter(found)) if len(found) == 1 else None


def union_all(rects: Iterable[Rect]) -> Rect:
    items = list(rects)
    out = items[0]
    for r in items[1:]:
        out = out.union(r)
    return out


def cluster_rects(rects: list[Rect], gap: float) -> list[Rect]:
    """Merge rectangles that come within `gap` of each other, transitively."""
    return cluster_apart(rects, gap, [False] * len(rects), gap)


def cluster_apart(rects: list[Rect], gap: float, apart: Sequence[bool], touch: float) -> list[Rect]:
    """`cluster_rects`, where two rectangles both marked `apart` meet only within `touch` of
    each other (they may still join through a third between them)."""
    parent = list(range(len(rects)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in _pairs_within(rects, gap, parent, find):
        if apart[i] and apart[j] and not rects[i].expand(touch).intersects(rects[j]):
            continue
        parent[find(i)] = find(j)
    groups: dict[int, list[Rect]] = {}
    for i, r in enumerate(rects):
        groups.setdefault(find(i), []).append(r)
    return [union_all(g) for g in groups.values()]


SWEEP_SLACK = 1e-3  # pt past a right edge that a left edge is still compared at (float rounding)


def _pairs_within(rects: list[Rect], gap: float, parent: list[int], find: Callable[[int], int]) -> Iterator[tuple[int, int]]:
    """The pairs (i < j) of rectangles where the i-th grown by `gap` meets the j-th, as
    cluster_rects asks it. Met in order of their left edges: a rectangle starting further right
    than another's right edge plus the gap meets neither it nor any after it (a plot of thousands
    of marks took 10 s a page pair by pair). Each pair that can meet is asked exactly as before,
    so the groups are the same; boxes off the number line are asked pair by pair. Nor is a pair
    asked whose two are already of one group by `parent` (the caller's union-find, its `find`,
    which joins each pair given before asking for the next): 10,000 overlapping scatter marks
    asked 4.9 M pairs, 0.76 s, nearly all of one group long before; 0.17 s so. (The second's
    group is found inline, its parent first: a call per pair cost more than the overlap test.)"""
    grown = [r.expand(gap) for r in rects]
    if not all(math.isfinite(v) for r in rects for v in (r.x0, r.x1)):
        yield from ((i, j) for i in range(len(rects)) for j in range(i + 1, len(rects)) if grown[i].intersects(rects[j]))
        return
    order = sorted(range(len(rects)), key=lambda k: rects[k].x0)
    for a, i in enumerate(order):
        reach = grown[i].x1 + SWEEP_SLACK
        root = find(i)
        for b in range(a + 1, len(order)):
            j = order[b]
            if rects[j].x0 > reach:
                break
            if parent[j] == root:
                continue
            k = j
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            if k == root:
                continue
            lo, hi = (i, j) if i < j else (j, i)
            if grown[lo].intersects(rects[hi]):
                yield lo, hi
                root = find(i)  # (the caller may have joined them)


def overlapping_rows(rects: Sequence[Rect]) -> list[list[int]]:
    """For each rectangle, the others its box overlaps top to bottom (min(y1) > max(y0), as
    `build_lines` asks two words on one row), in increasing index. Met in order of their top
    edges: a rectangle starting at or below another's bottom edge overlaps neither it nor any
    after it (a page of 2202 words asked 2.4 M pairs, 1.8 s, of which a few thousand stand on
    one row). Each pair that can overlap is asked exactly as before. With a box off the number
    line every other is each one's (a NaN edge answers the test one way round and not the other,
    so the pairs are left to be asked as before)."""
    if not all(math.isfinite(v) for r in rects for v in (r.y0, r.y1)):
        return [[j for j in range(len(rects)) if j != i] for i in range(len(rects))]
    near: list[list[int]] = [[] for _ in rects]
    order = sorted(range(len(rects)), key=lambda k: rects[k].y0)
    for a, i in enumerate(order):
        bottom = rects[i].y1
        for b in range(a + 1, len(order)):
            j = order[b]
            top = rects[j].y0  # (the larger top of the two: max(y0))
            if top >= bottom:
                break
            if rects[j].y1 > top:
                near[i].append(j)
                near[j].append(i)
    for others in near:
        others.sort()
    return near


@dataclass(eq=False, kw_only=True)
class Span:
    id: str
    text: str
    font: str
    size: float
    color: str
    rect: Rect
    baseline: float
    horizontal: bool
    info: FontInfo
    link: str | None
    underline: bool
    strike: bool          # \sout
    highlight: str | None  # background colour (\colorbox)
    drawn: bool           # a character the PDF draws as a rule, not a glyph (underscores)
    decor_to: float | None  # where its underline, strike or highlight ends, when before its end
    pad_left: bool         # the first / last word of a padded \colorbox highlight
    pad_right: bool
    visual: str | None     # the text as the page shows it, left to right (bidi: RTL lines)
    reading: "Reading | None"  # on a right-to-left line (read_lines)
    # (pitch, x of its first column's left edge) of a line set on a column grid in a proportional
    # face (raw `columns`, `extract.column_grid`): code, its family read as "mono" (`spans`)
    grid: tuple[float, float] | None
    # an OpenType math font's size variant: a display ∑, a \left( (raw `variant`,
    # `extract.big_variant`), set by `PageClassifier.spans`; see `big_glyph`
    variant: bool


def big_glyph(s: Span) -> bool:
    """`s` is a big operator or delimiter: a glyph of a math extension font (`extension_font`, which
    hangs from its origin) or an OpenType math font's size variant (`Span.variant`, which stands
    on the baseline, its ink centred on the math axis). What makes a line display math and what
    a limit sits under or over; the hanging joins take the extension fonts' alone."""
    return s.variant or extension_font(s.font)


def new_span(*, id: str, text: str, font: str, size: float, color: str, rect: Rect, baseline: float,
             horizontal: bool, info: FontInfo, link: str | None, drawn: bool, visual: str | None) -> Span:
    """A span as the page gives it, before the graphics around it are read: no underline, strike or
    highlight yet (`text_decorations`: `underline`, `strike`, `highlight`, `decor_to`, `pad_left`,
    `pad_right`), not yet read in its line's order (`read_lines`: `reading`), on no column grid
    and no size variant (`PageClassifier.spans` sets `grid` and `variant` from the raw span)."""
    return Span(id=id, text=text, font=font, size=size, color=color, rect=rect, baseline=baseline,
                horizontal=horizontal, info=info, link=link, underline=False, strike=False, highlight=None,
                drawn=drawn, decor_to=None, pad_left=False, pad_right=False, visual=visual, reading=None, grid=None,
                variant=False)


# The text of the span an inline \includegraphics stands in for on its line (`join_inline_pictures`;
# no word, and no character a run may hold, `ir.INLINE_PICTURE`). A text box makes it a hole, a
# table cell a hole under the image (`classify_tables.icon_cell`); a diagram's label has no hole,
# and its diagram stays a picture (`diagram_from`).
INLINE_PICTURE = ir.INLINE_PICTURE


def stand_in(s: Span) -> bool:
    """`s` is an inline picture's stand-in (`INLINE_PICTURE`), not a word."""
    return s.drawn and s.text == INLINE_PICTURE


def column_x0(span: Span) -> float:
    """Where a code span's first column starts: its grid's when it has one, else its own left edge
    (a monospaced face's glyphs fill their columns)."""
    return span.grid[1] if span.grid is not None else span.rect.x0


Reading = tuple[int, int, int, float]
"""Where a span stands in its line's reading order (`PageClassifier.read_lines`): the line's
index, the span's rank in it, the line's base direction (`bidi.RIGHT`...), and the width of the
space before it that reading order moved."""

Fraction = tuple[Rect, list[Span], list[Span]]
"""A small inline fraction Slides text carries: its bar, its numerator's and denominator's spans."""


class IconBullet(TypedDict):
    """A list item's mark drawn in a symbol font or as a small graphic (`assign_reasons`): no
    bullet of deck.json's, but a picture grouped with the item (`PageClassifier.classify`)."""
    kind: Literal["icon"]
    text: str
    bbox: list[float]
    spans: list[str]


LineBullet = Union[ir.GlyphBullet, ir.NumberBullet, ir.ImageBullet, ir.ShapeBullet, IconBullet]
"""What a line's bullet is while classifying: one of deck.json's, or an icon."""


def ir_bullet(b: LineBullet | None) -> ir.Bullet | None:
    """The bullet deck.json writes for a line's: an icon is no bullet (its picture stands in)."""
    if b is None or b["kind"] == "icon":
        return None
    return b


@dataclass(frozen=True, kw_only=True)
class _MainMemo:
    """What `Line.main` last answered and what it read: the line's spans in their order (compared
    one by one by identity: a Span has no `__eq__`) and each one's size, baseline, text and font."""
    spans: list[Span]
    keys: list[tuple[float, float, str, str]]
    main: Span


@dataclass(eq=False, kw_only=True)
class Line:
    spans: list[Span]
    bullet: LineBullet | None
    bullet_spans: list[Span]
    reason: str | None
    inline_math: bool
    fractions: list[Fraction]
    tab: Span | None  # content after a line label ("4:") starts here, reached by a tab
    holes: list[list[Span]]  # complex inline formulas: pictures over gaps in the text
    hole_pads: list[Rect]  # graphics drawn around words of a hole (a circle, a badge)
    limits: list["Line"]  # lines of the limits of a big operator in a hole (∑ with n=1 and ∞)
    code_number: bool  # a listing's line number (split_line_numbers): a paragraph of its own
    def hole_rect(self, hole: list[Span]) -> "Rect":
        """A hole's extent: its glyphs and the graphics drawn around them."""
        rect = union_all(s.rect for s in hole)
        return union_all([rect] + [g for g in self.hole_pads if g.intersects(rect.expand(0.5))])

    def add_holes(self, groups: list[list[Span]]) -> None:
        """Merge new holes with the line's: overlapping holes become one, and a word lying over
        or under a hole (a wavy underline's glyphs below it) or kerned into it (the "TEX" of the
        LaTeX logo) joins it."""
        holes = [list(h) for h in self.holes + groups]

        def off_baseline(s: Span) -> bool:
            return abs(s.baseline - self.baseline) > 0.1 * self.size
        for h in holes:
            grown = True
            while grown:
                r = self.hole_rect(h)

                def overlap_x(s: Span) -> float:
                    return min(s.rect.x1, r.x1) - max(s.rect.x0, r.x0)
                # (a letter raised or lowered into its neighbour, not an italic overhang)
                more = [s for s in self.content if s not in h and s.text.strip() and s.rect.w > 0
                        and (overlap_x(s) >= 0.5 * s.rect.w or
                             (overlap_x(s) >= min(1.0, 0.5 * s.rect.w) and (off_baseline(s) or any(map(off_baseline, h)))))]
                h += more
                grown = bool(more)
        def side_by_side(a: list[Span], b: list[Span]) -> bool:
            """Two holes with no word between them (\\uwave{all benchmarks}: a picture per word,
            kerned together): Slides' text has one gap there, as wide as both, and each picture
            was measured into the same gap, one over the other. They are one hole."""
            ra, rb = sorted((self.hole_rect(a), self.hole_rect(b)), key=lambda r: r.x0)
            if rb.x0 - ra.x1 > 0.5 * self.size:
                return False
            return not any(s not in a and s not in b and s.text.strip() and ra.x1 - 0.5 < s.rect.cx < rb.x0 + 0.5
                           for s in self.content)

        merged = True
        while merged:
            merged = False
            for i, a in enumerate(holes):
                for b in holes[i + 1:]:
                    if set(map(id, a)) & set(map(id, b)) or self.hole_rect(a).intersects(self.hole_rect(b)) \
                            or side_by_side(a, b):
                        a += [s for s in b if s not in a]
                        holes.remove(b)
                        merged = True
                        break
                if merged:
                    break
        self.holes = [sorted(h, key=lambda s: s.rect.x0) for h in holes]

    def __post_init__(self) -> None:
        self._main_memo: _MainMemo | None = None
        self.spans.sort(key=lambda s: s.rect.x0)
        # An accent reaching left of its letter follows the letter (it becomes a combining mark).
        for i in range(len(self.spans) - 1):
            a, b = self.spans[i], self.spans[i + 1]
            if a.text.strip() in ACCENTS and b.text.strip() not in ACCENTS and \
                    min(a.rect.x1, b.rect.x1) - max(a.rect.x0, b.rect.x0) > 0.5 * a.rect.w:
                self.spans[i], self.spans[i + 1] = b, a

    @property
    def rect(self) -> Rect:
        return union_all(s.rect for s in self.spans)

    @property
    def main(self) -> Span:
        """The span the line's size and baseline are read from (`_find_main`). Asked by every
        `size` and `baseline` (393,000 times on a 107-slide deck), it is worked out again only when
        what it reads changed: the line's spans (passes add, remove and reorder them) or one of
        their sizes, baselines, texts or fonts."""
        keys = [(s.size, s.baseline, s.text, s.font) for s in self.spans]
        memo = self._main_memo
        if memo is not None and memo.spans == self.spans and memo.keys == keys:
            return memo.main
        main = self._find_main()
        self._main_memo = _MainMemo(spans=list(self.spans), keys=keys, main=main)
        return main

    def _find_main(self) -> Span:
        top = max(s.size for s in self.spans)
        big = [s for s in self.spans if s.size >= 0.9 * top]
        # (not a big-operator or brace glyph: it sits off the baseline)
        main = max(big, key=lambda s: (not extension_font(s.font), len(s.text.strip())))
        # A span's baseline is its first glyph's: a listing's lowered '*' or raised '_' opening
        # the longest span ("*)NULL);", "_exit(127);") put the whole line 2 pt off, and
        # Slides set two code lines almost touching (r2_code_v3 s2). The line's baseline is the
        # one most of its letters stand on.
        def letters(ss: list[Span]) -> int:
            return sum(len(s.text.strip()) for s in ss)

        def on(b: float) -> list[Span]:
            return [s for s in big if abs(s.baseline - b) <= 0.05 * top]
        if 2 * letters(on(main.baseline)) >= letters(big):
            return main
        return max(big, key=lambda s: (not extension_font(s.font), letters(on(s.baseline)), len(s.text.strip())))

    @property
    def baseline(self) -> float:
        return self.main.baseline

    @property
    def size(self) -> float:
        return self.main.size

    @property
    def content(self) -> list[Span]:
        return [s for s in self.spans if s not in self.bullet_spans]

    @property
    def x0(self) -> float:
        return min(s.rect.x0 for s in self.content)

    @property
    def x1(self) -> float:
        return max(s.rect.x1 for s in self.content)

    @property
    def text(self) -> str:
        return " ".join(s.text.strip() for s in bidi.logical_spans(self.spans))


def new_line(spans: list[Span]) -> Line:
    """A line of `spans` before anything is found about it: the passes that follow give it its
    bullet, reason, inline math, fractions, tab, holes and limits, and mark a listing's number."""
    return Line(spans=spans, bullet=None, bullet_spans=[], reason=None, inline_math=False, fractions=[], tab=None,
                holes=[], hole_pads=[], limits=[], code_number=False)


def reads_rtl(line: Line) -> bool:
    """The line was read right to left (`PageClassifier.read_lines`: its base direction), so it
    starts at its right end - where a Hebrew item's bullet hangs."""
    bases = {s.reading[2] for s in line.spans if s.reading}
    return bases == {bidi.RIGHT}


@dataclass(eq=False, kw_only=True)
class Paragraph:
    lines: list[Line]
    align: ir.Align
    reason: str | None
    role: ir.TextRole
    level: int
    indent: float  # a first line set in by \parindent: how far right of the others it starts (left: a hanging indent)
    justified: bool

    @property
    def first(self) -> Line:
        return self.lines[0]

    @property
    def last(self) -> Line:
        return self.lines[-1]

    @property
    def size(self) -> float:
        return self.first.size

    @property
    def bullet(self) -> LineBullet | None:
        return self.first.bullet

    @property
    def direction(self) -> Literal["rtl"] | None:
        """`rtl` where the paragraph reads right to left, else None - Unicode's P2 over the
        words as they are now read (`bidi`). Slides has to be told: in a paragraph it takes
        for left-to-right, a Hebrew sentence's full stop lands at the wrong end, a bullet
        hangs on the wrong side and the cursor walks the wrong way."""
        bases = {s.reading[2] for s in self.lines[0].spans if s.reading} if self.lines else set()
        if len(bases) == 1:  # the way its first line was read (PageClassifier.read_lines)
            return "rtl" if bases.pop() == bidi.RIGHT else None
        return "rtl" if bidi.reads_rtl(" ".join(l.text for l in self.lines)) else None

    @property
    def x0(self) -> float:
        return self.first.x0

    @property
    def rect(self) -> Rect:
        return union_all(l.rect for l in self.lines)

    @property
    def spans(self) -> list[Span]:
        return [s for l in self.lines for s in l.spans]


def new_paragraph(lines: list[Line], *, align: ir.Align, reason: str | None) -> Paragraph:
    """A paragraph of `lines` before its place and measures are found: a body paragraph at list
    level 0, no `\\parindent` first line, not justified (the passes that follow decide `role`,
    `level`, `indent` and `justified`)."""
    return Paragraph(lines=lines, align=align, reason=reason, role="body", level=0, indent=0.0, justified=False)


# Accents TeX sets as glyphs of their own over a letter (\bar{X}, and every accent in the OT1
# encoding, pdflatex's default: Schr¨odinger): combining marks in Slides.
ACCENTS = {"¯": "̄", "ˆ": "̂", "˜": "̃", "˙": "̇", "¨": "̈", "´": "́",
           "`": "̀", "ˇ": "̌", "˘": "̆", "˚": "̊", "˝": "̋", "¸": "̧", "˛": "̨"}


def polygon_shape(points: Sequence[Sequence[float]], r: "Rect") -> Literal["DIAMOND", "TRIANGLE"] | None:
    """Slides shape for a closed polygon path: a diamond touching the middle of each side of its
    bounding box, or a triangle with its apex centred on the top or bottom side."""
    tol = 0.08 * max(r.w, r.h)
    def near(p: Sequence[float], x: float, y: float) -> bool:
        return abs(p[0] - x) <= tol and abs(p[1] - y) <= tol
    corners = {(round(p[0], 1), round(p[1], 1)) for p in points}
    mids = [(r.cx, r.y0), (r.x1, r.cy), (r.cx, r.y1), (r.x0, r.cy)]
    if len(corners) == 4 and all(any(near(p, *m) for p in corners) for m in mids):
        return "DIAMOND"
    if len(corners) == 3:
        if any(near(p, r.cx, r.y0) for p in corners) and any(near(p, r.x0, r.y1) for p in corners) \
                and any(near(p, r.x1, r.y1) for p in corners):
            return "TRIANGLE"
    return None


MITER_LIMIT = 10.0  # PDF's default, and TikZ's


def miter_reach(points: Sequence[Sequence[float]], direction: tuple[float, float], width: float) -> float:
    """How far an arrow head's outline, stroked `width` wide with mitred joins, reaches past the
    point of its path furthest along `direction`: half the width over the sine of half the angle
    at that point (a bevel's half width beyond the miter limit)."""
    if width <= 0 or len(points) < 3:
        return 0.0
    ux, uy = direction
    def along(p: Sequence[float]) -> float:
        return p[0] * ux + p[1] * uy
    corners = [tuple(p) for k, p in enumerate(points) if k == 0 or math.dist(p, points[k - 1]) > 1e-6]
    if len(corners) > 2 and math.dist(corners[0], corners[-1]) <= 1e-6:
        corners.pop()
    if len(corners) < 3:
        return 0.0
    k = max(range(len(corners)), key=lambda i: along(corners[i]))
    apex, a, b = corners[k], corners[k - 1], corners[(k + 1) % len(corners)]
    va, vb = (a[0] - apex[0], a[1] - apex[1]), (b[0] - apex[0], b[1] - apex[1])
    na, nb = math.hypot(*va), math.hypot(*vb)
    if na < 1e-6 or nb < 1e-6:
        return 0.0
    cos = max(-1.0, min(1.0, (va[0] * vb[0] + va[1] * vb[1]) / (na * nb)))
    half = math.acos(cos) / 2
    if half < 1e-3 or 1 / math.sin(half) > MITER_LIMIT:
        return width / 2
    return width / 2 / math.sin(half)


def upright_ellipse(path: list[PathItem], r: Rect) -> bool:
    """Four curves closing an ellipse whose axes are the box's: they join end to start, and
    meet the box at the middle of each side. A sine wave is four curves too (TikZ's sin cos
    sin cos), and a rotated or sheared ellipse touches its box elsewhere: as an ELLIPSE of the
    box they came out a closed upright ring."""
    if [op for op, _ in path] != ["c"] * 4:
        return False
    tol = 0.05 * max(r.w, r.h) + 0.1
    ends = [pts[-1] for _, pts in path]
    if any(math.dist(pts[0], prev) > tol for (_, pts), prev in zip(path, ends[-1:] + ends[:-1])):
        return False  # open (a wave), or pieces of different outlines
    mids = [(r.cx, r.y0), (r.x1, r.cy), (r.cx, r.y1), (r.x0, r.cy)]
    return all(any(math.dist(e, m) <= tol for e in ends) for m in mids)


def box_outline(d: RawDrawing, r: Rect) -> bool:
    """A path that outlines its own bounding box: one rectangle, or one outline of axis-aligned
    edges with rounded corners (a beamer block), or such an outline with closed outlines of
    their own boxes nested inside it (`ring_holes`). A panel is rebuilt as a shape of its box,
    so a funnel's trapezium, a band between two curves or a bar series (one path, a rectangle
    per bar side by side) would turn into one big rectangle."""
    path = d.get("path")
    if not path:
        return False
    if [op for op, _ in path] == ["re"]:
        return True
    ops = {op for op, _ in path}
    if not ops <= {"l", "c"} or "l" not in ops:
        return False
    tol = max(0.1, 0.01 * max(r.w, r.h))
    outlines = _outlines(path, tol)
    if len(outlines) > 1 and not _box_of(outlines[0]).contains_rect(r, tol=tol):
        return False  # (the first bar of a series, its mates beside it)
    return _outlines_box(outlines[0], r) and ring_holes(outlines[1:], r)


def _outlines(path: Sequence[PathItem], tol: float) -> list[list[PathItem]]:
    """`path`'s pieces: each a run of segments starting within `tol` of where the last ended."""
    out: list[list[PathItem]] = []
    end: list[float] | None = None
    for item in path:
        if end is None or math.dist(item[1][0], end) > tol:
            out.append([])
        out[-1].append(item)
        end = item[1][-1]
    return out


def _box_of(outline: Sequence[PathItem]) -> Rect:
    pts = [p for _, ps in outline for p in ps]
    return Rect(min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts))


def _outlines_box(outline: Sequence[PathItem], r: Rect) -> bool:
    """Every point of `outline` on the border of `r` and every line of it level or upright."""
    tol = max(0.1, 0.01 * max(r.w, r.h))
    def on_border(x: float, y: float) -> bool:
        return min(abs(x - r.x0), abs(x - r.x1)) <= tol or min(abs(y - r.y0), abs(y - r.y1)) <= tol
    for op, pts in outline:
        if not all(on_border(x, y) for x, y in pts):
            return False
        if op == "l" and abs(pts[0][0] - pts[-1][0]) > tol and abs(pts[0][1] - pts[-1][1]) > tol:
            return False  # a slanted edge
    return True


def ring_holes(outlines: Sequence[Sequence[PathItem]], r: Rect) -> bool:
    """The outlines after a box's own one (`box_outline`'s `r`) are holes of a ring around it:
    each closed, outlining its own box, that box inside `r`, and no two overlapping. tcolorbox's
    `enhanced jigsaw` skin fills its frame as one even-odd path, the outer rounded box and then a
    hole per inner part - Quarto's callouts: the body (30.5..334.1 x 135.6..162.3 pt) and the title
    area above it (113.4..135.6), in a 306 x 50 pt frame whose left rule is 2.13 pt. Read as one
    outline, the title hole's start 25.7 pt from the body hole's end (more than the 3.06 pt of a
    1% tolerance) refused it, the frame was a graphic over the callout's words and the callout one
    picture; one hole passed only while it lay within 1% of the box's border (the left rule under
    213 pt wide failed). Its panel is the frame's box, as the frame's solid box under its
    `enhanced` interior is; render (`keep_visible_shapes`) finds its colour nowhere in its holes
    (the interior's fills, or the page under opacityback=0) and leaves it in the background
    around them. A bar series drawn as one path is outlines side by side, none inside the first's
    box."""
    holes: list[Rect] = []
    for outline in outlines:
        box = _box_of(outline)
        tol = max(0.1, 0.01 * max(box.w, box.h))
        if math.dist(outline[0][1][0], outline[-1][1][-1]) > tol or box.w <= tol or box.h <= tol \
                or not r.contains_rect(box, tol=0) or not _outlines_box(outline, box) \
                or any(overlap(box, h) > 0.01 * min(box.w * box.h, h.w * h.h) for h in holes):
            return False
        holes.append(box)
    return True


INNER_RULE_CLEAR = 1.0  # pt: a rule further than this from a panel's edges across its run lies inside it


def inner_rule(d: RawDrawing, panel: Rect, words: Sequence[Rect]) -> bool:
    """A stroked straight rule (one level or upright line) drawn inside `panel`, crossing none
    of `words`: along its run within the panel, across it more than `INNER_RULE_CLEAR` clear of
    the panel's edges. A beamer block's footnote rule (136 pt at 18.9 pt into a 36 pt body) and
    tcolorbox's \\tcblower line (end to end across the body, 40 pt down) are; a matrix's dividers,
    on its quadrants' shared edges, are not."""
    r = Rect.of(d["bbox"])
    if d["type"] != "s" or d["items"] != "l" or min(r.w, r.h) > 0.1:
        return False
    half = (d["width"] or 0.4) / 2
    if r.w >= r.h:
        inside = panel.x0 - 0.5 <= r.x0 and r.x1 <= panel.x1 + 0.5 \
            and panel.y0 + INNER_RULE_CLEAR < r.cy - half and r.cy + half < panel.y1 - INNER_RULE_CLEAR
    else:
        inside = panel.y0 - 0.5 <= r.y0 and r.y1 <= panel.y1 + 0.5 \
            and panel.x0 + INNER_RULE_CLEAR < r.cx - half and r.cx + half < panel.x1 - INNER_RULE_CLEAR
    band = r.expand(half)
    return inside and not any(band.intersects(w) for w in words)


OUTLINE_MIN = 0.3  # pt: a stroke this wide around a filled bullet shows as an outline


SMALL_IMAGE_PT = 12
SMALL_IMAGE_EM = 1.1  # of the body: an image no longer either way is a letter's size (`small_image`)


def small_image(r: Rect, body: float) -> bool:
    """An image of a bullet's, an icon's or a shadow piece's size: under `SMALL_IMAGE_PT` across
    (a ball, a block shadow's strip), or under `SMALL_IMAGE_EM` of the body either way, a ball of
    a deck set large. The 12 pt was measured at beamer's 10.95 pt body (1.1 em, balls 6-10 pt); a
    deck scaled up (beamerposter's size=custom,width=33.867,height=19.05,scale=1.5, the
    PowerPoint-size trick: body 37.2 pt) draws its balls 17 x 18 pt, and each was a picture
    beside its item, the list's bullets lost. (A strip long one way stays a picture.)"""
    return min(r.w, r.h) < SMALL_IMAGE_PT or max(r.w, r.h) < SMALL_IMAGE_EM * body


RULE_PT = 1.5   # a filled box this thin, or thinner (`rule_limit`), is a table's rule
RULE_EM = 0.15  # of the body: the same for a deck set large


def rule_limit(body: float) -> float:
    """The thickest filled box that is a table's rule (booktabs' \\toprule is one, 0.08 em
    thick): `RULE_PT`, or `RULE_EM` of the body where that is more. A [20pt] deck's \\toprule
    is 1.55 pt and an 11 pt deck's \\toprule[1.6pt] 1.59 pt: over 1.5 pt the first table was a
    picture, the second's rules were left in its background. Theme strips stay over it (2.65 to
    2.99 pt at a 10.9 pt body, 0.24-0.27 em: Frankfurt's, Szeged's)."""
    return max(RULE_PT, RULE_EM * body)


PICTURE_MIN_PT = 25  # a cluster of graphics this long (either way) or longer is a figure (`figures`)
PHOTO_TOUCH = 0.5  # pt: pictures each a figure's size join only this near (`cluster_apart`), tiles of one

HOLE_PAD = 1.0  # pt of page around an inline formula picture (antialiasing, italic overhang)


FAINT_CONTRAST = 2.0  # WCAG ratio to its ground: a watermark set larger than the body is fainter (black!12 1.32,
# gray!20 1.52, red!20 1.62; emit's own MIN_CONTRAST for readable text is the same 2.0)


def faint(page: RawPage, span: RawSpan) -> bool:
    """The span is set too faint to read on its own against the page's ground under its middle
    (under `FAINT_CONTRAST`, its colour mixed in by its alpha): a watermark's light grey, meant to
    be read through. The ground is the last opaque fill under it, white where none is; on a
    picture nothing says (no span is faint there)."""
    x, y = 0.5 * (span["bbox"][0] + span["bbox"][2]), 0.5 * (span["bbox"][1] + span["bbox"][3])

    def under(box: list[float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]
    if any(under(im["bbox"]) for im in page["images"]):
        return False
    fills = [d["fill"] for d in page["drawings"] if d["fill"] is not None and d["type"] != "s"
             and d["fill_opacity"] >= 1 and not d["soft_mask"] and under(d["bbox"])]
    return faint_on(span["color"], span["alpha"] / 255, fills[-1] if fills else "#ffffff")


def faint_on(color: str, alpha: float, ground: str) -> bool:
    """`color` painted at `alpha` over `ground` is under `FAINT_CONTRAST` against it."""
    under = channels(ground)
    ink = tuple(alpha * c + (1 - alpha) * g for c, g in zip(channels(color), under))
    light, dark = sorted((luminance(ink), luminance(under)), reverse=True)
    return (light + 0.05) / (dark + 0.05) < FAINT_CONTRAST


def faint_paints(page: RawPage, index: int) -> tuple[bool, bool]:
    """Whether the page's `index`-th drawing's fill and its stroke paint too faint to see on
    their own against its ground (`faint_on`; the ground is the last opaque fill drawn before it
    under its middle, white where none is, and on a picture nothing says); what it does not
    paint is faint. trigon's cyber background network, #2e343a lines and dots on #232931
    (1.16); concrete's chalk panel, #808080 at 0.4 on #364d36 (1.42), in a white outline at 0.4
    (2.9). A soft mask or a blend says nothing of what shows."""
    d = page["drawings"][index]
    if d["soft_mask"]:
        return False, False
    # (its middle on the page: a line of the network running off it has its middle past the edge,
    # off the page's ground)
    width, height = page["size"]
    x = min(max(0.5 * (d["bbox"][0] + d["bbox"][2]), 0.0), width)
    y = min(max(0.5 * (d["bbox"][1] + d["bbox"][3]), 0.0), height)

    def under(box: list[float]) -> bool:
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]
    if any(under(im["bbox"]) for im in page["images"]):
        return False, False
    ground = next((o["fill"] for o in reversed(page["drawings"][:index]) if o["fill"] is not None and o["type"] != "s"
                   and o["fill_opacity"] >= 1 and not o["soft_mask"] and under(o["bbox"])), "#ffffff")
    fill = d["fill"] is None or d["type"] == "s" or faint_on(d["fill"], d["fill_opacity"], ground)
    stroke = d["stroke"] is None or d["type"] == "f" or faint_on(d["stroke"], d["stroke_opacity"], ground)
    return fill, stroke


def channels(color: str) -> tuple[float, float, float]:
    """A '#rrggbb' colour's red, green and blue, 0 to 1."""
    return int(color[1:3], 16) / 255, int(color[3:5], 16) / 255, int(color[5:7], 16) / 255


def luminance(rgb: tuple[float, ...]) -> float:
    """WCAG relative luminance of red, green and blue, 0 to 1."""
    r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
