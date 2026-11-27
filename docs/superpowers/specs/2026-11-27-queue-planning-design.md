# Queue as a planning board: templates per order, laser date, grouped runs, change log

Status: draft for approval (2026-11-27)

## Intent

The Warteschlange is where the operator **plans laser work**: which items go onto the laser together
(fewer laser runs) and in which order (priority). Today it is a flat list of order positions; the
template comes from the part type (one template per part type), and "Ausgewählte markieren" always
needs a template picked by hand at the top.

What the user wants instead, in their words: for each Auftrag you choose a part and a template, or
directly a template, fill all fields the template needs, and always an Auftragsnummer. One template can
serve several parts, one part can use several templates. The queue holds all orders grouped in a
nested view, so you see immediately which Aufträge are grouped together and can adjust it. Order is
set by hand; where not set by hand, by a laser date per Auftrag. Drag and drop for ordering and for
grouping. **The logs must contain all changes, by date and user.**

## Goals

1. Order creation (Aufträge screen): Auftragsnummer (always), optional part, template (filtered by the
   part if one is chosen), optional laser date; the position grid asks exactly for the fields the
   chosen template needs.
2. Parts ↔ templates many-to-many.
3. A queue list in the portal database that holds, per item: its template, its hand-set place, and a
   one-off template change; per order: its laser date.
4. Nested queue view: template → run → order → positions, with drag and drop between runs and
   between templates, and ▲▼ for single steps.
5. Runs are built from the queue: "Laden" on a run loads exactly the items shown in it.
6. An append-only change log of every change in the portal, with date, user, old → new value; shown
   on Verlauf → Änderungen and per order.

## Non-goals

- No automatic optimisation of runs (the operator groups; the app only fills runs in queue order).
- No priority by customer or due date beyond the one laser date per order.
- The company database (`source: sql:…`) stays read-only; nothing is written back to it.
- No change to marking itself (agent, `mark_log`, batch marking, alignment).

## Anti-goals (would be a failure even if it works)

- A queue change that is not in the change log, or a log entry without user and time.
- Rearranging the queue silently changing the order data, or the other way round.
- Dragging on the touch screen at the laser being fiddly enough that operators stop using the queue.
- An item disappearing from the queue without being marked, closed or deleted by someone (logged).

## Constraints (from the project)

- One SQLite file; new columns through `MIGRATIONS` in `backend/db.py`, new tables in `SCHEMA`.
- A run (batch) has exactly one template; its capacity comes from the template's plate size and the
  laser field (`Portal._layout`). A template without plate size has no layout: such a group shows each
  item as its own run of one plate (capacity 1) and says that the plate size is missing.
- Jobs are per template (`job.template_id`); `job_from_source` reuses an open job of the same
  template. Changing an item's template therefore means a new job, the old open job is cancelled.
- The company database has `ref, order_no, position, part_type` and value columns, no template, no date.
- Browser UI is plain JS in `backend/static/app.js`, German and English strings; must work with touch.
- Station-only rules (`station_operator`) stay: office PCs may plan, only the station loads and marks.

## Approaches considered

**A. Store template and priority on the order items** (`source_item`). Least code, but works only for
orders entered in the portal: the company database is read-only, so its items could never carry a
template, a date or a place.

**B. A separate queue list in the portal database (chosen).** Planning data lives in portal tables keyed
by the source reference, the same for local orders and, later, for company-database items. Saving a
local order puts its items in the queue; a company-database item enters it by search/scan → "In
Warteschlange". Rearranging never touches order data. Somewhat more code than A.

Dropped: hiding template/priority inside the item's value columns (clashes with the real fields).

The user chose B (conversation 2026-11-27).

## Decided with the user

- **Template per order**, by template **name** (the active version is used at load time).
  Every position of an order gets the order's template; positions can be changed individually in the queue.
- **Part is optional.** With a part, the template list shows that part's templates (preselect if only
  one); without a part, all active templates.
- **Changing a template in the queue asks every time** (dialog):
  *Nur für diese Markierung* / *Für den Auftrag speichern* / *Abbrechen*.
  - Für den Auftrag speichern: the item's template changes for good; it moves to that group.
  - Nur für diese Markierung: the item moves to that group for its next marking only; once that
    marking is done (or the run is cancelled, or the override is removed) it is back on the order's
    template. A re-mark later uses the order's template.
  - If the new template needs a value the item does not have, the dialog asks for it (and saves it on
    the item, logged). Company-database items cannot be given new values: the dialog says so and the
    change is refused.
- **Ordering:** by hand first; everything not placed by hand by laser date (earliest first, then order
  number, then position); no date last. Overdue dates red, today yellow.
  "Reihenfolge zurücksetzen" returns an item to date order.
- **Laser date** per order, set when creating, editable on the Aufträge screen.
- **Drag and drop** for ordering and grouping: across a run divider = into that run; into another
  template group = template change (with the dialog). Ticked items drag together; dragging an order row
  drags all its positions in that group. ▲▼ buttons stay for touch.
- **Nested view:** template group → runs (with fill level, e.g. 6/6) → orders (collapsible; split
  orders shown as "1 von 2 Pos.") → positions. Marked items leave the queue; an order with all positions
  marked disappears.
- **Change log covers everything** (see below), viewable with filter by date, user and order, CSV export.

## Design

### Data (portal database)

```
part_template            -- becomes many-to-many
    part_type TEXT, template_name TEXT, PRIMARY KEY (part_type, template_name)

order_plan               -- one row per order in the queue
    order_no TEXT PRIMARY KEY, laser_date TEXT NULL (YYYY-MM-DD), template_name TEXT NULL,
    part_type TEXT NULL, created_at, created_by, updated_at

queue_item               -- one row per position in the queue
    ref TEXT PRIMARY KEY, order_no TEXT NOT NULL,
    template_name TEXT NULL,          -- NULL = the order's template
    once_template_name TEXT NULL,     -- "nur für diese Markierung"
    hand_rank REAL NULL,              -- set by hand; NULL = by laser date
    added_at, added_by

change_log               -- append-only (triggers like mark_log)
    id, ts REAL, username TEXT, area TEXT, subject TEXT, field TEXT,
    old_value TEXT, new_value TEXT, note TEXT, app_version TEXT
```

- Migration of `part_template`: the old single-key table is copied into the new two-key table on start-up
  (rename old → copy → drop), logged as one change-log entry by user `system`.
- Local orders: `source_item.part_type` becomes optional (stored as `''` when no part); the template
  lives in `order_plan.template_name`, not in `source_item`.
- Existing open local items when upgrading: put into the queue once, template from the part type if it
  has exactly one template, else NULL (shown in a group "Ohne Vorlage" until someone assigns one).
- `hand_rank` is a real number so a drop between two items takes the midpoint (no renumbering);
  renumber a group only when gaps get too small.

### Effective template and order of an item

```
template = once_template_name or template_name or order_plan.template_name
           or (the part's only template, if exactly one) or none → group "Ohne Vorlage"
sort key in its group = (hand_rank is NULL, hand_rank, laser_date is NULL, laser_date, order_no, position)
```

Runs are cut from that order by the template's capacity. Groups are sorted by their first item's key.

### Screens

**Aufträge → Neuer Auftrag:** Auftragsnr. · Teil (optional, list of known parts) · Vorlage (filtered by
the part) · Laserdatum · Positionen / erste Pos. / Schritt · grid with exactly the template's columns
(`part_type_columns` generalised to "columns of a template"). "Spalte hinzufügen" stays for extra
values. Saving creates the items, the `order_plan` row and the queue items, logged. The order list gets
the laser date and template columns and inline editing of both (logged).

**Warteschlange:** the nested view above; search/scan filters it (and offers "In Warteschlange" for a
company-database hit not yet in it). "Laden" on a run creates the batch from exactly its items, in their
shown order (`create_batches(refs, template_id)` already does this when given one run's refs). A row
still opens a single job as today. "Manuelle Eingabe" stays.

**Templates → part types:** the existing step 4 lists several parts per template; a part can appear on
several templates.

**Verlauf → Änderungen:** table of `change_log`, filter by date range, user, order (subject prefix),
CSV export. The order view shows its changes and its markings together.

### What is logged (`change_log.area`)

| area | changes |
| --- | --- |
| order | create, edit values, laser date, template, part, close/reopen, delete, CSV import (one summary entry + one per item) |
| queue | add, remove, move (one entry per drop: from group/run/place → to), template change (note: "nur diese Markierung" / "für den Auftrag"), reset order |
| template | upload/new version, activate, field mapping, layout, alignment saved, part assignment add/remove |
| user | create, role, active, password reset (value not logged) |
| setting | every changed key in `sickshitserver.json` through the Settings screen |

Marking stays in `mark_log`; the change log does not duplicate it.

### API (new or changed)

- `GET /api/plan` – the nested queue (groups, runs, orders, items, effective template, keys, overdue).
- `POST /api/plan/move` – `{refs, before_ref | after_ref | run_index, template?, scope: once|order, values?}`.
- `POST /api/plan/reset` – `{refs}`; `POST /api/plan/add` / `remove` – `{refs}`.
- `PUT /api/source/orders/{order_no}/plan` – laser date, template, part.
- `GET /api/changes?from&to&user&subject` and `/api/changes.csv`.
- `GET /api/templates/{id}/columns` (replaces part-type columns for the form).

Every write endpoint writes its change-log entries in the same transaction as the change.

## Left to the builder

- Drag-and-drop implementation (HTML5 drag events plus pointer events for touch, or a small vendored
  library; no build step and no CDN – the program runs offline).
- Exact German/English wording, styling of the nested view, collapse state memory.
- When to renumber `hand_rank`.
- Tests: migration of `part_template`; effective template and sort key; move/once/order dialog paths;
  every write endpoint leaves the expected `change_log` rows; `change_log` rejects update/delete;
  run cutting by capacity.

## My calls (not discussed; please check)

- Template stored by name; active version at load time.
- Group "Ohne Vorlage" for items without a resolvable template.
- An item whose "nur diese Markierung" run is cancelled goes back to the order's template.
- Company-database items cannot get new values in the template dialog.
- `part_type` becomes optional for local orders.
- Upgrading puts existing open local items into the queue once.
