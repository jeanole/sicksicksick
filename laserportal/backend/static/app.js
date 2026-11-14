/* Laser marking portal front-end: Queue, Job, History, Templates, Station (spec section 6). */
"use strict";

const T = {
  de: {
    "nav.queue": "Warteschlange", "nav.history": "Verlauf", "nav.templates": "Vorlagen", "nav.station": "Station",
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
    "nav.queue": "Queue", "nav.history": "History", "nav.templates": "Templates", "nav.station": "Station",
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
    if (ev.type === "state") { agent = ev; renderAgent(); }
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

async function viewQueue() {
  const main = $("#main");
  main.innerHTML = `<div class="card"><div class="row">
      <input id="q" style="flex:1" placeholder="${t("search")}" autofocus>
      ${isOperator() ? `<button id="manualBtn">${t("manual")}</button>` : ""}</div></div>
    <div class="card" id="qres"></div>`;
  const load = run(async () => {
    const q = $("#q").value.trim();
    const data = await api("GET", "/api/queue?q=" + encodeURIComponent(q));
    const res = $("#qres");
    if (!data.source_ok) { res.innerHTML = `<div class="warn">${t("sourceDown")}</div><p class="err">${esc(data.error)}</p>`; return; }
    if (!data.records.length) { res.innerHTML = `<p class="muted">${t("noRecords")}</p>`; return; }
    res.innerHTML = `<table><tr><th>${t("order")}</th><th>${t("pos")}</th><th>${t("part")}</th><th>${t("status")}</th></tr>
      ${data.records.map((r) => `<tr class="click" data-ref="${esc(r.ref)}"><td>${esc(r.order_no)}</td><td>${esc(r.position)}</td>
        <td>${esc(r.part_type)}</td><td>${r.job_status ? `<span class="badge b-${esc(r.job_status)}">${esc(r.job_status)}</span>` : ""}</td></tr>`).join("")}</table>`;
    res.querySelectorAll("tr.click").forEach((tr) => (tr.onclick = run(() => openRef(tr.dataset.ref))));
    return data;
  });
  let timer;
  $("#q").oninput = () => { clearTimeout(timer); timer = setTimeout(load, 300); };
  // A barcode scanner types the order or reference and sends Enter.
  $("#q").onkeydown = run(async (e) => {
    if (e.key !== "Enter") return;
    const data = await api("GET", "/api/queue?q=" + encodeURIComponent($("#q").value.trim()));
    const hits = (data.records || []).filter((r) => r.job_status !== "Marked");
    if (hits.length) await openRef(hits[0].ref);
  });
  if ($("#manualBtn")) $("#manualBtn").onclick = run(viewManual);
  await load();
}

async function openRef(ref) {
  const job = await api("POST", "/api/jobs/from-source", { ref });
  location.hash = "#/job/" + job.id;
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
        <button id="bMark" class="mark" ${!station || !loadedHere || st !== "Loaded" || job.status === "Unknown" ? "disabled" : ""}>${job.already_marked ? t("remark") : t("mark")}</button>
        <button id="bStop" class="stop">${t("stop")}</button>
        <span style="flex:1"></span>
        ${isOperator() && ["Open", "Failed"].includes(job.status) ? `<button id="bCancel" class="small">${t("cancelJob")}</button>` : ""}
      </div></div>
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
      await api("POST", `/api/jobs/${job.id}/mark`, { remark_reason: reason });
    });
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
  const main = $("#main");
  main.innerHTML = `<div class="card"><h2>${t("upload")}</h2><form id="uf" class="row">
      <input name="name" placeholder="${t("name")}" required pattern="[A-Za-z0-9_\\-]+"><input type="file" name="file" accept=".ezd" required>
      <button class="primary">${t("upload")}</button></form></div>
    ${data.templates.map((tp) => `<div class="card" data-tid="${tp.id}"><h2>${esc(tp.name)} v${tp.version}
      ${tp.active ? `<span class="badge b-Marked">${t("active")}</span>` : ""}
      ${tp.changed_on_disk ? `<span class="badge b-Failed">${t("changedOnDisk")}</span>` : ""}</h2>
      <p class="muted"><code>${esc(tp.ezd_file)}</code> · ${esc(tp.file_hash.slice(0, 12))}</p>
      <table><tr><th>${t("object")}</th><th>${t("sourceCol")}</th><th>${t("maxLen")}</th><th>${t("required")}</th><th>${t("kind")}</th><th>${t("notVariable")}</th></tr>
      ${tp.fields.map((f) => `<tr data-obj="${esc(f.object_name)}"><td><code>${esc(f.object_name)}</code><div class="muted">${esc(f.example || "")}</div></td>
        <td><input name="source_column" value="${esc(f.source_column || "")}"></td>
        <td><input name="max_length" type="number" min="1" style="width:100px" value="${f.max_length == null ? "" : f.max_length}"></td>
        <td><input name="required" type="checkbox" ${f.required ? "checked" : ""}></td>
        <td><select name="kind">${["text", "datamatrix", "qr"].map((k) => `<option ${k === f.kind ? "selected" : ""}>${k}</option>`).join("")}</select></td>
        <td><input name="notvar" type="checkbox" ${f.variable === 0 ? "checked" : ""} ${f.variable === 1 ? "disabled" : ""}>${f.variable === 1 ? ' <span class="err">serial/date</span>' : ""}</td></tr>`).join("")}</table>
      <div class="row" style="margin-top:10px"><button class="save">${t("save")}</button>${tp.active ? "" : `<button class="primary act">${t("activate")}</button>`}</div></div>`).join("")}
    <div class="card"><h2>${t("partTypes")}</h2><table>${data.part_types.map((p) => `<tr><td>${esc(p.part_type)}</td><td>${esc(p.template_name)}</td></tr>`).join("")}</table>
      <form id="pf" class="row" style="margin-top:10px"><input name="pt" placeholder="${t("part")}" required>
      <select name="tn">${[...new Set(data.templates.map((x) => x.name))].map((n) => `<option>${esc(n)}</option>`).join("")}</select>
      <button>${t("assign")}</button></form></div>`;

  $("#uf").onsubmit = run(async (e) => {
    e.preventDefault();
    await api("POST", "/api/templates", new FormData(e.target), true);
    viewTemplates();
  });
  main.querySelectorAll("[data-tid]").forEach((card) => {
    const tid = card.dataset.tid;
    const collect = () => [...card.querySelectorAll("tr[data-obj]")].map((tr) => {
      const g = (n) => tr.querySelector(`[name=${n}]`);
      const nv = g("notvar");
      const out = { object_name: tr.dataset.obj, source_column: g("source_column").value || null,
        max_length: g("max_length").value ? Number(g("max_length").value) : null,
        required: g("required").checked, kind: g("kind").value };
      if (!nv.disabled) out.variable = nv.checked ? false : null;
      return out;
    });
    const save = () => api("PUT", `/api/templates/${tid}/fields`, collect());
    card.querySelector(".save").onclick = run(async () => { await save(); toast("OK"); });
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

/* ------------------------------------------------------------ router */

let current = {};
const route = run(async () => {
  if (!me) return renderLogin();
  current = {};
  applyChrome();
  const [, view, arg] = location.hash.split("/");
  if (view === "job" && arg) await viewJob(arg);
  else if (view === "history") await viewHistory();
  else if (view === "templates" && isAdmin()) await viewTemplates();
  else if (view === "station" && isAdmin()) await viewStation();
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
