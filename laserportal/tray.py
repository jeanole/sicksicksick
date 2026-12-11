"""Notification-area (system tray) icon for the running server: open the portal, show or hide the
terminal (console window), restart, end.

Plain Win32 through ctypes, no extra packages: it has to run in 32-bit Python 3.8 on Windows 7
inside the PyInstaller exe. The icon lives in its own thread with its own message loop; the menu
actions call back into the server, which does the actual stopping.
"""

import ctypes
import logging
import os
import sys
import threading
from ctypes import wintypes as W
from typing import Callable, Optional

log = logging.getLogger("laserportal.tray")

TEXT = {
    "de": {"open": "Portal öffnen", "restart": "Neu starten", "quit": "Beenden",
           "show_console": "Terminal anzeigen", "hide_console": "Terminal ausblenden",
           "ask_restart": "%s neu starten?\n\nEin laufender Markiervorgang wird abgebrochen.",
           "ask_quit": "%s beenden?\n\nDas Portal ist danach nicht mehr erreichbar, "
                       "ein laufender Markiervorgang wird abgebrochen."},
    "en": {"open": "Open the portal", "restart": "Restart", "quit": "End",
           "show_console": "Show the terminal", "hide_console": "Hide the terminal",
           "ask_restart": "Restart %s?\n\nA mark in progress is cancelled.",
           "ask_quit": "End %s?\n\nThe portal is no longer reachable afterwards; a mark in progress is cancelled."},
}

# Win32 constants
WM_DESTROY, WM_CLOSE, WM_NULL, WM_APP = 0x0002, 0x0010, 0x0000, 0x8000
WM_CONTEXTMENU, WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x007B, 0x0203, 0x0205
WM_TRAY = WM_APP + 1
WM_TIMER = 0x0113
RETRY_TIMER, RETRY_MS = 1, 5000  # icon refused (taskbar not ready at logon): try again
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x1, 0x2, 0x4
MF_STRING, MF_SEPARATOR = 0x0, 0x800
TPM_RIGHTBUTTON, TPM_NONOTIFY, TPM_RETURNCMD = 0x2, 0x80, 0x100
MB_YESNO, MB_ICONQUESTION, MB_DEFBUTTON2, MB_SETFOREGROUND, MB_TOPMOST = 0x4, 0x20, 0x100, 0x10000, 0x40000
IDYES = 6
IDI_APPLICATION = 32512
IMAGE_ICON, LR_LOADFROMFILE, SM_CXSMICON = 1, 0x10, 49
CMD_OPEN, CMD_RESTART, CMD_QUIT, CMD_CONSOLE = 1, 2, 3, 4
SW_HIDE, SW_SHOW, SW_RESTORE = 0, 5, 9
ICON_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend", "static", "favicon.ico")

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("hWnd", W.HWND), ("uID", W.UINT), ("uFlags", W.UINT),
                ("uCallbackMessage", W.UINT), ("hIcon", W.HICON), ("szTip", W.WCHAR * 128),
                ("dwState", W.DWORD), ("dwStateMask", W.DWORD), ("szInfo", W.WCHAR * 256),
                ("uVersion", W.UINT), ("szInfoTitle", W.WCHAR * 64), ("dwInfoFlags", W.DWORD),
                ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", W.HICON)]


def _api():
    """The Win32 functions with their signatures (needed so handles survive on 64-bit too)."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    s = ctypes.WinDLL("shell32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    sig = [
        (u.DefWindowProcW, [W.HWND, W.UINT, W.WPARAM, W.LPARAM], LRESULT),
        (u.RegisterClassW, [ctypes.POINTER(WNDCLASSW)], W.ATOM),
        (u.UnregisterClassW, [W.LPCWSTR, W.HINSTANCE], W.BOOL),
        (u.CreateWindowExW, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID], W.HWND),
        (u.DestroyWindow, [W.HWND], W.BOOL),
        (u.GetMessageW, [ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT], W.BOOL),
        (u.TranslateMessage, [ctypes.POINTER(W.MSG)], W.BOOL),
        (u.DispatchMessageW, [ctypes.POINTER(W.MSG)], LRESULT),
        (u.PostMessageW, [W.HWND, W.UINT, W.WPARAM, W.LPARAM], W.BOOL),
        (u.PostQuitMessage, [ctypes.c_int], None),
        (u.SetTimer, [W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID], ctypes.c_size_t),
        (u.KillTimer, [W.HWND, ctypes.c_size_t], W.BOOL),
        (u.RegisterWindowMessageW, [W.LPCWSTR], W.UINT),
        (u.CreatePopupMenu, [], W.HMENU),
        (u.AppendMenuW, [W.HMENU, W.UINT, ctypes.c_size_t, W.LPCWSTR], W.BOOL),
        (u.SetMenuDefaultItem, [W.HMENU, W.UINT, W.UINT], W.BOOL),
        (u.TrackPopupMenu, [W.HMENU, W.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HWND, W.LPVOID],
         ctypes.c_int),
        (u.DestroyMenu, [W.HMENU], W.BOOL),
        (u.GetCursorPos, [ctypes.POINTER(W.POINT)], W.BOOL),
        (u.SetForegroundWindow, [W.HWND], W.BOOL),
        (u.LoadIconW, [W.HINSTANCE, ctypes.c_void_p], W.HICON),
        (u.LoadImageW, [W.HINSTANCE, W.LPCWSTR, W.UINT, ctypes.c_int, ctypes.c_int, W.UINT], W.HANDLE),
        (u.GetSystemMetrics, [ctypes.c_int], ctypes.c_int),
        (u.MessageBoxW, [W.HWND, W.LPCWSTR, W.LPCWSTR, W.UINT], ctypes.c_int),
        (u.ShowWindow, [W.HWND, ctypes.c_int], W.BOOL),
        (u.IsWindowVisible, [W.HWND], W.BOOL),
        (u.IsIconic, [W.HWND], W.BOOL),
        (k.GetConsoleWindow, [], W.HWND),
        (k.GetConsoleProcessList, [ctypes.POINTER(W.DWORD), W.DWORD], W.DWORD),
        (s.ExtractIconW, [W.HINSTANCE, W.LPCWSTR, W.UINT], W.HICON),
        (s.Shell_NotifyIconW, [W.DWORD, ctypes.POINTER(NOTIFYICONDATAW)], W.BOOL),
        (k.GetModuleHandleW, [W.LPCWSTR], W.HMODULE),
        (k.GetUserDefaultUILanguage, [], W.WORD),
    ]
    for fn, args, res in sig:
        fn.argtypes, fn.restype = args, res
    return u, s, k


def windows_language() -> str:
    """'de' when Windows shows German, else 'en'."""
    try:
        return "de" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07 else "en"
    except Exception:
        return "en"


class Console:
    """The terminal (console window) this program writes to: hidden while the server runs, shown
    again from the tray menu. Everything it shows is in the log folder as well (NAME-console.log).

    own: no other program shares the window (started by a double-click or the Startup file, not
    typed into a command prompt): only then is it hidden without being asked.
    """

    def __init__(self, hwnd, user32, own: bool):
        self.hwnd, self.u, self.own = hwnd, user32, own
        self.visible = bool(user32.IsWindowVisible(hwnd))

    @classmethod
    def find(cls) -> Optional["Console"]:
        """None without a console window (not Windows, started without one). Never raises."""
        if sys.platform != "win32":
            return None
        try:
            u, _s, k = _api()
            hwnd = k.GetConsoleWindow()
            if not hwnd:
                return None
            pids = (W.DWORD * 16)()
            return cls(hwnd, u, k.GetConsoleProcessList(pids, 16) == 1)
        except Exception as e:  # noqa: BLE001 - the server runs with its window shown
            log.debug("console window not found: %s", e)
            return None

    def hide(self) -> None:
        # Twice: Windows ignores the first ShowWindow of a program that was started with a window
        # state (the Startup file's "start /min", a shortcut set to minimised).
        self.u.ShowWindow(self.hwnd, SW_HIDE)
        self.u.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False

    def show(self) -> None:
        self.u.ShowWindow(self.hwnd, SW_SHOW)
        if self.u.IsIconic(self.hwnd):  # started minimised by the Startup file
            self.u.ShowWindow(self.hwnd, SW_RESTORE)
        self.u.SetForegroundWindow(self.hwnd)
        self.visible = True

    def toggle(self) -> None:
        self.hide() if self.visible else self.show()


class TrayIcon:
    """One icon with the menu Open / Show the terminal / Restart / End. start() returns once the
    icon is shown. CONSOLE: the program's console window (Console), or None for no such menu item."""

    CLASS_NAME = "SickShitServerTray"

    def __init__(self, app_name: str, tooltip: str, on_open: Callable[[], None],
                 on_restart: Callable[[], None], on_quit: Callable[[], None], lang: Optional[str] = None,
                 console: Optional[Console] = None):
        if sys.platform != "win32":
            raise RuntimeError("the tray icon needs Windows")
        self.app_name, self.tooltip = app_name, tooltip[:127]
        self.on_open, self.on_restart, self.on_quit = on_open, on_restart, on_quit
        self.console = console
        self.t = TEXT[lang or windows_language()]
        self.hwnd = None
        self.msg_taskbar_created = None  # set after CreateWindowExW, which already calls _proc
        self._ready = threading.Event()
        self._error: Optional[BaseException] = None
        self._thread: Optional[threading.Thread] = None
        self._wndproc = WNDPROC(self._proc)  # kept on self: Windows calls it as long as the window lives

    # ---------------------------------------------------------------- public, any thread

    def start(self, timeout: float = 10.0) -> "TrayIcon":
        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise RuntimeError("tray icon did not start")
        if self._error:
            raise RuntimeError("tray icon failed: %s" % self._error)
        return self

    def close(self, timeout: float = 5.0) -> None:
        """Remove the icon (no ghost icon left in the notification area) and end its thread."""
        if self.hwnd:
            self.u.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        if self._thread:
            self._thread.join(timeout)

    # ---------------------------------------------------------------- tray thread

    def _run(self) -> None:
        try:
            self.u, self.s, k = _api()
            self.hinst = k.GetModuleHandleW(None)
            wc = WNDCLASSW(lpfnWndProc=self._wndproc, hInstance=self.hinst, lpszClassName=self.CLASS_NAME)
            if not self.u.RegisterClassW(ctypes.byref(wc)) and ctypes.get_last_error() != 1410:  # 1410: exists
                raise ctypes.WinError(ctypes.get_last_error())
            # A hidden top-level window, not a message-only one: only those get "TaskbarCreated".
            self.hwnd = self.u.CreateWindowExW(0, self.CLASS_NAME, self.app_name, 0, 0, 0, 0, 0,
                                               None, None, self.hinst, None)
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self.msg_taskbar_created = self.u.RegisterWindowMessageW("TaskbarCreated")
            self.hicon = self._load_icon()
            if not self._notify(NIM_ADD):
                # The taskbar may still be starting at logon: keep the window and its message loop,
                # and add the icon on a timer (or on "TaskbarCreated"), instead of no icon at all
                # (it is the only way to end the server, besides closing the console).
                log.warning("tray icon refused by the taskbar; trying again every %d s", RETRY_MS // 1000)
                self.u.SetTimer(self.hwnd, RETRY_TIMER, RETRY_MS, None)
        except BaseException as e:  # reported by start()
            self._error = e
            self._ready.set()
            return
        self._ready.set()
        msg = W.MSG()
        while self.u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            self.u.TranslateMessage(ctypes.byref(msg))
            self.u.DispatchMessageW(ctypes.byref(msg))
        self.u.UnregisterClassW(self.CLASS_NAME, self.hinst)

    def _load_icon(self):
        # The program icon (also the favicon), at the size Windows uses in the notification area.
        size = self.u.GetSystemMetrics(SM_CXSMICON) or 16
        h = self.u.LoadImageW(None, ICON_FILE, IMAGE_ICON, size, size, LR_LOADFROMFILE)
        if h:
            return h
        if getattr(sys, "frozen", False):  # the exe's own icon
            h = self.s.ExtractIconW(self.hinst, sys.executable, 0)
            if h and h != 1:
                return h
        return self.u.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))

    def _notify(self, action: int) -> bool:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd, nid.uID = self.hwnd, 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage, nid.hIcon, nid.szTip = WM_TRAY, self.hicon, self.tooltip
        return bool(self.s.Shell_NotifyIconW(action, ctypes.byref(nid)))

    def _proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = lparam & 0xFFFF
                if event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._menu()
                elif event == WM_LBUTTONDBLCLK:
                    self._do(CMD_OPEN)
                return 0
            if msg == WM_TIMER and wparam == RETRY_TIMER:
                if self._notify(NIM_ADD):
                    self.u.KillTimer(hwnd, RETRY_TIMER)
                    log.info("tray icon added")
                return 0
            if msg == WM_CLOSE:
                self._notify(NIM_DELETE)
                self.u.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                self.hwnd = None
                self.u.PostQuitMessage(0)
                return 0
            if self.msg_taskbar_created and msg == self.msg_taskbar_created:  # Explorer restarted: add it again
                if self._notify(NIM_ADD):
                    self.u.KillTimer(hwnd, RETRY_TIMER)
                return 0
        except Exception:
            log.exception("tray icon")
        return self.u.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _menu(self) -> None:
        menu = self.u.CreatePopupMenu()
        try:
            self.u.AppendMenuW(menu, MF_STRING, CMD_OPEN, self.t["open"])
            if self.console is not None:
                self.u.AppendMenuW(menu, MF_STRING, CMD_CONSOLE,
                                   self.t["hide_console" if self.console.visible else "show_console"])
            self.u.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            self.u.AppendMenuW(menu, MF_STRING, CMD_RESTART, self.t["restart"])
            self.u.AppendMenuW(menu, MF_STRING, CMD_QUIT, self.t["quit"])
            self.u.SetMenuDefaultItem(menu, CMD_OPEN, False)
            pt = W.POINT()
            self.u.GetCursorPos(ctypes.byref(pt))
            self.u.SetForegroundWindow(self.hwnd)  # else the menu does not close when clicking elsewhere
            cmd = self.u.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_NONOTIFY | TPM_RETURNCMD,
                                        pt.x, pt.y, 0, self.hwnd, None)
            self.u.PostMessageW(self.hwnd, WM_NULL, 0, 0)
        finally:
            self.u.DestroyMenu(menu)
        if cmd:
            self._do(cmd)

    def _ask(self, key: str) -> bool:
        flags = MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_SETFOREGROUND | MB_TOPMOST
        answer = self.u.MessageBoxW(None, self.t[key] % self.app_name, self.app_name, flags)
        log.warning("tray: %s answered %s", key, {IDYES: "yes", 7: "no"}.get(answer, answer))
        return answer == IDYES

    def _do(self, cmd: int) -> None:
        if cmd == CMD_OPEN:
            self.on_open()
        elif cmd == CMD_CONSOLE and self.console is not None:
            self.console.toggle()
        elif cmd == CMD_RESTART and self._ask("ask_restart"):
            log.warning("restart chosen in the tray menu")
            self.on_restart()
        elif cmd == CMD_QUIT and self._ask("ask_quit"):
            log.warning("end chosen in the tray menu")
            self.on_quit()
