"""The deck journeys as tools: look at a PDF, build the deck, merge into it, label the source.

These are the same four journeys the command line offers (`classify`, `convert`, `sync`,
`label`), with the differences the agent layer exists for. Three are worth naming here, because
they are the places where a faithful copy of `__main__.py` would have been the wrong thing:

* **A refusal is a code, not an exit.** `guard.RebuildRefused` is the library's most important
  sentence - a rebuild must never destroy what someone did in Slides - and at a terminal it is
  a paragraph of prose ending in three suggested commands. Here it comes back as
  `deck_edited` with the named edits in `data` and the three ways forward in `next_steps`, so
  an agent branches instead of parsing. (A backup that could not be made is the same exception
  with a different reason, and gets its own code, `no_way_back`.)
* **What the CLI does around a library call is part of the journey.** `sync.sync` does not
  record the deck's revision or keep a .pptx before its first write; `__main__.record_sync_point`
  does, and a caller who skips it silently gives up the only way back there is. `deck_sync`
  does it in the same order the CLI does.
* **Cost is a parameter.** `classify` always renders debug images and never runs the local
  invariants; an agent wants the opposite defaults, so `debug_images` is off and `checks` is
  on. Everything else about the sequence - the stale `slides.pdf`, the label survey, the order
  of preflight and work - is copied exactly, because those are decisions, not habits.

Every path in and out is a workspace ref (`Job.path`), and no tool here fetches credentials:
the wrapper has already installed them for the length of the call.
"""

import json
import time
from pathlib import Path
from collections.abc import Mapping
from typing import TYPE_CHECKING, Annotated, NoReturn

from ..json_types import Json, JsonObject
from .content import File
from .context import Job, tool
from .types import READS, READS_GOOGLE, WRITES, WRITES_GOOGLE, Refused

if TYPE_CHECKING:
    from ..checks import Finding
    from ..emit import Preflight
    from ..guard import RebuildRefused
    from ..raw_types import RawDoc

__all__ = ["deck_inspect", "deck_convert", "deck_prepare", "deck_upload", "deck_sync", "tex_label"]


# ---------------------------------------------------------------- shared pieces


def _cli():
    """`__main__` as a module: `BACKUP_MODES` and the two steps that live in the CLI, not in
    `sync.sync`. Imported when a tool runs rather than at import, both because it pulls in the
    whole pipeline and because `python -m beamer2slides` has it loaded under another name."""
    from .. import __main__ as cli
    return cli


def _merge():
    """`merge` as a module, imported when a tool runs, for the same reason `_cli` is."""
    from .. import merge
    return merge


def _pdf(j: Job, ref: str) -> Path:
    path = j.path(ref, write=False)
    if not path.is_file():
        raise Refused("not_found", f"{ref}: no such PDF in the workspace.", ref=ref)
    if path.suffix.lower() != ".pdf":
        raise Refused("bad_request", f"{ref} is not a PDF; this tool reads the compiled PDF, "
                                     f"not the .tex.", ref=ref)
    return path


def _out_dir(j: Job, out: str | None, pdf: Path) -> Path:
    """`out/<pdf stem>/` in the workspace unless the caller named a folder."""
    folder = j.path(out, write=True) if out else j.ctx.workspace.out_dir(pdf.stem)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _check_backup(mode: str) -> str:
    modes = _cli().BACKUP_MODES
    if mode not in modes:
        raise Refused("bad_request", f"backup={mode!r} is not one of {', '.join(modes)}.",
                      backup=mode, allowed=list(modes))
    return mode


def _way_back(j: Job, backup: str, needed: bool) -> str:
    """The backup mode to pass the library: `backup`, except that `auto` in a context whose
    workspace goes away with the call means a Drive copy.

    `auto` is a .pptx under `<out>/backups/`, the way back that was measured to work - at a
    terminal. In a detached context that folder is deleted when the call returns, so the file
    would be written and then destroyed, silently, leaving a destructive write with no way back
    at all. A Drive copy is a deck of its own with its own URL, which outlives any workspace.
    `needed`: whether this write keeps one at all under `auto` (a rebuild only when forced)."""
    if backup == "auto" and needed and j.ctx.ephemeral:
        return "drive"
    return backup


def _classify_into(j: Job, source: Path, out: Path, overlays: str,
                   debug_images: bool) -> "tuple[Path, RawDoc, JsonObject, JsonObject]":
    """`__main__.cmd_classify`, without the printing and with the debug render made optional.

    Returns (pdf without note pages, raw, deck, facts). `raw.json` and `deck.json` land in `out`
    exactly as the CLI writes them, so a folder an agent inspected is a folder `convert` and
    `fidelity` can go on using.
    """
    from ..classify import classify
    from ..extract import page_warnings, select_overlays
    from ..ir import deck_json
    from ..notes import read_with_notes

    prepared, raw = read_with_notes(source, out)
    for page in raw["pages"]:   # (what the CLI prints: a layer left out, an animation's poster frame)
        for warning in page_warnings(page):
            j.warn(warning.removeprefix("warning: "), where="pdf")
    pdf = prepared.pdf
    if pdf != out / "slides.pdf" and (out / "slides.pdf").exists():
        (out / "slides.pdf").unlink()  # stale from an earlier run of a PDF that had notes
    raw = select_overlays(raw, overlays)
    (out / "raw.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False), encoding="utf-8")
    classified = classify(raw)
    deck = deck_json(classified)
    (out / "deck.json").write_text(json.dumps(deck, indent=1, ensure_ascii=False), encoding="utf-8")
    if debug_images:
        from ..debug import render_debug
        render_debug(pdf, classified, out / "debug", 3.0)
        j.artifact(out / "debug", "folder", "one PNG per slide with the classified boxes drawn on it")
    else:
        from ..debug import clear_debug
        clear_debug(out / "debug", ())   # (an earlier run's overlays are not this one's)
    j.artifact(out / "raw.json", "json", "spans, images and drawings as the PDF gives them")
    j.artifact(out / "deck.json", "json", "the intermediate representation the deck is built from")
    facts: JsonObject = {
        "pages": raw["source"]["pages"],
        "slides": len(classified["slides"]),
        "notes": {"mode": prepared.mode, "pages": len(prepared.notes)} if prepared.mode else None,
        "overlays": {"mode": overlays, "dropped": raw.get("overlays", {}).get("dropped", 0)},
        "native_share": classified["stats"]["native_share"],
        "chars": classified["stats"]["chars"],
        "chars_native": classified["stats"]["chars_native"],
        "fonts": [f for f in sorted({s["font"] for page in raw["pages"] for s in page["spans"] if s.get("font")})],
    }
    return pdf, raw, deck, facts


def _slide_rows(deck: "Mapping[str, Json]") -> "list[JsonObject]":
    """One row per slide: what it is made of, and what stays in the background picture."""
    from .. import identity
    from ..json_types import as_int, as_objects, as_str

    rows: list[JsonObject] = []
    for slide in as_objects(deck["slides"], "deck.slides"):
        kinds: dict[str, int] = {}
        for el in as_objects(slide["elements"], "slide.elements"):
            kind = as_str(el["kind"], "element.kind")
            kinds[kind] = kinds.get(kind, 0) + 1
        rows.append({
            "slide": as_int(slide["page"], "slide.page") + 1,
            "label": slide.get("label"),
            "title": identity.slide_title(slide),
            "elements": {k: n for k, n in kinds.items()},
            "background": [l["reason"] for l in as_objects(slide.get("left_in_background", []),
                                                           "slide.left_in_background")],
        })
    return rows


def _label_survey(j: Job, deck: "Mapping[str, Json]") -> "JsonObject":
    """The one thing that decides whether a later sync can follow this deck (docs/labels.md).

    A frame with no `label=` falls back to its title and its position, which a reordered or
    retitled source breaks; a label written on two frames reaches the PDF once, so the second
    frame arrives here indistinguishable from an unlabelled one. Both are warnings, because both
    are cheap to fix now and impossible to fix after someone has edited the deck.
    """
    from .. import identity, labels
    from ..json_types import as_objects

    found = labels.survey([identity.slide_info(s) for s in as_objects(deck["slides"], "deck.slides")])
    for line in labels.problems(found):
        j.warn(line, where="frame labels")
    return labels.survey_json(found)


# ---------------------------------------------------------------- the tools


@tool("deck_inspect", needs=(READS, WRITES), local=None)
def deck_inspect(
    j: Job,
    *,
    pdf: Annotated[File, "Workspace ref of the compiled beamer PDF to look at (not the .tex)."],
    out: Annotated[str | None, "Folder for raw.json, deck.json and the debug images; default "
                               "out/<pdf stem>/."] = None,
    overlays: Annotated[str, "'last' keeps the final step of each frame (default), 'all' keeps "
                             "every overlay page."] = "last",
    checks: Annotated[bool, "Also run the local invariants (stray ink, lost ink, structure, junk "
                            "text). Roughly doubles the time."] = True,
    debug_images: Annotated[bool, "Also write debug/slide-NNN.png: the page with the classified "
                                  "boxes drawn on it."] = False,
) -> None:
    """Classify a beamer PDF and report what the deck would be made of, without touching Google.

    Extracts the PDF, groups spans into text, tables, diagrams, shapes and pictures, and writes
    raw.json and deck.json - the same files `deck_convert` builds from, so a conversion after
    this one costs nothing extra. Reports the frame labels, which decide whether a later sync
    can follow this deck, and (with checks=True) the local invariants that say whether anything
    would be lost or left behind.
    Costs 2-6 s for a 30-page deck, roughly double that with checks. No Google calls, no deck
    is created. Reach for it first, before converting, and whenever a conversion looked wrong.
    """
    from ..json_types import as_array, as_int, as_object

    started = time.time()
    source = _pdf(j, j.ref("pdf", pdf))
    out_dir = _out_dir(j, out, source)
    _, raw, deck, facts = _classify_into(j, source, out_dir, overlays, debug_images)

    slides = _slide_rows(deck)
    totals: dict[str, int] = {}
    for row in slides:
        for kind, n in as_object(row["elements"], "row.elements").items():
            totals[kind] = totals.get(kind, 0) + as_int(n, "row.elements")
    j.data.update(facts)
    j.data["out"] = j.ctx.workspace.ref(out_dir)
    j.data["title"] = raw["source"].get("title")
    j.data["elements"] = dict[str, Json](totals)
    j.data["slides_detail"] = list[Json](slides)
    j.data["titles"] = [row["title"] for row in slides]

    survey = _label_survey(j, deck)
    j.data["labels"] = survey

    findings: "list[Finding]" = []
    if checks:
        from .. import checks as invariants
        rendered = invariants.convert_pages(source, overlays)
        findings = invariants.run_checks(rendered)
        for f in findings:
            j.warn(f"{f['check']}: {f.get('detail', '')}".strip(),
                   where=f"slide {f['page'] + 1}" + (f" / {f['element']}" if f.get("element") else ""))
    j.data["checks"] = {"ran": checks,
                        "findings": len(findings),
                        "by_check": {c: sum(1 for f in findings if f["check"] == c)
                                     for c in sorted({f["check"] for f in findings})}}

    unlabelled = len(as_array(survey["unlabelled"], "labels.unlabelled"))
    frames = as_int(survey["frames"], "labels.frames")
    dropped = as_object(facts["overlays"], "facts.overlays")["dropped"]
    notes = facts["notes"]
    parts = [f"{facts['slides']} slide(s) from {source.name}, "
             f"{facts['native_share']:.0%} of the characters native "
             f"({', '.join(f'{n} {k}' for k, n in sorted(totals.items())) or 'nothing classified'})."]
    if dropped:
        parts.append(f"{dropped} overlay page(s) were dropped, keeping the "
                     f"last step of each frame.")
    if notes:
        said = as_object(notes, "facts.notes")
        parts.append(f"Speaker notes were found on {said['pages']} page(s) "
                     f"({said['mode']}).")
    parts.append(f"{frames - unlabelled} of {frames} frames carry a label of "
                 f"their own" + ("." if not unlabelled else
                                 f"; the other {unlabelled} would have to be identified by title and "
                                 f"position, which a later sync can lose track of."))
    if checks:
        parts.append("The local invariants found nothing." if not findings else
                     f"The invariants found {len(findings)} problem(s) - see the warnings before "
                     f"trusting the conversion.")
    j.summary = " ".join(parts)

    if unlabelled or survey["duplicates"]:
        j.suggest("tex_label on the .tex to give every frame a label of its own, then recompile")
    if not findings:
        j.suggest("deck_convert to build the Google Slides deck from this PDF")
    j.data["seconds"] = round(time.time() - started, 2)


@tool("deck_convert", needs=(READS, WRITES, WRITES_GOOGLE), local=None)
def deck_convert(
    j: Job,
    *,
    pdf: Annotated[File, "Workspace ref of the compiled beamer PDF to convert."],
    out: Annotated[str | None, "Folder holding this deck's state (emit.json, backgrounds, sync "
                               "base); default out/<pdf stem>/."] = None,
    title: Annotated[str | None, "Name for the presentation in Drive; default the PDF's title, "
                                 "else its file name."] = None,
    new_deck: Annotated[bool, "Create a new presentation instead of rebuilding the one this "
                              "folder already has."] = False,
    overlays: Annotated[str, "'last' keeps the final step of each frame (default), 'all' keeps "
                             "every overlay page."] = "last",
    measure: Annotated[bool, "Place formula and overlay pictures by measuring them on scratch "
                             "slides (2-3 s, much more accurate) rather than predicting."] = True,
    force_rebuild: Annotated[bool, "Rebuild although the deck was edited in Slides: its content "
                                   "is replaced, after a backup. Ask the person first."] = False,
    backup: Annotated[str, "What to keep before replacing a deck: auto, none, file (.pptx), "
                           "drive (a copy of the presentation), both."] = "auto",
) -> None:
    """Convert a beamer PDF into an editable Google Slides deck, creating or rebuilding it.

    Classifies the PDF, renders a background picture per slide, uploads one .pptx and fills in
    the native text, tables, diagrams and pictures, then records the sync base a later merge
    needs; rebuilds the folder's previous deck in place at the same URL unless new_deck. Costs
    12-30 s and several hundred Google calls, and creates or replaces a real presentation. If
    someone edited that deck it refuses with `deck_edited` rather than destroying their work.
    deck_prepare and deck_upload are this same journey in halves, for a caller whose local work
    and Google write happen in different places; use this one unless you are that caller.
    """
    from ..emit import preflight_rebuild
    from ..guard import RebuildRefused

    started = time.time()
    _check_backup(backup)
    _check_overlays(overlays)
    source = _pdf(j, j.ref("pdf", pdf))
    out_dir = _out_dir(j, out, source)

    checked = None
    try:
        # Asked before any work, so a deck that must not be replaced costs a second, not a
        # conversion. `emit` asks again immediately before the write - of what it found here,
        # so that second ask is one field of one read (emit.plan_rebuild's `checked`).
        checked = preflight_rebuild(out_dir, source, new_deck, force_rebuild, None, None)
    except RebuildRefused as refused:
        _refuse_rebuild(j, refused, source, out_dir)

    prepared = _prepare(j, source, out_dir, overlays)
    _upload(j, out_dir, prepared, title, new_deck, measure, force_rebuild, backup, source, checked)
    j.data["seconds"] = round(time.time() - started, 2)
    j.summary = _convert_summary(j, prepared, j.data["seconds"])
    j.suggest("deck_sync when the source changes, to merge into this deck instead of rebuilding it",
              "deck_inspect with checks=True if anything on the slides looks wrong")


@tool("deck_prepare", needs=(READS, WRITES), local=None)
def deck_prepare(
    j: Job,
    *,
    pdf: Annotated[File, "Workspace ref of the compiled beamer PDF to prepare."],
    out: Annotated[str | None, "Folder for deck.json, the backgrounds and prepared.json; "
                               "default out/<pdf stem>/."] = None,
    overlays: Annotated[str, "'last' keeps the final step of each frame (default), 'all' keeps "
                             "every overlay page."] = "last",
) -> None:
    """Everything deck_convert does before it touches Google: classify, render, write the folder.

    Extracts and classifies the PDF, renders one background picture per slide and writes
    deck.json, backgrounds/, figures/ and prepared.json - the folder deck_upload builds the deck
    from. Costs 2-10 s for a 30-page deck, makes no Google call and creates no presentation, so
    it runs in a context that has no account at all.
    Only worth calling on its own when the local work and the Google write happen in different
    places (a sandbox that compiles, a service that uploads); deck_convert is the two in one
    call and is what a single machine should use.
    """
    started = time.time()
    _check_overlays(overlays)
    source = _pdf(j, j.ref("pdf", pdf))
    out_dir = _out_dir(j, out, source)
    prepared = _prepare(j, source, out_dir, overlays)

    j.data["seconds"] = round(time.time() - started, 2)
    from ..json_types import as_object

    facts = as_object(prepared["facts"], "prepared.facts")
    j.summary = (f"Prepared {facts['slides']} slide(s) from {source.name} in "
                 f"{j.data['out']}: deck.json, one background picture per slide and "
                 f"prepared.json. {facts['native_share']:.0%} of the characters will be native "
                 f"text. Nothing has been uploaded; deck_upload builds the deck from this "
                 f"folder, and needs nothing else from here except the folder itself.")
    j.suggest(f"deck_upload(out={j.data['out']!r}) to build the Google Slides deck from this folder",
              "deck_inspect with checks=True if you want the local invariants run first")


@tool("deck_upload", needs=(READS, WRITES, WRITES_GOOGLE), local=None)
def deck_upload(
    j: Job,
    *,
    out: Annotated[str, "Folder a deck_prepare wrote (deck.json, backgrounds/, prepared.json)."],
    pdf: Annotated[File | None, "Workspace ref of the PDF this folder was prepared from. Only "
                               "needed if Google refuses an element and the region has to be "
                               "cropped from the page; prepared.json names it otherwise."] = None,
    title: Annotated[str | None, "Name for the presentation in Drive; default the PDF's title, "
                                 "else its file name."] = None,
    new_deck: Annotated[bool, "Create a new presentation instead of rebuilding the one this "
                              "folder already has."] = False,
    measure: Annotated[bool, "Place formula and overlay pictures by measuring them on scratch "
                             "slides (2-3 s, much more accurate) rather than predicting."] = True,
    force_rebuild: Annotated[bool, "Rebuild although the deck was edited in Slides: its content "
                                   "is replaced, after a backup. Ask the person first."] = False,
    backup: Annotated[str, "What to keep before replacing a deck: auto, none, file (.pptx), "
                           "drive (a copy of the presentation), both."] = "auto",
) -> None:
    """Build the Google Slides deck from a folder deck_prepare wrote.

    Uploads one .pptx and fills in the native text, tables, diagrams and pictures, then records
    the sync base a later merge needs. Rebuilds the folder's previous deck in place at the same
    URL unless new_deck, and refuses with `deck_edited` if someone edited that deck in Slides.
    Needs only the prepared folder: the PDF itself is not read, its name and digest having been
    measured where it was. Costs 10-25 s for a 30-page deck and several hundred Google calls.
    """
    started = time.time()
    _check_backup(backup)
    folder = j.path(out, write=True)
    prepared = _read_prepared(j, folder, out)
    source = _pdf(j, j.ref("pdf", pdf)) if pdf else None
    _upload(j, folder, prepared, title, new_deck, measure, force_rebuild, backup, source, None)
    j.data["seconds"] = round(time.time() - started, 2)
    j.summary = _convert_summary(j, prepared, j.data["seconds"])
    j.suggest("deck_sync when the source changes, to merge into this deck instead of rebuilding it",
              "deck_inspect with checks=True if anything on the slides looks wrong")


# ---------------------------------------------------------------- the two halves


def _check_overlays(overlays: str) -> None:
    if overlays not in ("last", "all"):
        raise Refused("bad_request", f"overlays={overlays!r} is not 'last' or 'all'.",
                      overlays=overlays)


def _prepare(j: Job, source: Path, out_dir: Path, overlays: str) -> "JsonObject":
    """The local half of a conversion: classify, render, and write down what the other half needs.

    `prepared.json` is that last part, and it exists because the upload half may run where the
    PDF does not. What it carries is exactly what `_upload` would otherwise have re-read from
    the PDF: the deck's title, the overlay mode the base must record, the facts the summary
    quotes - and the source's **name and digest**, which is all the guard and the base ever
    wanted of the file (`guard.check_rebuild` compares names, `snapshot.source_info` stores a
    sha1). The bytes stay where they were.
    """
    from ..render import render_backgrounds
    from ..snapshot import source_info

    pdf_path, raw, deck, facts = _classify_into(j, source, out_dir, overlays, debug_images=False)
    render_backgrounds(pdf_path, raw, deck, out_dir, frozenset())      # (no adopt base: no kept shapes)
    (out_dir / "deck.json").write_text(json.dumps(deck, indent=1, ensure_ascii=False), encoding="utf-8")
    j.artifact(out_dir / "backgrounds", "folder", "one background picture per slide")
    survey = _label_survey(j, deck)

    prepared: JsonObject = {
        "version": 1,
        "source": source_info(source),        # {"pdf": where it was, "sha1": what it said}
        "name": source.name,
        "overlays": overlays,
        "title": raw["source"].get("title") or "",
        "facts": facts,
        "labels": survey,
        "prepared": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out_dir / "prepared.json").write_text(json.dumps(prepared, indent=1, ensure_ascii=False),
                                           encoding="utf-8")
    j.artifact(out_dir / "prepared.json", "json",
               "what the upload half needs about the PDF: title, overlay mode, name and digest")
    j.data.update(facts)
    j.data["out"] = j.ctx.workspace.ref(out_dir)
    j.data["labels"] = survey
    return prepared


def _read_prepared(j: Job, folder: Path, ref: str) -> "JsonObject":
    """What `_prepare` left behind, or as much of it as an older folder can say.

    A folder written by `deck_convert` before this split has no prepared.json, and there is no
    reason to refuse it: deck.json carries the source block classify copied out of the PDF, so
    the title and the file name are both there. Only the digest is not, and a base that records
    `None` for it costs a later interrupted sync one conservative branch, not a loss.
    """
    from ..json_types import as_object

    if not (folder / "deck.json").is_file():
        raise Refused("not_found", f"{ref} holds no deck.json; deck_prepare writes the folder "
                                   f"deck_upload builds from.", out=ref)
    path = folder / "prepared.json"
    if path.is_file():
        try:
            prepared = as_object(json.loads(path.read_text(encoding="utf-8")), f"{ref}/prepared.json")
        except ValueError as exc:
            raise Refused("bad_request", f"{ref}/prepared.json could not be read ({exc}); "
                                         f"prepare the folder again.", out=ref) from None
        if prepared.get("version") == 1:
            return prepared
        raise Refused("bad_request", f"{ref}/prepared.json was written by another version of "
                                     f"this library; prepare the folder again.", out=ref)
    deck = json.loads((folder / "deck.json").read_text(encoding="utf-8"))
    source = deck.get("source") or {}
    where = str(source.get("pdf") or "")
    j.warn(f"{ref} has no prepared.json (it was written before deck_prepare existed); the "
           f"title and the source's name come from deck.json and the source's digest is not "
           f"recorded in the base.", where="prepared.json")
    return {"version": 1, "source": {"pdf": where, "sha1": None}, "name": Path(where).name,
            "overlays": "last", "title": source.get("title") or "",
            "facts": {"slides": len(deck.get("slides") or []), "native_share": 0.0},
            "labels": {}, "prepared": None}


def _upload(j: Job, out_dir: Path, prepared: "Mapping[str, Json]", title: str | None, new_deck: bool,
            measure: bool, force_rebuild: bool, backup: str, source: Path | None,
            checked: "Preflight | None") -> None:
    """The Google half: build the deck from the folder, then record the base.

    `checked` is what `deck_convert`'s preflight found, None where nothing asked yet. `source`
    is the PDF when the caller has it and None when it does not. The guard is given the
    **name** either way (it compares it with the one the base recorded, to catch a folder whose
    deck came from another PDF), and the base is given the digest `_prepare` measured. The one
    thing that really wants the file is `emit.fallback_pictures`, the retry that crops a refused
    element's region out of the page - so a folder uploaded without its PDF says so rather than
    finding out inside the retry.
    """
    from ..emit import emit
    from ..emit_upload import PptxTooLarge
    from ..guard import RebuildRefused
    from ..json_types import as_array, as_object, as_str
    from ..snapshot import snapshot_after_convert

    deck = json.loads((out_dir / "deck.json").read_text(encoding="utf-8"))
    facts = as_object(prepared.get("facts") or {}, "prepared.facts")
    overlays = as_str(prepared.get("overlays", "last"), "prepared.overlays")
    called = prepared.get("name")
    name = title or as_str(prepared.get("title") or "", "prepared.title") or \
        Path(as_str(called or "deck", "prepared.name")).stem
    # The guard reads `Path(pdf).name` and nothing else; the file need not be there.
    named = source if source is not None else (Path(as_str(called, "prepared.name")) if called else None)
    recorded = prepared.get("source")
    j.data.setdefault("out", j.ctx.workspace.ref(out_dir))
    j.data.update({k: v for k, v in facts.items() if k not in j.data})
    if prepared.get("labels") and "labels" not in j.data:
        j.data["labels"] = prepared["labels"]
    if source is not None and str((deck.get("source") or {}).get("pdf") or "") != str(source):
        # deck.json records where the PDF was when it was classified, which on another machine
        # is a path to nothing. The caller has just handed over the file; say where it is now,
        # in the folder as well as in the dict, because every later journey re-reads the file.
        deck["source"] = {**(deck.get("source") or {}), "pdf": str(source)}
        (out_dir / "deck.json").write_text(json.dumps(deck, indent=1, ensure_ascii=False),
                                           encoding="utf-8")
    croppable = source is not None or (out_dir / "slides.pdf").exists() \
        or Path(str((deck.get("source") or {}).get("pdf") or "")).is_file()
    j.data["can_crop_refused_elements"] = croppable
    backup = _way_back(j, backup, needed=force_rebuild)

    try:
        built = emit(deck, out_dir, name, new_deck, measure, force_rebuild, backup, named, checked)
    except RebuildRefused as refused:
        # Asked again immediately before the write, in case the deck was edited in between.
        _refuse_rebuild(j, refused, source, out_dir)
    except PptxTooLarge as exc:
        # (emit_upload: the pictures do not fit a .pptx Drive converts, even written smaller;
        # nothing was uploaded)
        j.suggest("convert the PDF in parts (fewer pages each), or use smaller pictures in the source")
        raise Refused("refused", str(exc), out=j.ctx.workspace.ref(out_dir)) from None
    state = built.state
    for c in state.contained or ():
        # emit.DeckPlan.contain: an element emit could not plan went up as the picture of its region.
        j.warn(f"slide {c.page + 1}: {c.kind} {c.id} could not be planned ({c.error}); "
               "a picture of it instead", "")
    j.artifact(out_dir / "emit.json", "json", "what was built: deck id, url, per-slide objects")

    previous = state.previous or {}
    rebuilt = previous.get("action") == "rebuilt in place"
    j.data.update({
        "url": state.url,
        "presentationId": state.presentation_id,
        "title": name,
        "rebuilt": rebuilt,
        "new_deck": not rebuilt,
        # What this rebuild replaced, and the .pptx it was kept as: the only way back there is,
        # because every Drive revision of a Slides file exports its *current* content.
        "backup": (previous.get("backup") or {}) if rebuilt else {},
        "replaced_revision": previous.get("revisionId") if rebuilt else None,
        "measured": measure,
    })

    base_slides = None
    problems: list[str] = []
    try:
        base = snapshot_after_convert(built.deck, out_dir, state,
                                      source if source is not None else
                                      (as_object(recorded, "prepared.source") if recorded is not None else None),
                                      overlays, problems)
        base_slides = len(as_array(base["slides"], "base.slides"))
        j.artifact(out_dir / "sync" / "base.json", "json",
                   "the sync base: what this conversion put in the deck")
        # Printed, these were only the log: a conversion reported success with no base in Drive,
        # and the person's first edit after it came back `no_base` with nothing here to say why.
        for problem in problems:
            j.warn(problem, where="sync base")
    except Exception as exc:  # noqa: BLE001 - the deck is complete; only a later sync needs the base
        j.warn(f"could not record the sync base ({type(exc).__name__}: {exc}); a later deck_sync "
               f"will refuse with no_base until this deck is converted again.", where="sync base")
    j.data["base_slides"] = base_slides


def _convert_summary(j: Job, prepared: "Mapping[str, Json]", seconds: float) -> str:
    from ..json_types import as_object

    facts = as_object(prepared.get("facts") or {}, "prepared.facts")
    base_slides = j.data.get("base_slides")
    return (f"{'Rebuilt' if j.data['rebuilt'] else 'Created'} a {facts.get('slides', 0)}-slide "
            f"deck \"{j.data['title']}\" from {prepared.get('name') or 'the prepared folder'} in "
            f"{seconds:.0f} s: {j.data['url']}. "
            f"{facts.get('native_share', 0):.0%} of the characters are native text; the rest is "
            f"in the per-slide background pictures."
            + (f" The sync base records {base_slides} slide(s), so a later source change can "
               f"be merged into this deck without losing edits." if base_slides else ""))


def _refuse_rebuild(j: Job, refused: "RebuildRefused", source: Path | None, out_dir: Path) -> NoReturn:
    """Turn `guard.RebuildRefused` into the code an agent branches on. Always raises.

    The library's message names what was edited and offers three ways forward; those become
    `next_steps`, and the named edits become `data` so the agent can say *which* slides someone
    worked on rather than quoting a paragraph back at the user. The same exception is raised
    when a forced rebuild could not keep a backup, which is a different decision entirely
    (`no_way_back`: there is nothing to go back to, not somebody's work to protect).

    `source` is None where the caller is `deck_upload` and the PDF stayed on the machine that
    prepared the folder. The way forward is the same journey either way - a merge instead of a
    rebuild - so what changes is one word of the sentence naming it, not the offer.
    """
    from ..json_types import as_array, as_str

    survey: JsonObject = dict(refused.survey or {})
    reason = as_str(survey.get("reason", "edited"), "survey.reason")
    code = "no_way_back" if reason == "backup-failed" else "deck_edited"
    ref = j.ctx.workspace.ref(out_dir)
    pdf = f"pdf={j.ctx.workspace.ref(source)!r}, " if source is not None else ""
    if code == "deck_edited":
        j.suggest(f"deck_sync({pdf}deck={ref!r}) to merge this PDF "
                  f"into the deck, keeping the edits",
                  "deck_convert with new_deck=True to leave that deck alone and make a new one",
                  "deck_convert with force_rebuild=True to replace its content anyway (a backup is "
                  "kept first) - only after the person who edited it has said so")
    else:
        j.suggest("deck_convert with force_rebuild=True and backup='drive' to keep a Drive copy instead",
                  "deck_convert with force_rebuild=True and backup='none' to rebuild with no way back")
    pid = survey.get("presentationId")
    raise Refused(code, _rebuild_message(refused, survey, reason, code),
                  url=f"https://docs.google.com/presentation/d/{pid}/edit" if pid else None,
                  presentationId=pid,
                  reason=reason,
                  examples=list(as_array(survey.get("examples") or [], "survey.examples")),
                  counts=survey.get("counts") or {},
                  slides_added=survey.get("slides_added", 0),
                  slides_deleted=survey.get("slides_deleted", 0),
                  reordered=bool(survey.get("reordered")),
                  revisionId=survey.get("revisionId"),
                  out=ref)


def _rebuild_message(refused: "RebuildRefused", survey: "JsonObject", reason: str, code: str) -> str:
    """Say what the guard found, in this layer's vocabulary rather than the CLI's.

    The library's own message ends with three shell commands - `python -m beamer2slides
    convert ... --force-rebuild` among them - because it is written for a person at a
    terminal. Handed to a model it is worse than useless: prose is the first thing read,
    so the refusal would be teaching the one move it exists to prevent, and offering a
    shell as the way round a tool that just said no. The facts are all in `data` and the
    ways forward are all in `next_steps`, both in terms of calls that can actually be
    made; this says only what happened.
    """
    if code == "no_way_back":
        return ("The rebuild was forced, but no backup could be made, so there would be no way "
                "back to what is in the deck now. Every Drive revision of a Slides file exports "
                "its current content, so a .pptx export is the only way back there is. "
                "Nothing was written.")
    from ..json_types import as_array, as_object

    counts = as_object(survey.get("counts") or {}, "survey.counts")
    what = ", ".join(f"{n} {kind.replace('_', ' ')} change(s)" for kind, n in counts.items())
    added, deleted = survey.get("slides_added", 0), survey.get("slides_deleted", 0)
    for n, word in ((added, "added"), (deleted, "deleted")):
        if n:
            what += f", {n} slide(s) {word}"
    if survey.get("reordered"):
        what += ", slides reordered"
    if reason != "edited":
        # `no-base`, `other-pdf`: the deck may be untouched and still unsafe to replace.
        return (f"Refusing to rebuild this deck: {str(refused).splitlines()[0].strip() or reason}. "
                f"Rebuilding replaces the whole deck, and nothing here can say what would be "
                f"lost. Nothing was written.")
    examples = as_array(survey.get("examples") or [], "survey.examples")
    shown = "".join(f"\n  - {line}" for line in examples[:3])
    return (f"Refusing to rebuild: somebody edited this deck in Google Slides after it was last "
            f"written ({what or 'changes found'}). A rebuild replaces the whole deck, so their "
            f"work would be gone. Nothing was written.{shown}\n"
            f"The ways forward are in next_steps; forcing is one of them and is a decision for "
            f"the person who made those edits, not for you.")


@tool("deck_sync", needs=(READS, WRITES, READS_GOOGLE), local=None)
def deck_sync(
    j: Job,
    *,
    pdf: Annotated[File, "Workspace ref of the recompiled PDF: the new version of the source."],
    deck: Annotated[str, "The deck to merge into: presentation URL, presentation id, or the out "
                         "folder of its conversion."],
    out: Annotated[str | None, "Where the new conversion, base and reports go; default the "
                               "deck's own folder."] = None,
    dry_run: Annotated[bool, "Plan and report without writing anything to the deck; needs no "
                             "permission to write Google."] = False,
    overlays: Annotated[str | None, "'last' or 'all'; default the mode the deck was converted "
                                    "with."] = None,
    measure: Annotated[bool, "Measure formula and overlay picture placement on scratch slides "
                             "rather than predicting it."] = True,
    backup: Annotated[str, "Way back kept before the first write: auto (a .pptx), none, file, "
                           "drive, both."] = "auto",
    follow_labels: Annotated[bool, "Write to a slide even where a frame label may have moved onto "
                                   "another frame. By default such a slide is held back and nothing "
                                   "is written to it; only a person who has read the .tex and knows "
                                   "the labels are right can say this."] = False,
    take_source: Annotated[list[str] | None,
                           "Ids of conflicts the last report listed, to be settled for the source "
                           "instead of the deck: what the person wrote there is written over, and "
                           "the report keeps their version verbatim. Relay a decision somebody made "
                           "in words after reading the report; never pick an id yourself. An id "
                           "whose conflict has since changed matches nothing and is warned about."] = None,
) -> None:
    """Merge a changed PDF into a deck someone has edited, three ways, keeping their edits.

    Reads the live deck, compares it with the sync base and the new conversion, and writes only
    what the source changed; where both sides changed the same thing the deck wins and the
    clash is reported as a conflict. Keeps a .pptx backup and records the deck's revision before
    the first write, which is the only way back there is.
    Costs 20-60 s and many Google calls. dry_run=True plans the whole merge and writes nothing,
    which is the right first call on any deck you did not just convert.
    """
    from ..emit_upload import PptxTooLarge
    from ..sync import BaseMismatch, NoSyncBase, sync as run_sync

    _check_backup(backup)
    backup = _way_back(j, backup, needed=True)
    if overlays not in (None, "last", "all"):
        raise Refused("bad_request", f"overlays={overlays!r} is not 'last', 'all' or unset.", overlays=overlays)
    if not dry_run:
        # The gate let this journey in on READS_GOOGLE so a read-only context can still plan a
        # sync; a real write says so here - before the first request, and before a folder is made.
        j.require(WRITES_GOOGLE)
    source = _pdf(j, j.ref("pdf", pdf))
    target, folder = _deck_arg(j, deck)
    out_dir = j.path(out, write=True) if out else folder
    if out_dir is None:
        # `sync.sync` would fall back to `paths.out_root()`, which answers a different folder
        # depending on how beamer2slides was installed. The workspace answers one.
        out_dir = j.ctx.workspace.out_dir(source.stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Lives in the CLI, not in `sync.sync`: without it there is no .pptx backup and no recovery
    # block, and Drive's revision history cannot give the old content back (docs/sync.md). It is
    # made on a thread of its own and handed over, because `sync` is the one that knows when the
    # first write happens - which is both what it promises and when it has to be finished
    # (`guard.WayBack`). Handing it over is also what lets an adopted deck's first sync ask
    # whether there is a way back at all, instead of being refused although one was kept.
    note = None if dry_run else _cli().record_sync_point(source, target, out_dir, backup)

    try:
        result = run_sync(source, target, out_dir, dry_run, overlays, measure, note, backup, False,
                          follow_labels, list(take_source or ()))
    except NoSyncBase as exc:
        # Without a base there is nothing to merge against: the deck's own edits cannot be told
        # apart from what the last conversion put there.
        j.suggest("deck_convert to create the deck and its base, then sync from the next change on",
                  "check that `deck` names the folder or URL of a deck this workspace converted")
        raise Refused("no_base", str(exc.code) if exc.code not in (0, None) else
                      f"there is no sync base for {deck}, so a three-way merge is impossible",
                      deck=deck, out=j.ctx.workspace.ref(out_dir)) from None
    except PptxTooLarge as exc:
        # (emit_upload: the staging deck's pictures do not fit what Drive converts, even smaller)
        j.suggest("sync the PDF in parts, or use smaller pictures in the source")
        raise Refused("refused", str(exc), deck=deck, out=j.ctx.workspace.ref(out_dir)) from None
    except BaseMismatch:
        # The opposite case, and the reason it has a code of its own: the deck exists and may
        # well be edited, so `deck_convert` - the way forward from `no_base` - would make a
        # second deck beside it, exactly what "never rebuild a deck somebody edited" is for.
        # The library's own message says `convert` to a person at a terminal; not relayed.
        j.suggest("check that `deck` names the deck this folder or base was converted into, not "
                  "a copy of it",
                  "ask the person whether this deck was copied or rebuilt outside sync; which deck "
                  "the source belongs to is theirs to say")
        raise Refused("base_mismatch",
                      f"The sync base found for {deck} describes none of that deck's slides: it "
                      f"belongs to another copy of the deck, or the deck was rebuilt outside sync. "
                      f"Syncing would report every element as deleted, so nothing was written. Do "
                      f"not convert to fix this - the deck exists, may hold someone's edits, and a "
                      f"conversion would make a second one.",
                      deck=deck, out=j.ctx.workspace.ref(out_dir)) from None
    # A sync that wrote nothing never asked for its way back (`guard.WayBack.kept`): nothing to
    # report, and nothing to wait for.
    if note is not None and note.asked:
        kept = note.kept()
        if kept:
            result = _cli().add_recovery(kept, result)
        _report_way_back(j, note.kept())

    report = result.report
    for clash in report.conflicts:
        # The id is what a person types back to settle that one conflict for the source, so it
        # belongs in the line the agent relays, not only in the report file.
        takeable = (clash.get("takeable") and clash.get("id")
                    and clash.get("resolution") != _merge().TAKEN_SAYS)
        j.conflict(f"{clash.get('element')}: {clash.get('field')} ({clash.get('resolution')})"
                   + (f"; take_source={clash['id']} would write the source's version here instead"
                      if takeable else ""),
                   where=str(clash.get("slide")))
    for warning in report.warnings:
        j.warn(warning, where="sync")

    for name, kind in (("sync-report.md", "report"), ("sync-report.json", "json")):
        path = out_dir / "sync" / name
        if path.exists():
            j.artifact(path, kind, "what this sync applied, kept and could not decide")
    if result.recovery:
        j.data["recovery"] = result.recovery

    # `sync.sync` counts requests per phase ({"text": 12, "pictures": 3}), and a dry run sends
    # none at all: what it planned is in `applied`, `overrides` and `conflicts`.
    sent = result.requests
    requests = sum(sent.values())
    wrote = bool(requests) and not dry_run
    held: list[Json] = [h["slide"] for h in report.slides.held]
    # What `take_source` settled, each carrying the deck's own version of that spot: the report
    # file keeps it too, and there is nowhere else it still exists.
    resolved = report.resolved
    j.data.update({
        "dry_run": dry_run,
        "wrote": wrote,
        "url": result.url,
        "presentationId": result.presentation_id,
        "applied": len(report.applied),
        "kept": len(report.overrides),
        "conflicts": len(report.conflicts),
        "held": held,
        "resolved": list[Json](resolved),
        "warnings": len(report.warnings),
        "requests": requests,
        "requests_by_phase": dict[str, Json](sent),
        "actions": result.actions,
        "overlays": result.overlays,
        "base_from": result.base_from,
        "generation": result.generation,
        "report": j.ctx.workspace.ref(out_dir / "sync" / "sync-report.json"),
        "seconds": result.seconds,
    })

    j.summary = (f"Sync{' (dry run)' if dry_run else ''} of {source.name} into {result.url}: "
                 f"{len(report.applied)} source change(s) "
                 f"{'would be applied' if dry_run else 'applied'}, "
                 f"{len(report.overrides)} deck edit(s) kept, "
                 f"{len(report.conflicts)} conflict(s). "
                 + ("Nothing was written to the deck." if not wrote else
                    f"{requests} request(s) were sent; the revision before them is in the "
                    f"recovery block.")
                 + (" Every conflict is a place both sides changed, where the deck won - read them "
                    "before deciding the source is right." if report.conflicts else "")
                 + (f" {len(resolved)} conflict(s) were settled for the source because "
                    f"take_source named them; what was written over is in `resolved` and in the "
                    f"report, and nowhere else." if resolved else "")
                 + (f" {len(held)} slide(s) were held back with nothing written: a frame label "
                    f"may have moved onto another frame, so which frame those slides belong to is in "
                    f"doubt. That is a question for the person, not for you - ask them to check the "
                    f"`.tex`." if held else ""))
    if dry_run and not report.conflicts:
        j.suggest("run deck_sync again with dry_run=False")
    elif dry_run:
        j.suggest("read the conflicts in sync-report.md, then run deck_sync again with dry_run=False",
                  "change the source where a conflict shows the deck is right")


def _report_way_back(j: Job, note: "JsonObject | None") -> None:
    """Say what was kept before this sync wrote, where a caller can branch on it.

    `sync_point` collects its failures into the recovery note and prints the rest, and at a
    terminal that is read. Here prints are the log, so a sync whose backup failed - or that
    recorded no way back at all - would look exactly like one that kept it. The note goes into
    `data["recovery"]` as before; this adds the diagnostics and the .pptx as an artifact, which is
    also how a detached caller gets the file out before its workspace is removed."""
    if note is None:
        j.warn("no way back was recorded before this sync wrote to the deck: neither its revision "
               "nor a backup (see the log)", where="backup")
        return
    from ..json_types import as_array, as_object, as_str

    entry = note.get("entry")
    kept = as_object(entry, "the recovery note's entry").get("backup") if entry else None
    backup: JsonObject = as_object(kept, "the recovery note's backup") if kept else {}
    for warning in as_array(backup.get("warnings", []), "the backup's warnings"):
        j.warn(as_str(warning, "a backup warning"), where="backup")
    if backup.get("file"):
        j.artifact(as_str(backup["file"], "the backup's file"), "pptx", "the deck as it was before this sync")
    if backup.get("drive"):
        j.data["backup_copy"] = backup["drive"]
    if backup.get("trashed"):
        # (older copies of this deck, past the newest guard.DRIVE_BACKUPS_KEPT: in Drive's trash for 30 days)
        j.data["backups_trashed"] = backup["trashed"]
    j.data["backup_mode"] = backup.get("mode")


def _deck_arg(j: Job, deck: str) -> tuple[str, Path | None]:
    """A deck given as a workspace folder, or as a URL/id the workspace knows nothing about.

    A folder is resolved (and confined) like any other ref; anything else is passed through, so
    a presentation URL is not mistaken for a path climbing out of the workspace.
    """
    if "/" in deck and "docs.google.com" in deck:
        return deck, None
    try:
        path = j.path(deck, write=False)
    except Refused:
        return deck, None
    if path.is_dir():
        if not (path / "emit.json").exists() and not (path / "sync" / "base.json").exists():
            # `sync.resolve_deck` would exit; this is a folder that names no deck, not a deck
            # with no base, and `no_base`'s advice (convert) would be a guess.
            raise Refused("not_found", f"{deck} is a folder, but no conversion was written there "
                                       f"(no emit.json, no sync/base.json), so it names no deck.",
                          deck=deck)
        return str(path), path
    return deck, None


@tool("tex_label", needs=(READS, WRITES), local=None)
def tex_label(
    j: Job,
    *,
    tex: Annotated[File, "Workspace ref of the document's main .tex (its \\input files are read "
                         "and labelled too)."],
    apply: Annotated[bool, "Write the labels into the source. Without it nothing is changed and "
                           "the plan is reported."] = False,
) -> None:
    """Give every frame that has none a `label=`, which is the identity a later sync follows.

    Reads the .tex (never the PDF), derives a unique label from each unlabelled frame's title
    and writes it into the frame's options. Existing labels are never touched or renamed: each
    one is a promise to a deck already converted from it. Duplicates are reported, never
    resolved - which of two frames a slide came from is a question only the author can answer.
    Costs under a second, no Google calls. apply=True edits the files, keeping what was there
    as <file>.bak. Do this before the first conversion, and recompile afterwards.
    """
    from .. import labels, texmap
    from ..inverse import keep_backup, replace_file

    # Read-only here: each file the labels are written into is asked for again as a write.
    ref = j.ref("tex", tex)
    path = j.path(ref, write=False)
    if not path.is_file():
        raise Refused("not_found", f"{ref}: no such file (this tool reads the .tex, not the PDF).",
                      ref=ref)
    source = texmap.Source(path)
    if not source.frames:
        raise Refused("bad_request",
                      rf"{ref}: no \begin{{frame}} found - is this the main file of a beamer "
                      rf"document?", ref=ref)

    edits = labels.plan(source)
    have = sum(1 for f in source.frames if f.label)

    # A label written on two frames reaches the PDF once (hyperref keeps the first destination of
    # a name), so the second frame arrives at every later stage looking unlabelled. Reading the
    # .tex is the only place this is visible at all.
    seen: dict[str, str] = {}
    duplicates: list[Json] = []
    for frame in source.frames:
        if not frame.label:
            continue
        where = f"{frame.file.name}:{frame.begin_line}"
        if frame.label in seen:
            duplicates.append({"label": frame.label, "first": seen[frame.label], "again": where,
                               "title": frame.title})
            j.conflict(f"label={frame.label} is on more than one frame ({seen[frame.label]} and "
                       f"{where}). hyperref keeps only the first, so the second frame reaches the "
                       f"PDF with no label at all and a sync cannot tell which of them a slide "
                       f"came from. Give each its own; nothing but this tool can see it.",
                       where=where)
        else:
            seen[frame.label] = where

    planned: list[Json] = [{"label": e["label"], "title": e["title"],
                            "where": f"{e['file'].name}:{e['line']}",
                            "file": j.ctx.workspace.ref(e["file"])} for e in edits]
    refs: list[Json] = list(sorted({j.ctx.workspace.ref(e["file"]) for e in edits}))
    j.data.update({
        "tex": j.ctx.workspace.ref(path),
        "frames": len(source.frames),
        "labelled": have,
        "planned": len(edits),
        "edits": planned,
        "refs": refs,
        "duplicates": duplicates,
        "applied": False,
    })

    if not edits:
        j.summary = (f"Every one of the {len(source.frames)} frame(s) in {path.name} already "
                     f"carries a label of its own; nothing to write."
                     + (f" {len(duplicates)} label(s) are on more than one frame, though, which "
                        f"makes those frames unidentifiable - see the conflicts."
                        if duplicates else ""))
        if duplicates:
            j.suggest("rename one frame of each duplicated label in the source, by hand")
        return

    if not apply:
        j.summary = (f"{len(source.frames)} frame(s) in {path.name}: {have} already labelled, "
                     f"{len(edits)} without. The labels that would be written are in "
                     f"data['edits']; nothing was changed. A frame without a label is identified "
                     f"by its title and position, which a reordered or retitled source breaks.")
        j.suggest("tex_label with apply=True to write them, then recompile and convert")
        return

    written: list[Json] = []
    for file_path, text in labels.apply(source, edits).items():
        j.path(str(file_path), write=True)  # an \input outside the workspace is refused, not written
        bak = keep_backup(file_path, text)
        replace_file(file_path, text)
        written.append({"file": j.ctx.workspace.ref(file_path),
                        "backup": j.ctx.workspace.ref(bak) if bak else None})
        j.artifact(file_path, "tex", "labelled source")
        if bak:
            j.artifact(bak, "tex", "the file as it was before the labels were written")
    j.data["applied"] = True
    j.data["written"] = written
    j.summary = (f"Wrote {len(edits)} label(s) into {len(written)} file(s) of {path.name}; "
                 f"every frame now carries one of its own and what was there is kept as .bak. "
                 f"Existing labels were left untouched. Recompile the document before converting "
                 f"or syncing, or the PDF still has the old identities.")
    j.suggest("recompile the document, then deck_inspect to confirm every frame is labelled")
