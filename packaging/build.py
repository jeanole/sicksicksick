"""Build the laser PC program folder with PyInstaller.

    pip install -e . pyinstaller
    python packaging/build.py            -> dist/LaserPortal/ (laserportal.exe + docs)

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
    for mod in ("fastapi", "uvicorn", "httpx", "multipart"):
        __import__(mod)
    os.chdir(ROOT)
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--console",
        "--name", "laserportal",
        "--paths", ROOT,                          # find the package source, also with an editable install
        "--distpath", os.path.join("build", "dist"),
        "--workpath", os.path.join("build", "pyinstaller"),
        "--specpath", os.path.join("build", "pyinstaller"),
        "--collect-submodules", "laserportal",
        "--collect-data", "laserportal",          # the browser front-end (backend/static)
        "--collect-submodules", "uvicorn",        # uvicorn picks its loop/protocol modules at run time
        "--hidden-import", "multipart",
        "--hidden-import", "python_multipart",
        "--add-data", os.path.join(ROOT, "tools", "smoke_test.py") + SEP + "tools",
        os.path.join(ROOT, "packaging", "entry.py"),
    ])
    out = os.path.join("dist", "LaserPortal")
    shutil.rmtree(out, ignore_errors=True)
    shutil.move(os.path.join("build", "dist", "laserportal"), out)  # laserportal.exe directly in LaserPortal\
    docs = os.path.join(out, "docs")
    os.makedirs(docs, exist_ok=True)
    for f in ("operator-guide.md", "milestone1-record.md", "sdk-notes.md"):
        shutil.copy(os.path.join("docs", f), docs)
    shutil.copy(os.path.join("packaging", "LIESMICH.txt"), out)
    print("built: %s" % os.path.abspath(out))


if __name__ == "__main__":
    main()
