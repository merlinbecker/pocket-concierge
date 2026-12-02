// Tageskarte als Vorschau auf /karten/ (Spec 043). Die Bilder rendert der Server aus der Tilemap (vorschau/<seq>);
// die Seite vergrößert sie ganzzahlig und legt auf Wunsch das Zellgitter darüber. Zeigen oder Tippen auf eine Zelle
// nennt Spalte, Zeile und Tile aus dem Raster (wie to_wire), das der Server neben dem Bild liefert.
// Nachtrag 02.12.: das ganze Tileset (Bild tileset/bild je Variante und Stil) mit denselben Funktionen.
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
    else if (l && l.zeichen !== undefined) {
      const extra = l.schrift && l.schrift !== "regular" && l.schrift !== "bold" ? ` (Schrift ${l.schrift})` : "";
      parts.push(`Zeichen „${l.zeichen}“${l.fett ? " fett" : ""}${extra}`);
    }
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

  // ---------- Tileset (Nachtrag 02.12.) ----------
  // Raster der ganzen Tabelle: Zelle n = Index + 1, jede als Tile-ID im gewählten Stil
  function tilesetRaster(cols, rows, style) {
    const t = new Array(cols * rows);
    for (let i = 0; i < t.length; i++) t[i] = (i + 1) | ((style & 7) << 12);
    return { w: cols, h: rows, t };
  }

  // HansDither-Tile (16×16, ab 1) zur Zelle: Zellen 2T − 1 (links) und 2T (rechts); Vertrag 042, § 1
  function hansTile(cell) {
    if (!(cell > 0)) return null;
    return { tile: Math.ceil(cell / 2), side: cell % 2 === 1 ? "links" : "rechts" };
  }

  // Faktor für das Tileset: mindestens 2, damit Tiles am Telefon antippbar sind (der Kasten scrollt)
  function tilesetScale(width, tableWidth = 400) {
    return Math.max(2, scaleFor(width, tableWidth));
  }

  function mountTileset(doc, box, ctl) {
    // ctl: {variant: <select>, style: <select>, grid: <checkbox>, info: <p>, legend: <span>}
    const state = { data: null, base: "", scale: 2, sel: null };
    const area = doc.createElement("div");
    area.className = "tk-flaeche ts-flaeche";
    const img = doc.createElement("img");
    img.alt = "Tileset der Tilemap";
    const grid = doc.createElement("div");
    grid.className = "tk-gitter";
    const mark = doc.createElement("div");
    mark.className = "tk-zelle";
    mark.hidden = true;
    grid.append(mark);
    area.append(img, grid);
    box.replaceChildren(area);

    function option(value, text) {
      const o = doc.createElement("option");
      o.value = value; o.textContent = text;
      return o;
    }

    function raster() {
      const d = state.data;
      return tilesetRaster(d.spalten, d.zeilen, Number(ctl.style.value) || 0);
    }

    function layout() {
      if (!state.data) return;
      const d = state.data, [cw, ch] = d.zelle, w = d.spalten * cw, h = d.zeilen * ch;
      const s = state.scale = tilesetScale(box.clientWidth || w, w);
      area.style.width = `${w * s}px`; area.style.height = `${h * s}px`;
      img.width = w * s; img.height = h * s;
      Object.assign(grid.style, { left: "0px", top: "0px", width: `${w * s}px`, height: `${h * s}px`,
        backgroundSize: `${cw * s}px ${ch * s}px` });
      Object.assign(mark.style, { width: `${cw * s}px`, height: `${ch * s}px` });
      if (state.sel) place(state.sel);
    }

    function place(c) {
      const d = state.data, s = state.scale, [cw, ch] = d.zelle;
      state.sel = c;
      mark.hidden = false;
      mark.style.left = `${c.x * cw * s}px`; mark.style.top = `${c.y * ch * s}px`;
      const r = raster(), ht = hansTile(c.i + 1);
      ctl.info.textContent = describe(r, c.x, c.y, d.zeichen) + (ht ? ` · HansDither-Tile ${ht.tile} ${ht.side}` : "");
    }

    function point(ev) {
      if (!state.data) return;
      const b = grid.getBoundingClientRect(), d = state.data;
      const c = cellAt(ev.clientX - b.left, ev.clientY - b.top, state.scale, d.zelle, d.spalten, d.zeilen);
      if (c) place(c);
    }

    function legend() {
      const d = state.data, v = d.varianten.find((x) => x.name === ctl.variant.value);
      const f = v && v.farben[ctl.style.value];
      ctl.legend.textContent = f ? `Tinte ${f[0]} auf Papier ${f[1]}` : "";
    }

    function refresh() {
      if (!state.data) return;
      const q = `variante=${encodeURIComponent(ctl.variant.value)}&stil=${encodeURIComponent(ctl.style.value)}`;
      img.src = `${state.base}${state.data.bild}?${q}`;
      legend();
      if (state.sel) place(state.sel);
    }

    function show(data, base) {
      state.data = data; state.base = base;
      ctl.variant.replaceChildren(...data.varianten.map((v) => option(v.name, v.name)));
      ctl.variant.value = data.standard;
      ctl.style.replaceChildren(...Object.entries(data.stile).map(([s, n]) => option(s, `${s} ${n}`)));
      ctl.style.value = "0";
      layout();
      refresh();
    }

    grid.addEventListener("pointermove", point);
    grid.addEventListener("click", point);
    ctl.variant.addEventListener("change", refresh);
    ctl.style.addEventListener("change", refresh);
    const onGrid = () => box.classList.toggle("raster-an", ctl.grid.checked);
    ctl.grid.addEventListener("change", onGrid);
    onGrid();
    return { show, layout };
  }

  return { scaleFor, cellAt, split, describe, mount, tilesetRaster, hansTile, tilesetScale, mountTileset, MAX_SCALE };
});
