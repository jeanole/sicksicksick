"""The library of detections: every time the camera looked for a part, with the picture, what was made
out in it (drawn in) and every number of the detection, the good ones too. A detection that failed says
little by itself; next to those that worked it shows what was different.

One row per action in the table "detection", one picture each in a folder of its own. For every part
(and every template without one) the newest KEPT are kept.
"""

import json
import logging
import os
import queue
import threading
import time
from typing import Any, Dict, List, Optional

log = logging.getLogger("laserportal.camera")

KEPT = 200              # per part, or per template that has none
PICTURE_WIDTH = 1600    # px at most: about 200 KB each
SENT_PICTURES = 150     # in the zip to send, the newest first
RESULTS = ("ok", "not-converged", "refused", "error")


def plain(v: Any) -> Any:
    """V as JSON can hold it: numpy's numbers and arrays as Python's."""
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if hasattr(v, "tolist"):
        return plain(v.tolist())
    if isinstance(v, float):
        return round(v, 4) if v == v and abs(v) != float("inf") else None
    return v if v is None or isinstance(v, (bool, int, str)) else str(v)


class Library:
    def __init__(self, db, folder: Optional[str]):
        self.db, self.folder = db, folder
        self._queue: "queue.Queue" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def add(self, row: Dict, picture=None) -> None:
        """Written by a thread of its own: aligning does not wait for a slow disk. PICTURE() makes the picture."""
        self._queue.put((row, picture))
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._write_all, name="camera-library", daemon=True)
                self._thread.start()

    def flush(self) -> None:
        """Wait until everything added is written."""
        self._queue.join()

    def _write_all(self) -> None:
        while True:
            row, picture = self._queue.get()
            try:
                self._write(row, picture)
            except Exception as e:  # noqa: BLE001 - a full disk is a log line, never a failed alignment
                log.warning("camera: detection not kept in the library: %s", e)
            finally:
                self._queue.task_done()

    def _write(self, row: Dict, picture) -> None:
        name = None
        if picture is not None and self.folder:
            try:
                name = self._save(row, picture())
            except Exception as e:  # noqa: BLE001 - the numbers are worth keeping without it
                log.warning("camera: picture of a detection not kept: %s", e)
        with self.db.connect() as conn:
            conn.execute("INSERT INTO detection (at, part, template, action, outcome, message, who, data, picture) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (row["at"], row["part"], row["template"], row["action"], row["outcome"], row["message"],
                          row["by"], json.dumps(plain(row["data"])), name))
            where, args = ("part = ?", (row["part"],)) if row["part"] else ("part IS NULL AND template IS ?", (row["template"],))
            old = conn.execute("SELECT id, picture FROM detection WHERE %s ORDER BY id DESC LIMIT -1 OFFSET ?" % where,
                               args + (KEPT,)).fetchall()
            conn.executemany("DELETE FROM detection WHERE id = ?", [(r["id"],) for r in old])
        for r in old:
            if r["picture"]:
                try:
                    os.remove(os.path.join(self.folder or "", r["picture"]))
                except OSError:
                    pass

    def _save(self, row: Dict, img) -> str:
        import cv2

        os.makedirs(self.folder, exist_ok=True)
        h, w = img.shape[:2]
        if w > PICTURE_WIDTH:
            img = cv2.resize(img, (PICTURE_WIDTH, int(round(h * PICTURE_WIDTH / w))), interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])   # not imwrite: folders with an umlaut
        if not ok:
            raise ValueError("cannot be packed")
        name = "%s-%03d-%s-%s.jpg" % (time.strftime("%Y%m%d-%H%M%S", time.localtime(row["at"])), int(row["at"] * 1000) % 1000,
                                      row["action"], row["outcome"])
        with open(os.path.join(self.folder, name), "wb") as f:
            f.write(jpg.tobytes())
        return name

    # -- reading ----------------------------------------------------------------------------

    @staticmethod
    def _where(part: Optional[str], template: Optional[str]):
        if part:
            return "part = ?", [part]
        return ("template = ?", [template]) if template else ("1 = 1", [])

    def rows(self, part: Optional[str] = None, template: Optional[str] = None, failed: bool = False,
             before: Optional[int] = None, limit: int = 30) -> Dict:
        """Newest first. FAILED: only those that did not end well. BEFORE: older than this id. "counts": of all."""
        where, args = self._where(part, template)
        with self.db.connect() as conn:
            counts = {r["outcome"]: r["n"] for r in conn.execute(
                "SELECT outcome, COUNT(*) AS n FROM detection WHERE %s GROUP BY outcome" % where, args)}
            found = conn.execute("SELECT * FROM detection WHERE %s%s%s ORDER BY id DESC LIMIT ?" % (
                where, " AND outcome <> 'ok'" if failed else "", " AND id < ?" if before else ""),
                args + ([before] if before else []) + [limit + 1]).fetchall()
        return {"counts": counts, "more": len(found) > limit, "rows": [self._row(r) for r in found[:limit]]}

    @staticmethod
    def _row(r) -> Dict:
        return dict({k: r[k] for k in ("id", "at", "part", "template", "action", "outcome", "message")}, by=r["who"],
                    picture=bool(r["picture"]), data=json.loads(r["data"]))

    def picture_file(self, number: int) -> Optional[str]:
        with self.db.connect() as conn:
            r = conn.execute("SELECT picture FROM detection WHERE id = ?", (number,)).fetchone()
        p = os.path.join(self.folder or "", r["picture"]) if r and r["picture"] else None
        return p if p and os.path.isfile(p) else None

    def to_send(self) -> Dict:
        """For the zip: {"rows": all of them, "files": the newest pictures}."""
        self.flush()
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM detection ORDER BY id DESC").fetchall()
        files = [os.path.join(self.folder or "", r["picture"]) for r in rows if r["picture"]][:SENT_PICTURES]
        return {"rows": [dict(self._row(r), picture=r["picture"]) for r in rows], "files": [f for f in files if os.path.isfile(f)]}
