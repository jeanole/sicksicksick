# Queue planning board – Implementation Plan

> **For agentic workers:** two tracks run in parallel (backend, frontend) against the contract below.
> Steps use checkbox (`- [ ]`) syntax. Do not commit; the lead integrates and commits.

**Goal:** Orders carry a template and a laser date; the Warteschlange becomes a nested, drag-and-drop
planning board grouped by template and run; every change is written to an append-only change log.

**Architecture:** Planning data lives in new portal tables (`order_plan`, `queue_item`) keyed by the source
`ref`, so it works for local and company-database items. A new `backend/plan.py` computes the nested view;
`backend/changelog.py` writes and reads the log. The browser UI (`static/app.js`) renders the board and calls
`/api/plan/*`.

**Tech Stack:** Python 3.8 (32-bit) + FastAPI + SQLite; plain JS/CSS, no build step, no CDN (offline).

**Spec:** `docs/superpowers/specs/2026-11-27-queue-planning-design.md` – read it first.

## Global Constraints

- Python 3.8 syntax (no `match`, no `X | Y` types, `from __future__ import annotations` is fine).
- New tables in `SCHEMA`, new columns via `MIGRATIONS` (`backend/db.py`); existing databases must upgrade on start-up.
- `change_log` is append-only, enforced by `BEFORE UPDATE`/`BEFORE DELETE` triggers like `mark_log`.
- Every write endpoint writes its change-log rows **in the same transaction** as the change.
- UI strings in both languages (`de` and `en` tables at the top of `app.js`); touch must work.
- Offline: no external scripts, fonts or libraries.
- Windows editing: use the Edit/Write tools, keep LF line endings, never Python text-mode rewrites.
- Tests: `build\venvtest32\Scripts\python -m pytest -q -p no:cacheprovider` with `PYTHONPATH` = repo root
  and `FAKE_EZCAD_DIR=build\fake\cdecl`, `FAKE_EZCAD_DIR_STDCALL=build\fake\stdcall`. All 143 existing tests must keep passing.
- `app.js` has an uncommitted fix in `viewOrders` (position numbering, `data-edited`); keep its behaviour.

## API contract (both tracks rely on it exactly)

Item object (`PlanItem`):
```
{ "ref": "V26-1234/001", "order_no": "V26-1234", "position": "001", "part_type": "TAG" | "",
  "values": {col: str}, "source": "local" | "sql",
  "template_name": str | null,          // effective template (spec: "Effective template")
  "order_template_name": str | null, "item_template_name": str | null, "once_template_name": str | null,
  "hand_rank": float | null, "by_hand": bool,
  "laser_date": "YYYY-MM-DD" | null, "due": "overdue" | "today" | null,
  "job_id": int | null, "job_status": str | null }
```

- `GET /api/plan?q=` → `{ "source_ok": bool, "error": str|null,
  "groups": [ { "template_name": str|null, "template_id": int|null, "version": int|null,
  "capacity": int, "layout_error": str|null,
  "runs": [ { "index": int, "items": [PlanItem, …] } ] } ] }`
  Groups sorted by their first item's sort key; group with `template_name: null` = "Ohne Vorlage", last.
  Items not marked (`job_status != "Marked"`) and source item open. `q` filters items (order, ref, part, values).
- `POST /api/plan/move` body `{ "refs": [str], "template_name": str|null, "before_ref": str|null,
  "after_ref": str|null, "run_index": int|null, "scope": "order"|"once"|null, "values": {ref: {col: str}} }`
  → the same body as `GET /api/plan`.
  - `template_name` = target group. If it differs from an item's effective template and `scope` is null →
    **409** `{"error": "scope_required", "missing": {ref: [col, …]}}` (missing = columns the target template
    needs that the item lacks). With `scope` and missing values not supplied → 409 `{"error": "values_required", "missing": …}`.
    Company-database item needing values → 409 `{"error": "values_not_editable", "refs": [...]}`.
  - Place: exactly one of `before_ref`, `after_ref`, `run_index` (run_index = after the last item of that run;
    `run_index == len(runs)` = end of group). Moved refs keep their given order, consecutive.
  - Placing relative to an item that is not `by_hand`: every item from the top of the target group down to
    and including that item first gets a `hand_rank` in its current order (becomes by hand).
- `POST /api/plan/reset` `{refs}` → plan. `POST /api/plan/add` `{refs}` → plan. `POST /api/plan/remove` `{refs}` → plan.
- `POST /api/source/orders` body adds `template_name` (required, active template name), `laser_date` (optional),
  `part_type` optional (may be ""). Saves items, upserts `order_plan`, adds items to the queue.
- `PUT /api/orders/{order_no}/plan` `{ "laser_date"?: str|null, "template_name"?: str|null, "part_type"?: str }` → `{ok}`.
- `GET /api/source/items` items gain `laser_date`, `template_name` (order's).
- `GET /api/template-columns?name=` → `{ "columns": [str] }` (columns the active version's mapping reads; dates excluded).
- `GET /api/parts` → `[ { "part_type": str, "templates": [str] } ]`.
- `PUT /api/part-types/{part_type}` `{template_name}` now **adds** a pair; `DELETE /api/part-types/{part_type}?template_name=` removes it.
  `GET /api/templates` keeps `part_types: [{part_type, template_name}]` (one row per pair).
- `GET /api/changes?date_from=&date_to=&user=&subject=` (epoch seconds; subject = prefix match) →
  `[ { "id", "ts", "username", "area", "subject", "field", "old_value", "new_value", "note" } ]` newest first;
  `GET /api/changes.csv` same filter.

Permissions: plan reads = any user; plan writes = operator or admin (not station-only); part-type and template
writes stay admin.

## Review Focus

1. Upgrading an existing database (old one-key `part_template`, open local items) loses nothing and logs the migration.
2. Two people moving items at the same time: a move referring to a ref that left the queue → 409 `{"error":"stale"}`, UI reloads.
3. A template without plate size: its group has `capacity` 1 and `layout_error` set; nothing crashes.
4. Cancelling a job or marking it clears `once_template_name` (logged as user `system`).
5. Change log: one entry per drop, not per item step; passwords never in the log.

---

### Task B1 (backend): schema, migration, change log

**Files:** Modify `laserportal/backend/db.py`; Create `laserportal/backend/changelog.py`; Test `tests/test_changelog.py`

**Interfaces – Produces:** `log_change(conn, username: str, area: str, subject: str, field: str, old, new, note: str = None) -> None`
(old/new stored as text, JSON for dicts/lists, `None` as NULL); `query_changes(conn, date_from=None, date_to=None,
user=None, subject=None, limit=2000) -> List[Dict]`; `changes_csv(rows) -> str`.

- [ ] Tests: `test_change_log_rejects_update_and_delete`, `test_part_template_migrates_to_pairs` (old db with
  `part_template(part_type PRIMARY KEY, template_name)` → pairs kept, one change-log row by `system`),
  `test_query_changes_filters_by_user_date_subject_prefix`.
- [ ] Implement tables from the spec (`order_plan`, `queue_item`, `change_log` + triggers, `part_template` pairs).
- [ ] Run tests; pass.

### Task B2 (backend): plan logic

**Files:** Create `laserportal/backend/plan.py`; Modify `laserportal/backend/service.py`; Test `tests/test_plan.py`

**Interfaces – Produces:** `Portal.plan(q: str = "") -> Dict`, `Portal.plan_move(body: Dict, user: Dict) -> Dict`,
`Portal.plan_reset(refs, user)`, `Portal.plan_add(refs, user)`, `Portal.plan_remove(refs, user)`,
`Portal.set_order_plan(order_no, changes: Dict, user)`, `Portal.template_columns(name) -> List[str]`, `Portal.parts() -> List[Dict]`.

- [ ] Tests (mock agent, local source): `test_effective_template_order_then_item_then_once`,
  `test_sort_hand_first_then_date_then_order_position`, `test_runs_cut_by_capacity`,
  `test_move_between_items_sets_midpoint_rank`, `test_move_relative_to_unranked_ranks_items_above`,
  `test_move_to_other_template_needs_scope` (409 scope_required with missing cols),
  `test_move_once_then_cancel_returns_to_order_template`, `test_values_required_and_saved_and_logged`,
  `test_marked_items_leave_plan`, `test_stale_ref_409`, `test_template_without_plate_size_capacity_1`,
  `test_each_drop_is_one_change_log_entry`, `test_upgrade_puts_open_local_items_in_queue_once`.
- [ ] Implement; `create_batches` / `job_from_source` unchanged in signature; jobs use the effective template;
  cancel/mark clears `once_template_name`.
- [ ] Run all tests; pass.

### Task B3 (backend): API + log every existing write

**Files:** Modify `laserportal/backend/app.py`, `service.py`, `source.py`; Test `tests/test_changes_api.py`

- [ ] Endpoints of the contract. Extend `POST /api/source/orders`, `GET /api/source/items`.
- [ ] Change-log rows for: order create/edit/close/reopen/delete/import (summary + per item), laser date,
  template, part; template upload/new version/activate/fields/layout/align/part pair add+remove; users
  (create, role, active, password reset without the value); settings (`PUT /api/settings`, one row per changed key).
- [ ] Tests: one per area asserting the rows (`area`, `subject`, `field`, `old_value`, `new_value`, `username`).
- [ ] Full test run; pass.

### Task F1 (frontend): order form, order list, parts

**Files:** Modify `laserportal/backend/static/app.js`, `style.css`

- [ ] Neuer Auftrag: Auftragsnr. · Teil (optional, from `/api/parts`) · Vorlage (active templates; filtered to the
  part's templates when a part is chosen; preselect if one) · Laserdatum (`<input type=date>`) · Positionen /
  erste Pos. / Schritt · grid columns from `/api/template-columns?name=` ("Spalte hinzufügen" stays). Save sends the
  contract body; template required (toast if missing).
- [ ] Order list shows Laserdatum and Vorlage; both editable inline per order via `PUT /api/orders/{no}/plan`.
- [ ] Template editor step 4: a template's parts as removable chips + add field (pairs API).

### Task F2 (frontend): nested Warteschlange

**Files:** Modify `app.js`, `style.css`

- [ ] `viewQueue` renders `GET /api/plan`: group header (name vN, item count, runs, capacity, layout_error) →
  run divider ("Lauf n · k/capacity Platten" + [Laden] for station operators: `POST /api/batches` with that run's
  refs and the group's `template_id`) → order rows (collapsible, "x von y Pos." when the order's items in this
  group are split across runs, date chip red/yellow, "von Hand" marker) → position rows (values, ▲▼, checkbox).
- [ ] Drag and drop with pointer events (mouse + touch, no library): drag a position, an order row (all its
  items in that run), or all ticked items; drop indicator between rows, on run dividers, on group headers.
  Drop calls `/api/plan/move`; on 409 `scope_required`/`values_required` show the dialog
  (*Nur für diese Markierung* / *Für den Auftrag speichern* / *Abbrechen*, plus inputs for missing columns) and
  resend; `values_not_editable` → toast; `stale` → toast + reload. ▲▼ = move before previous / after next.
- [ ] Item menu: "Reihenfolge zurücksetzen", "Aus Warteschlange entfernen" (confirm). Search box filters; a
  company-database hit not in the queue shows "In Warteschlange" (`/api/plan/add`).
- [ ] Single click on a position still opens a job (`/api/jobs/from-source` with the item's effective template).

### Task F3 (frontend): Verlauf → Änderungen

**Files:** Modify `app.js`

- [ ] Tabs "Markierungen" | "Änderungen" on Verlauf; Änderungen table with filters von/bis/Benutzer/Auftrag and
  CSV export link; the job/order view shows that order's changes (subject prefix).

### Task L (lead): integrate, test data, verify

- [ ] Run all tests; fix integration issues.
- [ ] Trial install: two templates via the API with the mock driver –
  `tag_schild` (objects `TAG`="{tag}", `DN`="DN{dn} PN{pn}", plate 40×20 mm, gap 5) and
  `typenschild` (objects `AUFTRAG`="{order_no}-{position}", `MAT`="{material}", `DN`="DN{dn}", plate 80×30 mm, gap 5);
  parts `Flansch` → both, `TAG` → tag_schild; a few orders with laser dates (one overdue, one today).
- [ ] Rebuild exe, update trial install, click through in the browser.
