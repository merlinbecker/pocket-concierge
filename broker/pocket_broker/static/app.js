// Broker-Seite (Spec 005): ohne Bibliotheken. Werte von Geheimnissen gehen nur hinaus, nie herein.
"use strict";

const API = "/broker/api/";
let csrf = "";
let state = null;
const DURATIONS = [["1h", "1 Stunde"], ["1d", "1 Tag"], ["7d", "7 Tage"], ["30d", "30 Tage"], ["unbefristet", "bis Widerruf"]];
const GITHUB_FIELDS = ["PDC_GITHUB_CLIENT_ID", "PDC_GITHUB_CLIENT_SECRET", "PDC_GITHUB_ALLOWED_ID"];

const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
const fmt = (ts) => ts ? new Date(ts * 1000).toLocaleString("de-DE") : "–";

function say(text, err) { const m = $("msg"); m.textContent = text || ""; m.className = err ? "err" : ""; }

async function call(path, body, method) {
  const opts = { method: method || (body === undefined ? "GET" : "POST"), headers: {}, credentials: "same-origin" };
  if (opts.method !== "GET") { opts.headers["Content-Type"] = "application/json"; opts.headers["X-PKB-CSRF"] = csrf; opts.body = JSON.stringify(body || {}); }
  const r = await fetch(API + path, opts);
  let data = {};
  try { data = await r.json(); } catch (e) { data = { message: "HTTP " + r.status }; }
  if (!r.ok) {
    if (data.error === "stepup") {
      say("Bitte zuerst mit dem Passkey bestätigen …");
      if (await stepup()) return call(path, body, method);
    }
    const err = new Error(data.message || ("HTTP " + r.status)); err.code = data.error; throw err;
  }
  return data;
}

// ---------- WebAuthn ----------
const b64u = {
  dec: (s) => { s = s.replace(/-/g, "+").replace(/_/g, "/"); while (s.length % 4) s += "="; return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer; },
  enc: (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""),
};

function creationOptions(o) {
  if (window.PublicKeyCredential && PublicKeyCredential.parseCreationOptionsFromJSON) return PublicKeyCredential.parseCreationOptionsFromJSON(o);
  o.challenge = b64u.dec(o.challenge); o.user.id = b64u.dec(o.user.id);
  (o.excludeCredentials || []).forEach((c) => { c.id = b64u.dec(c.id); });
  return o;
}

function requestOptions(o) {
  if (window.PublicKeyCredential && PublicKeyCredential.parseRequestOptionsFromJSON) return PublicKeyCredential.parseRequestOptionsFromJSON(o);
  o.challenge = b64u.dec(o.challenge);
  (o.allowCredentials || []).forEach((c) => { c.id = b64u.dec(c.id); });
  return o;
}

function credJSON(c) {
  if (typeof c.toJSON === "function") return c.toJSON();
  const r = c.response, out = { id: c.id, rawId: b64u.enc(c.rawId), type: c.type, clientExtensionResults: c.getClientExtensionResults(), response: { clientDataJSON: b64u.enc(r.clientDataJSON) } };
  if (r.attestationObject) { out.response.attestationObject = b64u.enc(r.attestationObject); if (r.getTransports) out.response.transports = r.getTransports(); }
  if (r.authenticatorData) { out.response.authenticatorData = b64u.enc(r.authenticatorData); out.response.signature = b64u.enc(r.signature); if (r.userHandle) out.response.userHandle = b64u.enc(r.userHandle); }
  return out;
}

async function stepup() {
  try {
    const o = await call("passkey/options", { purpose: "stepup" });
    const cred = await navigator.credentials.get({ publicKey: requestOptions(o.options) });
    await call("passkey/stepup", { credential: credJSON(cred) });
    say("Bestätigt für 15 Minuten.");
    await load();
    return true;
  } catch (e) { say("Bestätigung fehlgeschlagen: " + e.message, true); return false; }
}

async function registerPasskey(name) {
  try {
    const o = await call("passkey/options", { purpose: "register" });
    const cred = await navigator.credentials.create({ publicKey: creationOptions(o.options) });
    const r = await call("passkey/register", { credential: credJSON(cred), name, setup_code: $("setup-code").value.trim() });
    $("setup-code").value = "";
    say(r.first ? "Erster Passkey angelegt. Einrichtungsmodus ist jetzt zu." : "Passkey angelegt.");
    await load();
  } catch (e) { say("Passkey nicht angelegt: " + e.message, true); }
}

// ---------- Anzeige ----------
function durationSelect(sel, value) {
  sel.textContent = "";
  DURATIONS.forEach(([v, t]) => { const o = el("option", t); o.value = v; if (v === (value || "7d")) o.selected = true; sel.appendChild(o); });
  return sel;
}

function button(text, cls, fn) { const b = el("button", text, cls || "small"); b.type = "button"; b.onclick = fn; return b; }

function action(fn, done) {
  return async () => { try { await fn(); say(done || "Erledigt."); await load(); } catch (e) { say(e.message, true); } };
}

function render() {
  const st = state.status;
  const labels = { ready: "entsperrt", sealed: "VERSIEGELT", uninitialized: "nicht eingerichtet", unavailable: "nicht erreichbar", no_login: "entsperrt, Broker nicht angemeldet" };
  const v = $("vault"); v.textContent = "Tresor: " + (labels[st.vault] || st.vault) + (st.sealed_since ? " seit " + fmt(st.sealed_since) : ""); v.className = "state-" + st.vault;
  const l = $("lockstate"); l.textContent = st.locked ? "ALLES GESPERRT" : ""; l.className = st.locked ? "state-locked" : "";
  $("btn-lock").hidden = st.locked; $("btn-unlock").hidden = !st.locked;
  $("stepup").textContent = state.stepup > 0 ? "Passkey bestätigt (" + Math.ceil(state.stepup / 60) + " min)" : "";
  $("btn-stepup").hidden = state.passkeys.length === 0;

  const noPasskey = state.passkeys.length === 0;
  $("setup").hidden = !(noPasskey || st.vault === "uninitialized") && $("init-key").hidden;
  $("setup-passkey").hidden = !(noPasskey && st.setup_open);
  $("setup-code-field").hidden = !st.setup_code_required;
  $("setup-init").hidden = st.vault !== "uninitialized";
  $("unseal").hidden = st.vault !== "sealed";

  const rq = $("requests").tBodies[0]; rq.textContent = "";
  state.requests.filter((r) => r.state === "offen").forEach((r) => {
    const tr = el("tr"); [r.id, r.identity, r.secret, r.purpose, ""].forEach((t) => tr.appendChild(el("td", String(t))));
    const sel = durationSelect(el("select"), r.duration); tr.cells[4].appendChild(sel);
    const td = el("td");
    td.appendChild(button("Freigeben", "small", action(() => call("requests/" + r.id + "/approve", { duration: sel.value }), "Freigegeben.")));
    td.appendChild(button("Ablehnen", "secondary", action(() => call("requests/" + r.id + "/deny", { reason: prompt("Begründung (optional)") || "" }), "Abgelehnt.")));
    tr.appendChild(td); rq.appendChild(tr);
  });

  const gr = $("grants").tBodies[0]; gr.textContent = "";
  state.grants.forEach((g) => {
    const tr = el("tr"); [g.id, g.identity, g.secret, g.mode === "use" ? "benutzen" : "ausliefern", g.expires ? fmt(g.expires) : "bis Widerruf"].forEach((t) => tr.appendChild(el("td", String(t))));
    const td = el("td");
    td.appendChild(button("Entziehen", "danger", action(() => call("grants/" + g.id + "/revoke", {}), "Entzogen.")));
    const sel = durationSelect(el("select")); td.appendChild(sel);
    td.appendChild(button("Verlängern", "small", action(() => call("grants/" + g.id + "/extend", { duration: sel.value }), "Verlängert.")));
    tr.appendChild(td); gr.appendChild(tr);
  });

  const se = $("secrets").tBodies[0]; se.textContent = "";
  const gs = $("grant-secret"); gs.textContent = "";
  state.secrets.forEach((s) => {
    const target = s.kind === "http" ? s.methods.join(",") + " " + s.base_url + " " + s.paths.join(" ") : "Dienst " + s.service + " / " + s.credential + " (" + s.fields.join(", ") + ")";
    const tr = el("tr"); [s.name, s.kind === "http" ? "HTTP-Zugang" : "Dienst-Zugang", target, (s.hint ? s.hint + ", " : "") + "geändert " + fmt(s.updated)].forEach((t) => tr.appendChild(el("td", t)));
    const td = el("td"); td.appendChild(button("Löschen", "danger", action(async () => { if (confirm("Geheimnis " + s.name + " löschen? Freigaben verfallen.")) await call("secrets/" + encodeURIComponent(s.name) + "/delete", {}); }, "Gelöscht.")));
    tr.appendChild(td); se.appendChild(tr);
    const o = el("option", s.name); o.value = s.name; gs.appendChild(o);
  });

  const dl = $("identities"); dl.textContent = "";
  state.roles.forEach((r) => { const o = el("option"); o.value = "rolle:" + r; dl.appendChild(o); });
  state.services.forEach((s) => { const o = el("option"); o.value = "dienst:" + s; dl.appendChild(o); });
  const sv = $("svc-service"); if (!sv.options.length) state.services.forEach((s) => { const o = el("option", s); o.value = s; sv.appendChild(o); });

  const pk = $("passkeys"); pk.textContent = "";
  state.passkeys.forEach((p) => {
    const li = el("li", p.name + " – angelegt " + fmt(p.created) + ", zuletzt " + fmt(p.last_used) + " ");
    if (state.passkeys.length > 1) li.appendChild(button("Entfernen", "secondary", action(() => call("passkey/" + p.id + "/delete", {}), "Entfernt.")));
    pk.appendChild(li);
  });
  $("btn-pk-add").disabled = noPasskey;
  renderPriv();
}

// ---------- Privilegierte Aktionen (Härtung H1) ----------
const PRIV_DURATIONS = [["1h", "1 Stunde"], ["1d", "1 Tag"], ["7d", "7 Tage"]];

async function approvePriv(id, mode, duration) {
  // Eigene Passkey-Bestätigung je Freigabe; die Challenge gilt nur für diese Anfrage, Art und Dauer.
  const o = await call("priv/" + id + "/options", { mode, duration });
  const cred = await navigator.credentials.get({ publicKey: requestOptions(o.options) });
  await call("priv/" + id + "/approve", { mode, duration, credential: credJSON(cred) });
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
  if (!p.enabled) return;
  const box = $("priv-open"); box.textContent = "";
  const open = p.requests.filter((r) => r.state === "offen");
  if (!open.length) box.appendChild(el("p", "Keine offenen Anfragen.", "hint"));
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
    const row = el("div", undefined, "row");
    row.appendChild(button("Einmal freigeben (Passkey)", "", action(() => approvePriv(r.id, "once"), "Freigegeben, wird ausgeführt.")));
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
  p.grants.forEach((g) => {
    const tr = el("tr"); [g.id, g.identity, g.action, g.hash.slice(0, 16) + "…", fmt(g.expires)].forEach((t) => tr.appendChild(el("td", String(t))));
    const td = el("td"); td.appendChild(button("Entziehen", "danger", action(() => call("priv/grants/" + g.id + "/revoke", {}), "Entzogen.")));
    tr.appendChild(td); gb.appendChild(tr);
  });
  const db = $("priv-done").tBodies[0]; db.textContent = "";
  p.requests.filter((r) => r.state !== "offen").forEach((r) => {
    const tr = el("tr"); [r.id, r.identity, (r.display || {}).command || r.action, r.state].forEach((t) => tr.appendChild(el("td", String(t))));
    const td = el("td");
    if (r.exit_code !== null && r.exit_code !== undefined) td.appendChild(el("span", "Exit " + r.exit_code + " "));
    if (r.reason) td.appendChild(el("span", r.reason + " "));
    if (r.output) { const det = el("details"); det.appendChild(el("summary", "Ausgabe")); det.appendChild(el("pre", r.output, "priv-out")); td.appendChild(det); }
    tr.appendChild(td); db.appendChild(tr);
  });
}

async function loadAudit() {
  const q = new URLSearchParams({ actor: $("audit-actor").value, secret: $("audit-secret").value, event: $("audit-event").value });
  const a = await call("audit?" + q.toString());
  $("chain").textContent = "Verkettung: " + (a.chain_ok ? "unverändert" : "GESTÖRT – " + a.chain);
  $("chain").className = a.chain_ok ? "" : "warn";
  const tb = $("audit").tBodies[0]; tb.textContent = "";
  a.entries.forEach((e) => { const tr = el("tr"); [fmt(e.ts), e.actor, e.event, e.secret, e.target, [e.result, e.detail].filter(Boolean).join(" · ")].forEach((t) => tr.appendChild(el("td", t || ""))); tb.appendChild(tr); });
}

async function load() {
  try { state = await call("state"); csrf = state.csrf; render(); await loadAudit(); } catch (e) { say(e.message, true); }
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

$("btn-stepup").onclick = stepup;
$("btn-lock").onclick = action(() => call("lock", {}), "Alles gesperrt.");
$("btn-unlock").onclick = action(() => call("unlock", {}), "Sperre aufgehoben.");
$("btn-pk-first").onclick = () => registerPasskey($("pk-first-name").value);
$("btn-pk-add").onclick = () => registerPasskey($("pk-name").value);
$("svc-preset").onchange = svcPreset;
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
  const f = $("unseal-key"); const key = f.value; f.value = "";
  try { const r = await call("unseal", { key }); say(r.sealed ? "Fortschritt " + r.progress + "/" + r.t : "Tresor entsperrt."); await load(); }
  catch (e) { say(e.message, true); }
};

$("form-http").onsubmit = async (ev) => {
  ev.preventDefault();
  const attrs = {}; lines($("http-attrs").value).forEach((l) => { const i = l.indexOf("="); if (i > 0) attrs[l.slice(0, i).trim()] = l.slice(i + 1).trim(); });
  const body = { kind: "http", name: $("http-name").value.trim(), base_url: $("http-base").value.trim(), methods: $("http-methods").value.split(/[ ,]+/).filter(Boolean),
    paths: lines($("http-paths").value), header: $("http-header").value, attributes: attrs, redact_prefix: $("http-prefix").value.trim(), value: $("http-value").value, replace: $("http-replace").checked };
  $("http-value").value = "";
  try { await call("secrets", body); say("Gespeichert."); await load(); } catch (e) { say(e.message, true); }
};

$("form-service").onsubmit = async (ev) => {
  ev.preventDefault();
  const fields = {};
  document.querySelectorAll("#svc-fields .field").forEach((d) => { const k = d.querySelector(".svc-key").value.trim(); const v = d.querySelector(".svc-val").value; if (k && v) fields[k] = v; });
  const body = { kind: "service", name: $("svc-name").value.trim(), service: $("svc-service").value, credential: $("svc-credential").value.trim(), fields, replace: $("svc-replace").checked };
  document.querySelectorAll("#svc-fields .svc-val").forEach((i) => { i.value = ""; });
  try { await call("secrets", body); say("Gespeichert und ausgeliefert."); await load(); } catch (e) { say(e.message, true); }
};

$("form-grant").onsubmit = async (ev) => {
  ev.preventDefault();
  try { await call("grants", { identity: $("grant-identity").value.trim(), secret: $("grant-secret").value, duration: $("grant-duration").value }); say("Freigegeben."); await load(); }
  catch (e) { say(e.message, true); }
};

$("form-audit").onsubmit = (ev) => { ev.preventDefault(); loadAudit().catch((e) => say(e.message, true)); };

durationSelect($("grant-duration"));
svcPreset();
load();
setInterval(() => { if (document.visibilityState === "visible" && $("init-key").hidden) load(); }, 30000);
