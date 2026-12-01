// QR-Code für die R1-Creation direkt auf /karten/ (Spec 035). Inhalt wie tools/r1_qr.py (Spec 028 B):
// JSON des Creations SDK mit title, url, description, iconUrl, themeColor; url = <adresse>/r1/#k=<schlüssel>.
// Erzeugt wird nur im Browser mit vendor/qrcode.js; der Schlüssel geht nie an einen Dienst, in keine
// Adresse der Seite und in keinen Speicher. Läuft auch in node (Tests), dann mit übergebener Bibliothek.
"use strict";

(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory;
  else root.R1Qr = factory(root.qrcode);
})(this, function (qrcode) {
  const KEY_RE = /^pkd_[A-Za-z0-9_-]{8,200}$/;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const QUIET = 4;   // Ruhezone in Modulen (Norm)

  // Gleiche Prüfungen und gleiche Feldreihenfolge wie payload() in tools/r1_qr.py.
  function payload(url, key, title) {
    let u;
    try { u = new URL(url); } catch (e) { throw new Error("URL muss https://<host>/r1/ sein (ohne Query und Fragment)"); }
    if (u.protocol !== "https:" || !u.hostname || u.search || u.hash || /[?#]/.test(url)) {
      throw new Error("URL muss https://<host>/r1/ sein (ohne Query und Fragment)");
    }
    if (!KEY_RE.test(key)) throw new Error("kein Geräteschlüssel (pkd_…)");
    const base = url.endsWith("/") ? url : url + "/";
    return { title: Array.from(title || "Pocket Concierge").slice(0, 40).join(""), url: `${base}#k=${key}`,
             description: "Karten und Diktat", iconUrl: "", themeColor: "#000000" };
  }

  // Text wie json.dumps(..., ensure_ascii=False, separators=(",", ":")) in r1_qr.py
  const text = (url, key, title) => JSON.stringify(payload(url, key, title));

  // Modulmatrix (true = dunkel); Fehlerkorrektur L und Modus Byte (UTF-8) wie qrencode -l L bzw. das SDK
  function matrix(data) {
    const lib = qrcode || (typeof globalThis !== "undefined" && globalThis.qrcode);
    if (!lib) throw new Error("QR-Bibliothek fehlt");
    const enc = lib.stringToBytes;
    lib.stringToBytes = lib.stringToBytesFuncs["UTF-8"];
    try {
      const qr = lib(0, "L");
      qr.addData(data, "Byte");
      qr.make();
      const n = qr.getModuleCount(), rows = [];
      for (let r = 0; r < n; r++) { const row = []; for (let c = 0; c < n; c++) row.push(qr.isDark(r, c)); rows.push(row); }
      return rows;
    } finally { lib.stringToBytes = enc; }
  }

  // SVG über das DOM (keine Zeichenketten als HTML, kein Inline-Stil: passt zur CSP der Seite)
  function svg(doc, data) {
    const m = matrix(data), n = m.length, size = n + 2 * QUIET;
    const s = doc.createElementNS(SVG_NS, "svg");
    s.setAttribute("viewBox", `0 0 ${size} ${size}`);
    s.setAttribute("shape-rendering", "crispEdges");
    s.setAttribute("role", "img");
    s.setAttribute("aria-label", "QR-Code für den Rabbit R1");
    const bg = doc.createElementNS(SVG_NS, "rect");
    bg.setAttribute("width", size); bg.setAttribute("height", size); bg.setAttribute("fill", "#fff");
    let d = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (m[r][c]) d += `M${c + QUIET} ${r + QUIET}h1v1h-1z`;
    const p = doc.createElementNS(SVG_NS, "path");
    p.setAttribute("d", d); p.setAttribute("fill", "#000");
    s.append(bg, p);
    return s;
  }

  return { payload, text, matrix, svg, KEY_RE };
});
