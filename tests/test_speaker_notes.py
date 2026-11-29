"""Speaker notes (`notes.py`, docs/speaker-notes.md): what reaches each slide's notes.

`tests/decks/30_speaker_notes.tex` writes a note per frame in every way beamer allows, and
`tests/decks/build.py` compiles it in every way beamer shows notes (its VARIANTS). `EXPECTED` is
what each frame's note must read, by hand; `BOARD` pins, per build, how the notes were found and
which frames still miss their note (none: a frame that starts to miss fails, one that starts to
match updates BOARD on purpose). Then the reading rules one by one on made-up lines, and the
`--tex` path: the source compiled once more with its notes shown, paired with a PDF without them.
"""

import os
import shutil
from pathlib import Path

import pytest

from beamer2slides import notes
from beamer2slides.devtools import notes_score
from beamer2slides.extract import NO_FURNITURE, StepView, ViewSpan, extract, step_view
from beamer2slides.inverse import Workspace, tex_env
from beamer2slides.notes import NoteLine, NotesMode, Prepared, SourceNotes
from beamer2slides.pdf import Char, Document, char_box

from .test_hidden_text import pdf_page

DECKS = Path(__file__).parent / "decks"
TEX = DECKS / "30_speaker_notes.tex"
PLAIN_BUILD = DECKS / "out" / "30_speaker_notes.pdf"
HANDOUT_BUILD = DECKS / "out" / "30_speaker_notes-handout.pdf"

LONG = ("This note is long on purpose. It runs past the bottom of its note page, because beamer sets every "
        "note into one page and never breaks it onto a second one. The words that run off the page are still "
        "in the PDF, drawn below its edge, and a person who wrote them wants to see them in the speaker notes "
        "all the same. So the reader takes every word the note holds, on the page or below it. The rest of "
        "this note is filler that says the same thing again and again until it is long enough to overflow. "
        + " ".join(["One two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                    "sixteen seventeen eighteen nineteen twenty."] * 10)
        + " The last sentence of the long note.")

# frame title -> its note, as the slide's speaker notes must read it (None: no note)
EXPECTED: dict[str, str | None] = {
    "A plain sentence": "Remember to greet the audience before the first slide.",
    "Several paragraphs": "The first paragraph sets the scene for the talk and says why the topic matters to the "
                          "people in the room today.\nThe second paragraph gives the one number to remember.\n"
                          "The third paragraph is a short reminder to slow down.",
    "Lists in a note": "Points to make:\n• the parser reads the PDF\n• the classifier groups the lines\n"
                       "Then in order:\n1. compile\n2. convert\n3. sync",
    "Note items": "1. Ask who has used beamer before.\n2. Show the converted deck.\n3. Mention the speaker notes.",
    "Bold, italic and emphasis": "This is bold, this is italic and this is emphasised; a word halfway styled "
                                 "stays one word.",
    "Inline math": "The circle is x² + y² = r², the angle is α and aᵢ ≤ bᵢ for every i.",
    "Accents and quotes": "Café, naïve, Müller, Straße and señor — “curly quotes” and “TeX quotes”, 1–2 pages, "
                          "an efficient office workflow.",
    "Links": "See the talk page (https://example.com/talk) and https://example.org/notes.",
    "A long note": LONG,
    "Overlays": "A note on every step. Only on the second step.",
    "No note": None,
    "A note after the frame": "Written outside the frame, after it.",
    "Not numbered": "A note on a frame that takes no number.",
    "The last frame": "Thank the audience.",
}

# build -> (how prepare found the notes, the frames whose note is not EXPECTED's)
BOARD: dict[str, tuple[NotesMode | None, set[str]]] = {
    "notes": ("note pages", set()),
    "notes-right": ("second screen", set()),
    "notes-left": ("second screen", set()),
    "notes-bottom": ("second screen", set()),
    "notes-top": ("second screen", set()),
    "notes-plain": ("note pages", set()),
    "notes-compressed": ("note pages", set()),
    "notes-xelatex": ("note pages", set()),
    "notes-carried": ("carried", set()),
    "notes-carried-xelatex": ("carried", set()),
    "notes-carried-lualatex": ("carried", set()),
}


def build(variant: str) -> Path:
    return DECKS / "out" / "notes" / f"30_speaker_notes-{variant}.pdf"


def missed(board: list[notes_score.FrameNote]) -> set[str]:
    """The frames of EXPECTED whose note the board does not carry as written there."""
    got = {f.title: f.note for f in board}
    assert set(got) == set(EXPECTED), f"frames: {sorted(set(got) ^ set(EXPECTED))}"
    return {title for title, note in EXPECTED.items() if got[title] != note}


@pytest.mark.parametrize("variant", sorted(BOARD))
def test_the_notes_board(variant: str, tmp_path: Path) -> None:
    pdf = build(variant)
    if not pdf.exists():
        pytest.skip(f"{pdf.name} not built (tests/decks/build.py 30_speaker_notes)")
    mode, misses = BOARD[variant]
    assert notes.prepare(pdf, tmp_path).mode == mode
    board = notes_score.score(pdf, None)
    assert missed(board) == misses
    again = notes_score.board_of(notes_score.board_json(board), "board")
    assert again == board


@pytest.mark.needs_decks("out/30_speaker_notes.pdf")
def test_a_pdf_without_notes_has_none(tmp_path: Path) -> None:
    prepared = notes.prepare(PLAIN_BUILD, tmp_path)
    assert (prepared.mode, prepared.notes, prepared.pdf) == (None, {}, PLAIN_BUILD)
    assert prepared.kept == list(range(16))


@pytest.mark.needs_decks("out/30_speaker_notes.pdf")
def test_carried_notes_leave_the_slides_as_they_are(tmp_path: Path) -> None:
    """b2snotes.sty's PDF is the plain build with words beyond its pages' edges: the same pages,
    and nothing of the notes reaches what classify reads (no word, no link)."""
    pdf = build("notes-carried")
    if not pdf.exists():
        pytest.skip(f"{pdf.name} not built (tests/decks/build.py 30_speaker_notes)")
    prepared = notes.prepare(pdf, tmp_path)
    assert (prepared.pdf, prepared.labels, prepared.kept) == (pdf, None, list(range(16)))
    assert extract(pdf, None)["pages"] == extract(PLAIN_BUILD, None)["pages"]


@pytest.mark.needs_decks("30_speaker_notes.tex")
def test_the_package_the_cli_writes_carries_the_notes(tmp_path: Path) -> None:
    """`notes-package` writes b2snotes.sty beside the source; a preamble using it gives the PDF
    one presents from (no note pages) every note."""
    require_tex("pdflatex")
    tex = source_copy(tmp_path, TEX.read_text(encoding="utf-8").replace(
        "\\documentclass{beamer}\n", "\\documentclass{beamer}\n\\usepackage{b2snotes}\n"))
    assert notes.write_package(tex.parent) == tex.parent / "b2snotes.sty"
    ws = Workspace(tex, tmp_path / "work", handout=False, engine=None, fresh=True)
    pdf, error = ws.compile()
    assert pdf is not None, error
    prepared = notes.prepare(pdf, tmp_path / "out")
    assert (prepared.mode, prepared.pdf, len(prepared.kept)) == ("carried", pdf, 16)
    assert missed(notes_score.score(pdf, None)) == set()


def text_at(size: int, x: int, y: int, words: str) -> bytes:
    return b"BT /F1 %d Tf %d %d Td (%s) Tj ET\n" % (size, x, y, words.encode())


def screen_content(side: notes.Side) -> bytes:
    """The content of a one-page second screen of a 363 x 272 pt slide (PDF space, y up): the
    slide drawn first, then the default note template's page on `side` - its grey header a
    quarter of the page high, with the frame's title in small words at its right end, and the
    note below it. On `=top` the note runs on past its page's foot, over the slide."""
    w, h = 363, 272
    slide_x, slide_y = (w if side == "left" else 0), (h if side == "bottom" else 0)
    note_x, note_y = (w if side == "right" else 0), (h if side == "top" else 0)
    content = text_at(14, slide_x + 20, slide_y + 250, "Motivation") + text_at(11, slide_x + 20, slide_y + 150, "First point")
    content += b"0.9 g %d %d %d 68 re f 0 g\n" % (note_x, note_y + h - 68, w)
    content += text_at(4, note_x + 300, note_y + h - 40, "Motivation")
    content += text_at(11, note_x + 20, note_y + 150, "Start slowly.")
    if side == "top":
        content += text_at(11, note_x + 20, note_y - 100, "Then run on.")
    return content


def second_screen(side: notes.Side) -> bytes:
    """`screen_content` as a PDF: 726 x 272 pt beside, 363 x 544 over or under."""
    wide = side in ("right", "left")
    return pdf_page(screen_content(side), {}, 726 if wide else 363, 272 if wide else 544)


@pytest.mark.parametrize("side", ["right", "left", "bottom", "top"])
def test_a_second_screen_shows_its_note_on_any_side(side: notes.Side, tmp_path: Path) -> None:
    """`show notes on second screen=left|bottom|top` as `=right`: the note read, the slide alone
    kept (`=left` and `=bottom` were one slide twice as large, with no notes). A long note on
    `=top` runs on over the slide: its words are the note's, and the slide's too, as drawn
    (docs/speaker-notes.md, Known limits)."""
    pdf = tmp_path / "screen.pdf"
    pdf.write_bytes(second_screen(side))
    prepared = notes.prepare(pdf, tmp_path)
    assert (prepared.mode, prepared.labels) == ("second screen", ["1"])
    assert prepared.notes == {0: "Start slowly. Then run on." if side == "top" else "Start slowly."}
    page = extract(prepared.pdf, prepared.labels)["pages"][0]
    assert page["size"] == [363.0, 272.0]
    assert [s["text"] for s in page["spans"]] == ["Motivation", "First point"] + (["Then run on."] if side == "top" else [])


@pytest.mark.skipif(os.name == "nt", reason="Windows refuses to replace a file another process has open")
def test_the_slides_pdf_is_replaced_whole_under_a_reader_of_it(tmp_path: Path) -> None:
    """Two classifies of PDFs with notes into one folder: the second's slides.pdf never changes
    the file under the first's open document, which reads its pages from it as they are asked
    for (`write_bytes` emptied it: "page 4: Failed to load page" in the first's render_debug, 1
    run in 9), and nothing is left beside it. (Padded past what PDFium reads at its open.)"""
    first, second = tmp_path / "first.pdf", tmp_path / "second.pdf"
    first.write_bytes(pdf_page(screen_content("right") + b"%" + b"." * 200_000 + b"\n", {}, 726, 272))
    second.write_bytes(pdf_page(screen_content("top") + b"%" + b"." * 100_000 + b"\n", {}, 363, 544))
    slides = notes.prepare(first, tmp_path).pdf
    shown = Document(slides)
    try:
        assert notes.prepare(second, tmp_path).pdf == slides
        assert "".join(c.c for c in shown[0].chars()).replace(" ", "") == "MotivationFirstpointMotivationStartslowly."
        assert extract(slides, ["1"])["pages"][0]["spans"][-1]["text"] == "Then run on."
    finally:
        shown.close()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["first.pdf", "second.pdf", "slides.pdf"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX modes")
def test_the_slides_pdf_has_the_mode_any_file_written_has(tmp_path: Path) -> None:
    """The umask's mode, as `write_bytes` gave it: written through mkstemp it was 0600."""
    old = os.umask(0o022)
    try:
        notes.write_slides(tmp_path / "slides.pdf", b"%PDF-1.7")
    finally:
        os.umask(old)
    assert os.stat(tmp_path / "slides.pdf").st_mode & 0o777 == 0o644


def test_a_slides_pdf_that_cannot_be_replaced_is_written_in_place(tmp_path: Path,
                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows refuses to replace a file held open without FILE_SHARE_DELETE: tried again after
    each wait, then written in place as `write_bytes` did, whole, and nothing left beside it."""
    tries: list[str] = []

    def refused(src: object, dst: object) -> None:
        tries.append(str(dst))
        raise PermissionError(13, "in use", str(dst))

    (tmp_path / "slides.pdf").write_bytes(b"%PDF-1.7 the old slides, longer than the new")
    monkeypatch.setattr(notes, "REPLACE_WAITS", (0.0, 0.0))
    monkeypatch.setattr(os, "replace", refused)
    notes.write_slides(tmp_path / "slides.pdf", b"%PDF-1.7 new")
    monkeypatch.undo()
    assert len(tries) == 3
    assert (tmp_path / "slides.pdf").read_bytes() == b"%PDF-1.7 new"
    assert [p.name for p in tmp_path.iterdir()] == ["slides.pdf"]


def test_a_page_carries_its_notes_and_those_of_a_note_after_the_frame_before() -> None:
    """The blocks beside a page, two page widths right: this page's under `beamer2slides notes`,
    the page before's under `beamer2slides notes before`; overlay steps beamer hides further off
    are no note."""
    def text_line(text: str, x: float, y: float) -> list[Char]:
        out: list[Char] = []
        for w in text.split():
            out += word(w, x, y=y, size=10.0, font="CMR10")
            x += 5.0 * len(w) + 4.0
        return out
    glyphs = (text_line("Hidden step", 2036.0, -1868.0) + text_line("beamer2slides notes before", 726.0, 14.0)
              + text_line("After it.", 726.0, 33.0) + text_line("beamer2slides notes", 726.0, 52.0)
              + text_line("Mine.", 726.0, 71.0) + text_line("On the slide", 20.0, 100.0))
    assert notes.carried_blocks(glyphs, 362.8, []) == notes.CarriedNotes(here="Mine.", before="After it.")
    assert notes.carried_blocks(text_line("Hidden step", 2036.0, -1868.0), 362.8, []) == \
        notes.CarriedNotes(here="", before="")
    # a link's address, from the links beside the page only
    linked = text_line("beamer2slides notes", 726.0, 14.0) + text_line("See here.", 726.0, 33.0)
    uris = [((744.0, 24.0, 772.0, 36.0), "https://example.com/a"), ((0.0, 0.0, 360.0, 270.0), "https://x.org/")]
    assert notes.carried_blocks(linked, 362.8, uris).here == "See here. (https://example.com/a)"


# --- reading rules, on made-up lines ------------------------------------------------------------------

def line(text: str, *, x0: float, x1: float, y: float, label: str | None, text_x: float,
         first_word: float) -> NoteLine:
    return NoteLine(x0=x0, x1=x1, baseline=y, size=10.0, label=label, text_x=text_x, first_word=first_word, text=text)


def prose(text: str, x1: float, y: float) -> NoteLine:
    return line(text, x0=28.0, x1=x1, y=y, label=None, text_x=28.0, first_word=20.0)


def test_a_short_line_ends_its_paragraph() -> None:
    """Notes are justified without indent or room between paragraphs: a line ends a paragraph
    when the next line's first word would have fitted after it."""
    lines = [prose("The first paragraph runs to", 334.0, 84.0), prose("the next line.", 120.0, 97.5),
             prose("The second one is short.", 200.0, 111.0), prose("A third.", 60.0, 124.5)]
    assert notes.note_text(lines) == "The first paragraph runs to the next line.\nThe second one is short.\nA third."


def test_a_hyphenated_word_is_one_word_and_items_are_lines() -> None:
    lines = [prose("Points to make, all of them impor-", 334.0, 84.0), prose("tant:", 60.0, 97.5),
             line("• the first", x0=39.7, x1=120.0, y=115.0, label="•", text_x=47.0, first_word=5.0),
             line("• the second, which is long enough to run on to a", x0=39.7, x1=334.0, y=133.0, label="•",
                  text_x=47.0, first_word=5.0),
             line("second line", x0=47.0, x1=100.0, y=146.5, label=None, text_x=47.0, first_word=30.0),
             line("◦ nested under it", x0=56.0, x1=150.0, y=164.0, label="◦", text_x=63.0, first_word=5.0),
             prose("And prose again.", 120.0, 182.0)]
    assert notes.note_text(lines) == ("Points to make, all of them important:\n• the first\n"
                                      "• the second, which is long enough to run on to a second line\n"
                                      "  ◦ nested under it\nAnd prose again.")


def test_note_items_are_numbered_lines_and_a_number_starting_prose_is_not() -> None:
    """`\\note[item]`s stand at the note's left edge: their labels line up, so they are items. A
    lone line starting with a number is prose."""
    items = [line(f"{n}. Item {n}.", x0=37.0, x1=150.0, y=55.0 + 12 * n, label=f"{n}.", text_x=46.0,
                  first_word=8.0) for n in (1, 2)]
    assert notes.note_text(items) == "1. Item 1.\n2. Item 2."
    lone = [line("3. is the answer.", x0=28.0, x1=120.0, y=84.0, label="3.", text_x=36.0, first_word=8.0)]
    assert notes.paragraphs(lone)[0].item is False


def test_two_notes_on_one_frame_are_two_sentences() -> None:
    """Beamer sets two \\note commands of a frame one after the other with nothing between them."""
    assert notes.note_text([prose("A note on every step.Only on the second step.", 300.0, 84.0)]) == \
        "A note on every step. Only on the second step."


def test_scripts_are_unicode_where_unicode_has_them() -> None:
    assert (notes.superscript("2"), notes.superscript("n+1"), notes.superscript("*"), notes.superscript("′")) == \
        ("²", "ⁿ⁺¹", "*", "′")
    assert (notes.subscript("i"), notes.subscript("12"), notes.subscript("max"), notes.subscript("q")) == \
        ("ᵢ", "₁₂", "ₘₐₓ", "_q")
    assert notes.superscript("Ω") == "^Ω" and notes.superscript("qz") == "^(qz)"


def char(c: str, x: float, *, y: float, size: float, font: str) -> Char:
    advance = 0.5 * size
    return Char(c=c, font=font, size=size, color=0, alpha=255, origin=(x, y),
                box=char_box(x, y, 1.0, 0.0, advance, size, 0.75, -0.25), dir=(1.0, 0.0), obj=1, font_id=1,
                advance=advance, synthetic=False, ascent=0.75, descent=-0.25, exact_advance=True,
                ink=char_box(x, y, 1.0, 0.0, advance, size, 0.75, -0.25))


def word(text: str, x: float, *, y: float, size: float, font: str) -> list[Char]:
    return [char(c, x + 0.5 * size * k, y=y, size=size, font=font) for k, c in enumerate(text)]


def test_a_line_reads_its_scripts_accents_ligatures_and_style_changes() -> None:
    """x² is no 'x 2', OT1's accent before its letter is the accented letter, a ligature is its
    letters, and a word half in bold is one word."""
    glyphs = (word("x", 10.0, y=100.0, size=10.0, font="CMMI10") + word("2", 15.5, y=96.0, size=7.0, font="CMR7")
              + word("Caf´e", 30.0, y=100.0, size=10.0, font="CMR10")
              + word("e\ufb03", 60.0, y=100.0, size=10.0, font="CMR10")
              + word("half", 80.0, y=100.0, size=10.0, font="CMBX10") + word("way", 100.0, y=100.0, size=10.0,
                                                                              font="CMR10"))
    [only] = notes.split_lines(glyphs)
    assert notes.read_line(only, {}).text == "x² Café effi halfway"


def test_lines_split_where_the_pen_goes_down_or_back() -> None:
    glyphs = word("one", 10.0, y=100.0, size=10.0, font="CMR10") + word("two", 10.0, y=113.5, size=10.0, font="CMR10")
    assert [notes.read_line(l, {}).text for l in notes.split_lines(glyphs)] == ["one", "two"]


def test_a_link_says_its_address_when_its_words_do_not() -> None:
    glyphs = word("see", 10.0, y=100.0, size=10.0, font="CMR10") + word("here", 30.0, y=100.0, size=10.0,
                                                                        font="CMR10") \
        + word("x.org", 60.0, y=100.0, size=10.0, font="CMR10")
    links = notes.link_marks(glyphs, [((29.0, 90.0, 51.0, 102.0), "https://example.com/a"),
                                      ((59.0, 90.0, 85.0, 102.0), "https://x.org/")])
    [only] = notes.split_lines(glyphs)
    assert notes.read_line(only, links).text == "see here (https://example.com/a) x.org"


# --- pages ----------------------------------------------------------------------------------------

def test_plain_note_pages_are_told_by_their_labels() -> None:
    """Slides count frames, note pages their page number: ['1', '2'(note), '2', '4'(note)]."""
    assert notes.plain_notes([1, 3], ["1", "2", "2", "4"]) == [1, 3]
    # a deck without notes: only its first pages, in a row, carry their own number
    assert notes.plain_notes([1, 2], ["1", "2", "3", "3"]) == []
    assert notes.plain_notes([1], ["1", "2", "2", "3"]) == []
    # no labels at all: nothing to tell them by
    assert notes.plain_notes([1, 3], ["", "", "", ""]) == []


def frame_view(title: str, words: str, frame: tuple[int, int] | None) -> StepView:
    """A 4:3 slide as `same_frame` sees it: its title, its words on one line, Madrid's footline."""
    spans = [ViewSpan(text=title, bbox=(8.5, 8.8, 60.0, 23.2), baseline=20.0, size=14.35, level=True)]
    x = 11.0
    for line, y, size in ((words, 120.0, 10.91), ("Alice Author Edge Scheduling March 2027 1 / 2", 269.0, 5.98)):
        for w in line.split():
            spans.append(ViewSpan(text=w, bbox=(x, y - 0.75 * size, x + 0.5 * size * len(w), y + 0.25 * size),
                                  baseline=y, size=size, level=True))
            x += 0.5 * size * (len(w) + 1)
        x = 11.0
    return step_view(spans, [], 272.13, frame, NO_FURNITURE, None)


def test_a_frames_last_step_carries_every_steps_note() -> None:
    view = frame_view("Overlays", "First step Second step", None)
    other = frame_view("Elsewhere", "Something else", None)
    got = notes.carried({0: "Every step.", 1: "Every step. Only the second.", 2: "Every step.", 3: "Mine."},
                        ["9", "9", "9", "9"], {0: view, 1: view, 2: view, 3: other})
    assert got == {0: "Every step.", 1: "Every step. Only the second.", 2: "Every step. Only the second.",
                   3: "Mine."}
    assert notes.union("A.", "B.") == "A.\nB."
    # r_toc_notes: a figure-only frame's note stays off the uncounted outline after it, by the
    # navigation symbols and, without them, by its words beside the footline
    for first, then in ((None, None), ((1, 1), (2, 2))):
        figure, outline = frame_view("Architecture", "", first), frame_view("Outline", "1 Introduction", then)
        assert notes.carried({0: "Explain the three tiers."}, ["1", "1"], {0: figure, 1: outline}) == \
            {0: "Explain the three tiers."}
    # v5_backups: uncounted backups titled alike after "Latency" share its number, not a frame
    latency, a, b = frame_view("Latency", "Median latency", None), frame_view("Backup", "A 1 B 2", None), \
        frame_view("Backup", "C 3 D 4", None)
    assert notes.carried({1: "The first table."}, ["1", "1", "1"], {0: latency, 1: a, 2: b}) == {1: "The first table."}


def test_pages_pair_in_order_or_frame_by_frame() -> None:
    assert notes.pair_pages(["1", "2", "2"], ["1", "2", "2"]) == [0, 1, 2]
    # a handout: one page per frame, the frame's last step
    assert notes.pair_pages(["1", "2", "3"], ["1", "2", "2", "2", "3"]) == [0, 3, 4]
    assert notes.pair_pages(["1", "2", "4"], ["1", "2", "2", "3"]) is None
    assert notes.word_share(["a", "b", "c", "d"], ["a", "b", "c", "x"]) == 0.75
    assert notes.word_share([], []) == 1.0


# --- notes from the source ------------------------------------------------------------------------

def require_tex(engine: str) -> None:
    if shutil.which(engine, path=tex_env()["PATH"]) is None:
        # CI says it has TeX (`$B2S_REQUIRE_TEX`): a job that skipped every compile would pass
        (pytest.fail if os.environ.get("B2S_REQUIRE_TEX") else pytest.skip)(f"{engine} not found")


def source_copy(tmp_path: Path, text: str) -> Path:
    tex = tmp_path / "src" / "talk.tex"
    tex.parent.mkdir(parents=True)
    tex.write_text(text, encoding="utf-8")
    return tex


@pytest.mark.needs_decks("30_speaker_notes.tex", "out/30_speaker_notes.pdf", "out/30_speaker_notes-handout.pdf",
                         "out/01_basic.pdf")
def test_notes_come_from_the_source_when_the_pdf_has_none(tmp_path: Path) -> None:
    """`convert deck.pdf --tex deck.tex`: the source compiled once more with notes shown, its note
    pages paired with the PDF's slides - the PDF as built, its handout (one page per frame, the
    last step's notes), and not another deck's PDF."""
    require_tex("pdflatex")
    tex = source_copy(tmp_path, TEX.read_text(encoding="utf-8"))
    compiled = notes.compile_notes(tex, tmp_path / "work")
    assert isinstance(compiled, Prepared), compiled
    for pdf in (PLAIN_BUILD, HANDOUT_BUILD):
        found = notes.match_notes(pdf, compiled, tex)
        assert found.outcome == "found", found.message
        frames = notes_score.score(pdf, None)
        got = {f.title: found.notes.get(f.page) for f in frames}
        assert got == EXPECTED
    other = notes.match_notes(DECKS / "out" / "01_basic.pdf", compiled, tex)
    assert other.outcome == "mismatch" and "01_basic.pdf" in other.message


def test_a_source_without_notes_or_engine_is_said_so(tmp_path: Path) -> None:
    body = "\\documentclass{beamer}\n\\begin{document}\n\\begin{frame}{A}Hi\\end{frame}\n\\end{document}\n"
    none = notes.notes_from_source(source_copy(tmp_path / "a", body), PLAIN_BUILD, tmp_path / "wa")
    assert (none.outcome, none.notes) == ("no-notes", {})
    missing = source_copy(tmp_path / "b", "% !TEX program = nosuchtex\n" + body.replace("Hi", "Hi\\note{x}"))
    found = notes.notes_from_source(missing, PLAIN_BUILD, tmp_path / "wb")
    assert isinstance(found, SourceNotes) and found.outcome == "no-engine" and "nosuchtex" in found.message


def test_only_a_named_source_is_compiled(tmp_path: Path) -> None:
    """A .tex beside the PDF is named as a hint, never compiled unasked."""
    pdf = tmp_path / "talk.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    assert notes.source_beside(pdf) is None
    (tmp_path / "talk.tex").write_text("% \\note{commented}\n\\begin{frame}\\end{frame}\n", encoding="utf-8")
    assert notes.source_beside(pdf) is None
    (tmp_path / "talk.tex").write_text("\\begin{frame}\\note{Say hi.}\\end{frame}\n", encoding="utf-8")
    assert notes.source_beside(pdf) == tmp_path / "talk.tex"
