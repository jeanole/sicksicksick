"""Preview of the values to mark, as SVG.

Used when the driver cannot render the real layout: the public MarkEzdDll.h copy returns
an MFC CBitmap* from lmc1_GetPrevBitmap, which Python cannot use safely.
"""

from __future__ import annotations

from html import escape
from typing import Dict, List, Optional


CAPTION_H = 22


def _caption(caption: Optional[str], y: float) -> str:
    if not caption:
        return ""
    return ('<text x="10" y="%.1f" font-family="sans-serif" font-size="12" fill="#666">%s</text>'
            % (y + 15, escape(caption)))


def values_svg(values: Dict[str, str], width: int = 600, height: int = 400, caption: Optional[str] = None) -> bytes:
    lines = []
    y = 40
    for name, text in values.items():
        lines.append(
            '<text x="20" y="%d" font-family="monospace" font-size="20">%s</text>'
            '<text x="20" y="%d" font-family="sans-serif" font-size="11" fill="#888">%s</text>'
            % (y, escape(text), y + 16, escape(name))
        )
        y += 50
    total = height + (CAPTION_H if caption else 0)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
        '<rect width="%d" height="%d" fill="#fff" stroke="#ccc"/>%s%s</svg>'
        % (width, total, width, total, width, height, "".join(lines), _caption(caption, height))
    )
    return svg.encode("utf-8")


def layout_svg(slots: List[Dict], plate: Optional[Dict] = None, width: int = 600,
               caption: Optional[str] = None) -> bytes:
    """Plates of one run as laid out in the field: each slot's rectangle at its offset (mm).

    Offsets follow EzCad's axes (y up); the drawing has y down, so rows go downwards.
    """
    pw = float((plate or {}).get("w") or 50.0)
    ph = float((plate or {}).get("h") or 20.0)
    xs = [sl["dx"] for sl in slots]
    ys = [-sl["dy"] for sl in slots]
    min_x, min_y = min(xs), min(ys)
    span_w = max(xs) - min_x + pw
    span_h = max(ys) - min_y + ph
    margin = 10.0
    scale = (width - 2 * margin) / span_w
    height = int(span_h * scale + 2 * margin)
    parts = []
    for i, sl in enumerate(slots):
        x = margin + (sl["dx"] - min_x) * scale
        y = margin + (-sl["dy"] - min_y) * scale
        w, h = pw * scale, ph * scale
        lines = [escape(str(v)) for v in sl["values"].values()][:3]
        fs = max(8.0, min(16.0, h / (len(lines) + 1.5)))
        texts = "".join('<text x="%.1f" y="%.1f" font-family="monospace" font-size="%.1f">%s</text>'
                        % (x + 4, y + fs * (k + 1.2), fs, t) for k, t in enumerate(lines))
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#fff" stroke="#888" rx="3"/>'
                     '<text x="%.1f" y="%.1f" font-family="sans-serif" font-size="10" fill="#1857b8">%d</text>%s'
                     % (x, y, w, h, x + w - 12, y + h - 4, i + 1, texts))
    total = height + (CAPTION_H if caption else 0)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
           '<rect width="100%%" height="100%%" fill="#f6f6f8"/>%s%s</svg>'
           % (width, total, width, total, "".join(parts), _caption(caption, height)))
    return svg.encode("utf-8")
