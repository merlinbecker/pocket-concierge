// Broker-Seite, Bereich GitHub (Spec 022). Nutzt call, el, button, action, say, fmt aus app.js.
"use strict";

function ghSelect(options, value, onchange) {
  const s = el("select");
  options.forEach(([v, t]) => { const o = el("option", t); o.value = v; if (v === value) o.selected = true; s.appendChild(o); });
  s.onchange = onchange;
  return s;
}

function ghDisplay(r) {
  const d = r.display || {};
  const parts = [d.target || ""];
  if (d.pr) parts.push("PR #" + d.pr);
  if (d.head) parts.push("Kopf " + String(d.head).slice(0, 12));
  if (Array.isArray(d.refs)) d.refs.forEach((x) => parts.push(x.ref + " " + String(x.old).slice(0, 12) + "→" + String(x.new).slice(0, 12) + " (" + x.op + ")"));
  return parts.filter(Boolean).join(" · ");
}

// Spec 071: Regeln als Schalter. Oben Merge, Releases und Tags; feste Regeln ohne Schalter.
const GH_RULES_TOP = ["pr.merge", "pr.automerge", "release.write", "tag.push"];
const GH_ASK = "jedes Mal fragen";
const GH_ALLOW = "dauerhaft erlaubt, bis du es zurückstellst";

function ghSwitch(on, label, onchange) {
  const b = el("button", undefined, "switch" + (on ? " on" : ""));
  b.type = "button"; b.setAttribute("role", "switch"); b.setAttribute("aria-checked", on ? "true" : "false");
  b.setAttribute("aria-label", label);
  b.appendChild(el("span", undefined, "switch-handle"));
  b.onclick = onchange;
  return b;
}

function ghRuleItem(r) {
  const li = el("li", undefined, "rule");
  const text = el("div", undefined, "rule-text");
  text.appendChild(el("strong", r.label));
  const meta = el("div", undefined, "rule-meta");
  meta.appendChild(el("code", r.op));
  if (!r.fixed) {
    meta.appendChild(el("span", "Standard: " + (r.standard === "arbeiten" ? "erlaubt" : "fragen"), "tag"));
    if (r.klass !== r.standard) meta.appendChild(el("span", "geändert", "tag tag-orange"));
  }
  text.appendChild(meta);
  li.appendChild(text);
  const ctl = el("div", undefined, "rule-ctl");
  if (r.fixed) {
    ctl.appendChild(el("span", "immer fragen", "tag tag-red"));
  } else {
    const on = r.klass === "arbeiten";
    const state = el("span", on ? GH_ALLOW : GH_ASK, "rule-state" + (on ? " on" : ""));
    // an = arbeiten, aus = freigabe; der Standardwert geht als „standard“ an die API (wie bisher)
    const v = on ? "freigabe" : "arbeiten";
    ctl.appendChild(ghSwitch(on, r.label + ": " + (on ? GH_ALLOW : GH_ASK), () => {
      if (v === "arbeiten" && GH_RULES_TOP.includes(r.op)
          && !confirm("„" + r.label + "“ für alle Rollen in allen ihren Repos dauerhaft erlauben, bis du es zurückstellst?")) return;
      action(() => call("github/rules", { op: r.op, klass: v === r.standard ? "standard" : v }),
        "Regel geändert: " + r.label + " – " + (on ? GH_ASK : GH_ALLOW) + ".")();
    }));
    ctl.appendChild(state);
  }
  li.appendChild(ctl);
  return li;
}

// Spec 071: Steuerelemente je Repo, für die Tabelle (PC) und die kompakte Liste (Telefon) je neu erzeugt.
const GH_DEFAULT_LABEL = { freigabe: "Freigabe", frei: "frei (Fast-Forward)", "frei-nach-ci": "frei nach CI" };
const ghOpenRepos = new Set();   // aufgeklappte Zeilen der Liste bleiben beim Neuladen offen

function ghRepoControls(e) {
  const upd = (key) => function () { const v = this.value; action(() => call("github/repos/" + e.id + "/update", { [key]: v }), "Geändert.")(); };
  const selects = [
    ghSelect([["arbeiten", "arbeiten"], ["nur-lesen", "nur lesen"]], e.profile, upd("profile")),
    ghSelect([["freigabe", "Freigabe"], ["frei", "frei (Fast-Forward)"], ["frei-nach-ci", "frei nach CI"]], e.default_rule, upd("default_rule")),
    ghSelect([["freigabe", "Freigabe"], ["frei", "frei"]], e.workflow_rule, upd("workflow_rule")),
  ];
  selects.forEach((c) => { c.disabled = e.state !== "bestätigt"; });
  const buttons = e.state === "angefragt" ? [
    button("Bestätigen", "primary", action(() => call("github/repos/" + e.id + "/approve", {}), "Bestätigt.")),
    button("Ablehnen", "secondary", action(() => call("github/repos/" + e.id + "/deny", {}), "Abgelehnt.")),
  ] : [button("Entfernen", "danger", action(async () => { if (confirm(e.repo + " für " + e.identity + " entfernen?")) await call("github/repos/" + e.id + "/remove", {}); }, "Entfernt."))];
  return { selects, buttons };
}

function ghRepoState(e) {
  const td = el("td");
  td.appendChild(el("span", e.state === "angefragt" ? "angefragt" : "bestätigt", "tag " + (e.state === "angefragt" ? "tag-orange" : "tag-green")));
  if (e.state === "angefragt" && e.purpose) td.appendChild(el("div", e.purpose, "hint"));
  return td;
}

function ghRepoItem(e) {
  const c = ghRepoControls(e);
  const li = el("li", undefined, "repo-item" + (e.state === "angefragt" ? " requested" : ""));
  const head = el("div", undefined, "repo-head");
  const name = el("div", undefined, "repo-name");
  name.appendChild(el("span", e.repo, "mono")); name.appendChild(el("span", e.identity, "repo-who"));
  head.appendChild(name);
  const meta = el("div", undefined, "repo-meta");
  meta.appendChild(el("span", e.state === "angefragt" ? "angefragt" : "bestätigt", "tag " + (e.state === "angefragt" ? "tag-orange" : "tag-green")));
  meta.appendChild(el("span", "Default: " + (GH_DEFAULT_LABEL[e.default_rule] || e.default_rule), "repo-rule"));
  head.appendChild(meta);
  const body = el("div", undefined, "repo-body");
  ["Profil", "Default-Branch", "Workflow-Dateien"].forEach((t, i) => { const l = el("label", t); l.appendChild(c.selects[i]); body.appendChild(l); });
  const row = el("div", undefined, "actions"); c.buttons.forEach((bt) => row.appendChild(bt)); body.appendChild(row);
  if (e.state === "angefragt") {
    // offene Anfrage: immer offen, Knöpfe direkt erreichbar
    li.appendChild(head);
    if (e.purpose) li.appendChild(el("p", "Zweck (Angabe der Rolle): " + e.purpose, "hint"));
    li.appendChild(row);
    return li;
  }
  const det = el("details"); det.open = ghOpenRepos.has(e.id);
  det.ontoggle = () => { if (det.open) ghOpenRepos.add(e.id); else ghOpenRepos.delete(e.id); };
  const sum = el("summary"); sum.appendChild(head); det.appendChild(sum); det.appendChild(body);
  li.appendChild(det);
  return li;
}

// Spec 071: Auswahl „Für“ mit lesbaren Namen; „Andere …“ zeigt ein freies Feld. Wert steht immer im Eingabefeld.
const GH_OTHER = "__andere";
function ghIdentityPick(sel) {
  const input = $(sel.dataset.input); const other = $(sel.dataset.input + "-other");
  const cur = sel.value || "";
  const ids = knownIdentities();
  sel.textContent = "";
  const none = el("option", "– bitte wählen –"); none.value = ""; sel.appendChild(none);
  ids.forEach((x) => { const o = el("option", identityLabel(x) + " (" + x + ")"); o.value = x; sel.appendChild(o); });
  const o = el("option", "Andere …"); o.value = GH_OTHER; sel.appendChild(o);
  sel.value = ids.includes(cur) || cur === GH_OTHER ? cur : (cur ? GH_OTHER : "");
  if (!sel.dataset.ready) {
    sel.dataset.ready = "1";
    sel.addEventListener("change", () => {
      const andere = sel.value === GH_OTHER;
      other.hidden = !andere;
      input.value = andere ? "" : sel.value;
      if (andere) input.focus();
      input.dispatchEvent(new Event("change"));
    });
  }
  other.hidden = sel.value !== GH_OTHER;
}

window.renderGitHub = function () {
  const g = state.github;
  if (!g) return;
  const st = g.status;
  $("gh-status").textContent = st.token
    ? "Token: " + st.hint + (st.login ? ", Konto " + st.login : "") + (st.expires ? ", läuft ab " + st.expires : "")
      + " · Repos bestätigt: " + st.repos + " · Probe: " + (st.probe && st.probe.at ? (st.probe.ok ? "grün" : "rot") + " (" + fmt(st.probe.at) + ")" : "noch nicht")
    : "Noch kein GitHub-Zugang eingetragen.";
  const rot = $("gh-rotation");
  rot.textContent = "";
  rot.hidden = !(st.rotation === "alt" || st.rotation === "ersetzt");
  if (st.rotation === "alt") rot.textContent = "Nach der Umstellung: neues PAT erzeugen und hier ersetzen, dann das alte bei GitHub widerrufen (docs/anleitung-github-broker.md).";
  if (st.rotation === "ersetzt") {
    rot.appendChild(el("span", "Neues PAT eingetragen. Altes PAT bei GitHub widerrufen, dann bestätigen. "));
    rot.appendChild(button("Altes PAT widerrufen", "small", action(() => call("github/rotation", {}), "Rotation bestätigt.")));
  }

  const open = $("gh-open"); open.textContent = "";
  g.requests.filter((r) => r.state === "offen").forEach((r) => {
    const box = el("div", undefined, "priv-card");
    box.appendChild(el("strong", "#" + r.id + " " + r.identity + ": " + r.op + " in " + (r.repo || "Repo unbestimmt")));
    box.appendChild(el("p", ghDisplay(r)));
    box.appendChild(el("p", "Zweck (Angabe der Rolle): " + (r.purpose || "Zweck fehlt"), "hint"));
    box.appendChild(el("p", "Bindung " + String(r.hash).slice(0, 16) + " · einmalig, 60 Minuten", "hint"));
    const row = el("div", undefined, "actions");
    row.appendChild(button("Freigeben", "primary", action(() => call("github/requests/" + r.id + "/approve", {}), "Freigegeben.")));
    row.appendChild(button("Ablehnen", "secondary", action(() => call("github/requests/" + r.id + "/deny", { reason: prompt("Begründung (optional)") || "" }), "Abgelehnt.")));
    box.appendChild(row);
    open.appendChild(box);
  });
  $("req-gh").hidden = !open.children.length;

  // angefragte Repos auch in „Anfragen“ (dieselben Endpunkte wie in der Tabelle)
  const rr = $("gh-repo-requests"); rr.textContent = "";
  g.repos.filter((e) => e.state === "angefragt").forEach((e) => {
    const box = el("div", undefined, "priv-card");
    box.appendChild(el("strong", e.identity + " möchte " + e.repo + " nutzen"));
    box.appendChild(el("p", "Zweck (Angabe der Rolle): " + (e.purpose || "Zweck fehlt"), "hint"));
    box.appendChild(el("p", "Profil " + e.profile + " · Default-Branch " + e.default_rule + " · Workflow-Dateien " + e.workflow_rule, "hint"));
    const row = el("div", undefined, "actions");
    row.appendChild(button("Bestätigen", "primary", action(() => call("github/repos/" + e.id + "/approve", {}), "Bestätigt.")));
    row.appendChild(button("Ablehnen", "secondary", action(() => call("github/repos/" + e.id + "/deny", {}), "Abgelehnt.")));
    box.appendChild(row);
    rr.appendChild(box);
  });
  $("req-repos").hidden = !rr.children.length;

  document.querySelectorAll("select.identity-pick").forEach(ghIdentityPick);
  const filter = $("gh-repos-filter"); const want = filter.value;
  filter.textContent = ""; const all = el("option", "alle"); all.value = ""; filter.appendChild(all);
  Array.from(new Set(g.repos.map((e) => e.identity))).sort().forEach((id) => {
    const o = el("option", id); o.value = id; if (id === want) o.selected = true; filter.appendChild(o);
  });
  const tb = $("gh-repos").tBodies[0]; tb.textContent = "";
  const list = $("gh-repos-list"); list.textContent = "";
  const shown = g.repos.filter((e) => !filter.value || e.identity === filter.value);
  if (!shown.length) { emptyRow(tb, 7, "Noch keine Repos eingetragen."); list.appendChild(el("li", "Noch keine Repos eingetragen.", "empty")); }
  // angefragte zuerst, damit sie auf dem Telefon nicht in der Liste untergehen
  shown.slice().sort((x, y) => (x.state === "angefragt" ? 0 : 1) - (y.state === "angefragt" ? 0 : 1)).forEach((e) => {
    const c = ghRepoControls(e);
    const tr = el("tr");
    tr.appendChild(el("td", e.identity)); tr.appendChild(el("td", e.repo, "mono"));
    tr.appendChild(ghRepoState(e));
    c.selects.forEach((sel) => { const td = el("td"); td.appendChild(sel); tr.appendChild(td); });
    const td = el("td"); c.buttons.forEach((bt) => td.appendChild(bt)); tr.appendChild(td);
    tb.appendChild(tr);
    list.appendChild(ghRepoItem(e));
  });
  const editable = g.rules.filter((r) => !r.per_repo && !r.fixed);
  const top = $("gh-rules-top"); top.textContent = "";
  GH_RULES_TOP.forEach((op) => { const r = editable.find((x) => x.op === op); if (r) top.appendChild(ghRuleItem(r)); });
  const rest = $("gh-rules"); rest.textContent = "";
  editable.filter((r) => !GH_RULES_TOP.includes(r.op)).forEach((r) => rest.appendChild(ghRuleItem(r)));
  const fixed = $("gh-rules-fixed"); fixed.textContent = "";
  g.rules.filter((r) => r.fixed).forEach((r) => fixed.appendChild(ghRuleItem(r)));
};

// Spec 071: erledigte GitHub-Anfragen im Protokoll, seitenweise über GET github/requests
const ghLog = { before: null, loaded: false };
async function loadGhLog(more) {
  const q = new URLSearchParams({ limit: "50" });
  const who = $("ghlog-identity").value.trim(); if (who) q.set("identity", who);
  if (more && ghLog.before) q.set("before", ghLog.before);
  const r = await call("github/requests?" + q.toString());
  const db = $("gh-done").tBodies[0];
  if (!more) db.textContent = "";
  r.requests.forEach((x) => {
    const tr = el("tr"); [x.id, x.identity, x.repo || "-", x.op + " " + ghDisplay(x), x.state + (x.actor ? " (" + x.actor + ")" : "")].forEach((t) => tr.appendChild(el("td", String(t)))); db.appendChild(tr);
  });
  if (!more && !r.requests.length) emptyRow(db, 5, "Keine erledigten GitHub-Anfragen.");
  ghLog.before = r.next_before; ghLog.loaded = true;
  $("ghlog-more").hidden = !r.next_before;
  labelTables($("gh-done"));
}
window.loadGhLog = loadGhLog;
window.ghLog = ghLog;
$("form-ghlog").addEventListener("submit", (ev) => { ev.preventDefault(); loadGhLog().catch((e) => formSay(ev.target, e.message, true)); });
$("ghlog-more").onclick = () => loadGhLog(true).catch((e) => say(e.message, true));
$("gh-repos-filter").onchange = () => { window.renderGitHub(); labelTables($("gh-repos")); };
// Nach „Andere …“ zurück zur Auswahl, wenn das freie Feld leer ist
document.querySelectorAll("select.identity-pick").forEach((sel) => {
  $(sel.dataset.input).addEventListener("input", function () { if (sel.value !== GH_OTHER) sel.value = GH_OTHER; });
});

(function () {
  const repoForm = $("form-gh-repo");
  repoForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      await call("github/repos", { identity: $("gh-identity").value.trim(), repo: $("gh-repo").value.trim(), profile: $("gh-profile").value, default_rule: $("gh-default").value, workflow_rule: $("gh-workflow").value });
      formSay(repoForm, "Eingetragen."); $("gh-repo").value = ""; await load();
    } catch (e) { failed(repoForm, e); }
  });
  $("gh-suggest-load").onclick = async () => {
    try {
      const r = await call("github/suggestions");
      const dl = $("gh-suggest"); dl.textContent = "";
      r.repos.forEach((n) => { const o = el("option"); o.value = n; dl.appendChild(o); });
      formSay(repoForm, r.repos.length + " Repos erreichbar, im Feld „Repo“ auswählbar.");
    } catch (e) { formSay(repoForm, e.message, true); }
  };
  // Spec 070: Sammel-Eintrag. Vorausgewählt ist alles außer den Ausnahmen (PKB_GITHUB_BULK_EXCLUDE);
  // schon bestätigte Repos der Identität sind markiert und nicht wählbar (der Server überspringt sie ohnehin).
  const bulkForm = $("form-gh-bulk");
  const bulk = { repos: [], excluded: new Set() };
  const bulkIdentity = () => $("gh-bulk-identity").value.trim();
  const bulkBoxes = () => Array.from($("gh-bulk-list").querySelectorAll("input[type=checkbox]:not(:disabled)"));
  const bulkCount = () => {
    const n = bulkBoxes().filter((c) => c.checked).length;
    $("gh-bulk-count").textContent = bulk.repos.length ? n + " von " + bulk.repos.length + " ausgewählt" : "";
    $("gh-bulk-submit").disabled = n === 0;
  };
  const bulkRender = () => {
    const list = $("gh-bulk-list"); list.textContent = "";
    const id = bulkIdentity();
    const have = {};
    ((state.github && state.github.repos) || []).filter((e) => e.identity === id).forEach((e) => { have[e.repo] = e.state; });
    bulk.repos.forEach((name) => {
      const li = el("li"); const label = el("label"); const box = el("input");
      box.type = "checkbox"; box.value = name;
      const mark = [];
      if (have[name] === "bestätigt") { box.disabled = true; mark.push("schon bestätigt"); label.className = "done"; }
      else {
        box.checked = !bulk.excluded.has(name);
        if (bulk.excluded.has(name)) mark.push("ausgenommen");
        if (have[name] === "angefragt") mark.push("angefragt");
      }
      box.onchange = bulkCount;
      label.appendChild(box); label.appendChild(el("span", name));
      mark.forEach((m) => label.appendChild(el("span", m, "badge")));
      li.appendChild(label); list.appendChild(li);
    });
    list.hidden = !bulk.repos.length;
    $("gh-bulk-all").disabled = $("gh-bulk-none").disabled = !bulk.repos.length;
    bulkCount();
  };
  $("gh-bulk-identity").addEventListener("change", bulkRender);
  $("gh-bulk-load").onclick = async () => {
    try {
      const r = await call("github/suggestions");
      bulk.repos = r.repos; bulk.excluded = new Set(r.excluded || []);
      $("gh-bulk-result").textContent = "";
      bulkRender();
      formSay(bulkForm, r.repos.length + " Repos erreichbar" + (bulk.excluded.size ? ", " + bulk.excluded.size + " ausgenommen" : "") + ".");
    } catch (e) { formSay(bulkForm, e.message, true); }
  };
  $("gh-bulk-all").onclick = () => { bulkBoxes().forEach((c) => { c.checked = true; }); bulkCount(); };
  $("gh-bulk-none").onclick = () => { bulkBoxes().forEach((c) => { c.checked = false; }); bulkCount(); };
  bulkForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const repos = bulkBoxes().filter((c) => c.checked).map((c) => c.value);
    if (!repos.length) return;
    if (!confirm(repos.length + " Repos für " + bulkIdentity() + " eintragen?")) return;
    const out = $("gh-bulk-result"); out.textContent = "";
    try {
      const r = await call("github/repos/bulk", { identity: bulkIdentity(), repos, profile: $("gh-bulk-profile").value, default_rule: $("gh-bulk-default").value, workflow_rule: $("gh-bulk-workflow").value });
      const n = { eingetragen: 0, vorhanden: 0, fehler: 0 };
      r.results.forEach((x) => {
        n[x.result] = (n[x.result] || 0) + 1;
        if (x.result !== "eingetragen") out.appendChild(el("li", x.repo + ": " + x.result + (x.message ? " (" + x.message + ")" : ""), x.result));
      });
      formSay(bulkForm, n.eingetragen + " eingetragen, " + n.vorhanden + " schon vorhanden, " + n.fehler + " Fehler.", n.fehler > 0);
      await load(); bulkRender();
    } catch (e) { failed(bulkForm, e); }
  });
  const tokenForm = $("form-gh-token");
  tokenForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const input = $("gh-token");
    try {
      const r = await call("github/token", { value: input.value });
      input.value = "";
      formSay(tokenForm, "Gespeichert. Prüfung bei GitHub: " + (r.check.status === 200 ? "ok, Konto " + r.check.login : "HTTP " + r.check.status + (r.check.error ? " (" + r.check.error + ")" : "")), r.check.status !== 200);
      await load();
    } catch (e) { input.value = ""; failed(tokenForm, e); }
  });
  $("gh-token-check").onclick = async () => {
    try { const r = await call("github/token/check", {}); formSay(tokenForm, "Prüfung: " + (r.check.status === 200 ? "ok, Konto " + r.check.login : "HTTP " + r.check.status), r.check.status !== 200); await load(); }
    catch (e) { formSay(tokenForm, e.message, true); }
  };
})();
