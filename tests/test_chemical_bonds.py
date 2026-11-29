"""A chemfig structural formula is one picture with its atoms (`classify_graphics.chemical_bonds`),
on pages with the geometry of a pdflatex reproducer (\\chemfig{H_3C-CH_2-OH} and acetic acid,
\\chemfig{C(-[2]H)(-[6]H)(-[4]H)-C(=[1]O)-[7]OH}). Its level bonds, 20.8 pt long, were read as
fraction bars and left in the background, the atoms loose text boxes ("H3 C", "CH2", "OH"), and
the acetic acid two pictures and a native "H". A fraction's bar, an underscore, a struck word
rules set a word space off their words, and TikZ dashes chaining words or a timeline's years stay
as they were: an atom is written in element symbols or the groups chemists abbreviate. A formula
set in a sentence is a hole of its line, the sentence's words text (`join_inline_formulas`)."""

from beamer2slides import ir
from beamer2slides.classify import Rect, classify_page
from beamer2slides.classify_graphics import atom_text, chemical_bonds
from beamer2slides.raw_types import RawDrawing, RawPage, RawSpan

W, H = 364.19, 273.14
BODY = 10.909
Glyphs = tuple[str, str, float, float, float, float, float]
"""(text, font, size, x0, top, x1, baseline): the box runs from top 1.0 em down."""


def spans(glyphs: list[Glyphs]) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, size, x0, top, x1, base) in enumerate(glyphs)]


def line(k: int, x0: float, y0: float, x1: float, y1: float) -> RawDrawing:
    return {"id": f"p0d{k}", "type": "s", "items": "l", "bbox": [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)],
            "fill": None, "stroke": "#000000", "width": 0.4, "fill_opacity": 1.0, "stroke_opacity": 1.0,
            "soft_mask": False, "corners": {}, "path": [("l", [[x0, y0], [x1, y1]])]}


def page(words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [W, H], "spans": words, "images": [], "drawings": drawings,
            "links": [], "frame_label": None}


def kinds(slide: ir.Slide) -> list[str]:
    return [e["kind"] for e in slide["elements"]]


ETHANOL = spans([("H", "CMR10", BODY, 28.35, 135.95, 36.53, 144.48), ("3", "CMR8", 7.97, 36.53, 139.88, 40.76, 146.11),
                 ("C", "CMR10", BODY, 41.26, 135.95, 49.14, 144.48), ("CH", "CMR10", BODY, 73.99, 136.01, 90.05, 144.54),
                 ("2", "CMR8", 7.97, 90.05, 139.94, 94.28, 146.17), ("OH", "CMR10", BODY, 116.81, 136.07, 133.48, 144.6)])
ETHANOL_BONDS = [line(0, 51.13, 140.75, 72.0, 140.75), line(1, 96.77, 141.63, 114.82, 141.63)]


def test_a_chain_of_bonds_is_one_picture_with_its_atoms():
    slide = classify_page(page(ETHANOL, ETHANOL_BONDS), BODY)
    assert kinds(slide) == ["image"]  # was three text boxes, the bonds in the background
    assert slide["left_in_background"] == []


def test_a_formula_whose_level_bonds_meet_its_other_bonds_through_atoms_is_one_picture():
    atoms = spans([("C", "CMR10", BODY, 161.74, 125.82, 169.62, 134.35), ("H", "CMR10", BODY, 161.59, 93.16, 169.77, 101.68),
                   ("H", "CMR10", BODY, 161.59, 158.61, 169.77, 167.14), ("H", "CMR10", BODY, 128.86, 125.89, 137.04, 134.41),
                   ("C", "CMR10", BODY, 194.47, 125.89, 202.34, 134.41), ("O", "CMR10", BODY, 217.31, 102.74, 225.78, 111.27),
                   ("OH", "CMR10", BODY, 217.31, 149.03, 233.97, 157.55)])
    bonds = [line(0, 165.68, 103.68, 165.68, 124.9), line(1, 165.68, 136.34, 165.68, 157.57),
             line(2, 139.04, 130.62, 159.75, 130.62), line(3, 171.61, 130.62, 192.48, 130.62),
             line(4, 202.9, 124.72, 215.65, 111.97), line(5, 204.31, 126.13, 217.06, 113.38),
             line(6, 203.61, 135.82, 216.35, 148.57)]
    slide = classify_page(page(atoms, bonds), BODY)
    assert kinds(slide) == ["image"]  # was two pictures and a native "H"


def bars_of(words: list[RawSpan], bars: list[Rect]) -> list[Rect]:
    return chemical_bonds(bars, words, [], BODY)[0]


def test_ethanol_bonds_are_bonds_and_one_formula():
    bars = [Rect.of(d["bbox"]) for d in ETHANOL_BONDS]
    bonds, formulas = chemical_bonds(bars, ETHANOL, [], BODY)
    assert bonds == bars
    assert [[round(v, 2) for v in f.as_list()] for f in formulas] == [[28.35, 135.95, 133.48, 147.91]]


def test_a_fraction_bar_between_words_is_no_bond():
    # x = \frac{a}{b} = y ... = \frac{c}{d}: parts over and under each bar (02_math: the
    # numerator's box reaches 0.17 pt past the bar, the denominator's starts 0.26 pt under it)
    words = spans([("x", "CMMI10", BODY, 40.0, 136.0, 46.0, 144.5), ("=", "CMR10", BODY, 49.0, 136.0, 57.0, 144.5),
                   ("a", "CMMI8", 7.97, 63.0, 133.0, 67.5, 139.0), ("b", "CMMI8", 7.97, 63.0, 141.1, 67.5, 147.0),
                   ("=", "CMR10", BODY, 72.0, 136.0, 80.0, 144.5), ("c", "CMMI8", 7.97, 86.0, 133.0, 90.5, 139.0),
                   ("d", "CMMI8", 7.97, 86.0, 141.1, 90.5, 147.0), ("y", "CMMI10", BODY, 95.0, 136.0, 101.0, 144.5)])
    assert bars_of(words, [Rect(x0=59.0, y0=140.8, x1=70.0, y1=140.8), Rect(x0=82.0, y0=140.8, x1=93.0, y1=140.8)]) == []


def test_rules_a_word_space_off_their_words_are_no_bonds():
    # xdvipdfmx strokes \rule[0.5ex]{1em}{0.4pt}: "A — B — C" with word spaces (3.64 pt)
    words = spans([("A", "CMR10", BODY, 40.0, 136.0, 48.0, 144.5), ("B", "CMR10", BODY, 62.55, 136.0, 70.0, 144.5),
                   ("C", "CMR10", BODY, 84.55, 136.0, 92.0, 144.5)])
    assert bars_of(words, [Rect(x0=51.64, y0=141.5, x1=58.91, y1=141.5), Rect(x0=73.64, y0=141.5, x1=80.91, y1=141.5)]) == []


def test_a_lone_bar_between_two_words_is_no_bond():
    words = spans([("H", "CMR10", BODY, 40.0, 136.0, 48.0, 144.5), ("H", "CMR10", BODY, 70.0, 136.0, 78.0, 144.5)])
    assert bars_of(words, [Rect(x0=50.0, y0=140.8, x1=68.0, y1=140.8)]) == []


def test_underscores_and_struck_words_are_no_bonds():
    # snake\_case\_name: OT1's rules stand on the baseline, the words abutting them
    snake = spans([("snake", "CMR10", BODY, 40.0, 136.0, 66.0, 144.5), ("case", "CMR10", BODY, 70.5, 136.0, 90.0, 144.5),
                   ("name", "CMR10", BODY, 94.5, 136.0, 118.0, 144.5)])
    assert bars_of(snake, [Rect(x0=66.6, y0=144.4, x1=69.9, y1=144.4), Rect(x0=90.6, y0=144.4, x1=93.9, y1=144.4)]) == []
    # \sout{gone} between two words, twice
    struck = spans([("a", "CMR10", BODY, 40.0, 136.0, 45.0, 144.5), ("gone", "CMR10", BODY, 48.6, 136.0, 70.0, 144.5),
                    ("b", "CMR10", BODY, 73.6, 136.0, 78.0, 144.5), ("gone", "CMR10", BODY, 81.6, 136.0, 103.0, 144.5),
                    ("c", "CMR10", BODY, 106.6, 136.0, 111.0, 144.5)])
    assert bars_of(struck, [Rect(x0=48.6, y0=141.0, x1=70.0, y1=141.0), Rect(x0=81.6, y0=141.0, x1=103.0, y1=141.0)]) == []


def test_drawn_dashes_chaining_words_are_no_bonds():
    # Route: Berlin\\dash Paris\\dash Rome\\dash Madrid, with \\dash a \\tikz\\draw (0,.45ex)--(1.2em,.45ex);
    # 0.2 pt off its words: as bonds "Route:" and "Berlin" went into the background as a figure's
    route = spans([("Route:", "CMSS10", BODY, 28.35, 114.26, 58.27, 122.79), ("Berlin", "CMSS10", BODY, 63.12, 114.26, 89.76, 122.79),
                   ("Paris", "CMSS10", BODY, 103.34, 114.26, 125.42, 122.79), ("Rome", "CMSS10", BODY, 138.95, 114.26, 164.94, 122.79),
                   ("Madrid,", "CMSS10", BODY, 178.45, 114.26, 213.83, 122.79)])
    dashes = [line(0, 90.05, 117.7, 103.14, 117.7), line(1, 125.66, 117.7, 138.75, 117.7), line(2, 165.16, 117.7, 178.25, 117.7)]
    assert bars_of(route, [Rect.of(d["bbox"]) for d in dashes]) == []
    slide = classify_page(page(route, dashes), BODY)
    assert not any(e["kind"] == "image" and e["role"] == "figure" for e in slide["elements"])
    assert all(entry["reason"] != "figure" for entry in slide["left_in_background"])


def test_a_timelines_lines_between_its_years_are_no_bonds():
    # TikZ nodes 2019 .. 2022 at inner sep=1pt, \\draw (a) -- (b): lines 1.2 pt off the years
    years = spans([("2019", "CMSS10", BODY, 29.34, 110.88, 51.16, 119.4), ("2020", "CMSS10", BODY, 74.7, 110.88, 96.52, 119.4),
                   ("2021", "CMSS10", BODY, 120.05, 110.88, 141.87, 119.4), ("2022", "CMSS10", BODY, 165.41, 110.88, 187.22, 119.4)])
    assert bars_of(years, [Rect(x0=52.36, y0=115.83, x1=73.5, y1=115.83), Rect(x0=97.71, y0=115.83, x1=118.86, y1=115.83),
                           Rect(x0=143.07, y0=115.83, x1=164.21, y1=115.83)]) == []


def test_atoms_are_written_in_element_symbols():
    assert all(atom_text(t) for t in ["C", "OH", "H3C", "CH2", "NH3+", "COOH", "Cl", "R", "Ph", "Me", "Et", "Ts",
                                      "Nu", "X", "R′", "R'", "R″", "13CH3", "tBu", "Boc", "Ar"])
    assert not any(atom_text(t) for t in ["Berlin", "Paris", "Rome", "Madrid,", "2019", "Input", "Model", "plan", "Q", "Hx"])


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def plain(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def test_a_formula_in_a_sentence_is_a_hole_of_its_line():
    # Ethanol is \\chemfig{H_3C-CH_2-OH} in the lab.: its bonds cut the sentence in three pieces,
    # and the whole sentence was a figure's picture
    words = spans([("Ethanol", "CMSS10", BODY, 28.35, 119.83, 63.34, 128.36), ("is", "CMSS10", BODY, 66.98, 119.83, 73.75, 128.36),
                   ("H", "CMR10", BODY, 77.44, 119.83, 85.62, 128.36), ("3", "CMR8", 7.97, 85.62, 123.76, 89.85, 129.99),
                   ("C", "CMR10", BODY, 90.35, 119.83, 98.23, 128.36), ("CH", "CMR10", BODY, 123.08, 119.89, 139.14, 128.42),
                   ("2", "CMR8", 7.97, 139.14, 123.82, 143.37, 130.05), ("OH", "CMR10", BODY, 165.9, 119.95, 182.57, 128.48),
                   ("in", "CMSS10", BODY, 186.2, 119.83, 194.43, 128.36), ("the", "CMSS10", BODY, 198.06, 119.83, 212.47, 128.36),
                   ("lab.", "CMSS10", BODY, 216.12, 119.83, 232.6, 128.36)])
    slide = classify_page(page(words, [line(0, 100.22, 124.63, 121.09, 124.63), line(1, 145.86, 125.51, 163.91, 125.51)]), BODY)
    assert [(e["kind"], e["role"]) for e in slide["elements"] if e["kind"] == "image"] == [("image", "math")]
    assert [plain(t) for t in texts(slide)] == ["Ethanol is in the lab."]
    assert slide["left_in_background"] == []


def test_abbreviated_groups_primes_and_isotopes_are_atoms():
    # Tosylate \\chemfig{R'-O-Ts} and a substitution \\chemfig{X-CH_2-Nu} too. (CMR10 atoms, CMSY8 prime)
    d = spans([("Tosylate", "CMSS10", BODY, 28.35, 115.11, 66.14, 123.64), ("R", "CMR10", BODY, 69.8, 115.11, 77.83, 123.64),
               ("′", "CMSY8", 7.97, 77.83, 113.35, 80.13, 119.68), ("O", "CMR10", BODY, 103.7, 115.11, 112.18, 123.64),
               ("Ts", "CMR10", BODY, 134.58, 114.71, 146.75, 123.23), ("and", "CMSS10", BODY, 150.4, 115.11, 166.89, 123.64),
               ("a", "CMSS10", BODY, 170.52, 115.11, 175.76, 123.64), ("substitution", "CMSS10", BODY, 179.39, 115.11, 232.73, 123.64),
               ("X", "CMR10", BODY, 236.46, 115.11, 244.64, 123.64), ("CH", "CMR10", BODY, 269.33, 115.17, 285.4, 123.7),
               ("2", "CMR8", 7.97, 285.4, 119.11, 289.63, 125.34), ("Nu", "CMR10", BODY, 309.28, 115.23, 323.51, 123.76)])
    bars = [Rect(x0=82.62, y0=119.45, x1=101.71, y1=119.45), Rect(x0=114.18, y0=119.45, x1=132.59, y1=119.45),
            Rect(x0=246.63, y0=119.91, x1=267.34, y1=119.91), Rect(x0=292.12, y0=120.79, x1=307.29, y1=120.79)]
    bonds, formulas = chemical_bonds(bars, d, [], BODY)
    assert bonds == bars
    assert [round(f.x0, 2) for f in formulas] == [69.8, 236.46]  # R′ whole, X with its chain
    # Labelled \\chemfig{^{13}CH_3-OH} isotopes.: one bond between two compounds
    e = spans([("Labelled", "CMSS10", BODY, 28.35, 119.68, 65.93, 128.21), ("13", "CMR8", 7.97, 69.62, 118.02, 78.08, 124.25),
               ("CH", "CMR10", BODY, 78.59, 119.68, 94.65, 128.21), ("3", "CMR8", 7.97, 94.65, 123.62, 98.88, 129.85),
               ("OH", "CMR10", BODY, 121.41, 119.75, 138.07, 128.27), ("isotopes.", "CMSS10", BODY, 141.71, 119.68, 181.31, 128.21)])
    bond = [Rect(x0=101.37, y0=125.3, x1=119.41, y1=125.3)]
    assert chemical_bonds(bond, e, [], BODY)[0] == bond


def test_formulas_on_lines_one_above_the_other_are_each_a_hole():
    # Ethanol is \\chemfig{H_3C-CH_2-OH} in the lab. / Methyl ether \\chemfig{H_3C-O-Me} and more
    # Their boxes touch: as one cluster of graphics neither was a formula, and the second line's
    # bonds, under the first's atoms within 0.8 em, were no bonds at all.
    words = spans([("Ethanol", "CMSS10", BODY, 28.35, 89.92, 63.34, 98.44), ("is", "CMSS10", BODY, 66.98, 89.92, 73.75, 98.44),
                   ("H", "CMR10", BODY, 77.44, 89.92, 85.62, 98.44), ("3", "CMR8", 7.97, 85.62, 93.85, 89.85, 100.08),
                   ("C", "CMR10", BODY, 90.35, 89.92, 98.23, 98.44), ("CH", "CMR10", BODY, 123.08, 89.98, 139.14, 98.5),
                   ("2", "CMR8", 7.97, 139.14, 93.91, 143.37, 100.14), ("OH", "CMR10", BODY, 165.9, 90.04, 182.57, 98.56),
                   ("in", "CMSS10", BODY, 186.2, 89.92, 194.43, 98.44), ("the", "CMSS10", BODY, 198.06, 89.92, 212.47, 98.44),
                   ("lab.", "CMSS10", BODY, 216.12, 89.92, 232.6, 98.44),
                   ("Methyl", "CMSS10", BODY, 28.35, 103.47, 59.93, 111.99), ("ether", "CMSS10", BODY, 63.56, 103.47, 86.54, 111.99),
                   ("H", "CMR10", BODY, 90.22, 103.47, 98.41, 111.99), ("3", "CMR8", 7.97, 98.41, 107.4, 102.64, 113.63),
                   ("C", "CMR10", BODY, 103.14, 103.47, 111.02, 111.99), ("O", "CMR10", BODY, 135.56, 103.53, 144.04, 112.05),
                   ("Me", "CMR10", BODY, 165.11, 103.53, 179.95, 112.05), ("and", "CMSS10", BODY, 183.59, 103.47, 200.09, 111.99),
                   ("more", "CMSS10", BODY, 203.75, 103.47, 228.0, 111.99)])
    bonds = [line(0, 100.22, 94.71, 121.09, 94.71), line(1, 145.86, 95.59, 163.91, 95.59),
             line(2, 113.01, 108.26, 133.57, 108.26), line(3, 146.04, 108.26, 163.12, 108.26)]
    slide = classify_page(page(words, bonds), BODY)
    assert [e["role"] for e in slide["elements"] if e["kind"] == "image"] == ["math", "math"]
    assert [plain(t) for t in texts(slide)] == ["Ethanol is in the lab.", "Methyl ether and more"]
    assert slide["left_in_background"] == []
