"""How lone lines under pictures are aligned and which text box an item joins, on pages taken from
pdflatex PDFs of the review's hunt reproducers (their geometry as extract read it):

- names centred under three photos in \\hfill-separated minipages are centred on their photos
  (`centred_under_figure`), the third no \\hfill piece of the first (figures hunt, captions.tex);
- a description item whose label is too wide for the label column, set from the column's left
  edge with no tab, is in its list's box (`over_wide_label`; lists hunt, l3_struct p7).

And what they must not change: a caption set from its picture's left edge stays left, an \\hfill
piece under a picture is still one, and a sentence opening on a word in the labels' colour under
a description list is no item of it."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.raw_types import RawDrawing, RawImage, RawPage, RawSpan

W, H = 362.83, 272.13
BODY = 10.909
BLUE, BLACK = "#3333b3", "#000000"
Word = tuple[str, str, float, float, float, float, str]
"""(text, font, size, x0, x1, baseline, colour)."""


def spans(words: list[Word]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": colour, "alpha": 255,
             "origin": [x0, base], "bbox": [x0, base - 0.78 * size, x1, base + 0.22 * size], "dir": [1.0, 0.0],
             "smallcaps": False}
            for i, (text, font, size, x0, x1, base, colour) in enumerate(words)]


def image(k: int, bbox: list[float]) -> RawImage:
    return {"id": f"p0i{k}", "bbox": bbox, "px": [600, 800]}


def stroke(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [x0, y0, x1, y1], "fill": None, "stroke": "#000000",
            "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {},
            "path": [("l", [[x0, y0], [x1, y1]])]}


def page(words: list[Word], images: list[RawImage]) -> RawPage:
    return drawn(words, images, [])


def drawn(words: list[Word], images: list[RawImage], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": spans(words), "images": images, "drawings": drawings,
            "links": [], "frame_label": None}


def boxes(p: RawPage) -> list[list[ir.Paragraph]]:
    slide = classify_page(p, BODY)
    return [e["paragraphs"] for e in slide["elements"] if e["kind"] == "text"]


def said(p: ir.Paragraph) -> str:
    return "".join(r["text"] for r in p["runs"]).replace(" ", " ")


def row(font: str, size: float, base: float, placed: list[tuple[str, float, float]], colour: str) -> list[Word]:
    return [(text, font, size, x0, x1, base, colour) for text, x0, x1 in placed]


TITLE = row("CMSS12", 14.346, 21.06, [("Team", 8.5, 40.96)], BLUE)
INTRO = row("CMSS10", 10.909, 72.23, [("Our", 28.35, 45.72), ("team", 49.36, 72.04), ("spans", 75.68, 100.53),
                                      ("design", 104.16, 132.5), ("and", 136.13, 152.62),
                                      ("engineering.", 156.27, 210.53)], BLACK)
PHOTOS = [image(0, [37.53, 87.31, 111.0, 185.27]), image(1, [144.68, 88.27, 218.15, 186.23]),
          image(2, [251.83, 88.27, 325.3, 186.23])]


def test_names_under_photos_in_columns_are_centred_on_their_photos():
    """Three \\hfill-separated minipages, \\centering, a photo, a name and a \\small role under
    it. Only the middle column is centred on the page: 'Ana Ruiz | Design' came out left, and
    'Chen Wei', ending at 310.61 where a quotation from 'Ana Ruiz' (53.36) would end, was its
    \\hfill piece - right-aligned, and 'Frontend' a box of its own."""
    words = TITLE + INTRO
    words += row("CMSS10", 10.909, 198.81, [("Ana", 53.36, 71.49), ("Ruiz", 75.12, 95.12)], BLACK)
    words += row("CMSS10", 9.963, 212.36, [("Design", 60.29, 88.22)], BLACK)
    words += row("CMSS10", 10.909, 199.78, [("Ben", 155.46, 173.2), ("Okafor", 176.83, 207.32)], BLACK)
    words += row("CMSS10", 9.963, 213.33, [("Backend", 163.83, 198.96)], BLACK)
    words += row("CMSS10", 10.909, 199.78, [("Chen", 266.48, 289.54), ("Wei", 293.17, 310.61)], BLACK)
    words += row("CMSS10", 9.963, 213.33, [("Frontend", 269.94, 307.15)], BLACK)
    found = {tuple(said(p) for p in b): [p["align"] for p in b] for b in boxes(page(words, PHOTOS))}
    for name, role in (("Ana Ruiz", "Design"), ("Ben Okafor", "Backend"), ("Chen Wei", "Frontend")):
        assert found.get((name, role)) == ["center", "center"], found


def test_a_name_broken_under_its_photo_is_centred_with_its_role():
    """'Dr. Carol' over 'Whitfield' under the third of three photos, starting 0.28 pt apart: a
    paragraph read as left, and the centred role under it a box of its own (layout hunt,
    team.tex). Centred, its lines keep their break (a soft one: centred lines broken where
    a greedy wrap would not break, `text_element`'s `unbalanced`)."""
    words = TITLE + row("CMSS10", 10.91, 157.03, [("Dr.", 270.64, 285.26), ("Carol", 288.89, 312.56)], BLACK)
    words += row("CMSS10", 10.91, 170.58, [("Whitfield", 270.92, 312.29)], BLACK)
    words += row("CMSS10", 9.96, 183.53, [("Research", 273.33, 309.88)], BLACK)
    photo = image(0, [248.77, 80.19, 334.49, 144.48])
    found = {tuple(said(p) for p in b): [p["align"] for p in b] for b in boxes(page(words, [photo]))}
    assert found.get(("Dr. Carol\vWhitfield", "Research")) == ["center", "center"], found


def test_a_footnote_under_its_rule_stays_left():
    """A footnote whose middle is 1 pt off the middle of beamer's footnote rule over it
    (talks hunt, r_blockbar): a rule is no picture to centre a caption on."""
    words = TITLE + INTRO + [("1", "CMSS8", 5.978, 23.82, 27.0, 255.7, BLACK)] + row("CMSS9", 8.966, 259.51, [
        ("Typically", 27.5, 61.35), ("1-3", 64.43, 78.23), ("bend", 81.3, 99.9), ("sensors.", 102.97, 132.45)], BLACK)
    found = [(said(p), p["align"]) for b in boxes(drawn(words, [], [stroke(0, 10.91, 248.99, 147.31, 248.99)])) for p in b]
    notes = [align for text, align in found if "sensors" in text]
    assert notes == ["left"], found


def test_a_caption_set_from_its_pictures_left_edge_stays_left():
    """A caption starting where its picture starts, shorter than it and not centred on it."""
    words = TITLE + INTRO + row("CMSS10", 10.909, 199.0, [
        ("Survey", 144.68, 176.0), ("sites", 179.6, 201.0), ("in", 204.6, 213.0), ("2024", 216.6, 238.0)], BLACK)
    found = {tuple(said(p) for p in b): [p["align"] for p in b] for b in boxes(page(words, PHOTOS[1:2]))}
    assert found.get(("Survey sites in 2024",)) == ["left"], found


def test_an_hfill_piece_under_a_picture_is_still_a_piece():
    """'Source: reef survey \\hfill (2024)' under a picture as wide as the text: the piece ends at
    the margin, right of a centre it is nowhere near - still pushed there by an \\hfill."""
    words = TITLE + INTRO + row("CMSS10", 10.909, 199.0, [
        ("Source:", 28.35, 62.0), ("reef", 65.6, 84.0), ("survey", 87.6, 118.0), ("(2024)", 305.0, 334.48)], BLACK)
    picture = image(0, [28.35, 87.0, 334.48, 185.0])
    found = [(said(p), p["align"]) for b in boxes(page(words, [picture])) for p in b]
    assert ("(2024)", "right") in found and ("Source: reef survey", "left") in found, found


DESCRIPTION = row("CMSS12", 14.346, 42.81, [("Description,", 8.5, 76.55), ("default", 81.1, 120.17),
                                            ("width", 124.74, 156.34)], BLUE)
API = row("SFSS1095", 10.909, 126.96, [("API", 67.98, 85.03)], BLUE) + \
    row("SFSS1095", 10.909, 126.96, [("Application", 90.48, 141.33), ("programming", 144.94, 204.27),
                                     ("interface", 207.89, 246.53)], BLACK)
CLI = row("SFSS1095", 10.909, 160.03, [("CLI", 69.27, 85.02)], BLUE) + \
    row("SFSS1095", 10.909, 160.03, [("Command", 90.47, 136.27), ("line", 139.88, 155.36),
                                     ("interface", 158.97, 197.61)], BLACK)


def wide_item(base: float) -> list[Word]:
    return row("SFSS1095", 10.909, base, [("Very", 28.35, 48.68), ("long", 52.3, 71.24), ("label", 74.85, 95.82),
                                          ("here", 99.44, 118.31)], BLUE) + \
        row("SFSS1095", 10.909, base, [("With", 123.77, 145.98), ("a", 149.59, 154.78),
                                       ("description", 158.39, 206.96), ("after", 210.57, 231.47),
                                       ("it", 235.08, 241.54)], BLACK)


def test_a_description_label_wider_than_its_column_stays_in_the_lists_box():
    """\\item[Very long label here] between [API] and [CLI] in a default-width description: the
    short labels end together at 85.03 and their text is tabbed to 90.48; the long one starts
    at 28.35, at the label column's left edge, its text 5.46 pt on (the others' \\labelsep 5.45).
    With no tab it was a box of its own, and the list three."""
    found = [[said(p) for p in b] for b in boxes(page(DESCRIPTION + API + wide_item(143.49) + CLI, []))]
    assert ["API\tApplication programming interface", "Very long label here With a description after it",
            "CLI\tCommand line interface"] in found, found


def test_a_wide_label_opening_the_list_takes_the_tabbed_items_after_it():
    """The same list with the long label first: the tabbed items join its box."""
    words = DESCRIPTION + wide_item(126.96) + \
        [(t, f, s, x0, x1, b + 16.53, c) for t, f, s, x0, x1, b, c in API] + CLI
    found = [[said(p) for p in b] for b in boxes(page(words, []))]
    assert ["Very long label here With a description after it", "API\tApplication programming interface",
            "CLI\tCommand line interface"] in found, found


def test_a_sentence_opening_on_a_word_in_the_labels_colour_is_no_item():
    """'\\structure{Note} the interface...' at the margin under the list: its coloured word is
    set off by a word space, not the items' \\labelsep - a sentence of its own box."""
    note = row("SFSS1095", 10.909, 160.03, [("Note", 28.35, 50.0)], BLUE) + \
        row("SFSS1095", 10.909, 160.03, [("the", 53.62, 68.0), ("interface", 71.62, 110.0),
                                         ("changes", 113.62, 150.0)], BLACK)
    found = [[said(p) for p in b] for b in boxes(page(DESCRIPTION + API + note, []))]
    assert ["Note the interface changes"] in found, found
