"""Form fields drawn into their pages as a printed page shows them (`as_printed`, `pdf.Document`).

PDFium draws a widget annotation only through a form-fill environment (FPDF_FFLDraw), which no
backend starts, and the pure reader draws no annotation: a widget is in no page object and in no
render. An `animate` animation (animateinline) lives only in widgets: its frames hidden (/F 2), its
poster frame a printed widget (/F 4) at the same /Rect, the player's buttons screen-only (/F 0).
Its page read as title and sentence, the animation gone without a word (packages-5, m8_animate:
18 widgets, the page's render blank where pdftoppm drew the disc and the buttons).

`pdf.Document` opens such a file rewritten (`pure.document.write_changed`): each widget a screen and
paper both show (Print set, Hidden and NoView not) drawn after the page's own content, its normal
appearance placed on its /Rect as ISO 32000-1 12.5.5 says (PDFium's FPDFPage_Flatten(FLAT_PRINT)
draws the same), and left out of /Annots. So the poster frame is a drawing of the page like any
other (a figure picture) and the buttons, never printed, stay out. Each is drawn inside a
`/Widget <</b2sFrames n>> BDC` mark (`MARK`, `FRAMES`), n the hidden widgets with an appearance at
its /Rect (an animation's other frames), so extract can say what was kept (`extract.printed_widgets`).
Rewritten before any backend opens it, every backend reads the same file; the page's own objects
keep their ids (the original content is wrapped in q/Q and the widgets' come after it)."""

from __future__ import annotations

from dataclasses import dataclass

from .pure.document import PdfFile, PdfFileError, read, write_changed
from .pure.syntax import Name, PdfArray, PdfDict, PdfObject, PdfSyntaxError, Ref, Stream

MARK = "Widget"          # the marked-content tag around a widget drawn into its page
FRAMES = "b2sFrames"     # its parameter: how many hidden frames share its place
_PREFIX = "b2sWidget"    # the XObject resource names of the appearances drawn

# annotation flags (ISO 32000-1, table 165)
_HIDDEN, _PRINT, _NO_VIEW = 2, 4, 32

Matrix = tuple[float, float, float, float, float, float]
Rect = tuple[float, float, float, float]


@dataclass(frozen=True, kw_only=True)
class Shown:
    """A widget drawn into its page: its place in /Annots, its normal appearance, the matrix
    placing that appearance (after its own /Matrix) on the widget's /Rect, and the hidden
    widgets with an appearance at the same /Rect (an animation's frames)."""
    entry: int
    appearance: Ref
    matrix: Matrix
    frames: int


def _number(pdf: PdfFile, v: PdfObject) -> float | None:
    v = pdf.resolve(v)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _numbers(pdf: PdfFile, v: PdfObject, count: int) -> tuple[float, ...] | None:
    v = pdf.resolve(v)
    if not isinstance(v, list) or len(v) != count:
        return None
    out = [_number(pdf, x) for x in v]
    return tuple(x for x in out if x is not None) if all(x is not None for x in out) else None


def _rect(pdf: PdfFile, v: PdfObject) -> Rect | None:
    found = _numbers(pdf, v, 4)
    if found is None:
        return None
    x0, y0, x1, y1 = found
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _flags(pdf: PdfFile, annot: PdfDict) -> int:
    v = pdf.resolve(annot.get("F"))
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _appearance(pdf: PdfFile, annot: PdfDict) -> Ref | None:
    """The normal appearance stream (/AP /N, of a state dictionary the one /AS names, "Off"
    without one), when it is a form XObject."""
    ap = pdf.resolve(annot.get("AP"))
    if not isinstance(ap, dict):
        return None
    normal = ap.get("N")
    states = pdf.resolve(normal)
    if isinstance(states, dict):
        state = pdf.resolve(annot.get("AS"))
        normal = states.get(state if isinstance(state, Name) else "Off")
    stream = pdf.resolve(normal)
    if not isinstance(normal, Ref) or not isinstance(stream, Stream) or pdf.resolve(stream.get("Subtype")) != "Form":
        return None
    return normal


def _placed(pdf: PdfFile, appearance: Stream, rect: Rect) -> Matrix | None:
    """The matrix A of ISO 32000-1 12.5.5: the appearance's /BBox, turned by its /Matrix, onto
    `rect`, scaled and moved."""
    bbox = _rect(pdf, appearance.get("BBox"))
    m = _numbers(pdf, appearance.get("Matrix"), 6) or (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if bbox is None:
        return None
    a, b, c, d, e, f = m
    xs: list[float] = []
    ys: list[float] = []
    for x, y in ((bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[0], bbox[3]), (bbox[2], bbox[3])):
        xs.append(a * x + c * y + e)
        ys.append(b * x + d * y + f)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if w <= 0 or h <= 0:
        return None
    sx, sy = (rect[2] - rect[0]) / w, (rect[3] - rect[1]) / h
    return sx, 0.0, 0.0, sy, rect[0] - sx * min(xs), rect[1] - sy * min(ys)


def shown_widgets(pdf: PdfFile, page: PdfDict) -> list[Shown]:
    """The widgets of `page` a printed page shows, in /Annots order."""
    annots = pdf.resolve(page.get("Annots"))
    if not isinstance(annots, list):
        return []
    widgets: list[tuple[int, PdfDict, Rect]] = []
    for entry, written in enumerate(annots):
        annot = pdf.resolve(written)
        if isinstance(annot, dict) and pdf.resolve(annot.get("Subtype")) == "Widget":
            rect = _rect(pdf, annot.get("Rect"))
            if rect is not None:
                widgets.append((entry, annot, rect))
    out: list[Shown] = []
    for entry, annot, rect in widgets:
        flags = _flags(pdf, annot)
        appearance = _appearance(pdf, annot)
        stream = pdf.resolve(appearance)
        if not flags & _PRINT or flags & (_HIDDEN | _NO_VIEW) or appearance is None or not isinstance(stream, Stream):
            continue
        matrix = _placed(pdf, stream, rect)
        if matrix is None:
            continue
        frames = sum(1 for _, other, at in widgets
                     if _flags(pdf, other) & _HIDDEN and _appearance(pdf, other) is not None
                     and all(abs(p - q) < 0.01 for p, q in zip(at, rect)))
        out.append(Shown(entry=entry, appearance=appearance, matrix=matrix, frames=frames))
    return out


def _real(v: float) -> bytes:
    text = f"{v:.6f}".rstrip("0").rstrip(".")
    return (text if text not in ("", "-", "-0") else "0").encode()


def as_printed(source: bytes) -> bytes | None:
    """The PDF `source` with the widgets a printed page shows drawn into their pages, or None
    where no page has one (or the pure reader cannot read the file: the backend says why)."""
    try:
        pdf = read(source)
        changed: dict[int, PdfDict] = {}
        added: dict[int, PdfObject] = {}
        number = max(pdf.offsets or {0: None}) + 1
        for index in range(pdf.page_count):
            found = pdf.inherited_page(index)
            if found is None:
                continue
            page = found[1]
            shown = shown_widgets(pdf, page)
            if not shown:
                continue
            had = pdf.resolve(page.get("Resources"))
            resources: PdfDict = dict(had) if isinstance(had, dict) else {}
            had_xobjects = pdf.resolve(resources.get("XObject"))
            xobjects: PdfDict = dict(had_xobjects) if isinstance(had_xobjects, dict) else {}
            drawn = bytearray(b"\nQ\n")
            k = 0
            for widget in shown:
                while f"{_PREFIX}{k}" in xobjects:
                    k += 1
                xobjects[Name(f"{_PREFIX}{k}")] = widget.appearance
                drawn += (b"/%s <</%s %d>> BDC q %s cm /%s%d Do Q EMC\n"
                          % (MARK.encode(), FRAMES.encode(), widget.frames,
                             b" ".join(_real(v) for v in widget.matrix), _PREFIX.encode(), k))
            resources[Name("XObject")] = xobjects
            contents = page.get("Contents")
            listed = pdf.resolve(contents)
            before, after = number, number + 1
            number += 2
            added[before] = Stream({}, b"q\n")
            added[after] = Stream({}, bytes(drawn))
            own: PdfArray = listed if isinstance(listed, list) else [] if contents is None else [contents]
            new = dict(page)
            new[Name("Contents")] = [Ref(before, 0), *own, Ref(after, 0)]
            new[Name("Resources")] = resources
            flat = {w.entry for w in shown}
            annots = pdf.resolve(page.get("Annots"))
            left: PdfArray = [a for i, a in enumerate(annots) if i not in flat] if isinstance(annots, list) else []
            if left:
                new[Name("Annots")] = left
            else:
                new.pop("Annots", None)
            changed[index] = new
        if not changed:
            return None
        return write_changed(pdf, list(range(pdf.page_count)), {}, changed, added)
    except (PdfFileError, PdfSyntaxError, RecursionError):
        return None
