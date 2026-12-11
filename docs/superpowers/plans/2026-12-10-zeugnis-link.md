# Orders by link from the Zeugnis app – Implementation Plan

> Status: **planned, not started**. Pick up when needed. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A link `http://<laser-pc>:8700/#/orders/new?d=<json>` opens the *Neuer Auftrag* dialog filled
in; an operator checks, picks the Vorlage and saves. The other app only builds that link.

**Spec:** `docs/superpowers/specs/2026-12-10-zeugnis-link-design.md` – read it first.

**Size:** small. Front-end mostly (`static/app.js`), one optional field on the back-end, tests, a one-page
doc for the Zeugnis team. One patch release.

## Global constraints

- Python 3.8 syntax; plain JS, no build step, no external scripts (offline).
- UI strings in both language tables at the top of `app.js` (`de`, `en`).
- No new endpoint that writes without the session cookie.
- `change_log` rows in the same transaction as the change (already so in `source_order`).
- All existing tests keep passing (`python -m pytest`).
- Bump `laserportal/__init__.py` `__version__`, add a `changelog.py` entry (what the user sees).

## Where things are (as of 0.8.11)

- Router: `static/app.js` `const route = run(async () => ...)` (~line 4836): `location.hash.split("/")`;
  `#/orders` → `viewOrders()`. Sign-in keeps the hash: `boot()` → `route()`.
- Orders screen + *Neuer Auftrag* dialog: `viewOrders()` (~line 2782); dialog `#orderDlg`, fields `#oNo`,
  `#oPart`, `#oTpl`, `#oDate`, grid `#oGrid`, extra columns `extraCols`, save `#oSave`.
- Back-end: `POST /api/source/orders` (`backend/app.py`, `OrderBody`) → `Portal.source_order()`
  (`backend/service.py` ~line 2380), which logs `log_change(conn, user, "order", order_no, "create" ...)`.
- Bauteil → Vorlagen: `GET /api/parts`; columns of a Vorlage: `GET /api/template-columns?name=`.

## Step 1 – back-end: remember where an order came from

- [ ] `OrderBody`: add `origin: Optional[str] = None`. Validate: `^[A-Za-z0-9_-]{1,32}$`, else 422.
- [ ] `Portal.source_order(..., origin=None)`: pass `note="via link: %s" % origin` to the `create` /
      `positions added` change-log row when given. Nothing else changes.
- [ ] Test (`tests/test_changes_api.py`): order saved with `origin="zeugnis"` → change-log row has the
      note; bad origin → 422; without origin → as before.

## Step 2 – front-end: read the link

- [ ] `parseOrderLink(hash)` in `app.js`: takes the part after `?` of `#/orders/new?...`, reads `d`,
      `decodeURIComponent` + `JSON.parse` in try/catch. Returns `{ok:true, payload}` or
      `{ok:false, why}`. Checks: `v === 1`; `order_no` non-empty string; `positions` array 1..200;
      decoded length ≤ 64 KB; each `values` an object, keys ≤ 64 chars, values string/number ≤ 500
      chars (numbers → strings); optional `part_type`, `template`, `laser_date` (YYYY-MM-DD) strings;
      `source` matches the origin pattern, else dropped.
- [ ] Router: `view === "orders"` → `viewOrders(arg)`; `arg` starting with `new` → after the screen is
      drawn, open the dialog with the payload. `#/orders/new` without `?d=` just opens an empty dialog.
- [ ] Nav highlighting (`applyChrome`, `h = location.hash.split("/")[1]`) already gives `orders`.

## Step 3 – front-end: fill the dialog

- [ ] Factor the "open dialog" part of `viewOrders` into `openNewOrder(prefill)` (the `#oNew` button calls
      it with nothing) so both ways use the same code.
- [ ] With a payload: set `#oNo`, `#oPart`, `#oDate`; Vorlage: `template` if it is active and (no Bauteil
      or allowed for the Bauteil), else the Bauteil's only Vorlage, else empty (user picks; required).
- [ ] Grid: one row per position; position numbers given are used, missing ones get the next free ones
      (same numbering as the *erste Pos./Schritt* fields). Value keys not among the Vorlage's columns
      → `extraCols`. Missing required columns show red (existing rendering).
- [ ] Existing order: `GET /api/source/items?q=<order_no>`; if the order exists show
      `t("linkAddsToOrder")`; a position number already taken is marked and renumbered to the next
      free one.
- [ ] Banner at the top of the dialog: `t("linkPrefilled")` with the `source` name.
- [ ] On save send `origin: payload.source`. After a successful save (and on Abbrechen) set
      `location.hash = "#/orders"` so reload/Back does not refill the dialog. Clear the pending
      dialog state the screen keeps between openings.
- [ ] Messages for: not an operator (route falls through to the queue today – show `t("linkNeedsOperator")`
      instead), read-only source (`t("readOnlySource")` exists), bad link (`t("linkBad")` + why).
- [ ] Strings (de/en): `linkPrefilled` "Aus %s übernommen – bitte prüfen und speichern" / "Taken over from
      %s – check and save"; `linkAddsToOrder` "Auftrag besteht schon: die Positionen werden hinzugefügt" /
      "Order exists: the positions are added"; `linkBad` "Link nicht lesbar" / "Link cannot be read";
      `linkNeedsOperator` "Aufträge anlegen dürfen nur Bediener" / "Only operators can create orders".

## Step 4 – tests

- [ ] Browser test in `tests/browser/` (Playwright, as the existing ones): demo portal, operator signed
      in, open `#/orders/new?d=...` → dialog filled (order no, Vorlage, two rows, values); save → items in
      `GET /api/source/items`, change log note `via link: zeugnis`, hash back to `#/orders`.
- [ ] Same link signed out → sign-in form → after sign-in the dialog is filled.
- [ ] Bad JSON / `v: 2` / 201 positions → message, no dialog.
- [ ] Existing order with position 10 → link with position 10 → row renumbered, nothing overwritten.
- [ ] Escaping: a value `<img src=x onerror=alert(1)>` is shown as text.

## Step 5 – doc for the Zeugnis team

- [ ] `docs/zeugnis-link.md` (German, one page): the link format and the JS snippet from the spec, the
      laser PC address, the list of Vorlagen and their columns (to fill in from the live portal:
      Vorlagen screen), what the user sees, limits, "only inside the company network".
- [ ] README: a short paragraph under *Orders and templates* pointing to it.

## Done when

- A link built as in the spec opens the filled dialog, saving puts the positions in the queue exactly
  like a hand-typed order, and the change log shows where it came from.
- `python -m pytest` passes; version and changelog bumped; the Zeugnis doc is ready to hand over.
