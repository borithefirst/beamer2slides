"""An offline Google for the Docs journeys: Docs and Drive clients over `doc_world.World`s.

`doc_sync.push`, `sync` and `adopt` are the commands a person runs, and until this module the
only things that ran them whole were the live tests, which need a Google account. The fuzz
campaign (`fuzz_docs`) drives `doc_merge` and `doc_world` through a re-implementation of the
command logic instead, so the half of `doc_sync` that is not planning - the base stored
Drive-first, the file rewritten from the document, the re-plan on a moved revision, the report
files, the comments, the backup, the picture staging - was covered only by small fakes.

Here the real commands run against clients that satisfy `google_types`' Protocols, installed
with `google_auth.use_services` (`offline`):

* **Docs**: `documents.get` answers `World.read()` - with `includeTabsContent`, or in the
  legacy shape without it (the first tab's body, lists, named ranges at the top) - and
  `documents.batchUpdate` applies through `World.apply`. A `doc_world.Refused` comes back as
  the 400 Google sends, and the whole batch is thrown out, as the world already does. Every
  write moves the revision (`World.revision`), and a `requiredRevisionId` that is not the
  document's latest is refused with a 400 naming the revision, which is what
  `doc_sync.moved_on` recognises. An empty batch is refused as Google refuses it.
* **Drive**: `files.create` with an HTML media body and the Docs mime type is the importer
  (`imported`): the file is read with `doc_ir.from_html` and a world built with
  `doc_world.build`, minus what the importer cannot carry (docs/google-docs.md, "What survives
  HTML -> Doc" and "The loop, end to end"): no named ranges (an `id` is not kept), lists with
  unspecified glyphs (an imported list cannot say whether it is numbered), Title and Subtitle as
  plain paragraphs, no `data-*` paragraph attribute (shading, space above and below, borders,
  page break, keep with next), no small caps, no mark turned *off*, `<code>` unstyled, a
  negative first-line indent dropped, a size rounded down to a whole point, a chip's span as its
  words, a table of contents as the empty `<p>` it is written as, and a picture only where its
  bytes came with it (`data:`) or a URL Google could fetch. The base file (create, get, update,
  `get_media`, `list` by appProperties), the rename, comments (none unless a test adds one), the
  HTML, Markdown and zip exports (`equation_latex`, the backup, `exported_pictures`), copies and
  deletes are modelled; `permissions`, `revisions` and `about` are not, and say so
  (`Unmodelled`) rather than answer.
* **Content**: picture URLs are served by `Google.fetch`, installed with
  `google_auth.use_fetcher`: what an import or the staging document stored, and for any other
  `http(s)` URL a small PNG made from the URL - the picture Google would have fetched when a
  reader inserted it from there.

Every round trip is logged in order (`Google.calls`: service, method, file, requests in a
batch), so a caller can count what a journey costs, and `Google.before` runs before each one,
which is how a test types in the document between a sync's read and its write.

What is *not* modelled is said where it would be reached (`Unmodelled`, an error naming the
call): `files.update` with media on a Google Doc (a re-import, which destroys every named range,
and which nothing here ever sends), a `targetRevisionId`, an import of `<section>` tabs, and any
export format past HTML, Markdown, plain text and zip.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import math
import re
import struct
import zipfile
import zlib
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Generic, Literal, TypeVar

from .. import doc_ir, doc_merge, drive_folder, google_auth
from ..doc_ir import Block, Ir, Run
from ..google_types import (About, AboutResource, Comment, CommentList, Comments, DocsBatchUpdateResponse,
                            DocsStructuralElement, Document, Documents, DriveFile, Empty, FileBody, FileList, Files,
                            MediaBody, Permission, Permissions, Request, Revision, RevisionList,
                            Revisions, docs_request_kind, part_json, typed_part)
from ..json_types import Json, JsonObject, JsonShapeError, as_array, as_int, as_object, as_objects, as_str
from . import doc_world
from .doc_world import Refused, World

if TYPE_CHECKING:
    from google.auth.credentials import Credentials
    from typing_extensions import Unpack

    from ..google_types import (CopyFile, CreateComment, CreateFile, CreatePermission, ExecuteOptions,
                                ExportFile, FileId, GetAbout, GetDocument, GetFile, GetRevision,
                                ListComments, ListFiles, ListRevisions, UpdateDocument, UpdateFile,
                                UpdateRevision)

T = TypeVar("T")

DOC_MIME = "application/vnd.google-apps.document"
HTML_MIME = "text/html"
#: Where the content an import or a staging document stored is served from (`Google.fetch`).
CONTENT_URL = "https://lh3.offline.invalid/docs/content/"
#: The fields a Drive answer carries when `fields=` names none (Drive's own default).
DEFAULT_FIELDS = frozenset({"kind", "id", "name", "mimeType"})

Service = Literal["docs", "drive", "content"]


class Unmodelled(RuntimeError):
    """A call the offline Google does not model: said, never answered with a guess."""

    def __init__(self, call: str, why: str) -> None:
        super().__init__(f"the offline Google does not model {call}: {why}")
        self.call = call


def http_error(status: int, reason: str, message: str) -> Exception:
    """A refusal shaped like Google's, through `gapi` (the class the library catches)."""
    from ..gapi import HttpError

    body = json.dumps({"error": {"code": status, "message": message, "status": reason}}).encode()
    return HttpError(SimpleNamespace(status=status, reason=reason), body)


@dataclass(frozen=True, kw_only=True)
class Call:
    """One round trip: which service, which method, on which file, and for a batch how many
    requests it carried (0 for anything else)."""
    service: Service
    method: str
    file: str | None
    requests: int


@dataclass(kw_only=True)
class Entry:
    """One Drive file. Mutable: Drive's metadata changes in place, as Drive's does.

    A Google Doc holds its `world`; any other file its `content`. `spaces` is Drive's: `drive`,
    or `appDataFolder` for a file in the app's hidden space."""
    id: str
    name: str
    mime: str
    parents: list[str]
    app_properties: dict[str, str]
    trashed: bool
    spaces: list[str]
    content: bytes | None
    world: World | None
    comments: list[Comment]


class Google:
    """Drive's files, the documents they hold, the content their pictures are served from, and
    the log of every call made to them."""

    def __init__(self) -> None:
        self.files: dict[str, Entry] = {}
        self.contents: dict[str, bytes] = {}
        self.calls: list[Call] = []
        self.before: Callable[[Call], None] | None = None
        self._ids = 0

    # -- what a test or a tool sets up

    def fresh(self, prefix: str) -> str:
        self._ids += 1
        return f"{prefix}{self._ids:05d}"

    def add_document(self, world: World, name: str) -> str:
        """A Google Doc somebody wrote in the browser, which nothing of ours made: its id."""
        ident = self.fresh("offdoc")
        world.title = name
        self.files[ident] = Entry(id=ident, name=name, mime=DOC_MIME, parents=[], app_properties={},
                                  trashed=False, spaces=["drive"], content=None, world=world,
                                  comments=[])
        return ident

    def world(self, ident: str) -> World:
        """The document `ident` holds (a KeyError names a file that is no Google Doc)."""
        entry = self.files.get(ident)
        if entry is None or entry.world is None:
            raise KeyError(f"no Google Doc {ident} in the offline Drive")
        return entry.world

    def documents(self) -> dict[str, World]:
        """Every Google Doc, by id."""
        return {ident: e.world for ident, e in self.files.items() if e.world is not None}

    def comment(self, ident: str, content: str, quoted: str) -> None:
        """An open comment a reader left on `ident`, hanging on the words `quoted`."""
        entry = self._entry(ident, "comments.create")
        entry.comments.append({"id": self.fresh("c"), "content": content, "resolved": False,
                               "author": {"displayName": "A reader"},
                               "quotedFileContent": {"value": quoted}, "replies": []})

    def count(self, service: Service | None, method: str | None) -> int:
        """How many calls of `service` / `method` the log holds (None: any)."""
        return sum(1 for c in self.calls
                   if (service is None or c.service == service) and (method is None or c.method == method))

    # -- the round trip every call is

    def call(self, service: Service, method: str, file: str | None, requests: int,
             run: Callable[[], T]) -> Request[T]:
        """A call that is made when it is executed, logged then, after `before` has run."""
        return _Call(self, Call(service=service, method=method, file=file, requests=requests), run)

    def _entry(self, ident: str, call: str) -> Entry:
        entry = self.files.get(ident)
        if entry is None:
            raise http_error(404, "notFound", f"File not found: {ident}.")
        return entry

    # -- content

    def store(self, data: bytes) -> str:
        """A URL `fetch` serves `data` from: a picture's `contentUri` after an import."""
        url = CONTENT_URL + hashlib.sha1(data).hexdigest()[:16] + "/" + self.fresh("u")
        self.contents[url] = data
        return url

    def fetch(self, url: str) -> bytes:
        """The bytes behind a picture URL: what an import stored, else the picture Google
        fetched for an insert from an `http(s)` URL (made from the URL, so always the same)."""
        self.calls.append(Call(service="content", method="download", file=None, requests=0))
        if url in self.contents:
            return self.contents[url]
        if re.match(r"^https?://", url):
            return tiny_png(url)
        raise PermissionError(f"the offline Google serves no content at {url!r}")

    # -- Drive's HTML importer

    def imported(self, html: str, name: str) -> World:
        """A document as Drive's HTML import builds it from `html` (the module's docstring
        lists what it leaves out)."""
        ir = doc_ir.from_html(html)
        if ir.get("tabs"):
            raise Unmodelled("files.create (an HTML import of <section> tabs)",
                             "the importer makes one tab of what it is given, and how sections "
                             "unwrap into it was never measured")
        part: Ir = {"blocks": self._imported_blocks(ir["blocks"])}
        return doc_world.build([part], title=name)

    def _imported_blocks(self, blocks: Sequence[Block]) -> list[Block]:
        out: list[Block] = []
        list_id: str | None = None
        ordered: bool | None = None
        for block in blocks:
            made = self._imported_block(block)
            if made["kind"] == "item":
                # One list per <ul>/<ol>, as the importer makes them. The IR says where one
                # ends only by a block that is no item, or by the other kind of list: two
                # lists of one kind with nothing between them read as one here.
                if list_id is None or block.get("ordered") != ordered:
                    list_id = self.fresh("kix.imported")
                ordered = block.get("ordered")
                made["list"] = list_id
            else:
                list_id = None
            out.append(made)
        return out

    def _imported_block(self, block: Block) -> Block:
        kind = block["kind"]
        if kind == "table":
            return {"kind": "table",
                    "rows": [[self._imported_blocks(cell) for cell in row] for row in block.get("rows", [])]}
        if kind == "toc":
            # `<p class="b2s-toc">` is an empty paragraph to the importer: no HTML makes a TOC.
            return {"kind": "paragraph", "runs": []}
        made: Block = {"kind": "paragraph" if kind in ("title", "subtitle") else kind}
        if kind in ("heading", "item") and (level := block.get("level")) is not None:
            made["level"] = level
        if (align := block.get("align")) is not None:
            made["align"] = align
        for measure in doc_ir.MEASURES:
            value = doc_ir.measure_of(block, measure)
            if value is not None and measure not in doc_merge.UNIMPORTABLE:
                doc_ir.set_measure(made, measure, value)
        made["runs"] = [run for each in block.get("runs", []) if (run := self._imported_run(each)) is not None]
        return made

    def _imported_run(self, run: Run) -> Run | None:
        chip = run.get("chip")
        if chip == "image":
            src = run.get("src", "")
            if src.startswith("data:"):
                uri = self.store(data_bytes(src))
            elif re.match(r"^https?://", src):
                uri = src
            else:
                return None      # a path the importer cannot reach: no picture at all
            picture: Run = {"chip": "image", "text": "", "uri": uri}
            if alt := run.get("alt"):
                picture["alt"] = alt
            if size := run.get("size"):
                picture["size"] = [round(side * doc_ir.PT_PER_PX) for side in size]
            return picture
        text = run.get("text", "")
        if not text:
            return None
        out: Run = {"text": text}
        if run.get("bold") is True:
            out["bold"] = True
        if run.get("italic") is True:
            out["italic"] = True
        if run.get("underline") is True:
            out["underline"] = True
        if run.get("strike") is True:
            out["strike"] = True
        if (script := run.get("script")) in ("super", "sub"):
            out["script"] = "super" if script == "super" else "sub"
        if font := run.get("font"):
            out["font"] = font
        if (fontsize := run.get("fontsize")) is not None:
            out["fontsize"] = float(math.floor(fontsize))    # measured: 7.5pt imports as 7pt
        if color := run.get("color"):
            out["color"] = color
        if highlight := run.get("highlight"):
            out["highlight"] = highlight
        if link := run.get("link"):
            out["link"] = link
        return out

    # -- Drive's exports

    def export(self, ident: str, mime: str) -> bytes:
        entry = self._entry(ident, "files.export")
        world = entry.world
        if world is None:
            raise http_error(403, "fileNotExportable", "Export only supports Docs Editors files.")
        if mime == "text/markdown":
            return markdown(world).encode("utf-8")
        if mime == "text/plain":
            ir = _document_ir(world, ident)
            return "\n".join(doc_merge.block_text(b) for part in doc_ir.parts(ir)
                             for b in part["blocks"]).encode("utf-8")
        if mime == HTML_MIME:
            return doc_ir.to_html(_document_ir(world, ident)).encode("utf-8")
        if mime == "application/zip":
            return self._zip(world, ident)
        raise Unmodelled(f"files.export to {mime}", "only HTML, Markdown, plain text and zip are")

    def _zip(self, world: World, ident: str) -> bytes:
        """Drive's zip export: one HTML page of every tab, its `<img>` tags in document order
        with their CSS sizes, and the pictures under `images/` (docs/google-docs.md)."""
        from ..doc_sync import _pictures
        ir = _document_ir(world, ident)
        out = io.BytesIO()
        tags: list[str] = []
        with zipfile.ZipFile(out, "w") as archive:
            for n, run in enumerate(_pictures(ir)):
                name = f"images/image{n + 1}.png"
                uri = run.get("uri", "")
                archive.writestr(name, self.contents.get(uri) or tiny_png(uri))
                size = run.get("size")
                style = f' style="width: {size[0]}px; height: {size[1]}px"' if size else ""
                tags.append(f'<img src="{name}"{style}>')
            archive.writestr("document.html", "<html><body>" + "".join(f"<p>{t}</p>" for t in tags)
                             + "</body></html>")
        return out.getvalue()


class _Call(Generic[T]):
    """A call before `.execute()` makes it."""

    def __init__(self, google: Google, call: Call, run: Callable[[], T]) -> None:
        self.google, self.said, self.run = google, call, run

    def execute(self, **options: Unpack[ExecuteOptions]) -> T:
        """(`options`: the connection `gapi.patient_http` may hand a real request; none here.)"""
        if (before := self.google.before) is not None:
            before(self.said)
        self.google.calls.append(self.said)
        return self.run()


def _document_ir(world: World, ident: str) -> Ir:
    from ..doc_sync import document_ir
    return document_ir(world.read(), ident, None, None)


def data_bytes(uri: str) -> bytes:
    """The bytes a `data:` URI carries."""
    head, _, payload = uri.partition(",")
    if head.endswith(";base64"):
        try:
            return base64.b64decode(payload)
        except binascii.Error as err:
            raise ValueError(f"a data: URI that is no base64: {uri[:40]!r}") from err
    from urllib.parse import unquote_to_bytes
    return unquote_to_bytes(payload)


def tiny_png(seed: str) -> bytes:
    """A 2 x 2 PNG whose colour comes from `seed`: the same seed, the same bytes."""
    rgb = hashlib.sha1(seed.encode("utf-8")).digest()[:3]
    raw = b"".join(b"\x00" + rgb * 2 for _ in range(2))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- the Markdown export

def markdown(world: World) -> str:
    """The document as Drive's Markdown export writes it, as far as `doc_ir.latex_of` reads it:
    a paragraph a line, a heading's hashes, an item's star, a table's bars, `_`, `*` and a
    backslash escaped, an equation as `$...$` (`$$...$$` alone on its line), and each tab
    under a `# **Title**` once there is more than one (docs/google-docs.md, "Equations")."""
    doc = world.read()
    latex = world.latex()
    tabs = doc_ir.tabs_of(doc)
    lines: list[str] = []
    for tab in tabs:
        props = tab.get("tabProperties", {})
        tab_id = props.get("tabId")
        keyed = tab_id
        if len(tabs) > 1:
            lines.append(f"# **{props.get('title', '')}**")
        content = tab.get("documentTab", {}).get("body", {}).get("content", [])
        lines += _markdown_content(content, keyed, latex)
    return "\n\n".join(lines) + "\n"


def _markdown_content(content: Sequence[DocsStructuralElement], tab: str | None,
                      latex: Mapping[tuple[str | None, int], str]) -> list[str]:
    out: list[str] = []
    for element in content:
        if (paragraph := element.get("paragraph")) is not None:
            elements = paragraph.get("elements", [])
            alone = len([e for e in elements if e.get("textRun", {}).get("content", "").strip("\n")
                         or "textRun" not in e]) == 1
            words: list[str] = []
            for el in elements:
                if (run := el.get("textRun")) is not None:
                    text = run.get("content", "").rstrip("\n")
                    words.append(text.replace("\\", "\\\\").replace("_", "\\_").replace("*", "\\*"))
                elif "equation" in el:
                    said = latex.get((tab, el.get("startIndex", 0)), "")
                    words.append(f"$${said}$$" if alone else f"${said}$")
                elif (person := el.get("person")) is not None:
                    words.append(person.get("personProperties", {}).get("name", ""))
                elif (date := el.get("dateElement")) is not None:
                    words.append(date.get("dateElementProperties", {}).get("displayText", ""))
            line = "".join(words)
            style = paragraph.get("paragraphStyle", {}).get("namedStyleType", "NORMAL_TEXT")
            if (level := doc_ir.HEADINGS.get(style)) is not None:
                line = "#" * level + " " + line
            elif (bullet := paragraph.get("bullet")) is not None:
                line = "  " * bullet.get("nestingLevel", 0) + "* " + line
            if line:
                out.append(line)
        if (table := element.get("table")) is not None:
            rows: list[str] = []
            for n, row in enumerate(table.get("tableRows", [])):
                cells = [" ".join(_markdown_content(cell.get("content", []), tab, latex))
                         for cell in row.get("tableCells", [])]
                rows.append("| " + " | ".join(cells) + " |")
                if n == 0:
                    rows.append("|" + " --- |" * len(cells))
            out.append("\n".join(rows))
    return out


# ---------------------------------------------------------------- Drive answers

def _wanted(fields: str | None) -> frozenset[str]:
    """The top-level names a `fields=` mask asks for (Drive's default where it asks for none)."""
    if fields is None:
        return DEFAULT_FIELDS
    names: list[str] = []
    depth, word = 0, ""
    for char in fields + ",":
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            names.append(word.strip().split("/")[0])
            word = ""
            continue
        if depth == 0 and char not in "()":
            word += char
    return frozenset(n for n in names if n)


def _inner(fields: str | None, name: str) -> str | None:
    """What a mask asks of `name`'s items: `files(id,name)` -> `id,name`."""
    if fields is None:
        return None
    found = re.search(re.escape(name) + r"\(([^()]*)\)", fields)
    return found.group(1) if found else None


def _answer(entry: Entry, fields: str | None) -> DriveFile:
    wanted = _wanted(fields)
    every = "*" in wanted
    out: DriveFile = {}
    if every or "id" in wanted:
        out["id"] = entry.id
    if every or "name" in wanted:
        out["name"] = entry.name
    if every or "mimeType" in wanted:
        out["mimeType"] = entry.mime
    if (every or "parents" in wanted) and entry.parents:
        out["parents"] = list(entry.parents)
    if (every or "appProperties" in wanted) and entry.app_properties:
        out["appProperties"] = dict(entry.app_properties)
    if every or "trashed" in wanted:
        out["trashed"] = entry.trashed
    if every or "spaces" in wanted:
        out["spaces"] = list(entry.spaces)
    if (every or "size" in wanted) and entry.content is not None:
        out["size"] = str(len(entry.content))
    return out


def _media(media: MediaBody) -> tuple[str, bytes]:
    return media.mimetype(), media.getbytes(0, media.size())


def _apply_body(entry: Entry, body: FileBody, call: str) -> None:
    if "parents" in body:
        raise Unmodelled(f"{call} with parents in the body",
                         "Drive refuses it (parents are moved with addParents/removeParents)")
    if (name := body.get("name")) is not None:
        entry.name = name
        if entry.world is not None:
            entry.world.title = name      # a Google Doc's title is its Drive name
    for key, value in (body.get("appProperties") or {}).items():
        if value is None:
            entry.app_properties.pop(key, None)
        else:
            entry.app_properties[key] = value
    if (trashed := body.get("trashed")) is not None:
        entry.trashed = trashed


_CLAUSE = re.compile(
    r"\s*(?:appProperties\s+has\s+\{\s*key\s*=\s*'(?P<key>[^']*)'\s+and\s+value\s*=\s*'(?P<value>[^']*)'\s*\}"
    r"|mimeType\s*=\s*'(?P<mime>[^']*)'|name\s*=\s*'(?P<name>[^']*)'|trashed\s*=\s*(?P<trashed>true|false)"
    r"|'(?P<parent>[^']*)'\s+in\s+parents)\s*")


def _has_property(key: str, value: str) -> Callable[[Entry], bool]:
    return lambda e: e.app_properties.get(key) == value


def _is(read: Callable[[Entry], object], value: object) -> Callable[[Entry], bool]:
    return lambda e: read(e) == value


def _in_parents(parent: str) -> Callable[[Entry], bool]:
    return lambda e: parent in e.parents


def _matcher(q: str) -> Callable[[Entry], bool]:
    """A `files.list` query, as far as this package writes them: clauses joined by `and`."""
    tests: list[Callable[[Entry], bool]] = []
    at = 0
    while at < len(q):
        found = _CLAUSE.match(q, at)
        if found is None:
            raise Unmodelled(f"files.list q={q!r}", f"the clause at {q[at:at + 30]!r} is not modelled")
        if (key := found.group("key")) is not None:
            tests.append(_has_property(key, found.group("value")))
        elif (mime := found.group("mime")) is not None:
            tests.append(_is(lambda e: e.mime, mime))
        elif (name := found.group("name")) is not None:
            tests.append(_is(lambda e: e.name, name))
        elif (trashed := found.group("trashed")) is not None:
            tests.append(_is(lambda e: e.trashed, trashed == "true"))
        elif (parent := found.group("parent")) is not None:
            tests.append(_in_parents(parent))
        at = found.end()
        joined = re.match(r"and\b", q[at:])
        if joined is not None:
            at += joined.end()
        elif at < len(q):
            raise Unmodelled(f"files.list q={q!r}", "only clauses joined by `and` are modelled")
    return lambda e: all(t(e) for t in tests)


# ---------------------------------------------------------------- the clients

class OfflineFiles:
    """`drive.files()`."""

    def __init__(self, google: Google) -> None:
        self.google = google

    def list(self, **kw: Unpack[ListFiles]) -> Request[FileList]:
        google = self.google
        q, space, fields = kw.get("q", ""), kw.get("spaces", "drive"), kw.get("fields")
        size = kw.get("pageSize", 100)

        def run() -> FileList:
            matches = _matcher(q)
            found = [e for e in google.files.values() if space in e.spaces and matches(e)]
            return {"files": [_answer(e, _inner(fields, "files")) for e in found[:size]]}
        return google.call("drive", "files.list", None, 0, run)

    def get(self, **kw: Unpack[GetFile]) -> Request[DriveFile]:
        google, ident, fields = self.google, kw["fileId"], kw.get("fields")
        return google.call("drive", "files.get", ident, 0,
                           lambda: _answer(google._entry(ident, "files.get"), fields))

    def create(self, **kw: Unpack[CreateFile]) -> Request[DriveFile]:
        google, body, fields = self.google, kw["body"], kw.get("fields")
        media = kw.get("media_body")

        def run() -> DriveFile:
            mime = body.get("mimeType", "application/octet-stream")
            parents = list(body.get("parents", []))
            hidden = drive_folder.APPDATA in parents
            ident = google.fresh("offdoc" if mime == DOC_MIME else "offfile")
            name = body.get("name", "Untitled")
            world: World | None = None
            content: bytes | None = None
            if mime == DOC_MIME:
                if media is None:
                    world = World(name)
                else:
                    kind, data = _media(media)
                    if kind != HTML_MIME:
                        raise Unmodelled(f"files.create of a Google Doc from {kind}",
                                         "only the HTML importer is modelled")
                    world = google.imported(data.decode("utf-8"), name)
            elif media is not None:
                content = _media(media)[1]
            entry = Entry(id=ident, name=name, mime=mime, parents=[p for p in parents if p != drive_folder.APPDATA],
                          app_properties={}, trashed=False,
                          spaces=["appDataFolder"] if hidden else ["drive"], content=content, world=world,
                          comments=[])
            _apply_body(entry, _without_parents(body), "files.create")
            google.files[ident] = entry
            return _answer(entry, fields)
        return google.call("drive", "files.create", None, 0, run)

    def update(self, **kw: Unpack[UpdateFile]) -> Request[DriveFile]:
        google, ident, fields = self.google, kw["fileId"], kw.get("fields")
        body: FileBody = kw.get("body", {})
        media = kw.get("media_body")

        def run() -> DriveFile:
            entry = google._entry(ident, "files.update")
            if media is not None:
                if entry.world is not None:
                    raise Unmodelled("files.update with media on a Google Doc",
                                     "a re-import, which destroys every named range")
                entry.content = _media(media)[1]
            _apply_body(entry, body, "files.update")
            return _answer(entry, fields)
        return google.call("drive", "files.update", ident, 0, run)

    def copy(self, **kw: Unpack[CopyFile]) -> Request[DriveFile]:
        google, ident, fields = self.google, kw["fileId"], kw.get("fields")
        body: FileBody = kw.get("body", {})

        def run() -> DriveFile:
            entry = google._entry(ident, "files.copy")
            made = google.fresh("offdoc" if entry.world is not None else "offfile")
            # appProperties are not carried over: a copy is a file of its own (unmeasured).
            out = Entry(id=made, name=f"Copy of {entry.name}", mime=entry.mime,
                        parents=list(body.get("parents", entry.parents)), app_properties={},
                        trashed=False, spaces=list(entry.spaces), content=entry.content,
                        world=entry.world.copied() if entry.world is not None else None, comments=[])
            if out.world is not None:
                out.world.title = out.name
            _apply_body(out, _without_parents(body), "files.copy")
            google.files[made] = out
            return _answer(out, fields)
        return google.call("drive", "files.copy", ident, 0, run)

    def delete(self, **kw: Unpack[FileId]) -> Request[Empty]:
        google, ident = self.google, kw["fileId"]

        def run() -> Empty:
            google._entry(ident, "files.delete")
            del google.files[ident]
            return {}
        return google.call("drive", "files.delete", ident, 0, run)

    def get_media(self, **kw: Unpack[FileId]) -> Request[bytes]:
        google, ident = self.google, kw["fileId"]

        def run() -> bytes:
            entry = google._entry(ident, "files.get_media")
            if entry.content is None:
                raise http_error(403, "fileNotDownloadable",
                                 "Only files with binary content can be downloaded. Use Export with "
                                 "Docs Editors files.")
            return entry.content
        return google.call("drive", "files.get_media", ident, 0, run)

    def export(self, **kw: Unpack[ExportFile]) -> Request[bytes]:
        google, ident, mime = self.google, kw["fileId"], kw["mimeType"]
        return google.call("drive", "files.export", ident, 0, lambda: google.export(ident, mime))

    def export_media(self, **kw: Unpack[ExportFile]) -> Request[bytes]:
        google, ident, mime = self.google, kw["fileId"], kw["mimeType"]
        return google.call("drive", "files.export", ident, 0, lambda: google.export(ident, mime))


def _without_parents(body: FileBody) -> FileBody:
    out: FileBody = {}
    if (name := body.get("name")) is not None:
        out["name"] = name
    if (props := body.get("appProperties")) is not None:
        out["appProperties"] = props
    if (trashed := body.get("trashed")) is not None:
        out["trashed"] = trashed
    return out


class OfflineComments:
    """`drive.comments()`: what readers left, none unless a test adds one (`Google.comment`)."""

    def __init__(self, google: Google) -> None:
        self.google = google

    def list(self, **kw: Unpack[ListComments]) -> Request[CommentList]:
        google, ident = self.google, kw["fileId"]
        return google.call("drive", "comments.list", ident, 0,
                           lambda: {"comments": list(google._entry(ident, "comments.list").comments)})

    def create(self, **kw: Unpack[CreateComment]) -> Request[Comment]:
        google, ident, content = self.google, kw["fileId"], kw["body"]["content"]

        def run() -> Comment:
            google.comment(ident, content, "")
            return google._entry(ident, "comments.create").comments[-1]
        return google.call("drive", "comments.create", ident, 0, run)


class OfflinePermissions:
    def create(self, **kw: Unpack[CreatePermission]) -> Request[Permission]:
        raise Unmodelled("permissions.create", "no link is ever shared, and nothing of the Docs journeys asks")


class OfflineRevisions:
    def list(self, **kw: Unpack[ListRevisions]) -> Request[RevisionList]:
        raise Unmodelled("revisions.list", "the Docs journeys read a document's revision from documents.get")

    def get(self, **kw: Unpack[GetRevision]) -> Request[Revision]:
        raise Unmodelled("revisions.get", "the Docs journeys read a document's revision from documents.get")

    def update(self, **kw: Unpack[UpdateRevision]) -> Request[Revision]:
        raise Unmodelled("revisions.update", "nothing of the Docs journeys keeps a revision")


class OfflineAbout:
    def get(self, **kw: Unpack[GetAbout]) -> Request[About]:
        raise Unmodelled("about.get", "the Docs journeys never ask who the user is")


class OfflineDrive:
    """A Drive v3 client over `google`."""

    def __init__(self, google: Google) -> None:
        self.google = google

    def files(self) -> Files:
        return OfflineFiles(self.google)

    def permissions(self) -> Permissions:
        return OfflinePermissions()

    def comments(self) -> Comments:
        return OfflineComments(self.google)

    def revisions(self) -> Revisions:
        return OfflineRevisions()

    def about(self) -> AboutResource:
        return OfflineAbout()


class OfflineDocuments:
    """`docs.documents()`."""

    def __init__(self, google: Google) -> None:
        self.google = google

    def get(self, **kw: Unpack[GetDocument]) -> Request[Document]:
        google, ident = self.google, kw["documentId"]
        tabs = kw.get("includeTabsContent", False)

        def run() -> Document:
            world = _world_of(google, ident)
            read = world.read()
            read["documentId"] = ident
            return read if tabs else legacy(read)
        return google.call("docs", "documents.get", ident, 0, run)

    def batchUpdate(self, **kw: Unpack[UpdateDocument]) -> Request[DocsBatchUpdateResponse]:
        google, ident, body = self.google, kw["documentId"], kw["body"]
        requests = list(body["requests"])

        def run() -> DocsBatchUpdateResponse:
            world = _world_of(google, ident)
            control = body.get("writeControl") or {}
            if "targetRevisionId" in control:
                raise Unmodelled("documents.batchUpdate with targetRevisionId",
                                 "Docs' own merge of a write planned against an old revision")
            now = f"r{world.revision}"
            if (required := control.get("requiredRevisionId")) is not None and required != now:
                raise http_error(400, "FAILED_PRECONDITION",
                                 f"The required revision ID {required} does not match the latest "
                                 f"revision ID {now}.")
            if not requests:
                raise http_error(400, "INVALID_ARGUMENT", "Must specify at least one request.")
            try:
                answer = world.apply(requests)
            except Refused as refused:
                at = next((n for n, r in enumerate(requests) if r is refused.request), 0)
                kind = docs_request_kind(requests[at]) if at < len(requests) else "?"
                raise http_error(400, "INVALID_ARGUMENT",
                                 f"Invalid requests[{at}].{kind}: {refused.why}") from refused
            answer["documentId"] = ident
            answer["writeControl"] = {"requiredRevisionId": f"r{world.revision}"}
            return answer
        return google.call("docs", "documents.batchUpdate", ident, len(requests), run)


def _world_of(google: Google, ident: str) -> World:
    entry = google.files.get(ident)
    if entry is None or entry.world is None:
        raise http_error(404, "NOT_FOUND", "Requested entity was not found.")
    return entry.world


def legacy(read: Document) -> Document:
    """`documents.get` without `includeTabsContent`: the first tab's content at the top, no
    `tabs` at all (measured, docs/google-docs.md "Document tabs")."""
    out: Document = {}
    for key in ("documentId", "title", "revisionId"):
        if key == "documentId" and "documentId" in read:
            out["documentId"] = read["documentId"]
        elif key == "title" and "title" in read:
            out["title"] = read["title"]
        elif key == "revisionId" and "revisionId" in read:
            out["revisionId"] = read["revisionId"]
    tabs = read.get("tabs", [])
    if tabs:
        first = tabs[0].get("documentTab", {})
        if "body" in first:
            out["body"] = first["body"]
        if "lists" in first:
            out["lists"] = first["lists"]
        if "namedRanges" in first:
            out["namedRanges"] = first["namedRanges"]
        if "inlineObjects" in first:
            out["inlineObjects"] = first["inlineObjects"]
        if "namedStyles" in first:
            out["namedStyles"] = first["namedStyles"]
    return out


class OfflineDocs:
    """A Docs v1 client over `google`."""

    def __init__(self, google: Google) -> None:
        self.google = google

    def documents(self) -> Documents:
        return OfflineDocuments(self.google)


# ---------------------------------------------------------------- installing it

@contextmanager
def offline(google: Google) -> Generator[Google, None, None]:
    """The Docs journeys against `google` for the length of the block: its clients installed
    (`google_auth.use_services`), credentials that are nobody's (no token is read, no browser
    opens), its content as the fetcher, new files in Drive's root (`--drive-folder none`) and
    hidden storage off. Nested `drive_folder.use_hidden` / `use_folder` blocks still decide."""
    from google.auth.credentials import AnonymousCredentials

    creds = AnonymousCredentials()

    def nobody() -> Credentials:
        return creds

    with ExitStack() as stack:
        stack.enter_context(google_auth.use_provider(nobody))
        stack.enter_context(google_auth.use_services({"docs": OfflineDocs(google),
                                                      "drive": OfflineDrive(google)}))
        stack.enter_context(google_auth.use_fetcher(google.fetch))
        stack.enter_context(drive_folder.use_folder(drive_folder.NONE))
        stack.enter_context(drive_folder.use_hidden("off"))
        yield google


# ---------------------------------------------------------------- keeping it between processes

#: What a saved offline Google says it is: `load` reads this format and this version only.
STATE_FORMAT = "beamer2slides offline Google"
STATE_VERSION = 1


def save(google: Google, path: Path) -> None:
    """The whole offline Google in one JSON file (`google_json`), the log and the hook left
    out, written whole: a run killed while writing leaves the last state as it was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".writing")
    # ASCII: a document may hold half an astral character (`doc_world.utf16_units`), which
    # only an escape can say.
    tmp.write_text(json.dumps(google_json(google), ensure_ascii=True), encoding="ascii")
    tmp.replace(path)


def load(path: Path) -> Google:
    """What `save` wrote, or an empty Google where nothing was saved yet. A file of another
    format - an older version's, a pickle the tool used to keep - is refused, never guessed at:
    a ValueError saying to start a fresh offline state."""
    if not path.exists():
        return Google()
    try:
        return parse_google(json.loads(path.read_bytes().decode("utf-8")), str(path))
    except ValueError as err:       # (JSONDecodeError, UnicodeDecodeError, JsonShapeError)
        raise ValueError(
            f"{path} holds no offline Google this version can read ({err}). It may be an older "
            f"version's state (the tool once kept a pickle, which is never read): delete it to "
            f"start a fresh offline state.") from err


def google_json(google: Google) -> JsonObject:
    """Drive's files, their documents and the content served, as JSON `parse_google` reads
    back into an equal Google: everything but the call log and the `before` hook."""
    files: JsonObject = {ident: _entry_json(entry) for ident, entry in google.files.items()}
    contents: JsonObject = {url: _b64(data) for url, data in google.contents.items()}
    return {"format": STATE_FORMAT, "version": STATE_VERSION, "ids": google._ids,
            "files": files, "contents": contents}


def _entry_json(entry: Entry) -> JsonObject:
    parents: list[Json] = list(entry.parents)
    spaces: list[Json] = list(entry.spaces)
    props: JsonObject = dict(entry.app_properties)
    comments: list[Json] = [part_json(c, f"a comment on {entry.id}") for c in entry.comments]
    return {"id": entry.id, "name": entry.name, "mime": entry.mime, "parents": parents,
            "app_properties": props, "trashed": entry.trashed, "spaces": spaces,
            "content": None if entry.content is None else _b64(entry.content),
            "world": None if entry.world is None else doc_world.world_json(entry.world),
            "comments": comments}


def parse_google(value: Json, where: str) -> Google:
    """What `google_json` wrote, or `JsonShapeError` naming the first value of another shape
    (another format or version is one)."""
    obj = as_object(value, where)
    said = obj.get("format"), obj.get("version")
    if said != (STATE_FORMAT, STATE_VERSION):
        raise JsonShapeError(f"{where}: format {said[0]!r} version {said[1]!r}, where "
                             f"{STATE_FORMAT!r} version {STATE_VERSION} was expected")
    google = Google()
    google._ids = as_int(obj.get("ids"), f"{where}.ids")
    for ident, entry in as_object(obj.get("files"), f"{where}.files").items():
        google.files[ident] = _parse_entry(entry, f"{where}.files.{ident}")
    for url, data in as_object(obj.get("contents"), f"{where}.contents").items():
        google.contents[url] = _unb64(data, f"{where}.contents[{url!r}]")
    return google


def _parse_entry(value: Json, where: str) -> Entry:
    obj = as_object(value, where)

    def strs(key: str) -> list[str]:
        return [as_str(v, f"{where}.{key}[{n}]") for n, v in enumerate(as_array(obj.get(key), f"{where}.{key}"))]

    trashed = obj.get("trashed")
    if not isinstance(trashed, bool):
        raise JsonShapeError(f"{where}.trashed: true or false was expected, found {trashed!r}")
    content, world = obj.get("content"), obj.get("world")
    return Entry(id=as_str(obj.get("id"), f"{where}.id"), name=as_str(obj.get("name"), f"{where}.name"),
                 mime=as_str(obj.get("mime"), f"{where}.mime"), parents=strs("parents"),
                 app_properties={k: as_str(v, f"{where}.app_properties.{k}") for k, v in
                                 as_object(obj.get("app_properties"), f"{where}.app_properties").items()},
                 trashed=trashed, spaces=strs("spaces"),
                 content=None if content is None else _unb64(content, f"{where}.content"),
                 world=None if world is None else doc_world.parse_world(world, f"{where}.world"),
                 comments=[typed_part(c, Comment, f"{where}.comments[{n}]")
                           for n, c in enumerate(as_objects(obj.get("comments"), f"{where}.comments"))])


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(value: Json, where: str) -> bytes:
    try:
        return base64.b64decode(as_str(value, where), validate=True)
    except binascii.Error as err:
        raise JsonShapeError(f"{where}: no base64 ({err})") from err


def requests_sent(calls: Sequence[Call]) -> int:
    """How many requests the batches of `calls` carried."""
    return sum(c.requests for c in calls)


def describe(calls: Sequence[Call]) -> str:
    """The calls, one a line: what a journey cost in round trips."""
    return "\n".join(f"  {n + 1:3d}. {c.service} {c.method}"
                     + (f" ({c.requests} request{'s' if c.requests != 1 else ''})" if c.method.endswith("batchUpdate") else "")
                     for n, c in enumerate(calls))

