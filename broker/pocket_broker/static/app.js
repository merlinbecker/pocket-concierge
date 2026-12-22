// Broker-Seite (Spec 005): ohne Bibliotheken. Werte von Geheimnissen gehen nur hinaus, nie herein.
"use strict";

const API = "/broker/api/";
let csrf = "";
let state = null;
const DURATIONS = [["1h", "1 Stunde"], ["1d", "1 Tag"], ["7d", "7 Tage"], ["30d", "30 Tage"], ["unbefristet", "bis Widerruf"]];
const GITHUB_FIELDS = ["PDC_GITHUB_CLIENT_ID", "PDC_GITHUB_CLIENT_SECRET", "PDC_GITHUB_ALLOWED_ID"];
// Vorlagen für HTTP-Zugänge (Spec 029): füllen nur die Bindung, nie den Wert. grant = Identität für „gleich freigeben“.
const HTTP_PRESETS = {
  mistral: { name: "mistral", base: "https://api.mistral.ai", methods: "POST", paths: "/v1/audio/transcriptions",
    header: "Authorization: Bearer {secret}", attrs: "", prefix: "", grant: "dienst:pocket-server" },
};

const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
const fmt = (ts) => ts ? new Date(ts * 1000).toLocaleString("de-DE") : "–";

// Spec 071: Auf schmalen Bildschirmen werden Tabellen zu Karten; jede Zelle trägt dafür die Spaltenüberschrift.
function labelTables(root) {
  (root && root.tagName === "TABLE" ? [root] : (root || document).querySelectorAll("table.table")).forEach((t) => {
    const heads = Array.from(t.tHead ? t.tHead.rows[0].cells : []).map((c) => c.textContent.trim());
    Array.from(t.tBodies[0].rows).forEach((tr) => Array.from(tr.cells).forEach((td, i) => {
      if (td.colSpan > 1) td.classList.add("full");
      else if (heads[i]) td.dataset.label = heads[i]; else td.classList.add("cell-actions");
    }));
  });
}

// Spec 071: bekannte Identitäten für Auswahlfelder. Rollen aus PKB_ROLES, Dienste aus PKB_DELIVER_TARGETS (beides im
// Zustand), dazu alle Identitäten, die schon irgendwo vorkommen (Repos, Freigaben, Anfragen, MCP-Vorschläge).
function knownIdentities() {
  const ids = new Set();
  const add = (x) => { if (x && /^(rolle|dienst):[a-z0-9@._-]+$/.test(x)) ids.add(x); };
  (state.roles || []).forEach((r) => add("rolle:" + r));
  (state.services || []).forEach((x) => add("dienst:" + x));
  (state.grants || []).forEach((g) => add(g.identity));
  (state.requests || []).forEach((r) => add(r.identity));
  const gh = state.github || {};
  (gh.repos || []).forEach((e) => add(e.identity));
  (gh.requests || []).forEach((r) => add(r.identity));
  ((state.priv && state.priv.requests) || []).forEach((r) => add(r.identity));
  ((state.mcp && state.mcp.services) || []).forEach((m) => ((m.proposal && m.proposal.grants) || []).forEach((g) => add(g.identity)));
  const rank = (x) => (x.startsWith("rolle:") ? 0 : 1);
  return Array.from(ids).sort((x, y) => rank(x) - rank(y) || x.localeCompare(y));
}

function identityLabel(id) {
  const [kind, name] = [id.slice(0, id.indexOf(":")), id.slice(id.indexOf(":") + 1)];
  return (kind === "rolle" ? "Rolle " : "Dienst ") + name;
}

function emptyRow(tb, cols, text) {
  const tr = el("tr", undefined, "empty-row"); const td = el("td", text, "hint"); td.colSpan = cols; tr.appendChild(td); tb.appendChild(tr);
}

// Meldungen stehen in der mitlaufenden Leiste oben und zusätzlich am Formular: nichts schlägt still fehl.
function say(text, err) { const m = $("msg"); m.textContent = text || ""; m.className = err ? "err" : ""; }

function formSay(form, text, err) {
  say(text, err);
  if (!form) return;
  let m = form.querySelector(".form-msg");
  if (!m) { m = el("p", "", "form-msg"); m.setAttribute("role", "status"); form.appendChild(m); }
  m.textContent = text || ""; m.className = "form-msg" + (err ? " err" : "");
}

async function call(path, body, method) {
  const opts = { method: method || (body === undefined ? "GET" : "POST"), headers: {}, credentials: "same-origin" };
  if (opts.method !== "GET") { opts.headers["Content-Type"] = "application/json"; opts.headers["X-PKB-CSRF"] = csrf; opts.body = JSON.stringify(body || {}); }
  const r = await fetch(API + path, opts);
  let data = {};
  try { data = await r.json(); } catch (e) { data = {}; }
  if (!r.ok) {
    if (!data.message) {
      data.message = r.status === 401 ? "Anmeldung abgelaufen, bitte die Seite neu laden."
        : r.status === 403 ? "Abgelehnt (HTTP 403), bitte die Seite neu laden."
        : "Fehler HTTP " + r.status + ".";
    }
    const err = new Error(data.message); err.code = data.error; err.status = r.status; err.data = data; throw err;
  }
  return data;
}

// ---------- Anzeige ----------
function durationSelect(sel, value) {
  sel.textContent = "";
  DURATIONS.forEach(([v, t]) => { const o = el("option", t); o.value = v; if (v === (value || "7d")) o.selected = true; sel.appendChild(o); });
  return sel;
}

function button(text, cls, fn) { const b = el("button", text, cls || "small"); b.type = "button"; b.onclick = fn; return b; }

function action(fn, done) {
  return async () => {
    try { await fn(); say(done || "Erledigt."); await load(); }
    catch (e) { say(e.message, true); }
  };
}

function failed(form, e) { formSay(form, e.message, true); }

function render() {
  const st = state.status;
  const labels = { ready: "entsperrt", sealed: "VERSIEGELT", uninitialized: "nicht eingerichtet", unavailable: "nicht erreichbar", no_login: "entsperrt, Broker nicht angemeldet" };
  const v = $("vault"); v.textContent = "Tresor: " + (labels[st.vault] || st.vault) + (st.sealed_since ? " seit " + fmt(st.sealed_since) : ""); v.className = "state-" + st.vault;
  const l = $("lockstate"); l.textContent = st.locked ? "ALLES GESPERRT" : ""; l.className = st.locked ? "state-locked" : "";
  $("btn-lock").hidden = st.locked; $("btn-unlock").hidden = !st.locked;
  const pub = state.zone === "public";
  // Spec 034: von außen reicht die GitHub-Anmeldung des Eigentümers an der Frontdoor, kein Step-up mehr
  $("who").textContent = pub ? "Von außen angemeldet über GitHub (Eigentümer): " + (state.actor || "").replace(/^github:/, "")
      + (state.read_only ? " – mit Härtung H1 nur ansehen, Ändern im Tailnet" : "")
    : "Angemeldet über Tailscale: " + (state.actor || "").replace(/^tailnet:/, "");

  $("setup").hidden = st.vault !== "uninitialized" && $("init-key").hidden;
  $("setup-init").hidden = st.vault !== "uninitialized";
  $("unseal").hidden = st.vault !== "sealed";

  const rq = $("requests").tBodies[0]; rq.textContent = "";
  state.requests.filter((r) => r.state === "offen").forEach((r) => {
    const tr = el("tr"); [r.id, r.identity, r.secret, r.purpose, ""].forEach((t) => tr.appendChild(el("td", String(t))));
    const sel = durationSelect(el("select"), r.duration); tr.cells[4].appendChild(sel);
    const td = el("td");
    td.appendChild(button("Freigeben", "primary", action(() => call("requests/" + r.id + "/approve", { duration: sel.value }), "Freigegeben.")));
    td.appendChild(button("Ablehnen", "secondary", action(() => call("requests/" + r.id + "/deny", { reason: prompt("Begründung (optional)") || "" }), "Abgelehnt.")));
    tr.appendChild(td); rq.appendChild(tr);
  });

  const gr = $("grants").tBodies[0]; gr.textContent = "";
  if (!state.grants.length) emptyRow(gr, 6, "Keine aktiven Freigaben.");
  state.grants.forEach((g) => {
    const art = g.mode === "use" ? "benutzen" : g.mode === "mcp" ? "MCP: " + JSON.parse(g.tools || "[]").join(", ") : "ausliefern";
    const tr = el("tr"); [g.id, g.identity, g.secret, art, g.expires ? fmt(g.expires) : "bis Widerruf"].forEach((t) => tr.appendChild(el("td", String(t))));
    const td = el("td");
    td.appendChild(button("Entziehen", "danger", action(() => call("grants/" + g.id + "/revoke", {}), "Entzogen.")));
    const sel = durationSelect(el("select")); td.appendChild(sel);
    td.appendChild(button("Verlängern", "small", action(() => call("grants/" + g.id + "/extend", { duration: sel.value }), "Verlängert.")));
    tr.appendChild(td); gr.appendChild(tr);
  });

  const se = $("secrets").tBodies[0]; se.textContent = "";
  if (!state.secrets.length) emptyRow(se, 5, "Noch keine Geheimnisse.");
  const gs = $("grant-secret"); gs.textContent = "";
  state.secrets.forEach((s) => {
    const target = s.kind === "http" ? s.methods.join(",") + " " + s.base_url + " " + s.paths.join(" ")
      : s.kind === "github" ? "nur im Broker (Bereich GitHub)" : s.kind === "mcp" ? s.base_url + " (Bereich MCP-Dienste)" : "Dienst " + s.service + " / " + s.credential + " (" + s.fields.join(", ") + ")";
    const tr = el("tr"); [s.name, { http: "HTTP-Zugang", github: "GitHub-Zugang", mcp: "MCP-Dienst" }[s.kind] || "Dienst-Zugang", target, (s.hint ? s.hint + ", " : "") + "geändert " + fmt(s.updated)].forEach((t) => tr.appendChild(el("td", t)));
    const td = el("td");
    if (s.kind === "http") td.appendChild(button("Bearbeiten", "small", () => httpEdit(s)));
    td.appendChild(button("Löschen", "danger", action(async () => { if (confirm("Geheimnis " + s.name + " löschen? Freigaben verfallen.")) await call("secrets/" + encodeURIComponent(s.name) + "/delete", {}); }, "Gelöscht.")));
    tr.appendChild(td); se.appendChild(tr);
    if (s.kind !== "mcp") { const o = el("option", s.name); o.value = s.name; gs.appendChild(o); }   // MCP: eigene Freigabe mit Werkzeugen
  });

  const dl = $("identities"); dl.textContent = "";
  knownIdentities().forEach((x) => { const o = el("option", identityLabel(x)); o.value = x; dl.appendChild(o); });
  const sv = $("svc-service"); if (!sv.options.length) state.services.forEach((s) => { const o = el("option", s); o.value = s; sv.appendChild(o); });

  renderPriv();
  renderWebAccounts();
  if (window.renderGitHub) window.renderGitHub();
  if (window.renderMcp) window.renderMcp();
  if (window.renderClaude) window.renderClaude();
  if (window.renderOverview) window.renderOverview();
  labelTables();
}

// ---------- GitHub-Konten der Webseite (Spec 017) ----------
let waFound = null;

function siteChecks(box, known, chosen) {
  box.textContent = "";
  known.forEach((n) => {
    const l = el("label", undefined, "inline"); const c = el("input"); c.type = "checkbox"; c.value = n;
    c.checked = Array.isArray(chosen) && chosen.includes(n); l.appendChild(c); l.appendChild(document.createTextNode(" " + n)); box.appendChild(l);
  });
}

function chosenSites(box) { return Array.from(box.querySelectorAll("input:checked")).map((c) => c.value); }

function renderWebAccounts() {
  const wa = state.web_accounts || { accounts: [], sites: [], legacy: false };
  $("wa-legacy").hidden = !(wa.legacy && wa.accounts.length);
  const tb = $("wa-table").tBodies[0]; tb.textContent = "";
  if (!wa.accounts.length) emptyRow(tb, 4, "Noch keine Konten eingetragen.");
  wa.accounts.forEach((a) => {
    const tr = el("tr");
    tr.appendChild(el("td", (a.login || "–") + (a.owner ? " (Eigentümer)" : "")));
    tr.appendChild(el("td", String(a.id)));
    const sites = el("td");
    if (a.owner) sites.textContent = "alle, auch /broker/";
    else {
      const all = el("input"); all.type = "checkbox"; all.checked = a.sites === "*";
      const l = el("label", undefined, "inline"); l.appendChild(all); l.appendChild(document.createTextNode(" alle"));
      const box = el("div", undefined, "row"); siteChecks(box, wa.sites, a.sites === "*" ? [] : a.sites);
      box.hidden = all.checked; all.onchange = () => { box.hidden = all.checked; };
      sites.appendChild(l); sites.appendChild(box);
      sites.appendChild(button("Seiten speichern", "small", action(() => call("web-accounts/" + a.id + "/sites", { sites: all.checked ? "*" : chosenSites(box) }), "Seiten gespeichert.")));
    }
    tr.appendChild(sites);
    const td = el("td");
    if (!a.owner) {
      td.appendChild(button("Zum Eigentümer machen", "secondary", action(async () => { if (confirm("Eigentümer wird " + (a.login || a.id) + "? Nur der Eigentümer kommt öffentlich nach /broker/.")) await call("web-accounts/" + a.id + "/owner", {}); }, "Eigentümer übertragen.")));
      td.appendChild(button("Entfernen", "danger", action(async () => { if (confirm("Zugang für " + (a.login || a.id) + " entfernen? Seine Sitzungen enden.")) await call("web-accounts/" + a.id + "/delete", {}); }, "Entfernt.")));
    }
    tr.appendChild(td); tb.appendChild(tr);
  });
  const box = $("wa-sites");
  if (!box.dataset.ready) { siteChecks(box, wa.sites, []); box.dataset.ready = "1"; }
  box.hidden = $("wa-all").checked;
}

// ---------- Privilegierte Aktionen (Härtung H1) ----------
const PRIV_DURATIONS = [["1h", "1 Stunde"], ["1d", "1 Tag"], ["7d", "7 Tage"]];

async function approvePriv(id, mode, duration) {
  // Die Freigabe gilt nur für diese Anfrage (Hash), Art und Dauer.
  await call("priv/" + id + "/approve", { mode, duration });
}

function infoBlock(info) {
  const d = el("div");
  if (!info || !Object.keys(info).length) return d;
  if (info.current) d.appendChild(el("p", "Eingespielt ist " + info.current.slice(0, 12) + ". Neue Commits:", "hint"));
  if (info.commits && info.commits.length) d.appendChild(el("pre", info.commits.join("\n")));
  if (info.outside && info.outside.length) d.appendChild(el("p", "Außerhalb der Positivliste (deshalb Freigabe): " + info.outside.join(", "), "warn"));
  if (info.diffstat && info.diffstat.length) { const det = el("details"); det.appendChild(el("summary", "Diffstat")); det.appendChild(el("pre", info.diffstat.join("\n"))); d.appendChild(det); }
  return d;
}

function renderPriv() {
  const p = state.priv || { enabled: false, requests: [], grants: [] };
  $("priv").hidden = !p.enabled;
  $("priv-grants-card").hidden = !p.enabled;
  $("priv-tab").hidden = !p.enabled;
  if (!p.enabled) return;
  const box = $("priv-open"); box.textContent = "";
  const open = p.requests.filter((r) => r.state === "offen");
  if (!open.length) box.appendChild(el("p", "Keine offenen Anfragen.", "hint"));
  $("priv").hidden = !open.length;      // Spec 071: in „Anfragen“ nur, wenn etwas offen ist
  open.forEach((r) => {
    const d = r.display || {};
    const card = el("div", undefined, "priv-card" + (d.raw ? " raw" : ""));
    const head = el("p");
    head.appendChild(el("strong", "#" + r.id + " " + (d.title || r.action) + " "));
    head.appendChild(el("span", d.klass_label || d.klass, "badge" + (d.raw ? " raw" : "")));
    if (d.raw) head.appendChild(el("span", "voller root-Zugriff", "badge raw"));
    head.appendChild(el("span", " von " + r.identity + ", " + fmt(r.created)));
    card.appendChild(head);
    card.appendChild(el("pre", d.command || ""));
    const argv = el("details"); argv.appendChild(el("summary", "argv, Umgebung, Zeitlimit"));
    argv.appendChild(el("pre", JSON.stringify({ argv: d.argv, env: d.env, cwd: "/", timeout: d.timeout }, null, 1))); card.appendChild(argv);
    card.appendChild(el("p", "Zweck (Angabe der Rolle): " + (r.purpose || ""), "hint"));
    card.appendChild(el("p", "Hash " + r.hash, "mono"));
    card.appendChild(infoBlock(d.info));
    const row = el("div", undefined, "row actions");
    row.appendChild(button("Einmal freigeben", "primary", action(() => approvePriv(r.id, "once"), "Freigegeben, wird ausgeführt.")));
    if (!d.once_only) {
      const sel = el("select"); PRIV_DURATIONS.forEach(([v, t]) => { const o = el("option", t); o.value = v; sel.appendChild(o); });
      row.appendChild(sel);
      row.appendChild(button("Für diese Zeit freigeben (nur genau dieser Befehl)", "secondary", action(() => approvePriv(r.id, "window", sel.value), "Freigegeben.")));
    } else row.appendChild(el("span", "nur einmalig", "hint"));
    row.appendChild(button("Ablehnen", "danger", action(() => call("priv/" + r.id + "/deny", { reason: prompt("Begründung (optional)") || "" }), "Abgelehnt.")));
    card.appendChild(row);
    box.appendChild(card);
  });
  const gb = $("priv-grants").tBodies[0]; gb.textContent = "";
  if (!p.grants.length) emptyRow(gb, 6, "Keine Freigaben für eine Zeitspanne.");
  p.grants.forEach((g) => {
    const tr = el("tr"); [g.id, g.identity, g.action, g.hash.slice(0, 16) + "…", fmt(g.expires)].forEach((t) => tr.appendChild(el("td", String(t))));
    const td = el("td"); td.appendChild(button("Entziehen", "danger", action(() => call("priv/grants/" + g.id + "/revoke", {}), "Entzogen.")));
    tr.appendChild(td); gb.appendChild(tr);
  });
  const db = $("priv-done").tBodies[0]; db.textContent = "";
  if (!p.requests.some((r) => r.state !== "offen")) emptyRow(db, 5, "Noch keine erledigten Aktionen.");
  p.requests.filter((r) => r.state !== "offen").forEach((r) => {
    const tr = el("tr"); [r.id, r.identity, (r.display || {}).command || r.action, r.state].forEach((t) => tr.appendChild(el("td", String(t))));
    const td = el("td");
    if (r.exit_code !== null && r.exit_code !== undefined) td.appendChild(el("span", "Exit " + r.exit_code + " "));
    if (r.reason) td.appendChild(el("span", r.reason + " "));
    if (r.output) { const det = el("details"); det.appendChild(el("summary", "Ausgabe")); det.appendChild(el("pre", r.output, "priv-out")); td.appendChild(det); }
    tr.appendChild(td); db.appendChild(tr);
  });
}

// ---------- Protokoll (Spec 071: neueste zuerst, seitenweise, Bereich und Identität) ----------
const auditPage = { before: null, loaded: false };

function showChain(ok, msg) {
  state.chain = { ok, msg };
  $("chain").textContent = "Verkettung: " + (ok ? "unverändert" : "GESTÖRT – " + msg);
  $("chain").className = ok ? "hint" : "warn";
}

async function loadAudit(more) {
  const q = new URLSearchParams({ limit: "50" });
  [["actor", "audit-actor"], ["secret", "audit-secret"], ["event", "audit-event"], ["area", "audit-area"], ["identity", "audit-identity"]]
    .forEach(([k, id]) => { const v = $(id).value.trim(); if (v) q.set(k, v); });
  if (more && auditPage.before) q.set("before", auditPage.before);
  const a = await call("audit?" + q.toString());
  showChain(a.chain_ok, a.chain);
  const tb = $("audit").tBodies[0];
  if (!more) tb.textContent = "";
  a.entries.forEach((e) => { const tr = el("tr"); [fmt(e.ts), e.actor, e.event, e.secret, e.target, [e.result, e.detail].filter(Boolean).join(" · ")].forEach((t) => tr.appendChild(el("td", t || ""))); tb.appendChild(tr); });
  if (!more && !a.entries.length) emptyRow(tb, 6, "Keine Einträge.");
  auditPage.before = a.next_before; auditPage.loaded = true;
  $("audit-more").hidden = !a.next_before;
  labelTables($("audit"));
}
window.loadAudit = loadAudit;
window.auditPage = auditPage;

async function load() {
  try {
    state = await call("state"); csrf = state.csrf;
    // Prüfstand der Verkettung für die Übersicht; das Protokoll selbst lädt nur beim Öffnen und Filtern
    try { const a = await call("audit?limit=1"); showChain(a.chain_ok, a.chain); } catch (e) { state.chain = null; }
    render();
  } catch (e) { say(e.message, true); }
}

// ---------- Formulare ----------
function lines(text) { return text.split("\n").map((s) => s.trim()).filter(Boolean); }

function svcField(name) {
  const d = el("div", undefined, "field");
  const k = el("input"); k.value = name || ""; k.placeholder = "NAME"; k.className = "svc-key";
  const v = el("input"); v.type = "password"; v.autocomplete = "new-password"; v.placeholder = "Wert"; v.className = "svc-val";
  d.appendChild(k); d.appendChild(v); $("svc-fields").appendChild(d);
}

function svcPreset() {
  $("svc-fields").textContent = "";
  if ($("svc-preset").value === "github") { $("svc-name").value = "github-oauth"; $("svc-credential").value = "github-oauth"; GITHUB_FIELDS.forEach(svcField); }
  else svcField("");
}

$("btn-lock").onclick = action(() => call("lock", {}), "Alles gesperrt.");
$("btn-unlock").onclick = action(() => call("unlock", {}), "Sperre aufgehoben.");
$("svc-preset").onchange = svcPreset;

function httpPreset() {
  const p = HTTP_PRESETS[$("http-preset").value];
  $("http-grant-row").hidden = !p;
  $("http-grant").checked = Boolean(p);
  $("http-grant-who").textContent = p ? p.grant : "";
  if (!p) return;
  $("http-name").value = p.name; $("http-base").value = p.base; $("http-methods").value = p.methods;
  $("http-paths").value = p.paths; $("http-header").value = p.header; $("http-attrs").value = p.attrs; $("http-prefix").value = p.prefix;
}
$("http-preset").onchange = httpPreset;

// Bearbeiten (Spec 056): Formular mit der Bindung vorbelegen, nie mit dem Wert. Kopfzeile und Präfix zeigt der Broker
// nicht ganz; leer gelassen bleiben sie, wie sie sind. Leerer Wert = alter Wert bleibt, Freigaben bleiben.
let httpEditing = "";
function httpEditMode(name) {
  httpEditing = name || "";
  const on = Boolean(httpEditing);
  $("http-summary").textContent = on ? "HTTP-Zugang „" + httpEditing + "“ bearbeiten" : "HTTP-Zugang anlegen oder ersetzen";
  $("http-name").readOnly = on; $("http-preset").disabled = on;
  $("http-replace-row").hidden = on; $("http-cancel").hidden = !on;
  $("http-value").placeholder = on ? "leer lassen = alter Wert bleibt" : "";
  if (!on) { $("http-header").placeholder = ""; $("http-prefix").placeholder = ""; }
}
function httpEdit(s) {
  $("http-preset").value = ""; httpPreset();
  $("http-name").value = s.name; $("http-base").value = s.base_url || "";
  $("http-methods").value = (s.methods || []).join(", "); $("http-paths").value = (s.paths || []).join("\n");
  $("http-attrs").value = Object.entries(s.attributes || {}).map(([k, v]) => k + "=" + v).join("\n");
  $("http-header").value = ""; $("http-header").placeholder = "unverändert (" + (s.header || "Authorization") + ": …)";
  $("http-prefix").value = ""; $("http-prefix").placeholder = "unverändert";
  $("http-value").value = ""; $("http-replace").checked = false;
  httpEditMode(s.name);
  $("details-http").open = true; $("form-http").scrollIntoView({ block: "start" });
}
$("http-cancel").onclick = () => { httpEditMode(""); $("form-http").reset(); httpPreset(); };
$("svc-add").onclick = () => svcField("");

$("btn-init").onclick = async () => {
  if (!confirm("OpenBao jetzt initialisieren? Der Unseal-Schlüssel erscheint genau einmal.")) return;
  try {
    const r = await call("init", {});
    $("init-key-value").textContent = r.unseal_key; $("init-key").hidden = false; $("setup").hidden = false; $("setup-init").hidden = true;
    say("OpenBao eingerichtet. Schlüssel jetzt sichern.");
  } catch (e) { say(e.message, true); }
};

$("btn-init-done").onclick = () => {
  if ($("init-key-check").value.trim() !== $("init-key-value").textContent) { say("Der eingefügte Schlüssel stimmt nicht überein.", true); return; }
  $("init-key-value").textContent = ""; $("init-key-check").value = ""; $("init-key").hidden = true;
  say("Danke. Der Schlüssel ist jetzt nur noch bei dir."); load();
};

$("form-unseal").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const f = $("unseal-key"); const key = f.value; f.value = "";
  try { const r = await call("unseal", { key }); formSay(form, r.sealed ? "Fortschritt " + r.progress + "/" + r.t : "Tresor entsperrt."); await load(); }
  catch (e) { failed(form, e); }
};

$("form-http").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const attrs = {}; lines($("http-attrs").value).forEach((l) => { const i = l.indexOf("="); if (i > 0) attrs[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
  const body = { kind: "http", name: $("http-name").value.trim(), base_url: $("http-base").value.trim(), methods: $("http-methods").value.split(/[ ,]+/).filter(Boolean),
    paths: lines($("http-paths").value), header: $("http-header").value, attributes: attrs, redact_prefix: $("http-prefix").value.trim(), value: $("http-value").value, replace: $("http-replace").checked };
  $("http-value").value = "";
  if (httpEditing) {
    // nur Bindung schicken; Wert, Kopfzeile und Präfix nur, wenn neu eingetragen
    const upd = { base_url: body.base_url, methods: body.methods, paths: body.paths, attributes: body.attributes };
    if (body.header.trim()) upd.header = body.header;
    if (body.redact_prefix) upd.redact_prefix = body.redact_prefix;
    if (body.value) upd.value = body.value;
    body.value = "";
    try {
      await call("secrets/" + encodeURIComponent(httpEditing) + "/update", upd);
      const newValue = Boolean(upd.value); upd.value = "";
      formSay(form, "Geändert. " + (newValue ? "Neuer Wert gespeichert, Freigaben sind geblieben." : "Wert und Freigaben sind geblieben."));
      httpEditMode(""); form.reset(); httpPreset(); await load();
    } catch (e) { upd.value = ""; failed(form, e); }
    return;
  }
  const preset = HTTP_PRESETS[$("http-preset").value];
  const grantFor = preset && $("http-grant").checked && body.name === preset.name ? preset.grant : "";
  try {
    await call("secrets", body);
    if (grantFor) await call("grants", { identity: grantFor, secret: body.name, duration: "unbefristet" });
    formSay(form, grantFor ? "Gespeichert und freigegeben für " + grantFor + "." : "Gespeichert.");
    await load();
  } catch (e) { failed(form, e); }
};

$("form-service").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const fields = {};
  document.querySelectorAll("#svc-fields .field").forEach((d) => { const k = d.querySelector(".svc-key").value.trim(); const v = d.querySelector(".svc-val").value; if (k && v) fields[k] = v; });
  const body = { kind: "service", name: $("svc-name").value.trim(), service: $("svc-service").value, credential: $("svc-credential").value.trim(), fields, replace: $("svc-replace").checked };
  document.querySelectorAll("#svc-fields .svc-val").forEach((i) => { i.value = ""; });
  try { await call("secrets", body); formSay(form, "Gespeichert und ausgeliefert."); await load(); } catch (e) { failed(form, e); }
};

$("form-grant").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  try { await call("grants", { identity: $("grant-identity").value.trim(), secret: $("grant-secret").value, duration: $("grant-duration").value }); formSay(form, "Freigegeben."); await load(); }
  catch (e) { failed(form, e); }
};

$("wa-all").onchange = () => { $("wa-sites").hidden = $("wa-all").checked; };
$("wa-resolve").onclick = async () => {
  try { waFound = await call("web-accounts/resolve", { query: $("wa-query").value.trim() }); $("wa-found").textContent = (waFound.login || "?") + " → ID " + waFound.id; }
  catch (e) { waFound = null; $("wa-found").textContent = ""; say(e.message, true); }
};
$("form-wa").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const q = $("wa-query").value.trim();
  const id = waFound ? waFound.id : (/^[0-9]+$/.test(q) ? Number(q) : null);
  if (!id) { formSay(form, "Erst „Auflösen“ oder eine Konto-ID eingeben.", true); return; }
  const sites = $("wa-all").checked ? "*" : chosenSites($("wa-sites"));
  try { await call("web-accounts", { id, login: waFound ? waFound.login : "", sites }); $("wa-query").value = ""; $("wa-found").textContent = ""; waFound = null; formSay(form, "Konto hinzugefügt."); await load(); }
  catch (e) { failed(form, e); }
};

$("form-audit").onsubmit = (ev) => { ev.preventDefault(); loadAudit().catch((e) => formSay(ev.target, e.message, true)); };
$("audit-more").onclick = () => loadAudit(true).catch((e) => say(e.message, true));
$("audit-reset").onclick = () => { $("form-audit").reset(); loadAudit().catch((e) => say(e.message, true)); };

durationSelect($("grant-duration"));
svcPreset();
load();
setInterval(() => { if (document.visibilityState === "visible" && $("init-key").hidden) load(); }, 30000);
window.addEventListener("unhandledrejection", (ev) => { say("Fehler: " + ((ev.reason && ev.reason.message) || ev.reason), true); });
