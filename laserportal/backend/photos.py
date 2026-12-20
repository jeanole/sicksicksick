"""A photo of the part after each marking, kept with the marking.

One JPEG per marking (a run of several plates is one marking: one photo), named by its attempt id, in
the data folder's "photos". mark_log stays as it is: whether a marking has a photo is whether the file
is there. Photos are never deleted by the program; below MIN_FREE_BYTES no more are written, so that
they never take the room the database needs.

A photo never delays or fails a marking: it is taken in a thread of its own, and whatever goes wrong is
a line in the log. A marking whose end was learnt too late (the portal was restarted meanwhile) gets
none: another part may lie there by then.
"""

import logging
import os
import re
import shutil
import threading
import time
from typing import Dict, Optional, Union

log = logging.getLogger("laserportal.photos")

RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
MIN_FREE_BYTES = 500 * 1024 * 1024
LATE_S = 20.0          # the marking ended longer ago than this: no photo
KEEP_ON_S = 30.0       # the camera stays on this long at a time while it marks (asked again and again)
SKIP = 4               # pictures let go first: taken before the end, or still blinded by the laser's light
QUALITY = 88


class MarkPhotos:
    def __init__(self, folder: str):
        self.folder = folder
        self.camera = None          # set by the camera station when photos are wanted
        self._lock = threading.Lock()
        self._pending = set()       # markings whose photo is still to come

    def path(self, run_id: str) -> Optional[str]:
        """The photo of this marking, or None."""
        if not RUN_ID.fullmatch(run_id or ""):
            return None
        p = os.path.join(self.folder, run_id + ".jpg")
        return p if os.path.isfile(p) else None

    def state(self, run_id: str) -> Union[bool, str]:
        """True = there is one, "pending" = it comes in a moment, False = none."""
        with self._lock:
            if run_id in self._pending:
                return "pending"
        return self.path(run_id) is not None

    def expect(self, run_id: str) -> None:
        """The laser marks: the camera goes on now, so that its exposure has settled at the end."""
        cam = self.camera
        if cam is None or not cam.enabled or not RUN_ID.fullmatch(run_id):
            return
        try:
            cam.keep_on(KEEP_ON_S)
        except Exception as e:  # noqa: BLE001 - tried again when the photo is taken
            log.warning("photo of %s: %s", run_id, e)
        with self._lock:
            self._pending.add(run_id)

    def forget(self, run_id: str) -> None:
        with self._lock:
            self._pending.discard(run_id)

    def take(self, run_id: str, att: Dict) -> None:
        """The marking ATT ended: its photo, in a thread of its own."""
        fired = [s for s in (att.get("slots") or [att]) if s.get("result") != "not_fired"]
        ended = att.get("finished_at")
        late = ended is not None and time.time() - ended > LATE_S
        with self._lock:
            wanted = run_id in self._pending
        if not wanted or not fired or late:
            if wanted and late:
                log.warning("no photo of %s: its end was learnt %.0f s late", run_id, time.time() - ended)
            self.forget(run_id)
            return
        threading.Thread(target=self._take, args=(run_id,), name="photo-" + run_id[:8], daemon=True).start()

    def _take(self, run_id: str) -> None:
        tmp = os.path.join(self.folder, run_id + ".part")
        try:
            import cv2

            os.makedirs(self.folder, exist_ok=True)
            if shutil.disk_usage(self.folder).free < MIN_FREE_BYTES:
                log.warning("no photo of %s: less than %d MB free", run_id, MIN_FREE_BYTES // (1024 * 1024))
                return
            t0 = time.monotonic()
            img = self.camera.fresh(1, skip=SKIP)[0]
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, QUALITY])
            if not ok:
                raise ValueError("the picture could not be packed as JPEG")
            with open(tmp, "wb") as f:
                f.write(buf.tobytes())
            os.replace(tmp, os.path.join(self.folder, run_id + ".jpg"))
            log.info("photo of %s: %d KB after %.1f s", run_id, len(buf) // 1024, time.monotonic() - t0)
        except Exception as e:  # noqa: BLE001 - a missing photo must never disturb the marking
            log.warning("no photo of %s: %s", run_id, e)
            try:
                os.remove(tmp)
            except OSError:
                pass
        finally:
            self.forget(run_id)
