/* SickShitServer front-end: Queue, Job, History, Templates, Station (spec section 6). */
"use strict";

const T = {
  de: {
    "nav.queue": "Warteschlange", "nav.orders": "Aufträge", "nav.history": "Verlauf", "nav.templates": "Vorlagen", "nav.station": "Station",
    tplAuto: "Vorlage nach Teiletyp", chooseTpl: "Bitte eine Vorlage wählen.", markSelected: "Ausgewählte markieren",
    runOf: "Durchgang", plates: "Platten", plate: "Platte", slot: "Platz", nextRun: "Nächster Durchgang", includeMarked: "Bereits markierte erneut markieren",
    runDone: "Alle Platten dieses Durchgangs sind markiert.", layoutHint: "Plattengröße für mehrere Platten je Durchgang",
    plateW: "Breite mm", plateH: "Höhe mm", gap: "Abstand mm", maxCols: "max. Spalten", maxRows: "max. Zeilen",
    perRun: "Platten je Durchgang", composedHint: "Spalte, oder zusammengesetzt mit = z. B. =DN{dn} PN{pn}. Datum: {today} {date} {year} {yy} {month} {day} {week}",
    newOrder: "Neuer Auftrag", positions: "Positionen", firstPos: "erste Pos.", step: "Schritt", addColumn: "Spalte hinzufügen",
    showClosed: "erledigte zeigen", close: "Erledigt", reopen: "Wieder öffnen", del: "Löschen", importCsv: "CSV importieren", exportCsv: "CSV exportieren",
    imported: "Importiert",
    align: "Ausrichten", alignHint: "Rotlicht zeigt die Lage. Pfeile/Tasten verschieben, ⟲ ⟳ drehen.",
    stepMm: "Schritt mm", stepDeg: "Schritt °", alignReset: "Zurücksetzen", alignSave: "Für Vorlage speichern", alignSaved: "Ausrichtung für die Vorlage gespeichert.",
    preview: "Vorschau", exportTpl: "Exportieren", importHint: ".ezd hochladen oder ein exportiertes Vorlagenpaket (.zip) laden. Geht auch, wenn der Laser nicht verbunden ist.",
    fieldsPending: "Felder noch nicht gelesen", fieldsPendingHint: "Die Datei ist gespeichert. Die Textobjekte werden gelesen, sobald der Laser verbunden ist (Station → Verbinden) – automatisch, oder jetzt mit „Felder lesen“.",
    readFields: "Felder lesen", noFields: "Keine benannten Textobjekte in der .ezd: in SIC Laser PC jedem Text, der sich ändern soll, einen Objektnamen geben und die Datei neu hochladen.",
    testTpl: "Testvorlage erzeugen", testTplHint: "Erzeugt über den Laser (DLL) eine .ezd mit zwei benannten Texten TAG und DN – zum Ausprobieren ohne SIC Laser PC. Schrift, Höhe und Stift 0 wie in SIC Laser PC eingestellt. Laser muss verbunden sein.",
    testTplDone: "Testvorlage angelegt",
    placeholderHint: "Tipp: In SIC Laser PC den Text eines benannten Objekts als Platzhalter schreiben, z. B. {tag} oder DN{dn} PN{pn} – beim Hochladen wird daraus die Zuordnung.",
    takePartTypes: "Teiletypen aus dem Paket übernehmen", notInPackage: "nicht im Paket", notInEzd: "nicht in der .ezd", readOnlySource: "Die Aufträge kommen aus der Firmendatenbank und sind hier nur lesbar.", columnName: "Spaltenname",
    logout: "Abmelden", login: "Anmelden", user: "Benutzer", password: "Passwort",
    search: "Auftrag, Teil oder TAG suchen oder scannen", manual: "Manuelle Eingabe", order: "Auftrag", pos: "Pos.",
    part: "Teiletyp", status: "Status", values: "Werte", template: "Vorlage", noRecords: "Keine offenen Einträge.",
    sourceDown: "Quelldatenbank nicht erreichbar – manuelle Eingabe ist möglich.",
    load: "Laden", redStart: "Rotlicht an", redStop: "Rotlicht aus", mark: "Markieren", remark: "Nachmarkieren",
    stop: "STOPP", cancelJob: "Auftrag abbrechen", reason: "Grund für das Nachmarkieren:",
    alreadyMarked: "Dieser Auftrag ist bereits markiert. Nachmarkieren nur mit Grund.",
    unknown: "Der letzte Versuch hat kein Ergebnis (Absturz oder Stromausfall). Teil prüfen und Ergebnis erfassen:",
    wasMarked: "Teil ist markiert", wasNotMarked: "Teil ist nicht markiert", notStation: "Markieren ist nur an der Station an der Maschine möglich.",
    attempts: "Versuche", result: "Ergebnis", operator: "Bediener", time: "Zeit", duration: "Dauer", note: "Notiz",
    from: "Von", to: "Bis", any: "alle", filter: "Filtern", csv: "CSV-Export", open: "offen",
    upload: "Hochladen", name: "Name", file: ".ezd-Datei", version: "Version", active: "aktiv", activate: "Aktivieren",
    object: "Textobjekt", sourceCol: "Quellspalte", maxLen: "Max. Länge", required: "Pflicht", kind: "Art",
    notVariable: "kein Serien-/Datumsobjekt", save: "Speichern", partTypes: "Teiletypen", assign: "Zuordnen",
    changedOnDisk: "Datei außerhalb des Portals geändert", connect: "Verbinden", disconnect: "Freigeben", reset: "Zurücksetzen",
    agent: "Agent", portal: "Portal", users: "Benutzer", role: "Rolle", create: "Anlegen", nextItem: "Nächste Position wird geöffnet …",
    create_job: "Auftrag anlegen", door_open: "Tür offen", door_closed: "Tür zu", station: "Station", office: "Büro",
    noStop: "Dieser Lasertreiber kann einen laufenden Markiervorgang nicht stoppen. Im Notfall NOT-AUS benutzen.",
    marked_ok: "Markiert.", failed: "Markieren fehlgeschlagen", stopped: "Gestoppt",
  },
  en: {
    "nav.queue": "Queue", "nav.orders": "Orders", "nav.history": "History", "nav.templates": "Templates", "nav.station": "Station",
    tplAuto: "Template by part type", chooseTpl: "Please choose a template.", markSelected: "Mark selected",
    runOf: "Run", plates: "plates", plate: "Plate", slot: "Place", nextRun: "Next run", includeMarked: "Mark already marked plates again",
    runDone: "Every plate of this run is marked.", layoutHint: "Plate size, for several plates per run",
    plateW: "Width mm", plateH: "Height mm", gap: "Gap mm", maxCols: "max. columns", maxRows: "max. rows",
    perRun: "plates per run", composedHint: "Column, or composed with = e.g. =DN{dn} PN{pn}. Date: {today} {date} {year} {yy} {month} {day} {week}",
    newOrder: "New order", positions: "Positions", firstPos: "first pos.", step: "step", addColumn: "Add column",
    showClosed: "show done", close: "Done", reopen: "Reopen", del: "Delete", importCsv: "Import CSV", exportCsv: "Export CSV",
    imported: "Imported",
    align: "Align", alignHint: "The red light shows the position. Arrows/keys move, ⟲ ⟳ rotate.",
    stepMm: "Step mm", stepDeg: "Step °", alignReset: "Reset", alignSave: "Save for template", alignSaved: "Alignment saved for the template.",
    preview: "Preview", exportTpl: "Export", importHint: "Upload an .ezd, or load an exported template package (.zip). Works with the laser not connected.",
    fieldsPending: "Fields not read yet", fieldsPendingHint: "The file is saved. Its text objects are read as soon as the laser is connected (Station → Connect) – automatically, or now with “Read fields”.",
    readFields: "Read fields", noFields: "No named text objects in the .ezd: in SIC Laser PC, give every text that should change an object name and upload the file again.",
    testTpl: "Create test template", testTplHint: "Has the laser (DLL) write an .ezd with two named texts TAG and DN – for trying things without SIC Laser PC. Font, height and pen 0 as set in SIC Laser PC. The laser must be connected.",
    testTplDone: "Test template created",
    placeholderHint: "Tip: in SIC Laser PC, write a named object's text as a placeholder, e.g. {tag} or DN{dn} PN{pn} – uploading turns it into the mapping.",
    takePartTypes: "Take over the package's part types", notInPackage: "not in the package", notInEzd: "not in the .ezd", readOnlySource: "Orders come from the company database and are read-only here.", columnName: "Column name",
    logout: "Sign out", login: "Sign in", user: "User", password: "Password",
    search: "Search or scan order, part or TAG", manual: "Manual entry", order: "Order", pos: "Pos.",
    part: "Part type", status: "Status", values: "Values", template: "Template", noRecords: "No open records.",
    sourceDown: "Source database unreachable – manual entry still works.",
    load: "Load", redStart: "Red light on", redStop: "Red light off", mark: "Mark", remark: "Re-mark",
    stop: "STOP", cancelJob: "Cancel job", reason: "Reason for the re-mark:",
    alreadyMarked: "This job is already marked. A re-mark needs a reason.",
    unknown: "The last attempt has no result (crash or power loss). Inspect the part and record what it shows:",
    wasMarked: "Part is marked", wasNotMarked: "Part is not marked", notStation: "Marking is only possible at the station at the machine.",
    attempts: "Attempts", result: "Result", operator: "Operator", time: "Time", duration: "Duration", note: "Note",
    from: "From", to: "To", any: "any", filter: "Filter", csv: "Export CSV", open: "open",
    upload: "Upload", name: "Name", file: ".ezd file", version: "Version", active: "active", activate: "Activate",
    object: "Text object", sourceCol: "Source column", maxLen: "Max length", required: "Required", kind: "Kind",
    notVariable: "not a serial/date object", save: "Save", partTypes: "Part types", assign: "Assign",
    changedOnDisk: "File changed outside the portal", connect: "Connect", disconnect: "Release", reset: "Reset",
    agent: "Agent", portal: "Portal", users: "Users", role: "Role", create: "Create", nextItem: "Opening the next item …",
    create_job: "Create job", door_open: "Door open", door_closed: "Door closed", station: "Station", office: "Office",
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
  "st.Marking": "Markiert …", "st.Error": "Fehler", "st.unreachable": "Laserdienst läuft nicht",
  "js.Open": "Offen", "js.Marked": "Markiert", "js.Failed": "Fehlgeschlagen", "js.Unknown": "Ergebnis unklar", "js.Cancelled": "Abgebrochen",
  "js.marked": "markiert", "js.failed": "fehlgeschlagen", "js.stopped": "gestoppt",
  stop: "Stopp", stopShort: "Stopp", reconnect: "Neu verbinden", connectShort: "Verbinden", release: "Freigeben (für SIC Laser PC)",
  "err.1": "SIC Laser PC oder ein anderes EzCad-Programm (CorFile, J8) hat den Laser. Das Programm schließen, dann „Neu verbinden“.",
  "err.2": "Die Konfigurationsdatei von SIC Laser PC wurde nicht gefunden. In den Einstellungen den Ordner laser.ezcad_dir prüfen.",
  "err.3": "Die Steuerkarte ließ sich nicht öffnen. USB-Kabel und Strom der XLbox prüfen, dann „Neu verbinden“.",
  "err.4": "Keine Steuerkarte gefunden. USB-Kabel und Strom der XLbox prüfen, dann „Neu verbinden“.",
  "err.hang": "Der Laser hat nicht geantwortet. „Neu verbinden“; hilft das nicht, das Programm neu starten.",
  "err.generic": "„Neu verbinden“ versuchen. Die genaue Meldung steht unter „Technische Angaben“.",
  "err.unreachable": "Der Laserdienst läuft nicht. SickShitServer über das Symbol in der Taskleiste neu starten.",
  notReady: "Der Laser ist nicht verbunden. Oben auf „Verbinden“ tippen.",
  flowTitle: "Ablauf", stepLoad: "Laden", loaded: "Geladen", stepDoorHand: "Tür von Hand schließen", closeDoor: "Tür schließen",
  doorUnknown: "Türzustand unbekannt", previewAfterLoad: "Die Vorschau erscheint, sobald der Auftrag geladen ist.",
  ok: "OK", cancel: "Abbrechen", remarkTitle: "Nachmarkieren", remarkBody: "Der Grund wird im Verlauf gespeichert.",
  selected: "ausgewählt", clearSel: "Auswahl aufheben",
  tplAll: "Alle Vorlagen", tplNew: "Neue Vorlage hochladen",
  tplNewHint: "Eine .ezd aus SIC Laser PC oder ein exportiertes Vorlagenpaket (.zip). Geht auch, wenn der Laser nicht verbunden ist.",
  nameRule: "Buchstaben, Ziffern, - und _", tplNewVersion: "Neue Version hochladen", tplOpen: "Öffnen",
  tplActiveV: "Aktive Version", tplNewest: "Neueste Version", tplNone: "keine", fieldsCount: "Felder",
  tplStateActive: "aktiv", tplStateReady: "bereit zum Aktivieren", tplStateOpen: "noch {n} offen",
  tplEmpty: "Noch keine Vorlagen. Eine .ezd hochladen oder eine Testvorlage erzeugen.",
  tplStep1: "Datei", tplStep2: "Felder zuordnen", tplStep3: "Platten je Durchgang", tplStep4: "Teiletypen", tplStep5: "Aktivieren",
  reread: "Felder neu lesen", rereadDone: "Felder neu gelesen", added: "neu", removed: "entfernt",
  confirmVar: "Geprüft: keines dieser Textobjekte ist in SIC Laser PC ein Serien- oder Datumsobjekt.",
  needSource: "Quelle fehlt", needConfirm: "Noch nicht bestätigt (Haken unter der Tabelle)",
  isVariable: "Wird von SIC Laser PC gefüllt (Serie/Datum): dort in normalen Text ändern",
  probFileMissing: "Die .ezd-Datei fehlt im Vorlagenordner.", probFileChanged: "Die .ezd wurde außerhalb des Portals geändert: als neue Version hochladen.",
  probFields: "{n} Feld(er) brauchen noch eine Angabe (Schritt 2).",
  saveActivate: "Speichern und aktivieren", unsaved: "Ungespeicherte Änderungen", saved: "Gespeichert", activated: "Aktiviert",
  readyToActivate: "Alles erledigt: diese Version kann aktiviert werden.", isActive: "Diese Version ist aktiv und wird in der Warteschlange benutzt.",
  olderActive: "Aktiv ist Version {v}. Beim Aktivieren dieser Version wird sie ersetzt.",
  versions: "Versionen", partTypesNone: "Noch keinem Teiletyp zugeordnet.", example: "Text in der .ezd", partTypeAssign: "Teiletyp zuordnen",
  laserPanel: "Laser", testPanel: "Laser testen", testJob: "Testauftrag öffnen",
  testJobHint: "Öffnet einen Auftrag auf der Testvorlage (TAG = TEST, DN = DN50 PN40). Laden, Rotlicht und Markieren wie sonst; wird im Verlauf gespeichert. Nur auf einem Probeteil.",
  door: "Tür", doorNoInput: "Kein Tür-Eingang eingestellt. Unten bei „Eingänge“ finden.",
  noDoorOut: "Kein Tür-Ausgang eingestellt. Unten mit „Ausgang finden“ ermitteln.",
  inputs: "Eingänge", inputsHint: "Tür öffnen und schließen: das Feld, das wechselt (gelb umrandet), ist die Tür.",
  baseline: "Neu beginnen", useAsDoor: "Eingang {n} als Tür speichern", doorNowOpen: "Ist die Tür jetzt offen?",
  doorIsOpen: "Tür ist offen", doorIsClosed: "Tür ist zu",
  outputs: "Ausgang finden", outputsHint: "Schaltet einen Ausgang der Steuerkarte kurz ein, um den Tür-Ausgang zu finden. Tür frei halten.",
  outputBit: "Ausgang", duration: "Dauer", pulse: "Kurz einschalten", pulseConfirm: "Ausgang {n} für {ms} ms einschalten? Die Tür kann sich bewegen.",
  pulseAsk: "Hat Ausgang {n} die Tür geschlossen?", yesDoor: "Ja, das ist die Tür", noOther: "Nein",
  savedRestart: "Gespeichert. Wirkt nach dem Neustart (Einstellungen → Jetzt neu starten).",
  details: "Technische Angaben", needIdle: "Erst verbinden.", onlyStationHere: "Nur am Laser-PC selbst möglich.",
  fieldsAfterRead: "Die Textobjekte erscheinen hier, sobald die Felder gelesen sind (Schritt 1).",
  laserIsError: "Der Laser meldet einen Fehler:", laserBusy: "Der Laser ist gerade beschäftigt ({s}). Kurz warten.",
  laserNeedsConnect: "Dafür muss der Laser verbunden sein (oben „Verbinden“).",
  noPlateSize: "Noch keine Plattengröße. Nur nötig, um mehrere Platten in einem Durchgang zu markieren.",
});
Object.assign(T.en, {
  "st.Offline": "Not connected", "st.Idle": "Ready", "st.Loaded": "Ready, job loaded", "st.Preview": "Red light on",
  "st.Marking": "Marking …", "st.Error": "Error", "st.unreachable": "Laser service not running",
  "js.Open": "Open", "js.Marked": "Marked", "js.Failed": "Failed", "js.Unknown": "Result unclear", "js.Cancelled": "Cancelled",
  "js.marked": "marked", "js.failed": "failed", "js.stopped": "stopped",
  stop: "Stop", stopShort: "Stop", reconnect: "Reconnect", connectShort: "Connect", release: "Release (for SIC Laser PC)",
  "err.1": "SIC Laser PC or another EzCad program (CorFile, J8) holds the laser. Close it, then Reconnect.",
  "err.2": "SIC Laser PC's configuration file was not found. Check the folder laser.ezcad_dir in Settings.",
  "err.3": "The controller could not be opened. Check the XLbox's USB cable and power, then Reconnect.",
  "err.4": "No controller found. Check the XLbox's USB cable and power, then Reconnect.",
  "err.hang": "The laser did not answer. Reconnect; if that does not help, restart the program.",
  "err.generic": "Try Reconnect. The exact message is under Technical details.",
  "err.unreachable": "The laser service is not running. Restart SickShitServer from its taskbar icon.",
  notReady: "The laser is not connected. Tap Connect at the top.",
  flowTitle: "Steps", stepLoad: "Load", loaded: "Loaded", stepDoorHand: "Close the door by hand", closeDoor: "Close door",
  doorUnknown: "Door state unknown", previewAfterLoad: "The preview appears once the job is loaded.",
  ok: "OK", cancel: "Cancel", remarkTitle: "Re-mark", remarkBody: "The reason is kept in the history.",
  selected: "selected", clearSel: "Clear selection",
  tplAll: "All templates", tplNew: "Upload a new template",
  tplNewHint: "An .ezd from SIC Laser PC, or an exported template package (.zip). Works with the laser not connected.",
  nameRule: "Letters, digits, - and _", tplNewVersion: "Upload a new version", tplOpen: "Open",
  tplActiveV: "Active version", tplNewest: "Newest version", tplNone: "none", fieldsCount: "Fields",
  tplStateActive: "active", tplStateReady: "ready to activate", tplStateOpen: "{n} still open",
  tplEmpty: "No templates yet. Upload an .ezd or create a test template.",
  tplStep1: "File", tplStep2: "Map the fields", tplStep3: "Plates per run", tplStep4: "Part types", tplStep5: "Activate",
  reread: "Read fields again", rereadDone: "Fields read again", added: "new", removed: "removed",
  confirmVar: "Checked: none of these text objects is a serial or date object in SIC Laser PC.",
  needSource: "Source missing", needConfirm: "Not confirmed yet (tick below the table)",
  isVariable: "Filled by SIC Laser PC (serial/date): change it to plain text there",
  probFileMissing: "The .ezd file is missing from the template folder.", probFileChanged: "The .ezd was changed outside the portal: upload it as a new version.",
  probFields: "{n} field(s) still need something (step 2).",
  saveActivate: "Save and activate", unsaved: "Unsaved changes", saved: "Saved", activated: "Activated",
  readyToActivate: "All done: this version can be activated.", isActive: "This version is active and used by the queue.",
  olderActive: "Version {v} is active. Activating this version replaces it.",
  versions: "Versions", partTypesNone: "Not assigned to a part type yet.", example: "Text in the .ezd", partTypeAssign: "Assign part type",
  laserPanel: "Laser", testPanel: "Test the laser", testJob: "Open a test job",
  testJobHint: "Opens a job on the test template (TAG = TEST, DN = DN50 PN40). Load, red light and mark as usual; kept in the history. Scrap part only.",
  door: "Door", doorNoInput: "No door input set. Find it under Inputs below.",
  noDoorOut: "No door output set. Find it with Find an output below.",
  inputs: "Inputs", inputsHint: "Open and close the door: the box that changes (yellow outline) is the door.",
  baseline: "Start again", useAsDoor: "Save input {n} as the door", doorNowOpen: "Is the door open now?",
  doorIsOpen: "Door is open", doorIsClosed: "Door is closed",
  outputs: "Find an output", outputsHint: "Switches one controller output on briefly, to find the door output. Keep the door clear.",
  outputBit: "Output", duration: "Duration", pulse: "Switch on briefly", pulseConfirm: "Switch output {n} on for {ms} ms? The door may move.",
  pulseAsk: "Did output {n} close the door?", yesDoor: "Yes, that is the door", noOther: "No",
  savedRestart: "Saved. Takes effect after the restart (Settings → Restart now).",
  details: "Technical details", needIdle: "Connect first.", onlyStationHere: "Only at the laser PC itself.",
  fieldsAfterRead: "The text objects appear here once the fields are read (step 1).",
  laserIsError: "The laser reports an error:", laserBusy: "The laser is busy ({s}). Wait a moment.",
  laserNeedsConnect: "The laser must be connected (Connect at the top).",
  noPlateSize: "No plate size yet. Only needed to mark several plates in one run.",
});
const tf = (k, vars) => Object.entries(vars || {}).reduce((s, [a, b]) => s.split("{" + a + "}").join(b), t(k));
const label = (prefix, s) => { const v = t(prefix + s); return v === prefix + s ? String(s || "") : v; };
const stLabel = (s) => label("st.", s);
const jsLabel = (s) => label("js.", s);
const chip = (status) => (status ? `<span class="badge b-${esc(status)}">${esc(jsLabel(status))}</span>` : "");

function toast(msg, ms = 4000, bad = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.toggle("bad", bad);
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (el.hidden = true), ms);
}

/* A touch-friendly dialog instead of prompt()/confirm(). Resolves to the chosen value, the typed
   text (input: true) or null when cancelled. */
function ask({ title, body = "", input = false, choices = null, okLabel = null, danger = false }) {
  const d = $("#dlg");
  const btns = choices || [{ value: "ok", label: okLabel || t("ok"), cls: danger ? "danger" : "primary" }];
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2>${body ? `<p>${esc(body)}</p>` : ""}
    ${input ? `<textarea id="dlgIn" required></textarea>` : ""}
    <div class="row"><button value="" formnovalidate>${t("cancel")}</button>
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

async function api(method, path, body, isForm) {
  const opt = { method, headers: {} };
  if (body !== undefined) {
    if (isForm) opt.body = body;
    else { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  }
  const r = await fetch(path, opt);
  if (r.status === 401 && path !== "/api/login") { me = null; renderLogin(); throw new Error("401"); }
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const msg = (data && (data.error || data.detail)) || r.statusText;
    const d = data && data.detail;
    let text = typeof msg === "string" ? msg : JSON.stringify(msg);
    let detail = d && typeof d === "object" ? ": " + (Array.isArray(d) ? d.map((x) => x.msg || JSON.stringify(x)).join("; ") : Object.keys(d).join(", ")) : "";
    if (d && typeof d === "object" && "code" in d && "call" in d) detail = " " + explainError({ last_error: d });  // laser driver error
    if (lang === "de") text = deMessage(text);
    const e = new Error(text + detail);
    e.data = data;
    throw e;
  }
  return data;
}
/* German for the server's messages (they are English in the logs). [pattern, text]; $1.. are the matches. */
const DE_MESSAGES = [
  [/^wrong user name or password$/, "Benutzername oder Passwort falsch."],
  [/^needs role (\w+)$/, "Dafür fehlt die Berechtigung (Rolle $1)."],
  [/^only the station at the machine can do this$/, "Das geht nur an der Station an der Maschine."],
  [/^settings can only be changed at the laser PC$/, "Einstellungen lassen sich nur am Laser-PC selbst ändern."],
  [/^not allowed in state (\w+) \(needs (.+)\)$/, (m) => `Im Zustand „${stLabel(m[1])}“ nicht möglich (nötig: ${m[2].split(" or ").map(stLabel).join(" oder ")}).`],
  [/^state changed to (\w+)$/, (m) => `Der Zustand hat gewechselt („${stLabel(m[1])}“). Bitte noch einmal.`],
  [/^(.+) is running; close it before connecting the agent$/, "$1 läuft: erst schließen, dann verbinden."],
  [/^agent not reachable.*$/, "Der Laserdienst antwortet nicht. SickShitServer über das Symbol in der Taskleiste neu starten."],
  [/^the agent is not running$/, "Der Laserdienst läuft nicht. SickShitServer neu starten."],
  [/^laser driver not responding$/, "Der Laser antwortet nicht. „Neu verbinden“; hilft das nicht, das Programm neu starten."],
  [/^laser driver error$/, "Laserfehler."],
  [/^cannot release the board while marking$/, "Während des Markierens kann der Laser nicht freigegeben werden."],
  [/^door is open$/, "Die Tür ist offen. Erst die Tür schließen."],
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
  [/^every plate of this run is marked or cancelled$/, "Alle Platten dieses Durchgangs sind markiert oder abgebrochen."],
  [/^a (.+) mm plate does not fit the (.+) mm field$/, "Eine Platte $1 mm passt nicht ins Markierfeld $2 mm."],
  [/^no template assigned to part type '?(.+?)'?; choose one$/, "Dem Teiletyp $1 ist keine Vorlage zugeordnet: oben eine Vorlage wählen."],
  [/^template '?(.+?)'? has no active version$/, "Die Vorlage $1 hat keine aktive Version (Vorlagen → Aktivieren)."],
  [/^template (.+) has no plate size.*$/, "Die Vorlage $1 hat keine Plattengröße (Vorlagen → Schritt 3)."],
  [/^template version is not active$/, "Diese Vorlagenversion ist nicht aktiv."],
  [/^template file changed outside the portal$/, "Die .ezd wurde außerhalb des Portals geändert: als neue Version hochladen."],
  [/^the \.ezd file is missing.*$/, "Die .ezd-Datei fehlt oder wurde außerhalb des Portals geändert: als neue Version hochladen."],
  [/^template cannot be activated$/, "Die Vorlage kann noch nicht aktiviert werden (siehe Schritt 5)."],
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
];
// Why the laser cannot do it right now, from the live state.
function laserNotReadyText() {
  if (!agent) return t("err.unreachable");
  if (agent.state === "Error") return `${t("laserIsError")} ${explainError(agent)}`;
  if (agent.state === "Offline") return t("notReady");
  if (["Marking", "Preview"].includes(agent.state)) return tf("laserBusy", { s: stLabel(agent.state) });
  return t("laserNeedsConnect");
}

function deMessage(msg) {
  for (const [re, out] of DE_MESSAGES) {
    const m = msg.match(re);
    if (m) return typeof out === "function" ? out(m) : msg.replace(re, out);
  }
  return msg;
}

const run = (fn) => async (...a) => { try { await fn(...a); } catch (e) { if (e.message !== "401") toast(e.message, 7000, true); } };

/* ------------------------------------------------------------ chrome */

function applyChrome() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = t(el.dataset.t)));
  document.querySelectorAll("[data-role=admin]").forEach((el) => (el.hidden = !isAdmin()));
  document.querySelectorAll("[data-role=operator]").forEach((el) => (el.hidden = !isOperator()));
  $("#nav").hidden = $("#agentbar").hidden = $("#userbox").hidden = !me;
  if (me) $("#username").textContent = me.username;
  $("#lang").textContent = lang === "de" ? "EN" : "DE";
  $("#lang").setAttribute("aria-label", lang === "de" ? "English" : "Deutsch");
  const h = location.hash.split("/")[1] || "queue";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#/" + h));
}

// Signal tower: red = error / no laser service, yellow = laser active (blinks while marking), green = ready.
function setTower(el, state) {
  if (!el) return;
  el.querySelector(".r").classList.toggle("on", ["Error", "unreachable"].includes(state));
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
  if (le.code === -1 || /no answer|not respond|did not return/i.test(le.message || "")) return t("err.hang");
  return t("err.generic");
}

const stationOp = () => me && me.is_station && isOperator();
// Before an action that needs the laser: at the station, connect (or reconnect after an error) first.
async function ensureConnected() {
  if (!stationOp()) return;
  try { agent = (await api("GET", "/api/station")).agent; } catch (e) { /* keep the last known state */ }
  if (agent && ["Offline", "Error"].includes(agent.state)) {
    const st = await api("POST", "/api/station/reconnect");
    if (st && st.state) agent = st;
  }
}
const reconnect = run(async () => { await api("POST", "/api/station/reconnect"); });

function renderAgent() {
  const state = agent ? agent.state : "unreachable";
  setTower($("#agentbar .tower"), state);
  const s = $("#agentstate");
  s.textContent = stLabel(state);
  s.className = "st-" + state;
  const sub = [];
  if (agent && agent.door_open != null) sub.push(agent.door_open ? t("door_open") : t("door_closed"));
  if (me) sub.push(me.is_station ? t("station") : t("office"));
  $("#agentsub").textContent = sub.join(", ");
  const b = $("#statusAct");
  b.hidden = true;
  if (stationOp() && agent && ["Preview", "Marking"].includes(state)) {
    b.hidden = false; b.className = "small stopbtn"; b.textContent = t("stopShort");
    b.onclick = run(() => api("POST", "/api/stop"));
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
  if (agent.state === "Offline") return `<div class="warn">${esc(t("notReady"))}</div>`;
  return "";
}

let events = null;
function startEvents() {
  if (events) events.close();
  events = new EventSource("/api/events");
  events.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.type === "state") {
      const was = agent && agent.start_pressed;
      agent = ev;
      renderAgent();
      // Start button / foot switch (laser.start_input_bit): a press marks the loaded job.
      if (ev.start_pressed && !was && me && me.is_station) {
        const b = document.querySelector("#bMark");
        if (b && !b.disabled) b.click();
      }
    }
    else if (ev.type === "agent_offline") { agent = null; renderAgent(); }
    else if (ev.type === "attempt" && current.onAttempt) current.onAttempt(ev);
  };
}

/* ------------------------------------------------------------ login */

function renderLogin() {
  applyChrome();
  $("#main").innerHTML = `<div class="card login"><div class="brand">${towerHtml()}<h1>SickShitServer</h1></div>
    <form id="lf"><input name="u" placeholder="${t("user")}" aria-label="${t("user")}" autocomplete="username" required>
    <input name="p" type="password" placeholder="${t("password")}" aria-label="${t("password")}" autocomplete="current-password" required>
    <button class="primary" style="width:100%">${t("login")}</button></form></div>`;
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

async function viewQueue() {
  const main = $("#main");
  const tpls = await activeTemplates();
  const saved = sessionStorage.getItem("tpl") || "";
  main.innerHTML = `${laserBanner()}<div class="card"><div class="scan">
      <input id="q" placeholder="${t("search")}" aria-label="${t("search")}" autofocus>
      <select id="tpl" aria-label="${t("template")}"><option value="">${t("tplAuto")}</option>${tpls.map((x) => `<option value="${x.id}" ${String(x.id) === saved ? "selected" : ""}>${esc(x.name)} v${x.version}${x.layout ? `, ${x.layout.capacity} ${t("plates")}` : ""}</option>`).join("")}</select>
      ${isOperator() ? `<button id="manualBtn">${t("manual")}</button>` : ""}</div></div>
    <div class="card" id="qres"></div>
    ${isOperator() ? `<div class="selbar" id="selbar" hidden><b id="selN"></b><span class="spacer"></span>
      <button id="selClear" class="small">${t("clearSel")}</button><button id="multiBtn" class="primary">${t("markSelected")}</button></div>` : ""}`;
  const chosen = () => $("#tpl").value;
  $("#tpl").onchange = () => sessionStorage.setItem("tpl", chosen());
  const selected = () => [...document.querySelectorAll(".sel:checked")].map((c) => c.value);
  const updateMulti = () => {
    const n = selected().length;
    if (!$("#selbar")) return;
    $("#selbar").hidden = n < 1;
    $("#selN").textContent = `${n} ${t("selected")}`;
  };
  const load = run(async () => {
    const q = $("#q").value.trim();
    const data = await api("GET", "/api/queue?q=" + encodeURIComponent(q));
    const res = $("#qres");
    if (!res) return;  // another page was opened meanwhile
    if (!data.source_ok) { res.innerHTML = `<div class="warn">${t("sourceDown")}</div><p class="err">${esc(data.error)}</p>`; return; }
    if (!data.records.length) { res.innerHTML = `<p class="muted">${t("noRecords")}</p>`; updateMulti(); return; }
    const cols = [...new Set(data.records.flatMap((r) => Object.keys(r.values).filter((k) => !["ref", "order_no", "position", "part_type", "open"].includes(k))))].slice(0, 5);
    res.innerHTML = `<table><thead><tr>${isOperator() ? `<th><input type="checkbox" id="selAll" aria-label="${t("markSelected")}"></th>` : ""}<th>${t("order")}</th><th>${t("pos")}</th><th>${t("part")}</th>
      ${cols.map((c) => `<th>${esc(c)}</th>`).join("")}<th>${t("status")}</th></tr></thead><tbody>
      ${data.records.map((r) => `<tr class="click" data-ref="${esc(r.ref)}" data-tpl="${r.default_template_id || ""}">
        ${isOperator() ? `<td class="nosel"><input type="checkbox" class="sel" value="${esc(r.ref)}" aria-label="${esc(r.ref)}"></td>` : ""}
        <td><b>${esc(r.order_no)}</b></td><td>${esc(r.position)}</td><td>${esc(r.part_type)}</td>
        ${cols.map((c) => `<td><span class="val">${esc(r.values[c] || "")}</span></td>`).join("")}
        <td>${chip(r.job_status)}</td></tr>`).join("")}</tbody></table>`;
    res.querySelectorAll("tr.click").forEach((tr) => (tr.onclick = run(async (e) => {
      if (e.target.closest(".nosel")) return;
      await openRef(tr.dataset.ref, chosen() || tr.dataset.tpl);
    })));
    res.querySelectorAll(".sel").forEach((c) => (c.onchange = updateMulti));
    if ($("#selAll")) $("#selAll").onchange = (e) => { res.querySelectorAll(".sel").forEach((c) => (c.checked = e.target.checked)); updateMulti(); };
    updateMulti();
    return data;
  });
  let timer;
  $("#q").oninput = () => { clearTimeout(timer); timer = setTimeout(load, 300); };
  // A barcode scanner types the order or reference and sends Enter.
  $("#q").onkeydown = run(async (e) => {
    if (e.key !== "Enter") return;
    const data = await api("GET", "/api/queue?q=" + encodeURIComponent($("#q").value.trim()));
    const hits = (data.records || []).filter((r) => r.job_status !== "Marked");
    if (hits.length) await openRef(hits[0].ref, chosen() || hits[0].default_template_id);
  });
  if ($("#manualBtn")) $("#manualBtn").onclick = run(viewManual);
  if ($("#selClear")) $("#selClear").onclick = () => { document.querySelectorAll(".sel, #selAll").forEach((c) => (c.checked = false)); updateMulti(); };
  if ($("#multiBtn")) $("#multiBtn").onclick = run(async () => {
    if (!chosen()) { $("#tpl").focus(); return toast(t("chooseTpl")); }
    const out = await api("POST", "/api/batches", { refs: selected(), template_id: Number(chosen()) });
    if (out.batches.length > 1) toast(`${out.plates} ${t("plates")}: ${out.batches.length} × ${t("runOf")} (${out.capacity})`, 6000);
    location.hash = "#/batch/" + out.batches[0];
  });
  await load();
}

async function openRef(ref, templateId) {
  if (!templateId) return toast(t("chooseTpl"));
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
  return `<div class="card" id="alignCard"><h2>${t("align")}</h2><p class="muted">${t("alignHint")}</p>
    <div class="row" style="align-items:flex-start;gap:20px">
      <div class="pad">
        <button class="nud" data-r="-1" aria-label="⟲">⟲</button><button class="nud" data-y="1" aria-label="↑">↑</button><button class="nud" data-r="1" aria-label="⟳">⟳</button>
        <button class="nud" data-x="-1" aria-label="←">←</button><button id="alZero" aria-label="0">0</button><button class="nud" data-x="1" aria-label="→">→</button>
        <span></span><button class="nud" data-y="-1" aria-label="↓">↓</button><span></span></div>
      <div style="display:flex;flex-direction:column;gap:12px">
        <div class="readout">X ${fmtSigned(a.dx, 2)} mm, Y ${fmtSigned(a.dy, 2)} mm, ∠ ${fmtSigned(a.angle, 2)}°</div>
        <div class="row"><label>${t("stepMm")} <select id="alStep">${opt([0.1, 0.5, 1, 5], alignStep)}</select></label>
          <label>${t("stepDeg")} <select id="alAng">${opt([0.1, 0.5, 1, 5], angleStep)}</select></label></div>
        <div class="row"><button id="alSave" class="small">${t("alignSave")}</button></div>
      </div></div></div>`;
}

function bindAlign(templateId) {
  if (!$("#alignCard")) return;
  current.align = {
    nudge: run(async (dx, dy, dr) => {
      const a = (agent && agent.job && agent.job.align) || { dx: 0, dy: 0, angle: 0 };
      if (agent && agent.state === "Loaded") await api("POST", "/api/preview/start");  // live view
      const r6 = (v) => Math.round(v * 1e6) / 1e6;
      await api("POST", "/api/align", { dx: r6(a.dx + dx * alignStep), dy: r6(a.dy + dy * alignStep), angle: r6(a.angle + dr * angleStep) });
    }),
  };
  document.querySelectorAll("#alignCard .nud").forEach((b) => (b.onclick = () =>
    current.align.nudge(Number(b.dataset.x || 0), Number(b.dataset.y || 0), Number(b.dataset.r || 0))));
  $("#alZero").onclick = run(() => api("POST", "/api/align", { dx: 0, dy: 0, angle: 0 }));
  $("#alStep").onchange = (e) => { alignStep = Number(e.target.value); localStorage.setItem("alignStep", alignStep); };
  $("#alAng").onchange = (e) => { angleStep = Number(e.target.value); localStorage.setItem("angleStep", angleStep); };
  $("#alSave").onclick = run(async () => {
    const a = agent.job.align;
    await api("PUT", `/api/templates/${templateId}/align`, { dx: a.dx, dy: a.dy, angle: a.angle, cx: a.cx, cy: a.cy });
    toast(t("alignSaved"));
  });
}

// Arrow keys nudge, [ and ] rotate, while an alignment panel is on screen.
document.addEventListener("keydown", (e) => {
  if (!current.align || !$("#alignCard") || ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
  const k = { ArrowLeft: [-1, 0, 0], ArrowRight: [1, 0, 0], ArrowUp: [0, 1, 0], ArrowDown: [0, -1, 0], "[": [0, 0, -1], "]": [0, 0, 1] }[e.key];
  if (!k) return;
  e.preventDefault();
  current.align.nudge(...k);
});

/* ------------------------------------------------------------ the marking steps (job and run) */

// Load, close the door, check with the red light, then mark. Shared by one job and a run of plates.
function flowHtml({ loadedHere, st, redSeen, markLabel, markOk, loadDisabled, extraLoad = "", after = "" }) {
  const door = agent ? agent.door_open : null;
  const canClose = agent && agent.door_close_supported;
  const ready = loadedHere && ["Loaded", "Preview"].includes(st);
  const doorText = door == null ? t("doorUnknown") : door ? t("door_open") : t("door_closed");
  return `<div class="card flow"><h2>${t("flowTitle")}</h2><ol>
      <li class="${loadedHere ? "done" : "now"}"><button id="bLoad" ${loadDisabled ? "disabled" : ""}>${loadedHere ? t("loaded") : t("stepLoad")}</button>${extraLoad}</li>
      <li class="${door === false ? "done" : loadedHere ? "now" : ""}">
        ${canClose ? `<button id="bDoor" ${!agent || st === "Marking" ? "disabled" : ""}>${t("closeDoor")}</button>` : `<span>${t("stepDoorHand")}</span>`}
        <span class="hint doorline"><i class="dot ${door === false ? "go" : door ? "stop" : ""}"></i>${doorText}</span></li>
      <li class="${redSeen ? "done" : ready ? "now" : ""}"><button id="bRed" ${!ready ? "disabled" : ""}>${st === "Preview" ? t("redStop") : t("redStart")}</button></li>
    </ol>
    <button id="bMark" class="mark" ${markOk ? "" : "disabled"}>${markLabel}</button>
    <button id="bStop" class="stop">${t("stop")}</button>${after}</div>`;
}

function bindFlow({ load, markUrl, needsReason, st }) {
  $("#bStop").onclick = run(() => api("POST", "/api/stop"));
  $("#bLoad").onclick = run(load);
  if ($("#bDoor")) $("#bDoor").onclick = run(() => api("POST", "/api/door/close"));
  $("#bRed").onclick = run(() => api("POST", st === "Preview" ? "/api/preview/stop" : "/api/preview/start"));
  $("#bMark").onclick = run(async () => {
    let reason = null;
    if (needsReason) {
      reason = await ask({ title: t("remarkTitle"), body: t("reason") + " " + t("remarkBody"), input: true, okLabel: t("remark") });
      if (!reason) return;
    }
    if (agent && agent.state === "Preview") await api("POST", "/api/preview/stop");  // red light off, then mark
    await api("POST", markUrl, { remark_reason: reason });
  });
}

/* ------------------------------------------------------------ batch: several plates in one run */

async function viewBatch(id) {
  let b = await api("GET", "/api/batches/" + id);
  const main = $("#main");
  const station = stationOp();
  const key = "B" + b.id;
  let redSeen = false;

  const draw = () => {
    const loadedHere = agent && agent.job && agent.job.job_id === key;
    const st = agent ? agent.state : null;
    if (loadedHere && st === "Preview") redSeen = true;
    const busy = st === "Marking";
    const loadedKeys = loadedHere ? agent.job.slots.map((x) => x.key) : [];
    const anyMarked = b.jobs.some((j) => j.already_marked && loadedKeys.includes(String(j.id)));
    const allDone = b.jobs.every((j) => ["Marked", "Cancelled"].includes(j.status));
    const invalid = b.jobs.some((j) => Object.keys(j.validation).length);
    const incl = $("#inclM") ? $("#inclM").checked : false;
    const flow = station ? flowHtml({
      loadedHere, st, redSeen, markOk: loadedHere && ["Loaded", "Preview"].includes(st),
      markLabel: `${anyMarked ? t("remark") : t("mark")} (${loadedKeys.length || "–"})`,
      loadDisabled: busy || invalid || (allDone && !incl),
      extraLoad: `<label class="hint row" style="gap:8px"><input type="checkbox" id="inclM" ${incl ? "checked" : ""}>${t("includeMarked")}</label>`,
      after: b.next_batch_id ? `<a class="btn" href="#/batch/${b.next_batch_id}">${t("nextRun")}</a>` : "",
    }) : `<div class="card"><p>${t("notStation")}</p></div>`;
    main.innerHTML = `${laserBanner()}
      ${allDone ? `<div class="warn">${t("runDone")} ${b.next_batch_id ? `<a href="#/batch/${b.next_batch_id}">${t("nextRun")}</a>` : ""}</div>` : ""}
      ${agent && agent.stop_supported === false ? `<div class="warn bad">${t("noStop")}</div>` : ""}
      <div class="work"><div>
        <div class="card"><div class="jobhead"><h1>${t("runOf")} ${b.id}</h1><span class="muted">${b.jobs.length} ${t("plates")}</span></div>
          <p class="muted">${t("template")}: ${esc(b.template.name)} v${b.template.version}, ${b.layout.cols} × ${b.layout.rows},
            ${esc(b.layout.plate.w)} × ${esc(b.layout.plate.h)} mm</p>
          ${loadedHere ? `<img class="preview" src="/api/batches/${b.id}/preview?ts=${Date.now()}" alt="${t("preview")}">` : `<div class="preview-empty">${t("previewAfterLoad")}</div>`}
          <table style="margin-top:14px"><thead><tr><th>${t("slot")}</th><th>${t("order")}</th><th>${t("values")}</th><th>${t("status")}</th></tr></thead><tbody>
          ${b.jobs.map((j) => `<tr><td><b>${j.slot + 1}</b>${loadedHere && !loadedKeys.includes(String(j.id)) ? ' <span class="muted">–</span>' : ""}</td>
            <td><a href="#/job/${j.id}">${esc(j.order_no || "#" + j.id)} ${esc(j.position || "")}</a></td>
            <td><span class="val">${esc(Object.values(j.values).join(" | "))}</span>${Object.entries(j.validation).map(([k, v]) => `<div class="err">${esc(k)}: ${esc(v.join(", "))}</div>`).join("")}</td>
            <td>${chip(j.status)}</td></tr>`).join("")}</tbody></table>
        </div>
        ${station && loadedHere && ["Loaded", "Preview"].includes(st) && agent.layout_supported ? alignHtml() : ""}
      </div>${flow}</div>`;
    if (!station) return;
    $("#inclM").onchange = () => draw();
    bindFlow({ load: () => api("POST", `/api/batches/${b.id}/load`, { include_marked: $("#inclM").checked }),
      markUrl: `/api/batches/${b.id}/mark`, needsReason: anyMarked, st });
    bindAlign(b.template.id);
  };

  current.onAgent = draw;
  current.onAttempt = run(async (ev) => {
    if (ev.job_id !== key || !ev.finished) return;
    await new Promise((r) => setTimeout(r, 500));
    b = await api("GET", "/api/batches/" + b.id);
    draw();
    const res = (ev.slots || []).map((x) => jsLabel(x.result));
    if (ev.result === "marked") {
      toast(`${t("marked_ok")} ${res.length} ${t("plates")}`);
      if (b.next_batch_id && station) setTimeout(() => (location.hash = "#/batch/" + b.next_batch_id), 1500);
    } else toast(`${ev.result === "stopped" ? t("stopped") : t("failed")}: ${res.join(", ")}`, 8000, true);
  });
  draw();
  const otherLoaded = agent && agent.state === "Loaded" && (!agent.job || agent.job.job_id !== key);
  if (station && agent && (agent.state === "Idle" || otherLoaded) && !b.jobs.every((j) => ["Marked", "Cancelled"].includes(j.status))
      && !b.jobs.some((j) => Object.keys(j.validation).length)) {
    run(() => api("POST", `/api/batches/${b.id}/load`, { include_marked: false }))();
  }
}

/* ------------------------------------------------------------ orders (local database) */

async function viewOrders() {
  const info = await api("GET", "/api/source");
  const main = $("#main");
  if (!info.writable) { main.innerHTML = `<div class="card"><p>${t("readOnlySource")}</p></div>`; return; }
  const parts = (await api("GET", "/api/templates")).part_types.map((p) => p.part_type);
  main.innerHTML = `<div class="card"><h2>${t("newOrder")}</h2>
      <div class="row"><input id="oNo" placeholder="${t("order")}"><input id="oPart" list="partList" placeholder="${t("part")}">
        <datalist id="partList">${parts.map((p) => `<option>${esc(p)}</option>`).join("")}</datalist>
        <label>${t("positions")} <input id="oN" type="number" min="1" value="1" style="width:80px"></label>
        <label>${t("firstPos")} <input id="oFirst" type="number" value="10" style="width:80px"></label>
        <label>${t("step")} <input id="oStep" type="number" value="10" style="width:80px"></label>
        <button id="oCol" class="small">${t("addColumn")}</button></div>
      <div id="oGrid" style="margin-top:12px;overflow-x:auto"></div>
      <button id="oSave" class="primary" style="margin-top:12px">${t("save")}</button></div>
    <div class="card"><div class="row"><input id="fq" style="flex:1" placeholder="${t("search")}">
      <label class="row" style="gap:6px"><input type="checkbox" id="fClosed">${t("showClosed")}</label>
      <label class="btn" style="display:inline-flex;align-items:center">${t("importCsv")}<input type="file" id="csvIn" accept=".csv,text/csv" hidden></label>
      <a class="btn" style="display:inline-flex;align-items:center" href="/api/source/export">${t("exportCsv")}</a></div>
      <div id="olist" style="margin-top:12px"></div></div>`;

  let cols = [];
  const grid = () => {
    const n = Math.max(1, Math.min(200, Number($("#oN").value) || 1));
    const first = Number($("#oFirst").value) || 10, step = Number($("#oStep").value) || 10;
    const keep = {};
    document.querySelectorAll("#oGrid input[data-c]").forEach((i) => (keep[i.dataset.r + "|" + i.dataset.c] = i.value));
    $("#oGrid").innerHTML = `<table><tr><th>${t("pos")}</th>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>
      ${Array.from({ length: n }, (_, r) => `<tr><td><input data-r="${r}" data-c="__pos" value="${keep[r + "|__pos"] || first + r * step}" style="width:80px"></td>
        ${cols.map((c) => `<td><input data-r="${r}" data-c="${esc(c)}" value="${esc(keep[r + "|" + c] || "")}"></td>`).join("")}</tr>`).join("")}</table>`;
  };
  const loadCols = run(async () => {
    const pt = $("#oPart").value.trim();
    cols = pt ? (await api("GET", "/api/source/part-type-columns?part_type=" + encodeURIComponent(pt))).columns : [];
    if (!cols.length) cols = info.columns.slice(0, 6);
    grid();
  });
  $("#oPart").onchange = loadCols;
  ["#oN", "#oFirst", "#oStep"].forEach((s_) => ($(s_).oninput = grid));
  $("#oCol").onclick = () => { const c = prompt(t("columnName")); if (c && !cols.includes(c.trim())) { cols.push(c.trim()); grid(); } };
  $("#oSave").onclick = run(async () => {
    const rows = {};
    document.querySelectorAll("#oGrid input[data-c]").forEach((i) => {
      rows[i.dataset.r] = rows[i.dataset.r] || { values: {} };
      if (i.dataset.c === "__pos") rows[i.dataset.r].position = i.value.trim();
      else rows[i.dataset.r].values[i.dataset.c] = i.value;
    });
    await api("POST", "/api/source/orders", { order_no: $("#oNo").value.trim(), part_type: $("#oPart").value.trim(), positions: Object.values(rows) });
    toast("OK");
    $("#oNo").value = "";
    grid();
    list();
  });
  $("#csvIn").onchange = run(async (e) => {
    const fd = new FormData();
    fd.append("file", e.target.files[0]);
    const rep = await api("POST", "/api/source/import", fd, true);
    toast(`${t("imported")}: +${rep.created} / ~${rep.updated}` + (rep.skipped.length ? ` · ${rep.skipped.map((x) => x.line + ": " + x.reason).join("; ")}` : ""), 9000);
    e.target.value = "";
    list();
  });

  const list = run(async () => {
    const items = await api("GET", `/api/source/items?q=${encodeURIComponent($("#fq").value.trim())}&closed=${$("#fClosed").checked}`);
    if (!$("#olist")) return;
    const vc = [...new Set(items.flatMap((x) => Object.keys(x.values)))].slice(0, 6);
    $("#olist").innerHTML = items.length ? `<table><tr><th>${t("order")}</th><th>${t("pos")}</th><th>${t("part")}</th>${vc.map((c) => `<th>${esc(c)}</th>`).join("")}<th>${t("status")}</th><th></th></tr>
      ${items.map((x) => `<tr><td>${esc(x.order_no)}</td><td>${esc(x.position)}</td><td>${esc(x.part_type)}</td>
        ${vc.map((c) => `<td><code>${esc(x.values[c] || "")}</code></td>`).join("")}
        <td>${x.open ? "" : `<span class="badge">${t("close")}</span> `}${x.job_status ? `<a href="#/job/${x.job_id}" class="badge b-${esc(x.job_status)}">${esc(x.job_status)}</a>` : ""}</td>
        <td class="row" style="gap:6px"><button class="small tog" data-ref="${esc(x.ref)}" data-open="${x.open ? 0 : 1}">${x.open ? t("close") : t("reopen")}</button>
        ${isAdmin() && x.job_status !== "Marked" ? `<button class="small delb" data-ref="${esc(x.ref)}">${t("del")}</button>` : ""}</td></tr>`).join("")}</table>` : `<p class="muted">${t("noRecords")}</p>`;
    document.querySelectorAll(".tog").forEach((bt) => (bt.onclick = run(async () => {
      await api("POST", `/api/source/items/open?ref=${encodeURIComponent(bt.dataset.ref)}&open=${bt.dataset.open === "1"}`);
      list();
    })));
    document.querySelectorAll(".delb").forEach((bt) => (bt.onclick = run(async () => {
      if (!confirm(t("del") + " " + bt.dataset.ref + "?")) return;
      await api("DELETE", "/api/source/items?ref=" + encodeURIComponent(bt.dataset.ref));
      list();
    })));
  });
  let timer;
  $("#fq").oninput = () => { clearTimeout(timer); timer = setTimeout(list, 300); };
  $("#fClosed").onchange = list;
  cols = info.columns.slice(0, 6);
  grid();
  await list();
}

async function viewManual() {
  const data = await api("GET", "/api/templates");
  const active = data.templates.filter((x) => x.active);
  const main = $("#main");
  main.innerHTML = `<div class="card"><h1>${t("manual")}</h1>
    <div class="row"><select id="tpl">${active.map((x) => `<option value="${x.id}">${esc(x.name)} v${x.version}</option>`).join("")}</select>
    <input id="ord" placeholder="${t("order")}"></div><div id="flds" style="margin-top:12px"></div>
    <button class="primary" id="mk" style="margin-top:12px">${t("create_job")}</button></div>`;
  const drawFields = () => {
    const tpl = active.find((x) => String(x.id) === $("#tpl").value);
    $("#flds").innerHTML = tpl ? `<table>${tpl.fields.map((f) => `<tr><th>${esc(f.object_name)}${f.required ? " *" : ""}</th>
      <td><input data-f="${esc(f.object_name)}" maxlength="${f.max_length || ""}" placeholder="${esc(f.example || "")}" style="width:100%"></td></tr>`).join("")}</table>` : "";
  };
  $("#tpl").onchange = drawFields;
  drawFields();
  $("#mk").onclick = run(async () => {
    const values = {};
    document.querySelectorAll("[data-f]").forEach((i) => (values[i.dataset.f] = i.value));
    const job = await api("POST", "/api/jobs/manual", { template_id: Number($("#tpl").value), values, order_no: $("#ord").value });
    location.hash = "#/job/" + job.id;
  });
}

/* ------------------------------------------------------------ job */

async function viewJob(id) {
  let job = await api("GET", "/api/jobs/" + id);
  const main = $("#main");
  const station = stationOp();
  let redSeen = false;

  const draw = () => {
    const loadedHere = agent && agent.job && agent.job.job_id === String(job.id);
    const st = agent ? agent.state : null;
    if (loadedHere && st === "Preview") redSeen = true;
    const busy = st === "Marking";
    const valErrors = Object.entries(job.validation || {});
    const cancel = isOperator() && ["Open", "Failed"].includes(job.status) ? `<button id="bCancel" class="small">${t("cancelJob")}</button>` : "";
    const flow = station ? flowHtml({
      loadedHere, st, redSeen,
      markOk: loadedHere && ["Loaded", "Preview"].includes(st) && job.status !== "Unknown",
      markLabel: job.already_marked ? t("remark") : t("mark"),
      loadDisabled: busy || valErrors.length || ["Unknown", "Cancelled"].includes(job.status),
      after: cancel,
    }) : `<div class="card"><p>${t("notStation")}</p>${cancel}</div>`;
    main.innerHTML = `${laserBanner()}
      ${job.status === "Unknown" ? `<div class="warn">${t("unknown")}<div class="row">
        <button id="resM">${t("wasMarked")}</button><button id="resF">${t("wasNotMarked")}</button></div></div>` : ""}
      ${job.already_marked ? `<div class="warn">${t("alreadyMarked")}</div>` : ""}
      ${agent && agent.stop_supported === false ? `<div class="warn bad">${t("noStop")}</div>` : ""}
      <div class="work"><div>
        <div class="card"><div class="jobhead"><h1>${esc(job.order_no || "#" + job.id)}${job.position ? " / " + esc(job.position) : ""}</h1>${chip(job.status)}</div>
          <p class="muted">${t("template")}: ${esc(job.template.name)} v${job.template.version}${job.manual ? ", " + t("manual") : ""}</p>
          ${loadedHere ? `<img class="preview" src="/api/jobs/${job.id}/preview?ts=${Date.now()}" alt="${t("preview")}">` : `<div class="preview-empty">${t("previewAfterLoad")}</div>`}
          <table class="values">${job.fields.map((f) => `<tr><th>${esc(f.object_name)}</th><td><span class="val">${esc(job.values[f.object_name])}</span>
            ${(job.validation[f.object_name] || []).map((e) => `<div class="err">${esc(e)}</div>`).join("")}</td></tr>`).join("")}</table>
        </div>
        ${station && loadedHere && ["Loaded", "Preview"].includes(st) && agent.layout_supported ? alignHtml() : ""}
        <div class="card"><h2>${t("attempts")}</h2>${attemptsTable(job.attempts)}</div>
      </div>${flow}</div>`;

    if (station) {
      bindFlow({ load: () => api("POST", `/api/jobs/${job.id}/load`), markUrl: `/api/jobs/${job.id}/mark`,
        needsReason: job.already_marked, st });
      bindAlign(job.template.id);
    }
    if ($("#bCancel")) $("#bCancel").onclick = run(async () => { job = await api("POST", `/api/jobs/${job.id}/cancel`); draw(); });
    if ($("#resM")) {
      $("#resM").onclick = run(async () => { job = await api("POST", `/api/jobs/${job.id}/resolve`, { result: "marked" }); draw(); });
      $("#resF").onclick = run(async () => { job = await api("POST", `/api/jobs/${job.id}/resolve`, { result: "failed" }); draw(); });
    }
  };

  current.onAgent = draw;
  current.onAttempt = run(async (ev) => {
    if (ev.job_id !== String(job.id) || !ev.finished) return;
    // The back-end logs the result before acking; give it a moment, then reload.
    await new Promise((r) => setTimeout(r, 400));
    job = await api("GET", "/api/jobs/" + job.id);
    draw();
    if (ev.result === "marked") {
      toast(t("marked_ok"));
      if (job.next_ref && station) {
        toast(t("nextItem"));
        setTimeout(run(() => openRef(job.next_ref)), 1200);
      }
    } else toast(ev.result === "stopped" ? t("stopped") : t("failed") + ": " + (ev.error_message || ""), 8000, true);
  });
  draw();
  // On the station, load the job at once so the preview shows.
  const otherLoaded = agent && agent.state === "Loaded" && (!agent.job || agent.job.job_id !== String(job.id));
  if (station && agent && (agent.state === "Idle" || otherLoaded) && !Object.keys(job.validation).length
      && ["Open", "Failed", "Marked"].includes(job.status)) {
    run(() => api("POST", `/api/jobs/${job.id}/load`))();
  }
}

function attemptsTable(rows) {
  if (!rows.length) return `<p class="muted">—</p>`;
  return `<table><thead><tr><th>${t("time")}</th><th>${t("order")}</th><th>${t("operator")}</th><th>${t("result")}</th><th>${t("values")}</th><th>${t("duration")}</th><th>${t("note")}</th></tr></thead><tbody>
    ${rows.map((a) => `<tr><td>${fmtTime(a.started_at)}</td><td>${esc(a.order_no || "")} ${esc(a.position || "")}</td><td>${esc(a.operator)}</td>
      <td>${a.result ? chip(a.result) : `<span class="badge b-Unknown">${t("open")}</span>`}</td>
      <td><span class="val">${esc(Object.values(a.values_marked).join(" | "))}</span></td><td>${a.duration_ms != null ? (a.duration_ms / 1000).toFixed(1) + " s" : ""}</td>
      <td>${esc([a.remark_reason, a.note, a.agent_error].filter(Boolean).join("; "))}</td></tr>`).join("")}</tbody></table>`;
}

/* ------------------------------------------------------------ history */

async function viewHistory() {
  const main = $("#main");
  main.innerHTML = `<div class="card"><form id="hf" class="row">
      <label>${t("from")} <input type="date" name="date_from"></label><label>${t("to")} <input type="date" name="date_to"></label>
      <input name="order" placeholder="${t("order")}"><input name="operator" placeholder="${t("operator")}">
      <select name="result"><option value="">${t("result")}: ${t("any")}</option><option>marked</option><option>failed</option><option>stopped</option><option value="open">${t("open")}</option></select>
      <button class="primary">${t("filter")}</button><a class="btn" id="csv" style="display:inline-flex;align-items:center">${t("csv")}</a></form></div>
    <div class="card" id="hres"></div>`;
  const query = () => new URLSearchParams([...new FormData($("#hf")).entries()].filter(([, v]) => v)).toString();
  const load = run(async () => {
    const rows = await api("GET", "/api/history?" + query());
    if (!$("#hres")) return;
    $("#hres").innerHTML = attemptsTable(rows);
    $("#csv").href = "/api/history?format=csv&" + query();
  });
  $("#hf").onsubmit = (e) => { e.preventDefault(); load(); };
  await load();
}

/* ------------------------------------------------------------ templates: overview */

// [badge class, text] for a template version.
function tplState(tp) {
  if (tp.active) return ["Marked", t("tplStateActive")];
  if (!tp.fields_read) return ["Unknown", t("fieldsPending")];
  const n = Object.keys(tp.problems || {}).length;
  return n ? ["Failed", tf("tplStateOpen", { n })] : ["Open", t("tplStateReady")];
}
const stateChip = (tp) => { const [c, l] = tplState(tp); return `<span class="badge b-${c}">${esc(l)}</span>`; };

async function uploadTemplate(form) {
  const out = await api("POST", "/api/templates", form, true);
  const r = out.import_report;
  if (r) toast(`${t("imported")}: ${r.from}, ${out.name} v${out.version}`
    + (r.objects_not_in_package.length ? `; ${r.objects_not_in_package.join(", ")}: ${t("notInPackage")}` : "")
    + (r.package_fields_not_in_ezd.length ? `; ${r.package_fields_not_in_ezd.join(", ")}: ${t("notInEzd")}` : ""), 9000);
  location.hash = "#/templates/" + out.id;
}

async function viewTemplates() {
  const data = await api("GET", "/api/templates");
  const main = $("#main");
  const groups = {};
  data.templates.forEach((tp) => (groups[tp.name] = groups[tp.name] || []).push(tp));  // newest version first
  const names = Object.keys(groups).sort((a, b) => a.localeCompare(b));
  const parts = (name) => data.part_types.filter((p) => p.template_name === name).map((p) => p.part_type);
  main.innerHTML = `<div class="card"><h1>${t("nav.templates")}</h1>
      ${names.length ? `<table class="tpllist"><thead><tr><th>${t("template")}</th><th>${t("tplActiveV")}</th><th>${t("tplNewest")}</th>
        <th>${t("partTypes")}</th><th>${t("fieldsCount")}</th><th></th></tr></thead><tbody>
        ${names.map((n) => {
          const vs = groups[n], newest = vs[0], act = vs.find((v) => v.active);
          return `<tr class="click" data-open="${newest.id}"><td><b>${esc(n)}</b></td>
            <td>${act ? `v${act.version}` : `<span class="muted">${t("tplNone")}</span>`}</td>
            <td>v${newest.version} ${stateChip(newest)}</td>
            <td>${esc(parts(n).join(", ")) || `<span class="muted">—</span>`}</td>
            <td>${newest.fields.length}</td>
            <td><a class="btn small" href="#/templates/${newest.id}">${t("tplOpen")}</a></td></tr>`;
        }).join("")}</tbody></table>` : `<p class="muted">${t("tplEmpty")}</p>`}</div>
    <div class="grid2">
      <div class="card"><h2>${t("tplNew")}</h2><p class="muted">${t("tplNewHint")}</p>
        <form id="uf" class="flowform"><input name="name" placeholder="${t("name")}" aria-label="${t("name")}" pattern="[A-Za-z0-9_\\-]+" title="${t("nameRule")}">
          <input type="file" name="file" accept=".ezd,.zip" required aria-label="${t("file")}">
          <label class="row" style="gap:8px"><input type="checkbox" name="assign_part_types" value="true">${t("takePartTypes")}</label>
          <button class="primary">${t("upload")}</button></form>
        <p class="muted small-text">${esc(t("placeholderHint"))}</p></div>
      <div class="card"><h2>${t("testTpl")}</h2><p class="muted">${t("testTplHint")}</p><button id="testTpl">${t("testTpl")}</button></div>
    </div>`;
  main.querySelectorAll("tr[data-open]").forEach((tr) => (tr.onclick = (e) => {
    if (!e.target.closest("a")) location.hash = "#/templates/" + tr.dataset.open;
  }));
  $("#uf").onsubmit = run(async (e) => { e.preventDefault(); await uploadTemplate(new FormData(e.target)); });
  $("#testTpl").onclick = run(async () => {
    await ensureConnected();
    const out = await api("POST", "/api/templates/test");
    toast(`${t("testTplDone")}: ${out.name} v${out.version}`);
    location.hash = "#/templates/" + out.id;
  });
}

/* ------------------------------------------------------------ templates: one version, step by step */

function fieldProblem(f, probs) {
  if (!f.source_column) return t("needSource");
  if (f.variable === 1) return t("isVariable");
  const p = probs[f.object_name];
  if (p && f.variable == null && /^confirm/.test(p)) return t("needConfirm");
  return p || "";
}

function generalProblems(tp) {
  const p = tp.problems || {}, out = [];
  if (p.file) out.push(/missing/.test(p.file) ? t("probFileMissing") : t("probFileChanged"));
  if (p.fields) out.push(tp.fields_read ? t("noFields") : t("fieldsPendingHint"));
  const nf = Object.keys(p).filter((k) => !["file", "fields"].includes(k)).length;
  if (nf) out.push(tf("probFields", { n: nf }));
  return out;
}

const stepHead = (n, key) => `<h2 class="step"><span class="num">${n}</span>${t(key)}</h2>`;

async function viewTemplate(id) {
  const [data, src] = await Promise.all([api("GET", "/api/templates"), api("GET", "/api/source")]);
  const tp = data.templates.find((x) => String(x.id) === String(id));
  if (!tp) { location.hash = "#/templates"; return; }
  const main = $("#main");
  const versions = data.templates.filter((x) => x.name === tp.name);
  const activeV = versions.find((v) => v.active);
  const parts = data.part_types.filter((p) => p.template_name === tp.name).map((p) => p.part_type);
  const probs = tp.problems || {};
  const allConfirmed = tp.fields.length && tp.fields.every((f) => f.variable === 0 || f.variable === 1);
  const gp = generalProblems(tp);
  const lay = [["plate_width_mm", "plateW"], ["plate_height_mm", "plateH"], ["gap_mm", "gap"], ["max_cols", "maxCols"], ["max_rows", "maxRows"]];

  main.innerHTML = `<p><a href="#/templates">${t("tplAll")}</a></p>
    <div class="card"><div class="jobhead"><h1>${esc(tp.name)} v${tp.version}</h1>${stateChip(tp)}</div>
      <div class="row versions"><span class="muted">${t("versions")}:</span>
        ${versions.map((v) => `<a class="vchip${v.id === tp.id ? " cur" : ""}" href="#/templates/${v.id}" ${v.id === tp.id ? 'aria-current="page"' : ""}>v${v.version}${v.active ? " (" + t("active") + ")" : ""}</a>`).join("")}
        <span class="spacer"></span>
        <label class="btn small">${t("tplNewVersion")}<input type="file" id="nvFile" accept=".ezd,.zip" hidden></label>
        <a class="btn small" href="/api/templates/${tp.id}/export">${t("exportTpl")} (.zip)</a></div></div>
    <div class="work tpledit"><div>
      <section class="card">${stepHead(1, "tplStep1")}
        <p><span class="val">${esc(tp.ezd_file)}</span> <span class="muted small-text">(${esc(tp.file_hash.slice(0, 12))})</span></p>
        ${probs.file ? `<div class="warn bad">${esc(/missing/.test(probs.file) ? t("probFileMissing") : t("probFileChanged"))}</div>` : ""}
        ${tp.fields_read ? "" : `<div class="warn">${esc(t("fieldsPendingHint"))}</div>`}
        <button id="reread" class="small">${tp.fields_read ? t("reread") : t("readFields")}</button></section>
      <section class="card">${stepHead(2, "tplStep2")}
        ${tp.fields_read && !tp.fields.length ? `<div class="warn bad">${esc(t("noFields"))}</div>` : ""}
        ${tp.fields_read ? "" : `<p class="muted">${t("fieldsAfterRead")}</p>`}
        ${tp.fields.length ? `<table class="fields"><thead><tr><th>${t("object")}</th><th>${t("sourceCol")}</th><th>${t("maxLen")}</th><th>${t("required")}</th><th>${t("kind")}</th></tr></thead><tbody>
        ${tp.fields.map((f) => { const p = fieldProblem(f, probs); return `<tr data-obj="${esc(f.object_name)}" data-var="${f.variable == null ? "" : f.variable}">
          <td><b>${esc(f.object_name)}</b><div class="muted small-text" title="${t("example")}">${esc(f.example || "")}</div></td>
          <td><input name="source_column" list="srcCols" value="${esc(f.source_column || "")}" aria-label="${t("sourceCol")} ${esc(f.object_name)}">
            ${p ? `<div class="err">${esc(p)}</div>` : ""}</td>
          <td><input name="max_length" type="number" min="1" style="width:96px" value="${f.max_length == null ? "" : f.max_length}" aria-label="${t("maxLen")}"></td>
          <td><input name="required" type="checkbox" ${f.required ? "checked" : ""} aria-label="${t("required")}"></td>
          <td><select name="kind" aria-label="${t("kind")}">${["text", "datamatrix", "qr"].map((k) => `<option ${k === f.kind ? "selected" : ""}>${k}</option>`).join("")}</select></td></tr>`; }).join("")}
        </tbody></table>
        <p class="muted small-text">${esc(t("composedHint"))}</p>
        <label class="row confirm"><input type="checkbox" id="confirmVar" ${allConfirmed ? "checked" : ""}>${t("confirmVar")}</label>` : ""}
        <datalist id="srcCols">${src.columns.map((c) => `<option value="${esc(c)}">`).join("")}</datalist></section>
      <section class="card">${stepHead(3, "tplStep3")}<p class="muted">${t("layoutHint")}</p>
        <div class="row">${lay.map(([k, l]) => `<label>${t(l)}<br><input class="lay" name="${k}" type="number" min="0" step="any" style="width:110px" value="${tp[k] == null ? "" : tp[k]}"></label>`).join("")}</div>
        <p style="margin-top:10px">${tp.layout ? `<b>${tp.layout.capacity} ${t("perRun")}</b> (${tp.layout.cols} × ${tp.layout.rows})` : `<span class="muted">${t("noPlateSize")}</span>`}</p></section>
      <section class="card">${stepHead(4, "tplStep4")}
        <p>${parts.length ? parts.map((p) => `<span class="badge">${esc(p)}</span>`).join(" ") : `<span class="muted">${t("partTypesNone")}</span>`}</p>
        <form id="pf" class="row"><input name="pt" placeholder="${t("part")}" aria-label="${t("part")}" required><button class="small">${t("partTypeAssign")}</button></form></section>
      <section class="card">${stepHead(5, "tplStep5")}
        ${tp.active ? `<p>${t("isActive")}</p>` : gp.length ? `<ul class="todo">${gp.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p>${t("readyToActivate")}</p>`}
        ${!tp.active && activeV ? `<p class="muted">${tf("olderActive", { v: activeV.version })}</p>` : ""}</section>
    </div>
    <aside class="card side"><h2>${t("preview")}</h2><img class="preview tplPreview" src="/api/templates/${tp.id}/preview?ts=${Date.now()}" alt="${t("preview")}"></aside></div>
    <div class="savebar"><span id="dirty" class="muted"></span><span class="spacer"></span>
      <button id="save">${t("save")}</button>${tp.active ? "" : `<button id="saveAct" class="primary">${t("saveActivate")}</button>`}</div>`;

  let dirty = false;
  main.oninput = (e) => { if (e.target.closest(".tpledit")) { dirty = true; $("#dirty").textContent = t("unsaved"); } };
  const collect = () => {
    const confirmed = $("#confirmVar") && $("#confirmVar").checked;
    return [...main.querySelectorAll("tr[data-obj]")].map((tr) => {
      const g = (n) => tr.querySelector(`[name=${n}]`);
      const out = { object_name: tr.dataset.obj, source_column: g("source_column").value.trim() || null,
        max_length: g("max_length").value ? Number(g("max_length").value) : null, required: g("required").checked, kind: g("kind").value };
      if (tr.dataset.var !== "1") out.variable = confirmed ? false : null;  // 1 = filled by SIC Laser PC: stays
      return out;
    });
  };
  const save = async () => {
    if (tp.fields.length) await api("PUT", `/api/templates/${tp.id}/fields`, collect());
    const body = {};
    main.querySelectorAll(".lay").forEach((i) => (body[i.name] = i.value === "" ? null : Number(i.value)));
    await api("PUT", `/api/templates/${tp.id}/layout`, body);
  };
  $("#save").onclick = run(async () => { await save(); toast(t("saved")); viewTemplate(tp.id); });
  if ($("#saveAct")) $("#saveAct").onclick = run(async () => {
    await save();
    try { await api("POST", `/api/templates/${tp.id}/activate`); toast(t("activated")); }
    finally { viewTemplate(tp.id); }
  });
  $("#reread").onclick = run(async () => {
    if (dirty) await save();
    await ensureConnected();
    const out = await api("POST", tp.fields_read ? `/api/templates/${tp.id}/reread` : `/api/templates/read-fields?template_id=${tp.id}`);
    const r = out.reread;
    toast(r ? `${t("rereadDone")}${r.added.length ? `; ${t("added")}: ${r.added.join(", ")}` : ""}${r.removed.length ? `; ${t("removed")}: ${r.removed.join(", ")}` : ""}` : t("rereadDone"), 7000);
    viewTemplate(tp.id);
  });
  $("#nvFile").onchange = run(async (e) => {
    const fd = new FormData();
    fd.append("name", tp.name);
    fd.append("file", e.target.files[0]);
    await uploadTemplate(fd);
  });
  $("#pf").onsubmit = run(async (e) => {
    e.preventDefault();
    await api("PUT", "/api/part-types/" + encodeURIComponent(e.target.pt.value.trim()), { template_name: tp.name });
    viewTemplate(tp.id);
  });
}

/* ------------------------------------------------------------ station */

async function saveSettings(changes) {
  await api("PUT", "/api/settings", { changes });
  toast(t("savedRestart"), 8000);
}

async function viewStation() {
  const s = await api("GET", "/api/station");
  const users = isAdmin() ? await api("GET", "/api/users") : [];
  if (s.agent !== undefined) agent = s.agent;
  const main = $("#main");
  const station = s.is_station;
  let baseline = null;  // inputs when the page opened (or "Start again"): changes are outlined

  main.innerHTML = `<div class="grid2">
      <div class="card" id="laserBox"></div>
      <div class="card"><h2>${t("testPanel")}</h2><div class="test-steps">
        <div><h3>${t("testJob")}</h3><p class="muted small-text">${t("testJobHint")}</p>
          <button id="testJob" ${station ? "" : "disabled"}>${t("testJob")}</button>${station ? "" : ` <span class="muted small-text">${t("onlyStationHere")}</span>`}</div>
        <div><h3>${t("door")}</h3><div id="doorBox"></div></div>
        <div><h3>${t("inputs")}</h3><p class="muted small-text">${t("inputsHint")}</p><div id="bitsBox"></div></div>
        ${isAdmin() ? `<div><h3>${t("outputs")}</h3><p class="muted small-text">${t("outputsHint")}</p>
          <div class="row"><label>${t("outputBit")} <select id="outBit">${[...Array(16).keys()].map((i) => `<option>${i}</option>`).join("")}</select></label>
          <label>${t("duration")} <select id="outMs">${[300, 500, 1000, 2000].map((m) => `<option value="${m}" ${m === 500 ? "selected" : ""}>${m} ms</option>`).join("")}</select></label>
          <button id="outGo" ${station ? "" : "disabled"}>${t("pulse")}</button></div></div>` : ""}
      </div></div></div>
    <div class="card"><details><summary>${t("details")}</summary><div id="techBox" style="margin-top:12px"></div></details></div>
    ${isAdmin() ? `<div class="card"><h2>${t("users")}</h2><table><thead><tr><th>${t("user")}</th><th>${t("role")}</th><th></th></tr></thead><tbody>
      ${users.map((u) => `<tr><td>${esc(u.username)}</td><td>${esc(u.role)}</td><td>${u.active ? "" : "inactive"}</td></tr>`).join("")}</tbody></table>
      <form id="nu" class="row" style="margin-top:12px"><input name="u" placeholder="${t("user")}" aria-label="${t("user")}" required>
      <input name="p" type="password" placeholder="${t("password")}" aria-label="${t("password")}" minlength="8" required>
      <select name="r" aria-label="${t("role")}"><option>viewer</option><option selected>operator</option><option>admin</option></select><button>${t("create")}</button></form></div>` : ""}`;

  const drawLaser = (a) => {
    const state = a ? a.state : "unreachable";
    const why = state === "Error" || !a ? explainError(a) : "";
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
    if ($("#sRelease")) $("#sRelease").onclick = run(() => api("POST", "/api/station/disconnect"));
  };

  const drawDoor = (a) => {
    const door = a ? a.door_open : null;
    $("#doorBox").innerHTML = `<div class="doorstate"><i class="dot ${door === false ? "go" : door ? "stop" : ""}"></i>
        ${door == null ? t("doorUnknown") : door ? t("door_open") : t("door_closed")}</div>
      ${a && a.door_open == null ? `<p class="muted small-text">${t("doorNoInput")}</p>` : ""}
      ${a && a.door_close_supported ? `<button id="sDoor" ${station && ["Idle", "Loaded", "Preview"].includes(a.state) ? "" : "disabled"}>${t("closeDoor")}</button>`
        : `<p class="muted small-text">${t("noDoorOut")}</p>`}`;
    if ($("#sDoor")) $("#sDoor").onclick = run(() => api("POST", "/api/door/close"));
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

  current.onAgent = (a) => { drawLaser(a); drawDoor(a); drawBits(a); drawTech(a); };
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
  if ($("#nu")) $("#nu").onsubmit = run(async (e) => {
    e.preventDefault();
    await api("POST", "/api/users", { username: e.target.u.value, password: e.target.p.value, role: e.target.r.value, language: lang });
    viewStation();
  });
}
T.de.version = "Version"; T.en.version = "Version";

/* ------------------------------------------------------------ settings */

Object.assign(T.de, {
  "nav.settings": "Einstellungen", setChecks: "Prüfungen", setRecheck: "Neu prüfen", setSearch: "Automatisch einrichten",
  setSearchHint: "Sucht MarkEzd.dll auf diesem PC (laufendes SIC Laser PC, Programmordner, C: und D:) und liest Aufrufkonvention und Zeichensatz aus dem SDK-Header. Es ändert sich nichts, bis Sie übernehmen und speichern.",
  setSearchBtn: "Suchen", setSearching: "Suche läuft …", setFound: "Gefundene Ordner", setNone: "MarkEzd.dll wurde auf diesem PC nicht gefunden.",
  setNoSuggest: "Die Einstellungen passen schon zum besten Fund.", setApply: "Übernehmen", setApplyAll: "Alle übernehmen", setSave: "Speichern",
  setSaved: "Gespeichert – wirkt nach dem Neustart.", setNothing: "Nichts geändert.", setRestart: "Jetzt neu starten", setRestarting: "Startet neu …",
  setOnlyStation: "Ändern geht nur am Laser-PC selbst (Adresse 127.0.0.1).", setUnclear: "noch zu klären",
  setNoFile: "Die Demo hat keine Einstellungsdatei. Einstellungen gibt es im Normalbetrieb (sickshitserver.exe run).", setFile: "Datei",
  setRunning: "läuft gerade", setBest: "bester Fund",
  setOk: "in Ordnung", setReadOnly: "nur lesbar", setUnclearMarked: "Einstellungen noch zu klären (unten markiert)",
  setSearchShort: "Findet MarkEzd.dll und liest den SDK-Header – übernommen wird erst beim Speichern.",
  pickFolder: "Ordner wählen …", pickTitle: "Ordner wählen", pickUp: "Eine Ebene höher", pickThis: "Diesen Ordner wählen",
  pickDrives: "Laufwerke", pickEmpty: "Keine Unterordner.", pickHasDll: "enthält MarkEzd.dll", pickMore: "{n} weitere nicht gezeigt",
});
Object.assign(T.en, {
  "nav.settings": "Settings", setChecks: "Checks", setRecheck: "Check again", setSearch: "Set up automatically",
  setSearchHint: "Looks for MarkEzd.dll on this PC (running SIC Laser PC, program folders, C: and D:) and reads the calling convention and string type from the SDK header. Nothing changes until you apply and save.",
  setSearchBtn: "Search", setSearching: "Searching …", setFound: "Folders found", setNone: "MarkEzd.dll was not found on this PC.",
  setNoSuggest: "The settings already match the best find.", setApply: "Apply", setApplyAll: "Apply all", setSave: "Save",
  setSaved: "Saved – takes effect after the restart.", setNothing: "Nothing changed.", setRestart: "Restart now", setRestarting: "Restarting …",
  setOnlyStation: "Settings can only be changed at the laser PC itself (address 127.0.0.1).", setUnclear: "to confirm",
  setNoFile: "The demo has no settings file. Settings exist in normal operation (sickshitserver.exe run).", setFile: "File",
  setRunning: "running now", setBest: "best find",
  setOk: "OK", setReadOnly: "read-only", setUnclearMarked: "settings still to confirm (marked below)",
  setSearchShort: "Finds MarkEzd.dll and reads the SDK header – nothing changes until you save.",
  pickFolder: "Choose folder …", pickTitle: "Choose a folder", pickUp: "One level up", pickThis: "Choose this folder",
  pickDrives: "Drives", pickEmpty: "No subfolders.", pickHasDll: "holds MarkEzd.dll", pickMore: "{n} more not shown",
});

const shown = (v) => (Array.isArray(v) ? v.join(", ") : v == null ? "" : String(v));

function settingInput(it, disabled) {
  const dis = disabled || !it.editable ? "disabled" : "";
  const v = it.value;
  if (it.type === "bool") return `<input type="checkbox" data-key="${esc(it.key)}" ${v ? "checked" : ""} ${dis}>`;
  if (it.choices) return `<select data-key="${esc(it.key)}" ${dis}>${it.choices.map((c) => `<option ${c === v ? "selected" : ""}>${esc(c)}</option>`).join("")}</select>`;
  if (it.type === "dict") return `<code>${esc(JSON.stringify(v))}</code>`;
  const num = ["int", "float", "int?"].includes(it.type);
  return `<input data-key="${esc(it.key)}" ${num ? `type="number" step="any"` : ""} value="${esc(shown(v))}" ${dis}>`;
}

// "UNCLEAR: folder of SIC Laser PC that holds MarkEzd.dll. Empty = ..." -> "folder of SIC Laser PC that holds MarkEzd.dll"
const gist = (help) => {
  const s = String(help || "").replace(/^UNCLEAR( \([^)]*\))?:\s*/, "");
  const cut = s.search(/\.\s|\.$|;|\s\(/);  // end of the first sentence, not the dot in "MarkEzd.dll"
  return (cut > 0 ? s.slice(0, cut) : s).slice(0, 90).trim();
};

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
  const s = await api("GET", "/api/settings");
  const main = $("#main");
  if (!s.available) { main.innerHTML = `<div class="card"><p class="muted">${t("setNoFile")}</p></div>`; return; }
  const items = {};
  s.sections.forEach((sec) => sec.items.forEach((it) => (items[it.key] = it)));
  const name = (it) => it.key.split(".").pop();
  // Paths, the connection string and lists get a whole row; short values share one.
  const wide = (it) => it.type === "list" || /(^|_)dir$|file$|connection$/.test(name(it));
  const isDir = (it) => it.editable && /(^|_)dir$/.test(name(it));
  const item = (it) => `<div class="sitem${wide(it) ? " wide" : ""}">
      <label title="${esc(it.help)}">${it.unclear ? `<span class="todo">●</span>` : ""}${esc(name(it))}</label>
      ${isDir(it) ? `<div class="withbtn">${settingInput(it, !s.can_save)}<button type="button" class="pick" data-for="${esc(it.key)}" ${s.can_save ? "" : "disabled"}>${t("pickFolder")}</button></div>`
        : settingInput(it, !s.can_save)}
      ${it.unclear ? `<div class="note">${esc(gist(it.help))}</div>` : ""}</div>`;
  const section = (sec) => {
    const edit = sec.items.filter((it) => it.editable), ro = sec.items.filter((it) => !it.editable);
    const todo = sec.items.filter((it) => it.unclear).length;
    return `<div class="card"><details ${sec.section === "laser" ? "open" : ""}><summary><h2>${esc(sec.section)}</h2>
        ${todo ? `<span class="count">● ${todo} ${t("setUnclear")}</span>` : ""}</summary>
      ${edit.length ? `<div class="sgrid">${edit.map(item).join("")}</div>` : ""}
      ${ro.length ? `<div class="ro">${t("setReadOnly")}: ${ro.map((it) => `<code title="${esc(it.help)}">${esc(name(it))}</code> = ${esc(
        it.type === "dict" ? JSON.stringify(it.value) : shown(it.value))}`).join(" · ")}</div>` : ""}
    </details></div>`;
  };
  main.innerHTML = `<div class="settings">
    <div class="card"><div class="head"><h2>${t("setChecks")}</h2><span class="muted" id="todoCount"></span>
      <button id="recheck">${t("setRecheck")}</button></div><div id="checks" class="checks"></div></div>
    <div class="card"><div class="head"><h2>${t("setSearch")}</h2><span class="muted">${t("setSearchShort")}</span>
      <button id="search" class="primary" title="${esc(t("setSearchHint"))}">${t("setSearchBtn")}</button></div><div id="found" class="found"></div></div>
    ${s.sections.map(section).join("")}
    <div class="savebar"><button id="save" class="primary" ${s.can_save ? "" : "disabled"}>${t("setSave")}</button>
      <button id="restart" ${s.can_restart ? "" : "disabled"}>${t("setRestart")}</button>
      ${s.can_save ? `<span class="muted" title="${esc(s.path)}">${t("setFile")}: ${esc(s.path)}</span>` : `<span class="err">${t("setOnlyStation")}</span>`}</div>
  </div>`;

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
    const r = await api("POST", "/api/settings/search");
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

/* ------------------------------------------------------------ router */

let current = {};
const route = run(async () => {
  if (!me) return renderLogin();
  current = {};
  $("#main").oninput = null;
  applyChrome();
  const [, view, arg] = location.hash.split("/");
  if (view === "job" && arg) await viewJob(arg);
  else if (view === "batch" && arg) await viewBatch(arg);
  else if (view === "orders" && isOperator()) await viewOrders();
  else if (view === "history") await viewHistory();
  else if (view === "templates" && isAdmin()) await (arg ? viewTemplate(arg) : viewTemplates());
  else if (view === "station" && isAdmin()) await viewStation();
  else if (view === "settings" && isAdmin()) await viewSettings();
  else await viewQueue();
  renderAgent();
});

async function boot() {
  try {
    me = await api("GET", "/api/me");
  } catch (e) { return; }
  if (!localStorage.getItem("lang")) lang = me.language || "de";
  startEvents();
  try { agent = (await api("GET", "/api/station")).agent; } catch (e) { agent = null; }
  route();
}

window.addEventListener("hashchange", route);
$("#logout").onclick = run(async () => { await api("POST", "/api/logout"); me = null; if (events) events.close(); renderLogin(); });
$("#lang").onclick = run(async () => {
  lang = lang === "de" ? "en" : "de";
  localStorage.setItem("lang", lang);
  if (me) await api("PATCH", "/api/me", { language: lang });
  route();
});
boot();
