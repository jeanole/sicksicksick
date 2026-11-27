"""DXF files and template layouts: checked in the portal before the laser DLL sees them.

read_dxf() reads a DXF with ezdxf (units, extents, entity types, the geometry flattened to
polylines for the preview); placement() says where it lands in the lens field for a given
position, alignment and scale. layout_warnings() checks a template's objects (sizes from
lmc1_GetEntSize, read by the agent) against the lens field and the plate size.

Not verified on the laser (docs/sdk-notes.md): how MarkEzd.dll reads a DXF's units (taken
here as "the numbers are mm") and which point of the file the alignment refers to (taken as
the file's bounding box, like a text object's).
"""

from __future__ import annotations

import io
from typing import Dict, List, Optional

from ..common.align import placed_box

# $INSUNITS codes (DXF reference) -> mm per unit.
UNITS = {1: ("inch", 25.4), 2: ("feet", 304.8), 4: ("mm", 1.0), 5: ("cm", 10.0), 6: ("m", 1000.0),
         8: ("microinch", 25.4e-6), 9: ("mil", 0.0254), 10: ("yard", 914.4), 13: ("micron", 0.001),
         14: ("decimeter", 100.0)}

# Entity types EzCad tends to drop or change on DXF import: (warning code, types).
RISKY = [
    ("text", ("TEXT", "MTEXT", "ATTRIB", "ATTDEF")),
    ("spline", ("SPLINE",)),
    ("annotation", ("DIMENSION", "ARC_DIMENSION", "LEADER", "MULTILEADER", "MLEADER", "TOLERANCE", "ACAD_TABLE")),
    ("fill", ("HATCH", "MPOLYGON", "SOLID", "TRACE", "WIPEOUT")),
    ("image", ("IMAGE", "OLE2FRAME", "UNDERLAY", "PDFUNDERLAY", "DWFUNDERLAY", "DGNUNDERLAY")),
    ("solid3d", ("3DSOLID", "REGION", "BODY", "SURFACE", "MESH", "3DFACE", "POLYFACE", "POLYMESH")),
]
MAX_POINTS = 60000  # the preview gets the outline only beyond this


class DxfError(Exception):
    pass


def available() -> bool:
    try:
        import ezdxf  # noqa: F401
    except ImportError:
        return False
    return True


def read_dxf(data: bytes) -> Dict:
    """What the DXF holds: units, extents, entity types (blocks resolved), geometry, warnings."""
    try:
        import ezdxf
        from ezdxf import bbox, disassemble, recover
    except ImportError:
        raise DxfError("the portal cannot read DXF files: the Python package ezdxf is missing")
    if not data:
        raise DxfError("the file is empty")
    try:
        doc, auditor = recover.read(io.BytesIO(data))
    except Exception as e:  # noqa: BLE001 - whatever a broken upload makes ezdxf raise: the admin's file is bad
        raise DxfError("not a readable DXF file: %s" % e)
    msp = doc.modelspace()
    warnings: List[Dict] = []
    if auditor.has_errors:
        warnings.append({"code": "repaired", "count": len(auditor.errors)})

    top = {}
    for e in msp:
        top[e.dxftype()] = top.get(e.dxftype(), 0) + 1
    flat = list(disassemble.recursive_decompose(msp))  # INSERTs (blocks) resolved into their parts
    counts: Dict[str, int] = {}
    for e in flat:
        counts[e.dxftype()] = counts.get(e.dxftype(), 0) + 1
    if not flat:
        raise DxfError("the drawing has nothing in model space")

    ext = bbox.extents(flat, fast=True)
    if not ext.has_data:
        raise DxfError("the drawing has no geometry")
    extents = [ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y]
    size = [extents[2] - extents[0], extents[3] - extents[1]]

    code = int(doc.header.get("$INSUNITS", 0) or 0)
    unit, unit_mm = UNITS.get(code, (None, None))
    if code == 0:
        warnings.append({"code": "no_units"})
    elif unit != "mm":
        warnings.append({"code": "units", "unit": unit or str(code), "unit_mm": unit_mm})
    for wcode, types in RISKY:
        found = {t: counts[t] for t in types if t in counts}
        if found:
            warnings.append({"code": wcode, "types": found})
    if top.get("INSERT"):
        warnings.append({"code": "blocks", "count": top["INSERT"]})

    # Geometry for the preview, flattened to about 1/400 of the drawing.
    tol = max(max(size) / 400.0, 1e-6)
    paths: List[List[List[float]]] = []
    points, truncated = 0, False
    for prim in disassemble.to_primitives(flat, max_flattening_distance=tol):
        try:
            pts = [[v.x, v.y] for v in prim.vertices()]
        except Exception:  # noqa: BLE001 - one odd entity must not stop the preview
            continue
        if len(pts) < 2:
            continue
        points += len(pts)
        if points > MAX_POINTS:
            truncated = True
            break
        paths.append(pts)
    return {"units": unit, "insunits": code, "unit_mm": unit_mm, "extents": extents, "size": size,
            "counts": counts, "entities": len(flat), "warnings": warnings, "paths": paths, "truncated": truncated,
            "dxf_version": doc.dxfversion}


def suggested_ratio(info: Dict) -> float:
    """Scale that gives the drawing's true size if the DLL reads the numbers as mm."""
    return float(info.get("unit_mm") or 1.0) if info.get("units") not in (None, "mm") else 1.0


def placement(info: Dict, x: float, y: float, align: int, ratio: float) -> Dict:
    """Box in field mm where the drawing lands, and its geometry moved there."""
    w, h = info["size"][0] * ratio, info["size"][1] * ratio
    box = placed_box(x, y, w, h, align)
    ox, oy = info["extents"][0], info["extents"][1]
    paths = [[[box[0] + (p[0] - ox) * ratio, box[1] + (p[1] - oy) * ratio] for p in path] for path in info["paths"]]
    return {"box": box, "size": [w, h], "paths": paths}


def _outside(box: List[float], fw: float, fh: float, tol: float = 1e-6) -> bool:
    return box[0] < -fw / 2 - tol or box[1] < -fh / 2 - tol or box[2] > fw / 2 + tol or box[3] > fh / 2 + tol


def _union(boxes: List[List[float]]) -> Optional[List[float]]:
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def r1(v) -> List[float]:
    return [round(float(x), 1) for x in v]


def layout_warnings(entities: Optional[List[Dict]], field: Dict, plate: Optional[Dict] = None,
                    run: Optional[Dict] = None) -> List[Dict]:
    """Warnings (never refusals) for a template's objects.

    outside_field: an object lies (partly) outside the lens field, centred on 0, 0.
    larger_than_plate: all objects together are wider or taller than the plate.
    run_outside_field: with several plates per run, the last plate's objects leave the field.
    run: the template's layout (cols, rows, pitch_x, pitch_y), if it has one.
    """
    if not entities:
        return []
    fw, fh = float(field["w"]), float(field["h"])
    out = []
    boxes = [e for e in entities if e.get("box")]
    for e in boxes:
        if _outside(e["box"], fw, fh):
            out.append({"code": "outside_field", "object": e.get("name") or None, "index": e.get("index"),
                        "box": r1(e["box"]), "field": [fw, fh]})
    whole = _union([e["box"] for e in boxes])
    if whole and plate and plate.get("w") and plate.get("h"):
        w, h = whole[2] - whole[0], whole[3] - whole[1]
        if w > plate["w"] + 1e-6 or h > plate["h"] + 1e-6:
            out.append({"code": "larger_than_plate", "size": r1([w, h]), "plate": [plate["w"], plate["h"]]})
    if whole and run and (run.get("cols", 1) > 1 or run.get("rows", 1) > 1):
        dx, dy = (run["cols"] - 1) * run["pitch_x"], -(run["rows"] - 1) * run["pitch_y"]
        last = [whole[0] + dx, whole[1] + dy, whole[2] + dx, whole[3] + dy]
        if _outside(last, fw, fh) and not _outside(whole, fw, fh):
            out.append({"code": "run_outside_field", "cols": run["cols"], "rows": run["rows"], "box": r1(last),
                        "field": [fw, fh]})
    return out


def import_warnings(info: Dict, placed: Dict, field: Dict) -> List[Dict]:
    """The DXF's own warnings plus its size as placed (where it lands: layout_warnings)."""
    out = list(info["warnings"])
    fw, fh = float(field["w"]), float(field["h"])
    w, h = placed["size"]
    if max(w, h) > 10 * max(fw, fh):
        out.append({"code": "huge", "size": r1([w, h])})
    elif max(w, h) < 0.5:
        out.append({"code": "tiny", "size": [round(w, 3), round(h, 3)]})
    if info.get("truncated"):
        out.append({"code": "preview_cut"})
    return out


def message(w: Dict) -> str:
    """English text of a warning (the browser has its own German and English texts)."""
    c = w["code"]
    if c == "outside_field":
        what = ("object %s" % w["object"]) if w.get("object") else "an unnamed object"
        return "%s lies outside the %.0f x %.0f mm lens field (x %.1f..%.1f, y %.1f..%.1f mm)" % (
            what, w["field"][0], w["field"][1], w["box"][0], w["box"][2], w["box"][1], w["box"][3])
    if c == "larger_than_plate":
        return "the layout is %.1f x %.1f mm, larger than the %.0f x %.0f mm plate" % (
            w["size"][0], w["size"][1], w["plate"][0], w["plate"][1])
    if c == "run_outside_field":
        return "with %d x %d plates per run the last plate leaves the lens field" % (w["cols"], w["rows"])
    if c == "no_units":
        return "the drawing has no units ($INSUNITS 0): read as mm"
    if c == "units":
        return "the drawing is in %s: if EzCad reads the numbers as mm, scale %g gives its true size" % (
            w["unit"], w.get("unit_mm") or 1)
    if c in ("text", "spline", "annotation", "fill", "image", "solid3d"):
        what = {"text": "texts (convert to outlines/curves in the CAD program)",
                "spline": "splines (some are dropped or approximated: convert to polylines)",
                "annotation": "dimensions/leaders (usually dropped)", "fill": "fills (dropped or not hatched)",
                "image": "images (dropped)", "solid3d": "3D objects (dropped)"}[c]
        return "EzCad may drop %s: %s" % (what, ", ".join("%d %s" % (n, t) for t, n in w["types"].items()))
    if c == "blocks":
        return "%d block reference(s): EzCad may resolve them differently" % w["count"]
    if c == "repaired":
        return "the file had %d error(s), repaired while reading" % w["count"]
    if c == "huge":
        return "the drawing is %.0f x %.0f mm: wrong units or scale?" % tuple(w["size"])
    if c == "tiny":
        return "the drawing is only %g x %g mm: wrong units or scale?" % tuple(w["size"])
    if c == "preview_cut":
        return "the preview shows only part of the drawing (very many points)"
    return c
