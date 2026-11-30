"""Try `docs push|sync|adopt` without a Google account: the real commands against the offline
Google (`doc_offline`), kept in a folder between runs.

    python tools/docs_offline.py push doc.html
    python tools/docs_offline.py edit doc.html --type " and more" [--block paragraph:intro]
    python tools/docs_offline.py sync doc.html [--dry-run]
    python tools/docs_offline.py show doc.html
    python tools/docs_offline.py adopt --doc <id> [doc.html]

`push`, `sync` and `adopt` are `beamer2slides docs ...` itself (`__main__.cmd_docs`), printing
what it prints; then the API round trips they cost, call by call. `edit` is a reader typing in
the document - words at the end of one block (`--block`, a key from the file; the last
paragraph by default) - and `show` prints the document as text. The offline Google lives in
`--state` (default `.b2s-offline/google.json` beside the file): one JSON file holding every
document, the base files and the pictures (`doc_offline.save`), so the commands work across
processes. A state file of another format (an older version's pickle) is refused, never read:
delete it to start afresh. Nothing here reaches Google, and no credentials are read.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .. import doc_ir
from . import doc_offline
from .doc_offline import Google

STATE = Path(".b2s-offline") / "google.json"


def _state(args: argparse.Namespace, file: Path | None) -> Path:
    given: object = args.state
    if isinstance(given, Path):
        return given
    return (file.parent if file is not None else Path(".")) / STATE


def _document(file: Path) -> str:
    named = doc_ir.from_html(file.read_text(encoding="utf-8")).get("document")
    if not named:
        raise SystemExit(f"{file} names no document: `push` it first")
    return named


def edit(google: Google, file: Path, words: str, block: str | None) -> str:
    """`words` typed at the end of the block `block` names (the last one of the first tab with
    words, where None), as a reader in the browser types them. Returns the block's key."""
    ident = _document(file)
    world = google.world(ident)
    doc = world.read()
    part = doc_ir.from_document(doc, None)
    doc_ir.apply_keys(part, doc_ir.named_ranges_of(doc, part.get("tab")))
    texts = [b for b in part["blocks"] if b["kind"] in doc_ir.TEXT_KINDS and b.get("span")]
    chosen = [b for b in texts if b.get("key") == block] if block else texts[-1:]
    if not chosen:
        raise SystemExit(f"no paragraph {block!r} in the document" if block else "the document has no paragraph")
    found = chosen[0]
    span = found.get("span") or []
    world.apply([{"insertText": {"text": words, "location": {"index": span[1] - 1}}}])
    return found.get("key", "(unkeyed)")


def show(google: Google, file: Path) -> str:
    """The document as text: each tab's blocks, a line each, with the key its anchor gives it."""
    ident = _document(file)
    doc = google.world(ident).read()
    lines = [f"# {doc.get('title', '')}  ({ident}, revision {doc.get('revisionId')})"]
    for tab in doc_ir.tabs_of(doc):
        tab_id = tab.get("tabProperties", {}).get("tabId")
        part = doc_ir.from_document(doc, tab_id)
        doc_ir.apply_keys(part, doc_ir.named_ranges_of(doc, part.get("tab")))
        lines.append(f"[tab {tab.get('tabProperties', {}).get('title') or tab_id}]")
        for b in part["blocks"]:
            words = (" | ".join(" / ".join(doc_ir.runs_text(inner.get("runs", [])) for inner in cell)
                                for row in b.get("rows", []) for cell in row)
                     if b["kind"] == "table" else doc_ir.runs_text(b.get("runs", [])))
            lines.append(f"  {b.get('key', '(no anchor)'):40} {b['kind']:9} {words}")
    return "\n".join(lines)


def main(argv: list[str] | None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--state", type=Path, help=f"where the offline Google is kept (default: {STATE} beside the file)")
    sub = ap.add_subparsers(dest="docs_command", required=True)
    d = sub.add_parser("push", help="create the document from the file and anchor its blocks")
    d.add_argument("file", type=Path)
    d.add_argument("--name")
    d.add_argument("--new-doc", action="store_true")
    d = sub.add_parser("adopt", help="write the canonical file for a document nobody pushed")
    d.add_argument("--doc", required=True)
    d.add_argument("file", type=Path, nargs="?")
    d.add_argument("--force", action="store_true")
    d = sub.add_parser("sync", help="merge file and document three ways, then rewrite the file")
    d.add_argument("file", type=Path)
    d.add_argument("--doc")
    d.add_argument("--dry-run", action="store_true")
    d.add_argument("--assume-base", choices=["document-wins", "source-wins"])
    d.add_argument("--no-backup", action="store_true")
    d = sub.add_parser("edit", help="type words into the document, as a reader would")
    d.add_argument("file", type=Path)
    d.add_argument("--type", required=True, dest="words")
    d.add_argument("--block", help="the key of the block to type at the end of (default: the last paragraph)")
    d = sub.add_parser("show", help="print the document as text")
    d.add_argument("file", type=Path)
    args = ap.parse_args(argv)
    command: str = args.docs_command
    file: Path | None = args.file
    state = _state(args, file)
    try:
        google = doc_offline.load(state)
    except ValueError as err:
        raise SystemExit(str(err)) from err
    if command == "show":
        if file is None:
            raise SystemExit("show: which file?")
        print(show(google, file))
        return 0
    if command == "edit":
        if file is None:
            raise SystemExit("edit: which file?")
        words: str = args.words
        block: str | None = args.block
        key = edit(google, file, words, block)
        doc_offline.save(google, state)
        print(f"typed {words!r} at the end of {key} (as a reader in the browser: no API call of ours)")
        return 0
    from ..__main__ import cmd_docs
    for name in ("name", "new_doc", "doc", "force", "dry_run", "assume_base", "no_backup"):
        if not hasattr(args, name):
            setattr(args, name, None)
    with doc_offline.offline(google):
        try:
            cmd_docs(args)
        finally:
            doc_offline.save(google, state)
            calls = google.calls
            print(f"{len(calls)} API round trip(s), {doc_offline.requests_sent(calls)} request(s) written:")
            print(doc_offline.describe(calls))
    return 0


if __name__ == "__main__":
    sys.exit(main(None))
