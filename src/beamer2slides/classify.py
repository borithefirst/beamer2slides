"""Stage 2: turn raw page content into native text boxes plus background leftovers (deck.json).

Pipeline per page:
  drawings/images -> panels (theme bars, blocks), figure regions, short bars, small images
  spans           -> lines (baseline clustering, scripts attached)
  lines           -> reasons: rotated | figure | theme | math, and bullets
  lines           -> paragraphs (continuation, alignment, TeX paragraph-break test)
  paragraphs      -> text boxes (same panel, same column, close vertically)
Every span ends up in exactly one text element or in `left_in_background`.

This module is the stage's face: `classify`, `classify_page`, `PageClassifier` and the deck-wide
passes after it. The page's model is `classify_model` (Rect, Span, Line, Paragraph), what is
read off its text `classify_text`, and PageClassifier's methods live by topic in
`classify_graphics`, `classify_lines`, `classify_reasons`, `classify_paragraphs`,
`classify_figures` and `classify_tables`. Names callers have always taken from here still are.

What it answers is deck.json as `ir.py` types it (`ir.Deck`, `ir.Slide`): a producer writing an
element emit cannot take fails the checker. `ir.deck_json` is the same deck as JSON.
"""

import re
import statistics
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace

from . import ir
from .classify_model import (
    HOLE_PAD, Line, Rect, Span, common_link, faint, new_line, new_paragraph, picture_link, union_all,
)
from .classify_model import Paragraph, box_outline, new_span, upright_ellipse  # noqa: F401 (callers take these from here)
from .classify_graphics import without_faint_art, without_page_frame
from .classify_paragraphs import FURNITURE_BAND, TITLE_STEP
from .classify_reasons import ReasonsMixin
from .classify_text import BULLET_GLYPHS, ENUM_RE, FRAME_COUNTER_RE, TITLE_BAND, body_size, math_text, own_pitches, with_own_pitches
from .classify_text import (  # noqa: F401 (callers take these from here)
    bullet_shape, card_text, compose_accents, first_word_width, gap_between, hyphen_cut, label_of, math_family,
    math_pieces, negate, span_runs, type3_symbol,
)
from .fonts import font_info
from .raw_types import RawDoc, RawPage, RawSpan


class PageClassifier(ReasonsMixin):
    """One page's classification. Its state (the page, its panels, regions and bars, what
    decorates which span) is declared in `classify_state.PageState` and found in `classify`; the
    mixins' methods, inherited one from the next, share it."""

    def __init__(self, page: RawPage, body: float) -> None:
        # (a page extract made, or one `raw_types.parse_page` read; a test's hand-built page holds
        # only what its method reads)
        super().__init__(page, body)
        self.raw_spans: dict[str, RawSpan] = {s["id"]: s for s in self.raw["spans"]}

    # -- output -----------------------------------------------------------------

    def rotated_texts(self, lines: list[Line], used: set[str]) -> list[ir.TextElement]:
        """Text turned by 90° (\\rotatebox{90}, a label beside a table) that no figure took:
        native text boxes turned the same way (`rotation`: -90 reads upwards, 90 downwards).
        Their paragraphs are laid out in the text's own frame (x along the reading direction,
        y across it), which emit turns back onto the page."""
        spans = sorted((s for l in lines if l.reason == "rotated" for s in l.spans
                        if s.id not in used and s.text.strip() and abs(self.page_dir(s)[0]) < 0.01),
                       key=lambda s: (self.page_dir(s)[1], round(s.rect.cx), -s.baseline * self.page_dir(s)[1]))
        rows: list[list[Span]] = []
        for s in spans:
            last = rows[-1][-1] if rows else None
            if last and self.page_dir(last) == self.page_dir(s) and abs(last.rect.cx - s.rect.cx) <= 0.3 * s.size and \
                    abs(last.size - s.size) <= 0.5 and min(abs(last.rect.y0 - s.rect.y1), abs(s.rect.y0 - last.rect.y1)) <= 2 * s.size:
                rows[-1].append(s)
            else:
                rows.append([s])
        out: list[ir.TextElement] = []
        for row in rows:
            up = self.page_dir(row[0])[1] < 0
            # page -> text frame: reading upwards, x = -y and y = x; downwards, x = y and y = -x
            turned = [replace(s, rect=Rect(-s.rect.y1, s.rect.x0, -s.rect.y0, s.rect.x1) if up else
                              Rect(s.rect.y0, -s.rect.x1, s.rect.y1, -s.rect.x0),
                              baseline=self.page_origin(s)[0] * (1 if up else -1), horizontal=True) for s in row]
            el = self.text_element([new_paragraph([new_line(turned)], align="left", reason=None)],f"p{self.raw['index']}rt{len(out)}")
            rotated: ir.TextElement = {**el, "bbox": union_all(s.rect for s in row).as_list(),
                                       "panel": self.panel_of(union_all(s.rect for s in row)),
                                       "rotation": -90 if up else 90}
            out.append(rotated)
        return out

    def page_dir(self, s: Span) -> tuple[float, float]:
        dx, dy = self.raw_spans[s.id]["dir"]
        return dx, dy

    def page_origin(self, s: Span) -> tuple[float, float]:
        x, y = self.raw_spans[s.id]["origin"]
        return x, y

    def logo_words(self, line: Line) -> bool:
        """Whether a figure line's words are a logo's: every figure region holding them (their
        centres in it, else within 0.8 em of the line) lies wholly in the header or footer band.
        graphicx's draft placeholder for a missing logo file prints the file's name in CMTT in
        its framed box on every frame (real_decision-tree-lect-decision-analy's 'icl.pdf' in the
        top corner, 'collage.' in the footline): the words repeat, so they are furniture, but
        they belong to the logo's picture - as layout text in Roboto Mono, 9% taller than CMTT,
        five slides lost ink. A figure reaching out of the band (a frame drawn down to the page
        foot, over the footline author of real_africa-remote-sens-30) holds the deck's furniture
        only by overreach. (Whether the holding figure is itself repeated is not known here, a
        page at a time; over 89 PDFs the band alone told every case apart.)"""
        top, foot = FURNITURE_BAND * self.H, (1 - FURNITURE_BAND) * self.H
        words = [s for s in line.spans if s.text.strip()]
        holders = [r for r in self.regions if any(r.expand(1).contains(s.rect.cx, s.rect.cy) for s in words)] or \
            [r for r in self.regions if r.distance(line.rect) <= 0.8 * line.size]
        return bool(holders) and all(r.y1 <= top or r.y0 >= foot for r in holders)

    def under_title(self, line: Line, lines: list[Line]) -> bool:
        """Whether `line` stands in the top `TITLE_BAND` right under a line a size step above the
        body (`TITLE_STEP`), starting where that line starts: a \\framesubtitle under its frame
        title (as `paragraphs` makes it a subtitle), set at the theme's title inset, not at the
        text margin. Warsaw's 8.97 pt subtitle at x 13.19, the body taken to be 9 pt, set the
        margin there instead of at the items' 28.35, the measure came out 15 pt too wide, and a
        wrapped item's next word seemed to fit ('(Fiorina and' | 'Abrams, 2008).', r_bodysize)."""
        return line.rect.y0 < TITLE_BAND * self.H and any(
            o.size >= TITLE_STEP * self.body and o.size > line.size and abs(o.x0 - line.x0) <= 2
            and 0 < line.baseline - o.baseline <= 2 * o.size for o in lines)

    def classify(self) -> ir.Slide:
        self.raw = without_faint_art(without_page_frame(self.raw))  # (background, as the page's own fill is)
        spans = self.spans()
        # (underscores first: the words of \uline{a\_b c} cover 66% of its rule without their
        # "_", under text_decorations' 80%, and its pieces made the item a formula picture)
        self.underscores(spans)
        self.text_decorations(spans)
        self.spans_by_id = {s.id: s for s in spans}
        self.analyse_graphics()
        # (after the braces: a brace's CMEX pieces go with their label, see join_braces)
        lines = self.split_line_numbers(self.join_inline_formulas(self.join_inline_pictures(self.join_turned_glyphs(
            self.join_hanging_delimiters(self.join_inline_matrices(self.join_hanging_operators(
                self.join_braces(self.build_lines(spans)))))))))
        self.read_lines(lines, spans)
        self.assign_reasons(lines)
        # The deck's furniture is theme text even where a figure drawn down to the page foot
        # holds it: claimed by the figure on a few frames, it was not the same on every slide
        # and stayed in every background (real_africa-remote-sens-30's footline author). A
        # logo's words stay the logo's (`logo_words`).
        for line in lines:
            if line.reason == "figure" and line.text.strip() \
                    and all(s.id in self.furniture for s in line.spans if s.text.strip()) \
                    and not self.logo_words(line):
                line.reason = "theme"
        plain_tables = self.plain_tables(lines)
        body_lines = [l for l in lines if l.reason is None and abs(l.size - self.body) < 1
                      and not self.under_title(l, lines)]
        self.text_margin = min((l.rect.x0 for l in body_lines), default=0.08 * self.W)
        if self.text_margin > 0.2 * self.W:
            # Nothing at the body size starts on the left (a frame of smaller items, and the
            # slide number is what is left): the left edge of what text there is - no larger than
            # the body's. Beamer sets the frame title left of the margin (8.5 pt to 28.45 in the
            # default theme): a table or picture in the left column and prose in the right took
            # the title's edge for the margin, and the prose's next word seemed to fit 3 pt short
            # of where it mirrors (r3_right_column_split: 'cases.' cut off its line).
            self.text_margin = min([l.rect.x0 for l in lines if l.reason is None and l.size < self.body + 1]
                                   + [0.2 * self.W])
        paragraphs = self.display_pieces_apart(self.build_paragraphs(lines))
        for par in paragraphs:
            if par.first.code_number:
                par.align = "right"  # listings sets its numbers flush right against the code
        boxes = self.build_boxes(paragraphs)

        n = self.raw["index"]
        texts = [self.text_element(box, f"p{n}t{bi}") for bi, box in enumerate(boxes)]
        self.line_owner = {id(l): (f"p{n}t{bi}", p.align) for bi, box in enumerate(boxes) for p in box for l in p.lines}
        holes = [(f"p{n}t{bi}", l, h) for bi, box in enumerate(boxes) for p in box for l in p.lines for h in l.holes]
        hole_pictures: list[ir.ImageElement] = []
        hole_boxes: list[Rect] = []  # (each picture's box, as written)
        for anchor, line, h in holes:
            rect = line.hole_rect(h)
            link = common_link(h)  # (its run's: `runs_reaching`)
            # Radical signs and big-operator parts sit off the baseline, in lines of their own
            # (not another line's limits: \doteq's dot over the = of the item below, a mark of its
            # stacked relation, went into this hole's picture too, by its box's corner).
            elsewhere = {id(lim) for o in lines if o is not line for lim in o.limits}
            h = h + [s for l in lines if l.reason == "math" and id(l) not in elsewhere
                     for s in l.spans if s.rect.intersects(rect.expand(1))]
            h = h + [s for lim in line.limits for s in lim.spans if s not in h
                     and rect.x0 - line.size <= lim.rect.cx <= rect.x1 + line.size]  # a big operator's limits
            rect = union_all([rect] + [s.rect for s in h] + [b for b in self.bars if b.expand(1).intersects(rect)])
            bbox = rect.expand(HOLE_PAD).as_list()
            image = self.inline_pictures.get(h[0].id) if len(h) == 1 else None
            if image is not None:
                # (an inline \includegraphics: its picture is the image, on its own box, which
                # render may write as the author's file, `render.embedded_picture`)
                bbox = next(list(im["bbox"]) for im in self.raw["images"] if im["id"] == image)
            hole_boxes.append(Rect.of(bbox))
            picture: ir.ImageElement = {"id": f"p{n}h{len(hole_pictures)}", "kind": "image", "role": "math",
                                        "bbox": bbox, "spans": [s.id for s in h],
                                        "anchor": anchor}  # grouped with this text element
            if link is not None:
                picture["link"] = link
            if image is not None:
                picture["image"] = image
            hole_pictures.append(picture)
        # Icon bullets: pictures grouped with their item (`text_element` wrote no bullet for them).
        icon_bullets = [(f"p{n}t{bi}", b) for bi, box in enumerate(boxes) for p in box
                        for b in [p.bullet] if b is not None and b["kind"] == "icon"]
        self.icon_bullets = [Rect.of(b["bbox"]) for _, b in icon_bullets]
        for anchor, b in icon_bullets:
            bbox = Rect.of(b["bbox"]).expand(0.5).as_list()
            hole_boxes.append(Rect.of(bbox))
            hole_pictures.append({"id": f"p{n}u{len(hole_pictures)}", "kind": "image", "role": "icon",
                                  "bbox": bbox, "spans": b["spans"], "anchor": anchor})

        text_spans = {sid for e in texts for sid in e["spans"]}
        self.hole_boxes = hole_boxes
        # (pictures below text)
        elements: list[ir.Element] = [*self.figures(lines, texts), *self.icons(texts), *hole_pictures, *plain_tables,
                                      *texts]
        elements += self.rotated_texts(lines, {sid for e in elements for sid in e["spans"]})
        text_spans |= {sid for e in elements if e["kind"] == "table" for sid in e["spans"]}
        elements = [*self.math_pictures(lines, paragraphs, elements), *elements]
        self.trim_overlays(elements)
        # (an overlay whose drawings all went to formula pictures is no picture)
        elements = [e for e in elements if not (e["kind"] == "image" and e.get("overlay") and not e.get("drawings"))]
        text_spans |={sid for e in elements if e["kind"] == "text" for sid in e["spans"]}  # equation numbers
        elements = [*self.specks_on_panels(spans, elements), *elements]
        shapes = self.shapes(lines, elements)
        self.blocks(shapes)
        elements = [*shapes, *elements]   # shapes below pictures

        used = {sid for e in elements for sid in e["spans"]}
        paragraph_reason = {id(l): p.reason for p in paragraphs for l in p.lines}
        by_reason: dict[str, list[Span]] = {}
        for line in lines:
            for s in line.spans:
                # (a character drawn as a rule is in no element's spans, `text_element`: it is in
                # its words' runs, or with them where they are left)
                if s.id not in used and not s.drawn:
                    reason = line.reason or paragraph_reason.get(id(line)) or "unsure"
                    by_reason.setdefault(reason, []).append(s)
        left: list[ir.LeftInBackground] = [{"reason": r, "spans": [s.id for s in ss], "bboxes": [s.rect.as_list() for s in ss]}
                                           for r, ss in by_reason.items()]

        # Theme text as ready-made text elements: text that is the same on every slide moves to
        # the slide layout (see promote_theme_text), the rest stays in the background.
        theme_texts: list[ir.ThemeText] = []
        for line in lines:
            if line.reason == "theme" and all(s.id not in used for s in line.spans):
                par = new_paragraph([line], align="left", reason=None)
                runs = self.runs(par, "", False, None)
                if not any(r["text"].strip() for r in runs):
                    # Words that say nothing as text - icon glyphs with no Unicode, a texture's
                    # rows (concrete's cgauss) - stay in the background: on the layout their
                    # glyphs left the background and the layout's box wrote none of them.
                    continue
                direction = par.direction
                theme_texts.append({
                    "kind": "text", "role": "layout", "bbox": line.rect.as_list(), "panel": None, "code": False,
                    # Colour is part of the identity: section navigation highlights the current
                    # section by colour, which must not be frozen onto the layout.
                    "key": (line.text, round(line.rect.x0), round(line.baseline), "".join(s.color for s in line.spans)),
                    "chars": sum(len(s.text.strip()) for s in line.spans),
                    "paragraphs": [{"align": "left", "level": 0, "bullet": None, "size": round(line.size, 2),
                                    "text_x0": round(line.x0, 2),
                                    "lines": [{"baseline": round(line.baseline, 2), "x0": round(line.x0, 2),
                                               "x1": round(line.x1, 2)}],
                                    "runs": runs,
                                    **({"direction": direction} if direction else {})}],
                    "spans": [s.id for s in line.spans],
                })

        # Pictures describe themselves with the text they show (alt text in Slides).
        by_id = {s.id: s for s in spans}
        for e in elements:
            if e["kind"] == "image" and e["spans"] and "alt" not in e:
                # formulas left to right (scripts follow their base); figure labels by rows (a
                # table's sloped head reads its line, `table_from`)
                math = e["role"] == "math"

                def order(s: Span) -> tuple[float, float]:
                    return (0, s.rect.x0) if math else (round(s.baseline / 4), s.rect.x0)
                shown = sorted((by_id[i] for i in e["spans"] if i in by_id), key=order)
                words = [math_text(s.font, s.text)[0] if s.info.family == "math" else s.text for s in shown]
                e["alt"] = " ".join(w.strip() for w in words if w.strip() and "�" not in w)[:500]

        # A picture filling a link goes where it does (a linked \includegraphics, a button), as
        # its words would: Slides gives a picture a link of its own (`emit`, updateImageProperties).
        links = self.page_links()
        for e in elements:
            if e["kind"] == "image" and "link" not in e:
                link = picture_link(Rect.of(e["bbox"]), links)
                if link is not None:
                    e["link"] = link

        chars_total = sum(len(s["text"].strip()) for s in self.raw["spans"])
        chars_native = sum(len(s["text"].strip()) for s in self.raw["spans"] if s["id"] in text_spans)
        # A monospaced face nobody measured is sized to the advance the PDF gives it (own_pitches).
        pitches = own_pitches(spans)
        if pitches:
            for runs in run_lists(elements, theme_texts):
                with_own_pitches(runs, pitches)

        # Span ids name page objects (render switches them off, checks look them up): a character
        # the page draws as a rule has none, and is in the text through its runs alone.
        drawn = {s.id for s in spans if s.drawn} | set(self.inline_pictures)
        if drawn:
            for e in elements:
                e["spans"] = [i for i in e["spans"] if i not in drawn]
            for kept in left:
                kept["spans"] = [i for i in kept["spans"] if i not in drawn]
            for t in theme_texts:
                t["spans"] = [i for i in t["spans"] if i not in drawn]
        return {
            "page": n, "frame": self.raw["label"], "label": self.raw.get("frame_label"), "size": self.raw["size"],
            "notes": self.raw.get("notes"),
            "elements": elements, "left_in_background": left, "theme_texts": theme_texts,
            "panels": [{"bbox": p.bbox.as_list(), "fill": p.fill, "rounded": p.rounded} for p in self.panels],
            "figure_regions": [r.as_list() for r in self.regions],
            "stats": {"chars": chars_total, "chars_native": chars_native},
        }


def run_lists(elements: list[ir.Element], theme_texts: list[ir.ThemeText]) -> Iterator[list[ir.Run]]:
    """Every list of runs a slide's elements and theme texts hold: paragraphs, table cells,
    diagram labels and the text boxes of their cards."""
    for t in theme_texts:
        yield from (p["runs"] for p in t["paragraphs"])
    for e in elements:
        if e["kind"] == "text":
            yield from (p["runs"] for p in e["paragraphs"])
        elif e["kind"] == "table":
            yield from (cell for row in e["cells"] for cell in row)
        elif e["kind"] == "diagram":
            for node in e["nodes"]:
                yield from node["paragraphs"]
                yield from (p["runs"] for box in node["text"] or [] for p in box["paragraphs"])


def ball_number(bullet: ir.Bullet, label: ir.Label) -> str:
    """The number a ball shows. A ball template draws the whole label on a ball sized for a
    letter or two: \\begin{enumerate}[(a)] puts white parentheses at the ball's edges, over its
    white rim and the page, where nobody sees them (r3_dense_v2 s7). In Slides' wider font
    they came out as white crescents cutting the ball. Only parentheses at the edge are unseen:
    a label narrower than the ball keeps them on its dark face, where they show ('(i)', '(ii)'
    on a 10 pt ball, r3_dense_v3 s7, while '(iii)' reaches the rim). The label is centred on
    the ball, so its half width is the ball's centre less its left edge."""
    text = bullet["text"]
    white = all(int(label["color"][i:i + 2], 16) >= 0xE0 for i in (1, 3, 5))
    if bullet["kind"] == "image" and white and len(text) > 2 and text[0] == "(" and text[-1] == ")":
        x0, _, x1, _ = bullet["bbox"]
        half = (x0 + x1) / 2 - label["x0"]
        if half >= BALL_RIM * (x1 - x0) / 2:
            return text[1:-1]
    return text


BALL_RIM = 0.95  # of a ball's radius: the bright rim of beamer's ball, where white ink is unseen


def literal_list_numbers(slides: list[ir.Slide]) -> None:
    """Slides numbers each list from 1, and the API cannot set a start number. A numbered
    item whose number Slides would get wrong (a table of contents split into one box per
    section, a list continued after a paragraph) keeps its number as literal text with a tab.
    A ball or box under the number becomes a picture grouped with the text, so it moves along,
    and the number goes on the picture (`number`) as its own centred text box: on the item's
    line it would sit on the text baseline, off the middle of the ball."""
    def numbered(p: ir.Paragraph) -> bool:
        b = p["bullet"]
        return b is not None and (b["kind"] == "number" or (b["kind"] == "image" and bool(b["text"])))

    def on_graphic(p: ir.Paragraph) -> bool:
        b = p["bullet"]
        return numbered(p) and b is not None and (b["kind"] == "image" or bool(b.get("patch")))

    def kind(p: ir.Paragraph) -> str | None:
        """What emit bullets a paragraph with: one createParagraphBullets per run of paragraphs
        of one preset (emit.bullet_preset), each run a list of its own that Slides numbers
        from 1. Numbers with a parenthesis have a preset of their own; every glyph another."""
        b = p["bullet"]
        if b is None:
            return None
        return ("number)" if ")" in b["text"] else "number") if numbered(p) else "glyph"

    def misnumbered(e: ir.TextElement) -> bool:
        expected: dict[int, int] = {}
        previous = None
        for p in e["paragraphs"]:
            if kind(p) != previous:
                # The next list in Slides starts again at 1: after a paragraph, and after the
                # glyph items nested in a numbered one ('1. a . b 2.' came out 1, 1, 2, r1_ml_v1 s3).
                expected.clear()
                previous = kind(p)
            b = p["bullet"]
            if b is None or not numbered(p):
                continue
            for deeper in [k for k in expected if k > p["level"]]:
                del expected[deeper]
            label = b["text"]
            digits = re.sub(r"\D", "", label)
            # The preset numbers level 0 with digits, level 1 with letters, level 2 in roman.
            if (p["level"] == 0) != bool(digits):
                return True
            want = expected.get(p["level"], 1)
            if digits and int(digits) != want:
                return True
            expected[p["level"]] = want + 1
        return False

    for slide in slides:
        texts = [e for e in slide["elements"] if e["kind"] == "text"]
        # Slides has no numbers on balls or boxes: those are always drawn.
        if not any(misnumbered(e) or any(on_graphic(p) for p in e["paragraphs"]) for e in texts):
            continue
        # All numbers on the slide the same way, so the items still look alike.
        pictures: list[ir.ImageElement] = []
        for e, p in ((t, q) for t in texts for q in t["paragraphs"] if numbered(q)):
            b = p["bullet"]
            label = None if b is None else ir.bullet_label(b)
            if b is None or not label or not p["runs"]:
                continue
            if on_graphic(p):
                x0, y0, x1, y1 = b["bbox"]
                number: ir.Number = {"text": ball_number(b, label), "center": [(x0 + x1) / 2, (y0 + y1) / 2],
                                     "height": y1 - y0, "x0": label["x0"], "baseline": label["baseline"],
                                     "font": label["font"], "family": label["family"], "size": label["size"],
                                     "bold": label["bold"], "italic": label["italic"], "color": label["color"]}
                pictures.append({"id": f"{e['id']}b{len(pictures)}", "kind": "image", "role": "icon",
                                 "bbox": [x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5], "spans": [], "anchor": e["id"],
                                 "number": number})
                p["bullet"] = None
                continue
            p["runs"].insert(0, {
                "text": b["text"] + "\t", "font": label["font"], "family": label["family"], "size": label["size"],
                "bold": label["bold"], "italic": label["italic"], "smallcaps": False, "color": label["color"],
                "link": None, "script": None, "underline": False, "highlight": None})
            p["tab_x0"], p["text_x0"], p["bullet"] = p["text_x0"], label["x0"], None
            if "line_starts" in p:  # counted in the text the label now stands before
                p["line_starts"] = [s + len(b["text"]) + 1 for s in p["line_starts"]]
        if pictures:  # below the text
            first_text = next(i for i, e in enumerate(slide["elements"]) if e["kind"] == "text")
            slide["elements"][first_text:first_text] = pictures


def upright(texts: list[ir.TextElement]) -> list[ir.TextElement]:
    """The texts that may be a slide's title: those not turned (`rotated_texts`). A title is the
    layout's placeholder, which is written upright: \\rotatebox{90}{\\Large Results overview}
    beside a minipage on an untitled frame (14.35 pt over a 10.91 pt body) was its title, framed
    in its own turned frame at (-329.2, 47.4), 329 pt off the slide's left edge."""
    return [e for e in texts if not e.get("rotation")]


def mark_title_page(slides: list[ir.Slide], doc_title: str) -> None:
    """On the title page, the box showing the document title (from the PDF metadata, which
    beamer fills as "Title - Subtitle") becomes the slide's title."""
    def norm(s: str) -> str:
        return " ".join(s.casefold().split())
    wanted = norm(doc_title)
    if len(wanted) < 3:
        return
    for slide in slides[:2]:
        texts = [e for e in slide["elements"] if e["kind"] == "text"]
        if any(e["role"] == "title" for e in texts):
            continue
        for e in upright(texts):
            first = norm("".join(r["text"] for r in e["paragraphs"][0]["runs"]))
            if len(first) >= 3 and wanted.startswith(first):
                e["role"] = "title"
                slide["title_page"] = True
                return


def promote_theme_text(slides: list[ir.Slide]) -> list[ir.ThemeText]:
    """Theme text (header/footer lines) identical in content and position on every slide
    - author, short title, institute, date - becomes text on the slide layouts, edited once
    for the whole deck. Slide numbers and section navigation differ per slide and stay put.
    Theme text the slides share though one or more lack it whole (a [plain] frame, pages of
    another size: `furniture_texts`) is a text box on each slide that has it, as a frame counter
    is: a layout would print it on the slides without it, and left out, a Madrid deck's author,
    title and date stayed in every background for one `[plain]` "Questions?" (plain.pdf).
    A frame counter counts (`counting_texts`): a Madrid footline's \\date{2026} matched
    FRAME_COUNTER_RE. A deck of one slide shares nothing with another, but its frame counter is
    still its footer text: a \\footnotesize "1 / 1" that was body text (`frame_counter`) went
    into the background."""
    keys = [{t["key"]: t for t in s["theme_texts"]} for s in slides]
    common = set(keys[0]).intersection(*keys[1:]) if len(slides) >= 2 else set()
    shifted = shifted_theme_texts(keys, common) if len(slides) >= 2 else set()
    shared = furniture_texts(slides, keys, common, shifted)
    counting = counting_texts(slides, keys)
    for slide, by_key, own in zip(slides, keys, shared):
        mine = {k for k in by_key if k in common or loose_key(k) in shifted}
        moved = {sid for k in mine for sid in by_key[k]["spans"]}
        slide["on_layout"] = sorted(moved)
        # Frame counters ("3 / 9") differ per slide: a small text box on the slide. The rest
        # of the theme then often renders identically on every slide (one shared background).
        # (counters first: they keep the ids they had)
        counters = [t for k, t in by_key.items() if k not in mine and k not in own and (slide["page"], k) in counting]
        counters += [by_key[k] for k in sorted(own, key=lambda k: (k[2], k[1]))]
        for j, t in enumerate(counters):
            counter: ir.TextElement = {"kind": "text", "role": "footer", "bbox": t["bbox"], "panel": t["panel"],
                                       "code": t["code"], "paragraphs": t["paragraphs"], "spans": t["spans"],
                                       "id": f"p{slide['page']}n{j}", "strokes": []}
            slide["elements"].append(counter)
            moved |= set(t["spans"])
        for left in slide["left_in_background"]:
            keep = [i for i, sid in enumerate(left["spans"]) if sid not in moved]
            left["spans"] = [left["spans"][i] for i in keep]
            left["bboxes"] = [left["bboxes"][i] for i in keep]
        slide["left_in_background"] = [l for l in slide["left_in_background"] if l["spans"]]
        slide["stats"]["chars_native"] += sum(by_key[k]["chars"] for k in mine) + sum(t["chars"] for t in counters)
    placed = [keys[0][k] for k in common] + [shifted_place(keys, lk) for lk in shifted]
    return sorted(placed, key=lambda t: (t["key"][2], t["key"][1]))


def first_number(text: str) -> str | None:
    """The first run of digits in `text`, if any."""
    m = re.search(r"\d+", text)
    return m.group() if m else None


LooseKey = tuple[str, int, str]
"""A theme text's key (`ir.ThemeText`) without its x: words, baseline, colours."""


def loose_key(key: tuple[str, int, int, str]) -> LooseKey:
    return (key[0], key[2], key[3])


def furniture_texts(slides: list[ir.Slide], keys: list[dict[tuple[str, int, int, str], ir.ThemeText]],
                    common: set[tuple[str, int, int, str]], shifted: set[LooseKey]) -> list[set[tuple[str, int, int, str]]]:
    """Per slide, the keys of its theme texts the deck shares though not every slide has them, so
    no layout can carry them: in the same words, colours and baseline, x within half an em (as
    `shifted_theme_texts`), on two or more slides and at least half of those of their page size,
    every other slide of that size holding no theme text where they stand. A [plain] frame holds
    none (plain.pdf: Madrid's author, title and date on 3 of 4 slides, the fourth bare), nor a
    page of the other size there (mixed.pdf: 4 pages 16:9 and 2 of 4:3, each size's footline at
    its own baseline, 252 and 269 pt). A section navigation entry is set in another colour where
    its section is the current one, which stands where it stands: it stays in the background.
    Nor are glyphs with no Unicode words (epyt's footline icons read '� �', MathDesign's symbol
    font: as text, two boxes of U+FFFD on 14 slides)."""
    out: list[set[tuple[str, int, int, str]]] = [set() for _ in slides]
    if len(slides) < 2:
        return out
    loose: dict[LooseKey, list[tuple[int, tuple[str, int, int, str]]]] = {}
    for i, by_key in enumerate(keys):
        for k, t in by_key.items():
            if k not in common and loose_key(k) not in shifted and "�" not in k[0] and \
                    not any(r["family"] == "icon" for p in t["paragraphs"] for r in p["runs"]):
                loose.setdefault(loose_key(k), []).append((i, k))
    for found in loose.values():
        pages = [i for i, _ in found]
        size = slides[pages[0]]["size"]
        group = [i for i, s in enumerate(slides) if s["size"] == size]
        if len(set(pages)) < len(pages) or len(pages) < 2 or 2 * len(pages) < len(group) or \
                any(slides[i]["size"] != size for i in pages):
            continue
        texts = [keys[i][k] for i, k in found]
        xs = [t["key"][1] for t in texts]
        if max(xs) - min(xs) > 0.5 * texts[0]["paragraphs"][0]["size"]:
            continue
        x0, y0 = min(t["bbox"][0] for t in texts), min(t["bbox"][1] for t in texts)
        x1, y1 = max(t["bbox"][2] for t in texts), max(t["bbox"][3] for t in texts)
        if any(o["bbox"][0] < x1 and x0 < o["bbox"][2] and o["bbox"][1] < y1 and y0 < o["bbox"][3]
               for i in group if i not in pages for o in keys[i].values()):
            continue
        for i, k in found:
            out[i].add(k)
    return out


def counting_texts(slides: list[ir.Slide],
                   keys: list[dict[tuple[str, int, int, str], ir.ThemeText]]) -> set[tuple[int, tuple[str, int, int, str]]]:
    """(page, key) of the theme texts that are frame counters: FRAME_COUNTER_RE's words whose first
    number is the slide's page label (beamer makes it the frame number), or, in a deck of two
    slides or more, a number out of a total ("2 / 17": mixed_min's 4:3 page 3 says "2 / 1") or
    one other than that of a counter-like text standing over it on another slide (a PDF whose
    labels are no frame numbers). A Madrid footline's \\date{2026}, the same beside every
    "1 / 4", counts nothing: it was a counter on every slide of a deck with one [plain] frame
    (plain.pdf)."""
    found = [(i, k, t) for i, by_key in enumerate(keys) for k, t in by_key.items() if FRAME_COUNTER_RE.match(k[0])]
    out: set[tuple[int, tuple[str, int, int, str]]] = set()
    for i, k, t in found:
        number = first_number(k[0])
        total = len(slides) >= 2 and re.search(r"\d\D+\d", k[0]) is not None
        if number == slides[i]["frame"].strip() or total or any(
                j != i and first_number(o[0]) != number and abs(o[2] - k[2]) <= 1
                and u["bbox"][0] < t["bbox"][2] and t["bbox"][0] < u["bbox"][2] for j, o, u in found):
            out.add((slides[i]["page"], k))
    return out


def shifted_theme_texts(keys: list[dict[tuple[str, int, int, str], ir.ThemeText]],
                        common: set[tuple[str, int, int, str]]) -> set[LooseKey]:
    """Theme texts on every slide in the same words, colours and baseline, once each, whose x
    moves by no more than half an em: centred furniture shifts with what shares its box (the
    footline author of real_africa-remote-sens-30 starts 2 pt further right once the frame
    number has two digits), and is still the same text on the layout."""
    loose = [Counter(loose_key(k) for k in by_key) for by_key in keys]
    out: set[LooseKey] = set()
    for lk in set(loose[0]).intersection(*loose[1:]):
        if any(c[lk] != 1 for c in loose):
            continue
        found = [t for by_key in keys for k, t in by_key.items() if loose_key(k) == lk]
        if any(t["key"] in common for t in found):
            continue
        xs = [t["key"][1] for t in found]
        if max(xs) - min(xs) <= 0.5 * found[0]["paragraphs"][0]["size"]:
            out.add(lk)
    return out


def shifted_place(keys: list[dict[tuple[str, int, int, str], ir.ThemeText]], lk: LooseKey) -> ir.ThemeText:
    """The layout's copy of a shifted theme text (`shifted_theme_texts`): where most slides have it."""
    found = [t for by_key in keys for k, t in by_key.items() if loose_key(k) == lk]
    x = Counter(t["key"][1] for t in found).most_common(1)[0][0]
    return next(t for t in found if t["key"][1] == x)


def mark_big_headings(slides: list[ir.Slide], body: float) -> None:
    """Slides without a frame title (section pages, "Thank you!") use their single, clearly
    largest heading as the title, so it shows up in Slides' outline and navigation. A turned
    heading is none (`upright`)."""
    for slide in slides:
        texts = [e for e in slide["elements"] if e["kind"] == "text"]
        if not texts or any(e["role"] == "title" for e in texts):
            continue
        texts = upright(texts)
        if not texts:
            continue
        sizes = sorted((max(p["size"] for p in e["paragraphs"]), i) for i, e in enumerate(texts))
        size, i = sizes[-1]
        runner_up = sizes[-2][0] if len(sizes) > 1 else 0.0
        # (a quotation set large on a frame of its own is no heading)
        words = "".join(r["text"] for r in texts[i]["paragraphs"][0]["runs"]).strip()
        quote = words[:1] in "“„«‘\"" and len(words.split()) >= 4
        if size >= 1.3 * body and size >= 1.15 * runner_up and texts[i]["paragraphs"][0]["size"] == size and not quote:
            texts[i]["role"] = "title"


FurnitureKey = tuple[str, int, float]
"""A run of furniture words (`furniture`): its words, its top (rounded) and its size."""

WordRun = tuple[FurnitureKey, float, list[RawSpan]]
"""A run of words (`word_runs`): its key, where it starts, its spans."""

SIDEBAR_HEIGHT = 0.5  # of the page's height: a sidebar runs down more of it
SIDEBAR_WIDTH = 0.25  # of the page's width: a sidebar is no wider (the themes' are 12-18%)
UNDERLAY_SIZE = 2.0  # of the body: a watermark in any colour is set larger (frame titles 1.32, \LARGE 1.58)
MARGIN_SHARE = 0.08  # of the page's width: a side margin (beamer's 1 cm of 12.8 cm is 7.8%; cgauss' icons end at 6.4%)
PAGE_NUMBER = "#"  # a margin run's words when they are its page's label (`furniture`)
MARK_SIZE = 1.6  # of the body: the most a ball a list's number is set on measures (Madrid's: 10-12 pt of 10.91)
LIST_LABEL_RE = re.compile(r"^(?:\d{1,3}|[A-Za-z]|[ivxlIVXL]{1,5})$")  # a list's bare number or letter


def side_artwork(page: RawPage) -> list[tuple[float, float, float, float]]:
    """The page's artwork running down a side: a fill or a picture against its left or right
    edge, taller than `SIDEBAR_HEIGHT` of the page and no wider than `SIDEBAR_WIDTH` - PaloAlto's
    and Berkeley's sidebar panels (44.8 to 79.4 pt wide, 12-18% of 363 to 454 pt; 210 to 239 pt
    of 255 to 283 tall), Marburg's shaded strip on the right (a picture 58 pt wide, 13%). Not a
    coloured column the frame's words are set on: a background template's fill over the left 42%
    of the page under two-column frames took their repeated 'Key takeaway' heading for
    furniture, and the heading left every slide (codereview11). No page ground either, nor a
    picture over the page's middle (`text_ground`)."""
    width, height = page["size"]
    boxes = [d["bbox"] for d in page["drawings"] if d["type"] != "s" and d["fill"] is not None] + \
        [im["bbox"] for im in page["images"]]
    return [(x0, y0, x1, y1) for x0, y0, x1, y1 in boxes if (x0 <= 1 or x1 >= width - 1)
            and y1 - y0 > SIDEBAR_HEIGHT * height and x1 - x0 <= SIDEBAR_WIDTH * width]


def furniture(raw: RawDoc, body: float) -> dict[int, frozenset[str]]:
    """Page index -> its spans that are the deck's furniture: text no larger than the body drawn
    in the header or footer band, or on artwork running down a side (`side_artwork`), at the
    same place, in the same words and size, on at least half the frames (and three of them) - a
    custom footline's institute and date, a headline's section navigation, a sidebar's. Size
    alone did not say so in a deck whose body is \\tiny (a 5 pt footline under 6 pt items,
    real_africa-remote-sens-30): the footline was read as words of the page, joined to the list
    above it, and where the author's overfull block ran over it, its words were set between the
    block's. Nor in a sidebar set at \\small or larger (PaloAlto's sections at 9.96 pt of a
    10.91 pt body, over the 0.78 share `assign_reasons` takes as theme: 'Background | Field |
    trial | Conclusion' was a body box on every slide; at \\normalsize the sidebar's 'Edge
    caching | M. Okafor' was the title page's title). A band's run may change its colour (the
    current section's highlight), which the key leaves out; a sidebar's is furniture only on
    every page in one colour, the layout's text: theme text that changes from slide to slide
    is baked into each slide's background, and the sidebar's section list - the current one
    highlighted, its subsections shown - was editable words in the release, a box of its own
    beside the frame's. (`body_size` counts the same text as furniture.)
    What repeats is a run of words - spans of one size on one baseline, no more than 1.5 em
    apart - whole: one word that recurs in frame titles ("CMYK and greyscale", "Alpha and
    palette") is no furniture. "The same place" is within half an em across: centred furniture
    shifts with what shares its box (the author's name moved 2 pt once the frame number had two
    digits). (A \\tableofcontents[currentsection] repeated on section pages lies on no side's
    artwork: it stays the page's.)

    So is a run repeated so wholly in a side margin (`MARGIN_SHARE` of the page's width) out of
    the bands, and one there whose words are its page's label (`PAGE_NUMBER`): a background
    template's navigation column, concrete's cgauss (white FontAwesome arrows on dark discs at
    x 16.8-22.8 of 362.8, the current page number among them). As the page's words, an arrow
    1.3 em left of an item's ▶ was the item's icon bullet and the ▶ a word ('▶ One'), and the
    page number '13' 0.66 em left of 'cheaper inference' joined that line. The run is the
    page's whole run (`word_runs` over the page's words), no list's mark, upright unless an
    icon (rot90's author turned down the edge stays a turned box, as layout text it was set
    upright a word at a time), and outside the frames' text (`outside_text`).

    So is a run repeated so, twice the body or larger (or larger and `faint`) and anywhere, that
    the frame's words are drawn over (`underlay`): a background template's watermark."""
    def in_band(s: RawSpan, height: float) -> bool:
        return s["bbox"][3] <= FURNITURE_BAND * height or s["bbox"][1] >= (1 - FURNITURE_BAND) * height

    def banded(page: RawPage) -> list[RawSpan]:
        """The page's words no larger than the body in its header or footer band."""
        return [s for s in page["spans"] if s["size"] <= body + 0.05 and in_band(s, page["size"][1])]

    def on_side(page: RawPage) -> list[RawSpan]:
        """The page's words no larger than the body on a side's artwork, out of its bands."""
        sides = side_artwork(page)
        return [s for s in page["spans"] if s["size"] <= body + 0.05 and not in_band(s, page["size"][1]) and any(
            x0 <= 0.5 * (s["bbox"][0] + s["bbox"][2]) <= x1 and y0 <= 0.5 * (s["bbox"][1] + s["bbox"][3]) <= y1
            for x0, y0, x1, y1 in sides)]

    def upright(s: RawSpan) -> bool:
        return abs(s["dir"][1]) < 0.01 and s["dir"][0] > 0

    def in_margin(page: RawPage) -> list[WordRun]:
        """The page's runs of words no larger than the body, out of its bands and off a side's
        artwork (`on_side` judges those), lying wholly in a side margin, upright or icons, and no
        list's mark (beamer raises its ▶ 1.24 pt off its words' baseline, a run of its own: at a
        narrow text margin a frame's first item's mark stands at one place), nor a list's
        number: a bare label other than the page's, or anything on a ball (`MARK_SIZE`), which
        Madrid's [t] frames put at one place on every frame (its enumerate's digits at x 20.8-24
        on 10 pt ball images at 17-27; a Hebrew deck's on the right at 339.6, read U+FFFD where
        the font lacked digits) - as furniture they were footer counters and layout text, the
        items' balls unnumbered. cgauss' arrows stand on discs it draws, no images. One that is
        the page's label is keyed `PAGE_NUMBER`."""
        width, height = page["size"]
        sided = {s["id"] for s in on_side(page)}
        balls = [im["bbox"] for im in page["images"]
                 if max(im["bbox"][2] - im["bbox"][0], im["bbox"][3] - im["bbox"][1]) <= MARK_SIZE * body]

        def on_ball(s: RawSpan) -> bool:
            cx, cy = 0.5 * (s["bbox"][0] + s["bbox"][2]), 0.5 * (s["bbox"][1] + s["bbox"][3])
            return any(x0 <= cx <= x1 and y0 <= cy <= y1 for x0, y0, x1, y1 in balls)
        runs = word_runs([s for s in page["spans"] if s["size"] <= body + 0.05 and not in_band(s, height)])
        label = page["label"].strip()
        return [((PAGE_NUMBER if label and key[0] == label else key[0], key[1], key[2]), x0, run)
                for key, x0, run in runs
                if key[0] not in BULLET_GLYPHS and not ENUM_RE.match(key[0])
                and (key[0] == label or not LIST_LABEL_RE.match(key[0])) and not any(on_ball(s) for s in run)
                and not any(s["id"] in sided for s in run)
                and all(upright(s) or font_info(s["font"]).family == "icon" for s in run)
                and (all(s["bbox"][2] <= MARGIN_SHARE * width for s in run)
                     or all(s["bbox"][0] >= (1 - MARGIN_SHARE) * width for s in run))]

    def outside_text(runs_of: dict[int, list[WordRun]]) -> dict[int, list[WordRun]]:
        """Of the margin runs `runs_of`, those outside the frames' text: on at least half the
        pages holding one, left of where the page's other words (no larger than the body, out
        of the bands, upright) start, or right of where they end. A frame's own words at a
        narrow text margin are none: Madrid's frames of one 'x' each, at x 10.9 of 362.8, were
        the deck's 'x'. (Not on every page: cgauss' two columns start at x 20.6, their 'Pros'
        under the arrows at 16.8-22.8. Larger words are no measure: its background texture of
        16.9 pt icons starts at x 3.6.) Nor on a baseline of the page's words (`ROW_SLACK`):
        a listing's numbers=left numbers stand at x 19.2-22.4 of 362.8, 6.7 pt left of their
        code lines on the same baselines, '1' to '5' at the same tops on every frame - the
        lines' numbers, not the theme's (as furniture they left the code box and became footer
        counters and layout text). cgauss' arrows and page number stand centred on their discs,
        off the items' baselines."""
        apart: dict[FurnitureKey, list[bool]] = {}
        for page in raw["pages"]:
            held = {s["id"] for _, _, run in runs_of[page["index"]] for s in run}
            words = [s for s in page["spans"] if s["text"].strip() and s["id"] not in held and upright(s)
                     and s["size"] <= body + 0.05 and not in_band(s, page["size"][1])]
            baselines = [s["origin"][1] for s in words]
            for key, _, run in runs_of[page["index"]]:
                apart.setdefault(key, []).append(bool(words) and (
                    max(s["bbox"][2] for s in run) <= min(s["bbox"][0] for s in words)
                    or min(s["bbox"][0] for s in run) >= max(s["bbox"][2] for s in words))
                    and not any(abs(run[0]["origin"][1] - y) <= ROW_SLACK for y in baselines))
        kept = {key for key, found in apart.items() if 2 * sum(found) >= len(found)}
        return {i: [r for r in runs if r[0] in kept] for i, runs in runs_of.items()}

    def steady(runs_of: dict[int, list[WordRun]], found: dict[int, frozenset[str]]) -> dict[int, frozenset[str]]:
        """Of the runs `found` repeated, those on every page in one colour: the layout's."""
        colours: dict[FurnitureKey, set[tuple[str, ...]]] = {}
        pages: dict[FurnitureKey, list[int]] = {}
        for page in raw["pages"]:
            for key, _, run in runs_of[page["index"]]:
                if all(s["id"] in found[page["index"]] for s in run):
                    colours.setdefault(key, set()).add(tuple(s["color"] for s in run))
                    pages.setdefault(key, []).append(page["index"])
        kept = {key for key, ps in pages.items() if len(colours[key]) == 1
                and sorted(ps) == sorted(page["index"] for page in raw["pages"])}
        return {page["index"]: frozenset(s["id"] for key, _, run in runs_of[page["index"]] if key in kept for s in run)
                for page in raw["pages"]}

    def repeated(runs_of: dict[int, list[WordRun]]) -> dict[int, frozenset[str]]:
        """Page index -> the spans of its runs found at one place on half the frames and three."""
        seen: dict[FurnitureKey, list[tuple[str | None, float]]] = {}
        for page in raw["pages"]:
            for key, x0, _ in runs_of[page["index"]]:
                seen.setdefault(key, []).append((page.get("label"), x0))
        at: dict[FurnitureKey, float] = {}  # a repeated run -> where it usually starts
        for key, places in seen.items():
            x = statistics.median(x0 for _, x0 in places)
            if len({label for label, x0 in places if abs(x0 - x) <= 0.5 * key[2]}) >= max(3, 0.5 * frames):
                at[key] = x
        return {page["index"]: frozenset(s["id"] for key, x0, run in runs_of[page["index"]]
                                         if key in at and abs(x0 - at[key]) <= 0.5 * key[2] for s in run)
                for page in raw["pages"]}
    frames = len({page.get("label") for page in raw["pages"]})
    if frames < 3:
        return {}
    band = repeated({page["index"]: word_runs(banded(page)) for page in raw["pages"]})
    side_runs = {page["index"]: word_runs(on_side(page)) for page in raw["pages"]}
    side = steady(side_runs, repeated(side_runs))
    margin = repeated(outside_text({page["index"]: in_margin(page) for page in raw["pages"]}))
    found = {page["index"]: band[page["index"]] | side[page["index"]] | margin[page["index"]] for page in raw["pages"]}
    under = underlay(raw, body, found, repeated({page["index"]: word_runs(page["spans"]) for page in raw["pages"]}))
    return {page["index"]: found[page["index"]] | under[page["index"]] for page in raw["pages"]}


def word_runs(spans: list[RawSpan]) -> list[WordRun]:
    """The runs of words among `spans` (`furniture`): spans of one size on one baseline, no
    more than 1.5 em apart."""
    words = sorted((s for s in spans if s["text"].strip()), key=lambda s: (round(s["size"], 1), s["origin"][1]))
    # (rows by baseline: a caption overprinting the footline a few tenths higher is a row
    # of its own, not words between the footline's)
    rows: list[list[RawSpan]] = []
    for s in words:
        if rows and round(rows[-1][-1]["size"], 1) == round(s["size"], 1) and s["origin"][1] - rows[-1][-1]["origin"][1] <= 0.1:
            rows[-1].append(s)
        else:
            rows.append([s])
    runs: list[list[RawSpan]] = []
    for row in rows:
        runs.append([])
        for s in sorted(row, key=lambda s: s["bbox"][0]):
            if runs[-1] and s["bbox"][0] - runs[-1][-1]["bbox"][2] > 1.5 * s["size"]:
                runs.append([])
            runs[-1].append(s)
    return [((" ".join(s["text"].strip() for s in run), round(run[0]["bbox"][1]), round(run[0]["size"], 1)),
             run[0]["bbox"][0], run) for run in runs]


def underlay(raw: RawDoc, body: float, found: dict[int, frozenset[str]],
             repeated: dict[int, frozenset[str]]) -> dict[int, frozenset[str]]:
    """Page index -> its spans of runs `repeated` at one place (anywhere; not furniture
    already, `found`) that lie under the frame: set at `UNDERLAY_SIZE` of the body or larger,
    on every page holding one drawn among the repeated words the page opens on (a background
    template's: a turned label down its side panel, then the watermark's letters, a run each),
    before the first word of the frame's own, and on one page at least with such a word drawn
    over it. A background template's watermark ('CONFIDENTIAL' at 42.8 pt in light grey across
    the middle of every frame, drawn first, the items over it) was a body box on every slide,
    made after the items and so over them; as furniture it is the layout's, under every slide's
    words. A frame title repeated on several frames is drawn first too where no headline is
    drawn before it, but no word is drawn over it. Nor is a diagram four frames repeat under one
    title, one of them printing a note over its 'Model' label (codereview11: as furniture the
    label was baked, and the diagram a picture on every frame): the label, drawn after the
    repeated title and before the note, is set at the body size. Below `UNDERLAY_SIZE` a run
    is one only when `faint` as well: codereview12's \\LARGE 'CONFIDENTIAL DRAFT' at black!12
    (17.2 pt, 1.58x the body) was a body box over every slide's words, and on one its line's
    main run, the paragraph's last word a script of it; the 'Model' label is black on its
    box."""
    runs_of = {page["index"]: [run for run in word_runs([s for s in page["spans"] if s["id"] in repeated[page["index"]]
                                                         and s["id"] not in found[page["index"]]])
                               if run[0][2] >= UNDERLAY_SIZE * body
                               or run[0][2] > body + 0.05 and all(faint(page, s) for s in run[2])] for page in raw["pages"]}
    first: dict[FurnitureKey, bool] = {}  # a run -> drawn before the frame's words on every page
    over: set[FurnitureKey] = set()  # runs a frame's word is drawn over somewhere
    texture_of: dict[FurnitureKey, tuple[str, str, float] | None] = {}  # a faint run's one look
    for page in raw["pages"]:
        i = page["index"]
        words = [s for s in page["spans"] if s["text"].strip() and s["id"] not in found[i]]
        # A faint word in the look of a candidate's own does not end the opening: a background
        # texture's rows (concrete's cgauss, 164 FontAwesome glyphs at 16.9 pt in #3d553d on
        # #364d36) are runs of their own, and one whose glyphs a page draws merged or partly
        # hidden repeats nowhere; the opening ended there (word 25 of 164) and every later row
        # was the frame's own, icons that became figures swallowing the list.
        texture = {_look(s) for _, _, run in runs_of[i] for s in run if faint(page, s)}
        opening = next((k for k, s in enumerate(words) if s["id"] not in repeated[i]
                        and not (_look(s) in texture and faint(page, s))), len(words))
        block = {s["id"] for s in words[:opening]}  # the repeated words the page opens on
        own = words[opening:]
        for key, _, run in runs_of[i]:
            first[key] = first.get(key, True) and all(s["id"] in block for s in run)
            looks = {_look(s) if faint(page, s) else None for s in run}
            texture_of[key] = looks.pop() if len(looks) == 1 else None
            x0, y0 = min(s["bbox"][0] for s in run), min(s["bbox"][1] for s in run)
            x1, y1 = max(s["bbox"][2] for s in run), max(s["bbox"][3] for s in run)
            if any(s["bbox"][0] < x1 and s["bbox"][2] > x0 and s["bbox"][1] < y1 and s["bbox"][3] > y0 for s in own):
                over.add(key)
    # A texture's rows lie under the frame together: a row no frame's word reaches is the
    # texture's as much as one under the list.
    under = {look for key, look in texture_of.items() if key in over and look is not None}
    return {page["index"]: frozenset(s["id"] for key, _, run in runs_of[page["index"]]
                                     if first[key] and (key in over or texture_of[key] in under) for s in run)
            for page in raw["pages"]}


def _look(span: RawSpan) -> tuple[str, str, float]:
    """A span's font, colour and size: what a background texture's glyphs share."""
    return span["font"], span["color"], round(span["size"], 1)


def classify_page(page: RawPage, body: float) -> ir.Slide:
    """One page's slide, classified alone (it knows no deck furniture: `classify_deck_page`)."""
    return classify_deck_page(page, body, frozenset(), "")


TEXTURE_GLYPHS = 20  # faint icon glyphs of one look a background texture sets on a page at least (cgauss: 58-164)
TEXTURE_ROWS = 3     # ... on this many rows at least (cgauss: 10)
TEXTURE_OWN_ROWS = 0.25  # the most of a texture's rows that share a baseline with words that show (cgauss: 0-0.2)
ROW_SLACK = 0.5      # pt: a glyph this near a word's baseline stands on its row


def texture_glyphs(page: RawPage) -> frozenset[str]:
    """Ids of the page's icon glyphs that are a background texture: too faint to see on their
    own (`faint`), `TEXTURE_GLYPHS` or more of one look (font, colour, size) over
    `TEXTURE_ROWS` rows of their own - no more than `TEXTURE_OWN_ROWS` of them on the baseline
    of a word that shows. They are the deck's furniture also where `furniture` cannot tell, a
    row the page draws otherwise than the frames around it (merged, or partly under a picture)
    repeating nowhere. concrete's cgauss sets FontAwesome in #3d553d on #364d36 (1.13); such a
    row was a math hole and lines of U+FFFD around a picture, one with a sidebar's icon the
    frame's title. A faint icon of the frame's own is no texture: a Quarto callout's or a traffic
    light's are one to three glyphs, and a table's (an availability grid's gray!30 \\faCircle,
    26 on 5 rows; a rating's empty stars) stand on its rows' baselines, every one."""
    looks: dict[tuple[str, str, float], list[RawSpan]] = {}
    words: list[float] = []
    for s in page["spans"]:
        if font_info(s["font"]).family == "icon" and faint(page, s):
            looks.setdefault(_look(s), []).append(s)
        elif s["text"].strip() and not faint(page, s):
            words.append(s["origin"][1])
    out: set[str] = set()
    for spans in looks.values():
        rows = {round(s["origin"][1], 1) for s in spans}
        shared = sum(any(abs(row - w) <= ROW_SLACK for w in words) for row in rows)
        if len(spans) >= TEXTURE_GLYPHS and len(rows) >= TEXTURE_ROWS and shared <= TEXTURE_OWN_ROWS * len(rows):
            out |= {s["id"] for s in spans}
    return frozenset(out)


def classify_deck_page(page: RawPage, body: float, furniture: frozenset[str], doc_title: str) -> ir.Slide:
    """One page's slide, `furniture` its spans that are the deck's (`furniture`), `doc_title` the
    title a title page there shows (`PageState.doc_title`); a page the classifier trips over stays
    a picture as a whole. A page whose objects say what they are
    (adopt's slides.sty marks) is read from its marks (`marked.py`), taken as a slide once it
    holds what `ir.Slide` says (`ir.slide_of`)."""
    from . import marked
    if marked.has_marks(page):
        try:
            return ir.slide_of(marked.classify_marked(page, body))
        except Exception as e:  # the marks are a hint: the page still reads as before
            print(f"warning: page {page['index'] + 1}: marked read-back failed ({type(e).__name__}: {e}); "
                  f"classified without marks")
    try:
        classifier = PageClassifier(page, body)
        classifier.furniture = furniture | texture_glyphs(page)
        classifier.doc_title = doc_title
        return classifier.classify()
    except Exception as e:  # never lose a whole deck to one odd page
        print(f"warning: page {page['index'] + 1}: classification failed ({type(e).__name__}: {e}); "
              f"kept as a picture")
        spans = page["spans"]
        return {
            "page": page["index"], "frame": page["label"], "label": page.get("frame_label"), "size": page["size"],
            "notes": page.get("notes"),
            "elements": [], "theme_texts": [], "panels": [], "figure_regions": [],
            "left_in_background": [{"reason": "error", "spans": [s["id"] for s in spans],
                                    "bboxes": [s["bbox"] for s in spans]}] if spans else [],
            "stats": {"chars": sum(len(s["text"].strip()) for s in spans), "chars_native": 0},
        }


def classify(raw: RawDoc) -> ir.Deck:
    """deck.json for a raw.json, as `ir.Deck` (`ir.deck_json` writes it)."""
    body = body_size(raw)
    furniture_of = furniture(raw, body)
    title = raw["source"].get("title", "")
    slides = [classify_deck_page(page, body, furniture_of.get(page["index"], frozenset()), title if k < 2 else "")
              for k, page in enumerate(raw["pages"])]
    literal_list_numbers(slides)
    mark_title_page(slides, title)
    mark_big_headings(slides, body)
    layout_texts = promote_theme_text(slides)
    chars = sum(s["stats"]["chars"] for s in slides)
    native = sum(s["stats"]["chars_native"] for s in slides)
    return {
        "version": 1, "source": raw["source"], "body_size": body,
        "stats": {"chars": chars, "chars_native": native, "native_share": round(native / chars, 3) if chars else 0},
        "layout_texts": layout_texts,
        "slides": slides,
    }
