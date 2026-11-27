"""EzCadDriver naming unnamed objects when the DLL will not take an empty name back.

A Python stand-in for the few MarkEzd.dll calls involved (no DLL, any platform): the driver is
made without __init__ (which needs 32-bit Windows) and handed the stand-in as its loaded DLL.
"""

import pytest

from laserportal.agent.drivers.base import DriverError
from laserportal.agent.drivers.ezcad import EzCadDriver


class FakeDll:
    """Objects: [name, is_text]. accepts_empty: whether lmc1_SetEntityName takes "" (some DLLs may not)."""

    def __init__(self, objects, accepts_empty=True):
        self.objects = [list(o) for o in objects]
        self.accepts_empty = accepts_empty

    def lmc1_GetEntityCount(self):
        return len(self.objects)

    def lmc1_GetEntityName(self, idx, buf):
        buf.value = self.objects[idx][0]
        return 0

    def lmc1_SetEntityName(self, idx, name):
        if name == "" and not self.accepts_empty:
            return 1
        self.objects[idx][0] = name
        return 0

    def _find(self, name):
        return [o for o in self.objects if o[0] == name]

    def lmc1_GetTextByName(self, name, buf):
        found = self._find(name)
        return 0 if found and found[0][1] else 1

    def lmc1_GetEntSize(self, name, *refs):
        if not self._find(name):
            return 1
        for r, v in zip(refs, (0.0, 0.0, 10.0, 5.0, 0.0)):
            r._obj.value = v  # ctypes.byref(c_double)
        return 0

    def lmc1_GetPenNumberFromEnt(self, name):
        return 1 if self._find(name) else -1


def driver(dll):
    d = EzCadDriver.__new__(EzCadDriver)
    d.ansi, d.trace_path, d._dll = False, "", dll
    return d


def test_names_given_and_non_text_left_unnamed():
    dll = FakeDll([("T1", True), ("", True), ("", False), ("", True)])
    assert driver(dll).name_unnamed_texts("T") == ["T2", "T3"]
    assert [o[0] for o in dll.objects] == ["T1", "T2", "", "T3"]


def test_refused_empty_name_stops_naming_instead_of_two_objects_named_alike():
    dll = FakeDll([("", False), ("", True)], accepts_empty=False)
    with pytest.raises(DriverError) as e:
        driver(dll).name_unnamed_texts("T")
    assert e.value.call == "lmc1_SetEntityName"
    names = [o[0] for o in dll.objects]
    assert names.count("T1") <= 1  # never the curve and the text both T1


def test_entities_lend_no_more_names_once_one_was_not_taken_back():
    dll = FakeDll([("", False), ("", False), ("TAG", True)], accepts_empty=False)
    ents = driver(dll).entities()
    assert [e.name for e in ents] == ["", "", "TAG"]
    assert ents[0].box == [0.0, 0.0, 10.0, 5.0] and ents[1].box is None and ents[2].pen == 1
    assert [o[0] for o in dll.objects].count("") == 1  # only the first one was probed
