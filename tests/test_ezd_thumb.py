"""The .ezd's own picture of the layout under the preview's boxes (fixed marking visible)."""

import os
import struct
import zlib

import pytest

from laserportal.common.ezd_thumb import HEADER_AT, MAGIC, PIXELS_AT, fits, read_thumbnail
from laserportal.common.preview import field_svg


def make_ezd(path, w=20, h=10, dots=((5, 2), (14, 7))):
    """An EZCADUNI header with a w x h BGRX picture, white but for black DOTS (x, y from the top)."""
    head = bytearray(PIXELS_AT)
    head[:len(MAGIC)] = MAGIC
    struct.pack_into("<IIIHH", head, HEADER_AT, w, h, w * 4, 1, 32)
    rows = []
    for y in range(h):
        row = bytearray(b"\xff\xff\xff\x00" * w)
        for dx, dy in dots:
            if dy == y:
                row[dx * 4:dx * 4 + 4] = b"\x00\x00\x00\x00"
        rows.append(bytes(row))
    with open(path, "wb") as f:
        f.write(bytes(head) + b"".join(reversed(rows)) + b"rest of the file")


def png_size_and_pixels(png):
    assert png.startswith(b"\x89PNG")
    w, h = struct.unpack(">II", png[16:24])
    idat = png[png.index(b"IDAT") + 4:png.index(b"IEND") - 8]
    raw = zlib.decompress(idat)
    rows = [raw[r * (w * 4 + 1) + 1:(r + 1) * (w * 4 + 1)] for r in range(h)]
    return w, h, rows


def test_picture_is_cropped_to_what_is_drawn_and_upright(tmp_path):
    p = tmp_path / "a.ezd"
    make_ezd(str(p))
    png, w, h = read_thumbnail(str(p))
    assert (w, h) == (10, 6)  # x 5..14, y 2..7
    pw, ph, rows = png_size_and_pixels(png)
    assert (pw, ph) == (10, 6)
    assert rows[0][:4] == b"\x00\x00\x00\xff"  # top left: the first dot, opaque black
    assert rows[5][-4:] == b"\x00\x00\x00\xff"  # bottom right: the second dot
    assert rows[0][4:8][3] == 0  # white is transparent


def test_no_picture_for_other_files(tmp_path):
    p = tmp_path / "mock.ezd"
    p.write_bytes(b'{"objects": []}')
    assert read_thumbnail(str(p)) is None
    assert read_thumbnail(str(tmp_path / "missing.ezd")) is None
    blank = tmp_path / "blank.ezd"
    make_ezd(str(blank), dots=())
    assert read_thumbnail(str(blank)) is None


def test_field_svg_draws_the_picture_over_the_objects_box():
    svg = field_svg({"w": 100, "h": 100}, [{"box": [0, 0, 10, 10], "kind": "other"}],
                    picture={"png": b"\x89PNGxx", "box": [0, 0, 10, 10]}).decode()
    assert "<image" in svg and "data:image/png;base64," in svg
    assert 'fill="none"' in svg  # the object's box is an outline only: the picture shows it


def test_fits_compares_the_shape():
    assert fits(112, 182, [-90.5, 0.99, -35.5, 90.99])  # CE-Schild: 55 x 90 mm
    assert not fits(182, 112, [-90.5, 0.99, -35.5, 90.99])
    assert not fits(60, 182, [-90.5, 0.99, -35.5, 90.99])
    assert not fits(10, 10, [0, 0, 0, 5])


def test_field_svg_draws_lines_but_not_inside_text_boxes():
    svg = field_svg({"w": 100, "h": 100},
                    [{"box": [0, 0, 10, 5], "kind": "text", "value": "4711"},
                     {"box": [20, 0, 30, 10], "kind": "other"}, {"box": [40, 0, 45, 5], "kind": "other"}],
                    lines=[[0, [[1, 1], [9, 4]]],  # the file's own text: the box shows the value instead
                           [1, [[20, 0], [30, 10], [20, 10]]]]).decode()
    assert svg.count("<path") == 2  # the cross-hair and the lines
    paths = svg.split('stroke="#111"')[1]
    assert paths.count("M") == 1  # only the line outside the text box
    assert 'fill="none" stroke="#777"' in svg  # the object with lines is an outline
    assert svg.count('fill="#efefef"') == 1  # the one without lines stays a grey box


SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples", "ezd")


@pytest.mark.parametrize("name, size", [("CE-Schild.ezd", (112, 182)), ("Fassungsring.ezd", (102, 182))])
def test_real_templates_have_their_picture(name, size):
    """The layouts from the laser PC (samples/ezd, not in the public repository)."""
    path = os.path.join(SAMPLES, name)
    if not os.path.exists(path):
        pytest.skip("samples/ezd is not in this checkout")
    png, w, h = read_thumbnail(path)
    assert (w, h) == size and png.startswith(b"\x89PNG")
