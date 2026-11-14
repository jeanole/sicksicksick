# Laser-Markierportal – Kurzanleitung für Bediener

Station: SIC XLbox, Nr. 92252. Das Portal läuft im Browser am Touchscreen der Maschine.
SIC Laser PC wird für das tägliche Markieren nicht mehr geöffnet.

**Sicherheit zuerst:** Tür, NOT-AUS und Laserfreigabe funktionieren wie bisher. Die Taste
**STOPP** im Portal ist eine Hilfe – im Notfall immer den **NOT-AUS** drücken.

## Ein Teil markieren

1. **Anmelden** mit eigenem Benutzer.
2. **Warteschlange:** Auftrag, Teiletyp oder TAG eingeben – oder den Auftrags-Barcode
   scannen. Die Zeile antippen.
3. **Werte prüfen.** Links stehen die Werte, die markiert werden, rechts die Vorschau.
   Rot markierte Werte sind ungültig: dann nicht markieren, sondern den Fehler melden.
4. Teil einlegen, **Tür schließen**, **Rotlicht an** – Lage prüfen – **Rotlicht aus**.
5. **Markieren.** Während des Markierens sind die anderen Tasten gesperrt.
6. Nach „Markiert." öffnet sich die **nächste Position** des Auftrags von selbst.

Oben rechts steht immer der Zustand: *Agent: Loaded / Marking / Idle / Error*, dazu *Tür zu / Tür offen*.

## Wenn etwas nicht stimmt

| Situation | Was tun |
| --- | --- |
| Markierung schlecht | Job öffnen → **Nachmarkieren** → Grund eingeben. Beide Versuche bleiben im Verlauf. |
| „bereits markiert" | Das Teil wurde schon markiert. Nur mit Grund nachmarkieren. |
| Abbruch nötig | **STOPP**. Das Teil gilt als fehlgeschlagen. |
| „Der letzte Versuch hat kein Ergebnis" | Nach Absturz oder Stromausfall: Teil ansehen, dann **Teil ist markiert** oder **Teil ist nicht markiert** antippen. |
| *Agent: Error* | Meister/Admin rufen. Admin: Station → **Zurücksetzen** → **Verbinden**. |
| „Tür offen" beim Markieren | Tür schließen, erneut **Markieren**. |
| Wert fehlt in der Datenbank | **Manuelle Eingabe** (Warteschlange): Vorlage wählen, Werte eintippen, **Auftrag anlegen**. Wird im Verlauf als manuell geführt. |
| Quelldatenbank nicht erreichbar | Weiter mit **Manuelle Eingabe**. |
| Auftrag soll nicht markiert werden | **Auftrag abbrechen**. |
| Layout in SIC Laser PC ändern | Admin: Station → **Freigeben**, dann SIC Laser PC öffnen. Danach SIC Laser PC schließen und **Verbinden**. |

Nur der Browser an der Maschine kann markieren. Im Büro lassen sich Aufträge vorbereiten
und der **Verlauf** (mit CSV-Export) ansehen.

---

# Laser marking portal – operator quick guide

**Safety first:** door, emergency stop and laser enable work as before. **STOP** in the portal
is a convenience – in an emergency always press the **emergency stop**.

## Marking a part

1. **Sign in** with your own user.
2. **Queue:** type the order, part type or TAG – or scan the order barcode. Tap the row.
3. **Check the values** (left) and the preview (right). Values shown in red are invalid:
   do not mark, report it.
4. Load the part, **close the door**, **Red light on** – check the position – **Red light off**.
5. **Mark.** Other buttons are locked while the laser fires.
6. After "Marked." the **next item** of the order opens by itself.

## When something is wrong

| Situation | What to do |
| --- | --- |
| Bad mark | Open the job → **Re-mark** → enter a reason. Both attempts stay in History. |
| "already marked" | The part was marked before. Re-mark only with a reason. |
| Must abort | **STOP**. The part counts as failed. |
| "The last attempt has no result" | After a crash or power loss: look at the part, then tap **Part is marked** or **Part is not marked**. |
| *Agent: Error* | Call the supervisor/admin. Admin: Station → **Reset** → **Connect**. |
| "Door open" when marking | Close the door, press **Mark** again. |
| Value missing from the database | **Manual entry** (Queue): choose the template, type the values, **Create job**. Logged as manual. |
| Source database unreachable | Carry on with **Manual entry**. |
| Job must not be marked | **Cancel job**. |
| Change a layout in SIC Laser PC | Admin: Station → **Release**, then open SIC Laser PC. Afterwards close it and **Connect**. |

Only the browser at the machine can mark. Office PCs can prepare jobs and read **History**
(with CSV export).
