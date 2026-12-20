"""Driver interface.

Everything here is called from the agent's single worker thread, with one exception:
stop_mark() is called from a request thread while mark() blocks on the worker
(spec section 5, responsibilities). Implementations must allow exactly that.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ...common.align import ALIGN_POINTS, placed_box  # noqa: F401 - part of the driver interface


class DriverError(Exception):
    """A DLL call returned an error code, or the board is gone."""

    def __init__(self, call: str, code: int, message: str = ""):
        self.call = call
        self.code = code
        super().__init__("%s returned %d%s" % (call, code, (": " + message) if message else ""))


@dataclass
class TextObject:
    name: str
    # True if SIC Laser PC fills this object itself (serial number, date, time).
    # None when the driver cannot tell. Spec section 7: such objects block activation.
    variable: Optional[bool] = None
    text: Optional[str] = None
    # A text object in a barcode font (Data Matrix, QR, Code 128, ...). None = the DLL cannot tell.
    barcode: Optional[bool] = None
    # Font settings of the object, TEXT_FONT_FIELDS -> value (sizes in mm, angle in degrees as the
    # SDK gives it). None = the DLL cannot tell.
    font: Optional[Dict] = None


# What lmc1_GetTextEntParam2 reports for a text object, in its order.
TEXT_FONT_FIELDS = ("font", "height", "width", "angle", "char_space", "line_space", "space_width", "equal_width")

# Red light: "frame" traces the box around the layout (lmc1_RedLightMark), "contour" the shapes
# themselves (lmc1_RedLightMarkContour); with an object name only that object is shown.
RED_LIGHT_MODES = ("frame", "contour")

# Font kinds of lmc1_GetFontRecord (2018 manual p. 16, FONTATB_*).
FONT_KINDS = {0x1: "jcz", 0x2: "truetype", 0x4: "dotmatrix", 0x8: "barcode", 0x10: "shx"}


@dataclass
class Entity:
    """One object of the loaded .ezd, named or not (for the layout checks on upload)."""
    index: int
    name: str                            # "" = unnamed
    text: Optional[bool] = None          # a text object? None = the DLL cannot tell
    box: Optional[List[float]] = None    # [min x, min y, max x, max y] in field mm; None = unknown
    pen: Optional[int] = None            # pen number 0..255; None = unknown


# The laser settings of a pen, in the order and with the C types lmc1_GetPenParam writes them
# (checked in the laser's own MarkEzd.dll, docs/sdk-notes.md "Pen parameters"). Units as the SDK:
# speeds mm/s, power % (0-100), current A, frequency Hz, Q pulse and delays µs, point time ms.
PEN_FIELDS = (
    ("loops", "int"), ("speed", "double"), ("power", "double"), ("current", "double"), ("freq", "int"),
    ("q_pulse", "double"), ("start_tc", "int"), ("laser_off_tc", "int"), ("end_tc", "int"), ("poly_tc", "int"),
    ("jump_speed", "double"), ("jump_pos_tc", "int"), ("jump_dist_tc", "int"), ("end_comp", "double"),
    ("acc_dist", "double"), ("point_time", "double"), ("pulse_point", "BOOL"), ("pulse_num", "int"),
    ("fly_speed", "double"),
)


@dataclass
class Pen:
    """One pen of the loaded .ezd: its settings travel with the template file."""
    no: int
    params: Dict[str, float]             # PEN_FIELDS name -> value
    name: Optional[str] = None           # None = the DLL cannot tell
    disabled: Optional[bool] = None      # True: objects with this pen are not marked; None = unknown
    color: Optional[str] = None          # "#rrggbb" as SIC Laser PC shows the pen; None = unknown
    # Settings only lmc1_GetPenParam2 reports (PEN_EXTRA_FIELDS); shown, never written. None = unknown.
    extra: Optional[Dict] = None


# Read with lmc1_GetPenParam2 on top of PEN_FIELDS: wobble (a small circle along the path, for
# wider or deeper lines) and the SPI laser's waveform.
PEN_EXTRA_FIELDS = (("wobble", "BOOL"), ("wobble_diameter", "double"), ("wobble_distance", "double"),
                    ("spi_wave", "int"))


@dataclass
class TestText:
    """One text object of a generated test .ezd: centred on (x, y) mm."""
    __test__ = False  # not a pytest class

    name: str
    text: str
    x: float = 0.0
    y: float = 0.0


# The test template: two named text objects whose text is a placeholder, so the portal
# maps them to the columns tag / dn / pn on its own (README, "Placeholders in the design").
@dataclass
class LaidText:
    """One text object of a layout shipped with the program: starts at (x, y) mm (the middle of its
    left edge, as it reads), ANGLE degrees turned about that point. Scaled so that SAMPLE is LENGTH x
    HEIGHT mm in whatever font the DLL uses; TEXT is what the file then holds ("DN {dn}")."""
    name: str
    text: str
    sample: str
    x: float
    y: float
    length: float
    height: float
    angle: float = 0.0
    pen: int = 0


TEST_TEXTS = [TestText("TAG", "{tag}", 0.0, 2.0), TestText("DN", "DN{dn} PN{pn}", 0.0, -2.0)]


class Driver(abc.ABC):
    name = "base"
    #: Whether set_offset() can move the whole layout (needed to mark several plates in one run).
    layout_supported = False
    #: Red-light modes red_light_once() takes (RED_LIGHT_MODES); "frame" always works.
    red_light_modes: Tuple[str, ...] = ("frame",)
    #: Whether red_light_once() can show a single named object, and mark_entity() mark one.
    entity_supported = False

    def set_offset(self, dx: float, dy: float, angle_deg: float = 0.0, cx: float = 0.0, cy: float = 0.0) -> None:
        """Rotate the whole loaded layout by angle_deg about (cx, cy), then shift it by (dx, dy) mm,
        for the next red light or mark.

        Absolute, not cumulative: set_offset(0, 0) puts the layout back where the .ezd has it.
        """
        if dx or dy or angle_deg:
            raise DriverError("set_offset", -3, "this driver cannot move the layout")

    @abc.abstractmethod
    def initialise(self) -> None: ...

    @abc.abstractmethod
    def close(self) -> None: ...

    @abc.abstractmethod
    def load_ezd(self, path: str) -> None: ...

    def read_outputs(self) -> int:
        """The 16 output bits as last written."""
        raise DriverError("read_outputs", -3, "this driver has no outputs")

    def write_outputs(self, value: int) -> None:
        raise DriverError("write_outputs", -3, "this driver has no outputs")

    def make_test_file(self, path: str, objects: List[TestText]) -> None:
        """Write a new .ezd with these named text objects. Replaces what is loaded."""
        raise DriverError("make_test_file", -3, "this driver cannot create .ezd files")

    def new_file(self) -> None:
        """An empty layout instead of what is loaded, for add_text and save_ezd."""
        raise DriverError("new_file", -3, "this driver cannot create .ezd files")

    # -- editing the loaded file (template upload, DXF import); all optional -------------
    # Code -2 = this DLL lacks the function, -3 = this driver cannot do it: the board is fine.

    def name_unnamed_texts(self, prefix: str = "T") -> List[str]:
        """Give each unnamed text object of the loaded file a free name PREFIX1, PREFIX2, ...
        (in memory; save_ezd writes them). Returns the names given, in object order."""
        raise DriverError("name_unnamed_texts", -3, "this driver cannot name objects")

    def entities(self) -> List[Entity]:
        """Every object of the loaded file, with size and pen where the DLL can tell."""
        return [Entity(i, o.name, True) for i, o in enumerate(self.text_objects())]

    def save_ezd(self, path: str) -> None:
        """Write what is loaded (with any names given) to PATH."""
        raise DriverError("save_ezd", -3, "this driver cannot save .ezd files")

    def add_file(self, path: str, name: str, x: float, y: float, align: int, ratio: float, pen: int,
                 hatch: bool) -> None:
        """Add a vector file (DXF, PLT, AI, ...) to what is loaded, as one object NAME: its ALIGN point
        (ALIGN_POINTS) on (x, y) mm, scaled by RATIO, marked with pen PEN, hatched or not."""
        raise DriverError("add_file", -3, "this driver cannot import files")

    # -- the template editor (in memory; save_ezd writes them). Objects by name, field mm. --

    def move_entity(self, name: str, dx: float, dy: float) -> None:
        """Shift object NAME by (dx, dy) mm."""
        raise DriverError("move_entity", -3, "this driver cannot move objects")

    def rotate_entity(self, name: str, cx: float, cy: float, angle_deg: float) -> None:
        """Turn object NAME about (cx, cy) by ANGLE_DEG degrees, counter-clockwise."""
        raise DriverError("rotate_entity", -3, "this driver cannot turn objects")

    def scale_entity(self, name: str, cx: float, cy: float, sx: float, sy: float) -> None:
        """Scale object NAME about (cx, cy) by sx, sy."""
        raise DriverError("scale_entity", -3, "this driver cannot scale objects")

    def entity_box(self, name: str) -> Optional[List[float]]:
        """[min x, min y, max x, max y] of object NAME in field mm, or None if unknown. Lends no
        names (unlike entities()), so it is safe between edits."""
        for e in self.entities():
            if e.name == name:
                return e.box
        return None

    def delete_entity(self, name: str) -> None:
        raise DriverError("delete_entity", -3, "this driver cannot delete objects")

    def rename_entity(self, name: str, new: str) -> None:
        """Rename the object NAME to NEW."""
        raise DriverError("rename_entity", -3, "this driver cannot rename objects")

    def name_entity(self, index: int, new: str) -> None:
        """Give the object at INDEX (unnamed ones too) the name NEW."""
        raise DriverError("name_entity", -3, "this driver cannot name objects")

    def set_entity_pen(self, name: str, pen: int) -> None:
        """Mark object NAME (and everything inside it) with pen PEN."""
        raise DriverError("set_entity_pen", -3, "this driver cannot change an object's pen")

    def add_text(self, name: str, text: str, x: float, y: float, align: int = 8, pen: int = 0) -> None:
        """Add a text object NAME: its ALIGN point (ALIGN_POINTS) on (x, y) mm, in the font and
        height set in SIC Laser PC for new text."""
        raise DriverError("add_text", -3, "this driver cannot add text")

    def pen(self, no: int) -> Pen:
        """Settings of pen NO (0..255) in the loaded file."""
        raise DriverError("pen", -3, "this driver cannot read pens")

    def set_pen(self, no: int, params: Dict[str, float]) -> None:
        """Write all PEN_FIELDS settings of pen NO into what is loaded (in memory: the next
        load_ezd of the file has its own values again). Also switches the pen on (the DLL does)."""
        raise DriverError("set_pen", -3, "this driver cannot write pens")

    @abc.abstractmethod
    def text_objects(self) -> List[TextObject]:
        """Named text objects of the currently loaded file."""

    @abc.abstractmethod
    def set_text(self, name: str, value: str) -> None: ...

    def check_text(self, value: str) -> Optional[str]:
        """Why VALUE cannot be passed to set_text (e.g. a character the DLL's code page lacks), or None.
        Checked when a job is loaded, so bad input is refused instead of faulting the board."""
        return None

    @abc.abstractmethod
    def preview_image(self, width: int = 600, height: int = 400) -> Optional[Tuple[bytes, str]]:
        """Rendered preview of the loaded job as (bytes, mime type), or None."""

    def curves(self) -> List[Tuple[int, List[List[float]]]]:
        """Every object of the loaded file as drawn lines: (pen, [[x, y], ...]) in field mm, texts
        and fills included. For the preview: a fixed marking (logo, curves, text on an arc) is
        drawn as it is, not as a box. Optional (-2/-3: this DLL or driver cannot)."""
        raise DriverError("curves", -3, "this driver cannot read the drawn lines")

    def layout_center(self) -> Optional[Tuple[float, float]]:
        """Centre of the loaded layout's named objects in field mm, or None if unknown.
        Used as the rotation centre of the alignment, so the plate turns about itself."""
        return None

    @abc.abstractmethod
    def red_light_once(self, mode: str = "frame", entity: Optional[str] = None) -> None:
        """One pass of the red-light outline. The agent loops it while in Preview.

        mode: one of red_light_modes. entity: show only this named object (needs entity_supported);
        with mode "contour" its shape, otherwise the box around it."""

    @abc.abstractmethod
    def mark(self) -> Optional[bool]:
        """Mark the loaded job; blocks until the mark ends or is stopped. Returns True when the
        mark was stopped before its end (by stop_mark or at the board itself), else False or None."""

    def mark_entity(self, name: str) -> Optional[bool]:
        """Mark only the named object of the loaded job; blocks and returns like mark()."""
        raise DriverError("mark_entity", -3, "this driver cannot mark a single object")

    # -- the board and the DLL (shown on the Station screen); all optional --------------

    def board_info(self) -> Dict:
        """What the DLL says about the board and laser: keys "laser_ready" (bool), "board_type"
        (int), "card_sn" (int), "demo" (bool: the DLL runs without its licence), "field_mm" (float:
        lens field size from the board's configuration). A key is left out if the DLL cannot tell."""
        return {}

    def fonts(self) -> List[Dict]:
        """Fonts the DLL knows: [{"name", "kinds": [FONT_KINDS values]}]."""
        raise DriverError("fonts", -3, "this driver cannot list fonts")

    def set_pen_disabled(self, no: int, disabled: bool) -> None:
        """Switch pen NO off (its objects are not marked) or on again, in what is loaded (memory only)."""
        raise DriverError("set_pen_disabled", -3, "this driver cannot switch pens off")

    # -- test burns for setting up the laser; block like mark() and stop with stop_mark() ---

    def mark_line(self, x1: float, y1: float, x2: float, y2: float, pen: int) -> None:
        """Mark one straight line (field mm) with the settings of pen PEN of what is loaded."""
        raise DriverError("mark_line", -3, "this driver cannot mark test lines")

    def mark_point(self, x: float, y: float, ms: float, pen: int) -> None:
        """Fire on one point (field mm) for MS milliseconds, with pen PEN."""
        raise DriverError("mark_point", -3, "this driver cannot mark test points")

    def mark_crosses(self, points: List[Tuple[float, float]], half: float) -> None:
        """A cross of arm length HALF mm at each point (field mm), to measure the field's scale.
        Uses the DLL's own "Default" settings from its parameter library, not a pen."""
        raise DriverError("mark_crosses", -3, "this driver cannot mark test crosses")

    def mark_check_lines(self) -> None:
        """The DLL's own check pattern over the whole field (lmc1_MarkStdCheckLines)."""
        raise DriverError("mark_check_lines", -3, "this driver cannot mark the check pattern")

    @abc.abstractmethod
    def stop_mark(self) -> None:
        """Abort a running mark or red-light pass. Called from a second thread."""

    @abc.abstractmethod
    def read_inputs(self) -> int:
        """Bit field of the controller's input ports."""

    def read_inputs_live(self) -> int:
        """The same, called from a second thread while mark() blocks on the worker (like stop_mark):
        for a stop button and the door during a mark. It must never hold up stop_mark()."""
        raise DriverError("read_inputs_live", -3, "this driver cannot read inputs while marking")
