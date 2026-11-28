"""The Docs fuzz campaign through the real commands: `fuzz_docs --through commands`.

`fuzz_docs.run_script` drives `doc_merge` and `doc_world` through a re-implementation of
`doc_sync.sync` (`fuzz_docs.sync_once`). This driver draws the very same scripts - the same
shapes, reader ops and source ops, salt for salt - and runs each step through what a person
runs: the document is adopted with `doc_sync.adopt`, the source's edits are written into the
canonical file, and `doc_sync.sync` merges them on a temporary folder against the offline Google
(`doc_offline`), with the base stored Drive-first, the comments read, the pictures staged and the
file rewritten from the document. Judged by the same oracle (`doc_loss_oracle.check`), the same
arrival judges (`fuzz_docs._arrived`) and the same rule that a second sync writes nothing -
counted here as the requests the offline Docs was actually sent, the settle's own included.
"""

from __future__ import annotations

import copy
import dataclasses
import io
import random
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

from .. import doc_ir, doc_sync
from ..doc_ir import Ir
from ..gapi import HttpError, message_of, status_of
from . import doc_loss_oracle as oracle
from . import doc_offline, doc_world, fuzz_docs
from .doc_loss_oracle import Finding
from .doc_offline import Google
from .fuzz_docs import Script, Touched

NAME = "fuzz"


def run_script(script: Script, seen: Counter[str]) -> list[Finding]:
    """One round through the commands: adopt, then (reader edits, source edits, sync, judge,
    sync again) per step. `seen` counts what the round reached, as `fuzz_docs.run_script` does."""
    seen["shape/" + script.shape] += 1
    google = Google()
    world = fuzz_docs.corpus(script.shape)
    ident = google.add_document(world, NAME)
    with tempfile.TemporaryDirectory(prefix="b2s-docs-fuzz-") as folder, \
            doc_offline.offline(google), redirect_stdout(io.StringIO()):
        path = Path(folder) / f"{NAME}.html"
        try:
            doc_sync.adopt(ident, path, False, None)
        except Exception as err:                       # noqa: BLE001 (the campaign's job)
            return [oracle.finding("crash", "loss", f"adopt: {type(err).__name__}: {err}", None, None)]
        return _steps(script, google, world, ident, path, seen)


def _steps(script: Script, google: Google, world: doc_world.World, ident: str, path: Path,
           seen: Counter[str]) -> list[Finding]:
    ours, base = _file(path), _base(path, ident)
    found: list[Finding] = []
    for step, edits in enumerate(script.steps):
        touched: Touched = []
        for name, salt in edits.reader:
            touched += fuzz_docs.apply_reader(world, name, random.Random(salt), seen)
        for name, salt in edits.source:
            seen["source/" + name] += 1
            fuzz_docs.SOURCE[name](random.Random(salt), ours, touched)
        write_source(path, ours, ident)
        was, mine = copy.deepcopy(base), copy.deepcopy(ours)
        before = settled_read(world, ident, ours, base)
        mark = len(google.calls)
        try:
            report = doc_sync.sync(path, None, False, None, True)
        except HttpError as err:
            kind = "batch_refused" if status_of(err) == 400 else "crash"
            return [oracle.finding(kind, "loss", f"step {step}: Google answered {status_of(err)}: "
                                                 f"{message_of(err)}", None, None)]
        except SystemExit as err:
            return [oracle.finding("crash", "loss", f"step {step}: the command stopped: {err}", None, None)]
        except Exception as err:                       # noqa: BLE001
            return [oracle.finding("crash", "loss", f"step {step}: {type(err).__name__}: {err}",
                                   None, None)]
        for call in google.calls[mark:]:
            if call.method == "documents.batchUpdate":
                seen["batch"] += 1
        for conflict in report["conflicts"]:
            seen["conflict/" + str(conflict.get("field", "text"))] += 1
        ours, base = _file(path), _base(path, ident)
        found += [dataclasses.replace(f, detail=f"step {step}: {f.detail}")
                  for f in oracle.check(was, before, base, report, mine, (), fuzz_docs.theme_fields(world))]
        found += fuzz_docs._arrived(was, before, mine, ours, report, step, seen,
                                    fuzz_docs.theme_values(world))
        found += _settled(google, path, step, seen)
        if found:
            return found
        ours, base = _file(path), _base(path, ident)
    return found


def _settled(google: Google, path: Path, step: int, seen: Counter[str]) -> list[Finding]:
    """The sync once more, on the real state: it must send the document nothing at all."""
    mark = len(google.calls)
    try:
        report = doc_sync.sync(path, None, False, None, True)
    except Exception as err:                           # noqa: BLE001
        return [oracle.finding("unsettled", "report",
                               f"step {step}: the second sync failed: {type(err).__name__}: {err}",
                               None, None)]
    sent = doc_offline.requests_sent(google.calls[mark:])
    if not sent:
        seen["settled"] += 1
        return []
    return [oracle.finding(
        "unsettled", "report",
        f"step {step}: a second sync still sends {sent} request(s) (its report says "
        f"{report['requests']}): {'; '.join(report['applied'][:3])}", None, None)]


def settled_read(world: doc_world.World, ident: str, ours: Ir, base: Ir) -> Ir:
    """What the document says before the sync, read as `doc_sync.settle` reads it: equations
    with the LaTeX the Markdown export gives them. Not `doc_world.settled_ir`, whose LaTeX is
    keyed to the first tab as None where `doc_ir.attach_latex` asks for its id, so it never
    attaches any - harmless in the in-memory campaign, where every side is blank alike, and a
    false `frozen_gone` here, where the file and the base carry the real LaTeX."""
    doc = world.read()
    ir = doc_sync.document_ir(doc, ident, ours, base)
    doc_ir.attach_latex(ir, doc_ir.latex_of(doc_ir.equation_spots(doc), doc_offline.markdown(world)))
    return ir


def _file(path: Path) -> Ir:
    """The canonical file as `docs sync` reads it."""
    return doc_sync.read_file(path)


def _base(path: Path, ident: str) -> Ir:
    base = doc_sync.load_local(path, ident)
    if base is None:
        raise RuntimeError(f"no base beside {path} after a sync")
    return base


def write_source(path: Path, ours: Ir, ident: str) -> None:
    """The source's edits, saved: the file, and every picture it names put beside it (a
    source that adds `<img src="media/x.png">` has the file; the in-memory driver needs none)."""
    for part in doc_ir.parts(ours):
        for block in part["blocks"]:
            for run in _runs(block):
                src = run.get("src", "")
                local = doc_sync.picture_file(path, src)
                if run.get("chip") == "image" and local is not None and not local.exists():
                    local.parent.mkdir(parents=True, exist_ok=True)
                    local.write_bytes(doc_offline.tiny_png(src))
    doc_sync.write_file(path, ours, ident)


def _runs(block: doc_ir.Block) -> list[doc_ir.Run]:
    out = list(block.get("runs", []))
    for row in block.get("rows", []):
        for cell in row:
            for inner in cell:
                out += _runs(inner)
    return out

