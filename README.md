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
MFC `CBitmap*`, which Python cannot use safely, so the preview draws the objects as boxes from their
sizes, with the values to mark, and every object's drawn lines as vectors (`lmc1_GetAllCurveFromLib`,
read when the template is read), so a fixed marking that is not a text object (logo, curves, text on
an arc) shows as it is. Without those lines (older DLL, a version read before 0.8.9: Felder neu lesen)
it shows the small picture SIC Laser PC saves in every .ezd (200 × 200 pixels, read from the file,
`laserportal/common/ezd_thumb.py`); left out when its shape does not match the box around the objects.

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
| `sickshitserver.exe run --defensive` | the same, but the laser board is not opened until someone connects at the station |
| `sickshitserver.exe install` / `uninstall` | start at logon (Startup folder, no admin rights) and nightly backup |
| `sickshitserver.exe install --defensive` | start at logon with `run --defensive` (menu 7 asks) |
| `sickshitserver.exe demo` | simulated laser with sample orders |

**Everything still unclear about the machine is a setting in `sickshitserver.json`**, each with a
comment saying where the value comes from: DLL folder, calling convention, string type, door
input, start-button input (a press marks the job on the station screen), lens field size,
SIC Laser PC's program name, timeouts, backup share. `check` lists those still at their
stand-in value. Build it yourself with `python packaging/build.py`.

## Updating (0.8.0)

Settings → **Program update** (admin, at the laser PC, laser not loaded or marking) lists the
releases of [jeanole/sicksicksick](https://github.com/jeanole/sicksicksick/releases) (`update.repo`)
and the earlier versions kept on the PC, and installs either. `laserportal/updater.py`:

1. The portal downloads `SickShitServer-<version>-win32.zip`, checks it against its `.sha256`,
   unpacks it to `update\staging\`, runs the new exe once with `--version`, copies the running
   program to `versions\<current>\` and the database to `data\backups\before-update-...`.
2. It writes `update\plan.json`, starts the copy in `versions\<current>\` as the helper
   (`sickshitserver.exe apply-update`), and ends. No file the helper runs from is replaced.
3. The helper waits for the portal to end, moves the program files (exe, `_internal`, `docs`,
   `sic-sniffer`, ...) to `update\trash\`, moves the new ones in, starts `sickshitserver.exe run`
   and waits up to 3 minutes for `/api/version` to say the new version. If it does not, the helper
   stops it, puts the old files back and starts the old version. `update\result.json` is shown in
   Settings; every step is in `update\update.log`.

Going back is the same with `versions\<older>\` as the source. `sickshitserver.json`, `data\` and
anything else in the folder are never moved; the database is not changed back (columns are only
ever added, so an older version opens a newer database). The last `update.keep_versions` (3)
versions are kept. Run from source, the card only shows what there is.

Releases: `python packaging/make_public.py <checkout of sicksicksick>` writes the public tree (no
EzCad2 DLL, no vendor manuals); commit, push, publish a release `v<version>` there and its CI
attaches the zip. The first version with the updater (0.8.0) is installed by hand.

## Reliability review: door, Stop, records (0.8.48)

**Laser**

- **The door is checked before every plate of a run**, right before the laser starts and after waiting for
  inputs. With `laser.door_opens_after_mark` a run of several plates therefore ends after the first one:
  the others are logged as not marked.
- Stop also cancels a Mark the portal is still preparing, the preparation of a test burn, and every further
  plate even where the DLL cannot stop the current one. A stop for the door is repeated until it holds.
- The door output is switched off after an error during its pulse. A failed `tasklist` is no longer taken
  for "SIC Laser PC is closed".
- **Settings with an impossible laser or camera number** (input bit 20, level 2, a time of 0) refuse to
  start and name the setting. Before, such a bit silently switched the door check off.

**Portal**

- A second mark that fails or is stopped leaves the position *Marked*. A position set aside is not marked.
- Giving an order another template cancels its open jobs with the old one.
- Two people adding the same position at once: the second is told so. Numbers that cannot be (NaN,
  infinite, far too large) are answered with an error, not a crash.
- Stop has its own threads: a slow order source or database does not hold it up.

**Camera** (tried on drawn pictures only)

- **While the camera measures**, Mark, Load, alignment and laser settings are refused: the alignment may be a
  temporary one then. **Stop**, on the screen or at the machine, ends the measurement: red light off,
  alignment as before.
- The camera's exposure or a lamp drifting between two pictures no longer pulls the red-light frame.
- A plate seen not quite its size (a hard shadow across it) is measured again by its edges; in the drawn
  picture its middle was 2.8 mm off and reported as fine. Only for `camera.mount: "head"`.
- Turning or mirroring the picture in the settings asks for a new calibration.
- One focus dot alone away from focus height is *unclear*, no longer *in focus*.

## Hidden terminal and defensive autostart (0.8.15)

**The terminal is hidden while the portal runs.** Once the tray icon is there and the port is the
program's, its console window is hidden; the tray icon's menu (right-click, next to the clock) has
**Terminal anzeigen / Show the terminal** and, while it shows, **Terminal ausblenden**. Nothing is
lost while it is hidden: everything it shows is on the Logs page (`portal-console.log`,
`agent-console.log`).

- Only a window that is the program's alone is hidden by itself (double-click, Startup file); typed
  into a command prompt, that window stays, and the menu item still hides and shows it.
- A start that fails (port taken, settings) is never hidden; an error that ends the server shows
  the window again.
- `station.hide_console` = `false` keeps the window open.
- Windows 11 with Windows Terminal as the console: the window is minimised to the taskbar instead
  of hidden (Windows Terminal turns "hide" into "minimise").
- A shown window still ends the program when it is closed: hide it with the menu.

**Defensive autostart: the laser stays with SIC Laser PC.** `install --defensive` (menu 7, answer
*j*) writes the Startup file with `run --defensive`. Started that way, the agent does not open the
laser board, whatever `laser.auto_connect` says, and not when the agent is started again after it
ended: SIC Laser PC can be opened and used as before the portal was installed. The portal runs
(orders, templates, queue, history); the station says the laser is not connected and shows **Verbinden**.
To laser with the portal: close SIC Laser PC, press **Verbinden** (operators can, at the station).
A restart from the tray or the Settings screen and a program update keep the defensive start; a
Startup file written again by a newer version stays defensive. `install` without `--defensive`
(menu 7, answer *n*) goes back to connecting at the start.

**Autostart on the Settings screen.** Settings → **Autostart** shows what happens at logon of the
Windows account the portal runs under and changes it: off, start and connect the laser, or start
defensively. Admins only, changed only at the laser PC, logged in the change log, in effect from
the next logon. It writes or removes the Startup file; the nightly backup task and the firewall
rules are still set up by `install` (menu 7).

## Stability and usability review (0.8.14)

A review of the whole program; what it changed for the people using it:

- **Stop** also cancels a Mark that is still waiting for the door or the inputs (nothing fires). A
  mark the board stopped itself (the DLL answers USERSTOP) is logged as stopped, not marked. A mark
  that does not end within 10 s after Stop ends as failed (the driver process is ended).
- **Wrong order on the laser:** a scan + Enter only opens the order or reference scanned (or the one
  position found), else the list; opening another job asks before it replaces a loaded run, an
  alignment or changed pens; the new-order window asks before it overwrites positions that exist.
- **Updater:** an interrupted swap is put back at the next start (`update\swap.json`,
  `update\recover.cmd`, called by the Startup script); the old version is started again after any
  failed swap; the health check and the portal's calls to the agent no longer go through a Windows proxy.
- **Console window:** QuickEdit is switched off, so a click in the window no longer holds the program.
- **Screen:** messages show above open windows and in German; a page that cannot load says so and
  tries again; typed order rows and template edits are not dropped without a question.
- **Backup:** `backup.keep` (30) nightly copies are kept in `backup.dir`, older ones are deleted
  (0 = keep all).

## Console logs and crash reports (0.8.12, 0.8.13)

**Everything the console windows show is on the Logs page.** Before 0.8.12, `portal.log` and
`agent.log` held only the program's own log lines: uvicorn's messages (an `Exception in ASGI
application` traceback, start and stop), its request lines, `print()` output and tracebacks Python
printed itself only reached the window. Now (`laserportal/crashreport.py`):

| File in `data\logs` | What is in it |
| --- | --- |
| `portal-console.log`, `agent-console.log` | a copy of everything the process wrote to its window, request lines included (rotated at 5 MB, 3 kept) |
| `portal.log`, `agent.log` | as before, plus uvicorn's own messages (errors with their traceback) |
| `portal-crash.log`, `agent-crash.log` | the stacks of all threads, written by `faulthandler` when the process dies of a fatal error (access violation, ...); a "started" line at every start |
| `reports\` | crash reports waiting to be sent; `reports\sent\` the last 100 sent |

**Crash reports reach you by themselves** (email, phone push, Telegram, chat, GitHub issue or a folder). A report is made when

- the agent ends by itself (exit code, with its name: `0xC0000005, access violation`; with the
  dump from `agent-crash.log` and the agent's last 120 console lines); not when the program is ended
  or the window closed;
- the laser DLL crashes or hangs in the driver process (with the last DLL calls);
- a process died of a fatal error: found in its crash file at the next start;
- an exception nobody caught ends the program or a thread;
- with `report.errors` (default on): an error logged with a traceback that did not end anything (a
  page that failed with 500, a background loop).

The portal sends what is waiting every 30 s, **every way that is set up** (any number of them):
one message with every new problem and, where the way can carry a file, a zip of the last 2 MB of
every log file (passwords, the API key and every token taken out). The same problem is sent again
at most every 6 hours (repeats are counted in the next message), at most one message per 10
minutes and 20 a day. A way that fails is named in the log; the message counts as sent if one way
got it through. Without any way the reports stay in `reports\` (up to 300) and go out once one is
set. A report from a start that failed goes out at the next start that gets as far as the portal.

| Way (Settings → **report**) | What arrives | Logs zip |
| --- | --- | --- |
| Email, `email_service` = `smtp`: `email_to`, `smtp_host`, `smtp_port`, `smtp_security` (`starttls` 587, `ssl` 465, `none` 25), `smtp_user`, `smtp_password` (Gmail, Microsoft 365: an app password), `email_from` | an email | attached |
| Email, `email_service` = `resend` or `brevo`: `email_to`, `email_api_key`, `email_from` (a domain verified there) | an email through the service's web API (HTTPS: works where the network lets no mail out) | attached |
| `ntfy_url` (`https://ntfy.sh/<long random topic>`, the same topic in the ntfy app), `ntfy_token` for a protected topic | a push message on the phone | attached (without it if the server refuses the size) |
| `telegram_bot_token` (from @BotFather) and `telegram_chat_id` | a Telegram message from the bot | sent as a document |
| `webhook_url`: Discord | a channel message | attached |
| `webhook_url`: Teams, Slack, Mattermost (JSON `{"text": ...}`) | a channel message | – |
| `github_repo` (a **private** repository; a public one is refused) and `github_token` (fine-grained, Issues read/write) | an issue with the report and the last 150 lines of `portal.log` and `agent.log` | – |
| `folder` (e.g. `\\server\it\sickshitserver`) | `crash-<PC>-<time>.txt` | `.zip` next to it |

Tokens, keys and passwords are shown as •••• and never written to a log. The web requests go
through the proxy Windows has set, if any. **Testnachricht senden** on that card sends a test
message every way at once and names each way that failed with the service's answer ("chat not
found", "Bad credentials"). `sickshitserver.exe check` says where reports go.

**Sending a report yourself.** Protokolle → **Absturzberichte** lists every report, waiting or
sent, newest first. **Kopieren** puts its text (what happened, when, the dump and the last console
lines) on the clipboard, to paste into a mail, chat or ticket; **Alle wartenden kopieren** puts the
waiting ones together as one message; ✉ opens the mail program with it (a mailto link cannot carry
the zip and cuts long text); **Protokolle als ZIP** downloads the zip a report email carries, to
attach by hand; **ZIP mit Kamerabildern** adds the kept camera pictures (the newest 150 MB; failed actions
only, or every one with `camera.keep_pictures` = `all`) and what the camera was calibrated with and taught,
so that a wrong measurement can be looked into elsewhere. From an office PC on http the browser may refuse the clipboard: the text is then
shown selected, for Ctrl+C.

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

**Real templates without the laser (`laser.test_mode`).** The simulated laser cannot read a real
`.ezd` (it shows one made-up field `TEXT1`). To check real templates on an office PC: copy the
**whole** SIC Laser PC folder from the laser PC (MarkEzd.dll alone does not load: it needs
`Lmc1.dll`, `DataMgr.dll`, ..., `PARAM\`, `PLUG\`, the `.cfg` and the fonts), then set
`laser.driver` = `ezcad`, `laser.ezcad_dir` = that folder and `laser.test_mode` = `true`. The agent
starts the DLL with the SDK's test mode (`lmc1_Initial(dir, TRUE, ...)`), which needs no board:
fields, preview and template editor work; **marks and test burns are refused**, so no part is ever
logged as marked, and every page says *TEST MODE* in the header. Never on at the laser.
Not yet tried with the real 2016 DLL.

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
from CSV (`order_no;position;part_type;<value columns>`, also `Auftrag;Pos;Teiletyp`). An `open`
column (as the export writes it: 1 open, 0 set aside) sets whether a position is in the queue;
without it a position keeps its state, so an exported file imports again unchanged. A file
with only some columns changes only those: for an existing position the part type and the other
values stay, and an empty cell for a value the position does not have adds nothing.

A text object of a template either maps to a value column (`serialno`) or a composed value
(`=Batch {batch}/{year}`, with `{today} {date} {year} {yy} {month} {day} {week}`), or it has no
source and is **fixed text**: marked as designed in the `.ezd`, never filled, and an order asks
nothing for it (0.7.8; before, every object needed a source before the template could be
activated). The portal knows no column names of its own: the columns are whatever the templates
read. (The test template's `tag` / `dn` / `pn` are not suggested for other templates.)

**Orders** (screen *Aufträge*): an order has an order number, an optional part, a template, a
laser date. (The order **status** – *In Prüfung*, *Zurückgestellt*, *Bereit zum Lasern*, *In Arbeit*,
*Erledigt* – is **taken out for now** (0.7.7): not shown, and every open order is in the queue. It is
still stored and kept up to date by marking; `ORDER_STATUS_ON` in `backend/service.py` and
`static/app.js` brings it back.) Each position may have its own template ("wie Auftrag" = the order's). Each order shows the
columns its templates read; values, part and template are edited in place. Parts and templates
are many-to-many (Templates, *Teiletypen*).

**Queue** (screen *Warteschlange*): the planning board. It holds the open positions of all orders,
cut into **runs**: one template per run, as many plates as the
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
  count as marked. The mark log notes the object. *Choose pens …* leaves out the objects of
  chosen pens for this run, e.g. a logo already on the part (needs `laser.pen_adjust`).
- **Templates** (simplified in 0.7.7): an overview (newest version and its state, the active one when
  it is older, part types; test template and DXF under *Mehr*) and an editor per version with
  1 file (*Read fields again* keeps the mapping), 2 field mapping (object → source column),
  3 part types. *Erweitert* (closed by default, remembered per browser, with the number of hints on it)
  holds max. length / required / kind per field, plates per run, pens, DXF and export. **One
  *Speichern*:** a version that is not active becomes active when nothing stops it; what still does is
  listed at the top. New versions are uploaded from the editor.
- **Template editor** (0.7.9, *Bearbeiten …* at step 1): rename or name objects, change a text,
  move / scale / turn by numbers (mm, degrees), change the pen, delete, add a text. The changes
  (`common/ezd_edit.py`) are drawn without the laser (`POST /api/templates/{id}/edit/check`) and
  saved as a **new, inactive version** through the DLL (`lmc1_MoveEnt`, `lmc1_ScaleEnt`,
  `lmc1_RotateEnt`, `lmc1_DeleteEnt`, `lmc1_ChangeEntName`, `lmc1_SetEntAllChildPen`,
  `lmc1_AddTextToLib`, `lmc1_ChangeTextByName`, `lmc1_SetEntityName`). The agent then loads the
  saved file again and compares it with the base: every object, text, font and pen that was not
  changed must be as it was, else the file is removed and the differences are shown. Mapping,
  plate size and alignment are taken over; a renamed object keeps its mapping.
  **Not yet tried on the laser:** run the smoke test (it now checks the editor calls in memory)
  and try the first edits on scrap.
- **Station → Test the laser:** open a logged test job (template `test`, made by the DLL), live
  door state and *Close door*.
- **Station → Set up the wiring:** the 16 inputs (the one that changes when the door moves can be
  saved as `door_input_bit`), and *Find an output*: switches one output briefly (confirmation
  first) and saves it as `door_close_output_bit` if it closed the door. *All outputs off* writes 0
  to all 16 outputs at once (`lmc1_WritePort(0)`, e.g. a relay that keeps clicking; logged in the
  change log). Saved settings take effect after a restart.
- **Station → Set up the wiring → Buttons and switches** (`laser.io_signals`, `common/io_signals.py`):
  assign which input is the door's closed/open end switch, Start, Stop, the auto door switch, the
  emergency-stop circuit, focus up/down or a custom signal, by pressing it while the inputs are
  polled every 0.05 s. Buttons (pressed and released), switches (stay) and the door's two end
  switches (one closing motion; the travel time is measured) are told apart; the level that means
  "active" is recorded per input (NO contacts to GND usually read 0 when actuated). A signal that
  does not change any input is noted as "not on the controller" (the FIBER-M board has only 6
  inputs). Applies at once (`PUT /io-signals`) and is saved in the settings. Then: door state
  closed / open / moving / stuck (between the end switches for 3× the travel time, at least 3 s) /
  fault (both active); "closed" only from the closed end switch, never from "not open"; Start and
  Stop count after two equal reads (0.05 s polling, so a 0.1 s tap counts); Stop ends the red light; a switch outside its
  working position and a stuck door are shown at the top. With a door output set
  (`door_close_output_bit`), Mark closes the door first and waits for the closed end switch.
  Display and lock-out only: the machine's safety circuits stay hard-wired.
  **XL-BOX4 (manual NOTXLBOX4US-R05, "autonomous workstation" mode):** the button box (J16) and the
  door sensors belong to the XL-BOX's UC board, which runs the cycle (Start → door closes → start
  signal to the laser → door opens after marking; manual door mode after power-on; a flashing mode
  lamp is a fault that START acknowledges). The laser board normally sees only that start signal,
  plus the user inputs IN1–IN10 / outputs OUT2–OUT7 on J15. Door sensor contacts are reachable only
  on J21 in "laser independent" mode. How the XL-BOX learns that marking has ended: most likely
  output 0, which SIC Laser PC holds high while marking (Port tab, 8 Dec 2026; `laser.cycle_output_bit`);
  to confirm by watching whether the door re-opens after a portal mark.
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
  placeholder, e.g. `{serialno}` or `Batch {batch}`. Uploading the `.ezd` turns that into the
  mapping (`serialno`, or the composed value `=Batch {batch}`); a placeholder in a new version wins
  over the mapping copied from the previous one. Objects without one stay fixed text unless
  mapped by hand.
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
| A job or run marked in full is unloaded (START cannot mark it twice); the page shows Markiert with Nächste Position / Zur Liste, Nachmarkieren loads it again (0.8.11) | `Portal._unload_after_mark`, `doneHtml` in `static/app.js` |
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
| Test burns only for admins at the machine, only with the door seen closed (refused without `door_input_bit`), Stop works | `Controller.test_burn`, `backend/app.py` (`station_admin`) |
| Driver process gone (killed, crashed): the input poll puts the agent in Error at once, so *Reconnect* is offered | `Controller._poll_failed` |
| Named buttons, switches and door end switches: door state, Start/Stop, warnings, close-then-mark | `common/io_signals.py`, `Controller.door_state`, `learnSignal` in `app.js` |

## Not done yet

- Camera: tried with a real camera and real parts at a desk, with the simulated laser; not yet on the
  machine with its real red light. The check after marking, several plates per run and moving the height by
  software are not built (design note, parts 4 and 5).
- The real source database: connection and queries (open question 1).
- Serial/date objects, barcodes, fonts, board status, field size and test burns use DLL calls
  that have not run on the board yet (`docs/sdk-notes.md`, "Station extras"): the smoke test's
  extras step checks them. EzCad functions kept for later: `docs/ezcad-future-features.md`.
- Stop for SDK versions without `lmc1_StopMark` (owner-window messages; which message is unknown).
- A sharp layout preview from the DLL; the preview shows boxes, values and the file's small picture.
- Buttons and switches have not been assigned on the real machine yet. A press shorter than the poll
  interval can still be missed: the board's input latch (`lmc1_EnableLockInputPort`,
  `lmc1_ReadLockPort`, `lmc1_ClearLockInputPort`) would catch it, but its behaviour is undocumented
  and must be tried on the board first. During a mark the input port is not read (the DLL call
  blocks), so the panel's Stop button acts through the machine itself then, not through the portal.

## What the software does with the button box and the safety circuit (0.6.1, 0.6.2)

- **START** (assigned at the station, or the older `laser.start_input_bit`): the agent detects the
  press (inputs sampled every 50 ms, also after each red-light pass; a button held when the agent
  connects is not a press) and sends a numbered `button` event. The station screen marks the job it
  has open or shows why it cannot. A mark needs the signed-in operator, so no screen means no mark.
- **STOP** (assigned at the station): ends the red light. It stops a mark only with
  `laser.inputs_while_marking`, which reads the inputs from a second thread while `lmc1_Mark` runs,
  over a path that cannot hold up Stop. **Not confirmed on hardware**: try on scrap first.
- **Door, emergency stop**: they power the laser source off while the DLL still ends the mark
  normally. After every plate the agent reads the door again (and the laser-ready flag with
  `laser.require_laser_ready`); a mark that was cut off is logged as failed, the agent stays Idle.
  A door opened and closed again during a mark is only noticed with `laser.inputs_while_marking`.
- **Door opened by the machine after the mark** (0.8.10): some door drives open the door as soon as
  the mark ends, so the door reads open at the end check of a mark that went through.
  `laser.door_opens_after_mark: true` counts such a mark as done (the door is still read before a
  mark starts). With `laser.inputs_while_marking` the agent also tells it on its own: a door seen
  closed less than 0.5 s before the mark ended was opened by the machine, not by a person.
- **START as acknowledgement** (0.6.2): the box flashes its mode lamp on a fault and START then
  acknowledges it. After a fault the agent saw (door stuck, both door end switches active, safety
  circuit open, a mark that failed, was cut off, or was stopped while the door switch is not on
  manual) the next START press is taken as that acknowledgement and marks nothing; the screen says
  "press START again". The press after it marks, and so does Mark on the screen.
  `laser.start_ack_after_fault: false` makes every press a start again. **Not confirmed on
  hardware** whether the box passes its acknowledge press on to the board at all.
- **Automatic door** (0.6.2): a Mark within 3 s of a START press waits for the box to close the door
  (1.5 s to leave the open end switch, then until closed or stuck) instead of refusing "door open";
  a door that is already moving is always waited for. With the door switch on manual, or for Mark
  on the screen with the door open, the mark is refused at once as before.
- **Cycle in progress** (0.6.2, XL-Box J14 pins 18/19): with `laser.cycle_output_bit` set, that
  output is switched to `laser.cycle_output_level` before the first plate and back after the last,
  also when the mark fails or is stopped; other outputs are left as they are. Without it nothing is
  switched, but the outputs are still read and logged before and after every mark. If the door is
  still closed after a mark with the door switch on auto, the screen and the log say that the box
  did not re-open it. **Not confirmed on hardware**: which output it is, its level, and whether the
  box needs the signal in workstation mode at all.

- **Start condition of the template** (0.7.6, `laser.mark_input_condition`): SIC Laser PC's templates
  can hold an *IO Input* object ("Wait IO input"), and `lmc1_Mark` runs it: with the inputs not as it
  wants, the mark waits inside the DLL and does not return (the hanging marks of 3 and 8 Dec). The
  setting is that condition as 16 characters, input 15 first as in the log: `1` on, `0` off, `x` not
  checked (the greyed tick in SIC Laser PC). Before a mark the agent waits up to
  `laser.mark_input_wait_s` (5 s) for it, e.g. for the start pulse to end or the door to finish closing,
  and otherwise refuses: *"inputs not ready to mark (laser.mark_input_condition): must be off: 2, 3"*,
  on the screen in German. Nothing is fired and the job stays loaded. Before every further plate of a
  run it is read again without waiting; a plate that would hang is not fired and the run ends as
  failed. It also applies to *Mark this object only*. For `30x Griffschild 180°.ezd`:
  `"00xx xx00 xxx0 0000"` (docs/sdk-notes.md, "Found on site, 8 Dec 2026"). null = no check.
- **What SIC Laser PC uses** (F3 → Port, 8 Dec 2026): start = **input 9** (pulse, the box's start signal
  after it closed the door), Stop = **input 4**, **output 0** high while marking; door, laser ready and
  red-light I/O are not used. So for the portal: START = input 9, Stopp = input 4,
  `laser.cycle_output_bit: 0` with `cycle_output_level: 1`. **To try on scrap.**

Every change of the inputs is written to the agent's log with the bits, which input moved and what it
is assigned to, what the agent read it as (door state, buttons, switches), the state and the thread
that read it; so is the assignment itself, every button press and every press not acted on, the
readings before and after each mark with the verdict, and (in the portal's log) what the station
screen did with a START press, under the same press number.

## Camera in the laser compartment (0.7.2; fixed to the housing since 0.8.16)

A USB camera in the compartment gives a **live view**, once calibrated **puts the layout on the
part** (x, y and angle), and as a separate function **checks the focus**.

**Where it sits (`camera.mount`, 0.8.16).** `housing` (default, recommended): fixed to the housing,
looking at the field from the side. Its picture stays where it is but for knocks, which gives three things a camera on
the head cannot: the **empty field** is taken once and holds for every part and template (plates are
then found as what differs from it, so a jig or the table is never taken for one); a **knocked
camera is allowed for** (before every measurement the picture is compared with the one taken at
calibration; table, jig and housing show by how much the view moved or turned, and the calibration and
the empty field go along; on a table too plain for that, aligning looks at where the red frame is seen, and only when that is not
where it is expected draws it at four to eight places around the field (`_view_by_red`; places on a raised
part do not agree with the others and are left out); a knock in the middle of a measurement is noticed and it is done again; what
cannot be told leaves it as last seen: the result is measured with the red light in the same picture as
the part, so an offset cancels out); and the picture does not
change while the column moves. A part lying higher looks larger to it: plates are found by their
proportions (up to 1.5 × their size), and auto-align learns how much larger from how far the
red-light frame moved for the step it was given, so it still lands within the tolerance. One picture
of the two focus dots gives the distance but not the direction; the focus window adds it from the
column's movement (*Richtige Richtung: weiter so* / *Falsche Richtung*). `head`: on the laser head, as
designed first (below); the empty field is per template and at focus height, no check for a moved
camera, the focus direction from one picture. Design, limits, where to fix
the camera and what is still open: [`docs/superpowers/specs/2026-12-05-camera-design.md`](docs/superpowers/specs/2026-12-05-camera-design.md).
Idea for later: [fixed markers round the part](docs/ideas/edge-markers/README.md), with a sheet to print.

**Trying a change of the recognition on kept pictures:** `python tools/camera_replay.py SET.json` runs the part
search (and the reading of the red frame) again on pictures described in a small JSON file, and prints for each
whether the part is found, where, and how long it took; for pictures of one unmoved part, how far apart it is found.
`--save before.json` before a change and `--against before.json` after it tell what is lost, new, moved or slower
(exit code 1 when a part is no longer found). The file's head says how the JSON is written. It runs the functions of
`vision.py` in the station's order, not the station: no laser, no steps of the layout.
**The camera is optional**: with `camera.source: "off"` (the default) the portal shows none of this.
Tested against a drawn camera picture (`sickshitserver.exe demo` shows it) and with a real camera and real
parts at a desk, the laser simulated; not on the machine.

- **Set up:** `camera.source: "usb"` in the settings (`device` 0 = first camera; *Station → Kamera →
  Kameras suchen* lists them), restart. Needs OpenCV (`pip install ".[camera]"`; the build scripts put
  it into the exe). Without it, or where it does not load, the portal runs as before and says so.
- **Live view:** on the job and run pages (card *Kamera*), in the *Ausrichten* window and on the
  Station screen; office PCs see it too. The camera is opened while somebody looks and closed 6 s
  after.
- **Calibrate** (*Station → Kamera → Einmessen*, admin at the machine, once): no job is needed. Lay a
  flat part (sheet, offcut, card) in the middle of the field at focus height, close the door, enter its
  width and height. The laser burns a pattern of crosses inside that area (test burn `target`,
  `common/target.py`: 3 to 7 crosses a row about 18 mm apart, and one marker cross beside the top left
  corner that tells how the picture is turned or mirrored). The camera compares the pictures before and
  after burning, finds every cross to a fraction of a pixel and fits pixel → mm to them. The same size
  always gives the same crosses, and they are where the beam is, not where the red light is (until
  0.8.32 the red-light frame of the loaded job was moved to nine places: it depended on the job, and
  the red light is hard to see on bright or shiny parts). The larger the part, the more accurate towards
  the edge of the field. Again after the camera was mounted elsewhere or its picture size changed, not
  after a knock. Calibrations made with the red light still count; the Station says to redo them.
  **Rotlicht zeigen** in the same dialog first shows the entered area with the red light (agent
  `POST /preview/box`: a rectangle of exactly that size, checked against the laser's own outline), so
  the operator sees that the crosses land on the part; burning turns the light off first. With the door
  open the dialog waits for **START** at the machine (0.8.37: in automatic mode the button box closes the
  door only on that press): the lens is focused beforehand, the crosses are burnt once the door is seen
  closed. STOP before that burns nothing. Since 0.8.40 the box is told that a cycle runs
  (`laser.cycle_output_bit`) as soon as the door is seen closed, until the picture after burning is taken:
  without that it opened the door again before anything was burnt (22 Dec 2026). The agent ends it on STOP,
  on a fault, and by itself after 20 s (`Controller.cycle_hold`).
- **Calibrate with a printout** (0.8.35, *Station → Kamera → Mit Ausdruck einmessen*, nothing is burnt): the
  sheet (`GET /api/camera/sheet`, `backend/camera_sheet.py`) is an A4 page with 24 markers (ArUco 4x4),
  a dashed red frame and two rulers of 100 mm and 50 mm with a tick every mm. Print it at 100 % and
  measure the rulers. Lay it flat at focus height, *Rotlicht zeigen* (the laser shows the frame's size)
  and push the sheet until the dashed frame lies roughly under the light, then *Einmessen*: the camera
  reads the markers with the light off (pixel → sheet mm), then where the red frame and its left half
  lie on the sheet (where the sheet lies in the field, how far it is turned, which way round). The
  millimetres come from the sheet, so the rulers must be right. The red frame's own size is only shown
  (until 0.8.36 more than 1.5 % off was refused, though a red light is often a few percent smaller than
  the beam: 4 % measured); above 102.5 % (a sheet printed too small) or below 90 % is still refused. It
  measures the red light, not the beam: where the laser's settings shift one against the other, the
  burnt crosses are more exact. Afterwards take the sheet out and take the empty field.
- **Round parts with a handle** (orifice plates, blanks): taught once with "Auf dem Griff einlernen",
  the layout keeps its place from the end of the handle on parts of every size. A bore hole near that
  end is used when there is one. A handle too narrow for the layout is refused.
- **"Teil erkennen"** says which taught part lies there, by its outline, and whether it is the loaded
  job's. Two templates that fit alike are both named, none is picked. Aligning says it too, beside the
  placement picture: the part found, or which taught part lies there instead of the loaded job's.
- **Autofocus cameras** focus once when calibrating and are then locked there.
- **Testing at a desk, without a laser** (`laser.driver: "mock"` with `camera.source: "usb"`, testing only):
  *Station → Kamera → Messblatt drucken* gives a sheet of markers (A4, print at 100 %); laid in the
  picture, *Einmessen* calibrates from it instead of from burnt crosses. Take the sheet away, load a job
  and take the empty field. The simulated laser's red frame is then drawn into the live picture, so
  finding the part, aligning and teaching run on real pictures. The frame is drawn on the sheet's plane,
  not on top of a tall part. With a real laser this testing sheet is not offered (the printout above is)
  and such a calibration is ignored.
- **Align automatically** (*Ausrichten* window, operator at the machine): red light off, the camera
  finds a rectangle of the template's plate size; red light on, it finds the frame; the alignment is
  moved by what is missing and measured again until it is within `camera.tolerance_mm` /
  `tolerance_deg`. The red light stays on; the picture shows part (green), target (dashed) and frame
  (red). *Nur messen* moves nothing. *Lage auf dem Teil merken* keeps where the frame sits on a part
  aligned by hand as the template's target (default: centred and parallel).
- **Which part a template is for** (0.8.41): *Vorlagen* → the template → *Teil und Kamera*. There is its
  plate size, and what the camera looks for: a plate of this size, or a taught part. A template connected
  to a part takes the place of the layout over from another template with the same layout on that part;
  otherwise only the place is still to be kept (*Lage auf dem Teil merken*), and until then it is not
  aligned. *Vorlagen → Eingelernte Teile* lists every taught part with its outline and its templates, to
  connect, disconnect or delete. Connections can be changed at any PC, teaching needs the laser PC. The
  *Ausrichten* window is for the daily work and links there; operators, who have no *Vorlagen* page, still
  find the teaching steps in it.
- **Plates that mirror the lamps** (0.8.43, camera on the head): a brushed plate is in places as light as the
  paper under it, and only some of it was taught or found. Where the template has a plate size (step 4) the
  whole plate is now taken, by its four edges. Plates taught before with only some of their outline are to be
  taught again. The red frame is measured by its four lines, and a reflection is no longer taken for it.
- **No overshooting** (0.8.44): when aligning ends outside the tolerance, the frame goes back to where it fitted
  best, not where the last step left it. A picture with the red frame only partly drawn is taken again.
- **Calibrating at a high camera resolution** (0.8.45): the larger the picture, the more pixels wide is a gap in a
  burnt line, and a cross fell into pieces; and the more a small shake between the two pictures counts on brushed
  metal. The pieces are put together, the shake is taken out. The log tells the format the camera sends in: not
  MJPG means about one large picture per second. A change of the resolution still needs a new calibration.
- **Camera resolution as a choice** (0.8.46): one list in the settings instead of `width` and `height` as numbers;
  *Other …* still takes any size.
- **Picture format to choose** (0.8.47): `camera.format` MJPG (compressed, fast) or YUY2 (not compressed, 1 or 2 large
  pictures per second). The live view, the log and the kept pictures' numbers tell which one was in use, and
  where the time went.
- **Where the time goes** (0.8.47): the log and the JSON next to the pictures (`seconds.laps`, `seconds.red_pass`) list
  every step of an alignment with its time and how long the laser takes to draw the frame once. The red light is switched
  on while the part is still being looked for, so its first pass costs no waiting.
- **Autofocus to choose** (0.8.47): `camera.autofocus` calibration (once, then locked) or measurement (anew before each).
- **A plate may lie any way round** (0.8.47): no more limit of 45°. A hole, a mark or a cut-off corner tells which end is
  up (before, a plate put in upside down was marked upside down); not seen clearly, it is refused. A plate without any
  fits either way. Parts taught before must be taught again for this. Finding a part takes about half the computing.
- **Library of detections** (0.8.42): every aligning, measuring, teaching, checking and *Teil erkennen* is
  kept, the good ones as well as the failed, with its picture (part green, red-light frame red, where the
  frame belongs dashed yellow) and all its numbers next to their limits. *Vorlagen → Eingelernte Teile →
  Erkennungen* or the template's *Teil und Kamera* shows those of one part, with what was taught for it;
  *Alle Erkennungen* shows all. The newest 200 of each part (or of each template without one) are kept:
  numbers in the portal's database, pictures in the data folder's `logs\camera\library`, about 200 KB each.
  With `camera.keep_pictures: "off"` only the numbers are kept. The zip with camera pictures contains them.
- **Parts of any shape** (pipes, vessels, round parts): *Vorlagen* → the template → *Teil und Kamera* →
  *Teil einlernen und prüfen* (offers to load an open job with the template). Step 1, the part out: *Leeres Feld aufnehmen*. Step 2, one part in and the frame aligned by hand: *Teil einlernen*.
  Step 3, *Prüfen*: the part is moved, turned and put down the other way round, aligned onto each time, and
  the operator says whether the marking sits right. Only turns that show on the part are asked for; the
  answers are kept with the taught part. Step 3 is no condition for marking.
  From then on the camera finds every part of that template by its outline and puts the frame where
  it sat on the taught one. A part that looks the same turned round (pipe, ring) is read in the turn
  nearest to the taught position: put in just across, always turned the same way (anticlockwise). Any part may
  lie any way round. Where the outline looks the same turned, a hole, a mark or a cut-off corner tells which end is
  up; it is found while teaching. A part without any is marked in whichever turn is nearest.
  Without teaching, the camera looks for a plate of the template's size.
- **One part, several templates** (0.8.34): a part is taught once per **part type** (the job's part
  type), not per template. The outline or handle is kept as `part:<part type>`; each template keeps only
  where its layout sits on it (`target:<template>` with `"part"`). For a further template of the same
  part type: load its job, align the red-light frame on the part by hand, *Lage auf dem Teil merken*. The
  part need not lie where it lay before. Teaching the part again (*Teil einlernen*) keeps the other
  templates' places on it. If it looks like another part, they keep the old outline as their own.
  Recognition names the part type and its templates. Teaching taught before 0.8.34 stays per template
  until it is taught again.
- **Round parts with a handle, of any size:** *Auf dem Griff einlernen* keeps the place on the handle (from its end,
  or its bore hole). The handle may point any way. **An arm in the picture** does not matter (0.8.29): the
  handle is then found by itself, as the strip of the taught width with the table's grain around it
  (`vision.handle_like`). Where that fails (an arm over the part, a table without grain) the camera looks
  again for up to 8 s.
- **Placement preview:** once a job is loaded and the camera is calibrated, the layout with its values
  is drawn onto the camera picture where the laser will mark it: above *Markieren* (zoomed in) and in
  the *Ausrichten* window. It follows every change of the alignment and says whether the place was
  measured with the red light, how far off it was, and by how much the layout sticks out of the part.
  It only shows: marking is never blocked by it, nor by a missing camera. Until the place is measured, a
  dashed outline shows where the part has to lie. While a job is loaded and the red light is off, every
  still picture that differs from the last one is searched once (`_watched`): the part found is outlined,
  zoomed to and named; nothing moves before aligning. *Automatisch ausrichten* is beside the picture. A
  measurement ends when the part is moved or taken away, or the job is loaded again.
- **Supplied template** (`laserportal/backend/shipped/*.json`): the Templates screen offers to create
  *Griffschild*, with its fields and its taught handle. The agent lays the texts out with the DLL, loads the
  file again and compares every text's place and size; a difference above 0.3 mm refuses it. Not yet tried
  with the real DLL.
- **Focus check** (*Fokus prüfen* on the camera card and on Station; its own window, never part of
  aligning): the camera reads the machine's two red focus pointers, which meet on the surface at the
  focus distance, and says twice a second *Kopf 2,4 mm ▲ hoch*, *▼ runter* or *Im Fokus* (within
  `camera.focus_tolerance_mm`). The operator moves the column with its switch; **the portal moves
  nothing**. Taught once by an admin with a gauge block (*Fokus einlernen*: dots at focus, then the
  gauge on). Not while the red light is on: its frame is as red as the dots.
- **Alignment and focus are separate.** Aligning does not change or need the height; the focus check
  does not touch the alignment. A camera on the laser head (`mount: "head"`) is only as calibrated
  when the head is at focus height: **focus first, then align**; a fixed camera does not care. When
  the focus was taught, the *Ausrichten* window adds one small grey line to a measurement taken out of focus
  (*Hinweis zum Fokus: Kopf 2,4 mm ▲ hoch*), and with the camera on the head a part that is not
  found then names the focus as a likely reason. It is a note: the layout is aligned all the same, and
  without focus teaching nothing is said.
- Limits for now: one part per run; the part needs contrast to the table (or, with an empty field, to
  it); a part turned by 180° is
  not noticed unless its outline shows it; the height is not moved by software (that needs relays
  across the column's switch).

**Pictures of the red light, quickly (0.8.18).** The camera no longer waits a fixed time
(`camera.settle_ms`) after the red light was switched on or moved. The agent tells, in its status
(`preview.drawing`, `preview.shown`), which alignment the pass it draws now and its last whole pass
have; the camera takes its pictures as soon as a pass at the alignment it set has begun. It then
takes pictures one by one until two in a row add nothing to the outline gathered so far
(`vision.RedGathering`; at most `frames` that show red light), and never before the laser has drawn the
frame once from end to end: with a slow red light many pictures in a row show the same side and look
alike (at most 10 s for one place). A calibration that took 11 s in the
demo takes about 5 s; with a 30 fps camera and a red-light pass of 50 ms about 2 s instead of 7.5 s.
Measuring and auto-align take their pictures the same way. A slow red light (a large layout) is no
longer taken in the middle of its move: the camera waits for it, however long the pass. `settle_ms`
is used only with an agent older than 0.8.18, which does not tell.

**Measure and auto-align, quickly (0.8.19).** Two pictures of the red light suffice when each shows
the whole outline (the second adds nothing and shows nearly all of it by itself); a galvo caught
part-way still gets pictures until the outline is whole. The picture without the red light no longer
skips pictures nor waits when the red light was off already: the camera's last picture (at most
0.25 s old) and the next two. In the demo (12 pictures a second) a measurement takes 0.5 s (1.9 s in
0.8.17), auto-align with two steps 1.25 s (4.2 s); with a 30 fps camera 0.3 s and 0.7 s.

**Logging and diagnostic pictures (0.8.17).** Everything the camera does is in `portal.log` (Logs page),
logger `laserportal.camera`, so a refusal on the machine can be understood and the limits tuned
afterwards:

- Every action (calibrate, measure, auto-align, teach, empty field, focus teaching, position check)
  gets a number: `camera #12 auto-align: ...`. Search for `#12` to see one action whole. It starts
  with what it was asked (`start: by=op`), and ends with one line: `ok` / `refused` / `not-converged`
  / `moved` / `error`, the message, the numbers behind a refusal as JSON, and where the time went
  (`14 pictures 0.30 s, waiting for the red light 0.12 s, laser 0.03 s, analysis and rest 0.12 s`).
- In between: the calibration's target (size, crosses), the crosses seen and taken, and the fit with
  the error per cross; the position check (shift, how many patches
  agree); what was looked for (plate size and scale range, empty field own / shared / none / stale,
  target, focus); **every candidate of the plate search, taken or rejected and why** (size, shape),
  with its size, scale, how far its sides are off, how filled it is; for a taught part the area
  against the taught one, how far the outlines are apart, the turn and shift; for each step the frame
  (where, size, lit pixels, strength), the part, how far off against the tolerance, the correction
  in laser mm and the picture scale (from the plate or learned), the alignment before → after, and
  how the scale was learned from the step.
- The focus check (asked twice a second) writes a line only when what it tells the operator changes;
  each reading is at DEBUG. The camera itself: first picture and its size after opening, pictures
  per second when it closes.
- **Photo after each marking** (`camera.photo_after_mark`, on by default when there is a camera): the
  camera goes on while the laser marks, and right after the end one full picture is kept with the
  marking (`backend/photos.py`; a run of several plates has one photo for all). The page after the
  marking shows it; *Foto* in the list of attempts and in the history opens it
  (`GET /api/marks/<run>/photo.jpg`). Files `<run>.jpg` in the data folder under `photos`, about 1 MB
  each, never deleted by the program; none is written below 500 MB of free disk. The nightly copy puts
  the new ones into one folder `photos` on the share. A camera without a picture is a line in the log
  and never disturbs the marking.
- **Pictures** (`camera.keep_pictures`): of an action that was refused, went wrong, did not reach the
  tolerance or found the camera moved, the pictures it looked at (`off`, `on` = all red-light
  pictures at once, `empty`, for the position check `now` and `calibrated`) and a `.json` with its
  numbers and log lines, in the data folder under `logs\camera`, named
  `<date>-<time>-<number>-<action>-<outcome>-*`; the newest 400 files are kept. `all` keeps them for
  every action (for tuning), `off` none. Admins open them from any PC: Station → Kamera →
  *Diagnosebilder* (`GET /api/camera/pictures`).
  With `failures`, teaching and teach-check are kept as well. The picture named `found` has the part (green),
  the red frame and where it belongs (dashed yellow) drawn in.
  The `.json` also holds what running the analysis again elsewhere needs (calibration, taught part, sizes, every
  reading of the frame): `python tools/camera_replay.py <that .json>`, its pictures beside it. For trying out on the
  machine set `all`: the newest 2000 files are then kept (about 400 MB).
- **A plate is measured by its four edges** near where a patch of about its size was seen; the patch, with the shadow
  beside the plate in it, only says where to look. Teach plates again that were taught before this.
- **The red frame is drawn as seldom as possible:** readings of it near its place count together. When two agree and
  their middle is within the tolerance it is done; when three scatter too much, no further step is tried.

| Rule | Where |
| --- | --- |
| Every camera action numbered, timed, its outcome and refusal numbers in one line; pictures kept for failures | `CameraStation._action`, `_keep`, `vision.VisionError.detail` |
| Red-light pictures taken once the agent draws the frame at its new place, until the outline is whole; no fixed wait | `CameraStation._red_drawn`, `_on_frames`, `vision.RedGathering`, agent `status.preview.drawing/shown` |
| One capture thread for all viewers; closes when nobody looks; a camera pulled out is retried | `backend/camera.py` |
| Red light found by comparing with the picture without it; a bright part counts against its headroom | `backend/vision.py` (`red_rise`) |
| Pixel → mm from crosses burnt at known places (any job or none); a fit worse than 1 mm is refused | `CameraStation.calibrate`, `common/target.py`, `vision.find_crosses`, `vision.match_target` |
| Or from a printed sheet of markers and the red light's frame on it; printed too small: refused | `CameraStation._calibrate_printed_body`, `backend/camera_sheet.py`, agent `Controller.preview_box` |
| The red light shows where the calibration burns or where the sheet goes, before anything happens | `CameraStation.show_box`, `POST /api/camera/calibrate/light` |
| Frame and part compared in one picture; moved, then measured again | `CameraStation.auto_align`, `vision.correction` |
| A part beyond the alignment's limits: refused, nothing moved; it may lie turned by any angle | `CameraStation.auto_align` |
| A handle beside an arm: table and part told apart by the table's grain, whatever the light does; only the taught width and bore hole count | `vision.handle_like`, `CameraStation._handle_in` |
| Only the station moves the layout; calibrating is for admins; looking is for everyone signed in | `backend/app.py` (`/api/camera/*`) |
| A part of any shape: what differs from the empty field, laid over the taught outline; another part is refused | `vision.part_outline`, `vision.lay_over`, `CameraStation._prepare` |
| What was taught is tried out in other places: at least 10 mm, 20° and 120° from the taught one; "no" forgets the places that were right | `CameraStation.check_teaching`, `answer_check`, `vision.turned_over` |
| Focus from one picture of the two red dots; tells only, switches nothing; refuses while the red light is on | `vision.find_red_dots`, `vision.focus_height`, `CameraStation.focus` |
| Focus taught with a gauge: dots at focus, dots with the surface a known amount higher | `CameraStation.focus_teach`, `vision.fit_focus` |
| Teaching parts is for the operator at the station, teaching the focus for admins; reading the focus for everyone | `backend/app.py` |
| Aligning out of focus: a note from the dots in the picture it takes anyway, never a condition | `CameraStation._focus_note`, `_prepare` |
| Demo buttons for what is done by hand exist only with the drawn camera | `CameraStation.mock`, `camera_scene.Scene.demo` |
| Calibration, targets and pictures in the database (in the backup), changes in the change log (without outlines and pictures) | `camera_data`, `CameraStation._put` |
| Fixed camera: picture compared with the one from calibrating before every measurement, empty field and teaching; moved > 2 px: refused | `vision.picture_shift`, `CameraStation._check_position` |
| Camera on the head: a bare plate on a bare table, hidden by reflections: found by its four edges; what stands out in the empty field too is none | `vision.fit_plates` |
| Camera on the head: a plate taught by its outline that mirrors the lamps, so that only some of it differs from the empty field: the whole plate by its edges and the template's plate size; not made out whole: refused | `vision.whole_plate`, `CameraStation._outline_of` |
| Fixed camera: one empty field for every template without its own; plates found against it, by proportion up to 1.5 × their size | `CameraStation._empty_record`, `vision.find_plates(empty=, scale=)` |
| A part lying higher: the correction in real mm, scaled by how far the frame moved for the last step | `CameraStation._learn_scale`, `_see_outline` |
| Focus direction from the column's movement (the line through the last 1.5 s of readings) | `CameraStation._focus_trend` |

## sic-sniffer: what SIC Laser PC does with the board (0.6.3)

Found on site (3 Dec 2026): in "autonomous workstation" mode the XL-BOX closes the door on START
**only while SIC Laser PC runs**; with SickShitServer instead, START does nothing, and Mark on the
screen calls `lmc1_Mark` with the door open, which then does not return. So SIC Laser PC gives the box
something the portal does not (an output held on, most likely, or a link of its own). On 8 Dec its Port tab
and the template showed two such things: output 0 high while marking, and an *IO Input* object in the
.ezd that `lmc1_Mark` waits in until the inputs match (see "Start condition of the template" above).

**Not in the releases since 0.8.40.** To build it: `pip install "frida==17.15.5"`, then
`python packaging/build.py --with-sniffer`; or take it from the 0.8.38 zip. An update to 0.8.40 or later
removes the `sic-sniffer` folder; a copy with its logs stays in `versions\<old version>\` as long as
that version is kept.

`SickShitServer\sic-sniffer\sic-sniffer.exe` (source `tools/sic_sniffer.py`) attaches to the running SIC Laser PC with [Frida](https://frida.re) and logs, with
timestamps and thread, its calls into `Lmc1.dll`, `MarkEzd.dll` and `LMCMIO.dll`: every output written
(`CLmcDev::WritePort`, `lmc1_WritePort`) and input read (`CLmcDev::ReadPort`, `lmc1_ReadPort`, only
when the value changes) as 16 bits, the mark and red-light calls with their duration, any COM port it
opens with the bytes written and read, and the device paths it opens. Identical repeated calls are
folded into one line with a count. At the end a summary: calls per function, the output and input
values seen, the bits ever on and the bits that changed. It writes no file except its log
(`sic-sniff-<date>-<time>.log` next to the exe) and changes nothing in SIC Laser PC's folder.

1. End SickShitServer (tray icon > End) and SIC Laser PC.
2. Double-click `sniff-from-start.cmd` in the `sic-sniffer` folder (0.7.3, `sic-sniffer.exe --spawn`):
   it starts SIC Laser PC itself, suspended until the hooks are in place, so the log also has what
   SIC Laser PC does while it starts: the board initialisation and any output it switches on once and
   then holds (a "ready" signal for the XL-BOX would be one). Without a path it takes `SIC Laser PC.exe`
   (or `EzCad2.exe`) from `laser.ezcad_dir` in `sickshitserver.json`, else from the usual folders;
   `--spawn "C:\...\SIC Laser PC.exe"` names it. It refuses while SIC Laser PC already runs
   (or SickShitServer holds the board): a second SIC Laser PC next to the first takes the board from it.
   Or attach to a running SIC Laser PC: double-click `sic-sniffer.exe` (it finds the program that has
   the laser DLLs loaded, or waits for it; `--pid <n>` picks one). That misses the start-up.
   "Access denied": right-click > Run as administrator.
3. Load a file. Selector on Automatik, START on the box, door closes, mark, door opens. Then Enter in
   the window. SIC Laser PC keeps running.
4. Send the log.

**SIC Laser PC closes when the sniffer attaches** (on site, 7 Dec 2026: double-clicked
`sic-sniffer.exe` while SIC Laser PC ran; SIC Laser PC closed without a message and the sniffer's
window hardly showed). Both vanishing at once points to an antivirus that stops the injection of
Frida's agent DLL and ends both programs; a crash of the agent in SIC Laser PC is the other
possibility. Since 0.7.5 the sniffer says how far it got:

- The log is opened first and each step is on the disk before it is taken (Windows version, as
  administrator or not, Frida loaded, *step 1/4 connecting* = injecting the agent, *2/4* loading the
  script and only looking, *3/4* hooking the DLLs, *4/4* COM ports). The log's last line is the step
  it died in.
- Exceptions in SIC Laser PC while the sniffer is in it (module + offset, address read or written) go
  straight into `sic-sniff-<…>-exceptions.txt`, written by the agent itself, so they are there even if
  the process dies before the sniffer hears of it. They are passed on to SIC Laser PC unchanged.
- `--hooks none` connects and looks only; `--hooks ports` hooks only the port reads and writes.
  `test-1-connect-only.cmd` and `test-2-ports-only.cmd` in the `sic-sniffer` folder run them; like
  `sniff-from-start.cmd` they keep their window open if the sniffer was killed.

What to collect on site is in LIESMICH.txt: the log, the exceptions file, Windows Security's
protection history, the Application event log entry, and the two test runs. Note that on Windows
Frida writes its hooks without pausing the program's other threads (checked in frida-gum's source), so
a hook placed while a thread is just running that function's first bytes can crash it; `--hooks ports`
keeps the number of hooked functions small.

Fixed in 0.7.4: `sniff-from-start.cmd` could start a second SIC Laser PC next to the running one, which
takes the board from it. Its check did not see the running one when that ran as administrator and the
sniffer did not: Windows does not let a normal program read an administrator's program's modules, and
Frida's process list leaves out every process it cannot open. The sniffer now takes the program names
from the Toolhelp process list, which has every process, so `--spawn` refuses and a plain
`sic-sniffer.exe` finds it (and, not elevated itself, says to run as administrator instead of waiting
for ever). Attached to a running SIC Laser PC, the sniffer also leaves `WriteFile`, `ReadFile` and
`CloseHandle` alone until the program opens a COM port: every thread calls them, the board's USB
traffic too, and a port opened before the sniffer attached cannot be followed anyway. A failed attach
detaches again, taking out any hook already placed.

Fixed in 0.7.3: on 64-bit Windows the (32-bit) sniffer's search by loaded DLL used the 32-bit
`tasklist`, whose `/m` hangs there; each of the three lookups ran into its 30 s time-out and the
search fell back to the program name. The 64-bit `tasklist` does not list a 32-bit program's 32-bit
DLLs either, so the sniffer now reads every process's modules itself (Toolhelp API). It sees all
32-bit programs, which is what SIC Laser PC is.
The agent hooks a laser DLL the moment it is loaded (Frida's module observer), not by checking once a
second. Options: `--seconds N` (stop by itself), `--all` (every export of the DLLs, not only I/O and
mark calls), `--module X.dll` (other DLLs). `--spawn` goes last: what follows it is the program and its
arguments. `py -3.8-32 packaging/ci_sniffer_test.py <dist> <fake dll dir>`
checks it against the stand-in DLL, attached and with `--spawn` (run it with a real `python.exe`,
not a venv's launcher). Frida is pinned to 17.15.5: later versions' Python bindings need
Python 3.9 (`list["Device"]` at import) although they claim 3.7. Frida's Windows 7 support is not
confirmed: if it does not start there, try an older Frida (`"frida<17"`).

## Licence

[PolyForm Noncommercial License 1.0.0](LICENSE.md): free to use, change and share for any
noncommercial purpose (personal use, hobby, research, education, charities, public bodies).
**Commercial use needs a separate licence**: ask via a GitHub issue or the contact on
[github.com/jeanole](https://github.com/jeanole).

Not covered: the EzCad2 SDK (`MarkEzd.dll` and its manuals) belongs to Beijing JCZ and is not
included; the program uses the copy that comes with the laser's own software. The bundled font
Barlow Semi Condensed is under the SIL Open Font License (`laserportal/backend/static/fonts/OFL.txt`).
