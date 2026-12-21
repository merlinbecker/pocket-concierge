// Broker-Seite, Bereich Claude-Anmeldung (Spec 061). Nutzt call, el, say, formSay, failed, fmt, load aus app.js.
// Das Token geht nur hinein (von Hand) bzw. bleibt im Broker (Anmeldung); die Seite zeigt nur Zustand und Datum.
"use strict";

const CLAUDE_STATES = { fehlt: "nicht eingetragen", gueltig: "gültig", bald: "läuft bald ab", abgelaufen: "ABGELAUFEN" };
let claudePoll = null;

function claudeDay(ts) { return ts ? new Date(ts * 1000).toLocaleDateString("de-DE") : "–"; }

// Spec 062: volle Anmeldung (claude auth login), nur Ende und Abo-Art
function claudeFullLine(s) {
  if (!s || s.state === "fehlt") return "Claude-Anmeldung (voll): noch nicht über diese Seite erneuert.";
  return "Claude-Anmeldung (voll): " + (s.state === "abgelaufen" ? "ABGELAUFEN seit " : "gültig bis ") + claudeDay(s.expires)
    + (s.state === "bald" ? " (noch " + s.days + " Tage)" : "") + (s.subscription ? " · Abo " + s.subscription : "")
    + ", erneuert " + fmt(s.updated);
}

function renderClaude() {
  const c = state.claude || { status: { state: "fehlt" }, flow: { state: "keiner" } };
  const fp = $("claude-full-status");
  fp.textContent = claudeFullLine(c.full);
  fp.className = c.full && (c.full.state === "bald" || c.full.state === "abgelaufen") ? "warn" : "hint";
  const s = c.status;
  const p = $("claude-status");
  p.textContent = s.state === "fehlt" ? "Claude-Anmeldung: nicht eingetragen. Die Rollen nutzen nur ihre eigene Anmeldung."
    : "Claude-Anmeldung " + CLAUDE_STATES[s.state] + (s.state === "abgelaufen" ? " seit " : " bis ") + claudeDay(s.expires)
      + (s.state === "bald" ? " (noch " + s.days + " Tage)" : "")
      + " · " + (s.source === "anmeldung" ? "über „Claude neu anmelden“" : "von Hand eingetragen") + ", geändert " + fmt(s.updated);
  p.className = s.state === "bald" || s.state === "abgelaufen" ? "warn" : "hint";
  $("claude-expires-only").hidden = s.state === "fehlt";
  $("claude-delete").hidden = s.state === "fehlt";
  claudeFlow(c.flow);
}

function claudeFlow(f) {
  const waiting = f && f.state === "wartet-auf-code";
  $("claude-step").hidden = !waiting;
  $("claude-start").hidden = waiting;
  $("claude-start-voll").hidden = waiting;
  if (waiting) $("claude-link").href = f.url;
  if (f && f.state === "fehler") formSay($("form-claude-code"), f.error, true);
  if (f && f.state === "startet" && !claudePoll) {
    claudePoll = setTimeout(async () => {
      claudePoll = null;
      try { const r = await call("claude/anmeldung"); state.claude = { status: r.claude, full: r.full, flow: r.flow }; renderClaude(); } catch (e) { say(e.message, true); }
    }, 1500);
  }
}

async function claudeStart(art) {
  const form = $("form-claude-code");
  say("Claude Code startet die Anmeldung …");
  try {
    const r = await call("claude/anmeldung/start", { art });
    claudeFlow(r.flow);
    if (r.flow.state === "wartet-auf-code") formSay(form, "Link bereit. Nach der Anmeldung zeigt claude.ai einen Code; den hier einfügen.");
    else if (r.flow.state === "fehler") say(r.flow.error, true);
    else say("Claude Code startet noch …");
  } catch (e) { say(e.message, true); }
}
$("claude-start").onclick = () => claudeStart("token");
$("claude-start-voll").onclick = () => claudeStart("login");

$("form-claude-code").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const f = $("claude-code"); const code = f.value.trim(); f.value = "";
  formSay(form, "Prüfe den Code …");
  try {
    const r = await call("claude/anmeldung/code", { code });
    if (r.flow.state === "fertig" && r.flow.variant === "login") {
      formSay(form, "");
      say("Volle Claude-Anmeldung übernommen, gültig bis " + claudeDay(r.full.expires) + ". Die Rollen starten neu, sobald sie frei sind, mit Remote Control.");
      await load();
    } else if (r.flow.state === "fertig") {
      formSay(form, "");
      say("Claude-Anmeldung gespeichert, gültig bis " + claudeDay(r.claude.expires) + ". Die Rollen starten neu, sobald sie frei sind.");
      await load();
    } else if (r.flow.state === "fehler") {
      formSay(form, r.flow.error + " Bitte „Claude neu anmelden“ noch einmal.", true); await load();
    } else formSay(form, "Claude Code prüft noch; die Seite gleich neu laden.");
  } catch (e) { failed(form, e); }
};

$("claude-cancel").onclick = async () => {
  try { await call("claude/anmeldung/abbrechen", {}); say("Abgebrochen."); await load(); } catch (e) { say(e.message, true); }
};

$("form-claude-token").onsubmit = async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const t = $("claude-token"); const token = t.value.trim(); t.value = "";
  if (!token) { formSay(form, "Token fehlt.", true); return; }
  try {
    const r = await call("claude/token", { token, expires: $("claude-expires").value });
    formSay(form, "Gespeichert, gültig bis " + claudeDay(r.claude.expires) + ". Die Rollen starten neu, sobald sie frei sind.");
    await load();
  } catch (e) { failed(form, e); }
};

$("claude-expires-only").onclick = async () => {
  const form = $("form-claude-token");
  try {
    const r = await call("claude/expires", { expires: $("claude-expires").value });
    formSay(form, "Datum geändert: gültig bis " + claudeDay(r.claude.expires) + "."); await load();
  } catch (e) { failed(form, e); }
};

$("claude-delete").onclick = async () => {
  const form = $("form-claude-token");
  if (!confirm("Claude-Anmeldung löschen? Die Rollen nutzen danach nur ihre eigene Anmeldung.")) return;
  try { await call("claude/delete", {}); formSay(form, "Gelöscht. Rollen mit Token starten neu, sobald sie frei sind."); await load(); }
  catch (e) { failed(form, e); }
};

window.renderClaude = renderClaude;
