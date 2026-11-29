"""Interpret the font names found in TeX-produced PDFs."""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal


@dataclass(frozen=True, kw_only=True)
class FontInfo:
    family: str  # sans | serif | mono | math | icon
    bold: bool
    italic: bool
    smallcaps: bool
    design_size: float | None  # TeX optical size (CMSS10 -> 10, SFSS1200 -> 12)


def plain_face(family: str) -> FontInfo:
    """A face of `family` with no style and no optical size (a math or icon font as a whole)."""
    return FontInfo(family=family, bold=False, italic=False, smallcaps=False, design_size=None)


def variant_face(variant: tuple[str, bool, bool, bool], design_size: float) -> FontInfo:
    """A CM or EC face from its CM_VARIANTS / EC_VARIANTS entry (family, bold, italic, small caps)."""
    family, bold, italic, smallcaps = variant
    return FontInfo(family=family, bold=bold, italic=italic, smallcaps=smallcaps, design_size=design_size)


MATH_PREFIXES = (
    "CMMI", "CMSY", "CMEX", "CMBSY", "CMMIB", "MSAM", "MSBM", "EUFM", "EUFB", "EUSM", "EUSB",
    "EURM", "EURB", "RSFS", "STMARY", "WASY", "LASY", "LATINMODERNMATH", "STIXMATH",
    "STIXTWOMATH", "XITSMATH", "CAMBRIAMATH", "FIRAMATH", "NEWCMMATH",
    # newtx / newpx / txfonts / pxfonts math: letters (NewTXMI, txmiaX), symbols (txsys), extension
    "NEWTXMI", "NEWTXBMI", "NEWPXMI", "NEWPXBMI", "NTXMI", "NTXBMI", "NTXSY", "NTXEX", "TXMI",
    "TXBMI", "TXSY", "TXBSY", "TXEX", "PXMI", "PXBMI", "PXSY", "PXBSY", "PXEX",
    # newtxmath's rtxmi / rntxmi (its upright letters and punctuation) and newtxsf's sans letters
    # (zsfmi-reg, zsfmia-reg): read as text, newtxsf's θ η λ were upright PT Serif in a Fira deck
    "RTXMI", "RTXBMI", "RNTXMI", "RNTXBMI", "ZSFMI",
    # CM Bright's math (cmbright: letters HFBRMI, bold HFBRMB, symbols HFBRSY, AMS HFBRAS / HFBRBS)
    "HFBRMI", "HFBRMB", "HFBRSY", "HFBRAS", "HFBRBS",
)  # plus any name containing MATH, and kpfonts' math (`kpfonts_face`)
# Math fonts whose letters are italic (math_text): CMMI and its cousins (newtxsf's zsfmi, not its
# zsfmia; CM Bright's HFBRMI and HFBRMB); PazoMath-Italic, Kp--M-Italic and the like say so in
# their name.
MATH_ITALIC_RE = re.compile(r"^(CMMI|LMMATHITALIC|NEWTXB?MI|NEWPXB?MI|NTXB?MI|TXB?MI|PXB?MI|ZSFMI(?!A)|HFBRM[IB])"
                            r"|ITALIC")
# Math-letter fonts whose letters are a serif's (Computer Modern's, Times', Palatino's), whatever
# family the words around them are in: beamer's sans math still takes its Greek from CMMI.
SERIF_MATH_LETTERS_RE = re.compile(r"^(CMMI|LMMATHITALIC|NEWTXB?MI|NEWPXB?MI|NTXB?MI|TXB?MI|PXB?MI|PAZOMATH)")


def serif_math_letters(name: str) -> bool:
    """Whether a math font draws its letters as a serif italic (`SERIF_MATH_LETTERS_RE`): set
    among sans words, CMMI's thin β came out in the words' sans italic, visibly heavier."""
    return bool(SERIF_MATH_LETTERS_RE.match(re.sub(r"[^A-Z0-9]", "", name.split("+", 1)[-1].upper())))
# Symbol fonts whose glyphs are pictures, not letters (ccicons, fontawesome, pifont, marvosym, ...;
# LaTeX's picture-mode line and circle pieces: \cancel strokes, \circle)
ICON_FONT_RE = re.compile(r"CCICONS|FONTAWESOME|DINGBAT|ZAPF|MARVOSYM|WEBDINGS|WINGDINGS|ACADEMICONS|BBDING|"
                          r"^PZDR|UTFSYM|OCTICONS|MATERIALICONS|^L(INE|CIRCLE)W?10$")

# Computer Modern Type 1 names: CM<variant><size>
CM_VARIANTS = {
    "R": ("serif", False, False, False), "B": ("serif", True, False, False),
    "BX": ("serif", True, False, False), "TI": ("serif", False, True, False),
    "SL": ("serif", False, True, False), "U": ("serif", False, True, False),
    "BXTI": ("serif", True, True, False), "BXSL": ("serif", True, True, False),
    "CSC": ("serif", False, False, True), "SS": ("sans", False, False, False),
    "SSBX": ("sans", True, False, False), "SSDC": ("sans", True, False, False),
    "SSI": ("sans", False, True, False), "SSQ": ("sans", False, False, False),
    "SSQI": ("sans", False, True, False), "TT": ("mono", False, False, False),
    "ITT": ("mono", False, True, False), "SLTT": ("mono", False, True, False),
    "TCSC": ("mono", False, False, True), "VTT": ("mono", False, False, False),
}
# EC (T1-encoded CM) names: SF<variant><size*100> (cm-super's Type 1 fonts), and the bitmap
# fonts' TFM names a Type 3 font is read as (`type3`): EC (T1), TC (TS1), LA (T2A, LH)
EC_VARIANTS = {
    "RM": ("serif", False, False, False), "BX": ("serif", True, False, False),
    "TI": ("serif", False, True, False), "SL": ("serif", False, True, False),
    "BI": ("serif", True, True, False), "BL": ("serif", True, True, False),
    "CC": ("serif", False, False, True), "SC": ("serif", False, True, True),
    "XC": ("serif", True, False, True), "OC": ("serif", True, True, True),
    "SS": ("sans", False, False, False), "SX": ("sans", True, False, False),
    "SI": ("sans", False, True, False), "SO": ("sans", True, True, False),
    "TT": ("mono", False, False, False), "IT": ("mono", False, True, False),
    "ST": ("mono", False, True, False), "TC": ("mono", False, False, True),
}
EC_NAME_RE = re.compile(r"(SF|EC|TC|LA)([A-Z]{2})(\d{4})")
# vntex's T5 (Vietnamese) Computer Modern: VN<CM variant><size> (VNSS10, VNSSBX10, VNCSC10,
# VNTT10; t5cmr.fd, t5cmss.fd, t5cmtt.fd), CM's own Latin widths. Read as no CM name, a Vietnamese
# beamer deck was plain PT Serif throughout, its bold, italic, small caps and code lost.
CM_NAME_RE = re.compile(r"(?:CM|VN)([A-Z]+)(\d+)")
# cbgreek's LGR (babel's greek under pdflatex): G<family><series><shape><size*100> (gsmn1095,
# gsxn1095, gsmi1095, gsmc1095, gttn1095; lgrcmr.fd, lgrcmss.fd, lgrcmtt.fd, lgrcmro.fd,
# lgrlcmss.fd, lgrlcmtt.fd), Computer Modern's Greek. Unread, every Greek word was a regular
# serif beside the deck's sans Latin ones. Family: R(oman), O (cmro) and M (cmr's rs/ro shapes)
# serif, S sans, T typewriter, L lcmss (series M X I W) or lcmtt (T J). Series X, B and W are
# bold; shapes I(talic), O (slanted), L (li) and E (iv) italic, C small caps; N, U (ui: upright
# italic) and A (uv) upright.
CBGREEK_RE = re.compile(r"G([RSTOML])([MXBTIWJ])([NOICULEA])(\d{4})")
# CM Bright (cmbright, Walter Schmidt's sans Computer Modern): its OT1 Type 1 names HFBR<variant>
# <size> and its typewriter light HFTL / HFSLTL (hfbright.map), cm-super's T1 ones SFB<variant>
# <size> (SFBMR10, SFBBX10, sfb*.pfb). They matched neither CM's names nor EC's: a cmbright deck
# came out PT Serif throughout, its bold, italic and code lost. Its metrics are not CM's: no
# optical size (CM_ADVANCES' CMSS faces are not its widths).
CM_BRIGHT_RE = re.compile(r"(HF[A-Z]+|SFB[A-Z]{2})(\d{1,2})")
CM_BRIGHT_VARIANTS = {
    "HFBR": ("sans", False, False, False), "HFBRBX": ("sans", True, False, False),
    "HFBRSL": ("sans", False, True, False), "HFTL": ("mono", False, False, False),
    "HFSLTL": ("mono", False, True, False),
    "SFBMR": ("sans", False, False, False), "SFBMO": ("sans", False, True, False),
    "SFBSR": ("sans", True, False, False), "SFBSO": ("sans", True, True, False),  # (semibold)
    "SFBBX": ("sans", True, False, False), "SFBTL": ("mono", False, False, False),
    "SFBTO": ("mono", False, True, False),
}
# kpfonts' Type 1 names (kpfonts.map): Kp-<style> its serif, Sf-Kp-<style> its sans, Tt-Kp-<style>
# its typewriter, Kp-Light-... its light cut, Kp--M-... and Kp-Light-M-... its math. Its \bfseries
# is Medium (Kp-Medium, Sf-Kp-Medium-Slant_167), its small caps SmallCaps, Smallcaps, SC or Sc
# (Kp-SC-Expert-Regular, Sf-Kp-Sc-Regular). Read by the general rules every face was a regular
# serif (Sf- and Tt- say no class, and Medium is no other family's bold) and its math was text.
KPFONTS_RE = re.compile(r"(Sf-|Tt-)?Kp-(Light-)?(.+)")


# PDF font name prefix (spaces removed) -> Google Fonts family available in Google Slides.
GOOGLE_FAMILIES = {
    "FiraSans": "Fira Sans", "FiraSansCondensed": "Fira Sans Condensed", "FiraMono": "Fira Mono",
    "FiraCode": "Fira Code", "SourceSansPro": "Source Sans Pro", "SourceSans3": "Source Sans 3",
    "SourceSerifPro": "Source Serif Pro", "SourceSerif4": "Source Serif 4", "SourceCodePro": "Source Code Pro",
    "Roboto": "Roboto", "RobotoMono": "Roboto Mono", "RobotoSlab": "Roboto Slab", "RobotoCondensed": "Roboto Condensed",
    "OpenSans": "Open Sans", "Lato": "Lato", "Montserrat": "Montserrat", "NotoSans": "Noto Sans",
    "NotoSerif": "Noto Serif", "NotoSansMono": "Noto Sans Mono", "Inter": "Inter", "IBMPlexSans": "IBM Plex Sans",
    "IBMPlexSerif": "IBM Plex Serif", "IBMPlexMono": "IBM Plex Mono", "Raleway": "Raleway",
    "Merriweather": "Merriweather", "MerriweatherSans": "Merriweather Sans", "PTSans": "PT Sans",
    "PTSerif": "PT Serif", "PTMono": "PT Mono", "EBGaramond": "EB Garamond", "Oswald": "Oswald",
    "Poppins": "Poppins", "Nunito": "Nunito", "NunitoSans": "Nunito Sans", "Ubuntu": "Ubuntu",
    "UbuntuMono": "Ubuntu Mono", "Inconsolata": "Inconsolata", "Cabin": "Cabin", "Karla": "Karla",
    "WorkSans": "Work Sans", "Carlito": "Carlito", "Caladea": "Caladea", "Arimo": "Arimo", "Tinos": "Tinos",
    "Cousine": "Cousine", "JetBrainsMono": "JetBrains Mono", "Spectral": "Spectral", "Lora": "Lora",
    "CrimsonText": "Crimson Text", "CrimsonPro": "Crimson Pro", "LibreBaskerville": "Libre Baskerville",
    "Mulish": "Mulish", "Rubik": "Rubik", "Manrope": "Manrope", "DejaVuSans": None, "Alegreya": "Alegreya",
    "AlegreyaSans": "Alegreya Sans", "Cormorant": "Cormorant", "Arvo": "Arvo", "Quicksand": "Quicksand",
    # Open-source Google Sans (themes/google); Slides has both families.
    "GoogleSansFlex": "Google Sans Flex", "GoogleSansCode": "Google Sans Code",
    # Metric-compatible stand-ins for classic PostScript fonts used via helvet/mathptmx/courier
    # or TeX Gyre, and for Office fonts; all available in Slides.
    "Helvetica": "Arial", "NimbusSanL": "Arial", "NimbusSans": "Arial", "TeXGyreHeros": "Arial",
    "Arial": "Arial", "ArialMT": "Arial", "LiberationSans": "Arial",
    "Times": "Times New Roman", "TimesNewRoman": "Times New Roman", "TimesNewRomanPSMT": "Times New Roman",
    "NimbusRomNo9L": "Times New Roman", "NimbusRoman": "Times New Roman", "TeXGyreTermes": "Times New Roman",
    "LiberationSerif": "Times New Roman",
    "Courier": "Courier New", "CourierNew": "Courier New", "NimbusMonL": "Courier New",
    "NimbusMonoPS": "Courier New", "TeXGyreCursor": "Courier New", "LiberationMono": "Courier New",
    "Calibri": "Carlito", "Cambria": "Caladea", "Georgia": "Georgia", "Verdana": "Verdana",
    # newtx's text face is TeX Gyre Termes with extra glyphs ("…X", peeled in google_font).
    # Math fonts drawn to match a text face: their letters are that face's.
    "FiraMath": "Fira Sans", "CambriaMath": "Caladea",
    # Monospaced faces 0.6 em wide (measured on their PDFs: every glyph one advance): any 0.6 em
    # monospaced Google font sets them at the PDF's widths, at the PDF's size. Roboto Mono is the
    # one whose advances emit knows (emit.slides_width). (CMTT-like 0.525 em faces - t1xtt, txtt -
    # stay family mono, sized by the CMTT factor.)
    "BeraSansMono": "Roboto Mono", "DejaVuSansMono": "Roboto Mono", "VeraSansMono": "Roboto Mono",
    "BitstreamVeraSansMono": "Roboto Mono", "LinLibertineMT": "Roboto Mono", "LinLibertineM": "Roboto Mono",
}
# Families a name does not say the class of (no "Sans", "Mono" in it), by the start of the family
# part of the name, lower case without spaces. Unknown faces get the calibrated substitute of
# their class (emit.FONT_FOR_FAMILY): a sans deck stays sans, code stays monospaced.
SANS_FAMILIES = (
    "segoe", "tahoma", "trebuchet", "verdana", "calibri", "carlito", "candara", "corbel", "arial",
    "arimo", "helvet", "nimbussan", "texgyreheros", "texgyreadventor", "urwgothic", "avant", "futura",
    "gill", "optima", "myriad", "frutiger", "univers", "avenir", "lucidagrande", "lucidasans",
    "cantarell", "inter", "fira", "roboto", "lato", "montserrat", "raleway", "poppins", "nunito", "ubuntu",
    "cabin", "karla", "mulish", "rubik", "manrope", "quicksand", "oswald", "worksans", "ibmplexsans",
    "opensans", "sourcesans", "notosans", "dejavusans", "liberationsans", "googlesans", "biolinum",
    "linbiolinum", "meiryo", "malgun", "pingfang", "simhei", "microsoftyahei", "hiraginokaku",
    "hiraginosans", "sourcehansans",
)
# (nimbusmon: URW's Courier, NimbusMonL / NimbusMonoPS / NimbusMono; texgyrecursor: TeX Gyre's)
MONO_FAMILIES = (
    "menlo", "monaco", "lucidaconsole", "andale", "cousine", "inconsolata", "ptmono", "sfmono",
    "nimbusmon", "texgyrecursor",
)
# TeX's own typewriter font names: t1xtt, txtt, newtxtt, pxtt (CMTT-like, 0.525 em)
TEX_TT_RE = re.compile(r"(T1X|NEWTX|TX|PX)TT[A-Z]*\d*")
# The libertine package's Type 1 names: LinLibertine / LinBiolinum, a variant (Display, Mono,
# Initials, Keyboard, C...), T (Type 1) or O (OpenType), then B / Z (bold, semibold), I / O (slant).
LIBERTINE_RE = re.compile(r"LIN(LIBERTINE|BIOLINUM)(DISPLAY|M|I|K|C)?([TO])([BZ])?([IO])?")
# TeX text faces other than Computer Modern whose own metrics emit knows (calibration/text_advances.json,
# tools/text_font_advances.py): their substitute is sized by them, not by CM's calibration, which
# set Linux Libertine 7-9% too wide in PT Serif and Bera or DejaVu Sans 13-17% too narrow in Lato.
MetricsFamily = Literal["libertine", "biolinum", "bera_sans", "bera_serif", "dejavu_sans", "dejavu_sans_condensed",
                        "dejavu_serif", "dejavu_serif_condensed", "palatino", "utopia", "inconsolata"]
METRICS_FAMILIES: tuple[MetricsFamily, ...] = (
    "libertine", "biolinum", "bera_sans", "bera_serif", "dejavu_sans", "dejavu_sans_condensed", "dejavu_serif",
    "dejavu_serif_condensed", "palatino", "utopia", "inconsolata")
# By the start of the name's family part, lower case, letters and digits only; longer first. Bera is
# Bitstream Vera (and DejaVu's Latin), Libertinus Linux Libertine's successor (the same advances),
# P052 and TeX Gyre Pagella URW's Palatino, newpx's TeXGyrePagellaX Pagella with more glyphs.
METRICS_PREFIXES: tuple[tuple[str, MetricsFamily], ...] = (
    ("dejavusanscondensed", "dejavu_sans_condensed"), ("dejavuserifcondensed", "dejavu_serif_condensed"),
    ("bitstreamverasans", "bera_sans"), ("bitstreamveraserif", "bera_serif"), ("linuxlibertine", "libertine"),
    ("linuxbiolinum", "biolinum"), ("libertinusserif", "libertine"), ("libertinussans", "biolinum"),
    ("texgyrepagella", "palatino"), ("inconsolatazi4", "inconsolata"), ("dejavusans", "dejavu_sans"),
    ("dejavuserif", "dejavu_serif"), ("berasans", "bera_sans"), ("beraserif", "bera_serif"),
    ("verasans", "bera_sans"), ("veraserif", "bera_serif"), ("urwpalladio", "palatino"),
    ("texpalladio", "palatino"), ("palatino", "palatino"), ("p052", "palatino"), ("utopia", "utopia"),
)


@lru_cache(maxsize=None)
def metrics_family(name: str) -> MetricsFamily | None:
    """The TeX text family whose metrics emit knows (`METRICS_FAMILIES`) a PDF font is a face of,
    e.g. 'ABCDEF+LinLibertineTB' -> 'libertine', 'BeraSans-Roman' -> 'bera_sans'; None for Computer
    Modern and any other face. A family's monospaced cut (DejaVu Sans Mono, Libertine's LinLibertineM)
    is not that family: it is set in Roboto Mono at its own size (google_font); nor is a math font
    drawn to match it."""
    base = name.split("+", 1)[-1]
    key = re.sub(r"[^a-z0-9]", "", base.lower())
    m = LIBERTINE_RE.fullmatch(re.sub(r"[^A-Z0-9]", "", base.upper()))
    if m:  # the libertine package's Type 1 and OpenType names; Display is Libertine's too
        return None if m.group(2) not in (None, "DISPLAY") else "libertine" if m.group(1) == "LIBERTINE" else "biolinum"
    if "mono" in key or "math" in key:  # (TeXGyrePagellaMath's letters are no text face)
        return None
    return next((family for prefix, family in METRICS_PREFIXES if key.startswith(prefix)), None)


# CJK faces by the start of their name (lower case, no spaces or hyphens) -> the Google Noto face
# of their script and class. Behind a Latin substitute (Lato, PT Serif) Slides draws CJK from a
# fallback face of its own, heavier than the PDF's (every Yu Gothic run of a luatexja deck looked
# bold) and with proportional full-width brackets: （医療） came out as (医療). Named, the Noto
# face draws the text in its own weight and full-width forms. CJK advances are the em in both, so
# the text keeps the PDF's size, as a Google font the PDF uses would (FontMapper).
CJK_FAMILIES = (
    # Japanese: Windows, macOS, IPA, Harano Aji (luatexja's default), Source Han / Noto CJK JP
    # (Source Han Sans without a region is the Japanese-default one)
    (("yugothic", "msgothic", "mspgothic", "msuigothic", "meiryo", "hiraginokaku", "hirakaku", "hiraginosans",
      "hiramaru", "ipaexg", "ipagothic", "ipapgothic", "haranoajigothic", "sourcehansans", "sourcehansansjp",
      "notosanscjkjp", "notosansjp", "kozgo", "takaogothic", "vlgothic"), "Noto Sans JP"),
    (("yumincho", "msmincho", "mspmincho", "hiraginomin", "hiramin", "hiraginoserif", "ipaexm", "ipamincho",
      "ipapmincho", "haranoajimincho", "sourcehanserif", "sourcehanserifjp", "notoserifcjkjp", "notoserifjp",
      "kozmin", "takaomincho"), "Noto Serif JP"),
    # Simplified and traditional Chinese (ctex's Fandol fonts, Windows, macOS)
    (("simhei", "microsoftyahei", "fandolhei", "pingfangsc", "stheiti", "heitisc", "sourcehansanssc",
      "sourcehansanscn", "notosanscjksc", "notosanssc", "dengxian", "wenquanyi"), "Noto Sans SC"),
    (("simsun", "nsimsun", "fandolsong", "fandolfang", "songti", "stsong", "stfangsong", "fangsong",
      "sourcehanserifsc", "sourcehanserifcn", "notoserifcjksc", "notoserifsc"), "Noto Serif SC"),
    (("microsoftjhenghei", "pingfangtc", "pingfanghk", "heititc", "sourcehansanstc", "sourcehansanstw",
      "notosanscjktc", "notosanstc"), "Noto Sans TC"),
    (("mingliu", "pmingliu", "sourcehanseriftc", "sourcehanseriftw", "notoserifcjktc", "notoseriftc"),
     "Noto Serif TC"),
    # Korean
    (("malgungothic", "malgun", "applesdgothic", "sourcehansanskr", "sourcehansansk", "notosanscjkkr",
      "notosanskr", "gulim", "dotum", "undotum"), "Noto Sans KR"),
    (("batang", "gungsuh", "sourcehanserifkr", "sourcehanserifk", "notoserifcjkkr", "notoserifkr", "unbatang"),
     "Noto Serif KR"),
    (("nanumgothic",), "Nanum Gothic"), (("nanummyeongjo",), "Nanum Myeongjo"),
)
CJK_PREFIXES = sorted(((p, family) for prefixes, family in CJK_FAMILIES for p in prefixes), key=lambda t: -len(t[0]))


def cjk_font(name: str) -> tuple[str, int, bool] | None:
    """(Google Noto family, weight, italic) for a CJK face (CJK_FAMILIES), e.g. 'ABCDEF+YuGothic-Bold'
    -> ('Noto Sans JP', 700, False); Hiragino's W3 is regular and W6 and up bold."""
    key = re.sub(r"[\s_-]", "", name.split("+", 1)[-1]).lower()
    hit = next(((p, family) for p, family in CJK_PREFIXES if key.startswith(p)), None)
    if hit is None:
        return None
    rest = key[len(hit[0]):]
    w = re.search(r"w(\d)", rest)
    weight = (700 if int(w.group(1)) >= 6 else 500 if int(w.group(1)) == 5 else 400) if w else \
        next((v for word, v in WEIGHTS if word in rest), 400)
    return hit[1], weight, False
WEIGHTS = [("thin", 100), ("hairline", 100), ("extralight", 200), ("ultralight", 200), ("light", 300),
           ("book", 400), ("regular", 400), ("medium", 500), ("semibold", 600), ("demibold", 600),
           ("extrabold", 800), ("ultrabold", 800), ("bold", 700), ("black", 900), ("heavy", 900)]


IDENTITY_SUFFIX = re.compile(r"-Identity-[HV]$")


def base_name(name: str) -> str:
    """A PDF font's name without its subset tag ('ABCDEF+') and xdvipdfmx's CMap suffix
    (`IDENTITY_SUFFIX`), neither of which says anything of the face: read with the suffix,
    'MinionPro-It-Identity-H' was no italic and 'MinionPro-SC-Identity-H' no small caps."""
    return IDENTITY_SUFFIX.sub("", name.split("+", 1)[-1])


@lru_cache(maxsize=None)
def google_font(name: str) -> tuple[str, int, bool] | None:
    """(Google family, weight, italic) when the PDF font is itself a Google font, e.g.
    'ABCDEF+FiraSans-LightItalic' -> ('Fira Sans', 300, True). A CJK face is its Noto face (cjk_font)."""
    cjk = cjk_font(name)
    if cjk:
        return cjk
    base = base_name(name)
    family_part, _, style = base.partition("-")
    family_part = family_part.replace(" ", "")
    # TeX Gyre and friends come lower-cased from some engines ("texgyreheros-bold").
    canonical = {k.lower(): k for k in GOOGLE_FAMILIES}
    family_part = canonical.get(family_part.lower(), family_part)
    style_l = style.lower()
    # "FiraSansLight" style names without a hyphen: peel a known weight suffix off the family.
    if family_part not in GOOGLE_FAMILIES and family_part[-1:] in "xX" and family_part[:-1].lower() in canonical:
        family_part = canonical[family_part[:-1].lower()]  # newtx's TeXGyreTermesX: Termes with extra glyphs
    if family_part not in GOOGLE_FAMILIES:
        for word, _ in WEIGHTS:
            if family_part.lower().endswith(word) and family_part[:-len(word)] in GOOGLE_FAMILIES:
                style_l = word + style_l
                family_part = family_part[:-len(word)]
                break
    family = GOOGLE_FAMILIES.get(family_part)
    if not family:
        return None
    weight = next((w for word, w in WEIGHTS if word in style_l), 400)
    if weight == 400 and re.search(r"(^|[^a-z])(medi|bold)", style_l):  # Nimbus: "MediItal", "Bold"
        weight = 700
    italic = any(k in style_l for k in ("italic", "oblique", "ital", "obli")) or style_l.endswith("it")
    return family, weight, italic


# Script capitals (\mathcal, \mathscr: Unicode's script letters, classify_text.math_pieces) are in
# no face Slides sets TeX's text in: behind Lato it drew them from a mix of heavy swash fallback
# faces. tools/probe_math_glyphs.py measured the served faces' script capitals against TeX's
# (advance, ink height, stroke per em): STIX Two Math is CMSY10's calligraphic within +2%, -6% and
# +2% (Lato's fallback -2%, +10%, -9%), and Euler's script (EUSM) as near; RSFS's formal script
# (\mathscr) is nearest Libertinus Math's, -5%, 0% and +18% (Lato's fallback -15%, +9%, +39%).
# Emit writes a run's script capitals in the face of its PDF font (`letter_face`) and deck_ir
# reads such a piece back as the run around it.
CALLIGRAPHIC_FACE = "STIX Two Math"
LETTER_FACES: tuple[tuple[str, str], ...] = (("RSFS", "Libertinus Math"),
                                             ("LIBERTINUSMATH", "Libertinus Math"))  # (unicode-math's own)
LETTER_FACE_ADVANCE_EM = {"STIX Two Math": 0.736, "Libertinus Math": 0.790}  # the capitals' mean
SCRIPT_LETTERLIKE = frozenset("ℬℰℱℋℐℒℳℛ")  # (Unicode's script capitals outside the math block)

# Math operators Lato and PT Serif lack are drawn by Slides' fallback face, far from TeX's:
# tools/probe_math_operators.py (2026-10-04, Google's renderer, 28 pt, against CMSY10/CMEX10) found
# ⊤ 38% short, ≠ 47% short, ⊙⊗⊕ 32% short and 0.105 em above the math axis, ≤≥ 30% short, ∈ 0.105
# em high and 50% too wide, ↦ 41% short and 0.104 em high. An operator of a math font's run
# (`math_operator_faces`) is written in the served face nearest TeX's: where that face is within
# the probe's tolerances on height (15%) and axis (0.05 em) and the fallback is not, or clearly
# nearer on both (∪∩: 5% and 0.03 em against 11-21% and 0.06-0.08; ∑: 3% against 11%, × 0.016
# em off the axis against 0.080), or, as near on both, within every tolerance where the fallback
# sets it on a whole em (∀∃∇: 79% and 20% too wide, a visible gap after ∀). `advance` is that
# face's measured advance (em), what widths count. Left to the fallback: ∂ (Lato's is as high
# and on the axis; CMMI's slanted ∂ was never measured italic), → and ⟶ (STIX Two Math's no
# nearer), ℝℕℤℂ (Lato's own are nearest). Read back as their run (deck_ir.capitals_as_their_runs).
OperatorFaceName = Literal["STIX Two Math", "Libertinus Math", "Noto Sans Math"]


@dataclass(frozen=True, kw_only=True)
class OperatorFace:
    face: OperatorFaceName
    advance: float  # em: Slides' advance of the operator in `face`


def _stix(advance: float) -> OperatorFace:
    return OperatorFace(face="STIX Two Math", advance=advance)


def _libertinus(advance: float) -> OperatorFace:
    return OperatorFace(face="Libertinus Math", advance=advance)


OPERATOR_FACES: dict[str, OperatorFace] = {
    # TeX (height, centre em, advance) -> the face's (height %, centre em off, advance em); Lato's in []
    "⊤": _stix(0.714),         # \top      +0%  0.000 [-38%] (Noto Sans Symbols as near: one face fewer)
    "⊥": _stix(0.714),         # \bot      +2% +0.008 [+5% +0.032, 0.996 em]
    "∈": _stix(0.714),         # \in       +3% +0.008 [-14% +0.105, 0.996 em]
    "∉": _stix(0.720),         # \notin    -9% +0.008 [-21% +0.112]
    "⊂": _stix(0.714),         # \subset   +3% +0.008 [+3% +0.105]
    "⊆": _stix(0.714),         # \subseteq -2% +0.008 [-15% +0.105]
    "∪": _stix(0.630),         # \cup      -5% -0.032 [+11% +0.064]
    "∩": _stix(0.636),         # \cap      -5% -0.032 [+21% +0.080]
    "∀": _stix(0.568),         # \forall   -5%  0.000 [-5% +0.016, 0.996 em against TeX's 0.555]
    "∃": _stix(0.568),         # \exists   -2% -0.008 [-5%  0.000, 0.996 em against TeX's 0.555]
    "∇": _stix(0.743),         # \nabla    -5% +0.016 [-7% +0.024, 0.996 em against TeX's 0.833]
    "∞": _stix(0.951),         # \infty    -4% +0.008 [-29% +0.080]
    "≤": _stix(0.714),         # \leq      -4%  0.000 [-30% +0.048]
    "≥": _stix(0.714),         # \geq      -4%  0.000 [-28% +0.056]
    "≠": _stix(0.720),         # \neq      -9% +0.008 [-47% +0.072]
    "≈": _stix(0.714),         # \approx  +12% -0.024 [-31% +0.064]
    "≡": _stix(0.714),         # \equiv    +4% +0.008 [+19% +0.105]
    "⇒": _stix(0.883),         # \Rightarrow +12% 0.000 [-6% +0.112]
    "↦": _stix(0.945),         # \mapsto  -22% +0.008 [-41% +0.104]
    "·": _stix(0.276),         # \cdot     +0% +0.016 [+29% +0.048]
    "∑": _stix(0.934),         # \sum (text style) +3% +0.007 [-11% +0.015, 0.681 em against 1.055]
    "⊙": _libertinus(0.731),   # \odot     -5%  0.000 [-32% +0.105] (STIX Two Math's +15%)
    "⊗": _libertinus(0.731),   # \otimes   -5%  0.000 [-32% +0.105]
    "⊕": _libertinus(0.731),   # \oplus    -5%  0.000 [-32% +0.105]
    "∏": _libertinus(1.001),   # \prod     -2% -0.001 [-11% +0.015, 0.681 em against 0.944]
    "∫": _libertinus(0.501),   # \int      -1% +0.007 [-19% +0.023]
    "×": OperatorFace(face="Noto Sans Math", advance=0.568),  # \times -7% +0.016 [-7% +0.080]
}
LETTER_FACE_NAMES = frozenset({CALLIGRAPHIC_FACE} | {face for _, face in LETTER_FACES} |
                              {o.face for o in OPERATOR_FACES.values()})


def script_capital(c: str) -> bool:
    """A script capital, regular (𝒜, ℒ) or bold (𝓐)."""
    return c in SCRIPT_LETTERLIKE or 0x1D49C <= ord(c) <= 0x1D4B5 or 0x1D4D0 <= ord(c) <= 0x1D4E9


@lru_cache(maxsize=None)
def math_operator_faces(font: str) -> bool:
    """Whether a run in PDF font `font` writes its operators in their OPERATOR_FACES face: a TeX
    math font's run (CMSY, Latin Modern Math, txsys, ...), which Slides sets in Lato or PT Serif
    (FONT_FOR_FAMILY), the faces the probe measured; never a text font's (a footline's 'A · B', a
    T2A Type 3 font's Ч read as ×), nor one set in a Google font of its own (Fira Math in Fira
    Sans: `google_font`), whose operators nobody measured."""
    return font_info(font).family == "math" and google_font(font) is None


def written_face(c: str, font: str) -> str | None:
    """The face emit writes character `c` of a run in PDF font `font` in when it is not the run's
    own (emit_metrics.letter_faces): a script capital's `letter_face`, a math operator's
    OPERATOR_FACES face; None for any other."""
    if script_capital(c):
        return letter_face(font)
    operator = OPERATOR_FACES.get(c)
    return operator.face if operator is not None and math_operator_faces(font) else None


def face_advance(c: str, face: str) -> float | None:
    """Slides' advance (em) of `c` in `face` where `face` is one emit writes `c` in (written_face):
    the capitals' mean, an operator's measured advance; None otherwise."""
    if script_capital(c):
        return LETTER_FACE_ADVANCE_EM.get(face)
    operator = OPERATOR_FACES.get(c)
    return operator.advance if operator is not None and operator.face == face else None


def written_advance(c: str, font: str) -> float | None:
    """Slides' advance (em) of `c` in a run of PDF font `font` when emit writes it in a face of its
    own (written_face); None when it is set in the run's face."""
    face = written_face(c, font)
    return None if face is None else face_advance(c, face)


def letter_face(font: str) -> str | None:
    """The face the script capitals of a run in PDF font `font` are written in (LETTER_FACES, else
    CALLIGRAPHIC_FACE); None where the run is set in a Google math face, which has its own."""
    google = google_font(font)
    if google is not None and "Math" in google[0]:
        return None
    key = re.sub(r"[^A-Z0-9]", "", font.split("+", 1)[-1].upper())
    return next((face for prefix, face in LETTER_FACES if key.startswith(prefix)), CALLIGRAPHIC_FACE)


def kpfonts_face(base: str) -> FontInfo | None:
    """The face a kpfonts Type 1 name (`KPFONTS_RE`, without its subset tag) says, e.g.
    'Sf-Kp-Medium-Slant_167' -> bold italic sans, 'Kp--M-Italic' -> math; None for any other name."""
    m = KPFONTS_RE.fullmatch(base)
    if m is None:
        return None
    kind, _, rest = m.groups()
    if re.match(r"-?M-", rest):  # Kp--M-Italic, Kp-Light-M-Sy-Regular (Kp-Light-Medium is no math)
        return plain_face("math")
    words = re.split(r"[-_]", rest.lower())
    return FontInfo(family="sans" if kind == "Sf-" else "mono" if kind == "Tt-" else "serif",
                    bold=any(w.startswith("medium") for w in words),
                    italic=any("italic" in w or w == "slant" for w in words),
                    smallcaps=any("smallcaps" in w or w == "sc" for w in words), design_size=None)


@lru_cache(maxsize=None)
def font_info(name: str) -> FontInfo:
    base = base_name(name)
    key = re.sub(r"[^A-Z0-9]", "", base.upper())
    if ICON_FONT_RE.search(key):
        return plain_face("icon")
    if key.startswith(MATH_PREFIXES) or "MATH" in key:
        return plain_face("math")
    kp = kpfonts_face(base)
    if kp is not None:
        return kp

    m = CM_NAME_RE.fullmatch(key)
    if m and m.group(1) in CM_VARIANTS:
        return variant_face(CM_VARIANTS[m.group(1)], float(m.group(2)))
    m = CBGREEK_RE.fullmatch(key)
    if m:
        face, series, shape, size = m.groups()
        family = "mono" if face == "T" or face == "L" and series in "TJ" else "sans" if face in "SL" else "serif"
        return FontInfo(family=family, bold=series in "XBW", italic=shape in "IOLE", smallcaps=shape == "C",
                        design_size=int(size) / 100)
    m = EC_NAME_RE.fullmatch(key)
    if m and m.group(2) in EC_VARIANTS:
        return variant_face(EC_VARIANTS[m.group(2)], int(m.group(3)) / 100)
    m = CM_BRIGHT_RE.fullmatch(key)
    if m and m.group(1) in CM_BRIGHT_VARIANTS:
        family, bold, italic, smallcaps = CM_BRIGHT_VARIANTS[m.group(1)]
        return FontInfo(family=family, bold=bold, italic=italic, smallcaps=smallcaps, design_size=None)

    # Latin Modern (LMSans10-Bold, LMRomanCaps10-Regular, LMMono10-Italic, ...) and
    # anything else: read the class and the style from the name.
    size = re.search(r"(\d+(?:\.\d+)?)", base)
    design = float(size.group(1)) if size and base.startswith("LM") else None
    lower = base.lower()
    family_part, _, style = lower.partition("-")
    family_part = family_part.replace(" ", "").replace("_", "")
    m = LIBERTINE_RE.fullmatch(key)
    if m:  # LinBiolinumTBO: Type 1 (T), bold (B), oblique (O)
        face, variant, _, weight, slant = m.groups()
        return FontInfo(family="mono" if variant == "M" else "sans" if face == "BIOLINUM" else "serif",
                        bold=bool(weight), italic=bool(slant), smallcaps=False, design_size=None)
    if any(k in lower for k in ("mono", "courier", "consol", "typewriter")) or re.search(r"(?<!uni)code", lower) \
            or family_part.startswith(MONO_FAMILIES) or key.startswith("LMTT") or TEX_TT_RE.fullmatch(key):
        family = "mono"
    elif (any(k in lower for k in ("sans", "gothic", "grotesk", "grotesque")) or family_part.startswith(SANS_FAMILIES)) \
            and "slab" not in family_part and "serif" not in family_part:  # Roboto Slab, Noto Serif
        family = "sans"
    else:
        family = "serif"
    words = re.findall(r"[a-z]+", style)
    return FontInfo(
        family=family,
        bold=any(k in lower for k in ("bold", "black", "heavy", "demi", "semibold", "dark"))
        # URW's Medi is Times' bold (NimbusRomNo9L-Medi, -MediItal); Medium is not bold
        or any(w.startswith("medi") and not w.startswith("medium") for w in words),
        # URW's Ital / Obli (URWPalladioL-Ital, NimbusSanL-ReguItal), Adobe's It (MinionPro-BoldIt)
        italic=any(k in lower for k in ("italic", "oblique", "slant", "kursiv"))
        or any(k in style for k in ("ital", "obli")) or style.endswith("it"),
        # LMRomanCaps10, TeXPalladioL-SC, Palatino-RomanSC, MinionPro-SmallCaps
        smallcaps="caps" in lower or style.endswith("sc") or "smcp" in lower,
        design_size=design,
    )
