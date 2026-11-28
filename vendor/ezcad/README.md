# MarkEzd.dll (EzCad2 SDK, BJJCZ) – reference copy

**Not included in this repository:** the DLL belongs to Beijing JCZ and is not ours to share. To
run `tests/test_vendor_dll.py`, copy the `MarkEzd.dll` from your SIC Laser PC folder here; the
test checks it is the file described below (SHA-256) and skips when it is missing.

Vendor binary, kept here for reference and for `tests/test_vendor_dll.py`. It is **not** part of the
release and must not be copied to the laser PC on its own: the program uses the `MarkEzd.dll` in
the SIC Laser PC folder (`laser.ezcad_dir`), next to the files it needs (below).

| | |
| --- | --- |
| SHA-256 | `5b00ac61b2ea44f7db7e55b791b3e6450a9e1c9c29ea07ab2e908a91933e7bc3` |
| Size | 393 216 bytes |
| Type | PE32 DLL, Intel 80386 (32-bit), linker 6.0 (Visual C++ 6) |
| Built | 2016-03-01 (PE timestamp) |
| Version info | "MarkEzd Dynamic Link Library", FileVersion 1, 0, 0, 1 (the same in every EzCad2 build) |
| Exports | 235 functions |

This is the original DLL used with this laser (confirmed by the owner, 27 Nov 2026). It is older
than the 2018 SDK manual, so where the two differ the DLL is right (see the pen parameters in
`docs/sdk-notes.md`). To check that a copy on a PC is the same file:
`certutil -hashfile MarkEzd.dll SHA256`.

## Checked against what the agent calls (`C_SIGS` in `laserportal/agent/drivers/ezcad.py`)

Checked by reading the PE file and disassembling the exports, not by running it (no board here).

- **All functions in `C_SIGS` are exported** (`tests/test_vendor_dll.py`), including the optional
  ones: `lmc1_StopMark` (so the Stop button works), `lmc1_GetTextByName`, `lmc1_SetRotateMoveParam`,
  `lmc1_GetEntSize`, and the Station extras (`docs/sdk-notes.md`). The rest of the 235 exports:
  `docs/ezcad-future-features.md`.
- **Calling convention: cdecl.** Every one of them ends with a plain `ret` (stdcall would be
  `ret N`), and internal calls are cleaned up by the caller (`add esp, …`). Matches the default
  `laser.calling_convention = "cdecl"`.
- **Strings: Unicode.** The DLL links the Unicode MFC (`MFC42u.dll`) and uses `wcslen`/`wcscpy`,
  so `TCHAR` is `wchar_t`. Matches the default `laser.string_encoding = "unicode"`.
- **Argument counts match** the stack slots each function reads: `lmc1_Initial` 3,
  `lmc1_ChangeTextByName` / `lmc1_GetTextByName` / `lmc1_GetEntityName` 2, `lmc1_LoadEzdFile` /
  `lmc1_Mark` / `lmc1_ReadPort` 1, `lmc1_SetRotateMoveParam` 5 doubles (40 bytes),
  `lmc1_GetEntSize` 6, the rest none.

## What it needs next to it

It does not work alone. At load time Windows needs these DLLs from the same folder:
`Lmc1.dll`, `DataMgr.dll`, `mathlib.dll`, `QDib.dll`, `LMCMIO.dll`, `MFC42u.dll`.
`lmc1_Initial` then reads from the EzCad folder it is given: `PARAM\` (incl. `MarkParam.lib`),
`PLUG\` (e.g. `DefLmc.cor`), the board configuration (`.cfg`) and fonts. That is why
`laser.ezcad_dir` points at the whole SIC Laser PC folder.

## Still to do on the machine (milestone 1)

Only the smoke test (`tools/smoke_test.py`, step B) proves it drives the board: initialise,
load an `.ezd`, change text, red light, mark, stop within 0.5 s, door input.
