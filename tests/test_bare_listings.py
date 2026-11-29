"""Monospaced output on no panel (a bare verbatim, a fancyvrb Verbatim: how pandoc's default
style and R Markdown write code and output chunks), on the geometry of the pdflatex reproducers
of the generators hunt (generators-2/4/5):

- R's anova() and str() in aligned columns, cut into overlapping boxes at the columns' gaps;
- a blank line cutting a listing into two boxes;
- metropolis's \\linespread{1.15} setting a numbered listing's \\tiny numbers 2.61 em apart, one box each;

and what must hold still: two listings side by side stay two, three tabular columns of \\texttt
names too, and so do two listings one under the other, their \\topsep apart."""

from beamer2slides.classify import classify_page

from .test_column_gutters import Word, lines, together, words
from .test_columns import page

SIZE = 10.909  # CMTT10 at beamer's 11pt
ADVANCE = 0.525 * SIZE
LEFT = 28.35


def listing(rows: list[str], top: float, pitch: float, x0: float) -> list[Word]:
    """The words of `rows` as verbatim sets them: one span per run of letters, each a whole
    number of advances from `x0`, rows `pitch` apart from the baseline `top` (a blank row none)."""
    out: list[Word] = []
    for k, row in enumerate(rows):
        base = top + k * pitch
        col = 0
        for piece in row.split(" "):
            if piece:
                x = x0 + col * ADVANCE
                out.append((piece, round(x, 2), round(x + len(piece) * ADVANCE, 2), base - 8.0, base + 2.91, base,
                            SIZE, "CMTT10"))
            col += len(piece) + 1
    return out


def numbers(count: int, top: float, pitch: float) -> list[Word]:
    """fancyvrb's numbers=left: \\tiny CMR6 numbers right of the margin, one per row."""
    return [(str(k + 1), 12.74, 16.39, top + k * pitch - 4.67, top + k * pitch + 1.31, top + k * pitch, 5.978, "CMR6")
            for k in range(count)]


def boxes(rows: list[Word]) -> list[list[str]]:
    """Each text box's paragraphs, as the page's classification writes them."""
    slide = classify_page(page(words(rows)), SIZE)
    return [["".join(r["text"] for r in p["runs"]) for p in el["paragraphs"]]
            for el in slide["elements"] if el["kind"] == "text"]


ANOVA = ["     Df Deviance Resid. Df Resid. Dev  Pr(>Chi)",
         "NULL                    31     43.230",
         "wt    1   24.228        30     19.002 8.574e-07 ***",
         "hp    1    8.958        29     10.059  0.002763 **"]
STR = ["## 'data.frame':    228 obs. of  6 variables:",
       "##  $ inst   : num  3 3 3 5 1 12 7 11 1 7 ...",
       "##  $ time   : num  306 455 1010 210 883 ...",
       "##  $ status : num  2 2 1 2 2 1 2 2 2 2 ...",
       "##  $ age    : num  74 68 56 57 60 74 68 71 53 61 ..."]
CODE = ["import numpy as np", "rng = np.random.default_rng(42)", "",
        "a = rng.beta(1 + 120, 1 + 880, size=100_000)", "b = rng.beta(1 + 145, 1 + 855, size=100_000)",
        "print(a.mean(), b.mean())"]


def test_r_output_in_aligned_columns_is_one_line_per_row() -> None:
    """'NULL' stands 10.5 em before its '31', past the 6 em code's spaces join at, and gutter_of
    took the columns' gaps for gutters ('24.228' 4.20 em before '30'): the header's words run
    across them, leaving one advance clear (`listing_columns`)."""
    found = lines(listing(ANOVA, 113.62, 13.55, LEFT))
    assert together(found, "NULL", "31", "43.230"), found
    assert together(found, "wt", "24.228", "30", "8.574e-07", "***"), found
    assert together(found, "hp", "10.059", "0.002763"), found
    assert len(found) == 4, found


def test_r_output_in_aligned_columns_is_one_box() -> None:
    """...and the header, five columns in, is the listing's first line, not a box of its own."""
    found = boxes(listing(ANOVA, 113.62, 13.55, LEFT))
    assert len(found) == 1 and len(found[0]) == 4, found
    assert found[0][0].startswith("     Df Deviance"), found


def test_str_output_keeps_its_values_on_their_rows() -> None:
    """str()'s 'num' two spaces before each row's values: a 1.05 em gap every row has, and two
    advances clear through them."""
    found = boxes(listing(STR, 108.2, 13.55, LEFT))
    assert len(found) == 1 and len(found[0]) == 5, found
    assert found[0][1] == "##  $ inst   : num  3 3 3 5 1 12 7 11 1 7 ...", found


def test_two_listings_side_by_side_stay_apart() -> None:
    """On one grid by chance, but with five advances clear between them on every row."""
    left = ["total = sum(xs)", "mean = total / n", "print(mean)", "return mean"]
    right = ["for x in xs:", "    y = x * x", "    out.append(y)", "print(out)"]
    rows = listing(left, 113.62, 13.55, LEFT) + listing(right, 113.62, 13.55, LEFT + 21 * ADVANCE)
    found = lines(rows)
    assert not together(found, "total", "for"), found
    assert not together(found, "mean", "out.append(y)"), found
    assert not any(len(b) == 4 and "for x in xs:" in b[0] and "total" in b[0] for b in boxes(rows))


API_COLUMNS: list[Word] = [
    ('GetQuota(tenant', 30.68, 101.29, 120.46, 129.63, 126.91, 8.966, 'CMTT9'),
    ('id)', 104.68, 118.8, 120.46, 129.63, 126.91, 8.966, 'CMTT9'),
    ('ListUsage(page', 30.68, 96.58, 146.36, 155.53, 152.81, 8.966, 'CMTT9'),
    ('token)', 99.97, 128.22, 146.36, 155.53, 152.81, 8.966, 'CMTT9'),
    ('Reserve(bytes,', 148.67, 214.58, 109.5, 118.67, 115.95, 8.966, 'CMTT9'),
    ('ttl', 148.67, 162.79, 120.46, 129.63, 126.91, 8.966, 'CMTT9'),
    ('s)', 166.18, 175.6, 120.46, 129.63, 126.91, 8.966, 'CMTT9'),
    ('Release(reservation.id)', 148.67, 256.94, 146.36, 155.53, 152.81, 8.966, 'CMTT9'),
    ('SetLimit(tenant', 266.66, 337.27, 120.46, 129.63, 126.91, 8.966, 'CMTT9'),
    ('id,', 340.66, 354.78, 120.46, 129.63, 126.91, 8.966, 'CMTT9'),
    ('limit)', 266.66, 294.91, 131.42, 140.59, 137.87, 8.966, 'CMTT9'),
    ('Drain(shard/42)', 266.66, 337.27, 146.36, 155.53, 152.81, 8.966, 'CMTT9'),
]


def test_tabular_columns_of_texttt_names_stay_apart() -> None:
    """Three columns 25.07 advances apart (engtalk talk1): 'Release(reservation.id)' ends 2.06
    advances before 'Drain(shard/42)', but the columns are on no verbatim's grid."""
    found = lines(API_COLUMNS)
    assert not together(found, "Release(reservation.id)", "Drain(shard/42)"), found
    assert not together(found, "s)", "SetLimit(tenant"), found


def test_a_blank_line_does_not_cut_a_listing() -> None:
    """Two steps of the listing's 13.55 pt pitch, 27.10 pt, between 'rng = ...' and 'a = ...'."""
    found = boxes(listing(CODE, 101.59, 13.55, LEFT))
    assert [len(b) for b in found] == [5], found


def test_two_listings_a_topsep_apart_stay_two() -> None:
    """pandoc's two blocks one under the other: 20.33 pt, 1.5 steps."""
    rows = listing(CODE[:2], 101.59, 13.55, LEFT) + listing(CODE[3:], 101.59 + 13.55 + 20.33, 13.55, LEFT)
    found = boxes(rows)
    assert sorted(len(b) for b in found) == [2, 3], found


def test_a_listings_numbers_a_stretched_line_apart_are_one_box() -> None:
    """metropolis's \\linespread{1.15}: code 15.58 pt apart, 2.61 em of the \\tiny numbers."""
    rows = numbers(6, 105.96, 15.58) + listing(CODE, 105.96, 15.58, LEFT)
    found = boxes(rows)
    assert ["1", "2", "3", "4", "5", "6"] in found, found
    assert [len(b) for b in found if b[0] == "import numpy as np"] == [5], found
