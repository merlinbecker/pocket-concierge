// Gemeinsame Anmeldeseite der Frontdoor (Spec 008, Spec 011): Passwort an /auth/login, Sitzung als
// HttpOnly-Cookie für alle Seiten; danach zurück zu ?next=<pfad> (nur Pfade dieser Adresse).
"use strict";

(() => {
  const $ = (id) => document.getElementById(id);
  const msg = (text) => { $("login-msg").textContent = text; };

  if (!window.isSecureContext) {
    msg("Die Anmeldung braucht HTTPS. Bitte HTTPS-Zertifikate im Tailnet aktivieren oder die öffentliche Adresse nutzen.");
  }

  // Nur eigene Pfade: beginnt mit genau einem „/“, kein Backslash, kein Leerraum (kein offener Redirect).
  function target() {
    const q = location.search.startsWith("?next=") ? location.search.slice(6) : "";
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
    503: "Zugang nicht eingerichtet. Auf dem Server: sudo pocket-web-password",
  };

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
