// Startseite der Frontdoor (Spec 011): Abmelden gilt für alle Seiten.
"use strict";

(() => {
  const button = document.getElementById("logout");
  if (!button) return;
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const r = await fetch("/auth/session", { credentials: "same-origin" });
      if (r.ok) {
        const { csrf } = await r.json();
        await fetch("/auth/logout", { method: "POST", headers: { "X-PDC-CSRF": csrf }, credentials: "same-origin" });
      }
    } catch (_) { /* Cookie verfällt ohnehin */ }
    location.replace("/login");
  });
})();
