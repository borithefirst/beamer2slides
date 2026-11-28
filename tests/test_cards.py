"""Unit tests for card text and column gutters (synthetic spans), plus the gdg talk deck when built
(`themes/google/make.ps1 themes/google/examples/gdg-talk.tex out/themes/gdg`)."""

from pathlib import Path

import pytest

from beamer2slides.classify import PageClassifier, Rect, Span, card_text, classify, new_span
from beamer2slides.classify_text import cell_runs
from beamer2slides.extract import extract, select_overlays
from beamer2slides.fonts import font_info
from beamer2slides import ir

GDG = Path(__file__).resolve().parents[1] / "out" / "themes" / "gdg"
FONT = "GoogleSansFlex-Regular"


def span(text: str, x0: float, baseline: float, size: float, w: float | None = None) -> Span:
    w = len(text) * 0.5 * size if w is None else w
    return new_span(id=f"s{x0:.0f}-{baseline:.0f}", text=text, font=FONT, size=size, color="#000000",
                rect=Rect(x0, baseline - 0.75 * size, x0 + w, baseline + 0.25 * size),
                baseline=baseline, horizontal=True, info=font_info(FONT), link=None, drawn=False, visual=None)


def centred(text: str, cx: float, baseline: float, size: float) -> Span:
    return span(text, cx - len(text) * 0.25 * size, baseline, size)


def test_centred_label_is_not_card_text() -> None:
    node = Rect(400, 100, 700, 200)
    assert card_text(node, [[centred("Label", node.cx, 155, 14)]]) is None


def test_caption_tucked_under_a_big_number_gets_its_own_box() -> None:
    node = Rect(300, 100, 700, 380)
    number, cx = centred("92%", 500, 250, 96), 500
    tight = card_text(node, [[number], [centred("of summaries", cx, 280, 14)]])
    assert tight is not None
    assert [len(b["paragraphs"]) for b in tight] == [1, 1]
    loose = card_text(node, [[number], [centred("of summaries", cx, 300, 14)]])
    assert loose is not None
    assert [len(b["paragraphs"]) for b in loose] == [2]
    assert all(p["align"] == "center" for p in loose[0]["paragraphs"])


def test_left_card_joins_wrapped_body_lines() -> None:
    node = Rect(400, 140, 735, 472)
    rows = [[span("Next steps", 420, 180, 24)],
            [span("Personalised summaries, more", 420, 215, 14)],
            [span("languages, and a smaller model", 420, 231.1, 14)]]
    boxes = card_text(node, rows)
    assert boxes is not None
    (box,) = boxes
    heading, body = box["paragraphs"]
    assert heading["align"] == body["align"] == "left"
    assert "".join(r["text"] for r in body["runs"]) == "Personalised summaries, more languages, and a smaller model"
    assert body.get("wrap_limit") is not None and len(body["lines"]) == 2


def cmss(text: str, x0: float, x1: float, baseline: float) -> Span:
    """A row of a TikZ node's text in beamer's CMSS10 at 10.91 pt, `x0` to `x1`."""
    return new_span(id=f"s{x0:.0f}-{baseline:.0f}", text=text, font="CMSS10", size=10.91, color="#000000",
                    rect=Rect(x0, baseline - 8.2, x1, baseline + 2.7), baseline=baseline, horizontal=True,
                    info=font_info("CMSS10"), link=None, drawn=False, visual=None)


def card_words(node: Rect, rows: list[tuple[str, float, float, float]]) -> list[str]:
    boxes = card_text(node, [[cmss(t, x0, x1, b)] for t, x0, x1, b in rows])
    assert boxes is not None
    return ["".join(r["text"] for r in p["runs"]) for b in boxes for p in b["paragraphs"]]


def test_a_left_card_drops_tex_s_hyphens_and_keeps_compounds() -> None:
    """A text width=2.2cm node (tikz hunt m_hyph): its paragraph is one Slides wraps again, so the
    word TeX hyphenated at a row's end is whole ('interviews', not 'inter- views'), while a
    compound broken at its own hyphen keeps it with no space ('self-reported',
    'state-of-the-art')."""
    node = Rect(28.55, 93.95, 98.18, 162.99)
    assert card_words(node, [("Collect user", 32.18, 85.42, 105.16), ("feedback", 32.18, 71.86, 118.71),
                             ("from surveys", 32.18, 89.59, 132.26), ("and inter-", 32.18, 76.67, 145.81),
                             ("views", 32.18, 56.28, 159.36)]) == ["Collect user feedback from surveys and interviews"]
    assert card_words(Rect(28.55, 151.5, 98.18, 207.0), [
        ("Many self-", 32.18, 79.83, 163.09), ("reported", 32.18, 69.96, 176.64),
        ("state-of-the-", 32.18, 88.41, 190.19), ("art results", 32.18, 77.49, 203.74),
    ]) == ["Many self-reported state-of-the-art results"]


def test_a_centred_card_keeps_its_line_breaks_and_hyphens() -> None:
    """align=center (m_hyph's third node): a simple label, written row by row; the same rows high
    in a taller node are a card's centred paragraph, which keeps each row (a soft break). Either
    way TeX's hyphen stays where TeX set it."""
    rows = [("Communicate", 228.9, 291.4, 111.94), ("improve-", 240.0, 280.2, 125.48),
            ("ments to", 239.2, 281.0, 139.03), ("stakeholders", 229.3, 290.9, 152.58)]
    assert card_text(Rect(225.31, 100.72, 294.94, 156.22), [[cmss(t, x0, x1, b)] for t, x0, x1, b in rows]) is None
    assert card_words(Rect(225.31, 100.72, 294.94, 200.0), rows) == \
        ["Communicate\x0bimprove-\x0bments to\x0bstakeholders"]


def test_a_wrapped_cell_drops_tex_s_hyphens_and_keeps_compounds() -> None:
    """cell_runs joins a p{} cell's lines the same way (`line_end`): it had read 'self-' +
    'reported' as TeX's hyphenation ('selfreported') and 'COVID-' + '19' as two words."""
    def text(lines: list[str]) -> str:
        runs, _ = cell_runs([[cmss(t, 10, 10 + 5 * len(t), 100 + 13.5 * i)] for i, t in enumerate(lines)])
        return "".join(r["text"] for r in runs)
    assert text(["Prioritise issues by im-", "pact"]) == "Prioritise issues by impact"
    assert text(["Many self-", "reported results"]) == "Many self-reported results"
    assert text(["COVID-", "19 cases"]) == "COVID-19 cases"
    assert text(["user", "feedback"]) == "user feedback"


def test_gutter_between_columns() -> None:
    a, b = span("quantisation.", 50, 200, 14, w=80), span("Peak", 260, 200, 14, w=30)
    others = [span("The model ships", 50, 183, 14, w=100), span("RAM must leave", 260, 183, 14, w=100)]
    assert PageClassifier.gutter([a, b] + others, a, b, 14)
    assert not PageClassifier.gutter([a, b], a, b, 14)  # nothing else on these baselines
    across = span("a line crossing the gap", 40, 217, 14, w=300)
    assert not PageClassifier.gutter([a, b, across] + others, a, b, 14)
    label = span("4:", 50, 200, 14, w=10)
    assert not PageClassifier.gutter([label, b] + others, label, b, 14)


def talk() -> ir.Deck:
    pdf = GDG / "gdg-talk.pdf"
    if not pdf.exists():
        pytest.skip(f"{pdf.name} not built")
    return classify(select_overlays(extract(pdf, None), "last"))


def test_gdg_talk_columns_stay_apart_and_cards_are_text() -> None:
    d = talk()
    columns = d["slides"][3]
    paragraphs = ["".join(r["text"] for r in p["runs"])
                  for e in columns["elements"] if e["kind"] == "text" for p in e["paragraphs"]]
    assert "Size" in paragraphs and "Memory" in paragraphs and "Quality" in paragraphs
    assert not any("quantisation." in p and "Peak" in p for p in paragraphs)

    def card_texts(slide: ir.Slide) -> list[str]:
        return ["".join(r["text"] for box in text for p in box["paragraphs"] for r in p["runs"])
                for e in slide["elements"] if e["kind"] == "diagram" for n in e["nodes"] if (text := n["text"])]

    assert card_texts(d["slides"][4]) == ["4×smaller download\x0bwith 4-bit weights"]  # balanced breaks kept
    assert card_texts(d["slides"][8]) == ["0%more crashes", "1.4%battery per day"]
