# Milestone 1 – on-site record sheet

Spec section 4 and 10. Fill in at the machine; keep this sheet with the `smoke_test_*.log` files.
Milestone 1 is the go/no-go point for the SDK route.

Date: ____________  Done by: ____________  Laser safety contact present: ____________

## Before (minutes, no laser)

| # | Check | Result |
| --- | --- | --- |
| 1 | Job files in the SIC Laser PC folder end in `.ezd` | yes / no |
| 2 | Device Manager: USB device name | |
| 2 | Hardware ID (VID/PID) | `VID_____ PID_____` |
| 3 | `MarkEzd.dll` in the SIC Laser PC folder (full path) | |
| 3 | `MarkEzd.h` found (optional: `check` reads the DLL itself) | yes / not needed |
| 4 | SIC Laser PC version | |
| 4 | Dongle / licence type | |
| 4 | Windows version (`winver`) | |
| 4 | Installation folder backed up to (incl. lens correction file) | |

Windows 7 → install 32-bit Python 3.8; Windows 10/11 → current 32-bit Python.

## Step A – header check

`py smoke_test.py --check-header "<path>\MarkEzd.h"`

| Result | Value |
| --- | --- |
| Mismatches (must be 0 before step B) | |
| Calling convention | cdecl / stdcall |
| `lmc1_StopMark` exported by the DLL (`check`: "Stop: lmc1_StopMark is in the DLL") | yes – found 2026-11-26 / no – then request a current SDK |
| Strings | Unicode / ANSI / TCHAR (unknown) |

## Step B – smoke test (SIC Laser PC closed, door shut, scrap part)

| Step | Result |
| --- | --- |
| `lmc1_Initial` return code | |
| `.ezd` loaded; named text objects listed | |
| Any object that SIC Laser PC fills itself (serial, date, time)? | |
| Red-light pass visible on the part | yes / no |
| Real mark shows the changed text | yes / no |
| Stop from a second thread works | yes / no |
| Time from stop to `lmc1_Mark` returning (limit 500 ms) | ____ ms |
| Laser visibly stopped at once | yes / no |
| Door input bit / open level | bit ___ level ___ / not found |
| Layout test: second mark ___ mm right of the first (expected = pitch: offset is absolute) | ___ mm |
| Marking field of the lens (SIC Laser PC settings) | ___ × ___ mm |
| Alignment, red light on: → 1 mm moves the outline 1 mm right; ↑ moves it up (not down) | yes / no |
| Alignment: ⟳ 5° turns the outline about the plate's own centre (it does not swing away) | yes / no |
| Mark after aligning lands where the red light showed it | yes / no |
| SIC Laser PC opens and works afterwards | yes / no |

## Step C – unattended start

Scheduled task, "run whether user is logged on or not", nobody signed in:
`py -3-32 smoke_test.py --ezcad-dir "<path>" --unattended`

| Result | |
| --- | --- |
| Log says "unattended initialisation worked" | yes / no / hung |

## Settings for the agent (`agent.json`)

```json
{
  "ezcad_dir": "",
  "calling_convention": "cdecl",
  "string_encoding": "unicode",
  "door_input_bit": null,
  "door_open_level": 1,
  "board_owner_processes": [""]
}
```

`board_owner_processes`: the exact `.exe` name of SIC Laser PC from Task Manager.

## Decision

- [ ] Go: SDK route works → milestone 2 (agent on the real board)
- [ ] No-go: reason ______________________ → fallback in section 11
