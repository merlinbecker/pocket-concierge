// Referenz-Renderer der Karten-DSL v1 (Stand 1.4) im Kartenprofil 400×240, 1 Bit (docs/karten-dsl.md).
// Layout-Karten (`layout: "day"`, `"day-summary"`) zeichnet er in einem festen Layout (Spec 013).
// choices erscheinen nicht im Inhalt, sondern als Overlay „Aktionen“ (Spec 012).
// Zweites Profil picpak-400x300 (Spec 014): E-Ink-Bilderrahmen, reine Darstellung ohne Aktionen, Fokus
// und Overlay, 9 Listenzeilen in Layout-Karten. server/picpak.py zeichnet es pixelgleich nach
// (Paritätstest mit server/tests/fixtures/picpak/); Änderungen am Profil immer an beiden Stellen.
// Maße und Aufteilung wie playdate/source/renderer.lua. Tiles und Schrift kommen als Dateien im
// Playdate-Format vom Server (Spec 010, assets/): Tileset std-table-16-16.png und die Bitmapschrift
// pocket-8x16 (normal und fett, .fnt + Bildtabelle). Nach dem Zeichnen wird jedes Pixel per
// Schwellwert auf Schwarz oder Weiß gesetzt (Sicherung für Linien und Rahmen).
"use strict";

const Render = (() => {
  const W = 400, HEADER = 24, FOOTER = 20, PAD = 8;
  // Kartenprofile (Spec 014). rows: Listenzeilen der Layout-Karten zusammen, max: je Liste,
  // fixed: untere Liste an fester Stelle (3 + 3) statt direkt unter der oberen
  const PROFILES = {
    "playdate-400x240": { name: "playdate-400x240", W: 400, H: 240, interactive: true, rows: 6, max: 3, fixed: true },
    "picpak-400x300": { name: "picpak-400x300", W: 400, H: 300, interactive: false, rows: 9, max: 6, fixed: false },
  };
  const ALIASES = { picpak: "picpak-400x300", playdate: "playdate-400x240" };
  const DEFAULT = PROFILES["playdate-400x240"];
  function profileOf(name) { return PROFILES[ALIASES[name] || name] || DEFAULT; }
  let H = DEFAULT.H, prof = DEFAULT;                // gesetzt von draw()
  const LINE = 18;                                  // Zeilenhöhe: 16 Glyph + 2
  const HINT = "A Aktionen", HINT_OPEN = "↑↓ wählen · A ok · B zurück";
  // Overlay „Aktionen“ (Spec 012): Kasten über dem Inhalt, unten bündig über der Fußzeile
  const OV = { X: 24, W: 352, ROW: 22, TOP: 24, GAP: 6 };
  const GLYPH_Y = 1, STRIKE_Y = 9, UNDERLINE_Y = 14; // Lage in der Zeile (Terminus: Grundlinie unter Zeile 11)
  const KIND_TILE = { status: 4, result: 2, question: 8, error: 3 };
  const LAYOUTS = new Set(["day", "day-summary"]);   // feste Layouts (Spec 013, DSL 1.3)
  // Zellen im Tileset std (1-basiert wie Playdate imagetable, assets/tilemap/std.json)
  // Ab Zelle 14 Tiles der Tageskarte (Spec 013, tools/tilemap/day_tiles.py): Tagesphasen, Schraffur,
  // Schrägkante (Meta-Tile 1×4) und große Ziffern (Meta-Tile 2×3, linke obere Zelle DIGIT(d))
  const TILE = {
    FRAME: 9, BOX_OPEN: 10, BOX_DONE: 11, BOX_PENDING: 12, CHECKMARK: 13, DSL_MAX: 8,
    PHASE: { morgen: 14, mittag: 15, abend: 16, nacht: 17 }, HATCH: 18, SLANT: 19,
    DIGIT: (d) => 25 + 24 * Math.floor(d / 4) + 2 * (d % 4),
  };
  const FILES = {
    tiles: ["tilemap/std-table-16-16.png", 16, 16],
    regular: "fonts/pocket-8x16",
    bold: "fonts/pocket-8x16-bold",
  };
  let base = "gfx/";   // relativ zu /concierge/ (Spec 011)
  let assets = null;
  let status = "Lade Schrift und Tiles …";

  // ---------- Assets laden ----------

  async function get(path) {
    const r = await fetch(base + path, { credentials: "same-origin", cache: "no-cache" });
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    return r;
  }

  // PNG → Bitmaske (1 = gesetzt: deckend und dunkel; Weiß und Durchsichtig = leer)
  async function sheet(path, cw, ch) {
    const bmp = await createImageBitmap(await (await get(path)).blob());
    const cv = document.createElement("canvas");
    cv.width = bmp.width; cv.height = bmp.height;
    const c = cv.getContext("2d");
    c.drawImage(bmp, 0, 0);
    const d = c.getImageData(0, 0, cv.width, cv.height).data;
    const mask = new Uint8Array(cv.width * cv.height);
    for (let i = 0, p = 0; i < d.length; i += 4, p++) {
      mask[p] = d[i + 3] >= 128 && d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114 < 128 ? 1 : 0;
    }
    if (cv.width < cw || cv.height < ch) throw new Error(`${path}: kleiner als eine Zelle`);
    return { w: cv.width, h: cv.height, cw, ch, cols: Math.floor(cv.width / cw), mask, atlas: {} };
  }

  // .fnt im Playdate-Format: „Zeichen Breite“ je Zeile in Zellreihenfolge, space, U+xxxx, tracking=, -- Kommentar
  function parseFnt(text) {
    const map = new Map(), width = [];
    let tracking = 0;
    for (const raw of String(text).split(/\r?\n/)) {
      const s = raw.trim();
      if (!s || s.startsWith("--")) continue;
      const t = /^tracking\s*=\s*(-?\d+)$/.exec(s);
      if (t) { tracking = Number(t[1]); continue; }
      if (/^[A-Za-z]+\s*=/.test(s)) continue;
      const m = /^(\S+)\s+(-?\d+)$/.exec(s);
      if (!m) continue;
      let ch = m[1];
      if (ch === "space") ch = " ";
      else if (/^U\+[0-9A-F]{1,6}$/i.test(ch)) ch = String.fromCodePoint(parseInt(ch.slice(2), 16));
      else if ([...ch].length !== 1) continue; // Kerning-Paar: nicht genutzt (Monospace)
      if (!map.has(ch)) map.set(ch, width.length);
      width.push(Number(m[2]));
    }
    return { map, width, tracking };
  }

  async function font(name) {
    const fnt = parseFnt(await (await get(`${name}.fnt`)).text());
    const s = await sheet(`${name}-table-8-16.png`, 8, 16);
    if (!fnt.width.length) throw new Error(`${name}.fnt: keine Zeichen`);
    const fallback = fnt.map.has("\ufffd") ? fnt.map.get("\ufffd") : fnt.map.get("?");
    return Object.assign(fnt, { sheet: s, fallback });
  }

  async function load(prefix) {
    if (prefix) base = prefix;
    try {
      const [tiles, regular, bold] = await Promise.all([
        sheet(...FILES.tiles), font(FILES.regular), font(FILES.bold)]);
      assets = { tiles, regular, bold };
      status = "";
    } catch (e) {
      status = `Schrift und Tiles nicht geladen (${e.message})`;
      throw e;
    }
  }

  // Für jede Farbe einmal ein Atlas mit genau den gesetzten Pixeln, sonst durchsichtig
  function atlas(s, color) {
    if (s.atlas[color]) return s.atlas[color];
    const cv = document.createElement("canvas");
    cv.width = s.w; cv.height = s.h;
    const c = cv.getContext("2d");
    const img = c.createImageData(s.w, s.h);
    const v = color === "#fff" ? 255 : 0;
    for (let p = 0; p < s.mask.length; p++) {
      if (s.mask[p]) { const i = p * 4; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
    }
    c.putImageData(img, 0, 0);
    return (s.atlas[color] = cv);
  }

  // Zelle (0-basiert) an ganzzahlige Position kopieren, ohne Glättung
  function blit(c, s, index, x, y, color, width) {
    const sx = (index % s.cols) * s.cw, sy = Math.floor(index / s.cols) * s.ch;
    if (index < 0 || sy + s.ch > s.h) return;
    const w = Math.min(s.cw, width || s.cw);
    if (w > 0) c.drawImage(atlas(s, color), sx, sy, w, s.ch, Math.round(x), Math.round(y), w, s.ch);
  }

  // ---------- Tiles ----------

  function tile(c, cell, x, y, color) {
    if (assets) blit(c, assets.tiles, cell - 1, x, y, color);
  }

  // Icon der DSL (Tiles 1–8, mit Rahmen); unbekannte Nummern → Info
  function icon(c, n, x, y, color) {
    const t = Number(n);
    tile(c, Number.isInteger(t) && t >= 1 && t <= TILE.DSL_MAX ? t : 1, x, y, color);
  }

  // Kästchen für checklist: offen, erledigt (gefüllt, Haken ausgespart) oder vorgemerkt (Haken im offenen Kasten).
  // Ausgesparte Pixel zeigen den Zeilenhintergrund.
  function checkbox(c, state, x, y, fg) {
    tile(c, state === "done" ? TILE.BOX_DONE : state === "pending" ? TILE.BOX_PENDING : TILE.BOX_OPEN, x, y, fg);
  }

  // ---------- Text ----------

  // Tab und geschütztes Leerzeichen → Leerzeichen, Steuer- und unsichtbare Zeichen entfallen
  function clean(s) {
    return String(s).replace(/[\t\u00a0\u2007\u202f]/g, " ").replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200d\u2060\ufe0e\ufe0f]/g, "");
  }

  function fontFor(bold) { return bold ? assets.bold : assets.regular; }

  // Glyph-Index: Zeichen, sonst Grundbuchstabe ohne Akzent, sonst Ersatz-Glyph (U+FFFD oder ?)
  function glyphOf(f, ch) {
    let i = f.map.get(ch);
    if (i === undefined) {
      const plain = ch.normalize("NFD")[0];
      if (plain !== ch) i = f.map.get(plain);
    }
    return i === undefined ? f.fallback : i;
  }

  function measure(f, s) {
    let w = 0;
    for (const ch of s) { const i = glyphOf(f, ch); w += (i === undefined ? 8 : f.width[i]) + f.tracking; }
    return w;
  }

  function drawText(c, f, s, x, y, color) {
    let cx = Math.round(x);
    for (const ch of s) {
      const i = glyphOf(f, ch);
      const w = i === undefined ? 8 : f.width[i];
      if (i !== undefined && ch !== " ") blit(c, f.sheet, i, cx, y, color, w);
      cx += w + f.tracking;
    }
    return cx;
  }

  function textWidth(text, bold) { return assets ? measure(fontFor(bold), clean(text)) : 0; }

  // *fett* und _kursiv_ → Abschnitte mit Stil
  function runs(text) {
    const out = [];
    let style = { b: false, i: false }, buf = "";
    for (const ch of String(text)) {
      if (ch === "*" || ch === "_") {
        if (buf) out.push({ s: buf, b: style.b, i: style.i });
        buf = "";
        style = ch === "*" ? { b: !style.b, i: style.i } : { b: style.b, i: !style.i };
      } else buf += ch;
    }
    if (buf) out.push({ s: buf, b: style.b, i: style.i });
    return out;
  }

  // Zeichnet Text mit Umbruch nach Wörtern in die Breite w; gibt die Zahl der Zeilen zurück.
  // *fett* = fette Schrift, _kursiv_ = unterstrichen, opts.strike = durchgestrichen.
  function drawRich(c, text, x, y, w, color, opts) {
    const o = opts || {};
    const lh = o.lineHeight || LINE;
    const words = [];
    for (const r of runs(clean(text))) {
      for (const part of r.s.split(/( +)/)) if (part) words.push({ s: part, b: r.b, i: r.i });
    }
    let cx = x, cy = y, lines = 1;
    c.fillStyle = color;
    for (const wd of words) {
      const f = fontFor(wd.b);
      const ww = measure(f, wd.s);
      if (/^ +$/.test(wd.s)) { if (cx > x) cx += ww; continue; }
      if (cx + ww > x + w && cx > x) { cx = x; cy += lh; lines++; }
      if (!o.measureOnly) {
        drawText(c, f, wd.s, cx, cy + GLYPH_Y, color);
        if (wd.i) c.fillRect(cx, cy + UNDERLINE_Y, ww, 1);
        if (o.strike) c.fillRect(cx, cy + STRIKE_Y, ww, 1);
      }
      cx += ww;
    }
    return lines;
  }

  // Einfache Textzeile ohne Format, z. B. Seitenzahl
  function plain(c, text, x, y, color, bold) { drawText(c, fontFor(bold), clean(text), x, y, color); }
  function centered(c, text, y, bold) { plain(c, text, Math.round((W - textWidth(text, bold)) / 2), y, "#000", bold); }

  function roundRect(c, x, y, w, h, r, fill) {
    c.beginPath();
    c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
    if (fill) c.fill(); else c.stroke();
  }

  // Bis Schrift und Tiles geladen sind: kurze Meldung (einzige Stelle mit Systemschrift, Spec 010 FR-012)
  function drawStatus(c) {
    c.fillStyle = "#000";
    c.textAlign = "center";
    c.textBaseline = "top";
    c.font = "14px sans-serif";
    c.fillText(status || "Lade …", W / 2, H / 2 - 8);
    c.textAlign = "left";
  }

  // ---------- Feste Layouts: Tageskarte und Ergebniskarte (Spec 013) ----------
  // Maße wie specs/013-karte-heute/plan.md, Entscheidung 4. Invertiert wird durch Umfärben.

  const DAY = { BLOCK_W: 96, BLOCK_H: 60, WEEK_X: 116, WEEK_CW: 24, RIGHT_X: 290, RIGHT_W: 108, BAND_Y: 60,
    SEC1: 66, ROW: 18, ROW_X: 28, GAP: 4, MIN: 3 };

  // Zeilen der beiden Listen (Spec 014): zuerst je bis zu 3; im Profil mit freien Zeilen gehen diese
  // zuerst an die obere, dann an die untere Liste (je höchstens prof.max). Eine leere Liste belegt
  // eine Zeile für ihren Hinweis.
  function dayRows(a, b, p) {
    let x = Math.min(a, DAY.MIN), y = Math.min(b, DAY.MIN);
    if (p.fixed) return [x, y];
    let free = p.rows - Math.max(x, 1) - Math.max(y, 1);
    const dx = Math.max(0, Math.min(free, Math.min(a, p.max) - x));
    x += dx; free -= dx;
    y += Math.max(0, Math.min(free, Math.min(b, p.max) - y));
    return [x, y];
  }

  // Lage des unteren Abschnitts: fest wie in Spec 013 (y 142) oder direkt unter der oberen Liste
  function sec2Y(x, p) { return DAY.SEC1 + DAY.ROW + (p.fixed ? DAY.MIN : Math.max(x, 1)) * DAY.ROW + DAY.GAP; }
  const WEEK_LETTERS = "MDMDFSS";

  // Text ohne *fett*/_kursiv_-Zeichen; das Layout setzt die Stile selbst
  function bare(s) { return clean(s == null ? "" : s).replace(/[*_]/g, ""); }

  function txt(c, s, x, y, color, bold) { return drawText(c, fontFor(bold), bare(s), x, y, color); }

  // Auf Breite w kürzen, mit „…“
  function fit(s, w, bold) {
    const f = fontFor(bold);
    let t = bare(s);
    if (measure(f, t) <= w) return t;
    while (t && measure(f, t + "…") > w) t = [...t].slice(0, -1).join("");
    return t.trimEnd() + "…";
  }

  // Nach Wörtern auf höchstens n Zeilen der Breite w umbrechen; zu lange Wörter gekürzt
  function wrap(s, w, bold, n) {
    const f = fontFor(bold), lines = [];
    for (const word of bare(s).split(/ +/).filter(Boolean)) {
      const last = lines.length ? lines[lines.length - 1] : null;
      if (last !== null && measure(f, `${last} ${word}`) <= w) lines[lines.length - 1] = `${last} ${word}`;
      else lines.push(fit(word, w, bold));
    }
    if (lines.length > n) { lines.length = n; lines[n - 1] = fit(`${lines[n - 1]} …`, w, bold); }
    return lines;
  }

  // Große Ziffern aus Meta-Tiles 2×3 (Glyph 24×48), Abstand 24 px
  function bigNumber(c, s, x, y, color) {
    for (const ch of s) {
      if (ch >= "0" && ch <= "9") {
        const base = TILE.DIGIT(Number(ch));
        for (let dy = 0; dy < 3; dy++) for (let dx = 0; dx < 2; dx++) tile(c, base + dy * 8 + dx, x + dx * 16, y + dy * 16, color);
      }
      x += 24;
    }
  }

  // Kopf: Datumsblock, Wochenleiste, Stempel, Tagesphase, Thema, Schraffur
  function dayHead(c, day) {
    const cal = day.cal || {};
    c.fillStyle = "#000";
    c.fillRect(0, 0, DAY.BLOCK_W, DAY.BLOCK_H);
    for (let k = 0; k < 4; k++) tile(c, TILE.SLANT + k, DAY.BLOCK_W, k * 16, "#000");
    const d = Number.isInteger(cal.d) ? String(cal.d) : "";
    bigNumber(c, d, d.length === 1 ? 18 : 6, 6, "#fff");
    c.fillStyle = "#fff"; c.fillRect(60, 8, 28, 20);
    txt(c, cal.wd || "", 66, 10, "#000", true);
    txt(c, cal.mon || "", 60, 34, "#fff", true);

    const days = Array.isArray(cal.days) ? cal.days : [], week = Array.isArray(day.week) ? day.week : [];
    for (let i = 0; i < 7; i++) {
      const x = DAY.WEEK_X + i * DAY.WEEK_CW, on = i === cal.today, col = on ? "#fff" : "#000";
      if (on) { c.fillStyle = "#000"; c.fillRect(x, 2, DAY.WEEK_CW - 2, 52); }
      txt(c, WEEK_LETTERS[i], x + 7, 4, col, true);
      const n = days[i] === undefined ? "" : String(days[i]).slice(0, 2);
      txt(c, n, x + Math.round((DAY.WEEK_CW - 2 - n.length * 8) / 2), 22, col, false);
      const k = Math.max(0, Math.min(3, Math.floor(Number(week[i]) || 0)));
      const x0 = x + Math.round((DAY.WEEK_CW - 2 - (k * 6 - 2)) / 2);
      c.fillStyle = col;
      for (let j = 0; j < k; j++) c.fillRect(x0 + j * 6, 44, 4, 4);
      if (i < 6 && !on && i + 1 !== cal.today) { c.fillStyle = "#000"; c.fillRect(x + DAY.WEEK_CW - 1, 6, 1, 44); }
    }

    if (day.daytype) {
      const stamp = fit(String(day.daytype).toUpperCase(), DAY.RIGHT_W - 30, true);
      c.fillStyle = "#000"; c.fillRect(DAY.RIGHT_X, 2, textWidth(stamp, true) + 6, 18);
      txt(c, stamp, DAY.RIGHT_X + 3, 3, "#fff", true);
    }
    tile(c, TILE.PHASE[day.phase] || TILE.PHASE.mittag, W - 18, 3, "#000");
    wrap(day.theme || "", DAY.RIGHT_W, true, 2).forEach((line, i) => txt(c, line, DAY.RIGHT_X, 22 + i * 16, "#000", true));

    for (let x = 0; x < W; x += 16) tile(c, TILE.HATCH, x, DAY.BAND_Y, "#000");
  }

  function daySection(c, y, cell, title) {
    tile(c, cell, 4, y, "#000");
    const x = txt(c, title, 26, y, "#000", true) + 6;
    c.fillStyle = "#000"; c.fillRect(x, y + 8, W - 4 - x, 1);
  }

  function rowY(sec, i) { return sec + DAY.ROW + i * DAY.ROW; }

  function emptyRow(c, y, s) { txt(c, s, 10, y, "#000", false); }

  // Inhalt einer Layout-Karte; Fokusziele und Treffer wie bei checklist (nur in Profilen mit Bedienung).
  // Rückgabe: Zahl der nicht gezeigten Einträge.
  function drawLayout(c, card, view, pending, hits, focusables) {
    const day = card.day && typeof card.day === "object" ? card.day : {};
    const live = prof.interactive;
    const list = (a) => (Array.isArray(a) ? a.filter((r) => r && typeof r === "object" && !Array.isArray(r)) : []);
    dayHead(c, day);
    const summary = card.layout === "day-summary";
    const top = list(summary ? day.done : day.events), bottom = list(summary ? day.postponed : day.todos);
    const [nx, ny] = dayRows(top.length, bottom.length, prof);
    const SEC2 = sec2Y(nx, prof);
    const hidden = top.length - nx + bottom.length - ny;
    if (summary) {
      daySection(c, DAY.SEC1, 2, "ERLEDIGT");
      const done = top.slice(0, nx);
      if (!done.length) emptyRow(c, rowY(DAY.SEC1, 0), "Nichts erledigt");
      done.forEach((r, i) => {
        const y = rowY(DAY.SEC1, i);
        checkbox(c, "done", 6, y, "#000");
        txt(c, fit(r.s, W - 4 - DAY.ROW_X, false), DAY.ROW_X, y, "#000", false);
      });
      daySection(c, SEC2, 4, "VERSCHOBEN");
      const later = bottom.slice(0, ny);
      if (!later.length) emptyRow(c, rowY(SEC2, 0), "Nichts verschoben");
      later.forEach((r, i) => {
        const y = rowY(SEC2, i);
        checkbox(c, "open", 6, y, "#000");
        const to = r.to ? fit(r.to, 64, true) : "";
        const tw = to ? textWidth(to, true) : 0;
        if (to) txt(c, to, W - 6 - tw, y, "#000", true);
        txt(c, fit(r.s, W - 6 - DAY.ROW_X - (tw ? tw + 8 : 0), false), DAY.ROW_X, y, "#000", false);
      });
      return hidden;
    }
    daySection(c, DAY.SEC1, 4, "TERMINE");
    const events = top.slice(0, nx);
    if (!events.length) emptyRow(c, rowY(DAY.SEC1, 0), "Keine Termine mehr");
    events.forEach((e, i) => {
      const y = rowY(DAY.SEC1, i), next = i === 0, col = next ? "#fff" : "#000";
      if (next) { c.fillStyle = "#000"; c.fillRect(4, y - 1, W - 8, DAY.ROW); }
      const x = e.time ? txt(c, fit(e.time, 64, true), 10, y, col, true) : 10;
      const tx = Math.max(x + 12, 74);
      txt(c, fit(e.s, W - 8 - tx, false), tx, y, col, false);
    });
    daySection(c, SEC2, TILE.BOX_DONE, "TO-DO");
    const todos = bottom.slice(0, ny);
    if (!todos.length) emptyRow(c, rowY(SEC2, 0), "Nichts offen");
    todos.forEach((it, i) => {
      const y = rowY(SEC2, i), f = focusables.length;
      const p = live ? pending[it.id] : undefined;
      const done = p ? p === "check" : !!it.done;
      checkbox(c, done && !p ? "done" : p === "check" ? "pending" : "open", 6, y, "#000");
      if (p) icon(c, 4, W - 24, y, "#000"); // vorgemerkt: Uhr rechts
      const s = fit(it.s, W - 8 - DAY.ROW_X - (p ? 24 : 0), false);
      txt(c, s, DAY.ROW_X, y, "#000", false);
      if (done) { c.fillStyle = "#000"; c.fillRect(DAY.ROW_X, y + 8, textWidth(s, false), 1); }
      if (!live) return;
      focusables.push({ type: "item", item: it });
      // Fokus als Rahmen: Invertieren markiert schon den nächsten Termin
      if (view.focus === f) { c.strokeStyle = "#000"; roundRect(c, 2.5, y - 1.5, W - 5, DAY.ROW + 1, 3, false); }
      hits.push({ x: 2, y: y - 2, w: W - 4, h: DAY.ROW + 2, focus: f });
    });
    return hidden;
  }

  // ---------- Aktionen (Spec 012) ----------

  // Aktionen einer Karte: zuerst Abhaken bzw. Wieder offen für den fokussierten Checklistenpunkt,
  // dann die choices in ihrer Reihenfolge.
  function actionsFor(card, focused, pending) {
    const out = [];
    if (focused && focused.type === "item") {
      const it = focused.item, p = (pending || {})[it.id];
      const done = p ? p === "check" : !!it.done;
      out.push({ type: "item", item: it, action: done ? "uncheck" : "check",
        label: `${done ? "Wieder offen" : "✓ Abhaken"}: ${it.s || ""}` });
    }
    for (const ch of (card && card.choices) || []) {
      if (ch && typeof ch === "object") out.push({ type: "choice", choice: ch, label: String(ch.label || ch.value || "") });
    }
    return out;
  }

  // Geometrie des Overlays für n Einträge
  function overlayBox(n) {
    const h = OV.TOP + 2 + n * OV.ROW + 2;
    return { x: OV.X, y: H - FOOTER - OV.GAP - h, w: OV.W, h };
  }

  function overlay(c, actions, focus, hits) {
    const b = overlayBox(actions.length);
    c.fillStyle = "#000";
    roundRect(c, b.x + 2, b.y + 2, b.w, b.h, 4, true);          // Schatten, 2 px versetzt
    c.fillStyle = "#fff";
    roundRect(c, b.x, b.y, b.w, b.h, 4, true);
    c.strokeStyle = "#000";
    roundRect(c, b.x + 0.5, b.y + 0.5, b.w - 1, b.h - 1, 4, false);
    drawRich(c, "*Aktionen*", b.x + 8, b.y + 3, b.w - 16, "#000");
    c.fillStyle = "#000"; c.fillRect(b.x + 1, b.y + OV.TOP - 2, b.w - 2, 1);
    actions.forEach((a, i) => {
      const y = b.y + OV.TOP + 2 + i * OV.ROW;
      const focused = i === focus;
      if (focused) { c.fillStyle = "#000"; roundRect(c, b.x + 4, y, b.w - 8, 20, 4, true); }
      c.save();
      c.beginPath(); c.rect(b.x + 4, y, b.w - 8, 20); c.clip();
      drawRich(c, a.label, b.x + 10, y + 1, 1000, focused ? "#fff" : "#000");
      c.restore();
      hits.push({ x: b.x + 4, y, w: b.w - 8, h: 20, action: i });
    });
  }

  // Skalierung (Spec 012, FR-002): Gerätepixel je Kartenpixel für die freie Fläche w×h (CSS-Pixel).
  // Ganzzahlig, wenn das höchstens 15 % kostet; sonst stufenlos (nächster Nachbar).
  function fitScale(w, h, dpr, profile) {
    const p = profile ? profileOf(profile) : DEFAULT;
    const k = Math.min(w / p.W, h / p.H) * (dpr || 1);
    if (!(k > 0)) return 0;
    const n = Math.floor(k);
    return n >= 1 && n >= k * 0.85 ? n : k;
  }

  // card: Karte; view: {scroll, focus, actions: null|{focus}, pending:{itemId:'check'|'uncheck'}};
  // nav: {index,total,info}; profile: Name des Kartenprofils (Standard playdate-400x240).
  // Rückgabe: {hits:[{x,y,w,h,focus|action}], focusables, actions, contentHeight}
  function draw(canvas, card, view, nav, profile) {
    prof = profileOf(profile);
    H = prof.H;
    view = prof.interactive ? view || {} : { scroll: 0, focus: -1, actions: null, pending: {} };
    nav = nav || {};
    const c = canvas.getContext("2d");
    c.save();
    c.fillStyle = "#fff";
    c.fillRect(0, 0, W, H);
    c.lineWidth = 1;
    const hits = [], focusables = [];
    let contentHeight = 0, actions = [];

    if (!assets) {
      drawStatus(c);
    } else if (!card && !prof.interactive) {
      centered(c, "Keine Karte", 142, true);
    } else if (!card) {
      centered(c, "Leertaste halten und sprechen", 96, true);
      centered(c, "oder Text eingeben", 116, false);
      centered(c, nav.info || "", 140, false);
    } else if (LAYOUTS.has(card.layout)) {
      const hidden = drawLayout(c, card, view, view.pending || {}, hits, focusables);
      const n = (Number.isInteger(card.day && card.day.more) && card.day.more > 0 ? card.day.more : 0) + hidden;
      const more = n > 0 ? `+${n} weitere` : "";
      actions = finish(c, card, view, hits, focusables, [more, prof.interactive ? nav.info : ""].filter(Boolean).join(" · "));
    } else {
      const top = HEADER, bottom = prof.interactive ? H - FOOTER : H;
      c.save();
      c.beginPath(); c.rect(0, top, W, bottom - top); c.clip();
      let y = top + 6 - (view.scroll || 0);
      const pending = view.pending || {};
      const visible = (yy, hh) => yy + hh > top && yy < bottom;
      const els = {
        text(e) {
          const n = drawRich(c, e.s || "", PAD, y, W - 2 * PAD, "#000");
          y += Math.max(n * LINE, LINE) + 2;
        },
        list(e) {
          (e.items || []).slice(0, 6).forEach((it) => {
            c.fillStyle = "#000";
            c.fillRect(PAD + 2, y + 8, 4, 2); c.fillRect(PAD + 3, y + 7, 2, 4);
            drawRich(c, String(it), PAD + 12, y, W - 2 * PAD - 12, "#000");
            y += 20;
          });
        },
        icon(e) { icon(c, e.tile, PAD, y, "#000"); y += 20; },
        bar(e) {
          const v = Math.max(0, Math.min(1, Number(e.value) || 0));
          if (e.label) { drawRich(c, e.label, PAD, y, W - 2 * PAD, "#000"); y += LINE; }
          c.strokeStyle = "#000"; c.strokeRect(PAD + 0.5, y + 0.5, W - 2 * PAD - 1, 9);
          c.fillStyle = "#000"; c.fillRect(PAD + 2, y + 2, Math.floor((W - 2 * PAD - 4) * v), 6);
          y += 16;
        },
        kv(e) {
          drawRich(c, String(e.k || ""), PAD, y, W / 2, "#000");
          const val = String(e.val || "");
          plain(c, val, W - PAD - textWidth(val, true), y + GLYPH_Y, "#000", true);
          y += 20;
        },
        sep() { c.fillStyle = "#000"; c.fillRect(PAD, y + 4, W - 2 * PAD, 1); y += 10; },
        checklist(e) {
          (e.items || []).slice(0, 6).forEach((it) => {
            const f = focusables.length;
            if (prof.interactive) focusables.push({ type: "item", item: it });
            const focused = prof.interactive && view.focus === f;
            const p = pending[it.id];
            const done = p ? p === "check" : !!it.done;
            if (focused) { c.fillStyle = "#000"; roundRect(c, PAD - 2, y, W - 2 * PAD + 4, 20, 4, true); }
            const fg = focused ? "#fff" : "#000";
            checkbox(c, done && !p ? "done" : (p === "check" ? "pending" : "open"), PAD, y + 2, fg);
            if (p) icon(c, 4, W - PAD - 18, y + 2, fg); // vorgemerkt: Uhr rechts
            drawRich(c, it.s || "", PAD + 20, y + 2, W - 2 * PAD - 44, fg, { strike: done });
            if (prof.interactive && visible(y, 20)) hits.push({ x: PAD - 2, y, w: W - 2 * PAD + 4, h: 20, focus: f });
            y += 22;
          });
        },
      };
      for (const e of card.elements || []) {
        const f = e && els[e.t];
        if (f) f(e); // unbekannte Typen überspringen
      }
      contentHeight = y + (view.scroll || 0) - top;
      c.restore();

      // Kopfzeile; ohne Bedienung ohne Seitenzahl und mit eckigem Icon-Hintergrund (pixelgenau nachbaubar)
      c.fillStyle = "#000";
      c.fillRect(0, 0, W, HEADER);
      const pos = prof.interactive ? `${nav.index}/${nav.total}` : "";
      const pw = pos ? textWidth(pos, false) + 6 : 0;
      c.save();
      c.beginPath(); c.rect(28, 0, W - 28 - PAD - pw, HEADER); c.clip();
      drawRich(c, `*${card.title || ""}*`, 28, 4, 1000, "#fff");
      c.restore();
      if (pos) plain(c, pos, W - PAD - pw + 6, 4 + GLYPH_Y, "#fff", false);
      c.fillStyle = "#fff";
      if (prof.interactive) roundRect(c, 5, 3, 18, 18, 3, true);
      else { c.fillRect(6, 3, 16, 18); c.fillRect(5, 4, 18, 16); }
      icon(c, KIND_TILE[card.kind] || 1, 6, 4, "#000");

      if (prof.interactive) actions = finish(c, card, view, hits, focusables, nav.info || "");
    }
    c.restore();
    threshold(c);
    return { hits, focusables, actions, contentHeight };
  }

  // Aktionen, Overlay und Fußzeile, gemeinsam für alle Karten; info = Text links in der Fußzeile
  function finish(c, card, view, hits, focusables, info) {
    // Aktionen: choices erscheinen nicht im Inhalt, sondern im Overlay (Spec 012); ohne Bedienung keine
    const actions = prof.interactive ? actionsFor(card, focusables[view.focus], view.pending || {}) : [];
    const open = view.actions && actions.length;
    if (open) {
      hits.length = 0; // Overlay ist modal: nur seine Einträge sind anklickbar
      overlay(c, actions, view.actions.focus || 0, hits);
    }

    // Fußzeile: links Status, rechts Hinweis auf die Aktionen
    c.fillStyle = "#fff"; c.fillRect(0, H - FOOTER, W, FOOTER);
    c.fillStyle = "#000"; c.fillRect(0, H - FOOTER, W, 1);
    const hint = open ? HINT_OPEN : actions.length ? HINT : "";
    const hw = open ? 0 : textWidth(hint, false);
    c.save();
    c.beginPath(); c.rect(0, H - FOOTER, W - (hw ? hw + 2 * PAD : 0), FOOTER); c.clip();
    drawRich(c, open ? hint : info, PAD, H - FOOTER + 2, 1000, "#000");
    c.restore();
    if (hw) plain(c, hint, W - PAD - hw, H - FOOTER + 2 + GLYPH_Y, "#000", false);
    return actions;
  }

  function threshold(c) {
    const img = c.getImageData(0, 0, W, H);
    const d = img.data;
    for (let i = 0; i < d.length; i += 4) {
      const v = d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114 < 140 ? 0 : 255;
      d[i] = d[i + 1] = d[i + 2] = v;
      d[i + 3] = 255;
    }
    c.putImageData(img, 0, 0);
  }

  // Größe eines Profils, z. B. für den Framebuffer der Web-UI
  function size(profile) { const p = profileOf(profile); return { name: p.name, W: p.W, H: p.H, interactive: p.interactive }; }

  return {
    draw, load, icon, checkbox, parseFnt, fitScale, actionsFor, overlayBox, dayRows, size, ready: () => !!assets,
    TILE, W, H: DEFAULT.H, HEADER, FOOTER, LINE, CONTENT: DEFAULT.H - HEADER - FOOTER,
  };
})();
