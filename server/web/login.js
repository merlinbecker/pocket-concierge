// Gemeinsame Anmeldeseite der Frontdoor (Spec 011, Spec 015 mit Nachtrag vom 2026-11-30): öffentlich nur über
// GitHub (/auth/github/start), danach zurück zu ?next=<pfad> (nur Pfade dieser Adresse). Im Tailnet braucht es
// keine Anmeldung (Tailscale-Identität); ein Web-Passwort gibt es nicht mehr.
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const msg = (text) => { $("github-msg").textContent = text; };

  // Nur eigene Pfade: beginnt mit genau einem „/“, kein Backslash, kein Leerraum (kein offener Redirect).
  function target() {
    const m = /[?&]next=([^&]*)/.exec(location.search);
    const q = m ? m[1] : "";
    let next = "";
    try { next = decodeURIComponent(q); } catch (_) { next = ""; }
    if (!/^\/(?![\/\\])[^\\\s]*$/.test(next) || next.startsWith("/login")
        || !q.startsWith("/") || q.startsWith("//") || q.includes("\\")) return "/";
    return q;
  }

  // Meldungen nach einem Rückruf von GitHub (/login?fehler=…)
  const githubErrors = {
    abgelaufen: "Die Anmeldung ist abgelaufen oder kam aus einem anderen Browser. Bitte erneut.",
    konto: "Dieses Konto ist nicht freigegeben. Bei GitHub abmelden oder das Konto wechseln.",
    "2fa": "Bitte bei GitHub die Zwei-Faktor-Anmeldung einschalten.",
    "2fa-fehlt": "GitHub hat keine Angabe zur Zwei-Faktor-Anmeldung geliefert. Anmeldung abgelehnt.",
    github: "GitHub ist gerade nicht erreichbar oder hat abgelehnt. Bitte später erneut.",
    abgebrochen: "Anmeldung bei GitHub abgebrochen.",
    gesperrt: "Zu viele Versuche, bitte später erneut.",
    aus: "Die Anmeldung über GitHub ist nicht eingerichtet.",
    bestaetigung: "Bestätigen kann nur das Eigentümerkonto mit Zwei-Faktor-Anmeldung.",
  };
  const err = /[?&]fehler=([a-z0-9-]+)/.exec(location.search);

  async function methods() {
    let m = { github: false, github_missing: true };
    try {
      const r = await fetch("/auth/methods", { credentials: "same-origin" });
      if (r.ok) m = await r.json();
    } catch (_) { /* ohne Antwort: nicht eingerichtet */ }
    if (m.github) {
      const next = target();
      $("github-login").href = "/auth/github/start" + (next !== "/" ? `?next=${next}` : "");
      $("github-login").hidden = false;
    } else {
      msg("Der öffentliche Zugang ist noch nicht eingerichtet (Anmeldung über GitHub fehlt).");
    }
    if (err) msg(githubErrors[err[1]] || "Anmeldung fehlgeschlagen.");
  }
  methods();
})();
