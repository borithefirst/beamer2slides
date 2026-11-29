"""What one page's classification knows, declared once: the state `PageClassifier`'s mixins share.

Every mixin inherits from `PageState`, one after the other in the order they call each other
(tables, graphics, lines, paragraphs, figures, reasons, then `PageClassifier`), so each method
sees, typed, every attribute and every method of the mixins before it. An attribute is set here
to its empty value and filled by the step that finds it (`analyse_graphics`, `classify`...): a
method run before that step (a test's `build_lines` on a bare page) reads nothing rather than
failing on a missing attribute.

The records the steps pass between them (panels, their frames, a table's rules) are frozen
dataclasses; what becomes deck.json is built as `ir.py` says, elsewhere.
"""

from dataclasses import dataclass
from typing import Literal

from .classify_model import Line, Paragraph, Rect, Span
from .ir import DiagramElement, ImageElement
from .raw_types import RawColor, RawDrawing, RawImage, RawPage

Refusal = Literal[
    "too_large",            # the cluster is most of the page (or more): left in the background
    "over_text",            # drawn over native text: an overlay or nothing
    "image_inside",         # a raster image (or a shading) among the drawings
    "other_text",           # text inside that is none of its labels
    "unreadable_path",      # a drawing whose path extract could not read
    "see_through",          # opacity or a soft mask (a shadow)
    "clipped",              # a drawing its clip cuts: its path reaches past what shows (extract._drawing)
    "curve",                # a stroked line with Bezier segments (bend, in/out, loops, braces)
    "unknown_shape",        # a closed path that is no node shape we know
    "rotated_node",         # a turned node whose words stand level (shape border rotate) or a turned card
    "no_nodes",             # lines and labels only
    "nodes_cross",          # nodes overlapping without nesting (a Venn diagram)
    "loose_arrow_tip",      # an arrow head at no line's end
    "math_label",           # a label with a big operator, a fraction or a radical
    "icon_label",           # a label in an icon font, or with no Unicode
    "rotated_label",        # a label set vertically or upside down, or sloped in an upright node, across a
                            # turned one, or in two directions in one node (classify_figures.sloped_labels)
    "too_many_rectangles",  # a QR code, a pixel grid
    "splits_cells",         # a ruled grid table_from could not read
    "at_words",             # strokes ending at words outside it (a callout's arrow): an overlay anchored to them
    "form_field",           # a form field drawn as printed (an animation's poster frame, `pdf.printed`)
]
"""Why a figure cluster did not become a native diagram (`DiagramRefusal`)."""
REFUSALS: tuple[Refusal, ...] = (
    "too_large", "over_text", "image_inside", "other_text", "unreadable_path", "see_through", "clipped", "curve",
    "unknown_shape", "rotated_node", "no_nodes", "nodes_cross", "loose_arrow_tip", "math_label", "icon_label",
    "rotated_label", "too_many_rectangles", "splits_cells", "at_words", "form_field")
"""Every `Refusal`, to read one back from JSON (`tests/test_diagram_score.py` holds them equal)."""


@dataclass(frozen=True, kw_only=True)
class DiagramRefusal:
    """A figure cluster that stays a picture (or in the background) instead of becoming a
    diagram, and why: what an experiment on diagrams counts (`devtools/diagram_score.py`).
    `detail` names the drawing or label that decided it."""
    box: Rect
    reason: Refusal
    detail: str


@dataclass(frozen=True, kw_only=True)
class Drafted:
    """A figure cluster read as a diagram (`classify_figures.diagram_from`), and the pictures it
    holds: logos and photos in or between its boxes, icon-font glyphs, and a box's label of math
    no run can say (a fraction, a big operator). They are image elements anchored to the diagram,
    which emit groups with the box each lies in (`emit_diagrams.diagram_requests_of`)."""
    diagram: DiagramElement
    pictures: list[ImageElement]


@dataclass(frozen=True, kw_only=True)
class Frame:
    """The rules drawn around a box (`frame_of`): an \\fcolorbox's, a listing's frame=single."""
    color: RawColor
    width: float
    sides: str
    """Which of 'l', 't', 'r', 'b' are drawn."""
    box: list[float]
    """[left, top, right, bottom]: the rules' centre lines (the box's edge where a side is missing)."""
    rules: list[list[float]]
    """Each side's pieces joined where they touch, as boxes."""
    ids: list[str]
    """The drawings the frame is made of (and rules in the fill's own colour over it)."""


@dataclass(frozen=True, kw_only=True)
class BareFrame:
    """Rules closing a rectangle around code with nothing filled under them (`rule_frames`)."""
    bbox: Rect
    frame: Frame
    id: str
    """Its first rule's drawing."""


@dataclass(frozen=True, kw_only=True)
class Panel:
    """A filled box text may stand on (a beamer block, a theme bar, a wide image), or a bare
    frame's box. `slide["panels"]` lists them; a text element names its own by index."""
    bbox: Rect
    fill: RawColor | None
    id: str
    """The drawing (or image) it is."""
    rounded: bool
    corners: dict[str, float]
    opacity: float
    image: bool
    frame: Frame | None
    tiles: list[str]
    """The drawings of a stack of fills painted as this one (a listing's line bands)."""


@dataclass(frozen=True, kw_only=True)
class Rule:
    """A horizontal or vertical rule of a table (or one that may be): its box, colour, thickness."""
    rect: Rect
    color: RawColor
    weight: float


@dataclass(frozen=True, kw_only=True)
class Fill:
    """A table's cell shading (\\rowcolor, \\cellcolor)."""
    rect: Rect
    color: RawColor


@dataclass(frozen=True, kw_only=True)
class StandingFigure:
    """A figure standing on a caption whose first lines its box held as labels, the lines given
    back to the caption before paragraphs (`release_held_captions`): `figures` makes it a plain
    picture under its whole caption, not an overlay of the words it now reaches into."""
    drawing: Rect
    """The figure's graphics (no labels)."""
    caption: frozenset[str]
    """The caption's span ids: the lines given back and the line its strokes met."""


PathKey = tuple[float, ...]
"""A graphic's box as `Rect.as_list` rounds it: how `graphic_paths` finds its drawing."""


class PageState:
    """The page (`raw`), its body size and size, and what each step has found on it so far."""

    def __init__(self, raw: RawPage, body: float) -> None:
        self.raw: RawPage = raw
        self.body: float = body
        self.W: float = raw["size"][0]
        self.H: float = raw["size"][1]
        # graphics (analyse_graphics)
        self.panels: list[Panel] = []
        self.regions: list[Rect] = []
        """Figure regions: clusters of graphics."""
        self.raster_regions: list[Rect] = []
        """The regions of raster images with no drawing, rule or icon glyph in or near them
        (`PHOTO_CLEAR_EM`): photos, whose labels are their own pixels (`assign_reasons`)."""
        self.photo_regions: list[Rect] = []
        """The regions of raster images alone, drawings neither in nor touching them: two of a
        figure's size join into one figure only where they touch (`figures`)."""
        self.bars: list[Rect] = []
        """Fraction bars and radical overbars."""
        self.formulas: list[Rect] = []
        """The boxes of structural formulas: bonds, strokes and atoms (`chemical_bonds`)."""
        self.small_images: list[tuple[RawImage, Rect]] = []
        self.decorations: list[Rect] = []
        self.decoration_paths: dict[PathKey, RawDrawing] = {}
        """A decoration's box -> the drawing it is, for those drawn as paths (`artwork_at`)."""
        self.graphics: list[Rect] = []
        self.graphic_drawings: dict[str, Rect] = {}
        """Drawing id -> box, for the drawings among the graphics."""
        self.graphic_paths: dict[PathKey, RawDrawing] = {}
        """A graphic's box -> its drawing."""
        self.table_rules: list[list[Rule]] = []
        """Groups of two or more horizontal rules of one extent."""
        self.frames: dict[str, Frame] = {}
        """A fill's drawing id -> the frame drawn around it."""
        self.frame_ids: set[str] = set()
        self.bare_frames: list[BareFrame] = []
        self.analysed: bool = False
        """Whether `analyse_graphics` has run: `artwork_of` knows nothing before."""
        self.furniture: frozenset[str] = frozenset()
        """Ids of the page's spans that are the deck's furniture (`classify.furniture`): small text
        in the header or footer band drawn at the same place on most frames. Empty for a page
        classified alone."""
        self.doc_title: str = ""
        """The document's title (the PDF's metadata) on the deck's first two pages, where a title
        page may show it (`classify.mark_title_page`): the box spelling it whole takes no more
        paragraphs (`build_boxes`). Empty elsewhere and for a page classified alone."""
        self._artwork: list[tuple[Rect, bool]] | None = None
        self.title_bridges: list[Rect] = []
        """What joins a plot's title to its plot (`axis_titles`)."""
        self.column_bridges: list[Rect] = []
        """What joins a column of axis labels to its plot (`axis_label_column`)."""
        self.standing: list[StandingFigure] = []
        """Figures whose caption lines were given back to the caption (`release_held_captions`)."""
        # decorations on words (text_decorations, underscores)
        self.decor_ids: set[str] = set()
        self.decor_rects: dict[str, list[Rect]] = {}
        """Span id -> the drawings styling it (underlines, strikes, highlights)."""
        # lines and their reasons (assign_reasons)
        self.spans_by_id: dict[str, Span] = {}
        self.inline_pictures: dict[str, str] = {}
        """A raster image's stand-in span in the line TeX set it in -> the image's id
        (`join_inline_pictures`): a hole whose picture is the image."""
        self.all_lines: list[Line] = []
        self._word_graphics: list[Rect] | None = None
        self.name_limits: dict[str, Line] = {}
        """Id of a span holding an operator name (\\max, \\arg\\min) -> the line of the limit set
        under it (`operator_name_limits`): the name is a big operator, as a CMEX glyph is."""
        # paragraphs (build_paragraphs)
        self.text_margin: float = 0.0
        self.hfill_pieces: dict[int, Line] = {}
        """Id of a line -> the piece an \\hfill pushed to the right end of its row."""
        self.hfill_hosts: set[int] = set()
        """Ids of those pieces."""
        self.join_indent: float = 0.0
        self.built_paragraphs: list[Paragraph] = []
        self.centred_cuts: set[int] = set()
        """Ids of the lines on either side of a break between centred lines that was no wrap
        (`centred_break`): the paragraphs they end and start keep their lines (`text_element`)."""
        # elements (classify)
        self.line_owner: dict[int, tuple[str, str]] = {}
        """Id of a line -> (its text element's id, its paragraph's alignment)."""
        self.hole_boxes: list[Rect] = []
        self.bullet_boxes: list[Rect] = []
        self.icon_bullets: list[Rect] = []
        """Item labels that became pictures."""
        self.diagram_refusals: list[DiagramRefusal] = []
        """Figure clusters that did not become native diagrams, and why (`figures`)."""
