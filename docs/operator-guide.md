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

## Ausrichten

Liegt das Teil nicht genau in der Vorrichtung, im Feld **Ausrichten** (unter den Tasten):
Pfeile verschieben die Markierung, ⟲ ⟳ drehen sie (auch mit den Pfeiltasten und [ ]).
Das **Rotlicht** startet dabei von selbst und zeigt die neue Lage auf dem Teil.
**Schritt** wählt 0,1 / 0,5 / 1 / 5 mm bzw. Grad. **0** setzt zurück.
**Für Vorlage speichern** merkt sich die Ausrichtung: jedes weitere Teil dieser Vorlage
startet damit (eine Vorrichtung muss nur einmal ausgerichtet werden).
**Markieren** schaltet das Rotlicht ab und markiert an der gezeigten Stelle.
Die Ausrichtung steht bei jedem Versuch im Verlauf.

## Laserparameter für einen Durchgang

Markiert ein Teil zu schwach oder zu stark (anderes Material, andere Charge): nach **Laden**
**Laserparameter …** antippen. Je Stift lassen sich die Einstellungen ändern, für die der Admin
in der Vorlage einen Bereich hinterlegt hat (Leistung, Geschwindigkeit, Frequenz, Durchläufe),
mit − / + oder eintippen, dann **Übernehmen**. Das Rotlicht geht dabei aus. Ein gelber Hinweis
im Ablauf zeigt die geänderten Werte. Sie gelten nur für diesen Durchgang: beim nächsten Laden
gelten wieder die Werte der Vorlage, **Vorlage-Werte** setzt sie sofort zurück. Jeder Versuch
im Verlauf nennt die benutzten Werte. Die Taste fehlt, wenn die Vorlage keine Bereiche hat oder
die Stiftänderung an diesem Laser ausgeschaltet ist.

## Rotlicht genauer, ein Objekt allein, Stifte aus

Unter **Rotlicht** wählt **Rotlicht zeigt** den **Rahmen** um alles oder die **Konturen** selbst,
**Objekt** ein einzelnes Objekt der Vorlage (oder alle). Läuft das Rotlicht, wechselt es sofort.
Ist ein Objekt gewählt, lasert **Nur dieses Objekt lasern** nur dieses (z. B. ein Feld, das zu
schwach kam). Der Auftrag bleibt geladen und gilt danach nicht als gelasert; der Verlauf nennt
das Objekt. **Stifte ausschalten …** lässt für diesen Durchgang alle Objekte eines Stifts weg
(z. B. ein Logo, das schon auf dem Teil ist); ein gelber Hinweis zeigt es, der Verlauf auch.

## Mehrere Schilder in einem Durchgang

1. **Warteschlange:** oben die **Vorlage** wählen, die gewünschten Zeilen ankreuzen
   (oder alle mit dem Kästchen im Tabellenkopf).
2. **Ausgewählte markieren.** Die Schilder werden nebeneinander angeordnet; passen nicht alle
   ins Feld, entstehen mehrere Durchgänge.
3. Schilder so in die Vorrichtung legen, wie die Vorschau sie zeigt (Platz 1 oben links).
4. **Rotlicht an** fährt jeden Platz nacheinander ab. Dann **Markieren**.
5. Danach öffnet sich der **nächste Durchgang** von selbst. **STOPP** beendet den Durchgang:
   noch nicht markierte Schilder bleiben offen und werden beim nächsten **Laden** wieder angeboten.

## Aufträge erfassen

**Aufträge:** Auftragsnummer und Teiletyp eingeben, Anzahl Positionen wählen, Werte eintragen,
**Speichern** – oder eine CSV-Datei aus Excel **importieren**. Markierte Positionen verschwinden
aus der Warteschlange; unter „erledigte zeigen“ bleiben sie sichtbar.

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
| „Laserquelle nicht bereit" | Schlüsselschalter, Not-Aus und Aufwärmzeit der Laserquelle prüfen; Station → **Neu lesen**. |
| Feldgröße oder Strichstärke prüfen | Admin an der Maschine: Station → **Testbrand** (Linie, Punkt, Kreuze, Prüfmuster) auf Ausschuss, nachmessen. |

Nur der Browser an der Maschine kann markieren. Im Büro lassen sich Aufträge vorbereiten
und der **Verlauf** (mit CSV-Export) ansehen.

## Vorlagen (Admin)

**Hochladen:** Vorlagen → **Neue Vorlage hochladen**: Name, .ezd aus SIC Laser PC, **Hochladen**.
Ist der Laser verbunden, liest das Portal die Textobjekte sofort, sonst beim nächsten **Verbinden**.

- **Textobjekte ohne Namen** bekommen dabei Namen (**T1**, **T2**, … – schon benutzte Namen werden
  übersprungen), damit sie gefüllt werden können. Die .ezd dieser Version wird mit den Namen
  gespeichert; eine Meldung und Schritt 1 nennen die vergebenen Namen. Andere Objekte ohne Namen
  (Logos, Linien) bleiben unverändert. Gilt auch für **Felder neu lesen**. Die Datei wie
  hochgeladen bleibt daneben als `….ezd.orig` liegen. Wurde mit einer Version schon markiert,
  ändert **Felder neu lesen** ihre Datei nicht mehr: dann die .ezd als neue Version hochladen.
- **Hinweise zur Lage** (Schritt 3) erscheinen, wenn ein Objekt außerhalb des Linsenfelds liegt,
  das Layout größer als die Platte ist oder bei mehreren Platten je Durchgang die letzte Platte
  aus dem Feld fällt. Es sind nur Hinweise: aktivieren geht trotzdem. Die **Vorschau** zeigt die
  Objekte maßstäblich im Linsenfeld, gestrichelt die Platte(n).
- **Stifte (Laserparameter):** Leistung, Geschwindigkeit, Frequenz usw. stehen in der .ezd, gehören
  also zur Vorlagenversion. Die Karte **Stifte** zeigt die Stifte, die die Objekte benutzen, und
  hebt hervor, was sich gegenüber der vorigen Version geändert hat (steht auch in der
  Änderungshistorie). Ein in der .ezd **ausgeschalteter** Stift wird rot gemeldet: seine Objekte
  werden nicht markiert. Eingestellt werden Stifte weiter in SIC Laser PC.
- **Am Laser änderbar:** unter der Stifttabelle je Stift einen Bereich (von–bis) für Leistung,
  Geschwindigkeit, Frequenz (kHz) oder Durchläufe eintragen, **Bereiche speichern**. Leer = nicht
  änderbar. Neue Versionen übernehmen die Bereiche. Wirkt nur, wenn `laser.pen_adjust` in
  `sickshitserver.json` eingeschaltet ist (erst nach dem Stift-Schritt des Smoke-Tests).

**DXF übernehmen:** Vorlagen → **Aus DXF …** (oder in einer Vorlage **DXF hinzufügen**).

1. **Basisvorlage** wählen: eine vorhandene Version mit eingestellten Stiften und Textfeldern.
2. **.dxf-Datei** wählen. Das Portal liest sie sofort (ohne Laser) und zeigt Größe, Einheit,
   Hinweise und rechts die Vorschau: die Zeichnung orange im Linsenfeld, mit den Objekten der Vorlage.
3. **X / Y** (mm) und **Bezugspunkt** (welcher Punkt der Zeichnung dort liegt, z. B. Mitte),
   **Maßstab** (bei Zoll-Zeichnungen schlägt das Portal 25,4 vor), **Stift** (die in der Vorlage
   benutzten Stifte stehen darunter) und **Schraffieren** einstellen. **Prüfen** zeigt das Ergebnis.
4. Hinweise lesen: **Texte** in der DXF lässt EzCad oft weg (im CAD-Programm in Kurven
   umwandeln), ebenso Bemaßungen, Füllungen, Bilder und manche **Splines**.
5. **Neue Vorlagenversion erzeugen** (Laser verbunden und bereit; ein geladener Auftrag bleibt
   geladen). Ohne Namen bei **Als Vorlage** wird es die nächste Version der Basisvorlage, mit
   deren Feldzuordnung, Plattengröße und Ausrichtung. Die DXF bleibt neben der .ezd liegen.
6. Die neue Version ist **nicht aktiv**: Vorschau prüfen, Rotlicht/Probemarkierung, dann aktivieren.

---

# SickShitServer – operator quick guide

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

## Aligning

If the part does not sit exactly in the jig, use the **Align** panel below the buttons: arrows
move the mark, ⟲ ⟳ rotate it (also the arrow keys and [ ]). The **red light** starts by
itself and shows the new position on the part. **Step** chooses 0.1 / 0.5 / 1 / 5 mm or degrees;
**0** resets. **Save for template** keeps the alignment: every further part of this template
starts with it (a jig needs aligning only once). **Mark** switches the red light off and marks
where it showed. History lists the alignment of every attempt.

**Laser settings for one run.** If a part marks too faint or too strong (another material or
batch): after **Load**, tap **Laser settings …**. Per pen you can change the settings the admin
gave a range for in the template (power, speed, frequency, loops), with − / + or by typing, then
**Apply**. The red light switches off. A yellow note in the steps shows the changed values. They
apply to this run only: the next load has the template's values again, and **Template values**
resets them at once. Every attempt in history lists the values used. The button is missing when
the template has no ranges or pen changes are switched off for this laser.

**Red light, one object, pens off.** Under **Red light**, **Red light shows** chooses the
**Frame** around everything or the **Shapes** themselves, **Object** a single object of the
template (or all). While the red light runs it switches at once. With an object chosen, **Mark
this object only** marks just that one (e.g. a field that came out too faint). The job stays
loaded and does not count as marked; history names the object. **Switch pens off …** leaves out
every object of a pen for this run (e.g. a logo already on the part); a yellow note shows it,
and so does history.

## Several plates in one run

1. **Queue:** choose the **template** at the top, tick the rows (or all, in the table header).
2. **Mark selected.** The plates are laid out side by side; if they do not all fit, there are
   several runs.
3. Place the plates in the jig as the preview shows (place 1 top left).
4. **Red light on** traces each place in turn. Then **Mark**.
5. The **next run** opens by itself. **STOP** ends the run: unmarked plates stay open and are
   offered again on the next **Load**.

## Entering orders

**Orders:** type the order number and part type, choose the number of positions, fill in the
values, **Save** – or **import** a CSV file from Excel. Marked positions leave the queue;
"show done" still lists them.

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
| "Laser source not ready" | Check the laser source's key switch, emergency stop and warm-up; Station → **Read again**. |
| Check the field size or line width | Admin at the machine: Station → **Test burn** (line, point, crosses, check pattern) on scrap, then measure. |

Only the browser at the machine can mark. Office PCs can prepare jobs and read **History**
(with CSV export).

## Templates (admin)

**Upload:** Templates → **Upload a new template**: name, .ezd from SIC Laser PC, **Upload**. With
the laser connected the portal reads the text objects at once, otherwise on the next **Connect**.

- **Text objects without a name** are given names (**T1**, **T2**, … – names in use are skipped)
  so they can be filled. This version's .ezd is saved with the names; a message and step 1 list
  them. Other unnamed objects (logos, lines) stay as they are. **Read fields again** does the same.
  The file as uploaded stays next to it as `….ezd.orig`. Once parts have been marked with a version,
  **Read fields again** no longer changes its file: upload the .ezd again as a new version instead.
- **Layout notes** (step 3) appear when an object lies outside the lens field, the layout is larger
  than the plate, or with several plates per run the last plate leaves the field. They are notes
  only: activating still works. The **preview** draws the objects to scale in the lens field, the
  plate(s) dashed.
- **Pens (laser settings):** power, speed, frequency and so on are stored in the .ezd, so they belong
  to the template version. The **Pens** card shows the pens the objects use and highlights what
  changed since the previous version (also in the change log). A pen **switched off** in the .ezd
  is reported in red: its objects are not marked. Pens are still set in SIC Laser PC.
- **Changeable at the laser:** below the pen table, enter a range (from–to) per pen for power,
  speed, frequency (kHz) or loops, **Save ranges**. Empty = not changeable. New versions keep the
  ranges. Works only when `laser.pen_adjust` is switched on in `sickshitserver.json` (only after the
  smoke test's pen step).

**Take a DXF:** Templates → **From DXF …** (or **Add DXF** in a template).

1. Choose the **base template**: an existing version with its tuned pens and text fields.
2. Choose the **.dxf file**. The portal reads it at once (no laser needed) and shows its size,
   units, notes and, on the right, the preview: the drawing in orange in the lens field, with the
   template's objects.
3. Set **X / Y** (mm) and the **reference point** (which point of the drawing goes there, e.g.
   centre), the **scale** (the portal suggests 25.4 for inch drawings), the **pen** (the pens used
   in the template are listed below it) and **Hatch**. **Check** shows the result.
4. Read the notes: EzCad often drops **texts** in a DXF (convert them to curves in the CAD
   program), as well as dimensions, fills, images and some **splines**.
5. **Create new template version** (laser connected and ready; a loaded job stays loaded). With
   **As template** left empty it becomes the base template's next version, with its field mapping,
   plate size and alignment. The DXF is kept next to the .ezd.
6. The new version is **not active**: check the preview, red light / a test mark, then activate.
