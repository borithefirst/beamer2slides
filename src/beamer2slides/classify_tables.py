"""PageClassifier's tables: ruled, shaded and rule-less grids of text that become native tables."""

import re
import statistics
import unicodedata
from dataclasses import dataclass, replace
from typing import Literal

from .classify_model import Fraction, Line, Rect, Span, rule_limit, small_image, stand_in, union_all
from .classify_state import Fill, PageState, Rule
from .classify_text import (BULLET_GLYPHS, FRACTION_SLASH, SENTENCE_END, cell_runs, family_of, is_mono, justified_cells,
                            line_end, look, span_runs, with_text)
from .classify_turned import line_text, sloped_lines, span_frame
from .fonts import font_info
from .ir import Align, Border, Column, DiagramElement, ImageElement, Merge, Run, TableElement, element_json
from .raw_types import RawColor, RawSpan
from .typing_compat import assert_never

Chunk = tuple[int, int, list[Span]]
"""A table's chunk: (row index in the grid's rows, rows it spans, its words)."""


@dataclass(frozen=True, kw_only=True)
class Ruling:
    """What makes a figure cluster a table (`TablesMixin.table_ruling`): the region its words
    are taken from (the cluster, grown along side rules that run on past its rules:
    `sides_run_on`), its frame, its horizontal and vertical rules, its cell shading and the
    balls of the list items in its cells (`item_ball`)."""
    reach: Rect
    frame: Rect
    horizontal: list[Rule]
    vertical: list[Rule]
    fills: list[Fill]
    balls: list[Rect]


@dataclass(frozen=True, kw_only=True)
class ReadTable:
    """A native table (`TablesMixin.table_from`) and the pictures set over its cells: glyphs of
    an icon font with no Unicode (fontawesome5's \\faTimes reads U+FFFD where its \\faCheck reads
    '✓'), each alone in its cell, which is left empty, or opening or closing its words, over a
    hole in them (`icon_cell`), and inline \\includegraphics set between a cell's words, the image
    over a hole between them. Refused for that one glyph, a status table of words and ticks was
    one picture (engtalk-1, talks-1). emit moves each where Slides sets its cell
    (`emit_tables.cell_picture_shifts`)."""
    table: TableElement
    pictures: list[ImageElement]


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
    return head_table(rule, spans) is not None


def head_table(rule: Rect, spans: list[RawSpan]) -> Rect | None:
    """The box of the head row and the rows under a lone head rule (`head_rule`), None when
    it is none. The table's figure region reaches over them as two rules' span does: on the
    rule alone its rows were its labels only while short (`short_label`), and a {lrr}
    tabular's "0.761 25 600 000" stayed text, a plain table set over the ruled one
    (hline.pdf)."""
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
        return None
    head_row = above[-1]
    head = cells(head_row)
    if head is None or len(head) < 2:
        return None
    k = next(i for i, r in enumerate(rows) if r is head_row)
    body: list[list[tuple[float, float]]] = []
    for prev, row in zip(rows[k:], rows[k + 1:]):
        found = cells(row)
        if row[0]["origin"][1] - prev[0]["origin"][1] > ROW_PITCH_EM * row[0]["size"] or not found:
            break
        if not all(any(a < hx1 and hx0 < b for hx0, hx1 in head) for a, b in found):
            break
        body.append(found)
    if sum(1 for row in body if len(row) >= 2) < 2:
        return None
    held = [Rect.of(w["bbox"]) for row in rows[k:k + 1 + len(body)] for w in row
            if rule.x0 - 0.5 <= w["bbox"][0] and w["bbox"][2] <= rule.x1 + 0.5]
    return union_all([rule, *held])


class TablesMixin(PageState):
    """PageClassifier's tables (the first of its mixins: they call no other)."""

    def table_hairlines(self) -> set[str]:
        """Rules of a table wider than half the page, which `is_decoration` would take for theme
        hairlines: two or more rules of one extent, touching no page edge, with rows of text
        between them (or between side rules running on past them: `sides_run_on`) - at least two
        rows, one of them cells set more than an em apart (`cells_apart`: pseudocode's gaps after
        its line numbers and before its comments are none) - and no text running out past their
        ends. (A \\centering booktabs table in a 4:3 frame is often
        0.55-0.7 of the page wide; left as decoration its rules stayed in the background and its
        cells became text boxes that overlapped and reflowed across columns.)"""
        rules: dict[tuple[int, int], list[tuple[str, Rect]]] = {}
        thick = rule_limit(self.body)
        for d in self.raw["drawings"]:
            r = Rect.of(d["bbox"])
            # (an overfull table's rules start at its margin and run off the page's right edge,
            # where TeX lets an overfull line go: r2_tables_v2 slide 6, r2_tables_v3 slide 2 fell
            # apart into free text; theme hairlines touch the left edge or both)
            if d["id"] in self.decor_ids or r.w < 0.5 * self.W or \
                    r.x0 <= 1 or r.y0 <= 1 or r.y1 >= self.H - 1:
                continue
            if (d["type"] == "s" and d["items"] == "l" and r.h <= 1.0) or \
                    (d["type"] == "f" and d["items"] == "re" and r.h <= thick):
                rules.setdefault((round(r.x0), round(r.x1)), []).append((d["id"], r))
        out: set[str] = set()
        cells = [Rect.of(d["bbox"]) for d in self.raw["drawings"] if d["type"] == "f" and d["items"] == "re"
                 and d.get("fill_opacity", 1.0) >= 0.99 and min(Rect.of(d["bbox"]).w, Rect.of(d["bbox"]).h) > 3
                 and Rect.of(d["bbox"]).w < 0.5 * self.W]
        for group in rules.values():
            if len(group) == 1:
                # One \hline over a row of shaded cells (a heatmap's header rule), or under a
                # head row of cells over rows of them (`head_rule`): the table's. (A {lrr}
                # tabular's head rule 183.8 pt wide on a 362.8 pt page stayed a hairline baked
                # into the background, the table native without it: hline.pdf, fr1 p2.)
                _, r = group[0]
                row = [f for f in cells if min(abs(f.y0 - r.cy), abs(f.y1 - r.cy)) <= 0.6 and r.x0 - 1 <= f.x0 and f.x1 <= r.x1 + 1]
                if len(row) >= 2 or head_rule(r, self.raw["spans"]):
                    out.add(group[0][0])
                continue
            x0, x1 = min(r.x0 for _, r in group), max(r.x1 for _, r in group)
            y0, y1 = min(r.cy for _, r in group), max(r.cy for _, r in group)
            # (a longtable's ruled head over rows between side rules running on: its rows count)
            run_on = self.sides_run_on(Rect(x0, y0, x1, y1))
            y0, y1 = run_on.y0, run_on.y1
            rows = self.rows_between(Rect(x0, y0, x1, y1))
            comments = block_comments(rows, x1)
            if len(rows) >= 2 and any(cells_apart(row, comments) for row in rows):
                out |= {i for i, _ in group}
        return out

    def rows_between(self, frame: Rect) -> list[list[RawSpan]]:
        """The words between a group of rules' first and last (frame: their extent), by row,
        each row left to right; none when no word lies there or one runs out past the rules'
        ends (prose under a rule, no table's)."""
        x0, y0, x1, y1 = frame.as_list()
        inside = [s for s in self.raw["spans"] if s["text"].strip() and y0 < (s["bbox"][1] + s["bbox"][3]) / 2 < y1
                  and s["bbox"][0] < x1 and x0 < s["bbox"][2]]
        if any(s["bbox"][0] < x0 - 1 or s["bbox"][2] > x1 + 1 for s in inside):
            return []
        rows: list[list[RawSpan]] = []
        for s in sorted(inside, key=lambda s: s["origin"][1]):
            if rows and abs(rows[-1][0]["origin"][1] - s["origin"][1]) <= 0.3 * s["size"]:
                rows[-1].append(s)
            else:
                rows.append([s])
        return [sorted(row, key=lambda s: s["bbox"][0]) for row in rows]

    def frames_pseudocode(self, group: list[Rule]) -> bool:
        """A group of rules (`table_rules`) is a ruled algorithm float's (`pseudocode_rows`)."""
        frame = union_all(r.rect for r in group)
        return pseudocode_rows(self.rows_between(frame), frame.x1)

    def fill_grid(self, c: Rect) -> list[Rect]:
        """Opaque rectangles tiling a grid inside c, edge to edge: the \\cellcolor / \\rowcolor
        shading of a table that has fewer than two full rules (a heatmap, \\rowcolors stripes).
        Two or more rows and columns of them; empty when there is no such grid."""
        box = c.expand(0.5)
        fills = [Rect.of(d["bbox"]) for d in self.raw["drawings"]
                 if d["type"] == "f" and d["items"] == "re" and d.get("fill_opacity", 1.0) >= 0.99
                 and d["id"] not in self.decor_ids and box.contains_rect(Rect.of(d["bbox"]), tol=0.5)
                 and Rect.of(d["bbox"]).w * Rect.of(d["bbox"]).h < 0.95 * self.W * self.H
                 and min(Rect.of(d["bbox"]).w, Rect.of(d["bbox"]).h) > 3]
        if len(fills) < 4:
            return []

        def beside(a: Rect, b: Rect) -> bool:
            side = (abs(a.x1 - b.x0) <= 0.6 or abs(b.x1 - a.x0) <= 0.6) and min(a.y1, b.y1) - max(a.y0, b.y0) > 0.5 * min(a.h, b.h)
            above = (abs(a.y1 - b.y0) <= 0.6 or abs(b.y1 - a.y0) <= 0.6) and min(a.x1, b.x1) - max(a.x0, b.x0) > 0.5 * min(a.w, b.w)
            return side or above
        if not all(any(beside(a, b) for b in fills if b is not a) for a in fills):
            return []
        xs = sorted({round(v) for f in fills for v in (f.x0, f.x1)})
        ys = sorted({round(v) for f in fills for v in (f.y0, f.y1)})
        return fills if len(xs) >= 3 and len(ys) >= 3 else []

    @staticmethod
    def splits_cells(diagram: DiagramElement, label_spans: list[Span]) -> bool:
        """A diagram node holding words on both sides of a vertical line that crosses it: the
        cells of a ruled table row (or the fields of a record node), which one node sets as one
        paragraph, the words run together across the rules."""
        verticals = [ln for ln in diagram["lines"] if "via" not in ln and abs(ln["from"][0] - ln["to"][0]) < 0.05]
        for n in diagram["nodes"]:
            if not n["shape"]:
                continue
            r = Rect.of(n["bbox"])
            words = [s for s in label_spans if r.contains_rect(s.rect, tol=0.5)]
            for ln in verticals:
                x, (y0, y1) = ln["from"][0], sorted((ln["from"][1], ln["to"][1]))
                if r.x0 + 1 < x < r.x1 - 1 and any(y0 <= s.rect.cy <= y1 and s.rect.x1 <= x for s in words) and \
                        any(y0 <= s.rect.cy <= y1 and s.rect.x0 >= x for s in words):
                    return True
        return False

    def table_from(self, c: Rect, label_spans: list[Span], text_rects: list[Rect], index: int) -> ReadTable | None:
        """A figure cluster that is really a plain table: text framed by horizontal rules of
        equal extent and nothing else. Returns a native table element and the pictures over its
        cells (`ReadTable`), or None.

        In steps: the rules and shading that frame it (`table_ruling`); its words by row, with
        its \\multirow rows and wrapped cells (`TableRows`), and the columns their chunks fall
        into; cells and merges (`place_cells`) and each column's alignment (`column_info`); a
        wrapped cell's lines joined into one cell (`TableCells.join_wrapped`); borders
        (`table_borders`) and row heights (`row_heights`); and last whether Slides can set the
        table where it stands."""
        ruling = self.table_ruling(c)
        if ruling is None:
            return None
        c, frame, horizontal, vertical, fills = ruling.reach, ruling.frame, ruling.horizontal, ruling.vertical, ruling.fills
        box = c.expand(0.5)
        spans = [s for s in label_spans if box.contains_rect(s.rect, tol=0.5)]
        # (column heads turned to fit many columns, `column_head`: no cell's words. Turned a
        # quarter, \rotatebox{90}{Accuracy}, a turned text box over the empty cell,
        # `rotated_texts`; sloped, \rotatebox{60}, a picture over it, each glyph of its line,
        # out of the box too - its font box reaches over the top rule)
        raws = {r["id"]: r for r in self.raw["spans"]}
        turned = [s for s in spans if not s.horizontal and s.id in raws and abs(raws[s.id]["dir"][0]) < 0.01]
        framed = [(s, f) for s in label_spans if not s.horizontal and s.id in raws
                  for f in [span_frame(raws[s.id])] if f is not None]
        sloped = [line for line in sloped_lines(framed) if any(box.contains_rect(s.rect, tol=0.5) for s, _ in line)]
        heads = [[s for s, _ in line] for line in sloped]
        feet = [line[0][1].origin for line in sloped]
        spans = [s for s in spans if not any(s is t for t in turned + [h for head in heads for h in head])]
        # (a list item's ball: written as its bullet character, the picture left out of the background)
        balls = [b for ball in ruling.balls for b in [ball_bullet(ball, spans)] if b is not None]
        if len(balls) < len(ruling.balls):
            return None
        spans = sorted(spans + balls, key=lambda s: s.baseline)
        icons = [s for s in spans if cell_icon(s)]
        # (an icon beside words in its cell - "✓ done": a hole in the cell's text, `icon_cell`;
        # alone in its cell, it leaves the cell empty; an inline picture's stand-in stands
        # between words, `join_inline_pictures`)
        words = [s for s in spans if s not in icons]
        beside = [s for s in icons if stand_in(s) or words and beside_words(s, words, max(o.size for o in words))]
        icons = [s for s in icons if s not in beside]
        spans = [s for s in spans if s not in icons]
        if not words or any(not s.horizontal or s.font.upper().startswith("CMEX") or
                            ("�" in s.text and s not in beside) for s in spans) or \
                any(box.contains_rect(b, tol=0.5) for b in self.bars):  # big operators, fractions: keep the picture
            return None
        # (a cell's \sqrt{x}: its sign on the row, its bar no rule of the table's)
        radicals = cell_radicals(horizontal, spans)
        if radicals is None:
            return None
        horizontal = [h for h in horizontal if not any(h is r.bar for r in radicals)]
        spans = sorted(radical_signs(spans, radicals), key=lambda s: s.baseline)
        rows = TableRows(spans, vertical)
        if any(i - 1 in rows.between for i in rows.between) or numbered_listing(rows.rows):
            return None
        rows.find_items(horizontal)
        size = rows.size
        # (a cell's inline fraction: its bar is no rule of the table's)
        fractions = cell_fractions(horizontal, spans, size)
        horizontal = [h for h in horizontal if not any(h.rect is f[0] for f in fractions)]
        rows.find_wrapped(horizontal)
        partial = [h for h in horizontal if h.rect.x0 > frame.x0 + 1.5 or h.rect.x1 < frame.x1 - 1.5]
        items, columns, reach = rows.chunks(partial)
        if not columns:
            return None
        if any(f.rect.x0 < frame.x0 - 1.5 or f.rect.x1 > frame.x1 + 1.5 for f in fills):
            return None  # shading beyond the table: a coloured box around it
        bounds = column_bounds(frame, columns, vertical, fills)
        placed = place_cells(items, bounds, rows.grid_rows(), reach)
        if placed is None:
            return None
        n_cols = len(columns)
        # (a list's lines start at its marks, inside the column: they say nothing of its alignment)
        listed = {id(s) for j in rows.listed for s in rows.rows[j]}
        col_info = column_info(columns, replace(placed, placed=[[ch for ch in col if id(ch[0]) not in listed]
                                                                for col in placed.placed]))
        align_merges(placed, col_info)
        joined, continued, col_info = placed.join_broken(
            {sum(1 for j in range(i) if j not in rows.between) for i in rows.continued}, col_info, horizontal,
            vertical, size)
        cells = joined.join_wrapped(continued)
        n_rows = len(cells.rows)
        baselines = [line_base(row) for row in cells.rows]
        if not all(column_head((t.rect.cx, t.rect.cx), t.rect, t.rect, t.size, columns, horizontal, baselines, words)
                   for t in turned) or \
                not all(column_head((r.x0, r.x1), r, Rect(x, y, x, y), head[0].size, columns, horizontal, baselines, words)
                        for head, (x, y) in zip(heads, feet) for r in [union_all(s.rect for s in head)]):
            return None
        ruled = table_borders(horizontal, vertical, frame, bounds, columns, baselines, size)
        if ruled is None:
            return None
        rules, borders = ruled
        heights = row_heights(baselines, cells.last_line, cells.row_lines, size)
        bottom = slides_bottom(baselines, heights, cells.row_lines, size, self.W)
        grown = Rect(frame.x0, frame.y1, frame.x1, bottom)
        # (a table Slides sets shorter than the PDF's grows over nothing: upside down, `grown`
        # met a region reaching from the table's rules into a legend of icons 1 pt under them,
        # and the table was a picture, talks-2)
        if bottom > self.H - 2 or bottom > frame.y1 and (
                any(t.intersects(grown) for t in text_rects) or
                any(reg.intersects(grown) and not c.expand(0.5).contains_rect(reg, tol=0.5) for reg in self.regions)):
            return None

        broken = set(cells.broken)
        held = [[broken_cell(lines, fractions) if (r, cc) in broken else icon_cell(lines, fractions)
                 for cc, lines in enumerate(row)] for r, row in enumerate(cells.cell_lines)]
        if any(None in row for row in held):
            return None  # (an icon between a cell's words, or in a wrapped cell: kept a picture)
        cell_text = [[cell for cell in row if cell is not None] for row in held]
        page_color = next((d["fill"].lower() for d in self.raw["drawings"] if d["type"] == "f" and d["fill"]
                           and Rect.of(d["bbox"]).w * Rect.of(d["bbox"]).h >= 0.95 * self.W * self.H), "#ffffff")
        # [row, col, where each line after the first starts in the cell's text]: emit makes the
        # column wide enough for every line of the PDF, a hyphenated word whole.
        wrapped = [(r, cc, starts) for r, row in enumerate(cell_text) for cc, (_, starts) in enumerate(row) if starts]
        set_justified = {cc for cc in range(n_cols) if col_info[cc]["align"] == "left" and justified_cells(
            [cells.cell_lines[r][c2] for r, c2, _ in wrapped if c2 == cc], columns[cc][1])}
        justified = [(r, cc) for r, cc, _ in wrapped if cc in set_justified]
        bands = row_bands([f for f in fills if f.color.lower() != page_color], baselines)
        merges, extent_of = cells.merges, cells.extent_of
        table: TableElement = {
            "id": f"p{self.raw['index']}tab{index}", "kind": "table", "role": "table",
            "bbox": c.expand(1.0).as_list(), "frame": frame.as_list(), "size": round(size, 2),
            "row_baselines": [round(b, 2) for b in baselines],
            "row_heights": [round(p, 2) for p in heights],
            **({"row_lines": cells.row_lines} if any(k > 1 for k in cells.row_lines) else {}),
            **({"wrapped": wrapped} if wrapped else {}),
            # [row, col] of the cells TeX centres on the lines of a cell beside them broken by
            # hand (`join_broken`): emit sets them in the middle of their row, as a \multirow.
            **({"middle": [(r, cc) for r, cc in cells.middle]} if cells.middle else {}),
            # [row, col] of wrapped cells set justified (a tabularx X, a p{} column): emit writes
            # them JUSTIFIED, their lines out to the PDF's edge.
            **({"justified": justified} if justified else {}),
            "columns": col_info,
            "bounds": [round(b, 2) for b in bounds],
            "cells": [[runs for runs, _ in row] for row in cell_text],
            "merges": merges,
            # Where each merged cell's words run (by its index in merges): emit indents a flush
            # cell spanning columns as the PDF does. (Kept out of the merges themselves: sync
            # compares those with the base's to refill a table in place.)
            **({"merge_x": [(round(extent_of[k][0], 2), round(extent_of[k][1], 2)) for k in range(len(merges))]}
               if merges else {}),
            "rules": [{"row": min(k, n_rows - 1), "position": "TOP" if k < n_rows else "BOTTOM",
                       "color": r.color, "weight": round(r.weight, 2), "y": round(r.rect.cy, 2)}
                      for r in rules for k in [row_boundary(baselines, r.rect.cy)]],
            "borders": borders,
            # Shading per cell: the rows whose baseline and the columns whose middle it covers.
            # (white \rowcolors stripes on an off-white page show: only the page's own colour
            # is left out)
            "fills": [{"row": rr, "col": cc, "color": f.color}
                      for f in fills if f.color.lower() != page_color
                      for rr, b in enumerate(baselines) if f.rect.y0 <= b <= f.rect.y1
                      for cc in range(n_cols) if f.rect.x0 <= (bounds[cc] + bounds[cc + 1]) / 2 <= f.rect.x1],
            **({"bands": bands} if bands else {}),
            "spans": [s.id for s in spans if not any(s is b for b in balls) and s not in beside],
        }
        # A table Slides cannot set on the page, its columns closed up to their words and its
        # text at emit.TABLE_MIN_SHRINK (an overfull table far wider than the page), stays a
        # picture: native, it ran off the slide's edge and lost its last columns.
        from .emit import table_fits  # (emit imports this module)
        pictured = sorted(icons + beside, key=lambda s: (s.baseline, s.rect.x0))
        if not table_fits(element_json(table), self.W) or \
                any(not bounds[0] <= r.cx <= bounds[-1] for r in [s.rect for s in pictured] +
                    [union_all(s.rect for s in head) for head in heads]):
            return None
        # (on top of the table: a picture can join no group a table is in)
        pictures: list[ImageElement] = []
        for k, s in enumerate(pictured):
            picture: ImageElement = {"id": f"{table['id']}i{k}", "kind": "image", "role": "icon",
                                     "bbox": s.rect.expand(0.5).as_list(), "spans": [s.id]}
            image = self.inline_pictures.get(s.id) if stand_in(s) else None
            if image is not None:
                # (an inline picture: the image on its own box, as a text box's hole has it,
                # which render may write as the author's file, `render.embedded_picture`)
                picture["bbox"] = next(list(im["bbox"]) for im in self.raw["images"] if im["id"] == image)
                picture["image"] = image  # (its stand-in span, no page object, leaves the spans: `classify`)
            pictures.append(picture)
        # A sloped head: its line's glyphs, moved with its column as an icon over an empty cell
        # is, from under the rule above it (its glyphs' font boxes reach over the rule, their ink
        # does not: cropped from there, the picture held a piece of the rule the table draws).
        for k, (line, head, (x, y)) in enumerate(zip(sloped, heads, feet)):
            r = union_all(s.rect for s in head).expand(0.5)
            over = [h.rect.cy + h.weight / 2 + 0.25 for h in horizontal if h.rect.x0 <= x <= h.rect.x1 and h.rect.cy < y]
            pictures.append({"id": f"{table['id']}i{len(pictured) + k}", "kind": "image", "role": "icon",
                             "bbox": Rect(r.x0, max([r.y0, *over]), r.x1, r.y1).as_list(),
                             "spans": [s.id for s in head], "alt": line_text(line)})
        return ReadTable(table=table, pictures=pictures)

    def sides_run_on(self, frame: Rect) -> Rect:
        """frame, the extent of a group of equal rules, grown along vertical rules that run on
        from both its ends past its first or last rule: a longtable broken across frames, whose
        head is ruled above and below and whose rows hang between the side rules with no rule
        under them (real_africa-remote-sens-30 slide 8: the head alone was taken for a table,
        the side rules for two pictures, and the rows set as column text boxes off their rows).
        frame itself when no rule runs on from both ends."""
        thick = rule_limit(self.body)
        pieces = [r for d in self.raw["drawings"] for r in [Rect.of(d["bbox"])]
                  if d["id"] not in self.decor_ids and r.h >= 3 and
                  ((d["type"] == "s" and d["items"] == "l" and r.w <= 1.0) or (d["type"] == "f" and d["items"] == "re" and r.w <= thick))]

        def reach(x: float, y: float, step: Literal["down", "up"]) -> float:
            side = [r for r in pieces if abs(r.cx - x) <= 1.0]
            moved = True
            while moved:
                moved = False
                for r in side:
                    match step:
                        case "down":
                            if r.y0 <= y + 1.0 and r.y1 > y + 0.01:
                                y, moved = r.y1, True
                        case "up":
                            if r.y1 >= y - 1.0 and r.y0 < y - 0.01:
                                y, moved = r.y0, True
                        case _:
                            assert_never(step)
            return y
        y1 = min(reach(frame.x0, frame.y1, "down"), reach(frame.x1, frame.y1, "down"))
        y0 = max(reach(frame.x0, frame.y0, "up"), reach(frame.x1, frame.y0, "up"))
        # (a ruled table's side rules end half a rule past its first and last: no run on)
        return Rect(frame.x0, y0 if y0 < frame.y0 - 1 else frame.y0, frame.x1, y1 if y1 > frame.y1 + 1 else frame.y1)

    def table_ruling(self, c: Rect) -> Ruling | None:
        """The rules and shading that make the cluster c a table (`Ruling`). None when there are
        no such rules, or c holds an image or any other drawing."""
        groups = [g for g in self.table_rules if c.expand(1).contains_rect(union_all(r.rect for r in g), tol=0.5)]
        # Fewer than two full rules, but cell shading edge to edge (a heatmap, \rowcolors): the
        # shading and the rules there are frame the table.
        grid: list[Rect] = [] if groups else self.fill_grid(c)
        if grid:
            frame = union_all(grid)
        elif groups:
            # \cline{2-3} twice over the same columns is a group of equal-extent rules of its own:
            # inside the widest group's frame it is one of that table's partial rules, not a second
            # table (refused, the grid became a diagram with each row's words in one box).
            outer = max(groups, key=lambda g: (union_all(r.rect for r in g).w, len(g)))
            frame = union_all(r.rect for r in outer)
            if any(g is not outer and not frame.expand(1).contains_rect(union_all(r.rect for r in g), tol=0.5) for g in groups):
                return None
            if any(g not in groups and union_all(r.rect for r in g).expand(1).contains_rect(frame.expand(1), tol=0.5)
                   for g in self.table_rules):
                return None  # the \cline pieces of a larger table: that table's, whole
            run_on = self.sides_run_on(frame)
            if run_on != frame:
                c = union_all([c, run_on.expand(1)])
        else:
            return None
        box = c.expand(0.5)
        # (an image set between a cell's words is a hole of the cell, `join_inline_pictures`: no
        # item's ball, whose bullet character the gear icon of "ok [icon] done" was written as)
        inline = set(self.inline_pictures.values())
        images = [r for im in self.raw["images"] for r in [Rect.of(im["bbox"])]
                  if box.contains_rect(r, tol=0.5) and im["id"] not in inline]
        if not all(map(self.item_ball, images)):
            return None
        # Every drawing must be a horizontal or vertical rule (\hline, \cline, |, booktabs);
        # cell shading and anything else keep the table a picture.
        horizontal: list[Rule] = []
        vertical: list[Rule] = []
        fills: list[Fill] = []
        thick = rule_limit(self.body)
        for d in self.raw["drawings"]:
            r = Rect.of(d["bbox"])
            if d["id"] in self.decor_ids or not box.contains_rect(r, tol=0.5) or r.w * r.h >= 0.95 * self.W * self.H:
                continue
            color = (d["fill"] if d["type"] == "f" else d["stroke"]) or "#000000"
            stroke = d["type"] == "s" and d["items"] == "l"
            fill = d["type"] == "f" and d["items"] == "re"
            if (stroke and r.h <= 1.0) or (fill and r.h <= thick and r.w >= 3):
                horizontal.append(Rule(rect=r, color=color, weight=r.h if fill else (d["width"] or 0.4)))
            elif (stroke and r.w <= 1.0) or (fill and r.w <= thick and r.h >= 3):
                vertical.append(Rule(rect=r, color=color, weight=r.w if fill else (d["width"] or 0.4)))
            elif fill and d.get("fill_opacity", 1.0) >= 0.99:
                shade = d["fill"]
                if shade is None:
                    # (a fill of no colour extract could read, a shading: as a cell's colour
                    # it failed the whole page)
                    return None
                fills.append(Fill(rect=r, color=shade))  # \rowcolor, \cellcolor
            else:
                return None
        horizontal = dashed_rules(horizontal)
        if vertical or grid:
            frame = union_all([frame] + [v.rect for v in vertical + (horizontal if grid else [])])
        return Ruling(reach=c, frame=frame, horizontal=horizontal, vertical=vertical, fills=fills, balls=images)

    def item_ball(self, ball: Rect) -> bool:
        """A ball theme's list item mark (Madrid's itemize in a p{} cell): a small, round image
        with nothing on it (a numbered ball's label) and its item's first word right after it,
        as beamer's \\labelsep sets it (ITEM_LABEL_SEP_EM), level with that word's x-height.
        Read as any image, the 6 pt balls made the whole table one picture (layout-3)."""
        if not small_image(ball, self.body) or not 0.8 <= ball.w / max(ball.h, 0.01) <= 1.25:
            return False
        spans = [s for s in self.raw["spans"] if s["text"].strip()]
        if any(ball.expand(0.5).contains_rect(Rect.of(s["bbox"]), tol=0.5) for s in spans):
            return False
        return any(0 <= s["bbox"][0] - ball.x1 + 0.5 <= ITEM_LABEL_SEP_EM * s["size"] + 0.5 and
                   s["origin"][1] - 0.9 * s["size"] <= ball.cy <= s["origin"][1] + 0.1 * s["size"] for s in spans)

    def plain_tables(self, lines: list[Line]) -> list[TableElement]:
        """Tabulars without rules, used to align short texts in columns: three or more rows at a
        regular pitch whose cells, separated by wide gaps, keep to the same columns, or two rows
        lined up in `TWO_ROW_COLUMNS` columns or more (`two_rows`). They become borderless native
        tables; their lines are taken out of the text flow."""
        # The next lines of a list item start where its text starts, a line below: short words
        # side by side in four item columns looked like rows of cells, and were cut out of their
        # items into a table.
        run_on: set[int] = set()
        for b in (l for l in lines if l.bullet and l.content):
            prev = b
            for l in sorted((l for l in lines if l.baseline > b.baseline and not l.bullet and l.content), key=lambda l: l.baseline):
                if l.baseline - prev.baseline > 1.6 * prev.size:
                    break
                if abs(l.x0 - b.x0) <= 1:
                    run_on.add(id(l))
                    prev = l
        # (not code: a listing keeps its columns as spaces, and its line numbers are a column of
        # their own - split_line_numbers - not the first column of a table)
        candidates = [l for l in lines if l.reason is None and not l.bullet and l.tab is None
                      and l.rect.y0 > 0.15 * self.H and all(s.horizontal for s in l.spans)
                      and not l.code_number and not is_mono(l.content)]
        rows: list[list[Line]] = []
        for l in sorted(candidates, key=lambda l: l.baseline):
            if rows and abs(rows[-1][0].baseline - l.baseline) <= 0.3 * l.size:
                rows[-1].append(l)
            else:
                rows.append([l])

        def cells(row: list[Line]) -> list[list[Span]]:
            spans = sorted((s for l in row for s in l.spans), key=lambda s: s.rect.x0)
            out: list[list[Span]] = []
            for s in spans:
                if out and s.rect.x0 - out[-1][-1].rect.x1 < PLAIN_CELL_GAP_EM * s.size:
                    out[-1].append(s)
                else:
                    out.append([s])
            return out

        # (a tabular set inside an item has cells that start elsewhere too: its rows stay)
        rows = [row for row in rows if not all(id(l) in run_on and len(cells([l])) == 1 for l in row)]
        split = [(row, cells(row)) for row in rows]
        tables: list[TableElement] = []
        i = 0
        while i < len(split):
            j = i
            k = len(split[i][1])
            size = split[i][0][0].size

            def ok(r: tuple[list[Line], list[list[Span]]]) -> bool:
                return len(r[1]) == k >= 2 and all(len("".join(s.text for s in c).strip()) <= PLAIN_CELL_CHARS for c in r[1]) \
                    and abs(r[0][0].size - size) <= 0.5 and one_baseline(r[1])
            while j + 1 < len(split) and ok(split[i]) and ok(split[j + 1]) and \
                    split[j + 1][0][0].baseline - split[j][0][0].baseline <= PLAIN_ROW_STEP_EM * size:
                j += 1
            group = split[i:j + 1]
            i = j + 1
            if len(group) < 2:
                continue
            pitches = [b[0][0].baseline - a[0][0].baseline for a, b in zip(group, group[1:])]
            if max(pitches) > PLAIN_PITCH_SPREAD * min(pitches):
                continue
            columns = [[min(extent(r[1][c])[0] for r in group), max(extent(r[1][c])[1] for r in group)] for c in range(k)]
            if any(a[1] + 0.5 * size > b[0] for a, b in zip(columns, columns[1:])):
                continue  # cells of neighbouring columns overlap: not a grid

            def wraps(upper: list[Span], lower: list[Span]) -> bool:
                """A sentence running on from one row to the next in the same column."""
                a, b = " ".join(s.text for s in upper).strip(), " ".join(s.text for s in lower).strip()
                return len(a.split()) >= 3 and b[:1].islower() and (a[-1:].isalnum() or a[-1:] == ",")
            if sum(any(wraps(a[1][c], b[1][c]) for a, b in zip(group, group[1:])) for c in range(k)) >= min(2, k):
                continue  # columns of wrapped prose side by side, not a table
            col_info: list[Column] = []
            for c, (x0, x1) in enumerate(columns):
                chunks = [r[1][c] for r in group]
                left = all(abs(extent(ch)[0] - x0) <= 1 for ch in chunks)
                right = all(abs(extent(ch)[1] - x1) <= 1 for ch in chunks)
                digits = sum(ch_.isdigit() for ch in chunks for s in ch for ch_ in s.text)
                letters = sum(ch_.isalpha() for ch in chunks for s in ch for ch_ in s.text)
                align: Align = "right" if right and (not left or digits > letters) else "left" if left else "center"
                col_info.append({"x0": round(x0, 2), "x1": round(x1, 2), "align": align})
            if len(group) == 2 and not two_rows(col_info):
                continue
            pad = 0.55 * size  # \tabcolsep
            bounds = [columns[0][0] - pad] + [(a[1] + b[0]) / 2 for a, b in zip(columns, columns[1:])] + [columns[-1][1] + pad]
            spans = [s for r in group for ch in r[1] for s in ch]
            rect = union_all(s.rect for s in spans)
            baselines = [r[0][0].baseline for r in group]
            for r in group:
                for l in r[0]:
                    l.reason = "table"
            tables.append({
                "id": f"p{self.raw['index']}pt{len(tables)}", "kind": "table", "role": "table",
                "bbox": rect.expand(1.0).as_list(), "frame": [bounds[0], rect.y0, bounds[-1], rect.y1],
                "size": round(size, 2), "row_baselines": [round(b, 2) for b in baselines],
                "row_heights": [round(p, 2) for p in pitches + [pitches[-1]]], "columns": col_info,
                "bounds": [round(b, 2) for b in bounds],
                "cells": [[square_bullets((span_runs(ch), []))[0] for ch in r[1]] for r in group],
                "merges": [], "rules": [], "borders": [], "spans": [s.id for s in spans],
            })
        return tables


PLAIN_CELL_CHARS = 30
"""The most characters a rule-less table's cell holds (`plain_tables`): a tabular's cells are short,
words set in columns; longer runs are prose."""
PLAIN_MIN_ROWS = 3
"""A rule-less table has this many rows or more (`plain_tables`): two rows of short words are as
often two lines of a list - unless they line up in `TWO_ROW_COLUMNS` columns (`two_rows`), which
a two-column label stack never does."""
PLAIN_ROW_STEP_EM = 2.0
"""A rule-less table's rows stand at most this far apart (of their size)."""
PLAIN_PITCH_SPREAD = 1.25
"""...and at a regular pitch: the widest step at most this many times the narrowest."""

PLAIN_CELL_GAP_EM = 0.9
"""The least gap between two cells of a rule-less table's row, per em of the right one's size
(`plain_tables`): columns stand 2\\tabcolsep apart (12 pt: 1.10 em at 10.9 pt, 1.51 em at
\\scriptsize), word spaces 0.33 em, a description's \\labelsep 0.5 em."""

TWO_ROW_COLUMNS = 4
"""The fewest columns two rule-less rows need to be a table with no third row (`two_rows`)."""


def two_rows(columns: list[Column]) -> bool:
    """Two rows of a rule-less table with no third: a two-arm number-at-risk table under a
    Kaplan-Meier plot ('Pembro 154 146 ... 81' over 'Chemo 151 135 ... 52', a \\multicolumn
    'No. at risk' head of one cell above them; talks2-2) was a text box per column. Two lines
    side by side by chance (an address beside a date, names centred under photos) keep to no
    such grid: at least `TWO_ROW_COLUMNS` columns, each cell of a column starting or ending
    with the other's, as a tabular's l, p{} and r columns set them."""
    return len(columns) >= TWO_ROW_COLUMNS and all(c["align"] != "center" for c in columns)


def table_row(spans: list[Span]) -> bool:
    """A line whose words stand in three or more cells, `PLAIN_CELL_GAP_EM` apart (not after a
    sentence's end: a justified line's sentence space reaches 0.92 em, talks2-4): a rule-less
    table's row, no labelled item. `join_line_labels` paired a number-at-risk table's rows as a
    description's ('154<TAB>146 133 ...' over 'Chemo 151<TAB>135 ...': right-aligned numbers
    line up), and `plain_tables` takes no line with a tab (talks2-2)."""
    return len(cell_starts(spans)) >= 2


def cell_starts(spans: list[Span]) -> list[int]:
    """The k where spans[k] (in x order) starts a new cell of a table's row (`table_row`)."""
    return [k for k in range(1, len(spans))
            if spans[k].rect.x0 - spans[k - 1].rect.x1 >= PLAIN_CELL_GAP_EM * spans[k].size
            and not SENTENCE_END.search(spans[k - 1].text.strip())]

ROW_BASELINE_SLACK = 0.5
"""How far apart (pt) the cells of a rule-less table's row may stand: TeX sets a tabular row's
cells on one baseline."""


def one_baseline(cells: list[list[Span]]) -> bool:
    """The cells of a row stand on one baseline (each cell's by its largest words, not its
    scripts), as a tabular sets them. Side-by-side columns (beamer's columns, two minipages)
    are centred on their own and their lines rarely line up: real_dstalk-datascience-ta slide
    17's two centred contact columns, 2.2 pt apart line for line, were a plain table whose
    columns emit re-fitted off their centres, while each column's name above stayed a text box
    of its own."""
    bases = [statistics.fmean(s.baseline for s in c if s.size >= 0.9 * max(x.size for x in c)) for c in cells]
    return max(bases) - min(bases) <= ROW_BASELINE_SLACK


# How far right of its rules' left end a listing's code may start, per em of its size: fancyvrb's
# frame=lines (and minted's) draws its rules from where the lines start (0 pt), listings'
# frame=tb from its first column, a fixed-column glyph centred 0.05 em into it; a tabular's
# first cell starts \tabcolsep inside its rules (6 pt: 0.55 em at 11 pt, 0.75 em at 8 pt).
LISTING_INSET_EM = 0.25


def framed_listing(box: Rect, inside: list[RawSpan]) -> bool:
    """Words between two rules of one extent that are a listing's frame=lines / frame=tb, not a
    table's \\hline or booktabs rules: code (nine tenths of the letters monospaced, or on a
    column grid: `extract.column_grid`) starting where the rules do. (`GraphicsMixin.lines_frames`
    asks this only of rules nothing else crosses, a mid rule or a column rule being a table's.)
    Its code's aligned comments, two spaces or more apart, were cells: `table_hairlines` took
    the rules for a table's and the listing became a table cut at every word gap, or one picture
    (code-2: fancyvrb frame=lines, listings frame=tb, minted). A \\ttfamily tabular between two
    rules keeps its cells: they start \\tabcolsep inside them."""
    words = [s for s in inside if s["text"].strip()]
    if not words:
        return False
    code = [s for s in words if font_info(s["font"]).family == "mono" or "columns" in s]
    if sum(len(s["text"].strip()) for s in code) < 0.9 * sum(len(s["text"].strip()) for s in words):
        return False
    size = statistics.median(s["size"] for s in words)
    return min(s["bbox"][0] for s in words) - box.x0 <= LISTING_INSET_EM * size


# The widest word space between two monospaced words of a cell, per em of the table's size: a
# monospaced face's space is one column (CMTT, Latin Modern Mono 0.525 em, DejaVu Sans Mono
# 0.602 em). Read as half an em like proportional words, a \ttfamily cell's words were cells of
# their own ("git" | "log") and the table a picture. Columns stand 2 \tabcolsep apart (12 pt:
# 1.1 em at 11 pt).
MONO_SPACE_EM = 0.65
# How far off a whole number of columns two monospaced words of one cell may start, in columns:
# PDF coordinates come rounded to 0.01 pt (git / log 3.999 CMTT columns apart; a tight table's
# 'short' to 'meaning', \tabcolsep=3pt, 6.044).
MONO_GRID_COLUMNS = 0.02


# A hole in a cell's ink no wider than this (per em) is a kern, an italic correction or a font
# change inside one word, no gap between words (`TableRows.covered_gaps_joined`)
CELL_KERN_EM = 0.1


def word_space(a: Span, b: Span, size: float) -> float:
    """The widest gap between a and b that is a word space in a table of `size`: half an em,
    one column (`MONO_SPACE_EM`) when both are monospaced in one font and size and b starts a
    whole number of a's columns after a (`on_grid`). A cell's words lie on its font's grid;
    the next column starts 2 \\tabcolsep after the widest cell's end, off it: \\tabcolsep=3pt
    at 11 pt is 6.0 pt, 1.047 CMTT columns but 0.55 em, and a tight \\ttfamily table's head
    'short' and 'meaning' were one cell."""
    return (MONO_SPACE_EM if on_grid(a, b) else 0.5) * size


def on_grid(a: Span, b: Span) -> bool:
    """a and b are monospaced in one font and size, b starting a whole number of a's columns
    (its advance over its characters) after a's start, to MONO_GRID_COLUMNS."""
    if a.info.family != "mono" or b.info.family != "mono" or a.font != b.font or \
            abs(a.size - b.size) > 0.01 * a.size or not a.text:
        return False
    pitch = a.rect.w / len(a.text)
    cols = (b.rect.x0 - a.rect.x0) / pitch if pitch > 0 else 0.5
    return abs(cols - round(cols)) <= MONO_GRID_COLUMNS


# The widest gap between a list item's mark and its first word, per em of the word's size:
# beamer's \labelsep is 0.5 em (5.47 pt in 10.91 pt type, a hair over half an em); a table's
# columns stand 2 \tabcolsep apart (12 pt, 1.1 em at 11 pt), a column of ticks no nearer.
ITEM_LABEL_SEP_EM = 0.6
# How far apart a cell's list lines may stand, per em (`TableRows.find_items`): items 1.52 em
# apart (\itemsep over \baselineskip), the first 0.97 em under the cell's top (layout-3).
ITEM_PITCH_EM = 2.0

STRETCHED_GAP_EM = 2.0  # a justified line's widest word space in a walled cell (TableRows.stretched)
# Where a rule between two lines parts two rows of a table, per em under the upper baseline and
# over the lower one (`TableRows.find_wrapped`): an \hline 0.39 em under the row's baseline and
# 0.87 em over the next (p{1.6cm} cells in 11 pt beamer; a tabular's strut is 0.3 \baselineskip
# deep, 0.35-0.37 em at every size), an underline nearer its words.
ROW_RULE_DEPTH_EM = 0.3
ROW_RULE_HEIGHT_EM = 0.6
# A cell broken into lines by hand (`TableCells.join_broken`): its lines may stand closer than
# any tabular's rows can, under HAND_BREAK_PITCH_EM of the body's size and HAND_BREAK_PITCH of
# the table's other unruled rows (\thead's \footnotesize lines 10.96 pt apart, 1.0 em of the
# 10.91 pt body and 0.81 of its 13.55 pt rows; a row is its strut tall at least, \baselineskip
# at \arraystretch 1: 1.2-1.25 em). Closer than this table's other rows alone is no evidence:
# rows set apart by \\[6pt] all but one pair, or \arraystretch 1.4 with one \\[-4pt] (13.55
# and 14.99 pt, 1.24 and 1.37 em), are records of their own (codereview9 jb2). It has at most
# HAND_BROKEN_LINES lines, written with Slides' soft line break between them.
HAND_BREAK_PITCH = 0.9
HAND_BREAK_PITCH_EM = 1.1
# How far a row's wall (a `|` segment, drawn row by row) reaches over its first baseline and under
# its last, per em: the row's strut, 0.87 em over 'raw' and 0.37 em under 'pixels' at 10.91 pt.
# A segment starting at a baseline (a longtable's side rules, 7.97 pt pieces at a 7.12 pt pitch)
# is no row's.
ROW_WALL_ASCENT_EM = 0.6
ROW_WALL_DEPTH_EM = 0.2
HAND_BROKEN_LINES = 6
WRAPPED_LINE_WORDS = 3  # a broken cell's lines out to a left column's edge with as many words: TeX's wrap
HAND_BREAK = chr(11)  # (emit_metrics.SOFT_BREAK: a line break inside a paragraph)
# How far a loose line's word spaces may differ (TableRows.loose_line): TeX stretches every space
# of a justified line alike (engtalk-8: 9.67-9.68 pt; PDF coordinates come rounded to 0.01 pt).
LOOSE_GAP_PT = 0.3
DASH_TOLERANCE = 0.05  # pt two dashes' lengths, or two gaps between them, may differ by (raw.json's 0.01 pt rounding)
DASH_MAX_PT = 6.0  # the longest dash of a dashed rule (\dashuline 0.3 em: 3.25 pt at 10.91 pt; arydshln's 4 pt)

LISTING_NUMBER = re.compile(r"\d{1,3}:")


def numbered_lines(firsts: list[str]) -> bool:
    """The texts opening a block's rows number its lines: "1:", "2:", "3:" ... on three rows or
    more, one after the other (rows without a number between them: a wrapped statement)."""
    numbers = [int(text[:-1]) for text in (t.strip() for t in firsts) if LISTING_NUMBER.fullmatch(text)]
    return len(numbers) >= 3 and numbers == list(range(numbers[0], numbers[0] + len(numbers)))


def numbered_listing(rows: list[list[Span]]) -> bool:
    """An algorithm between rules (algpseudocode's line numbers "1:", "2:", ... left of every
    line, the lines indented by nesting) is no table: its cells came out centred, the numbers a
    column of their own and the nesting lost (defense, slide 35). (A float whose rows hold no
    cells no longer reaches here: its rules are hairlines, `pseudocode_rows`.)"""
    return numbered_lines([min(row, key=lambda s: s.rect.x0).text for row in rows])


# What a pseudocode statement's comment opens on, set off flush right after the statement:
# algorithmicx's \Comment (\hfill$\triangleright$), algorithm2e's \tcp* (//) and \tcc* (/*).
PSEUDOCODE_COMMENTS = ("▷", "⊳", "//", "/*")
# How far apart (pt) the ends of flush-right comments may stand: algpx.pdf's two \Comment
# 334.42 and 334.46, full.pdf's two \tcp* 408.83 and 408.84 (a booktabs column of comment marks
# ends ragged: 225.74, 248.78, 201.85 in codereview10's ps1.pdf). A lone \Comment ends at the
# rules' end (\hfill: 169.90 for 169.93), a cell \tabcolsep (6 pt) inside it.
FLUSH_COMMENT_PT = 1.0
# The words a statement before its comment holds when the comments end ragged: a listing's
# 'int total = 0;' (4) before '// running sum'; a table's key before a cell of comment marks or
# media symbols is a word or two ('C++ | // line comment', 'Play | ▷ start').
STATEMENT_WORDS = 3

Comments = Literal["column", "flush", "ragged"]
"""How a block's comment marks stand (`block_comments`): a table's column of them, an
algorithm's comments flush right, or comments ending ragged."""


def opens_comment(row: list[RawSpan], k: int) -> bool:
    return row[k]["text"].lstrip().startswith(PSEUDOCODE_COMMENTS)


def block_comments(rows: list[list[RawSpan]], right: float) -> Comments:
    """How the rows' comments (a gap of more than an em, `cell_gaps`, before a comment mark)
    stand. A "column" when every row holds one: a table's column of comment marks, each row its
    key and its comment (codereview11 cm.pdf: a booktabs {lr} table's right-aligned
    '// line comment', '/* block comment */', '// also' end flush, at 248.77-248.81), where an
    algorithm comments some statements only, under its caption's row. "flush" when they end
    flush right, as \\Comment's \\hfill and \\tcp* set them: two or more ending together, or a
    lone one at the rules' end (`right`). Else "ragged"."""
    ends = [row[-1]["bbox"][2] for row in rows if any(opens_comment(row, k) for k in cell_gaps(row))]
    if ends and len(ends) == len(rows):
        return "column"
    if len(ends) == 1:
        return "flush" if abs(ends[0] - right) <= FLUSH_COMMENT_PT else "ragged"
    return "flush" if len(ends) >= 2 and max(ends) - min(ends) <= FLUSH_COMMENT_PT else "ragged"


def pseudocode_gap(row: list[RawSpan], k: int, comments: Comments) -> bool:
    """The gap before row[k] (the row left to right) is pseudocode's, not a table's: after the
    row's line number ("2:", `LISTING_NUMBER`, the statement indented by its nesting: 2.0, 3.5,
    5.0 em in algpx.pdf; a table's "[2]" or "2" opening a row is a cell) or before a comment
    (`PSEUDOCODE_COMMENTS`: 12.4 em before '▷ search range', 13.5 em before '// uncovered
    elements remain') where the block's comments (`block_comments`) end flush right, or end
    ragged after a statement (`STATEMENT_WORDS`), and are no column of them. A ruled two-column
    table of comment syntax or of media symbols ('Play | ▷ start') has only such gaps, and lost
    its rules or its cells (codereview10 item 2, codereview11 cm.pdf)."""
    if k == 1 and LISTING_NUMBER.fullmatch(row[0]["text"].strip()):
        return True
    if not opens_comment(row, k):
        return False
    words = [w for s in row[:k] for w in s["text"].split()]
    if words and LISTING_NUMBER.fullmatch(words[0]):
        words = words[1:]
    match comments:
        case "column":
            return False
        case "flush":
            return True
        case "ragged":
            return len(words) >= STATEMENT_WORDS
        case _:
            assert_never(comments)


def cell_gaps(row: list[RawSpan]) -> list[int]:
    """The indices of a row's words (left to right) set more than an em after the word before."""
    return [k for k in range(1, len(row))
            if row[k]["bbox"][0] - row[k - 1]["bbox"][2] >= max(row[k - 1]["size"], row[k]["size"])]


def cells_apart(row: list[RawSpan], comments: Comments) -> bool:
    """The row (left to right) holds cells: words set more than an em apart, where the gap is no
    pseudocode's (`pseudocode_gap`; comments: how the block's comments stand)."""
    return any(not pseudocode_gap(row, k, comments) for k in cell_gaps(row))


def pseudocode_rows(rows: list[list[RawSpan]], right: float) -> bool:
    """Rows between rules (left to right, the rules ending at `right`) that are an algorithm,
    not a table: no row holds cells (`cells_apart`), and the rows are numbered
    (`numbered_lines`) or set a comment off (`pseudocode_gap`). An algorithm float's ruled style
    (algorithm + algorithmicx, algorithm2e [ruled]) draws three rules of one extent, a table's:
    as a table's frame its span was one picture (hunt talks2-1: algpx.pdf 12 of 191 characters
    native, full.pdf 15 of 196), where the same algorithmic outside a float was native text."""
    comments = block_comments(rows, right)
    return bool(rows) and not any(cells_apart(row, comments) for row in rows) and (
        numbered_lines([row[0]["text"] for row in rows])
        or any(pseudocode_gap(row, k, comments) for row in rows for k in cell_gaps(row)))


class TableRows:
    """A table's words by row, the rows of its \\multirow cells (`between`) and of its wrapped
    cells' further lines (`wrapped`, `continued`), and the chunks the rows fall into."""

    def __init__(self, spans: list[Span], vertical: list[Rule]) -> None:
        self.size: float = max(s.size for s in spans)
        self.vertical: list[Rule] = vertical
        # Rows by baseline. A row sitting halfway between its neighbours is a \multirow cell
        # spanning both of them.
        rows: list[list[Span]] = []
        for s in spans:
            anchor = max(rows[-1], key=lambda x: x.size) if rows else None  # the row's normal-size text
            if anchor is not None and abs(s.baseline - anchor.baseline) <= 0.5 * max(s.size, anchor.size):
                rows[-1].append(s)
            else:
                rows.append([s])
        self.rows: list[list[Span]] = rows
        self.base: list[float] = [statistics.fmean(s.baseline for s in row) for row in rows]
        self.between: set[int] = {i for i in range(1, len(rows) - 1)
                        if self.halfway(i) and not any(a.rect.x0 < b.rect.x1 and b.rect.x0 < a.rect.x1
                                                       for a in rows[i] for b in rows[i - 1] + rows[i + 1])}
        self.wrapped: dict[int, list[list[float]]] = {}  # row index -> its wrapped cells' [x0, x1]
        self.continued: set[int] = set()  # rows holding nothing but the next lines of cells above
        self.listed: set[int] = set()  # of those, the rows of a list's items (`find_items`)
        # Where three or more rows start a cell after a gap wider than a word space: a column's
        # left edge. Phrases (a wrapped cell's lines) part there even when the columns are set
        # closer than an em (real_africa-remote-sens-30 slide 8: a citation column 0.6 em from
        # the DOI column; the DOI joined the citation's phrase, and the cell lines under it were
        # read as one wrapped cell across both columns).
        starts: dict[float, set[int]] = {}
        for i, row in enumerate(rows):
            line = sorted(row, key=lambda s: s.rect.x0)
            for a, b in zip(line, line[1:]):
                if b.rect.x0 - a.rect.x1 > word_space(a, b, self.size):
                    starts.setdefault(round(b.rect.x0 * 2) / 2, set()).add(i)
        self.column_starts: list[float] = [x for x, at in starts.items() if len(at) >= 3]

    def halfway(self, i: int) -> bool:
        """Row i sits in the middle of its neighbours, which are one row pitch of this
        table apart (\\arraystretch and \\hline gaps make that pitch well over an em, so
        the half pitches of a \\multirow are too)."""
        base, size = self.base, self.size
        gaps = (base[i] - base[i - 1], base[i + 1] - base[i])
        if max(gaps) < 0.75 * size:
            return True
        others = [b - a for k, (a, b) in enumerate(zip(base, base[1:])) if k not in (i - 1, i)]
        return bool(others) and abs(gaps[0] - gaps[1]) <= 0.4 * size and max(gaps) < 1.2 * size and \
            sum(gaps) <= 1.15 * statistics.median(others)

    def grid_rows(self) -> list[list[Span]]:
        """The rows of the grid: every row but the \\multirow cells between two."""
        return [row for i, row in enumerate(self.rows) if i not in self.between]

    def ruled(self, a: Span, b: Span) -> bool:
        """A vertical rule between two words of a row (not one of another row: a
        \\multicolumn's words run across the rule the rows above and below have there)."""
        y = b.baseline - 0.3 * b.size
        return any(a.rect.x1 < v.rect.cx < b.rect.x0 and v.rect.y0 <= y <= v.rect.y1 for v in self.vertical)

    def runs_on(self, a: Span, b: Span) -> bool:
        """b is the next word of a's phrase: less than an em after it, with no vertical rule and
        no column's left edge (`column_starts`) in between."""
        gap = b.rect.x0 - a.rect.x1
        return gap <= b.size and not self.ruled(a, b) and \
            not (gap > word_space(a, b, self.size) and any(abs(b.rect.x0 - x) <= 0.5 for x in self.column_starts))

    def walled(self, a: Span, b: Span) -> bool:
        """a and b stand in one cell of a grid ruled on both its sides (|p{}|p{}|): a vertical rule
        at their row left of a and one right of b, none between them."""
        y = b.baseline - 0.3 * b.size
        at = [v.rect.cx for v in self.vertical if v.rect.y0 <= y <= v.rect.y1]
        return any(x < a.rect.x0 for x in at) and any(x > b.rect.x1 for x in at) and not self.ruled(a, b)

    def stretched(self, a: Span, b: Span) -> bool:
        """b is the next word of a's phrase across a justified line's stretched space: up to
        STRETCHED_GAP_EM, in one walled cell (`walled`), b at no column's left edge. A p{} cell's
        full line of few words is stretched past an em (5.8 pt spaces in 4.93 pt type,
        real_defense-defense slide 35: 'associate  the  same'); its words were cut into columns
        of their own, the cells beside them centred merges and the cell's next line a row of its
        own. Only a wall says so: a table's columns may stand closer than such a space."""
        gap = b.rect.x0 - a.rect.x1
        return 0 <= gap <= STRETCHED_GAP_EM * b.size and self.walled(a, b) and \
            not any(abs(b.rect.x0 - x) <= 0.5 for x in self.column_starts)

    def phrase(self, spans: list[Span], x0: float) -> list[Span]:
        """The words of a row that run on from the one starting at x0: a cell's line, its
        justified spaces however stretched (`stretched`, `loose_line`)."""
        out = self.set_phrase(spans, x0)
        return self.loose_line(spans, out) or out

    def set_phrase(self, spans: list[Span], x0: float) -> list[Span]:
        """`phrase` without a loose line between no walls (`loose_line`): words that run on
        (`runs_on`) or a walled cell's stretched spaces (`stretched`)."""
        out: list[Span] = []
        for s in sorted(spans, key=lambda s: s.rect.x0):
            if not out and abs(s.rect.x0 - x0) <= 0.5 or out and (self.runs_on(out[-1], s) or self.stretched(out[-1], s)):
                out.append(s)
            elif out:
                break
        return out

    def loose_line(self, spans: list[Span], start: list[Span]) -> list[Span]:
        """A justified line of a cell between no walls (a booktabs p{} column) whose spaces TeX
        stretched past an em, running on from `start` (its first words as `set_phrase` reads
        them): its word spaces all alike (to LOOSE_GAP_PT; one after punctuation may be wider,
        TeX's space factor), at least two of them, none over STRETCHED_GAP_EM nor at a column's
        left edge, and it ends where the column's widest other line from its start ends (the
        cell's right edge). An unbreakable \\texttt word pushed to the next line left
        'Schema  registry  returned  503  for' 9.68 pt apart in 8.97 pt type: its words were
        cells of five columns of their own (engtalk-8). Empty when there is no such line."""
        if not start:
            return []
        line = sorted(spans, key=lambda s: s.rect.x0)
        out = list(start)
        for s in line[next(k for k, s in enumerate(line) if s is start[-1]) + 1:]:
            a = out[-1]
            gap = s.rect.x0 - a.rect.x1
            if not 0 <= gap <= STRETCHED_GAP_EM * s.size or self.ruled(a, s) or \
                    any(abs(s.rect.x0 - x) <= 0.5 for x in self.column_starts):
                break
            out.append(s)
        if len(out) == len(start):
            return []
        word = [(a, b.rect.x0 - a.rect.x1) for a, b in zip(out, out[1:]) if b.rect.x0 - a.rect.x1 > 0.1 * b.size]
        plain = [g for a, g in word if not unicodedata.category(a.text.rstrip()[-1:] or " ").startswith("P")]
        if len(plain) < 2 or max(plain) - min(plain) > LOOSE_GAP_PT or \
                any(g < min(plain) - LOOSE_GAP_PT for _, g in word):
            return []
        x0, end = out[0].rect.x0, out[-1].rect.x1
        others = [p[-1].rect.x1 for row in self.rows if not any(s is out[0] for s in row)
                  for p in [self.set_phrase(row, x0)] if p]
        return out if others and abs(max(others) - end) <= 0.5 else []

    def phrases(self, spans: list[Span]) -> list[list[Span]]:
        out: list[list[Span]] = []
        for s in sorted(spans, key=lambda s: s.rect.x0):
            if out and self.runs_on(out[-1][-1], s):
                out[-1].append(s)
            else:
                out.append([s])
        return out

    @staticmethod
    def words(spans: list[Span]) -> str:
        return " ".join(s.text for s in spans).strip()

    def right_end(self, x0: float) -> float:
        """Where the longest line starting at x0 ends: a justified cell's full lines."""
        return max((p[-1].rect.x1 for row in self.rows for p in [self.phrase(row, x0)] if p), default=x0)

    def runs_on_below(self, first: list[Span], line: list[Span]) -> bool:
        """line, alone in its row under first, is first's cell wrapping (a p{} cell's next line)
        and not a row of its own whose other cells are blank: an `l` column listing several
        entries beside one label (real_pnuc-intro-pnuc slide 6: "Traditional no use" and "No use
        episodes" under "No-use" were joined into one cell, which Slides then wrapped by itself).
        The pitch says nothing (a tabular's rows stand \\baselineskip apart, as a p{} cell's lines
        do), so the words must. line's first word must not fit on first's line within the column
        (the widest line starting where first does: a p{} column is no narrower), and line must
        run on: first ends on a hyphen or a dash (`line_end`), or line starts in lower case, or
        first is full (`full`) - it ends where another line of the column ends, a justified
        cell's edge. A wrap this cannot tell
        stays a row per line, which looks as the PDF does."""
        x0, end = first[0].rect.x0, first[-1].rect.x1
        if line_end(self.words(first), self.words(line)) != "space":
            return True  # (a word broken at a hyphen or a range's dash: 'self-', '1990–')
        head = line[0]
        word = (head.text.split() or [""])[0]
        width = head.rect.w * len(word) / max(len(head.text), 1)
        right = self.right_end(x0)
        if end + width + 0.5 * self.size < right:
            return False  # its first word would have fit on the line above
        if self.words(line)[:1].islower():
            return True
        return self.full(first, 0)

    def full(self, first: list[Span], words: int) -> bool:
        """first, a line of at least `words` words of letters (`lettered`), reaches its column's
        justified edge: it ends where the widest line starting where it does ends, and so does
        another such line of other words. An `l` column is as wide as its widest entry, and that
        entry repeated ends there too: 'PDF and HTML' over 'PDF and HTML' read as one cell
        wrapping, and the table's four rows as two ('Tool A Tool B Tool C', review 2)."""
        x0, end = first[0].rect.x0, first[-1].rect.x1
        flush = {self.words(p) for row in self.rows for p in [self.phrase(row, x0)]
                 if p and self.lettered(p) >= words and abs(p[-1].rect.x1 - end) <= 0.5}
        return self.lettered(first) >= words and end >= self.right_end(x0) - 0.5 and len(flush) >= 2

    def lettered(self, line: list[Span]) -> int:
        """How many words of line hold two letters or more: a column of numbers of one width
        ('−0.3' over '−1.8', a glyph a span) ends together without being justified."""
        return sum(sum(c.isalpha() for c in w) >= 2 for w in self.words(line).split())

    def broken_or_full(self, first: list[Span], line: list[Span]) -> bool:
        """line is surely first's cell wrapping, whatever the cells beside it: first ends on a
        word TeX broke at a hyphen or a dash ('self-' over 'reported', 'COVID-' over '19',
        `line_end`; two characters at least before it: a grade 'B-' over 'C+' is a cell of its
        own), or it is a justified line of several words reaching its column's edge in a face
        of letters of their own widths (`full`: two monospaced entries of one length end
        together by chance)."""
        tail = self.words(first)
        return line_end(tail, self.words(line)) != "space" and len(tail.split()[-1]) >= 3 or \
            not is_mono(first) and self.full(first, 2)

    @staticmethod
    def item_line(p: list[Span]) -> bool:
        """p opens on a list item's mark: a bullet glyph alone, the item's first word after it no
        further than beamer's \\labelsep (ITEM_LABEL_SEP_EM)."""
        return len(p) >= 2 and p[0].text.strip() in BULLET_GLYPHS and \
            0 <= p[1].rect.x0 - p[0].rect.x1 <= ITEM_LABEL_SEP_EM * p[1].size

    def find_items(self, horizontal: list[Rule]) -> None:
        """An itemize in a p{} cell: its items are rows of their own holding nothing but their
        lines, the first set below the cell's top by the list's \\topsep. Each item line (`item_line`)
        and each further line of a wrapped item (starting where the item's words do) continues
        the cell above (`wrapped`, `continued`, `listed`): one cell holding the list, its marks as
        characters. Read as rows, the items were rows with an empty first cell and their marks a
        column of their own (layout-3: '| ▶ | Install tools', the head merged over two columns).
        Not when the row above holds an item at the same place that continues nothing (an `l`
        column's \\textbullet entries, one a row), nor across a rule."""
        rows, base, size = self.rows, self.base, self.size
        starts: dict[int, list[float]] = {}  # (rows of a list: where each line's words start)
        for j in range(1, len(rows)):
            i = j - 1
            if i in self.between or j in self.between or base[j] - base[i] > ITEM_PITCH_EM * size:
                continue
            above = self.phrases(rows[i])
            parts = self.phrases(rows[j])
            words: list[float] = []
            for p in parts:
                x0, x1 = p[0].rect.x0, p[-1].rect.x1
                if any(base[i] < h.rect.cy < base[j] and h.rect.x0 < x1 and x0 < h.rect.x1 for h in horizontal):
                    break
                if self.item_line(p):
                    if i not in starts and any(abs(q[0].rect.x0 - x0) <= 0.5 and self.item_line(q) for q in above):
                        break
                    words.append(p[1].rect.x0)
                elif any(abs(x0 - t) <= 0.5 for t in starts.get(i, [])):
                    words.append(x0)
                else:
                    break
            else:
                if not words:
                    continue
                starts[j] = words
                self.wrapped.setdefault(j, []).extend([p[0].rect.x0, p[-1].rect.x1] for p in parts)
                self.continued.add(j)
                self.listed.add(j)

    def over(self, row: list[Span], first: list[Span], line: list[Span]) -> list[Span]:
        """first, the phrase of row over a line of the row below starting where it starts, with
        the words of row after it that start short of that line's end or end within the column
        (where its widest line from there ends, `right_end`), when they take it to that edge: a
        justified line, however far TeX stretched its one space (p{2.2cm}: 'high,  needs' 1.37
        em apart over 'new hardware', 'monthly    li-' 1.52 em under 'low, one af-'), no other
        column's words standing over a cell's line. Each within STRETCHED_GAP_EM of the last,
        with no vertical rule and no column's left edge between. Words stretched as far apart
        that stop short of the edge are no justified line: first alone."""
        if not first:
            return first
        out, edge = list(first), self.right_end(first[0].rect.x0)
        for s in sorted(row, key=lambda s: s.rect.x0):
            a = out[-1]
            if s.rect.x0 < a.rect.x1 or any(s is o for o in out):
                continue
            if s.rect.x0 >= line[-1].rect.x1 and s.rect.x1 > edge + 0.5 or \
                    s.rect.x0 - a.rect.x1 > STRETCHED_GAP_EM * s.size or \
                    self.ruled(a, s) or any(abs(s.rect.x0 - x) <= 0.5 for x in self.column_starts):
                break
            out.append(s)
        return out if out[-1].rect.x1 >= edge - 0.5 else first

    def find_wrapped(self, horizontal: list[Rule]) -> None:
        """A cell set in a paragraph column (p{3cm}) wraps: its next lines are rows of their own
        holding nothing but words in that column, starting where the cell starts, and its lines
        are justified, their word spaces stretched past the half em that parts two cells. Each
        such line is one chunk from the cell's left edge to its right: its words cut into
        chunks tangled the columns and the table was refused, and as text boxes the cell's
        first line joined the numbers beside it and reflowed across their column in Slides."""
        rows, base, size, between = self.rows, self.base, self.size, self.between
        phrase, phrases, words, wrapped = self.phrase, self.phrases, self.words, self.wrapped
        for i in range(len(rows) - 1):
            j = i + 1
            pitch = base[j] - base[i]
            if i in between or j in between or pitch > 1.6 * size:
                continue
            parts = phrases(rows[j])
            if pitch > 1.35 * size:
                # Rows set as far apart as the lines of a cell (\arraystretch with \linespread):
                # a line of words running on in lower case from a full (justified) line above.
                if not all(words(p)[:1].islower() and (f := phrase(rows[i], p[0].rect.x0)) and
                           f[-1].rect.x1 >= self.right_end(p[0].rect.x0) - 0.5 for p in parts):
                    continue
            # (an \hline or \cline between them, under the row's depth and over the next one's
            # height, reaching past the line's start as a column's rule does and an underline
            # does not: a row of its own)
            if any(base[i] + ROW_RULE_DEPTH_EM * size < h.rect.cy < base[j] - ROW_RULE_HEIGHT_EM * size
                   and h.rect.x0 < p[0].rect.x0 - 0.5 and p[-1].rect.x1 < h.rect.x1 for h in horizontal for p in parts):
                continue
            firsts = [self.over(rows[i], phrase(rows[i], p[0].rect.x0), p) for p in parts]
            if not all(firsts):
                continue
            # The row's lines are its cells' next lines for sure when one of them is
            # (`broken_or_full`) and each runs on (`runs_on_below`): a tabular's next row starts
            # under the deepest cell of this one, so no line of it stands beside a cell's next
            # line. A ragged narrow cell's next line may then run past its first: p{1.6cm}'s
            # 'Many' over 'self-' over 'reported', whose next words did not fit.
            sure = any(self.broken_or_full(f, p) for f, p in zip(firsts, parts)) and \
                all(self.runs_on_below(f, p) for f, p in zip(firsts, parts))
            if len(parts) > 1 and not sure:
                # Several paragraph columns wrapping in one row (|l|X|X|): the next row holds
                # the next line of each, and nothing in the columns to their left. Each line
                # runs on from a phrase of the row above (lower case, after two or more words),
                # which a row of cells in left-aligned columns does not.
                if min(s.rect.x0 for s in rows[j]) <= min(s.rect.x0 for s in rows[i]) + 1:
                    continue
                if not all(len(words(f).split()) >= 2 and words(p)[:1].islower() for f, p in zip(firsts, parts)):
                    continue
            elif len(parts) == 1 and not self.runs_on_below(firsts[0], parts[0]):
                continue
            cells: list[list[float]] = []
            for p, first in zip(parts, firsts):
                x0 = p[0].rect.x0
                prev = next((w for w in wrapped.get(i, []) if abs(w[0] - x0) <= 0.5), None)
                x1 = max(first[-1].rect.x1, prev[1] if prev else 0)
                if x1 < p[-1].rect.x1 - 0.5 and not sure:
                    break  # a paragraph's first line is full; this one ends short of the next
                cells.append([x0, max(x1, p[-1].rect.x1)])
            else:
                for x0, x1 in cells:
                    for r in (i, j):
                        at = next((w for w in wrapped.setdefault(r, []) if abs(w[0] - x0) <= 0.5), None)
                        if at:
                            at[1] = max(at[1], x1)
                        else:
                            wrapped[r].append([x0, x1])
                self.continued.add(j)

    def chunks_of(self, row: list[Span], i: int) -> list[list[Span]]:
        """A row's cells: its words chained by word spaces (`word_space`), cells of a wrapped
        cell (`wrapped`) taken whole, and a lone item mark chained to its word a \\labelsep
        away (`item_line`). Only the lone mark: a chunk opening on a mark is an item line
        whatever follows, and booktabs `\\textbullet~Fast & 10 & 20` read as one cell
        '• Fast 10 20' with its row's numbers (review 2)."""
        chunks: list[list[Span]] = []
        cells: list[list[Span]] = []
        for x0, x1 in self.wrapped.get(i, []):
            cell = sorted((s for s in row if s.rect.x0 >= x0 - 0.5 and s.rect.x1 <= x1 + 0.5), key=lambda s: s.rect.x0)
            row = [s for s in row if s not in cell]
            cells += [cell] if cell else []
        for s in sorted(row, key=lambda s: s.rect.x0):
            if chunks and (s.rect.x0 - chunks[-1][-1].rect.x1 <= word_space(chunks[-1][-1], s, self.size)
                           or len(chunks[-1]) == 1 and self.item_line(chunks[-1] + [s])) and not self.ruled(chunks[-1][-1], s):
                chunks[-1].append(s)
            else:
                chunks.append([s])
        return sorted(chunks + cells, key=lambda ch: ch[0].rect.x0) if cells else chunks

    def covered_gaps_joined(self, found: list[list[list[Span]]], i: int) -> list[list[Span]]:
        """Row i's chunks (of `found`, every row's `chunks_of`), two neighbours joined where the
        gap between them is no column's: the ink of a chunk of every other row reaching them
        runs unbroken across it (no hole over CELL_KERN_EM in it there), two such rows or
        more, and no vertical rule parts them. A siunitx S column's head {$f$ / \\si{\\hertz}}
        left 0.55 em after its italic f, over a word space, and every data cell's '1.254 × 10³'
        ran across the gap in its digits: the head was two columns, 'f' and '/ Hz', each data
        cell a merge of both (hunt talks2-7). Columns closer than a word space (cut below) leave
        a gap of their own in every row where the head's columns part; a \\multicolumn head over
        a \\cmidrule has its columns' cells under it in other rows, and each joins nothing."""
        chunks = found[i]
        if len(chunks) < 2:
            return chunks

        def unbroken(ch: list[Span], x0: float, x1: float) -> bool:
            """The ink of `ch` runs from before x0 to past x1 with no hole wider than a kern there."""
            if ch[0].rect.x0 > x0 or max(s.rect.x1 for s in ch) < x1:
                return False
            reach = ch[0].rect.x1
            for s in ch[1:]:
                if s.rect.x0 - reach > CELL_KERN_EM * self.size and s.rect.x0 > x0 and reach < x1:
                    return False
                reach = max(reach, s.rect.x1)
            return True

        out = [chunks[0]]
        for ch in chunks[1:]:
            prev = out[-1]
            x0, x1 = prev[-1].rect.x1, ch[0].rect.x0
            lo, hi = prev[0].rect.x0, max(s.rect.x1 for s in ch)
            reaching = [[c for c in other if c[0].rect.x0 < hi and lo < max(s.rect.x1 for s in c)]
                        for k, other in enumerate(found) if k != i]
            reaching = [r for r in reaching if r]
            if len(reaching) >= 2 and not self.ruled(prev[-1], ch[0]) \
                    and all(len(r) == 1 and unbroken(r[0], x0, x1) for r in reaching):
                out[-1] = prev + ch
            else:
                out.append(ch)
        return out

    def chunks(self, partial: list[Rule]) -> tuple[list[Chunk], list[list[float]], dict[int, tuple[float, float]]]:
        """The rows' chunks as (row index in grid_rows, row span, chunk), the columns [x0, x1]
        the chunks that span no other fall into, and the reach of a head spanning by the
        partial rule under it (`ruled_head`, by its chunk's id): the columns it covers."""
        rows, between, vertical = self.rows, self.between, self.vertical
        found = [self.chunks_of(row, i) for i, row in enumerate(rows)]
        items: list[Chunk] = []
        for i, row in enumerate(rows):
            r = sum(1 for j in range(i) if j not in between)
            for ch in self.covered_gaps_joined(found, i):
                items.append((r - 1, 2, ch) if i in between else (r, 1, ch))

        # A head over a partial rule (\multicolumn{2}{c}{IV} over \cmidrule(lr){4-5}) spans the
        # columns the rule covers: the rule lies under its words, nearer them than the next row,
        # its middle inside the rule, alone in its row there, and another row has two separate
        # chunks with their middles inside the rule. Its words alone need not say so: 'IV'
        # (8.7 pt) lay inside the extent of column (3)'s '-0.031**' and so made no merge, or, over
        # short cells, in the gap between (3) and (4), a column of its own: six columns for a
        # five-column tabular (hunt audit2-2). A \cmidrule{2-2} under a one-column head covers
        # one chunk of every other row, and spans nothing. Only a head row - it and every row
        # above it over a partial rule (a two-level head's 'All' and its 'A', 'B'): in the body,
        # under a \midrule or an \hline, a lone value over a \cline{2-3} is a blank cell's
        # neighbour ('Bob & & 7' merged its 7 over Mon and Tue, codereview17). A rule repeated
        # under a row below one it was under already is a ruled grid's, no head's: \cline{2-3}
        # under every row made every row a head row, Bob's too (codereview18).
        def middle(ch: list[Span]) -> float:
            x0, x1 = extent(ch)
            return (x0 + x1) / 2

        heads = len(self.base) - 1
        seen: list[Rule] = []
        for k in range(len(self.base) - 1):
            a, b = self.base[k], self.base[k + 1]
            under = [h for h in partial if a < h.rect.cy < (a + b) / 2]
            if not under or any(abs(h.rect.x0 - g.rect.x0) <= 1 and abs(h.rect.x1 - g.rect.x1) <= 1
                                for h in under for g in seen):
                heads = k
                break
            seen += under
        heads_end = self.base[heads] if self.base else 0.0

        def ruled_head(item: Chunk) -> tuple[float, float] | None:
            r, _, ch = item
            base = max(s.baseline for s in ch)
            below = [b for b in self.base if b > base + 0.5 * self.size]
            if not below or base >= heads_end - 0.5 * self.size:
                return None
            for h in partial:
                lo, hi = h.rect.x0, h.rect.x1
                if not base < h.rect.cy < (base + min(below)) / 2 or not lo < middle(ch) < hi or \
                        any(it[0] == r and it[2] is not ch and lo < middle(it[2]) < hi for it in items):
                    continue
                for r2 in {it[0] for it in items if it[0] != r}:
                    inside = sorted(extent(it[2]) for it in items if it[0] == r2 and lo < middle(it[2]) < hi)
                    if any(b[0] > a[1] for a, b in zip(inside, inside[1:])):
                        # (2 pt in from its ends: an untrimmed \cmidrule{4-5} starts on the bound
                        # between columns 3 and 4, and touches column 3 there)
                        return lo + 2, hi - 2
            return None

        # A chunk overlapping two separate chunks of another row (\multicolumn), crossing a
        # vertical rule or over a partial rule spanning columns (`ruled_head`), spans several
        # columns; columns come from the other chunks.
        def spanning(item: Chunk) -> bool:
            r, _, ch = item
            x0, x1 = extent(ch)
            if any(x0 + 1 < v.rect.cx < x1 - 1 for v in vertical) or ruled_head(item) is not None:
                return True
            for r2 in {it[0] for it in items if it[0] != r}:
                under = sorted(extent(it[2]) for it in items if it[0] == r2 and extent(it[2])[0] < x1 and x0 < extent(it[2])[1])
                if any(b[0] > a[1] for a, b in zip(under, under[1:])):
                    return True
            return False

        # Columns set closer than half an em (\tabcolsep cut down, @{\hspace{4pt}}) join a row's
        # cells into one chunk as if they were words of one phrase, and that chunk spans the
        # table - in Slides one merged cell, too narrow for its words, which wraps. Cut such a
        # chunk between two words where no other row has anything, and every other row reaching
        # both sides has a gap there, when every piece lines up with the cell under it in every
        # other row (left, right or centre edge: a \multicolumn header centred over two columns has
        # its word gap on the column gap too, and its words line up with nothing - or with one
        # cell somewhere by chance, which is why it is every row) and no piece spans anything.
        def cut(item: Chunk) -> list[Chunk]:
            r, rs, ch = item
            others = [extent(it[2]) for it in items if it[0] != r]
            rows_of = [[extent(it[2]) for it in items if it[0] == r2] for r2 in {it[0] for it in items if it[0] != r}]
            pieces: list[list[Span]] = []
            start = 0
            for k in range(1, len(ch)):
                a, b = ch[k - 1].rect.x1, ch[k].rect.x0
                x = (a + b) / 2
                if not any(x0 - 0.5 < x < x1 + 0.5 for x0, x1 in others) and \
                        any(x1 <= a for x0, x1 in others) and any(x0 >= b for x0, x1 in others):
                    pieces.append(ch[start:k])
                    start = k
            pieces.append(ch[start:])

            def lined_up(p: list[Span]) -> bool:
                x0, x1 = extent(p)
                under = [(o0, o1) for row in rows_of for o0, o1 in row if o0 < x1 and x0 < o1]
                return bool(under) and all(abs(x0 - o0) <= 0.5 or abs(x1 - o1) <= 0.5 or abs(x0 + x1 - o0 - o1) <= 1
                                           for o0, o1 in under)
            return [(r, rs, p) for p in pieces] if all(map(lined_up, pieces)) else [item]

        for it in [it for it in items if len(it[2]) > 1 and spanning(it)]:
            parts = cut(it)
            if len(parts) > 1:
                at = items.index(it)
                items[at:at + 1] = parts
                if any(spanning(p) for p in parts):
                    items[at:at + len(parts)] = [it]
        wide = [it for it in items if spanning(it)]
        intervals = sorted(extent(it[2]) for it in items if it not in wide)
        columns: list[list[float]] = []
        for x0, x1 in intervals:
            if columns and x0 < columns[-1][1] + 1 and not any(columns[-1][1] - 1 < v.rect.cx < x0 + 1 for v in vertical):
                columns[-1][1] = max(columns[-1][1], x1)
            else:
                columns.append([x0, x1])
        reach = {id(it[2]): r for it in wide for r in [ruled_head(it)] if r is not None}
        return items, columns, reach


def extent(ch: list[Span]) -> tuple[float, float]:
    return ch[0].rect.x0, ch[-1].rect.x1


FRACTION_CHARS = 6  # letters a cell's fraction may hold, as classify_reasons.simple_fraction's


def cell_fractions(rules: list[Rule], spans: list[Span], size: float) -> list[Fraction]:
    """The inline fractions in a table's cells (`$-1.765~\\frac{mV}{\\mu s}$`): a horizontal rule
    with words set smaller than the table's right on it and right under it, all within its ends,
    one part running from end to end (TeX makes the bar as long as the wider part) and the other
    centred on it, no more than FRACTION_CHARS letters in all. Its bar was taken for a partial
    rule, and its parts were read as a superscript and a subscript side by side, no bar between
    them ('-1.765 ^mV _µs', real_zds-2022-drivers slide 85). (A \\cmidrule under a small head has
    its head a row's pitch above it, and its columns' words never both at its ends.)"""
    out: list[Fraction] = []
    for h in rules:
        bar = h.rect
        if bar.h > 1.5 or bar.w > 4 * size:
            continue
        within = [s for s in spans if s.text.strip() and s.size < 0.85 * size and
                  s.rect.x0 >= bar.x0 - 1 and s.rect.x1 <= bar.x1 + 1]
        above = sorted((s for s in within if s.rect.cy < bar.cy and bar.cy - s.baseline <= 0.5 * s.size),
                       key=lambda s: s.rect.x0)
        below = sorted((s for s in within if s.rect.cy > bar.cy and s.baseline - bar.cy <= 1.2 * s.size),
                       key=lambda s: s.rect.x0)
        if not above or not below or len("".join(s.text for s in above + below).replace(" ", "")) > FRACTION_CHARS:
            continue
        sides = [(min(s.rect.x0 for s in part), max(s.rect.x1 for s in part)) for part in (above, below)]
        full = any(abs(a - bar.x0) <= 1 and abs(b - bar.x1) <= 1 for a, b in sides)
        if full and all(abs((a + b) / 2 - bar.cx) <= 0.05 * bar.w + 1 for a, b in sides):
            out.append((bar, above, below))
    return out


def dashed_rules(horizontal: list[Rule]) -> list[Rule]:
    """horizontal with each dashed rule's dashes one rule from its first dash to its last:
    arydshln's \\hdashline and \\cdashline{2-3} (4 pt dashes 4.6 pt apart, the first and
    last cut to half). Each dash alone was a rule along no whole cell, which keeps a table a
    picture (`table_borders`: an \\overline); joined, the rule is a row rule or its cells'
    borders, drawn solid (a border says no dash). Dashes: three pieces or more at one height,
    colour and weight, none longer than DASH_MAX_PT, the inner ones of one length and the ends
    no longer, one gap between each two, over 1 pt and at most 1.5 lengths."""
    joined: dict[int, Rule] = {}  # (by id of the first dash: the rule takes its place)
    dashed: set[int] = set()
    rows: dict[tuple[float, RawColor, float], list[Rule]] = {}
    for h in horizontal:
        rows.setdefault((round(h.rect.cy, 1), h.color, h.weight), []).append(h)
    for row in rows.values():
        chains: list[list[Rule]] = []
        for h in sorted(row, key=lambda h: h.rect.x0):
            chain = chains[-1] if chains else None
            a = chain[-1] if chain else None
            gap = h.rect.x0 - a.rect.x1 if a else 0.0
            if chain and a and max(a.rect.w, h.rect.w) <= DASH_MAX_PT and 1 < gap <= 1.5 * max(a.rect.w, h.rect.w) and (
                    len(chain) < 2 or abs(gap - (chain[1].rect.x0 - chain[0].rect.x1)) <= DASH_TOLERANCE):
                chain.append(h)
            else:
                chains.append([h])
        for chain in chains:
            inner = [h.rect.w for h in chain[1:-1]]
            if len(chain) >= 3 and max(inner) - min(inner) <= DASH_TOLERANCE and \
                    max(chain[0].rect.w, chain[-1].rect.w) <= max(inner) + DASH_TOLERANCE:
                joined[id(chain[0])] = replace(chain[0], rect=union_all(h.rect for h in chain))
                dashed |= {id(h) for h in chain[1:]}
    return [joined.get(id(h), h) for h in horizontal if id(h) not in dashed]


@dataclass(frozen=True, kw_only=True)
class Radical:
    """A cell's \\sqrt (`cell_radicals`): its bar, its sign and the words under the bar."""
    bar: Rule
    sign: Span
    radicand: list[Span]


def cell_radicals(rules: list[Rule], spans: list[Span]) -> list[Radical] | None:
    """The radicals in a table's cells: a √ and the horizontal rule starting where it ends, at
    its height (`GraphicsMixin`'s radical vinculum), over the words under it. A √ hangs from its
    origin: in `\\sqrt{x}` its baseline was 7.93 pt above its row's, a row of its own, and its bar
    a partial rule over no cell, dropped (layout-4: 'Root | x' under a row ' | √ |'). None when a
    bar has no words under it, which a cell could not say."""
    out: list[Radical] = []
    for s in spans:
        if s.text.strip() != "√":
            continue
        bar = next((h for h in rules if abs(h.rect.x0 - s.rect.x1) <= 0.5 and s.rect.y0 <= h.rect.cy <= s.rect.y1), None)
        if bar is None:
            continue
        under = sorted((t for t in spans if t is not s and t.text.strip() and t.rect.x0 >= bar.rect.x0 - 0.5
                        and t.rect.x1 <= bar.rect.x1 + 0.5 and 0 < t.baseline - bar.rect.cy <= 1.2 * s.size),
                       key=lambda t: t.rect.x0)
        if not under:
            return None
        out.append(Radical(bar=bar, sign=s, radicand=under))
    return out


def radical_signs(spans: list[Span], radicals: list[Radical]) -> list[Span]:
    """The spans with each radical's sign set on its radicand's baseline, written √x - or
    √(x+1) when more than one character, not a number, is under the bar, which Slides lacks."""
    swap: dict[int, Span] = {}
    for r in radicals:
        main = [t for t in r.radicand if t.size >= 0.9 * max(x.size for x in r.radicand)]
        swap[id(r.sign)] = replace(r.sign, baseline=statistics.fmean(t.baseline for t in main))
        words = "".join(t.text for t in r.radicand).replace(" ", "")
        if len(words) > 1 and not words.isdigit():
            first, last = r.radicand[0], r.radicand[-1]
            swap[id(first)] = replace(first, text="(" + first.text.lstrip())
            last = swap.get(id(last), last)
            swap[id(r.radicand[-1])] = replace(last, text=last.text.rstrip() + ")")
    return [swap.get(id(s), s) for s in spans]


def ball_bullet(ball: Rect, spans: list[Span]) -> Span | None:
    """A list item's ball (`TablesMixin.item_ball`) as the bullet character its words carry: a
    span of its own over the ball, on its item's first word's line and in its colour, written in
    CMSY (TeX's \\textbullet; not a face `square_bullets` makes square). None when no word
    stands right after it."""
    word = min((s for s in spans if s.rect.x0 >= ball.x1 - 0.5 and s.rect.x0 - ball.x1 <= ITEM_LABEL_SEP_EM * s.size + 0.5
                and s.baseline - 0.9 * s.size <= ball.cy <= s.baseline + 0.1 * s.size),
               key=lambda s: s.rect.x0, default=None)
    if word is None:
        return None
    return replace(word, id=f"{word.id}•", text="•", font="CMSY10", rect=ball, reading=None, visual=None,
                   link=None, underline=False, strike=False, highlight=None, decor_to=None, pad_left=False,
                   pad_right=False, grid=None)


def fraction_slashes(lines: list[list[Span]], fractions: list[Fraction]) -> list[list[Span]]:
    """A cell's lines with each fraction in them set as text lines set one (`reading_order`): its
    numerator, a fraction slash at the line's size, its denominator. The parts keep their sizes
    and baselines - the numerator a superscript, the denominator a subscript (`span_runs`) - and
    are laid side by side across the bar's extent, so that the words before and after keep their
    spaces and none comes between."""
    out: list[list[Span]] = []
    for line in lines:
        ids = {id(s) for s in line}
        for bar, above, below in fractions:
            parts = above + below
            if not all(id(s) in ids for s in parts):
                continue
            rest = [s for s in line if not any(s is p for p in parts)]
            if not rest:
                continue
            main = max(rest, key=lambda s: (s.info.family not in ("math", "icon"), s.size))
            mid = bar.cx

            def laid(part: list[Span], lo: float, hi: float) -> list[Span]:
                a0, a1 = min(s.rect.x0 for s in part), max(s.rect.x1 for s in part)
                k = (hi - lo) / max(a1 - a0, 0.01)
                return [replace(s, reading=None, rect=Rect(lo + (s.rect.x0 - a0) * k, s.rect.y0,
                                                           lo + (s.rect.x1 - a0) * k, s.rect.y1)) for s in part]
            slash = replace(main, id=f"{main.id}/", text=FRACTION_SLASH, reading=None, visual=None,
                            rect=Rect(mid, main.rect.y0, mid, main.rect.y1))
            line = [s for s in rest if s.rect.cx < bar.x0] + laid(above, bar.x0, mid) + [slash] + \
                laid(below, mid, bar.x1) + [s for s in rest if s.rect.cx >= bar.x0]
            ids = {id(s) for s in line}
        out.append(line)
    return out


# A bullet glyph a font draws as a filled square (render.glyph_ink: LM Sans's \textbullet, a 0.29 em
# square, in every LMSans cut of the corpus and test decks; CMSY's, Fira's, Biolinum's, cm-super's
# and txfonts' are discs).
SQUARE_BULLET_FONT = re.compile(r"LMSans\d+-")
SQUARE_BULLET = "▪"


def beside_words(icon: Span, words: list[Span], size: float) -> bool:
    """An icon glyph within half an em of a word on its baseline: in that word's cell."""
    return any(o.rect.x0 - 0.5 * size < icon.rect.x1 and icon.rect.x0 < o.rect.x1 + 0.5 * size
               and abs(o.baseline - icon.baseline) <= 0.5 * size for o in words)


def cell_icon(s: Span) -> bool:
    """A span of a cell that is a picture over a hole or an emptied cell, not text: an icon
    font's glyph with no Unicode (U+FFFD), or an inline picture's stand-in (`stand_in`)."""
    return s.info.family == "icon" and "�" in s.text or stand_in(s)


def icon_cell(lines: list[list[Span]], fractions: list[Fraction]) -> tuple[list[Run], list[int]] | None:
    """A cell's runs and line starts (`cell_runs`), each icon glyph with no Unicode that opens or
    closes its words (fontawesome5's `\\faCheckCircle\\ done`, U+FFFD) a hole: no-break spaces
    as wide as the icon and the gap to the word beside it, under the icon's picture (`ReadTable`;
    a word space the word's span starts with stays the word's). A left column's words then start
    where the PDF's do, after the icon, and a centred or right one's are about as wide as the
    PDF's. An inline picture between two words (`stand_in`: "ok \\includegraphics{gear} done")
    is a hole from the one word to the other, its two word spaces with it: the stand-in's
    character went into the cell, "ok \ufffc done". None for an icon glyph between words, or
    either in a wrapped cell: no hole we could place there. (Refused, a status table of
    "✓ done", "⚠ at risk" was one picture, talks-1.)"""
    icons = [s for line in lines for s in line if cell_icon(s)]
    if not icons:
        return square_bullets(cell_runs(fraction_slashes(lines, fractions)))
    words = sorted((s for s in lines[0] if s not in icons), key=lambda s: s.rect.x0)
    if len(lines) > 1 or not words:
        return None
    lead = [s for s in icons if s.rect.x1 <= words[0].rect.x0 + 0.5]
    tail = [s for s in icons if s.rect.x0 >= words[-1].rect.x1 - 0.5]
    inner = sorted((s for s in icons if s not in lead and s not in tail), key=lambda s: s.rect.x0)
    if not all(map(stand_in, inner)):
        return None
    groups: list[list[Span]] = []  # (the words from one inner picture to the next)
    rest = words
    for s in inner:
        groups.append([w for w in rest if w.rect.cx < s.rect.cx])
        rest = [w for w in rest if w.rect.cx >= s.rect.cx]
    groups.append(rest)
    if not all(groups):
        return None
    runs, starts = square_bullets(cell_runs(fraction_slashes([groups[0]], fractions)))
    first, last = words[0], words[-1]

    def hole(x0: float, x1: float, beside: Span) -> Run:
        return {"text": " ", "font": beside.font, "family": family_of(beside), "size": round(beside.size, 2),
                "bold": False, "italic": False, "smallcaps": False, "color": beside.color, "link": None,
                "script": None, "underline": False, "highlight": None, "hole": round(x1 - x0, 2),
                "hole_x0": round(x0, 2), "before": [], "next_x0": None}
    for before, after in zip(groups, groups[1:]):
        runs = runs + [hole(before[-1].rect.x1, after[0].rect.x0, before[-1])] + \
            square_bullets(cell_runs(fraction_slashes([after], fractions)))[0]
    if lead:
        runs = [hole(min(s.rect.x0 for s in lead), first.rect.x0, first)] + runs
    if tail:
        runs = runs + [hole(last.rect.x1, max(s.rect.x1 for s in tail), last)]
    return runs, starts


def broken_cell(lines: list[list[Span]], fractions: list[Fraction]) -> tuple[list[Run], list[int]]:
    """The runs of a cell TeX broke into lines by hand (`TableCells.join_broken`): each line's
    runs (`cell_runs`), a soft break (HAND_BREAK) between them, where Slides breaks too however
    wide its column; no line starts, which would make it a wrapped cell (`wrapped`) that Slides
    breaks by its column's width. Its lines hold no icon (`TableCells.stacked`)."""
    runs: list[Run] = []
    for line in lines:
        more, _ = square_bullets(cell_runs(fraction_slashes([line], fractions)))
        if runs and more:
            more[0] = with_text(more[0], HAND_BREAK + more[0]["text"].lstrip())
            if look(runs[-1]) == look(more[0]):
                runs[-1] = with_text(runs[-1], runs[-1]["text"].rstrip() + more[0]["text"])
                more = more[1:]
            else:
                runs[-1] = with_text(runs[-1], runs[-1]["text"].rstrip())
        runs += more
    return runs, []


def square_bullets(cell: tuple[list[Run], list[int]]) -> tuple[list[Run], list[int]]:
    """A cell's runs (cell_runs) with each bullet a font draws as a square (SQUARE_BULLET_FONT)
    written as one: a tabular's hand-made items (`\\tabitem` = `~~\\llap{\\textbullet}~~`) came
    out larger round dots (real_zds-2022-drivers slide 51). One character for another: the line
    starts stay."""
    runs, starts = cell
    return [with_text(r, r["text"].replace("•", SQUARE_BULLET)) if "•" in r["text"] and
            SQUARE_BULLET_FONT.match(r["font"]) else r for r in runs], starts


def column_bounds(frame: Rect, columns: list[list[float]], vertical: list[Rule], fills: list[Fill]) -> list[float]:
    """Where the table's columns part: on a vertical rule between them, else where cell
    shading starts (exactly at TeX's column edges), else halfway; the frame at both ends."""
    bounds = [frame.x0]
    fill_edges = sorted({round(f.rect.x0, 2) for f in fills})
    for a, b in zip(columns, columns[1:]):
        rule = [v.rect.cx for v in vertical if a[1] - 1 <= v.rect.cx <= b[0] + 1] or \
            [x for x in fill_edges if a[1] - 1 <= x <= b[0] + 1]
        bounds.append(rule[0] if rule else (a[1] + b[0]) / 2)
    bounds.append(frame.x1)
    return bounds


@dataclass(frozen=True, kw_only=True)
class TableCells:
    """A table's chunks set in its grid: `cells[row][col]` the words of the cell starting there,
    `merges` the cells spanning several rows or columns (`extent_of`: where their words run, by
    index in merges), `placed` each column's single cells, `heads` its cell in the first row and
    `row_of` a single cell's row (by id). `rows` are the grid's rows, `cell_lines` each cell's
    lines, `row_lines` and `last_line` each row's number of lines and last baseline: one line a
    row as `place_cells` sets them, a wrapped cell's lines one cell after `join_wrapped`, a cell
    broken by hand's after `join_broken` (`broken`: those cells, by row and column; `middle` the
    cells beside them TeX centres on their lines)."""
    rows: list[list[Span]]
    cells: list[list[list[Span]]]
    placed: list[list[list[Span]]]
    heads: list[list[Span] | None]
    merges: list[Merge]
    extent_of: dict[int, tuple[float, float]]
    row_of: dict[int, int]
    row_lines: list[int]
    last_line: list[float]
    cell_lines: list[list[list[list[Span]]]]
    broken: list[tuple[int, int]]
    middle: list[tuple[int, int]]

    def stacked(self, g: int, h: int) -> tuple[list[int], list[tuple[int, int]]] | None:
        """Rows g to h as the lines of one row whose cells TeX broke by hand (`join_broken`): the
        columns holding a single line in every one of them (the broken cells), and (row, col) of
        each other column's one entry - a cell on the first line, a single cell on a later line
        or a merge within the rows (\\makecell's neighbours, centred on its lines). None when
        a merge runs past the rows, a column holds two entries, the last line holds anything
        but a broken cell's line, a line is a wrapped cell's or holds an icon (a picture over
        its hole: `icon_cell`), or no column is broken - or every column is: rows with words
        in every column on every line are rows of their own, whatever is drawn beside them (a
        longtable's '1 | Алжир | ...' over '2 | Ангола | ...', its side rules' 7.97 pt segments
        overlapping at a 7.12 pt pitch, one of them over both baselines)."""
        rows = range(g, h + 1)
        n_cols = len(self.placed)
        merged = {(m["row"], m["col"]) for m in self.merges}
        for m in self.merges:
            top, end = m["row"], m["row"] + m["rows"] - 1
            if top <= h and end >= g and not g <= top <= end <= h:
                return None
        broken: list[int] = []
        entries: list[tuple[int, int]] = []
        for c in range(n_cols):
            held = [r for r in rows if self.cells[r][c]]
            if len(held) == len(rows) and not any((r, c) in merged for r in rows):
                broken.append(c)
            elif len(held) == 1:
                entries.append((held[0], c))
            elif held:
                return None
        if not broken or len(broken) == n_cols or any(r == h for r, _ in entries) or \
                any(len(self.cell_lines[r][c]) > 1 for r in rows for c in range(n_cols)) or \
                any(cell_icon(s) for r in rows for c in broken for s in self.cells[r][c]):
            return None
        return broken, entries

    def join_broken(self, cont: set[int], col_info: list[Column], horizontal: list[Rule], vertical: list[Rule],
                    size: float) -> tuple["TableCells", set[int], list[Column]]:
        """A cell TeX broke into lines by hand (\\makecell{raw\\\\pixels}, \\thead{Training\\\\data})
        stands as rows of its own up to here: a line in its column in each, its neighbours one
        entry for all of them (a \\multirow between two, `between`, on its first line, or empty).
        The rows join into one: the cell one of several lines (`broken`, its lines written with
        soft breaks: `broken_cell`), the entries beside it its row's cells, centred on its lines
        where TeX centred them (`middle`). Read as rows, the head row of a booktabs table was
        'Model | Training | Accuracy | Params' over ' | data | (%) |', a |c|c| table's
        'raw | label' over 'pixels |' (packages-8).

        Only on evidence that the lines are one row's, never across a rule between them (a
        \\multirow{2}{*}{CNN} beside ImageNet over CIFAR is two rows set alike):
        - a vertical rule's segment runs over their lines, from over the first one's letters to
          under the last one's (`ROW_WALL_ASCENT_EM`, `ROW_WALL_DEPTH_EM`), and over no other
          row's baseline: a tabular draws its `|` row by row (144.75-171.85 over 'Column' and
          'families' where every other row's segment is 13.55 pt; 155.28-182.38 over 'raw' and
          'pixels', from 0.87 em over raw's baseline to 0.37 em under pixels'). Not shading, which
          a panel behind the table or a \\cellcolor over a \\multirow spreads over two rows too;
        - or each line stands closer to the next than any tabular row can, at the body's size,
          and than any other two rows of the table do without a rule between
          (`HAND_BREAK_PITCH_EM`, `HAND_BREAK_PITCH`): a row is at least its strut tall, and
          \\thead's \\footnotesize lines are 10.96 pt apart where the body's rows are 13.55.

        Columns, merges and alignments are found line by line first (`column_info`); a \\multirow
        between the lines that was centred among its column's words keeps that, as a row of the
        column set centred (`centred`: \\thead{Deliverable} over a left column, beside
        \\makecell{Due\\\\month}). `cont`: the grid rows holding a wrapped cell's further lines
        (`join_wrapped`), which no broken cell's lines touch; returned, with `col_info`, numbered
        as the rows are after the join."""
        n = len(self.rows)
        base = [line_base(row) for row in self.rows]
        body = statistics.median(s.size for row in self.rows for s in row)

        def ruled(r: int) -> bool:  # (a rule between rows r and r + 1)
            return any(base[r] + ROW_RULE_DEPTH_EM * size < u.rect.cy < base[r + 1] - ROW_RULE_HEIGHT_EM * size
                       for u in horizontal)

        unruled = {r: base[r + 1] - base[r] for r in range(n - 1) if not ruled(r)}

        def drawn_once(rect: Rect, g: int, h: int) -> bool:  # (from over the first line's letters to under the last's)
            return rect.y0 < base[g] - ROW_WALL_ASCENT_EM * size and rect.y1 > base[h] + ROW_WALL_DEPTH_EM * size and \
                not any(rect.y0 < base[k] < rect.y1 for k in range(n) if not g <= k <= h)

        def evidence(g: int, h: int) -> bool:
            if any(ruled(r) for r in range(g, h)) or h - g + 1 >= n:
                return False
            if any(drawn_once(v.rect, g, h) for v in vertical):
                return True
            others = [p for r, p in unruled.items() if not g <= r < h]
            return bool(others) and all(base[r + 1] - base[r] < min(HAND_BREAK_PITCH * min(others), HAND_BREAK_PITCH_EM * body)
                                        for r in range(g, h))

        blocks: list[tuple[int, int, list[int], list[tuple[int, int]]]] = []
        g = 0
        while g < n - 1:
            found = next(((h, got) for h in range(min(n - 1, g + HAND_BROKEN_LINES - 1), g, -1)
                          if not any(r in cont for r in range(g, h + 2))
                          for got in [self.stacked(g, h)] if got is not None and evidence(g, h)), None)
            if found is None:
                g += 1
                continue
            h, (broken_cols, entries) = found
            blocks.append((g, h, broken_cols, entries))
            g = h + 1
        if not blocks:
            return self, cont, col_info
        head_of = {r: g for g, h, _, _ in blocks for r in range(g, h + 1)}
        keep = [r for r in range(n) if head_of.get(r, r) == r]
        at = {r: k for k, r in enumerate(keep)}
        cells = [[list(cell) for cell in row] for row in self.cells]
        cell_lines = [[list(lines) for lines in row] for row in self.cell_lines]
        row_lines, last_line = list(self.row_lines), list(self.last_line)
        broken, middle = list(self.broken), list(self.middle)
        merged = {(m["row"], m["col"]): m for m in self.merges}
        # (rows set centred over their column, `centred`, numbered as they are after the join)
        centred = [sorted({at[head_of.get(r, r)] for r in c.get("centred", [])}) for c in col_info]
        for g, h, broken_cols, entries in blocks:
            for c in broken_cols:
                lines = [self.cells[r][c] for r in range(g, h + 1)]
                cells[g][c], cell_lines[g][c] = [s for line in lines for s in line], lines
                # (lines of several words out to a left column's edge are TeX's wrap, a tabularx X
                # cell `TableRows.find_wrapped` did not join: a wrapped cell, which Slides wraps
                # again when a person types into it - not a soft break at the PDF's wrap)
                x1 = col_info[c]["x1"]
                if not (col_info[c]["align"] == "left" and all(
                        abs(max(s.rect.x1 for s in line) - x1) <= 0.5 and
                        len(" ".join(s.text for s in line).split()) >= WRAPPED_LINE_WORDS for line in lines[:-1])):
                    broken.append((at[g], c))
            for r, c in entries:
                cells[g][c], cell_lines[g][c] = self.cells[r][c], self.cell_lines[r][c]
                m = merged.get((r, c))
                if r > g or m is not None and m["rows"] > 1:
                    middle.append((at[g], c))
                # (a \multirow between the lines is a single cell of the row now: centred among
                # its column's words where it was, \thead{Deliverable} over a left column)
                if m is not None and m["cols"] == 1 and m["align"] == "center" and col_info[c]["align"] != "center":
                    centred[c] = sorted(set(centred[c]) | {at[g]})
            row_lines[g], last_line[g] = h - g + 1, self.last_line[h]
        merges: list[Merge] = []
        extent_of: dict[int, tuple[float, float]] = {}
        for k, m in enumerate(self.merges):
            g = head_of.get(m["row"])
            if g is not None and m["cols"] == 1:
                continue
            extent_of[len(merges)] = self.extent_of[k]
            merges.append(Merge(row=at[m["row"]] if g is None else at[g], col=m["col"],
                                rows=m["rows"] if g is None else 1, cols=m["cols"], align=m["align"]))
        columns: list[Column] = []
        for c, rows in zip(col_info, centred):
            column: Column = {**c}
            if rows:
                column["centred"] = rows
            columns.append(column)
        return replace(self, rows=[self.rows[r] for r in keep], cells=[cells[r] for r in keep],
                       cell_lines=[cell_lines[r] for r in keep], row_lines=[row_lines[r] for r in keep],
                       last_line=[last_line[r] for r in keep], merges=merges, extent_of=extent_of,
                       broken=broken, middle=middle), {at[r] for r in cont}, columns

    def join_wrapped(self, cont: set[int]) -> "TableCells":
        """A wrapped cell's next lines were rows of their own up to here (columns, merges and
        alignments are found line by line); now they join the cell they continue, one cell of
        several lines that Slides wraps in its column as TeX did - and wraps again when a person
        types into it. Not across a merged cell: that grid is not one we understand line by
        line. cont: the grid rows holding a wrapped cell's further lines."""
        n_rows, n_cols = len(self.rows), len(self.placed)
        cells = self.cells
        merged_rows = {g for m in self.merges for g in range(m["row"], m["row"] + m["rows"])}
        if not cont or cont & merged_rows or 0 in cont:
            return self
        row_lines = list(self.row_lines)
        last_line = list(self.last_line)
        cell_lines = [[list(lines) for lines in row] for row in self.cell_lines]
        keep: list[int] = []
        head_of: dict[int, int] = {}
        for g in range(n_rows):
            if g in cont:
                head_of[g] = keep[-1]
            else:
                keep.append(g)
        for g, h in sorted(head_of.items()):
            row_lines[h] += 1
            last_line[h] = last_line[g]
            for cc in range(n_cols):
                if cells[g][cc]:
                    cell_lines[h][cc].append(cells[g][cc])
        at = {g: k for k, g in enumerate(keep)}
        return replace(self, merges=[Merge(row=at[m["row"]], col=m["col"], rows=m["rows"], cols=m["cols"], align=m["align"])
                                     for m in self.merges],
                       rows=[self.rows[g] for g in keep], cell_lines=[cell_lines[g] for g in keep],
                       row_lines=[row_lines[g] for g in keep], last_line=[last_line[g] for g in keep])


def place_cells(items: list[Chunk], bounds: list[float], grid_rows: list[list[Span]],
                reach: dict[int, tuple[float, float]]) -> TableCells | None:
    """Each chunk (row, row span, words) in the cells its words cover, a head over a partial
    rule those its rule covers too (`reach`, by the chunk's id: `TableRows.chunks`), or None
    when a chunk covers no column or two chunks the same cell."""
    n_cols = len(bounds) - 1
    cells: list[list[list[Span]]] = [[[] for _ in range(n_cols)] for _ in grid_rows]
    placed: list[list[list[Span]]] = [[] for _ in range(n_cols)]
    heads: list[list[Span] | None] = [None] * n_cols  # (each column's cell in the first row)
    extent_of: dict[int, tuple[float, float]] = {}  # (a merged cell's words, by its index in merges)
    merges: list[Merge] = []
    covered: dict[tuple[int, int], Chunk] = {}
    row_of: dict[int, int] = {}  # (a single cell's words, by id: its row)
    for it in items:
        r, rs, ch = it
        x0, x1 = extent(ch)
        lo, hi = reach.get(id(ch), (x0, x1))
        lo, hi = min(lo, x0), max(hi, x1)
        cols = [i for i in range(n_cols) if bounds[i] < hi - 0.5 and lo + 0.5 < bounds[i + 1]]
        if not cols:
            return None
        c0, cs = cols[0], len(cols)
        for rr in range(r, r + rs):
            for cc in range(c0, c0 + cs):
                if covered.get((rr, cc), it) is not it:
                    return None  # overlapping cells: not a grid we understand
                covered[(rr, cc)] = it
        cells[r][c0].extend(ch)
        if rs > 1 or cs > 1:
            mid = (bounds[c0] + bounds[c0 + cs]) / 2
            align: Align = "center" if abs((x0 + x1) / 2 - mid) <= 2 else "left" if x0 - bounds[c0] < bounds[c0 + cs] - x1 \
                else "right"
            merges.append(Merge(row=r, col=c0, rows=rs, cols=cs, align=align))
            extent_of[len(merges) - 1] = (x0, x1)
        else:
            placed[c0].append(ch)
            row_of[id(ch)] = r
            if r == 0 and rs == 1:
                heads[c0] = ch
    # (one line a row until join_wrapped: a row's last baseline is its baseline)
    return TableCells(rows=grid_rows, cells=cells, placed=placed, heads=heads, merges=merges, extent_of=extent_of,
                      row_of=row_of, row_lines=[1] * len(grid_rows), last_line=[line_base(row) for row in grid_rows],
                      cell_lines=[[[cell] if cell else [] for cell in row] for row in cells], broken=[], middle=[])


def aligned(chunks: list[list[Span]], x0: float, x1: float) -> Align:
    left = all(abs(ch[0].rect.x0 - x0) <= 1 for ch in chunks)
    right = all(abs(ch[-1].rect.x1 - x1) <= 1 for ch in chunks)
    digits = sum(c.isdigit() for ch in chunks for s in ch for c in s.text)
    letters = sum(c.isalpha() for ch in chunks for s in ch for c in s.text)
    if left and right and digits > letters:
        return "right"  # equally wide numbers: right-aligned, like a number column
    return "left" if left else "right" if right else "center"


def column_info(columns: list[list[float]], cells: TableCells) -> list[Column]:
    """Each column's extent and alignment, its head's and body's when they differ."""
    col_info: list[Column] = []
    for (x0, x1), chunks, head in zip(columns, cells.placed, cells.heads):
        # (`body` is a pair, written as a list: `ir.deck_json` is the classified deck as JSON)
        info: Column = {"x0": round(x0, 2), "x1": round(x1, 2), "align": aligned(chunks, x0, x1)}
        # A column head set otherwise than its body (\thead centred over a left column, an S
        # column's head centred over numbers set flush right): the head row keeps its own
        # alignment (`head`) and the body its own, to the body's edges (`body`). As one, a
        # centred head took the body's left edge, or every number was centred.
        body = [ch for ch in chunks if ch is not head]
        # siunitx centres what is no number (a dash for a missing value) on the column, the head's
        # centre, while its numbers keep their decimal places, off the middle (r2_tables_v2 slide
        # 4): such a cell is set centred over the column like the head (`centred`, its rows), the
        # body's alignment is its numbers'.
        if head is not None:
            hc = (head[0].rect.x0 + head[-1].rect.x1) / 2

            def numeric(ch: list[Span]) -> bool:
                return any(c.isdigit() for s in ch for c in s.text)

            def on_axis(ch: list[Span]) -> bool:
                return abs((ch[0].rect.x0 + ch[-1].rect.x1) / 2 - hc) <= 1
            odd = [ch for ch in body if not numeric(ch) and on_axis(ch)]
            rest = [ch for ch in body if not any(ch is o for o in odd)]
            if odd and len(rest) >= 2 and all(numeric(ch) and not on_axis(ch) for ch in rest):
                bx0, bx1 = min(ch[0].rect.x0 for ch in rest), max(ch[-1].rect.x1 for ch in rest)
                info["align"] = aligned(rest, bx0, bx1)
                info["head"] = "center"
                info["body"] = (round(bx0, 2), round(bx1, 2))
                info["centred"] = sorted(cells.row_of[id(ch)] for ch in odd)
                col_info.append(info)
                continue
        if head is not None and len(body) >= 2:
            bx0, bx1 = min(ch[0].rect.x0 for ch in body), max(ch[-1].rect.x1 for ch in body)
            hx0, hx1 = head[0].rect.x0, head[-1].rect.x1
            if abs((hx1 - hx0) - (bx1 - bx0)) <= 2 or \
                    all(abs(ch[0].rect.x0 - bx0) <= 1 and abs(ch[-1].rect.x1 - bx1) <= 1 for ch in body):
                col_info.append(info)  # (a head as wide as its body, or a body of equally wide
                continue               # cells - ticks, numbers: set alike every way)
            how = aligned(body, bx0, bx1)
            own: Align | None = "left" if abs(hx0 - bx0) <= 1 else "right" if abs(hx1 - bx1) <= 1 else \
                "center" if abs((hx0 + hx1) - (bx0 + bx1)) <= 3 else None
            if own is not None and (own != how or how != info["align"]):
                info["align"] = how
                info["head"] = own
                info["body"] = (round(bx0, 2), round(bx1, 2))
        col_info.append(info)
    return col_info


def align_merges(cells: TableCells, col_info: list[Column]) -> None:
    """A \\multirow cell in one column is flush with the column's words or centred among them
    (a \\thead over a left column): its column says which, not the cell's bounds - a short
    word flush left in a narrow column sits near the middle of those either way."""
    for k, (x0, x1) in cells.extent_of.items():
        m = cells.merges[k]
        if m["cols"] == 1:
            cx0, cx1 = col_info[m["col"]].get("body") or (col_info[m["col"]]["x0"], col_info[m["col"]]["x1"])
            m["align"] = "left" if abs(x0 - cx0) <= 1 else "right" if abs(x1 - cx1) <= 1 else \
                "center" if abs((x0 + x1) - (cx0 + cx1)) <= 3 else m["align"]


def column_head(reach: tuple[float, float], box: Rect, stand: Rect, size: float, columns: list[list[float]],
                horizontal: list[Rule], baselines: list[float], words: list[Span]) -> bool:
    """Whether turned words (their `box`) are a column's head, turned to fit many columns
    (\\rotatebox{90}{Accuracy} over a column of 0.71, 0.84): `reach` (x0, x1) over a column of
    the table's words, `box` over none of them, and `stand` in a row - crossing no rule along
    it, the rules around it hold a row's baseline (the head row's 'Method', on which the heads
    stand). Its cell is left empty and keeps the PDF's height (rows end on the rules,
    `emit_tables.table_rows`). Refused for them, the whole table was one picture, its body's
    cells too (the hunt's odd-1, rot1: 59 of 248 characters native).

    A quarter turn's box is its words' (`reach` its middle, `stand` the box). A sloped head's
    box is the upright box of its turned font boxes, which reaches over the rule above it
    ('Accuracy' at 60 degrees: 4 pt over the top rule, its ink under it): its `reach` is the box,
    its `stand` the origin of its first glyph. A label turned beside rows in a column of its
    own (a \\multirow group's) is over no column's words: that table stays a picture."""
    lo, hi = reach
    if not any(lo <= x1 + 0.5 * size and x0 - 0.5 * size <= hi for x0, x1 in columns) or \
            any(w.rect.x0 < box.x1 and box.x0 < w.rect.x1 and w.rect.y0 < box.y1 and box.y0 < w.rect.y1 for w in words):
        return False
    along = [h.rect.cy for h in horizontal if h.rect.x0 <= stand.x1 and stand.x0 <= h.rect.x1]
    if any(stand.y0 + 0.5 < y < stand.y1 - 0.5 for y in along):
        return False
    above = max((y for y in along if y <= stand.y0 + 0.5), default=float("-inf"))
    below = min((y for y in along if y >= stand.y1 - 0.5), default=float("inf"))
    return any(above < b < below for b in baselines)


def line_base(row: list[Span]) -> float:
    return statistics.fmean(s.baseline for s in row if s.size >= 0.9 * max(x.size for x in row))


def row_boundary(baselines: list[float], y: float) -> int:
    return sum(b < y for b in baselines)


def table_borders(horizontal: list[Rule], vertical: list[Rule], frame: Rect, bounds: list[float],
                  columns: list[list[float]], baselines: list[float], size: float) -> tuple[list[Rule], list[Border]] | None:
    """Borders: rules across the whole table stay row rules; partial rules (\\cline,
    \\cmidrule) and vertical rules become the borders of the cells they run along. Returns
    (row rules, cell borders), or None for a vertical rule inside a column or a horizontal one
    inside the table along no whole cell (an \\overline: no border could draw it)."""
    n_rows, n_cols = len(baselines), len(columns)
    borders: list[Border] = []
    full = [h for h in horizontal if h.rect.x0 <= frame.x0 + 1.5 and h.rect.x1 >= frame.x1 - 1.5]
    for h in horizontal:
        if h in full:
            continue
        k = row_boundary(baselines, h.rect.cy)
        drawn = len(borders)
        for cc in range(n_cols):
            # (\cmidrule(l) is trimmed by half an em at its left end: it still underlines
            # every word of the column)
            if (h.rect.x0 <= bounds[cc] + 2.5 or h.rect.x0 <= columns[cc][0] + 1) and \
                    (h.rect.x1 >= bounds[cc + 1] - 2.5 or h.rect.x1 >= columns[cc][1] - 1):
                borders.append({"row": min(k, n_rows - 1), "col": cc, "position": "TOP" if k < n_rows else "BOTTOM",
                                "color": h.color, "weight": round(h.weight, 2), "y": round(h.rect.cy, 2)})
        if len(borders) == drawn and frame.y0 + 0.5 < h.rect.cy < frame.y1 - 0.5:
            return None  # (a rule inside the table along no whole cell, an \overline: no border draws it)
    for v in vertical:
        k = min(range(len(bounds)), key=lambda i: abs(bounds[i] - v.rect.cx))
        if abs(bounds[k] - v.rect.cx) > 1.5:
            # The second stroke of a double rule (||, \doublerulesep 2 pt beside the first):
            # a Slides border is one line, the one on the bound is written.
            if any(u is not v and abs(bounds[k] - u.rect.cx) <= 1.5 and abs(u.rect.cx - v.rect.cx) <= 4
                   and u.rect.y0 < v.rect.y1 and v.rect.y0 < u.rect.y1 for u in vertical):
                continue
            return None  # a rule inside a column
        for rr, b in enumerate(baselines):
            if v.rect.y0 <= b - 0.5 * size and v.rect.y1 >= b:
                borders.append({"row": rr, "col": min(k, n_cols - 1), "position": "LEFT" if k < n_cols else "RIGHT",
                                "color": v.color, "weight": round(v.weight, 2)})
    return full, borders


def row_heights(baselines: list[float], last_line: list[float], row_lines: list[int], size: float) -> list[float]:
    """Each row's height: the pitch to the next row's baseline. The last row: as tall as the
    one before it (as a line of a wrapped cell, when that one wraps), plus its own further
    lines."""
    n_rows = len(baselines)
    pitches = [b - a for a, b in zip(baselines, baselines[1:])] or [1.4 * size]
    lead = min([(e - b) / (k - 1) for b, e, k in zip(baselines, last_line, row_lines) if k > 1] or pitches)
    last = (pitches[-1] if n_rows < 2 or row_lines[-2] == 1 else lead) + last_line[-1] - baselines[-1]
    return pitches + [last] if n_rows > 1 else [last]


def slides_bottom(baselines: list[float], heights: list[float], row_lines: list[int], size: float,
                  page_w: float) -> float:
    """Where the table ends in Slides. A Slides row is at least its lines, 1.195 em x
    lineSpacing for the first and 1.2 em for each further one: emit's tables come with the
    .pptx, without the 7.2 pt of padding above and below an API-made table has
    (emit.table_rows)."""
    scale = 720.0 / page_w
    z = size * scale / 1.02
    body = [(1.195 + (k - 1) * 1.2) * z for k in row_lines]
    ratio = min(1.0, max(0.5, min(h * scale / b for h, b in zip(heights, body))))
    row_h = [max(h * scale, b * ratio) / scale for h, b in zip(heights, body)]
    top = baselines[0] - (0.968 * z - 0.72 - (1 - ratio) * 0.9 * z) / scale
    return top + sum(row_h)


def row_bands(shown: list[Fill], baselines: list[float]) -> list[tuple[int, float, float]]:
    """[row, top, bottom] of a row shaded by a band of its own (\\rowcolor, \\rowcolors: fills
    that hold its baseline and no other row's): emit puts the Slides row's edges there, as on
    a rule. Set just above its words instead, a shaded row began ~3 pt below its band and
    the words sat at the top of their fill (r2_tables_v1 slide 4)."""
    bands: list[tuple[int, float, float]] = []
    for rr, b in enumerate(baselines):
        own = [f.rect for f in shown if f.rect.y0 <= b <= f.rect.y1
               and sum(f.rect.y0 <= b2 <= f.rect.y1 for b2 in baselines) == 1]
        if own:
            bands.append((rr, round(min(r.y0 for r in own), 2), round(max(r.y1 for r in own), 2)))
    return bands
