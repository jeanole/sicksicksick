# Laser-Markierportal – Kurzanleitung für Bediener

Station: SIC XLbox, Nr. 92252. Das Portal läuft im Browser am Touchscreen der Maschine.
SIC Laser PC wird für das tägliche Markieren nicht mehr geöffnet.

**Sicherheit zuerst:** Tür, NOT-AUS und Laserfreigabe funktionieren wie bisher. Die Taste
**STOPP** im Portal ist eine Hilfe – im Notfall immer den **NOT-AUS** drücken.

## Ein Teil markieren

1. **Anmelden** mit eigenem Benutzer.
2. **Warteschlange:** Auftrag, Teiletyp oder einen Wert eingeben und die Zeile antippen – oder
   den Auftrags-Barcode scannen: Der gescannte Auftrag öffnet sich mit seiner ersten Position.
   Passt der Text auf mehrere Aufträge, bleibt die Liste stehen: die richtige Zeile antippen.
3. **Werte prüfen.** Links stehen die Werte, die markiert werden, rechts die Vorschau.
   Die Vorschau zeigt das Schild so, wie die Vorlage es anlegt (Logos, fester Text), mit den Werten
   dieses Auftrags – schon vor dem Laden, ohne Laser.
   Rot markierte Werte sind ungültig: dann nicht markieren, sondern den Fehler melden.
   **Vorschau zoomen:** mit **+ / −**, Mausrad, zwei Fingern oder Doppeltippen; **Antippen** oder **⤢**
   zeigt sie groß im ganzen Fenster (dort genauso zoomen und ziehen, **Schließen** oder Esc).
4. Teil einlegen, **Tür schließen**, **Rotlicht an** – Lage prüfen – **Rotlicht aus**.
5. **Markieren.** Während des Markierens sind die anderen Tasten gesperrt.
6. Nach „Markiert." zeigt die Seite, dass die Position fertig ist. **Nächste Position →** öffnet die
   nächste offene Position des Auftrags, **Zur Liste** geht zurück zur Warteschlange.

Ist beim Öffnen einer Position schon etwas anderes geladen, an dem gearbeitet wurde (ein Lauf mit
mehreren Schildern, eine Ausrichtung, geänderte Laserparameter), fragt die Seite erst
**„Geladenen Auftrag ersetzen?"** – nur mit **Ersetzen** wird es vom Laser genommen.

Oben rechts steht immer der Zustand: *Agent: Loaded / Marking / Idle / Error*, dazu *Tür zu / Tür offen*.

## Ausrichten

Liegt das Teil nicht genau in der Vorrichtung, **Ausrichten** neben dem Rotlicht antippen:
Pfeile verschieben die Markierung, ⟲ ⟳ drehen sie (auch mit den Pfeiltasten und [ ]).
Das **Rotlicht** startet dabei von selbst und zeigt die neue Lage auf dem Teil.
**Schritt** wählt 0,1 / 0,5 / 1 / 5 mm bzw. Grad. **Zurücksetzen** geht auf 0 zurück.
**Für alle Teile dieser Vorlage speichern** merkt sich die Ausrichtung: jedes weitere Teil dieser Vorlage
startet damit (eine Vorrichtung muss nur einmal ausgerichtet werden).
**Markieren** schaltet das Rotlicht ab und markiert an der gezeigten Stelle.
Die Ausrichtung steht bei jedem Versuch im Verlauf.

**Mit Kamera** (wenn eine im Laserraum eingebaut und eingemessen ist): im Fenster *Ausrichten* zeigt
links das Livebild das Teil. **Automatisch ausrichten** sucht das Teil und schiebt und dreht das Layout
darauf; danach bleibt das Rotlicht an, im Bild ist das Teil grün umrandet, der Rahmen rot. Stimmt es,
**Fertig** und dann **Markieren**; sonst mit den Pfeilen nachstellen. **Nur messen** zeigt nur, wie weit
der Rahmen daneben liegt. Soll der Rahmen nicht mittig auf dem Teil sitzen: ein Teil von Hand
ausrichten, dann **Lage auf dem Teil merken** (gilt für die Vorlage). Die Kamera ändert nur die Lage, nicht
die Höhe. Geht bisher nur mit einem Teil je Lauf. Solange sie misst, sind
**Markieren** und **Laden** gesperrt; **STOPP** bricht die Messung ab, die Ausrichtung bleibt wie vorher.

**Schneller, ohne das Fenster:** Ist der Auftrag geladen, steht über *Markieren* das Bild **Platzierung auf
dem Teil**: das Layout mit seinen Werten (blau) dort, wo der Laser markiert. Grün gestrichelt ist, wo das Teil
dafür liegen müsste. Teil einlegen, **Automatisch ausrichten** neben dem Bild drücken, Hände aus dem Bild:
das Layout liegt auf dem Teil, darunter steht, wie genau. Geht es nicht, steht dort der Grund. Wird das Teil
danach bewegt, gilt die Messung nicht mehr. Nach dem Markieren macht die Kamera ein Foto; es steht beim
Auftrag unter *Versuche*.

**Teile, die keine Platte sind** (Rohre, Kondensatgefäße, runde Teile) lernt die Kamera einmal je
Teiletyp, im Fenster *Ausrichten* unter **Teil einlernen**: 1. Teil herausnehmen (die Vorrichtung bleibt
drin), **Leeres Feld aufnehmen**. 2. Teil einlegen, den Rahmen mit den Pfeilen genau hinlegen, **Teil
einlernen**. 3. **Prüfen**: das Teil so hinlegen, wie dort steht (verschieben, drehen, andersherum), **Ausrichten
und prüfen**, und sagen, ob die Markierung richtig sitzt. Bei **Nein**: Rahmen richtig hinlegen und neu einlernen.
Danach findet **Automatisch ausrichten** jedes Teil dieser Vorlage an seinem Umriss. Liegt
etwas anderes im Feld, sagt die Kamera das und verschiebt nichts. Ein Rohr sieht um 180° gedreht gleich
aus: das Teil ungefähr so einlegen wie beim Einlernen (höchstens 45° gedreht). Ein Teil, das nur auf eine
Art passt, darf beliebig gedreht liegen. Platten findet die Kamera ohne Einlernen an Breite und Höhe.
**Ein Teil, mehrere Vorlagen** (ab 0.8.34): Ein Teil wird einmal je **Teiletyp** eingelernt, nicht je
Vorlage. Für jede weitere Vorlage desselben Teiletyps: ihren Auftrag laden, das Teil einlegen (die Lage ist
egal), den Rotlicht-Rahmen von Hand richtig auf das Teil legen und **Lage auf dem Teil merken**. Das Teil muss
nicht neu eingelernt werden. Wird das Teil später neu eingelernt, behalten die anderen Vorlagen ihre Lage
darauf. **Teil erkennen** nennt den Teiletyp und seine Vorlagen. **Runde Teile mit Griff**
(Blenden, Steckscheiben): **Auf dem Griff einlernen** statt *Teil einlernen*, einmal für alle Größen; der Griff
darf in jede Richtung zeigen. Welches Teil liegt da? Sobald ein Teil
still liegt und das Rotlicht aus ist, zeigt das Bild es groß, grün umrandet, und darunter steht, welches es ist
(*Erkannt: …*), auch wenn es das Teil einer anderen Vorlage ist. Verschoben wird erst mit **Automatisch
ausrichten**. Das leere Feld muss dafür aufgenommen sein. **Teil erkennen** geht auch ohne Ausrichten.
Steht nach dem Ausrichten ein gelber Hinweis
**Achtung, nicht im Fokus**: Fokus einstellen, dann noch einmal **Automatisch ausrichten**.

*Kamera fest am Gehäuse* (der Normalfall): das leere Feld wird einmal aufgenommen und gilt für alle
Vorlagen ohne eigenes, solange die Vorrichtung dieselbe ist; auch Platten findet die Kamera daran.
Liegt ein Teil höher (auf einem Klotz, ein hoher Behälter), erscheint es größer; das Ausrichten gleicht
das aus. Wird die Kamera angestoßen (Teile, Tür), gleicht die Software das vor jeder Messung von selbst aus;
neu einmessen ist dafür nicht nötig. *Lage der Kamera prüfen* auf der Karte *Kamera* zeigt, um wie viel sie
verschoben ist. Ist auf dem Tisch zu wenig zu erkennen, zeigt es das Rotlicht: der rote Rahmen springt dann
beim Ausrichten kurz an einige Stellen im Feld.
*Kamera am Laserkopf*: **erst Fokus, dann ausrichten** (ihr Bild ändert sich, solange die Säule fährt),
das leere Feld je Vorlage in Fokushöhe aufnehmen.

**Kamera einmessen** (Admin, einmal; wieder, wenn die Kamera umgebaut wurde): kein Auftrag nötig. Ein
flaches Teil (Blech, Reststück, Karton) mittig in Fokushöhe einlegen. *Station → Kamera →
Einmessen*, Breite und Höhe des Teils eingeben, **Kreuze brennen und einmessen**. Ist die Tür
offen, wartet das Fenster: **START** am Bedienkasten schließt die Tür, dann brennt der Laser. Er brennt ein
Muster aus Kreuzen in diese Fläche, die Kamera findet sie im Bild. Je größer das Teil, desto genauer am
Rand des Felds. Klappt es nicht, steht dort warum; nochmal auf einer frischen Stelle (auf alten Kreuzen
fallen neue nicht auf). Danach das Teil herausnehmen. Vorher **Rotlicht zeigen**: das Rotlicht zeigt
die eingegebene Fläche, so sieht man, ob die Kreuze auf dem Teil landen. Liegt es daneben, das Teil
schieben oder die Größe ändern und noch einmal *Rotlicht zeigen*.

**Mit Ausdruck einmessen** (ab 0.8.35, ohne zu brennen; *Station → Kamera → Mit Ausdruck einmessen*): das
Messblatt drucken, **mit 100 %** (tatsächliche Größe, nicht „an Seite anpassen“). Mit dem Lineal
nachmessen: der lange Maßstab muss genau 100 mm haben, der kurze 50 mm. Das Blatt flach in Fokushöhe in
die Mitte legen, *Rotlicht zeigen* und das Blatt schieben, bis der rot gestrichelte Rahmen ungefähr
unter dem Rotlicht liegt (auf 1–2 mm kommt es nicht an). Tür zu, **Einmessen**. Ein zu
klein gedrucktes Blatt lehnt das Portal meist ab, sicher ist nur das Nachmessen. Das Rotlicht darf etwas
kleiner sein als der gedruckte Rahmen (das Portal zeigt, wie viel Prozent). Gemessen wird am Rotlicht, nicht am Strahl: sind die
beiden in den Laser-Einstellungen gegeneinander verschoben, sind gebrannte Kreuze genauer. Danach das
Blatt herausnehmen und das leere Feld aufnehmen.

**Fokus prüfen** (eigener Knopf auf der Karte *Kamera*, hat mit dem Ausrichten nichts zu tun): die
Kamera liest die beiden roten Fokuspunkte und zeigt groß an, wohin die Säule muss: **Kopf 2,4 mm ▲
hoch**, **▼ runter** oder **✔ Im Fokus**. Die Säule mit ihrem Schalter fahren und auf die Zahl
schauen; das Portal bewegt nichts. Bei fester Kamera steht oft nur **etwa 2,4 mm neben dem Fokus**:
ein Stück fahren, dann steht darunter **Richtige Richtung: weiter so fahren** oder **Falsche Richtung**. Das Rotlicht muss dabei aus sein (der Knopf **Rotlicht aus**
erscheint im Fenster). Steht dort „Fokus noch nicht eingelernt“: das macht ein Admin einmal mit einem
Endmaß (*Fokus einlernen* im selben Fenster).

## Laserparameter für einen Lauf

Markiert ein Teil zu schwach oder zu stark (anderes Material, andere Charge): nach **Laden**
unter **Mehr Optionen** (unter Stopp) **Laserparameter …** antippen. Je Stift lassen sich die Einstellungen ändern, für die der Admin
in der Vorlage einen Bereich hinterlegt hat (Leistung, Geschwindigkeit, Frequenz, Durchläufe),
mit − / + oder eintippen, dann **Übernehmen**. Das Rotlicht geht dabei aus. Ein gelber Hinweis
im Ablauf zeigt die geänderten Werte. Sie gelten nur für diesen Lauf (**Neu laden**
fragt deshalb vorher, ob sie verloren gehen dürfen): beim nächsten Laden
gelten wieder die Werte der Vorlage, **Vorlage-Werte** setzt sie sofort zurück. Jeder Versuch
im Verlauf nennt die benutzten Werte. Die Taste fehlt, wenn die Vorlage keine Bereiche hat oder
die Stiftänderung an diesem Laser ausgeschaltet ist.

## Rotlicht genauer, ein Objekt allein, Stifte aus

Unter **Mehr Optionen** (unter Stopp) wählt **Rotlicht zeigt** den **Rahmen** um alles oder die **Konturen** selbst,
**Objekt** ein einzelnes Objekt der Vorlage (oder alle). Läuft das Rotlicht, wechselt es sofort.
Ist ein Objekt gewählt, lasert **Nur dieses Objekt lasern** nur dieses (z. B. ein Feld, das zu
schwach kam). Der Auftrag bleibt geladen und gilt danach nicht als gelasert; der Verlauf nennt
das Objekt. **Stifte wählen …** lässt für diesen Lauf alle Objekte eines Stifts ohne Haken weg
(z. B. ein Logo, das schon auf dem Teil ist); ein gelber Hinweis zeigt es, der Verlauf auch.

## Mehrere Schilder in einem Lauf

1. **Warteschlange:** Die Positionen stehen nach Vorlage in **Läufen** (von oben nach unten = die
   Reihenfolge am Laser). Was zusammen markiert werden soll, gehört in denselben Lauf: eine Position
   oder einen Auftrag am ⠿ auf den Lauf ziehen.
2. Am Lauf **Laden** antippen. Die Schilder werden nebeneinander angeordnet; passen nicht alle
   ins Feld, entstehen mehrere Läufe (die Seite sagt, wie viele).
3. Schilder so in die Vorrichtung legen, wie die Vorschau sie zeigt (Platz 1 oben links).
   Die Vorschau zeigt jede Platte, wie die Vorlage sie anlegt, mit ihren eigenen Werten – schon vor dem Laden.
4. **Rotlicht an** fährt jeden Platz nacheinander ab. Dann **Markieren**.
5. Danach zeigt die Seite **Nächster Lauf →**, wenn es einen gibt. **STOPP** beendet den Lauf:
   noch nicht markierte Schilder bleiben offen und werden beim nächsten **Laden** wieder angeboten.
   Dasselbe gilt, wenn die Tür zwischen zwei Schildern aufgeht: das nächste wird nicht mehr markiert.

## Aufträge erfassen

**Aufträge:** Auftragsnummer und Teiletyp eingeben, Anzahl Positionen wählen, Werte eintragen,
**Speichern** – oder eine CSV-Datei aus Excel **importieren**. Markierte Positionen verschwinden
aus der Warteschlange; unter „erledigte zeigen“ bleiben sie sichtbar.

## Wenn etwas nicht stimmt

| Situation | Was tun |
| --- | --- |
| Markierung schlecht | Job öffnen → **Nachmarkieren** → Grund eingeben. Beide Versuche bleiben im Verlauf. |
| „bereits markiert" | Das Teil wurde schon markiert. Nur mit Grund nachmarkieren. |
| Abbruch nötig | **STOPP**. Das Teil steht dann als „nicht fertig markiert“; der Verlauf zeigt „gestoppt“, Platten, die der Laser nicht mehr erreicht hat, als „nicht gelasert“. |
| „Der letzte Versuch hat kein Ergebnis" | Nach Absturz oder Stromausfall: Teil ansehen, dann **Teil ist markiert** oder **Teil ist nicht markiert** antippen und die Rückfrage bestätigen. War nur ein Objekt dran, bleibt der Auftrag offen. |
| *Agent: Error* | Meister/Admin rufen. Admin: Station → **Zurücksetzen** → **Verbinden**. |
| „Tür offen" beim Markieren | Tür schließen, erneut **Markieren**. |
| „Die Maschine ist nicht bereit zum Markieren … Diese Eingänge müssen aus sein: …" | Die Vorlage wartet auf bestimmte Eingänge (wie in SIC Laser PC das Objekt „IO Input“). Tür schließen, STOP loslassen, kurz warten, erneut **Markieren** – oder START am Bedienkasten. Es wurde nichts markiert, der Auftrag bleibt geladen. Kommt die Meldung bei geschlossener Tür, Einrichter rufen (`laser.mark_input_condition`). |
| Versuch fehlgeschlagen: „Tür … geöffnet" oder „Laserquelle nicht bereit" | Tür oder Not-Aus haben den Laser während des Markierens abgeschaltet. Teil ansehen, Tür schließen bzw. Not-Aus zurücksetzen, laden und erneut markieren (mit Grund, falls schon etwas markiert ist). |
| „START gedrückt, aber nicht markiert: …" | Die START-Taste am Bedienkasten markiert den Auftrag, der auf dem Stationsbildschirm offen ist. Die Meldung nennt, was fehlt (kein Auftrag geladen, Auftrag nicht geöffnet, Tür offen, ein Fenster offen – z. B. Laserparameter oder eine Frage: erst schließen). |
| „Keine Verbindung zum Portal" (oben links, rote Lampe) | Das Programm läuft nicht oder das Netz ist weg. Die Seite versucht es von selbst weiter und zeigt den Zustand wieder, sobald das Portal antwortet. Sonst SickShitServer neu starten. |
| „SickShitServer läuft bereits auf diesem PC" | Das Programm wurde ein zweites Mal gestartet. Nichts tun: das erste läuft weiter, im Browser die angegebene Adresse öffnen. |
| „… gilt als Quittierung der Störung am Tastenkasten" | Nach einer Störung (Tür hängt, Not-Aus, Markieren abgebrochen oder gestoppt) quittiert der nächste Druck auf START die Störung am Bedienkasten und markiert nichts. START noch einmal drücken, oder **Markieren** am Bildschirm. |
| „Die Tür ist nach dem Markieren zu geblieben" | Wahlschalter auf Automatik, aber die Tür ging nicht wieder auf. Tür mit der Taste öffnen und den Einrichter rufen (Signal „Zyklus läuft", `laser.cycle_output_bit`). |
| Wert fehlt in der Datenbank | **Manuelle Eingabe** (Warteschlange): Vorlage wählen, Werte eintippen, **Auftrag anlegen**. Wird im Verlauf als manuell geführt. |
| Quelldatenbank nicht erreichbar | Weiter mit **Manuelle Eingabe**. |
| Auftrag soll nicht markiert werden | **Auftrag abbrechen** und die Rückfrage bestätigen. Auch **✓ Erledigt**, **Löschen** (Aufträge) und **Jetzt neu starten** fragen vorher nach. |
| „Änderungen verwerfen?“ | Auf der Vorlagen-Seite ist etwas nicht gespeichert. **Hierbleiben** und speichern, oder **Verwerfen**. |
| „Die Werte im Auftrag wurden geändert, nachdem er geladen wurde“ | Das Büro hat die Position geändert, während sie am Laser geladen war. Es wurde nichts markiert. **Laden** (bzw. **Neu laden**) tippen: der Laser bekommt die neuen Werte, dann markieren. |
| Vorlage: „Datei nicht lesbar“ | Die Laser-DLL kann die hochgeladene .ezd nicht lesen (beschädigt oder mit einer neueren EzCad-Version gespeichert). Der Laser und ein geladener Auftrag sind davon nicht betroffen. Datei in SIC Laser PC öffnen, speichern und als neue Version hochladen. |
| „Tasten und Schalter lassen sich während des Markierens nicht ändern“ | Erst nach dem Markieren zuordnen. |
| Station: „Die Werte dieses Auftrags wurden im Büro geändert“ | Das Büro hat die Position geändert, während sie geladen ist. **Neu laden** tippen; markiert wird nur mit den neuen Werten. Die Seite wird sonst nicht neu gezeichnet, wenn im Büro etwas anderes geändert wird. |
| „SIC Laser PC hat den Laser“ | SIC Laser PC lief beim Verbinden und hält die Laserkarte. Vorlagen und Aufträge lassen sich weiter bearbeiten. Zum Lasern mit dem Portal SIC Laser PC schließen, dann **Verbinden**. |
| Das schwarze Fenster (Terminal) ist weg | Es wird ausgeblendet, sobald das Portal läuft. Rechtsklick auf das Symbol neben der Uhr → **Terminal anzeigen**; dort auch **Neu starten** und **Beenden**. |
| „Freigegeben von … im Büro“ | Jemand hat den Laser freigegeben (für SIC Laser PC). Ein geladener Auftrag ist danach nicht mehr geladen: **Verbinden**, dann **Laden**. Im Büro fragt **Freigeben** vorher nach, wenn an der Station ein Auftrag geladen oder das Rotlicht an ist; während des Markierens geht es gar nicht. |
| Aufträge: „… wird gerade markiert: bitte nach dem Markieren ändern“ | Die Position ist gerade am Laser. Der eingetippte Wert bleibt (orange umrandet) und wird nach dem Markieren noch einmal gesendet. Ist die Position dann markiert, lassen sich ihre Werte nicht mehr ändern; der gespeicherte Wert steht wieder da. „Versuch ohne Ergebnis: erst klären“ heißt dagegen: an der Station das Ergebnis des letzten Versuchs erfassen. |
| Lauf planen: „… ist in Lauf N, der am Laser geladen ist“ | Eine Platte des geladenen Laufs kann nicht in einen neuen Lauf. Erst nach diesem Lauf neu planen. Auch der Teil eines Auftrags bleibt bei einer Position, die gerade markiert wird. |
| Vorlage: „Wird automatisch aktiviert, sobald die Felder gelesen sind“ | Die Version wurde gespeichert, als der Laser nicht verbunden war. Sie wird aktiv, sobald die Felder gelesen sind und nichts mehr fehlt; was fehlt, steht oben auf der Vorlagen-Seite. |
| „Der Laser markiert gerade: bitte nach dem Markieren neu starten“ | **Jetzt neu starten** wartet, bis der Lauf fertig ist. |
| „Testbrand unterbrochen: die Tür ging auf“ | Der Testbrand ist nicht fertig. Teil ansehen, Tür schließen, neu starten. |
| Verlauf: „Die neuesten 500 Einträge; es gibt mehr“ | Filter eingrenzen (Datum, Auftrag, Bediener – ein Teil des Namens genügt) oder die CSV-Datei laden: sie enthält alle Einträge. |
| Jemand soll sich nicht mehr anmelden | Admin: Station → Benutzer → **Abschalten**. Benutzer werden nicht gelöscht, ihr Name bleibt im Verlauf. Die Rolle lässt sich dort direkt ändern. |
| Layout in SIC Laser PC ändern | Admin: Station → **Freigeben**, dann SIC Laser PC öffnen. Danach SIC Laser PC schließen und **Verbinden**. |
| „Laserquelle nicht bereit" | Schlüsselschalter, Not-Aus und Aufwärmzeit der Laserquelle prüfen; Station → **Neu lesen**. |
| Feldgröße oder Strichstärke prüfen | Admin an der Maschine: Station → **Testbrand** (Linie, Punkt, Kreuze, Prüfmuster) auf Ausschuss, nachmessen. Geht nur bei geschlossener Tür und eingestelltem Tür-Eingang. |
| Tür bleibt offen, Start schließt sie nicht | Nach dem Einschalten ist die Tür im **Handbetrieb** (Modus-Lampe aus). Wahlschalter am Bedienfeld **nach links** drehen: Automatik, blaue Lampe an. Im Handbetrieb: Wahlschalter nach rechts öffnet/schließt die Tür. |
| **Modus-Lampe blinkt** (es klickt) | Störung der XL-BOX: Not-Aus-Kreis nicht initialisiert (am Bildschirm der Lasereinheit **E-STOP RESET** drücken), Fehler der Laserquelle, Stopp im Automatikzyklus, Tür schließt nicht rechtzeitig, Tür während des Markierens geöffnet. **START drücken quittiert die Störung.** |
| „Tür hängt" | Die Tür steht zwischen auf und zu. Nicht in den Türweg greifen. Druckluft prüfen (mind. 5 bar), blinkt die Modus-Lampe: START. |
| Ein Relais klickt dauerhaft | Zuerst die **Modus-Lampe** ansehen (siehe oben). Sonst **NOT-AUS**. Admin an der Maschine: Station → Anschlüsse einrichten → **Alle Ausgänge aus**. Klickt es weiter, auch nach Aus- und Einschalten der XLbox: XLbox aus lassen, SIC Marking anrufen. |

Nur der Browser an der Maschine kann markieren. Im Büro lassen sich Aufträge vorbereiten
und der **Verlauf** (mit CSV-Export) ansehen.

## Tasten und Schalter zuordnen (Admin, einmal an der Maschine)

Station → Anschlüsse einrichten → **Tasten und Schalter**. Für jede Zeile **Zuordnen** und den Anweisungen
folgen: das Portal beobachtet die Eingänge der Steuerkarte, während man die Taste drückt oder den
Schalter umlegt, und erkennt den Eingang selbst.

**Vorher: Port-Einstellungen in SIC Laser PC ansehen (nur ansehen, nichts ändern).** SickShitServer
beenden, SIC Laser PC starten, **F3** drücken (Parameter; heißt das Menü anders, unter „Parameter“ oder
„Konfiguration“ suchen) → Reiter **Port**. Das Fenster fotografieren und das Foto zu den Unterlagen der
Maschine legen, dann **Abbrechen** – nicht **OK**: Werte in diesem Fenster ändern, wie die Maschine
markiert. Dort steht, welche Eingänge und Ausgänge SIC Laser PC selbst benutzt (NULL = keiner):

- **Door IO** – Eingang der Tür, und ob HIGH oder LOW „offen“ heißt.
- **Start Mark IO** – Eingang für das Startsignal (mit „Pulse Mode“: ein kurzer Puls genügt).
- **Marking IO** – Ausgang, der an ist, solange markiert wird.
- **Marking Finish IO** – Ausgang, der nach dem Markieren einen Puls gibt (Dauer in ms).
- **Laser Ready IO** – Eingang und Ausgang für „bereit“.
- **Red Light Pointer IO** – Ausgang für das Rotlicht.

Diese Nummern beim Zuordnen und bei **Ausgang finden** zuerst ausprobieren. Sie zählen ab 0 wie im
Portal; die Beschriftung der Klemmen an der XL-BOX (IN1…, OUT2…) kann davon abweichen.

**An dieser Maschine abgelesen (8. Dez. 2026):** Start Mark IO = **Eingang 9** (Pulsmodus), Stopp =
**Eingang 4**, Marking IO = **Ausgang 0** (HIGH), alles andere NULL. Also: Start-Taste = Eingang 9
(das Startsignal, das die XL-BOX nach dem Schließen der Tür schickt), Stopp-Taste = Eingang 4, und in
den Einstellungen `laser.cycle_output_bit` = 0, `cycle_output_level` = 1.

**Vorlagen mit „IO Input“-Objekt.** Die Vorlage `30x Griffschild 180°.ezd` enthält ein Objekt „IO
Input“ (Wait IO input), das das Markieren anhält, bis die Eingänge passen. In SIC Laser PC das Objekt
anklicken und die Häkchen ablesen: schwarzes Häkchen = muss an sein, leer = muss aus sein, graues
Häkchen = egal. In die Einstellung `laser.mark_input_condition` als 16 Zeichen eintragen, Eingang 15
zuerst: `1`, `0` oder `x`. Für diese Vorlage: `00xx xx00 xxx0 0000`. Dann wartet das Portal vor dem
Markieren bis zu 5 s darauf und lehnt sonst ab, statt hängen zu bleiben.

- **Tür:** Tür ganz öffnen, **Bereit**, Tür mit der Taste **Tür** schließen, **Fertig**. Beide
  Endschalter („offen“ und „zu“) und die Fahrzeit werden in einem Zug erkannt.
- **Start**, **Stopp**, **Fokus:** Taste einmal drücken, kurz halten, loslassen.
- **Tür-Modus:** von Hand (Lampe aus) auf Automatik (Wahlschalter links, blaue Lampe) stellen, dann angeben,
  welcher Modus zum Arbeiten nötig ist.

**XL-BOX (Bedienfeld alte Bauform):** Die Tasten und der Wahlschalter gehen an die Steuerung der XL-BOX
(Stecker J16), nicht an die Laser-Steuerkarte. Die XL-BOX führt den Zyklus selbst: Start → Tür zu → erst
dann Startsignal an den Laser → nach dem Markieren Tür auf. Was davon an der Laser-Steuerkarte ankommt,
hängt von der Verdrahtung ab: jedes Signal ausprobieren. Weitere Signale (z. B. die Info-Kontakte der
Tür-Endschalter) lassen sich vom Elektriker auf die freien Eingänge IN1–IN10 am Stecker J15 legen.
- **NOT-AUS:** drücken, **Fertig**, wieder entriegeln.
- Ändert sich kein Eingang, geht das Signal nicht an die Steuerkarte (die Maschine regelt es selbst).
  Das wird so vermerkt.

Danach: Start am Bedienfeld markiert den im Portal geladenen Auftrag, Stopp beendet das Rotlicht,
oben steht „Tür zu / offen / fährt / hängt“, und ein Auto-Tür-Schalter in der falschen Stellung wird
gemeldet. Gilt sofort, ohne Neustart. **Nur Anzeige und Sperre im Portal – NOT-AUS und Türsicherung der
Maschine bleiben fest verdrahtet.**

## Vorlagen (Admin)

**Hochladen:** Vorlagen → **Neue Vorlage hochladen**: Name, .ezd aus SIC Laser PC, **Hochladen**.
Ist der Laser verbunden, liest das Portal die Textobjekte sofort, sonst beim nächsten **Verbinden**.

**Mitgelieferte Vorlage „Griffschild“:** Vorlagen → **Mitgelieferte Vorlage „Griffschild“ anlegen** (Laser
verbunden). Auftrag, DN, PN, D, Bohrung und Werkstoff sind zugeordnet, der Griff ist eingelernt; es fehlt nur
das leere Feld (*Ausrichten → Teil einlernen*). Das Logo ist nicht dabei: in der Vorlage als Datei einfügen,
oder die eigene .ezd als neue Version hochladen. **Stift (Leistung, Geschwindigkeit) vor dem ersten Teil
prüfen** und an einem Probestück markieren.

**Einrichten:** in der Vorlage **1 Datei**, **2 Felder zuordnen** (je Textobjekt, das sich ändert, die Spalte, aus
der der Wert kommt – ein Textobjekt **ohne Quellspalte** ist **fester Text**: es wird gelasert, wie es in
der .ezd steht, und im Auftrag wird dafür nichts abgefragt), **3 Teiletypen**, dann **Speichern**. Eine neue Version wird dabei **aktiv**, sobald
nichts mehr fehlt; was noch fehlt, steht oben. Die vorige aktive Version wird dann ersetzt.
**Neue Version:** sie übernimmt die Zuordnung nach dem **Objektnamen**. Wurde ein Objekt in SIC Laser PC
umbenannt, ist es in der neuen Version erst fester Text; Schritt 2 zeigt oben, was die Version davor unter
dem alten Namen zugeordnet hatte – die Quellspalte beim neuen Namen eintragen.
**Unter der Quellspalte** eines variablen Felds (Schritt 2):
- **Standardwert** – wird gelasert, wenn die Position keinen Wert hat; so ein Feld fehlt nie. Mit dem
  Datum des Markierens: `{yyyy}` `{mm}` `{dd}` `{yy}` `{week}`, z. B. `{mm}/{yyyy}` → 12/2026 (beim Tippen
  zur Auswahl angeboten).
- **Einheit(en)** – wird mit Leerzeichen angehängt (300 → „300 barg“). Mehrere mit Komma (`barg, bar, psi`):
  die erste ist der Standard; je Position wählbar in der Spalte **<Wert>_einheit** (Aufträge und
  Werte-Dialog bieten die Einheiten zur Auswahl). Steht eine Einheit schon im Wert, wird nichts angehängt.
  Kennt das Feld die gewählte Einheit nicht, fragt das Portal nach, statt eine andere zu nehmen; ebenso, wenn
  von einem Text aus mehreren Werten einer fehlt. So eine Position wird nicht geladen.
- **Breite fest (mm)** – ist der Text breiter, staucht der Laser ihn auf diese Breite (schmalere
  Buchstaben, gleiche Höhe), statt dass er übersteht. Vorgabe ist die Breite des Objekts in der .ezd.

**Variablen** (Vorlagen → **Variablen**, aufklappen): ein Name mit Einheit(en) und Standardwert, den alle
Vorlagen nutzen. Der Name ist der Wert der Position: für die Variable `nenndruck` gibt eine Position ihren
Wert unter `nenndruck` (und die Einheit unter **nenndruck_einheit**), einmal für alle Vorlagen. Welches Feld
ihn bekommt, legt die Vorlage fest: im Feld als Quellspalte **@Name** eintragen (z. B. `@nenndruck`, beim
Tippen angeboten); Einheit und Standardwert kommen dann von der Variable, darunter steht, was sie gibt. Eine
Änderung an der Variable gilt sofort in allen Vorlagen, die sie nutzen. **→ Variable** neben einem Feld mit
einfacher Quellspalte macht daraus eine Variable gleichen Namens (mit Einheit und Standardwert des Felds)
und verknüpft das Feld.
Löschen geht nur, solange keine aktive oder neueste Vorlagenversion die Variable nutzt. Ein exportiertes
Vorlagenpaket nimmt seine Variablen mit; beim Import werden fehlende angelegt, vorhandene bleiben, wie sie sind.

**Pflicht** (in Schritt 2, nur bei Feldern mit Quellspalte): aus = **optional**, das Feld darf im Auftrag leer
bleiben (dann wird dort nichts gelasert).
**Erweitert** (aufklappen) enthält, was selten nötig ist: Max. Länge und Art je Feld,
Platten je Lauf, Stifte, DXF und Export. Die Zahl daneben zählt die Hinweise darin.

- **Textobjekte ohne Namen** bekommen dabei Namen (**T1**, **T2**, … – schon benutzte Namen werden
  übersprungen), damit sie gefüllt werden können. Die .ezd dieser Version wird mit den Namen
  gespeichert; eine Meldung und Schritt 1 nennen die vergebenen Namen. Andere Objekte ohne Namen
  (Logos, Linien) bleiben unverändert. Gilt auch für **Felder neu lesen**. Die Datei wie
  hochgeladen bleibt daneben als `….ezd.orig` liegen. Wurde mit einer Version schon markiert,
  ändert **Felder neu lesen** ihre Datei nicht mehr: dann die .ezd als neue Version hochladen.
- **Hinweise zur Lage** (Erweitert → Platten je Lauf) erscheinen, wenn ein Objekt außerhalb des Linsenfelds liegt,
  das Layout größer als die Platte ist oder bei mehreren Platten je Lauf die letzte Platte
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

**DXF übernehmen:** Vorlagen → **Testvorlage und DXF** → **Aus DXF …** (oder in einer Vorlage Erweitert → **DXF hinzufügen**).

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
6. Die neue Version ist **nicht aktiv**: Vorschau prüfen, Rotlicht/Probemarkierung, dann in der Version **Speichern**.

**Vorlage bearbeiten (ohne SIC Laser PC):** in der Vorlage bei **1 Datei** → **Bearbeiten …**

Für kleine Korrekturen. Neues Zeichnen (Kurven, Codes, Schraffur) bleibt in SIC Laser PC.

1. Die Tabelle zeigt jedes Objekt der Version. Ändern kann man:
   - **Name**, auch für Objekte ohne Namen (erst dann sind die anderen Felder offen),
   - **Inhalt** jedes Texts: **fest** (wird gelasert wie eingetragen, an der Station nicht änderbar),
     **variabel · Pflicht** oder **variabel · optional** (der Wert kommt beim Markieren aus dem Auftrag,
     aus der Quellspalte darunter; optional darf leer bleiben). Variable Zeilen sind blau hinterlegt;
     ihr Text ist nur ein Beispiel; darunter **Standardwert**, **Einheit(en)** und **Breite fest** (wie in
     Schritt 2). Grafiken (Logo, Kurven) sind immer fest. Wird **nur** der Inhalt
     geändert, heißt der Knopf **Speichern**: es gilt sofort für diese Version, ohne Laser und ohne
     neue Version,
   - **Text** – z. B. „Griffschild“ → „Typenschild“; ein Platzhalter wie `{seriennr}` wird zur Zuordnung,
   - **Mitte X / Y** in mm (verschieben),
   - **Breite / Höhe** in mm (skalieren um die Mitte; **Seitenverhältnis beibehalten** ist an),
   - **Drehen °** (gegen den Uhrzeigersinn, um die Mitte),
   - **Stift**,
   - **Löschen**.
2. **Text hinzufügen:** Name, Text, Mitte X / Y, optional Höhe in mm, Stift. Schrift wie in SIC Laser PC
   für neue Texte eingestellt.
3. Rechts die **Vorschau** (ohne Laser) und darunter die Liste der Änderungen und Hinweise (z. B.
   außerhalb des Felds). Größen von geändertem, gedrehtem und neuem Text sind dort geschätzt.
4. **Als neue Version speichern** (Laser verbunden und bereit). Der Laser-PC speichert die Datei und
   liest sie zurück: Objekte, Texte, Schriften und Stifte, die nicht geändert wurden, müssen genau
   so sein wie vorher. Sonst wird die Datei verworfen und die Unterschiede angezeigt – dann in
   SIC Laser PC ändern.
5. Die neue Version ist **nicht aktiv** und übernimmt Zuordnung, Plattengröße und Ausrichtung (ein
   umbenanntes Objekt behält seine Quellspalte). Vorschau prüfen, Rotlicht/Probemarkierung, dann
   dort **Speichern**.

## Programm-Update und zurück (Admin, am Laser-PC)

**Einstellungen → Programm-Update.** Nur am Laser-PC selbst und nur, wenn der Laser nichts geladen
hat und nicht markiert.

1. **Nach Updates suchen** fragt GitHub nach den Versionen (Einstellung `update.repo`). Neuere sind
   mit **neu** markiert; unter **Was ist neu** steht, was sich ändert.
2. **Installieren** → bestätigen. Das Portal lädt das Paket, prüft es (SHA-256), bewahrt die
   laufende Version in `versions\` auf und sichert die Datenbank nach `data\backups\`. Dann ist es
   etwa eine Minute weg; die Seite lädt von selbst neu, sobald die neue Version läuft.
3. Startet die neue Version nicht innerhalb von 3 Minuten, kommt die alte **von selbst** zurück.
   Was passiert ist, steht unter **Letztes Update** (Einzelheiten: `update\update.log`).
4. **Zurück zu …**: bei „Frühere Versionen auf diesem PC“ (ohne Internet) oder bei einer älteren
   Version auf GitHub. Aufträge, Vorlagen und Verlauf bleiben; was eine neuere Version dazugebracht
   hat, kennt die ältere nicht. Versionen vor 0.8.0 haben kein Programm-Update: von dort geht es
   nur von Hand wieder vor (Programm beenden, Inhalt von `versions\0.8.0` usw. in den Programmordner
   kopieren).

Einstellungen (`sickshitserver.json`) und `data\` werden nie angefasst. Aufbewahrt werden die
letzten drei Versionen (`update.keep_versions`, je etwa 270 MB).

---

# SickShitServer – operator quick guide

**Safety first:** door, emergency stop and laser enable work as before. **STOP** in the portal
is a convenience – in an emergency always press the **emergency stop**.

## Marking a part

1. **Sign in** with your own user.
2. **Queue:** type the order, part type or a value and tap the row – or scan the order barcode:
   the scanned order opens with its first item. If the text fits several orders, the list stays:
   tap the right row.
3. **Check the values** (left) and the preview (right): the plate as the template lays it out (logos,
   fixed text) with this job's values, already before loading, without the laser. Values shown in red are invalid:
   do not mark, report it. **Zoom the preview** with **+ / −**, the wheel, two fingers or a double
   tap; **tap** it or **⤢** to show it large in the whole window (zoom and drag there too; **Close** or Esc).
4. Load the part, **close the door**, **Red light on** – check the position – **Red light off**.
5. **Mark.** Other buttons are locked while the laser fires.
6. After "Marked." the page shows that the item is done. **Next position →** opens the next open
   item of the order, **Back to the list** returns to the queue.

If something else with work in it is already loaded when an item is opened (a run of several
plates, an alignment, changed laser settings), the page first asks **"Replace the loaded job?"** –
only **Replace** takes it off the laser.

## Aligning

If the part does not sit exactly in the jig, use the **Align** panel below the buttons: arrows
move the mark, ⟲ ⟳ rotate it (also the arrow keys and [ ]). The **red light** starts by
itself and shows the new position on the part. **Step** chooses 0.1 / 0.5 / 1 / 5 mm or degrees;
**Reset** goes back to 0. **Save for all parts of this template** keeps the alignment: every further part of this template
starts with it (a jig needs aligning only once). **Mark** switches the red light off and marks
where it showed. History lists the alignment of every attempt.

**With a camera** (when one is fitted in the laser compartment and calibrated): the *Align* window
shows the part in a live picture on the left. **Align automatically** finds the part and shifts and
turns the layout onto it; the red light then stays on, and the picture outlines the part in green and
the frame in red. If it is right, **Done** and then **Mark**; otherwise adjust with the arrows.
**Measure only** just tells how far the frame is off. If the frame should not sit in the middle of
the part: align one part by hand, then **Remember position on the part** (kept for the template). The
camera changes the position only, not the height. One part per run for now. While it measures, **Mark** and
**Load** are blocked; **STOP** ends the measurement and leaves the alignment as it was.

**Quicker, without the window:** once the job is loaded, the picture **Placement on the part** above *Mark*
shows the layout with its values (blue) where the laser will mark. The dashed green line is where the part
would have to lie for that. Put the part in, press **Align automatically** beside the picture, hands out of
the picture: the layout lies on the part, and the line below says how exactly. If it does not work, the
reason is there. Once the part is moved the measurement no longer counts. After marking the camera takes a
photo; it is kept with the job under *Attempts*.

**Parts that are no plate** (pipes, condensate pots, round parts) are taught once per part type, in the
*Align* window under **Teach a part**: 1. take the part out (the jig stays in), **Take the empty
field**. 2. Put the part in, place the frame exactly with the arrows, **Teach the part**. 3. **Check**: put the
part down as it says there (move it, turn it, the other way round), **Align and check**, and say whether the
marking sits right. If **No**: put the frame right and teach again. After that
**Align automatically** finds every part of this template by its outline. If something else lies in
the field the camera says so and moves nothing. A pipe looks the same turned by 180°: put the part in
roughly as it was taught (turned by 45° at most). A part that fits one way only may lie any way round.
Plates are found by width and height without teaching. To teach a bare metal plate all the same, enter its
size in the template (step 4) first: then the camera knows the whole plate, also where it mirrors the lamps. **One part, several templates** (from 0.8.34): a part
is taught once per **part type**, not per template. For each further template of the same part type: load
its job, put the part in (anywhere), lay the red-light frame right on the part by hand and press **Remember
position on the part**. The part need not be taught again. If the part is taught again later, the
other templates keep their places on it. **Recognise the part** names the part type and its templates. **Round parts with a handle** (orifice plates, blanks): **Teach on the handle** instead of *Teach
the part*, once for every size; the handle may point any way. Which part lies there? As soon as a part
lies still and the red light is off, the picture zooms to it, outlines it in green and names it below
(*Recognised: …*), also when it is another template's part. Nothing is moved until you press **Align
automatically**. This needs the picture of the empty field. **Recognise the part**
does it without aligning. If a yellow note **Careful, not in focus** appears after aligning: set the
focus, then **Align automatically** once more.

*Camera fixed to the housing* (the usual case): the empty field is taken once and serves every
template without one of its own, as long as the jig is the same; plates are found against it too. A
part lying higher (on a block, a tall vessel) looks larger; aligning allows for it. When the camera is
knocked (parts, the door), the software allows for it before every measurement; there is no need to
calibrate again. *Check the camera's position* on the *Camera* card shows by how much it has moved.
When there is too little to recognise on the table, the red light shows it: the red frame then jumps to
a few places in the field while aligning.
*Camera on the laser head*: **focus first, then align** (its picture changes while the column moves),
and take the empty field per template at focus height.

**Calibrating the camera** (admin, once; again when the camera was mounted elsewhere): no job needed.
Put a flat part (sheet, offcut, card) in the middle at focus height. *Station → Camera →
Calibrate*, enter the part's width and height, **Burn crosses and calibrate**. With the door
open the window waits: **START** on the button box closes the door, then the laser burns. It burns a pattern
of crosses into that area and the camera finds them in the picture. The larger the part, the more
accurate towards the edge of the field. If it fails, it says why; try again on a fresh spot (new crosses
do not show on old ones). Take the part out afterwards. First **Show the red light**: it shows the
entered area, so you see whether the crosses land on the part. If not, move the part or change the size
and *Show the red light* again.

**Calibrating with a printout** (from 0.8.35, nothing burnt; *Station → Camera → Calibrate with a printout*): print
the sheet **at 100 %** (actual size, not "fit to page"). Measure with a ruler: the long ruler must be
exactly 100 mm, the short one 50 mm. Lay the sheet flat at focus height in the middle, *Show the red
light* and move the sheet until the dashed red frame lies roughly under the light (1–2 mm do not
matter). Door shut, **Calibrate**. A sheet printed too small is
usually refused; only measuring it makes sure. The red light may be a little smaller than the printed frame
(the portal shows by how many percent). It measures the red
light, not the beam: where the laser's settings shift one against the other, burnt crosses are more
exact. Take the sheet out afterwards and take the empty field.

**Check focus** (its own button on the *Camera* card; it has nothing to do with aligning): the camera
reads the two red focus dots and shows in large letters where the column has to go: **Head 2.4 mm ▲
up**, **▼ down** or **✔ In focus**. Move the column with its switch and watch the number; the portal
moves nothing. With a fixed camera it often says only **about 2.4 mm from focus**: move a little, and
the line below then says **Right direction: keep going** or **Wrong direction**. The red light must be off for it (the window offers **Red light off**). If it says
“Focus not taught yet”: an admin does that once with a gauge block (*Teach the focus* in the same
window).

**Laser settings for one run.** If a part marks too faint or too strong (another material or
batch): after **Load**, open **More options** (below Stop) and tap **Laser settings …**. Per pen you can change the settings the admin
gave a range for in the template (power, speed, frequency, loops), with − / + or by typing, then
**Apply**. The red light switches off. A yellow note in the steps shows the changed values. They
apply to this run only (so **Load again** asks before they are lost): the next load has
the template's values again, and **Template values**
resets them at once. Every attempt in history lists the values used. The button is missing when
the template has no ranges or pen changes are switched off for this laser.

**Red light, one object, pens off.** Under **More options** (below Stop), **Red light shows** chooses the
**Frame** around everything or the **Shapes** themselves, **Object** a single object of the
template (or all). While the red light runs it switches at once. With an object chosen, **Mark
this object only** marks just that one (e.g. a field that came out too faint). The job stays
loaded and does not count as marked; history names the object. **Choose pens …** leaves out
every object of a pen for this run (e.g. a logo already on the part); a yellow note shows it,
and so does history.

## Several plates in one run

1. **Queue:** the items stand in **runs** by template (top to bottom = the order at the laser).
   What is to be marked together belongs in the same run: drag an item or an order by its ⠿ onto
   the run.
2. Tap **Load** on the run. The plates are laid out side by side; if they do not all fit, there are
   several runs (the page says how many).
3. Place the plates in the jig as the preview shows (place 1 top left).
   The preview shows every plate as the template lays it out, with its own values – already before loading.
4. **Red light on** traces each place in turn. Then **Mark**.
5. Then the page shows **Next run →** if there is one. **STOP** ends the run: unmarked plates stay open and are
   offered again on the next **Load**.
   The same when the door opens between two plates: the next one is not marked.

## Entering orders

**Orders:** type the order number and part type, choose the number of positions, fill in the
values, **Save** – or **import** a CSV file from Excel. Marked positions leave the queue;
"show done" still lists them.

## When something is wrong

| Situation | What to do |
| --- | --- |
| Bad mark | Open the job → **Re-mark** → enter a reason. Both attempts stay in History. |
| "already marked" | The part was marked before. Re-mark only with a reason. |
| Must abort | **STOP**. The part then shows as "not finished"; History says "stopped", and plates the laser never reached "not fired". |
| "The last attempt has no result" | After a crash or power loss: look at the part, then tap **Part is marked** or **Part is not marked** and confirm. If only one object was being marked, the job stays open. |
| *Agent: Error* | Call the supervisor/admin. Admin: Station → **Reset** → **Connect**. |
| "Door open" when marking | Close the door, press **Mark** again. |
| "The machine is not ready to mark … These inputs must be off: …" | The template waits for certain inputs (in SIC Laser PC the "IO Input" object). Close the door, release STOP, wait a moment, press **Mark** again – or START on the button box. Nothing was marked; the job stays loaded. If it appears with the door closed, call the setter (`laser.mark_input_condition`). |
| Attempt failed: "door was open(ed)" or "laser source was not ready" | The door or the emergency stop cut the laser off during the mark. Look at the part, close the door or reset the emergency stop, load and mark again (with a reason if something is already marked). |
| "START pressed, but not marked: …" | The START button on the button box marks the job open on the station screen. The message says what is missing (no job loaded, job not open, door open, a window open – e.g. laser settings or a question: close it first). |
| "No connection to the portal" (top left, red lamp) | The program is not running or the network is down. The page keeps trying by itself and shows the state again as soon as the portal answers. Otherwise restart SickShitServer. |
| "SickShitServer is already running on this PC" | The program was started a second time. Nothing to do: the first one keeps running; open the address given in the browser. |
| "… counts as the acknowledgement of the fault on the button box" | After a fault (door stuck, emergency stop, a mark cut off or stopped) the next press of START acknowledges the fault on the button box and marks nothing. Press START again, or **Mark** on the screen. |
| "The door stayed closed after the mark" | Selector on automatic, but the door did not open again. Open it with its button and call the setter ("cycle in progress" signal, `laser.cycle_output_bit`). |
| Value missing from the database | **Manual entry** (Queue): choose the template, type the values, **Create job**. Logged as manual. |
| Source database unreachable | Carry on with **Manual entry**. |
| Job must not be marked | **Cancel job** and confirm. **✓ Done**, **Delete** (Orders) and **Restart now** also ask first. |
| "Discard the changes?" | Something on the template page is not saved. **Stay here** and save, or **Discard**. |
| "The order's values were changed after it was loaded" | The office changed the position while it was loaded on the laser. Nothing was marked. Tap **Load** (or **Load again**): the laser gets the new values; then mark. |
| Template: "File unreadable" | The laser DLL cannot read the uploaded .ezd (damaged, or saved by a newer EzCad). The laser and a loaded job are not affected. Open the file in SIC Laser PC, save it and upload it as a new version. |
| "Buttons and switches cannot be changed while marking" | Assign them after the mark. |
| Station: "The values of this job were changed in the office" | The office changed the position while it is loaded. Tap **Load again**; only the new values are marked. Other changes in the office no longer redraw the page. |
| "SIC Laser PC has the laser" | SIC Laser PC was running at Connect and holds the laser card. Templates and orders can still be edited. To mark with the portal, close SIC Laser PC, then **Connect**. |
| "Released by … in the office" | Someone released the laser (for SIC Laser PC). A loaded job is no longer loaded: **Connect**, then **Load**. In the office, **Release** asks first when a job is loaded at the station or the red light is on; during a mark it is not possible at all. |
| Orders: "… is being marked right now: change it after the mark" | The position is on the laser right now. The typed value stays (orange outline) and is sent again after the mark. If the position is marked by then, its values can no longer change and the stored value is shown again. "Attempt without result: resolve it first" means something else: record the result of the last attempt at the station. |
| Planning a run: "… is in run N loaded at the laser" | A plate of the loaded run cannot go into a new run. Plan it after that run. An order's part also stays as it is for a position being marked. |
| Template: "It is activated by itself once its fields are read" | The version was saved while the laser was not connected. It becomes active once its fields are read and nothing else is missing; what is missing is listed at the top of the template page. |
| "The laser is marking: restart after the mark" | **Restart now** waits until the run is finished. |
| "Test burn interrupted: the door opened" | The test burn is not finished. Look at the part, close the door, start again. |
| History: "The newest 500 entries; there are more" | Narrow the filter (date, order, operator – part of the name is enough) or download the CSV: it has every entry. |
| Someone must not sign in any more | Admin: Station → Users → **Switch off**. Users are never deleted; their name stays in History. The role can be changed there too. |
| Change a layout in SIC Laser PC | Admin: Station → **Release**, then open SIC Laser PC. Afterwards close it and **Connect**. |
| "Laser source not ready" | Check the laser source's key switch, emergency stop and warm-up; Station → **Read again**. |
| Check the field size or line width | Admin at the machine: Station → **Test burn** (line, point, crosses, check pattern) on scrap, then measure. Only with the door closed and the door input set. |
| Door stays open, Start does not close it | After switching on, the door is in **manual mode** (mode lamp off). Turn the selector on the panel **to the left**: automatic, blue lamp on. In manual mode, turning the selector to the right opens/closes the door. |
| **Mode lamp flashing** (clicking) | XL-BOX fault: emergency-stop line not initialised (press **E-STOP RESET** on the laser unit's screen), laser source fault, Stop during the automatic cycle, door closing timeout, door opened during marking. **Pressing START acknowledges the fault.** |
| "Door stuck" | The door is between open and closed. Keep out of the door's path. Check the compressed air (5 bar min.); if the mode lamp flashes: START. |
| A relay keeps clicking | First look at the **mode lamp** (above). Otherwise **emergency stop**. Admin at the machine: Station → Set up the wiring → **All outputs off**. If it keeps clicking, also after switching the XLbox off and on: leave the XLbox off, call SIC Marking. |

Only the browser at the machine can mark. Office PCs can prepare jobs and read **History**
(with CSV export).

## Assigning buttons and switches (admin, once at the machine)

Station → Set up the wiring → **Buttons and switches**. For each row press **Assign** and follow the
steps: the portal watches the controller's inputs while you press the button or flip the switch,
and finds the input itself.

**First: look at the port settings in SIC Laser PC (look only, change nothing).** Close
SickShitServer, start SIC Laser PC, press **F3** (parameters; if the menu is named differently, look
for "Parameters" or "Configuration") → **Port** tab. Take a photo of the window and keep it with the
machine's papers, then **Cancel** – not **OK**: values in this window change how the machine marks.
It shows which inputs and outputs SIC Laser PC itself uses (NULL = none):

- **Door IO** – the door's input, and whether HIGH or LOW means "open".
- **Start Mark IO** – the input for the start signal (with "Pulse Mode", a short pulse is enough).
- **Marking IO** – an output that is on while marking.
- **Marking Finish IO** – an output that gives a pulse after marking (length in ms).
- **Laser Ready IO** – input and output for "ready".
- **Red Light Pointer IO** – the output for the red light.

Try these numbers first when assigning and in **Find an output**. They count from 0, as in the
portal; the terminal labels on the XL-BOX (IN1…, OUT2…) may differ.

**Read on this machine (8 Dec 2026):** Start Mark IO = **input 9** (pulse mode), Stop = **input 4**,
Marking IO = **output 0** (HIGH), everything else NULL. So: Start button = input 9 (the start signal
the XL-BOX sends after closing the door), Stop button = input 4, and in the settings
`laser.cycle_output_bit` = 0, `cycle_output_level` = 1.

**Templates with an "IO Input" object.** The template `30x Griffschild 180°.ezd` holds an "IO Input"
object (Wait IO input) that holds marking until the inputs match. In SIC Laser PC click the object and
read its ticks: black tick = must be on, empty = must be off, grey tick = not checked. Enter them in the
setting `laser.mark_input_condition` as 16 characters, input 15 first: `1`, `0` or `x`. For this
template: `00xx xx00 xxx0 0000`. The portal then waits up to 5 s for it before marking and otherwise
refuses, instead of hanging.

- **Door:** open the door fully, **Ready**, close it with the **Door** button, **Done**. Both end
  switches ("open" and "closed") and the travel time are found in one go.
- **Start**, **Stop**, **Focus:** press the button once, hold briefly, release.
- **Door mode:** from manual (lamp off) to automatic (selector to the left, blue lamp), then say which mode
  is needed for work.

**XL-BOX (button box, old design):** the buttons and the selector go to the XL-BOX's own controller
(connector J16), not to the laser controller. The XL-BOX runs the cycle itself: Start → door closes →
only then the start signal to the laser → door opens after marking. What of this reaches the laser
controller depends on the wiring: try each signal. More signals (e.g. the door end switches' info
contacts) can be wired by an electrician to the free inputs IN1–IN10 on the XL-BOX's connector J15.
- **Emergency stop:** press it, **Done**, release it again.
- If no input changes, the signal does not reach the controller (the machine handles it itself).
  That is noted.

Afterwards: Start on the panel marks the job loaded in the portal, Stop ends the red light, the top
shows "Door closed / open / moving / stuck", and an auto door switch in the wrong position is
reported. Applies at once, no restart. **Display and lock-out in the portal only – the machine's
emergency stop and door interlock stay hard-wired.**

## Templates (admin)

**Upload:** Templates → **Upload a new template**: name, .ezd from SIC Laser PC, **Upload**. With
the laser connected the portal reads the text objects at once, otherwise on the next **Connect**.

**Supplied template "Griffschild"** (handle of an orifice plate): Templates → **Create the supplied template
"Griffschild"** (laser connected). Order, DN, PN, D, bore and material are mapped and the handle is taught;
only the empty field is missing (*Align → Teach a part*). The logo is not included: add it to the template as
a file, or upload your own .ezd as a new version. **Check the pen (power, speed) before the first part** and
mark a sample.

**Setting up:** in the template **1 File**, **2 Map the fields** (for each text object that changes, the column its
value comes from – a text object **without a source column** is **fixed text**: it is marked as it is in
the .ezd, and an order asks nothing for it), **3 Part types**, then **Save**. A new version becomes **active** as soon as nothing
is missing; what is still missing is listed at the top. The version active before is then replaced.
**New version:** it takes over the mapping by **object name**. An object renamed in SIC Laser PC starts as
fixed text in the new version; step 2 shows at the top what the version before had mapped under the old
name – enter the source column at the new name.
**Under the source column** of a variable field (step 2):
- **Default value** – marked when the position has no value; such a field is never missing. With the
  date of marking: `{yyyy}` `{mm}` `{dd}` `{yy}` `{week}`, e.g. `{mm}/{yyyy}` → 12/2026 (offered while typing).
- **Unit(s)** – appended after a space (300 → "300 barg"). Several with commas (`barg, bar, psi`): the
  first is the default; each position can choose in the column **<value>_einheit** (Orders and the
  values dialog offer the units). If the value already ends with a unit, nothing is appended. A unit the field
  does not have is asked for, never replaced by another; so is a missing value of a text made of several. Such
  a position is not loaded.
- **Fixed width (mm)** – a wider text is squeezed to this width by the laser (narrower letters, same
  height) instead of running over. The default is the object's width in the .ezd.

**Variables** (Templates → **Variables**, open it): a name with its unit(s) and default value that all
templates use. The name is the position's value: for the variable `nenndruck` a position gives its value
under `nenndruck` (and the unit under **nenndruck_einheit**), once for all templates. Which field gets it is
set in the template: enter **@name** as the field's source column (e.g. `@nenndruck`, offered while typing);
units and default value then come from the variable, and what it gives is shown below. A change to the
variable applies at once to every template using it. **→ Variable** next to a field with a plain source
column makes a variable of that name (with the field's units and default value) and links the field. A variable can be deleted
only while no active or newest template version uses it. An exported template package takes its variables
along; an import creates the missing ones and leaves existing ones as they are.

**Required** (in step 2, only for fields with a source column): off = **optional**, the field may stay
empty on the order (then nothing is marked there).
**Advanced** (open it) holds what is rarely needed: max. length and kind per field, plates
per run, pens, DXF and export. The number next to it counts the hints inside.

- **Text objects without a name** are given names (**T1**, **T2**, … – names in use are skipped)
  so they can be filled. This version's .ezd is saved with the names; a message and step 1 list
  them. Other unnamed objects (logos, lines) stay as they are. **Read fields again** does the same.
  The file as uploaded stays next to it as `….ezd.orig`. Once parts have been marked with a version,
  **Read fields again** no longer changes its file: upload the .ezd again as a new version instead.
- **Layout notes** (Advanced → plates per run) appear when an object lies outside the lens field, the layout is larger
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

**Take a DXF:** Templates → **Test template and DXF** → **From DXF …** (or Advanced → **Add DXF** in a template).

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
6. The new version is **not active**: check the preview, red light / a test mark, then **Save** in that version.

**Edit a template (without SIC Laser PC):** in the template, at **1 File** → **Edit …**

For small corrections. New drawing (curves, codes, hatch) stays in SIC Laser PC.

1. The table lists every object of the version. You can change:
   - its **name**, also for unnamed objects (only then are its other fields open),
   - the **content** of each text: **fixed** (marked as entered, cannot be changed at the station),
     **variable · required** or **variable · optional** (the value comes from the order when marking,
     from the source column below it; optional may stay empty). Variable rows have a blue background;
     their text is only an example; below it **default value**, **unit(s)** and **fixed width** (as in
     step 2). Graphics (logo, curves) are always fixed. If **only** the content
     changes, the button reads **Save**: it applies to this version at once, without the laser and
     without a new version,
   - its **text** – e.g. "Griffschild" → "Typenschild"; a placeholder like `{serialno}` becomes the mapping,
   - **centre X / Y** in mm (move),
   - **width / height** in mm (scale about the centre; **Keep aspect ratio** is on),
   - **turn °** (counter-clockwise, about the centre),
   - its **pen**,
   - **Delete**.
2. **Add text:** name, text, centre X / Y, optionally the height in mm, pen. In the font set in
   SIC Laser PC for new text.
3. On the right the **preview** (no laser needed), below the list of changes and notes (e.g.
   outside the field). Sizes of changed, turned and new text are estimated there.
4. **Save as new version** (laser connected and ready). The laser PC saves the file and reads it
   back: objects, texts, fonts and pens that were not changed must be exactly as before. If not,
   the file is thrown away and the differences are shown – then make the change in SIC Laser PC.
5. The new version is **not active** and takes over the mapping, plate size and alignment (a
   renamed object keeps its source column). Check the preview, red light / a test mark, then
   **Save** there.

## Program update and going back (admin, at the laser PC)

**Settings → Program update.** Only at the laser PC itself, and only while the laser has nothing
loaded and is not marking.

1. **Check for updates** asks GitHub for the versions (setting `update.repo`). Newer ones are
   marked **new**; **What's new** says what changes.
2. **Install** → confirm. The portal downloads the package, checks it (SHA-256), keeps the running
   version in `versions\` and copies the database to `data\backups\`. Then it is gone for about a
   minute; the page reloads by itself once the new version runs.
3. If the new version does not start within 3 minutes, the old one comes back **by itself**.
   **Last update** says what happened (details: `update\update.log`).
4. **Back to …**: under "Earlier versions on this PC" (no internet needed) or at an older version
   on GitHub. Orders, templates and history stay; what a newer version added is unknown to the
   older one. Versions before 0.8.0 have no program update: from there, coming forward again is by
   hand (end the program, copy the contents of `versions\0.8.0` etc. into the program folder).

The settings (`sickshitserver.json`) and `data\` are never touched. The last three versions are
kept (`update.keep_versions`, about 270 MB each).
