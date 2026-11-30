// Gemeinsame Anmeldeseite der Frontdoor (Spec 008, Spec 011): Passwort an /auth/login, Sitzung als
// HttpOnly-Cookie für alle Seiten; danach zurück zu ?next=<pfad> (nur Pfade dieser Adresse).
// Spec 015: Welche Wege gelten (Passwort, GitHub), sagt /auth/methods; GitHub über /auth/github/start.
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const msg = (text) => { $("login-msg").textContent = text; };

  if (!window.isSecureContext) {
    msg("Die Anmeldung braucht HTTPS. Bitte HTTPS-Zertifikate im Tailnet aktivieren oder die öffentliche Adresse nutzen.");
  }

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

  const answers = {
    400: "Die Anmeldung braucht HTTPS.",
    401: "Anmeldung fehlgeschlagen.",
    403: "Anmeldung abgelehnt.",
    429: "Zu viele Versuche, bitte später erneut.",
    410: "Die Anmeldung mit Passwort ist abgeschaltet.",
    503: "Zugang nicht eingerichtet. Auf dem Server: sudo pocket-web-password",
  };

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
  };
  const err = /[?&]fehler=([a-z0-9-]+)/.exec(location.search);

  async function methods() {
    let m = { password: true, github: false, github_missing: false };
    try {
      const r = await fetch("/auth/methods", { credentials: "same-origin" });
      if (r.ok) m = await r.json();
    } catch (_) { /* Standard: nur Passwort */ }
    if (m.github) {
      $("github-box").hidden = false;
      const next = target();
      $("github-login").href = "/auth/github/start" + (next !== "/" ? `?next=${next}` : "");
      $("login-title").textContent = "Mit Passwort";
    }
    if (!m.password) $("login-form").hidden = true;
    if (m.github_missing) {
      $("github-box").hidden = false;
      $("github-login").hidden = true;
      $("github-msg").textContent = "GitHub-Anmeldung nicht eingerichtet.";
    }
    if (err) ($("github-box").hidden ? msg : (t) => { $("github-msg").textContent = t; })(
      githubErrors[err[1]] || "Anmeldung fehlgeschlagen.");
  }
  methods();

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = $("password").value;
    if (!password) return;
    $("login-submit").disabled = true;
    msg("prüfe …");
    try {
      const r = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-PDC-CSRF": "login" },
        body: JSON.stringify({ password }),
        credentials: "same-origin",
      });
      if (r.ok) { location.replace(target()); return; }
      let text = answers[r.status] || `Fehler (HTTP ${r.status}).`;
      if (r.status === 429) {
        const wait = parseInt(r.headers.get("Retry-After") || "0", 10);
        if (wait > 0) text += ` Frühestens in ${wait < 120 ? `${wait} s` : `${Math.ceil(wait / 60)} min`}.`;
      }
      msg(text);
      $("password").value = "";
    } catch (_) {
      msg("Keine Verbindung zum Server.");
    } finally {
      $("login-submit").disabled = false;
      $("password").focus();
    }
  });

  $("password").focus();
})();
