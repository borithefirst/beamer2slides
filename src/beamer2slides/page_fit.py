"""Pages of another size than the deck's, fitted into its page.

A deck has one page size, and emit turns PDF points into the deck's with one scale (the deck's
width over the page's, `emit.DeckPlan.scale`). A PDF whose pages differ in size - a 16:9 talk with
a backup slide from last year's 4:3 talk, `\\includepdf[pages=2,fitpaper]` - had every page taken
at that one scale: the 362.8 x 272.1 pt page came out 576 x 432 on a 720 x 405 deck, its footline
25 pt below the page and the right 144 pt empty, while its background picture, a page fill, was
stretched over the whole slide (1.25x wider and 0.94x shorter than the words on it). The other
order put 16:9 pages at 900 x 506 on a 720 x 540 deck.

So the deck takes the size most of its pages have (`reference`), and every other page is fitted
into it whole, as a viewer shows a page: scaled by min(W/w, H/h) and centred (`fit_of`). The fit is
made once, on deck.json, where the plan starts (`fitted_deck`, `emit.DeckPlan`): every position
and length of the slide's IR is moved into the deck page's frame (`SCHEMAS` says, key by key of
`ir`'s TypedDicts, which is which), and its `size` becomes the deck's. Everything after the plan -
emit, the sync base, sync's merge and its oracles - then sees a deck of one page size, and a
fitted slide is just a slide. Its background picture is render's: drawn letterboxed onto the
deck's page, its ground around it (`render.letterboxed`, the slide's `fitted_background`).

A fitted slide keeps how it was fitted (`fit`: its own size, the scale and the offset), so what
crops the PDF page by a box (`emit.crop_fallbacks`, `sync.planned`) finds its region there
(`pdf_box`). A page within `SAME_PAGE` of the deck's size is the deck's (two engines round the
same 160 mm differently), and a deck of one size is never touched: what emit writes for it is
what it wrote before.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .json_types import Json, JsonObject, as_array, as_object, as_objects

SAME_PAGE = 0.002
"""Two pages are one size when width and height each agree within this share (0.2% is 1.4 pt of a
720 pt slide: what one scale already puts right)."""


@dataclass(frozen=True, kw_only=True)
class Fit:
    """How a page goes into the deck's page: x' = `x` + `scale` * x (y alike), in the deck page's PDF pt."""
    scale: float
    x: float
    y: float


def _number(value: Json, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where}: a number was expected, found {value!r}")
    return float(value)


def _size(value: Json, where: str) -> tuple[float, float]:
    w, h = as_array(value, where)
    return _number(w, where), _number(h, where)


def same_size(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return abs(a[0] - b[0]) <= SAME_PAGE * b[0] and abs(a[1] - b[1]) <= SAME_PAGE * b[1]


def reference(sizes: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """The deck's page: the size most pages have (pages within `SAME_PAGE` of each other counting
    as one, the first of them naming it), the earliest of a tie - a talk opening on an included
    title page of another size is still a talk of its slides' size."""
    groups: list[tuple[float, float]] = []
    votes: Counter[int] = Counter()
    for size in sizes:
        i = next((k for k, g in enumerate(groups) if same_size(size, g)), None)
        if i is None:
            groups.append(size)
            i = len(groups) - 1
        votes[i] += 1
    if not groups:
        raise ValueError("a deck of no pages has no page size")
    best = max(votes.values())
    return groups[min(i for i, n in votes.items() if n == best)]


def fit_of(size: tuple[float, float], ref: tuple[float, float]) -> Fit | None:
    """How a page of `size` goes into the deck's page `ref`: whole, centred; None for a page of the
    deck's size."""
    if same_size(size, ref):
        return None
    k = min(ref[0] / size[0], ref[1] / size[1])
    return Fit(scale=k, x=(ref[0] - k * size[0]) / 2, y=(ref[1] - k * size[1]) / 2)


def slide_sizes(slides: Sequence[JsonObject]) -> list[tuple[float, float]]:
    return [_size(s["size"], f"slide {s.get('page')}: size") for s in slides]


# ------------------------------------------------------------------------------ the IR, key by key

SCHEMAS: Mapping[str, Mapping[str, str]] = {
    # A key's role: "x" / "y" a position across / down the page, "len" a length (a size, a width, a
    # radius), "box" [x0, y0, x1, y1], "point" [x, y], "xpair" (x, x), "band" (row, y, y), "word" a
    # `BeforeWord` (width, ..., x0), "keep" nothing of the page's; a schema's name a dict of it, each
    # "[" one list deeper. Every key of every `ir` TypedDict is here (`tests/test_page_fit.py`):
    # a new one has to say what it is before a fitted page can be right about it.
    "Line": {"baseline": "y", "x0": "x", "x1": "x"},
    "Run": {"text": "keep", "font": "keep", "family": "keep", "size": "len", "bold": "keep", "italic": "keep",
            "smallcaps": "keep", "color": "keep", "link": "keep", "script": "keep", "underline": "keep",
            "strike": "keep", "highlight": "keep", "hole": "len", "hole_x0": "x", "before": "[word]",
            "next_x0": "x", "pitch": "keep"},
    "Label": {"x0": "x", "baseline": "y", "font": "keep", "family": "keep", "size": "len", "bold": "keep",
              "italic": "keep", "color": "keep"},
    "Bullet": {"text": "keep", "bbox": "box", "kind": "keep", "color": "keep", "label": "Label", "drawn": "keep",
               "ink": "box", "fill": "keep", "patch": "keep", "image": "keep", "shape": "keep"},
    "Paragraph": {"align": "keep", "level": "keep", "bullet": "Bullet", "size": "len", "text_x0": "x",
                  "lines": "[Line]", "runs": "[Run]", "tab_x0": "x", "wrap_limit": "len", "direction": "keep",
                  "justified": "keep", "line_starts": "keep"},
    "Part": {"kind": "keep", "bbox": "box", "mark": "keep"},
    "Text": {"id": "keep", "kind": "keep", "role": "keep", "bbox": "box", "paragraphs": "[Paragraph]",
             "spans": "keep", "panel": "keep", "code": "keep", "strokes": "[box]", "rotation": "keep",
             "mark": "keep", "mark_box": "box", "hidden_spans": "keep", "parts": "[Part]", "fill": "keep"},
    "ThemeText": {"kind": "keep", "role": "keep", "bbox": "box", "panel": "keep", "code": "keep",
                  "key": "keep", "chars": "keep", "paragraphs": "[Paragraph]", "spans": "keep"},
    "Mark": {"x": "x", "hole_x0": "x", "pads": "len", "font": "keep", "family": "keep", "size": "len",
             "bold": "keep", "italic": "keep", "before": "[word]"},
    "Number": {"x0": "x", "baseline": "y", "font": "keep", "family": "keep", "size": "len", "bold": "keep",
               "italic": "keep", "color": "keep", "text": "keep", "center": "point", "height": "len"},
    "Image": {"id": "keep", "kind": "keep", "role": "keep", "bbox": "box", "spans": "keep", "alt": "keep",
              "anchor": "keep", "drawings": "keep", "image": "keep", "link": "keep", "marks": "[Mark]",
              "number": "Number", "overlay": "keep", "mark": "keep", "mark_n": "keep", "rotation": "keep",
              "hidden_spans": "keep", "parts": "[Part]", "file": "keep", "px": "keep", "picture": "keep"},
    "Outline": {"color": "keep", "width": "len"},
    "Shadow": {"size": "len", "pieces": "[box]"},
    "Shape": {"id": "keep", "kind": "keep", "role": "keep", "bbox": "box", "flip": "keep", "radius": "len",
              "spans": "keep", "drawing": "keep", "drawings": "keep", "frame_drawings": "keep", "anchor": "keep",
              "block": "keep", "title_bar": "box", "strips": "[box]", "shadow": "Shadow", "opacity": "keep",
              "outline": "Outline", "tiles": "keep", "mark": "keep", "picture": "keep", "parts": "[Part]",
              "shape": "keep", "fill": "keep"},
    "Column": {"x0": "x", "x1": "x", "align": "keep", "head": "keep", "body": "xpair", "centred": "keep"},
    "Rule": {"row": "keep", "position": "keep", "color": "keep", "weight": "len", "y": "y"},
    "Border": {"row": "keep", "col": "keep", "position": "keep", "color": "keep", "weight": "len", "y": "y"},
    "Table": {"id": "keep", "kind": "keep", "role": "keep", "bbox": "box", "cells": "[[[Run]]]", "frame": "box",
              "size": "len", "row_baselines": "[y]", "row_heights": "[len]", "columns": "[Column]",
              "rules": "[Rule]", "spans": "keep", "bounds": "[x]", "merges": "keep", "merge_x": "[xpair]",
              "borders": "[Border]", "fills": "keep", "bands": "[band]", "row_lines": "keep", "wrapped": "keep",
              "justified": "keep", "middle": "keep", "drawings": "keep", "mark": "keep", "parts": "[Part]"},
    "CardBox": {"paragraphs": "[Paragraph]"},
    "Node": {"bbox": "box", "shape": "keep", "fill": "keep", "stroke": "keep", "width": "len",
             "paragraphs": "[[Run]]", "baselines": "[y]", "label_w": "len", "text": "[CardBox]", "radius": "len",
             "dash": "keep", "adjust": "keep", "rotation": "keep"},
    "DiagramLine": {"from": "point", "to": "point", "arrow_from": "keep", "arrow_to": "keep", "stroke": "keep",
                    "width": "len", "via": "point", "bend": "keep", "dash": "keep", "sweep": "keep"},
    "Diagram": {"id": "keep", "kind": "keep", "role": "keep", "bbox": "box", "nodes": "[Node]",
                "lines": "[DiagramLine]", "spans": "keep"},
    "Panel": {"bbox": "box", "fill": "keep", "rounded": "keep"},
    "LeftInBackground": {"reason": "keep", "spans": "keep", "bboxes": "[box]"},
    "Element": {},  # (by its kind: `ELEMENTS`)
    "Slide": {"page": "keep", "frame": "keep", "label": "keep", "size": "keep", "notes": "keep",
              "left_in_background": "[LeftInBackground]", "theme_texts": "[ThemeText]", "panels": "[Panel]",
              "figure_regions": "[box]", "stats": "keep", "on_layout": "keep", "title_page": "keep",
              "marked": "keep", "fit": "keep", "elements": "[Element]", "background": "keep",
              "background_color": "keep", "fitted_background": "keep"},
}
"""What every key of a deck.json slide is to the page (the schema names `ir`'s TypedDicts: a
bullet's four kinds are one, an element by its kind)."""

ELEMENTS: Mapping[str, str] = {"text": "Text", "image": "Image", "shape": "Shape", "table": "Table",
                               "diagram": "Diagram"}

LEAVES = frozenset({"x", "y", "len", "box", "point", "xpair", "band", "word", "keep"})


def _leaf(value: Json, role: str, f: Fit, where: str) -> Json:
    def x(v: Json) -> Json:
        return f.x + f.scale * _number(v, where)

    def y(v: Json) -> Json:
        return f.y + f.scale * _number(v, where)

    def length(v: Json) -> Json:
        return f.scale * _number(v, where)

    if role == "keep":
        return value
    if role == "x":
        return x(value)
    if role == "y":
        return y(value)
    if role == "len":
        return length(value)
    items = as_array(value, where)
    if role == "box":
        x0, y0, x1, y1 = items
        return [x(x0), y(y0), x(x1), y(y1)]
    if role == "point":
        px, py = items
        return [x(px), y(py)]
    if role == "xpair":
        a, b = items
        return [x(a), x(b)]
    if role == "band":
        row, top, bottom = items
        return [row, y(top), y(bottom)]
    if role == "word":  # (width, font, family, bold, italic, text, x0)
        return [length(items[0]), *items[1:6], x(items[6])]
    raise ValueError(f"{where}: no such role {role!r}")


def _fitted(value: Json, role: str, f: Fit, where: str) -> Json:
    """`value` moved into the deck's page as `role` says (`SCHEMAS`)."""
    if value is None:
        return None
    if role.startswith("["):
        return [_fitted(v, role[1:-1], f, f"{where}[{i}]") for i, v in enumerate(as_array(value, where))]
    if role in LEAVES:
        return _leaf(value, role, f, where)
    obj = as_object(value, where)
    if role == "Element":
        kind = obj.get("kind")
        role = ELEMENTS.get(kind, "") if isinstance(kind, str) else ""
        if not role:
            return obj  # (no element emit draws: left as it is)
    schema = SCHEMAS[role]
    # (a key no schema names is no page's: deck.json's contract, `ir`, has none)
    return {k: _fitted(v, schema[k], f, f"{where}.{k}") if k in schema else v for k, v in obj.items()}


def fitted_slide(slide: JsonObject, f: Fit, ref: tuple[float, float]) -> JsonObject:
    """`slide` (a copy) in the deck page's frame: every position and length moved and scaled by
    `f`, its size the deck's, how it was fitted kept in `fit`, and its background render's
    letterboxed picture where render drew one."""
    where = f"slide page {slide.get('page')}"
    out = as_object(_fitted(slide, "Slide", f, where), where)
    out["fit"] = {"size": slide["size"], "scale": f.scale, "x": f.x, "y": f.y}
    out["size"] = [ref[0], ref[1]]
    letterboxed = out.pop("fitted_background", None)
    if letterboxed is not None:
        out["background"] = letterboxed
    return out


def fitted_deck(deck: JsonObject) -> JsonObject:
    """`deck` with every slide of another size than the deck's fitted into its page (`fitted_slide`);
    `deck` itself when there is none (a deck of one size, or one fitted already)."""
    slides = as_objects(deck.get("slides", []), "deck.slides")
    if not slides:
        return deck
    sizes = slide_sizes(slides)
    ref = reference(sizes)
    fits = [fit_of(size, ref) for size in sizes]
    if not any(fits):
        return deck
    fitted: list[Json] = [s if f is None else fitted_slide(s, f, ref) for s, f in zip(slides, fits)]
    return {**deck, "slides": fitted}


def slide_fit(slide: Mapping[str, Json]) -> Fit | None:
    """How a fitted slide went into the deck's page (`fitted_slide`), None for one of its size."""
    given = slide.get("fit")
    if given is None:
        return None
    f = as_object(given, "slide.fit")
    return Fit(scale=_number(f["scale"], "fit.scale"), x=_number(f["x"], "fit.x"), y=_number(f["y"], "fit.y"))


def pdf_box(slide: Mapping[str, Json], box: Sequence[float]) -> list[float]:
    """A box of the slide (as the plan holds it) on its PDF page: what a crop of the page takes."""
    f = slide_fit(slide)
    if f is None:
        return list(box)
    x0, y0, x1, y1 = box
    return [(x0 - f.x) / f.scale, (y0 - f.y) / f.scale, (x1 - f.x) / f.scale, (y1 - f.y) / f.scale]


def fitted_pages_warning(slides: Sequence[JsonObject]) -> str | None:
    """The warning naming the pages fitted into the deck's page, None when none was."""
    fitted = [s for s in slides if s.get("fit") is not None]
    if not fitted:
        return None
    sizes: dict[tuple[float, float], list[int]] = {}
    for s in fitted:
        w, h = _size(as_object(s["fit"], "slide.fit")["size"], "fit.size")
        page = s.get("page")
        sizes.setdefault((round(w, 1), round(h, 1)), []).append(page + 1 if isinstance(page, int) else 0)
    w, h = _size(fitted[0]["size"], "slide.size")
    said = "; ".join(f"page{'s' if len(p) > 1 else ''} {', '.join(str(n) for n in p)} ({a:g} x {b:g} pt)"
                     for (a, b), p in sizes.items())
    return (f"warning: {said}: not the deck's page size ({w:.1f} x {h:.1f} pt); fitted into it whole and centred, "
            f"the page's own ground around {'them' if len(fitted) > 1 else 'it'}")


def background_name(background: str) -> str:
    """Where render writes a page's background letterboxed onto the deck's page."""
    stem = background[:-4] if background.endswith(".png") else background
    return f"{stem}-fit.png"
