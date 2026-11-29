# An HTML file and a Google Doc, kept in step: the short guide

`docs/google-docs.md` is the study behind this - every measurement, every defect a
campaign found. This page is what you need to use it.

## What it is

One HTML file in your repository and one Google Doc say the same thing. You edit the file
(or a script, or an agent does); other people edit the document in the browser, comment on
it, drop in a person chip. `docs sync` merges the two, **three ways**: what each side
changed since the last sync is kept, and where both changed the same words the document
wins and the report says so. After a sync the file is rewritten from the document, so the
two agree and the next sync writes nothing.

```
python -m beamer2slides docs push  plan.html                  # once: make the document
python -m beamer2slides docs sync  plan.html [--dry-run]      # every time after
python -m beamer2slides docs adopt --doc <url|id> [plan.html] # the other way in: a document that exists
```

Google access is the same as for Slides (`docs/install.md`): the `drive.file` scope, which
reaches only the documents this tool made or was given.

## Try it without a Google account

In a checkout, the same commands run against an offline model of Docs and Drive (a
reference implementation of Google's index rules, the one the fuzz campaigns use):

```
python tools/docs_offline.py push plan.html
python tools/docs_offline.py edit plan.html --block paragraph:we-ship-on-friday --type " At noon."
python tools/docs_offline.py sync plan.html --dry-run
python tools/docs_offline.py sync plan.html
python tools/docs_offline.py show plan.html
```

`edit` types as a reader would in the browser. Each command prints what the real one
prints, then the API round trips it made.

## A session

You write ordinary HTML:

```html
<html><head><title>Launch plan</title></head><body>
<h1>Launch plan</h1>
<p>We ship on <b>Friday</b>.</p>
<ul><li>Write the announcement</li><li>Tell support</li></ul>
<table><tr><th>Owner</th><th>Task</th></tr><tr><td>Ada</td><td>Announcement</td></tr></table>
</body></html>
```

`push` makes the document and **rewrites the file** in the canonical form - one block per
line, each with an `id` that names it for good, and a `<meta>` saying which document it
is:

```html
<meta name="b2s-document" content="1AbC...">
...
<h1 id="heading:launch-plan">Launch plan</h1>
<p id="paragraph:we-ship-on-friday">We ship on <b>Friday</b>.</p>
<ul>
 <li id="item:write-the-announcement">Write the announcement</li>
 <li id="item:tell-support">Tell support</li>
</ul>
<table id="table:owner">
 <tr><td><p><b>Owner</b></p></td><td><p><b>Task</b></p></td></tr>
 <tr><td><p>Ada</p></td><td><p>Announcement</p></td></tr>
</table>
```

Commit that. Then somebody types " At noon." after "Friday." in the browser, while you
change Friday to Monday and reword an item in the file. `sync` says:

```
docs sync: 2 block(s) from the source, 0 kept from the document, 0 conflict(s), 3 request(s)
report: .b2s/plan.sync-report.md
```

and the file now reads `We ship on <b>Monday</b>. At noon.` - both edits, in one
paragraph, because the merge works word by word inside a block. Had you both rewritten
"Friday", the document's word would stand and the run would print

```
  conflict paragraph:we-ship-on-friday: the source said '...', the document says '...' (the document wins)
```

## What you can write

**At the first push, ordinary HTML**: headings, paragraphs, nested lists (the `<ul>`
inside its `<li>`, as HTML has it), tables with `<th>`/`<td>` and plain text in the cells,
`<b> <i> <u> <s> <a> <sup> <sub> <code> <mark>`, `<br>` (it ends the paragraph - that is
what Google's importer does with one), `<pre>` (a paragraph per line in Courier New, the
indentation kept as no-break spaces), `<img>`, `<div>` and `<blockquote>` text, optional
end tags, colours by name. Whatever has no counterpart in a document - classes, a
`<style>` block, an `<hr>`, a `colspan` - is dropped, and the things worth knowing are
printed as `note:` lines. **Words are never dropped**: text the reader cannot place (inside
a tag it does not know, between a list's items) stops the command and is quoted.

**After the push, the canonical form** you see in the rewritten file. Keep the `id`s: they
are how a paragraph you rewrote from end to end is still known as the same paragraph (and
how a reader's edits to it are merged rather than lost). A new block needs none - it gets
one at the next sync. Styling the document can hold and HTML cannot is in `style=` and
`data-` attributes (`data-shading`, `data-space-above`, `data-border-bottom`,
`data-style="title"`, ...; the list is "What the canonical dialect says" in the study).

## What it will not do

- **It never rebuilds the document.** Every write after the push is an incremental edit to
  the blocks that changed; comments, suggestions, chips, page setup, headers and footers
  are not touched.
- **It does not author everything a document can hold.** Page setup, headers, footers,
  footnotes, merged cells, a horizontal rule, a bullet's nesting level on a block written
  from nothing: read and left alone, not writable from the file. A sync says what it could
  not write; it does not guess.
- **A table inside a table's cell** is shown in the file as the document has it, and an
  edit to it in the file is not written (the run says so).
- **Chips, equations, dropdowns** cannot be created by any request. They are carried in
  the file as `<span class="b2s-chip" ...>` so they survive, and the block around one is
  edited around it.
- **A deletion is the one thing with no way back**: a block you delete from the file is
  taken out of the document. The report lists those first, and `--dry-run` shows the plan
  without writing.

## If the state is lost

The merge needs the *base* - what both sides said at the last sync. It lives in Drive
beside the document (so any checkout finds it) with a copy in `.b2s/` beside the file. If
neither can be found, `sync` stops and asks which side to believe:
`--assume-base document-wins` (nothing is written to the document; your unsynced file
edits are discarded) or `--assume-base source-wins` (the file is written over the
document, after exporting the document to `.b2s/backups/`). That is a decision for a
person, never a default.

## How fast

The work on your machine is small: planning a sync of a 2,000-block document (about 100
pages, 0.5 MB of HTML) takes a quarter of a second. A sync is its calls to Google:

| | calls |
|---|---|
| nobody changed anything | 3, made side by side |
| only the document changed | 4 |
| the file changed | 6 |
| the first push | 9 |

so a routine sync is a few seconds, and running it from a hook or a schedule costs one
round of reads when there is nothing to do.

## How much to trust it

The merge is fuzzed: random edits on both sides, sync, and a loss oracle asking whether
anything a reader did went missing without the report saying so, and whether the next sync
writes nothing - tens of thousands of rounds, through the planning alone and through the
real commands on an offline Google, with an empty list of known defects. What that cannot
prove is that the offline model *is* Google: its rules were each measured on a live
document, and the live suite (`pytest -m docs`, needs your account) is the check of that.
Run it after a long gap; Google changes its importer without notice (the study records
one such change).
