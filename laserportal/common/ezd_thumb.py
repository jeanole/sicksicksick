"""The picture SIC Laser PC keeps in an .ezd: a small bitmap of the whole layout.

The preview draws the objects as boxes from their sizes (lmc1_GetEntSize). A fixed marking that is
not a text object (a logo, curves, text along an arc, a group) is then only a grey box. The file
itself carries a picture of everything it marks, written by EzCad on save; drawn under the boxes it
shows what the fixed marking looks like. Read straight from the file: no laser and no DLL needed.

Layout as found in EzCad 2 Unicode files ("EZCADUNI"): at byte 472 width, height, bytes per row
(uint32 each), planes, bits per pixel (uint16 each), 4 bytes, then the pixels, 32-bit BGRX, rows
bottom-up as in a Windows DIB. The picture fits the box around all objects into its square with a
small margin, so the part that is not white is that box.
"""

from __future__ import annotations

import struct
import zlib
from typing import Optional, Tuple

MAGIC = "EZCADUNI".encode("utf-16-le")
HEADER_AT = 472
PIXELS_AT = 492
MAX_SIDE = 1024
# A pixel this close to white is background (made transparent).
WHITE_MIN = 235


def _png(width: int, height: int, rgba_rows) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + row for row in rgba_rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def read_thumbnail(path: str) -> Optional[Tuple[bytes, int, int]]:
    """(PNG, width, height) of the drawn part of the file's picture, white made transparent;
    None if the file has no picture we know how to read, or nothing is drawn on it."""
    try:
        with open(path, "rb") as f:
            head = f.read(PIXELS_AT)
            if len(head) < PIXELS_AT or not head.startswith(MAGIC):
                return None
            w, h, stride, planes, bpp = struct.unpack_from("<IIIHH", head, HEADER_AT)
            if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE and bpp == 32 and planes == 1 and stride == w * 4):
                return None
            data = f.read(stride * h)
    except OSError:
        return None
    if len(data) < stride * h:
        return None
    rows = []  # top-down, RGBA
    x0, y0, x1, y1 = w, h, -1, -1
    for r in range(h):
        src = data[(h - 1 - r) * stride:(h - r) * stride]  # bottom-up in the file
        out = bytearray(w * 4)
        for c in range(w):
            b, g, rd = src[c * 4], src[c * 4 + 1], src[c * 4 + 2]
            drawn = min(rd, g, b) < WHITE_MIN
            out[c * 4:c * 4 + 4] = bytes((rd, g, b, 255 if drawn else 0))
            if drawn:
                x0, y0, x1, y1 = min(x0, c), min(y0, r), max(x1, c), max(y1, r)
        rows.append(bytes(out))
    if x1 < 0:
        return None
    cw, ch = x1 - x0 + 1, y1 - y0 + 1
    return _png(cw, ch, [row[x0 * 4:(x1 + 1) * 4] for row in rows[y0:y1 + 1]]), cw, ch


# How far the picture's shape may differ from the box around the objects (a pixel or two of the
# small picture, anti-aliasing). More, and something drawn is not among the objects read (or the
# other way round): the picture would land in the wrong place, so it is left out.
FIT_TOLERANCE = 0.08


def fits(width: int, height: int, box) -> bool:
    """Whether a picture of WIDTH x HEIGHT pixels has the shape of BOX [min x, min y, max x, max y] mm."""
    bw, bh = float(box[2] - box[0]), float(box[3] - box[1])
    if bw <= 0 or bh <= 0 or width < 2 or height < 2:
        return False
    # The longer side fills the picture: compare the shorter side's share, allowing a pixel.
    want, got = bw / bh, width / float(height)
    slack = FIT_TOLERANCE + 2.0 / min(width, height)
    return abs(got / want - 1.0) <= slack
