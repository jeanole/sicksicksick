# EzCad2 SDK (MarkEzd.dll) – what the project relies on

Sources (page numbers are PDF pages). The two manuals and the DLL are Beijing JCZ's and are not
included in this repository; the manuals circulate under the Scribd numbers given.
- **2018 manual**: *Explain for SDK*, Beijing JCZ, 47 pages,
  created 23 Aug 2018 (circulates as "Ezcad2 SDK Manual", Scribd document 642490283). The XLbox was built in 2018.
- **2009 manual**: *Dynamic Link Library for developing software*,
  23 pages, created 3 Apr 2009 (Scribd document 219503961). Has no `lmc1_StopMark` and no `lmc1_GetTextByName`.
- A public copy of `MarkEzdDll.h`: [9825145914/fop3d](https://github.com/9825145914/fop3d/blob/master/MarkEzdDll.h),
  undated, between the two: has `lmc1_GetTextByName`, no `lmc1_StopMark`.

- A real `MarkEzd.dll` (built 2016-03-01): [`vendor/ezcad/`](../vendor/ezcad/README.md). It exports all functions
  below including `lmc1_StopMark`, is cdecl and Unicode (checked from the binary, not on the board).

The DLL in `vendor/ezcad/` is the one used with this laser (confirmed by the owner, 27 Nov 2026).
Where it and a manual disagree, the DLL is right: `tests/test_vendor_dll.py` checks every function
the agent calls is exported, and the pen calls' argument sizes against its code. The agent copes
with the optional functions missing, but without `lmc1_StopMark` the Stop button cannot work.

| Function | Manual definition | Page | Used for |
| --- | --- | --- | --- |
| `lmc1_Initial` | `int lmc1_Initial(TCHAR* strEzCadPath, BOOL bTestMode, HWND hOwenWnd)` | 2 | connect |
| `lmc1_Close` | `int lmc1_Close()` | 3 | release, reset |
| `lmc1_LoadEzdFile` | `int lmc1_LoadEzdFile(TCHAR* strFileName)` | 7 | load job / inspect template |
| `lmc1_GetEntityCount` | `int lmc1_GetEntityCount()` – returns the count | 10 | list text objects |
| `lmc1_GetEntityName` | `int lmc1_GetEntityName(int nEntityIndex, TCHAR szEntName[256])` | 10 | list text objects |
| `lmc1_ChangeTextByName` | `int lmc1_ChangeTextByName(TCHAR* strTextName, TCHAR* strTextNew)` | 15 | fill fields |
| `lmc1_GetTextByName` | `int lmc1_GetTextByName(TCHAR* strTextName, TCHAR* strEntText[256])` | 15 | tell text objects apart (not in 2009) |
| `lmc1_RedLightMark` | `int lmc1_RedLightMark()` | 6 | red-light preview |
| `lmc1_Mark` | `int lmc1_Mark(BOOL bFlyMark)` – "will not return back until marking complete" | 4 | mark |
| `lmc1_StopMark` | `int lmc1_StopMark()` – "stop laser shoot or red light" | 6 | Stop (2018 manual only; not in 2009 or the header copy) |
| `lmc1_SetRotateMoveParam` | `void lmc1_SetRotateMoveParam(double dMoveX, double dMoveY, double dCenterX, double dCenterY, double dRotateAng)` – "all of the objects in database are rotated around the appointed center, and then move some distance" | 3 | several plates per run (2018 only) |
| `lmc1_GetEntSize` | `int lmc1_GetEntSize(TCHAR* pEntName, double& dMinx, double& dMiny, double& dMaxx, double& dMaxy, double& dZ)` | 8 | centre of the plate, for rotating the alignment; object boxes for the layout warnings and the template preview (2018 only) |
| `lmc1_ReadPort` | `int lmc1_ReadPort(WORD& data)` | 14 | door input |
| `lmc1_SetEntityName` | `int lmc1_SetEntityName(int nEntityIndex, TCHAR* pEntName)` | 11 | template upload: name unnamed text objects T1, T2, … (optional) |
| `lmc1_GetPenNumberFromEnt` | `int lmc1_GetPenNumberFromEnt(TCHAR* sPenName)` (the argument is the object name) – returns the pen number 0–255, not an error code | 24 | pens used in a template, offered for a DXF import (optional) |
| `lmc1_SaveEntLibToFile` | `int lmc1_SaveEntLibToFile(TCHAR* strFileName)` | 8 | test template; save a named template; save a DXF import (optional) |
| `lmc1_GetPenParam` | as in the DLL, not the manual: `int lmc1_GetPenParam(int nPenNo, int* nMarkLoop, double* dMarkSpeed, double* dPowerRatio, double* dCurrent, int* nFreq, double* dQPulseWidth, int* nStartTC, int* nLaserOffTC, int* nEndTC, int* nPolyTC, double* dJumpSpeed, int* nJumpPosTC, int* nJumpDistTC, double* dEndComp, double* dAccDist, double* dPointTime, BOOL* bPulsePointMode, int* nPulseNum, double* dFlySpeed)` | 19 | a template's pens, shown in the portal (optional) |
| `lmc1_SetPenParam` | the same settings as values (manual: references) | 21 | a pen changed for one run at the station (only with `laser.pen_adjust`); the smoke test's round trip |
| `lmc1_GetPenDisableState` | `int lmc1_GetPenDisableState(int nPenNo, BOOL* bDisableMark)` (manual: `BOOL` by value) | 23 | pen switched off in the .ezd (optional) |
| `lmc1_GetPenName` | `int lmc1_GetPenName(int nPenNo, TCHAR szPenName[256])` (not in the manual; read from the DLL) | – | pen name (optional) |
| `lmc1_AddFileToLib` | `int lmc1_AddFileToLib(TCHAR* pFileName, TCHAR* pEntName, double dPosX, double dPosY, double dPosZ, int nAlign, double dRatio, int nPenNo, BOOL bHatchFile)` – "ezd, dxf, dst, plt, ai, bmp, jpg, tga, png, gif, tiff" | 33 | DXF → template (optional) |
| `lmc1_RedLightMarkContour` | `int lmc1_RedLightMarkContour()` – "the preview looks like marking result" | 6 | red light: shapes instead of the frame (optional) |
| `lmc1_RedLightMarkByEnt` | `int lmc1_RedLightMarkByEnt(TCHAR* strEntName, BOOL bContour)` | 6 | red light of one object, its shape or its box (optional) |
| `lmc1_MarkEntity` | `int lmc1_MarkEntity(TCHAR* strEntName)` – blocks like `lmc1_Mark` | 4 | mark one object only (optional) |
| `lmc1_IsVarText` | as in the DLL (not in the manuals): `int lmc1_IsVarText(TCHAR* strTextName, int* bVar)` | – | serial/date objects found on upload (optional) |
| `lmc1_EntityIsBarcode` | as in the DLL: `int lmc1_EntityIsBarcode(TCHAR* strEntName)` – returns 1 or 0, not an error code | – | barcode objects found on upload (optional) |
| `lmc1_GetTextEntParam2` | `int lmc1_GetTextEntParam2(TCHAR* strTextName, TCHAR sFontName[256], double& dCharHeight, double& dCharWidth, double& dCharAngle, double& dCharSpace, double& dLineSpace, double& dSpaceWidth, BOOL& bEqualCharWidth)` | 19 | font and size of each field on the Templates screen (optional) |
| `lmc1_GetFontRecordCount`, `lmc1_GetFontRecord` | `int (int& nFontNum)`; `int (int nFontIndex, TCHAR szFontName[256], DWORD& dwFontAttrib)` – the index by value, not `int&` as printed | 15–16 | fonts SIC Laser PC knows: warning for a field in an unknown font (optional) |
| `lmc1_IsLaserReady`, `lmc1_GetBoardType`, `lmc1_GetCardSN` | as in the DLL: `int (int* out)` each | – | Station screen: laser source ready, board type and number (optional) |
| `lmc1_IsDemoState` | as in the DLL: `int lmc1_IsDemoState()` – 1 = no licence | – | Station screen warning (optional) |
| `lmc1_GetPenColor` | as in the DLL: `int lmc1_GetPenColor(int nPenNo, int* clr)` – a COLORREF | – | pen colour (optional) |
| `lmc1_GetPenParam2` | `int lmc1_GetPenParam2(int nPenNo, int*, double*, double*, double*, int*, double* dQPulseWidth, int*, int*, int*, int*, double*, int*, int*, double* dPointTime, int* nSpiWave, BOOL* bWobbleMode, double* dWobbleDiameter, double* dWobbleDist)` – order and widths checked in the DLL | 20 | wobble and SPI wave, shown (optional) |
| `lmc1_SetPenDisableState` | `int lmc1_SetPenDisableState(int nPenNo, BOOL bDisableMark)` | 24 | a pen switched off for one run (optional, `laser.pen_adjust`) |
| `lmc1_MarkLine`, `lmc1_MarkPoint` | `int (double x1, double y1, double x2, double y2, int pen)`; `int (double x, double y, double delay, int pen)` | 5 | test burns (optional) |
| `lmc1_MarkCrossLines` | as in the DLL: `int lmc1_MarkCrossLines(int n, double pts[n][2], double dHalfLen)` | – | test crosses to measure the field (optional) |
| `lmc1_MarkStdCheckLines` | as in the DLL: `int lmc1_MarkStdCheckLines()` | – | the DLL's check pattern (optional) |

Facts taken from the manual:

- **Strings:** "The entire TCHAR object in MarkEzd.dll must be UNICODE." (both manuals, p. 2) → `string_encoding: "unicode"`.
- **Owner window:** `hOwenWnd` is "the window that has the focus. It is used to check the user's
  stop messages." (both manuals, p. 2). The agent passes the desktop window; `--owner-window none` in the smoke
  test tries NULL (error 13 `LMC1_ERR_OWENWNDNULL` if refused).
- **Serial numbers:** `lmc1_TextResetSn(TCHAR* pTextName)` exists (2018, p. 15), so text objects can be
  serial counters run by the DLL. Spec section 7: such objects block template activation. Which objects
  they are comes from `lmc1_IsVarText` (below), so the admin no longer has to confirm it per field.
- **Preview:** `lmc1_GetPrevBitmap` returns an MFC `CBitmap*` (p. 7) – not used; the agent
  previews the values instead.
- **`lmc1_IsMarking`** returns C++ `bool` (2018, p. 6) – not used.
- **Calling convention:** not stated. The manual's example (p. 41) loads functions through
  function-pointer typedefs; the public header declares those without a convention, i.e. cdecl.
  → `calling_convention: "cdecl"`. Tested in CI against the stand-in DLL on 32-bit Windows
  (Python 3.8 and 3.12): a **wrong setting still gives correct results in both directions**,
  because CPython calls through libffi, which restores the stack after every call. So the
  setting matters little in practice; keep it matching the header anyway.
- **Crashes:** an access violation inside the DLL does not end the process: ctypes turns it into
  `OSError("exception: access violation ...")`. The agent treats that as a crash and kills the
  driver process, so the next call never reaches a DLL with corrupt memory.
- **Several plates per run:** the agent treats `lmc1_SetRotateMoveParam` as an absolute
  transform for the next mark (rotation 0). Whether it is absolute or adds up is not stated:
  the smoke test's layout step checks it on the real DLL. Without the function the portal marks
  plates one at a time.
- **Alignment:** the same `lmc1_SetRotateMoveParam` call carries the operator's nudges: the
  shift is added to the plate's place, the rotation (radians in the SDK, degrees in the portal)
  turns about the plate's centre from `lmc1_GetEntSize`. CI checks the radians against the
  stand-in DLL; whether the real DLL rotates about the given centre is checked on site.
- **No motorised axes** on this XLbox (answered 14 Nov 2026): the axis functions (p. 39–40) are
  not used.
- **Template upload (naming):** an unnamed object can only be asked by name (`lmc1_GetTextByName`,
  `lmc1_GetEntSize`, `lmc1_GetPenNumberFromEnt`), so the agent names it with `lmc1_SetEntityName`
  first: a text object keeps the name (T1, T2, … skipping names in use), any other object gets `""`
  back. With names given, the file is saved (`lmc1_SaveEntLibToFile`) and becomes the version; the
  file as uploaded is kept next to it as `<file>.orig` first. A version that has marked parts is
  never saved over: "read again" then only reads, and says how many text objects are unnamed.
  **Not verified on the board:** that `lmc1_SetEntityName(i, "")` really clears a name, and that a
  saved file keeps everything else (fonts, pens, hatch). The smoke test's template editing step checks both.
- **DXF import:** `lmc1_AddFileToLib` into the loaded base template, then `lmc1_SaveEntLibToFile` to a
  new file. Taken from the manual, **not verified on the board**: `nAlign` uses the text numbering
  (p. 30: 0 bottom left … 8 centre) about the file's bounding box; the DXF's numbers are read as mm
  whatever `$INSUNITS` says (the portal suggests scale 25.4 for inch drawings); the hatch uses
  the DLL's current hatch settings. The smoke test (`--dxf drawing.dxf`) logs where the drawing landed.
  The portal reads the DXF itself first (ezdxf) and warns about texts, splines, dimensions, fills,
  images and 3D objects, which EzCad tends to drop. `lmc1_MoveEnt`, `lmc1_ScaleEnt`, `lmc1_HatchEnt`,
  `lmc1_ChangeEntPenNo` and `lmc1_DeleteEnt` exist in the DLL but are not needed: `lmc1_AddFileToLib`
  takes position, scale, pen and hatch itself.
- Error codes 0–19 (both manuals, p. 1–2) match `ERROR_NAMES` in `laserportal/agent/drivers/ezcad.py`.

## Pen parameters

The `MarkEzd.dll` in `vendor/ezcad/` is the one that drives this laser, so where it and a manual
disagree, the DLL is right. It was built in 2016, which is older than the 2018 manual. The
findings below come from disassembling it (capstone, 27 Nov 2026), not from running it on the board.
`tests/test_vendor_dll.py` checks the argument sizes in `C_SIGS` against its code on every test run.

The agent reads the pens the template's objects use whenever it reads a template
(`EzCadDriver.pen`, stored with the version), and the portal shows them on the template screen,
says what changed against the previous version (also in the change log) and warns about a pen
that is switched off.

**Changing a pen for one run** (`EzCadDriver.set_pen`, `Controller.set_pens`): after a job is
loaded, the station may change power, speed, frequency and loops within ranges the admin set per
template and pen, and within hard limits (`laserportal/common/pens.py`). The agent writes the
whole pen with `lmc1_SetPenParam` into the loaded copy and never saves it, so the next
`lmc1_LoadEzdFile` brings the file's values back. Not while the red light runs (the loop holds
the DLL), and not for a pen switched off in the file (writing would switch it on). Each attempt
records the values used, and the mark log's note says so. **Off by default** (`laser.pen_adjust`
false): switch it on only after the smoke test's pen step (read, write the same values back,
read again) reported the signatures right on the board.

- **The pens are stored in the .ezd file.** On `lmc1_LoadEzdFile` the 2018 manual (p. 7) says the
  user does not need to set process parameters, because they are loaded from the template
  file. Each object only refers to a pen number (0–255). `lmc1_SaveEntLibToFile` writes the pens
  back into the file. So power, speed and frequency belong to a template version.
  SIC Laser PC's own library of named settings, `PARAM\MarkParam.lib`, is a separate file in a format we don't know.
- **`lmc1_GetPenParam`**: pen number, then 19 pointers (80 bytes of arguments, cdecl), in the
  order the manual gives, **except that the Q-pulse width is a `double*`**. The manual says `int&`,
  but the DLL writes 8 bytes there, so an `int` would be overwritten past its end.
- **`lmc1_SetPenParam` takes values, not references** (both manuals show `int&`/`double&`, wrongly):
  20 arguments, 116 bytes. Types in order: `int nPenNo, int nMarkLoop, double dMarkSpeed,
  double dPowerRatio, double dCurrent, int nFreq, double dQPulseWidth, int nStartTC,
  int nLaserOffTC, int nEndTC, int nPolyTC, double dJumpSpeed, int nJumpPosTC, int nJumpDistTC,
  double dEndComp, double dAccDist, double dPointTime, BOOL bPulsePointMode, int nPulseNum,
  double dFlySpeed`. It writes the same fields `lmc1_GetPenParam` reads, so a read followed by a
  write of the same values should change nothing. The smoke test must confirm this on the board before anything writes pens.
- **Side effect of `lmc1_SetPenParam`:** it also clears two pen flags, "pen disabled" and "use
  default parameters". `lmc1_GetPenParam4` reports these as `bDisableMark` and `bUseDefParam`. Writing a
  pen therefore switches a disabled pen back on.
- **`lmc1_GetPenParam4`** also gives the pen's name (`TCHAR[256]`), its colour and those two flags. When
  `bUseDefParam` is set, it runs extra code that wasn't traced. It may take default values from
  somewhere else, so check this flag before trusting the numbers. Its argument list doesn't match
  the manual's (the DLL reads about 30 arguments, the manual lists 32) and was not mapped further:
  the agent does not use it. Name and the "disabled" flag come from
  `lmc1_GetPenName` and `lmc1_GetPenDisableState` instead; "use default parameters" is not read.
- **`lmc1_GetPenNumberFromEnt`** returns -1 when it fails (an object not found), never an error code
  that could pass for a pen number.
- Errors: 15 `PENNO` for a pen number outside 0–255, 19 `STATUE` while the DLL is busy, 11 when it is not initialised.

## Station extras (27 Nov 2026)

Red-light modes, marking one object, serial and barcode detection, font settings, board status,
the lens field size, pen colour and wobble, pens off for a run, and test burns. All these calls are
optional: without one, the portal leaves that feature out. The calls the 2018 manual does not
document were read from the laser's own DLL with capstone. CI checks every new function against the
stand-in DLL; `tests/test_vendor_dll.py` checks the argument sizes against the real one. **None has
run on the board yet.** The smoke test's extras step (`tools/smoke_test.py`) checks them there: read-only first,
then each red-light, mark and burn step after its own question.

- **`lmc1_IsVarText(name, int*)`** looks up the named top-level object. Text objects have type 0x800.
  It copies the object's variable-text flag (offset 0x1F4) through the pointer. It returns 16
  `NOTTEXT` for other objects, 18 `NOFINDENT` for unknown names, 19 while marking. The agent
  reports the flag as `TextObject.variable`, and the portal stores it as the field's serial/date
  flag. **To confirm on the board:** the flag is set exactly for serial and date objects.
- **`lmc1_EntityIsBarcode(name)`** returns 1 for a text object (type 0x800 or 0x200) whose font has
  `FONTATB_BCF` (8): that is how EzCad2 makes codes. It cannot tell Data Matrix from QR, and the
  manual's `lmc1_GetBarcodeParam` is not in this DLL. So the portal only warns when a barcode
  field is still of kind "text".
- **`lmc1_GetTextEntParam2`** copies the font name with `wcscpy`, with no length limit. The agent
  passes a 1024-character buffer.
- **`lmc1_IsLaserReady(int*)`** writes `CLmcDev::CheckLaserState(0)` through the pointer. What the
  board counts as "ready" (key switch, interlock, warm-up) is not known. Marking is blocked on it
  only with `laser.require_laser_ready`, which is off by default.
- **`lmc1_GetFiberState(WORD*)`** calls `IPG_GetStateMO_AP`, which only works with an IPG laser source.
  It is not used: the laser source of this XLbox is not known.
- **Lens field size:** no exported function returns it. `lmc1_GetDevCfg` copies a 12 820-byte `LmcCfg`
  struct (from board object offset 0x10BA8) whose layout is unknown. `lmc1_MarkStdCheckLines`
  reads a double at offset 0x298 of the board object and marks lines to ±half of it, so that
  double is the field size. The DLL keeps the pointer to the board object at RVA 0x71A0C.
  `EzCadDriver.field_size` reads that pointer and that double with ctypes. It does so **only when
  the DLL's SHA-256 is that of `vendor/ezcad/`**, and only for a value from 1 to 2000 mm.
  **To confirm on the board:** the value equals SIC Laser PC's field size (the smoke test asks).
- **`lmc1_MarkCrossLines(n, pts, half)`** and **`lmc1_MarkStdCheckLines()`** do not use a pen. They
  take the entry "Default" from SIC Laser PC's parameter library. If it is missing, the DLL opens a
  message box ("FindParam Error!") and waits, so the call blocks until someone closes the box.
  Test burns therefore have a time limit of 120 s. `lmc1_MarkStdCheckLines` also returns at once,
  without marking, unless the DLL's licence has feature bit 0x1000.
- **`lmc1_LaserOn(BOOL)`** switches the laser on through `MIO_LaserSignalOn`, with no scan path. It
  is deliberately not used (`docs/ezcad-future-features.md`).
- **`lmc1_SetPenDisableState`** sets the pen's off flag. `lmc1_SetPenParam` clears that flag again
  (see above). The agent therefore switches a pen off again after every pen write while it is off
  for the run.
