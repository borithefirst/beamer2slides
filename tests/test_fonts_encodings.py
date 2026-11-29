"""Font names and encodings the visual hunt found read wrong (docs/project-notes.md "Visual hunt",
fonts family): unknown font names lost their class and style, OpenType math Greek became the words
of its Unicode name, OT1's accents stayed beside their letters, \\not stayed a free slash, \\|
came out as "//", \\mathcal as a plain capital, and a bitmap TS1 euro as an inverted question mark.
Synthetic names and spans, no PDF."""

import pytest

from beamer2slides.classify import (PageClassifier, Rect, compose_accents, math_family, math_pieces, math_text,
                                    negate, new_line, new_paragraph, new_span, type3_symbol)
from beamer2slides.classify_model import extension_font
from beamer2slides.fonts import font_info, google_font, plain_face, written_face
from beamer2slides.ir import Run
from beamer2slides.raw_types import RawSpan


@pytest.mark.parametrize("name, family, bold, italic, smallcaps", [
    ("TeXGyreTermesX-BoldItalic", "serif", True, True, False),       # newtx text
    ("t1xtt", "mono", False, False, False),                          # newtx typewriter
    ("URWPalladioL-Ital", "serif", False, True, False),              # mathpazo: Ital is italic
    ("URWPalladioL-BoldItal", "serif", True, True, False),
    ("TeXPalladioL-SC", "serif", False, False, True),                # and SC small caps
    ("LinBiolinumT", "sans", False, False, False),                   # libertine's sans
    ("LinBiolinumTB", "sans", True, False, False),
    ("LinBiolinumTBO", "sans", True, True, False),
    ("LinBiolinumTI", "sans", False, True, False),
    ("LinLibertineT", "serif", False, False, False),
    ("LinLibertineMT", "mono", False, False, False),
    ("SegoeUI", "sans", False, False, False),                        # fontspec system fonts
    ("SegoeUI-BoldItalic", "sans", True, True, False),
    ("YuGothic-Bold", "sans", True, False, False),
    ("BeraSansMono-Oblique", "mono", False, True, False),
    ("NimbusSanL-ReguItal", "sans", False, True, False),             # helvet
    ("NimbusRomNo9L-Medi", "serif", True, False, False),             # URW's Medi is Times' bold
    ("SourceSansPro-It", "sans", False, True, False),
    ("RobotoSlab-Regular", "serif", False, False, False),
    ("ArialUnicodeMS", "sans", False, False, False),                 # "code" in Unicode is not code
    ("FiraSans-Medium", "sans", False, False, False),                # Medium is not bold
    ("LMRomanCaps10-Regular", "serif", False, False, True),
    # xelatex's CMap suffix says nothing of the face (fonts-8: an italic and small caps lost)
    ("ABCDEF+MinionPro-It-Identity-H", "serif", False, True, False),
    ("MinionPro-SC-Identity-H", "serif", False, False, True),
    ("LibertinusSerif-BoldItalic-Identity-H", "serif", True, True, False),
    # CM Bright (fonts-2: a cmbright deck was PT Serif throughout, its bold, italic and code lost):
    # OT1's HFBR*, cm-super's T1 SFB*, and their typewriter light
    ("HFBR10", "sans", False, False, False), ("HFBR8", "sans", False, False, False),
    ("HFBRBX10", "sans", True, False, False), ("HFBRSL10", "sans", False, True, False),
    ("HFTL10", "mono", False, False, False), ("HFSLTL10", "mono", False, True, False),
    ("SFBMR10", "sans", False, False, False), ("SFBMR8", "sans", False, False, False),
    ("SFBBX10", "sans", True, False, False), ("SFBMO10", "sans", False, True, False),
    ("SFBSR10", "sans", True, False, False), ("SFBSO17", "sans", True, True, False),
    ("SFBTL10", "mono", False, False, False), ("SFBTO10", "mono", False, True, False),
    ("SFBX1000", "serif", True, False, False),                       # (EC's bold, not CM Bright's)
    # kpfonts (fonts-4): Medium is its bold, Sf- its sans, Tt- its typewriter, Sc its small caps
    ("Kp-Regular", "serif", False, False, False), ("Kp-Medium", "serif", True, False, False),
    ("Kp-MediumItalic", "serif", True, True, False), ("Kp-Expert-Medium", "serif", True, False, False),
    ("Kp-SmallCaps-Regular", "serif", False, False, True), ("Kp-SC-Expert-Regular", "serif", False, False, True),
    ("Kp-Light-Medium", "serif", True, False, False),
    ("Sf-Kp-Regular", "sans", False, False, False), ("Sf-Kp-Medium-Slant_167", "sans", True, True, False),
    ("Sf-Kp-Regular-Slant_167", "sans", False, True, False), ("Sf-Kp-Sc-Regular", "sans", False, False, True),
    ("Tt-Kp-Regular", "mono", False, False, False), ("Tt-Kp-Medium", "mono", True, False, False),
    # cbgreek's LGR (hunt european-5, m_gr_style.pdf: every Greek word a regular serif beside sans
    # Latin ones): sans, its bold, italic, small caps, typewriter; roman, Olga, lcmss, lcmtt
    ("gsmn1095", "sans", False, False, False), ("gsxn1095", "sans", True, False, False),
    ("gsmi1095", "sans", False, True, False), ("gsmo1440", "sans", False, True, False),
    ("gsmc1095", "sans", False, False, True), ("gsmu1095", "sans", False, False, False),
    ("gttn1095", "mono", False, False, False), ("gtti1000", "mono", False, True, False),
    ("grmn1000", "serif", False, False, False), ("grxi1200", "serif", True, True, False),
    ("grbl1000", "serif", True, True, False), ("gmmn1000", "serif", False, False, False),
    ("goxc1000", "serif", True, False, True), ("glmn1000", "sans", False, False, False),
    ("glwn1000", "sans", True, False, False), ("gltn1000", "mono", False, False, False),
    # vntex's T5 (m_vi_style.pdf: the Vietnamese deck plain PT Serif throughout)
    ("VNSS10", "sans", False, False, False), ("VNSSBX10", "sans", True, False, False),
    ("VNSSI10", "sans", False, True, False), ("VNCSC10", "serif", False, False, True),
    ("VNTT10", "mono", False, False, False), ("VNR12", "serif", False, False, False),
    ("VNBXTI10", "serif", True, True, False),
])
def test_a_font_name_says_its_class_and_style(name: str, family: str, bold: bool, italic: bool, smallcaps: bool) -> None:
    info = font_info(name)
    assert (info.family, info.bold, info.italic, info.smallcaps) == (family, bold, italic, smallcaps)


def test_cbgreek_and_vntex_have_computer_modern_optical_sizes() -> None:
    # (both are Computer Modern: cbgreek names its size in hundredths, vntex in points)
    assert font_info("gsmn1095").design_size == 10.95 and font_info("VNSS12").design_size == 12.0


def test_names_like_cbgreeks_or_vntexs_are_no_such_face() -> None:
    # a G name off cbgreek's letters or size, a VN name of no CM variant, VNI's and ABC's
    # Vietnamese fonts: read by the general rules
    for name in ("GSMN10", "GQMN1095", "VNX10", "VNI-Times", "VnTime", "GothamBold"):
        info = font_info(name)
        assert (info.design_size, info.smallcaps) == (None, False), name
    assert font_info("GothamBold").bold


def test_cm_bright_has_no_computer_modern_optical_size() -> None:
    # its widths are not CMSS's (CM_ADVANCES): sized as an unknown sans face, no shape ratio from CM's
    assert font_info("HFBR8").design_size is None and font_info("SFBMR10").design_size is None


@pytest.mark.parametrize("name", [
    "NewTXMI", "txsys", "txmiaX", "PazoMath-Italic", "LibertinusT1Math",
    "zsfmi-reg", "zsfmia-reg", "zsfmi-bol", "rtxmi", "rtxbmi5", "rntxmi",  # newtxsf, newtxmath (fonts-7)
    "HFBRMI10", "HFBRMB10", "HFBRSY8", "HFBRAS10", "HFBRBS10",              # CM Bright (fonts-2)
    "Kp--M-Italic", "Kp--M-Sy-Regular", "Kp--M-Sya-Regular", "Kp--M-Ex-Regular", "Kp--M-Exa-Medium",
    "Kp--M-Regular", "Kp-Light-M-Italic", "Kp-Light-M-Medium",               # kpfonts (fonts-4)
])
def test_newtx_and_friends_math_fonts_are_math(name: str) -> None:
    assert font_info(name).family == "math"


def test_kpfonts_extension_is_an_extension_font() -> None:
    # fonts-4: Kp--M-Ex-Regular's ∑ hung from its origin unseen and stayed baked (stray_ink 721 px)
    for name in ("ABCDEF+Kp--M-Ex-Regular", "Kp--M-Exa-Regular", "Kp-Light-M-Ex-Medium", "Kp--M-Exa-Medium"):
        assert extension_font(name), name
    for name in ("Kp-Medium", "Kp-Expert-Regular", "Kp--M-Sy-Regular", "Kp-Light-Medium"):
        assert not extension_font(name), name


@pytest.mark.parametrize("font, italic", [("zsfmi-reg", True), ("zsfmia-reg", False), ("HFBRMI10", True),
                                          ("rtxmi", False), ("Kp--M-Italic", True)])
def test_math_letters_of_the_new_math_fonts_slant_as_their_font_does(font: str, italic: bool) -> None:
    # firanewtx (fonts-7): newtxsf's θ η λ were upright PT Serif text among Fira Sans words
    assert math_text(font, "θ") == ("θ", italic)


def test_stix_calligraphic_private_use_capitals_are_script_capitals() -> None:
    # fonts-3: \mathcal with the stix or libertinust1math package, whose STIXMathCalligraphy names
    # its capitals uniE22D-uniE246 (bold uniE247-uniE260): 'The loss \ue238 over the set \ue230'
    assert math_text("ABCDEF+STIXMathCalligraphy-Regular", " \ue238") == (" ℒ", False)
    assert math_text("STIXMathCalligraphy-Regular", "\ue22d\ue230\ue246") == ("𝒜𝒟𝒵", False)
    assert math_text("STIXMathCalligraphy-Bold", "\ue247\ue260") == ("𝓐𝓩", False)
    # written in the calligraphic face (fonts.letter_face), as CMSY's are
    assert written_face("ℒ", "STIXMathCalligraphy-Regular") == "STIX Two Math"
    # another font's Private Use characters are not its capitals
    assert math_text("STIXGeneral-Regular", "\ue238")[0] == "\ue238"


def test_stand_ins_set_the_pdfs_widths():
    # newtx's Termes with extra glyphs is Termes: Times New Roman, no CM size factor
    assert google_font("TeXGyreTermesX-Regular") == ("Times New Roman", 400, False)
    assert google_font("texgyretermesx-bold") == ("Times New Roman", 700, False)
    # a 0.6 em monospaced face is set by any 0.6 em monospaced one at the PDF's size
    assert google_font("BeraSansMono-Bold") == ("Roboto Mono", 700, False)
    assert google_font("LinLibertineMT") == ("Roboto Mono", 400, False)
    # a math font drawn to match a text face is shown in that face
    fira = google_font("FiraMath-Regular")
    assert fira is not None and fira[0] == "Fira Sans"
    # CMTT-like typewriters stay the calibrated mono substitute
    assert google_font("t1xtt") is None and google_font("CMTT10") is None


@pytest.mark.parametrize("raw, composed", [
    ("Schr¨odinger", "Schrödinger"), ("Garc´ıa", "García"), ("Fran¸cois", "François"),
    ("S¸.", "Ş."), ("´Ecole", "École"), ("F´ed´erale", "Fédérale"), ("J¨org", "Jörg"),
    ("Var(¯", "Var(¯"),  # an accent for the next span's letter is the runs' business
    ("x ˆ y", "x ˆ y"),  # an accent that is over no letter stays
])
def test_ot1_accents_are_composed_with_their_letter(raw: str, composed: str) -> None:
    assert compose_accents(raw, False) == composed


def test_a_backquote_in_code_is_no_accent():
    assert compose_accents("`ls`", mono=True) == "`ls`"


def test_not_before_a_relation_is_the_negated_relation():
    assert negate(" ̸ = 0.") == " ≠ 0."
    assert negate("̸⊆") == "⊈"
    assert negate("̸∈") == "∉"
    assert negate("̸≺") == "⊀"
    assert negate("̸⋈") == "⋈̸"  # no precomposed form: the relation, then the slash


def test_opentype_math_letters_are_letters_not_their_unicode_names():
    text, italic = math_text("CambriaMath", "𝜌 = 𝜆/(𝑐𝜇) < 1")
    assert text == "ρ = λ/(cμ) < 1" and italic
    assert math_text("FiraMath-Regular", "𝜃 𝜕 𝜙 ∇ ℎ")[0] == "θ ∂ φ ∇ h"
    assert math_text("LibertinusT1Math", " 𝛽")[0] == " β"


def test_opentype_math_slants_its_letters_only():
    assert math_pieces("CambriaMath", "𝜌 = 𝜆/(𝑐𝜇) < 1") == [
        ("ρ ", True), ("= ", False), ("λ", True), ("/(", False), ("cμ", True), (") < 1", False)]
    # the conditioning bar stays upright (italic, it read as a slash)
    assert ("| ", False) in math_pieces("FiraMath-Regular", "𝑥 ∣ 𝑧")
    assert math_pieces("LibertinusT1Math", " 𝛼") == [(" α", True)]


@pytest.mark.parametrize("font", ["MSBM10", "txsym", "TXSYB"])
def test_newtx_and_txfonts_blackboard_bold_is_double_struck(font: str) -> None:
    # newtx's txsym holds txsya and txsyb: its capitals are \mathbb's, not \mathcal's (derived-cat)
    assert math_text(font, "C Q Z P")[0] == "ℂ ℚ ℤ ℙ"


def test_newtx_symbols_letters_stay_script() -> None:
    assert math_text("txsys", "L")[0] == "ℒ"


def test_mapsto_and_hook_pieces_are_one_arrow() -> None:
    assert math_text("txsys", "↦→")[0] == "↦"  # \mapstochar then \rightarrow
    assert math_text("txsys", "↦−→")[0] == "⟼"  # \longmapsto
    assert math_text("txsys", "↩→")[0] == "↪"  # \hookrightarrow (two fonts: joined by overlap)


@pytest.mark.parametrize("font", ["CMMI10", "LMMathItalic10-Regular", "NewTXMI", "PazoMath-Italic"])
def test_tex_math_italic_fonts_are_italic(font: str) -> None:
    assert math_text(font, "τ") == ("τ", True)


def test_cmsy_letters_are_calligraphic_and_norm_bars_upright():
    assert math_text("CMSY10", "A") == ("𝒜", False)
    assert math_text("LMMathSymbols10-Regular", "L F O N") == ("ℒ ℱ 𝒪 𝒩", False)
    assert math_text("rsfs10", "P") == ("𝒫", False)
    assert math_text("EUFM10", "g") == ("𝔤", False)
    assert math_text("CMSY10", "∥")[0] == "||"
    assert math_text("MSBM10", "R")[0] == "ℝ"


def test_a_bitmap_ts1_glyph_is_its_symbol_unless_the_page_text_is_bitmap():
    assert type3_symbol("¿", type3_words=False) == "€"
    assert type3_symbol("¿", type3_words=True) == "¿"  # T1's 0xBF is £: not a TS1 euro
    assert type3_symbol("\x88", type3_words=True) == "•"


def raw_span(i: int, text: str, font: str, x0: float, x1: float, baseline: float = 100.0,
             size: float = 10.0) -> RawSpan:
    return {"id": f"s{i}", "text": text, "font": font, "size": size, "color": "#000000", "alpha": 255,
            "origin": [x0, baseline], "bbox": [x0, baseline - 0.75 * size, x1, baseline + 0.25 * size],
            "dir": [1.0, 0.0], "smallcaps": False}


def runs_of(raw_spans: list[RawSpan]) -> list[Run]:
    page = PageClassifier({"index": 0, "label": "1", "size": [364, 273], "spans": raw_spans, "images": [],
                           "drawings": [], "links": []}, 10)
    line = new_line(page.spans())
    return PageClassifier.runs(new_paragraph([line], align="left", reason=None), "", False, None)


def test_page_spans_compose_accents_and_ts1_symbols():
    runs = runs_of([raw_span(0, "Schr¨odinger", "CMSS10", 10, 60), raw_span(1, "1.42", "CMSS10", 64, 80),
                    raw_span(2, "M", "CMSS10", 82, 90), raw_span(3, "¿", "Type3", 90, 97)])
    assert "".join(r["text"] for r in runs) == "Schrödinger 1.42 M€"


def test_not_in_one_font_and_its_relation_in_another_are_one_symbol():
    runs = runs_of([raw_span(0, "Cov(Z,", "CMR10", 10, 40), raw_span(1, "D)", "CMMI10", 42, 52),
                    raw_span(2, " ̸", "CMSY10", 52, 60), raw_span(3, "=", "CMR10", 55, 63),
                    raw_span(4, "0", "CMR10", 66, 71)])
    text = "".join(r["text"] for r in runs)
    assert "≠" in text and "̸" not in text


def test_math_takes_the_family_of_the_words_around_it_not_the_longest_span():
    # the formula is the line's longest span, the prose around it is sans (Fira Math among Fira Sans)
    runs = runs_of([raw_span(0, "z", "FiraMath-Regular", 10, 15), raw_span(1, " = μ(x) + σ(x) ⊙ ε", "FiraMath-Regular", 15, 95),
                    raw_span(2, " with", "CMSS10", 95, 115)])
    assert {r["family"] for r in runs} == {"sans"}
    # after inline code the formula is not code
    runs = runs_of([raw_span(0, "Use", "CMSS10", 10, 25), raw_span(1, " torch.distributions", "CMTT10", 25, 110),
                    raw_span(2, " θ", "FiraMath-Regular", 112, 118)])
    assert [r["family"] for r in runs if "θ" in r["text"]] == ["sans"]


def test_cm_math_letters_are_serif_among_sans_words():
    # lang v2 s6 (r6, r7): beamer's sans math takes its Greek from CMMI, a thin serif italic; set
    # in the sans words' italic (Lato, then Carlito) the β came out visibly heavier than the PDF's
    for font in ("CMMI10", "LMMathItalic10-Regular", "NewTXMI", "ABCDEF+PazoMath-Italic"):
        runs = runs_of([raw_span(0, "exemplar (", "CMSS10", 10, 60), raw_span(1, "β", font, 60, 66),
                        raw_span(2, ").", "CMSS10", 66, 72)])
        assert [r["family"] for r in runs if "β" in r["text"]] == ["serif"], font
    # its symbols (CMSY) take the words' family, as before
    runs = runs_of([raw_span(0, "rate", "CMSS10", 10, 40), raw_span(1, " ±", "CMSY10", 40, 50),
                    raw_span(2, " 2", "CMSS10", 50, 60)])
    assert {r["family"] for r in runs} == {"sans"}


def test_math_family_falls_back_to_the_paragraph_then_serif():
    info = plain_face("math")
    formula = new_span(id="m", text="x", font="CMMI10", size=10, color="#000000", rect=Rect(0, 0, 5, 10), baseline=10,
                       horizontal=True, info=info, link=None, drawn=False, visual=None)
    words = new_span(id="w", text="some words", font="CMSS10", size=10, color="#000000", rect=Rect(0, 20, 50, 30),
                     baseline=30, horizontal=True, info=font_info("CMSS10"), link=None, drawn=False, visual=None)
    alone = new_line([formula])
    assert math_family(alone, None) == "serif"
    assert math_family(alone, new_paragraph([alone, new_line([words])], align="left", reason=None)) == "sans"
