"""Optional content as PDFium draws a page: which objects a layer the document opens with off
leaves out (CPDF_OCContext in its View usage, which FPDF_RenderPageBitmap renders with).

PDFium's API says nothing of it: its text page and its object list hold an off layer's glyphs and
paths like any other, and only a render leaves them out. ocgx2's `\\begin{ocg}{Answer}{ans}{0}`
(a white box and the word 'Answer' over a diagram, shown on a click) read as an opaque cover that
buried the diagram and as native text the PDF never shows; animate's `method=ocg` frames, each a
form with its own /OC and a white background, buried every frame but the last one, hidden.

An object is left out when an /OC sequence open around it (`/OC /name BDC`, the name a
/Properties entry: CPDF_ContentMarkItem::kPropertiesDict; a dictionary written in the stream does
not count) names a group or membership dictionary that is off, or, for a form or an image, when
its own dictionary's /OC is (ProcessForm, CPDF_ImageRenderer). A form left out takes what it holds
with it. Measured on PDFium's renders (`tests/test_optional_content.py`): /Usage /View /ViewState
decides before the configuration (and /Design does not count), the configuration is the first of
/Configs whose /Intent is View or All, else /D, a group the /OCGs list lacks is on, and a
membership dictionary's /OCGs entries that are no dictionaries are passed over."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..api import OBJ_FORM, OBJ_IMAGE
from .syntax import Name, PdfArray, PdfDict, PdfObject, Stream, String

if TYPE_CHECKING:
    from .content import PObj
    from .document import PdfFile

VE_DEPTH = 32  # CPDF_OCContext::GetOCGVE: deeper visibility expressions are off
USAGE = "View"  # FPDF_RenderPageBitmap's usage type without FPDF_PRINTING


class Layers:
    """CPDF_OCContext for one document in the View usage: whether an optional content group or
    membership dictionary is on, each group's state worked out once (GetOCGVisible's cache), by
    the dictionary's identity (a cached dictionary is the file's one object)."""

    def __init__(self, pdf: PdfFile) -> None:
        self.pdf = pdf
        self._states: dict[int, tuple[PdfDict, bool]] = {}   # id(group) -> (group, on); the group held

    # ---- what PDFium's dictionary getters answer

    def _string(self, value: PdfObject) -> str:
        """GetString of a value (references followed): a name's text, a string's bytes."""
        v = self.pdf.resolve(value)
        if isinstance(v, Name):
            return str(v)
        if isinstance(v, String):
            return bytes(v).decode("latin-1")
        return ""

    def _string_for(self, d: PdfDict, key: str, default: str) -> str:
        """GetByteStringFor(key, default): the default only when the key is not there."""
        return self._string(d[key]) if key in d else default

    def _dict(self, value: PdfObject) -> PdfDict | None:
        """GetDict of a value: a dictionary, or a stream's."""
        v = self.pdf.resolve(value)
        if isinstance(v, Stream):
            return v.dict
        return v if isinstance(v, dict) else None

    def _array(self, d: PdfDict, key: str) -> PdfArray | None:
        v = self.pdf.resolve(d.get(key))
        return v if isinstance(v, list) else None

    def _contains(self, array: PdfArray | None, target: PdfDict) -> bool:
        """CPDF_Array::Contains: an item that is (or refers to) that very object."""
        return array is not None and any(self.pdf.resolve(v) is target for v in array)

    def _intent(self, d: PdfDict, element: str, default: str) -> bool:
        """HasIntent: whether /Intent names `element` or All; `default` when there is none."""
        intent = self.pdf.resolve(d.get("Intent"))
        if intent is None:
            return element == default
        if isinstance(intent, list):
            return any(self._string(v) in ("All", element) for v in intent)
        return self._string(intent) in ("All", element)

    # ---- CPDF_OCContext

    def _config(self, group: PdfDict) -> PdfDict | None:
        """GetConfig: the configuration a group listed in /OCProperties /OCGs is read in."""
        props = self._dict(self.pdf.catalog.get("OCProperties"))
        if props is None or not self._contains(self._array(props, "OCGs"), group):
            return None
        config = self._dict(props.get("D"))
        for item in self._array(props, "Configs") or ():
            found = self._dict(item)
            if found is not None and self._intent(found, USAGE, ""):
                return found
        return config

    def _from_config(self, group: PdfDict) -> bool:
        """LoadOCGStateFromConfig: /BaseState, then /ON, then /OFF, then an /AS usage application
        for the View event whose own /View dictionary says /ViewState."""
        config = self._config(group)
        if config is None:
            return True
        state = self._string_for(config, "BaseState", "ON") != "OFF"
        if self._contains(self._array(config, "ON"), group):
            state = True
        if self._contains(self._array(config, "OFF"), group):
            state = False
        for item in self._array(config, "AS") or ():
            usage = self._dict(item)
            if usage is None or self._string_for(usage, "Event", USAGE) != USAGE \
                    or not self._contains(self._array(usage, "OCGs"), group):
                continue
            said = self._dict(usage.get(USAGE))
            if said is not None:
                state = self._string_for(said, USAGE + "State", "") != "OFF"
        return state

    def _group_state(self, group: PdfDict) -> bool:
        """LoadOCGState: a group meant for no viewing is on; its own /Usage /View /ViewState
        decides before the configuration."""
        if not self._intent(group, USAGE, USAGE):
            return True
        usage = self._dict(group.get("Usage"))
        said = self._dict(usage.get(USAGE)) if usage is not None else None
        if said is not None and USAGE + "State" in said:
            return self._string(said[USAGE + "State"]) != "OFF"
        return self._from_config(group)

    def group_on(self, group: PdfDict) -> bool:
        """GetOCGVisible."""
        key = id(group)
        if key not in self._states:
            self._states[key] = (group, self._group_state(group))
        return self._states[key][1]

    def _expression(self, expression: PdfArray, level: int) -> bool:
        """GetOCGVE: a visibility expression, [/Not x], [/And x ...] or [/Or x ...]."""
        if level > VE_DEPTH:
            return False
        op = self._string(expression[0]) if expression else ""
        r = self.pdf.resolve
        if op == "Not":
            operand = r(expression[1]) if len(expression) > 1 else None
            if isinstance(operand, dict):
                return not self.group_on(operand)
            if isinstance(operand, list):
                return not self._expression(operand, level + 1)
            return False
        if op not in ("Or", "And"):
            return False
        value = False
        for i, item in enumerate(expression[1:], 1):
            v = r(item)
            if v is None:
                continue
            on = self.group_on(v) if isinstance(v, dict) else \
                self._expression(v, level + 1) if isinstance(v, list) else False
            value = on if i == 1 else (value or on) if op == "Or" else (value and on)
        return value

    def _membership(self, d: PdfDict) -> bool:
        """LoadOCMDState: /VE when it is an array, else /OCGs under the /P policy."""
        expression = self._array(d, "VE")
        if expression is not None:
            return self._expression(expression, 0)
        policy = self._string_for(d, "P", "AnyOn")
        groups = self.pdf.resolve(d.get("OCGs"))
        if isinstance(groups, dict):
            return self.group_on(groups)
        if not isinstance(groups, list):
            return True
        state = policy in ("AllOn", "AllOff")
        seen = False
        for item in groups:
            group = self._dict(item)
            if group is None:
                continue
            seen = True
            on = self.group_on(group)
            if policy == "AnyOn" and on or policy == "AnyOff" and not on:
                return True
            if policy == "AllOn" and not on or policy == "AllOff" and on:
                return False
        return not seen or state

    def on(self, d: PdfDict | None) -> bool:
        """CheckOCGDictVisible: a group (/Type /OCG, the default) or a membership dictionary."""
        if d is None:
            return True
        if self._string_for(d, "Type", "OCG") == "OCG":
            return self.group_on(d)
        return self._membership(d)

    def _groups(self, d: PdfDict) -> list[PdfDict]:
        """The groups a membership dictionary names: its /VE's leaves, else its /OCGs."""
        r = self.pdf.resolve
        out: list[PdfDict] = []
        todo: list[PdfObject] = [d.get("VE") if "VE" in d else d.get("OCGs")]
        while todo and len(out) < 64:
            v = r(todo.pop(0))
            if isinstance(v, dict):
                out.append(v)
            elif isinstance(v, list):
                todo.extend(v)
        return out

    def name(self, d: PdfDict) -> str:
        """What a viewer's layer list calls an optional content dictionary that is off: a group's
        /Name; for a membership dictionary, the names of its groups that are off (all of them when
        none is: an /AllOff one is off because they are on), joined by ', '."""
        if self._string_for(d, "Type", "OCG") == "OCG":
            return self._string(d.get("Name"))
        groups = self._groups(d)
        off = [g for g in groups if not self.group_on(g)] or groups
        return ", ".join(dict.fromkeys(self._string(g.get("Name")) for g in off))

    def leaves_out(self, obj: PObj) -> str | None:
        """What leaves this object out on its own account as a render draws the page
        (CheckPageObjectVisible, then a form's or an image's /OC), by its `name`; None when
        nothing does. What a form holds goes with it."""
        for item in obj.marks:
            if item.tag == b"OC" and item.holder is not None:
                d = item.param()
                if d is not None and not self.on(d):
                    return self.name(d)
        if obj.type in (OBJ_FORM, OBJ_IMAGE) and obj.stream is not None:
            own = obj.stream if isinstance(obj.stream, dict) else obj.stream.dict
            oc = self._dict(own.get("OC"))
            if oc is not None and not self.on(oc):
                return self.name(oc)
        return None

    def names_off(self, resources: PdfObject) -> bool:
        """Whether a page whose resources these are names optional content that is off: a
        /Properties entry (what an /OC sequence names) or an image's or form's /OC, in them or in
        a form's they hold. Read without the content, as `painted.names_patterns`: nothing else
        can leave an object out. ocgx2's footline layer on every page, or an Illustrator figure's
        layers, all on, name none: such a page was parsed a second time for nothing (a page of
        6000 pgfplots marks under a footline layer, objects() 0.04 -> 0.60 s)."""
        r = self.pdf.resolve
        seen: set[int] = set()
        todo: list[PdfObject] = [resources]
        while todo:
            res = r(todo.pop())
            if not isinstance(res, dict) or id(res) in seen:
                continue
            seen.add(id(res))
            properties = r(res.get("Properties"))
            if isinstance(properties, dict) and any(not self.on(self._dict(v)) for v in properties.values()):
                return True
            xobjects = r(res.get("XObject"))
            if not isinstance(xobjects, dict):
                continue
            for value in xobjects.values():
                stream = r(value)
                if not isinstance(stream, Stream):
                    continue
                oc = self._dict(stream.dict.get("OC"))
                if oc is not None and not self.on(oc):
                    return True
                if r(stream.dict.get("Subtype")) == "Form":
                    todo.append(stream.dict.get("Resources"))
        return False


def layers_off(objects: list[PObj]) -> list[str | None]:
    """For each of a page's objects (`content.Parser`'s, in order: a form before what it holds),
    None when it shows as the document opens, else the name of the layer that leaves it out:
    its own (`PObj.left_out`, which the parser sets from `Layers.leaves_out`), else that of the
    form it is drawn in."""
    out: dict[int, str | None] = {}
    names: list[str | None] = []
    for o in objects:
        name = o.left_out if o.left_out is not None else \
            out.get(id(o.parent)) if o.parent is not None else None
        out[id(o)] = name
        names.append(name)
    return names
