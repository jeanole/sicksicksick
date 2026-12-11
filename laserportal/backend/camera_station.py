"""The camera at the station: calibrate it against the laser field, see where the part lies, and
put the layout on it.

Everything is done with the red light and what the laser can already do (red light on and off,
alignment shift and rotation): nothing is burnt, nothing new is asked of the laser DLL.

  calibrate   the red-light frame of the loaded job is shown at nine places of the field; where the
              camera sees it gives the pixel -> mm relation on the part's surface.
  measure     red light off: find the plate (a rectangle of the template's plate size). Red light on:
              find the frame. Both in one picture: how far the frame is from its place on the plate.
  auto_align  measure, move the layout by what is missing, measure again; ends when it sits within
              the tolerance. The red light stays on so the operator sees the result in the live view.
  teach       the operator has aligned a part by hand: keep where the frame sits on the plate as this
              template's target (default: centred and parallel).

Parts that are no plate of a known size (pipes, vessels, round pieces) are taught by example:
  take_empty  a picture of the field without the part (the jig stays in): what differs from it later
              is the part.
  teach(shape) the operator has aligned one part by hand: its outline and where the frame sat are
              kept. Every later part is found by laying its outline over the taught one.

The focus is a separate function and never part of the alignment: the height of the laser is not
moved by software.
  focus       reads the two red pointer dots (they meet on the surface at the focus distance) from
              one picture and says how many mm the surface is too high or too low. The operator moves
              the column and watches the number.
  focus_teach once, with a gauge block: the dots at focus, and with the surface a known amount higher.

Calibration, targets and pictures are kept in the portal database (camera_data), changes in the
change log.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
from typing import Dict, List, Optional, Tuple

from ..common import states as S
from .camera import Camera, CameraError
from .changelog import log_change
from .service import Portal, PortalError, _uname

log = logging.getLogger("laserportal.camera")

ALIGN_LIMIT_MM, ALIGN_LIMIT_DEG = 50.0, 45.0   # as the agent's (controller.ALIGN_LIMIT_*)
CAL_GRID = ((-1, 1), (0, 1), (1, 1), (-1, 0), (0, 0), (1, 0), (-1, -1), (0, -1), (1, -1))
CAL_MIN_POINTS = 6
CAL_MAX_RMS_MM = 1.0       # a fit worse than this is not kept: something moved, or a reflection was taken for the frame
SHAPE_MAX_RMS_MM = 1.5     # outlines further apart than this are not the taught part
SHAPE_AREA = (0.7, 1.4)    # ... nor is one this much smaller or larger
NOT_STORED_IN_LOG = ("h", "points", "ref", "jpg")   # too long for the change log


class CameraStation:
    def __init__(self, portal: Portal, camera: Camera, settle_s: float = 0.6, frames: int = 6,
                 tol_mm: float = 0.15, tol_deg: float = 0.2, max_steps: int = 4, focus_tol_mm: float = 0.5):
        self.portal, self.camera = portal, camera
        self.settle_s, self.frames = float(settle_s), int(frames)
        self.tol_mm, self.tol_deg, self.max_steps = float(tol_mm), float(tol_deg), int(max_steps)
        self.focus_tol_mm = float(focus_tol_mm)
        self._busy = threading.Lock()
        self.last: Optional[Dict] = None   # the last measurement, for the overlay of the live view

    # -- storage --------------------------------------------------------------------------

    def _get(self, key: str) -> Optional[Dict]:
        with self.portal.db.connect() as conn:
            r = conn.execute("SELECT value FROM camera_data WHERE key = ?", (key,)).fetchone()
        return json.loads(r["value"]) if r else None

    def _put(self, key: str, value: Optional[Dict], user: Optional[Dict], note: Optional[str] = None) -> None:
        with self.portal.db.connect() as conn:
            old = conn.execute("SELECT value FROM camera_data WHERE key = ?", (key,)).fetchone()
            if value is None:
                conn.execute("DELETE FROM camera_data WHERE key = ?", (key,))
            else:
                conn.execute("INSERT OR REPLACE INTO camera_data (key, value, updated_at, updated_by) VALUES (?, ?, ?, ?)",
                             (key, json.dumps(value), time.time(), _uname(user)))
            brief = (lambda v: None if v is None else {k: x for k, x in v.items() if k not in NOT_STORED_IN_LOG})
            log_change(conn, _uname(user), "camera", key, "value", brief(json.loads(old["value"]) if old else None),
                       brief(value), note=note)

    def calibration(self) -> Optional[Dict]:
        return self._get("calibration")

    def target(self, template_name: str) -> Optional[Dict]:
        return self._get("target:" + template_name)

    def focus_calibration(self) -> Optional[Dict]:
        return self._get("focus")

    @property
    def is_mock(self) -> bool:
        return self.camera.source == "mock" and self.camera.scene is not None

    # -- state ----------------------------------------------------------------------------

    def status(self) -> Dict:
        cal = self.calibration()
        cam = self.camera.status()
        fits = None
        if cal and cam["size"]:
            fits = list(cal["size"]) == list(cam["size"])
        return {"camera": cam,
                "calibration": None if cal is None else {k: cal[k] for k in ("at", "by", "rms_mm", "max_mm", "mm_per_px",
                                                                           "size", "points_used", "template")},
                "calibration_fits": fits,
                "tolerance": {"mm": self.tol_mm, "deg": self.tol_deg, "focus_mm": self.focus_tol_mm},
                "focus": self._focus_brief(self.focus_calibration()),
                "mock": self.camera.scene.demo_state() if self.is_mock else None,
                "last": self.last}

    # -- helpers --------------------------------------------------------------------------

    def _agent(self, fn, *args):
        return self.portal._agent(fn, *args)

    def _loaded(self) -> Dict:
        """The agent's state with a job loaded for one plate; refuses anything else."""
        st = self._agent(self.portal.agent.status)
        if st.get("state") not in (S.LOADED, S.PREVIEW) or not st.get("job"):
            raise PortalError(409, "camera: load a job first (the laser must be Loaded or showing the red light)")
        slots = st["job"].get("slots") or []
        if len(slots) != 1 or slots[0].get("dx") or slots[0].get("dy"):
            raise PortalError(409, "camera: works for one plate per run so far, this run has several")
        return st

    def _template(self, st: Dict) -> Dict:
        jid = str(st["job"]["job_id"])
        try:
            tid = (self.portal.get_batch(int(jid[1:])) if jid.startswith("B") else self.portal.get_job(int(jid)))["template"]["id"]
        except (ValueError, PortalError):
            raise PortalError(409, "camera: the loaded job is not one of the portal's")
        with self.portal.db.connect() as conn:
            return self.portal._template(conn, tid)

    def _red(self, on: bool) -> None:
        st = self._agent(self.portal.agent.status)
        if on:
            # The frame of the whole layout, whatever the operator had the red light show.
            self._agent(self.portal.agent.preview_start, "frame", "")
        elif st.get("state") == S.PREVIEW:
            self._agent(self.portal.agent.preview_stop)

    def _restore_red(self, before: Dict) -> None:
        """The red light as it was before a measurement (on with its mode and object, or off)."""
        try:
            if before.get("state") == S.PREVIEW:
                p = before.get("preview") or {}
                self._agent(self.portal.agent.preview_start, p.get("mode") or "frame", p.get("entity") or "")
            else:
                self._red(False)
        except PortalError as e:  # the laser went to Error meanwhile: the measurement's own error matters more
            log.warning("red light not restored: %s", e.message)

    def _median(self, frames: List):
        import numpy as np

        return np.median(np.stack(frames), axis=0).astype(np.uint8)

    def _off_frame(self):
        self._red(False)
        time.sleep(min(self.settle_s, 0.3))
        return self._median(self._cam(3))

    def _on_frames(self) -> List:
        self._red(True)
        time.sleep(self.settle_s)   # at least one pass of the outline at its new place
        return self._cam(self.frames)

    def _cam(self, n: int) -> List:
        try:
            return self.camera.fresh(n)
        except CameraError as e:
            raise PortalError(503, "camera: %s" % e)

    def _vision(self):
        try:
            from . import vision
        except ImportError as e:
            raise PortalError(503, "camera: OpenCV is not installed (%s)" % e)
        return vision

    def _h(self, frame):
        import numpy as np

        cal = self.calibration()
        if cal is None:
            raise PortalError(409, "camera: not calibrated yet (Station > Camera > Calibrate)")
        if list(cal["size"]) != [frame.shape[1], frame.shape[0]]:
            raise PortalError(409, "camera: the picture is %d x %d now but was %d x %d when calibrated: calibrate again"
                              % (frame.shape[1], frame.shape[0], cal["size"][0], cal["size"][1]))
        return np.array(cal["h"], dtype=np.float64)

    def _exclusive(self):
        if not self._busy.acquire(blocking=False):
            raise PortalError(409, "camera: another measurement is running")
        return self._busy

    # -- calibrate ------------------------------------------------------------------------

    def calibrate(self, user: Optional[Dict] = None) -> Dict:
        V = self._vision()
        lock = self._exclusive()
        try:
            st = self._loaded()
            a0 = dict(st["job"]["align"])
            t = self._template(st)
            fw, fh = self.portal.field_width_mm, self.portal.field_height_mm
            # How far the frame may go: it must stay in the field. The plate is at least as large as
            # the layout; without a plate size a quarter of the field is taken.
            pw, ph = t.get("plate_width_mm") or fw / 2, t.get("plate_height_mm") or fh / 2
            sx, sy = min((fw - pw) / 2 * 0.9, ALIGN_LIMIT_MM * 0.9), min((fh - ph) / 2 * 0.9, ALIGN_LIMIT_MM * 0.9)
            if sx < 5 or sy < 5:
                raise PortalError(409, "camera: this layout fills the field, there is no room to move it: "
                                       "calibrate with a small one (Station > open test job)")
            px, mm, missed = [], [], []
            try:
                off = self._off_frame()
                for i, j in CAL_GRID:
                    dx, dy = i * sx, j * sy
                    self._agent(self.portal.agent.align, {"dx": dx, "dy": dy, "angle": 0.0})
                    try:
                        o = V.find_outline(self._on_frames(), off)
                    except V.VisionError as e:
                        if e.code == "light_changed":
                            raise PortalError(409, "camera: %s" % e)
                        missed.append([dx, dy])
                        continue
                    px.append([o["cx"], o["cy"]])
                    mm.append([a0.get("cx", 0.0) + dx, a0.get("cy", 0.0) + dy])
            finally:
                try:
                    self._agent(self.portal.agent.align, {k: a0.get(k, 0.0) for k in ("dx", "dy", "angle")})
                except PortalError as e:
                    log.warning("alignment not restored after calibrating: %s", e.message)
                self._restore_red(st)
            if len(px) < CAL_MIN_POINTS:
                raise PortalError(409, "camera: the red light was seen at only %d of %d places: is the whole field "
                                       "in the picture, and the picture not too bright?" % (len(px), len(CAL_GRID)))
            try:
                fit = V.fit_calibration(px, mm)
            except V.VisionError as e:
                raise PortalError(409, "camera: %s" % e)
            if fit["rms_mm"] > CAL_MAX_RMS_MM:
                raise PortalError(409, "camera: the places seen do not fit together (%.1f mm off on average): "
                                       "did something move, or does the part reflect the red light?" % fit["rms_mm"])
            import numpy as np

            cal = {"h": fit["h"], "rms_mm": round(fit["rms_mm"], 3), "max_mm": round(fit["max_mm"], 3),
                   "mm_per_px": round(V.mm_per_px(np.array(fit["h"])), 4), "size": [int(off.shape[1]), int(off.shape[0])],
                   "points": [{"px": p, "mm": m, "err_mm": round(e, 3)} for p, m, e in zip(px, mm, fit["errors_mm"])],
                   "points_used": len(px), "missed": missed, "template": t["name"], "at": time.time(), "by": _uname(user)}
            self._put("calibration", cal, user, note="%d places, rms %.2f mm" % (len(px), fit["rms_mm"]))
            self.last = None
            return self.status()
        finally:
            lock.release()

    def forget_calibration(self, user: Optional[Dict] = None) -> Dict:
        self._put("calibration", None, user)
        self.last = None
        return self.status()

    # -- measure --------------------------------------------------------------------------

    def _prepare(self, st: Dict, as_plate: bool = False) -> Dict:
        """Red light off, one look at the part. Returns what the alignment needs: the picture, pixel ->
        mm, and where the frame belongs. A part taught by its outline is found by its outline;
        otherwise (or with AS_PLATE) a plate of the template's size is looked for."""
        V = self._vision()
        t = self._template(st)
        target = self.target(t["name"])
        shape = bool(target) and target.get("kind") == "shape"
        if as_plate and shape:
            target, shape = None, False
        if not shape and (not t.get("plate_width_mm") or not t.get("plate_height_mm")):
            raise PortalError(409, "camera: template %s has no plate size (Templates, step 3) and no part was taught "
                                   "for it (Align > Teach a part)" % t["name"])
        off = self._off_frame()
        h = self._h(off)
        field = (self.portal.field_width_mm, self.portal.field_height_mm)
        look = {"t": t, "off": off, "h": h, "target": target, "shape": shape, "focus": self._focus_note(off)}
        try:
            return self._find_part(look, field)
        except PortalError as e:
            # Out of focus the camera on the head sees the field larger or smaller than it was
            # calibrated and taught: often the reason a part is not found.
            f = look["focus"]
            if f and not f["ok"] and e.status_code == 409:
                raise PortalError(409, "%s (focus: %.1f mm off, set the focus first)" % (e.message, abs(f["mm"])))
            raise

    def _focus_note(self, frame) -> Optional[Dict]:
        """What the focus dots in the picture taken for the alignment say, for a note next to its
        result: None when the focus was not taught or cannot be read. The alignment never waits for
        it and never depends on it."""
        cal = self.focus_calibration()
        if cal is None or "ka" not in cal:
            return None
        try:
            f = self._read_focus(frame, cal)
        except Exception as e:  # noqa: BLE001 - a note must never stop the alignment
            log.warning("focus note not read: %s", e)
            return None
        if f["problem"] or f["mm"] is None:
            return None
        return {"mm": f["mm"], "sure": f["sure"], "ok": f["ok"], "move": f["move"], "tolerance_mm": self.focus_tol_mm}

    def _find_part(self, look: Dict, field: Tuple[float, float]) -> Dict:
        V = self._vision()
        t, off, h, target, shape = look["t"], look["off"], look["h"], look["target"], look["shape"]
        try:
            if shape:
                part = V.part_outline(off, self._empty_picture(t["name"]), h, field)
                lay = V.lay_over(target["ref"], part)
                grown = part["area_mm2"] / max(target["ref"]["area_mm2"], 1e-6)
                if lay["rms_mm"] > SHAPE_MAX_RMS_MM or not SHAPE_AREA[0] <= grown <= SHAPE_AREA[1]:
                    raise PortalError(409, "camera: what lies in the field does not look like the part taught for "
                                           "template %s (outlines %.1f mm apart, %d %% of its area): is it the right "
                                           "part, the same side up, and the head at focus height?"
                                      % (t["name"], lay["rms_mm"], round(grown * 100)))
                fx, fy = V.rotate(target["f"][0], target["f"][1], lay["angle"])
                look.update(part=part, lay=lay, want=(fx + lay["tx"], fy + lay["ty"]), want_angle=target["a"] + lay["angle"])
            else:
                size = (float(t["plate_width_mm"]), float(t["plate_height_mm"]))
                plates = V.find_plates(off, h, size, field)
                if not plates:
                    raise V.VisionError("no_plate", "no part of %g x %g mm is seen in the field" % size)
                look.update(plates=plates, size=size)
        except V.VisionError as e:
            raise PortalError(409, "camera: %s" % e)
        return look

    def _see_outline(self, st: Dict, look: Dict) -> Dict:
        """Red light on: where the frame is, and how far from where it belongs."""
        V = self._vision()
        h, a = look["h"], st["job"]["align"]
        r = lambda v: round(float(v), 3)  # noqa: E731
        try:
            outline = V.find_outline(self._on_frames(), look["off"], h)
            if look["shape"]:
                part, lay = look["part"], look["lay"]
                c = V.correction_to(outline, look["want"], look["want_angle"], a.get("angle", 0.0))
                seen = {"cx": r(part["cx"]), "cy": r(part["cy"]), "angle": r(lay["angle"]), "others": 0,
                        "fit_mm": r(lay["rms_mm"]), "turn_unsure": lay["turn_unsure"], "clipped": part["clipped"]}
                pts = part["points"][::max(1, len(part["points"]) // 120)]
            else:
                plate = V.pick_plate(look["plates"], (outline["cx"], outline["cy"]))
                c = V.correction(outline, plate, a.get("angle", 0.0), look["target"])
                seen = {"cx": r(plate["cx"]), "cy": r(plate["cy"]), "angle": r(c["plate_angle"]), "w": r(plate["w"]),
                        "h": r(plate["h"]), "expected": list(look["size"]), "others": len(look["plates"]) - 1}
                pts = plate["corners"]
        except V.VisionError as e:
            raise PortalError(409, "camera: %s" % e)
        # Where the frame belongs, for the picture: the outline moved by the correction.
        want = []
        for x, y in outline["corners"]:
            rx, ry = V.rotate(x - outline["cx"], y - outline["cy"], c["angle"])
            want.append([outline["cx"] + c["dx"] + rx, outline["cy"] + c["dy"] + ry])
        return {"at": time.time(), "job_id": st["job"]["job_id"], "mode": "shape" if look["shape"] else "plate",
                "plate": seen, "focus": look["focus"],
                "outline": {"cx": r(outline["cx"]), "cy": r(outline["cy"]), "angle": r(c["outline_angle"]),
                            "long": r(outline["long"]), "short": r(outline["short"])},
                "correction": {"dx": r(c["dx"]), "dy": r(c["dy"]), "angle": r(c["angle"])},
                "off": {"mm": r(c["off"]["mm"]), "deg": r(c["off"]["deg"])},
                "ok": c["off"]["mm"] <= self.tol_mm and c["off"]["deg"] <= self.tol_deg,
                "align": {k: r(a.get(k, 0.0)) for k in ("dx", "dy", "angle")}, "taught": look["target"] is not None,
                "px": {"plate": V.to_px(h, pts).round(1).tolist(),
                       "outline": V.to_px(h, outline["corners"]).round(1).tolist(),
                       "target": V.to_px(h, want).round(1).tolist()}}

    def measure(self) -> Dict:
        lock = self._exclusive()
        try:
            st = self._loaded()
            try:
                self.last = self._see_outline(st, self._prepare(st))
            finally:
                self._restore_red(st)
            return self.last
        finally:
            lock.release()

    def auto_align(self, user: Optional[Dict] = None) -> Dict:
        """Move the layout onto the part. Returns the last measurement with "steps" and "converged";
        the red light is left on."""
        lock = self._exclusive()
        try:
            st = before = self._loaded()
            start = dict(st["job"]["align"])
            try:
                look = self._prepare(st)
                steps = 0
                while True:
                    m = self._see_outline(st, look)
                    if m["ok"] or steps >= self.max_steps:
                        break
                    a = st["job"]["align"]
                    new = {k: a.get(k, 0.0) + m["correction"][k] for k in ("dx", "dy", "angle")}
                    if abs(new["dx"]) > ALIGN_LIMIT_MM or abs(new["dy"]) > ALIGN_LIMIT_MM or abs(new["angle"]) > ALIGN_LIMIT_DEG:
                        raise PortalError(409, "camera: the part lies too far off (%.1f mm, %.1f degrees needed; the "
                                               "limit is %.0f mm, %.0f degrees): move the part"
                                          % (max(abs(new["dx"]), abs(new["dy"])), abs(new["angle"]), ALIGN_LIMIT_MM, ALIGN_LIMIT_DEG))
                    st = self._agent(self.portal.agent.align, new)
                    steps += 1
            except Exception:
                # Half-way is worse than not at all: back to where the operator had it. After any
                # error, not only the portal's own: one from the picture analysis or an unexpected
                # answer of the agent must not leave a half-corrected alignment for the next mark.
                try:
                    self._agent(self.portal.agent.align, {k: start.get(k, 0.0) for k in ("dx", "dy", "angle")})
                except Exception as e:  # noqa: BLE001 - the first error is the one to report
                    log.warning("camera auto-align: alignment not put back: %s", e)
                try:
                    self._restore_red(before)  # as it was when auto-align began, not after its steps
                except Exception as e:  # noqa: BLE001
                    log.warning("camera auto-align: red light not put back: %s", e)
                raise
            m.update(steps=steps, converged=bool(m["ok"]), template=look["t"]["name"])
            self.last = m
            log.info("camera auto-align job %s: %d step(s), %s, off %.2f mm %.2f deg, align dx=%+.2f dy=%+.2f angle=%+.2f",
                     m["job_id"], steps, "ok" if m["ok"] else "NOT within tolerance", m["off"]["mm"], m["off"]["deg"],
                     m["align"]["dx"], m["align"]["dy"], m["align"]["angle"])
            return m
        finally:
            lock.release()

    def teach(self, user: Optional[Dict] = None, shape: Optional[bool] = None) -> Dict:
        """The frame sits on this part as it should (aligned by hand): keep that as the template's target.

        SHAPE True: keep the part's outline too (a part of any shape; needs the picture of the empty
        field). False: a plate of the template's size. None: as this template was taught before."""
        V = self._vision()
        lock = self._exclusive()
        try:
            st = self._loaded()
            t = self._template(st)
            old = self.target(t["name"])
            if shape is None:
                shape = bool(old) and old.get("kind") == "shape"
            r = lambda v: round(float(v), 3)  # noqa: E731
            try:
                if shape:
                    off = self._off_frame()
                    h = self._h(off)
                    try:
                        part = V.part_outline(off, self._empty_picture(t["name"]), h,
                                              (self.portal.field_width_mm, self.portal.field_height_mm))
                        outline = V.find_outline(self._on_frames(), off, h)
                    except V.VisionError as e:
                        raise PortalError(409, "camera: %s" % e)
                    target = {"kind": "shape",
                              "ref": {"points": [[round(float(x), 2), round(float(y), 2)] for x, y in part["points"]],
                                      **{k: r(part[k]) for k in ("cx", "cy", "axis", "long", "area_mm2")}},
                              "f": [r(outline["cx"]), r(outline["cy"])],
                              "a": r(V.outline_angle(outline, st["job"]["align"].get("angle", 0.0))),
                              "clipped": part["clipped"]}
                else:
                    look = self._prepare(st, as_plate=True)
                    try:
                        outline = V.find_outline(self._on_frames(), look["off"], look["h"])
                        plate = V.pick_plate(look["plates"], (outline["cx"], outline["cy"]))
                    except V.VisionError as e:
                        raise PortalError(409, "camera: %s" % e)
                    p = V.placement(outline, plate, st["job"]["align"].get("angle", 0.0))
                    target = {"kind": "plate", "ox": r(p["ox"]), "oy": r(p["oy"]), "angle": r(p["angle"])}
            finally:
                self._restore_red(st)
            target.update(at=time.time(), by=_uname(user))
            self._put("target:" + t["name"], target, user)
            self.last = None
            return {"template": t["name"], "target": self._target_brief(target)}
        finally:
            lock.release()

    @staticmethod
    def _target_brief(target: Optional[Dict]) -> Optional[Dict]:
        if target is None:
            return None
        out = {k: v for k, v in target.items() if k != "ref"}
        out.setdefault("kind", "plate")
        if "ref" in target:
            out.update(points=len(target["ref"]["points"]), area_mm2=target["ref"]["area_mm2"], long=target["ref"]["long"])
        return out

    def forget_target(self, template_name: str, user: Optional[Dict] = None) -> Dict:
        """Forget what was taught for a template: the target, and the picture of the empty field."""
        for key in ("target:", "bg:"):
            if self._get(key + template_name) is not None:
                self._put(key + template_name, None, user)
        self.last = None
        return self.teaching(template_name)

    # -- parts of any shape: the empty field ----------------------------------------------

    def take_empty(self, user: Optional[Dict] = None) -> Dict:
        """A picture of the field without the part, for the loaded job's template."""
        import cv2

        lock = self._exclusive()
        try:
            st = self._loaded()
            t = self._template(st)
            try:
                off = self._off_frame()
            finally:
                self._restore_red(st)
            ok, buf = cv2.imencode(".jpg", off, [cv2.IMWRITE_JPEG_QUALITY, 95])
            if not ok:
                raise PortalError(500, "camera: the picture could not be packed as JPEG")
            self._put("bg:" + t["name"], {"jpg": base64.b64encode(buf.tobytes()).decode("ascii"),
                                          "size": [int(off.shape[1]), int(off.shape[0])], "at": time.time(),
                                          "by": _uname(user)}, user)
            self.last = None
            return self.teaching(t["name"])
        finally:
            lock.release()

    def _empty_picture(self, template_name: str):
        import cv2
        import numpy as np

        bg = self._get("bg:" + template_name)
        if bg is None:
            raise PortalError(409, "camera: no picture of the empty field for template %s yet (Align > Teach a part, "
                                   "step 1)" % template_name)
        return cv2.imdecode(np.frombuffer(base64.b64decode(bg["jpg"]), np.uint8), cv2.IMREAD_COLOR)

    def empty_jpeg(self, template_name: str) -> bytes:
        bg = self._get("bg:" + template_name)
        if bg is None:
            raise PortalError(404, "camera: no picture of the empty field for template %s" % template_name)
        return base64.b64decode(bg["jpg"])

    def teaching(self, template_name: Optional[str] = None) -> Dict:
        """What was taught for a template (default: the loaded job's): target and empty field."""
        t = None
        if template_name is None:
            try:
                st = self._agent(self.portal.agent.status)
                if st.get("job"):
                    t = self._template(st)
                    template_name = t["name"]
            except PortalError:
                pass
            if template_name is None:
                return {"template": None, "target": None, "empty": None, "plate": None}
        else:
            with self.portal.db.connect() as conn:
                row = conn.execute("SELECT id FROM template WHERE name = ? ORDER BY active DESC, version DESC",
                                   (template_name,)).fetchone()
                t = self.portal._template(conn, row["id"]) if row else None
        bg = self._get("bg:" + template_name)
        plate = [t["plate_width_mm"], t["plate_height_mm"]] if t and t.get("plate_width_mm") and t.get("plate_height_mm") else None
        return {"template": template_name, "target": self._target_brief(self.target(template_name)),
                "empty": None if bg is None else {k: bg[k] for k in ("size", "at", "by")}, "plate": plate}

    # -- focus: the two red pointer dots --------------------------------------------------

    @staticmethod
    def _focus_brief(cal: Optional[Dict]) -> Optional[Dict]:
        if cal is None:
            return None
        return {"ready": "ka" in cal, **{k: cal.get(k) for k in ("at", "by", "gauge_mm", "split_px_per_mm", "size")}}

    def focus(self) -> Dict:
        """How far the surface is from focus, from one picture. Changes nothing; meant to be asked
        again and again while the operator moves the column.

        {"problem": None or "red_light" | "marking" | "no_dots" | "size" | "not_calibrated" |
         "half_calibrated" | "unclear", "dots": [{"x", "y"}], "mm": + = surface too high (head up),
         "sure": direction known, "ok": within the tolerance, "move": "up" | "down" | None}
        """
        cal = self.focus_calibration()
        out = {"problem": None, "dots": [], "mm": None, "sure": False, "ok": False, "move": None, "apart_px": None,
               "tolerance_mm": self.focus_tol_mm, "calibration": self._focus_brief(cal), "size": None,
               "p0": cal.get("p0") if cal else None, "at": time.time()}
        try:
            state = self._agent(self.portal.agent.status).get("state")
        except PortalError:
            state = None   # the laser PC's agent does not answer: the dots can be read all the same
        if state in (S.PREVIEW, S.MARKING):
            # The red-light frame is as red as the dots, and a mark outshines both.
            out["problem"] = "red_light" if state == S.PREVIEW else "marking"
            return out
        try:
            frame = self.camera.fresh(1, skip=1, timeout=4.0)[0]   # taken after the question, not before
        except CameraError as e:
            raise PortalError(503, "camera: %s" % e)
        out.update(self._read_focus(frame, cal))
        return out

    def _read_focus(self, frame, cal: Optional[Dict]) -> Dict:
        """The focus dots in one picture (red light off) against the focus calibration."""
        V = self._vision()
        out = {"problem": None, "dots": [], "mm": None, "sure": False, "ok": False, "move": None, "apart_px": None}
        out["size"] = [int(frame.shape[1]), int(frame.shape[0])]
        dots = V.find_red_dots(frame)
        out["dots"] = [{"x": round(d["x"], 1), "y": round(d["y"], 1)} for d in dots]
        if len(dots) == 2:
            out["apart_px"] = round(((dots[0]["x"] - dots[1]["x"]) ** 2 + (dots[0]["y"] - dots[1]["y"]) ** 2) ** 0.5, 1)
        if not dots:
            out["problem"] = "no_dots"
        elif cal is None or "ka" not in cal:
            out["problem"] = "not_calibrated" if cal is None else "half_calibrated"
        elif list(cal["size"]) != out["size"]:
            out["problem"] = "size"
        else:
            f = V.focus_height(dots, cal)
            if f["mm"] is None:
                out["problem"] = "unclear"
            else:
                mm = float(f["mm"])
                out.update(mm=round(mm, 2), sure=bool(f["sure"]), ok=abs(mm) <= self.focus_tol_mm)
                if not out["ok"] and f["sure"]:
                    out["move"] = "up" if mm > 0 else "down"
        return out

    def focus_teach(self, step: str, gauge_mm: Optional[float] = None, user: Optional[Dict] = None) -> Dict:
        """Step "focus": the surface is at focus now (the dots meet). Step "gauge": a gauge block of
        GAUGE_MM lies on that surface (the dots are apart). Both together are the calibration."""
        V = self._vision()
        if step not in ("focus", "gauge"):
            raise PortalError(400, "camera: step must be focus or gauge")
        lock = self._exclusive()
        try:
            try:
                state = self._agent(self.portal.agent.status).get("state")
            except PortalError:
                state = None
            if state in (S.PREVIEW, S.MARKING):
                raise PortalError(409, "camera: switch the red light off first (its frame is as red as the focus dots)")
            # The middle of several pictures: a dot that flickers on a rough surface moves a little.
            frames = self._cam(5)
            sets = [V.find_red_dots(f) for f in frames]
            size = [int(frames[0].shape[1]), int(frames[0].shape[0])]
            n = sorted(len(d) for d in sets)[len(sets) // 2]
            sets = [d for d in sets if len(d) == n]
            if n == 0:
                raise PortalError(409, "camera: no red dot is seen: are the focus pointers on, and inside the picture?")
            dots = self._mean_dots(sets)
            if step == "focus":
                # Meeting: one dot, or two with less than a dot's width between them.
                width = 2 * (sum(d["pixels"] for d in dots) / len(dots) / 3.1416) ** 0.5
                if n == 2 and ((dots[0]["x"] - dots[1]["x"]) ** 2 + (dots[0]["y"] - dots[1]["y"]) ** 2) ** 0.5 > 2 * width:
                    raise PortalError(409, "camera: the two dots are far apart: move the column until they meet, then "
                                           "press again")
                cal = {"at_focus": dots, "size": size, "at": time.time(), "by": _uname(user)}
                self._put("focus", cal, user, note="dots at focus")
            else:
                cal = self.focus_calibration()
                if cal is None or "at_focus" not in cal:
                    raise PortalError(409, "camera: first step 1, with the surface at focus")
                if list(cal["size"]) != size:
                    raise PortalError(409, "camera: the picture has another size than at step 1: do step 1 again")
                try:
                    fit = V.fit_focus(cal["at_focus"], dots, float(gauge_mm or 0.0))
                except V.VisionError as e:
                    raise PortalError(409, "camera: %s" % e)
                cal = {"at_focus": cal["at_focus"], "at_gauge": dots, "gauge_mm": float(gauge_mm), "size": size,
                       "at": time.time(), "by": _uname(user),
                       **{k: fit[k] for k in ("p0", "ka", "kb")}, "split_px_per_mm": round(fit["split_px_per_mm"], 3)}
                self._put("focus", cal, user, note="gauge %g mm, dots move apart %.1f px per mm" % (gauge_mm, fit["split_px_per_mm"]))
            return self.focus()
        finally:
            lock.release()

    @staticmethod
    def _mean_dots(sets: List[List[Dict]]) -> List[Dict]:
        """The same dots from several pictures, averaged (two dots: paired left to right)."""
        sets = [sorted(d, key=lambda p: (p["x"], p["y"])) for d in sets]
        mean = lambda i, k: round(sum(d[i][k] for d in sets) / len(sets), 2)  # noqa: E731
        return [{"x": mean(i, "x"), "y": mean(i, "y"), "pixels": mean(i, "pixels")} for i in range(len(sets[0]))]

    def forget_focus(self, user: Optional[Dict] = None) -> Dict:
        if self.focus_calibration() is not None:
            self._put("focus", None, user)
        return self.focus()

    # -- the demo's drawn compartment -----------------------------------------------------

    def mock(self, action: str) -> Dict:
        """What the operator would do by hand on the machine: take the part out, move the column,
        lay a gauge on. Only with the drawn camera."""
        if not self.is_mock:
            raise PortalError(404, "camera: only the demo's drawn camera can do this")
        try:
            return self.camera.scene.demo(action)
        except ValueError as e:
            raise PortalError(400, "camera: %s" % e)
