// Tageskarte als Vorschau auf /karten/ (Spec 043). Die Bilder rendert der Server aus der Tilemap (vorschau/<seq>);
// die Seite vergrößert sie ganzzahlig und legt auf Wunsch das Zellgitter darüber. Zeigen oder Tippen auf eine Zelle
// nennt Spalte, Zeile und Tile aus dem Raster (wie to_wire), das der Server neben dem Bild liefert.
// Ohne Bibliotheken; Texte nur über textContent. Läuft auch in node (Tests der reinen Funktionen).
"use strict";

(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.TagesVorschau = factory();
})(this, function () {
  const MAX_SCALE = 3;

  // Gemeinsamer ganzzahliger Faktor für alle Bilder: so viel, wie das breiteste Profil (400 px) in die Breite passt
  function scaleFor(width, screenWidth = 400) {
    return Math.max(1, Math.min(MAX_SCALE, Math.floor(width / screenWidth) || 1));
  }

  // Pixel (relativ zur oberen linken Ecke des Rasters, schon vergrößert) → Zelle oder null außerhalb
  function cellAt(px, py, scale, cell, w, h) {
    const x = Math.floor(px / (cell[0] * scale)), y = Math.floor(py / (cell[1] * scale));
    if (px < 0 || py < 0 || x >= w || y >= h) return null;
    return { x, y, i: y * w + x };
  }

  // Tile-ID zerlegen wie im Vertrag (Spec 042, § 2): Bits 0–11 Zellnummer, 12–14 Stil, Stil-Bit 0 = invertiert
  function split(tid) {
    const style = (tid >> 12) & 7;
    return { tid, cell: tid & 0x0fff, style, inverted: (style & 1) === 1 };
  }

  function describe(raster, x, y, labels) {
    const i = y * raster.w + x;
    const t = split(raster.t[i] || 0);
    const hex = t.tid.toString(16).toUpperCase().padStart(4, "0");
    const parts = [`Spalte ${x}, Zeile ${y} (ab 0, Index ${i})`, `ID ${t.tid} (0x${hex})`, `Zelle ${t.cell}`,
      `Stil ${t.style}${t.inverted ? " (invertiert)" : ""}`];
    const l = (labels || {})[String(t.cell)];
    if (t.cell === 0) parts.push("leer");
    else if (l && l.zeichen !== undefined) parts.push(`Zeichen „${l.zeichen}“${l.fett ? " fett" : ""}`);
    else if (l && l.glyph) parts.push(`Glyph ${l.glyph}`);
    return parts.join(" · ");
  }

  // ---------- Darstellung (nur im Browser) ----------
  function mount(doc, box, toggle) {
    const state = { seq: null, figs: [], scale: 1, cell: [8, 16] };

    function el(tag, cls, text) {
      const n = doc.createElement(tag);
      if (cls) n.className = cls;
      if (text != null) n.textContent = String(text);
      return n;
    }

    function layout() {
      state.scale = scaleFor(box.clientWidth || 400);
      const s = state.scale, [cw, ch] = state.cell;
      for (const f of state.figs) {
        const [sw, sh] = f.p.bildschirm, [ox, oy] = f.p.versatz;
        f.area.style.width = `${sw * s}px`; f.area.style.height = `${sh * s}px`;
        f.img.width = sw * s; f.img.height = sh * s;
        Object.assign(f.grid.style, { left: `${ox * s}px`, top: `${oy * s}px`, width: `${f.p.raster.w * cw * s}px`,
          height: `${f.p.raster.h * ch * s}px`, backgroundSize: `${cw * s}px ${ch * s}px` });
        Object.assign(f.mark.style, { width: `${cw * s}px`, height: `${ch * s}px` });
        if (f.sel) place(f, f.sel);
      }
    }

    function place(f, c) {
      const s = state.scale, [cw, ch] = state.cell;
      f.sel = c;
      f.mark.hidden = false;
      f.mark.style.left = `${c.x * cw * s}px`; f.mark.style.top = `${c.y * ch * s}px`;
      f.info.textContent = describe(f.p.raster, c.x, c.y, f.p.zeichen);
    }

    function point(f, ev) {
      if (!toggle.checked) return;
      const r = f.grid.getBoundingClientRect();
      const c = cellAt(ev.clientX - r.left, ev.clientY - r.top, state.scale, state.cell, f.p.raster.w, f.p.raster.h);
      if (c) place(f, c);
    }

    function figure(p, base) {
      const fig = el("figure", "tk");
      const cap = el("figcaption", "", `${p.titel} · ${p.raster.w}×${p.raster.h} Zellen · ${p.variante}`);
      const area = el("div", "tk-flaeche");
      const img = el("img");
      img.alt = `Tageskarte im Profil ${p.profil}`;
      img.src = base + p.bild;
      const grid = el("div", "tk-gitter");
      const mark = el("div", "tk-zelle");
      mark.hidden = true;
      grid.append(mark);
      area.append(img, grid);
      const info = el("p", "tk-angabe leise", "");
      info.setAttribute("aria-live", "polite");
      fig.append(cap, area, info);
      const f = { p, area, img, grid, mark, info, sel: null };
      grid.addEventListener("pointermove", (ev) => point(f, ev));
      grid.addEventListener("click", (ev) => point(f, ev));
      return [fig, f];
    }

    function show(data, base) {
      const seq = data.karte ? data.karte.seq : 0;
      if (seq === state.seq) return;
      state.seq = seq;
      state.cell = data.zelle || [8, 16];
      state.figs = [];
      box.replaceChildren();
      for (const p of data.profile || []) {
        const [fig, f] = figure(p, base);
        state.figs.push(f);
        box.append(fig);
      }
      layout();
    }

    function onToggle() {
      box.classList.toggle("raster-an", toggle.checked);
      if (!toggle.checked) for (const f of state.figs) { f.sel = null; f.mark.hidden = true; f.info.textContent = ""; }
    }

    toggle.addEventListener("change", onToggle);
    onToggle();
    return { show, layout };
  }

  return { scaleFor, cellAt, split, describe, mount, MAX_SCALE };
});
