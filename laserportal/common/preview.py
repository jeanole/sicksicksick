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


def field_svg(field: Dict, boxes: List[Dict], plates: Optional[List[List[float]]] = None,
              ghosts: Optional[List[List[float]]] = None, paths: Optional[List[List]] = None,
              width: int = 600, caption: Optional[str] = None) -> bytes:
    """The lens field (centred on 0, 0 as in EzCad) with the objects of a layout drawn to scale.

    boxes:  {"box": [min x, min y, max x, max y] mm, "label", "value" (text drawn inside),
             "kind": "text" | "other" | "new", "bad": outside the field}
    plates: plate outlines (dashed); ghosts: the objects' places on the other plates of a run;
    paths:  polylines [(x, y), ...] in field mm (a DXF being placed).
    """
    fw, fh = float(field.get("w") or 100.0), float(field.get("h") or 100.0)
    rects = [[-fw / 2, -fh / 2, fw / 2, fh / 2]] + [b["box"] for b in boxes] + list(plates or []) + list(ghosts or [])
    for p in paths or []:
        if p:
            xs, ys = [q[0] for q in p], [q[1] for q in p]
            rects.append([min(xs), min(ys), max(xs), max(ys)])
    x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
    x1, y1 = max(r[2] for r in rects), max(r[3] for r in rects)
    pad = max(x1 - x0, y1 - y0) * 0.04 or 1.0
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    scale = width / (x1 - x0)
    height = int(round((y1 - y0) * scale))

    def X(x):
        return (x - x0) * scale

    def Y(y):
        return (y1 - y) * scale  # EzCad's y axis points up

    def rect(b, attrs):
        return ('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" %s/>'
                % (X(b[0]), Y(b[3]), max((b[2] - b[0]) * scale, 1.0), max((b[3] - b[1]) * scale, 1.0), attrs))

    parts = [rect([-fw / 2, -fh / 2, fw / 2, fh / 2], 'fill="#fff" stroke="#999"'),
             '<path d="M%.1f %.1fH%.1fM%.1f %.1fV%.1f" stroke="#ddd"/>'
             % (X(-fw / 2), Y(0), X(fw / 2), X(0), Y(fh / 2), Y(-fh / 2)),
             '<text x="%.1f" y="%.1f" font-family="sans-serif" font-size="10" fill="#999">%.0f × %.0f mm</text>'
             % (X(-fw / 2) + 3, Y(fh / 2) + 12, fw, fh)]
    for b in ghosts or []:
        parts.append(rect(b, 'fill="#eef1f6" stroke="#c9d0dc"'))
    for b in plates or []:
        parts.append(rect(b, 'fill="none" stroke="#7a8599" stroke-dasharray="5 3" rx="3"'))
    colours = {"text": ("#e8f0fd", "#1857b8"), "other": ("#efefef", "#777"), "new": ("#fff3e0", "#d97706")}
    for b in boxes:
        fill, stroke = colours.get(b.get("kind"), colours["other"])
        if b.get("bad"):
            stroke = "#c62828"
        parts.append(rect(b["box"], 'fill="%s" fill-opacity="0.7" stroke="%s"' % (fill, stroke)))
        bx, by, bw, bh = X(b["box"][0]), Y(b["box"][3]), (b["box"][2] - b["box"][0]) * scale, \
            (b["box"][3] - b["box"][1]) * scale
        value = b.get("value")
        if value and bh > 6:
            fs = max(6.0, min(bh * 0.7, bw / max(len(value), 1) * 1.6, 28.0))
            parts.append('<text x="%.1f" y="%.1f" font-family="monospace" font-size="%.1f" text-anchor="middle" '
                         'dominant-baseline="central">%s</text>' % (bx + bw / 2, by + bh / 2, fs, escape(value)))
        if b.get("label"):
            parts.append('<text x="%.1f" y="%.1f" font-family="sans-serif" font-size="10" fill="%s">%s</text>'
                         % (bx, max(by - 3, 10), stroke, escape(b["label"])))
    for p in paths or []:
        if len(p) > 1:
            parts.append('<polyline fill="none" stroke="#d97706" stroke-width="1" points="%s"/>'
                         % " ".join("%.1f,%.1f" % (X(q[0]), Y(q[1])) for q in p))
    total = height + (CAPTION_H if caption else 0)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
           '<rect width="100%%" height="100%%" fill="#f6f6f8"/>%s%s</svg>'
           % (width, total, width, total, "".join(parts), _caption(caption, height)))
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
