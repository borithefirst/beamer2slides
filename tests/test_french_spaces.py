"""French typography's spaces (hunt european-7, fr1.pdf in LMSans10 at 10.91 pt): TeX breaks no
line before ; : ! ? » or after « (babel's and polyglossia's \\, and nobreak spaces, an author's
~), and they came out as plain spaces, which Slides may break at: 'son !', 'ResNet ;',
'« Transformers »'. They are no-break spaces now, as a quantity's thin spaces were (thin_span).
Synthetic spans, no PDF."""

from beamer2slides.classify import PageClassifier, new_line, new_paragraph
from beamer2slides.classify_text import NBSP, french_spaces
from beamer2slides.compare import norm_text
from beamer2slides.inverse import latex_escape
from beamer2slides.ir import Family, Run
from beamer2slides.raw_types import RawSpan

SANS = "LMSans10-Regular"


def raw_span(i: int, text: str, x0: float, x1: float, baseline: float) -> RawSpan:
    return {"id": f"s{i}", "text": text, "font": SANS, "size": 10.909, "color": "#000000", "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, baseline - 8.53, x1, baseline + 2.38], "dir": [1.0, 0.0],
            "smallcaps": False}


def run_text(lines: list[list[tuple[str, float, float]]]) -> str:
    """The runs' text of one paragraph of these lines of (text, x0, x1) spans, 16.54 pt apart."""
    raw = [[raw_span(10 * k + i, text, x0, x1, 110.32 + 16.54 * k) for i, (text, x0, x1) in enumerate(line)]
           for k, line in enumerate(lines)]
    page = PageClassifier({"index": 0, "label": "1", "size": [453, 255], "spans": [s for ln in raw for s in ln],
                           "images": [], "drawings": [], "links": []}, 10)
    spans = page.spans()
    made = [new_line([s for s in spans if s.id in {r["id"] for r in ln}]) for ln in raw]
    return "".join(r["text"] for r in PageClassifier.runs(new_paragraph(made, align="left", reason=None), "", False,
                                                          None))


def test_french_spaces_are_no_break_spaces() -> None:
    # 'partout~: vision, langue, son\,!': the tie is a span gap, the thin space inside a span
    assert run_text([[("partout", 168.91, 202.15), (":", 205.79, 208.81), ("vision,", 212.44, 240.95),
                      ("langue,", 244.58, 276.99), ("son !", 280.64, 301.19)]]) == \
        "partout" + NBSP + ": vision, langue, son" + NBSP + "!"
    # 'Le «~modèle de référence~» reste ResNet\,; voir aussi «~Transformers~».'
    assert run_text([[("Le", 32.73, 43.47), ("«", 46.89, 52.34), ("modèle", 55.76, 88.09),
                      ("de", 91.51, 101.98), ("référence", 105.39, 146.0), ("»", 152.84, 158.29), ("reste", 161.71, 183.23),
                      ("ResNet ;", 186.64, 224.04), ("voir", 227.45, 244.25), ("aussi", 247.67, 269.49),
                      ("«", 272.9, 278.36),
                      ("Transformers", 281.77, 340.65), ("».", 344.06, 351.63)]]) == \
        f"Le «{NBSP}modèle de référence{NBSP}» reste ResNet{NBSP}; voir aussi «{NBSP}Transformers{NBSP}»."


def test_a_line_tex_broke_there_keeps_its_break() -> None:
    # (a « followed by a breakable space the author typed: TeX ended the line on it)
    assert run_text([[("Le", 32.73, 43.47), ("«", 46.89, 52.34)], [("modèle", 32.73, 65.06), ("»", 68.48, 73.93)]]) \
        == f"Le « modèle{NBSP}»"


def run(text: str, family: Family) -> Run:
    return {"text": text, "font": SANS, "family": family, "size": 10.91, "bold": False, "italic": False,
            "smallcaps": False, "color": "#000000", "link": None, "script": None, "underline": False,
            "highlight": None}


def test_only_prose_spaces_before_a_closing_mark_are_french() -> None:
    def spaced(*pieces: tuple[str, Family]) -> str:
        runs = [run(text, family) for text, family in pieces]
        french_spaces(runs, set())
        return "".join(r["text"] for r in runs)
    # code (a C ternary), math, a hole and a script beside the space are not French typography
    assert spaced(("x ? a : b", "mono")) == "x ? a : b"
    assert spaced(("so ", "sans"), (":", "math")) == "so :"
    hole = run(" ", "sans")
    hole["hole"] = 20.0
    runs = [run("then", "sans"), hole, run(" !", "sans")]
    french_spaces(runs, set())
    assert runs[2]["text"] == " !"
    # a mark a letter or digit follows opens no word end; spaces between words stay
    assert spaced(("ratio :2 and a ;b", "sans")) == "ratio :2 and a ;b"
    assert spaced(("Vraiment ?! Oui ; non.", "sans")) == f"Vraiment{NBSP}?! Oui{NBSP}; non."


def test_readers_read_the_no_break_space_back() -> None:
    # pull writes TeX's tie; compare reads a space, as on both sides
    assert latex_escape("son" + NBSP + "!") == "son~!"
    assert norm_text("son" + NBSP + "!") == norm_text("son !")
