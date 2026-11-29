"""The real Docs commands (`doc_sync.push`, `sync`, `adopt`: what `docs push|sync|adopt` runs)
against the offline Google (`devtools/doc_offline.py`): Docs and Drive clients over
`doc_world.World`s, so the base in Drive, the file's rewrite, the re-plan on a moved revision,
the comments and the picture staging run as they do against Google."""

from __future__ import annotations

import shutil
from collections import Counter
from pathlib import Path

import pytest

from beamer2slides import doc_ir, doc_sync
from beamer2slides.devtools import doc_offline, fuzz_docs, fuzz_docs_commands
from beamer2slides.devtools.doc_offline import Call, Google
from beamer2slides.devtools.doc_world import World
from beamer2slides.gapi import HttpError, status_of

SOURCE = """<!DOCTYPE html>
<html><head><title>Field notes</title></head><body>
<h1>Field notes</h1>
<p>The first paragraph says one thing.</p>
<p>The second paragraph says another.</p>
<ul><li>alpha</li><li>beta</li></ul>
<ol><li>one</li><li>two</li></ol>
<table><tr><td><p>year</p></td><td><p>count</p></td></tr><tr><td><p>2025</p></td><td><p>9</p></td></tr></table>
<p>A closing line.</p>
</body></html>
"""


def _file(tmp_path: Path, html: str) -> Path:
    path = tmp_path / "notes.html"
    path.write_text(html, encoding="utf-8")
    return path


def _span(world: World, key: str) -> tuple[int, int]:
    """Where the block named `key` stands in the document now."""
    doc = world.read()
    part = doc_ir.from_document(doc, None)
    doc_ir.apply_keys(part, doc_ir.named_ranges_of(doc, part.get("tab")))
    for block in part["blocks"]:
        if block.get("key") == key and (span := block.get("span")):
            return span[0], span[1]
    raise AssertionError(f"no block {key} in the document")


def type_at_end(world: World, key: str, words: str) -> None:
    """A reader typing `words` at the end of a paragraph, as the browser sends it."""
    _, end = _span(world, key)
    world.apply([{"insertText": {"text": words, "location": {"index": end - 1}}}])


def _text(google: Google, ident: str) -> str:
    return google.export(ident, "text/plain").decode("utf-8")


def _pushed(tmp_path: Path, google: Google) -> tuple[Path, str]:
    path = _file(tmp_path, SOURCE)
    made = doc_sync.push(path, None, False)
    return path, made["document"]


def test_a_push_imports_the_file_anchors_every_block_and_names_the_document(tmp_path: Path) -> None:
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
    html = path.read_text(encoding="utf-8")
    assert f'<meta name="b2s-document" content="{ident}">' in html
    file = doc_ir.from_html(html)
    keys = [b.get("key") for b in file["blocks"]]
    assert all(keys) and "heading:field-notes" in keys
    # The import's own lists could not say they were numbered: the file still can.
    assert [b.get("ordered") for b in file["blocks"] if b["kind"] == "item"] == [False, False, True, True]
    world = google.world(ident)
    assert len(world.tabs[0].named) == len(file["blocks"])
    assert world.title == "Field notes"           # the Drive name, not the <title>
    # The base went to Drive, and the document names it.
    base = google.files[ident].app_properties[doc_sync.BASE_PROPERTY]
    assert google.files[base].app_properties == {"b2sBaseOf": ident}
    assert [c.method for c in google.calls][:2] == ["files.create", "documents.get"]


def test_a_title_the_import_cannot_carry_is_written_back_by_the_push(tmp_path: Path) -> None:
    """`class`/`data-style="title"` reach no named style in Drive's importer, so the block comes
    back a paragraph; the push used to pair blocks by kind and so gave it a key of its own, and
    the file came back from its own push with its Title a paragraph."""
    google = Google()
    path = _file(tmp_path, SOURCE.replace("<h1>Field notes</h1>",
                                          '<p data-style="title">Field notes</p>'))
    with doc_offline.offline(google):
        made = doc_sync.push(path, None, False)
        again = doc_sync.sync(path, None, False, None, True)
    kinds = {b.get("key"): b["kind"] for b in doc_ir.from_html(path.read_text(encoding="utf-8"))["blocks"]}
    assert kinds.get("title:field-notes") == "title"
    read = doc_ir.from_document(google.world(made["document"]).read(), None)
    assert read["blocks"][0]["kind"] == "title"     # the document says TITLE again
    assert again["requests"] == 0


def test_code_survives_its_own_push(tmp_path: Path) -> None:
    """The importer gives `<code>` no face (measured: it arrives in Arial), so a file's code
    came back from its push as body text and the settle wrote that into the file. Sent as the
    font it means, it arrives - a listing with its indentation too."""
    google = Google()
    path = _file(tmp_path, SOURCE.replace(
        "<p>A closing line.</p>",
        "<p>Run <code>make</code> first.</p><pre>def f(x):\n    return x\n</pre>"))
    with doc_offline.offline(google):
        doc_sync.push(path, None, False)
        again = doc_sync.sync(path, None, False, None, True)
    blocks = doc_ir.from_html(path.read_text(encoding="utf-8"))["blocks"]
    faces = {run["text"]: run.get("font") for block in blocks for run in block.get("runs", [])}
    assert faces["make"] == doc_ir.CODE_FAMILY and faces["Run "] is None
    assert faces["def f(x):"] == faces["\u00a0\u00a0\u00a0\u00a0return x"] == doc_ir.CODE_FAMILY
    assert again["requests"] == 0


def test_a_sync_that_writes_nothing_is_the_three_reads_it_opens_with(tmp_path: Path) -> None:
    """The base, the document and the comments, which run side by side - and no second
    read of a document nothing was sent to, and no upload of a base Drive already has. It
    was five round trips, the last two one after the other. A reader's edit still reaches
    the file and the base: that sync stores the base, and reads the document once."""
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
        google.calls.clear()
        assert doc_sync.sync(path, None, False, None, True)["requests"] == 0
        assert sorted(c.method for c in google.calls) == ["comments.list", "documents.get",
                                                          "files.get_media"]
        type_at_end(google.world(ident), "paragraph:a-closing-line", " Typed since.")
        google.calls.clear()
        doc_sync.sync(path, None, False, None, True)
        assert sorted(c.method for c in google.calls) == ["comments.list", "documents.get",
                                                          "files.get_media", "files.update"]
        assert "A closing line. Typed since." in path.read_text(encoding="utf-8")
        google.calls.clear()
        assert doc_sync.sync(path, None, False, None, True)["requests"] == 0
        assert len(google.calls) == 3


def test_a_sync_merges_a_reader_edit_and_a_source_edit_and_then_settles(tmp_path: Path) -> None:
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
        type_at_end(google.world(ident), "paragraph:the-first-paragraph-says-one-thing", " Indeed")
        path.write_text(path.read_text(encoding="utf-8").replace("says another", "says much more"),
                        encoding="utf-8")
        google.calls.clear()
        info = doc_sync.sync(path, None, False, None, True)
        assert info["requests"] > 0 and info.get("base") == "drive" and not info["conflicts"]
        text = _text(google, ident)
        assert "one thing. Indeed" in text and "says much more" in text
        html = path.read_text(encoding="utf-8")
        assert "one thing. Indeed" in html and "says much more" in html
        assert (path.parent / ".b2s" / "notes.sync-report.md").exists()
        google.calls.clear()
        second = doc_sync.sync(path, None, False, None, True)
    assert second["requests"] == 0
    assert google.count("docs", "documents.batchUpdate") == 0


def test_adopt_writes_a_file_for_a_document_nobody_pushed_and_its_sync_writes_nothing(tmp_path: Path) -> None:
    google = Google()
    ident = google.add_document(fuzz_docs.corpus("prose"), "Shared notes")
    with doc_offline.offline(google):
        adopted = doc_sync.adopt(ident, None, False, tmp_path)
        path = Path(adopted["file"])
        assert path.name == "shared-notes.html" and adopted["anchored"] == adopted["blocks"]
        again = doc_sync.adopt(ident, path, False, None)
        info = doc_sync.sync(path, None, False, None, True)
    assert again["anchored"] == adopted["anchored"]
    assert len(google.world(ident).tabs[0].named) == adopted["blocks"]   # no second set
    assert info["requests"] == 0


def test_adopt_gives_an_equation_its_latex_from_the_markdown_export(tmp_path: Path) -> None:
    google = Google()
    ident = google.add_document(fuzz_docs.corpus("equations"), "Maths")
    with doc_offline.offline(google):
        adopted = doc_sync.adopt(ident, None, False, tmp_path)
    html = Path(adopted["file"]).read_text(encoding="utf-8")
    assert "E=m{c}^{2}" in html and "{\\int}_0^1 x" in html
    assert google.count("drive", "files.export") == 1


def test_a_write_refused_for_a_moved_revision_is_planned_again(tmp_path: Path) -> None:
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
        path.write_text(path.read_text(encoding="utf-8").replace("A closing line.", "A closing word."),
                        encoding="utf-8")
        typed: list[Call] = []

        def someone_types(call: Call) -> None:
            if call.method == "documents.batchUpdate" and not typed:
                typed.append(call)
                type_at_end(google.world(ident), "paragraph:the-second-paragraph-says-another", " Twice")
        google.before = someone_types
        info = doc_sync.sync(path, None, False, None, True)
        google.before = None
        assert info.get("replanned") == 1
        text = _text(google, ident)
        assert "says another. Twice" in text and "A closing word." in text
        assert doc_sync.sync(path, None, False, None, True)["requests"] == 0


def test_the_base_is_found_in_drive_when_the_cache_beside_the_file_is_gone(tmp_path: Path) -> None:
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
        shutil.rmtree(path.parent / ".b2s")
        type_at_end(google.world(ident), "paragraph:a-closing-line", " Still")
        info = doc_sync.sync(path, None, False, None, True)
        assert info.get("base") == "drive" and info["requests"] == 0   # the reader's alone: the file takes it
        assert "A closing line. Still" in path.read_text(encoding="utf-8")
        # Both gone: the base in Drive deleted too, and the dialog it leads to.
        shutil.rmtree(path.parent / ".b2s")
        del google.files[google.files[ident].app_properties[doc_sync.BASE_PROPERTY]]
        with pytest.raises(SystemExit, match="no base for this document"):
            doc_sync.sync(path, None, False, None, True)


def test_open_comments_are_in_the_report(tmp_path: Path) -> None:
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
        google.comment(ident, "Is this right?", "says one thing")
        info = doc_sync.sync(path, None, False, None, True)
    assert len(info["comments"]) == 1 and "Is this right?" in info["comments"][0]


def test_a_picture_the_source_adds_is_staged_inserted_and_its_staging_document_deleted(tmp_path: Path) -> None:
    google = Google()
    with doc_offline.offline(google):
        path, ident = _pushed(tmp_path, google)
        (tmp_path / "plot.png").write_bytes(doc_offline.tiny_png("plot"))
        path.write_text(path.read_text(encoding="utf-8").replace(
            "</body>", '<p><img src="plot.png" alt="a plot" width="40" height="40"></p>\n</body>'),
            encoding="utf-8")
        info = doc_sync.sync(path, None, False, None, True)
        assert info["requests"] > 0
        assert [e for e in google.files.values() if e.name == doc_sync.Stager.NAME] == []
        assert google.count("drive", "files.delete") == 1
        assert '<img src="plot.png"' in path.read_text(encoding="utf-8")
        assert doc_sync.sync(path, None, False, None, True)["requests"] == 0


def test_the_fakes_refuse_as_google_does() -> None:
    google = Google()
    ident = google.add_document(fuzz_docs.corpus("prose"), "x")
    docs = doc_offline.OfflineDocs(google)
    stale = docs.documents().batchUpdate(documentId=ident, body={
        "requests": [{"insertText": {"text": "a", "location": {"index": 1}}}],
        "writeControl": {"requiredRevisionId": "r0"}})
    with pytest.raises(HttpError) as moved:
        stale.execute()
    assert doc_sync.moved_on(moved.value)
    bad = docs.documents().batchUpdate(documentId=ident, body={
        "requests": [{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 10_000}}}]})
    with pytest.raises(HttpError) as refused:
        bad.execute()
    assert status_of(refused.value) == 400 and not doc_sync.moved_on(refused.value)
    with pytest.raises(HttpError):
        docs.documents().batchUpdate(documentId=ident, body={"requests": []}).execute()
    drive = doc_offline.OfflineDrive(google)
    with pytest.raises(HttpError) as missing:
        drive.files().get(fileId="nothing", fields="id").execute()
    assert status_of(missing.value) == 404
    with pytest.raises(doc_offline.Unmodelled, match="revisions.list"):
        drive.revisions().list(fileId=ident)
    assert [c.method for c in google.calls] == ["documents.batchUpdate"] * 3 + ["files.get"]


def test_an_item_left_deeper_than_the_list_around_it_keeps_its_level_in_the_file(tmp_path: Path) -> None:
    """A paragraph the source puts between `beta` and its nested `gamma` leaves `gamma` at
    level 1 with no level-0 item in front of it. The file wrote it as a plain `<ul><li>`, which
    reads back at level 0, and since no request can write a nesting level every sync planned
    the change again: the real commands never settled (`fuzz_docs --through commands`, shape
    `prose`, source `append(230896507)`)."""
    script = _script("prose", ((), (("append", 230896507),)))
    assert fuzz_docs_commands.run_script(script, Counter()) == []
    lone: doc_ir.Ir = {"blocks": [{"kind": "paragraph", "runs": [{"text": "between"}]},
                                  {"kind": "item", "level": 1, "ordered": False, "runs": [{"text": "gamma"}]}]}
    assert [b.get("level") for b in doc_ir.from_html(doc_ir.to_html(lone))["blocks"]] == [None, 1]


def test_the_offline_tool_keeps_its_google_between_runs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from beamer2slides.devtools import docs_offline
    path = _file(tmp_path, SOURCE)
    assert docs_offline.main(["push", str(path)]) == 0
    assert "API round trip(s)" in capsys.readouterr().out
    assert docs_offline.main(["edit", str(path), "--type", " Typed.", "--block", "paragraph:a-closing-line"]) == 0
    assert docs_offline.main(["sync", str(path)]) == 0
    said = capsys.readouterr().out
    assert "docs sync: 0 block(s) from the source, 1 kept from the document" in said
    assert "A closing line. Typed." in path.read_text(encoding="utf-8")
    assert docs_offline.main(["show", str(path)]) == 0
    assert "paragraph:a-closing-line" in capsys.readouterr().out
    assert (tmp_path / docs_offline.STATE).exists()


def _script(shape: str, *steps: tuple[tuple[fuzz_docs.Op, ...], tuple[fuzz_docs.Op, ...]]) -> fuzz_docs.Script:
    return fuzz_docs.Script(shape=shape, steps=tuple(fuzz_docs.Step(reader=r, source=s) for r, s in steps))


def test_the_commands_driver_plays_a_round_through_the_real_sync() -> None:
    seen: Counter[str] = Counter()
    assert fuzz_docs_commands.run_script(fuzz_docs.draw(3, 2, "tabs"), seen) == []
    assert seen["settled"] == 2 and seen["batch"] > 0


def test_a_paragraph_opening_on_a_space_survives_the_file() -> None:
    # The reader deletes `Before`, leaving " both." with `both` bolded: `<p> <b>both</b>.</p>`.
    script = _script("two_tables", ((("delete_word", 781631667), ("bold_word", 1037659505)), ()))
    assert fuzz_docs_commands.run_script(script, Counter()) == []


def test_a_heading_the_reader_made_survives_a_table_moved_past_it() -> None:
    script = _script("opens_on_table", ((("heading", 287189178),), (("move", 653705817), ("collide", 659293242))))
    assert fuzz_docs.run_script(script, Counter()) == []
