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

Where the camera sits (MOUNT):
  housing     fixed to the housing (the default). Its picture never moves, so the picture of the
              empty field holds for every part and every template (taken once), plates are found as
              what differs from it, and a camera that was knocked is noticed: before every
              measurement the picture is compared with the one taken at calibration. A part lying
              higher looks larger: plates are found by their proportions, and the alignment learns
              how much larger from how far the red-light frame moved for a step it was given.
  head        on the laser head. At focus it sees every part from the same distance, but its picture
              changes with the column's height: the empty field is per template, and no check for a
              moved camera is made.

The focus is a separate function and never part of the alignment: the height of the laser is not
moved by software.
  focus       reads the two red pointer dots (they meet on the surface at the focus distance) from
              one picture and says how many mm the surface is too high or too low. The operator moves
              the column and watches the number.
  focus_teach once, with a gauge block: the dots at focus, and with the surface a known amount higher.

Calibration, targets and pictures are kept in the portal database (camera_data), changes in the
change log.

Logging (logger laserportal.camera, in portal.log and on the Logs page): every action (calibrate,
measure, auto-align, teach, empty field, focus teaching, position check) is numbered, "camera #12
auto-align: ...", so its lines can be found together, and ends with one line saying how it ended and
where the time went (pictures, waiting for the red light, laser, the analysis). Between those: what
was looked for and with which limits, every candidate seen and why it was or was not taken, the
numbers of each step. The focus check, asked twice a second, logs only when what it says changes.
The pictures an action looked at are kept as files (camera.keep_pictures: "failures", the default;
"all"; "off") in PICTURE_DIR with a .json of the action's numbers: a refusal on the machine can be
looked at, and the analysis tuned, on any PC afterwards.
"""

from __future__ import annotations

import base64
import contextlib
import itertools
import json
import logging
import os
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
# Pictures of the red light. The station waits until the agent reports a pass of the frame at the
# alignment it set has begun (asking every RED_POLL_S, at most RED_DRAWN_TIMEOUT_S), not a fixed time;
# then takes pictures until GATHER_QUIET in a row add less than GATHER_ADDS of the outline gathered,
# or one adds less and shows nearly all of it by itself (each picture catches the whole frame: two
# alike suffice; a galvo caught part-way by a short exposure needs more).
# A picture with fewer than GATHER_LIT_PX red pixels falls between two passes and is not counted.
RED_POLL_S = 0.02
RED_DRAWN_TIMEOUT_S = 3.0
GATHER_QUIET = 2
GATHER_ADDS = 0.02
GATHER_LIT_PX = 20
GATHER_WHOLE = 0.9         # ... or as soon as one adds less and shows this share of the outline by itself
HELD_S = 0.25              # the picture without the red light, when it was off already: the camera's last one, if this young
CAL_MAX_RMS_MM = 1.0       # a fit worse than this is not kept: something moved, or a reflection was taken for the frame
SHAPE_MAX_RMS_MM = 1.5     # outlines further apart than this are not the taught part
SHAPE_AREA = (0.7, 1.4)    # ... nor is one this much smaller or larger
NOT_STORED_IN_LOG = ("h", "points", "ref", "jpg")   # too long for the change log
MOUNTS = ("housing", "head")
MOVED_PX = 2.0             # the picture moved further than this since calibrating: the camera was moved
PLATE_SCALE_MAX = 1.5      # a fixed camera sees a plate this much larger at most (a part top a third of the way up to it)
SCALE_LIMITS = (0.5, 2.0)  # how much larger or smaller than calibrated a step may be seen, else it is not believed
FOCUS_TREND_S = 1.5        # the focus readings of this long show the direction the column moves
FOCUS_TREND_MM = 0.15      # ... nearer or further when the line through them changed by more than this
SHARED_EMPTY = "*"         # the empty field of a fixed camera, for every template that has none of its own
KEEP_PICTURES = ("failures", "all", "off")
PICTURES_KEPT = 400        # files in the picture folder at most (the oldest go): about 60 actions
SEEN_LOGGED = 8            # candidates per search written to the log at most (the best first)


def _f(v, nd: int = 2) -> str:
    """A number for the log: rounded, without a trailing zero tail."""
    try:
        return ("%." + str(nd) + "f") % float(v)
    except (TypeError, ValueError):
        return str(v)


def _xy(x, y, nd: int = 2) -> str:
    return "(%s, %s)" % (_f(x, nd), _f(y, nd))


class CameraStation:
    def __init__(self, portal: Portal, camera: Camera, settle_s: float = 0.6, frames: int = 6,
                 tol_mm: float = 0.15, tol_deg: float = 0.2, max_steps: int = 4, focus_tol_mm: float = 0.5,
                 mount: str = "housing", picture_dir: Optional[str] = None, keep_pictures: str = "failures"):
        if mount not in MOUNTS:
            raise ValueError("camera.mount must be one of %s, not %r" % (", ".join(MOUNTS), mount))
        if keep_pictures not in KEEP_PICTURES:
            raise ValueError("camera.keep_pictures must be one of %s, not %r" % (", ".join(KEEP_PICTURES), keep_pictures))
        self.picture_dir = picture_dir
        self.keep_pictures = keep_pictures if picture_dir else "off"
        self._numbers = itertools.count(1)
        self._act: Optional[Dict] = None      # the action running now (under self._busy)
        self._focus_said: Optional[Tuple] = None   # what the focus check said last, logged when it changes
        self.portal, self.camera = portal, camera
        self.mount = mount
        self.settle_s, self.frames = float(settle_s), int(frames)
        self.tol_mm, self.tol_deg, self.max_steps = float(tol_mm), float(tol_deg), int(max_steps)
        self.focus_tol_mm = float(focus_tol_mm)
        self._busy = threading.Lock()
        self.last: Optional[Dict] = None   # the last measurement, for the overlay of the live view
        self.position: Optional[Dict] = None   # the last check whether the camera was moved (fixed camera)
        self._focus_seen: List[Tuple[float, float]] = []   # (time, mm from focus) of the last readings
        self.gathered: Dict = {}   # how the last pictures of the red light were taken, for the log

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
    def fixed(self) -> bool:
        """The camera is fixed to the housing: its picture does not move with the column."""
        return self.mount == "housing"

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
        return {"camera": cam, "mount": self.mount, "position": self.position,
                "calibration": None if cal is None else {k: cal[k] for k in ("at", "by", "rms_mm", "max_mm", "mm_per_px",
                                                                           "size", "points_used", "template")},
                "calibration_fits": fits,
                "tolerance": {"mm": self.tol_mm, "deg": self.tol_deg, "focus_mm": self.focus_tol_mm},
                "focus": self._focus_brief(self.focus_calibration()),
                "mock": self.camera.scene.demo_state() if self.is_mock else None,
                "last": self.last}

    # -- helpers --------------------------------------------------------------------------

    def _agent(self, fn, *args):
        t0 = time.monotonic()
        try:
            return self.portal._agent(fn, *args)
        finally:
            if self._act is not None:
                self._act["laser_s"] += time.monotonic() - t0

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

    def _red(self, on: bool) -> bool:
        """Red light on (the frame of the whole layout) or off. Returns whether it was on before
        (for off; True for on)."""
        if on:
            # The frame of the whole layout, whatever the operator had the red light show.
            self._agent(self.portal.agent.preview_start, "frame", "")
            return True
        st = self._agent(self.portal.agent.status)
        if st.get("state") == S.PREVIEW:
            self._agent(self.portal.agent.preview_stop)
            return True
        return False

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

    def _wait(self, seconds: float) -> None:
        time.sleep(seconds)
        if self._act is not None:
            self._act["wait_s"] += seconds

    def _off_frame(self):
        if self._red(False):
            # The agent has ended the pass when it answers; the pictures the camera may still hand
            # out from before are skipped, and the median of three outvotes one late one.
            off = self._median(self._cam(3))
        else:
            # The red light was off already: the pictures from before are as good as new ones, and
            # the one the camera holds is used at once.
            off = self._median(self._cam(3, skip=0, held_s=HELD_S))
        self._picture("off", off)
        return off

    def _red_drawn(self) -> Dict:
        """Wait until the red light draws the frame where the job's alignment now puts it: until a
        pass at that alignment has begun (the agent tells which alignment the pass it draws now and
        its last whole pass have). The pictures then gather the outline until it is whole. An agent
        that does not tell: the fixed wait SETTLE_S, as before."""
        t0 = time.monotonic()
        end = t0 + max(RED_DRAWN_TIMEOUT_S, self.settle_s)
        polls = 0
        while True:
            st = self._agent(self.portal.agent.status)
            polls += 1
            pv = st.get("preview") or {}
            if "drawing" not in pv:
                self._wait(self.settle_s)
                return {"how": "fixed", "s": time.monotonic() - t0}
            want = (st.get("job") or {}).get("align")
            for which in ("drawing", "shown"):
                p = pv.get(which) or {}
                if p.get("align") == want and p.get("mode") == "frame" and not p.get("entity"):
                    return {"how": "drawn", "s": time.monotonic() - t0, "polls": polls, "pass": p.get("pass")}
            if st.get("state") != S.PREVIEW:
                raise PortalError(409, "camera: the red light went off while the camera waited for it (%s)" % st.get("state"))
            if time.monotonic() >= end:
                self._log("the red light did not draw the frame at its new place within %s s (now: %s); pictures "
                          "taken all the same", _f(end - t0, 1), json.dumps(pv.get("drawing"), sort_keys=True),
                          level=logging.WARNING)
                return {"how": "timeout", "s": time.monotonic() - t0, "polls": polls}
            self._wait(RED_POLL_S)

    def _on_frames(self, off, light: bool = True) -> List:
        """Pictures of the red light's frame, once it is drawn at its place: taken one by one until
        the outline they add up to stops growing (GATHER_QUIET pictures in a row add less than
        GATHER_ADDS of it, or one adds less and shows GATHER_WHOLE of it alone), at most SELF.FRAMES
        that show red light. LIGHT: switch it on first (it
        stays on between the places of a calibration)."""
        import numpy as np

        V = self._vision()
        if light:
            self._red(True)
        drawn = self._red_drawn()
        gather = V.RedGathering(off)
        frames: List = []
        lit = quiet = 0
        stream = self.camera.from_now()
        while lit < self.frames and len(frames) < 2 * self.frames + 2 and quiet < GATHER_QUIET:
            f = self._next_picture(stream)
            frames.append(f)
            own, added = gather.add(f)
            if own >= GATHER_LIT_PX:   # a picture between two passes shows no red light: not counted
                lit += 1
                quiet = quiet + 1 if lit > 1 and added < GATHER_ADDS else 0
                if quiet and own >= GATHER_WHOLE * gather.lit:
                    quiet = GATHER_QUIET   # this one alone shows (nearly) the whole outline, as the last
        self.gathered = dict(drawn, pictures=len(frames), lit=lit, whole=quiet >= GATHER_QUIET)
        if self._act is not None:
            self._act["shots"] += len(frames)
            if self.keep_pictures != "off":
                self._picture("on", np.max(np.stack(frames), axis=0))   # the whole outline, as the analysis sees it
        return frames

    def _gathered_text(self) -> str:
        g = self.gathered or {}
        if not g:
            return "-"
        how = {"drawn": "red light at its place after %s s" % _f(g.get("s"), 2),
               "fixed": "fixed wait %s s (the agent does not tell its passes)" % _f(g.get("s"), 2),
               "timeout": "red light NOT reported drawn within %s s" % _f(g.get("s"), 1)}.get(g.get("how"), "?")
        return "%s, %d pictures (%d with red light%s)" % (how, g.get("pictures", 0), g.get("lit", 0),
                                                         "" if g.get("whole") else ", the most allowed")

    def _next_picture(self, stream):
        t0 = time.monotonic()
        try:
            return next(stream)
        except CameraError as e:
            self._log("no pictures: %s", e, level=logging.WARNING)
            raise PortalError(503, "camera: %s" % e)
        finally:
            if self._act is not None:
                self._act["capture_s"] += time.monotonic() - t0

    def _cam(self, n: int, skip: int = 2, held_s: float = 0.0) -> List:
        t0 = time.monotonic()
        try:
            return self.camera.fresh(n, skip=skip, held_s=held_s)
        except CameraError as e:
            self._log("no pictures: %s", e, level=logging.WARNING)
            raise PortalError(503, "camera: %s" % e)
        finally:
            if self._act is not None:
                self._act["capture_s"] += time.monotonic() - t0
                self._act["shots"] += n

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

    @staticmethod
    def _pack(img) -> str:
        import cv2

        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not ok:
            raise PortalError(500, "camera: the picture could not be packed as JPEG")
        return base64.b64encode(buf.tobytes()).decode("ascii")

    @staticmethod
    def _unpack(jpg: str):
        import cv2
        import numpy as np

        return cv2.imdecode(np.frombuffer(base64.b64decode(jpg), np.uint8), cv2.IMREAD_COLOR)

    def _check_position(self, frame) -> Optional[Dict]:
        """A fixed camera: has its picture moved since it was calibrated? Refuses when it has (every
        measurement in mm would be off by as much). None when there is nothing to compare with: a
        camera on the head (its picture moves with the column), or a calibration from before 0.8.16."""
        cal = self.calibration()
        if not self.fixed or not cal or not cal.get("jpg"):
            return None
        V = self._vision()
        ref = self._unpack(cal["jpg"])
        if ref is None or ref.shape != frame.shape:
            return None
        s = V.picture_shift(ref, frame)
        moved = bool(s["sure"] and s["px"] > MOVED_PX)
        self._log("camera position: picture shifted %s px by %s against calibrating; %d of %d patches agree; %s",
                  _f(s["px"]), _xy(s["dx"], s["dy"]), s.get("patches", 0), s.get("of", 0),
                  "MOVED (limit %s px)" % _f(MOVED_PX, 1) if moved else "not moved" if s["sure"] else
                  "no verdict (too little to recognise)")
        self.position = {"px": round(s["px"], 2), "dx": round(s["dx"], 2), "dy": round(s["dy"], 2),
                         "mm": round(s["px"] * float(cal.get("mm_per_px") or 0.0), 2), "sure": s["sure"],
                         "moved": moved, "at": time.time()}
        if moved:
            if self._act is not None:
                self._act["detail"] = {"shift_px": round(s["px"], 2), "dx": round(s["dx"], 2), "dy": round(s["dy"], 2),
                                       "patches": s.get("patches"), "of": s.get("of"), "limit_px": MOVED_PX}
            raise PortalError(409, "camera: the picture has moved by %.1f pixels (about %.1f mm) since the camera was "
                                   "calibrated: was it knocked, or did its bracket give way? Fix it, then calibrate again "
                                   "(Station > Camera > Calibrate)" % (s["px"], self.position["mm"]))
        return self.position

    def check_position(self) -> Dict:
        """Look whether the camera was moved since it was calibrated (fixed camera only)."""
        lock = self._exclusive()
        try:
            with self._action("position-check"):
                return self._check_position_body()
        finally:
            lock.release()

    def _check_position_body(self):
        if not self.fixed:
            raise PortalError(409, "camera: a camera on the laser head moves with the column, so its picture cannot "
                                   "be compared with the one from calibrating")
        cal = self.calibration()
        if cal is None:
            raise PortalError(409, "camera: not calibrated yet (Station > Camera > Calibrate)")
        if not cal.get("jpg"):
            raise PortalError(409, "camera: calibrated before this check existed: calibrate again once")
        frame = self._median(self._cam(3))
        self._picture("now", frame)
        self._picture("calibrated", self._unpack(cal["jpg"]))
        try:
            pos = self._check_position(frame)
        except PortalError as e:
            self._act["outcome"], self._act["message"] = "moved", e.message
            return {**(self.position or {}), "message": e.message}
        if pos is None:
            raise PortalError(409, "camera: the picture has another size than when it was calibrated: calibrate again")
        return pos

    def _exclusive(self):
        if not self._busy.acquire(blocking=False):
            log.info("camera: refused, another measurement is running (#%s %s)",
                     *((self._act["no"], self._act["name"]) if self._act else ("?", "?")))
            raise PortalError(409, "camera: another measurement is running")
        return self._busy

    # -- logging: one numbered action, its timings and pictures ---------------------------

    @contextlib.contextmanager
    def _action(self, name: str, **about):
        """One camera action: its log lines carry its number; it ends with one line saying how it
        ended and where the time went; its pictures are kept when it failed (or always)."""
        act = {"no": next(self._numbers), "name": name, "t0": time.monotonic(), "at": time.time(),
               "capture_s": 0.0, "wait_s": 0.0, "laser_s": 0.0, "shots": 0, "pictures": {}, "notes": [], "outcome": "ok",
               "message": None, "detail": None}
        self._act = act
        self._log("start: %s", ", ".join("%s=%s" % kv for kv in about.items()) or "-", mount=self.mount)
        try:
            yield act
        except PortalError as e:
            act["outcome"], act["message"] = "refused", e.message
            raise
        except Exception as e:  # noqa: BLE001 - logged with its stack, then passed on
            act["outcome"], act["message"] = "error", "%s: %s" % (type(e).__name__, e)
            log.exception("camera #%d %s: failed", act["no"], name)
            raise
        finally:
            self._act = None
            total = time.monotonic() - act["t0"]
            rest = max(0.0, total - act["capture_s"] - act["wait_s"] - act["laser_s"])
            kept = self._keep(act)
            line = ("%s in %.2f s (%d pictures %.2f s, waiting for the red light %.2f s, laser %.2f s, analysis and rest %.2f s)"
                    % (act["outcome"], total, act["shots"], act["capture_s"], act["wait_s"], act["laser_s"], rest))
            if act["message"]:
                line += ": " + act["message"]
            if act["detail"]:
                line += " | " + json.dumps(act["detail"], sort_keys=True)
            if kept:
                line += " | pictures kept: " + kept
            (log.info if act["outcome"] in ("ok", "refused") else log.warning)("camera #%d %s: %s", act["no"], name, line)

    def _log(self, msg: str, *args, level: int = logging.INFO, **kv) -> None:
        """A line of the running action, numbered; KV appended as key=value."""
        act = self._act
        text = msg % args if args else msg
        if kv:
            text += " [" + ", ".join("%s=%s" % (k, v) for k, v in kv.items()) + "]"
        if act is not None:
            act["notes"].append(text)
            log.log(level, "camera #%d %s: %s", act["no"], act["name"], text)
        else:
            log.log(level, "camera: %s", text)

    def _picture(self, name: str, img) -> None:
        """Keep a picture the running action looked at (written to disk at its end, if wanted)."""
        act = self._act
        if act is None or self.keep_pictures == "off" or img is None:
            return
        n, i = name, 2
        while n in act["pictures"]:
            n, i = "%s-%d" % (name, i), i + 1
        act["pictures"][n] = img

    def _refusal(self, e, what: str = "") -> PortalError:
        """A VisionError as the portal's refusal, its numbers kept for the action's last log line."""
        if self._act is not None:
            self._act["detail"] = dict(getattr(e, "detail", None) or {}, code=getattr(e, "code", None))
        return PortalError(409, "camera: %s%s" % (what, e))

    def _keep(self, act: Dict) -> Optional[str]:
        """Write the action's pictures and numbers to the picture folder when wanted. Never fails the
        action: a full disk is a log line."""
        if self.keep_pictures == "off" or not act["pictures"]:
            return None
        if self.keep_pictures == "failures" and act["outcome"] == "ok":
            return None
        try:
            import cv2

            os.makedirs(self.picture_dir, exist_ok=True)
            stem = "%s-%04d-%s-%s" % (time.strftime("%Y%m%d-%H%M%S", time.localtime(act["at"])), act["no"] % 10000,
                                      act["name"], act["outcome"])
            for n, img in act["pictures"].items():
                cv2.imwrite(os.path.join(self.picture_dir, "%s-%s.jpg" % (stem, n)), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            info = {k: act[k] for k in ("no", "name", "at", "outcome", "message", "detail", "notes")}
            info.update(mount=self.mount, pictures=sorted(act["pictures"]), last=self.last,
                        tolerance={"mm": self.tol_mm, "deg": self.tol_deg, "focus_mm": self.focus_tol_mm})
            with open(os.path.join(self.picture_dir, stem + ".json"), "w", encoding="utf-8") as f:
                json.dump(info, f, indent=1, default=str)
            self._prune()
            return os.path.join(self.picture_dir, stem + "-*")
        except Exception as e:  # noqa: BLE001
            log.warning("camera #%d %s: pictures not kept: %s", act["no"], act["name"], e)
            return None

    def _prune(self) -> None:
        names = sorted(n for n in os.listdir(self.picture_dir) if n.endswith((".jpg", ".json")))
        for n in names[:max(0, len(names) - PICTURES_KEPT)]:
            try:
                os.remove(os.path.join(self.picture_dir, n))
            except OSError:
                pass

    def pictures(self) -> List[Dict]:
        """The kept pictures, newest first: [{"name", "size", "at"}]."""
        if not self.picture_dir or not os.path.isdir(self.picture_dir):
            return []
        out = []
        for n in os.listdir(self.picture_dir):
            p = os.path.join(self.picture_dir, n)
            if n.endswith((".jpg", ".json")) and os.path.isfile(p):
                st = os.stat(p)
                out.append({"name": n, "size": st.st_size, "at": st.st_mtime})
        return sorted(out, key=lambda x: x["name"], reverse=True)

    def picture_file(self, name: str) -> str:
        """The path of one kept picture or its .json; refuses anything else."""
        ok = (self.picture_dir and os.path.basename(name) == name and name.endswith((".jpg", ".json"))
              and not name.startswith("."))
        p = os.path.join(self.picture_dir or "", name)
        if not ok or not os.path.isfile(p):
            raise PortalError(404, "camera: no such picture")
        return p

    # -- calibrate ------------------------------------------------------------------------

    def calibrate(self, user: Optional[Dict] = None) -> Dict:
        lock = self._exclusive()
        try:
            with self._action("calibrate", by=_uname(user)):
                return self._calibrate_body(user)
        finally:
            lock.release()

    def _calibrate_body(self, user: Optional[Dict] = None):
        V = self._vision()
        st = self._loaded()
        a0 = dict(st["job"]["align"])
        t = self._template(st)
        fw, fh = self.portal.field_width_mm, self.portal.field_height_mm
        # How far the frame may go: it must stay in the field. The plate is at least as large as
        # the layout; without a plate size a quarter of the field is taken.
        pw, ph = t.get("plate_width_mm") or fw / 2, t.get("plate_height_mm") or fh / 2
        sx, sy = min((fw - pw) / 2 * 0.9, ALIGN_LIMIT_MM * 0.9), min((fh - ph) / 2 * 0.9, ALIGN_LIMIT_MM * 0.9)
        self._log("template %s, field %s x %s mm, places %s mm apart (x) and %s mm (y), alignment before %s",
                  t["name"], _f(fw, 0), _f(fh, 0), _f(sx, 1), _f(sy, 1),
                  {k: round(a0.get(k, 0.0), 3) for k in ("dx", "dy", "angle")})
        if sx < 5 or sy < 5:
            raise PortalError(409, "camera: this layout fills the field, there is no room to move it: "
                                   "calibrate with a small one (Station > open test job)")
        px, mm, missed = [], [], []
        try:
            off = self._off_frame()
            self._log("picture %d x %d", off.shape[1], off.shape[0])
            for n, (i, j) in enumerate(CAL_GRID, 1):
                dx, dy = i * sx, j * sy
                self._agent(self.portal.agent.align, {"dx": dx, "dy": dy, "angle": 0.0})
                try:
                    o = V.find_outline(self._on_frames(off, light=(n == 1)), off)
                except V.VisionError as e:
                    self._log("place %d/%d at %s mm: red light NOT seen (%s) %s; %s", n, len(CAL_GRID), _xy(dx, dy, 1),
                              e.code, json.dumps(e.detail, sort_keys=True), self._gathered_text())
                    if e.code == "light_changed":
                        raise self._refusal(e)
                    missed.append([dx, dy])
                    continue
                self._log("place %d/%d at %s mm: frame seen at %s px, %s x %s px, %d lit pixels, strength %d; %s",
                          n, len(CAL_GRID), _xy(dx, dy, 1), _xy(o["cx"], o["cy"], 1), _f(o["long"], 0), _f(o["short"], 0),
                          o["pixels"], o.get("peak", -1), self._gathered_text())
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
            raise self._refusal(e)
        worst = max(range(len(px)), key=lambda k: fit["errors_mm"][k])
        self._log("fit: %d places, rms %s mm, largest %s mm (at %s mm; limit rms %s mm), errors per place %s",
                  len(px), _f(fit["rms_mm"], 3), _f(fit["max_mm"], 3), _xy(*mm[worst], nd=1), _f(CAL_MAX_RMS_MM, 1),
                  [round(e, 2) for e in fit["errors_mm"]])
        if fit["rms_mm"] > CAL_MAX_RMS_MM:
            raise PortalError(409, "camera: the places seen do not fit together (%.1f mm off on average): "
                                   "did something move, or does the part reflect the red light?" % fit["rms_mm"])
        import numpy as np

        # The picture without the red light, kept: a fixed camera that is moved later is noticed by it.
        cal = {"h": fit["h"], "rms_mm": round(fit["rms_mm"], 3), "max_mm": round(fit["max_mm"], 3), "jpg": self._pack(off),
               "mm_per_px": round(V.mm_per_px(np.array(fit["h"])), 4), "size": [int(off.shape[1]), int(off.shape[0])],
               "points": [{"px": p, "mm": m, "err_mm": round(e, 3)} for p, m, e in zip(px, mm, fit["errors_mm"])],
               "points_used": len(px), "missed": missed, "template": t["name"], "at": time.time(), "by": _uname(user)}
        self._put("calibration", cal, user, note="%d places, rms %.2f mm" % (len(px), fit["rms_mm"]))
        self._log("kept: 1 pixel = %s mm in the middle of the field, %d place(s) missed %s; the picture without the "
                  "red light kept as the reference for the position check", _f(cal["mm_per_px"], 3), len(missed), missed)
        self.last = None
        self.position = None
        return self.status()

    def forget_calibration(self, user: Optional[Dict] = None) -> Dict:
        log.info("camera: calibration deleted by %s", _uname(user))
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
        self._check_position(off)
        field = (self.portal.field_width_mm, self.portal.field_height_mm)
        look = {"t": t, "off": off, "h": h, "target": target, "shape": shape, "focus": self._focus_note(off),
                "scale": 1.0, "empty": None}
        self._log("template %s: looking for %s; target: %s; focus in the picture: %s", t["name"],
                  "the part taught by its outline" if shape else "a plate of %s x %s mm" % (
                      _f(t["plate_width_mm"], 1), _f(t["plate_height_mm"], 1)),
                  "taught outline" if shape else "kept position %s" % {k: target.get(k) for k in ("ox", "oy", "angle")}
                  if target else "centred and parallel",
                  "not taught" if look["focus"] is None else "%s mm%s%s" % (
                      _f(look["focus"]["mm"], 2), "" if look["focus"]["sure"] else " (direction unknown)",
                      ", in focus" if look["focus"]["ok"] else ", OUT of focus"))
        try:
            return self._find_part(look, field)
        except PortalError as e:
            # Out of focus the camera on the head sees the field larger or smaller than it was
            # calibrated and taught: often the reason a part is not found. A fixed camera does not
            # see the part any differently for the head's height.
            f = look["focus"]
            if not self.fixed and f and not f["ok"] and e.status_code == 409:
                self._log("not found while %s mm out of focus: the focus is named as the likely reason", _f(f["mm"], 1))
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
            self._log("focus note not read: %s", e, level=logging.WARNING)
            return None
        if f["problem"] or f["mm"] is None:
            return None
        return {"mm": f["mm"], "sure": f["sure"], "ok": f["ok"], "move": f["move"], "tolerance_mm": self.focus_tol_mm}

    def _find_part(self, look: Dict, field: Tuple[float, float]) -> Dict:
        V = self._vision()
        t, off, h, target, shape = look["t"], look["off"], look["h"], look["target"], look["shape"]
        try:
            if shape:
                empty, whose = self._empty_picture(t["name"])
                self._picture("empty", empty)
                part = V.part_outline(off, empty, h, field)
                lay = V.lay_over(target["ref"], part)
                grown = part["area_mm2"] / max(target["ref"]["area_mm2"], 1e-6)
                self._log("part against the %s empty field: at %s mm, %s mm², %d%% of the taught area (allowed %d..%d%%), "
                          "%d outline points%s%s; laid over the taught outline: %s mm apart (limit %s), turned %s°, "
                          "shifted %s mm%s", whose, _xy(part["cx"], part["cy"]), _f(part["area_mm2"], 0), round(grown * 100),
                          round(SHAPE_AREA[0] * 100), round(SHAPE_AREA[1] * 100), len(part["points"]),
                          ", CUT OFF by the picture's edge" if part["clipped"] else "",
                          ", %d separate pieces differ from the empty field (the largest taken)" % part["pieces"]
                          if part.get("pieces", 1) > 1 else "",
                          _f(lay["rms_mm"]), _f(SHAPE_MAX_RMS_MM, 1), _f(lay["angle"]), _xy(lay["tx"], lay["ty"]),
                          ", looks the same turned: nearest turn taken" if lay["turn_unsure"] else "")
                if lay["rms_mm"] > SHAPE_MAX_RMS_MM or not SHAPE_AREA[0] <= grown <= SHAPE_AREA[1]:
                    raise PortalError(409, "camera: what lies in the field does not look like the part taught for "
                                           "template %s (outlines %.1f mm apart, %d %% of its area): is it the right "
                                           "part, the same side up, and the head at focus height?"
                                      % (t["name"], lay["rms_mm"], round(grown * 100)))
                fx, fy = V.rotate(target["f"][0], target["f"][1], lay["angle"])
                look.update(part=part, lay=lay, want=(fx + lay["tx"], fy + lay["ty"]), want_angle=target["a"] + lay["angle"])
            else:
                size = (float(t["plate_width_mm"]), float(t["plate_height_mm"]))
                # A fixed camera sees a plate lying higher larger: its proportions count, not its size.
                scale = (1.0 / PLATE_SCALE_MAX, PLATE_SCALE_MAX) if self.fixed else (1.0, 1.0)
                plates, empty = [], self._empty_or_none(t["name"], off)
                self._log("plate search: size %s x %s mm at %s..%s x that size, sides within %d%%, filled %d%%; "
                          "empty field: %s", _f(size[0], 1), _f(size[1], 1), _f(scale[0]), _f(scale[1]),
                          round(V.PLATE_SIZE_TOL * 100), round(V.PLATE_FILL_MIN * 100),
                          "none of this picture size" if empty is None else empty[1])
                if empty is not None:
                    self._picture("empty", empty[0])
                    # The plate is what differs from the empty field: a jig or the table is never taken for it.
                    seen: List[Dict] = []
                    try:
                        plates = V.find_plates(off, h, size, field, empty=empty[0], scale=scale, seen=seen)
                        look["empty"] = empty[1] if plates else None
                        self._log_seen("against the empty field", seen, plates)
                    except V.VisionError as e:
                        if e.code not in ("light_changed", "size"):
                            raise
                        look["empty"] = "stale"   # the empty field no longer fits (light, jig): by contrast instead
                        self._log("the empty field no longer fits (%s %s): looking by contrast instead", e.code,
                                  json.dumps(e.detail, sort_keys=True), level=logging.WARNING)
                if not plates:
                    seen = []
                    plates = V.find_plates(off, h, size, field, scale=scale, seen=seen)
                    self._log_seen("by contrast", seen, plates)
                if not plates:
                    raise V.VisionError("no_plate", "no part of %g x %g mm is seen in the field" % size)
                look.update(plates=plates, size=size)
        except V.VisionError as e:
            raise self._refusal(e)
        return look

    def _log_seen(self, how: str, seen: List[Dict], plates: List[Dict]) -> None:
        """The plate search's candidates in the log: the taken ones and the near misses, best first."""
        near = sorted(seen, key=lambda c: (c["rejected"] is not None, c["error"]))[:SEEN_LOGGED]
        self._log("plate search %s: %d plate(s) found among %d shape(s) of at least half its area%s", how, len(plates),
                  len(seen), "".join(" | %s at %s mm: %s x %s mm, scale %s, sides off by %d%%, filled %d%% (%s mask)"
                                     % ("TAKEN" if c["rejected"] is None else "rejected (%s)" % c["rejected"],
                                        _xy(c["cx"], c["cy"], 1), _f(c["long_mm"], 1), _f(c["short_mm"], 1),
                                        _f(c["scale"], 3), round(c["error"] * 100), round(c["fill"] * 100), c["mask"])
                                     for c in near))

    def _see_outline(self, st: Dict, look: Dict) -> Dict:
        """Red light on: where the frame is, and how far from where it belongs.

        A surface lying higher than the plane the camera was calibrated on looks larger to a fixed
        camera: what it sees is LOOK["scale"] times the real millimetres. The correction and how far
        off the frame is are given in real millimetres (the laser's)."""
        V = self._vision()
        h, a = look["h"], st["job"]["align"]
        r = lambda v: round(float(v), 3)  # noqa: E731
        try:
            outline = V.find_outline(self._on_frames(look["off"]), look["off"], h)
            if look["shape"]:
                part, lay = look["part"], look["lay"]
                c = V.correction_to(outline, look["want"], look["want_angle"], a.get("angle", 0.0))
                seen = {"cx": r(part["cx"]), "cy": r(part["cy"]), "angle": r(lay["angle"]), "others": 0,
                        "fit_mm": r(lay["rms_mm"]), "turn_unsure": lay["turn_unsure"], "clipped": part["clipped"]}
                pts = part["points"][::max(1, len(part["points"]) // 120)]
            else:
                plate = V.pick_plate(look["plates"], (outline["cx"], outline["cy"]))
                if not look.get("scale_learned"):
                    look["scale"] = plate.get("scale", 1.0)   # the plate's known size is a ruler until a step was seen
                c = V.correction(outline, plate, a.get("angle", 0.0), look["target"])
                seen = {"cx": r(plate["cx"]), "cy": r(plate["cy"]), "angle": r(c["plate_angle"]), "w": r(plate["w"]),
                        "h": r(plate["h"]), "expected": list(look["size"]), "others": len(look["plates"]) - 1,
                        "empty": look.get("empty")}
                pts = plate["corners"]
        except V.VisionError as e:
            raise self._refusal(e)
        k = float(look.get("scale") or 1.0)
        shown = dict(c)   # where the frame belongs in the picture: in the picture's own millimetres
        c = dict(c, dx=c["dx"] / k, dy=c["dy"] / k, off={"mm": c["off"]["mm"] / k, "deg": c["off"]["deg"]})
        ok = c["off"]["mm"] <= self.tol_mm and c["off"]["deg"] <= self.tol_deg
        self._log("frame at %s mm, %s x %s mm, angle %s°, %d lit pixels, strength %d; part at %s mm, %s°%s; "
                  "off %s mm / %s° (tolerance %s / %s) -> %s; correction dx %s dy %s angle %s (laser mm; picture "
                  "scale %s%s)", _xy(outline["cx"], outline["cy"]), _f(outline["long"]), _f(outline["short"]),
                  _f(c["outline_angle"]), outline["pixels"], outline.get("peak", -1), _xy(seen["cx"], seen["cy"]),
                  _f(seen["angle"]), "" if look["shape"] else ", %s x %s mm seen" % (_f(seen["w"]), _f(seen["h"])),
                  _f(c["off"]["mm"], 3), _f(c["off"]["deg"], 3), _f(self.tol_mm), _f(self.tol_deg),
                  "WITHIN" if ok else "not within", _f(c["dx"], 3), _f(c["dy"], 3), _f(c["angle"], 3), _f(k, 3),
                  ", learned from a step" if look.get("scale_learned") else ", from the plate's size" if not look["shape"]
                  and abs(k - 1) > 1e-6 else "")
        # Where the frame belongs, for the picture: the outline moved by the correction.
        want = []
        for x, y in outline["corners"]:
            rx, ry = V.rotate(x - outline["cx"], y - outline["cy"], shown["angle"])
            want.append([outline["cx"] + shown["dx"] + rx, outline["cy"] + shown["dy"] + ry])
        return {"at": time.time(), "job_id": st["job"]["job_id"], "mode": "shape" if look["shape"] else "plate",
                "plate": seen, "focus": look["focus"],
                "outline": {"cx": r(outline["cx"]), "cy": r(outline["cy"]), "angle": r(c["outline_angle"]),
                            "long": r(outline["long"]), "short": r(outline["short"])},
                "correction": {"dx": r(c["dx"]), "dy": r(c["dy"]), "angle": r(c["angle"])},
                "off": {"mm": r(c["off"]["mm"]), "deg": r(c["off"]["deg"])}, "scale": round(k, 3),
                "mount": self.mount, "position": self.position if self.fixed else None, "ok": ok,
                "align": {k: r(a.get(k, 0.0)) for k in ("dx", "dy", "angle")}, "taught": look["target"] is not None,
                "px": {"plate": V.to_px(h, pts).round(1).tolist(),
                       "outline": V.to_px(h, outline["corners"]).round(1).tolist(),
                       "target": V.to_px(h, want).round(1).tolist()}}

    def measure(self) -> Dict:
        lock = self._exclusive()
        try:
            with self._action("measure"):
                return self._measure_body()
        finally:
            lock.release()

    def _measure_body(self):
        st = self._loaded()
        try:
            self.last = self._see_outline(st, self._prepare(st))
        finally:
            self._restore_red(st)
        return self.last

    def auto_align(self, user: Optional[Dict] = None) -> Dict:
        """Move the layout onto the part. Returns the last measurement with "steps" and "converged";
        the red light is left on."""
        lock = self._exclusive()
        try:
            with self._action("auto-align", by=_uname(user)):
                return self._auto_align_body(user)
        finally:
            lock.release()

    def _auto_align_body(self, user: Optional[Dict] = None):
        st = before = self._loaded()
        start = dict(st["job"]["align"])
        self._log("job %s, alignment before %s, tolerance %s mm / %s°, at most %d steps", st["job"]["job_id"],
                  {k: round(start.get(k, 0.0), 3) for k in ("dx", "dy", "angle")}, _f(self.tol_mm), _f(self.tol_deg),
                  self.max_steps)
        try:
            look = self._prepare(st)
            steps, moved = 0, None
            while True:
                m = self._see_outline(st, look)
                if moved is not None:
                    self._learn_scale(look, moved, m)
                    if look.get("scale_learned"):   # the correction again, with what was just learned
                        m = self._rescaled(m, look["scale"])
                        self._log("again with scale %s: off %s mm / %s° -> %s; correction dx %s dy %s angle %s",
                                  _f(look["scale"], 3), _f(m["off"]["mm"], 3), _f(m["off"]["deg"], 3),
                                  "WITHIN" if m["ok"] else "not within", _f(m["correction"]["dx"], 3),
                                  _f(m["correction"]["dy"], 3), _f(m["correction"]["angle"], 3))
                if m["ok"] or steps >= self.max_steps:
                    break
                a = st["job"]["align"]
                new = {k: a.get(k, 0.0) + m["correction"][k] for k in ("dx", "dy", "angle")}
                moved = ((m["outline"]["cx"], m["outline"]["cy"]), (new["dx"] - a.get("dx", 0.0), new["dy"] - a.get("dy", 0.0)))
                self._log("step %d: alignment %s -> %s", steps + 1, {k: round(a.get(k, 0.0), 3) for k in ("dx", "dy", "angle")},
                          {k: round(v, 3) for k, v in new.items()})
                if abs(new["dx"]) > ALIGN_LIMIT_MM or abs(new["dy"]) > ALIGN_LIMIT_MM or abs(new["angle"]) > ALIGN_LIMIT_DEG:
                    self._log("beyond the alignment's limits (%s mm, %s°): nothing moved", _f(ALIGN_LIMIT_MM, 0),
                              _f(ALIGN_LIMIT_DEG, 0))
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
                self._log("alignment put back to %s", {k: round(start.get(k, 0.0), 3) for k in ("dx", "dy", "angle")})
            except Exception as e:  # noqa: BLE001 - the first error is the one to report
                self._log("alignment NOT put back: %s", e, level=logging.WARNING)
            try:
                self._restore_red(before)  # as it was when auto-align began, not after its steps
            except Exception as e:  # noqa: BLE001
                self._log("red light NOT put back: %s", e, level=logging.WARNING)
            raise
        m.update(steps=steps, converged=bool(m["ok"]), template=look["t"]["name"])
        self.last = m
        self._log("job %s: %d step(s), %s, off %.3f mm %.3f deg, alignment dx=%+.3f dy=%+.3f angle=%+.3f, scale %s",
                  m["job_id"], steps, "within tolerance" if m["ok"] else "NOT within tolerance", m["off"]["mm"],
                  m["off"]["deg"], m["align"]["dx"], m["align"]["dy"], m["align"]["angle"], _f(m.get("scale", 1.0), 3))
        if not m["ok"]:
            self._act["outcome"] = "not-converged"   # its pictures are kept like a refusal's
        return m

    def _learn_scale(self, look: Dict, moved, m: Dict) -> None:
        """How much larger than calibrated the part's surface looks: how far the frame moved in the
        picture for the step it was given. Only a step long enough to measure is believed."""
        (x0, y0), (dx, dy) = moved
        step = (dx * dx + dy * dy) ** 0.5
        if step < 1.0:
            self._log("scale: step of %s mm too short to learn from, kept %s", _f(step, 3), _f(look.get("scale", 1.0), 3))
            return
        seen = ((m["outline"]["cx"] - x0) ** 2 + (m["outline"]["cy"] - y0) ** 2) ** 0.5
        k = seen / step
        believed = SCALE_LIMITS[0] <= k <= SCALE_LIMITS[1]
        self._log("scale: the frame moved %s mm in the picture for a step of %s mm -> %s (was %s)%s", _f(seen, 3), _f(step, 3),
                  _f(k, 3), _f(look.get("scale", 1.0), 3),
                  "" if believed else ", NOT believed (outside %s..%s)" % SCALE_LIMITS)
        if believed:
            look.update(scale=k, scale_learned=True)

    def _rescaled(self, m: Dict, k: float) -> Dict:
        """A measurement given in real mm with the scale it was made with, again with scale K."""
        was = float(m.get("scale") or 1.0)
        f = was / k
        c, off = m["correction"], m["off"]
        out = dict(m, correction=dict(c, dx=round(c["dx"] * f, 3), dy=round(c["dy"] * f, 3)),
                   off={"mm": round(off["mm"] * f, 3), "deg": off["deg"]}, scale=round(k, 3))
        out["ok"] = out["off"]["mm"] <= self.tol_mm and out["off"]["deg"] <= self.tol_deg
        return out

    def teach(self, user: Optional[Dict] = None, shape: Optional[bool] = None) -> Dict:
        """The frame sits on this part as it should (aligned by hand): keep that as the template's target.

        SHAPE True: keep the part's outline too (a part of any shape; needs the picture of the empty
        field). False: a plate of the template's size. None: as this template was taught before."""
        lock = self._exclusive()
        try:
            with self._action("teach", by=_uname(user), shape=shape):
                return self._teach_body(user, shape)
        finally:
            lock.release()

    def _teach_body(self, user: Optional[Dict] = None, shape: Optional[bool] = None):
        V = self._vision()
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
                self._check_position(off)
                try:
                    empty, whose = self._empty_picture(t["name"])
                    self._picture("empty", empty)
                    part = V.part_outline(off, empty, h, (self.portal.field_width_mm, self.portal.field_height_mm))
                    outline = V.find_outline(self._on_frames(off), off, h)
                except V.VisionError as e:
                    raise self._refusal(e)
                self._log("part against the %s empty field: at %s mm, %s mm², %d outline points%s%s; frame at %s mm",
                          whose, _xy(part["cx"], part["cy"]), _f(part["area_mm2"], 0), len(part["points"]),
                          ", CUT OFF by the picture's edge" if part["clipped"] else "",
                          ", %d separate pieces differ (the largest taken)" % part["pieces"] if part.get("pieces", 1) > 1 else "",
                          _xy(outline["cx"], outline["cy"]))
                target = {"kind": "shape",
                          "ref": {"points": [[round(float(x), 2), round(float(y), 2)] for x, y in part["points"]],
                                  **{k: r(part[k]) for k in ("cx", "cy", "axis", "long", "area_mm2")}},
                          "f": [r(outline["cx"]), r(outline["cy"])],
                          "a": r(V.outline_angle(outline, st["job"]["align"].get("angle", 0.0))),
                          "clipped": part["clipped"]}
            else:
                look = self._prepare(st, as_plate=True)
                try:
                    outline = V.find_outline(self._on_frames(look["off"]), look["off"], look["h"])
                    plate = V.pick_plate(look["plates"], (outline["cx"], outline["cy"]))
                except V.VisionError as e:
                    raise self._refusal(e)
                p = V.placement(outline, plate, st["job"]["align"].get("angle", 0.0))
                target = {"kind": "plate", "ox": r(p["ox"]), "oy": r(p["oy"]), "angle": r(p["angle"])}
        finally:
            self._restore_red(st)
        target.update(at=time.time(), by=_uname(user))
        self._put("target:" + t["name"], target, user)
        brief = self._target_brief(target)
        self._log("kept for template %s: %s", t["name"], json.dumps({k: v for k, v in brief.items() if k not in ("at", "by")},
                                                                     sort_keys=True))
        self.last = None
        return {"template": t["name"], "target": brief}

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
        log.info("camera: teaching for template %s deleted by %s", template_name, _uname(user))
        for key in ("target:", "bg:"):
            if self._get(key + template_name) is not None:
                self._put(key + template_name, None, user)
        self.last = None
        return self.teaching(template_name)

    # -- parts of any shape: the empty field ----------------------------------------------

    def take_empty(self, user: Optional[Dict] = None) -> Dict:
        """A picture of the field without the part, for the loaded job's template. A fixed camera's
        is also kept for every template without one of its own: its picture does not change with the
        part's height, so one empty field (with the same jig) serves them all."""
        lock = self._exclusive()
        try:
            with self._action("empty-field", by=_uname(user)):
                return self._take_empty_body(user)
        finally:
            lock.release()

    def _take_empty_body(self, user: Optional[Dict] = None):
        st = self._loaded()
        t = self._template(st)
        try:
            off = self._off_frame()
            self._check_position(off)   # an empty field from a moved camera would be wrong for good
        finally:
            self._restore_red(st)
        bg = {"jpg": self._pack(off), "size": [int(off.shape[1]), int(off.shape[0])], "at": time.time(),
              "by": _uname(user), "template": t["name"]}
        self._put("bg:" + t["name"], bg, user)
        if self.fixed:
            self._put("bg:" + SHARED_EMPTY, bg, user, note="taken with template %s" % t["name"])
        self._log("empty field kept for template %s%s, %d x %d, brightness %s", t["name"],
                  " and as the shared one for every template without its own" if self.fixed else "",
                  off.shape[1], off.shape[0], _f(float(off.mean()), 1))
        self.last = None
        return self.teaching(t["name"])

    def _empty_record(self, template_name: str) -> Tuple[Optional[Dict], Optional[str]]:
        """The empty field for a template: its own ("own"), else a fixed camera's shared one ("shared")."""
        bg = self._get("bg:" + template_name)
        if bg is not None:
            return bg, "own"
        if self.fixed:
            bg = self._get("bg:" + SHARED_EMPTY)
            if bg is not None:
                return bg, "shared"
        return None, None

    def _empty_picture(self, template_name: str):
        """The picture of the empty field and whose it is ("own" or "shared"); refuses without one."""
        bg, whose = self._empty_record(template_name)
        if bg is None:
            raise PortalError(409, "camera: no picture of the empty field for template %s yet (Align > Teach a part, "
                                   "step 1)" % template_name)
        return self._unpack(bg["jpg"]), whose

    def _empty_or_none(self, template_name: str, frame):
        """The empty field for finding a plate, when there is one of the picture's size; else None."""
        bg, whose = self._empty_record(template_name)
        if bg is None or list(bg.get("size") or []) != [int(frame.shape[1]), int(frame.shape[0])]:
            return None
        img = self._unpack(bg["jpg"])
        return None if img is None else (img, whose)

    def empty_jpeg(self, template_name: str) -> bytes:
        bg = self._empty_record(template_name)[0]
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
        bg, whose = self._empty_record(template_name)
        plate = [t["plate_width_mm"], t["plate_height_mm"]] if t and t.get("plate_width_mm") and t.get("plate_height_mm") else None
        return {"template": template_name, "target": self._target_brief(self.target(template_name)), "mount": self.mount,
                "empty": None if bg is None else {**{k: bg[k] for k in ("size", "at", "by")}, "shared": whose == "shared",
                                                  "from": bg.get("template")},
                "plate": plate}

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
               "p0": cal.get("p0") if cal else None, "at": time.time(), "trend": None, "mount": self.mount}
        try:
            state = self._agent(self.portal.agent.status).get("state")
        except PortalError:
            state = None   # the laser PC's agent does not answer: the dots can be read all the same
        if state in (S.PREVIEW, S.MARKING):
            # The red-light frame is as red as the dots, and a mark outshines both.
            out["problem"] = "red_light" if state == S.PREVIEW else "marking"
            self._focus_seen = []
            self._focus_said_now(out)
            return out
        try:
            frame = self.camera.fresh(1, skip=1, timeout=4.0)[0]   # taken after the question, not before
        except CameraError as e:
            raise PortalError(503, "camera: %s" % e)
        out.update(self._read_focus(frame, cal))
        out["trend"] = self._focus_trend(out)
        self._focus_said_now(out)
        return out

    def _focus_said_now(self, f: Dict) -> None:
        """The focus check is asked twice a second: a log line only when what it tells the operator
        changes (another problem, in or out of focus, another direction or trend), every reading at
        DEBUG."""
        said = (f.get("problem"), f.get("ok"), f.get("move"), f.get("sure"), f.get("trend"))
        line = ("focus: %s; %s mm from focus%s, trend %s; dots %s%s%s" % (
            f.get("problem") or ("IN FOCUS" if f.get("ok") else "head %s" % f["move"] if f.get("move") else "out of focus"),
            _f(f["mm"]) if f.get("mm") is not None else "?", "" if f.get("sure") else " (direction unknown)",
            f.get("trend"), [(d["x"], d["y"]) for d in f.get("dots") or []],
            ", %s px apart" % f["apart_px"] if f.get("apart_px") else "",
            ", %s px from where the teaching expects them" % _f(f["fit_px"], 1) if f.get("fit_px") is not None else ""))
        if said != self._focus_said:
            self._focus_said = said
            log.info("camera %s", line)
        else:
            log.debug("camera %s", line)

    def _focus_trend(self, f: Dict) -> Optional[str]:
        """Which way the column is going, from the last few readings: "nearer" (the distance from
        focus shrinks: keep going), "further" (it grows: the other way), "still", or None (not
        enough readings). What the operator needs when one picture cannot tell up from down, as with
        a fixed camera, whose two dots move apart alike."""
        now = time.time()
        if f.get("problem") or f.get("mm") is None:
            self._focus_seen = []
            return None
        seen = [(t, v) for t, v in self._focus_seen if now - t <= FOCUS_TREND_S] + [(now, abs(float(f["mm"])))]
        self._focus_seen = seen
        span = now - seen[0][0]
        if len(seen) < 2 or span < 0.6:
            return None
        # The straight line through the readings: one reading off by a flicker of the dots counts little.
        tm = sum(t for t, _v in seen) / len(seen)
        vm = sum(v for _t, v in seen) / len(seen)
        slope = sum((t - tm) * (v - vm) for t, v in seen) / max(sum((t - tm) ** 2 for t, _v in seen), 1e-9)
        d = slope * span
        return "nearer" if d < -FOCUS_TREND_MM else "further" if d > FOCUS_TREND_MM else "still"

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
            out["fit_px"] = round(float(f.get("fit_px") or 0.0), 2)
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
        lock = self._exclusive()
        try:
            with self._action("focus-teach", step=step, gauge_mm=gauge_mm, by=_uname(user)):
                return self._focus_teach_body(step, gauge_mm, user)
        finally:
            lock.release()

    def _focus_teach_body(self, step: str, gauge_mm: Optional[float] = None, user: Optional[Dict] = None):
        V = self._vision()
        if step not in ("focus", "gauge"):
            raise PortalError(400, "camera: step must be focus or gauge")
        try:
            state = self._agent(self.portal.agent.status).get("state")
        except PortalError:
            state = None
        if state in (S.PREVIEW, S.MARKING):
            raise PortalError(409, "camera: switch the red light off first (its frame is as red as the focus dots)")
        # The middle of several pictures: a dot that flickers on a rough surface moves a little.
        frames = self._cam(5)
        self._picture(step, frames[0])
        sets = [V.find_red_dots(f) for f in frames]
        size = [int(frames[0].shape[1]), int(frames[0].shape[0])]
        n = sorted(len(d) for d in sets)[len(sets) // 2]
        self._log("dots seen in 5 pictures: %s", [len(d) for d in sets])
        sets = [d for d in sets if len(d) == n]
        if n == 0:
            raise PortalError(409, "camera: no red dot is seen: are the focus pointers on, and inside the picture?")
        dots = self._mean_dots(sets)
        self._log("dots (mean of %d pictures): %s", len(sets), [(d["x"], d["y"], d["pixels"]) for d in dots])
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
                raise self._refusal(e)
            self._log("fit: dots meet at %s px, move per mm %s and %s px, apart %s px per mm",
                      _xy(*fit["p0"], nd=1), [round(v, 2) for v in fit["ka"]], [round(v, 2) for v in fit["kb"]],
                      _f(fit["split_px_per_mm"]))
            cal = {"at_focus": cal["at_focus"], "at_gauge": dots, "gauge_mm": float(gauge_mm), "size": size,
                   "at": time.time(), "by": _uname(user),
                   **{k: fit[k] for k in ("p0", "ka", "kb")}, "split_px_per_mm": round(fit["split_px_per_mm"], 3)}
            self._put("focus", cal, user, note="gauge %g mm, dots move apart %.1f px per mm" % (gauge_mm, fit["split_px_per_mm"]))
        return self.focus()

    @staticmethod
    def _mean_dots(sets: List[List[Dict]]) -> List[Dict]:
        """The same dots from several pictures, averaged (two dots: paired left to right)."""
        sets = [sorted(d, key=lambda p: (p["x"], p["y"])) for d in sets]
        mean = lambda i, k: round(sum(d[i][k] for d in sets) / len(sets), 2)  # noqa: E731
        return [{"x": mean(i, "x"), "y": mean(i, "y"), "pixels": mean(i, "pixels")} for i in range(len(sets[0]))]

    def forget_focus(self, user: Optional[Dict] = None) -> Dict:
        log.info("camera: focus teaching deleted by %s", _uname(user))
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
