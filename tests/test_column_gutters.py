"""Where a row of words splits into columns (`build_lines`, `gutter`), on the geometry of
pdflatex reproducers from the v0.15.1 review (hunt layout-2, engtalk-3/5b/6, code-6, themes-2):

- prose columns under [onlytextwidth] abut: the only gap between them is a line's ragged end and
  a word space (0.52 em), and 'runs' joined 'Prose' 1.87 em away over the gap's own 'on';
- \\texttt words of three columns joined over the next column's ▶ bullet, 4.45 em apart;
- a loose line of a justified minipage: the line's own words and the next row's word space were
  'evidence' of a gutter at each of its 0.89 em spaces;
- a \\small ball's number, and a two-column TOC's, behind another column's words on its baseline;
- an unframed verbatim's aligned '#' comments, split off as a column;

and what must hold still: a justified line's 1.86 em stretched space before the gutter, a prose
full stop between two minipages' \\texttt words, an align*'s 0.54 em relation space."""

from beamer2slides.classify import Line, PageClassifier, Rect, Span, classify_page, new_span
from beamer2slides.classify_lines import LinesMixin
from beamer2slides.fonts import font_info

from .test_columns import page

Word = tuple[str, float, float, float, float, float, float, str]
"""(text, x0, x1, top, bottom, baseline, size, font), as PDFium gave them."""


def words(rows: list[Word]) -> list[Span]:
    return [new_span(id=f"s{i}", text=t, font=font, size=size, color="#000000", rect=Rect(x0, y0, x1, y1),
                     baseline=base, horizontal=True, info=font_info(font), link=None, drawn=False, visual=None)
            for i, (t, x0, x1, y0, y1, base, size, font) in enumerate(rows)]


def lines(rows: list[Word]) -> list[list[str]]:
    spans = words(rows)
    found: list[Line] = PageClassifier(page(spans), 10.91).build_lines(spans)
    return [[s.text for s in sorted(l.spans, key=lambda s: s.rect.x0)] for l in found]


def together(found: list[list[str]], *texts: str) -> bool:
    return any(all(t in l for t in texts) for l in found)


HALF_COLUMNS: list[Word] = [
    ('Prose', 28.35, 53.50, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('in', 57.14, 65.36, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('the', 69.00, 83.42, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('left', 87.05, 101.75, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('column', 105.39, 138.20, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('runs', 141.84, 161.00, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('on', 164.63, 175.72, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('Prose', 181.42, 206.57, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('in', 210.21, 218.43, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('the', 222.08, 236.49, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('right', 240.12, 261.46, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('column', 265.09, 297.90, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('also', 301.55, 319.01, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('for', 28.35, 40.54, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('a', 44.19, 49.42, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('while', 53.06, 76.17, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('so', 79.80, 89.44, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('that', 93.08, 111.81, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('it', 115.46, 121.99, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('wraps', 125.62, 151.84, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('over', 155.47, 174.52, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('runs', 181.42, 200.57, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('on', 204.21, 215.29, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('for', 218.93, 231.13, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('a', 234.76, 240.00, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('while', 243.63, 266.75, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('so', 270.39, 280.02, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('that', 283.66, 302.40, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('it', 306.03, 312.57, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('several', 28.35, 58.79, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('lines', 62.43, 82.27, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('here.', 85.91, 107.97, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('wraps', 181.42, 207.63, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('over', 211.26, 230.31, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('lines.', 233.96, 256.82, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
]

API_COLUMNS: list[Word] = [
    ('Reads', 17.23, 41.62, 109.09, 118.06, 116.10, 8.97, 'CMSSBX10'),
    ('Writes', 132.43, 159.06, 109.09, 118.06, 116.10, 8.97, 'CMSSBX10'),
    ('Admin', 247.63, 274.32, 109.09, 118.06, 116.10, 8.97, 'CMSSBX10'),
    ('▶', 26.62, 33.59, 120.83, 129.80, 129.80, 8.97, 'MSAM10'),
    ('▶', 141.82, 148.79, 120.83, 129.80, 129.80, 8.97, 'MSAM10'),
    ('▶', 257.02, 263.99, 120.83, 129.80, 129.80, 8.97, 'MSAM10'),
    ('GetQuota(tenant)', 39.05, 114.37, 124.46, 133.43, 131.04, 8.97, 'CMTT9'),
    ('Reserve(bytes)', 154.25, 220.16, 124.46, 133.43, 131.04, 8.97, 'CMTT9'),
    ('SetLimit(limit)', 269.45, 340.06, 124.46, 133.43, 131.04, 8.97, 'CMTT9'),
    ('▶', 26.62, 33.59, 135.77, 144.74, 144.74, 8.97, 'MSAM10'),
    ('▶', 141.82, 148.79, 135.77, 144.74, 144.74, 8.97, 'MSAM10'),
    ('▶', 257.02, 263.99, 135.77, 144.74, 144.74, 8.97, 'MSAM10'),
    ('ListUsage(token)', 39.05, 114.37, 139.41, 148.37, 145.98, 8.97, 'CMTT9'),
    ('Release(id)', 154.25, 206.03, 139.41, 148.37, 145.98, 8.97, 'CMTT9'),
    ('Drain(shard)', 269.45, 325.94, 139.41, 148.37, 145.98, 8.97, 'CMTT9'),
]

MINIPAGES: list[Word] = [
    ('Data', 28.35, 52.87, 108.85, 119.75, 117.37, 10.91, 'CMSSBX10'),
    ('loss', 56.87, 74.84, 108.85, 119.75, 117.37, 10.91, 'CMSSBX10'),
    ('Latency', 187.54, 226.48, 108.85, 119.75, 117.37, 10.91, 'CMSSBX10'),
    ('Backfill', 28.35, 62.06, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('skips', 76.79, 98.70, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('rows', 113.44, 133.95, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('where', 148.68, 175.17, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('Spanner', 187.54, 224.28, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('commit', 233.97, 268.13, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('adds', 277.81, 298.49, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('about', 308.17, 334.37, 122.39, 133.30, 130.92, 10.91, 'CMSS10'),
    ('deleted', 28.35, 68.44, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('_', 69.12, 72.56, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('at', 72.56, 84.02, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('IS', 89.74, 101.20, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('NOT', 106.92, 124.11, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('NULL', 129.83, 152.74, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('.', 152.74, 155.76, 135.94, 146.85, 144.47, 10.91, 'CMSS10'),
    ('8 ms', 187.54, 207.66, 135.94, 146.85, 144.47, 10.91, 'CMSS10'),
    ('per', 211.29, 225.79, 135.94, 146.85, 144.47, 10.91, 'CMSS10'),
    ('Reserve', 229.60, 269.69, 136.47, 147.38, 144.47, 10.91, 'CMTT10'),
    ('.', 269.69, 272.71, 135.94, 146.85, 144.47, 10.91, 'CMSS10'),
]

BALL_COLUMNS: list[Word] = [
    ('1', 201.09, 204.26, 108.48, 114.46, 113.15, 5.98, 'CMSS8'),
    ('30%', 40.46, 58.72, 106.94, 116.91, 114.73, 9.96, 'CMSS10'),
    ('of', 62.04, 70.06, 106.94, 116.91, 114.73, 9.96, 'CMSS10'),
    ('writes', 73.39, 97.79, 106.94, 116.91, 114.73, 9.96, 'CMSS10'),
    ('go', 101.11, 111.07, 106.94, 116.91, 114.73, 9.96, 'CMSS10'),
    ('through', 114.39, 146.77, 106.94, 116.91, 114.73, 9.96, 'CMSS10'),
    ('the', 150.10, 163.26, 106.94, 116.91, 114.73, 9.96, 'CMSS10'),
    ('Shard', 212.56, 236.27, 106.78, 116.74, 114.56, 9.96, 'CMSS10'),
    ('the', 239.58, 252.75, 106.78, 116.74, 114.56, 9.96, 'CMSS10'),
    ('database', 256.07, 292.54, 106.78, 116.74, 114.56, 9.96, 'CMSS10'),
    ('by', 295.85, 305.31, 106.78, 116.74, 114.56, 9.96, 'CMSS10'),
    ('tenant', 308.64, 335.31, 106.78, 116.74, 114.56, 9.96, 'CMSS10'),
    ('reservation', 40.46, 85.38, 118.90, 128.86, 126.69, 9.96, 'CMSS10'),
    ('path', 88.70, 107.36, 118.90, 128.86, 126.69, 9.96, 'CMSS10'),
    ('id', 212.56, 220.07, 118.73, 128.70, 126.52, 9.96, 'CMSS10'),
    ('2', 201.09, 204.26, 138.37, 144.34, 143.04, 5.98, 'CMSS8'),
    ('Move', 212.56, 235.27, 136.67, 146.63, 144.45, 9.96, 'CMSS10'),
    ('the', 238.59, 251.75, 136.67, 146.63, 144.45, 9.96, 'CMSS10'),
    ('shards', 255.08, 280.89, 136.67, 146.63, 144.45, 9.96, 'CMSS10'),
    ('to', 284.21, 292.78, 136.67, 146.63, 144.45, 9.96, 'CMSS10'),
    ('Spanner', 296.11, 329.66, 136.67, 146.63, 144.45, 9.96, 'CMSS10'),
    ('p99', 40.46, 55.56, 136.83, 146.79, 144.62, 9.96, 'CMSS10'),
    ('latency', 58.88, 88.21, 136.83, 146.79, 144.62, 9.96, 'CMSS10'),
    ('is', 91.54, 97.72, 136.83, 146.79, 144.62, 9.96, 'CMSS10'),
    ('1.8 s', 101.04, 119.24, 136.83, 146.79, 144.62, 9.96, 'CMSS10'),
    ('3', 201.09, 204.26, 156.30, 162.28, 160.97, 5.98, 'CMSS8'),
    ('Dual-write', 212.56, 255.95, 154.60, 164.56, 162.38, 9.96, 'CMSS10'),
    ('behind', 259.27, 286.91, 154.60, 164.56, 162.38, 9.96, 'CMSS10'),
    ('a', 290.22, 295.01, 154.60, 164.56, 162.38, 9.96, 'CMSS10'),
    ('flag', 298.33, 313.44, 154.60, 164.56, 162.38, 9.96, 'CMSS10'),
]

COMMENTS: list[Word] = [
    ('x', 28.35, 34.07, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('=', 39.80, 45.53, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('load(path)', 51.26, 108.53, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('#', 137.16, 142.89, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('read', 148.62, 171.53, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('the', 177.26, 194.44, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('file', 200.16, 223.07, 111.04, 121.95, 119.04, 10.91, 'CMTT10'),
    ('y', 28.35, 34.07, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('=', 39.80, 45.53, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('clean(x)', 51.26, 97.07, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('#', 137.16, 142.89, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('drop', 148.62, 171.53, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('empty', 177.26, 205.89, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('rows', 211.62, 234.53, 124.59, 135.50, 132.59, 10.91, 'CMTT10'),
    ('z', 28.35, 34.07, 138.14, 149.05, 146.14, 10.91, 'CMTT10'),
    ('=', 39.80, 45.53, 138.14, 149.05, 146.14, 10.91, 'CMTT10'),
    ('model.fit(y)', 51.26, 119.98, 138.14, 149.05, 146.14, 10.91, 'CMTT10'),
    ('#', 137.16, 142.89, 138.14, 149.05, 146.14, 10.91, 'CMTT10'),
    ('train', 148.62, 177.26, 138.14, 149.05, 146.14, 10.91, 'CMTT10'),
]

TOC_WARSAW: list[Word] = [
    ('5', 186.71, 190.94, 135.79, 143.76, 142.02, 7.97, 'CMSS8'),
    ('Theoretical', 199.73, 250.55, 134.27, 145.18, 142.80, 10.91, 'CMSS10'),
    ('analysis', 254.19, 288.86, 134.27, 145.18, 142.80, 10.91, 'CMSS10'),
    ('1', 28.65, 32.89, 141.32, 149.29, 147.55, 7.97, 'CMSS8'),
    ('Introduction', 41.68, 97.47, 139.80, 150.71, 148.33, 10.91, 'CMSS10'),
    ('6', 186.71, 190.94, 149.39, 157.36, 155.62, 7.97, 'CMSS8'),
    ('Experiments', 199.73, 255.62, 147.87, 158.78, 156.40, 10.91, 'CMSS10'),
    ('2', 28.65, 32.89, 157.61, 165.58, 163.84, 7.97, 'CMSS8'),
    ('Background', 41.68, 95.87, 156.09, 167.00, 164.62, 10.91, 'CMSS10'),
    ('and', 99.50, 115.99, 156.09, 167.00, 164.62, 10.91, 'CMSS10'),
    ('related', 119.63, 150.43, 156.09, 167.00, 164.62, 10.91, 'CMSS10'),
    ('work', 154.08, 175.41, 156.09, 167.00, 164.62, 10.91, 'CMSS10'),
    ('7', 186.71, 190.94, 162.99, 170.96, 169.22, 7.97, 'CMSS8'),
    ('Ablations', 199.73, 242.26, 161.47, 172.38, 170.00, 10.91, 'CMSS10'),
    ('3', 28.65, 32.89, 173.90, 181.87, 180.13, 7.97, 'CMSS8'),
    ('Problem', 41.68, 79.55, 172.38, 183.29, 180.91, 10.91, 'CMSS10'),
    ('definition', 83.18, 125.34, 172.38, 183.29, 180.91, 10.91, 'CMSS10'),
    ('8', 186.71, 190.94, 176.59, 184.56, 182.82, 7.97, 'CMSS8'),
    ('Limitations', 199.73, 250.46, 175.07, 185.98, 183.60, 10.91, 'CMSS10'),
    ('4', 28.65, 32.89, 190.19, 198.16, 196.42, 7.97, 'CMSS8'),
    ('9', 186.71, 190.94, 190.19, 198.16, 196.42, 7.97, 'CMSS8'),
    ('Our', 41.68, 59.06, 188.67, 199.58, 197.19, 10.91, 'CMSS10'),
    ('method', 62.69, 97.15, 188.67, 199.58, 197.19, 10.91, 'CMSS10'),
    ('Conclusion', 199.73, 248.70, 188.67, 199.58, 197.19, 10.91, 'CMSS10'),
]

LOOSE_MINIPAGES: list[Word] = [
    ('Data', 10.91, 35.43, 110.74, 121.65, 119.27, 10.91, 'CMSSBX10'),
    ('loss', 39.44, 57.40, 110.74, 121.65, 119.27, 10.91, 'CMSSBX10'),
    ('Latency', 188.24, 227.17, 110.74, 121.65, 119.27, 10.91, 'CMSSBX10'),
    ('Backfill', 10.91, 44.62, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('skips', 64.94, 86.85, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('rows', 107.16, 127.66, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('where', 147.98, 174.47, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('Spanner', 188.24, 224.98, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('commit', 232.97, 267.12, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('adds', 275.10, 295.77, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('˜8 ms', 303.76, 329.33, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('per', 337.30, 351.80, 124.29, 135.20, 132.82, 10.91, 'CMSS10'),
    ('deleted', 10.91, 51.00, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('_', 51.69, 55.12, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('at', 55.12, 66.58, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('IS', 72.30, 83.76, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('NOT', 89.49, 106.67, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('NULL', 112.40, 135.30, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('.', 135.30, 138.33, 137.84, 148.75, 146.37, 10.91, 'CMSS10'),
    ('Reserve', 188.24, 228.33, 138.37, 149.28, 146.37, 10.91, 'CMTT10'),
    ('.', 228.33, 231.35, 137.84, 148.75, 146.37, 10.91, 'CMSS10'),
]

ALIGN_ROWS: list[Word] = [
    ('λ', 64.25, 69.19, 109.10, 117.07, 115.33, 7.97, 'LMMathItalic8-Regular'),
    ('X', 69.19, 74.84, 109.10, 117.07, 115.33, 7.97, 'LMSans8-Oblique'),
    ('log', 36.07, 49.57, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Regular'),
    (' E', 49.57, 58.81, 108.92, 119.83, 119.83, 10.91, 'MSBM10'),
    ('e', 58.81, 63.66, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Oblique'),
    ('=', 79.29, 87.76, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Regular'),
    ('sup', 93.63, 109.07, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Regular'),
    ('λ', 118.58, 124.94, 111.30, 122.21, 119.83, 10.91, 'LMMathItalic10-Regular'),
    (' E', 124.94, 134.03, 108.92, 119.83, 119.83, 10.91, 'MSBM10'),
    ('X', 141.19, 148.46, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Oblique'),
    ('−', 152.18, 160.66, 111.16, 122.07, 119.83, 10.91, 'LMMathSymbols10-Regular'),
    (' D', 160.66, 170.97, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Oblique'),
    ('(', 171.55, 175.78, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Regular'),
    ('Q', 175.79, 183.82, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Oblique'),
    (' ∥', 183.82, 191.68, 111.16, 122.07, 119.83, 10.91, 'LMMathSymbols10-Regular'),
    (' P', 191.68, 200.46, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Oblique'),
    (')', 201.34, 205.57, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Regular'),
    ('(Donsker–Varadhan)', 222.18, 315.80, 111.30, 122.21, 119.83, 10.91, 'LMSans10-Regular'),
    ('Q', 134.04, 140.28, 115.38, 123.35, 121.61, 7.97, 'LMSans8-Oblique'),
    ('Q', 90.80, 97.05, 122.92, 130.89, 129.15, 7.97, 'LMSans8-Oblique'),
    ('≪', 97.46, 105.93, 122.81, 130.78, 129.15, 7.97, 'LMMathSymbols8-Regular'),
    ('P', 105.93, 111.33, 122.92, 130.89, 129.15, 7.97, 'LMSans8-Oblique'),
    ('2', 98.36, 102.59, 134.15, 142.12, 140.38, 7.97, 'LMSans8-Regular'),
    ('2', 109.72, 113.95, 134.15, 142.12, 140.38, 7.97, 'LMSans8-Regular'),
    ('λ', 92.00, 98.36, 135.81, 146.72, 144.34, 10.91, 'LMMathItalic10-Regular'),
    ('σ', 103.09, 109.32, 135.81, 146.72, 144.34, 10.91, 'LMMathItalic10-Regular'),
    ('≤', 79.29, 87.76, 143.05, 153.96, 151.72, 10.91, 'LMMathSymbols10-Regular'),
    ('if', 222.18, 228.11, 143.19, 154.10, 151.72, 10.91, 'LMSans10-Regular'),
    ('X', 231.76, 239.02, 143.19, 154.10, 151.72, 10.91, 'LMSans10-Oblique'),
    ('is', 243.96, 250.73, 143.19, 154.10, 151.72, 10.91, 'LMSans10-Regular'),
    ('σ', 254.38, 260.61, 143.19, 154.10, 151.72, 10.91, 'LMMathItalic10-Regular'),
    ('-sub-Gaussian.', 261.01, 326.68, 143.19, 154.10, 151.72, 10.91, 'LMSans10-Regular'),
    ('2', 100.50, 105.95, 150.67, 161.58, 159.20, 10.91, 'LMSans10-Regular'),
]


INLINE_PICTURE: list[Word] = [
    ('The', 28.35, 46.24, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('toolbar', 49.87, 81.90, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('holds', 85.54, 109.02, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('every', 112.66, 136.13, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('action', 139.76, 167.46, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('you', 171.10, 186.91, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('need', 190.54, 211.49, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('for', 215.12, 227.33, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('a', 230.96, 236.20, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('first', 239.83, 257.51, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('report.', 261.16, 291.48, 110.33, 121.24, 118.86, 10.91, 'CMSS10'),
    ('Builds', 28.35, 56.24, 135.84, 146.74, 144.36, 10.91, 'CMSS10'),
    ('marked', 59.87, 92.69, 135.84, 146.74, 144.36, 10.91, 'CMSS10'),
    ('are', 113.13, 126.62, 135.84, 146.74, 144.36, 10.91, 'CMSS10'),
    ('official', 130.27, 159.86, 135.84, 146.74, 144.36, 10.91, 'CMSS10'),
    ('releases.', 163.50, 200.96, 135.84, 146.74, 144.36, 10.91, 'CMSS10'),
]

TT_COLUMNS: list[Word] = [
    ('Use', 28.35, 44.86, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('the', 48.50, 62.91, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('function', 66.55, 103.60, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('reserve', 107.30, 147.39, 105.59, 116.49, 113.59, 10.91, 'CMTT10'),
    ('bytes', 151.51, 180.15, 105.59, 116.49, 113.59, 10.91, 'CMTT10'),
    ('to', 28.35, 37.74, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('reserve', 41.37, 72.55, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('the', 76.19, 90.60, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('quota', 94.24, 120.12, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('and', 123.76, 140.25, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('release', 28.35, 68.44, 132.68, 143.59, 140.69, 10.91, 'CMTT10'),
    ('bytes', 72.56, 101.20, 132.68, 143.59, 140.69, 10.91, 'CMTT10'),
    ('when', 104.83, 128.39, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('the', 132.02, 146.43, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('work', 150.07, 171.41, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('has', 28.35, 43.39, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('been', 47.02, 68.27, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('finished', 71.91, 106.26, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('by', 109.90, 120.26, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('the', 123.89, 138.30, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('caller.', 141.94, 168.80, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('The', 181.42, 199.31, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('quota', 202.94, 228.83, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('service', 232.47, 262.53, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('tracks', 266.16, 293.40, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('the', 297.03, 311.44, 105.06, 115.97, 113.59, 10.91, 'CMSS10'),
    ('bytes', 181.42, 204.73, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('reserved', 208.39, 254.21, 119.14, 130.04, 127.14, 10.91, 'CMTT10'),
    ('per', 257.84, 272.34, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('tenant', 275.97, 305.19, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('and', 308.82, 325.31, 118.61, 129.52, 127.14, 10.91, 'CMSS10'),
    ('refuses', 181.42, 212.14, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('requests', 215.77, 252.73, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('above', 256.37, 282.87, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('the', 286.50, 300.92, 132.16, 143.07, 140.69, 10.91, 'CMSS10'),
    ('configured', 181.42, 228.47, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('limit', 232.10, 252.49, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('for', 256.13, 268.33, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('that', 271.96, 290.70, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
    ('tenant.', 294.34, 326.57, 145.71, 156.62, 154.24, 10.91, 'CMSS10'),
]

ICON_LINES: list[Word] = [
    ('Click', 28.35, 50.67, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('the', 54.30, 68.71, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('button', 86.95, 117.17, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('to', 120.80, 130.19, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('open', 133.84, 155.69, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('the', 159.33, 173.74, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('menu.', 177.38, 205.16, 98.19, 109.10, 106.72, 10.91, 'CMSS10'),
    ('Click', 28.35, 50.67, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
    ('the', 54.30, 68.71, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
    ('button', 91.31, 121.53, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
    ('to', 125.16, 134.56, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
    ('open', 138.20, 160.05, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
    ('the', 163.70, 178.11, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
    ('menu.', 181.74, 209.53, 128.54, 139.45, 137.06, 10.91, 'CMSS10'),
]

def test_abutting_prose_columns_are_two_paragraphs() -> None:
    spans = words(HALF_COLUMNS)
    slide = classify_page(page(spans), 10.91)
    texts = ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
             for p in e["paragraphs"]]
    assert sorted(texts) == ["Prose in the left column runs on for a while so that it wraps over several lines here.",
                             "Prose in the right column also runs on for a while so that it wraps over lines."], texts


def test_code_words_do_not_join_over_the_next_columns_bullet() -> None:
    found = lines(API_COLUMNS)
    assert not together(found, "GetQuota(tenant)", "Reserve(bytes)"), found
    assert not together(found, "ListUsage(token)", "Release(id)"), found
    assert ["▶", "Reserve(bytes)"] in found or together(found, "▶", "Reserve(bytes)"), found


def test_a_loose_justified_line_is_one_line() -> None:
    found = lines(MINIPAGES)
    assert ["Spanner", "commit", "adds", "about"] in found, found


def test_a_small_ball_number_beside_another_column_keeps_its_item() -> None:
    found = lines(BALL_COLUMNS)
    assert together(found, "1", "Shard") and together(found, "2", "Move"), found
    assert not together(found, "through", "Shard"), found


def test_toc_numbers_behind_the_other_column_keep_their_entries() -> None:
    """Warsaw's two-column TOC: 'work' 1.04 em before '7', on a row of the other column's pitch."""
    found = lines(TOC_WARSAW)
    for number, entry in (("7", "Ablations"), ("8", "Limitations")):
        assert [number, entry] in found, found
    assert not together(found, "work", "7"), found


def test_aligned_comments_stay_on_their_code_lines() -> None:
    found = lines(COMMENTS)
    for code, comment in (("load(path)", "read"), ("clean(x)", "drop"), ("model.fit(y)", "train")):
        assert together(found, code, "#", comment), found


def test_minipages_stay_apart_over_stretched_spaces_and_a_full_stop() -> None:
    """'rows' 1.86 em before 'where', which ends its line 1.26 em before the other minipage: no
    label starting its line; 'NULL' and its full stop 4.85 em before the other's \\texttt."""
    found = lines(LOOSE_MINIPAGES)
    assert not together(found, "where", "Spanner"), found
    assert not together(found, "NULL", "Reserve"), found
    assert together(found, "Backfill", "where") and together(found, "deleted", "NULL", "."), found


def test_a_relation_space_in_a_formula_joins_its_row() -> None:
    """An align*'s '=' 0.54 em before '\\sup': no word of prose, no gutter asked."""
    found = lines(ALIGN_ROWS)
    assert together(found, "log", "=", "sup", ")"), found


def test_an_inline_picture_under_a_word_of_the_line_above_is_no_gutter() -> None:
    """'Builds marked \\includegraphics[height=0.9em]{..} are official releases.' a \\bigskip
    under a prose line: the picture leaves 1.87 em between 'marked' and 'are', and 'holds' above
    runs across its middle - that row has no gap there, whatever 'toolbar' and 'every' leave
    either side of it (hunt figures-3)."""
    found = lines(INLINE_PICTURE)
    assert ["Builds", "marked", "are", "official", "releases."] in found, found


def test_abutting_columns_split_after_a_texttt_word_at_the_gutter() -> None:
    """[onlytextwidth] columns whose first line ends on \\texttt{reserve\\_bytes} 0.12 em before
    the next column: narrower than any word space, so asked about, and it lies across the middle
    of every other row's gap (0.92 em after 'work', 1.16 em after 'caller.'), which is asked
    about through the block's channel there (codereview t6)."""
    found = lines(TT_COLUMNS)
    for row in (["Use", "the", "function", "reserve", "bytes"], ["The", "quota", "service", "tracks", "the"],
                ["release", "bytes", "when", "the", "work"], ["refuses", "requests", "above", "the"],
                ["has", "been", "finished", "by", "the", "caller."], ["configured", "limit", "for", "that", "tenant."]):
        assert row in found, found


def test_a_gap_the_block_covers_has_no_channel() -> None:
    """The gutter's veto still holds where the other rows' words cover the whole gap, or leave
    it free only between their own words, away from both ends (other rows' word spaces lining
    up by chance under a \\quad, 27_text_fit)."""
    spans = words([('above', 60.0, 95.0, 100.0, 110.0, 108.0, 10.0, 'CMSS10'),
                   ('below', 94.0, 130.0, 120.0, 130.0, 128.0, 10.0, 'CMSS10'),
                   ('right', 132.0, 150.0, 120.0, 130.0, 128.0, 10.0, 'CMSS10')])
    assert LinesMixin.channel(spans[:2], 90.0, 110.0) is None
    assert LinesMixin.channel(spans, 90.0, 140.0) is None
    assert LinesMixin.channel(spans, 90.0, 160.0) == 155.0
    assert LinesMixin.channel(spans[:1], 90.0, 110.0) == 102.5


def test_a_gap_a_bigskip_away_is_no_evidence_of_a_gutter() -> None:
    """'Click the \\includegraphics[height=1em]{..} button to open the menu.' and, a \\bigskip
    under it, the same with a 1.4 em icon: the lower line's 2.07 em gap at the same place is
    another paragraph's, no column beside the upper one's 1.67 em (hunt figures-3)."""
    found = lines(ICON_LINES)
    assert ["Click", "the", "button", "to", "open", "the", "menu."] in found, found


SPACED_ITEMS: list[Word] = [
    ('▶', 36.22, 44.70, 107.52, 118.43, 118.43, 10.91, 'MSAM10'),
    ('Throughput', 50.16, 104.30, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('grew', 107.93, 129.40, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('by', 133.03, 143.39, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('a', 147.03, 152.26, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('third', 155.90, 177.41, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('▶', 36.22, 44.70, 137.43, 148.34, 148.34, 10.91, 'MSAM10'),
    ('Latency', 50.16, 85.59, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('fell', 89.22, 102.58, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('in', 106.23, 114.45, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('all', 118.08, 128.51, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('regions', 132.15, 164.02, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('▶', 189.30, 197.77, 107.52, 118.43, 118.43, 10.91, 'MSAM10'),
    ('Costs', 203.24, 227.94, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('stayed', 231.58, 259.83, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('completely', 263.46, 311.90, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('flat', 315.55, 330.57, 111.15, 122.06, 119.68, 10.91, 'CMSS10'),
    ('▶', 189.30, 197.77, 137.43, 148.34, 148.34, 10.91, 'MSAM10'),
    ('Errors', 203.24, 230.24, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('were', 233.87, 254.43, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('rare', 258.07, 275.28, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('and', 278.92, 295.42, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
    ('short', 299.05, 321.67, 141.06, 151.97, 149.59, 10.91, 'CMSS10'),
]


def test_columns_of_items_an_itemsep_apart_stay_apart() -> None:
    """[T,onlytextwidth] columns of items \\setlength\\itemsep{1.5em} apart: 'third' ends 1.09 em
    before the next column's ▶, and the rows, 19 pt of empty height apart, are blocks of their
    own - but the row under it starts its column at the same ▶ (189.30), the next column's edge
    (codereview2 t4/cols.tex slide 2, where 'Throughput grew by a third ▶ Costs stayed
    completely flat' was one line)."""
    found = lines(SPACED_ITEMS)
    assert not together(found, "third", "Costs"), found
    assert not together(found, "regions", "Errors"), found


SPACED_LINES: list[Word] = [
    ('Throughput', 28.35, 82.48, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('grew', 86.11, 107.58, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('by', 111.22, 121.58, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('a', 125.21, 130.44, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('third', 134.08, 155.59, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('here', 159.23, 178.27, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('Latency', 28.35, 63.77, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('fell', 67.40, 80.76, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('in', 84.41, 92.63, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('all', 96.27, 106.70, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('the', 110.33, 124.74, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('regions', 128.38, 160.26, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('Costs', 181.42, 206.13, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('stayed', 209.76, 238.01, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('completely', 241.65, 290.08, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('flat', 293.73, 308.75, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('now', 312.38, 330.61, 109.36, 120.26, 117.88, 10.91, 'CMSS10'),
    ('Errors', 181.42, 208.42, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('were', 212.06, 232.61, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('rare', 236.25, 253.46, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('and', 257.10, 273.60, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
    ('transient', 277.23, 316.94, 139.27, 150.18, 147.79, 10.91, 'CMSS10'),
]


def test_a_ragged_line_a_vspace_away_shows_the_next_columns_edge() -> None:
    """Two [onlytextwidth] columns of lines \\vspace{1.5em} apart: 'regions' ends 1.94 em before
    'Errors', and the row above, another block, has its 'here' across that gap's middle, ending
    only 0.29 em before 'Costs' - which starts where 'Errors' does, the next column's edge
    (codereview2 t4/cols.tex slide 3). The upper row cannot be told from prose; the lower one is
    two lines."""
    found = lines(SPACED_LINES)
    assert not together(found, "regions", "Errors"), found
    assert ["Latency", "fell", "in", "all", "the", "regions"] in found, found


THIRD_COLUMNS: list[Word] = [
    ('Three', 8.50, 42.52, 9.84, 24.19, 21.06, 14.35, 'CMSS12'),
    ('abutting', 47.20, 95.96, 9.84, 24.19, 21.06, 14.35, 'CMSS12'),
    ('columns', 100.65, 148.09, 9.84, 24.19, 21.06, 14.35, 'CMSS12'),
    ('Our', 28.35, 45.72, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('first', 49.36, 67.04, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('finding', 70.68, 101.47, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('is', 105.10, 111.88, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('that', 28.35, 47.09, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('the', 50.72, 65.13, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('cache', 68.78, 94.17, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('helps', 97.80, 120.68, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('only', 28.35, 47.06, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('small', 50.69, 73.96, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('inputs.', 77.60, 108.22, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('The', 130.45, 148.34, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('second', 151.97, 182.55, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('is', 186.19, 192.97, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('that', 196.60, 215.34, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('larger', 130.45, 155.71, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('pages', 159.34, 184.69, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('make', 188.33, 212.09, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('the', 215.72, 230.13, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('misses', 130.45, 159.08, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('rarer', 162.73, 183.66, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('still.', 187.29, 206.22, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('Third,', 232.55, 260.56, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('prefetching', 264.19, 314.34, 110.48, 121.39, 119.01, 10.91, 'CMSS10'),
    ('hides', 232.55, 255.42, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('most', 259.05, 281.29, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('of', 284.93, 293.71, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('the', 297.35, 311.76, 124.03, 134.94, 132.56, 10.91, 'CMSS10'),
    ('remaining', 232.55, 276.91, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
    ('latency.', 280.55, 314.78, 137.58, 148.49, 146.11, 10.91, 'CMSS10'),
]


def test_three_abutting_columns_are_three_paragraphs() -> None:
    """Three [onlytextwidth] columns of 0.333\\textwidth (variations-4): each line runs 7-7.8 em,
    under GUTTER_PROSE_EM, and the middle column's 'larger pages make the' ends 0.22 em before
    the right one's 'hides', as narrow as a shrunk word space - where 'Third,' and 'remaining'
    start on the rows above and below. The middle and right columns' words interleaved into one
    paragraph."""
    slide = classify_page(page(words(THIRD_COLUMNS)), 10.91)
    texts = ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
             for p in e["paragraphs"]]
    assert sorted(texts) == ["Our first finding is that the cache helps only small inputs.",
                             "The second is that larger pages make the misses rarer still.",
                             "Third, prefetching hides most of the remaining latency.", "Three abutting columns"], texts


def test_a_loose_justified_line_over_words_at_one_x_is_one_line() -> None:
    """A word starting where two other rows' words start after word spaces is no column edge
    unless two rows start a column there: a justified paragraph's loose line (0.9 em spaces)
    over two whose 'beta' starts at its 'beta' stays one line each."""
    rows: list[Word] = [("Alpha", 28.35, 55.0, 110.48, 121.39, 119.01, 10.91, "CMSS10"),
                        ("beta", 64.8, 85.0, 110.48, 121.39, 119.01, 10.91, "CMSS10"),
                        ("gamma", 94.8, 125.0, 110.48, 121.39, 119.01, 10.91, "CMSS10")]
    for base in (132.56, 146.11):
        top = base - 8.53
        rows += [("Alphabet", 28.35, 61.17, top, top + 10.91, base, 10.91, "CMSS10"),
                 ("beta", 64.8, 85.0, top, top + 10.91, base, 10.91, "CMSS10"),
                 ("gamma", 88.63, 118.8, top, top + 10.91, base, 10.91, "CMSS10")]
    found = lines(rows)
    assert found == [["Alpha", "beta", "gamma"], ["Alphabet", "beta", "gamma"], ["Alphabet", "beta", "gamma"]], found


WARSAW_TITLE: list[Word] = [
    ('Results', 154.02, 172.90, 2.24, 8.21, 6.91, 5.98, 'CMSS8'),
    ('Main', 189.92, 203.30, 2.24, 8.21, 6.91, 5.98, 'CMSS8'),
    ('A', 13.19, 22.47, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('rather', 27.14, 61.89, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('long', 66.58, 91.11, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('frame', 95.79, 128.90, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('title', 133.58, 156.55, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('that', 161.24, 185.28, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('will', 189.96, 209.40, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('certainly', 214.09, 263.33, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('wrap', 268.00, 296.22, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('onto', 300.90, 327.20, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('a', 331.89, 338.60, 15.26, 29.60, 26.47, 14.35, 'CMSS12'),
    ('second', 13.19, 52.47, 33.19, 47.53, 44.40, 14.35, 'CMSS12'),
    ('line', 57.14, 77.18, 33.19, 47.53, 44.40, 14.35, 'CMSS12'),
    ('in', 81.88, 92.38, 33.19, 47.53, 44.40, 14.35, 'CMSS12'),
    ('this', 97.05, 118.00, 33.19, 47.53, 44.40, 14.35, 'CMSS12'),
    ('theme', 122.69, 158.54, 33.19, 47.53, 44.40, 14.35, 'CMSS12'),
    ('With', 13.19, 32.18, 51.44, 60.41, 58.45, 8.97, 'CMSS9'),
    ('a', 35.25, 39.67, 51.44, 60.41, 58.45, 8.97, 'CMSS9'),
    ('subtitle', 42.74, 70.91, 51.44, 60.41, 58.45, 8.97, 'CMSS9'),
    ('under', 73.99, 95.48, 51.44, 60.41, 58.45, 8.97, 'CMSS9'),
    ('it', 98.55, 104.07, 51.44, 60.41, 58.45, 8.97, 'CMSS9'),
    ('C.', 148.18, 154.00, 264.47, 270.44, 269.14, 5.98, 'CMSS8'),
    ('Writer', 156.12, 172.89, 264.47, 270.44, 269.14, 5.98, 'CMSS8'),
    ('Long', 189.92, 203.00, 264.47, 270.44, 269.14, 5.98, 'CMSS8'),
    ('Titles', 205.12, 220.02, 264.47, 270.44, 269.14, 5.98, 'CMSS8'),
]


def test_a_title_word_where_the_headline_starts_a_column_is_no_gutter() -> None:
    """The guard: a word space is a column's end only between two rows starting the column there.
    Warsaw's headline 'Main' (after 'Results' 17 pt off) and its footline's 'Long' start at
    189.92, where a two-line frame title's 'will' follows 'that' 0.33 em on: the title split there
    (themes y05)."""
    found = lines(WARSAW_TITLE)
    assert together(found, "that", "will"), found


# Two [onlytextwidth] columns of 0.30 and 0.65\textwidth, both \justifying (codereview t1, just
# s4): the narrow left column stretches a short line's one space past 2 em, and its last word
# ends at 120.1 pt on every row, 15.4 pt (1.41 em) before the right column's 135.5.
JUSTIFIED_NARROW: list[Word] = [
    ('network', 28.35, 63.80, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('replication', 73.01, 120.09, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('tion', 135.50, 153.12, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('model', 158.78, 186.27, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('we', 191.93, 203.93, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('method', 209.59, 244.05, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('benchmark', 249.72, 299.23, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('frame-', 304.89, 334.32, 138.93, 149.84, 147.46, 10.91, 'CMSS10'),
    ('consistent', 28.35, 73.58, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('con-', 100.58, 120.14, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('work', 135.50, 156.84, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('latency', 167.01, 199.13, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('consistent', 209.30, 254.53, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('reliable', 264.71, 296.77, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('analy-', 306.93, 334.29, 152.48, 163.39, 161.01, 10.91, 'CMSS10'),
    ('sensus', 28.35, 56.98, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('consistent', 74.88, 120.11, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('sis', 135.50, 146.45, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('analysis', 155.45, 190.13, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('improvement', 199.13, 257.83, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('approach', 266.83, 307.91, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('reli-', 316.89, 334.28, 166.03, 176.94, 174.56, 10.91, 'CMSS10'),
    ('scalability', 28.35, 72.52, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('scalability', 75.88, 120.05, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('able', 135.50, 153.80, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('benchmark', 158.57, 208.09, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('improvement', 212.85, 271.57, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('that', 276.33, 295.08, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('method', 299.84, 334.31, 179.58, 190.49, 188.11, 10.91, 'CMSS10'),
    ('scalability', 28.35, 72.52, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
    ('that', 101.36, 120.10, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
    ('method', 135.50, 169.96, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
    ('system', 173.43, 204.26, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
    ('network', 207.74, 243.19, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
    ('protocol', 246.66, 283.75, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
    ('replication', 287.23, 334.32, 193.13, 204.04, 201.66, 10.91, 'CMSS10'),
]


def test_a_justified_columns_stretched_line_end_is_no_label() -> None:
    """A word ending its justified column's line 2.5 em after the line's first word ends that
    line: 'con-' and 'that' are no labels starting a line of the right column ('frame- con-
    work', 'that method' read into it), however far the stretched space before them. (Words
    over 2 em apart join no line, so 'consistent' and 'con-' are two pieces of the left
    column's, as in v0.15.1.)"""
    found = lines(JUSTIFIED_NARROW)
    assert ["work", "latency", "consistent", "reliable", "analy-"] in found, found
    assert ["method", "system", "network", "protocol", "replication"] in found, found


def test_numbers_ending_where_the_next_ones_do_are_no_justified_line_ends() -> None:
    """The guard: a TOC's '7' ends where the column's other numbers end (190.94 on four rows),
    as a justified line's last word ends at its measure, and 'work' stands 1.04 em before it; a
    number is a label all the same."""
    spans = words(TOC_WARSAW)
    seven = next(s for s in spans if s.text == "7")
    assert not LinesMixin.ends_justified_line(seven, [s for s in spans if abs(s.baseline - seven.baseline) > 5], 195.0)
    narrow = words(JUSTIFIED_NARROW)
    con = next(s for s in narrow if s.text == "con-")
    assert LinesMixin.ends_justified_line(con, [s for s in narrow if abs(s.baseline - con.baseline) > 5], 127.8)
