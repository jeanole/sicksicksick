"""The camera in the laser compartment: one capture thread, shared by the live view in every
browser and by the measurements.

The camera is opened when somebody looks (a live view, a snapshot, a measurement) and closed a few
seconds after the last one stopped, so its light is off and the PC idle when nobody watches.

Sources: "usb" (a UVC camera through OpenCV; DirectShow on Windows), "mock" (a drawn compartment,
camera_scene.py, for the demo and the tests), "off". OpenCV is optional: without it the portal runs
as before and the camera reports why it is not available.
"""

from __future__ import annotations

import itertools
import logging
import sys
import threading
import time
from typing import Callable, Dict, Iterator, List, Optional, Tuple

log = logging.getLogger("laserportal.camera")

SOURCES = ("off", "usb", "mock")
FORMATS = ("MJPG", "YUY2")  # compressed by the camera; not compressed: over USB 2 few pictures per second
SLOW = 3.0                # ... so that everything that waits for pictures waits so many times longer
IDLE_CLOSE_S = 6.0        # the camera is closed this long after the last viewer or measurement
RETRY_S = 2.0             # between attempts to open a camera that is not there
FOCUS_S = 2.5             # an autofocus lens gets this long to focus before it is locked
LENS_S = 0.6              # ... and this long to run to a position it is given
BLANK_MAX = 3             # so many empty pictures in a row (every pixel 0): the camera sends nothing
STALL_S = 20.0            # no picture and no error for this long: the camera driver hangs (see _want)
BOUNDARY = "frame"


class CameraError(Exception):
    pass


def opencv_problem() -> Optional[str]:
    """Why pictures cannot be handled on this PC, or None."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
    except Exception as e:  # noqa: BLE001 - ImportError, or a DLL that does not load on this Windows
        return "OpenCV is not installed or does not load (%s)" % e
    return None


class UsbSource:
    def __init__(self, device: int, width: int, height: int, fps: int, exposure: Optional[float] = None,
                 lens: Optional[float] = None,
                 focus_first: bool = True, fmt: str = "MJPG"):
        self.fmt, self.format = fmt, ""   # asked for; what the camera says it sends ("": it does not tell)
        self.device, self.width, self.height, self.fps = int(device), int(width), int(height), int(fps)
        self.exposure = exposure
        self.lens = lens   # where the autofocus lens stands (the driver's number); None: not locked yet, or no such lens
        self.focus_first = focus_first
        self._focus_until: Optional[float] = None
        self.cap = None

    def open(self) -> None:
        import cv2

        # DirectShow: opens at once and takes the size asked for; Media Foundation (the default on
        # Windows) needs seconds per camera and is missing on Windows 7.
        self.cap = cv2.VideoCapture(self.device, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(self.device)
        if not self.cap.isOpened():
            self.close()
            raise CameraError("camera %d cannot be opened (not plugged in, or another program has it)" % self.device)
        if self.width and self.height:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if self.fps and self.fmt == "MJPG":   # a rate the other format does not reach could be refused
            self.cap.set(cv2.CAP_PROP_FPS, self.fps)
        # MJPG: over USB 2 the uncompressed format gives only a few pictures per second (1 at 3264 x 2448
        # against 15). Last, because setting the size puts some cameras back to the uncompressed format.
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fmt))
        got = self._format()
        if got not in ("", self.fmt) and self.width and self.height:   # this one wants the format before the size
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fmt))
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            got = self._format()
        self.format = got
        log.log(logging.INFO if got in ("", self.fmt) else logging.WARNING, "camera %d: %d x %d asked for; format %s%s%s",
                self.device, self.width, self.height, got or "not told by the driver",
                "" if got in ("", self.fmt) else ", not %s" % self.fmt,
                "" if got in ("", "MJPG") else ": large pictures come slowly, about one per second")
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # the newest picture, not one from a second ago
        # A lens that refocuses changes the picture's scale: the calibration would no longer hold. So it
        # focuses once and is then locked; the calibration keeps the place, for the next time the camera
        # is opened (switched off without one, it stands at its far end: blurred). Cameras without
        # autofocus ignore all this.
        if self.lens is not None:
            self.lock(self.lens)
        elif self.focus_first:
            self.refocus()
        else:   # calibrated, but the driver does not tell where the lens is: never moved by itself
            self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        if self.exposure is not None:
            # Fixed exposure: the red light does not make the rest of the picture darker. The value is
            # the driver's (DirectShow: a power of two in seconds, -6 = 1/64 s).
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25 if sys.platform != "win32" else 0)
            self.cap.set(cv2.CAP_PROP_EXPOSURE, float(self.exposure))

    def _format(self) -> str:
        """The format the camera sends in (MJPG, YUY2, ...), "" when the driver does not tell."""
        import cv2

        code = int(self.cap.get(cv2.CAP_PROP_FOURCC) or 0) & 0xFFFFFFFF
        text = code.to_bytes(4, "little").decode("latin-1")
        return text if text.isalnum() and text.isascii() else ""

    def lock(self, lens: float) -> None:
        """The lens to a place known from before; returns when it stands there."""
        import cv2

        self.lens, self._focus_until = float(lens), None
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        self.cap.set(cv2.CAP_PROP_FOCUS, self.lens)
        end = time.monotonic() + LENS_S
        while time.monotonic() < end and self.cap.read()[0]:
            pass

    def refocus(self) -> None:
        """Let the lens focus on what lies there now; read() locks it when it has had its time."""
        import cv2

        self.lens = None
        self._focus_until = time.monotonic() + FOCUS_S if self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1) else None

    @property
    def focusing(self) -> bool:
        return self._focus_until is not None

    def read(self):
        if self._focus_until is not None and time.monotonic() >= self._focus_until:
            import cv2

            self._focus_until = None
            at = float(self.cap.get(cv2.CAP_PROP_FOCUS))
            self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
            if at > 0:   # 0 or less: the driver does not tell where the lens is
                self.cap.set(cv2.CAP_PROP_FOCUS, at)
                self.lens = at
            log.info("camera: lens focused and locked (%s)", self.lens)
        # DirectShow hands out an empty picture when the camera sends none for a second. A dark field
        # is never exactly 0 everywhere. Empty ones are never passed on as pictures.
        for _ in range(BLANK_MAX):
            ok, frame = self.cap.read()
            if not ok or frame is None:
                raise CameraError("camera %d gives no picture (unplugged?)" % self.device)
            if frame[::16, ::16].any():
                return frame
        raise CameraError("camera %d sends no pictures: unplug it and plug it in again" % self.device)

    def close(self) -> None:
        if self.cap is not None:
            try:
                self.cap.release()
            finally:
                self.cap = None


class MockSource:
    def __init__(self, scene, fps: int):
        self.scene, self.fps = scene, max(1, int(fps))
        self._next = 0.0

    def open(self) -> None:
        self._next = time.monotonic()

    def read(self):
        wait = self._next - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._next = max(self._next, time.monotonic() - 1.0) + 1.0 / self.fps
        return self.scene.render()

    def close(self) -> None:
        pass


class Camera:
    def __init__(self, source: str = "off", device: int = 0, width: int = 1280, height: int = 720, fps: int = 15,
                 rotate: int = 0, mirror: bool = False, jpeg_quality: int = 80, exposure: Optional[float] = None,
                 scene=None, fmt: str = "MJPG",
                 make_source: Optional[Callable[[], object]] = None):
        if source not in SOURCES:
            raise ValueError("camera.source must be one of %s" % ", ".join(SOURCES))
        if int(rotate) not in (0, 90, 180, 270):
            raise ValueError("camera.rotate must be 0, 90, 180 or 270")
        if fmt not in FORMATS:
            raise ValueError("camera.format must be one of %s" % ", ".join(FORMATS))
        self.source, self.device = source, int(device)
        self.fmt, self._format = fmt, ""
        self.width, self.height, self.fps = int(width), int(height), int(fps)
        self.rotate, self.mirror, self.jpeg_quality = int(rotate), bool(mirror), int(jpeg_quality)
        self.exposure = None if exposure is None else float(exposure)
        self.scene = scene
        self._make_source = make_source
        self.overlay: Optional[Callable] = None   # draws into every picture (camera_desk.py, testing without a laser)
        self._cond = threading.Condition()
        self._thread: Optional[threading.Thread] = None
        self._wanted_until = 0.0
        self._seq = 0
        self._frame = None
        self._frame_t = 0.0   # when the picture held was taken (time.monotonic)
        self._jpeg: Optional[Tuple[int, bytes]] = None
        self._error: Optional[str] = None
        self._size: Optional[Tuple[int, int]] = None
        self._fps_seen = 0.0
        self._viewers = 0
        self._closed = False
        self.lens: Optional[float] = None   # where to lock an autofocus lens (from the calibration); None: focus anew
        self.focus_first = True     # focus when the camera is opened; not once it is calibrated or was focused
        self._refocus = ""          # "asked" (focus_lens), "running" (the capture thread is at it), "" (done)
        self._relock = False
        self._drawn: Tuple[int, Optional[float]] = (0, None)   # picture number, and when what the overlay drew into it was true
        self._gen = 0      # counts the capture threads started; an abandoned one sees it has moved on
        self._beat = 0.0   # when the capture thread last got somewhere (a picture or an error)

    # -- state ----------------------------------------------------------------------------

    @property
    def problem(self) -> Optional[str]:
        """Why there is no camera at all (not: why it gives no picture right now)."""
        if self.source == "off":
            return "no camera set (camera.source)"
        if self.source == "mock" and self.scene is None and self._make_source is None:
            return "the drawn camera exists only in the demo"
        return opencv_problem()

    @property
    def enabled(self) -> bool:
        return self.problem is None

    @property
    def patience(self) -> float:
        """How many times longer than usual to wait for pictures."""
        return SLOW if self.fmt != "MJPG" else 1.0

    def status(self) -> Dict:
        with self._cond:
            return {"source": self.source, "enabled": self.enabled, "problem": self.problem,
                    "running": self._thread is not None and self._thread.is_alive(), "error": self._error,
                    "size": list(self._size) if self._size else None, "fps": round(self._fps_seen, 1),
                    "viewers": self._viewers, "device": self.device, "format": self._format or None}

    # -- capture thread -------------------------------------------------------------------

    def _new_source(self):
        if self._make_source is not None:
            return self._make_source()
        if self.source == "mock":
            return MockSource(self.scene, self.fps)
        return UsbSource(self.device, self.width, self.height, self.fps, self.exposure, self.lens, self.focus_first,
                         self.fmt)

    def lock_lens(self, lens: Optional[float]) -> None:
        """Back to where the lens stood for the calibration that counts (a new one failed)."""
        with self._cond:
            self.lens, self._refocus = lens, ""
            self._relock = lens is not None

    def focus_lens(self, timeout: float = FOCUS_S + 8.0) -> Optional[float]:
        """Focus an autofocus lens on what lies there now and lock it; where it stands then (None: the
        camera has no such lens, or does not tell)."""
        self._want(timeout)
        with self._cond:
            self._refocus = "asked"
            if not self._cond.wait_for(lambda: not self._refocus, timeout):
                raise CameraError(self._error or "the camera gave no picture within %.0f s" % timeout)
            return self.lens

    def _orient(self, frame):
        import cv2

        if self.rotate:
            frame = cv2.rotate(frame, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
                                       270: cv2.ROTATE_90_COUNTERCLOCKWISE}[self.rotate])
        if self.mirror:
            frame = cv2.flip(frame, 1)
        return frame

    def _want(self, seconds: Optional[float] = None) -> None:
        seconds = IDLE_CLOSE_S if seconds is None else seconds
        if not self.enabled:
            raise CameraError(self.problem)
        with self._cond:
            if self._closed:
                raise CameraError("the camera is shut down")
            self._wanted_until = max(self._wanted_until, time.monotonic() + seconds)
            alive = self._thread is not None and self._thread.is_alive()
            # A camera driver can hang inside open or read (a flaky USB connection): the thread is
            # then alive for ever and gives neither a picture nor an error. It cannot be ended, so
            # it is left behind (it ends by itself should the call ever return) and a new one tries.
            stalled = alive and time.monotonic() - self._beat > STALL_S
            if stalled:
                log.warning("camera: no answer from the camera for %.0f s; opening it again", time.monotonic() - self._beat)
                self._frame = None
                self._jpeg = None
                self._fps_seen = 0.0
            if not alive or stalled:
                self._error = None
                self._gen += 1
                self._beat = time.monotonic()
                self._thread = threading.Thread(target=self._loop, args=(self._gen,), name="camera", daemon=True)
                self._thread.start()

    def _wanted(self, gen: Optional[int] = None) -> bool:
        with self._cond:
            if gen is not None and gen != self._gen:
                return False  # this thread was given up for hung: another one has the camera now
            return not self._closed and (self._viewers > 0 or time.monotonic() < self._wanted_until)

    def _loop(self, gen: int) -> None:
        src = None
        last = opened = time.monotonic()
        count = 0
        try:
            while self._wanted(gen):
                self._beat = time.monotonic()
                try:
                    if src is None:
                        src = self._new_source()
                        src.open()
                        self._beat = time.monotonic()
                        opened, count = time.monotonic(), 0
                        log.info("camera opened (%s)", self.source)
                    if self._relock and hasattr(src, "lock"):
                        self._relock = False
                        src.lock(self.lens)
                    if self._refocus == "asked":
                        self._refocus = "running"
                        if hasattr(src, "refocus"):
                            src.refocus()
                    frame = self._orient(src.read())
                    if self.overlay is not None:
                        frame = self.overlay(frame)
                    count += 1
                    if count == 1:
                        log.info("camera: first picture after %.2f s, %d x %d", time.monotonic() - opened,
                                 frame.shape[1], frame.shape[0])
                except Exception as e:  # noqa: BLE001 - a camera pulled out must not end the thread for good
                    if src is not None:
                        try:
                            src.close()
                        except Exception:  # noqa: BLE001
                            pass
                        src = None
                    with self._cond:
                        if gen != self._gen:
                            return
                        if self._error != str(e):
                            log.warning("camera: %s", e)
                        self._error = str(e)
                        self._beat = time.monotonic() + RETRY_S  # waiting here is not hanging
                        self._cond.notify_all()
                        self._cond.wait(RETRY_S)  # woken at once by close()
                    continue
                now = time.monotonic()
                with self._cond:
                    if gen != self._gen:
                        return  # came back after being given up: its picture is not the camera's now
                    self._beat = now
                    self._seq += 1
                    self._frame, self._frame_t = frame, now
                    self._drawn = (self._seq, getattr(self.overlay, "as_of", None))
                    self._size = (frame.shape[1], frame.shape[0])
                    self._format = getattr(src, "format", "")
                    self._error = None
                    if self._refocus == "running" and not getattr(src, "focusing", False):   # focused, or no such lens
                        self._refocus, self.lens = "", getattr(src, "lens", None)
                        self.focus_first = False
                    dt = now - last
                    if dt > 0:
                        self._fps_seen = 0.9 * self._fps_seen + 0.1 / dt if self._fps_seen else 1.0 / dt
                    self._cond.notify_all()
                last = now
        finally:
            if src is not None:
                try:
                    src.close()
                except Exception:  # noqa: BLE001
                    pass
                up = time.monotonic() - opened
                log.info("camera closed after %.0f s, %d pictures (%.1f per second)", up, count, count / up if up > 0 else 0.0)
            with self._cond:
                if gen != self._gen:
                    return  # the pictures are the newer thread's
                self._frame = None  # an old picture must never pass for what the camera sees now
                self._jpeg = None
                self._fps_seen = 0.0
                self._cond.notify_all()

    # -- pictures -------------------------------------------------------------------------

    def frame(self, newer_than: int = 0, timeout: float = 5.0):
        """(number, picture) of the first frame after NEWER_THAN. Raises CameraError when none comes."""
        self._want()
        end = time.monotonic() + timeout
        with self._cond:
            while self._frame is None or self._seq <= newer_than:
                left = end - time.monotonic()
                if left <= 0:
                    raise CameraError(self._error or "the camera gave no picture within %.0f s" % timeout)
                self._cond.wait(min(left, 0.5))
                self._want()  # the thread may have just ended for lack of viewers: start it again
            return self._seq, self._frame

    def fresh(self, n: int = 1, skip: int = 2, timeout: float = 8.0, held_s: float = 0.0) -> List:
        """N pictures taken from now on, after SKIP more that may still come from before (a USB camera
        hands out one or two pictures it took earlier). HELD_S: see from_now."""
        return list(itertools.islice(self.from_now(skip, timeout, held_s), n))

    def from_now(self, skip: int = 2, timeout: float = 8.0, held_s: float = 0.0) -> Iterator:
        """Pictures taken from now on, one at a time as they come, after SKIP that may still come from
        before: for a caller that decides after each picture whether it has enough. TIMEOUT counts
        from the call; a picture that does not come in time raises CameraError.

        HELD_S > 0 (with SKIP 0): the picture the camera holds already comes first, if it is no older
        than that: for a caller that knows nothing it looks for has changed meanwhile."""
        timeout *= self.patience
        self._want(timeout + IDLE_CLOSE_S)
        with self._cond:
            seq = self._seq
            held = self._frame if (held_s > 0 and skip == 0 and self._frame is not None
                                   and time.monotonic() - self._frame_t <= held_s) else None
        if held is not None:
            yield held
        asked = time.monotonic()
        end = asked + timeout
        i = 0
        while True:
            seq, f = self.frame(seq, max(0.1, end - time.monotonic()))
            # The desk test's red light is drawn from what the laser said a moment ago: on a busy computer
            # that may be from before the caller's last change, however new the picture is.
            no, as_of = self._drawn
            if skip and as_of is not None and (no != seq or as_of <= asked) and time.monotonic() < end:
                continue
            if i >= skip:
                yield f
            i += 1

    def jpeg(self, newer_than: int = 0, timeout: float = 5.0) -> Tuple[int, bytes]:
        import cv2

        seq, f = self.frame(newer_than, timeout)
        with self._cond:
            if self._jpeg is not None and self._jpeg[0] == seq:
                return self._jpeg
        ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if not ok:
            raise CameraError("the picture could not be packed as JPEG")
        out = (seq, buf.tobytes())
        with self._cond:
            self._jpeg = out
        return out

    def keep_on(self, seconds: float) -> None:
        """The camera goes on (or stays on) for this long: a picture is wanted soon, with its exposure settled."""
        self._want(seconds)

    def viewer(self, on: bool) -> None:
        """A live view opened or closed: the camera stays on while one is open."""
        with self._cond:
            self._viewers = max(0, self._viewers + (1 if on else -1))
            if not on:
                self._wanted_until = max(self._wanted_until, time.monotonic() + 1.0)

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()
            t = self._thread
        if t is not None:
            t.join(5)


def mjpeg_part(jpeg: bytes) -> bytes:
    return (b"--" + BOUNDARY.encode() + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
            + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")


def probe(indices=range(0, 6)) -> List[Dict]:
    """Which USB cameras this PC has: opens each number briefly. Not while the live view runs on one."""
    problem = opencv_problem()
    if problem:
        raise CameraError(problem)
    found = []
    for i in indices:
        src = UsbSource(i, 0, 0, 0)
        try:
            src.open()
            f = src.read()
            found.append({"device": i, "size": [int(f.shape[1]), int(f.shape[0])]})
        except CameraError:
            pass
        finally:
            src.close()
    return found
