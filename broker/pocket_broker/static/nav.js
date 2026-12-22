// Broker-Seite (Spec 071): Ansichten über Hash-Adressen, Menü (auf dem Telefon einklappbar), Kopfleiste mit
// Zahl der offenen Anfragen und Übersicht. Nutzt $, el, state, fmt, loadAudit, loadGhLog aus den anderen Modulen.
"use strict";

const ROUTES = ["uebersicht", "anfragen", "github/repos", "github/regeln", "github/token", "mcp", "claude", "freigaben",
  "protokoll", "protokoll/github", "protokoll/priv", "tresor"];

// Alte Anker (bis Spec 070 eine lange Seite) → neue Ansicht; Elemente in aufklappbaren Bereichen werden geöffnet.
const OLD_ANCHORS = {
  top: "uebersicht", statusbar: "tresor", setup: "tresor", unseal: "tresor", webaccounts: "tresor", "wa-table": "tresor",
  priv: "anfragen", "priv-open": "anfragen", "priv-grants": "freigaben", "priv-done": "protokoll/priv",
  claude: "claude", "claude-manual": "claude", "claude-flow": "claude",
  github: "github/repos", "gh-repos": "github/repos", "form-gh-repo": "github/repos", "gh-bulk-box": "github/repos",
  "form-gh-bulk": "github/repos", "gh-open": "anfragen", "gh-rules": "github/regeln", "gh-status": "github/token",
  "form-gh-token": "github/token", "gh-done": "protokoll/github",
  mcp: "mcp", "mcp-new": "mcp", "mcp-manual": "mcp", "mcp-services": "mcp", "form-mcp-grant": "mcp", "mcp-proposals": "anfragen",
  requests: "anfragen", grants: "freigaben", "form-grant": "freigaben", secrets: "freigaben", "details-http": "freigaben",
  "details-service": "freigaben", audit: "protokoll", "form-audit": "protokoll", chain: "protokoll",
};

let currentRoute = "";

function navOpen(open) {
  document.body.classList.toggle("nav-open", open);
  $("nav-toggle").setAttribute("aria-expanded", open ? "true" : "false");
  $("nav-toggle").setAttribute("aria-label", open ? "Menü schließen" : "Menü öffnen");
  $("backdrop").hidden = !open;
}

function routeFromHash() {
  const raw = decodeURIComponent(window.location.hash.replace(/^#/, ""));
  if (raw.startsWith("/")) {
    const r = raw.slice(1).replace(/\/+$/, "");
    return { route: ROUTES.includes(r) ? r : "uebersicht" };
  }
  // alter Anker oder leer: Adresse umschreiben, ohne einen Eintrag in der Chronik
  const r = OLD_ANCHORS[raw] || "uebersicht";
  history.replaceState(null, "", window.location.pathname + window.location.search + "#/" + r);
  return { route: r, anchor: OLD_ANCHORS[raw] ? raw : "" };
}

function showRoute() {
  const { route, anchor } = routeFromHash();
  let view = null;
  document.querySelectorAll("section.view").forEach((v) => {
    const match = v.dataset.routes.split(" ").includes(route);
    v.hidden = !match;
    if (match) view = v;
  });
  if (view) view.querySelectorAll(".tab-panel").forEach((p) => { p.hidden = p.dataset.tab !== route; });
  document.querySelectorAll("[data-nav]").forEach((a) => {
    const on = a.dataset.nav === route || (a.closest(".menu") && route.startsWith(a.dataset.nav + "/") && !a.classList.contains("sub"));
    a.classList.toggle("active", on);
    if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  document.title = (view ? view.dataset.title : "Übersicht") + " – Rechte-Broker";
  navOpen(false);
  const changed = route !== currentRoute;
  currentRoute = route;
  if (anchor) {
    const t = document.getElementById(anchor);
    if (t) {
      for (let d = t.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) d.open = true;
      if (t.tagName === "DETAILS") t.open = true;
      t.scrollIntoView({ block: "start" });
    }
  } else if (changed) {
    window.scrollTo(0, 0);
    const h = view && view.querySelector(".page-title");
    if (h) h.focus({ preventScroll: true });
  }
  // Protokolle laden erst beim Öffnen (und dann nicht bei jedem Neuladen des Zustands)
  if (route === "protokoll" && !window.auditPage.loaded) window.loadAudit().catch((e) => say(e.message, true));
  if (route === "protokoll/github" && !window.ghLog.loaded) window.loadGhLog().catch((e) => say(e.message, true));
}

// ---------- Kopfleiste und Übersicht ----------
function openCounts() {
  const s = state || {};
  const gh = s.github || { requests: [], repos: [] };
  return {
    secrets: (s.requests || []).filter((r) => r.state === "offen").length,
    github: gh.requests.filter((r) => r.state === "offen").length,
    repos: gh.repos.filter((e) => e.state === "angefragt").length,
    priv: ((s.priv && s.priv.requests) || []).filter((r) => r.state === "offen").length,
    mcp: ((s.mcp && s.mcp.services) || []).filter((x) => x.proposal).length,
  };
}

const VAULT_LABELS = { ready: "entsperrt", sealed: "versiegelt", uninitialized: "nicht eingerichtet", unavailable: "nicht erreichbar", no_login: "nicht angemeldet" };

function link(text, route) { const a = el("a", text); a.href = "#/" + route; return a; }

function daysUntil(ts) { return Math.floor((ts * 1000 - Date.now()) / 86400000); }

function warnItem(list, color, text, route, label) {
  const li = el("li", undefined, "list-item");
  li.appendChild(el("span", { red: "Fehler", orange: "Achtung", blue: "Hinweis", green: "In Ordnung" }[color], "tag tag-" + color));
  li.appendChild(el("span", text, "list-text"));
  if (route) li.appendChild(link(label || "Öffnen", route));
  list.appendChild(li);
}

function renderOverview() {
  const st = state.status;
  const n = openCounts();
  const total = n.secrets + n.github + n.repos + n.priv + n.mcp;
  // Kopfleiste
  const tv = $("top-vault");
  tv.textContent = "Tresor " + (VAULT_LABELS[st.vault] || st.vault);
  tv.className = "tag " + (st.vault === "ready" ? "tag-green" : "tag-red");
  $("top-lock").hidden = !st.locked;
  $("top-ro").hidden = !state.read_only;
  [$("top-open-n"), $("nav-open-n")].forEach((c) => { c.textContent = String(total); c.classList.toggle("zero", !total); });
  $("top-open").classList.toggle("has-open", total > 0);
  $("top-open").setAttribute("aria-label", total + " offene Anfragen");
  $("req-secrets").hidden = !n.secrets;
  $("req-none").hidden = total > 0;

  // Kennzahlen
  const stats = $("ov-stats"); stats.textContent = "";
  const gh = state.github || { status: {}, repos: [] };
  const mcp = (state.mcp && state.mcp.services) || [];
  [["Offene Anfragen", total, "anfragen"], ["Aktive Freigaben", state.grants.length, "freigaben"],
    ["Repos bestätigt", gh.repos.filter((e) => e.state === "bestätigt").length, "github/repos"],
    ["MCP verbunden", mcp.filter((x) => x.state === "verbunden").length + " / " + mcp.length, "mcp"],
    ["Geheimnisse", state.secrets.length, "freigaben"]].forEach(([t, v, r]) => {
    const a = el("a", undefined, "stat" + (r === "anfragen" && total ? " stat-alert" : "")); a.href = "#/" + r;
    a.appendChild(el("span", t, "stat-title")); a.appendChild(el("span", String(v), "stat-value"));
    stats.appendChild(a);
  });

  // Offene Anfragen nach Art
  const oo = $("ov-open"); oo.textContent = "";
  if (!total) oo.appendChild(el("p", "Nichts wartet auf dich.", "empty"));
  else {
    const ul = el("ul", undefined, "list");
    [["Privilegierte Aktionen", n.priv], ["GitHub-Freigaben", n.github], ["Repo-Anfragen von Rollen", n.repos],
      ["Geheimnisse", n.secrets], ["MCP-Dienste verbinden", n.mcp]].filter(([, c]) => c).forEach(([t, c]) => {
      const li = el("li", undefined, "list-item"); li.appendChild(el("span", String(c), "count")); li.appendChild(el("span", t, "list-text")); ul.appendChild(li);
    });
    oo.appendChild(ul);
    const b = link("Alle offenen Anfragen ansehen", "anfragen"); b.className = "btn"; oo.appendChild(b);
  }

  // Tresor
  const ov = $("ov-vault"); ov.textContent = "";
  const p = el("p");
  p.appendChild(el("span", VAULT_LABELS[st.vault] || st.vault, "tag " + (st.vault === "ready" ? "tag-green" : "tag-red")));
  if (st.locked) p.appendChild(el("span", "alles gesperrt", "tag tag-red"));
  if (state.read_only) p.appendChild(el("span", "von außen: nur ansehen", "tag tag-orange"));
  ov.appendChild(p);
  ov.appendChild(el("p", $("who").textContent, "hint"));
  const tb = link("Tresor und Zugang", "tresor"); tb.className = "btn btn-default"; ov.appendChild(tb);

  // Warnungen und Abläufe
  const w = $("ov-warn"); w.textContent = "";
  if (st.vault === "sealed") warnItem(w, "red", "Tresor versiegelt" + (st.sealed_since ? " seit " + fmt(st.sealed_since) : "") + ": bitte entsperren (oben).", "", "");
  else if (st.vault !== "ready") warnItem(w, "red", "Tresor: " + (VAULT_LABELS[st.vault] || st.vault) + ".", "tresor");
  if (st.locked) warnItem(w, "red", "Alles gesperrt: Rollen und Dienste bekommen nichts heraus.", "tresor", "Sperre aufheben");
  if (state.chain && !state.chain.ok) warnItem(w, "red", "Verkettung des Protokolls gestört: " + state.chain.msg, "protokoll");
  const c = state.claude || {};
  const cs = c.status || {};
  if (cs.state === "abgelaufen") warnItem(w, "red", "Claude-Token abgelaufen.", "claude");
  else if (cs.state === "bald") warnItem(w, "orange", "Claude-Token läuft in " + cs.days + " Tagen ab.", "claude");
  const cf = c.full || {};
  if (cf.state === "abgelaufen") warnItem(w, "red", "Volle Claude-Anmeldung abgelaufen.", "claude");
  else if (cf.state === "bald") warnItem(w, "orange", "Volle Claude-Anmeldung läuft in " + cf.days + " Tagen ab.", "claude");
  else if (cf.state && cf.state !== "fehlt" && cf.expires) warnItem(w, "blue", "Volle Claude-Anmeldung gültig bis " + new Date(cf.expires * 1000).toLocaleDateString("de-DE") + ".", "claude");
  const gs = gh.status || {};
  if (!gs.token) warnItem(w, "blue", "Noch kein GitHub-Token eingetragen.", "github/token");
  else {
    if (gs.rotation === "alt" || gs.rotation === "ersetzt") warnItem(w, "orange", "GitHub-Token: altes PAT widerrufen und Rotation bestätigen.", "github/token");
    if (gs.probe && gs.probe.at && !gs.probe.ok) warnItem(w, "red", "GitHub-Probe rot (" + fmt(gs.probe.at) + ").", "github/token");
    if (gs.expires) {
      const t = Date.parse(gs.expires); const d = isNaN(t) ? null : Math.floor((t - Date.now()) / 86400000);
      warnItem(w, d !== null && d <= 14 ? "orange" : "blue", "GitHub-Token läuft ab: " + gs.expires + (d !== null ? " (in " + d + " Tagen)" : "") + ".", "github/token");
    }
  }
  mcp.forEach((x) => {
    if (x.state === "neu-verbinden") warnItem(w, "red", "MCP-Dienst " + x.name + " muss neu verbunden werden.", "mcp");
    else if (x.last_error) warnItem(w, "orange", "MCP-Dienst " + x.name + ": " + x.last_error, "mcp");
  });
  const soon = state.grants.filter((g) => g.expires && daysUntil(g.expires) < 3).sort((a, b) => a.expires - b.expires);
  soon.slice(0, 5).forEach((g) => warnItem(w, "orange", "Freigabe #" + g.id + " für " + g.identity + " (" + g.secret + ") endet " + fmt(g.expires) + ".", "freigaben"));
  if (soon.length > 5) warnItem(w, "orange", "und " + (soon.length - 5) + " weitere Freigaben enden bald.", "freigaben");
  if (state.read_only) warnItem(w, "blue", "Von außen mit Härtung H1: nur ansehen, Ändern im Tailnet.", "");
  if (!w.children.length) warnItem(w, "green", "Keine Warnungen.", "");
}
window.renderOverview = renderOverview;

$("nav-toggle").onclick = () => navOpen(!document.body.classList.contains("nav-open"));
$("backdrop").onclick = () => navOpen(false);
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && document.body.classList.contains("nav-open")) navOpen(false); });
window.addEventListener("hashchange", showRoute);
showRoute();
if (state) renderOverview();
