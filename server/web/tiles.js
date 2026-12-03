// Tile-Zeichner für Web und R1 (Spec 042, Vertrag specs/042-tilemap-raster/contracts/tile-raster.md).
// Der Server liefert je Karte ein Raster aus Tile-IDs (Format tiles-1); hier wird es nur noch gezeichnet:
// jede Zelle als Ausschnitt der Tilemap pocket (8×16), Tinte und Papier aus der Farbvariante.
// Bit 12 = invertiert. Fokus, Vormerkung (p), Statusfeld (st) und Scrollen mit festen Zeilen (fix) sind lokal.
// Eigener Text (Status, Leerlauf) nur über die Schrift-Glyphs aus pocket.json, nie mit einer Systemschrift;
// einzige Ausnahme ist der Hinweis „Lade …“, solange die Tilemap fehlt (Vertrag § 2, Regel 5).
"use strict";

const Tiles = (() => {
  const CW = 8, CH = 16;
  // Vertrag § 4: Bildschirm, Raster, Versatz, Fensterfläche [x, y, w, h] in Zellen, Farbvariante
  const PROFILES = {
    "playdate-400x240": { name: "playdate-400x240", W: 400, H: 240, cols: 50, rows: 15, ox: 0, oy: 0,
      win: [2, 1, 46, 13], variant: "mono", interactive: true },
    "r1-240x282": { name: "r1-240x282", W: 240, H: 282, cols: 30, rows: 17, ox: 0, oy: 5,
      win: [1, 1, 28, 15], variant: "r1", interactive: true },
    "picpak-400x300": { name: "picpak-400x300", W: 400, H: 300, cols: 46, rows: 17, ox: 16, oy: 14,
      win: null, variant: "picpak-rot", interactive: false },
  };
  const ALIASES = { picpak: "picpak-400x300", playdate: "playdate-400x240", r1: "r1-240x282" };
  const DEFAULT = PROFILES["playdate-400x240"];
  function profile(name) { return PROFILES[ALIASES[name] || name] || DEFAULT; }
  // Farbvariante zu Profil und Theme (wie tileraster.variant_for): PicPak rot oder gelb, sonst die des Profils
  function variantFor(name, theme) {
    const p = profile(name);
    return p.name === "picpak-400x300" ? (theme === "gelb" ? "picpak-gelb" : "picpak-rot") : p.variant;
  }

  let map = null;        // pocket.json
  let mask = null;       // Uint8Array, 1 = Pixel gesetzt (Tinte), Größe sheetW × sheetH
  let sheetW = 0, sheetH = 0;
  const atlases = {};

  async function load(base) {
    const prefix = base || "gfx/";
    const r = await fetch(`${prefix}tilemap/pocket.json`, { cache: "no-cache" });
    if (!r.ok) throw new Error(`pocket.json: HTTP ${r.status}`);
    const json = await r.json();
    const img = await fetch(`${prefix}tilemap/${json.image}`, { cache: "no-cache" });
    if (!img.ok) throw new Error(`${json.image}: HTTP ${img.status}`);
    const bmp = await createImageBitmap(await img.blob());
    const cv = document.createElement("canvas");
    cv.width = bmp.width; cv.height = bmp.height;
    const c = cv.getContext("2d");
    c.drawImage(bmp, 0, 0);
    const px = c.getImageData(0, 0, bmp.width, bmp.height).data;
    const m = new Uint8Array(bmp.width * bmp.height);
    // 1 Bit: Schwarz = gesetzt; Weiß oder durchsichtig = leer
    for (let i = 0; i < m.length; i++) m[i] = px[i * 4 + 3] >= 128 && px[i * 4] < 128 ? 1 : 0;
    map = json; mask = m; sheetW = bmp.width; sheetH = bmp.height;
    for (const k of Object.keys(atlases)) delete atlases[k];
  }
  function ready() { return !!map; }

  function rgb(hex) {
    const h = String(hex || "#000000").replace("#", "");
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  // [Tinte, Papier] je Variante und Stil (Vertrag § 5); unbekannter Stil wie der Server: Stil 0
  function colors(variant, style) {
    const v = (map.variants || {})[variant] || map.variants.mono;
    return v[String(style)] || v["0"];
  }

  // Ein Atlas je Variante und Stil: die Tabelle in Tinte auf Papier, darunter eine Zeile nur Papier
  // (für Zell-ID 0 und den Rand). Erst bei Bedarf gebaut.
  function atlas(variant, style) {
    const key = `${variant}/${style}`;
    if (atlases[key]) return atlases[key];
    const [ink, paper] = colors(variant, style).map(rgb);
    const cv = document.createElement("canvas");
    cv.width = sheetW; cv.height = sheetH + CH;
    const c = cv.getContext("2d");
    const img = c.createImageData(sheetW, sheetH + CH);
    const d = img.data;
    for (let i = 0; i < sheetW * (sheetH + CH); i++) {
      const col = i < mask.length && mask[i] ? ink : paper;
      d[i * 4] = col[0]; d[i * 4 + 1] = col[1]; d[i * 4 + 2] = col[2]; d[i * 4 + 3] = 255;
    }
    c.putImageData(img, 0, 0);
    atlases[key] = cv;
    return cv;
  }

  // Quelle einer Zelle in der Tabelle: n = cy·50 + cx + 1; 0 = leer (Papierzeile unter der Tabelle)
  function source(id) {
    const n = id & 0x0FFF;
    const cols = map.columns || sheetW / CW;
    if (!n || n > cols * (map.rows || sheetH / CH)) return [CW, sheetH];
    return [((n - 1) % cols) * CW, Math.floor((n - 1) / cols) * CH];
  }

  // ---------- Text über die Schrift-Glyphs ----------

  function text(str, bold) {
    const chars = Array.from(map.chars);
    const base = map.fonts[bold ? "bold" : "regular"];
    const bad = chars.indexOf("�");
    return Array.from(String(str)).map((ch) => {
      let i = chars.indexOf(ch);
      if (i < 0) i = chars.indexOf(ch.normalize("NFD")[0]);
      return base + (i < 0 ? Math.max(0, bad) : i);
    });
  }
  // auf n Zeichen kürzen, mit „…“
  function fit(str, n) {
    const a = Array.from(String(str || ""));
    return a.length <= n ? a.join("") : a.slice(0, Math.max(0, n - 1)).join("") + "…";
  }
  // Text in eine Zeile eines Tile-Arrays schreiben; der Stil der Zellen bleibt
  function put(t, w, y, x, n, str, bold) {
    const ids = text(fit(str, n).padEnd(n, " "), bold);
    for (let i = 0; i < n; i++) {
      const k = y * w + x + i;
      if (k >= 0 && k < t.length) t[k] = (t[k] & 0x7000) | ids[i];
    }
  }

  // Leerlauf ohne Tageskarte: Zeilen mittig, unten das Statusfeld
  function idle(name, lines) {
    const p = profile(name);
    const t = new Array(p.cols * p.rows).fill(0);
    const top = Math.max(0, Math.floor((p.rows - lines.length) / 2) - 1);
    if (map) lines.forEach((s, i) => {   // ohne Tilemap zeichnet draw() ohnehin nur „Lade …“
      const str = fit(s, p.cols - 2), len = Array.from(str).length;
      put(t, p.cols, top + i, Math.floor((p.cols - len) / 2), len, str, i === 0);
    });
    return { v: 1, w: p.cols, h: p.rows, t, st: [p.rows - 1, 1, p.cols - 2] };
  }

  // Kleines Hinweisfenster mit Rahmen (frame-*), Zeilen mittig, erste fett; lokal erzeugt, z. B. für das
  // Diktat am R1 (Spec 046). Ohne Tilemap leer (draw() zeigt dann ohnehin nur „Lade …“).
  function panel(name, lines, width) {
    const p = profile(name);
    const w = Math.max(4, Math.min(width || 22, p.win ? p.win[2] : p.cols)), h = lines.length + 2;
    const t = new Array(w * h).fill(0);
    if (map) {
      const g = (k) => { const v = map.glyphs && map.glyphs[k]; return v && v[0] ? v[0][0] : 0; };
      for (let x = 1; x < w - 1; x++) { t[x] = g("frame-t"); t[(h - 1) * w + x] = g("frame-b"); }
      for (let y = 1; y < h - 1; y++) { t[y * w] = g("frame-l"); t[y * w + w - 1] = g("frame-r"); }
      t[0] = g("frame-tl"); t[w - 1] = g("frame-tr"); t[(h - 1) * w] = g("frame-bl"); t[h * w - 1] = g("frame-br");
      lines.forEach((s, i) => {
        const str = fit(s, w - 4), len = Array.from(str).length;
        if (len) put(t, w, i + 1, Math.floor((w - len) / 2), len, str, i === 0);
      });
    }
    return { v: 1, w, h, t };
  }

  // ---------- Lage und Scrollen ----------

  // Lage eines Fensters in Zellen: mittig in der Fensterfläche; höher als die Fläche = scrollt mit festen Zeilen
  function place(p, r) {
    if (!p.win) return { x: 0, y: 0, vis: p.rows, fixTop: 0, fixBot: 0, maxScroll: 0 };
    const [wx, wy, ww, wh] = p.win;
    const x = wx + Math.floor((ww - r.w) / 2);
    if (r.h <= wh) return { x, y: wy + Math.floor((wh - r.h) / 2), vis: r.h, fixTop: 0, fixBot: 0, maxScroll: 0 };
    const fix = Array.isArray(r.fix) ? r.fix : [0, 0];
    const fixTop = Math.min(fix[0] || 0, wh), fixBot = Math.min(fix[1] || 0, wh - fixTop);
    const mid = wh - fixTop - fixBot;
    return { x, y: wy, vis: wh, fixTop, fixBot, maxScroll: Math.max(0, r.h - fixTop - fixBot - mid) };
  }
  // Basis: ganzflächig ab (0, 0), ohne Scrollen
  function fixed(p, r) { return { x: 0, y: 0, vis: Math.min(r.h, p.rows), fixTop: 0, fixBot: 0, maxScroll: 0 }; }
  // Rasterzeilen, die sichtbar sind, in Bildschirmreihenfolge
  function rowsOf(r, pl, scroll) {
    if (!pl.maxScroll) return Array.from({ length: Math.min(r.h, pl.vis) }, (_, i) => i);
    const s = Math.max(0, Math.min(pl.maxScroll, scroll || 0));
    const mid = pl.vis - pl.fixTop - pl.fixBot;
    const out = [];
    for (let i = 0; i < pl.fixTop; i++) out.push(i);
    for (let i = 0; i < mid; i++) out.push(pl.fixTop + s + i);
    for (let i = pl.fixBot; i > 0; i--) out.push(r.h - i);
    return out;
  }
  // Scrollstand, bei dem das Fokusziel i sichtbar ist (zeilenweise, Vertrag § 2 Regel 4)
  // base = true: Basisraster (scrollt nie)
  function reveal(name, r, i, scroll, base) {
    const p = profile(name), pl = base ? fixed(p, r) : place(p, r), f = (r.f || [])[i];
    let s = Math.max(0, Math.min(pl.maxScroll, scroll || 0));
    if (!f || !pl.maxScroll || f.y < pl.fixTop || f.y >= r.h - pl.fixBot) return s;
    const mid = pl.vis - pl.fixTop - pl.fixBot;
    if (f.y < pl.fixTop + s) s = f.y - pl.fixTop;
    else if (f.y >= pl.fixTop + s + mid) s = f.y - pl.fixTop - mid + 1;
    return Math.max(0, Math.min(pl.maxScroll, s));
  }

  // Ein Schritt mit Rad bzw. ↑↓: zum nächsten sichtbaren Ziel; sonst eine Zeile scrollen (das erste dann
  // sichtbare Ziel bekommt den Fokus); am Ende mit wrap umlaufen (R1), sonst stehen bleiben.
  function step(name, r, focus, scroll, d, wrap, base) {
    const p = profile(name), pl = base ? fixed(p, r) : place(p, r), f = r.f || [], n = f.length;
    const shownAt = (i, s) => rowsOf(r, pl, s).includes(f[i].y);
    const next = focus + d;
    if (n && next >= 0 && next < n && shownAt(next, scroll)) return { focus: next, scroll };
    const s = scroll + d;
    if (pl.maxScroll && s >= 0 && s <= pl.maxScroll) {
      let fo = focus;
      if (n && !(fo >= 0 && fo < n && shownAt(fo, s))) {
        const seen = f.map((_, i) => i).filter((i) => shownAt(i, s));
        if (seen.length) fo = d > 0 ? seen[0] : seen[seen.length - 1];
      }
      return { focus: fo, scroll: s };
    }
    if (n && next >= 0 && next < n) return { focus: next, scroll: reveal(name, r, next, scroll, base) };
    if (!wrap) return { focus, scroll };
    if (!n) return { focus, scroll: d > 0 ? 0 : pl.maxScroll };
    const fo = d > 0 ? 0 : n - 1;
    return { focus: fo, scroll: reveal(name, r, fo, d > 0 ? 0 : pl.maxScroll, base) };
  }
  // Ist das Fokusziel i im zuletzt gezeichneten aktiven Raster zu sehen? Nur dann wirkt A bzw. die Taste.
  function shown(layout, i) {
    const f = layout && layout.active ? (layout.active.f || [])[i] : null;
    return !!f && layout.rows.includes(f.y);
  }

  // ---------- Zeichnen ----------

  // Raster mit lokalem Zustand: Vormerkung p ([x, y, id]), Statustext ins Feld st, Fokus per XOR auf Bit 12
  function prepare(r, opts) {
    const t = Array.isArray(r.t) ? r.t.slice(0, r.w * r.h) : [];
    while (t.length < r.w * r.h) t.push(0);
    for (const c of opts.pending || []) {
      if (Array.isArray(c) && c[0] >= 0 && c[0] < r.w && c[1] >= 0 && c[1] < r.h) t[c[1] * r.w + c[0]] = c[2] & 0x7FFF;
    }
    if (Array.isArray(r.st) && opts.status !== undefined && opts.status !== null) {
      put(t, r.w, r.st[0], r.st[1], Math.min(r.st[2], r.w - r.st[1]), opts.status, false);
    }
    const f = opts.focus >= 0 ? (r.f || [])[opts.focus] : null;
    if (f) for (let x = f.x; x < Math.min(r.w, f.x + f.w); x++) t[f.y * r.w + x] ^= 0x1000;
    return t;
  }

  function cell(c, variant, id, dx, dy) {
    const [sx, sy] = source(id);
    c.drawImage(atlas(variant, (id >> 12) & 7), sx, sy, CW, CH, dx, dy, CW, CH);
  }

  function drawRaster(c, p, variant, r, t, x0, y0, rows) {
    rows.forEach((ry, i) => {
      for (let x = 0; x < r.w; x++) {
        const dx = p.ox + (x0 + x) * CW, dy = p.oy + (y0 + i) * CH;
        if (dx >= 0 && dy >= 0 && dx < p.W && dy < p.H) cell(c, variant, t[ry * r.w + x], dx, dy);
      }
    });
  }

  function loading(canvas, p) {
    // Ladehinweis (einzige Systemschrift, Vertrag § 2 Regel 5)
    const c = canvas.getContext("2d");
    c.fillStyle = "#fff"; c.fillRect(0, 0, p.W, p.H);
    c.fillStyle = "#000"; c.font = "16px sans-serif"; c.fillText("Lade …", 8, 24);
  }

  // view: {profile, variant, base, win, focus, scroll, pending: {base, win}, status}
  // base/win: Raster nach Vertrag § 2 (win = offenes Fenster oder null); Fokus und Scrollen gelten für das
  // aktive Raster (Fenster, sonst Basis). Rückgabe: Lage für Klicks und Scrollen.
  function draw(canvas, view) {
    const p = profile(view.profile);
    const variant = view.variant || p.variant;
    if (!map) { loading(canvas, p); return { active: null, targets: 0, rows: [], x0: 0, y0: 0, maxScroll: 0 }; }
    const c = canvas.getContext("2d");
    c.imageSmoothingEnabled = false;
    // Hintergrund und Rand: Papier der Variante (Mitte der Papierzeile gestreckt)
    c.drawImage(atlas(variant, 0), CW, sheetH, CW, CH, 0, 0, p.W, p.H);
    const pend = view.pending || {};
    let win = view.win || null, base = view.base || null;
    // Profil ohne Fenster (PicPak-Vorschau): das Fenster wird ganzflächig gezeigt
    if (win && !p.win) { base = win; win = null; }
    const out = { active: null, targets: 0, rows: [], x0: 0, y0: 0, maxScroll: 0 };
    if (base) {
      const t = prepare(base, { pending: pend.base, status: view.status, focus: win || !p.interactive ? -1 : view.focus });
      const rows = Array.from({ length: Math.min(base.h, p.rows) }, (_, i) => i);
      drawRaster(c, p, variant, base, t, 0, 0, rows);
      if (!win) Object.assign(out, { active: base, targets: p.interactive ? (base.f || []).length : 0, rows });
    }
    if (win) {
      const pl = place(p, win);
      const rows = rowsOf(win, pl, view.scroll);
      const t = prepare(win, { pending: pend.win, status: view.status, focus: view.focus });
      drawRaster(c, p, variant, win, t, pl.x, pl.y, rows);
      Object.assign(out, { active: win, targets: (win.f || []).length, rows, x0: pl.x, y0: pl.y, maxScroll: pl.maxScroll });
    }
    out.profile = p.name;
    return out;
  }

  // Klick bzw. Tippen (Pixel im Raster des Bildschirms) → Index des Fokusziels oder -1
  function hit(layout, px, py) {
    if (!layout || !layout.active) return -1;
    const p = profile(layout.profile);
    const cx = Math.floor((px - p.ox) / CW) - layout.x0, cy = Math.floor((py - p.oy) / CH) - layout.y0;
    if (cy < 0 || cy >= layout.rows.length) return -1;
    const ry = layout.rows[cy];
    return (layout.active.f || []).findIndex((f) => f.y === ry && cx >= f.x && cx < f.x + f.w);
  }

  // Skalierung (Spec 012): ganzzahlig, wenn das höchstens 15 % kostet, sonst stufenlos
  function fitScale(w, h, dpr, name) {
    const p = profile(name);
    const k = Math.min(w / p.W, h / p.H) * (dpr || 1);
    if (!(k > 0)) return 0;
    const n = Math.floor(k);
    return n >= 1 && n >= k * 0.85 ? n : k;
  }

  return { PROFILES, profile, variantFor, load, ready, text, fit, idle, panel, place, reveal, step, shown, draw, hit, fitScale, atlas, source };
})();
