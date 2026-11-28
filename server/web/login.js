// Anmeldeseite der Web-UI (Spec 008): Passwort an /web/login, Sitzung als HttpOnly-Cookie.
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const msg = (text) => { $("login-msg").textContent = text; };

  if (!window.isSecureContext) {
    msg("Die Anmeldung braucht HTTPS. Bitte HTTPS-Zertifikate im Tailnet aktivieren oder die öffentliche Adresse nutzen.");
  }

  const answers = {
    400: "Die Anmeldung braucht HTTPS.",
    401: "Anmeldung fehlgeschlagen.",
    403: "Anmeldung abgelehnt.",
    429: "Zu viele Versuche, bitte später erneut.",
    503: "Zugang nicht eingerichtet. Auf dem Server: sudo pocket-web-password",
  };

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = $("password").value;
    if (!password) return;
    $("login-submit").disabled = true;
    msg("prüfe …");
    try {
      const r = await fetch("/web/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-PDC-CSRF": "login" },
        body: JSON.stringify({ password }),
        credentials: "same-origin",
      });
      if (r.ok) { location.replace("/"); return; }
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
