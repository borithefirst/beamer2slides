"""What classify reads in text: scripts, accents and math letters, runs, word widths, code columns."""

import re
import statistics
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict

from . import bidi
from .classify_model import ACCENTS, OUTLINE_MIN, Line, Paragraph, Rect, Span, column_x0, extension_font
from .emit_metrics import assumed_pitch
from .extract import FURNITURE_BAND, JOIN_GAP
from .fonts import MATH_ITALIC_RE, font_info, google_font, metrics_family, written_advance
from .ir import BulletShape, CardBox, Family, Label, Script
from .ir import Paragraph as ParagraphJson
from .ir import Run
from .pdf.api import joins
from .raw_types import RawDoc, RawDrawing, RawSpan
from .typing_compat import assert_never


# A frame counter: "3", "3 / 9", or in words, "Slide 3 of 9", "Folie 3 von 9", "Diapositive 3 sur
# 9" (the hunt's r6, a Singapore footline "Slide \insertframenumber\ of \inserttotalframenumber",
# stayed in every slide's background: a theme text no two slides share is no layout text).
FRAME_COUNTER_RE = re.compile(r"^(?:(?:slide|page|p\.|frame|folie|seite|diapositive|diapositiva|diapo|página|pagina)\s?)?"
                              r"\d{1,4}(?:\s?(?:/|of|von|sur|de|di|van)\s?\d{1,4})?$", re.IGNORECASE)

# Operator names set upright inside formulas (\min, \lim, \log, \operatorname{Var}): words of a
# formula, not of prose around it.
OPERATOR_NAMES = {
    "min", "max", "sup", "inf", "lim", "liminf", "limsup", "log", "ln", "lg", "exp", "sin", "cos", "tan",
    "cot", "sec", "csc", "sinh", "cosh", "tanh", "coth", "arcsin", "arccos", "arctan", "det", "dim", "ker",
    "deg", "arg", "gcd", "lcm", "Pr", "hom", "tr", "Tr", "rank", "diag", "sgn", "sign", "span", "ess", "argmin",
    "argmax", "mod", "Var", "Cov", "Corr", "softmax", "erf", "Re", "Im", "id", "supp", "vol", "dist", "div",
    "grad", "curl", "rot", "Hom", "End", "Aut", "Ker", "KL",
}
# Lone glyphs of bitmap (Type 3) text companion fonts come back as their TS1 code read as
# Latin-1 (the glyph names are /aNNN): \textbullet (metropolis' itemize item under pdflatex
# without cm-super) a control character, \texteuro an inverted question mark. TS1's codes
# 0xA2-0xBE are Latin-1's own characters but for these.
TYPE3_SYMBOLS = {"\x88": "•"}
TS1_SYMBOLS = {
    "\x84": "†", "\x85": "‡", "\x86": "‖", "\x87": "‰", "\x89": "℃", "\x8c": "ƒ", "\x8d": "₡",
    "\x8e": "₩", "\x8f": "₦", "\x90": "₲", "\x91": "₱", "\x92": "₤", "\x93": "℞", "\x94": "‽",
    "\x96": "₫", "\x97": "™", "\x98": "‱", "\x99": "¶", "\x9a": "฿", "\x9b": "№", "\x9d": "℮",
    "\x9e": "◦", "\x9f": "℠", "\xad": "℗", "\xb8": "※", "\xbb": "√", "\xbf": "€",
}


def type3_text_page(spans: list[RawSpan]) -> bool:
    """The page's text itself is in bitmap fonts (T1 without cm-super): Type 3 words. Then a lone
    Type 3 glyph may be a letter of that encoding (T1's 0xBF is £), not a TS1 symbol."""
    return any(s["font"] == "Type3" and sum(c.isalpha() for c in s["text"]) >= 2 for s in spans)


def type3_symbol(text: str, type3_words: bool) -> str:
    """A Type 3 span's text: a lone TS1 glyph as its character (TYPE3_SYMBOLS always, the other
    TS1 symbols where the page's words are not Type 3 themselves, so the lone glyph can only be a
    companion-font symbol)."""
    if text in TYPE3_SYMBOLS:
        return TYPE3_SYMBOLS[text]
    glyph = text.strip()
    if type3_words or glyph not in TS1_SYMBOLS:
        return text
    return text.replace(glyph, TS1_SYMBOLS[glyph])


# Slides draws a script run at 2/3 of its size (docs/calibration.md: 0.665): a script smaller
# than 2/3 of its line (a script's script, 0.55) is given the size that draws it as small.
SLIDES_SCRIPT = 0.665


class Row(Protocol):
    """What a script is measured against: its line, or in a cell or label the largest span,
    which stands for the line (`span_runs`)."""

    @property
    def size(self) -> float: ...

    @property
    def baseline(self) -> float: ...


def script_of(span: Span, line: Row) -> Script | None:
    """'super' / 'sub' for a smaller span raised / lowered from the line's baseline.

    TeX lowers a subscript 0.15 em (0.25 beside a superscript) and \\textsubscript in a subtitle
    0.11 em; it raises a superscript 0.36-0.53 em, a keycap's small letters 0.09-0.11 em (not a
    script), so a subscript starts at 0.10 em and a superscript at 0.12. listings raises the
    underscore of an inline `_exit` into a span of its own font's words: that is code, not a
    superscript. TeX's script sizes stop at 5 pt, so beside \\tiny words a superscript is nearly
    their size (the 5.48 pt `$^*$` opening '* plus complicated models', 0.92 of 5.98 pt, raised
    0.39 em): smaller and raised 0.3 em or more is a superscript too."""
    shift = span.baseline - line.baseline
    if 0.85 * line.size <= span.size < 0.95 * line.size and shift <= -0.3 * line.size:
        return None if span.text.lstrip().startswith("_") else "super"
    if span.size >= 0.85 * line.size:
        return None
    if shift < -0.12 * line.size:
        return None if span.text.lstrip().startswith("_") else "super"
    if shift > 0.10 * line.size:
        return "sub"
    return None


def script_in_script(span: Span, before: Span | None, outer: Script | None, line: Row) -> Script | None:
    """The script of a script's own script: in f_{s'} TeX raises the prime (CMSY6) over its
    subscript s, so on the line it is neither raised nor lowered enough to be a script of its own,
    and it was written at body height, a speck beside the subscript (big-o-for-weighted s10).
    Slides nests no scripts: such a span joins the run of the script it follows (`before`, its
    neighbour on the left, written as `outer`), the prime coming out over the s as TeX set it; and
    what follows a span so joined on its own baseline joins too (p|_{p^{-1}(U)}: the 1 after the
    −, monodromy s9). None for anything else: a span the line already scripts, a body-size one,
    one not right after a script, or one at the script's own height."""
    if before is None or outer is None or script_of(span, line) is not None or span.size >= 0.85 * line.size or \
            span.size > before.size + 0.1:
        return None
    if not before.rect.x1 - 0.1 * line.size <= span.rect.x0 <= before.rect.x1 + 0.3 * line.size:
        return None
    shift = span.baseline - before.baseline
    if script_of(before, line) is None:  # (before is a script's script itself)
        return outer if abs(shift) <= 0.1 * before.size else None
    raised_or_lowered = shift < -0.12 * before.size or shift > 0.10 * before.size
    return outer if raised_or_lowered and abs(shift) <= 0.8 * before.size else None


def script_size(span: Span, line: Row) -> float:
    """The IR size of a script run: its line's, which Slides draws at 2/3 - or larger than the
    span by that factor when the span is smaller still (a subscript of a subscript, 0.5-0.55;
    a script is 0.66-0.73 of its line)."""
    return line.size if span.size >= 0.6 * line.size else span.size / SLIDES_SCRIPT


# A raised ring (^\circ, siunitx's degree) or asterisk (\textsuperscript{*}, x^*) is drawn by the
# text face's own degree sign and asterisk at the line's size where TeX has it: Lato's ° spans
# 0.40-0.73 em and * 0.43-0.75, TeX's raised 7 pt ring and star 0.43-0.74 of a 10 pt line. Set
# as a superscript, Slides shrinks and raises marks that sit high already: a speck.
RAISED_MARKS = {"°": "°", "∘": "°", "◦": "°", "*": "*", "∗": "*"}


def raised_mark(text: str) -> str:
    return "".join(RAISED_MARKS.get(c, c) for c in text)


# A prime is a mark of its own kind: CMSY's \prime is a stroke 0.56 em tall standing on the
# baseline, made to be raised and shrunk as a superscript (x' is x^\prime), while the ′ Slides
# draws (Arial's, its fallback: Lato has none; 0.186 em) is a tick 0.24 em tall already at the
# height TeX raises the prime to: 0.48-0.72 em, TeX's s' 0.47-0.82 of a 10.91 pt line. Set as a
# superscript it came out 2/3 the size and 0.37 em higher still: a speck over the letter
# (big-o-for-weighted s5-s11, zds s85, defense s21).
PRIMES = frozenset("′″‴")


def primes_only(text: str) -> bool:
    body = text.strip()
    return bool(body) and all(c in PRIMES for c in body)


def unscripted_mark(text: str) -> bool:
    """A superscript of nothing but marks that Slides would shrink into a speck: a raised ring or
    asterisk (RAISED_MARKS) or a prime, set unscripted at the line's size instead."""
    return text.strip() in RAISED_MARKS or primes_only(text)


def prime_size(text: str, script: Script | None, outer: Run | None, size: float) -> float:
    """The size of a script run: a prime that is its script's own script (f_{s'}, `script_in_script`)
    is as large as the script it is over, `outer`, not as small as TeX set it: ′'s tick is under half
    the height of CMSY's prime, and at 6 pt it was a speck under the subscript's top."""
    if outer is None or script is None or outer["script"] != script or not primes_only(text):
        return size
    return outer["size"]


DOUBLE_STRUCK = {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"}
# \mathcal / \mathscr capitals as Unicode's script letters (the Letterlike Symbols ones where
# Unicode has them there), \mathfrak as Fraktur. Slides draws them from its fallback font, as it
# does the double-struck ones: a calligraphic letter, not a plain capital.
SCRIPT = {"B": "ℬ", "E": "ℰ", "F": "ℱ", "H": "ℋ", "I": "ℐ", "L": "ℒ", "M": "ℳ", "R": "ℛ"}
FRAKTUR = {"C": "ℭ", "H": "ℌ", "I": "ℑ", "R": "ℜ", "Z": "ℨ"}
# \mathbb's fonts: AMS's msbm, txfonts' and pxfonts' copy of it (txsyb, pxsyb), and newtx's
# txsym, which holds txsya and txsyb (its C, Q, Z were read as script capitals, derived-cat s17);
# the bold cuts of each (txbsyb, pxbsyb, txbsym; txsyb5 and txbsyb5 the small ones). Their capitals
# are glyphs named A-Z in a font whose 'a' is msbm's Gmir, the calligraphic fonts' A-Z sit in
# cmsy's layout ('a' is turnstileright): txsys, txsy7, txsy5 and their bold txbsys...; txfonts'
# txsy, txbsy (MiKTeX's newtx, txfonts, amsfonts .pfb encodings). Fonts whose glyphs are named by
# their Unicode letter (newpx's pxsys u1D49C, stxscr, txmiaSTbb, NewPXBBMI) need no reading.
DOUBLE_STRUCK_FONTS = ("MSBM", "TXSYB", "PXSYB", "TXSYM", "TXBSYB", "PXBSYB", "TXBSYM")
SCRIPT_FONTS = ("CMSY", "CMBSY", "LMMATHSYMBOLS", "RSFS", "EUSM", "EUSB", "TXSY", "PXSY", "NTXSY", "TXBSY", "PXBSY")
FRAKTUR_FONTS = ("EUFM", "EUFB")
# STIX 1.x's calligraphic capitals (\mathcal of the stix and libertinust1math packages, fonts
# STIXMathCalligraphy-Regular and -Bold) are glyphs named for Private Use codes, uniE22D-uniE246
# for A-Z and uniE247-uniE260 for bold A-Z (stix-mathcal.pfb, stix-mathcal-bold.pfb), which is
# what their ToUnicode says: 'The loss \ue238 over the set \ue230 is small.' came out in no face.
# They are Unicode's script capitals, as STIX Two names them.
STIX_CALLIGRAPHIC_FONTS = ("STIXMATHCALLIGRAPHY",)
STIX_CALLIGRAPHIC, STIX_BOLD_CALLIGRAPHIC = 0xE22D, 0xE247  # (A)


def stix_calligraphic(c: str) -> str:
    """A STIX 1.x calligraphic capital (`STIX_CALLIGRAPHIC`) as its script capital; any other
    character as it is."""
    k = ord(c) - STIX_CALLIGRAPHIC
    if 0 <= k < 26:
        return SCRIPT.get(chr(ord("A") + k), chr(0x1D49C + k))
    k = ord(c) - STIX_BOLD_CALLIGRAPHIC
    return chr(0x1D4D0 + k) if 0 <= k < 26 else c


# Unicode math letters (unicode-math, OpenType math fonts) that are plain letters set italic.
MATH_ITALIC_NAMES = ("MATHEMATICAL ITALIC ", "PLANCK CONSTANT")  # ℎ is the italic h
# Characters no Slides text face has, drawn by a fallback font slanted and ~1 em wide (norm bars
# read as "//"): the upright ASCII bars say the same.
MATH_SUBSTITUTES = {"∥": "||", "‖": "||", "∣": "|"}
NEGATION = "̸"  # TeX's \not: a slash laid over the relation after it (\neq, \not\subseteq)
BELOW_ACCENTS = set("¸˛")  # \c{S} is set letter first, then its cedilla (\ooalign)
# Symbols TeX builds from pieces it overlaps (\cong: ∼ over =; \implies, \longrightarrow,
# \xrightarrow and mhchem's arrows: relbars kerned under an arrow by \joinrel): one Unicode
# symbol, since Slides sets the pieces one after the other, apart (−−→, =⇒, ∼=). A pair
# folds left to right, so a chain of relbars of any length ends as one long arrow.
COMPOSED = {("−", "−"): "−", ("=", "="): "=", ("−", "→"): "⟶", ("−", "⟶"): "⟶", ("←", "−"): "⟵",
            ("⟵", "−"): "⟵", ("⟵", "→"): "⟷", ("←", "→"): "⟷", ("←", "⟶"): "⟷",
            ("=", "⇒"): "⟹", ("=", "⟹"): "⟹", ("⇐", "="): "⟸", ("⟸", "="): "⟸", ("⟸", "⇒"): "⟺",
            ("⇐", "⇒"): "⟺", ("⇐", "⟹"): "⟺", ("∼", "="): "≅", ("=", "∼"): "≅",
            # \notin: CMMI's / laid over CMSY's ∈; \not\cong: the slash takes the ∼ (negate),
            # then the = under it
            ("∈", "/"): "∉", ("/", "∈"): "∉", ("≁", "="): "≇", ("=", "≁"): "≇",
            # \mapsto and \longmapsto: the \mapstochar bar, which PDFium names ↦, before an arrow;
            # \hookrightarrow / \hookleftarrow: a hook (the math italic's, so two fonts) and an arrow
            ("↦", "→"): "↦", ("↦", "−"): "⟼", ("⟼", "−"): "⟼", ("⟼", "→"): "⟼", ("↦", "⟶"): "⟼",
            ("↩", "→"): "↪", ("←", "↪"): "↩"}


def with_accent(letter: str, mark: str) -> str:
    """A letter with a combining mark, precomposed where Unicode has the pair (e + ´ -> é). An
    accent over a dotless i or j (OT1's \\'{\\i}) is over an i or j."""
    if unicodedata.combining(mark) == 230 and letter in "ıȷ":  # a mark above
        letter = "ij"["ıȷ".index(letter)]
    return unicodedata.normalize("NFC", letter + mark)


def accent_beside(accent: "Span", base: "Span") -> bool:
    """True if `accent` is a TeX accent set over a letter of `base` that Slides would set it
    beside: a letter outside the Latin script with no precomposed form with that mark (\\hat\\beta,
    \\tilde\\mu). The combining mark comes after the letter, and no Slides face anchors a mark on
    a Greek letter, so the hat stands to its right, over the next word (r1_econ_v4 s1); such a
    letter is a formula hole, its picture the page's. (A Latin letter keeps its mark: its faces
    place one, and x̄ is a precomposed ȳ's neighbour.)"""
    mark = ACCENTS.get(accent.text.strip())
    if not mark or not (base.rect.x0 < accent.rect.x1 - 0.2 and accent.rect.x0 < base.rect.x1 - 0.2):
        return False
    text = base.text
    if not text.strip():
        return False
    # the letter under the accent's middle (the span's advance shared out evenly)
    k = int((accent.rect.cx - base.rect.x0) / max(base.rect.w, 1e-6) * len(text))
    letter = text[min(max(k, 0), len(text) - 1)]
    return letter.isalpha() and not unicodedata.name(letter, "LATIN").startswith("LATIN") \
        and letter not in "ıȷ" and len(unicodedata.normalize("NFC", letter + mark)) > 1


def compose_accents(text: str, mono: bool) -> str:
    """Spacing accents built with their letter (OT1: accent glyph, then the letter under it;
    a cedilla after a tall letter) as the accented letter: "Schr¨odinger" -> "Schrödinger",
    "Garc´ıa" -> "García", "S¸." -> "Ş.". In a monospaced face (`mono`) ` is a backquote, not
    an accent."""
    if not any(c in ACCENTS for c in text):
        return text
    out: list[str] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in ACCENTS and not (mono and c == "`"):
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if nxt.isalpha():
                out.append(with_accent(nxt, ACCENTS[c]))
                i += 2
                continue
            if c in BELOW_ACCENTS and out and out[-1][-1:].isalpha():
                out[-1] = with_accent(out[-1], ACCENTS[c])
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def negate(text: str) -> str:
    """TeX's \\not before its relation as the negated relation: " ̸ =" -> " ≠", "̸⊆" -> "⊈" (the
    relation with a combining long solidus where Unicode has no precomposed one)."""
    if NEGATION not in text:
        return text
    return re.sub(NEGATION + r"\s*(\S)", lambda m: unicodedata.normalize("NFC", m.group(1) + NEGATION), text)


def compose_symbols(text: str) -> str:
    """The pieces of a composed symbol set in one math font as the symbol: "−−→" -> "⟶",
    "⇐⇒" -> "⟺" (two relation pieces never stand side by side unspaced in TeX math unless
    \\joinrel overlapped them). Pieces in two fonts (CMR's =, CMSY's ⇒) are joined where they
    overlap on the page (`PageClassifier` line runs)."""
    out = ""
    for c in text:
        out = out[:-1] + COMPOSED[(out[-1], c)] if out and (out[-1], c) in COMPOSED else out + c
    return out


# Long arrows (\longrightarrow, \implies, \iff, mhchem's and \xrightarrow's stretched arrows). No
# Slides face has them at TeX's length: its fallback draws ⟶ about 0.75 em long where TeX's is
# 1.64 em and mhchem's 2-3.3 em, so as one glyph the arrow came out short and tight, and an
# \xrightarrow's labels printed over the formula (r1_sci_v3 s3, r1_math_v3 s6).
# (and a hooked one: TeX's \hookrightarrow is a hook and a whole arrow, 1.4 em; Slides' ↪ half
# that, the formula around it closed up, real_beamer-derived-cat s9)
LONG_ARROWS = set("⟶⟵⟷⟹⟸⟺⟼↪↩")


def long_arrow_groups(spans: list["Span"]) -> list[list["Span"]]:
    """The spans of each long arrow among `spans`: a span whose pieces compose one (CMSY's
    "−−→", "⇐⇒") or that is one (unicode-math's ⟶), and pieces in two fonts overlapped into one
    (CMR's = kerned under CMSY's ⇒: \\implies)."""
    spans = sorted((s for s in spans if s.text.strip()), key=lambda s: s.rect.x0)
    groups = [[s] for s in spans if LONG_ARROWS & set(compose_symbols(s.text))]
    for a, b in zip(spans, spans[1:]):
        if b.rect.x0 < a.rect.x1 - 0.2 and a.rect.x0 < b.rect.x1 and \
                LONG_ARROWS & set(compose_symbols(a.text.strip()[-1:] + b.text.strip()[:1])):
            groups.append([a, b])
    merged: list[list[Span]] = []
    for g in groups:
        into = next((m for m in merged if any(s in m for s in g)), None)
        if into is None:
            merged.append(list(g))
        else:
            into += [s for s in g if s not in into]
    return merged


def unmeasured_symbols(spans: list["Span"]) -> set[str]:
    """Symbols of math spans Slides was never seen to set in line with its text faces
    (`emit.SYMBOL_ADVANCE_EM`, tools/probe_symbols.py): a fallback face draws them at its own
    size and height (\\sqcup's ⊔ half as tall and raised, r1_math_v3 s6). A raised ring or
    asterisk is not one: it is written ° or * at the line's size (300 °C, r3_scripts_ruxe s4).
    Nor is an operator emit writes in a served math face of its own with a measured advance
    (`fonts.written_advance`: ⊤ ⊙ ⊗ ↦ ≡ of a TeX math font's run, fonts.OPERATOR_FACES), which
    keeps its height and axis near TeX's; a math font set in a Google face of its own (Fira
    Math) gets none, so its operators stay unmeasured."""
    from .emit import SYMBOL_ADVANCE_EM  # (emit imports this module)

    out: set[str] = set()
    for s in spans:
        if s.info.family != "math":
            continue
        for c in math_text(s.font, s.text)[0]:
            if not (c.isascii() or c.isalnum() or c.isspace() or c in SYMBOL_ADVANCE_EM or unicodedata.combining(c)
                    or c in "◦∘∗°" or written_advance(c, s.font) is not None):
                out.add(c)
    return out


def math_pieces(font: str, text: str) -> list[tuple[str, bool]]:
    """Unicode text of a span set in a math font, as pieces with their italic flag. A TeX math
    italic font (CMMI, Latin Modern's LMMathItalic, newtx's NewTXMI...) makes the span italic
    where it has letters; an OpenType math font's span mixes italic letters (𝑥, 𝜆: plain
    letters set italic) with upright operators and digits, piece by piece."""
    key = re.sub(r"[^A-Z0-9]", "", font.split("+", 1)[-1].upper())
    text = compose_symbols(negate(text))
    if key.startswith(DOUBLE_STRUCK_FONTS):  # \mathbb
        return [("".join(DOUBLE_STRUCK.get(c, chr(0x1D538 + ord(c) - 65) if "A" <= c <= "Z" else c)
                         for c in text), False)]
    if key.startswith(STIX_CALLIGRAPHIC_FONTS):  # STIX 1.x's \mathcal
        text = "".join(stix_calligraphic(c) for c in text)
    elif key.startswith(SCRIPT_FONTS):  # \mathcal, \mathscr
        text = "".join(SCRIPT.get(c, chr(0x1D49C + ord(c) - 65)) if "A" <= c <= "Z" else c for c in text)
    elif key.startswith(FRAKTUR_FONTS):  # \mathfrak
        text = "".join(FRAKTUR.get(c, chr(0x1D504 + ord(c) - 65)) if "A" <= c <= "Z" else
                       chr(0x1D51E + ord(c) - 97) if "a" <= c <= "z" else c for c in text)
    text = "".join(MATH_SUBSTITUTES.get(c, c) for c in text)
    if MATH_ITALIC_RE.search(key):
        return [(text, any(c.isalpha() for c in text))]
    pieces: list[tuple[str, bool]] = []
    for c in text:
        italic = unicodedata.name(c, "").startswith(MATH_ITALIC_NAMES)
        if italic:  # 𝜆 -> λ, 𝜕 -> ∂, 𝜙 -> ϕ
            c = unicodedata.normalize("NFKC", c)
        if pieces and (pieces[-1][1] == italic or c.isspace() or unicodedata.combining(c)):
            pieces[-1] = (pieces[-1][0] + c, pieces[-1][1])
        elif pieces and not pieces[-1][0].strip():  # the span's leading space goes with its first piece
            pieces[-1] = (pieces[-1][0] + c, italic)
        else:
            pieces.append((c, italic))
    return pieces or [("", False)]


def math_text(font: str, text: str) -> tuple[str, bool]:
    """Unicode text and italic flag for a span set in a math font (italic: any of it is)."""
    pieces = math_pieces(font, text)
    return "".join(t for t, _ in pieces), any(i for _, i in pieces)


def math_family(line: "Line", par: "Paragraph | None") -> Literal["sans", "serif"]:
    """The text family math is shown in: the family most of the words around it are set in -
    on its line, else in its paragraph (None: none around it) - never a monospaced one (a
    formula after \\texttt{x} is not code), and serif when there are no words (TeX's math is
    Computer Modern's)."""
    around: list[list[Span]] = [l.content for l in par.lines] if par else []
    for spans in ([line.content], around):
        weight: Counter[str] = Counter()
        for s in (s for group in spans for s in group):
            if s.info.family in ("sans", "serif"):
                weight[s.info.family] += len(s.text.strip())
        if weight:
            return "sans" if weight.most_common(1)[0][0] == "sans" else "serif"
    return "serif"


FRACTION_SLASH = "⁄"


def reading_order(line: "Line") -> list[tuple[Span | str, Script | None]]:
    """The line's content spans in reading order - left to right, or right to left where that is
    how the line reads (`bidi.logical_spans`) - except that each simple fraction becomes
    numerator (superscript), fraction slash, denominator (subscript). The slash is the only
    string, and each span's script the one its fraction forces on it."""
    owner = {id(s): f for f in line.fractions for s in f[1] + f[2]}
    out: list[tuple[Span | str, Script | None]] = []
    emitted: set[int] = set()
    for s in bidi.logical_spans(line.content):
        f = owner.get(id(s))
        if f is None:
            out.append((s, None))
        elif id(f) not in emitted:
            emitted.add(id(f))
            out.extend((x, "super") for x in f[1])
            out.append((FRACTION_SLASH, None))
            out.extend((x, "sub") for x in f[2])
    return out


def gap_between(a: "Span", b: "Span") -> float:
    """The room between two neighbours on a line, whichever of them the page draws first: on a
    right-to-left line the next span stands to the *left* of the one before it. Two spans read
    one after the other on such a line need not stand side by side (a formula's first number
    and the full stop after it, at the line's left end): the room between them is the word space
    read between them, or none (`PageClassifier.read_lines`)."""
    if a.reading and b.reading and a.reading[0] == b.reading[0] and b.reading[1] == a.reading[1] + 1:
        return b.reading[3]
    return max(b.rect.x0 - a.rect.x1, a.rect.x0 - b.rect.x1)


_FAMILIES: dict[str, Family] = {"sans": "sans", "serif": "serif", "mono": "mono", "math": "math", "icon": "icon"}


def family_of(s: Span) -> Family:
    """A span's font family (`FontInfo.family`, said as a string) as deck.json says it."""
    return _FAMILIES[s.info.family]


def look(r: Run) -> tuple[object, ...]:
    """A run's style, every key but its text: two runs of one look are one run (`span_runs`,
    `PageClassifier.runs`). A decoration a run does not say is None."""
    return (r["font"], r["family"], r["size"], r["bold"], r["italic"], r["smallcaps"], r["color"], r["link"],
            r["script"], r.get("underline"), r.get("strike"), r.get("highlight"), r.get("pitch"))


def span_runs(spans: list[Span]) -> list[Run]:
    """Runs for a short piece of text given as spans left to right (cells, node labels), put into
    reading order first. Simple math works as in text lines: symbols from math fonts,
    sub/superscripts."""
    runs: list[Run] = []
    if not spans:
        return runs
    main = max(spans, key=lambda s: s.size)
    base_family: Family = next((family_of(s) for s in spans if s.info.family not in ("math", "icon")), "sans")
    spans = list(bidi.logical_spans(spans))
    lead = bidi.lead_mark(spans)

    def over(a: Span, b: Span) -> bool:
        return b.rect.x0 < a.rect.x1 - 0.2 and a.rect.x0 < b.rect.x1 - 0.2
    for i in range(len(spans) - 1):  # (an accent reaching left of its letter follows it, as in Line)
        a, b = spans[i], spans[i + 1]
        if a.text.strip() in ACCENTS and b.text.strip() not in ACCENTS and \
                min(a.rect.x1, b.rect.x1) - max(a.rect.x0, b.rect.x0) > 0.5 * a.rect.w:
            spans[i], spans[i + 1] = b, a
    accent = ""
    for i, s in enumerate(spans):
        text = s.text
        if accent:  # (carried from the span before: see below)
            # (`pad`: this was `lead` too, the direction mark below, which then crashed or was lost)
            pad = len(text) - len(text.lstrip())
            if text[pad:pad + 1].isalpha():
                text = text[:pad] + with_accent(text[pad], accent) + text[pad + 1:]
            accent = ""
        body = text.rstrip()
        if len(body) >= 2 and body[-1] in ACCENTS and i + 1 < len(spans) and over(s, spans[i + 1]) and \
                spans[i + 1].text.strip()[:1].isalpha():
            # "(ˆ" then "β": the accent read with the text before its letter (r1_econ_v3 s7)
            text, accent = body[:-1] + text[len(body):], ACCENTS[body[-1]]
        if i and runs and text.strip() in ACCENTS and over(spans[i - 1], s) and runs[-1]["text"].strip():
            # An accent over the letter before it (a table header's \hat\beta, \bar y: the accent
            # a span of the text face of its own): the accented letter, not the letter and a
            # spacing accent beside it ("βˆ", "y¯", r1_econ_v4 s2).
            tail = runs[-1]["text"].rstrip()
            runs[-1]["text"] = tail[:-1] + with_accent(tail[-1], ACCENTS[text.strip()]) + runs[-1]["text"][len(tail):]
            continue
        if i and gap_between(spans[i - 1], s) > 0.15 * s.size and not text.startswith(" "):
            if runs and not runs[-1]["script"] and s.info.family == "mono" and spans[i - 1].info.family != "mono" \
                    and runs[-1]["family"] != "mono" and not runs[-1]["text"].endswith(" "):
                runs[-1]["text"] += " "  # the word space before \texttt is the prose's, not a monospaced one
            else:
                text = " " + text
        family, italic = family_of(s), s.info.italic
        pieces = [(text, italic)]
        if family == "math":
            family = base_family
            pieces = math_pieces(s.font, text)
        # (the largest span stands for the line)
        script = script_of(s, main) or \
            script_in_script(s, spans[i - 1] if i else None, runs[-1]["script"] if runs else None, main)
        size = prime_size(text, script, runs[-1] if runs else None, script_size(s, main)) if script else s.size
        if script == "super" and unscripted_mark(text):
            pieces, script, size = [(raised_mark(text), False)], None, main.size
        for text, italic in pieces:
            run: Run = {"text": text, "font": s.font, "family": family, "size": round(size, 2),
                        "bold": s.info.bold, "italic": italic, "smallcaps": s.info.smallcaps, "color": s.color,
                        "link": s.link, "script": script, "underline": s.underline, "strike": s.strike,
                        "highlight": s.highlight}
            if runs and look(runs[-1]) == look(run):
                runs[-1]["text"] += text
            else:
                runs.append(run)
    prose_spaces(runs)
    thick_spaces(runs)
    runs = [r for r in runs if r["text"]]
    if lead and runs:  # (a right-to-left cell starting with a Latin word says which way it reads)
        runs[0]["text"] = lead + runs[0]["text"]
    return runs


# An inline formula no wider than this share of its paragraph's widest line is set with no-break
# spaces inside it (formula_groups): TeX kept it on one line, and Slides, whose substitute runs a
# little narrower or wider, broke 'W_q = C/(cμ' from '− λ).' (r2_fonts_segoe s3). A longer one
# keeps its spaces, or Slides would have to cut it inside a word.
FORMULA_GLUE_SHARE = 0.5
NBSP = " "


# A letter of a formula set in a text face (beamer's sans math: CMSSI letters, \mathbf's CMSSBX
# vectors) is a short word touching a script: its nucleus (W_{[t]}, \mathbf{k}_t) or the letter
# after a script's end (T_{[t]}K). No longer than this many letters, no closer than a word space.
NUCLEUS_LETTERS = 3
NUCLEUS_GAP_EM = 0.12


@dataclass(frozen=True, kw_only=True)
class FormulaSpan:
    """A content span of a line as `formula_groups` reads it."""
    span: Span
    formulaic: bool  # a formula's span
    anchor: bool     # says a formula is one: set in a math font, or a script
    script: bool     # raised or lowered: a script, or a fraction's part


def formula_spans(line: "Line") -> list[FormulaSpan]:
    """The line's content spans in reading order, read for formulas. A formula's span is set in a
    math font or is a script (a smaller span raised or lowered, `script_of`, or a fraction's part) -
    both anchors -, holds no letter (CMR's '=', '(', digits), or is a nucleus: a short word touching
    a script on either side (`NUCLEUS_LETTERS`, `NUCLEUS_GAP_EM`). Beamer sets math in its sans text
    faces (CMSSI8's subscript t, CMSSBX10's bold W, CMSS8's brackets), none of them a math font:
    such a formula was no formula, its relations kept breakable word spaces (0.19 em in Lato
    against TeX's 0.278: 'W_[t] = T_[t]K_[t]', real_linear-attention-a s46; 'β_t = 1', s30)."""
    spans: list[Span] = []
    scripts: set[int] = set()
    for s, forced in reading_order(line):
        if isinstance(s, Span) and s.text.strip() and s.info.family != "icon":
            spans.append(s)
            if forced is not None or script_of(s, line) is not None:
                scripts.add(id(s))

    def nucleus(k: int) -> bool:
        word = spans[k].text.strip()
        if any(c.isspace() for c in word) or sum(c.isalpha() for c in word) > NUCLEUS_LETTERS:
            return False
        near = [spans[j] for j in (k - 1, k + 1) if 0 <= j < len(spans)]
        return any(id(o) in scripts and gap_between(o, spans[k]) <= NUCLEUS_GAP_EM * line.size for o in near)
    held = {id(s) for h in line.holes for s in h}
    out: list[FormulaSpan] = []
    for k, s in enumerate(spans):
        anchor = s.info.family == "math" or id(s) in scripts
        formulaic = id(s) not in held and (anchor or not any(c.isalpha() for c in s.text) or nucleus(k))
        out.append(FormulaSpan(span=s, formulaic=formulaic, anchor=anchor, script=id(s) in scripts))
    return out


# Where TeX may break an inline formula: after a relation or a binary operator at its own level.
BREAKS_AFTER = frozenset("=<>≤≥≠≈≡∼≃≅∝∈∉∋⊂⊃⊆⊇⊊⊋≺≻≪≫⊢⊨→←↔⇒⇐⇔↦⟶⟵⟷⟹⟸⟺⟼↪↩+−×·±∓∪∩∧∨⊕⊗⊙∘")


def formula_groups(line: "Line", measure: float) -> dict[int, int]:
    """The line's short inline formulas, as {id(span): formula}: runs of neighbouring spans in
    reading order that are a formula's (`formula_spans`), at least one of them an anchor, less than
    a \\quad apart, none in a hole, the whole no wider than FORMULA_GLUE_SHARE of `measure`. The
    spaces between and inside their spans are written as no-break spaces (PageClassifier.runs),
    and those beside a relation as thick spaces (`thick_spaces`). A longer formula is glued between
    the places TeX may break it (`BREAKS_AFTER`, not inside a script), each piece no wider than
    that share: Slides may break it where TeX could, and its relations keep their thick spaces
    before them ('S_t = S_{t-1} − β_t(...)', real_linear-attention-a s35)."""
    groups: list[list[FormulaSpan]] = []
    cur: list[FormulaSpan] = []
    for f in formula_spans(line):
        if f.formulaic and cur and f.span.rect.x0 - cur[-1].span.rect.x1 < 0.9 * line.size:
            cur.append(f)
            continue
        if cur:
            groups.append(cur)
        cur = [f] if f.formulaic else []
    if cur:
        groups.append(cur)

    def width(g: list[FormulaSpan]) -> float:
        return max(f.span.rect.x1 for f in g) - min(f.span.rect.x0 for f in g)

    def short(g: list[FormulaSpan]) -> bool:
        return bool(g) and width(g) <= FORMULA_GLUE_SHARE * measure
    pieces: list[list[FormulaSpan]] = []
    for g in groups:
        if not any(f.anchor for f in g):
            continue
        if short(g):
            pieces.append(g)
            continue
        cut: list[list[FormulaSpan]] = [[]]
        for f in g:
            cut[-1].append(f)
            if not f.script and f.span.text.rstrip()[-1:] in BREAKS_AFTER:
                cut.append([])
        for piece in cut:
            if short(piece):
                pieces.append(piece)
                continue
            # A piece TeX could not break that is still too long ('a_1, a_2, ..., a_n' across its
            # line): only its runs of math-font and letterless spans hold together.
            runs: list[list[FormulaSpan]] = [[]]
            for f in piece:
                if f.formulaic and (f.span.info.family == "math" or not any(c.isalpha() for c in f.span.text)):
                    runs[-1].append(f)
                elif runs[-1]:
                    runs.append([])
            pieces += [r for r in runs if any(f.span.info.family == "math" for f in r)]
    out = {}
    for i, p in enumerate(pieces):
        if short(p):
            out.update((id(f.span), i) for f in p)
    return out


def glued(text: str, lead: bool, trail: bool) -> str:
    """A formula's text with its spaces no-break: those between its characters, with `lead` its
    leading ones (the space between it and the formula's span or piece before) and with `trail`
    its trailing ones (a piece the formula's next piece follows)."""
    text = re.sub(r"(?<=\S) +(?=\S)", lambda m: NBSP * len(m.group()), text)
    if lead:
        body = text.lstrip(" ")
        text = NBSP * (len(text) - len(body)) + body
    if trail:
        body = text.rstrip(" ")
        text = body + NBSP * (len(text) - len(body))
    return text


# TeX's thick space beside a relation (\thickmuskip, 5/18 em). Slides' no-break space in Lato is
# 0.194 em; its punctuation space U+2008 is 0.278 em, draws nothing, breaks no line and keeps the
# line pitch (tools/probe_math_glyphs.py). Not in PT Serif (0.250 against a 0.239 no-break space)
# nor anywhere else measured; U+205F, Unicode's medium math space, is 0 em in Lato.
THICK_SPACE = "\u2008"
RELATIONS = frozenset("=<>≤≥≠≈≡∼≃≅∝∈∉∋⊂⊃⊆⊇⊊⊋≺≻≪≫⊢⊨→←↔⇒⇐⇔↦⟶⟵⟷⟹⟸⟺⟼↪↩")

# A word space TeX set wider than its line's others: after a sentence's end (\nonfrenchspacing's
# extra space), after a sub- or superscript (\scriptspace) or a formula's italic letter. Lato draws
# every space 0.192 em against CM's 0.333 (its wider letters make a sentence up), so such a gap
# came out under half the PDF's and the words beside it ran together ('S_t as a', 0.43 em in the
# PDF, real_linear-attention-a s33; 'Questions?  Comments?', 0.42 em, real_ansible-meetup-201-beamer
# s26). It is written as a thick space before the word space (`widened`: 0.278 + 0.192 em): Slides
# draws nothing for it, breaks at no U+2008 but still after the space, so the line breaks where
# it did. No narrower than WIDE_GAP_EM, and WIDE_GAP_EXCESS_EM wider than the line's own spaces.
WIDE_GAP_EM = 0.4
WIDE_GAP_EXCESS_EM = 0.07
TEX_WORD_SPACE_EM = 0.333  # CM's word space: the measure of a line of too few word gaps
WORD_GAP_MIN_EM = 0.15     # a narrower gap is no word space (as in PageClassifier.runs)
# What a thick space adds to its line in Slides (Lato's U+2008), against TeX's ~0.1 em more than a
# word space: a sentence keeps its calibrated width only to there, so a line gains it only with
# room before its paragraph's widest line (or centred), WIDE_ROOM_EM besides. Written at a block
# body's last colon, its line 3 pt from the page's edge, the box ran 9 pt past the slide
# (27_text_fit p8).
THICK_SPACE_EM = 0.278
WIDE_ROOM_EM = 1.0


def word_gap(gaps: list[float]) -> float:
    """A line's own word space (em): the median of its word gaps `gaps` (em, between neighbouring
    words), TeX's on a line of fewer than three. (Not of a line TeX stretched, a justified
    paragraph's but its last: Slides stretches its spaces too, and TeX's stretch after a comma or a
    full stop is no wider natural space - 'columns,  demonstra-' at 0.70 em among 0.63, 14_misc.)"""
    spaces = [g for g in gaps if g > WORD_GAP_MIN_EM]
    return statistics.median(spaces) if len(spaces) >= 3 else TEX_WORD_SPACE_EM


def wide_gap(gap: float, word: float) -> bool:
    """`gap` (em) is a word space wider than the line's own `word_gap`: a sentence's end, a space
    after a script or after a formula's italic letter, not a \\quad (an em space's)."""
    return gap >= max(WIDE_GAP_EM, word + WIDE_GAP_EXCESS_EM)


SENTENCE_END = re.compile(r"[.?!:][\"'”’)\]»]*$")


def widens_after(s: Span, script: bool) -> bool:
    """TeX sets a wider space after `s` - a sentence's end or a colon (space factor 2000 and up:
    \\nonfrenchspacing's extra space), a script (`script`: \\scriptspace) or a formula's letter
    (italic correction): only there is a wide gap the PDF's natural space. Elsewhere it is a line
    TeX stretched (a justified line not read as one, a column of Cyrillic prose), a \\hfill or a
    font whose own space is wider than CM's."""
    word = s.text.strip()
    return script or bool(SENTENCE_END.search(word)) or s.info.family == "math" or \
        (s.info.italic and len(word) == 1 and word.isalpha())


def widened(s: Span) -> str:
    """The separator a wide gap is written as in `s`'s run: a thick space and the word space where
    Slides sets it in Lato (a sans run in no Google font of the PDF's own: `thick_spaces`), else
    the word space (emit measures every U+2008 as Lato's)."""
    return THICK_SPACE + " " if s.info.family == "sans" and google_font(s.font) is None else " "


def thick_spaces(runs: list[Run]) -> None:
    """The no-break space beside a relation (" = " in a formula: `glued`) as THICK_SPACE where Slides
    sets it in Lato: a run of the sans family in no Google font of the PDF's own, neither a script
    (TeX puts no space around a relation in one) nor a hole. A breakable space stays one: TeX may
    break a line after a relation, and Slides breaks at no U+2008."""
    owner = [k for k, r in enumerate(runs) for _ in r["text"]]
    text = "".join(r["text"] for r in runs)
    at: set[int] = set()
    for i, c in enumerate(text):
        r = runs[owner[i]]
        if c != NBSP or r["script"] or r.get("hole") or r["family"] != "sans" or google_font(r["font"]):
            continue
        if any(0 <= j < len(text) and text[j] in RELATIONS and not runs[owner[j]]["script"] for j in (i - 1, i + 1)):
            at.add(i)
    i = 0
    for r in runs:
        n = len(r["text"])
        if any(i <= k < i + n for k in at):
            r["text"] = "".join(THICK_SPACE if i + k in at else c for k, c in enumerate(r["text"]))
        i += n


# French typography's spaces before ; : ! ? » and after «: babel's and polyglossia's \, or
# nobreak space, an author's ~ (hunt european-7, fr1.pdf 'son\,!', 'ResNet\,;', '«~Transformers~»').
# TeX breaks no line there; written as plain spaces, Slides may end a line on « or open one on ».
FRENCH_BEFORE = frozenset(";:!?»")
FRENCH_AFTER = "«"
FRENCH_CLOSERS = frozenset(";:!?».,)…”’")  # (what may follow a closing mark: '?!', '».')


def french_spaces(runs: list[Run], joins: set[int]) -> None:
    """Each space of the runs' joined text before a mark of FRENCH_BEFORE that closes its word
    (the text ends, a space follows, or another closing mark: '?!', '».' - never 'b != c', 'a :=
    b', '??' of an undefined \\ref) or after FRENCH_AFTER, between prose of one font (no formula
    hole, script, math or code run on either side; beamer's sans math, 'f : A → B', is an
    italic letter beside an upright colon), as a no-break space, as thin_span's digit groups
    are. `joins`: where in that text a PDF line ends (the space there, or just before it, is
    where TeX broke the line, which stays a break)."""
    owner = [k for k, r in enumerate(runs) for _ in r["text"]]
    text = "".join(r["text"] for r in runs)

    def prose(i: int) -> bool:
        r = runs[owner[i]]
        return not r["script"] and not r.get("hole") and r["family"] not in ("math", "mono")

    def one_font(i: int) -> bool:  # (the characters either side of the space at i)
        return prose(i - 1) and prose(i + 1) and runs[owner[i - 1]]["font"] == runs[owner[i + 1]]["font"]
    at: set[int] = set()
    for i in range(1, len(text) - 1):
        if text[i] != " " or i in joins or i + 1 in joins or not prose(i):
            continue
        before, after, then = text[i - 1], text[i + 1], text[i + 2:i + 3]
        closes = not then.strip() or then in FRENCH_CLOSERS and then != after
        if after in FRENCH_BEFORE and before.strip() and closes and one_font(i):
            at.add(i)
        elif before == FRENCH_AFTER and after.strip() and one_font(i):
            at.add(i)
    i = 0
    for r in runs:
        n = len(r["text"])
        if any(i <= k < i + n for k in at):
            r["text"] = "".join(NBSP if i + k in at else c for k, c in enumerate(r["text"]))
        i += n


def prose_spaces(runs: list[Run]) -> None:
    """A word space at the edge of inline code belongs to the surrounding text: in a monospaced
    font it would be twice as wide. (In a table cell too: the span ' __exit__' comes with its
    space, 'paired with  __exit__', r2_code_v4 s5.)"""
    for a, b in zip(runs, runs[1:]):
        if b["family"] == "mono" and a["family"] != "mono" and b["text"].startswith(" ") and not a["script"]:
            if not a["text"].endswith(" "):
                a["text"] += " "
            b["text"] = b["text"][1:]
        elif a["family"] == "mono" and b["family"] != "mono" and a["text"].endswith(" ") and not b["script"]:
            a["text"] = a["text"][:-1]
            if not b["text"].startswith(" "):
                b["text"] = " " + b["text"]


def cell_runs(lines: list[list[Span]]) -> tuple[list[Run], list[int]]:
    """Runs of a table cell given as its lines of spans (a paragraph column wraps): one paragraph,
    the lines joined by a space, or by nothing where TeX hyphenated a word at the line's end.
    And where in the runs' text each line after the first starts."""
    runs: list[Run] = []
    starts: list[int] = []
    for spans in lines:
        more = span_runs(spans)
        if runs and more:
            tail, head = runs[-1]["text"], more[0]["text"].lstrip()
            match line_end(tail, head):
                case "hyphenation":
                    runs[-1] = with_text(runs[-1], tail.rstrip()[:-1])
                    more[0] = with_text(more[0], head)
                case "compound":
                    runs[-1] = with_text(runs[-1], tail.rstrip())
                    more[0] = with_text(more[0], head)
                case "space":
                    more[0] = with_text(more[0], " " + head)
                case unreachable:
                    assert_never(unreachable)
            starts.append(sum(len(r["text"]) for r in runs) + len(more[0]["text"]) - len(head))
            if look(runs[-1]) == look(more[0]):
                runs[-1] = with_text(runs[-1], runs[-1]["text"] + more[0]["text"])
                more = more[1:]
        runs += more
    return runs, starts


def with_text(r: Run, text: str) -> Run:
    """A copy of a run with other text."""
    return {**r, "text": text}


def label_of(spans: list[Span]) -> Label | None:
    """Where and how a list number is drawn, to write it as literal text if Slides can't number it."""
    if not spans:
        return None
    s = min(spans, key=lambda s: s.rect.x0)
    return {"x0": round(s.rect.x0, 2), "baseline": round(s.baseline, 2), "font": s.font, "family": family_of(s),
            "size": round(s.size, 2), "bold": s.info.bold, "italic": s.info.italic, "color": s.color}


class BulletLook(TypedDict, total=False):
    """`bullet_shape`'s answer: both keys, or none for a mark with no Slides glyph. A shape
    bullet takes them as they are (`**look`)."""
    shape: BulletShape
    color: str


def bullet_shape(d: RawDrawing | None) -> BulletLook:
    """Shape and colour of a bullet drawn as a path (emit picks the Slides glyph): a filled
    rectangle is a square, curves are a disc (a circle when only stroked), three corners a
    triangle. A filled mark outlined in another colour (a legend's swatch) has no Slides glyph:
    none (it becomes a picture beside its text, r3_charts_v1 s9)."""
    if not d:
        return {}
    fill = d["fill"] if d["type"] in ("f", "fs") else None
    stroke = d["stroke"]
    if fill and d["type"] == "fs" and stroke and stroke != fill and \
            (d["width"] or 0.0) >= OUTLINE_MIN and d["stroke_opacity"] > 0.5:
        return {}
    ops = set(d["items"])
    # (a drawing of more than 20 pieces has no path: it crashed here, and its page became a picture)
    points = {(round(x, 1), round(y, 1)) for _, pts in d["path"] or [] for x, y in pts}
    shape: BulletShape
    if ops <= {"r", "e", "q", "u"}:
        shape = "square" if fill else "open_square"
    elif "c" in ops:
        shape = "disc" if fill else "circle"
    elif ops == {"l"} and len(points) == 3:
        shape = "triangle"
    else:
        return {}
    return {"shape": shape, "color": fill or stroke or "#000000"}


WORD_RE = re.compile(r"[^\W\d_]{2,}")


def prose_share(spans: list[Span]) -> float:
    """Share of the characters that are words of prose: runs of two or more letters in a text
    face, operator names (\\min, \\log) not counted. A display formula has few (a \\text{for all},
    "eigenvalues of" in a set), a line of prose with formulas in it mostly these."""
    total = sum(len(s.text.replace(" ", "")) for s in spans)
    # (letters of a word may come as spans of their own: right-to-left text, letterspacing - but
    # not a script on its letter: beamer's sans math sets "S_t", "k_j" as a CMSSBX letter and a
    # CMSSI8 one touching it, and a display of vectors read as words of prose, its picture split
    # into native letters and holes, real_linear-attention-a s42; nor two scripts of one size
    # stacked on a symbol, `stacked`: \sum_{i=1}^n's "n" 1.03 em over its "i", both CMSSI8, read
    # as the word "ni", and an item "tr(A) = ∑ⁿᵢ₌₁ λᵢ" as 0.15 prose)
    text, prev = "", None
    for s in sorted(spans, key=lambda s: s.rect.x0):
        if s.info.family in ("math", "icon"):
            text += " "
        else:
            joined = prev is not None and s.rect.x0 - prev.rect.x1 <= 0.1 * s.size and not scripted(prev, s) \
                and not stacked(prev, s)
            text += ("" if joined else " ") + s.text
        prev = s
    # (a name right before its parenthesis is a function's, \operatorname{SSIM}(I_t, ...))
    words = sum(len(m.group()) for m in WORD_RE.finditer(text)
                if m.group() not in OPERATOR_NAMES and text[m.end():m.end() + 1] != "(")
    return words / total if total else 0.0


def missing_glyph_word(s: Span) -> bool:
    """`s` is a word of a joining script (Arabic: `pdf.api.joins`) in a text face, one glyph of
    which its font lacks: LuaTeX draws that character as the font's .notdef and writes U+FFFD
    for it. Noto Kufi Arabic has no '.', so "400 مليون شخص." read "شخص�" - a word still, its
    tofu no formula: as a formula piece it left the line one word, a display, and the whole
    17-word sentence went into one picture (k_rtl/k1l). An icon's or a math font's U+FFFD, or one
    among Latin or CJK letters, is not this."""
    t = s.text.strip()
    letters = t.replace("�", "")
    return t.count("�") == 1 and s.info.family not in ("math", "icon") and not extension_font(s.font) \
        and sum(ch.isalpha() for ch in letters) >= 2 and all(joins(ord(ch)) for ch in letters)


# Two-letter words of prose. Beamer's sans math shares CMSSI10 with an italic theorem's prose (CM
# serif's CMTI with it likewise), so "is", "as", "we" there look like a product of two math letters:
# "as we" ran into the formula before it and "If Z is binary," read 0.43 mathy, a display.
SHORT_WORDS = frozenset((
    "am", "an", "as", "at", "be", "by", "do", "go", "he", "if", "in", "is", "it", "me", "my", "no", "of", "on",
    "or", "so", "to", "up", "us", "we",
))
ITALIC_WORD_GAP_EM = 0.25  # of the span's size: a word space on its side (a math product has none)


def italic_word(s: Span, spans: list[Span]) -> bool:
    """`s`, an italic span of two letters among a line's `spans`, is a word of prose, not two math
    letters: a SHORT_WORDS word ("If" may open a sentence), with a word space or the line's edge on
    each side and no operator there, in a face the line sets words of three letters or more in
    (the italic prose of a theorem's statement). `$ab$`, `$xy$` are no words; nor "at" in
    `$x = at$` (a relation beside it) or in `$at^2$` (its script touches it); in an upright line
    of prose the italic face holds math letters only."""
    t = s.text.strip()
    if not (s.info.italic and len(t) == 2 and t.lower() in SHORT_WORDS and t[1:].islower()):
        return False
    if not any(o is not s and o.font == s.font and any(sum(ch.islower() for ch in w) >= 3 for w in o.text.split())
               for o in spans):
        return False
    before = [o for o in spans if o is not s and o.text.strip() and o.rect.x1 <= s.rect.x0 + 0.5]
    after = [o for o in spans if o is not s and o.text.strip() and o.rect.x0 >= s.rect.x1 - 0.5]
    if any(o is not s and o.text.strip() and o not in before and o not in after for o in spans):
        return False  # something set over or under it
    gap = ITALIC_WORD_GAP_EM * s.size
    if before:
        left = max(before, key=lambda o: o.rect.x1)
        if left.text.strip()[-1] in MATH_OPERATORS or \
                not (s.rect.x0 - left.rect.x1 >= gap or s.text[:1].isspace() or left.text[-1:].isspace()):
            return False
    if after:
        right = min(after, key=lambda o: o.rect.x0)
        if right.text.strip()[0] in MATH_OPERATORS or \
                not (right.rect.x0 - s.rect.x1 >= gap or s.text[-1:].isspace() or right.text[:1].isspace()):
            return False
    return True


SCRIPT_SIZE = 0.85   # of its neighbour's size: a smaller glyph off its baseline is a script
SCRIPT_SHIFT = 0.1   # em of the larger glyph: how far off its baseline


def scripted(a: Span, b: Span) -> bool:
    """Whether one of two touching spans is a script of the other: smaller and set off the
    other's baseline (a word's letters, letterspaced or faked small caps, keep one baseline)."""
    small, big = (a, b) if a.size < b.size else (b, a)
    return small.size < SCRIPT_SIZE * big.size and abs(small.baseline - big.baseline) > SCRIPT_SHIFT * big.size


STACKED_EM = 0.3  # em of the larger glyph: glyphs whose baselines are this far apart are set one over the other


def stacked(a: Span, b: Span) -> bool:
    """Whether two touching spans are set one over the other, whatever their sizes: a
    superscript over a subscript (`prose_share`). A word's letters keep one baseline, a word in
    another size beside it nearly so (0.15 em: `scripted`)."""
    return abs(a.baseline - b.baseline) > STACKED_EM * max(a.size, b.size)


def math_content(line: "Line") -> list[Span]:
    """The spans math analysis looks at: a hanging label before a tab ("a)" on a ball) is not math."""
    if line.tab is None:
        return line.content
    return [s for s in line.content if s.rect.x0 >= line.tab.rect.x0 - 0.1]


# Relative glyph widths (Helvetica, per mille) to share a span's width out among its words.
_WIDTHS: dict[str, int] = dict(zip("abcdefghijklmnopqrstuvwxyz", (556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833,
                                                  556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500)))
_WIDTHS.update(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833,
                                                  722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611)))
_WIDTHS.update({" ": 278, ".": 278, ",": 278, ":": 278, ";": 278, "'": 191, "’": 222, "-": 333, "(": 333, ")": 333,
                "!": 278, "|": 260, "/": 278})


def cjk(ch: str) -> bool:
    """A character of Chinese or Japanese text (ideograph, kana, CJK or fullwidth punctuation):
    a line breaks between any two of them and joins with no space. (Korean breaks at spaces.)"""
    from .scripts import script_of
    return bool(ch) and script_of(ch) in ("han", "kana")


def hyphen_cut(word: str) -> int | None:
    """Where Slides may break inside `word`: just after its first hyphen that has a letter before
    it and no digit after it (UAX #14 LB25, as `text_layout.wrap` and `emit.first_break`)."""
    for i in range(1, len(word) - 1):
        if word[i] == "-" and not word[i + 1].isdigit():
            return i + 1
    return None


def text_weight(text: str) -> int:
    """`text`'s width in `_WIDTHS` units (an ideograph 1000, an unknown letter 556)."""
    return sum(1000 if cjk(c) else _WIDTHS.get(c, 556) for c in text)


# A Chinese or Japanese sentence's stop and commas: a line holding one is prose, never a label.
CJK_SENTENCE_MARKS = frozenset("。，、")


def full_width(text: str) -> int:
    """How many of `text`'s characters are full width (East Asian Width W or F: ideographs,
    kana, Hangul, fullwidth punctuation), each an em where a Latin letter is about half one."""
    return sum(unicodedata.east_asian_width(c) in ("W", "F") for c in text)


def label_columns(text: str) -> int:
    """`text`'s length without its spaces, a full-width character counting two: what a figure
    label's shortness is judged by. Counted as characters, twelve were a whole Chinese sentence
    of 12 em ('可以看出模型没有过拟合。' beside a plot went into its picture, and the legend lines
    above it, '训练集上的损失函数', with it), where twelve Latin letters are some 6 em."""
    return len(text.replace(" ", "")) + full_width(text.replace(" ", ""))


def cjk_sentence(text: str) -> bool:
    """Whether `text` holds a Chinese or Japanese sentence's stop or comma (。，、)."""
    return any(c in CJK_SENTENCE_MARKS for c in text)


# luatexja's JFMs (jfm-ujis, jfm-min) set a full-width character at zw = 0.962216 of the size
# asked for, and luatexja loads the face at zw: 11pt Japanese is a 10.497 bp span, its
# \baselineskip 11pt's (IPAex under metropolis, \scriptsize 7.669, \large 11.503).
JFM_ZW = 0.962216
# LaTeX's sizes, \tiny to \Huge of the 10, 11 and 12pt classes and beamer's larger ones, in bp.
TEX_SIZES = tuple(round(pt * 72 / 72.27, 3) for pt in (5, 6, 7, 8, 9, 10, 10.95, 12, 14.4, 17.28, 20.74, 24.88, 29.86))


def tex_size(size: float, text: str) -> float:
    """The size TeX set `text` of `size` at, its \\baselineskip's: Chinese or Japanese text
    luatexja's JFM scaled reports 0.962 of it (`JFM_ZW`), told by its size divided out being one
    of LaTeX's sizes and its own size none. A Japanese paragraph's 11pt lines at metropolis'
    15.58 pt pitch were 1.484 of their 10.497, past a wrapped line's 1.45 em: each line a
    paragraph of its own (m_ja_metro); 1.428 of 10.909. xeCJK sets text at the size asked for."""
    if cjk(text.strip()[:1]) and not tex_known(size) and tex_known(size / JFM_ZW):
        return size / JFM_ZW
    return size


def tex_known(size: float) -> bool:
    """Is `size` one of LaTeX's (`TEX_SIZES`), to 0.01 bp."""
    return any(abs(size - t) <= 0.01 for t in TEX_SIZES)


# What may not start a line in Chinese and Japanese (kinsoku shori; UAX #14's CL, CP, EX, IS
# and NS): closing brackets, stops and commas, small kana, the prolonged sound mark and the
# iteration marks. xeCJK and luatexja carry the character before one down with it.
NO_LINE_START = frozenset(
    ")]}）］｝〕〉》」』】〙〗〟’”｠»"  # CL, CP
    "!?！？‼⁇⁈⁉"  # EX
    ",.:;，．：；"  # IS
    "、。｡､・゠〜ー々〻ヽヾゝゞ"  # NS (、 and 。 are CL in UAX #14)
    "ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶㇰㇱㇲㇳㇴㇵㇶㇷㇸㇹㇺㇻㇼㇽㇾㇿ"
)
# What may not end one (UAX #14's OP): opening brackets, carried down to the next line's first
# character.
NO_LINE_END = frozenset("([{（［｛〔〈《「『【〘〖〝‘“｟«")


def kinsoku_unit(text: str) -> int:
    """How many of `text`'s first characters a Chinese or Japanese line cannot break inside:
    its opening brackets, the character after them and the characters that may not start a line
    after that ('下，' is one: the next line opened on it, and its 下 alone, 10.9 pt, seemed to
    fit where the line above ended 2.3 pt short of its measure; with its comma, 21.8 pt, it
    does not - the paragraph was cut in two there, m_kinsoku)."""
    i = 0
    while i < len(text) - 1 and text[i] in NO_LINE_END:
        i += 1
    i += 1
    while i < len(text) and text[i] in NO_LINE_START:
        i += 1
    return i


def first_word_width(span: Span, hyphens: bool) -> float:
    """Width of a span's first word: a span can hold one word or a whole line of them. In Chinese
    or Japanese a line can break after any character, so a word there is one character with
    what may not be parted from it (`kinsoku_unit`). With
    `hyphens`, the word ends after a hyphen inside it, where Slides may break a line
    (`hyphen_cut`)."""
    text = span.text.strip()
    if not text:
        return span.rect.w
    word = text.split()[0]
    cut = next((i for i, c in enumerate(word) if cjk(c)), None)
    if cut == 0:
        word = word[:kinsoku_unit(word)]
    elif cut is not None:
        word = word[:cut]  # up to the first ideograph
    elif hyphens:
        word = word[:hyphen_cut(word)]  # (None: the whole word)
    return span.rect.w * text_weight(word) / text_weight(text)


def line_word_width(line: "Line", hyphens: bool) -> float:
    """Width of a line's first word, across the spans it is set in: a small-caps word is its
    capital in one span and its small letters in the next ('G' + 'oldbach', r2_fonts_pazo s5),
    and the capital alone looked short enough to have ended the line above - the paragraph was
    cut in two there (V-fonts-8). With `hyphens`, up to where Slides may first break it
    (`first_word_width`): a text element's `wrap_limit`, which Slides is held under."""
    spans = line.content
    head = spans[0]
    x1 = head.rect.x0 + first_word_width(head, hyphens)
    for a, b in zip(spans, spans[1:]):
        if len(a.text.split()) != 1 or a.text != a.text.rstrip() or b.text[:1].isspace() or \
                b.rect.x0 - a.rect.x1 > 0.1 * line.size or cjk(a.text[-1:]) or \
                (hyphens and hyphen_cut(a.text.strip()) is not None):
            break
        x1 = b.rect.x0 + first_word_width(b, hyphens)
    return x1 - head.rect.x0


def line_break_width(line: "Line", above: list["Line"]) -> float:
    """Width of what `line` opens on up to where TeX could first have broken it: its first word
    (`line_word_width`), or an inline formula it opens on, whole to its next word space. TeX
    breaks a formula only after a relation or a binary operator (`BREAKS_AFTER`), at a penalty
    (\\relpenalty 500, \\binoppenalty 700) a ragged line never pays while a word space breaks
    free: an item's second line opening on '∆W = BA' was measured by '∆W' alone (19.4 pt of
    its 50.2), seemed to fit after 'trains only' and cut the item in two (talks r_mathwrap).
    The glue around a sign is crossed when the span on its other side is a formula's (`mathy`):
    an arrow between words set in text ('Input → Output') stands between word spaces. So is a
    formula's room narrower than a word space (`formula_joins`, `formula_whole`), and a word
    space TeX ties (`tied`): 'g(x) = ∇F(x; ξ)' was measured by its 'g' (5.45 pt of 77.1),
    'p.~407).' by its 'p.' (8.57 pt of 35.6); each seemed to fit after the line above, and its
    paragraph was cut in two there (academic hunt r_eqwrap, r_enumwrap3). `above`: the lines of
    the text before it, which say whether an initial opening it is a name's (`names_by_initials`).
    A quantity's span whose spaces are thin (`thin_span`: siunitx's \\, kerns) is whole too,
    wherever on the line it stands: '(2×\\SI{150}{bp}),' was measured to the thin space in
    '150 bp),' (34.7 pt of its 54.5), seemed to fit after 'MiSeq' and cut the block's paragraph
    in two (talks2 r_block)."""
    spans = line.content
    head = spans[0]
    split = spaces_split(line)
    names = names_by_initials(line, above)
    lines = above + [line]

    def whole(s: Span) -> bool:
        return formula_whole(s, split) or thin_span(s, line, lines)

    x1 = head.rect.x0 + unit_width(head, whole(head))
    word_space = word_gap([gap_between(a, b) / line.size for a, b in zip(spans, spans[1:])])
    for a, b in zip(spans, spans[1:]):
        if not (len(a.text.split()) == 1 or whole(a)) or cjk(a.text[-1:]):
            break  # (the unit ended inside `a`)
        gap = b.rect.x0 - a.rect.x1
        kept = a.text != a.text.rstrip() or b.text[:1].isspace()  # (a space extract kept in a span)
        word = not kept and gap <= 0.1 * line.size
        sign = a.text.strip()[-1:] in BREAKS_AFTER and mathy(b) or b.text.strip()[:1] in BREAKS_AFTER and mathy(a)
        if not (word or sign and gap < 0.9 * line.size or formula_joins(a, b, line, split)
                or not kept and tied(a, b, gap / line.size, word_space, names)):
            break
        x1 = b.rect.x0 + unit_width(b, whole(b))
    return x1 - head.rect.x0


def unit_width(s: Span, whole: bool) -> float:
    """How far into `s` the unit `line_break_width` measures reaches: the whole of a span holding
    no word space (`whole`: a formula's, `formula_whole`, or a quantity's, `thin_span`), else its
    first word."""
    return s.rect.w if whole else first_word_width(s, False)


def spaces_split(line: "Line") -> bool:
    """Are the line's word spaces as wide as extract's word gap (`extract.WORD_GAP`, 0.3 em), so
    that each of its text spans holds one word? Then a space extract kept in a span - a gap of
    JOIN_GAP to WORD_GAP, 0.15 to 0.3 em - is narrower than the line's word spaces: a math space
    (the thin space after a formula's ';', 0.167 em) or a kern, where TeX does not break. On a
    line whose words are joined in spans (Libertine's 0.25 em spaces, a shrunk line) a kept
    space may be a word space."""
    return all(len(s.text.split()) <= 1 for s in line.content
               if s.info.family not in ("math", "mono") and any(c.isalpha() for c in s.text))


def formula_whole(s: Span, split: bool) -> bool:
    """Does `s`, a formula's span (`mathy`, not code) of several pieces, hold no word space: each
    of its spaces beside a sign (') =', a relation's thick space) or narrower than the line's word
    spaces (`split`, `spaces_split`)?"""
    text = s.text.strip()
    if " " not in text or not mathy(s) or s.info.family == "mono":
        return False
    return split or all(text[i - 1] in BREAKS_AFTER or text[i + 1] in BREAKS_AFTER
                        for i, c in enumerate(text) if c == " " and text[i + 1] != " ")


def formula_joins(a: Span, b: Span, line: "Line", split: bool) -> bool:
    """Do two neighbouring formula spans (`mathy`, not code) stand closer than a word space?
    Extract reads no space below JOIN_GAP (0.15 em) - a math letter's italic correction before
    the next glyph is 0.108 em ('g(' in CMSSI10) or 0.135 em ('F(') - and keeps a space of up to
    WORD_GAP in the span after it (' ξ' after ';'), narrower than the line's word spaces where
    those split its spans (`spaces_split`). TeX shrinks a word space to two thirds of itself at
    the most (CM's 0.222 em)."""
    if not (mathy(a) and mathy(b)) or "mono" in (a.info.family, b.info.family):
        return False
    kept = a.text != a.text.rstrip() or b.text[:1].isspace()
    return b.rect.x0 - a.rect.x1 < JOIN_GAP * line.size and (split or not kept)


# The words TeX's ties (~, \nobreakspace: a word space no line breaks at) conventionally bind to
# the word after them: an initial to the next initial or the name ('B.~Woodworth', BibTeX's
# names), natbib's 'et~al.', an abbreviation or a reference's name to its number ('p.~407',
# 'Fig.~3', 'Section~2'), a title to the name ('Dr.~Who'). The PDF keeps no penalty: a tie is a
# word space like any other, so the words are known by convention.
INITIAL = re.compile(r"(?:[^\W\d_]\.-?){1,3}$")
TIED_TO_NUMBER = frozenset({
    "p.", "pp.", "fig.", "figs.", "eq.", "eqs.", "sec.", "sect.", "ch.", "chap.", "thm.", "lem.", "def.", "prop.",
    "cor.", "tab.", "no.", "vol.", "app.", "alg.", "ref.", "refs.", "figure", "figures", "table", "tables",
    "section", "sections", "chapter", "theorem", "lemma", "equation", "definition", "proposition", "corollary",
    "algorithm", "appendix", "assumption", "assumptions", "example", "remark", "step", "part", "page", "pages"})
TIED_TO_NAME = frozenset({"dr.", "mr.", "mrs.", "ms.", "prof.", "st."})
# What a reference's number opens on: a digit ('407).', '3a', '(2)'), a Roman numeral or a
# letter standing alone ('Sec.~IV', 'Appendix~A.2') - not a word ('Example The').
REFERENCE_NUMBER = re.compile(r"\d|[IVXLC]+(?![^\W\d_])|[A-Z](?![^\W\d_])")


def names_by_initials(line: "Line", above: list["Line"]) -> bool:
    """Do `line` and the lines `above` it name people by their initials, so that an initial
    opening `line` before a capitalised word is a name's ('N.~Srebro, | B.~Woodworth.', d3 p8)?
    They do where two initials follow each other ('J.~R.~R. Tolkien') or an initial stands
    inside a line before a capitalised word ('Y. Arjevani, Y. Carmon'), and not where `line`
    opens on the letter after the one a line above opens on: a run of labels ('A. Background' /
    'B. Methods', broken by hand). A capital and a full stop opening a line alone is no
    evidence: an outline's or a list's label ('in short:' / 'I. Introduction'), set before its
    words with an ordinary space that \\nonfrenchspacing does not widen after a capital."""
    head = line.content[0].text.strip() if line.content else ""
    if len(head) == 2 and initial(head) and \
            any(l.content and l.content[0].text.strip() == chr(ord(head[0]) - 1) + "." for l in above):
        return False
    for l in above + [line]:
        words = [s.text.strip() for s in l.content if s.text.strip()]
        for k, (a, b) in enumerate(zip(words, words[1:])):
            if initial(a) and (initial(b) or k > 0 and b[0].isupper()):
                return True
    return False


def initial(word: str) -> bool:
    """Is `word` an initial ('B.', 'J.-P.', 'U.S.')?"""
    return INITIAL.match(word) is not None and word[0].isupper()


def tied(a: Span, b: Span, gap: float, word: float, names: bool) -> bool:
    """Is the word space `gap` (em) between `a` and `b` one TeX ties by convention (`INITIAL`,
    `TIED_TO_NUMBER`, `TIED_TO_NAME`, 'et al.'), no wider than the line's own word space `word`
    (`wide_gap`)? A tie is \\nobreakspace's space, which no space factor widens; under LaTeX's
    \\nonfrenchspacing a space a line may break at after 'p.' is a sentence's, 0.11 em wider
    ('p.~407' 0.331 em apart and 'Ideological:' 0.443 em from its next word, r_enumwrap3): a
    wide gap after the word ended a sentence there ('... in Ch. Then'), where TeX breaks freely.
    An initial is tied to the next initial, and to a capitalised word only where the text names
    people by initials (`names`). Not in code, nor beside a math font's glyph."""
    if {a.info.family, b.info.family} & {"mono", "math"}:
        return False
    if not WORD_GAP_MIN_EM < gap < 0.9 or wide_gap(gap, word):
        return False
    here, after = a.text.strip(), b.text.strip().lstrip("([")
    if not after:
        return False
    if here.casefold() == "et":
        return after.casefold().startswith("al")
    if initial(here):
        return initial(after) or names and after[0].isupper()
    if here.casefold() in TIED_TO_NAME:
        return after[0].isupper()
    return here.casefold() in TIED_TO_NUMBER and REFERENCE_NUMBER.match(after) is not None


def mathy(s: Span) -> bool:
    """Is `s` a formula's beside a sign: in a math font, no letters (a symbol, a number), or at
    most two italic letters - beamer's sans math sets its variables in CMSSI ('W', ' BA')."""
    letters = sum(c.isalpha() for c in s.text)
    return s.info.family == "math" or letters == 0 or s.info.italic and letters <= 2


def last_word_width(span: Span) -> float:
    """Width of a span's last word (first_word_width's other end)."""
    text = span.text.strip()
    if not text:
        return span.rect.w
    return span.rect.w * text_weight(text.split()[-1]) / text_weight(text)


def line_starts(lines: list["Line"], runs: list[Run]) -> list[int] | None:
    """Where each of a paragraph's lines after the first starts in its runs' joined text (at the
    word after a space, or the hole a line opens on), then that text's length - or None where a
    line's first word is not found there (a hyphenated or CJK line end, a glyph read another way). emit sets each PDF line's
    words as Slides will to size a wrapped paragraph's box (`emit.slides_lines`); where TeX's
    widths are not known (Palatino, a formula's letters without CM metrics) it could not find the
    lines from their extents, the box came from the PDF's and Slides' narrower substitute pulled a
    word up ('ω.' onto line 1, V-control-16; 'Goldbach', V-fonts-8). The length says the text is
    still the one the starts count in."""
    text = "".join(r["text"] for r in runs)
    if len(lines) < 2 or chr(11) in text or "\t" in text:
        return None
    starts: list[int] = []
    at = 0
    holes: list[tuple[int, float]] = []  # (where in the text, PDF x) of each hole run
    for r in runs:
        x0 = r.get("hole_x0")
        if "hole" in r and x0 is not None:
            holes.append((at, x0))
        at += len(r["text"])
    at = 0
    for above, line in zip(lines, lines[1:]):
        # A line opening on a formula's picture starts at its hole: the hole's words are no text
        # ("… a value of / √γ(t) for all t", real_beamer-monodromy s3 went unmeasured and Slides
        # moved "of" down).
        first = next((s for s, _ in reading_order(line) if isinstance(s, Span) and s.text.strip()), None)
        if first is None:
            return None
        if any(s is first for h in line.holes for s in h):
            opening = [i for i, x0 in holes if i > at and abs(x0 - line.x0) <= HOLE_AT_LINE_START]
            if not opening:
                return None
            at = min(opening, key=lambda i: abs(i - (at + spoken_length(above) + 1)))
            starts.append(at)
            continue
        word, whole = first.text.split()[0], first.text.strip()
        heads = {word, unicodedata.normalize("NFC", word), unicodedata.normalize("NFKC", word)}
        wholes = {whole, unicodedata.normalize("NFC", whole), unicodedata.normalize("NFKC", whole)}
        guess = at + spoken_length(above) + 1
        found = [i for i in range(at + 1, len(text)) if text[i - 1] == " " and any(text.startswith(h, i) for h in heads)]
        if not found:
            return None
        # (where the line's whole first span follows, if anywhere: a line of inline math is many
        # spans, and "is" of "is even, φ is injective" was taken at "is injective", real_beamer-
        # monodromy s12)
        at = min([i for i in found if any(text.startswith(w, i) for w in wholes)] or found, key=lambda i: abs(i - guess))
        starts.append(at)
    return starts + [len(text)]


def spoken_length(line: "Line") -> int:
    """About how long a line's words are in its paragraph's text: its spans' words, a space between
    two only where the page leaves a gap (`SPOKEN_GAP_EM`) - a formula's pieces abut. A space
    between every two spans overshot a line of inline math by a dozen characters."""
    words = [s for s in line.content if s.text.strip()]
    n = sum(len(s.text.strip()) for s in words)
    return n + sum(1 for a, b in zip(words, words[1:])
                   if b.rect.x0 - a.rect.x1 > SPOKEN_GAP_EM * max(a.size, b.size)
                   or a.text != a.text.rstrip() or b.text != b.text.lstrip())


def line_spaces(line: "Line") -> dict[str, float]:
    """The word space of each text font on a line (em): the lower median of the gaps between
    neighbouring spans of that font (font_gaps). TeX gives every interword glue of one font on a
    line one width; the gaps that differ are not word spaces of that glue - a hanging label's
    (0.6 em), a gap across a formula or before a relation (0.8 em) - and are wider, so the lower
    median is the line's space where a mean was pulled up by one of them."""
    out = {}
    for font in dict.fromkeys(s.font for s in line.content if s.text.strip() and s.info.family != "math"):
        gaps = sorted(font_gaps(line, font))
        if gaps:
            out[font] = gaps[(len(gaps) - 1) // 2]
    return out


# A smaller mark this far (in ems of the words after it) above their baseline is a superscript.
FOOTNOTE_RAISE_EM = 0.3


def footnote_mark(first: Span, nxt: Span) -> bool:
    """A line opening on a superscript mark (the `$^*$` of a footnote under a formula, '* plus
    complicated models'): the mark of a note, no item label. As a hanging label it was written
    `*<TAB>text`, and in a centred paragraph Slides took the tab to its own stop, the mark far
    left of its words. (beamer raises its own item triangle 1.25 pt at \\scriptsize: 0.11 em of
    an 11 pt item.)"""
    return first.size < nxt.size and nxt.baseline - first.baseline >= FOOTNOTE_RAISE_EM * nxt.size


def stretched(lines: list["Line"]) -> bool:
    """Were these lines' word spaces stretched or shrunk to fill the measure? Justified lines each
    get spaces of their own width; ragged lines (and a justified paragraph's last line) keep
    the font's natural space, the same on every line to a hundredth of an em. Spaces are compared
    font by font (`line_spaces`): a bold or italic face has a wider space of its own (a bold
    heading line over a regular one, a reference's italic title over its roman venue), and a
    line's mean was pulled up by a label's or a formula's gap (visual hunt r7: 13 ragged
    paragraphs, items and references set JUSTIFIED)."""
    spaces = [line_spaces(l) for l in lines]
    for font in {f for s in spaces for f in s}:
        widths = [s[font] for s in spaces if font in s]
        if len(widths) >= 2 and max(widths) - min(widths) > 0.02:
            return True
    # A line held in one span of several words had its spaces under extract's 0.3 em split:
    # beside a line of that font whose words stand at least that far apart, it was shrunk.
    fonts = Counter(s.font for l in lines for s in l.content if s.text.strip() and s.info.family != "math")
    if not fonts or not any(spaces):
        return False
    font = fonts.most_common(1)[0][0]
    # (not a quantity's thin spaces, see thin_span)
    def whole(l: "Line") -> bool:
        return not font_gaps(l, font) and any(
            s.font == font and s.text.strip().count(" ") >= 3 and not any(c.isdigit() for c in s.text) for s in l.content)
    return any(map(whole, lines)) and any(len(font_gaps(l, font)) >= 2 for l in lines)


def justified_cells(cells: list[list[list[Span]]], right: float) -> bool:
    """Are a column's wrapped cells (each a list of lines, each line its spans) set justified?
    Every line but a cell's last ends at the column's right edge `right`, and the lines' word
    spaces differ (stretched, `stretched`): ragged lines keep the font's natural space. A
    tabularx X column is justified, and written ragged it read as another table."""
    ends = [max(s.rect.x1 for s in line if s.text.strip()) for lines in cells for line in lines[:-1]
            if any(s.text.strip() for s in line)]
    if not ends or any(abs(e - right) > 0.75 for e in ends):
        return False

    def gaps(line: list[Span]) -> list[float]:
        words = sorted((s for s in line if s.text.strip() and s.info.family != "math"), key=lambda s: s.rect.x0)
        if len(words) < 2:
            return []
        size = max(s.size for s in words)
        font = Counter(s.font for s in words).most_common(1)[0][0]
        return [g for a, b in zip(words, words[1:]) if a.font == b.font == font and abs(a.size - size) <= 0.5
                and a.text.rstrip()[-1:] not in ".?!:;)”’\"'" for g in [(b.rect.x0 - a.rect.x1) / size] if 0.1 <= g <= 0.9]
    means = [sum(g) / len(g) for g in (gaps(line) for lines in cells for line in lines) if g]
    return len(means) >= 2 and max(means) - min(means) > 0.02


def font_gaps(line: "Line", font: str) -> list[float]:
    """Word spaces (em) between neighbouring spans of `line` both in `font` (not after a
    sentence's end or a colon, where TeX widens them)."""
    words = [s for s in line.content if s.text.strip()]
    return [g for a, b in zip(words, words[1:]) if a.font == b.font == font and abs(a.size - line.size) <= 0.5
            and a.text.rstrip()[-1:] not in ".?!:;)”’\"'" and b is not line.tab  # (a label's gap)
            for g in [(b.rect.x0 - a.rect.x1) / line.size] if 0.1 <= g <= 0.9]


def thin_span(span: Span, line: "Line", lines: list["Line"]) -> bool:
    """Are the spaces inside this span thin ones - TeX's \\, (siunitx between a number's digit
    groups and before its unit), kerns no line breaks at? Extract splits spans at gaps of
    0.3 em, and TeX sets every word space of a line in one font alike: where the span's font
    stands its words that far apart on this line (or on the paragraph's other lines when they
    are ragged, with natural spaces), a space kept inside the span is narrower than a word
    space. (A span holding a whole shrunk line, or phrases of a font with a narrow space such
    as Cambria, has no such neighbours and is not thin.)"""
    text = span.text.strip()
    if not 1 <= text.count(" ") <= 3 or not any(c.isdigit() for c in text) or span.info.family in ("math", "mono"):
        return False  # (only a quantity's: other thin spaces are rare and line breaks at them harmless)
    gaps = font_gaps(line, span.font)
    if len(gaps) < 2 and not stretched(lines):
        gaps = [g for l in lines for g in font_gaps(l, span.font)]
    return len(gaps) >= 2 and min(gaps) >= 0.31


# Words that open compounds ("self-reported", "well-known") and that TeX's patterns do not split
# off a longer word: a line ending on one of them and a hyphen broke at the compound's own hyphen.
COMPOUND_HEADS = {"self", "well", "non", "cross", "half", "state", "peer", "user", "world", "quasi", "pseudo", "real"}


def explicit_hyphen(tail: str) -> bool:
    """Does the hyphen at the end of `tail` (a line's text) belong to the word - a compound broken
    at its own hyphen - rather than being TeX's hyphenation? TeX hyphenates no word that already
    holds a hyphen ("state-of-the-" + "art"), and some compound heads are words of their own."""
    word = tail.rstrip("-").split()[-1] if tail.rstrip("-").split() else ""
    return "-" in word or word.lstrip("([{“‘\"'").casefold() in COMPOUND_HEADS


def line_end(tail: str, head: str) -> Literal["hyphenation", "compound", "space"]:
    """How a wrapped line ending in `tail` meets the next line, which starts with `head`: at TeX's
    hyphenation (a letter, a hyphen, a lower-case letter: the hyphen goes and the word is one
    again), at a compound's own hyphen or a range's dash (it stays, the words join: Slides breaks
    after a hyphen), else at a word space. A node's or a cell's paragraph that Slides wraps again
    kept 'inter- views' and 'im- pact' (tikz hunt: text width=2.2cm nodes), and a cell lost the
    hyphen of 'self- reported'."""
    tail = tail.rstrip()
    if len(tail) >= 2 and tail.endswith("-") and tail[-2].isalpha() and head[:1].islower() \
            and not explicit_hyphen(tail):
        return "hyphenation"
    if len(tail) >= 2 and tail.endswith(("-", "–", "—")) and not tail[-2].isspace() and head[:1].isalnum():
        return "compound"
    return "space"


def card_text(node: Rect, rows: list[list[Span]]) -> list[CardBox] | None:
    """The text on a node that is more than a centred label (a card: a big number over a
    caption, a heading over wrapped body copy) as its text boxes ({"paragraphs": [...]}, each
    placed on its baselines), or None for a simple label (one size, centred on the node)."""
    if not rows:
        return None
    rows = [sorted(row, key=lambda s: s.rect.x0) for row in rows]
    # (a row's baseline is its normal-size text's, not a script's)
    info = [{"x0": row[0].rect.x0, "x1": row[-1].rect.x1, "baseline": max(row, key=lambda s: s.size).baseline,
             "size": max(s.size for s in row)} for row in rows]
    sizes = [r["size"] for r in info]
    top, bottom = min(s.rect.y0 for s in rows[0]), max(s.rect.y1 for s in rows[-1])
    # (lines of a justified paragraph start together and end apart, even when nearly centred)
    def flush_left(ls: list[dict[str, float]]) -> bool:
        return len(ls) > 1 and all(abs(l["x0"] - ls[0]["x0"]) <= 0.5 for l in ls) and \
            any(abs(l["x1"] - ls[0]["x1"]) > 2 for l in ls)
    centred = all(abs((r["x0"] + r["x1"]) / 2 - node.cx) <= 2 for r in info) and not flush_left(info)
    if max(sizes) <= 1.1 * min(sizes) and centred and abs((top + bottom) / 2 - node.cy) <= 0.15 * node.h:
        return None
    paragraphs: list[list[int]] = []
    for i, r in enumerate(info):
        if paragraphs:
            p = info[paragraphs[-1][-1]]
            same_size = abs(p["size"] - r["size"]) <= 0.05 * r["size"]
            pitch = r["baseline"] - p["baseline"]
            aligned = abs(p["x0"] - r["x0"]) <= 1 or abs((p["x0"] + p["x1"] - r["x0"] - r["x1"]) / 2) <= 1.5
            if same_size and aligned and 0.9 * r["size"] <= pitch <= 1.6 * r["size"]:
                paragraphs[-1].append(i)
                continue
        paragraphs.append([i])
    boxes: list[list[ParagraphJson]] = []
    for idx in paragraphs:
        lines = [info[i] for i in idx]
        on_centre = all(abs((l["x0"] + l["x1"]) / 2 - node.cx) <= 2 for l in lines) and not flush_left(lines)
        left = not on_centre and (len(lines) == 1 or all(abs(l["x0"] - lines[0]["x0"]) <= 1 for l in lines))
        runs: list[Run] = []
        for i in idx:
            row_runs = span_runs(rows[i])
            if runs and row_runs:
                tail, head = runs[-1]["text"].rstrip(), row_runs[0]["text"].lstrip()
                if not left:  # a centred caption keeps its breaks (see text_element.unbalanced)
                    runs[-1] = with_text(runs[-1], tail + chr(11))
                else:  # (a left one is a paragraph Slides wraps again: TeX's hyphens go, `line_end`)
                    match line_end(tail, head):
                        case "hyphenation":
                            runs[-1] = with_text(runs[-1], tail[:-1])
                        case "compound":
                            runs[-1] = with_text(runs[-1], tail)
                        case "space":
                            runs[-1] = with_text(runs[-1], tail + " ")
                        case unreachable:
                            assert_never(unreachable)
                    if head:
                        row_runs[0] = with_text(row_runs[0], head)
            runs += row_runs
        par: ParagraphJson = {
            "align": "left" if left else "center", "level": 0, "bullet": None, "size": round(lines[0]["size"], 2),
            "text_x0": round(min(l["x0"] for l in lines), 2), "tab_x0": None,
            "lines": [{"baseline": round(l["baseline"], 2), "x0": round(l["x0"], 2), "x1": round(l["x1"], 2)} for l in lines],
            "wrap_limit": round(min(l["x0"] for l in lines) + min(
                a["x1"] - a["x0"] + 0.25 * a["size"] + first_word_width(rows[i + 1][0], True)
                for a, i in zip(lines[:-1], idx[:-1])), 2) if len(lines) > 1 and left else None,
            "runs": runs,
        }
        if boxes:
            prev = boxes[-1][-1]
            # Slides puts the next paragraph at least this far below (line box of the previous
            # line, ascent of the next): a caption tucked closer under a big number is its own box.
            if par["lines"][0]["baseline"] - prev["lines"][-1]["baseline"] < 0.232 * prev["size"] + 0.968 * par["size"] - 0.5:
                boxes.append([par])
                continue
            boxes[-1].append(par)
        else:
            boxes.append([par])
    return [{"paragraphs": b} for b in boxes]


def is_mono(spans: list[Span]) -> bool:
    return bool(spans) and all(s.info.family == "mono" for s in spans)


def is_code(spans: list[Span]) -> bool:
    """A code line: monospaced from its start, with at most a few words in another face
    (listings' escapeinside, "← exponential!" after the code)."""
    content = sorted((s for s in spans if s.text.strip()), key=lambda s: s.rect.x0)
    if not content or content[0].info.family != "mono":
        return False
    def letters(ss: Iterable[Span]) -> int:
        return sum(len(s.text.strip()) for s in ss)
    return letters(s for s in content if s.info.family == "mono") >= 0.6 * letters(content)


def mono_advance(spans: list[Span]) -> float:
    """A monospaced line's advance per character, from its longest monospaced span."""
    mono = [s for s in spans if s.info.family == "mono" and s.text] or [s for s in spans if s.text]
    span = max(mono, key=lambda s: len(s.text))
    return span.rect.w / max(1, len(span.text))


def code_pitch(spans: list[Span], x0: float) -> float | None:
    """The column pitch of a code block: every monospaced span starts a whole number of
    columns right of the block's left edge `x0`, and a span of n letters is between n - 1 and
    n columns wide (listings' columns=fixed centres each glyph in a column wider than it:
    LMMono's 0.525 em glyphs on 0.6 em columns, so a span's width over its letters is no
    measure of the grid and "fib(n  - 1)" got two spaces). None when nothing fits. Spans extract
    found on a column grid in a proportional face (`Span.grid`) say their pitch."""
    mono = [s for s in spans if s.info.family == "mono" and s.text.strip()]
    if not mono:
        return None
    pitches = [s.grid[0] for s in mono if s.grid is not None]
    if len(pitches) == len(mono):
        return statistics.median(pitches)
    size = statistics.median(s.size for s in mono)
    scores = []
    for k in range(80, 161):  # 0.40 to 0.80 em
        p = k * 0.005 * size
        grid = sum(abs((column_x0(s) - x0) / p - round((column_x0(s) - x0) / p)) <= 0.15 for s in mono)
        wide = sum(len(s.text) >= 2 and s.rect.w / len(s.text) - 0.02 <= p <= s.rect.w / (len(s.text) - 1) + 0.02
                   or len(s.text) == 1 and s.rect.w - 0.02 <= p for s in mono)
        scores.append((grid + wide, p))
    top = max(sc for sc, _ in scores)
    if top < len(mono):
        return None
    fits = [p for sc, p in scores if sc == top]
    return statistics.median(fits)


# How much wider per letter than its narrowest span a monospaced code block's longer spans are
# when its glyphs are spread over wider columns: 1.11-1.18 on listings' columns=fixed (1.036 on a
# block of two spans), at most 1.019 where glyphs fill their columns (verbatim, flexible
# listings, minted; 27 corpus decks and the test decks).
WIDE_COLUMNS = 1.03


def wide_columns(spans: list[Span], pitch: float) -> float | None:
    """A code block's column `pitch` (`code_pitch`, pt) when its monospaced glyphs do not fill
    their columns, else None. listings' columns=fixed sets each token of n letters in n columns
    of its `basewidth` (0.6 em by default), the glyphs spread by equal glues before, between and
    after them, whatever the face's advance: CMTT's and Latin Modern Mono's are 0.525 em, and
    Roboto Mono sized to the glyphs (emit_metrics.mono_pitch) left every line of such a listing
    14-16% short of the PDF's (28_frames_code, real_ansible-meetup). Such a block's spans grow
    wider per letter the longer they are (a single glyph is its advance, n letters span nearly n
    columns), while glyphs that fill their columns (verbatim, a flexible listing, a URL) are one
    advance per letter in every span: then emit sizes Roboto Mono to the face as before. A span
    on a grid in a proportional face says its own pitch (`Span.grid`) and is not measured."""
    mono = [s for s in spans if s.info.family == "mono" and s.grid is None and s.text
            and s.text == s.text.strip() and s.size > 0]
    longer = [s.rect.w / len(s.text) / s.size for s in mono if len(s.text) >= 2]
    if not longer:
        return None
    glyph = min(s.rect.w / len(s.text) / s.size for s in mono)
    size = statistics.median(s.size for s in mono)
    wide = statistics.median(longer) > WIDE_COLUMNS * glyph and pitch / size > WIDE_COLUMNS * glyph
    return pitch if wide else None


def on_columns(runs: list[Run], pitch: float) -> list[Run]:
    """A code paragraph's runs with its monospaced ones sized to columns of `pitch` pt
    (`wide_columns`): run `pitch`, per em of the run's size (emit_metrics.mono_pitch)."""
    return [{**r, "pitch": round(pitch / r["size"], 4)}
            if r["family"] == "mono" and r.get("pitch") is None and not r.get("hole") and r["size"] > 0 else r
            for r in runs]


# How far off the advance emit assumes for it (`emit_metrics.assumed_pitch`: CMTT's 0.525 em) the
# PDF's advance of a monospaced face nobody measured may be before its runs say the PDF's
# (`own_pitches`). Libertinus Mono's is 0.640 em: sized as CMTT, its Roboto Mono came out 18%
# small (8.1 pt for 9.27). kpfonts' Tt-Kp (0.530), CM Bright's HFTL (0.525) and txtt (0.525)
# stay as they were.
OWN_PITCH_TOL = 0.03


def own_pitches(spans: list[Span]) -> dict[str, float]:
    """The advance (em) the PDF gives the glyphs of each monospaced font of `spans` that emit has
    no measure of (no Computer Modern optical size, no TEXT_ADVANCES face, no Google face of its
    own), where its words show one and it is more than OWN_PITCH_TOL off `assumed_pitch`. A word's
    width over its letters is the advance where glyphs fill their columns: every word's within
    WIDE_COLUMNS of the narrowest's (listings' columns=fixed spreads longer words 11-18% wider,
    `wide_columns`, and a proportional face named mono varies more; neither says one)."""
    ems: dict[str, list[float]] = {}
    for s in spans:
        if s.info.family == "mono" and s.info.design_size is None and s.grid is None and s.size > 0 \
                and len(s.text) >= 2 and " " not in s.text and s.text == s.text.strip() and google_font(s.font) is None \
                and metrics_family(s.font) is None:
            ems.setdefault(s.font, []).append(s.rect.w / len(s.text) / s.size)
    out: dict[str, float] = {}
    for font, widths in ems.items():
        pitch = statistics.median(widths)
        if max(widths) <= WIDE_COLUMNS * min(widths) and abs(pitch / assumed_pitch(font) - 1) > OWN_PITCH_TOL:
            out[font] = round(pitch, 4)
    return out


def with_own_pitches(runs: list[Run], pitches: dict[str, float]) -> None:
    """Gives the monospaced runs of a font of `pitches` (`own_pitches`) that say no pitch of their
    own that one, which emit sizes their Roboto Mono to (emit_metrics.mono_pitch)."""
    for r in runs:
        if r["family"] == "mono" and r.get("pitch") is None and not r.get("hole") and r["font"] in pitches:
            r["pitch"] = pitches[r["font"]]


def code_indent(par: Paragraph, box_x0: float, pitch: float | None) -> str:
    """Leading spaces that reproduce a code line's indentation: the block's column `pitch`
    (`code_pitch`) per space, else (None) the line's monospace advance per char. (A span on a
    column grid starts where its first column does, `column_x0`.)"""
    x0 = min(column_x0(s) for s in par.first.content)
    return " " * max(0, round((x0 - box_x0) / (pitch or mono_advance(par.first.content))))


def body_size(raw: RawDoc) -> float:
    """The deck's most common text size, not counting theme furniture: a piece of text drawn at
    the same place on at least half the frames (and three of them) is a footline or headline
    ("Author (Inst.)  Short title  date"). In a Madrid/Boadilla deck with little prose - a deck
    of charts - the \\tiny footline outweighed the words, the body came out 6 pt, and every
    size gate measured against it (tick labels belong to their chart) failed on 11 pt ticks.
    Nor the frame titles, the words in the top `TITLE_BAND` of a page, while there are words
    below it: in a deck of diagrams with titles the titles outweighed the boxes' short labels,
    the body came out the titles' size, and no frame had a title. Where every word below the
    titles repeats, the repeated words stand for the body before the titles do: a deck whose
    frames say one sentence under different titles (the hunt's r_deftitle, "Backfill skips
    rows." under three titles) measured its 14.35 pt titles against themselves, and none was a
    title; against the 10.9 pt sentence they are 1.32x.

    A few pages set all in a smaller size do not decide it either (`page_vote`)."""
    def key(s: RawSpan) -> tuple[str, int, int, float]:
        return s["text"].strip(), round(s["bbox"][0]), round(s["bbox"][1]), round(s["size"], 1)
    frames_of: dict[tuple[str, int, int, float], set[str | None]] = {}
    for page in raw["pages"]:
        for s in page["spans"]:
            frames_of.setdefault(key(s), set()).add(page.get("label"))
    frames = len({page.get("label") for page in raw["pages"]})
    counts: Counter[float] = Counter()
    titles: Counter[float] = Counter()
    furniture: Counter[float] = Counter()
    votes: Counter[float] = Counter()
    for page in raw["pages"]:
        height = page["size"][1]
        inner: Counter[float] = Counter()  # (the page's words outside its header and footer bands)
        for s in page["spans"]:
            if font_info(s["font"]).family != "math":
                repeated = frames >= 3 and len(frames_of[key(s)]) >= max(3, 0.5 * frames)
                top = s["bbox"][1] < TITLE_BAND * height
                (furniture if repeated else titles if top else counts)[round(s["size"], 1)] += len(s["text"].strip())
                if not repeated and not top and s["bbox"][1] < (1 - FURNITURE_BAND) * height:
                    inner[round(s["size"], 1)] += len(s["text"].strip())
        if inner:
            votes[inner.most_common(1)[0][0]] += 1
    if not counts:
        counts = furniture or titles
        return counts.most_common(1)[0][0] if counts else 10.0
    return page_vote(counts.most_common(1)[0][0], counts, votes)


def page_vote(most: float, chars: Counter[float], votes: Counter[float]) -> float:
    """The body size: `most`, the size most of the deck's characters are set in (`chars`), unless
    another is the size most of its pages are written in (`votes`: the size of most of each
    page's characters outside its title, header and footer bands, a page one vote) by more pages
    than `most` is, and holds half `most`'s characters at least. One page of references set
    \\footnotesize decided the deck: the hunt's academic d6 (Warsaw, natbib) had 591 characters
    at 9 pt, 527 of them its bibliography's page, and 585 at 10.9 pt, four pages' size, so the 8.97 pt
    \\framesubtitle was a body line, its 13.2 pt frame-title inset the text margin, and every
    wrapped item split ("(Fiorina and" | "Abrams, 2008)."); a \\scriptsize code page (912
    characters at 8 pt) outvoted four 10.9 pt pages (588) the same way, and a \\tiny page or a
    one-frame footline gave decks a 6 pt body. Pages tied go to the larger size: a frame is set
    smaller to make room, never larger (hunt i1: two \\footnotesize frames of numbered items, two
    normal ones, a \\scriptsize one whose 225 characters were the most). Where the small pages
    are most of the deck (a frame of items and a two-page bibliography) they are its body."""
    if not votes:
        return most
    best = max(votes, key=lambda size: (votes[size], size))
    return best if votes[best] > votes[most] and chars[best] >= 0.5 * chars[most] else most


TITLE_BAND = 0.2  # share of a page's height from its top where frame titles stand (`paragraphs`' title gate too)


BULLET_GLYPHS = set("▶►▸‣•◦▪■□○●★⋆✓∗–")

ENUM_RE = re.compile(r"^(\(?\d{1,2}[.)]|\(?[a-z][.)]|\([a-z]\)|\(?[ivx]{1,4}[.)])$")

LABEL_SEP_EM = 0.4  # gap after a description label (beamer: 0.5 em; word spaces are about 0.33 em)
# The least gap after a list number, letter or label ("3.", "b)") that is \labelsep (0.5 em: 0.501
# measured after beamer's enumerate labels) rather than a word space: 0.333 em after "3.~", and
# TeX's space after a sentence's stop 0.445 em ("12. Juni 2027"). A German date opening a line,
# \date{3.~März 2027} or babel's \today "28. November 2026", became a numbered item.
ENUM_SEP_EM = 0.47
SPOKEN_GAP_EM = 0.15  # spans this far apart read with a space between (word spaces are about 0.33 em)
HOLE_AT_LINE_START = 1.0  # pt: a hole starting this near its line's left edge opens the line

EQ_NUMBER_RE = re.compile(r"^\(\d+(\.\d+)*[a-z]?\)$")

MATH_OPERATORS = set("=+−<>≤≥×·/∑∏∫∈∉⊂⊆∪∩→←⇒⇔≈≠±∞")

DISPLAY_WORD_SHARE = 0.35  # a line with fewer of its characters in words of prose is a formula
