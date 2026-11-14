"""Build the laser PC program folder with PyInstaller.

    pip install ".[backend]" pyinstaller
    python packaging/build.py [--zip]    -> dist/LaserPortal/ (laserportal.exe + docs)
                                            --zip: also release/LaserPortal-<version>-win32.zip + .sha256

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
    if "--zip" in sys.argv:
        import hashlib

        from laserportal import __version__

        os.makedirs("release", exist_ok=True)
        base = os.path.join("release", "LaserPortal-%s-win32" % __version__)
        zip_path = shutil.make_archive(base, "zip", "dist", "LaserPortal")
        digest = hashlib.sha256(open(zip_path, "rb").read()).hexdigest()
        with open(zip_path + ".sha256", "w") as f:
            f.write("%s  %s\n" % (digest, os.path.basename(zip_path)))
        print("zip: %s\nsha256: %s" % (os.path.abspath(zip_path), digest))


if __name__ == "__main__":
    main()
