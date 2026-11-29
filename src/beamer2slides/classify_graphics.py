"""PageClassifier's graphics: theme decoration, panels and their frames, underlines,
strike-throughs and highlights, and the beamer blocks that become shapes.
"""

import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from .classify_model import (
    PHOTO_TOUCH, PICTURE_MIN_PT, Line, Rect, Span, box_outline, cluster_apart, extension_font, faint, faint_paints,
    inner_rule, new_span, overlap, rule_limit, small_image, union_all,
)
from .classify_shapes import HEAD_ORDER, head_shape
from .classify_state import BareFrame, Frame, Panel, PathKey, Rule
from .classify_tables import DASH_MAX_PT, DASH_TOLERANCE, TablesMixin, framed_listing
from .extract import path_paints
from .fonts import font_info
from .ir import Element, ShapeElement, ShapeKind
from .raw_types import RawColor, RawDrawing, RawPage, RawSpan

FRAME_RULE_PT = 1.5  # a filled box this thin is a rule (\fcolorbox's \fboxrule, a tcolorbox's frame)
FRAME_REACH = 1.5    # how far a frame's rule may lie from the edge of the box it frames
DECOR_SHORT = 0.12 # em a decoration ends before its span's end for its trailing punctuation to be left out
PAGE_FRAME_INSET = 0.075  # of the page's width and height: how far in from each edge a border framing the page lies
KERN_EM = 0.1  # em a gap between two spans is a kern of one word at most (the .06 em before OT1's "_"), never a space
UNDERSCORE_SINKS_EM = 0.05  # em an underscore's rule may lie under the baseline (it stands on it; ulem's underlines lie 0.14 em or more under it)
UNDER_RULE_EM = 1.05  # em below a short rule a baseline set under it lies within (`underscores`); the next line lies further
BOND_GAP_EM = 0.28  # em (of the body) a bond may end short of its atom: chemfig's bond offset is 2 pt, a word space 0.33 em
BOND_CLEAR_EM = 0.4  # em above and below a bond no word stands over it (a fraction's parts, \overline's words, a struck word; the line above is 0.68 em off)
BOND_RAISED_EM = 0.15  # em over its atom's baseline a bond lies at least (an underscore's rule stands on it)
ELEMENTS = frozenset((
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr "
    "Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt "
    "Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr "
    # the groups organic formulas abbreviate, and placeholders: residues, halides, nucleophiles, ligands
    "Me Et Pr Bu Ph Bn Bz Ac Ts Ms Tf Tr Boc Cbz Fmoc Piv Tbs Tms Nu Ar Het Lg R X Y Z L M E").split())
"""What a structural formula's atom is written in: element symbols and the groups chemists
abbreviate (Ph, Me, Et, Ts, Nu, R, X...)."""
ATOM_RE = re.compile(r"\d*(?:[inst]?[A-Z][a-z]{0,3}[\u2032\u2033\u2034']*\d*[\u2032\u2033\u2034']*)+[+\-\u2212\u2295\u2296]*")
"""An atom's words: a mass number (13C), then symbols each with its primes and count (R', R″, CH2;
iPr, tBu), then a charge."""
ATOM_SYMBOL_RE = re.compile(r"[A-Z][a-z]{0,3}")

Axis = Literal["h", "v"]
Piece = tuple[float, float, float]
"""A rule's piece along a box's edge: where it starts and ends along the edge, and where it lies across."""


@dataclass(frozen=True, kw_only=True)
class _Framing:
    """One colour's rules along a box's edges, as `frame_of` gathers them (its lists grow)."""
    edges: dict[str, list[Piece]]
    """'t', 'b', 'l', 'r' -> the pieces along that edge."""
    widths: list[float]
    ids: list[str]
    edge_of: list[str]
    """Each rule's edge, in the order of `ids`."""
    rects: list[Rect]


def page_frame(page: RawPage) -> set[str]:
    """The strokes of a border framing the whole page a little in from its edges, as a theme draws
    one in its background canvas (a parchment's double rule): an outline of its own box reaching
    to within `PAGE_FRAME_INSET` of every edge, or straight lines along all four edges, each
    running nearly the page's length there. They are background, as the page's own fill is: as
    a graphic an inset rectangle made one figure region of the whole page, every line in it a
    label of a figure too big to crop, and the slide one picture; drawn as lines, the top and
    bottom ones framed rows of text and were a table's rules around the page. (Only strokes: a
    filled box is a panel. Never a drawing whose mark says what it is.)"""
    w, h = page["size"]
    dx, dy = PAGE_FRAME_INSET * w, PAGE_FRAME_INSET * h
    frame: set[str] = set()
    sides: dict[str, list[str]] = {}
    for d in page["drawings"]:
        r = Rect.of(d["bbox"])
        if d["type"] != "s" or d.get("marks"):
            continue
        lines = set(d["items"]) == {"l"}
        if box_outline(d, r) and r.x0 <= dx and r.y0 <= dy and r.x1 >= w - dx and r.y1 >= h - dy:
            frame.add(d["id"])
        elif lines and r.h <= 0.5 * dy and r.x0 <= dx and r.x1 >= w - dx and (r.y1 <= dy or r.y0 >= h - dy):
            sides.setdefault("top" if r.y1 <= dy else "bottom", []).append(d["id"])
        elif lines and r.w <= 0.5 * dx and r.y0 <= dy and r.y1 >= h - dy and (r.x1 <= dx or r.x0 >= w - dx):
            sides.setdefault("left" if r.x1 <= dx else "right", []).append(d["id"])
    if len(sides) == 4:
        frame.update(i for ids in sides.values() for i in ids)
    return frame


def without_page_frame(page: RawPage) -> RawPage:
    """The page as the classifier reads it: without its `page_frame`, which stays in the
    background picture."""
    frame = page_frame(page)
    if not frame:
        return page
    out = page.copy()
    out["drawings"] = [d for d in page["drawings"] if d["id"] not in frame]
    return out


ART_APART = 3.0  # pt: a faint piece this near a drawing that shows is that picture's (`cluster_apart`'s gap)


def faint_art(page: RawPage) -> set[str]:
    """Ids of the page's drawings that are background art: drawn before every word the page
    shows but faint ones (`words_before`; a texture of faint glyphs may come first), too faint to
    see on their own (`faint_paints`) - or a faint fill outlined around the whole page, a
    border as `page_frame`'s - and no opaque box a panel is made of. trigon's cyber background
    network - 17 lines and 12 dots in #2e343a on #232931 - joined into a figure of 27 nodes and
    15 lines around the frame's two lists, its items diagram labels; concrete's translucent
    chalk panel, drawn over its faint icon texture and under the frame's words, was one figure
    over all of them. (A diagram the frame draws comes after its title: no art, however light
    its lines.) Nor is a faint piece within `ART_APART` of a drawing that shows - a graphic, no
    panel or ground - or of such a piece: it is a part of that picture. Beamer's navigation
    symbols (fills in #d6d6f0 under strokes in #adade0, on white) lost their fills, and the
    strokes left over were small graphics that made the footline words over them a formula
    picture (talks2 econ). Nor is a faint fill, or a closed outline, with a word that shows set
    on it (its middle inside): it is content the words label. A Venn diagram of red!30 and
    blue!30 circles at opacity 0.5 in an untitled frame went to the background, and its 'Cats',
    'Both', 'Dogs' were one native line over them; a gray!25 frame round a label lost its label
    (codereview14 faint)."""
    spans = page["spans"]
    plain = next((k for k, s in enumerate(spans) if not faint(page, s)), None)  # the first word that shows
    if plain is None:
        return set()
    w, h = page["size"]
    dx, dy = PAGE_FRAME_INSET * w, PAGE_FRAME_INSET * h
    words = [Rect.of(s["bbox"]) for s in spans if s["text"].strip() and not faint(page, s)]
    art: dict[str, Rect] = {}
    labelled: list[str] = []  # art pieces with words on them
    border: set[str] = set()
    shown: list[Rect] = []  # drawings that show, of a picture
    for k, d in enumerate(page["drawings"]):
        r = Rect.of(d["bbox"])
        panel = d["type"] == "f" and d["fill_opacity"] >= 1 and box_outline(d, r)
        candidate = not panel and d.get("words_before", plain + 1) <= plain
        fill, stroke = faint_paints(page, k) if candidate else (False, False)
        edge = r.x0 <= dx and r.y0 <= dy and r.x1 >= w - dx and r.y1 >= h - dy
        if candidate and fill and (stroke or edge):
            art[d["id"]] = r
            if edge:
                border.add(d["id"])
            elif (d["type"] != "s" or box_outline(d, r)) and any(r.contains(o.cx, o.cy) for o in words):
                labelled.append(d["id"])
        elif not panel and r.w * r.h < 0.5 * w * h:
            shown.append(r)
    near = shown + [art.pop(i) for i in labelled]
    while near:  # (pieces of a picture that shows, and the pieces those touch)
        held = [i for i, r in art.items() if i not in border and any(r.expand(ART_APART).intersects(o) for o in near)]
        near = [art.pop(i) for i in held]
    return set(art)


def without_faint_art(page: RawPage) -> RawPage:
    """The page as the classifier reads it: without its `faint_art`, which stays in the
    background picture."""
    art = faint_art(page)
    if not art:
        return page
    out = page.copy()
    out["drawings"] = [d for d in page["drawings"] if d["id"] not in art]
    return out


def upright_strokes(drawings: list[RawDrawing]) -> list[Rect]:
    """The boxes of upright stroked lines 3 pt or taller: the sides a box_edge meets."""
    boxes = [Rect.of(d["bbox"]) for d in drawings if d["type"] != "f"]
    return [r for r in boxes if r.w <= 1.2 and r.h >= 3.0]


PHOTO_CLEAR_EM = 0.8  # of the body size: a raster region with no drawing this near is a photo
                     # (`raster_regions`), as far as a short line is a figure's label
BOX_GAP_EM = 0.4  # of the body size: rules further apart with nothing between them close two boxes
                  # (an \hline\hline's are \doublerulesep, 2 pt, apart)


def stacked_boxes(group: list[Rule], uprights: list[Rect], words: list[Rect], body: float) -> list[list[Rule]]:
    """Rules of one extent (a table's, `analyse_graphics`), cut where one framed box ends and
    another starts below it: two rules a gap apart with no words between them, the upper box's
    sides (an upright at each end of the rules) ending at the first and the lower one's starting
    at the second, nothing upright running on across the gap. Two rows of \\fbox'ed cells (a
    contingency grid of True/False Positive/Negative boxes) were one table, its rows closing up
    over the gap between the boxes and the two rules one (real_decision-tree-lect-decision-analy
    s34). (Rows each between two rules of their own, a column rule between each pair and none at
    the ends, are one table: real_africa-remote-sens-30's PDF page 10.)"""
    rules = sorted(group, key=lambda r: r.rect.cy)
    x0, x1 = min(r.rect.x0 for r in rules), max(r.rect.x1 for r in rules)
    inner = [v for v in uprights if x0 - 1 <= v.cx <= x1 + 1]
    ends = [[v for v in inner if abs(v.cx - edge) <= 1] for edge in (x0, x1)]

    def framed(top: float, bottom: float) -> bool:
        return all(any(abs(v.y1 - top) <= 1 for v in side) and any(abs(v.y0 - bottom) <= 1 for v in side)
                   for side in ends)

    parts = [[rules[0]]]
    for a, b in zip(rules, rules[1:]):
        top, bottom = a.rect.cy, b.rect.cy
        apart = bottom - top >= BOX_GAP_EM * body \
            and not any(x0 <= w.cx <= x1 and top < w.cy < bottom for w in words) \
            and framed(top, bottom) and not any(v.y0 < top + 1 and v.y1 > bottom - 1 for v in inner)
        if apart:
            parts.append([b])
        else:
            parts[-1].append(b)
    return parts


HEAD_RULE_EM = 1.0   # em above a head rule its row's baseline lies within (\hline at the strut's depth, 0.39 em)
ROW_PITCH_EM = 2.0   # em between a table's rows' baselines at most (1.28 at \arraystretch 1; 1.5 is 1.8 em)
CELL_GAP_EM = 0.9    # em of gap that parts two cells of a row (`plain_tables`' measure)


def head_rule(rule: Rect, spans: list[RawSpan]) -> bool:
    """A lone level rule under a table's head row (`Method & Latency & Cost\\\\\\hline`): just
    under it a row of two or more cells, and below it two or more rows at a table's pitch whose
    cells each stand under a head cell, every word of those rows inside the rule's extent. With
    no second rule of its extent it was no table's (`table_rules`): a graphic, its words figure
    labels, the table one picture, while the same table with no rule, every \\hline or booktabs
    became a native one. (A rule under a title, a \\footnoterule or a paragraph's separator has
    prose on one side; a theme's header rule is a decoration.)"""
    level = [s for s in spans if s["text"].strip() and abs(s["dir"][1]) < 0.01]
    rows: list[list[RawSpan]] = []
    for s in sorted(level, key=lambda s: s["origin"][1]):
        if rows and abs(rows[-1][0]["origin"][1] - s["origin"][1]) <= 0.3 * s["size"]:
            rows[-1].append(s)
        else:
            rows.append([s])

    def cells(row: list[RawSpan]) -> list[tuple[float, float]] | None:
        """The row's cells inside the rule's extent as x ranges; None when a word crosses it."""
        out: list[tuple[float, float]] = []
        for s in sorted(row, key=lambda s: s["bbox"][0]):
            x0, x1 = s["bbox"][0], s["bbox"][2]
            if x0 < rule.x0 - 0.5 < x1 or x0 < rule.x1 + 0.5 < x1:
                return None
            if not (rule.x0 - 0.5 <= x0 and x1 <= rule.x1 + 0.5):
                continue
            if out and x0 - out[-1][1] < CELL_GAP_EM * s["size"]:
                out[-1] = (out[-1][0], x1)
            else:
                out.append((x0, x1))
        return out

    above = [r for r in rows if 0 < rule.cy - r[0]["origin"][1] <= HEAD_RULE_EM * r[0]["size"]]
    if not above:
        return False
    head_row = above[-1]
    head = cells(head_row)
    if head is None or len(head) < 2:
        return False
    k = next(i for i, r in enumerate(rows) if r is head_row)
    body: list[list[tuple[float, float]]] = []
    for prev, row in zip(rows[k:], rows[k + 1:]):
        found = cells(row)
        if row[0]["origin"][1] - prev[0]["origin"][1] > ROW_PITCH_EM * row[0]["size"] or not found:
            break
        if not all(any(a < hx1 and hx0 < b for hx0, hx1 in head) for a, b in found):
            break
        body.append(found)
    return sum(1 for row in body if len(row) >= 2) >= 2


def fill_paints(d: RawDrawing, x: float, y: float) -> bool:
    """Whether a point in a drawing's box is on what it fills: its path under its fill rule for a
    filled path that is no single rectangle (`extract.path_paints`), else its box. (trigon's grey
    triangle, (0, 92.78), (0, 417.46), (281.2, 255.12) cut by the page, fills half of its 281 x
    162 pt box: a display's limits above its slope were theme text, `on_edge_artwork`.)"""
    path = d["path"]
    if "f" not in d["type"] or path is None or (len(path) == 1 and path[0][0] == "re"):
        return True
    return path_paints(path, x, y, d.get("even_odd", False))


def fills_its_box(d: RawDrawing) -> bool:
    """Whether a drawing fills its box: each of its corners a quarter of the way in is painted
    (`fill_paints`). A rectangle, a rounded one, a band or a corner square does; a triangle does
    not (trigon's grey one, its slope across the frame's text)."""
    r = Rect.of(d["bbox"])
    return all(fill_paints(d, x, y) for x in (r.x0 + 0.25 * r.w, r.x1 - 0.25 * r.w)
               for y in (r.y0 + 0.25 * r.h, r.y1 - 0.25 * r.h))


def box_edge(r: Rect, uprights: list[Rect]) -> bool:
    """A level rule both of whose ends meet an upright stroke (`upright_strokes`): the top or
    bottom edge of a box (\\boxed, \\fbox), however wide. As a hairline across half the page it
    was theme decoration and the box came apart: its sides stayed graphics (one joined a glyph
    above into a figure), its formula a hole without its frame, the frame's top and bottom left
    in the background (real_beamer-monodromy s12)."""
    return r.h <= 1.2 and all(any(abs(v.cx - x) <= 1.0 and min(abs(v.y0 - r.cy), abs(v.y1 - r.cy)) <= 1.0
                                  for v in uprights) for x in (r.x0, r.x1))


def atom_text(text: str) -> bool:
    """Words written as a formula's atom (`ELEMENTS`, `ATOM_RE`): C, OH, H3C, CH2, NH3+, Ph, R′,
    13CH3. Words of prose (Berlin, Paris) and a timeline's years are none; without the
    abbreviations Ph-CH2-OH, R'-O-Ts and X-CH2-Nu were torn again into loose words."""
    return ATOM_RE.fullmatch(text) is not None and all(e in ELEMENTS for e in ATOM_SYMBOL_RE.findall(text))


def atom_groups(words: list[RawSpan]) -> list[tuple[Rect, list[RawSpan]]]:
    """The spans abutting each other on one line (H, 3, C of H3C; CH, 2), each run one box with
    its spans, where its words are written as an atom (`atom_text`)."""
    groups: list[tuple[Rect, list[RawSpan]]] = []
    for s in sorted(words, key=lambda s: s["bbox"][0]):
        r = Rect.of(s["bbox"])
        k = next((k for k, (g, _) in enumerate(groups) if r.y0 < g.cy < r.y1 and max(r.x0 - g.x1, g.x0 - r.x1) <= 1.0), None)
        if k is None:
            groups.append((r, [s]))
        else:
            groups[k] = (groups[k][0].union(r), groups[k][1] + [s])
    return [(g, parts) for g, parts in groups if atom_text("".join(p["text"].strip() for p in parts))]


def chemical_bonds(bars: list[Rect], spans: list[RawSpan], lines: list[Rect], body: float) -> tuple[list[Rect], list[Rect]]:
    """The short level strokes of `bars` that are a structural formula's bonds (chemfig), and
    each formula's box. A bond runs from an atom to an atom, ending within `BOND_GAP_EM` of each
    (the 2 pt of chemfig's bond offset), across their letters' height above the baseline, with no
    word over or under it (a fraction's bar has its parts there, \\overline and a strike-out their
    words); and it is one of a chain: an atom of it is another such bond's atom, or meets another
    stroke (a vertical or slanted bond), or both its atoms are compounds (`compound`: 13CH3-OH).
    An atom is a run of abutting spans written as one (`atom_groups`: H, 3, C of H3C; R and its
    prime). The line above a bond's row stands 0.68 em off it, a fraction's parts touch it
    (`BOND_CLEAR_EM`): at 0.8 em a formula under another line's atoms had no bonds. A formula is its bonds, the strokes under 4 em meeting them
    or its atoms, and the atoms meeting those, gathered from stroke to atom and stroke to stroke
    (never atom to atom: a word beside an atom is prose). As fraction bars a bond 20.8 pt long
    (under 3 em) stayed in the background and its atoms were loose text boxes, "H3 C", "CH2" and
    "OH" with their bonds left behind; the acetic acid's two horizontal bonds, 5.9 pt clear of
    the vertical one, tore it into two pictures and a native "H". (A rule set between words a
    word space off them, or alone between two, is no bond; nor are TikZ dashes chaining words,
    Berlin\\dash Paris\\dash Rome, nor a timeline's lines between its years 2 pt off them: as
    bonds the line's first words went into the background.)"""
    words = [s for s in spans if s["text"].strip()]
    if not bars or not words:
        return [], []
    gap = BOND_GAP_EM * body
    groups = atom_groups(words)

    def atom(bar: Rect, side: Literal["left", "right"]) -> Rect | None:
        # (its edge at the bond, a letter of it across the bond's height: R′'s prime ends it)
        for g, parts in groups:
            if (-0.5 <= bar.x0 - g.x1 <= gap if side == "left" else -0.5 <= g.x0 - bar.x1 <= gap) and \
                    any(s["bbox"][1] < bar.cy < s["origin"][1] - BOND_RAISED_EM * s["size"] for s in parts):
                return g
        return None

    def compound(g: Rect) -> bool:
        """An atom no word could be: two symbols or a count (OH, CH3, 13C), not X or In."""
        text = next("".join(p["text"].strip() for p in parts) for o, parts in groups if o is g)
        return len(ATOM_SYMBOL_RE.findall(text)) >= 2 or any(ch.isdigit() for ch in text)

    found: list[tuple[Rect, Rect, Rect]] = []
    for b in bars:
        clear = not any(s["bbox"][2] > b.x0 + 1 and s["bbox"][0] < b.x1 - 1 and s["bbox"][3] > b.y0 - BOND_CLEAR_EM * body
                        and s["bbox"][1] < b.y1 + BOND_CLEAR_EM * body for s in words)
        left, right = atom(b, "left"), atom(b, "right")
        if clear and left is not None and right is not None:
            found.append((b, left, right))
    atoms = [a for _, left, right in found for a in (left, right)]
    bonds = [b for b, left, right in found if compound(left) and compound(right) or any(
        sum(1 for a in atoms if a is mine) >= 2 or any(
            not line.contains(mine.cx, mine.cy) and line.intersects(mine.expand(gap)) for line in lines)
        for mine in (left, right))]
    # each formula, gathered from its bonds
    strokes = bonds + [r for r in lines if max(r.w, r.h) <= 4 * body]
    boxes = [g for g, _ in groups]
    seen_strokes = [False] * len(strokes)
    seen_atoms = [False] * len(boxes)
    formulas: list[Rect] = []
    for k in range(len(bonds)):
        if seen_strokes[k]:
            continue
        seen_strokes[k] = True
        todo = [strokes[k]]
        box = strokes[k]
        while todo:
            r = todo.pop()
            near = r.expand(gap)
            for i, o in enumerate(strokes):
                if not seen_strokes[i] and near.intersects(o):
                    seen_strokes[i] = True
                    todo.append(o)
                    box = box.union(o)
            for i, a in enumerate(boxes):
                if not seen_atoms[i] and near.intersects(a) and not a.contains(r.cx, r.cy):
                    seen_atoms[i] = True
                    box = box.union(a)
                    for j, o in enumerate(strokes):
                        if not seen_strokes[j] and a.expand(gap).intersects(o) and not o.contains(a.cx, a.cy):
                            seen_strokes[j] = True
                            todo.append(o)
                            box = box.union(o)
        formulas.append(box)
    return bonds, formulas


def arrow_shaft(d: RawDrawing, drawings: list[RawDrawing]) -> bool:
    """A straight stroke ending in an arrow head: a small path of lines and curves (as
    `diagram_from` reads tips) around one of its ends. A message across a sequence diagram runs
    over half the page like a theme's hairline, and as one it left the figure cut in two pictures
    at its lifelines, each tip loose at no line's end. (A theme draws no arrow heads.) A head
    over 6 pt grew with its line (-> on a thick one is 6.2 pt, and the messages were lost into
    the background): it is one drawn right after the shaft, shaped as its head (`head_shape`)."""
    path = d.get("path")
    if d["type"] != "s" or set(d["items"]) != {"l"} or not path:
        return False
    (a, b), (c, e) = path[0][1][:2], path[-1][1][-2:]
    ends = [((a[0], a[1]), (a[0] - b[0], a[1] - b[1])), ((e[0], e[1]), (e[0] - c[0], e[1] - c[1]))]
    k = next((i for i, o in enumerate(drawings) if o is d), len(drawings))
    after = drawings[k + 1:k + 1 + HEAD_ORDER]
    for o in drawings:
        r = Rect.of(o["bbox"])
        if o is d or not set(o["items"]) <= {"c", "l"}:
            continue
        for at, (ux, uy) in ends:
            length = math.hypot(ux, uy) or 1.0
            if r.expand(1).contains(*at) and (max(r.w, r.h) <= 6 or any(o is h for h in after) and head_shape(
                    o.get("path") or [], r, at, (ux / length, uy / length))):
                return True
    return False


def drawings_of(e: Element) -> list[str]:
    """The raw drawings an element names as its own (an overlay's, a marked table's)."""
    if e["kind"] == "image" or e["kind"] == "table" or e["kind"] == "shape":
        return e.get("drawings", [])
    return []


def dash_gap(group: list[RawDrawing]) -> float | None:
    """The gap between the pieces of a chain of rule pieces that are dashes (\\dashuline's 3.25 pt
    every 6.07 pt): every piece one length, every gap one width and over 1 pt; None for one
    piece, or pieces that touch or vary."""
    rects = sorted((Rect.of(g["bbox"]) for g in group), key=lambda r: r.x0)
    gaps = [b.x0 - a.x1 for a, b in zip(rects, rects[1:])]
    if not gaps or min(gaps) <= 1 or max(gaps) - min(gaps) > DASH_TOLERANCE or \
            max(r.w for r in rects) - min(r.w for r in rects) > DASH_TOLERANCE:
        return None
    return gaps[0]


def dashes_on(group: list[RawDrawing], d: RawDrawing, gap: float) -> bool:
    """Whether rule piece `d`, `gap` after the end of the chain `group`, is its next dash: of the
    pieces' length and stroke, at most 1.5 lengths on, and at the chain's pitch when it has one.
    A dash is no longer than DASH_MAX_PT (ulem's 0.3 em, arydshln's 4 pt)."""
    r, first = Rect.of(d["bbox"]), group[0]
    w = Rect.of(first["bbox"]).w
    if not 1 < gap <= 1.5 * w or abs(r.w - w) > DASH_TOLERANCE or w > DASH_MAX_PT or \
            d["stroke"] != first["stroke"] or d["fill"] != first["fill"] or d["width"] != first["width"]:
        return False
    if len(group) == 1:
        return True
    pitch = dash_gap(group)
    return pitch is not None and abs(gap - pitch) <= DASH_TOLERANCE


class GraphicsMixin(TablesMixin):
    """PageClassifier's graphics (after its tables, whose hairlines `analyse_graphics` asks for)."""

    def is_decoration(self, r: Rect) -> bool:
        """Theme artwork: things anchored to a page edge spanning much of it (sidebars, header
        and footer bars), or hairlines running across most of the page."""
        edges = (r.x0 <= 1) + (r.y0 <= 1) + (r.x1 >= self.W - 1) + (r.y1 >= self.H - 1)
        if edges >= 2:
            return True  # corner pieces (logo boxes, header/sidebar junctions)
        if edges and (r.w >= 0.4 * self.W or r.h >= 0.4 * self.H):
            return True
        return (r.h <= 3 and r.w >= 0.5 * self.W) or (r.w <= 3 and r.h >= 0.5 * self.H)

    def text_decorations(self, spans: list[Span]) -> None:
        """Underlines, strike-throughs and \\colorbox highlights become text styles: a thin rule
        just below or through a stretch of words, or a filled box tightly around words and
        touching no other graphics.
        Sets the span attributes and remembers the drawings (they leave the background with
        the text, and are not graphics). After `underscores`, whose rules are taken already."""
        flat = [s for s in spans if s.horizontal and s.text.strip()]
        drawings = [(d, Rect.of(d["bbox"])) for d in self.raw["drawings"] if d["id"] not in self.decor_ids]

        def is_rule(d: RawDrawing, r: Rect) -> bool:
            return r.h <= 1.2 and ((d["type"] == "f" and d["items"] == "re") or (d["type"] == "s" and d["items"] == "l"))

        # ulem draws a rule per word and per space, soul a rule or box per word piece: pieces
        # touching or overlapping end to end are one rule or box.
        def is_box(d: RawDrawing, r: Rect) -> bool:
            return d["type"] == "f" and d["items"] == "re" and bool(d.get("fill")) and not is_rule(d, r)
        candidates: list[tuple[list[RawDrawing], Rect]] = [([d], r) for d, r in drawings if not is_rule(d, r) and not is_box(d, r)]
        pieces = sorted(((d, r) for d, r in drawings if is_rule(d, r) or is_box(d, r)), key=lambda x: (round(x[1].cy), x[1].x0))
        # (\uuline's two rules are \leaders pieces 2.17 pt long every 1.52 pt, each 0.65 pt into
        # the one before: a piece reaching past the chain's end continues it however far it
        # overlaps. Unchained, ~90 tiny rules stayed graphics and the item read as a formula.)
        # (\dashuline's dashes, 3.25 pt every 6.07 pt, are one rule too: pieces of one length
        # at one pitch, `dash_gap`.)
        for d, r in pieces:
            last = next((c for c in reversed(candidates) if is_rule(c[0][0], c[1]) == is_rule(d, r)), None)
            gap = r.x0 - last[1].x1 if last else 0.0
            if last and last[0][0]["type"] == d["type"] and abs(last[1].cy - r.cy) <= 0.2 and (
                    gap <= 1 and (gap >= -0.6 or is_rule(d, r) and r.x1 > last[1].x1)
                    or is_rule(d, r) and dashes_on(last[0], d, gap)) \
                    and (is_rule(d, r) or (abs(last[1].h - r.h) <= 0.2 and last[0][0]["fill"] == d["fill"] and r.x0 < last[1].x1)):
                candidates[candidates.index(last)] = (last[0] + [d], last[1].union(r))
            else:
                candidates.append(([d], r))
        # (two pieces of one length a gap apart are two rules - "\uline{ab} \uline{cd}" - until a
        # third at the same pitch makes them dashes)
        candidates = [c for group, r in candidates
                      for c in ([([g], Rect.of(g["bbox"])) for g in group] if len(group) == 2 and dash_gap(group) else [(group, r)])]

        def run_of(s: Span) -> Rect:
            """The words joined to s on its row."""
            row = sorted((o for o in flat if abs(o.baseline - s.baseline) <= 0.1 * s.size), key=lambda o: o.rect.x0)
            j0 = j1 = row.index(s)
            while j0 > 0 and row[j0].rect.x0 - row[j0 - 1].rect.x1 <= 0.6 * s.size:
                j0 -= 1
            while j1 < len(row) - 1 and row[j1 + 1].rect.x0 - row[j1].rect.x1 <= 0.6 * s.size:
                j1 += 1
            return Rect(row[j0].rect.x0, s.rect.y0, row[j1].rect.x1, s.rect.y1)

        for group, r in candidates:
            d = group[0]
            # (ulem's pieces under a long underlined line join into a rule wider than half the
            # page, which is_decoration takes for a theme hairline: the line then read as a
            # formula over two dozen fraction bars. A theme's hairline is one piece.)
            chain = len(group) >= 2 and is_rule(d, r)
            dash = dash_gap(group) if chain else None
            if (self.is_decoration(r) and not chain) or r.w < 2 or r.w * r.h >= 0.95 * self.W * self.H:
                continue
            ops = d["items"]
            if is_rule(d, r):
                # (\dashuline's dashes are leaders aligned to the enclosing box: the first starts up
                # to a dash and its gap after the words do, \dashuline{my\_var} 4.26 pt, 0.39 em,
                # after "my"; refused, the dashes and the "_" made the item a formula picture. Only
                # a word the first dash lies under: "a \dashuline{b}"'s "a" ends a space before it)
                lead = dash + Rect.of(d["bbox"]).w if dash else 0.0

                def within(s: Span) -> bool:
                    return (r.x0 - 1 <= s.rect.x0 or r.x0 - 1 - lead <= s.rect.x0 and s.rect.x1 > r.x0) and s.rect.x1 <= r.x1 + max(1.0, 0.3 * s.size) + (dash or 0.0)  # "out," past the rule
                words = sorted((s for s in flat if within(s) and 0 < r.cy - s.baseline <= 0.45 * s.size), key=lambda s: s.rect.x0)
                # \sout: the rule runs through the middle of the lower-case letters.
                struck = sorted((s for s in flat if within(s) and 0.12 * s.size <= s.baseline - r.cy <= 0.4 * s.size),
                                key=lambda s: s.rect.x0)
                strike = not words
                words = words or struck
                if not words:
                    continue
                # (a radical's vinculum starts where its √ ends, over what is under the sign: the
                # bar of '√1' on the line below underlined monodromy s21's 'e')
                if any("√" in s.text and abs(s.rect.x1 - r.x0) <= 0.5 and s.rect.y0 <= r.cy <= s.rect.y1 for s in flat):
                    continue
                size = max(s.size for s in words)
                gaps = [b.rect.x0 - a.rect.x1 for a, b in zip(words, words[1:])]
                # (a word's own kerns are covered: the .06 em before OT1's "_", or \uline{a\_b c}'s
                # words covered 79.9% of its rule)
                covered = sum(s.rect.w for s in words) + sum(g for g in gaps if g <= KERN_EM * size)
                ruled = r.w + max(0.0, r.x0 - words[0].rect.x0) if dash else r.w

                # (a rule over words below it: an overline, a fraction bar; not the next line of
                # text under a wrapped underline, whose words run on past the rule)
                # (nor the short last line of a wrapped underlined paragraph, flush with the rule's
                # start and ending far before its end: a fraction's part is centred on its bar)
                def flush_line(o: Span) -> bool:
                    return abs(run_of(o).x0 - r.x0) <= 1 and r.x1 - run_of(o).x1 > size and o.baseline - r.cy >= 0.9 * size
                below = not strike and any(s.rect.x0 < r.x1 and r.x0 < s.rect.x1 and s.baseline > r.cy and s.rect.y0 < r.cy + 0.25 * size
                                           and (s.baseline - r.cy < 0.75 * size or r.expand(size).contains(run_of(s).x0, r.cy)
                                                and r.expand(size).contains(run_of(s).x1, r.cy) and not flush_line(s))
                                           for s in flat)
                if below or covered < 0.8 * ruled or any(g > 0.6 * size for g in gaps) or \
                        (strike and max(s.baseline for s in words) - min(s.baseline for s in words) > 0.1 * size) or \
                        not -0.3 * size - lead <= words[0].rect.x0 - r.x0 <= 0.3 * size or \
                        not -0.3 * size <= words[-1].rect.x1 - r.x1 <= (dash or 0.0) + 0.3 * size:
                    continue
                if dash:  # (dashes stop where the next would not fit: "words" ran 3.5 pt on)
                    r = r.union(Rect(words[0].rect.x0, r.y0, words[-1].rect.x1, r.y1))
                for s in words:
                    if strike:
                        s.strike = True
                    else:
                        s.underline = True
            elif d["type"] == "f" and ops == "re" and d.get("fill") and d.get("fill_opacity", 1.0) >= 0.99:
                # (soul's \hl ends before punctuation that follows in the same span: "words,")
                def punct(s: Span) -> float:
                    return 0.3 * s.size if s.text.rstrip()[-1:] in ",.;:!?)" and s.text.rstrip()[-2:-1].isalnum() else 0.0
                inside = [s for s in flat if r.contains_rect(Rect(s.rect.x0, s.rect.y0, max(min(s.rect.x1, r.x1), s.rect.x1 - punct(s)),
                                                                   s.rect.y1), tol=0.5)]
                if not inside or any(s.rect.intersects(r) and s not in inside for s in flat):
                    continue
                size = max(s.size for s in inside)
                if not 0.9 * size <= r.h <= 2.2 * size or len({round(s.baseline) for s in inside}) != 1:
                    continue
                if sum(s.rect.w for s in inside) < 0.6 * r.w or \
                        any(o not in group and ro.expand(1).intersects(r) and not r.contains_rect(ro, tol=0)
                            for o, ro in drawings if ro.w * ro.h < 0.95 * self.W * self.H):
                    continue  # part of a figure (a filled TikZ node with lines attached)
                if any(o not in group and not is_rule(o, ro) and r.contains_rect(ro, tol=0) and not ro.contains_rect(r, tol=0.5)
                       for o, ro in drawings):
                    continue  # a box holding marks besides its words: a legend's swatches
                row = sorted(inside, key=lambda s: s.rect.x0)
                # \colorbox pads its words by \fboxsep (3 pt), soul's \hl by a quarter point: a
                # padded box alone on its line is a panel under its words (as a highlight it
                # shrank to the glyphs), one within a line keeps its padding as highlighted
                # no-break spaces (runs).
                padded = min(row[0].rect.x0 - r.x0, r.x1 - row[-1].rect.x1) >= max(1.5, 0.15 * size)
                if padded and r.w >= 0.25 * self.W and not any(
                        abs(o.baseline - row[0].baseline) <= 0.1 * size and o not in inside for o in flat):
                    continue
                for s in inside:
                    s.highlight = d["fill"]
                if padded:
                    row[0].pad_left = row[-1].pad_right = True
                words = inside
            else:
                continue
            for s in words:
                # (\uline{matches}, and \hl{...}. end before the punctuation their span goes on
                # with: runs cut it off undecorated, or two phrases joined into one across ", ")
                if r.x1 < s.rect.x1 - DECOR_SHORT * s.size:
                    s.decor_to = r.x1
            self.decor_ids |= {g["id"] for g in group}
            for s in words:
                self.decor_rects.setdefault(s.id, []).append(r)

    def underscores(self, spans: list[Span]) -> None:
        """OT1, beamer's default encoding, has no underscore glyph: `\\_` is a rule TeX draws
        0.3 em long on the baseline (`\\kern.06em\\vbox{\\hrule width.3em}`), so "x86\\_64"
        reaches the PDF as two words with a line between them, which read as a word on a small
        graphic (a hole, `graphic_holes`) or as a formula. A rule that short, level with the
        baseline and right beside a glyph of that line, is an underscore: a span "_" joins the
        words (`drawn`: it has no page object), and the rule leaves the background with the
        text as an underline does (`decor_rects`)."""
        # (never beside a radical sign, which hangs from its origin like a CMEX glyph: its overbar
        # is level with that origin, and has its radicand right under it where an underscore
        # has nothing)
        flat = [s for s in spans if s.horizontal and s.text.strip()]
        signs = [s for s in flat if s.font.startswith("CMEX") or "√" in s.text]
        flat = [s for s in flat if s not in signs]
        rules = [(d, Rect.of(d["bbox"])) for d in self.raw["drawings"]
                 if d["bbox"][3] - d["bbox"][1] <= 0.8
                 and ((d["type"] == "s" and d["items"] == "l") or (d["type"] == "f" and d["items"] == "re"))]
        # A doubled underscore (`\texttt{\_\_init\_\_}`) is two rules 0.06 em apart: the outer one
        # of each pair has only its twin beside it ("gets" 0.40 em before `\_\_init`), so a rule
        # beside an underscore already taken is one too, in passes until none joins. Alone, the
        # outer rules made the item's words a formula picture.
        # The rule stands on the baseline (its middle 0.2 pt over it, 0.02 em), where ulem's
        # pieces lie under it (\uline 0.29 em, \uuline's upper row 0.14 em) or through the words
        # (\sout 0.24 em over it): this runs before `text_decorations` chains them, so a piece
        # under the space after a word, as long as an underscore, is never one.
        made: dict[int, Span] = {}  # by the rule's place in the drawings
        joined = True
        while joined:
            joined = False
            for k, (d, r) in enumerate(rules):
                if k in made:
                    continue
                # (no deck's furniture's: the QED box's bottom rule beside a glyph of concrete's
                # background texture of icons was an "_" at 16.9 pt, a title of the slide)
                beside = [s for s in flat + list(made.values()) if s.id not in self.furniture
                          and 0.2 * s.size <= r.w <= 0.7 * s.size
                          and -0.12 * s.size <= r.cy - s.baseline <= UNDERSCORE_SINKS_EM * s.size
                          and (-0.5 <= r.x0 - s.rect.x1 <= 0.25 * s.size or -0.5 <= s.rect.x0 - r.x1 <= 0.25 * s.size)]
                # (Something set under it stands on a baseline less than an em below it: an overbar's
                # letter, a denominator, 0.94 em in display style. The line TeX wrapped below stands a
                # baselineskip under it, 1.2 em, and its words over the rule made "PERMISSION\_DENIED"
                # a formula picture when its item ran on to another line.)
                if not beside or any(s.rect.x0 < r.x1 and r.x0 < s.rect.x1 and r.cy < s.rect.cy
                                     and s.baseline < r.cy + UNDER_RULE_EM * beside[0].size for s in flat) or \
                        any(abs(s.rect.x1 - r.x0) <= 1 or abs(r.x1 - s.rect.x0) <= 1 for s in signs):
                    continue  # an overbar or a fraction bar: something is set under it
                like = beside[0]
                span = new_span(id=f"{d['id']}u", text="_", font=like.font, size=like.size, color=like.color,
                                rect=Rect(r.x0, like.rect.y0, r.x1, like.rect.y1), baseline=like.baseline,
                                horizontal=True, info=like.info, link=like.link, drawn=True, visual=None)
                made[k] = span
                self.decor_ids.add(d["id"])
                self.decor_rects[span.id] = [r]
                joined = True
        spans += [made[k] for k in sorted(made)]

    def typeset_fraction(self, r: Rect) -> bool:
        """A stroke is a fraction's bar, however long, when words sit right on it and right
        under it, all within its ends, one side running from end to end (TeX makes the bar as
        long as the wider part) and the other centred on it. As a graphic it became a figure
        region with the words at it, and the numerator or denominator went with that figure
        or into the background while the rest of the formula stayed text.

        A radical sign's font box (CMSY's √, a CMEX radical) is an em at its origin and its ink
        hangs from there, so in a part next to the bar its box runs across the bar: it is the
        part's its overbar lies in (2√T under the bar of a display's fraction: the sign skipped,
        "2" and "T" were 10.0 pt apart, two runs, and the fraction a figure picture). A part
        ending on an italic letter ends that letter's italic correction short of the bar, which
        TeX makes as long as the part's box ("c σ² log T" 1.5 pt, 0.14 em, short of its bar)."""
        # the glyphs of each part, scripts further off the bar too: (box, size, font, text)
        above: list[tuple[list[float], float, str, str]] = []
        below: list[tuple[list[float], float, str, str]] = []
        touching = [False, False]
        for s in self.raw["spans"]:
            x0, y0, x1, y1 = s["bbox"]
            if x1 <= r.x0 or x0 >= r.x1 or not s["text"].strip():
                continue
            part = (s["bbox"], s["size"], s["font"], s["text"])
            if r.y0 - 0.8 * self.body <= y1 <= r.y0 + 0.5:
                above.append(part)
                on = y1 >= r.y0 - 0.4 * s["size"]
                touching[0] |= on
            elif r.y1 - 1 <= y0 <= r.y1 + 0.8 * self.body:
                below.append(part)
                on = y0 <= r.y1 + 0.4 * s["size"]
                touching[1] |= on
            elif y0 < r.y0 and y1 > r.y1 and x0 >= r.x0 - 1 and x1 <= r.x1 + 1 and \
                    (extension_font(s["font"]) or "√" in s["text"]):
                overbar = self.radical_overbar(s)
                if overbar is not None:
                    (below if overbar.cy > r.cy else above).append(part)
                continue
            else:
                continue
            if on and (x0 < r.x0 - 1 or x1 > r.x1 + 1):
                return False  # a word across its end: an underline or a rule under a heading
        if not all(touching):
            return False
        for side in (above, below):  # one run of glyphs each, not a table's cells
            side.sort(key=lambda b: b[0][0])
            size = max(b[1] for b in side)
            if any(b[0][0] - max(a[0][2] for a in side[:i + 1]) > 0.7 * size for i, b in enumerate(side[1:])):
                return False
        sides = [(min(b[0][0] for b in side), max(b[0][2] for b in side)) for side in (above, below)]

        def ends(side: list[tuple[list[float], float, str, str]], x1: float) -> bool:
            """Whether a part ends at the bar's end: within 1 pt, or an italic letter's italic
            correction (up to 0.2 em of it) short of it."""
            if abs(x1 - r.x1) <= 1:
                return True
            box, size, font, text = max(side, key=lambda b: b[0][2])
            info = font_info(font)
            return 0 < r.x1 - x1 <= 0.2 * size and text.rstrip()[-1:].isalpha() and (info.italic or info.family == "math")
        full = [abs(a - r.x0) <= 1 and ends(side, b) for (a, b), side in zip(sides, (above, below))]
        centred = [abs((a + b) / 2 - r.cx) <= 0.05 * r.w + 1 for a, b in sides]
        return any(full) and all(centred)

    def radical_overbar(self, sign: RawSpan) -> Rect | None:
        """The overbar of a radical sign: a horizontal rule starting where the sign's box ends,
        within its height."""
        x0, y0, x1, y1 = sign["bbox"]
        for d in self.raw["drawings"]:
            rule = self.thin_rule(d)
            r = Rect.of(d["bbox"])
            if rule is not None and rule[0] == "h" and abs(r.x0 - x1) <= 1 and y0 - 1 <= r.cy <= y1:
                return r
        return None

    @staticmethod
    def thin_rule(d: RawDrawing) -> tuple[Axis, float, RawColor] | None:
        """A drawing that is a straight rule: ('h' or 'v', its thickness, its colour) - a stroked
        line, or a filled box thinner than FRAME_RULE_PT."""
        r = Rect.of(d["bbox"])
        stroke, fill = d.get("stroke"), d.get("fill")
        axis: Axis = "h" if r.w > r.h else "v"
        if d["type"] == "s" and d["items"] == "l" and stroke and min(r.w, r.h) <= 0.1:
            return axis, (d.get("width") or 0.4), stroke
        if d["type"] == "f" and d["items"] == "re" and fill and d.get("fill_opacity", 1.0) >= 0.99 \
                and min(r.w, r.h) <= FRAME_RULE_PT and max(r.w, r.h) >= 2:
            return axis, min(r.w, r.h), fill
        return None

    def frame_of(self, box: Rect, fill: RawColor | None, drawings: list[RawDrawing], partial: bool) -> Frame | None:
        """The frame drawn around a filled box: rules along all four of its edges, in one colour
        other than the fill, covering each edge, with no other rule inside (then the box is a
        table's). \\fcolorbox draws its fill, then four rules on its outer edge; listings'
        frame=single a rule per line on each side and one above and below. Returns the outline
        (its colour, width, sides, and box: the rules' centre lines) and the ids of the drawings
        it takes (with rules in the fill's own colour over it: listings paints the side strips
        twice). `partial`: some of the sides are enough (listings' frame=lines, leftline)."""
        by_color: dict[RawColor, _Framing] = {}
        same: list[str] = []
        for d in drawings:
            rule = self.thin_rule(d)
            if rule is None:
                continue
            axis, width, c = rule
            r = Rect.of(d["bbox"])
            if not box.expand(FRAME_REACH).contains_rect(r, tol=0):
                continue  # (a footnote rule reaching out under the box)
            if c == fill:
                same.append(d["id"])
                continue
            mid = r.cy if axis == "h" else r.cx
            near = [e for e, at in (("t", box.y0), ("b", box.y1)) if axis == "h" and abs(mid - at) <= FRAME_REACH] + \
                   [e for e, at in (("l", box.x0), ("r", box.x1)) if axis == "v" and abs(mid - at) <= FRAME_REACH]
            if not near:
                return None  # a rule across the box: a table's, or a figure's
            got = by_color.get(c)
            if got is None:
                got = by_color[c] = _Framing(edges={"t": [], "b": [], "l": [], "r": []}, widths=[], ids=[], edge_of=[], rects=[])
            got.edges[near[0]].append((r.x0, r.x1, mid) if axis == "h" else (r.y0, r.y1, mid))
            got.widths.append(width)
            got.ids.append(d["id"])
            got.edge_of.append(near[0])
            got.rects.append(r if min(r.w, r.h) >= width - 0.05 else
                             (Rect(r.x0, mid - width / 2, r.x1, mid + width / 2) if axis == "h"
                              else Rect(mid - width / 2, r.y0, mid + width / 2, r.y1)))

        words = [Rect.of(s["bbox"]) for s in self.raw["spans"] if s["text"].strip()]

        def labelled(e: str, a: float, b: float, at: float) -> bool:
            """A word set in the frame's rule (fancyvrb's label, a titled frame) opens it."""
            return any(w.y0 < at < w.y1 and a <= w.cx <= b if e in "tb" else w.x0 < at < w.x1 and a <= w.cy <= b
                       for w in words)

        def sides(edges: dict[str, list[Piece]]) -> str:
            out = ""
            for e, pieces in edges.items():
                covered, end = 0.0, None
                for a, b, m in sorted(pieces):
                    if end is not None and a > end and labelled(e, end, a, m):
                        covered += a - end
                    a = a if end is None else max(a, end)
                    covered += max(0.0, b - a)
                    end = b if end is None else max(end, b)
                if pieces and covered >= 0.9 * (box.w if e in "tb" else box.h):
                    out += e
            return out
        framing = [(c, got, sides(got.edges)) for c, got in by_color.items()]
        framing = [f for f in framing if f[2] and (partial or len(f[2]) == 4)]
        if not framing:
            return None
        color, got, drawn = max(framing, key=lambda f: (len(f[2]), len(f[1].ids)))
        # (each side drawn has pieces: `sides` counts no other)
        mid_of = {e: sorted(m for _, _, m in pieces)[len(pieces) // 2] for e, pieces in got.edges.items() if pieces}
        at = {"l": mid_of["l"] if "l" in drawn else box.x0, "t": mid_of["t"] if "t" in drawn else box.y0,
              "r": mid_of["r"] if "r" in drawn else box.x1, "b": mid_of["b"] if "b" in drawn else box.y1}
        ids = [i for i, e in zip(got.ids, got.edge_of) if e in drawn]
        rules: list[tuple[str, Rect]] = []  # each side's pieces joined where they touch (a label's gap stays open)
        for side in drawn:
            for r in sorted((r for r, e in zip(got.rects, got.edge_of) if e == side), key=lambda r: (r.x0, r.y0)):
                if rules and rules[-1][0] == side and rules[-1][1].expand(0.6).intersects(r):
                    rules[-1] = (side, rules[-1][1].union(r))
                else:
                    rules.append((side, r))
        return Frame(color=color, width=round(sorted(got.widths)[len(got.widths) // 2], 2), sides=drawn,
                     box=[round(at["l"], 2), round(at["t"], 2), round(at["r"], 2), round(at["b"], 2)],
                     rules=[[round(v, 2) for v in r.as_list()] for _, r in rules], ids=ids + same)

    def panel_frames(self) -> tuple[list[RawDrawing], dict[str, list[str]]]:
        """Filled boxes whose frame is drawn as rules around them (\\fcolorbox, listings'
        frame=single) and fills of one colour tiling one box (listings paints its background a
        line at a time, with strips for the frame's separation; a black terminal listing is a
        stack of bands): the page's drawings with each such stack as one fill, and the frames
        found in `self.frames` (fill drawing id -> outline) and `self.frame_ids`. Without this a
        listing was a stack of panels whose shared edges show as seams, its frame and its line
        numbers were thin pictures under them, and an \\fcolorbox lost the rules the panel
        removal took from the background. Also returns each stack's tiles: its first tile's
        id -> the ids of all of them."""
        self.frames = {}
        self.frame_ids = set()
        drawings = [d for d in self.raw["drawings"] if d["id"] not in self.decor_ids]

        def tile(d: RawDrawing) -> bool:
            return d["type"] == "f" and d["items"] == "re" and bool(d.get("fill")) and d.get("fill_opacity", 1.0) >= 0.99
        tiles = [(d, Rect.of(d["bbox"])) for d in drawings if tile(d)
                 and Rect.of(d["bbox"]).w * Rect.of(d["bbox"]).h < 0.95 * self.W * self.H]
        parent = list(range(len(tiles)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def join(beside: Callable[[Rect, Rect], bool]) -> None:
            boxes: dict[int, Rect] = {}
            for i, (_, r) in enumerate(tiles):
                boxes[find(i)] = boxes[find(i)].union(r) if find(i) in boxes else r
            keys = list(boxes)
            for i, a in enumerate(keys):
                for b in keys[i + 1:]:
                    ra, rb = boxes[a], boxes[b]
                    if tiles[a][0]["fill"] == tiles[b][0]["fill"] and beside(ra, rb) and find(a) != find(b):
                        parent[find(a)] = find(b)
        # a line's pieces side by side first, then the lines one under the other
        join(lambda ra, rb: abs(ra.y0 - rb.y0) <= 0.3 and abs(ra.y1 - rb.y1) <= 0.3 and
             (-0.3 <= rb.x0 - ra.x1 <= 0.3 or -0.3 <= ra.x0 - rb.x1 <= 0.3))
        join(lambda ra, rb: abs(ra.x0 - rb.x0) <= 0.6 and abs(ra.x1 - rb.x1) <= 0.6 and
             (-0.3 <= rb.y0 - ra.y1 <= 0.3 or -0.3 <= ra.y0 - rb.y1 <= 0.3))
        groups: dict[int, list[int]] = {}
        for i in range(len(tiles)):
            groups.setdefault(find(i), []).append(i)
        replaced: dict[str, RawDrawing] = {}  # first tile's id -> the stack as one fill
        tiles_of: dict[str, list[str]] = {}
        gone: set[str] = set()
        spans = [(Rect.of(s["bbox"]), s) for s in self.raw["spans"] if s["text"].strip()]
        for members in groups.values():
            if len(members) < 2:
                continue
            box = union_all(tiles[i][1] for i in members)
            if sum(tiles[i][1].w * tiles[i][1].h for i in members) < 0.97 * box.w * box.h or box.w < 0.25 * self.W:
                continue  # not one box (an L, a staircase of bars)
            inside = [s for r, s in spans if box.contains(r.cx, r.cy)]
            # (code: monospaced, or on a column grid in a proportional face, extract.column_grid)
            code = bool(inside) and all(font_info(s["font"]).family == "mono" or "columns" in s for s in inside)
            first = tiles[min(members)][0]
            frame = self.frame_of(box, first["fill"], drawings, partial=code)
            # (a stack is one panel when it is framed, or when what it holds is code: the rows of
            # a table with its fills stay cells)
            if frame is None and not code:
                continue
            # (its path the rectangle's two corners, as extract writes an 're': it was the four
            # numbers flat, which only an op-reading `box_outline` survived)
            stack: RawDrawing = {**first, "bbox": box.as_list(), "path": [("re", [[box.x0, box.y0], [box.x1, box.y1]])],
                                 "corners": {}}
            replaced[first["id"]] = stack
            tiles_of[first["id"]] = [tiles[i][0]["id"] for i in members]
            gone |= {tiles[i][0]["id"] for i in members}
            if frame:
                self.frames[first["id"]] = frame
                self.frame_ids |= set(frame.ids)
        out: list[RawDrawing] = []
        for d in drawings:
            if d["id"] in replaced:
                out.append(replaced[d["id"]])
            elif d["id"] not in gone:
                out.append(d)
        for d in out:
            r = Rect.of(d["bbox"])
            if d["id"] in self.frames or d["id"] in self.frame_ids or not (
                    d["type"] == "f" and set(d["items"]) <= set("relcq") and r.w >= 0.25 * self.W and r.h >= 3 and box_outline(d, r)):
                continue
            frame = self.frame_of(r, d["fill"], [o for o in out if o is not d and o["id"] not in self.frame_ids], partial=False)
            if frame:
                self.frames[d["id"]] = frame
                self.frame_ids |= set(frame.ids)
        self.bare_frames = self.rule_frames([d for d in out if d["id"] not in self.frame_ids], spans)
        self.bare_frames += self.lines_frames([d for d in out if d["id"] not in self.frame_ids], spans)
        return [d for d in out if d["id"] not in self.frame_ids], tiles_of

    def rule_frames(self, drawings: list[RawDrawing], spans: list[tuple[Rect, RawSpan]]) -> list[BareFrame]:
        """Rules closing a rectangle around code with nothing filled under them (listings'
        frame=single without a background: a rule piece per line on each side): the frames,
        their drawings taken into `self.frame_ids`. The sides become rule shapes and the frame
        a listing's panel; as figures, the side strips were pictures whose ends did not meet
        the top and bottom rules, which stayed in the background as page-wide hairlines."""
        found = [(d, self.thin_rule(d)) for d in drawings]
        rules = [(d, rule[2]) for d, rule in found if rule]
        if len(rules) < 4 or len(rules) > 400:
            return []  # (a chart's hundreds of ticks frame no code)
        parent = list(range(len(rules)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        boxes = [Rect.of(d["bbox"]).expand(0.6) for d, _ in rules]
        for i in range(len(rules)):
            for j in range(i + 1, len(rules)):
                if rules[i][1] == rules[j][1] and boxes[i].intersects(boxes[j]):
                    parent[find(i)] = find(j)
        groups: dict[int, list[RawDrawing]] = {}
        for i, (d, _) in enumerate(rules):
            groups.setdefault(find(i), []).append(d)

        def letters(ss: Iterable[RawSpan]) -> int:
            return sum(len(s["text"].strip()) for s in ss)
        out: list[BareFrame] = []
        for group in groups.values():
            box = union_all(Rect.of(d["bbox"]) for d in group)
            if len(group) < 4 or box.w < 0.25 * self.W or box.h < 6:
                continue
            inside = [s for r, s in spans if box.contains(r.cx, r.cy)]
            code = [s for s in inside if font_info(s["font"]).family == "mono" or "columns" in s]
            if not inside or letters(code) < 0.9 * letters(inside):
                continue  # (an \fbox around prose is a table's cell, see table_from)
            frame = self.frame_of(box, None, group, partial=False)
            if frame is None:
                continue
            out.append(BareFrame(bbox=box, frame=frame, id=group[0]["id"]))
            self.frame_ids |= set(frame.ids)
        return out

    def lines_frames(self, drawings: list[RawDrawing], spans: list[tuple[Rect, RawSpan]]) -> list[BareFrame]:
        """A listing's rule above and below it with nothing filled under them (fancyvrb's and
        minted's frame=lines, listings' frame=tb): the only two horizontal rules of their extent,
        a quarter of the page wide or more, nothing else ruled between them, code between them
        (`classify_tables.framed_listing`). Their frame is a listing's panel, the rules rule
        shapes, their drawings taken into `self.frame_ids`. As a table's rules (`table_hairlines`
        on a wide one, a narrow pair always) they made the code a table cut at its word gaps,
        or a picture."""
        extents: dict[tuple[int, int], list[RawDrawing]] = {}
        for d in drawings:
            rule = self.thin_rule(d)
            r = Rect.of(d["bbox"])
            if rule is not None and rule[0] == "h" and r.w >= 0.25 * self.W:
                extents.setdefault((round(r.x0), round(r.x1)), []).append(d)
        out: list[BareFrame] = []
        for pair in extents.values():
            if len(pair) != 2:
                continue  # (a table's head rule makes three)
            box = union_all(Rect.of(d["bbox"]) for d in pair)
            inside = [s for r, s in spans if box.contains(r.cx, r.cy)]
            if box.h < 6 or not framed_listing(box, inside):
                continue
            # (every other drawing asked: a rule across the box, a column's, is a table's)
            frame = self.frame_of(box, None, drawings, partial=True)
            if frame is None or frame.sides != "tb":
                continue
            out.append(BareFrame(bbox=box, frame=frame, id=pair[0]["id"]))
            self.frame_ids |= set(frame.ids)
        return out

    def analyse_graphics(self) -> None:
        graphics: list[Rect] = []
        rules: dict[tuple[int, int], list[Rule]] = {}
        self.analysed = True
        self.decorations = []
        self.decoration_paths = {}
        self.graphic_drawings = {}
        bar_ids: list[tuple[str, Rect]] = []
        self.graphic_paths = {}
        table_rules = self.table_hairlines()
        drawings, tiles_of = self.panel_frames()
        uprights = upright_strokes(drawings)
        for d in drawings:
            r = Rect.of(d["bbox"])
            if r.w * r.h >= 0.95 * self.W * self.H:
                continue  # page background
            fill_only = d["type"] == "f" and set(d["items"]) <= set("relcq")
            # (a fill its clip cuts is no panel: what shows of it is known by the clip's box only,
            # and its path's points lie past it: `extract._drawing`) - unless it is soft-masked, whose
            # box never says what shows and which render keeps only where its fill shows: pdftocairo
            # writes beamer's shadow on whole points clipped to pdfTeX's box, and it was a figure)
            panel =fill_only and r.w >= 0.25 * self.W and r.h >= 3 and (not d.get("clipped", False) or d["soft_mask"])
            if self.is_decoration(r) and not (panel and box_outline(d, r)) and d["id"] not in table_rules \
                    and not arrow_shaft(d, drawings) and not box_edge(r, uprights):
                self.decorations.append(r)
                self.decoration_paths.setdefault(tuple(r.as_list()), d)
                continue
            if panel and box_outline(d, r):
                self.panels.append(Panel(bbox=r, fill=d["fill"], id=d["id"], rounded="c" in d["items"],
                                         corners=d.get("corners", {}), opacity=d.get("fill_opacity", 1.0), image=False,
                                         frame=self.frames.get(d["id"]), tiles=tiles_of.get(d["id"], [])))
            # (a level rule: a stroked line, or a filled box as thin - ps2pdf paints dvips's rules
            # as image masks, `pdf.api.paints_its_box`, and a \frac's bar was then a figure)
            elif r.h <= 1.0 and (d["type"] == "s" and set(d["items"]) <= {"l"}
                                 or fill_only and d["items"] == "re" and r.w > 2 * r.h) \
                    and (r.w <= 3 * self.body or any(
                    abs(s["bbox"][2] - r.x0) <= 1 and s["bbox"][1] - 1 <= r.y0 <= s["bbox"][3]
                    and (extension_font(s["font"]) or "√" in s["text"])
                    for s in self.raw["spans"]) or self.typeset_fraction(r)):
                self.bars.append(r)  # fraction bars, radical overbars (long ones start at their radical sign)
                bar_ids.append((d["id"], r))
            else:
                graphics.append(r)
                self.graphic_drawings[d["id"]] = r
                self.graphic_paths.setdefault(tuple(r.as_list()), d)
                stroke_rule = d["type"] == "s" and r.h <= 1.0 and set(d["items"]) <= {"l"}
                # (booktabs rules are thin filled boxes: `rule_limit`)
                fill_rule = fill_only and r.h <= rule_limit(self.body) and r.w >= 20
                if stroke_rule or fill_rule:
                    rules.setdefault((round(r.x0), round(r.x1)), []).append(Rule(
                        rect=r, color=(d["fill"] if fill_rule else d["stroke"]) or "#000000",
                        weight=r.h if fill_rule else (d["width"] or 0.4)))
        for f in self.bare_frames:  # a listing's frame of rules: a panel with nothing filled
            self.panels.append(Panel(bbox=Rect.of(f.frame.box), fill=None, id=f.id, rounded=False,
                                     corners={}, opacity=1.0, image=False, frame=f.frame, tiles=[]))
        for p in [p for p in self.panels if self.legend_box(p.bbox, graphics)]:
            # A chart's legend box is part of the chart: as a panel, its swatches became bullets
            # of labels set on a native box, one per line, and the others were lost.
            self.panels.remove(p)
            graphics.append(p.bbox)
            self.graphic_drawings[p.id] = p.bbox
            self.graphic_paths.setdefault(tuple(p.bbox.as_list()), next(d for d in self.raw["drawings"] if d["id"] == p.id))
        # Strips thinner than a line of text, with no words on them, starting at one x, as thick
        # as each other and three or more (or two abutting), touching a graphic, are the bars of
        # a chart (xbar: one \addplot per series, a rectangle each): as panels they were cut off
        # the chart's picture and set on top of it. (Not a listing frame's top and bottom strip.)
        words = [Rect.of(s["bbox"]) for s in self.raw["spans"] if s["text"].strip()]
        thin = [p for p in self.panels if not p.image and p.bbox.h < 0.6 * self.body
                and not any(p.bbox.contains(w.cx, w.cy) for w in words)]
        series_bars: list[Panel] = []
        for p in thin:
            r = p.bbox
            mates = [q.bbox for q in thin if q is not p and abs(q.bbox.x0 - r.x0) <= 0.5 and abs(q.bbox.h - r.h) <= 0.3]
            series = len(mates) >= 2 or any(min(abs(q.y0 - r.y1), abs(r.y0 - q.y1)) <= r.h for q in mates)
            if series and any(r.expand(1.0).intersects(g) for g in graphics):
                series_bars.append(p)
        for p in series_bars:
            self.panels.remove(p)
            graphics.append(p.bbox)
            self.graphic_drawings[p.id] = p.bbox
            self.graphic_paths.setdefault(tuple(p.bbox.as_list()), next(d for d in self.raw["drawings"] if d["id"] == p.id))
        # A box of a footline or headline made of boxes side by side (author | title | date |
        # page): on the page's edge, as tall as the band and abutting a piece of it. Too narrow
        # to be theme artwork alone, it was a figure, and the date in it a label baked into the
        # background while the words of the boxes beside it were theme text.
        grown = True
        while grown:
            grown = False
            listed = {id(g) for g in graphics}  # (by identity: equal boxes of two drawings are two graphics)
            for i, r in [(i, r) for i, r in self.graphic_drawings.items() if id(r) in listed]:
                edge = r.y0 <= 1 or r.y1 >= self.H - 1
                if edge and r.h <= 0.1 * self.H and any(
                        abs(d.y0 - r.y0) <= 1 and abs(d.y1 - r.y1) <= 1 and (abs(d.x0 - r.x1) <= 1 or abs(r.x0 - d.x1) <= 1)
                        for d in self.decorations):
                    graphics.remove(r)
                    del self.graphic_drawings[i]
                    self.decorations.append(r)
                    grown = True
        # Two or more horizontal rules of equal extent frame a table: the whole span is one
        # figure (or a native table, see table_from). So does a lone one under a table's head
        # row (`head_rule`).
        self.table_rules = [part for g in rules.values() for part in stacked_boxes(g, uprights, words, self.body)
                            if len(part) >= 2 or head_rule(part[0].rect, self.raw["spans"])]
        # (a ruled algorithm float's rules, under half the page wide - an algorithm in a column -
        # frame pseudocode, no table: hairlines as a wide one's are (`is_decoration`), its words
        # text. As a table's, its span was one picture: narrow.pdf's algorithm 0 of 74 native)
        for group in [g for g in self.table_rules if self.frames_pseudocode(g)]:
            self.table_rules.remove(group)
            for rule in group:
                graphics = [g for g in graphics if g is not rule.rect]
                for i in [i for i, r in self.graphic_drawings.items() if r is rule.rect]:
                    del self.graphic_drawings[i]
                self.decorations.append(rule.rect)
        for group in self.table_rules:
            graphics.append(union_all(r.rect for r in group))
        # A short stroke touching other graphics is an arrow shaft or a tick, not a fraction bar.
        touching = [b for b in self.bars if any(b.expand(1.5).intersects(g) for g in graphics)]
        self.bars = [b for b in self.bars if b not in touching]
        graphics += touching
        # A structural formula's bonds and their atoms are one picture, as a TikZ figure's lines
        # and labels are (`chemical_bonds`).
        strokes = {d["id"] for d in drawings if d["type"] == "s"}
        lines = [r for i, r in self.graphic_drawings.items() if i in strokes]
        bonds, self.formulas = chemical_bonds(self.bars, self.raw["spans"], lines, self.body)
        self.bars = [b for b in self.bars if not any(b is o for o in bonds)]
        graphics += bonds + self.formulas
        touching += bonds
        self.graphic_drawings.update((i, r) for i, r in bar_ids if any(r is t for t in touching))
        rasters: list[Rect] = []
        for im in self.raw["images"]:
            r = Rect.of(im["bbox"])
            if r.w * r.h >= 0.95 * self.W * self.H:
                # The page's ground (render.PAGE_GROUND: a \usebackgroundtemplate picture, a shaded
                # background canvas), as a page-covering drawing is: as a decoration it held every
                # line, and each one under 0.78 of the body size (\scriptsize, a title page's
                # \institute at 7.97 pt of 10.91) was theme text baked into the background.
                continue
            if small_image(r, self.body):
                self.small_images.append((im, r))  # bullets, block shadows
            elif self.is_decoration(r):
                self.decorations.append(r)  # sidebar/header shading
            elif r.w >= 0.6 * self.W and any(r.contains(w.cx, w.cy) for w in words):
                # A wide picture with words set on it (a banner, a title page's photo) is their
                # ground, as a panel is: the words stay native over it in the background. One
                # with none is a picture like any other: as a panel nothing emitted it, and a
                # \includegraphics at 0.8\textwidth (245 pt of 363) was baked into the
                # background, its file lost.
                self.panels.append(Panel(bbox=r, fill=None, id=im["id"], rounded=False,
                                         corners={}, opacity=1.0, image=True, frame=None, tiles=[]))
            else:
                graphics.append(r)
                rasters.append(r)
        # Glyphs of symbol fonts (Creative Commons badges, FontAwesome) are artwork - but not the
        # deck's furniture: a background texture of icons (concrete's cgauss, 164 FontAwesome
        # glyphs at 16.9 pt in #3d553d on #364d36 under every frame, `texture_glyphs`) is the
        # layout's, and as artwork it joined into one figure over the whole page that held the
        # frame's title and list.
        graphics += [Rect.of(s["bbox"]) for s in self.raw["spans"] if font_info(s["font"]).family == "icon"
                     and s["id"] not in self.furniture]
        self.graphics = graphics
        self._artwork = None  # see artwork_of
        # Two pictures each a figure's size (`PICTURE_MIN_PT`) join only where they touch (an
        # image sliced into tiles): a 2x2 grid of \includegraphics, its rows 1.0 pt apart, was
        # two pictures of a column each and lost the authors' files. Through a drawing or a
        # label between them they still join.
        apart = [any(g is r for r in rasters) and max(g.w, g.h) >= PICTURE_MIN_PT for g in graphics]
        self.regions = cluster_apart(graphics, 3.0, apart, PHOTO_TOUCH) if graphics else []
        # (a raster joined to drawings - a pgfplots heatmap's axes, a TikZ node's icon an arrow
        # leaves 3.3 pt from, its label=below under it - is a figure of both, labels and all)
        drawn = [g for g in graphics if not any(g is r for r in rasters)]  # (by identity, as above)
        self.photo_regions = [reg for reg in self.regions if any(reg.contains_rect(r, tol=0.01) for r in rasters)
                              and not any(reg.contains_rect(g, tol=0.01) for g in drawn)]
        self.raster_regions = [reg for reg in self.regions if any(reg.contains_rect(r, tol=0.01) for r in rasters)
                               and not any(reg.expand(PHOTO_CLEAR_EM * self.body).intersects(g) for g in drawn)]
        self.title_bridges = []  # see axis_titles
        self.column_bridges = []  # see axis_label_column

    def legend_box(self, box: Rect, graphics: list[Rect]) -> bool:
        """A box holding a row of key marks, each right before its label ("[■] EMEA  [■] Americas"):
        a legend. (A list's bullets stand one above the other, and the first items of two
        columns side by side are a column apart.)"""
        spans = [Rect.of(s["bbox"]) for s in self.raw["spans"] if s["text"].strip()]
        marks = [g for g in graphics if box.contains_rect(g, tol=0.5) and max(g.w, g.h) <= 15 and
                 any(0 <= s.x0 - g.x1 <= 12 and s.y0 < g.cy < s.y1 for s in spans)]
        return any(a is not b and abs(a.cy - b.cy) <= 1 and 0 < b.x0 - a.x1 <= 100 for a in marks for b in marks)

    def lone_icon(self, r: Rect, regions: list[Rect]) -> bool:
        """A figure region that is icon-font glyphs alone, no other graphic within 0.8 em of it:
        a `\\faDatabase` set on a line of its own over a card's `\\textbf{Storage}`, a character
        of the text, which labels nothing (`assign_reasons`) and centres the lines under it as a
        picture does (`centred_under_figure`). (Three such cards side by side, talk2 p5: each
        heading's font box 6.94 pt under its icon, within 0.8 em, became the icon's figure label,
        the heading baked into a picture with it. Icons in a TikZ diagram are near its strokes.)"""
        glyphs = [s.rect for s in self.spans_by_id.values() if s.info.family == "icon"]
        held = [g for g in self.graphics if r.contains_rect(g, tol=0.5)]
        return bool(held) and all(any(i.contains_rect(g, tol=0.5) for i in glyphs) for g in held) and \
            not any(o is not r and o.distance(r) <= 0.8 * self.body for o in regions)

    def band_ornament(self, r: Rect) -> bool:
        """A small graphic in the header or footer band (navigation symbols, a title's accent
        bar): theme furniture that stays in the background and joins nothing into a figure."""
        return (r.y1 <= 0.15 * self.H or r.y0 >= 0.88 * self.H) and max(r.w, r.h) < 25

    def artwork_of(self, r: Rect) -> PathKey | None:
        """The smallest filled piece of theme artwork (a decoration: corner square, sidebar,
        band; or a small box in the header or footer band, a \\logo's) the rect's centre is on,
        as its box. (Not strokes: a zoomed plot's lines reaching off the page are decorations
        too, and cross the title.) A logo of words in the corner beside the last line of a
        references frame was a hole at that line's end, and the box wider than the entries."""
        if not self.analysed:
            return None  # (lines built before the graphics were looked at)
        artwork = self._artwork
        if artwork is None:
            decor = {tuple(d.as_list()) for d in self.decorations}

            def ornament(d: RawDrawing) -> bool:
                return d["id"] in self.graphic_drawings and self.band_ornament(self.graphic_drawings[d["id"]])
            # (a logo's box holds its words; navigation symbols drawn over a footnote do not)
            # (Only boxes, `fills_its_box`: a slope is no edge between texts. trigon's grey triangle
            # took a list's ▶ above it apart from the item's words beyond its box, as two lines,
            # and its '0' from '.01' at its box's edge: 'λ = 0' and '.01.')
            # (Whether it fills its box is asked last: it flattens the path, and a scatter plot's
            # 10,000 marks, none of them artwork, took 3.3 s there.)
            artwork = [(Rect.of(d["bbox"]), tuple(Rect.of(d["bbox"]).as_list()) not in decor)
                       for d in self.raw["drawings"] if "f" in d["type"] and d.get("fill")
                       and (tuple(Rect.of(d["bbox"]).as_list()) in decor or ornament(d)) and fills_its_box(d)]
            self._artwork = artwork
        on = [d for d, whole in artwork if (d.contains_rect(r, tol=0.5) if whole else d.contains(r.cx, r.cy))]
        return tuple(min(on, key=lambda d: d.w * d.h).as_list()) if on else None

    def artwork_at(self, d: Rect, x: float, y: float) -> bool:
        """Whether decoration `d` paints (x, y): within its box and, for a filled path, within the
        path (`fill_paints`)."""
        path = self.decoration_paths.get(tuple(d.as_list()))
        return d.contains(x, y) and (path is None or fill_paints(path, x, y))

    def on_edge_artwork(self, r: Rect) -> bool:
        """The rect's centre is on theme artwork along an edge: a sidebar, a header or footer band,
        a corner box, a panel touching an edge. Not on artwork the frame's text area lies on
        (`text_ground`)."""
        edge_panels = [p.bbox for p in self.panels
                       if p.bbox.x0 <= 1 or p.bbox.y0 <= 1 or p.bbox.x1 >= self.W - 1 or p.bbox.y1 >= self.H - 1]
        return any(d.contains(r.cx, r.cy) and not self.text_ground(d) for d in edge_panels) or \
            any(self.artwork_at(d, r.cx, r.cy) and not self.text_ground(d) for d in self.decorations)

    def text_ground(self, d: Rect) -> bool:
        """Artwork under the frame's text area, not along its edge: over half the page and under
        its middle. A 4:3 \\usebackgroundtemplate picture on a 16:9 page (340 x 255 pt of 454 x
        255, 75%) touches three edges and is no page ground (`PAGE_GROUND`), and every line on it
        under 0.78 of the body size (a \\scriptsize source line) was baked into the background as
        theme text (variations-6). Sidebars and header and footer bands hold neither."""
        return d.w * d.h > 0.5 * self.W * self.H and d.contains(0.5 * self.W, 0.5 * self.H)

    def panel_of(self, r: Rect) -> int | None:
        """Innermost panel containing the rect's centre. A translucent fill is a highlight laid
        over text, not a container."""
        best: int | None = None
        for i, p in enumerate(self.panels):
            if p.bbox.contains(r.cx, r.cy) and p.opacity >= 0.99 and (best is None or p.bbox.w * p.bbox.h <
                                                                       self.panels[best].bbox.w * self.panels[best].bbox.h):
                best = i
        return best

    def shapes(self, lines: list[Line], elements: list[Element]) -> list[ShapeElement]:
        """Filled panels (beamer blocks and the like) that can become native shapes.

        Only panels that are pure content containers qualify: not touching the page edge
        (those are theme bars, better left in the background like a layout), opaque, and
        with nothing on top that stays in the background (it would be hidden under the
        shape). The render stage additionally checks the panel really shows its fill colour."""
        used = {sid for e in elements for sid in e["spans"]}
        leftovers = [s.rect for l in lines for s in l.spans if s.id not in used]
        figures = [Rect.of(e["bbox"]) for e in elements if e["kind"] in ("image", "table", "diagram") and not e.get("overlay")]
        figures += [self.graphic_drawings[i] for e in elements for i in drawings_of(e)]
        figures += [Rect.of(b["bbox"]) for e in elements if e["kind"] == "text"
                    for p in e["paragraphs"] for b in [p["bullet"]] if b and b.get("patch")]
        loose = [g for g in self.graphics if not any(f.expand(0.5).contains_rect(g, tol=0.5) for f in figures)]
        # Strokes drawn after a panel that reach onto it (a matrix's quadrant dividers on the
        # panels' shared edges, an axis along their bottom): they stay in the background, and a
        # native panel over it hid them, halfway or whole.
        # (Hairlines that long count as theme decoration: any stroke not in a picture counts, but
        # not one that leaves the background with the text - an underline, a fraction bar.)
        order = {d["id"]: i for i, d in enumerate(self.raw["drawings"])}
        with_text = {tuple(s) for e in elements if e["kind"] == "text" for s in e.get("strokes", [])}
        strokes = [(i, Rect.of(d["bbox"]).expand((d["width"] or 0.4) / 2)) for i, d in enumerate(self.raw["drawings"])
                   if d["type"] == "s" and d["id"] not in self.decor_ids and d["id"] not in self.frame_ids
                   and tuple(Rect.of(d["bbox"]).as_list()) not in with_text
                   and not any(f.expand(0.5).contains_rect(Rect.of(d["bbox"]), tol=0.5) for f in figures)]
        bullet_images = {b["image"] for e in elements if e["kind"] == "text"
                         for p in e["paragraphs"] for b in [p["bullet"]] if b is not None and b["kind"] == "image"}
        words = [Rect.of(s["bbox"]) for s in self.raw["spans"] if s["text"].strip()]
        # A solid rule inside a panel (a block's footnote rule) is a rule shape over the panels;
        # render takes it from the background with the panel.
        inner_rules: list[int] = []  # (drawing indices)
        out: list[ShapeElement] = []
        for p in sorted(self.panels, key=lambda p: -p.bbox.w * p.bbox.h):
            r = p.bbox
            frame = p.frame
            # A translucent fill over text (a highlight behind list items) is a translucent
            # shape under the text it covers, grouped with it.
            covered = Counter(self.line_owner[id(l)][0] for l in lines if id(l) in self.line_owner and l.rect.intersects(r))
            if not p.image and not p.fill and frame is not None and not any(
                    Rect.of(e["bbox"]).expand(0.5).contains_rect(r, tol=0.5) for e in elements if e["kind"] in ("image", "table", "diagram")):
                k = len(out)
                bare: list[ShapeElement] = [
                    {"id": f"p{self.raw['index']}s{k}r{i}", "kind": "shape", "role": "rule", "bbox": rule,
                     "fill": frame.color, "shape": "RECTANGLE", "flip": False, "radius": 0.0,
                     "drawing": p.id, "spans": []} for i, rule in enumerate(frame.rules)]
                out += bare
                continue
            if p.image or not p.fill or (p.opacity < 0.99 and not covered):
                continue
            if r.x0 <= 1 or r.y0 <= 1 or r.x1 >= self.W - 1 or r.y1 >= self.H - 1:
                continue
            if any(Rect.of(e["bbox"]).expand(0.5).contains_rect(r, tol=0.5) for e in elements
                   if e["kind"] in ("image", "table", "diagram") and not e.get("overlay")):
                continue  # already part of a picture
            inner = r.expand(-0.5)
            if any(inner.intersects(x) for x in leftovers):
                continue
            if any(overlap(inner, g) > 0.9 * max(g.w * g.h, 1e-6) for g in loose):
                continue  # graphics mostly on the panel (edge decorations like shadows are fine)
            after = [k for k, band in strokes if p.id in order and k > order[p.id] and overlap(r, band) > 0.01]
            # (A rule drawn inside the panel, clear of its edges, hides nothing as a rule shape over
            # it: a block holding a \footnote, its rule 136 pt long 18.9 pt into the body, lost
            # its body panel to the veto meant for strokes on panels' edges.)
            within = [k for k in after if not self.raw["drawings"][k].get("dash")
                      and inner_rule(self.raw["drawings"][k], r, words)]
            if len(within) < len(after):
                continue
            # A translucent fill with a fill drawn after it on it (the 60% white veil of an
            # \includegraphics[draft] box under a block set over it) stays in the background: as a
            # highlight it is grouped with its words, over the picture holding what the PDF draws
            # over it, and washed that out (real_africa-remote-sens-30 slides 2 and 43: the red
            # block pink down to the veil's edge).
            if p.opacity < 0.99 and p.id in order and any(
                    k > order[p.id] and d["type"] == "f" and d["id"] not in self.decor_ids and overlap(inner, Rect.of(d["bbox"])) > 0.01
                    for k, d in enumerate(self.raw["drawings"])):
                continue
            if any(inner.contains_rect(ir, tol=0) and im["id"] not in bullet_images for im, ir in self.small_images):
                continue
            corners = set(p.corners)
            kind: ShapeKind
            if not corners:
                kind, flip = "RECTANGLE", False
            elif corners == {"tl", "tr"}:
                kind, flip = "ROUND_2_SAME_RECTANGLE", False
            elif corners == {"bl", "br"}:
                kind, flip = "ROUND_2_SAME_RECTANGLE", True  # same shape rotated 180°
            else:
                kind, flip = "ROUND_RECTANGLE", False
            if any(o["bbox"] == r.as_list() and o["fill"] == p.fill for o in out):
                continue  # the same panel painted twice (a tcolorbox's title tab)
            panel: ShapeElement = {"id": f"p{self.raw['index']}s{len(out)}", "kind": "shape", "role": "panel",
                                   "bbox": r.as_list(), "fill": p.fill, "shape": kind, "flip": flip,
                                   "radius": max(p.corners.values(), default=0.0), "drawing": p.id, "spans": []}
            out.append(panel)
            inner_rules += [k for k in within if k not in inner_rules]
            if len(p.tiles) > 1:  # (a listing's per-line bands, painted as this one fill)
                panel["tiles"] = p.tiles
            if frame and len(frame.sides) == 4:
                panel["bbox"] = frame.box
                panel["outline"] = {"color": frame.color, "width": frame.width}
                panel["frame_drawings"] = frame.ids
            elif frame:  # listings' frame=lines, leftline...: the sides drawn are rules over the panel
                panel["frame_drawings"] = frame.ids
                sides: list[ShapeElement] = [
                    {"id": f"{panel['id']}r{k}", "kind": "shape", "role": "rule", "bbox": rule,
                     "fill": frame.color, "shape": "RECTANGLE", "flip": False, "radius": 0.0,
                     "drawing": p.id, "spans": []} for k, rule in enumerate(frame.rules)]
                out += sides
            if p.opacity < 0.99:
                last = out[-1]
                last["role"] = "highlight"
                last["opacity"] = round(p.opacity, 3)
                last["anchor"] = covered.most_common(1)[0][0]
        for k in inner_rules:
            d = self.raw["drawings"][k]
            rule, half = Rect.of(d["bbox"]), (d["width"] or 0.4) / 2
            band = Rect(rule.x0, rule.cy - half, rule.x1, rule.cy + half) if rule.w >= rule.h \
                else Rect(rule.cx - half, rule.y0, rule.cx + half, rule.y1)
            out.append({"id": f"p{self.raw['index']}s{len(out)}r", "kind": "shape", "role": "rule",
                        "bbox": [round(v, 2) for v in band.as_list()], "fill": d["stroke"] or "#000000",
                        "shape": "RECTANGLE", "flip": False, "radius": 0.0, "drawing": d["id"], "spans": []})
        out = self.framed_panels(out)
        # Element order is z-order. Panels go biggest first (a container under what it holds), but
        # two painted on the same box are stacked as the PDF draws them: a #fafafa frame background
        # painted over a white one 0.02 pt smaller came out under it, and the white one covered
        # the page ground (real_slide-20250221, slides 8, 12, 14, 21, 25). (A sort of all panels
        # by draw order reordered 14 slides of the built decks: soft-masked block shadows and
        # title bars carry draw indices that do not say what is seen.)
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                da, db = a.get("drawing"), b.get("drawing")
                if a["role"] == b["role"] == "panel" and da in order and db in order and order[db] < order[da] \
                        and all(abs(p - q) <= 0.5 for p, q in zip(a["bbox"], b["bbox"])):
                    out[i], out[j] = b, a
        return out

    @staticmethod
    def framed_panels(shapes: list[ShapeElement]) -> list[ShapeElement]:
        """A panel painted over a slightly larger one of another colour, inset by the same few
        tenths of a point on every side, is framed by it: tcolorbox (and themes like it) paints
        the frame colour's box and the interior over it. The inner panel becomes one shape with
        that outline, on the frame's centre line; the outer one, which shows only as that ring,
        is no shape of its own (as one it failed render's fill check and the frame was lost)."""
        out = list(shapes)
        for inner in shapes:
            if inner.get("outline") or inner.get("opacity") or inner not in out:
                continue
            ix0, iy0, ix1, iy1 = inner["bbox"]
            for outer in out:
                if outer is inner or outer.get("outline") or outer.get("opacity") or outer["fill"] == inner["fill"]:
                    continue
                ox0, oy0, ox1, oy1 = outer["bbox"]
                insets = (ix0 - ox0, iy0 - oy0, ox1 - ix1, oy1 - iy1)
                if not (0.1 <= min(insets) and max(insets) <= FRAME_RULE_PT and max(insets) - min(insets) <= 0.3):
                    continue
                w = sum(insets) / 4
                color = outer["fill"]
                if color is None:
                    continue  # (never: every panel here is filled)
                inner["bbox"] = [round(ox0 + w / 2, 2), round(oy0 + w / 2, 2), round(ox1 - w / 2, 2), round(oy1 - w / 2, 2)]
                inner["outline"] = {"color": color, "width": round(w, 2)}
                inner["radius"] = round(max(outer["radius"] - w / 2, inner["radius"]) if outer["radius"] else inner["radius"], 2)
                inner["shape"] = outer["shape"] if outer["shape"] != "RECTANGLE" else inner["shape"]
                inner["frame_drawings"] = [d for d in [outer.get("drawing")] if d is not None]
                out.remove(outer)
                break
        return out

    def blocks(self, shapes: list[ShapeElement]) -> None:
        """Beamer blocks: a title bar panel directly above a body panel of the same width get a
        common `block` number; the body gets the title bar's box (`title_bar`), and emit lays
        it under the whole block so that no gap can open between the two when the block is
        resized. Theme pictures that belong to the block are listed for the render stage to
        paint out of the background: the gradient strip between title bar and body (`strips`)
        and the soft shadow pieces right of and below the block (`shadow`, which emit turns
        into a native drop shadow)."""
        k = 0
        for head in sorted(shapes, key=lambda s: s["bbox"][1]):
            for body in shapes:
                if body is head or "block" in body or "block" in head or "opacity" in body or "opacity" in head \
                        or "rule" in (body.get("role"), head.get("role")):
                    continue
                hx0, hy0, hx1, hy1 = head["bbox"]
                bx0, by0, bx1, by1 = body["bbox"]
                # Title page boxes overlap the two parts by a few points.
                if abs(hx0 - bx0) <= 1.5 and abs(hx1 - bx1) <= 1.5 and by0 - hy1 <= 3.5 and by0 >= max(hy0 + 1, hy1 - 4):
                    head["block"] = k
                    body["block"] = k
                    body["title_bar"] = head["bbox"]
                    body["strips"] = [im["bbox"] for im in self.raw["images"]
                                      if im["bbox"][3] - im["bbox"][1] <= 6 and hy1 - 3 <= (im["bbox"][1] + im["bbox"][3]) / 2 <= by0 + 3
                                      and im["bbox"][2] - im["bbox"][0] >= 0.9 * (bx1 - bx0)
                                      and im["bbox"][0] >= bx0 - 2 and im["bbox"][2] <= bx1 + 2]
                    k += 1
                    break
        # Another block's shadow is no panel a shadow could fall onto: the soft-masked black
        # rectangle of the left of two blocks side by side (Madrid's columns) reaches 4.7 pt
        # under the right block's body, which then got no shadow and kept its black rectangle
        # (and its title's strip) in the background under the native panels.
        masked = {d["id"] for d in self.raw["drawings"] if d["soft_mask"]}
        for el in shapes:
            if el.get("block") is not None and "title_bar" not in el:
                continue  # title bars: the body carries the block's shadow
            x0, y0, x1, y1 = el["bbox"]
            title_bar = el.get("title_bar")
            if title_bar:
                y0 = title_bar[1]
            outer = Rect(x0 - 1.5, y0 - 1.5, x1 + 8, y1 + 8)
            inner = Rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1)
            pieces = [Rect.of(im["bbox"]) for im in self.raw["images"]
                      if outer.contains_rect(Rect.of(im["bbox"]), tol=0) and not inner.contains_rect(Rect.of(im["bbox"]), tol=0)
                      and im["bbox"] not in el.get("strips", [])]
            right = [r.x1 - x1 for r in pieces if r.x1 > x1 + 2]
            below = [r.y1 - y1 for r in pieces if r.y1 > y1 + 2]
            under = Rect(x0 + 2, y1 + 0.5, x1 + 2, y1 + 3)  # a shadow never falls onto another panel
            if right and below and all(r.x0 >= x0 - 1.5 and r.y0 >= y0 - 1.5 for r in pieces) \
                    and not any(o is not el and o.get("drawing") not in masked and Rect.of(o["bbox"]).intersects(under)
                                and not outer.contains_rect(Rect.of(o["bbox"]), tol=0.5)  # the shadow's own black geometry
                                for o in shapes):
                # Image boxes are rounded outwards to whole points: 4.07 ... 4.51 for a 4 pt shadow.
                el["shadow"] = {"size": float(max(1, math.floor(min(max(right), max(below)) + 0.25))),
                                "pieces": [r.as_list() for r in pieces]}
