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
TEST_TEXTS = [TestText("TAG", "{tag}", 0.0, 2.0), TestText("DN", "DN{dn} PN{pn}", 0.0, -2.0)]


class Driver(abc.ABC):
    name = "base"
    #: Whether set_offset() can move the whole layout (needed to mark several plates in one run).
    layout_supported = False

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

    def layout_center(self) -> Optional[Tuple[float, float]]:
        """Centre of the loaded layout's named objects in field mm, or None if unknown.
        Used as the rotation centre of the alignment, so the plate turns about itself."""
        return None

    @abc.abstractmethod
    def red_light_once(self) -> None:
        """One pass of the red-light outline. The agent loops it while in Preview."""

    @abc.abstractmethod
    def mark(self) -> None:
        """Mark the loaded job; blocks until the mark ends or is stopped."""

    @abc.abstractmethod
    def stop_mark(self) -> None:
        """Abort a running mark or red-light pass. Called from a second thread."""

    @abc.abstractmethod
    def read_inputs(self) -> int:
        """Bit field of the controller's input ports."""
