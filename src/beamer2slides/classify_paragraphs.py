"""PageClassifier's paragraphs and text boxes: continuation, alignment and justification, and the
runs a paragraph is written as.
"""

import functools
import math
import re
from dataclasses import dataclass, replace

from .classify_model import (
    ACCENTS, HOLE_PAD, Line, LineBullet, Paragraph, Rect, Span, column_x0, big_glyph, common_link, ir_bullet, new_paragraph, reads_rtl,
    union_all,
)
from .classify_text import (
    COMPOSED, FRACTION_SLASH, LABEL_SEP_EM, NBSP, THICK_SPACE_EM, TITLE_BAND, WIDE_ROOM_EM, NEGATION, cjk, code_indent, code_pitch, explicit_hyphen,
    family_of, first_word_width, footnote_mark, line_end, formula_groups, french_spaces, gap_between, glued, is_code, is_mono, last_word_width,
    line_starts, line_word_width, look, math_family, math_pieces, math_text, negate, on_columns, prime_size,
    prose_spaces, raised_mark, reading_order, script_in_script, script_of, script_size, stretched, thick_spaces,
    line_break_width, tex_size, thin_span, unscripted_mark,
    WORD_GAP_MIN_EM, wide_columns, wide_gap, widened, widens_after, with_accent, with_text, word_gap,
)
from .classify_lines import LinesMixin, ends_in_leader, leader_line, leader_pitch, overprint_word, prints_over
from .cjk_glue import CJK_GLUE, boundary, in_glue, line_glue
from .emit_metrics import FontMapper
from .extract import FURNITURE_BAND
from .emit_model import SetRun
from .emit_widths import SCRIPT_SIZE, slides_width_of
from .fonts import google_font, serif_math_letters
from .ir import Align, BeforeWord, Run, TextElement
from .ir import Paragraph as ParagraphJson
from .ir_types import Color
from .mono_edges import edge_fill, edge_width
from .script_space import script_fill


EM_SPACE = chr(0x2003)
QUAD_EM = 0.9  # a word gap this wide or wider is a \quad's, written as em spaces (`runs_reaching`)
TRAILING_PUNCT = re.compile(r"(?<=\w)[,.;:!?)\]]+\s*$")
# An item whose baseline is this many of its sizes or fewer from another item's is next to it in
# one list (`single_line_align`): an item's pitch, itemsep and a level's change.
LIST_NEIGHBOUR_EM = 2.5
FLUSH_RIGHT = 0.5  # pt: lone lines ending this near a line beside them end with it (`single_line_align`)
# A caption centred under a picture (`centred_under_figure`): its middle within this many pt of
# the picture's (\centering puts it 0.01 pt off), standing at most this many em of its size under
# the picture or the caption line above it (a name 0.46 em under its photo, a \small role 0.34 em
# under the name).
CAPTION_CENTRED = 1.0
CAPTION_STEP_EM = 1.5
CAPTION_PICTURE_EM = 2.0  # a picture is this many em of its caption's size tall or more, or an icon alone (`lone_icon`)
# A listing's lines follow at its own pitch (`at_listing_pitch`), as far as this many em of its
# glyphs apart: a scaled mono face on the text's baselines (beramono scaled=0.8, 1.55 em;
# fontspec Scale, 1.68 em). Its steps agree to this many pt (TeX's \baselineskip, rounded).
LISTING_PITCH_EM = 1.8
LISTING_PITCH_SLACK = 0.1
# How far right of a listing's left edge its line may start, indented (`joins_box`): 15 columns
# of CMTT's 0.525 em; a code line in the column beside it started 13.3 em right (r_ttwrap).
LISTING_INDENT_EM = 8.0
# A title in a bar is a size step above the body (`in_title_bar`): LaTeX's smallest step,
# the 11pt class's \normalsize 10.95 to \large 12 pt, is 1.096x.
TITLE_STEP = 1.05
# A title page's title line set under the title the metadata spells is the title's still within
# this many em of the title's size under it (`title_tail`): its own pitch 1.25 em, after a
# \\[2ex] 1.72 em; beamer's author stands 2.46 em under a title alone.
TITLE_TAIL_EM = 2.0
# A frame title's bar runs across the page, from one side to within this share of the page's
# width of the other (`across_top`): a TikZ bar drawn from the text margin, 1 cm of a 12.8 cm page.
TITLE_BAR_SLACK = 0.1
# Beamer sets an item's label right-aligned in its \labelwidth: "10." spans 31.98..44.70 where
# "9." spans 36.96..44.70 (a 12-item enumerate). Number labels ending this near each other
# stand at one place (`numbers_flush`).
NUMBER_FLUSH = 0.6  # pt
ADDRESS_MARKS = "/:.@?=&#"  # what an address has and a word does not (`link_continues`)
# TeX's \baselineskip at the class's \normalsize, in its size: 12 pt at 10pt (1.20), 13.6 at
# 11pt (1.24), 14.5 at 12pt (1.21) - the pitch of smaller lines whose size group closed before
# their paragraph ended (`continues`). A \small bibliography's entries, \itemsep apart, stand
# 15.05 pt apart at 11pt (1.38): entries, not one wrapped paragraph (talks ml p14).
OUTER_PITCH = (1.15, 1.3)
# The widest \parindent a first line ending at the measure is set in by (`ends_measure`): LaTeX's
# own 1.5 em (15 pt at 10 pt, quotation's 1.5 em), \setlength{\parindent}{2em} at 2.00 em (layout
# hunt, quotation.tex). A line \hfill pushed to the margin starts wherever its words leave it:
# 2.83 em in ('Draft prepared for ... of March', codereview2 t2/right.tex).
PARINDENT_EM = 2.2
# The words algpseudocode, algorithmic and algorithm2e set in bold to open a statement
# (`pseudocode_statement`), lower-cased.
PSEUDOCODE_KEYWORDS = frozenset((
    "while", "do", "end", "for", "foreach", "forall", "if", "then", "else", "elseif", "return", "repeat", "until",
    "procedure", "function", "loop", "require", "ensure", "input", "output", "data", "result", "break",
    "continue", "switch", "case", "begin"))
# The most words (of two letters or more: "while i > 0 and A[i] > key do" has four) a statement of
# a block of pseudocode holds (`pseudocode_statement`); a line of prose, a column's too, has more.
STATEMENT_WORDS = 7
# How far right of a paragraph's one line the next may start and continue it as a hanging indent
# (`continues`): natbib's \bibhang is 1 em, \hangindent's usual 1-2 em.
HANG_EM = (0.5, 3.0)
# The least share of the text width (the page's, between its margins) a line ending together with
# the next must span to be a measure of its own with nothing beside it (`scrap_measure`), unless
# its spaces were stretched to get there. A TOC's section 'Field trial' (43.6 pt) ends 1.1 pt from its
# first subsection 'Setup' on a 306 pt text width: the two ran together as a 43.6 pt column's.
MEASURE_SHARE = 0.4
# A line's word spaces this wide or wider (em) were stretched, whatever the next line's: no text
# face's own is (CM's 0.333, a typewriter's 0.525; `loose`).
LOOSE_SPACE_EM = 0.6
BOX_PAD = " "   # a padded \colorbox's \fboxsep, highlighted (a no-break space: the box never breaks)


def code_edge(a: Span, b: Span) -> bool:
    """`a` then `b` on a line is an edge of inline code: one monospaced, the other prose Slides
    sets in Lato (a sans run in no Google font of the PDF's own, as `classify_text.widened`), and
    neither underlined, struck or highlighted (a \\colorbox's padding is its own: BOX_PAD)."""
    mono = sum(s.info.family == "mono" for s in (a, b))
    lato = sum(s.info.family == "sans" and google_font(s.font) is None for s in (a, b))
    return mono == 1 and lato == 1 and all(s.highlight is None and not s.underline and not s.strike for s in (a, b))


def code_edges_width(spans: list[Span], size: float) -> float:
    """What writing every inline code edge between these neighbours (a line's spans in reading
    order) as wide as the PDF's adds to the line in Slides, em of `size` (`edge_fill`): a line takes
    all its edges or none, so that the code words on it stand alike."""
    gaps = [gap_between(a, b) / size for a, b in zip(spans, spans[1:]) if code_edge(a, b)]
    return sum(edge_width(edge_fill(g)) for g in gaps if WORD_GAP_MIN_EM < g < QUAD_EM)


def numbers_flush(a: LineBullet | None, b: LineBullet | None) -> bool:
    """Are `a` and `b` number bullets whose labels end together (NUMBER_FLUSH)? A list's numbers
    are right-aligned: a number of more digits starts further left, and its item is the list's
    all the same. By its left edge "10." was 5 pt left of the list's box, a box of its own that
    Slides numbered from 1 again, and every number on the slide became literal text
    (`classify.literal_list_numbers`); by it, 10-12 were the list's outer level and 1-9 nested."""
    return a is not None and b is not None and a["kind"] == "number" and b["kind"] == "number" \
        and abs(a["bbox"][2] - b["bbox"][2]) <= NUMBER_FLUSH


def labels_flush(a: Paragraph, b: Paragraph) -> bool:
    """Are `a` and `b` items whose labels of one kind end together (NUMBER_FLUSH) and whose words
    start together? \\item[...] sets its label right-aligned as an enumerate's numbers are: in
    `\\item[\\faUser]`, `\\item[\\faUsers]`, `\\item[\\faMapMarker*]` the icons end at 44.71 and
    start at 35.17, 31.07 and 36.53, their words all at 50.17. By its left edge the wider icon's
    item was 2.6 pt left of the list's box, and the list came apart into two boxes there.

    Labels of any kind (a \\ding{43} icon under a ▶ glyph in one itemize, 1.8 pt further left),
    but not one numbered and one not: an itemize's 4.85 pt squares then an enumerate's numbered
    squares under them, starting 3.1 pt further left (a ball theme's 6 pt balls and its 10 pt
    numbered balls, 4 pt), are two lists, and in one box the level code put the itemize's items
    a level in (numbers of more digits are `numbers_flush`'s)."""
    def numbered(bullet: LineBullet) -> bool:
        return any(ch.isalnum() for ch in bullet["text"])
    return a.bullet is not None and b.bullet is not None and numbered(a.bullet) == numbered(b.bullet) \
        and abs(a.bullet["bbox"][2] - b.bullet["bbox"][2]) <= NUMBER_FLUSH and abs(a.x0 - b.x0) <= NUMBER_FLUSH


def link_continues(prev: Span, span: Span, tail: str, text: str) -> bool:
    """Does `span`, first on its line, carry on the address `prev` ended the line before on - both
    one link's, and the last word of `tail` (the runs so far) joined to the first of `text` an
    address's piece of its target (ADDRESS_MARKS)? hyperref's \\url breaks after a '/' with no
    hyphen, and a space there wrote 'https://github.com/example-organisation/ some-repository/...'
    (its link still whole). An \\href's words keep their spaces, even ones its address spells
    ('read' 'paper' of .../readpaper), as a wrapped \\texttt sentence does."""
    words, heads = tail.split(), text.split()
    link = span.link
    if link is None or prev.link != link or tail != tail.rstrip() or text != text.lstrip() or not words or not heads:
        return False
    joined = words[-1] + heads[0]
    return joined in link and any(c in ADDRESS_MARKS for c in joined)


@dataclass(frozen=True, kw_only=True)
class ScriptStart:
    """Where the script a paragraph's runs end on began (`runs_reaching`): the line it is on, the
    character of the runs' joined text it starts at and the PDF x of its first glyph."""
    line: int
    at: int
    x0: float


def over_wide_label(line: Line, item: Line) -> bool:
    """Is `line` an item of `item`'s description list whose label is too wide for its label
    column? Beamer sets such a label from the column's left edge at its natural width, its text
    \\labelsep after it, with nothing at the tab: the line has no tab. Its label starts at or left
    of `item`'s, ends past where `item`'s ends, is set like `item`'s label and its text like
    `item`'s text - set unlike the label, so where the line's look changes is where TeX's label
    ended - and the two stand `item`'s \\labelsep apart (within 0.1 em: a word space is 0.33 em).
    'Very long label here' among 'API' and 'CLI' (labels ending at 85.03, their text at 90.48,
    5.45 pt on) starts at 28.35, ends at 118.31 and its text follows 5.46 pt on; it was a box of
    its own between theirs, the list in three (lists hunt, l3_struct p7)."""
    tab = item.tab
    if line.tab is not None or tab is None or line.bullet is not None or abs(line.size - item.size) > 0.5:
        return False
    words = [s for s in item.spans if s.text.strip()]
    label = [s for s in words if s.rect.x1 <= tab.rect.x0 + 0.5]
    text = [s for s in words if s.rect.x0 >= tab.rect.x0 - 0.5]
    label_looks = {(s.font, s.color) for s in label}
    text_looks = {(s.font, s.color) for s in text}
    if not label or not text or label_looks & text_looks:
        return False
    spans = [s for s in line.spans if s.text.strip()]
    k = next((i for i, s in enumerate(spans) if (s.font, s.color) not in label_looks), 0)
    if k == 0 or (spans[k].font, spans[k].color) not in text_looks:
        return False
    end = max(s.rect.x1 for s in label)
    sep = spans[k].rect.x0 - spans[k - 1].rect.x1
    return spans[0].rect.x0 <= min(s.rect.x0 for s in label) + 0.6 and spans[k - 1].rect.x1 > end + 0.6 \
        and abs(sep - (tab.rect.x0 - end)) <= 0.1 * line.size


@functools.cache
def slides_fonts() -> FontMapper:
    return FontMapper()


def opens_on_mark(line: Line) -> bool:
    """Does `line` open on a footnote's raised mark (`footnote_mark`)?"""
    words = line.content
    return len(words) > 1 and footnote_mark(words[0], words[1])


def opens_on_keyword(line: Line) -> bool:
    """Does `line` open on a bold pseudocode keyword ("while", "end", "Require:")?"""
    first = next((s for s in line.content if s.text.strip()), None)
    return first is not None and first.info.bold and \
        first.text.split()[0].lower().rstrip(":") in PSEUDOCODE_KEYWORDS


def set_run(r: Run, text: str) -> SetRun:
    """A run of words as emit sets it, with `text`, for its measure."""
    return SetRun(text=text, font=r["font"], family=r["family"], size=r["size"], bold=r["bold"], italic=r["italic"],
                  smallcaps=r["smallcaps"], script=r["script"], color=Color(r["color"]), underline=False, strike=False,
                  highlight=None, link=None, hole=None, hole_size=None, cell=False, in_sentence=True,
                  pitch=r.get("pitch"))


def script_tail(runs: list[Run], start: ScriptStart, distance: float) -> str:
    """The SCRIPT_SPACEs closing the script the runs end on (from `start`), which the PDF sets
    `distance` pt from its first glyph to the glyph after it (`script_space`); none where Slides'
    advance of it is not known."""
    group: list[SetRun] = []
    at = 0
    for r in runs:
        lo = max(0, start.at - at)
        if lo < len(r["text"]):
            group.append(set_run(r, r["text"][lo:].lstrip() if not group else r["text"][lo:]))
        at += len(r["text"])
    if not group or any(r.script is None for r in group):
        return ""
    fonts = slides_fonts()
    width = slides_width_of(group, 1.0, fonts)
    if width is None:
        return ""
    return script_fill(distance - width, fonts.size_of(group[-1], 1.0)[1] * SCRIPT_SIZE)


class ParagraphsMixin(LinesMixin):
    """Methods of classify.PageClassifier; the state they share is `classify_state.PageState`."""

    def side_content(self, a: Line, b: Line) -> list[Rect]:
        """The text and graphics right of these two lines (a column, a picture next to text).
        Content on the left (icons, the left column) does not narrow the text's column."""
        y0, y1 = min(a.rect.y0, b.rect.y0), max(a.rect.y1, b.rect.y1)
        x1 = max(a.rect.x1, b.rect.x1)
        others = [l.rect for l in self.all_lines if l is not a and l is not b] + list(self.regions)
        # (and a line on one of their baselines right of it: the next column, whatever the gap
        # build_lines found a gutter in - three abutting 0.333\textwidth columns' 'larger pages
        # make the' ends 2.42 pt before the next column's 'hides', variations-4)
        beside = [l.rect for l in self.all_lines if l is not a and l is not b and l.content
                  and any(abs(l.baseline - m.baseline) <= 0.1 * m.size and l.rect.x0 > m.rect.x1 for m in (a, b))]
        return [r for r in others if r.y0 < y1 and y0 < r.y1 and r.x0 > x1 + 5] + \
            [r for r in beside if r.x0 > x1 and not r.x0 > x1 + 5]

    def has_side_content(self, a: Line, b: Line) -> bool:
        """Is there text or graphics right of these two lines (`side_content`)?"""
        return bool(self.side_content(a, b))

    def column_mates(self, par: Paragraph, line: Line, side: list[Rect]) -> list[float]:
        """The right ends of the other lines of the column `par` and `line` are in, beside the
        content `side` that stands right of them (`side_content`): lines of their size (within a
        point: a Japanese face is set 0.96 the size of the Latin one beside it) starting
        at the column's left edge or up to 3 em further left (a heading, the item a sub-item
        hangs from), within 8 em of `line`, beside that content (across its height, an em
        either way) and ending left of it. Every one of them is TeX's measure or short of it,
        so the widest says the column reaches at least that far.

        The lines stacked above at the paragraph's own edge (`stacked_above`) said too little
        where there were none: an item's two lines set in under a heading beside a picture
        (`\\\\` after 'Network', real_slide-20250221 s7) measured the column by their own longer
        line, so 'for' seemed not to fit after it and the lines were joined - Slides then pulled
        'for' up. The page's other lines in that column run 60 pt further."""
        right = min(r.x0 for r in side)
        top, bottom = min(r.y0 for r in side) - par.size, max(r.y1 for r in side) + par.size
        mine = {id(l) for l in par.lines} | {id(line)}
        return [l.x1 for l in self.all_lines
                if id(l) not in mine and l.reason is None and l.content and abs(l.size - par.size) <= 1.0
                and par.x0 - 3 * par.size <= l.x0 <= par.x0 + 0.5 and l.x1 < right
                and l.rect.y0 < bottom and top < l.rect.y1 and abs(l.baseline - line.baseline) <= 8 * par.size
                and self.panel_of(l.rect) == self.panel_of(par.rect)]

    def free_width(self, par: Paragraph) -> float:
        """How wide a line of this centred (or right-aligned) paragraph could have been: the room
        between the text margins (or the panel it is on) and whatever stands beside it - taken
        evenly about its centre for centred text, up to its right edge for right-aligned text."""
        r = par.rect
        lb, rb = self.room_of(par)
        if par.align == "center":
            return max(0.0, 2 * min(r.cx - lb, rb - r.cx))
        return max(0.0, r.x1 - lb)

    def edge_reach(self, par: Paragraph) -> float:
        """How far right a line of `par` may run once the gaps at the edges of its inline code are
        written wider (`mono_edges`): its widest line or the room it stands in (`room_of`), the
        right end of a centred line as it grows both ways; none for right-aligned or right-to-left
        text, which grows to its left."""
        if par.align == "right" or par.direction:
            return -math.inf
        widest = max(l.x1 for l in par.lines)
        lb, rb = self.room_of(par)
        if par.align == "center":
            return max(widest, par.rect.cx + min(par.rect.cx - lb, rb - par.rect.cx))
        return max(widest, rb)

    def room_of(self, par: Paragraph) -> tuple[float, float]:
        """The left and right ends of the room `par` stands in: the text margins (or the page's
        edges), the panel it is on, and whatever stands beside it."""
        r = par.rect
        # (the text margin bounds the paragraph only where the paragraph stays within it and other
        # text keeps to it, or the paragraph runs from it to where it mirrors - a full measure: a
        # margin only its own lines set, or one they cross, says nothing of its room. Two centred
        # contact columns, the left one setting the page's leftmost edge, had a room as wide as
        # their widest lines and their \\ breaks were read as wrapped, the left joined by spaces,
        # real_dstalk-datascience-ta s17)
        def at_margin(l: Line) -> bool:
            return abs(l.rect.x0 - self.text_margin) <= 0.5
        mine_ids = {id(l) for l in par.lines}
        own = any(at_margin(l) for l in par.lines) and \
            not any(id(l) not in mine_ids and l.reason is None and at_margin(l) for l in self.all_lines)
        held = not own or r.x1 >= self.W - self.text_margin - par.size
        within = self.text_margin - 0.5 <= r.x0 and r.x1 <= self.W - self.text_margin + 0.5
        lb, rb = (self.text_margin, self.W - self.text_margin) if held and within else (0.0, self.W)
        panel = self.panel_of(r)
        if panel is not None:
            box = self.panels[panel].bbox
            lb, rb = max(lb, box.x0), min(rb, box.x1)
        mine = {id(l) for l in par.lines}
        beside = [l.rect for l in self.all_lines if id(l) not in mine and l.reason != "theme"] + list(self.regions)
        for o in beside:
            if o.y0 < r.y1 and r.y0 < o.y1:
                if o.x1 <= r.x0 + 0.5:
                    lb = max(lb, o.x1)
                elif o.x0 >= r.x1 - 0.5:
                    rb = min(rb, o.x0)
        return lb, rb

    def inner_right(self, panel: int, size: float) -> float:
        """The right end of the text on `panel` (a tcolorbox, a beamer block): its box's right
        edge less its left pad, mirrored - both pad their sides alike (tcolorbox's 4 mm + 1 mm,
        14.2 pt). The left pad is the leftmost text's (an item's bullet included) on the box, at
        most 1.5 em (as `find_hfill_pieces` takes it): a list's bullets stand 7.9 pt in from a
        box's text edge, so a box of items measures its pad up to that much too wide."""
        box = self.panels[panel].bbox
        starts = [l.rect.x0 for l in self.all_lines if l.reason is None and l.content and self.panel_of(l.rect) == panel]
        return box.x1 - min(max(0.0, min(starts, default=box.x0) - box.x0), 1.5 * size)

    def ends_measure(self, first: Line, line: Line) -> bool:
        """Does `first`, set in from `line` under it, end at the measure that `line`'s left edge
        says the text is set to, too near it for `line`'s first word: the inner edge of the panel
        they are on (`inner_right`), where a quotation's left edge mirrors (set in on both sides
        alike), or where the text margin mirrors - with nothing beside them, and `first` not
        centred in that measure? A two-line paragraph with a \\parindent first line ends ragged
        on its second, so the two lines never end together: a quotation's 'A longer quotation
        ... first-line' ends at 312.45, its measure 312.67; a ragged \\parindent 2 em paragraph's
        first line at 333.49 of 334.48 (layout hunt, quotation.tex) - each was cut in two. But
        `first` is set in by a \\parindent, `PARINDENT_EM` at most: a line \\hfill pushed to the
        margin ends at the measure too, and the line under it joined it (codereview2 t2/right.tex)."""
        if self.has_side_content(first, line) or first.x0 - line.x0 > PARINDENT_EM * line.size:
            return False
        panel = self.panel_of(line.rect)
        if panel is not None:
            end = min(self.W - self.text_margin, self.inner_right(panel, line.size))
        elif line.x0 > self.text_margin + line.size:
            end = self.W - line.x0
        elif abs(line.x0 - self.text_margin) <= 1.5:
            end = self.W - self.text_margin
        else:
            return False
        # (`line` ends ragged, short of the measure: a line centred on the page ends where its own
        # left edge mirrors - a matrix's middle row, centred under its first, set in 2.7 em less,
        # took its own end for the measure and the first row for its \parindent line, math__m1)
        reach = first.x1 + 0.3 * line.size + line_break_width(line, [first])
        centred = abs((first.x0 - line.x0) - (end - first.x1)) <= 1.5
        return first.x1 <= end + 1.5 and reach >= end - 0.5 and not centred and line.x1 < end - 1.5

    @staticmethod
    def links_apart(a: Line, b: Line) -> bool:
        """Two lines each linked as a whole to a different page: two entries of a table of
        contents (a section and its subsection, two subsections), not one wrapped title."""
        def target(l: Line) -> set[str | None]:
            return {s.link for s in l.content if s.text.strip()}
        ta, tb = target(a), target(b)
        return len(ta) == 1 and len(tb) == 1 and ta != tb and \
            all(t is not None and t.startswith("#page=") for t in ta | tb)

    def centred_under_figure(self, line: Line) -> bool:
        """Is `line`, no item, a caption centred under the figure region straight above it (a
        name under a photo, \\centering in a column's minipage)? The region is the nearest one
        above it across its width, with only lines centred on it as well between them (the
        name over its role), each within CAPTION_STEP_EM of its size under the one above; the
        region is a picture, CAPTION_PICTURE_EM of the line's size tall or more (no footnote
        rule, list ball or navigation symbol: a footnote 1 pt off the middle of the rule over
        it, 'Then:' 0.8 pt off an enumerate ball's, a frame counter under beamer's navigation
        symbols were all centred), or an icon glyph alone (`lone_icon`: a card's \\faDatabase over
        its heading and \\small line, \\centering in three minipages, talk2 p5, came out left,
        centred and right as the names did); the line's middle is the region's within
        CAPTION_CENTRED, and its width is not the region's (a line as wide as its picture is
        centred on it whatever its alignment). Three photos in \\hfill-separated minipages, each with a name and a \\small role centred under it
        (figures hunt, captions.tex): 'Ana Ruiz' 74.24 under a picture centred at 74.25, and
        the other two 0.01 off theirs; only the middle one is centred on the page, so the names
        came out left, centred and right, and the third was the left column's \\hfill piece."""
        if line.bullet is not None:
            return False
        r = line.rect
        above = [g for g in self.regions if g.y1 <= r.y0 + 0.5 and g.x0 < r.x1 and r.x0 < g.x1]
        if not above:
            return False
        region = max(above, key=lambda g: g.y1)
        if region.h < CAPTION_PICTURE_EM * line.size and not self.lone_icon(region, self.regions) \
                or abs(r.cx - region.cx) > CAPTION_CENTRED \
                or abs(r.w - region.w) <= 2 * CAPTION_CENTRED:
            return False
        between = sorted((l.rect for l in self.all_lines if l is not line and l.content
                          and l.rect.y0 >= region.y1 - 0.5 and l.rect.y1 <= r.y0 + 0.5
                          and l.rect.x0 < region.x1 and region.x0 < l.rect.x1), key=lambda b: b.y0)
        if any(abs(b.cx - region.cx) > CAPTION_CENTRED for b in between):
            return False
        bottoms = [region.y1] + [b.y1 for b in between]
        tops = [b.y0 for b in between] + [r.y0]
        return all(top - bottom <= CAPTION_STEP_EM * line.size for bottom, top in zip(bottoms, tops))

    def find_hfill_pieces(self, lines: list[Line]) -> None:
        """`hfill_pieces`: id of a line -> the piece an \\hfill pushed to the right end of its row
        (an example's source, an item's reference, an attribution), and `hfill_hosts` the other
        way round. A piece is another line on the same baseline, more than an em further right,
        short, and ending at the right edge of the text area (the page's text margin, or the
        panel it is in). TeX ended the row there: nothing on the next line continues the words
        before the gap - where the piece itself wrapped, its tail opens the next line."""
        self.hfill_pieces = {}
        self.hfill_hosts = set()
        native = [l for l in lines if l.reason is None and all(s.horizontal for s in l.spans)]

        def column_start(b: Line) -> bool:
            # (a line starting where lines of its size above or below it start that end short
            # of where it ends is a column's, no piece: the right one of three centred columns
            # ends its full lines at the margin, 'watch the error budget' at 343.22 of 343.30,
            # and was taken for the piece of both columns' lines beside it - every column's
            # paragraph cut there, engtalk r_3col. A piece starts where its words' width puts it.)
            return any(l is not b and abs(l.x0 - b.x0) <= 1 and abs(l.size - b.size) <= 1 and l.x1 < b.x1 - 2
                       and 0 < abs(l.baseline - b.baseline) <= 8 * b.size for l in native)
        for a in native:
            right = self.W - self.text_margin
            panel = self.panel_of(a.rect)
            if panel is not None:
                box = self.panels[panel].bbox
                right = min(right, box.x1 - min(max(0.0, a.x0 - box.x0), 1.5 * a.size))
            # (or, in a quotation set in on both sides, where its left indent mirrors)
            # (a piece is short: two columns' lines side by side are no host and piece)
            rights = [(right, 0.4 * (right - self.text_margin))] + \
                ([(self.W - a.x0, 0.6 * (self.W - 2 * a.x0))] if panel is None and a.x0 > self.text_margin + a.size else [])
            pieces = [b for b in native if b is not a and not b.bullet and abs(b.baseline - a.baseline) <= 0.25 * a.size
                      and abs(b.size - a.size) <= 1 and b.x0 >= a.x1 + a.size
                      and any(abs(b.x1 - r) <= 2 and b.rect.w <= most for r, most in rights)
                      and self.panel_of(b.rect) == panel and not column_start(b)
                      # (a caption centred under its picture is its column's: three photos' names
                      # in \hfill-separated minipages mirror each other about the page's middle,
                      # and the third, 'Chen Wei' ending at 310.61, was taken for the piece of the
                      # first, 'Ana Ruiz' from 53.36 - where a quotation's measure would end)
                      and not self.centred_under_figure(b)]
            if pieces and id(a) not in self.hfill_hosts:
                piece = min(pieces, key=lambda b: b.x0)
                self.hfill_pieces[id(a)] = piece
                self.hfill_hosts.add(id(piece))

    def stacked_above(self, par: Paragraph, line: Line) -> list[Line]:
        """The lines stacked above `line` at the paragraph's left edge, one after another (a
        list's items, the paragraphs of one column). A line whose words after a tab-wide gap
        start at that edge counts too: a verse's number cell, an example's number before it."""
        def at_edge(l: Line) -> bool:
            if abs(l.x0 - par.x0) <= 1.5:
                return True
            words = l.content
            return any(abs(s.rect.x0 - par.x0) <= 1.5 and k and s.rect.x0 - words[k - 1].rect.x1 >= 0.8 * par.size
                       for k, s in enumerate(words))
        above = sorted((l for l in self.all_lines if l.baseline < line.baseline and at_edge(l)
                        and abs(l.size - par.size) <= 0.5 and l.reason is None),  # (not a figure's label)
                       key=lambda l: -l.baseline)
        stack: list[Line] = []
        at = line.baseline
        for l in above:
            if at - l.baseline > 3 * par.size:
                break
            stack.append(l)
            at = l.baseline
        return stack

    def wraps_on(self, par: Paragraph, line: Line, pitch: float, right: bool, hanging: bool) -> bool:
        """Whether `line`, starting at `par`'s left edge (`continues`' "left"), is its next line
        as TeX wrapped it: the next word would not have fitted on the line above. `right`: the two
        end together; `hanging`: `line` starts set in, under a hanging indent."""
        last = par.last
        # TeX would have pulled the next word up if it fitted: then this is a new paragraph.
        col_right = max([l.x1 for l in par.lines] + [line.x1])
        edges = [l.x1 for l in par.lines]
        # Lines already justified to one edge say where the column ends (a \parbox or
        # minipage narrower than the frame, with nothing beside it).
        justified = len(edges) >= 2 and max(edges) - min(edges) <= 1.5
        side: list[Rect] = [] if justified else self.side_content(last, line)
        if hanging and side:
            return False
        # How far the column's other lines run: the paragraph's lines before `last`, and
        # beside other content the lines stacked above and the column's (below).
        known = [l.x1 for l in par.lines[:-1]]
        if justified:
            pass
        elif not side:
            # Full-width text: beamer's margins are symmetric, so the text block ends
            # where the left margin mirrors. Short paragraphs never reach col_right.
            # Unless the lines stacked above at this left edge sat beside a picture or
            # another column: then this is the column's text below it, as narrow.
            # A quotation is set in on both sides alike: a line of it ending where its left
            # indent mirrors says that is the measure.
            # On a panel (a tcolorbox, a block) the text ends where the panel's left pad
            # mirrors (`inner_right`): wrapped items in a card 0.65 \textwidth wide, nothing
            # beside it, were measured where the page margin mirrors, 27 pt further right, and every
            # item's second line became a paragraph of its own (engtalk r_card).
            column = self.column_edge(par, line)
            quote = par.x0 > self.text_margin + par.size and abs(col_right - (self.W - par.x0)) <= 1.5
            panel = self.panel_of(par.rect)
            if not quote and not self.ends_under_figure(par) \
                    and (column is None or column < col_right - 4 * par.size):  # (a column's lines end a word or so apart)
                col_right = max(col_right, self.W - self.text_margin if panel is None
                                else min(self.W - self.text_margin, self.inner_right(panel, par.size)))
        else:
            # Something stands to the right (a column, a picture, the navigation): the column
            # is at least as wide as the lines stacked above at this edge - a footnote's first
            # line over the next ones, a verse's first line over the next - and as wide as
            # the column's other lines beside that content (`column_mates`).
            stack = [l.x1 for l in self.stacked_above(par, line)] + self.column_mates(par, line, side)
            known += stack
            col_right = max([col_right] + stack)
        # (a span's first word, or a formula the line opens on, whole to its next word space
        # (`line_break_width`); where its spaces are thin, the whole span: "48 000 EUR")
        head = line.content[0]
        first_word = line_break_width(line, par.lines)
        # Chinese and Japanese join with no space between their characters: one more fitted
        # where the line above ends ('…再び' / '外線の番号も…' broken by \\, slide-20250221 s24).
        space = 0.0 if cjk(last.text[-1:]) and cjk(head.text.strip()[:1]) else 0.3 * par.size
        reach = last.x1 + space + first_word
        if hanging and not self.hang_holds(par, line, pitch, reach, col_right):
            return False
        if not hanging and self.indented_pair(par, line, pitch, col_right):
            return False
        # Two lines ending together (`right`) may be a justified paragraph's, ended at a
        # measure narrower than the page's - unless other lines of the column run further than
        # the next word needs: then they are two short lines ending together by chance, each
        # broken by hand ('d = 0.1 (b),' / 'd = 0.5 (c),' beside a figure, presentation-biore s63).
        # Nor does a line of one word end at a measure: TeX stretches no space in it, so its end
        # meeting the next line's is two words of one width ('5.' over '6.', an enumerate's
        # empty items; three stacked '▶' of empty sub-items, real_c-error-handling s3, s27).
        # (Chinese and Japanese lines have no spaces to stretch, and fill their measure.)
        # Nor is it a measure where a line of their run, one pitch above at this left edge,
        # ends past it short of where the next word would: TeX set no line of the column
        # beyond its measure (a verse's 'the noise ... right,' and 'yet still ... night.'
        # end at 218.14 and 218.01, its first line at 222.04, "yet" would reach 235.4; the
        # two ran together, r_verse). A line running past the word is another column's
        # (rows read across an undetected gutter, ending at 334 over a column's justified
        # lines at 150.7, codereview t2/j2), or the `known` question below; and a wrapped
        # paragraph's last line ends where its words ran out, short of a measure of its own
        # (a justified column under a wider one's last line, codereview t1/just).
        # Nor, with no line of the paragraph's before them, is it a measure where nothing stands
        # beside them and `last` is a scrap of the text width (`scrap_measure`).
        measure = right and (len(last.text.split()) > 1 or cjk(last.text.strip()[:1])) and \
            not any(last.x1 + 1.5 < l.x1 < reach and not self.wraps(l) for l in self.run_above(par, line, pitch)) and \
            (justified or bool(known) or not self.scrap_measure(last, line, side))
        if reach < col_right - 0.5 and (not measure or reach < max(known, default=-math.inf) - 0.5):
            return False
        if not right and not par.bullet and par.first.tab is None and col_right - last.x1 > 1.5 and \
                self.hand_broken(par, pitch, col_right):
            return False
        return True

    def scrap_measure(self, last: Line, line: Line, side: list[Rect]) -> bool:
        """Whether `last` and `line` under it, ending together, would make the wider one's width a
        measure no column has: nothing stands beside them (`side`, their `side_content`), neither
        spans `MEASURE_SHARE` of the text width, `last` ends on no hyphen TeX broke a word at (it
        wraps only at the measure: a 4.3 cm \\parbox's 'Justified paragraphs hy-' over 'phenate:
        extraordinarily in-', 14_misc), and TeX stretched no space of theirs to end them there
        (`stretched`, nor the spaces of either `loose`). A TOC's section 'Field
        trial' (28.35-71.94) over its first subsection 'Setup' (44.71-70.80) on a 306 pt text
        width: taken for a 43.6 pt column's two lines, the two ran together as one paragraph,
        hanging in the default theme and flush right in Dresden's (hunt templates r6_toc,
        n_Dresden p2). So did an item's 'A ring of imidazolidin-' over '5-one in the side chain',
        broken by hand and ending 1.4 pt apart (28_line_breaks s5)."""
        right = max(last.x1, line.x1) + 5
        if side or max(last.x1 - last.x0, line.x1 - line.x0) >= MEASURE_SHARE * (self.W - 2 * self.text_margin) \
                or line_end(last.text, line.text.lstrip()) == "hyphenation":
            return False
        # (nor anything right of them at another height: the next column of a [c] columns, its
        # words lower than these two - codereview10 fr1's ragged 'aaaa ... dddd' over 'eeee ...
        # hhhh', 0.9 pt apart, beside a column starting 26 pt under them; a picture in the text
        # area, not the theme's sidebar at the page edge nor the navigation symbols, `band_ornament`)
        if any(l.reason is None and l.content and l.rect.x0 > right for l in self.all_lines) or any(
                r.x0 > right and r.x1 <= self.W - self.text_margin + 1 and not self.band_ornament(r) for r in self.regions):
            return False
        return not stretched([last, line]) and not any(map(self.loose, (last, line)))

    @staticmethod
    def loose(line: Line) -> bool:
        """Whether every word space of `line` (between words of one font, not after a sentence's or
        a clause's end) is `LOOSE_SPACE_EM` wide or wider: TeX stretched it. A 2.4 cm justified
        \\parbox's 'c’est peut-être' set its one space 0.9 em (european hy t2), past what
        `line_spaces` counts as a word space."""
        words = [s for s in line.content if s.text.strip()]
        gaps = [(b.rect.x0 - a.rect.x1) / line.size for a, b in zip(words, words[1:])
                if a.font == b.font and a.text.rstrip()[-1:] not in ".?!:;"]
        return bool(gaps) and min(gaps) >= LOOSE_SPACE_EM

    def left_stack(self, line: Line, pitch: float) -> bool:
        """Whether the line one `pitch` under `line` starts where it does and ends elsewhere: the
        two are left-aligned lines, whatever `line` ends together with (`continues`' "right")."""
        below = self.line_below(line, pitch)
        return below is not None and abs(below.x0 - line.x0) <= 0.5 and abs(below.x1 - line.x1) > 1.5

    def ends_under_figure(self, par: Paragraph) -> bool:
        """Whether `par`'s lines all end at the right edge of a figure region (a table's rules, a
        picture) standing right above it, the paragraph under it: their measure is its width. A
        threeparttable's notes are set to the table's: a note's first line, justified, ended at
        284.74 under rules ending at 284.75, and measured at the page's margin (333.8) its next
        word (to 300.3) would have fitted, so the note's second line became a paragraph of its own
        (hunt talks2-4)."""
        top = par.rect.y0
        return any(r.y1 <= top + 0.5 and top - r.y1 <= 2 * par.size and r.x0 <= par.x0 + 0.5
                   and all(abs(l.x1 - r.x1) <= 0.5 for l in par.lines) for r in self.regions)

    def line_below(self, line: Line, pitch: float) -> Line | None:
        """The text line one `pitch` under `line`, of its size and across from it, if any."""
        return next((l for l in self.all_lines if l.reason is None and l.content and abs(l.size - line.size) <= 0.5
                     and abs(l.baseline - line.baseline - pitch) <= 0.1 * line.size
                     and l.x0 < line.x1 and line.x0 < l.x1), None)

    def runs_into(self, line: Line, below: Line, end: float) -> bool:
        """Whether `below`'s first word would not have fitted after `line` before `end`: TeX
        wrapped `line` into `below`."""
        return line.x1 + 0.3 * line.size + line_break_width(below, [line]) >= end - 0.5

    def hang_holds(self, par: Paragraph, line: Line, pitch: float, reach: float, col_right: float) -> bool:
        """Whether the line after `line`, set in from `par`'s one line, bears out a hanging indent.
        A \\parindent paragraph after a one-line one meets every other test of a hang (its first
        line set in, its first word too long for the line above), and only the line after it
        tells them apart: that one returns to the first line's edge as `line`'s own wrap - a hang's
        next line stays at the hang, and the next entry under it starts a paragraph of its own
        ('\\noindent\\textbf{Why caching ... requests}' over 'Consequently, ... requests from'
        over 'memory and the disk stays idle.', codereview7 hang4; the bibliography's 'public.
        Annual ... 11:563-588.' ends 81 pt short of the next entry's first word). With no line
        after it, nothing says which: only a word half an em past the measure makes it a hang."""
        below = self.line_below(line, pitch)
        if below is None:
            return reach >= col_right + 0.5 * par.size
        if not (abs(below.x0 - par.x0) <= 1.5 and self.runs_into(line, below, col_right)):
            return True
        # (a hang's last line nearly full: the next entry's first line, back at the edge, seems to
        # wrap it, but that entry wraps into its own next line, set in at the hang again - a
        # \parindent paragraph's lines stay at the edge, or it ends, and the next \parindent
        # paragraph set in under its ragged last line is no wrap of it; codereview8 bib2, two-line
        # \hangindent entries whose second lines run within a word of the measure; codereview9
        # hang5, 'memory and the disk stays idle.' ending 162 pt short over 'Moreover, ...')
        after = self.line_below(below, pitch)
        return after is not None and abs(after.x0 - line.x0) <= 1.5 and self.runs_into(below, after, col_right)

    def indented_pair(self, par: Paragraph, line: Line, pitch: float, col_right: float) -> bool:
        """Whether `par`'s one line and `line` under it, starting together, are each a paragraph's
        \\parindent first line: the line after `line` returns to the text margin, set out by a
        \\parindent, as `line`'s own wrap. Two \\parindent paragraphs, the first of one line,
        ran together ('... runs a long way.' + 'Notwithstanding that, ...' at 44.71, then 'the
        paragraph indent, ...' at 28.35, codereview7 hang3)."""
        if len(par.lines) > 1 or par.bullet or par.first.tab is not None or line.tab is not None:
            return False
        below = self.line_below(line, pitch)
        return below is not None and abs(below.x0 - self.text_margin) <= 1.5 and \
            0.25 * par.size <= line.x0 - below.x0 <= PARINDENT_EM * par.size and self.runs_into(line, below, col_right)

    def wraps(self, line: Line) -> bool:
        """Whether `line` is in a paragraph of several lines built so far (`hand_broken` asks the same)."""
        return any(len(p.lines) > 1 and line in p.lines for p in self.built_paragraphs)

    @staticmethod
    def may_hang(first: Line, line: Line) -> bool:
        """Whether `line`, set in from the paragraph's one line `first`, may be its next line
        under a hanging indent, if TeX wrapped it: prose (no formula: an algorithm's 'while lo ≤ hi
        do' over its set-in body is no hang), not right-to-left (a hang is a left edge),
        not centred under `first` (a title page's two affiliation lines, a two-line frame title,
        a Chinese heading over its note, Bergen's theorem label column), and not
        starting where a word of `first` starts after a tab-wide gap (a verse's number cell,
        '1  Hwaet! ...' over 'theodcyninga, ...', 28_line_breaks)."""
        if reads_rtl(first) or reads_rtl(line) or first.reason is not None or line.reason is not None:
            return False
        if abs((line.x0 + line.x1) / 2 - (first.x0 + first.x1) / 2) <= 1.5:  # (as `continues` centres)
            return False
        words = first.content
        return not any(abs(s.rect.x0 - line.x0) <= 1.5 and s.rect.x0 - p.rect.x1 >= 0.8 * first.size
                       for p, s in zip(words, words[1:]))

    def run_above(self, par: Paragraph, line: Line, pitch: float) -> list[Line]:
        """The lines stacked above `line` at the paragraph's left edge (`stacked_above`) each one
        `pitch` above the next: the run of lines `line` ends, set one after another."""
        run: list[Line] = []
        at = line.baseline
        for l in self.stacked_above(par, line):
            if abs(at - l.baseline - pitch) > 0.1 * par.size:
                break
            run.append(l)
            at = l.baseline
        return run

    def column_edge(self, par: Paragraph, line: Line) -> float | None:
        """The right edge of the column `line` is in - the widest of the lines stacked above it at
        the paragraph's left edge (a list's items one after another) - when text or a picture
        stands right of that edge beside one of them; else None: nothing says the text is narrow.
        (A table's next cells beside its first column start left of the table's wide rows.)"""
        stack = self.stacked_above(par, line)
        if not stack:
            return None
        edge = max(l.x1 for l in stack)
        mine = {id(l) for l in stack} | {id(line)}
        others = [l.rect for l in self.all_lines if id(l) not in mine] + list(self.regions)
        if any(r.x0 > edge + 5 and r.y0 < l.rect.y1 and l.rect.y0 < r.y1 for l in stack for r in others):
            return edge
        return None

    def flush_with_others(self, line: Line, last: Line) -> bool:
        """Does `line` start where other text near it starts (the column's left edge)?"""
        return any(abs(l.x0 - line.x0) <= 1 for l in self.all_lines if l is not line and l is not last
                   and l.reason is None and abs(l.baseline - line.baseline) <= 8 * line.size)

    @staticmethod
    def attribution(last: Line, line: Line) -> bool:
        """A line opening with a spaced dash after a closing quotation mark: the quote's source
        ("— Asquith, Mast & Reed"), set on a line of its own."""
        words = [s.text.strip() for s in line.content if s.text.strip()]
        return bool(words) and (words[0] in ("—", "–", "---") or words[0][:2] in ("— ", "– ")) and \
            last.text.rstrip()[-1:] in ("”", "\"", "»", "’")

    @staticmethod
    def label_is_word(line: Line) -> bool:
        """Is the label `line.tab` hangs from a word of running text? An item's label is set off
        from its text by \\labelsep (0.5 em), wider than a word space; a word that only looks
        like a label ('(a)' of 'culture days (a) and for the last...', wrapped to open a line)
        is followed by the line's own word space - as wide as its other ones, stretched or not -
        and was read as a label by its shape alone (`detect_bullet`): its paragraph got a tab
        in the middle, three spaces wide in Slides (real_presentation-biore s57, s63)."""
        tab = line.tab
        if tab is None:
            return False
        before = [s for s in line.content if s.rect.x1 <= tab.rect.x0 + 0.5]
        if not before:
            return False
        gap = tab.rect.x0 - max(s.rect.x1 for s in before)
        words = sorted((s for s in line.content if s.rect.x0 >= tab.rect.x0 - 0.5 and s.text.strip()),
                       key=lambda s: s.rect.x0)
        spaces = [g for a, b in zip(words, words[1:]) if (g := gap_between(a, b)) > 0.1 * line.size]
        return gap < LABEL_SEP_EM * line.size or bool(spaces) and gap <= max(spaces) + 0.05 * line.size

    def pseudocode_statement(self, line: Line) -> bool:
        """A statement of an unnumbered algorithm (algpseudocode without line numbers): the
        line is one of a block of three or more short lines of its size (`STATEMENT_WORDS`) with
        no bullet or label, each a line pitch (0.8-1.6 em) from the next and starting within 3 em
        of its edge (a loop's body indented, its end not), two of which open on a bold keyword
        (`opens_on_keyword`: a loop and its end, a test and its else). Without line numbers no tab
        or number says so: "lo ← 0" (3/4 italic letters and operators) went complex
        (`math_kind`), "while lo ≤ hi do" and "end while" into its picture, one picture of the
        algorithm. A display formula is no line of such a block, nor are hand-broken formula lines
        (`$n = 10$\\\\ $m = 20$`); nor is prose opening on a bold "Input:", "Do", "Case 1:" or an
        item's "Break": its first line is long, an item's is bulleted, and one keyword line makes
        no block (taken as two lines, every such paragraph was cut after its first line)."""
        size = line.size

        def short(o: Line) -> bool:
            return sum(sum(ch.isalpha() for ch in w) >= 2 for w in o.text.split()) <= STATEMENT_WORDS

        near = [o for o in self.all_lines if o.spans[0].horizontal and o.content and o.bullet is None
                and o.tab is None and o.reason not in ("theme", "figure", "rotated")
                and abs(o.size - size) <= 0.2 * size and short(o)]
        if not any(o is line for o in near):
            return False
        block, todo = [line], [line]
        while todo:
            m = todo.pop()
            for o in near:
                if not any(o is b for b in block) and 0.8 * size <= abs(o.baseline - m.baseline) <= 1.6 * size \
                        and abs(o.x0 - m.x0) <= 3 * size:
                    block.append(o)
                    todo.append(o)
        return len(block) >= 3 and sum(opens_on_keyword(o) for o in block) >= 2

    def continues(self, par: Paragraph, line: Line) -> Align | None:
        """How `line` continues `par` ('left' | 'center' | 'right'), or None. `join_indent`
        says how far a first line was set in, when that is how it continues."""
        self.join_indent = 0.0
        hanging = False
        last = par.last
        if line.bullet or abs(line.size - par.size) > 0.5:
            return None
        if line.code_number or last.code_number:
            return None  # (a listing's line numbers: each a paragraph of its own)
        if is_mono(line.content) and (is_code(par.first.content) or self.opens_listing(line)) or \
                is_mono(last.content) and is_code(par.first.content):
            # Code: every line is its own paragraph. A prose paragraph's line that is all
            # \texttt or \url - an identifier, an address, wrapped onto a line of their own - is
            # the paragraph's like any other, as the wrap tests below say ('insertion_sort(int
            # *a, size_t n)' under '...in the function', a bulletless box of its own; while a
            # `Run:\\ \texttt{make}` stays apart: 'make' would have fitted above).
            return None
        if leader_line(line) or ends_in_leader(last):
            # A leader's glue fills its row to the measure: TeX ended the row there, so a row of
            # dots under it is another line, not a wrap (three \dotline rows ran on as one
            # paragraph that Slides wrapped at its own width, real_defense-defense 8 and 28).
            return None
        if (opens_on_keyword(last) or opens_on_keyword(line)) and self.pseudocode_statement(line):
            # Pseudocode is a statement a line, broken by hand: an unnumbered loop's "while lo ≤ hi
            # do" ran on into its body's "mid ← lo + 1" (ending 1.4 pt apart, a right-aligned
            # pair) and "end while", one paragraph Slides set on one line.
            return None
        pitch = line.baseline - last.baseline
        # (Google themes use line spacing 1.15: 1.38 em.) Lines smaller than the body may stand
        # at the body's own pitch (`OUTER_PITCH`): a size switched in a group closed before its
        # paragraph ends ({\scriptsize ...} with no \par inside) has TeX set the small lines at
        # the outer \baselineskip, 13.55 pt at 11pt - 1.70 em of \scriptsize, 2.27 of \tiny -
        # and every wrap of a figure credit or a statistics note was a paragraph of its own
        # (talks r_smallpar, bio). The wrap tests below still part lines broken by hand.
        outer = par.size < self.body - 0.5 and OUTER_PITCH[0] * self.body <= pitch <= OUTER_PITCH[1] * self.body
        # (an em of the size TeX was asked for: luatexja's Japanese reports 0.962 of it, `tex_size`)
        if not (0 < pitch <= 1.45 * tex_size(par.size, par.first.main.text) or outer):
            return None
        if self.panel_of(line.rect) != self.panel_of(par.rect):
            return None
        if self.links_apart(last, line) or self.attribution(last, line):
            return None
        if id(last) in self.hfill_pieces or id(last) in self.hfill_hosts or id(line) in self.hfill_hosts:
            # An \hfill pushed words to the end of the row: TeX ended the line there (a \\ or the
            # item's end), so the next line starts a paragraph of its own; and flushed pieces on
            # consecutive rows (an example's sources) are each their own paragraph.
            return None
        if line.tab is not None and par.first.tab is None and not self.label_is_word(line):
            return None  # (a line opening on a hanging label is an item of its own)
        if opens_on_mark(line) and opens_on_mark(par.first) and abs(line.x0 - par.first.x0) <= 1.5:
            # A line opening on a footnote's mark where the paragraph's first line opened on one
            # is the next note. Beside the navigation symbols (side content) the notes' column was
            # as wide as the first note, so the second ('2Second footnote.') seemed to wrap from it
            # (layout hunt, footnotes_nav.tex).
            return None
        if par.indent < 0 and abs(line.x0 - par.x0) <= 1.5:
            # A paragraph under a hanging indent (`may_hang`) sets every line after its first in by
            # the hang: a line back at the first line's edge is the next entry, never a wrap of this
            # one. Pandoc's CSLReferences (\hangindent 1.5em): 'Wickham, Hadley. 2014. ...' at
            # 28.35 under '... Boca Raton, FL: Chapman; Hall/CRC.' at 44.71, the two ending 0.53 pt
            # apart, ran on as a flush-right line (generators hunt, csl.tex, pandoc4 s4).
            return None
        left = abs(line.x0 - (par.x0 - par.indent)) <= 1.5
        right = abs(line.x1 - last.x1) <= 1.5
        if par.first.tab is not None:  # hanging label: wrapped lines start under the text
            if line.tab is not None:
                return None
            left = abs(line.x0 - par.first.tab.rect.x0) <= 1.5
        elif len(par.lines) == 1 and not par.bullet and par.x0 - line.x0 <= 3 * par.size and \
                (right and ((par.x0 - line.x0 >= 0.25 * par.size and stretched([last, line])) or
                            (par.x0 - line.x0 >= 0.5 * par.size and self.flush_with_others(line, last))) or
                 par.x0 - line.x0 >= 0.5 * par.size and self.ends_measure(last, line)):
            # A first line indented by \parindent (quotation, a table's notes), the next one
            # flush left, both ending at the justified edge - or the next one the paragraph's
            # last, ragged, the first ending at the measure (`ends_measure`): build_paragraphs
            # records the indent. (Right-aligned lines are ragged on the left: their starts meet
            # no other text's edge, and their word spaces are the font's own.)
            left = True
            right = True
            self.join_indent = par.x0 - line.x0
        elif len(par.lines) == 1 and not par.bullet and 0.5 * par.size <= par.x0 - line.x0 <= 3 * par.size and \
                opens_on_mark(par.first):
            # beamer's footnote: its mark in a box 1.8 em wide set in by 1 em, the note's wrapped
            # lines flush left and ragged. Nothing else need say where its measure is - the
            # navigation symbols stand beside its last line and an item's bullet set the text
            # margin right of its start ('1Baker, ... Naturally occurring' / 'p16Ink4a-positive
            # cells ... (2016)', talks r_footcol): the wrap tests below say whether it wrapped.
            left = True
            self.join_indent = par.x0 - line.x0
        elif len(par.lines) == 1 and not par.bullet and HANG_EM[0] * par.size <= line.x0 - par.x0 <= HANG_EM[1] * par.size \
                and self.may_hang(par.first, line):
            # A hanging indent: the next lines set in from the first (natbib's authoryear
            # bibliography, \bibhang 1 em: 'Fiorina, ... polarization in' at 28.35, 'the American
            # public. ...' at 39.26; every entry split after its first line, the hunt's r_hang).
            # The wrap tests below say whether TeX wrapped it ("the" would have needed 341.4 of
            # the 334.5 measure), on the page's measure only (`hanging`: beside other content a
            # column's measure comes from its own lines, and a sidebar's TOC entry, 'Contexte'
            # set in under 'Introduction', seemed wrapped); build_paragraphs records the indent,
            # negative.
            left = True
            hanging = True
            self.join_indent = par.x0 - line.x0
        if par.bullet and right and reads_rtl(par.first) and reads_rtl(line):
            # A right-to-left item's next line starts under its words at their right end, as a
            # left-to-right one's starts at their left (the "left" case below, mirrored): unless
            # its first word - the rightmost - would have fitted at the end of the line above.
            col_left = min(l.x0 for l in par.lines + [line])
            head = max(line.content, key=lambda s: s.rect.x1)
            if last.x0 - 0.3 * par.size - first_word_width(head, False) > col_left + 0.5:
                return None
            return "right"
        center = abs((line.x0 + line.x1) / 2 - (last.x0 + last.x1) / 2) <= 1.5
        if center and any(abs(s.rect.x0 - last.x0) <= 1.5 and s.rect.x0 - p.rect.x1 >= 0.8 * par.size
                          for p, s in zip(line.content, line.content[1:])):
            # Words after a number cell start under the line above (a verse's line number, an
            # example's number): stacked at one edge, centred only by the lengths of the lines.
            center = False
        if left and not (center and par.align == "center"):
            # (lines already centred on each other - the second not flush with the first - stay
            # centred when the next one also starts where the first did: a coincidence of equal
            # widths, an e-mail address 0.7 pt off the name two lines above it,
            # real_dstalk-datascience-ta s17, turned the column left-aligned and cut it in two)
            if self.wraps_on(par, line, pitch, right, hanging):
                return "left"
            if not hanging:
                return None
            # (a set-in line TeX did not wrap there may still stand centred or flush right with the
            # line above: Bergen's theorem label column, 'Definition' over '(Native' over 'element)',
            # all ending at 85.8)
            self.join_indent = 0.0
        if center and par.align in ("left", "center") and len(par.lines) == 1 and line.main.color == last.main.color \
                or par.align == "center" and center:
            # (a line alone in another colour is another entry: a TOC section and its first
            # subsection may be centred on each other by chance)
            if self.centred_break(par, line):
                self.centred_cuts |= {id(last), id(line)}
                return None
            return "center"
        # (a TOC section and its first subsection may end together by chance: in another colour,
        # or where the line under `line` starts with it and ends elsewhere, a left-aligned stack,
        # and the two would end at a scrap of the text width, `scrap_measure`: Dresden's 'Field
        # trial' over 'Setup' over 'Results', in one colour; flush right lines all end together -
        # Bergen's 'Definition' over '(Native' over 'element)')
        if right and (len(par.lines) > 1 or not par.bullet and line.main.color == last.main.color
                      and not (self.left_stack(line, pitch) and self.scrap_measure(last, line, self.side_content(last, line)))):
            return "right"
        return None

    def centred_break(self, par: Paragraph, line: Line) -> bool:
        """Did TeX end `par`'s last line, centred, with room for `line`'s first word: a \\par or a
        \\\\, not a wrap? A centred line stretches by fil glue, so TeX fills it as a ragged one
        (`continues`' left case) and wraps only the word that would not fit: no line of a wrap is
        a word shorter than the measure, and the measure is at least the widest line centred on
        its axis with it (`centred_measure`). The room the lines are centred in says nothing here:
        a page of centred text has no line at its margin (`text_margin` fell back to 0.2 of the
        page, 72.6 pt), and a centred minipage's has its own. A caption over the sentence under it
        ('Figure 1: loss over training epochs' / 'As training goes on, ...', 158 pt then 207 pt
        wide, 'As' fitting 34 pt short of the second) ran on as one paragraph, its lines kept apart
        only by a soft break, and so did the paragraphs of a \\centering frame ('size.' ending
        one, 19 pt wide, under the 306 of its wrapped lines). A frame title's lines keep their one
        paragraph: the title placeholder holds them."""
        last = par.last
        if last.size >= TITLE_STEP * self.body and par.rect.y0 < TITLE_BAND * self.H or not line.content:
            return False
        space = 0.0 if cjk(last.text[-1:]) and cjk(line.content[0].text.strip()[:1]) else 0.3 * par.size
        return last.x1 - last.x0 + space + line_break_width(line, par.lines) < self.centred_measure(par, line) - 0.5

    def centred_measure(self, par: Paragraph, line: Line) -> float:
        """The widest of the lines centred on one axis with `par`'s last line and `line`, at their
        size and on their panel, one after another down the page up to a line pitch apart (1.45 em,
        `continues`' pitch): the paragraphs of one \\centering run, set to one measure."""
        last = par.last
        cx = (last.x0 + last.x1) / 2
        panel = self.panel_of(par.rect)
        near = [l for l in self.all_lines if l.content and not l.bullet and l.reason in (None, "math")
                and abs(l.size - par.size) <= 0.5 and abs((l.x0 + l.x1) / 2 - cx) <= 1.5
                and self.panel_of(l.rect) == panel]
        mates = sorted({id(l): l for l in near + [last, line]}.values(), key=lambda l: l.baseline)
        at = next(k for k, l in enumerate(mates) if l is last)
        lo = hi = at
        while lo > 0 and mates[lo].baseline - mates[lo - 1].baseline <= 1.45 * par.size:
            lo -= 1
        while hi + 1 < len(mates) and mates[hi + 1].baseline - mates[hi].baseline <= 1.45 * par.size:
            hi += 1
        return max(l.x1 - l.x0 for l in mates[lo:hi + 1])

    def opens_listing(self, line: Line) -> bool:
        """Is the monospaced `line` a listing's first line: the line under it, one pitch below
        and starting at its left edge or indented from it, monospaced too? A listing set under
        prose whose last line runs to the measure meets every test of a wrap; an identifier or
        URL that wrapped onto a line of its own is followed by the paragraph's prose, the next
        item or nothing - or by the rest of its own address: a \\url wrapped over several lines is
        one link from piece to piece, which no listing's lines are. An item's URL starting on its
        first line and wrapping twice ('robust-estimation-benchmarks/tree/main/' over
        'experiments/synthetic', both the link of 'https://github.com/example-lab/' above), or one
        TeX moved whole under its sentence and wrapped once ('All data are on Zenodo:' over
        'https://zenodo.org/.../benchmark_' over 'results_2026_full.tar.gz?download=1'), looked
        like a listing's first two lines, and the address was a box of its own, without the
        item's bullet (emit hunt, r_url and r_url3)."""
        below = [l for l in self.all_lines if l.baseline > line.baseline + 0.5 * line.size and l.content
                 and l.rect.x0 < line.rect.x1 and line.rect.x0 < l.rect.x1]
        if not below:
            return False
        under = min(below, key=lambda l: l.baseline)
        if not (under.bullet is None and is_mono(under.content) and abs(under.size - line.size) <= 0.5
                and under.baseline - line.baseline <= 1.45 * line.size and under.x0 >= line.x0 - 1.5):
            return False
        words = [s for s in line.content if s.text.strip()]
        under_words = [s for s in under.content if s.text.strip()]
        return not (words and under_words and words[-1].link is not None and words[-1].link == under_words[0].link)

    def hand_broken(self, par: Paragraph, pitch: float, col_right: float) -> bool:
        """Is `par` in a run of lines broken by hand (a verse, a tabular's `l` column, an
        address), so that its last line - short of the measure yet too long for the next word -
        ended at a \\\\ too? The lines stacked above it at its left edge, one pitch apart, reach
        up to a long line (half the measure or more) that TeX ended with room to spare for the
        next line's first word: a forced break. Prose TeX wraps in such a run would be justified
        to the measure (beamer's default), and none of the lines stacked above is: a paragraph
        of wrapped prose under a heading ended by \\\\ is not a run (a heading is short). A
        verse's lines joined as one wrapped paragraph ran together in Slides, whose words run
        longer ("deeds of / valour.Often Scyld", visual hunt r8, r1_lang_v3 s5)."""
        size = par.size
        below = par.first
        for _ in range(12):
            above = [l for l in self.all_lines if l.reason is None and not l.bullet and l.tab is None and l.content
                     and abs(l.size - size) <= 0.5 and abs(l.x0 - below.x0) <= 1.5
                     and abs(below.baseline - l.baseline - pitch) <= 0.1 * size]
            if not above:
                return False
            u = above[0]
            if col_right - u.x1 <= 1.5:
                return False  # (flush with the measure: justified prose, wrapped)
            if any(len(p.lines) > 1 and u in p.lines for p in self.built_paragraphs):
                return False  # (the end of a wrapped paragraph above: prose, paragraph after paragraph)
            if u.x1 - u.x0 >= 0.5 * (col_right - u.x0) and u.x1 + 0.3 * size + line_break_width(below, [u]) < col_right - 0.5:
                return True
            below = u
        return False

    def single_line_align(self, line: Line, margin: float, neighbours: list[Paragraph]) -> Align:
        """A line alone is centred when it is centred on the page or under the picture above it
        (`centred_under_figure`), right-aligned when it ends at
        the right margin - unless it starts where text next to it starts (the other items of
        its list, the block title above it, the column it is in): then it is left-aligned and
        its centre or end is a coincidence of its length (a centred item puts its bullet
        against its words and leaves its siblings' edge)."""
        if line.bullet and reads_rtl(line):
            # A right-to-left item starts at its right end, beside its bullet: its siblings'
            # edge is there, whatever its length makes of its middle.
            return "right"
        if not line.bullet and is_code(line.content) and any(s.grid is not None for s in line.content):
            # A line on a listing's column grid keeps its columns from the left, however long it
            # is ('EQ -> a == b' happened to be centred). (A monospaced line alone may be a
            # centred label: a Verbatim's in its frame.)
            return "left"
        # (a neighbour as long, or centred itself, says nothing: stacked centred lines of a
        # title page, equation numbers; nor does a formula's limit under it. An item's siblings
        # may stand further off, past sub-items: real_linear-attention-a s59's one-line item was
        # centred with its bullet, which then touched its words)
        near = [l for p in neighbours if p.first is not line and abs(p.size - line.size) <= 1 for l in p.lines
                if (abs(l.baseline - line.baseline) <= 4 * line.size or line.bullet is not None and l.bullet is not None)
                and abs(l.x0 - line.x0) <= 1
                and abs(l.x1 - line.x1) > 1 and abs(l.rect.cx - self.W / 2) > 2]
        if near:
            return "left"
        # An item next to another item that is not centred (its parent above it, a sibling at
        # another level) is an item of that list, set from the left like it: its centre on the page
        # is its length's. Centred, Slides moved its bullet with its words, which came out narrower:
        # the bullet left its column and touched them (real_postgres-on-the-wi s27's one subitem,
        # real_c-error-handling s27's last item, whose words start elsewhere than its siblings').
        if line.bullet is not None and any(
                p.first.bullet is not None and p.first is not line and not self.page_centred(p)
                and any(0 < abs(l.baseline - line.baseline) <= LIST_NEIGHBOUR_EM * line.size for l in p.lines)
                for p in neighbours):
            return "left"
        # (ending where a right-aligned paragraph next to it ends: flushed right with it - a quote's
        # attribution under the quote, set right past the margin the page's other text keeps; left,
        # its words ran out past the text area in Slides, r1_lang_v2 s3)
        if line.x0 > margin + line.size and any(
                p.align == "right" and len(p.lines) > 1 and abs(p.size - line.size) <= 1 and
                any(0 < abs(l.baseline - line.baseline) <= 2 * line.size and abs(l.x1 - line.x1) <= 1 for l in p.lines)
                for p in neighbours if p.first is not line):
            return "right"
        # (ending where a line alone beside it ends that starts elsewhere: a tabular's r column,
        # labels stacked flush right - left-aligned, Slides' narrower capitals left their ends
        # ragged, real_defense-defense s28-s56's STASE / EUPHONY / AP-GRAPH. A wrapped paragraph's
        # line, an item's or a smaller one's ending there says nothing: a heading over a justified
        # item, real_africa-remote-sens-30 s26)
        if any(len(p.lines) == 1 and p.first.bullet is None and abs(p.size - line.size) <= FLUSH_RIGHT
               and 0 < abs(l.baseline - line.baseline) <= 2 * line.size
               and abs(l.x1 - line.x1) <= FLUSH_RIGHT and abs(l.x0 - line.x0) > line.size
               for p in neighbours if p.first is not line for l in p.lines):
            return "right"
        if abs(line.rect.cx - self.W / 2) <= 2 and line.x0 > 0.12 * self.W or self.centred_under_figure(line):
            return "center"
        if abs(line.x1 - (self.W - margin)) <= 2 and line.x0 > self.W / 2:
            return "right"
        return "left"

    def page_centred(self, par: Paragraph) -> bool:
        """Is `par` centred: a paragraph of several lines found so, a line alone centred on the page
        (its bullet with it)."""
        return par.align == "center" if len(par.lines) > 1 else abs(par.first.rect.cx - self.W / 2) <= 2

    @staticmethod
    def is_justified(par: Paragraph) -> bool:
        """Justified prose (beamer's default outside lists, \\justifying, a \\parbox): the lines
        but the last all end together, and their word spaces were stretched to get there. A
        left-aligned paragraph whose lines end together by chance keeps natural spaces.

        With two lines only one line ends at the measure, so the shape says little: the last
        line of justified text is never longer than the full ones (a centred pair's may be), and
        every line starts at the measure's left edge (the first may be set in by \\parindent;
        a reference's or a description's hanging label starts left of its wrapped lines)."""
        if par.align != "left" or len(par.lines) < 2 or par.reason is not None or is_mono(par.spans) \
                or par.direction == "rtl":
            return False
        ends = [l.x1 for l in par.lines[:-1]]
        if max(ends) - min(ends) > 0.75 or par.last.x1 > min(ends) + 0.75:
            return False
        starts = [l.x0 for l in par.lines[1:]]
        indent = par.first.x0 - starts[0]
        if max(starts) - min(starts) > 0.75 or not (abs(indent) <= 0.75 or indent >= 0.2 * par.size):
            return False
        return stretched(par.lines)

    def build_paragraphs(self, lines: list[Line]) -> list[Paragraph]:
        self.find_hfill_pieces(lines)
        paragraphs: list[Paragraph] = []
        self.built_paragraphs = paragraphs  # (so far: hand_broken asks how the lines above were joined)
        self.centred_cuts = set()
        held = {id(lim) for l in lines if l.reason is None and l.holes for lim in l.limits}
        for line in lines:
            if line.reason not in (None, "math") or id(line) in held:
                continue
            best: tuple[Paragraph, Align] | None = None
            for par in reversed(paragraphs):
                how = self.continues(par, line)
                if how:
                    best = (par, how)
                    break
            if best:
                par, how = best
                if self.join_indent:
                    par.indent = self.join_indent  # (continues: a \parindent)
                if line.tab is not None and par.first.tab is None:
                    line.tab = None  # (a word that looked like a label: `label_is_word`)
                par.lines.append(line)
                par.align = how
                if line.reason == "math":
                    par.reason = "math"
            else:
                paragraphs.append(new_paragraph([line], align="left", reason=line.reason))
        if not paragraphs:
            return paragraphs

        # (a paragraph's own left edge: its first line may be set in by \parindent)
        # (a paragraph's left edge: its first line's under a hanging indent, the next lines' under
        # a \parindent)
        margin = min((min(p.first.x0, p.first.x0 - p.indent) for p in paragraphs if abs(p.size - self.body) < 1),
                     default=0.08 * self.W)
        for par in paragraphs:
            if len(par.lines) == 1:
                par.align = self.single_line_align(par.first, margin, paragraphs)
                if id(par.first) in self.hfill_hosts:
                    par.align = "right"  # pushed to the measure's end by an \hfill
            elif par.align == "left" and all(self.centred_under_figure(l) for l in par.lines):
                # (a name broken under its photo, 'Dr. Carol' over 'Whitfield', starting and
                # ending within 0.3 pt of each other, read as left: centred like the role under
                # it, or the role a box of its own - layout hunt, team.tex)
                par.align = "center"
            par.justified = self.is_justified(par)
            if any(l.reason == "math" for l in par.lines):
                par.reason = "math"
            if par.rect.y0 < TITLE_BAND * self.H and (par.size >= 1.15 * self.body or self.in_title_bar(par, paragraphs)):
                par.role = "title"
        titles = [p for p in paragraphs if p.role == "title"]
        for par in paragraphs:
            # A frame subtitle sits right under the title, aligned with it, and is no list item.
            if par.role == "body" and not par.bullet and par.rect.y0 < 0.2 * self.H and par.size < self.body + 0.5 and \
                    any(0 < par.first.baseline - t.last.baseline <= 2 * t.size and abs(par.x0 - t.x0) <= 2
                        for t in titles):
                par.role = "subtitle"
        return paragraphs

    def in_title_bar(self, par: Paragraph, paragraphs: list[Paragraph]) -> bool:
        """A paragraph a size step above the body (`TITLE_STEP`), no list item, inside a filled
        bar drawn across the page's top within `TITLE_BAND`, and the bar's largest words: the
        frame title of a theme that draws it in its own bar. metropolis sets the title \\large,
        which at the 11pt class is 11.96 pt over a 10.9 pt body, 1.097x: under the 1.15x the
        title gate asks of a title standing on the page, so every frame title of
        09_metropolis_fira and the hunt's metropolis talks was body text."""
        if par.size < TITLE_STEP * self.body or par.bullet:
            return False
        bars = [p.bbox for p in self.panels if self.across_top(p.bbox) and p.bbox.contains_rect(par.rect, tol=0.5)]
        return any(all(o.size <= par.size for o in paragraphs if bar.contains(o.rect.cx, o.rect.cy)) for bar in bars)

    def across_top(self, bar: Rect) -> bool:
        """A bar a frame title may stand in: within `TITLE_BAND`, across the page (reaching one
        side and within `TITLE_BAR_SLACK` of the other) and at its top, or under nothing with
        words but the theme's. A 3 pt TikZ progress bar in the headline put the title's
        beamercolorbox at y 2.99 ([0, 2.99, 362.83, 23.26]), and a TikZ title bar set at the text
        margin ran from x 28.35 off the page's right edge ([28.35, 0, 391.19, 31.18], t3_corp):
        their \\large titles, 1.096x the body, were body text (hunt templates-3). A block's title
        bar reaches neither side; a subtitle's bar has the title over it."""
        if bar.y1 > TITLE_BAND * self.H or not (bar.x0 <= 1 or bar.x1 >= self.W - 1) \
                or bar.x0 > TITLE_BAR_SLACK * self.W or bar.x1 < (1 - TITLE_BAR_SLACK) * self.W:
            return False
        return bar.y0 <= 1 or not any(l.text.strip() and l.reason != "theme" and l.rect.cy < bar.y0 for l in self.all_lines)

    def joins_box(self, box: list[Paragraph], par: Paragraph, blockers: list[Paragraph]) -> bool:
        last = box[-1]
        head = box[0]
        code = is_code(par.spans) and not par.bullet
        # (a listing's line alone may be centred by its length: its box's lines are left-aligned)
        if par.role != head.role or par.align != head.align and not (code and all(is_code(p.spans) and not p.bullet for p in box)):
            return False
        gap = par.first.baseline - last.last.baseline
        if par.first.code_number or head.first.code_number:
            # A listing's line numbers: one right-aligned column (a blank line has none), whose
            # wider numbers may reach out of the listing's panel. They stand a line of their code
            # apart: 2.6 of their own size, or the pitch of the code beside them, a blank line's
            # steps too (`listing_steps`): metropolis's \linespread{1.15} set fancyvrb's \tiny
            # 5.98 pt numbers 15.58 pt apart beside 10.91 pt code, 2.61 em, and each number was a
            # box of its own (generators-4).
            if not (par.first.code_number and head.first.code_number and gap > 0
                    and abs(par.rect.x1 - max(p.rect.x1 for p in box)) <= 1.0):
                return False
            beside = [l.size for l in self.all_lines for n in (par.first, last.last)
                      if not l.code_number and l.content and is_code(l.content)
                      and abs(l.baseline - n.baseline) <= 0.3 * n.size and l.rect.x0 > n.rect.x1]
            return gap <= 2.6 * par.size or any(self.listing_steps(size, gap) for size in beside)
        panel = self.panel_of(par.rect)
        if panel != self.panel_of(head.rect):
            return False
        box_rect = union_all([p.rect for p in box] + [Rect.of(p.bullet["bbox"]) for p in box if p.bullet])
        if code != all(is_code(p.spans) and not p.bullet for p in box):
            return False  # code and the prose around it are different boxes (a code box keeps its columns)
        if code and panel is not None and gap > 0 and par.rect.x0 < box_rect.x1 and box_rect.x0 < par.rect.x1:
            # A listing on its panel is one box, blank lines and dedents too: its indentation
            # is spaces from one left edge (as boxes cut at its blank lines, the same indent
            # was spaces in one and the box's own position in the next).
            between = Rect(box_rect.x0, last.last.baseline + 0.1, box_rect.x1, par.first.baseline - par.size)
            return not any(b.rect.intersects(between) for b in blockers)
        if not 0 < gap or gap > 2.6 * max(par.size, last.size) and not code:
            return False  # (code's steps are its pitch's, blank lines too: below)
        if par.size <= 0.85 * last.size and par.rect.y0 >= (1 - FURNITURE_BAND) * self.H \
                and (gap > 1.5 * last.size or self.printed_over(par)):
            # Smaller words at the foot of the page, set well apart under the box's last line or
            # printed over other words: a footline's (or a footnote's), no paragraph of the
            # column above. The 2.6 em of the list's own size let a custom footline join it
            # (real_africa-remote-sens-30 read a page at a time, with no deck furniture: 5 pt
            # words 2.1 em under 8 pt items), and the box rode down with the list's reflow, its
            # last paragraph cut by the page's edge; where the author's overfull list ran down
            # over the footline, it was a paragraph between two of the list's.
            return False
        def grid_code(p: Paragraph) -> bool:
            """(a listing on a column grid in a proportional face, as Bera Sans's 1.45 em lines)"""
            return any(s.grid is not None for s in p.spans) and any(s.grid is not None for s in last.spans)
        if code:
            # Code block: indentation varies freely, lines follow at normal pitch - or at the
            # listing's own, when a scaled face sets its glyphs small on the text's baselines
            # (beramono scaled=0.8: 13.55 pt lines of 8.73 pt glyphs, 1.55 em; fontspec's
            # Scale=MatchLowercase DejaVu Sans Mono, 1.68 em: one box per line, its indentation
            # lost). A line starting right of the box, further than a listing indents, is another
            # column's (a \texttt in the column beside a listing's, 13.3 em right of its left
            # edge); within LISTING_INDENT_EM it is the listing's, indented past the lines so far
            # (a JSON object opening on '{', a label then instructions 8 spaces in: cut there,
            # the indentation lost).
            # A line starting left of the box within LISTING_INDENT_EM on the box's column grid
            # (`code_pitch`) is the listing's too, dedented: R's anova() header stands five
            # columns in, its rows from the listing's edge (generators-2).
            dedent = box_rect.x0 - LISTING_INDENT_EM * par.size <= par.rect.x0 < box_rect.x0 - 1.5 \
                and code_pitch([s for p in box + [par] for s in p.spans], par.rect.x0) is not None
            if not (dedent or box_rect.x0 - 1.5 <= par.rect.x0 < max(box_rect.x1, box_rect.x0 + LISTING_INDENT_EM * par.size)):
                return False
            if gap <= (1.5 if grid_code(par) else 1.35) * par.size or self.at_listing_pitch(par.size, gap):
                return True
            # Off a panel, a blank line in the listing: the gap whole steps of its pitch, nothing
            # between. An unshaded verbatim (pandoc's default style, a fancyvrb Verbatim) was cut at
            # each blank line, 27.10 pt = 2 x 13.55; two listings one under the other stand
            # their \topsep apart, pandoc's 20.33 pt, 1.5 steps (generators-5).
            if abs(par.size - last.size) > 0.05 * par.size or not self.listing_steps(par.size, gap):
                return False
            between = Rect(min(box_rect.x0, par.rect.x0), last.last.baseline + 0.5, max(box_rect.x1, par.rect.x1),
                           par.first.baseline - 0.5)
            return not any(l.text.strip() and between.x0 < l.rect.x1 and l.rect.x0 < between.x1
                           and between.y0 < l.baseline < between.y1 for l in self.all_lines) \
                and not any(b.rect.intersects(between) for b in blockers)
        if par.align == "center":
            if abs(par.rect.cx - box_rect.cx) > 2:
                return False
        elif par.bullet and reads_rtl(par.first) and all(reads_rtl(p.first) for p in box):
            # (right to left: a nested item's bullet ends left of its parent's words' start - their
            # right end - but not much further, and the list keeps to its right edge)
            x = max(par.rect.x1, par.bullet["bbox"][2])
            if not (min(p.first.x1 for p in box) - 2 * par.size <= x <= box_rect.x1 + 1.5):
                return False
            if not (par.rect.x0 < box_rect.x1 and box_rect.x0 < par.rect.x1):
                return False
        else:
            # A nested item's bullet starts after its parent's text start, but not much further.
            x = min(par.rect.x0, par.bullet["bbox"][0]) if par.bullet else par.rect.x0
            tabbed = par.first.tab is not None and any(abs(p.first.tab.rect.x0 - par.first.tab.rect.x0) <= 0.6
                                                        for p in box if p.first.tab is not None)
            # (a number of more digits, right-aligned with the list's: numbers_flush; any wider
            # label ending where a sibling's does, its words where theirs start: labels_flush)
            flush = any(numbers_flush(p.bullet, par.bullet) or labels_flush(p, par) for p in box)
            # (or the item of a label too wide for the list's label column, which starts left of
            # the column, beside the list's tabbed items: `over_wide_label`)
            tabbed = tabbed or any(over_wide_label(par.first, p.first) or over_wide_label(p.first, par.first) for p in box)
            # (or the text of the item just above, starting under its words after its tab: a wrap
            # nothing beside a \column{0.6\textwidth} said was one, 'descent' under 'SGD<TAB>
            # stochastic gradient', is that item's line, no box of its own; hunt academic-6)
            tabbed = tabbed or not par.bullet and par.first.tab is None and last.first.tab is not None \
                and abs(par.x0 - last.first.tab.rect.x0) <= 1.5
            if not tabbed and not flush and not (box_rect.x0 - 1.5 <= x <= max(p.x0 for p in box) + 2 * par.size):
                return False
            if not (par.rect.x0 < box_rect.x1 and box_rect.x0 < par.rect.x1):
                return False
        between = Rect(box_rect.x0, last.last.baseline + 0.1, box_rect.x1, par.first.baseline - par.size)
        return not any(b.rect.intersects(between) for b in blockers)

    def listing_steps(self, size: float, gap: float) -> bool:
        """Is `gap` one, two or three steps of a listing's pitch (`at_listing_pitch`, of code of
        `size`): its lines, with one or two blank lines between?"""
        return any(self.at_listing_pitch(size, gap / k) for k in (1, 2, 3))

    def at_listing_pitch(self, size: float, gap: float) -> bool:
        """Is `gap`, at most LISTING_PITCH_EM, the step between a code line of `size` and the
        next one under it twice or more on the page, this gap's own among them (a listing's
        \\baselineskip)? Two listings one under the other stand further apart (the \\topsep
        between them), and a step seen once is only this gap's own."""
        if gap > LISTING_PITCH_EM * size:
            return False
        code = sorted((l for l in self.all_lines if l.bullet is None and l.content and abs(l.size - size) <= 0.5
                       and is_code(l.content)), key=lambda l: l.baseline)
        steps = 0
        for i, a in enumerate(code):
            b = next((b for b in code[i + 1:] if b.baseline > a.baseline + 0.5 * a.size
                      and b.rect.x0 < a.rect.x1 and a.rect.x0 < b.rect.x1), None)
            if b is not None and abs(b.baseline - a.baseline - gap) <= LISTING_PITCH_SLACK:
                steps += 1
        return steps >= 2

    def printed_over(self, par: Paragraph) -> bool:
        """Whether a word of the paragraph covers a word of a line not its own (`prints_over`)."""
        mine = [s for s in par.spans if overprint_word(s)]
        return any(prints_over(a, b) for line in self.all_lines if all(line is not l for l in par.lines)
                   for b in line.spans if overprint_word(b) for a in mine)

    def spells_title(self, box: list[Paragraph]) -> bool:
        """Whether the box's first paragraphs spell the document's title whole (`doc_title`,
        beamer's "Title - Subtitle", nothing but separators between them): the title page's
        title, which `mark_title_page` makes the slide's title. Past it the box takes only the
        rest of the title as shown (`title_tail`). With no subtitle the author stood 35.3 pt
        under 08_serif's 14.35 pt title, within `joins_box`'s 2.6 em of the larger size (37.3 pt),
        and the title placeholder read 'Serif Deck | Tester' (hunt audit2-3). (Measured in the
        smaller size, author and institute part too: 01_basic's subtitle placeholder lost its
        author.)"""
        wanted = " ".join(self.doc_title.casefold().split())
        if len(wanted) < 3:
            return False
        at = 0
        for p in box:
            if not any(c.isalnum() for c in wanted[at:]):
                return True
            text = " ".join(" ".join(l.text for l in p.lines).casefold().split())
            k = wanted.find(text, at) if text else -1
            if k < 0 or any(c.isalnum() for c in wanted[at:k]):
                return False
            at = k + len(text)
        return not any(c.isalnum() for c in wanted[at:])

    @staticmethod
    def title_tail(box: list[Paragraph], par: Paragraph, native: list[Paragraph]) -> bool:
        """Whether `par`, under a box spelling the title whole, is the rest of the title as shown,
        a line the metadata leaves out (`\\texorpdfstring{\\\\ \\small Lecture 3 of the course}{}`),
        no larger than the title. Either set as the box opens (its words' colours, families,
        weights and slants all among those of the first paragraph's: the title's #3333b3), where
        beamer sets the author in its own colour (black under 08_serif's #3333b3 title); or, in
        any look (`{\\small\\color{gray} ...}`, codereview18), at the title's own line pitch, within
        TITLE_TAIL_EM of the title's size under it (17.9 pt under the 14.35 pt title, at
        \\\\[2ex] 24.7 pt), nearer it than the next paragraph under it is to it (the author 35.4
        pt down). An author stands TITLE_TAIL_EM or more under the title (35.3 pt, 2.46 em, in
        08_serif), or nearer what follows (its institute) than the title."""
        if par.size > box[0].size + 0.1:
            return False

        def looks(p: Paragraph) -> set[tuple[str, str, bool, bool]]:
            return {(s.color.lower(), s.info.family, s.info.bold, s.info.italic) for s in p.spans if s.text.strip()}
        mine = looks(par)
        if mine and mine <= looks(box[0]):
            return True
        above = par.first.baseline - box[-1].last.baseline
        under = [p.first.baseline - par.last.baseline for p in native
                 if p.first.baseline > par.last.baseline + 0.5 * par.size
                 and p.rect.x0 < par.rect.x1 and par.rect.x0 < p.rect.x1]
        return 0 < above <= TITLE_TAIL_EM * box[0].size and bool(under) and above < min(under)

    def build_boxes(self, paragraphs: list[Paragraph]) -> list[list[Paragraph]]:
        native = [p for p in paragraphs if p.reason is None]
        blockers = [p for p in paragraphs if p.reason is not None]
        boxes: list[list[Paragraph]] = []
        for par in sorted(native, key=lambda p: (p.first.baseline, p.x0)):
            for box in reversed(boxes):
                if (not self.spells_title(box) or self.title_tail(box, par, native)) and \
                        self.joins_box(box, par, blockers):
                    box.append(par)
                    break
            else:
                boxes.append([par])
        for box in boxes:
            if len(box) > 1 and all(is_code(p.spans) and not p.bullet for p in box):
                for p in box:
                    p.align = "left"  # (a listing keeps its columns from its left edge)
        for box in boxes:
            # (a right-to-left list nests leftwards: its level is how far its bullet's right
            # edge stands in from the list's)
            rtl = all(reads_rtl(p.first) for p in box)

            def start(b: LineBullet) -> float:
                if rtl:
                    return -Rect.of(b["bbox"]).x1
                # (a right-aligned number of more digits stands where its list's shorter ones
                # start, as a glyph item beside them does: numbers_flush)
                if b["kind"] == "number":
                    return max(q.bullet["bbox"][0] for q in box if q.bullet is not None and numbers_flush(q.bullet, b))
                if b["kind"] == "icon":
                    # (an icon within the width of another item's mark is on its level: beamer
                    # centres its bibliography icons, the book's 14 pt from x 28, the article's 9 pt
                    # from 31, and \item[\faTimes] right-aligns its label under \item[\faCheck]'s -
                    # by their left edges, those items nested under the others)
                    r = Rect.of(b["bbox"])
                    return min(q.bullet["bbox"][0] for q in box if q.bullet is not None
                               and q.bullet["bbox"][0] - 0.5 <= r.x0 and r.x1 <= q.bullet["bbox"][2] + 0.5)
                return b["bbox"][0]
            xs = sorted({round(start(p.bullet), 0) for p in box if p.bullet})
            levels: list[float] = []
            for x in xs:
                if not levels or x - levels[-1] > 2:
                    levels.append(x)
            for p in box:
                if p.bullet:
                    bx = start(p.bullet)
                    p.level = min(range(len(levels)), key=lambda i: abs(levels[i] - bx))
        return boxes

    def text_element(self, box: list[Paragraph], element_id: str) -> TextElement:
        """A text box of paragraphs, as deck.json says it. (An icon bullet is no bullet here:
        `PageClassifier.classify` makes it a picture of the item.)"""
        rect = union_all([p.rect for p in box] + [Rect.of(b["bbox"]) for b in (p.bullet for p in box) if b])
        code = all(is_code(p.spans) and not p.bullet for p in box)
        pitch =code_pitch([s for p in box for s in p.spans], rect.x0) if code else None

        def unbalanced(p: Paragraph) -> bool:
            """Centred (or right-aligned) lines broken where a greedy wrap would not break, or
            nearly would (TeX balances them, or they were broken by hand): no box width
            reproduces the breaks reliably, so they become soft breaks. So do lines broken
            where the room they are centred in would have taken the next word: a title page's
            \\institute or \\date broken with \\\\ (Slides re-wrapped them mid-affiliation). So
            do a centred paragraph's lines next to a break that was no wrap (`centred_break`):
            a \\\\-broken poem's first line is short enough for the next word, a break, but its
            next ones are each too long for theirs beside the widest (194 + 29 pt over 216): a
            wrap at a measure only a margin could refute, and a page of centred text has none of
            its own. Joined by spaces, its last three lines ran on in Slides."""
            if p.align == "left" or len(p.lines) < 2 or not all(l.content for l in p.lines):
                return False
            if p.align == "center" and (id(p.first) in self.centred_cuts or id(p.last) in self.centred_cuts):
                return True
            widest = max(l.x1 - l.x0 for l in p.lines)
            room = max(widest + 0.5 * p.size, self.free_width(p) - 0.5 * p.size)
            return any(a.x1 - a.x0 + 0.2 * p.size + first_word_width(b.content[0], False) <= room
                       for a, b in zip(p.lines, p.lines[1:]))
        runs = [self.runs_reaching(p, code_indent(p, rect.x0, pitch) if code else "", unbalanced(p), pitch,
                                   self.edge_reach(p)) for p in box]
        columns = wide_columns([s for p in box for s in p.spans], pitch) if pitch else None
        if columns is not None:  # (listings' columns=fixed: Roboto Mono sized to the columns)
            runs = [on_columns(r, columns) for r in runs]
        # (said only where it is known, on a left-aligned wrapped paragraph: line_starts)
        starts = [line_starts(p.lines, r) if p.align == "left" and not code and not p.direction else None
                  for p, r in zip(box, runs)]

        def paragraph(p: Paragraph, r: list[Run], s: list[int] | None) -> ParagraphJson:
            direction = p.direction
            return {
                "align": p.align, "level": p.level, "bullet": ir_bullet(p.bullet), "size": round(p.size, 2),
                # Said only where it is true, as `deck_ir` says it of a deck that is read
                # back: a left-to-right paragraph is every deck this project had until now.
                **({"direction": direction} if direction else {}),
                # (as `deck_ir` reads Slides' JUSTIFIED: a left paragraph, justified)
                **({"justified": True} if p.justified else {}),
                # (a first line set in by \parindent starts at lines[0].x0, emit indents it)
                "text_x0": round(p.x0 - p.indent, 2),
                "tab_x0": round(p.first.tab.rect.x0, 2) if p.first.tab else None,
                "lines": [{"baseline": round(l.baseline, 2), "x0": round(l.x0, 2), "x1": round(l.x1, 2)}
                          for l in p.lines],
                # Right edge a wrapped line could grow to before TeX would have pulled up the
                # next line's first word: a text box narrower than this wraps the same way.
                # (as a width from the paragraph's left edge, so centred lines count too; the next
                # word up to where Slides may break it, after a hyphen: 'Санкт-' of
                # 'Санкт-Петербургский' was pulled up, r3_scripts_ruxe s1)
                "wrap_limit": round(min(l.x0 for l in p.lines) + min(a.x1 - a.x0 + 0.25 * p.size + line_word_width(b, True)
                                                                     for a, b in zip(p.lines, p.lines[1:])), 2)
                              if len(p.lines) > 1 and all(l.content for l in p.lines) else None,
                **({"line_starts": s} if s else {}),
                "runs": r,
            }
        return {
            "id": element_id, "kind": "text", "role": box[0].role, "bbox": rect.as_list(),
            "panel": self.panel_of(rect),
            "paragraphs": [paragraph(p, r, s) for p, r, s in zip(box, runs, starts)],
            "code": code,
            # (a symbol font's glyph is the box's only as a glyph bullet: ICON_BULLET_GLYPHS)
            # (once each: a bullet and its leader are pieces of one span, `leader_item`)
            "spans": list(dict.fromkeys(
                s.id for p in box for l in p.lines for s in l.spans
                if (s.info.family != "icon" or (l.bullet is not None and l.bullet["kind"] == "glyph" and s in l.bullet_spans))
                and not s.drawn and not any(s in h for k in p.lines for h in k.holes))),
            # Fraction bars now written as text, underlines and highlight boxes now text
            # styles: they leave the background with the glyphs.
            "strokes": [f[0].as_list() for p in box for l in p.lines for f in l.fractions] +
                       list({tuple(r.as_list()): r.as_list() for p in box for s in p.spans
                             for r in self.decor_rects.get(s.id, [])}.values()),
        }

    @staticmethod
    def runs(par: Paragraph, indent: str, soft_breaks: bool, pitch: float | None) -> list[Run]:
        """`runs_reaching` with no room for the wider gaps at inline code's edges (a layout text's
        runs: they stay as the PDF's words are)."""
        return ParagraphsMixin.runs_reaching(par, indent, soft_breaks, pitch, -math.inf)

    @staticmethod
    def runs_reaching(par: Paragraph, indent: str, soft_breaks: bool, pitch: float | None, reach: float) -> list[Run]:
        """`indent`: spaces a code line starts with (`code_indent`, else ""); `soft_breaks`: its
        lines keep their breaks (a title's); `pitch`: a code block's column pitch (`code_pitch`),
        which its spaces keep, else None; `reach`: how far right a line may run once the gaps at
        its inline code's edges are written as wide as the PDF's (`edge_reach`, `mono_edges`)."""
        runs: list[Run] = []
        prev: Span | None = None
        hole_x1 = 0.0
        script_at: ScriptStart | None = None  # (the script the runs end on: script_space)
        joins: set[int] = set()  # (where in the runs' text each line after the first starts: french_spaces)
        for li, line in enumerate(par.lines):
            if li:
                joins.add(sum(len(r["text"]) for r in runs))
            words = [s for s in line.content if s.text.strip()]
            gaps = [gap_between(a, b) / line.size for a, b in zip(words, words[1:])]
            # (a justified line's own word space, stretched; a \quad does not stretch)
            # (its last line keeps natural spaces)
            word_space = min(gaps) if par.justified and gaps and li < len(par.lines) - 1 else 0.33
            # (what a wider gap is measured against: wide_gap; none on a line TeX stretched)
            own_space = math.inf if par.justified and li < len(par.lines) - 1 else word_gap(gaps)
            widest = max(l.x1 for l in par.lines)
            widenings = 0  # (thick spaces this line gained: each needs its room, THICK_SPACE_EM)
            edged = 0.0  # (em this line gained at its inline code's edges: mono_edges)
            order = reading_order(line)
            # (not in code, whose spaces are columns)
            formulas: dict[int, int] = {} if pitch else formula_groups(line, max(l.x1 - l.x0 for l in par.lines))
            # (where the line has room for all its inline code's wider edges: mono_edges)
            edges = code_edges_width([s for s, _ in order if isinstance(s, Span) and s.info.family != "icon"], line.size)
            edges_fit = line.x1 + (edges * (0.5 if par.align == "center" else 1.0) + WIDE_ROOM_EM) * line.size <= reach
            accent = ""  # an accent at the end of a span, for the letter under it in the next one
            for si, (span, forced) in enumerate(order):
                if isinstance(span, str):  # (FRACTION_SLASH, the only string)
                    main = line.main
                    runs.append({"text": FRACTION_SLASH, "font": main.font, "family": family_of(main),
                                 "size": round(line.size, 2), "bold": False, "italic": False, "smallcaps": False,
                                 "color": main.color, "link": main.link, "script": None,
                                 "underline": False, "highlight": None})
                    script_at = None
                    continue
                hole = next((h for h in line.holes if span in h), None)
                if span.info.family == "icon" and hole is None:
                    continue  # symbol-font glyphs stay in the background picture
                if hole is not None:
                    if span is not min(hole, key=lambda s: s.rect.x0):
                        continue
                    # A gap as wide as the formula; emit fills it with no-break spaces.
                    extent = line.hole_rect(hole)
                    # (a big operator's limits are in its picture, and may be wider than its sign)
                    extent = union_all([extent] + [lim.rect for lim in line.limits
                                                   if extent.x0 - line.size <= lim.rect.cx <= extent.x1 + line.size])
                    x0, x1 = extent.x0, extent.x1
                    if prev is not None and runs:
                        gap = x0 - prev.rect.x1
                        if (si == 0 or gap > 0.15 * line.size) and not runs[-1]["text"].endswith(" "):
                            runs[-1]["text"] += " "
                        if si and gap >= max(0.9, word_space + 0.4) * line.size and not runs[-1].get("hole"):
                            # a \quad before the graphic keeps its em spaces, as between words
                            runs[-1]["text"] += EM_SPACE * max(1, round((gap - 0.33 * line.size) / line.size))
                    main = line.main
                    # What precedes the formula on its line, for emit to predict where Slides
                    # will actually leave the gap (substitute fonts are not exactly as wide).
                    before: list[BeforeWord] = [(round(s.rect.w, 2), s.font, family_of(s), s.info.bold, s.info.italic,
                               # math spacing is part of the span (" ≥"): Slides sets a plain space there
                               math_text(s.font, s.text)[0] if s.info.family == "math" else s.text, round(s.rect.x0, 2))
                              for s in line.content if s.rect.x1 <= x0 + 0.5 and s.info.family != "icon"
                              and not any(s in h for h in line.holes)]
                    after = [s.rect.x0 for s in line.content if s.rect.x0 >= x1 - 0.5 and s not in hole and s.info.family != "icon"]
                    runs.append({"text": " ", "font": main.font, "family": family_of(main),
                                 "size": round(line.size, 2), "bold": False, "italic": False, "smallcaps": False,
                                 # (a button or formula inside one \hyperlink goes where its glyphs do)
                                 "color": main.color, "link": common_link(hole), "script": None, "underline": False,
                                 # (the picture is cropped with HOLE_PAD on both sides: room for that too)
                                 "highlight": None, "hole": round(x1 - x0 + 2 * HOLE_PAD, 2), "hole_x0": round(x0, 2),
                                 "before": before, "next_x0": round(min(after), 2) if after else None})
                    prev, hole_x1, script_at = max(hole, key=lambda s: s.rect.x1), x1, None
                    continue
                text = span.text
                if prev is not None and runs and not runs[-1].get("hole") and text.strip() and \
                        span.rect.x0 < prev.rect.x1 - 0.2 and prev.rect.x0 < span.rect.x1 and \
                        (runs[-1]["text"][-1:], text.strip()[0]) in COMPOSED:
                    # a composed symbol's pieces in two fonts, overlapped (CMSY's ∼ over CMR's =)
                    tail = runs[-1]["text"]
                    runs[-1]["text"] = tail[:-1] + COMPOSED[(tail[-1], text.strip()[0])]
                    text = text.strip()[1:] + text[len(text.rstrip()):]
                    if not text.strip():
                        prev = max(prev, span, key=lambda s: s.rect.x1)
                        continue
                if text.strip() in ACCENTS and prev is not None and runs and not runs[-1].get("hole") and \
                        span.rect.x0 < prev.rect.x1 - 0.2 and prev.rect.x0 < span.rect.x1:
                    tail = runs[-1]["text"]  # over the letter before it
                    runs[-1]["text"] = tail[:-1] + with_accent(tail[-1], ACCENTS[text.strip()]) \
                        if tail[-1:].isalpha() else tail + ACCENTS[text.strip()]
                    continue
                if accent:
                    lead = len(text) - len(text.lstrip())
                    letter = with_accent(text[lead], accent) if text[lead:lead + 1].isalpha() else text[lead:lead + 1] + accent
                    text, accent = text[:lead] + letter + text[lead + 1:], ""
                body = text.rstrip()
                nxt = order[si + 1][0] if si + 1 < len(order) else None
                if len(body) >= 2 and body[-1] in ACCENTS and isinstance(nxt, Span) and nxt.rect.x0 < span.rect.x1 - 0.2:
                    # "Var(¯" then "X": PDFium reads \bar{X}'s bar with the text before the letter
                    text, accent = body[:-1] + text[len(body):], ACCENTS[body[-1]]
                if forced == "sub":  # denominator: follows the slash directly
                    pass
                elif prev is not None:
                    gap = 0.0
                    if si == 0:
                        tail = runs[-1]["text"]
                        if link_continues(prev, span, tail, text):
                            sep = ""  # a \url broken after its '/': one address, as its link says
                        elif len(tail) >= 2 and tail.endswith("-") and tail[-2].isalpha() and text[:1].islower() \
                                and not explicit_hyphen(tail):
                            runs[-1]["text"] = tail[:-1]  # TeX hyphenation at a line break
                            sep = ""
                        elif len(tail) >= 2 and tail.endswith(("-", "–", "—")) and not tail[-2].isspace() \
                                and text[:1].isalnum():
                            # a compound's hyphen or a range's dash: the words stay joined - but
                            # Slides breaks no line at a hyphen: a compound longer than every line
                            # TeX set it among keeps its break, or Slides cut it inside a word
                            # ("Datenschutz-Folgenabsch / ätzung" in a narrow column's heading)
                            longer = last_word_width(prev) + first_word_width(span, False) > \
                                max(l.x1 - l.x0 for l in par.lines) + 0.5
                            sep = chr(11) if par.role == "title" or soft_breaks or longer else ""
                        elif par.role == "title" or soft_breaks:
                            sep = chr(11)  # titles keep their line breaks (a soft break in Slides)
                        elif cjk(tail.rstrip()[-1:]) and cjk(text.lstrip()[:1]):
                            sep = ""  # Chinese and Japanese break lines between characters, no space
                        elif line_glue(tail.rstrip()[-1:], text.lstrip()[:1]) and tail == tail.rstrip() \
                                and text == text.lstrip():
                            # TeX broke the line at its glue between CJK and Latin text: written
                            # as it sets it unbroken (cjk_glue), in the Latin side's run
                            if cjk(tail[-1:]):
                                text = CJK_GLUE + text
                                sep = ""
                            else:
                                sep = CJK_GLUE
                        else:
                            sep = " "
                    elif span is line.tab and not pitch:
                        sep = "\t"
                    else:
                        # (after a hole, from the end of its graphic: a frame wider than its words)
                        gap = (span.rect.x0 - hole_x1) if runs[-1].get("hole") else gap_between(prev, span)
                        sep = " " if gap > 0.15 * line.size else ""
                        tail = runs[-1]["text"]
                        if not runs[-1].get("hole") and tail == tail.rstrip() and text == text.lstrip() and \
                                boundary(tail[-1:], text[:1]) and \
                                in_glue(gap / (span.size if cjk(tail[-1:]) else prev.size)):
                            # TeX's glue between CJK and Latin text (cjk_glue), in the Latin side's run
                            sep = CJK_GLUE
                            if cjk(tail[-1:]):
                                text, sep = CJK_GLUE + text, ""
                        mono =prev.info.family == "mono" and span.info.family == "mono" and span.text.strip()
                        if (mono or span is line.tab) and pitch and not runs[-1].get("hole") and not runs[-1]["script"]:
                            # (a diff's "+" before its code is no hanging label: spaces too)
                            # In a monospaced face every space is one advance (Roboto Mono: 0.600 em,
                            # an em space too), so a \quad is so many plain spaces, as in code_indent;
                            # em spaces there were half of CMTT's \quad each (text_fit, slide 18).
                            # In a code block the spaces are the columns between where the span
                            # before ends and this one starts (listings' columns=fixed sets
                            # tokens a few tenths of a column apart with no space between).
                            # Counted from where the span before ends, not from the block's edge:
                            # a face a little narrower than the grid (minted's LMMono10 italic
                            # comments at 0.525 em among LMMono8's 0.531) drifts a column over a
                            # line and lost a space ("devicesreadiness", "val =>console").
                            end = column_x0(prev) + len(prev.text) * pitch if prev.grid is not None else prev.rect.x1
                            runs[-1]["text"] += " " * max(0, round((column_x0(span) - end) / pitch))
                            sep = ""
                        elif sep and mono:
                            # (a one-letter span's own box is no measure of the advance)
                            advance = max(prev, span, key=lambda s: len(s.text))
                            sep = " " * max(1, round(gap / (advance.rect.w / max(1, len(advance.text)))))
                        elif gap >= max(0.9, word_space + 0.4) * line.size:
                            # \quad and wider (\and between authors): em spaces keep the gap
                            # (a \quad measures 0.999 em between the advance boxes; a justified
                            # line's own stretched spaces stay spaces)
                            sep += EM_SPACE * max(1, round((gap - 0.33 * line.size) / line.size))
                        elif sep == " " and not runs[-1].get("hole") and not pitch and \
                                wide_gap(gap / line.size, own_space) and prev.highlight is None and \
                                widens_after(prev, bool(runs[-1]["script"])) and \
                                span.highlight is None and (par.align == "center" or line.x1 + (
                                    THICK_SPACE_EM * (widenings + 1) + edged + WIDE_ROOM_EM) * line.size <= widest) and \
                                (id(prev) not in formulas or formulas.get(id(span)) != formulas[id(prev)]):
                            # a sentence's end, a script's or a formula letter's wider space: a
                            # thick space before it (in the run it goes into, below); not beside a
                            # \colorbox, whose padding is its no-break spaces (BOX_PAD)
                            widenings += 1
                            if runs[-1]["text"].endswith(" "):  # (the span before brought its space)
                                if not runs[-1]["script"]:
                                    runs[-1]["text"] = runs[-1]["text"][:-1] + widened(prev)
                            elif text.startswith(" "):  # (this one did)
                                text = widened(span)[:-1] + text
                            else:
                                into_next = bool(runs[-1]["script"]) or prev.size < 0.85 * span.size
                                sep = widened(span if into_next else prev)
                        elif sep == " " and edges_fit and not pitch and not math.isinf(own_space) and \
                                code_edge(prev, span) and not runs[-1].get("hole") and not runs[-1]["script"] and \
                                id(prev) not in formulas and id(span) not in formulas:
                            # Inline code's edge: TeX's word space there is the prose font's, which
                            # Slides' Lato space falls short of by 0.145 em (mono_edges) - thin spaces
                            # before the space, in the prose run, where the line has the room
                            fill = edge_fill(gap / line.size)
                            grows = THICK_SPACE_EM * widenings + edged + edge_width(fill)
                            if fill and line.x1 + (grows * (0.5 if par.align == "center" else 1.0) +
                                                   WIDE_ROOM_EM) * line.size <= reach:
                                edged += edge_width(fill)
                                if prev.info.family == "mono":  # (code, then prose: the space goes over)
                                    if runs[-1]["text"].endswith(" "):
                                        runs[-1]["text"] = runs[-1]["text"][:-1]
                                    text = fill + " " + text.lstrip(" ")
                                elif runs[-1]["text"].endswith(" "):  # (prose, then code)
                                    runs[-1]["text"] = runs[-1]["text"][:-1] + fill + " "
                                elif text.startswith(" "):  # (prose_spaces brings the code's space over)
                                    runs[-1]["text"] += fill
                                else:
                                    runs[-1]["text"] += fill + " "
                                sep = ""
                    hole_w = runs[-1].get("hole")
                    if si and sep == " " and hole_w:
                        # The space after a formula becomes part of its gap: TeX's space there
                        # is wider than a Slides space would be.
                        runs[-1]["hole"] = round(hole_w + gap, 2)
                        sep = ""
                        text = text.lstrip()
                    if sep and not runs[-1]["text"].endswith(" ") and not text.startswith(" "):
                        if runs[-1]["script"] or runs[-1].get("hole") or prev.size < 0.85 * span.size:
                            # keep the space out of the raised/lowered run and the gap, and out of
                            # smaller words (TeX's space after them is the surrounding text's)
                            text = sep + text
                        else:
                            runs[-1]["text"] += sep
                if runs and not runs[-1].get("hole") and runs[-1]["text"].rstrip().endswith(NEGATION) and text.strip():
                    # \not in one font, its relation in another (CMSY's slash, CMR's =): one ≠
                    tail = runs[-1]["text"].rstrip()
                    runs[-1]["text"] = tail[:-1] + runs[-1]["text"][len(tail):]
                    text = negate(NEGATION + text)
                if thin_span(span, line, par.lines):
                    text = re.sub(r"(?<=\S) (?=\S)", " ", text)  # "48 000 EUR" breaks nowhere
                outer = runs[-1] if runs and not runs[-1].get("hole") else None
                script = forced or script_of(span, line) or script_in_script(
                    span, prev, outer["script"] if outer else None, line)
                # Slides shrinks sub/superscripts itself: give them the line's size.
                size = prime_size(text, script, outer, script_size(span, line)) if script else span.size
                family, italic = family_of(span), span.info.italic
                pieces = [(text, italic)]
                if family == "math":
                    # Math fonts carry symbols and variables; show them in the text family -
                    # but CM's (Times', Palatino's) math letters are a serif italic among any words.
                    family = "serif" if serif_math_letters(span.font) else math_family(line, par)
                    pieces = math_pieces(span.font, text)
                tail = TRAILING_PUNCT.search(text) if span.decor_to is not None and family != "math" else None
                if script == "super" and not forced and unscripted_mark(text):
                    pieces, script, size, tail = [(raised_mark(text), False)], None, line.size, None
                if script is None and script_at is not None and script_at.line == li and not pitch and \
                        text[:1].strip() and runs and not runs[-1].get("hole") and runs[-1]["script"] and \
                        runs[-1]["text"][-1:].strip():
                    # a glyph right after a script stands as far from it as TeX set it (script_space)
                    runs[-1]["text"] += script_tail(runs, script_at, span.rect.x0 - script_at.x0)
                if tail:  # (its decoration ends before this punctuation: Span.decor_to)
                    pieces = [(text[:tail.start()], italic), (text[tail.start():], italic)]
                if id(span) in formulas:
                    # Inside a short inline formula: no line break (formula_groups).
                    glue = si > 0 and prev is not None and formulas.get(id(prev)) == formulas[id(span)] \
                        and bool(runs) and not runs[-1].get("hole")
                    if glue:
                        ahead = runs[-1]["text"]
                        runs[-1]["text"] = ahead.rstrip(" ") + NBSP * (len(ahead) - len(ahead.rstrip(" ")))
                    last = len(pieces) - 1
                    pieces = [(glued(t, glue if k == 0 else True, k < last), it) for k, (t, it) in enumerate(pieces)]
                added = 0  # (characters this span adds to the runs: where a script starts)
                for k, (text, italic) in enumerate(pieces):
                    plain = bool(tail) and k == 1
                    style: Run = {
                        "text": "", "font": span.font, "family": family,
                        "size": round(size, 2),
                        "bold": span.info.bold, "italic": italic, "smallcaps": span.info.smallcaps,
                        "color": span.color, "link": span.link, "script": script,
                        "underline": span.underline and not plain, "strike": span.strike and not plain,
                        "highlight": None if plain else span.highlight,
                    }
                    if span.grid is not None and family == "mono" and size > 0:
                        # code on a column grid in a proportional face: its Roboto Mono is sized
                        # to the grid's pitch, not to CMTT's 0.525 em (emit_metrics.mono_pitch)
                        style["pitch"] = round(span.grid[0] / size, 4)

                    def marks(r: Run) -> tuple[bool, bool, str | None]:
                        return r.get("underline", False), r.get("strike", False), r.get("highlight")

                    if runs and runs[-1]["text"].endswith(" ") and marks(runs[-1]) != marks(style) and any(marks(runs[-1])):
                        runs[-1]["text"] = runs[-1]["text"][:-1]  # an underline, strike or highlight ends at the word
                        if any(marks(style)):  # and the next one starts at its word: the space between is plain
                            plain_space: Run = {**runs[-1], "text": " ", "underline": False, "strike": False,
                                                "highlight": None}
                            runs.append(plain_space)
                        else:
                            text = " " + text
                    if style.get("highlight") and span.pad_left and k == 0:
                        lead = len(text) - len(text.lstrip(" "))
                        text = text[:lead] + BOX_PAD + text[lead:]
                    if style.get("highlight") and span.pad_right and k == len(pieces) - 1 - bool(tail):
                        text = text + BOX_PAD
                    if runs and not runs[-1].get("hole") and look(runs[-1]) == look(style):
                        runs[-1]["text"] += text
                    else:
                        runs.append(with_text(style, text))
                    added += len(text)
                if not script or forced:
                    script_at = None
                elif script_at is None or script_at.line != li:
                    script_at = ScriptStart(line=li, at=sum(len(r["text"]) for r in runs) - added, x0=span.rect.x0)
                prev = span
        french_spaces(runs, joins)
        prose_spaces(runs)
        thick_spaces(runs)
        if not indent:
            runs = [r for r in runs if r["text"]]
        if runs:
            runs[0]["text"] = indent + runs[0]["text"].lstrip()
            runs[-1]["text"] = runs[-1]["text"].rstrip()
        dots = leader_pitch(par.first) if len(par.lines) == 1 and len(runs) == 1 else None
        if dots is not None:
            # A leader alone: how far apart the PDF set its dots, which emit spaces Slides' dots
            # to (`FontMapper.leader_factor_of`), so the row is as long as the PDF's.
            runs[0]["pitch"] = dots
        return runs

    @staticmethod
    def display_pieces_apart(paragraphs: list[Paragraph]) -> list[Paragraph]:
        """A big delimiter or operator alone on a line is a piece of a display formula, never a
        line of a paragraph's words - whatever edge it happens to share with them (a \\left(
        ending under "The structural similarity is" continued that line right-aligned, and the
        paragraph, math now, became a picture of the words). It goes to a paragraph of its own."""
        out: list[Paragraph] = []

        def piece(l: Line) -> bool:
            return l.reason == "math" and bool(l.content) and all(big_glyph(s) for s in l.content)
        for par in paragraphs:
            pieces = [l for l in par.lines if piece(l)]
            if not pieces or len(pieces) == len(par.lines) or any(l.reason == "math" for l in par.lines if not piece(l)):
                out.append(par)
                continue
            rest = [l for l in par.lines if not piece(l)]
            out.append(replace(par, lines=rest, reason=None))
            out += [new_paragraph([l], align="left", reason="math") for l in pieces]
        return ParagraphsMixin.wrapped_formulas_apart(out)

    @staticmethod
    def wrapped_formulas_apart(paragraphs: list[Paragraph]) -> list[Paragraph]:
        """A paragraph's last line that is nothing but a formula hole (`wrapped_formula`: an
        item's "(O(√n))" TeX wrapped under its "Separator theorems") goes to a paragraph of its
        own, where TeX broke. In the item, Slides' wider words wrapped "theorems" onto the
        formula's line, and a paragraph holding a hole is not measured, so its box did not grow
        to keep them on one line: the formula's picture printed over "theorems" (r3_dense_v4 s3).
        Apart, the words are measured and the formula starts its own line, as in the PDF."""
        out: list[Paragraph] = []
        for par in paragraphs:
            last = par.lines[-1]
            words = [s for s in last.content if s.text.strip()]
            held = {id(s) for h in last.holes for s in h}
            if len(par.lines) < 2 or par.reason or not held or \
                    not all(id(s) in held or s.text.strip() in (",", ".", ";", ":") for s in words) or \
                    abs(last.x0 - par.lines[-2].x0) > 1.5 and abs(last.x0 - (par.lines[-2].tab.rect.x0 if par.lines[-2].tab else -1e9)) > 1.5:
                out.append(par)
                continue
            out.append(replace(par, lines=par.lines[:-1]))
            out.append(Paragraph(lines=[last], align=par.align, reason=None, role=par.role, level=par.level, indent=0.0,
                                 justified=False))
        return out
