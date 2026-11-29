"""A title page with a block on it: Madrid's \\titlepage over a "Contact" block (the robustness
sweep's sub_block.pdf; ctanthemes' phnompenh and pureminimalistic title pages too). The subtitle
placeholder went to the block's body - the biggest plain text under the title, 58 characters
against the date's 17 - and emit grouped it into the block (`block_groups` left out the title
only), then brought it to the front: Slides groups no placeholder and restacks no group's child,
and one refused request throws out the slide's batch. A text on a block is no subtitle, and no
placeholder joins a block's group. The offline replay (`test_emit_requests.Emitted`) now says
both, where it crashed in `stacking`. The geometry is sub_block.pdf's, as classify read it."""

from collections.abc import Sequence

import pytest

from beamer2slides import emit
from beamer2slides.emit_model import JsonMap, ObjectMap
from beamer2slides.json_types import Json, JsonObject

from .json_reads import jobjs, jstr
from .test_emit_requests import Emitted, stacking_problems


def shape(eid: str, bbox: list[float], fill: str, rounded: bool, flip: bool, **fields: Json) -> JsonObject:
    el: JsonObject = {"id": eid, "kind": "shape", "role": "panel", "bbox": list[Json](bbox), "fill": fill,
                      "shape": "ROUND_2_SAME_RECTANGLE" if rounded else "RECTANGLE", "flip": flip,
                      "radius": 4.0 if rounded else 0.0, "drawing": f"d-{eid}", "spans": []}
    el.update(fields)
    return el


def text(eid: str, role: str, bbox: list[float], words: str, align: str, size: float, color: str,
         panel: int | None) -> JsonObject:
    x0, _, x1, y1 = bbox
    run: JsonObject = {"text": words, "font": "CMSS10" if size < 11 else "CMSS12", "family": "sans", "size": size,
                       "bold": False, "italic": False, "smallcaps": False, "color": color, "link": None,
                       "script": None, "underline": False, "strike": False, "highlight": None}
    paragraph: JsonObject = {"align": align, "level": 0, "bullet": None, "size": size, "text_x0": x0, "tab_x0": None,
                             "lines": [{"baseline": round(y1 - 0.24 * size, 2), "x0": x0, "x1": x1}],
                             "wrap_limit": None, "runs": [run]}
    return {"id": eid, "kind": "text", "role": role, "bbox": list[Json](bbox), "panel": panel,
            "paragraphs": [paragraph], "code": False, "spans": [f"{eid}-s"], "strokes": []}


def title_page() -> JsonObject:
    """sub_block.pdf's title page as render leaves it (the shadows' black boxes gone): the title in
    its rounded box (block 0), the author and the date, the "Contact" block (block 1: bar and
    body) and its words."""
    shadow: JsonObject = {"size": 4.0, "pieces": list[Json]([[355.0, 202.0, 360.0, 234.0], [10.0, 229.0, 360.0, 234.0]])}
    elements: list[Json] = [
        shape("p0s1", [6.91, 53.67, 355.93, 87.86], "#3333b3", True, True, block=0,
              title_bar=[6.91, 50.18, 355.93, 56.66], strips=[],
              shadow={"size": 4.0, "pieces": [[355.0, 55.0, 360.0, 92.0], [10.0, 87.0, 360.0, 92.0]]}),
        shape("p0s3", [6.91, 197.84, 355.93, 212.62], "#262686", True, False, block=1),
        shape("p0s4", [6.91, 215.11, 355.93, 229.55], "#e9e9f3", True, True, block=1,
              title_bar=[6.91, 197.84, 355.93, 212.62], strips=[[6.0, 211.0, 356.0, 216.0]], shadow=shadow),
        shape("p0s5", [6.91, 50.18, 355.93, 56.66], "#3333b3", True, False, block=0),
        text("p0t0", "title", [113.25, 62.39, 249.47, 76.73], "Sparse Routing Policies", "center", 14.35, "#ffffff", 2),
        text("p0t1", "body", [154.41, 107.78, 208.36, 118.69], "Ana Ribeiro", "center", 10.91, "#000000", None),
        text("p0t2", "body", [136.78, 149.23, 226.02, 160.14], "November 29, 2026", "center", 10.91, "#000000", None),
        text("p0t3", "body", [10.91, 199.79, 49.46, 211.75], "Contact", "left", 11.96, "#ffffff", 3),
        text("p0t4", "body", [10.91, 216.16, 296.12, 227.07],
             "Ana Ribeiro and Tomasz Nowak, Institute of Networks, Lisbon", "left", 10.91, "#000000", 5),
    ]
    return {"source": {"pdf": "sub_block.pdf"},
            "slides": [{"page": 0, "size": [362.83, 272.13], "title_page": True, "elements": elements}]}


def ids_of(slide: JsonObject, index: int | None) -> str | None:
    return None if index is None else jstr(jobjs(slide, "elements")[index], "id")


def test_a_title_pages_subtitle_is_none_of_a_blocks_words():
    planned = emit.plan_offline(title_page())
    (slide,) = planned["plan"].slides()
    title = emit.title_element(slide)
    assert title is not None and ids_of(slide, title) == "p0t0"
    assert ids_of(slide, emit.subtitle_element(slide, title)) == "p0t2"  # (the longest plain text under it)


def test_no_placeholder_joins_a_blocks_group_and_none_is_restacked_in_one():
    d = Emitted("sub_block", title_page())
    assert not d.problems["groups"] and not d.problems["ids"], dict(d.problems)
    (slide,) = d.plan.slides()
    placeholders = d.title_oids(slide)
    assert placeholders == {"b2s_s000_t4", "b2s_s000_t6"}
    assert not placeholders & set(d.parent)
    # the "Contact" block is one group, its bar, body and both texts
    assert sorted(d.groups.get("b2s_s000_blk1", [])) == ["b2s_s000_s1", "b2s_s000_s2", "b2s_s000_t7", "b2s_s000_t8"]
    assert not stacking_problems("sub_block", d.result)


def test_the_replay_says_so_where_a_placeholder_is_grouped_and_restacked(monkeypatch: pytest.MonkeyPatch):
    """emit as it was: the block's body the subtitle, and only the title kept out of the groups."""
    def old_subtitle(slide: ObjectMap, title_idx: int) -> int | None:
        els = slide["elements"]
        assert isinstance(els, list)
        return next(i for i, e in enumerate(els) if isinstance(e, dict) and e.get("id") == "p0t4")

    real_groups = emit.block_groups

    def title_only(elements: Sequence[JsonMap], object_ids: Sequence[str], placeholders: set[str],
                   apart: set[str]) -> list[list[str]]:
        return real_groups(elements, object_ids, {o for o in placeholders if o.endswith("_t4")}, apart)

    monkeypatch.setattr(emit, "subtitle_element", old_subtitle)
    monkeypatch.setattr(emit, "block_groups", title_only)
    d = Emitted("sub_block", title_page())
    assert d.problems["groups"] == [
        "sub_block b2s_s000: group b2s_s000_blk1 holds the layout placeholder b2s_s000_t8",
        "sub_block b2s_s000: updatePageElementsZOrder restacks b2s_s000_t8, a child of b2s_s000_blk1"]
    stacking_problems("sub_block", d.result)  # (no crash)


def boxed_fields() -> JsonObject:
    """ctanthemes' phnompenh title page: the title, the authors and the institute each on a
    rounded box of their own (a body and its bar: blocks 0, 1, 2), as classify read it."""
    def box(block: int, y0: float, y1: float, fill: str) -> list[Json]:
        return [shape(f"p0s{2 * block}", [6.91, y0 + 3.5, 446.64, y1], fill, True, True, block=block,
                      title_bar=[6.91, y0, 446.64, y0 + 6.49], strips=[]),
                shape(f"p0s{2 * block + 1}", [6.91, y0, 446.64, y0 + 6.49], fill, True, False, block=block)]
    elements: list[Json] = [
        *box(0, 49.31, 101.56, "#000000"), *box(1, 115.46, 148.69, "#0000ff"), *box(2, 151.69, 187.24, "#ff0000"),
        text("p0t0", "title", [102.0, 58.0, 351.0, 90.0], "Learning Sparse Routing Policies", "center", 14.35,
             "#ffffff", 0),
        text("p0t1", "body", [144.0, 128.0, 309.0, 140.0], "Ana Ribeiro, Tomasz Nowak", "center", 10.91, "#ffffff", 2),
        text("p0t2", "body", [134.0, 164.0, 320.0, 176.0], "Institute for Applied Computation", "center", 10.91,
             "#ffffff", 4),
    ]
    return {"source": {"pdf": "phnompenh.pdf"},
            "slides": [{"page": 0, "size": [453.54, 255.12], "title_page": True, "elements": elements}]}


def test_a_field_on_a_box_of_its_own_is_still_the_subtitle_and_stays_out_of_its_group():
    d = Emitted("phnompenh", boxed_fields())
    (slide,) = d.plan.slides()
    title = emit.title_element(slide)
    assert title is not None and ids_of(slide, emit.subtitle_element(slide, title)) == "p0t2"
    assert not d.problems["groups"] and not d.problems["ids"], dict(d.problems)
    assert d.title_oids(slide) and not d.title_oids(slide) & set(d.parent)
    assert len([g for g in d.groups if "_blk" in g]) == 3  # (each box's body and bar still one group)
