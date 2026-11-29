"""PageClassifier's lines: spans joined by baseline, hanging glyphs and operators, line numbers,
labels and braces, and where side-by-side text splits.
"""

import re
import statistics
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import replace

from . import bidi
from .classify_graphics import GraphicsMixin
from .classify_model import (
    INLINE_PICTURE, Line, PageLink, Rect, Span, extension_font, new_line, new_span, overlapping_rows,
)
from .classify_tables import (
    PLAIN_CELL_CHARS, PLAIN_MIN_ROWS, PLAIN_PITCH_SPREAD, PLAIN_ROW_STEP_EM, cell_starts, table_row,
)
from .classify_text import (
    BULLET_GLYPHS, DISPLAY_WORD_SHARE, ENUM_RE, ENUM_SEP_EM, LABEL_SEP_EM, MATH_OPERATORS, OPERATOR_NAMES, SENTENCE_END,
    WORD_RE, compose_accents, is_code, is_mono, prose_share, type3_symbol, type3_text_page,
)
from .fonts import font_info


LINE_LABEL_RE = re.compile(r"^(\d{1,3}:|\[\d{1,3}\])$")
NUMBERING_RE = re.compile(r"^\(?(\d{1,2}(\.\d{1,2}){0,3}|[a-z]|[ivx]{1,4})[.)]?$")  # an item's number: 2.1, (b), iv.
# An item's code for a label: \item[RQ1], \item[H2], \item[C3a]: capitals and a number, no word
CODE_LABEL_RE = re.compile(r"^[A-Z]{1,3}\d{1,2}[a-z]?[.:)]?$")
GUTTER_PROSE_EM = 8.0  # a column's line beside a gutter is wider than this; ticks and table cells are not
CODE_GAP_EM = 6.0  # monospaced words this far apart on a row are one code line, aligned by spaces
# One listing's aligned columns (R's anova() and str() in a bare verbatim) leave at most this many
# advances clear through its rows: a right-aligned column's one space, str's 'num  3' two. Two
# listings side by side leave their columns' separation and the left one's ragged end (`listing_columns`).
LISTING_CHANNEL_ADV = 2.1
# A verbatim's words stand whole advances apart to the PDF's 0.01 pt (24.0 advances from 'NULL' to
# '31'); three \texttt columns of a tabular 25.07 apart are on no listing's grid ('Release(...)'
# 2.06 advances before the next column's 'Drain(shard/42)', engtalk talk1).
LISTING_GRID_ADV = 0.03
LISTING_ROW_EM = 1.8  # one listing's rows chain at most this far apart (classify_paragraphs' LISTING_PITCH_EM)
# A gap between two words of prose on a row wider than a word space (0.33 em in LM Sans) or a
# sentence's (0.44 em) may be a gutter, and gutter() is asked. Columns set with [onlytextwidth]
# abut: the only gap between them is a line's ragged end plus a word space, 0.52 and 0.63 em on two
# rows of a 0.5 + 0.5 pair whose words interleaved into one paragraph (hunt layout-2). Other pairs
# are asked from GUTTER_WIDE_EM: one code space is 0.525 em, and an align*'s '=' stands 0.54 em
# before '\sup' (a relation's thick space and the glyphs' bearings).
GUTTER_ASK_EM = 0.5
GUTTER_WIDE_EM = 0.8
# Nor is a gap narrower than any word space TeX sets (0.333 em shrunk by at most 0.111 in CM and
# LM Sans) and wider than a kern or an italic correction (a font change inside a word leaves no
# gap by advances): a column's line ended there. A \texttt word no line could break ended 0.12 em
# before the next [onlytextwidth] column (codereview t6), and is asked about too.
GUTTER_KERN_EM = 0.1
GUTTER_SHRUNK_EM = 0.2
# A sentence's space on a stretched line is at most this many of its word spaces (`sentence_space`)
SENTENCE_STRETCH = 2.5
LABEL_REACH_EM = 2.0  # the words before a gap's left word are its line's within this (build_lines' join)
# A big operator stands a thin space (1/6 em) off an ordinary symbol after it: the ℓ 0.41 em past
# r_sum_newtx's ∑ (past its script), 0.55 em on euler.pdf; a radicand meets its radical (-0.02 em)
OPERATOR_SET_OFF_EM = 0.1
# A math-extension glyph whose row links reach rows this far apart (of its size) would chain two
# lines: it keeps only the links its ink allows (`join_hanging`; a line pitch is 1.2 em or more)
HANGING_ROWS_EM = 0.9
LABEL_COLUMN_WORDS = 3  # a label in a column of its own (`join_label_column`): an acronym, a short term
# A list's items stand \itemsep (and \parsep) further apart than its lines: beamer's description
# 16.53 pt from item to item at 10.91 pt, 1.52 em, its wrapped lines 13.55 pt. A tabular's rows,
# and lines broken by \\, stand one \baselineskip apart, 1.2-1.25 em at every LaTeX size
# (13.55 pt in a p{2.2cm}l schedule, an l@{\hspace{3em}}l key/value table: codereview6 lab).
# Items set close (\itemsep=0pt, enumitem's nosep) stand a \baselineskip apart too, and hang their
# texts only under a label that is the text's own face and colour in bold (`emboldened`), and only
# when an item is no table cell: wrapped, or longer than `PLAIN_CELL_CHARS`.
ITEM_STEP_EM = 1.35
# A trailing comment's opening, the words right of an aligned code column's spaces
COMMENT_RE = re.compile(r"(#|//|--|%|;|/\*|\(\*|<!--)")
DELIMITERS = set("|‖∣∥()[]{}⟨⟩⌊⌋⌈⌉")
# A dot leader: dots set one pitch apart along a line (\dotfill, \cleaders\hbox to .5em{.}\hfill, a
# form's blank to fill in). Extract reads the gap between two of its dots as a space (". . . .").
LEADER_DOTS = r"\.(?:\s*\.){3,}"
LEADER_RE = re.compile(LEADER_DOTS)
LEADER_END_RE = re.compile(r"\.(?:\s+\.){3,}\s*$")  # (dots set apart: a word's "...." is no leader)
# A list item drawn by hand as its bullet glyph and a leader, nothing between ("\textbullet
# \dotline{300pt}", real_defense-defense 8): one span from PDFium, the glyph 0.03 em off the dots.
LEADER_ITEM_RE = re.compile(r"\s*(?P<bullet>[•◦▪‣▸▶►●■□○★⋆])(?P<leader>\s*" + LEADER_DOTS + r")\s*")
BULLET_ADVANCE_EM = 0.5  # the bullet's advance: CMSY's \bullet, and \textbullet as EC sets it (0.497 em)
DOT_ADVANCE_EM = 0.278   # a Computer Modern period's: how far a leader's last dot reaches past its origin
LINE_NUMBER_SHARE = 0.85  # a line number beside prose is set this much smaller than it, or less
                          # (algorithm2e's: 7.97 pt beside 10.91, 0.73)
TURNED_TALL = 2.0    # a turned glyph joining a level line stands at most this many times its words' height
TURNED_REACH = 1.5   # em: from the turned glyph's centre to the words on either side of it
TURNED_GAP_EM = 1.0  # em: at most this from a turned word's box to the level words on either side
# An \includegraphics set between two words of a line ("press the [icon] button"): TeX's word
# spaces on both sides (3.6-3.7 pt at 10.9 pt, 0.34 em; a justified line's stretched ones below
# this), as tall as the words or a little taller (height=0.8em to 1.4em in the hunt's decks)
INLINE_PICTURE_GAP_EM = 0.8
INLINE_PICTURE_TALL = 1.6
INLINE_PICTURE_WIDE = 4.0


def inline_neighbours(r: Rect, words: list[tuple[Span, Line]]) -> tuple[list[tuple[Span, Line]], list[tuple[Span, Line]]]:
    """The words (with their lines) a picture `r` could be set between (`join_inline_pictures`):
    those ending, and those starting, a word space or so before and after it, the picture level
    with them and no taller or wider than an inline icon."""
    def level(s: Span) -> bool:
        return 0.5 * s.size <= r.h <= INLINE_PICTURE_TALL * s.size and r.w <= INLINE_PICTURE_WIDE * s.size \
            and s.baseline - s.size <= r.cy <= s.baseline + 0.1 * s.size
    return ([(s, l) for s, l in words if level(s) and -0.5 <= r.x0 - s.rect.x1 <= INLINE_PICTURE_GAP_EM * s.size],
            [(s, l) for s, l in words if level(s) and -0.5 <= s.rect.x0 - r.x1 <= INLINE_PICTURE_GAP_EM * s.size])



def turned_between(t: Span, level: list[Span]) -> bool:
    """A turned span set in a row of level words of about its size, with one of them on either
    side of it within `TURNED_GAP_EM`: a \\rotatebox'ed or \\reflectbox'ed word of a sentence,
    not a watermark over it (51.4 pt letters over a 10.9 pt body) nor a turned head or axis title
    standing alone. (An upside-down word's box hangs 0.56 em under its row's: the middle of its
    box is within 0.6 em of theirs.)"""
    def on_row(w: Span) -> bool:
        return 0.5 * w.size <= t.size <= 1.5 * w.size and t.rect.h <= TURNED_TALL * w.rect.h \
            and abs(t.rect.cy - w.rect.cy) <= 0.6 * w.size
    before = any(on_row(w) and w.rect.x1 <= t.rect.cx and -0.5 * w.size <= t.rect.x0 - w.rect.x1 <= TURNED_GAP_EM * w.size
                 for w in level)
    after = any(on_row(w) and w.rect.x0 >= t.rect.cx and -0.5 * w.size <= w.rect.x0 - t.rect.x1 <= TURNED_GAP_EM * w.size
                for w in level)
    return before and after


def level_turned_words(line: Line) -> Line:
    """`line` with each turned span its level words flank (`turned_between`) levelled at the
    line's baseline, its box cut to the gap between its neighbours, as a hole; the line as it is
    when it has no turned span, or one its words do not flank."""
    level = [s for s in line.spans if s.horizontal and s.text.strip()]
    turned = [s for s in line.spans if not s.horizontal]
    if not turned or not level or not all(s.text.strip() and turned_between(s, level) for s in turned):
        return line
    top, bottom = min(w.rect.y0 for w in level), max(w.rect.y1 for w in level)
    levelled: list[Span] = []
    for t in turned:
        x0 = max([t.rect.x0] + [w.rect.x1 for w in level if w.rect.x1 <= t.rect.cx])
        x1 = min([t.rect.x1] + [w.rect.x0 for w in level if w.rect.x0 >= t.rect.cx])
        levelled.append(replace(t, rect=Rect(x0, max(t.rect.y0, top), x1, min(t.rect.y1, bottom)),
                                baseline=line.baseline, horizontal=True))
    out = new_line([s for s in line.spans if s.horizontal] + levelled)
    out.tab = line.tab
    out.add_holes([[s] for s in levelled])
    return out


def is_leader(text: str) -> bool:
    """A text that is nothing but a leader's dots (four or more)."""
    return LEADER_RE.fullmatch(text.strip()) is not None


def leader_line(line: Line) -> bool:
    """A line whose words (after its bullet) are nothing but a leader: a row of dots to the end of
    the measure, which TeX ended there."""
    words = [s.text.strip() for s in line.content if s.text.strip()]
    return bool(words) and is_leader(" ".join(words))


def ends_in_leader(line: Line) -> bool:
    """A line ending in a leader ("Name: . . . . ."): the leader's glue fills its row, so TeX broke
    the line there by hand - nothing after it continues the line's paragraph."""
    words = [s.text.strip() for s in line.content if s.text.strip()]
    return LEADER_END_RE.search(" ".join(words)) is not None


def leader_pitch(line: Line) -> float | None:
    """The distance (em of the line's size) between one dot and the next of a line that is nothing
    but a leader, from where its dots start and end; None for any other line (or a monospaced
    one, whose `pitch` is its column grid's)."""
    if not leader_line(line) or any(s.info.family == "mono" for s in line.content):
        return None
    dots = sum(s.text.count(".") for s in line.content)
    size = line.size
    if size <= 0:
        return None
    pitch = (line.x1 - line.x0 - DOT_ADVANCE_EM * size) / (dots - 1) / size
    return round(pitch, 4) if pitch > 0 else None


def overprint_word(s: Span) -> bool:
    """A word that tells a row printed over another (`prints_over`): two letters or more, not math."""
    return s.horizontal and sum(c.isalnum() for c in s.text) >= 2 and s.info.family not in ("math", "icon")


def prints_over(a: Span, b: Span) -> bool:
    """Whether two words cover each other: across a quarter of the narrower and a point, and in
    height. Words of one line of one size do only as a word drawn twice (a poor man's bold); an
    accent, a ligature's piece or a script is no word."""
    over = min(a.rect.x1, b.rect.x1) - max(a.rect.x0, b.rect.x0)
    return over > max(1.0, 0.25 * min(a.rect.w, b.rect.w)) and min(a.rect.y1, b.rect.y1) > max(a.rect.y0, b.rect.y0)


class LinesMixin(GraphicsMixin):
    """PageClassifier's lines (after its graphics: words on different panels or artwork are
    different lines)."""

    def page_links(self) -> list[PageLink]:
        """The page's links. External links keep their URL; internal ones become "#page=N" (PDF
        page index)."""
        return [(Rect.of(l["bbox"]), l.get("uri") or f"#page={l.get('page')}") for l in self.raw["links"]]

    def spans(self) -> list[Span]:
        links = self.page_links()
        out: list[Span] = []
        type3_words = type3_text_page(self.raw["spans"])
        for s in self.raw["spans"]:
            r = Rect.of(s["bbox"])
            dx, dy = s["dir"]
            color = s["color"]
            if s.get("alpha", 255) < 250:
                # Semi-transparent text (\setbeamercovered{transparent}): Slides text has no
                # opacity, so show the colour it takes over a white page.
                a = s["alpha"] / 255
                color = "#" + "".join(f"{round(int(color[i:i + 2], 16) * a + 255 * (1 - a)):02x}" for i in (1, 3, 5))
            info = font_info(s["font"])
            text = type3_symbol(s["text"], type3_words) if s["font"] == "Type3" else \
                compose_accents(s["text"], info.family == "mono") if info.family not in ("math", "icon") else s["text"]
            # The page draws right-to-left text left to right (bidi.py): put its letters back, on
            # their own for now and with their line around them once lines are known (read_lines).
            visual, text = text, bidi.logical_text(text)
            span = new_span(id=s["id"], text=text, font=s["font"].split("+", 1)[-1], size=s["size"], color=color,
                            rect=r, baseline=s["origin"][1], horizontal=abs(dy) < 0.01 and dx > 0, info=info,
                            link=next((uri for lr, uri in links if lr.contains(r.cx, r.cy)), None), drawn=False,
                            visual=visual)
            if s.get("smallcaps"):  # OpenType small caps, found from glyph ids (extract.small_caps_spans)
                span.info = replace(span.info, smallcaps=True)
            span.variant = s.get("variant", False)
            columns = s.get("columns")
            if columns is not None:
                # listings' columns=fixed in a proportional face (extract.column_grid): code on a
                # column grid, set in a monospaced face as a monospaced listing is
                span.grid = (columns[0], columns[1])
                span.info = replace(span.info, family="mono")
            out += self.leader_item(span)
        return out

    @staticmethod
    def leader_item(span: Span) -> list[Span]:
        """A span that is a bullet glyph and a leader with nothing between (LEADER_ITEM_RE): the
        two, so the glyph is the item's bullet and the leader its words. Read as one word, the
        glyph stayed literal and the item's leader lines ran on as one paragraph, which Slides
        wrapped at its own width ('•. . . •. . .', real_defense-defense 8). Both keep the span's
        id: the page's one span is both (`text_element` names it once)."""
        m = LEADER_ITEM_RE.fullmatch(span.text)
        if m is None or not span.horizontal:
            return [span]
        r = span.rect
        cut = min(r.x0 + BULLET_ADVANCE_EM * span.size, r.x1)
        bullet, leader = m.group("bullet"), m.group("leader").strip()
        return [replace(span, text=bullet, rect=Rect(r.x0, r.y0, cut, r.y1), visual=None if span.visual is None else bullet),
                replace(span, text=leader, rect=Rect(cut, r.y0, r.x1, r.y1), visual=None if span.visual is None else leader)]

    @staticmethod
    def overprinted_rows(spans: list[Span]) -> list[int | None]:
        """Per span, the row of words it is one of where two rows of different sizes are printed
        over each other (a word of one across a word of the other), else None. An overfull block
        running down over a custom footline (real_africa-remote-sens-30, read a page at a time,
        where `classify.furniture` cannot tell the footline): its 6 pt words and the 5 pt
        footline's stood a point apart and were read as one line, 'Институтавтоматизированного
        Географии', and the paragraph it ended grew as wide as both. A row is spans of one size
        (0.05 pt) on one baseline (0.3 pt); two rows overprint when one is no more than 0.9 the
        other's size, their baselines are within half the larger em, and a word of one
        (`overprint_word`) covers a word of the other (`prints_over`). Scripts stacked over each
        other are of one size; \\overset's label stands a whole line higher."""
        rows: list[list[int]] = []
        for i in sorted((i for i, s in enumerate(spans) if s.horizontal and s.text.strip()),
                        key=lambda i: (round(spans[i].size, 1), spans[i].baseline)):
            s = spans[i]
            if rows and abs(spans[rows[-1][-1]].size - s.size) <= 0.05 and s.baseline - spans[rows[-1][-1]].baseline <= 0.3:
                rows[-1].append(i)
            else:
                rows.append([i])

        def words(row: list[int]) -> list[Span]:
            return [spans[i] for i in row if overprint_word(spans[i])]
        out: list[int | None] = [None] * len(spans)
        for m, r1 in enumerate(rows):
            for k in range(m + 1, len(rows)):
                r2 = rows[k]
                small, large = (r1, r2) if spans[r1[0]].size < spans[r2[0]].size else (r2, r1)
                a, b = spans[small[0]], spans[large[0]]
                if a.size > 0.9 * b.size or abs(a.baseline - b.baseline) > 0.5 * b.size:
                    continue
                if any(prints_over(x, y) for x in words(small) for y in words(large)):
                    for n, row in ((m, r1), (k, r2)):
                        for i in row:
                            out[i] = n
        return out

    def build_lines(self, spans: list[Span]) -> list[Line]:
        n = len(spans)
        parent = list(range(n))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        # Words on different panels are different texts (Bergen's label column beside the body).
        panel = [self.panel_of(s.rect) for s in spans]
        # a listing's panel: monospaced text but for its line numbers (a block with a table of
        # \texttt cells is not)
        listing: set[int] = set()
        for k in {p for p in panel if p is not None}:
            words = [s for s, p in zip(spans, panel) if p == k and s.text.strip() and not re.fullmatch(r"\d{1,4}", s.text.strip())]
            mono = sum(len(s.text.strip()) for s in words if s.info.family == "mono")
            if mono and mono >= 0.9 * sum(len(s.text.strip()) for s in words):
                listing.add(k)  # (an escaped arrow or word is fine)
        # Likewise words on different boxes of the theme's artwork: a \logo in a sidebar theme's
        # corner square is not the first word of the frame title in the headline beside it.
        artwork = [self.artwork_of(s.rect) for s in spans]
        # And the deck's furniture (a footline's words) is no line of the page's words: an overfull
        # block running down over the footline set its words between the footline's.
        furniture = [s.id in self.furniture for s in spans]
        # Nor is a row of words of another size printed over a row's (overprinted_rows): the same
        # overfull block over a footline the deck does not repeat whole.
        row = self.overprinted_rows(spans)
        words = [self.prose_word(s) and any(c.isalpha() for c in s.text) for s in spans]
        # Where other rows start a column: a word with no word of its row within GUTTER_WIDE_EM
        # before it, but some further left (`column_start`).
        starts = self.column_starts(spans, words)
        # Every join below asks its two words' boxes to overlap top to bottom (`same_row`, the
        # stacked scripts' test too), and so does `between` of a word between them: each span is
        # paired only with those (`overlapping_rows`), in the order every pair was asked before.
        near = overlapping_rows([s.rect for s in spans])

        def one_grid(a: Span, b: Span) -> bool:
            """Spans on one listing's column grid (extract.column_grid): one pitch, whole columns apart."""
            if a.grid is None or b.grid is None or abs(a.grid[0] - b.grid[0]) > 0.01 * a.grid[0]:
                return False
            cols = (b.grid[1] - a.grid[1]) / a.grid[0]
            return abs(cols - round(cols)) <= 0.15

        def reaches(c: Span, s: Span) -> bool:
            """`c` is near enough `s` on a row to join it (2 em; code's spaces CODE_GAP_EM)."""
            reach = CODE_GAP_EM if c.info.family == "mono" and s.info.family == "mono" else 2.0
            return max(0.0, s.rect.x0 - c.rect.x1, c.rect.x0 - s.rect.x1) <= reach * max(c.size, s.size)

        def between(i: int, j: int, code: bool) -> bool:
            """A word on the row of spans i and j stands between them, and their join is not
            theirs to make: it reaches the right one (the join is left to it, so a gutter beside
            it is not crossed around it), or it stands apart from the left one (another column's
            start). Abutting prose columns' 'runs' reached 'Prose' 1.87 em away over 'on', the
            last word before the gutter, whose own gap gutter() had refused (hunt layout-2);
            three columns of \\texttt API names joined 'GetQuota(tenant)' to 'Reserve(bytes)'
            4.45 em away, over the next column's ▶ bullet (engtalk-3). A \\sum's upper limit
            between it and a fraction's numerator, 2.1 em from the numerator, does not chain
            them: the sum keeps its line. Between two pieces of `code`, anything not monospaced
            is no code's: two justified minipages joined 'NOT NULL' to the next one's \\texttt
            'Reserve' 4.85 em away over the prose full stop after 'NULL'."""
            a, b = spans[i], spans[j]
            left, right = (a, b) if a.rect.x0 < b.rect.x0 else (b, a)

            def on_row(c: Span, s: Span) -> bool:
                return abs(c.baseline - s.baseline) <= 0.5 * max(c.size, s.size) \
                    and min(c.rect.y1, s.rect.y1) > max(c.rect.y0, s.rect.y0)
            return any(k != i and k != j and panel[k] == panel[i] and artwork[k] == artwork[i]
                       and furniture[k] == furniture[i] and (row[k] is None or row[i] is None or row[k] == row[i])
                       and c.rect.x0 >= left.rect.x1 - 0.5 and c.rect.x1 <= right.rect.x0 + 0.5
                       and on_row(c, a) and on_row(c, b)
                       and (reaches(c, right) or not reaches(c, left) or code and c.info.family != "mono")
                       for k, c in ((k, spans[k]) for k in near[i]))
        drawn = {s["id"]: k for k, s in enumerate(self.raw["spans"])}  # content order

        def drawn_apart(small: Span, large: Span) -> bool:
            """Two words, neither math, that the page draws with a word of another line between
            them (none math either): no script and its nucleus, which TeX ships one after the
            other. A background template's \\LARGE watermark (17.2 pt, drawn first) touched the
            last word of a paragraph 5.7 pt above its baseline, and 'production.' was a
            superscript of 'CONFIDENTIAL DRAFT' (codereview12). A formula's own pieces are left
            alone: a display's limits are drawn between its operator and its scripts."""
            if not (overprint_word(small) and overprint_word(large)) or small.id not in drawn or large.id not in drawn:
                return False
            lo, hi = sorted((drawn[small.id], drawn[large.id]))
            return any(lo < drawn.get(c.id, lo) < hi and overprint_word(c)
                       and min(abs(c.baseline - small.baseline), abs(c.baseline - large.baseline)) > large.size
                       for c in spans)
        # a pair with a math-extension glyph is held back and joined last (`join_hanging`)
        hanging = [extension_font(s.font) for s in spans]
        level = [s for s in spans if s.horizontal and s.text.strip()]
        flanked = [not s.horizontal and s.text.strip() != "" and turned_between(s, level) for s in spans]
        held: list[tuple[int, int, bool]] = []
        for i in range(n):
            a = spans[i]
            pi = panel[i]
            for j in (k for k in near[i] if k > i):
                b = spans[j]
                if furniture[i] != furniture[j] or row[i] is not None and row[j] is not None and row[i] != row[j]:
                    continue
                if a.horizontal != b.horizontal and not (flanked[i] or flanked[j]):
                    # Words of two orientations are no row: a line holding a turned span is read
                    # as turned and baked whole. A 60 pt 'DRAFT' turned 30° in the background
                    # template paired its 'A' (51.4 pt, baseline 159.01) with the body's 'We'
                    # (10.9 pt, 40.06 pt above) as a superscript over a subscript, and the body
                    # line went into the background with it (hunt templates-1). A turned word
                    # set between a row's words of its size is that row's (`turned_between`):
                    # levelled into it as a hole (`join_turned_glyphs`), and a lone turned glyph
                    # between words is joined there too.
                    continue
                big = max(a.size, b.size)
                if big > 2.5 * min(a.size, b.size):
                    # very different sizes (a big statistic beside body copy): only words that
                    # share a baseline and nearly touch are one line
                    big = min(a.size, b.size)
                same_row = abs(a.baseline - b.baseline) <= 0.5 * big and \
                    min(a.rect.y1, b.rect.y1) > max(a.rect.y0, b.rect.y0)
                small, large = (a, b) if a.size < b.size else (b, a)
                if not same_row and small.size <= 0.85 * large.size \
                        and 0.5 * large.size < large.baseline - small.baseline <= 0.8 * large.size \
                        and -0.1 * large.size <= small.rect.x0 - large.rect.x1 <= 0.15 * large.size \
                        and min(a.rect.y1, b.rect.y1) > max(a.rect.y0, b.rect.y0):
                    # a superscript stacked over a subscript (S_n^{(k)}) is raised 0.53 em and
                    # starts where its base ends: its line's, a script of it, not a box of its own
                    same_row = True
                if same_row and small.size <= 0.6 * large.size and small.rect.y0 > large.baseline - 0.1 * large.size \
                        and not {"math", "icon"} & {small.info.family, large.info.family} \
                        and sum(c.isalnum() for c in small.text) >= 2:
                    # a word all below the big line's baseline: the next line, touching it (a
                    # subtitle under a heading); a script rises above the baseline it hangs
                    # from, and a limit under a display operator or a wavy underline is the
                    # formula's or the words' (their own holes and pictures)
                    same_row = False
                if same_row and small.size <= 0.85 * large.size and abs(small.baseline - large.baseline) > 0.1 * large.size \
                        and drawn_apart(small, large):
                    same_row = False  # (no script of a word the page drew lines away)
                gap = max(0.0, b.rect.x0 - a.rect.x1, a.rect.x0 - b.rect.x1)
                # (text colour changes with the panel; a dark number on a light box across the
                # edge still belongs to its line; so does a piece running over its panel's edge
                # right after a word in it - an overfull listing line's closing comma)
                both_mono = a.info.family == "mono" and b.info.family == "mono"
                prose = words[i] and words[j] and not both_mono
                asked = gap > (GUTTER_ASK_EM if prose else GUTTER_WIDE_EM) * big \
                    or prose and GUTTER_KERN_EM * big < gap < GUTTER_SHRUNK_EM * big \
                    or prose and gap >= GUTTER_SHRUNK_EM * big and self.column_start(starts, a, b)
                if same_row and gap <= 2.0 * big and (panel[i] == panel[j]
                                                      or a.color == b.color and not (
                                                          asked and words[i] and words[j]
                                                          and self.outside_panel(a, b, panel[i], panel[j], big))
                                                      or self.over_panel_edge(a, b, panel[i], panel[j], gap, big)) \
                        and artwork[i] == artwork[j] \
                        and not (asked and (between(i, j, False)
                                            or not self.comment_column(a, b) and self.gutter(spans, a, b, big))) \
                        and not self.figure_label_apart(spans, a, b, gap, big):
                    if hanging[i] or hanging[j]:
                        held.append((i, j, abs(a.rect.cy - b.rect.cy) <= 0.5 * big))
                    else:
                        parent[find(i)] = find(j)
                elif same_row and pi is not None and pi in listing and pi == panel[j] and gap <= 0.6 * self.panels[pi].bbox.w \
                        and not any(s.info.family != "mono" and re.fullmatch(r"\d{1,4}", s.text.strip()) for s in (a, b)):
                    parent[find(i)] = find(j)  # a listing's line: a comment far right of its code is spaces
                elif same_row and both_mono and abs(a.size - b.size) <= 0.05 * big \
                        and (gap <= CODE_GAP_EM * big or (one_grid(a, b) or self.listing_columns(spans, a, b))
                             and gap <= 0.6 * self.W) \
                        and artwork[i] == artwork[j] and panel[i] == panel[j] \
                        and not between(i, j, True) \
                        and (self.comment_column(a, b) or self.listing_columns(spans, a, b)
                             or not self.gutter(spans, a, b, big)):
                    # code aligned in columns (Haskell's guards "| n <= 1      = 1", a comment
                    # column on one listing's grid, R's output in columns): its spaces, unless
                    # the gap is a gutter between two listings side by side
                    parent[find(i)] = find(j)
        self.join_hanging(spans, held, hanging, parent, find)
        groups: dict[int, list[Span]] = {}
        for i, s in enumerate(spans):
            groups.setdefault(find(i), []).append(s)
        lines = sorted((new_line(g) for g in groups.values()), key=lambda l: (l.baseline, l.rect.x0))
        return self.join_line_labels(self.join_label_column(lines))

    @staticmethod
    def join_hanging(spans: list[Span], held: list[tuple[int, int, bool]], hanging: list[bool],
                     parent: list[int], find: Callable[[int], int]) -> None:
        """Make the row links `build_lines` held back for math-extension glyphs (`hanging`):
        (glyph or partner, partner, centres within half an em). Such a glyph hangs from its
        origin, so its "baseline" is the top of its ink, and the baseline test pairs it with
        whatever stands there. Mostly that is its own line: a \\Bigl\\lVert's bottom piece,
        0.77 em under the words' centre, is what holds "norm" and "x" on one row, and a
        \\biggl( under a \\prod's limit k is put right later (codereview6). Only a glyph whose
        links reach rows standing a line apart keeps the links its ink allows: \\binom's
        CMEX '(' reported 121.64 on a line standing on 130.48, 0.95 pt from the \\frac's
        denominator b on the line above (box 1.4 pt into the paren's), and chained the two lines
        into one ("TheThe ratiobinomial", emit-1): rows 13.55 pt (1.24 em) apart, the
        denominator's centre 7.95 pt (0.73 em) off the paren's, its own numerator's 3.0."""
        # each row's baseline, by its largest words (a denominator stands on its line's row)
        main: dict[int, Span] = {}
        for k, s in enumerate(spans):
            if not hanging[k]:
                r = find(k)
                if r not in main or s.size > main[r].size:
                    main[r] = s
        rows: dict[int, list[float]] = {}
        for i, j, _ in held:
            for g, w in ((i, j), (j, i)):
                if hanging[g] and not hanging[w]:
                    rows.setdefault(g, []).append(main[find(w)].baseline)
        for i, j, by_ink in held:
            apart = [g for g in (i, j) if hanging[g] and g in rows
                     and max(rows[g]) - min(rows[g]) >= HANGING_ROWS_EM * spans[g].size]
            if by_ink or not apart:
                parent[find(i)] = find(j)

    def join_label_column(self, lines: list[Line]) -> list[Line]:
        """Items whose labels stand in a column wider than any of them (the acronym package's
        list, a description with a wide \\labelwidth): each label a line of its own, more than
        the 2 em build_lines joins at before its text (\\acro{SGD}'s 3.6 em, SVRG's 2.9 em), in a
        look its text lacks (bold structure colour on black). Two or more such labels starting
        (or ending) together, their texts starting together, each item more than a line pitch
        (`ITEM_STEP_EM`: the list's \\itemsep) under the last line of the one before, are a list:
        each label and its text one line, the text after a tab. Read as lines apart, the labels
        were one text box and the descriptions another, or three rows of a plain table whose
        wrapped 'gradient' stayed a text box of its own (hunt academic-6). A tabular is no such
        list: its rows stand a \\baselineskip apart, and a row of its columns that is no item -
        its label and text one line, or two lines nearer than 2 em (a p{2.2cm} column's
        'Wednesday' 1.6 em before 'Trees and forests') - keeps every row apart. Items a
        \\baselineskip apart (an acronym list with \\itemsep and \\parsep 0pt, 13.55 pt) are a
        list only under labels in bold of their texts' face and colour, as acronym and a
        description set them (`emboldened`): a tabular's keys in a colour of their own
        (\\color{blue}Speed, gray years) or a column of red words beside bold ones
        (\\column{0.2\\textwidth}) stay rows. Nor does the bold alone tell a nosep list from a
        tabular's \\textbf keys: such a stack is a list only by an item no table cell holds (wrapped
        under its text, or longer than `PLAIN_CELL_CHARS`); else its rows stay plain_tables'."""
        def look(s: Span) -> tuple[str, str]:
            return s.color, s.font

        def plain(l: Line) -> bool:
            return l.tab is None and all(s.horizontal for s in l.spans) and not is_mono(l.spans) \
                and l.spans[0].text.strip() not in BULLET_GLYPHS

        def label_like(l: Line) -> bool:
            return plain(l) and len(l.spans) <= LABEL_COLUMN_WORDS and len({look(s) for s in l.spans}) == 1 \
                and any(ch.isalnum() for s in l.spans for ch in s.text) and not LINE_LABEL_RE.match(l.text.strip())

        # (read once: a diagram's page has hundreds of lines, and every question below scans a
        # few em of baselines, not the page)
        order = sorted(lines, key=lambda l: l.baseline)
        bases = [l.baseline for l in order]
        baseline = {id(l): b for l, b in zip(order, bases)}
        size = {id(l): l.size for l in order}
        rect = {id(l): l.rect for l in order}

        def near(lo: float, hi: float) -> list[Line]:
            """The lines whose baselines lie in [lo, hi], top down."""
            return order[bisect_left(bases, lo):bisect_right(bases, hi)]

        def base(l: Line) -> float:
            return baseline[id(l)]

        def leading(l: Line) -> Span:
            return min(l.spans, key=lambda s: s.rect.x0)

        def text_of(label: Line) -> Line | None:
            """The words `label` hangs: the next on its row, a word first. A label starts its
            row: the middle column of a booktabs table, 'Ann' 2.1 em before '[icon] done', has
            'Parser' before it (codereview3 t4), whose next words are 'Ann', not 'done'."""
            em, r = size[id(label)], rect[id(label)]
            row = [l for l in near(base(label) - 0.2 * em, base(label) + 0.2 * em)
                   if l is not label and abs(size[id(l)] - em) <= 0.5]
            if any(0 <= r.x0 - rect[id(l)].x1 <= 8 * em for l in row):
                return None
            right = [l for l in row if 0 <= rect[id(l)].x0 - r.x1 <= 8 * em]
            if not right:
                return None
            text = min(right, key=lambda l: rect[id(l)].x0)  # (the next words on the row, not a later cell's)
            ok = rect[id(text)].x0 - r.x1 > 2.0 * em and plain(text) and any(ch.isalnum() for ch in leading(text).text) \
                and look(leading(text)) != look(label.spans[0]) and self.panel_of(rect[id(text)]) == self.panel_of(r) \
                and self.artwork_of(rect[id(text)]) == self.artwork_of(r)
            return text if ok else None

        pairs = [(label, text) for label in order if label_like(label) and (text := text_of(label)) is not None]
        if len(pairs) < 2:
            return lines

        def same_column(a: tuple[Line, Line], b: tuple[Line, Line]) -> bool:
            (la, ta), (lb, tb) = a, b
            return look(la.spans[0]) == look(lb.spans[0]) and abs(rect[id(ta)].x0 - rect[id(tb)].x0) <= 0.6 \
                and (abs(rect[id(la)].x0 - rect[id(lb)].x0) <= 0.6 or abs(rect[id(la)].x1 - rect[id(lb)].x1) <= 0.6)

        def wrapped_under(label: Line, text: Line) -> list[Line]:
            """The lines `text` wraps onto: each a line pitch under the last, starting under it."""
            out: list[Line] = []
            last, em, r = base(text), size[id(text)], rect[id(text)]
            for l in near(last, float("inf")):
                b = base(l)
                if b <= last or l is text or l is label:
                    continue
                if b - last > 2.5 * em:
                    break
                lr = rect[id(l)]
                if lr.x1 <= rect[id(label)].x0 or lr.x0 >= r.x1 + 2 * em:
                    continue  # (another column's line)
                if abs(l.x0 - r.x0) > 1.5 or abs(size[id(l)] - em) > 0.5:
                    break
                out.append(l)
                last = b
            return out

        def emboldened(pair: tuple[Line, Line]) -> bool:
            """The label is its text's face and colour in bold: acronym's \\bfseries, a description's."""
            label, text = pair
            head = leading(text)
            return not head.info.bold and all(s.info.bold and s.color == head.color and s.info.family == head.info.family
                                              and s.info.italic == head.info.italic for s in label.spans)

        taken: set[int] = set()
        for first in pairs:
            if id(first[0]) in taken:
                continue
            stack = [first]
            tight = False  # (an item closer than ITEM_STEP_EM under the one before)
            while True:
                label, text = stack[-1]
                em = size[id(text)]
                # (below the label too: a text set a little above its label is no next item)
                bottom = max(base(label), base((wrapped_under(label, text) or [text])[-1]))
                close = emboldened(stack[-1])
                nxt = [p for p in pairs if id(p[0]) not in taken and same_column(first, p)
                       and (0.5 if close and emboldened(p) else ITEM_STEP_EM) * em <= base(p[0]) - bottom <= 2.5 * em]
                if not nxt:
                    break
                p = min(nxt, key=lambda p: base(p[0]))
                if any(bottom < base(l) < base(p[0]) and rect[id(l)].x1 > rect[id(label)].x0
                       and rect[id(l)].x0 < rect[id(text)].x1 for l in near(bottom, base(p[0]))):
                    break  # (a line between them that is neither: no list's)
                tight = tight or base(p[0]) - bottom < ITEM_STEP_EM * em
                stack.append(p)
            if len(stack) < 2:
                continue
            steps = [base(b) - base(a) for (a, _), (b, _) in zip(stack, stack[1:])]
            if tight and len(stack) >= PLAIN_MIN_ROWS and max(steps) <= PLAIN_ROW_STEP_EM * size[id(first[0])] \
                    and max(steps) <= PLAIN_PITCH_SPREAD * min(steps) \
                    and not any(wrapped_under(l, t) or len("".join(s.text for s in t.spans).strip()) > PLAIN_CELL_CHARS
                                for l, t in stack):
                # Set close, bold keys of the text's face are a tabular's as often (\textbf{Input} &
                # the raw sensor data, l@{\hspace{3em}}l or p{2.6cm}l: codereview8 lab s1, s2) as a
                # nosep list's: only an item no table cell holds - wrapped under its text, or longer
                # than plain_tables' cells - says list; else the rows are left to plain_tables. Only
                # rows it takes: three or more at a regular pitch. Two short items of a nosep
                # description (CPU, GPU: codereview9 nosep2) left to it were no table, their labels
                # one paragraph "CPU GPU" beside their texts
                continue
            mine = {id(l) for pair in stack for l in pair}
            x0, x_text = rect[id(first[0])].x0, rect[id(first[1])].x0
            end_label, end = stack[-1]
            top = base(first[0]) - 2.5 * size[id(first[0])]
            low = base((wrapped_under(end_label, end) or [end])[-1]) + 2.5 * size[id(end)]
            def text_at(row: Line) -> bool:
                """Words on `row`'s baseline start at the stack's text: in its own line, or in
                another line beside it."""
                em = size[id(row)]
                return any(abs(s.rect.x0 - x_text) <= 0.6 for s in row.spans) or \
                    any(l is not row and abs(rect[id(l)].x0 - x_text) <= 0.6
                        for l in near(base(row) - 0.2 * em, base(row) + 0.2 * em))
            x1 = rect[id(first[0])].x1
            if any(id(l) not in mine and id(l) not in taken and (abs(rect[id(l)].x0 - x0) <= 0.6 or abs(rect[id(l)].x1 - x1) <= 0.6)
                   and rect[id(l)].x0 < x_text - 0.6 and text_at(l) for l in near(top, low)):
                continue  # a row of the columns that is no item: a tabular's widest
            for label, text in stack:
                label.spans = sorted(label.spans + text.spans, key=lambda s: s.rect.x0)
                label.tab = min(text.spans, key=lambda s: s.rect.x0)
                taken.add(id(label))
                taken.add(id(text))
        joined = {id(t) for l, t in pairs if id(l) in taken}
        return [l for l in lines if id(l) not in joined]

    @staticmethod
    def comment_column(a: Span, b: Span) -> bool:
        """`b` is a trailing comment after code `a`'s spaces: two monospaced spans of one font
        and size, the right one opening on a comment marker a whole number of `a`'s advances
        from its start. An unframed verbatim's aligned '# ...' column was split off on two of
        three rows: other rows have words both sides of its gap, as a gutter's do (hunt code-6,
        'clean(x)' to '#' 7.0 advances). Two listings side by side are seldom on one grid, and
        seldom both open on a comment."""
        left, right = (a, b) if a.rect.x0 < b.rect.x0 else (b, a)
        if left.info.family != "mono" or right.info.family != "mono" or left.font != right.font \
                or abs(left.size - right.size) > 0.01 * left.size or not left.text \
                or not COMMENT_RE.match(right.text.lstrip()):
            return False
        pitch = left.rect.w / len(left.text)
        cols = (right.rect.x0 - left.rect.x0) / pitch if pitch > 0 else 0.5
        return abs(cols - round(cols)) <= 0.1

    @staticmethod
    def listing_columns(spans: list[Span], a: Span, b: Span) -> bool:
        """`a` and `b` are words of one listing's aligned columns: monospaced spans of one font
        and size a whole number of advances apart, with at most LISTING_CHANNEL_ADV advances of
        their gap clear through the listing's rows (the spans on that grid, rows chained
        LISTING_ROW_EM apart). R's anova() in a bare verbatim, as pandoc and R Markdown write an
        output chunk, was cut into overlapping boxes: 'NULL' stood 10.5 em before its '31',
        past CODE_GAP_EM, and gutter_of took the columns' gaps for gutters ('24.228' 4.20 em
        before '30', 'num' 1.05 em before str()'s values: other rows had gaps there too), though
        the header's 'Resid.' and 'Deviance' run across them and leave one advance clear
        (generators-2). Two listings side by side are seldom on one grid (to LISTING_GRID_ADV),
        and leave at least the columns' separation clear on every row."""
        left, right = (a, b) if a.rect.x0 < b.rect.x0 else (b, a)
        if left.info.family != "mono" or right.font != left.font or abs(left.size - right.size) > 0.01 * left.size \
                or not left.text or not right.text:
            return False
        # (the font's advance, read off all its words: one letter's box, rounded to 0.01 pt, is
        # 0.17% off, 0.035 advances over 20)
        alike = [s for s in spans if s.font == left.font and abs(s.size - left.size) <= 0.01 * left.size and s.text]
        pitch = sum(s.rect.w for s in alike) / sum(len(s.text) for s in alike)
        if pitch <= 0 or any(abs(s.rect.w / len(s.text) - pitch) > 0.02 * pitch for s in (left, right)):
            return False

        def on_grid(s: Span) -> bool:
            cols = (s.rect.x0 - left.rect.x0) / pitch
            return s.font == left.font and abs(s.size - left.size) <= 0.01 * left.size and s.text.strip() != "" \
                and abs(cols - round(cols)) <= LISTING_GRID_ADV
        if not on_grid(right):
            return False
        grid = [s for s in spans if on_grid(s)]
        bases = sorted({s.baseline for s in grid})
        lo = hi = left.baseline
        for y in bases:  # (down from the row, then up)
            if hi < y <= hi + LISTING_ROW_EM * left.size:
                hi = y
        for y in reversed(bases):
            if lo - LISTING_ROW_EM * left.size <= y < lo:
                lo = y
        x0, x1 = left.rect.x1, right.rect.x0
        ink = sorted((max(s.rect.x0, x0), min(s.rect.x1, x1)) for s in grid
                     if s is not a and s is not b and lo - 0.5 <= s.baseline <= hi + 0.5
                     and s.rect.x1 > x0 and s.rect.x0 < x1)
        widest, at = 0.0, x0
        for s0, s1 in ink:
            widest = max(widest, s0 - at)
            at = max(at, s1)
        widest = max(widest, x1 - at)
        return widest <= LISTING_CHANNEL_ADV * pitch

    @staticmethod
    def drop_hanging_glyphs(lines: list[Line]) -> list[Line]:
        """A glyph hanging from its origin - a \\displaystyle\\int from CMEX, a radical sign -
        has its box between two lines, nearer the upper one, and line building put it there,
        over a word of that line ("graphs" under a √ of the line below; "µ-a.e." over the ∫):
        the upper line's hole picture took it, reaching into the lower line, and the lower
        line's formula lost its sign. It belongs to the line below when it lies over a word of
        its line and in a gap of the line below, words right beside it on both sides."""
        out = list(lines)
        for a in lines:
            if a not in out or len(a.spans) < 2:
                continue  # (a line that took a glyph of the line above is done)
            for g in [s for s in a.spans if extension_font(s.font) or s.text.strip() == "√"]:
                size = g.size

                def over(w: Span) -> bool:
                    return min(w.rect.x1, g.rect.x1) - max(w.rect.x0, g.rect.x0) > 1.0
                if not any(w is not g and w.size >= 0.8 * size and over(w) for w in a.spans):
                    continue
                for b in out:
                    if b is a or not (a.baseline < b.baseline <= a.baseline + 2.5 * size) or any(map(over, b.spans)):
                        continue
                    left = any(g.rect.x0 - 1.5 * size <= w.rect.x1 <= g.rect.x0 + 1 for w in b.spans)
                    right = any(g.rect.x1 - 1 <= w.rect.x0 <= g.rect.x1 + 1.5 * size for w in b.spans)
                    if left and right:
                        i, j = out.index(a), out.index(b)
                        rest, joined = new_line([s for s in a.spans if s is not g]), new_line(b.spans + [g])
                        rest.tab, joined.tab = a.tab, b.tab
                        out[i], out[j] = rest, joined
                        a = rest
                        break
        # A \displaystyle glyph between two lines of prose, alone on a line of its own (its box
        # touched neither): it hangs into the lower line, where the words leave a gap for it
        # with prose right beside it ("the total mass ∫X ρ dµ of the body").
        for g_line in list(out):
            ext = [s for s in g_line.spans if extension_font(s.font)]
            if len(ext) != 1 or any(s is not ext[0] and s.size > 0.8 * ext[0].size for s in g_line.spans):
                continue
            g, size = ext[0], ext[0].size

            def across(w: Span) -> bool:
                return min(w.rect.x1, g.rect.x1) - max(w.rect.x0, g.rect.x0) > 1.0
            for b in out:
                if b is g_line or not (g.baseline + 0.3 * size < b.baseline <= g.baseline + 2.5 * size) \
                        or g.rect.y1 < b.rect.y0 - 0.5 * size or any(map(across, b.spans)):
                    continue
                before = [w for w in b.spans if g.rect.x0 - 1.5 * size <= w.rect.x1 <= g.rect.x0 + 1]
                after = [w for w in b.spans if g.rect.x1 - 1 <= w.rect.x0 <= g.rect.x1 + 1.5 * size]
                if before and after and any(LinesMixin.prose_word(w) for w in before + after):
                    out.remove(g_line)
                    joined = new_line(b.spans + g_line.spans)
                    joined.tab = b.tab
                    out[out.index(b)] = joined
                    break
        # A radical sign alone on a line of its own (its box ends above the radicand's baseline):
        # it goes with the radicand that starts at its right edge, or the hole picture was the
        # radicand's while the sign stood left of it, over the space before.
        for g_line in list(out):
            signs = [s for s in g_line.spans if s.text.strip() == "√"]
            if len(signs) != 1 or any(s is not signs[0] and s.size > 0.8 * signs[0].size for s in g_line.spans):
                continue
            g = signs[0]
            for host in out:
                if host is not g_line and any(
                        abs(w.rect.x0 - g.rect.x1) <= 1 and g.baseline < w.baseline <= g.rect.y1 + g.size
                        and w.size >= 0.6 * g.size for w in host.spans):
                    out.remove(g_line)
                    joined = new_line(host.spans + g_line.spans)
                    joined.tab = host.tab
                    out[out.index(host)] = joined
                    break
        return out

    def split_line_numbers(self, lines: list[Line]) -> list[Line]:
        """A listing's line numbers (listings/minted `numbers=left`, fancyvrb `numbers`): a
        column of numbers ending at one x, counting up line by line, beside monospaced code.
        Each becomes a line of its own (`code_number`), the column one right-aligned box, and
        the code lines stay code. Joined to its line a number made the line prose: joined by an
        em space or a tab, whichever the gap made it, the code moved off its column, and the
        numbers of lines whose code starts further right were left alone, pictures under the
        listing's panels (r2_code_v1, r2_code_v4). So are a numbered algorithm's beside its
        statements (algorithm2e's linesnumbered, `statement`): as cells of a plain table's first
        column the statements lost their indents, as lines of their own they were figure labels
        or formulas (`numbered_statement`)."""
        found: list[tuple[Line, Span, bool]] = []
        marks = [Rect.of(d["bbox"]) for d in self.raw["drawings"]] + [Rect.of(im["bbox"]) for im in self.raw["images"]]

        def statement(words: list[Span], num: Span) -> bool:
            """Words a line number stands beside: code, or a numbered algorithm's statement, most
            of its pieces larger than the number and on its baseline (algorithm2e's
            linesnumbered: 7.97 pt numbers beside 10.91 pt statements; a footnote's mark is
            raised, a table's rank column set in its rows' size), the number on no ball or
            square of its own (an enumerate's or a table of contents' numbers, in beamer's
            balls 0.7 em across, are its items' labels)."""
            if is_code(words):
                return True
            if any(m.contains(num.rect.cx, num.rect.cy) and max(m.w, m.h) <= 3 * num.size for m in marks):
                return False
            set_by = [s for s in words if s.text.strip()]
            on = [s for s in set_by if num.size <= LINE_NUMBER_SHARE * s.size and abs(s.baseline - num.baseline) <= 0.1 * s.size]
            return bool(on) and 2 * len(on) >= len(set_by)
        for line in lines:
            content = sorted(line.content, key=lambda s: s.rect.x0)
            if not content or line.bullet or not re.fullmatch(r"\d{1,4}", content[0].text.strip()):
                continue
            num, rest = content[0], content[1:]
            if rest and (not statement(rest, num) or rest[0].rect.x0 - num.rect.x1 < 0.25 * num.size):
                continue
            # (its code may be a line of its own: indented code is further off than a gutter)
            beside = rest or [s for o in lines if o is not line and statement(o.content, num)
                              and abs(o.baseline - num.baseline) <= 0.3 * num.size for s in o.content if s.rect.x0 > num.rect.x1]
            found.append((line, num, bool(beside)))
        columns: list[list[tuple[Line, Span, bool]]] = []
        for item in sorted(found, key=lambda f: f[1].rect.x1):
            col = next((c for c in columns if abs(c[0][1].rect.x1 - item[1].rect.x1) <= 1.0), None)
            (col.append(item) if col else columns.append([item]))
        out = list(lines)
        for col in columns:
            col.sort(key=lambda f: f[1].baseline)
            values = [int(f[1].text.strip()) for f in col]
            if len(col) < 3 or sum(code for _, _, code in col) < max(2, len(col) / 2) or any(b <= a for a, b in zip(values, values[1:])) \
                    or len({round(f[1].size, 1) for f in col}) != 1:
                continue
            for line, num, code in col:
                if len(line.content) == 1:
                    line.code_number = True
                    continue
                line.spans.remove(num)
                line.tab = None  # (the number was the label the code was tabbed from)
                own = new_line([num])
                own.code_number = True
                out.insert(out.index(line), own)
        return out

    @staticmethod
    def join_hanging_operators(lines: list[Line]) -> list[Line]:
        """A CMEX glyph hangs from its origin - an inline `\\sum`'s is 8 pt above the baseline
        of the words it stands between - so it comes out a line of its own, which went to the
        background while its limits and the words around it stayed text: the sign stood still
        and the words moved. A lone CMEX glyph about as tall as a line's words, centred on them,
        with words of that line on both sides of it, is in that line (and becomes part of a
        formula hole there). Not a display operator at the start of its line, nor a radical
        taller than the line, nor a brace piece under it.

        The glyph may carry its limits (an \\int's small upper bound joins its line); a \\bigl|
        delimiter may stand up to twice the words' height; and the glyph may start its line when
        that line is in a paragraph's flow - a line of prose above or below starts where it
        does ("... pointwise, but / ∫₀¹ fn dx = 1 for all n")."""
        out = LinesMixin.drop_hanging_glyphs(list(lines))
        for g_line in list(out):
            cmex = [s for s in g_line.spans if extension_font(s.font)]
            if len(cmex) != 1 or any(s is not cmex[0] and s.size > 0.8 * cmex[0].size for s in g_line.spans):
                continue
            g = cmex[0]
            # (pdflatex's CMEX delimiters often come back unmapped, as U+FFFD)
            tall = 2.0 if g.text.strip() and all(c in DELIMITERS or c == "�" for c in g.text.strip()) else 1.5
            for host in out:
                if host is g_line:
                    continue
                words = [w for w in host.spans if not extension_font(w.font)]
                level = [w for w in words if 0.6 * w.rect.h <= g.rect.h <= tall * w.rect.h
                         and abs(g.rect.cy - w.rect.cy) <= 0.35 * w.size]
                before = [w for w in words if 0 <= g.rect.x0 - w.rect.x1 <= 1.5 * w.size]
                after = [w for w in words if 0 <= w.rect.x0 - g.rect.x1 <= 1.5 * w.size]
                # (the words after it may be a line of their own: the operator's box widened the
                # gap past what build_lines joins - "... add up: ∑ d(v) = 2|E|")
                other = None
                if before and not after:
                    other = next((o for o in out if o is not host and o is not g_line
                                  and abs(o.baseline - host.baseline) <= 0.2 * host.size
                                  and any(0 <= w.rect.x0 - g.rect.x1 <= 1.5 * w.size and not extension_font(w.font)
                                          for w in o.spans)), None)
                    if other:
                        after = [w for w in other.spans if 0 <= w.rect.x0 - g.rect.x1 <= 1.5 * w.size]
                prose = LinesMixin.prose_word
                # (next to a word of prose: inside a formula - between a relation and a bracket,
                # or its variables, which beamer's sans math sets in a text italic - it goes with
                # that formula wherever the formula goes; a theorem's italic words are prose)
                # Or a big operator in a line of prose, words of the line level with it on both
                # sides: newtx's and newpx's math (newtxsf's too) sets every neighbour of
                # `L(θ) = ∑ᵢ ℓ(...)` in a math font ('=' txmiaX or zsfmia, ℓ NewTXMI), where CM's
                # ') =' is a CMR10 span. An operator, not a radical: the first word after it past
                # its scripts stands a thin space off (ℓ 4.5 pt after the ∑), where a radicand starts
                # under the radical's bar, at its edge (13_inline_math's Cauchy-Schwarz theorem:
                # ⟨ 0.2 pt into the √; joined, the theorem and the paragraph after it became one box).
                at_level = {id(w) for w in level}
                operand = min((w for w in words if w.size > 0.8 * g.size and g.rect.cx < w.rect.x0 <= g.rect.x1 + 1.5 * w.size),
                              key=lambda w: w.rect.x0, default=None)  # (a radicand may start inside its sign's box)
                inside = before and (any(map(prose, before + after)) or (
                    any(id(w) in at_level for w in before) and operand is not None and id(operand) in at_level
                    and operand.rect.x0 - g.rect.x1 >= OPERATOR_SET_OFF_EM * operand.size
                    and prose_share(host.content) >= DISPLAY_WORD_SHARE))
                starts = not before and words and abs(g.rect.x0 - min(w.rect.x0 for w in words + [g])) <= 0.5 and any(
                    l is not host and l is not g_line and abs(l.x0 - g.rect.x0) <= 1.5
                    and 0.8 * host.size <= abs(l.baseline - host.baseline) <= 2.2 * host.size
                    and prose_share(l.content) >= DISPLAY_WORD_SHARE for l in out)
                if level and after and (inside or starts):
                    out.remove(g_line)
                    if other:
                        out.remove(other)
                    joined = new_line(host.spans + g_line.spans + (other.spans if other else []))
                    joined.tab = host.tab
                    out[out.index(host)] = joined
                    break
        return out

    @staticmethod
    def join_inline_matrices(lines: list[Line]) -> list[Line]:
        """An inline matrix in a sentence (`For $A = \\begin{pmatrix} 2 & 1 \\\\ 1 & 2
        \\end{pmatrix}$, the vector ...`) leaves its row's baseline empty between its big
        delimiters: CMEX parentheses hanging from origins 1.4 em above it, its rows 0.6 em over
        and under it. Line building cut the sentence there ("For A =" | ", the vector v = ...",
        40 pt apart) and made lines of the delimiters and of each matrix row; "For A =" went
        complex as a formula, the matrix with it as a display, and the paragraph after it into
        that display's picture (or, mid-sentence, three boxes: "... the matrix B =", "and it").
        A matrix is two big glyphs of one height just after a word of a line, rows of it above
        and below that line's baseline, and nothing else in their box: the delimiters, the rows
        and the words after it on the baseline are that line's, its formula a hole there
        (`formula_holes`).

        Only in a sentence: two words of prose on the row (a display's lead "I₃ =" has none, and
        stays a display, its pieces joined by `same_formula`), one before the matrix or the row in
        a paragraph's flow (`in_sentence`: a display's \\text words after it are none)."""
        out = list(lines)
        k = 0
        while k < len(out):
            joined = LinesMixin.matrix_joined(out[k], out)
            if joined is None:
                k += 1
                continue
            line, gone = joined
            out[k] = line
            out = [o for o in out if not any(o is g for g in gone)]
            k = out.index(line)  # (another matrix further along the same sentence)
        return out

    @staticmethod
    def matrix_joined(host: Line, lines: list[Line]) -> tuple[Line, list[Line]] | None:
        """`join_inline_matrices` for one line: the line with an inline matrix after one of its
        words joined to it, and the lines that went into it; None when there is none."""
        if not host.spans or not all(s.horizontal for s in host.spans):
            return None
        size, base = host.size, host.baseline
        for e in host.spans:
            for d1 in (s for o in lines if o is not host for s in o.spans if extension_font(s.font) and s.horizontal):
                if not (0 <= d1.rect.x0 - e.rect.x1 <= size and base - 4 * size <= d1.rect.y0 <= base - 0.5 * size):
                    continue
                d2 = min((s for o in lines if o is not host for s in o.spans if extension_font(s.font)
                          and s.rect.x0 >= d1.rect.x1 - 0.5 and abs(s.rect.y0 - d1.rect.y0) <= 0.25 * size
                          and abs(s.rect.h - d1.rect.h) <= 0.25 * size), key=lambda s: s.rect.x0, default=None)
                if d2 is None:
                    continue
                # (as far under the baseline as its top is over it: the matrix is centred on the axis)
                box = Rect(d1.rect.x0, d1.rect.y0, d2.rect.x1, 2 * base - d1.rect.y0)
                if any(min(s.rect.x1, box.x1) - max(s.rect.x0, box.x0) > 0.5 for s in host.spans):
                    continue  # (the line's own words run through it)
                members = [o for o in lines if o is not host and all(box.contains_rect(s.rect, tol=0.5) for s in o.spans)]
                held = [s for o in members for s in o.spans]
                if not any(d1 is s for s in held) or not any(d2 is s for s in held):
                    continue  # (a delimiter's line runs out of the box)
                rows = [s for s in held if not extension_font(s.font) and s.text.strip()]
                if not (any(s.baseline <= base - 0.3 * size for s in rows) and any(s.baseline >= base + 0.3 * size for s in rows)):
                    continue
                after = next((o for o in lines if o is not host and not any(o is m for m in members)
                              and all(s.horizontal for s in o.spans) and abs(o.baseline - base) <= 0.2 * size
                              and -0.5 <= min(s.rect.x0 for s in o.spans) - d2.rect.x1 <= 1.5 * size), None)
                around = host.spans + (after.spans if after is not None else [])
                words = [w for s in around if LinesMixin.prose_word(s) for w in WORD_RE.findall(s.text) if w not in OPERATOR_NAMES]
                gone = members + ([after] if after is not None else [])
                if len(words) < 2 or not LinesMixin.in_sentence(host, box, gone, lines):
                    continue

                def rank(s: Span) -> tuple[int, float, float]:
                    side = 0 if s.rect.cx < d1.rect.x1 else 2 if s.rect.cx > d2.rect.x0 else 1
                    return side, s.baseline if side == 1 else 0.0, s.rect.x0
                before = [s for s in host.spans if s.rect.x1 <= box.x0 + 0.5]
                rest = [s for s in host.spans if s.rect.x1 > box.x0 + 0.5]
                line = new_line(before + sorted(held, key=rank) + sorted(rest + (after.spans if after is not None else []),
                                                                         key=lambda s: s.rect.x0))
                line.tab = host.tab
                return line, gone
        return None

    @staticmethod
    def in_sentence(host: Line, box: Rect, gone: list[Line], lines: list[Line]) -> bool:
        """Whether the matrix in `box` after a word of `host` is in a sentence (`matrix_joined`),
        `gone` the lines that would join it: a word of prose before it on its row ("For A =",
        "... is the matrix B ="), an item's label opening the row (`\\item $B = (M)$ is the
        identity`: an item is never a display), or its row flush with a line of words a line
        pitch or two above or below, plus how far the matrix reaches past a line's depth (a
        paragraph's line opening on its formula, "A = (M) is symmetric", 31 pt from the next
        line after a \\bigskip: 2.9 em, the matrix 1.5 em under its baseline, 1.2 em past a
        line's). Not a display's \\text words after it (`\\[ M = (M) \\quad\\text{for all real
        numbers } a, b \\]`): its row has no word before the matrix, no label, and is centred,
        starting 61 pt right of the paragraph lines 28 and 30 pt around it; joined, the display
        became a centred box of its words with the matrix a hole in it. (With only a flush line
        within 2.2 em, 818f84e split items 31 pt apart into "B =" with the bullet, the matrix and
        a bulletless "is the identity", three such items' matrices one picture over them all.)"""
        lead = [s for s in host.spans if s.rect.x1 <= box.x0 + 0.5 and LinesMixin.prose_word(s)
                and any(w not in OPERATOR_NAMES for w in WORD_RE.findall(s.text))]
        if lead:
            return True
        first = min(host.spans, key=lambda s: s.rect.x0)
        label = first.text.strip()
        if first.rect.x1 <= box.x0 + 0.5 and len(host.spans) > 1 and (label in BULLET_GLYPHS or ENUM_RE.match(label)):
            return True
        size = host.size
        reach = max(0.0, host.baseline - box.y0 - 0.3 * size)  # (box is centred on the baseline: its depth past 0.3 em)
        return any(o is not host and not any(o is g for g in gone) and abs(o.x0 - host.x0) <= 1.5
                   and 0.8 * size <= abs(o.baseline - host.baseline) <= 2.2 * size + reach
                   and any(LinesMixin.prose_word(s) and WORD_RE.search(s.text) for s in o.spans) for o in lines)

    @staticmethod
    def join_hanging_delimiters(lines: list[Line]) -> list[Line]:
        """Big delimiters around an inline formula (`and the mean $\\biggl(\\frac{1}{n}\\biggr)$
        goes last`) hang from origins 1.4 em over the words' baseline, side by side: a line of
        their own, while the fraction's 1 and n, 0.39 and 0.34 em off the baseline, joined the
        words' line between their gaps. The pair stayed in the background, and the fraction
        became the runs "1⁄n" Slides set elsewhere (`join_hanging_operators` takes one glyph,
        `join_inline_matrices` a matrix whose rows are lines of their own). A line of two or more
        extension glyphs of one height on one row, with nothing else but their scripts
        (\\Bigl[\\frac12\\Bigr]^{3}'s 3), hanging over a line of prose whose words stand on
        both sides of it and in its gaps, never under a glyph, is in that line: the delimiters
        and what they enclose become a formula hole there. Only in a sentence or an item
        (`in_sentence`): a display's `f(x) = \\Bigl(\\frac{a}{b}\\Bigr) + c` stays one picture."""
        out = list(lines)
        for g_line in list(out):
            ext = sorted((s for s in g_line.spans if extension_font(s.font)), key=lambda s: s.rect.x0)
            if len(ext) < 2 or not all(s.horizontal for s in g_line.spans):
                continue
            first, last = ext[0], ext[-1]
            if any(abs(s.rect.y0 - first.rect.y0) > 0.25 * first.size or abs(s.rect.h - first.rect.h) > 0.25 * first.size
                   for s in ext) or any(not extension_font(s.font) and s.size > 0.8 * first.size for s in g_line.spans):
                continue
            end = max(s.rect.x1 for s in g_line.spans)
            for host in out:
                if host is g_line or not all(s.horizontal for s in host.spans):
                    continue
                size, base = host.size, host.baseline
                if not (base - 4 * size <= first.rect.y0 <= base - 0.5 * size and first.rect.y1 <= base + 0.3 * size):
                    continue  # (hanging from over the words, as a CMEX glyph hangs from its origin)
                words = [w for w in host.spans if not extension_font(w.font) and w.text.strip()]
                if any(min(w.rect.x1, s.rect.x1) - max(w.rect.x0, s.rect.x0) > 0.5 for w in words for s in g_line.spans):
                    continue  # (the line's words run under a glyph: not its gaps)
                inner = [w for w in words if first.rect.x1 - 0.5 <= w.rect.x0 and w.rect.x1 <= last.rect.x0 + 0.5]
                before = [w for w in words if 0 <= first.rect.x0 - w.rect.x1 <= 1.5 * size]
                after = [w for w in words if 0 <= w.rect.x0 - end <= 1.5 * size]
                box = Rect(first.rect.x0, first.rect.y0, end, 2 * base - first.rect.y0)
                if inner and before and after and LinesMixin.in_sentence(host, box, [g_line], out):
                    out.remove(g_line)
                    joined = new_line(host.spans + g_line.spans)
                    joined.tab = host.tab
                    out[out.index(host)] = joined
                    break
        return out

    def join_turned_glyphs(self, lines: list[Line]) -> list[Line]:
        """A turned word between level words of its line (`turned_between`: \\rotatebox{20}{very},
        an upside-down or \\reflectbox'ed word) is levelled into a hole of that line: its
        picture shows it turned, and the words around it stay one native line. Joined as turned,
        the whole sentence was baked; kept apart from it, the words on either side of it were two
        boxes (rot.tex: "This is a" 27.2 pt, 2.5 em, from "important", the turned "very" between).
        A line whose turned words are not all set between its words stays turned.

        A lone glyph the PDF draws turned (txfonts' `\\circlearrowleft` is ⟳ turned 120°) in
        the gap of a level line: its origin lies off the line's baseline, so line building left it a
        line of its own, read as rotated and kept in the background, while the words around it
        reflowed and Slides set its gap elsewhere ("Aut(X̃ | X)ᵒᵖ ⟳ p⁻¹(x)", real_beamer-monodromy
        s17). Centred on words of that line with words on both sides, it is a hole of that line:
        level at its baseline, its box the turned box cut to the gap between its neighbours (its
        picture grows to its ink at render). Never between words of the deck's furniture when it
        is none (or the other way about), as line building keeps them apart: a sidebar's turned
        icon lying on a row of a background texture of faint icons (concrete's cgauss) was that
        row's hole, and the row a formula picture over the slide."""
        out = [level_turned_words(line) for line in lines]
        for g_line in list(out):
            texts = [s for s in g_line.spans if s.text.strip()]
            if len(texts) != 1 or any(s.horizontal for s in g_line.spans) or len(texts[0].text.strip()) > 2:
                continue
            g = texts[0]
            for host in out:
                if host is g_line or not all(s.horizontal for s in host.spans):
                    continue
                words = [w for w in host.spans if w.text.strip()]
                if any((w.id in self.furniture) != (g.id in self.furniture) for w in words):
                    continue
                level = [w for w in words if g.rect.h <= TURNED_TALL * w.rect.h
                         and abs(g.rect.cy - w.rect.cy) <= 0.5 * w.size]
                before = [w for w in words if 0 <= g.rect.cx - w.rect.x1 <= TURNED_REACH * w.size]
                after = [w for w in words if 0 <= w.rect.x0 - g.rect.cx <= TURNED_REACH * w.size]
                if not (level and before and after):
                    continue
                x0, x1 = max(g.rect.x0, max(w.rect.x1 for w in before)), min(g.rect.x1, min(w.rect.x0 for w in after))
                if x1 - x0 < 0.2 * g.size:
                    continue  # no gap left for it: a glyph over the words, not between them
                top, bottom = min(w.rect.y0 for w in level), max(w.rect.y1 for w in level)
                level_g = replace(g, rect=Rect(x0, max(g.rect.y0, top), x1, min(g.rect.y1, bottom)),
                                  baseline=host.baseline, horizontal=True)
                joined = new_line(host.spans + [level_g])
                joined.tab = host.tab
                joined.holes = [[level_g]]
                out.remove(g_line)
                out[out.index(host)] = joined
                break
        return out

    def join_inline_pictures(self, lines: list[Line]) -> list[Line]:
        """A raster image TeX set between two words of a line (`press the
        \\includegraphics[height=1em]{icon} button`) is a hole of that line, as a formula's
        picture is: left in the background while Slides set the words at its own widths, the
        icon ended up over 'button' (an em space stood in for it), and at 1.4 em its gap (22.6
        pt between 'the' and 'button', past build_lines' 2 em) cut the sentence into two lines
        of two boxes. Its stand-in is a span of the line (`INLINE_PICTURE`, `drawn`: no page
        object) over the image's columns within the words' height; `inline_pictures` names its
        image, the hole's picture (`classify`). Only an image level with words on both sides a
        word space or so away (`INLINE_PICTURE_GAP_EM`), at most `INLINE_PICTURE_TALL` em tall
        and `INLINE_PICTURE_WIDE` wide, with no word on it (a photo under text, a numbered
        ball): an item's icon or ball has no word before it, a picture in its own column no
        words a word space away. Two lines it splits join only where neither edge of the gap is
        a column's: no other line starting where the second does, nor another image at its x
        (a column of icon bullets beside the left column's ragged ends). An item opening on the
        picture has its list marker before it (`item_marker`): the line joins it, its words and
        the picture's stand-in, the bullet's item. Not in the header or footer band, whose logo
        between words is the theme's (`icons`' band)."""
        out = list(lines)
        for im in self.raw["images"]:
            r = Rect.of(im["bbox"])
            if not 0.15 * self.H < r.cy < 0.88 * self.H:
                continue
            words = [(s, l) for l in out for s in l.spans if s.text.strip() and s.horizontal]
            if any(s.rect.intersects(r.expand(-0.5)) for s, _ in words):
                continue

            before, after = inline_neighbours(r, words)
            if not after:
                continue
            right, b = min(after, key=lambda w: w[0].rect.x0)
            marker = self.item_marker(r, right, b, before, out)
            if marker is not None:
                stand = new_span(id=f"{im['id']}p", text=INLINE_PICTURE, font=right.font, size=right.size,
                                 color=right.color, rect=Rect(r.x0, max(r.y0, right.rect.y0), r.x1, min(r.y1, right.rect.y1)),
                                 baseline=right.baseline, horizontal=True, info=right.info, link=None, drawn=True, visual=None)
                parts = marker + [b]
                joined = new_line(sorted([s for p in parts for s in p.spans] + [stand], key=lambda s: s.rect.x0))
                joined.tab = b.tab
                joined.holes = [h for p in parts for h in p.holes] + [[stand]]
                joined.hole_pads = [g for p in parts for g in p.hole_pads]
                joined.limits = [lim for p in parts for lim in p.limits]
                out[out.index(b)] = joined
                for p in marker:
                    out.remove(p)
                self.inline_pictures[stand.id] = im["id"]
                continue
            if not before:
                continue
            left, a = max(before, key=lambda w: w[0].rect.x1)
            if abs(left.baseline - right.baseline) > 0.1 * left.size or abs(left.size - right.size) > 0.5:
                continue
            if a is not b:
                if max(s.rect.x1 for s in a.spans) > left.rect.x1 + 0.5 or min(s.rect.x0 for s in b.spans) < right.rect.x0 - 0.5:
                    continue  # (the gap is not where one line ends and the other starts)
                if any(abs(l.rect.x0 - right.rect.x0) <= 1 for l in out if l is not a and l is not b and l.spans) or \
                        any(o is not im and abs(o["bbox"][0] - r.x0) <= 1 and not inline_neighbours(Rect.of(o["bbox"]), words)[0]
                            for o in self.raw["images"]):
                    continue  # (a column's edge: another line's start, or an image no word stands before)
            top, bottom = min(left.rect.y0, right.rect.y0), max(left.rect.y1, right.rect.y1)
            stand = new_span(id=f"{im['id']}p", text=INLINE_PICTURE, font=left.font, size=left.size, color=left.color,
                             rect=Rect(r.x0, max(r.y0, top), r.x1, min(r.y1, bottom)), baseline=left.baseline,
                             horizontal=True, info=left.info, link=None, drawn=True, visual=None)
            parts = [a] if a is b else [a, b]
            joined = new_line([s for p in parts for s in p.spans] + [stand])
            joined.tab = a.tab
            joined.holes = [h for p in parts for h in p.holes] + [[stand]]
            joined.hole_pads = [g for p in parts for g in p.hole_pads]
            joined.limits = [lim for p in parts for lim in p.limits]
            out[out.index(a)] = joined
            if b is not a:
                out.remove(b)
            self.inline_pictures[stand.id] = im["id"]
        return out

    def join_inline_formulas(self, lines: list[Line]) -> list[Line]:
        """A structural formula set in a line of prose (`Ethanol is \\chemfig{H_3C-CH_2-OH} in
        the lab.`, `chemical_bonds`) and the line around it are one line, its atoms a hole of
        it (`graphic_holes`): its bonds, 20 pt gaps between atoms, cut the sentence into pieces
        that were a figure's labels, the whole sentence one picture, or joined the lines above
        and below as wrapped lines ("An ester Et Tosyl R′"). The line's pieces are those with a
        word in the formula's box or ending or starting within `INLINE_PICTURE_GAP_EM` of it,
        level with an atom of it on the formula's row; an atom raised off that row (the =O of an
        ester) joins as the hole's. A formula with no prose beside it (one set alone or centred)
        stays a figure."""
        out = list(lines)
        for f in self.formulas:
            def words(l: Line) -> list[Span]:
                return [s for s in l.spans if s.text.strip()]
            inside = [l for l in out if words(l) and all(f.contains_rect(s.rect, tol=0.5) for s in words(l))]
            atoms = [s for l in out for s in words(l) if f.contains_rect(s.rect, tol=0.5)]
            if not atoms:
                continue

            def level(l: Line) -> bool:
                return any(abs(s.baseline - a.baseline) <= 0.3 * a.size for s in words(l) for a in atoms)

            def beside(l: Line) -> bool:
                ws = words(l)
                if any(f.contains_rect(s.rect, tol=0.5) for s in ws):
                    return True
                size = max(s.size for s in ws)
                return -0.5 <= f.x0 - max(s.rect.x1 for s in ws) <= INLINE_PICTURE_GAP_EM * size or \
                    -0.5 <= min(s.rect.x0 for s in ws) - f.x1 <= INLINE_PICTURE_GAP_EM * size
            prose = [l for l in out if words(l) and not any(l is i for i in inside) and level(l) and beside(l)]
            if not prose:
                continue
            parts = [l for l in out if any(l is p for p in prose + inside)]
            joined = new_line(sorted([s for p in parts for s in p.spans], key=lambda s: s.rect.x0))
            joined.tab = min(parts, key=lambda p: p.rect.x0).tab
            joined.holes = [h for p in parts for h in p.holes]
            joined.hole_pads = [g for p in parts for g in p.hole_pads]
            joined.limits = [lim for p in parts for lim in p.limits]
            out[out.index(parts[0])] = joined
            for p in parts[1:]:
                out.remove(p)
        return out

    def item_marker(self, r: Rect, right: Span, b: Line, before: list[tuple[Span, Line]], lines: list[Line]) -> list[Line] | None:
        """The lines holding the list marker before an item's picture (`\\item
        \\includegraphics[height=1.1em]{logo} Launch ...`), the picture set between the marker and
        the item's words: [] when the marker is on the words' line, None when none stands there.
        The marker is a bullet glyph or a list number opening its line (beamer's ▶, MSAM10, its
        baseline 1.24 pt = 0.114 em above the words': no word of theirs) with nothing else on
        it, or a ball image (`small_images`) and the lines its label wholly lies on; either
        level with the words and at most `INLINE_PICTURE_GAP_EM` left of the picture (\\labelsep,
        0.5 em). Refused as a gap in one sentence, the ▶ was a paragraph of its own, the words
        a bulletless second box and the pictures baked into the background: the sibling item's
        words starting at the same x were taken for a column's edge (ico.pdf), and in a ball
        theme no word stood before the picture at all (Madrid)."""
        size = right.size
        def level(m: Rect) -> bool:
            return -0.5 <= r.x0 - m.x1 <= INLINE_PICTURE_GAP_EM * size and \
                right.baseline - 0.9 * size <= m.cy <= right.baseline + 0.1 * size
        on_ball = [ir for _, ir in self.small_images
                   if 0.8 <= ir.w / max(ir.h, 0.01) <= 1.25 and ir.h <= 1.2 * size and level(ir)]
        def on_a_ball(s: Span) -> bool:
            return any(ir.expand(0.5).contains(s.rect.cx, s.rect.cy) for ir in on_ball)
        # (the words' line holding words left of the picture: it opens no item)
        lead = [s for s in b.spans if s.text.strip() and s.rect.x0 < right.rect.x0 - 0.5 and not on_a_ball(s)]
        if before and not all(on_a_ball(s) for s, _ in before):
            left, a = max(before, key=lambda w: w[0].rect.x1)
            token = left.text.strip()
            first = min(a.spans, key=lambda s: s.rect.x0)
            if left is first and (token in BULLET_GLYPHS or ENUM_RE.match(token)) and level(left.rect) and \
                    abs(left.size - size) <= 0.5 and all(s is left for s in lead) and \
                    (a is b or all(s is left or not s.text.strip() for s in a.spans)):
                return [] if a is b else [a]
            return None
        if not on_ball or lead:
            return None
        return [l for l in lines if l is not b and l.spans
                and all(on_ball[0].expand(0.5).contains(s.rect.cx, s.rect.cy) for s in l.spans)]

    @staticmethod
    def prose_word(w: Span) -> bool:
        """A word of prose, not a formula's: text fonts, and in italic only a word of three or
        more letters (beamer's sans math sets variables in a text italic; a theorem's italic
        words are prose)."""
        return w.info.family != "math" and not w.font.startswith(("CMSY", "CMMI")) and (
            not w.info.italic or re.fullmatch(r"[^\W\d_]{3,}[,.;:]?", w.text.strip()) is not None)

    @staticmethod
    def read_lines(lines: list[Line], spans: list[Span]) -> None:
        """Each line that holds right-to-left letters read as one (`bidi.logical_line`): its spans'
        reading order (`Span.reading`, which `bidi.logical_spans` keeps) and their texts, which a
        span alone cannot say - ':7' in a Hebrew title is '7:', 12-13 is drawn 13-12, a formula
        starting with a number is one island, and a Hebrew line starting with a Latin name still
        reads right to left (the page's own direction, `bidi.page_direction`). A span whose text
        something rewrote since `spans` made it keeps that text."""
        prior = bidi.page_direction(s.visual or "" for s in spans)
        for n, line in enumerate(lines):
            items = sorted(line.spans, key=lambda s: s.rect.x0)
            texts = [s.visual for s in items if s.visual is not None]
            if len(texts) < len(items) or not all(s.horizontal for s in items) or \
                    not any(bidi.has_rtl(t) for t in texts):
                continue
            widths = [max(b.rect.x0 - a.rect.x1, a.rect.x0 - b.rect.x1) for a, b in zip(items, items[1:])]
            joins = [" " if w > 0.15 * b.size and not ta.endswith(" ") and not tb.startswith(" ")
                     else "" for w, ta, tb, b in zip(widths, texts, texts[1:], items[1:])]
            base = bidi.line_base(texts, prior)
            spaced = bidi.spaced(texts, base, joins)
            for rank, (i, text) in enumerate(bidi.logical_line(texts, base, joins)):
                s = items[i]
                if s.text == bidi.logical_text(texts[i]):
                    s.text = text
                s.reading = (n, rank, base, widths[spaced[i]] if i in spaced else 0.0)

    def over_panel_edge(self, a: Span, b: Span, pa: int | None, pb: int | None, gap: float, size: float) -> bool:
        """Two pieces nearly touching where one's panel ends: the other starts inside that panel
        and runs over its edge (its centre outside). A listing line overfull by a character
        ('"order-service",' against its frame) left the comma a box of its own, set 70 px away."""
        if pa == pb or gap > 0.3 * size:
            return False
        for inner, outer, p in ((a, b, pa), (b, a, pb)):
            if p is None:
                continue
            box = self.panels[p].bbox
            r = outer.rect
            if box.contains(r.x0 + 0.1, r.cy) and not box.contains(r.cx, r.cy) and r.w <= 1.5 * size:
                return True
        return False

    def outside_panel(self, a: Span, b: Span, pa: int | None, pb: int | None, size: float) -> bool:
        """Of two words, one stands on a panel and the other on none, more than any word space
        (GUTTER_WIDE_EM) outside that panel's edge: the words of two texts, whatever their colour.
        A line runs on into a box of its own colour only a word space from its edge (an inline
        \\colorbox, 0.33 em before its \\fboxsep). An Arabic item's first word, 'تقييم', ended
        1.6 em before the block in the column beside it, its ball under the block's edge (XeTeX
        hung it 15 pt right of the item's words), and joined the block's first line 1.97 em away,
        2.6 pt lower: one line read as the block's words, two em spaces and the item's, and the
        item without its ball (variations k_rtl/k1). Over the built and hunt decks the words a
        panel's edge parts that do run on are numbers (a listing's line numbers 1.2-1.41 em
        outside its frame, Bergen's label column 0.67 em), or both on panels of their own
        (AnnArbor's headline, 0.92 em from either; a diagram's 'B' and 'C')."""
        if pa is None and pb is not None:
            outer, p = a, pb
        elif pb is None and pa is not None:
            outer, p = b, pa
        else:
            return False
        box, r = self.panels[p].bbox, outer.rect
        return max(box.x0 - r.x1, r.x0 - box.x1) > GUTTER_WIDE_EM * size

    def figure_label_apart(self, spans: list[Span], a: Span, b: Span, gap: float, size: float) -> bool:
        """A figure's label beside a column of words right of the figure (a pie's pin label
        on the baseline of a list item's second line, 0.8 em from it): the label is next to
        the figure's graphics (its pin), the words well clear of them and starting where the
        column's other lines start. More than a word space apart, they are no line - joined, the
        label opened the list's line and the item split there. The label is a word: an item's
        own label (a dingbat, '1.', '(a)') stands its labelsep (0.5 em) before the same edge."""
        if gap <= 0.6 * size or not self.regions:
            return False
        left, right = (a, b) if a.rect.x0 < b.rect.x0 else (b, a)
        if sum(c.isalnum() for c in left.text) < 2 or re.fullmatch(r"\(?\w{1,3}[.):]", left.text.strip()):
            return False
        # The column's piece is words too: a lone number right of a line is the label of an item
        # read right to left, its ball's digit ('1' hanging right of a Hebrew item, the balls
        # below it the same column), and apart from its item the ball lost its number.
        if sum(c.isalnum() for c in right.text) < 2:
            return False
        def near(s: Span) -> bool:
            return any(r.distance(s.rect) <= 0.5 * size for r in self.regions)
        if not near(left) or near(right):
            return False
        edge = {round(s.baseline) for s in spans if s is not right and abs(s.rect.x0 - right.rect.x0) <= 1.0
                and abs(s.baseline - right.baseline) > 0.5 * size}
        return len(edge) >= 2

    @staticmethod
    def block_of(band: list[Span], a: Span, b: Span, size: float) -> list[Span]:
        """The spans of `band` in the block of rows `a` and `b` stand in: rows following each
        other with less than an em of empty height between them. A paragraph set apart below
        (or above) by more is another block, whose words may run across a gap of this one: an
        align*'s rows ('Q[i] = ... ∈ ℝ^{C×d}' and 'the query block of chunk i.', a column apart
        like the row above them) were joined into one line by the 'We define K, V, O in a similar
        way.' 2.7 em under them, and the description moved with the formula's narrower letters
        (real_linear-attention-a s18)."""
        lo, hi = min(a.rect.y0, b.rect.y0), max(a.rect.y1, b.rect.y1)
        taken: set[int] = set()
        grown = True
        while grown:
            grown = False
            for s in band:
                if id(s) not in taken and s.rect.y0 < hi + size and lo - size < s.rect.y1:
                    lo, hi = min(lo, s.rect.y0), max(hi, s.rect.y1)
                    taken.add(id(s))
                    grown = True
        return [s for s in band if id(s) in taken]

    @staticmethod
    def channel(block: list[Span], x0: float, x1: float) -> float | None:
        """The middle of the wider stretch at either end of x0..x1 that no span of `block`
        covers, or None. Where columns abut, the channel through the rows runs along the next
        column's edge (or a right-aligned column's): a stretch elsewhere is the chance alignment
        of other rows' word spaces, 1.3 pt between '1e-9' and '98.76' under the \\quad after
        'v1.2.3-rc4' (27_text_fit)."""
        over = [s for s in block if s.rect.x1 > x0 and s.rect.x0 < x1]
        if not over:
            return (x0 + x1) / 2
        lo, hi = min(s.rect.x0 for s in over), max(s.rect.x1 for s in over)
        if lo <= x0 and hi >= x1:
            return None
        return (x0 + lo) / 2 if lo - x0 > x1 - hi else (hi + x1) / 2

    @staticmethod
    def column_starts(spans: list[Span], words: list[bool]) -> list[tuple[float, float]]:
        """(x0, baseline) of each word of prose that starts a column inside its row: the words
        before it on its baseline end more than GUTTER_WIDE_EM before it."""
        order = sorted(range(len(spans)), key=lambda i: spans[i].baseline)
        bases = [spans[i].baseline for i in order]
        out: list[tuple[float, float]] = []
        for i, s in enumerate(spans):
            if not words[i]:
                continue
            reach = 0.5 * 2.5 * s.size  # (build_lines' rows: half the larger size, at most 2.5x)
            lo, hi = bisect_left(bases, s.baseline - reach), bisect_right(bases, s.baseline + reach)
            before = [t.rect.x1 for t in (spans[k] for k in order[lo:hi]) if t is not s
                      and abs(t.baseline - s.baseline) <= 0.5 * max(s.size, t.size)
                      and min(s.rect.y1, t.rect.y1) > max(s.rect.y0, t.rect.y0) and t.rect.x1 <= s.rect.x0 + 0.5]
            if before and s.rect.x0 - max(before) > GUTTER_WIDE_EM * s.size:
                out.append((s.rect.x0, s.baseline))
        return out

    @staticmethod
    def column_start(starts: list[tuple[float, float]], a: Span, b: Span) -> bool:
        """The right one of two words a word space apart starts where two other rows start a
        column (`column_starts`): three abutting [onlytextwidth] columns of 0.333\\textwidth
        leave a ragged line's end and a word space, 0.22 em between 'the' and 'hides' (as narrow
        as a shrunk word space), on the row between two whose gaps there are 1.58 and 2.4 em
        (variations-4). `gutter` is asked about the gap; what it asks of other rows decides."""
        right = a if a.rect.x0 > b.rect.x0 else b
        size = max(a.size, b.size)
        rows = {round(base, 1) for x, base in starts
                if abs(x - right.rect.x0) <= 0.5 and abs(base - right.baseline) > 0.5 * size}
        return len(rows) >= 2

    @staticmethod
    def ends_justified_line(left: Span, others: list[Span], mid: float) -> bool:
        """`left`, the word before a gap, ends its column's justified line: a word (letters, no
        number or bullet) ending within 0.5 pt of where the last words before the gap's middle
        `mid` end on two other rows of `others`, the column's measure. A narrow justified
        column stretches a short line's spaces past where a label's line ends: 2.5 em from
        'consistent' to 'con-', 2.65 em from 'scalability' to 'that', in a 0.3\\textwidth
        column whose rows all end at 120.1 pt (just t1). A label starting the next column's
        line (a ball's '1', a TOC's '7') is a number, and ends where the next column's numbers
        do, not at its words' measure."""
        label = left.text.strip()
        if not any(c.isalpha() for c in label) or NUMBERING_RE.match(label) or label in BULLET_GLYPHS:
            return False
        ends: dict[int, float] = {}
        for s in others:
            if s.rect.x1 <= mid:
                ends[round(s.baseline)] = max(ends.get(round(s.baseline), s.rect.x1), s.rect.x1)
        return sum(abs(x1 - left.rect.x1) <= 0.5 for x1 in ends.values()) >= 2

    @staticmethod
    def gutter(spans: list[Span], a: Span, b: Span, size: float) -> bool:
        """`gutter_of`, looking back past a gutter before the gap's left word."""
        return LinesMixin.gutter_of(spans, a, b, size, True)

    @staticmethod
    def sentence_space(row: list[Span], left: Span, right: Span, size: float) -> bool:
        """The gap from `left` to `right` is the space after a sentence (`SENTENCE_END`) on a line
        TeX stretched: no narrower than the line's own word spaces and no wider than
        SENTENCE_STRETCH times them, the gaps between the words of `row` (the spans on their
        baseline) that run on from the two within GUTTER_WIDE_EM, wider than a kern. \\nonfrenchspacing stretches a sentence's space three
        times as much as a word space and adds its extra space: a threeparttable note justified
        to its table's width set 0.92 em after 'parentheses.' among 0.49 em word spaces, and the
        table's rows above it, a \\bottomrule apart, had column gaps across it: '∗p<0.1,' became
        a label of the table's figure and was baked (hunt talks2-4). TeX's own relation, CM's
        0.333 em space, 0.167 stretch and 0.111 extra, is 3w - 0.56 em: 2.5 times the word space w
        up to a line stretched to 1.1 em spaces. Two columns' gutter (1.3 em and up) is that
        only beside word spaces of 0.52 em and more on both columns' lines; abutting columns'
        ragged end is narrower than a word space ('run.' 0.18 em before 'Hard', whose line's
        spaces are 0.33 em: variations h_columns)."""
        if not SENTENCE_END.search(left.text.strip()):
            return False
        words = sorted(row + [left, right], key=lambda s: s.rect.x0)
        gaps: list[float] = []
        at = {id(s): k for k, s in enumerate(words)}
        for start, step in ((at[id(left)], -1), (at[id(right)], 1)):
            k = start
            while 0 <= k + step < len(words):
                near, far = words[k], words[k + step]
                gap = far.rect.x0 - near.rect.x1 if step > 0 else near.rect.x0 - far.rect.x1
                if gap > GUTTER_WIDE_EM * size:
                    break
                if gap > GUTTER_KERN_EM * size:
                    gaps.append(gap)
                k += step
        if len(gaps) < 3:
            return False
        word = statistics.median(gaps)
        return word <= right.rect.x0 - left.rect.x1 <= SENTENCE_STRETCH * word

    @staticmethod
    def gutter_of(spans: list[Span], a: Span, b: Span, size: float, look_back: bool) -> bool:
        """The gap between two words on one baseline is the gutter between columns: no text
        just above or below crosses it, and another line there has a gap as wide (over 0.8 em)
        between words on both sides.

        That is enough after a long word, when the gap itself is that wide. A short word left
        of the gap is a label or number before its text (a TOC entry, a list label), a tick
        label or a table cell - or the last word of a column's line, which ends on a short word
        as often as not ("for", "a"; a multicol gutter is 1.3-1.8 em, under the 2 em words join
        at; abutting columns leave half an em). A column needs more
        evidence, and a long word's gap is a gutter with it too: the gap is not at the start
        of its line; another line has as wide a gap there with one side keeping to the same
        edge - a column starts (or a justified one ends) there; and on this line or such a
        one the words beside the gap run on like prose, wider than a table cell or tick.
        Words of a justified paragraph leave a channel of stretched spaces by chance, never
        edges, and this line's own words are no evidence (a \\framebox wider than its words).
        A label starts its line when the words before it on its baseline are another column's:
        more than 2 em away, or (`look_back`) a number or bullet behind a gutter of their own."""
        left, right = (a, b) if a.rect.x0 < b.rect.x0 else (b, a)
        mid = (left.rect.x1 + right.rect.x0) / 2
        y0, y1 = min(a.rect.y0, b.rect.y0) - 4 * size, max(a.rect.y1, b.rect.y1) + 4 * size
        band = [s for s in spans if s is not a and s is not b and s.rect.y1 > y0 and s.rect.y0 < y1
                and s.size <= 1.5 * size]  # (a frame title above spans all columns)
        block = LinesMixin.block_of(band, a, b, size)
        top, bottom = max(left.rect.y0, right.rect.y0), min(left.rect.y1, right.rect.y1)
        across = [s for s in block if s.rect.x0 < mid < s.rect.x1]
        if across:
            # Where columns abut, the gutter is the narrowest of the rows' gaps and need not
            # hold this one's middle: a \texttt word a column's line could not break ended
            # 0.12 em before the next column, across the middle of every other row's gap
            # (codereview t6). The gap is asked about through the block's channel, if it has
            # one - unless what lies across it stands on this row: a \sum hanging off the
            # baseline between 'minimize' and its limits fills the gap, whatever word space
            # it leaves before it (13_inline_math).
            free = None if any(s.rect.y1 > top and s.rect.y0 < bottom for s in across) \
                else LinesMixin.channel(block, left.rect.x1, right.rect.x0)
            if free is None:
                return False
            mid = free
        # (as build_lines has it: a script, a table cell a little off the paragraph's baseline)
        def same_line(s: Span, t: Span) -> bool:
            return abs(s.baseline - t.baseline) <= 0.5 * size and min(s.rect.y1, t.rect.y1) > max(s.rect.y0, t.rect.y0)
        if LinesMixin.sentence_space([s for s in band if same_line(s, left)], left, right, size):
            return False
        # Another row is evidence only where it has a gap itself: a row with a word across the
        # middle has none, whatever its words either side leave. A prose line a \bigskip above
        # 'Builds marked [icon] are', its 'holds' over the icon's 1.87 em gap, had a 2.8 em 'gap'
        # from 'toolbar' to 'every', the words wholly either side, and the line split at its
        # picture (hunt figures-3). And only a row of this one's block: a paragraph a \bigskip
        # away is no column beside this one: of two lines 'Click the [icon] button to open the
        # menu.', the lower one's 2.07 em gap made the upper one's 1.67 em a gutter (figures-3).
        crossing = [s for s in band if s.rect.x0 < mid < s.rect.x1]
        others = [s for s in block if not (same_line(s, left) or same_line(s, right))
                  and not any(same_line(c, s) for c in crossing)]
        if right.rect.x0 - left.rect.x1 > 0.8 * size and len(left.text.strip()) >= 6:
            # Another row's own gap across the middle, as wide: this row's words are no evidence,
            # nor is a word space on another row - in two justified minipages a loose line's
            # 0.89 em spaces were 'gutters' by the line's own words either side and by the next
            # row's 0.35 em space under them (hunt engtalk-5b)
            rows: dict[int, tuple[float, float]] = {}
            for s in others:
                lo, hi = rows.get(round(s.baseline), (float("-inf"), float("inf")))
                if s.rect.x1 <= mid:
                    lo = max(lo, s.rect.x1)
                elif s.rect.x0 >= mid:
                    hi = min(hi, s.rect.x0)
                rows[round(s.baseline)] = (lo, hi)
            if any(lo > float("-inf") and hi < float("inf") and hi - lo > 0.8 * size for lo, hi in rows.values()):
                return True
        pool = band + [a, b]
        # (a word ending its justified column's line has its line's words before it however far:
        # a 0.3\textwidth column stretched 'consistent' to 'con-' 2.5 em, and the hyphenated
        # word was read as a label starting a right column's line, 'frame- con- work', just t1)
        reach = float("inf") if LinesMixin.ends_justified_line(left, others, mid) else LABEL_REACH_EM * size
        before = [s for s in band if s.rect.x1 <= left.rect.x0 + 0.5 and same_line(s, left)
                  and left.rect.x0 - s.rect.x1 <= reach]
        if not before:
            # a label at the start of its line, the words further left on its baseline another
            # column's (a \small ball's '1' 0.83 em before 'Shard', the left column's item 5.7 em
            # before it, hunt engtalk-6; a two-column TOC's '7' 0.81 em before 'Ablations', the
            # other column's 'work' 2.6 em before it on a row of another pitch, themes-2)
            return False
        prev = max(before, key=lambda s: s.rect.x1)
        label = left.text.strip()
        if look_back and left.rect.x0 - prev.rect.x1 > GUTTER_WIDE_EM * size \
                and (NUMBERING_RE.match(label) or label in BULLET_GLYPHS) \
                and LinesMixin.gutter_of(spans, prev, left, size, False):
            # likewise behind a gutter of its own: the TOC in Warsaw, 'work' 1.04 em before '7'.
            # (A justified line's stretched space can be wider than the gutter: 1.86 em between
            # 'rows' and 'where', 1.26 em before the next minipage - and 'where' is no number.)
            return False
        if len(left.text.strip()) < 6 and len(right.text.strip()) < 6 and \
                not any(s.rect.x0 >= right.rect.x1 - 0.5 and same_line(s, right) for s in band):
            return False  # (right to left: its number ball, at the end)

        def run(start: Span, step: int) -> float:
            """Width of the words that follow on from `start` away from the gap."""
            words = sorted((s for s in pool if s is start or same_line(s, start)), key=lambda s: s.rect.x0)[::step]
            k = next(i for i, s in enumerate(words) if s is start)
            edge = start
            for s in words[k + 1:]:
                if max(s.rect.x0 - edge.rect.x1, edge.rect.x0 - s.rect.x1) > 0.8 * size:
                    break
                edge = s
            return max(start.rect.x1, edge.rect.x1) - min(start.rect.x0, edge.rect.x0)

        on_left = [s for s in others if s.rect.x1 <= mid]
        on_right = [s for s in others if s.rect.x0 >= mid]
        pairs: list[tuple[Span, Span]] = []
        ends: list[tuple[Span, Span]] = []
        for l in on_left:
            if any(s.rect.x1 > l.rect.x1 for s in on_left if same_line(s, l)):
                continue  # (l: the last word left of the gap on its line)
            across = [r for r in on_right if same_line(r, l)]
            if not across:
                continue
            r = min(across, key=lambda s: s.rect.x0)
            if r.rect.x0 - l.rect.x1 > 0.8 * size and \
                    (abs(r.rect.x0 - right.rect.x0) <= 1 or abs(l.rect.x1 - left.rect.x1) <= 1):
                pairs.append((l, r))
            elif r.rect.x0 - l.rect.x1 >= GUTTER_SHRUNK_EM * size and abs(r.rect.x0 - right.rect.x0) <= 0.5:
                ends.append((l, r))
        # A row whose words run to within a word space of where two others' next column starts
        # is that column's line too: its ragged end met the edge. Three abutting 0.333\textwidth
        # columns' lines run 7-7.8 em, under GUTTER_PROSE_EM, but the middle one's 'larger pages
        # make the' ends 0.22 em before 'hides', where 'Third,' and 'remaining' start after 1.58
        # and 2.4 em (variations-4). A table's cells are 2\tabcolsep apart, never a word space.
        at_edge = [(l, r) for l, r in pairs if abs(r.rect.x0 - right.rect.x0) <= 0.5]
        if at_edge and len(at_edge) + len(ends) >= 2:
            pairs += ends
        if GUTTER_SHRUNK_EM * size <= right.rect.x0 - left.rect.x1 <= GUTTER_ASK_EM * size and len(at_edge) < 2:
            # A word space itself (`column_start` asked) is a column's end only between two rows
            # starting the column there: Warsaw's headline 'Main' after 'Results' (and its
            # footline's 'Long', off this band) start where a two-line frame title's 'will'
            # follows 'that' 0.33 em on, and the title split there.
            return False
        # But a row of another block with a word starting where this row's right word does is the
        # next column's edge, whatever its own gap: abutting [onlytextwidth] columns leave a line's
        # ragged end, as little as 0.29 em ('here' before 'Costs' over a \vspace{1.5em}, 'here'
        # across the middle of 'regions' to 'Errors', 1.94 em), and their items or lines \itemsep
        # or \vspace apart are blocks of their own (codereview2 t4). TeX starts a column's lines at
        # one x (0.00 pt apart there); a chance edge is a word: 'every' 0.47 pt from the 'are'
        # after an icon's 1.87 em (figures-3), so both rows run on like a column's lines on both
        # sides, wider than 'Builds marked' (5.9 em), and its words are a word space off the edge.
        if right.rect.x0 - left.rect.x1 > GUTTER_WIDE_EM * size \
                and min(run(left, -1), run(right, 1)) >= GUTTER_PROSE_EM * size:
            mine = {id(s) for s in block}
            for e in band:
                if id(e) in mine or same_line(e, right) or abs(e.rect.x0 - right.rect.x0) > 0.5:
                    continue
                before_e = [s for s in band if s is not e and same_line(s, e) and s.rect.x1 <= e.rect.x0]
                if not before_e:
                    continue
                p = max(before_e, key=lambda s: s.rect.x1)
                if e.rect.x0 - p.rect.x1 >= GUTTER_SHRUNK_EM * size \
                        and min(run(p, -1), run(e, 1)) >= GUTTER_PROSE_EM * size:
                    pairs.append((p, e))
        return bool(pairs) and max(max(run(l, -1), run(r, 1)) for l, r in pairs + [(left, right)]) >= GUTTER_PROSE_EM * size

    @staticmethod
    def join_line_labels(lines: list[Line]) -> list[Line]:
        """A short label ("4:", "[2]") followed, further along the same baseline, by indented
        content (algorithmic, numbered code): one line whose content starts after a tab."""
        def is_label(span: Span) -> bool:
            return span.horizontal and bool(LINE_LABEL_RE.match(span.text.strip()))

        taken: set[int] = set()
        for label in lines:
            if len(label.spans) != 1 or not is_label(label.spans[0]) or id(label) in taken:
                continue
            candidates = [l for l in lines if l is not label and id(l) not in taken and l.spans[0].horizontal
                          and abs(l.baseline - label.baseline) <= 0.2 * max(l.size, label.size)
                          and 0.8 * max(l.size, label.size) <= l.rect.x0 - label.rect.x1 <= 8 * max(l.size, label.size)]
            if candidates:
                content = min(candidates, key=lambda l: l.rect.x0)
                label.spans += content.spans
                label.spans.sort(key=lambda s: s.rect.x0)
                label.tab = content.spans[0]
                taken.add(id(content))
        out = [l for l in lines if id(l) not in taken]
        for line in out:  # label and content close enough to have been joined already
            if line.tab is None and len(line.spans) >= 2 and is_label(line.spans[0]) and \
                    line.spans[1].rect.x0 - line.spans[0].rect.x1 >= 0.3 * line.size:
                line.tab = line.spans[1]

        # Description lists: labels of different widths ending (right-aligned) or starting
        # (left-aligned) at the same x, with the items' text starting at one common x.
        def splits(line: Line) -> dict[int, Span]:
            spans = line.spans
            if len(spans) < 2 or not all(s.horizontal for s in spans) or spans[0].text.strip() in BULLET_GLYPHS \
                    or ENUM_RE.match(spans[0].text.strip()) or is_mono(spans) or table_row(spans):
                return {}  # (code lines up in columns by itself, a table's row in its cells)
            width = line.rect.w
            # The label is set off by \labelsep (0.5 em), wider than a word space: prose lines whose
            # word edges line up by chance (a paragraph under a list) don't pair. A label is one
            # cell: words a column gap apart are a table's (`cell_starts`).
            first_gap = min(cell_starts(spans), default=len(spans))
            return {k: spans[k] for k in range(1, min(first_gap + 1, len(spans)))
                    if spans[k].rect.x0 - spans[k - 1].rect.x1 >= LABEL_SEP_EM * line.size
                    and spans[k - 1].rect.x1 - spans[0].rect.x0 <= 0.45 * width}

        def look(span: Span) -> tuple[str, str]:
            return span.color, span.font

        def set_apart(line: Line, k: int) -> bool:
            """The words before spans[k] are an item's label by more than where they stand: a code
            (RQ1, H2), or one colour and face that the text after them does not share. Beamer sets
            \\item[RQ1] and a description's labels in the structure colour (#3333b3 on black
            words, talks-4); equally wide ones start together, and the pairing skipped them, each
            wrapped item two boxes. Ragged prose whose word edges line up is one look throughout.
            A label of no letter or digit is no word: a glyph is a bullet's or a picture's (lualatex's
            unread MSAM ▶ came as U+FFFD, an align*'s ⇐⇒ is a hole). The gap is \\labelsep (0.50 em
            after \\item[RQ1]), not TeX's space after a colon or a stop (0.445 em): a run-in
            \\textbf{Step 1:} or \\alert{Note.} opening lines of prose is in a look its text lacks
            too, and its lines took a tab."""
            label = line.spans[:k]
            if not any(ch.isalnum() for s in label for ch in s.text):
                return False
            if line.spans[k].rect.x0 - label[-1].rect.x1 < ENUM_SEP_EM * line.size:
                return False
            if len(label) == 1 and CODE_LABEL_RE.match(label[0].text.strip()):
                return True
            return len({look(s) for s in label}) == 1 and look(label[0]) != look(line.spans[k])

        # (an item without a label may sit between two labelled ones)
        for k, i in [(step, i) for step in (1, 2) for i in range(len(out) - step)]:
            a, b = out[i], out[i + k]
            if a.tab is not None and b.tab is not None:
                continue
            if abs(a.size - b.size) > 0.5 or not 0 < b.baseline - a.baseline <= 2.5 * k * a.size:
                continue
            if k == 2 and out[i + 1].tab is not None:
                continue
            # Labels starting together: ordinary text already lines up the same way, so they pair
            # only as numbers (a nested enumerate's 2.1, 2.2), as codes, or set apart from their
            # text in a look of their own (`set_apart`).
            together = abs(a.spans[0].rect.x0 - b.spans[0].rect.x0) <= 0.6 and \
                not (NUMBERING_RE.match(a.spans[0].text.strip()) and NUMBERING_RE.match(b.spans[0].text.strip()))
            if together and not any(set_apart(a, ka) for ka in splits(a)):
                continue
            if together and k == 2 and abs(out[i + 1].rect.x0 - a.spans[0].rect.x0) <= 0.6:
                continue  # a's words wrap back under its label: a run-in heading, no hanging label
            if abs(a.rect.cx - b.rect.cx) <= 0.6:
                continue  # centred lines (a quote): word edges line up only by chance
            sa, sb = splits(a), splits(b)
            for ka, span_a in sa.items():
                kb = next((k for k, s in sb.items() if abs(s.rect.x0 - span_a.rect.x0) <= 0.6
                           and abs(b.spans[k - 1].rect.x1 - a.spans[ka - 1].rect.x1) <= 0.6
                           and (not together or set_apart(a, ka) and set_apart(b, k)
                                and look(a.spans[0]) == look(b.spans[0]))), None)
                if kb is not None and (a.tab is None or a.tab is span_a) and (b.tab is None or b.tab is sb[kb]):
                    a.tab, b.tab = span_a, sb[kb]
                    break
        # The other items of a list found that way: labels starting together (left-aligned, or
        # the widest of right-aligned ones) pair with no neighbour above, but a label ending where
        # an item's label ends, its text starting at that item's text, hangs the same way - and
        # so does a label too wide for the label column, its text \labelsep after it.
        tabbed = [(l, tab) for l in out if (tab := l.tab) is not None and any(s.rect.x1 <= tab.rect.x0 + 0.5 for s in l.spans)]
        for line in out:
            if line.tab is not None or not tabbed:
                continue
            for k, span in splits(line).items():
                end = line.spans[k - 1].rect.x1
                sep = span.rect.x0 - end
                for o, o_tab in tabbed:
                    if abs(o.size - line.size) > 0.5 or abs(o.baseline - line.baseline) > 6 * line.size:
                        continue
                    o_end = max(s.rect.x1 for s in o.spans if s.rect.x1 <= o_tab.rect.x0 + 0.5)
                    same = abs(span.rect.x0 - o_tab.rect.x0) <= 0.6 and abs(end - o_end) <= 0.6
                    wide = end > o_end + 0.6 and abs(line.spans[0].rect.x0 - o.spans[0].rect.x0) <= 0.6 and \
                        abs(sep - (o_tab.rect.x0 - o_end)) <= 0.1 * line.size
                    if same or wide:
                        line.tab = span
                        break
                if line.tab is not None:
                    break
        return out

    @staticmethod
    def join_braces(lines: list[Line]) -> list[Line]:
        """\\underbrace / \\overbrace in a line of prose: the brace (big-operator glyphs, a line
        of its own just below or above) and its small label join the line, so the formula
        becomes one hole with them."""
        def cmex(s: Span) -> bool:
            return extension_font(s.font)

        def words(l: Line) -> int:
            return sum(len(s.text.strip()) >= 2 and s.text.strip().isalpha() and s.info.family not in ("math", "icon")
                       for s in l.spans)
        taken: set[int] = set()
        for host in lines:
            if words(host) < 3 or not all(s.horizontal for s in host.spans):
                continue
            size = host.size
            for brace in lines:
                if id(brace) in taken or brace is host or not all(cmex(s) for s in brace.spans) or \
                        brace.rect.w < 0.8 * size or brace.rect.h > 1.2 * size or \
                        not (host.rect.x0 - 1 <= brace.rect.x0 and brace.rect.x1 <= host.rect.x1 + 1):
                    continue
                shift = brace.baseline - host.baseline
                if not (0 <= shift <= 0.8 * size or -1.2 * size <= shift < 0):
                    continue
                # (over or under a formula of the line, not a big operator below words)
                maths = [s for s in host.spans if s.info.family == "math" or (s.info.italic and len(s.text.strip()) <= 2)
                         or all(ch in MATH_OPERATORS or ch in "()[]" for ch in s.text.strip())]
                if sum(max(0.0, min(s.rect.x1, brace.rect.x1) - max(s.rect.x0, brace.rect.x0)) for s in maths) < 0.7 * brace.rect.w:
                    continue
                labels = [l for l in lines if id(l) not in taken and l is not host and l is not brace
                          and all(s.size <= 0.85 * size and s.horizontal for s in l.spans) and len(l.text) <= 20
                          and brace.rect.x0 - 0.5 * size <= l.rect.x0 and l.rect.x1 <= brace.rect.x1 + 0.5 * size
                          and l.rect.intersects(brace.rect.expand(0.5 * size))
                          and (l.baseline > brace.baseline if shift >= 0 else l.baseline < brace.baseline)]
                for l in [brace] + labels[:1]:
                    host.spans = sorted(host.spans + l.spans, key=lambda s: s.rect.x0)
                    taken.add(id(l))
        return [l for l in lines if id(l) not in taken]
