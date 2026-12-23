/* SickShitServer front-end: Queue, Job, History, Templates, Station (spec section 6). */
"use strict";

const T = {
  de: {
    "nav.queue": "Warteschlange", "nav.orders": "Aufträge", "nav.history": "Verlauf", "nav.templates": "Vorlagen", "nav.station": "Station",
    tplAuto: "Vorlage nach Teiletyp", chooseTpl: "Bitte eine Vorlage wählen.", markSelected: "Ausgewählte markieren",
    runOf: "Lauf", plates: "Platten", plate: "Platte", slot: "Platz", nextRun: "Nächster Lauf", includeMarked: "Bereits markierte erneut markieren",
    runDone: "Alle Platten dieses Laufs sind markiert.", layoutHint: "Plattengröße für mehrere Platten je Lauf",
    plateW: "Breite mm", plateH: "Höhe mm", gap: "Abstand mm", maxCols: "max. Spalten", maxRows: "max. Zeilen",
    perRun: "Platten je Lauf", composedHint: "Leer lassen = fester Text, so wie er in der .ezd steht (im Auftrag wird nichts abgefragt). Sonst: der Name einer Spalte (z. B. seriennr), oder zusammengesetzt mit = z. B. =Charge {charge}/{year}. Datum: {yyyy} {mm} {dd} {yy} {week} {date} {today}",
    colNotInTpl: "Vorlage {tpl} liest „{col}“ nicht: für diese Position nicht gebraucht",
    newOrder: "Neuer Auftrag", positions: "Positionen", firstPos: "erste Pos.", step: "Schritt", addColumn: "Spalte hinzufügen",
    showClosed: "erledigte zeigen", close: "Erledigt", reopen: "Wieder öffnen", del: "Löschen", importCsv: "CSV importieren", exportCsv: "CSV exportieren",
    imported: "Importiert",
    align: "Ausrichten", alignHint: "Rotlicht zeigt die Lage. Pfeile/Tasten verschieben, ⟲ ⟳ drehen.",
    stepMm: "Schritt mm", stepDeg: "Schritt °", alignReset: "Zurücksetzen", alignSave: "Für alle Teile dieser Vorlage speichern", alignBtn: "Ausrichten", alignDone: "Fertig", redLight: "Rotlicht", redOn: "an", redOff: "aus", alignSaved: "Ausrichtung für die Vorlage gespeichert.",
    preview: "Vorschau", zoomIn: "Vergrößern", zoomOut: "Verkleinern", zoomFit: "Ganz zeigen", zoomOpen: "Groß anzeigen", zoomClose: "Schließen", zoomHint: "Mausrad, Ziehen, zwei Finger oder Doppelklick zum Zoomen", exportTpl: "Exportieren", importHint: ".ezd hochladen oder ein exportiertes Vorlagenpaket (.zip) laden. Geht auch, wenn der Laser nicht verbunden ist.",
    fieldsPending: "Felder noch nicht gelesen", fieldsPendingHint: "Die Datei ist gespeichert. Die Textobjekte werden gelesen, sobald der Laser verbunden ist (Station → Verbinden) – automatisch, oder jetzt mit „Felder lesen“.",
    readFields: "Felder lesen", noFields: "Keine benannten Textobjekte in der .ezd: in SIC Laser PC jedem Text, der sich ändern soll, einen Objektnamen geben und die Datei neu hochladen.",
    testTpl: "Testvorlage erzeugen", testTplHint: "Erzeugt über den Laser (DLL) eine .ezd mit zwei benannten Texten TAG und DN – zum Ausprobieren ohne SIC Laser PC. Schrift, Höhe und Stift 0 wie in SIC Laser PC eingestellt. Laser muss verbunden sein.",
    testTplDone: "Testvorlage angelegt", shippedMake: "Mitgelieferte Vorlage „{n}“ anlegen",
    placeholderHint: "Tipp: In SIC Laser PC den Text eines Objekts als Platzhalter schreiben, z. B. {seriennr} oder Charge {charge} – beim Hochladen wird daraus die Zuordnung. Texte ohne Platzhalter bleiben fest.",
    takePartTypes: "Teiletypen aus dem Paket übernehmen", notInPackage: "nicht im Paket", notInEzd: "nicht in der .ezd", pkgFieldsLater: "Felder und Zuordnung des Pakets kommen, sobald der Laser verbunden ist", readOnlySource: "Die Aufträge kommen aus der Firmendatenbank und sind hier nur lesbar.", columnName: "Spaltenname",
    logout: "Abmelden", login: "Anmelden", user: "Benutzer", password: "Passwort",
    search: "Auftrag, Teil oder Wert suchen oder scannen", manual: "Manuelle Eingabe", order: "Auftrag", pos: "Pos.",
    part: "Teiletyp", status: "Status", values: "Werte", template: "Vorlage", noRecords: "Keine offenen Einträge.",
    sourceDown: "Quelldatenbank nicht erreichbar – manuelle Eingabe ist möglich.",
    load: "Laden", redStart: "Rotlicht an", redStop: "Rotlicht aus", mark: "Markieren", remark: "Nachmarkieren",
    stop: "STOPP", cancelJob: "Auftrag abbrechen", reason: "Grund für das Nachmarkieren:",
    alreadyMarked: "Dieser Auftrag ist bereits markiert. Nachmarkieren nur mit Grund.",
    unknown: "Der letzte Versuch hat kein Ergebnis (Absturz oder Stromausfall). Teil prüfen und Ergebnis erfassen:",
    wasMarked: "Teil ist markiert", wasNotMarked: "Teil ist nicht markiert",
    resolveBody: "Bitte am Teil nachsehen: das kommt so ins Protokoll und lässt sich hier nicht ändern.",
    fileUnreadable: "Datei nicht lesbar", fileUnreadableHint: "Die Laser-DLL kann diese .ezd nicht lesen ({why}). In SIC Laser PC öffnen, speichern und als neue Version hochladen. Der Laser ist davon nicht betroffen.",
    noActiveTpl: "Es gibt noch keine aktive Vorlage: zuerst unter Vorlagen eine aktivieren.",
    valuesChanged: "Die Werte im Auftrag wurden geändert, nachdem er geladen wurde. Bitte neu laden – es wurde nichts markiert.",
    leaveQ: "Änderungen verwerfen?", leaveBody: "Auf dieser Seite ist etwas geändert und nicht gespeichert.", leaveOk: "Verwerfen", leaveStay: "Hierbleiben",
    cancelQ: "Auftrag abbrechen?", keepJob: "Nicht abbrechen", cancelBody: "Er wird danach nicht mehr markiert und steht so im Protokoll.",
    closeQ: "Position {ref} als erledigt schließen?", closeBody: "Sie verlässt die Warteschlange. Mit „erledigte zeigen“ ist sie wieder zu finden und zu öffnen.",
    delQ: "Position {ref} löschen?", delBody: "Sie wird aus den Aufträgen entfernt. Was schon markiert wurde, bleibt im Protokoll.",
    restartQ: "Programm jetzt neu starten?", restartBody: "Die Seite ist dabei kurz nicht erreichbar und lädt dann neu.",
    restartBusy: "Der Laser markiert gerade: der Neustart bricht das ab, die Platte ist dann nicht fertig.", notStation: "Markieren ist nur an der Station an der Maschine möglich.",
    photo: "Foto", photoComes: "Foto wird aufgenommen …", attempts: "Versuche", result: "Ergebnis", operator: "Bediener", time: "Zeit", duration: "Dauer", note: "Notiz",
    from: "Von", to: "Bis", any: "alle", filter: "Filtern", csv: "CSV-Export", open: "offen",
    upload: "Hochladen", name: "Name", file: ".ezd-Datei", version: "Version", active: "aktiv", activate: "Aktivieren",
    object: "Textobjekt", sourceCol: "Quellspalte", maxLen: "Max. Länge", required: "Pflicht", kind: "Art",
    requiredHint: "Aus = optional: darf beim Markieren leer bleiben. Nur für variable Felder (mit Quellspalte).",
    defVal: "Standardwert", defValHint: "Wird gelasert, wenn die Position keinen Wert hat. Ein Feld mit Standardwert fehlt nie. Datum des Markierens mit {yyyy} {mm} {dd} {yy} {week}, z. B. {mm}/{yyyy} → 12/2026 (Auswahl beim Tippen).",
    unitsLbl: "Einheit(en)", unitsPh: "z. B. barg, bar, psi",
    unitsHint: "Wird mit Leerzeichen an den Wert gehängt (300 → 300 barg). Mehrere mit Komma: die erste ist der Standard, je Position wählbar in der Spalte <Wert>_einheit. Steht die Einheit schon im Wert, wird nichts angehängt.",
    fitLbl: "Breite fest (mm)", fitHint: "Ist der Text breiter, wird er beim Lasern auf diese Breite gestaucht (schmalere Buchstaben, Höhe bleibt), statt überzustehen. Vorgabe: die Breite des Objekts in der .ezd.",
    lostMapTitle: "Aus v{v} nicht übernommen – diese Objekte gibt es hier nicht mehr (umbenannt oder gelöscht):",
    lostMapHint: "Die Zuordnung geht nach dem Objektnamen. Wurde ein Objekt in SIC Laser PC umbenannt, die Quellspalte unten beim neuen Namen eintragen und Speichern.",
    notVariable: "kein Serien-/Datumsobjekt", save: "Speichern", partTypes: "Teiletypen", assign: "Zuordnen",
    changedOnDisk: "Datei außerhalb des Portals geändert", connect: "Verbinden", disconnect: "Freigeben", reset: "Zurücksetzen",
    agent: "Agent", portal: "Portal", users: "Benutzer", role: "Rolle", userOff: "abgeschaltet", userDisable: "Abschalten", userEnable: "Wieder zulassen",
    userDisableQ: "{name} abschalten?", userOffHint: "Abgeschaltete Benutzer können sich nicht mehr anmelden; ihr Name bleibt im Verlauf.",
    "roleName.viewer": "Nur ansehen", "roleName.operator": "Bediener", "roleName.admin": "Administrator", create: "Anlegen", nextItem: "Nächste Position wird geöffnet …",
    create_job: "Auftrag anlegen", door_open: "Tür offen", door_closed: "Tür zu", station: "Station", office: "Büro", officePc: "Büro-PC",
    noStop: "Dieser Lasertreiber kann einen laufenden Markiervorgang nicht stoppen. Im Notfall NOT-AUS benutzen.",
    marked_ok: "Markiert.", failed: "Markieren fehlgeschlagen", stopped: "Gestoppt",
  },
  en: {
    "nav.queue": "Queue", "nav.orders": "Orders", "nav.history": "History", "nav.templates": "Templates", "nav.station": "Station",
    tplAuto: "Template by part type", chooseTpl: "Please choose a template.", markSelected: "Mark selected",
    runOf: "Run", plates: "plates", plate: "Plate", slot: "Place", nextRun: "Next run", includeMarked: "Mark already marked plates again",
    runDone: "Every plate of this run is marked.", layoutHint: "Plate size, for several plates per run",
    plateW: "Width mm", plateH: "Height mm", gap: "Gap mm", maxCols: "max. columns", maxRows: "max. rows",
    perRun: "plates per run", composedHint: "Leave empty = fixed text, as it is in the .ezd (nothing is asked with an order). Otherwise: a column name (e.g. serialno), or composed with = e.g. =Batch {batch}/{year}. Date: {yyyy} {mm} {dd} {yy} {week} {date} {today}",
    colNotInTpl: "Template {tpl} does not read “{col}”: not needed for this position",
    newOrder: "New order", positions: "Positions", firstPos: "first pos.", step: "step", addColumn: "Add column",
    showClosed: "show done", close: "Done", reopen: "Reopen", del: "Delete", importCsv: "Import CSV", exportCsv: "Export CSV",
    imported: "Imported",
    align: "Align", alignHint: "The red light shows the position. Arrows/keys move, ⟲ ⟳ rotate.",
    stepMm: "Step mm", stepDeg: "Step °", alignReset: "Reset", alignSave: "Save for all parts of this template", alignBtn: "Align", alignDone: "Done", redLight: "Red light", redOn: "on", redOff: "off", alignSaved: "Alignment saved for the template.",
    preview: "Preview", zoomIn: "Zoom in", zoomOut: "Zoom out", zoomFit: "Show all", zoomOpen: "Show large", zoomClose: "Close", zoomHint: "Wheel, drag, two fingers or double-click to zoom", exportTpl: "Export", importHint: "Upload an .ezd, or load an exported template package (.zip). Works with the laser not connected.",
    fieldsPending: "Fields not read yet", fieldsPendingHint: "The file is saved. Its text objects are read as soon as the laser is connected (Station → Connect) – automatically, or now with “Read fields”.",
    readFields: "Read fields", noFields: "No named text objects in the .ezd: in SIC Laser PC, give every text that should change an object name and upload the file again.",
    testTpl: "Create test template", testTplHint: "Has the laser (DLL) write an .ezd with two named texts TAG and DN – for trying things without SIC Laser PC. Font, height and pen 0 as set in SIC Laser PC. The laser must be connected.",
    testTplDone: "Test template created", shippedMake: "Create the supplied template “{n}”",
    placeholderHint: "Tip: in SIC Laser PC, write an object's text as a placeholder, e.g. {serialno} or Batch {batch} – uploading turns it into the mapping. Texts without placeholders stay fixed.",
    takePartTypes: "Take over the package's part types", notInPackage: "not in the package", notInEzd: "not in the .ezd", pkgFieldsLater: "the package's fields and mapping follow once the laser is connected", readOnlySource: "Orders come from the company database and are read-only here.", columnName: "Column name",
    logout: "Sign out", login: "Sign in", user: "User", password: "Password",
    search: "Search or scan order, part or value", manual: "Manual entry", order: "Order", pos: "Pos.",
    part: "Part type", status: "Status", values: "Values", template: "Template", noRecords: "No open records.",
    sourceDown: "Source database unreachable – manual entry still works.",
    load: "Load", redStart: "Red light on", redStop: "Red light off", mark: "Mark", remark: "Re-mark",
    stop: "STOP", cancelJob: "Cancel job", reason: "Reason for the re-mark:",
    alreadyMarked: "This job is already marked. A re-mark needs a reason.",
    unknown: "The last attempt has no result (crash or power loss). Inspect the part and record what it shows:",
    wasMarked: "Part is marked", wasNotMarked: "Part is not marked",
    resolveBody: "Please check the part: this goes on record as it is and cannot be changed here.",
    fileUnreadable: "File unreadable", fileUnreadableHint: "The laser DLL cannot read this .ezd ({why}). Open it in SIC Laser PC, save it and upload it as a new version. The laser is not affected.",
    noActiveTpl: "There is no active template yet: activate one under Templates first.",
    valuesChanged: "The order's values were changed after it was loaded. Please load it again – nothing was marked.",
    leaveQ: "Discard the changes?", leaveBody: "Something on this page was changed and not saved.", leaveOk: "Discard", leaveStay: "Stay here",
    cancelQ: "Cancel the job?", keepJob: "Keep it", cancelBody: "It will not be marked any more, and the record shows that.",
    closeQ: "Close position {ref} as done?", closeBody: "It leaves the queue. With “show done” it can be found and opened again.",
    delQ: "Delete position {ref}?", delBody: "It is removed from the orders. Whatever was marked stays on record.",
    restartQ: "Restart the program now?", restartBody: "The page is away for a moment and then reloads.",
    restartBusy: "The laser is marking: restarting stops it, and the plate is not finished.", notStation: "Marking is only possible at the station at the machine.",
    photo: "Photo", photoComes: "Taking the photo …", attempts: "Attempts", result: "Result", operator: "Operator", time: "Time", duration: "Duration", note: "Note",
    from: "From", to: "To", any: "any", filter: "Filter", csv: "Export CSV", open: "open",
    upload: "Upload", name: "Name", file: ".ezd file", version: "Version", active: "active", activate: "Activate",
    object: "Text object", sourceCol: "Source column", maxLen: "Max length", required: "Required", kind: "Kind",
    requiredHint: "Off = optional: may stay empty when marking. Only for variable fields (with a source column).",
    defVal: "Default value", defValHint: "Marked when the position has no value. A field with a default is never missing. The date of marking with {yyyy} {mm} {dd} {yy} {week}, e.g. {mm}/{yyyy} → 12/2026 (offered while typing).",
    unitsLbl: "Unit(s)", unitsPh: "e.g. barg, bar, psi",
    unitsHint: "Appended to the value after a space (300 → 300 barg). Several with commas: the first is the default, each position can choose in the column <value>_einheit. If the value already ends with a unit, nothing is appended.",
    fitLbl: "Fixed width (mm)", fitHint: "A wider text is squeezed to this width when marking (narrower letters, same height) instead of running over. Default: the object's width in the .ezd.",
    lostMapTitle: "Not taken over from v{v} – these objects are not in this version (renamed or deleted):",
    lostMapHint: "The mapping goes by object name. If an object was renamed in SIC Laser PC, enter the source column below at its new name and Save.",
    notVariable: "not a serial/date object", save: "Save", partTypes: "Part types", assign: "Assign",
    changedOnDisk: "File changed outside the portal", connect: "Connect", disconnect: "Release", reset: "Reset",
    agent: "Agent", portal: "Portal", users: "Users", role: "Role", userOff: "switched off", userDisable: "Switch off", userEnable: "Allow again",
    userDisableQ: "Switch off {name}?", userOffHint: "Switched-off users cannot sign in any more; their name stays in the history.",
    "roleName.viewer": "View only", "roleName.operator": "Operator", "roleName.admin": "Administrator", create: "Create", nextItem: "Opening the next item …",
    create_job: "Create job", door_open: "Door open", door_closed: "Door closed", station: "Station", office: "Office", officePc: "Office PC",
    noStop: "This laser driver cannot stop a running mark. Use the emergency stop if needed.",
    marked_ok: "Marked.", failed: "Marking failed", stopped: "Stopped",
  },
};

let me = null;
let agent = null;
let lang = localStorage.getItem("lang") || "de";
const t = (k) => (T[lang] && T[lang][k]) || T.en[k] || k;
const $ = (sel, el = document) => el.querySelector(sel);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtTime = (ts) => (ts ? new Date(ts * 1000).toLocaleString(lang === "de" ? "de-DE" : "en-GB") : "");
const isAdmin = () => me && me.role === "admin";
const isOperator = () => me && (me.role === "operator" || me.role === "admin");


/* Texts added with the 0.2.1 rework: machine states in plain words, the job flow, templates, station test. */
Object.assign(T.de, {
  "st.Offline": "Nicht verbunden", "st.Idle": "Bereit", "st.Loaded": "Bereit, Auftrag geladen", "st.Preview": "Rotlicht an",
  "st.Marking": "Markiert …", "st.Error": "Fehler", "st.unreachable": "Laserdienst läuft nicht", "st.noportal": "Keine Verbindung zum Portal",
  noPortal: "Keine Verbindung zum Portal (Netz oder Programm beendet). Es wird weiter versucht …",
  noAnswer: "Keine Antwort vom Portal (Netz weg, oder das Programm startet gerade neu). Bitte gleich nochmal versuchen.",
  pageFailed: "Diese Seite konnte nicht geladen werden", tryAgain: "Nochmal versuchen",
  signedOutMsg: "Abgemeldet (Sitzung abgelaufen oder Benutzer geändert). Bitte neu anmelden. Was in einem offenen Fenster stand, ist nicht gespeichert.",
  "js.Open": "Offen", "js.Marked": "Markiert", "js.Failed": "Nicht fertig markiert", "js.Unknown": "Ergebnis unklar", "js.Cancelled": "Abgebrochen",
  "js.marked": "markiert", "js.failed": "fehlgeschlagen", "js.stopped": "gestoppt", "js.not_fired": "nicht gelasert",
  stop: "Stopp", stopShort: "Stopp", reconnect: "Neu verbinden", connectShort: "Verbinden", release: "Freigeben (für SIC Laser PC)",
  "err.1": "SIC Laser PC oder ein anderes EzCad-Programm (CorFile, J8) hat den Laser. Das Programm schließen, dann „Neu verbinden“.",
  "err.2": "Die Konfigurationsdatei von SIC Laser PC wurde nicht gefunden. In den Einstellungen den Ordner laser.ezcad_dir prüfen.",
  "err.3": "Die Steuerkarte ließ sich nicht öffnen. USB-Kabel und Strom der XLbox prüfen, dann „Neu verbinden“.",
  "err.4": "Keine Steuerkarte gefunden. USB-Kabel und Strom der XLbox prüfen, dann „Neu verbinden“.",
  "err.hang": "Der Laser hat nicht geantwortet. „Neu verbinden“; hilft das nicht, das Programm neu starten.",
  "err.dllLoad": "MarkEzd.dll ließ sich nicht laden. Unter Einstellungen den Ordner von SIC Laser PC angeben (die DLL braucht ihre Begleitdateien dort) oder „Automatisch einrichten“ nutzen.",
  "err.generic": "„Neu verbinden“ versuchen. Die genaue Meldung steht unter „Technische Angaben“.",
  "err.unreachable": "Der Laserdienst läuft nicht. SickShitServer über das Symbol in der Taskleiste neu starten.",
  notReady: "Der Laser ist nicht verbunden. Oben auf „Verbinden“ tippen.",
  flowTitle: "Ablauf", stepLoad: "Laden", loaded: "Geladen", moreOpts: "Mehr Optionen", notMarkedYet: "Noch nicht markiert.",
  reloadQ: "Auftrag neu laden?", reloadBody: "Ausrichtung, geänderte Laserparameter und ausgeschaltete Stifte dieses Laufs gehen dabei verloren, ein laufendes Rotlicht endet.",
  reloadOk: "Neu laden", stepDoorHand: "Tür von Hand schließen", closeDoor: "Tür schließen",
  doorUnknown: "Türzustand unbekannt",
  btnStart: "START gedrückt, aber nicht markiert:", btnStop: "STOPP-Taste gedrückt.",
  btnStartDialog: "Erst das offene Fenster auf dem Bildschirm schließen (oder die Frage beantworten).",
  btnStartAck: "Der Druck gilt als Quittierung der Störung am Tastenkasten. Zum Markieren START noch einmal drücken.",
  btnStartNoPage: "Den geladenen Auftrag auf diesem Bildschirm öffnen.", btnStartNoJob: "Es ist kein Auftrag geladen.",
  btnStartDoor: "Die Tür ist offen.", btnStartNotReady: "Der Auftrag auf diesem Bildschirm ist nicht bereit zum Markieren.",
  ok: "OK", cancel: "Abbrechen", remarkTitle: "Nachmarkieren", remarkBody: "Der Grund wird im Verlauf gespeichert.",
  selected: "ausgewählt", clearSel: "Auswahl aufheben",
  tplAll: "Alle Vorlagen", tplNew: "Neue Vorlage hochladen",
  tplNewHint: "Eine .ezd aus SIC Laser PC oder ein exportiertes Vorlagenpaket (.zip). Geht auch, wenn der Laser nicht verbunden ist.",
  nameRule: "Buchstaben, Ziffern, - und _", tplNewVersion: "Neue Version hochladen", tplOpen: "Öffnen",
  tplActiveV: "Aktive Version", tplNewest: "Neueste Version", tplNone: "keine", fieldsCount: "Felder",
  tplStateActive: "aktiv", tplStateReady: "bereit zum Aktivieren", tplStateOpen: "noch {n} offen",
  tplEmpty: "Noch keine Vorlagen. Eine .ezd hochladen oder eine Testvorlage erzeugen.",
  tplStep1: "Datei", tplStep2: "Felder zuordnen", tplStep3: "Platten je Lauf", tplStep4: "Teiletypen", tplStep5: "Aktivieren",
  tplAdvanced: "Erweitert", tplAdvHints: "Hinweise: {n}", tplMoreTitle: "Weitere Funktionen", tplExtra: "Testvorlage und DXF",
  tplAdvancedHint: "Max. Länge, Pflicht und Art je Feld, Platten je Lauf, Stifte, DXF und Export. Für die meisten Vorlagen nicht nötig.",
  tplNotYetActive: "Noch nicht aktiv. Es fehlt:", tplActivatesOnSave: "Alles da: beim Speichern wird diese Version aktiv.",
  savedActivated: "Gespeichert und aktiviert", savedNotActive: "Gespeichert, aber noch nicht aktiv: oben steht, was fehlt.",
  tplVersion: "Version", tplDraft: "Entwurf", tplActiveIs: "aktiv: v{v}",
  reread: "Felder neu lesen", rereadDone: "Felder neu gelesen", added: "neu", removed: "entfernt",
  confirmVar: "Geprüft: keines dieser Textobjekte ist in SIC Laser PC ein Serien- oder Datumsobjekt.",
  fixedText: "Fester Text", fixedTextHint: "fester Text aus der .ezd", needConfirm: "Noch nicht bestätigt (Haken unter der Tabelle)",
  isVariable: "Wird von SIC Laser PC gefüllt (Serie/Datum): dort in normalen Text ändern",
  probFileMissing: "Die .ezd-Datei fehlt im Vorlagenordner.", probFileChanged: "Die .ezd wurde außerhalb des Portals geändert: als neue Version hochladen.",
  probFields: "Felder, denen in Schritt 2 noch etwas fehlt: {n}.",
  activatesWhenRead: "Wird automatisch aktiviert, sobald die Felder gelesen sind (wenn dann nichts mehr fehlt).",
  valuesChangedLive: "Die Werte dieses Auftrags wurden im Büro geändert. Markiert wird erst mit den neuen Werten.", loadAgain: "Neu laden",
  cellKept: "Der Wert bleibt stehen und wird nach dem Markieren noch einmal gesendet (oder Enter drücken).",
  saveActivate: "Speichern und aktivieren", unsaved: "Ungespeicherte Änderungen", saved: "Gespeichert", activated: "Aktiviert",
  readyToActivate: "Alles erledigt: diese Version kann aktiviert werden.", isActive: "Diese Version ist aktiv und wird in der Warteschlange benutzt.",
  olderActive: "Aktiv ist noch Version {v}. Sie wird ersetzt, sobald diese Version aktiv wird.",
  versions: "Versionen", partTypesNone: "Noch keinem Teiletyp zugeordnet.", example: "Text in der .ezd", partTypeAssign: "Teiletyp zuordnen",
  laserPanel: "Laser", testPanel: "Laser testen", ioPanel: "Anschlüsse einrichten (Tür, Tasten, Ausgänge)", testJob: "Testauftrag öffnen",
  testJobHint: "Öffnet einen Auftrag auf der Testvorlage (TAG = TEST, DN = DN50 PN40). Laden, Rotlicht und Markieren wie sonst; wird im Verlauf gespeichert. Nur auf einem Probeteil.",
  door: "Tür", doorNoInput: "Kein Tür-Eingang eingestellt. Unten bei „Anschlüsse einrichten“ → „Eingänge“ finden.",
  noDoorOut: "Kein Tür-Ausgang eingestellt. Unten bei „Anschlüsse einrichten“ → „Ausgang finden“ ermitteln.",
  inputs: "Eingänge", inputsHint: "Tür öffnen und schließen: das Feld, das wechselt (gelb umrandet), ist die Tür.",
  baseline: "Neu beginnen", useAsDoor: "Eingang {n} als Tür speichern", doorNowOpen: "Ist die Tür jetzt offen?",
  doorIsOpen: "Tür ist offen", doorIsClosed: "Tür ist zu",
  outputs: "Ausgang finden", outputsHint: "Schaltet einen Ausgang der Steuerkarte kurz ein, um den Tür-Ausgang zu finden. Tür frei halten.",
  outputBit: "Ausgang", duration: "Dauer", pulse: "Kurz einschalten", pulseConfirm: "Ausgang {n} für {ms} ms einschalten? Die Tür kann sich bewegen.",
  pulseAsk: "Hat Ausgang {n} die Tür geschlossen?", yesDoor: "Ja, das ist die Tür", noOther: "Nein",
  outputsNow: "Ausgänge jetzt", outputsOff: "Alle Ausgänge aus",
  outputsOffHint: "Schaltet alle 16 Ausgänge der Steuerkarte auf einmal aus, z. B. wenn ein Relais klickt. Auch Ausgänge, die an sein sollen (Tür halten, Absaugung), gehen aus. Ein laufendes Rotlicht geht aus.",
  outputsOffConfirm: "Alle 16 Ausgänge der Steuerkarte jetzt ausschalten? Tür frei halten.",
  outputsOffDone: "Alle Ausgänge aus. Ausgänge jetzt: {v}",
  savedRestart: "Gespeichert. Wirkt nach dem Neustart (Einstellungen → Jetzt neu starten).",
  details: "Technische Angaben", needIdle: "Erst verbinden.", onlyStationHere: "Nur am Laser-PC selbst möglich.",
  fieldsAfterRead: "Die Textobjekte erscheinen hier, sobald die Felder gelesen sind (Schritt 1).",
  laserIsError: "Der Laser meldet einen Fehler:", laserBusy: "Der Laser ist gerade beschäftigt ({s}): bitte nach dem Lauf noch einmal.",
  laserNeedsConnectOffice: "Dafür muss der Laser am Laser-PC verbunden sein.",
  notReadyOffice: "Der Laser ist nicht verbunden (das geht nur am Laser-PC). Vorlagen und Aufträge lassen sich weiter bearbeiten.",
  ownerHolds: "{name} hat den Laser. Vorlagen und Aufträge lassen sich weiter bearbeiten. Zum Lasern mit dem Portal: {name} schließen, dann „Verbinden“.",
  ownerHoldsOffice: "{name} hat am Laser-PC den Laser. Vorlagen und Aufträge lassen sich weiter bearbeiten; gelasert wird, sobald am Laser-PC wieder verbunden ist.",
  releasedBy: "Freigegeben von {by} {where} um {time} Uhr{job}.", releasedJob: " – {job} war geladen",
  releasedOffice: "im Büro", releasedStation: "am Laser-PC",
  releaseAsk: "Am Laser ist gerade {job} geladen{by}{red}. Freigeben nimmt der Station den Laser weg; dort muss danach neu verbunden und geladen werden.",
  releaseAskBy: " (von {by})", releaseAskRed: ", das Rotlicht ist an", releaseDo: "Trotzdem freigeben",
  laserNeedsConnect: "Dafür muss der Laser verbunden sein (oben „Verbinden“).",
  noPlateSize: "Noch keine Plattengröße. Nur nötig, um mehrere Platten in einem Lauf zu markieren.",
});
Object.assign(T.en, {
  "st.Offline": "Not connected", "st.Idle": "Ready", "st.Loaded": "Ready, job loaded", "st.Preview": "Red light on",
  "st.Marking": "Marking …", "st.Error": "Error", "st.unreachable": "Laser service not running", "st.noportal": "No connection to the portal",
  noPortal: "No connection to the portal (network, or the program ended). Still trying …",
  noAnswer: "No answer from the portal (network gone, or the program is restarting). Please try again in a moment.",
  pageFailed: "This page could not be loaded", tryAgain: "Try again",
  signedOutMsg: "Signed out (the session ended, or the user was changed). Please sign in again. What was typed in an open window is not saved.",
  "js.Open": "Open", "js.Marked": "Marked", "js.Failed": "Not finished", "js.Unknown": "Result unclear", "js.Cancelled": "Cancelled",
  "js.marked": "marked", "js.failed": "failed", "js.stopped": "stopped", "js.not_fired": "not fired",
  stop: "Stop", stopShort: "Stop", reconnect: "Reconnect", connectShort: "Connect", release: "Release (for SIC Laser PC)",
  "err.1": "SIC Laser PC or another EzCad program (CorFile, J8) holds the laser. Close it, then Reconnect.",
  "err.2": "SIC Laser PC's configuration file was not found. Check the folder laser.ezcad_dir in Settings.",
  "err.3": "The controller could not be opened. Check the XLbox's USB cable and power, then Reconnect.",
  "err.4": "No controller found. Check the XLbox's USB cable and power, then Reconnect.",
  "err.hang": "The laser did not answer. Reconnect; if that does not help, restart the program.",
  "err.dllLoad": "MarkEzd.dll could not be loaded. In Settings, give the SIC Laser PC folder (the DLL needs its companion files there), or use Set up automatically.",
  "err.generic": "Try Reconnect. The exact message is under Technical details.",
  "err.unreachable": "The laser service is not running. Restart SickShitServer from its taskbar icon.",
  notReady: "The laser is not connected. Tap Connect at the top.",
  flowTitle: "Steps", stepLoad: "Load", loaded: "Loaded", moreOpts: "More options", notMarkedYet: "Not marked yet.",
  reloadQ: "Load the job again?", reloadBody: "The alignment, changed laser settings and pens switched off for this run are lost, and a running red light ends.",
  reloadOk: "Load again", stepDoorHand: "Close the door by hand", closeDoor: "Close door",
  doorUnknown: "Door state unknown",
  btnStart: "START pressed, but not marked:", btnStop: "STOP button pressed.",
  btnStartDialog: "Close the window open on the screen first (or answer the question).",
  btnStartAck: "This press counts as the acknowledgement of the fault on the button box. Press START again to mark.",
  btnStartNoPage: "Open the loaded job on this screen.", btnStartNoJob: "No job is loaded.",
  btnStartDoor: "The door is open.", btnStartNotReady: "The job on this screen is not ready to mark.",
  ok: "OK", cancel: "Cancel", remarkTitle: "Re-mark", remarkBody: "The reason is kept in the history.",
  selected: "selected", clearSel: "Clear selection",
  tplAll: "All templates", tplNew: "Upload a new template",
  tplNewHint: "An .ezd from SIC Laser PC, or an exported template package (.zip). Works with the laser not connected.",
  nameRule: "Letters, digits, - and _", tplNewVersion: "Upload a new version", tplOpen: "Open",
  tplActiveV: "Active version", tplNewest: "Newest version", tplNone: "none", fieldsCount: "Fields",
  tplStateActive: "active", tplStateReady: "ready to activate", tplStateOpen: "{n} still open",
  tplEmpty: "No templates yet. Upload an .ezd or create a test template.",
  tplStep1: "File", tplStep2: "Map the fields", tplStep3: "Plates per run", tplStep4: "Part types", tplStep5: "Activate",
  tplAdvanced: "Advanced", tplAdvHints: "Hints: {n}", tplMoreTitle: "More functions", tplExtra: "Test template and DXF",
  tplAdvancedHint: "Max. length, required and kind per field, plates per run, pens, DXF and export. Not needed for most templates.",
  tplNotYetActive: "Not active yet. Missing:", tplActivatesOnSave: "All set: saving makes this version active.",
  savedActivated: "Saved and activated", savedNotActive: "Saved, but not active yet: what is missing is listed at the top.",
  tplVersion: "Version", tplDraft: "draft", tplActiveIs: "active: v{v}",
  reread: "Read fields again", rereadDone: "Fields read again", added: "new", removed: "removed",
  confirmVar: "Checked: none of these text objects is a serial or date object in SIC Laser PC.",
  fixedText: "Fixed text", fixedTextHint: "fixed text from the .ezd", needConfirm: "Not confirmed yet (tick below the table)",
  isVariable: "Filled by SIC Laser PC (serial/date): change it to plain text there",
  probFileMissing: "The .ezd file is missing from the template folder.", probFileChanged: "The .ezd was changed outside the portal: upload it as a new version.",
  probFields: "Fields that still need something in step 2: {n}.",
  activatesWhenRead: "It is activated by itself once its fields are read (if nothing else is missing then).",
  valuesChangedLive: "The values of this job were changed in the office. It is only marked with the new values.", loadAgain: "Load again",
  cellKept: "The value stays and is sent again after the mark (or press Enter).",
  saveActivate: "Save and activate", unsaved: "Unsaved changes", saved: "Saved", activated: "Activated",
  readyToActivate: "All done: this version can be activated.", isActive: "This version is active and used by the queue.",
  olderActive: "Version {v} is still active. It is replaced as soon as this version becomes active.",
  versions: "Versions", partTypesNone: "Not assigned to a part type yet.", example: "Text in the .ezd", partTypeAssign: "Assign part type",
  laserPanel: "Laser", testPanel: "Test the laser", ioPanel: "Set up the wiring (door, buttons, outputs)", testJob: "Open a test job",
  testJobHint: "Opens a job on the test template (TAG = TEST, DN = DN50 PN40). Load, red light and mark as usual; kept in the history. Scrap part only.",
  door: "Door", doorNoInput: "No door input set. Find it below: Set up the wiring → Inputs.",
  noDoorOut: "No door output set. Find it below: Set up the wiring → Find an output.",
  inputs: "Inputs", inputsHint: "Open and close the door: the box that changes (yellow outline) is the door.",
  baseline: "Start again", useAsDoor: "Save input {n} as the door", doorNowOpen: "Is the door open now?",
  doorIsOpen: "Door is open", doorIsClosed: "Door is closed",
  outputs: "Find an output", outputsHint: "Switches one controller output on briefly, to find the door output. Keep the door clear.",
  outputBit: "Output", duration: "Duration", pulse: "Switch on briefly", pulseConfirm: "Switch output {n} on for {ms} ms? The door may move.",
  pulseAsk: "Did output {n} close the door?", yesDoor: "Yes, that is the door", noOther: "No",
  outputsNow: "Outputs now", outputsOff: "All outputs off",
  outputsOffHint: "Switches all 16 controller outputs off at once, e.g. when a relay keeps clicking. Outputs that should be on (holding the door, extraction) go off too. A running red light ends.",
  outputsOffConfirm: "Switch all 16 controller outputs off now? Keep the door clear.",
  outputsOffDone: "All outputs off. Outputs now: {v}",
  savedRestart: "Saved. Takes effect after the restart (Settings → Restart now).",
  details: "Technical details", needIdle: "Connect first.", onlyStationHere: "Only at the laser PC itself.",
  fieldsAfterRead: "The text objects appear here once the fields are read (step 1).",
  laserIsError: "The laser reports an error:", laserBusy: "The laser is busy ({s}): please try again after the run.",
  laserNeedsConnectOffice: "The laser must be connected at the laser PC for this.",
  notReadyOffice: "The laser is not connected (that is done at the laser PC). Templates and orders can still be edited.",
  ownerHolds: "{name} has the laser. Templates and orders can still be edited. To laser with the portal: close {name}, then Connect.",
  ownerHoldsOffice: "{name} has the laser at the laser PC. Templates and orders can still be edited; marking works once the laser PC connects again.",
  releasedBy: "Released by {by} {where} at {time}{job}.", releasedJob: " – {job} was loaded",
  releasedOffice: "in the office", releasedStation: "at the laser PC",
  releaseAsk: "{job} is loaded at the laser right now{by}{red}. Releasing takes the laser away from the station; it has to connect and load again there.",
  releaseAskBy: " (by {by})", releaseAskRed: ", the red light is on", releaseDo: "Release anyway",
  laserNeedsConnect: "The laser must be connected (Connect at the top).",
  noPlateSize: "No plate size yet. Only needed to mark several plates in one run.",
});

/* Texts of the planning board (template and laser date per order, nested queue, change log). */
Object.assign(T.de, {
  orderNo: "Auftragsnr.", orderOpt: "Auftragsnr. (optional)", eg: "z. B. {v}", emptyGives: "leer = {v}", partOpt: "Teil (optional)", laserDate: "Laserdatum", tplPick: "Vorlage wählen …", noneOpt: "— keine —", byPartOpt: "nach Teiletyp ({tpl})", byPartMany: "nach Teiletyp",
  psWait: "wartet", psWaitHint: "Noch nicht markiert: steht in der Warteschlange.", psMarked: "markiert",
  psFailed: "nicht fertig markiert", psUnknown: "Ergebnis unklar", psClosed: "erledigt",
  psClosedHint: "Von Hand als erledigt abgelegt, ohne Markieren: nicht in der Warteschlange.", openJob: "Markierauftrag öffnen",
  closeHint: "Als erledigt ablegen (ohne Markieren)", reopenHint: "Wieder öffnen (zurück in die Warteschlange)",
  newBtn: "Auftrag", addRow: "Position hinzufügen", delRow: "Zeile entfernen", duplicate: "Duplizieren",
  duplicated: "Kopiert als Position {pos}.",
  doneMarked: "Markiert", doneRunMarked: "Lauf markiert", doneBy: "{when} von {who}", doneUnloaded: "Der Auftrag ist vom Laser genommen: START markiert ihn nicht noch einmal.",
  nextPos: "Nächste Position", toList: "Zur Liste", redoLink: "Nachmarkieren …",
  noPart: "— kein Teil —", newPart: "Neues Teil …",
  bumped: "{ref} → Lauf {n} (Lauf war voll)",
  "fld.status": "Status", "fld.part_type": "Teiletyp", "fld.template_name": "Vorlage", "fld.laser_date": "Laserdatum",
  "fld.values": "Werte", "fld.open": "offen", "fld.create": "angelegt", "fld.delete": "gelöscht", "fld.move": "verschoben",
  "fld.template": "Vorlage", "fld.add": "in Warteschlange", "fld.remove": "aus Warteschlange", "fld.reset": "Reihenfolge zurückgesetzt",
  "fld.run": "Lauf angelegt", "fld.refs": "Positionen", "fld.runs": "Lauf", "fld.positions": "Positionen", "fld.positions added": "Positionen dazu",
  "fld.cancel_jobs": "Markieraufträge abgebrochen", "fld.once_template_name": "Vorlage, einmalig", "fld.import": "Import", "area.laser": "Laser", "area.camera": "Kamera",
  loadedRun: "Lauf #{id} · {n} Platten", loadedJob: "Auftrag #{id}", openLoaded: "Geladenen Auftrag öffnen",
  takeOverTitle: "Laser ist belegt", takeOver: "Übernehmen",
  replaceQ: "Geladenen Auftrag ersetzen?", replaceOk: "Ersetzen",
  replaceBody: "Auf dem Laser ist {job} geladen. Beim Ersetzen gehen Ausrichtung, geänderte Laserparameter und ausgeschaltete Stifte dieses Laufs verloren.",
  posExistQ: "Positionen überschreiben?", posExistOk: "Überschreiben",
  posExistBody: "Diese Positionen gibt es schon: {refs}. Beim Überschreiben werden ihre Werte durch die aus diesem Fenster ersetzt.",
  takeOverBody: "Auf dem Laser ist {job} von {by} geladen (seit {at}). Übernehmen? Dann kann {by} diesen Auftrag erst nach erneutem Laden markieren.",
  takeOverUnknown: "Auf dem Laser ist {job} geladen (vor dem Neustart des Programms, von wem ist nicht bekannt). Übernehmen?",
  badNumber: "Keine gültige Zahl im Feld {f} (Komma statt Punkt?). Nichts gespeichert.",
  dlgClose: "Schließen", orderStatus: "Status", allStatus: "alle Status", "os.review": "In Prüfung", "os.hold": "Zurückgestellt",
  "os.ready": "Bereit zum Lasern", "os.progress": "In Arbeit", "os.done": "Erledigt",
  osHint: "Nur „Bereit zum Lasern“ und „In Arbeit“ stehen in der Warteschlange. In Arbeit und Erledigt setzt das Markieren selbst.",
  valMissing: "fehlt", editVals: "Werte bearbeiten", editValsTitle: "Werte von {ref}",
  editValsBody: "Oben die Felder der Vorlage {tpl}, darunter weitere Werte der Position.", runMissing: "{n} mit fehlenden Werten",
  partMixed: "verschiedene", tplOfOrder: "wie Auftrag", missingCols: "Gespeichert. Für diese Vorlage fehlt noch: {cols}",
  needOrderNo: "Bitte eine Auftragsnummer eingeben.", colsAfterTpl: "Die Spalten kommen aus der Vorlage: erst eine Vorlage wählen.",
  partTplHint: "Für dieses Teil gibt es keine Vorlage: alle Vorlagen stehen zur Wahl.", removeAssign: "Zuordnung entfernen",
  changes: "Änderungen", orderChanges: "Änderungen am Auftrag", noChanges: "Keine Änderungen.", noHistory: "Keine Markierungen für diese Auswahl.",
  ordersCut: "Nur die ersten {n} Positionen (nach Auftragsnummer); es gibt mehr. Über die Suche eingrenzen.",
  historyCut: "Die neuesten {n} Einträge; es gibt mehr. Filter eingrenzen oder die CSV-Datei laden (sie enthält alle).",
  tabMarks: "Markierungen", tabChanges: "Änderungen", area: "Bereich", subject: "Gegenstand", field: "Feld", oldNew: "Alt → neu",
  "area.order": "Auftrag", "area.queue": "Warteschlange", "area.template": "Vorlage", "area.user": "Benutzer", "area.setting": "Einstellung", "area.job": "Markierauftrag",
  planRun: "Lauf {n}", planPlate1: "1 Platte", planPlates: "{k} Platten", planFull: "voll", planFree: "noch {n} frei", planPos: "{n} Pos.", runOne: "Lauf", runMany: "Läufe", planCap: "{c} Platten je Lauf", planCap1: "1 Platte je Lauf",
  noTplGroup: "Ohne Vorlage", noTplGroupHint: "Diese Positionen haben noch keine Vorlage: auf eine Vorlage ziehen oder über ⋯ eine wählen.",
  noPlateRun: "Plattengröße fehlt (Vorlagen → Schritt 4): jede Position ist ein eigener Lauf.",
  splitOf: "{k} von {n} Pos.", byHand: "von Hand", overdue: "überfällig", todayDue: "heute", noDate: "ohne Datum",
  onceBadge: "nur diese Markierung", ownTplBadge: "eigene Vorlage", moveUp: "Nach oben", moveDown: "Nach unten", more: "Mehr",
  queueHint: "Position antippen, um sie zu markieren. Am ⠿ ziehen, um die Reihenfolge zu ändern.",
  dragHint: "Ziehen: in einen anderen Lauf (auch mit anderer Vorlage)",
  dragRunHint: "Ziehen: Lauf nach oben oder unten", runUp: "Lauf nach oben", runDown: "Lauf nach unten",
  runMoveSearch: "Läufe bei aktiver Suche nicht verschieben: erst die Suche leeren.",
  resetOrder: "Reihenfolge zurücksetzen", removeFromQueue: "Aus Warteschlange entfernen",
  removeConfirm: "{n} Position(en) aus der Warteschlange entfernen? Der Auftrag selbst bleibt erhalten und kann über die Suche wieder hinzugefügt werden.",
  otherTpl: "Andere Vorlage …", changeTplTitle: "Vorlage ändern", itemMenu: "Position {ref}",
  scopeTitle: "Vorlage ändern: {tpl}", scopeBody: "Gilt die neue Vorlage nur für die nächste Markierung, oder wird sie für den Auftrag gespeichert?",
  scopeOnce: "Nur für diese Markierung", scopeOrder: "Für den Auftrag speichern",
  scopeMissing: "Die Vorlage braucht noch diese Werte (sie werden an der Position gespeichert):",
  notEditable: "Positionen aus der Firmendatenbank bekommen hier keine neuen Werte, die Vorlage passt nicht: {refs}",
  stale: "Die Warteschlange wurde inzwischen geändert und ist neu geladen. Bitte noch einmal.",
  addToQueue: "In Warteschlange", notInQueue: "Gefunden, aber nicht in der Warteschlange",
  mixedGroups: "Die ausgewählten Positionen haben verschiedene Vorlagen. Bitte nur Positionen einer Vorlage auswählen.",
  noTplItem: "Diese Position hat keine Vorlage. Über ⋯ eine Vorlage wählen.", toGroupNoTpl: "„Ohne Vorlage“ ist kein Ziel: bitte eine Vorlage wählen.",
});
Object.assign(T.en, {
  orderNo: "Order no.", orderOpt: "Order no. (optional)", eg: "e.g. {v}", emptyGives: "empty = {v}", partOpt: "Part (optional)", laserDate: "Laser date", tplPick: "Choose a template …", noneOpt: "— none —", byPartOpt: "by part type ({tpl})", byPartMany: "by part type",
  psWait: "waiting", psWaitHint: "Not marked yet: in the queue.", psMarked: "marked",
  psFailed: "not finished", psUnknown: "result unclear", psClosed: "done",
  psClosedHint: "Set aside as done by hand, without marking: not in the queue.", openJob: "Open the marking job",
  closeHint: "Set aside as done (without marking)", reopenHint: "Open again (back into the queue)",
  newBtn: "Order", addRow: "Add position", delRow: "Remove row", duplicate: "Duplicate",
  duplicated: "Copied as position {pos}.",
  doneMarked: "Marked", doneRunMarked: "Run marked", doneBy: "{when} by {who}", doneUnloaded: "The job is off the laser: START does not mark it again.",
  nextPos: "Next position", toList: "Back to the list", redoLink: "Re-mark …",
  noPart: "— no part —", newPart: "New part …",
  bumped: "{ref} → run {n} (the run was full)",
  "fld.status": "Status", "fld.part_type": "Part", "fld.template_name": "Template", "fld.laser_date": "Laser date",
  "fld.values": "Values", "fld.open": "open", "fld.create": "created", "fld.delete": "deleted", "fld.move": "moved",
  "fld.template": "Template", "fld.add": "into the queue", "fld.remove": "out of the queue", "fld.reset": "order reset",
  "fld.run": "run created", "fld.refs": "positions", "fld.runs": "run", "fld.positions": "positions", "fld.positions added": "positions added",
  "fld.cancel_jobs": "marking jobs cancelled", "fld.once_template_name": "template, once", "fld.import": "import", "area.laser": "Laser", "area.camera": "Camera",
  loadedRun: "Run #{id} · {n} plates", loadedJob: "Job #{id}", openLoaded: "Open the loaded job",
  takeOverTitle: "The laser is in use", takeOver: "Take over",
  replaceQ: "Replace the loaded job?", replaceOk: "Replace",
  replaceBody: "{job} is loaded on the laser. Replacing it loses the alignment, changed laser settings and pens switched off for this run.",
  posExistQ: "Overwrite positions?", posExistOk: "Overwrite",
  posExistBody: "These positions already exist: {refs}. Overwriting replaces their values with the ones from this window.",
  takeOverBody: "{job} is loaded on the laser by {by} (since {at}). Take over? Then {by} can only mark it after loading it again.",
  takeOverUnknown: "{job} is loaded on the laser (from before the program restarted; by whom is not known). Take over?",
  badNumber: "Not a valid number in field {f} (comma instead of point?). Nothing saved.",
  dlgClose: "Close", orderStatus: "Status", allStatus: "all statuses", "os.review": "In review", "os.hold": "On hold",
  "os.ready": "Ready to laser", "os.progress": "In progress", "os.done": "Done",
  osHint: "Only “Ready to laser” and “In progress” are in the queue. Marking sets In progress and Done by itself.",
  valMissing: "missing", editVals: "Edit values", editValsTitle: "Values of {ref}",
  editValsBody: "First the fields of template {tpl}, then other values of the position.", runMissing: "{n} with missing values",
  partMixed: "mixed", tplOfOrder: "as order", missingCols: "Saved. This template still needs: {cols}",
  needOrderNo: "Please enter an order number.", colsAfterTpl: "The columns come from the template: choose a template first.",
  partTplHint: "This part has no template: all templates are offered.", removeAssign: "Remove assignment",
  changes: "Changes", orderChanges: "Changes to the order", noChanges: "No changes.", noHistory: "No marks for this selection.",
  ordersCut: "Only the first {n} positions (by order number); there are more. Narrow it with the search.",
  historyCut: "The newest {n} entries; there are more. Narrow the filter or download the CSV (it has all of them).",
  tabMarks: "Markings", tabChanges: "Changes", area: "Area", subject: "Subject", field: "Field", oldNew: "Old → new",
  "area.order": "Order", "area.queue": "Queue", "area.template": "Template", "area.user": "User", "area.setting": "Setting", "area.job": "Marking job",
  planRun: "Run {n}", planPlate1: "1 plate", planPlates: "{k} plates", planFull: "full", planFree: "{n} free", planPos: "{n} pos.", runOne: "run", runMany: "runs", planCap: "{c} plates per run", planCap1: "1 plate per run",
  noTplGroup: "No template", noTplGroupHint: "These positions have no template yet: drag them onto a template or choose one with ⋯.",
  noPlateRun: "Plate size missing (Templates → step 4): every position is a run of its own.",
  splitOf: "{k} of {n} pos.", byHand: "by hand", overdue: "overdue", todayDue: "today", noDate: "no date",
  onceBadge: "this marking only", ownTplBadge: "own template", moveUp: "Move up", moveDown: "Move down", more: "More",
  queueHint: "Tap a position to mark it. Drag by ⠿ to change the order.",
  dragHint: "Drag: into another run (also one with another template)",
  dragRunHint: "Drag: run up or down", runUp: "Run up", runDown: "Run down",
  runMoveSearch: "Runs cannot be moved while searching: clear the search first.",
  resetOrder: "Reset order", removeFromQueue: "Remove from queue",
  removeConfirm: "Remove {n} position(s) from the queue? The order itself stays and can be added again through the search.",
  otherTpl: "Other template …", changeTplTitle: "Change template", itemMenu: "Position {ref}",
  scopeTitle: "Change template: {tpl}", scopeBody: "Does the new template apply to the next marking only, or is it saved for the order?",
  scopeOnce: "This marking only", scopeOrder: "Save for the order",
  scopeMissing: "The template needs these values too (they are saved on the position):",
  notEditable: "Company-database positions cannot get new values here, the template does not fit: {refs}",
  stale: "The queue was changed meanwhile and has been reloaded. Please try again.",
  addToQueue: "Add to queue", notInQueue: "Found, but not in the queue",
  mixedGroups: "The selected positions have different templates. Please select positions of one template only.",
  noTplItem: "This position has no template. Choose one with ⋯.", toGroupNoTpl: "“No template” is not a target: please choose a template.",
});
/* Template upload naming, layout warnings, DXF import. */
Object.assign(T.de, {
  renamedToast: "Unbenannte Textobjekte haben Namen bekommen: {names}. Sie können jetzt gefüllt werden.",
  renamedNote: "Beim Lesen benannt (in der .ezd dieser Version gespeichert): {names}.", originalKept: "Die Datei wie hochgeladen liegt daneben als {file}.",
  namingFailed: "Unbenannte Textobjekte konnten nicht benannt werden: {msg}",
  layoutWarn: "Hinweise zur Lage", layoutWarnHint: "Nur Hinweise: die Vorlage kann trotzdem aktiviert werden.",
  "w.outside_field": "{obj} liegt außerhalb des Linsenfelds {fw} × {fh} mm (x {x0} … {x1}, y {y0} … {y1} mm).",
  "w.larger_than_plate": "Das Layout ist {w} × {h} mm groß, größer als die Platte ({pw} × {ph} mm).",
  "w.run_outside_field": "Bei {cols} × {rows} Platten je Lauf liegt die letzte Platte außerhalb des Linsenfelds.",
  "w.no_units": "Die Zeichnung hat keine Einheit ($INSUNITS 0): wird als mm gelesen.",
  "w.units": "Die Zeichnung ist in {unit}. Liest EzCad die Zahlen als mm, ergibt Maßstab {ratio} die echte Größe.",
  "w.text": "EzCad lässt Texte oft weg oder zeichnet sie in anderer Schrift ({types}): im CAD-Programm in Konturen/Kurven umwandeln.",
  "w.spline": "Manche Splines lässt EzCad weg oder nähert sie an ({types}): besser in Polylinien umwandeln.",
  "w.annotation": "Bemaßungen und Hinweislinien lässt EzCad meist weg ({types}).",
  "w.fill": "Füllungen lässt EzCad weg oder schraffiert sie nicht ({types}).",
  "w.image": "Bilder lässt EzCad weg ({types}).", "w.solid3d": "3D-Objekte lässt EzCad weg ({types}).",
  "w.blocks": "{n} Blockreferenz(en): EzCad löst sie evtl. anders auf.",
  "w.repaired": "Die Datei hatte {n} Fehler, beim Lesen repariert.",
  "w.huge": "Die Zeichnung ist {w} × {h} mm groß: falsche Einheit oder Maßstab?",
  "w.tiny": "Die Zeichnung ist nur {w} × {h} mm groß: falsche Einheit oder Maßstab?",
  "w.preview_cut": "Die Vorschau zeigt nur einen Teil der Zeichnung (sehr viele Punkte).",
  "w.pen_unused": "Stift {pen} wird in der Basisvorlage nicht benutzt (benutzt: {pens}).",
  "w.base_unmeasured": "Die Größen der Basisvorlage sind nicht bekannt: dort „Felder neu lesen“ mit verbundenem Laser.",
  unnamedObj: "Ein Objekt ohne Namen", theDrawing: "Die Zeichnung", objName: "Objekt {n}",
  dxfTitle: "DXF in eine Vorlage übernehmen", dxfCard: "Aus DXF",
  dxfHint: "Eine Basisvorlage (mit eingestellten Stiften und Textfeldern) und eine .dxf wählen: der Laser-PC fügt die Zeichnung als ein Objekt hinzu und speichert eine neue Vorlagenversion. Prüfen geht ohne Laser.",
  dxfBase: "Basisvorlage", dxfFile: ".dxf-Datei", dxfX: "X mm", dxfY: "Y mm", dxfAlign: "Bezugspunkt", dxfScale: "Maßstab",
  dxfScaleHint: "leer = 1 (bei Zoll-Zeichnungen 25,4)", dxfPen: "Stift", dxfHatch: "Schraffieren",
  dxfTarget: "Als Vorlage", dxfTargetHint: "leer = neue Version der Basisvorlage", dxfObj: "Objektname", dxfObjHint: "leer = DXF1, DXF2 …",
  dxfCheck: "Prüfen", dxfCreate: "Neue Vorlagenversion erzeugen", dxfNoWarn: "Keine Hinweise.",
  dxfInfo: "{n} Objekte, {w} × {h} mm nach Maßstab, Einheit {unit}, DXF {ver}.", dxfDone: "Erzeugt: {name} v{v}",
  edBtn: "Bearbeiten", edTitle: "Vorlage bearbeiten",
  edHint: "Kleine Änderungen ohne SIC Laser PC. Gespeichert wird eine neue Version (v{v}); diese Version bleibt, wie sie ist. Die Vorschau geht ohne Laser, Speichern braucht den verbundenen Laser. Nur „Inhalt“ geändert: gilt sofort für diese Version, ohne Laser.",
  edName: "Name", edText: "Text", edX: "Mitte X", edY: "Mitte Y", edW: "Breite", edH: "Höhe", edTurn: "Drehen °", edPen: "Stift", edDel: "Löschen",
  edKeepRatio: "Seitenverhältnis beibehalten", edUnnamed: "ohne Namen – erst einen Namen geben",
  edMapped: "Nur Beispiel: beim Markieren kommt der Wert aus {src}", edNotText: "kein Text",
  edMode: "Inhalt", edModeFixed: "fest", edModeReq: "variabel · Pflicht", edModeOpt: "variabel · optional",
  edModeGraphic: "Grafik · fest", edSrcPh: "Quellspalte",
  edModeHint: "Inhalt: fest = wird gelasert wie hier eingetragen, an der Station nicht änderbar. Variabel = der Wert kommt beim Markieren aus dem Auftrag (Quellspalte); Pflicht muss gefüllt sein, optional darf leer bleiben (dann wird nichts gelasert). Darunter: Standardwert, Einheit(en) und feste Breite.",
  edModeNeedsName: "Erst einen Namen geben, dann kann das Objekt variabel werden.",
  edSrcMissing: "{name}: variabel braucht eine Quellspalte.",
  "op.field_fixed": "{name}: fester Text", "op.field_var": "{name}: variabel aus {src}, {req}",
  edReqWord: "Pflicht", edOptWord: "optional",
  edDefIs: "Standard „{v}“", edUnitsAre: "Einheit {v}", edFitIs: "Breite fest {v} mm",
  edFieldsNow: "Inhalt und Quellspalte gelten ohne Laser sofort für diese Version (wie Schritt 2 der Vorlage).",
  edFieldsSaved: "Gespeichert: Inhalt der Felder in {name} v{v}.", edFieldsFailed: "Neue Version gespeichert, aber der Inhalt der Felder nicht: {msg}",
  edAdd: "Text hinzufügen", edAddH: "Höhe mm", edAddBtn: "Hinzufügen", edAdded: "neu",
  edAddHint: "Schrift wie in SIC Laser PC für neue Texte eingestellt. Ein Platzhalter wie {seriennr} wird zur Zuordnung; sonst ist es fester Text.",
  edNoChanges: "Noch keine Änderungen.", edChanges: "{n} Änderung(en)", edSave: "Als neue Version speichern", edReset: "Zurücksetzen",
  edDone: "Gespeichert als {name} v{v}. Prüfen, dann dort Speichern zum Aktivieren.",
  edApprox: "Größen von geändertem, gedrehtem und neuem Text sind in der Vorschau geschätzt, genau erst nach dem Speichern.", edNoSizes: "Die Objekte dieser Version sind noch nicht vermessen: Laser verbinden und Felder neu lesen.",
  "op.name": "Objekt {i} heißt jetzt {to}", "op.rename": "{name} heißt jetzt {to}", "op.text": "{name}: Text „{text}“",
  "op.move": "{name} verschoben um {dx} / {dy} mm", "op.rotate": "{name} gedreht um {angle}°", "op.scale": "{name} skaliert ×{sx} / ×{sy}",
  "op.pen": "{name}: Stift {pen}", "op.delete": "{name} gelöscht", "op.add_text": "Text {name} „{text}“ neu bei {x} / {y} mm",
  "op.pen_set": "Stift {pen}: {values}",
  edPensTitle: "Stifte (Laserparameter)", edPensHint: "Ein Stift gilt für alle Objekte, die ihn benutzen: wer nur ein Objekt anders lasern will, gibt ihm oben zuerst einen eigenen Stift. Wird in der neuen Version gespeichert; die übrigen Einstellungen des Stifts bleiben.",
  edPensOff: "Stifte ändern ist an diesem Laser ausgeschaltet (laser.pen_adjust, erst nach dem Stift-Schritt des Smoke-Tests): Speichern mit geänderten Stiften wird abgelehnt.",
  edPenAsFile: "wie .ezd", edPenNewHint: "„neu“: in dieser Vorlage bisher von keinem Objekt benutzt. Die Werte sind hier noch nicht bekannt; leere Felder bleiben, wie der Stift in der .ezd steht.",
  edCheckNote: "Nach dem Speichern liest der Laser-PC die neue Datei zurück und vergleicht sie mit dieser Version: hat die DLL noch etwas anderes verändert, wird die Datei verworfen.",
  dxfAddBtn: "DXF hinzufügen", dxfPensUsed: "In der Basisvorlage benutzte Stifte: {pens}", dxfPensUnknown: "Benutzte Stifte unbekannt.",
  dxfChooseFile: "Bitte eine .dxf-Datei wählen.", unitNone: "keine",
  "al.0": "unten links", "al.1": "unten Mitte", "al.2": "unten rechts", "al.3": "rechts Mitte", "al.4": "oben rechts",
  "al.5": "oben Mitte", "al.6": "oben links", "al.7": "links Mitte", "al.8": "Mitte",
  pensTitle: "Stifte (Laserparameter)", pensHint: "Aus der .ezd dieser Version, eingestellt in SIC Laser PC. Am Laser lassen sie sich für einen Lauf in den Bereichen unten ändern; die .ezd bleibt dabei unverändert.",
  pensUnknown: "Die Stifte dieser Version sind noch nicht gelesen: „Felder neu lesen“ mit verbundenem Laser.",
  pensNone: "Keine Stifte bekannt.", penCol: "Stift", penName: "Name", penObjects: "Objekte", penOff: "aus",
  "pp.power": "Leistung %", "pp.speed": "Geschw. mm/s", "pp.freq": "Frequenz kHz", "pp.q_pulse": "Q-Puls µs",
  "pp.loops": "Durchläufe", "pp.jump_speed": "Sprung mm/s",
  pensChanged: "Gegenüber v{v} geändert: {list}.", pensSame: "Gleich wie v{v}.", penNew: "neu",
  penUnnamed: "{n} Objekt(e) ohne Namen", "w.pen_disabled": "Stift {pen} ist in der .ezd ausgeschaltet: {objs} werden nicht markiert.",
  penWas: "vorher {v}",
  penLimTitle: "Am Laser für einen Lauf änderbar", penLimHint: "Bereich von–bis je Einstellung; leer = nicht änderbar. Gilt nur, wenn die Stiftänderung am Laser eingeschaltet ist (laser.pen_adjust).",
  penLimSave: "Bereiche speichern", penLimSaved: "Bereiche gespeichert.", penFrom: "von", penTo: "bis",
  pensBtn: "Laserparameter …", pensTitle2: "Laserparameter für diesen Lauf", pensDlgHint: "Gilt nur für diesen Lauf: beim nächsten Laden gelten wieder die Werte der Vorlage. Das Rotlicht geht dabei aus.",
  pensApply: "Übernehmen", pensReset: "Vorlage-Werte", pensCancel: "Abbrechen", pensSet: "Laserparameter übernommen.",
  penRangeMsg: "Stift {pen}: {what} muss zwischen {lo} und {hi} {unit} liegen.",
  pensTpl: "Vorlage {v}", pensRange: "{lo} – {hi}", pensChangedRun: "Laser angepasst: {list}", pensOffLaser: "Stiftänderung ist an diesem Laser ausgeschaltet.",
  objBarcode: "Barcode", objFont: "{font}, {h} mm hoch, {w} mm breit",
  "ow.barcode_as_text": "{obj} ist in der .ezd ein Barcode, hier aber „text“: datamatrix oder qr wählen, damit die Länge gegen die Kapazität des Codes geprüft wird.",
  "ow.font_unknown": "{obj} nutzt die Schrift „{font}“, die SIC Laser PC auf diesem Laser nicht kennt: beim Lasern fehlt sie (Fehler NOFINDFONT) oder wird ersetzt.",
});
Object.assign(T.en, {
  renamedToast: "Unnamed text objects were given names: {names}. They can be filled now.",
  renamedNote: "Named when read (saved in this version's .ezd): {names}.", originalKept: "The file as uploaded is kept next to it as {file}.",
  namingFailed: "Unnamed text objects could not be named: {msg}",
  layoutWarn: "Layout notes", layoutWarnHint: "Notes only: the template can still be activated.",
  "w.outside_field": "{obj} lies outside the {fw} × {fh} mm lens field (x {x0} … {x1}, y {y0} … {y1} mm).",
  "w.larger_than_plate": "The layout is {w} × {h} mm, larger than the plate ({pw} × {ph} mm).",
  "w.run_outside_field": "With {cols} × {rows} plates per run the last plate lies outside the lens field.",
  "w.no_units": "The drawing has no units ($INSUNITS 0): read as mm.",
  "w.units": "The drawing is in {unit}. If EzCad reads the numbers as mm, scale {ratio} gives its true size.",
  "w.text": "EzCad often drops texts or draws them in another font ({types}): convert them to outlines/curves in the CAD program.",
  "w.spline": "EzCad drops or approximates some splines ({types}): better convert them to polylines.",
  "w.annotation": "EzCad usually drops dimensions and leaders ({types}).",
  "w.fill": "EzCad drops fills or does not hatch them ({types}).",
  "w.image": "EzCad drops images ({types}).", "w.solid3d": "EzCad drops 3D objects ({types}).",
  "w.blocks": "{n} block reference(s): EzCad may resolve them differently.",
  "w.repaired": "The file had {n} error(s), repaired while reading.",
  "w.huge": "The drawing is {w} × {h} mm: wrong units or scale?",
  "w.tiny": "The drawing is only {w} × {h} mm: wrong units or scale?",
  "w.preview_cut": "The preview shows only part of the drawing (very many points).",
  "w.pen_unused": "Pen {pen} is not used in the base template (used: {pens}).",
  "w.base_unmeasured": "The base template's sizes are not known: “Read fields again” there with the laser connected.",
  unnamedObj: "An unnamed object", theDrawing: "The drawing", objName: "Object {n}",
  dxfTitle: "Take a DXF into a template", dxfCard: "From DXF",
  dxfHint: "Choose a base template (with its tuned pens and text fields) and a .dxf: the laser PC adds the drawing as one object and saves a new template version. Checking works without the laser.",
  dxfBase: "Base template", dxfFile: ".dxf file", dxfX: "X mm", dxfY: "Y mm", dxfAlign: "Reference point", dxfScale: "Scale",
  dxfScaleHint: "empty = 1 (25.4 for inch drawings)", dxfPen: "Pen", dxfHatch: "Hatch",
  dxfTarget: "As template", dxfTargetHint: "empty = new version of the base template", dxfObj: "Object name", dxfObjHint: "empty = DXF1, DXF2 …",
  dxfCheck: "Check", dxfCreate: "Create new template version", dxfNoWarn: "No notes.",
  dxfInfo: "{n} objects, {w} × {h} mm after scaling, units {unit}, DXF {ver}.", dxfDone: "Created: {name} v{v}",
  edBtn: "Edit", edTitle: "Edit template",
  edHint: "Small changes without SIC Laser PC. They are saved as a new version (v{v}); this version stays as it is. The preview works without the laser, saving needs the laser connected. Only “Content” changed: applies to this version at once, without the laser.",
  edName: "Name", edText: "Text", edX: "Centre X", edY: "Centre Y", edW: "Width", edH: "Height", edTurn: "Turn °", edPen: "Pen", edDel: "Delete",
  edKeepRatio: "Keep aspect ratio", edUnnamed: "unnamed – give it a name first",
  edMapped: "Example only: when marking, the value comes from {src}", edNotText: "not text",
  edMode: "Content", edModeFixed: "fixed", edModeReq: "variable · required", edModeOpt: "variable · optional",
  edModeGraphic: "graphic · fixed", edSrcPh: "source column",
  edModeHint: "Content: fixed = marked as entered here, cannot be changed at the station. Variable = the value comes from the order when marking (source column); required must be filled, optional may stay empty (then nothing is marked). Below it: default value, unit(s) and fixed width.",
  edModeNeedsName: "Give it a name first, then the object can become variable.",
  edSrcMissing: "{name}: variable needs a source column.",
  "op.field_fixed": "{name}: fixed text", "op.field_var": "{name}: variable from {src}, {req}",
  edReqWord: "required", edOptWord: "optional",
  edDefIs: "default “{v}”", edUnitsAre: "unit {v}", edFitIs: "fixed width {v} mm",
  edFieldsNow: "Content and source column apply to this version at once, without the laser (like step 2 of the template).",
  edFieldsSaved: "Saved: content of the fields in {name} v{v}.", edFieldsFailed: "New version saved, but not the content of the fields: {msg}",
  edAdd: "Add text", edAddH: "Height mm", edAddBtn: "Add", edAdded: "new",
  edAddHint: "In the font set in SIC Laser PC for new text. A placeholder like {serialno} becomes the mapping; otherwise it is fixed text.",
  edNoChanges: "No changes yet.", edChanges: "{n} change(s)", edSave: "Save as new version", edReset: "Reset",
  edDone: "Saved as {name} v{v}. Check it, then press Save there to activate it.",
  edApprox: "Sizes of changed, turned and new text are estimated in the preview, exact only after saving.", edNoSizes: "The objects of this version have not been measured: connect the laser and read the fields again.",
  "op.name": "object {i} is now {to}", "op.rename": "{name} is now {to}", "op.text": "{name}: text “{text}”",
  "op.move": "{name} moved by {dx} / {dy} mm", "op.rotate": "{name} turned by {angle}°", "op.scale": "{name} scaled ×{sx} / ×{sy}",
  "op.pen": "{name}: pen {pen}", "op.delete": "{name} deleted", "op.add_text": "text {name} “{text}” added at {x} / {y} mm",
  "op.pen_set": "pen {pen}: {values}",
  edPensTitle: "Pens (laser settings)", edPensHint: "A pen applies to every object that uses it: to mark one object differently, give it a pen of its own above first. Saved in the new version; the pen's other settings stay.",
  edPensOff: "Pen changes are switched off for this laser (laser.pen_adjust, only after the smoke test's pen step): saving with changed pens is refused.",
  edPenAsFile: "as in .ezd", edPenNewHint: "\"new\": no object in this template used it so far. Its values are not known here yet; empty fields stay as the pen is in the .ezd.",
  edCheckNote: "After saving, the laser PC reads the new file back and compares it with this version: if the DLL changed anything else, the file is thrown away.",
  dxfAddBtn: "Add DXF", dxfPensUsed: "Pens used in the base template: {pens}", dxfPensUnknown: "Pens used: not known.",
  dxfChooseFile: "Please choose a .dxf file.", unitNone: "none",
  "al.0": "bottom left", "al.1": "bottom centre", "al.2": "bottom right", "al.3": "right centre", "al.4": "top right",
  "al.5": "top centre", "al.6": "top left", "al.7": "left centre", "al.8": "centre",
  pensTitle: "Pens (laser settings)", pensHint: "From this version's .ezd, set in SIC Laser PC. At the laser they can be changed for one run within the ranges below; the .ezd itself stays as it is.",
  pensUnknown: "This version's pens have not been read yet: “Read fields again” with the laser connected.",
  pensNone: "No pens known.", penCol: "Pen", penName: "Name", penObjects: "Objects", penOff: "off",
  "pp.power": "Power %", "pp.speed": "Speed mm/s", "pp.freq": "Frequency kHz", "pp.q_pulse": "Q pulse µs",
  "pp.loops": "Loops", "pp.jump_speed": "Jump mm/s",
  pensChanged: "Changed since v{v}: {list}.", pensSame: "Same as v{v}.", penNew: "new",
  penUnnamed: "{n} unnamed object(s)", "w.pen_disabled": "Pen {pen} is switched off in the .ezd: {objs} will not be marked.",
  penWas: "was {v}",
  penLimTitle: "Changeable at the laser for a run", penLimHint: "Range from–to per setting; empty = not changeable. Applies only when pen changes are switched on for the laser (laser.pen_adjust).",
  penLimSave: "Save ranges", penLimSaved: "Ranges saved.", penFrom: "from", penTo: "to",
  pensBtn: "Laser settings …", pensTitle2: "Laser settings for this run", pensDlgHint: "For this run only: the next load has the template's values again. The red light is switched off.",
  pensApply: "Apply", pensReset: "Template values", pensCancel: "Cancel", pensSet: "Laser settings applied.",
  penRangeMsg: "Pen {pen}: {what} must be between {lo} and {hi} {unit}.",
  pensTpl: "template {v}", pensRange: "{lo} – {hi}", pensChangedRun: "Laser adjusted: {list}", pensOffLaser: "Pen changes are switched off for this laser.",
  objBarcode: "barcode", objFont: "{font}, {h} mm high, {w} mm wide",
  "ow.barcode_as_text": "{obj} is a barcode in the .ezd but “text” here: choose datamatrix or qr so its length is checked against the code's capacity.",
  "ow.font_unknown": "{obj} uses the font “{font}”, which SIC Laser PC on this laser does not know: marking fails (NOFINDFONT) or substitutes it.",
});
const tf =(k, vars) => Object.entries(vars || {}).reduce((s, [a, b]) => s.split("{" + a + "}").join(b), t(k));
const fmtMm = (v) => (Math.round(Number(v) * 10) / 10).toLocaleString(lang === "de" ? "de-DE" : "en-GB");
// One layout/DXF warning from the server, in the user's language.
function warnText(w) {
  const k = "w." + w.code;
  if (t(k) === k) return w.message || w.code;
  const types = w.types ? Object.entries(w.types).map(([ty, n]) => `${n} ${ty}`).join(", ") : "";
  const obj = w.object ? tf("objName", { n: w.object }) : ("index" in w && w.index != null ? t("unnamedObj") : t("theDrawing"));
  const b = w.box || [], f = w.field || [], s = w.size || [], p = w.plate || [];
  return tf(k, { obj, types, fw: fmtMm(f[0]), fh: fmtMm(f[1]), x0: fmtMm(b[0]), x1: fmtMm(b[2]), y0: fmtMm(b[1]), y1: fmtMm(b[3]),
    w: fmtMm(s[0]), h: fmtMm(s[1]), pw: fmtMm(p[0]), ph: fmtMm(p[1]), cols: w.cols, rows: w.rows, n: w.count,
    unit: w.unit, ratio: w.unit_mm, pen: w.pen, pens: (w.pens || []).join(", ") });
}
// What the DLL told about a field's text object: barcode, font and character height.
function objInfoHtml(info) {
  if (!info) return "";
  const f = info.font || {};
  const parts = [];
  if (info.barcode) parts.push(t("objBarcode"));
  if (f.font) parts.push(tf("objFont", { font: f.font, h: fmtMm(f.height), w: fmtMm(f.width) }));
  return parts.length ? `<div class="muted small-text">${esc(parts.join(" · "))}</div>` : "";
}
const objWarnText = (w) => tf("ow." + w.code, { obj: w.object, font: w.font || "" });
const warnList = (ws) => `<ul class="todo">${ws.map((w) => `<li>${esc(warnText(w))}</li>`).join("")}</ul>`;
// A pen setting as shown: frequency in kHz (the DLL gives Hz), the rest as the SDK gives them.
const PEN_SHOWN = ["power", "speed", "freq", "q_pulse", "loops", "jump_speed"];
const penVal = (k, v) => v == null ? "" : typeof v === "boolean" ? String(v)
  : (k === "freq" ? Math.round(Number(v) / 10) / 100 : Math.round(Number(v) * 1000) / 1000).toLocaleString(lang === "de" ? "de-DE" : "en-GB");
const penShort = (p) => `${p.no}${p.params ? ` (${penVal("power", p.params.power)} %, ${penVal("speed", p.params.speed)} mm/s, ${penVal("freq", p.params.freq)} kHz${p.disabled ? ", " + t("penOff") : ""})` : ""}`;
// A setting's name without its unit ("Leistung"), or its SDK name if the screen has no column for it.
const penLabel = (k) => { const l = t("pp." + k); return l === "pp." + k ? k : l.replace(/ (%|mm\/s|kHz|µs)$/, ""); };
function penObjs(r) {
  const names = r.objects.slice();
  if (r.unnamed) names.push(tf("penUnnamed", { n: r.unnamed }));
  return names.join(", ");
}
// Adjustable settings as shown and typed: frequency in kHz (the DLL takes Hz).
const PEN_ADJ = ["power", "speed", "freq", "loops"];
const PEN_UNIT = { power: "%", speed: "mm/s", freq: "kHz", loops: "×" };
const PEN_STEP = { power: 1, speed: 50, freq: 1, loops: 1 };
const toShown = (k, v) => v == null ? null : k === "freq" ? Number(v) / 1000 : Number(v);
const fromShown = (k, v) => k === "freq" ? Math.round(Number(v) * 1000) : Number(v);
// "Stift 1 Leistung 85 % (Vorlage 80 %)" for every setting changed on the loaded run.
function runPenText(pens) {
  return Object.entries(pens || {}).flatMap(([no, ch]) => Object.entries(ch).map(([k, [a, b]]) =>
    `${t("penCol")} ${no} ${penLabel(k)} ${penVal(k, b)} ${PEN_UNIT[k] || ""} (${tf("pensTpl", { v: penVal(k, a) })})`)).join("; ");
}
// The admin's ranges: two inputs per adjustable setting of each pen that is switched on.
function penLimitsHtml(tp) {
  const rows = (tp.pen_table || []).filter((r) => !r.disabled);
  if (!rows.length) return "";
  const lim = tp.pen_limits || {};
  const cell = (r, k) => {
    const rng = (lim[r.no] || {})[k] || [];
    const inp = (i, ph) => `<input class="plim" data-pen="${r.no}" data-k="${k}" data-i="${i}" type="number" min="0" step="any" style="width:76px"
      value="${rng[i] == null ? "" : toShown(k, rng[i])}" placeholder="${esc(ph)}" aria-label="${t("penCol")} ${r.no} ${penLabel(k)} ${t(i ? "penTo" : "penFrom")}">`;
    return `<td class="num">${inp(0, t("penFrom"))} – ${inp(1, t("penTo"))}</td>`;
  };
  return `<h3 style="margin-top:16px">${t("penLimTitle")}</h3><p class="muted small-text">${t("penLimHint")}</p>
    <table class="fields pens"><thead><tr><th>${t("penCol")}</th>${PEN_ADJ.map((k) => `<th>${penLabel(k)} ${PEN_UNIT[k]}</th>`).join("")}</tr></thead><tbody>
    ${rows.map((r) => `<tr><td><b>${r.no}</b> <span class="muted small-text">${esc(r.name || "")}</span></td>${PEN_ADJ.map((k) => cell(r, k)).join("")}</tr>`).join("")}
    </tbody></table><button id="penLimSave" class="small" type="button">${t("penLimSave")}</button>`;
}
// The ranges as typed on the template page, saved.
async function savePenLimits(tp) {
    const out = {};
    document.querySelectorAll(".plim").forEach((el) => {
      if (el.value === "") return;
      const pen = out[el.dataset.pen] = out[el.dataset.pen] || {};
      const r = pen[el.dataset.k] = pen[el.dataset.k] || [null, null];
      r[Number(el.dataset.i)] = fromShown(el.dataset.k, el.value);
    });
    for (const p of Object.values(out)) for (const [k, r] of Object.entries(p)) if (r[0] == null || r[1] == null) delete p[k];
    await api("PUT", `/api/templates/${tp.id}/pen-limits`, { pens: out });
}
// BEFORE: saves what else is typed on the page (the page is drawn again afterwards).
function bindPenLimits(tp, before) {
  if (!$("#penLimSave")) return;
  $("#penLimSave").onclick = run(async () => {
    if (before) await before();
    await savePenLimits(tp);
    toast(t("penLimSaved"));
    viewTemplate(tp.id);
  });
}

// The pens a template version uses, with what changed against the version before.
function penCard(tp) {
  const rows = tp.pen_table || [];
  const insp = tp.inspection || {};
  let body;
  if (!rows.length) body = `<p class="muted">${esc(tp.fields_read && insp.entities && !insp.pens ? t("pensNone") : t("pensUnknown"))}</p>`;
  else {
    const changed = rows.filter((r) => r.new || Object.keys(r.changed).length);
    const pv = tp.pen_prev_version;
    const cell = (r, k) => {
      const c = r.changed[k];
      return `<td class="num${c ? " chg" : ""}">${esc(penVal(k, r.params[k]))}${c ? `<div class="muted small-text">${esc(tf("penWas", { v: penVal(k, c[0]) }))}</div>` : ""}</td>`;
    };
    body = `<table class="fields pens"><thead><tr><th>${t("penCol")}</th><th>${t("penName")}</th><th>${t("penObjects")}</th>${PEN_SHOWN.map((k) => `<th>${t("pp." + k)}</th>`).join("")}</tr></thead><tbody>
      ${rows.map((r) => `<tr${r.disabled ? ' class="off"' : ""}><td><b>${r.no}</b>${r.disabled ? ` <span class="badge b-failed">${t("penOff")}</span>` : ""}${r.new ? ` <span class="badge b-Unknown">${t("penNew")}</span>` : ""}</td>
        <td>${esc(r.name || "")}</td><td class="small-text">${esc(penObjs(r))}</td>${PEN_SHOWN.map((k) => cell(r, k)).join("")}</tr>`).join("")}
      </tbody></table>
      ${pv != null ? `<p class="muted small-text">${esc(changed.length ? tf("pensChanged", { v: pv, list: changed.map((r) => r.new ? `${r.no} (${t("penNew")})` : `${r.no}: ${Object.keys(r.changed).map(penLabel).join(", ")}`).join("; ") }) : tf("pensSame", { v: pv }))}</p>` : ""}`;
  }
  const ws = (tp.pen_warnings || []).map((w) => tf("w.pen_disabled", { pen: w.pen, objs: penObjs(w) || "–" }));
  return `<section class="card"><h2>${t("pensTitle")}</h2><p class="muted small-text">${t("pensHint")}</p>
    ${ws.length ? `<div class="warn bad"><ul class="todo">${ws.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}${body}${penLimitsHtml(tp)}</section>`;
}
const label = (prefix, s) => { const v = t(prefix + s); return v === prefix + s ? String(s || "") : v; };
const stLabel = (s) => label("st.", s);
const jsLabel = (s) => label("js.", s);
const chip = (status) => (status ? `<span class="badge b-${esc(status)}">${esc(jsLabel(status))}</span>` : "");

// A modal window (showModal) is drawn above everything else on the page, the toast included: while
// one is open the toast lives inside the top-most window, so an error is seen where it happens.
const toastEl = $("#toast");
const modalStack = [];  // the open modal windows, the top-most last
function homeToast() {
  for (let i = modalStack.length - 1; i >= 0; i--) if (!modalStack[i].open || !document.body.contains(modalStack[i])) modalStack.splice(i, 1);
  const place = modalStack.length ? modalStack[modalStack.length - 1] : document.body;
  if (toastEl.parentNode !== place) place.appendChild(toastEl);
}
if (window.HTMLDialogElement && HTMLDialogElement.prototype.showModal) {
  const showModal = HTMLDialogElement.prototype.showModal;
  HTMLDialogElement.prototype.showModal = function () {
    showModal.apply(this, arguments);
    const i = modalStack.indexOf(this);
    if (i >= 0) modalStack.splice(i, 1);
    modalStack.push(this);
    homeToast();
  };
  // "close" does not bubble: caught on the way down, before the window's own onclose empties it.
  document.addEventListener("close", homeToast, true);
}

// A message that comes while another is fresh is shown under it, not instead of it (e.g. the
// import report and "names were given" after an upload).
const TOAST_JOIN_MS = 1500;
function toast(msg, ms = 4000, bad = false) {
  const el = toastEl, now = Date.now();
  homeToast();
  msg = String(msg == null ? "" : msg);
  let until = now + ms;
  if (!el.hidden && toast._at && now - toast._at < TOAST_JOIN_MS && toast._msg && toast._msg !== msg
      && toast._msg.split("\n").indexOf(msg) < 0) {
    msg = toast._msg + "\n" + msg;
    bad = bad || el.classList.contains("bad");
    until = Math.max(until, toast._until || 0);
  }
  toast._msg = msg; toast._at = now; toast._until = until;
  el.textContent = msg;
  el.classList.toggle("bad", bad);
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.hidden = true; toast._msg = ""; }, until - now);
}

/* Preview zoom. Every <img class="preview"> gets a small viewer: + / − / show all / show large,
   mouse wheel, drag, pinch (two fingers) and double-click or double-tap. A click (no drag) or
   "show large" opens it in a dialog filling the window, with the same controls. */
const ZOOM_MAX = 16;

function zoomViewer(box, img, opts = {}) {
  let s = 1, x = 0, y = 0;
  const pts = new Map();
  let pinch = null, moved = false, lastTap = 0;
  const clamp = () => {
    s = Math.min(ZOOM_MAX, Math.max(1, s));
    const w = img.clientWidth || box.clientWidth, h = img.clientHeight || box.clientHeight;
    x = Math.min(0, Math.max(w - w * s, x));
    y = Math.min(0, Math.max(h - h * s, y));
  };
  const apply = () => {
    clamp();
    img.style.transform = s === 1 ? "" : `translate(${x}px, ${y}px) scale(${s})`;
    box.classList.toggle("zoomed", s > 1);
    if (!opts.large) box.style.touchAction = s > 1 ? "none" : "pan-y";  // at 1: the page still scrolls
  };
  const local = (e) => { const r = box.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  // Zoom by F keeping the point (px, py) of the box where it is.
  const zoomAt = (f, px, py) => {
    const ns = Math.min(ZOOM_MAX, Math.max(1, s * f));
    x = px - (px - x) * (ns / s); y = py - (py - y) * (ns / s); s = ns; apply();
  };
  const centre = () => [box.clientWidth / 2, box.clientHeight / 2];
  box.addEventListener("wheel", (e) => {
    if (s === 1 && e.deltaY > 0 && !opts.large) return;  // zooming out at full view: let the page scroll
    e.preventDefault();
    const [px, py] = local(e);
    zoomAt(Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0015)), px, py);
  }, { passive: false });
  box.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".pzbar")) return;
    pts.set(e.pointerId, local(e));
    moved = false;
    if (pts.size === 2) {
      const [a, b] = [...pts.values()];
      pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, s };
    }
    if (s > 1 || pts.size === 2 || opts.large) box.setPointerCapture(e.pointerId);
  });
  box.addEventListener("pointermove", (e) => {
    if (!pts.has(e.pointerId)) return;
    const prev = pts.get(e.pointerId), cur = local(e);
    pts.set(e.pointerId, cur);
    if (pts.size === 2 && pinch) {
      const [a, b] = [...pts.values()];
      const d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      moved = true;
      zoomAt((pinch.s * d / pinch.d) / s, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
    } else if (s > 1) {
      const dx = cur[0] - prev[0], dy = cur[1] - prev[1];
      if (Math.abs(dx) + Math.abs(dy) > 0) { if (Math.abs(dx) + Math.abs(dy) > 2) moved = true; x += dx; y += dy; apply(); }
    } else if (Math.abs(cur[0] - prev[0]) + Math.abs(cur[1] - prev[1]) > 4) moved = true;
  });
  const up = (e) => {
    if (!pts.has(e.pointerId)) return;
    const [px, py] = pts.get(e.pointerId);
    pts.delete(e.pointerId);
    if (pts.size < 2) pinch = null;
    if (e.type !== "pointerup" || moved || pts.size) return;
    const now = Date.now();
    if (now - lastTap < 320) {  // double tap / double click: zoom in there, or back to the whole
      clearTimeout(up._t); lastTap = 0;
      if (s > 1) { s = 1; x = y = 0; apply(); } else zoomAt(3, px, py);
      return;
    }
    lastTap = now;
    if (opts.onClick) up._t = setTimeout(opts.onClick, 330);
  };
  box.addEventListener("pointerup", up);
  box.addEventListener("pointercancel", up);
  box.addEventListener("dblclick", (e) => e.preventDefault());
  img.draggable = false;
  const api = {
    zoomIn: () => zoomAt(1.6, ...centre()),
    zoomOut: () => zoomAt(1 / 1.6, ...centre()),
    fit: () => { s = 1; x = y = 0; apply(); },
  };
  // One listener per viewer, gone with it: the preview is drawn again on every agent change.
  const onResize = () => { if (box.isConnected) apply(); else window.removeEventListener("resize", onResize); };
  window.addEventListener("resize", onResize);
  apply();
  return api;
}

function zoomBar(v, extra = "") {
  const bar = document.createElement("div");
  bar.className = "pzbar";
  bar.innerHTML = `<button type="button" class="small icon" data-z="out" title="${t("zoomOut")}" aria-label="${t("zoomOut")}">−</button>`
    + `<button type="button" class="small icon" data-z="in" title="${t("zoomIn")}" aria-label="${t("zoomIn")}">+</button>`
    + `<button type="button" class="small icon" data-z="fit" title="${t("zoomFit")}" aria-label="${t("zoomFit")}">⟲</button>` + extra;
  bar.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-z]");
    if (!b) return;
    e.stopPropagation();
    ({ in: v.zoomIn, out: v.zoomOut, fit: v.fit })[b.dataset.z]?.();
  });
  return bar;
}

function openPreviewLarge(img) {
  let d = $("#pzDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "pzDlg"; d.className = "pzdlg"; document.body.appendChild(d); }
  d.innerHTML = `<div class="pzhead"><b>${esc(img.alt || t("preview"))}</b><span class="muted small-text">${t("zoomHint")}</span>
    <span class="spacer"></span><button type="button" class="small" id="pzClose">${t("zoomClose")} ×</button></div>
    <div class="pz pzlarge"><img alt="${esc(img.alt || "")}"></div>`;
  const big = $(".pz img", d);
  big.src = img.currentSrc || img.src;
  const box = $(".pz", d);
  const v = zoomViewer(box, big, { large: true });
  box.appendChild(zoomBar(v));
  $("#pzClose", d).onclick = () => d.close();
  d.onclick = (e) => { if (e.target === d) d.close(); };  // on the backdrop
  d.showModal();
}

function enhancePreviews(root = document) {
  root.querySelectorAll("img.preview:not([data-pz])").forEach((img) => {
    img.dataset.pz = "1";
    const box = document.createElement("div");
    box.className = "pz";
    img.replaceWith(box);
    box.appendChild(img);
    const v = zoomViewer(box, img, { onClick: () => openPreviewLarge(img) });
    const bar = zoomBar(v, `<button type="button" class="small icon" data-open title="${t("zoomOpen")}" aria-label="${t("zoomOpen")}">⤢</button>`);
    $("[data-open]", bar).onclick = (e) => { e.stopPropagation(); openPreviewLarge(img); };
    box.appendChild(bar);
  });
}
new MutationObserver(() => enhancePreviews()).observe(document.body, { childList: true, subtree: true });

/* A touch-friendly dialog instead of prompt()/confirm(). Resolves to the chosen value, the typed
   text (input: true) or null when cancelled. */
function ask({ title, body = "", input = false, choices = null, okLabel = null, danger = false, cancelLabel = null }) {
  const d = $("#dlg");
  if (d.open) return Promise.resolve(null);  // one question at a time (e.g. the foot switch pressed again)
  const btns = choices || [{ value: "ok", label: okLabel || t("ok"), cls: danger ? "danger" : "primary" }];
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2>${body ? `<p>${esc(body)}</p>` : ""}
    ${input ? `<textarea id="dlgIn" required></textarea>` : ""}
    <div class="row"><button value="" formnovalidate>${esc(cancelLabel || t("cancel"))}</button>
    ${btns.map((b) => `<button value="${esc(b.value)}" class="${esc(b.cls || "")}">${esc(b.label)}</button>`).join("")}</div></form>`;
  return new Promise((resolve) => {
    d.onclose = () => {
      const v = d.returnValue;
      if (!v) return resolve(null);
      resolve(input ? ($("#dlgIn").value.trim() || null) : v);
    };
    d.returnValue = "";
    d.showModal();
    if (input) $("#dlgIn").focus();
  });
}

// Signed out (session expired, password reset, user switched off): the page shown and its live
// updates end with it, and the sign-in form comes up.
function signedOut() {
  const was = me;
  me = null; current = {};
  if (events) { events.close(); events = null; }
  // An open window would cover the sign-in form (it is drawn above the page), and nothing would
  // seem to happen. Its buttons can do nothing any more.
  closeDialogs();
  portalLost = false;  // the portal answered (401): not "no connection" after signing in again
  renderLogin();
  if (was) toast(t("signedOutMsg"), 8000);
}
function closeDialogs() {
  document.querySelectorAll("dialog[open]").forEach((d) => { try { d.close(); } catch (e) { /* not open any more */ } });
}

async function api(method, path, body, isForm) {
  const opt = { method, headers: {} };
  if (body !== undefined) {
    if (isForm) opt.body = body;
    else { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  }
  let r;
  try {
    r = await fetch(path, opt);
  } catch (e) {
    // No answer at all (the program restarts, the network is gone): the browser's own text for
    // it ("Failed to fetch") says nothing to an operator.
    const err = new Error(t("noAnswer"));
    err.offline = true;
    throw err;
  }
  if (r.status === 401 && path !== "/api/login") {
    signedOut();
    throw new Error("401");
  }
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const d = data && typeof data === "object" ? data.detail : null;
    // The message: "error", or a string "detail", or the "error" inside an object "detail".
    const msg = (data && typeof data === "object" && (data.error || (typeof d === "string" && d)
      || (d && !Array.isArray(d) && typeof d === "object" && d.error))) || (typeof data === "string" && data.trim()
      && data.length < 300 ? data.trim() : "") || r.statusText || String(r.status);
    let text = typeof msg === "string" ? msg : JSON.stringify(msg);
    let detail = "";
    if (Array.isArray(d)) {  // FastAPI's 422: [{loc, msg}, ...]: only the messages, with the field
      text = d.map((x) => (x && x.msg ? (x.loc ? x.loc.slice(-1)[0] + ": " : "") + x.msg : JSON.stringify(x))).join("; ");
    } else if (d && typeof d === "object") {
      // Field errors {FIELD: ["required", ...]} are worth showing; flags like {already_marked: true} are not.
      const strs = (v) => typeof v === "string" || (Array.isArray(v) && v.every((x) => typeof x === "string"));
      const fields = Object.entries(d).filter(([k, v]) => k !== "refs" && k !== "error"
        && (strs(v) || (v && typeof v === "object" && !Array.isArray(v))));  // per plate: {job: {FIELD: [...]}}
      if (fields.length) {
        detail = ": " + fields.map(([k, v]) => k + " " + (strs(v) ? [].concat(v).join(", ")
          : Object.entries(v).map(([f, e]) => f + " " + [].concat(e).join(", ")).join(", "))).join("; ");
      }
    }
    if (d && typeof d === "object" && "code" in d && "call" in d) detail = " " + explainError({ last_error: d });  // laser driver error
    if (text === "values_changed") text = t("valuesChanged");  // the order changed after loading
    text = shownMessage(text);
    const e = new Error(text + detail);
    e.data = data;
    e.status = r.status;
    throw e;
  }
  if (Array.isArray(data) && r.headers.get("X-More-Rows")) data.more = true;  // the server cut the list
  return data;
}
/* German for the server's messages (they are English in the logs). [pattern, text]; $1.. are the matches. */
const DE_MESSAGES = [
  [/^test mode \(laser\.test_mode\): .*$/, "Testmodus (laser.test_mode): Die Laser-DLL läuft ohne Steuerkarte, es wird nichts gelasert."],
  [/^template (.+) v(\d+) is not the active version$/, "Vorlage $1 v$2 ist nicht die aktive Version."],
  [/^part type '(.*)' has several templates; choose one$/, "Teiletyp „$1“ hat mehrere Vorlagen: bitte eine auswählen."],
  [/^no source record '(.*)'$/, "Kein Auftrag „$1“ in der Quelle."],
  [/^the last active admin cannot lose the admin role or be deactivated$/, "Der letzte aktive Administrator kann die Rolle nicht abgeben und nicht abgeschaltet werden."],
  [/^stopped before the mark started: nothing was marked$/, "Vor dem Markieren gestoppt: Es wurde nichts markiert."],
  [/^this job is being marked; stop the laser first$/, "Dieser Auftrag wird gerade markiert: zuerst den Laser stoppen."],
  [/^(.+): the laser DLL cannot process this file \((.*)\)$/, "$1: Die Laser-DLL kann diese Datei nicht verarbeiten ($2). Die Vorlage in SIC Laser PC prüfen und neu hochladen."],
  [/^the mark did not end within ([\d.]+) s after Stop; use the emergency stop and restart the program$/, "Das Markieren hat $1 s nach STOPP nicht aufgehört: NOT-AUS drücken und das Programm neu starten."],
  [/^the mark did not end within ([\d.]+) s after Stop$/, "Das Markieren hat $1 s nach STOPP nicht aufgehört. Der Laser wurde angehalten: „Neu verbinden“."],
  [/^the mark did not end within ([\d.]+) s; restart the program$/, "Das Markieren ist nach $1 s nicht fertig geworden: das Programm neu starten."],
  [/^the laser DLL failed: (.*)$/, "Die Laser-DLL ist ausgefallen: $1. „Neu verbinden“; hilft das nicht, das Programm neu starten."],
  [/^job not found$/, "Diesen Auftrag gibt es nicht (mehr)."],
  [/^batch not found$/, "Diesen Lauf gibt es nicht (mehr)."],
  [/^job is not Unknown$/, "Das Ergebnis dieses Auftrags ist schon bekannt."],
  [/^date: YYYY-MM-DD$/, "Datum: JJJJ-MM-TT, z. B. 2026-12-31."],
  [/^language must be de or en$/, "Sprache: de oder en."],
  [/^only the Windows program \(sickshitserver\.exe\) updates itself$/, "Nur das Windows-Programm (sickshitserver.exe) aktualisiert sich selbst."],
  [/^not in the demo: start the program with 'run'$/, "Nicht in der Demo: das Programm mit „run“ starten."],
  [/^only when started with 'run' \(Autostart or menu 2\)$/, "Nur wenn das Programm mit „run“ läuft (Autostart oder Menü 2)."],
  [/^the laser is busy \((.*)\): finish or unload the job first$/, "Der Laser ist beschäftigt ($1): erst den Auftrag fertig markieren oder entladen."],
  [/^GitHub not reachable from this PC: (.*)$/, "GitHub ist von diesem PC aus nicht erreichbar: $1"],
  [/^GitHub: no repository (.*) \(or it is private\)$/, "GitHub: kein Repository $1 (oder es ist privat)."],
  [/^GitHub refuses for now.*$/, "GitHub lehnt gerade ab (zu viele Anfragen aus diesem Netz?): in einer Stunde nochmal versuchen."],
  [/^the download of (.*) is damaged \(SHA-256 does not match\): nothing was changed$/, "Der Download von $1 ist beschädigt (SHA-256 passt nicht): es wurde nichts geändert."],
  [/^download cut off: (.*)$/, "Download abgebrochen: $1"],
  [/^the new program does not start on this PC: (.*)$/, "Das neue Programm startet auf diesem PC nicht: $1"],
  [/^(\S+) did not start \((.*)\); (\S+) runs again$/, "$1 ist nicht gestartet ($2); $3 läuft wieder."],
  [/^(\S+) runs$/, "$1 läuft."],
  [/^an update is already being prepared$/, "Ein Update wird schon vorbereitet."],
  [/^(\S+) is the version that runs$/, "$1 läuft schon."],
  [/^(\S+) is not among the releases on GitHub \(check again\)$/, "$1 ist nicht unter den Versionen auf GitHub (nochmal suchen)."],
  [/^(\S+) is not kept in versions\\$/, "$1 ist nicht in versions\\ aufbewahrt."],
  [/^camera: load a job first.*$/, "Kamera: zuerst einen Auftrag laden (der Laser muss „Geladen“ sein oder das Rotlicht zeigen)."],
  [/^camera: works for one plate per run so far.*$/, "Kamera: geht bisher nur mit einem Teil je Lauf; dieser Lauf hat mehrere."],
  [/^camera: the button box opened the door again before the crosses were burnt$/, "Der Bedienkasten hat die Tür wieder geöffnet, bevor die Kreuze gebrannt waren. Es wurde nichts gebrannt."],
  [/^camera: the button box opened the door again before the crosses were burnt \(laser\.cycle_output_bit is not set\)$/, "Der Bedienkasten hat die Tür wieder geöffnet, bevor die Kreuze gebrannt waren: er erfährt nicht, dass der Laser arbeitet (Einstellung laser.cycle_output_bit fehlt). Es wurde nichts gebrannt."],
  [/^camera: STOP was pressed: no crosses were burnt$/, "STOPP wurde gedrückt: es wurden keine Kreuze gebrannt."],
  [/^camera: the red light's box is ([\d.]+) x ([\d.]+) mm on the sheet instead of (\d+) x (\d+) mm.*$/, "Kamera: der Rotlicht-Rahmen ist auf dem Blatt $1 × $2 mm groß statt $3 × $4 mm. Wurde das Blatt mit 100 % gedruckt? Maßstäbe nachmessen."],
  [/^camera: the red light's half box is not where the whole one puts it \(([\d.]+) mm off\)$/, "Kamera: der halbe Rotlicht-Rahmen liegt $1 mm neben seinem Platz. Hat sich das Blatt bewegt? Noch einmal einmessen."],
  [/^camera: the red light is not seen on the sheet.*$/, "Kamera: das Rotlicht ist auf dem Blatt nicht zu sehen. Liegt das Blatt unter dem Rotlicht-Rahmen?"],
  [/^camera: the laser must be ready to show the red light \(it is (.+)\)$/, "Kamera: der Laser muss bereit sein, um das Rotlicht zu zeigen (er ist $1)."],
  [/^camera: only (\d+) of (\d+) markers of the calibration sheet are seen$/, "Kamera: nur $1 von $2 Marken des Messblatts zu sehen. Liegt es ganz im Bild, scharf und ohne Spiegelung?"],
  [/^camera: the markers seen do not fit together \(([\d.]+) mm off on average\).*$/, "Kamera: die Marken passen nicht zusammen (im Mittel $1 mm daneben). Liegt das Messblatt flach?"],
  [/^camera: calibrated from the sheet: take the empty field first.*$/, "Kamera: mit dem Messblatt eingemessen. Zuerst das leere Feld aufnehmen, ohne Messblatt."],
  [/^camera: the sizes of template (.+)'s objects are not known.*$/, "Kamera: die Maße der Objekte von Vorlage $1 sind nicht bekannt (Vorlagen: Felder neu lesen)."],
  [/^camera: no part (.+) is taught$/, "Kamera: ein Teil $1 ist nicht eingelernt."],
  [/^camera: no part was taught yet.*$/, "Kamera: es ist noch kein Teil eingelernt (Vorlagen → Teil und Kamera)."],
  [/^camera: no picture of the empty field yet.*$/, "Kamera: noch kein Bild des leeren Felds (Vorlagen → Teil und Kamera, Schritt 1)."],
  [/^camera: no handle is seen on the part.*$/, "Kamera: am Teil ist kein Griff zu erkennen. Hand oder Arm aus dem Bild?"],
  [/^camera: template (.+) is another layout than the one its part was taught with \(its frame differs by ([\d.]+) mm\).*$/, (m) =>
    `Kamera: Die Vorlage ${m[1]} hat ein anderes Layout als das, mit dem ihr Teil eingelernt wurde (der Rahmen weicht um ${m[2].replace(".", ",")} mm ab). Von Hand ausrichten und das Teil neu einlernen.`],
  [/^(.+): fill in or choose (.+)$/, (m) => `${m[1]}: erst noch angeben: ${m[2]}.`],
  [/^the template's field (.+) has no usable source: .*$/, (m) => `Feld ${m[1]} der Vorlage: Die Quelle ist nicht lesbar. Vorlage bearbeiten.`],
  [/^this version is in use: the change is not saved$/, "Diese Version ist aktiv: Die Änderung wurde nicht gespeichert."],
  [/^variable (.+): this name stands for the date or the order already$/, (m) => `Variable ${m[1]}: Der Name steht schon für Datum oder Auftrag.`],
  [/^the template package has the same variable twice$/, "Das Vorlagenpaket enthält eine Variable doppelt."],
  [/^there is a template (.+) already$/, (m) => `Es gibt schon eine Vorlage ${m[1]}.`],
  [/^the DLL did not draw the layout as laid out: it is not used$/, "Der Laser hat das Layout nicht so gezeichnet wie vorgegeben. Die Datei wird nicht verwendet."],
  [/^camera: the end of the part's handle is not clearly seen against the table$/, "Kamera: das Ende des Griffs hebt sich nicht klar vom Untergrund ab."],
  [/^camera: the end of the part's handle is not in the picture$/, "Kamera: das Ende des Griffs ist nicht im Bild."],
  [/^camera: no part is taught for template (.+) yet$/, "Kamera: für Vorlage $1 ist noch kein Teil eingelernt."],
  [/^camera: align onto the part first$/, "Kamera: zuerst auf das Teil ausrichten."],
  [/^camera: the frame was moved since: align onto the part again$/, "Kamera: der Rahmen wurde seitdem verschoben: noch einmal ausrichten."],
  [/^camera: the part lies as before: put it down differently$/, "Kamera: das Teil liegt wie vorher: anders hinlegen."],
  [/^camera: the layout does not fit on this part's handle \(([\d.]+) mm wide\): it would stick out by ([\d.]+) mm$/, "Kamera: das Layout passt nicht auf den Griff ($1 mm breit): es stünde $2 mm über."],
  [/^camera: not calibrated yet.*$/, "Kamera: noch nicht eingemessen (Station → Kamera → Einmessen)."],
  [/^camera: the picture is (\d+) x (\d+) now but was (\d+) x (\d+) when calibrated.*$/, "Kamera: das Bild hat jetzt $1 × $2 Pixel, beim Einmessen waren es $3 × $4: neu einmessen."],
  [/^camera: another measurement is running$/, "Kamera: es läuft schon eine Messung."],
  [/^camera: the laser must be ready to burn the crosses \(it is (\S+)\)$/, "Kamera: der Laser muss bereit sein, um die Kreuze zu brennen (er ist $1)."],
  [/^camera: the part for the crosses must be at least (\d+) x (\d+) mm$/, "Kamera: das Teil für die Kreuze muss mindestens $1 × $2 mm groß sein."],
  [/^camera: (\d+) x (\d+) mm is larger than the field \((\d+) x (\d+) mm\)$/, "Kamera: $1 × $2 mm ist größer als das Feld ($3 × $4 mm)."],
  [/^camera: the crosses were not burnt to the end \((.*)\)$/, "Kamera: die Kreuze wurden nicht zu Ende gebrannt ($1). Nicht eingemessen."],
  [/^camera: only (\d+) of the (\d+) burnt crosses were found.*$/, "Kamera: nur $1 der $2 gebrannten Kreuze gefunden. Sind sie im Bild, und sieht man sie auf diesem Teil? Sonst mehr Leistung, ein anderes Teil oder eine frische Stelle nehmen."],
  [/^camera: only (\d+) burnt crosses seen, of (\d+)$/, "Kamera: nur $1 von $2 gebrannten Kreuzen gesehen. Sieht man sie auf diesem Teil? Auf schon beschrifteten Stellen fallen neue Kreuze nicht auf: eine frische Stelle nehmen."],
  [/^camera: the burnt crosses do not make up the target.*$/, "Kamera: die gebrannten Kreuze ergeben das Muster nicht: die Eckkreuze oder das Zusatzkreuz oben links sind nicht zu sehen (verdeckt, nicht im Bild oder zu schwach)."],
  [/^camera: the picture changed all over, not only where the crosses were burnt.*$/, "Kamera: das Bild hat sich überall geändert, nicht nur bei den Kreuzen (Licht oder Teil bewegt?). Nochmal auf einer frischen Stelle."],
  [/^camera: the crosses seen do not fit together \(([\d.]+) mm off on average\).*$/, "Kamera: die gesehenen Kreuze passen nicht zusammen (im Mittel $1 mm daneben). Hat sich etwas bewegt, oder liegt das Teil nicht flach?"],
  [/^camera: template (.+) has no plate size.*$/, "Kamera: Vorlage $1 hat keine Plattengröße und kein eingelerntes Teil (Vorlagen → Teil und Kamera)."],
  [/^camera: part (.+) is taught, but template (.+) has no place on it yet: .*$/, "Kamera: Teil $1 ist eingelernt, aber für Vorlage $2 ist darauf noch keine Lage gemerkt: Rotlicht-Rahmen von Hand auf dem Teil ausrichten und „Lage auf dem Teil merken“ (Vorlagen → Teil und Kamera)."],
  [/^camera: this is part (.+), but template (.+) has no place on it yet: .*$/, "Erkannt: Teil $1. Für Vorlage $2 ist darauf noch keine Lage gemerkt: Rotlicht-Rahmen von Hand auf dem Teil ausrichten und „Lage auf dem Teil merken“ (Vorlagen → Teil und Kamera)."],
  [/^camera: this is part (.+) \(templates (.+)\), but (.+) is loaded$/, "Erkannt: Teil $1 (Vorlagen $2). Geladen ist aber $3."],
  [/^camera: what lies in the field does not look like part (.+) \(outlines ([\d.]+) mm apart, (\d+) % of its area\).*$/, "Kamera: was im Feld liegt, sieht nicht aus wie Teil $1 (Umrisse $2 mm auseinander, $3 % seiner Fläche). Ist es das richtige Teil, mit derselben Seite nach oben? Ist das Teil selbst anders als eingelernt: „Teil einlernen“ lernt es neu, die Lagen der anderen Vorlagen bleiben."],
  [/^camera: this is the part of template (.+), but (.+) is loaded$/, "Erkannt: Teil der Vorlage $1. Geladen ist aber $2."],
  [/^camera: what lies in the field does not look like the part taught for template (.+) \(outlines ([\d.]+) mm apart, (\d+) % of its area\).*$/, "Kamera: was im Feld liegt, sieht nicht aus wie das für Vorlage $1 eingelernte Teil (Umrisse $2 mm auseinander, $3 % seiner Fläche). Ist es das richtige Teil, mit derselben Seite nach oben, und steht der Kopf auf Fokushöhe?"],
  [/^camera: the plate of ([\d.]+) x ([\d.]+) mm is not made out whole.*$/, "Kamera: das Schild von $1 × $2 mm ist nicht ganz zu erkennen. Ist es das richtige Teil, liegt es ganz im Bild und nichts darauf?"],
  [/^camera: no picture of the empty field for template (.+) yet.*$/, "Kamera: für Vorlage $1 gibt es noch kein Bild des leeren Felds (Vorlagen → Teil und Kamera, Schritt 1)."],
  [/^camera: no part is seen in the field$/, "Kamera: im Feld ist kein Teil zu sehen."],
  [/^camera: the part fills the picture.*$/, "Kamera: das Teil füllt das Bild, sein Umriss ist nicht zu sehen."],
  [/^camera: nearly the whole picture differs from the empty field.*$/, "Kamera: fast das ganze Bild ist anders als das leere Feld: das Licht hat sich geändert, oder die Kamera wurde verstellt (Kamera am Laserkopf: steht der Kopf auf Fokushöhe? Zuerst den Fokus prüfen). Sonst das leere Feld neu aufnehmen."],
  [/^camera: the picture of the empty field has another size.*$/, "Kamera: das Bild des leeren Felds hat eine andere Größe: neu aufnehmen."],
  [/^camera: switch the red light off first.*$/, "Kamera: zuerst das Rotlicht ausschalten (sein Rahmen ist so rot wie die Fokuspunkte)."],
  [/^camera: no red dot is seen.*$/, "Kamera: kein roter Punkt zu sehen. Sind die Fokuslaser an und im Bild?"],
  [/^camera: the two dots are far apart.*$/, "Kamera: die beiden Punkte sind weit auseinander: die Säule fahren, bis sie sich treffen, dann noch einmal drücken."],
  [/^camera: first step 1, with the surface at focus$/, "Kamera: zuerst Schritt 1, mit der Oberfläche im Fokus."],
  [/^camera: the picture has another size than at step 1.*$/, "Kamera: das Bild hat eine andere Größe als bei Schritt 1: Schritt 1 noch einmal."],
  [/^camera: with the gauge on, the two dots still touch.*$/, "Kamera: mit dem Endmaß berühren sich die Punkte noch: ein dickeres Endmaß nehmen (liegt es auf?)."],
  [/^camera: the dots hardly move apart with this gauge.*$/, "Kamera: die Punkte gehen mit diesem Endmaß kaum auseinander: ein dickeres nehmen."],
  [/^camera: the gauge must be at least 0\.5 mm thick$/, "Kamera: das Endmaß muss mindestens 0,5 mm dick sein."],
  [/^camera: only the demo's drawn camera can do this$/, "Kamera: das geht nur mit der gezeichneten Kamera der Demo."],
  [/^camera: no part of ([\d.]+) x ([\d.]+) mm is seen in the field$/, "Kamera: im Feld ist kein Teil von $1 × $2 mm zu sehen."],
  [/^camera: no part of the plate's size is seen in the field$/, "Kamera: im Feld ist kein Teil der Plattengröße zu sehen."],
  [/^camera: the camera does not see the red light$/, "Kamera: das Rotlicht ist im Bild nicht zu sehen."],
  [/^camera: the whole picture got brighter.*$/, "Kamera: das ganze Bild ist heller geworden: das Raumlicht hat sich geändert, oder die Tür hat sich bewegt. Noch einmal messen."],
  [/^camera: the part lies too far off \(([\d.]+) mm, ([\d.]+) degrees needed; the limit is (\d+) mm, (\d+) degrees\).*$/, "Kamera: das Teil liegt zu weit weg (nötig wären $1 mm, $2°; möglich sind $3 mm, $4°): Teil zurechtrücken."],
  [/^camera: the red frame is not made out: (\d+) x (\d+) mm lit up, the layout is (\d+) x (\d+) mm.*$/, "Kamera: der Rotlicht-Rahmen ist nicht sicher zu erkennen: $1 × $2 mm leuchten, das Layout hat $3 × $4 mm. Spiegelt blankes Metall? Papier unterlegen oder abdecken, was glänzt, dann noch einmal."],
  [/^camera: only some of the part is made out \(the frame reaches (\d+) mm past.*$/, "Kamera: nur ein Stück des Teils ist zu erkennen (der Rahmen ragt $1 mm darüber hinaus). Das leere Feld neu aufnehmen, oder Papier unter das Teil legen (dann auch das leere Feld mit Papier). Bei einem Schild: seine Größe in der Vorlage eintragen (Schritt 4)."],
  [/^camera: there the frame would reach ([\d.]+) mm out of the laser field.*$/, "Kamera: dort würde der Rahmen $1 mm aus dem Laserfeld ragen: Teil zurechtrücken."],
  [/^camera: OpenCV is not installed.*$/, "Kamera: OpenCV ist auf diesem PC nicht installiert oder lädt nicht."],
  [/^camera: no camera set.*$/, "Kamera: keine Kamera eingerichtet (Einstellungen → camera.source)."],
  [/^camera: too many live views are open$/, "Kamera: zu viele Livebilder sind offen."],
  [/^camera: close the live view first.*$/, "Kamera: zuerst das Livebild schließen; die benutzte Kamera lässt sich nicht zweimal öffnen."],
  [/^camera: camera (\d+) cannot be opened.*$/, "Kamera $1 lässt sich nicht öffnen (nicht eingesteckt, oder ein anderes Programm benutzt sie)."],
  [/^camera: camera (\d+) sends no pictures.*$/, "Kamera $1 sendet keine Bilder: USB-Stecker ziehen und wieder einstecken."],
  [/^camera: camera (\d+) gives no picture.*$/, "Kamera $1 liefert kein Bild (ausgesteckt?)."],
  [/^camera: the camera gave no picture within (\d+) s$/, "Kamera: kein Bild innerhalb von $1 s."],
  [/^camera: the loaded job is not one of the portal's$/, "Kamera: der geladene Auftrag stammt nicht aus dem Portal."],
  [/^wrong user name or password$/, "Benutzername oder Passwort falsch."],
  [/^too many wrong passwords/, "Zu oft ein falsches Passwort. Bitte eine Minute warten."],
  [/^needs role (\w+)$/, "Dafür fehlt die Berechtigung (Rolle $1)."],
  [/^only the station at the machine can do this$/, "Das geht nur an der Station an der Maschine."],
  [/^settings can only be changed at the laser PC$/, "Einstellungen lassen sich nur am Laser-PC selbst ändern."],
  [/^no way of sending crash reports set up.*$/, "Für Absturzberichte ist kein Weg eingerichtet: in den Einstellungen unter „report“ E-Mail, Webhook, ntfy, Telegram, GitHub oder Ordner eintragen und speichern."],
  [/^no such crash report$/, "Diesen Absturzbericht gibt es nicht mehr."],
  [/^test message not sent: (.*)$/, "Testnachricht nicht gesendet: $1"],
  [/^not allowed in state (\w+) \(needs (.+)\)$/, (m) => `Im Zustand „${stLabel(m[1])}“ nicht möglich (nötig: ${m[2].split(" or ").map(stLabel).join(" oder ")}).`],
  [/^state changed to (\w+)$/, (m) => `Der Zustand hat gewechselt („${stLabel(m[1])}“). Bitte noch einmal.`],
  [/^(.+) is running; close it before connecting the agent$/, "$1 läuft: erst schließen, dann verbinden."],
  [/^agent not reachable.*$/, "Der Laserdienst antwortet nicht. SickShitServer über das Symbol in der Taskleiste neu starten."],
  [/^the agent is not running$/, "Der Laserdienst läuft nicht. SickShitServer neu starten."],
  [/^laser driver not responding$/, "Der Laser antwortet nicht. „Neu verbinden“; hilft das nicht, das Programm neu starten."],
  [/^laser driver error$/, "Laserfehler."],
  [/^cannot release the board while marking$/, "Während des Markierens kann der Laser nicht freigegeben werden."],
  [/^door is open$/, "Die Tür ist offen. Erst die Tür schließen."],
  [/^door is moving$/, "Die Tür bewegt sich noch. Warten, bis sie zu ist."],
  [/^door is stuck between open and closed$/, "Die Tür steht zwischen offen und zu. Tür prüfen und ganz schließen."],
  [/^door end switches both active$/, "Beide Tür-Endschalter melden gleichzeitig: Endschalter prüfen."],
  [/^the door was opened while marking: the laser was cut off$/, "Die Tür wurde beim Markieren geöffnet: Der Laser wurde abgeschaltet. Das Teil ist nicht fertig markiert."],
  [/^the door was opened during the test burn: the laser was cut off$/, "Die Tür wurde beim Testbrand geöffnet: Der Laser wurde abgeschaltet."],
  [/^(door is open|door is moving|door is stuck between open and closed|door end switches both active) at the end of the mark: the laser was cut off$/, (m) =>
    ({ "door is open": "Die Tür war am Ende des Markierens offen", "door is moving": "Die Tür bewegte sich am Ende des Markierens",
       "door is stuck between open and closed": "Die Tür stand am Ende des Markierens zwischen offen und zu",
       "door end switches both active": "Am Ende des Markierens meldeten beide Tür-Endschalter" })[m[1]]
      + ": Der Laser wurde abgeschaltet. Das Teil ist nicht fertig markiert."],
  [/^the laser source was not ready at the end of the mark \(emergency stop, key switch\): the laser was cut off$/,
    "Die Laserquelle war am Ende des Markierens nicht bereit (NOT-AUS, Schlüsselschalter): Der Laser wurde abgeschaltet. Das Teil ist nicht fertig markiert."],
  [/^the laser source is not ready \(lmc1_IsLaserReady\)$/, "Die Laserquelle ist nicht bereit (NOT-AUS gelöst? Schlüsselschalter an?)."],
  [/^pen (\d+) (\w+) cannot be changed at the station \(no range set on the Templates screen\)$/, (m) =>
    `Stift ${m[1]}: ${penLabel(m[2])} kann an der Station nicht geändert werden (kein Bereich auf der Vorlagen-Seite eingetragen).`],
  [/^(?:before plate (.+): )?inputs not ready to mark \(laser\.mark_input_condition\): (.+)$/, (m) =>
    `${m[1] ? `Vor Platte ${m[1]}: ` : ""}Die Maschine ist nicht bereit zum Markieren (Tür zu? STOP gelöst? Startsignal zu Ende?). ` +
    m[2].replace(/must be off: /, "Diese Eingänge müssen aus sein: ").replace(/must be on: /, "Diese Eingänge müssen an sein: ")
      .replace(/; /g, ". ") + "."],
  [/^no door output set.*$/, "Kein Tür-Ausgang eingestellt: unter Station → Laser testen → Ausgang finden ermitteln."],
  [/^this laser DLL cannot stop a mark.*$/, "Dieser Lasertreiber kann nicht stoppen. Im Notfall NOT-AUS benutzen."],
  [/^this laser DLL cannot move the layout.*$/, "Dieser Lasertreiber kann die Lage nicht verschieben: Platten einzeln markieren, ohne Ausrichten."],
  [/^already marked; re-mark needs a reason$/, "Schon markiert. Nachmarkieren nur mit Grund."],
  [/^load this (job|run) on the station first$/, "Erst an der Station laden."],
  [/^this job is not loaded$/, "Dieser Auftrag ist nicht geladen."],
  [/^job is (\w+)$/, (m) => `Der Auftrag ist „${jsLabel(m[1])}“.`],
  [/^only open or failed jobs can be cancelled$/, "Nur offene oder fehlgeschlagene Aufträge lassen sich abbrechen."],
  [/^(.+): the last attempt has no result; inspect the part and record it first$/, "$1: Der letzte Versuch hat kein Ergebnis. Teil prüfen und Ergebnis erfassen."],
  [/^(?:plate|position) (.+) has an attempt without result; resolve it first$/, "$1 hat einen Versuch ohne Ergebnis: erst klären."],
  [/^position (.+) is already marked; its values can no longer change$/, "$1 ist schon markiert: die Werte lassen sich nicht mehr ändern."],
  [/^position (.+) is already marked$/, "$1 ist schon markiert."],
  [/^position (.+) is marked: close it instead of deleting it$/, "$1 ist markiert: abschließen statt löschen."],
  [/^position (.+) is being marked right now: change it after the mark$/, "$1 wird gerade markiert: bitte nach dem Markieren ändern."],
  [/^position (.+) is in run (\d+) loaded at the laser: plan it after that run$/, "$1 ist in Lauf $2, der am Laser geladen ist: erst nach diesem Lauf neu planen."],
  [/^(.+) was changed in the office meanwhile: load again$/, "$1 wurde inzwischen im Büro geändert: bitte neu laden."],
  [/^the laser is marking: restart after the mark$/, "Der Laser markiert gerade: bitte nach dem Markieren neu starten."],
  [/^open: (.*) is neither 1 nor 0$/, "Spalte open: $1 ist weder 1 noch 0 – Zeile übersprungen."],
  [/^missing (order_no|position|order_no, position)$/, (m) => "Es fehlt " + m[1].replace("order_no", "die Auftragsnummer").replace("position", "die Position").replace(", ", " und ") + "."],
  [/^position must not contain '\/'$/, "Die Position darf kein „/“ enthalten."],
  [/^every plate of this run is marked or cancelled$/, "Alle Platten dieses Laufs sind markiert oder abgebrochen."],
  [/^a (.+) mm plate does not fit the (.+) mm field$/, "Eine Platte $1 mm passt nicht ins Markierfeld $2 mm."],
  [/^no template assigned to part type '?(.+?)'?; choose one$/, "Dem Teiletyp $1 ist keine Vorlage zugeordnet: oben eine Vorlage wählen."],
  [/^template '?(.+?)'? has no active version$/, "Die Vorlage $1 hat keine aktive Version (Vorlagen → Aktivieren)."],
  [/^template (.+) has no plate size.*$/, "Die Vorlage $1 hat keine Plattengröße (Vorlagen → Schritt 4)."],
  [/^template version is not active$/, "Diese Vorlagenversion ist nicht aktiv."],
  [/^template file changed outside the portal$/, "Die .ezd wurde außerhalb des Portals geändert: als neue Version hochladen."],
  [/^the \.ezd file is missing.*$/, "Die .ezd-Datei fehlt oder wurde außerhalb des Portals geändert: als neue Version hochladen."],
  [/^the DLL saved the edited file with other changes too: it is not used$/, "Die DLL hat beim Speichern noch mehr verändert als gewünscht – die Datei wird nicht verwendet."],
  [/^the objects of this version have not been measured.*$/, "Die Objekte dieser Version sind noch nicht vermessen: Laser verbinden und Felder neu lesen."],
  [/^(\w+): there is no object (.+)$/, "$1: es gibt kein Objekt $2."],
  [/^(\w+): the name (.+) is taken$/, "$1: der Name $2 ist schon vergeben."],
  [/^(\w+): (\d+) objects are named (.+?):.*$/, "$1: $2 Objekte heißen $3 – in SIC Laser PC verschiedene Namen geben."],
  [/^two objects would have the same name$/, "Zwei Objekte hätten denselben Namen."],
  [/^the laser DLL cannot read this \.ezd$/, "Die Laser-DLL kann diese .ezd nicht lesen: in SIC Laser PC öffnen, speichern und erneut hochladen."],
  [/^buttons and switches cannot be changed while marking: after the mark$/, "Tasten und Schalter lassen sich während des Markierens nicht ändern: bitte nach dem Markieren."],
  [/^template cannot be activated$/, "Die Vorlage kann noch nicht aktiviert werden (was fehlt, steht oben)."],
  [/^field validation failed$/, "Die Werte passen nicht zur Vorlage"],
  [/^the laser must be connected and Idle.*$/, () => laserNotReadyText()],
  [/^template name: .*$/, "Vorlagenname: nur Buchstaben, Ziffern, - und _ (bis 60 Zeichen)."],
  [/^give the template a name$/, "Bitte der Vorlage einen Namen geben."],
  [/^expected an \.ezd file or a template package.*$/, "Bitte eine .ezd-Datei oder ein Vorlagenpaket (.zip) wählen."],
  [/^select at least one entry$/, "Bitte mindestens einen Eintrag wählen."],
  [/^source database unreachable.*$/, "Die Quelldatenbank ist nicht erreichbar: manuelle Eingabe benutzen."],
  [/^password must have at least 8 characters$/, "Das Passwort braucht mindestens 8 Zeichen."],
  [/^output bit must be 0\.\.15$/, "Ausgang muss zwischen 0 und 15 liegen."],
  [/^(\w+) must be greater than 0$/, "$1 muss größer als 0 sein."],
  [/^(\w+) must be a number$/, "$1 muss eine Zahl sein."],
  [/^expected a \.dxf file$/, "Bitte eine .dxf-Datei wählen."],
  [/^not a readable DXF file.*$/, "Die Datei ist keine lesbare DXF-Zeichnung."],
  [/^the drawing has no geometry$|^the drawing has nothing in model space$/, "Die Zeichnung enthält nichts, was markiert werden kann."],
  [/^the file is empty$/, "Die Datei ist leer."],
  [/^the portal cannot read DXF files.*$/, "Das Portal kann keine DXF-Dateien lesen (Python-Paket ezdxf fehlt)."],
  [/^the template already has an object named (.+)$/, "Die Vorlage hat schon ein Objekt namens $1: einen anderen Objektnamen wählen."],
  [/^scale must be greater than 0$/, "Der Maßstab muss größer als 0 sein."],
  [/^(align|pen) must be 0\.\.(\d+)$/, "$1 muss zwischen 0 und $2 liegen."],
  [/^the DXF is larger than (\d+) MB$/, "Die DXF-Datei ist größer als $1 MB."],
  [/^the base template's \.ezd is missing.*$/, "Die .ezd der Basisvorlage fehlt oder wurde außerhalb des Portals geändert."],
  [/^.*this MarkEzd\.dll has no lmc1_AddFileToLib.*$/, "Diese MarkEzd.dll kann keine Dateien einfügen (lmc1_AddFileToLib fehlt): die DXF in SIC Laser PC einfügen."],
  [/^object name: .*$/, "Objektname: nur Buchstaben, Ziffern, - und _ (bis 60 Zeichen)."],
];
// Why the laser cannot do it right now, from the live state. The office has no Connect button:
// it is not sent to one.
function laserNotReadyText() {
  if (!agent) return t("err.unreachable");
  if (agent.state === "Error") return `${t("laserIsError")} ${explainError(agent)}`;
  if (agent.state === "Offline") return offlineText(agent);
  if (["Marking", "Preview"].includes(agent.state)) return tf("laserBusy", { s: stLabel(agent.state) });
  return t(me && me.is_station ? "laserNeedsConnect" : "laserNeedsConnectOffice");
}
// Offline: who released it, or that SIC Laser PC holds the board (seen at the last connect), and
// that editing goes on regardless.
let released = null;  // /api/station's "released": who pressed Freigeben / Zurücksetzen last
function offlineText(a) {
  const atStation = me && me.is_station;
  const parts = [];
  if (released) {
    const time = new Date(released.at * 1000).toLocaleTimeString(lang === "de" ? "de-DE" : "en-GB", { hour: "2-digit", minute: "2-digit" });
    parts.push(tf("releasedBy", { by: released.by || "?", where: t(released.at_station ? "releasedStation" : "releasedOffice"),
      time, job: released.job ? tf("releasedJob", { job: released.job }) : "" }));
  }
  const owner = a && a.board_owner ? String(a.board_owner.name || "").replace(/\.exe$/i, "") : "";
  if (owner) parts.push(tf(atStation ? "ownerHolds" : "ownerHoldsOffice", { name: owner }));
  else parts.push(t(atStation ? "notReady" : "notReadyOffice"));
  return parts.join(" ");
}
function stationInfo(st) {  // what every /api/station answer brings besides the agent
  agent = st.agent;
  released = st.released || null;
}

// A server or agent message as the screen shows it: values in the units of the fields, in German
// when the screen is German.
function shownMessage(msg) {
  msg = String(msg == null ? "" : msg);
  // "pen 1 freq must be 20000..40000" (Hz): the field shows kHz.
  const m = msg.match(/^pen (\d+) (\w+) must be (-?[\d.e+]+)\.\.(-?[\d.e+]+)$/);
  if (m && PEN_UNIT[m[2]]) {
    msg = tf("penRangeMsg", { pen: m[1], what: penLabel(m[2]), lo: penVal(m[2], Number(m[3])), hi: penVal(m[2], Number(m[4])), unit: PEN_UNIT[m[2]] });
    return msg;
  }
  return lang === "de" ? deMessage(msg) : msg;
}

// An attempt's note or error as the attempts table shows it ("not fired: <why>").
function noteShown(n) {
  if (!n) return n;
  const m = /^not fired: (.*)$/.exec(String(n));
  return m ? (lang === "de" ? "Nicht gelasert: " : "not fired: ") + shownMessage(m[1]) : shownMessage(n);
}

function deMessage(msg) {
  const foc = msg.match(/^(camera: .*) \(focus: ([\d.]+) mm off, set the focus first\)$/);
  if (foc) return deMessage(foc[1]) + " Der Fokus liegt " + foc[2].replace(".", ",") + " mm daneben: zuerst den Fokus einstellen (Fokus prüfen).";
  for (const [re, out] of DE_MESSAGES) {
    const m = msg.match(re);
    if (m) return typeof out === "function" ? out(m) : msg.replace(re, out);
  }
  return msg;
}

// A button (or the submit button of a form) is disabled while its call runs: a double tap on the
// touch screen must not send it twice.
const run = (fn) => async (...a) => {
  const ev = a[0];
  const tg = ev && typeof ev === "object" && "currentTarget" in ev ? ev.currentTarget : null;
  // A click handled for a whole list (e.g. the queue's runs) locks the button that was hit, so a
  // double tap on "Laden" does not create the run twice.
  const hit = tg && tg.tagName !== "BUTTON" && ev.type === "click" && ev.target && ev.target.closest
    ? ev.target.closest("button") : null;
  const btn = tg && tg.tagName === "BUTTON" ? tg
    : (ev && ev.type === "submit" && ev.submitter) || (hit && tg.contains(hit) ? hit : null);
  if (btn) {
    if (btn.dataset.busy) { if (ev.type === "submit") ev.preventDefault(); return; }
    btn.dataset.busy = "1"; btn.disabled = true;
  }
  try { await fn(...a); } catch (e) { if (e.message !== "401") toast(e.message, 7000, true); }
  finally { if (btn) { delete btn.dataset.busy; btn.disabled = false; } }
};

/* ------------------------------------------------------------ chrome */

function applyChrome() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = t(el.dataset.t)));
  document.querySelectorAll("[data-role=admin]").forEach((el) => (el.hidden = !isAdmin()));
  document.querySelectorAll("[data-role=operator]").forEach((el) => (el.hidden = !isOperator()));
  $("#nav").hidden = $("#agentbar").hidden = $("#userbox").hidden = !me;
  if (me) { $("#username").textContent = me.username; $("#logout").title = me.username; }
  $("#lang").textContent = lang === "de" ? "EN" : "DE";
  $("#lang").setAttribute("aria-label", lang === "de" ? "English" : "Deutsch");
  $("#lang").title = lang === "de" ? "English" : "Deutsch";
  let h = location.hash.split("/")[1] || "queue";
  if (h === "manual") h = "queue";  // reached from the queue
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#/" + h));
  const nav = $("header nav"), here = nav && nav.querySelector("a.active");  // on a phone the menu scrolls sideways
  if (here && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = here.offsetLeft - nav.offsetLeft - (nav.clientWidth - here.offsetWidth) / 2;
}

// Signal tower: red = error / no laser service, yellow = laser active (blinks while marking), green = ready.
function setTower(el, state) {
  if (!el) return;
  el.querySelector(".r").classList.toggle("on", ["Error", "unreachable", "noportal"].includes(state));
  el.querySelector(".y").classList.toggle("on", ["Preview", "Marking"].includes(state));
  el.querySelector(".y").classList.toggle("blink", state === "Marking");
  el.querySelector(".g").classList.toggle("on", ["Idle", "Loaded"].includes(state));
}
const towerHtml = () => `<div class="tower" aria-hidden="true"><i class="r"></i><i class="y"></i><i class="g"></i></div>`;

function explainError(a) {
  if (!a) return t("err.unreachable");
  const le = a.last_error;
  if (!le) return "";
  const known = { 1: "err.1", 2: "err.2", 3: "err.3", 4: "err.4" }[le.code];
  if (known) return t(known);
  const m = le.message || "";
  // MarkEzd.dll itself could not be loaded (missing, its companion files missing, 64/32-bit): code -1
  // like a hang, but "Neu verbinden" cannot help – the folder setting or the files must be fixed.
  if (/Failed to load dynlib|WinError (126|193)|could not find module|not a valid Win32|cannot load library|MarkEzd\.dll not found/i.test(m)) {
    return t("err.dllLoad");
  }
  if (le.code === -10 || le.call === "worker" || /no answer|not respond|did not return|did not end/i.test(m)) return t("err.hang");
  return t("err.generic");
}

const stationOp = () => me && me.is_station && isOperator();
// Before an action that needs the laser: at the station, connect (or reconnect after an error) first.
async function ensureConnected() {
  if (!stationOp()) return;
  try { stationInfo(await api("GET", "/api/station")); } catch (e) { /* keep the last known state */ }
  if (agent && ["Offline", "Error"].includes(agent.state)) {
    const st = await api("POST", "/api/station/reconnect");
    if (st && st.state) agent = st;
  }
}
const reconnect = run(async () => { await api("POST", "/api/station/reconnect"); });

// Header: which job or run the laser has loaded, as a link to it ("B8" = run 8, "18" = job 18).
const loadedNames = {};  // job id -> "V26-2003 / 010", looked up once
let loadedBy = { id: "", user: "" };  // who loaded the job now on the laser
function showLoadedJob(state) {
  const a = $("#agentjob");
  if (!a) return;
  const id = agent && agent.job && ["Loaded", "Preview", "Marking"].includes(state) ? String(agent.job.job_id) : "";
  if (!id) { a.hidden = true; return; }
  const run_ = /^B(\d+)$/.exec(id);
  const n = agent.job.slots ? agent.job.slots.length : 1;
  a.href = run_ ? `#/batch/${run_[1]}` : `#/job/${id}`;
  const by = loadedBy.id === id && loadedBy.user ? ` · ${loadedBy.user}` : "";
  a.textContent = (run_ ? tf("loadedRun", { id: run_[1], n }) : loadedNames[id] || tf("loadedJob", { id })) + by;
  a.title = t("openLoaded");
  a.hidden = false;
  if (loadedBy.id !== id) {  // who loaded it: asked once per loaded job
    loadedBy = { id, user: "" };
    api("GET", "/api/station").then((s) => {
      if (s.loaded_by && s.loaded_by.job_id === id) { loadedBy = { id, user: s.loaded_by.username }; showLoadedJob(agent ? agent.state : ""); }
    }).catch(() => {});
  }
  if (!run_ && !loadedNames[id] && /^\d+$/.test(id)) {
    loadedNames[id] = tf("loadedJob", { id });  // ask once
    api("GET", "/api/jobs/" + id).then((j) => {
      loadedNames[id] = j.order_no ? `${j.order_no}${j.position ? " / " + j.position : ""}` : tf("loadedJob", { id });
      if (agent && agent.job && String(agent.job.job_id) === id) showLoadedJob(agent.state);
    }).catch(() => {});
  }
}

function renderAgent() {
  const state = portalLost ? "noportal" : agent ? agent.state : "unreachable";
  setTower($("#agentbar .tower"), state);
  const s = $("#agentstate");
  s.textContent = stLabel(state);
  s.className = "st-" + state;
  showLoadedJob(state);
  const sub = [];
  const testMode = !portalLost && agent && agent.test_mode;
  if (testMode) sub.push(t("testModeBar"));  // first and highlighted: nothing is marked
  if (agent && (agent.door_state || agent.door_open != null)) sub.push(doorText(agent));
  if (me && !me.is_station) sub.push(t("officePc"));  // here nothing can be marked
  $("#agentsub").textContent = portalLost ? "" : sub.join(" · ");
  $("#agentsub").classList.toggle("warnval", !!testMode);
  const b = $("#statusAct");
  b.hidden = true;
  if (stationOp() && agent && ["Preview", "Marking"].includes(state)) {
    b.hidden = false; b.className = "small stopbtn"; b.textContent = t("stopShort");
    b.onclick = () => run(() => api("POST", "/api/stop"))();  // never held back while an earlier Stop runs
  } else if (stationOp() && agent && ["Error", "Offline"].includes(state)) {
    b.hidden = false; b.className = "small primary"; b.textContent = state === "Error" ? t("reconnect") : t("connectShort");
    b.onclick = reconnect;
  }
  if (current.onAgent) current.onAgent(agent);
}

// On the station screens: say plainly when the laser cannot work, and how to fix it.
function laserBanner() {
  if (!stationOp()) return "";
  if (!agent) return `<div class="warn bad">${esc(t("err.unreachable"))}</div>`;
  if (agent.state === "Error") return `<div class="warn bad">${esc(stLabel("Error"))}: ${esc(explainError(agent))}</div>`;
  if (agent.state === "Offline") return `<div class="warn">${esc(offlineText(agent))}</div>`;
  return sigWarnings(agent).map((w) => `<div class="warn bad">${esc(w)}</div>`).join("");
}

// A button at the machine (Start or Stop of laser.io_signals, or laser.start_input_bit), as the agent saw the press.
// START marks the job open on this screen, like a tap on Mark; when that cannot be done the screen
// says why, so a press is never lost without a word. STOP is done by the agent itself.
function onButton(ev) {
  if (!me || !me.is_station) return;
  if (ev.button === "stop") { if (["Marking", "Preview"].includes(ev.state)) toast(t("btnStop")); return; }
  if (ev.button !== "start") return;
  // The calibration window waits for this press: the button box closes the door only on START.
  if (calOnStart && !ev.ack) {
    api("POST", "/api/station/button-seen", { seq: ev.seq, button: "start", action: "calibrate", reason: "", page: location.hash }).catch(() => {});
    calOnStart();
    return;
  }
  const b = document.querySelector("#bMark");
  // After a fault the button box takes START as its acknowledgement: the agent says so, nothing is marked.
  // Any window open (a question, laser settings, pens, focus, alignment): START would mark with what
  // is half set there. The operator closes it first. The enlarged preview only shows: no reason.
  const why = ev.ack ? t("btnStartAck") : document.querySelector("dialog[open]:not(#pzDlg)") ? t("btnStartDialog")
    : !b ? t(agent && agent.job ? "btnStartNoPage" : "btnStartNoJob")
    : b.disabled ? t(agent && agent.door_open ? "btnStartDoor" : "btnStartNotReady") : null;
  // On record in the portal's log, next to the agent's own line for the same press number.
  api("POST", "/api/station/button-seen", { seq: ev.seq, button: "start", action: why ? "none" : "mark",
    reason: (ev.ack ? "acknowledgement of a fault (" + ev.ack + "); " : "") + (why || ""), page: location.hash }).catch(() => {});
  if (why) toast(t("btnStart") + " " + why, 8000, true);
  else b.click();
}

let events = null;
// The portal cannot be reached (restarted, ended, network): nothing shown is current any more, so
// the header says so instead of the last state (a green "Bereit" that is no longer true).
let portalLost = false;
function setPortalLost(lost) {
  if (lost === portalLost) return;
  portalLost = lost;
  if (lost) agent = null;
  renderAgent();
  if (!lost && me) {  // back: live state again, and the page's data
    startEvents();
    api("GET", "/api/station").then((st) => { stationInfo(st); renderAgent(); }).catch(() => {});
    if (current.onData && !pageBusy()) current.onData();
  }
}
function startEvents() {
  if (events) events.close();
  events = new EventSource("/api/events");
  // The browser tries again by itself after a dropped stream; until then the state is not known.
  // A stream it gave up on (CLOSED) is opened again by the 4 s check once the portal answers.
  events.onerror = () => {
    if (agent) { agent = null; renderAgent(); }
    if (events && events.readyState === EventSource.CLOSED) setPortalLost(true);
  };
  events.onopen = () => {  // (again): the state now, not only at its next change
    api("GET", "/api/station").then((st) => { stationInfo(st); renderAgent(); }).catch(() => {});
  };
  events.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.type === "state") {
      const was = agent ? agent.state : null;
      agent = ev;
      if (ev.state === "Offline" && was !== "Offline")  // who released it, for the notice
        api("GET", "/api/station").then((st) => {
          released = st.released || null;
          renderAgent();
          if (current.onAgent) current.onAgent(agent, true);  // the page's notice says who released it
        }).catch(() => {});
      else if (ev.state !== "Offline") released = null;
      renderAgent();
      placeEvent();
      document.querySelectorAll(".camview").forEach(camDraw);  // a measurement shown ends when the layout moves
    }
    else if (ev.type === "button") onButton(ev);
    else if (ev.type === "agent_offline") { agent = null; renderAgent(); }
    else if (ev.type === "attempt" && current.onAttempt) current.onAttempt(ev);
  };
}

/* ------------------------------------------------------------ login */

function renderLogin() {
  applyChrome();
  $("#pageAct").innerHTML = "";
  $("#main").innerHTML = `<div class="card login"><div class="brand">${towerHtml()}<h1>SickShitLaser</h1></div>
    <form id="lf"><input name="u" placeholder="${t("user")}" aria-label="${t("user")}" autocomplete="username" required>
    <input name="p" type="password" placeholder="${t("password")}" aria-label="${t("password")}" autocomplete="current-password" required>
    <button class="primary" style="width:100%">${t("login")}</button></form>
    <button id="loginLang" class="linkish" type="button">${lang === "de" ? "English" : "Deutsch"}</button></div>`;
  $("#loginLang").onclick = () => $("#lang").click();
  $("#lf").onsubmit = run(async (e) => {
    e.preventDefault();
    await api("POST", "/api/login", { username: e.target.u.value, password: e.target.p.value });
    await boot();
  });
}

/* ------------------------------------------------------------ queue */

let templatesCache = null;
async function activeTemplates() {
  templatesCache = (await api("GET", "/api/templates")).templates.filter((x) => x.active);
  return templatesCache;
}

// Freigeben from the office while the station has a job loaded (or the red light on) takes the
// operator's work away: asked first, naming the job and who loaded it.
async function releaseLaser() {
  try {
    return await api("POST", "/api/station/disconnect");
  } catch (e) {
    const b = (e && e.data && typeof e.data === "object") ? e.data : {};
    if (b.error !== "laser_in_use") throw e;
    const body = tf("releaseAsk", { job: b.label || b.job_id, by: b.by ? tf("releaseAskBy", { by: b.by }) : "",
      red: b.state === "Preview" ? t("releaseAskRed") : "" });
    if (!(await ask({ title: t("release"), body, okLabel: t("releaseDo"), danger: true }))) return null;
    return api("POST", "/api/station/disconnect?force=true");
  }
}

// The body of a failed call ({error, missing, refs}), whether the server sends it flat or under "detail".
// Load onto the laser. If another person's job is loaded, ask before taking the laser over
// (their page then cannot mark any more: the server checks what is loaded). Resolves null if not.
// auto: loading by itself on opening a page – then never ask, just leave the other job loaded.
// Whether replacing the loaded job loses work: a run of several plates, an alignment, changed pens.
function loadedHasWork(j) {
  const a = (j && j.align) || {};
  return !!j && ((j.slots || []).length > 1 || Object.keys(j.pens || {}).length > 0 || (j.pens_off || []).length > 0
    || !!a.dx || !!a.dy || !!a.angle);
}

// Opening a job or run page loads it at once (auto). OTHER: something else is loaded now; if that
// has work in it, ask first instead of replacing it by a tap on a link.
async function autoLoad(url, body, other) {
  const j = agent && agent.job;
  if (other && loadedHasWork(j)) {
    const run_ = /^B(\d+)$/.exec(j.job_id || "");
    const what = run_ ? tf("loadedRun", { id: run_[1], n: (j.slots || []).length }) : loadedNames[j.job_id] || tf("loadedJob", { id: j.job_id });
    if (!(await ask({ title: t("replaceQ"), body: tf("replaceBody", { job: what }), okLabel: t("replaceOk"), danger: true }))) return null;
  }
  return loadOnLaser(url, body, { auto: true });
}

async function loadOnLaser(url, body, { auto = false } = {}) {
  try {
    return await api("POST", url, body);
  } catch (e) {
    const b = (e && e.data && typeof e.data === "object") ? e.data : {};  // {error, job_id, by, at}
    if (b.error !== "loaded_by_other") throw e;
    if (auto) return null;
    const run_ = /^B(\d+)$/.exec(b.job_id || "");
    const what = run_ ? tf("loadedRun", { id: run_[1], n: "?" }).replace(/ · .*$/, "") : loadedNames[b.job_id] || tf("loadedJob", { id: b.job_id });
    const ok = await ask({ title: t("takeOverTitle"),
      body: b.by ? tf("takeOverBody", { job: what, by: b.by, at: fmtTime(b.at) }) : tf("takeOverUnknown", { job: what }),
      okLabel: t("takeOver"), danger: true });
    if (!ok) return null;
    return api("POST", url + (url.includes("?") ? "&" : "?") + "force=true", body);
  }
}

function errBody(e) {
  const d = (e && e.data && typeof e.data === "object") ? e.data : {};
  const det = d.detail && typeof d.detail === "object" && !Array.isArray(d.detail) ? d.detail : {};
  const error = d.error || det.error || "";
  const missing = d.missing || det.missing || (/_required$/.test(error) && !det.refs && !det.error ? det : {});
  return { error, missing: missing || {}, refs: d.refs || det.refs || (Array.isArray(d.detail) ? d.detail : []) };
}

const fmtDay = (s) => { if (!s) return ""; const [y, m, d] = String(s).split("-"); return lang === "de" && d ? `${d}.${m}.${y}` : String(s); };
const dueChip = (it) => {
  if (!it.laser_date) return `<span class="badge due-none">${t("noDate")}</span>`;
  const word = it.due === "overdue" ? t("overdue") : it.due === "today" ? t("todayDue") : "";
  return `<span class="badge${it.due ? " due-" + esc(it.due) : ""}">${esc(fmtDay(it.laser_date))}${word ? " · " + word : ""}</span>`;
};
const META_COLS = ["ref", "order_no", "position", "part_type", "open"];
const valsHtml = (it) => Object.entries(it.values || {}).filter(([k, v]) => !META_COLS.includes(k) && v !== "" && v != null).slice(0, 6)
  .map(([k, v]) => `<span class="pv"><small>${esc(k)}</small> <span class="val">${esc(v)}</span></span>`).join("");

// Queue: the values the position's template needs (missing ones in red), else what it has.
const planValsHtml = (it) => {
  const needs = it.needs || [];
  if (!needs.length) return valsHtml(it);
  const miss = new Set(it.missing || []);
  return [...needs, ...[...miss].filter((k) => !needs.includes(k))].map((k) => (miss.has(k) ? `<span class="pv miss"><small>${esc(k)}</small> ${esc(t("valMissing"))}</span>`
    : `<span class="pv"><small>${esc(k)}</small> <span class="val">${esc((it.values || {})[k] || "–")}</span></span>`)).join("");
};

// A value's unit, picked inside the value's field. INFO is what /api/template-columns says of the
// position's template: the unit column of value column C, or undefined.
const unitColOf = (info, c) => Object.keys((info && info.unit_of) || {}).find((u) => info.unit_of[u] === c);
// The unit a position has for value column C (OLD: where it was kept up to 0.8.28).
const unitStored = (info, u, vals) => vals[u] || vals[Object.keys((info && info.unit_old) || {}).find((o) => info.unit_old[o] === u)] || "";
// The template's default unit is the first; what is shown is what is saved with the value, so a
// unit never changes by itself. A unit stored that the template does not list stays on offer, marked:
// another has to be chosen.
const unitSelHtml = (units, cur, attrs) => `<select ${attrs}${cur && !units.includes(cur) ? ` aria-invalid="true"` : ""}>${
  [...units, ...(cur && !units.includes(cur) ? [cur] : [])].map((u) => `<option ${u === (cur || units[0]) ? "selected" : ""}>${esc(u)}</option>`).join("")}</select>`;
// A unit typed with the value is the unit chosen ("10 bar").
const unitTyped = (inp) => {
  const sel = inp.matches && inp.matches(".uval > input") ? inp.parentElement.querySelector("select") : null;
  if (!sel) return null;
  const u = [...sel.options].map((o) => o.value).filter((x) => x && inp.value.trim().endsWith(x)).sort((a, b) => b.length - a.length)[0];
  if (u) sel.value = u;
  return sel;
};
document.addEventListener("input", (e) => unitTyped(e.target));

// Edit one position's values: the template's columns first (missing ones marked), then the others.
// Resolves to the new values or null.
async function askValues(it) {
  const info = it.template_name
    ? await api("GET", "/api/template-columns?name=" + encodeURIComponent(it.template_name)).catch(() => ({})) : {};
  const choices = info.choices || {}, unitOld = info.unit_old || {};
  const d = $("#dlg");
  const vals = it.values || {}, miss = new Set(it.missing || []);
  const cols = [...(it.needs || [])];
  Object.keys(vals).forEach((k) => { if (!META_COLS.includes(k) && !cols.includes(k) && !cols.includes(unitOld[k])) cols.push(k); });
  miss.forEach((k) => { if (!cols.includes(k)) cols.push(k); });   // what a refusal names can be filled in here
  d.innerHTML = `<form method="dialog"><h2>${esc(tf("editValsTitle", { ref: it.ref }))}</h2>
    <p class="muted">${esc(it.template_name ? tf("editValsBody", { tpl: it.template_name }) : "")}</p>
    <div class="dlgfields">${cols.map((c, i) => {
      if (cols.includes((info.unit_of || {})[c])) return "";  // in its value's field
      const u = cols.indexOf(unitColOf(info, c)), lacks = miss.has(c) || (u >= 0 && miss.has(cols[u]));
      return `<label class="${lacks ? "miss" : (it.needs || []).includes(c) ? "" : "unused"}">
      <span><b>${esc(c)}</b>${lacks ? ` · ${esc(t("valMissing"))}` : ""}</span>
      <span class="uval"><input data-i="${i}" value="${esc(vals[c] || "")}"${choices[c] ? ` list="vch-${i}" placeholder="${esc(choices[c][0])}"` : ""}>${
        u >= 0 ? unitSelHtml(choices[cols[u]], unitStored(info, cols[u], vals), `data-i="${u}" aria-label="${esc(cols[u])}"`) : ""}</span>
      ${choices[c] ? `<datalist id="vch-${i}">${choices[c].map((x) => `<option value="${esc(x)}">`).join("")}</datalist>` : ""}</label>`;
    }).join("")}</div>
    <div class="row"><button value="" formnovalidate>${t("cancel")}</button><button value="ok" class="primary">${t("save")}</button></div></form>`;
  return new Promise((resolve) => {
    d.onclose = () => {
      if (!d.returnValue) return resolve(null);
      const out = {};
      Object.entries(vals).forEach(([k, v]) => { if (!META_COLS.includes(k)) out[k] = v; });
      cols.forEach((c, i) => (out[c] = d.querySelector(`[data-i="${i}"]`).value.trim()));
      // A unit shown beside an empty value says nothing.
      Object.entries(info.unit_of || {}).forEach(([u, c]) => { if (!out[c] && !vals[u] && out[u] === (choices[u] || [])[0]) out[u] = ""; });
      resolve(out);
    };
    d.returnValue = "";
    d.showModal();
    const first = d.querySelector("label.miss input") || d.querySelector("input");
    if (first) first.focus();
  });
}

// A dialog with one select; resolves to the chosen value or null.
function askSelect({ title, body = "", options, okLabel = null }) {
  const d = $("#dlg");
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2>${body ? `<p>${esc(body)}</p>` : ""}
    <select id="dlgSel" style="width:100%">${options.map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("")}</select>
    <div class="row"><button value="" formnovalidate>${t("cancel")}</button><button value="ok" class="primary">${esc(okLabel || t("ok"))}</button></div></form>`;
  return new Promise((resolve) => {
    d.onclose = () => resolve(d.returnValue ? $("#dlgSel").value : null);
    d.returnValue = "";
    d.showModal();
  });
}

/* Moving positions to another template asks every time: only for the next marking, or saved for the
   order. Missing values of the new template are asked for in the same dialog. Resolves to
   {scope, values} or null. */
function askScope(tplName, missing, choices = {}) {
  const d = $("#dlg");
  const rows = Object.entries(missing || {}).flatMap(([ref, cols]) => (cols || []).map((c) => [ref, c]));
  d.innerHTML = `<form method="dialog"><h2>${esc(tf("scopeTitle", { tpl: tplName || t("noTplGroup") }))}</h2><p>${esc(t("scopeBody"))}</p>
    ${rows.length ? `<p>${esc(t("scopeMissing"))}</p><div class="dlgfields">${rows.map(([ref, c], i) =>
      `<label><span>${esc(ref)} · <b>${esc(c)}</b></span>${choices && choices[c]
        ? `<select data-i="${i}" required><option value=""></option>${choices[c].map((u) => `<option>${esc(u)}</option>`).join("")}</select>` : `<input data-i="${i}" required>`}</label>`).join("")}</div>` : ""}
    <div class="row"><button value="" formnovalidate>${t("cancel")}</button><button value="once">${t("scopeOnce")}</button>
      <button value="order" class="primary">${t("scopeOrder")}</button></div></form>`;
  return new Promise((resolve) => {
    d.onclose = () => {
      const v = d.returnValue;
      if (!v) return resolve(null);
      const values = {};
      rows.forEach(([ref, c], i) => { (values[ref] = values[ref] || {})[c] = d.querySelector(`[data-i="${i}"]`).value.trim(); });
      resolve({ scope: v, values });
    };
    d.returnValue = "";
    d.showModal();
    const f = d.querySelector("input");
    if (f) f.focus();
  });
}

/* The Warteschlange as a planning board: template group → run → order → positions. Drag and drop
   (mouse anywhere on a row, touch on the ⠿ handle so the page still scrolls), ▲▼ for single steps. */
async function viewQueue() {
  const main = $("#main");
  const canPlan = isOperator();
  main.innerHTML = `${laserBanner()}<div class="card"><div class="scan">
      <input id="q" placeholder="${t("search")}" aria-label="${t("search")}" autofocus>
      ${canPlan ? `<button id="manualBtn">${t("manual")}</button>` : ""}</div>
      ${canPlan ? `<p class="muted small-text" style="margin:10px 0 0">${esc(t("queueHint"))}</p>` : ""}</div>
    <div id="qadd"></div>
    <div id="qres" class="plan${canPlan ? "" : " readonly"}"></div>`;

  let plan = null;
  let refGroup = new Map();  // ref → group index
  const ticked = new Set();  // no checkboxes any more: stays empty (dragging moves one position or one order)
  const collapsed = new Set(JSON.parse(localStorage.getItem("planCollapsed") || "[]"));
  const saveCollapsed = () => localStorage.setItem("planCollapsed", JSON.stringify([...collapsed].slice(-300)));
  const q = () => ($("#q") ? $("#q").value.trim() : "");
  const groupItems = (g) => g.runs.flatMap((r) => r.items);
  const allItems = () => (plan ? plan.groups.flatMap((g, gi) => groupItems(g).map((it) => ({ it, g, gi }))) : []);
  const selectedRefs = () => allItems().filter((x) => ticked.has(x.it.ref)).map((x) => x.it.ref);
  const res = $("#qres");

  const updateSel = () => {
    if (!$("#selbar")) return;
    $("#selbar").hidden = ticked.size < 1;
    $("#selN").textContent = `${ticked.size} ${t("selected")}`;
  };

  // "5 Platten · noch 1 frei": how many plates, and whether more fit into the run.
  const fillText = (k, c) => (k === 1 ? t("planPlate1") : tf("planPlates", { k }))
    + (c > 1 ? " · " + (k >= c ? t("planFull") : tf("planFree", { n: c - k })) : "");
  // first / last: the item's run is the group's first / last (▲ / ▼ move it one run up / down).
  const itemHtml = (g, gi, it, first, last) => `<div class="pitem" data-ref="${esc(it.ref)}" data-gi="${gi}">
      ${canPlan ? `<span class="grip" title="${esc(t("dragHint"))}" aria-hidden="true">⠿</span>` : ""}
      <b class="ppos">${esc(it.position)}</b>
      <span class="pvals">${planValsHtml(it)}${it.part_type ? `<span class="pv"><small>${t("part")}</small> ${esc(it.part_type)}</span>` : ""}</span>
      ${it.once_template_name ? `<span class="badge once" title="${esc(t("template"))}: ${esc(it.order_template_name || "–")}">${t("onceBadge")}</span>`
        : it.item_template_name && it.item_template_name !== it.order_template_name ? `<span class="badge">${t("ownTplBadge")}</span>` : ""}
      ${it.job_status === "Failed" ? `<span class="badge b-Failed">${t("psFailed")}</span>`
        : it.job_status === "Unknown" ? `<span class="badge b-Unknown">${t("psUnknown")}</span>` : ""}
      ${canPlan ? `<span class="pact">${first && last ? "" /* one run only: nowhere to move */ : `<button class="small icon up" ${first ? "disabled" : ""} aria-label="${t("moveUp")}" title="${t("moveUp")}">▲</button><button class="small icon down" ${last ? "disabled" : ""} aria-label="${t("moveDown")}" title="${t("moveDown")}">▼</button>`}<button class="small icon menu" aria-label="${t("more")}" title="${t("more")}">⋯</button></span>` : ""}
    </div>`;

  const blockHtml = (g, gi, b, perOrder, ri, nr) => {
    const key = (g.template_name || "") + "|" + b.order_no;
    const closed = collapsed.has(key);
    const n = perOrder[b.order_no];
    return `<div class="porder${closed ? " collapsed" : ""}" data-key="${esc(key)}" data-gi="${gi}">
      <div class="ohead">
        ${canPlan ? `<span class="grip" title="${esc(t("dragHint"))}" aria-hidden="true">⠿</span>` : ""}
        <button class="small icon tog" aria-expanded="${!closed}" aria-label="${esc(b.order_no)}">${closed ? "▸" : "▾"}</button>
        <b class="ono">${esc(b.order_no)}</b>${dueChip(b.items[0])}
        ${b.items.length < n ? `<span class="badge split">${tf("splitOf", { k: b.items.length, n })}</span>` : `<span class="muted small-text">${tf("planPos", { n })}</span>`}
      </div>
      ${b.items.map((it) => itemHtml(g, gi, it, ri <= 0, ri >= nr - 1)).join("")}
    </div>`;
  };

  const posCmp = (a, b) => String(a.position).localeCompare(String(b.position), undefined, { numeric: true });
  // One run of the queue (fi = its place in plan.runs, the wanted order across all templates).
  const runHtml = (r, fi, nruns) => {
    const gi = plan.groups.findIndex((x) => x.template_name === r.template_name), g = plan.groups[gi];
    const perOrder = {};
    groupItems(g).forEach((it) => (perOrder[it.order_no] = (perOrder[it.order_no] || 0) + 1));
    const ri = r.index, nr = g.runs.length;
    // A run is lasered at once: each order once, its positions sorted; orders in the order they first come.
    const blocks = [], byNo = {};
    r.items.forEach((it) => {
      if (!byNo[it.order_no]) blocks.push((byNo[it.order_no] = { order_no: it.order_no, items: [] }));
      byNo[it.order_no].items.push(it);
    });
    blocks.forEach((b) => b.items.sort(posCmp));
    const notpl = r.template_name == null, searching = !!q();
    const name = notpl ? esc(t("noTplGroup")) : `${esc(r.template_name)}${r.version ? " v" + esc(r.version) : ""}`;
    const head = `<div class="prun-head">
        ${canPlan && !notpl ? `<span class="grip rungrip" title="${esc(t("dragRunHint"))}" aria-hidden="true">⠿</span>` : ""}
        <b>${tf("planRun", { n: fi + 1 })}</b><span class="badge tplname">${name}</span>
        ${notpl ? "" : `<span class="fill${r.items.length >= r.capacity ? " full" : ""}">${fillText(r.items.length, r.capacity)}</span>`}
        ${(() => { const n = r.items.filter((i) => i.missing && i.missing.length).length; return n ? `<span class="badge b-Failed">${tf("runMissing", { n })}</span>` : ""; })()}
        <span class="spacer"></span>
        ${canPlan && !notpl && !searching ? `<button class="small icon rup" ${fi <= 0 ? "disabled" : ""} title="${t("runUp")}" aria-label="${t("runUp")}">▲</button><button class="small icon rdown" ${fi >= nruns - 1 || (plan.runs[fi + 1] && plan.runs[fi + 1].template_name == null) ? "disabled" : ""} title="${t("runDown")}" aria-label="${t("runDown")}">▼</button>` : ""}
        ${stationOp() && r.template_id ? `<button class="small primary runload">${t("load")}</button>` : ""}</div>`;
    const warn = notpl ? `<div class="warn">${esc(t("noTplGroupHint"))}</div>`
      : r.layout_error ? `<div class="warn" title="${esc(r.layout_error)}">${esc(t("noPlateRun"))}</div>` : "";
    return `<section class="card prun${notpl ? " notpl" : ""}" data-gi="${gi}" data-run="${ri}" data-fi="${fi}"
        data-first="${esc(r.items[0].ref)}" data-last="${esc(r.items[r.items.length - 1].ref)}">${head}${warn}
      ${blocks.map((b) => blockHtml(g, gi, b, perOrder, ri, nr)).join("")}</section>`;
  };

  const render = () => {
    if (!$("#qres") || !plan) return;
    refGroup = new Map(allItems().map((x) => [x.it.ref, x.gi]));
    [...ticked].forEach((r) => { if (!refGroup.has(r)) ticked.delete(r); });
    const head = plan.source_ok === false ? `<div class="warn">${t("sourceDown")}</div><p class="err">${esc(plan.error || "")}</p>` : "";
    const runs = plan.runs || [];
    res.innerHTML = head + (runs.length ? runs.map((r, fi) => runHtml(r, fi, runs.length)).join("")
      : `<div class="card"><p class="muted">${t("noRecords")}</p></div>`);
    updateSel();
  };

  // Hits of the search that are not in the queue (e.g. company-database items): offer "In Warteschlange".
  const loadExtra = async (qs) => {
    const box = $("#qadd");
    if (!box) return;
    if (!qs || !canPlan) { box.innerHTML = ""; return; }
    let recs = [];
    try { recs = (await api("GET", "/api/queue?q=" + encodeURIComponent(qs))).records || []; } catch (e) { recs = []; }
    if (q() !== qs || !$("#qadd")) return;  // typed on, or another page opened meanwhile
    const out = recs.filter((r) => r.job_status !== "Marked" && !refGroup.has(r.ref));
    box.innerHTML = out.length ? `<div class="card"><h2>${t("notInQueue")}</h2><table><tbody>
      ${out.map((r) => `<tr><td><b>${esc(r.order_no)}</b></td><td>${esc(r.position)}</td><td>${esc(r.part_type)}</td>
        <td><span class="pvals">${valsHtml(r)}</span></td><td>${chip(r.job_status)}</td>
        <td style="text-align:right"><button class="small addq" data-ref="${esc(r.ref)}">${t("addToQueue")}</button></td></tr>`).join("")}
      </tbody></table></div>` : "";
    box.querySelectorAll(".addq").forEach((b) => (b.onclick = run(async () => {
      await api("POST", "/api/plan/add", { refs: [b.dataset.ref] });
      await load();
    })));
  };

  const load = run(async () => {
    const qs = q();
    const data = await api("GET", "/api/plan?q=" + encodeURIComponent(qs));
    if (!$("#qres") || q() !== qs) return;  // another page opened, or the search changed meanwhile
    plan = data;
    render();
    await loadExtra(qs);
  });
  // Write calls answer with the whole (unfiltered) plan: show it, or reload when a search is active.
  const setPlan = async (data) => {
    if (q()) await load();
    else if (data && data.groups) { plan = data; render(); }
    else await load();
  };

  // POST /api/plan/move, with the template dialog on 409 and a reload when the queue changed meanwhile.
  // Into a full run: its last position moves on to the next run. Say which, or it looks like nothing happened.
  const runRefs = (p, name, idx) => {
    const g = p && p.groups.find((x) => x.template_name === name), r = g && g.runs.find((x) => x.index === idx);
    return r ? r.items.map((i) => i.ref) : [];
  };
  const noteBumped = (before, full) => {
    if (full.run_index == null || q()) return;
    const now = runRefs(plan, full.template_name, full.run_index);
    const out = before.filter((r) => !now.includes(r) && !full.refs.includes(r));
    if (!out.length) return;
    const where = (ref) => plan.runs.findIndex((r) => r.items.some((i) => i.ref === ref)) + 1;
    toast(out.map((r) => tf("bumped", { ref: r, n: where(r) })).join(" · "), 7000);
  };
  const move = async (body) => {
    const full = Object.assign({ refs: [], template_name: null, before_ref: null, after_ref: null, run_index: null, scope: null, values: {} }, body);
    const before = full.run_index != null ? runRefs(plan, full.template_name, full.run_index) : [];
    try {
      await setPlan(await api("POST", "/api/plan/move", full));
      noteBumped(before, full);
      return true;
    } catch (e) {
      const b = errBody(e);
      if (b.error === "scope_required" || b.error === "values_required") {
        const ans = await askScope(full.template_name, b.missing, (e.data && (e.data.choices || (e.data.detail || {}).choices)) || {});
        if (!ans) return false;
        Object.entries(ans.values).forEach(([ref, vals]) => (full.values[ref] = Object.assign({}, full.values[ref] || {}, vals)));
        full.scope = ans.scope;
        return move(full);
      }
      if (b.error === "values_not_editable") { toast(tf("notEditable", { refs: b.refs.join(", ") }), 9000, true); return false; }
      if (b.error === "stale") { toast(t("stale"), 6000, true); await load(); return false; }
      throw e;
    }
  };
  // End of a group, counted in the unfiltered plan (a search shows fewer runs).
  const groupEnd = async (name) => {
    const full = q() ? await api("GET", "/api/plan") : plan;
    const g = full.groups.find((x) => x.template_name === name);
    return g ? g.runs.length : 0;
  };

  // ▲ / ▼: one run up / down (inside a run the sequence does not matter).
  const step = (ref, g, dir) => {
    const ri = g.runs.findIndex((r) => r.items.some((x) => x.ref === ref)), to = g.runs[ri + dir];
    if (ri < 0 || !to) return;
    return move({ refs: [ref], template_name: g.template_name, run_index: to.index != null ? to.index : ri + dir });
  };

  const itemMenu = async (ref, g) => {
    const refs = ticked.has(ref) ? selectedRefs() : [ref];
    const what = refs.length > 1 ? tf("planPos", { n: refs.length }) : ref;
    const it = groupItems(g).find((x) => x.ref === ref);
    const v = await ask({ title: tf("itemMenu", { ref: what }), choices: [
      { value: "edit", label: t("editVals"), cls: it && it.missing && it.missing.length ? "primary" : "" },
      { value: "tpl", label: t("otherTpl") }, { value: "reset", label: t("resetOrder") },
      { value: "remove", label: t("removeFromQueue"), cls: "danger" }] });
    if (v === "edit") {
      if (!it) return;
      if (it.source !== "local") return toast(tf("notEditable", { refs: ref }), 7000, true);
      const values = await askValues(it);
      if (!values) return;
      // Only what was changed in the dialog: someone else may have changed other values meanwhile.
      const changed = {};
      Object.entries(values).forEach(([k, v]) => { if (String((it.values || {})[k] || "") !== v) changed[k] = v; });
      if (!Object.keys(changed).length) return;
      await api("PATCH", "/api/source/items/values", { ref: it.ref, values: changed });
      toast(t("saved"));
      await load();
    } else if (v === "reset") await setPlan(await api("POST", "/api/plan/reset", { refs }));
    else if (v === "remove") {
      const ok = await ask({ title: t("removeFromQueue"), body: tf("removeConfirm", { n: refs.length }), okLabel: t("removeFromQueue"), danger: true });
      if (!ok) return;
      await setPlan(await api("POST", "/api/plan/remove", { refs }));
      refs.forEach((r) => ticked.delete(r));
      updateSel();
    } else if (v === "tpl") {
      const names = [...new Set((await activeTemplates()).map((x) => x.name))].sort((a, b) => a.localeCompare(b)).filter((n) => n !== g.template_name);
      if (!names.length) return toast(t("chooseTpl"));
      const name = await askSelect({ title: t("changeTplTitle"), body: what, options: names.map((n) => ({ value: n, label: n })), okLabel: t("ok") });
      if (!name) return;
      if (await move({ refs, template_name: name, run_index: await groupEnd(name) }) && refs.length > 1) { ticked.clear(); render(); }
    }
  };

  // A whole run up / down in the queue, past the neighbouring run (whatever its template).
  const stepRun = (fi, dir) => {
    const r = plan.runs[fi], other = plan.runs[fi + dir];
    if (!r || !other || other.template_name == null) return;
    const refs = r.items.map((i) => i.ref);
    return move(dir < 0 ? { refs, template_name: r.template_name, before_ref: other.items[0].ref }
      : { refs, template_name: r.template_name, after_ref: other.items[other.items.length - 1].ref });
  };

  const loadRun = async (r) => {
    const refs = r.items.map((i) => i.ref);
    if (r.layout_error && refs.length === 1) return openRef(refs[0], r.template_id);  // no plate size: a single job
    const out = await api("POST", "/api/batches", { refs, template_id: r.template_id });
    if (out.batches.length > 1) toast(`${out.plates} ${t("plates")}: ${out.batches.length} × ${t("runOf")} (${out.capacity})`, 6000);
    location.hash = "#/batch/" + out.batches[0];
  };

  /* ---- drag and drop (pointer events: mouse, pen and touch) */
  let drag = null, press = null, suppressClick = false;
  const clearMarks = () => res.querySelectorAll(".drop-before, .drop-after, .drop-into").forEach((el) => el.classList.remove("drop-before", "drop-after", "drop-into"));
  const blockRefs = (block) => [...block.querySelectorAll(".pitem")].map((n) => n.dataset.ref);
  const dragRefs = (src) => {
    if (src.classList.contains("pitem")) return ticked.has(src.dataset.ref) ? selectedRefs() : [src.dataset.ref];
    if (src.classList.contains("prun-head")) return plan.runs[Number(src.closest(".prun").dataset.fi)].items.map((i) => i.ref);
    const block = src.closest(".porder");
    return block ? blockRefs(block) : [];
  };
  const dropTarget = (x, y) => {
    const el = document.elementFromPoint(x, y);
    if (!el || !res.contains(el) || !plan) return null;
    const run = el.closest(".prun");
    if (!run) return null;
    let tg;
    if (drag.kind === "run") {
      // A whole run: above or below another run (its template stays).
      const fi = Number(run.dataset.fi), b = run.getBoundingClientRect(), before = y < b.top + b.height / 2;
      if (fi === drag.fi || run.classList.contains("notpl")) return null;
      if ((before && fi === drag.fi + 1) || (!before && fi === drag.fi - 1)) return null;  // no change
      tg = { el: run, cls: before ? "drop-before" : "drop-after", place: before ? { before_ref: run.dataset.first } : { after_ref: run.dataset.last } };
      tg.g = plan.groups[drag.gi];
      return tg;
    }
    // Positions or orders: anywhere on a run = into that run (another template = template change).
    const inRun = new Set([...run.querySelectorAll(".pitem")].map((n) => n.dataset.ref));
    if (drag.refs.every((r) => inRun.has(r))) return null;  // already there
    tg = { el: run, cls: "drop-into", place: { run_index: Number(run.dataset.run) } };
    tg.g = plan.groups[Number(run.dataset.gi)];
    // "Ohne Vorlage" only takes reordering of its own positions.
    if (tg.g.template_name == null && drag.refs.some((r) => plan.groups[refGroup.get(r)] && plan.groups[refGroup.get(r)].template_name != null)) return null;
    return tg;
  };
  const dragMove = (x, y) => {
    drag.x = x; drag.y = y;
    drag.ghost.style.transform = `translate(${x + 16}px, ${y + 12}px)`;
    const tg = dropTarget(x, y);
    clearMarks();
    if (tg) tg.el.classList.add(tg.cls);
    drag.target = tg;
  };
  const beginDrag = (e, src) => {
    const refs = dragRefs(src);
    if (!refs.length) return;
    const ghost = document.createElement("div");
    ghost.className = "dragghost";
    ghost.textContent = refs.length === 1 ? refs[0] : tf("planPos", { n: refs.length });
    document.body.appendChild(ghost);
    document.body.classList.add("dnd");
    if (window.getSelection) window.getSelection().removeAllRanges();
    const set = new Set(refs);
    res.querySelectorAll(".pitem").forEach((n) => { if (set.has(n.dataset.ref)) n.classList.add("dragging"); });
    drag = { refs, ghost, x: e.clientX, y: e.clientY, target: null, raf: 0 };
    if (src.classList.contains("prun-head")) {
      const runEl = src.closest(".prun");
      Object.assign(drag, { kind: "run", fi: Number(runEl.dataset.fi), gi: Number(runEl.dataset.gi) });
      ghost.textContent = tf("planRun", { n: drag.fi + 1 });
    }
    dragMove(e.clientX, e.clientY);
    // Scroll while held near the top or bottom edge, so long queues work on the touch screen.
    const tick = () => {
      if (!drag) return;
      const top = ($("header") ? $("header").getBoundingClientRect().bottom : 0) + 60, bottom = window.innerHeight - 70;
      const dy = drag.y < top ? -Math.ceil((top - drag.y) / 3) : drag.y > bottom ? Math.ceil((drag.y - bottom) / 3) : 0;
      if (dy) { window.scrollBy(0, Math.max(-30, Math.min(30, dy))); dragMove(drag.x, drag.y); }
      drag.raf = requestAnimationFrame(tick);
    };
    drag.raf = requestAnimationFrame(tick);
  };
  const endDrag = run(async (commit) => {
    if (!drag) return;
    const d = drag;
    drag = null;
    cancelAnimationFrame(d.raf);
    d.ghost.remove();
    document.body.classList.remove("dnd");
    clearMarks();
    res.querySelectorAll(".pitem.dragging").forEach((n) => n.classList.remove("dragging"));
    if (!commit || !d.target) return;
    const tg = d.target, body = Object.assign({ refs: d.refs, template_name: tg.g.template_name }, tg.place);
    const usedSel = d.refs.length > 1 && d.refs.every((r) => ticked.has(r));
    if (await move(body) && usedSel) { ticked.clear(); render(); }
  });
  const onMove = (e) => {
    if (!press || e.pointerId !== press.id) return;
    if (!drag) {
      if (Math.hypot(e.clientX - press.x, e.clientY - press.y) < 8) return;
      beginDrag(e, press.src);
      if (!drag) return;
    }
    e.preventDefault();
    dragMove(e.clientX, e.clientY);
  };
  const stopListen = () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onCancel);
    window.removeEventListener("keydown", onKey);
    press = null;
  };
  const onUp = (e) => {
    if (!press || e.pointerId !== press.id) return;
    const was = !!drag;
    stopListen();
    if (was) { suppressClick = true; setTimeout(() => (suppressClick = false), 0); endDrag(true); }
  };
  const onCancel = () => { stopListen(); endDrag(false); };
  const onKey = (e) => { if (e.key === "Escape") onCancel(); };
  res.onpointerdown = (e) => {
    if (!canPlan || drag || press || e.button > 0) return;
    const grip = e.target.closest(".grip");
    const row = grip ? grip.closest(".pitem, .ohead, .prun-head") : e.target.closest(".pitem, .ohead");
    if (!row) return;
    if (row.classList.contains("prun-head") && q()) { toast(t("runMoveSearch"), 5000); return; }  // a search shows parts of runs
    // Touch and pen drag only on the handle (elsewhere they scroll); the mouse may drag the whole row.
    if (!grip && (e.pointerType !== "mouse" || e.target.closest("button, input, a, select"))) return;
    press = { x: e.clientX, y: e.clientY, src: row, id: e.pointerId };
    window.addEventListener("pointermove", onMove, { passive: false });
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
    window.addEventListener("keydown", onKey);
    if (grip) {
      e.preventDefault();
      try { grip.releasePointerCapture(e.pointerId); } catch (err) { /* not captured */ }
      beginDrag(e, row);
    }
  };

  /* ---- clicks: collapse, ▲▼, menu, Laden, open a position */
  res.onclick = run(async (e) => {
    if (suppressClick) { suppressClick = false; return; }
    const tg = e.target;
    const runEl = tg.closest(".prun"), fi = runEl ? Number(runEl.dataset.fi) : -1;
    if (tg.closest(".runload")) return loadRun(plan.runs[fi]);
    if (tg.closest(".rup")) return stepRun(fi, -1);
    if (tg.closest(".rdown")) return stepRun(fi, 1);
    const tog = tg.closest(".tog");
    if (tog) {
      const block = tog.closest(".porder"), key = block.dataset.key;
      const closed = !block.classList.contains("collapsed");
      block.classList.toggle("collapsed", closed);
      if (closed) collapsed.add(key); else collapsed.delete(key);
      saveCollapsed();
      tog.textContent = closed ? "▸" : "▾";
      tog.setAttribute("aria-expanded", String(!closed));
      return;
    }
    if (tg.closest(".grip, input")) return;
    const item = tg.closest(".pitem");
    if (!item) return;
    const ref = item.dataset.ref, g = plan.groups[Number(item.dataset.gi)];
    if (tg.closest(".up")) return step(ref, g, -1);
    if (tg.closest(".down")) return step(ref, g, 1);
    if (tg.closest(".menu")) return itemMenu(ref, g);
    if (tg.closest("button") || !canPlan) return;  // viewers look only: opening creates a job
    if (!g.template_id) return toast(t("noTplItem"), 6000);
    await openRef(ref, g.template_id);
  });
  let timer;
  $("#q").oninput = () => { clearTimeout(timer); timer = setTimeout(load, 300); };
  // A barcode scanner types the order or reference and sends Enter: open its first position.
  $("#q").onkeydown = run(async (e) => {
    if (e.key !== "Enter" || !canPlan) return;
    clearTimeout(timer);
    // Only what was scanned: the order or reference itself, or the one position the text finds.
    // The search also finds "V26-1000" for "V26-100" and any value that contains the text: with
    // several hits the list is shown and the operator chooses. An empty field opens nothing.
    const term = q().trim().toLowerCase();
    if (!term) return load();
    const data = await api("GET", "/api/plan?q=" + encodeURIComponent(q()));
    const hits = [];
    for (const g of data.groups) if (g.template_id) for (const it of groupItems(g)) hits.push([it, g]);
    const same = (v) => String(v == null ? "" : v).trim().toLowerCase() === term;
    const exact = hits.filter(([it]) => same(it.ref) || same(it.order_no));
    const pick = exact.length ? exact[0] : hits.length === 1 ? hits[0] : null;
    if (pick) await openRef(pick[0].ref, pick[1].template_id);
    else await load();
  });
  // A page of its own: Back returns to the queue, and a reload keeps it.
  if ($("#manualBtn")) $("#manualBtn").onclick = () => { location.hash = "#/manual"; };
  current.onData = load;  // someone else changed something: show it
  await load();
  // The scanner types into the search field: it has the focus whenever the queue comes up (the
  // autofocus attribute only works once per page load, and not at all with an address like #/queue).
  // Not over an open window, and not when something else was already tapped.
  const a = document.activeElement;
  if ($("#q") && !document.querySelector("dialog[open]") && (!a || a === document.body || a.tagName === "A" || a.tagName === "BUTTON")) {
    try { $("#q").focus({ preventScroll: true }); } catch (e) { $("#q").focus(); }
  }
}

// Open a single job for a queue position; without a template id, the position's group in the plan decides.
async function openRef(ref, templateId) {
  if (!templateId) {
    try {
      const p = await api("GET", "/api/plan?q=" + encodeURIComponent(ref));
      const g = p.groups.find((x) => x.runs.some((r) => r.items.some((i) => i.ref === ref)));
      templateId = g && g.template_id;
    } catch (e) { /* fall through */ }
  }
  if (!templateId) return toast(t("noTplItem"), 6000);
  const job = await api("POST", "/api/jobs/from-source", { ref, template_id: Number(templateId) });
  location.hash = "#/job/" + job.id;
}

/* ------------------------------------------------------------ alignment (red light + nudges) */

let alignStep = Number(localStorage.getItem("alignStep") || 1);
let angleStep = Number(localStorage.getItem("angleStep") || 1);
const fmtSigned = (v, d) => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(d);

function alignHtml() {
  const a = (agent && agent.job && agent.job.align) || { dx: 0, dy: 0, angle: 0 };
  const opt = (vals, cur) => vals.map((v) => `<option ${v === cur ? "selected" : ""}>${v}</option>`).join("");
  // type="button": these sit in the dialog's form and must not close it.
  return `<div id="alignCard">
    <div class="row" style="align-items:flex-start;gap:20px">
      <div class="pad">
        <button type="button" class="nud" data-r="-1" aria-label="⟲">⟲</button><button type="button" class="nud" data-y="1" aria-label="↑">↑</button><button type="button" class="nud" data-r="1" aria-label="⟳">⟳</button>
        <button type="button" class="nud" data-x="-1" aria-label="←">←</button><span></span><button type="button" class="nud" data-x="1" aria-label="→">→</button>
        <span></span><button type="button" class="nud" data-y="-1" aria-label="↓">↓</button><span></span></div>
      <div style="display:flex;flex-direction:column;gap:12px">
        <div class="readout">${alignText(a)}</div>
        <div class="row"><label>${t("stepMm")} <select id="alStep">${opt([0.1, 0.5, 1, 5], alignStep)}</select></label>
          <label>${t("stepDeg")} <select id="alAng">${opt([0.1, 0.5, 1, 5], angleStep)}</select></label></div>
        <div class="row"><button type="button" id="alZero" class="small">${t("alignReset")}</button></div>
        <div class="row"><button type="button" id="alSave" class="small">${t("alignSave")}</button></div>
      </div></div></div>`;
}
const alignText = (a) => `X ${fmtSigned(a.dx, 2)} mm, Y ${fmtSigned(a.dy, 2)} mm, ∠ ${fmtSigned(a.angle, 2)}°`;

// "Ausrichten" next to the red light: a window with the pad. Opening it switches the red light on;
// the readout follows every nudge (refreshAlign from the page's draw); it closes when the job is unloaded.
// TEACH: the same window with the steps for teaching the template's part, opened from its Templates page.
// Operators have no Templates page: they find the steps in the alignment window. CLOSED: called after closing.
function openAlign(templateId, { teach = !isAdmin(), title = t("align"), closed = null } = {}) {
  let d = $("#alDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "alDlg"; d.className = "aldlg"; document.body.appendChild(d); }
  const camHtml = camAlignHtml(templateId, teach);
  d.className = camHtml ? "aldlg wide" : "aldlg";
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2><p class="muted">${t("alignHint")}</p>
    <div class="${camHtml ? "alcols" : ""}">${camHtml}<div>${alignHtml()}${camHtml && teach && isAdmin() ? camTeachHtml() : ""}</div></div>
    <div class="row alfoot"><button type="button" id="alRed"></button><span class="spacer"></span>
      <button value="done" class="primary">${t("alignDone")}</button></div></form>`;
  d.onclose = () => { stopAllCams(); if (current.camEl && current.camEl.open) camStart(current.camEl.querySelector(".camview")); d.innerHTML = ""; current.align = null; if (closed) closed(); };
  d.showModal();
  bindAlign(templateId);
  bindCamAlign();
  $("#alRed").onclick = run(() => api("POST", agent && agent.state === "Preview" ? "/api/preview/stop" : "/api/preview/start"));
  if (agent && agent.state === "Loaded") run(() => api("POST", "/api/preview/start"))();
  refreshAlign();
}

// The job and run pages are drawn again only when something they show changes: the agent sends an
// event on every input change (start button, other inputs), and a full redraw reloads the preview
// image (it flickers) and replaces the buttons under the operator's finger. The alignment window
// still follows every event.
const agentKey = (a) => (a ? JSON.stringify([a.state, a.job && a.job.job_id, a.job && (a.job.slots || []).length,
  a.door_open, a.door_state, (a.signal_warnings || []).join(","), a.door_close_supported, a.stop_supported, a.layout_supported, a.last_error && a.last_error.at,
  a.pen_adjust, a.job && JSON.stringify(a.job.pens || {}), a.job && (a.job.pens_off || []).join(","),
  a.job && (a.job.objects || []).length, a.preview && a.preview.mode, a.preview && a.preview.entity,
  (a.red_light_modes || []).join(","), a.entity_supported, a.job && JSON.stringify(a.job.values || {}),
  a.board_owner && a.board_owner.name]) : "offline");
// The preview picture's address changes only with what is loaded: a redraw for another reason
// keeps the picture instead of fetching it again (no flicker, the zoom stays).
// The job preview drawn from its template before loading: drawn again only when the values change.
function valuesTs(values) {
  const str = JSON.stringify(values || {});
  let h = 5381;
  for (let i = 0; i < str.length; i++) h = ((h * 33) ^ str.charCodeAt(i)) >>> 0;
  return "v" + h.toString(36);
}

function previewTs(a) {
  const j = a && a.job;
  if (!j) return String(Date.now());
  const str = JSON.stringify([j.job_id, j.values, (j.slots || []).map((x) => [x.key, x.values, x.dx, x.dy]), j.align, j.pens, j.pens_off]);
  let h = 5381;
  for (let i = 0; i < str.length; i++) h = ((h * 33) ^ str.charCodeAt(i)) >>> 0;
  return h.toString(36);
}
// Values changed in the office since loading: said on the page, with a button to load again.
function staleHtml(stale) {
  return stale ? `<div class="warn">${esc(t("valuesChangedLive"))} <button id="bReload" class="small primary">${t("loadAgain")}</button></div>` : "";
}
function drawOnChange(draw) {
  let last = agentKey(agent);
  return (a, force = false) => {  // force: something on the page itself changed (e.g. the red-light object)
    const k = agentKey(a);
    if (k === last && !force) { refreshAlign(); return; }
    last = k;
    draw();
  };
}

function refreshAlign() {
  const d = $("#alDlg");
  if (!d || !d.open) return;
  if (!agent || !["Loaded", "Preview"].includes(agent.state)) { d.close(); return; }
  const a = (agent.job && agent.job.align) || { dx: 0, dy: 0, angle: 0 };
  const ro = d.querySelector(".readout");
  if (ro) ro.textContent = alignText(a);
  const red = $("#alRed"), on = agent.state === "Preview";
  if (red) {
    red.innerHTML = redBtnInner(on);
    red.className = "redbtn" + (on ? " on" : "");
    red.setAttribute("aria-pressed", String(on));
    red.title = on ? t("redStop") : t("redStart");
  }
}

function bindAlign(templateId) {
  if (!$("#alignCard")) return;
  // Each nudge sends an absolute position. Quick taps must add up, so they build on the last value
  // sent (not on the last agent event, which may not have arrived yet) and go out one after another.
  // A held arrow key repeats: at most two nudges wait, the rest are dropped.
  const agentAlign = () => (agent && agent.job && agent.job.align) || { dx: 0, dy: 0, angle: 0 };
  const r6 = (v) => Math.round(v * 1e6) / 1e6;
  let pending = null, lastSent = null, chain = Promise.resolve(), waiting = 0;
  const send = (a) => {
    pending = a;
    waiting++;
    chain = chain.then(run(async () => {
      if (agent && agent.state === "Loaded") await api("POST", "/api/preview/start");  // live view
      await api("POST", "/api/align", { dx: a.dx, dy: a.dy, angle: a.angle });
      lastSent = a;
    })).then(() => { waiting--; if (pending === a) pending = null; });
  };
  current.align = {
    nudge: (dx, dy, dr) => {
      if (waiting >= 2) return;
      const a = pending || agentAlign();
      send({ ...a, dx: r6(a.dx + dx * alignStep), dy: r6(a.dy + dy * alignStep), angle: r6(a.angle + dr * angleStep) });
    },
  };
  document.querySelectorAll("#alignCard .nud").forEach((b) => (b.onclick = () =>
    current.align.nudge(Number(b.dataset.x || 0), Number(b.dataset.y || 0), Number(b.dataset.r || 0))));
  $("#alZero").onclick = () => send({ ...agentAlign(), dx: 0, dy: 0, angle: 0 });
  $("#alStep").onchange = (e) => { alignStep = Number(e.target.value); localStorage.setItem("alignStep", alignStep); };
  $("#alAng").onchange = (e) => { angleStep = Number(e.target.value); localStorage.setItem("angleStep", angleStep); };
  $("#alSave").onclick = run(async () => {
    await chain;  // the nudges still on their way first
    if (!agent || !agent.job) return;
    // The last position sent, even if its agent event has not arrived yet (cx/cy from the agent).
    const a = { ...agent.job.align, ...(lastSent ? { dx: lastSent.dx, dy: lastSent.dy, angle: lastSent.angle } : {}) };
    await api("PUT", `/api/templates/${templateId}/align`, { dx: a.dx, dy: a.dy, angle: a.angle, cx: a.cx, cy: a.cy });
    toast(t("alignSaved"));
  });
}

// Another page: the alignment window belongs to the job or run that opened it.
window.addEventListener("hashchange", () => { const d = $("#alDlg"); if (d && d.open) d.close(); });

// Arrow keys nudge, [ and ] rotate, while an alignment panel is on screen.
document.addEventListener("keydown", (e) => {
  if (!current.align || !$("#alignCard") || ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
  const k = { ArrowLeft: [-1, 0, 0], ArrowRight: [1, 0, 0], ArrowUp: [0, 1, 0], ArrowDown: [0, -1, 0], "[": [0, 0, -1], "]": [0, 0, 1] }[e.key];
  if (!k) return;
  e.preventDefault();
  current.align.nudge(...k);
});

/* ------------------------------------------------------------ camera in the laser compartment */

// Live view (motion JPEG from the portal, so office PCs see it too) and, at the station, the camera's
// measurements: where the part lies, how far the red-light frame is from its place on it, and moving
// the layout onto it. Height (focus) is a separate matter and not touched here.
Object.assign(T.de, {
  camTitle: "Kamera", camLive: "Livebild aus dem Laserraum", camNoPicture: "Kein Bild: {e}",
  camStat: "{w} × {h} Pixel, {fps} Bilder/s", camOpening: "Kamera wird geöffnet …",
  camOff: "Keine Kamera eingerichtet. Einstellungen → camera.source auf „usb“ stellen (USB-Kamera im Laserraum), dann neu starten.",
  camProblem: "Kamera nicht verfügbar: {e}",
  camAuto: "Automatisch ausrichten", camMeasure: "Nur messen", camTeach: "Lage auf dem Teil merken",
  camAutoHint: "Die Kamera sucht das Teil und schiebt und dreht das Layout darauf. Das Rotlicht zeigt das Ergebnis. Die Höhe (Fokus) wird nicht verändert.",
  camNoCal: "Kamera noch nicht eingemessen (Station → Kamera → Einmessen).", camNoCalOp: "Kamera noch nicht eingemessen, das macht ein Administrator. Bis dahin von Hand ausrichten.",
  camCalOld: "Das Kamerabild hat eine andere Größe als beim Einmessen: neu einmessen (Station → Kamera).",
  camOk: "Rahmen sitzt auf dem Teil ({mm} mm, {deg}° neben dem Soll).",
  camOff2: "Rahmen liegt {mm} mm und {deg}° neben seinem Platz auf dem Teil.",
  camNotConverged: "Nach {n} Schritten noch {mm} mm, {deg}° daneben: von Hand nachstellen oder noch einmal messen.",
  camSteps: "Schritte: {n}.", camPart: "Teil: X {x} mm, Y {y} mm, {a}°", camOthers: "{n} weitere Teile dieser Größe im Feld: das nächste am Rahmen wurde genommen.",
  camTaughtNote: "Soll: wie für diese Vorlage gemerkt.", camCentredNote: "Soll: Rahmen mittig und parallel auf dem Teil.",
  camTeachAsk: "Sitzt der Rotlicht-Rahmen jetzt genau richtig auf dem Teil? Diese Lage wird für die Vorlage als Soll gemerkt: „Automatisch ausrichten“ legt den Rahmen künftig auf jedem Teil dieser Vorlage genau so hin.",
  camTaught: "Soll für Vorlage {t} gemerkt (X {x} mm, Y {y} mm, {a}° zur Teilmitte).",
  camLegend: "grün: Teil · gestrichelt: Soll des Rahmens · rot: Rahmen",
  camCal: "Einmessen", camCalTitle: "Kamera einmessen",
  camCal1: "Ein flaches Teil, das verbrannt werden darf (Blech, Reststück, Karton), mittig in Fokushöhe einlegen. Die Tür darf offen bleiben: START schließt sie.",
  camCal2: "Größe des Teils eingeben. Größer misst genauer.", camCal3: "Rotlicht zeigen: das Teil muss ganz darunter liegen.",
  camCal4: "Kreuze brennen: der Laser markiert das Teil, die Kamera misst daran.",
  camCalW: "Breite (mm)", camCalH: "Höhe (mm)", camCalBurn: "Kreuze brennen und einmessen",
  camCalLight: "Rotlicht zeigen",
  camCalLit: "Das Rotlicht zeigt jetzt {w} × {h} mm. Größe geändert: noch einmal zeigen.",
  camPrBtn: "Mit Ausdruck einmessen", camPrTitle: "Kamera mit Ausdruck einmessen",
  camPr1: "Messblatt mit 100 % drucken (tatsächliche Größe). Nachmessen: der lange Maßstab muss 100 mm, der kurze 50 mm haben.",
  camPr2: "Blatt flach in Fokushöhe in die Mitte legen. Rotlicht zeigen und das Blatt so schieben, dass der gestrichelte Rahmen ungefähr unter dem Rotlicht liegt (auf 1–2 mm kommt es nicht an).",
  camPr3: "Tür zu, Hände weg, dann „Einmessen“: die Kamera liest die Marken und wo das Rotlicht auf dem Blatt liegt.",
  camPrNote: "Gemessen wird am Rotlicht, nicht am Strahl. Sind die beiden in den Laser-Einstellungen gegeneinander verschoben, ist das Einmessen mit gebrannten Kreuzen genauer. Danach: Blatt raus und das leere Feld aufnehmen (Vorlagen → Teil und Kamera).",
  camPrGo: "Einmessen", camPrLit: "Das Rotlicht zeigt den Rahmen des Blatts.",
  camPrDone: "Mit dem Ausdruck eingemessen: {n} Marken, im Mittel {rms} mm genau, 1 Pixel = {px} mm. Das Rotlicht zeichnet {s} % der Sollgröße. Das Blatt kann raus.",
  camPrInfo: "Eingemessen am {at} von {by} mit dem Ausdruck und dem Rotlicht: {n} Marken, im Mittel {rms} mm (größte Abweichung {max} mm), 1 Pixel = {px} mm. Das Rotlicht zeichnet {s} % der Sollgröße.",
  camPrRed: "Es ist also kleiner als verlangt: weit weg von der Feldmitte sitzt die Markierung dann etwas weiter außen als das Rotlicht. Mit einem Testteil prüfen.",
  camCalFocusing: "Kamera stellt scharf …",
  camCalPressStart: "Jetzt START am Bedienkasten drücken: die Tür schließt, dann werden die Kreuze gebrannt. Tür von Hand geschlossen: noch einmal „Kreuze brennen“.",
  camCalSize: "{nx} × {ny} Kreuze, etwa {p} mm auseinander. Feld: {fw} × {fh} mm, mindestens 20 × 20 mm.",
  camCalDone: "Eingemessen: {n} Kreuze, im Mittel {rms} mm genau, 1 Pixel = {px} mm. Das Teil mit den Kreuzen kann raus.",
  camCalInfo: "Eingemessen am {at} von {by} mit {w} × {h} mm Kreuzen: {n} gefunden, im Mittel {rms} mm (größte Abweichung {max} mm), 1 Pixel = {px} mm.",
  camCalInfoOld: "Eingemessen am {at} von {by} mit dem Rotlicht (Vorlage {t}): {n} Stellen, im Mittel {rms} mm. Besser neu einmessen: mit gebrannten Kreuzen.",
  camCalNone: "Noch nicht eingemessen: Livebild geht, Messen und Ausrichten nicht.",
  camSheet: "Messblatt drucken", camSheetAsk: "Test ohne Laser: das gedruckte Messblatt flach in die Mitte des Kamerabildes legen, alle Marken sichtbar. Das Lineal auf dem Blatt muss genau 100 mm lang sein. Danach das Blatt wegnehmen; die Kamera darf sich nicht mehr bewegen.",
  camSheetDone: "Mit dem Messblatt eingemessen: {n} Marken, im Mittel {rms} mm genau, 1 Pixel = {px} mm.",
  camSheetInfo: "Test ohne Laser: am {at} von {by} mit dem Messblatt eingemessen, {n} Marken, im Mittel {rms} mm (größte Abweichung {max} mm), 1 Pixel = {px} mm. Das Rotlicht ist ins Bild gezeichnet.",
  camForget: "Einmessung löschen", camForgetAsk: "Die Einmessung löschen? Messen und automatisches Ausrichten gehen erst nach neuem Einmessen wieder.",
  camProbe: "Kameras suchen", camProbeNone: "Keine USB-Kamera gefunden.", camProbeList: "Gefunden (Nummer für camera.device):",
  camTol: "Toleranz: {mm} mm, {deg}°",
  camHandleNote: "Soll: wie auf dem Griff eingelernt.",
  camShapeNote: "Soll: wie mit diesem Teil eingelernt (Umriss).",
  camFocusWarn: "Achtung, nicht im Fokus: {how}. Die Lage ist gemessen, aber die Markierung würde unscharf. Erst den Fokus einstellen (Fokus prüfen), dann noch einmal ausrichten.",
  camTurnUnsure: "Das Teil sieht gedreht gleich aus: genommen wurde die Drehung, die der eingelernten Lage am nächsten ist.",
  placeTitle: "Platzierung auf dem Teil", placeWait: "Hände aus dem Bild, die Kamera sucht das Teil …", placeGuide: "Teil wie gestrichelt einlegen, dann ausrichten.", placeThen: "Jetzt ausrichten.", placeUnchecked: "Berechnet aus der Ausrichtung, noch nicht mit dem Rotlicht gemessen.",
  placeOk: "Mit Rotlicht gemessen: {mm} mm / {deg}° neben dem Soll.", placeOff: "Nicht am Soll: {mm} mm / {deg}° daneben.",
  placeOver: "Das Layout steht {mm} mm über das Teil hinaus.", placeTurn: "Leserichtung der Texte nicht bekannt.",
  ckTitle: "Prüfen", ckShift: "Teil ein Stück verschieben.", ckTurn: "Teil ein wenig drehen (etwa 30°).",
  ckRound: "Teil andersherum hinlegen.", ckAgain: "Teil an eine andere Stelle legen.", ckGo: "Ausrichten und prüfen",
  ckAsk: "Sitzt die Markierung richtig auf dem Teil?", ckYes: "Ja", ckNo: "Nein", ckSame: "Zu nah an einer früheren Lage.",
  ckOff: "Nicht genau genug ausgerichtet: noch einmal.", ckWrong: "Rahmen mit den Pfeilen richtig hinlegen, dann neu einlernen.",
  ckDone: "In {n} Lagen geprüft.", camWhich: "Teil erkennen",
  camIs: "Erkannt: {t}.", camIsPart: "Erkannt: Teil {p}.", camWhichIsPart: "Erkannt: Teil {p} (Vorlagen {ts}).",
  camPlaceDone: "Lage für Vorlage {t} auf Teil {p} gemerkt: das Teil selbst ist schon eingelernt.",
  camForPart: "Das Teil gilt für alle Vorlagen des Teiletyps {p}: dort nur noch die Lage merken.",
  camStPart: "Teil {p}: eingelernt am {at} von {by}, für die Vorlagen {ts}.",
  camStPartKnown: "Teil {p} ist schon eingelernt: Rahmen von Hand ausrichten und „Lage auf dem Teil merken“ – das Teil muss nicht neu eingelernt werden.",
  camWhichIs: "Erkannt: Teil der Vorlage {t}.", camWhichOther: "Geladen ist aber {t}.",
  camWhichNone: "Keines der eingelernten Teile.", camWhichUnsure: "Nicht eindeutig: passt zu {a}.",
  camAlike: "Achtung: sieht aus wie das Teil von {a}.",
  camTeachBox: "Teil einlernen (Rohre, Behälter, runde Teile …)",
  camTeachNeedsCal: "Erst die Kamera einmessen (Station → Kamera → Einmessen), dann geht es hier weiter. Rechteckige Schilder brauchen kein Einlernen: dafür reicht die Plattengröße.",
  camTeachWhy: "Für Teile, die keine Platte mit bekannter Größe sind: einmal zeigen, wie das Teil aussieht und wo der Rahmen hingehört. Danach findet die Kamera jedes Teil dieser Vorlage an seinem Umriss. Vorher den Fokus einstellen: sitzt die Kamera am Laserkopf, ändert sich ihr Bild mit der Höhe.",
  camTeachWhyFixed: "Für Teile, die keine Platte mit bekannter Größe sind: einmal zeigen, wie das Teil aussieht und wo der Rahmen hingehört. Danach findet die Kamera jedes Teil dieser Vorlage an seinem Umriss. Die Kamera ist fest: das leere Feld gilt für alle Vorlagen ohne eigenes (gleiche Vorrichtung), Platten werden ebenfalls daran gefunden.",
  camTeach1: "Teil herausnehmen (die Vorrichtung bleibt drin), Tür zu.", camEmpty: "Leeres Feld aufnehmen",
  camTeach2: "Teil einlegen und den Rotlicht-Rahmen von Hand genau ausrichten.", camShape: "Teil einlernen",
  camEmptyDone: "Leeres Feld aufgenommen. Jetzt das Teil einlegen und den Rahmen ausrichten.",
  camShapeAsk: "Sitzt der Rotlicht-Rahmen jetzt genau richtig auf dem Teil? Umriss und Lage werden für die Vorlage gemerkt.",
  camShapeDone: "Teil für Vorlage {t} eingelernt (Umriss aus {n} Punkten, {a} cm²).",
  camUnteach: "Einlernen löschen", camUnteachAsk: "Das Einlernen für Vorlage {t} löschen (gemerkte Lage, Umriss, Bild des leeren Felds)?",
  camStNone: "Bisher: die Kamera sucht eine Platte von {w} × {h} mm, der Rahmen gehört mittig darauf.",
  camStPlate: "Bisher: Platte von {w} × {h} mm, Rahmen an der gemerkten Lage ({at}, {by}).",
  camHandle: "Auf dem Griff einlernen", camHandleAsk: "Sitzt der Rotlicht-Rahmen jetzt genau richtig auf dem Griff? Gemerkt wird die Lage zum Ende des Griffs: sie gilt für runde Teile mit Griff in jeder Größe.",
  camHandleDone: "Griff für Vorlage {t} eingelernt ({w} mm breit, Scheibe {d} mm).",
  camStHandle: "Eingelernt am {at} von {by}: auf dem Griff, für jede Größe.",
  camStShape: "Eingelernt am {at} von {by}: Umriss aus {n} Punkten, {a} cm².",
  camStNoPlate: "Die Vorlage hat keine Plattengröße: die Kamera braucht ein eingelerntes Teil.",
  camStEmpty: "Leeres Feld: aufgenommen am {at}.", camStNoEmpty: "Leeres Feld: noch nicht aufgenommen.", camStNoJob: "Kein Auftrag geladen.",
  demoHand: "Demo (was man an der Maschine von Hand tut):", demoOut: "Teil herausnehmen", demoIn: "Teil einlegen",
  demoNext: "Nächstes Teil", demoShape: "Andere Teileform", demoUp: "Säule ▲", demoDown: "Säule ▼",
  demoGaugeOn: "Endmaß auflegen", demoGaugeOff: "Endmaß wegnehmen", demoSheetIn: "Messblatt hinlegen", demoSheetOut: "Messblatt wegnehmen",
  focBtn: "Fokus prüfen", focTitle: "Fokus prüfen",
  focHint: "Die Kamera liest die beiden roten Fokuspunkte: auf der Oberfläche treffen sie sich genau im Fokusabstand. Die Säule mit ihrem Schalter fahren, bis hier „Im Fokus“ steht. Das Portal bewegt nichts.",
  focOk: "✔ Im Fokus", focUp: "Kopf {mm} mm ▲ hoch", focDown: "Kopf {mm} mm ▼ runter", focAbout: "etwa {mm} mm neben dem Fokus",
  focSubOk: "Abweichung {mm} mm (erlaubt ±{tol} mm).", focSubUp: "Die Oberfläche liegt {mm} mm zu nah an der Linse.",
  focSubDown: "Die Oberfläche liegt {mm} mm zu weit von der Linse.",
  focSubAbout: "Die Richtung ist nicht zu erkennen: ein Stück fahren und sehen, ob die Zahl kleiner wird.",
  focSubNearer: "Richtige Richtung: weiter so fahren.", focSubFurther: "Falsche Richtung: die Zahl wird größer, andersherum fahren.",
  focSubStill: "Die Säule steht. Ein Stück fahren: hier steht dann, ob es die richtige Richtung ist.",
  camScale: "Das Teil liegt höher als beim Einmessen und erscheint {p} % größer: ausgeglichen.",
  camEmptyStale: "Das Bild des leeren Felds passt nicht mehr (Licht oder Vorrichtung geändert?): das Teil wurde nach Kontrast gesucht. Leeres Feld neu aufnehmen.",
  camMountHousing: "Kamera fest am Gehäuse.", camMountHead: "Kamera am Laserkopf (bewegt sich mit der Säule).",
  camPosBtn: "Lage der Kamera prüfen", camPosOk: "Kamera unverrückt seit dem Einmessen (geprüft {at}).",
  camPosMoved: "Kamera um {px} Pixel (etwa {mm} mm) verschoben: wird ausgeglichen (geprüft {at}).",
  camPosUnsure: "Lage der Kamera im Bild nicht zu erkennen: das Rotlicht zeigt sie beim Ausrichten (geprüft {at}).",
  camStEmptyShared: "Leeres Feld: das gemeinsame der festen Kamera, aufgenommen am {at} mit Vorlage {t}.",
  camPics: "Diagnosebilder", camPicsWhy: "Bilder und Zahlen von Kamera-Aktionen, die abgelehnt wurden oder schiefgingen (Einstellung camera.keep_pictures: {k}). Die Zeilen dazu stehen im Protokoll portal.log unter derselben Nummer (#…).",
  camPicsNone: "Keine.", camPicsMore: "… und {n} ältere im Ordner {f}",
  focRed: "Das Rotlicht ist an", focSubRed: "Sein Rahmen ist so rot wie die Fokuspunkte: zum Prüfen ausschalten.", focRedOff: "Rotlicht aus",
  focMarking: "Es wird markiert", focNoDots: "Fokuspunkte nicht zu sehen", focSubNoDots: "Sind die Fokuslaser an und im Bild? Ist das Bild zu hell?",
  focNoCal: "Fokus noch nicht eingelernt", focSubDots: "Die Kamera sieht {n} Punkt(e){px}.", focApart: ", {px} Pixel auseinander",
  focSize: "Bildgröße geändert", focSubSize: "Das Kamerabild hat eine andere Größe als beim Einlernen: Fokus neu einlernen.",
  focUnclear: "Punkt an unerwarteter Stelle", focSubUnclear: "Der Punkt liegt nicht dort, wo er beim Einlernen lag. Wurde die Kamera verstellt? Fokus neu einlernen.",
  focNoPicture: "Kein Bild",
  focTeach: "Fokus einlernen", focTeachWhy: "Einmal, und wieder wenn die Kamera oder die Fokuslaser verstellt wurden. Ohne Rotlicht.",
  focT1: "Flaches Teil einlegen und die Säule fahren, bis die beiden Punkte sich treffen (Probemarkierung scharf).", focT1Btn: "Jetzt ist Fokus",
  focT2: "Ein Endmaß (oder ein Blech bekannter Dicke) auf das Teil legen: die Punkte gehen auseinander.", focT2Btn: "Endmaß liegt auf", focGauge: "Dicke in mm",
  focT1Done: "Fokuslage gemerkt. Jetzt das Endmaß auflegen.", focT2Done: "Fokus eingelernt: die Punkte laufen {k} Pixel je mm auseinander.",
  focInfo: "Fokus eingelernt am {at} von {by} (Endmaß {g} mm, {k} Pixel je mm). Erlaubt: ±{tol} mm.",
  focInfoHalf: "Fokus: Schritt 1 gemacht, Schritt 2 (Endmaß) fehlt noch.", focInfoNone: "Fokus noch nicht eingelernt (zwei rote Fokuspunkte nötig).",
  focForget: "Fokus-Einlernen löschen", focForgetAsk: "Das Fokus-Einlernen löschen? Die Fokusprüfung zeigt erst nach neuem Einlernen wieder Millimeter.",
});
Object.assign(T.en, {
  camTitle: "Camera", camLive: "Live picture from the laser compartment", camNoPicture: "No picture: {e}",
  camStat: "{w} × {h} pixels, {fps} pictures/s", camOpening: "Opening the camera …",
  camOff: "No camera set up. Settings → set camera.source to “usb” (USB camera in the laser compartment), then restart.",
  camProblem: "Camera not available: {e}",
  camAuto: "Align automatically", camMeasure: "Measure only", camTeach: "Remember position on the part",
  camAutoHint: "The camera looks for the part and shifts and turns the layout onto it. The red light shows the result. The height (focus) is not changed.",
  camNoCal: "Camera not calibrated yet (Station → Camera → Calibrate).", camNoCalOp: "Camera not calibrated yet, an administrator does that. Until then, align by hand.",
  camCalOld: "The camera picture has another size than when it was calibrated: calibrate again (Station → Camera).",
  camOk: "The frame sits on the part ({mm} mm, {deg}° from its target).",
  camOff2: "The frame is {mm} mm and {deg}° from its place on the part.",
  camNotConverged: "Still {mm} mm, {deg}° off after {n} steps: adjust by hand or measure again.",
  camSteps: "Steps: {n}.", camPart: "Part: X {x} mm, Y {y} mm, {a}°", camOthers: "{n} more parts of this size in the field: the one nearest the frame was taken.",
  camTaughtNote: "Target: as kept for this template.", camCentredNote: "Target: frame centred and parallel on the part.",
  camTeachAsk: "Does the red-light frame sit exactly right on the part now? This position is kept as the template's target: “Align automatically” will put the frame like this on every part of this template.",
  camTaught: "Target kept for template {t} (X {x} mm, Y {y} mm, {a}° from the part's centre).",
  camLegend: "green: part · dashed: where the frame belongs · red: frame",
  camCal: "Calibrate", camCalTitle: "Calibrate the camera",
  camCalLight: "Show the red light",
  camCalLit: "The red light now shows {w} × {h} mm. Changed the size: show it again.",
  camPrBtn: "Calibrate with a printout", camPrTitle: "Calibrate the camera with a printout",
  camPr1: "Print the sheet at 100 % (actual size). Measure: the long ruler must be 100 mm, the short one 50 mm.",
  camPr2: "Lay the sheet flat at focus height in the middle. Show the red light and move the sheet so that the dashed frame lies roughly under it (1–2 mm do not matter).",
  camPr3: "Door shut, hands off, then “Calibrate”: the camera reads the markers and where the red light lies on the sheet.",
  camPrNote: "The red light is measured, not the beam. Where the laser's settings shift one against the other, calibrating with burnt crosses is more exact. Afterwards: take the sheet out and take the empty field (Templates → Part and camera).",
  camPrGo: "Calibrate", camPrLit: "The red light shows the sheet's frame.",
  camPrDone: "Calibrated with the printout: {n} markers, {rms} mm on average, 1 pixel = {px} mm. The red light draws {s} % of the size asked for. The sheet can come out.",
  camPrInfo: "Calibrated on {at} by {by} with the printout and the red light: {n} markers, {rms} mm on average (largest {max} mm), 1 pixel = {px} mm. The red light draws {s} % of the size asked for.",
  camPrRed: "So it is smaller than asked for: far from the field's middle the mark then lies a little further out than the red light. Check with a test part.",
  camCalFocusing: "The camera is focusing …",
  camCalPressStart: "Now press START on the button box: the door closes, then the crosses are burnt. Door closed by hand: “Burn crosses” again.",
  camCal1: "Put a flat part that may be burnt (sheet, offcut, card) in the middle at focus height. The door may stay open: START closes it.",
  camCal2: "Enter the size of the part. Larger measures more accurately.", camCal3: "Show the red light: the part must lie fully under it.",
  camCal4: "Burn the crosses: the laser marks the part and the camera measures it.",
  camCalW: "Width (mm)", camCalH: "Height (mm)", camCalBurn: "Burn crosses and calibrate",
  camCalSize: "{nx} × {ny} crosses, about {p} mm apart. Field: {fw} × {fh} mm, at least 20 × 20 mm.",
  camCalDone: "Calibrated: {n} crosses, {rms} mm on average, 1 pixel = {px} mm. The part with the crosses can come out.",
  camCalInfo: "Calibrated on {at} by {by} with {w} × {h} mm of crosses: {n} found, {rms} mm on average (largest {max} mm), 1 pixel = {px} mm.",
  camCalInfoOld: "Calibrated on {at} by {by} with the red light (template {t}): {n} places, {rms} mm on average. Better calibrate again: with burnt crosses.",
  camCalNone: "Not calibrated yet: the live picture works, measuring and aligning do not.",
  camSheet: "Print the sheet", camSheetAsk: "Test without a laser: lay the printed sheet flat in the middle of the camera picture, all markers visible. The ruler on it must be exactly 100 mm long. Take the sheet away afterwards; the camera must not move any more.",
  camSheetDone: "Calibrated with the sheet: {n} markers, {rms} mm on average, 1 pixel = {px} mm.",
  camSheetInfo: "Test without a laser: calibrated on {at} by {by} with the sheet, {n} markers, {rms} mm on average (largest {max} mm), 1 pixel = {px} mm. The red light is drawn into the picture.",
  camForget: "Delete calibration", camForgetAsk: "Delete the calibration? Measuring and automatic alignment work again only after a new one.",
  camProbe: "Find cameras", camProbeNone: "No USB camera found.", camProbeList: "Found (number for camera.device):",
  camTol: "Tolerance: {mm} mm, {deg}°",
  camHandleNote: "Target: as taught on the handle.",
  camShapeNote: "Target: as taught with this part (outline).",
  camFocusWarn: "Careful, not in focus: {how}. The position is measured, but the mark would be blurred. Set the focus first (Check focus), then align again.",
  camTurnUnsure: "The part looks the same turned round: the turn nearest to the taught position was taken.",
  placeTitle: "Placement on the part", placeWait: "Hands out of the picture, the camera is looking for the part …", placeGuide: "Lay the part as the dashed line shows, then align.", placeThen: "Now align.", placeUnchecked: "Computed from the alignment, not yet measured with the red light.",
  placeOk: "Measured with the red light: {mm} mm / {deg}° off target.", placeOff: "Not on target: {mm} mm / {deg}° off.",
  placeOver: "The layout sticks out of the part by {mm} mm.", placeTurn: "Which way the texts read is not known.",
  ckTitle: "Check", ckShift: "Move the part a little way.", ckTurn: "Turn the part a little (about 30°).",
  ckRound: "Put the part down the other way round.", ckAgain: "Put the part in another place.", ckGo: "Align and check",
  ckAsk: "Does the marking sit right on the part?", ckYes: "Yes", ckNo: "No", ckSame: "Too close to an earlier place.",
  ckOff: "Not aligned closely enough: once more.", ckWrong: "Put the frame right with the arrows, then teach again.",
  ckDone: "Checked in {n} places.", camWhich: "Recognise the part",
  camIs: "Recognised: {t}.", camIsPart: "Recognised: part {p}.", camWhichIsPart: "Recognised: part {p} (templates {ts}).",
  camPlaceDone: "Position kept for template {t} on part {p}: the part itself is already taught.",
  camForPart: "The part holds for every template of part type {p}: there only keep the position.",
  camStPart: "Part {p}: taught on {at} by {by}, for templates {ts}.",
  camStPartKnown: "Part {p} is already taught: align the frame by hand and “Remember position on the part” – the part need not be taught again.",
  camWhichIs: "Recognised: the part of template {t}.", camWhichOther: "But {t} is loaded.",
  camWhichNone: "None of the taught parts.", camWhichUnsure: "Not clear: it fits {a}.",
  camAlike: "Careful: it looks like the part of {a}.",
  camTeachBox: "Teach a part (pipes, vessels, round parts …)",
  camTeachNeedsCal: "Calibrate the camera first (Station → Camera → Calibrate), then carry on here. Rectangular plates need no teaching: their plate size is enough.",
  camTeachWhy: "For parts that are no plate of a known size: show once what the part looks like and where the frame belongs. After that the camera finds every part of this template by its outline. Set the focus first: with the camera on the laser head its picture changes with the height.",
  camTeachWhyFixed: "For parts that are no plate of a known size: show once what the part looks like and where the frame belongs. After that the camera finds every part of this template by its outline. The camera is fixed: the empty field serves every template without one of its own (same jig), and plates are found against it too.",
  camTeach1: "Take the part out (the jig stays in), close the door.", camEmpty: "Take the empty field",
  camTeach2: "Put the part in and align the red-light frame by hand, exactly.", camShape: "Teach the part",
  camEmptyDone: "Empty field taken. Now put the part in and align the frame.",
  camShapeAsk: "Does the red-light frame sit exactly right on the part now? Outline and position are kept for the template.",
  camShapeDone: "Part taught for template {t} (outline of {n} points, {a} cm²).",
  camUnteach: "Delete teaching", camUnteachAsk: "Delete what was taught for template {t} (kept position, outline, picture of the empty field)?",
  camStNone: "So far: the camera looks for a plate of {w} × {h} mm, the frame belongs centred on it.",
  camStPlate: "So far: plate of {w} × {h} mm, frame at the kept position ({at}, {by}).",
  camHandle: "Teach on the handle", camHandleAsk: "Does the red-light frame sit exactly right on the handle now? Its place from the handle's end is kept: it holds for round parts with a handle of any size.",
  camHandleDone: "Handle taught for template {t} ({w} mm wide, disc {d} mm).",
  camStHandle: "Taught on {at} by {by}: on the handle, for any size.",
  camStShape: "Taught on {at} by {by}: outline of {n} points, {a} cm².",
  camStNoPlate: "The template has no plate size: the camera needs a taught part.",
  camStEmpty: "Empty field: taken on {at}.", camStNoEmpty: "Empty field: not taken yet.", camStNoJob: "No job loaded.",
  demoHand: "Demo (what is done by hand on the machine):", demoOut: "Take the part out", demoIn: "Put the part in",
  demoNext: "Next part", demoShape: "Another kind of part", demoUp: "Column ▲", demoDown: "Column ▼",
  demoGaugeOn: "Lay the gauge on", demoGaugeOff: "Take the gauge off", demoSheetIn: "Lay the sheet in", demoSheetOut: "Take the sheet out",
  focBtn: "Check focus", focTitle: "Check focus",
  focHint: "The camera reads the two red focus dots: on the surface they meet exactly at the focus distance. Move the column with its switch until this says “In focus”. The portal moves nothing.",
  focOk: "✔ In focus", focUp: "Head {mm} mm ▲ up", focDown: "Head {mm} mm ▼ down", focAbout: "about {mm} mm from focus",
  focSubOk: "{mm} mm off (allowed ±{tol} mm).", focSubUp: "The surface is {mm} mm too near the lens.",
  focSubDown: "The surface is {mm} mm too far from the lens.",
  focSubAbout: "The direction cannot be told: move a little and see whether the number gets smaller.",
  focSubNearer: "Right direction: keep going.", focSubFurther: "Wrong direction: the number grows, go the other way.",
  focSubStill: "The column is standing. Move a little: this then says whether it is the right way.",
  camScale: "The part lies higher than at calibration and looks {p} % larger: allowed for.",
  camEmptyStale: "The picture of the empty field no longer fits (light or jig changed?): the part was found by contrast. Take the empty field again.",
  camMountHousing: "Camera fixed to the housing.", camMountHead: "Camera on the laser head (moves with the column).",
  camPosBtn: "Check the camera's position", camPosOk: "Camera not moved since calibrating (checked {at}).",
  camPosMoved: "Camera moved by {px} pixels (about {mm} mm): allowed for (checked {at}).",
  camPosUnsure: "The camera's position cannot be told from the picture: the red light shows it when aligning (checked {at}).",
  camStEmptyShared: "Empty field: the fixed camera's shared one, taken on {at} with template {t}.",
  camPics: "Diagnostic pictures", camPicsWhy: "Pictures and numbers of camera actions that were refused or went wrong (setting camera.keep_pictures: {k}). Their lines are in portal.log under the same number (#…).",
  camPicsNone: "None.", camPicsMore: "… and {n} older ones in the folder {f}",
  focRed: "The red light is on", focSubRed: "Its frame is as red as the focus dots: switch it off to check.", focRedOff: "Red light off",
  focMarking: "Marking", focNoDots: "Focus dots not seen", focSubNoDots: "Are the focus pointers on and in the picture? Is the picture too bright?",
  focNoCal: "Focus not taught yet", focSubDots: "The camera sees {n} dot(s){px}.", focApart: ", {px} pixels apart",
  focSize: "Picture size changed", focSubSize: "The camera picture has another size than when the focus was taught: teach it again.",
  focUnclear: "Dot in an unexpected place", focSubUnclear: "The dot is not where it was when taught. Was the camera moved? Teach the focus again.",
  focNoPicture: "No picture",
  focTeach: "Teach the focus", focTeachWhy: "Once, and again after the camera or the focus pointers were moved. Without the red light.",
  focT1: "Put a flat part in and move the column until the two dots meet (a test mark is sharp).", focT1Btn: "This is focus",
  focT2: "Lay a gauge block (or a sheet of known thickness) on the part: the dots move apart.", focT2Btn: "Gauge is on", focGauge: "Thickness in mm",
  focT1Done: "Focus position kept. Now lay the gauge on.", focT2Done: "Focus taught: the dots move apart by {k} pixels per mm.",
  focInfo: "Focus taught on {at} by {by} (gauge {g} mm, {k} pixels per mm). Allowed: ±{tol} mm.",
  focInfoHalf: "Focus: step 1 done, step 2 (gauge) still missing.", focInfoNone: "Focus not taught yet (needs the two red focus dots).",
  focForget: "Delete focus teaching", focForgetAsk: "Delete the focus teaching? The focus check shows millimetres again only after teaching anew.",
});

let cam = null;  // the answer of /api/camera: camera state, calibration, last measurement
const camOn = () => !!(cam && cam.camera && cam.camera.enabled);
const camReady = () => camOn() && !!cam.calibration && cam.calibration_fits !== false;
async function loadCam() {
  try { cam = await api("GET", "/api/camera"); } catch (e) { if (e.message !== "401") cam = null; }
  return cam;
}
const fmt2 = (v) => Number(v).toLocaleString(lang === "de" ? "de-DE" : "en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmt1 = (v) => Number(v).toLocaleString(lang === "de" ? "de-DE" : "en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const fmt0 = (v) => Number(v).toLocaleString(lang === "de" ? "de-DE" : "en-GB", { maximumFractionDigits: 0 });

// One live picture: the stream, the measurement drawn over it, a line of text under it.
function camViewEl() {
  const el = document.createElement("div");
  el.className = "camview";
  el.innerHTML = `<div class="camframe"><img class="camimg" alt="${t("camLive")}"><svg class="camov" preserveAspectRatio="none" aria-hidden="true"></svg></div>
    <div class="camnote muted small-text"></div>`;
  return el;
}
function camStart(el) {
  const img = el.querySelector(".camimg");
  if (!img.getAttribute("src")) img.src = "/api/camera/stream?ts=" + Date.now();
  camDraw(el);
  loadCam().then(() => camDraw(el));
}
function camStop(el) {
  const img = el && el.querySelector(".camimg");
  if (img && img.getAttribute("src")) { img.src = ""; img.removeAttribute("src"); }  // ends the stream
}
const stopAllCams = () => { document.querySelectorAll(".camview").forEach(camStop); if (current.camEl) camStop(current.camEl); };

// A measurement belongs to the picture only while nothing has moved since: same job, same alignment.
function camLastShown() {
  const m = cam && cam.last, j = agent && agent.job;
  if (!m || !j || m.job_id !== j.job_id || !m.px) return null;
  const a = j.align || {};
  const same = ["dx", "dy", "angle"].every((k) => Math.abs((a[k] || 0) - (m.align[k] || 0)) < 0.002);
  return same ? m : null;
}
function camDraw(el) {
  const sv = el.querySelector(".camov"), note = el.querySelector(".camnote");
  if (!sv || !note) return;
  const c = cam && cam.camera, size = c && c.size, m = camLastShown();
  const poly = (pts, cls) => `<polygon class="${cls}" points="${pts.map((p) => p.join(",")).join(" ")}"/>`;
  if (size) sv.setAttribute("viewBox", `0 0 ${size[0]} ${size[1]}`);
  const f = el.focusData;  // the focus window's picture shows the dots instead of the alignment
  if (f) {
    if (f.size) sv.setAttribute("viewBox", `0 0 ${f.size[0]} ${f.size[1]}`);
    const r = (f.size ? f.size[0] : 960) / 60;
    sv.innerHTML = (f.p0 ? `<path class="fx" d="M${f.p0[0] - r * 1.6},${f.p0[1]}h${r * 3.2}M${f.p0[0]},${f.p0[1] - r * 1.6}v${r * 3.2}"/>` : "")
      + (f.dots || []).map((d) => `<circle class="fd${f.ok ? " ok" : ""}" cx="${d.x}" cy="${d.y}" r="${r}"/>`).join("");
  } else sv.innerHTML = m && size ? poly(m.px.plate, "pl") + poly(m.px.target, "tg") + poly(m.px.outline, "ol") : "";
  if (!f && size && el.closest("#alDlg") && placeHolds()) sv.innerHTML += placeShapes(place);  // the layout itself, while aligning
  const running = el.querySelector(".camimg").getAttribute("src");
  note.textContent = !c ? "" : !c.enabled ? tf("camProblem", { e: c.problem || "" }) : c.error ? tf("camNoPicture", { e: uiMsg("camera: " + c.error).replace(/^(camera|Kamera): /, "") })
    : !running ? "" : size ? tf("camStat", { w: size[0], h: size[1], fps: Math.round(c.fps) }) + (m ? " · " + t("camLegend") : "") : t("camOpening");
  note.classList.toggle("err", !!(c && c.enabled && c.error));
}
// While a live picture is on screen: its state every few seconds (an unplugged camera shows at once).
setInterval(async () => {
  if (!me || document.hidden || !document.querySelector(".camview .camimg[src]")) return;
  await loadCam();
  document.querySelectorAll(".camview").forEach(camDraw);
}, 3000);

// The live picture of a job or run page: one element kept across the page's redraws, so the stream
// does not start again each time the laser's state changes.
function camDock() {
  if (!camOn()) return null;
  if (!current.camEl) {
    const d = document.createElement("details");
    d.className = "card camdock";
    const saved = localStorage.getItem("camOpen");
    d.open = saved == null ? !!(me && me.is_station) : saved === "1";
    d.innerHTML = `<summary><h2>${t("camTitle")}</h2></summary>`;
    const v = camViewEl();
    d.appendChild(v);
    const row = document.createElement("div");
    row.className = "row camrow";
    row.innerHTML = `<button type="button" class="small">${t("focBtn")}</button>`;
    row.firstChild.onclick = openFocus;
    d.appendChild(row);
    d.addEventListener("toggle", () => {
      localStorage.setItem("camOpen", d.open ? "1" : "0");
      if (d.open) camStart(v); else camStop(v);
    });
    if (d.open) camStart(v);
    current.camEl = d;
  }
  return current.camEl;
}
function placeCamDock() {
  const slot = $("#camSlot"), dock = camDock();
  if (slot && dock) slot.replaceWith(dock);
}

/* The placement preview above "Mark": the loaded layout, with its values, drawn onto the camera's
   picture where the laser will mark it now. Fetched again every two seconds and at once when the
   alignment changes; one element, kept across the page's redraws. */
let place = null;      // the last answer of /api/camera/placement
let placeBusy = false;
const sameAlign = (a, b) => ["dx", "dy", "angle"].every((k) => Math.abs(((a || {})[k] || 0) - ((b || {})[k] || 0)) < 0.002);
// The server draws from the laser's own state, so its answer holds until an event says otherwise.
let placeOld = false, placeSeen = 0;  // an event moved the layout since; events so far
const placeHolds = () => !!(place && !placeOld && agent && agent.job && place.job_id === agent.job.job_id);
function placeEvent() {
  placeSeen++;
  if (!place || (agent.job && place.job_id === agent.job.job_id && sameAlign(place.align, agent.job.align))) return;
  placeOld = true;
  if (current.placeEl) placeDraw(current.placeEl);
  placeFetch();
}
function placeShapes(p) {
  const pts = (q) => q.map((c) => c.join(",")).join(" ");
  const len = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  return (p.found || (p.part && p.over_mm > 0.3) ? `<polygon class="pl" points="${pts(p.found || p.part)}"/>` : "")
    + (p.guide || []).map((g) => `<polygon class="gd" points="${pts(g)}"/>`).join("") + p.slots.map((s) =>
    s.lines.map((l) => `<polyline class="ly" points="${pts(l)}"/>`).join("")
    + s.boxes.map((b) => `<polygon class="lb" points="${pts(b)}"/>`).join("")
    + s.texts.map((x) => {
      const [a, b, , d] = x.q, w = len(a, b), h = len(a, d);
      if (!x.v || w < 1 || h < 1) return `<polygon class="lb" points="${pts(x.q)}"/>`;
      // The box's own axes: x along the text, y down the letters; the text fills the box as marked.
      const m = [(b[0] - a[0]) / w, (b[1] - a[1]) / w, (d[0] - a[0]) / h, (d[1] - a[1]) / h, a[0], a[1]];
      return `<text class="lt" transform="matrix(${m.map((v) => v.toFixed(5)).join(" ")})" x="0" y="${(h * 0.97).toFixed(1)}" font-size="${(h * 1.3).toFixed(1)}"
        textLength="${w.toFixed(1)}" lengthAdjust="spacingAndGlyphs" stroke-width="${(h * 0.12).toFixed(2)}">${esc(x.v)}</text>`;
    }).join("")).join("") + `<polygon class="lf${p.over_mm > 0.3 ? " bad" : ""}" points="${pts(p.frame)}"/>`;
}
// The picture's piece round the layout, with the layout on it, for an <svg>.
const placeBoxOf = (p) => p.crop.join(" ");
const placeInner = (p) => `<image href="data:image/jpeg;base64,${p.jpg}" x="${p.crop[0]}" y="${p.crop[1]}" width="${p.crop[2]}" height="${p.crop[3]}" preserveAspectRatio="none"/>${placeShapes(p)}`;
// Which taught part was found, in front of what else is said of a measurement; "" for a plate.
const camOtherPart = (m) => !!(m && m.recognised && m.recognised !== m.template);
const camIsText = (m) => !m || !m.recognised ? ""
  : (camOtherPart(m) ? camWhichText({ template: m.recognised, part: m.recognised_part, loaded: m.template })
    : m.recognised_part ? tf("camIsPart", { p: m.recognised_part }) : tf("camIs", { t: m.recognised })) + " ";
function placeNote(p) {
  if (p.over_mm > 0.3) return [camIsText(p) + tf("placeOver", { mm: fmt1(p.over_mm) }), "bad"];
  if (!p.checked && camOtherPart(p)) return [camIsText(p).trim(), "bad"];
  if (!p.checked) return [camIsText(p) + t(p.recognised ? "placeThen" : p.guide && p.guide.length ? "placeGuide" : "placeUnchecked"), "warnish"];
  const v = { mm: fmt2(p.checked.mm), deg: fmt2(p.checked.deg) };
  return [camIsText(p) + tf(p.checked.ok ? "placeOk" : "placeOff", v), p.checked.ok && !camOtherPart(p) ? "good" : "warnish"];
}
let placeSay = null;   // [text, class, job, alignment, look]: what "align automatically" is doing, or why it did not work
function placeNoteDraw(el) {
  const note = el.querySelector(".placenote");
  if (placeSay && placeSay.length > 2 && !(agent && agent.job && agent.job.job_id === placeSay[2] && sameAlign(agent.job.align, placeSay[3]))) placeSay = null;
  if (placeSay && placeSay.length > 2 && place && place.look) {   // until another part was put there
    if (!placeSay[4]) placeSay[4] = place.look;
    else if (placeSay[4] !== place.look) placeSay = null;
  }
  if (!placeSay && !place) return;
  const [txt, cls] = placeSay || placeNote(place);
  note.textContent = txt + (!placeSay && place.slots.some((s) => s.texts.some((q) => !q.turn_known)) ? " " + t("placeTurn") : "");
  note.className = "placenote camresult " + cls;
}
function placeDraw(el, err) {
  const sv = el.querySelector("svg"), note = el.querySelector(".placenote"), ok = placeHolds() && place.jpg;
  if (err || (!ok && !sv.innerHTML)) {
    if (err) { sv.innerHTML = ""; sv.toggleAttribute("hidden", true); note.textContent = err; note.className = "placenote camresult warnish"; }
    return;
  }
  if (!ok) { sv.classList.add("old"); return; }   // the alignment has just changed: the new one is on its way
  sv.setAttribute("viewBox", placeBoxOf(place));
  sv.innerHTML = placeInner(place);
  sv.toggleAttribute("hidden", false);   // an SVG element has no .hidden property
  sv.classList.remove("old");
  placeNoteDraw(el);
}
const placeWanted = () => !!(me && !document.hidden && agent && agent.job && ["Loaded", "Preview", "Marking"].includes(agent.state)
  && cam && cam.calibration && (document.querySelector("#placeBox") || ($("#alDlg") && $("#alDlg").open && $("#alCam"))));
async function placeFetch() {
  if (placeBusy || !placeWanted()) return;
  placeBusy = true;
  let err = "";
  const seen = placeSeen;
  try {
    place = await api("GET", "/api/camera/placement");
    // An event during the request may be newer than the answer: then once more.
    placeOld = seen !== placeSeen && !!(agent && agent.job) && !sameAlign(place.align, agent.job.align);
  }
  catch (e) { place = null; err = e.message === "401" ? "" : uiMsg(e.message); }
  finally { placeBusy = false; }
  const el = document.querySelector("#placeBox");
  if (el) placeDraw(el, err);
  document.querySelectorAll("#alDlg .camview").forEach(camDraw);
  if (place && placeOld) placeFetch();
}
setInterval(placeFetch, 2000);
function placePreview() {
  const slot = $("#placeSlot");
  if (!slot || !camOn()) return;
  if (!current.placeEl) {
    const d = document.createElement("div");
    d.id = "placeBox";
    d.innerHTML = `<div class="placehead"><h3>${t("placeTitle")}</h3><button type="button" class="placeauto small" hidden>${t("camAuto")}</button></div>
      <div class="placenote camresult" role="status"></div><svg role="img" aria-label="${t("placeTitle")}" hidden></svg>`;
    d.querySelector(".placeauto").onclick = run(async () => {
      placeSay = [t("placeWait"), "warnish"];
      placeNoteDraw(d);
      try {
        const m = await api("POST", "/api/camera/auto-align");
        cam = { ...(cam || {}), last: m };
        placeSay = m.ok ? null : [camResultText(m), "bad"];
      } catch (e) { placeSay = e.message === "401" ? null : [uiMsg(e.message), "bad"]; }
      // What came out stays under the picture, for this alignment of this job.
      if (placeSay) placeSay.push(agent && agent.job && agent.job.job_id, { ...((agent && agent.job && agent.job.align) || {}) }, place && place.look);
      placeNoteDraw(d);
      placeOld = true;   // an answer fetched while aligning is older than this
      placeFetch();
    });
    current.placeEl = d;
  }
  const d = current.placeEl;
  slot.replaceWith(d);
  if (!cam) loadCam().then(placePreviewState); else placePreviewState();
}
function placePreviewState() {
  const d = current.placeEl;
  if (!d) return;
  d.querySelector(".placeauto").hidden = !(stationOp() && camReady() && agent && ["Loaded", "Preview"].includes(agent.state));
  if (cam && !cam.calibration) placeDraw(d, camNoCalText());
  else { placeDraw(d); placeFetch(); }
}

function camResultText(m) {
  if (!m) return "";
  const v = { mm: fmt2(m.off.mm), deg: fmt2(m.off.deg), n: m.steps };
  const head = m.ok ? tf("camOk", v) : m.steps != null && m.converged === false ? tf("camNotConverged", v) : tf("camOff2", v);
  const part = tf("camPart", { x: fmtSigned(m.plate.cx, 1), y: fmtSigned(m.plate.cy, 1), a: fmtSigned(m.plate.angle, 1) });
  const bigger = m.scale ? Math.round((m.scale - 1) * 100) : 0;
  return camIsText(m) + [head, part, m.handle ? t("camHandleNote") : m.mode === "shape" ? t("camShapeNote") : m.taught ? t("camTaughtNote") : t("camCentredNote"),
    m.plate.others ? tf("camOthers", { n: m.plate.others }) : "", m.plate.turn_unsure ? t("camTurnUnsure") : "",
    bigger >= 3 ? tf("camScale", { p: bigger }) : "", m.plate.empty === "stale" ? t("camEmptyStale") : ""].filter(Boolean).join(" ");
}
// Next to the alignment's result: what the focus dots said in the same picture. A note only; the
// alignment does not wait for the focus and works without it being taught.
function camFocusWarnText(m) {
  const f = m && m.focus;
  if (!f || f.ok) return "";
  const mm = fmt1(Math.abs(f.mm));
  return tf("camFocusWarn", { how: !f.sure ? tf("focAbout", { mm }) : f.mm > 0 ? tf("focUp", { mm }) : tf("focDown", { mm }) });
}

// Which taught part lies there, and whether it is the loaded job's.
function camWhichText(w) {
  if (w.unsure) return tf("camWhichUnsure", { a: w.alike.join(", ") });
  if (!w.template) return t("camWhichNone");
  const ts = w.templates || [w.template];
  const other = w.loaded && w.loaded !== w.template && !ts.includes(w.loaded);
  return (w.part ? tf("camWhichIsPart", { p: w.part, ts: (w.templates && w.templates.length ? w.templates : [w.template]).join(", ") })
    : tf("camWhichIs", { t: w.template })) + (other ? " " + tf("camWhichOther", { t: w.loaded }) : "");
}

// Calibrating is on the Station page, which only administrators have.
const camNoCalText = () => t(isAdmin() ? "camNoCal" : "camNoCalOp");
// The camera's part of the alignment window: live picture, and the three things it can do.
function camAlignHtml(templateId, teach) {
  if (!camOn() || !stationOp()) return "";
  const ok = camReady();
  return `<div class="camside"><div id="alCam"></div>
    <div class="row camrow"><button type="button" id="camAuto" class="primary" ${ok ? "" : "disabled"}>${t("camAuto")}</button>
      <button type="button" id="camMeasure" ${ok ? "" : "disabled"}>${t("camMeasure")}</button>
      ${teach ? `<button type="button" id="camTeach" class="small" ${ok ? "" : "disabled"}>${t("camTeach")}</button>` : ""}</div>
    <p class="muted small-text">${ok ? t("camAutoHint") : !cam.calibration ? camNoCalText() : t("camCalOld")}</p>
    <div id="camResult" class="camresult" role="status"></div>
    <div id="camFocusWarn" class="warn" role="status" hidden></div>
    ${!teach ? `<div class="row camrow"><a class="btn small" href="#/templates/${templateId}">${t("camToTpl")}</a>
        ${ok ? `<button type="button" id="camWhich" class="small">${t("camWhich")}</button>` : ""}</div>
      ${ok ? demoHandHtml(["part", "next_part", "next_shape"]) : ""}`
    : isAdmin() ? "" : camTeachHtml()}</div>`;
}
// The steps for teaching: beside the picture when opened from the Templates page, else to unfold under it.
function camTeachHtml() {
  const open = isAdmin();
  if (!camReady()) return `<details class="camteach" ${open ? "open" : ""}><summary>${t("camTeachBox")}</summary><p class="muted small-text">${isAdmin() ? t("camTeachNeedsCal") : camNoCalText()}</p></details>`;
  return `<details class="camteach" ${open ? "open" : ""}><summary>${t("camTeachBox")}</summary>
      <p class="muted small-text">${t(cam.mount === "head" ? "camTeachWhy" : "camTeachWhyFixed")}</p>
      <p class="small-text" id="camTeachState"></p>
      <ol class="small-text"><li>${t("camTeach1")} <button type="button" id="camEmpty" class="small">${t("camEmpty")}</button></li>
        <li>${t("camTeach2")} <button type="button" id="camShape" class="small">${t("camShape")}</button> <button type="button" id="camHandle" class="small">${t("camHandle")}</button></li>
        <li id="camCheck" role="status"></li></ol>
      <div class="row camrow"><button type="button" id="camWhich" class="small">${t("camWhich")}</button>
        <button type="button" id="camUnteach" class="small">${t("camUnteach")}</button></div>
      ${demoHandHtml(["part", "next_part", "next_shape"])}</details>`;
}
// The demo's drawn camera has no hands: buttons for what the operator does on the machine.
function demoHandHtml(which) {
  if (!cam || !cam.mock || !stationOp()) return "";
  const m = cam.mock, label = { part: m.part_in ? t("demoOut") : t("demoIn"), next_part: t("demoNext"), next_shape: t("demoShape"),
    sheet: m.sheet ? t("demoSheetOut") : t("demoSheetIn"),
    up: t("demoUp"), down: t("demoDown"), gauge: m.gauge ? t("demoGaugeOff") : t("demoGaugeOn") };
  return `<div class="row camrow demohand"><span class="muted small-text">${t("demoHand")}</span>
    ${which.map((w) => `<button type="button" class="small" data-demo="${w}">${label[w]}</button>`).join("")}</div>`;
}
function bindDemoHand(root, which, after) {
  root.querySelectorAll(".demohand").forEach((box) => box.querySelectorAll("[data-demo]").forEach((b) => (b.onclick = run(async () => {
    const w = b.dataset.demo;
    const m = await api("POST", "/api/camera/mock", { action: w === "part" ? (cam.mock.part_in ? "part_out" : "part_in") : w });
    cam = { ...cam, mock: m };
    const fresh = document.createElement("div");
    fresh.innerHTML = demoHandHtml(which);
    box.replaceWith(fresh.firstElementChild);
    bindDemoHand(root, which, after);
    if (after) after();
  }))));
}
function bindCamAlign() {
  if (!$("#alCam")) return null;
  const v = camViewEl();
  $("#alCam").appendChild(v);
  camStart(v);
  const show = (m, bad) => {
    cam = { ...(cam || {}), last: m };
    const r = $("#camResult");
    if (r) { r.textContent = camResultText(m); r.className = "camresult " + (bad || !m.ok || camOtherPart(m) ? "warnish" : "good"); }
    const w = $("#camFocusWarn"), wt = camFocusWarnText(m);
    if (w) { w.textContent = wt; w.hidden = !wt; }
    camDraw(v);
  };
  const act = (path) => run(async () => {
    const r = $("#camResult");
    if (r) { r.textContent = "…"; r.className = "camresult"; }
    if ($("#camFocusWarn")) $("#camFocusWarn").hidden = true;
    try { show(await api("POST", path)); }
    catch (e) { if (r) r.textContent = ""; throw e; }
  });
  $("#camAuto").onclick = act("/api/camera/auto-align");
  $("#camMeasure").onclick = act("/api/camera/measure");
  const taught = (r) => toast((r.alike && r.alike.length ? tf("camAlike", { a: r.alike.join(", ") }) + " " : "")
    + (r.place_only ? tf("camPlaceDone", { t: r.template, p: r.part_type })
    : r.target.kind === "handle" ? tf("camHandleDone", { t: r.template, w: fmt1(r.target.width_mm), d: fmt1(r.target.disc_mm) })
    : r.target.kind === "shape" ? tf("camShapeDone", { t: r.template, n: r.target.points, a: fmt1(r.target.area_mm2 / 100) })
    : tf("camTaught", { t: r.template, x: fmtSigned(r.target.ox, 2), y: fmtSigned(r.target.oy, 2), a: fmtSigned(r.target.angle, 2) }))
    + (r.part_type && !r.place_only ? " " + tf("camForPart", { p: r.part_type }) : ""), 9000);
  // What was taught for the loaded job's template, under "Teach a part".
  let teaching = null;
  // Step 3: the part is put down differently, aligned onto, and the operator says whether it is right.
  // ASKED: the placement to answer for. SAY: why this place did not count.
  const checkDraw = (asked, say) => {
    const el = $("#camCheck"), c = teaching && teaching.target && teaching.target.check;
    if (!el) return;
    const next = c && c.steps.find((s) => !c.done.includes(s));
    const what = { shift: "ckShift", turn: "ckTurn", round: "ckRound", again: "ckAgain" };
    el.className = c ? "" : "muted";
    el.innerHTML = !c ? t("ckTitle") : !next ? `<b class="ckdone">✓ ${tf("ckDone", { n: c.steps.length })}</b>`
      : asked ? `<b>${t("ckAsk")}</b>${asked.jpg ? `<svg viewBox="${placeBoxOf(asked)}">${placeInner(asked)}</svg>` : ""} <button type="button" class="small primary" data-ck="yes">${t("ckYes")}</button>
          <button type="button" class="small" data-ck="no">${t("ckNo")}</button>`
        : `${t("ckTitle")} ${c.done.length + 1}/${c.steps.length}: ${say ? `<span class="warnish">${esc(say)}</span> ` : ""}<b>${t(what[next])}</b>
          <button type="button" class="small" data-ck="go">${t("ckGo")}</button>`;
    const on = (k, f) => { const b = el.querySelector(`[data-ck="${k}"]`); if (b) b.onclick = run(f); };
    on("go", async () => {
      const r = $("#camResult");
      r.textContent = "…"; r.className = "camresult";
      const b = el.querySelector("[data-ck=go]");
      b.disabled = true; b.textContent = "…";
      let m;
      try { m = await api("POST", "/api/camera/teach-check"); } catch (e) { r.textContent = ""; checkDraw(); throw e; }
      show(m);
      const p = m.check.step ? await api("GET", "/api/camera/placement").catch(() => ({})) : null;
      checkDraw(p, p ? "" : t(m.ok ? "ckSame" : "ckOff"));
      if (p) $("#camCheck").scrollIntoView({ block: "nearest" });
    });
    const answer = (good) => async () => {
      try { teaching = await api("POST", "/api/camera/teach-check/answer", { good }); } catch (e) { checkDraw(); throw e; }
      checkDraw();
      if (good) return;
      el.innerHTML = `<span class="warnish">${t("ckWrong")}</span>`;   // until it is taught again
      const r = $("#camResult");
      r.textContent = t("ckWrong"); r.className = "camresult warnish";
      $("#alDlg").scrollTop = 0;   // to the picture and the arrows
    };
    on("yes", answer(true));
    on("no", answer(false));
  };
  const teachState = async () => {
    try { teaching = await api("GET", "/api/camera/teaching"); } catch (e) { return; }
    const el = $("#camTeachState"), g = teaching.target, p = teaching.plate, e = teaching.empty;
    if (!el) return;
    const first = !teaching.template ? t("camStNoJob") : teaching.place_missing ? ""
      : g && g.kind === "handle" ? tf("camStHandle", { at: fmtTime(g.at), by: g.by })
      : g && g.kind === "shape" ? tf("camStShape", { at: fmtTime(g.at), by: g.by, n: g.points, a: fmt1(g.area_mm2 / 100) })
      : !p ? t("camStNoPlate") : g ? tf("camStPlate", { w: p[0], h: p[1], at: fmtTime(g.at), by: g.by }) : tf("camStNone", { w: p[0], h: p[1] });
    const pt = teaching.part_type, pp = teaching.part;
    const partSay = !teaching.template || !pt || !pp ? ""
      : teaching.linked ? tf("camStPart", { p: pt, at: fmtTime(pp.at), by: pp.by, ts: teaching.templates.join(", ") }) + " "
      : tf("camStPartKnown", { p: pt }) + " ";
    el.textContent = partSay + first + " " + (!teaching.template ? "" : !e ? t("camStNoEmpty")
      : e.shared ? tf("camStEmptyShared", { at: fmtTime(e.at), t: e.from || "?" }) : tf("camStEmpty", { at: fmtTime(e.at) }));
    $("#camShape").disabled = $("#camHandle").disabled = !e;
    $("#camUnteach").disabled = !g && !e;
    checkDraw();
  };
  const after = async () => { await loadCam(); camDraw(v); await teachState(); };
  if ($("#camTeach")) $("#camTeach").onclick = run(async () => {
    if (!(await ask({ title: t("camTeach"), body: t("camTeachAsk"), okLabel: t("camTeach") }))) return;
    taught(await api("POST", "/api/camera/teach"));
    await after();
  });
  if ($("#camEmpty")) {
    $("#camEmpty").onclick = run(async () => {
      await api("POST", "/api/camera/empty");
      toast(t("camEmptyDone"), 7000);
      await after();
    });
    $("#camShape").onclick = run(async () => {
      if (!(await ask({ title: t("camShape"), body: t("camShapeAsk"), okLabel: t("camShape") }))) return;
      taught(await api("POST", "/api/camera/teach", { shape: true }));
      await after();
    });
    $("#camHandle").onclick = run(async () => {
      if (!(await ask({ title: t("camHandle"), body: t("camHandleAsk"), okLabel: t("camHandle") }))) return;
      taught(await api("POST", "/api/camera/teach", { handle: true }));
      await after();
    });
    $("#camUnteach").onclick = run(async () => {
      if (!teaching || !teaching.template) return;
      if (!(await ask({ title: t("camUnteach"), body: tf("camUnteachAsk", { t: teaching.template }), okLabel: t("camUnteach"), danger: true }))) return;
      await api("DELETE", "/api/camera/target?template=" + encodeURIComponent(teaching.template));
      await after();
    });
    teachState();
  }
  if ($("#camWhich")) $("#camWhich").onclick = run(async () => {
    const r = $("#camResult");
    r.textContent = "…"; r.className = "camresult";
    try {
      const w = await api("POST", "/api/camera/recognise");
      r.textContent = camWhichText(w);
      r.className = "camresult " + (w.template && (!w.loaded || w.loaded === w.template || (w.templates || []).includes(w.loaded)) ? "good" : "warnish");
    } catch (e) { r.textContent = ""; throw e; }
  });
  bindDemoHand($("#alDlg"), ["part", "next_part", "next_shape"]);
  return v;
}

// Focus: a window of its own, never part of the alignment. The camera reads the two red pointer
// dots twice a second and says which way and how far; the operator moves the column by its switch.
function focusText(f) {
  const mm = f.mm == null ? "" : fmt1(Math.abs(f.mm)), tol = fmt1(f.tolerance_mm);
  const n = (f.dots || []).length, seen = tf("focSubDots", { n, px: f.apart_px ? tf("focApart", { px: Math.round(f.apart_px) }) : "" });
  switch (f.problem) {
    case "red_light": return [t("focRed"), t("focSubRed"), "warnish"];
    case "marking": return [t("focMarking"), "", "warnish"];
    case "no_dots": return [t("focNoDots"), t("focSubNoDots"), "warnish"];
    case "not_calibrated": case "half_calibrated": return [t("focNoCal"), seen, ""];
    case "size": return [t("focSize"), t("focSubSize"), "warnish"];
    case "unclear": return [t("focUnclear"), t("focSubUnclear"), "warnish"];
    default:
  }
  if (f.ok) return [t("focOk"), tf("focSubOk", { mm: fmtSigned(f.mm, 1), tol }), "good"];
  if (!f.sure) {
    const how = { nearer: "focSubNearer", further: "focSubFurther", still: "focSubStill" }[f.trend] || "focSubAbout";
    return [tf("focAbout", { mm }), t(how), f.trend === "further" ? "bad" : "warnish"];
  }
  return f.mm > 0 ? [tf("focUp", { mm }), tf("focSubUp", { mm }), "warnish"] : [tf("focDown", { mm }), tf("focSubDown", { mm }), "warnish"];
}
function focusInfoText(k, tol) {
  return !k ? t("focInfoNone") : !k.ready ? t("focInfoHalf")
    : tf("focInfo", { at: fmtTime(k.at), by: k.by, g: fmt1(k.gauge_mm), k: fmt1(k.split_px_per_mm), tol: fmt1(tol) });
}
function openFocus() {
  if (!camOn()) return;
  let d = $("#focDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "focDlg"; document.body.appendChild(d); }
  if (d.open) return;
  const teach = isAdmin() && me.is_station, demo = ["up", "down", "gauge"];
  d.className = "aldlg wide";
  d.innerHTML = `<form method="dialog"><h2>${t("focTitle")}</h2><p class="muted">${t("focHint")}</p>
    <div class="alcols foccols"><div class="camside" id="focCam"></div>
      <div class="focside"><div id="focRead" class="focread" role="status" aria-live="polite">…</div>
        <p id="focSub" class="small-text"></p>
        <div class="row camrow"><button type="button" id="focRedOff" class="small" hidden>${t("focRedOff")}</button></div>
        ${demoHandHtml(demo)}
        ${teach ? `<details class="camteach"><summary>${t("focTeach")}</summary>
          <p class="muted small-text">${t("focTeachWhy")}</p><p class="small-text" id="focInfo"></p>
          <ol class="small-text"><li>${t("focT1")} <button type="button" id="focT1" class="small">${t("focT1Btn")}</button></li>
            <li>${t("focT2")} <label>${t("focGauge")} <input id="focGauge" type="number" min="0.5" max="50" step="0.01" value="${localStorage.getItem("focGauge") || 5}" style="width:90px"></label>
              <button type="button" id="focT2" class="small">${t("focT2Btn")}</button></li></ol>
          <div class="row camrow"><button type="button" id="focForget" class="small">${t("focForget")}</button></div></details>` : ""}
      </div></div>
    <div class="row" style="margin-top:16px"><span class="spacer"></span><button value="done" class="primary">${t("alignDone")}</button></div></form>`;
  const v = camViewEl();
  v.focusData = {};
  $("#focCam").appendChild(v);
  let timer = null;
  const show = (f) => {
    const [head, sub2, cls] = focusText(f);
    $("#focRead").textContent = head;
    $("#focRead").className = "focread " + cls;
    $("#focSub").textContent = sub2;
    $("#focRedOff").hidden = !(f.problem === "red_light" && stationOp());
    if ($("#focInfo")) {
      $("#focInfo").textContent = focusInfoText(f.calibration, f.tolerance_mm);
      $("#focT2").disabled = !f.calibration;
      $("#focForget").disabled = !f.calibration;
    }
    v.focusData = f;
    camDraw(v);
  };
  const tick = async () => {
    timer = null;
    if (!d.open) return;
    try { show(await api("GET", "/api/camera/focus")); }
    catch (e) {
      if (e.message === "401") return;
      $("#focRead").textContent = t("focNoPicture"); $("#focRead").className = "focread warnish"; $("#focSub").textContent = e.message;
    }
    if (d.open) timer = setTimeout(tick, 500);
  };
  d.onclose = () => {
    if (timer) clearTimeout(timer);
    camStop(v);
    d.innerHTML = "";
    if (current.camEl && current.camEl.open && current.camEl.isConnected) camStart(current.camEl.querySelector(".camview"));
    loadCam().then(() => { if (current.focusClosed) current.focusClosed(); });
  };
  stopAllCams();   // one stream at a time
  d.showModal();
  camStart(v);
  $("#focRedOff").onclick = run(() => api("POST", "/api/preview/stop"));
  bindDemoHand(d, demo);
  if (teach) {
    $("#focT1").onclick = run(async () => { show(await api("POST", "/api/camera/focus/teach", { step: "focus" })); toast(t("focT1Done"), 6000); });
    $("#focT2").onclick = run(async () => {
      const g = Number($("#focGauge").value);
      localStorage.setItem("focGauge", String(g));
      const f = await api("POST", "/api/camera/focus/teach", { step: "gauge", gauge_mm: g });
      show(f);
      toast(tf("focT2Done", { k: fmt1(f.calibration.split_px_per_mm) }), 7000);
    });
    $("#focForget").onclick = run(async () => {
      if (!(await ask({ title: t("focForget"), body: t("focForgetAsk"), okLabel: t("focForget"), danger: true }))) return;
      show(await api("DELETE", "/api/camera/focus"));
    });
  }
  tick();
}

// A fixed camera: was it moved since it was calibrated? (the last check; every measurement makes one)
function camPosText(p) {
  if (!p) return "";
  const at = fmtTime(p.at);
  return p.moved ? tf("camPosMoved", { px: fmt1(p.px), mm: fmt1(p.mm), at }) : p.sure ? tf("camPosOk", { at }) : tf("camPosUnsure", { at });
}

// Calibrating: the size of the part the crosses are burnt on (the last one's to begin with). The
// crosses for a size: as common/target.py lays them out, to say how many there will be.
const TARGET = { pitch: 18, minN: 3, maxN: 7, min: 20 };
function targetCount(mm) { return Math.max(TARGET.minN, Math.min(TARGET.maxN, Math.round(mm / TARGET.pitch) + 1)); }
let calOnStart = null;   // set while the window waits for START to burn the crosses
function askCalSize() {
  const d = $("#dlg");
  if (d.open) return Promise.resolve(null);
  const [w0, h0] = cam.target_size || [60, 60], [fw, fh] = cam.field || [0, 0];
  d.innerHTML = `<form method="dialog"><h2>${esc(t("camCalTitle"))}</h2>
    <ol class="steps"><li>${esc(t("camCal1"))}</li>
      <li>${esc(t("camCal2"))}
        <div class="calsize"><label>${esc(t("camCalW"))} <input id="calW" type="number" min="${TARGET.min}" max="${fw || ""}" step="1" value="${esc(String(w0))}" required></label>
          <label>${esc(t("camCalH"))} <input id="calH" type="number" min="${TARGET.min}" max="${fh || ""}" step="1" value="${esc(String(h0))}" required></label></div>
        <div class="muted small-text" id="calHint"></div></li>
      <li>${esc(t("camCal3"))} <div><button type="button" id="calLight" class="small">${esc(t("camCalLight"))}</button></div>
        <div class="small-text" id="calLit" role="status"></div></li>
      <li>${esc(t("camCal4"))}</li></ol>
    <div class="warn" id="calWait" role="status" hidden></div>
    <div class="row"><button value="" formnovalidate>${esc(t("cancel"))}</button>
      <button value="ok" id="calBurn" class="primary">${esc(t("camCalBurn"))}</button></div></form>`;
  let lit = false, armed = false;
  // The door is open: it closes only on START at the machine (automatic), so the burn waits for that press.
  d.querySelector("form").onsubmit = (e) => {
    if (!e.submitter || e.submitter.value !== "ok") return;
    if (!agent || !agent.door_seen || agent.door_open === false) return;
    e.preventDefault();
    if (armed) return;
    armed = true;
    ["#calW", "#calH", "#calLight", "#calBurn"].forEach((q) => { $(q).disabled = true; });
    $("#calWait").hidden = false;
    $("#calWait").textContent = t("camCalFocusing");
    run(async () => {
      try {
        await api("POST", "/api/camera/calibrate/ready", { ready: true });
      } catch (err) {
        armed = false;
        if (d.open && $("#calWait")) {
          $("#calWait").hidden = true;
          ["#calW", "#calH", "#calLight", "#calBurn"].forEach((q) => { $(q).disabled = false; });
        }
        throw err;
      }
      if (!armed || !d.open) { api("POST", "/api/camera/calibrate/ready", { ready: false }).catch(() => {}); return; }   // cancelled meanwhile
      lit = false;
      $("#calWait").textContent = t("camCalPressStart");
      $("#calBurn").disabled = false;   // the door closed by hand: burn from the screen
      calOnStart = () => { calOnStart = null; d.close("start"); };
    })();
  };
  $("#calLight").onclick = run(async () => {
    const w = +$("#calW").value, h = +$("#calH").value;
    await api("POST", "/api/camera/calibrate/light", { which: "target", width_mm: w, height_mm: h });
    lit = true;
    $("#calLit").textContent = tf("camCalLit", { w: fmt0(w), h: fmt0(h) });
  });
  const hint = () => {
    const w = +$("#calW").value, h = +$("#calH").value;
    const nx = targetCount(w), ny = targetCount(h), p = Math.round(Math.min(w / (nx - 1), h / (ny - 1)));
    $("#calHint").textContent = tf("camCalSize", { nx, ny, p: w && h ? p : "–", fw: fmt0(fw), fh: fmt0(fh) });
  };
  $("#calW").oninput = $("#calH").oninput = hint;
  hint();
  return new Promise((resolve) => {
    d.onclose = () => {
      const waited = !!calOnStart || d.returnValue === "start";
      calOnStart = null;
      armed = false;
      if (!d.returnValue && waited) api("POST", "/api/camera/calibrate/ready", { ready: false }).catch(() => {});
      if (!d.returnValue && lit) api("POST", "/api/preview/stop").catch(() => {});   // cancelled: the red light off again
      resolve(d.returnValue ? { width_mm: +$("#calW").value, height_mm: +$("#calH").value, started: waited } : null);
    };
    d.returnValue = "";
    d.showModal();
    $("#calW").focus();
  });
}

// Calibrating from the printed sheet: print it, lay it under the red light's box, calibrate.
function askPrinted() {
  const d = $("#dlg");
  if (d.open) return Promise.resolve(false);
  d.innerHTML = `<form method="dialog"><h2>${esc(t("camPrTitle"))}</h2>
    <ol class="steps"><li>${esc(t("camPr1"))} <div><a class="btn small" href="/api/camera/sheet" target="_blank" rel="noopener">${esc(t("camSheet"))}</a></div></li>
      <li>${esc(t("camPr2"))} <div><button type="button" id="prLight" class="small">${esc(t("camCalLight"))}</button></div></li>
      <li>${esc(t("camPr3"))}</li></ol>
    <p class="small-text" id="prLit" role="status"></p><p class="muted small-text">${esc(t("camPrNote"))}</p>
    <div class="row"><button value="" formnovalidate>${esc(t("cancel"))}</button><button value="ok" class="primary">${esc(t("camPrGo"))}</button></div></form>`;
  let lit = false;
  $("#prLight").onclick = run(async () => {
    await api("POST", "/api/camera/calibrate/light", { which: "sheet" });
    lit = true;
    $("#prLit").textContent = t("camPrLit");
  });
  return new Promise((resolve) => {
    d.onclose = () => {
      if (!d.returnValue && lit) api("POST", "/api/preview/stop").catch(() => {});
      resolve(!!d.returnValue);
    };
    d.returnValue = "";
    d.showModal();
  });
}

// Station screen: the camera's card. The live picture is made once; the texts around it are redrawn.
function camStationCard(station) {
  const box = $("#camBox");
  if (!box) return;
  box.innerHTML = `<h2>${t("camTitle")}</h2><div class="camcols"><div id="camLive"></div><div><div id="camInfo"></div></div></div>`;
  let view = null;
  const draw = () => {
    if (!$("#camInfo")) return;
    const c = cam && cam.camera;
    if (!c || !c.enabled) {
      $("#camInfo").innerHTML = `<p class="muted">${c && c.source !== "off" ? esc(tf("camProblem", { e: c.problem || "" })) : t("camOff")}</p>
        ${isAdmin() && station ? `<div class="row"><button id="camProbe" class="small">${t("camProbe")}</button></div><div id="camFound"></div>` : ""}`;
    } else {
      if (!view) { view = camViewEl(); $("#camLive").appendChild(view); camStart(view); }
      const k = cam.calibration;
      $("#camInfo").innerHTML = `<p class="${k && cam.calibration_fits !== false ? "" : "warn"}">${!k ? t("camCalNone") : cam.calibration_fits === false ? t("camCalOld")
          : esc(tf(k.sheet ? "camSheetInfo" : k.printed ? "camPrInfo" : k.burnt ? "camCalInfo" : "camCalInfoOld", { at: fmtTime(k.at), by: k.by, t: k.template, n: k.points_used, rms: fmt2(k.rms_mm), max: fmt2(k.max_mm), px: fmt2(k.mm_per_px),
            w: k.burnt ? fmt0(k.burnt.width) : "", h: k.burnt ? fmt0(k.burnt.height) : "",
            s: k.printed ? fmt1(k.printed.scale * 100) : "" }))}${k && k.printed && k.printed.scale < 0.98 ? " " + esc(t("camPrRed")) : ""}</p>
        ${cam.tolerance ? `<p class="muted small-text">${tf("camTol", { mm: fmt2(cam.tolerance.mm), deg: fmt2(cam.tolerance.deg) })}</p>` : ""}
        <p class="muted small-text">${t(cam.mount === "head" ? "camMountHead" : "camMountHousing")}</p>
        ${cam.mount !== "head" && k ? `<p id="camPos">${esc(camPosText(cam.position))}</p>
          ${stationOp() ? `<div class="row" style="margin-bottom:12px"><button id="camPosBtn" class="small">${t("camPosBtn")}</button></div>` : ""}` : ""}
        <p>${esc(focusInfoText(cam.focus, cam.tolerance ? cam.tolerance.focus_mm : 0.5))}</p>
        <div class="row" style="margin-bottom:12px"><button id="camFocus">${t("focBtn")}${isAdmin() && station ? " / " + t("focTeach") : ""}</button></div>
        ${isAdmin() ? `<div class="row"><button id="camCal" class="primary" ${station ? "" : "disabled"}>${t("camCal")}</button>
          ${cam.desk ? `<a class="btn small" href="/api/camera/sheet" target="_blank" rel="noopener">${t("camSheet")}</a>`
            : `<button id="camCalPr" ${station ? "" : "disabled"}>${t("camPrBtn")}</button>`}
          ${k ? `<button id="camForget" class="small" ${station ? "" : "disabled"}>${t("camForget")}</button>` : ""}
          ${station ? "" : `<span class="muted small-text">${t("onlyStationHere")}</span>`}</div>
          ${station ? demoHandHtml(["sheet"]) : ""}
          <details class="camteach" id="camPics"><summary>${t("camPics")}</summary><div id="camPicList" class="small-text">…</div></details>` : ""}`;
      camDraw(view);
      bindDemoHand($("#camInfo"), ["sheet"]);
      if ($("#camPics")) $("#camPics").addEventListener("toggle", run(async () => {
        if (!$("#camPics").open) return;
        const r = await api("GET", "/api/camera/pictures"), shown = r.files.slice(0, 40);
        const link = (f) => `<a href="/api/camera/pictures/${encodeURIComponent(f.name)}" target="_blank" rel="noopener">${esc(f.name)}</a>`;
        $("#camPicList").innerHTML = `<p class="muted">${esc(tf("camPicsWhy", { k: r.keep }))}</p>`
          + (shown.length ? `<ul>${shown.map((f) => `<li>${link(f)}</li>`).join("")}</ul>` : `<p>${t("camPicsNone")}</p>`)
          + (r.files.length > shown.length ? `<p class="muted">${esc(tf("camPicsMore", { n: r.files.length - shown.length, f: r.folder || "" }))}</p>` : "");
      }));
    }
    if ($("#camProbe")) $("#camProbe").onclick = run(async () => {
      const r = await api("GET", "/api/camera/devices");
      $("#camFound").innerHTML = r.devices.length ? `<p>${t("camProbeList")}</p><ul>${r.devices.map((d) => `<li><b>${d.device}</b>: ${d.size[0]} × ${d.size[1]}</li>`).join("")}</ul>`
        : `<p class="muted">${t("camProbeNone")}</p>`;
    });
    if ($("#camCal")) $("#camCal").onclick = run(async () => {
      let size = null;
      if (cam.desk) {
        if (!(await ask({ title: t("camCalTitle"), body: t("camSheetAsk"), okLabel: t("camCal") }))) return;
      } else if (!(size = await askCalSize())) return;
      cam = { ...(await api("POST", "/api/camera/calibrate", size || undefined)), is_station: cam.is_station };
      const k = cam.calibration;
      toast(tf(k.sheet ? "camSheetDone" : "camCalDone", { n: k.points_used, rms: fmt2(k.rms_mm), px: fmt2(k.mm_per_px) }), 7000);
      draw();
    });
    if ($("#camCalPr")) $("#camCalPr").onclick = run(async () => {
      if (!(await askPrinted())) return;
      cam = { ...(await api("POST", "/api/camera/calibrate", { printed: true })), is_station: cam.is_station };
      const k = cam.calibration;
      toast(tf("camPrDone", { n: k.points_used, rms: fmt2(k.rms_mm), px: fmt2(k.mm_per_px), s: fmt1(k.printed.scale * 100) }), 9000);
      draw();
    });
    if ($("#camForget")) $("#camForget").onclick = run(async () => {
      if (!(await ask({ title: t("camForget"), body: t("camForgetAsk"), okLabel: t("camForget"), danger: true }))) return;
      cam = { ...(await api("DELETE", "/api/camera/calibration")), is_station: cam.is_station };
      draw();
    });
    if ($("#camPosBtn")) $("#camPosBtn").onclick = run(async () => {
      const p = await api("POST", "/api/camera/check-position");
      cam = { ...cam, position: p };
      draw();
    });
    if ($("#camFocus")) $("#camFocus").onclick = () => {
      if (view) camStop(view);   // one stream at a time on this page
      current.focusClosed = () => { current.focusClosed = null; if (view && view.isConnected) camStart(view); draw(); };
      openFocus();
    };
  };
  draw();
  loadCam().then(draw);
}

/* ------------------------------------------------------------ laser settings for one run */

// Power, speed, frequency, loops of the loaded run, each within the template's range. Sent as the
// whole set of changes (a setting at the template's value is no change); the agent writes them into
// the loaded copy only.
function openPens(spec) {
  let d = $("#penDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "penDlg"; d.className = "aldlg"; document.body.appendChild(d); }
  const cur = (agent && agent.job && agent.job.pens) || {};
  const val = (p, k) => ((cur[p.no] || {})[k] ? cur[p.no][k][1] : p.params[k]);
  const fmt = (k, v) => penVal(k, v) + " " + PEN_UNIT[k];
  d.innerHTML = `<form method="dialog"><h2>${t("pensTitle2")}</h2><p class="muted">${t("pensDlgHint")}</p>
    ${spec.map((p) => `<div class="card"><h3>${t("penCol")} ${p.no}${p.name ? " – " + esc(p.name) : ""} <span class="muted small-text">${esc(penObjs(p))}</span></h3>
      ${Object.entries(p.limits).map(([k, [lo, hi]]) => `<div class="row penrow" style="align-items:center;gap:10px;margin:6px 0">
        <span style="min-width:130px"><b>${penLabel(k)}</b></span>
        <button type="button" class="pstep" data-d="-1" aria-label="−">−</button>
        <input class="pval" data-pen="${p.no}" data-k="${k}" type="number" step="${PEN_STEP[k]}" min="${toShown(k, lo)}" max="${toShown(k, hi)}" value="${toShown(k, val(p, k))}" style="width:110px" aria-label="${penLabel(k)}">
        <button type="button" class="pstep" data-d="1" aria-label="+">+</button>
        <span>${PEN_UNIT[k]}</span>
        <span class="muted small-text">${esc(tf("pensRange", { lo: fmt(k, lo), hi: fmt(k, hi) }))} · ${esc(tf("pensTpl", { v: fmt(k, p.params[k]) }))}</span></div>`).join("")}</div>`).join("")}
    <div class="row" style="margin-top:16px"><button type="button" id="pReset">${t("pensReset")}</button><span class="spacer"></span>
      <button value="cancel">${t("pensCancel")}</button><button type="button" id="pApply" class="primary">${t("pensApply")}</button></div></form>`;
  d.onclose = () => { d.innerHTML = ""; };
  d.showModal();
  d.querySelectorAll(".pstep").forEach((b) => (b.onclick = () => {
    const inp = b.parentElement.querySelector(".pval");
    const v = Number(inp.value) + Number(b.dataset.d) * Number(inp.step);
    inp.value = Math.min(Number(inp.max), Math.max(Number(inp.min), Math.round(v * 1000) / 1000));
  }));
  const send = run(async (pens) => {
    await api("POST", "/api/pens", { pens });
    toast(t("pensSet"));
    d.close();
  });
  $("#pApply").onclick = () => {
    // Not a submit button, so the fields' min/max are checked here: the browser says which value
    // is out of range, in the unit the field shows.
    const f = d.querySelector("form");
    if (f && f.reportValidity && !f.reportValidity()) return;
    const pens = {};
    d.querySelectorAll(".pval").forEach((el) => {
      pens[el.dataset.pen] = pens[el.dataset.pen] || {};
      pens[el.dataset.pen][el.dataset.k] = fromShown(el.dataset.k, el.value);
    });
    send(pens);
  };
  $("#pReset").onclick = () => send({});
}
window.addEventListener("hashchange", () => { const d = $("#penDlg"); if (d && d.open) d.close(); });

/* ------------------------------------------------------------ the marking steps (job and run) */

// The red light as a switch: a bulb that is lit while it is on (the click switches it).
const BULB = (on) => `<svg class="bulb${on ? " on" : ""}" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
  ${on ? `<g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 1v2M3.5 4.5l1.4 1.4M20.5 4.5l-1.4 1.4M1 12h2M21 12h2"/></g>` : ""}
  <path d="M12 5a6 6 0 0 0-3.5 10.9V18h7v-2.1A6 6 0 0 0 12 5z" fill="${on ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.8"/>
  <path d="M9.5 20h5M10.5 22.5h3" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`;
const redBtnInner = (on) => `${BULB(on)}<span>${t("redLight")}</span>`;  // the bulb shows on/off
const redBtnAttrs = (on) => `class="redbtn${on ? " on" : ""}" aria-pressed="${on}" title="${on ? t("redStop") : t("redStart")}"`;

Object.assign(T.de, {
  redShows: "Rotlicht zeigt", "redMode.frame": "Rahmen", "redMode.contour": "Konturen", redObject: "Objekt",
  redAll: "alle Objekte", markOne: "Nur dieses Objekt lasern", markedOneOk: "{obj} gelasert. Der Auftrag bleibt geladen.",
  markOneHint: "Lasert nur {obj}. Der Auftrag bleibt geladen und gilt danach nicht als gelasert.",
  pensOffBtn: "Stifte wählen …", pensOffTitle: "Welche Stifte lasern?",
  pensOffHint: "Ohne Haken wird nicht gelasert, z. B. ein Logo, das schon auf dem Teil ist. Gilt nur für diesen Lauf; das Rotlicht geht dabei aus.",
  pensOffRun: "Für diesen Lauf ausgeschaltet: Stift {list}", pensOffSet: "Stifte übernommen.", pensOffAll: "Mindestens ein Stift muss an bleiben.",
});
Object.assign(T.en, {
  redShows: "Red light shows", "redMode.frame": "Frame", "redMode.contour": "Shapes", redObject: "Object",
  redAll: "all objects", markOne: "Mark this object only", markedOneOk: "{obj} marked. The job stays loaded.",
  markOneHint: "Marks only {obj}. The job stays loaded and does not count as marked afterwards.",
  pensOffBtn: "Choose pens …", pensOffTitle: "Which pens to mark?",
  pensOffHint: "Without a tick nothing is marked, e.g. a logo already on the part. For this run only; the red light is switched off.",
  pensOffRun: "Switched off for this run: pen {list}", pensOffSet: "Pens applied.", pensOffAll: "At least one pen must stay on.",
});

// What the red light shows (mode, one object) and Mark of one object, chosen before or while it runs.
// Kept per loaded job; the agent keeps the mode from job to job.
let redPick = { key: null, mode: "frame", entity: "" };
function syncRedPick() {
  const key = agent && agent.job ? agent.job.job_id : null;
  if (key !== redPick.key) {
    const pv = (agent && agent.preview) || {};
    redPick = { key, mode: pv.mode || "frame", entity: pv.entity || "" };
  }
  if (agent && agent.state === "Preview" && agent.preview) {  // the running red light, whoever switched it
    redPick.mode = agent.preview.mode || "frame";
    redPick.entity = agent.preview.entity || "";
  }
  const objs = (agent && agent.job && agent.job.objects) || [];
  if (redPick.entity && !objs.includes(redPick.entity)) redPick.entity = "";
}

function redExtrasHtml(ready, oneObjOk) {
  syncRedPick();
  const modes = (agent && agent.red_light_modes) || ["frame"];
  const objs = agent && agent.entity_supported ? (agent.job.objects || []) : [];
  const used = agent.job.used_pens || [];
  return `<div class="redextra">
      ${modes.length > 1 ? `<label class="hint">${t("redShows")} <select id="redMode">${modes.map((m) =>
        `<option value="${esc(m)}" ${redPick.mode === m ? "selected" : ""}>${esc(t("redMode." + m))}</option>`).join("")}</select></label>` : ""}
      ${objs.length ? `<label class="hint">${t("redObject")} <select id="redObj"><option value="">${t("redAll")}</option>${objs.map((o) =>
        `<option value="${esc(o)}" ${redPick.entity === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></label>` : ""}
      ${oneObjOk && objs.length && redPick.entity ? `<button id="bMarkOne" class="small" ${ready ? "" : "disabled"}>${t("markOne")}</button>
        <p class="muted small-text">${esc(tf("markOneHint", { obj: redPick.entity }))}</p>` : ""}
      ${agent.pen_adjust && used.length > 1 ? `<button id="bPensOff" class="small" ${ready ? "" : "disabled"}>${t("pensOffBtn")}</button>` : ""}
    </div>`;
}
// What is only needed now and then (laser settings, what the red light shows, one object, pens) stays
// folded below Mark and Stop. Open again after a redraw, and while one object is chosen.
let moreOpen = false;
document.addEventListener("toggle", (e) => { if (e.target.id === "moreOpts") moreOpen = e.target.open; }, true);
function moreOptsHtml(ready, pensOk, oneObjOk) {
  const extras = redExtrasHtml(ready, oneObjOk);  // first: it settles redPick
  return `<details id="moreOpts" ${moreOpen || redPick.entity ? "open" : ""}><summary>${t("moreOpts")}</summary>
    ${pensOk ? `<button id="bPens" class="pensbtn small" ${!ready ? "disabled" : ""}>${t("pensBtn")}</button>` : ""}${extras}</details>`;
}

function openPensOff() {
  let d = $("#penOffDlg");
  if (!d) { d = document.createElement("dialog"); d.id = "penOffDlg"; d.className = "aldlg"; document.body.appendChild(d); }
  const used = (agent && agent.job && agent.job.used_pens) || [];
  const off = (agent && agent.job && agent.job.pens_off) || [];
  d.innerHTML = `<form method="dialog"><h2>${t("pensOffTitle")}</h2><p class="muted">${t("pensOffHint")}</p>
    ${used.map((p) => `<label class="penpick"><input type="checkbox" class="pon" value="${p}" ${off.includes(p) ? "" : "checked"}>
      <b>${t("penCol")} ${p}</b><span class="muted small-text">${esc(((agent.job.pen_objects || {})[p] || []).join(", "))}</span></label>`).join("")}
    <div class="row" style="margin-top:16px"><span class="spacer"></span><button value="cancel">${t("pensCancel")}</button>
      <button type="button" id="poApply" class="primary">${t("pensApply")}</button></div></form>`;
  d.onclose = () => { d.innerHTML = ""; };
  d.showModal();
  $("#poApply").onclick = run(async () => {
    const pens = [...d.querySelectorAll(".pon:not(:checked)")].map((el) => Number(el.value));
    if (pens.length >= used.length) { toast(t("pensOffAll")); return; }
    await api("POST", "/api/pens-off", { pens });
    toast(t("pensOffSet"));
    d.close();
  });
}
window.addEventListener("hashchange", () => { const d = $("#penOffDlg"); if (d && d.open) d.close(); });

// Mark (the whole layout, or ENTITY only): red light off first, a reason for a re-mark.
async function markNow(markUrl, needsReason, entity) {
  // The page is drawn again on every agent event, so the button may be a new one while the first
  // tap's request is still on its way: one Mark at a time across redraws.
  if (markBusy) return;
  markBusy = true;
  try {
    let reason = null;
    if (needsReason) {
      reason = await ask({ title: t("remarkTitle"), body: t("reason") + " " + t("remarkBody"), input: true, okLabel: t("remark") });
      if (!reason) return;
    }
    if (agent && agent.state === "Preview") await api("POST", "/api/preview/stop");  // red light off, then mark
    await api("POST", markUrl, entity ? { remark_reason: reason, entity } : { remark_reason: reason });
  } finally { markBusy = false; }
}

// Load, close the door, check with the red light, then mark. Shared by one job and a run of plates.
function flowHtml({ loadedHere, st, redSeen, markLabel, markOk, loadDisabled, extraLoad = "", after = "", alignOk = false, pensOk = false, oneObjOk = false }) {
  const door = agent ? agent.door_open : null;
  const canClose = agent && agent.door_close_supported;
  const ready = loadedHere && ["Loaded", "Preview"].includes(st);
  // Changed for this run only: said right above Mark, wherever it was set.
  const job = (loadedHere && agent.job) || {}, changed = [];
  if (Object.keys(job.pens || {}).length) changed.push(tf("pensChangedRun", { list: runPenText(job.pens) }));
  if ((job.pens_off || []).length) changed.push(tf("pensOffRun", { list: job.pens_off.join(", ") }));
  return `<div class="card flow"><h2>${t("flowTitle")}</h2><ol>
      <li class="${loadedHere ? "done" : "now"}">${loadedHere
        ? `<div class="stepdone"><b>${t("loaded")}</b><button id="bLoad" class="small" data-loaded="1" ${loadDisabled ? "disabled" : ""}>${t("loadAgain")}</button></div>`
        : `<button id="bLoad" ${loadDisabled ? "disabled" : ""}>${t("stepLoad")}</button>`}${extraLoad}</li>
      <li class="${door === false ? "done" : loadedHere ? "now" : ""}">${door === false
        ? `<div class="stepdone"><b>${esc(doorText(agent))}</b></div>`  // closed: nothing to do here
        : `${canClose ? `<button id="bDoor" ${!agent || st === "Marking" ? "disabled" : ""}>${t("closeDoor")}</button>` : `<span>${t("stepDoorHand")}</span>`}
        <span class="hint doorline"><i class="dot ${door ? "stop" : ""}"></i>${esc(doorText(agent))}</span>`}</li>
      <li class="${ready ? "now" : ""}"><div class="redrow"><button id="bRed" ${!ready ? "disabled" : ""} ${redBtnAttrs(st === "Preview")}>${redBtnInner(st === "Preview")}</button>
        ${alignOk ? `<button id="bAlign" ${!ready ? "disabled" : ""}>${t("alignBtn")}</button>` : ""}</div></li>
    </ol>
    ${loadedHere ? `<div id="placeSlot"></div>` : ""}
    ${changed.map((w) => `<div class="warn">${esc(w)}</div>`).join("")}
    <div class="markbar"><button id="bMark" class="mark" ${markOk ? "" : "disabled"}>${markLabel}</button>
      <button id="bStop" class="stop">${t("stop")}</button></div>
    ${loadedHere && agent.job ? moreOptsHtml(ready, pensOk, oneObjOk) : ""}${after}</div>`;
}

// In place of the steps once a job or run is marked in full: the back-end took it off the laser
// (a START press cannot mark it twice). Re-marking loads it again and asks for the reason.
/* The photo taken after a marking: A = {run, photo: true | "pending" | false, started_at}. */
const photoUrl = (run) => `/api/marks/${encodeURIComponent(run)}/photo.jpg`;
const photoBtn = (a) => a.photo === true
  ? `<button type="button" class="photobtn" data-photo="${esc(a.run)}" data-title="${esc([[a.order_no, a.position].filter(Boolean).join(" / "), fmtTime(a.started_at)].filter(Boolean).join(" · "))}">${t("photo")}</button>` : "";
const photoBig = (a) => !a || !a.photo ? "" : a.photo === true
  ? `<button type="button" class="photobig" data-photo="${esc(a.run)}" data-title="${esc(fmtTime(a.started_at))}"><img src="${photoUrl(a.run)}" alt="${t("photo")}"></button>`
  : `<div class="photobig wait">${t("photoComes")}</div>`;
document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest("[data-photo]");
  if (!b) return;
  const d = $("#dlg");
  if (d.open) return;
  d.innerHTML = `<form method="dialog" class="wide"><h2>${t("photo")} · ${esc(b.dataset.title)}</h2>
    <a href="${photoUrl(b.dataset.photo)}" target="_blank" rel="noopener"><img class="photofull" src="${photoUrl(b.dataset.photo)}" alt="${t("photo")}"></a>
    <div class="row"><span class="spacer"></span><button value="ok" class="primary">${t("dlgClose")}</button></div></form>`;
  d.classList.add("wide");
  d.onclose = () => d.classList.remove("wide");
  d.returnValue = "";
  d.showModal();
});
// The photo comes a moment after the result (while the laser marks, there is nothing to wait for):
// READ() gets the page's data anew and returns its newest attempt. Only the photo's own place is
// drawn again, never the page: its buttons stay where the operator's finger is.
let photoTimer = null;
const photoPending = (a) => !!(a && a.photo === "pending" && a.result);
function photoWait(a, here, read) {
  clearTimeout(photoTimer);
  if (!photoPending(a)) return;
  photoTimer = setTimeout(async () => {
    if (left(here)) return;
    const now = await read().catch(() => a);
    if (left(here)) return;
    const w = document.querySelector(".photobig.wait");
    if (w && !photoPending(now)) w.outerHTML = photoBig(now) || "";
    photoWait(now, here, read);
  }, 800);
}

function doneHtml({ title, last, photo = null, next = "" }) {
  return `<div class="card flow donecard"><div class="bigok"><span>✓</span>${esc(title)}</div>
    ${last ? `<p class="muted">${esc(tf("doneBy", { when: fmtTime(last.started_at), who: last.operator || "" }))}</p>` : ""}
    ${photoBig(photo)}
    <p class="hint">${t("doneUnloaded")}</p>
    ${next}<a class="btn ${next ? "" : "primary"} big" href="#/queue">${t("toList")}</a>
    <button id="bRedo" class="linkish">${t("redoLink")}</button></div>`;
}

function bindFlow({ load, markUrl, needsReason, st, templateId, pens = [] }) {
  if ($("#bAlign")) $("#bAlign").onclick = () => openAlign(templateId);
  if ($("#bPens")) $("#bPens").onclick = () => openPens(pens);
  placePreview();
  refreshAlign();  // the page was drawn again after an agent change: follow it in the open window
  // Stop is never held back while an earlier Stop is on its way (no event passed: run() does not disable it).
  $("#bStop").onclick = () => run(() => api("POST", "/api/stop"))();
  $("#bLoad").onclick = run(async () => {
    // Loading again puts the job back as the template has it: what was set for this run is gone.
    const j = $("#bLoad").dataset.loaded && agent && agent.job;
    const a = (j && j.align) || {};
    if (j && (Object.keys(j.pens || {}).length || (j.pens_off || []).length || a.dx || a.dy || a.angle
              || st === "Preview")) {
      if (!(await ask({ title: t("reloadQ"), body: t("reloadBody"), okLabel: t("reloadOk") }))) return;
    }
    await load();
  });
  if ($("#bDoor")) $("#bDoor").onclick = run(() => api("POST", "/api/door/close"));
  $("#bRed").onclick = run(() => (st === "Preview" ? api("POST", "/api/preview/stop")
    : api("POST", "/api/preview/start", { mode: redPick.mode, entity: redPick.entity || "" })));
  // A new choice while the red light runs switches it at once; otherwise it is used at the next start.
  const pick = run(async () => {
    if ($("#redMode")) redPick.mode = $("#redMode").value;
    if ($("#redObj")) redPick.entity = $("#redObj").value;
    if (agent && agent.state === "Preview") await api("POST", "/api/preview/start", { mode: redPick.mode, entity: redPick.entity || "" });
    else if (current.onAgent) current.onAgent(agent, true);  // show "mark this object" for the new choice
  });
  if ($("#redMode")) $("#redMode").onchange = pick;
  if ($("#redObj")) $("#redObj").onchange = pick;
  if ($("#bMarkOne")) $("#bMarkOne").onclick = run(() => markNow(markUrl, needsReason, redPick.entity));
  if ($("#bPensOff")) $("#bPensOff").onclick = () => openPensOff();
  $("#bMark").onclick = run(() => markNow(markUrl, needsReason, null));
}
let markBusy = false;

/* ------------------------------------------------------------ batch: several plates in one run */

async function viewBatch(id) {
  const here = current;
  let b = await api("GET", "/api/batches/" + id);
  if (left(here)) return;
  const main = $("#main");
  const station = stationOp();
  const key = "B" + b.id;
  let redSeen = false;
  let redo = false;  // as on the job page

  const draw = () => {
    const loadedHere = agent && agent.job && agent.job.job_id === key;
    const st = agent ? agent.state : null;
    if (loadedHere && st === "Preview") redSeen = true;
    const busy = st === "Marking";
    const loadedKeys = loadedHere ? agent.job.slots.map((x) => x.key) : [];
    const anyMarked = b.jobs.some((j) => j.already_marked && loadedKeys.includes(String(j.id)));
    const allDone = b.jobs.every((j) => ["Marked", "Cancelled"].includes(j.status));
    const invalid = b.jobs.some((j) => Object.keys(j.validation).length);
    const incl = redo || ($("#inclM") ? $("#inclM").checked : false);
    const done = station && allDone && !loadedHere && !redo;
    const flow = done ? doneHtml({ title: t("doneRunMarked"), last: null, photo: b.last,
      next: b.next_batch_id ? `<a id="bNext" class="btn primary big" href="#/batch/${b.next_batch_id}">${t("nextRun")} →</a>` : "" })
    : station ? flowHtml({
      loadedHere, st, redSeen, markOk: loadedHere && ["Loaded", "Preview"].includes(st),
      markLabel: `${anyMarked ? t("remark") : t("mark")} (${loadedKeys.length || "–"})`,
      loadDisabled: busy || invalid || (allDone && !incl),
      extraLoad: `<label class="hint row" style="gap:8px" ${b.jobs.some((j) => j.status === "Marked" || j.already_marked) ? "" : "hidden"}><input type="checkbox" id="inclM" ${incl ? "checked" : ""}>${t("includeMarked")}</label>`,
      after: b.next_batch_id ? `<a class="btn" href="#/batch/${b.next_batch_id}">${t("nextRun")}</a>` : "",
      alignOk: !!(agent && agent.layout_supported),
      pensOk: !!(agent && agent.pen_adjust && (b.template.pen_adjust || []).length),
    }) : `<div class="card"><p>${t("notStation")}</p></div>`;
    const slotValues = (j) => {  // as on the job page
      const sl = loadedHere && (agent.job.slots || []).find((x) => x.key === String(j.id));
      return sl ? sl.values : j.current_values || j.values;
    };
    const stale = loadedHere && b.jobs.some((j) => {
      const sl = (agent.job.slots || []).find((x) => x.key === String(j.id));
      return sl && j.current_values && !sameValues(sl.values, j.current_values);
    });
    main.innerHTML = `${laserBanner()}${station ? staleHtml(stale) : ""}
      ${allDone && !done ? `<div class="warn">${t("runDone")} ${b.next_batch_id ? `<a href="#/batch/${b.next_batch_id}">${t("nextRun")}</a>` : ""}</div>` : ""}
      ${agent && agent.stop_supported === false ? `<div class="warn bad">${t("noStop")}</div>` : ""}
      <div class="work"><div>
        <div class="card"><div class="jobhead"><h1>${t("runOf")} ${b.id}</h1><span class="muted">${b.jobs.length} ${t("plates")}</span></div>
          <p class="muted">${t("template")}: ${esc(b.template.name)} v${b.template.version}, ${b.layout.cols} × ${b.layout.rows},
            ${esc(b.layout.plate.w)} × ${esc(b.layout.plate.h)} mm</p>
          <img class="preview" src="/api/batches/${b.id}/preview?ts=${loadedHere ? previewTs(agent) : valuesTs(b.jobs.map((j) => [j.slot, j.status, slotValues(j)]))}" alt="${t("preview")}">
          <table style="margin-top:14px"><thead><tr><th>${t("slot")}</th><th>${t("order")}</th><th>${t("values")}</th><th>${t("status")}</th></tr></thead><tbody>
          ${b.jobs.map((j) => `<tr><td><b>${j.slot + 1}</b>${loadedHere && !loadedKeys.includes(String(j.id)) ? ' <span class="muted">–</span>' : ""}</td>
            <td><a href="#/job/${j.id}">${esc(j.order_no || "#" + j.id)} ${esc(j.position || "")}</a></td>
            <td><span class="val">${esc(Object.values(slotValues(j)).join(" | "))}</span>${Object.entries(j.validation).map(([k, v]) => `<div class="err">${esc(k)}: ${esc(v.join(", "))}</div>`).join("")}</td>
            <td>${chip(j.status)}</td></tr>`).join("")}</tbody></table>
        </div>
        <div id="camSlot"></div>
      </div>${flow}</div>`;
    placeCamDock();
    photoWait(b.last, here, async () => {
      return (await api("GET", "/api/batches/" + b.id)).last;   // b stays: other changes are drawn by onData
    });
    if (done) {
      if ($("#bNext")) $("#bNext").focus();
      $("#bRedo").onclick = run(async () => {
        redo = true; draw();
        await loadOnLaser(`/api/batches/${b.id}/load`, { include_marked: true });
      });
      return;
    }
    if (!station) return;
    if ($("#bReload")) $("#bReload").onclick = run(() => loadOnLaser(`/api/batches/${b.id}/load`, { include_marked: $("#inclM").checked }));
    $("#inclM").onchange = () => draw();
    bindFlow({ load: () => loadOnLaser(`/api/batches/${b.id}/load`, { include_marked: $("#inclM").checked }),
      markUrl: `/api/batches/${b.id}/mark`, needsReason: anyMarked, st, templateId: b.template.id, pens: b.template.pen_adjust || [] });
  };

  current.onAgent = drawOnChange(draw);  // not on every input change: the preview would flicker
  current.onData = run(async () => {  // only when this run changed (see viewJob)
    const nb = await api("GET", "/api/batches/" + id);
    if (left(here) || JSON.stringify(nb) === JSON.stringify(b)) return;
    b = nb; draw();
  });
  current.onAttempt = run(async (ev) => {
    if (ev.job_id !== key || !ev.finished) return;
    await new Promise((r) => setTimeout(r, 500));
    if (left(here)) return;
    const nb = await api("GET", "/api/batches/" + b.id);
    if (left(here)) return;
    b = nb;
    draw();
    const res = (ev.slots || []).map((x) => jsLabel(x.result));
    if (ev.result === "marked") {
      if (b.jobs.every((j) => ["Marked", "Cancelled"].includes(j.status))) redo = false;  // the done card
      toast(`${t("marked_ok")} ${res.length} ${t("plates")}`);
    } else toast(`${ev.result === "stopped" ? t("stopped") : t("failed")}: ${res.join(", ")}`, 8000, true);
  });
  draw();
  const otherLoaded = agent && agent.state === "Loaded" && (!agent.job || agent.job.job_id !== key
    || b.jobs.some((j) => { const sl = (agent.job.slots || []).find((x) => x.key === String(j.id)); return sl && !sameValues(sl.values, j.current_values || j.values); }));
  if (station && agent && (agent.state === "Idle" || otherLoaded) && !b.jobs.every((j) => ["Marked", "Cancelled"].includes(j.status))
      && !b.jobs.some((j) => Object.keys(j.validation).length)) {
    const other = otherLoaded && (!agent.job || agent.job.job_id !== key);
    run(() => autoLoad(`/api/batches/${b.id}/load`, { include_marked: false }, other))();
  }
}

/* ------------------------------------------------------------ orders (local database) */

const ORDER_ST = ["review", "hold", "ready", "progress", "done"];
// The order status is taken out for now: every open order is in the queue (ORDER_STATUS_ON in
// backend/service.py). true here and there brings back the selectors and the filter.
const ORDER_STATUS_ON = false;
const USER_ROLES = ["viewer", "operator", "admin"];  // as auth.ROLES

window.addEventListener("hashchange", () => { const d = $("#orderDlg"); if (d && d.open) d.close(); });

async function viewOrders() {
  const here = current;
  const info = await api("GET", "/api/source");
  if (left(here)) return;
  const main = $("#main");
  if (!info.writable) { main.innerHTML = `<div class="card"><p>${t("readOnlySource")}</p></div>`; return; }
  const [parts, tpls] = await Promise.all([api("GET", "/api/parts"), activeTemplates()]);
  if (left(here)) return;
  let listSeq = 0;  // only the newest search draws the list
  const pending = new Map();  // "ref\0column" -> {value, why}: typed, refused, not saved yet
  const tplNames = [...new Set(tpls.map((x) => x.name))].sort((a, b) => a.localeCompare(b));
  main.innerHTML = `<div class="card"><div class="row"><input id="fq" style="flex:1" placeholder="${t("search")}">
      ${ORDER_STATUS_ON ? `<select id="fStatus" aria-label="${t("orderStatus")}"><option value="">${t("allStatus")}</option>${ORDER_ST.map((s) => `<option value="${s}">${t("os." + s)}</option>`).join("")}</select>` : ""}
      <label class="row" style="gap:6px"><input type="checkbox" id="fClosed">${t("showClosed")}</label>
      <label class="btn" style="display:inline-flex;align-items:center">${t("importCsv")}<input type="file" id="csvIn" accept=".csv,text/csv" hidden></label>
      <a class="btn" style="display:inline-flex;align-items:center" href="/api/source/export">${t("exportCsv")}</a></div>
      <div id="olist" style="margin-top:12px"></div></div>`;
  // New order: a window, kept as typed while it is closed (Esc or Abbrechen) until it is saved.
  let od = $("#orderDlg");
  if (!od) { od = document.createElement("dialog"); od.id = "orderDlg"; od.className = "wide odlg"; document.body.appendChild(od); }
  od.innerHTML = `<h2>${t("newOrder")}</h2>
      <div class="row oform">
        <label>${t("orderNo")} *<input id="oNo" required autocomplete="off"></label>
        <label>${t("partOpt")}<input id="oPart" list="partList" autocomplete="off"></label>
        <datalist id="partList">${parts.map((p) => `<option value="${esc(p.part_type)}">`).join("")}</datalist>
        <label>${t("template")} *<select id="oTpl" required></select></label>
        <label>${t("laserDate")}<input id="oDate" type="date"></label>
        ${ORDER_STATUS_ON ? `<label>${t("orderStatus")}<select id="oStatus">${ORDER_ST.map((s) => `<option value="${s}" ${s === "review" ? "selected" : ""}>${t("os." + s)}</option>`).join("")}</select></label>` : ""}</div>
      <p id="oHint" class="muted small-text" style="margin:8px 0 0"></p>
      <div class="dlgscroll" style="margin-top:12px"><div id="oGrid"></div></div>
      <div class="row" style="margin-top:12px"><button id="oCol" type="button" class="small">${t("addColumn")}</button>
        <span class="spacer"></span><button id="oCancel" type="button">${t("cancel")}</button>
        <button id="oSave" type="button" class="primary">${t("save")}</button></div>`;
  // The header's "+ Neu" (on every page) opens this window here; from another page it comes here first.
  current.newOrder = () => { od.showModal(); $("#oNo").focus(); };
  $("#oCancel").onclick = () => od.close();

  // Grid columns: what the order's template and the positions' own templates read, plus columns
  // added by hand ("Spalte hinzufügen").
  let tplCols = [];
  const extraCols = [];
  const colCache = {};
  const infoOf = {};    // template -> its columns, units and which value each unit belongs to
  const choiceOf = {};  // unit column -> its units (offered as a list to pick from)
  const colsOf = async (name) => {
    if (!colCache[name]) {
      const out = await api("GET", "/api/template-columns?name=" + encodeURIComponent(name));
      infoOf[name] = out;
      colCache[name] = out.columns || [];
      Object.assign(choiceOf, out.choices || {});
    }
    return colCache[name];
  };
  const listAttr = (c) => (choiceOf[c] ? ` list="och-${cols.indexOf(c)}" placeholder="${esc(choiceOf[c][0])}"` : "");
  // Column C is a unit that a position marked with template TPL picks inside its value's field. It
  // gets a field of its own only if another of the POSITIONS reads or holds it without its value.
  const inValue = (tpl, c) => !!(((infoOf[tpl] || {}).unit_of || {})[c] || ((infoOf[tpl] || {}).unit_old || {})[c]);
  const shownCols = (all, positions) => all.filter((c) => !positions.some((p) => inValue(p.tpl, c))
    || positions.some((p) => !inValue(p.tpl, c) && ((colCache[p.tpl] || []).includes(c) || String(p.values[c] || "").trim())));
  // The unit to pick inside value column C's field, for a position with these VALUES; "" without one.
  const unitHtml = (tpl, c, values, attrs) => {
    const u = unitColOf(infoOf[tpl], c);
    return u ? unitSelHtml(infoOf[tpl].choices[u], unitStored(infoOf[tpl], u, values), attrs(u)) : "";
  };
  let cols = [];
  const tplOptsRow = (cur) => `<option value="">${t("tplOfOrder")}</option>`
    + tplNames.map((n) => `<option value="${esc(n)}" ${n === cur ? "selected" : ""}>${esc(n)}</option>`).join("");
  // The positions being typed: 001, 002, ... (one more with + under the last row).
  const nextPos = (prev) => (/^\d+$/.test(prev) ? String(Number(prev) + 1).padStart(Math.max(3, prev.length), "0") : "");
  let rows = [{ pos: "001", tpl: "", values: {} }];
  const sync = () => document.querySelectorAll("#oGrid [data-c]").forEach((i) => {
    const r = rows[Number(i.dataset.r)];
    if (!r) return;
    if (i.dataset.c === "__pos") r.pos = i.value;
    else if (i.dataset.c === "__tpl") r.tpl = i.value;
    // The default unit beside an empty value says nothing.
    else if (i.tagName === "SELECT" && !i.selectedIndex && !i.parentElement.querySelector("input").value.trim()) delete r.values[i.dataset.c];
    else r.values[i.dataset.c] = i.value;
  });
  // The template a row is marked with (its own, or the order's), and whether it reads column C:
  // columns of another template are grayed out in that row. Columns added by hand, and every column
  // while no template is known yet, stay open. What was typed for a template chosen before stays
  // with the position, also when saved: it is there again when that template is chosen again.
  const rowTpl = (r) => r.tpl || $("#oTpl").value;
  const uses = (r, c) => {
    if (extraCols.includes(c)) return true;
    const read = rowTpl(r) ? colCache[rowTpl(r)] : null;
    return !read || read.includes(c);
  };
  // One field per column, its name above it: a position's fields (Pos., Vorlage, then the values)
  // wrap into as many columns as the window is wide, in the same order in every position, so the
  // positions line up and none is scrolled sideways.
  // A value's unit is picked inside the value's field.
  const cell = (r, i, c) => {
    if (inValue(rowTpl(r), c)) return `<label class="unused"><span>${esc(c)}</span><input disabled placeholder="–"></label>`;
    return uses(r, c)
      ? `<label><span>${esc(c)}</span><span class="uval"><input data-r="${i}" data-c="${esc(c)}" value="${esc(r.values[c] || "")}"${listAttr(c)}>${
        unitHtml(rowTpl(r), c, r.values, (u) => `data-r="${i}" data-c="${esc(u)}" aria-label="${esc(u)}"`)}</span></label>`
      : `<label class="unused"><span>${esc(c)}</span><input data-r="${i}" data-c="${esc(c)}" value="${esc(r.values[c] || "")}" disabled
        placeholder="–" title="${esc(tf("colNotInTpl", { col: c, tpl: rowTpl(r) }))}"></label>`;
  };
  const grid = () => {
    sync();
    cols = [...tplCols];
    [...rows.map((r) => r.tpl).filter(Boolean).flatMap((n) => colCache[n] || []), ...extraCols]
      .forEach((c) => { if (!cols.includes(c)) cols.push(c); });
    const shown = shownCols(cols, rows.map((r) => ({ tpl: rowTpl(r), values: r.values })));
    $("#oGrid").innerHTML = `<div class="ogrid${rows.length > 1 ? " many" : ""}">
      ${rows.map((r, i) => `<div class="opos">
          <label><span>${t("pos")}</span><input data-r="${i}" data-c="__pos" value="${esc(r.pos)}"></label>
          <label><span>${t("template")}</span><select data-r="${i}" data-c="__tpl">${tplOptsRow(r.tpl)}</select></label>
          ${shown.map((c) => cell(r, i, c)).join("")}
          ${rows.length > 1 ? `<button type="button" class="small icon odelrow" data-r="${i}" title="${t("delRow")}" aria-label="${t("delRow")}">×</button>` : ""}</div>`).join("")}
      <button type="button" id="oAdd" class="small icon" title="${t("addRow")}" aria-label="${t("addRow")}">+</button></div>
      ${cols.map((c, i) => (choiceOf[c] ? `<datalist id="och-${i}">${choiceOf[c].map((u) => `<option value="${esc(u)}">`).join("")}</datalist>` : "")).join("")}`;
  };
  $("#oGrid").onclick = (e) => {
    const add = e.target.closest("#oAdd"), del = e.target.closest(".odelrow");
    if (!add && !del) return;
    sync();
    if (add) {
      const last = rows[rows.length - 1];
      rows.push({ pos: nextPos(last.pos.trim()), tpl: last.tpl, values: {} });
    } else {
      rows.splice(Number(del.dataset.r), 1);
      $("#oGrid").innerHTML = "";  // read already: grid() must not read the old fields into the shifted rows
    }
    grid();
    if (add) {  // straight on with the new row's first value
      const inp = document.querySelector(`#oGrid input[data-r="${rows.length - 1}"]:not([data-c="__pos"])`)
        || document.querySelector(`#oGrid input[data-r="${rows.length - 1}"]`);
      if (inp) inp.focus();
    }
  };
  // A position's own template: load the columns it reads, then draw the grid again.
  $("#oGrid").onchange = run(async (e) => {
    if (e.target.dataset.c !== "__tpl") return;
    if (e.target.value) await colsOf(e.target.value);
    grid();
  });
  const loadCols = run(async () => {
    const name = $("#oTpl").value;
    tplCols = name ? await colsOf(name) : [];
    if (name !== $("#oTpl").value) return;  // changed again meanwhile
    showHint();
    grid();
  });
  const showHint = () => {
    const pt = $("#oPart").value.trim(), p = parts.find((x) => x.part_type === pt);
    const hints = [];
    if (pt && !(p && p.templates.some((n) => tplNames.includes(n)))) hints.push(t("partTplHint"));
    if (!$("#oTpl").value) hints.push(t("colsAfterTpl"));
    $("#oHint").textContent = hints.join(" ");
  };
  // Templates on offer: the part's (preselected when it has only one), or all active ones.
  const fillTpl = () => {
    const pt = $("#oPart").value.trim(), p = parts.find((x) => x.part_type === pt);
    const own = p ? p.templates.filter((n) => tplNames.includes(n)) : [];
    const names = own.length ? own : tplNames;
    const was = $("#oTpl").value;
    $("#oTpl").innerHTML = `<option value="">${t("tplPick")}</option>` + names.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
    $("#oTpl").value = names.length === 1 ? names[0] : names.includes(was) ? was : "";
    if ($("#oTpl").value !== was) loadCols(); else showHint();
  };
  $("#oPart").onchange = fillTpl;
  $("#oTpl").onchange = loadCols;
  $("#oCol").onclick = run(async () => {
    const c = await ask({ title: t("addColumn"), body: t("columnName"), input: true });
    if (c && !cols.includes(c.trim())) { extraCols.push(c.trim()); grid(); }
  });
  $("#oSave").onclick = run(async () => {
    const order_no = $("#oNo").value.trim(), template_name = $("#oTpl").value;
    if (!order_no) { $("#oNo").focus(); return toast(t("needOrderNo")); }
    if (!template_name) { $("#oTpl").focus(); return toast(t("chooseTpl")); }
    sync();
    const kept = (r) => Object.entries(r.values).filter(([, v]) => String(v || "").trim());
    const positions = rows.map((r) => ({ position: r.pos.trim(),
      values: Object.fromEntries([...cols.filter((c) => uses(r, c)).map((c) => [c, ""]), ...kept(r)]),
      ...(r.tpl ? { template_name: r.tpl } : {}) }));
    const send = (replace) => api("POST", "/api/source/orders", { order_no, part_type: $("#oPart").value.trim(), template_name,
      laser_date: $("#oDate").value || null, status: ORDER_STATUS_ON ? $("#oStatus").value : undefined, positions, replace });
    try {
      await send(false);
    } catch (e) {
      // A position of that number is already there (e.g. an order number typed a second time):
      // never replaced without a question.
      const b = (e && e.data && typeof e.data === "object") ? e.data : {};
      if (b.error !== "positions_exist") throw e;
      if (!(await ask({ title: t("posExistQ"), body: tf("posExistBody", { refs: (b.refs || []).join(", ") }),
                        okLabel: t("posExistOk"), danger: true }))) return;
      await send(true);
    }
    toast(t("saved"));
    $("#oNo").value = "";
    rows = [{ pos: "001", tpl: "", values: {} }];
    $("#oGrid").innerHTML = "";
    grid();
    od.close();
    list();
  });
  $("#csvIn").onchange = run(async (e) => {
    const inp = e.target;
    if (!inp.files.length) return;
    const fd = new FormData();
    fd.append("file", inp.files[0]);
    try {
      const rep = await api("POST", "/api/source/import", fd, true);
      toast(`${t("imported")}: +${rep.created} / ~${rep.updated}` + (rep.skipped.length ? ` · ${rep.skipped.map((x) => x.line + ": " + (lang === "de" ? deMessage(String(x.reason)) : x.reason)).join("; ")}` : ""), 9000);
    } finally { inp.value = ""; }  // the same file can be picked again after fixing it
    list();
  });

  const list = run(async () => {
    const seq = ++listSeq;
    const fs = ORDER_STATUS_ON ? $("#fStatus").value : "";  // "Erledigt" orders have no open positions: show closed ones for that filter
    const all = await api("GET", `/api/source/items?q=${encodeURIComponent($("#fq").value.trim())}&closed=${$("#fClosed").checked || fs === "done"}`);
    const items = all.filter((x) => !fs || x.status === fs);
    const cut = all.more ? `<p class="muted">${tf("ordersCut", { n: all.length })}</p>` : "";  // the server cut the list
    if (left(here) || seq !== listSeq || !$("#olist")) return;
    // One block per order: head (template, laser date), then its positions with the order's own
    // columns: first what its templates read, then other values it has (greyed).
    const orders = [], byNo = {};
    items.forEach((x) => {
      if (!byNo[x.order_no]) orders.push((byNo[x.order_no] = { no: x.order_no, items: [] }));
      byNo[x.order_no].items.push(x);
    });
    // Without a template of its own an order goes by the part type, when that has just one (as in the queue).
    const partTpl = (part) => {
      const own = ((parts.find((p) => p.part_type === part) || {}).templates || []);
      return own.length === 1 && tplNames.includes(own[0]) ? own[0] : "";
    };
    const tplOf = (x) => x.item_template_name || x.template_name || partTpl(x.part_type);
    await Promise.all([...new Set(items.map(tplOf).filter(Boolean))].map((n) => colsOf(n).catch(() => [])));
    if (left(here) || seq !== listSeq || !$("#olist")) return;
    const needOf = (x) => new Set(colCache[tplOf(x)] || []);
    const orderCols = (o) => {
      const needed = [], extra = [];
      o.items.forEach((x) => (colCache[tplOf(x)] || []).forEach((c) => { if (!needed.includes(c)) needed.push(c); }));
      o.items.forEach((x) => Object.keys(x.values).forEach((c) => { if (!needed.includes(c) && !extra.includes(c)) extra.push(c); }));
      return { needed, cols: shownCols([...needed, ...extra], o.items.map((x) => ({ tpl: tplOf(x), values: x.values }))) };
    };
    // Red: empty, unless the template has a default for it; a unit that is none of the template's.
    const cellCls = (x, c) => {
      const info = infoOf[tplOf(x)] || {}, v = String(x.values[c] || "").trim(), units = (info.units || {})[c];
      if (v && units && !units.includes(v)) return "need miss";
      return needOf(x).has(c) ? (v || inValue(tplOf(x), c) || (info.defaults || []).includes(c) ? "need" : "need miss") : "unused";
    };
    const tplOpts = (cur, items) => `<option value="">${esc(((by) => (by.length === 1 ? (by[0] ? tf("byPartOpt", { tpl: by[0] }) : t("noneOpt")) : t("byPartMany")))(
      [...new Set(items.map((x) => partTpl(x.part_type)))]))}</option>` + [...new Set([...tplNames, ...(cur ? [cur] : [])])]
      .map((n) => `<option value="${esc(n)}" ${n === cur ? "selected" : ""}>${esc(n)}</option>`).join("");
    const byRef = new Map(items.map((x) => [x.ref, x]));
    // Part: a dropdown of the known parts (new parts come from the Templates screen). cur null = mixed.
    const partNames = [...new Set([...parts.map((p) => p.part_type), ...items.map((x) => x.part_type)].filter(Boolean))]
      .sort((a, b) => a.localeCompare(b));
    const partOpts = (cur) => (cur == null ? `<option value="__mixed" selected disabled>${t("partMixed")}</option>` : "")
      + `<option value="" ${cur === "" ? "selected" : ""}>${t("noPart")}</option>`
      + partNames.map((n) => `<option value="${esc(n)}" ${n === cur ? "selected" : ""}>${esc(n)}</option>`).join("");
    const pickPart = async (sel) => sel.value;
    // One status per position, in words: what is the state of this plate?
    const posStatus = (x) => {
      const link = (cls, txt) => (x.job_id ? `<a href="#/job/${x.job_id}" class="badge ${cls}" title="${t("openJob")}">${txt}</a>` : `<span class="badge ${cls}">${txt}</span>`);
      if (x.job_status === "Marked") return link("b-Marked", t("psMarked"));
      if (!x.open) return `<span class="badge ps-closed" title="${t("psClosedHint")}">${t("psClosed")}</span>`;
      if (x.job_status === "Unknown") return link("b-Unknown", t("psUnknown"));
      if (x.job_status === "Failed") return link("b-Failed", t("psFailed"));
      return `<span class="badge ps-wait" title="${t("psWaitHint")}">${t("psWait")}</span>`;
    };
    // Field widths follow the longest entry of the column (in characters), within limits.
    const chW = (texts, min, max) => Math.max(min, Math.min(max, Math.max(0, ...texts.map((s) => String(s || "").length + 2))));
    $("#olist").innerHTML = cut + (items.length ? orders.map((o) => {
      const { needed, cols } = orderCols(o);
      const w = {};
      cols.forEach((c) => (w[c] = chW([c, ...o.items.map((x) => x.values[c])], 5, 28)));
      return `<div class="oblock ohrow" data-no="${esc(o.no)}"><div class="row ohead2">
          <b class="ono">${esc(o.no)}</b>
          <label class="row inl">${t("part")} <select class="oPartIn" aria-label="${t("part")} ${esc(o.no)}">${partOpts(
            o.items.every((x) => x.part_type === o.items[0].part_type) ? o.items[0].part_type : null)}</select></label>
          <label class="row inl">${t("template")} <select class="oTplSel" aria-label="${t("template")} ${esc(o.no)}">${tplOpts(o.items[0].template_name, o.items)}</select></label>
          <label class="row inl">${t("laserDate")} <input type="date" class="oDateIn" value="${esc(o.items[0].laser_date || "")}" aria-label="${t("laserDate")} ${esc(o.no)}"></label>
          ${ORDER_STATUS_ON ? `<label class="row inl" title="${esc(t("osHint"))}">${t("orderStatus")} <select class="oStatusSel os-${esc(o.items[0].status)}" aria-label="${t("orderStatus")} ${esc(o.no)}">${ORDER_ST.map((s) =>
            `<option value="${s}" ${s === o.items[0].status ? "selected" : ""}>${t("os." + s)}</option>`).join("")}</select></label>` : ""}
          <span class="spacer"></span><button class="small icon omenu" title="${t("more")}" aria-label="${t("more")} ${esc(o.no)}">⋯</button></div>
        <div class="otable"><table class="olist"><tr><th>${t("pos")}</th><th>${t("part")}</th><th>${t("template")}</th>
          ${cols.map((c) => `<th class="${needed.includes(c) ? "" : "unused"}">${esc(c)}</th>`).join("")}<th>${t("status")}</th><th></th></tr>
        ${o.items.map((x) => {
          const locked = x.job_status === "Marked";
          return `<tr data-ref="${esc(x.ref)}"><td><b>${esc(x.position)}</b></td>
          <td><select class="iPartIn" data-ref="${esc(x.ref)}" ${locked ? "disabled" : ""} aria-label="${t("part")} ${esc(x.ref)}">${partOpts(x.part_type)}</select></td>
          <td><select class="iTplSel" data-ref="${esc(x.ref)}" ${locked ? "disabled" : ""} aria-label="${t("template")} ${esc(x.ref)}">${tplOptsRow(x.item_template_name || "")}</select></td>
          ${cols.map((c) => (inValue(tplOf(x), c) ? "<td></td>" : `<td><span class="uval"><input class="ival ${cellCls(x, c)}" data-ref="${esc(x.ref)}" data-col="${esc(c)}" value="${esc(x.values[c] || "")}" ${locked ? "disabled" : ""} style="width:calc(${w[c]}ch + 36px)" aria-label="${esc(x.ref)} ${esc(c)}">${
            unitHtml(tplOf(x), c, x.values, (u) => `class="ival need" data-ref="${esc(x.ref)}" data-col="${esc(u)}" ${locked ? "disabled" : ""} aria-label="${esc(x.ref)} ${esc(u)}"`)}</span></td>`)).join("")}
          <td class="ostat">${posStatus(x)}</td>
          <td class="oact"><button class="small icon pmenu" data-ref="${esc(x.ref)}" title="${t("more")}" aria-label="${t("more")} ${esc(x.ref)}">⋯</button></td></tr>`;
        }).join("")}</table></div></div>`;
    }).join("") : `<p class="muted">${t("noRecords")}</p>`);
    // A position's part (known parts offered; a new name may be typed).
    document.querySelectorAll("#olist .iPartIn").forEach((inp) => (inp.onchange = run(async () => {
      const x = byRef.get(inp.dataset.ref), part = await pickPart(inp);
      if (part === undefined) { inp.value = x.part_type; return; }
      try {
        await api("PATCH", "/api/source/items/values", { ref: x.ref, part_type: part });  // the part only
      } catch (e) {
        inp.value = x.part_type;
        throw e;
      }
      toast(t("saved"));
      await list();  // a new part joins the dropdowns; the order's part may now be mixed
    })));
    // Values are edited in place: saved when the field is left, logged like every change.
    // A value refused (e.g. the position is being marked) stays typed in, marked unsaved, and is
    // sent again when the laser has finished or Enter is pressed: nothing typed is lost.
    // A unit field shows the default (its first choice) for a unit not stored.
    const show = (inp, v) => { inp.value = v || ""; if (inp.tagName === "SELECT" && inp.selectedIndex < 0) inp.selectedIndex = 0; };
    document.querySelectorAll("#olist .ival").forEach((inp) => {
      const p = pending.get(inp.dataset.ref + "\u0000" + inp.dataset.col);
      if (p !== undefined) { inp.value = p.value; inp.classList.add("unsaved"); inp.title = p.why; }
    });
    document.querySelectorAll("#olist .ival").forEach((inp) => (inp.onkeydown = (e) => {
      if (e.key === "Enter" && inp.classList.contains("unsaved")) inp.onchange();
    }));
    document.querySelectorAll("#olist .ival").forEach((inp) => (inp.onchange = run(async () => {
      const x = byRef.get(inp.dataset.ref);
      const key = inp.dataset.ref + "\u0000" + inp.dataset.col;
      let out;
      try {
        // Only this field (and the unit shown beside it): what others changed meanwhile in the same
        // position stays.
        const sel = inp.value.trim() ? unitTyped(inp) : null;
        out = await api("PATCH", "/api/source/items/values", { ref: x.ref, values: { [inp.dataset.col]: inp.value,
          ...(sel && sel.value !== x.values[sel.dataset.col] ? { [sel.dataset.col]: sel.value } : {}) } });
      } catch (e) {
        // Only while the position is being marked: afterwards it is sent again. Any other refusal
        // (e.g. marked meanwhile: its values are fixed now) puts the stored value back.
        if (e.status === 409 && /is being marked right now/.test((e.data && e.data.error) || "")) {
          e.message += " " + t("cellKept");
          pending.set(key, { value: inp.value, why: e.message });
          inp.classList.add("unsaved");
          inp.title = e.message;
        } else {
          show(inp, x.values[inp.dataset.col]);
          pending.delete(key);
          inp.classList.remove("unsaved");
          inp.removeAttribute("title");
        }
        throw e;
      }
      pending.delete(key);
      inp.classList.remove("unsaved");
      inp.removeAttribute("title");
      x.values = out.values;
      inp.closest("tr").querySelectorAll(".ival").forEach((i) => { if (i !== inp && document.activeElement !== i) show(i, x.values[i.dataset.col]); });
      inp.closest("tr").querySelectorAll(".ival").forEach((i) => (i.className = "ival " + cellCls(x, i.dataset.col)));
      toast(t("saved"));
    })));
    document.querySelectorAll("#olist .ohrow").forEach((tr) => {
      const no = tr.dataset.no;
      const put = run(async (body) => { await api("PUT", `/api/orders/${encodeURIComponent(no)}/plan`, body); toast(t("saved")); });
      // Another template means other columns: draw the list again.
      tr.querySelector(".oTplSel").onchange = run(async (e) => { await put({ template_name: e.target.value || null }); await list(); });
      if (ORDER_STATUS_ON) tr.querySelector(".oStatusSel").onchange = run(async (e) => { await put({ status: e.target.value }); await list(); });
      // The order's part: set on all its positions that are not marked yet.
      tr.querySelector(".oPartIn").onchange = run(async (e) => {
        const part = await pickPart(e.target);
        if (part !== undefined) await put({ part_type: part });
        await list();
      });
      tr.querySelector(".oDateIn").onchange = (e) => put({ laser_date: e.target.value || null });
      // ⋯ menu of the order; "Änderungen" opens the order's change log in a window.
      tr.querySelector(".omenu").onclick = run(async () => {
        const v = await ask({ title: no, choices: [{ value: "changes", label: t("changes"), cls: "primary" }] });
        if (v === "changes") showChanges(no, await orderChanges(no));
      });
    });
    // A position's own template ("wie Auftrag" = the order's).
    document.querySelectorAll("#olist .iTplSel").forEach((s) => (s.onchange = run(async () => {
      const out = await api("PUT", "/api/source/items/template", { ref: s.dataset.ref, template_name: s.value || null });
      if (out.missing && out.missing.length) toast(tf("missingCols", { cols: out.missing.join(", ") }), 8000);
      else toast(t("saved"));
      await list();  // its columns may change
    })));
    // ⋯ of a position: set aside as done / open again, duplicate, delete (admin, not marked).
    document.querySelectorAll("#olist .pmenu").forEach((bt) => (bt.onclick = run(async () => {
      const x = byRef.get(bt.dataset.ref), ref = x.ref;
      const choices = [x.open ? { value: "close", label: t("closeHint") } : { value: "reopen", label: t("reopenHint") },
        { value: "dup", label: t("duplicate") }];
      if (isAdmin() && x.job_status !== "Marked") choices.push({ value: "del", label: t("del"), cls: "danger" });
      const v = await ask({ title: ref, choices });
      if (v === "close" || v === "reopen") {
        // Closing takes the position out of the queue: asked first. Opening again is harmless.
        if (v === "close" && !(await ask({ title: tf("closeQ", { ref }), body: t("closeBody"), okLabel: t("close") }))) return;
        await api("POST", `/api/source/items/open?ref=${encodeURIComponent(ref)}&open=${v === "reopen"}`);
      } else if (v === "dup") {
        const out = await api("POST", "/api/source/items/duplicate?ref=" + encodeURIComponent(ref));
        toast(tf("duplicated", { pos: out.position }));
      } else if (v === "del") {
        if (!(await ask({ title: tf("delQ", { ref }), body: t("delBody"), okLabel: t("del"), danger: true }))) return;
        await api("DELETE", "/api/source/items?ref=" + encodeURIComponent(ref));
      } else return;
      list();
    })));
  });
  let timer;
  $("#fq").oninput = () => { clearTimeout(timer); timer = setTimeout(list, 300); };
  $("#fClosed").onchange = list;
  if (ORDER_STATUS_ON) $("#fStatus").onchange = list;
  current.onData = list;  // someone else changed something: show it
  // Also what is typed in the new-order window while it is closed (Esc) or open: leaving the page
  // or changing the language would draw the page, and the window with it, again.
  const orderTyped = () => {
    if (!document.body.contains(od)) return false;
    sync();
    return !!$("#oNo").value.trim() || rows.length > 1
      || rows.some((r) => Object.keys(r.values).some((k) => String(r.values[k] || "").trim()));
  };
  here.unsaved = () => !left(here) && (pending.size > 0 || orderTyped());
  // The laser finished: the values kept while it marked are sent again.
  let lastState = agent ? agent.state : null;
  here.onAgent = (a) => {
    const was = lastState;
    lastState = a ? a.state : null;
    if (left(here) || !pending.size || was !== "Marking" || lastState === "Marking") return;
    document.querySelectorAll("#olist .ival.unsaved").forEach((inp) => inp.onchange());
  };
  fillTpl();
  grid();
  if (wantNewOrder) { wantNewOrder = false; here.newOrder(); }  // "+ Neu" pressed on another page
  await list();
}

async function viewManual() {
  const here = current;
  const data = await api("GET", "/api/templates");
  if (left(here)) return;
  const active = data.templates.filter((x) => x.active);
  const main = $("#main");
  main.innerHTML = `<p><a class="back" href="#/queue">← ${t("nav.queue")}</a></p><div class="card"><h1>${t("manual")}</h1>
    ${active.length ? "" : `<p class="err">${t("noActiveTpl")}</p>`}
    <div class="row oform"><label>${t("template")}<select id="tpl">${active.map((x) => `<option value="${x.id}">${esc(x.name)} v${x.version}</option>`).join("")}</select></label>
      <label>${t("orderOpt")}<input id="ord"></label></div><div id="flds" class="mfields"></div>
    <button class="primary" id="mk" style="margin-top:12px">${t("create_job")}</button></div>`;
  const unitsOf = (f) => String(f.units || "").split(",").map((u) => u.trim()).filter(Boolean);
  const drawFields = () => {
    const tpl = active.find((x) => String(x.id) === $("#tpl").value);
    // A source like "=Made in Germany" reads nothing from an order: its text is there to begin with.
    const fixed = (f) => (/^=[^{}@]+$/.test(f.source_column) ? f.source_column.slice(1) : "");
    const hint = (f) => (f.default_value ? tf("emptyGives", { v: f.default_value }) : f.example ? tf("eg", { v: f.example }) : "");
    $("#flds").innerHTML = tpl ? tpl.fields.filter((f) => f.source_column).map((f) => `<label><span>${esc(f.object_name)}${f.required && !f.default_value ? " *" : ""}</span>
      <span class="uval"><input data-f="${esc(f.object_name)}" maxlength="${f.max_length || ""}" value="${esc(fixed(f))}" placeholder="${esc(hint(f))}">${
        unitsOf(f).length ? unitSelHtml(unitsOf(f), "", `data-fu="${esc(f.object_name)}" aria-label="${esc(f.object_name)}"`) : ""}</span></label>`).join("") : "";
  };
  $("#tpl").onchange = drawFields;
  drawFields();
  $("#mk").onclick = run(async () => {
    const values = {}, units = {};
    document.querySelectorAll("[data-fu]").forEach((s) => (units[s.dataset.fu] = s.value));
    document.querySelectorAll("[data-f]").forEach((i) => {
      const v = i.value.trim(), u = v && unitTyped(i);
      values[i.dataset.f] = u && !v.endsWith(u.value) ? `${v} ${u.value}` : i.value;
    });
    const job = await api("POST", "/api/jobs/manual", { template_id: Number($("#tpl").value), values, units, order_no: $("#ord").value });
    location.hash = "#/job/" + job.id;
  });
}

/* ------------------------------------------------------------ job */

let jobChangesOpen = false;  // the order's change log on the job page: folded, and kept as the user left it
document.addEventListener("toggle", (e) => { if (e.target.id === "jobChanges") jobChangesOpen = e.target.open; }, true);
async function viewJob(id) {
  const here = current;  // before the first await: the page this call draws
  let job = await api("GET", "/api/jobs/" + id);
  if (left(here)) return;
  const main = $("#main");
  const station = stationOp();
  let redSeen = false;
  let redo = false;  // Nachmarkieren pressed: the steps again instead of the done card
  let changes = null;  // the order's change-log rows, loaded after the first draw

  const draw = () => {
    const loadedHere = agent && agent.job && agent.job.job_id === String(job.id);
    const st = agent ? agent.state : null;
    if (loadedHere && st === "Preview") redSeen = true;
    const busy = st === "Marking";
    const valErrors = Object.entries(job.validation || {});
    const cancel = isOperator() && ["Open", "Failed"].includes(job.status) ? `<button id="bCancel" class="small">${t("cancelJob")}</button>` : "";
    const done = station && job.status === "Marked" && !loadedHere && !redo;
    const flow = done ? doneHtml({ title: t("doneMarked"), last: job.attempts.find((a) => a.result === "marked"),
      photo: job.attempts.find((a) => a.result === "marked"),
      next: job.next_ref ? `<button id="bNext" class="primary big">${t("nextPos")} →</button>` : "" })
    : station ? flowHtml({
      loadedHere, st, redSeen,
      markOk: loadedHere && ["Loaded", "Preview"].includes(st) && job.status !== "Unknown",
      markLabel: job.already_marked ? t("remark") : t("mark"),
      loadDisabled: busy || valErrors.length || ["Unknown", "Cancelled"].includes(job.status),
      after: cancel,
      alignOk: !!(agent && agent.layout_supported),
      pensOk: !!(agent && agent.pen_adjust && (job.template.pen_adjust || []).length),
      oneObjOk: job.status !== "Unknown",
    }) : `<div class="card"><p>${t("notStation")}</p>${cancel}</div>`;
    const stale = loadedHere && job.current_values && !sameValues(agent.job.values, job.current_values);
    // What the laser holds, or what loading would take: not the values stored when the page opened.
    const shown = loadedHere ? agent.job.values : job.current_values || job.values;
    main.innerHTML = `${laserBanner()}${station ? staleHtml(stale) : ""}
      ${job.status === "Unknown" ? `<div class="warn">${t("unknown")}<div class="row">
        <button id="resM">${t("wasMarked")}</button><button id="resF">${t("wasNotMarked")}</button></div></div>` : ""}
      ${job.already_marked && !done ? `<div class="warn">${t("alreadyMarked")}</div>` : ""}
      ${agent && agent.stop_supported === false ? `<div class="warn bad">${t("noStop")}</div>` : ""}
      <div class="work"><div>
        <div class="card"><div class="jobhead"><h1>${esc(job.order_no || "#" + job.id)}${job.position ? " / " + esc(job.position) : ""}</h1>${chip(job.status)}</div>
          <p class="muted">${t("template")}: ${esc(job.template.name)} v${job.template.version}${job.manual ? ", " + t("manual") : ""}</p>
          <img class="preview" src="/api/jobs/${job.id}/preview?ts=${loadedHere ? previewTs(agent) : valuesTs(shown)}" alt="${t("preview")}">
          <table class="values">${job.fields.filter((f) => f.source_column).map((f) => `<tr><th>${esc(f.object_name)}</th><td><span class="val">${esc(shown[f.object_name])}</span>
            ${(job.validation[f.object_name] || []).map((e) => `<div class="err">${esc(e)}</div>`).join("")}</td></tr>`).join("")}</table>
        </div>
        <div id="camSlot"></div>
        <div class="card"><h2>${t("attempts")}</h2><div id="attempts">${attemptsTable(job.attempts)}</div></div>
        ${job.order_no && !job.manual ? `<details id="jobChanges" class="card more" ${jobChangesOpen ? "open" : ""}><summary><h2>${t("orderChanges")} ${esc(job.order_no)}</h2></summary>
          ${changes == null ? `<p class="muted">…</p>` : changesTable(changes)}</details>` : ""}
      </div>${flow}</div>`;

    placeCamDock();
    photoWait(job.attempts.find(photoPending), here, async () => {
      const now = (await api("GET", "/api/jobs/" + job.id)).attempts;   // job stays: other changes are drawn by onData
      const tab = $("#attempts");
      if (tab && !left(here)) tab.innerHTML = attemptsTable(now);
      return now.find(photoPending) || now.find((a) => a.result === "marked");
    });
    if ($("#bReload")) $("#bReload").onclick = run(() => loadOnLaser(`/api/jobs/${job.id}/load`));
    if (done) {
      if ($("#bNext")) { $("#bNext").onclick = run(() => openRef(job.next_ref)); $("#bNext").focus(); }
      $("#bRedo").onclick = run(async () => { redo = true; draw(); await loadOnLaser(`/api/jobs/${job.id}/load`); });
    } else if (station) {
      bindFlow({ load: () => loadOnLaser(`/api/jobs/${job.id}/load`), markUrl: `/api/jobs/${job.id}/mark`,
        needsReason: job.already_marked, st, templateId: job.template.id, pens: job.template.pen_adjust || [] });
    }
    // Each of these is on record at once and cannot be taken back here: asked first.
    if ($("#bCancel")) $("#bCancel").onclick = run(async () => {
      if (!(await ask({ title: t("cancelQ"), body: t("cancelBody"), okLabel: t("cancelJob"), danger: true, cancelLabel: t("keepJob") }))) return;
      job = await api("POST", `/api/jobs/${job.id}/cancel`); draw();
    });
    const resolve = (result) => run(async () => {
      const marked = result === "marked";
      if (!(await ask({ title: marked ? t("wasMarked") + "?" : t("wasNotMarked") + "?", body: t("resolveBody"),
        okLabel: marked ? t("wasMarked") : t("wasNotMarked") }))) return;
      job = await api("POST", `/api/jobs/${job.id}/resolve`, { result }); draw();
    });
    if ($("#resM")) { $("#resM").onclick = resolve("marked"); $("#resF").onclick = resolve("failed"); }
  };

  current.onAgent = drawOnChange(draw);  // not on every input change: the preview would flicker
  // Only when this job changed (or its position's values): other changes elsewhere must not
  // redraw the station's page under the operator's finger.
  current.onData = run(async () => {
    const nj = await api("GET", "/api/jobs/" + id);
    if (left(here) || JSON.stringify(nj) === JSON.stringify(job)) return;
    job = nj; draw();
  });
  current.onAttempt = run(async (ev) => {
    if (ev.job_id !== String(job.id) || !ev.finished) return;
    // The back-end logs the result before acking; give it a moment, then reload.
    await new Promise((r) => setTimeout(r, 400));
    if (left(here)) return;
    const nj = await api("GET", "/api/jobs/" + job.id);
    if (left(here)) return;
    job = nj;
    draw();
    if (ev.result === "marked" && ev.entity) {
      // One object only: the plate is not done, the job stays loaded for the rest.
      toast(tf("markedOneOk", { obj: ev.entity }));
    } else if (ev.result === "marked") {
      redo = false;  // the done card, once the laser is unloaded (the next state event draws it)
      toast(t("marked_ok"));
    } else toast(ev.result === "stopped" ? t("stopped") : t("failed") + ": " + shownMessage(ev.error_message || ""), 8000, true);
  });
  draw();
  if (job.order_no && !job.manual) {
    orderChanges(job.order_no).then((rows) => { changes = rows; if (current === here) draw(); }).catch(() => {
      changes = []; if (current === here) draw();
    });
  }
  // On the station, load the job at once so the preview shows; also when this job is on the laser
  // with values the order no longer has (changed in the office after it was loaded).
  const otherLoaded = agent && agent.state === "Loaded" && (!agent.job || agent.job.job_id !== String(job.id)
    || !sameValues(agent.job.values, job.current_values || job.values));
  if (station && agent && (agent.state === "Idle" || otherLoaded) && !Object.keys(job.validation).length
      && ["Open", "Failed"].includes(job.status)) {  // a marked job only by Nachmarkieren
    const other = otherLoaded && (!agent.job || agent.job.job_id !== String(job.id));
    run(() => autoLoad(`/api/jobs/${job.id}/load`, undefined, other))();
  }
}

// The values on the laser and the job's: the same strings, field by field.
function sameValues(a, b) {
  a = a || {}; b = b || {};
  return [...new Set([...Object.keys(a), ...Object.keys(b)])].every((k) => String(a[k] ?? "") === String(b[k] ?? ""));
}

function attemptsTable(rows) {
  if (!rows.length) return `<p class="muted">${t("notMarkedYet")}</p>`;
  return `<div class="scrollx"><table><thead><tr><th>${t("time")}</th><th>${t("order")}</th><th>${t("operator")}</th><th>${t("result")}</th><th>${t("values")}</th><th>${t("duration")}</th><th>${t("note")}</th></tr></thead><tbody>
    ${rows.map((a) => `<tr><td>${fmtTime(a.started_at)}</td><td>${esc(a.order_no || "")} ${esc(a.position || "")}</td><td>${esc(a.operator)}</td>
      <td>${!a.result ? `<span class="badge b-Unknown">${t("open")}</span>`
        : a.result === "failed" && /^not fired/.test(a.note || "") ? `<span class="badge b-Open">${esc(jsLabel("not_fired"))}</span>`  // the laser never reached it
        : chip(a.result)} ${photoBtn(a)}</td>
      <td><span class="val">${esc(Object.values(a.values_marked).join(" | "))}</span></td><td>${a.duration_ms != null ? (a.duration_ms / 1000).toFixed(1) + " s" : ""}</td>
      <td>${esc([a.remark_reason, noteShown(a.note), noteShown(a.agent_error)].filter(Boolean).join("; "))}</td></tr>`).join("")}</tbody></table></div>`;
}

/* ------------------------------------------------------------ change log */

const shortVal = (v) => { const s = v == null ? "" : String(v); return s.length > 160 ? s.slice(0, 157) + "…" : s; };
// Lists and value sets are stored as JSON: shown as words ("V26-1/10, V26-1/20", "DN: 50 · PN: 40").
function plainVal(v) {
  if (typeof v === "string" && /^[[{]|^(true|false)$/.test(v)) { try { v = JSON.parse(v); } catch (e) { return v; } }
  if (v === true || v === false) return t(v ? "yes" : "no");
  if (Array.isArray(v)) return v.map(plainVal).join(", ");
  if (v && typeof v === "object") return Object.entries(v).filter(([, x]) => x != null && x !== "").map(([k, x]) => `${label("fld.", k)}: ${plainVal(x)}`).join(" · ");
  return v == null ? "" : String(v);
}
function changesTable(rows) {
  // Without the order status its automatic changes (Bereit → In Arbeit → Erledigt) are only noise.
  if (!ORDER_STATUS_ON) rows = rows.filter((c) => !(c.area === "order" && c.field === "status"));
  if (!rows.length) return `<p class="muted">${t("noChanges")}</p>`;
  return `<div class="scrollx"><table class="changes"><thead><tr><th>${t("time")}</th><th>${t("user")}</th><th>${t("area")}</th><th>${t("subject")}</th><th>${t("field")}</th><th>${t("oldNew")}</th><th>${t("note")}</th></tr></thead><tbody>
    ${rows.map((c) => {
      const v = (x) => (x == null ? "—" : esc(shortVal(c.field === "status" ? label("os.", x) : plainVal(x))));  // status in words
      return `<tr><td class="nowrap">${fmtTime(c.ts)}</td><td>${esc(c.username)}</td><td>${esc(label("area.", c.area))}</td><td>${esc(c.subject)}</td><td>${esc(label("fld.", c.field))}</td>
      <td class="chval">${c.old_value == null ? "" : `<span class="oldv" title="${esc(plainVal(c.old_value))}">${v(c.old_value)}</span> → `}<span class="val" title="${esc(plainVal(c.new_value))}">${v(c.new_value)}</span></td>
      <td>${esc(c.note)}</td></tr>`;
    }).join("")}</tbody></table></div>`;
}
// The change log of one order in a window.
function showChanges(no, rows) {
  const d = $("#dlg");
  d.innerHTML = `<form method="dialog" class="wide"><h2>${esc(t("changes"))} · ${esc(no)}</h2>
    <div class="dlgscroll">${changesTable(rows)}</div>
    <div class="row"><span class="spacer"></span><button value="ok" class="primary">${t("dlgClose")}</button></div></form>`;
  d.classList.add("wide");
  d.onclose = () => d.classList.remove("wide");
  d.returnValue = "";
  d.showModal();
}

// The changes of one order: subject is the order number or starts with it ("V26-1234/001"), not a longer number.
async function orderChanges(no) {
  const rows = await api("GET", "/api/changes?subject=" + encodeURIComponent(no));
  return rows.filter((r) => { const s = String(r.subject || ""); return s.startsWith(no) && !/[A-Za-z0-9]/.test(s.charAt(no.length)); });
}

/* ------------------------------------------------------------ history: markings | changes */

const historyTabs = (cur) => `<div class="tabs" role="tablist">
    <a role="tab" href="#/history" class="${cur === "marks" ? "cur" : ""}" aria-selected="${cur === "marks"}">${t("tabMarks")}</a>
    <a role="tab" href="#/history/changes" class="${cur === "changes" ? "cur" : ""}" aria-selected="${cur === "changes"}">${t("tabChanges")}</a></div>`;

async function viewHistory(tab) {
  if (tab === "changes") return viewChanges();
  const main = $("#main");
  main.innerHTML = `${historyTabs("marks")}<div class="card"><form id="hf" class="row">
      <label>${t("from")} <input type="date" name="date_from"></label><label>${t("to")} <input type="date" name="date_to"></label>
      <input name="order" placeholder="${t("order")}"><input name="operator" placeholder="${t("operator")}">
      <select name="result"><option value="">${t("result")}: ${t("any")}</option>${["marked", "failed", "stopped"].map((r) => `<option value="${r}">${esc(jsLabel(r))}</option>`).join("")}<option value="open">${t("open")}</option></select>
      <button class="primary">${t("filter")}</button><a class="btn" id="csv" style="display:inline-flex;align-items:center">${t("csv")}</a></form></div>
    <div class="card" id="hres"></div>`;
  const query = () => new URLSearchParams([...new FormData($("#hf")).entries()].filter(([, v]) => v)).toString();
  let seq = 0;
  const load = run(async () => {
    const my = ++seq, qs = query();
    const rows = await api("GET", "/api/history?" + qs);
    if (!$("#hres") || my !== seq) return;  // only the newest answer: an older search may arrive last
    $("#hres").innerHTML = !rows.length ? `<p class="muted">${t("noHistory")}</p>`
      : (rows.more ? `<p class="muted">${tf("historyCut", { n: rows.length })}</p>` : "") + attemptsTable(rows);
    $("#csv").href = "/api/history?format=csv&" + qs;
  });
  $("#hf").onsubmit = (e) => { e.preventDefault(); load(); };
  await load();
}

async function viewChanges() {
  const main = $("#main");
  main.innerHTML = `${historyTabs("changes")}<div class="card"><form id="cf" class="row">
      <label>${t("from")} <input type="date" name="from"></label><label>${t("to")} <input type="date" name="to"></label>
      <input name="user" placeholder="${t("user")}" aria-label="${t("user")}"><input name="subject" placeholder="${t("order")}" aria-label="${t("order")}">
      <button class="primary">${t("filter")}</button><a class="btn" id="csv" style="display:inline-flex;align-items:center">${t("csv")}</a></form></div>
    <div class="card" id="cres"></div>`;
  // The dates are local days (YYYY-MM-DD); the server takes the whole "to" day, also on the days the
  // clocks change (a day is then 23 or 25 hours long).
  const query = () => {
    const f = new FormData($("#cf")), p = new URLSearchParams();
    if (f.get("from")) p.set("date_from", String(f.get("from")));
    if (f.get("to")) p.set("date_to", String(f.get("to")));
    ["user", "subject"].forEach((k) => { const v = String(f.get(k) || "").trim(); if (v) p.set(k, v); });
    return p.toString();
  };
  let seq = 0;
  const load = run(async () => {
    const my = ++seq;
    const rows = await api("GET", "/api/changes?" + query());
    if (!$("#cres") || my !== seq) return;  // only the newest answer
    $("#cres").innerHTML = changesTable(rows);
    $("#csv").href = "/api/changes.csv?" + query();
  });
  $("#cf").onsubmit = (e) => { e.preventDefault(); load(); };
  await load();
}

/* ------------------------------------------------------------ templates: overview */

// [badge class, text] for a template version.
function tplState(tp) {
  if (tp.active) return ["Marked", t("tplStateActive")];
  if (!tp.fields_read) return tp.read_error ? ["Failed", t("fileUnreadable")] : ["Unknown", t("fieldsPending")];
  const n = Object.keys(tp.problems || {}).length;
  return n ? ["Failed", tf("tplStateOpen", { n })] : ["Open", t("tplStateReady")];
}
const stateChip = (tp) => { const [c, l] = tplState(tp); return `<span class="badge b-${c}">${esc(l)}</span>`; };

async function uploadTemplate(form) {
  const out = await api("POST", "/api/templates", form, true);
  const r = out.import_report;
  if (r) toast(`${t("imported")}: ${r.from}, ${out.name} v${out.version}`
    + (r.objects_not_in_package.length ? `; ${r.objects_not_in_package.join(", ")}: ${t("notInPackage")}` : "")
    + (r.package_fields_not_in_ezd.length ? `; ${r.package_fields_not_in_ezd.join(", ")}: ${t("notInEzd")}` : "")
    + (r.fields_pending ? `; ${t("pkgFieldsLater")}` : "")
    + ((r.variables_created || []).length ? `; ${tf("varsCreated", { names: r.variables_created.map((n) => "@" + n).join(", ") })}` : "")
    + ((r.variables_differ || []).length ? `; ${tf("varsDiffer", { names: r.variables_differ.map((n) => "@" + n).join(", ") })}` : ""), 9000);
  if (out.renamed && out.renamed.length) toast(tf("renamedToast", { names: out.renamed.join(", ") }), 9000);
  location.hash = "#/templates/" + out.id;
}

/* ------------------------------------------------------------ variables shared by all templates */

Object.assign(T.de, {
  varTitle: "Variablen", varHint: "Ein Name mit Einheit und Standardwert für alle Vorlagen. Die Position gibt den Wert unter diesem Namen; in einer Vorlage @Name als Quelle eines Felds eintragen. Eine Änderung hier gilt sofort in allen Vorlagen, die sie nutzen.",
  varUsed: "Verwendet in", varNone: "Noch keine Variablen.", varNameRule: "Ein Buchstabe, dann Buchstaben, Ziffern oder _",
  varSaved: "Variable @{name} gespeichert", varCreated: "Variable @{name} angelegt", varDel: "Löschen",
  varDelQ: "Variable @{name} löschen?", varDelBody: "Geht nur, wenn keine aktive oder neueste Vorlagenversion sie nutzt.",
  varIs: "Variable @{name}: {what}", varMissing: "Die Variable @{name} gibt es nicht.",
  toVar: "→ Variable", toVarHint: "Diese Quellspalte mit Einheit und Standardwert als Variable für alle Vorlagen speichern",
  toVarDone: "Variable @{name} angelegt. Speichern verknüpft das Feld.", toVarThere: "Die Variable @{name} gibt es schon, ihre Einheit und ihr Standardwert gelten. Speichern verknüpft das Feld.",
  varPlain: "ohne Einheit",
  varsCreated: "Variablen angelegt: {names}", varsDiffer: "Diese Variablen gibt es hier schon mit anderen Werten, die hiesigen gelten: {names}",
  "area.variable": "Variable",
});
Object.assign(T.en, {
  varTitle: "Variables", varHint: "A name with its units and default value, for all templates. A position gives the value under this name; enter @name as a template field's source. A change here applies at once to every template using it.",
  varUsed: "Used in", varNone: "No variables yet.", varNameRule: "A letter, then letters, digits or _",
  varSaved: "Variable @{name} saved", varCreated: "Variable @{name} created", varDel: "Delete",
  varDelQ: "Delete variable @{name}?", varDelBody: "Only possible while no active or newest template version uses it.",
  varIs: "Variable @{name}: {what}", varMissing: "There is no variable @{name}.",
  toVar: "→ Variable", toVarHint: "Save this source column with its units and default value as a variable for all templates",
  toVarDone: "Variable @{name} created. Save links the field.", toVarThere: "Variable @{name} exists already; its units and default value apply. Save links the field.",
  varPlain: "no units",
  varsCreated: "Variables created: {names}", varsDiffer: "These variables exist here with other values, the local ones apply: {names}",
  "area.variable": "Variable",
});

// "@druck" as a field's source: filled from the position's value druck, with that variable's units and default.
const varRef = (src) => { const m = /^@\s*(\S+)/.exec(String(src || "").trim()); return m ? m[1] : null; };
const varFind = (vars, name) => (vars || []).find((v) => v.name.toLowerCase() === String(name).toLowerCase());
const fieldSrc = (f) => (f.var_name ? "@" + f.var_name : f.source_column || "");
const varWhat = (v) => [v.units || t("varPlain"), v.default_value ? `${t("defVal")} ${v.default_value}` : ""].filter(Boolean).join(" · ");
const VAR_NAME = /^[A-Za-z][A-Za-z0-9_]{0,39}$/;
const varOptions = (vars) => (vars || []).map((v) => `<option value="@${esc(v.name)}" label="${esc(varWhat(v))}">`).join("");
// A field row's own default value and units, or (linked to a variable) what the variable gives instead.
function showVarLink(box, vars, src) {
  const name = varRef(src), v = name ? varFind(vars, name) : null;
  box.querySelectorAll(".ownopt").forEach((x) => (x.hidden = !!name));
  const note = box.querySelector(".varNote");
  if (note) {
    note.hidden = !name;
    note.classList.toggle("err", !!name && !v);
    note.textContent = !name ? "" : v ? tf("varIs", { name: v.name, what: varWhat(v) }) : tf("varMissing", { name });
  }
  // Only a plain column can become a variable: its name stays what the position gives.
  const to = box.querySelector(".toVar");
  if (to) to.hidden = !!name || !VAR_NAME.test(String(src || "").trim());
}

function varsCard(vars, columns) {
  const used = (v) => {
    const by = {};
    v.used_by.forEach((u) => (by[u.template] = by[u.template] || []).push(u));
    const names = Object.keys(by);
    return names.length ? names.map((n) => `${esc(n)}${by[n].some((u) => u.active) ? ` <span class="muted small-text">(${t("active")})</span>` : ""}`).join(", ")
      : `<span class="muted">—</span>`;
  };
  const inputs = (v) => `    <td><input name="default_value" list="defSugg" value="${esc(v.default_value || "")}" placeholder="—" title="${esc(t("defValHint"))}" aria-label="${t("defVal")}"></td>
    <td><input name="units" value="${esc(v.units || "")}" placeholder="${esc(t("unitsPh"))}" title="${esc(t("unitsHint"))}" aria-label="${t("unitsLbl")}"></td>`;
  return `<details class="card more" id="varCard"${localStorage.getItem("varsOpen") === "1" ? " open" : ""}>
    <summary><h2>${t("varTitle")}${vars.length ? ` <span class="muted">(${vars.length})</span>` : ""}</h2></summary>
    <p class="muted small-text">${esc(t("varHint"))}</p>
    <table class="fields vars"><thead><tr><th>${t("name")}</th><th>${t("defVal")}</th><th>${t("unitsLbl")}</th><th>${t("varUsed")}</th><th></th></tr></thead><tbody>
      ${vars.map((v) => `<tr data-var="${esc(v.name)}"><td><b>@${esc(v.name)}</b></td>${inputs(v)}<td>${used(v)}</td>
        <td style="white-space:nowrap"><button type="button" class="small vSave" disabled>${t("save")}</button>
          <button type="button" class="small icon vDel" title="${t("varDel")}" aria-label="${t("varDel")} @${esc(v.name)}">×</button></td></tr>`).join("")}
      <tr class="vNew"><td><input name="name" list="varCols" placeholder="${t("name")}" aria-label="${t("name")}" pattern="[A-Za-z][A-Za-z0-9_]{0,39}" title="${esc(t("varNameRule"))}" style="width:120px"></td>${inputs({})}<td></td>
        <td><button type="button" class="small vAdd">${t("create")}</button></td></tr>
    </tbody></table>
    <datalist id="varCols">${(columns || []).map((c) => `<option value="${esc(c)}">`).join("")}</datalist>${defSuggest()}</details>`;
}

function bindVarsCard(main, reload) {
  const card = main.querySelector("#varCard");
  if (!card) return;
  card.ontoggle = () => localStorage.setItem("varsOpen", card.open ? "1" : "0");
  const body = (tr) => Object.fromEntries(["default_value", "units"].map((k) => [k, tr.querySelector(`[name=${k}]`).value.trim() || null]));
  card.oninput = (e) => { const b = e.target.closest("tr").querySelector(".vSave"); if (b) b.disabled = false; };
  card.onclick = run(async (e) => {
    const tr = e.target.closest("tr");
    if (e.target.classList.contains("vSave")) {
      const v = await api("PUT", "/api/variables/" + encodeURIComponent(tr.dataset.var), body(tr));
      toast(tf("varSaved", { name: v.name }));
      await reload();
    } else if (e.target.classList.contains("vAdd")) {
      const name = tr.querySelector("[name=name]").value.trim();
      const v = await api("POST", "/api/variables", { name, ...body(tr) });
      toast(tf("varCreated", { name: v.name }));
      await reload();
    } else if (e.target.classList.contains("vDel")) {
      const name = tr.dataset.var;
      if (!(await ask({ title: tf("varDelQ", { name }), body: t("varDelBody"), okLabel: t("varDel"), danger: true }))) return;
      await api("DELETE", "/api/variables/" + encodeURIComponent(name));
      await reload();
    }
  });
}

async function viewTemplates() {
  const here = current;
  const [data, vars, src, shipped] = await Promise.all([api("GET", "/api/templates"), api("GET", "/api/variables"), api("GET", "/api/source"),
    isAdmin() ? api("GET", "/api/templates/shipped") : []]);
  if (left(here)) return;
  const main = $("#main");
  const groups = {};
  data.templates.forEach((tp) => (groups[tp.name] = groups[tp.name] || []).push(tp));  // newest version first
  const names = Object.keys(groups).sort((a, b) => a.localeCompare(b));
  const parts = (name) => data.part_types.filter((p) => p.template_name === name).map((p) => p.part_type);
  main.innerHTML = `<div class="card"><h1>${t("nav.templates")}</h1>
      ${names.length ? `<div class="scrollx"><table class="tpllist"><thead><tr><th>${t("template")}</th><th>${t("tplVersion")}</th>
        <th>${t("partTypes")}</th><th>${t("fieldsCount")}</th><th></th></tr></thead><tbody>
        ${names.map((n) => {
          const vs = groups[n], newest = vs[0], act = vs.find((v) => v.active);
          // One version column: the newest and its state; the active one only when it is an older one.
          return `<tr class="click" data-open="${newest.id}"><td><b>${esc(n)}</b></td>
            <td>v${newest.version} ${stateChip(newest)}${act && act !== newest ? ` <span class="muted small-text">(${tf("tplActiveIs", { v: act.version })})</span>` : ""}</td>
            <td>${esc(parts(n).join(", ")) || `<span class="muted">—</span>`}</td>
            <td>${newest.fields.length}</td>
            <td><a class="btn small" href="#/templates/${newest.id}">${t("tplOpen")}</a></td></tr>`;
        }).join("")}</tbody></table></div>` : `<p class="muted">${t("tplEmpty")}</p>`}</div>
    <div id="taughtParts"></div>
    ${isAdmin() ? varsCard(vars, src.columns) : ""}
    <div class="grid2">
      <div class="card"><h2>${t("tplNew")}</h2><p class="muted">${t("tplNewHint")}</p>
        <form id="uf" class="flowform"><input name="name" placeholder="${t("name")}" aria-label="${t("name")}" pattern="[A-Za-z0-9_\\-]+" title="${t("nameRule")}">
          <input type="file" name="file" accept=".ezd,.zip" required aria-label="${t("file")}">
          <label class="row" style="gap:8px"><input type="checkbox" name="assign_part_types" value="true">${t("takePartTypes")}</label>
          <button class="primary">${t("upload")}</button></form>
        <p class="muted small-text">${esc(t("placeholderHint"))}</p>
        ${shipped.filter((s) => !s.exists).map((s) => `<button type="button" data-shipped="${esc(s.name)}">${esc(tf("shippedMake", { n: s.name }))}</button>`).join(" ")}</div>
      <details class="card more"><summary><h2>${t("tplExtra")}</h2></summary>
        <h3>${t("testTpl")}</h3><p class="muted">${t("testTplHint")}</p><button id="testTpl">${t("testTpl")}</button>
        ${names.length ? `<h3>${t("dxfTitle")}</h3><p class="muted">${t("dxfHint")}</p><a class="btn" href="#/templates/dxf">${t("dxfCard")} …</a>` : ""}</details>
    </div>`;
  main.querySelectorAll("tr[data-open]").forEach((tr) => (tr.onclick = (e) => {
    if (!e.target.closest("a")) location.hash = "#/templates/" + tr.dataset.open;
  }));
  bindVarsCard(main, viewTemplates);
  taughtPartsDraw(groups, here);
  $("#uf").onsubmit = run(async (e) => { e.preventDefault(); await uploadTemplate(new FormData(e.target)); });
  main.querySelectorAll("[data-shipped]").forEach((b) => (b.onclick = run(async () => {
    await ensureConnected();
    const out = await api("POST", "/api/templates/shipped/" + encodeURIComponent(b.dataset.shipped));
    location.hash = "#/templates/" + out.id;
  })));
  $("#testTpl").onclick = run(async () => {
    await ensureConnected();
    const out = await api("POST", "/api/templates/test");
    toast(`${t("testTplDone")}: ${out.name} v${out.version}`);
    location.hash = "#/templates/" + out.id;
  });
}

/* ------------------------------------------------------------ templates: the parts the camera was taught */

Object.assign(T.de, {
  camToTpl: "Teil einlernen, Vorlage verbinden …",
  tplPart: "Teil und Kamera", tplPlateHint: "Größe des Schilds. Damit findet die Kamera rechteckige Schilder, und danach richtet sich, wie viele in einen Lauf passen.",
  tpFind: "Die Kamera sucht", tpPlate: "eine Platte dieser Größe", tpPart: "Teil {p}", tpOwn: "das nur für diese Vorlage eingelernte Teil",
  tpIsPlate: "Der Rahmen kommt mittig auf die Platte.", tpIsPlateAt: "Der Rahmen kommt an die gemerkte Lage ({at}, {by}).",
  tpNoPlate: "Noch nichts eingestellt: Plattengröße eintragen oder ein Teil einlernen.",
  tpIsPart: "Eingelernt am {at} von {by}. Lage der Markierung auf dem Teil: gemerkt.",
  tpNoPlace: "Verbunden, aber wo die Markierung auf dem Teil sitzt, fehlt noch: „Teil einlernen“ öffnen, Rahmen ausrichten, „Lage auf dem Teil merken“. Das Teil selbst muss nicht neu eingelernt werden.",
  tpTeach: "Teil einlernen und prüfen …", tpTeachTitle: "Teil einlernen: {t}", tpOnlyStation: "Einlernen geht nur am Laser-PC.",
  tpNoJob: "Zum Einlernen muss ein Auftrag mit dieser Vorlage geladen sein, und es gibt keinen offenen. Erst einen anlegen (Aufträge).",
  tpLoadQ: "Auftrag laden?", tpLoadBody: "Zum Einlernen wird Auftrag {job} mit dieser Vorlage auf den Laser geladen. Markiert wird dabei nichts.", tpLoadOk: "Laden",
  tpNotLoaded: "Der Auftrag wurde nicht geladen. Zustand des Lasers oben prüfen.",
  tpChangeQ: "Verbindung ändern?", tpChangeBody: "Die gemerkte Lage der Markierung für Vorlage {t} geht dabei verloren.", tpChangeOwn: "Das nur für Vorlage {t} eingelernte Teil wird dabei gelöscht.", tpChangeOk: "Ändern",
  tpDone: "Vorlage {t} mit Teil {p} verbunden.", tpDonePlace: "Vorlage {t} mit Teil {p} verbunden. Jetzt noch die Lage auf dem Teil merken.", tpDoneOff: "Vorlage {t}: die Kamera sucht jetzt eine Platte.",
  tpTitle: "Eingelernte Teile", tpNone: "Noch kein Teil eingelernt. Rechteckige Schilder brauchen nur die Plattengröße; für alle anderen die Vorlage öffnen, dort „Teil und Kamera“.",
  tpUsed: "Vorlagen", tpKindShape: "Umriss, {a} cm²", tpKindHandle: "Griff, {w} mm breit, jede Größe", tpPlaceMissing: "Lage fehlt", tpAdd: "Vorlage verbinden …",
  tpOwnName: "nur für {t}", tpDel: "Teil löschen", tpDelBody: "Eingelerntes Teil {p} löschen?", tpDelUsed: "Eingelerntes Teil {p} löschen? Es wird noch gebraucht von: {ts}. Diese Vorlagen suchen danach wieder eine Platte.", tpOff: "Verbindung lösen",
});
Object.assign(T.en, {
  camToTpl: "Teach a part, connect the template …",
  tplPart: "Part and camera", tplPlateHint: "Size of the plate. The camera finds rectangular plates by it, and it decides how many fit in one run.",
  tpFind: "The camera looks for", tpPlate: "a plate of this size", tpPart: "part {p}", tpOwn: "the part taught for this template alone",
  tpIsPlate: "The frame goes in the middle of the plate.", tpIsPlateAt: "The frame goes to the kept position ({at}, {by}).",
  tpNoPlate: "Nothing set yet: enter the plate size or teach a part.",
  tpIsPart: "Taught on {at} by {by}. Position of the marking on the part: kept.",
  tpNoPlace: "Connected, but where the marking sits on the part is still missing: open “Teach the part”, align the frame, “Remember position on the part”. The part itself need not be taught again.",
  tpTeach: "Teach and check the part …", tpTeachTitle: "Teach the part: {t}", tpOnlyStation: "Teaching is only possible at the laser PC.",
  tpNoJob: "Teaching needs a job with this template loaded, and there is no open one. Create one first (Orders).",
  tpLoadQ: "Load the job?", tpLoadBody: "For teaching, job {job} with this template is loaded on the laser. Nothing is marked.", tpLoadOk: "Load",
  tpNotLoaded: "The job was not loaded. Check the state of the laser at the top.",
  tpChangeQ: "Change the connection?", tpChangeBody: "The kept position of the marking for template {t} is lost.", tpChangeOwn: "The part taught for template {t} alone is deleted.", tpChangeOk: "Change",
  tpDone: "Template {t} connected to part {p}.", tpDonePlace: "Template {t} connected to part {p}. Now keep the position on the part.", tpDoneOff: "Template {t}: the camera looks for a plate now.",
  tpTitle: "Taught parts", tpNone: "No part taught yet. Rectangular plates only need their plate size; for all others open the template and go to “Part and camera”.",
  tpUsed: "Templates", tpKindShape: "Outline, {a} cm²", tpKindHandle: "Handle, {w} mm wide, any size", tpPlaceMissing: "position missing", tpAdd: "Connect a template …",
  tpOwnName: "only for {t}", tpDel: "Delete part", tpDelBody: "Delete taught part {p}?", tpDelUsed: "Delete taught part {p}? It is still used by: {ts}. Those templates will look for a plate again.", tpOff: "Disconnect",
});

function outlineSvg(p) {
  const pts = p.points || [];
  if (pts.length < 3) return "";
  const xs = pts.map((q) => q[0]), ys = pts.map((q) => -q[1]), x = Math.min(...xs), y = Math.min(...ys);
  const w = Math.max(...xs) - x, h = Math.max(...ys) - y, m = Math.max(w, h) * 0.06;
  return `<svg class="partpic" viewBox="${x - m} ${y - m} ${w + 2 * m} ${h + 2 * m}" aria-hidden="true"><polygon points="${pts.map((q) => `${q[0]},${-q[1]}`).join(" ")}"/></svg>`;
}

// PART null: back to a plate. TARGET: what is kept for the template now, asked about before it is lost.
async function connectPart(template, part, target) {
  if (target && !(await ask({ title: t("tpChangeQ"), body: tf(target.kind !== "plate" && !target.part ? "tpChangeOwn" : "tpChangeBody", { t: template }), okLabel: t("tpChangeOk"), danger: true }))) return null;
  const r = await api("PUT", "/api/camera/connection", { template, part });
  toast(tf(!part ? "tpDoneOff" : r.place_missing ? "tpDonePlace" : "tpDone", { t: template, p: part }), 7000);
  return r;
}

const teachingOf = (name) => api("GET", "/api/camera/teaching" + (name ? "?template=" + encodeURIComponent(name) : ""));

// "Part and camera" on a template's page. LOADV: the version whose jobs can be loaded. SAVED: saves what was typed.
async function tplPartDraw(tp, loadV, here, saved) {
  await loadCam();
  if (!camOn()) { if (!left(here) && $("#tplPart")) $("#tplPart").innerHTML = ""; return; }
  const [st, all] = await Promise.all([teachingOf(tp.name), api("GET", "/api/camera/parts")]);
  const el = $("#tplPart");
  if (left(here) || !el) return;
  const again = () => (left(here) ? null : tplPartDraw(tp, loadV, here, saved));
  const own = all.own.find((o) => o.template === tp.name);
  const pt = st.linked || st.place_missing ? st.part_type : null, part = all.parts.find((p) => p.part === pt);
  const say = own ? tf("tpIsPart", { at: fmtTime(own.at), by: own.by })
    : part ? (st.place_missing ? t("tpNoPlace") : tf("tpIsPart", { at: fmtTime(part.at), by: part.by }))
    : !st.plate ? t("tpNoPlate") : st.target ? tf("tpIsPlateAt", { at: fmtTime(st.target.at), by: st.target.by }) : t("tpIsPlate");
  el.innerHTML = `<label>${t("tpFind")} <select id="tpSel"><option value="">${t("tpPlate")}</option>
      ${own ? `<option value="own" selected>${t("tpOwn")}</option>` : ""}
      ${all.parts.map((p) => `<option value="p:${esc(p.part)}" ${p.part === pt ? "selected" : ""}>${esc(tf("tpPart", { p: p.part }))}</option>`).join("")}</select></label>
    <div class="partrow">${own || part ? outlineSvg(own || part) : ""}<p class="${st.place_missing || (!part && !own && !st.plate) ? "warn" : ""}" id="tpSay">${esc(say)}</p></div>
    <p><a class="btn small" href="${seenHref(pt ? "part" : "tpl", pt || tp.name)}">${t("dtOpen")}</a></p>
    ${!camReady() ? `<p class="muted small-text">${t("camTeachNeedsCal")}</p>`
      : stationOp() ? `<button type="button" id="tpTeach">${t("tpTeach")}</button>` : `<p class="muted small-text">${t("tpOnlyStation")}</p>`}`;
  const sel = $("#tpSel"), was = sel.value;
  sel.oninput = (e) => e.stopPropagation();   // kept at once: not one of the page's unsaved fields
  sel.onchange = run(async () => {
    const to = sel.value.startsWith("p:") ? sel.value.slice(2) : null;
    sel.disabled = true;
    try { if (!(await connectPart(tp.name, to, st.target))) sel.value = was; else await again(); }
    catch (e) { sel.value = was; throw e; }
    finally { sel.disabled = false; }
  });
  if ($("#tpTeach")) $("#tpTeach").onclick = run(async () => {
    await saved();
    await ensureConnected();
    const ready = () => agent && agent.job && ["Loaded", "Preview"].includes(agent.state);
    if (!ready() || (await teachingOf()).template !== tp.name) {
      const jobs = await api("GET", "/api/jobs?template_id=" + loadV.id), j = jobs[0];
      if (!j) { toast(t("tpNoJob"), 9000); return; }
      const name = j.order_no ? `${j.order_no}${j.position ? " / " + j.position : ""}` : "#" + j.id;
      if (!(await ask({ title: t("tpLoadQ"), body: tf("tpLoadBody", { job: name }), okLabel: t("tpLoadOk") }))) return;
      if (!(await loadOnLaser(`/api/jobs/${j.id}/load`))) return;
      for (let i = 0; i < 100 && !(ready() && String(agent.job.job_id) === String(j.id)); i++) await new Promise((r) => setTimeout(r, 100));
      if (!ready() || String(agent.job.job_id) !== String(j.id)) { toast(t("tpNotLoaded"), 7000); return; }
    }
    if (!left(here)) openAlign(loadV.id, { teach: true, title: tf("tpTeachTitle", { t: tp.name }), closed: run(again) });
  });
}

// All taught parts, on the Templates page. GROUPS: name -> its versions, newest first.
async function taughtPartsDraw(groups, here) {
  await loadCam();
  if (!camOn()) return;
  const all = await api("GET", "/api/camera/parts"), el = $("#taughtParts");
  if (left(here) || !el) return;
  const again = () => (left(here) ? null : taughtPartsDraw(groups, here));
  const href = (n) => (groups[n] ? `#/templates/${groups[n][0].id}` : "#/templates");
  const kind = (p) => (p.kind === "handle" ? tf("tpKindHandle", { w: fmt1(p.width_mm) }) : tf("tpKindShape", { a: fmt1((p.area_mm2 || 0) / 100) }));
  const row = (p, name, uses, del, key) => `<tr><td>${outlineSvg(p)}</td><td><b>${esc(name)}</b><div class="muted small-text">${esc(kind(p))}<br>${esc(fmtTime(p.at))}, ${esc(p.by || "")}</div></td>
    <td>${uses}</td><td class="row"><a class="btn small" href="${key}">${t("dtOpen")}</a><button type="button" class="small" ${del}>${t("tpDel")}</button></td></tr>`;
  const rows = all.parts.map((p, i) => row(p, p.part, `<div class="pchips">${p.templates.map((x) => `<span class="pchip"><a href="${href(x.name)}">${esc(x.name)}</a>${x.placed ? "" : ` <span class="badge b-Unknown">${t("tpPlaceMissing")}</span>`}
        <button type="button" class="small icon" data-off="${esc(x.name)}" aria-label="${t("tpOff")}: ${esc(x.name)}" title="${t("tpOff")}">×</button></span>`).join("")}
      <select data-add="${i}" aria-label="${t("tpAdd")}"><option value="">${t("tpAdd")}</option>${Object.keys(groups).sort().filter((n) => !p.templates.some((x) => x.name === n)).map((n) => `<option>${esc(n)}</option>`).join("")}</select></div>`, `data-del="${i}"`, seenHref("part", p.part)))
    .concat(all.own.map((p) => row(p, tf("tpOwnName", { t: p.template }), `<div class="pchips"><span class="pchip"><a href="${href(p.template)}">${esc(p.template)}</a>&nbsp;</span></div>`, `data-own="${esc(p.template)}"`, seenHref("tpl", p.template))));
  el.innerHTML = `<div class="card"><h2>${t("tpTitle")}</h2>${rows.length ? `<div class="scrollx"><table class="taught"><thead><tr><th></th><th>${t("part")}</th><th>${t("tpUsed")}</th><th></th></tr></thead><tbody>${rows.join("")}</tbody></table></div>`
    : `<p class="muted">${t("tpNone")}</p>`}<p><a href="#/templates/seen/all">${t("dtAll")}</a></p></div>`;
  const on = (attr, f) => el.querySelectorAll(`[data-${attr}]`).forEach((b) => (b[b.tagName === "SELECT" ? "onchange" : "onclick"] = run(async () => { await f(b); await again(); })));
  on("off", async (b) => connectPart(b.dataset.off, null, (await teachingOf(b.dataset.off)).target));
  on("add", async (b) => { if (b.value) await connectPart(b.value, all.parts[b.dataset.add].part, (await teachingOf(b.value)).target); });
  const sure = (body) => ask({ title: t("tpDel"), body, okLabel: t("tpDel"), danger: true });
  on("del", async (b) => {
    const p = all.parts[b.dataset.del], ts = p.templates.map((x) => x.name).join(", ");
    if (await sure(tf(ts ? "tpDelUsed" : "tpDelBody", { p: p.part, ts }))) await api("DELETE", "/api/camera/part?part=" + encodeURIComponent(p.part));
  });
  on("own", async (b) => {
    if (await sure(tf("tpDelUsed", { p: tf("tpOwnName", { t: b.dataset.own }), ts: b.dataset.own }))) await api("PUT", "/api/camera/connection", { template: b.dataset.own, part: null });
  });
}

/* ------------------------------------------------------------ templates: every detection of a part */

Object.assign(T.de, {
  dtOpen: "Erkennungen …", dtAll: "Alle Erkennungen", dtTitleTpl: "Vorlage {t}", dtTaught: "Eingelernt", dtList: "Erkennungen",
  dtNone: "Noch keine Erkennung gespeichert. Ab jetzt wird jede gespeichert: Ausrichten, Messen, Einlernen, Prüfen und „Teil erkennen“, die guten wie die fehlgeschlagenen.",
  dtNoneFailed: "Keine fehlgeschlagene Erkennung.", dtOnlyFailed: "nur fehlgeschlagene", dtMore: "Ältere zeigen", dtKept: "Die neuesten 200 je Teil bleiben gespeichert.",
  dtCounts: "{ok} erkannt, {off} nicht genau genug, {no} nicht erkannt",
  dtOk: "in Ordnung", dtOff: "nicht genau genug", dtNo: "nicht erkannt", dtErr: "Fehler", dtMeasured: "gemessen, Rahmen daneben", dtUnsure: "nicht eindeutig", dtUnknown: "keines der Teile",
  "dt.auto-align": "Ausrichten", "dt.measure": "Messen", "dt.teach": "Einlernen", "dt.teach-check": "Prüfen", "dt.recognise": "Teil erkennen",
  dtLegend: "grün: erkanntes Teil · rot: Rotlicht-Rahmen · gelb gestrichelt: wo der Rahmen hingehört",
  dtFit: "Abweichung vom eingelernten Umriss", dtArea: "Fläche", dtAreaShare: "Fläche gegenüber dem eingelernten Teil", dtPos: "Teil bei X, Y", dtTurn: "Teil gedreht",
  dtPieces: "Einzelne Stücke, die vom leeren Feld abweichen", dtClipped: "Vom Bildrand abgeschnitten", dtYes: "ja", dtNoWord: "nein", dtPts: "Punkte im Umriss",
  dtHandle: "Griff: Breite × Länge", dtDisc: "Scheibe", dtHole: "Bohrung: Durchmesser, Abstand vom Ende", dtPlateWant: "Gesuchte Platte", dtPlateGot: "Gemessene Platte", dtHow: "Gefunden",
  "dtHow.against the empty field": "am leeren Feld", "dtHow.by contrast": "am Kontrast", "dtHow.by its edges": "an den Kanten",
  dtFrameWant: "Rahmen, Sollgröße", dtFrameGot: "Rahmen, gemessen", dtOffFirst: "Abstand zum Soll vorher", dtOffLast: "Abstand zum Soll am Ende", dtSteps: "Schritte", dtAlign: "Ausrichtung am Ende",
  dtFocus: "Abstand vom Fokus", dtScale: "Bildmaßstab", dtCal: "Einmessung", dtCalVal: "{at}, im Mittel {rms} mm", dtLit: "Rote Bildpunkte", dtTime: "Dauer", dtTimeVal: "{s} s, {n} Bilder", dtSeen: "Erkannt als",
  dtEmpty: "Leeres Feld", dtTurnUnsure: "Drehung nicht eindeutig", dtParam: "Wert", dtLimit: "Grenze", dtLog: "Ablauf", dtCand: "Geprüfte Rechtecke", dtRaw: "Alle Rohdaten",
  dtCandLine: "{w} × {h} mm bei {x}, {y}: {r}", dtTaken: "genommen", dtMatches: "Vergleich mit den eingelernten Teilen", dtMatchLine: "{p}: {mm} mm Abweichung, {r}", dtFits: "passt", dtFitsNot: "passt nicht",
  dtBy: "Eingelernt am, von", dtKind: "Art", dtKindShape: "Umriss", dtKindHandle: "Griff, jede Größe", dtKindPlate: "Platte, gemerkte Lage", dtTurns: "Dreht sich eindeutig",
  "dtTurns.any": "ja, jede Lage", "dtTurns.some": "teilweise", "dtTurns.none": "nein, rund", dtPlace: "Lage der Markierung, {t}", dtPlaceVal: "X {x} mm, Y {y} mm, {a}°", dtChecked: "{n} Lagen geprüft",
});
Object.assign(T.en, {
  dtOpen: "Detections …", dtAll: "All detections", dtTitleTpl: "Template {t}", dtTaught: "Taught", dtList: "Detections",
  dtNone: "No detection kept yet. From now on every one is: aligning, measuring, teaching, checking and “Recognise part”, the good ones as well as the failed.",
  dtNoneFailed: "No failed detection.", dtOnlyFailed: "failed only", dtMore: "Show older", dtKept: "The newest 200 of each part are kept.",
  dtCounts: "{ok} found, {off} not close enough, {no} not found",
  dtOk: "fine", dtOff: "not close enough", dtNo: "not found", dtErr: "error", dtMeasured: "measured, frame beside it", dtUnsure: "not clear", dtUnknown: "none of the parts",
  "dt.auto-align": "Align", "dt.measure": "Measure", "dt.teach": "Teach", "dt.teach-check": "Check", "dt.recognise": "Recognise part",
  dtLegend: "green: part found · red: red-light frame · dashed yellow: where the frame belongs",
  dtFit: "Distance from the taught outline", dtArea: "Area", dtAreaShare: "Area against the taught part", dtPos: "Part at X, Y", dtTurn: "Part turned by",
  dtPieces: "Separate pieces that differ from the empty field", dtClipped: "Cut off by the picture's edge", dtYes: "yes", dtNoWord: "no", dtPts: "Points in the outline",
  dtHandle: "Handle: width × length", dtDisc: "Disc", dtHole: "Bore hole: diameter, distance from the end", dtPlateWant: "Plate looked for", dtPlateGot: "Plate measured", dtHow: "Found",
  "dtHow.against the empty field": "against the empty field", "dtHow.by contrast": "by contrast", "dtHow.by its edges": "by its edges",
  dtFrameWant: "Frame, size expected", dtFrameGot: "Frame, measured", dtOffFirst: "Off its place before", dtOffLast: "Off its place at the end", dtSteps: "Steps", dtAlign: "Alignment at the end",
  dtFocus: "Distance from focus", dtScale: "Picture scale", dtCal: "Calibration", dtCalVal: "{at}, {rms} mm on average", dtLit: "Red pixels", dtTime: "Time taken", dtTimeVal: "{s} s, {n} pictures", dtSeen: "Recognised as",
  dtEmpty: "Empty field", dtTurnUnsure: "Turn not clear", dtParam: "Value", dtLimit: "Limit", dtLog: "Steps taken", dtCand: "Rectangles examined", dtRaw: "All raw data",
  dtCandLine: "{w} × {h} mm at {x}, {y}: {r}", dtTaken: "taken", dtMatches: "Compared with the taught parts", dtMatchLine: "{p}: {mm} mm apart, {r}", dtFits: "fits", dtFitsNot: "does not fit",
  dtBy: "Taught on, by", dtKind: "Kind", dtKindShape: "Outline", dtKindHandle: "Handle, any size", dtKindPlate: "Plate, kept position", dtTurns: "Its turn shows",
  "dtTurns.any": "yes, any way round", "dtTurns.some": "partly", "dtTurns.none": "no, round", dtPlace: "Position of the marking, {t}", dtPlaceVal: "X {x} mm, Y {y} mm, {a}°", dtChecked: "{n} positions checked",
});

const seenHref = (kind, name) => `#/templates/seen/${kind}:${encodeURIComponent(name)}`;
// How a detection ended: [text, colour of its badge].
function seenResult(r) {
  if (r.outcome === "error") return [t("dtErr"), "b-Failed"];
  if (r.outcome === "refused") return [t("dtNo"), "b-Failed"];
  if (r.outcome === "not-converged") return [t("dtOff"), "b-Unknown"];
  if (r.action === "recognise" && !r.data.recognised) return [t(r.data.unsure ? "dtUnsure" : "dtUnknown"), "b-Unknown"];
  return r.data.only_measured ? [t("dtMeasured"), "b-Unknown"] : [t("dtOk"), "b-Marked"];
}

// Every number of a detection as [label, value, limit, outside the limit]; what this one has not is left out.
function seenValues(d) {
  const out = [], l = d.limits || {}, m = d.measured || {}, mm = (v) => `${fmt2(v)} mm`, xy = (p) => `${fmt1(p[0])}, ${fmt1(p[1])} mm`;
  const has = (v) => v !== null && v !== undefined, add = (k, v, lim = "", bad = false) => out.push([t(k), v, lim, bad]);
  const off = (o) => `${fmt2(o.mm)} mm, ${fmt2(o.deg)}°`, wh = (a, b) => `${fmt1(a)} × ${fmt1(b)} mm`;
  if (d.recognised) add("dtSeen", d.recognised);
  if (has(d.fit_mm)) add("dtFit", mm(d.fit_mm), "≤ " + mm(l.fit_mm), d.fit_mm > l.fit_mm);
  if (has(d.area_share)) add("dtAreaShare", fmt0(d.area_share * 100) + " %", `${fmt0(l.area[0] * 100)}–${fmt0(l.area[1] * 100)} %`, d.area_share < l.area[0] || d.area_share > l.area[1]);
  if (has(d.area_mm2)) add("dtArea", fmt1(d.area_mm2 / 100) + " cm²");
  if (d.expected && d.expected[0]) add("dtPlateWant", wh(...d.expected));
  if (m.plate && has(m.plate.w)) add("dtPlateGot", wh(m.plate.w, m.plate.h));
  if (d.found_how) add("dtHow", t("dtHow." + d.found_how));
  const at = m.plate ? [m.plate.cx, m.plate.cy] : d.part_at;
  if (at) add("dtPos", xy(at));
  if (has(d.turned) || (m.plate && has(m.plate.angle))) add("dtTurn", fmt1(has(d.turned) ? d.turned : m.plate.angle) + "°");
  if (d.turn_unsure) add("dtTurnUnsure", t("dtYes"));
  if (d.handle) {
    add("dtHandle", wh(d.handle.width, d.handle.length));
    add("dtDisc", fmt1(d.handle.disc_mm) + " mm");
    if (d.handle.hole) add("dtHole", `${fmt1(d.handle.hole.d)} mm, ${fmt1(d.handle.hole.from_end)} mm`);
  }
  if (has(d.pieces)) add("dtPieces", d.pieces, "", d.pieces > 1);
  if (has(d.clipped)) add("dtClipped", t(d.clipped ? "dtYes" : "dtNoWord"), "", !!d.clipped);
  if (has(d.points)) add("dtPts", d.points);
  if (d.frame_wanted) add("dtFrameWant", wh(Math.max(...d.frame_wanted), Math.min(...d.frame_wanted)));
  if (m.outline) add("dtFrameGot", wh(m.outline.long, m.outline.short));
  if (has(d.lit_px)) add("dtLit", fmt0(d.lit_px));
  if (d.first_off && d.steps) add("dtOffFirst", off(d.first_off));
  if (m.off) add("dtOffLast", off(m.off), `≤ ${fmt2(l.off_mm)} mm, ${fmt2(l.off_deg)}°`, !m.ok);
  if (has(d.steps)) add("dtSteps", d.steps);
  if (m.align) add("dtAlign", alignText(m.align));
  if (m.scale && Math.abs(m.scale - 1) > 0.0005) add("dtScale", fmt2(m.scale * 100) + " %");
  if (d.focus) add("dtFocus", fmt1(d.focus.mm) + " mm", "± " + fmt1(l.focus_mm) + " mm", !d.focus.ok);
  if (d.calibration && d.calibration.at) add("dtCal", tf("dtCalVal", { at: fmtTime(d.calibration.at), rms: fmt2(d.calibration.rms_mm) }));
  add("dtTime", tf("dtTimeVal", { s: fmt1(d.seconds || 0), n: d.pictures || 0 }));
  return out;
}
const valueTable = (rows, limits = true) => `<table class="dtvals"><tbody>${rows.map(([k, v, lim, bad]) =>
  `<tr class="${bad ? "bad" : ""}"><td>${esc(k)}</td><td><b>${esc(v)}</b></td>${limits ? `<td class="muted lim">${esc(lim || "")}</td>` : ""}</tr>`).join("")}</tbody></table>`;

function seenDialog(r) {
  const d = $("#dlg");
  if (d.open) return;
  const [say, cls] = seenResult(r), x = r.data, src = `/api/camera/detections/${r.id}.jpg`;
  const list = (title, items) => (items.length ? `<details><summary>${t(title)} (${items.length})</summary><ul class="small-text">${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul></details>` : "");
  d.innerHTML = `<form method="dialog" class="wide"><h2>${t("dt." + r.action)} · ${esc(fmtTime(r.at))}</h2>
    <p><span class="badge ${cls}">${esc(say)}</span> <span class="muted">${esc([r.part, r.template, r.by].filter(Boolean).join(" · "))}</span></p>
    ${r.message ? `<div class="warn">${esc(shownMessage(r.message))}</div>` : ""}
    <div class="dtcols"><div>${r.picture ? `<a href="${src}" target="_blank" rel="noopener"><img class="photofull" src="${src}" alt=""></a><p class="muted small-text">${t("dtLegend")}</p>` : ""}</div>
      <div>${valueTable(seenValues(x))}</div></div>
    ${list("dtMatches", (x.matches || []).map((q) => tf("dtMatchLine", { p: q.part || q.template, mm: q.off_mm == null ? "–" : fmt2(q.off_mm), r: t(q.fits ? "dtFits" : "dtFitsNot") })))}
    ${list("dtCand", (x.candidates || []).map((c) => tf("dtCandLine", { w: fmt1(c.long_mm), h: fmt1(c.short_mm), x: fmt1(c.cx), y: fmt1(c.cy), r: c.rejected || t("dtTaken") })))}
    ${list("dtLog", x.notes || [])}
    <details><summary>${t("dtRaw")}</summary><pre class="dtraw">${esc(JSON.stringify(x, null, 1))}</pre></details>
    <div class="row"><span class="spacer"></span><button value="ok" class="primary">${t("dlgClose")}</button></div></form>`;
  d.classList.add("wide");
  d.onclose = () => d.classList.remove("wide");
  d.returnValue = "";
  d.showModal();
}

// KEY: "part:<part type>", "tpl:<template>" or "all".
async function viewDetections(key) {
  const here = current;
  const [kind, name] = [key.split(":")[0], decodeURIComponent(key.slice(key.indexOf(":") + 1))];
  const query = kind === "part" ? "part=" + encodeURIComponent(name) : kind === "tpl" ? "template=" + encodeURIComponent(name) : "";
  let failed = false, rows = [];
  const get = (before) => api("GET", `/api/camera/detections?${query}&failed=${failed}${before ? "&before=" + before : ""}`);
  let got = await get();
  if (left(here)) return;
  const g = got.taught, c = got.counts, taught = [];
  if (g) {
    taught.push([t("dtKind"), t({ shape: "dtKindShape", handle: "dtKindHandle" }[g.kind] || "dtKindPlate")], [t("dtBy"), `${fmtTime(g.at)}, ${g.by || ""}`]);
    if (g.area_mm2) taught.push([t("dtArea"), fmt1(g.area_mm2 / 100) + " cm²"]);
    if (g.outline_points) taught.push([t("dtPts"), g.outline_points]);
    if (g.width_mm) taught.push([t("dtHandle").split(":")[0], fmt1(g.width_mm) + " mm"], [t("dtDisc"), fmt1(g.disc_mm) + " mm"]);
    if (g.hole) taught.push([t("dtHole"), `${fmt1(g.hole.d)} mm, ${fmt1(g.hole.from_end)} mm`]);
    if (g.turns) taught.push([t("dtTurns"), t("dtTurns." + g.turns)]);
    if (g.clipped) taught.push([t("dtClipped"), t("dtYes"), "", true]);
    got.templates.forEach((x) => {
      const p = x.place, v = p.f ? [p.f[0], p.f[1], p.a] : p.ox !== undefined ? [p.ox, p.oy, p.angle] : null;
      taught.push([tf("dtPlace", { t: x.name }), v ? tf("dtPlaceVal", { x: fmt2(v[0]), y: fmt2(v[1]), a: fmt1(v[2]) }) + (x.checks.length ? ` (${tf("dtChecked", { n: x.checks.length })})` : "") : t("tpPlaceMissing"), "", !v]);
    });
  }
  $("#main").innerHTML = `<p><a class="back" href="#/templates">← ${t("tplAll")}</a></p>
    <div class="card"><h1>${esc(kind === "part" ? tf("tpPart", { p: name }).replace(/^p/, "P") : kind === "tpl" ? tf("dtTitleTpl", { t: name }) : t("dtAll"))}</h1>
      ${g ? `<h2>${t("dtTaught")}</h2><div class="partrow">${outlineSvg(g).replace("partpic", "partpic big")}${valueTable(taught, false)}</div>` : ""}</div>
    <div class="card"><h2>${t("dtList")}</h2>
      <div class="row"><span id="dtCounts"></span><span class="spacer"></span><label class="row" style="gap:8px"><input type="checkbox" id="dtFailed">${t("dtOnlyFailed")}</label></div>
      <div id="dtRows" class="dtgrid"></div><button type="button" id="dtMore" class="small" hidden>${t("dtMore")}</button><p class="muted small-text">${t("dtKept")}</p></div>`;
  $("#dtCounts").textContent = tf("dtCounts", { ok: c.ok || 0, off: c["not-converged"] || 0, no: (c.refused || 0) + (c.error || 0) });
  const draw = () => {
    $("#dtRows").innerHTML = rows.length ? rows.map((r, i) => {
      const [say, cls] = seenResult(r), x = r.data, bits = [];
      if (x.fit_mm != null) bits.push(`${t("dtFit")}: ${fmt2(x.fit_mm)} mm`);
      if (x.measured) bits.push(`${t("dtOffLast")}: ${fmt2(x.measured.off.mm)} mm, ${fmt2(x.measured.off.deg)}°`);
      return `<button type="button" class="dtcard" data-i="${i}">${r.picture ? `<img loading="lazy" src="/api/camera/detections/${r.id}.jpg" alt="">` : `<span class="noimg"></span>`}
        <span><span class="badge ${cls}">${esc(say)}</span> <b>${t("dt." + r.action)}</b></span>
        <span class="muted small-text">${esc(fmtTime(r.at))}${r.template ? " · " + esc(r.template) : ""}</span>
        <span class="small-text">${r.message ? esc(shownMessage(r.message)) : bits.map(esc).join("<br>")}</span></button>`;
    }).join("") : `<p class="muted">${t(failed ? "dtNoneFailed" : "dtNone")}</p>`;
    $("#dtMore").hidden = !got.more;
    $("#dtRows").querySelectorAll("[data-i]").forEach((b) => (b.onclick = () => seenDialog(rows[b.dataset.i])));
  };
  rows = got.rows;
  draw();
  $("#dtFailed").onchange = run(async (e) => { failed = e.target.checked; got = await get(); rows = got.rows; draw(); });
  $("#dtMore").onclick = run(async () => { got = await get(rows[rows.length - 1].id); rows = rows.concat(got.rows); draw(); });
}

/* ------------------------------------------------------------ templates: one version, step by step */

// Ready-made default values with the date of marking: what each gives today is shown next to it.
const DEF_DATES = ["{mm}/{yyyy}", "{mm}.{yyyy}", "{yyyy}", "{mm}/{yy}", "{dd}.{mm}.{yyyy}", "{yyyy}-{mm}-{dd}", "KW {week}/{yyyy}"];
function defSuggest() {
  const d = new Date(), p2 = (n) => String(n).padStart(2, "0");
  const jan4 = new Date(d.getFullYear(), 0, 4), day = (d - jan4) / 864e5 + ((jan4.getDay() + 6) % 7);
  const v = { yyyy: String(d.getFullYear()), yy: p2(d.getFullYear() % 100), mm: p2(d.getMonth() + 1), dd: p2(d.getDate()),
    week: p2(Math.floor(day / 7) + 1) };
  return `<datalist id="defSugg">${DEF_DATES.map((x) => `<option value="${esc(x)}" label="${esc(x.replace(/\{(\w+)\}/g, (m, k) => v[k] || m))}">`).join("")}</datalist>`;
}

function fieldProblem(f, probs) {
  if (!f.source_column) return "";  // fixed text: marked as it is in the .ezd
  if (f.variable === 1) return t("isVariable");
  const p = probs[f.object_name];
  if (p && f.variable == null && /^confirm/.test(p)) return t("needConfirm");
  return p || "";
}

function generalProblems(tp) {
  const p = tp.problems || {}, out = [];
  if (p.file) out.push(/missing/.test(p.file) ? t("probFileMissing") : t("probFileChanged"));
  if (p.fields) out.push(tp.fields_read ? t("noFields") : tp.read_error ? tf("fileUnreadableHint", { why: tp.read_error }) : t("fieldsPendingHint"));
  const nf = Object.keys(p).filter((k) => !["file", "fields"].includes(k)).length;
  if (nf) out.push(tf("probFields", { n: nf }));
  return out;
}

const stepHead = (n, key) => `<h2 class="step"><span class="num">${n}</span>${t(key)}</h2>`;

async function viewTemplate(id) {
  const here = current;
  const [data, src] = await Promise.all([api("GET", "/api/templates"), api("GET", "/api/source")]);
  if (left(here)) return;
  const tp = data.templates.find((x) => String(x.id) === String(id));
  if (!tp) { location.hash = "#/templates"; return; }
  const main = $("#main");
  const versions = data.templates.filter((x) => x.name === tp.name);
  const activeV = versions.find((v) => v.active);
  const parts = data.part_types.filter((p) => p.template_name === tp.name).map((p) => p.part_type);
  const probs = tp.problems || {};
  const allConfirmed = tp.fields.length && tp.fields.filter((f) => f.source_column).every((f) => f.variable === 0 || f.variable === 1);
  // A field's width as designed (the measured box), offered as its fixed width.
  const objWidth = (name) => {
    const e = ((tp.inspection || {}).entities || []).find((x) => x.name === name && x.box);
    return e ? Math.round((e.box[2] - e.box[0]) * 100) / 100 : null;
  };
  // A new version takes over the mapping by object name: what the version before had mapped under a
  // name this one no longer has is lost, and said so here (renamed in SIC Laser PC, or deleted).
  const prevV = versions.filter((v) => v.version < tp.version).sort((a, b) => b.version - a.version)[0];
  const names = new Set(tp.fields.map((f) => f.object_name));
  const lost = prevV && tp.fields_read ? prevV.fields.filter((f) => f.source_column && !names.has(f.object_name)) : [];
  const gp = generalProblems(tp);
  const layInput = ([k, l]) => `<label>${t(l)}<br><input class="lay" name="${k}" type="number" min="0" step="any" style="width:110px" value="${tp[k] == null ? "" : tp[k]}"></label>`;
  const lay = [["gap_mm", "gap"], ["max_cols", "maxCols"], ["max_rows", "maxRows"]];
  const insp = tp.inspection || {};

  // Hints in the advanced part (layout, pens): counted on its toggle, so they are not missed while it is closed.
  const penHints = (tp.pen_table || []).filter((r) => r.disabled).length;
  const advHints = (tp.layout_warnings || []).length + penHints;
  const advOpen = localStorage.getItem("tplAdv") === "1";
  main.innerHTML = `<p><a class="back" href="#/templates">← ${t("tplAll")}</a></p>
    <div class="card"><div class="jobhead"><h1>${esc(tp.name)} v${tp.version}</h1>${stateChip(tp)}</div>
      <div class="row versions"><span class="muted">${t("versions")}:</span>
        ${versions.map((v) => `<a class="vchip${v.id === tp.id ? " cur" : ""}" href="#/templates/${v.id}" ${v.id === tp.id ? 'aria-current="page"' : ""}>v${v.version}${v.active ? " (" + t("active") + ")" : ""}</a>`).join("")}
        <span class="spacer"></span>
        <label class="btn small">${t("tplNewVersion")}<input type="file" id="nvFile" accept=".ezd,.zip" hidden></label></div>
      ${tp.active ? "" : `<div class="warn${gp.length ? "" : " ok"}" style="margin-top:12px">${gp.length
        ? `<b>${t("tplNotYetActive")}</b><ul class="todo">${gp.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`
        : `<b>${t("tplActivatesOnSave")}</b>`}
        ${activeV ? `<p class="muted small-text">${tf("olderActive", { v: activeV.version })}</p>` : ""}</div>`}</div>
    <div class="work tpledit${advOpen ? " adv-on" : ""}"><div>
      <section class="card">${stepHead(1, "tplStep1")}
        <p><span class="val">${esc(tp.ezd_file)}</span> <span class="muted small-text">(${esc(tp.file_hash.slice(0, 12))})</span></p>
        ${probs.file ? `<div class="warn bad">${esc(/missing/.test(probs.file) ? t("probFileMissing") : t("probFileChanged"))}</div>` : ""}
        ${tp.fields_read ? "" : `<div class="warn">${esc(t("fieldsPendingHint"))}${tp.activate_when_read ? " " + esc(t("activatesWhenRead")) : ""}</div>`}
        ${insp.renamed && insp.renamed.length ? `<p class="muted small-text">${esc(tf("renamedNote", { names: insp.renamed.join(", ") }))}${insp.original ? " " + esc(tf("originalKept", { file: insp.original })) : ""}</p>` : ""}
        ${insp.naming ? `<div class="warn">${esc(tf("namingFailed", { msg: insp.naming }))}</div>` : ""}
        <div class="row"><button id="reread" class="small">${tp.fields_read ? t("reread") : t("readFields")}</button>
          ${(tp.inspection || {}).entities ? `<a class="btn small" href="#/templates/edit/${tp.id}">${t("edBtn")} …</a>` : ""}</div></section>
      <section class="card">${stepHead(2, "tplStep2")}
        ${tp.fields_read && !tp.fields.length ? `<div class="warn bad">${esc(t("noFields"))}</div>` : ""}
        ${tp.fields_read ? "" : `<p class="muted">${t("fieldsAfterRead")}</p>`}
        ${lost.length ? `<div class="warn"><b>${esc(tf("lostMapTitle", { v: prevV.version }))}</b><ul class="todo">${lost.map((f) => `<li>${esc(f.object_name)} → ${esc(fieldSrc(f))}</li>`).join("")}</ul>
          <p class="muted small-text">${esc(t("lostMapHint"))}</p></div>` : ""}
        ${tp.fields.length ? `<div class="scrollx"><table class="fields"><thead><tr><th>${t("object")}</th><th>${t("sourceCol")}</th><th class="adv">${t("maxLen")}</th><th>${t("required")}</th><th class="adv">${t("kind")}</th></tr></thead><tbody>
        ${tp.fields.map((f) => { const p = fieldProblem(f, probs); return `<tr data-obj="${esc(f.object_name)}" data-var="${f.variable == null ? "" : f.variable}">
          <td><b>${esc(f.object_name)}</b><div class="muted small-text" title="${t("example")}">${esc(f.example || "")}</div><div class="adv">${objInfoHtml((tp.object_info || {})[f.object_name])}</div></td>
          <td><input name="source_column" list="srcCols" value="${esc(fieldSrc(f))}" placeholder="${t("fixedTextHint")}" aria-label="${t("sourceCol")} ${esc(f.object_name)}">
            ${p ? `<div class="err">${esc(p)}</div>` : f.source_column ? "" : `<div class="muted small-text fixedNote">${t("fixedText")}</div>`}
            <div class="varopts" ${f.source_column ? "" : "hidden"}>
              <div class="muted small-text varNote" hidden></div>
              <label class="ownopt">${t("defVal")}<input name="default_value" list="defSugg" value="${esc(f.var_name ? (f.own || {}).default_value || "" : f.default_value || "")}" placeholder="—" title="${esc(t("defValHint"))}"></label>
              <label class="ownopt">${t("unitsLbl")}<input name="units" value="${esc(f.var_name ? (f.own || {}).units || "" : f.units || "")}" placeholder="${esc(t("unitsPh"))}" title="${esc(t("unitsHint"))}"></label>
              <button type="button" class="small toVar" title="${esc(t("toVarHint"))}">${t("toVar")}</button>
              <label title="${esc(t("fitHint"))}"><span><input name="fit_on" type="checkbox" ${f.fit_width ? "checked" : ""}> ${t("fitLbl")}</span>
                <input name="fit_width" inputmode="decimal" value="${f.fit_width || objWidth(f.object_name) || ""}" ${f.fit_width ? "" : "disabled"}></label></div></td>
          <td class="adv"><input name="max_length" type="number" min="1" style="width:96px" value="${f.max_length == null ? "" : f.max_length}" aria-label="${t("maxLen")}"></td>
          <td><input name="required" type="checkbox" ${f.required ? "checked" : ""} ${f.source_column ? "" : "hidden"} aria-label="${t("required")}" title="${esc(t("requiredHint"))}"></td>
          <td class="adv"><select name="kind" aria-label="${t("kind")}">${["text", "datamatrix", "qr"].map((k) => `<option ${k === f.kind ? "selected" : ""}>${k}</option>`).join("")}</select></td></tr>`; }).join("")}
        </tbody></table></div>
        ${(tp.object_warnings || []).length ? `<div class="warn"><ul class="todo">${tp.object_warnings.map((w) => `<li>${esc(objWarnText(w))}</li>`).join("")}</ul></div>` : ""}
        <p class="muted small-text">${esc(t("composedHint"))}</p>
        <label class="row confirm"><input type="checkbox" id="confirmVar" ${allConfirmed ? "checked" : ""}>${t("confirmVar")}</label>` : ""}
        <datalist id="srcCols">${src.columns.map((c) => `<option value="${esc(c)}">`).join("")}${varOptions(src.variables)}</datalist>${defSuggest()}</section>
      <section class="card">${stepHead(3, "tplStep4")}
        <p class="pchips">${parts.length ? parts.map((p) => `<span class="pchip">${esc(p)}<button type="button" class="small icon prm" data-pt="${esc(p)}" aria-label="${t("removeAssign")}: ${esc(p)}" title="${t("removeAssign")}">×</button></span>`).join("") : `<span class="muted">${t("partTypesNone")}</span>`}</p>
        <form id="pf" class="row"><input name="pt" list="allParts" placeholder="${t("part")}" aria-label="${t("part")}" autocomplete="off" required><button class="small">${t("partTypeAssign")}</button></form>
        <datalist id="allParts">${[...new Set(data.part_types.map((p) => p.part_type))].filter((p) => !parts.includes(p)).map((p) => `<option value="${esc(p)}">`).join("")}</datalist></section>
      <section class="card">${stepHead(4, "tplPart")}
        <div class="row">${[["plate_width_mm", "plateW"], ["plate_height_mm", "plateH"]].map(layInput).join("")}</div>
        <p class="muted small-text">${t("tplPlateHint")}</p>
        <div id="tplPart"></div></section>
      <button type="button" id="advToggle" class="advtoggle" aria-expanded="${advOpen}">${advOpen ? "▾" : "▸"} ${t("tplAdvanced")}${advHints ? ` <span class="badge b-Unknown">${tf("tplAdvHints", { n: advHints })}</span>` : ""}</button>
      <div class="adv">
        <p class="muted small-text">${t("tplAdvancedHint")}</p>
        <section class="card"><h2>${t("tplStep3")}</h2><p class="muted">${t("layoutHint")}</p>
          <div class="row">${lay.map(layInput).join("")}</div>
          <p style="margin-top:10px">${tp.layout ? `<b>${tp.layout.capacity} ${t("perRun")}</b> (${tp.layout.cols} × ${tp.layout.rows})` : `<span class="muted">${t("noPlateSize")}</span>`}</p>
          ${(tp.layout_warnings || []).length ? `<div class="warn"><b>${t("layoutWarn")}</b>${warnList(tp.layout_warnings)}<p class="muted small-text">${t("layoutWarnHint")}</p></div>` : ""}</section>
        ${penCard(tp)}
        <section class="card"><h2>${t("tplMoreTitle")}</h2><div class="row">
          <a class="btn small" href="#/templates/dxf/${tp.id}">${t("dxfAddBtn")}</a>
          <a class="btn small" href="/api/templates/${tp.id}/export">${t("exportTpl")} (.zip)</a></div></section>
      </div>
    </div>
    <aside class="card side"><h2>${t("preview")}</h2><img class="preview tplPreview" src="/api/templates/${tp.id}/preview?ts=${Date.now()}" alt="${t("preview")}"></aside></div>
    <div class="savebar"><span id="dirty" class="muted"></span><span class="spacer"></span>
      <button id="save" class="primary">${t("save")}</button></div>`;
  $("#advToggle").onclick = () => {
    const on = !$(".tpledit").classList.contains("adv-on");
    $(".tpledit").classList.toggle("adv-on", on);
    localStorage.setItem("tplAdv", on ? "1" : "0");
    $("#advToggle").setAttribute("aria-expanded", on);
    $("#advToggle").firstChild.textContent = (on ? "▾" : "▸") + " " + t("tplAdvanced");
  };

  let dirty = false;
  here.unsaved = () => !left(here) && dirty;  // leaving the page asks first
  // Two things can be typed here, each with its own button: fields and layout ("Speichern"), and the
  // pen ranges ("Bereiche speichern"). Either button saves both, so neither loses the other's edits.
  let fieldsDirty = false, limDirty = false;
  main.oninput = (e) => {
    if (!e.target.closest(".tpledit") || e.target.closest("#pf")) return;
    if (e.target.name === "source_column") {
      const tr = e.target.closest("tr"), on = !!e.target.value.trim();
      tr.querySelector("[name=required]").hidden = !on;
      tr.querySelector(".varopts").hidden = !on;
      const note = tr.querySelector(".fixedNote");
      if (note) note.hidden = on;
      showVarLink(tr, src.variables, e.target.value);
    }
    if (e.target.name === "fit_on") e.target.closest("tr").querySelector("[name=fit_width]").disabled = !e.target.checked;
    if (e.target.classList.contains("plim")) limDirty = true; else fieldsDirty = true;
    dirty = true; $("#dirty").textContent = t("unsaved");
  };
  main.querySelectorAll("tr[data-obj]").forEach((tr) => showVarLink(tr, src.variables, tr.querySelector("[name=source_column]").value));
  // A plain source column with its units and default kept as a variable of that name for all
  // templates (the position still gives the same value); the field then links to it.
  main.querySelectorAll(".toVar").forEach((b) => (b.onclick = run(async (e) => {
    const tr = e.target.closest("tr"), g = (n) => tr.querySelector(`[name=${n}]`).value.trim() || null;
    const name = g("source_column");
    let v = varFind(src.variables, name), msg = "toVarThere";
    if (!v) {
      v = await api("POST", "/api/variables", { name, default_value: g("default_value"), units: g("units") });
      v = { name: v.name, default_value: v.default_value, units: v.units };
      src.variables.push(v);
      $("#srcCols").insertAdjacentHTML("beforeend", varOptions([v]));
      msg = "toVarDone";
    }
    const input = tr.querySelector("[name=source_column]");
    input.value = "@" + v.name;
    input.dispatchEvent(new Event("input", { bubbles: true }));  // marks unsaved, shows the link
    toast(tf(msg, { name: v.name }), 7000);
  })));
  const collect = () => {
    const confirmed = $("#confirmVar") && $("#confirmVar").checked;
    return [...main.querySelectorAll("tr[data-obj]")].map((tr) => {
      const g = (n) => tr.querySelector(`[name=${n}]`);
      const out = { object_name: tr.dataset.obj, source_column: g("source_column").value.trim() || null,
        max_length: g("max_length").value ? Number(g("max_length").value) : null, required: g("required").checked, kind: g("kind").value,
        // Linked to a variable ("@druck"): default value and units are the variable's, none of its own.
        default_value: varRef(g("source_column").value) ? null : g("default_value").value.trim() || null,
        units: varRef(g("source_column").value) ? null : g("units").value.trim() || null,
        fit_width: g("fit_on").checked && Number(g("fit_width").value.replace(",", ".")) > 0 ? Number(g("fit_width").value.replace(",", ".")) : null };
      if (tr.dataset.var !== "1") out.variable = confirmed ? false : null;  // 1 = filled by SIC Laser PC: stays
      return out;
    });
  };
  const save = async () => {
    await saveFields();
    if (limDirty && $("#penLimSave")) await savePenLimits(tp);
  };
  const saveFields = async () => {
    const body = {};
    main.querySelectorAll(".lay").forEach((i) => {
      // A number field the browser cannot read (e.g. "12,5" in an English browser) reports "": that
      // must not quietly clear the plate size. Checked before anything is saved.
      if (i.validity && i.validity.badInput) { i.focus(); throw new Error(tf("badNumber", { f: i.name })); }
      body[i.name] = i.value === "" ? null : Number(i.value);
    });
    if (tp.fields.length) await api("PUT", `/api/templates/${tp.id}/fields`, collect());
    await api("PUT", `/api/templates/${tp.id}/layout`, body);
  };
  // One button: saving a version that is not active also activates it once nothing stops it (what still
  // does is listed at the top after saving).
  $("#save").onclick = run(async () => {
    await save();
    try {
      if (tp.active) toast(t("saved"));
      else {
        try {
          const out = await api("POST", `/api/templates/${tp.id}/activate`);
          toast(out && !out.active && out.activate_when_read ? t("activatesWhenRead") : t("savedActivated"), 7000);
        }
        catch (e) { if (e.status !== 422) throw e; toast(t("savedNotActive"), 6000); }
      }
    } finally { viewTemplate(tp.id); }
  });
  $("#reread").onclick = run(async () => {
    if (dirty) await save();
    await ensureConnected();
    const out = await api("POST", tp.fields_read ? `/api/templates/${tp.id}/reread` : `/api/templates/read-fields?template_id=${tp.id}`);
    const r = out.reread;
    toast(r ? `${t("rereadDone")}${r.added.length ? `; ${t("added")}: ${r.added.join(", ")}` : ""}${r.removed.length ? `; ${t("removed")}: ${r.removed.join(", ")}` : ""}` : t("rereadDone"), 7000);
    if (out.renamed && out.renamed.length) toast(tf("renamedToast", { names: out.renamed.join(", ") }), 9000);
    viewTemplate(tp.id);
  });
  bindPenLimits(tp, async () => { if (fieldsDirty) await saveFields(); });
  here.onAgent = () => refreshAlign();   // the teaching window opened from here follows the laser
  tplPartDraw(tp, activeV || tp, here, async () => {
    if (!dirty) return;
    await save();
    dirty = fieldsDirty = limDirty = false;
    $("#dirty").textContent = "";
  });
  $("#nvFile").onchange = run(async (e) => {
    const inp = e.target;
    if (!inp.files.length) return;
    const fd = new FormData();
    fd.append("name", tp.name);
    fd.append("file", inp.files[0]);
    try { await uploadTemplate(fd); } finally { inp.value = ""; }
  });
  $("#pf").onsubmit = run(async (e) => {
    e.preventDefault();
    if (dirty) await save();  // re-drawing would drop unsaved field edits
    await api("PUT", "/api/part-types/" + encodeURIComponent(e.target.pt.value.trim()), { template_name: tp.name });
    viewTemplate(tp.id);
  });
  main.querySelectorAll(".prm").forEach((b) => (b.onclick = run(async () => {
    if (dirty) await save();
    await api("DELETE", `/api/part-types/${encodeURIComponent(b.dataset.pt)}?template_name=${encodeURIComponent(tp.name)}`);
    viewTemplate(tp.id);
  })));
}

/* ------------------------------------------------------------ templates: DXF -> new version */

/* ------------------------------------------------------------ templates: the editor (a new version) */

async function viewTplEdit(baseId) {
  const here = current;
  const [data, src] = await Promise.all([api("GET", "/api/templates"), api("GET", "/api/source").catch(() => ({ columns: [] }))]);
  if (left(here)) return;
  const tp = data.templates.find((x) => String(x.id) === String(baseId));
  if (!tp) { location.hash = "#/templates"; return; }
  const next = Math.max(...data.templates.filter((x) => x.name === tp.name).map((x) => x.version)) + 1;
  const ents = (tp.inspection || {}).entities || [];
  const fields = Object.fromEntries(tp.fields.map((f) => [f.object_name, f]));
  const r2 = (v) => Math.round(v * 100) / 100;
  const geo = (b) => b ? { x: r2((b[0] + b[2]) / 2), y: r2((b[1] + b[3]) / 2), w: r2(b[2] - b[0]), h: r2(b[3] - b[1]) } : null;
  const objs = ents.map((e) => ({ index: e.index, name: e.name || "", text: !!e.text, pen: e.pen, g: geo(e.box),
    value: e.name && fields[e.name] ? (fields[e.name].example || "") : "", src: e.name && fields[e.name] ? fieldSrc(fields[e.name]) || null : null,
    req: e.name && fields[e.name] ? !!fields[e.name].required : true,
    // Linked to a variable: its own (unused) values; the variable's are shown next to them.
    def: e.name && fields[e.name] ? (fields[e.name].var_name ? fields[e.name].own || {} : fields[e.name]).default_value || "" : "",
    units: e.name && fields[e.name] ? (fields[e.name].var_name ? fields[e.name].own || {} : fields[e.name]).units || "" : "",
    fit: e.name && fields[e.name] ? fields[e.name].fit_width || null : null }));
  // A text's content: fixed (marked as in the .ezd) or variable (from the order), required or optional.
  const modeOf = (o) => (!o.src ? "fixed" : o.req ? "req" : "opt");
  let added = [];
  const main = $("#main");
  const num = (cls, val, extra = "") => `<input class="${cls}" type="number" step="any" style="width:86px" value="${val == null ? "" : val}" ${extra}>`;
  const row = (o, i) => {
    const off = o.name ? "" : "disabled";
    const g = o.g || {};
    return `<tr data-i="${i}" class="${o.text && o.src ? "var" : ""}">
      <td><input class="eName" value="${esc(o.name)}" placeholder="${esc(t("edUnnamed"))}" pattern="[A-Za-z0-9_\\-]+" title="${t("nameRule")}" style="width:130px"></td>
      <td class="mode">${o.text ? `<select class="eMode" aria-label="${t("edMode")}" ${off} title="${o.name ? "" : esc(t("edModeNeedsName"))}">
          ${[["fixed", "edModeFixed"], ["req", "edModeReq"], ["opt", "edModeOpt"]].map(([v, k]) => `<option value="${v}" ${modeOf(o) === v ? "selected" : ""}>${t(k)}</option>`).join("")}</select>
          <input class="eSrc" list="edSrcCols" value="${esc(o.src || "")}" placeholder="${esc(t("edSrcPh"))}" aria-label="${t("edSrcPh")}" ${off}${o.src ? "" : " hidden"}>
          <div class="edOpts"${o.src ? "" : " hidden"}>
            <div class="muted small-text varNote" hidden></div>
            <label class="ownopt">${t("defVal")}<input class="eDef" list="defSugg" value="${esc(o.def)}" placeholder="—" title="${esc(t("defValHint"))}" ${off}></label>
            <label class="ownopt">${t("unitsLbl")}<input class="eUnits" value="${esc(o.units)}" placeholder="${esc(t("unitsPh"))}" title="${esc(t("unitsHint"))}" ${off}></label>
            <label title="${esc(t("fitHint"))}"><span><input class="eFitOn" type="checkbox" ${o.fit ? "checked" : ""} ${off}> ${t("fitLbl")}</span>
              <input class="eFit" inputmode="decimal" value="${o.fit || (o.g ? o.g.w : "")}" ${o.fit && o.name ? "" : "disabled"}></label></div>`
        : `<span class="muted">${t("edModeGraphic")}</span>`}</td>
      <td>${o.text ? `<input class="eText" value="${esc(o.value)}" style="width:170px" ${off}><div class="muted small-text srcNote"${o.src ? "" : " hidden"}>${esc(tf("edMapped", { src: o.src || "" }))}</div>` : `<span class="muted">${t("edNotText")}</span>`}</td>
      <td>${num("eX", g.x, o.g ? off : "disabled")}</td><td>${num("eY", g.y, o.g ? off : "disabled")}</td>
      <td>${num("eW", g.w, o.g ? off + ' min="0"' : "disabled")}</td><td>${num("eH", g.h, o.g ? off + ' min="0"' : "disabled")}</td>
      <td>${num("eA", "", (o.g ? off : "disabled") + ' placeholder="0"')}</td>
      <td><input class="ePen" type="number" min="0" max="255" step="1" style="width:64px" value="${o.pen == null ? "" : o.pen}" ${off}></td>
      <td><input class="eDel" type="checkbox" aria-label="${t("edDel")}" ${off}></td></tr>`;
  };
  main.innerHTML = `<p><a href="#/templates/${tp.id}">← ${esc(tp.name)} v${tp.version}</a> · <a href="#/templates">${t("tplAll")}</a></p>
    <div class="work tpledit"><div>
      <div class="card"><h1>${t("edTitle")}: ${esc(tp.name)} v${tp.version}</h1><p class="muted">${esc(tf("edHint", { v: next }))}</p>
        ${ents.length ? "" : `<div class="warn bad">${esc(t("edNoSizes"))}</div>`}
        <p class="muted small-text">${esc(t("edModeHint"))}</p>
        <div class="scrollx"><table class="fields edtable"><thead><tr><th>${t("edName")}</th><th>${t("edMode")}</th><th>${t("edText")}</th><th>${t("edX")}</th><th>${t("edY")}</th>
          <th>${t("edW")}</th><th>${t("edH")}</th><th>${t("edTurn")}</th><th>${t("edPen")}</th><th>${t("edDel")}</th></tr></thead>
          <tbody id="edRows">${objs.map(row).join("")}</tbody><tbody id="edNew"></tbody></table></div>
        <datalist id="edSrcCols">${(src.columns || []).map((c) => `<option value="${esc(c)}">`).join("")}${varOptions(src.variables)}</datalist>${defSuggest()}
        <p class="muted small-text">mm · ${t("edApprox")}</p>
        <label class="row confirm"><input type="checkbox" id="edRatio" checked>${t("edKeepRatio")}</label></div>
      <div class="card"><h2>${t("edAdd")}</h2><p class="muted small-text">${esc(t("edAddHint"))}</p>
        <form id="edAddF" class="row" style="align-items:flex-end;flex-wrap:wrap">
          <label>${t("edName")}<br><input name="name" required pattern="[A-Za-z0-9_\\-]+" title="${t("nameRule")}" style="width:130px"></label>
          <label>${t("edText")}<br><input name="text" required style="width:200px"></label>
          <label>${t("edX")}<br>${num("", 0, 'name="x"')}</label><label>${t("edY")}<br>${num("", 0, 'name="y"')}</label>
          <label>${t("edAddH")}<br>${num("", "", 'name="height" min="0.1" placeholder="—"')}</label>
          <label>${t("edPen")}<br><input name="pen" type="number" min="0" max="255" step="1" style="width:64px" value="${(tp.pens || [0])[0] || 0}"></label>
          <button class="small">${t("edAddBtn")}</button></form></div>
      <div class="card"><h2>${t("edPensTitle")}</h2><p class="muted small-text">${esc(t("edPensHint"))}</p>
        ${agent && agent.pen_adjust === false ? `<div class="warn">${esc(t("edPensOff"))}</div>` : ""}
        <div id="edPens" class="scrollx"></div></div>
      <div class="card"><div id="edFields"></div><div id="edOut" class="muted">${t("edNoChanges")}</div><p class="muted small-text">${esc(t("edCheckNote"))}</p></div>
    </div>
    <aside class="card side"><h2>${t("preview")}</h2><img class="preview tplPreview" id="edImg" alt="${t("preview")}" src="/api/templates/${tp.id}/preview?ts=${Date.now()}"></aside></div>
    <div class="savebar"><span id="edCount" class="muted"></span><span class="spacer"></span>
      <button id="edReset">${t("edReset")}</button><button id="edSave" class="primary" disabled>${t("edSave")}</button></div>`;

  const val = (tr, cls) => { const i = tr.querySelector("." + cls); return i && !i.disabled ? i.value.trim() : ""; };
  const nval = (tr, cls) => { const v = val(tr, cls); return v === "" ? null : Number(v.replace(",", ".")); };
  // The changes, in the order the agent applies them: names first, then text, size, turn, place, pen, delete.
  const ops = () => {
    const out = [];
    main.querySelectorAll("#edRows tr").forEach((tr) => {
      const o = objs[Number(tr.dataset.i)];
      const name = val(tr, "eName");
      if (!o.name && name) out.push({ op: "name", index: o.index, to: name });
      else if (o.name && name && name !== o.name) out.push({ op: "rename", name: o.name, to: name });
      const cur = name || o.name;
      if (!cur) return;
      if (tr.querySelector(".eDel").checked) { out.push({ op: "delete", name: cur }); return; }
      if (o.text && val(tr, "eText") && val(tr, "eText") !== o.value) out.push({ op: "text", name: cur, text: val(tr, "eText") });
      if (o.g) {
        const w = nval(tr, "eW"), h = nval(tr, "eH");
        const sx = w && o.g.w ? w / o.g.w : 1, sy = h && o.g.h ? h / o.g.h : 1;
        if (Math.abs(sx - 1) > 1e-6 || Math.abs(sy - 1) > 1e-6) out.push({ op: "scale", name: cur, sx: r2(sx * 1e4) / 1e4, sy: r2(sy * 1e4) / 1e4 });
        const a = nval(tr, "eA");
        if (a) out.push({ op: "rotate", name: cur, angle: a });
        const x = nval(tr, "eX"), y = nval(tr, "eY");
        const dx = x == null ? 0 : r2(x - o.g.x), dy = y == null ? 0 : r2(y - o.g.y);
        if (dx || dy) out.push({ op: "move", name: cur, dx, dy });
      }
      const pen = nval(tr, "ePen");
      if (pen != null && pen !== o.pen) out.push({ op: "pen", name: cur, pen });
    });
    out.push(...added.map((a) => Object.assign({ op: "add_text" }, a)));
    // A pen's own settings: only those typed and different from the file's (a pen new to the
    // template: every value typed counts, the rest stays as that pen is in the .ezd).
    for (const no of Object.keys(penEdits).map(Number).sort((a, b) => a - b)) {
      if (!pensUsed().has(no)) continue;
      const base = penBase[no] || null, values = {};
      for (const [k, v] of Object.entries(penEdits[no])) {
        if (String(v).trim() === "") continue;
        const n = fromShown(k, String(v).replace(",", "."));
        if (!base || base[k] == null || Math.abs(n - Number(base[k])) > 1e-9 * Math.max(1, Math.abs(n))) values[k] = n;
      }
      if (Object.keys(values).length) out.push({ op: "pen_set", pen: no, values });
    }
    return out;
  };
  // Content of the texts (fixed / variable, required or optional, source column): a portal setting,
  // not in the .ezd. Keyed by the name after the changes; deleted objects drop out.
  const fieldEdits = () => {
    const out = [];
    main.querySelectorAll("#edRows tr").forEach((tr) => {
      const o = objs[Number(tr.dataset.i)];
      const name = val(tr, "eName") || o.name;
      if (!o.text || !name || tr.querySelector(".eDel").checked) return;
      const mode = val(tr, "eMode") || modeOf(o);
      if (mode === "fixed") {
        if (o.src) out.push({ object_name: name, source_column: null });
        return;
      }
      const s = val(tr, "eSrc"), req = mode === "req";
      const linked = !!varRef(s);  // "@druck": default value and units are the variable's
      const def = linked ? "" : val(tr, "eDef"), units = linked ? "" : val(tr, "eUnits");
      const fitIn = Number(val(tr, "eFit").replace(",", "."));
      const fit = tr.querySelector(".eFitOn").checked && fitIn > 0 ? fitIn : null;
      if (s !== (o.src || "") || req !== o.req || def !== o.def || units !== o.units || fit !== o.fit) {
        out.push({ object_name: name, source_column: s, required: req, default_value: def || null, units: units || null, fit_width: fit });
      }
    });
    return out;
  };
  const fieldErrors = () => fieldEdits().filter((f) => f.source_column === "").map((f) => tf("edSrcMissing", { name: f.object_name }));
  const drawFieldEdits = () => {
    const list = fieldEdits(), errs = fieldErrors();
    $("#edFields").innerHTML = list.length ? `<ul class="todo">${list.map((f) => `<li>${esc(f.source_column == null
      ? tf("op.field_fixed", { name: f.object_name })
      : tf("op.field_var", { name: f.object_name, src: f.source_column || "?", req: t(f.required ? "edReqWord" : "edOptWord") })
        + (f.default_value ? ", " + tf("edDefIs", { v: f.default_value }) : "")
        + (f.units ? ", " + tf("edUnitsAre", { v: f.units }) : "")
        + (f.fit_width ? ", " + tf("edFitIs", { v: f.fit_width }) : ""))}</li>`).join("")}</ul>
      ${errs.map((e) => `<div class="err">${esc(e)}</div>`).join("")}${ops().length ? "" : `<p class="muted small-text">${esc(t("edFieldsNow"))}</p>`}` : "";
    return list;
  };
  // Pens: the file's settings (from reading the fields), the values typed here, and which objects
  // use which pen after the changes above (a pen given to an object here is "new").
  const penBase = Object.fromEntries((tp.pen_table || []).map((r) => [r.no, r.params || {}]));
  const penOffIn = new Set((tp.pen_table || []).filter((r) => r.disabled).map((r) => r.no));
  const penEdits = {};
  const penUsers = () => {
    const by = {};
    const put = (no, name) => { if (no == null || Number.isNaN(no)) return; (by[no] = by[no] || []).push(name); };
    main.querySelectorAll("#edRows tr").forEach((tr) => {
      const o = objs[Number(tr.dataset.i)];
      if (tr.querySelector(".eDel").checked) return;
      const p = nval(tr, "ePen");
      put(p == null ? o.pen : p, val(tr, "eName") || o.name || t("edUnnamed"));
    });
    added.forEach((a) => put(a.pen, a.name));
    return by;
  };
  const pensUsed = () => new Set(Object.keys(penUsers()).map(Number));
  const drawPens = () => {
    const by = penUsers();
    const nos = Object.keys(by).map(Number).sort((a, b) => a - b);
    if (!nos.length) { $("#edPens").innerHTML = `<p class="muted">${t("pensNone")}</p>`; return; }
    const cell = (no, k) => {
      const typed = (penEdits[no] || {})[k];
      const base = penBase[no] ? toShown(k, penBase[no][k]) : null;
      const v = typed != null ? typed : base == null ? "" : base;
      const chg = typed != null && String(typed).trim() !== "" && (base == null || Math.abs(Number(String(typed).replace(",", ".")) - base) > 1e-9);
      return `<td class="num${chg ? " chg" : ""}"><input class="pSet" data-pen="${no}" data-k="${k}" type="number" min="0" step="any" style="width:80px"
        value="${esc(String(v))}" placeholder="–" title="${esc(t("edPenAsFile"))}" aria-label="${t("penCol")} ${no} ${penLabel(k)}">
        ${chg && base != null ? `<div class="muted small-text">${esc(tf("penWas", { v: penVal(k, penBase[no][k]) }))}</div>` : ""}</td>`;
    };
    $("#edPens").innerHTML = `<table class="fields pens"><thead><tr><th>${t("penCol")}</th><th>${t("penObjects")}</th>
      ${PEN_ADJ.map((k) => `<th>${penLabel(k)} ${PEN_UNIT[k]}</th>`).join("")}</tr></thead><tbody>
      ${nos.map((no) => `<tr${penOffIn.has(no) ? ' class="off"' : ""}><td><b>${no}</b>${penOffIn.has(no) ? ` <span class="badge b-failed">${t("penOff")}</span>` : ""}${penBase[no] ? "" : ` <span class="badge b-Unknown">${t("penNew")}</span>`}</td>
        <td class="small-text">${esc(by[no].join(", "))}</td>${PEN_ADJ.map((k) => cell(no, k)).join("")}</tr>`).join("")}
      </tbody></table>${nos.some((no) => !penBase[no]) ? `<p class="muted small-text">${esc(t("edPenNewHint"))}</p>` : ""}`;
  };
  $("#edPens").addEventListener("input", (e) => {
    const i = e.target.closest(".pSet");
    if (!i) return;
    (penEdits[i.dataset.pen] = penEdits[i.dataset.pen] || {})[i.dataset.k] = i.value;
    later();
  });
  $("#edPens").addEventListener("change", () => drawPens());

  let imgUrl = null, timer = null, seq = 0;
  const check = async () => {
    const list = ops(), mine = ++seq;
    const flds = drawFieldEdits(), n = list.length + flds.length;
    $("#edCount").textContent = n ? tf("edChanges", { n }) : "";
    $("#edSave").disabled = !n || fieldErrors().length > 0;
    $("#edSave").textContent = !list.length && flds.length ? t("save") : t("edSave");  // content only: no new version
    if (!list.length) {
      $("#edOut").textContent = flds.length ? "" : t("edNoChanges");
      $("#edImg").src = `/api/templates/${tp.id}/preview?ts=${Date.now()}`;
      return;
    }
    try {
      const out = await api("POST", `/api/templates/${tp.id}/edit/check`, { ops: list });
      if (mine !== seq || left(here)) return;
      const fmt = (v) => (typeof v === "number" ? v.toLocaleString(lang === "de" ? "de-DE" : "en-GB", { maximumFractionDigits: 3 }) : v);
      const penVals = (vs) => Object.entries(vs || {}).map(([k, v]) => `${penLabel(k)} ${penVal(k, v)} ${PEN_UNIT[k] || ""}`.trim()).join(", ");
      const opLine = (o) => tf("op." + o.op, Object.fromEntries(Object.entries(Object.assign({ i: o.index }, o, o.op === "pen_set" ? { values: penVals(o.values) } : {})).map(([k, v]) => [k, esc(String(fmt(v)))])));
      $("#edOut").innerHTML = `<ul class="todo">${out.ops.map((o) => `<li>${opLine(o)}</li>`).join("")}</ul>${out.warnings.length ? `<div class="warn"><b>${t("layoutWarn")}</b>${warnList(out.warnings)}</div>` : ""}`;
      if (imgUrl) URL.revokeObjectURL(imgUrl);
      imgUrl = URL.createObjectURL(new Blob([out.svg], { type: "image/svg+xml" }));
      $("#edImg").src = imgUrl;
    } catch (e) {
      if (mine === seq) $("#edOut").innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
  };
  const later = () => { clearTimeout(timer); timer = setTimeout(check, 350); };
  const rows = $("#edRows");
  rows.querySelectorAll(".eSrc").forEach((s) => showVarLink(s.closest("tr"), src.variables, s.hidden ? "" : s.value));
  rows.addEventListener("input", (e) => {
    const tr = e.target.closest("tr");
    const o = objs[Number(tr.dataset.i)];
    if (e.target.classList.contains("eName") && !o.name) {  // naming an unnamed object unlocks its row
      const on = !!e.target.value.trim();
      const geoCls = ["eX", "eY", "eW", "eH", "eA"];
      tr.querySelectorAll("input:not(.eName), select").forEach((i) => {
        i.disabled = !on || (!o.g && geoCls.some((c) => i.classList.contains(c)));
      });
    }
    if ($("#edRatio").checked && o.g && (e.target.classList.contains("eW") || e.target.classList.contains("eH"))) {
      const v = Number(e.target.value.replace(",", "."));
      if (v > 0) {
        const f = v / (e.target.classList.contains("eW") ? o.g.w : o.g.h);
        const other = tr.querySelector(e.target.classList.contains("eW") ? ".eH" : ".eW");
        other.value = r2((e.target.classList.contains("eW") ? o.g.h : o.g.w) * f);
      }
    }
    if (e.target.classList.contains("eMode")) {
      const v = e.target.value !== "fixed", s = tr.querySelector(".eSrc");
      s.hidden = !v;
      tr.querySelector(".edOpts").hidden = !v;
      if (v && !s.value.trim()) s.value = o.src || val(tr, "eName") || o.name;  // the name as a first guess
      if (v) s.focus();
    }
    if (o.text) {
      const v = tr.querySelector(".eMode").value !== "fixed";
      tr.classList.toggle("var", v);
      const note = tr.querySelector(".srcNote");
      note.hidden = !v;
      note.textContent = tf("edMapped", { src: tr.querySelector(".eSrc").value.trim() || "?" });
      showVarLink(tr, src.variables, tr.querySelector(".eSrc").value);
    }
    if (e.target.classList.contains("eFitOn") || e.target.classList.contains("eName")) {
      const on = tr.querySelector(".eFitOn");
      if (on) tr.querySelector(".eFit").disabled = on.disabled || !on.checked;
    }
    tr.classList.toggle("del", tr.querySelector(".eDel").checked);
    if (["ePen", "eDel", "eName"].some((c) => e.target.classList.contains(c))) drawPens();
    later();
  });
  rows.addEventListener("change", later);
  const drawAdded = () => {
    $("#edNew").innerHTML = added.map((a, i) => `<tr class="added"><td><b>${esc(a.name)}</b> <span class="badge b-Open">${t("edAdded")}</span></td>
      <td></td><td>${esc(a.text)}</td><td>${fmtMm(a.x)}</td><td>${fmtMm(a.y)}</td><td></td><td>${a.height ? fmtMm(a.height) : "—"}</td><td></td><td>${a.pen}</td>
      <td><button type="button" class="small icon" data-rm="${i}" aria-label="${t("edDel")}">×</button></td></tr>`).join("");
    drawPens();
  };
  drawPens();
  $("#edNew").onclick = (e) => { const b = e.target.closest("[data-rm]"); if (b) { added.splice(Number(b.dataset.rm), 1); drawAdded(); check(); } };
  $("#edAddF").onsubmit = (e) => {
    e.preventDefault();
    const f = e.target;
    const n = (v) => (v === "" ? null : Number(String(v).replace(",", ".")));
    const a = { name: f.name.value.trim(), text: f.text.value, x: n(f.x.value) || 0, y: n(f.y.value) || 0, pen: n(f.pen.value) || 0 };
    if (n(f.height.value)) a.height = n(f.height.value);
    added.push(a);
    f.name.value = ""; f.text.value = "";
    drawAdded();
    check();
  };
  $("#edReset").onclick = () => viewTplEdit(baseId);
  here.unsaved = () => !left(here) && (ops().length > 0 || fieldEdits().length > 0);  // leaving the page asks first
  $("#edSave").onclick = run(async () => {
    const list = ops(), flds = fieldEdits();
    if (!list.length && !flds.length) return;
    if (fieldErrors().length) throw new Error(fieldErrors().join(" "));
    if (!list.length) {
      // Only the content of fields: a portal setting, saved on this version without the laser.
      await api("PUT", `/api/templates/${tp.id}/fields`, flds);
      toast(tf("edFieldsSaved", { name: tp.name, v: tp.version }), 6000);
      here.unsaved = null;
      location.hash = "#/templates/" + tp.id;
      return;
    }
    await ensureConnected();
    const out = await api("POST", `/api/templates/${tp.id}/edit`, { ops: list });
    here.unsaved = null;  // saved as the new version
    let msg = tf("edDone", { name: out.name, v: out.version });
    if (flds.length) {
      // The new version took over the mapping (a renamed object keeps its own); the content set here on top.
      const known = new Set((out.fields || []).map((f) => f.object_name));
      try { await api("PUT", `/api/templates/${out.id}/fields`, flds.filter((f) => known.has(f.object_name))); }
      catch (e) { msg = tf("edFieldsFailed", { msg: e.message }); }
    }
    toast(msg, 8000);
    location.hash = "#/templates/" + out.id;
  });
}

async function viewDxf(baseId) {
  const here = current;
  const data = await api("GET", "/api/templates");
  if (left(here)) return;
  const tps = data.templates;  // newest version first within a name
  if (!tps.length) { location.hash = "#/templates"; return; }
  const base0 = tps.find((x) => String(x.id) === String(baseId)) || tps.find((x) => x.active) || tps[0];
  const main = $("#main");
  const num = (name, label, val, extra = "") => `<label>${label}<br><input name="${name}" type="number" step="any" style="width:110px" value="${val}" ${extra}></label>`;
  main.innerHTML = `<p><a href="#/templates/${base0.id}">← ${esc(base0.name)} v${base0.version}</a> · <a href="#/templates">${t("tplAll")}</a></p>
    <div class="work tpledit"><div class="card"><h1>${t("dxfTitle")}</h1><p class="muted">${t("dxfHint")}</p>
      <form id="dxf" class="flowform" style="max-width:none">
        <label>${t("dxfBase")}<br><select name="base_id">${tps.map((x) => `<option value="${x.id}" ${x.id === base0.id ? "selected" : ""}>${esc(x.name)} v${x.version}${x.active ? " (" + t("active") + ")" : ""}</option>`).join("")}</select></label>
        <label>${t("dxfFile")}<br><input type="file" name="file" accept=".dxf" required></label>
        <div class="row">${num("x", t("dxfX"), 0)}${num("y", t("dxfY"), 0)}
          <label>${t("dxfAlign")}<br><select name="align">${[6, 5, 4, 7, 8, 3, 0, 1, 2].map((a) => `<option value="${a}" ${a === 8 ? "selected" : ""}>${a} – ${t("al." + a)}</option>`).join("")}</select></label>
          ${num("ratio", t("dxfScale"), "", `min="0" placeholder="1" title="${esc(t("dxfScaleHint"))}"`)}</div>
        <div class="row"><label>${t("dxfPen")}<br><input name="pen" type="number" min="0" max="255" step="1" style="width:90px" list="dxfPens"></label>
          <label class="row" style="gap:8px;align-self:flex-end"><input type="checkbox" name="hatch" value="true">${t("dxfHatch")}</label></div>
        <p class="muted small-text" id="dxfPenHint"></p>
        <div class="row"><label>${t("dxfTarget")}<br><input name="name" pattern="[A-Za-z0-9_\\-]+" title="${t("nameRule")}" placeholder="${esc(t("dxfTargetHint"))}" style="width:260px"></label>
          <label>${t("dxfObj")}<br><input name="object_name" pattern="[A-Za-z0-9_\\-]+" title="${t("nameRule")}" placeholder="${esc(t("dxfObjHint"))}" style="width:180px"></label></div>
        <datalist id="dxfPens"></datalist>
        <div class="row"><button type="button" id="dxfCheck">${t("dxfCheck")}</button><button class="primary" id="dxfGo">${t("dxfCreate")}</button></div>
      </form>
      <div id="dxfOut" style="margin-top:14px"></div></div>
    <aside class="card side"><h2>${t("preview")}</h2><img class="preview tplPreview" id="dxfImg" alt="${t("preview")}" src="/api/templates/${base0.id}/preview?ts=${Date.now()}"></aside></div>`;
  const form = $("#dxf");
  let imgUrl = null;
  const showPens = () => {
    const tp = tps.find((x) => String(x.id) === form.base_id.value) || base0;
    $("#dxfPens").innerHTML = (tp.pens || []).map((p) => `<option value="${p}">`).join("");
    const known = (tp.pen_table || []).length ? tp.pen_table.map(penShort) : (tp.pens || []).map(String);
    $("#dxfPenHint").textContent = known.length ? tf("dxfPensUsed", { pens: known.join("; ") }) : t("dxfPensUnknown");
    if (form.pen.value === "") form.pen.value = (tp.pens || [])[0] != null ? tp.pens[0] : 0;
    if (!form.file.files.length) $("#dxfImg").src = `/api/templates/${tp.id}/preview?ts=${Date.now()}`;
  };
  form.base_id.onchange = () => { form.pen.value = ""; showPens(); if (form.file.files.length) run(check)(); };
  showPens();
  const fd = () => {
    if (!form.file.files.length) throw new Error(t("dxfChooseFile"));
    const f = new FormData(form);
    if (!form.hatch.checked) f.set("hatch", "false");
    return f;
  };
  const check = async () => {
    const out = await api("POST", "/api/templates/dxf/check", fd(), true);
    const d = out.dxf;
    if (form.ratio.value === "" && out.suggested_ratio !== 1) form.ratio.value = out.suggested_ratio;
    $("#dxfOut").innerHTML = `<p>${esc(tf("dxfInfo", { n: d.entities, w: fmtMm(out.size[0]), h: fmtMm(out.size[1]), unit: d.units || t("unitNone"), ver: d.dxf_version }))}</p>
      ${out.warnings.length ? `<div class="warn"><b>${t("layoutWarn")}</b>${warnList(out.warnings)}</div>` : `<p class="muted">${t("dxfNoWarn")}</p>`}`;
    if (imgUrl) URL.revokeObjectURL(imgUrl);
    imgUrl = URL.createObjectURL(new Blob([out.svg], { type: "image/svg+xml" }));
    $("#dxfImg").src = imgUrl;
    return out;
  };
  $("#dxfCheck").onclick = run(check);
  form.file.onchange = run(check);
  form.onsubmit = run(async (e) => {
    e.preventDefault();
    await check();
    await ensureConnected();
    const out = await api("POST", "/api/templates/dxf", fd(), true);
    toast(tf("dxfDone", { name: out.name, v: out.version }), 7000);
    location.hash = "#/templates/" + out.id;
  });
}

/* ------------------------------------------------------------ station */

/* ------------------------------------------------------------ buttons, switches, end switches */
/* Which input of the controller board is which button, switch or end switch on the machine
   (laser.io_signals, common/io_signals.py). Assigned by pressing each one while the inputs are
   watched; taken over by the laser at once and saved in the settings. */

Object.assign(T.de, {
  "door.closed": "Tür zu", "door.open": "Tür offen", "door.moving": "Tür fährt", "door.stuck": "Tür hängt",
  "door.fault": "Tür-Endschalter widersprüchlich",
  sigTitle: "Tasten und Schalter", sigHint: "Welcher Eingang der Laser-Steuerkarte welches Signal ist. Zum Zuordnen die Taste drücken, während die Eingänge beobachtet werden. An der XL-BOX gehen Bedienfeld und Tür-Sensoren zuerst an die Steuerung der XL-BOX; was davon an der Laser-Steuerkarte ankommt, hängt von der Verdrahtung ab (Startsignal nach geschlossener Tür, Eingänge IN1–IN10 am Stecker J15). Jedes Signal einfach ausprobieren – was nicht ankommt, wird als „nicht an der Steuerkarte“ vermerkt. Nur Anzeige und Sperre im Portal – NOT-AUS und Türsicherung bleiben fest verdrahtet.",
  "sig.door_closed": "Tür zu (Endschalter)", "sig.door_open": "Tür offen (Endschalter)", "sig.start": "Start-Taste",
  "sig.stop": "Stopp-Taste", "sig.auto_door": "Tür-Modus Automatik", "sig.safety": "NOT-AUS / Sicherheitskreis",
  "sig.focus_up": "Säule/Fokus hoch", "sig.focus_down": "Säule/Fokus runter",
  sigInput: "Eingang", sigState: "Jetzt", sigAssign: "Zuordnen", sigRemove: "Entfernen", sigCustom: "Eigenes Signal …",
  sigRemoveQ: "Zuordnung „{name}“ entfernen?", sigRemoveBody: "Gilt sofort: Das Portal sieht dieses Signal dann nicht mehr (Anzeige, Sperren, Taste), bis es an der Maschine neu zugeordnet wird.",
  sigNotOnBoard: "nicht an der Steuerkarte", sigUnassigned: "—", sigActive: "aktiv", sigInactive: "nicht aktiv",
  sigNotNormal: "nicht in Arbeitsstellung", sigReady: "Bereit", sigDone: "Fertig", sigNoChange: "Noch keine Änderung …",
  sigChanged: "Geändert: Eingang {list}",
  "sigStep.door": "Tür-Endschalter zuordnen", "sigStep.start": "Start-Taste zuordnen", "sigStep.stop": "Stopp-Taste zuordnen",
  "sigStep.auto_door": "Auto-Tür-Schalter zuordnen", "sigStep.safety": "NOT-AUS zuordnen", "sigStep.focus_up": "Fokus hoch zuordnen",
  "sigStep.focus_down": "Fokus runter zuordnen", "sigStep.custom": "Eigenes Signal zuordnen",
  "sigPrep.door": "Die Tür ganz öffnen und offen lassen. Türweg frei halten. Dann „Bereit“.",
  "sigAct.door": "Jetzt die Tür schließen (Taste Tür). Wenn sie ganz zu ist: „Fertig“.",
  "sigPrep.button": "Nichts drücken. Dann „Bereit“.",
  "sigAct.button": "Jetzt die Taste „{name}“ einmal drücken, etwa eine halbe Sekunde halten, loslassen. Warten, bis die Maschine fertig ist (die Tür kann zu- und wieder auffahren). Dann „Fertig“.",
  "sigPrep.start": "SIC Laser PC muss geschlossen sein und im Portal kein Auftrag geladen. Ausschuss einlegen, Tür-Modus Automatik (blaue Lampe an). Nichts drücken, dann „Bereit“. Nach Start schließt die XL-BOX die Tür und gibt erst dann das Startsignal.",
  "sigPrep.auto_door": "Tür-Modus auf Hand stellen (Modus-Lampe aus). Dann „Bereit“.",
  "sigAct.auto_door": "Jetzt den Wahlschalter nach links drehen: Automatik (blaue Lampe an). Dann „Fertig“.",
  "sigPrep.safety": "NOT-AUS entriegelt lassen. Dann „Bereit“.",
  "sigAct.safety": "Jetzt NOT-AUS drücken und gedrückt lassen. Dann „Fertig“ (danach wieder entriegeln).",
  "sigPrep.switch": "Den Schalter „{name}“ in die eine Stellung bringen. Dann „Bereit“.",
  "sigAct.switch": "Jetzt den Schalter „{name}“ umlegen. Dann „Fertig“.",
  sigNone: "Kein Eingang hat sich geändert. Das Signal geht nicht an die Steuerkarte – die Maschine regelt es selbst. So vermerken?",
  sigNoneSave: "Ja, nicht an der Steuerkarte", sigUnclear: "Mehrere Eingänge haben sich geändert ({list}). Bitte noch einmal, und nur die eine Taste oder Tür bewegen.",
  sigStayed: "Eingang {n} hat sich geändert und ist so geblieben: das ist ein Schalter, keine Taste. Noch einmal versuchen?",
  sigWentBack: "Eingang {n} ist wieder zurückgegangen: das ist eine Taste, kein Schalter. Noch einmal versuchen?",
  sigWhich: "Welcher Eingang ist es?", sigPick: "Eingang {n}",
  sigDoorOne: "Nur Eingang {n} hat sich geändert. Wann – gleich beim Losfahren der Tür oder erst, als sie ganz zu war?",
  sigDoorStart: "Beim Losfahren (Endschalter „offen“)", sigDoorEnd: "Als sie ganz zu war (Endschalter „zu“)",
  sigNormalQ: "In welcher Stellung muss „{name}“ für die normale Arbeit stehen?", sigNormalOn: "EIN", sigNormalOff: "AUS",
  sigNormalNow: "So wie jetzt", sigNormalBefore: "So wie vorher", sigNormalAny: "Egal",
  sigConfirm: "Speichern: {what}", sigSaved: "Gespeichert. Gilt sofort.",
  sigCustomName: "Name des Signals (z. B. Absaugung läuft)", sigCustomKind: "Was ist „{name}“?",
  sigKindButton: "Taste (geht von selbst zurück)", sigKindSwitch: "Schalter (bleibt stehen)",
  sigTravel: "Fahrzeit {s} s",
  "sigwarn.door_not_reopened": "Die Tür ist nach dem Markieren zu geblieben, obwohl der Wahlschalter auf Automatik steht. Der Tastenkasten hat das Ende des Markierens wohl nicht gesehen (Signal „Zyklus läuft“, Einstellung laser.cycle_output_bit). Tür mit der Taste öffnen.",
  "sigwarn.door_stuck": "Die Tür hängt zwischen auf und zu. Nicht in den Türweg greifen. Druckluft (mind. 5 bar) prüfen; blinkt die Modus-Lampe: START quittiert die Störung.",
  "sigwarn.door_fault": "Beide Tür-Endschalter melden gleichzeitig. Endschalter oder Verkabelung prüfen.",
  "sigwarn.auto_door_not_normal": "Tür im Handbetrieb (Modus-Lampe aus): Start schließt die Tür nicht. Wahlschalter nach links drehen.",
  "sigwarn.safety_not_normal": "NOT-AUS gedrückt oder Sicherheitskreis offen.",
  "sigwarn.other": "{name}: nicht in Arbeitsstellung.",
});
Object.assign(T.en, {
  "door.closed": "Door closed", "door.open": "Door open", "door.moving": "Door moving", "door.stuck": "Door stuck",
  "door.fault": "Door end switches disagree",
  sigTitle: "Buttons and switches", sigHint: "Which input of the laser controller is which signal. To assign one, press it while the inputs are watched. On the XL-BOX the panel and the door sensors go to the XL-BOX's own controller first; what reaches the laser controller depends on the wiring (the start signal once the door is closed, inputs IN1–IN10 on connector J15). Just try each signal – those that do not arrive are noted as “not on the controller”. Display and lock-out in the portal only – emergency stop and door interlock stay hard-wired.",
  "sig.door_closed": "Door closed (end switch)", "sig.door_open": "Door open (end switch)", "sig.start": "Start button",
  "sig.stop": "Stop button", "sig.auto_door": "Door mode automatic", "sig.safety": "Emergency stop / safety circuit",
  "sig.focus_up": "Column/focus up", "sig.focus_down": "Column/focus down",
  sigInput: "Input", sigState: "Now", sigAssign: "Assign", sigRemove: "Remove", sigCustom: "Custom signal …",
  sigRemoveQ: "Remove the assignment “{name}”?", sigRemoveBody: "Takes effect at once: the portal no longer sees this signal (display, lock-outs, button) until it is assigned again at the machine.",
  sigNotOnBoard: "not on the controller", sigUnassigned: "—", sigActive: "active", sigInactive: "not active",
  sigNotNormal: "not in working position", sigReady: "Ready", sigDone: "Done", sigNoChange: "No change yet …",
  sigChanged: "Changed: input {list}",
  "sigStep.door": "Assign the door end switches", "sigStep.start": "Assign the Start button", "sigStep.stop": "Assign the Stop button",
  "sigStep.auto_door": "Assign the auto door switch", "sigStep.safety": "Assign the emergency stop", "sigStep.focus_up": "Assign Focus up",
  "sigStep.focus_down": "Assign Focus down", "sigStep.custom": "Assign a custom signal",
  "sigPrep.door": "Open the door fully and leave it open. Keep the door's path clear. Then Ready.",
  "sigAct.door": "Now close the door (Door button). When it is fully closed: Done.",
  "sigPrep.button": "Press nothing. Then Ready.",
  "sigAct.button": "Now press “{name}” once, hold it about half a second, release. Wait until the machine is done (the door may close and open again). Then Done.",
  "sigPrep.start": "SIC Laser PC must be closed and no job loaded in the portal. Put scrap in place, door mode automatic (blue lamp on). Press nothing, then Ready. After Start the XL-BOX closes the door and only then gives the start signal.",
  "sigPrep.auto_door": "Set the door mode to manual (mode lamp off). Then Ready.",
  "sigAct.auto_door": "Now turn the selector to the left: automatic (blue lamp on). Then Done.",
  "sigPrep.safety": "Leave the emergency stop released. Then Ready.",
  "sigAct.safety": "Now press the emergency stop and keep it pressed. Then Done (release it afterwards).",
  "sigPrep.switch": "Put the switch “{name}” in one position. Then Ready.",
  "sigAct.switch": "Now flip the switch “{name}”. Then Done.",
  sigNone: "No input changed. The signal does not reach the controller – the machine handles it itself. Note it like that?",
  sigNoneSave: "Yes, not on the controller", sigUnclear: "Several inputs changed ({list}). Please try again and move only the one button or the door.",
  sigStayed: "Input {n} changed and stayed: that is a switch, not a button. Try again?",
  sigWentBack: "Input {n} went back again: that is a button, not a switch. Try again?",
  sigWhich: "Which input is it?", sigPick: "Input {n}",
  sigDoorOne: "Only input {n} changed. When – as the door started to move, or only when it was fully closed?",
  sigDoorStart: "As it started (the “open” end switch)", sigDoorEnd: "When fully closed (the “closed” end switch)",
  sigNormalQ: "Which position must “{name}” be in for normal work?", sigNormalOn: "ON", sigNormalOff: "OFF",
  sigNormalNow: "As it is now", sigNormalBefore: "As it was before", sigNormalAny: "Either",
  sigConfirm: "Save: {what}", sigSaved: "Saved. Applies at once.",
  sigCustomName: "Name of the signal (e.g. extraction running)", sigCustomKind: "What is “{name}”?",
  sigKindButton: "Button (goes back by itself)", sigKindSwitch: "Switch (stays)",
  sigTravel: "travel time {s} s",
  "sigwarn.door_not_reopened": "The door stayed closed after the mark although the selector is on automatic. The button box probably did not see the mark end ('cycle in progress' signal, setting laser.cycle_output_bit). Open the door with its button.",
  "sigwarn.door_stuck": "The door is stuck between open and closed. Keep out of the door's path. Check the compressed air (5 bar min.); if the mode lamp flashes, START acknowledges the fault.",
  "sigwarn.door_fault": "Both door end switches report at once. Check the end switches or wiring.",
  "sigwarn.auto_door_not_normal": "Door in manual mode (mode lamp off): Start will not close the door. Turn the selector to the left.",
  "sigwarn.safety_not_normal": "Emergency stop pressed or safety circuit open.",
  "sigwarn.other": "{name}: not in working position.",
});

const SIG_KNOWN = ["door_closed", "door_open", "start", "stop", "auto_door", "safety", "focus_up", "focus_down"];
let sigRec = null;  // while assigning: {hist: [{t, v}], onEvent}

function doorText(a) {
  if (!a) return t("doorUnknown");
  if (a.door_state) return t("door." + a.door_state);
  return a.door_open == null ? t("doorUnknown") : a.door_open ? t("door_open") : t("door_closed");
}
const sigName = (s) => s.name || t("sig." + s.role);
function sigWarnings(a) {
  return ((a && a.signal_warnings) || []).map((w) => {
    if (T.en["sigwarn." + w]) return t("sigwarn." + w);
    const role = w.replace(/_not_normal$/, "");
    const s = ((a && a.signals) || []).find((x) => x.role === role);
    return tf("sigwarn.other", { name: s ? sigName(s) : role });
  });
}
// The assignment as the settings hold it, from the agent's status.
function sigMap(a) {
  const m = {};
  ((a && a.signals) || []).forEach((s) => {
    m[s.role] = { bit: s.bit, level: s.level, kind: s.kind, normal_active: s.normal_active, name: s.name, travel_s: s.travel_s };
  });
  return m;
}

function drawSignals(a, station) {
  const box = $("#sigBox");
  if (!box) return;
  const sigs = (a && a.signals) || [];
  const byRole = Object.fromEntries(sigs.map((s) => [s.role, s]));
  const roles = [...SIG_KNOWN, ...sigs.map((s) => s.role).filter((r) => !SIG_KNOWN.includes(r))];
  const can = isAdmin() && station && a && ["Idle", "Loaded"].includes(a.state);
  const lamp = (s) => {
    if (!s || s.bit == null) return "";
    if (s.active == null) return "—";
    return `<i class="dot ${s.warn ? "stop" : s.active ? "go" : ""}"></i> ${esc(s.active ? t("sigActive") : t("sigInactive"))}${s.warn ? ` · ${esc(t("sigNotNormal"))}` : ""}`;
  };
  box.innerHTML = `<table class="sigs"><thead><tr><th></th><th>${t("sigInput")}</th><th>${t("sigState")}</th><th></th></tr></thead><tbody>
    ${roles.map((r) => {
      const s = byRole[r];
      const name = s ? sigName(s) : t("sig." + r);
      const bit = !s ? t("sigUnassigned") : s.bit == null ? `<span class="muted">${t("sigNotOnBoard")}</span>` : s.bit;
      const extra = s && s.travel_s ? ` <span class="muted small-text">(${esc(tf("sigTravel", { s: s.travel_s }))})</span>` : "";
      const step = r === "door_open" ? "door" : r === "door_closed" ? "door" : r;
      return `<tr><td>${esc(name)}${extra}</td><td>${bit}</td><td class="sigNow">${lamp(s)}</td><td><div class="row">
        ${can && SIG_KNOWN.includes(r) && r !== "door_open" ? `<button class="small sigLearn" data-step="${esc(step)}">${t("sigAssign")}</button>` : ""}
        ${can && s ? `<button class="small sigDel" data-role="${esc(r)}">${t("sigRemove")}</button>` : ""}</div></td></tr>`;
    }).join("")}</tbody></table>
    ${can ? `<div class="row" style="margin-top:8px"><button class="small" id="sigCustom">${t("sigCustom")}</button></div>` : ""}`;
  box.querySelectorAll(".sigLearn").forEach((b) => (b.onclick = run(() => learnSignal(b.dataset.step))));
  box.querySelectorAll(".sigDel").forEach((b) => (b.onclick = run(async () => {
    const m = sigMap(agent);
    // Takes effect at once (Stop button, door switch, emergency stop): never by a slip of the finger.
    const s = byRole[b.dataset.role];
    const name = s ? sigName(s) : t("sig." + b.dataset.role);
    if (!(await ask({ title: tf("sigRemoveQ", { name }), body: t("sigRemoveBody"), okLabel: t("sigRemove"), danger: true }))) return;
    delete m[b.dataset.role];
    await saveSignals(m);
  })));
  if ($("#sigCustom")) $("#sigCustom").onclick = run(() => learnSignal("custom"));
}

async function saveSignals(m) {
  await api("PUT", "/api/station/io-signals", { signals: m });
  toast(t("sigSaved"));
}

// Per bit: value before, value now, how often it changed and when (ms).
function sigAnalyse(base, hist, exclude) {
  const out = [];
  for (let b = 0; b < 16; b++) {
    if (exclude.includes(b)) continue;
    const b0 = (base >> b) & 1;
    let prev = b0, changes = 0, first = null, last = null;
    hist.forEach((h) => {
      const v = (h.v >> b) & 1;
      if (v !== prev) { changes++; if (first == null) first = h.t; last = h.t; prev = v; }
    });
    if (changes) out.push({ bit: b, base: b0, final: prev, changes, first, last });
  }
  return out;
}

// The window while the button is pressed: shows every input that changed, live.
function sigRecordDialog(title, text, base, exclude) {
  const d = $("#dlg");
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2><p>${esc(text)}</p><p id="recLive" class="muted">${esc(t("sigNoChange"))}</p>
    <div class="row"><button value="" formnovalidate>${t("cancel")}</button><button value="done" class="primary">${t("sigDone")}</button></div></form>`;
  sigRec.onEvent = () => {
    const ch = sigAnalyse(base, sigRec.hist, exclude);
    const el = $("#recLive");
    if (el) el.textContent = ch.length ? tf("sigChanged", { list: ch.map((c) => `${c.bit} (${c.base}→${c.final}, ${c.changes}×)`).join(", ") }) : t("sigNoChange");
  };
  return new Promise((resolve) => {
    d.onclose = () => resolve(d.returnValue === "done");
    d.returnValue = "";
    d.showModal();
  });
}

async function learnSignal(step) {
  const m = sigMap(agent);
  let roles = step === "door" ? ["door_closed", "door_open"] : [step];
  let kind = step === "door" ? "end_switch" : ["auto_door", "safety"].includes(step) ? "switch" : "button";
  let name = step === "custom" ? null : t("sig." + step);
  if (step === "custom") {
    name = await ask({ title: t("sigStep.custom"), body: t("sigCustomName"), input: true });
    if (!name) return;
    name = name.slice(0, 40);
    const k = await ask({ title: t("sigStep.custom"), body: tf("sigCustomKind", { name }),
      choices: [{ value: "button", label: t("sigKindButton") }, { value: "switch", label: t("sigKindSwitch") }] });
    if (!k) return;
    kind = k;
    const slug = name.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 24) || "signal";
    let role = "custom_" + slug, n = 2;
    while (m[role]) role = ("custom_" + slug).slice(0, 30) + "_" + n++;
    roles = [role];
  }
  const title = t("sigStep." + step);
  const prepKey = T.en["sigPrep." + step] ? "sigPrep." + step : kind === "button" ? "sigPrep.button" : "sigPrep.switch";
  const actKey = T.en["sigAct." + step] ? "sigAct." + step : kind === "button" ? "sigAct.button" : "sigAct.switch";
  if (!(await ask({ title, body: tf(prepKey, { name }), okLabel: t("sigReady") }))) return;
  const exclude = Object.entries(m).filter(([r, s]) => !roles.includes(r) && s.bit != null).map(([, s]) => s.bit);
  await api("POST", "/api/station/inputs/watch?seconds=180");
  const base = agent ? agent.inputs : null;
  if (base == null) { toast(t("needIdle"), 4000, true); return; }
  sigRec = { hist: [] };
  let done, hist;
  try {
    done = await sigRecordDialog(title, tf(actKey, { name }), base, exclude);
  } finally {
    hist = sigRec ? sigRec.hist : [];
    sigRec = null;
    api("POST", "/api/station/inputs/watch?seconds=0").catch(() => {});
  }
  if (!done) return;
  const res = sigAnalyse(base, hist, exclude);
  const list = (xs) => xs.map((x) => x.bit).join(", ");
  const pick = async (cands) => {
    if (cands.length === 1) return cands[0];
    const v = await ask({ title, body: t("sigWhich"), choices: cands.map((c) => ({ value: String(c.bit), label: tf("sigPick", { n: c.bit }) })) });
    return v == null ? null : cands.find((c) => String(c.bit) === v);
  };
  const out = {};
  if (!res.length) {
    if (!(await ask({ title, body: t("sigNone"), okLabel: t("sigNoneSave") }))) return;
    roles.forEach((r) => (out[r] = { bit: null, level: 1, kind, name: step === "custom" ? name : null }));
  } else if (step === "door") {
    const moved = res.filter((r) => r.final !== r.base).sort((x, y) => x.first - y.first);
    if (moved.length === 2) {
      const [op, cl] = moved;
      const travel = Math.round((cl.first - op.first) / 10) / 100;
      out.door_open = { bit: op.bit, level: op.base, kind };
      out.door_closed = { bit: cl.bit, level: cl.final, kind, travel_s: travel > 0 && travel <= 60 ? travel : null };
    } else if (moved.length === 1) {
      const c = moved[0];
      const when = await ask({ title, body: tf("sigDoorOne", { n: c.bit }),
        choices: [{ value: "start", label: t("sigDoorStart") }, { value: "end", label: t("sigDoorEnd") }] });
      if (!when) return;
      if (when === "start") out.door_open = { bit: c.bit, level: c.base, kind };
      else out.door_closed = { bit: c.bit, level: c.final, kind };
    } else {
      await ask({ title, body: tf("sigUnclear", { list: list(moved.length ? moved : res) }) });
      return;
    }
  } else if (kind === "button") {
    const cands = res.filter((r) => r.final === r.base && r.changes >= 2);
    if (!cands.length) {
      if (await ask({ title, body: tf("sigStayed", { n: list(res) }), okLabel: t("sigAssign") })) return learnSignal(step);
      return;
    }
    const c = await pick(cands);
    if (!c) return;
    out[roles[0]] = { bit: c.bit, level: 1 - c.base, kind, name: step === "custom" ? name : null };
  } else {
    const cands = res.filter((r) => r.final !== r.base);
    if (!cands.length) {
      if (await ask({ title, body: tf("sigWentBack", { n: list(res) }), okLabel: t("sigAssign") })) return learnSignal(step);
      return;
    }
    const c = await pick(cands);
    if (!c) return;
    let normal = null;
    if (step === "safety") normal = false;  // active = pressed / circuit open
    else if (step === "auto_door") {
      const v = await ask({ title, body: tf("sigNormalQ", { name }),
        choices: [{ value: "on", label: t("sigNormalOn") }, { value: "off", label: t("sigNormalOff") }] });
      if (!v) return;
      normal = v === "on";
    } else {
      const v = await ask({ title, body: tf("sigNormalQ", { name }),
        choices: [{ value: "now", label: t("sigNormalNow") }, { value: "before", label: t("sigNormalBefore") }, { value: "any", label: t("sigNormalAny") }] });
      if (!v) return;
      normal = v === "any" ? null : v === "now";
    }
    out[roles[0]] = { bit: c.bit, level: c.final, kind, normal_active: normal, name: step === "custom" ? name : null };
  }
  const what = Object.entries(out).map(([r, s]) => `${step === "custom" ? name : t("sig." + r)} = ${s.bit == null ? t("sigNotOnBoard") : t("sigInput") + " " + s.bit}`).join("; ");
  if (!(await ask({ title, body: tf("sigConfirm", { what }), okLabel: t("save") }))) return;
  await saveSignals({ ...sigMap(agent), ...out });
}

async function saveSettings(changes) {
  await api("PUT", "/api/settings", { changes });
  toast(t("savedRestart"), 8000);
}

async function viewStation() {
  const here = current;
  const s = await api("GET", "/api/station");
  const users = isAdmin() ? await api("GET", "/api/users") : [];
  if (s.agent !== undefined) stationInfo(s);
  if (left(here)) return;  // the agent's answer was slow and the user went on
  stopAllCams();  // drawn again on the same page (role changed, user created): end its live pictures first
  const main = $("#main");
  const station = s.is_station;
  let baseline = null;  // inputs when the page opened (or "Start again"): changes are outlined

  // Setting up is folded, except while the door is not set up yet: that comes first.
  const setup = !!(agent && !agent.door_seen);
  main.innerHTML = `<div class="grid2">
      <div><div class="card" id="laserBox"></div><div class="card" id="boardBox"></div></div>
      <div class="card"><h2>${t("testPanel")}</h2><div class="test-steps">
        <div><h3>${t("testJob")}</h3><p class="muted small-text">${t("testJobHint")}</p>
          <button id="testJob" ${station ? "" : "disabled"}>${t("testJob")}</button>${station ? "" : ` <span class="muted small-text">${t("onlyStationHere")}</span>`}</div>
        <div><h3>${t("door")}</h3><div id="doorBox"></div></div></div></div></div>
    <div class="card" id="camBox"></div>
    <details class="card more" ${setup ? "open" : ""}><summary><h2>${t("ioPanel")}</h2></summary><div class="test-steps">
        <div><h3>${t("sigTitle")}</h3><p class="muted small-text">${t("sigHint")}</p><div id="sigBox"></div></div>
        <div><h3>${t("inputs")}</h3><p class="muted small-text">${t("inputsHint")}</p><div id="bitsBox"></div></div>
        ${isAdmin() ? `<div><h3>${t("outputs")}</h3><p class="muted small-text">${t("outputsHint")}</p>
          <div class="row"><label>${t("outputBit")} <select id="outBit">${[...Array(16).keys()].map((i) => `<option>${i}</option>`).join("")}</select></label>
          <label>${t("duration")} <select id="outMs">${[300, 500, 1000, 2000].map((m) => `<option value="${m}" ${m === 500 ? "selected" : ""}>${m} ms</option>`).join("")}</select></label>
          <button id="outGo" ${station ? "" : "disabled"}>${t("pulse")}</button></div>
          <div id="outNow" style="margin-top:10px"></div></div>` : ""}
      </div></details>
    ${isAdmin() ? `<details class="card more"><summary><h2>${t("burnTitle")}</h2></summary><div id="burnBox"></div></details>` : ""}
    <details class="card more"><summary><h2>${t("details")}</h2></summary><div id="techBox"></div></details>
    ${isAdmin() ? `<div class="card"><h2>${t("users")}</h2><table><thead><tr><th>${t("user")}</th><th>${t("role")}</th><th></th></tr></thead><tbody>
      ${users.map((u) => `<tr${u.active ? "" : ' class="off"'}><td>${esc(u.username)}${u.active ? "" : ` <span class="badge b-Cancelled">${t("userOff")}</span>`}</td>
        <td><select class="uRole" data-id="${u.id}" aria-label="${t("role")} ${esc(u.username)}">${USER_ROLES.map((r) => `<option value="${r}" ${r === u.role ? "selected" : ""}>${esc(t("roleName." + r))}</option>`).join("")}</select></td>
        <td><button class="small uAct" data-id="${u.id}" data-name="${esc(u.username)}" data-on="${u.active ? 0 : 1}">${u.active ? t("userDisable") : t("userEnable")}</button></td></tr>`).join("")}</tbody></table>
      <p class="muted small-text">${t("userOffHint")}</p>
      <form id="nu" class="row" style="margin-top:12px"><input name="u" placeholder="${t("user")}" aria-label="${t("user")}" required>
      <input name="p" type="password" placeholder="${t("password")}" aria-label="${t("password")}" minlength="8" required>
      <select name="r" aria-label="${t("role")}">${USER_ROLES.map((r) => `<option value="${r}" ${r === "operator" ? "selected" : ""}>${esc(t("roleName." + r))}</option>`).join("")}</select><button>${t("create")}</button></form></div>` : ""}`;

  camStationCard(station);

  const drawLaser = (a) => {
    const state = a ? a.state : "unreachable";
    const why = state === "Error" || !a ? explainError(a) : state === "Offline" ? offlineText(a) : "";
    $("#laserBox").innerHTML = `<h2>${t("laserPanel")}</h2>
      <div class="state-big">${towerHtml()}<div><b class="st-${esc(state)}">${esc(stLabel(state))}</b>
        <span class="muted">${a && a.job ? esc(t("template")) + ": " + esc(a.job.template) : ""}</span></div></div>
      ${why ? `<div class="warn ${state === "Error" || !a ? "bad" : ""}">${esc(why)}</div>` : ""}
      ${a && a.stop_supported === false ? `<div class="warn bad">${t("noStop")}</div>` : ""}
      <div class="row">
        ${a && ["Error", "Offline"].includes(state) ? `<button id="sReconnect" class="primary" ${station ? "" : "disabled"}>${state === "Error" ? t("reconnect") : t("connectShort")}</button>` : ""}
        ${a && !["Error", "Offline", "Marking"].includes(state) && isAdmin() ? `<button id="sRelease">${t("release")}</button>` : ""}
      </div>`;
    setTower($("#laserBox .tower"), state);
    if ($("#sReconnect")) $("#sReconnect").onclick = reconnect;
    if ($("#sRelease")) $("#sRelease").onclick = run(releaseLaser);
  };

  const drawDoor = (a) => {
    const door = a ? a.door_open : null;
    $("#doorBox").innerHTML = `<div class="doorstate"><i class="dot ${door === false ? "go" : door ? "stop" : ""}"></i>
        ${esc(doorText(a))}</div>
      ${a && !a.door_seen ? `<p class="muted small-text">${t("doorNoInput")}</p>` : ""}
      ${a && a.door_close_supported ? `<button id="sDoor" ${station && ["Idle", "Loaded", "Preview"].includes(a.state) ? "" : "disabled"}>${t("closeDoor")}</button>`
        : `<p class="muted small-text">${t("noDoorOut")}</p>`}`;
    if ($("#sDoor")) $("#sDoor").onclick = run(() => api("POST", "/api/door/close"));
  };

  const drawOutputs = (a) => {
    if (!$("#outNow")) return;
    const v = a ? a.outputs : null;
    const ok = station && a && ["Idle", "Loaded", "Preview"].includes(a.state);
    $("#outNow").innerHTML = `<div class="row"><span>${t("outputsNow")}: <span class="val">${v == null ? "—" : v.toString(2).padStart(16, "0")}</span></span>
        <button id="outOff" class="danger" ${ok ? "" : "disabled"}>${t("outputsOff")}</button></div>
      <p class="muted small-text">${t("outputsOffHint")}</p>`;
    $("#outOff").onclick = run(async () => {
      if (!(await ask({ title: t("outputsOff"), body: t("outputsOffConfirm"), okLabel: t("outputsOff"), danger: true }))) return;
      const r = await api("POST", "/api/station/outputs/off");
      toast(tf("outputsOffDone", { v: r.outputs == null ? "—" : r.outputs.toString(2).padStart(16, "0") }));
    });
  };

  const drawBits = (a) => {
    const v = a ? a.inputs : null;
    if (v == null) { $("#bitsBox").innerHTML = `<p class="muted">${t("needIdle")}</p>`; return; }
    if (baseline == null) baseline = v;
    const changed = [...Array(16).keys()].filter((b) => ((v ^ baseline) >> b) & 1);
    $("#bitsBox").innerHTML = `<div class="bits" role="img" aria-label="${t("inputs")} ${v.toString(2).padStart(16, "0")}">
        ${[...Array(16).keys()].map((b) => `<div class="${(v >> b) & 1 ? "on" : ""}${changed.includes(b) ? " changed" : ""}${a.door_open != null && b === a.door_input_bit ? " door" : ""}"><span></span>${b}</div>`).join("")}</div>
      <div class="row" style="margin-top:10px"><button id="bitsBase" class="small">${t("baseline")}</button>
        ${changed.length === 1 && isAdmin() && station ? `<button id="bitDoor" class="small primary">${tf("useAsDoor", { n: changed[0] })}</button>` : ""}</div>`;
    $("#bitsBase").onclick = () => { baseline = v; drawBits(a); };
    if ($("#bitDoor")) $("#bitDoor").onclick = run(async () => {
      const bit = changed[0];
      const open = await ask({ title: tf("useAsDoor", { n: bit }), body: t("doorNowOpen"),
        choices: [{ value: "open", label: t("doorIsOpen"), cls: "primary" }, { value: "closed", label: t("doorIsClosed"), cls: "primary" }] });
      if (!open) return;
      const now = (v >> bit) & 1;
      await saveSettings({ "laser.door_input_bit": bit, "laser.door_open_level": open === "open" ? now : 1 - now });
    });
  };

  const drawTech = (a) => {
    $("#techBox").innerHTML = `<div class="grid2"><table class="kv">
      ${a ? `<tr><th>State</th><td>${esc(a.state)}</td></tr><tr><th>Driver</th><td>${esc(a.driver)}</td></tr>
        <tr><th>${t("version")}</th><td>${esc(a.version)}</td></tr>
        <tr><th>Inputs</th><td><span class="val">${a.inputs == null ? "—" : a.inputs.toString(2).padStart(16, "0")}</span></td></tr>
        <tr><th>Outputs</th><td><span class="val">${a.outputs == null ? "—" : a.outputs.toString(2).padStart(16, "0")}</span></td></tr>
        <tr><th>Driver process</th><td>${a.driver_process ? `pid ${esc(a.driver_process.pid || "—")}, ${a.driver_process.starts} started` : "in-process"}</td></tr>
        <tr><th>Stop</th><td>${a.stop_supported === false ? "—" : "lmc1_StopMark"}</td></tr>
        <tr><th>Last error</th><td>${a.last_error ? esc(a.last_error.call + " " + a.last_error.code + ": " + a.last_error.message) : "—"}</td></tr>`
        : `<tr><th>Agent</th><td class="err">${esc(s.agent_error)}</td></tr>`}</table>
      <table class="kv"><tr><th>${t("portal")}</th><td>${esc(s.portal_version)}</td></tr>
        <tr><th>Source</th><td>${esc(s.source)}</td></tr><tr><th>Open attempts</th><td>${s.dangling_attempts}</td></tr>
        <tr><th>Client</th><td>${s.is_station ? t("station") : t("office")}</td></tr></table></div>`;
  };

  const drawBoard = (a) => {
    const b = (a && a.board) || null;
    const f = s.field || {};
    const yesNo = (v) => (v == null ? "—" : v ? t("yes") : t("no"));
    const fieldOff = b && b.field_mm && f.w && (Math.abs(b.field_mm - f.w) > 0.5 || Math.abs(b.field_mm - f.h) > 0.5);
    const idle = a && ["Idle", "Loaded"].includes(a.state);
    $("#boardBox").innerHTML = `<h2>${t("boardTitle")}</h2>
      ${!b ? `<p class="muted">${t("boardUnknown")}</p>` : `<table class="kv">
        <tr><th>${t("boardReady")}</th><td class="${b.laser_ready === false ? "warnval" : ""}">${yesNo(b.laser_ready)}${a.require_laser_ready ? ` <span class="muted small-text">(${t("boardReadyRequired")})</span>` : ""}</td></tr>
        <tr><th>${t("boardField")}</th><td class="${fieldOff ? "warnval" : ""}">${b.field_mm ? fmtMm(b.field_mm) + " mm" : "—"}
          <span class="muted small-text">${esc(tf("boardFieldSet", { w: fmtMm(f.w), h: fmtMm(f.h) }))}</span></td></tr>
        <tr><th>${t("boardType")}</th><td>${b.board_type == null ? "—" : esc(b.board_type)}</td></tr>
        <tr><th>${t("boardSn")}</th><td>${b.card_sn == null ? "—" : esc(b.card_sn)}</td></tr>
        <tr><th>${t("boardDemo")}</th><td class="${b.demo ? "warnval" : ""}">${yesNo(b.demo)}</td></tr>
        <tr><th>${t("boardFonts")}</th><td>${s.fonts == null ? "—" : esc(s.fonts)}</td></tr></table>`}
      ${b && b.laser_ready === false ? `<div class="warn bad">${t("boardNotReady")}</div>` : ""}
      ${b && b.demo ? `<div class="warn bad">${t("boardDemoWarn")}</div>` : ""}
      ${fieldOff ? `<div class="warn">${esc(tf("boardFieldOff", { b: fmtMm(b.field_mm), w: fmtMm(f.w), h: fmtMm(f.h) }))}</div>` : ""}
      <div class="row"><button id="bdRefresh" class="small" ${idle ? "" : "disabled"}>${t("boardRefresh")}</button>
        ${isAdmin() ? `<button id="bdFonts" class="small" ${idle ? "" : "disabled"}>${t("boardFontsRead")}</button>` : ""}</div>`;
    $("#bdRefresh").onclick = run(() => api("POST", "/api/station/board"));
    if ($("#bdFonts")) $("#bdFonts").onclick = run(async () => {
      const r = await api("POST", "/api/station/fonts");
      s.fonts = r.fonts.length;
      toast(tf("boardFontsDone", { n: r.fonts.length }));
      drawBoard(agent);
    });
  };

  // Test burns: what each kind asks for, with defaults (mm, ms).
  const BURNS = { line: [["x1", -5], ["y1", 0], ["x2", 5], ["y2", 0], ["pen", 0]], point: [["x", 0], ["y", 0], ["ms", 20], ["pen", 0]],
    crosses: [["n", 3], ["pitch", 20], ["half", 2]], check_lines: [] };
  let burnKind = "line";
  const burnVals = {};
  const drawBurn = (a) => {
    if (!$("#burnBox")) return;
    const kinds = ((a && a.burn_kinds) || Object.keys(BURNS)).filter((k) => BURNS[k]);
    const door = a ? a.door_open : null;  // null: no door input set, the agent refuses
    const ok = station && a && ["Idle", "Loaded"].includes(a.state) && door === false;
    $("#burnBox").innerHTML = `<p class="muted small-text">${t("burnHint")}</p>
      ${a && !a.door_seen ? `<div class="warn">${t("burnNoDoor")}</div>` : a && door !== false ? `<div class="warn bad">${esc(t("burnDoorOpen") + " " + doorText(a))}</div>` : ""}
      <div class="row"><label>${t("burnKind")} <select id="burnKind">${kinds.map((k) => `<option value="${k}" ${k === burnKind ? "selected" : ""}>${t("burn." + k)}</option>`).join("")}</select></label></div>
      <p class="muted small-text">${t("burnHint." + burnKind)}</p>
      <div class="row">${BURNS[burnKind].map(([k, dflt]) => `<label>${t("bp." + k)} <input class="bval" data-k="${k}" type="number" step="any"
        value="${esc(burnVals[burnKind + k] != null ? burnVals[burnKind + k] : dflt)}" style="width:80px"></label>`).join("")}</div>
      <div class="row" style="margin-top:10px"><button id="burnGo" class="danger" ${ok ? "" : "disabled"}>${t("burnGo")}</button>
        <button id="burnStop" class="stop">${t("stop")}</button>
        ${station ? "" : `<span class="muted small-text">${t("onlyStationHere")}</span>`}</div>`;
    $("#burnKind").onchange = () => { burnKind = $("#burnKind").value; drawBurn(agent); };
    $("#burnBox").querySelectorAll(".bval").forEach((el) => (el.onchange = () => { burnVals[burnKind + el.dataset.k] = el.value; }));
    $("#burnStop").onclick = () => run(() => api("POST", "/api/stop"))();
    $("#burnGo").onclick = run(async () => {
      const params = {};
      $("#burnBox").querySelectorAll(".bval").forEach((el) => { params[el.dataset.k] = Number(el.value); });
      if (!(await ask({ title: t("burnTitle"), body: tf("burnConfirm", { what: t("burn." + burnKind) }), okLabel: t("burnGo"), danger: true }))) return;
      const r = await api("POST", "/api/station/test-burn", { kind: burnKind, params });
      if (r.result === "interrupted") toast(t("burnInterrupted"), 8000, true);  // the door opened: not done
      else toast(r.result === "stopped" ? t("burnStopped") : t("burnDone"));
    });
  };

  const burnKey = (a) => (a ? [a.state, a.door_open, a.door_seen, a.door_state, (a.burn_kinds || []).join(",")].join("|") : "-");
  let lastBurn = null;
  current.onAgent = (a) => {
    if (sigRec && a && a.inputs != null) { sigRec.hist.push({ t: performance.now(), v: a.inputs }); if (sigRec.onEvent) sigRec.onEvent(); }
    drawLaser(a); drawDoor(a); drawSignals(a, station); drawBits(a); drawOutputs(a); drawTech(a); drawBoard(a);
    if (burnKey(a) !== lastBurn) { lastBurn = burnKey(a); drawBurn(a); }  // not on every input change: typing would be lost
  };
  current.onAgent(agent);

  $("#testJob").onclick = run(async () => {
    await ensureConnected();
    const job = await api("POST", "/api/station/test-job");
    location.hash = "#/job/" + job.id;
  });
  if ($("#outGo")) $("#outGo").onclick = run(async () => {
    const bit = Number($("#outBit").value), ms = Number($("#outMs").value);
    if (!(await ask({ title: t("outputs"), body: tf("pulseConfirm", { n: bit, ms }), okLabel: t("pulse"), danger: true }))) return;
    await api("POST", `/api/station/outputs/${bit}/pulse?ms=${ms}`);
    const yes = await ask({ title: tf("pulseAsk", { n: bit }), choices: [{ value: "no", label: t("noOther") }, { value: "yes", label: t("yesDoor"), cls: "primary" }] });
    if (yes === "yes") await saveSettings({ "laser.door_close_output_bit": bit, "laser.door_close_pulse_ms": ms });
  });
  // Users are switched off, never deleted: their name stays readable in the history.
  main.querySelectorAll(".uRole").forEach((sel) => (sel.onchange = run(async () => {
    try { await api("PATCH", "/api/users/" + sel.dataset.id, { role: sel.value }); toast(t("saved")); }
    finally { viewStation(); }  // refused (the last admin): show what is stored
  })));
  main.querySelectorAll(".uAct").forEach((b) => (b.onclick = run(async () => {
    const on = b.dataset.on === "1";
    if (!on && !(await ask({ title: tf("userDisableQ", { name: b.dataset.name }), body: t("userOffHint"), okLabel: t("userDisable"), danger: true }))) return;
    await api("PATCH", "/api/users/" + b.dataset.id, { active: on });
    viewStation();
  })));
  if ($("#nu")) $("#nu").onsubmit = run(async (e) => {
    e.preventDefault();
    await api("POST", "/api/users", { username: e.target.u.value, password: e.target.p.value, role: e.target.r.value, language: lang });
    viewStation();
  });
}
T.de.version = "Version"; T.en.version = "Version";
Object.assign(T.de, {
  yes: "ja", no: "nein",
  testModeBar: "TESTMODUS: ohne Steuerkarte, es wird nichts gelasert",
  boardTitle: "Laser und Steuerkarte", boardUnknown: "Unbekannt: Laser nicht verbunden.", boardReady: "Laserquelle bereit",
  boardReadyRequired: "ohne „bereit“ wird nicht gelasert", boardField: "Linsenfeld (Steuerkarte)", boardFieldSet: "Einstellung {w} × {h} mm",
  boardType: "Kartentyp", boardSn: "Karten-Nr.", boardDemo: "Demo-Modus (ohne Lizenz)", boardFonts: "Schriften in SIC Laser PC",
  boardNotReady: "Die Laserquelle meldet „nicht bereit“ (Schlüsselschalter, Not-Aus, Aufwärmen?).",
  boardDemoWarn: "Die DLL läuft im Demo-Modus: der Laser feuert womöglich nicht. Dongle bzw. Lizenz von SIC Laser PC prüfen.",
  boardFieldOff: "Die Steuerkarte meldet ein Linsenfeld von {b} mm, eingestellt sind {w} × {h} mm (laser.field_width_mm / field_height_mm). Die Lagehinweise der Vorlagen rechnen mit der Einstellung.",
  boardRefresh: "Neu lesen", boardFontsRead: "Schriften neu lesen", boardFontsDone: "{n} Schriften gelesen.",
  burnTitle: "Testbrand", burnHint: "Zum Einrichten: ein Muster ohne Vorlage, auf Ausschuss. Wird im Änderungsprotokoll vermerkt, nicht im Markierprotokoll.",
  burnKind: "Muster", "burn.line": "Linie", "burn.point": "Punkt", "burn.crosses": "Kreuze (Feldmaßstab)", "burn.check_lines": "Prüfmuster der DLL",
  "burnHint.line": "Eine Linie mit dem Stift der geladenen Vorlage (ohne Vorlage: der zuletzt geladenen Datei). Nachmessen.",
  "burnHint.point": "Ein Punkt; die Zeit in ms. Mit dem Stift der geladenen Vorlage.",
  "burnHint.crosses": "n × n Kreuze im Abstand mm um die Feldmitte, Armlänge mm. Abstände nachmessen: so prüft man den Maßstab des Linsenfelds. Nutzt die Parameter „Default“ von SIC Laser PC.",
  "burnHint.check_lines": "Das eingebaute Prüfmuster über das ganze Feld. Ohne die Lizenzfunktion der DLL passiert nichts.",
  "bp.x1": "x1", "bp.y1": "y1", "bp.x2": "x2", "bp.y2": "y2", "bp.x": "x", "bp.y": "y", "bp.ms": "Zeit ms", "bp.pen": "Stift",
  "bp.n": "je Reihe", "bp.pitch": "Abstand mm", "bp.half": "Arm mm",
  burnGo: "Testbrand starten", burnConfirm: "{what} jetzt lasern? Ausschuss eingelegt, Tür zu?", burnDone: "Testbrand fertig.", burnStopped: "Testbrand gestoppt.", burnInterrupted: "Testbrand unterbrochen: die Tür ging auf. Teil prüfen, dann neu starten.",
  burnNoDoor: "Testbrand gesperrt: kein Tür-Eingang eingestellt. Erst bei „Anschlüsse einrichten“ → „Eingänge“ die Tür finden und speichern.",
  burnDoorOpen: "Testbrand gesperrt: die Tür ist offen.",
});
Object.assign(T.en, {
  yes: "yes", no: "no",
  testModeBar: "TEST MODE: no controller board, nothing is marked",
  boardTitle: "Laser and controller board", boardUnknown: "Unknown: laser not connected.", boardReady: "Laser source ready",
  boardReadyRequired: "no marking without “ready”", boardField: "Lens field (board)", boardFieldSet: "setting {w} × {h} mm",
  boardType: "Board type", boardSn: "Board no.", boardDemo: "Demo mode (no licence)", boardFonts: "Fonts in SIC Laser PC",
  boardNotReady: "The laser source reports “not ready” (key switch, emergency stop, warming up?).",
  boardDemoWarn: "The DLL runs in demo mode: the laser may not fire. Check SIC Laser PC's dongle or licence.",
  boardFieldOff: "The board reports a {b} mm lens field; the setting is {w} × {h} mm (laser.field_width_mm / field_height_mm). The templates' layout notes use the setting.",
  boardRefresh: "Read again", boardFontsRead: "Read fonts again", boardFontsDone: "{n} fonts read.",
  burnTitle: "Test burn", burnHint: "For setting up: a pattern without a template, on scrap. Noted in the change log, not the mark log.",
  burnKind: "Pattern", "burn.line": "Line", "burn.point": "Point", "burn.crosses": "Crosses (field scale)", "burn.check_lines": "DLL check pattern",
  "burnHint.line": "One line with the pen of the loaded template (none loaded: of the file loaded last). Measure it.",
  "burnHint.point": "One point; time in ms. With the pen of the loaded template.",
  "burnHint.crosses": "n × n crosses, pitch mm apart around the field centre, arm length mm. Measure the distances to check the lens field's scale. Uses SIC Laser PC's “Default” parameters.",
  "burnHint.check_lines": "The built-in check pattern over the whole field. Without the DLL's licence feature nothing happens.",
  "bp.x1": "x1", "bp.y1": "y1", "bp.x2": "x2", "bp.y2": "y2", "bp.x": "x", "bp.y": "y", "bp.ms": "time ms", "bp.pen": "pen",
  "bp.n": "per row", "bp.pitch": "pitch mm", "bp.half": "arm mm",
  burnGo: "Start test burn", burnConfirm: "Mark {what} now? Scrap in place, door shut?", burnDone: "Test burn done.", burnStopped: "Test burn stopped.", burnInterrupted: "Test burn interrupted: the door opened. Check the part, then start again.",
  burnNoDoor: "Test burn locked: no door input set. First find the door under Set up the wiring → Inputs and save it.",
  burnDoorOpen: "Test burn locked: the door is open.",
});

/* ------------------------------------------------------------ logs (admins: debugging) */

Object.assign(T.de, {
  "nav.logs": "Protokolle", logsTitle: "Protokolldateien", logsHint: "Zur Fehlersuche: was Portal, Agent und Laser-DLL "
    + "aufgeschrieben haben. Neueste Einträge oben. Passwörter und Schlüssel sind ausgeblendet.",
  logFile: "Datei", logLevel: "Stufe", logAll: "alles", logWarn: "Warnungen und Fehler", logErr: "nur Fehler",
  logSearch: "Suchen …", logLines: "Einträge", logLive: "Live", logDownload: "Ganze Datei herunterladen",
  logNone: "Keine Protokolldateien gefunden.", logEmpty: "Keine Einträge (mit diesem Filter).",
  logPartial: "Nur das Ende der Datei durchsucht (die letzten 4 MB).", logRotated: "ältere Datei",
  "log.portal": "Portal (Webseiten, Datenbank, Verbindung zum Agenten)", "log.agent": "Agent (Laserzustand, Fehler, Verbinden)",
  "log.dll_calls": "Jeder Aufruf der Laser-DLL mit Ergebnis", "log.dll_trace": "DLL-Aufrufe vor dem Start (bei Hängern)",
  "log.startup": "Warum das Programm nicht startete", "log.other": "",
  "log.portal_console": "Alles, was das Portal-Fenster zeigte", "log.agent_console": "Alles, was der Agent im Fenster zeigte",
  "log.crash": "Speicherauszug, wenn der Prozess abstürzte",
  repTitle: "Absturzberichte", repHint: "Was abgestürzt ist, mit Zeit und Ablauf. Kopieren und selbst verschicken (Mail, Chat, Ticket) – die Protokolle dazu als ZIP.",
  repNone: "Keine Absturzberichte.", repWaiting: "wartet", repSent: "gesendet", repCopy: "Kopieren", repCopyAll: "Alle wartenden kopieren",
  repZip: "Protokolle als ZIP", repZipCam: "ZIP mit Kamerabildern ({mb} MB)", repMail: "Als E-Mail öffnen", repCopied: "Bericht kopiert – jetzt einfügen, wo er hin soll.",
  repCopyHand: "Kopieren ging nicht automatisch: der Text ist markiert, mit Strg+C kopieren.", repGoesTo: "Geht automatisch an",
  repNoWay: "Kein Weg zum automatischen Senden eingerichtet (Einstellungen → report).", repShow: "Zeigen", repMore: "weitere",
});
Object.assign(T.en, {
  "nav.logs": "Logs", logsTitle: "Log files", logsHint: "For finding faults: what the portal, the agent and the laser DLL "
    + "wrote down. Newest entries first. Passwords and keys are hidden.",
  logFile: "File", logLevel: "Level", logAll: "everything", logWarn: "warnings and errors", logErr: "errors only",
  logSearch: "Search …", logLines: "Entries", logLive: "Live", logDownload: "Download the whole file",
  logNone: "No log files found.", logEmpty: "No entries (with this filter).",
  logPartial: "Only the end of the file was searched (the last 4 MB).", logRotated: "older file",
  "log.portal": "Portal (pages, database, connection to the agent)", "log.agent": "Agent (laser state, faults, connecting)",
  "log.dll_calls": "Every laser DLL call with its result", "log.dll_trace": "DLL calls before they start (for hangs)",
  "log.startup": "Why the program did not start", "log.other": "",
  "log.portal_console": "Everything the portal's window showed", "log.agent_console": "Everything the agent showed in the window",
  "log.crash": "Stack dump when the process crashed",
  repTitle: "Crash reports", repHint: "What crashed, with time and course. Copy and send them yourself (mail, chat, ticket) – the logs with them as a zip.",
  repNone: "No crash reports.", repWaiting: "waiting", repSent: "sent", repCopy: "Copy", repCopyAll: "Copy all waiting",
  repZip: "Logs as zip", repZipCam: "Zip with camera pictures ({mb} MB)", repMail: "Open as email", repCopied: "Report copied – paste it where it should go.",
  repCopyHand: "Copying did not work by itself: the text is selected, copy it with Ctrl+C.", repGoesTo: "Sent by itself to",
  repNoWay: "No way of sending set up (Settings → report).", repShow: "Show", repMore: "more",
});

const fmtBytes = (n) => (n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(0) + " KB" : (n / 1048576).toFixed(1) + " MB");

/* Copy text. navigator.clipboard only works on https or at the laser PC (127.0.0.1); from an office
   PC on http the old way through a selected text field. False: the caller shows the text to copy by hand. */
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; }
  } catch (e) { /* fall back */ }
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.style.cssText = "position:fixed;top:0;left:0;opacity:0";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  ta.remove();
  return ok;
}

/* Logs > Crash reports: every report, waiting or sent, to copy and send by hand any way. */
async function reportsCard(box) {
  const r = await api("GET", "/api/reports");
  if (!box.isConnected) return;
  const waiting = r.reports.filter((x) => x.state === "waiting");
  const SHOW = 10;
  const row = (x) => `<tr><td class="nowrap">${fmtTime(x.time)}</td><td>${esc(x.process || "")}</td>
      <td>${esc(x.title)}</td>
      <td><span class="badge ${x.state === "sent" ? "b-Marked" : "b-Open"}">${t(x.state === "sent" ? "repSent" : "repWaiting")}</span></td>
      <td class="nowrap"><button class="small" data-copy="${esc(x.id)}">${t("repCopy")}</button>
        <button class="small" data-mail="${esc(x.id)}" title="${esc(t("repMail"))}">✉</button></td></tr>`;
  box.innerHTML = `<div class="head"><h2>${t("repTitle")}</h2><span class="muted">${t("repHint")}</span>
      ${waiting.length > 1 ? `<button class="small" id="repAll">${t("repCopyAll")}</button>` : ""}
      <a class="btn" href="/api/reports/logs.zip">${t("repZip")}</a>
      ${r.pictures_bytes ? `<a class="btn" id="repZipCam" href="/api/reports/logs.zip?pictures=true">${esc(tf("repZipCam", { mb: Math.ceil(r.pictures_bytes / 1048576) }))}</a>` : ""}</div>
    <p class="muted small-text">${r.targets ? `${t("repGoesTo")}: ${esc(r.targets)}` : t("repNoWay")}</p>
    ${r.reports.length ? `<table>${r.reports.slice(0, SHOW).map(row).join("")}</table>
      ${r.reports.length > SHOW ? `<details><summary>${r.reports.length - SHOW} ${t("repMore")}</summary><table>${r.reports.slice(SHOW).map(row).join("")}</table></details>` : ""}`
      : `<p class="muted">${t("repNone")}</p>`}
    <textarea id="repText" readonly hidden style="width:100%;height:240px;margin-top:8px;font-family:monospace;font-size:12px"></textarea>`;
  const fetchText = async (ids) => api("GET", "/api/reports/text?ids=" + encodeURIComponent(ids.join(",")));
  const copy = run(async (ids) => {
    const m = await fetchText(ids);
    const text = m.subject + "\n\n" + m.text;
    if (await copyText(text)) { toast(t("repCopied")); return; }
    const ta = $("#repText");  // copied by hand: shown and selected
    ta.hidden = false;
    ta.value = text;
    ta.focus();
    ta.select();
    toast(t("repCopyHand"), 7000);
  });
  box.querySelectorAll("[data-copy]").forEach((b) => (b.onclick = () => copy([b.dataset.copy])));
  box.querySelectorAll("[data-mail]").forEach((b) => (b.onclick = run(async () => {
    // The mail program with subject and text; a mailto link cannot carry the zip, and long texts are cut.
    const m = await fetchText([b.dataset.mail]);
    const body = m.text.length > 1800 ? m.text.slice(0, 1800) + "\n…" : m.text;
    location.href = "mailto:?subject=" + encodeURIComponent(m.subject) + "&body=" + encodeURIComponent(body);
  })));
  if ($("#repAll")) $("#repAll").onclick = () => copy(waiting.map((x) => x.id));
}

async function viewLogs() {
  const here = current;
  const data = await api("GET", "/api/logs");
  if (left(here)) return;
  const main = $("#main");
  if (!data.files.length) {
    main.innerHTML = `<div class="card"><h1>${t("logsTitle")}</h1><p class="muted">${t("logNone")}</p>
      <p class="muted small-text">${esc(data.dir)}</p></div><div class="card" id="reports"></div>`;
    reportsCard($("#reports")).catch(() => {});
    return;
  }
  const saved = JSON.parse(localStorage.getItem("logView") || "{}");
  const names = data.files.map((f) => f.name);
  const pick = names.includes(saved.file) ? saved.file : names[0];
  main.innerHTML = `<div class="card"><h1>${t("logsTitle")}</h1><p class="muted">${t("logsHint")}</p>
      <form id="lgf" class="row logbar">
        <label>${t("logFile")} <select id="lgFile">${data.files.map((f) => `<option value="${esc(f.name)}" ${f.name === pick ? "selected" : ""}>
          ${esc(f.name)} – ${fmtBytes(f.size)}${f.rotated ? " (" + t("logRotated") + ")" : ""}</option>`).join("")}</select></label>
        <label>${t("logLevel")} <select id="lgLevel">
          <option value="">${t("logAll")}</option><option value="warning">${t("logWarn")}</option><option value="error">${t("logErr")}</option></select></label>
        <input id="lgQ" type="search" placeholder="${t("logSearch")}" aria-label="${t("logSearch")}">
        <label>${t("logLines")} <select id="lgLines">${[200, 500, 2000].map((n) => `<option>${n}</option>`).join("")}</select></label>
        <label class="row" style="gap:6px"><input type="checkbox" id="lgLive">${t("logLive")}</label>
        <a class="btn" id="lgDl">${t("logDownload")}</a>
      </form>
      <p class="muted small-text" id="lgAbout"></p></div>
    <div class="card" id="reports"></div>
    <div class="card"><pre class="logview" id="lgOut"></pre></div>`;
  reportsCard($("#reports")).catch(() => {});
  if (saved.level) $("#lgLevel").value = saved.level;
  if (saved.lines) $("#lgLines").value = String(saved.lines);

  let seq = 0;
  const load = run(async () => {
    const my = ++seq;
    const file = $("#lgFile").value, level = $("#lgLevel").value, lines = $("#lgLines").value;
    localStorage.setItem("logView", JSON.stringify({ file, level, lines }));
    const p = new URLSearchParams({ lines, level, q: $("#lgQ").value.trim() });
    const r = await api("GET", `/api/logs/${encodeURIComponent(file)}?` + p);
    if (left(here) || my !== seq || !$("#lgOut")) return;  // only the newest answer, only on this page
    const f = data.files.find((x) => x.name === file);
    $("#lgAbout").textContent = [f && t("log." + f.kind), fmtBytes(r.size) + ", " + fmtTime(r.mtime),
      r.partial ? t("logPartial") : ""].filter(Boolean).join(" · ");
    $("#lgDl").href = `/api/logs/${encodeURIComponent(file)}/download`;
    // One block per entry; warnings and errors marked. Text only: the log is never read as HTML.
    $("#lgOut").innerHTML = r.entries.length ? r.entries.map((e) => {
      const head = e.split("\n", 1)[0];
      const cls = / (ERROR|CRITICAL) /.test(head) ? "lerr" : / WARNING /.test(head) ? "lwarn" : "";
      return `<div class="${cls}">${esc(e)}</div>`;
    }).join("") : `<span class="muted">${t("logEmpty")}</span>`;
  });
  let timer;
  ["#lgFile", "#lgLevel", "#lgLines"].forEach((s) => ($(s).onchange = load));
  $("#lgQ").oninput = () => { clearTimeout(timer); timer = setTimeout(load, 300); };
  $("#lgf").onsubmit = (e) => { e.preventDefault(); load(); };
  // Live: read again every 3 s while this page is shown (and the tab is visible).
  const tick = () => {
    if (left(here)) return;
    if ($("#lgLive").checked && !document.hidden) load();
    setTimeout(tick, 3000);
  };
  setTimeout(tick, 3000);
  await load();
}

/* ------------------------------------------------------------ settings */

Object.assign(T.de, {
  "nav.settings": "Einstellungen", setChecks: "Prüfungen", setRecheck: "Neu prüfen", setSearch: "Automatisch einrichten",
  setSearchHint: "Sucht MarkEzd.dll auf diesem PC (laufendes SIC Laser PC, Programmordner, C: und D:) und liest Aufrufkonvention und Zeichensatz aus dem SDK-Header. Es ändert sich nichts, bis Sie übernehmen und speichern.",
  setSearchBtn: "Suchen", setSearching: "Suche läuft …", setFound: "Gefundene Ordner", setNone: "MarkEzd.dll wurde auf diesem PC nicht gefunden.",
  setNoSuggest: "Die Einstellungen passen schon zum besten Fund.", setApply: "Übernehmen", setApplyAll: "Alle übernehmen", setSave: "Speichern",
  setCamSize: "Auflösung", setCamSizeOther: "Andere …", setCamSizeHint: "Nach einer Änderung: neu starten, Kamera neu einmessen, leeres Feld neu aufnehmen.",
  setSaved: "Gespeichert – wirkt nach dem Neustart.", setNothing: "Nichts geändert.", setRestart: "Jetzt neu starten", setRestarting: "Startet neu …",
  setOnlyStation: "Ändern geht nur am Laser-PC selbst (Adresse 127.0.0.1).", setUnclear: "noch zu klären",
  setNoFile: "Die Demo hat keine Einstellungsdatei. Einstellungen gibt es im Normalbetrieb (sickshitserver.exe run).", setFile: "Datei",
  setRunning: "läuft gerade", setBest: "bester Fund",
  setOk: "in Ordnung", setReadOnly: "nur lesbar", setUnclearMarked: "Einstellungen noch zu klären (unten markiert)",
  setSearchShort: "Findet MarkEzd.dll und liest den SDK-Header – übernommen wird erst beim Speichern.",
  pickFolder: "Ordner wählen …", pickTitle: "Ordner wählen", pickUp: "Eine Ebene höher", pickThis: "Diesen Ordner wählen",
  pickDrives: "Laufwerke", pickEmpty: "Keine Unterordner.", pickHasDll: "enthält MarkEzd.dll", pickMore: "{n} weitere nicht gezeigt",
  "sec.general": "Allgemein", "sec.laser": "Laser und Steuerkarte", "sec.camera": "Kamera", "sec.station": "Station und Netzwerk",
  "sec.source": "Auftragsquelle", "sec.backup": "Datensicherung", "sec.update": "Programm-Update", "sec.report": "Absturzberichte",
  "sec.security": "Sicherheit", setHelpTap: "Antippen: Erklärung", upOlder: "Ältere Versionen",
  asTitle: "Autostart", asLabel: "Beim Anmelden", asUser: "Windows-Konto", asSave: "Übernehmen",
  "as.off": "Aus", "as.normal": "Beim Anmelden starten, Laser verbinden", "as.defensive": "Beim Anmelden starten, Laser nicht verbinden (defensiv)",
  "asShort.off": "aus", "asShort.normal": "an, Laser wird verbunden", "asShort.defensive": "an, defensiv", "asShort.other": "anderer Start",
  asOther: "Im Autostart-Ordner steht ein anderer Start; „Übernehmen“ ersetzt ihn.",
  asHint: "Gilt ab der nächsten Windows-Anmeldung. Defensiv: SIC Laser PC kann den Laser benutzen, verbunden wird an der Station.",
  asUnavailable: "Nur im installierten Programm unter Windows.",
  upTitle: "Programm-Update", upCurrent: "Diese Version", upCheck: "Nach Updates suchen", upChecking: "Frage GitHub …",
  upLatest: "Neueste auf GitHub", upUpToDate: "aktuell", upNew: "neu", upInstall: "Installieren", upBack: "Zurück zu {v}",
  upSwitch: "Wechseln zu {v}", upReleases: "Versionen auf GitHub", upKept: "Frühere Versionen auf diesem PC", upNoKept: "Noch keine – die laufende Version wird beim ersten Update hier aufbewahrt.",
  upNotes: "Was ist neu", upLast: "Letztes Update", upOk: "erfolgreich", upFailed: "nicht gelungen",
  upAsk: "{kind} auf {v}?", upKindUpdate: "Update", upKindBack: "Zurück", upAskBody: "Das Portal ist etwa eine Minute weg und startet dann als {v} neu. Die Datenbank wird vorher gesichert (data\\backups). Startet {v} nicht, kommt {cur} von selbst zurück.",
  upAskOlder: " Ältere Version: Daten bleiben, aber was nach {v} dazukam, fehlt dort.",
  upAskNoUpdater: " {v} hat noch kein Programm-Update: wieder vor geht dann nur von Hand (Programm beenden, den Inhalt von versions\\{cur} in den Programmordner kopieren).",
  "upStep.start": "Startet …", "upStep.download": "Lädt herunter", "upStep.unpack": "Entpackt", "upStep.check": "Prüft das neue Programm",
  "upStep.keep": "Bewahrt diese Version auf (versions\\)", "upStep.backup": "Sichert die Datenbank", "upStep.restart": "Startet neu als {v} …",
  upWaiting: "Startet neu als {v} – diese Seite lädt von selbst neu, sobald es läuft (bis zu 3 Minuten).", upStillOld: "Es läuft wieder {v}: das Update ist nicht gelungen, siehe „Letztes Update“.",
  upOnlyStation: "Installieren geht nur am Laser-PC selbst (Adresse 127.0.0.1).", upSource: "Quelle",
  setReportTest: "Testnachricht senden", setReportHint: "Absturzberichte: was passiert ist, mit den neuesten Protokollen. Geht auf jedem eingerichteten Weg raus (E-Mail, Webhook, ntfy, Telegram, GitHub, Ordner) – erst speichern.",
  setReportSent: "Testnachricht gesendet an", setReportFailed: "nicht gesendet",
});
Object.assign(T.en, {
  "nav.settings": "Settings", setChecks: "Checks", setRecheck: "Check again", setSearch: "Set up automatically",
  setSearchHint: "Looks for MarkEzd.dll on this PC (running SIC Laser PC, program folders, C: and D:) and reads the calling convention and string type from the SDK header. Nothing changes until you apply and save.",
  setSearchBtn: "Search", setSearching: "Searching …", setFound: "Folders found", setNone: "MarkEzd.dll was not found on this PC.",
  setNoSuggest: "The settings already match the best find.", setApply: "Apply", setApplyAll: "Apply all", setSave: "Save",
  setCamSize: "Resolution", setCamSizeOther: "Other …", setCamSizeHint: "After a change: restart, calibrate the camera again, take the empty field again.",
  setSaved: "Saved – takes effect after the restart.", setNothing: "Nothing changed.", setRestart: "Restart now", setRestarting: "Restarting …",
  setOnlyStation: "Settings can only be changed at the laser PC itself (address 127.0.0.1).", setUnclear: "to confirm",
  setNoFile: "The demo has no settings file. Settings exist in normal operation (sickshitserver.exe run).", setFile: "File",
  setRunning: "running now", setBest: "best find",
  setOk: "OK", setReadOnly: "read-only", setUnclearMarked: "settings still to confirm (marked below)",
  setSearchShort: "Finds MarkEzd.dll and reads the SDK header – nothing changes until you save.",
  pickFolder: "Choose folder …", pickTitle: "Choose a folder", pickUp: "One level up", pickThis: "Choose this folder",
  pickDrives: "Drives", pickEmpty: "No subfolders.", pickHasDll: "holds MarkEzd.dll", pickMore: "{n} more not shown",
  "sec.general": "General", "sec.laser": "Laser and controller board", "sec.camera": "Camera", "sec.station": "Station and network",
  "sec.source": "Source of the orders", "sec.backup": "Backup", "sec.update": "Program update", "sec.report": "Crash reports",
  "sec.security": "Security", setHelpTap: "Tap: explanation", upOlder: "Older versions",
  asTitle: "Autostart", asLabel: "At logon", asUser: "Windows account", asSave: "Apply",
  "as.off": "Off", "as.normal": "Start at logon, connect the laser", "as.defensive": "Start at logon, do not connect the laser (defensive)",
  "asShort.off": "off", "asShort.normal": "on, laser is connected", "asShort.defensive": "on, defensive", "asShort.other": "another start",
  asOther: "The Startup folder holds another start; Apply replaces it.",
  asHint: "Takes effect at the next Windows logon. Defensive: SIC Laser PC can use the laser; connecting is done at the station.",
  asUnavailable: "Only in the installed program on Windows.",
  upTitle: "Program update", upCurrent: "This version", upCheck: "Check for updates", upChecking: "Asking GitHub …",
  upLatest: "Latest on GitHub", upUpToDate: "up to date", upNew: "new", upInstall: "Install", upBack: "Back to {v}",
  upSwitch: "Switch to {v}", upReleases: "Versions on GitHub", upKept: "Earlier versions on this PC", upNoKept: "None yet – the running version is kept here at the first update.",
  upNotes: "What's new", upLast: "Last update", upOk: "succeeded", upFailed: "did not work",
  upAsk: "{kind} to {v}?", upKindUpdate: "Update", upKindBack: "Back", upAskBody: "The portal is gone for about a minute and comes back as {v}. The database is copied first (data\\backups). If {v} does not start, {cur} comes back by itself.",
  upAskOlder: " Older version: the data stays, but what came after {v} is missing there.",
  upAskNoUpdater: " {v} has no program update yet: coming forward again is by hand then (end the program, copy the contents of versions\\{cur} into the program folder).",
  "upStep.start": "Starting …", "upStep.download": "Downloading", "upStep.unpack": "Unpacking", "upStep.check": "Checking the new program",
  "upStep.keep": "Keeping this version (versions\\)", "upStep.backup": "Copying the database", "upStep.restart": "Restarting as {v} …",
  upWaiting: "Restarting as {v} – this page reloads by itself once it runs (up to 3 minutes).", upStillOld: "{v} runs again: the update did not work, see \"Last update\".",
  upOnlyStation: "Installing only works at the laser PC itself (address 127.0.0.1).", upSource: "Source",
  setReportTest: "Send test message", setReportHint: "Crash reports: what happened, with the newest logs. Goes out every way set up (email, webhook, ntfy, Telegram, GitHub, folder) – save first.",
  setReportSent: "Test message sent to", setReportFailed: "not sent",
});

const shown = (v) => (Array.isArray(v) ? v.join(", ") : v == null ? "" : String(v));

function settingInput(it, disabled) {
  const dis = disabled || !it.editable ? "disabled" : "";
  const v = it.value;
  if (it.type === "bool") return `<input type="checkbox" data-key="${esc(it.key)}" ${v ? "checked" : ""} ${dis}>`;
  if (it.choices) return `<select data-key="${esc(it.key)}" ${dis}>${it.choices.map((c) => `<option ${c === v ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
  if (it.type === "dict") return `<code>${esc(JSON.stringify(v))}</code>`;
  const num = ["int", "float", "int?"].includes(it.type);
  const kind = it.secret ? `type="password" autocomplete="new-password"` : num ? `type="number" step="any"` : "";
  return `<input data-key="${esc(it.key)}" ${kind} value="${esc(shown(v))}" ${dis}>`;
}

// "UNCLEAR: folder of SIC Laser PC that holds MarkEzd.dll. Empty = ..." -> "folder of SIC Laser PC that holds MarkEzd.dll"
const plainHelp = (help) => String(help || "").replace(/^UNCLEAR( \([^)]*\))?:\s*/, "");  // the dot says that it is open
const gist = (help) => {
  const s = plainHelp(help);
  const cut = s.search(/\.\s|\.$|;|\s\(/);  // end of the first sentence, not the dot in "MarkEzd.dll"
  return (cut > 0 ? s.slice(0, cut) : s).slice(0, 90).trim();
};

// The picture sizes USB cameras of up to 8 megapixels offer; the 16:9 ones show less of the field, above and below.
const CAM_SIZES = [[3264, 2448], [2592, 1944], [2048, 1536], [1600, 1200], [1280, 960], [800, 600], [640, 480], [1920, 1080], [1280, 720]];

/* camera.width and camera.height as one choice; the two number fields behind it stay what is saved, and
   show for a size that is not in the list. */
function sizeInput(w, h, disabled) {
  const known = CAM_SIZES.some(([a, b]) => a === w.value && b === h.value);
  const opts = CAM_SIZES.map(([a, b]) => `<option value="${a}x${b}" ${a === w.value && b === h.value ? "selected" : ""}>${a} × ${b}${
    a * 9 === b * 16 ? " (16:9)" : ""}</option>`).join("");
  return `<div class="camsize"><select id="camSize" aria-label="${esc(t("setCamSize"))}" ${disabled ? "disabled" : ""}>${opts}
      <option value="" ${known ? "" : "selected"}>${t("setCamSizeOther")}</option></select>
    <span class="own" ${known ? "hidden" : ""}>${settingInput(w, disabled)} × ${settingInput(h, disabled)}</span></div>
    <div class="note">${t("setCamSizeHint")}</div>`;
}

function readInput(el, it) {
  if (it.type === "bool") return el.checked;
  if (it.type === "list") return el.value.split(",").map((s) => s.trim()).filter(Boolean);
  if (it.type === "int?" || it.type === "str?") return el.value.trim() === "" ? null : el.value.trim();
  return el.value;
}

/* Folder picker: the browser cannot hand over a local path, but the settings screen only works at the
   laser PC, so the portal lists that PC's folders. Resolves to the chosen path, or null. */
function pickFolder(start) {
  const d = $("#dlg");
  return new Promise((resolve) => {
    let cur = null;
    const show = run(async (path) => {
      let r;
      try { r = await api("GET", "/api/settings/folders?path=" + encodeURIComponent(path || "")); }
      catch (e) { if (path) { r = await api("GET", "/api/settings/folders?path="); } else throw e; }
      cur = r;
      d.innerHTML = `<h2>${t("pickTitle")}</h2>
        <p class="pickpath"><b>${esc(r.path || t("pickDrives"))}</b>${r.marked ? ` <span class="badge b-Marked">${t("pickHasDll")}</span>` : ""}</p>
        <div class="row" style="margin:0 0 8px;justify-content:flex-start">${r.parent != null ? `<button type="button" class="small" id="pkUp">${t("pickUp")}</button>` : ""}</div>
        <div class="picklist">${r.folders.length ? r.folders.map((f, i) => `<button type="button" data-i="${i}">
            <span>${esc(f.name)}</span>${f.marked ? `<span class="badge b-Marked">MarkEzd.dll</span>` : ""}</button>`).join("")
          : `<p class="muted">${r.error ? esc(r.error) : t("pickEmpty")}</p>`}
          ${r.more ? `<p class="muted small-text">${tf("pickMore", { n: r.more })}</p>` : ""}</div>
        <div class="row"><button type="button" id="pkCancel">${t("cancel")}</button>
          <button type="button" class="primary" id="pkOk" ${r.path ? "" : "disabled"}>${t("pickThis")}</button></div>`;
      d.querySelectorAll(".picklist button").forEach((b) => (b.onclick = () => show(r.folders[b.dataset.i].path)));
      if ($("#pkUp")) $("#pkUp").onclick = () => show(r.parent);
      $("#pkCancel").onclick = () => { d.close(); resolve(null); };
      $("#pkOk").onclick = () => { d.close(); resolve(cur.path); };
    });
    d.onclose = () => resolve(null);
    if (!d.open) d.showModal();
    show(start);
  });
}

async function viewSettings() {
  const here = current;
  const s = await api("GET", "/api/settings");
  if (left(here)) return;
  const main = $("#main");
  if (!s.available) { main.innerHTML = `<div class="card"><p class="muted">${t("setNoFile")}</p></div>`; return; }
  const items = {};
  s.sections.forEach((sec) => sec.items.forEach((it) => (items[it.key] = it)));
  const name = (it) => it.key.split(".").pop();
  // Paths, the connection string and lists get a whole row; short values share one.
  const wide = (it) => it.type === "list" || /(^|_)dir$|file$|connection$/.test(name(it));
  const isDir = (it) => it.editable && /(^|_)dir$/.test(name(it));
  const camH = items["camera.height"], sized = items["camera.width"] && camH;   // both in one choice
  const item = (it) => sized && it === camH ? "" : sized && it.key === "camera.width" ? `<div class="sitem">
      <button type="button" class="helpname" title="${esc(it.help)}" aria-label="${esc(t("setCamSize"))}: ${esc(t("setHelpTap"))}" data-help="${esc(it.key)}">${t("setCamSize")}</button>
      ${sizeInput(it, camH, !s.can_save)}</div>` : `<div class="sitem${wide(it) ? " wide" : ""}">
      <button type="button" class="helpname" title="${esc(it.help)}" aria-label="${esc(name(it))}: ${esc(t("setHelpTap"))}" data-help="${esc(it.key)}">${it.unclear ? `<span class="todo">●</span>` : ""}${esc(name(it))}</button>
      ${isDir(it) ? `<div class="withbtn">${settingInput(it, !s.can_save)}<button type="button" class="pick" data-for="${esc(it.key)}" ${s.can_save ? "" : "disabled"}>${t("pickFolder")}</button></div>`
        : settingInput(it, !s.can_save)}
      ${it.unclear ? `<div class="note gist">${esc(gist(it.help))}</div>` : ""}</div>`;
  const section = (sec) => {
    const edit = sec.items.filter((it) => it.editable), ro = sec.items.filter((it) => !it.editable);
    const todo = sec.items.filter((it) => it.unclear).length;
    return `<div class="card"><details ${sec.section === "laser" ? "open" : ""}><summary><h2>${esc(label("sec.", sec.section))}</h2> <span class="muted small-text">${esc(sec.section)}</span>
        ${todo ? `<span class="count">● ${todo} ${t("setUnclear")}</span>` : ""}</summary>
      ${edit.length ? `<div class="sgrid">${edit.map(item).join("")}</div>` : ""}
      ${sec.section === "report" ? `<div class="head" style="margin-top:10px"><span class="muted">${t("setReportHint")}</span>
        <button type="button" id="reportTest">${t("setReportTest")}</button></div>` : ""}
      ${ro.length ? `<div class="ro">${t("setReadOnly")}: ${ro.map((it) => `<code title="${esc(it.help)}">${esc(name(it))}</code> = ${esc(
        it.type === "dict" ? JSON.stringify(it.value) : shown(it.value))}`).join(" · ")}</div>` : ""}
    </details></div>`;
  };
  main.innerHTML = `<div class="settings">
    <div class="card"><div class="head"><h2>${t("setChecks")}</h2><span class="muted" id="todoCount"></span>
      <button id="recheck">${t("setRecheck")}</button></div><div id="checks" class="checks"></div></div>
    <div class="card" id="upd"></div>
    <div class="card"><div class="head"><h2>${t("setSearch")}</h2><span class="muted">${t("setSearchShort")}</span>
      <button id="search" class="primary" title="${esc(t("setSearchHint"))}">${t("setSearchBtn")}</button></div><div id="found" class="found"></div></div>
    ${s.sections.map(section).join("")}
    <div class="card" id="autost"></div>
    <div class="savebar"><button id="save" class="primary" ${s.can_save ? "" : "disabled"}>${t("setSave")}</button>
      <button id="restart" ${s.can_restart ? "" : "disabled"}>${t("setRestart")}</button>
      ${s.can_save ? `<span class="muted" title="${esc(s.path)}">${t("setFile")}: ${esc(s.path)}</span>` : `<span class="err">${t("setOnlyStation")}</span>`}</div>
  </div>`;

  // The whole explanation of a setting, under it: there is no hovering on a touch screen.
  main.querySelectorAll(".helpname").forEach((b) => (b.onclick = () => {
    const row = b.closest(".sitem"), open = row.querySelector(".fullhelp"), short = row.querySelector(".gist");
    if (short) short.hidden = !open;
    if (open) return open.remove();
    const d = document.createElement("div");
    d.className = "note fullhelp";
    d.textContent = plainHelp(items[b.dataset.help].help);
    row.appendChild(d);
  }));
  const size = $("#camSize");
  if (size) size.onchange = () => {
    size.closest(".camsize").querySelector(".own").hidden = !!size.value;
    if (size.value) size.value.split("x").forEach((v, i) => {
      main.querySelector(`[data-key="camera.${["width", "height"][i]}"]`).value = v;
    });
  };
  const loadChecks = run(async () => {
    const r = await api("GET", "/api/settings/checks");
    if (!$("#checks")) return;  // the page was left (e.g. restart) while checking
    const icon = (c) => (c.ok === true ? `<span class="b-Marked">✓</span>` : c.ok === false ? `<span class="b-Failed">✗</span>` : `<span class="muted">ⓘ</span>`);
    const line = (c) => `<div>${icon(c)} <span class="muted">${esc(c.group)}:</span> ${esc(c.text)}</div>`;
    const todo = r.checks.filter((c) => c.group === "To confirm on site").length;  // marked ● on the settings below
    const rest = r.checks.filter((c) => c.group !== "To confirm on site");
    const ok = rest.filter((c) => c.ok === true), other = rest.filter((c) => c.ok !== true);
    $("#checks").innerHTML = other.map(line).join("")
      + (ok.length ? `<details><summary>✓ ${ok.length} ${t("setOk")}</summary>${ok.map(line).join("")}</details>` : "");
    $("#todoCount").textContent = todo ? `● ${todo} ${t("setUnclearMarked")}` : "";
  });
  loadChecks();
  $("#recheck").onclick = loadChecks;
  updateCard();
  autostartCard();
  if ($("#reportTest")) $("#reportTest").onclick = run(async () => {
    const r = await api("POST", "/api/settings/report-test");
    toast(`${t("setReportSent")} ${r.sent_to}` + (r.failed.length ? ` – ${t("setReportFailed")}: ${r.failed.join("; ")}` : ""),
      r.failed.length ? 15000 : 7000, r.failed.length > 0);
  });

  const setField = (key, value) => {
    const el = main.querySelector(`[data-key="${CSS.escape(key)}"]`);
    if (!el) return;
    if (el.type === "checkbox") el.checked = !!value; else el.value = shown(value);
    el.style.outline = "2px solid var(--accent)";
    const d = el.closest("details");
    if (d) d.open = true;  // show what was filled in
  };
  main.querySelectorAll("button.pick").forEach((b) => (b.onclick = run(async () => {
    const input = main.querySelector(`[data-key="${CSS.escape(b.dataset.for)}"]`);
    const chosen = await pickFolder(input.value.trim());
    if (chosen) setField(b.dataset.for, chosen);
  })));
  $("#search").onclick = run(async () => {
    $("#found").innerHTML = `<p class="muted">${t("setSearching")}</p>`;
    let r;
    try { r = await api("POST", "/api/settings/search"); }
    catch (e) { if ($("#found")) $("#found").innerHTML = `<p class="err">${esc(e.message)}</p>`; throw e; }
    if (!$("#found")) return;
    const cands = r.candidates.map((c, i) => `<tr><td><code>${esc(c.dir)}</code>
        ${i === 0 ? `<span class="badge b-Marked">${t("setBest")}</span>` : ""}${c.running ? ` <span class="badge b-Open">${t("setRunning")}</span>` : ""}</td>
        <td>${esc(c.bits || "?")}-bit</td><td class="muted">${esc(c.sources.join(", "))}</td>
        <td class="muted">${esc(Object.entries(c.hints).map(([k, v]) => k + ": " + v).join(", "))}</td></tr>`).join("");
    const sugg = r.suggestions.map((g, i) => `<tr><td><code>${esc(g.key)}</code></td><td><code>${esc(shown(g.value))}</code></td>
        <td class="muted">${esc(g.why)}</td><td><button class="small apply" data-i="${i}">${t("setApply")}</button></td></tr>`).join("");
    $("#found").innerHTML = !r.candidates.length ? `<p class="err">${t("setNone")}</p>`
      : `<div class="muted" style="margin:8px 0 4px">${t("setFound")}</div><table>${cands}</table>`
        + (r.suggestions.length ? `<table style="margin-top:10px">${sugg}</table><button id="applyAll" class="small" style="margin-top:8px">${t("setApplyAll")}</button>`
          : `<p class="muted">${t("setNoSuggest")}</p>`);
    main.querySelectorAll(".apply").forEach((b) => (b.onclick = () => { const g = r.suggestions[b.dataset.i]; setField(g.key, g.value); }));
    const all = $("#applyAll");
    if (all) all.onclick = () => r.suggestions.forEach((g) => setField(g.key, g.value));
  });

  $("#save").onclick = run(async () => {
    const changes = {};
    main.querySelectorAll("[data-key]").forEach((el) => {
      const it = items[el.dataset.key];
      if (!it || !it.editable) return;
      const v = readInput(el, it);
      if (shown(v) !== shown(it.value)) changes[it.key] = v;
    });
    if (!Object.keys(changes).length) { toast(t("setNothing")); return; }
    await api("PUT", "/api/settings", { changes });
    toast(`${t("setSaved")} (${Object.keys(changes).join(", ")})`, 7000);
    await viewSettings();
    const r = $("#restart");
    if (r && !r.disabled) r.classList.add("primary");
  });
  $("#restart").onclick = run(async () => {
    const busy = agent && agent.state === "Marking";
    if (!(await ask({ title: t("restartQ"), body: busy ? t("restartBusy") : t("restartBody"), okLabel: t("setRestart"), danger: busy }))) return;
    await api("POST", "/api/restart");
    current = {};
    main.innerHTML = `<div class="card"><p>${t("setRestarting")}</p></div>`;
    const t0 = Date.now();
    const wait = async () => {
      try { await fetch("/api/me"); if (Date.now() - t0 > 3000) { location.reload(); return; } } catch (e) { /* still down */ }
      setTimeout(wait, 1000);
    };
    setTimeout(wait, 2500);
  });
}

/* Settings > Autostart: start at logon of this Windows account; defensive = without connecting the laser. */
async function autostartCard() {
  const box = $("#autost");
  if (!box) return;
  const here = current;
  let a;
  try { a = await api("GET", "/api/autostart"); }
  catch (e) { box.innerHTML = `<h2>${t("asTitle")}</h2><p class="err">${esc(e.message)}</p>`; return; }
  if (left(here) || !$("#autost")) return;
  // A section like the settings' own (laser, station, ...): closed until opened, open after a change.
  const wasOpen = !!box.querySelector("details[open]");
  const frame = (count, body) => `<details ${wasOpen ? "open" : ""}><summary><h2>${t("asTitle")}</h2>
      <span class="count">${count}</span></summary>${body}</details>`;
  if (!a.available) { box.innerHTML = frame("", `<div class="ro">${t("asUnavailable")}</div>`); return; }
  const opt = (m) => `<option value="${m}" ${a.mode === m ? "selected" : ""}>${t("as." + m)}</option>`;
  box.innerHTML = frame(t("asShort." + a.mode), `<div class="sgrid"><div class="sitem wide">
      <label title="${esc(t("asHint"))}">${t("asLabel")}</label>
      <div class="withbtn"><select id="asMode" ${a.can_change ? "" : "disabled"}>${["off", "normal", "defensive"].map(opt).join("")}</select>
        <button type="button" id="asSave" ${a.can_change ? "" : "disabled"}>${t("asSave")}</button></div>
      <div class="note">${a.mode === "other" ? `<span class="err">${t("asOther")}</span> ` : ""}${t("asHint")}${a.user ? ` ${t("asUser")}: ${esc(a.user)}.` : ""}</div></div></div>`);
  $("#asSave").onclick = run(async () => {
    const r = await api("PUT", "/api/autostart", { mode: $("#asMode").value });
    toast(`Autostart: ${t("asShort." + r.mode)}`, 7000);
    await autostartCard();
  });
}

/* Settings > Program update: releases on GitHub, earlier versions kept on this PC, the last result. */
async function updateCard(refresh = false) {
  const box = $("#upd");
  if (!box) return;
  const here = current;
  if (refresh) box.querySelector("#upCheck") && (box.querySelector("#upCheck").textContent = t("upChecking"));
  let u;
  try { u = await api("GET", "/api/update" + (refresh ? "?refresh=1" : "")); }
  catch (e) { box.innerHTML = `<h2>${t("upTitle")}</h2><p class="err">${esc(e.message)}</p>`; return; }
  if (left(here) || !$("#upd")) return;
  const job = u.job || {};
  const can = u.can_install && !u.busy && !job.running;
  const sub = (k, v) => t(k).replace(/\{v\}/g, v).replace(/\{cur\}/g, u.current);
  const last = u.last ? `<div class="${u.last.ok ? "" : "err"}" style="margin-top:6px">${t("upLast")}: ${esc(u.last.from)} → ${esc(u.last.to)}
      <span class="badge ${u.last.ok ? "b-Marked" : "b-Failed"}">${u.last.ok ? t("upOk") : t("upFailed")}</span>
      <span class="muted">${fmtTime(u.last.finished_at)}</span>${u.last.ok ? "" : `<div class="muted">${esc(uiMsg(u.last.message || ""))}</div>`}</div>` : "";
  const btn = (v, source) => {
    const older = v !== u.current && !isNewer(v, u.current);
    const label = source === "local" ? sub(older ? "upBack" : "upSwitch", v) : (older ? sub("upBack", v) : t("upInstall"));
    return `<button class="small${!older && source === "github" ? " primary" : ""}" data-v="${esc(v)}" data-src="${source}" ${can ? "" : "disabled"}>${esc(label)}</button>`;
  };
  const plainNotes = (s) => String(s).replace(/^#+[ \t]*/gm, "").replace(/\*\*/g, "");  // Markdown marks are only noise here
  const oldOpen = !!box.querySelector("#upOld[open]");  // the card is drawn again while an update runs
  const newer = u.releases.filter((r) => r.newer).slice(0, 6), older = u.releases.filter((r) => !r.newer).slice(0, 6);
  const rel = (r) => `<tr><td><b>${esc(r.version)}</b> ${r.newer ? `<span class="badge b-Open">${t("upNew")}</span>` : ""}</td>
      <td class="muted">${esc((r.published || "").slice(0, 10))}</td>
      <td>${r.notes ? `<details><summary>${t("upNotes")}</summary><div class="notes">${esc(plainNotes(r.notes))}</div></details>` : ""}</td>
      <td>${r.version === u.current ? `<span class="muted">${t("upCurrent")}</span>` : btn(r.version, "github")}</td></tr>`;
  const kept = (v) => `<tr><td><b>${esc(v.version)}</b></td><td class="muted">${fmtTime(v.kept_at)}</td><td></td><td>${btn(v.version, "local")}</td></tr>`;
  const stepText = job.step ? sub("upStep." + job.step, job.version || "") : "";
  const pct = job.total ? Math.round((100 * job.done) / job.total) : null;
  box.innerHTML = `<div class="head"><h2>${t("upTitle")}</h2>
      <span>${t("upCurrent")}: <b>${esc(u.current)}</b>${u.latest ? ` · ${t("upLatest")}: <b>${esc(u.latest)}</b>${u.latest === u.current ? ` <span class="muted">(${t("upUpToDate")})</span>` : ""}` : ""}</span>
      <button id="upCheck" ${job.running ? "disabled" : ""}>${t("upCheck")}</button></div>
    ${u.unavailable ? `<p class="muted">${esc(uiMsg(u.unavailable))}</p>` : !u.can_install ? `<p class="muted">${t("upOnlyStation")}</p>` : ""}
    ${u.busy ? `<p class="err">${esc(uiMsg(u.busy))}</p>` : ""}
    ${u.error ? `<p class="err">${esc(uiMsg(u.error))}</p>` : ""}
    ${job.running ? `<div class="upjob"><b>${esc(stepText)}</b>${pct !== null && job.step === "download" ? ` ${pct}% <progress max="100" value="${pct}"></progress>` : ""}</div>` : ""}
    ${!job.running && job.error ? `<p class="err">${esc(uiMsg(job.error))}</p>` : ""}
    ${last}
    ${newer.length ? `<table class="uptable">${newer.map(rel).join("")}</table>` : ""}
    <details id="upOld" ${oldOpen ? "open" : ""}><summary>${t("upOlder")}</summary>
    ${older.length ? `<h3>${t("upReleases")} <span class="muted">(${esc(u.repo)})</span></h3><table class="uptable">${older.map(rel).join("")}</table>` : ""}
    <h3>${t("upKept")}</h3>${u.local.length ? `<table class="uptable">${u.local.map(kept).join("")}</table>` : `<p class="muted">${t("upNoKept")}</p>`}</details>`;
  $("#upCheck").onclick = run(() => updateCard(true));
  box.querySelectorAll("button[data-v]").forEach((b) => (b.onclick = run(async () => {
    const v = b.dataset.v, older = isNewer(u.current, v);
    const ok = await ask({ title: sub("upAsk", v).replace("{kind}", t(older ? "upKindBack" : "upKindUpdate")),
      body: sub("upAskBody", v) + (older ? sub("upAskOlder", v) : "") + (isNewer("0.8.0", v) ? sub("upAskNoUpdater", v) : ""),
      okLabel: b.textContent });
    if (!ok) return;
    await api("POST", "/api/update", { version: v, source: b.dataset.src });
    followUpdate(v, u.current);
  })));
  if (job.running && job.step !== "restart") setTimeout(() => { if (!left(here)) updateCard(); }, 1000);
  else if (job.running) followUpdate(job.version, u.current);
}

const uiMsg = (text) => (lang === "de" ? deMessage(text) : text);

const isNewer = (a, b) => {
  const pa = String(a).split(".").map(Number), pb = String(b).split(".").map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) > (pb[i] || 0);
  return false;
};

/* After "Install": the progress, then wait until the portal answers again and reload. */
function followUpdate(v, old) {
  let sawDown = false;
  const t0 = Date.now();
  const tick = async () => {
    let said = null;
    try { const r = await fetch("/api/version", { cache: "no-store" }); if (r.ok) said = (await r.json()).version; } catch (e) { sawDown = true; }
    const box = $("#upd");
    if (said && said !== old) { location.reload(); return; }
    if (said === old && !sawDown) { if (box) await updateCard(); if ($("#upd") && !$("#upd .upjob")) return; }
    if (said === old && sawDown) { if (box) { await updateCard(); toast(t("upStillOld").replace("{v}", old), 10000); } return; }
    if (box && sawDown) box.innerHTML = `<h2>${t("upTitle")}</h2><p>${esc(t("upWaiting").replace(/\{v\}/g, v))}</p>`;
    if (Date.now() - t0 < 300000) setTimeout(tick, 1500);
  };
  setTimeout(tick, 1000);
}

/* ------------------------------------------------------------ router */

let current = {};
let wantNewOrder = false;  // "+ Neu" pressed on another page: the orders page opens the window
// A view keeps the `current` it started with; once the user has gone to another page (route()
// made a new one) a late answer must not draw over that page or act for it.
const left = (here) => current !== here;

// Several people at once: every 4 s ask whether anything changed (a number that grows with every
// change and mark). If so, the page shown reloads its data (current.onData) – but not while
// someone types in a field, has a window open or drags; then on the next check.
let seenRev = null;
const pageBusy = () => {
  if (document.querySelector("dialog[open]") || document.body.classList.contains("dnd")) return true;
  const a = document.activeElement;
  // The queue's search field keeps the focus (barcode scanner): reloading keeps what it holds.
  if (a && a.id === "q") return false;
  return !!(a && $("#main") && $("#main").contains(a) && ["INPUT", "SELECT", "TEXTAREA"].includes(a.tagName));
};
setInterval(async () => {
  if (!me || document.hidden) return;
  let r;
  try {
    const res = await fetch("/api/rev");
    if (res.status === 401) return signedOut();  // e.g. session ended: not only at the next click
    if (!res.ok) throw new Error(String(res.status));
    r = (await res.json()).rev;
  } catch (e) { setPortalLost(true); return; }
  setPortalLost(false);
  if (r == null) return;
  if (seenRev === null || !current.onData) { seenRev = r; return; }
  if (r === seenRev || pageBusy()) return;
  seenRev = r;
  current.onData();
}, 4000);

const scrolledTo = {};  // page address -> how far down it was when it was left
const route = run(async () => {
  const moved = shownHash !== location.hash;
  if (moved) scrolledTo[shownHash] = window.scrollY;
  shownHash = location.hash;
  if (!me) return renderLogin();
  stopAllCams();  // the live pictures of the page left
  current = {};
  $("#main").oninput = null;
  if (moved) window.scrollTo(0, 0);
  // "+ Neu" (new order) in the header on every page, for whoever may open the orders page.
  $("#pageAct").innerHTML = isOperator() ? `<button id="oNew" class="primary">+ ${t("newBtn")}</button>` : "";
  if ($("#oNew")) $("#oNew").onclick = () => {
    if (current.newOrder) return current.newOrder();
    wantNewOrder = true;
    location.hash = "#/orders";
  };
  applyChrome();
  const [, view, arg, arg2] = location.hash.split("/");
  if (view !== "orders") wantNewOrder = false;  // left before the orders page came up
  const mine = current;
  try {
    await showView(view, arg, arg2);
  } catch (e) {
    if (e.message === "401" || current !== mine) return;  // the sign-in form is up, or another page by now
    return pageFailed(e);
  }
  if (moved && current === mine) window.scrollTo(0, /^job|^batch/.test(view || "") ? 0 : scrolledTo[location.hash] || 0);
  renderAgent();
});

// The page could not be loaded (the portal restarts, the job is gone): say so in the page itself
// instead of leaving the page before under the new address, and try again by itself when the
// portal did not answer.
function pageFailed(e) {
  const hash = location.hash;
  const here = current = { failed: true };
  const again = () => { if (current === here && location.hash === hash) route(); };
  here.onData = again;  // the portal is back, or something changed
  $("#main").innerHTML = `<div class="card"><h2>${esc(t("pageFailed"))}</h2><p>${esc(e && e.message ? e.message : "")}</p>
    <div class="row" style="justify-content:flex-start"><button id="pageRetry" class="primary big">${esc(t("tryAgain"))}</button>
    ${hash && hash !== "#/queue" ? `<a class="btn big" href="#/queue">${esc(t("toList"))}</a>` : ""}</div></div>`;
  $("#pageRetry").onclick = again;
  if (e && e.offline) setTimeout(again, 3000);
  renderAgent();
}

async function showView(view, arg, arg2) {
  if (view === "job" && arg) await viewJob(arg);
  else if (view === "batch" && arg) await viewBatch(arg);
  else if (view === "orders" && isOperator()) await viewOrders();
  else if (view === "manual" && isOperator()) await viewManual();
  else if (view === "history") await viewHistory(arg);
  else if (view === "templates" && isAdmin() && arg === "dxf") await viewDxf(arg2);
  else if (view === "templates" && isAdmin() && arg === "seen") await viewDetections(arg2);
  else if (view === "templates" && isAdmin() && arg === "edit") await viewTplEdit(arg2);
  else if (view === "templates" && isAdmin()) await (arg ? viewTemplate(arg) : viewTemplates());
  else if (view === "station" && isAdmin()) await viewStation();
  else if (view === "settings" && isAdmin()) await viewSettings();
  else if (view === "logs" && isAdmin()) await viewLogs();
  else await viewQueue();
}

async function boot() {
  try {
    me = await api("GET", "/api/me");
  } catch (e) {
    // 401: the sign-in form is up. Anything else: the portal is not there (yet), e.g. the station's
    // browser started before the program: say so and try again, instead of an empty page.
    if (e.message !== "401") {
      $("#main").innerHTML = `<div class="card"><p>${esc(t("noPortal"))}</p></div>`;
      setTimeout(boot, 3000);
    }
    return;
  }
  if (!localStorage.getItem("lang")) lang = me.language || "de";
  startEvents();
  try { stationInfo(await api("GET", "/api/station")); } catch (e) { agent = null; }
  await loadCam();
  route();
}

// Leaving a page with edits not saved (template fields, the template editor) asks first. The address
// goes back to the page until it is answered, so the page and the address always agree.
let shownHash = location.hash, revertingHash = false;
window.addEventListener("hashchange", async () => {
  if (revertingHash) { revertingHash = false; return; }
  const u = current.unsaved;
  if (u && u()) {
    const to = location.hash;
    revertingHash = true;
    location.hash = shownHash;
    if (!(await ask({ title: t("leaveQ"), body: t("leaveBody"), okLabel: t("leaveOk"), cancelLabel: t("leaveStay"), danger: true }))) return;
    current.unsaved = null;
    location.hash = to;
    return;
  }
  route();
});
window.addEventListener("beforeunload", (e) => {
  const u = current.unsaved;
  if (u && u()) { e.preventDefault(); e.returnValue = ""; }  // the browser asks in its own words
});
$("#logout").onclick = run(async () => {
  await api("POST", "/api/logout");
  me = null; current = {};
  if (events) { events.close(); events = null; }
  renderLogin();
});
$("#lang").onclick = run(async () => {
  // The page is drawn again in the other language: what is typed and not saved would be gone.
  const u = current.unsaved;
  if (u && u() && !(await ask({ title: t("leaveQ"), body: t("leaveBody"), okLabel: t("leaveOk"), cancelLabel: t("leaveStay"), danger: true }))) return;
  lang = lang === "de" ? "en" : "de";
  localStorage.setItem("lang", lang);
  if (me) await api("PATCH", "/api/me", { language: lang });
  route();
});
boot();
