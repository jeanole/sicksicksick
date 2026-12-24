"""The camera at the station: calibrate it against the laser field, see where the part lies, and
put the layout on it.

Calibrating burns a target; everything else is done with the red light and what the laser can
already do (red light on and off, alignment shift and rotation).

  calibrate   the laser burns crosses at known places (common/target.py) on a part laid in at focus
              height, of the size the operator says; no job is needed. The pictures before and after
              show the crosses alone; where the camera sees them gives the pixel -> mm relation on
              the part's surface. The same size always gives the same crosses, and they are where the
              beam is, not where the red light is.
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
The pictures an action looked at are kept as files (camera.keep_pictures: "failures", the default, and
of teaching; "all"; "off"), one of them with the part, the frame and where it belongs drawn in ("found"), in PICTURE_DIR with a .json of the action's numbers: a refusal on the machine can be
looked at, and the analysis tuned, on any PC afterwards.
"""

from __future__ import annotations

import base64
import contextlib
import itertools
import json
import logging
import math
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

from ..common import states as S
from .camera import Camera, CameraError
from .camera_library import Library
from .changelog import log_change
from .service import Portal, PortalError, _uname

log = logging.getLogger("laserportal.camera")

ALIGN_LIMIT_MM = 100.0    # as the agent's (controller.ALIGN_LIMIT_MM)
MOVE_LIMIT_MM = 50.0      # auto-align moves the frame at most this far from where it was: further off, something was misread
UNKNOWN_WAY_DEG = 45.0    # not known which way round it belongs (see _way_known): turned no further than this
ONE_CORNER_MM = 1.5       # an outline this far off somewhere when turned by 180 degrees tells which way round it lies
ROUND_NOT = 9.0           # longer than wide, whatever by
FOCUS = ("calibration", "measurement")   # when an autofocus lens focuses: with the calibration, or anew before each measurement
FOCUS_FOR = ("measure", "auto-align", "teach", "teach-check")
HANDS_WAIT_S = 8.0        # whoever pressed the button may still have an arm in the picture: so long it is looked again
HANDS_CODES = ("no_handle", "light_changed", "other_part")   # what an arm in the picture looks like
FRAME_LOOKS = 3            # so often at least the red frame is looked for before it is given up
PART_SHORT_MM = 10.0        # taught, the frame may reach this far past the part: more, and only some of the part was seen
FRAME_LIKE_SHARE = 0.15   # the red frame may look larger or smaller than it is by this, and FRAME_LIKE_MM
CAL_MIN_POINTS = 8         # burnt crosses found at least (the smallest target has 10) ...
CAL_MIN_SHARE = 0.75       # ... and this share of them: fewer can be a target cut off, taken for a smaller one
CAL_DOOR_S = 10.0         # calibrating on a press of START: so long for the button box to close the door
CAL_SHUT_S = 0.7          # ... and then so long for the picture to get used to the light with the door shut
CAL_READY_S = 900.0       # ... and so long the lens focused before the press counts
CAL_BURNT_S = 1.0          # after burning: so long until the smoke has cleared and the picture is still
CAL_SIZE_SHARE = 0.6       # the target's size before one was chosen: this share of the field
# Pictures of the red light. The station waits until the agent reports a pass of the frame at the
# alignment it set has begun (asking every RED_POLL_S, at most RED_DRAWN_TIMEOUT_S), not a fixed time;
# then takes pictures until GATHER_QUIET in a row add less than GATHER_ADDS of the outline gathered,
# or one adds less and shows nearly all of it by itself (each picture catches the whole frame: two
# alike suffice; a galvo caught part-way by a short exposure needs more).
# A picture with fewer than GATHER_LIT_PX red pixels falls between two passes and is not counted.
RED_POLL_S = 0.02
RED_DRAWN_TIMEOUT_S = 3.0
GATHER_MAX_S = 10.0        # ... for one place at most, however slow the red light is
GATHER_QUIET = 2
GATHER_ADDS = 0.02
GATHER_LIT_PX = 20
GATHER_WHOLE = 0.9         # ... or as soon as one adds less and shows this share of the outline by itself
HELD_S = 0.25              # the picture without the red light, when it was off already: the camera's last one, if this young
CAL_MAX_RMS_MM = 1.0       # a fit worse than this is not kept: something moved, or the part is not flat
TAUGHT_PARTS = ("shape", "handle")   # found against the empty field: by the taught outline, or by the handle of any size
PART_KEYS = ("kind", "ref", "turns", "clipped", "hole", "width_mm", "disc_mm", "reach")   # the part type's, not the template's
SHAPE_CLEARLY_MM = 0.4     # a taught outline is the part's own when the next best lies this much further off
WIDTH_CLEARLY_MM = 1.5     # ... and a taught handle when the next best's width is this much further off
HOLE_LIKE = 0.2            # only a hole of the taught one's diameter (this share, at least HOLE_LIKE_MM), ...
HOLE_LIKE_MM = 0.8
HOLE_ACROSS_MM = 1.5       # ... as far to the side of the handle, is the same hole: not a reflection or an old marking
HANDLE_LIKE = 0.35         # "which part lies there": a handle this much wider or narrower is another part's
SEEN_PART = 0.25           # the part was changed or moved since it was measured: lighter or darker along its outline
SEEN_GREY = 3.0            # by this share of what it differs from the table, at least this much, ...
SEEN_SHARE = 0.12          # ... over this share of that band (real pictures: up to 0.11 with the red light
                           # across the edge, from 0.29 on for a part moved by 2 mm)
HOLE_SAME_MM = 1.0         # a bore hole this much nearer to or farther from the handle's end takes the layout along
PLACE_AROUND = 1.7         # the placement preview shows this many times the layout's width
PLACE_FOUND = 1.25         # ... and this many times what the layout and the part take up, once the part is found
PLACE_WIDTH = 900          # ... in a picture at most this wide
HANDLE_ROOM_MM = 0.3       # the frame may stick out of the handle by this much at most (measuring noise)
FRAME_LIKE_MM = 1.0        # another file than the part was taught with: its frame must be this near to that one's size
SHAPE_MAX_RMS_MM = 1.5     # outlines further apart than this are not the taught part
SHAPE_AREA = (0.7, 1.4)    # ... nor is one this much smaller or larger
# Trying out what was taught: the part is put down differently, the laser aligns, the operator says whether
# it sits right. Each place must differ from the taught one and from those tried before.
CHECK_MOVED_MM, CHECK_TURNED_DEG, CHECK_ROUND_DEG = 10.0, 20.0, 120.0
CHECK_STEPS = {"any": ("shift", "turn", "round"),   # shows which way round it lies
               "some": ("shift", "turn"),           # looks the same turned half way (a pipe)
               "none": ("shift", "again")}          # round: turning it shows nothing
ONE_WAY_CLEAR_MM = 0.8   # outlines this far apart when turned by 180 degrees: surely no even shape
NOT_STORED_IN_LOG = ("h", "points", "ref", "jpg", "objects", "view")   # too long for the change log
MOUNTS = ("housing", "head")
MOVED_PX = 2.0             # the picture moved further than this since calibrating: the camera was moved (shown, allowed for)
MOVED_MM = 0.3             # ... and further than this: 2 pixels of a fine picture are less than a mount gives
NEAR_MM = 2.0             # aligning: readings of the frame this near to where it belongs are told against each other
AGREE = 2.0               # ... and count together when they agree within this many times the tolerance
PLATE_DOUBT = 0.04        # a plate seen this much larger or smaller than it is: its edges are asked as well
PLATE_SCALE_MAX = 1.5      # a fixed camera sees a plate this much larger at most (a part top a third of the way up to it)
SCALE_LIMITS = (0.5, 2.0)  # how much larger or smaller than calibrated a step may be seen, else it is not believed
SCALE_LIMITS_HEAD = (0.85, 1.18)   # ... by a camera on the head: always about as far from the part (30 mm out of focus: 10%)
SCALE_STEP = 2.0           # what a step showed is not replaced by one shorter than this fraction (1/x) of it: noise
PLATE_LIKE = 0.05          # an outline taught before 0.8.43 was all of the plate when its area is this near to the plate's
FOCUS_TREND_S = 1.5        # the focus readings of this long show the direction the column moves
FOCUS_TREND_MM = 0.15      # ... nearer or further when the line through them changed by more than this
SHARED_EMPTY = "*"         # the empty field of a fixed camera, for every template that has none of its own
KEEP_PICTURES = ("failures", "all", "off")
DETECTIONS = ("measure", "auto-align", "teach", "teach-check", "recognise")   # what the library of detections keeps
KEPT_ANYWAY = ("teach", "teach-check")   # with "failures" too: what a part was taught from tells why it is not found later
PICTURES_SENT_BYTES = 150 * 1024 * 1024   # of them in the zip to send, the newest first
PICTURES_KEPT = 400        # files in the picture folder at most (the oldest go): about 60 actions
PICTURES_KEPT_ALL = 2000   # ... with keep_pictures "all": a day of trying out, about 400 MB
RED_PLACES = ((-1, 1), (1, 1), (1, -1), (-1, -1), (0, 1), (1, 0), (0, -1), (-1, 0))   # see _view_by_red
RED_NEAR_MM = 1.5          # the red frame seen this near to where it is expected: the camera stands as last seen
RED_ROOM_MM = 5.0          # less room than this to move the frame tells nothing about a turn
KNOCK_PX = 0.7             # the camera moved by more than this in the middle of a measurement: it is done again ...
KNOCKS_MAX = 5             # ... this often
WATCH_GREY = 5.0           # the part is looked for without a button once the picture is still: fewer than this
WATCH_SHARE = 0.0015       # share of its pixels differ by this many grey levels from the one ...
WATCH_STILL_S = 0.8        # ... at least this long before
WATCH_STAYS = 0.01         # found again less than this share of the picture's width away: it was not moved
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
                 mount: str = "housing", picture_dir: Optional[str] = None, keep_pictures: str = "failures",
                 photo_after_mark: bool = True, hands_wait_s: float = HANDS_WAIT_S, focus: str = "calibration"):
        if mount not in MOUNTS:
            raise ValueError("camera.mount must be one of %s, not %r" % (", ".join(MOUNTS), mount))
        if keep_pictures not in KEEP_PICTURES:
            raise ValueError("camera.keep_pictures must be one of %s, not %r" % (", ".join(KEEP_PICTURES), keep_pictures))
        if focus not in FOCUS:
            raise ValueError("camera.autofocus must be one of %s, not %r" % (", ".join(FOCUS), focus))
        self.focuses = focus
        self.picture_dir = picture_dir
        self.keep_pictures = keep_pictures if picture_dir else "off"
        self.library = Library(portal.db, os.path.join(picture_dir, "library") if picture_dir else None)
        self._numbers = itertools.count(1)
        self._looks = itertools.count(1)
        self._act: Optional[Dict] = None      # the action running now (under self._busy)
        self._hands_wait_s, self._hands_until = float(hands_wait_s), 0.0   # until when it looks again (monotonic)
        self._focus_said: Optional[Tuple] = None   # what the focus check said last, logged when it changes
        self.portal, self.camera = portal, camera
        portal.photos.camera = camera if photo_after_mark else None
        self.mount = mount
        self.settle_s, self.frames = float(settle_s), int(frames)
        self.tol_mm, self.tol_deg, self.max_steps = float(tol_mm), float(tol_deg), int(max_steps)
        self.focus_tol_mm = float(focus_tol_mm)
        self._busy = threading.Lock()
        self._stops = 0                       # the portal's count of Stops when this action began ...
        self._stop_seq: Optional[int] = None  # ... and the laser's (the Stop button at the machine counts there)
        self._cal_ready: Optional[Tuple[float, Optional[float]]] = None   # see calibrate_ready
        self.last: Optional[Dict] = None   # the last measurement, for the overlay of the live view
        self._seen: Optional[Tuple] = None   # see _remember
        self._viewed: Optional[Dict] = None   # see _view
        self._red_due = False   # aligning: the red light is to show where the camera stands (see _view_by_red)
        self._watching = threading.Lock()
        self._watch: Optional[Dict] = None   # see _watched
        self._watch_last: Optional[Tuple] = None   # the part it found last: middle (px), template, number
        self._trial: Optional[Dict] = None   # the place just tried (check_teaching), until it is answered
        self.position: Optional[Dict] = None   # the last check whether the camera was moved (fixed camera)
        self._focus_seen: List[Tuple[float, float]] = []   # (time, mm from focus) of the last readings
        self.gathered: Dict = {}   # how the last pictures of the red light were taken, for the log
        self._desk_h: Optional[Tuple] = None   # (pixel -> mm matrix or None,) of the sheet, kept for the live view
        self._set_lens(self._get("calibration"))
        self.desk_light = None
        if camera.source == "usb" and camera.enabled:
            from .camera_desk import DeskLight

            self.desk_light = camera.overlay = DeskLight(portal.agent.status, self._sheet_matrix, portal.template_dir)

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
        self._watch = None   # taught or calibrated anew: look again
        if key == "calibration":
            self._desk_h = self._viewed = None
            self._set_lens(value)

    def _set_lens(self, cal: Optional[Dict]) -> None:
        """An autofocus lens stands where it stood for the calibration. One whose place is not known is
        left alone from then on: focusing anew could change the picture's scale."""
        self.camera.lens, self.camera.focus_first = (cal or {}).get("lens"), cal is None

    def calibration(self) -> Optional[Dict]:
        """A calibration from the printed sheet counts only while the laser is the simulated one: the
        sheet lay where somebody put it, not where the real laser's field is."""
        cal = self._get("calibration")
        return None if cal and cal.get("sheet") and not self.desk else cal

    @property
    def desk(self) -> bool:
        """A real camera with the simulated laser: the sheet calibrates, the red light is drawn in."""
        if self.desk_light is None:
            return False
        try:
            return self.portal.agent.status().get("driver") == "mock"
        except Exception:  # noqa: BLE001 - the agent does not answer
            return False

    def _sheet_matrix(self):
        """Pixel -> mm of the sheet calibration, for drawing the simulated red light; None without one."""
        import numpy as np

        if self._desk_h is None:
            cal = self._get("calibration")
            self._desk_h = (np.array(cal["h"], dtype=np.float64) if cal and cal.get("sheet") else None,)
        return self._desk_h[0]

    def _get_real(self, key: str) -> Optional[Dict]:
        """What was taught at the desk (the red light drawn in) says nothing about the real laser."""
        v = self._get(key)
        return None if v and v.get("desk") and not self.desk else v

    def target(self, template_name: str) -> Optional[Dict]:
        """What was taught for a template, whole: how its part is found and where its layout sits on it.
        A part taught for its part type ("part" in the template's record) is that part type's: every
        template for it has only its own place on it. None when that part was forgotten."""
        raw = self._get_real("target:" + template_name)
        if raw and raw.get("part"):
            p = self.part(raw["part"])
            if p is None or p.get("kind") not in TAUGHT_PARTS:
                return None
            return {**{k: p[k] for k in PART_KEYS if k in p}, **raw}
        return raw

    def part(self, part_type: Optional[str]) -> Optional[Dict]:
        """How a part type is found (taught once, for all its templates): outline or handle; None if not taught."""
        return self._get_real("part:" + part_type) if part_type else None

    def _link(self, template_name: str) -> Optional[str]:
        """The taught part a template was connected to by hand while its place on it is still to be taught."""
        return (self._get("link:" + template_name) or {}).get("part")

    def _part_type(self, st: Dict, t: Dict) -> Optional[str]:
        """The part the template was connected to by hand; else the loaded job's part type; without one, the
        only part type the template is for (None if several)."""
        link = self._link(t["name"])
        if link:
            return link
        jid = str(st["job"]["job_id"])
        try:
            if jid.startswith("B"):
                jobs = self.portal.get_batch(int(jid[1:]))["jobs"]
                jid = str(jobs[0]["id"]) if jobs else ""
            pt = (self.portal.get_job(int(jid), next_ref=False).get("part_type") or "").strip() if jid else ""
        except (ValueError, PortalError):
            pt = ""
        return pt or self._only_part_type(t["name"])

    def _only_part_type(self, template_name: str) -> Optional[str]:
        with self.portal.db.connect() as conn:
            rows = [r["part_type"] for r in conn.execute("SELECT part_type FROM part_template WHERE template_name = ?",
                                                         (template_name,))]
        return rows[0] if len(rows) == 1 else None

    def _part_templates(self, part_type: str) -> List[str]:
        """The templates for a part type: those assigned to it (Templates, step 4) and those taught on it."""
        with self.portal.db.connect() as conn:
            names = {r["template_name"] for r in conn.execute("SELECT template_name FROM part_template WHERE part_type = ?",
                                                              (part_type,))}
            for r in conn.execute("SELECT key, value FROM camera_data WHERE key LIKE 'target:%'"):
                if json.loads(r["value"]).get("part") == part_type:
                    names.add(r["key"][len("target:"):])
            for r in conn.execute("SELECT key, value FROM camera_data WHERE key LIKE 'link:%'"):
                if json.loads(r["value"]).get("part") == part_type:
                    names.add(r["key"][len("link:"):])
        return sorted(names)

    # -- which template is for which taught part (the Templates page) -----------------------

    def _outline_brief(self, t: Dict) -> Dict:
        pts = (t.get("ref") or {}).get("points") or []
        return {"kind": t["kind"], "at": t.get("at"), "by": t.get("by"), "area_mm2": (t.get("ref") or {}).get("area_mm2"),
                "width_mm": t.get("width_mm"), "disc_mm": t.get("disc_mm"), "points": pts[::max(1, len(pts) // 90)]}

    def detections(self, part: Optional[str] = None, template: Optional[str] = None, **kw) -> Dict:
        """The library's rows (Library.rows), and with a PART or TEMPLATE what was taught for it: "taught" with its
        outline and every number, "templates": where each one's layout sits on the part."""
        out = self.library.rows(part, template, **kw)
        names = self._part_templates(part) if part else [template] if template else []
        v = self.part(part) if part else self.target(template) if template else None
        out["taught"] = v and {**self._target_brief(v), **{k: v.get(k) for k in ("turns", "clipped", "hole", "reach")},
                               **self._outline_brief(v), "outline_points": len((v.get("ref") or {}).get("points") or [])}
        out["templates"] = [{"name": n, "place": {k: g.get(k) for k in ("f", "a", "ox", "oy", "angle", "at", "by") if k in g},
                             "checks": g.get("checks") or []} for n in names for g in [self._get_real("target:" + n) or {}]]
        return out

    def parts(self) -> Dict:
        """Every taught part: {"parts": [{"part", "kind", "at", "by", "points": its outline in mm, "templates":
        [{"name", "placed": whether its place on the part is taught}]}], "own": the same for those taught for
        one template alone ("template")}."""
        with self.portal.db.connect() as conn:
            keys = [r["key"] for r in conn.execute("SELECT key FROM camera_data WHERE key LIKE 'part:%' OR key LIKE 'target:%' "
                                                   "ORDER BY key")]
        parts, own = [], []
        for key in keys:
            kind, name = key.split(":", 1)
            v = self._get_real(key)
            if not v or v.get("kind") not in TAUGHT_PARTS or v.get("part"):
                continue
            if kind == "target":
                own.append(dict(self._outline_brief(v), template=name))
            else:
                parts.append(dict(self._outline_brief(v), part=name, templates=[
                    {"name": n, "placed": self._part_of(n) == name} for n in self._part_templates(name)]))
        return {"parts": parts, "own": own}

    def _same_layout(self, a: Dict, b: Dict) -> bool:
        """Whether two templates have the same objects at the same places: then their frames belong at the same place."""
        a, b = self.portal.object_boxes(a), self.portal.object_boxes(b)
        return bool(a) and set(a) == set(b) and all(abs(x - y) < 0.1 for n in a for x, y in zip(a[n], b[n]))

    def connect(self, template_name: str, part: Optional[str], user: Optional[Dict] = None) -> Dict:
        """Connect a template to a part taught before, or (PART None) to none: then a plate of its size is looked
        for. Where the layout sits on the part is each template's own: taken over from one with the same layout,
        else still to be taught (its frame put in place by hand, the part itself not again)."""
        with self.portal.db.connect() as conn:
            row = conn.execute("SELECT id FROM template WHERE name = ? ORDER BY active DESC, version DESC",
                               (template_name,)).fetchone()
            t = self.portal._template(conn, row["id"]) if row else None
        if t is None:
            raise PortalError(404, "template %s not found" % template_name)
        if part and (self.part(part) or {}).get("kind") not in TAUGHT_PARTS:
            raise PortalError(404, "camera: no part %s is taught" % part)
        if part and self._part_of(template_name) == part:
            return self.teaching(template_name)
        place, source = None, None
        for n in self._part_templates(part) if part else []:
            raw = self._get_real("target:" + n)
            if n == template_name or not raw or raw.get("part") != part:
                continue
            with self.portal.db.connect() as conn:
                row = conn.execute("SELECT id FROM template WHERE name = ? ORDER BY active DESC, version DESC", (n,)).fetchone()
                other = self.portal._template(conn, row["id"]) if row else None
            if other and self._same_layout(t, other):
                place, source = {k: v for k, v in raw.items() if k != "checks"}, n
                break
        if place:
            place.update(at=time.time(), by=_uname(user))
        note = ("connected to part %s%s" % (part, ", place as template %s" % source if source else ", place still to be taught")
                if part else "connected to no part")
        log.info("camera: template %s %s by %s", template_name, note, _uname(user))
        if place or self._get("target:" + template_name) is not None:
            self._put("target:" + template_name, place, user, note=note)
        if (part and not place) or self._get("link:" + template_name) is not None:
            self._put("link:" + template_name, {"part": part, "at": time.time(), "by": _uname(user)} if part and not place else None,
                      user, note=note)
        self.last = None
        return self.teaching(template_name)

    def forget_part(self, part: str, user: Optional[Dict] = None) -> Dict:
        """Delete a taught part, and with it the place of every template on it: those look for a plate again."""
        if self._get("part:" + part) is None:
            raise PortalError(404, "camera: no part %s is taught" % part)
        log.info("camera: part %s deleted by %s", part, _uname(user))
        with self.portal.db.connect() as conn:
            keys = [r["key"] for r in conn.execute("SELECT key, value FROM camera_data WHERE key LIKE 'target:%' OR key LIKE 'link:%'")
                    if json.loads(r["value"]).get("part") == part]
        for key in keys + ["part:" + part]:
            self._put(key, None, user, note="part %s deleted" % part)
        self.last = None
        return self.parts()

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
        return {"camera": cam, "mount": self.mount, "position": self.position, "desk": self.desk,
                "calibration": None if cal is None else {"sheet": bool(cal.get("sheet")), **{k: cal.get(k) for k in (
                    "at", "by", "rms_mm", "max_mm", "mm_per_px", "size", "points_used", "template", "burnt", "printed")}},
                "target_size": self.target_size(cal),
                "field": [self.portal.field_width_mm, self.portal.field_height_mm],
                "calibration_fits": fits and self._same_way_up(cal),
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

    def _loaded(self, marking: bool = False) -> Dict:
        """The agent's state with a job loaded for one plate; refuses anything else. MARKING: only to
        look at: also while it marks, and for a run of several plates."""
        st = self._agent(self.portal.agent.status)
        if marking and st.get("state") == S.MARKING and st.get("job"):
            return st
        if st.get("state") not in (S.LOADED, S.PREVIEW) or not st.get("job"):
            raise PortalError(409, "camera: load a job first (the laser must be Loaded or showing the red light)")
        if not marking:
            self._not_stopped(st)
        slots = st["job"].get("slots") or []
        if not marking and (len(slots) != 1 or slots[0].get("dx") or slots[0].get("dy")):
            raise PortalError(409, "camera: works for one plate per run so far, this run has several")
        return st

    def _template(self, st: Dict) -> Dict:
        jid = str(st["job"]["job_id"])
        try:
            tid = (self.portal.get_batch(int(jid[1:])) if jid.startswith("B") else self.portal.get_job(int(jid), next_ref=False))["template"]["id"]
        except (ValueError, PortalError):
            raise PortalError(409, "camera: the loaded job is not one of the portal's")
        with self.portal.db.connect() as conn:
            return self.portal._template(conn, tid)

    def _red(self, on: bool) -> bool:
        """Red light on (the frame of the whole layout) or off. Returns whether it was on before
        (for off; True for on)."""
        if on:
            self._not_stopped(self._agent(self.portal.agent.status))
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
            if before.get("state") == S.PREVIEW and not self._stopped() and not (before.get("preview") or {}).get("box"):
                p = before.get("preview") or {}
                self._agent(self.portal.agent.preview_start, p.get("mode") or "frame", p.get("entity") or "")
            else:
                self._red(False)
        except PortalError as e:  # the laser went to Error meanwhile: the measurement's own error matters more
            log.warning("red light not restored: %s", e.message)

    def _median(self, frames: List):
        import numpy as np

        if len(frames) % 2 == 0:
            return np.median(np.stack(frames), axis=0).astype(np.uint8)
        if len(frames) == 3:   # the same number, ten times as fast
            import cv2

            a, b, c = frames
            return cv2.max(cv2.min(a, b), cv2.min(cv2.max(a, b), c))
        # np.median would go through 64-bit numbers: 190 MB for one 8 megapixel picture, in a 32-bit process.
        mid = len(frames) // 2
        return np.partition(np.stack(frames), mid, axis=0)[mid].copy()

    def _lap(self, what: str) -> None:
        """WHAT was done since the last lap (or the start) of the action: where its time goes, step by step."""
        act, now = self._act, time.monotonic()
        if act is not None:
            act["laps"].append([what, round(now - act["lap_t"], 3)])
            act["lap_t"] = now

    def _wait(self, seconds: float) -> None:
        time.sleep(seconds)
        if self._act is not None:
            self._act["wait_s"] += seconds

    def _off_frame(self):
        was_on = self._red(False)
        act = self._act
        if self.focuses == "measurement" and act is not None and act["name"] in FOCUS_FOR and not act.get("focused"):
            act["focused"] = True   # once: within one action every picture has the same scale
            self._focus_lens()
            self._lap("focus the lens")
        if was_on:
            # The agent has ended the pass when it answers; the pictures the camera may still hand
            # out from before are skipped, and the median of three outvotes one late one.
            off = self._median(self._cam(3))
        else:
            # The red light was off already: the pictures from before are as good as new ones, and
            # the one the camera holds is used at once.
            off = self._median(self._cam(3, skip=0, held_s=HELD_S))
        self._picture("off", off)
        self._lap("picture without red light")
        return off

    def _red_drawn(self, box: Optional[List[float]] = None) -> Dict:
        """Wait until the red light draws the frame where the job's alignment now puts it: until a
        pass at that alignment has begun (the agent tells which alignment the pass it draws now and
        its last whole pass have). The pictures then gather the outline until it is whole. An agent
        that does not tell: the fixed wait SETTLE_S, as before."""
        t0 = time.monotonic()
        end = t0 + max(RED_DRAWN_TIMEOUT_S, self.settle_s)
        polls = 0
        while True:
            st = self._agent(self.portal.agent.status)
            self._not_stopped(st)
            polls += 1
            pv = st.get("preview") or {}
            if "drawing" not in pv:
                self._wait(self.settle_s)
                return {"how": "fixed", "s": time.monotonic() - t0}
            want = (st.get("job") or {}).get("align")
            for which in ("drawing", "shown"):
                p = pv.get(which) or {}
                if (p.get("box") == box if box is not None else
                        p.get("align") == want and p.get("mode") == "frame" and not p.get("entity") and not p.get("box")):
                    return {"how": "drawn", "s": time.monotonic() - t0, "polls": polls, "pass": p.get("pass"),
                            "ends": (p.get("pass") or 0) + (which == "shown")}   # the pass the pictures begin in
            if st.get("state") != S.PREVIEW:
                raise PortalError(409, "camera: the red light went off while the camera waited for it (%s)" % st.get("state"))
            if time.monotonic() >= end:
                self._log("the red light did not draw the frame at its new place within %s s (now: %s); pictures "
                          "taken all the same", _f(end - t0, 1), json.dumps(pv.get("drawing"), sort_keys=True),
                          level=logging.WARNING)
                return {"how": "timeout", "s": time.monotonic() - t0, "polls": polls}
            self._wait(RED_POLL_S)

    def _on_frames(self, off, light: bool = True, box: Optional[List[float]] = None) -> List:
        """Pictures of the red light's frame, once it is drawn at its place: taken one by one until
        the outline they add up to stops growing (GATHER_QUIET pictures in a row add less than
        GATHER_ADDS of it, or one adds less and shows GATHER_WHOLE of it alone), at most SELF.FRAMES
        that show red light. A slow red light takes many pictures for one side, and two of them look
        alike: so never before the laser has drawn the frame once from end to end, however long that
        takes (GATHER_MAX_S). LIGHT: switch it on first (it stays on between the places of a calibration)."""
        import numpy as np

        V = self._vision()
        if box is not None:   # the red light of a box of the field (calibrating from the sheet)
            self._agent(self.portal.agent.preview_box, box)
        elif light:
            self._red(True)
        drawn = self._red_drawn(box)
        self._lap("wait until the red light is at its place")
        gather = V.RedGathering(off)
        frames: List = []
        lit = quiet = taken = 0
        ended = -1   # passes drawn to their end since the first picture, as far as asked

        def drawn_through(passes: int) -> bool:
            nonlocal ended
            if drawn["how"] != "drawn":
                return True
            if ended < passes:
                st = self._agent(self.portal.agent.status)
                shown = (st.get("preview") or {}).get("shown") or {}
                ended = (shown.get("pass") or 0) - drawn["ends"] if st.get("state") == S.PREVIEW else passes
            return ended >= passes

        stream, t0, slow = self.camera.from_now(), time.monotonic(), False
        while True:
            f = self._next_picture(stream)
            taken += 1
            frames.append(f)
            if len(frames) > max(4, self.frames):   # a slow pass: the ones in the middle in one picture (memory)
                if len(frames) == taken:
                    frames[1] = frames[1].copy()
                np.maximum(frames[1], frames.pop(-2), out=frames[1])
            own, added = gather.add(f)
            if own >= GATHER_LIT_PX:   # a picture between two passes shows no red light: not counted
                lit += 1
                quiet = quiet + 1 if lit > 1 and added < GATHER_ADDS else 0
                if quiet and own >= GATHER_WHOLE * gather.lit:
                    quiet = GATHER_QUIET   # this one alone shows (nearly) the whole outline, as the last
            if quiet >= GATHER_QUIET or slow:
                if not drawn_through(0):
                    slow, quiet = True, 0
                elif slow:
                    slow, quiet = False, 0   # what the first picture came too late for is drawn again now
                else:
                    break
            if (lit >= self.frames or taken >= 2 * self.frames + 2) and drawn_through(1):
                break
            if time.monotonic() - t0 > GATHER_MAX_S * self.camera.patience:
                self._log("the red light did not draw the frame to its end within %s s", _f(GATHER_MAX_S * self.camera.patience, 0),
                          level=logging.WARNING)
                break
        self._lap("pictures of the red light")
        self.gathered = dict(drawn, pictures=taken, lit=lit, whole=quiet >= GATHER_QUIET)
        if self._act is not None:
            self._act["shots"] += taken
            if self.keep_pictures != "off":
                on = frames[0].copy()
                for f in frames[1:]:
                    np.maximum(on, f, out=on)
                self._picture("on", on)   # the whole outline, as the analysis sees it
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
        self._not_stopped()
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
        self._not_stopped()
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

    def _way_up(self) -> Dict:
        return {"rotate": self.camera.rotate, "mirror": self.camera.mirror}

    def _same_way_up(self, cal: Dict) -> bool:
        """Whether the picture is turned and mirrored as when calibrated: its size does not tell a turn by 180
        degrees. (Calibrations made before this was kept do not say.)"""
        return cal.get("way_up") in (None, self._way_up())

    def _h(self, frame, fresh: bool = True):
        """Pixel of FRAME -> field mm: as calibrated, carried along with the camera's view (see _view)."""
        import numpy as np

        cal = self.calibration()
        if cal is None:
            raise PortalError(409, "camera: not calibrated yet (Station > Camera > Calibrate)")
        if not self._same_way_up(cal):
            raise PortalError(409, "camera: the picture is turned or mirrored otherwise than when calibrated: calibrate again")
        if list(cal["size"]) != [frame.shape[1], frame.shape[0]]:
            raise PortalError(409, "camera: the picture is %d x %d now but was %d x %d when calibrated: calibrate again"
                              % (frame.shape[1], frame.shape[0], cal["size"][0], cal["size"][1]))
        h = np.array(cal["h"], dtype=np.float64) @ np.linalg.inv(self._view(frame, cal, fresh))
        trace = (self._act or {}).get("trace")
        if trace and "off" in trace["latest"]:   # pixel -> mm as used for that picture: the camera's view moves
            trace["h"][trace["latest"]["off"]] = h.tolist()
        if cal.get("sheet"):
            self._desk_h = (h,)   # the simulated laser stands still too, whatever the camera does
        return h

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

    def _view(self, frame, cal: Dict, fresh: bool = True):
        """Where the view of the calibration's picture lies in FRAME (3 x 3, px -> px). A fixed camera gets
        knocked and shaken (parts, the door): that is normal. Table, jig and housing in its picture show by
        how much, and the calibration goes along. Not to be told (too little to recognise): as it was last
        seen. FRESH: not for a picture that looks like the one before (the preview, every two seconds)."""
        import cv2
        import numpy as np

        if not self.fixed or not cal.get("jpg"):
            return np.eye(3)
        V, v = self._vision(), self._viewed
        if v is None:
            ref = self._unpack(cal["jpg"])
            if ref is None or ref.shape != frame.shape:
                return np.eye(3)
            v = {"ref": cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), "m": np.eye(3), "small": None}
        small = self._small(frame)
        if not fresh and v["small"] is not None and self._same_view(small, v["small"]):
            return v["m"]
        s = V.view_moved(v["ref"], frame)
        per = float(cal.get("mm_per_px") or 0.0)
        moved = bool(s["sure"] and s["px"] > max(MOVED_PX, MOVED_MM / (per or 1.0)))
        if fresh or self.position is None or moved != self.position["moved"]:
            self._log("camera position: the view moved by %s px (%s, %s°) since calibrating; %d of %d places agree; %s",
                      _f(s["px"]), _xy(s["dx"], s["dy"]), _f(s["turn"]), s["points"], s["of"],
                      "no verdict (too little to recognise): as last seen" if not s["sure"] else
                      "MOVED, allowed for" if moved else "not moved")
        if s["sure"] or not (self.position or {}).get("red"):   # what the red light showed stays until better is known
            self._set_position(s, per, moved)
        m = v["m"]
        # Less than half a pixel from what was used before is noise.
        if s["sure"] and V.moved_px(s["m"] @ np.linalg.inv(m), frame) > 0.5:
            m = s["m"] if s["px"] > 0.5 else np.eye(3)
        self._viewed = {**v, "m": m, "small": small, "sure": s["sure"]}
        return m

    def _set_position(self, s: Dict, per: float, moved: bool, **more) -> None:
        self.position = {"px": round(s["px"], 2), "dx": round(s["dx"], 2), "dy": round(s["dy"], 2),
                         "turn": round(s["turn"], 3), "mm": round(s["px"] * per, 2), "sure": s["sure"],
                         "moved": moved, "at": time.time(), **more}

    def _view_by_red(self, st: Dict, t: Dict, off) -> None:
        """Where too little is to be recognised in the picture, the red light shows how the camera stands:
        the laser draws its frame where it is told to, the picture shows where that is seen. First where the
        frame is anyway; only when that is not where it is expected, at places around the field. The
        alignment is put back; the red light is left as the last picture needs it."""
        import numpy as np

        from .camera_scene import frame_corners

        cal, V = self.calibration(), self._vision()
        if not self._red_due or not self.fixed or cal.get("sheet") or not self._viewed or self._viewed.get("sure"):
            return
        shapes = self.portal.loaded_shapes(st, t)
        if not shapes:
            self._log("camera position by the red light: the layout's size is not known: as last seen")
            return
        a0 = {k: st["job"]["align"].get(k) or 0.0 for k in ("dx", "dy", "angle", "cx", "cy")}
        to_ref = np.linalg.inv(np.array(cal["h"], dtype=np.float64))   # mm -> px of the calibration's picture
        was, per = self._viewed["m"], float(cal["mm_per_px"])
        away = False

        def corners(a):
            return [p for s in shapes["slots"] for p in frame_corners(shapes["box"], a, (s["dx"], s["dy"]))]

        def look(a, first=False):
            """Where the frame would lie in the calibration's picture, and where it is seen (px)."""
            want = V._rect(V.to_mm(to_ref, corners(a)))
            try:
                o = V.find_outline(self._on_frames(off, light=first), off)
            except V.VisionError as e:
                self._log("red light at %s mm: NOT seen (%s); %s", _xy(a["dx"], a["dy"], 1), e.code, self._gathered_text())
                return None
            # A slow red light caught only in part, or an arm: not the frame's size.
            whole = all(0.85 * want[k] - 4 <= o[k] <= PLATE_SCALE_MAX * want[k] + 8 for k in ("long", "short"))
            self._log("red light at %s mm: seen at %s px, %s x %s px%s; %s", _xy(a["dx"], a["dy"], 1), _xy(o["cx"], o["cy"], 1),
                      _f(o["long"], 0), _f(o["short"], 0), "" if whole else " (NOT the whole frame: left out)", self._gathered_text())
            return ((want["cx"], want["cy"]), (o["cx"], o["cy"]), want["angle"], o["angle"]) if whole else None

        try:
            s, here = None, look(a0, first=True)
            if here:
                x, y = V.to_mm(was, [here[0]])[0]
                turn = math.degrees(math.atan2(was[1, 0], was[0, 0]))
                turned = abs((here[3] - here[2] - turn + 45.0) % 90.0 - 45.0)
                if math.hypot(here[1][0] - x, here[1][1] - y) * per <= RED_NEAR_MM and turned <= 1.0:
                    self._red_due = False
                    s = {**V._move(was, off), "points": 1, "of": 1, "sure": True}
            if s is None:
                box = np.array(corners({**a0, "dx": 0.0, "dy": 0.0, "angle": 0.0}))
                mid, half = (box.min(axis=0) + box.max(axis=0)) / 2, np.ptp(box, axis=0) / 2
                room = (np.array([self.portal.field_width_mm, self.portal.field_height_mm]) / 2 - half) * 0.85
                if room.min() < RED_ROOM_MM:
                    self._log("camera position by the red light: no room to move the frame (%s mm): as last seen", _xy(*room, nd=1))
                    return
                at, seen = [], []
                for n, (i, j) in enumerate(RED_PLACES, 1):
                    dx, dy = np.clip([i * room[0] - mid[0], j * room[1] - mid[1]], -0.9 * ALIGN_LIMIT_MM, 0.9 * ALIGN_LIMIT_MM)
                    a = {**a0, "dx": float(dx), "dy": float(dy), "angle": 0.0}
                    away = True
                    self._agent(self.portal.agent.align, {k: a[k] for k in ("dx", "dy", "angle")})
                    got = look(a)
                    if got:
                        at.append(got[0])
                        seen.append(got[1])
                    # Four that agree will do; with one on a raised part the others are asked as well.
                    s = V.move_from(at, seen, off, RED_NEAR_MM / per) if n >= 4 else None
                    if s and s["sure"] and s["points"] >= 4:
                        break
        finally:
            if away:
                self._agent(self.portal.agent.align, {k: a0[k] for k in ("dx", "dy", "angle")})
        if not s["sure"]:
            self._log("camera position by the red light: the %d places seen do not agree: as last seen", s["of"])
            return
        self._red_due = False
        if V.moved_px(s["m"] @ np.linalg.inv(was), off) > max(MOVED_PX, MOVED_MM / per):
            self._viewed = {**self._viewed, "m": s["m"]}
        else:
            s = {**s, **V._move(was, off)}
        moved = s["px"] > max(MOVED_PX, MOVED_MM / per)
        self._set_position(s, per, moved, red=True)
        self._log("camera position by the red light: the view moved by %s px (%s, %s°) since calibrating; %d of %d places "
                  "agree; %s", _f(s["px"]), _xy(s["dx"], s["dy"]), _f(s["turn"]), s["points"], s["of"],
                  "MOVED, allowed for" if moved else "not moved")

    @staticmethod
    def _same_view(a, b) -> bool:
        """Whether two small pictures (see _small) show the same, but for the camera's noise."""
        import numpy as np

        return a.shape == b.shape and float((np.abs(a.astype(np.float32) - b) > WATCH_GREY).mean()) <= WATCH_SHARE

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
        if not cal.get("jpg") and (cal.get("sheet") or cal.get("printed")):
            raise PortalError(409, "camera: calibrated from the sheet: take the empty field first, without the sheet")
        if not cal.get("jpg"):
            raise PortalError(409, "camera: calibrated before this check existed: calibrate again once")
        frame = self._median(self._cam(3))
        self._picture("now", frame)
        self._picture("calibrated", self._unpack(cal["jpg"]))
        self.position = None   # asked for now: not what the red light showed some time ago
        self._h(frame)
        if self.position["moved"]:
            self._act["outcome"] = "moved"   # the two pictures are kept
        return self.position

    def _exclusive(self):
        """One action at a time (end it with release()). While it runs the laser is the camera's: the
        portal refuses to mark, load or move the layout, because the alignment may be a temporary one.
        Stop is always free and ends the action."""
        if not self._busy.acquire(blocking=False):
            log.info("camera: refused, another measurement is running (#%s %s)",
                     *((self._act["no"], self._act["name"]) if self._act else ("?", "?")))
            raise PortalError(409, "camera: another measurement is running")
        try:
            self._stops, self._stop_seq = self.portal.begin_measuring(), None
        except BaseException:
            self._busy.release()
            raise
        return self

    def release(self) -> None:
        self.portal.end_measuring()
        self._busy.release()

    def _stopped(self, st: Optional[Dict] = None) -> bool:
        """Whether Stop was pressed since the action began: in the portal, or, as far as the laser's
        state ST tells, at the machine."""
        if st is not None and self._stop_seq is None:
            self._stop_seq = st.get("stop_seq")
        return self.portal.stop_count != self._stops or (st is not None and st.get("stop_seq") != self._stop_seq)

    def _not_stopped(self, st: Optional[Dict] = None) -> None:
        if self._busy.locked() and self._stopped(st):
            self._stops = -1   # stays so: the red light is not switched on again when all is put back
            raise PortalError(409, "camera: stopped")

    # -- logging: one numbered action, its timings and pictures ---------------------------

    @contextlib.contextmanager
    def _action(self, name: str, **about):
        """One camera action: its log lines carry its number; it ends with one line saying how it
        ended and where the time went; its pictures are kept when it failed (or always)."""
        act = {"no": next(self._numbers), "name": name, "t0": time.monotonic(), "at": time.time(),
               "lap_t": time.monotonic(), "laps": [], "pass_s": None,
               "capture_s": 0.0, "wait_s": 0.0, "laser_s": 0.0, "shots": 0, "pictures": {}, "notes": [], "outcome": "ok",
               "message": None, "detail": None, "by": about.get("by"), "values": {}, "template": None, "part": None}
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
            act["sent"] = {k: v for k, v in self.camera.status().items() if k in ("format", "size", "fps")}
            rest = max(0.0, total - act["capture_s"] - act["wait_s"] - act["laser_s"])
            act["seconds"] = {"all": round(total, 2), "pictures": round(act["capture_s"], 2), "red_light": round(act["wait_s"], 2),
                              "laser": round(act["laser_s"], 2), "analysis": round(rest, 2)}
            if act["laps"]:
                with contextlib.suppress(Exception):
                    self._act = act   # for the number in the log line and in the action's notes
                    self._lap("the rest")
                    self._log("where the time went: %s; one pass of the red light takes %s", ", ".join(
                        "%s %.2f s" % (w, s) for w, s in act["laps"]), "? s" if act["pass_s"] is None else "%.2f s" % act["pass_s"])
                self._act = None
            act["seconds"].update(laps=act["laps"], red_pass=act["pass_s"])
            kept = self._keep(act)
            self._to_library(act, total)
            line = ("%s in %.2f s (%d pictures %.2f s, waiting for the red light %.2f s, laser %.2f s, analysis and rest %.2f s)"
                    % (act["outcome"], total, act["shots"], act["capture_s"], act["wait_s"], act["laser_s"], rest))
            if act["message"]:
                line += ": " + act["message"]
            if act["detail"]:
                line += " | " + json.dumps(act["detail"], sort_keys=True)
            if act["shots"]:
                line += " | camera: " + self._sent_text(act["sent"])
            if kept:
                line += " | pictures kept: " + kept
            (log.info if act["outcome"] in ("ok", "refused") else log.warning)("camera #%d %s: %s", act["no"], name, line)

    @staticmethod
    def _sent_text(sent: Dict) -> str:
        """MJPG 2048 x 1536, 14.9 per second"""
        return "%s%s, %s per second" % (sent["format"] or "format not told", " %d x %d" % tuple(sent["size"]) if sent["size"]
                                         else "", sent["fps"])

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

    def _tell(self, **values) -> None:
        """Numbers of the running detection, for the library."""
        if self._act is not None:
            self._act["values"].update(values)

    def _about(self, template_name: Optional[str], part: Optional[str] = None) -> None:
        """What the running detection is for, for the library."""
        if self._act is not None:
            self._act.update(template=template_name, part=part or (self._part_of(template_name) if template_name else None))

    def _to_library(self, act: Dict, seconds: float) -> None:
        """Every detection, the good ones too, with its picture and numbers. Never fails the action."""
        if act["name"] not in DETECTIONS or not (act["pictures"] or act["values"]):
            return   # refused before the camera looked (no job loaded, not calibrated): no detection
        try:
            cal = self.calibration() or {}
            target = (self.target(act["template"]) if act["template"] else None) or (self.part(act["part"]) if act["part"] else None)
            data = dict(act["values"], notes=act["notes"], detail=act["detail"], seconds=seconds, pictures=act["shots"],
                        mount=self.mount, camera=act["sent"], red=self.gathered or None,
                        calibration={k: cal.get(k) for k in ("at", "rms_mm", "max_mm", "mm_per_px", "size")},
                        taught=self._target_brief(target) if target else None,
                        limits={"fit_mm": SHAPE_MAX_RMS_MM, "area": SHAPE_AREA, "off_mm": self.tol_mm, "off_deg": self.tol_deg,
                                "focus_mm": self.focus_tol_mm})
            found, off = act.get("found"), next((act["pictures"][n] for n in reversed(list(act["pictures"])) if n.startswith("off")), None)
            draw = (lambda: self._found_picture(found)) if found else (lambda: off) if off is not None else None
            self.library.add({"at": act["at"], "part": act["part"], "template": act["template"], "action": act["name"],
                              "outcome": act["outcome"], "message": act["message"], "by": act["by"], "data": data}, draw)
        except Exception as e:  # noqa: BLE001
            log.warning("camera #%d %s: not kept in the library: %s", act["no"], act["name"], e)

    def _picture(self, name: str, img) -> None:
        """Keep a picture the running action looked at (written to disk at its end, if wanted)."""
        act = self._act
        if act is None or self.keep_pictures == "off" or img is None:
            return
        n, i = name, 2
        while n in act["pictures"]:
            n, i = "%s-%d" % (name, i), i + 1
        act["pictures"][n] = img
        # Which picture belongs to which, for running the analysis again elsewhere (tools/camera_replay.py).
        trace = act.setdefault("trace", {"latest": {}, "h": {}, "empty": {}, "looks": []})
        trace["latest"][name] = n
        if name == "empty" and "off" in trace["latest"]:
            trace["empty"][trace["latest"]["off"]] = n

    def _found(self, off, h, **mm) -> None:
        """What was made out in the picture OFF, for its copy with the lines drawn in ("found"): closed lines in
        field mm. part: green, frame: red, target (where the frame belongs): dashed yellow."""
        act = self._act
        if act is None or self.keep_pictures == "off":
            return
        found = act.get("found")
        if found is None or found["off"] is not off:
            found = act["found"] = {"off": off, "h": h, "lines": {}}
        found["lines"].update({k: v for k, v in mm.items() if v is not None})

    def _found_picture(self, found: Dict):
        import cv2
        import numpy as np

        img, w = found["off"].copy(), max(2, int(round(found["off"].shape[1] / 700.0)))
        for name, colour in (("part", (0, 220, 0)), ("frame", (40, 40, 255)), ("target", (0, 220, 255))):
            if name not in found["lines"]:
                continue
            pts = np.array(self._vision().to_px(found["h"], found["lines"][name]), dtype=np.float64)
            pts = np.clip(np.nan_to_num(pts), -20000, 20000)
            if name != "target":
                cv2.polylines(img, [np.round(pts).astype(np.int32)], True, colour, w, cv2.LINE_AA)
                continue
            for a, b in zip(pts, np.roll(pts, -1, axis=0)):
                n = max(1, min(200, int(np.hypot(*(b - a)) / (12 * w))))
                for i in range(n):
                    p, q = a + (b - a) * i / n, a + (b - a) * (i + 0.55) / n
                    cv2.line(img, *(tuple(int(round(v)) for v in x) for x in (p, q)), colour, w, cv2.LINE_AA)
        return img

    def _refusal(self, e, what: str = "") -> PortalError:
        """A VisionError as the portal's refusal, its numbers kept for the action's last log line."""
        if self._act is not None:
            self._act["detail"] = dict(getattr(e, "detail", None) or {}, code=getattr(e, "code", None))
        out = PortalError(409, "camera: %s%s" % (what, e))
        out.code = getattr(e, "code", None)
        return out

    def _keep(self, act: Dict) -> Optional[str]:
        """Write the action's pictures and numbers to the picture folder when wanted. Never fails the
        action: a full disk is a log line."""
        if self.keep_pictures == "off" or not act["pictures"]:
            return None
        if self.keep_pictures == "failures" and act["outcome"] == "ok" and act["name"] not in KEPT_ANYWAY:
            return None
        try:
            import cv2

            os.makedirs(self.picture_dir, exist_ok=True)
            stem = "%s-%04d-%s-%s" % (time.strftime("%Y%m%d-%H%M%S", time.localtime(act["at"])), act["no"] % 10000,
                                      act["name"], act["outcome"])
            if act.get("found"):
                act["pictures"]["found"] = self._found_picture(act["found"])
            for n, img in act["pictures"].items():
                # Not cv2.imwrite: it only returns False when it cannot write, and not at all to a folder with an umlaut.
                ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
                if not ok:
                    raise ValueError("picture %s cannot be packed" % n)
                with open(os.path.join(self.picture_dir, "%s-%s.jpg" % (stem, n)), "wb") as f:
                    f.write(jpg.tobytes())
            info = {k: act[k] for k in ("no", "name", "at", "outcome", "message", "detail", "notes")}
            from .. import __version__

            info.update(version=__version__, replay=self._replay_info(act))
            info.update(mount=self.mount, camera=act["sent"], seconds=act["seconds"], shots=act["shots"], pictures=sorted(act["pictures"]), last=self.last,
                        tolerance={"mm": self.tol_mm, "deg": self.tol_deg, "focus_mm": self.focus_tol_mm})
            with open(os.path.join(self.picture_dir, stem + ".json"), "w", encoding="utf-8") as f:
                json.dump(info, f, indent=1, default=str)
            self._prune()
            return os.path.join(self.picture_dir, stem + "-*")
        except Exception as e:  # noqa: BLE001
            log.warning("camera #%d %s: pictures not kept: %s", act["no"], act["name"], e)
            return None

    def _replay_info(self, act: Dict) -> Optional[Dict]:
        """What running the analysis again on the kept pictures needs: the calibration, the taught part, the
        template's sizes, and for every picture pixel -> mm as it was used. Never fails the action."""
        try:
            trace = act.get("trace") or {}
            cal = self.calibration() or {}
            name, t = act.get("template"), act.get("sizes")
            target = (self.target(name) if name else None) or (self.part(act["part"]) if act.get("part") else None)
            return {"field": [self.portal.field_width_mm, self.portal.field_height_mm], "fixed": self.fixed,
                    "calibration": {k: cal.get(k) for k in ("h", "size", "at", "rms_mm", "max_mm", "mm_per_px", "sheet")},
                    "template": t,
                    "part": act.get("part"), "taught": None if not target else {k: v for k, v in target.items() if k != "jpg"},
                    "h": trace.get("h") or {}, "empty": trace.get("empty") or {}, "looks": trace.get("looks") or []}
        except Exception as e:  # noqa: BLE001
            log.warning("camera #%d %s: what the replay needs not kept: %s", act["no"], act["name"], e)
            return None

    def _prune(self) -> None:
        names = sorted(n for n in os.listdir(self.picture_dir) if n.endswith((".jpg", ".json")))
        for n in names[:max(0, len(names) - (PICTURES_KEPT_ALL if self.keep_pictures == "all" else PICTURES_KEPT))]:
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

    def to_send(self) -> Dict:
        """For the zip: "rows" of the library, its newest pictures "library", and the kept "pictures" with their
        numbers; PICTURES_SENT_BYTES at most in all."""
        lib, files, total = self.library.to_send(), [], 0
        for p in lib["files"]:
            size = os.path.getsize(p) if os.path.isfile(p) else 0   # an older one may just have made room for a new one
            if total + size > PICTURES_SENT_BYTES:
                break
            total += size
            files.append(p)
        return {"rows": lib["rows"], "library": files, "pictures": self.pictures_to_send(total)}

    def pictures_to_send(self, total: int = 0) -> List[str]:
        """The newest kept pictures with their numbers, PICTURES_SENT_BYTES at most with the TOTAL there is already."""
        out = []
        for p in self.pictures():
            total += p["size"]
            if total > PICTURES_SENT_BYTES:
                break
            out.append(os.path.join(self.picture_dir, p["name"]))
        return out

    def kept_data(self) -> Dict:
        """Everything calibrated and taught, as stored: with it a kept picture can be measured again elsewhere."""
        with self.portal.db.connect() as conn:
            return {r["key"]: json.loads(r["value"]) for r in conn.execute("SELECT key, value FROM camera_data ORDER BY key")}

    def picture_file(self, name: str) -> str:
        """The path of one kept picture or its .json; refuses anything else."""
        ok = (self.picture_dir and os.path.basename(name) == name and name.endswith((".jpg", ".json"))
              and not name.startswith("."))
        p = os.path.join(self.picture_dir or "", name)
        if not ok or not os.path.isfile(p):
            raise PortalError(404, "camera: no such picture")
        return p

    # -- calibrate ------------------------------------------------------------------------

    def target_size(self, cal: Optional[Dict] = None) -> List[float]:
        """The size (mm) to burn the target at, before the operator says: the last one burnt, else
        CAL_SIZE_SHARE of the field."""
        burnt = (cal if cal is not None else self._get("calibration") or {}).get("burnt") or {}
        if burnt.get("width") and burnt.get("height"):
            return [burnt["width"], burnt["height"]]
        return [round(self.portal.field_width_mm * CAL_SIZE_SHARE), round(self.portal.field_height_mm * CAL_SIZE_SHARE)]

    def calibrate(self, user: Optional[Dict] = None, size: Optional[Tuple[float, float]] = None,
                  printed: bool = False, started: bool = False) -> Dict:
        """SIZE: width and height (mm) of the part the target is burnt on; the last one's if not given.
        STARTED: by a press of START at the machine, after calibrate_ready.
        PRINTED: from the printed sheet and the red light instead (nothing is burnt)."""
        lock = self._exclusive()
        try:
            if printed and not self.desk:
                with self._action("calibrate-printed", by=_uname(user)):
                    return self._calibrate_printed_body(user)
            if self.desk:
                with self._action("calibrate-sheet", by=_uname(user)):
                    return self._calibrate_sheet_body(user)
            with self._action("calibrate", by=_uname(user)):
                return self._calibrate_body(user, size, started)
        except Exception:
            self.camera.lock_lens((self._get("calibration") or {}).get("lens"))   # the old one still counts
            raise
        finally:
            lock.release()

    def calibrate_ready(self, on: bool, user: Optional[Dict] = None) -> Dict:
        """The operator is about to press START for the crosses: the button box closes the door only on
        that press, so the burn cannot be asked for with the door shut. What takes long (focusing the lens)
        is done now, for the burn to follow the press at once. ON False: not after all, the lens as before."""
        lock = self._exclusive()
        try:
            self._cal_ready = None
            if on:
                self._red(False)
                self._cal_ready = (time.monotonic(), self._focus_lens())
                log.info("camera: ready to burn the crosses on the next press of START (%s)", _uname(user))
            else:
                self.camera.lock_lens((self._get("calibration") or {}).get("lens"))
        except Exception:
            self.camera.lock_lens((self._get("calibration") or {}).get("lens"))
            raise
        finally:
            lock.release()
        return {"ready": on}

    def _door_closing(self, st: Dict) -> Dict:
        """START was pressed: wait for the button box to close the door, and tell the box at once that a
        cycle runs: it opens the door again otherwise, before the picture is taken. Refuses nothing: the
        agent reads the door afresh right before it burns, and only its word counts.
        Returns {"shut": the door was seen closed, "held": the box was told}."""
        t0 = time.monotonic()
        end = t0 + CAL_DOOR_S
        while (st.get("door_seen") and st.get("door_open") is not False
               and st.get("door_state") not in ("stuck", "fault") and time.monotonic() < end):
            self._wait(0.05)
            st = self._agent(self.portal.agent.status)
        shut, held = bool(st.get("door_seen")) and st.get("door_open") is False, False
        if shut:
            try:
                held = bool(self._agent(self.portal.agent.cycle_hold, True).get("held"))
            except PortalError as e:
                self._log("the button box was not told that a cycle runs: %s", e.message)
        self._log("door %s %.1f s after START; button box told that a cycle runs: %s",
                  "closed" if shut else "not closed (%s)" % st.get("door_state"), time.monotonic() - t0,
                  "yes" if held else "no" if st.get("cycle_output_bit") is not None else "no (laser.cycle_output_bit is not set)")
        if held:
            self._wait(CAL_SHUT_S)
        return {"shut": shut, "held": held, "wired": st.get("cycle_output_bit") is not None}

    def _focus_lens(self) -> Optional[float]:
        """An autofocus lens is focused once, for calibrating, and stands still from then on."""
        t0 = time.monotonic()
        try:
            lens = self.camera.focus_lens()
        except CameraError as e:
            raise PortalError(503, "camera: %s" % e)
        finally:
            if self._act is not None:
                self._act["capture_s"] += time.monotonic() - t0
        self._log("lens: %s", "no autofocus" if lens is None else "focused and locked at %s" % _f(lens, 0))
        return lens

    # -- the red light on a box, before calibrating -----------------------------------------

    def show_box(self, which: str, size: Optional[Tuple[float, float]] = None, user: Optional[Dict] = None) -> Dict:
        """Red light on where the calibration needs the operator's part or sheet: WHICH "target", the
        area of SIZE (mm) the crosses are burnt in, or "sheet", the box printed on the sheet."""
        if which == "target":
            from ..common.target import burn_target, reach

            w, h = size or self.target_size()
            try:
                t = burn_target(w, h)
            except ValueError:
                raise PortalError(422, "camera: the part for the crosses must be at least 20 x 20 mm")
            if reach(t) > min(self.portal.field_width_mm, self.portal.field_height_mm) / 2:
                raise PortalError(422, "camera: %s x %s mm is larger than the field (%s x %s mm)" % (
                    _f(w, 0), _f(h, 0), _f(self.portal.field_width_mm, 0), _f(self.portal.field_height_mm, 0)))
            box = [-w / 2, -h / 2, w / 2, h / 2]
        elif which == "sheet":
            from .camera_sheet import layout

            box = layout((self.portal.field_width_mm, self.portal.field_height_mm))["box"]
        else:
            raise PortalError(422, "camera: which box: target or sheet")
        self.portal._not_measuring()
        log.info("camera: red light on the %s box %s mm (%s)", which, box, _uname(user))
        st = self._agent(self.portal.agent.preview_box, [round(v, 3) for v in box])
        return {"box": box, "state": st.get("state")}

    def _calibrate_printed_body(self, user: Optional[Dict] = None) -> Dict:
        """From the printed sheet: its markers give pixel -> sheet mm, the red light's box on it where
        the sheet lies in the field (camera_sheet)."""
        import numpy as np

        from . import camera_sheet as P

        V = self._vision()
        st = self._agent(self.portal.agent.status)
        if st.get("state") not in (S.IDLE, S.LOADED, S.PREVIEW):
            raise PortalError(409, "camera: the laser must be ready to show the red light (it is %s)" % st.get("state"))
        field = (self.portal.field_width_mm, self.portal.field_height_mm)
        lay = P.layout(field)
        lens = self._focus_lens()
        try:
            off = self._off_frame()
            try:
                s = P.find_sheet(off, field)
                fit = V.fit_calibration(s["px"], s["mm"])
            except V.VisionError as e:
                raise self._refusal(e)
            self._log("sheet: %d markers, rms %s mm, largest %s mm (limit rms %s mm); step %s mm", s["markers"],
                      _f(fit["rms_mm"], 3), _f(fit["max_mm"], 3), _f(CAL_MAX_RMS_MM, 1), _f(lay["step"], 1))
            if fit["rms_mm"] > CAL_MAX_RMS_MM:
                raise PortalError(409, "camera: the markers seen do not fit together (%.1f mm off on average): does the "
                                       "sheet lie flat?" % fit["rms_mm"])
            hs = np.array(fit["h"], dtype=np.float64)
            seen = {}
            for name in ("box", "half"):
                frames = self._on_frames(off, box=[round(v, 3) for v in lay[name]])
                try:
                    seen[name] = V.find_outline(frames, off, hs)
                except V.VisionError as e:
                    raise self._refusal(e)
                o = seen[name]
                self._log("red light's %s on the sheet: middle %s mm, %s x %s mm, %s°, %d lit pixels", name,
                          _xy(o["cx"], o["cy"]), _f(o["long"]), _f(o["short"]), _f(o["angle"]), o["pixels"])
                if o["pixels"] < GATHER_LIT_PX:
                    raise PortalError(409, "camera: the red light is not seen on the sheet: does the sheet lie under it?")
        finally:
            self._red(False)
            self._restore_red(st)
        try:
            where = P.place(lay, seen["box"], seen["half"])
        except V.VisionError as e:
            raise self._refusal(e)
        self._log("the sheet lies %s mm from the field's middle, turned %s°; the red light draws %s %% of the size asked for, the "
                  "half box %s mm from its place", _xy(*where["shift"]), _f(where["turn"]), _f(where["scale"] * 100, 1),
                  _f(where["half_off_mm"]))
        h = P.to_field(where) @ hs
        h = h / h[2, 2]
        # No reference picture yet: this one shows the sheet. The empty field gives it (_take_empty_body).
        cal = {"h": h.tolist(), "rms_mm": round(fit["rms_mm"], 3), "max_mm": round(fit["max_mm"], 3), "lens": lens,
               "mm_per_px": round(V.mm_per_px(h), 4), "size": [int(off.shape[1]), int(off.shape[0])],
               "points_used": s["markers"], "template": None, "way_up": self._way_up(), "at": time.time(), "by": _uname(user),
               "printed": {"step": lay["step"], "markers": s["markers"], "turn": round(where["turn"], 3),
                           "shift": [round(v, 3) for v in where["shift"]], "scale": round(where["scale"], 4),
                           "half_off_mm": round(where["half_off_mm"], 3)}}
        self._put("calibration", cal, user, note="printed sheet, %d markers, rms %.2f mm" % (s["markers"], fit["rms_mm"]))
        self.last = None
        self.position = None
        return self.status()

    def _calibrate_sheet_body(self, user: Optional[Dict] = None) -> Dict:
        """Testing without a laser: pixel -> mm from the printed sheet in the picture."""
        import numpy as np

        from .camera_desk import find_sheet

        V = self._vision()
        lens = self._focus_lens()
        off = self._off_frame()
        try:
            s = find_sheet(off, (self.portal.field_width_mm, self.portal.field_height_mm))
            fit = V.fit_calibration(s["px"], s["mm"])
        except V.VisionError as e:
            raise self._refusal(e)
        self._log("sheet: %d markers, rms %s mm, largest %s mm (limit rms %s mm)", s["markers"], _f(fit["rms_mm"], 3),
                  _f(fit["max_mm"], 3), _f(CAL_MAX_RMS_MM, 1))
        if fit["rms_mm"] > CAL_MAX_RMS_MM:
            raise PortalError(409, "camera: the markers seen do not fit together (%.1f mm off on average): does the "
                                   "sheet lie flat?" % fit["rms_mm"])
        # No reference picture yet: this one shows the sheet. The empty field gives it (_take_empty_body).
        cal = {"h": fit["h"], "rms_mm": round(fit["rms_mm"], 3), "max_mm": round(fit["max_mm"], 3), "sheet": True, "lens": lens,
               "mm_per_px": round(V.mm_per_px(np.array(fit["h"])), 4), "size": [int(off.shape[1]), int(off.shape[0])],
               "points_used": s["markers"], "template": None, "way_up": self._way_up(), "at": time.time(), "by": _uname(user)}
        self._put("calibration", cal, user, note="sheet, %d markers, rms %.2f mm" % (s["markers"], fit["rms_mm"]))
        self.last = None
        self.position = None
        return self.status()

    def _calibrate_body(self, user: Optional[Dict] = None, size: Optional[Tuple[float, float]] = None,
                        started: bool = False):
        import numpy as np

        from ..common.target import burn_target, reach

        V = self._vision()
        st = self._agent(self.portal.agent.status)
        if st.get("state") not in (S.IDLE, S.LOADED, S.PREVIEW):
            raise PortalError(409, "camera: the laser must be ready to burn the crosses (it is %s)" % st.get("state"))
        fw, fh = self.portal.field_width_mm, self.portal.field_height_mm
        w, h = size or self.target_size()
        try:
            t = burn_target(w, h)
        except ValueError:
            raise PortalError(422, "camera: the part for the crosses must be at least 20 x 20 mm")
        if reach(t) > min(fw, fh) / 2:
            raise PortalError(422, "camera: %s x %s mm is larger than the field (%s x %s mm)" % (_f(w, 0), _f(h, 0), _f(fw, 0), _f(fh, 0)))
        self._log("target %s x %s mm in the middle of the field: %d x %d crosses %s x %s mm apart, %s mm long, and the "
                  "marker; field %s x %s mm", _f(w, 0), _f(h, 0), t["nx"], t["ny"], _f(t["pitch"][0], 1), _f(t["pitch"][1], 1),
                  _f(2 * t["arm"], 1), _f(fw, 0), _f(fh, 0))
        ready, self._cal_ready = self._cal_ready if started else None, None
        door = self._door_closing(st) if started else {}
        try:
            if ready and time.monotonic() - ready[0] <= CAL_READY_S:
                lens = ready[1]
                self._log("lens: as focused before START was pressed (%s)", "no autofocus" if lens is None else _f(lens, 0))
            else:
                lens = self._focus_lens()
            if started:   # the picture the camera holds may show the door still closing
                self._red(False)
                before = self._median(self._cam(3))
                self._picture("off", before)
            else:
                before = self._off_frame()
            self._log("picture %d x %d", before.shape[1], before.shape[0])
            # STOP pressed while the door closed or the pictures were taken: nothing is burnt.
            if self._agent(self.portal.agent.status).get("stop_seq") != st.get("stop_seq"):
                raise PortalError(409, "camera: STOP was pressed: no crosses were burnt")
            t0 = time.monotonic()
            try:
                out = self.portal.test_burn("target", {"width": w, "height": h}, user or {}, by_camera=True)
                if out.get("result") != "done":
                    raise PortalError(409, "camera: the crosses were not burnt to the end (%s)" % (out.get("message") or out.get("result")))
                time.sleep(CAL_BURNT_S)
            except PortalError as e:
                if door.get("shut") and e.message in ("door is open", "door is moving"):
                    raise PortalError(409, "camera: the button box opened the door again before the crosses were burnt"
                                      + ("" if door["wired"] else " (laser.cycle_output_bit is not set)"))
                raise
            finally:
                if self._act is not None:   # burning and the smoke clearing: the laser's time
                    self._act["laser_s"] += time.monotonic() - t0
            after = self._median(self._cam(3))
            self._picture("burnt", after)
        finally:
            if door.get("held"):   # the door may open now
                try:
                    self._agent(self.portal.agent.cycle_hold, False)
                except PortalError as e:   # it ends by itself
                    log.warning("camera: cycle in progress not ended: %s", e.message)
            self._restore_red(st)
        try:
            seen, m = V.read_target(before, after, t)
        except V.VisionError as e:
            self._log("the target is not made out: %s", e)
            raise self._refusal(e)
        self._log("crosses seen: %d (%d burnt), pieces joined over %s %% of the picture's width%s, the clearest at %s", len(seen),
                  len(t["points"]), _f(m["join"] * 100), ", the camera's shake taken out" if m["shaken"] else "", json.dumps(
                      [[round(c["x"], 1), round(c["y"], 1), round(c["size"])] for c in seen[:SEEN_LOGGED]]))
        self._log("crosses taken: %d of %d, %d seen that belong to no place", m["found"], m["of"], m["extra"])
        if m["found"] < max(CAL_MIN_POINTS, CAL_MIN_SHARE * m["of"]):
            raise PortalError(409, "camera: only %d of the %d burnt crosses were found: are they in the picture, and "
                                   "do they show on this part?" % (m["found"], m["of"]))
        px, mm = m["px"], m["mm"]
        try:
            fit = V.fit_calibration(px, mm)
        except V.VisionError as e:
            raise self._refusal(e)
        worst = max(range(len(px)), key=lambda k: fit["errors_mm"][k])
        self._log("fit: %d crosses, rms %s mm, largest %s mm (at %s mm; limit rms %s mm), errors per cross %s",
                  len(px), _f(fit["rms_mm"], 3), _f(fit["max_mm"], 3), _xy(*mm[worst], nd=1), _f(CAL_MAX_RMS_MM, 1),
                  [round(e, 2) for e in fit["errors_mm"]])
        if fit["rms_mm"] > CAL_MAX_RMS_MM:
            raise PortalError(409, "camera: the crosses seen do not fit together (%.1f mm off on average): did "
                                   "something move, or is the part not flat?" % fit["rms_mm"])
        # The picture before burning, kept: a fixed camera that is moved later is noticed by it.
        cal = {"h": fit["h"], "rms_mm": round(fit["rms_mm"], 3), "max_mm": round(fit["max_mm"], 3), "jpg": self._pack(before),
               "mm_per_px": round(V.mm_per_px(np.array(fit["h"])), 4), "size": [int(before.shape[1]), int(before.shape[0])],
               "points": [{"px": p, "mm": q, "err_mm": round(e, 3)} for p, q, e in zip(px, mm, fit["errors_mm"])],
               "points_used": len(px), "missed": m["of"] - m["found"], "lens": lens, "template": None, "way_up": self._way_up(),
               "burnt": {"width": w, "height": h, "nx": t["nx"], "ny": t["ny"]}, "at": time.time(), "by": _uname(user)}
        self._put("calibration", cal, user, note="%s x %s mm target, %d crosses, rms %.2f mm" % (_f(w, 0), _f(h, 0), len(px), fit["rms_mm"]))
        self._log("kept: 1 pixel = %s mm in the middle of the field; the picture before burning kept as the reference "
                  "for the position check", _f(cal["mm_per_px"], 3))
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
        self._about(t["name"], self._link(t["name"]))
        shape = bool(target) and target.get("kind") in TAUGHT_PARTS
        if as_plate and shape:
            target, shape = None, False
        if not shape and not as_plate and self._link(t["name"]) or \
                not shape and (not t.get("plate_width_mm") or not t.get("plate_height_mm")):
            pt = self._part_type(st, t)
            known = self.part(pt)
            if known and known.get("kind") in TAUGHT_PARTS:
                raise PortalError(409, "camera: part %s is taught, but template %s has no place on it yet: align the "
                                       "frame on it by hand and keep that position" % (pt, t["name"]))
            raise PortalError(409, "camera: template %s has no plate size (Templates, step 4) and no part was taught "
                                   "for it (Templates > Part and camera)" % t["name"])
        if self._act is not None:
            self._act["sizes"] = {k: t.get(k) for k in ("name", "plate_width_mm", "plate_height_mm")}
        off = self._off_frame()
        h = self._h(off)
        if self._red_due:
            self._view_by_red(st, t, off)
            h = self._h(off, fresh=False)
        field = (self.portal.field_width_mm, self.portal.field_height_mm)
        look = {"t": t, "off": off, "h": h, "target": target, "shape": shape, "focus": self._focus_note(off),
                "f": self._frame_place(target, st, t) if shape else None,
                "scale": 1.0, "empty": None}
        if self._act is not None and self._act["name"] in ("auto-align", "teach-check"):
            self._red(True)   # already now: the laser draws its first pass while the part is looked for
        self._log("template %s: looking for %s; target: %s; focus in the picture: %s", t["name"],
                  "the part taught by its outline" if shape else "a plate of %s x %s mm" % (
                      _f(t["plate_width_mm"], 1), _f(t["plate_height_mm"], 1)),
                  "taught outline" if shape else "kept position %s" % {k: target.get(k) for k in ("ox", "oy", "angle")}
                  if target else "centred and parallel",
                  "not taught" if look["focus"] is None else "%s mm%s%s" % (
                      _f(look["focus"]["mm"], 2), "" if look["focus"]["sure"] else " (direction unknown)",
                      ", in focus" if look["focus"]["ok"] else ", OUT of focus"))
        self._tell(focus=look["focus"], looked_for="outline" if shape else "plate",
                   expected=None if shape else [t["plate_width_mm"], t["plate_height_mm"]])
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

    @staticmethod
    def _same_hole(holes: List[Dict], taught: Dict) -> Optional[Dict]:
        """The hole that is the taught one: as large and as far to the side; how far it is from the
        handle's end may differ. None: the part has none, or it is not seen."""
        like = [q for q in holes if abs(q["d"] - taught["d"]) <= max(HOLE_LIKE * taught["d"], HOLE_LIKE_MM)
                and abs(q["across"] - taught["across"]) <= HOLE_ACROSS_MM]
        return min(like, key=lambda q: abs(q["from_end"] - taught["from_end"])) if like else None

    def _frame_place(self, target: Dict, st: Dict, t: Dict) -> Tuple[float, float]:
        """Where the middle of the frame belongs on the taught part. The frame goes round what is
        marked, so its middle moves with the length of the texts, and with a logo added since: what
        was taught is the place of the layout, and the frame's middle follows from it."""
        f, was = (float(target["f"][0]), float(target["f"][1])), target.get("box")
        now = self.portal.loaded_box(st, t)
        if not was or not now:   # taught before 0.8.29, or a DLL that tells no sizes
            return f
        then, today = target.get("objects") or {}, self.portal.object_boxes(t)
        both = [n for n in then if n in today]
        alike = [n for n in both if max(abs(a - b) for a, b in zip(then[n], today[n])) < 0.1]
        if alike and 2 * len(alike) >= len(then):   # the same layout in the same coordinates
            dx, dy = ((now[i] + now[i + 2] - was[i] - was[i + 2]) / 2 for i in (0, 1))
            dx, dy = self._vision().rotate(dx, dy, float(target["a"]))
            if math.hypot(dx, dy) > 0.01:
                self._log("the frame is %s x %s mm with these values: its middle belongs %s mm from where it was taught",
                          _f(now[2] - now[0], 1), _f(now[3] - now[1], 1), _xy(dx, dy))
            return f[0] + dx, f[1] + dy
        off = max(abs((now[i + 2] - now[i]) - (was[i + 2] - was[i])) for i in (0, 1))
        if off > FRAME_LIKE_MM:
            raise PortalError(409, "camera: template %s is another layout than the one its part was taught with (its "
                                   "frame differs by %.1f mm): put it in place by hand and teach the part again"
                              % (t["name"], off))
        return f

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

    @staticmethod
    def _plate_size(t: Optional[Dict], ref: Optional[Dict] = None) -> Optional[Tuple[float, float]]:
        """The size of the plate a part taught by its outline is (mm); None: no plate, or not known. REF: what was
        taught: only where that is a whole plate is one looked for."""
        if ref is not None and ref.get("plate"):
            return float(ref["plate"][0]), float(ref["plate"][1])
        w, hh = (float((t or {}).get(k) or 0.0) for k in ("plate_width_mm", "plate_height_mm"))
        if w <= 0 or hh <= 0 or ref is not None and abs(ref["area_mm2"] / (w * hh) - 1) > PLATE_LIKE:
            return None
        return w, hh

    def _outline_of(self, off, empty, h, size: Optional[Tuple[float, float]], quiet: bool = False) -> Dict:
        """The part's outline against the empty field; of a plate of a known SIZE all of it, also where it mirrors
        the lamps and looks like what it lies on. QUIET: a look without a button, not a line in a running action's log."""
        V, field = self._vision(), (self.portal.field_width_mm, self.portal.field_height_mm)
        part = problem = None
        try:
            part = V.part_outline(off, empty, h, field)
        except V.VisionError as e:   # so much light changed that no part is told apart: the edges are still there
            if size is None or self.fixed or e.code != "light_changed":
                raise
            problem = e
        if size is None or self.fixed:
            return part
        seen: List[Dict] = []
        whole = V.whole_plate(part, off, empty, h, size, field, seen=seen)
        if seen and not quiet:
            self._log_seen("by its edges", seen, [whole] if whole else [])
        if whole is not None:
            if part is not None and "edges" in whole and not quiet:
                self._log("what differs from the empty field is %s mm² at %s mm%s, not the plate's outline: its four edges "
                          "taken, %d%% clear", _f(part["area_mm2"], 0), _xy(part["cx"], part["cy"]),
                          ", cut off by the picture's edge" if part["clipped"] else "", round(whole["edges"] * 100))
            return whole
        if part is None:
            raise problem
        return part

    def _find_part(self, look: Dict, field: Tuple[float, float]) -> Dict:
        V = self._vision()
        t, off, h, target, shape = look["t"], look["off"], look["h"], look["target"], look["shape"]
        try:
            if shape:
                empty, whose = self._empty_picture(t["name"], off)
                self._picture("empty", empty)
                if target["kind"] == "handle":
                    (part, g), taught = self._handle_in(look, empty, field), target.get("hole")
                    self._found(off, h, part=part["points"])
                    hole = g["hole"] = self._same_hole(g["holes"], taught) if taught else g["hole"]
                    self._log_handle(whose, part, g)
                    self._tell(area_share=None, **self._part_values(part, whose))
                    if taught and g["holes"] and not hole:
                        self._log("none of the holes seen is the taught one (%s mm, %s mm to the side): placed from the "
                                  "handle's end; seen: %s", _f(taught["d"], 1), _f(taught["across"], 1),
                                  json.dumps(g["holes"], sort_keys=True))
                    shift = taught["from_end"] - hole["from_end"] if hole and taught else 0.0
                    if abs(shift) <= HOLE_SAME_MM:   # the end is measured better than the small hole
                        shift = 0.0
                    fx, fy = V.rotate(look["f"][0] + shift, look["f"][1], g["angle"])
                    look.update(part=part, lay={"angle": g["angle"], "rms_mm": 0.0, "turn_unsure": False}, handle=g,
                                want=(g["x"] + fx, g["y"] + fy), want_angle=g["angle"] + target["a"])
                    return look
                part = self._outline_of(off, empty, h, self._plate_size(t, target["ref"]))
                self._found(off, h, part=part["points"])
                if target["ref"].get("plate") and not part.get("plate") and not self.fixed:
                    out = PortalError(409, "camera: the plate of %g x %g mm is not made out whole: is it the right part, all "
                                           "of it in the picture and nothing lying on it?" % tuple(target["ref"]["plate"]))
                    out.code, out.look = "other_part", dict(look, part=part)
                    raise out
                lay = self._way_round(target["ref"], part, V.lay_over(target["ref"], part), off, h)
                grown = part["area_mm2"] / max(target["ref"]["area_mm2"], 1e-6)
                self._tell(fit_mm=lay["rms_mm"], area_share=grown, turned=lay["angle"], shifted=[lay["tx"], lay["ty"]],
                           turn_unsure=lay["turn_unsure"], **self._part_values(part, whose))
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
                    other = PortalError(409, "camera: what lies in the field does not look like the part taught for "
                                             "template %s (outlines %.1f mm apart, %d %% of its area): is it the right "
                                             "part, the same side up, and the head at focus height?"
                                        % (t["name"], lay["rms_mm"], round(grown * 100)))
                    other.code, other.look = "other_part", dict(look, part=part)
                    raise other
                if lay.get("way") == "unclear":
                    unclear = PortalError(409, "camera: the hole, mark or corner that tells which way round the part lies is not "
                                               "clearly seen: move or turn the part a little")
                    unclear.code, unclear.look = "way_unclear", dict(look, part=part)
                    raise unclear
                fx, fy = V.rotate(look["f"][0], look["f"][1], lay["angle"])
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
                # The patch says where the plate is, its four edges say it exactly: the patch has the shadow beside the
                # plate in it, and which of the two was asked must not depend on how well the size entered fits.
                seen, rough = [], plates
                plates = [V.edges_at(off, h, size, p, seen) or p for p in rough]
                if rough:
                    self._log_seen("by its edges, near the patch", seen, [p for p in plates if "edges" in p])
                if plates and "edges" in plates[0]:
                    self._log("the edges put the plate %s mm and %s° from the middle of its patch",
                              _f(math.hypot(plates[0]["cx"] - rough[0]["cx"], plates[0]["cy"] - rough[0]["cy"])),
                              _f(abs((plates[0]["angle"] - rough[0]["angle"] + 90.0) % 180.0 - 90.0)))
                elif plates and not self.fixed and plates[0]["error"] > PLATE_DOUBT:
                    # Not clear there, and not quite its size: a shadow or glare across it may have cut a piece off, and its middle
                    # would be wrong by half of that. Its edges tell, if they are seen there.
                    seen, near = [], plates[0]
                    fitted = [p for p in V.fit_plates(off, h, size, field, seen=seen)
                              if math.hypot(p["cx"] - near["cx"], p["cy"] - near["cy"]) <= V.PLATE_SIZE_TOL * max(size)]
                    self._log_seen("not quite its size: by its edges", seen, fitted)
                    plates = fitted or plates
                if not plates and empty is not None and not self.fixed:
                    # Bare metal on bare metal under the lamps: no whole patch, but its four edges. Only with the
                    # empty field: without it a gap between the table's slots can look like the plate.
                    seen = []
                    plates = V.fit_plates(off, h, size, field, empty=empty[0], seen=seen)
                    self._log_seen("by its edges", seen, plates)
                if not plates:
                    raise V.VisionError("no_plate", "no part of %g x %g mm is seen in the field" % size)
                self._found(off, h, part=plates[0]["corners"])
                look.update(plates=plates, size=size)
        except V.VisionError as e:
            out = self._refusal(e)
            out.look = look
            raise out
        return look

    def _way_round(self, ref: Dict, part: Dict, lay: Dict, off, h) -> Dict:
        """LAY (from lay_over) of a part whose outline looks the same turned, by the spot taught with it. "way":
        "spot" (it says how the part lies), "unclear" (it does not show in one turn only), "any" (the part taught
        has nothing that tells: every turn is as good), "old" (taught before 0.8.47: not known whether it has)."""
        if not lay["turn_unsure"]:
            return lay
        spot = ref.get("spot")
        if spot is None:
            return dict(lay, way="old" if "spot" not in ref else "unclear" if ref.get("one_way") else "any")
        way, shows = self._vision().way_round(off, h, spot, lay["ways"])
        self._log("which way round: the taught spot (%s mm) shows %s", _xy(spot["x"], spot["y"]), ", ".join(
            "%d%% at %s°" % (round(s * 100), _f(w["angle"], 0)) for s, w in zip(shows, lay["ways"])))
        return dict(lay, way="unclear") if way is None else dict(lay, way="spot", turn_unsure=False, **way)

    def _spot_of(self, part: Dict, off, h) -> Dict:
        """What tells which way round a part lies, to be kept with its outline: "spot" (None: nothing seen), and
        "one_way" when the outline itself tells (a corner cut off)."""
        V = self._vision()
        turned = V.turned_over(part)
        if turned["round"]:
            return {"spot": None}
        if turned["rms_mm"] > ONE_WAY_CLEAR_MM or turned["corner_mm"] > ONE_CORNER_MM:
            self._log("turned by 180° the outline is %s mm off at its worst place: it tells which way round the part lies",
                      _f(turned["corner_mm"], 1))
            return {"spot": None, "one_way": True}
        spot = V.find_spot(off, h, part, V.turns_of(part))
        self._log("which way round: %s", "nothing on the part tells, every turn is as good" if spot is None else
                  "a spot at %s mm tells, %s clear" % (_xy(spot["x"], spot["y"]), _f(spot["size"], 0)))
        return {"spot": spot and {k: [round(x, 3) for x in v] if k == "way" else round(v, 3) for k, v in spot.items()}}

    def _handle_in(self, look: Dict, empty, field: Tuple[float, float]) -> Tuple[Dict, Dict]:
        """The part and its handle. When what is new in the picture is not one part with a handle like the
        taught one, an arm may be in it: then the handle is looked for by itself, by its width."""
        V, target, why = self._vision(), look["target"], None
        try:
            part = V.part_outline(look["off"], empty, look["h"], field)
            g = V.handle_of(part)
            if abs(g["width"] - target["width_mm"]) <= HANDLE_LIKE * target["width_mm"]:
                return part, g
        except V.VisionError as e:
            why = e
        length = (target.get("reach") or 0.0) - target["disc_mm"] / 2
        try:
            g2 = V.handle_like(look["off"], empty, look["h"], field, target["width_mm"],
                               max(length, 1.5 * target["width_mm"]), target["disc_mm"])
            if target.get("hole") and not self._same_hole(g2["holes"], target["hole"]):
                raise V.VisionError("no_handle", "the strip found has not the taught bore hole")
        except V.VisionError as e:
            self._log("the handle by itself, %s mm wide: %s %s", _f(target["width_mm"], 1), e, json.dumps(e.detail or {}))
            if why is not None:
                raise why
            return part, g
        self._log("the part is not seen by itself (%s): its handle found by the table's grain around it",
                  why if why is not None else "a strip %s mm wide" % _f(g["width"], 1))
        return g2.pop("part"), g2

    @staticmethod
    def _part_values(part: Dict, whose: str) -> Dict:
        return {"part_at": [part["cx"], part["cy"]], "area_mm2": part["area_mm2"], "points": len(part["points"]),
                "clipped": part["clipped"], "pieces": part.get("pieces", 1), "empty": whose}

    def _log_handle(self, whose: str, part: Dict, g: Dict) -> None:
        self._tell(handle={k: g[k] for k in ("width", "length", "disc_mm", "angle", "x", "y", "hole")})
        self._log("part against the %s empty field: at %s mm, %s mm²; handle %s x %s mm on a disc of %s mm, end at %s mm, "
                  "direction %s°, %s", whose, _xy(part["cx"], part["cy"]), _f(part["area_mm2"], 0), _f(g["length"], 1),
                  _f(g["width"], 1), _f(g["disc_mm"], 1), _xy(g["x"], g["y"]), _f(g["angle"]),
                  "bore hole %s mm, %s mm from the end" % (_f(g["hole"]["d"], 1), _f(g["hole"]["from_end"], 1))
                  if g["hole"] else "no bore hole")

    def _log_seen(self, how: str, seen: List[Dict], plates: List[Dict]) -> None:
        """The plate search's candidates in the log: the taken ones and the near misses, best first."""
        near = sorted(seen, key=lambda c: (c["rejected"] is not None, c["error"]))[:SEEN_LOGGED]
        self._tell(found_how=how if plates else None, candidates=[dict({k: c[k] for k in (
            "cx", "cy", "long_mm", "short_mm", "scale", "error", "fill", "rejected")}, how=how) for c in near])
        self._log("plate search %s: %d plate(s) found among %d shape(s) of at least half its area%s", how, len(plates),
                  len(seen), "".join(" | %s at %s mm: %s x %s mm, scale %s, sides off by %d%%, filled %d%% (%s mask)"
                                     % ("TAKEN" if c["rejected"] is None else "rejected (%s)" % c["rejected"],
                                        _xy(c["cx"], c["cy"], 1), _f(c["long_mm"], 1), _f(c["short_mm"], 1),
                                        _f(c["scale"], 3), round(c["error"] * 100), round(c["fill"] * 100), c["mask"])
                                     for c in near))

    def _prepare_clear(self, st: Dict) -> Dict:
        """_prepare, once more while what is seen may be an arm in the picture: the button is often
        pressed right beside the part."""
        while True:
            try:
                return self._prepare(st)
            except PortalError as e:
                if getattr(e, "code", None) not in HANDS_CODES or time.monotonic() >= self._hands_until:
                    raise self._named(e)
                self._log("%s: an arm in the picture? Looking again", e.code)
            time.sleep(0.3)

    def _frame_wanted(self, st: Dict, t: Dict) -> Optional[Tuple[float, float]]:
        """The loaded layout's frame, mm along its x and y. None: not known, or several plates."""
        if len(st["job"].get("slots") or []) > 1:
            return None
        box = self.portal.loaded_box(st, t)
        return (box[2] - box[0], box[3] - box[1]) if box and box[2] > box[0] and box[3] > box[1] else None

    def _frame_in(self, st: Dict, t: Dict, on: List, off, h) -> Tuple[Dict, bool]:
        """The red frame in the pictures ON, and whether it is the loaded layout's: as large and turned as
        the laser was told. Where reflections lit up as well it is looked for among them."""
        V = self._vision()
        o, size = V.find_outline(on, off, h), self._frame_wanted(st, t)
        if size is None:
            return o, True
        told = st["job"]["align"].get("angle") or 0.0

        def like(f):
            return (abs(V.outline_angle(f, told) - told) <= V.FRAME_TURN_DEG and all(
                abs(f[k] - w) <= FRAME_LIKE_MM + FRAME_LIKE_SHARE * w for k, w in zip(("long", "short"), sorted(size, reverse=True))))

        f = V.fit_frame(on, off, h, size, told)
        f = f if f and like(f) else None
        if like(o):   # its four lines tell the place better than the rectangle round everything lit: one speck moves that
            return (f if f and f["fitted"] == 4 else o), True
        if f:
            self._log("what lit up measures %s x %s mm, the layout %s x %s mm: reflections; the frame found among them by %d of "
                      "its sides", _f(o["long"]), _f(o["short"]), _f(size[0], 1), _f(size[1], 1), f["fitted"])
            return f, True
        return o, False

    def _same_frame(self, o: Dict, before: Optional[Dict]) -> bool:
        """The same size twice is the frame, whatever was expected; but not what is larger than the field."""
        most = math.hypot(self.portal.field_width_mm, self.portal.field_height_mm)
        return bool(before) and o["long"] <= most and max(abs(o[k] - before[k]) for k in ("long", "short", "cx", "cy")) < 1.0 \
            and abs((o["angle"] - before["angle"] + 90.0) % 180.0 - 90.0) < 2.0

    def _half_drawn(self, st: Dict, t: Dict, o: Dict) -> bool:
        """Of the loaded layout's size, but not measured by its four lines: the picture may show the laser on its way
        there, and the rectangle round everything lit has the glow beside the lines in it. Worth another picture."""
        if o.get("fitted") == 4 or self._frame_wanted(st, t) is None:
            return False
        self._log("the frame's four lines are not all made out: another picture")
        return True

    def _no_frame(self, st: Dict, t: Dict, o: Dict) -> PortalError:
        size = self._frame_wanted(st, t) or (0.0, 0.0)
        return PortalError(409, "camera: the red frame is not made out: %.0f x %.0f mm lit up, the layout is %.0f x %.0f mm "
                                "(reflections on bare metal?)" % (o["long"], o["short"], max(size), min(size)))

    def _frame_seen(self, st: Dict, look: Dict) -> Dict:
        """The red frame in the picture. An arm that moved between the two pictures looks like red light
        too: then both are taken again. What never looks like the frame is refused, not measured."""
        V, before, knocks, looks = self._vision(), None, 0, 0
        while True:
            late = time.monotonic() >= self._hands_until
            try:
                on = self._on_frames(look["off"])
                if knocks < KNOCKS_MAX and self._knocked(look, on):
                    knocks += 1
                    look.update(self._looked_again(st, look))
                    continue
                looks += 1
                o, sure = self._frame_in(st, look["t"], on, look["off"], look["h"])
                self._found(look["off"], look["h"], frame=o["corners"])
                # Once seen as large as the layout, it is that large in the next pictures too: a reflection that
                # stays the same is not the frame.
                if sure and looks == 1 and self._half_drawn(st, look["t"], o):
                    continue
                if sure or not look.get("frame_sure") and self._same_frame(o, before):
                    look["frame_sure"] = sure
                    return o
                if late and looks >= FRAME_LOOKS:
                    raise self._no_frame(st, look["t"], o)
                before = o
                self._log("a frame of %s x %s mm at %s° is not the layout's: an arm in the picture, or reflections? Looking again",
                          _f(o["long"]), _f(o["short"]), _f(o["angle"]))
            except V.VisionError as e:
                if late or e.code not in HANDS_CODES:
                    raise
                self._log("%s: an arm in the picture? Looking again", e.code)
            time.sleep(0.3)
            look.update(self._looked_again(st, look))   # the part may have been moved as well

    def _frame_to_teach(self, st: Dict, t: Dict, off, h) -> Dict:
        """The red frame for teaching: what is kept decides every alignment after it."""
        before = None
        for i in range(FRAME_LOOKS):
            o, sure = self._frame_in(st, t, self._on_frames(off), off, h)
            self._found(off, h, frame=o["corners"])
            if sure and i == 0 and self._half_drawn(st, t, o):
                continue
            if sure or self._same_frame(o, before):
                return o
            before = o
            self._log("a frame of %s x %s mm at %s° is not the layout's: looking again", _f(o["long"]), _f(o["short"]), _f(o["angle"]))
        raise self._no_frame(st, t, o)

    def _whole_part(self, part: Dict, outline: Dict, a: float) -> None:
        """Refuse to teach a part of which only some was seen: the frame, put on it by hand, then reaches past it."""
        import numpy as np

        if part["clipped"]:
            return
        V = self._vision()
        p, f = (np.array([V.rotate(float(x), float(y), -a) for x, y in pts]) for pts in (part["points"], outline["corners"]))
        past = float(max((p.min(axis=0) - f.min(axis=0)).max(), (f.max(axis=0) - p.max(axis=0)).max()))
        self._log("the frame reaches %s mm past the part's outline (limit %s)", _f(past, 1), _f(PART_SHORT_MM, 0))
        if past > PART_SHORT_MM:
            raise PortalError(409, "camera: only some of the part is made out (the frame reaches %.0f mm past what is seen of "
                                   "it): take the empty field again, or put paper under the part; for a plate, enter its size in "
                                   "the template (step 4)" % past)

    def _looked_again(self, st: Dict, look: Dict) -> Dict:
        return {**self._prepare_clear(st), **{k: look[k] for k in ("scale", "scale_learned", "scale_step") if look.get("scale_learned")},
                "frame_sure": look.get("frame_sure")}

    def _knocked(self, look: Dict, on: List) -> bool:
        """Whether the camera moved between the picture of the part and those of the red light: then the one
        says nothing about the other. Only what would show in the result counts."""
        if not self.fixed or not on:
            return False
        V = self._vision()
        most = max(KNOCK_PX, self.tol_mm / 2 / V.mm_per_px(look["h"]))
        for f in (on[0], on[-1]):
            s = V.picture_shift(look["off"], f)
            if s["sure"] and s["px"] > most:
                self._log("the camera moved by %s px during the measurement: looking again", _f(s["px"]))
                self._red_due = True
                return True
        return False

    def _see_outline(self, st: Dict, look: Dict) -> Dict:
        """Red light on: where the frame is, and how far from where it belongs.

        A surface lying higher than the plane the camera was calibrated on looks larger to a fixed
        camera: what it sees is LOOK["scale"] times the real millimetres. The correction and how far
        off the frame is are given in real millimetres (the laser's)."""
        V = self._vision()
        a = st["job"]["align"]
        r = lambda v: round(float(v), 3)  # noqa: E731
        try:
            outline = self._frame_seen(st, look)
            h = look["h"]   # only now: the pictures may have been taken again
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
        ok = bool(c["off"]["mm"] <= self.tol_mm and c["off"]["deg"] <= self.tol_deg)   # not numpy's: it is sent as JSON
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
        self._found(look["off"], h, part=pts, target=want)
        g = look.get("handle")
        if g:   # taught on a larger part, the frame may not fit this one
            on = [V.rotate(x - g["x"], y - g["y"], -g["angle"]) for x, y in want]
            over = max(max(x for x, _y in on), max(abs(y) for _x, y in on) - g["width"] / 2)
            if over > HANDLE_ROOM_MM:
                raise PortalError(409, "camera: the layout does not fit on this part's handle (%.1f mm wide): it would "
                                       "stick out by %.1f mm" % (g["width"], over))
        m = {"at": time.time(), "job_id": st["job"]["job_id"], "mode": "shape" if look["shape"] else "plate",
                "plate": seen, "focus": look["focus"], "handle": None if not g else {
                    "hole": g["hole"] and round(g["hole"]["d"], 1),
                    **{n: round(g[n], 1) for n in ("width", "length", "disc_mm")}},
                "outline": {"cx": r(outline["cx"]), "cy": r(outline["cy"]), "angle": r(c["outline_angle"]),
                            "long": r(outline["long"]), "short": r(outline["short"])},
                "correction": {"dx": r(c["dx"]), "dy": r(c["dy"]), "angle": r(c["angle"])},
                "off": {"mm": r(c["off"]["mm"]), "deg": r(c["off"]["deg"])}, "scale": round(k, 3),
                "mount": self.mount, "position": self.position if self.fixed else None, "ok": ok,
                "align": {k: r(a.get(k, 0.0)) for k in ("dx", "dy", "angle")}, "taught": look["target"] is not None,
                "px": {"plate": V.to_px(h, pts).round(1).tolist(),
                       "outline": V.to_px(h, outline["corners"]).round(1).tolist(),
                       "target": V.to_px(h, want).round(1).tolist()}}
        trace = (self._act or {}).get("trace")
        if trace:
            trace["looks"].append({
                "pictures": {n: trace["latest"].get(n) for n in ("off", "on")}, "align": m["align"], "mode": m["mode"],
                "frame_wanted": self._frame_wanted(st, look["t"]),
                "frame": {**{n: r(outline[n]) for n in ("cx", "cy", "long", "short", "angle")},
                          **{n: int(outline[n]) for n in ("fitted", "pixels", "peak") if n in outline}},
                "part": seen, "belongs": {"dx": r(shown["dx"]), "dy": r(shown["dy"]), "angle": r(shown["angle"])},
                "correction": m["correction"], "off_by": m["off"], "scale": m["scale"], "ok": ok})
        if self._act is not None:
            wanted = None if not look["shape"] else self._frame_wanted(st, look["t"])
            self._tell(frame_wanted=wanted, lit_px=outline["pixels"], measured={
                k: m[k] for k in ("job_id", "plate", "outline", "correction", "off", "scale", "align", "ok")})
            if "first_off" not in self._act["values"]:
                self._tell(first_off=m["off"])
        return m

    def measure(self) -> Dict:
        lock = self._exclusive()
        try:
            with self._action("measure"):
                self._hands_until = time.monotonic() + self._hands_wait_s
                return self._measure_body()
        finally:
            self._hands_until = 0.0
            lock.release()

    def _measure_body(self):
        st = self._loaded()
        try:
            look = self._prepare_clear(st)
            m = self._see_outline(st, look)
            m.update(template=look["t"]["name"], recognised=self._recognised(look))
            m["recognised_part"] = self._part_of(m["recognised"])
            self._tell(recognised=m["recognised_part"] or m["recognised"])
            if not m["ok"]:
                self._tell(only_measured=True)   # nothing was to be moved: the frame beside its place is no failure
            self.last = m
            self._remember(st, look)
        finally:
            self._restore_red(st)
        return self.last

    # -- the placement preview: the layout drawn where it will be marked --------------------

    def placement(self, picture: bool = True) -> Dict:
        """The loaded job's layout where the laser will mark it, in pixels of the camera's picture now:
        each text with its value, lines, the frame. PICTURE: with the piece of the picture around it.
        Moves nothing, switches nothing, and may run while the laser marks.

        Drawn from the job's alignment and the calibration. While the last measurement still holds (same
        job, same alignment) it is laid where the red light was seen, which also counts a part that lies
        higher than the calibrated plane; "checked" then says how far off that was."""
        V = self._vision()
        st = self._loaded(marking=True)
        t = self._template(st)
        shapes = self.portal.loaded_shapes(st, t)
        if shapes is None:
            raise PortalError(409, "camera: the sizes of template %s's objects are not known (Templates: read the "
                                   "fields again)" % t["name"])
        try:
            frame = self.camera.frame()[1]
        except CameraError as e:
            raise PortalError(503, "camera: %s" % e)
        h, a, job = self._h(frame, fresh=False), st["job"]["align"], st["job"]
        cx, cy, turn = a.get("cx") or 0.0, a.get("cy") or 0.0, a.get("angle") or 0.0

        def laid(pts, slot):
            """Template mm -> field mm, as the laser does it: turned about the job's centre, then shifted."""
            out = [V.rotate(x - cx, y - cy, turn) for x, y in pts]
            return [[x + cx + (a.get("dx") or 0.0) + slot["dx"], y + cy + (a.get("dy") or 0.0) + slot["dy"]] for x, y in out]

        b, slots = shapes["box"], shapes["slots"]
        xs, ys = [sl["dx"] for sl in slots], [sl["dy"] for sl in slots]
        whole = laid([(b[0] + min(xs), b[3] + max(ys)), (b[2] + max(xs), b[3] + max(ys)),
                      (b[2] + max(xs), b[1] + min(ys)), (b[0] + min(xs), b[1] + min(ys))], {"dx": 0.0, "dy": 0.0})
        m = self._still_there(st, frame, h)
        if not m or m["job_id"] != job["job_id"] or any(abs(m["align"][k] - (a.get(k) or 0.0)) > 0.002
                                                        for k in ("dx", "dy", "angle")):
            m = None
        onto = V.similarity(whole, V.to_mm(h, m["px"]["outline"])) if m else None
        px = lambda pts: V.to_px(h, onto(pts) if onto else pts)  # noqa: E731
        ints = lambda pts: pts.round(1).tolist()  # noqa: E731
        out = []
        for sl in slots:
            texts = []
            for x in sl["texts"]:
                x0, y0, x1, y1 = x["box"]
                # Corners as the text reads: its top left first, then clockwise.
                q = [(x0, y1), (x1, y1), (x1, y0), (x0, y0)]
                n = {0: 0, 270: 1, 180: 2, 90: 3}[x["turn"]]
                texts.append({"q": ints(px(laid(q[n:] + q[:n], sl))), "v": x["value"], "turn_known": x["turn_known"]})
            out.append({"texts": texts, "lines": [ints(px(laid(c, sl))) for c in sl["lines"]],
                        "boxes": [ints(px(laid([(c[0], c[3]), (c[2], c[3]), (c[2], c[1]), (c[0], c[1])], sl)))
                                  for c in sl["boxes"]]})
        edge = px(whole)
        res = {"at": time.time(), "job_id": job["job_id"], "align": {k: a.get(k) or 0.0 for k in ("dx", "dy", "angle")},
               "size": [int(frame.shape[1]), int(frame.shape[0])], "frame": ints(edge), "slots": out,
               "checked": None if m is None else {"mm": m["off"]["mm"], "deg": m["off"]["deg"], "ok": m["ok"]},
               "part": m["px"]["plate"] if m else None, "over_mm": None,
               "template": t["name"], "recognised": m.get("recognised") if m else None, "found": None, "look": None}
        if m and not m["plate"].get("clipped"):
            res["over_mm"] = round(V.sticks_out(V.to_mm(h, edge), V.to_mm(h, m["px"]["plate"])), 2)
        if m is None:   # nothing measured yet: where the part goes for this layout
            res["guide"] = [ints(V.to_px(h, line)) for line in self._guide(st, t, shapes["box"], laid)]
            found = self._watched(st, t, frame) if picture else None
            if found:
                res.update(found=found["px"], recognised=found["recognised"], look=found["no"])
        res["recognised_part"] = self._part_of(res["recognised"])
        if picture:
            import numpy as np

            around = np.concatenate([edge] + [np.array(g) for g in (res.get("guide") or []) + [res["found"] or edge]])
            res.update(self._piece(frame, np.clip(around, 0, (frame.shape[1], frame.shape[0])),
                                   PLACE_FOUND if res["found"] else PLACE_AROUND))
        return res

    def _small(self, frame):
        """A picture for comparing: small, smooth, and only its green: the red light hardly shows there."""
        import cv2

        g = frame[:, :, 1] if frame.ndim == 3 else frame
        k = max(1, g.shape[1] // 320)
        return cv2.GaussianBlur(cv2.resize(g, (g.shape[1] // k, g.shape[0] // k), interpolation=cv2.INTER_AREA), (5, 5), 0)

    def _remember(self, st: Dict, look: Dict) -> None:
        """What the measurement kept in LAST was made of: the loading, the part as it lay, and pixel -> mm."""
        self._seen = (self.last, st["job"].get("loaded_at"), self._small(look["off"]), look["h"])

    def _still_there(self, st: Dict, frame, h) -> Optional[Dict]:
        """LAST, its pixels as the camera sees them now (H: pixel -> mm of FRAME), while it still says
        something about what lies there: the job was not loaded again since, and the picture round the part
        is the same. None in doubt: then the place is only computed."""
        import cv2
        import numpy as np

        if self.last is None or self._seen is None or self._seen[0] is not self.last:
            return None
        last, loaded, was, then = self._seen
        now = self._small(frame)
        if loaded != st["job"].get("loaded_at") or now.shape != was.shape:
            return None
        k = frame.shape[1] / now.shape[1]
        V = self._vision()
        moved = np.linalg.inv(h) @ then   # the camera was knocked since: pixels then -> pixels now
        if V.moved_px(moved, frame) > 0.5:
            last = {**last, "px": {n: V.to_mm(moved, q).round(1).tolist() if q else q for n, q in last["px"].items()}}
            s = np.diag([k, k, 1.0])
            was = cv2.warpPerspective(was, np.linalg.inv(s) @ moved @ s, (was.shape[1], was.shape[0]), borderMode=cv2.BORDER_REPLICATE)
        p = np.round(np.array(last["px"]["plate"] or last["px"]["outline"], dtype=np.float64) / k).astype(np.int32)
        area, line = np.zeros(now.shape, np.uint8), np.zeros(now.shape, np.uint8)
        cv2.fillPoly(area, [p], 1)
        cv2.polylines(line, [p], True, 1, 7)
        grown = cv2.dilate(area, np.ones((25, 25), np.uint8))
        band, inside, ring = line > 0, (area > 0) & (line == 0), (grown > 0) & (area == 0) & (line == 0)
        if not band.any() or not inside.any() or not ring.any():
            return None
        a, b = now.astype(np.float32), was.astype(np.float32)
        # All of it lighter or darker by the same factor: the exposure.
        d = a / max(1.0, float(np.median(a[ring]))) * float(np.median(b[ring])) - b
        least = max(SEEN_GREY, SEEN_PART * abs(float(np.median(b[inside])) - float(np.median(b[ring]))))
        return last if float((np.abs(d)[band] > least).mean()) <= SEEN_SHARE else None

    def _watched(self, st: Dict, t: Dict, frame) -> Optional[Dict]:
        """The part that lies there now, looked for without a button once the picture is still:
        {"px": its outline, "recognised": the template it was taught for, "no": another number once another
        part, or the same elsewhere, lies there; a change of the light alone keeps it}.
        None: nothing found, something moves, or the red light is on (it would be taken for a part).
        Looked for once per picture; moves nothing, switches nothing, and never waits for an action."""
        if st.get("state") != S.LOADED or self._busy.locked() or not self._watching.acquire(blocking=False):
            return None
        try:
            import numpy as np

            now, at, w = self._small(frame), time.monotonic(), self._watch
            if w is None or w["t"] != t["id"] or w["was"].shape != now.shape:
                self._watch = {"t": t["id"], "was": now, "at": at, "looked": False, "found": None}
                return None
            if not self._same_view(now, w["was"]):
                w.update(was=now, at=at, looked=False, found=None)
                return None
            if not w["looked"]:
                # Asked after the picture was taken: the red light was not switched on in between.
                if at - w["at"] < WATCH_STILL_S or self._agent(self.portal.agent.status).get("state") != S.LOADED:
                    return None
                w.update(looked=True, found=self._look_for(t, frame))
                if w["found"]:
                    was, mid = self._watch_last, np.mean(w["found"]["px"], axis=0)
                    stays = was and was[1] == w["found"]["recognised"] and np.abs(mid - was[0]).max() < frame.shape[1] * WATCH_STAYS
                    w["found"]["no"] = was[2] if stays else next(self._looks)
                    self._watch_last = (mid, w["found"]["recognised"], w["found"]["no"])
                    log.info("camera: a part lies still, seen without a button: %s (%.2f s)", "not one that was taught"
                             if w["found"]["recognised"] is None else "the part of template %s" % w["found"]["recognised"],
                             time.monotonic() - at)
            return w["found"]
        finally:
            self._watching.release()

    def _look_for(self, t: Dict, frame) -> Optional[Dict]:
        """One look for _watched: the plate of the template's size, else whatever differs from the empty field."""
        V, h, target = self._vision(), self._h(frame, fresh=False), self.target(t["name"])
        field = (self.portal.field_width_mm, self.portal.field_height_mm)
        empty = self._empty_or_none(t["name"], frame)
        if empty is None:
            return None
        taught = bool(target) and target.get("kind") in TAUGHT_PARTS

        def seen(part, own):
            pts = part["points"][::max(1, len(part["points"]) // 120)]
            return {"px": V.to_px(h, pts).round(1).tolist(), "recognised": self._whose(t["name"], own, part)}

        if taught and target["kind"] == "handle":   # its disc may be larger than the picture: the handle is enough
            try:
                part, g = self._handle_in({"target": target, "off": frame, "h": h}, empty[0], field)
                off, hole = abs(g["width"] - target["width_mm"]), target.get("hole")
                if off <= HANDLE_LIKE * target["width_mm"] and not (
                        part["clipped"] and hole and not self._same_hole(g["holes"], hole)):
                    return seen(part, {"template": t["name"], "kind": "handle", "off_mm": off, "fits": True})
            except V.VisionError:
                pass
        try:
            if not taught:
                if t.get("plate_width_mm") and t.get("plate_height_mm"):
                    scale = (1.0 / PLATE_SCALE_MAX, PLATE_SCALE_MAX) if self.fixed else (1.0, 1.0)
                    size = (float(t["plate_width_mm"]), float(t["plate_height_mm"]))
                    plates = V.find_plates(frame, h, size, field, empty=empty[0], scale=scale)
                    if not plates and not self.fixed:
                        plates = V.fit_plates(frame, h, size, field, empty=empty[0])
                    if plates:
                        return {"px": V.to_px(h, plates[0]["corners"]).round(1).tolist(), "recognised": None}
            part = self._outline_of(frame, empty[0], h, self._plate_size(t, target["ref"]) if taught and "ref" in target else None,
                                    quiet=True)
            if part["clipped"]:   # an arm, or a part that is not all in the picture
                return None
            return seen(part, self._compare(t["name"], target, part) if taught else None)
        except V.VisionError:
            return None

    def _guide(self, st: Dict, t: Dict, box: List[float], laid) -> List[List]:
        """The part's outline where it has to lie so that the layout, as it is aligned now, sits on it
        as taught: closed lines in field mm. Empty when the part is not known. LAID: template mm ->
        field mm of one plate (see placement)."""
        V = self._vision()
        slots, turn = st["job"].get("slots") or [], st["job"]["align"].get("angle") or 0.0
        target = self.target(t["name"])
        mid = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)

        def put(pts, x, y, deg):
            return [[x + p[0], y + p[1]] for p in (V.rotate(a, b, deg) for a, b in pts)]

        if target and target.get("kind") in TAUGHT_PARTS:
            if len(slots) != 1:
                return []
            try:
                f = self._frame_place(target, st, t)
            except PortalError:
                return []   # taught with another layout: where the part goes is not known
            deg = turn - float(target["a"])
            (cx, cy), (fx, fy) = laid([mid], slots[0])[0], V.rotate(f[0], f[1], deg)
            x, y = cx - fx, cy - fy      # the handle's end, or where the taught outline's origin comes to lie
            if target["kind"] == "shape":
                return [put(target["ref"]["points"], x, y, deg)]
            w, r = float(target["width_mm"]) / 2, float(target["disc_mm"]) / 2
            if not target.get("reach") or r <= w:   # taught before 0.8.29: the handle's end only
                return [put([(-3 * w, w), (0, w), (0, -w), (-3 * w, -w)], x, y, deg)]
            back, open_ = float(target["reach"]), math.degrees(math.asin(w / r))
            ring = [V.rotate(r, 0.0, open_ + k * (360 - 2 * open_) / 60) for k in range(61)]
            return [put([(0, -w), (0, w)] + [(px - back, py) for px, py in ring], x, y, deg)]
        if not t.get("plate_width_mm") or not t.get("plate_height_mm"):
            return []
        w, hh = float(t["plate_width_mm"]) / 2, float(t["plate_height_mm"]) / 2
        target = target or {"ox": 0.0, "oy": 0.0, "angle": 0.0}
        deg, out = turn - float(target["angle"]), []
        for sl in slots:
            (cx, cy), (ox, oy) = laid([mid], sl)[0], V.rotate(float(target["ox"]), float(target["oy"]), deg)
            out.append(put([(-w, -hh), (w, -hh), (w, hh), (-w, hh)], cx - ox, cy - oy, deg))
        return out

    @staticmethod
    def _piece(frame, edge, times: float = PLACE_AROUND) -> Dict:
        """The picture around the layout as a JPEG, and which piece of the picture it is."""
        import cv2

        hh, ww = frame.shape[:2]
        low, high = edge.min(axis=0), edge.max(axis=0)
        mid = (low + high) / 2
        w = max(high[0] - low[0], (high[1] - low[1]) * 4 / 3) * times
        w = min(max(w, 160.0), float(ww), hh * 4 / 3)
        size = (w, w * 3 / 4)
        x, y = (int(min(max(mid[i] - size[i] / 2, 0), (ww, hh)[i] - size[i])) for i in (0, 1))
        piece = frame[y:y + int(size[1]), x:x + int(size[0])]
        crop = [x, y, piece.shape[1], piece.shape[0]]
        if piece.shape[1] > PLACE_WIDTH:
            piece = cv2.resize(piece, (PLACE_WIDTH, round(piece.shape[0] * PLACE_WIDTH / piece.shape[1])),
                               interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", piece, [cv2.IMWRITE_JPEG_QUALITY, 82])
        return {"crop": crop, "jpg": base64.b64encode(buf.tobytes()).decode("ascii") if ok else None}

    # -- which taught part is it? ---------------------------------------------------------

    def recognise(self) -> Dict:
        """Which of the taught parts lies in the field, whatever job is loaded (none is needed): every
        template with a taught outline or handle is compared with the part's outline. Moves nothing.

        "template": the one it is, None when none fits or two fit alike ("unsure"); "matches": the
        best first. The order is the operator's to pick: many orders have the same part."""
        lock = self._exclusive()
        try:
            with self._action("recognise"):
                return self._recognise_body()
        finally:
            lock.release()

    def _recognise_body(self) -> Dict:
        V = self._vision()
        before = self._agent(self.portal.agent.status)
        taught = self._taught_parts()
        if not taught:
            raise PortalError(409, "camera: no part was taught yet (Templates > Part and camera)")
        try:
            off = self._off_frame()
        finally:
            self._restore_red(before)
        h = self._h(off)
        # A camera on the head has an empty field of its own for every template, a fixed one usually one for all.
        parts, problem, rows = {}, None, []
        for name, target in taught.items():
            bg = self._empty_record(name)[0]
            if bg is None:
                continue
            if bg["at"] not in parts:
                try:
                    parts[bg["at"]] = V.part_outline(off, self._fitted(self._unpack(bg["jpg"]), off, bg), h,
                                                     (self.portal.field_width_mm, self.portal.field_height_mm))
                except V.VisionError as e:
                    parts[bg["at"]], problem = None, e
            if parts[bg["at"]] is not None:
                self._found(off, h, part=parts[bg["at"]]["points"])
                rows.append(self._compare(name, target, parts[bg["at"]]))
        if not any(q["fits"] for q in rows) and not self.fixed:
            # A plate that mirrors the lamps is not seen whole: each taught plate by its edges.
            looked: Dict = {}
            for name, target in taught.items():
                size = self._plate_size(None, target["ref"]) if "ref" in target else None
                bg = self._empty_record(name)[0] if size else None
                if bg is None:
                    continue
                key = (bg["at"], size)
                if key not in looked:
                    try:
                        looked[key] = self._outline_of(off, self._fitted(self._unpack(bg["jpg"]), off, bg), h, size)
                    except V.VisionError:
                        looked[key] = None
                part = looked[key]
                if part is not None and part.get("plate"):
                    self._found(off, h, part=part["points"])
                    rows = [q for q in rows if q["template"] != name] + [self._compare(name, target, part)]
        if not rows:
            if problem is not None:
                raise self._refusal(problem)
            raise PortalError(409, "camera: no picture of the empty field yet (Templates > Part and camera, step 1)")
        out = self._best_match(rows)
        self._log("part compared with %d taught: %s", len(rows), json.dumps(out, sort_keys=True))
        self._about(out["template"], out["part"])
        self._tell(matches=out["matches"], unsure=out["unsure"], recognised=out["part"] or out["template"])
        try:
            loaded = self._template(before)["name"] if (before.get("job") or {}).get("template") else None
        except PortalError:   # not one of the portal's jobs
            loaded = None
        if loaded and loaded in out["templates"]:
            out["template"] = loaded
        return dict(out, at=time.time(), loaded=loaded)

    def _taught_parts(self) -> Dict[str, Dict]:
        """Every taught part, by the template that names it, with what was taught. A part type's part
        (taught once for all its templates) is there once: under its first template, with "templates"."""
        with self.portal.db.connect() as conn:
            names = [r["name"] for r in conn.execute("SELECT DISTINCT name FROM template WHERE active = 1 ORDER BY name")]
        out, seen = {}, {}
        for n in names:
            t = self.target(n)
            if not t or t.get("kind") not in TAUGHT_PARTS:
                continue
            pt = t.get("part")
            if pt and pt in seen:
                out[seen[pt]]["templates"].append(n)
                continue
            if pt:
                seen[pt] = n
            out[n] = dict(t, templates=[n])
        return out

    def _part_of(self, template_name: Optional[str]) -> Optional[str]:
        """The part type whose taught part a template's is; None for a part taught for the template alone."""
        t = self._get_real("target:" + template_name) if template_name else None
        return (t or {}).get("part") or None

    def _recognised(self, look: Dict) -> Optional[str]:
        """The template whose taught part was just found: the loaded one's, or another's that fits clearly
        better. None: a plate, or a handle unlike the taught one."""
        if not look["shape"]:
            return None
        name, target, g = look["t"]["name"], look["target"], look.get("handle")
        off = abs(g["width"] - target["width_mm"]) if g else look["lay"]["rms_mm"]
        own = {"template": name, "kind": target["kind"], "off_mm": off,
               "fits": not g or off <= HANDLE_LIKE * target["width_mm"]}
        is_ = self._whose(name, own, look["part"])
        pt = self._part_of(is_)
        self._log("recognised: %s", "none of the taught parts" if is_ is None
                  else "part %s" % pt if pt else "the part of template %s" % is_)
        return is_

    def _whose(self, name: str, own: Optional[Dict], part: Dict) -> Optional[str]:
        """The template whose taught part this is; None when none fits. NAME: the loaded job's template,
        OWN: how its own taught part compares (None: it has none). One part for several templates is
        usual: then the loaded one's is named."""
        fits = bool(own and own["fits"])
        mine = self._part_of(name)
        # A handle fits every size: a part taught by its outline is then no better an answer. With an arm over
        # the part only its handle was seen ("contour" missing): nothing to compare.
        rows = [self._compare(n, t, part) for n, t in self._taught_parts().items()
                if n != name and not (mine and t.get("part") == mine) and (not fits or t["kind"] == own["kind"])
                ] if "contour" in part else []
        rows += [own] if own else []
        return (self._best_match(rows)["template"] if rows else None) or (name if fits else None)

    def _named(self, e: PortalError) -> PortalError:
        """The refusal E; when another template's taught part lies there, one that says so."""
        look = getattr(e, "look", None)
        if look is None or getattr(e, "code", None) not in ("other_part", "no_handle", "no_plate"):
            return e
        V, name, part = self._vision(), look["t"]["name"], look.get("part")
        try:
            if part is None:
                empty = self._empty_or_none(name, look["off"])
                if empty is None:
                    return e
                part = V.part_outline(look["off"], empty[0], look["h"],
                                      (self.portal.field_width_mm, self.portal.field_height_mm))
            is_ = None if part["clipped"] else self._whose(name, None, part)   # cut off: maybe an arm
        except V.VisionError:
            return e
        if is_ is None:
            return e
        pt = self._part_of(is_)
        if pt and name in self._part_templates(pt):   # the loaded template is for this part, but has no place on it
            self._log("%s; it is part %s, for which template %s has no place yet", e.message, pt, name)
            out = PortalError(409, "camera: this is part %s, but template %s has no place on it yet: align the "
                                   "frame on it by hand and keep that position" % (pt, name))
        elif pt:
            self._log("%s; it is part %s", e.message, pt)
            out = PortalError(409, "camera: this is part %s (templates %s), but %s is loaded"
                              % (pt, ", ".join(self._part_templates(pt)), name))
        else:
            self._log("%s; it is the part of template %s", e.message, is_)
            out = PortalError(409, "camera: this is the part of template %s, but %s is loaded" % (is_, name))
        out.code = "other_part"
        return out

    def _compare(self, name: str, target: Dict, part: Dict) -> Dict:
        """How well the part seen agrees with one taught part. "off_mm": the outlines' distance, or for
        a handle (taught for every size) the difference in its width, which only ranks."""
        V = self._vision()
        who = {"template": name, "part": target.get("part") or None, "templates": target.get("templates") or [name]}
        if target["kind"] == "handle":
            try:
                g = V.handle_of(part)
            except V.VisionError:
                return dict(who, kind="handle", fits=False, off_mm=None)
            return dict(who, kind="handle", off_mm=round(abs(g["width"] - target["width_mm"]), 2),
                        fits=abs(g["width"] - target["width_mm"]) <= HANDLE_LIKE * target["width_mm"])
        lay = V.lay_over(target["ref"], part)
        grown = part["area_mm2"] / max(target["ref"]["area_mm2"], 1e-6)
        return dict(who, kind="shape", area=round(grown, 2), off_mm=round(lay["rms_mm"], 2),
                    fits=lay["rms_mm"] <= SHAPE_MAX_RMS_MM and SHAPE_AREA[0] <= grown <= SHAPE_AREA[1])

    @staticmethod
    def _best_match(rows: List[Dict]) -> Dict:
        """An outline that fits says more than a handle, which fits every size. "alike": by part type
        where the part was taught for one, else by template."""
        rows = sorted(rows, key=lambda r: (not r["fits"], r["kind"] != "shape", 1e9 if r["off_mm"] is None else r["off_mm"]))
        fits = [r for r in rows if r["fits"] and r["kind"] == rows[0]["kind"]]
        clearly = SHAPE_CLEARLY_MM if rows[0]["kind"] == "shape" else WIDTH_CLEARLY_MM
        unsure = len(fits) > 1 and fits[1]["off_mm"] - fits[0]["off_mm"] < clearly
        best = fits[0] if fits and not unsure else None
        return {"template": best and best["template"], "part": best and best.get("part"),
                "templates": best.get("templates") or [best["template"]] if best else [],
                "unsure": unsure, "matches": rows[:5],
                "alike": [r.get("part") or r["template"] for r in fits if r["off_mm"] - fits[0]["off_mm"] < clearly]
                if unsure else []}

    def _alike(self, template_name: str, part: Dict, part_type: Optional[str] = None) -> List[str]:
        """Other parts this newly taught part could be taken for (by part type, or by template)."""
        rows = [self._compare(n, t, part) for n, t in self._taught_parts().items()]
        best = self._best_match(rows) if rows else {"alike": []}
        return [n for n in best["alike"] if n not in (template_name, part_type)]

    def auto_align(self, user: Optional[Dict] = None) -> Dict:
        """Move the layout onto the part. Returns the last measurement with "steps" and "converged";
        the red light is left on."""
        lock = self._exclusive()
        try:
            with self._action("auto-align", by=_uname(user)):
                self._hands_until = time.monotonic() + self._hands_wait_s
                return self._auto_align_body(user)
        finally:
            self._hands_until, self._red_due = 0.0, False
            lock.release()

    # -- trying out what was taught ---------------------------------------------------------

    @staticmethod
    def _check_state(target: Dict) -> Dict:
        """Which places are to be tried for a taught part, and which were right: {"steps", "done"}."""
        steps = CHECK_STEPS["any" if target["kind"] == "handle" else target.get("turns") or "some"]
        done = [c["step"] for c in target.get("checks") or []]
        return {"steps": list(steps), "done": [s for s in steps if s in done]}

    @classmethod
    def _check_step(cls, target: Dict, pose: List[float]) -> Optional[str]:
        """The open step this place answers, the furthest one first. None: it lies about as before."""
        state, checks = cls._check_state(target), target.get("checks") or []
        left = [s for s in state["steps"] if s not in state["done"]]

        def apart(q):
            return ((pose[0] - q[0]) ** 2 + (pose[1] - q[1]) ** 2) ** 0.5, abs((pose[2] - q[2] + 180.0) % 360.0 - 180.0)

        if any(mm < CHECK_MOVED_MM and deg < CHECK_TURNED_DEG for mm, deg in (apart(c["pose"]) for c in checks)):
            return None
        ref = target.get("pose") or (checks[0]["pose"] if checks else None)
        if ref is None:   # taught before this was kept, or a supplied template: the first place tried is the start
            return left[0] if left else None
        mm, deg = apart(ref)
        fits = {"shift": mm >= CHECK_MOVED_MM, "again": mm >= CHECK_MOVED_MM and "shift" in state["done"],
                "turn": deg >= CHECK_TURNED_DEG,
                "round": deg >= CHECK_ROUND_DEG}
        return next((s for s in reversed(left) if fits[s]), None)

    def check_teaching(self, user: Optional[Dict] = None) -> Dict:
        """Align onto the taught part as it lies now, for the operator to say whether that is right
        (answer_check). The measurement, with "check": {"step": what this place answers or None,
        "steps", "done"}."""
        lock = self._exclusive()
        try:
            with self._action("teach-check", by=_uname(user)):
                self._trial = None
                t = self._template(self._loaded())
                target = self.target(t["name"])
                if not target or target.get("kind") not in TAUGHT_PARTS:
                    raise PortalError(409, "camera: no part is taught for template %s yet" % t["name"])
                self._hands_until = time.monotonic() + self._hands_wait_s
                m = self._auto_align_body(user)
                pose = [m["outline"][k] for k in ("cx", "cy", "angle")]
                step = self._check_step(target, pose) if m["ok"] else None
                self._trial = {"m": m, "pose": pose, "step": step, "template": t["name"], "taught": target.get("at")}
                self._log("frame at %s mm, %s°: %s", _xy(*pose[:2]), _f(pose[2]), step or "no new place")
                return dict(m, check=dict(self._check_state(target), step=step))
        finally:
            self._hands_until, self._red_due = 0.0, False
            lock.release()

    def answer_check(self, good: bool, user: Optional[Dict] = None) -> Dict:
        """The operator's answer to check_teaching: right is kept with the target; wrong forgets the
        places that were right, since the part has to be taught again."""
        lock = self._exclusive()
        try:
            with self._action("teach-check-answer", by=_uname(user), good=good):
                trial, self._trial = self._trial, None
                target = self.target(trial["template"]) if trial else None
                if not target or target.get("at") != trial["taught"]:
                    raise PortalError(409, "camera: align onto the part first")
                checks = []
                if good:
                    job = self._loaded()["job"]
                    if self.last is not trial["m"] or job["job_id"] != trial["m"]["job_id"] or any(
                            abs((job["align"].get(k) or 0.0) - trial["m"]["align"][k]) > 0.002 for k in ("dx", "dy", "angle")):
                        raise PortalError(409, "camera: the frame was moved since: align onto the part again")
                    if not trial["step"]:
                        raise PortalError(409, "camera: the part lies as before: put it down differently")
                    checks = (target.get("checks") or []) + [{"step": trial["step"], "pose": trial["pose"],
                                                              "off": trial["m"]["off"], "at": time.time(), "by": _uname(user)}]
                if checks != (target.get("checks") or []):
                    raw = self._get("target:" + trial["template"])   # the template's own record: not its part type's part
                    self._put("target:" + trial["template"], dict(raw, checks=checks), user,
                              note="tried out: right" if good else "tried out: wrong")
                return self.teaching(trial["template"])
        finally:
            lock.release()

    def _auto_align_body(self, user: Optional[Dict] = None):
        st = before = self._loaded()
        start = dict(st["job"]["align"])
        self._log("job %s, alignment before %s, tolerance %s mm / %s°, at most %d steps", st["job"]["job_id"],
                  {k: round(start.get(k, 0.0), 3) for k in ("dx", "dy", "angle")}, _f(self.tol_mm), _f(self.tol_deg),
                  self.max_steps)
        self._red_due = True
        try:
            look = self._prepare_clear(st)
            self._lap("find the part")
            steps, moved, best = 0, None, None
            near: List[Dict] = []   # where the readings near the part's place each put the frame (alignments)
            while True:
                m = self._see_outline(st, look)
                self._lap("measure the frame")
                if moved is not None:
                    self._learn_scale(look, moved, m)
                    if look.get("scale_learned"):   # the correction again, with what was just learned
                        m = self._rescaled(m, look["scale"])
                        self._log("again with scale %s: off %s mm / %s° -> %s; correction dx %s dy %s angle %s",
                                  _f(look["scale"], 3), _f(m["off"]["mm"], 3), _f(m["off"]["deg"], 3),
                                  "WITHIN" if m["ok"] else "not within", _f(m["correction"]["dx"], 3),
                                  _f(m["correction"]["dy"], 3), _f(m["correction"]["angle"], 3))
                a = st["job"]["align"]
                far = self._frame_off(m)
                if best is None or far < best[0]:
                    lines = ((self._act or {}).get("found") or {}).get("lines")
                    best = (far, m, {k: a.get(k, 0.0) for k in ("dx", "dy", "angle")}, dict(lines or {}))
                if m["ok"]:
                    break
                # Drawing the frame takes long: every reading of it near its place counts, not only the last. The
                # laser moves it exactly as told, so each reading says where the frame belongs, and their middle
                # says it better than any one of them.
                asked = self._asked(st, look, a, m["correction"])
                rest, scattered = None, False
                if far <= NEAR_MM:
                    near.append(asked)
                if len(near) >= 2:
                    ways = [self._from_to(st, look, a, n) for n in near]
                    rest = {k: sum(w[k] for w in ways) / len(ways) for k in ("dx", "dy", "angle")}
                    apart = (max(math.hypot(u["dx"] - v["dx"], u["dy"] - v["dy"]) for u in ways for v in ways),
                             max(abs(u["angle"] - v["angle"]) for u in ways for v in ways))
                    agree = apart[0] <= AGREE * self.tol_mm and apart[1] <= AGREE * self.tol_deg
                    left = (math.hypot(rest["dx"], rest["dy"]), abs(rest["angle"]))   # laser mm, as the corrections are
                    self._log("%d readings near its place: %s mm / %s° apart (%s), their middle %s mm / %s° from here",
                              len(near), _f(apart[0], 3), _f(apart[1], 3), "they agree" if agree else "they do NOT agree",
                              _f(left[0], 3), _f(left[1], 3))
                    if agree and left[0] <= self.tol_mm and left[1] <= self.tol_deg:
                        m = dict(m, ok=True, off={"mm": round(left[0], 3), "deg": round(left[1], 3)}, readings=len(near),
                                 correction={k: round(rest[k], 3) for k in ("dx", "dy", "angle")})
                        self._log("WITHIN by the middle of %d readings: no further step, the frame is not drawn again", len(near))
                        break
                    scattered = not agree and len(near) >= 3
                    if scattered:
                        self._log("the readings of the frame scatter more than the tolerance allows to tell: no further step")
                if steps >= self.max_steps or scattered:
                    if best[1] is not m:   # the last step went past it: the frame stays where it fitted best
                        _far, m, at, lines = best
                        self._log("the last step did not bring it nearer: back to the best one, off %s mm / %s°, alignment %s",
                                  _f(m["off"]["mm"], 3), _f(m["off"]["deg"], 3), {k: round(v, 3) for k, v in at.items()})
                        st = self._agent(self.portal.agent.align, at)
                        if (self._act or {}).get("found"):
                            self._act["found"]["lines"].update(lines)
                    break
                step = rest if rest is not None else m["correction"]
                new = self._asked(st, look, a, step)
                moved = ((m["outline"]["cx"], m["outline"]["cy"]), (step["dx"], step["dy"]))
                self._log("step %d: alignment %s -> %s", steps + 1, {k: round(a.get(k, 0.0), 3) for k in ("dx", "dy", "angle")},
                          {k: round(v, 3) for k, v in new.items()})
                # From where the frame was: a layout drawn beside the file's middle has a large dx or dy of its own.
                # And by what its middle moves: turned far about another point, dx and dy are large for a frame that stays.
                tx, ty = self._turn_moves(st, look, start, new["angle"] - (start.get("angle") or 0.0))
                self._way_known(st, look, new["angle"])
                far = max(abs(new["dx"] - (start.get("dx") or 0.0) + tx), abs(new["dy"] - (start.get("dy") or 0.0) + ty))
                total = max(abs(new["dx"]), abs(new["dy"]))
                if far > MOVE_LIMIT_MM or total > ALIGN_LIMIT_MM:
                    need, most = (far, MOVE_LIMIT_MM) if far > MOVE_LIMIT_MM or total <= ALIGN_LIMIT_MM else (total, ALIGN_LIMIT_MM)
                    self._log("beyond the alignment's limits (%s mm from where it was, %s mm in all): nothing moved",
                              _f(MOVE_LIMIT_MM, 0), _f(ALIGN_LIMIT_MM, 0))
                    raise PortalError(409, "camera: the part lies too far off (%.1f mm needed; the limit is %.0f mm): move "
                                           "the part" % (need, most))
                self._stays_in_field(st, look, a, new)
                self._not_stopped(self._agent(self.portal.agent.status))
                st = self._agent(self.portal.agent.align, new)
                self._lap("move the frame")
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
        self._act["pass_s"] = (self._agent(self.portal.agent.status).get("preview") or {}).get("pass_s")
        m.update(steps=steps, converged=bool(m["ok"]), template=look["t"]["name"], recognised=self._recognised(look))
        m["recognised_part"] = self._part_of(m["recognised"])
        self._tell(steps=steps, recognised=m["recognised_part"] or m["recognised"], measured={
            k: m[k] for k in ("job_id", "plate", "outline", "correction", "off", "scale", "align", "ok")})
        self.last = m
        self._remember(st, look)
        self._log("job %s: %d step(s), %s, off %.3f mm %.3f deg, alignment dx=%+.3f dy=%+.3f angle=%+.3f, scale %s",
                  m["job_id"], steps, "within tolerance" if m["ok"] else "NOT within tolerance", m["off"]["mm"],
                  m["off"]["deg"], m["align"]["dx"], m["align"]["dy"], m["align"]["angle"], _f(m.get("scale", 1.0), 3))
        if not m["ok"]:
            self._act["outcome"] = "not-converged"   # its pictures are kept like a refusal's
        return m

    def _asked(self, st: Dict, look: Dict, a: Dict, c: Dict) -> Dict:
        """The alignment that moves the frame's middle by C["dx"], C["dy"] and turns it by C["angle"] from the
        alignment A: the turn alone already moves the middle when the laser turns the layout about another point."""
        new = {k: a.get(k, 0.0) + c[k] for k in ("dx", "dy", "angle")}
        tx, ty = self._turn_moves(st, look, a, c["angle"])
        new["dx"], new["dy"] = new["dx"] - tx, new["dy"] - ty
        new["angle"] = (new["angle"] + 180.0) % 360.0 - 180.0
        return new

    def _from_to(self, st: Dict, look: Dict, a: Dict, b: Dict) -> Dict:
        """What _asked() was asked to get from the alignment A to B: how the frame's middle moves and turns."""
        turn = ((b["angle"] - (a.get("angle") or 0.0)) + 180.0) % 360.0 - 180.0
        tx, ty = self._turn_moves(st, look, a, turn)
        return {"dx": b["dx"] - (a.get("dx") or 0.0) + tx, "dy": b["dy"] - (a.get("dy") or 0.0) + ty, "angle": turn}

    @staticmethod
    def _frame_off(m: Dict) -> float:
        """How far off a measured frame is, its turn counted by what it moves the ends of the frame (mm)."""
        return math.hypot(m["off"]["mm"], math.radians(m["off"]["deg"]) * m["outline"]["long"] / 2)

    def _way_known(self, st: Dict, look: Dict, angle: float) -> None:
        """Turned far, a part must have said which way round it lies, or be known to look the same either way."""
        V = self._vision()
        if abs(angle) <= UNKNOWN_WAY_DEG or look.get("handle") or look["shape"] and look["lay"].get("way") != "old":
            return
        if not look["shape"]:
            p = V.pick_plate(look["plates"], (0.0, 0.0))
            pts = [[a[0] + (b[0] - a[0]) * i / 20, a[1] + (b[1] - a[1]) * i / 20]
                   for a, b in zip(p["corners"], p["corners"][1:] + p["corners"][:1]) for i in range(20)]
            part = {"points": pts, "cx": p["cx"], "cy": p["cy"], "long": 1.0 if p.get("square") else ROUND_NOT}
            if len(look["plates"]) == 1 and V.find_spot(look["off"], look["h"], part, V.turns_of(part)) is None:
                return   # nothing on it tells: either way is as good
        self._log("turned %s°, and not known which way round the part belongs: nothing moved", _f(angle))
        raise PortalError(409, "camera: the part lies turned by %.0f degrees, and which way round it belongs is not taught: teach "
                               "the part (again), or turn it by hand to less than %.0f degrees" % (abs(angle), UNKNOWN_WAY_DEG))

    def _field_over(self, st: Dict, look: Dict, a: Dict) -> Optional[float]:
        """How far the frame reaches out of the laser field with the alignment A (mm; below 0: inside)."""
        from .camera_scene import frame_corners

        shapes = self.portal.loaded_shapes(st, look["t"])
        if not shapes or not shapes["slots"]:
            return None
        half = (self.portal.field_width_mm / 2, self.portal.field_height_mm / 2)
        return max(abs(p[i]) - half[i] for s in shapes["slots"] for p in frame_corners(shapes["box"], a, (s["dx"], s["dy"]))
                   for i in (0, 1))

    def _stays_in_field(self, st: Dict, look: Dict, a: Dict, new: Dict) -> None:
        was, now = (self._field_over(st, look, {**{k: a.get(k) or 0.0 for k in ("dx", "dy", "angle", "cx", "cy")}, **x})
                    for x in ({}, new))
        if now is None or now <= 0.5:
            return
        self._log("the frame would reach %s mm out of the laser field set (%s mm before this step)", _f(now, 1), _f(was, 1))
        if was <= 0.5:   # the operator had it out of the field already: then the field set is not the lens's, or it is meant
            raise PortalError(409, "camera: there the frame would reach %.1f mm out of the laser field: move the part" % now)

    def _turn_moves(self, st: Dict, look: Dict, a: Dict, turn: float) -> Tuple[float, float]:
        """How far turning the layout by TURN more degrees moves its frame's middle (mm)."""
        shapes = self.portal.loaded_shapes(st, look["t"])
        if shapes is None:
            return 0.0, 0.0
        b, V = shapes["box"], self._vision()
        arm = ((b[0] + b[2]) / 2 - (a.get("cx") or 0.0), (b[1] + b[3]) / 2 - (a.get("cy") or 0.0))
        (x0, y0), (x1, y1) = (V.rotate(arm[0], arm[1], (a.get("angle") or 0.0) + d) for d in (0.0, turn))
        return float(x1 - x0), float(y1 - y0)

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
        if look.get("scale_learned") and step * SCALE_STEP < look.get("scale_step", 0.0):
            self._log("scale: learned from a step of %s mm, one of %s mm says less: kept %s", _f(look["scale_step"], 3), _f(step, 3),
                      _f(look["scale"], 3))
            return
        limits = SCALE_LIMITS if self.fixed else SCALE_LIMITS_HEAD
        believed = limits[0] <= k <= limits[1]
        self._log("scale: the frame moved %s mm in the picture for a step of %s mm -> %s (was %s)%s", _f(seen, 3), _f(step, 3),
                  _f(k, 3), _f(look.get("scale", 1.0), 3),
                  "" if believed else ", NOT believed (outside %s..%s)" % limits)
        if believed:
            look.update(scale=k, scale_learned=True, scale_step=step)

    def _rescaled(self, m: Dict, k: float) -> Dict:
        """A measurement given in real mm with the scale it was made with, again with scale K."""
        was = float(m.get("scale") or 1.0)
        f = was / k
        c, off = m["correction"], m["off"]
        out = dict(m, correction=dict(c, dx=round(c["dx"] * f, 3), dy=round(c["dy"] * f, 3)),
                   off={"mm": round(off["mm"] * f, 3), "deg": off["deg"]}, scale=round(k, 3))
        out["ok"] = out["off"]["mm"] <= self.tol_mm and out["off"]["deg"] <= self.tol_deg
        return out

    def teach(self, user: Optional[Dict] = None, shape: Optional[bool] = None, handle: bool = False) -> Dict:
        """The frame sits on this part as it should (aligned by hand): keep that as the template's target.

        SHAPE True: keep the part's outline too (a part of any shape; needs the picture of the empty
        field). False: a plate of the template's size. None: as this template was taught before.
        HANDLE: where the frame sits on the part's handle, for round parts with a handle of any size."""
        lock = self._exclusive()
        try:
            with self._action("teach", by=_uname(user), shape=shape, handle=handle):
                return self._teach_body(user, shape, handle)
        finally:
            lock.release()

    def _teach_body(self, user: Optional[Dict] = None, shape: Optional[bool] = None, handle: bool = False):
        V = self._vision()
        st = self._loaded()
        t = self._template(st)
        pt = self._part_type(st, t)
        known = self.part(pt)
        self._about(t["name"], pt)
        old = self.target(t["name"])
        place_only = shape is None and not handle and known is not None and known.get("kind") in TAUGHT_PARTS
        if shape is None and not place_only:
            shape = bool(old) and old.get("kind") == "shape"
            handle = handle or (bool(old) and old.get("kind") == "handle")
        r = lambda v: round(float(v), 3)  # noqa: E731
        part = None
        try:
            if place_only or shape or handle:
                off = self._off_frame()
                h = self._h(off)
                try:
                    empty, whose = self._empty_picture(t["name"], off)
                    self._picture("empty", empty)
                    on_handle = handle or (place_only and known["kind"] == "handle")
                    part = self._outline_of(off, empty, h, None if on_handle else
                                            self._plate_size(t, known["ref"] if place_only else None))
                    self._found(off, h, part=part["points"])
                    g = V.handle_of(part) if on_handle else None
                    outline = self._frame_to_teach(st, t, off, h)
                except V.VisionError as e:
                    raise self._refusal(e)
                a = V.outline_angle(outline, st["job"]["align"].get("angle", 0.0))
                if g:
                    self._log_handle(whose, part, g)
                self._tell(**self._part_values(part, whose))
                self._log("part against the %s empty field: at %s mm, %s mm², %d outline points%s%s; frame at %s mm",
                          whose, _xy(part["cx"], part["cy"]), _f(part["area_mm2"], 0), len(part["points"]),
                          ", CUT OFF by the picture's edge" if part["clipped"] else "",
                          ", %d separate pieces differ (the largest taken)" % part["pieces"] if part.get("pieces", 1) > 1 else "",
                          _xy(outline["cx"], outline["cy"]))
                if place_only and not g:
                    # The part type's outline is known: where the frame sits on it, in the taught outline's millimetres.
                    lay = self._way_round(known["ref"], part, V.lay_over(known["ref"], part), off, h)
                    grown = part["area_mm2"] / max(known["ref"]["area_mm2"], 1e-6)
                    self._tell(fit_mm=lay["rms_mm"], area_share=grown, turned=lay["angle"])
                    self._log("laid over part %s's outline: %s mm apart, %d%% of its area, turned %s°", pt,
                              _f(lay["rms_mm"]), round(grown * 100), _f(lay["angle"]))
                    if lay["rms_mm"] > SHAPE_MAX_RMS_MM or not SHAPE_AREA[0] <= grown <= SHAPE_AREA[1]:
                        raise PortalError(409, "camera: what lies in the field does not look like part %s (outlines %.1f "
                                               "mm apart, %d %% of its area): is it the right part, the same side up?"
                                          % (pt, lay["rms_mm"], round(grown * 100)))
                    if lay.get("way") == "unclear":
                        raise PortalError(409, "camera: the hole, mark or corner that tells which way round the part lies is not "
                                               "clearly seen: move or turn the part a little")
                    fx, fy = V.rotate(outline["cx"] - lay["tx"], outline["cy"] - lay["ty"], -lay["angle"])
                    target = {"f": [r(fx), r(fy)], "a": r((a - lay["angle"] + 180.0) % 360.0 - 180.0)}
                elif g:
                    target = {"kind": "handle", "a": r((a - g["angle"] + 180.0) % 360.0 - 180.0),
                              "f": [r(v) for v in V.rotate(outline["cx"] - g["x"], outline["cy"] - g["y"], -g["angle"])],
                              "hole": g["hole"] and {n: r(v) for n, v in g["hole"].items()},
                              "width_mm": r(g["width"]), "disc_mm": r(g["disc_mm"]), "reach": r(g["reach"])}
                    if place_only:   # the part type's handle stays as taught: any size fits it
                        target = {k: v for k, v in target.items() if k not in PART_KEYS}
                else:
                    self._whole_part(part, outline, a)
                    target = {"kind": "shape",
                              "ref": {"points": [[round(float(x), 2), round(float(y), 2)] for x, y in part["points"]],
                                      **{k: r(part[k]) for k in ("cx", "cy", "axis", "long", "area_mm2")},
                                      **({"plate": part["plate"]} if part.get("plate") else {}), **self._spot_of(part, off, h)},
                              "f": [r(outline["cx"]), r(outline["cy"])],
                              "a": r(a),
                              "clipped": part["clipped"]}
                    ref = target["ref"]
                    target["turns"] = "any" if ref["spot"] or ref.get("one_way") else self._turns_seen(part)
                target["pose"] = [r(outline["cx"]), r(outline["cy"]), r(a)]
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
        if place_only or target["kind"] in TAUGHT_PARTS:
            box = self.portal.loaded_box(st, t)
            if box:
                target.update(box=[r(v) for v in box], objects=self.portal.object_boxes(t))
        stamp = dict(at=time.time(), by=_uname(user), **({"desk": True} if self.desk else {}))
        target.update(stamp)
        if pt and (place_only or target["kind"] in TAUGHT_PARTS):
            if not place_only:
                # The part itself, for every template of its part type: those taught on it before keep their places.
                taught = dict({k: target[k] for k in PART_KEYS if k in target}, **stamp)
                self._keep_places(pt, known, taught, part, off, h, t["name"], user)
                self._put("part:" + pt, taught, user, note="part %s taught with template %s" % (pt, t["name"]))
            target = dict({k: v for k, v in target.items() if k not in PART_KEYS}, part=pt)
        self._put("target:" + t["name"], target, user)
        if self._link(t["name"]):
            self._put("link:" + t["name"], None, user)   # connected and taught now
        brief = self._target_brief(self.target(t["name"]))
        self._log("kept for template %s%s: %s", t["name"], " on part %s" % pt if target.get("part") else "",
                  json.dumps({k: v for k, v in brief.items() if k not in ("at", "by")}, sort_keys=True))
        self.last = None
        return {"template": t["name"], "part_type": target.get("part"), "target": brief,
                "place_only": place_only, "alike": self._alike(t["name"], part, pt) if part is not None and not place_only else []}

    def _keep_places(self, pt: str, known: Optional[Dict], taught: Dict, part: Dict, off, h, template_name: str,
                     user: Optional[Dict]) -> None:
        """The part type PT is taught anew (TAUGHT, from PART): the other templates on it keep where their
        layout sits on the part. Their places are in the old outline's millimetres: moved to the new one's.
        Where the new part is not like the old one, they keep the old part as their own."""
        if not known or known.get("kind") not in TAUGHT_PARTS:
            return
        V = self._vision()
        lay = None
        if known["kind"] == taught["kind"] == "shape":
            lay = self._way_round(known["ref"], part, V.lay_over(known["ref"], part), off, h)
            grown = part["area_mm2"] / max(known["ref"]["area_mm2"], 1e-6)
            if lay.get("way") == "unclear" or lay["rms_mm"] > SHAPE_MAX_RMS_MM or not SHAPE_AREA[0] <= grown <= SHAPE_AREA[1]:
                lay = None
        same = known["kind"] == taught["kind"] == "handle" or lay is not None
        for name in self._part_templates(pt):
            raw = self._get("target:" + name)
            if name == template_name or not raw or raw.get("part") != pt:
                continue
            if not same:
                raw = dict({k: known[k] for k in PART_KEYS if k in known}, **{k: v for k, v in raw.items() if k != "part"})
                note = "part %s taught anew as another part: the old one kept for this template" % pt
            elif lay is not None:
                fx, fy = V.rotate(raw["f"][0], raw["f"][1], lay["angle"])
                raw = dict(raw, f=[round(fx + lay["tx"], 3), round(fy + lay["ty"], 3)],
                           a=round((raw["a"] + lay["angle"] + 180.0) % 360.0 - 180.0, 3))
                note = "part %s taught anew: the place moved onto its new outline" % pt
            else:
                continue
            self._put("target:" + name, raw, user, note=note)

    def _turns_seen(self, part: Dict) -> str:
        """What turning this part shows: see CHECK_STEPS."""
        turned = self._vision().turned_over(part)
        return "none" if turned["round"] else "any" if turned["rms_mm"] > ONE_WAY_CLEAR_MM else "some"

    @classmethod
    def _target_brief(cls, target: Optional[Dict]) -> Optional[Dict]:
        if target is None:
            return None
        out = {k: v for k, v in target.items() if k not in ("ref", "objects", "pose", "checks", "turns")}
        out.setdefault("kind", "plate")
        if out["kind"] in TAUGHT_PARTS:
            out["check"] = cls._check_state(target)
        if "ref" in target:
            out.update(points=len(target["ref"]["points"]), area_mm2=target["ref"]["area_mm2"], long=target["ref"]["long"])
        return out

    def forget_target(self, template_name: str, user: Optional[Dict] = None) -> Dict:
        """Forget what was taught for a template: the target, and the picture of the empty field."""
        log.info("camera: teaching for template %s deleted by %s", template_name, _uname(user))
        for key in ("target:", "link:", "bg:"):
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
        finally:
            self._restore_red(st)
        bg = {"jpg": self._pack(off), "size": [int(off.shape[1]), int(off.shape[0])], "at": time.time(),
              "by": _uname(user), "template": t["name"], **({"desk": True} if self.desk else {})}
        cal = self.calibration()
        if self.fixed and cal and cal.get("jpg") and cal["size"] == bg["size"]:
            # How the camera stood, as far as known: for a table too plain to tell it from the pictures (_fitted).
            bg.update(view=self._view(off, cal).tolist(), cal_at=cal["at"])
        self._put("bg:" + t["name"], bg, user)
        if self.fixed:
            self._put("bg:" + SHARED_EMPTY, bg, user, note="taken with template %s" % t["name"])
            if cal and (cal.get("sheet") or cal.get("printed")) and not cal.get("jpg") and cal["size"] == bg["size"]:
                # Calibrated from the sheet: now that it is gone, what a moved camera is noticed by.
                self._put("calibration", dict(cal, jpg=bg["jpg"]), user, note="picture for noticing a moved camera")
        self._log("empty field kept for template %s%s, %d x %d, brightness %s", t["name"],
                  " and as the shared one for every template without its own" if self.fixed else "",
                  off.shape[1], off.shape[0], _f(float(off.mean()), 1))
        self.last = None
        return self.teaching(t["name"])

    def _empty_record(self, template_name: str) -> Tuple[Optional[Dict], Optional[str]]:
        """The empty field for a template: its own ("own"), else a fixed camera's shared one ("shared")."""
        bg = self._get_real("bg:" + template_name)
        if bg is not None:
            return bg, "own"
        if self.fixed:
            bg = self._get_real("bg:" + SHARED_EMPTY)
            if bg is not None:
                return bg, "shared"
        return None, None

    def _fitted(self, empty, frame, bg: Dict):
        """The EMPTY field (its record: BG) as the camera sees it now. A fixed one may stand a little elsewhere
        since it was taken: where the table clearly shows how it moved, or the red light did, it is laid over."""
        if empty is None or not self.fixed or empty.shape != frame.shape:
            return empty
        import numpy as np

        V = self._vision()
        s = V.view_moved(empty, frame)
        if not s["sure"] and bg.get("view") and self._viewed and bg.get("cal_at") == self.calibration()["at"]:
            s = {**V._move(self._viewed["m"] @ np.linalg.inv(np.array(bg["view"])), frame), "points": 0, "of": 0, "sure": True}
        if not s["sure"] or s["px"] <= max(MOVED_PX, frame.shape[1] / 1000.0):
            return empty
        self._log("empty field: the view moved by %s px and %s° since it was taken (%d of %d points agree): laid over",
                  _f(s["px"], 1), _f(s["turn"]), s["points"], s["of"])
        return V.relaid(empty, s["m"], frame)

    def _empty_picture(self, template_name: str, frame):
        """The picture of the empty field, fitted to FRAME, and whose it is ("own" or "shared"); refuses
        without one."""
        bg, whose = self._empty_record(template_name)
        if bg is None:
            raise PortalError(409, "camera: no picture of the empty field for template %s yet (Templates > Part and "
                                   "camera, step 1)" % template_name)
        return self._fitted(self._unpack(bg["jpg"]), frame, bg), whose

    def _empty_or_none(self, template_name: str, frame):
        """The empty field for finding a plate, when there is one of the picture's size; else None."""
        bg, whose = self._empty_record(template_name)
        if bg is None or list(bg.get("size") or []) != [int(frame.shape[1]), int(frame.shape[0])]:
            return None
        img = self._unpack(bg["jpg"])
        return None if img is None else (self._fitted(img, frame, bg), whose)

    def empty_jpeg(self, template_name: str) -> bytes:
        bg = self._empty_record(template_name)[0]
        if bg is None:
            raise PortalError(404, "camera: no picture of the empty field for template %s" % template_name)
        return base64.b64decode(bg["jpg"])

    def teaching(self, template_name: Optional[str] = None) -> Dict:
        """What was taught for a template (default: the loaded job's): target and empty field."""
        t = st_job = None
        if template_name is None:
            try:
                st = self._agent(self.portal.agent.status)
                if st.get("job"):
                    t = self._template(st)
                    template_name, st_job = t["name"], st
            except PortalError:
                pass
            if template_name is None:
                return {"template": None, "target": None, "empty": None, "plate": None, "part_type": None, "part": None,
                        "templates": [], "linked": False, "place_missing": False}
        else:
            with self.portal.db.connect() as conn:
                row = conn.execute("SELECT id FROM template WHERE name = ? ORDER BY active DESC, version DESC",
                                   (template_name,)).fetchone()
                t = self.portal._template(conn, row["id"]) if row else None
        bg, whose = self._empty_record(template_name)
        plate = [t["plate_width_mm"], t["plate_height_mm"]] if t and t.get("plate_width_mm") and t.get("plate_height_mm") else None
        link = self._link(template_name)
        pt = link or self._part_of(template_name)
        if pt is None and st_job:
            pt = self._part_type(st_job, t)
        elif pt is None:
            pt = self._only_part_type(template_name)
        part = self.part(pt)
        part = self._target_brief(part) if part and part.get("kind") in TAUGHT_PARTS else None
        if part:
            part = {k: part.get(k) for k in ("kind", "at", "by", "points", "area_mm2", "width_mm", "disc_mm") if k in part}
        return {"template": template_name, "target": self._target_brief(self.target(template_name)), "mount": self.mount,
                "empty": None if bg is None else {**{k: bg[k] for k in ("size", "at", "by")}, "shared": whose == "shared",
                                                  "from": bg.get("template")},
                "plate": plate, "part_type": pt, "part": part,
                "templates": self._part_templates(pt) if pt else [],
                "linked": bool(pt) and self._part_of(template_name) == pt, "place_missing": bool(link)}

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
