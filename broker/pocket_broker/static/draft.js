// Formularentwurf über den Step-up hinweg (Spec 018, Nachtrag 2026-11-30).
// Vor dem Sprung zu GitHub merkt sich die Seite die sichtbaren Formularfelder in sessionStorage und füllt sie nach
// der Rückkehr wieder ein. Geheime Werte wandern nie in den Speicher: Felder vom Typ password (und file, hidden)
// sowie Felder mit data-secret werden übersprungen; der Nutzer gibt den Wert nach der Rückkehr neu ein.
// Ohne Bibliotheken; im Browser als window.PkbDraft, in node (Tests) über module.exports.
(function (root) {
  "use strict";

  const KEY = "pkb-draft";
  const MAX_AGE_MS = 15 * 60 * 1000;   // Step-up-Ablauf 10 min plus Puffer
  const SKIP_TYPES = ["password", "file", "hidden"];

  function isSecret(input) {
    const type = String(input.type || "").toLowerCase();
    if (SKIP_TYPES.includes(type)) return true;
    if (typeof input.hasAttribute === "function" && input.hasAttribute("data-secret")) return true;
    return false;
  }

  // Sichtbare, nicht geheime Felder mit id: {id: Wert} bzw. {id: true/false} bei Kästchen.
  function collect(form, extra) {
    const fields = {};
    Array.from(form.querySelectorAll("input, textarea, select")).forEach((input) => {
      if (!input.id || isSecret(input)) return;
      const type = String(input.type || "").toLowerCase();
      fields[input.id] = (type === "checkbox" || type === "radio") ? Boolean(input.checked) : String(input.value);
    });
    return { form: form.id, fields, extra: extra || {} };
  }

  function save(storage, draft, now) {
    try { storage.setItem(KEY, JSON.stringify({ at: now === undefined ? Date.now() : now, ...draft })); return true; }
    catch (e) { return false; }
  }

  // Einmal lesen und entfernen; zu alt oder kaputt: null.
  function take(storage, now) {
    let raw = null;
    try { raw = storage.getItem(KEY); storage.removeItem(KEY); } catch (e) { return null; }
    if (!raw) return null;
    let d = null;
    try { d = JSON.parse(raw); } catch (e) { return null; }
    const t = now === undefined ? Date.now() : now;
    if (!d || typeof d !== "object" || typeof d.form !== "string" || !d.fields || typeof d.at !== "number"
        || t - d.at > MAX_AGE_MS || t < d.at) return null;
    return d;
  }

  // Felder wieder einsetzen; geheime Felder bleiben leer, auch wenn ein Entwurf (manipuliert) Werte enthielte.
  function apply(form, draft) {
    Array.from(form.querySelectorAll("input, textarea, select")).forEach((input) => {
      if (!input.id || isSecret(input) || !Object.prototype.hasOwnProperty.call(draft.fields, input.id)) return;
      const v = draft.fields[input.id];
      const type = String(input.type || "").toLowerCase();
      if (type === "checkbox" || type === "radio") input.checked = Boolean(v);
      else input.value = String(v);
    });
  }

  const api = { KEY, MAX_AGE_MS, isSecret, collect, save, take, apply };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PkbDraft = api;
})(typeof window !== "undefined" ? window : globalThis);
