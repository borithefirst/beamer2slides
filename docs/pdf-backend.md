# The PDF backend

Everything beamer2slides knows about a PDF comes through one small interface,
`beamer2slides.pdf` (`src/beamer2slides/pdf/`). The library behind it is a module the caller
chooses, from outside the package: PDFium in this process (the default), PDFium in a sandboxed
worker process, or anything else that keeps the contract.

| module | what it is |
|---|---|
| `api.py` | the contract: `PdfBackend`, `PdfDocument`, `PdfPage` (protocols), the data they return (`Char`, `PageObject`, `EmbeddedImage`, `Drawing`, `ImageInfo`, `Link`), `PdfError`, and the conventions every backend shares (`char_box`, `trace`, `pixel_bounds`) |
| `pdfium_backend.py` | the reference implementation (pypdfium2); the only module that imports it |
| `sandbox.py` | a backend that runs another backend in a worker process, and that worker (`python -m beamer2slides.pdf.sandbox`) |
| `wire.py` | the worker's wire format: data only |
| `pure/` | a PDF reader in pure Python that answers like PDFium; rendering being ported (docs/pdf-from-scratch.md) |
| `__init__.py` | `Document(path)`, and choosing the backend |

## Choosing the backend

```python
from beamer2slides import pdf
pdf.set_backend(my_backend)            # any object with open(source) -> PdfDocument
with pdf.use_backend("sandbox"):       # or a spec, for a while
    ...
```

or, without touching code, `B2S_PDF_BACKEND`:

| value | backend |
|---|---|
| `pdfium` (default) | PDFium in this process |
| `pure` | the pure Python reader (docs/pdf-from-scratch.md): PDFium's answers; renders only pages of paths so far |
| `sandbox` | PDFium in a worker process |
| `sandbox:<spec>` | the backend `<spec>` in a worker process |
| `package.module:attr` | `attr` is a backend object, or a factory returning one |

## The contract

A backend opens a PDF from a path **or its bytes** and answers with plain data: numbers,
strings, tuples, lists, dicts, bytes, numpy arrays and the dataclasses of `api.py`. A page object
is named by its **id** (its index in `PdfPage.objects()`, painting order, form contents after
their form); `Char.obj`, drawings' and images' `object`, `set_active`, `embedded_image` all take
or give ids. No handle, pointer or library object crosses the boundary. That is what lets a
backend live in another process, container or machine.

Coordinates are PDF points from the top left corner of the page **as a viewer shows it**, y
down: the crop box turned by its /Rotate (`api.PageSpace`; quarter turns folded as PDFium folds
them, `api.quarter_turns`), its width and height swapped on a quarter turn. Every answer is in
that space - object matrices (so drawings, images, clips and object bounds), chars (origin, box,
`ink`, `dir`: an upright word of a page stored turned reads `dir` (1, 0)), links - and `render`
draws it: PDFium's display matrix already turns the page, so `api.render_matrix` is only the
zoom and the pixel offset. What goes back into a file is turned back (`PageSpace.user_box`:
`save`'s boxes), and an image's `rendered` pixels, which PDFium draws in user space, are turned
as the page shows them (`PageSpace.shown`). Each turn is written out on its own, so an unturned
page answers the very numbers it did before /Rotate counted. Until 2026-11 /Rotate was never
applied: a landscape slide stored as a portrait page and turned back by /Rotate 90 (pdflscape,
`qpdf --rotate`, pdftk, a viewer's "rotate pages") converted as a portrait deck of -90 degree
lines, its lists lost and a block's words a reversed picture (`tests/test_page_rotation.py`).
The methods:

- document: `len`, `[i]`, iteration, `metadata`, `label(i)`, `named_dests()`, `save(pages, boxes)
  -> bytes` (a new file with some pages, some cut to an area: `notes.py` writes slides.pdf with it),
  `release(i)`, `close()`;
- page: `index`, `width`, `height`, `turn` (the quarter turns of its /Rotate: `notes.Upright` finds
  what TeX set beside the page where it set it), `rect`, `objects()`, `object_bounds()`, `set_active(ids, on)`,
  `set_hairline(width)`, `chars()`, `glyph_widths(requests)`, `drawings()`, `images()`,
  `embedded_image(id)`, `links()`, `render(zoom, clip, transparent)`.

`release(i)` lets page `i` go at once: PDFium's page, its text page and its render cache, which
holds every image the page decoded (36 MB a page under a 2000 px background picture), what was
read of it, and the pure reader's page PDFium's backend asked how its paths paint (`_PureReader`); the page object handed out before is not to be used again (PDFium's refuses with a
PdfError, the sandbox's and pure's read it again), and `doc[i]` reads it afresh. Kept until
`close`, rendering a 100-page deck on one background template peaked at 1.6 GB (render opens the
PDF twice), 25 full-page photos at 1.9 GB; released after each slide, 0.19 and 0.29 GB, the same
files byte for byte. Render, the debug overlays, fidelity, the checks and the notes' page pairing
release each page when done; `extract.Reading` keeps its pages for the extract pass after the
notes' (an LRU there made extract 8x slower). A PDFium page holds pypdfium2's document, not ours:
a page holding the document that holds its pages was a cycle only the garbage collector broke.

`set_hairline(width)` makes `render` draw every stroked path at least `width` pt wide (page space,
a form's scale counted); 0 turns it off. PDFium sets the thin paths' widths for the render and back
(`FPDFPageObj_SetStrokeWidth`, no content regenerated), pure the parsed objects' `line_width`
(byte-identical). `render.hairline` sets it to one pixel of the slide 1600 px wide on every page
that makes pictures for Slides: a viewer draws no stroke under one of its pixels, but an 8 px/pt
crop shown at slide size averaged 1-px hairlines to a pale, broken grey.

`api.py` documents each one exactly; the conventions the pipeline was tuned on (character boxes
from the font's ascent and descent, with `Char.ink` the glyph's own box as FPDFText_GetCharBox
gives it - `extract.small_caps_spans` tells a small capital by its height -, `re`/`qu` path
items, curves bounded by their extremes, content order for characters, shadings reported as images on whole points, an
image's `digest` the `api.image_digest` of its stream as stored, "" for a shading, an image mask
that paints its whole box in one opaque colour - ps2pdf's way of painting every dvips rule - a
filled `re` drawing of that image object and no image, `api.paints_its_box`) are part of the
contract, and `api.trace` implements the path ones for any backend that can list path segments.

Every `PageObject` carries its `clip`: the bounding box of its clip paths' points (as PDFium
stores them, float32), intersected with the clips of the forms it is drawn in, page space; None
when nothing clips it. PDFium drops a single-rectangle clip that holds the whole object
(`CPDF_ContentParser::CheckClip`), so such an object's clip is None too. `extract.Visibility`
uses it with the opaque fills and images painted later to leave out the text nobody sees
(outside its clip, under a later opaque cover, at alpha 0); `pure` answers the same boxes.

Every `PageObject` also carries its `marks`: the marked-content sequences open around it (`BMC`
/ `BDC` ... `EMC`), outermost first, as `(tag, {key: value})`. As PDFium exposes them
(`FPDFPageObj_GetMark`): the tag is the operator's name (a string operand's bytes, else ""),
params in key order, only strings (UTF-8, invalid bytes dropped) and numbers (a C int, truncated);
names, arrays, dicts and booleans are left out; a `BDC` naming a missing `/Properties` entry opens
nothing; a form's contents start with no marks (the marks around the `Do` are the form's own).
`extract` reads the `B2S` marks slides.sty writes around each element (adopted pages).

Every `PageObject` says whether it is **`shown`** as the document opens: optional content (a PDF
layer) the default configuration has off leaves it out - an `/OC /name BDC` sequence around it
(the name a /Properties entry; a dictionary written in the stream does not count), its own /OC (a
form's or an image's), or a form's it is drawn in. A render draws the page without such objects,
but every backend's `chars()`, `drawings()` and `images()` list them like any others, so `extract`
leaves them out (`Visibility.unshown`: their glyphs are hidden text, their fills and images cover
nothing, their drawings and images are dropped). ocgx2's hidden answer, a white box and the word
'Answer' over a diagram, read as an opaque cover burying the diagram (gone from deck and
background) and as native text; each of animate's `method=ocg` frames buried the ones before it.
The rules are CPDF_OCContext's in its View usage (`pure/optional.py`), measured against PDFium's
renders case by case (`tests/test_optional_content.py`): a group's own /Usage /View /ViewState
first, then the first /Configs entry whose /Intent is View or All, else /D (/BaseState, /ON, /OFF,
an /AS application for the View event), a group missing from /OCGs on; membership dictionaries by
/VE, else /OCGs under /P. PDFium's API names no group's state, so `pdfium_backend` asks the pure
parser, as for patterns: only for a page whose resources (or a form's in them) name optional
content that is off - a /Properties entry or an XObject's /OC, judged by the same rules
(`names_layers_off`; an ocgx2 footline layer, on, on every page cost a 6000-mark pgfplots page's
`objects()` 0.04 -> 0.60 s) - and only where its objects are PDFium's one for one. `pure` renders
without them as PDFium does (`PObj.left_out`). Each such object also names the `layer` that
leaves it out; extract lists them per page (raw `layers_off`) and the run warns
(`extract.page_warnings`: the CLI's log, the agent tools' warnings), as it does of a printed
widget: an answer revealed by a click is not on the slide.

A drawing whose fill or stroke paints a **pattern** (a Pattern colour space: a shading or a tiling
cell) says so (`fill_pattern`, `stroke_pattern`) and has no colour (`fill`/`color` None): PDFium
answers the colour reference, white for a shading pattern, and Ghostscript writes pgf's shadings
as such fills (`/Pattern cs /R7 scn ... re f`; dvips' ball is a page-size one), which read as
opaque white covers, bullets and panels. PDFium's API names no colour space, so `pdfium_backend`
asks the pure parser (`pure.painted`, the same function `pure` answers from): only for a page
whose resources, or a form's in them, hold a /Pattern dictionary (`names_patterns`, read without
parsing the content, so other pages are parsed once), and only where the parser's objects are
PDFium's one for one (else PDFium's answers stand). `extract` reads a pattern fill as a shading on
whole points of what its clip lets show (`_pattern_pieces`), as PDFium reports pdfTeX's `sh`.

What a **transparency group** does to its contents is theirs too: a drawing's `fill_opacity` and
`stroke_opacity` are multiplied by the constant alpha (/ca) of every transparency-group form it is
drawn in, its `soft_mask` is set where one of them has a soft mask or a blend mode, and a
character's `alpha` is multiplied alike. A group's contents start without the caller's alpha, soft
mask and blend (CPDF_ContentParser), and Ghostscript and cairo set beamer's shadow mask on the form
around the rectangle (pdfTeX on the path itself): it read as an opaque black cover over the block's
title. A form without a group hands its state on as it is parsed, so it is not counted again, and a
group with none of the three (pdfpages' page) changes nothing. PDFium says only that a form is
"transparent", a mere /Group included, so on such a page `pdfium_backend` asks the pure parser as
for patterns.

The requests are batched where the pipeline would otherwise make one call per item:
`object_bounds()` gives every object's box at once (render's eraser looks at all of them) and
`glyph_widths` takes a list (small-caps detection asks per character).

## Form fields as printed

No backend draws a widget annotation: PDFium only through a form-fill environment
(`FPDF_FFLDraw`), which a backend never starts, and `pure` draws no annotation. An `animate`
animation lives only in widgets (its frames hidden, its poster frame printed, its player's buttons
screen-only), so its page read and rendered without it. `pdf.Document` therefore opens a file with
widgets that a printed page shows (Print set, Hidden and NoView not) through `printed.as_printed`,
before any backend sees it: the file is rewritten (`pure.document.write_changed`, every other object
keeping its number) with each such widget's normal appearance drawn after the page's own content
(wrapped in `q`/`Q`), placed on its /Rect as ISO 32000-1 12.5.5 says, inside a
`/Widget <</b2sFrames n>> BDC` mark, and taken out of /Annots. The page's own objects keep their
ids, the appearance's come after them, and every backend reads the same file. extract records
them (raw `widgets`), classify keeps them a picture (diagram refusal `form_field`), and the run
warns that an animation converted as its poster frame only. A file without such a widget (every
test deck) is opened as given. The check runs in the calling process, also under the sandbox:
pure Python, a hostile file can cost it time but run no code, and a file it cannot read is handed
to the backend as it is. It reads pages only where a widget can be (`printed.may_show`): the
reader takes the name Widget from the file's bytes or an object stream's decoded data alone, so
a file spelling it in neither (#xx escapes counted) is answered from a regular expression, after
decoding its object streams where it has any (pdfTeX's annotations are in them). Reading every
page dictionary cost 0.57 s on a 400-page pdflatex deck, the check 25 ms; 0.37 s and 5 ms on the
3,689 pages of all-twemojis.pdf, which has no object stream. The answer is kept for the last
eight files by their SHA-256 (`printed._DECIDED`): a run reopens its PDF many times.

## The sandbox

`B2S_PDF_BACKEND=sandbox` runs the PDF library in a worker process. The client reads the PDF and
sends the bytes, so the worker needs no file system, no network and no credentials; `save` sends
the new file back. How the worker is started is `B2S_PDF_SANDBOX_CMD` (a JSON list or a shell-like
string), which is where a jail goes:

```
B2S_PDF_SANDBOX_CMD='bwrap --ro-bind / / --unshare-all --die-with-parent python -m beamer2slides.pdf.sandbox'
B2S_PDF_SANDBOX_CMD='["docker", "run", "-i", "--rm", "--network=none", "--read-only", "b2s-pdf", "python", "-m", "beamer2slides.pdf.sandbox"]'
```

Requests and answers are `wire` frames on the worker's stdin and stdout: JSON for the structure
plus binary blobs for bytes and arrays, and decoding builds only the api's own types (never
pickle). A worker a hostile PDF took over can answer wrongly, but it cannot send code to the
process that reads it. The worker serves the api's method names and nothing else.

Failure is contained: a request that runs longer than `B2S_PDF_SANDBOX_TIMEOUT` seconds (120) kills
the worker, a dead worker costs the documents it held (`PdfError`), and the next `open` starts a
new one.

Cost, measured on the 48 test PDFs (extract, classify and render): 19 s in process, 25 s through
the sandbox, and **byte-identical** raw.json, deck.json, backgrounds and figures.

## Writing another backend

Implement `api.PdfBackend` and run the conformance suite against it:

```
B2S_TEST_PDF_BACKENDS=pdfium,sandbox,mypkg.mypdf:backend python -m pytest tests/test_pdf_backend.py
```

The suite checks the contract on the test decks (ids, parents and children, character order and
boxes, drawings and images naming the right objects, render sizes, switching objects off and on,
`save`, bytes opening like the file, unreadable input raising `PdfError`). The sandbox is held to
more: every answer must equal PDFium's, value for value. A backend that passes the contract but
answers differently from PDFium (another library measures glyphs and rasterises differently) will
still move classify's decisions; `tests/test_invariants.py` and the decks' digests show how far.
