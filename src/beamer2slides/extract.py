"""Stage 1: dump each PDF page's text spans, images, drawings and links (raw.json)."""

import dataclasses
import difflib
import math
import re
import statistics
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

import numpy as np

from . import bidi, type3
from .cjk_glue import CJK_GLUE, boundary, chinese_or_japanese, in_glue
from .classify_model import ACCENTS, extension_font
from .fonts import font_info
from .pdf import NO_OBJECT, OBJ_IMAGE, OBJ_PATH, OBJ_SHADING, Char, Document, Page, PdfDocument, PdfError, char_box
from .pdf.api import Drawing, DrawingItem, Link, box_union, clip_cuts, clipped_box, fill_drawing, font_metrics, stretch_across
from .pdf.printed import FRAMES, MARK
from .raw_types import (
    DrawingType, PathItem, RawColor, RawDoc, RawDrawing, RawImage, RawLink, RawMark, RawPage, RawSpan, RawWidget,
)
from .typing_compat import assert_never

LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
                           "ﬅ": "st", "ﬆ": "st"})


def _r(values: Iterable[float], nd: int) -> list[float]:
    return [round(float(v), nd) for v in values]


def _hex(rgb: tuple[float, float, float] | None) -> RawColor | None:
    if rgb is None:
        return None
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02x}" for c in rgb[:3])


Point = tuple[float, float]
Box = tuple[float, float, float, float]


def _xy(v: object) -> Point:
    """A path item's point (a pair of numbers, as the backend gives it: a tuple or a list)."""
    if isinstance(v, (tuple, list)) and len(v) == 2:
        x, y = v
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            return x, y
    raise ValueError(f"not a point: {v!r}")


def _box4(v: object) -> Box:
    """A "re" item's rectangle (x0, y0, x1, y1)."""
    if isinstance(v, (tuple, list)) and len(v) == 4:
        x0, y0, x1, y1 = v
        if isinstance(x0, (int, float)) and isinstance(y0, (int, float)) \
                and isinstance(x1, (int, float)) and isinstance(y1, (int, float)):
            return x0, y0, x1, y1
    raise ValueError(f"not a rectangle: {v!r}")


def _quad(v: object) -> tuple[Point, Point, Point, Point]:
    """A "qu" item's corners in drawing order: ul, ll, lr, ur."""
    if isinstance(v, (tuple, list)) and len(v) == 4:
        p0, p1, p2, p3 = v
        return _xy(p0), _xy(p1), _xy(p2), _xy(p3)
    raise ValueError(f"not a quad: {v!r}")


def _points(item: Sequence[object]) -> list[list[float]]:
    op = item[0]
    if op == "re":
        x0, y0, x1, y1 = _box4(item[1])
        return [[x0, y0], [x1, y1]]
    if op == "qu":
        p0, p1, p2, p3 = _quad(item[1])
        return [list(p) for p in (p0, p3, p2, p1)]  # ul, ur, lr, ll
    return [list(_xy(p)) for p in item[1:]]


PATH_ITEMS = 20  # a drawing of more pieces has no path in raw.json


def _path(d: Drawing) -> list[PathItem] | None:
    """Path geometry for small drawings (diagram nodes, lines, arrow tips): [op, [[x, y], ...]]."""
    if len(d["items"]) > PATH_ITEMS:
        return None
    return [(item[0], [[round(x, 2), round(y, 2)] for x, y in _points(item)]) for item in d["items"]]


def _rounded_corners(d: Drawing) -> dict[str, float]:
    """Which bbox corners of a path are drawn with a curve, and the curve's radius."""
    x0, y0, x1, y1 = d["rect"]
    corners: dict[str, float] = {}
    for item in d["items"]:
        if item[0] != "c":
            continue
        p1, p4 = item[1], item[4]
        mx, my = (p1[0] + p4[0]) / 2, (p1[1] + p4[1]) / 2
        key = ("t" if my < (y0 + y1) / 2 else "b") + ("l" if mx < (x0 + x1) / 2 else "r")
        corners[key] = round(max(abs(p4[0] - p1[0]), abs(p4[1] - p1[1])), 2)
    return corners


def _label(label: str | None, index: int) -> str:
    label = label or str(index + 1)
    if label.startswith("<FEFF") and label.endswith(">"):  # raw UTF-16BE hex string
        try:
            label = bytes.fromhex(label[5:-1]).decode("utf-16-be")
        except ValueError:
            pass
    return label


# Gaps between glyphs on a line, in ems of the following glyph. TeX output has no space
# characters: word spaces are pen moves. A small move (thin math spaces) becomes a space inside
# the span; a word space ends the span (classify groups words by geometry).
JOIN_GAP = 0.15
WORD_GAP = 0.3
NEW_LINE_GAP = 1.0
BACK_GAP = -0.6
SAME_BASELINE = 0.05
NEW_BASELINE = 0.8
DROPPED_LINE = 0.5  # ems down, with the pen moved back: a new line (see `spans`)
# A glyph of one style half an em above or below the pen with the pen moved forward is a script of
# another level: mhchem's \ce{SO4^2-} sets its charge after the subscript, 6.06 pt (0.76 em of the
# 7.97 pt script) above it with the pen 0.06 em on, under NEW_BASELINE, and '42-' was one subscript
# span with the raised glyphs left in the background. TeX's raised or lowered letters of one size
# step less (\TeX's E 0.22 em, an accent over a capital 0.25 em, set with the pen moved back).
SCRIPT_STEP = 0.5
# In a monospaced face a space is a whole advance (0.525 em in CMTT), and listings' default
# columns=fixed spreads each token's glyphs over a basewidth grid wider than that advance: the
# pen moves between two tokens with no space between them ("self" ",", "llama" "-") reach 0.2-0.42
# advances, over JOIN_GAP, while a real space is 1.0 (flexible, verbatim) to 1.6 (fixed). Measured
# on the hunt's listings (r1_ml_v1, r2_code_v1/v4, r4_control_d1): nothing lies between 0.45 and 0.95.
MONO_JOIN_GAP = 0.5  # in advances of the glyph before
# A glyph of another size set back into the glyph before it: \LaTeX's raised small A, kerned
# -0.36 em into the L (-0.49 em of the A's own size), and the T kerned -0.15 em into the A. The
# word on each side of such a kern is a span of its own, as every word is where TeX's space is
# wider than WORD_GAP (LM's 0.333 em). Libertine, Biolinum, Palatino and Times set 0.25 em spaces
# (Noto Sans 0.26), which a span joins: 'Les diapositives L' + 'A' + 'TEX sont difficiles à
# éditer', and the logo's hole (glyphs set over each other, `graphic_holes`; a word kerned into
# a hole, `Line.add_holes`) took both spans and with them the whole line as one picture.
KERNED_BACK = 0.1  # em of the glyph's own size


def _mono(font: str) -> bool:
    return font_info(font).family == "mono"


# A narrow space TeX sets between two glyphs of one font (a KPI's '18 mo' at 26 pt: 0.14 em; a
# French « guillemet's thin space: 0.12 em) is below JOIN_GAP. Such a gap is a space when the
# glyphs on both sides of it touch their neighbours: a kern or an italic correction is no wider
# than 0.1 em, and letterspaced glyphs (\textls, small caps tracked by microtype) are
# apart all along the word.
NARROW_GAP = 0.11
TOUCHING = 0.06
# Letterspacing (\textls, soul's \so, fontspec LetterSpace): the glyphs of each word stand apart
# by the same tracking (0.1 - 0.3 em), a word gap is that plus a space. With JOIN_GAP and
# WORD_GAP alone every tracked letter gap became a space ('S PA C E D', 'l e s s i s m o r e')
# and the words' own gaps were lost among them. `tracked_gaps` finds such stretches.
TRACK_MIN, TRACK_MAX = 0.08, 0.28
TRACK_BAND = 0.06     # em around the stretch's tracking
TRACK_WORD = 0.15     # em past the tracking that makes a word gap
TRACK_LETTERS = 4     # tracked gaps between letters a stretch needs at least
# Slides has no letter spacing. Joined, 'S P A C E D' (\textls[200], 0.2 em) came out 'SPACED':
# the tracking was gone. Its own space is 0.19 em in Lato and 0.24 in PT Serif at the calibrated
# sizes (calibration/advances.json; the fonts' no-break space is a space's width, not yet probed
# on Slides' renderer), so a stretch tracked by
# this much or more has a no-break space between its letters - nearer the PDF's gaps than none,
# and no line breaks inside its words - and a word gap of a no-break space and a space (the PDF's
# is the tracking plus a space). Tighter tracking (microtype's small caps, 0.11 em) stays joined.
TRACK_SPACED = 0.14
# Tight tracking: text set with negative letterspacing moves its word gaps down by as much. A
# journal article's figure caption placed as a picture (real_pnuc s17, DejaVu Sans at 4.2 pt) has
# every glyph 0.056 em into the one before and word gaps of 0.10 - 0.17 em, under JOIN_GAP: the
# words ran together ('Hazardratios (HRs)forrespiratory'). On such a line a gap is read against
# its stretch's tracking (`tight_tracking`): its letters stood up to 0.11 em past it (an en dash
# before a letter), its word spaces 0.15 em and more. Over the corpus and the built decks every
# other stretch of TIGHT_GAPS glyph gaps or more has its median within 0.01 em of touching
# (kerns are pairs, not lines).
TIGHT = -0.03       # em: a line whose median glyph gap is this far below touching is tracked tight
TIGHT_GAPS = 8      # gaps in text fonts a line needs for its median to say so
TIGHT_OWN = 4       # gaps a stretch of one font on such a line needs to say its own tracking
TIGHT_JOIN = 0.13   # em past the tracking: a word space on a tight line
LETTER_SPACE = " "


def _gaps(chars: list[Char]) -> list[float | None]:
    """For each character, the pen move from the glyph before it in ems, None where it starts
    another line or another font, size or colour."""
    out: list[float | None] = [None]
    for prev, ch in zip(chars, chars[1:]):
        if ch.dir != prev.dir or combining_mark(ch.c) or combining_mark(prev.c) or (ch.font, round(ch.size, 3), ch.color) != (prev.font, round(prev.size, 3), prev.color):
            out.append(None)
            continue
        ux, uy = ch.dir
        px, py = prev.origin[0] + prev.dir[0] * prev.advance, prev.origin[1] + prev.dir[1] * prev.advance
        size = max(ch.size, 0.01)
        gap = ((ch.origin[0] - px) * ux + (ch.origin[1] - py) * uy) / size
        offset = abs((ch.origin[0] - px) * uy - (ch.origin[1] - py) * ux) / size
        out.append(gap if offset < SAME_BASELINE and BACK_GAP < gap < NEW_LINE_GAP else None)
    return out


def tracked_gaps(chars: list[Char], tracks: dict[int, float]) -> dict[int, bool]:
    """Letterspaced stretches: character index -> True where the gap before it is a word gap,
    False where it is the tracking between two letters of a word (never a word space). A stretch is a
    run of glyphs in one font on one line none of which touch (each gap at least TRACK_MIN): the
    tracking (within TRACK_BAND of the median), a kern off it, or a word gap (TRACK_WORD more),
    with at least TRACK_LETTERS tracked gaps between letters. In ordinary words the glyphs touch
    and only word spaces stand apart. Math and monospaced glyphs are left alone. `tracks` gets
    each index's stretch tracking (em)."""
    gaps = _gaps(chars)
    out: dict[int, bool] = {}
    i = 1
    while i < len(chars):
        # (index k, gaps[k]) of a stretch: gaps[k] is the gap between chars[k - 1] and chars[k]
        seg: list[tuple[int, float]] = []
        while i < len(chars) and (g := gaps[i]) is not None and g >= TRACK_MIN:
            seg.append((i, g))
            i += 1
        if not seg:
            i += 1
            continue
        if font_info(chars[seg[0][0]].font).family in ("math", "mono"):
            continue
        near = sorted(g for _, g in seg if g <= TRACK_MAX)
        if len(near) < TRACK_LETTERS:
            continue
        track = near[len(near) // 2]
        letters = [k for k, g in seg if abs(g - track) <= TRACK_BAND
                   and chars[k - 1].c.isalpha() and chars[k].c.isalpha()]
        inner = [k for k, g in seg if g < track + TRACK_WORD]
        # (ordinary words: most inner gaps touch, only the word spaces are near the median)
        if len(letters) < TRACK_LETTERS or len(letters) < 0.6 * len(inner):
            continue
        for k, g in seg:
            out[k] = g >= track + TRACK_WORD
            tracks[k] = track
    return out


def _cjk_glue(prev: Char, ch: Char) -> Char | None:
    """TeX's glue between a CJK character and a Latin one standing next on its line (`cjk_glue`):
    a synthetic CJK_GLUE as wide as the gap, in the Latin side's font, size and colour; None where
    the two are no `boundary` or the gap is no such glue (`in_glue`, in em of the Latin side)."""
    if ch.dir != prev.dir or not boundary(prev.c, ch.c):
        return None
    ux, uy = ch.dir
    px, py = prev.origin[0] + ux * prev.advance, prev.origin[1] + uy * prev.advance
    width = (ch.origin[0] - px) * ux + (ch.origin[1] - py) * uy
    latin = ch if chinese_or_japanese(prev.c) else prev
    size = max(latin.size, 0.01)
    if abs((ch.origin[0] - px) * uy - (ch.origin[1] - py) * ux) / size >= SAME_BASELINE or not in_glue(width / size):
        return None
    box = char_box(px, py, ux, uy, width, latin.size, latin.ascent, latin.descent)
    return Char(c=CJK_GLUE, font=latin.font, size=latin.size, color=latin.color, alpha=latin.alpha, origin=(px, py),
                box=box, dir=ch.dir, obj=NO_OBJECT, font_id=latin.font_id, advance=width, synthetic=True,
                ascent=latin.ascent, descent=latin.descent, exact_advance=True, ink=box)


def narrow_spaces(chars: list[Char]) -> set[int]:
    """Indices of characters after a narrow space (NARROW_GAP .. JOIN_GAP) between glyphs of one
    text font whose other neighbours touch them, on a stretch of that font where loose gaps are
    rare: at most max(2, 10%) of its gaps (tracked small caps are loose all along, a kern among
    them touches).

    On a stretch with no wider gap, whose word spaces these are, a loose gap between touching ones
    is a word space, never tracking, and does not count: AlegreyaSans Black's word spaces are
    0.133-0.135 em, and 'Four quite short words', its 3 spaces counted loose of 18 gaps, lost all
    three ('Fourquiteshortwords'). There the loose gaps must also be fewer than those that touch
    (\\textsc{Tests}: the final s after a kerned t is no word). Beside wider word spaces a narrow
    gap is no word space of that stretch, and counts (LuaTeX's small-caps r reports its lowercase
    width: 0.131 em gaps among 0.25 em word spaces, 'Lear ning, shar ing, for ty')."""
    gaps = _gaps(chars)
    segment = [0] * len(gaps)  # which stretch of one font on one line each gap belongs to
    for k in range(1, len(gaps)):
        segment[k] = segment[k - 1] + (gaps[k] is None)
    wide = {segment[k] for k, g in enumerate(gaps) if g is not None and g >= JOIN_GAP}

    def between_touching(k: int) -> bool:
        before = gaps[k - 1] if k > 0 else None
        after = gaps[k + 1] if k + 1 < len(gaps) else None
        return all(g2 is None or g2 < TOUCHING for g2 in (before, after))

    loose: dict[int, int] = {}
    touching: dict[int, int] = {}
    total: dict[int, int] = {}
    for k, g in enumerate(gaps):
        if g is not None:
            seg = segment[k]
            total[seg] = total.get(seg, 0) + 1
            loose[seg] = loose.get(seg, 0) + (TRACK_MIN <= g < 0.2 and (seg in wide or not between_touching(k)))
            touching[seg] = touching.get(seg, 0) + (g < TOUCHING)

    def rarely_loose(seg: int) -> bool:
        return loose[seg] <= max(2, 0.1 * total[seg]) and \
            (seg in wide or loose[seg] == 0 or loose[seg] < touching[seg])

    out = set()
    for k, g in enumerate(gaps):
        if g is None or not NARROW_GAP <= g < JOIN_GAP or chars[k].c == " " or chars[k - 1].c == " " \
                or font_info(chars[k].font).family in ("math", "mono"):
            continue
        if between_touching(k) and rarely_loose(segment[k]):
            out.add(k)
    return out


def tight_tracking(chars: list[Char]) -> dict[int, float]:
    """Character index -> the tracking (em, below TIGHT) of the tight line it stands on, for the
    gap before it (TIGHT_JOIN). A line - the stretches of text fonts at one baseline, each one
    font on one line (`_gaps`) - is tight when the median of its TIGHT_GAPS or more glyph gaps is
    TIGHT or less; a stretch of TIGHT_OWN gaps or more says its own tracking (a bold label's
    differs), a shorter one takes its line's. Math and monospaced glyphs are left alone."""
    gaps = _gaps(chars)
    stretches: list[list[int]] = []  # indices of glyphs whose gap before them is known
    for k, g in enumerate(gaps):
        if g is None:
            stretches.append([])
        elif stretches:
            stretches[-1].append(k)
    lines: dict[tuple[tuple[float, float], float], list[list[int]]] = {}
    for stretch in stretches:
        if not stretch or font_info(chars[stretch[0]].font).family not in ("sans", "serif"):
            continue
        ch = chars[stretch[0]]
        ux, uy = ch.dir
        across = round((ch.origin[1] * ux - ch.origin[0] * uy) / max(ch.size, 0.01) * 10)  # tenths of an em
        lines.setdefault((ch.dir, across), []).append(stretch)
    out: dict[int, float] = {}
    for found in lines.values():
        line = sorted(g for s in found for k in s if (g := gaps[k]) is not None)
        if len(line) < TIGHT_GAPS or line[len(line) // 2] > TIGHT:
            continue
        for stretch in found:
            own = sorted(g for k in stretch if (g := gaps[k]) is not None)
            track = own[len(own) // 2] if len(own) >= TIGHT_OWN else line[len(line) // 2]
            if track <= TIGHT:
                out.update((k, track) for k in stretch)
    return out


# listings' columns=fixed (its default) in a proportional face - the sans or serif a deck's
# \lstset leaves basicstyle in, Bera Sans, CM sans - puts each token of n characters in a box n
# columns wide and spreads its glyphs evenly over it: the same glue before, between and after
# them, a different glue per token ('data' 0.05 em, 'Stream' 0.08 em on one line), so neither
# word spaces nor tracking read it (r: 'f o r a l l', 's t e p p e r', 'Scanner =new'), and the
# words joined as prose came out 15-30% short with their columns gone. Such a line is a grid: a
# token's box is w + 2g wide (w from its first glyph's origin to its last glyph's advance, g the
# glue between its glyphs), which is n columns, and every stretch of touching tokens sits
# centred over its own columns. `column_grid` finds the pitch from the page's evenly spread
# tokens and the lines whose stretches all sit on it; `spans` joins a stretch's glyphs and splits
# at an empty column, and the raw span says its grid (`columns`), from which classify counts the
# spaces and treats the line as code.
GRID_EM = (0.4, 0.85)    # a column pitch, in em of the glyphs
GRID_GLUE = 0.012        # em: the spread of a token's glue (an inexact advance aside)
GRID_TOUCH = 0.004       # em: glyphs of a token on a grid stand at least this far apart (bold 0.009)
GRID_AGREE = 0.012       # the tokens' pitches agree within this share
GRID_TOKENS = 3          # tokens of three glyphs or more agreeing on a page's pitch
GRID_SPACE = 0.8         # in columns: a gap this wide holds an empty column
GRID_FIT = 0.12          # in columns: how far a stretch may sit off its line's grid
GRID_BOX = 0.04          # in columns: how far a token's box may be off whole columns
GRID_SQUEEZE = 0.001     # em: a squeezed token's glyphs overlap by one glue at least this deep
GRID_STRETCHES = 5       # stretches on the grid that make a line code by themselves
GRID_NEAR = 3.0          # in line sizes: a short line beside a grid line, on its phase, is code
GRID_OUTLIER = 4         # stretches a line beside a grid line needs to have one off its phase


@dataclass(frozen=True, kw_only=True)
class Columns:
    """A line's column grid: the pitch (pt) and the x of one column edge."""
    pitch: float
    edge: float

    def cell(self, x: float) -> float:
        """The column edge nearest `x`."""
        return self.edge + round((x - self.edge) / self.pitch) * self.pitch


def _grid_lines(chars: list[Char]) -> list[list[int]]:
    """Indices of level text drawn left to right on one baseline in one size, in content order
    (a comment far right of its code included): the lines a grid is looked for on."""
    lines: list[list[int]] = []
    for k, ch in enumerate(chars):
        if ch.synthetic or not ch.c.strip() or ch.dir != (1.0, 0.0) or combining_mark(ch.c):
            continue
        if lines:
            prev = chars[lines[-1][-1]]
            # (listings lowers an asterisk 0.2 em in Bera Sans: it is in its column all the same)
            if abs(ch.origin[1] - prev.origin[1]) <= 0.25 * ch.size and abs(ch.size - prev.size) <= 0.02 * ch.size \
                    and ch.origin[0] >= prev.origin[0] + prev.advance - 0.5 * ch.size:
                lines[-1].append(k)
                continue
        lines.append([k])
    return lines


def _tokens(chars: list[Char], line: list[int]) -> list[tuple[float, float]]:
    """(pitch, glue) in pt of each evenly spread token of GRID_TOKENS or more glyphs of one text
    font on a line: its glyphs apart by one glue (GRID_GLUE; one gap may be off where a glyph's
    advance is not the one TeX set), its pitch its box w + 2g over its glyphs."""
    out: list[tuple[float, float]] = []

    def gap(a: Char, b: Char) -> float:
        return b.origin[0] - a.origin[0] - a.advance

    run: list[Char] = []

    def close() -> None:
        if len(run) >= GRID_TOKENS:
            gaps = sorted(gap(a, b) for a, b in zip(run, run[1:]))
            g = gaps[len(gaps) // 2]
            size = run[0].size
            even = sum(abs(x - g) <= GRID_GLUE * size for x in gaps)
            if g >= GRID_TOUCH * size and even >= max(2, len(gaps) - 1):
                w = run[-1].origin[0] + run[-1].advance - run[0].origin[0]
                out.append(((w + 2 * g) / len(run), g))
        run.clear()

    for k in line:
        ch = chars[k]
        if font_info(ch.font).family not in ("sans", "serif"):
            close()
            continue
        if run and (ch.font != run[-1].font or not GRID_TOUCH * ch.size <= gap(run[-1], ch) <= 0.45 * ch.size
                    or len(run) >= 2 and abs(gap(run[-1], ch) - gap(run[0], run[1])) > GRID_GLUE * ch.size):
            close()  # (another token's glue: the next token, touching this one, starts here)
        run.append(ch)
    close()
    return out


def _empty_column(a: Char, b: Char, pitch: float) -> bool:
    """Whether an empty column (a space) lies between two glyphs on a grid (GRID_SPACE): the gap
    between them, and what of a glyph wider than its column ('==') reaches out of it."""
    reach = max(0.0, a.advance - pitch) / 2 + max(0.0, b.advance - pitch) / 2
    return b.origin[0] - a.origin[0] - a.advance + reach >= GRID_SPACE * pitch


def _stretches(chars: list[Char], line: list[int], pitch: float) -> list[list[int]]:
    """A line's glyphs in stretches split at empty columns."""
    out: list[list[int]] = []
    for k in line:
        if out and not _empty_column(chars[out[-1][-1]], chars[k], pitch):
            out[-1].append(k)
            continue
        out.append([k])
    return out


@dataclass(frozen=True, kw_only=True)
class Phase:
    """Where a stretch's first column starts, in columns mod 1: `sure` read off a token at one
    end of it, else the `maybe`s it could be (see `_phase`)."""
    sure: float | None
    maybe: tuple[float, ...]


def _phase(chars: list[Char], stretch: list[int], pitch: float) -> Phase:
    """A stretch's phase. A token's glyphs stand one glue apart and that glue is also before its
    first and after its last glyph, so a stretch opening (or ending) on three glyphs or more one
    glue apart starts (ends) a glue before (after) them, and a lone glyph is centred in its
    column. Otherwise its tokens' glues are unknown: it sits centred over its columns, or starts
    or ends with a glyph alone in its column ('"Content-Type:', each quote its own token)."""
    first, last = chars[stretch[0]], chars[stretch[-1]]
    size = first.size
    glyphs = [chars[k] for k in stretch]
    gaps = [b.origin[0] - a.origin[0] - a.advance for a, b in zip(glyphs, glyphs[1:])]

    def at(x: float) -> float:
        return (x / pitch) % 1.0

    def token(run: list[Char], glue: list[float]) -> float | None:
        """The glue of the token `run` opens with, when its first glyphs - three or more, one
        glue apart - fill whole columns with that glue around them (single glyphs in their own
        columns can stand evenly too: '"f"')."""
        m = 1
        while m < len(glue) and glue[m] >= 0 and abs(glue[m] - glue[0]) <= GRID_GLUE * size:
            m += 1
        for k in range(m + 1, 2, -1):  # (k glyphs: the token may end before the even run does)
            w = max(c.origin[0] + c.advance for c in run[:k]) - min(c.origin[0] for c in run[:k])
            if glue[0] >= 0 and abs(w + 2 * glue[0] - k * pitch) <= GRID_BOX * pitch:
                return glue[0]
        return None
    n = len(stretch)
    if n == 1:
        return Phase(sure=at(first.origin[0] + first.advance / 2 - pitch / 2), maybe=())
    g = token(glyphs, gaps) if n >= 3 else None
    if g is not None:
        return Phase(sure=at(first.origin[0] - g), maybe=())
    g = token(glyphs[::-1], gaps[::-1]) if n >= 3 else None
    if g is not None:
        return Phase(sure=at(last.origin[0] + last.advance + g), maybe=())
    centre = (first.origin[0] + last.origin[0] + last.advance) / 2
    return Phase(sure=None, maybe=(at(centre - n * pitch / 2), at(first.origin[0] + first.advance / 2 - pitch / 2),
                                   at(last.origin[0] + last.advance / 2 + pitch / 2)))


def _touching(chars: list[Char], stretch: list[int], pitch: float) -> bool:
    """Whether glyphs of a stretch touch as a word's do. Not those of a glyph wider than its
    column ('==', 'm' of 'nom'), nor a token squeezed into fewer columns than its glyphs need:
    one glue apart all the same, that glue below nothing ('nom' -0.012 pt; a word's letters
    touch at 0 or kern by a glyph's own amount)."""
    size = chars[stretch[0]].size
    glyphs = [chars[k] for k in stretch]
    gaps = [b.origin[0] - a.origin[0] - a.advance for a, b in zip(glyphs, glyphs[1:])]
    for i, g in enumerate(gaps):
        if g >= GRID_TOUCH * size or max(glyphs[i].advance, glyphs[i + 1].advance) >= 0.95 * pitch:
            continue
        lo = hi = i
        while lo > 0 and abs(gaps[lo - 1] - g) <= GRID_SQUEEZE * size:
            lo -= 1
        while hi + 1 < len(gaps) and abs(gaps[hi + 1] - g) <= GRID_SQUEEZE * size:
            hi += 1
        squeezed = g <= -GRID_SQUEEZE * size and hi > lo \
            and any(c.advance >= 0.95 * pitch for c in glyphs[lo:hi + 2])
        if not squeezed:
            return True
    return False


def _near(p: float, at: float) -> bool:
    return min((p - at) % 1.0, (at - p) % 1.0) <= GRID_FIT


def _on_phase(phases: Sequence[float], at: float) -> bool:
    return all(_near(p, at) for p in phases)


def _fits(phase: Phase, at: float) -> bool:
    """Whether a stretch can sit on a line's phase `at`."""
    return _near(phase.sure, at) if phase.sure is not None else any(_near(m, at) for m in phase.maybe)


def _common_phase(phases: Sequence[Phase]) -> tuple[float, int]:
    """The phase most stretches share (the circular mean of the sure readings near the one most
    others are near, else of the centred readings) and how many stretches are off it by GRID_FIT."""
    sure = [p.sure for p in phases if p.sure is not None] or [p.maybe[0] for p in phases]
    ref = max(sure, key=lambda r: sum(_fits(p, r) for p in phases))
    near = [p for p in sure if _near(p, ref)]
    at = math.atan2(sum(math.sin(2 * math.pi * p) for p in near),
                    sum(math.cos(2 * math.pi * p) for p in near)) / (2 * math.pi) % 1.0
    return at, sum(not _fits(p, at) for p in phases)


@dataclass(frozen=True, kw_only=True)
class _Read:
    """A line read on a pitch: its stretches (a leading line number off the grid left out,
    `numbered`), their phase, how many are read surely on it and how many are off it, and
    whether one of its tokens is spread at the pitch."""
    parts: list[list[int]]
    phase: float
    surely: int
    off: int
    numbered: bool
    at_pitch: bool


def column_grid(chars: list[Char]) -> dict[int, Columns]:
    """Character index -> its line's column grid, for the lines set on one (listings'
    columns=fixed in a proportional face: GRID_EM, above). A page's pitch, per size, is the one
    GRID_TOKENS evenly spread tokens agree on (GRID_AGREE) - with glues of their own: equal glues
    everywhere are letterspacing (\\textls), not a grid; fewer tokens' pitch holds where a line
    has GRID_STRETCHES stretches read surely on it ('data [] a = [] | a : [a]'), or is numbered
    off the grid and spread at the pitch ('1  import java.util.Arrays;'). A line is on it
    when every stretch sits on one phase (GRID_FIT, `_phase`) and no stretch's glyphs touch, and
    it has a token at the pitch or GRID_STRETCHES stretches read surely; a shorter line within
    GRID_NEAR of such a line, on its phase, is too (a lone '}'). A leading number off the grid (a
    listing's line number) stays out.
    Monospaced lines are left to the monospaced path (MONO_JOIN_GAP, classify's code_pitch)."""
    lines = [l for l in _grid_lines(chars)
             if sum(font_info(chars[k].font).family in ("sans", "serif") for k in l) >= 0.5 * len(l)]
    by_size: dict[float, list[tuple[float, float]]] = {}
    tokens = {id(l): _tokens(chars, l) for l in lines}
    for l in lines:
        size = chars[l[0]].size
        by_size.setdefault(round(size, 1), []).extend(
            (p, g) for p, g in tokens[id(l)] if GRID_EM[0] * size <= p <= GRID_EM[1] * size)
    pitches: dict[float, float] = {}
    weak: dict[float, list[float]] = {}  # (pitches fewer tokens say: taken where a line proves one)
    for key, found in by_size.items():
        found.sort()
        best: list[tuple[float, float]] = []
        for i in range(len(found)):
            group = [t for t in found[i:] if t[0] <= found[i][0] * (1 + GRID_AGREE)]
            if len(group) > len(best):
                best = group
        glues = [g for _, g in best]
        if len(best) >= GRID_TOKENS and max(glues) - min(glues) > GRID_GLUE * key:
            pitches[key] = best[len(best) // 2][0]
        elif 0 < len(best) < GRID_TOKENS:
            weak[key] = [p for p, _ in found]
    if not pitches and not weak:
        return {}

    def on_grid(l: list[int], pitch: float) -> _Read | None:
        parts = _stretches(chars, l, pitch)
        numbered = False
        if len(parts) > 1 and all(chars[k].c.isdigit() for k in parts[0]):
            rest, off = _common_phase([_phase(chars, s, pitch) for s in parts[1:]])
            if not off and not _fits(_phase(chars, parts[0], pitch), rest):
                parts = parts[1:]  # a line number set right of its own box, off the grid
                numbered = True
        if any(_touching(chars, s, pitch) for s in parts):
            return None  # touching glyphs: words, not a grid
        phases = [_phase(chars, s, pitch) for s in parts]
        at, off = _common_phase(phases)
        return _Read(parts=parts, phase=at, surely=sum(p.sure is not None and _near(p.sure, at) for p in phases),
                     off=off, numbered=numbered,
                     at_pitch=any(abs(p - pitch) <= GRID_AGREE * pitch for p, _ in tokens[id(l)]))

    for l in lines:
        key = round(chars[l[0]].size, 1)
        if key in pitches:
            continue
        for candidate in weak.get(key, []):
            read = on_grid(l, candidate)
            if read is not None and not read.off and (
                    read.surely >= GRID_STRETCHES or read.numbered and read.at_pitch and len(read.parts) >= 2):
                # (a listing of short tokens: a long line on it proves the pitch, or a numbered one)
                pitches[key] = candidate
                break
    found_lines: list[tuple[list[int], Columns, bool, float]] = []  # (glyphs, grid, sure, baseline)
    for l in lines:
        pitch = pitches.get(round(chars[l[0]].size, 1))
        if pitch is None:
            continue
        read = on_grid(l, pitch)
        if read is None or read.off > (1 if len(read.parts) >= GRID_OUTLIER else 0):
            continue
        # (one stretch off a long line's phase - listings spreading a string's escape its own
        # way - is on the grid beside a line that surely is)
        sure = not read.off and (read.surely >= GRID_STRETCHES or read.at_pitch)
        found_lines.append(([k for s in read.parts for k in s], Columns(pitch=pitch, edge=read.phase * pitch), sure,
                            chars[read.parts[0][0]].origin[1]))
    taken = [f for f in found_lines if f[2]]
    rest = [f for f in found_lines if not f[2]]
    while rest:  # (line by line out from the sure ones: a listing's '}' under a short line)
        near = [f for f in rest if any(
            abs(b - f[3]) <= GRID_NEAR * chars[f[0][0]].size and g.pitch == f[1].pitch
            and _on_phase([(f[1].edge - g.edge) / g.pitch % 1.0], 0.0) for _, g, _, b in taken)]
        if not near:
            break
        taken += near
        rest = [f for f in rest if f not in near]
    return {k: grid for glyphs, grid, _, _ in taken for k in glyphs}


def _drawn_stretches(page: Page, chars: list[Char], ks: list[int]) -> dict[int, float]:
    """How much wider than tall each of these characters' text objects draws them
    (`pdf.api.stretch_across`): a font's width at a character's size is that much short of its
    drawn advance in a picture scaled across, as the backends' own fallback widths are stretched."""
    objects = page.objects()
    out: dict[int, float] = {}
    for k in ks:
        obj = chars[k].obj
        if obj not in out:
            a, b, c, d, _, _ = objects[obj].matrix if 0 <= obj < len(objects) else (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            out[obj] = stretch_across(a, b, c, d)
    return out


def _accent_overhang(page: Page, chars: list[Char]) -> list[Char]:
    """An accented italic letter's accent can reach past its advance (Calibri Italic's ì), and
    PDFium's loose box - the advance the text page gives - reaches to the ink: the word space
    after it shrank below JOIN_GAP ('yì yuè' -> 'yìyuè'). Such a letter takes the font's width."""
    todo = [k for k, ch in enumerate(chars) if not ch.synthetic and ch.exact_advance and len(ch.c) == 1
            and ch.dir[0] > 0.999 and len(unicodedata.normalize("NFD", ch.c)) > 1 and font_info(ch.font).italic]
    if not todo:
        return chars
    out = list(chars)
    stretch = _drawn_stretches(page, chars, todo)
    for k, font_width in zip(todo, page.glyph_widths([(chars[k].font_id, chars[k].c, chars[k].size) for k in todo])):
        ch = chars[k]
        width = font_width * stretch[ch.obj] if font_width else font_width
        if width and 0.5 * ch.advance < width < ch.advance - 0.02 * ch.size:
            out[k] = dataclasses.replace(ch, advance=width, exact_advance=False, box=char_box(
                ch.origin[0], ch.origin[1], ch.dir[0], ch.dir[1], width, ch.size, ch.ascent, ch.descent))
    return out


# A ligature's advance is PDFium's loose box (`pdf.Char`: one glyph for several characters), which
# in an italic face reaches to the ink of its overhanging last letter: 0.06 - 0.07 em past the
# glyph's advance for fi and ffi, 0.15 - 0.16 for LMSans-Oblique's ff and LinBiolinum Italic's ft
# (the next letter of its word stood that far into it). The word space after \emph{left} then
# measured 0.14 em, under JOIN_GAP ('leftaction', real_beamer-monodromy s15). The sum of its
# letters' widths is the advance within 0.04 em (over the corpus and the built decks every
# letter after an italic ligature in its word stood -0.04 to 0 em from that sum: no space).
LIGATURE_OVERHANG = 0.02  # em: a loose box this much past its letters' widths reaches the ink


def _ligature_overhang(page: Page, chars: list[Char]) -> list[Char]:
    """An italic ligature whose loose box reaches LIGATURE_OVERHANG or more past the widths of
    its letters is as wide as they are (`_accent_overhang` for an accent's overhang)."""
    todo = [(k, letters) for k, ch in enumerate(chars) if not ch.synthetic and ch.exact_advance and ch.dir[0] > 0.999
            and len(letters := unicodedata.normalize("NFKC", ch.c)) >= 2 and letters.isalpha()
            and font_info(ch.font).italic]
    if not todo:
        return chars
    widths = page.glyph_widths([(chars[k].font_id, c, chars[k].size) for k, letters in todo for c in letters])
    out = list(chars)
    stretch = _drawn_stretches(page, chars, [k for k, _ in todo])
    at = 0
    for k, letters in todo:
        mine, at = widths[at:at + len(letters)], at + len(letters)
        ch = chars[k]
        known = [w for w in mine if w]
        width = sum(known) * stretch[ch.obj]
        if len(known) == len(letters) and 0.5 * ch.advance < width <= ch.advance - LIGATURE_OVERHANG * ch.size:
            out[k] = dataclasses.replace(ch, advance=width, exact_advance=False, box=char_box(
                ch.origin[0], ch.origin[1], ch.dir[0], ch.dir[1], width, ch.size, ch.ascent, ch.descent))
    return out


# xeCJK and luatexja set a full-width closing or stop mark (）」。，) that ends a box or a line
# without its blank half - xeCJK at its ink - but PDFium gives it its font's whole em: the head
# '延迟（毫秒）' of a right-aligned column ended 7.7 pt past the column's ink edge, 4.3 pt short
# of the next cell, whose words joined it (ML m_tab_cjk.pdf: the table a picture), and a centred
# line ending in 。 measured 3.5 pt off its middle. Such a mark that no glyph of its line follows
# within a word gap (WORD_GAP) ends at its ink: its em box drawn with the page's paths, images and
# shadings switched off (a cell's fill, a column rule), its last inked column. Inside a line the
# mark keeps its advance: CJK-Latin glue (0.08-0.21 em, `cjk_glue`) is read from it.
CLOSING_INK_ZOOM = 8.0     # px/pt: the ink's end to 0.125 pt
CLOSING_INK_ALPHA = 64     # of 255: a pixel this covered is ink (antialiasing's fringe is not)


def closing_mark(c: str) -> bool:
    """A full-width closing or stop mark: ）」』】。，、：；！？ (closing, final or other punctuation
    of East Asian width F or W)."""
    return len(c) == 1 and unicodedata.category(c) in ("Pe", "Pf", "Po") and unicodedata.east_asian_width(c) in "FW"


def _closing_ink(page: Page, chars: list[Char]) -> list[Char]:
    """The characters with each full-width closing mark that ends its line or box as wide as its
    ink (see CLOSING_INK_ZOOM); a page the backend cannot draw keeps its advances."""
    todo: list[int] = []
    for k, ch in enumerate(chars):
        if ch.synthetic or ch.dir != (1.0, 0.0) or not closing_mark(ch.c) or ch.size <= 0:
            continue
        reach = ch.advance + WORD_GAP * ch.size
        if not any(0 < o.origin[0] - ch.origin[0] <= reach and abs(o.origin[1] - ch.origin[1]) < 0.5 * ch.size
                   for o in chars if o is not ch and not o.synthetic):
            todo.append(k)
    if not todo:
        return chars
    off = [o.id for o in page.objects() if o.type in (OBJ_PATH, OBJ_IMAGE, OBJ_SHADING)]
    out = list(chars)
    if off:
        page.set_active(off, False)
    try:
        for k in todo:
            ch = chars[k]
            img = page.render(CLOSING_INK_ZOOM, clip=ch.box, transparent=True)
            inked = np.flatnonzero((img[..., 3] >= CLOSING_INK_ALPHA).any(axis=0))
            if not len(inked):
                continue
            left = math.floor(ch.box[0] * CLOSING_INK_ZOOM + 0.001) / CLOSING_INK_ZOOM   # (`pixel_bounds`)
            width = left + (int(inked[-1]) + 1) / CLOSING_INK_ZOOM - ch.origin[0]
            if 0 < width < ch.advance - 0.05 * ch.size:
                out[k] = dataclasses.replace(ch, advance=width, exact_advance=False, box=char_box(
                    ch.origin[0], ch.origin[1], 1.0, 0.0, width, ch.size, ch.ascent, ch.descent))
    except PdfError:
        return chars
    finally:
        if off:
            page.set_active(off, True)
    return out


# A math extension font whose descriptor says no Ascent and no Descent (eulervm's EUEX10: 0 and
# 0) is given its FontBBox's by PDFium, 0.771 and -2.959 em: each of its glyphs got a box 40.7 pt
# tall at 10.91 pt, from 8.4 pt above its origin to 32.3 pt under it. The text-style ∑ of
# `L(θ) = ∑ᵢ ℓ(...)`, whose ink is 10.9 pt tall among 10.9 pt words, then stood level with no
# line (`join_hanging_operators`) and stayed in the background while its formula was text. (CMEX10's
# descriptor says 0.04 and -0.6, one em once scaled, `font_metrics`: about a text ∑'s ink.) So a
# glyph of an extension font whose box spans more than FONT_BOX_EM is as tall as its ink: its box
# drawn with every other object of the page switched off, from its first inked row to its last.
FONT_BOX_EM = 1.6         # as `font_metrics`: no text glyph's own box is this tall
EXTENSION_INK_ZOOM = 8.0  # px/pt: the ink's top and bottom to 0.125 pt


def _extension_ink(page: Page, chars: list[Char]) -> list[Char]:
    """The characters with each extension glyph whose box is its font's (see FONT_BOX_EM) as tall
    as its ink; a page the backend cannot draw, or a glyph nothing inks, keeps its box."""
    todo = [k for k, ch in enumerate(chars) if not ch.synthetic and ch.obj != NO_OBJECT and ch.dir == (1.0, 0.0)
            and ch.ascent - ch.descent > FONT_BOX_EM and extension_font(ch.font)]
    if not todo:
        return chars
    objects = page.objects()
    out = list(chars)
    for k in todo:
        ch = chars[k]
        shown: set[int] = set()
        at: int | None = ch.obj
        while at is not None and at not in shown:   # (the glyph's text object and the forms holding it)
            shown.add(at)
            at = objects[at].parent if 0 <= at < len(objects) else None
        off = [o.id for o in objects if o.id not in shown]
        if off:
            page.set_active(off, False)
        try:
            img = page.render(EXTENSION_INK_ZOOM, clip=ch.box, transparent=True)
        except PdfError:
            return chars
        finally:
            if off:
                page.set_active(off, True)
        inked = np.flatnonzero((img[..., 3] >= CLOSING_INK_ALPHA).any(axis=1))
        if not len(inked):
            continue
        top = math.floor(ch.box[1] * EXTENSION_INK_ZOOM + 0.001) / EXTENSION_INK_ZOOM   # (`pixel_bounds`)
        y0, y1 = top + int(inked[0]) / EXTENSION_INK_ZOOM, top + (int(inked[-1]) + 1) / EXTENSION_INK_ZOOM
        out[k] = dataclasses.replace(ch, box=(ch.box[0], max(y0, ch.box[1]), ch.box[2], min(y1, ch.box[3])))
    return out


# An OpenType math font (unicode-math under lualatex or xelatex: Latin Modern Math, Fira Math,
# STIX Two Math, XITS, TeX Gyre *, Libertinus, Garamond-Math, New Computer Modern) draws a display
# ∑, a \left( or a radical round a fraction as a larger variant glyph of the font itself, not in
# an extension font of its own (`extension_font`: CMEX), and the text layer maps it to the base
# glyph's character: Latin Modern Math's display ∑ is U+2211 at 10.9 pt with a 1 em box from the
# font's ascent and descent, its ink 1.41 em, and the display was read as a line of body text with
# its limits stray one-word boxes ('ℒ = ∑ i )) + λ ∑ pe log pe .', 'N', 'i=1'). Its ink tells it
# from the base glyph, measured in eleven such fonts at text and display size (lualatex and
# xelatex alike):
# - operators: a text one's ink is at most 1.07 em tall (STIX Two's ⋃), a display one's 1.16 at
#   least (Garamond-Math's ⨁);
# - integrals: a text one's 1.34 (Asana), a display one's 1.71 (Pagella);
# - delimiters ( [ { ⟨ ⌊, text / \bigl / \Bigl: Latin Modern and New CM 1.01 1.11 1.81, Fira 1.00
#   1.33 1.66, STIX Two 0.94 1.20 1.68, XITS 0.94 1.25 1.87, Libertinus 0.94 1.20 1.66, Garamond
#   0.96 1.21 1.68, Pagella and Termes 0.85 1.07 1.40, DejaVu 0.91 1.12 1.50: a \bigl (1.33 at
#   most) stays a text glyph Slides text carries (Fira's `\bigl(a+b\bigr)` in prose was four
#   picture holes at a 1.25 em threshold), a \Bigl (1.40 at least) is a big one;
# - radicals: a text √ at most 1.25 (XITS), one round a \tfrac 1.47 at least (DejaVu).
# Unlike CMEX's, the variant stands on the baseline, its ink centred on the math axis: it hangs
# from nothing (`join_hanging_operators`), and its box is its ink, as an extension glyph's is
# (`_extension_ink`). A radical's too, or its overbar at its ink's top (Fira's 1.81 em √ round
# \tfrac{x}{y}) started at no sign and was no bar (`analyse_graphics`), and the words of the line
# above went into a picture with it; but a radical is no big operator (`big_variant`): it has no
# limits, and taken for one it took two tall words of the line above as its limit (STIX Two).
VARIANT_OPERATORS = frozenset("∑∏∐⋃⋂⨁⨂⨀⨄⨆⋁⋀")
VARIANT_INTEGRALS = frozenset("∫∬∭∮∯∰∱∲∳⨌")
VARIANT_DELIMITERS = frozenset("()[]{}|‖⟨⟩⌈⌉⌊⌋⟦⟧⟮⟯⦃⦄")
VARIANT_RADICALS = frozenset("√∛∜")
VARIANT_INK_EM = (1.12, 1.5, 1.36)   # operators, integrals, delimiters and radicals


def size_variant(ch: Char) -> bool:
    """`ch` is a math font's big operator, integral, delimiter or radical drawn as a size variant
    taller than its text glyph (see VARIANT_INK_EM)."""
    if ch.synthetic or ch.dir != (1.0, 0.0) or ch.font == "Type3" or extension_font(ch.font) \
            or font_info(ch.font).family != "math":
        return False
    if ch.c in VARIANT_OPERATORS:
        least = VARIANT_INK_EM[0]
    elif ch.c in VARIANT_INTEGRALS:
        least = VARIANT_INK_EM[1]
    elif ch.c in VARIANT_DELIMITERS or ch.c in VARIANT_RADICALS:
        least = VARIANT_INK_EM[2]
    else:
        return False
    return ch.ink[3] - ch.ink[1] > least * ch.size


def big_variant(ch: Char) -> bool:
    """`ch` is a size variant of a big operator, integral or delimiter, not of a radical: what a
    CMEX glyph is under pdflatex (raw `variant`)."""
    return ch.c not in VARIANT_RADICALS and size_variant(ch)


def _variant_ink(chars: list[Char]) -> list[Char]:
    """The characters with each size variant (`size_variant`) boxed by its ink as well: its box from
    the font's ascent and descent is an em, a display ∑'s ink 1.41 em and a \\left( round a
    fraction's 1.81, and the limits over and under it, read against the box, stood clear of it.
    Across, its advance or its ink, whichever reaches further: STIX Two's √ round \\tfrac{x}{y}
    advances 8.66 pt (its text glyph's) and inks 11.4, its overbar starting 2.7 pt past the box."""
    return [dataclasses.replace(ch, box=(min(ch.box[0], ch.ink[0]), ch.ink[1], max(ch.box[2], ch.ink[2]), ch.ink[3]))
            if size_variant(ch) else ch for ch in chars]


# TeX's italic correction: in math every letter's box is widened by its font's italic correction
# (TFM), a kern the PDF does not draw, so the pen gap after an italic letter is that correction
# plus whatever space TeX set (in text, \/ and \emph/\textit's automatic one before ')' or ';').
# Beamer's sans math draws $f(h)$ with CMSSI10's f, whose correction is 0.21705 em: the gap to '('
# measured 0.21700 em on every built deck (02_math, 13_inline_math, 28_display_math, 29_tikz p17),
# over JOIN_GAP, and became a space ('f (h' in Slides). CMMI's V and Y have 0.222 em, a medium
# space's width. The real spaces after italic letters on the built decks are a space plus the
# correction (CMSSI10 a 0.010 + 0.278 thick before '=', b 0.031 + 0.222 medium before '+') or a
# word space (LMSans9-Oblique 'f' then 'p' at 0.267, f's correction 0.218). So a gap within
# ITALIC_MATCH of the letter's correction is the correction itself and the letter's advance takes
# it; anything else is as before. Over the hunt's 528 PDFs, 228 gaps after a letter of the table
# were its correction to 0.001 em (CMMI10 V before '(' '|' '.', CMSSI9 W before ')', LMSans10 V
# before ',', CMMI8 T before '='); the nearest other gap was 0.007 em off (LMSans10-Oblique 'W h'),
# then 0.026. 0.003 em also keeps CMSSI10's f clear of a fully shrunk word space (0.2222).
# (cm-super's SFSI f, 0.223 - 0.225, is within it: only a justified line shrunk to the limit
# after an italic f without \/ would lose its space.) The table: TFM italic corrections of
# TeX's italic Type 1 faces (OML CMMI/CMMIB, LM's LMMathItalic = lmmi = cmmi metrics; OT1
# CMSSI/CMTI; T1 cm-super SFSI/SFTI, Type 3 ECSI/ECTI; LM LMSans-Oblique/LMRoman-Italic), letters
# whose correction reaches JOIN_GAP - ITALIC_MATCH; smaller ones never made a space. (OpenType
# faces under xelatex/lualatex are not in it: their correction is the glyph's ink past its advance,
# which `Char` does not carry.)
ITALIC_MATCH = 0.003  # em of the italic glyph
ITALIC_CORRECTIONS: dict[str, dict[str, float]] = {
    "CMMI5": {"VY": 0.278, "ΓΥFPTW": 0.174}, "CMMI6": {"VY": 0.259, "ΓΥFPTW": 0.162},
    "CMMI7": {"VY": 0.246, "ΓΥFPTW": 0.154}, "CMMI8": {"VY": 0.236, "ΓΥFPTW": 0.148},
    "CMMI9": {"VY": 0.228}, "CMMI10": {"VY": 0.222}, "CMMI12": {"VY": 0.218},
    "CMMIB5": {"VY": 0.322, "ΓΥFPTW": 0.201}, "CMMIB6": {"VY": 0.3, "ΓΥFPTW": 0.188},
    "CMMIB7": {"VY": 0.284, "ΓΥFPTW": 0.178}, "CMMIB8": {"VY": 0.272, "ΓΥFPTW": 0.17},
    "CMMIB9": {"VY": 0.263, "ΓΥFPTW": 0.164}, "CMMIB10": {"VY": 0.256, "ΓΥFPTW": 0.16},
    "CMSSI8": {"ﬀf": 0.221, "Y": 0.174, "VW": 0.162}, "CMSSI9": {"ﬀf": 0.219, "Y": 0.173, "VW": 0.162},
    "CMSSI10": {"ﬀf": 0.217, "Y": 0.173, "VW": 0.161}, "CMSSI12": {"ﬀf": 0.216, "Y": 0.172, "VW": 0.161},
    "CMSSI17": {"ﬀf": 0.213, "Y": 0.171, "VW": 0.161},
    "CMTI7": {"ﬀf": 0.218, "Y": 0.197, "VW": 0.186, "IX": 0.156, "Ξ": 0.15, "ΠHMNU": 0.148},
    "CMTI8": {"ﬀf": 0.215, "Y": 0.196, "VW": 0.185, "IX": 0.157, "ΠHMNU": 0.154, "Ξ": 0.152},
    "CMTI9": {"ﬀf": 0.213, "Y": 0.194, "VW": 0.184, "ΠHMNU": 0.16, "IX": 0.158, "Ξ": 0.152},
    "CMTI10": {"ﬀf": 0.212, "Y": 0.194, "VW": 0.184, "ΠHMNU": 0.164, "IX": 0.158, "Ξ": 0.153},
    "CMTI12": {"ﬀf": 0.211, "Y": 0.193, "VW": 0.183, "IX": 0.158, "ΠHMNU": 0.157, "Ξ": 0.153},
    "SFSI0800": {"ﬀf": 0.225, "Y": 0.174, "VW": 0.162}, "SFSI0900": {"ﬀf": 0.225, "Y": 0.173, "VW": 0.162},
    "SFSI1000": {"ﬀf": 0.223, "Y": 0.173, "VW": 0.161}, "SFSI1095": {"ﬀf": 0.224, "Y": 0.172, "VW": 0.161},
    "SFSI1200": {"ﬀf": 0.223, "Y": 0.172, "VW": 0.161}, "SFSI1440": {"ﬀf": 0.218, "Y": 0.17, "VW": 0.159},
    "SFSI1728": {"ﬀf": 0.217, "Y": 0.169, "VW": 0.158}, "SFSI2074": {"ﬀf": 0.216, "Y": 0.168, "VW": 0.157},
    "SFSI2488": {"ﬀf": 0.214, "Y": 0.167, "VW": 0.157},
    "SFTI0800": {"ﬀf": 0.215, "Y": 0.195, "VW": 0.185, "IX": 0.157, "HMNU": 0.154},
    "SFTI0900": {"ﬀf": 0.213, "Y": 0.194, "VW": 0.184, "HMNU": 0.16, "IX": 0.158},
    "SFTI1000": {"ﬀf": 0.212, "Y": 0.194, "VW": 0.184, "HMNU": 0.164, "IX": 0.158},
    "SFTI1095": {"ﬀf": 0.212, "Y": 0.194, "VW": 0.183, "HIMNUX": 0.158},
    "SFTI1200": {"ﬀf": 0.211, "Y": 0.193, "VW": 0.183, "IX": 0.158, "HMNU": 0.157},
    "SFTI1440": {"ﬀf": 0.21, "Y": 0.193, "VW": 0.183, "IX": 0.159, "HMNU": 0.154},
    "SFTI1728": {"ﬀf": 0.21, "Y": 0.192, "VW": 0.183, "IX": 0.159, "HMNU": 0.151},
    "SFTI2074": {"ﬀf": 0.209, "Y": 0.192, "VW": 0.183, "IX": 0.159, "HMNU": 0.149, "CKZ": 0.147},
    "SFTI2488": {"ﬀf": 0.209, "Y": 0.192, "VW": 0.182, "IX": 0.159, "CHKMNUZ": 0.147},
    "LMSans8-Oblique": {"ﬀf": 0.219, "Y": 0.171, "VW": 0.159},
    "LMSans9-Oblique": {"ﬀf": 0.218, "Y": 0.172, "VW": 0.161},
    "LMSans10-Oblique": {"ﬀf": 0.217, "Y": 0.172, "V": 0.161, "W": 0.16},
    "LMSans12-Oblique": {"ﬀf": 0.216, "Y": 0.172, "VW": 0.16},
    "LMSans17-Oblique": {"ﬀf": 0.214, "Y": 0.172, "VW": 0.162},
    "LMRoman7-Italic": {"ﬀf": 0.162}, "LMRoman8-Italic": {"ﬀf": 0.171, "Y": 0.152},
    "LMRoman9-Italic": {"ﬀf": 0.172, "Y": 0.156, "VW": 0.15},
    "LMRoman10-Italic": {"ﬀf": 0.173, "Y": 0.158, "VW": 0.153},
    "LMRoman12-Italic": {"ﬀf": 0.173, "Y": 0.161, "VW": 0.153},
}
LM_MATH_ITALIC = re.compile(r"LMMathItalic(\d+)-(Regular|Bold)")
TYPE3_ITALIC = re.compile(r"EC(SI|TI)(\d{4})")


def italic_correction(font: str, c: str) -> float | None:
    """TeX's italic correction of the glyph `c` in `font`, em (`ITALIC_CORRECTIONS`), None when
    the table has none for it."""
    name = font.split("+", 1)[-1]
    if m := LM_MATH_ITALIC.fullmatch(name):
        name = ("CMMI" if m.group(2) == "Regular" else "CMMIB") + m.group(1)
    elif m := TYPE3_ITALIC.fullmatch(name):  # pdflatex's bitmap EC fonts: cm-super's metrics
        name = "SF" + m.group(1) + m.group(2)
    return next((ic for letters, ic in ITALIC_CORRECTIONS.get(name, {}).items() if c in letters), None)


def _italic_corrections(chars: list[Char]) -> list[Char]:
    """An italic letter followed on its line at the distance of its italic correction
    (`ITALIC_MATCH`) is as wide as TeX's box of it: its advance takes the correction, so no
    space is read after it, inside a span or between two."""
    out = list(chars)
    for k, (prev, ch) in enumerate(zip(chars, chars[1:])):
        if prev.synthetic or ch.dir != prev.dir or combining_mark(ch.c) or not ch.c.strip():
            continue
        ic = italic_correction(prev.font, prev.c)
        if ic is None:
            continue
        ux, uy = prev.dir
        px, py = prev.origin[0] + ux * prev.advance, prev.origin[1] + uy * prev.advance
        gap = (ch.origin[0] - px) * ux + (ch.origin[1] - py) * uy
        offset = abs((ch.origin[0] - px) * uy - (ch.origin[1] - py) * ux)
        if offset < SAME_BASELINE * max(ch.size, 0.01) and abs(gap - ic * prev.size) <= ITALIC_MATCH * prev.size:
            width = prev.advance + gap
            out[k] = dataclasses.replace(prev, advance=width, exact_advance=False, box=char_box(
                prev.origin[0], prev.origin[1], ux, uy, width, prev.size, prev.ascent, prev.descent))
    return out


def combining_mark(c: str) -> bool:
    """The character is nothing but combining marks (a macron, an acute): no width of its own."""
    return bool(c) and all(unicodedata.combining(u) for u in c)


#  Where a character is sampled to tell whether it shows: 3 x 3 points across its box. It is
# hidden when most of them are (a word cut at a clip's edge keeps the letters mostly inside).
SAMPLES = (0.2, 0.5, 0.8)
HIDDEN_SAMPLES = 5
CURVE_STEPS = 8
GRID = 24.0  # pt, cells of the index of covering objects
BURIED_HAIRLINE = 0.5  # pt: a stroke reaches at least this far past its path (render.hairline's pixel)


Polygon = list[Point]


def _flatten(items: Sequence[Sequence[object]]) -> list[Polygon]:
    """A filled path's items as closed polygons: chains of items that join end to start (a
    filled subpath is closed whether or not the PDF closes it), curves in straight steps."""
    polys: list[Polygon] = []
    chain: Polygon | None = None  # the subpath being followed
    for item in items:
        op = item[0]
        if op in ("re", "qu"):
            if op == "re":
                x0, y0, x1, y1 = _box4(item[1])
                polys.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
            else:
                polys.append(list(_quad(item[1])))
            chain = None
            continue
        start = _xy(item[1])
        pts: Polygon
        if op == "l":
            pts = [_xy(item[2])]
        else:
            p0, p1, p2, p3 = (_xy(p) for p in item[1:5])
            pts = []
            for k in range(1, CURVE_STEPS + 1):
                t = k / CURVE_STEPS
                u = 1 - t
                x, y = (u ** 3 * p0[i] + 3 * u * u * t * p1[i] + 3 * u * t * t * p2[i] + t ** 3 * p3[i]
                        for i in (0, 1))
                pts.append((x, y))
        if chain is not None and chain[-1] == start:
            chain.extend(pts)
        else:
            chain = [start, *pts]
            polys.append(chain)
    return [p for p in polys if len(p) >= 3]


def _winding(polys: list[Polygon], x: float, y: float, even_odd: bool) -> bool:
    """Whether (x, y) is inside the polygons under the path's fill rule."""
    wind = crossings = 0
    for poly in polys:
        n = len(poly)
        for i in range(n):
            (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
            if (ay <= y) != (by <= y):
                cx = ax + (y - ay) * (bx - ax) / (by - ay)
                if cx > x:
                    crossings += 1
                    wind += 1 if by > ay else -1
    return crossings % 2 == 1 if even_odd else wind != 0


def path_paints(path: Sequence[PathItem], x: float, y: float, even_odd: bool) -> bool:
    """Whether a raw drawing's path (`_path`: [op, [[x, y], ...]]) filled under its rule paints
    (x, y), as `Visibility` asks of a cover: its subpaths closed, curves in straight steps."""
    items: list[tuple[object, ...]] = []
    for op, pts in path:
        if op == "re":
            (x0, y0), (x1, y1) = pts[0], pts[1]
            items.append((op, (x0, y0, x1, y1)))
        elif op == "qu":
            items.append((op, tuple(pts)))
        else:
            items.append((op, *pts))
    return _winding(_flatten(items), x, y, even_odd)


def _in(box: Box, x: float, y: float) -> bool:
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


BOX_CORNER = 0.01  # pt: a rectangle path's point this near a corner of its box is on it


def _fills_box(items: Sequence[DrawingItem], box: Box) -> bool:
    """Whether a filled path is its box: straight lines along the box's sides through all four
    of its corners and no other point. TikZ writes `\\fill (a) rectangle (b)` as four lines, not
    an `re` (Cuerna's white page fill over its background artwork)."""
    x0, y0, x1, y1 = box
    corners: set[tuple[bool, bool]] = set()
    for item in items:
        if item[0] != "l":
            return False
        (ax, ay), (bx, by) = _xy(item[1]), _xy(item[2])
        if abs(ax - bx) > BOX_CORNER and abs(ay - by) > BOX_CORNER:
            return False  # a slanted side
        for x, y in ((ax, ay), (bx, by)):
            left, top = abs(x - x0) <= BOX_CORNER, abs(y - y0) <= BOX_CORNER
            if not (left or abs(x - x1) <= BOX_CORNER) or not (top or abs(y - y1) <= BOX_CORNER):
                return False
            corners.add((left, top))
    return len(corners) == 4


@dataclass(frozen=True, kw_only=True)
class _Cover:
    """Something opaque painted over what came before it: its object id, its box in page space,
    and what of the box it paints - all of it, the polygons of a filled path (under its fill
    rule), or an image's pixels where nothing is see-through (`Visibility._image_opaque`). A path's
    `items` are flattened into polygons only when a glyph is asked about inside its box
    (`Visibility._polygons`): most fills cover no letter, and flattening every one was a third of
    reading the page's words."""
    obj: int
    box: Box
    paints: Literal["box", "path", "image"]
    items: Sequence[Sequence[object]]
    even_odd: bool


class Sight(Protocol):
    """What `spans` asks of a page's visibility: whether one glyph is hidden (`Visibility`)."""

    def hidden(self, ch: Char) -> bool: ...


class Visibility:
    """Which characters a reader of the page sees. PDFium's text page reports every glyph drawn,
    also those that never show: outside their clip (the other panel of an `\\includegraphics[trim,
    clip]`, a tikz spy's magnified copy, a pgfplots pin beyond the axis), under an opaque fill or
    image painted after them (Boadilla's author box running under the title box, a caption under
    the footline, a legend under a white callout) or at alpha 0 (`opacity=0`). Such a character
    is not text of the slide. It stays in the page's rendering, where it is as hidden as in the
    PDF: render only switches off what classify made native.

    Nor is anything of a PDF layer the document opens with off (`PageObject.shown`: ocgx2's
    hidden answer, animate's `method=ocg` frames but the first), which no render draws: its
    glyphs are hidden, and its fills and images cover nothing (`unshown`)."""

    def __init__(self, page: Page):
        self.page = page
        objects = page.objects()
        self.clips = {po.id: po.clip for po in objects if getattr(po, "clip", None) is not None}
        # what a layer that is off leaves out: ocgx2's white box over a diagram, read as an opaque
        # cover, buried it (and its word 'Answer' read as text)
        self.unshown = frozenset(po.id for po in objects if not po.shown)
        self.rect = page.rect
        # What paints over what came before it: opaque fills and images, in page space. The clip
        # is known only by its box, which may promise more than the clip path lets through (a
        # mindmap's connection bar is clipped to the space between two circles), so something
        # its clip cuts does not count.
        self.covers: list[_Cover] = []
        for d in page.drawings():
            if d["type"] not in ("f", "fs") or d.get("fill") is None or d.get("soft_mask") \
                    or d.get("fill_opacity", 1.0) < 1.0 or d["object"] in self.unshown \
                    or self._cut(d["object"], d["rect"]):
                continue
            items = d["items"]
            box_only = len(items) == 1 and items[0][0] == "re" or _fills_box(items, d["rect"])
            self.covers.append(_Cover(obj=d["object"], box=d["rect"], paints="box" if box_only else "path",
                                      items=[] if box_only else items, even_odd=d.get("even_odd", False)))
        kinds = {po.id: po.type for po in objects}
        for info in page.images():
            # its box is what its clips let show
            if kinds.get(info["object"]) == OBJ_IMAGE and info["object"] not in self.unshown:
                self.covers.append(_Cover(obj=info["object"], box=info["bbox"], paints="image", items=[],
                                          even_odd=False))
        self._polys: dict[int, list[Polygon]] = {}  # cover index -> its path flattened (`_polygons`)
        self.grid: dict[tuple[int, int], list[int]] = {}
        for k, cover in enumerate(self.covers):
            x0, y0, x1, y1 = cover.box
            if x1 - x0 > 4 * self.rect[2] or y1 - y0 > 4 * self.rect[3]:
                continue  # a runaway coordinate: nothing to index
            for gx in range(math.floor(x0 / GRID), math.floor(x1 / GRID) + 1):
                for gy in range(math.floor(y0 / GRID), math.floor(y1 / GRID) + 1):
                    self.grid.setdefault((gx, gy), []).append(k)
        self._opaque: dict[int, bool] = {}
        self._buried: frozenset[int] | None = None  # (`buried_objects`, worked out once)

    def _cut(self, obj: int, rect: Box) -> bool:
        return clip_cuts(rect, self.clips.get(obj))

    def _image_opaque(self, obj: int) -> bool:
        """An image paints over what is under it when nothing in it is see-through and no clip
        cuts it (a clip path is known only by its box)."""
        if obj not in self._opaque:
            im = self.page.embedded_image(obj)
            self._opaque[obj] = im is not None and not (im.transparent or im.blended or im.clipped)
        return self._opaque[obj]

    def _polygons(self, k: int) -> list[Polygon]:
        """The k-th cover's path as polygons (`_flatten`), worked out the first time it is asked."""
        if k not in self._polys:
            self._polys[k] = _flatten(self.covers[k].items)
        return self._polys[k]

    def _covered(self, obj: int, x: float, y: float) -> bool:
        for k in self.grid.get((math.floor(x / GRID), math.floor(y / GRID)), ()):
            cover = self.covers[k]
            if cover.obj <= obj or not _in(cover.box, x, y):
                continue
            if cover.paints == "image":
                if self._image_opaque(cover.obj):
                    return True
            elif cover.paints == "box":
                return True
            elif cover.paints == "path":
                if _winding(self._polygons(k), x, y, cover.even_odd):
                    return True
            else:
                assert_never(cover.paints)
        return False

    def buried(self, obj: int, box: Box) -> bool:
        """Whether a cover painted after object `obj` hides all of `box` (what of it lies on the
        page): an opaque rectangle or image whose box holds it. Cuerna's background draws its
        artwork and then fills the whole page white over it on every frame after the title;
        read, the artwork was a figure, and its crop - the page fill being ground, left out of
        an in-place crop - showed the blue rectangles and arc the PDF never shows over the
        slide's list. A path cover counts only as a rectangle: its box says nothing of a curve."""
        x0, y0, x1, y1 = max(box[0], self.rect[0]), max(box[1], self.rect[1]), \
            min(box[2], self.rect[2]), min(box[3], self.rect[3])
        if x1 < x0 or y1 < y0:
            return False
        for k in self.grid.get((math.floor(x0 / GRID), math.floor(y0 / GRID)), ()):
            cover = self.covers[k]
            if cover.obj <= obj or not (_in(cover.box, x0, y0) and _in(cover.box, x1, y1)):
                continue
            if cover.paints == "box" or cover.paints == "image" and self._image_opaque(cover.obj):
                return True
        return False

    def buried_drawing(self, d: Drawing) -> bool:
        """`buried` for a drawing, its box what its clip lets show and a stroke grown by its width
        (`rect` is the path's, not its ink's; a hairline still draws `BURIED_HAIRLINE`)."""
        rect = d["rect"]
        clip = self.clips.get(d["object"])
        if clip is not None and clip_cuts(rect, clip):
            within = clipped_box(rect, clip)
            if within is None:
                return True
            rect = within
        if d["type"] in ("s", "fs"):
            grow = max(d.get("width", 0.0), BURIED_HAIRLINE)
            rect = (rect[0] - grow, rect[1] - grow, rect[2] + grow, rect[3] + grow)
        return self.buried(d["object"], rect)

    def buried_objects(self) -> frozenset[int]:
        """The page's paths, images and shadings every part of which a later opaque cover hides
        (`buried`): render keeps them switched off, so leaving a cover out of a crop (the page's
        white fill is ground) never shows what the PDF paints over. A cover is drawn after what
        it buries, so of two objects that hide each other (a fill drawn twice) the later one
        stays. Only a fill of a colour covers: a pattern's (Ghostscript's page-size shading
        under each ball bullet, `Drawing.fill_pattern`) has none, and a soft mask or a blend
        mode (`soft_mask`) is no cover either."""
        if self._buried is None:
            drawn: dict[int, bool] = {}
            for d in self.page.drawings():
                drawn[d["object"]] = drawn.get(d["object"], True) and self.buried_drawing(d)
            out = {obj for obj, buried in drawn.items() if buried}
            out |= {info["object"] for info in self.page.images() if self.buried(info["object"], info["bbox"])}
            self._buried = frozenset(out)
        return self._buried

    def hidden(self, ch: Char) -> bool:
        if ch.synthetic or ch.obj == NO_OBJECT:
            return False
        if ch.alpha == 0 or ch.obj in self.unshown:
            return True
        x0, y0, x1, y1 = ch.box
        clip = self.clips.get(ch.obj)
        # Only what lies on the page is judged: a letter the page edge cuts shows its part on
        # the page (an overfull table's "see" and line-end hyphen at the right edge). Counted as
        # hidden, it left the word broken ("se") and a hyphenated word apart ("re source"),
        # while its visible part stayed in the background next to the native box.
        on = hidden = 0
        for fx in SAMPLES:
            for fy in SAMPLES:
                x, y = x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy
                if not _in(self.rect, x, y):
                    continue
                on += 1
                if clip is not None and not _in(clip, x, y) or self._covered(ch.obj, x, y):
                    hidden += 1
        return not on or hidden * len(SAMPLES) ** 2 >= HIDDEN_SAMPLES * on


MARK_PREFIX = "B2S"  # the marked-content tags slides.sty writes around an adopted element


Marks = tuple[RawMark, ...]
"""The B2S marks around one page object, outermost first."""


def page_marks(page: Page) -> dict[int, Marks]:
    """The B2S marks around each page object that has any, outermost first, as (tag, params):
    slides.sty's own (`adopt.SLIDES_MARKS`), others (a tagged PDF's /P, /Span) left out. A form's
    children are inside the marks around the form, which PDFium lists as the form's only."""
    objects = page.objects()
    found: dict[int, Marks] = {}
    for po in objects:  # a form comes before what it holds
        own: Marks = tuple(m for m in getattr(po, "marks", ()) if m[0].startswith(MARK_PREFIX))
        outer = found.get(po.parent, ()) if po.parent is not None else ()
        if outer or own:
            found[po.id] = outer + own
    return found


def printed_widgets(page: Page) -> list[RawWidget]:
    """The form fields `pdf.Document` drew into `page` as a printed page shows them
    (`pdf.printed`, its `Widget` mark around each): what each draws, and the hidden frames sharing
    its place (an animation's poster frame counts the animation's other frames)."""
    objects = page.objects()
    found = [(po.id, v) for po in objects for tag, params in po.marks if tag == MARK
             for k, v in params.items() if k == FRAMES and isinstance(v, int)]
    if not found:
        return []
    bounds = page.object_bounds()
    return [{"bbox": _r(bounds[i], 2), "frames": frames} for i, frames in found]


def widget_warning(index: int, widget: RawWidget) -> str:
    """What a printed form field leaves behind (`printed_widgets`), for the run to say: an
    animation (m8_animate, two TikZ frames and a player) converts as its poster frame only."""
    if widget["frames"]:
        return (f"warning: page {index + 1}: an animation of {widget['frames']} frames is converted as its "
                f"poster frame only, a picture (its other frames and its controls are left out)")
    return f"warning: page {index + 1}: a form field is converted as its printed appearance only, a picture"


LAYERS_NAMED = 6  # layers a warning names; an animation's 100 frames are 100 layers


def layers_warning(index: int, layers: Sequence[str]) -> str:
    """What the PDF's layers off as it opens leave out of a page (raw `layers_off`), for the run
    to say: ocgx2's answer revealed by a click, animate's `method=ocg` frames but the first, a
    `printocg=always` solution are not on the slide, as the PDF shows the page; nothing said so."""
    named = [f"'{name}'" if name else "an unnamed one" for name in layers[:LAYERS_NAMED]]
    if len(layers) > LAYERS_NAMED:
        named.append(f"{len(layers) - LAYERS_NAMED} more")
    if len(layers) == 1:
        which, it = f"layer {named[0]} draws", "it"
    else:
        which, it = f"{len(layers)} layers ({', '.join(named)}) draw", "them"
    return (f"warning: page {index + 1}: what the PDF's {which} is left out, as the PDF opens with {it} "
            f"off (a viewer can turn {it} on: an answer shown on a click, an animation's other frames)")


def page_warnings(page: RawPage) -> list[str]:
    """What a run says of a page it read: its printed form fields (`widget_warning`) and its
    layers left out (`layers_warning`)."""
    out = [widget_warning(page["index"], widget) for widget in page.get("widgets", [])]
    layers = page.get("layers_off", [])
    if layers:
        out.append(layers_warning(page["index"], layers))
    return out


def _marks_json(marks: Marks) -> list[RawMark]:
    return [(tag, dict(params)) for tag, params in marks]


@dataclass(frozen=True, kw_only=True)
class PageSpan:
    """A run of glyphs on one line in one font, size and colour (`spans`): its text as drawn, the
    first glyph's style and origin, the box of its glyphs (combining marks left out), the glyphs
    (word spaces made by `spans` among them, `Char.synthetic`) and the B2S marks around it
    (outermost first; none off an adopted page). `columns`: (pitch, x of its first column's left
    edge) when its line is set on a column grid (`column_grid`), else None."""
    text: str
    font: str
    size: float
    color: int
    alpha: int
    origin: tuple[float, float]
    bbox: Box
    dir: tuple[float, float]
    chars: tuple[Char, ...]
    marks: Marks
    columns: tuple[float, float] | None


def shown_spans(page: Page) -> list[PageSpan]:
    """`spans` of the glyphs that show, the page's characters as PDFium reads them (no Type 3 or
    right-to-left reading) and no marks: what a tool looking at one page wants."""
    return spans(page, Visibility(page), False, page.chars(), {})


def _space(ch: Char, at: tuple[float, float], width: float) -> Char:
    """A word space `width` pt wide from `at` to the glyph `ch`, in its style (synthetic)."""
    box = char_box(at[0], at[1], ch.dir[0], ch.dir[1], width, ch.size, ch.ascent, ch.descent)
    return Char(c=" ", font=ch.font, size=ch.size, color=ch.color, alpha=ch.alpha, origin=at, box=box, dir=ch.dir,
                obj=NO_OBJECT, font_id=ch.font_id, advance=width, synthetic=True, ascent=ch.ascent,
                descent=ch.descent, exact_advance=True, ink=box)


def spans(page: Page, visibility: Sight, hidden: bool, chars: list[Char],
          marks: dict[int, Marks]) -> list[PageSpan]:
    """Runs of glyphs on one line with the same font, size and colour, split at word gaps. Only
    glyphs that show (`Visibility`), or with `hidden` only those on the page that don't. `chars`:
    the page's characters as read (`page_chars`, or `page.chars()`). `marks` (`page_marks`): a
    span never crosses from one B2S mark to another, and carries its own."""
    out: list[PageSpan] = []
    run: list[Char] = []
    x0, y0, x1, y1 = page.rect
    run_grid: list[Columns] = []  # the column grid of the run's glyphs, when they are on one
    # Where the run's last word space is (an index into it), and whether the run ends at its first
    # one: the words on both sides of a glyph of another size kerned back into them (KERNED_BACK).
    cut: list[int] = []
    alone: list[bool] = []

    def mark_of(ch: Char) -> Marks:
        return marks.get(ch.obj, ())

    def flush() -> None:
        if run and any(not ch.synthetic for ch in run):
            text = "".join(ch.c for ch in run)
            # A combining mark sits over the letter before it; its own box (PDFium gives it one,
            # advance included) would stretch the span over the space that follows.
            boxed = [ch for ch in run if not combining_mark(ch.c)] or run
            bx0 = min(ch.box[0] for ch in boxed)
            by0 = min(ch.box[1] for ch in boxed)
            bx1 = max(ch.box[2] for ch in boxed)
            by1 = max(ch.box[3] for ch in boxed)
            first = run[0]
            mark: Marks = next((mark_of(ch) for ch in run if not ch.synthetic), ())
            columns = None
            if run_grid:
                # (the stretch sits centred over its columns: GRID_EM)
                grid = run_grid[0]
                columns = (grid.pitch, grid.cell((bx0 + bx1) / 2 - len(boxed) * grid.pitch / 2))
            out.append(PageSpan(text=text, font=first.font, size=first.size, color=first.color, alpha=first.alpha,
                                origin=first.origin, bbox=(bx0, by0, bx1, by1), dir=first.dir, chars=tuple(run),
                                marks=mark, columns=columns))
        run.clear()
        run_grid.clear()
        cut.clear()
        alone.clear()

    def last_word() -> None:
        """End the run before its last word, which becomes a run of its own (the space between
        the two is read by classify from the gap, as between any spans)."""
        if cut:
            tail = run[cut[0] + 1:]
            del run[cut[0]:]
            flush()
            run.extend(tail)

    # characters outside the page (e.g. the cut-off half of a notes-on-second-screen page)
    shown = [ch for ch in chars
             if not (ch.box[2] <= x0 or ch.box[0] >= x1 or ch.box[3] <= y0 or ch.box[1] >= y1)
             and visibility.hidden(ch) == hidden]
    shown = _variant_ink(_italic_corrections(_ligature_overhang(page, _accent_overhang(page, shown))))
    if not hidden:
        shown = _extension_ink(page, _closing_ink(page, shown))
    # (a size variant is a span of its own, as a CMEX glyph is by its font: its limits and the
    # formula around it are read against it, `RawSpan.variant`)
    variants = {id(ch) for ch in shown if size_variant(ch)}
    tracks: dict[int, float] = {}
    tracked, narrow, tight = tracked_gaps(shown, tracks), narrow_spaces(shown), tight_tracking(shown)
    grid = column_grid(shown)

    def letter_space(at: Char, width: float) -> Char:
        """A no-break space `width` pt wide after the glyph `at` (TRACK_SPACED)."""
        ux, uy = at.dir
        px, py = at.origin[0] + ux * at.advance, at.origin[1] + uy * at.advance
        box = char_box(px, py, ux, uy, width, at.size, at.ascent, at.descent)
        return Char(c=LETTER_SPACE, font=at.font, size=at.size, color=at.color, alpha=at.alpha, origin=(px, py),
                    box=box, dir=at.dir, obj=NO_OBJECT, font_id=at.font_id, advance=width, synthetic=True,
                    ascent=at.ascent, descent=at.descent, exact_advance=True, ink=box)

    prev: Char | None = None
    last_mark: Marks = ()
    for k, ch in enumerate(shown):
        space = None
        # Another element's (or paragraph's) glyphs: its own span, whatever the gap. A space
        # between the two is read by classify from the gap, as between any spans.
        if marks and not ch.synthetic:
            mark = mark_of(ch)
            if prev is not None and mark != last_mark:
                last_mark = mark
                flush()
                run.append(ch)
                prev = ch
                continue
            last_mark = mark
        if prev is not None and (id(ch) in variants or id(prev) in variants):
            flush()
            run.append(ch)
            prev = ch
            continue
        on = grid.get(k)
        if run_grid and on is None and combining_mark(ch.c):
            run.append(ch)  # (over the letter before it, in its column)
            continue
        if run_grid and on is not run_grid[0] or on is not None and not run_grid:
            flush()  # a grid line's glyphs are spans of their own
        if on is not None:
            # On a column grid (column_grid): a stretch's glyphs join, an empty column splits
            # (classify counts the spaces from the columns), and so does a change of style.
            if prev is not None and run:
                style = (ch.font, round(ch.size, 3), ch.color, ch.alpha) != \
                    (prev.font, round(prev.size, 3), prev.color, prev.alpha)
                if style or _empty_column(prev, ch, on.pitch):
                    flush()
            run.append(ch)
            run_grid[:] = [on]
            prev = ch
            continue
        if k in tracked and prev is not None and not combining_mark(ch.c):
            # letterspaced: a tracked gap joins, a word gap is a space (classify reads one between
            # spans); a wide tracking is a no-break space between letters, and one more at a word gap
            spaced = tracks[k] >= TRACK_SPACED and prev.c.strip() and ch.c.strip()
            if spaced:
                ux, uy = ch.dir
                gap = (ch.origin[0] - prev.origin[0]) * ux + (ch.origin[1] - prev.origin[1]) * uy - prev.advance
                run.append(letter_space(prev, tracks[k] * ch.size if tracked[k] else max(0.0, gap)))
            if tracked[k]:
                flush()
            run.append(ch)
            prev = ch
            continue
        if prev is not None and (glue := _cjk_glue(prev, ch)) is not None:
            # TeX's glue between CJK and Latin text (cjk_glue): a six-per-em space in the Latin
            # side's span, whichever comes first
            if (ch.font, round(ch.size, 3), ch.color, ch.alpha) == (prev.font, round(prev.size, 3), prev.color, prev.alpha):
                run.append(glue)
            elif not chinese_or_japanese(prev.c):  # (Latin, then CJK: the glue ends the Latin span)
                run.append(glue)
                flush()
            else:
                flush()
                run.append(glue)
            run.append(ch)
            prev = ch
            continue
        if k in narrow and prev is not None:
            ux, uy = ch.dir
            px, py = prev.origin[0] + ux * prev.advance, prev.origin[1] + uy * prev.advance
            width = ((ch.origin[0] - px) * ux + (ch.origin[1] - py) * uy)
            run.append(_space(ch, (px, py), width))
            run.append(ch)
            prev = ch
            continue
        if prev is not None:
            ux, uy = ch.dir
            px, py = prev.origin[0] + prev.dir[0] * prev.advance, prev.origin[1] + prev.dir[1] * prev.advance
            size = max(ch.size, 0.01)
            gap = ((ch.origin[0] - px) * ux + (ch.origin[1] - py) * uy) / size
            offset = abs((ch.origin[0] - px) * uy - (ch.origin[1] - py) * ux) / size
            style = (ch.font, round(ch.size, 3), ch.color, ch.alpha) != (prev.font, round(prev.size, 3), prev.color, prev.alpha)
            # A glyph back and down by half an em is the next line (\\ with a negative skip stacking
            # 'THE' over 'END' 0.75 em apart): joined, the span read 'THEEND' on one baseline. An
            # accent goes back and up, a TeX under-accent's dot or bar a quarter em down at most.
            dropped = gap < 0 and (ch.origin[1] - py) * ux - (ch.origin[0] - px) * uy > DROPPED_LINE * size
            # A combining mark is drawn on the letter before it, anywhere along it: the pen goes
            # back to that letter's start at most (the holam of אֱלֹהִים stands at its lamed's
            # left edge, 0.65 em back from the lamed's end, and began a span of its own there).
            back = gap + prev.advance / size if combining_mark(ch.c) else gap
            stepped = gap >= 0 and offset > SCRIPT_STEP and not combining_mark(ch.c)
            new_line = ch.dir != prev.dir or offset > NEW_BASELINE or gap > NEW_LINE_GAP or back < BACK_GAP or dropped \
                or stepped
            # (on a tight line a word space is read against the tracking: TIGHT_JOIN)
            join = tight[k] + TIGHT_JOIN if k in tight else JOIN_GAP
            kerned = not new_line and gap < -KERNED_BACK and round(ch.size, 3) != round(prev.size, 3)
            if kerned:
                last_word()  # (the word it is kerned into)
            if new_line or gap >= WORD_GAP:
                flush()
            elif gap >= join and offset < SAME_BASELINE and prev.c != " " and ch.c != " " \
                    and not (_mono(prev.font) and _mono(ch.font) and gap * size < MONO_JOIN_GAP * prev.advance):
                if alone:
                    flush()  # (the word kerned into the glyph before it ends here)
                else:
                    if style:
                        flush()
                    width = gap * size
                    space = _space(ch, (px, py), width)
            elif style:
                flush()
            if kerned:
                alone[:] = [True]
        if alone and ch.c == " ":
            flush()  # (a space character: a PDF that has them)
        if space:
            run.append(space)
        if space or ch.c == " ":
            cut[:] = [len(run) - 1 if space else len(run)]
        run.append(ch)
        # A combining mark is drawn over the letter before it, so the pen stays where that letter
        # left it: lualatex sets \={x} as x plus U+0304, and PDFium gives the mark an advance of
        # its own. Counted, it eats the word space that follows ("x̄and").
        prev = prev if prev is not None and combining_mark(ch.c) else ch
    flush()
    return out


# Small caps (\textsc) in a face that draws them as alternate glyphs of the font itself (fontspec's
# OpenType smcp, newtx's and Roboto's pdfTeX encodings) rather than in a font of their own
# (CMCSC10, LMRomanCaps: `fonts.font_info`). The text layer gives the letter: lowercase where the
# glyph is mapped back to it ('LoRA' in TeX Gyre Pagella under lualatex), its capital where it is
# mapped to that (xelatex's TeX Gyre Termes, Roboto's .sc glyphs under pdflatex): the text read
# 'LORA', 'SMALL CAPS HEADING', and a pull would have written those capitals into the .tex.
SMALL_CAPS_WIDTH = 0.03  # relative advance difference that marks an alternate glyph
SAME_WIDTH = 0.001  # a lowercase letter within this of its default glyph's advance is that glyph
SCALED_SPREAD = 0.01  # letters whose advances all differ from the font's by one factor, within this
# A small capital stands low among the capitals and near the x-height: a capital inked lower than
# SMALL_CAP_TOP of its font's capitals on the page (the second-tallest letter of them: a swash
# capital stands alone, Playfair Display Bold Italic's T 0.86 em over its 0.71) and under
# SMALL_CAP_X of its x-height (the median of its x-height letters) is one, and so is an ascender
# (b d h k l) so low among the ascenders and capitals. Small capitals measured 0.70-0.85 of the
# capitals (Gentium's pointed A the highest) and 0.96-1.28 of the x-height (Cormorant Garamond's
# tiny x the highest) over 22 faces (TeX Gyre, newtx/px, Roboto, Fira, Source Sans, Libertine,
# Charter, Latin Modern, Gentium, Cormorant, Crimson Pro, Playfair; pdflatex, xelatex, lualatex);
# capitals 0.93-1 of the capitals, 1.31-1.42 of the x-height. A capital is never measured against
# an ascender: Gentium's capitals stand at 0.81 of its b, and 'NASA', 'HTTP' and 'I/O' became
# small caps, 'nAsA'. The measures are the font's over the page, not a text object's: lualatex
# sets \addfontfeatures{Letters=SmallCaps}{Real small caps} as an object of its own, all small
# capitals but its R. (Text stretched taller than wide is no small caps by its advances: `scaled`.)
SMALL_CAP_TOP = 0.88
SMALL_CAP_X = 1.3
CAPITALS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
ASCENDERS = frozenset("bdhkl")
TALL_LETTERS = CAPITALS | ASCENDERS
X_HEIGHT = frozenset("acemnorsuvwxz")
# A glyph inked further left of its origin than this (em) has a loose box wider than its advance;
# the backends' glyph boxes differ by up to 1.3 font units (0.014 pt at 10.9 pt, pure's Type 1
# outline bounds against FreeType's), well under it.
INK_LEFT = 0.005


@dataclass(frozen=True, kw_only=True)
class CapHeights:
    """How tall a page's fonts draw their letters, per font name, in ems of each glyph's size:
    `capitals` the second-tallest capital letter, `tall` the same over capitals and ascenders,
    `x_height` the median top of the x-height letters. `regular`: per font name, the font objects
    that drew an ascender at full height. pdfTeX embeds a font's small-caps encoding as a second
    font object of the same name (newtx's TeXGyreTermesX-Regular as fonts 0 and 1), whose default
    glyph for 'o' is the small capital itself (6.01 pt, the lowercase 5.46): a letter of it is
    judged against a regular object's default."""
    capitals: dict[str, float]
    tall: dict[str, float]
    x_height: dict[str, float]
    regular: dict[str, list[int]]


def _upright(ch: Char) -> bool:
    """One letter drawn upright on a level baseline, in a font whose glyph boxes are its
    outlines' (not Type 3, whose boxes are what its procedures declare): its ink says how tall
    it stands."""
    return not ch.synthetic and len(ch.c) == 1 and ch.dir[0] > 0.999 and ch.size > 0 and ch.font != "Type3"


def _ink_top(ch: Char) -> float:
    """How far the glyph's ink rises above its baseline, in ems of its size."""
    return (ch.origin[1] - ch.ink[1]) / ch.size


def _second_tallest(tops: dict[str, dict[str, float]]) -> dict[str, float]:
    """Per font, the top of its second-tallest letter (a font with one letter left out)."""
    return {font: sorted(letters.values())[-2] for font, letters in tops.items() if len(letters) >= 2}


def cap_heights(chars: Sequence[Char]) -> CapHeights:
    """The page's `CapHeights`, from all of its characters."""
    capitals: dict[str, dict[str, float]] = {}
    tall: dict[str, dict[str, float]] = {}
    xs: dict[str, list[float]] = {}
    for ch in chars:
        if not _upright(ch):
            continue
        top = _ink_top(ch)
        for tops, letters in ((capitals, CAPITALS), (tall, TALL_LETTERS)):
            if ch.c in letters:
                mine = tops.setdefault(ch.font, {})
                mine[ch.c] = max(mine.get(ch.c, 0.0), top)
        if ch.c in X_HEIGHT:
            xs.setdefault(ch.font, []).append(top)
    heights = CapHeights(capitals=_second_tallest(capitals), tall=_second_tallest(tall),
                         x_height={font: statistics.median(tops) for font, tops in xs.items()}, regular={})
    regular: dict[str, list[int]] = {}
    for ch in chars:
        if ch.c in ASCENDERS and _small_cap(heights, ch) is False and ch.font_id not in regular.get(ch.font, []):
            regular.setdefault(ch.font, []).append(ch.font_id)
    return dataclasses.replace(heights, regular=regular)


def _small_cap(heights: CapHeights, ch: Char) -> bool | None:
    """Whether a capital or an ascender is drawn as a small capital (`SMALL_CAP_TOP`,
    `SMALL_CAP_X`); None for another letter, or one with nothing to measure it against."""
    if not _upright(ch) or ch.c not in TALL_LETTERS:
        return None
    tallest = (heights.capitals if ch.c in CAPITALS else heights.tall).get(ch.font)
    x_height = heights.x_height.get(ch.font)
    if not tallest or not x_height:
        return None
    top = _ink_top(ch)
    return top < SMALL_CAP_TOP * tallest and top < SMALL_CAP_X * x_height


def _measured(ch: Char) -> bool:
    """A letter whose advance is its glyph's (`Char.exact_advance`): not a ligature (one glyph
    for 'ﬀ', its default another's), and no ink left of its origin, which PDFium's loose box
    takes in: lualatex's j after f in TeX Gyre Pagella came out 2.98 pt for 2.55."""
    return _upright(ch) and ch.c.isalpha() and ch.exact_advance and unicodedata.normalize("NFKC", ch.c) == ch.c \
        and ch.ink[0] >= ch.origin[0] - INK_LEFT * ch.size


def _default_font(heights: CapHeights, ch: Char) -> int:
    """The font object whose default glyph a letter is judged against: its own, unless only
    other objects of its font name are known to draw the regular glyphs (`CapHeights.regular`)."""
    regular = heights.regular.get(ch.font, [])
    return ch.font_id if ch.font_id in regular or not regular else regular[0]


def _words(s: PageSpan) -> list[tuple[int, int]]:
    """The span's words as (start, end) indices into its characters: the runs between spaces."""
    out: list[tuple[int, int]] = []
    start = 0
    for k, ch in enumerate(s.chars):
        if ch.c.isspace():
            if k > start:
                out.append((start, k))
            start = k + 1
    if len(s.chars) > start:
        out.append((start, len(s.chars)))
    return out


def _cut(s: PageSpan, chars: Sequence[Char]) -> PageSpan:
    """The span of some of `s`'s characters (a run of its words), as `spans` makes one."""
    boxed = [ch for ch in chars if not combining_mark(ch.c)] or list(chars)
    first = chars[0]
    return PageSpan(text="".join(ch.c for ch in chars), font=first.font, size=first.size, color=first.color,
                    alpha=first.alpha, origin=first.origin,
                    bbox=(min(ch.box[0] for ch in boxed), min(ch.box[1] for ch in boxed),
                          max(ch.box[2] for ch in boxed), max(ch.box[3] for ch in boxed)),
                    dir=first.dir, chars=tuple(chars), marks=s.marks, columns=s.columns)


def small_caps_spans(page: Page, runs: Sequence[PageSpan], heights: CapHeights,
                     decoded: set[int]) -> list[tuple[PageSpan, bool]]:
    """The spans, each with whether it is set in small caps: a span cut where that changes, and
    a small capital the text layer gives as its capital written as its lowercase letter (Slides'
    small caps draw that one). Judged word by word, as \\textsc sets them: a span is a whole line
    where word spaces are under WORD_GAP (Heros, Termes, Pagella: 0.25-0.28 em), and one vote
    over it flagged 'Real small caps and TeXsc Small Caps here.' whole, or missed Heros' line.

    A letter votes for small caps when it is a small capital by its ink (`_small_cap`), or a
    lowercase letter off its default glyph's advance by SMALL_CAPS_WIDTH or more; for the letter
    as it is when it is an ascender at full height, or a lowercase letter at its default advance
    (within SAME_WIDTH); a capital at full height has no say (\\textsc{LoRA}). A word with no say
    or as many votes either way (Heros' small 'a' and 'p' are its lowercase widths within 1.6%)
    follows the nearest words on its line in its font that have one, when they all are small
    caps ('Caps' in \\textsc{Small Caps Heading}). Every letter off its default advance by one
    factor is text scaled across (an included figure stretched wider than tall: 'Likelihood' at
    0.95, a legend at 1.162), its glyphs the font's own: no small caps. Only letters set level
    are judged: a turned glyph's advance is read off the upright box around it (`pdf.Char.
    advance`), longer than the glyph - TikZ's rotate=20 'Tilted' read as small caps. A TeX bitmap
    font's small caps are a font of their own (ECCC1095): its letters (`decoded`) have no say."""
    judged = [ch for s in runs for ch in s.chars if _measured(ch) and ch.font_id not in decoded]
    widths = dict(zip((id(ch) for ch in judged),
                      page.glyph_widths([(_default_font(heights, ch), ch.c, ch.size) for ch in judged])))

    def vote(ch: Char) -> int:
        """+1 for small caps, -1 for the letter as it is, 0 for no say."""
        if ch.font_id in decoded:
            return 0
        small = _small_cap(heights, ch)
        if small is not None:
            return 1 if small else -1 if ch.c in ASCENDERS else 0
        default = widths.get(id(ch))
        if not default or not ch.c.islower():
            return 0
        off = abs(ch.advance - default) / max(default, 0.01)
        return 1 if off > SMALL_CAPS_WIDTH else -1 if off <= SAME_WIDTH else 0

    def scaled(s: PageSpan) -> bool:
        """Every letter off its default advance by one factor (capitals too: \\scalebox{1}[0.6]
        draws NASA's capitals as low as small capitals, each 1.29 times its width at the size)."""
        ratios = [ch.advance / max(default, 0.01) for ch in s.chars if (default := widths.get(id(ch)))]
        return len(ratios) >= 2 and max(ratios) <= (1 + SCALED_SPREAD) * min(ratios) \
            and abs(ratios[0] - 1) > SAME_WIDTH

    # the page's words in span order: (span index, start, end, votes)
    words: list[tuple[int, int, int, int]] = []
    for i, s in enumerate(runs):
        flat = scaled(s)
        words += [(i, a, b, 0 if flat or sum(ch.c.isalpha() for ch in s.chars[a:b]) < 2 else
                   sum(vote(ch) for ch in s.chars[a:b])) for a, b in _words(s)]

    def same_line(j: int, k: int) -> bool:
        p, q = runs[words[j][0]], runs[words[k][0]]
        return p.font == q.font and p.dir == q.dir and \
            abs(p.origin[1] - q.origin[1]) <= SAME_BASELINE * max(p.size, q.size, 0.01)

    def nearest(k: int, step: int) -> int:
        """The votes of the nearest word on k's line in its font that has any, 0 for none."""
        j = k + step
        while 0 <= j < len(words) and same_line(j, k):
            if words[j][3]:
                return words[j][3]
            j += step
        return 0

    flags: list[bool] = []
    for k, (_, _, _, votes) in enumerate(words):
        around = [v for v in (nearest(k, -1), nearest(k, 1)) if v] if not votes else [votes]
        flags.append(bool(around) and all(v > 0 for v in around))

    out: list[tuple[PageSpan, bool]] = []
    at = 0
    for i, s in enumerate(runs):
        mine: list[tuple[int, int, bool]] = []
        while at < len(words) and words[at][0] == i:
            mine.append((words[at][1], words[at][2], flags[at]))
            at += 1
        chars = list(s.chars)
        for a, b, flag in mine:
            for k in range(a, b) if flag else ():
                if chars[k].c.isupper() and _small_cap(heights, chars[k]):
                    chars[k] = dataclasses.replace(chars[k], c=chars[k].c.lower())
        if not mine or s.columns is not None or all(flag == mine[0][2] for _, _, flag in mine):
            # (a line on a column grid stays one span: its columns count from its first glyph)
            whole = s if chars == list(s.chars) else _cut(s, chars)
            out.append((whole, sum(1 if flag else -1 for _, _, flag in mine) > 0))
            continue
        start = 0
        for n, (_, b, flag) in enumerate(mine):
            if n + 1 == len(mine):
                out.append((_cut(s, chars[start:]), flag))
            elif mine[n + 1][2] != flag:
                # (the space between the two is read from the gap, as between any spans)
                out.append((_cut(s, chars[start:b]), flag))
                start = mine[n + 1][0]
    return out


def _opacity(v: float | None) -> float:
    """A drawing's fill or stroke opacity; 1 when the backend says nothing (0 is fully transparent)."""
    return 1.0 if v is None else v


def _visible(d: Drawing) -> tuple[Drawing, DrawingType] | None:
    """What of a drawing shows, and so its type: a fill or stroke at opacity 0 (a tikz node drawn
    with opacity=0 on an overlay step) is left out, and a drawing with neither is none. A fill
    that paints a pattern is a picture, not a drawing's colour (`_pattern_pieces`)."""
    fill = d["type"] in ("f", "fs") and not d.get("fill_pattern") and _opacity(d.get("fill_opacity")) > 0
    stroke = d["type"] in ("s", "fs") and _opacity(d.get("stroke_opacity")) > 0
    if fill and stroke:
        return d, "fs"
    if not (fill or stroke):
        return None
    shown: DrawingType = "f" if fill else "s"
    if d["type"] == shown:
        return d, shown
    part = d.copy()
    part["type"] = shown
    if fill:  # (what the stroke alone says)
        part.pop("color", None)
        part.pop("stroke_opacity", None)
        part.pop("width", None)
        part.pop("dash", None)
        part.pop("dash_phase", None)
        part.pop("cap", None)
    else:
        part.pop("fill", None)
        part.pop("fill_opacity", None)
        part.pop("even_odd", None)
    return part, shown


# xdvipdfmx draws a rule (\vrule, \rule) as one stroked line along it, as wide as the rule is
# thick, where pdfTeX fills its rectangle: beamer's square item bullet came out a line 0 pt wide
# ([42.29, 103.22, 42.29, 108.06], width 4.84, butt caps; ML m_sqd_xelatex.pdf), no mark the
# vector-bullet test could take (0.25 em <= w), and the list lost its bullets. A straight, solid,
# axis-aligned stroke whose ink is at least half as wide as it is long draws a box: it is read as
# the filled rectangle it inks, its ends where its caps put them (butt at the line's ends, a
# projecting square w/2 past them). A round cap inks no box: TikZ's dot idiom
# (`\draw[line width=4pt, line cap=round] (0,0)--(0.05,0)`, codereview4 rc.pdf) is a 5.4 x 4 pt
# stadium, which read as a 1.42 x 3.99 box made an itemize of such bullets one picture; it stays a
# stroke, as it was before rules were boxes. Rules of a table are hairlines along their length
# (0.4 pt over 20 pt and more) and stay lines; half is the aspect the vector-bullet test takes (2:1).
RULE_BOX = 0.5


def _rule_box(d: Drawing) -> Drawing:
    """A stroke that is a rule drawn as a line (xdvipdfmx), as the filled rectangle it inks, or `d`."""
    items, width, cap = d["items"], d.get("width") or 0.0, d.get("cap", "butt")
    if d["type"] != "s" or len(items) != 1 or any(v > 0 for v in d.get("dash", ())) or cap == "round":
        return d
    item = items[0]
    if item[0] != "l":
        return d
    (ax, ay), (bx, by) = item[1], item[2]
    length = math.hypot(bx - ax, by - ay)
    reach = width / 2 if cap == "square" else 0.0  # how far past each end the ink goes
    if length < 0.01 or width < RULE_BOX * (length + 2 * reach) or min(abs(bx - ax), abs(by - ay)) > 0.01:
        return d
    half_x, half_y = (width / 2, reach) if abs(bx - ax) <= 0.01 else (reach, width / 2)
    rect = (min(ax, bx) - half_x, min(ay, by) - half_y, max(ax, bx) + half_x, max(ay, by) + half_y)
    return fill_drawing(items=[("re", rect)], rect=rect, even_odd=False, fill=d.get("color"),
                        pattern=bool(d.get("stroke_pattern")),
                        fill_opacity=_opacity(d.get("stroke_opacity")), obj=d["object"],
                        soft_mask=bool(d.get("soft_mask")))


def _pattern_pieces(drawings: list[Drawing], clips: Mapping[int, Box | None]) -> list[tuple[Drawing, tuple[int, int, int, int]]]:
    """The fills that paint a pattern (`Drawing.fill_pattern`), each with what its clip lets show
    of its path on whole points: a shading as `sh` draws it, which is how PDFium reports one
    (`ImageInfo`). Ghostscript writes pgf's shadings as such fills, where pdfTeX writes `sh` in a
    form: beamer's ball bullet is `/Pattern cs /R7 scn 22.1 118.8 5.1 5.1 re f`, a block's title
    shading another 349 x 4 pt `re f`, read as opaque white squares and a white panel. As pieces
    they read as pdfTeX's ([22, 118, 28, 124] for the ball's [22.1, 118.8, 27.3, 123.9])."""
    out: list[tuple[Drawing, tuple[int, int, int, int]]] = []
    for d in drawings:
        if d["type"] not in ("f", "fs") or not d.get("fill_pattern") or _opacity(d.get("fill_opacity")) <= 0:
            continue
        rect: Box | None = d["rect"]
        clip = clips.get(d["object"])
        if clip is not None and clip_cuts(d["rect"], clip):
            rect = clipped_box(d["rect"], clip)
        if rect is not None:
            x0, y0, x1, y1 = rect
            out.append((d, (math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1))))
    return out


def _shadow_pieces(drawings: list[Drawing], clips: Mapping[int, Box | None]) -> list[tuple[int, int, int, int]]:
    """Beamer's block shadows: a black rectangle under a soft mask whose shadings fade its
    edges, offset right and down from the panel painted over it. The mask contents are not
    page objects, so the visible parts of the shadow (right of and below the panel) are
    reported as shading pieces on whole points, as the shadings themselves would be. The
    rectangle is what its clip lets show of it: cairo (pdftocairo -pdf) writes it on whole
    points, [11, 115, 360, 149], clipped to pdfTeX's [11.37, 115.96, 359.28, 148.67], 3.99 pt
    right of and below the panel."""
    pieces: list[tuple[int, int, int, int]] = []
    for i, m in enumerate(drawings):
        if not m.get("soft_mask") or m["type"] != "f":
            continue
        shown: Box | None = m["rect"]
        clip = clips.get(m["object"])
        if clip is not None and clip_cuts(m["rect"], clip):
            shown = clipped_box(m["rect"], clip)
        if shown is None:
            continue
        mx0, my0, mx1, my1 = shown
        for p in drawings[i + 1:]:
            if p["type"] not in ("f", "fs") or p.get("soft_mask") or _opacity(p.get("fill_opacity")) < 1.0:
                continue
            px0, py0, px1, py1 = p["rect"]
            dx, dy = mx1 - px1, my1 - py1
            if 0.5 <= dx <= 8 and abs(dx - dy) <= 0.25 and abs(mx0 - px0 - dx) <= 0.25 and my0 < py1 - dy:
                pieces.append((math.floor(px1), math.floor(my0), math.ceil(mx1), math.ceil(my1)))
                pieces.append((math.floor(mx0), math.floor(py1), math.ceil(mx1), math.ceil(my1)))
                break
    return pieces


# A character's size is Tf times its text matrix, which is its em only when its font maps one em
# to one unit of text space: a Type 3 font's own FontMatrix need not. Ghostscript (ps2pdf of
# dvips' bitmap fonts) gives every font glyph units of one 600 dpi pixel, 0.12 pt: Tf 10.95 with
# FontMatrix 0.0109589, Tf 8 with 0.015, but CMMI's at Tf 0.12 with [1 0 0 -1], so its x, y, a
# came out 0.12 pt spans 0.1 pt tall (codereview t10/t3.pdf) that classify left in the background
# and Slides would draw invisible. Such a glyph advances 23-46 of those "ems"; over the 433 built
# and hunt PDFs no other character advanced more than 1.8 em of its size (CMEX's operators 1.44).
EM_ADVANCE = 8.0


def _em_sizes(chars: list[Char]) -> list[Char]:
    """The characters with each Type 3 font whose glyphs advance more than EM_ADVANCE of their
    size scaled to its em. A bitmap font is drawn at one size, so the scale is the font's: the
    median over its characters of the size of the nearest character on the same baseline in a
    font that is no such (the + beside a math x, the = beside a subscript i), else the page's most
    common size over the size drawn. The font's ascent and descent are in the same false em
    (CMMI's FontBBox [0 0 1 -1], one pixel): they take those of a font that says nothing
    (`pdf.api.font_metrics`)."""
    odd = {ch.font_id for ch in chars if ch.font == "Type3" and not ch.synthetic and 0 < ch.size
           and ch.advance > EM_ADVANCE * ch.size}
    if not odd:
        return chars
    sized = [ch for ch in chars if ch.font_id not in odd and not ch.synthetic and ch.size > 0]
    if not sized:
        return chars
    scales: dict[int, list[float]] = {}
    for ch in chars:
        if ch.font_id not in odd or ch.synthetic or ch.size <= 0:
            continue
        (cx, cy), (ux, uy) = ch.origin, ch.dir
        level = [(abs((o.origin[0] - cx) * ux + (o.origin[1] - cy) * uy), o.size) for o in sized
                 if o.dir == ch.dir and abs((o.origin[0] - cx) * uy - (o.origin[1] - cy) * ux) <= SAME_BASELINE * o.size]
        if level:
            scales.setdefault(ch.font_id, []).append(min(level)[1] / ch.size)
    counts: dict[float, int] = {}
    for ch in sized:
        counts[ch.size] = counts.get(ch.size, 0) + 1
    common = max(counts, key=lambda s: (counts[s], s))
    ascent, descent = font_metrics(0.0, 0.0, b"")
    out: list[Char] = []
    for ch in chars:
        if ch.font_id not in odd or ch.synthetic or ch.size <= 0:
            out.append(ch)
            continue
        found = scales.get(ch.font_id)
        size = ch.size * statistics.median(found) if found else common
        out.append(dataclasses.replace(ch, size=size, ascent=ascent, descent=descent, box=char_box(
            ch.origin[0], ch.origin[1], ch.dir[0], ch.dir[1], ch.advance, size, ascent, descent)))
    return out


# OT1 has no low quotes: babel's \quotedblbase (ngerman's „, \glqq) and \quotesinglbase draw
# ” and ’ lowered in a box of their own, kerned -0.04 em into the word they open. The lowered ”
# (0.61 em under its words: 122.55 against 115.88 in CMSS10 at 10.91, ML m_de_q.pdf) joined its
# word, whose span took its origin: the line split there and its pieces scrambled ('Er sagte' then
# 'Welt“ und ging nach Hause. ”Hallo'). Such a mark - ” or ’ whose next glyph, of its size, starts
# within LOW_QUOTE_GAP of its advance on a baseline LOW_QUOTE_DROP above it - is the low quote it
# draws, on that baseline. T1 has „ itself; a ” a word follows on its own baseline is no low one.
LOW_QUOTES = {"”": "„", "’": "‚"}
LOW_QUOTE_DROP = (0.4, 0.8)    # em under the next glyph's baseline
LOW_QUOTE_GAP = 0.15           # em either way of touching


def _low_quotes(chars: list[Char]) -> list[Char]:
    """The characters with each ” or ’ drawn as an OT1 low quote read as „ or ‚ on the baseline
    of the word it opens (LOW_QUOTES)."""
    out = list(chars)
    for k, ch in enumerate(chars[:-1]):
        nxt = chars[k + 1]
        if ch.c not in LOW_QUOTES or ch.synthetic or nxt.synthetic or ch.dir != (1.0, 0.0) or nxt.dir != ch.dir \
                or ch.size <= 0 or abs(nxt.size - ch.size) > 0.01 * ch.size:
            continue
        gap = (nxt.origin[0] - ch.origin[0] - ch.advance) / ch.size
        drop = (ch.origin[1] - nxt.origin[1]) / ch.size
        if abs(gap) <= LOW_QUOTE_GAP and LOW_QUOTE_DROP[0] <= drop <= LOW_QUOTE_DROP[1]:
            x, y = ch.origin[0], nxt.origin[1]
            out[k] = dataclasses.replace(ch, c=LOW_QUOTES[ch.c], origin=(x, y), box=char_box(
                x, y, 1.0, 0.0, ch.advance, ch.size, ch.ascent, ch.descent))
    return out


# A mark TeX builds from a glyph of its own over or under a letter: OT1's \accent (¨ then O,
# kerned back -0.62 em over a capital, past BACK_GAP: 'Osterreicḧ'), \c and T1's \k set after a
# letter taller than 1ex by \ooalign (S then ¸: 'Si̧şli', 'us̨as'), T1's \textcommabelow (s then a
# script-size comma 0.14 em down: SFSS0600 at 5.98 under SFSS1095 at 10.91, multilingual
# m_baltic.pdf) and \textcommaabove (‘ 0.31 em up before g). classify composed the mark with the
# next letter in reading order, which was the wrong one for a mark set after its letter
# ('Ca̧ marche', 'Arhus,̊'); a raised accent kept its own baseline, splitting its word or eating
# the word space before it ('andÎle-de-France'); a comma left the word an overprint hole
# ('Brâncus ,'). The letter is the neighbour (before or after it in the content) whose room - its
# advance and its ink - holds the middle of the mark's ink, of the mark's font in the same face
# (CM's accents over a math letter come from another font: \hat x stays classify's), on the
# baseline the mark's kind allows: the precomposed letter (NFC), its ink the two together.
BUILT_ABOVE = (-SAME_BASELINE, 0.5)    # em the mark's baseline is above its letter's: OT1 over a capital 0.25
BUILT_BELOW = (-SAME_BASELINE, SAME_BASELINE)  # a cedilla or an ogonek on its letter's baseline
COMMA_BELOW = (-0.3, -SAME_BASELINE)   # \textcommabelow: 0.31 ex down
COMMA_ABOVE = (0.1, 0.5)               # \textcommaabove: 0.31 em up
COMMA_SIZE = 0.8                       # a script-size comma's size over its letter's (0.55)
BELOW_MARKS = {"¸": "̧", "˛": "̨"}
COMMA_MARKS = ("̦", "̧")     # ș ț take a comma below, ķ ļ ņ ŗ a cedilla (drawn as one)


def _built_mark(mark: Char, letter: Char) -> str | None:
    """The precomposed letter `mark` draws over or under `letter` when TeX built it from the two
    (`BUILT_ABOVE`...), else None."""
    if letter.synthetic or letter.dir != mark.dir or len(letter.c) != 1 or not letter.c.isalpha() \
            or letter.size <= 0 or re.sub(r"\d+", "", letter.font) != re.sub(r"\d+", "", mark.font) \
            or font_info(letter.font).family == "math":
        return None
    raise_ = (letter.origin[1] - mark.origin[1]) / letter.size
    same_size = abs(mark.size - letter.size) <= 0.01 * letter.size
    small = mark.size <= COMMA_SIZE * letter.size
    above = (mark.ink[1] + mark.ink[3]) < (letter.ink[1] + letter.ink[3])
    marks: tuple[str, ...] = ()
    if mark.c in BELOW_MARKS and same_size and not above and BUILT_BELOW[0] <= raise_ <= BUILT_BELOW[1]:
        marks = (BELOW_MARKS[mark.c],)
    elif mark.c in ACCENTS and mark.c not in BELOW_MARKS and same_size and above \
            and BUILT_ABOVE[0] <= raise_ <= BUILT_ABOVE[1] and not (mark.c == "`" and font_info(mark.font).family == "mono"):
        marks = (ACCENTS[mark.c],)
    elif mark.c == "," and small and not above and COMMA_BELOW[0] <= raise_ <= COMMA_BELOW[1]:
        marks = COMMA_MARKS
    elif mark.c == "‘" and small and above and letter.c == "g" and COMMA_ABOVE[0] <= raise_ <= COMMA_ABOVE[1]:
        marks = ("̧",)  # (ģ is g with a cedilla, which its faces draw as a turned comma above)
    middle = (mark.ink[0] + mark.ink[2]) / 2
    if not marks or mark.ink[2] <= mark.ink[0] or \
            not min(letter.ink[0], letter.origin[0]) <= middle <= max(letter.ink[2], letter.origin[0] + letter.advance):
        return None
    base = "ij"["ıȷ".index(letter.c)] if letter.c in "ıȷ" and marks[0] not in BELOW_MARKS.values() else letter.c
    return next((one for one in (unicodedata.normalize("NFC", base + m) for m in marks) if len(one) == 1), None)


def _built_accents(chars: list[Char]) -> list[Char]:
    """The characters with each mark TeX built over or under a letter from a glyph of its own
    (`_built_mark`) composed into that letter, the mark itself gone."""
    if not any(ch.c in ACCENTS or ch.c in ",‘" for ch in chars):
        return chars
    out: list[Char | None] = list(chars)
    for k, mark in enumerate(chars):
        if mark.synthetic or mark.dir != (1.0, 0.0) or not (mark.c in ACCENTS or mark.c in ",‘"):
            continue
        middle = (mark.ink[0] + mark.ink[2]) / 2
        found: list[tuple[float, int, str]] = []
        for j in (k - 1, k + 1):
            letter = out[j] if 0 <= j < len(out) else None
            composed = _built_mark(mark, letter) if letter is not None else None
            if letter is not None and composed is not None:
                found.append((abs((letter.ink[0] + letter.ink[2]) / 2 - middle), j, composed))
        if found:
            _, j, composed = min(found)
            letter = out[j]
            if letter is not None:
                ink = (min(letter.ink[0], mark.ink[0]), min(letter.ink[1], mark.ink[1]),
                       max(letter.ink[2], mark.ink[2]), max(letter.ink[3], mark.ink[3]))
                out[j] = dataclasses.replace(letter, c=composed, ink=ink)
                out[k] = None
    return [ch for ch in out if ch is not None]


# OT1 has no ł or Ł: \l and \L overprint l and L with Computer Modern's slot-32 stroke, a glyph
# with no Unicode that reads as U+FFFD (`api.dropped_stroke` brings back the one PDFium's text page
# drops after a word space). Its origin is the letter's (0.01 pt off for ł, 0.22 for Ł in CMSS10
# at 10.91); left apart, 'Wroc�law' was a hole picture and Łukasz read Lukasz. A U+FFFD a glyph of
# its text object and size starts within STROKE_SHIFT of, on its baseline, is the stroke of
# STROKED's letter: the two are that one character, the letter's advance, both glyphs' ink.
STROKED = {"l": "ł", "L": "Ł"}
STROKE_SHIFT = 0.05   # em


def _polish_strokes(chars: list[Char]) -> list[Char]:
    """The characters with each OT1 stroke and the l or L it overprints read as ł or Ł (STROKED)."""
    out: list[Char] = []
    k = 0
    while k < len(chars):
        ch = chars[k]
        nxt = chars[k + 1] if k + 1 < len(chars) else None
        if ch.c == "�" and nxt is not None and nxt.c in STROKED and not ch.synthetic and not nxt.synthetic \
                and nxt.obj == ch.obj and ch.dir == (1.0, 0.0) and nxt.dir == ch.dir and ch.size > 0 \
                and abs(nxt.size - ch.size) <= 0.01 * ch.size \
                and abs(nxt.origin[0] - ch.origin[0]) <= STROKE_SHIFT * ch.size \
                and abs(nxt.origin[1] - ch.origin[1]) <= SAME_BASELINE * ch.size:
            ink = box_union(nxt.ink, ch.ink) if ch.ink[2] > ch.ink[0] else nxt.ink
            out.append(dataclasses.replace(nxt, c=STROKED[nxt.c], ink=ink))
            k += 2
            continue
        # (a stroke at its letter's very origin is one glyph with it to the backend, as a ligature)
        out.append(dataclasses.replace(ch, c=STROKED[ch.c[1]]) if len(ch.c) == 2 and ch.c[0] == "\ufffd"
                   and ch.c[1] in STROKED else ch)
        k += 1
    return out


def page_chars(page: Page) -> tuple[list[Char], set[int]]:
    """The page's characters, those in bitmap TeX fonts (Type 3: pdflatex without cm-super) read
    as their encoding says and named for their TeX font (`type3`), right-to-left lines as the page
    draws them (`bidi.visual_chars`), and the font ids read as TeX fonts; a character whose size
    is no em of its font at its em (`_em_sizes`), OT1's lowered ” and ’ as „ and ‚ (`_low_quotes`),
    its stroked l and L as ł and Ł (`_polish_strokes`), a mark TeX built from a glyph of its own as
    its precomposed letter (`_built_accents`)."""
    chars = page.chars()
    found = type3.page_fonts(chars)
    read = _em_sizes(type3.decode(chars, found) if found else chars)
    return bidi.visual_chars(_built_accents(_low_quotes(_polish_strokes(read)))), set(found)


class Reading:
    """A PDF opened once for the passes that read its pages one after the other (`notes.prepare_read`
    finding the speaker notes, then `extract_read`): one Document, so PDFium's text pages, object
    walks and path traces are made once, and each page's characters (`page_chars`) are read once.
    Nothing changes a Char once read (`dataclasses.replace` makes another), so passes share them;
    each answer is a list of its own. PDFium is not thread-safe: a Reading stays on the thread
    that opened it."""

    def __init__(self, pdf: Path) -> None:
        self.pdf = pdf
        self.doc: PdfDocument = Document(pdf)
        self._chars: dict[int, tuple[list[Char], set[int]]] = {}

    def page_chars(self, page: Page) -> tuple[list[Char], set[int]]:
        """`page_chars` of `page`, a page of this Reading's document."""
        if page.index not in self._chars:
            self._chars[page.index] = page_chars(page)
        chars, decoded = self._chars[page.index]
        return list(chars), set(decoded)

    def close(self) -> None:
        self._chars.clear()
        self.doc.close()

    def __enter__(self) -> "Reading":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


# U+2010 HYPHEN (Calibri's, fontspec's): the Google substitutes have no glyph for it, and Slides
# drew it from a fallback font, wide and with room around it. U+2011 NON-BREAKING HYPHEN is what
# xdvipdfmx's ToUnicode gives fontspec's Cambria and Palatino Linotype for the '-' the source
# typed (lang_v1, lang_v3 'Spear-Danes'): Caladea and PT Serif lack it too, and Slides drew a
# short dash raised off the hyphen's height.
HYPHENS = str.maketrans({"‐": "-", "‑": "-"})
# Inferior figures a text font's ToUnicode gives its old-style small-cap figures (Palatino
# Linotype with Numbers=OldStyle in \textsc: 'Du sublime (1674)' reads 'DU SUBLIME ₍₁₆₇₄₎').
INFERIORS = str.maketrans("₀₁₂₃₄₅₆₇₈₉₍₎", "0123456789()")
INFERIOR_RUN = re.compile(r"[₀-₉₍₎]+")
# eurosym's fonts (feymr10, feymo10, feyml10, feybr10, feybo10, feybl10: \euro = \officialeuro,
# \EUR) draw the euro as their letter 'e' (the program's 'dup 101 /e put'), and dvips' ToUnicode
# says U+0065: '\EUR{8.50}' read 'e 8.50', 'k\euro' 'ke' (hunt talks2-3). Their A, B and C are
# \geneuro's bars, drawn over a C of the text font: no character of their own.
EURO_FONT = re.compile(r"(?:TeX-)?fey[bm][rol]10", re.IGNORECASE)


def readable(text: str, font: str) -> str:
    """A span's text as its words: ligatures as letters, U+2010/U+2011 as '-', eurosym's 'e' as
    '€', and in a text font a run of inferior figures that no letter or closing bracket carries
    (CO₂ and x₁ keep theirs: '§₂₅', ',₁₈₉₉', '₍₁₆₇₄₎') as the figures they are."""
    text = text.translate(LIGATURES).translate(HYPHENS)
    if EURO_FONT.fullmatch(font):
        text = text.replace("e", "€")
    if font_info(font).family == "math" or not INFERIOR_RUN.search(text):
        return text

    def figures(m: re.Match[str]) -> str:
        run = m.group()
        before = text[m.start() - 1] if m.start() else None
        # (at the span's start the letter may be the span before's: a lone figure stays)
        carried = before.isalnum() or before in ")]}" if before else len(run) < 2
        return run if carried and "₍" not in run else run.translate(INFERIORS)
    return INFERIOR_RUN.sub(figures, text)


def _image(image_id: str, bbox: Iterable[float], px: list[float], marks: Marks | None, digest: str,
           drawing: str | None) -> RawImage:
    image: RawImage = {"id": image_id, "bbox": _r(bbox, 2), "px": px}
    if marks is not None:
        image["marks"] = _marks_json(marks)
    if digest:
        image["digest"] = digest
    if drawing is not None:
        image["drawing"] = drawing
    return image


def _drawing(drawing_id: str, d: Drawing, shown: DrawingType, marks: Marks | None,
             clip: Box | None, words_before: int) -> RawDrawing | None:
    """A drawing as raw.json writes it, its box what its clip (`PageObject.clip`) lets show; None
    when the clip lets nothing of it show. A TikZ `\\clip`'s fill and the page of a PDF figure
    included with trim and clip reach past what shows: read at their paths' boxes, the fill of
    a 3 x 2 cm clip beside an itemize was a panel 0.25 W wide past the page's left edge
    ([-32.7, 46.8, 194.1, 188.5] for [24, 117, 109, 175] shown), over the list's bullets. A cut
    drawing says so (`clipped`): its path's points still lie where the path goes. It says how
    many of the page's spans are drawn before it (`words_before`)."""
    rect, cut = d["rect"], False
    if clip is not None and clip_cuts(rect, clip):
        within = clipped_box(rect, clip)
        if within is None:
            return None
        rect, cut = within, True
    width = d.get("width")
    out: RawDrawing = {
        "id": drawing_id, "type": shown, "items": "".join(item[0] for item in d["items"]),
        "bbox": _r(rect, 2), "fill": _hex(d.get("fill")), "stroke": _hex(d.get("color")),
        "width": round(width, 2) if width else None,
        "fill_opacity": round(_opacity(d.get("fill_opacity")), 3),
        "stroke_opacity": round(_opacity(d.get("stroke_opacity")), 3),
        "soft_mask": bool(d.get("soft_mask")),  # a soft mask or a blend mode (multiply)
        "corners": {} if cut else _rounded_corners(d),  # (the bbox's corners are the clip's)
        "path": _path(d),
    }
    if cut:
        out["clipped"] = True
    if "f" in shown and d.get("even_odd", False):
        out["even_odd"] = True
    out["words_before"] = words_before
    dash = d.get("dash", ())
    if "s" in shown and any(v > 0 for v in dash):
        out["dash"] = [round(v, 2) for v in dash]
    if marks is not None:
        out["marks"] = _marks_json(marks)
    return out


def _link(link: Link) -> RawLink:
    bbox = _r(link["bbox"], 2)
    uri = link.get("uri")
    if isinstance(uri, str):
        return {"bbox": bbox, "uri": uri}
    page = link.get("page")
    if isinstance(page, int):
        return {"bbox": bbox, "page": page}
    raise ValueError(f"a link with neither a URI nor a page: {link}")


def extract_page(page: Page, label: str) -> RawPage:
    return _extract_page(page, label, page_chars(page))


ON_PAGE = 0.05  # pt: how far a span, image, drawing or link must reach onto the page to be read


def _extract_page(page: Page, label: str, read: tuple[list[Char], set[int]]) -> RawPage:
    """`extract_page` with the page's `page_chars` read (`Reading.page_chars`)."""
    n = page.index
    out_spans: list[RawSpan] = []
    visibility = Visibility(page)
    chars, decoded = read
    marks = page_marks(page)

    def shown_box(s: PageSpan) -> Box:
        """The span's box, cut to what the clip of its glyphs lets show: a glyph of a PDF figure
        included with trim and clip reaches past it by its font's loose box (example-image-a's
        98 pt 'A', [54.6, 46.1, 115.8, 189.5] for the figure's [24, 76.1, 146.5, 174.1]), and the
        figure grown to it ran over the caption under it as an overlay. (The glyphs that show
        are the ones read: `Visibility.hidden`.)"""
        clips = {visibility.clips.get(ch.obj) for ch in s.chars if not ch.synthetic}
        clip = clips.pop() if len(clips) == 1 else None
        if clip is not None and clip_cuts(s.bbox, clip):
            return clipped_box(s.bbox, clip) or s.bbox
        return s.bbox

    def span_json(s: PageSpan, sid: str, smallcaps: bool) -> RawSpan:
        span: RawSpan = {
            # Ligature code points (xelatex/lualatex text layers) as plain letters, so the
            # text stays searchable and spell-checkable in Slides.
            "id": sid, "text": readable(s.text, s.font), "font": s.font,
            "size": round(s.size, 3), "color": f"#{s.color:06x}", "alpha": s.alpha,
            "origin": _r(s.origin, 2), "bbox": _r(shown_box(s), 2), "dir": _r(s.dir, 3),
            "smallcaps": smallcaps,
        }
        if s.marks:
            span["marks"] = _marks_json(s.marks)
        if s.columns is not None:
            span["columns"] = _r(s.columns, 3)
        glyphs = [ch for ch in s.chars if not ch.synthetic]
        if len(glyphs) == 1 and big_variant(glyphs[0]):
            span["variant"] = True
        return span

    # Anything entirely outside the page (e.g. the cut-off half of a notes-on-second-screen page),
    # or reaching onto it by a rounding error: the note page's thumbnail canvas under a slide cut
    # from `show notes on second screen=bottom` began 0.003 pt above its edge, and was a panel.
    x0, y0, x1, y1 = page.rect

    def inside(b: Sequence[float]) -> bool:
        return b[2] > x0 + ON_PAGE and b[0] < x1 - ON_PAGE and b[3] > y0 + ON_PAGE and b[1] < y1 - ON_PAGE

    heights = cap_heights(chars)
    span_objects: list[int] = []  # the first object of each span kept, in the page's order
    for s, smallcaps in small_caps_spans(page, spans(page, visibility, False, chars, marks), heights, decoded):
        if s.text.strip():
            out_spans.append(span := span_json(s, f"p{n}s{len(out_spans)}", smallcaps))
            if inside(span["bbox"]):
                span_objects.append(min((ch.obj for ch in s.chars if not ch.synthetic), default=NO_OBJECT))

    # What a later opaque cover hides whole is no picture of the slide (`Visibility.buried`),
    # as a glyph under one is no text of it; render keeps it switched off. Nor is what a layer
    # that is off leaves out (`Visibility.unshown`), which no render draws.
    page_drawings = page.drawings()
    buried = visibility.buried_objects() | visibility.unshown
    shown_images = [info for info in page.images() if info["object"] not in buried]
    images = [_image(f"p{n}i{i}", info["bbox"], [info["width"], info["height"]], marks.get(info["object"]),
                     info["digest"], None)
              for i, info in enumerate(shown_images)]
    images += [_image(f"p{n}i{len(images) + i}", b, [b[2] - b[0], b[3] - b[1]], None, "", None)
               for i, b in enumerate(_shadow_pieces([d for d in page_drawings if d["object"] not in visibility.unshown],
                                                    visibility.clips))]
    # (a pattern piece names its fill, as a raw drawing's id does: render orders it by it)
    drawing_ids = {d["object"]: f"p{n}d{i}" for i, d in enumerate(page_drawings)}
    images += [_image(f"p{n}i{len(images) + i}", b, [b[2] - b[0], b[3] - b[1]], marks.get(d["object"]), "",
                      drawing_ids[d["object"]])
               for i, (d, b) in enumerate(_pattern_pieces([o for o in page_drawings if o["object"] not in buried],
                                                          visibility.clips))]

    # ids are indices into page.drawings() (render.crop_overlay finds the objects by them), so a
    # drawing that does not show, or that its clip leaves nothing of, leaves a gap
    drawings = [raw for i, d in enumerate(page_drawings)
                if (shown := _visible(d)) is not None and d["object"] not in buried
                for ruled in [_rule_box(shown[0])]
                if (raw := _drawing(f"p{n}d{i}", ruled, ruled["type"], marks.get(d["object"]),
                                    visibility.clips.get(d["object"]),
                                    sum(obj < d["object"] for obj in span_objects))) is not None]

    links = [_link(link) for link in page.links()]

    out_spans = [s for s in out_spans if inside(s["bbox"])]
    images = [i for i in images if inside(i["bbox"])]
    drawings = [d for d in drawings if inside(d["bbox"])]
    links = [l for l in links if inside(l["bbox"])]

    # The words drawn but not seen are still the frame's: beamer draws what a later overlay step
    # uncovers at alpha 0 (transparent mode), and select_overlays tells steps apart by their words.
    hidden_runs = spans(page, visibility, True, chars, marks)
    hidden = [t for s in hidden_runs if (t := readable(s.text, s.font).strip())]
    # On a page whose elements say what they are (adopt's marks), a marked element's words the page
    # hides (under a picture drawn after them) are still that element's, hidden in the deck as here.
    marked = [r for r in hidden_runs if r.marks]
    hidden_spans = [span_json(s, f"p{n}h{i}", smallcaps) for i, (s, smallcaps) in enumerate(
        (r, smallcaps) for r, smallcaps in small_caps_spans(page, marked, heights, decoded)
        if r.text.strip() and inside(r.bbox))]

    out: RawPage = {
        "index": n, "label": label,
        "size": _r((page.width, page.height), 2),
        "spans": out_spans, "images": images, "drawings": drawings, "links": links,
    }
    if hidden:
        out["hidden_text"] = hidden
    if hidden_spans:
        out["hidden_spans"] = hidden_spans
    widgets = printed_widgets(page)
    if widgets:
        out["widgets"] = widgets
    layers = list(dict.fromkeys(po.layer for po in page.objects() if not po.shown))
    if layers:
        out["layers_off"] = layers
    return out


FURNITURE_BAND = 0.13  # of the page's height: the header or footer band furniture is drawn in


def navigation_frame(links: Sequence[tuple[Box, int]], index: int, last: int, height: float) -> tuple[int, int] | None:
    """The first and last page of the frame page `index` belongs to, as beamer's navigation
    symbols link them (`links`: the page's links to pages, `last` the document's last page index,
    `height` the slide's), or None where the page shows none. The frame symbol is four abutting
    links on one row: the page before the frame, its first page, its last page, the page after it
    (the section and subsection symbols the same of theirs, never narrower than the frame's, which
    is taken). A noframenumbering frame shares the frame number of the one before it, and that was
    all `select_overlays` knew of frames: an AtBeginSection outline dropped the figure-only frame
    before it as an overlay step (Madrid, r_toc_nonum: pages 1 and 2 link to frames [1, 1] and
    [2, 2]). The symbols stand in the footer band (`FURNITURE_BAND`); a headline's mini frames
    are a row of abutting dots too, one link per frame of the section, their targets never going
    back, and any four of them read as a frame symbol: Berlin's dots 4.8 pt wide overlapping by
    0.8 pt to pages [1..5] made pages 2 and 3 one frame and five one-page backups lost one, and
    Dresden's [0, 1, 2, 6, 7] split a four-step frame at its third step (overlays2-2). Rows above
    the band, or of more than four links that never go back, are no symbols."""
    rows: list[list[tuple[Box, int]]] = []
    footer = [link for link in links if link[0][1] >= (1 - FURNITURE_BAND) * height]
    for box, target in sorted(footer, key=lambda link: (round((link[0][1] + link[0][3]) / 2), link[0][0])):
        row = rows[-1] if rows else None
        if row is not None and abs((row[-1][0][1] + row[-1][0][3]) / 2 - (box[1] + box[3]) / 2) <= 1.0 \
                and box[0] - row[-1][0][2] <= 2.0:
            row.append((box, target))
        else:
            rows.append([(box, target)])
    found: list[tuple[int, int]] = []
    for row in rows:
        targets = [target for _, target in row]
        if len(targets) > 4 and targets == sorted(targets):
            continue  # mini frames
        for a, b, c, d in zip(targets, targets[1:], targets[2:], targets[3:]):
            if b <= index <= c and a == max(b - 1, 0) and d == min(c + 1, last):
                found.append((b, c))
    return min(found, key=lambda frame: frame[1] - frame[0]) if found else None


@dataclass(frozen=True, kw_only=True)
class ViewSpan:
    """A span as `same_frame` compares it: its text, its box and baseline in the slide's own
    space (a second screen's slide is half its page), its size, and whether it is level text."""
    text: str
    bbox: Box
    baseline: float
    size: float
    level: bool


def is_level(direction: Sequence[float]) -> bool:
    """A span's direction (`dir`) is level text's, left to right."""
    return direction[0] > 0 and abs(direction[1]) < 0.05 * direction[0]


SpanPlace = tuple[str, int, int]
"""A span's words and where it is drawn, in halves of its size (`span_place`)."""

FURNITURE_LABELS = 3  # a span drawn at one place on pages of this many labels is the document's furniture
TITLE_BAND = 0.25  # of the slide's height: a frame title starts above it


def span_place(s: ViewSpan) -> SpanPlace:
    """`s`'s words and its top left corner, to half its size: what recurs on every page that
    draws the same furniture."""
    step = 0.5 * s.size if s.size > 0 else 1.0
    return s.text.strip(), round(s.bbox[0] / step), round(s.bbox[1] / step)


@dataclass(frozen=True, kw_only=True)
class Furniture:
    """What a document draws at one place on pages of different frames (`document_furniture`):
    `places` on pages of `FURNITURE_LABELS` labels or more, `common` those of them on at least
    half of its labels."""
    places: frozenset[SpanPlace]
    common: frozenset[SpanPlace]


NO_FURNITURE = Furniture(places=frozenset(), common=frozenset())


def document_furniture(pages: Sequence[tuple[str, Sequence[ViewSpan], float]]) -> Furniture:
    """The `Furniture` of a document's pages (`pages`: each page's label, spans and height). Only the
    header and footer bands were furniture to `same_frame`, and what a theme draws elsewhere on
    every page counted as each frame's own words (overlays2-1): PaloAlto's sidebar (the talk's
    title, author and sections, 7 of a backup's 11 words), a custom side panel or a watermark
    turned 30° (one span per glyph: CONFIDENTIAL was 12 of a "Questions?" page's 16 words), so
    that a [noframenumbering] frame after another shared its number and nearly all its words and
    was dropped as a step of it. Steps of one frame share their label, so what recurs on pages of
    three labels is the document's, not a frame's - unless it recurs under one heading alone
    (the level text starting in the top quarter, `TITLE_BAND`, itself left out): a frame shown
    again by \\againframe has labels of its own, and its items drawn on labels 2, 3 and 5 of 7
    were no frame's words, so its \\item<2-> steps showed no step (codereview12-2c, again.tex:
    2 pages too many with symbols off). Furniture is drawn under the frames' own titles: a
    sidebar under every one, a DRAFT stamp beside them. A heading drawn on most labels is no
    frame's, though: with every frame untitled, PaloAlto's and Berkeley's top quarter holds the
    sidebar's own title alone, one heading under each of its spans, so the sidebar was nobody's
    furniture, "Scheduling at the Edge" every page's title and its words every page's own, and a
    [noframenumbering] "Thanks!" dropped the "Questions?" frame before it as its step
    (codereview13-1, notitle2.tex: 4 of 5 pages). What is drawn on most labels (more than half)
    under nothing else is furniture; a repeated frame's items, on 3 of 7 (or 6), still are not."""
    labels: dict[SpanPlace, set[str]] = {}
    headings: dict[SpanPlace, set[frozenset[SpanPlace]]] = {}
    for label, spans, height in pages:
        band = frozenset(span_place(s) for s in spans if s.bbox[1] < TITLE_BAND * height and s.text.strip() and s.level)
        for s in spans:
            if s.text.strip():
                place = span_place(s)
                labels.setdefault(place, set()).add(label)
                headings.setdefault(place, set()).add(band - {place})
    count = len({label for label, _, _ in pages})
    most = frozenset(place for place, on in labels.items() if 2 * len(on) > count)
    places = frozenset(place for place, on in labels.items() if len(on) >= FURNITURE_LABELS and (
        len(headings[place]) > 1 or place in most and all(heading <= most for heading in headings[place])))
    return Furniture(places=places, common=frozenset(place for place in places if 2 * len(labels[place]) >= count))


@dataclass(frozen=True, kw_only=True)
class Pictures:
    """What a page shows as pictures (`page_pictures`): a key per image, by its content, and per
    drawing off the header and footer bands, by its shape (`drawing_shape`), and the boxes they
    cover, where the words set on them are theirs (`StepView.picture_words`)."""
    keys: frozenset[str]
    boxes: tuple[Box, ...]


PAGE_GROUND_SHARE = 0.5  # of the page's area: a drawing this large is a ground, no picture


def drawing_shape(d: RawDrawing) -> str:
    """A drawing's shape wherever it is drawn and in whatever colour: its operators, its size and
    its points from its top left corner, to half a point. A step that \\only moves (a vertically
    centred frame whose \\only text grows) or recolours (\\alert<2>, a covered item's opacity) a
    diagram draws the same shapes."""
    x0, y0, x1, y1 = d["bbox"]
    points = [(round(2 * (x - x0)), round(2 * (y - y0))) for _, pts in d["path"] or [] for x, y in pts]
    return f"{d['items']} {round(2 * (x1 - x0))}x{round(2 * (y1 - y0))} {points}"


def page_pictures(page: RawPage) -> Pictures:
    """The `Pictures` of a raw page: its images that have a digest (a raw.json older than digests
    has none: no picture), and its drawings that neither lie in the header or footer band
    (`FURNITURE_BAND`) nor cover half the page (`PAGE_GROUND_SHARE`, a page's white ground)."""
    width, height = page["size"]
    keys: set[str] = set()
    boxes: list[Box] = []
    for im in page["images"]:
        digest = im.get("digest")
        if digest:
            keys.add(f"image {digest}")
            boxes.append(_box4(im["bbox"]))
    for d in page["drawings"]:
        x0, y0, x1, y1 = d["bbox"]
        if y1 <= FURNITURE_BAND * height or y0 >= (1 - FURNITURE_BAND) * height \
                or (x1 - x0) * (y1 - y0) >= PAGE_GROUND_SHARE * width * height:
            continue
        keys.add(f"drawing {drawing_shape(d)}")
        boxes.append((x0, y0, x1, y1))
    return Pictures(keys=frozenset(keys), boxes=tuple(boxes))


@dataclass(frozen=True, kw_only=True)
class StepView:
    """A page as `same_frame` compares it: its frame title (`step_view`) and the spans it is set in
    (`heading`), its spans, those of them that are the document's furniture (`furniture`), the
    words it draws and does not show (`hidden_text`), the slide's height, its frame by the
    navigation symbols (`navigation_frame`; None without them), and its pictures' keys
    (`Pictures.keys`) and the words set on them, title and furniture left out (None where its
    pictures were not looked at: `pictures_recur` then has no say)."""
    title: str
    shown_title: str
    heading: tuple[ViewSpan, ...]
    spans: tuple[ViewSpan, ...]
    furniture: tuple[ViewSpan, ...]
    hidden: tuple[str, ...]
    height: float
    frame: tuple[int, int] | None
    pictures: frozenset[str] | None
    picture_words: frozenset[str]


def step_view(spans: Sequence[ViewSpan], hidden: Sequence[str], height: float,
              frame: tuple[int, int] | None, furniture: Furniture, pictures: Pictures | None) -> StepView:
    """The page's `StepView` (`furniture`: its document's). Its title is the largest text starting
    in the top quarter (`TITLE_BAND`) and what is set at its size right under it (a title's
    second line), not all of that band: a subtitle set with \\framesubtitle<n>, or a TikZ label
    drawn up there on one step, changed the band's text from step to step and split one frame
    into several, and metropolis' title (11.96 pt) is within 0.9 of its body (10.91 pt), whose
    first item starts at 64.4 pt of 272 on a step it is centred on (figures-d2). What the
    document draws on most of its frames is no title (overlays2-3): a DRAFT stamp at the top
    right (24.79 pt) was every frame's title, and so was Dresden's headline (5.98 pt) where three
    rows of section dots pushed the frame title (14.35 pt, 42.9 to 57.2 pt) out of the top fifth
    it was looked for in; with one title on every page, every [noframenumbering] frame after
    another was taken for a step of it. Nor is turned text a title: a side panel's words turned
    90° (\\large, one span per glyph) were every page's title "L A I T"."""
    band = [s for s in spans if s.bbox[1] < TITLE_BAND * height and s.text.strip() and s.level]
    heading = _heading([s for s in band if span_place(s) not in furniture.common])
    furnished = tuple(s for s in spans if span_place(s) in furniture.places)
    words: set[str] = set()
    if pictures is not None:
        for s in spans:
            x, y = (s.bbox[0] + s.bbox[2]) / 2, (s.bbox[1] + s.bbox[3]) / 2
            if s not in heading and s not in furnished and any(_in(box, x, y) for box in pictures.boxes):
                words.update(s.text.split())
    return StepView(title=_title(heading), shown_title=_title(_heading(band)), heading=tuple(heading), spans=tuple(spans),
                    furniture=furnished, hidden=tuple(hidden), height=height, frame=frame,
                    pictures=None if pictures is None else pictures.keys, picture_words=frozenset(words))


def _heading(band: Sequence[ViewSpan]) -> list[ViewSpan]:
    """The largest of `band`'s spans and those of its size set right under it, in reading order:
    `step_view`'s title."""
    heading: list[ViewSpan] = []
    if band:
        big = max(s.size for s in band)
        tall = sorted((s for s in band if s.size >= 0.9 * big), key=lambda s: s.bbox[1])
        reach = tall[0].bbox[3] + 0.5 * big
        for s in tall:
            if s.bbox[1] <= reach:
                heading.append(s)
                reach = max(reach, s.bbox[3] + 0.5 * big)
        heading.sort(key=lambda s: (round(s.baseline), s.bbox[0]))
    return heading


def _title(heading: Sequence[ViewSpan]) -> str:
    return " ".join(s.text.strip() for s in heading)


def same_title(a: StepView, b: StepView) -> bool:
    """Whether pages `a` and `b` bear one frame title: their titles, the document's furniture left
    out (`step_view`), and the titles they show, furniture and all. A title the document draws on
    half its frames is no title (a DRAFT stamp, a headline), but neither is it nothing
    (codereview12-1): an AtBeginSection outline in [noframenumbering] frames on 3 of 6 labels
    made "Outline" furniture, so the outline's title was "", the title of the untitled frame
    before it (a picture, a centred "Move the work, not the data.") whose number it shares, and
    that frame was dropped as its step (outline2 under Madrid with symbols off: 2 of 10 pages
    lost). Steps of one frame show the same furniture."""
    return a.title == b.title and a.shown_title == b.shown_title


def page_view_spans(page: RawPage) -> list[ViewSpan]:
    """A raw page's spans as `same_frame` compares them."""
    return [ViewSpan(text=s["text"], bbox=_box4(s["bbox"]), baseline=s["origin"][1], size=s["size"],
                     level=is_level(s["dir"])) for s in page["spans"]]


def raw_step_view(page: RawPage, last: int, furniture: Furniture) -> StepView:
    """`step_view` of a raw page, what it draws seen or not (`last`: the document's last page,
    `furniture` its `document_furniture`)."""
    links = [(_box4(link["bbox"]), target) for link in page["links"] if (target := link.get("page")) is not None]
    height = page["size"][1]
    return step_view(page_view_spans(page), page.get("hidden_text", []), height,
                     navigation_frame(links, page["index"], last, height), furniture, page_pictures(page))


def _step_words(view: StepView) -> list[str]:
    return [w for s in view.spans for w in s.text.split()] + [w for t in view.hidden for w in t.split()]


def _in_band(s: ViewSpan, height: float) -> bool:
    """`s` lies in the header or footer band of a slide `height` tall."""
    return s.bbox[3] <= FURNITURE_BAND * height or s.bbox[1] >= (1 - FURNITURE_BAND) * height


def _repeated_furniture(s: ViewSpan, a: StepView, b: StepView) -> bool:
    """`s`, a span of `a`, lies in the header or footer band, or is turned, and `b` draws its words
    at the same place: a footline's author, title, date and frame counter, a headline's sections,
    a side panel's words turned 90° one span per glyph (b_appx2's "ACME Research Lab" was 15 of
    a backup's 19 own words, all in the next backup's body, on pages of one label)."""
    def furniture(t: ViewSpan, height: float) -> bool:
        return _in_band(t, height) or not t.level
    return furniture(s, a.height) and any(
        t.text.strip() == s.text.strip() and furniture(t, b.height) and abs(t.bbox[0] - s.bbox[0]) <= 0.5 * s.size
        and abs(t.bbox[1] - s.bbox[1]) <= 0.5 * s.size for t in b.spans)


def _body_words(view: StepView) -> set[str]:
    """The words `view` draws outside its title, its header and footer bands and the document's
    furniture, seen or not: where a step's own words must recur. A title page's title, author and
    date are the footline's words of the outline after it (Madrid, AnnArbor), and no step of it."""
    return {w for s in view.spans if s not in view.heading and not _in_band(s, view.height)
            and s not in view.furniture for w in s.text.split()} \
        | {w for t in view.hidden for w in t.split()}


def pictures_recur(a: StepView, b: StepView) -> bool:
    """Whether page `b` shows again every picture `a` shows (`StepView.pictures`) and sets every
    word `a` sets on them on its own pictures (on any word of the page, the glyph "A" of a turned
    CONFIDENTIAL stood in for the "A" of the picture): what an overlay step after `a` does unless
    an \\only takes a picture away.
    Two [noframenumbering] frames "Accuracy over time" over one caption, example-image-a then -b,
    had the same words but for the picture's own letter (the vector one's "A", 3 of 4 words
    kept) or none at all (the PNGs'), and the first was lost in every theme (overlays2-5, a page
    in each of 20 of 713 PDFs). Unknown pictures (`None`) do not say they differ."""
    if a.pictures is None or b.pictures is None:
        return True
    return a.pictures <= b.pictures and a.picture_words <= b.picture_words


def same_frame(a: StepView, b: StepView, alone: bool) -> bool:
    """Whether page `b` is the overlay step after `a` of one frame (the caller sees that they share
    the frame number; `alone`: no page of another title shares it before them, `alone_in_number`).
    Where the navigation symbols say each page's frame, two frames are two (`navigation_frame`),
    and one frame under one title is one whatever \\only swapped. Otherwise steps share the title
    or nearly all of their text (a later step shows what the earlier one did). Themes that don't
    count some frames (title and section pages, noframenumbering ones) share numbers too, but
    neither their title nor their text. With another title, only a step that keeps nearly all of
    its own words ("Quiz" -> "Quiz: answer"), its title, the header and footer it shares with
    every frame and the document's furniture (`document_furniture`: a sidebar, a watermark) left
    out, and keeps them outside the next one's title, bands and furniture (`_body_words`): a
    figure-only frame under Madrid's footline shared 10 of its 11 words with the outline after it,
    all but its title, a title page all 7 of its own with that outline's footline, and
    \\frametitle<1>{Question}\\frametitle<2>{Answer} over "Two plus two? \\pause Four." kept 3 of
    its 4 (0.75), the title being the one lost. With the title the same, \\only<n> may swap most of
    the words (a block's title and body, an image's caption): a third is enough, title and footline
    included, where the pages hold their number alone. Where an uncounted frame of another title
    shares it before them, the pages may be uncounted frames themselves, and a third of a step's
    own words must recur in the next one's body: under Madrid with navigation symbols off, two
    [noframenumbering] backups titled "Backup" after "Latency", tables "A 1 B 2" and "C 3 D 4",
    shared 12 of their 15 words, all title and footline, and the first was lost (variations-5).
    An \\only swap of a whole body there is two slides: both shown beats one lost unsaid, and so is
    a page whose pictures do not recur on the next one (`pictures_recur`: two backups of one title
    and caption over two figures); a step with no words of its own is still a step where it keeps
    its pictures. Where the navigation symbols put
    both pages in one frame and the titles open on other words, that is the frame's
    \\frametitle<n> changing: one frame whatever its words. (The pages of a frame with
    allowframebreaks share their number, their navigation frame too under noframenumbering, but
    beamer's continuation text ("I", "II", "(cont.)") ends the same title, and their words differ;
    one set to nothing makes them one frame.)"""
    if a.frame is not None and b.frame is not None and a.frame != b.frame:
        return False
    wa = _step_words(a)
    if not wa:
        return same_title(a, b)
    if same_title(a, b) and a.frame is not None and a.frame == b.frame:
        return True
    if same_title(a, b) and alone:
        wb = set(_step_words(b))
        return sum(w in wb for w in wa) / len(wa) >= 0.3
    own = [w for s in a.spans if s not in a.heading and s not in a.furniture and not _repeated_furniture(s, a, b)
           for w in s.text.split()] \
        + [w for t in a.hidden for w in t.split()]
    body = _body_words(b)
    if same_title(a, b):
        return pictures_recur(a, b) and (not own or sum(w in body for w in own) / len(own) >= 0.3)
    if a.frame is not None and a.frame == b.frame and a.title.split()[:1] != b.title.split()[:1]:
        return True
    return bool(own) and sum(w in body for w in own) / len(own) >= 0.8 and pictures_recur(a, b)


def alone_in_number(labels: Sequence[str], views: Sequence[StepView]) -> list[bool]:
    """Per page, whether every page from the first of its label's run to it bears its title
    (`views`, `same_title`): beamer numbers a frame's steps alike, and a frame
    of another title before them in the run is an uncounted one ([noframenumbering] backups after
    the frame they share their number with), so the number no longer says the pages are one frame
    (`same_frame`'s `alone`)."""
    out: list[bool] = []
    for k, label in enumerate(labels):
        out.append(k == 0 or labels[k - 1] != label or (out[-1] and same_title(views[k - 1], views[k])))
    return out


STEP_KEPT = 0.9  # of a page's own words that the next page draws again when it is surely its step


def surely_a_step(a: StepView, b: StepView) -> bool:
    """Whether page `b` can only be the overlay step after `a`: it draws again nearly every word
    `a` draws outside its title (its bands and the furniture left out too, `STEP_KEPT`: \\pause,
    \\item<+->, \\only around a part, transparent overlays, \\frametitle<2>{Answer} over
    "Two plus two? \\pause Four."; teach's "Worked example" stepped its exercise counter on
    each step, 12 of 13 words kept), or shows in level text off the furniture at least half of
    the words `a` drew and hid (r2_overlays_v2's nodes at alpha 0, 6 of 9 on the page). A
    [noframenumbering] frame after another shares its number, and may share its title, but it
    draws other words: a backup's table "C 3 D 4" after "A 1 B 2", none, an image swapped under
    one caption, 3 of 4 (the image's own letter), a "Questions?" page under a turned watermark 1
    of 16 but for the watermark's glyphs, which the next page draws at their place (and whose
    D E N an image hid on the page before). Nor is a page that keeps every word but not its
    pictures (`pictures_recur`): example-image-a's PNG then -b's under one caption."""
    own = set(_own_words(a, b))
    if own and len(own & _body_words(b)) >= STEP_KEPT * len(own) and pictures_recur(a, b):
        return True
    shown = {w for t in a.hidden for w in t.split()} - {w for t in b.hidden for w in t.split()}
    drawn = {w for s in b.spans if s.level and s not in b.furniture for w in s.text.split()}
    return bool(shown) and 2 * len(shown & drawn) >= len(shown)


def _own_words(a: StepView, b: StepView) -> list[str]:
    """The words page `a` draws outside its title, its bands and the document's furniture, and that
    are no furniture `b` repeats (`_repeated_furniture`), in the order drawn."""
    return [w for s in a.spans if s not in a.heading and not _in_band(s, a.height) and s not in a.furniture
            and not _repeated_furniture(s, a, b) for w in s.text.split()]


SWAPPED_WORDS = 2  # words an \only or \alt swaps in place on a step that keeps the rest
SWAP_KEPT = 3  # words such a step keeps around the swap


def shows_a_step(a: StepView, b: StepView, alone: bool) -> bool:
    """Whether page `b` after page `a` of its number says the document has overlay steps
    (`select_overlays`; `alone`: no page of another title shares the number before them,
    `alone_in_number`): `b` is `surely_a_step` after `a`, or, under one title (`same_title`),
    shows again every picture of `a` and more, keeping `a`'s words (a \\pause between two
    pictures), or, holding their number alone, swaps at most `SWAPPED_WORDS` of `a`'s words in
    one place and keeps at least `SWAP_KEPT` around it, its pictures recurring ("The cache hit
    rate is \\alt<2>{high}{low} under load.", 6 of 7 words kept; "Median latency:
    \\only<1>{120}\\only<2>{40} ms.", 3 of 4). Without symbols, a talk whose only steps were
    such kept every page (codereview12-2: metropolis, or navigation symbols off; 3 pages too
    many in animpng.tex, 2 in oneword.tex). An \\only swapping a whole picture under one
    caption says nothing: so do two backups over two figures (overlays2-5)."""
    if surely_a_step(a, b):
        return True
    if not same_title(a, b) or a.pictures is None or b.pictures is None:
        return False
    own, body = _own_words(a, b), _body_words(b)
    if a.pictures < b.pictures and a.picture_words <= b.picture_words \
            and len([w for w in own if w in body]) >= STEP_KEPT * len(own):
        return True
    if not alone or not pictures_recur(a, b):
        return False
    changes = [op for op in difflib.SequenceMatcher(None, own, _own_words(b, a), autojunk=False).get_opcodes()
               if op[0] != "equal"]
    if len(changes) != 1:
        return False
    _, i0, i1, j0, j1 = changes[0]
    return i1 - i0 <= SWAPPED_WORDS and j1 - j0 <= SWAPPED_WORDS and len(own) - (i1 - i0) >= SWAP_KEPT


def _drawn(page: RawPage) -> list[str]:
    """What `page` draws, each span, image and drawing with its place and its ink, in a stable
    order: its pictures off its header and footer bands (`FURNITURE_BAND`)."""
    height = page["size"][1]

    def at(box: Sequence[float]) -> str:
        return " ".join(str(round(2 * v)) for v in box)

    def place(box: Sequence[float]) -> str | None:
        return None if box[3] <= FURNITURE_BAND * height or box[1] >= (1 - FURNITURE_BAND) * height else at(box)
    spans = [f"span {s['text']} {at(s['bbox'])} {s['color']} {s['alpha']}" for s in page["spans"]]
    images = [f"image {im.get('digest')} {where}" for im in page["images"] if (where := place(im["bbox"])) is not None]
    drawings = [f"drawing {drawing_shape(d)} {where} {d['fill']} {d['stroke']} {d['fill_opacity']} {d['stroke_opacity']}"
                for d in page["drawings"] if (where := place(d["bbox"])) is not None]
    return sorted(spans + images + drawings + [f"hidden {h}" for h in page.get("hidden_text", [])])


def repeats(a: RawPage, b: RawPage) -> bool:
    """Page `b` draws exactly what page `a` draws, at its places and in its colours, off the bands:
    no overlay step (a covered item is drawn see-through or in another colour,
    \\setbeamercovered), but a frame shown twice, which says nothing of steps (codereview12,
    questions.tex: a handout's "Questions?" frame and its [noframenumbering] copy, of one number;
    their big "Questions?" on 3 labels had been furniture, and once it was no more the copy opened
    `select_overlays`' gate and the first was dropped). The bands' pictures may differ: Berlin's
    headline marks the frame shown among its mini frames, the copy's dot and not the frame's."""
    return _drawn(a) == _drawn(b)


def select_overlays(raw: RawDoc, mode: str) -> RawDoc:
    """Beamer gives every overlay step of a frame its own page, all with the frame number
    as page label. mode 'last' keeps only the final (complete) step of each frame (`same_frame`);
    'all' keeps every page. A handout has one page per frame, but its [noframenumbering] frames
    (backups, an outline, a closing slide) share the number of the frame before them, and beamer
    draws no navigation symbols there to tell them apart: the word tests dropped them as steps
    (overlays2-4: h_PaloAlto 17 frames -> 15 slides, r8h 8 -> 7). Where no page links its frame
    and no two pages sharing a number show a step (`shows_a_step`), the PDF shows no steps, and
    every page is kept: a slide too many is a nuisance, one lost is the talk's. A kept page
    carries the speaker notes of the steps dropped for it (`carry_notes`)."""
    if mode == "all":
        return raw
    pages = raw["pages"]
    furniture = document_furniture([(p["label"], page_view_spans(p), p["size"][1]) for p in pages])
    views = [raw_step_view(p, len(pages) - 1, furniture) for p in pages]
    alone = alone_in_number([p["label"] for p in pages], views)
    shared = [i for i in range(len(pages) - 1) if pages[i]["label"] == pages[i + 1]["label"]]
    if all(v.frame is None for v in views) and not any(
            shows_a_step(views[i], views[i + 1], alone[i]) and not repeats(pages[i], pages[i + 1]) for i in shared):
        return {**raw, "overlays": {"mode": mode, "dropped": 0}}
    keep = [i + 1 == len(pages) or p["label"] != pages[i + 1]["label"] or not same_frame(views[i], views[i + 1], alone[i])
            for i, p in enumerate(pages)]
    kept = carry_notes(pages, keep)
    return {**raw, "pages": kept, "overlays": {"mode": mode, "dropped": len(pages) - len(kept)}}


def union_notes(a: str, b: str) -> str:
    """Two steps' notes as the frame's: a step's note that holds the other's is both."""
    if a in b:
        return b
    if b in a:
        return a
    return a + "\n" + b


def carry_notes(pages: Sequence[RawPage], keep: Sequence[bool]) -> list[RawPage]:
    """The `pages` `keep` keeps, each carrying the speaker notes of the pages dropped before it as
    its earlier steps (`\\note<2>{...}` is on the second step's note page only, and the last step
    is kept). Notes followed their own step rules (`notes.carried`, no furniture, no pictures, no
    document gate) and disagreed with the pages kept (codereview12-4): two "Results" frames of one
    number, a handout with show notes, kept both slides, the second with the first's note too."""
    out: list[RawPage] = []
    held: str | None = None
    for page, kept in zip(pages, keep):
        note = page.get("notes")
        if note:
            held = note if held is None else union_notes(held, note)
        if kept:
            out.append(page if held is None or held == note else {**page, "notes": held})
            held = None
    return out


def overlay_steps(raw: RawDoc, given: Sequence[int]) -> str:
    """Which pages `select_overlays` took for earlier steps of which kept page, in the page numbers
    of the PDF as given ("3-4 -> 5, 9 -> 10"; `given`: the page of the given PDF each page of the
    one read is, `notes.Prepared.kept`): "skipped 2 pages" alone did not say which, and a frame
    dropped as a step of another went unnoticed. A PDF with note pages is read without them, and
    its numbers named the wrong pages (codereview12-5: "1 -> 2, 3 -> 4" for pages 1 -> 3 and 5 -> 6;
    a run of steps with their note pages between them is one range)."""
    out: list[str] = []
    before = -1
    for index in (p["index"] for p in raw["pages"]):
        if index > before + 1:
            first, last = given[before + 1] + 1, given[index - 1] + 1
            out.append(f"{first} -> {given[index] + 1}" if first == last else f"{first}-{last} -> {given[index] + 1}")
        before = index
    return ", ".join(out)


FRAME_STEP = re.compile(r"(.+)<(\d+)>")


def frame_labels(dests: list[tuple[str, int]]) -> dict[int, str]:
    """Page index -> beamer frame label. `\\begin{frame}[label=x]` puts the destination x on the
    frame's first page and x<n> on its n-th overlay step; hyperref's own destinations (page.3,
    Navigation3) have no steps."""
    names = {name for name, _ in dests}
    out: dict[int, str] = {}
    for name, page in dests:
        m = FRAME_STEP.fullmatch(name)
        if m and m.group(1) in names and page >= 0:
            out.setdefault(page, m.group(1))
    return out


def extract(pdf: Path, labels: list[str] | None) -> RawDoc:
    """raw.json of `pdf`. `labels`, when given, replace the PDF's page labels (notes.prepare deletes
    pages, and PDFium can't rewrite the label tree)."""
    with Reading(pdf) as reading:
        return extract_read(reading, labels)


def extract_read(reading: Reading, labels: list[str] | None) -> RawDoc:
    """`extract` of the PDF `reading` holds open (a pass before it, `notes.prepare_read`, read the
    same pages)."""
    doc = reading.doc
    meta = doc.metadata
    frames = frame_labels(doc.named_dests())
    pages = [_extract_page(page, _label(labels[page.index] if labels else doc.label(page.index), page.index),
                           reading.page_chars(page))
             for page in doc]
    for page in pages:
        for warning in page_warnings(page):
            print(warning)
    for page in pages:
        page["frame_label"] = frames.get(page["index"])
    return {
        "version": 1,
        "source": {"pdf": str(reading.pdf), "producer": meta["producer"], "pages": len(doc), "title": meta["title"]},
        "pages": pages,
    }
