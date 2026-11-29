"""Chinese and Japanese text laid out as its PDF sets it, on pages taken from xelatex (xeCJK)
and lualatex (luatexja) PDFs, the geometry of the reproducers trimmed to what matters:

- a sentence of twelve ideographs or fewer beside a drawing was a figure label (counted as
  characters, twelve are a whole sentence of 12 em), baked into the plot's picture, and the
  legend lines above it with it (`assign_reasons`, `short_label`);
- a paragraph's line opening on a character and a comma that may not start a line ('下，'):
  the character alone seemed to fit where the line above ended, and the paragraph was cut in
  two there (`continues`, `kinsoku_unit`);
- luatexja's 11pt Japanese, which its JFM sets at 0.962 of the size (10.497 bp), at metropolis'
  15.58 pt pitch: 1.484 of the span's size, past a wrapped line's 1.45 em, and each line was a
  paragraph of its own (`continues`, `tex_size`)."""

from beamer2slides import ir
from beamer2slides.classify import classify_page
from beamer2slides.classify_text import kinsoku_unit, tex_size
from beamer2slides.raw_types import DrawingType, PathItem, RawDrawing, RawPage, RawSpan

BODY = 10.909
Word = tuple[str, str, float, float, float, float]
"""(text, font, x0, x1, top, baseline) at size BODY."""


def spans(words: list[Word], size: float) -> list[RawSpan]:
    return [{"id": f"p0s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
             "origin": [x0, base], "bbox": [x0, top, x1, top + size], "dir": [1.0, 0.0], "smallcaps": False}
            for i, (text, font, x0, x1, top, base) in enumerate(words)]


def stroke(k: int, kind: DrawingType, path: list[PathItem], width: float) -> RawDrawing:
    xs = [p[0] for _, pts in path for p in pts]
    ys = [p[1] for _, pts in path for p in pts]
    return {"id": f"p0d{k}", "type": kind, "items": "".join(op for op, _ in path),
            "bbox": [min(xs), min(ys), max(xs), max(ys)], "fill": None, "stroke": "#000000", "width": width,
            "fill_opacity": 1.0, "stroke_opacity": 1.0, "soft_mask": False, "corners": {}, "path": path}


def page(size: tuple[float, float], words: list[RawSpan], drawings: list[RawDrawing]) -> RawPage:
    return {"index": 0, "label": "1", "size": [size[0], size[1]], "spans": words, "images": [],
            "drawings": drawings, "links": [], "frame_label": None}


def texts(slide: ir.Slide) -> list[str]:
    return ["".join(r["text"] for r in p["runs"]) for e in slide["elements"] if e["kind"] == "text"
            for p in e["paragraphs"]]


def training_curves() -> list[RawDrawing]:
    """A TikZ plot's axes, arrow tips and two curves (m_cjk_label2 frame 1, xeCJK, FandolHei)."""
    return [stroke(0, "s", [("l", [[28.74, 143.5], [141.67, 143.5]])], 0.4),
            stroke(1, "s", [("c", [[140.48, 141.9], [140.58, 142.5], [141.67, 143.4], [141.97, 143.5]]),
                            ("c", [[141.97, 143.5], [141.67, 143.6], [140.58, 144.49], [140.48, 145.09]])], 0.32),
            stroke(2, "s", [("l", [[28.74, 143.5], [28.74, 73.09]])], 0.4),
            stroke(3, "s", [("c", [[27.15, 74.28], [27.75, 74.19], [28.65, 73.09], [28.74, 72.79]]),
                            ("c", [[28.74, 72.79], [28.84, 73.09], [29.74, 74.19], [30.34, 74.28]])], 0.32),
            stroke(4, "s", [("c", [[28.74, 86.8], [57.09, 129.32], [57.09, 129.32], [142.13, 134.99]])], 0.8),
            stroke(5, "s", [("c", [[28.74, 81.14], [57.09, 115.15], [57.09, 115.15], [142.13, 120.82]])], 0.8)]


def test_a_short_chinese_sentence_beside_a_plot_stays_text():
    # \item[] \tikz\draw (0,0)--(0.6,0); 训练集上的损失函数 (twice), then 可以看出模型没有过拟合。
    words = spans([("训练集上的损失函数", "FandolHei-Regular", 71.6, 169.78, 150.63, 160.24),
                   ("验证集上的损失函数", "FandolHei-Regular", 71.6, 169.78, 167.17, 176.77),
                   ("可以看出模型没有过拟合。", "FandolHei-Regular", 28.35, 159.26, 183.71, 193.31)], BODY)
    legend = [stroke(6, "s", [("l", [[50.56, 159.84], [67.57, 159.84]])], 0.8),
              stroke(7, "s", [("l", [[50.56, 176.37], [67.57, 176.37]])], 0.8)]
    slide = classify_page(page((362.83, 272.13), words, training_curves() + legend), BODY)
    said = texts(slide)
    assert "可以看出模型没有过拟合。" in said  # 11 ideographs and a stop: a figure label, in the picture
    assert any("训练集上的损失函数" in t for t in said) and any("验证集上的损失函数" in t for t in said)


def test_a_short_chinese_axis_label_still_joins_its_plot():
    # the guard: 月份 (two ideographs, four columns) 0.4 em under the x axis labels it
    words = spans([("月份", "FandolHei-Regular", 74.0, 95.82, 147.8, 157.4)], BODY)
    slide = classify_page(page((362.83, 272.13), words, training_curves()), BODY)
    assert "月份" not in " ".join(texts(slide))
    assert any(e["kind"] == "image" for e in slide["elements"])


def test_a_line_opening_on_a_character_and_its_comma_continues_the_paragraph():
    # xeCJK, AR PL UMing, Madrid: the third line ends 13.7 pt short of the measure, 2.3 pt more
    # than its next line's 下 needs; 下， 21.8 pt does not fit there
    lines = [("近年来，大规模语言模型（", "UMingCN", 10.91, 141.82, 103.81, 113.4),
             ("LLM", "LMSans10-Regular", 141.82, 163.19, 104.61, 113.4),
             ("）在自然语言处理任务中取得了显著的", "UMingCN", 163.19, 348.64, 103.81, 113.4),
             ("进展。以", "UMingCN", 10.91, 54.55, 117.36, 126.95),
             ("GPT-4", "LMSans10-Regular", 58.18, 88.94, 118.16, 126.95),
             ("和", "UMingCN", 92.57, 103.48, 117.36, 126.95),
             ("LLaMA", "LMSans10-Regular", 107.12, 141.01, 118.16, 126.95),
             ("为代表的模型参数量已经超过", "UMingCN", 144.64, 286.46, 117.36, 126.95),
             ("1000", "LMSans10-Regular", 290.09, 311.91, 118.16, 126.95),
             ("亿，推", "UMingCN", 315.54, 348.27, 117.36, 126.95),
             ("理成本成为部署中的主要瓶颈。本报告讨论如何在不损失精度的前提", "UMingCN", 10.91, 338.18, 130.91, 140.5),
             ("下，将推理延迟降低", "UMingCN", 10.91, 109.09, 144.46, 154.05),
             ("3", "LMSans10-Regular", 112.72, 118.18, 145.26, 154.05),
             ("到", "UMingCN", 121.81, 132.72, 144.46, 154.05),
             ("5", "LMSans10-Regular", 136.35, 141.81, 145.26, 154.05),
             ("倍。", "UMingCN", 145.44, 167.26, 144.46, 154.05)]
    slide = classify_page(page((362.83, 272.13), spans(lines, BODY), []), BODY)
    said = texts(slide)
    assert len(said) == 1 and said[0].endswith("前提下，将推理延迟降低 3 到 5 倍。")


def test_what_a_cjk_line_cannot_break_inside():
    assert kinsoku_unit("下，将推理") == 2  # a comma may not start a line
    assert kinsoku_unit("前提") == 1  # between two ideographs it breaks
    assert kinsoku_unit("「大規模」") == 2  # an opening bracket may not end one
    assert kinsoku_unit("しょう") == 2  # nor a small kana start one
    assert kinsoku_unit("言。」と") == 3


def test_a_luatexja_paragraph_at_metropolis_pitch_is_one_paragraph():
    # luatexja-fontspec, IPAexMincho, metropolis: four lines 15.58 pt apart
    lines = [("本発表では、最新の画像認識モデルについて紹介します。特に、", 112.12, 120.41),
             ("精度とパラメータ数のトレードオフに注目し、実用的なモデル選", 127.7, 135.99),
             ("択の指針を示します。また、今後の研究の方向性についても議論", 143.28, 151.57)]
    words = [(t, "IPAexMincho", 28.35, 332.76, top, base) for t, top, base in lines] + \
        [("します。", "IPAexMincho", 28.35, 70.33, 158.87, 167.15)]
    slide = classify_page(page((362.83, 272.13), spans(words, 10.497), []), 10.497)
    said = texts(slide)
    assert len(said) == 1 and said[0].endswith("議論します。")


def test_the_size_tex_set_a_span_at():
    assert abs(tex_size(10.497, "本発表") - 10.909) < 0.01  # luatexja's JFM: 0.962 of 11pt
    assert abs(tex_size(7.669, "注") - 7.97) < 0.01  # \scriptsize
    assert tex_size(10.909, "本発表") == 10.909  # xeCJK: the size asked for
    assert tex_size(10.497, "Model") == 10.497  # no CJK, no JFM
