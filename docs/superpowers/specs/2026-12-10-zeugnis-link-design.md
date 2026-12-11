# "Zur Beschriftung senden": orders from the Zeugnis app by link

Status: planned, not built (2026-12-10). Plan: `docs/superpowers/plans/2026-12-10-zeugnis-link.md`.

## Intent

The Zeugnis database (certificates with Chargen) is another app, run by another team on a **public
server outside the company network**. Some Chargen have to be laser-marked. That app gets a button
**Zur Beschriftung senden** that hands the Charge(n) to the portal as an Auftrag, so nobody types
them again.

The button is only used **inside the company network** (where the portal at the laser PC is
reachable). So the user's browser carries the data: the button opens a window on the portal with
the order filled in; the user picks the Vorlage and saves. The other app builds **no API and no
fetch**, and the portal is not exposed to the internet.

## Decisions (made with the user)

| Question | Decision |
| --- | --- |
| Push from their server to the portal | No: their server is public, the portal internal only. |
| Portal polls their server | Not needed: the button only has to work internally. |
| How data travels | In the URL fragment of a link the button opens (`#/orders/new?d=...`). |
| Who puts it in the queue | A signed-in operator, in the portal's normal *Neuer Auftrag* dialog. A link only fills the dialog. |
| Feedback to the Zeugnis app (marked or not) | Not in this step. The Verlauf (history) export has every mark. |

## The link (the whole contract for the Zeugnis team)

```
http://<laser-pc>:8700/#/orders/new?d=<encodeURIComponent(JSON.stringify(payload))>
```

```js
const payload = {
  v: 1,                                // format version
  source: "zeugnis",                   // shown in the change log; letters, digits, - _ (max 32)
  order_no: "V26-0412",                // required
  part_type: "Blende DN100",           // optional: limits the Vorlage choice to this Bauteil's Vorlagen
  template: "tag_schild",              // optional: preselects the Vorlage
  laser_date: "2026-12-14",            // optional, YYYY-MM-DD
  positions: [                         // required, at least 1, at most 200
    { position: "10", values: { charge: "C4711-03", zeugnis: "ZG-88213" } },
    { values: { charge: "C4711-04", zeugnis: "ZG-88213" } }   // no position: next free number
  ]
};
window.open("http://laser-pc:8700/#/orders/new?d=" + encodeURIComponent(JSON.stringify(payload)), "sickshit");
```

- The fixed window name `sickshit` makes repeated clicks reuse one tab.
- Value keys are the **column names the Vorlagen read** (`charge`, `tag`, ...): Vorlagen screen in the
  portal, or the list in the doc for the Zeugnis team. Unknown keys are kept as extra columns (as
  *Spalte hinzufügen* does); missing required ones show red in the dialog and are typed in.
- All values are strings; numbers are accepted and turned into strings.
- A plain link (`<a href target="sickshit">`) works as well as `window.open`. Not a form POST: from
  their HTTPS page to `http://` that triggers a "not secure" browser warning.

## Behaviour in the portal

1. The window opens `#/orders/new?d=...`. Not signed in: the sign-in form; after sign-in the same
   address is routed (the router already keeps the hash), so the dialog opens.
2. Not an operator, or the source is not writable (company database): a clear message, nothing else.
3. Payload unreadable (bad JSON, wrong `v`, no `order_no`, no positions, too large): a message with
   the reason, no dialog.
4. Otherwise the Orders screen opens with the *Neuer Auftrag* dialog filled: Auftragsnummer, Bauteil,
   Vorlage (preselected if `template` names an active Vorlage allowed for the Bauteil; if the Bauteil
   has exactly one Vorlage, that one), laser date, and one grid row per position with its values.
   A banner in the dialog: "Aus Zeugnis-App übernommen – bitte prüfen und speichern".
5. If the Auftrag exists already: the dialog says so ("Positionen werden zum bestehenden Auftrag
   hinzugefügt"); an existing position number in the payload is **not** overwritten silently: that row
   is marked and gets the next free number unless the user changes it.
6. *Speichern* goes through the existing `POST /api/source/orders`, with `origin: "<source>"`: the
   change log row reads e.g. `create` ... note `via link: zeugnis`. Same validation, same queue entry,
   same rules as an order typed by hand.
7. After saving, the hash is set to `#/orders` (so reload or Back does not open the filled dialog
   again).

## Safety

- A link can only **fill a dialog**. Saving needs a signed-in operator and a click; no new endpoint
  accepts data without the session cookie, so a forged link (from any website) cannot queue anything.
- The fragment (after `#`) is never sent to a server: the Charge data is not in proxy or server logs.
  It is in the browser history of that PC, like any typed order.
- Values are shown with the existing escaping (`esc`) and checked by the existing back-end rules
  (max length, charset of the Vorlage) on save.
- Payload limits: 200 positions, 64 KB decoded, keys max 64 characters, values max 500.

## Not in scope

- Status back to the Zeugnis app. Later options, if wanted: they read the Verlauf CSV export, or the
  portal posts results out (it can reach the internet; see the updater).
- An API key / machine access to the portal.
- The company-database source (`sql:`): read-only, so the link shows "Aufträge kommen aus der
  Firmendatenbank" and does nothing.
