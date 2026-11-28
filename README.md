# SickShitServer – laser marking portal for the SIC XLbox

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
| 4 Database link and templates | Done with the portal's own order database (Orders screen, CSV import); the generic SQL adapter for the company database is ready (open question 1) |
| 5 Pilot | Operator guide (`docs/operator-guide.md`, DE/EN) and Windows start/backup tasks ready; pilot not started |

**The DLL on the laser PC is checked** (SIC Laser PC 3.1.0, `MarkEzd.dll` built 2016-03-01, copy and
findings in [`vendor/ezcad/`](vendor/ezcad/README.md)): it exports every function used here, including
`lmc1_StopMark` (Stop works) and `lmc1_WritePort` / `lmc1_GetOutPort` (door output); it is **cdecl** and
**Unicode**, i.e. the default settings. No SDK header is needed: `sickshitserver.exe check` reads the DLL's
export table itself and only says to contact SIC Marking if a DLL lacks `lmc1_StopMark`.

The signatures follow the 2018 EzCad2 SDK manual (`docs/sdk-notes.md`). `lmc1_GetPrevBitmap` returns an
MFC `CBitmap*`, which Python cannot use safely, so the preview shows the values to mark rather than the
layout.

## The program for the laser PC

The program is built locally, not on GitHub:

- **On Windows:** `packaging\build_windows.cmd` (needs 32-bit Python 3.8.10 from python.org)
  builds `dist\SickShitServer\sickshitserver.exe` and `release\SickShitServer-<version>-win32.zip`.
- **On Linux:** `packaging/build_windows_with_wine.sh` does the same under Wine and also tests
  the exe against the stand-in DLL.

It runs on Windows 7 SP1 (with update KB2999226) up to Windows 11, without installing Python. Windows 7 is not officially supported by the packaging tool, so the
first start on the machine is the real test.

Double-clicking `sickshitserver.exe` opens a numbered menu (German or English) with the same
steps; the smoke test asks for its inputs. No command line needed.

| Command | Does |
| --- | --- |
| `sickshitserver.exe init` | writes `sickshitserver.json`, generates the API key, creates the first admin |
| `sickshitserver.exe check` | finds `MarkEzd.dll`, checks it is 32-bit, ports, users; lists what is still unclear |
| `sickshitserver.exe check-header F` / `smoke-test …` | milestone 1 (DLL folder taken from the settings) |
| `sickshitserver.exe run` | agent + portal; restarts the agent if it ends; opens the browser |
| `sickshitserver.exe install` / `uninstall` | start at logon (Startup folder, no admin rights) and nightly backup |
| `sickshitserver.exe demo` | simulated laser with sample orders |

**Everything still unclear about the machine is a setting in `sickshitserver.json`**, each with a
comment saying where the value comes from: DLL folder, calling convention, string type, door
input, start-button input (a press marks the job on the station screen), lens field size,
SIC Laser PC's program name, timeouts, backup share. `check` lists those still at their
stand-in value. Build it yourself with `python packaging/build.py`.

## Try it without the laser

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python scripts/run_demo.py
```

Open http://127.0.0.1:8700 and sign in as `op` / `operator-demo` (operator) or
`admin` / `admin-demo`. The demo runs the agent with a simulated laser (3 s per mark,
door closed) in a 120 × 80 mm field, nine sample order lines and two templates; select the
six TAG lines of order V26-0412 with template `tag_schild` to mark them in one run.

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
4. **Step B**, door shut, scrap part ready (add `--convention stdcall` / `--ansi` if step A said so):
   ```
   py -3-32 smoke_test.py --ezcad-dir "C:\Program Files (x86)\SIC Laser PC" --ezd D:\jobs\scrap.ezd --text-object SERIAL --text SMOKE-01
   ```
   Without `--ezd` it offers to write a test file `smoke_test.ezd` (one text object `SMOKE`)
   through the DLL and use that.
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
5. `scripts/install_portal_tasks.ps1` registers the portal at system start and the nightly backup.

### Orders and templates

The values to mark come from a **source**. By default it is the portal's own order database
(`source: "local"`): orders and positions are entered on the **Orders** screen or imported
from CSV (`order_no;position;part_type;<value columns>`, also `Auftrag;Pos;Teiletyp`).

Each named text object of a template maps to a value column (`tag`) or to a composed value
(`=DN{dn} PN{pn} {material}`, with `{today} {date} {year} {yy} {month} {day} {week}`).

**Orders** (screen *Aufträge*): an order has an order number, an optional part, a template, a
laser date and a **status**: *In Prüfung* (new orders), *Zurückgestellt*, *Bereit zum Lasern*,
*In Arbeit* (set when its first position is marked), *Erledigt* (set when no position is open).
Each position may have its own template ("wie Auftrag" = the order's). Each order shows the
columns its templates read; values, part and template are edited in place. Parts and templates
are many-to-many (Templates, step 4).

**Queue** (screen *Warteschlange*): the planning board. It holds the positions of orders that are
*Bereit zum Lasern* or *In Arbeit*, cut into **runs**: one template per run, as many plates as the
template's plate size and gap fit in the laser field (`field_width_mm`, `field_height_mm`) and
its maximum columns and rows. Runs are listed from top to bottom in the order they are wanted
across all templates: by hand first, then by laser date (overdue red, today yellow). Drag a run
by the ⠿ in its header (or ▲▼) to reorder; drag a position or an order onto a run to put it
there (a full run passes its last position on; another template asks *nur diese Markierung* /
*für den Auftrag*). Missing values are shown in red and edited from the ⋯ menu. *Laden* loads a
run; each plate keeps its own job and log entries. The planning data lives in the portal
database (`order_plan`, `queue_item`), so it works the same for the company database.

**Several people at once**: value edits send only the changed field and are merged on the server,
so nobody overwrites what someone else changed meanwhile. *Laden* asks before taking over a job
another person has loaded (the header shows who loaded it); marking always checks what is
loaded. Open pages (queue, orders, job, run) refresh within about 4 s when someone else changes
something (`GET /api/rev`), but not while a field is being edited, a window is open or a drag runs.

**Change log**: every change (orders, values, queue moves, templates, part assignments, users,
settings) is written to the append-only `change_log` with time, user, old and new value; see
*Verlauf → Änderungen* and each order's ⋯ → *Änderungen*.

### Screens

- The header shows the laser like a signal tower: green = ready, yellow = red light / marking
  (blinks while marking), red = error. Next to it the state in words and the one useful action
  (*Connect* / *Reconnect* after an error, *Stop* while the laser is active). Under it a link to
  the job or run the laser has loaded.
- **Job / run:** numbered steps *Load*, *Close door* (button when `laser.door_close_output_bit` is
  set, else a reminder; the dot shows the door input), *Red light* (a bulb, lit while it is on)
  with *Align* next to it (a window with the arrow pad, red light on), then *Mark* and *Stop*.
  Under the red light: what it shows (*Frame* or *Shapes*) and one *Object* of the layout; with an
  object chosen, *Mark this object only* marks just that object. The job stays loaded and does not
  count as marked. The mark log notes the object. *Switch pens off …* leaves out the objects of
  chosen pens for this run, e.g. a logo already on the part (needs `laser.pen_adjust`).
- **Templates:** an overview (active and newest version, state, part types) and an editor per
  version: 1 file (*Read fields again* keeps the mapping), 2 field mapping, 3 plates per run,
  4 part types, 5 what still stops activation. New versions are uploaded from the editor.
- **Station → Test the laser:** open a logged test job (template `test`, made by the DLL), live
  door state and *Close door*, the 16 inputs (the one that changes when the door moves can be
  saved as `door_input_bit`), and *Find an output*: switches one output briefly (confirmation
  first) and saves it as `door_close_output_bit` if it closed the door. Saved settings take effect
  after a restart.
- **Station → Laser and controller board:** laser source ready, lens field size read from the board
  (with a note when it differs from `laser.field_width_mm` / `field_height_mm`), board type and
  number, demo mode (no licence), fonts SIC Laser PC knows. `laser.require_laser_ready` blocks
  marking while the source is not ready.
- **Station → Test burn** (admins, at the machine): a line, a point, crosses to measure the lens
  field's scale, or the DLL's check pattern, without a template. Logged in the change log.
- **Templates:** each field shows its font and character height from the .ezd; serial/date and
  barcode objects are recognised on upload (`lmc1_IsVarText`, `lmc1_EntityIsBarcode`). A note
  appears for a barcode field still of kind "text", or a font SIC Laser PC does not know.
- **Settings:** folder settings (`laser.ezcad_dir`, `backup.dir`) have *Choose folder*: the portal lists the
  laser PC's drives and folders (only at the station) and marks folders that hold `MarkEzd.dll`.
- Font: Barlow Semi Condensed (SIL OFL, `static/fonts/OFL.txt`), bundled so it works offline;
  Bahnschrift is the fallback.

### Template files

- **Upload without the laser:** an uploaded `.ezd` is always kept. Its named text objects can
  only be read through the DLL, so while the laser is not connected the template shows
  *Fields not read yet*; they are read on *Connect*, every 30 s in the background, or with
  *Read fields*. Such a template cannot be activated until then.
- **Test template:** *Create test template* has the DLL write an `.ezd` (`lmc1_AddTextToLib`,
  `lmc1_SaveEntLibToFile`) with two named texts `TAG` = `{tag}` and `DN` = `DN{dn} PN{pn}`,
  centred on the field origin, in the font, height and pen 0 set in SIC Laser PC. It becomes a
  new version of the template `test`. Needs the laser connected and Idle.
- **Placeholders in the design:** in SIC Laser PC, name a text object and write its text as a
  placeholder, e.g. `{tag}` or `DN{dn} PN{pn}`. Uploading the `.ezd` turns that into the
  mapping (`tag`, or the composed value `=DN{dn} PN{pn}`); a placeholder in a new version wins
  over the mapping copied from the previous one. Objects without one are mapped by hand.
  (Needs `lmc1_GetTextByName`, missing from the 2009 SDK.)
- **Save / load:** *Export* on the Templates screen saves a template as one `.zip`
  (`template.ezd` + `template.json` with mapping, plate layout and part types). Uploading such a
  `.zip` loads it as a new, inactive version – on the same or another laser PC – optionally with
  its part-type assignments. The `.ezd` is checked against the package's checksum.

### Source database

The local order database is exchanged for the company database by configuration only:

Set `source` to `sql:<connection string>`, `source_driver` to the Python DB-API module and
`source_queries` to three queries (`search`, `get`, `order`) with `:name` placeholders; each
returns `ref, order_no, position, part_type` plus any value columns the templates map to.
`scripts/portal.sqlserver.example.json` shows SQL Server through pyodbc, with placeholder
table names. Use a read-only database user.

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
| Every change logged with time and user; append-only | `backend/changelog.py`, `change_log` triggers in `backend/db.py` |
| Queue as planning board: runs across templates, by hand then laser date | `backend/plan.py`, `Portal.plan`, `Portal.plan_move` |
| DLL in a child process: a hang or crash is killed, Reset + Connect start a new one | `agent/driver_host.py` |
| Template fields filled from the source: column or `=composed` value | `common/fill.py`, `Portal.fill_values` |
| Several plates per run: grid layout, one log entry per plate, Stop ends the run | `Portal.create_batches`, `Controller.mark` |
| Local order database, CSV import/export | `backend/source.py` (`LocalSource`) |
| Alignment with the red light: shift/rotate live, saved per template, logged per attempt | `Controller.set_align`, `Portal.save_align`, `app.js` (`alignHtml`) |
| One object marked alone: logged (`mark_log.entity`), the plate stays unmarked | `Controller.mark`, `Portal._record_result` |
| Test burns only for admins at the machine, door check, Stop works | `Controller.test_burn`, `backend/app.py` (`station_admin`) |

## Not done yet

- The real source database: connection and queries (open question 1).
- Serial/date objects, barcodes, fonts, board status, field size and test burns use DLL calls
  that have not run on the board yet (`docs/sdk-notes.md`, "Station extras"): the smoke test's
  extras step checks them. EzCad functions kept for later: `docs/ezcad-future-features.md`.
- Stop for SDK versions without `lmc1_StopMark` (owner-window messages; which message is unknown).
- A layout preview from the DLL; the preview shows the values only.

## Licence

[PolyForm Noncommercial License 1.0.0](LICENSE.md): free to use, change and share for any
noncommercial purpose (personal use, hobby, research, education, charities, public bodies).
**Commercial use needs a separate licence**: ask via a GitHub issue or the contact on
[github.com/jeanole](https://github.com/jeanole).

Not covered: the EzCad2 SDK (`MarkEzd.dll` and its manuals) belongs to Beijing JCZ and is not
included; the program uses the copy that comes with the laser's own software. The bundled font
Barlow Semi Condensed is under the SIL Open Font License (`laserportal/backend/static/fonts/OFL.txt`).
