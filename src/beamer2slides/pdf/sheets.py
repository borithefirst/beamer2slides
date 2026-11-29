"""Pages cut from a pgfpages sheet keep only the logical page placed on them (`placed_only`).

pgfpages ships each logical page of a sheet as one top-level `q ... Q` group of the page's content,
its first operation a `cm` that puts the logical page's centre where the layout places it. Beamer's
`show notes on second screen` places the slide and its note page side by side or one over the
other, and `notes.prepare` cuts the sheet to the slide's half. A note longer than its note page is
not clipped: on `=top` it runs on down over the slide (30_speaker_notes' "A long note": eleven
lines of the note over the slide's own words, the first one straddling its top edge, became a
text box of the slide reaching 22 pt above the page). Its words are the slide's note already, so
the cut page leaves the note page's group out: every group whose opening `cm` puts its origin
outside the page's media box (the sheet's other half) goes. Content of any other shape (no such
group, q/Q not balanced, a stream the reader cannot decode) is left as it is."""

from __future__ import annotations

import zlib

from .pure.document import PdfFileError, read, write_changed
from .pure.syntax import Name, PdfDict, PdfObject, PdfSyntaxError, Ref, Stream, operation_ends

Box = tuple[float, float, float, float]


def placed_only(source: bytes) -> bytes:
    """The PDF `source` with, on each page, the top-level `q ... Q` groups placed off the page left
    out (`placed_here`); `source` itself when no page has one, or the pure reader cannot read it."""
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
            box = _box(pdf.resolve(page.get("MediaBox")))
            contents = pdf.resolve(page.get("Contents"))
            listed = contents if isinstance(contents, list) else [contents]
            streams = [s for s in (pdf.resolve(v) for v in listed) if isinstance(s, Stream)]
            if box is None or not streams or len(streams) != len(listed):
                continue
            kept = placed_here(b"\n".join(pdf.stream_data(s) for s in streams), box)
            if kept is None:
                continue
            added[number] = Stream({Name("Filter"): Name("FlateDecode")}, zlib.compress(kept))
            new = dict(page)
            new[Name("Contents")] = Ref(number, 0)
            changed[index] = new
            number += 1
        if not changed:
            return source
        return write_changed(pdf, list(range(pdf.page_count)), {}, changed, added)
    except (PdfFileError, PdfSyntaxError, RecursionError):
        return source


def _box(value: PdfObject) -> Box | None:
    if not isinstance(value, list) or len(value) != 4:
        return None
    v = [float(x) for x in value if isinstance(x, (int, float)) and not isinstance(x, bool)]
    if len(v) != 4:
        return None
    return min(v[0], v[2]), min(v[1], v[3]), max(v[0], v[2]), max(v[1], v[3])


def placed_here(data: bytes, box: Box) -> bytes | None:
    """The content stream `data` without its top-level `q ... Q` groups whose first operation is a
    `cm` putting their origin outside `box` (the page's media box, user space): another logical
    page of the sheet the page was cut from. None when it has none, when q and Q do not balance,
    or when no top-level group would be left."""
    cuts: list[tuple[int, int]] = []
    depth, start, opened, outside, inside = 0, 0, False, False, 0
    group = 0
    for op, operands, end in operation_ends(data):
        if op == "q":
            if depth == 0:
                group, opened, outside = start, True, False
            else:
                opened = False
            depth += 1
        elif op == "Q":
            if depth == 0:
                return None
            depth -= 1
            opened = False
            if depth == 0:
                if outside:
                    cuts.append((group, end))
                else:
                    inside += 1
        elif opened:
            opened = False
            if op == "cm" and len(operands) == 6:
                e, f = operands[4], operands[5]
                if isinstance(e, (int, float)) and isinstance(f, (int, float)):
                    outside = not (box[0] <= e <= box[2] and box[1] <= f <= box[3])
        start = end
    if depth or not cuts or not inside:
        return None
    out = bytearray()
    at = 0
    for a, b in cuts:
        out += data[at:a]
        at = b
    out += data[at:]
    return bytes(out)
