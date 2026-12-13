// Broker-Seite, Bereich MCP-Dienste (Spec 059). Nutzt call, el, button, action, say, fmt, load aus app.js.
// Tokens kommen nie auf die Seite: Sie zeigt nur Zustand, Konto, Ablauf, Fehler und Werkzeugnamen.
"use strict";

function mcpServices() { return (state.mcp && state.mcp.services) || []; }

function mcpConnect(name, manual) {
  return call("mcp/" + encodeURIComponent(name) + "/connect", { manual: Boolean(manual) });
}

async function mcpLogin(name) {
  const r = await mcpConnect(name, false);
  window.location.href = r.authorize_url;      // zurück kommt der Browser über /broker/oauth/rueckruf
}

function mcpToolChoices(svc) {
  const box = $("mcp-grant-tools"); box.textContent = "";
  if (!svc) return;
  const names = Array.from(new Set([...(svc.tools || []), ...(svc.read_tools || [])])).filter((t) => t !== "login" && t !== "logout");
  if (!names.length) { box.appendChild(el("span", "Werkzeuge noch unbekannt: erst verbinden oder „Prüfen“.", "hint")); return; }
  names.forEach((t) => {
    const l = el("label", undefined, "inline"); const c = el("input"); c.type = "checkbox"; c.value = t;
    c.checked = (svc.read_tools || []).includes(t);
    l.appendChild(c); l.appendChild(document.createTextNode(" " + t)); box.appendChild(l);
  });
}

function mcpSelected() { return mcpServices().find((s) => s.name === $("mcp-grant-service").value); }

// Offene Anfrage aus der Konfiguration (Spec 059): Verbinden und Freigaben in einem Schritt, Freigaben abwählbar.
function mcpProposalCard(s) {
  const card = el("div", undefined, "proposal");
  card.id = "mcp-proposal-" + s.name;
  card.appendChild(el("h3", "Offene Anfrage: " + s.label + " verbinden"));
  card.appendChild(el("p", "Nach der Anmeldung bei " + s.label + " liegt der Zugang nur hier im Broker. Mit dem Verbinden gelten diese Freigaben; die Rollen starten danach von selbst neu, sobald sie frei sind.", "hint"));
  const boxes = [];
  s.proposal.grants.forEach((g) => {
    const l = el("label", undefined, "inline"); const c = el("input"); c.type = "checkbox"; c.checked = true;
    l.appendChild(c); l.appendChild(document.createTextNode(" " + g.identity + ": " + g.tools.join(", ")));
    card.appendChild(l); boxes.push([c, g]);
  });
  const row = el("div", undefined, "row");
  const dur = durationSelect(el("select"), "unbefristet"); row.appendChild(el("span", "Dauer")); row.appendChild(dur);
  row.appendChild(button("Verbinden", "", async () => {
    try {
      const grants = boxes.filter(([c]) => c.checked).map(([, g]) => g);
      const r = await call("mcp/" + encodeURIComponent(s.name) + "/connect", { grants, duration: dur.value });
      window.location.href = r.authorize_url;
    } catch (e) { say(e.message, true); }
  }));
  row.appendChild(button("Ablehnen", "danger", action(async () => {
    if (confirm("Anfrage „" + s.label + " verbinden“ ablehnen? Sie kommt mit derselben Konfiguration nicht wieder.")) await call("mcp/" + encodeURIComponent(s.name) + "/dismiss", {});
  }, "Abgelehnt.")));
  card.appendChild(row);
  return card;
}

window.renderMcp = function () {
  const list = mcpServices();
  const pbox = $("mcp-proposals"); pbox.textContent = "";
  const rq = $("requests").tBodies[0];
  list.filter((s) => s.proposal).forEach((s) => {
    pbox.appendChild(mcpProposalCard(s));
    // wie andere offene Anfragen oben in der Liste, Bestätigen im Bereich MCP-Dienste
    const tr = el("tr");
    ["–", "Konfiguration", s.name, s.label + " verbinden, Freigaben für " + s.proposal.grants.map((g) => g.identity).join(", "), ""].forEach((t) => tr.appendChild(el("td", t)));
    const td = el("td"); td.appendChild(button("Öffnen", "small", () => { $("mcp-proposal-" + s.name).scrollIntoView({ block: "start" }); }));
    tr.appendChild(td); rq.appendChild(tr);
  });
  const tb = $("mcp-services").tBodies[0]; tb.textContent = "";
  if (!list.length) { const tr = el("tr"); const td = el("td", "Noch kein MCP-Dienst verbunden.", "hint"); td.colSpan = 4; tr.appendChild(td); tb.appendChild(tr); }
  list.forEach((s) => {
    const tr = el("tr");
    tr.appendChild(el("td", s.name)); tr.appendChild(el("td", s.server_url));
    const st = el("td");
    st.appendChild(el("strong", s.state_label, s.state === "verbunden" ? "state-ready" : s.state === "neu-verbinden" ? "state-sealed" : ""));
    if (s.account) st.appendChild(el("div", "verbunden als " + s.account));
    if (s.expires && s.state === "verbunden") st.appendChild(el("div", "Token bis " + fmt(s.expires) + " (erneuert sich selbst)", "hint"));
    if (s.last_error) st.appendChild(el("div", "Letzter Fehler: " + s.last_error, "warn"));
    if (s.tools && s.tools.length) st.appendChild(el("div", "Werkzeuge: " + s.tools.join(", "), "hint"));
    tr.appendChild(st);
    const td = el("td");
    const verb = s.state === "verbunden" ? "Neu anmelden" : s.state === "neu-verbinden" ? "Neu verbinden" : "Verbinden";
    td.appendChild(button(verb, s.state === "neu-verbinden" ? "" : "small", async () => { try { await mcpLogin(s.name); } catch (e) { say(e.message, true); } }));
    if (s.state === "verbunden") {
      td.appendChild(button("Prüfen", "secondary", action(() => call("mcp/" + encodeURIComponent(s.name) + "/check", {}), "Geprüft.")));
      td.appendChild(button("Trennen", "danger", action(async () => {
        if (confirm("Verbindung zu " + s.name + " trennen? Die Tokens werden gelöscht und beim Dienst widerrufen; Rollen bekommen Fehler.")) await call("mcp/" + encodeURIComponent(s.name) + "/disconnect", { revoke: true });
      }, "Getrennt.")));
    }
    tr.appendChild(td); tb.appendChild(tr);
  });
  ["mcp-manual-name", "mcp-grant-service"].forEach((id) => {
    const sel = $(id); const cur = sel.value; sel.textContent = "";
    list.forEach((s) => { const o = el("option", s.name); o.value = s.name; if (s.name === cur) o.selected = true; sel.appendChild(o); });
  });
  const tsel = $("mcp-template");
  if (tsel.options.length === 1) Object.entries((state.mcp && state.mcp.templates) || {}).forEach(([k, t]) => { const o = el("option", t.label); o.value = k; tsel.appendChild(o); });
  const box = $("mcp-grant-tools");
  if (box.dataset.service !== $("mcp-grant-service").value) { mcpToolChoices(mcpSelected()); box.dataset.service = $("mcp-grant-service").value; }
};

$("mcp-template").onchange = () => {
  const t = ((state.mcp && state.mcp.templates) || {})[$("mcp-template").value];
  if (t) { $("mcp-name").value = t.name; $("mcp-url").value = t.server_url; }
};

$("form-mcp").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const name = $("mcp-name").value.trim();
  try {
    await call("mcp", { template: $("mcp-template").value, name, server_url: $("mcp-url").value.trim() });
    formSay(form, "Angelegt, weiter zur Anmeldung beim Dienst …");
    await mcpLogin(name);
  } catch (e) { failed(form, e); await load(); }
};

$("mcp-manual-start").onclick = async () => {
  const form = $("form-mcp-manual");
  try {
    const r = await mcpConnect($("mcp-manual-name").value, true);
    const a = $("mcp-manual-link"); a.href = r.authorize_url; a.hidden = false;
    formSay(form, "Link erzeugt. Nach der Anmeldung die Adresse aus der Adresszeile unten einfügen.");
  } catch (e) { failed(form, e); }
};

$("form-mcp-manual").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const f = $("mcp-manual-url"); const url = f.value.trim(); f.value = "";
  try {
    await call("mcp/" + encodeURIComponent($("mcp-manual-name").value) + "/code", { url });
    $("mcp-manual-link").hidden = true; formSay(form, "Verbunden."); await load();
  } catch (e) { failed(form, e); }
};

$("mcp-grant-service").onchange = () => { mcpToolChoices(mcpSelected()); $("mcp-grant-tools").dataset.service = $("mcp-grant-service").value; };
$("mcp-grant-read").onclick = () => {
  const svc = mcpSelected(); const read = (svc && svc.read_tools) || [];
  document.querySelectorAll("#mcp-grant-tools input").forEach((c) => { c.checked = read.includes(c.value); });
};

$("form-mcp-grant").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const tools = Array.from(document.querySelectorAll("#mcp-grant-tools input:checked")).map((c) => c.value);
  try {
    await call("grants", { identity: $("mcp-grant-identity").value.trim(), secret: $("mcp-grant-service").value, duration: $("mcp-grant-duration").value, tools });
    formSay(form, "Freigegeben: " + tools.join(", ") + ". Wirkt nach dem nächsten Start der Rolle.");
    await load();
  } catch (e) { failed(form, e); }
};

durationSelect($("mcp-grant-duration"), "30d");

// Rückkehr vom Dienst: Ergebnis zeigen und die Adresse aufräumen
(function () {
  const q = new URLSearchParams(window.location.search);
  if (q.has("mcp")) say("MCP-Dienst verbunden.");
  if (q.has("mcp_fehler")) say("MCP-Dienst: " + q.get("mcp_fehler"), true);
  if (q.has("mcp") || q.has("mcp_fehler")) history.replaceState(null, "", window.location.pathname + "#mcp");
})();
