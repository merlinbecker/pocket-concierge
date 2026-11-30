// Broker-Seite, Bereich GitHub (Spec 022). Nutzt call, el, button, action, say, fmt aus app.js.
"use strict";

const GH_KLASS = { arbeiten: "frei (arbeiten)", freigabe: "Freigabe" };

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
    box.appendChild(button("Freigeben", "small", action(() => call("github/requests/" + r.id + "/approve", {}), "Freigegeben.")));
    box.appendChild(button("Ablehnen", "secondary", action(() => call("github/requests/" + r.id + "/deny", { reason: prompt("Begründung (optional)") || "" }), "Abgelehnt.")));
    open.appendChild(box);
  });

  const tb = $("gh-repos").tBodies[0]; tb.textContent = "";
  g.repos.forEach((e) => {
    const tr = el("tr");
    [e.identity, e.repo, e.state === "angefragt" ? "angefragt: " + (e.purpose || "") : "bestätigt"].forEach((t) => tr.appendChild(el("td", t)));
    const upd = (key) => function () { const v = this.value; action(() => call("github/repos/" + e.id + "/update", { [key]: v }), "Geändert.")(); };
    const cells = [
      ghSelect([["arbeiten", "arbeiten"], ["nur-lesen", "nur lesen"]], e.profile, upd("profile")),
      ghSelect([["freigabe", "Freigabe"], ["frei", "frei (Fast-Forward)"], ["frei-nach-ci", "frei nach CI"]], e.default_rule, upd("default_rule")),
      ghSelect([["freigabe", "Freigabe"], ["frei", "frei"]], e.workflow_rule, upd("workflow_rule")),
    ];
    cells.forEach((c) => { c.disabled = e.state !== "bestätigt"; const td = el("td"); td.appendChild(c); tr.appendChild(td); });
    const td = el("td");
    if (e.state === "angefragt") {
      td.appendChild(button("Bestätigen", "small", action(() => call("github/repos/" + e.id + "/approve", {}), "Bestätigt.")));
      td.appendChild(button("Ablehnen", "secondary", action(() => call("github/repos/" + e.id + "/deny", {}), "Abgelehnt.")));
    } else {
      td.appendChild(button("Entfernen", "danger", action(async () => { if (confirm(e.repo + " für " + e.identity + " entfernen?")) await call("github/repos/" + e.id + "/remove", {}); }, "Entfernt.")));
    }
    tr.appendChild(td); tb.appendChild(tr);
  });

  const rb = $("gh-rules").tBodies[0]; rb.textContent = "";
  g.rules.filter((r) => !r.per_repo).forEach((r) => {
    const tr = el("tr"); tr.appendChild(el("td", r.op)); tr.appendChild(el("td", r.label));
    const td = el("td");
    if (r.fixed) td.textContent = "immer Freigabe";
    else td.appendChild(ghSelect([["arbeiten", GH_KLASS.arbeiten], ["freigabe", GH_KLASS.freigabe]], r.klass, function () {
      const v = this.value; action(() => call("github/rules", { op: r.op, klass: v === r.standard ? "standard" : v }), "Regel geändert.")();
    }));
    tr.appendChild(td); rb.appendChild(tr);
  });

  const db = $("gh-done").tBodies[0]; db.textContent = "";
  g.requests.filter((r) => r.state !== "offen").slice(0, 30).forEach((r) => {
    const tr = el("tr"); [r.id, r.identity, r.repo || "-", r.op + " " + ghDisplay(r), r.state + (r.actor ? " (" + r.actor + ")" : "")].forEach((t) => tr.appendChild(el("td", String(t)))); db.appendChild(tr);
  });
};

(function () {
  const repoForm = $("form-gh-repo");
  repoForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (typeof guard === "function" && guard(repoForm)) return;
    try {
      await call("github/repos", { identity: $("gh-identity").value.trim(), repo: $("gh-repo").value.trim(), profile: $("gh-profile").value, default_rule: $("gh-default").value, workflow_rule: $("gh-workflow").value });
      formSay(repoForm, "Eingetragen."); $("gh-repo").value = ""; await load();
    } catch (e) { if (typeof failed === "function") failed(repoForm, e); else formSay(repoForm, e.message, true); }
  });
  $("gh-suggest-load").onclick = async () => {
    try {
      const r = await call("github/suggestions");
      const dl = $("gh-suggest"); dl.textContent = "";
      r.repos.forEach((n) => { const o = el("option"); o.value = n; dl.appendChild(o); });
      formSay(repoForm, r.repos.length + " Repos erreichbar, im Feld „Repo“ auswählbar.");
    } catch (e) { formSay(repoForm, e.message, true); }
  };
  const tokenForm = $("form-gh-token");
  tokenForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (typeof guard === "function" && guard(tokenForm)) return;
    const input = $("gh-token");
    try {
      const r = await call("github/token", { value: input.value });
      input.value = "";
      formSay(tokenForm, "Gespeichert. Prüfung bei GitHub: " + (r.check.status === 200 ? "ok, Konto " + r.check.login : "HTTP " + r.check.status + (r.check.error ? " (" + r.check.error + ")" : "")), r.check.status !== 200);
      await load();
    } catch (e) { input.value = ""; if (typeof failed === "function") failed(tokenForm, e); else formSay(tokenForm, e.message, true); }
  });
  $("gh-token-check").onclick = async () => {
    try { const r = await call("github/token/check", {}); formSay(tokenForm, "Prüfung: " + (r.check.status === 200 ? "ok, Konto " + r.check.login : "HTTP " + r.check.status), r.check.status !== 200); await load(); }
    catch (e) { formSay(tokenForm, e.message, true); }
  };
})();
