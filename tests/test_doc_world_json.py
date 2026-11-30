"""The offline Google kept between processes as JSON, never a pickle (`doc_offline.save` /
`load`, `doc_world.world_json` / `parse_world`).

A saved state is only worth keeping if what comes back *is* what was saved: the same files, the
same documents, the same units - and a world that goes on behaving the same, so a sync after a
reload writes what it would have written without one. So the round trip is held three ways: on
Googles the real `push` / `sync` / `adopt` journeys leave behind, on the fuzz corpus' worlds
after reader edits and syncs (a world reloaded at every step against one never reloaded, in lock
step), and on what no journey makes but a world can hold (half an astral character).
"""

from __future__ import annotations

import copy
import json
import random
import shutil
from collections import Counter
from pathlib import Path

import pytest

from beamer2slides import doc_sync
from beamer2slides.devtools import doc_offline, doc_world, docs_offline, fuzz_docs
from beamer2slides.devtools.doc_offline import Google
from beamer2slides.devtools.doc_world import Char, Picture, World
from beamer2slides.doc_ir import Ir
from beamer2slides.json_types import JsonShapeError

from .test_doc_offline import SOURCE, _file, type_at_end


def reloaded_world(world: World) -> World:
    """`world` through the text of its JSON, as `save` and `load` take it."""
    return doc_world.parse_world(json.loads(json.dumps(doc_world.world_json(world))), "world")


def assert_same_world(was: World, now: World) -> None:
    assert now.title == was.title and now.revision == was.revision
    assert now._ids == was._ids
    assert now.theme == was.theme
    assert [t.id for t in now.tabs] == [t.id for t in was.tabs]
    for old, new in zip(was.tabs, now.tabs):
        assert (new.title, new.parent) == (old.title, old.parent)
        assert new.named == old.named
        assert list(new.lists.items()) == list(old.lists.items())
        assert len(new.units) == len(old.units), f"tab {old.id}"
        for n, (a, b) in enumerate(zip(old.units, new.units)):
            assert a == b, f"tab {old.id}, unit {n}: {a!r} came back as {b!r}"
    assert now.read() == was.read()
    assert now.latex() == was.latex()


def listing(google: Google) -> list[object]:
    """Every file Drive lists, in either space, with every field it answers."""
    files = doc_offline.OfflineDrive(google).files()
    return [files.list(q="", spaces=space, fields="files(*)", pageSize=10_000).execute()
            for space in ("drive", "appDataFolder")]


def assert_same_google(was: Google, now: Google) -> None:
    assert now._ids == was._ids
    assert now.contents == was.contents
    assert list(now.files) == list(was.files)
    for ident, old in was.files.items():
        new = now.files[ident]
        assert (new.id, new.name, new.mime, new.parents, new.app_properties, new.trashed, new.spaces,
                new.content, new.comments) == \
               (old.id, old.name, old.mime, old.parents, old.app_properties, old.trashed, old.spaces,
                old.content, old.comments)
        assert (new.world is None) == (old.world is None)
        if old.world is not None and new.world is not None:
            assert_same_world(old.world, new.world)
    assert listing(now) == listing(was)
    for ident in was.documents():
        assert doc_offline.OfflineDocs(now).documents().get(documentId=ident, includeTabsContent=True).execute() == \
               doc_offline.OfflineDocs(was).documents().get(documentId=ident, includeTabsContent=True).execute()
        assert now.export(ident, "text/html") == was.export(ident, "text/html")


def saved_and_loaded(google: Google, tmp_path: Path) -> Google:
    path = tmp_path / "state" / "google.json"
    doc_offline.save(google, path)
    return doc_offline.load(path)


def test_a_google_after_push_sync_and_adopt_comes_back_equal(tmp_path: Path) -> None:
    google = Google()
    here = tmp_path / "here"
    here.mkdir()
    with doc_offline.offline(google):
        path = _file(here, SOURCE)
        ident = doc_sync.push(path, None, False)["document"]
        type_at_end(google.world(ident), "paragraph:the-first-paragraph-says-one-thing", " Indeed")
        (here / "plot.png").write_bytes(doc_offline.tiny_png("plot"))
        path.write_text(path.read_text(encoding="utf-8").replace("says another", "says much more").replace(
            "</body>", '<p><img src="plot.png" alt="a plot" width="40" height="40"></p>\n</body>'),
            encoding="utf-8")
        assert doc_sync.sync(path, None, False, None, True)["requests"] > 0
        google.comment(ident, "Is this right?", "says one thing")
        themed = google.add_document(fuzz_docs.corpus("themed"), "Themed")
        maths = google.add_document(fuzz_docs.corpus("equations"), "Maths")
        tabs = google.add_document(fuzz_docs.corpus("tabs"), "Tabs")
        for adopted in (themed, maths, tabs):
            doc_sync.adopt(adopted, None, False, tmp_path / adopted)
    assert google.contents and any(e.content for e in google.files.values())
    assert any(e.comments for e in google.files.values())
    again = saved_and_loaded(google, tmp_path)
    assert again.calls == [] and again.before is None
    assert_same_google(google, again)
    # And it goes on as it would have: a reader's edit and a source edit, synced into each
    # from a copy of the same folder, write the same and leave equal Googles behind.
    there = tmp_path / "there"
    shutil.copytree(here, there)
    reports: list[doc_sync.SyncReport] = []
    for each, folder in ((google, here), (again, there)):
        type_at_end(each.world(ident), "paragraph:a-closing-line", " Still")
        file = folder / path.name
        file.write_text(file.read_text(encoding="utf-8").replace("says much more", "says it all"),
                        encoding="utf-8")
        with doc_offline.offline(each):
            reports.append(doc_sync.sync(file, None, False, None, True))
    one, two = reports
    assert one["requests"] > 0 and (one["requests"], one["applied"]) == (two["requests"], two["applied"])
    assert (here / path.name).read_text(encoding="utf-8") == (there / path.name).read_text(encoding="utf-8")
    assert "A closing line. Still" in (there / path.name).read_text(encoding="utf-8")
    assert_same_google(google, again)


def test_the_offline_tool_keeps_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _file(tmp_path, SOURCE)
    assert docs_offline.main(["push", str(path)]) == 0
    state = tmp_path / docs_offline.STATE
    assert state.name == "google.json"
    said = json.loads(state.read_text(encoding="ascii"))
    assert said["format"] == doc_offline.STATE_FORMAT and said["version"] == doc_offline.STATE_VERSION
    capsys.readouterr()


@pytest.mark.parametrize("seed", [1, 7, 42, 2026])
def test_fuzz_worlds_reloaded_at_every_step_go_on_as_the_ones_never_reloaded(seed: int) -> None:
    """Two rounds of one script in lock step: one world reloaded from its JSON after every
    step, one never. Each step must leave them equal - which also says that what the JSON
    leaves out (the batch caches) is nothing a later request reads."""
    for shape in random.Random(seed).sample(fuzz_docs.SHAPES, 4) + ["themed", "tabs"]:
        script = fuzz_docs.draw(seed, 3, shape)
        kept, reloaded = fuzz_docs.corpus(shape), reloaded_world(fuzz_docs.corpus(shape))
        assert_same_world(kept, reloaded)
        sides: list[tuple[World, Ir, Ir]] = []
        for world in (kept, reloaded):
            ours = fuzz_docs.bootstrap(world)
            sides.append((world, ours, copy.deepcopy(ours)))
        for step in script.steps:
            after: list[tuple[World, Ir, Ir]] = []
            for world, ours, base in sides:
                for name, salt in step.reader:
                    fuzz_docs.apply_reader(world, name, random.Random(salt), Counter())
                for name, salt in step.source:
                    fuzz_docs.SOURCE[name](random.Random(salt), ours, [])
                try:
                    _, ours, base = fuzz_docs.sync_once(world, ours, base, Counter())
                except doc_world.Refused:
                    pass            # (the campaign's finding, not this test's: both sides alike)
                after.append((world, ours, base))
            (kept, k_ours, k_base), (moved, m_ours, m_base) = after
            assert_same_world(kept, moved)
            assert (k_ours, k_base) == (m_ours, m_base)
            sides = [(kept, k_ours, k_base), (reloaded_world(moved), m_ours, m_base)]
            assert_same_world(kept, sides[1][0])


def test_every_corpus_shape_comes_back_equal() -> None:
    for shape in fuzz_docs.SHAPES:
        world = fuzz_docs.corpus(shape)
        assert_same_world(world, reloaded_world(world))


def test_what_no_request_makes_comes_back_too() -> None:
    """Half an astral character (a delete cutting one, which `doc_world` refuses but a world
    can hold), a whole astral character in one unit, a picture with no size and one with a
    fractional size, and a style worn by a mark alone."""
    world = World("odd")
    bold: doc_world.Style = {"bold": True, "fontsize": 10.5, "script": "super"}
    world.tabs[0].units = [Char(unit="\ud83d", style={}), Char(unit="\ude00", style=bold),
                           Char(unit="\U0001d465", style=bold), *doc_world.text_units("x😀y", {}),
                           Picture(id="p1", uri="u", alt="", size_pt=None),
                           Picture(id="p2", uri="u", alt="a", size_pt=(12.25, 7)),
                           doc_world.ParaMark(style={"italic": True}, para=doc_world.plain())]
    back = reloaded_world(world)
    assert back.tabs[0].units == world.tabs[0].units
    assert_same_world(world, back)


def test_a_state_of_another_format_is_refused_and_never_read(tmp_path: Path) -> None:
    path = tmp_path / "google.json"
    assert doc_offline.load(path).files == {}            # nothing saved yet: an empty Google
    path.write_bytes(b"\x80\x04\x95\x1a\x00\x00\x00\x00\x00\x00\x00\x8c\x08builtins\x94.")  # a pickle's opening
    with pytest.raises(ValueError, match="fresh offline state"):
        doc_offline.load(path)
    said = doc_offline.google_json(Google())
    for wrong in ({**said, "version": doc_offline.STATE_VERSION + 1}, {**said, "format": "else"},
                  {k: v for k, v in said.items() if k != "files"}, [said]):
        path.write_text(json.dumps(wrong), encoding="ascii")
        with pytest.raises(ValueError, match="fresh offline state"):
            doc_offline.load(path)
    with pytest.raises(SystemExit, match="fresh offline state"):
        docs_offline.main(["--state", str(path), "show", str(tmp_path / "doc.html")])


def test_a_unit_of_another_shape_is_named_where_it_is() -> None:
    said = doc_world.world_json(fuzz_docs.corpus("prose"))
    tabs = said["tabs"]
    assert isinstance(tabs, list) and isinstance(tabs[0], dict)
    units = tabs[0]["units"]
    assert isinstance(units, list)
    units.append({"unit": "hologram"})
    with pytest.raises(JsonShapeError, match=r"w\.tabs\[0\]\.units\[\d+\]\.unit: no unit is a 'hologram'"):
        doc_world.parse_world(said, "w")
