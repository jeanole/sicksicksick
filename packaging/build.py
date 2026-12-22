"""Build the laser PC program folder with PyInstaller.

    pip install ".[backend]" pyinstaller
    python packaging/build.py [--zip] [--with-sniffer]
                                         -> dist/SickShitServer/ (sickshitserver.exe + docs)
                                            --zip: also release/SickShitServer-<version>-win32.zip + .sha256
                                            --with-sniffer: also sic-sniffer\\sic-sniffer.exe (not in the
                                            releases; needs: pip install "frida==17.15.5")

On Windows: packaging\build_windows.cmd does all of it. On Linux: packaging/build_windows_with_wine.sh.

On the build server this runs in 32-bit Python 3.8 (MarkEzd.dll is 32-bit; 3.8 is the
last Python for Windows 7).
"""

import os
import shutil
import sys

import PyInstaller.__main__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEP = ";" if sys.platform == "win32" else ":"


def main() -> None:
    # Everything the exe needs must be installed here, or PyInstaller silently leaves it out.
    for mod in ("fastapi", "uvicorn", "httpx", "multipart", "ezdxf"):
        __import__(mod)
    # The camera is optional: with OpenCV installed here the exe can use one, without it the exe
    # says "OpenCV is not installed" on the Station screen.
    camera_args = []
    try:
        import cv2  # noqa: F401

        camera_args = ["--hidden-import", "cv2"]  # PyInstaller's own cv2 hook brings its binaries and numpy
        print("camera: OpenCV %s goes into the exe" % cv2.__version__)
    except Exception as e:  # noqa: BLE001 - not installed, or it does not load on this machine
        print("camera: built WITHOUT OpenCV (%s); pip install \".[camera]\" to include it" % e)
    os.chdir(ROOT)
    out = os.path.join("dist", "SickShitServer")
    exe = os.path.join(out, "sickshitserver.exe")
    if os.path.exists(exe):
        # A running exe cannot be deleted (renaming its folder still works, so that is no test).
        # Check first: deleting the folder around a running program leaves a broken mix behind.
        try:
            os.remove(exe)
        except OSError:
            sys.exit("%s is running: end it (tray icon > End), then build again." % exe)
    if os.path.exists(out):
        shutil.rmtree(out)
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--console",
        "--name", "sickshitserver",
        "--icon", os.path.join(ROOT, "laserportal", "backend", "static", "favicon.ico"),  # packaging/make_icon.py
        "--paths", ROOT,                          # find the package source, also with an editable install
        "--distpath", os.path.join("build", "dist"),
        "--workpath", os.path.join("build", "pyinstaller"),
        "--specpath", os.path.join("build", "pyinstaller"),
        "--collect-submodules", "laserportal",
        "--collect-data", "laserportal",          # the browser front-end (backend/static)
        "--collect-submodules", "uvicorn",        # uvicorn picks its loop/protocol modules at run time
        "--hidden-import", "multipart",
        "--hidden-import", "python_multipart",
        "--collect-submodules", "ezdxf",          # DXF import: ezdxf loads entity and addon modules by name
        "--add-data", os.path.join(ROOT, "tools", "smoke_test.py") + SEP + "tools",
        *camera_args,
        os.path.join(ROOT, "packaging", "entry.py"),
    ])
    shutil.move(os.path.join("build", "dist", "sickshitserver"), out)  # sickshitserver.exe directly in SickShitServer\
    docs = os.path.join(out, "docs")
    os.makedirs(docs, exist_ok=True)
    for f in ("operator-guide.md", "milestone1-record.md", "sdk-notes.md"):
        shutil.copy(os.path.join("docs", f), docs)
    shutil.copy(os.path.join("packaging", "LIESMICH.txt"), out)
    shutil.copy("LICENSE.md", out)  # PolyForm Noncommercial: must travel with every copy
    if "--with-sniffer" in sys.argv:
        build_sniffer(out)
    print("built: %s" % os.path.abspath(out))
    if "--zip" in sys.argv:
        import hashlib

        from laserportal import __version__

        os.makedirs("release", exist_ok=True)
        base = os.path.join("release", "SickShitServer-%s-win32" % __version__)
        zip_path = shutil.make_archive(base, "zip", "dist", "SickShitServer")
        digest = hashlib.sha256(open(zip_path, "rb").read()).hexdigest()
        with open(zip_path + ".sha256", "w", newline="\n") as f:  # LF: 'sha256sum -c' reads CR as part of the name
            f.write("%s  %s\n" % (digest, os.path.basename(zip_path)))
        print("zip: %s\nsha256: %s" % (os.path.abspath(zip_path), digest))


def build_sniffer(out: str) -> None:
    """tools/sic_sniffer.py as SickShitServer\\sic-sniffer\\sic-sniffer.exe: its own program, so an
    antivirus that objects to Frida blocks only the sniffer, never the server."""
    try:
        import frida  # noqa: F401
    except ImportError:
        sys.exit("--with-sniffer needs Frida: pip install \"frida==17.15.5\"")
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--console",
        "--name", "sic-sniffer",
        "--distpath", os.path.join("build", "dist"),
        "--workpath", os.path.join("build", "pyinstaller-sniffer"),
        "--specpath", os.path.join("build", "pyinstaller-sniffer"),
        "--collect-all", "frida",
        os.path.join(ROOT, "tools", "sic_sniffer.py"),
    ])
    shutil.move(os.path.join("build", "dist", "sic-sniffer"), os.path.join(out, "sic-sniffer"))
    # Double-click files. Each keeps its window open if the sniffer was killed (an antivirus, a crash),
    # which the sniffer's own "Press Enter" cannot do.
    cmds = {
        # Start SIC Laser PC from the sniffer (--spawn): also logs its start-up.
        "sniff-from-start.cmd": ("Starts SIC Laser PC itself and logs from its very start", "--spawn"),
        # Tests for a SIC Laser PC that ends when the sniffer attaches (LIESMICH.txt).
        "test-1-connect-only.cmd": ("Connects to the running SIC Laser PC, hooks nothing", "--hooks none"),
        "test-2-ports-only.cmd": ("Connects and hooks only the port reads and writes", "--hooks ports"),
    }
    for name, (what, args) in cmds.items():
        with open(os.path.join(out, "sic-sniffer", name), "w", newline="\r\n") as f:
            f.write('@echo off\nrem %s (LIESMICH.txt).\n"%%~dp0sic-sniffer.exe" %s\n'
                    'if errorlevel 1 pause\n' % (what, args))


if __name__ == "__main__":
    main()
