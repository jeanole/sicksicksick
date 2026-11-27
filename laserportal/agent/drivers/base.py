"""Driver interface.

Everything here is called from the agent's single worker thread, with one exception:
stop_mark() is called from a request thread while mark() blocks on the worker
(spec section 5, responsibilities). Implementations must allow exactly that.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import List, Optional, Tuple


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
