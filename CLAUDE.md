# beamer2slides

Convert beamer PDFs into **editable Google Slides decks**, keep the deck and its source in sync
both ways, and do the same for canonical HTML files and Google Docs.

**This file is the map, not the history.** It was 305 KB on 2026-09-23 and every subagent died
on it. The long version - measurements, the seeds each campaign found, why each rule is the way it
is - is `docs/project-notes.md` (the old CLAUDE.md, word for word) and the topic docs named
below. Before changing a mechanism named here, grep those for it. New long stories go there. Here
goes one line per mechanism, and only what a session needs to act correctly. Keep this file under
~50 KB.

## Goal
The output should feel like a native Google Slides deck: real text boxes, image elements and
shapes. What can't be converted with good fidelity (display math, TikZ/pgfplots figures, theme
decorations) is a picture, or baked into a per-slide background picture.

## Rules that are decided
- **Input is the compiled PDF**, not the `.tex` (exact geometry, fonts, colours). The `.tex` /
  SyncTeX are hints (pull, labels).
- **Stages talk through a JSON IR** so each is testable alone: `extract` (PDF -> raw.json spans,
  images, drawings) -> `classify` (lines, paragraphs, lists; native vs background -> deck.json) ->
  `render` (background PNG per slide with converted objects switched off; figure crops) -> `emit`
  (one python-pptx upload carrying all pictures, imported by Drive, then the Slides API).
  `classify.py` and `emit.py` are each stage's face; the code lives by topic in `classify_*`
  (PageClassifier's mixins over one declared state, `classify_state.PageState`; raw.json is
  `raw_types`, built typed by extract and read only through `parse_raw`/`parse_page`, an old one
  refused - classify again; `classify_model`, `classify_text`) and `emit_*` (layered, no import
  cycle; each module's docstring says what it holds). Callers keep importing from the face; a
  test that monkeypatches a name patches the module that reads it.
- **Types first (docs/typing.md - read it before writing code here).** The code type-checks under
  pyrefly's strict preset with no errors or warnings, and nothing is suppressed: rewrite the code
  until the checker agrees (no `# type: ignore` - the config honours none -, no `cast`, no `Any`).
  **Nothing is built unchecked**: `build_backend/beamer2slides_build.py` runs the check before every
  wheel, editable install and sdist, against pinned dependency types. Write so the checker does the
  work: records with static keys are `@dataclass(frozen=True, kw_only=True)` with no field defaults;
  **functions take no default arguments**; closed sets are Literals matched to `assert_never`
  (`typing_compat`); JSON is parsed into typed values where it enters; ids and units are NewTypes;
  a stage is a type; JSON not yet parsed is a `json_types.JsonObject` read through its narrowings.
  The package's baseline (`typecheck/baseline.json`) is empty and `CEILING` 0: any error in src/
  fails the build (never `--update-baseline`); a library without types is a Protocol after a
  runtime check (`gapi.build`, `devtools/deep_stack.py`), never a checked import. tests/ are checked too, and are at
  zero as well (`typecheck/tests_baseline.json` empty, `TESTS_CEILING` 0 in `tests/test_typecheck.py`;
  pytest pinned in `[tool.beamer2slides.typecheck]`), so a test calling
  a changed signature fails the gate, not the suite; tools/ likewise (`tools_baseline.json` empty,
  `test_the_tools_type_check`: fix a probe's call when you change a signature); a test you write type-checks (JSON read
  through `tests/json_reads.py`'s `jobj`/`jstr`/..., Google faked by `tests/fake_google.py`'s
  Protocol-complete `No*` classes, overriding only what the test calls);
  defaults, defaulted fields and `Any` per module in `typecheck/rules.json`, only down
  (`tests/test_typing_rules.py`); the defaults left are published calling forms (agent tool
  parameters, `AgentContext`, `use_services`), none internal. A function you touch leaves to these rules.
- **deck.json's contract is `ir.py`** (TypedDicts per kind and stage, `ir.problems` / `ir.validate`
  at runtime), to become dataclasses parsed from and written to today's JSON (docs/typing.md).
- **The PDF library is a swappable backend** (`src/beamer2slides/pdf/`, docs/pdf-backend.md).
  Nothing outside that package imports pypdfium2; answers are plain data, page objects are named
  by id. `api.py` is the contract, `pdfium_backend.py` the reference, `sandbox.py` runs any backend
  in a worker process, `pdf/pure/` is a from-scratch Python port of the PDFium parts we use,
  byte-identical on every test page (docs/pdf-from-scratch.md). Pick with `pdf.set_backend` or
  `$B2S_PDF_BACKEND`. Page space is the page as a viewer shows it, /Rotate turning it
  (`api.PageSpace`, every backend, render too: a pdflscape slide stored portrait reads landscape;
  `save`'s boxes go back by `user_box`). The contract is typed (api's `Metadata`/`Link`/`ImageInfo`, `DrawingKind`;
  sandbox ops Literals, `wire.Reader`/`Writer` parse at the boundary, a malformed answer is a
  `PdfError`); pure's content parser starts every graphics state from `content.initial_state()`
  (`State` has no defaults), a different one being its `dataclasses.replace`. The render
  tortures share `torture_kit`: `compare_renders`/`compare_clipped` return `Compared`,
  `compare_refusing` `Compared | Refused` read through `outcome()`; a page's geometry is
  `render_torture.Geometry` (`PLAIN`). `PdfPage.set_hairline` draws every stroke at least one
  pixel of the slide shown 1600 px wide (`render.hairline`, `HAIRLINE_SLIDE_PX`): our 8 px/pt
  crops drew 0.1 pt lines that Slides' downscale washed out. A char without Unicode or of a
  joining script (Arabic...) keeps its loose box as its advance, never the font's width
  (`api.joins`: that is the isolated form's). A loose advance runs from the origin, not from ink
  left of it (`PageSpace.loose_advance`: an italic y's tail, 'Everyexpert'); the font's width
  only where the glyph FPDFFont_GetGlyphPath gives for the Unicode lies on the ink, else the
  loose box less that glyph's overhang (`api.drawn_width`, pure `render_text.unicode_glyph_path`:
  LuaTeX's r.sc is 'r', 'Lear ning'). A char without Unicode of a Type 1 font reads its
  program's glyph name through glyphtounicode.tex (`api.glyph_texts`, `pdf/tex_glyph_names.py` from
  `tools/tex_glyph_names.py`: lualatex writes no ToUnicode, MSAM10's ▶ bullet was U+FFFD). A
  ToUnicode's code point in Unicode's fixed unassigned ranges (past plane 3's Ext J through plane
  13, noncharacters; `api.is_text`, never unicodedata: 3.10's is Unicode 13) is no text: the
  character the font's cmap also maps its glyph from (`api.unread_text`, `pdf/font_aliases.py`
  from `tools/font_aliases.py`: WenQuanYi Zen Hei Mono's ： read U+3AE7E); a control character,
  the font's code (mutool's 'tra\x0ec'), the text its Type 1 program's encoding names for it
  (`api.encoded_texts`); else U+FFFD. OT1's
  \l/\L stroke (CM's code 32 `suppress`, U+FFFD) and its letter are ł/Ł (`extract._polish_strokes`);
  the stroke the text page drops after a word space is brought back (`api.dropped_stroke`).
  An /ActualText's chars (cairo's ligature subsets) take no font width by their Unicode: the
  glyph's advance is its slices' union, or its ligature's width (`api.actual_text`); pure reads a
  Type 1 /Subrs array with holes (`type1._fill_subr_holes`). An image mask painting its whole box
  in one opaque colour (ps2pdf's dvips rules) is a filled `re` drawing, no image
  (`api.paints_its_box`; render's eraser takes it as a path, `Eraser.drawn`); a filled box as thin
  as a stroked bar is a fraction bar too (`analyse_graphics`).
  What PDFium's API does not say of a path's paint (a Pattern colour space: Ghostscript's pgf
  shadings read white) the pure parser answers for both backends (`pure.painted`; on pdfium only a
  page whose resources name a /Pattern, `names_patterns`): drawing `fill_pattern`/`stroke_pattern`,
  colour None, read by extract as a shading on whole points (`_pattern_pieces`), no cover; and a
  transparency group form's /ca, soft mask, blend (Ghostscript's and cairo's block shadow) passed to
  its contents' opacities, `soft_mask` and chars' alpha (a mere /Group, pdfpages', changes nothing).
  **PDFium is not thread-safe**: every PDF read stays on the main thread. A loop visiting each page
  once lets it go (`PdfDocument.release(i)`: kept to `close`, a page held its decoded images, 36 MB
  under a 2000 px background, 1.6 GB over 100 pages; its pure page too); `extract.Reading` keeps
  its pages. `pdf.Document` opens a file whose widgets a printed page shows (Print set,
  Hidden/NoView not) rewritten with their
  normal appearances drawn after the page's own objects (`pdf/printed.py`, `as_printed`, every
  backend alike; no backend draws a widget): animate's poster frame, its player screen-only left
  out; mark `Widget`/`b2sFrames` -> raw `widgets` -> diagram refusal `form_field` (a picture) and a
  warning naming the animation. An object of a PDF layer off as the document opens (ocgx2,
  animate `method=ocg`) is `PageObject.shown` False (`pure/optional.py`, CPDF_OCContext's rules,
  pdfium_backend asking the pure parser only where the resources name a layer that is off,
  `names_layers_off`): extract drops it (`Visibility.unshown`: hidden text, no cover, no picture), as
  a render does, and warns naming the layers (raw `layers_off`, `extract.page_warnings`, the agent
  tools' warnings too).
- **No public links**: pictures reach Slides inside the imported .pptx, never as shared Drive files.
- **One page size per deck** (`page_fit.py`): a page of another size (an `\includepdf`'d 4:3 backup,
  a /Rotate page) is fitted whole and centred into the size most pages have. `DeckPlan` moves its
  IR key by key (`SCHEMAS`, every `ir` key named, `tests/test_page_fit.py`), so emit, sync and the
  base see one size; render letterboxes its background (`fitted_background`), a PDF crop goes back
  through `pdf_box`. Pull and fidelity still compare such a slide with its page unfitted.
- **Fidelity is measured on Google's own renderer** (`getThumbnail` vs the PDF page), never a local
  preview. Font substitutes are calibrated (`tools/calibrate.py`, `calibration/fonts.json`,
  per-character advances in `calibration/advances.json` via `tools/probe_advances.py`). A run of
  15+ characters whose letters are unlike a sentence's (serif capitals) is sized to its PDF width
  when more than 7% off, by its letters alone, never its spaces (`emit_metrics.unspaced`, Lato's
  spaces are far narrower than CM's): Slides advances against Computer Modern's
  (`calibration/cm_advances.json` from `tools/cm_advances.py`, `FontMapper.shape_ratio`; numbers
  too). Small caps are a deliberate compromise at 1.13x (`SMALL_CAPS_WIDTH`); a face's own
  (smcp, a pdfTeX sc encoding) are found word by word, by ink height (`Char.ink`: a capital
  against the font's capitals and x-height, never its ascenders - Gentium's NASA) and advance
  against a regular font object's (`extract.small_caps_spans`), a capital-mapped one lowercased. TeX text faces
  other than CM (Libertine, Bera, DejaVu, Palatino...) are sized by their own TFM advances
  (`calibration/text_advances.json` from `tools/text_font_advances.py`, `fonts.metrics_family`,
  `FontMapper.text_ratios`); code on a column grid by its `pitch`.
- **Never destroy what a person did in the deck or the document.** A rebuild of an edited deck is
  refused (`guard.py`); sync is a three-way merge where the deck's edits win and conflicts are
  reported; a destructive write keeps a way back first. `--force-rebuild`, `--follow-labels`,
  `--force-adopted-deck`, `--take-source ID`, `--assume-base` are decisions a *person* makes in
  words - an agent never picks them itself.
- **A conversion or a sync is round trips, not work.** Speed comes from having independent calls
  in the air at once (threads only; each falls back to serial when a caller lends its own client).
  Measure A/B **interleaved** in one sitting: Google's latency drifts 2x with the day.
- Overlays: non-handout PDFs keep the last step of each frame (steps matched by title and words,
  `extract.same_frame`; pages whose navigation symbols link other frames are two,
  `navigation_frame`, one frame whose titles open on other words is one, \frametitle<n>; a
  continued title "References I"/"II" is allowframebreaks' pages, judged by words; with another
  title the step's title and the shared header/footer words don't count, nor the next page's bands
  (`_body_words`: a title page is not the footline of the outline after it), so a noframenumbering
  outline no longer swallows the frame before it; same title after a page of another title with
  that number, `alone_in_number`: uncounted backups, judged by their body words alone, an \only
  swap of the whole body two slides; the symbols are footer links, never a headline's mini frames,
  a row of more than four never going back; spans at one place on pages of 3 labels under more than
  one heading, or on most labels under nothing else (an untitled deck's sidebar), are
  furniture (\againframe's items are not), no frame's words, nor turned ones the
  next page repeats, `document_furniture`; a title is level text off half the labels' furniture,
  `step_view`, and two pages bear one only if they show the same with it too, `same_title`
  (an outline titled on half the labels is not the untitled frame before it); uncounted pages whose pictures - images by
  their stream's digest, raw `digest`, drawings by shape, the words on them - do not recur on the
  next are two, `pictures_recur`); a PDF where no page links its frame and no
  pair `shows_a_step` (`surely_a_step`, a picture added, a word swapped in place; a handout)
  keeps every page; a kept page carries its dropped steps' notes (`carry_notes`); the log names
  what it merged in the given PDF's page numbers (`overlay_steps`); `--overlays all` keeps every page.
- **Speaker notes** (`notes.py`, docs/speaker-notes.md): note pages of the default, compressed
  and plain templates and a second screen (the note on any side, `notes.screen`; slides.pdf without the
  note page's pgfpages group, `pdf.sheets.placed_only`: a long `=top` note ran over the slide) are read as text (paragraphs, `• `/`1. ` items, math as
  Unicode, links as `words (uri)`, a `\note<2>` carried to the kept step). Our
  `src/beamer2slides/tex/b2snotes.sty` (`notes-package` writes it) makes the PDF one presents from
  carry its notes two page widths right of each page (`notes.carried_blocks`, mode `carried`; no
  TeX on our side). All three are found where TeX set them, before any /Rotate (`notes.Upright`,
  `PdfPage.turn`): a PDF turned whole keeps its notes. A PDF with neither gets notes only when a person names the source
  (`classify`/`convert --tex`: compiled once with notes shown, pages paired by words); sync from
  such a PDF keeps each slide's base notes (`build_ours`). The notes-free `slides.pdf` is moved into place whole
  (`notes.write_slides`: another run into the folder may have it open). Scoreboard: `tools/notes_score.py`, `tests/decks/30_speaker_notes.tex`.

## What becomes native (deck.json element kinds)
Details, measurements and edge cases: docs/project-notes.md "What becomes native".
- `text`: paragraphs, bullet lists (glyph, number, ball and vector bullets with their PDF colour and
  size, `emit.BULLET_SHAPES`, `emit.bullet_level`; a rule xdvipdfmx strokes as a line at least half as wide as
  long is its filled box, `extract._rule_box`, to where its cap ends (drawing `cap`; a round one, TikZ's dot,
  stays a stroke); glyph bullets sized and shaped by their PDF ink,
  `render.glyph_ink` -> bullet `ink`/`fill`, `emit.ink_sized`, an unnumbered ball image by its ink
  too (a ball is a `small_image`: under 12 pt across, or 1.1 em of the body both ways: a poster's 17 pt
  balls); capped at the largest size of 30% of the item's letters, `emit_text.bullet_cap`; a
  dingbat label always by its ink, `SetBullet.label_icon`; an outline drawn over small images
  (the book bibliography icon) an icon, no shape (`PAINTED_SHARE`), an icon within another mark's
  width on its level; a box holding beamer's ▶ is a .pptx
  text shell (`emit_text.shell_route`), its other bullets their presets' own glyphs, which draw
  alike (`emit_metrics.PRESET_CHARS`, `tools/probe_shell_bullets.py`); a ball keeps its label's parentheses unless they reach its rim, `BALL_RIM`; numbers after nested
  glyph items are literal, emit making one list per preset; beamer's right-aligned numbers are
  placed by their right edge, "10." among "9." (`classify_paragraphs.numbers_flush`; any item label ending with a sibling's, its words with theirs, `labels_flush`); a mark
  outlined in another colour is a picture),
  inline math as runs with scripts (down from 0.10 em, up from 0.12 em, beside \tiny words 0.85-0.95
  of their size raised 0.3 em, `script_of`; a glyph of one style half an em above or below the pen
  set forward is a span of its own, `extract.SCRIPT_STEP`: mhchem's charge after its subscript; raised rings and asterisks
  become `°`/`*` at line size, primes ′ ″ unscripted too, `unscripted_mark`, a script's own at its
  size, `prime_size`; a glyph right after a script gets U+200A hair spaces for Slides' short
  advance there, `script_space`, `script_tail`, added spaces read as nothing) and Unicode,
  links (a \url wrapped after its '/' joins with no space, `link_continues`), code. Frame titles use the layout's TITLE placeholder (a title page's: the box spelling the PDF's title
  whole, which takes no author under it, only lines in the title's look or at its pitch,
  `spells_title`, `title_tail`; the body size counts the top
  `TITLE_BAND` of a page only when nothing else has words, repeated words before it,
  `classify_text.body_size`: a diagram page's letters are mostly its title's; the size most pages
  are written in beats one dense page of \footnotesize references, `page_vote`, ties to the larger;
  a \framesubtitle sets no text margin, `under_title`; a title is 1.15x
  the body, or a size step, 1.05x, as the largest words of a bar across the page top,
  `in_title_bar`: metropolis at 11pt; from one side to within 10% of the other, under nothing with
  words but the theme's, `across_top`: a progress-bar headline, a TikZ bar from the margin; never a turned text,
  `classify.upright`: the placeholder is written upright). Hanging labels are `label<TAB>text` (labels of one width
  start together like prose: they hang as numbers, codes or in a look their text lacks, set off
  by \labelsep, not a colon's space, `set_apart`; never a run-in heading wrapping back under itself);
  a description label too wide for its column (no tab) is in its list's box (`over_wide_label`); labels in a column
  wider than any of them, 2-8 em before texts in another look (acronym's list), two or more stacked
  \itemsep apart (`ITEM_STEP_EM`: a tabular's rows are a \baselineskip; closer only under labels in
  bold of their texts' face and colour, `emboldened`, and with an item wrapped or past `PLAIN_CELL_CHARS`
  or rows no plain table takes:
  a nosep acronym list) with no other row of their
  columns (a tabular's widest, one line or two under 2 em), hang their texts (`join_label_column`),
  and a line under an item's text is in its box.
  RTL (Hebrew/Arabic) is turned into logical order (`bidi.py`) and written `RIGHT_TO_LEFT` with
  mirrored alignment: a line is read whole (`classify.read_lines`, `bidi.logical_line`: the logical
  text whose UAX#9 display is the page, LRM/RLM where needed, the page's direction for mixed
  lines, `bidi.page_direction`), after PDFium's reversal and mirroring are undone
  (`bidi.visual_chars`: a lam-alef's letters shown on XeTeX's and LuaTeX's lines alike,
  `_as_shown`; a point or haraka on the drawn neighbour further right, `_mark_bases`; the text
  page's spaces at a glyph's origin no characters, `_glyph_spaces`, never merged into it by the
  backends); an RTL item's bullet hangs right of its words (`detect_rtl_bullet`; lists
  join, nest and wrap by the right edge); bidi marks take no room (`bidi.MARKS`);
  an Arabic word with one glyph its font lacks (LuaTeX's .notdef read U+FFFD: Noto Kufi has no '.') is a
  word and a hole of its line, never a display's piece (`missing_glyph_word`). Type 3 EC/LH/TC bitmap fonts are named by their TFM widths (`type3.py`,
  `calibration/tex_fonts.json` from `tools/tex_fonts.py`): ligatures, dashes, weights, TS1, T2A; a Type 3
  font advancing over 8 of its size (Ghostscript's CMMI at 0.12 Tf) is scaled to its line's em (`extract._em_sizes`). OT1's `\_` is a rule, read back as `_` (`classify.underscores`, span
  `drawn`: no page object; a bar only with a baseline under it within `UNDER_RULE_EM`, never the
  next line's; a rule beside one taken is one, `\_\_init`; found before ulem's runs, standing on the
  baseline, never under it, `UNDERSCORE_SINKS_EM`); an inline icon a line took as its bullet, or the box or ball its number is drawn on
  (`drawn_mark`), is no figure region, and a line wrapped
  under it no label (`wrapped_end` counts the bullet); a CMEX glyph hangs from its origin, so an inline `\sum` between words
  is joined to their line (`join_hanging_operators`; one whose row links reach rows a line apart
  keeps only those its ink's centre allows, `join_hanging`: a \frac's denominator above a \binom's
  '('; a \Bigl\lVert's bottom piece still holds its line; newtx's math-font neighbours: words level
  on both sides in a line of prose, the next one a thin space off, no radicand, `OPERATOR_SET_OFF_EM`; an extension glyph boxed by its font's bbox, EUEX10's 3.7 em, is
  its ink, `extract._extension_ink`; a pair of big delimiters on a line of their own around a
  sentence's \frac, `join_hanging_delimiters`) and becomes part of its formula hole, as
  an inline matrix's delimiters and rows do with the words of its row (`join_inline_matrices`:
  two words of prose there, one before it, an item's label or the row in a paragraph's flow, `in_sentence`, else
  a display: a display's \text words are none); an item that is all formula is one hole after its
  bullet, whatever italic words (`dx`) it holds: an item is never a display (`complex_or_item`);
  an item of icons alone (`\item \faStar`) is its bullet and the icons as holes (`icon_only`, `icon_item`: a bullet no icon of theirs, a free row of icons no item);
  a limit line nearer another line's big operator is that one's (`limit_gap`), one centred on it
  first (`limit_rank`: a \prod's k, 0.1 pt over the \biggr) beside it); a small line centred under
  an operator name as far down as TeX's rule 13a hangs a limit (`limit_drop`) makes the name a big
  operator (`operator_name_limits`, `name_limits`: \max_{θ∈Θ}'s display one picture, in prose a hole).
  Text the PDF hides (off the page, outside its clip, under a later opaque fill or image, alpha 0:
  5 of 9 samples) is dropped at extract (`extract.Visibility`, `PageObject.clip`, raw `hidden_text`),
  and so is a drawing or image a later opaque rectangle (four lines too, `_fills_box`) or image
  holds whole (`Visibility.buried`; a pattern fill, soft mask or blend is no cover), which render
  keeps off (`Eraser.buried`):
  Cuerna's white page fill over its art, shown by an in-place crop leaving the fill out as ground.
  A drawing's and a span's box is what its clip's box lets show, a drawing it leaves nothing of
  dropped (`extract._drawing`, `api.clip_cuts`); a cut drawing is raw `clipped` (its path still
  where it goes): no panel (a soft-masked one is: cairo's shadow), plain rectangle or diagram node (refusal `clipped`), its points
  outside meet no words (`path_points`): a \clip's fill was a panel past the page over a list.
  Side-by-side text is split only with evidence (`gutter`: `GUTTER_PROSE_EM` plus an edge aligned
  on another line; `column_edge`; asked from `GUTTER_ASK_EM` between prose words, abutting
  [onlytextwidth] columns, and under a shrunk word space, `GUTTER_KERN_EM`-`GUTTER_SHRUNK_EM`,
  and a word space before where two other rows start a column (`column_start`: a column end
  only between two such rows, and then a row a word space short of it counts as one);
  a row with a word across the gap's middle, or of another block, is no evidence, but
  another block's word starting at the right word's x is the next column's edge where both rows run on 8 em; a gap whose middle the block covers
  is judged at its free `channel`; two words with a third between join only through it, `build_lines`'
  `between`; a label starts its line past 2 em or a gutter, never a justified line's last word
  at its column's measure, `ends_justified_line`; aligned code comments are no column,
  `comment_column`; a sentence's space on a stretched line, up to 2.5 of its word spaces, is none,
  `sentence_space`: a threeparttable note under its table's column gaps; a prose word more than
  0.8 em outside a panel is no line of a word on it, whatever their colour, `outside_panel`: an
  Arabic item beside a block); rows of words of different sizes printed over each other are
  separate lines (`overprinted_rows`), words of two orientations never one row (a turned
  watermark's letter was a body word's script, `build_lines`), nor a script and a word the page
  drew lines apart (`drawn_apart`: a \LARGE watermark's) but a turned word between a row's
  words, levelled into it as a hole (`turned_between`, `level_turned_words`), and smaller words at the page foot well under or printed
  over a box join no box (`joins_box`, `printed_over`); a lone line starting where its neighbours
  (a bulleted one's: its siblings anywhere; a bulleted line by a list's lines, never page-centred,
  `LIST_NEIGHBOUR_EM`) start is left-aligned (`single_line_align`), a lone line flush with a right-aligned paragraph, or with a lone unbulleted line starting
  elsewhere (`FLUSH_RIGHT`), beside it right-aligned, one centred on the picture straight above
  it centred, no \hfill piece (`centred_under_figure`: names under photos in minipages; an icon glyph alone too, which
  labels nothing and is its own picture, `lone_icon`, `icon_figure`: a card's \faDatabase over its heading);
  lines broken by hand never join (`hand_broken`; a centred line with room for the next word
  under the widest line on its axis ends its paragraph, `centred_break`/`centred_measure`, the
  pieces' other lines kept as soft breaks, `centred_cuts`; beside other content a column is measured by
  its mates, `column_mates`; two lines ending together are a measure only with several words and
  no longer known line, nor where a hand-broken line of their run ends past them short of the next
  word (a verse, `run_above`, `wraps`), nor with nothing right of them for a line under 0.4 of the
  text width with no TeX hyphen or stretched spaces (`scrap_measure`: a TOC's section over its
  first subsection; flush right too, `left_stack`); a one-line paragraph's next line set in `HANG_EM` that TeX
  wrapped is its hanging indent (natbib's \bibhang; `may_hang`: prose, not centred, no number
  cell, no side content; and the line after it no wrap of it back at the first line's edge, a
  \parindent paragraph's, `hang_holds`; once it hangs, a line back at the first line's edge is
  the next entry, however it ends; ir `text_x0` right of `lines[0].x0`, emit's `hangs`); two
  \parindent first lines starting together are two paragraphs, `indented_pair`; a lettered 'label' set off by a word space is a word, `label_is_word`;
  the gutter veto looks only at its rows' block, `block_of`; on a panel the measure ends where its
  left pad mirrors, `inner_right`; under a figure or table whose right edge its lines end at, there
  (`ends_under_figure`: threeparttable notes); a \parindent first line ending at the measure joins the ragged
  line under it, `ends_measure`, set in `PARINDENT_EM` at most (an \hfill line is none); a line opening on a footnote mark under one is the next note,
  `opens_on_mark`, and a note's ragged line under its mark's line is judged by the wrap tests alone; the margin's fallback ignores text larger than the body; lines smaller than
  the body may stand at its \baselineskip, a size group closed before its \par, `OUTER_PITCH`; the
  next line's first word is a formula it opens on, whole to its word space (no gap under
  JOIN_GAP is one, `formula_joins`), or words TeX ties by convention, 'p.~407', 'B.~Woodworth',
  no sentence space between, `tied`; an initial before a word only where the text names people by
  initials, never an outline's 'A.' / 'B.' run, `names_by_initials`; a thin-spaced quantity's span anywhere in it, `thin_span`, `line_break_width`); classify records where wrapped lines start
  (`line_starts`: the whole first span, a space only where the page leaves one, a line opening on
  a hole at that hole) so emit measures a paragraph without TeX widths; CJK breaks anywhere but inside a kinsoku unit
  ('下，', `kinsoku_unit`) and joins with no space (`classify.cjk`), but luatexja's xkanjiskip
  between CJK and Latin (0.08-0.21 em) is a U+2006 in the Latin run (`cjk_glue.py`; inverse drops
  it, TeX sets it again); a full-width closing mark ending its line or cell ends at its ink (`extract._closing_ink`:
  xeCJK drops its blank half); a luatexja span reports 0.962 of its TeX size, which line pitch is judged
  by (`tex_size`). Font names
  map through family tables (`fonts.font_info`: `SANS_FAMILIES`, `TEX_TT_RE`, `LIBERTINE_RE`, cbgreek's
  `CBGREEK_RE`, vntex's VN in `CM_NAME_RE`;
  CM Bright's HFBR*/SFB* `CM_BRIGHT_RE`; kpfonts `kpfonts_face`, Medium its bold, Sf-/Tt- its
  sans/mono; `base_name` drops xelatex's -Identity-H; 0.6 em monos -> Roboto Mono; CJK faces -> Noto Sans/Serif JP/SC/TC/KR, `fonts.cjk_font`; a CM sans
  cut of 6 pt or less is written at weight 600 (`FontMapper.optical_weight`), drawn Regular: Lato
  has no served medium and its Bold measured 27% heavier than the PDF's stroke, Regular 6% lighter;
  deck_ir reads it (and wave 4's 800) back as a small cut, not bold; CM math
  letters stay serif among sans words, `serif_math_letters`);
  extract finds narrow spaces, letterspacing (`tracked_gaps`; tracked by `TRACK_SPACED` 0.14 em or
  more, a no-break space between letters), accent and italic-ligature overhang (`_ligature_overhang`)
  and tight tracking (`tight_tracking`: spaces against the tracking); the words on both sides of a
  glyph of another size kerned back into them (\LaTeX's A, `KERNED_BACK`) are spans of their own
  even under 0.3 em spaces (Libertine's 0.25), so the logo's hole takes no more; a Type 3 font of only codes above
  0x7F tries TS1/T2A before T1; U+2010/U+2011 are read as `-` (`extract.HYPHENS`, faces lack them),
  eurosym's e (feymr10...) as € (`extract.EURO_FONT`);
  Slides breaks after a hyphen, so line sizing takes the next word only to it (`hyphen_cut`,
  `emit.first_break`), and before an opening bracket after a Greek letter, π / [γ]
  (`emit_widths.breaks_before`, `tools/probe_script_break.py`), so emit writes a U+2060 word
  joiner there to keep TeX's word whole (`emit_widths.joined_runs`; readers drop it:
  `merge.collapse_holes`, deck_ir, inverse); a short inline formula (≤ `FORMULA_GLUE_SHARE` of its line) keeps no-break
  spaces (`formula_groups`; beamer's sans math, CMSSI/CMSSBX/CMSS8 with no math font, is a
  formula by its scripts and their nuclei, `formula_spans`; a long one is glued between TeX's
  breaks, `BREAKS_AFTER`); math letters are styled per piece (`classify.math_pieces`: italic
  per glyph, NFKC, script capitals as Unicode (STIX 1.x's Private Use ones too,
  `stix_calligraphic`), written in STIX Two Math / Libertinus Math by
  `fonts.letter_face`, and a math font's operators Lato lacks in the probed face nearest TeX's,
`fonts.OPERATOR_FACES`/`written_face`, `tools/probe_math_operators.py`; read back as their run,
`deck_ir.capitals_as_their_runs`; a relation's
  no-break space in a Lato run is U+2008, `classify_text.thick_spaces`; a word gap TeX set wide
after a sentence, a script or a formula letter is U+2008 + space where the line has room,
`wide_gap`/`widens_after`/`widened`, read back as one space by `inverse.latex_escape`; the
prose space at an edge of inline code gets U+2006s before it, `mono_edges.edge_fill`; emit keeps
a line's added spaces only if Slides sets it within 1% of its PDF width, `emit_text.within_budget`); OT1 accents compose (`compose_accents`; a mark TeX built from a glyph of its own - OT1 \accent, \c or \k after a tall letter, T1 \textcommabelow - is the precomposed letter whose advance or ink holds its ink, `extract._built_accents`), its lowered ” ’ are „ ‚ on their word's baseline (`extract._low_quotes`), `\not`
  negates (`negate`; its slash over the relation is no overprint, `graphic_holes`, nor \notin's /
  over ∈: ∉, ≇). Every text range emit writes is UTF-16 (`emit.u16`: astral math letters). A
  run inside a sentence keeps its paragraph's size (`emit.in_sentence`); leader dots and ellipses
  never set `shape_ratio`; a line of spaced dots is a leader (`classify_lines.leader_item`), never
  joined to the next, its run's dot `pitch` met by Slides' measured one
  (`emit_metrics.LEADER_PITCH_EM`, `tools/probe_leaders.py`). A multi-line box is sized from where Slides breaks its lines
  (`emit.slides_lines`, `box_lines` per paragraph), keeping `emit.LINE_MARGIN` (2.5 pt) past its
  widest line; an unmeasured paragraph never makes it narrower than the measured ones, nor one
  whose next word joins short of the widest line (it ends at its own edge) leaves the others only
  that margin. A glyph the
  page edge cuts stays text (only samples on the page are judged). Justified prose (`is_justified`,
  `stretched`: word spaces compared font by font, the last line never the longest, no hanging
  label) is written JUSTIFIED with a `\parindent` first line, and never ends past its PDF lines
  (`justified_right`, else START); a paragraph needing a nearer edge than its box's gets
  `indentEnd` (`paragraph_ends`, which `text_layout` honours), a centred one in a box of left
  ones indents centring it on its PDF middle (`emit_text.centred_indents`); an unmeasured paragraph may grow its
  box up to 1 em to keep the PDF's line count (`unhyphenated_room`); a wrapped paragraph in a face
  nobody measured whose join the box's edge passes ends between its lines (+5%) and its
  `wrap_limit` (`emit_text.unmeasured_end`); `\hfill` pieces are their own right-aligned lines (`find_hfill_pieces`; a line starting a column's edge is none);
  a `\quad` is an em space at max(0.9, word space + 0.4) em; thin-spaced digits keep NBSP
  (`thin_span`), and so do French spaces before ; : ! ? » and after « (`french_spaces`; not where TeX
  broke the line). Code keeps its columns: spaces from glyph x over the column pitch (`code_pitch`),
  line numbers a right-aligned box of their own (`split_line_numbers`, Line `code_number`; so
  are algorithm2e's beside statements, `LINE_NUMBER_SHARE` smaller and on no ball, and its
  statements no formulas, `numbered_statement`, nor an unnumbered algorithm's, a statement a
  paragraph, by a bold keyword in its block, `pseudocode_statement`; a vline on a foot is a `bare_rule`); a
  mono listing on columns wider than its glyphs (listings' columns=fixed: 0.6 em over CMTT's
  0.525) carries its block's column `pitch` (`classify_text.wide_columns`, `WIDE_COLUMNS`), a
  mono face nobody measured the advance its words show (`own_pitches`: Libertinus Mono 0.64); a
  line's baseline is the one most of its letters stand on (`Line.main`); code lines are never
  formulas. A prose line wrapped onto all-\texttt/\url words keeps them (only a code paragraph or
  a listing's first line, `opens_listing`, refuses; a \url wrapped on, one link across its lines, opens none); a code box takes only lines starting within
  its width, 1.35 em or its listing's own pitch apart (`at_listing_pitch`: scaled mono, 1.55 em; off a panel a
  blank line's whole steps, `listing_steps`, its numbers' too; a dedent on its grid); one listing's aligned
  columns, at most `LISTING_CHANNEL_ADV` advances clear through its rows, are spaces, no gutter
  (`listing_columns`: R's anova() in a bare verbatim).
- `image`: figure regions (TikZ, plots, raster images with their labels) as pictures. A bare
  `\includegraphics` keeps the author's file byte for byte when it decodes identically
  (`classify.bare_image`, `render.image_file`); one wider than 0.6 W is an image panel only with
  words set on it; pictures of a figure's size (`PICTURE_MIN_PT`) join only touching
  (`cluster_apart`, `PHOTO_TOUCH`, `photo_regions`), or through a drawing or label between them. A chart's tick rows and centred titles belong to its
  picture (`tick_row`, `axis_titles`, `axis_label_column`, `release_stranded_labels`; a label is
  12 columns, an ideograph two, with no 。，、, `short_label`); a caption
  ("Figure:") stays text, and a short line beside a photo is no label (rasters with no drawing
  within `PHOTO_CLEAR_EM`, `raster_regions`: its labels are its pixels, words with their middle
  on it; a name above it reaches into it by a \lineskip). A legend box is never a
  highlight; a drawn frame is a panel (`box_outline`); a chart's bar series are not panels. A
  figure box ends at a band drawn after it (`clip_to_bands`). A display formula is one picture
  grown to its glyph ink (`render.grow_to_ink`, CMEX ink hangs an em below its box); a bar as
  wide as one part with the other centred is a fraction bar (`typeset_fraction`: a √ box across it
  is the part its overbar lies in, a part ending on an italic letter may end 0.2 em short); hanging
  CMEX/√ signs go to the line below (`drop_hanging_glyphs`); `extension_font` names every
  math-extension font; an OpenType math font's size variant (unicode-math's display ∑, \Bigl( up,
  never \bigl: by its ink, `extract.size_variant`, a span boxed by its ink) is a big glyph as CMEX's
  is (`big_variant`, raw `variant`, `big_glyph`) for the display, limit and hole tests, never the
  hanging joins (it stands on its baseline); a radical variant is boxed by its ink but has no
  limits: a radicand's line under its overbar is its hole's (`assign_reasons`), no paragraph line
  (`build_paragraphs`). A structural formula's level bonds (a word at each end within `BOND_GAP_EM`, none
  over or under, chained to another bond or stroke, or between two compounds) are one picture with
  their atoms (element symbols and Ph, Me, Ts, R′, 13C..., `atom_text`: TikZ dashes between words
  are none), no fraction bars (`classify_graphics.chemical_bonds`: chemfig); set in a sentence, a
  hole of its line (`join_inline_formulas`, `formulas` in `graphic_holes`). A glyph a picture
  owns stays for its crop (`render.owned_by`), as does one a span left in the background owns
  inside a native line's band; a much smaller span off the baseline is a script, never a word
  (`classify_text.scripted`), and no overlay crosses a math line; a figure takes the glyphs its box holds and ignores
  words it only grazes; a stroked arrow head reaches its mitred point (`miter_reach`); ulem chains
  are underlines, and a lone hairline under words stays in the background; overlapped pieces are
  one symbol (`compose_symbols`); an accent over a Greek letter is a hole (`accent_beside`);
  adjacent holes are one, a span a hole holds already a formula segment of its own (a button's label
  after "(1984).", `formula_holes`), and a cluster of holes' pieces (two `\item[\faTimes]` labels) no figure; icons are never formulas (each its own hole, the digits after it words: `formula_holes`); a bulleted or labelled line is no display
  however mathy (`math_kind`: `\item $n = 10$`, "2: while lo ≤ hi do"); an italic statement's
  "is", "as" are words, not math letters (`classify_text.italic_word`); an item's formula wrapped alone is the item's
  (`wrapped_formula`) but its own paragraph (`wrapped_formulas_apart`), one hole when it has no
  prose and holds symbols Slides was never measured on (`unmeasured_symbols`; an operator
  written in its measured face, `fonts.written_advance`, is measured, as in `guessed_chars`); a long arrow
  (⟶ ⟹ ⟺ ↪, mhchem) is a hole at its PDF length, its labels in its picture (`long_arrow_groups`),
  and a display formula's arrow labels, words or not, are in the formula's picture; a mark stacked
  over a relation (iid over ∼, `\doteq`) is a hole with it (`stacked_marks`: script size, or a lone dot), no other line's hole's;
  one in an item's own line, or a lone combining mark (`\vec`), a hole with its glyph (`stacked_pieces`);
  a matrix's or cases' rows at its delimiter and a few words in its column (a row's after its value,
  "0<TAB>otherwise.") are the display's
  (`same_formula`: digits in sans math are no formula alone);
  a figure label beside a column is no line (`figure_label_apart`), nor one of a row of like
  labels a plot title (`in_label_row`). A list's balls and a photo under a hole stay whole
  whatever box reaches them; a hole's picture on a photo is its glyphs on a clear ground
  (`render.on_picture_ground`); a crop leaves out glyphs another picture owns when one of the two
  is a hole (`render.others_glyphs`), and is not grown to their ink; icons grow to their ink, and every crop reaches the ink of the glyphs
  it takes from the background (`render.reach_held_ink`, `holds`: italic overhangs, hanging pieces); a line crossing a picture's edge keeps its
  crossing rows in the background (`picture_crossings`). A figure whose 3+ strokes end on words
  beyond its box stands on its caption: a plain picture, no overlay (`classify_figures.stands_on`;
  caption lines its box holds count, `caption_above`, and are given back to the caption before
  paragraphs, `release_held_captions`, `StandingFigure`);
  a diagram's segments inside a filled node are drawn after the nodes (`on_filled_node`); a smaller
  glyph raised 0.3 em over its words is a footnote mark, no label (`classify_text.footnote_mark`);
  a list number or letter is \labelsep off its words (`ENUM_SEP_EM` 0.47 em, of the body above it,
  more than a word space, `ENUM_OVER_SPACE_EM`) or beside a sibling
  label (`enumerated_beside`): "3. März 2027" set off by a space is a date.
  A figure crop over words the layout carries (`on_layout`) is see-through where it paints
  nothing (`render.crop_ground` `in_place`, `clear_in_place`): the footline shows through it.
  Links: a picture a link fills (each half the other), or one as wide holds (its line's height), carries it (ir `link`,
  `classify_model.picture_link`; emit's `updateImageProperties`, deck_ir's `TargetImage.link`; read back in its
  `snapshot.shape_style`, so a relink is a deck edit; a base with no link read compares none, `style_hash_against`), a
  hole and its run its glyphs' (`common_link`); a cluster whose pieces each lie in a link is one
  picture per link (`link_pieces`: stacked beamer buttons), and one under `PICTURE_MIN_PT` a link
  fills is no background; a diagram node whose words share a link has it on its shape and label.
- `table`: text framed by rules (or rule-less `plain_tables`: two rows in 4+ edge-aligned columns too, `two_rows`; a line of 3+ cells is no labelled item, `table_row`), with borders, merges, fills. Column
  widths come from measured Slides advances (`emit.slides_width`, `fit_columns`) so no cell wraps
  and the table does not grow over its caption; classify cuts a spanning chunk at word gaps when it
  lines up with the other rows; a head over a partial rule (\cmidrule) spans the columns it
  covers, its words too narrow to say so (`TableRows.chunks` `ruled_head`). Rules wider than half the page with rows of cells between them are
  a table's, not theme decoration (`table_hairlines`; a filled one up to `rule_limit`, 1.5 pt or 0.15
  em: a [20pt] \toprule is 1.55 pt), a ruled algorithm float's never (gaps after
  "n:" line numbers or before ▷ // comments are no cells; under half the page its rules are hairlines,
  `pseudocode_rows`); boxes stacked with a wordless gap closed
  by uprights are two tables (`classify_graphics.stacked_boxes`); a lone \hline under a head row of
  cells over two rows standing under them is the table's (`head_rule`; its figure region over those rows, `head_table`; however wide, `table_hairlines`). A monospaced cell's words are
  one column apart, on their font's grid (`word_space`, `on_grid`: \tabcolsep is off it); an icon glyph with no
  Unicode is a picture over its emptied cell, or beside its words over a Roboto Mono hole in them (`icon_cell`),
  an inline \includegraphics between a cell's words the image over a hole between them (its stand-in span,
  `classify_model.stand_in`; one in a diagram label keeps the diagram a picture; emit refuses a run holding
  U+FFFC, `ir.INLINE_PICTURE`, and junk_text reports one), moved where Slides sets the cell (`emit_tables.cell_picture_shifts`; `ReadTable`; any other U+FFFD keeps the
  table a picture); a figure region a table's rules share with icons beside it is only those
  (`beside_tables`). Column heads turned to fit (\rotatebox{90}) leave their cells empty under
  turned text boxes (`rotated_texts`), sloped ones (60°) under icon pictures of their line
  (`column_head`, `classify_turned.sloped_lines`). A plain table's row stands on one baseline
  (`one_baseline`); a lone line under a blank first cell continues the cell only when it runs on
  (`TableRows.runs_on_below`). Two chunks of a row whose gap every other row's ink runs across
  unbroken are one cell (`TableRows.covered_gaps_joined`: an S column's {$f$ / \si{\hertz}} head over
  its digits). A wrapped `p{}` cell is one cell of several
  lines (`row_lines`, `wrapped`), its column wide enough for each PDF line (`emit.wrapped_width`);
  a row of next lines in every column, the first too, continues when one ends on a broken word or
  a full justified line (another line of other words ends there, `full`) and each runs on
  (`broken_or_full`, `lettered`; a stretched one-space line to its edge, `TableRows.over`),
  never across an \hline (`ROW_RULE_DEPTH_EM`). A cell broken by hand (\makecell, \thead) is
  one cell of its lines joined by soft breaks, its row one row, the cells beside it centred on
  its lines (ir `middle`; `TableCells.join_broken`: only where a `|` segment runs once over the
  lines, or they stand closer than the table's rows, `HAND_BREAK_PITCH`; never across a rule;
  emit sizes it by its widest line, `emit_tables.lines_width_of`).
  A table wider than the page shrinks to fit, never below 0.75x (`emit.TABLE_MARGIN`). Cells shaded
  edge to edge are a table (`fill_grid`), and a node a rule splits is no diagram node
  (`splits_cells`); a column's head and body keep their own alignments (`head`, `body`); a wrapped
  cell's column stays below its line plus the next line's first word (`wrap_joins`); cell runs are
  never reshaped (`cell`). Wrapped items of side-by-side lists are not a plain table. Wrapped
  cells take the least width keeping the PDF's line count (`emit.wrap_window`); justified X cells
  are JUSTIFIED (`justified`); a centred table grows both ways (`table_shift`); rows are laid out
  at their own size (`row_sizes`); a flush merged cell keeps its indent (`merge_x`); only a
  `\multirow` cell loses its top margin (`middle`). Rows shaded by bands of their own sit on
  them (`bands`); a measured column gets its words plus `WRAP_MARGIN` (8% only unmeasured); an
  overfull table's rules run off the right edge, but no table ends past the page: its columns close
  up to their words (`emit.squeezed_columns`), text as large as fits down to 0.75x, and one that
  cannot fit stays a picture (`table_fits`); a
  siunitx dash is a `centred` cell; cell accents compose (`span_runs`). A justified wrapped cell
  keeps each PDF line whole (`emit_tables.held_lines_of`); between two vertical rules stretched
  spaces split no column (`TableRows.stretched`); a cell's inline \frac is num ⁄ den, its bar no
  rule (`cell_fractions`, `fraction_slashes`); LM Sans's square \textbullet is '▪' (`square_bullets`).
  A cell's \sqrt{x} is √x on its row (`cell_radicals`); a rule inside a table along no whole cell
  keeps it a picture, a dashed one's dashes (arydshln) one solid rule (`dashed_rules`). An
  itemize in a p{} cell is one wrapped cell, its marks characters, a ball theme's balls '•'
  (`TableRows.find_items`, `item_ball`; a lone mark joins its word, never the row's other cells,
  `chunks_of`); a p{} cell's loose justified line between no walls is one line (`loose_line`:
  spaces alike, ending at the column's edge).
  Convert brings tables empty in the .pptx with their own cell margins (`emit.pptx_table`) and
  fills them through the API, so rows keep the PDF pitch (a cell run with its link, a #page=N one to its
  slide, underline and strikethrough, `table_requests_of(page_slide)`). The base records those margins
  (`table_margins`); sync refills such a table in place when its words or place changed, or rows and columns that
  inserts beside a neighbour can give (`sync.table_refill`, `table_steps`), and otherwise creates an API table (`DeckPlan(pptx_tables=False)`).
- `diagram`: node/line/arrow clusters as grouped shapes, connectors and labels (`diagram_from`).
  It refuses (the drawing stays a picture) when a node holds other text, or nodes cross (a badge
  under `BADGE_SHARE` of a box on its corner does not cross) (simple math and scripts are runs,
  as in cells; a script is on its letter's line, `classify_figures.text_rows`/`scripted`; a free
  label's accent glyph over its letter is that label's, `accent_over`; a left card's or a wrapped
  cell's rows drop TeX's hyphens and keep a compound's, `classify_text.line_end`; a rule the words
  took, an OT1 \_ or an \underline/\sout, `decor_ids`, is no tip, bar or line of it, and emit writes
  a label's underline, strike and highlight). What
  a box holds that no shape says (a logo or photo, vector art under `ART_SHARE` of it, an
  icon-font glyph, a big operator, fraction or radical; an icon on an arrow) is a picture the
  diagram holds: an image `anchor`ed to the diagram, written before it (`diagram.pictures`),
  grouped in its box's group over the box and under its words (`emit_diagrams.HeldPicture`,
  `holder_of`), one the labels lie on left at the back (`grounds_nodes`); sync z-orders only those
  it creates. A flat bar in a box is a rule, not a tip (`FLAT_BAR`). Torture: `tests/decks/31_box_diagrams.tex`,
  `BOX_BOARD` in `tests/test_diagram_score.py`. A turned ellipse,
  rectangle or rounded box and a sloped label carry node `rotation` (degrees clockwise, bbox the
  unturned box; `classify_turned`, `classify_shapes.turned_shape`, `emit_diagrams.turned_transform`,
  sites turned by `site_point`); a redrawn node keeps its label on the top copy. See-through (opacity, blend) drawings and clusters of more than `MAX_PLAIN_RECTANGLES`
  rectangles stay pictures; elbows are written |- (a -| one from its other end); a panel under a
  stroke drawn after it stays in the background (a frame's own rules excepted; a rule inside it
  clear of its edges, a footnote's or \tcblower's, is a rule shape over it, dashed a picture,
  `inner_rule`). Every refusal
  names its reason (`classify_state.Refusal`, `tools/diagram_score.py`). Node presets beyond the
  box (CAN, CLOUD, polygons, punched tape, pill; a split rectangle is stacked nodes; a filled
  closed four-line box, mdframed's TikZ frame, a RECTANGLE, and a fill-only one along the top
  and sides of such an outline, a line of words tall with words under it, its frametitle band,
  `title_band`: no plot region or progress bar; a fill-only box painted alike 0.1-1.5 pt inside
  a larger one, tcolorbox's attached boxed title, one node outlined in the outer fill,
  `filled_frames`, `labelled_boxes` holding both) are
  `classify_shapes.preset_shape`, their `adjust` carried by .pptx templates; connection sites are
  Google's, measured live (its CAN has five). A curved stroke is a chain of ARC template copies
  (`curves.path_pieces`, line `sweep`): custGeom would lose its arrow heads; an arc whose turned
  copy's frame leaves the page is an upright copy, stretched copies, or fine chords
  (`emit_diagrams.arc_on_page`). Nothing emit writes reaches past the page where its words
  allow (`emit_text.on_page`, `flush_right`; lines nobody measured by their PDF extent and a pad, `page_reach`, right-to-left ones on the left, `page_reach_left`; a quarter-turned text in the page its own frame sees, `own_area`; `test_elements_lie_within_the_page`). Dashes come from the
  PDF (drawing `dash`, `classify_figures.dash_style`); circle/square/diamond tips are heads; a
  head over `TIP_SIZE` (TikZ's grow with the line, 9 pt ultra thick) is one when drawn right after
  its line (`HEAD_ORDER`), at its end, mirrored about its axis and pointing (`head_on`,
  `classify_shapes.head_shape`, up to `HEAD_SIZE`; `arrow_shaft` too); ->>'s second head is
  dropped (`stacked`), a |-| bar is a short line (`bar_at_end`; `tests/test_grown_heads.py`).
- `shape`: opaque panels such as beamer blocks (title bar + body built to survive resizing; a neighbour block's soft-masked shadow is no panel its shadow would fall onto, `blocks`).
  Render keeps a panel showing its fill on 90% of its samples clear of text, pictures and the shapes
  kept over it (`render.keep_visible_shapes`, top down: a titled tcolorbox's frame under its body;
  seen mixed through a translucent one, `Veil`: a jigsaw ring frame is none; none under a dropped shape that shows;
  judged through images no element takes (`_taken_images`) drawn under it or opaque over it, page object order,
  `PaintOrder`: tcb's beamer skin's body shadings, a background template; one see-through over it, a watermark, is avoided; a pattern piece ordered by its fill, raw image `drawing`; one of unknown order judged through only when larger than the shape).
  A jigsaw frame, one path of its box and a hole per inner part (Quarto's callouts), outlines its box
  (`classify_model.ring_holes`: holes closed, nested, apart; a bar series' are side by side) and stays
  in the background around its holes' panels.
  Frames (`frame_of`): a fully framed box (`\fcolorbox`, tcolorbox, `frame=single`) is a panel
  with an outline, a partial or bare frame rule shapes (`rule_frames`; the only two rules of an
  extent around code starting where they do are frame=lines/tb, `lines_frames`, `framed_listing`,
  never a table's: a tabular starts \tabcolsep inside them); `emit.grown_panels`
  widens a panel as far as its Slides words run past min(left pad, PDF right margin, 0.5 em), its
  frame panel with it. A `\colorbox` alone on
  its line is a panel, inside a line a highlight padded by no-break spaces.
- Decorations on words: underline/strike/highlight runs (ulem's pieces chained: \uuline's overlapping
  ones, \dashuline's at one pitch, `dash_gap`, its first dash up to a pitch after its words: leaders); words on small graphics and complex inline
  formulas become **holes** (no-break Roboto Mono spaces) with the picture placed over them by
  measurement on scratch slides (`emit.measure_places`), predicted from the measured advances
  before the hole on its PDF line (`emit_holes.slides_hole_x`, the paragraph as its box holds it
  `emit_text.held_paragraph`); a `\boxed` formula's rules are a box (`classify_graphics.box_edge`),
  a raised radical its span's (`render.RAISED_SLACK`); a literal list number moves the recorded
  `line_starts` with it (`literal_list_numbers`); a lone turned glyph in a level line's gap (⟳ of
  `\circlearrowleft`) is a hole of that line (`join_turned_glyphs`), and so is an `\includegraphics`
  icon a word space from words on both sides, its picture the image (`join_inline_pictures`, a
  `drawn` stand-in span; two lines its gap split join unless an edge is a column's; one opening an
  item after its ▶, number or ball joins them, `item_marker`); graphics drawn at words (tikzmark arrows,
  braces) are **overlays** anchored to their text and stretched to the words Slides sets (a
  diagram's labelled boxes' corners meet no words, `labelled_boxes`: a box row under a paragraph
  stays native; a diagram made an overlay is refusal `at_words`).
- Theme: the most common background goes on the master, shared decoration onto layout pictures,
  layouts' placeholders get the deck's title/body style, frame counters ("3 / 9", "Slide 3 of
  9", `FRAME_COUNTER_RE`) become per-slide text, a one-slide deck's too (a band line whose number is
  the page label, no non-theme words right over or under it (a table's column), `frame_counter`; a footline badge is no
  figure for it; a counter's number is the page label, out of a total or changes where it stands,
  `counting_texts`: a footline \date is none); theme text on half a page size's slides or more, the
  others holding no theme text there (a [plain] frame), is per-slide text too, never U+FFFD or
  icons: a layout would print it there (`furniture_texts`).
  Words on different theme artwork or logo boxes are different lines (`artwork_of`; only artwork
  filling its box, `fills_its_box`: trigon's triangle's slope split ▶ from its words), small words
  on edge artwork theme text where its fill paints (`fill_paints`, raw `even_odd`); footline
  boxes beside band artwork are theme; runs of words repeated whole at one place in the header
  or footer band, or on artwork running down a side (`side_artwork`: a \small sidebar, under a quarter of the page wide; there only runs on every page in one colour, its changing section list staying words), or wholly in a side
  margin (`MARGIN_SHARE`: cgauss' nav icons, never a list's mark or number - a bare
  label not the page's, anything on a ball image, `MARK_SIZE`: Madrid's [t] enumerates -, nor on pages whose own words start
  further out or stand on its baseline (a listing's numbers), `outside_text`; a turned icon of it no turned box, turned furniture words still one; its page number `PAGE_NUMBER` a counter), on half
  the frames are the deck's furniture, theme whatever their size (`classify.furniture`, a \tiny
  body), and so is one twice the body or larger, or larger and `faint` (under 2:1 to its ground), drawn before each frame's words, some over it (`underlay`: a background
  template's watermark, a layout text under them; a faint texture's rows together, a row a page
  draws otherwise ending no opening, `_look`), even where a figure holds them, unless every figure
  holding them lies in the band (a logo's words, `logo_words`); faint icon glyphs, 20+ of one look
  on 3+ rows of their own (a quarter at most on words' baselines: no table's), are furniture on any page (`texture_glyphs`: cgauss), no artwork, underscore or
  turned glyph's host, and theme text whose runs say nothing stays in the background, never on a
  layout; one moving at most half an
  em across slides is one layout text (`shifted_theme_texts`). A stroked border framing the page (an outline or four
  edge lines within `PAGE_FRAME_INSET` of every edge, `classify_graphics.page_frame`) is taken
  out of the page classify reads, as its ground is (as a graphic every line became a figure
  label), and so is art under 2:1 to its ground drawn before the first word that shows (raw
  drawing `words_before`, `faint_paints`; a faint fill outlined round the page too, `faint_art`:
  trigon cyber's network, concrete's chalk panel; no opaque panel box, nor a piece within
  `ART_APART` of a drawing that shows: the navigation symbols' fills, nor a fill or closed
  outline with a word that shows on it: a pale Venn diagram); a picture covering the page (`render.PAGE_GROUND`: \usebackgroundtemplate, a shaded canvas)
  is its ground, no decoration (each small line on it was theme text); one over half the page and under
  its middle (a 4:3 picture on 16:9) holds no theme text either (`text_ground`). A layout gets no decoration cut out over more than `render.DECORATION_HOLES` of the
  page where most of its backgrounds show decoration (slide content, etched into new slides).
- Everything else (display math, theme decoration) stays in the background picture.

## Google side
- GCP project `beamer2slides` (personal Gmail), Slides + Drive + Docs APIs. OAuth consent is
  **External / Testing**: refresh tokens expire after 7 days and need a browser consent again.
- Auth: `google_auth.py`, scopes `presentations` + `drive.file`. `client_secret.json` and
  `token.json` sit in the repo root, git-ignored. **Never print or commit their contents.** An
  installed package looks in `%APPDATA%\beamer2slides` / `~/.config/beamer2slides`;
  `$B2S_CLIENT_SECRET` / `$B2S_TOKEN` override.
- **`googleapiclient` is imported by `gapi.py` only** (extra `[google]`); `HttpError` is bound there
  once. Never import the client library at module scope anywhere else (`tests/test_gapi.py`).
  The calls we make are Protocols in `google_types.py` (keywords checked, `execute(Request[T]) -> T`);
  a new call is added there first (docs/typing.md). Every batchUpdate request is a typed
  `SlidesRequest`/`DocsRequest` (the bodies take nothing else; payloads from the discovery docs,
  checked by `tests/test_google_schema.py`, `EXEMPT` saying why we differ); a part read back into a
  write is parsed where read (`typed_part`, `slides_text_style`...), readers narrow by kind, and
  a request is JSON again only for a file or a test (`slides_json`, `part_json`).
  `presentations.get` answers a `Presentation`,
  walked with `object_id`/`children`/`all_elements`/`part`; JSON becomes one only through
  `presentation(o, where)`, and a reader still typed `dict` gets `as_json(answer, where)`.
- `google_auth.use_provider` / `use_services` inject credentials or ready clients **per context**
  (ContextVar); a worker thread inherits nothing, so resolve credentials on the calling thread
  (`credentials_for_threads`).
- **Every content download goes through `net.download`** (picture signatures, thumbnails, read-deck
  pictures, `source_url`, Doc pictures, `fontfetch`'s google/fonts files); `google_auth.use_fetcher` /
  `AgentContext.fetch_google_content` let a caller own it (resolve with `fetcher_for_threads` on
  the calling thread; a refusing fetcher is no font fetch). No new `urlopen`; tests install a
  fetcher (`fetcher` fixture), not monkeypatches.
- **A deck's pictures need no URL fetch** (docs/sync.md "signature"): what this run uploaded is
  signed from its file (`snapshot.upload_signatures`, aspect within 1%); a live picture whose URL
  changed is `unchecked` and read only when the plan depends on it (`Sync.pictures_in_question`,
  `merge.pictures_unchecked`); reads go through `deck_pictures.LivePictures`, download else one Drive
  `.pptx` export paired by page/drawing order and titles. `Sync.plan` is the DeckPlan, the merge
  is `Sync.merge_plan`. `--no-downloads` / `$B2S_NO_DOWNLOADS` / `net.no_downloads` refuses every
  download (places predicted, no `fidelity`); `net.downloads_off` lets a site skip its setup.
- **Where Drive files land**: every `files.create`/`copy` body goes through `drive_folder.place`
  (`--drive-folder auto|none|ID`, `$B2S_DRIVE_FOLDER`, `AgentContext.drive_folder`). Default
  `auto` = the app's own "beamer2slides" folder (appProperty `b2sHome`; refused -> `none` with a
  warning); `none` = root, a base/backup beside its file. A thread that creates files carries the
  spec over (`guard.WayBack`). Offline tests run with `none` (conftest), live ones with `auto`.
  Backup copies go into its "Backups" folder (`drive_folder.backup_parents`, `b2sBackups`) and
  each new one trims the deck's copies to the newest `guard.DRIVE_BACKUPS_KEPT` (3; the rest to the
  trash, `trim_drive_backups`); base files are named for the app, never the deck
  (`snapshot.base_name`, `doc_sync.base_name`), so a search for a talk finds the talk.
  **Hidden storage** (`--hidden-files off|deck|pptx`, `$B2S_HIDDEN_FILES`, `drive_folder.use_hidden`;
  off by default): bases and backups go into Drive's appDataFolder, which the UI and search never
  show; scope `drive.appdata` asked for only then (`google_auth.wanted_scopes`; a token loads with
  its own granted scopes, `token_scopes`). `deck` = a native copy (`guard.hidden_copy`, ids kept),
  `pptx` = its .pptx (`hidden_pptx`); a base moves in on its next store (`BASE_HIDDEN_PROPERTY`, the
  visible one trashed after the repoint); whatever the space refuses stays visible with a warning.
  Restore: `tools/deck_backup.py restore --hidden ID`.
- **Fonts without internet**: a local google/fonts copy (`$B2S_FONT_SOURCE`, `fontfetch.use_source`,
  `AgentContext.font_source`), or font files handed to adopt (`--fonts`, `deck_adopt(fonts=)`,
  .ttf/.otf/.ttc/.woff/.woff2 named by their name table, `fontfiles.py`, `adopt.use_fonts`).
  What adopt still stood in for is reported (`ctx.missing_fonts`, agent `data["fonts_missing"]`),
  and so are pictures the deck would not give: cropped from the slide's thumbnail
  (`deck_fills.recover_pictures`, turned ones sampled upright; a lost background picture
  `background_from_thumbnail`; `picture_source`, `data["pictures_from_thumbnail"]`, a `% picture
  from the slide thumbnail` comment), left out only with no thumbnail (`adopt.pictures_missing`). A .pptx the person downloaded brings them with no
  download (`adopt --pptx`, `deck_adopt(pptx=)`, `LivePictures(pptx=)` taken first, no Drive
  export; a saved target through its presentation.json, `deck_ir.pictures_from_pptx`).
- **Offline adopt = live adopt** (`deck_files.py`, docs/agent-tools.md "Everything, preloaded"):
  `deck-files --deck ID --out DIR [--zip]` saves presentation.json, thumbnails/ and recordings
  of every download (pictures/, google-fonts/ incl. 404s, made under `adopt.no_machine_fonts`
  with a fresh font cache and `fontfetch.watching`). `adopt --deck DIR|ZIP` replays them over the
  fetcher (`replaying`), recorded pictures before a .pptx. Each part is also its own argument
  (`--thumbnails/--pictures/--google-fonts`, tool params), labelled by `deck_files.PARTS`; the
  report is `found["offline"]` / `data["offline"]`. A deck given as files runs with no credentials
  (`@tool(local=(job, kw))`, a refusing provider). Keep the parts' words in `PARTS` only.
- `presentations.create` ignores `pageSize` (always 16:9), hence the .pptx route. `createImage`
  needs a fetchable URL and letterboxes. Object ids are 5-50 chars. `getThumbnail` LARGE = 1600 px.
- **Drive converts a .pptx only up to 100 MB** (`emit_upload`): convert's and sync's staging
  pictures are totalled first; past `PICTURE_BUDGET` (90 MB) the largest go up at the size they are
  shown at (`SHRINK_STEPS`, photographs as JPEG, `photographic`; never one with alpha; a grey or
  CMYK one through its ICC profile to untagged sRGB, an RGB one keeping its own, `in_rgb`), under
  `upload/`, named in a warning and in emit.json `uploaded` / `Sync.uploaded`, whose files the
  signatures read; under it the .pptx is today's byte for byte; what cannot fit is `PptxTooLarge`
  (agent `refused`) before any upload.
- Emit robustness: a refused batch is retried per slide, then per element, then the deck is rebuilt
  once with pictures of refused regions (`fallback_pictures`). An element emit cannot even *plan*
  (a field its producer never wrote) is the picture of its region too, with a warning
  (`DeckPlan(contain=True)`, `upload_plan`, emit.json/`state["contained"]`); the offline suite sets
  `B2S_EMIT_STRICT` so it raises there instead. DeckPlan parses each element
  (`emit.parse_slide_element`, rendered when its slide has `background`), so a missing field is an
  `IRError` contained the same way; text and shapes are planned from `emit_model`'s records
  (`SetText`, `SetShape`; derived fields such as `in_sentence` live there, never in the IR), dict
  callers through thin entries (`text_box_requests` -> `text_box_requests_of`); tables, diagrams,
  holes/overlays and the theme too (`SetTable`, `NodeLook`, `HoleText`/`Anchored`/`Place`,
  `ThemePlan`/`MasterPlan`/`PlaceholderStyle`); a function handing back the caller's elements keeps
  their type (`emit_model.ElementDict`, `merge_blocks`); DeckPlan declares its state (`deck`/`merged`
  JsonObject read through `plan.slides()`, `contained` a list of `emit.ContainedEntry`); the
  Google-facing functions take `google_types` services, and the rebuild preflight is a
  `Preflight(presentation_id, found)` record through `plan_rebuild`/`look_again`. A test patching a planner patches
  `emit.text_element_requests` / `shape_element_requests`. Sync and `adopt_sync.convert_source` plan the same
  way (`sync.planned`, report `contained`); a base element unchanged since takes its picture's form
  in the base (`sync.base_as_contained`), so nothing churns. Slides `mark_emitted` cannot compare
  are warnings (`Unread`, `context_unread`), raised under `B2S_EMIT_STRICT` on the new side only.
- Re-running `convert` into the same folder rebuilds that deck in place (same URL); `--new-deck`
  makes another. **The rebuild guard** (`guard.py`, docs/sync.md "Never lose deck edits") refuses
  when the deck was edited, has no base, or came from another PDF, and a forced rebuild keeps a
  backup first (`--backup`, `tools/deck_backup.py`). A .pptx restore brings content back but not
  object ids, so sync refuses a recovered deck. A base older than picture signatures (2026-09-17)
  cannot clear a reissued picture URL: still refused, but said as such (`guard._unverifiable`).

## Usage
```
python -m beamer2slides classify deck.pdf   # raw.json, deck.json, debug/ overlays
python -m beamer2slides convert  deck.pdf   # + backgrounds/, figures/, Slides deck, emit.json (--debug: debug/ too)
python -m beamer2slides fidelity deck.pdf   # thumbnails vs PDF: fidelity.json, fidelity/diff-NNN.png
python -m beamer2slides sync new.pdf --deck <url|id|out folder> [--dry-run] [--take-source ID]
python -m beamer2slides pull --deck <...> --tex main.tex [--apply]
python -m beamer2slides adopt --deck <...|files dir|.zip> --tex main.tex
python -m beamer2slides deck-files --deck <url|id> --out DIR [--zip]   # everything adopt reads, for offline
python -m beamer2slides label main.tex [--apply]
python -m beamer2slides notes-package [--out DIR]   # b2snotes.sty: the PDF carries its speaker notes
python -m beamer2slides docs push|sync|adopt ...
python -m beamer2slides playground
```
Outputs go to `out/<pdf stem>/`. Diff PNGs: red = only in PDF, blue = only in Slides, black = both.
Releases: bump `version` in pyproject.toml, write `docs/releases/<version>.md`, push to main; the
`release` workflow tags the commit and publishes the GitHub release (a cloud session cannot push tags).
Debugging classification locally: `debug/slide-NNN.png` (element boxes over the page; a run that
draws none, or fewer pages, removes an earlier run's, those names only, `debug.clear_debug`).

## Sync, pull, labels, adopt (docs/sync.md, docs/labels.md; history in docs/project-notes.md "Usage")
- **Sync** merges a new PDF into an edited deck, three ways: base = what convert wrote
  (`<out>/sync/base.json`, Drive-first via `appProperties.b2sBase`, stored gzip and read in either form,
  `snapshot.stored_base`/`read_stored_base`; the folder copy a cache).
  Modules: `identity.py` (slide/element keys), `snapshot.py` (read-back, base), `merge.py` (pure
  planning), `sync.py` (writes with `requiredRevisionId`, re-plans on a mismatch; pictures via a
  staging deck deleted after use). Objects carry `b2s:<slide>/<element>` alt-text titles (never
  on groups). Element keys pair by text, geometry, a shape's fill (`identity.look`) and a figure
  across diagram/image (`FIGURE_KINDS`). Text merges paragraph by paragraph, unequal counts through
  a line diff3 (`merge.paragraph_merge`); only a paragraph both sides rewrote is a conflict. A
  table merges cell by cell, an icon cell's hole one no-break space on all three sides as a text
  box's (`merge.predicted_cells`, `collapse_holes`); its width clashes with no word (`cell_merge`).
  The planners read typed values: `sync_model.py` records (`Base`, `SlideEntry`, `ElementEntry`,
  `DeckRead`, `ReadBack`; keys `SlideKey`/`ElementKey`/`ObjectId`), parsed where sync reads them
  and written back byte for byte; `merge.plan_merge_of` returns a `MergePlan` of records
  (`plan_merge` the dict entry); `refit.plan` takes `RefitJob`s, `text_layout.layout` a `Layout`.
  snapshot builds those records and sync reads the MergePlan and `Work` records (its state declared
  in `__init__`); its result is `SyncResult`/`SyncReport` (JSON only through `sync_result_json`,
  written only by `write_reports`), `build_ours_of` returns `Built` (`ours_json` the merge's view),
  crash recovery is `Recovery`/`Heal`, `merge.has_writes_of` has_writes on the typed plan; theme_sync's base theme is a `ThemeRecord` (`theme_record`/`theme_json`), its side
  a `ThemeSide`, its merge a `ThemeMerge` of `Wrote`s. `guard.check_rebuild` parses the base
  (`sync_model.base`) and surveys it through merge's `*_of` entries; a base that does not parse is
  refused (`unreadable-base`); test bases come from `tests/made_bases.py`, never partial dicts.
  emit.json is `emit_state.EmitState`, written only by `emit_state.write`; `emit.emit` returns
  `Emitted(state, deck)`, the base made from its slides (`snapshot.converted_base`).
  `devtools/layout_oracle.py` reads `Base`/`DeckRead`/`SlideEntry` and returns `Finding`s.
- **A base's picture is its bytes, not its name**: every sync renders into `<out>/sync/ours` under
  the same names, so base pictures are found by the hash the base read (`snapshot.BasePictures`
  over `picture_folders(out)`) and held out of the next render's way first (`hold_base_pictures`);
  one found nowhere reads as changed, never refreshed.
- **A sync killed anywhere loses nothing**: deletions last, a `pending` marker records what a run
  creates, the next sync sweeps duplicates; batches are cut between slides (`sync.Blocks`). Fault injection: `B2S_FAIL_AT` (`faults.py`).
- **A decision the base does not record reverses itself**: whatever a sync decided to keep (a unit
  or slide the source removed, the deck's own slide) must be written into the base.
- **A box can change with its neighbours**: sync diffs what emit would write, not only the IR.
  `sync.mark_emitted` emits each changed slide from the base's IR and the new one
  (`emit.slide_emission`; ids, links, z-order normalised, measured places left out) and marks an
  unchanged or moved element `width`/`placed`/`emitted` (`identity.CONTEXT_FIELDS`). Group or
  placeholder-role changes can't be written by recreating a unit: `build_ours()["context_unwritten"]`.
- **Both moved it**: a unit the source rewrote and the person moved or resized takes the person's
  move and size on top of the source's new place (`sync.carried`, geometry mode `delta` always); a
  reported conflict (`merge.GEOMETRY_CARRIED`), held by the loss oracle (`geometry_not_carried`).
  An absolute "deck position kept" let the source's reflow run into the person's box.
- **Merged text into a recreated box** (`refit.py`, `text_layout.py`): after the overrides, formula
  pictures follow their holes into the words as written, and the box and a block panel under it
  grow as emit would size them (a panel only as far as the strip below is clear, else reported);
  only the text change is corrected, never the person's geometry. The base records these steps as
  the converter's (`reshape_base`, noted `refit` on the read-back; the report lists them under
  `refit`). Slides applies a RELATIVE transform to a group's child **in page space**, so a step is
  written as it is; a picture's move is measured in the converter's box and the person's edit put on
  top (`refit.carried_step`). `text_layout` is also the layout oracle's line model.
- **Theme sync** (`theme_sync.py`): `base["theme"]` records what convert wrote on the master and
  layouts (fill, decoration pictures, placeholder styles, header/footer words `texts`,
  `plan_texts`); sync merges them three ways, the theme batch first. Slides drops a run property equal to the inherited one, so old placeholder styles
  are pinned onto converted slides *after* the layout write (`inherited_pins`). An old base leaves
  layouts alone with a warning. Group or placeholder-role changes sync can't write are warnings.
- **Frame labels** (`\begin{frame}[label=x]`) are the only slide identity that survives compiling.
  A label written twice reaches the PDF as *no* label (hyperref keeps the first). `label` writes
  missing labels; it never renames or resolves duplicates. When a label moved between frames,
  `identity.label_moves` says `moved`/`unsure`; an `unsure` slide is held back, not written.
- Conflicts carry ids (`merge.conflict_id`); `--take-source ID` writes the source's version of one
  (only for what something *says*, never existence or identity).
- **Pull** (deck -> `.tex`): `deck_ir.py` reads the deck, the loop compiles, classifies, compares
  (`compare.py`) and translates residuals (`inverse.py`, `texmap.py`) until the source's conversion
  matches; unresolved residuals go to `<out>/pull/edits.md`. deck_ir's read is
  `deck_ir_types.TargetDeck` (`parse_target`/`target_json`, exact on every target under out/),
  parsed once (`inverse.typed_target`); frame labels ride beside the deck (`compare.Current`), and
  residuals are a record per kind. Compiles stop when the aux files
  stop moving (`inverse.aux_state`, babel's no-op language switches cut, `language_switches`; a
  failed compile puts the last good aux back); a tree compiled before is not compiled again
  (`tree_digest`, docs/compile-latency.md); converge's passes run on a lualatex started early and
  waiting at the preamble's end (`Workspace.start_warm`, `WARM_LUA`; taken only while main's head
  and every other file's size and mtime are unchanged); a lualatex pass with an .aux to cut by runs
  in pieces on up to 4 cores (`pieces.py`, `Workspace.compile_in_pieces`: frames skipped to labelled
  checkpoints of count registers, .aux merged, PDFs joined by `pdf/pure/join.py`, settled as a
  fixpoint, anything unknown compiled whole; `$B2S_COMPILE_PIECES`; a first compile's passes after
  the first too, `compile_whole(cut=)`; waiting engines at nice 10, `WARM_NICE`, three a piece as half the free memory allows,
  `WARM_PASSES`/`warm_room`; a register set to a
  page moves with the pages, `carried`; an unsettled pass whose bookmarks do not follow on merges
  its .aux and joins nothing, `marks_apart`; adopt's base compile starts from the loop's .aux, `Workspace.seed`, only when the loop showed no notes, `shows_notes`). A compile whose edit stays inside frames typesets only those
  (`compile_patched`, `pieces.patches`: pages per frame from `\btwos@shipped`, kept only when the
  pieces wrote the last .aux lines again; `pieces.STRUCTURE` refuses before compiling; the join
  gives a name to its earliest page). Fonts go into a tree with `copy2`:
  luaotfload caches by font name and mtime, a fresh mtime re-caches every font. Every lualatex
  compile (and adopt's preamble) carries `inverse.NO_GLYPH_STREAMS`: luaotfload writes a static
  font with a STAT table (every google/fonts cut) from its whole-font streams cache, a quarter of
  a fetched-font pass. The scripts' fallback chain is built where a glyph first needs it
  (`scripts.LAZY_FALLBACK`, `b2sfallback=`), not for every face and size (luaotfload's `fallback=`:
  -29% on water). luaotfload reads its names database only from a cache it may write: a
  container builds it as the user who compiles (`Dockerfile`, docs/compile-latency.md
  "A fresh machine"). **The loop's own view is no judge**: `frame_guard.py` ends
  each frame at its best round, by ink against Google's thumbnail when the target carries one
  (`page_score.py`), else weighted residuals plus extract's words; `Result.restored`, report
  "Frames put back". On foreign decks no round has yet raised any slide's ink.
- **Adopt** (a deck a person built in Slides -> a beamer source, `adopt*.py`,
  docs/adopt-bench.md): absolute-first `slidebox` frames in a `slides.sty` vocabulary, a recovered
  theme, a label per frame from the slide's objectId, and a base so the source can be synced back
  into that same deck (`adopt_sync.py`). slides.sty draws a plain `\sliderect` and a table's
  fills, rules and cells with pgf's system layer in TikZ's own order while nothing could make TikZ
  draw them otherwise (`adopt_shapes.PLAIN_MACRO`; else TikZ), pinned to TikZ's pixels
  (`test_what_slides_sty_draws_without_tikz_is_what_tikz_draws`); a cell's colour stays in its
  box (`\color@begingroup`: it leaked into every later frame, `test_no_frame_leaks_its_colours_into_the_next`). deck_ir builds `TargetDeck` records (`target_json` its
  one JSON writer); the thumbnail passes (deck_fills, deck_freeforms, deck_thumbs) take a slide's
  element records and hand back new ones (`replace`), never changing one; adopt parses the target
  once (`bootstrap`), `element_latex` matches each kind to `assert_never`; adopt_shapes,
  adopt_theme, text boxes (`text_box_latex`, `box_parts`) and tables (`table_block`) read records,
  and adopt no longer calls `element_json`; inverse's Planner reads the loop's view as
  `LoopElement` records (`loop_element`/`loop_picture`, from deck.json or a target alike,
  `typed_target` -> `TargetDeck | JsonObject`) and matches every residual kind to `assert_never`;
  `PageClassifier.classify` returns ir's TypedDicts (`ir.slide_json`/`element_json`/`run_json`
  write them), while marked still builds `JsonObject`s and can move to them; tests build records with `tests/deck_records.py`. adopt's
  state is `adopt_context.AdoptContext` (inverse's Context plus every field adopt keeps), built by
  `adopt_context()`: never set an attribute on a context that is not declared there. An adopted source also converts: a marked shape Slides has
  no shape for (line, freeform, picture fill, outline alone) is its picture at render
  (`marked.pictured_shapes`; the read-back compare sees keeps it a shape), and a `slidetable`'s
  mark says its grid (`/xs`, `/ys`, a cell's `/rs`/`/cs`), laid out as emit's table by
  `marked.table_grid`. A shape an adopt base already records stays a shape for sync
  (`marked.shape_marks`), its IR brought to today's fields before comparing
  (`adopt_sync.upgrade_shapes`, a marked table's layout `upgrade_tables`), so an old base plans no
  creates. An element tied to no object of the person's is kept, not
  duplicated (`merge.ADOPTED`, `field: unpaired`); layout-drawn and in-table elements are named as
  such. What the API gives no geometry or fill for is read from the thumbnail (`deck_fills`,
  `deck_freeforms`): a fill wrapped in its own outline of another colour need not reach every side
  of its box (`outlined`); lines of one group in one paint are `kin`, whose shared ink neither hides
  nor runs on; a line 2 px or wider is cut to within 2 px of its paint (`CORED_STROKE`), and a cut
  line refused as `sides` is asked whole; a side toward which the ink ends against something above
  (opaque, or an unsaid shape's picture, an ellipse's being its disc) is excused
  (`reaches_sides(covered=)`), and a line's ink is looked for in its whole turned frame
  (`frame_bounds`). A NOT_RENDERED outlined freeform no fill reading explains
  is its outline alone when that ink is a thin line, or a ring holding only the slide's own colour
  where nothing else lies (`deck_fills.outline_only`, `holds_nothing`), closed under words of its
  colour (`closed_under_words`) and under what hides it (`hidden_at`);
  an untraced freeform's crop gets no box outline, and a crop's letters never take its own outline
  colour (`letters_of(keep=)`). Benchmark: `devtools/adopt_bench.py` (29 public decks + `tools/plain_decks.py`'s two made
  in Slides; `run --iter N` says whether the loop converged, and it is slow; its results are
  `BenchResult`/`SlideScore` read by `read_result`, replay's round 0 a `Round0`, an adopt base's
  counts `adopt_sync.adopt_summary`, `load` kept for source_tools until it moves). **Iterate with
  `devtools/adopt_replay.py run [deck[:a-b]] [--micro] --save/--against`**: the loop's round 0 over
  the corpus (compiles and targets cached, 17 s warm; `--micro` = `adopt_bench.MICRO`, 36 slides, one
  per failure family, 4 s warm, also for `adopt_bench run --micro --iter N`), counting residuals on slides whose ink already matches
  (`suspect`: the read-back's blindness, edits the loop would write into a right page). A one-slide
  replay picks the main and switch fonts from that slide's letters alone: check a font finding on
  the whole deck (docs/adopt-bench.md "saudi-cats"). **Which kind of defect, where**:
  `devtools/slide_metrics.py run|calibrate|flag|compare|show` (drift/missing/extra, local ink,
  colour, worst tile; OT/LPIPS/DINOv2 lazily in `out/metrics-venv`; `gallery` = the worst slides by
  `severity`), calibrated within decks on the judges' `hunt0` verdicts in
  `out/adopt-corpus/judged/` (docs/adopt-bench.md "Metrics"); `page` is blind to colour. The public gallery
  (borithefirst.github.io/beamer2slides, branch `gh-pages`) shows adopt on six decks we made and
  own, never corpus decks (no licence to republish): `tools/showcase.py`, docs/showcase.md.
- **The adopt grind** (`devtools/grind.py`, docs/adopt-grind.md): rounds through the *sandbox's*
  path. `grind files` saves each capture as deck-files (`deck_files.record`), and
  `adopt_bench run --offline` adopts them in `adopt_bench.sandbox` (recordings only, no machine
  fonts). Then metrics, the worst-slides page (`grind show`), blind judges on two-panel sheets
  (never the diff panel: judges read its red/blue as text colour), and a time/token ledger
  (`out/grind/ledger.jsonl`). A script no installed font covers fetches `scripts.FETCHABLE`.
- **Occlusion**: nothing a sync creates may end up over words only the deck has
  (`sync.would_hide`, `Sync.restack`); the fuzz applier mirrors it and must be fixed together.
  The person's own objects are never moved: when the source's words or pictures now run over one,
  the report says so (`Sync.warn_about_overruns`, `text_layout.overruns`, report `overruns`).
- A unit kept for a conflict (the deck's words win) still goes where the source moved it
  (`merge.plan_unit` -> `move`); only a person's own move of it outranks the source's.
- Proving nothing is lost: `tools/loss_oracle.py` judges one sync; `tools/fuzz_sync.py offline`
  fuzzes the merge through a reference applier (`fuzz_world.py`), `live` against real decks;
  `tools/fuzz_labels.py` measures label pairing. Fixed seeds in `tests/test_sync_fuzz.py`. The
  fuzzers are typed: `fuzz_sync.offline_chain` returns a `Chain` of `Step`s whose findings are
  `loss_oracle.Finding` records; source ops take a `SourceContext`; the world is
  `fuzz_world.LiveDeck`/`WorldOurs`; round.json is a `LiveRecord` (`record_json`/`live_record`).
  They call sync and adopt_sync internals by name (`Sync.regroups`, `restack`, `adopt_sync.problems`):
  rename them together.
- Proving nothing *looks* broken: `devtools/layout_oracle.py` lays text out like emit (exact line
  counts on converter boxes) and fails `text_overlap` / `text_overflow` / `stranded_picture` /
  `off_page` a sync introduced; `tools/layout_oracle.py <archive> [--json]` replays recorded live
  fuzz steps offline; `LiveRound.step` writes `layout.json`. Live ground truth: the `layout-*`
  scenarios in `test_sync_live.py`, measured by `devtools/probe_layout.py` (docs/project-notes.md
  "Layout probes", "Layout oracle").
- Live fuzz: `tools/fuzz_sync.py live --reuse [--focus layout|probes]` (a Drive copy of one
  converted deck per round; edits batched, `--edits reread` the old way). `round.json` has cost,
  reach and layout per step; keep `--parallel` at 3-4 under the write quota. Subprocesses never go
  interactive (`devtools/counted.py`). `tools/fuzz_reach.py <archive>`: how often steps set up each
  layout precondition (docs/project-notes.md "Live fuzzer efficiency").

## Agent tools (`src/beamer2slides/agent/`, docs/agent-tools.md)
- Eleven tools, one per journey (`agent.tools.TOOLS`, ordered by `tools.ORDER`): `b2s_status`,
  `deck_inspect`, `deck_convert` (also in halves `deck_prepare` / `deck_upload`), `deck_sync`,
  `deck_pull`, `deck_adopt`, `tex_label`, `tex_converge`, `doc_push`, `doc_sync`, `doc_adopt`.
  They call the same functions as the CLI; nothing reimplemented.
- Every tool is written inside `@tool(name, needs)`: one journey per process, prints captured,
  `SystemExit` -> a code, permission (`READS`/`WRITES`/`READS_GOOGLE`/`WRITES_GOOGLE`) checked
  **before** the body runs, and Google **never interactive** (a dead token is `needs_consent`).
  A Python call is type-checked (`Tool[P]` over `Concatenate[Job, P]`, bodies keyword-only, a file
  parameter a `content.File` narrowed by `j.ref`); a JSON call goes through `Tool.dispatch`.
- One result shape (`types.Result`), a closed refusal vocabulary (`types.CODES`), `INSTRUCTIONS.md`
  in the wheel. **The layer runs at Google in a harness with no filesystem**: every file argument
  also takes content (`content.py`), results can be inline; keep every input and output
  serialisable and never add a built-in URL fetcher.
- MCP server `beamer2slides-mcp` (extra `[mcp]`) works with both SDK generations.
- Agent benchmark: `devtools/agent_bench.py` (replay/live tasks, HARM counted apart),
  `devtools/agent_play.py` to play one task turn by turn. No model is called from this repo.

## Playground (docs/playground.md)
`python -m beamer2slides playground`: compile -> classify -> render in the browser, plus the
**workbench** (a folder per visitor and the eleven journeys in subprocesses, token on stdin, no
shell). Live on Cloud Run (project `beamer2slides`, europe-west1, one instance):
https://beamer2slides-playground-702466108736.europe-west1.run.app. Google modes: `local` (owner's
token) or `signin` (the visitor's own `drive.file` token, never stored). The editor merges with a
file a run rewrote (`workbench.reconcile`) and refuses a both-sides conflict rather than writing
markers.

## Google Docs (docs/google-docs.md; history in docs/project-notes.md "Google Docs")
- A **canonical HTML file** is what the source says, a Google Doc what the reader says; where both
  moved the document wins. `docs push` imports the file and plants one **named range**
  `b2s:<key>` per block; `docs sync` merges three ways, writes with `requiredRevisionId` and then
  regenerates the file from the document, so the next sync writes 0 requests. `docs adopt` writes
  the file for a document nobody pushed. Modules: `doc_ir.py`, `doc_merge.py` (pure planning),
  `doc_sync.py`.
- Base is Drive-first (a JSON file beside the document), `.b2s/<stem>.base.json` a cache. With no
  base, sync stops and asks for `--assume-base document-wins|source-wins`.
- A `files.update` rebuild destroys every named range: after the first import only incremental
  `batchUpdate`s. Indices are UTF-16 code units; a chip is one unit.
- **Docs' index rules are about structural elements** (tables, TOC): nothing inserted at one's own
  index, the newline in front of one undeletable, a body never opening or ending on one. Many
  repairs in `doc_merge` exist for these (`_delete_range`, `refuse_nowhere`,
  `restore_undeletable`, `recover_*`). Read their docstrings before touching them.
- Docs' **merge-on-delete** hands the deleted paragraph's whole style (named style, bullet, list,
  level, measures) to the block behind it; the settle repairs what the plan asked for.
- What a request cannot say is **reported, not guessed**: bullet nesting levels and glyphs
  (`unwritten_levels`, `unwritten_glyphs`), picture sizes and alt text, unmodelled properties
  (`doc_ir.unmodelled`). What a sync deletes is listed first in the report.
- **The file's reader takes ordinary HTML** (`doc_ir._Reader`, docs/google-docs.md "Ordinary HTML at
  the door"): cells with bare text, `<div>`/`<blockquote>`/`<body>` text, `<br>` (ends the paragraph,
  as the importer does), `<pre>` (a paragraph per line, no-break spaces), optional end tags, a table
  in a cell (read and kept; edits inside it are *not* written, and that is said), colours by name.
  Markup may be ignored, **words never**: text in a list, a row or an unknown tag is `stray` and
  refuses the file. `push` sends `to_html` of what was read, never the page. Its fuzz is
  `tests/test_doc_html.py::mangled` (every character in a block or in `stray`).
- **The file is a file**: `fuzz_docs.as_file` / judge `file_unsettled` read a settled file through
  `to_html` -> `from_html`; what the dialect cannot say plans requests for ever (a list opening on an
  indented item, `_list_html(base)`).
- **Offline Google** (`devtools/doc_offline.py`: Docs + Drive over `doc_world`, an importer, a call
  log; `offline()`): the real `push`/`sync`/`adopt` run on it (`tests/test_doc_offline.py`,
  `fuzz_docs --through commands`, `tools/docs_offline.py push|edit|sync|show|adopt` = the product
  with no account, round trips listed). Scale: `tools/doc_bench.py` (2,000 blocks: plan 0.26 s).
  A sync that writes nothing is 3 calls, side by side (`doc_sync.same_base`, settle's `read`).
- A moved table's neighbours are put back as read before the structural batch
  (`doc_merge.mend_requests`); `embedded` sends `<code>` as its font; `as_imported` pairs a pushed Title.
- Types: the IR is `doc_ir`'s TypedDicts (`Ir`, `Block`, `Run`), variable keys read through
  Literal accessors (`mark_of`, `measure_of`); plans `doc_merge.Plan`/`TabPlan`, reports
  `doc_sync.SyncReport`; requests and replies `google_types`' Docs types. `doc_world.World.apply`
  takes `DocsRequest`s (the fuzz's reader ops are typed batches); `doc_merge.Plan`/`Merged`/
  `TabPlan`/`Told`, `doc_sync.Written`, the world's units and the oracle's findings are frozen
  dataclasses; `Conflict` and the reports stay TypedDicts because they are serialised.
- Reads retry through blips (`doc_sync._read`); **writes never retry** (a lost answer may have
  been applied).
- Fuzzed against `devtools/doc_loss_oracle.py` and four campaign judges in `tools/fuzz_docs.py`
  (`offline --rounds N --chain N --shape S --strict`), through `devtools/doc_world.py`, a reference
  applier that applies the real requests under Docs' rules. `fuzz_docs.KNOWN` is empty and must stay
  so (a fixed entry goes out, or it hides the next defect). Every defect found is pinned in
  `tests/test_doc_fuzz.py`. **An oracle's forgiveness that no longer matches a real edit is a blind
  spot: retire it.**

## Tests
- **Offline suite: `python -m pytest -q -n 12 --dist loadgroup`** (~75 s on an idle
  machine, ~4,500 tests, no Google; unset `PYTHONDONTWRITEBYTECODE` first). `tests/conftest.py`
  explains the split. Re-run a named failure alone before believing it
  while something else loads the CPU.
- Offline highlights: `test_emit_requests.py` replays what emit would send (`emit.plan_offline`)
  on a model counting UTF-16 units with each unit's style (every letter keeps its run's look,
  `style_problems`; a word joiner reads as nothing, `collapse`);
  `test_invariants.py` (`checks.py`: stray_ink, stray_labels, lost_ink, structure, junk_text over all
  decks and theme talks; allowed exceptions in `tests/invariants_allow.json`, stale ones fail);
  `test_classify.py` against the built decks. `test_ir_matrix.py`: every deck.json producer x
  consumer pair offline (built decks, the showcase decks, one-slide variants holding what crashed
  a corpus deck, `ir_sources.VARIANTS`); a producer is one `PRODUCERS` entry, `KNOWN` holds strict
  xfails (empty: keep it so).
- Opt-in live suites (real Google, fixed folders under `out/` that are rebuilt): `-m slides`
  (alignment/fidelity of the stress decks vs `tests/slides_baseline.json`), `-m sync`
  (`test_sync_live.py` scenarios, ~17 min; `test_stress_live.py`, the 48-frame ambiguous deck),
  `-m docs`, `-m inverse`. Delete `out/sync-tests/_fresh` after a converter change.
- Tools that answer questions on the live renderer: `tools/alignment.py` (holes, number balls,
  bullets, overlay marks in pt), `tools/probe_*.py` (one question each, e.g. `probe_new_bullet.py`).
- **Text fit torture**: `tests/decks/27_text_fit.tex` (one frame per way text can fit differently)
  and `tools/text_fit.py <pdf> --out <folder> [--crops]` after `convert` + `fidelity`: wrap, drift,
  width, crowded, grown, touch, line by line on Google's renderer (`devtools/text_fit.py`,
  `tests/test_text_fit.py` on synthetic pages). Open findings: docs/project-notes.md "Text fit".
- **TikZ diagrams**: `tests/decks/29_tikz_diagrams.tex` (37 frames, one way of drawing each) and
  `tools/diagram_score.py <pdf> [--save F] [--against F]`: native or picture per frame, and why
  `diagram_from` refused (`classify_state.Refusal`, `DiagramRefusal`, `PageState.diagram_refusals`);
  pinned in `tests/test_diagram_score.py` (`BOARD`). Curves in a .pptx: `tools/probe_curves.py`
  (custGeom keeps its path and dash but drops arrow heads; the `arc` preset and curvedConnector3
  keep theirs).
- **Edit hunt** (`devtools/edit_hunt.py start|edit|sync|pull --journey J`): a person's edits, a
  source revision, sync, judged by the oracles and by eye (Sonnet hunters, Haiku blind judges,
  Sonnet skeptics) under `out/edithunt/`. Findings and fixes: docs/project-notes.md "Edit hunt".
- **Visual hunt** (`tools/visual_hunt.py run <tex> --slot S`, `ledger`): compile, convert, fidelity,
  text_fit and invariants, archived as PDF | Slides side by side for hunter / blind judge / skeptic
  campaigns under `out/hunt/`. 377 open findings by family with mechanisms: docs/project-notes.md
  "Visual hunt".
- Theme robustness: `tests/themes/sweep.py` (28 beamer themes, classify only).
- **What adopt writes compiles on old TeX**: `tests/test_adopt_compiles.py` adopts and compiles the
  six showcase decks (`tests/decks/foreign/showcase`, from `tools/showcase.py fixture`); CI runs it
  on TeX Live 2022 and latest, fonts none/fetched (`.github/workflows/texlive.yml`).

## Pitfalls found so far
- PDFium (`pdf/pdfium_backend.py` handles these): soft-mask contents are not page objects (beamer's
  block shadow is a black rectangle under a soft mask; its visible pieces come back as shading
  images, `extract._shadow_pieces`); shadings are page objects of their own; a ligature comes back
  as several characters at one origin; a line-end hyphen comes back as U+0002; the text page
  reorders objects on a line (chars are sorted back into content order); `get_cropbox` falls back
  to Letter when the box is inherited; math fonts from xdvipdfmx report CMEX-sized ascent/descent;
  Type 3 fonts return glyph codes (`classify.TYPE3_SYMBOLS`); page labels can come back as raw
  `<FEFF...>` hex (`extract._label`); `GetBitmap` gives an image **without its soft mask** and only
  `GetRenderedBitmap`'s alpha detects one.
- Switching objects off (`FPDFPageObj_SetIsActive`) needs no content regeneration and is undone
  after each render. Ball bullets are patched out of the PNG. Removing block panels without their
  soft-masked shadows leaves black bars; a block whose page is not flat around it keeps its native
  shadow when its black rectangle went with them (`verify_and_remove_shapes` -> `paint_out_leftovers`).
- Figure removal switches off paths within the figure box + 5 pt; panel removal 1.5 pt, then 5 pt.
  An image or shading covering the page (`render.PAGE_GROUND`, a background canvas) is never cut
  under a figure or table: it left a white box there; nor one holding a native table's or
  diagram's box (they have no crop to show it; `checks.cut_grounds` sees one cut).
- Slides ignores spaceAbove/spaceBelow between bulleted items (docs/calibration.md) unless the
  lower item says NEVER_COLLAPSE, written after createParagraphBullets (`emit_text.LIST_SPACING`,
  `tools/probe_list_spacing.py`): emit puts each list gap there, not in lineSpacing.
- **Bullet styling is creation order**: style the paragraph like the bullet, create the bullets,
  then style the text in two or more requests (one request over a whole paragraph restyles its
  bullet), or bullets come out 18 pt default. A one-character item gets a WORD_JOINER so it can
  be (`emit_text.kept_bullet`, `tools/probe_short_bullet.py`).
- **An item added with Enter gets a bullet in its text's colour**: splitting a bulleted paragraph
  keeps the bullet's font and size and drops its colour (rgb or theme, API-made or .pptx-imported),
  and a list's `nestingLevel.bulletStyle` stays Arial 14 black whatever is written. No converter-side
  fix exists (`tools/probe_new_bullet.py`); the person uses paint format or the list options.
- An API-made table row is at least 1.195 em x lineSpacing + 14.4 pt (7.2 pt padding the API
  cannot set); a .pptx table's `a:tcPr` margins survive import, duplication, text/style edits and
  row/column inserts, its row being top + bottom margin + 1.195 em x lineSpacing
  (`tools/probe_pptx_table_margins.py`). Empty cells count with the default font unless given a styled space. A cell that
  wraps doubles its row and the table grows downwards over what is below.
- Slides lowers a SUBSCRIPT 0.371 em of its *own* size (no other offset; a .pptx `baseline` is
  rounded to SUBSCRIPT on import), so a subscript is set no larger than its paragraph's body text
  (`emit.run_sizes`); a wrapped paragraph's pitch comes from each line's own largest run
  (`emit.line_sizes`, `inner_pitch`). Slides rounds each paragraph step to whole pixels with its
  spaceAbove included (`emit.pitch_between(..., gap)`, 0.07 pt rms on 18 boxes). Slides keeps a
  space and the no-break spaces after it together, so the word before a hole wraps with it
  unless a LINE SEPARATOR (U+2028) follows the space: zero width, a break, no forced one
  (`tools/probe_hole_break.py`; a ZWSP, en/thin space or NEL does not break, r10).
  `emit.HOLE_BREAK` writes it; every reader (deck_ir, `merge.collapse_holes`, compare, inverse,
  the fuzzers, `emit_widths.HOLE_BREAKS`) reads it, and an old ZWSP, as nothing.
- Title placeholders exist before any other element: bring them to front after adding shapes.
  A placeholder cannot be grouped, so neither title nor subtitle joins a block's group
  (`block_groups`), and a text sharing a block with other words is no subtitle
  (`emit_theme.with_other_words`); the offline replay flags both (`Emitted.placeholders`).
- Layout pages reject `pageBackgroundFill.propertyState = INHERIT`. Imported layout/master
  placeholders hold "\n" per list level: updateTextStyle works on them, insertText is refused. A
  transparent PNG as a page background shows white under its alpha; layout pictures draw over any
  slide background.
- **The newline a shape's or cell's text ends on is Slides' own**: it reads back but the length
  `deleteText`, `insertText` and a `FIXED_RANGE` accept is one less. A refused request throws out
  the whole batch. Keep it out of every diff and range (`merge.text_edit_requests`,
  `tests/slides_sim.py` refuses like Google).
- Slides stores every created shape at 3,000,000 EMU with the size in the transform's scale.
  Children of a group can't be restacked. Shape shadows, autofit and text insets are read-only; a
  .pptx import keeps shadows but not spAutoFit. Text inside a shape with a shadow gets a shadow.
  Resizing a group scales every child.
- python-pptx: rescale only placeholders with their own `a:xfrm`; give autoshapes an explicit
  `<a:effectLst/>` (the theme's effect style has a shadow).
- Google issues new `contentUrl`s for unchanged pictures (compare pixel signatures, not URLs), and
  re-encodes a picture given back through `createImage`.
- A layout batch and a slide batch in flight together can undo each other's placeholder boxes
  (last commit wins, silently): the layout pass is joined before content batches.
- `render_text`'s `x_subpixel` is C's `%` (negative for glyphs left of their origin).
- PNGs (backgrounds, crops, debug) are encoded on `render.PngWriter` threads (`PNG_WRITERS`, 0 =
  in place; same bytes, PDFium on the main thread): a picture handed to it is never changed after,
  and a writer looks up `render.save_png` when it runs; a picture of pixels it was handed before
  (`pixels_key`: lecture40's 43 backgrounds are 4) is a copy of that one's file, encoded once,
  unless `save_png` was replaced (checks keeps every picture). `cluster_rects` sweeps by left edge,
  asking no pair already of one group (`_pairs_within`); `build_lines` pairs a word only with those
  its box overlaps top to bottom (`overlapping_rows`), render a glyph only with the native bands of
  its cells (`render.BandGrid`): each answers as asking every pair (`tests/test_sweeps.py`).
  `extract.Reading` opens a PDF once for notes then extract (`notes.read_with_notes`, `prepare_read`, `extract_read`;
  each page's chars read once and shared, a Char never changed once read); `Line.main` is
  remembered, checked against its spans and their size, baseline, text and font.
- `fidelity` reuses saved thumbnails unless the deck was emitted again (or `--refresh`).
- **Drive's .pptx export embeds the deck's fonts**: a deck with a Noto Sans SC run took 115 s (TC
  77 s, 6.7 MB; JP/KR ~45 s; Serif CJK faces are not embedded), past the library's 60 s. Every
  .pptx export (backup, picture fallback) runs with `gslides.execute(..., timeout=SLOW_EXPORT)`,
  a connection of its own (`gapi.patient_http`). A sync's backup is on a daemon thread and waited
  for only if the sync asked for it before a write (`guard.WayBack.kept`); its files go down whole
  (`guard.write_whole`). A deck too large to export whole (403 `exportSizeLimitExceeded`, or a
  timeout; never a permission refusal) comes out in parts where a Slides client is at hand
  (`deck_export.export_deck`: Drive copies, which keep every objectId, cut to half the slides and
  halved again, deleted in a `finally`, tagged `b2sStaging`; `only` names the slides the parts
  hold, every other one cut from each copy): `LivePictures(slides=)` (only the slides owning a
  picture, `deck_pictures.picture_slides`), backups in parts (a rebuild still also gets its Drive
  copy), `tools/deck_export.py`.
- PowerShell 5.1 mangles double quotes inside native-command arguments: keep them out of git
  commit messages. `Get-Content -Raw` reads BOM-less UTF-8 as ANSI: edit text files with the
  editor tools.

## Environment
- Windows, PowerShell 5.1. Python 3.12 venv in `.venv` (`.venv\Scripts\python.exe`);
  `pip install -e .[dev]` brings pytest-xdist. **The package runs on 3.10** (Google's monorepo):
  no 3.11+ syntax, stdlib or regex (`(?>` is `(?=(X))\1`); `tests/test_python310.py`, ruff at
  py310, workflow `python310`.
- MiKTeX (pdflatex / xelatex / lualatex, on-demand packages) for the test decks: `tests/decks/*.tex`,
  built by `tests/decks/build.py [name]` into `tests/decks/out/` (normal and `-handout` variants).
- Layout rules for Google's monorepo import: `tests/` is a package importing its helpers
  relatively; harness code the tests use lives in `beamer2slides.devtools` with `tools/<name>.py`
  kept as runpy shims; package data is reached through `importlib.resources` (never a
  `.resolve()`d `__file__`: runfiles are symlinks into a content store), never through `src/` or a
  checkout path. Its runner leaves `sys.executable` empty: a child Python is
  `interpreter.python()` with `interpreter.env()`. `src/` is dropped there, so `tests/` stands
  among the modules (source scans leave it out); a test reading `tests/decks/` files it may not
  have is `@pytest.mark.needs_decks(path, ...)` (skipped when one is missing, conftest.py).
- `themes/google`: a beamer theme reproducing the GDG 2024 template; its fonts are downloaded and
  checked by `themes/google/fonts/build_fonts.py` (no third-party binaries in the tree).
