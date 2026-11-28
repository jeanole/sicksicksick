# EzCad2 SDK: functions kept for later

The laser's `MarkEzd.dll` (`vendor/ezcad/`, built 2016) exports 235 functions. The agent uses the
ones in `docs/sdk-notes.md`. The groups below were looked at on 27 Nov 2026 and put aside for now.
They are not wired up. Names come from the DLL's export table. Where a manual page is given, the
2018 manual (*Explain for SDK*, see `docs/sdk-notes.md`; not included here) documents the function; the rest would need
disassembling first, as the pens did (`docs/sdk-notes.md`).

## Possible features

| Area | Functions | What it would give | Notes |
| --- | --- | --- | --- |
| Real layout preview | `lmc1_GetPrevBitmap`, `lmc1_GetPrevBitmap2`/`3`, `lmc1_GetPrevBitmapByName`/`2`, `lmc1_GetPrevBitmapByRange`, `lmc1_GetEzdFilePrevBitmap` (p. 7) | A picture of the loaded layout instead of the values-only preview | They return an MFC `CBitmap*`. On 32-bit the `HBITMAP` behind it could be read and converted with GDI (`GetDIBits`). Risky: it depends on MFC's object layout. |
| Catch every start-button press | `lmc1_EnableLockInputPort`, `lmc1_ReadLockPort`, `lmc1_ClearLockInputPort` | Holds on to an input pulse, so a press during marking or between two polls isn't missed | Not in the manual: needs disassembly. |
| Editing templates in the portal | `lmc1_MoveEnt`, `lmc1_RotateEnt`, `lmc1_ScaleEnt`, `lmc1_MirrorEnt`, `lmc1_CopyEnt`, `lmc1_DeleteEnt`, `lmc1_GroupEnt`, `lmc1_UnGroupEnt`, `lmc1_ChangeEntName`, `lmc1_ChangeEntPenNo`, `lmc1_SetEntAllChildPen`, `lmc1_MoveEntityBefore`/`After`, `lmc1_ReverseAllEntOrder` (p. 9–13, 24) | Move, turn, scale or re-pen objects and save a new version, without SIC Laser PC | Writing a file needs the "saved file keeps everything" check of the smoke test's template step. |
| Hatch control | `lmc1_GetHatchEntParam`/`2`, `lmc1_SetHatchEntParam`/`2`, `lmc1_SetHatchParam`/`2`, `lmc1_HatchEnt`, `lmc1_UnHatchEnt` (p. 25–29) | Choose the hatch of a DXF import. Today the import uses whatever hatch settings the DLL has at that moment. | |
| Adding objects | `lmc1_AddBarCodeToLib`, `lmc1_AddCircleTextToLib`, `lmc1_AddCurveToLib`/`2`, `lmc1_AddPointToLib`, `lmc1_AddWritePortToLib`, `lmc1_AddDelayToLib` (p. 30–38) | New codes, circle texts and curves. Output switching and pauses inside a job. | `lmc1_GetBarcodeParam`/`lmc1_SetBarcodeParam` (manual) are **not** in this DLL, so a code's type and size cannot be read. |
| Changing text objects | `lmc1_SetTextEntParam`/`2`/`3`, `lmc1_SetFontParam`/`2`, `lmc1_MoveTextEntBasePtAbsolute` (p. 16–18) | Shrink text that is too long to fit, change fonts | Reading the text settings is done (`lmc1_GetTextEntParam2`). Writing is not. |
| Serial numbers run by the DLL | `lmc1_TextResetSn`, `lmc1_TextSetSnTextStr` (p. 15) | Let SIC Laser PC's own counters run | The portal fills every field itself, and spec section 7 keeps serial objects out (they are now detected with `lmc1_IsVarText`). |
| Image objects | `lmc1_GetBitmapEntParam`/`2`, `lmc1_SetBitmapEntParam2`, `lmc1_SetBitmapScanParam` (p. 33–34) | Logos and photos | |
| Newer pen layouts | `lmc1_GetPenParam3`…`7`, `lmc1_SetPenParam2`…`7`, `lmc1_SetPenParamOut`, `lmc1_UpdatePenParam`, `lmc1_SetPenName`, `lmc1_SetPenColor` | Write wobble, SPI or MOPA settings. Rename pens and change their colours in the file. | `lmc1_GetPenParam2` is read now, for wobble. `lmc1_GetPenParam4` reads about 30 arguments, not the manual's 32 (`docs/sdk-notes.md`). |
| Pause and resume | `lmc1_SetPauseFun`, `lmc1_SetRestartFun`, `lmc1_SetCancelFun`, `lmc1_CancelMark` | Pause a long mark and go on | They take callbacks: a ctypes callback runs inside the DLL's thread. |
| Field correction | `lmc1_Set3x3PointCor`, `lmc1_SetMultiPointCor`, `lmc1_MarkCorStdPoint`, `lmc1_SetTransformMatrix` | Measure the test crosses and correct the lens field from the portal | They **write the lens correction**. Leave that to SIC Laser PC's own correction dialog unless there is a clear need. |
| Device settings | `lmc1_SetDevCfg`, `lmc1_SetDevCfg2`/`3`, `lmc1_DirectSetDevCfg`, `lmc1_SaveLmcCfgFile`, `lmc1_ReadLmcCfgFile`, `lmc1_GetDevCfg`, `lmc1_GetSysParam` | Board settings | `lmc1_SetDevCfg` opens SIC Laser PC's settings window (p. 3). `lmc1_GetDevCfg` copies a 12 820-byte `LmcCfg` struct whose layout is unknown. |

## Not for this laser

| Area | Functions | Why not |
| --- | --- | --- |
| Continuous laser | `lmc1_LaserOn` (p. 14) | Switches the laser on with no scan path: a fixed spot burns until it is switched off again. Test burns use `lmc1_MarkLine` and `lmc1_MarkPoint`, which end on their own. |
| Axes | `lmc1_AxisMoveTo`, `lmc1_AxisMoveToPulse`, `lmc1_AxisCorrectOrigin`, `lmc1_GetAxisCoor`, `lmc1_GetAxisCoorPulse`, `lmc1_SetAxisMoveParam`, `lmc1_GotoPos`, `lmc1_GotoPosSpd`, `lmc1_GetCurCoor` | No motorised axes on this XLbox (answered 14 Nov 2026) |
| Marking on a moving line | `lmc1_FlyMark`, `lmc1_MarkEntityFly`, `lmc1_MarkFlyByStartSignal`, `lmc1_MarkFlyByStartSignalContinue`, `lmc1_InitMarkFlyToBoard`, `lmc1_SetFlyParam`, `lmc1_GetFlyParam`, `lmc1_GetFlySpeed`, `lmc1_ContinueBuffer*`, `lmc1_BmpBufferFly*`, `lmc1_MarkContinue`, `lmc1_GetContinueFlyCount` | No conveyor |
| Laser-source specials | `lmc1_SetIPGPower`, `lmc1_SetIPGPulseWidth`, `lmc1_SetIPGPPR`, `lmc1_SetSpiPower`, `lmc1_SetSpiWave`, `lmc1_SetAnalogPort1`/`2`, `lmc1_SetAnalogFPK`, `lmc1_SetFirstPulseKiller`, `lmc1_GetFirstPulseKiller`, `lmc1_SetPwm`, `lmc1_OpenTickle`, `lmc1_SetTickleParam`, `lmc1_SetDynFocusZComp`, `lmc1_hans_SetAjustParam` | They drive one make of laser source directly and bypass the pens |
| Camera, customer and dongle | `lmc1_CameraMark`, `lmc1_FoxconnSplitAllEntByBox`, `lmc1_FunSpecial100`/`101`, `lmc1_GetClientID`, `lmc1_GetDongleID`, `lmc1_GetFuntionID`, `lmc1_ChangeEarCode`, `lmc1_InitUsbMonitor`/`2`, `lmc1_CloseUsbMonitor`, `lmc1_UsbMonitorGetNewDevice`, `lmc1_CheckNewUsbDev`, `lmc1_CheckCurrentUsbDev` | Built for single customers or for licensing |
| Window drawing and list marking | `lmc1_DrawAllEnt`, `lmc1_DrawTextInWnd`, `lmc1_LightMark`, `lmc1_LightAddList`, `lmc1_LightClear`, `lmc1_MarkLine2`, `lmc1_MarkPointBuf`/`2`/`3`, `lmc1_MarkEntityTrape`, `lmc1_Reset`, `lmc1_Initial2`, `lmc1_InitialReadFormCfgFile`, `lmc1_DisableInitialPrompt` | Not needed by a browser portal |
