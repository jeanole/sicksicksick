"""EzCadDriver: the red light's shapes follow the alignment and the plate's place.

The laser's MarkEzd.dll leaves lmc1_SetRotateMoveParam out of lmc1_RedLightMarkContour and
lmc1_RedLightMarkByEnt(name, TRUE) (see EzCadDriver._move_objects), so for the shapes the driver
turns and moves the objects themselves and puts them back before anything else. A Python stand-in
for the calls involved (no DLL, any platform), as in test_ezcad_names.py.
"""

import math

import pytest

from laserportal.agent.drivers.ezcad import EzCadDriver

class FakeDll:
    """Each object: [name, x, y, angle in degrees]. Like the real DLL, a name finds its first object."""

    def __init__(self, objects):
        self.objects = [[n, x, y, 0.0] for n, x, y in objects]
        self.matrix = (0.0, 0.0, 0.0, 0.0, 0.0)  # dx, dy, cx, cy, radians
        self.log = []  # (call, poses, matrix) of every red light and mark

    def poses(self):
        return [tuple(round(v, 6) for v in o[1:]) for o in self.objects]

    def _find(self, name):
        for o in self.objects:
            if o[0] == name:
                return o
        return None

    def lmc1_GetEntityCount(self):
        return len(self.objects)

    def lmc1_GetEntityName(self, idx, buf):
        buf.value = self.objects[idx][0]
        return 0

    def lmc1_SetEntityName(self, idx, name):
        self.objects[idx][0] = name
        return 0

    def lmc1_SetRotateMoveParam(self, dx, dy, cx, cy, rad):
        self.matrix = (dx, dy, cx, cy, rad)

    def lmc1_RotateEnt(self, name, cx, cy, deg):
        o = self._find(name)
        if o is None:
            return 18
        r = math.radians(deg)
        x, y = o[1] - cx, o[2] - cy
        o[1], o[2] = cx + x * math.cos(r) - y * math.sin(r), cy + x * math.sin(r) + y * math.cos(r)
        o[3] += deg
        return 0

    def lmc1_MoveEnt(self, name, dx, dy):
        o = self._find(name)
        if o is None:
            return 18
        o[1] += dx
        o[2] += dy
        return 0

    def _pass(self, call):
        self.log.append((call, self.poses(), self.matrix))
        return 0

    def lmc1_RedLightMark(self):
        return self._pass("frame")

    def lmc1_RedLightMarkContour(self):
        return self._pass("contour")

    def lmc1_RedLightMarkByEnt(self, name, contour):
        return self._pass(("entity-contour" if contour else "entity-frame", name))

    def lmc1_Mark(self, fly):
        return self._pass("mark")

    def lmc1_ChangeTextByName(self, name, value):
        return 0


class NoEditorDll(FakeDll):
    """A DLL without lmc1_MoveEnt (the template editor's calls are optional)."""

    def __getattribute__(self, name):
        if name == "lmc1_MoveEnt":
            raise AttributeError(name)
        return super().__getattribute__(name)


def driver(dll):
    d = EzCadDriver.__new__(EzCadDriver)
    d.ansi, d.trace_path, d._dll = False, "", dll
    d.layout_supported, d.entity_supported = True, True
    d.red_light_modes = ("frame", "contour")
    return d


def objects():
    # Two unnamed objects and two of one name: each must be moved, though a name finds one only.
    return [("TAG", 10.0, 0.0), ("", 20.0, 5.0), ("", 25.0, 5.0), ("LOGO", 30.0, 10.0), ("LOGO", 40.0, 10.0)]


def placed(offset, objs):
    """Where each object should be: turned about (cx, cy) first, then moved."""
    dx, dy, deg, cx, cy = offset
    r = math.radians(deg)
    out = []
    for _, x, y in objs:
        x, y = x - cx, y - cy
        out.append((round(cx + x * math.cos(r) - y * math.sin(r) + dx, 6),
                    round(cy + x * math.sin(r) + y * math.cos(r) + dy, 6), round(float(deg), 6)))
    return out


def home():
    return [(x, y, 0.0) for _, x, y in objects()]


def test_shapes_follow_shift_and_turn_and_a_mark_sees_the_file_once():
    dll = FakeDll(objects())
    d = driver(dll)
    offset = (3.0, -2.0, 5.0, 25.0, 5.0)
    d.set_offset(*offset)
    d.red_light_once("contour")
    call, poses, matrix = dll.log[-1]
    assert call == "contour"
    assert poses == placed(offset, objects())
    assert matrix == (0.0, 0.0, 0.0, 0.0, 0.0)  # not twice on a DLL that would apply it to shapes

    d.mark()
    call, poses, matrix = dll.log[-1]
    assert call == "mark"
    assert poses == home()  # the DLL turns and moves for the mark itself
    assert matrix == (3.0, -2.0, 25.0, 5.0, pytest.approx(math.radians(5.0)))
    assert [o[0] for o in dll.objects] == ["TAG", "", "", "LOGO", "LOGO"]  # own names back


def test_frame_uses_the_dll_transform_and_moves_nothing():
    dll = FakeDll(objects())
    d = driver(dll)
    d.set_offset(3.0, 0.0, 2.0, 25.0, 5.0)
    d.red_light_once("contour")
    d.red_light_once("frame")
    call, poses, matrix = dll.log[-1]
    assert call == "frame" and poses == home()
    assert matrix[:2] == (3.0, 0.0) and matrix[4] == pytest.approx(math.radians(2.0))


def test_nudges_while_the_red_light_runs_are_absolute_not_added_up():
    dll = FakeDll(objects())
    d = driver(dll)
    for deg in (1.0, 2.0, 3.0):
        d.set_offset(0.5 * deg, 0.0, deg, 25.0, 5.0)
        d.red_light_once("contour")
        d.red_light_once("contour")  # the same pass again moves nothing more
    assert dll.log[-1][1] == placed((1.5, 0.0, 3.0, 25.0, 5.0), objects())
    d.set_offset(0.0, 0.0)  # alignment set back to zero during the preview
    d.red_light_once("contour")
    assert dll.log[-1][1] == home()


def test_one_object_shape_follows_the_alignment():
    dll = FakeDll(objects())
    d = driver(dll)
    d.set_offset(0.0, 4.0, 0.0, 0.0, 0.0)
    d.red_light_once("contour", "TAG")
    call, poses, _ = dll.log[-1]
    assert call == ("entity-contour", "TAG") and poses[0] == (10.0, 4.0, 0.0)
    d.red_light_once("frame", "TAG")
    assert dll.log[-1][0] == ("entity-frame", "TAG") and dll.log[-1][1] == home()


def test_text_is_changed_on_the_objects_as_the_file_has_them():
    dll = FakeDll(objects())
    d = driver(dll)
    d.set_offset(1.0, 1.0, 0.0, 0.0, 0.0)
    d.red_light_once("contour")
    d.set_text("TAG", "X")
    assert dll.poses() == home()


def test_without_the_editor_calls_the_box_shows_the_place():
    dll = NoEditorDll(objects())
    d = driver(dll)
    d.set_offset(1.0, 0.0, 0.0, 0.0, 0.0)
    d.red_light_once("contour")
    assert dll.log[-1][0] == "frame" and dll.log[-1][1] == home()


def test_without_alignment_the_shapes_are_traced_as_they_are():
    dll = FakeDll(objects())
    d = driver(dll)
    d.red_light_once("contour")
    assert dll.log[-1][0] == "contour" and dll.log[-1][1] == home()
    assert [o[0] for o in dll.objects] == ["TAG", "", "", "LOGO", "LOGO"]


class TextDll(FakeDll):
    def lmc1_GetTextByName(self, name, buf):
        o = self._find(name)
        if o is None:
            return 18
        buf.value = "text of " + name
        return 0


def test_text_objects_lists_a_name_once():
    """Objects of one name are one field: lmc1_ChangeTextByName fills all of them."""
    d = driver(TextDll([("Tag Nr:", 0.0, 0.0), ("DN", 0.0, 0.0), ("Tag Nr:", 0.0, 0.0), ("", 0.0, 0.0),
                        ("DN", 0.0, 0.0)]))
    d._variable = lambda name: False
    d._barcode = lambda name: None
    d._font = lambda name: None
    assert [o.name for o in d.text_objects()] == ["Tag Nr:", "DN"]


class CurveDll(FakeDll):
    """lmc1_GetAllCurveFromLib as the laser's DLL has it: an array of pointers to
    {int pen; int flag; int n; double* x; double* y}, freed by lmc1_DestroyAllCurve."""

    def __init__(self, curves):
        super().__init__([])
        import ctypes
        from laserportal.agent.drivers.ezcad import _Curve
        self.keep = []
        items = []
        for pen, pts in curves:
            xs = (ctypes.c_double * len(pts))(*[p[0] for p in pts])
            ys = (ctypes.c_double * len(pts))(*[p[1] for p in pts])
            c = _Curve(pen, 1, len(pts), ctypes.cast(xs, ctypes.POINTER(ctypes.c_double)),
                       ctypes.cast(ys, ctypes.POINTER(ctypes.c_double)))
            self.keep += [xs, ys, c]
            items.append(ctypes.pointer(c))
        self.arr = (ctypes.POINTER(_Curve) * max(len(items), 1))(*items)
        self.n = len(items)
        self.destroyed = None

    def lmc1_GetAllCurveFromLib(self, count_ref):
        import ctypes
        count_ref._obj.value = self.n
        return ctypes.addressof(self.arr) if self.n else None

    def lmc1_DestroyAllCurve(self, arr, n):
        self.destroyed = n


def test_curves_reads_every_line_and_frees_them():
    dll = CurveDll([(0, [(0.0, 0.0), (10.0, 0.0), (10.0, 5.12345)]), (1, [(3.0, 3.0)])])
    d = driver(dll)
    assert d.curves() == [(0, [[0.0, 0.0], [10.0, 0.0], [10.0, 5.123]]), (1, [[3.0, 3.0]])]
    assert dll.destroyed == 2


def test_curves_without_the_calls_is_not_supported():
    from laserportal.agent.drivers.base import DriverError
    with pytest.raises(DriverError) as e:
        driver(FakeDll([])).curves()
    assert e.value.code == -2
