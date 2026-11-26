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

function toast(msg, ms = 4000) {
  const el = $("#toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (el.hidden = true), ms);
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
    const detail = data && data.detail && typeof data.detail === "object" ? " – " + JSON.stringify(data.detail) : "";
    const e = new Error((typeof msg === "string" ? msg : JSON.stringify(msg)) + detail);
    e.data = data;
    throw e;
  }
  return data;
}
const run = (fn) => async (...a) => { try { await fn(...a); } catch (e) { if (e.message !== "401") toast(e.message, 7000); } };

/* ------------------------------------------------------------ chrome */

function applyChrome() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach((el) => (el.textContent = t(el.dataset.t)));
  document.querySelectorAll("[data-role=admin]").forEach((el) => (el.hidden = !isAdmin()));
  document.querySelectorAll("[data-role=operator]").forEach((el) => (el.hidden = !isOperator()));
  $("#nav").hidden = $("#agentbar").hidden = $("#userbox").hidden = !me;
  if (me) {
    $("#username").textContent = me.username + " (" + me.role + ")";
    $("#where").textContent = me.is_station ? t("station") : t("office");
  }
  $("#lang").textContent = lang === "de" ? "EN" : "DE";
  const h = location.hash.split("/")[1] || "queue";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("active", a.getAttribute("href") === "#/" + h));
}

function renderAgent() {
  const el = $("#agentstate");
  const state = agent ? agent.state : "unreachable";
  el.className = "st-" + state;
  el.textContent = t("agent") + ": " + state;
  const d = $("#door");
  d.hidden = !agent || agent.door_open == null;
  if (agent && agent.door_open != null) d.textContent = agent.door_open ? t("door_open") : t("door_closed");
  if (current.onAgent) current.onAgent(agent);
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
  $("#main").innerHTML = `<div class="card login"><h1>${t("login")}</h1>
    <form id="lf"><input name="u" placeholder="${t("user")}" autocomplete="username" required>
    <input name="p" type="password" placeholder="${t("password")}" autocomplete="current-password" required>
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
  main.innerHTML = `<div class="card"><div class="row">
      <input id="q" style="flex:1" placeholder="${t("search")}" autofocus>
      <select id="tpl"><option value="">${t("tplAuto")}</option>${tpls.map((x) => `<option value="${x.id}" ${String(x.id) === saved ? "selected" : ""}>${esc(x.name)} v${x.version}${x.layout ? ` · ${x.layout.capacity} ${t("plates")}` : ""}</option>`).join("")}</select>
      ${isOperator() ? `<button id="multiBtn" class="primary" disabled>${t("markSelected")}</button><button id="manualBtn">${t("manual")}</button>` : ""}</div></div>
    <div class="card" id="qres"></div>`;
  const chosen = () => $("#tpl").value;
  $("#tpl").onchange = () => sessionStorage.setItem("tpl", chosen());
  const selected = () => [...document.querySelectorAll(".sel:checked")].map((c) => c.value);
  const updateMulti = () => {
    const n = selected().length;
    if ($("#multiBtn")) { $("#multiBtn").disabled = n < 1; $("#multiBtn").textContent = t("markSelected") + (n ? ` (${n})` : ""); }
  };
  const load = run(async () => {
    const q = $("#q").value.trim();
    const data = await api("GET", "/api/queue?q=" + encodeURIComponent(q));
    const res = $("#qres");
    if (!data.source_ok) { res.innerHTML = `<div class="warn">${t("sourceDown")}</div><p class="err">${esc(data.error)}</p>`; return; }
    if (!data.records.length) { res.innerHTML = `<p class="muted">${t("noRecords")}</p>`; return; }
    const cols = [...new Set(data.records.flatMap((r) => Object.keys(r.values).filter((k) => !["ref", "order_no", "position", "part_type", "open"].includes(k))))].slice(0, 5);
    res.innerHTML = `<table><tr>${isOperator() ? '<th><input type="checkbox" id="selAll"></th>' : ""}<th>${t("order")}</th><th>${t("pos")}</th><th>${t("part")}</th>
      ${cols.map((c) => `<th>${esc(c)}</th>`).join("")}<th>${t("status")}</th></tr>
      ${data.records.map((r) => `<tr class="click" data-ref="${esc(r.ref)}" data-tpl="${r.default_template_id || ""}">
        ${isOperator() ? `<td class="nosel"><input type="checkbox" class="sel" value="${esc(r.ref)}"></td>` : ""}
        <td>${esc(r.order_no)}</td><td>${esc(r.position)}</td><td>${esc(r.part_type)}</td>
        ${cols.map((c) => `<td><code>${esc(r.values[c] || "")}</code></td>`).join("")}
        <td>${r.job_status ? `<span class="badge b-${esc(r.job_status)}">${esc(r.job_status)}</span>` : ""}</td></tr>`).join("")}</table>`;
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
  if ($("#multiBtn")) $("#multiBtn").onclick = run(async () => {
    if (!chosen()) return toast(t("chooseTpl"));
    const out = await api("POST", "/api/batches", { refs: selected(), template_id: Number(chosen()) });
    if (out.batches.length > 1) toast(`${out.plates} ${t("plates")} → ${out.batches.length} × ${t("runOf")} (${out.capacity})`, 6000);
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
    <div class="row">
      <div style="display:grid;grid-template-columns:repeat(3,64px);gap:6px">
        <button class="nud" data-r="-1" title="⟲">⟲</button><button class="nud" data-y="1">↑</button><button class="nud" data-r="1" title="⟳">⟳</button>
        <button class="nud" data-x="-1">←</button><button id="alZero" class="small">0</button><button class="nud" data-x="1">→</button>
        <span></span><button class="nud" data-y="-1">↓</button><span></span></div>
      <div style="display:flex;flex-direction:column;gap:8px;margin-left:12px">
        <div style="font:600 20px ui-monospace,Consolas,monospace">X ${fmtSigned(a.dx, 2)} mm &nbsp; Y ${fmtSigned(a.dy, 2)} mm &nbsp; ∠ ${fmtSigned(a.angle, 2)}°</div>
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

/* ------------------------------------------------------------ batch: several plates in one run */

async function viewBatch(id) {
  let b = await api("GET", "/api/batches/" + id);
  const main = $("#main");
  const station = me.is_station && isOperator();
  const key = "B" + b.id;

  const draw = () => {
    const loadedHere = agent && agent.job && agent.job.job_id === key;
    const st = agent ? agent.state : null;
    const busy = st === "Marking";
    const loadedKeys = loadedHere ? agent.job.slots.map((x) => x.key) : [];
    const anyMarked = b.jobs.some((j) => j.already_marked && loadedKeys.includes(String(j.id)));
    const allDone = b.jobs.every((j) => ["Marked", "Cancelled"].includes(j.status));
    const invalid = b.jobs.some((j) => Object.keys(j.validation).length);
    main.innerHTML = `
      ${allDone ? `<div class="warn">${t("runDone")} ${b.next_batch_id ? `<a href="#/batch/${b.next_batch_id}">${t("nextRun")} →</a>` : ""}</div>` : ""}
      ${!me.is_station ? `<div class="warn">${t("notStation")}</div>` : ""}
      ${agent && agent.stop_supported === false ? `<div class="warn">${t("noStop")}</div>` : ""}
      <div class="grid2">
        <div class="card"><h1>${t("runOf")} ${b.id} <span class="muted" style="font-size:16px">${b.jobs.length} ${t("plates")}</span></h1>
          <p class="muted">${t("template")}: ${esc(b.template.name)} v${b.template.version} · ${b.layout.cols} × ${b.layout.rows},
            ${esc(b.layout.plate.w)} × ${esc(b.layout.plate.h)} mm</p>
          <table><tr><th>${t("slot")}</th><th>${t("order")}</th><th>${t("values")}</th><th>${t("status")}</th></tr>
          ${b.jobs.map((j) => `<tr><td><b>${j.slot + 1}</b>${loadedHere && !loadedKeys.includes(String(j.id)) ? ' <span class="muted">–</span>' : ""}</td>
            <td><a href="#/job/${j.id}">${esc(j.order_no || "#" + j.id)} ${esc(j.position || "")}</a></td>
            <td><code>${esc(Object.values(j.values).join(" | "))}</code>${Object.entries(j.validation).map(([k, v]) => `<div class="err">${esc(k)}: ${esc(v.join(", "))}</div>`).join("")}</td>
            <td><span class="badge b-${esc(j.status)}">${esc(j.status)}</span></td></tr>`).join("")}</table>
        </div>
        <div class="card">${loadedHere ? `<img class="preview" src="/api/batches/${b.id}/preview?ts=${Date.now()}" alt="layout">` : `<p class="muted">—</p>`}</div>
      </div>
      <div class="card"><div class="row">
        <button id="bLoad" ${!station || busy || invalid || allDone && !$("#inclM")?.checked ? "disabled" : ""}>${t("load")}</button>
        <label class="row" style="gap:6px"><input type="checkbox" id="inclM">${t("includeMarked")}</label>
        <button id="bRed" ${!station || !loadedHere || !["Loaded", "Preview"].includes(st) ? "disabled" : ""}>${st === "Preview" ? t("redStop") : t("redStart")}</button>
        <button id="bMark" class="mark" ${!station || !loadedHere || !["Loaded", "Preview"].includes(st) ? "disabled" : ""}>${anyMarked ? t("remark") : t("mark")} (${loadedKeys.length || "–"})</button>
        <button id="bStop" class="stop">${t("stop")}</button>
        ${b.next_batch_id ? `<span style="flex:1"></span><a class="btn" style="display:inline-flex;align-items:center" href="#/batch/${b.next_batch_id}">${t("nextRun")} →</a>` : ""}
      </div></div>
      ${station && loadedHere && ["Loaded", "Preview"].includes(st) && agent.layout_supported ? alignHtml() : ""}`;
    $("#bStop").onclick = run(() => api("POST", "/api/stop"));
    $("#inclM").onchange = () => ($("#bLoad").disabled = !station || busy || invalid || (allDone && !$("#inclM").checked));
    $("#bLoad").onclick = run(() => api("POST", `/api/batches/${b.id}/load`, { include_marked: $("#inclM").checked }));
    $("#bRed").onclick = run(() => api("POST", st === "Preview" ? "/api/preview/stop" : "/api/preview/start"));
    $("#bMark").onclick = run(async () => {
      let reason = null;
      if (anyMarked) { reason = prompt(t("reason")); if (!reason) return; }
      if (agent && agent.state === "Preview") await api("POST", "/api/preview/stop");  // red light off, then mark
      await api("POST", `/api/batches/${b.id}/mark`, { remark_reason: reason });
    });
    bindAlign(b.template.id);
  };

  current.onAgent = draw;
  current.onAttempt = run(async (ev) => {
    if (ev.job_id !== key || !ev.finished) return;
    await new Promise((r) => setTimeout(r, 500));
    b = await api("GET", "/api/batches/" + b.id);
    draw();
    const res = (ev.slots || []).map((x) => x.result);
    if (ev.result === "marked") {
      toast(`${t("marked_ok")} ${res.length} ${t("plates")}`);
      if (b.next_batch_id && station) setTimeout(() => (location.hash = "#/batch/" + b.next_batch_id), 1500);
    } else toast(`${ev.result === "stopped" ? t("stopped") : t("failed")}: ${res.join(", ")}`, 8000);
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
  const station = me.is_station && isOperator();

  const draw = () => {
    const loadedHere = agent && agent.job && agent.job.job_id === String(job.id);
    const st = agent ? agent.state : null;
    const busy = st === "Marking";
    const valErrors = Object.entries(job.validation || {});
    main.innerHTML = `
      ${job.status === "Unknown" ? `<div class="warn">${t("unknown")}<div class="row" style="margin-top:8px">
        <button id="resM">${t("wasMarked")}</button><button id="resF">${t("wasNotMarked")}</button></div></div>` : ""}
      ${job.already_marked ? `<div class="warn">${t("alreadyMarked")}</div>` : ""}
      ${!me.is_station ? `<div class="warn">${t("notStation")}</div>` : ""}
      ${agent && agent.stop_supported === false ? `<div class="warn">${t("noStop")}</div>` : ""}
      <div class="grid2">
        <div class="card"><h1>${esc(job.order_no || "#" + job.id)} ${job.position ? "/ " + esc(job.position) : ""}
          <span class="badge b-${esc(job.status)}">${esc(job.status)}</span></h1>
          <p class="muted">${t("template")}: ${esc(job.template.name)} v${job.template.version}${job.manual ? " · " + t("manual") : ""}</p>
          <table>${job.fields.map((f) => `<tr><th>${esc(f.object_name)}</th><td><code>${esc(job.values[f.object_name])}</code>
            ${(job.validation[f.object_name] || []).map((e) => `<div class="err">${esc(e)}</div>`).join("")}</td></tr>`).join("")}</table>
        </div>
        <div class="card">${loadedHere ? `<img class="preview" src="/api/jobs/${job.id}/preview?ts=${Date.now()}" alt="preview">` : `<p class="muted">—</p>`}</div>
      </div>
      <div class="card"><div class="row">
        <button id="bLoad" ${!station || busy || valErrors.length || ["Unknown", "Cancelled"].includes(job.status) ? "disabled" : ""}>${t("load")}</button>
        <button id="bRed" ${!station || !loadedHere || !["Loaded", "Preview"].includes(st) ? "disabled" : ""}>${st === "Preview" ? t("redStop") : t("redStart")}</button>
        <button id="bMark" class="mark" ${!station || !loadedHere || !["Loaded", "Preview"].includes(st) || job.status === "Unknown" ? "disabled" : ""}>${job.already_marked ? t("remark") : t("mark")}</button>
        <button id="bStop" class="stop">${t("stop")}</button>
        <span style="flex:1"></span>
        ${isOperator() && ["Open", "Failed"].includes(job.status) ? `<button id="bCancel" class="small">${t("cancelJob")}</button>` : ""}
      </div></div>
      ${station && loadedHere && ["Loaded", "Preview"].includes(st) && agent.layout_supported ? alignHtml() : ""}
      <div class="card"><h2>${t("attempts")}</h2>${attemptsTable(job.attempts)}</div>`;

    $("#bStop").onclick = run(() => api("POST", "/api/stop"));
    $("#bLoad").onclick = run(async () => { await api("POST", `/api/jobs/${job.id}/load`); });
    $("#bRed").onclick = run(() => api("POST", st === "Preview" ? "/api/preview/stop" : "/api/preview/start"));
    $("#bMark").onclick = run(async () => {
      let reason = null;
      if (job.already_marked) {
        reason = prompt(t("reason"));
        if (!reason) return;
      }
      if (agent && agent.state === "Preview") await api("POST", "/api/preview/stop");  // red light off, then mark
      await api("POST", `/api/jobs/${job.id}/mark`, { remark_reason: reason });
    });
    if ($("#bCancel")) $("#bCancel").onclick = run(async () => { job = await api("POST", `/api/jobs/${job.id}/cancel`); draw(); });
    bindAlign(job.template.id);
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
    } else toast(ev.result === "stopped" ? t("stopped") : t("failed") + ": " + (ev.error_message || ""), 8000);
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
  return `<table><tr><th>${t("time")}</th><th>${t("order")}</th><th>${t("operator")}</th><th>${t("result")}</th><th>${t("values")}</th><th>${t("duration")}</th><th>${t("note")}</th></tr>
    ${rows.map((a) => `<tr><td>${fmtTime(a.started_at)}</td><td>${esc(a.order_no || "")} ${esc(a.position || "")}</td><td>${esc(a.operator)}</td>
      <td><span class="badge b-${esc(a.result || "Unknown")}">${esc(a.result || t("open"))}</span></td>
      <td><code>${esc(Object.values(a.values_marked).join(" | "))}</code></td><td>${a.duration_ms != null ? (a.duration_ms / 1000).toFixed(1) + " s" : ""}</td>
      <td>${esc([a.remark_reason, a.note, a.agent_error].filter(Boolean).join(" · "))}</td></tr>`).join("")}</table>`;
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
    $("#hres").innerHTML = attemptsTable(rows);
    $("#csv").href = "/api/history?format=csv&" + query();
  });
  $("#hf").onsubmit = (e) => { e.preventDefault(); load(); };
  await load();
}

/* ------------------------------------------------------------ templates */

async function viewTemplates() {
  const data = await api("GET", "/api/templates");
  const src = await api("GET", "/api/source");
  const main = $("#main");
  main.innerHTML = `<div class="card"><h2>${t("upload")}</h2><p class="muted">${t("importHint")}</p><form id="uf" class="row">
      <input name="name" placeholder="${t("name")}" pattern="[A-Za-z0-9_\\-]+"><input type="file" name="file" accept=".ezd,.zip" required>
      <label class="row" style="gap:6px"><input type="checkbox" name="assign_part_types" value="true">${t("takePartTypes")}</label>
      <button class="primary">${t("upload")}</button></form>
      <p class="muted">${esc(t("placeholderHint"))}</p>
      <div class="row"><button id="testTpl">${t("testTpl")}</button><span class="muted">${esc(t("testTplHint"))}</span></div></div>
    ${data.templates.map((tp) => `<div class="card" data-tid="${tp.id}"><h2>${esc(tp.name)} v${tp.version}
      ${tp.active ? `<span class="badge b-Marked">${t("active")}</span>` : ""}
      ${tp.changed_on_disk ? `<span class="badge b-Failed">${t("changedOnDisk")}</span>` : ""}
      ${tp.fields_read ? "" : `<span class="badge b-Open">${t("fieldsPending")}</span>`}</h2>
      <p class="muted"><code>${esc(tp.ezd_file)}</code> · ${esc(tp.file_hash.slice(0, 12))}
        · <a href="/api/templates/${tp.id}/export">${t("exportTpl")} (.zip)</a></p>
      <img class="preview tplPreview" src="/api/templates/${tp.id}/preview?ts=${Date.now()}" alt="${t("preview")}">
      <div class="row" style="margin-bottom:10px"><span class="muted">${t("layoutHint")}:</span>
        ${[["plate_width_mm", "plateW"], ["plate_height_mm", "plateH"], ["gap_mm", "gap"], ["max_cols", "maxCols"], ["max_rows", "maxRows"]].map(([k, l]) =>
          `<label>${t(l)} <input class="lay" name="${k}" type="number" min="0" step="any" style="width:90px" value="${tp[k] == null ? "" : tp[k]}"></label>`).join("")}
        <button class="small laySave">${t("save")}</button>
        <span class="badge">${tp.layout ? `${tp.layout.capacity} ${t("perRun")} (${tp.layout.cols} × ${tp.layout.rows})` : esc(tp.layout_error || "")}</span></div>
      ${tp.fields_read ? (tp.fields.length ? "" : `<p class="err">${esc(t("noFields"))}</p>`)
        : `<p class="muted">${esc(t("fieldsPendingHint"))} <button class="small readFields">${t("readFields")}</button></p>`}
      <table><tr><th>${t("object")}</th><th title="${esc(t("composedHint"))}">${t("sourceCol")} ⓘ</th><th>${t("maxLen")}</th><th>${t("required")}</th><th>${t("kind")}</th><th>${t("notVariable")}</th></tr>
      ${tp.fields.map((f) => `<tr data-obj="${esc(f.object_name)}"><td><code>${esc(f.object_name)}</code><div class="muted">${esc(f.example || "")}</div></td>
        <td><input name="source_column" list="srcCols" style="min-width:220px" value="${esc(f.source_column || "")}" title="${esc(t("composedHint"))}"></td>
        <td><input name="max_length" type="number" min="1" style="width:100px" value="${f.max_length == null ? "" : f.max_length}"></td>
        <td><input name="required" type="checkbox" ${f.required ? "checked" : ""}></td>
        <td><select name="kind">${["text", "datamatrix", "qr"].map((k) => `<option ${k === f.kind ? "selected" : ""}>${k}</option>`).join("")}</select></td>
        <td><input name="notvar" type="checkbox" ${f.variable === 0 ? "checked" : ""} ${f.variable === 1 ? "disabled" : ""}>${f.variable === 1 ? ' <span class="err">serial/date</span>' : ""}</td></tr>`).join("")}</table>
      <div class="row" style="margin-top:10px"><button class="save">${t("save")}</button>${tp.active ? "" : `<button class="primary act">${t("activate")}</button>`}</div></div>`).join("")}
    <datalist id="srcCols">${src.columns.map((c) => `<option value="${esc(c)}">`).join("")}</datalist>
    <p class="muted">${esc(t("composedHint"))}</p>
    <div class="card"><h2>${t("partTypes")}</h2><table>${data.part_types.map((p) => `<tr><td>${esc(p.part_type)}</td><td>${esc(p.template_name)}</td></tr>`).join("")}</table>
      <form id="pf" class="row" style="margin-top:10px"><input name="pt" placeholder="${t("part")}" required>
      <select name="tn">${[...new Set(data.templates.map((x) => x.name))].map((n) => `<option>${esc(n)}</option>`).join("")}</select>
      <button>${t("assign")}</button></form></div>`;

  $("#uf").onsubmit = run(async (e) => {
    e.preventDefault();
    const out = await api("POST", "/api/templates", new FormData(e.target), true);
    const r = out.import_report;
    if (r) toast(`${t("imported")}: ${r.from} → ${out.name} v${out.version}`
      + (r.objects_not_in_package.length ? ` · ${r.objects_not_in_package.join(", ")}: ${t("notInPackage")}` : "")
      + (r.package_fields_not_in_ezd.length ? ` · ${r.package_fields_not_in_ezd.join(", ")}: ${t("notInEzd")}` : ""), 9000);
    viewTemplates();
  });
  $("#testTpl").onclick = run(async () => {
    const out = await api("POST", "/api/templates/test");
    toast(`${t("testTplDone")}: ${out.name} v${out.version}`);
    viewTemplates();
  });
  main.querySelectorAll("[data-tid]").forEach((card) => {
    const tid = card.dataset.tid;
    const rf = card.querySelector(".readFields");
    if (rf) rf.onclick = run(async () => { await api("POST", `/api/templates/read-fields?template_id=${tid}`); viewTemplates(); });
    const collect = () => [...card.querySelectorAll("tr[data-obj]")].map((tr) => {
      const g = (n) => tr.querySelector(`[name=${n}]`);
      const nv = g("notvar");
      const out = { object_name: tr.dataset.obj, source_column: g("source_column").value || null,
        max_length: g("max_length").value ? Number(g("max_length").value) : null,
        required: g("required").checked, kind: g("kind").value };
      if (!nv.disabled) out.variable = nv.checked ? false : null;
      return out;
    });
    const refreshPreview = () => { card.querySelector(".tplPreview").src = `/api/templates/${tid}/preview?ts=${Date.now()}`; };
    const save = () => api("PUT", `/api/templates/${tid}/fields`, collect());
    card.querySelector(".save").onclick = run(async () => { await save(); refreshPreview(); toast("OK"); });
    card.querySelector(".laySave").onclick = run(async () => {
      const body = {};
      card.querySelectorAll(".lay").forEach((i) => (body[i.name] = i.value === "" ? null : Number(i.value)));
      await api("PUT", `/api/templates/${tid}/layout`, body);
      viewTemplates();
    });
    const act = card.querySelector(".act");
    if (act) act.onclick = run(async () => { await save(); await api("POST", `/api/templates/${tid}/activate`); viewTemplates(); });
  });
  $("#pf").onsubmit = run(async (e) => {
    e.preventDefault();
    await api("PUT", "/api/part-types/" + encodeURIComponent(e.target.pt.value), { template_name: e.target.tn.value });
    viewTemplates();
  });
}

/* ------------------------------------------------------------ station */

async function viewStation() {
  const s = await api("GET", "/api/station");
  const users = isAdmin() ? await api("GET", "/api/users") : [];
  const a = s.agent;
  const main = $("#main");
  main.innerHTML = `<div class="grid2"><div class="card"><h2>${t("agent")}</h2>
      ${a ? `<table><tr><th>State</th><td class="st-${esc(a.state)}">${esc(a.state)}</td></tr><tr><th>Driver</th><td>${esc(a.driver)}</td></tr>
        <tr><th>${t("version")}</th><td>${esc(a.version)}</td></tr><tr><th>Inputs</th><td><code>${a.inputs == null ? "—" : a.inputs.toString(2).padStart(16, "0")}</code></td></tr>
        <tr><th>Driver process</th><td>${a.driver_process ? `pid ${esc(a.driver_process.pid || "—")}, ${a.driver_process.starts} started` : "in-process"}</td></tr>
        <tr><th>Stop</th><td>${a.stop_supported === false ? `<span class="err">${t("noStop")}</span>` : "lmc1_StopMark"}</td></tr>
        <tr><th>Last error</th><td>${a.last_error ? esc(a.last_error.call + " " + a.last_error.code + ": " + a.last_error.message) : "—"}</td></tr></table>`
        : `<p class="err">${esc(s.agent_error)}</p>`}
      <div class="row" style="margin-top:12px"><button id="sc">${t("connect")}</button><button id="sd">${t("disconnect")}</button><button id="sr">${t("reset")}</button></div></div>
    <div class="card"><h2>${t("portal")}</h2><table><tr><th>${t("version")}</th><td>${esc(s.portal_version)}</td></tr>
      <tr><th>Source</th><td>${esc(s.source)}</td></tr><tr><th>Open attempts</th><td>${s.dangling_attempts}</td></tr>
      <tr><th>Client</th><td>${s.is_station ? t("station") : t("office")}</td></tr></table></div></div>
    <div class="card"><h2>${t("users")}</h2><table><tr><th>${t("user")}</th><th>${t("role")}</th><th></th></tr>
      ${users.map((u) => `<tr><td>${esc(u.username)}</td><td>${esc(u.role)}</td><td>${u.active ? "" : "inactive"}</td></tr>`).join("")}</table>
      <form id="nu" class="row" style="margin-top:10px"><input name="u" placeholder="${t("user")}" required><input name="p" type="password" placeholder="${t("password")}" minlength="8" required>
      <select name="r"><option>viewer</option><option selected>operator</option><option>admin</option></select><button>${t("create")}</button></form></div>`;
  $("#sc").onclick = run(async () => { await api("POST", "/api/station/connect"); viewStation(); });
  $("#sd").onclick = run(async () => { await api("POST", "/api/station/disconnect"); viewStation(); });
  $("#sr").onclick = run(async () => { await api("POST", "/api/station/reset"); viewStation(); });
  $("#nu").onsubmit = run(async (e) => {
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

async function viewSettings() {
  const s = await api("GET", "/api/settings");
  const main = $("#main");
  if (!s.available) { main.innerHTML = `<div class="card"><p class="muted">${t("setNoFile")}</p></div>`; return; }
  const items = {};
  s.sections.forEach((sec) => sec.items.forEach((it) => (items[it.key] = it)));
  const name = (it) => it.key.split(".").pop();
  // Paths, the connection string and lists get a whole row; short values share one.
  const wide = (it) => it.type === "list" || /(^|_)dir$|file$|connection$/.test(name(it));
  const item = (it) => `<div class="sitem${wide(it) ? " wide" : ""}">
      <label title="${esc(it.help)}">${it.unclear ? `<span class="todo">●</span>` : ""}${esc(name(it))}</label>
      ${settingInput(it, !s.can_save)}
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
  $("#search").onclick = run(async () => {
    $("#found").innerHTML = `<p class="muted">${t("setSearching")}</p>`;
    const r = await api("POST", "/api/settings/search");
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
  applyChrome();
  const [, view, arg] = location.hash.split("/");
  if (view === "job" && arg) await viewJob(arg);
  else if (view === "batch" && arg) await viewBatch(arg);
  else if (view === "orders" && isOperator()) await viewOrders();
  else if (view === "history") await viewHistory();
  else if (view === "templates" && isAdmin()) await viewTemplates();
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
