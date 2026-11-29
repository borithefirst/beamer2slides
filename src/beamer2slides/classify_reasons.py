"""PageClassifier's line reasons: which lines are bullets, formulas, figure labels, chart ticks or
theme, and which stay text.
"""

import re
import statistics
import unicodedata

from .classify_model import (
    ACCENTS, Fraction, Line, Rect, Span, big_glyph, cluster_rects, extension_font, overlap, reads_rtl, small_image, union_all,
)
from .classify_text import (
    BULLET_GLYPHS, COMPOSED, DISPLAY_WORD_SHARE, ENUM_RE, FRAME_COUNTER_RE, ENUM_SEP_EM, EQ_NUMBER_RE, LABEL_SEP_EM, MATH_OPERATORS,
    OPERATOR_NAMES, NEGATION, WORD_RE, accent_beside, bullet_shape, cjk_sentence, footnote_mark, full_width, is_code,
    italic_word, label_columns, label_of, long_arrow_groups, math_content, missing_glyph_word, prose_share, script_of, unmeasured_symbols,
)
from .classify_figures import FiguresMixin
from .classify_lines import is_leader


# A limit under an operator name (`operator_name_limits`): centred on the name within this many
# ems of its formula's size ('θ∈Θ' 0.3 pt off \max's middle, 'M∈{0,1}E' 0.56 pt off \min's).
NAME_LIMIT_EM = 0.3
# TeX hangs a lower limit under its operator a kern of max(ξ10, ξ12 − h) below the operator's
# depth, h the limit's height (The TeXbook, rule 13a; ξ10 and ξ12 are the math extension font's
# bigopspacing2 and bigopspacing4, 0.167 and 0.6 em): its baseline drops the depth plus
# max(ξ10 + h, ξ12). Measured at 10.91 pt: 'n→∞' 6.54 pt under \lim (ξ12, 6.55), 'θ∈Θ' 7.36 under
# \max, 'x∈[0,1]' 9.92 under \sup (its p 2.1 deep), within `NAME_LIMIT_SLACK_EM`.
BIGOP_SPACING2_EM, BIGOP_SPACING4_EM = 0.167, 0.6
NAME_DEPTH_EM = 0.25  # (a name with a descender, \sup's p: CMSS's 0.19 em deep at most)
NAME_LIMIT_SLACK_EM = 0.05
PAINTED_SHARE = 0.25  # of a vector bullet's box: covered this much by small images, it is an icon's outline
PRESET_GLYPHS = set("▶►▸‣•●★⋆")  # glyphs with a close Slides bullet preset (see emit.bullet_preset)
# Symbol-font (pifont/Zapf Dingbats) item labels that a Slides bullet draws closely enough, by the
# bullet glyph emit knows them as (`emit_metrics.GLYPH_SHAPES`): \item[\ding{86}] is a native
# star bullet that moves with its item. (As a picture of the glyph beside the item, it stayed
# where the PDF drew it while Slides set the item's lines at other heights, beside the wrong line:
# real_africa-remote-sens-30 slides 39 and 41.) Filled stars of any point count are Slides' star;
# arrowheads its triangle; outlined or other dingbats (✓, ☞, ❄) stay pictures.
ICON_BULLET_GLYPHS: dict[str, str] = {ch: glyph for chars, glyph in (
    ("★✦✴✵✶✷✸✹", "★"), ("▶►➢➣➤", "▶"), ("●", "●"), ("■", "■"), ("❏❐❑❒", "□"), ("◆❖", "◆")) for ch in chars}
LABEL_GLYPHS = BULLET_GLYPHS | set("+✗✘→⇒—♦◆⋄")
# A caption's label: "Figure:", "Figure 3:", "Fig. 2.", "Table IV:" (beamer's caption templates).
CAPTION_RE = re.compile(r"^\S+\.?(\s+[\dIVXivx]+(\.\d+)*)?\s*[:.](\s|$)")
RELATIONS = set("=<>≤≥≈≠≡∼≃≅∝⇒⇔→")
# A tick label that is a number, or several touching ("1,0001,0501,100"; "10%", "−0.5").
TICK_NUMBER_RE = re.compile(r"[-−+]?\d[\d.,−%]*")
# \labelsep is a length of the body's size, not the item's (5.45 pt: 0.46 em of a \large item,
# 0.38 em of a \Large one), so above the body ENUM_SEP_EM counts in body ems; but always more
# than a word space of the line itself (CM's 0.333 em, a date's 0.331 measured): a title page's
# \today at 10.9 pt, in a deck whose body came out as its 6 pt footline, became "28.<TAB>November".
ENUM_OVER_SPACE_EM = 0.36
# The longest foot (in ems of the body size) a vertical rule may end on and stay a bare rule:
# algorithm2e's vlined block line ends on a 5.5 pt foot (0.5 em at 10.91 pt).
RULE_FOOT_EM = 0.6


def bare_rule(r: Rect, graphics: list[Rect], body: float) -> bool:
    """A region that is a bare vertical rule, labelling no words (`assign_reasons`): 4 pt wide or
    less and 25 pt tall or more, or one such upright stroke and a foot of at most RULE_FOOT_EM
    drawn from its bottom end and nothing else of the page's `graphics` in it: an L.
    algorithm2e's vlined (0.4 pt upright, 5.5 pt foot) made a region 5.7 pt wide, no bare
    rule, so every short statement within 0.8 em of it was its label, chained down the block,
    and the whole algorithm one picture. (A y-axis's ticks are several short strokes, and the
    x-axis of an L of axes is longer than an em.)"""
    if r.w <= 4 and r.h >= 25:
        return True
    if r.h < 25 or r.w > RULE_FOOT_EM * body + 1.2:
        return False
    members = [g for g in graphics if r.contains_rect(g, tol=0.01)]
    uprights = [m for m in members if m.w <= 1.2 and m.h >= 25]
    feet = [m for m in members if m.h <= 1.2 and m.w <= RULE_FOOT_EM * body]
    return len(members) == 2 and len(uprights) == 1 and len(feet) == 1 and \
        abs(feet[0].cy - uprights[0].y1) <= 1 and abs(feet[0].x0 - uprights[0].x0) <= 1


def drawn_mark(line: Line) -> Rect | None:
    """The graphic a line took as its bullet (`detect_bullet`): the small box or circle its number
    is drawn on, a vector ball or square, a vector icon; None for a glyph or image bullet."""
    b = line.bullet
    if b is None:
        return None
    if b["kind"] == "icon" or (b["kind"] == "number" or b["kind"] == "shape") and b.get("patch"):
        return Rect.of(b["bbox"])
    return None


def stacked_pieces(spans: list[Span], line: Line) -> list[list[Span]]:
    """Glyphs of a formula set one over the other that Slides' runs would set side by side, as
    groups for holes (`math_kind`): a mark 0.3 em or more off the line's baseline over a glyph
    standing on it, overlapping it by half the narrower one or more (\\overset{!}{=}'s "!",
    \\stackrel{\\text{def}}{=}'s "def", \\doteq's dot: 0.57 em over the =), and a lone combining
    mark with what it lies over (CMMI's \\vec arrow, U+20D7, set before its v). Not a spacing
    accent (compose_accents makes x̄, â of it), TeX's \\not slash or pieces that compose (≠, ∉):
    those are one character of the line's runs."""
    size = line.size

    def overlap_x(a: Span, b: Span) -> float:
        return min(a.rect.x1, b.rect.x1) - max(a.rect.x0, b.rect.x0)

    groups: list[list[Span]] = []
    for m in spans:
        t = m.text.strip()
        if not t or t[:1] in ACCENTS or t[-1:] in ACCENTS or NEGATION in t or m.rect.w <= 0:
            continue
        combining = all(unicodedata.combining(c) for c in t)
        raised = abs(m.baseline - line.baseline) >= 0.3 * size
        if not (combining or raised):
            continue
        for n in spans:
            u = n.text.strip()
            if n is m or not u or n.rect.w <= 0 or abs(n.baseline - line.baseline) > 0.1 * size or \
                    {(t[-1:], u[:1]), (u[-1:], t[:1])} & COMPOSED.keys():
                continue
            if overlap_x(m, n) >= 0.5 * min(m.rect.w, n.rect.w):
                groups.append(sorted([m, n], key=spans.index))  # (in reading order: x0 ties)
    return groups


class ReasonsMixin(FiguresMixin):
    """Methods of classify.PageClassifier; the state they share is `classify_state.PageState`."""

    def inside_figure_share(self, line: Line) -> float:
        """Share of the line's characters whose span centre lies in a figure region. A list
        whose number sits in a drawn box has one character inside, not the whole line. An
        ornament of the header or footer band (`band_ornament`) is no figure here either, as it
        labels nothing in the label pass: a frame number on a TikZ circle in the footline (a
        12.2 pt disc at y 254.3 of 272.1, the '2' at its centre) was the circle's label, under
        PICTURE_MIN_PT, and left in the background on every frame (hunt templates-6)."""
        total = sum(len(s.text.strip()) for s in line.spans) or 1
        regions = [reg for reg in self.regions if not self.band_ornament(reg)]
        inside = sum(len(s.text.strip()) for s in line.spans
                     if any(reg.expand(1).contains(s.rect.cx, s.rect.cy) for reg in regions))
        return inside / total

    def frame_counter(self, line: Line) -> bool:
        """The frame's own number in the header or footer band, at most the body's size: "3",
        "3 / 9" (`FRAME_COUNTER_RE`), its first number the page's label, which beamer makes the
        frame number. A \\footnotesize number on a footline badge (8.97 pt of a 10.91 pt body,
        over the 0.7 the band's theme test asks) was body text, or the badge's figure label.
        (The body size is rounded: 10.9 for a 10.91 pt \\normalsize counter.) Nothing but the
        theme's small words stands right over or under it (within 1.5 of its size, across its
        width): a table pushed to the page foot on frame 5 had its cell '5' (y0 237 of 272, 2 pt
        under the '12' of the row above) taken for the counter, and the table fell apart. (Not
        its row: a footline's date beside a "1 / 1" was as large as a one-slide deck's body.)"""
        text = line.text.strip()
        number = re.search(r"\d+", text)
        if not ((line.rect.y1 <= 0.13 * self.H or line.rect.y0 >= 0.87 * self.H) and line.size <= self.body + 0.05
                and number is not None and FRAME_COUNTER_RE.match(text) is not None
                and number.group() == self.raw["label"].strip()):
            return False
        return not any(o is not line and o.text.strip() and min(o.rect.x1, line.rect.x1) > max(o.rect.x0, line.rect.x0)
                       and max(o.rect.y0 - line.rect.y1, line.rect.y0 - o.rect.y1) <= 1.5 * line.size
                       and o.size > 0.7 * self.body and not all(s.id in self.furniture for s in o.spans if s.text.strip())
                       for o in self.all_lines)

    def prose_under_graphic(self, line: Line) -> bool:
        """A line of prose that a graphic is drawn over (a tikzmark arrow crossing it, a
        callout's pointer), not a label inside a figure: words reach out of every figure region."""
        words = [s for s in line.spans if sum(ch.isalpha() for ch in s.text) >= 2]
        outside = [s for s in words if not any(reg.expand(1).contains(s.rect.cx, s.rect.cy) for reg in self.regions)]
        return len(words) >= 2 and len(outside) >= 1

    def icon_only(self, line: Line) -> bool:
        """A line of inline icon glyphs alone after at most one span opening it (its bullet or
        number), each icon's figure region holding nothing but icons: `\\item \\faStar` with no
        words, which `icon_item` makes an item if `detect_bullet` finds its bullet."""
        words = [s for s in line.spans if s.text.strip()]
        icons = [s for s in words if s.info.family == "icon"]
        rest = [s for s in words if s.info.family != "icon"]
        if not icons or len(rest) > 1 or any(o.rect.x0 > s.rect.x0 for o in rest for s in icons) or \
                any(max(s.rect.w, s.rect.h) > 1.6 * line.size for s in icons):
            return False
        glyphs = [s.rect for s in self.spans_by_id.values() if s.info.family == "icon"]
        return all(any(g.contains_rect(o, tol=0.5) for g in glyphs)
                   for r in self.regions if any(r.intersects(s.rect) for s in icons)
                   for o in self.graphics if r.contains_rect(o, tol=0.5))

    def icon_item(self, line: Line, figure: bool) -> None:
        """An `icon_only` line `detect_bullet` found a bullet for is a list item whose words are
        its icons, each a hole; with none it is the figure its icons' regions make it, if its
        characters made it one (`figure`).
        (Madrid's `\\item \\faStar` is the icon alone beside its ball, the plain theme's a ▶ and
        the icon, an enumerate's \\faCheck a number on its ball and the icon: all three a figure
        by their characters, under PICTURE_MIN_PT and so left in the background, the item and its
        bullet lost from the text. The plain enumerate's "3." outnumbers its icon: the item was
        written, its ✓ left in the background, "unsure".)
        The bullet is a mark set before the icons - a glyph, a number, a ball - never an icon of
        theirs: a free row of icons (a centred `\\faGithub\\quad \\faTwitter` contact row, three
        `\\faArrowRight` under a list) has its first icon as detect_bullet's icon bullet, and was
        made a bulleted box holding the others as a hole."""
        icons = [s for s in line.spans if s.text.strip() and s.info.family == "icon" and s not in line.bullet_spans]
        if line.bullet is None or not icons or line.bullet["kind"] == "icon" or \
                any(s.info.family == "icon" for s in line.bullet_spans) or \
                any(s.text.strip() and s not in line.bullet_spans and s not in icons for s in line.spans):
            if figure:
                line.bullet, line.tab, line.reason = None, None, "figure"
                line.bullet_spans.clear()
                line.holes.clear()
            return
        line.add_holes([[s] for s in icons if not any(s in h for h in line.holes)])

    def detect_bullet(self, line: Line) -> None:
        if reads_rtl(line):
            self.detect_rtl_bullet(line)
            return
        spans = line.spans
        if len(spans) < 2:
            first = None
        else:
            first, nxt = spans[0], spans[1]
            gap = nxt.rect.x0 - first.rect.x1
            token = first.text.strip()
            on_ball = any(ir.contains(first.rect.cx, first.rect.cy) for _, ir in self.small_images)
            # (the word space after an icon may open the next span: extract reads a gap of
            # JOIN_GAP to WORD_GAP em as a space, and the change of font puts it before the
            # words. \faExclamationTriangle advances 1.17 em, leaving 0.28 em before "Risks":
            # " Risks" started at the icon's edge, gap 0, and the title became a picture of tofu)
            icon_apart = gap >= 0.25 * line.size or nxt.text[:1] == " " and abs(gap) <= 0.5
            # (an item opening on an inline icon in a ball theme, \item \faWind\ Air jet, has its
            # ball 4.7 pt left of the icon: the ball is its bullet and the icon a hole in its words.
            # Taken as the bullet, the icon left the balls in the background beside items that had
            # none: Madrid, thesis talks. The icon is the hole here: an icon with Unicode, \faCheck's
            # ✓ or \faStar's ⋆, is no tofu for math_kind and graphic_holes leaves a box opening its
            # line to detect_bullet as a list number, so the ✓ stayed in the background, "unsure",
            # the item's words written over it)
            if first.info.family == "icon" and (self.image_bullet(line) or self.vector_bullet(line)):
                line.add_holes([[first]])
                return
            if first.info.family == "icon" and icon_apart and max(first.rect.w, first.rect.h) <= 1.6 * line.size \
                    and token in ICON_BULLET_GLYPHS:
                line.bullet = {"kind": "glyph", "text": ICON_BULLET_GLYPHS[token], "color": first.color,
                               "bbox": first.rect.as_list(), "label": label_of([first])}
                line.bullet_spans = [first]
                return
            if first.info.family == "icon" and icon_apart and max(first.rect.w, first.rect.h) <= 1.6 * line.size:
                # \item[\ding{43}]: no Slides glyph, and the font's glyph stays in the background.
                # classify turns it into a picture grouped with the item text.
                line.bullet = {"kind": "icon", "text": "", "bbox": first.rect.as_list(), "spans": [first.id]}
                line.bullet_spans, line.tab = [first], None
                return
            # (a number or letter set off by a word space only is a label beside another one
            # whose item text starts where this line's does: "1. Foo" typed over "2. Bar")
            # (a lone \large or \Large item lost its number: ENUM_OVER_SPACE_EM)
            sep = max(ENUM_SEP_EM * min(line.size, self.body), ENUM_OVER_SPACE_EM * line.size)
            enumerated = bool(ENUM_RE.match(token)) and gap >= 0.25 * line.size and (
                gap >= sep or self.enumerated_beside(line, nxt))
            lettered = enumerated and not any(ch.isdigit() for ch in token)  # a) (b) iv.
            # A dash followed by a word space opens an attribution ("--- Richard Thaler") or a
            # line of dialogue; an \item[--] label is set off by \labelsep, wider than a space.
            dash = token in ("—", "–") and gap < LABEL_SEP_EM * line.size
            mark = footnote_mark(first, nxt) and not on_ball
            if gap >= 0.25 * line.size and ((token in LABEL_GLYPHS - PRESET_GLYPHS) or lettered) and not on_ball \
                    and not dash and not mark:
                # \item[--], \item[\checkmark]: Slides has no such bullet preset. The glyph stays
                # literal text, and a tab reaches the item text (hanging indent).
                line.tab = nxt
                return
            # (a bullet glyph opening a leader stands right against its dots: `leader_item`)
            apart = gap >= 0.25 * line.size or token in BULLET_GLYPHS and is_leader(nxt.text)
            if apart and (token in BULLET_GLYPHS or enumerated) and not on_ball and not dash and not mark:
                if token in BULLET_GLYPHS:
                    line.bullet = {"kind": "glyph", "text": token, "color": first.color, "bbox": first.rect.as_list(),
                                   "label": label_of([first])}
                else:
                    line.bullet = {"kind": "number", "text": token, "color": first.color, "bbox": first.rect.as_list(),
                                   "label": label_of([first])}
                line.bullet_spans = [first]
                return
            # Numbers drawn on a small box or circle (e.g. Bergen's enumerate): the box is
            # patched out of the background and replaced by a native numbered bullet.
            if gap >= 0.25 * line.size and re.fullmatch(r"[0-9]{1,3}|[a-zA-Z]|[ivxl]{1,5}|[IVXL]{1,5}", token):
                for g in self.graphics:
                    if g.w <= 1.6 * line.size and g.h <= 1.6 * line.size and g.contains(first.rect.cx, first.rect.cy):
                        line.bullet = {"kind": "number", "text": token, "color": first.color,
                                       "bbox": g.as_list(), "patch": True, "label": label_of([first])}
                        line.bullet_spans = [first]
                        return
        if not self.image_bullet(line):
            self.vector_bullet(line)

    def image_bullet(self, line: Line) -> bool:
        """`detect_bullet`'s ball image: sets the line's bullet and says so when one is found."""
        spans = line.spans
        # Image bullets (ball themes): a small image just left of the text, level with its
        # x-height. Numbered balls draw the digit as a small text span on top of the image.
        for im, ir in self.small_images:
            # A block shadow's corner piece may just graze a ball at the bottom of a block.
            if not 0.8 <= ir.w / max(ir.h, 0.01) <= 1.25 or \
                    any(o is not im and max(orr.w, orr.h) <= 20 and (overlap(orr, ir) > 0.2 * ir.w * ir.h or ir.contains_rect(orr, tol=0.5))
                        for o, orr in self.small_images):
                continue  # icons (beamer's bibliography article, composite images): kept as pictures
            on_image = [s for s in spans if ir.expand(0.5).contains(s.rect.cx, s.rect.cy)]
            rest = [s for s in spans if s not in on_image]
            if not rest:
                continue
            x0 = min(s.rect.x0 for s in rest)
            if ir.x1 <= x0 + 0.5 and x0 - ir.x1 <= 1.5 * line.size and \
                    line.baseline - 0.9 * line.size <= ir.cy <= line.baseline + 0.1 * line.size:
                # A label on the ball (1, (a), iv.): literal_list_numbers centres it on the ball picture.
                token = "".join(s.text.strip() for s in sorted(on_image, key=lambda s: s.rect.x0))
                line.bullet = {"kind": "image", "image": im["id"], "text": token, "bbox": ir.as_list(),
                               "label": label_of(on_image)}
                line.bullet_spans = on_image
                return True
        return False

    def vector_bullet(self, line: Line) -> bool:
        """`detect_bullet`'s vector bullet: sets the line's bullet and says so when one is found."""
        spans = line.spans
        # Vector bullets (shaded balls, squares drawn as paths): a small, roughly square
        # graphic just left of the text at x-height (Bergen hangs subitem squares 1.8 em out).
        x0 = min(s.rect.x0 for s in spans)
        for g in self.graphics:
            if 0.25 * line.size <= g.w <= 1.3 * line.size and 0.25 * line.size <= g.h <= 1.6 * line.size \
                    and 0.5 <= g.w / g.h <= 2.0 \
                    and g.x1 <= x0 + 0.5 and x0 - g.x1 <= 2.0 * line.size \
                    and line.baseline - 0.9 * line.size <= g.cy <= line.baseline + 0.1 * line.size \
                    and self.stands_alone(g, spans[0].rect):
                look = bullet_shape(self.graphic_paths.get(tuple(g.as_list())))
                # (a mark with parts drawn inside it - a globe's meridians in its disc - is no glyph;
                # nor one painted over pictures: beamer's book bibliography icon is a stroked outline,
                # 12.3 x 9.5 pt, round its cover and pages, two images of 14 x 10 and 8 x 4 pt - read
                # as a grey circle bullet, its icon picture beside it)
                if "shape" in look and "color" in look and \
                        not any(g.contains_rect(o, tol=0.5) and not o.contains_rect(g, tol=0.5) for o in self.graphics if o is not g) and \
                        not any(overlap(ir, g) > PAINTED_SHARE * g.w * g.h for _, ir in self.small_images):
                    line.bullet = {"kind": "shape", "text": "", "bbox": g.as_list(), "patch": True,
                                   "shape": look["shape"], "color": look["color"]}
                else:  # no Slides glyph looks like it (beamer's bibliography icon): a picture
                    icon = union_all([g] + [ir for _, ir in self.small_images if ir.intersects(g)])
                    line.bullet = {"kind": "icon", "text": "", "bbox": icon.as_list(), "spans": []}
                return True
        return False

    def enumerated_beside(self, line: Line, text: Span) -> bool:
        """Another line of this size opening on a list number or letter set off by a word space or
        more, its words starting where `text` starts: a list typed by hand, its labels set off by
        TeX's spaces, not by \\labelsep."""
        for o in self.all_lines:
            if o is line or o.reason is not None or len(o.spans) < 2 or abs(o.size - line.size) > 0.5 or \
                    not ENUM_RE.match(o.spans[0].text.strip()):
                continue
            if o.spans[1].rect.x0 - o.spans[0].rect.x1 >= 0.25 * o.size and abs(o.spans[1].rect.x0 - text.rect.x0) <= 1.0:
                return True
        return False

    def detect_rtl_bullet(self, line: Line) -> None:
        """`detect_bullet` for a line read right to left (a Hebrew or Arabic item): its bullet
        hangs right of its words, where the item starts - a glyph, a ball image (with its
        number drawn on it) or a vector ball - by the same measures mirrored. Nothing at the
        left end of such a line is a bullet: that is where its sentence ends. Left alone, the
        balls stayed in the background, the items of a list ran together, and two columns of
        them were taken for a table's cells."""
        spans = line.spans
        if len(spans) >= 2:
            last, prev = spans[-1], spans[-2]
            token = last.text.strip()
            on_ball = any(ir.contains(last.rect.cx, last.rect.cy) for _, ir in self.small_images)
            if last.rect.x0 - prev.rect.x1 >= 0.25 * line.size and token in BULLET_GLYPHS - {"–"} and not on_ball:
                line.bullet = {"kind": "glyph", "text": token, "color": last.color, "bbox": last.rect.as_list(),
                               "label": label_of([last])}
                line.bullet_spans = [last]
                return
        def level(r: Rect) -> bool:
            return line.baseline - 0.9 * line.size <= r.cy <= line.baseline + 0.1 * line.size
        # (a numbered ball comes out 11 or 12 pt as its image's box is rounded: one of 12 pt is no
        # small image, and was taken for a graphic around a word, a hole)
        balls = self.small_images + [(im, r) for im, r in ((im, Rect.of(im["bbox"])) for im in self.raw["images"])
                                     if not small_image(r, self.body) and max(r.w, r.h) <= 1.25 * line.size]
        for im, ir in balls:
            if not 0.8 <= ir.w / max(ir.h, 0.01) <= 1.25 or \
                    any(o is not im and max(orr.w, orr.h) <= 20 and (overlap(orr, ir) > 0.2 * ir.w * ir.h or ir.contains_rect(orr, tol=0.5))
                        for o, orr in self.small_images):
                continue
            on_image = [s for s in spans if ir.expand(0.5).contains(s.rect.cx, s.rect.cy)]
            rest = [s for s in spans if s not in on_image]
            if not rest:
                continue
            x1 = max(s.rect.x1 for s in rest)
            if ir.x0 >= x1 - 0.5 and ir.x0 - x1 <= 1.5 * line.size and level(ir):
                token = "".join(s.text.strip() for s in sorted(on_image, key=lambda s: s.rect.x0))
                line.bullet = {"kind": "image", "image": im["id"], "text": token, "bbox": ir.as_list(),
                               "label": label_of(on_image)}
                line.bullet_spans = on_image
                return
        x1 = max(s.rect.x1 for s in spans)
        for g in self.graphics:
            if 0.25 * line.size <= g.w <= 1.3 * line.size and 0.25 * line.size <= g.h <= 1.6 * line.size \
                    and 0.5 <= g.w / g.h <= 2.0 and g.x0 >= x1 - 0.5 and g.x0 - x1 <= 2.0 * line.size \
                    and level(g) and self.stands_alone(g, spans[-1].rect):
                look = bullet_shape(self.graphic_paths.get(tuple(g.as_list())))
                if "shape" in look and "color" in look and \
                        not any(g.contains_rect(o, tol=0.5) and not o.contains_rect(g, tol=0.5) for o in self.graphics if o is not g):
                    line.bullet = {"kind": "shape", "text": "", "bbox": g.as_list(), "patch": True,
                                   "shape": look["shape"], "color": look["color"]}
                else:
                    icon = union_all([g] + [ir for _, ir in self.small_images if ir.intersects(g)])
                    line.bullet = {"kind": "icon", "text": "", "bbox": icon.as_list(), "spans": []}
                return

    def stands_alone(self, g: Rect, word: Rect) -> bool:
        """A graphic that can be an item's bullet: nothing else is drawn at it but its own
        parts and what lies behind the whole item (a box around the list). A dot on a
        timeline's rail, a scatter mark whose label runs out of the plot frame, an arch of a
        logo drawn on its disc beside the wordmark: part of a drawing, which a native bullet
        patched out of the background broke. (A rail running over half the page is taken
        for theme decoration.)"""
        for o in self.graphics + self.decorations:
            if o is g or not o.intersects(g.expand(1.0)) or g.contains_rect(o, tol=0.5) or \
                    (o.contains_rect(g, tol=0.5) and o.contains_rect(word, tol=0.5)):
                continue
            return False
        return True

    @staticmethod
    def label_tabs(lines: list[Line]) -> None:
        """Any short label (\\item[\\textbf{Q:}]) ending where a neighbouring item's hanging label
        ends, with its text starting where that item's text does, hangs the same way."""
        tabbed = [(l, tab) for l in lines if (tab := l.tab) is not None and l.reason is None]
        for line in lines:
            if line.reason is not None or line.tab is not None or line.bullet or len(line.spans) < 2:
                continue
            label, text = line.spans[0], line.spans[1]
            if len(label.text.strip()) > 6 or text.rect.x0 - label.rect.x1 < LABEL_SEP_EM * line.size:
                continue
            for other, tab in tabbed:
                before = [s for s in other.spans if s.rect.x1 <= tab.rect.x0]
                if before and abs(other.baseline - line.baseline) <= 5 * line.size and abs(other.size - line.size) <= 0.5 \
                        and abs(tab.rect.x0 - text.rect.x0) <= 0.6 and abs(before[-1].rect.x1 - label.rect.x1) <= 0.6:
                    line.tab = text
                    break

    def continues_prose(self, line: Line) -> bool:
        """A short all-math line that is really the wrapped end of a text line above it
        (same left edge, one line pitch higher) - not a display equation."""
        for other in self.all_lines:
            if other is line or other.reason is not None:
                continue
            pitch = line.baseline - other.baseline
            # Any word of the line above may start the text column (theorem labels can hang left).
            aligned = any(abs(s.rect.x0 - line.rect.x0) <= 1.5 for s in other.spans)
            if 0 < pitch <= 1.4 * line.size and aligned and len(other.text.replace(" ", "")) >= 20:
                return True
        return False

    def in_prose_flow(self, line: Line) -> bool:
        """One of a paragraph's lines: a line of words of the same size a line pitch or two above
        or below starts where it starts. A display formula is set apart from its paragraph and
        centred (or indented), never flush with the words around it."""
        if line.bullet or line.tab is not None:
            return True
        size = line.size
        for o in self.all_lines:
            if o is line or not o.spans[0].horizontal or o.reason in ("theme", "figure", "rotated") or \
                    abs(o.size - size) > 0.2 * size:
                continue
            # (any of its words: an item's first line starts with its label, "4. Let ..."; such a
            # line is the paragraph's however few words its formulas leave it: "7) If g · s = g′ ·
            # s, then again g′g⁻¹ ∈ G_s = G_q([x]), so" is 0.33 prose once G_s is no word, and the
            # item's next line, "g · q([x]) = g′ · q([x]). And transitivity implies surjectivity.",
            # went into its picture, real_beamer-monodromy's PDF page 67)
            if 0.8 * size <= abs(o.baseline - line.baseline) <= 2.2 * size \
                    and any(abs(s.rect.x0 - line.x0) <= 1.5 for s in o.content) \
                    and (o.bullet is not None or prose_share(o.content) >= DISPLAY_WORD_SHARE):
                return True
        return False

    def same_formula(self, line: Line, maths: list[Line]) -> bool:
        """A piece of a display formula whose complex part is a math line: build_lines split
        it where a big operator hangs from its origin (off the baseline) or at a \\qquad.

        - Beside it on its row ("x⊤Lx =" | ∑ | "(xu − xv)2" | "for all x ∈ ℝn"): the row is where
          the math line's glyphs cover the line's x-height, not where its baseline is (a CMEX
          glyph's origin is well above the words'). A formula piece joins up to 4 em away; a few
          words ("#{eigenvalues of ...}") only right next to it, and only out of a paragraph's flow.
        - Under or over it, another row of the same display (align*'s "= 1 − 0.9332"): a formula
          line out of the flow, overlapping it across, no more than half a line apart."""
        size = line.size
        share = prose_share(math_content(line))
        names = WORD_RE.findall(line.text)
        formula = share < DISPLAY_WORD_SHARE and (line.inline_math or any(
            ch in MATH_OPERATORS for ch in line.text) or any(s.info.family == "math" for s in line.spans)
            or bool(names) and all(w in OPERATOR_NAMES for w in names))  # a lone "min" of a display
        short = len(names) <= 4
        few_words = line.inline_math and short
        # (the full stop a display ends on, right after a big delimiter that hangs from its
        # origin a line above)
        if line.text.strip() and set(line.text.replace(" ", "")) <= set(",.;:") and any(
                line.rect.x0 - size <= s.rect.x1 <= line.rect.x0 + 0.5 and abs(s.rect.cy - line.rect.cy) <= 2 * size
                for m in maths for s in m.spans if extension_font(s.font)) and not self.in_prose_flow(line):
            return True
        # (inside a big delimiter: a cases' rows start at its brace, however much they look like
        # a paragraph of two lines to each other; a matrix's rows at its bracket. A row of digits
        # in beamer's sans math is CMSS, no math font nor operator: bmatrix's "1 0 0" and "0 0 1",
        # pmatrix's "1 0", a cases' "0" stayed text while the row between them, the brackets and
        # "I3 =" were the display's picture)
        # (and a cases row of a value and words, "0 otherwise." a tab apart, its words where a
        # math row's second column starts: as one line of mostly prose it stayed text, and the
        # display, which a picture would have cut through, was left in the background)
        columns = [s.rect.x0 for m in maths for s in m.spans if s.rect.x0 > m.rect.x0 + 1.5]
        cased = len(names) <= 4 and any(abs(t.rect.x0 - x) <= 1.5 for t in line.spans[1:] for x in columns)
        if (share < DISPLAY_WORD_SHARE or cased) and any(
                s.rect.x1 - 0.5 <= line.rect.x0 <= s.rect.x1 + 0.5 * size and line.rect.y1 > s.rect.y0
                and line.rect.y0 < s.rect.y1 + 1.2 * s.size and s.rect.h >= 0.8 * size
                for m in maths for s in m.spans if big_glyph(s)):
            return True
        if not (formula or short):
            return False
        flow = None
        core = (line.baseline - 0.5 * size, line.baseline)
        for m in maths:
            gap = max(0.0, m.rect.x0 - line.rect.x1, line.rect.x0 - m.rect.x1)
            level = abs(m.baseline - line.baseline) <= 0.3 * size
            if level and line.inline_math and gap <= 4 * size:
                return True  # ("L(θ) =" left of its complex part, on one baseline)
            # (a big operator or delimiter's box is an em at its origin; its ink hangs another
            # em below: a display \left( \int of "‖f‖p = (∫ |f|^p dµ)^{1/p}")
            reach = max((s.rect.y1 + 1.2 * s.size for s in m.spans if extension_font(s.font)), default=m.rect.y1)
            on_row = level or min(max(m.rect.y1, reach), core[1]) - max(m.rect.y0, core[0]) >= 0.3 * size
            if on_row:
                # (words go on from the formula, "... #{eigenvalues of H ≤ E}", "... for all n";
                # words before it are the sentence leading into the display)
                if formula and gap <= 4 * size or few_words and line.rect.x0 >= m.rect.x1 - 1 and gap <= 1.0 * size:
                    flow = self.in_prose_flow(line) if flow is None else flow
                    if not flow:
                        return True
                continue
            across = min(m.rect.x1, line.rect.x1) - max(m.rect.x0, line.rect.x0)
            # (an align row set on its relation: under one, up to a line apart - align* opens
            # its rows up to 1.5 lines)
            aligned = formula and line.text.lstrip()[:1] in RELATIONS and any(
                abs(s.rect.x0 - line.rect.x0) <= 1.5 and s.text.lstrip()[:1] in RELATIONS for s in m.spans)
            # (a few words in a column of the display: a cases' "otherwise" - and words alone, no
            # math in them to make the line inline, in a column after its first: "otherwise." under
            # "if z < 1,". Not at the display's left edge: a block's title "Cheeger inequality"
            # starts where the formula flush with the block's body does)
            column = [s for s in m.spans if few_words or s.rect.x0 > m.rect.x0 + 1.5]
            if (formula and across >= 0.3 * min(line.rect.w, m.rect.w) or short and any(abs(s.rect.x0 - line.rect.x0) <= 1.5 for s in column)) \
                    and max(line.rect.y0 - m.rect.y1, m.rect.y0 - line.rect.y1) <= (1.0 if aligned else 0.5) * size:
                flow = self.in_prose_flow(line) if flow is None else flow
                if not flow:
                    return True
        return False

    def numbered_statement(self, line: Line) -> bool:
        """A numbered algorithm's or listing's statement: one of its line numbers
        (`split_line_numbers`) stands on the line's baseline, left of it. algorithm2e's
        linesnumbered sets its 7.97 pt numbers 2 em left of the statements, lines of their own
        (no tab label, as algpseudocode's "2:" is), and "i ← j − 1;" (4/6 italic letters and
        operators) went complex, the block's other statements with it, one picture."""
        return any(o.code_number and o.rect.x1 < line.x0 and abs(o.baseline - line.baseline) <= 0.3 * line.size
                   for o in self.all_lines)

    def wrapped_formula(self, line: Line) -> bool:
        """A paragraph's inline formula wrapped onto a line of its own ("(O(√n))" under an item's
        "Separator theorems"): no bullet or label of its own, one pitch below a line of words in
        its size, starting where that line's words start (the paragraph's left edge). A display
        formula is centred or indented, never flush with its paragraph. As a display, the item
        it ended became one picture, bullet and words included.

        Not a delimiter's piece alone (a matrix's upper parenthesis hangs on a line of its own
        under the "For the path P3 on three vertices," above it, and a word of that line started
        where it does: as the item's formula it became a hole, the parenthesis split from its
        lower half, r1_math_v1 s2), nor a line starting under a word inside the line above."""
        if line.bullet or line.tab is not None:
            return False
        if all(big_glyph(s) for s in line.content if s.text.strip()):
            return False
        size = line.size
        # (where the line's words start: its first, or the one after its hanging label)
        def starts(o: Line) -> list[float]:
            return [min((s.rect.x0 for s in o.content if s.text.strip()), default=o.rect.x0)] + \
                ([o.tab.rect.x0] if o.tab is not None else [])
        return any(o is not line and o.spans[0].horizontal and o.reason not in ("theme", "figure", "rotated", "math")
                   and abs(o.size - size) <= 0.2 * size
                   and 0.8 * size <= line.baseline - o.baseline <= 1.6 * size
                   and any(abs(x - line.x0) <= 1.5 for x in starts(o))
                   and prose_share(o.content) >= DISPLAY_WORD_SHARE for o in self.all_lines)

    def display_line(self, line: Line) -> bool:
        """A line that is a display formula: mostly formula (few words of prose, see prose_share)
        and set apart from any paragraph's flow."""
        return prose_share(math_content(line)) < DISPLAY_WORD_SHARE and not self.in_prose_flow(line)

    def simple_fraction(self, line: Line, bar: Rect) -> Fraction | None:
        """(bar, numerator spans, denominator spans) for a small inline fraction such as
        \\frac{1}{2}: short text directly above and below a short bar, no radical sign."""
        above = [s for s in line.content if s.rect.x0 >= bar.x0 - 1 and s.rect.x1 <= bar.x1 + 1
                 and s.rect.cy < bar.cy and s.size < 0.85 * line.size]
        below = [s for s in line.content if s.rect.x0 >= bar.x0 - 1 and s.rect.x1 <= bar.x1 + 1
                 and s.rect.cy > bar.cy and s.size < 0.85 * line.size]
        if not above or not below:
            return None
        if len("".join(s.text for s in above + below).replace(" ", "")) > 6:
            return None
        if any("√" in s.text for s in line.content if abs(s.rect.x1 - bar.x0) < 3):
            return None  # radical overbar

        def by_x(group: list[Span]) -> list[Span]:
            return sorted(group, key=lambda s: s.rect.x0)
        return bar, by_x(above), by_x(below)

    def line_bars(self, line: Line) -> list[Rect]:
        """Fraction bars and radical overbars at a line - not the overbar of a radical sign set in
        another line of words (a √ of the line below reaches up into this one; a sign alone on a
        line of its own is this line's, see formula holes)."""
        bars = [b for b in self.bars if b.expand(1).intersects(line.rect)]
        if not bars:  # (the signs are looked for over every line: only where a bar asks)
            return []
        size = line.size
        signs = [s for l in self.all_lines if l is not line and sum(o.size >= 0.8 * size for o in l.spans) >= 2
                 for s in l.spans if big_glyph(s) or "√" in s.text]
        return [b for b in bars if not any(
            abs(s.rect.x1 - b.x0) <= 1 and s.rect.y0 - 1 <= b.y0 <= s.rect.y1 for s in signs)]

    def formula_holes(self, line: Line, fractions: list[Fraction]) -> list[list[Span]]:
        """Complex formulas inside a line of prose, as groups of spans; [] if there are none or
        if the line is not mostly prose (a display equation stays one picture)."""
        spans = sorted(math_content(line), key=lambda s: s.rect.x0)
        size = line.size
        bars = self.line_bars(line)
        simple_bars = [f[0] for f in fractions]
        in_fraction = {id(s) for f in fractions for s in f[1] + f[2]}
        held = {id(s) for h in line.holes for s in h}

        def mathish(s: Span) -> bool:
            t = s.text.strip()
            return (s.info.family == "math" or bool(script_of(s, line)) or big_glyph(s)
                    or s.id in self.name_limits
                    or bool(t) and all(w in OPERATOR_NAMES for w in t.split())  # "lim sup" of a formula
                    or "�" in s.text or (s.info.italic and len(t) <= 2 and not italic_word(s, spans))
                    # (a text italic's letters with spaces between, "b N" of helvet's math: the
                    # formula went on past them, r2_fonts_helvet s3 held "− " in its hole and
                    # set " b N)" as words, gaps on both sides)
                    or (s.info.italic and bool(t) and all(len(w) == 1 and w.isalpha() for w in t.split()))
                    or any(b.expand(0.5).intersects(s.rect) and s.rect.cy > b.cy for b in bars)
                    or (bool(t) and all(ch in MATH_OPERATORS or ch in "()[]{}|∥,.;:'ˆ˜¯^0123456789 " for ch in t)))

        segments: list[list[Span]] = []
        for s in spans:
            if s.info.family == "icon":
                # An icon glyph is a hole of its own, never a formula's piece: "\faPhone\ +1 555
                # 0100" after "dana@example.org \quad" took the phone number (digits, mathish)
                # into one complex segment with the icon's tofu, the number a picture. Alone, the
                # icon is its own small hole and the number words.
                segments += [[s], []]
                continue
            if not mathish(s):
                segments.append([])
                continue
            if id(s) in held:
                # A span a hole holds already (`graphic_holes`) is a segment of its own: a beamer
                # button's 5.98 pt "Details", raised 2 pt, read as a superscript of "(1984)." 14 pt
                # (1.28 em) before it, the two one complex formula, and the citation went into the
                # button's picture.
                segments += [[s], []]
                continue
            if segments and segments[-1]:
                segments[-1].append(s)
            else:
                segments.append([s])
        segments = [seg for seg in segments if seg]
        icons = [seg for seg in segments if seg[0].info.family == "icon"]
        if icons and not bars and all(seg in icons or not any(
                s.info.family == "math" or script_of(s, line) or big_glyph(s) or "�" in s.text for s in seg)
                for seg in segments):
            # Icons among words and digits, no formula: the icons are the holes, whatever few
            # words the line has ("Tel. \faPhone\ +1 555 0100" holds one word, and as a display
            # it became one picture, its number with it).
            return icons
        # (operator names are the formula's: "ln Q = α + β Reform" has one word)
        # (a word missing a glyph its font lacks is a hole of the line, and a word of it still:
        # `missing_glyph_word`)
        words = [s.text.strip() for s in spans if (not any(s in seg for seg in segments) or missing_glyph_word(s))
                 and s.text.strip() not in OPERATOR_NAMES]
        prose_words = [w for w in WORD_RE.findall(" ".join(words)) if len(w) >= 3 and w not in OPERATOR_NAMES]
        if sum(sum(ch.isalpha() for ch in w) >= 2 for w in words) < 2 and sum(map(len, words)) < 8 and not (
                prose_words and self.in_prose_flow(line) and line.tab is None and not line.bullet) and \
                not self.wrapped_formula(line):
            # hardly any words ("f(x) = √x if x ≥ 0"): a display equation, one picture - but a
            # paragraph's line that is mostly formula ("Then / f ∈ L¹(µ) and ∫|fn − f| dµ → 0.")
            # keeps its words
            return []
        if self.display_line(line):
            return []  # a display with a few words in it (\text{for all}, "#{eigenvalues of ...}")

        def complex_segment(seg: list[Span]) -> bool:
            rect = union_all(s.rect for s in seg)
            if any(big_glyph(s) or s.id in self.name_limits or "�" in s.text or s.info.family == "icon"
                   for s in seg):
                return True
            if any(b.expand(1).intersects(rect) and not any(abs(b.x0 - sb.x0) < 0.1 and abs(b.y0 - sb.y0) < 0.1
                                                              for sb in simple_bars) for b in bars):
                return True
            if any(accent_beside(a, b) for a in seg for b in seg if a is not b):
                return True
            scripts = [s for s in seg if script_of(s, line) and id(s) not in in_fraction]
            if any(s.size < 0.6 * size or abs(s.baseline - line.baseline) > 0.6 * size for s in scripts):
                return True
            return any(a is not b and script_of(a, line) != script_of(b, line)
                       and a.rect.x0 < b.rect.x1 - 0.5 and b.rect.x0 < a.rect.x1 - 0.5 for a in scripts for b in scripts)

        holes: list[list[Span]] = []
        for seg in segments:
            if complex_segment(seg):
                # Trailing punctuation is prose again.
                while len(seg) > 1 and seg[-1].text.strip() in (",", ".", ";", ":"):
                    seg = seg[:-1]
                holes.append(seg)
        return holes

    def graphic_holes(self, line: Line) -> bool:
        """Words drawn in or on a small graphic in a line of prose (a TikZ circle or badge, a
        keycap, an \\fbox): the graphic would stay where the PDF has it while Slides sets the
        words at other widths, so words and graphic become one picture over a gap in the text,
        like a formula hole. True if the line got such holes."""
        size = line.size
        spans = [s for s in line.spans if s.text.strip()]
        if len(spans) < 3:
            return False
        if self._word_graphics is None:
            # (an \fbox's top and bottom rules look like a table of one line)
            frames = [f for f in (union_all(r.rect for r in g).expand(1) for g in self.table_rules) if f.h > 2.5 * self.body]
            # (a structural formula is one graphic, whatever its strokes: two set on lines one
            # above the other touch, and as one cluster neither was a formula)
            loose = [g for g in self.graphics if not any(f.contains_rect(g, tol=0.5) for f in self.formulas)]
            self._word_graphics = [c for c in cluster_rects(loose, gap=0.5)
                                   if not any(f.contains_rect(c, tol=0.5) for f in frames)] if loose else []
            self._word_graphics += self.formulas
        groups: list[tuple[list[Span], Rect]] = []
        for g in self._word_graphics:
            # (a structural formula set in the line, its bonds wider than its atoms and an atom
            # raised over them as tall as it needs: `chemical_bonds`)
            formula = any(g.contains_rect(f, tol=0.5) and f.contains_rect(g, tol=0.5) for f in self.formulas)
            if not formula and (g.h > 2.2 * size or not line.baseline - size <= g.cy <= line.baseline + 0.4 * size):
                continue
            touched = [s for s in spans if min(s.rect.x1, g.x1) - max(s.rect.x0, g.x0) > 0.3 * s.rect.w]
            if formula and not any(g.contains_rect(s.rect, tol=0.5) and abs(s.baseline - line.baseline) <= 0.3 * size
                                   for s in touched):
                continue  # (no atom of it on this line)
            # (a frame closed around its words may be wider: \framebox[2.5cm]; one hugging them
            # as wide as it needs, a \boxed formula over half the page: real_beamer-monodromy s12)
            held = union_all(s.rect for s in touched) if touched else None
            framed = held is not None and g.contains_rect(held, tol=0.5) and (g.w <= 0.5 * self.W or g.w <= held.w + size)
            if not touched or (g.w > sum(s.rect.w for s in touched) + 2 * size and not framed and not formula):
                continue  # nothing on it, or a rule or frame reaching well past the words
            if touched == (spans[-1:] if reads_rtl(line) else spans[:1]):
                continue  # a label on a box at the line start: a list number (detect_bullet)
            if self.cuts_words(g, spans):
                continue  # drawn over the line, not set in it (see overlay)
            groups.append((touched, g))
        # Glyphs set on top of each other on one baseline (\textcircled: a circle glyph over a
        # letter) would come apart as text. Not an accent over its letter, nor TeX's \not over
        # its relation (beamer's sans math sets \neq as CMSY's slash at the = of a CMSS span
        # " = 0.", 3.0 pt over it: the span went into a hole, "0." with it) or a symbol whose
        # pieces compose (\notin: CMMI's / over CMSY's ∈) - the line's runs join them (≠, ∉).
        for i, a in enumerate(spans):
            for b in spans[i + 1:]:
                ta, tb = a.text.strip(), b.text.strip()
                if not any(t[:1] in ACCENTS or t[-1:] in ACCENTS or NEGATION in (t[:1], t[-1:]) for t in (ta, tb)) and \
                        not {(ta[-1:], tb[:1]), (tb[-1:], ta[:1])} & COMPOSED.keys() and \
                        abs(a.baseline - b.baseline) <= 0.3 * size and \
                        min(a.rect.x1, b.rect.x1) - max(a.rect.x0, b.rect.x0) > 0.5 * min(a.rect.w, b.rect.w) > 0:
                    groups.append(([a, b], union_all([a.rect, b.rect])))
        outside = [s for s in spans if not any(s in t for t, _ in groups)]
        # Words of prose beside it, not spans: one span can carry the whole rest of the line ("by
        # Galois correspondence." after a framed formula stayed text beside a frame of PDF width).
        if not groups or sum(sum(ch.isalpha() for ch in w) >= 2 for s in outside for w in s.text.split()) < 2:
            return False
        line.hole_pads = [g for _, g in groups]
        line.add_holes([t for t, _ in groups])
        return True

    @staticmethod
    def cuts_words(g: Rect, spans: list[Span]) -> bool:
        """A graphic reaching into a word's letters: drawn over the text with TikZ's overlay
        (an emphasis ellipse wider than its word), where a box set in the line (\\fbox, a
        circled number) keeps clear of its neighbours."""
        return any(0.15 * s.rect.w < min(s.rect.x1, g.x1) - max(s.rect.x0, g.x0) < 0.85 * s.rect.w
                   and g.y0 < s.rect.y1 and s.rect.y0 < g.y1 for s in spans)

    def math_kind(self, line: Line) -> str | None:
        """None for plain text, 'inline' for math that Slides text can carry (symbols,
        single-level sub/superscripts), 'complex' for anything that must stay a picture."""
        spans = math_content(line)
        line_bars = self.line_bars(line)  # fractions, radicals
        fractions = [f for f in (self.simple_fraction(line, b) for b in line_bars) if f]
        if len(fractions) == len(line_bars):
            line.fractions = fractions  # all bars are simple a/b fractions: text can carry them
            bars = False
        else:
            bars = True
        in_fraction = {id(s) for _, num, den in fractions for s in num + den}
        scripts = [s for s in spans if script_of(s, line) and id(s) not in in_fraction]
        math_font = any(s.info.family == "math" for s in spans)
        chars = "".join(s.text for s in spans).replace(" ", "")
        mathy = sum(len(s.text.strip()) for s in spans
                    if s.info.italic and len(s.text.strip()) <= 2 and not italic_word(s, spans))
        mathy += sum(ch in MATH_OPERATORS for ch in chars)
        # (a display equation, not prose; nor code: '>>> a + b' is a REPL line, r2_code_v4 s6)
        formula_like = len(chars) > 0 and mathy / len(chars) >= 0.4 and not is_code(line.content)
        # (glyphs with no Unicode in what the line says: its icon bullet is no formula - an item
        # with a \faCheck bullet became one picture of its words, bullet included)
        tofu = "�" in chars
        # (an operator name with a limit set under it is a big operator: `name_limits`)
        limited = any(s.id in self.name_limits for s in spans)

        if not (math_font or scripts or bars or fractions or formula_like or tofu or limited):
            return None
        holes = self.formula_holes(line, fractions)
        if (holes or bars or unmeasured_symbols(spans)) and prose_share(spans) == 0.0 \
                and self.wrapped_formula(line):
            # A paragraph's formula wrapped onto a line of its own and not flat text ("h(G) =
            # min" then a picture of its limits and fraction, r1_math_v1 s6; "q₀ x₁ ··· xₙ ⊔"
            # with Slides' subscripts low and ⊔ from a fallback face, r1_math_v3 s6) is one
            # hole: its pieces set natively beside pictures of the rest came out in two faces
            # and at two sizes. It stays in its paragraph (wrapped_formula), as one picture.
            # Not when a word of prose follows it (", with β = 1 for the plain", r2_fonts_firamath
            # s3): the words stay text.
            return self.whole_hole(line, spans)
        if holes:
            # Prose with a few complex formulas: the words stay text, each formula becomes a
            # picture placed over a gap left in the text.
            line.add_holes(holes + long_arrow_groups(line.content))
            hole_ids = {id(s) for h in line.holes for s in h}
            line.fractions = [f for f in fractions if not any(id(s) in hole_ids for s in f[1] + f[2])]
            return "inline"
        if bars or tofu:
            return self.complex_or_item(line, spans)
        # (an item's or a labelled line's formula is no display: `\item $n = 10$`, algpseudocode's
        # "2: while lo ≤ hi do" - 4/5 and 5/12 mathy in beamer's italic sans math - went into one
        # picture with their bullets and numbers, a neighbour's item with them; nor a numbered
        # statement, `numbered_statement`, nor one of an unnumbered algorithm,
        # `pseudocode_statement`; its 2-D math still goes complex below, by its scripts, bars and
        # big operators)
        if formula_like and not (line.bullet or line.tab is not None or self.continues_prose(line)
                                 or self.wrapped_formula(line) or self.numbered_statement(line)
                                 or self.pseudocode_statement(line)):
            return "complex"
        if limited or any(big_glyph(s) for s in spans):
            return self.complex_or_item(line, spans)  # big operators, large delimiters
        if any(s.size < 0.6 * line.size or abs(s.baseline - line.baseline) > 0.6 * line.size for s in scripts):
            return self.complex_or_item(line, spans)  # second-level scripts, limits
        for a in scripts:
            for b in scripts:
                if a is not b and script_of(a, line) != script_of(b, line) and \
                        a.rect.x0 < b.rect.x1 - 0.5 and b.rect.x0 < a.rect.x1 - 0.5:
                    return self.complex_or_item(line, spans)  # sub and superscript stacked (a_1^2)
        # A long arrow in a line of text Slides carries ("x ∈ A ⟺ f(x) ∈ B", "O₂ ⟶ GFP*") is a
        # hole of its own: its picture keeps the PDF's length and the thick spaces around it.
        arrows = long_arrow_groups(line.content)
        if arrows:
            line.add_holes(arrows)
        if formula_like:
            # (an item's formula, let through above, with a mark stacked on a glyph: as runs
            # `\item $a \overset{!}{=} b$` read "a =! b", \doteq "c =. d", \vec{v} a lone arrow
            # before its v; the pieces are a hole, the bullet and the rest of the item text)
            line.add_holes(stacked_pieces(spans, line))
        return "inline"

    @staticmethod
    def whole_hole(line: Line, spans: list[Span]) -> str:
        """The line's formula `spans` as one hole (`math_kind`): its words, but for punctuation
        closing it, which is prose again."""
        whole = sorted((s for s in spans if s.text.strip()), key=lambda s: s.rect.x0)
        while len(whole) > 1 and whole[-1].text.strip() in (",", ".", ";", ":"):
            whole = whole[:-1]
        line.add_holes([whole])
        line.fractions = []
        return "inline"

    def complex_or_item(self, line: Line, spans: list[Span]) -> str:
        """`math_kind`'s answer for a line whose math Slides' runs cannot carry: a display, one
        picture - but a list item that is all formula (`\\item $\\operatorname{tr} A = \\sum
        \\lambda_i$`, enumerate's "1. tr(A) = ∑ⁿᵢ₌₁ λᵢ") is one hole after its bullet or number,
        as a paragraph's formula wrapped onto its own line is: as a display the item went into a
        picture with its bullet, and two numbered items with their numbers into one (the scripts
        and limits of its ∑ go into the hole's picture: `assign_reasons`' limits). An item with a
        bullet or number: a hanging label may be a display's own sign, "+ √n." a fraction's second
        term starting with a "+" set apart (`detect_bullet`'s LABEL_GLYPHS).

        Whatever words the item's formula holds: a line of prose with formulas in it got its holes
        before (`formula_holes`), so what reaches here is a formula with at most a few words, and
        an item is never a display. Judged by its words of prose, an item `\\item $\\int_0^1
        x^2\\,dx = \\frac13$` - beamer's sans math sets `dx` as the CMSSI10 word "dx", 0.2 of it
        prose - stayed a display between two ∑ items made holes: the list came apart, and its
        picture, touching their holes, was left in the background with its "2." in no element
        (math_pictures leaves a display tangled with native content there)."""
        if line.bullet and any(s.text.strip() for s in spans):
            return self.whole_hole(line, spans)
        return "complex"

    @staticmethod
    def limit_gap(g: Rect, owner: Line, l: Line) -> float | None:
        """How far `l` stands from the big operator in box `g` of the line `owner` if it is placed
        as a limit of it (`assign_reasons`): over or under the glyph, centred within half an em of
        it, a lower limit under the owner's scripts too (the glyph's box hangs high); None if not."""
        size = owner.size
        if not g.x0 - 0.5 * size <= l.rect.cx <= g.x1 + 0.5 * size:
            return None
        over = g.y0 - l.rect.y1
        under = l.rect.y0 - max(g.y1, owner.rect.y1)
        gaps = [abs(over)] if -size <= over <= 0.5 * size else []
        gaps += [abs(under)] if -size <= under <= 0.75 * size else []
        return min(gaps, default=None)

    @staticmethod
    def limit_rank(g: Span, owner: Line, l: Line) -> tuple[float, float] | None:
        """How well `l` fits as a limit of the big glyph `g` of `owner`, smaller better: how far
        its centre lies outside the glyph (TeX centres a limit on its operator), then its
        `limit_gap`; None if it is no limit of it. A \\prod's lower k (centre 0.3 pt off the
        glyph's) stood 3.6 pt under it and 0.1 pt over the \\biggr) of the next line, whose
        glyph it lay 1.8 pt right of: the nearer glyph took it into its hole's picture, and the
        product's hole lost its limit (codereview6 cmex2 s2)."""
        gap = ReasonsMixin.limit_gap(g.rect, owner, l)
        if gap is None:
            return None
        return max(0.0, abs(l.rect.cx - g.rect.cx) - 0.5 * g.rect.w), gap

    def operator_name_limits(self, lines: list[Line]) -> dict[str, Line]:
        """The limits set under operator names (`\\max_{\\theta \\in \\Theta}`, `\\arg\\min_{M \\in
        \\{0,1\\}^E}` in a display), by the id of the span holding the name (`name_limits`). A
        limit is a line of its own, smaller (under 0.85 of its formula's size, as a CMEX
        operator's), 24 characters at most, centred on the name within `NAME_LIMIT_EM` (TeX
        centres it) and under it as `limit_gap` places a big operator's, its baseline as far under
        the formula's as TeX hangs a limit of its height (`limit_drop`), on a line holding a formula
        (a math or italic letter). As text the limit was a loose line under the whole display
        ('θ⋆ = max L(θ).' over 'θ∈Θ', 7.97 pt, its baseline 0.67 em down; t1_uni's 'M∈{0,1}E'
        0.74 em under 'min', hunt templates r1_limits, t1_uni p5); a CMEX operator's limits are
        found in its hole (`assign_reasons`), but a name's line was text Slides could carry. A
        \\scriptsize 'ms' under a table's 'max' head, centred on it, stands 9.56 pt down, where TeX
        would hang a limit of its box's height 8.05 pt down at most; a \\footnotesize line under
        prose 0.87 em down, its box's limit 0.81 em."""
        out: dict[str, Line] = {}
        taken: set[int] = set()
        for host in lines:
            size = host.size
            if host.reason is not None or not any(
                    s.info.family == "math" or s.info.italic and len(s.text.strip()) <= 2 for s in host.content):
                continue
            # (each name's part of its span, "= max" being one; and two names a thin space apart,
            # \operatorname*{arg\,min}'s limit centred under both)
            names: list[tuple[Rect, Span]] = []
            for s in host.content:
                share = s.rect.w / max(len(s.text), 1)
                names += [(Rect(s.rect.x0 + share * m.start(), s.rect.y0, s.rect.x0 + share * m.end(), s.rect.y1), s)
                          for m in WORD_RE.finditer(s.text) if m.group() in OPERATOR_NAMES]
            names.sort(key=lambda n: n[0].x0)
            groups = [[n] for n in names] + [[a, b] for a, b in zip(names, names[1:]) if b[0].x0 - a[0].x1 <= 0.5 * size]
            found: list[tuple[float, float, int, Line]] = []
            for k, group in enumerate(groups):
                name = union_all(r for r, _ in group)
                deep = any(ch in "gjpqy" for _, sp in group for ch in sp.text)
                for l in lines:
                    if l is host or l.reason is not None or l.bullet or l.size >= 0.85 * size \
                            or len(l.text.replace(" ", "")) > 24 or abs(l.rect.cx - name.cx) > NAME_LIMIT_EM * size \
                            or not self.limit_drop(host, l, deep):
                        continue
                    gap = self.limit_gap(name, host, l)
                    if gap is not None:
                        found.append((abs(l.rect.cx - name.cx), gap, k, l))
            used: set[int] = set()
            for _, _, k, l in sorted(found, key=lambda f: f[:2]):
                spans = [s for _, s in groups[k]]
                if id(l) in taken or any(id(s) in used for s in spans):
                    continue
                taken.add(id(l))
                used |= {id(s) for s in spans}
                out |= {s.id: l for s in spans}
        return out

    @staticmethod
    def limit_drop(host: Line, l: Line, deep: bool) -> bool:
        """Whether `l` stands as far under `host`'s baseline as TeX hangs a lower limit of its
        height under an operator name of the host's size (rule 13a, `BIGOP_SPACING4_EM`): at least
        ξ12, at most the name's depth (`deep`: a descender in it) plus ξ10 and `l`'s box's height
        above its baseline (no less than its ink's)."""
        size, drop = host.size, l.baseline - host.baseline
        most = (NAME_DEPTH_EM * size if deep else 0.0) + \
            max(BIGOP_SPACING2_EM * size + l.baseline - l.rect.y0, BIGOP_SPACING4_EM * size)
        return (BIGOP_SPACING4_EM - NAME_LIMIT_SLACK_EM) * size <= drop <= most + NAME_LIMIT_SLACK_EM * size

    def assign_reasons(self, lines: list[Line]) -> None:
        self.all_lines = lines
        icon_lines: list[Line] = []  # (figures by their characters until detect_bullet says: icon_item)
        for line in lines:
            if not all(s.horizontal for s in line.spans):
                # (a turned icon of the deck's furniture is no turned text box: two of cgauss'
                # margin arrows, on every slide, were empty ones. Turned furniture words stay
                # turned text: rot90's band-furniture 'A.' opens its sidebar's author line, and
                # x_CustomPanel's turned 'ACME Research Lab' lies in its watermark's picture)
                furnished = bool(line.text.strip()) and all(s.id in self.furniture and s.info.family == "icon"
                                                            for s in line.spans if s.text.strip())
                line.reason = "theme" if furnished else "rotated"
            elif self.graphic_holes(line):
                pass  # prose with boxed or circled words
            elif self.inside_figure_share(line) >= 0.5 and not self.prose_under_graphic(line):
                if self.icon_only(line):
                    icon_lines.append(line)
                else:
                    line.reason = "figure"
            elif line.size <= 0.7 * self.body and (line.rect.y1 <= 0.13 * self.H or line.rect.y0 >= 0.87 * self.H):
                line.reason = "theme"
            elif self.frame_counter(line):
                line.reason = "theme"  # a per-slide footer text (classify.promote_theme_text)
            elif line.text.strip() and all(s.id in self.furniture for s in line.spans if s.text.strip()):
                line.reason = "theme"  # the deck's furniture (classify.furniture), whatever its size
            elif line.size < 0.78 * self.body and self.on_edge_artwork(line.rect):
                line.reason = "theme"  # sidebar navigation, header/footer info

        # Bullets first: a short list item next to its icon bullet is not a figure label.
        for line in lines:
            if line.reason is None:
                self.detect_bullet(line)
                if self.icon_only(line):
                    self.icon_item(line, any(line is o for o in icon_lines))
        self.label_tabs(lines)

        # Short labels next to figures (axis ticks, axis labels) belong to the figure, and so does
        # a row of widely spaced short pieces however long it is: an axis's tick labels
        # ("200  400  600  800  1,000"). Left as text, such a row turned the chart into an overlay
        # anchored to it, and emit moved and stretched the chart after Slides' words.
        # (An ornament of the header/footer band - a title's accent bar, navigation symbols -
        # becomes no picture, and a bare vertical rule - a column separator, a listing's frame,
        # a quote bar - labels no words, only numbers: a listing's line numbers go with its
        # gutter, a scale's with its axis, and they are no figure for the code beside them.)
        # (Nor is an icon a line took as its bullet - an inline \faUserPlus opening a heading - a
        # figure: the heading's words TeX wrapped under it went into the background as its label,
        # and the card's panel with them.)
        # (A photo - raster images with no drawing near, `raster_regions` - labels only words
        # printed on it: its own labels are its pixels. "Alice Smith" 5.05 pt under a headshot,
        # within 0.8 em, went into its picture, and "Lead" under that by the chain. pgfplots'
        # raster plot has drawn axes and keeps its tick labels, as a TikZ icon node its label.
        # Printed on it is with the line's middle on it: TeX sets a photo under a name a \lineskip
        # under its descenders, and "Alice Smith"'s font box ran 1.37 pt into the headshot under it
        # (baseline 98.46, photo top 99.46): the name went into the photo's picture.)
        # (Nor is the box or circle a list number is drawn on - Berlin's squares, [circle] - or a
        # vector ball: "Steps" 6.9 pt over the first square, under 0.8 em, went into the
        # background as its label, its list native beside it.)
        bullets = [s.rect for l in lines for s in l.bullet_spans if s.info.family == "icon"] + \
            [m for l in lines for m in [drawn_mark(l)] if m is not None]
        photos = [r for r in self.raster_regions if not self.band_ornament(r)]
        regions = [r for r in self.regions if not self.band_ornament(r)
                   and not any(b.contains_rect(r, tol=0.5) for b in bullets)
                   and not any(r is p for p in photos)] + \
            [l.rect for l in self.axis_label_column(lines)]
        bare = {id(r) for r in regions if bare_rule(r, self.graphics, self.body)}
        lone = {id(r) for r in regions if self.lone_icon(r, regions)}  # (labels nothing: `lone_icon`)
        joined: list[Line] = []
        changed = True
        while changed:
            changed = False
            for line in lines:
                if line.reason is not None or line.bullet or line.tab is not None or line.size > 1.15 * self.body or \
                        not (self.short_label(line.text) or self.tick_row(line)) or self.wrapped_end(line, lines):
                    continue
                words = [s for s in line.content if s.text.strip() and not TICK_NUMBER_RE.fullmatch(s.text.strip())]
                nearby = [reg for reg in regions if id(reg) not in lone and reg.distance(line.rect) <= 0.8 * line.size] + \
                    [p for p in photos if p.intersects(line.rect) and p.y0 <= line.rect.cy <= p.y1]
                if any(id(reg) not in bare for reg in nearby) or (nearby and not words):
                    line.reason = "figure"
                    if any(id(reg) not in bare for reg in nearby):
                        regions.append(line.rect)
                    joined.append(line)
                    changed = True
        self.release_stranded_labels(lines, joined)
        self.axis_titles(lines)
        self.release_held_captions(lines)

        self.name_limits = self.operator_name_limits(lines)
        for line in lines:
            if line.reason is None:
                kind = self.math_kind(line)
                if kind == "complex":
                    line.reason = "math"
                line.inline_math = kind == "inline"

        # The limits of a big operator in a line's formula hole (an inline \sum\limits, a
        # \displaystyle one) are lines of their own above and below the line: they go into that
        # hole's picture, or the lower one stayed text and the upper one in the background.
        # (a limit nearer another line's operator is that one's: a display \sum's upper "n" 0.85 pt
        # over its glyph, 3.6 pt under the \int item above it, went into the item's hole, whose
        # picture then blocked the display's and left that item in the background, ▶ and all)
        operators = [(s, o) for o in lines for s in o.spans if big_glyph(s)]
        for host in lines:
            size = host.size
            for g in (s for h in host.holes for s in h if big_glyph(s)):
                for l in lines:
                    if l is host or l.bullet or l.reason not in (None, "math") or l.size >= 0.85 * size or \
                            len(l.text.replace(" ", "")) > 24 or any(l in o.limits for o in lines):
                        continue
                    rank = self.limit_rank(g, host, l)
                    if rank is not None and not any(
                            o is not host and o is not l and (other := self.limit_rank(s, o, l)) is not None
                            and other < rank for s, o in operators):
                        l.reason = "math"
                        host.limits.append(l)
        # A radicand's piece on a line of its own under a hole's radical sign (the x of
        # $\sqrt{\tfrac{x}{y}}$ in STIX Two Math, 6 pt over its line's baseline): it lies under the
        # sign's overbar, inside the sign's height, and goes into the hole's picture. As text it
        # was a box of its own over the picture; a radical has no limits (`big_glyph`), and a CMEX
        # sign's piece is its limit already.
        for host in lines:
            size = host.size
            for g in (s for h in host.holes for s in h if "√" in s.text):
                for b in self.bars:
                    if abs(b.x0 - g.rect.x1) > 1 or not g.rect.y0 - 1 <= b.cy <= g.rect.y1:
                        continue
                    for l in lines:
                        if l is host or l.bullet or l.reason is not None or l.size >= 0.85 * size or \
                                len(l.text.replace(" ", "")) > 6 or any(l in o.limits for o in lines):
                            continue
                        if b.x0 - 1 <= l.rect.x0 and l.rect.x1 <= b.x1 + 1 and b.y0 < l.rect.cy and \
                                l.rect.y1 <= g.rect.y1 + 1:
                            l.reason = "math"
                            host.limits.append(l)
        # An operator name's limit (`name_limits`) is its hole's, as a CMEX operator's is, or a
        # piece of the display formula the name is in.
        for host in lines:
            for s in host.content:
                limit = self.name_limits.get(s.id)
                if limit is None or limit.reason not in (None, "math") or any(limit in o.limits for o in lines):
                    continue
                if any(s in h for h in host.holes):
                    limit.reason = "math"
                    host.limits.append(limit)
                elif host.reason == "math":
                    limit.reason = "math"
        # An \xrightarrow's or mhchem arrow's labels (120 °C over it, "in vacuo" under it) are
        # small lines of their own inside the arrow's length: its picture's, or they stayed text
        # printed over the formula Slides sets at other widths (r1_sci_v3 s3). A label between
        # two arrows is the nearer one's (r1_math_v2 s7: Lp over the third line's arrow is also
        # just under the second's). So are those of an arrow in a display formula, which is one
        # picture: as words they stayed text and the formula under them was left in the
        # background, the labels movable without their arrows (real_beamer-derived-cat s7).
        near: dict[int, tuple[float, Line, Line]] = {}
        for host in lines:
            size, held = host.size, {id(s) for h in host.holes for s in h}
            for g in long_arrow_groups(host.content):
                if host.reason != "math" and not any(id(s) in held for s in g):
                    continue
                arrow = union_all(s.rect for s in g)
                for l in lines:
                    if l is host or l.bullet or l.reason not in (None, "math") or l.size >= 0.85 * size or \
                            len(l.text.replace(" ", "")) > 24 or any(l in o.limits for o in lines):
                        continue
                    if arrow.x0 - 0.3 * size <= l.rect.x0 and l.rect.x1 <= arrow.x1 + 0.3 * size and (
                            -0.5 * size <= arrow.y0 - l.rect.y1 <= 0.5 * size or
                            -0.5 * size <= l.rect.y0 - arrow.y1 <= 0.5 * size):
                        gap = abs(l.rect.cy - arrow.cy)
                        if id(l) not in near or gap < near[id(l)][0]:
                            near[id(l)] = (gap, l, host)
        for _, l, host in near.values():
            l.reason = "math"
            host.limits.append(l)
        self.stacked_marks(lines)

        # Pieces of display math: limits, equation numbers, small italic fragments next to math.
        changed = True
        while changed:
            changed = False
            maths = [l for l in lines if l.reason == "math"]
            for line in lines:
                if line.reason is not None or line.bullet:
                    continue
                txt = line.text.replace(" ", "")
                # Big operators (CMEX) reach further than their glyph boxes: limits sit below them.
                touching = any(m.rect.expand(1.0 * max(m.size, line.size)
                                         if any(big_glyph(s) for s in m.spans)
                                         else 0.6 * line.size).intersects(line.rect) for m in maths)
                # Numerator or denominator: a short line right at a fraction bar next to a display
                # formula (a fraction inside prose stays with its line, see formula_holes).
                # (a line of words beside the bar vetoes: the fraction is inline, in its prose -
                # words in the next column at the bar's height do not)
                fraction_part = len(txt) <= 6 and any(
                    b.x0 - 1 <= line.rect.cx <= b.x1 + 1 and min(abs(line.rect.y1 - b.y0), abs(line.rect.y0 - b.y1)) <= 0.6 * line.size
                    and any(m.rect.expand(line.size).intersects(b) for m in maths)
                    and not any(o.reason != "math" and len(o.text.split()) >= 3 and o.rect.y0 - 1 <= b.y0 <= o.rect.y1 + 1
                                and o.rect.x0 - line.size <= b.x1 and b.x0 <= o.rect.x1 + line.size
                                for o in lines)
                    for b in self.bars)
                small = line.size < 0.9 * self.body or all(s.info.italic for s in line.content)
                eqno = EQ_NUMBER_RE.match(txt) and any(abs(m.baseline - line.baseline) <= 3 for m in maths)
                # A big operator's limits, however long ("{u,v}∈E", "|y−x|=1"): small, right under
                # or over the operator's glyph.
                limit = small and len(txt) <= 24 and any(
                    g.rect.x0 - 0.5 * line.size <= line.rect.cx <= g.rect.x1 + 0.5 * line.size
                    and max(line.rect.y0 - m.rect.y1, m.rect.y0 - line.rect.y1) <= 1.0 * max(m.size, line.size)
                    for m in maths for g in m.spans if big_glyph(g))
                if (touching and small and len(txt) <= 6) or eqno or limit or self.same_formula(line, maths) or fraction_part:
                    line.reason = "math"
                    line.inline_math = False
                    line.holes = []
                    changed = True

    @staticmethod
    def stacked_marks(lines: list[Line]) -> None:
        """A mark stacked over a relation (\\stackrel{\\text{iid}}{\\sim}, \\overset{!}{=}, \\doteq's
        dot, \\stackrel{\\text{def}}{=}) is a line of its own, its baseline 0.57 em over the
        relation's: as text it was a stray box ("iid", "!", ".", "def") off its formula, and the
        item read "Xn ∼ P", "c = d". The relation's span and the mark go into a hole of the
        relation's line, the mark as its limit (the span whole: sans math sets "= 0" as one, and
        the 0 goes into the picture with its relation). A mark is a few characters right over the
        relation glyph (the span's first, an em wide at most), 0.3 to 1 em above its baseline:
        a line of the paragraph above stands 1.2 em over it. It is set in script size (CMSS8 over
        CMSS10, 0.73 em) or is a lone punctuation glyph (\\doteq's dot, CMMI10 at the line's size):
        a bold "Idea" pulled 0.64 em over the "⇒" opening the next line (\\\\[-0.6em]) is its
        own words, and as a mark it and the arrow became a picture, "follows from the above." an
        item with no label."""
        for host in lines:
            if host.reason is not None:
                continue
            size = host.size
            for r in host.content:
                if r.text.strip()[:1] not in RELATIONS:
                    continue
                x0, x1 = r.rect.x0, min(r.rect.x1, r.rect.x0 + 1.2 * size)
                for l in lines:
                    mark = l.text.replace(" ", "")
                    if l is host or l.reason is not None or l.bullet or l.tab is not None or l.size > 1.05 * size or \
                            len(mark) > 6 or any(l in o.limits for o in lines):
                        continue
                    if l.size > 0.85 * size and not (len(mark) == 1 and unicodedata.category(mark)[:1] == "P"):
                        continue  # (words at the line's size: a heading pulled close over it)
                    if x0 - 0.2 * size <= l.rect.cx <= x1 + 0.2 * size and l.rect.w <= x1 - x0 + size and \
                            0.3 * size <= host.baseline - l.baseline <= 1.0 * size:
                        l.reason = "math"
                        host.limits.append(l)
                        host.add_holes([[r]])

    def axis_label_column(self, lines: list[Line]) -> list[Line]:
        """A bar chart's category labels on its y axis ("Carrier handover delayed at hub"):
        three or more lines set flush right against a plot, one above the other, ragged on the
        left - too long for a tick label, but as text boxes they re-wrapped in a wider font and
        grew over the next label, and a chart drawn at them became an overlay stretched after
        their words. A value printed inside the first bar that line building joined to its
        label ends the line inside the plot; the label still ends at the axis. A paragraph
        beside a figure starts its lines together."""
        def inside(s: Span) -> bool:
            return any(reg.expand(0.5).contains(s.rect.cx, s.rect.cy) for reg in self.regions)

        rows: list[tuple[Line, float, list[Rect]]] = []
        for line in lines:
            outside = [s for s in line.content if s.text.strip() and not inside(s)]
            if line.reason is not None or line.bullet or line.tab is not None or not outside or \
                    len(line.text.split()) > 8 or line.size > 1.15 * self.body:
                continue
            x1 = max(s.rect.x1 for s in outside)
            plot = [reg for reg in self.regions if x1 - 1 <= reg.x0 <= x1 + line.size and
                    reg.y0 - line.size <= line.rect.cy <= reg.y1 + line.size]
            if plot:
                rows.append((line, x1, plot))
        out: list[Line] = []
        self.column_bridges = []  # a label up to an em off its plot: what `figures` clusters by
        for line, x1, plot in rows:
            column = [(l, e) for l, e, _ in rows if abs(e - x1) <= 0.6]
            starts = [min(s.rect.x0 for s in l.content) for l, _ in column]
            # (short labels only - "Q1" "Q2" beside a timeline - are left to the tick-label rule)
            if len({round(l.baseline) for l, _ in column}) >= 3 and max(starts) - min(starts) >= 2 and \
                    any(len(l.text.replace(" ", "")) > 12 for l, _ in column):
                line.reason = "figure"
                out.append(line)
                self.column_bridges.append(union_all([line.rect] + plot))
        return out

    @staticmethod
    def short_label(text: str) -> bool:
        """Short enough for a figure's label: 12 columns, a full-width character two of them
        (`label_columns`: '月份', '损失' still label their axes), and no sentence's stop or comma
        ('可以看出模型没有过拟合。' is prose, `cjk_sentence`)."""
        return label_columns(text) <= 12 and not cjk_sentence(text)

    @staticmethod
    def tick_row(line: Line) -> bool:
        """Short pieces far more than a word space apart: tick labels. Three or more, most of
        them apart by 0.8 em (not all: centred ticks close up where a label is wider, "800
        1,000"); or four or more at one pitch, centre to centre, wider apart than a word space
        (month names, years: "Jan Feb Mar" sit half an em apart under their bars); or two a
        whole em apart (the part of a date axis that joined up, "01/2026   03/2026"). A number
        is one label however long ("1,0001,0501,100": labels that touch)."""
        pieces: list[tuple[str, float, float]] = []  # (text, x0, x1): spans that touch are one label ("1" "," "000")
        for s in (s for s in line.content if s.text.strip()):
            if pieces and s.rect.x0 - pieces[-1][2] < 0.25 * line.size:
                text, x0, x1 = pieces[-1]
                pieces[-1] = (text + s.text.strip(), x0, max(x1, s.rect.x1))
            else:
                pieces.append((s.text.strip(), s.rect.x0, s.rect.x1))
        if len(pieces) < 2 or not all(len(p[0]) <= 10 or TICK_NUMBER_RE.fullmatch(p[0]) for p in pieces):
            return False
        gaps = [b[1] - a[2] for a, b in zip(pieces, pieces[1:])]
        wide = sum(g >= 0.8 * line.size for g in gaps)
        if len(pieces) == 2:
            return gaps[0] >= 1.0 * line.size
        if wide >= 2 and wide >= 0.6 * len(gaps):
            return True
        # (labels that ran together at the end of a row, "1,0001,0501,100", break the pitch
        # once: four in five pitches on the beat is a row)
        pitches = [(b[1] + b[2] - a[1] - a[2]) / 2 for a, b in zip(pieces, pieces[1:])]
        middle = statistics.median(pitches)
        beat = [g for p, g in zip(pitches, gaps) if abs(p - middle) <= max(0.75, 0.04 * middle)]
        return len(pieces) >= 4 and len(beat) >= 3 and len(beat) >= 0.8 * len(pitches) and \
            min(beat) >= 0.45 * line.size

    def axis_titles(self, lines: list[Line]) -> None:
        """A plot's title and axis titles ("Month of the year 2026", "Temperature") stand further
        off than a tick label, often pushed away on purpose, and are longer than one: short lines
        centred on a *plot* - a drawing that carries at least three tick labels - belong to its
        picture. As text boxes they are set left-aligned in a wider font and lean off the axis
        they name, and they would stay behind when the chart is moved. A caption ("Figure 2:")
        and a sentence stay text, and so does anything by a drawing no labels mark as a plot."""
        # What joins each title to its plot, for `figures` to cluster by: a title stands further
        # off than the clustering gap, and a label no picture holds would stay in the background.
        self.title_bridges = []
        labels = [l for l in lines if l.reason in ("figure", "rotated")]
        plots: list[tuple[Rect, Rect]] = []
        for reg in self.regions:
            box, marks, grown = reg, 0, True
            members: set[int] = set()
            while grown:
                grown = False
                for l in labels:
                    if id(l) not in members and box.distance(l.rect) <= 0.8 * l.size:
                        members.add(id(l))
                        box = union_all([box, l.rect])
                        marks += max(1, len([s for s in l.content if s.text.strip()]))
                        grown = True
            if marks >= 3:
                plots.append((reg, box))
        if not plots:
            return
        for line in lines:
            text = line.text.strip()
            turned = line.reason == "rotated"  # a y axis title, read bottom to top
            # (up to six words; Chinese and Japanese set no spaces, and their words are two
            # characters or so: twelve ideographs are six words, '随着训练的进行，…。' a sentence)
            if (line.reason is not None and not turned) or line.bullet or line.tab is not None or not text or \
                    len(text.split()) + full_width(text) / 2 > 6 or line.size > 1.3 * self.body or \
                    CAPTION_RE.match(text) or (text.endswith(".") and len(text.split()) >= 4) or \
                    cjk_sentence(text) or self.in_label_row(line, lines):
                continue
            r = line.rect
            for reg, box in plots:
                if turned:
                    centred = abs(reg.cy - r.cy) <= max(2.0, 0.03 * reg.h) and r.h <= reg.h
                    gap = max(box.x0 - r.x1, r.x0 - box.x1)
                else:
                    centred = abs(reg.cx - r.cx) <= max(2.0, 0.03 * reg.w) and r.w <= reg.w
                    gap = max(box.y0 - r.y1, r.y0 - box.y1)
                if centred and -0.5 * line.size <= gap <= 2.5 * line.size:
                    line.reason = "figure"
                    self.title_bridges.append(union_all([r, box]))
                    break

    @staticmethod
    def in_label_row(line: Line, lines: list[Line]) -> bool:
        """One of a row of like short labels two or more of which stay text ('Week 0  Week 1
        Week 2-3  Week 4' over a timeline): the row's, not the title of a drawing it happens to
        be centred over (r1_design_v1 s5, the label above a callout box alone went into the
        callout's picture, its row left text)."""
        face = (line.spans[0].font, round(line.size, 1))
        row = [o for o in lines if o is not line and o.reason is None and not o.bullet and o.spans and
               (o.spans[0].font, round(o.size, 1)) == face and abs(o.baseline - line.baseline) <= 0.25 * line.size
               and len(o.text.replace(" ", "")) <= 12]
        return len(row) >= 2
