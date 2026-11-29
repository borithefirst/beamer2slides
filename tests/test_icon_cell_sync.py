"""Sync of a table cell holding an icon's hole (`classify_tables.icon_cell`: fontawesome5's
`\\faCheckCircle\\ done`, the icon a picture over Roboto Mono no-break spaces in the cell's words).

The planner merged a table's cells from the base's and the deck's read-backs, which hold the
hole's no-break spaces, against `identity.plain_text` of the new conversion, which says "□" for
it: the icon cell differed from the base on the source's side whatever the source did. A person
who typed before the icon ("Q3 ✓ done") or took the icon out touched that "change", and the cell
read as one both sides rewrote - a text conflict, the deck's table kept whole and the source's
word in another cell ("SDK v3") never written; a deck that already said what the source now says
was a conflict too, not converged. Text boxes had this solved (`merge.predicted_text`,
`collapse_holes` on all three sides); tables now read the same way (`merge.predicted_cells`), and
sync, which merges the deck's real cells against the new table's, lets a hole's width (its
no-break spaces' count) clash with nothing a person typed (`merge.cell_merge`).

Each case runs the offline fuzz's step (`fuzz_sync._sync_step`): the plan, the reference applier
(`fuzz_world.apply_plan`) and the loss oracle, on a deck whose read-backs hold the cell as emit
writes it (three no-break spaces and the word, `test_icon_cells`)."""

import copy
from dataclasses import replace
from pathlib import Path

import pytest

from beamer2slides import ir, merge
from beamer2slides.devtools import fuzz_sync
from beamer2slides.devtools import fuzz_world as W
from beamer2slides.emit_metrics import SLIDE_W, FontMapper
from beamer2slides.emit_tables import table_requests
from beamer2slides.google_types import slides_json
from beamer2slides.json_types import Json, JsonObject
from beamer2slides.sync_model import ObjectId

from .json_reads import jarr, jint, jobj, jobjs, jstr
from .test_icon_cells import LEFT, W as PAGE_W, status_page, table_of

NB = "\xa0"
EMITTED = NB * 3   # the hole emit writes for the 14.5 pt check icon (test_icon_cells)
TABLE = "p1b0"


def cell(words: str, icon: bool) -> list[Json]:
    """A cell's runs: an icon's hole and its word, or the words alone."""
    if not icon:
        return [W.run(words)]
    return [{**W.run(" "), "hole": 14.5, "hole_x0": 203.42}, W.run(words)]


def table(status: str, owner: str) -> JsonObject:
    el = W.table_ir(TABLE, (25, 60, 180, 96), [["Workstream", "Status"], ["SDK", "x"], ["Flink", "y"]])
    rows = jarr(el, "cells")
    jarr(rows, 1)[1] = cell(status, True)
    jarr(rows, 2)[1] = cell("risk", True)
    jarr(rows, 1)[0] = cell(owner, False)
    return el


def doc(status: str, owner: str) -> JsonObject:
    slides: list[Json] = [
        {"page": 0, "label": "intro", "title": "Status talk", "notes": "", "bg": "#ffffff",
         "elements": [W.text_ir("p0t0", "Status talk", (20, 20, 90, 34), "title")]},
        {"page": 1, "label": "status", "title": "Workstreams", "notes": "", "bg": "#ffffff",
         "elements": [W.text_ir("p1t0", "Workstreams", (20, 20, 90, 34), "title"), table(status, owner)]}]
    return {"slides": slides}


def held(status: str, owner: str) -> str:
    """`table(status, owner)` as Slides holds it: each hole the no-break spaces emit wrote."""
    return f"Workstream\tStatus\n{owner}\t{EMITTED}{status}\nFlink\t{EMITTED}risk"


def world(tmp: Path) -> tuple[JsonObject, W.LiveDeck, ObjectId]:
    """The base convert recorded for `doc("done", "SDK")`, the live deck, the table's objectId."""
    base = W.build_base(doc("done", "SDK"), tmp)
    el = next(e for e in jobjs(base, "slides", 1, "elements") if e["kind"] == "table")
    oid = ObjectId(jstr(el, "main"))
    rb = jobj(el, "readback", oid)
    rb["text"] = held("done", "SDK")
    return base, W.live_of(base), oid


def edit_cell(live: W.LiveDeck, oid: ObjectId, r: int, c: int, text: str) -> None:
    """The person makes a cell of the table say `text` (as Slides holds it)."""
    s = live.slides[1]
    rb = s.objects[oid]
    rows = [row.split("\t") for row in (rb.text or "").split("\n")]
    rows[r][c] = text
    s.objects[oid] = replace(rb, text="\n".join("\t".join(row) for row in rows))


def synced(tmp: Path, base: JsonObject, live: W.LiveDeck, source: JsonObject) -> fuzz_sync.Step:
    before = copy.deepcopy(live)
    step = fuzz_sync._sync_step(7, 0, source, base, live, tmp, [], [], True)
    assert live == before  # (the step reads the live deck it is handed and writes another)
    return step


def table_cells(step: fuzz_sync.Step) -> list[list[str]]:
    """The table's cells after the sync, each hole one no-break space."""
    texts = [rb.text or "" for rb in step.state.after.slides[1].objects.values() if rb.kind == "table"]
    assert len(texts) == 1
    return [row.split("\t") for row in merge.collapse_holes(texts[0]).split("\n")]


def conflicts(step: fuzz_sync.Step) -> list[JsonObject]:
    return jobjs(step.state.report, "conflicts")


def test_the_planner_predicts_an_icon_cell_as_emit_writes_it():
    """What the deck holds, holes collapsed, is what the planner predicts: emit's cell text of the
    r_statusicon table (test_icon_cells) against `predicted_cells` of its IR."""
    slide = status_page(LEFT)
    el = ir.element_json(table_of(slide))
    reqs = [slides_json(q) for q in table_requests(el, "s", "t", SLIDE_W / PAGE_W, FontMapper(), True, PAGE_W, None)]
    inserted = {(jint(q, "insertText", "cellLocation", "rowIndex"), jint(q, "insertText", "cellLocation", "columnIndex")):
                jstr(q, "insertText", "text") for q in reqs if "insertText" in q}
    rows = jarr(el, "cells")
    held = "\n".join("\t".join(inserted.get((r, c), "") for c in range(len(jarr(rows, r)))) for r in range(len(rows)))
    assert EMITTED + "done" in held
    assert merge.collapse_holes(held) == merge.collapse_holes(merge.predicted_cells(el))


def test_the_source_rewording_an_icon_cell_lands(tmp_path: Path):
    base, live, _ = world(tmp_path)
    step = synced(tmp_path, base, live, doc("shipped", "SDK"))
    assert not step.failures and not conflicts(step)
    assert table_cells(step)[1] == ["SDK", NB + "shipped"]


# the word retyped, the icon's spaces left as they are; words typed before the icon; the icon
# taken out (its picture deleted, its spaces with it)
EDITS = [(EMITTED + "finished", NB + "finished"), ("Q3 " + EMITTED + "done", "Q3 " + NB + "done"), ("done", "done")]


@pytest.mark.parametrize(("typed", "kept"), EDITS, ids=["word", "before the icon", "icon taken out"])
def test_the_persons_edit_of_an_icon_cell_is_kept_with_the_sources_other_cells(tmp_path: Path, typed: str, kept: str):
    """The source renamed another cell of the table: the deck's icon cell and the source's word
    both stand (before the icon and with it taken out, a text conflict: the deck's table kept and
    "SDK v3" never written)."""
    base, live, oid = world(tmp_path)
    edit_cell(live, oid, 1, 1, typed)
    step = synced(tmp_path, base, live, doc("done", "SDK v3"))
    assert not step.failures and not conflicts(step)
    assert table_cells(step)[1] == ["SDK v3", kept]


@pytest.mark.parametrize(("typed", "kept"), EDITS, ids=["word", "before the icon", "icon taken out"])
def test_the_persons_edit_of_an_icon_cell_the_source_left_alone_is_kept(tmp_path: Path, typed: str, kept: str):
    base, live, oid = world(tmp_path)
    edit_cell(live, oid, 1, 1, typed)
    step = synced(tmp_path, base, live, doc("done", "SDK"))
    assert not step.failures and not conflicts(step)
    assert table_cells(step)[1] == ["SDK", kept]


def test_an_icon_cell_the_deck_already_shows_converges(tmp_path: Path):
    """The person wrote what the source now says (was a text conflict: "□shipped" against the
    deck's no-break spaces and "shipped")."""
    base, live, oid = world(tmp_path)
    edit_cell(live, oid, 1, 1, EMITTED + "shipped")
    step = synced(tmp_path, base, live, doc("shipped", "SDK"))
    assert not step.failures and not conflicts(step)
    assert [c["field"] for c in jobjs(step.state.report, "converged")] == ["text"]
    assert table_cells(step)[1] == ["SDK", NB + "shipped"]


def test_both_rewording_the_icon_cell_is_a_reported_conflict(tmp_path: Path):
    base, live, oid = world(tmp_path)
    edit_cell(live, oid, 1, 1, EMITTED + "finished")
    step = synced(tmp_path, base, live, doc("shipped", "SDK v3"))
    assert not step.failures
    assert [(c["field"], c["resolution"]) for c in conflicts(step)] == [("text", "deck kept")]
    assert table_cells(step)[1] == ["SDK", NB + "finished"]


def test_a_holes_width_clashes_with_no_word_the_person_typed():
    """Sync merges the deck's cells with the new table as emit wrote it: a hole the source widened
    (another icon: four no-break spaces for three) beside a cell the person edited at its edge
    clashed word by word. The side whose words moved is taken; both moved, a real conflict."""
    b, wider = EMITTED + "done", NB * 4 + "done"
    # the person typed in front of the icon, the source drew a wider one
    assert merge.table_merge(b, wider, "ok " + b, [1, 1], [1, 1]) == ([["ok " + b]], False)
    # ... the person took a space out of the hole, the source reworded the cell
    assert merge.table_merge(b, NB * 4 + "shipped", NB * 2 + "done", [1, 1], [1, 1]) == ([[NB * 4 + "shipped"]], True)
    assert merge.table_merge(b, NB * 4 + "shipped", "ok " + EMITTED + "finished", [1, 1], [1, 1]) is None
    # both moved words apart: the plan's collapsed merge, the hole as wide as the new table has it
    assert merge.cell_merge("a " + b, "a " + NB * 4 + "done today", "b " + NB * 2 + "done") == "b " + NB * 4 + "done today"
