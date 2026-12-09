#!/bin/bash
# Build sickshitserver.exe on Linux (no GitHub build): 32-bit Windows Python 3.8 under Wine.
#
#   packaging/build_windows_with_wine.sh            build + test -> release/SickShitServer-<version>-win32.zip
#
# Needs: wine (32-bit), xvfb, curl; i686-w64-mingw32-gcc for the stand-in DLL used by the test.
# Python 3.8 is the last version for Windows 7; MarkEzd.dll is 32-bit.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export WINEPREFIX="${WINEPREFIX:-$HOME/.wine32}" WINEARCH=win32 WINEDEBUG=-all
CA="${PIP_CERT_FILE:-/root/.ccr/ca-bundle.crt}"        # proxy CA, if downloads go through one
[ -f "$CA" ] && export PIP_CERT="Z:${CA//\//\\}" SSL_CERT_FILE="Z:${CA//\//\\}"
export PIP_DISABLE_PIP_VERSION_CHECK=1
PY='C:\Python38\python.exe'
WROOT="Z:${ROOT//\//\\}"
wpy() { wine "$PY" "$@" < /dev/null 2>&1 | cat; }   # Windows Python needs real stdio handles

if [ ! -f "$WINEPREFIX/drive_c/Python38/python.exe" ]; then
  echo "== Wine prefix and Python 3.8.10 (32-bit)"
  xvfb-run -a wineboot -i >/dev/null 2>&1
  tmp=$(mktemp -d)
  curl -sSfL -o "$tmp/py.exe" https://www.python.org/ftp/python/3.8.10/python-3.8.10.exe
  xvfb-run -a wine "$tmp/py.exe" /quiet InstallAllUsers=0 'TargetDir=C:\Python38' Include_test=0 \
    Include_doc=0 Include_launcher=0 Include_tcltk=0 PrependPath=0 >/dev/null 2>&1
  rm -rf "$tmp"
fi

echo "== dependencies"
# grep may print nothing (pip -q): its status is ignored, pip's is not (pipefail stops the build).
wpy -m pip install -q "$WROOT[backend,camera]" pyinstaller "frida==17.15.5" \
  | { grep -v "not on PATH\|Consider adding" || true; }
VERSION=$(wpy -c "import laserportal; print(laserportal.__version__)" | tr -d '\r' | grep -E '^[0-9]+(\.[0-9]+)+$' | tail -1)
[ -n "$VERSION" ] || { echo "could not read the version"; exit 1; }   # Wine may print warnings first

echo "== build $VERSION"
rm -rf "$ROOT/dist" "$ROOT/build"
# Only the summary is shown, with the camera line ("built WITHOUT OpenCV" must not go unseen);
# on failure the end of the output says why.
BUILD_LOG=$(mktemp)
if ! wpy "$WROOT\\packaging\\build.py" > "$BUILD_LOG"; then
  tail -n 40 "$BUILD_LOG"; echo "packaging/build.py failed"; exit 1
fi
grep -E "Build complete|built:|camera:|ERROR" "$BUILD_LOG" || true
rm -f "$BUILD_LOG"
test -f "$ROOT/dist/SickShitServer/sickshitserver.exe"
rm -rf "$ROOT/release" && mkdir -p "$ROOT/release"
cp -r "$ROOT/dist/SickShitServer" "$ROOT/release/SickShitServer"     # clean copy, before the test touches dist

echo "== test the exe against the stand-in DLL"
fake="$ROOT/build/fake"
mkdir -p "$fake"
i686-w64-mingw32-gcc -O2 -Wall -Wextra -Werror -shared -static-libgcc -o "$fake/MarkEzd.dll" \
  "$ROOT/tests/fake_markezd/MarkEzd.c"
wpy "$WROOT\\packaging\\ci_exe_test.py" "$WROOT\\dist\\SickShitServer" "Z:${fake//\//\\}" | tee "$ROOT/release/exe-test.log" \
  | grep -E "^===|PASSED|FAILED"
grep -q "ALL EXE CHECKS PASSED" "$ROOT/release/exe-test.log"

echo "== zip"
ZIP="SickShitServer-$VERSION-win32.zip"
(cd "$ROOT/release" && python3 -c "
import shutil; shutil.make_archive('SickShitServer-$VERSION-win32', 'zip', '.', 'SickShitServer')" \
  && sha256sum "$ZIP" > "$ZIP.sha256")
echo "release/$ZIP"; cat "$ROOT/release/$ZIP.sha256"
