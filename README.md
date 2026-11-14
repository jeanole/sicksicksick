# Laser marking portal for the SIC XLbox

Browser-based marking for the SIC Marking XLbox (serial no. 92252), replacing SIC Laser PC
for daily work. Built to the specification *Laser Marking Portal for SIC XLbox* (Claude Docs).

```
Browser (touch screen at the machine, office PCs)
   │  HTTP, session login
Portal back-end  (64-bit Python, FastAPI, SQLite)      laserportal/backend
   │  HTTP on 127.0.0.1, API key
Agent            (32-bit Python, FastAPI, ctypes)      laserportal/agent
   │  ctypes → MarkEzd.dll (EzCad2 SDK)
BJJCZ board in the XLbox (USB)
```

Only the agent touches the board; only the back-end calls the agent; browsers only talk to
the back-end. Swapping the agent's driver (e.g. for the open-source fallback in section 11)
changes nothing above it.

## Status

| Milestone (section 10) | State |
| --- | --- |
| 1 Hardware check and smoke test | `tools/smoke_test.py` ready; must be run on the laser PC |
| 2 Agent | Done against a mock driver; EzCad driver written but **untested on hardware** |
| 3 Portal with manual entry | Done (Job, History, Station screens, users and roles) |
| 4 Database link and templates | Templates done; source database is a stand-in (`sqlite:`) until open question 1 is answered |
| 5 Pilot | Not started |

**The EzCad SDK function names and signatures are from memory** and must be checked against
`MarkEzd.h` before the agent is used on the machine (`laserportal/agent/drivers/ezcad.py`,
`tools/smoke_test.py`).

## Try it without the laser

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python scripts/run_demo.py
```

Open http://127.0.0.1:8700 and sign in as `op` / `operator-demo` (operator) or
`admin` / `admin-demo`. The demo runs the agent with a simulated laser (3 s per mark,
door closed), five sample order lines and one active template.

Tests: `python -m pytest`.

## Milestone 1 on the laser PC

Use `docs/milestone1-record.md` as the sheet to fill in on site.

1. Install 32-bit Python (3.8 if the PC runs Windows 7, else current).
2. Copy `tools/smoke_test.py` to the PC. Close SIC Laser PC. Back up its installation folder.
3. **Step A**, header check (any PC, no laser):
   `py smoke_test.py --check-header "C:\...\MarkEzd.h"`.
   It compares every DLL function the project calls with the header and says whether the
   DLL is stdcall or cdecl and takes Unicode or ANSI strings. Fix any mismatch in `C_SIGS`
   in both `tools/smoke_test.py` and `laserportal/agent/drivers/ezcad.py` (a test keeps them equal).
4. **Step B**, door shut, scrap part ready (add `--cdecl` / `--ansi` if step A said so):
   ```
   py -3-32 smoke_test.py --ezcad-dir "C:\Program Files (x86)\SIC Laser PC" --ezd D:\jobs\scrap.ezd --text-object SERIAL --text SMOKE-01
   ```
   It initialises the DLL, loads the file, changes the text, runs red light, one mark,
   a mark stopped from a second thread (timed against the 0.5 s limit), and finds the door input.
5. **Step C**: run once more as a scheduled task with no one signed in, with `--unattended`.
6. Reopen SIC Laser PC and confirm it still works. Keep the log files it wrote.

## Installing on the laser PC

Both processes run on the one PC at the laser, no cloud dependency.

```
py -3-32 -m pip install .            # agent, 32-bit
py -3-64 -m pip install ".[backend]" # portal, 64-bit
```

1. Copy `scripts/agent.example.json` and `scripts/portal.example.json`, set the same long
   random API key in both, set `door_input_bit` from the smoke test.
2. Agent: `scripts/install_agent_task.ps1` registers it to start at logon of the station
   account (not as a service: EzCad DLLs may show dialogs, which hang a service).
3. Portal: `python -m laserportal.backend --config portal.json serve`; create the first
   admin with `python -m laserportal.backend --config portal.json create-user admin --role admin`.
4. The touch screen browser must open **http://127.0.0.1:8700**. Only connections from
   `station_hosts` can load, preview and mark; office PCs can prepare jobs and read history.
5. Nightly backup: schedule `python -m laserportal.backend --config portal.json backup`.

## How the spec rules are implemented

| Rule | Where |
| --- | --- |
| All DLL calls on one worker thread; Stop from a second thread | `agent/controller.py` (`Worker`, `stop`) |
| States and transitions; `/reset` | `agent/controller.py`, `agent/api.py` |
| Agent accepts the next job only after the back-end logged the result | `ack_attempt`, `Portal._settle` |
| Field validation (length, font charset, 2D-code capacity) | `common/validation.py` |
| Agent on 127.0.0.1 with API key | `agent/config.py`, `agent/api.py` |
| Started entry before firing, result entry after; append-only log | `backend/service.py` (`mark`), `backend/db.py` triggers |
| Crash without result → job Unknown until the operator inspects | `Portal.recover`, `resolve_unknown` |
| Only the station fires | `backend/app.py` (`station_operator`) |
| Re-mark only with a reason | `Portal.mark` |
| New template file = new version; changed-on-disk detection | `upload_template`, `file_hash` |
| Serial/date objects block activation | `activate_template` |
| Door check on top of the interlock | `Controller.mark` (`door_input_bit`) |
| Rotating log of every DLL call | `agent/system.py` (`LoggingDriver`) |

## Not done yet

- Real source database adapter (open question 1).
- Running the DLL in a child process that can be killed after a hang (risk table): the agent
  detects a hang (timeout → Error) but cannot yet free the DLL without a restart.
- Reading whether an EzCad text object is a serial/date object; the admin confirms it per field.
- Preview image from the real DLL (`lmc1_GetPrevBitmap`) is implemented but unverified.
