"""A chemfig structural formula is one picture with its atoms (`classify_graphics.chemical_bonds`),
on pages with the geometry of a pdflatex reproducer (\\chemfig{H_3C-CH_2-OH} and acetic acid,
\\chemfig{C(-[2]H)(-[6]H)(-[4]H)-C(=[1]O)-[7]OH}). Its level bonds, 20.8 pt long, were read as
fraction bars and left in the background, the atoms loose text boxes ("H3 C", "CH2", "OH"), and
the acetic acid two pictures and a native "H". A fraction's bar, an underscore, a struck word
rules set a word space off their words, and TikZ dashes chaining words or a timeline's years stay
as they were: an atom is written in element symbols."""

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


def test_ethanol_bonds_are_bonds_and_their_atoms_held():
    bars = [Rect.of(d["bbox"]) for d in ETHANOL_BONDS]
    bonds, atoms = chemical_bonds(bars, ETHANOL, [], BODY)
    assert bonds == bars
    assert [round(a.x0, 2) for a in atoms] == [28.35, 73.99, 116.81]  # H3C whole, CH2 once


def test_a_fraction_bar_between_words_is_no_bond():
    # x = \frac{a}{b} = y ... = \frac{c}{d}: parts over and under each bar, words close at its ends
    words = spans([("x", "CMMI10", BODY, 40.0, 136.0, 46.0, 144.5), ("=", "CMR10", BODY, 49.0, 136.0, 57.0, 144.5),
                   ("a", "CMMI8", 7.97, 63.0, 128.0, 67.5, 135.0), ("b", "CMMI8", 7.97, 63.0, 142.5, 67.5, 149.5),
                   ("=", "CMR10", BODY, 72.0, 136.0, 80.0, 144.5), ("c", "CMMI8", 7.97, 86.0, 128.0, 90.5, 135.0),
                   ("d", "CMMI8", 7.97, 86.0, 142.5, 90.5, 149.5), ("y", "CMMI10", BODY, 95.0, 136.0, 101.0, 144.5)])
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
    assert all(atom_text(t) for t in ["C", "OH", "H3C", "CH2", "NH3+", "COOH", "Cl", "R"])
    assert not any(atom_text(t) for t in ["Berlin", "Paris", "Rome", "Madrid,", "2019", "Input", "Model", "plan", "Q", "Hx"])
