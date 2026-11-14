"""Preview of the values to mark, as SVG.

Used when the driver cannot render the real layout: the public MarkEzdDll.h copy returns
an MFC CBitmap* from lmc1_GetPrevBitmap, which Python cannot use safely.
"""

from __future__ import annotations

from html import escape
from typing import Dict


def values_svg(values: Dict[str, str], width: int = 600, height: int = 400) -> bytes:
    lines = []
    y = 40
    for name, text in values.items():
        lines.append(
            '<text x="20" y="%d" font-family="monospace" font-size="20">%s</text>'
            '<text x="20" y="%d" font-family="sans-serif" font-size="11" fill="#888">%s</text>'
            % (y, escape(text), y + 16, escape(name))
        )
        y += 50
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
        '<rect width="100%%" height="100%%" fill="#fff" stroke="#ccc"/>%s</svg>'
        % (width, height, width, height, "".join(lines))
    )
    return svg.encode("utf-8")
