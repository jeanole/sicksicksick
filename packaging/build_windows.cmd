@echo off
rem Build sickshitserver.exe natively on Windows (no Wine, no GitHub).
rem Needs 32-bit Python 3.8 (MarkEzd.dll is 32-bit; 3.8 is the last Python for Windows 7):
rem   https://www.python.org/ftp/python/3.8.10/python-3.8.10.exe  (the "Windows installer (32-bit)")
rem Result: dist\SickShitServer\sickshitserver.exe and release\SickShitServer-<version>-win32.zip
setlocal
cd /d "%~dp0\.."
py -3.8-32 -c "import struct; assert struct.calcsize('P') == 4" 2>nul
if errorlevel 1 (
  echo 32-bit Python 3.8 not found. Install python-3.8.10.exe ^(32-bit^) from python.org, then run this again.
  exit /b 1
)
if not exist build\venv32\Scripts\python.exe py -3.8-32 -m venv build\venv32 || exit /b 1
build\venv32\Scripts\python -m pip install -q --disable-pip-version-check ".[backend,camera]" pyinstaller "frida==17.15.5" || exit /b 1
build\venv32\Scripts\python packaging\build.py --zip || exit /b 1
echo.
echo Done. Try it:  dist\SickShitServer\sickshitserver.exe
