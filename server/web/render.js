// Referenz-Renderer der Karten-DSL v1 (Stand 1.4) im Kartenprofil 400×240, 1 Bit (docs/karten-dsl.md).
// Layout-Karten (`layout: "day"`) zeichnet er in einem festen Layout (Spec 013); am Abend mit Abschluss
// (Spec 041), die alte Ergebniskarte `day-summary` wie `day` in Phase `abend`.
// choices erscheinen nicht im Inhalt, sondern als Overlay „Aktionen“ (Spec 012).
// Zweites Profil picpak-400x300 (Spec 014, eigenes Layout seit Spec 021): E-Ink-Bilderrahmen, reine
// Darstellung ohne Aktionen, Fokus und Overlay, 16 px weißer Rand, vier Farben (Themes rot und gelb),
// Layout-Karten fest 3 + 3 plus bis zu 2 Zeilen „Gerade dran“ (Spec 032). Eigener Zeichenweg drawPicpak;
// server/picpak.py zeichnet es pixelgleich (Paritätstest mit
// server/tests/fixtures/picpak/); Änderungen am Profil immer an beiden Stellen.
// Maße und Aufteilung wie playdate/source/renderer.lua. Tiles und Schrift kommen als Dateien im
// Playdate-Format vom Server (Spec 010, assets/): Tileset std-table-16-16.png und die Bitmapschrift
// pocket-8x16 (normal und fett, .fnt + Bildtabelle). Nach dem Zeichnen wird jedes Pixel per
// Schwellwert auf Schwarz oder Weiß gesetzt (Sicherung für Linien und Rahmen), im Profil picpak auf die
// nächste der vier Ankerfarben.
"use strict";

const Render = (() => {
  const HEADER = 24, FOOTER = 20, PAD = 8;
  let W = 400;                                      // Breite des aktuellen Profils, gesetzt von draw()
  // Kartenprofile (Spec 014). Layout-Karten zeigen fest 3 + 3 Einträge (Spec 032); now: Zeilen des
  // Abschnitts „Gerade dran“ (day.now, nur Tageskarte, mit ihm rücken die Zeilen auf 16 px zusammen);
  // fixed: untere Liste an fester Stelle statt direkt unter der oberen. hint/open: Fußzeile ohne bzw. mit offenem Overlay;
  // back: eigener Eintrag „Zurück“ im Overlay (Gerät ohne Zurück-Taste); idle: Text ohne Karte.
  const IDLE = ["Leertaste halten und sprechen", "oder Text eingeben"];
  const PROFILES = {
    // nowInline (Nachtrag 01.12.): „Gerade dran“ ohne Abschnittskopf, Symbol vor der ersten Zeile. Seit dem
    // Nachtrag 02.12. ist „Gerade dran“ überall ein Satz (now = Zeilen dafür, Umbruch an Wortgrenzen).
    "playdate-400x240": { name: "playdate-400x240", W: 400, H: 240, interactive: true, now: 1, fixed: true,
      nowInline: true },
    "picpak-400x300": { name: "picpak-400x300", W: 400, H: 300, interactive: false, now: 2, fixed: false },
    // Rabbit R1 (Spec 028 B): hochkant, Scrollrad und Seitentaste, keine Zurück-Taste; 3 + 3 + 1 „Gerade dran“
    // fill/on (Nachtrag 01.12.): Flächen (Datumsblock, erster Termin, Fokus, Kopfzeile) in der Gehäusefarbe des R1
    // (Leuchtorange, Annahme #FF4F00), Schrift darauf Schwarz (Kontrast ≈ 6,4:1); Papier bleibt Weiß.
    // R1 (Nachtrag 01.12.): Abschnitt „Gerade dran“ mit Überschrift wie Termine und To-dos, darunter eine Zeile
    "r1-240x282": { name: "r1-240x282", W: 240, H: 282, interactive: true, now: 1, fixed: false,
      fill: "#ff4f00", on: "#000",
      compact: true, hint: "Taste: Aktionen", open: "Rad wählen · Taste ok", back: true,
      idle: ["Taste halten und sprechen", "Rad: Karten und Einträge"] },
  };
  const ALIASES = { picpak: "picpak-400x300", playdate: "playdate-400x240", r1: "r1-240x282" };
  const DEFAULT = PROFILES["playdate-400x240"];
  function profileOf(name) { return PROFILES[ALIASES[name] || name] || DEFAULT; }
  let H = DEFAULT.H, prof = DEFAULT;                // gesetzt von draw()
  let FILL = "#000", ON = "#fff";                   // Flächen und Schrift darauf (Profil r1: Orange und Schwarz)
  const LINE = 18;                                  // Zeilenhöhe: 16 Glyph + 2
  const HINT = "A Aktionen", HINT_OPEN = "↑↓ wählen · A ok · B zurück";
  // Overlay „Aktionen“ (Spec 012): Kasten über dem Inhalt, unten bündig über der Fußzeile
  const OV = { X: 24, W: 352, ROW: 22, TOP: 24, GAP: 6 };
  const GLYPH_Y = 1, STRIKE_Y = 9, UNDERLINE_Y = 14; // Lage in der Zeile (Terminus: Grundlinie unter Zeile 11)
  const KIND_TILE = { status: 4, result: 2, question: 8, error: 3 };
  const LAYOUTS = new Set(["day", "day-summary"]);   // feste Layouts (Spec 013, DSL 1.3); day-summary nur Altlast (Spec 041)
  // Zellen im Tileset std (1-basiert wie Playdate imagetable, assets/tilemap/std.json)
  // Ab Zelle 14 Tiles der Tageskarte (Spec 013, tools/tilemap/day_tiles.py): Tagesphasen, Schraffur,
  // Schrägkante (Meta-Tile 1×4) und große Ziffern (Meta-Tile 2×3, linke obere Zelle DIGIT(d))
  const TILE = {
    FRAME: 9, BOX_OPEN: 10, BOX_DONE: 11, BOX_PENDING: 12, CHECKMARK: 13, DSL_MAX: 8,
    PHASE: { morgen: 14, mittag: 15, abend: 16, nacht: 17 }, HATCH: 18, SLANT: 19, NOW: 23,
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
    const hex = /^#[0-9a-f]{6}$/i.test(color) ? [1, 3, 5].map((k) => parseInt(color.slice(k, k + 2), 16)) : null;
    const [r, g, b] = PALETTE[color] || hex || PALETTE[BLACK];
    for (let p = 0; p < s.mask.length; p++) {
      if (s.mask[p]) { const i = p * 4; img.data[i] = r; img.data[i + 1] = g; img.data[i + 2] = b; img.data[i + 3] = 255; }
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
    SEC1: 66, ROW: 18, ROW_TIGHT: 16, ROW_X: 28, GAP: 4, MIN: 3 };

  // Zeilen der beiden Listen: fest je bis zu 3 in allen Profilen (Spec 032, ersetzt Spec 026).
  // Eine leere Liste belegt eine Zeile für ihren Hinweis.
  function dayRows(a, b) { return [Math.min(a, DAY.MIN), Math.min(b, DAY.MIN)]; }

  // Lage des nächsten Abschnitts: fest wie in Spec 013 (y 142) oder direkt unter der Liste davor
  function nextSec(sec, x, p, row) { return sec + row + (p.fixed ? DAY.MIN : Math.max(x, 1)) * row + DAY.GAP; }

  // „Gerade dran“ als ein Satz (Nachtrag 02.12.): Text bleibt, eine Liste wird zu „A, B und C“ verbunden
  function nowSentence(now) {
    if (typeof now === "string") return bare(now).replace(/ +/g, " ").trim();
    if (!Array.isArray(now)) return "";
    const parts = now.map((r) => (r && typeof r === "object" && !Array.isArray(r) ? r.s : typeof r === "string" ? r : ""))
      .map((t) => bare(t).replace(/ +/g, " ").trim()).filter(Boolean);
    if (parts.length < 2) return parts.join("");
    const head = parts.slice(0, -1).map((t) => t.replace(/[.;,]+$/, ""));
    return `${head.join(", ")} und ${parts[parts.length - 1]}`;
  }

  // Satz auf höchstens n Zeilen der Breite w, Umbruch und Kürzung („…“) an Wortgrenzen
  function clipWords(s, w, bold, n) {
    const f = fontFor(bold), words = s.split(/ +/).filter(Boolean), lines = [];
    let i = 0;
    while (i < words.length && lines.length < n) {
      let cur = "";
      while (i < words.length) {
        const cand = cur ? `${cur} ${words[i]}` : words[i];
        if (measure(f, cand) <= w) { cur = cand; i++; } else if (!cur) { cur = fit(words[i], w, bold); i++; break; } else break;
      }
      lines.push(cur);
    }
    if (i < words.length && lines.length && !lines[lines.length - 1].endsWith("…")) {
      let last = lines[lines.length - 1];
      while (measure(f, `${last}…`) > w && last.includes(" ")) last = last.slice(0, last.lastIndexOf(" "));
      lines[lines.length - 1] = fit(`${last.replace(/[,;:]+$/, "")}…`, w, bold);
    }
    return lines;
  }

  // Zeilen von day.now (Spec 032), höchstens p.now, für die Textbreite w
  function nowRows(day, p, w) {
    if (!p.now) return [];
    const s = nowSentence(day.now);
    return s ? clipWords(s, w, false, p.now).map((t) => ({ s: t })) : [];
  }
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
    c.fillStyle = FILL;
    c.fillRect(0, 0, DAY.BLOCK_W, DAY.BLOCK_H);
    for (let k = 0; k < 4; k++) tile(c, TILE.SLANT + k, DAY.BLOCK_W, k * 16, FILL);
    const d = Number.isInteger(cal.d) ? String(cal.d).padStart(2, "0") : "";   // immer zweistellig
    bigNumber(c, d, d.length === 1 ? 18 : 6, 6, ON);
    c.fillStyle = "#fff"; c.fillRect(60, 8, 28, 20);
    txt(c, cal.wd || "", 66, 10, "#000", true);
    txt(c, cal.mon || "", 60, 34, ON, true);

    const days = Array.isArray(cal.days) ? cal.days : [], week = Array.isArray(day.week) ? day.week : [];
    for (let i = 0; i < 7; i++) {
      const x = DAY.WEEK_X + i * DAY.WEEK_CW, on = i === cal.today, col = on ? ON : "#000";
      if (on) { c.fillStyle = FILL; c.fillRect(x, 2, DAY.WEEK_CW - 2, 52); }
      txt(c, WEEK_LETTERS[i], x + 7, 4, col, true);
      const n = days[i] === undefined ? "" : String(days[i]).slice(0, 2).padStart(2, "0");
      txt(c, n, x + Math.round((DAY.WEEK_CW - 2 - n.length * 8) / 2), 22, col, false);
      const k = Math.max(0, Math.min(3, Math.floor(Number(week[i]) || 0)));
      const x0 = x + Math.round((DAY.WEEK_CW - 2 - (k * 6 - 2)) / 2);
      c.fillStyle = col;
      for (let j = 0; j < k; j++) c.fillRect(x0 + j * 6, 44, 4, 4);
      if (i < 6 && !on && i + 1 !== cal.today) { c.fillStyle = "#000"; c.fillRect(x + DAY.WEEK_CW - 1, 6, 1, 44); }
    }

    if (day.daytype) {
      const stamp = fit(String(day.daytype).toUpperCase(), DAY.RIGHT_W - 30, true);
      c.fillStyle = FILL; c.fillRect(DAY.RIGHT_X, 2, textWidth(stamp, true) + 6, 18);
      txt(c, stamp, DAY.RIGHT_X + 3, 3, ON, true);
    }
    tile(c, TILE.PHASE[day.phase] || TILE.PHASE.mittag, W - 18, 3, "#000");
    wrap(day.theme || "", DAY.RIGHT_W, true, 2).forEach((line, i) => txt(c, line, DAY.RIGHT_X, 22 + i * 16, "#000", true));

    for (let x = 0; x < W; x += 16) tile(c, TILE.HATCH, x, DAY.BAND_Y, "#000");
  }

  // Profil r1-240x282 (Spec 028 B): Datumsblock und Schrägkante wie oben, rechts daneben Stempel, Phase
  // und Thema; die Woche darunter als eine Zeile (Buchstabe und Tag, heute invertiert, Punkte als Striche)
  const R1 = { RIGHT_X: 116, WEEK_Y: 64, WEEK_H: 18, BAND_Y: 82, SEC1: 88, ROW_X: 24 };

  function r1Head(c, day) {
    const cal = day.cal || {};
    c.fillStyle = FILL;
    c.fillRect(0, 0, DAY.BLOCK_W, DAY.BLOCK_H);
    for (let k = 0; k < 4; k++) tile(c, TILE.SLANT + k, DAY.BLOCK_W, k * 16, FILL);
    const d = Number.isInteger(cal.d) ? String(cal.d).padStart(2, "0") : "";   // immer zweistellig
    bigNumber(c, d, d.length === 1 ? 18 : 6, 6, ON);
    c.fillStyle = "#fff"; c.fillRect(60, 8, 28, 20);
    txt(c, cal.wd || "", 66, 10, "#000", true);
    txt(c, cal.mon || "", 60, 34, ON, true);

    const rw = W - R1.RIGHT_X - 2;
    if (day.daytype) {
      const stamp = fit(String(day.daytype).toUpperCase(), rw - 24, true);
      c.fillStyle = FILL; c.fillRect(R1.RIGHT_X, 2, textWidth(stamp, true) + 6, 18);
      txt(c, stamp, R1.RIGHT_X + 3, 3, ON, true);
    }
    tile(c, TILE.PHASE[day.phase] || TILE.PHASE.mittag, W - 18, 3, "#000");
    wrap(day.theme || "", rw, true, 2).forEach((line, i) => txt(c, line, R1.RIGHT_X, 22 + i * 16, "#000", true));

    const days = Array.isArray(cal.days) ? cal.days : [], week = Array.isArray(day.week) ? day.week : [];
    const cw = Math.floor((W - 2) / 7);
    for (let i = 0; i < 7; i++) {
      const x = 1 + i * cw, on = i === cal.today, col = on ? ON : "#000";
      if (on) { c.fillStyle = FILL; c.fillRect(x, R1.WEEK_Y, cw - 1, R1.WEEK_H); }
      txt(c, WEEK_LETTERS[i], x + 2, R1.WEEK_Y + 1, col, true);
      const n = days[i] === undefined ? "" : String(days[i]).slice(0, 2).padStart(2, "0");
      txt(c, n, x + cw - 3 - n.length * 8, R1.WEEK_Y + 1, col, false);
      const k = Math.max(0, Math.min(3, Math.floor(Number(week[i]) || 0)));
      c.fillStyle = col;
      for (let j = 0; j < k; j++) c.fillRect(x + 11, R1.WEEK_Y + 4 + j * 4, 2, 2);
    }
    for (let x = 0; x < W; x += 16) tile(c, TILE.HATCH, x, R1.BAND_Y, "#000");
  }

  function daySection(c, y, cell, title) {
    tile(c, cell, 4, y, "#000");
    const x = txt(c, title, 26, y, "#000", true) + 6;
    c.fillStyle = "#000"; c.fillRect(x, y + 8, W - 4 - x, 1);
  }

  function rowY(sec, i, row) { return sec + (row || DAY.ROW) * (i + 1); }

  function emptyRow(c, y, s) { txt(c, s, 10, y, "#000", false); }

  // Inhalt einer Layout-Karte; Fokusziele und Treffer wie bei checklist (nur in Profilen mit Bedienung).
  // Rückgabe: Zahl der nicht gezeigten Einträge.
  // Spec 041: Abschluss am Abend = Phase abend und der Agent hat done oder postponed geliefert (wie cards.is_closing)
  function isClosing(day) {
    return !!day && day.phase === "abend" && ("done" in day || "postponed" in day);
  }

  // Spec 041: gezeigte Zeilen im Abschluss (wie cards.closing_rows): Termin höchstens 1, Erledigt und
  // Verschoben je 3, mit Termin je 2
  function closingRows(e, d, p) {
    const ne = Math.min(e, 1), cap = ne ? DAY.MIN - 1 : DAY.MIN;
    return [ne, Math.min(d, cap), Math.min(p, cap)];
  }

  // Spec 041: alte Ergebniskarte (day-summary) wie die Tageskarte im Abschluss zeichnen
  function legacyDay(card) {
    if (card.layout !== "day-summary") return card;
    const day = card.day && typeof card.day === "object" && !Array.isArray(card.day) ? card.day : {};
    return { ...card, layout: "day", day: { ...day, phase: "abend", done: day.done || [], postponed: day.postponed || [] } };
  }

  // Abschluss (Spec 041) in den Profilen 400×240 und R1: nächster Termin als eine Zeile ohne Kopf, ERLEDIGT,
  // VERSCHOBEN, Gerade dran; Abschnitte stapeln sich (auch im Profil mit fester Lage). Rückgabe: nicht gezeigte Einträge.
  function drawClosing(c, day, list, SEC1, ROW_X) {
    const events = list(day.events), done = list(day.done), later = list(day.postponed);
    const [ne, nd, np] = closingRows(events.length, done.length, later.length);
    const now = nowRows(day, prof, W - 8 - ROW_X), row = now.length || ne ? DAY.ROW_TIGHT : DAY.ROW;
    const hidden = events.length - ne + done.length - nd + later.length - np;
    let y = SEC1;
    events.slice(0, ne).forEach((e) => {
      c.fillStyle = FILL; c.fillRect(4, y, W - 8, row);   // wie der nächste Termin der Tageskarte
      tile(c, 4, 4, y, ON);
      const x = e.time ? txt(c, fit(e.time, 64, true), 26, y, ON, true) : 26;
      const tx = prof.compact ? x + 8 : Math.max(x + 12, 74);
      txt(c, fit(e.s, W - 8 - tx, false), tx, y, ON, false);
      y += row + DAY.GAP;
    });
    daySection(c, y, 2, "ERLEDIGT");
    if (!nd) emptyRow(c, rowY(y, 0, row), "Nichts erledigt");
    done.slice(0, nd).forEach((r, i) => {
      const ry = rowY(y, i, row);
      checkbox(c, "done", 6, ry, "#000");
      txt(c, fit(r.s, W - 4 - ROW_X, false), ROW_X, ry, "#000", false);
    });
    y += row + Math.max(nd, 1) * row + DAY.GAP;
    daySection(c, y, 4, "VERSCHOBEN");
    if (!np) emptyRow(c, rowY(y, 0, row), "Nichts verschoben");
    later.slice(0, np).forEach((r, i) => {
      const ry = rowY(y, i, row);
      checkbox(c, "open", 6, ry, "#000");
      const to = r.to ? fit(r.to, 64, true) : "";
      const tw = to ? textWidth(to, true) : 0;
      if (to) txt(c, to, W - 6 - tw, ry, "#000", true);
      txt(c, fit(r.s, W - 6 - ROW_X - (tw ? tw + 8 : 0), false), ROW_X, ry, "#000", false);
    });
    if (now.length) drawNow(c, y + row + Math.max(np, 1) * row + DAY.GAP, now, row, ROW_X);
    return hidden;
  }

  // Gerade dran (Spec 032): Lage, kein To-do, nicht fokussierbar
  function drawNow(c, SEC3, now, row, ROW_X) {
    if (!prof.nowInline) daySection(c, SEC3, TILE.NOW, "GERADE DRAN");
    now.forEach((r, i) => {
      const y = prof.nowInline ? SEC3 + i * row : rowY(SEC3, i, row);
      if (prof.nowInline && i === 0) tile(c, TILE.NOW, 4, y, "#000");   // Symbol, kein Aufzählungszeichen
      txt(c, fit(r.s, W - 8 - ROW_X, false), ROW_X, y, "#000", false);
    });
  }

  function drawLayout(c, card, view, pending, hits, focusables) {
    card = legacyDay(card);
    const day = card.day && typeof card.day === "object" ? card.day : {};
    const live = prof.interactive;
    const list = (a) => (Array.isArray(a) ? a.filter((r) => r && typeof r === "object" && !Array.isArray(r)) : []);
    const compact = !!prof.compact, SEC1 = compact ? R1.SEC1 : DAY.SEC1, ROW_X = compact ? R1.ROW_X : DAY.ROW_X;
    (compact ? r1Head : dayHead)(c, day);
    if (isClosing(day)) return drawClosing(c, day, list, SEC1, ROW_X);
    const top = list(day.events), bottom = list(day.todos);
    const now = nowRows(day, prof, W - 8 - ROW_X), row = now.length ? DAY.ROW_TIGHT : DAY.ROW;
    const [nx, ny] = dayRows(top.length, bottom.length);
    const SEC2 = nextSec(SEC1, nx, prof, row);
    const hidden = top.length - nx + bottom.length - ny;
    daySection(c, SEC1, 4, "TERMINE");
    const events = top.slice(0, nx);
    if (!events.length) emptyRow(c, rowY(SEC1, 0, row), "Keine Termine mehr");
    events.forEach((e, i) => {
      const y = rowY(SEC1, i, row), next = i === 0, col = next ? ON : "#000";
      if (next) { c.fillStyle = FILL; c.fillRect(4, now.length ? y : y - 1, W - 8, row); }
      const x = e.time ? txt(c, fit(e.time, 64, true), 10, y, col, true) : 10;
      const tx = compact ? x + 8 : Math.max(x + 12, 74);
      txt(c, fit(e.s, W - 8 - tx, false), tx, y, col, false);
    });
    daySection(c, SEC2, TILE.BOX_DONE, "TO-DO");
    const todos = bottom.slice(0, ny);
    if (!todos.length) emptyRow(c, rowY(SEC2, 0, row), "Nichts offen");
    todos.forEach((it, i) => {
      const y = rowY(SEC2, i, row), f = focusables.length;
      const p = live ? pending[it.id] : undefined;
      const done = p ? p === "check" : !!it.done;
      checkbox(c, done && !p ? "done" : p === "check" ? "pending" : "open", 6, y, "#000");
      if (p) icon(c, 4, W - 24, y, "#000"); // vorgemerkt: Uhr rechts
      const s = fit(it.s, W - 8 - ROW_X - (p ? 24 : 0), false);
      txt(c, s, ROW_X, y, "#000", false);
      if (done) { c.fillStyle = "#000"; c.fillRect(ROW_X, y + 8, textWidth(s, false), 1); }
      if (!live) return;
      focusables.push({ type: "item", item: it });
      // Fokus als Rahmen: Invertieren markiert schon den nächsten Termin
      if (view.focus === f) { c.strokeStyle = "#000"; roundRect(c, 2.5, y - 1.5, W - 5, row + 1, 3, false); }
      hits.push({ x: 2, y: y - 2, w: W - 4, h: row + 2, focus: f });
    });
    if (now.length) drawNow(c, nextSec(SEC2, ny, prof, row), now, row, ROW_X);
    return hidden;
  }

  // ---------- Profil picpak-400x300: eigenes Layout mit Rand und vier Farben (Spec 021) ----------
  // Spiegel von server/picpak.py (gleiche Maße, gleiche Themes, gleiche Reihenfolge der Zeichenschritte).
  // Gezeichnet wird nur in der Nutzfläche 368×268 ab (16,16); der Rand bleibt weiß.

  const BLACK = "#000", WHITE = "#fff", RED = "#f00", YELLOW = "#ff0";
  const PALETTE = { [BLACK]: [0, 0, 0], [WHITE]: [255, 255, 255], [RED]: [255, 0, 0], [YELLOW]: [255, 255, 0] };
  const PP_THEMES = {
    rot: { block: RED, today: RED, today_fg: WHITE, stamp: RED, hatch: RED, icon: RED,
      rule: BLACK, next: YELLOW, next_fg: BLACK, head: RED, accent: RED },
    gelb: { block: BLACK, today: YELLOW, today_fg: BLACK, stamp: RED, hatch: BLACK, icon: BLACK,
      rule: BLACK, next: YELLOW, next_fg: BLACK, head: BLACK, accent: BLACK },
  };
  const PP_DEFAULT_THEME = "rot";
  const PP_X0 = 16, PP_Y0 = 16, PP_X1 = 384, PP_Y1 = 284, PP_HEAD = 24;
  const PP = { BLOCK_W: 96, BLOCK_H: 60, WEEK_X: 132, WEEK_CW: 22, RIGHT_X: 292, RIGHT_W: 92,
    BAND_Y: 76, SEC1: 81, ROW: 18, ROW_TIGHT: 16, ROW_X: 44, GAP: 2, FOOT_Y: 264, FOOT_H: 20 };

  function themeOf(name) { return PP_THEMES[name] || PP_THEMES[PP_DEFAULT_THEME]; }
  function fill(c, x, y, w, h, color) { c.fillStyle = color; c.fillRect(x, y, w, h); }
  function clipTo(c, x, y, w, h) { c.save(); c.beginPath(); c.rect(x, y, w, h); c.clip(); }

  function ppHead(c, day, th) {
    const cal = day.cal && typeof day.cal === "object" ? day.cal : {};
    fill(c, PP_X0, PP_Y0, PP.BLOCK_W, PP.BLOCK_H, th.block);
    for (let k = 0; k < 4; k++) tile(c, TILE.SLANT + k, PP_X0 + PP.BLOCK_W, PP_Y0 + k * 16, th.block);
    const d = Number.isInteger(cal.d) ? String(cal.d).padStart(2, "0") : "";   // immer zweistellig
    bigNumber(c, d, PP_X0 + (d.length === 1 ? 18 : 6), PP_Y0 + 6, WHITE);
    fill(c, PP_X0 + 60, PP_Y0 + 8, 28, 20, WHITE);
    txt(c, cal.wd || "", PP_X0 + 66, PP_Y0 + 10, BLACK, true);
    txt(c, cal.mon || "", PP_X0 + 60, PP_Y0 + 34, WHITE, true);

    const days = Array.isArray(cal.days) ? cal.days : [], week = Array.isArray(day.week) ? day.week : [];
    const cw = PP.WEEK_CW, today = Number.isInteger(cal.today) ? cal.today : null;
    for (let i = 0; i < 7; i++) {
      const x = PP.WEEK_X + i * cw, on = today === i, col = on ? th.today_fg : BLACK;
      if (on) fill(c, x, PP_Y0 + 2, cw - 2, 52, th.today);
      txt(c, WEEK_LETTERS[i], x + Math.floor((cw - 2 - 8) / 2), PP_Y0 + 4, col, true);
      const n = i < days.length ? String(days[i]).slice(0, 2).padStart(2, "0") : "";
      txt(c, n, x + Math.round((cw - 2 - n.length * 8) / 2), PP_Y0 + 22, col, false);
      const k = Math.max(0, Math.min(3, Math.floor(Number(week[i]) || 0)));
      const x0 = x + Math.round((cw - 2 - (k * 6 - 2)) / 2);
      for (let j = 0; j < k; j++) fill(c, x0 + j * 6, PP_Y0 + 44, 4, 4, col);
      if (i < 6 && !on && (today === null || i + 1 !== today)) fill(c, x + cw - 1, PP_Y0 + 6, 1, 44, BLACK);
    }

    const rx = PP.RIGHT_X, rw = PP.RIGHT_W;
    if (day.daytype) {
      const stamp = fit(String(day.daytype).toUpperCase(), rw - 26, true);
      fill(c, rx, PP_Y0 + 2, textWidth(stamp, true) + 6, 18, th.stamp);
      txt(c, stamp, rx + 3, PP_Y0 + 3, WHITE, true);
    }
    tile(c, (typeof day.phase === "string" && TILE.PHASE[day.phase]) || TILE.PHASE.mittag, PP_X1 - 16, PP_Y0 + 3, th.icon);
    wrap(day.theme || "", rw, true, 2).forEach((line, i) => txt(c, line, rx, PP_Y0 + 22 + i * 16, BLACK, true));

    for (let x = PP_X0; x < PP_X1; x += 16) tile(c, TILE.HATCH, x, PP.BAND_Y, th.hatch);
  }

  function ppSection(c, y, cell, title, th) {
    tile(c, cell, PP_X0 + 4, y, th.icon);
    const x = txt(c, title, PP_X0 + 26, y, BLACK, true) + 6;
    fill(c, x, y + 8, PP_X1 - 4 - x, 1, th.rule);
  }

  function ppRowY(sec, i, row) { return sec + (row || PP.ROW) * (i + 1); }

  // Abschluss (Spec 041), Spiegel von picpak.draw_closing
  function ppClosing(c, day, th, list) {
    const events = list(day.events), done = list(day.done), later = list(day.postponed);
    const now = nowRows(day, prof, PP_X1 - 8 - PP.ROW_X);
    const [ne, nd, np] = closingRows(events.length, done.length, later.length);
    const hidden = events.length - ne + done.length - nd + later.length - np;
    const row = now.length || ne ? PP.ROW_TIGHT : PP.ROW;
    const rx = PP.ROW_X, hintX = PP_X0 + 10, boxX = PP_X0 + 6;
    let y = PP.SEC1;
    events.slice(0, ne).forEach((e) => {
      fill(c, PP_X0 + 4, y, PP_X1 - PP_X0 - 8, row, th.next);
      tile(c, 4, PP_X0 + 4, y, th.next_fg);
      const x = e.time ? txt(c, fit(e.time, 64, true), PP_X0 + 26, y, th.next_fg, true) : PP_X0 + 26;
      const tx = Math.max(x + 12, PP_X0 + 74);
      txt(c, fit(e.s, PP_X1 - 8 - tx, false), tx, y, th.next_fg, false);
      y += row + PP.GAP;
    });
    ppSection(c, y, 2, "ERLEDIGT", th);
    if (!nd) txt(c, "Nichts erledigt", hintX, ppRowY(y, 0, row), BLACK, false);
    done.slice(0, nd).forEach((r, i) => {
      const ry = ppRowY(y, i, row);
      checkbox(c, "done", boxX, ry, BLACK);
      txt(c, fit(r.s, PP_X1 - 4 - rx, false), rx, ry, BLACK, false);
    });
    y += row + Math.max(nd, 1) * row + PP.GAP;
    ppSection(c, y, 4, "VERSCHOBEN", th);
    if (!np) txt(c, "Nichts verschoben", hintX, ppRowY(y, 0, row), BLACK, false);
    later.slice(0, np).forEach((r, i) => {
      const ry = ppRowY(y, i, row);
      checkbox(c, "open", boxX, ry, BLACK);
      const to = r.to ? fit(r.to, 64, true) : "";
      const tw = to ? textWidth(to, true) : 0;
      if (to) txt(c, to, PP_X1 - 6 - tw, ry, BLACK, true);
      txt(c, fit(r.s, PP_X1 - 6 - rx - (tw ? tw + 8 : 0), false), rx, ry, BLACK, false);
    });
    if (now.length) ppNow(c, y + row + Math.max(np, 1) * row + PP.GAP, now, row, th);
    return hidden;
  }

  function ppNow(c, sec3, now, row, th) {   // Gerade dran (Spec 032)
    const rx = PP.ROW_X;
    ppSection(c, sec3, TILE.NOW, "GERADE DRAN", th);
    now.forEach((r, i) => {   // ein Satz über bis zu 2 Zeilen, ohne Aufzählungszeichen (Nachtrag 02.12.)
      const y = ppRowY(sec3, i, row);
      txt(c, fit(r.s, PP_X1 - 8 - rx, false), rx, y, BLACK, false);
    });
  }

  function ppLayout(c, card, th) {
    card = legacyDay(card);
    const day = card.day && typeof card.day === "object" && !Array.isArray(card.day) ? card.day : {};
    const list = (a) => (Array.isArray(a) ? a.filter((r) => r && typeof r === "object" && !Array.isArray(r)) : []);
    ppHead(c, day, th);
    if (isClosing(day)) return ppClosing(c, day, th, list);
    const top = list(day.events), bottom = list(day.todos);
    const now = nowRows(day, prof, PP_X1 - 8 - PP.ROW_X), row = now.length ? PP.ROW_TIGHT : PP.ROW;
    const [nx, ny] = dayRows(top.length, bottom.length);
    const sec1 = PP.SEC1, sec2 = sec1 + row + Math.max(nx, 1) * row + PP.GAP;
    const hidden = top.length - nx + bottom.length - ny;
    const rx = PP.ROW_X, hintX = PP_X0 + 10, boxX = PP_X0 + 6;
    ppSection(c, sec1, 4, "TERMINE", th);
    if (!nx) txt(c, "Keine Termine mehr", hintX, ppRowY(sec1, 0, row), BLACK, false);
    top.slice(0, nx).forEach((e, i) => {
      const y = ppRowY(sec1, i, row), col = i === 0 ? th.next_fg : BLACK;
      if (i === 0) fill(c, PP_X0 + 4, now.length ? y : y - 1, PP_X1 - PP_X0 - 8, row, th.next);
      const x = e.time ? txt(c, fit(e.time, 64, true), hintX, y, col, true) : hintX;
      const tx = Math.max(x + 12, PP_X0 + 74);
      txt(c, fit(e.s, PP_X1 - 8 - tx, false), tx, y, col, false);
    });
    ppSection(c, sec2, TILE.BOX_DONE, "TO-DO", th);
    if (!ny) txt(c, "Nichts offen", hintX, ppRowY(sec2, 0, row), BLACK, false);
    bottom.slice(0, ny).forEach((it, i) => {
      const y = ppRowY(sec2, i, row), done = !!it.done;
      checkbox(c, done ? "done" : "open", boxX, y, BLACK);
      const s = fit(it.s, PP_X1 - 8 - rx, false);
      txt(c, s, rx, y, BLACK, false);
      if (done) fill(c, rx, y + 8, textWidth(s, false), 1, BLACK);
    });
    if (now.length) ppNow(c, sec2 + row + Math.max(ny, 1) * row + PP.GAP, now, row, th);
    return hidden;
  }

  function ppFooter(c, info, th) {
    fill(c, PP_X0, PP.FOOT_Y, PP_X1 - PP_X0, PP.FOOT_H, WHITE);
    fill(c, PP_X0, PP.FOOT_Y, PP_X1 - PP_X0, 1, th.rule);
    clipTo(c, PP_X0, PP.FOOT_Y, PP_X1 - PP_X0, PP.FOOT_H);
    drawRich(c, info, PP_X0 + PAD, PP.FOOT_Y + 2, 1000, BLACK);
    c.restore();
  }

  function ppElements(c, card, th) {
    const top = PP_Y0 + PP_HEAD, left = PP_X0 + PAD, width = PP_X1 - PP_X0 - 2 * PAD;
    clipTo(c, PP_X0, top, PP_X1 - PP_X0, PP_Y1 - top);
    let y = top + 6;
    for (const e of card.elements || []) {
      if (!e || typeof e !== "object") continue;
      if (e.t === "text") {
        const n = drawRich(c, e.s || "", left, y, width, BLACK);
        y += Math.max(n * LINE, LINE) + 2;
      } else if (e.t === "list") {
        (e.items || []).slice(0, 6).forEach((it) => {
          fill(c, left + 2, y + 8, 4, 2, th.accent); fill(c, left + 3, y + 7, 2, 4, th.accent);
          drawRich(c, String(it), left + 12, y, width - 12, BLACK);
          y += 20;
        });
      } else if (e.t === "icon") {
        icon(c, e.tile, left, y, BLACK); y += 20;
      } else if (e.t === "bar") {
        const v = Math.max(0, Math.min(1, Number(e.value) || 0));
        if (e.label) { drawRich(c, e.label, left, y, width, BLACK); y += LINE; }
        c.strokeStyle = BLACK; c.strokeRect(left + 0.5, y + 0.5, width - 1, 9);
        fill(c, left + 2, y + 2, Math.floor((width - 4) * v), 6, th.accent);
        y += 16;
      } else if (e.t === "kv") {
        drawRich(c, String(e.k || ""), left, y, width / 2, BLACK);
        const val = String(e.val || "");
        plain(c, val, PP_X1 - PAD - textWidth(val, true), y + GLYPH_Y, BLACK, true);
        y += 20;
      } else if (e.t === "sep") {
        fill(c, left, y + 4, width, 1, th.rule); y += 10;
      } else if (e.t === "checklist") {
        (e.items || []).slice(0, 6).forEach((it) => {
          it = it && typeof it === "object" ? it : {};
          const done = !!it.done;
          checkbox(c, done ? "done" : "open", left, y + 2, BLACK);
          drawRich(c, it.s || "", left + 20, y + 2, width - 20, BLACK, { strike: done });
          y += 22;
        });
      }
    }
    c.restore();

    // Kopf: Fläche in Theme-Farbe, Icon auf weißem Rechteck mit abgeschnittenen Ecken, Titel fett weiß
    fill(c, PP_X0, PP_Y0, PP_X1 - PP_X0, PP_HEAD, th.head);
    clipTo(c, PP_X0 + 28, PP_Y0, PP_X1 - PAD - PP_X0 - 28, PP_HEAD);
    drawRich(c, `*${card.title || ""}*`, PP_X0 + 28, PP_Y0 + 4, 1000, WHITE);
    c.restore();
    fill(c, PP_X0 + 6, PP_Y0 + 3, 16, 18, WHITE);
    fill(c, PP_X0 + 5, PP_Y0 + 4, 18, 16, WHITE);
    icon(c, (typeof card.kind === "string" && KIND_TILE[card.kind]) || 1, PP_X0 + 6, PP_Y0 + 4, BLACK);
  }

  function drawPicpak(c, card, theme) {
    const th = themeOf(theme);
    if (!card || typeof card !== "object") {
      centered(c, "Keine Karte", 142, true);
    } else if (LAYOUTS.has(card.layout)) {
      const hidden = ppLayout(c, card, th);
      const day = card.day && typeof card.day === "object" ? card.day : {};
      const n = (Number.isInteger(day.more) && day.more > 0 ? day.more : 0) + hidden;
      ppFooter(c, n > 0 ? `+${n} weitere` : "", th);
    } else {
      ppElements(c, card, th);
    }
  }

  // Jedes Pixel auf die nächste der vier Ankerfarben (Sicherung gegen Glättung)
  function quantize(c) {
    const img = c.getImageData(0, 0, W, H), d = img.data, pal = Object.values(PALETTE);
    for (let i = 0; i < d.length; i += 4) {
      let best = pal[0], bd = Infinity;
      for (const p of pal) {
        const dd = (d[i] - p[0]) ** 2 + (d[i + 1] - p[1]) ** 2 + (d[i + 2] - p[2]) ** 2;
        if (dd < bd) { bd = dd; best = p; }
      }
      d[i] = best[0]; d[i + 1] = best[1]; d[i + 2] = best[2]; d[i + 3] = 255;
    }
    c.putImageData(img, 0, 0);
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
      if (!ch || typeof ch !== "object") continue;
      // Spec 052: Auswahl mit action close („Okay“) schließt nur das Fenster, wie „Zurück“
      out.push({ type: ch.action === "close" ? "close" : "choice", choice: ch, label: String(ch.label || ch.value || "") });
    }
    return out;
  }

  // Geometrie des Overlays für n Einträge
  function overlayBox(n) {
    const h = OV.TOP + 2 + n * OV.ROW + 2;
    const wide = W >= OV.X * 2 + OV.W;
    return { x: wide ? OV.X : PAD, y: H - FOOTER - OV.GAP - h, w: wide ? OV.W : W - 2 * PAD, h };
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
      if (focused) { c.fillStyle = FILL; roundRect(c, b.x + 4, y, b.w - 8, 20, 4, true); }
      c.save();
      c.beginPath(); c.rect(b.x + 4, y, b.w - 8, 20); c.clip();
      drawRich(c, a.label, b.x + 10, y + 1, 1000, focused ? ON : "#000");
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
  // nav: {index,total,info}; profile: Name des Kartenprofils (Standard playdate-400x240);
  // theme: Farbvariante im Profil picpak (rot, gelb; sonst rot).
  // Rückgabe: {hits:[{x,y,w,h,focus|action}], focusables, actions, contentHeight}
  function draw(canvas, card, view, nav, profile, theme) {
    prof = profileOf(profile);
    FILL = prof.fill || "#000"; ON = prof.on || "#fff";
    H = prof.H;
    W = prof.W;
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
    } else if (prof.name === "picpak-400x300") {
      drawPicpak(c, card, theme);
      c.restore();
      quantize(c);
      return { hits, focusables, actions, contentHeight };
    } else if (!card) {
      const idle = prof.idle || IDLE, mid = Math.round(H / 2);
      centered(c, idle[0], mid - 24, true);
      centered(c, idle[1], mid - 4, false);
      centered(c, nav.info || "", mid + 20, false);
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
            if (focused) { c.fillStyle = FILL; roundRect(c, PAD - 2, y, W - 2 * PAD + 4, 20, 4, true); }
            const fg = focused ? ON : "#000";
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
      c.fillStyle = FILL;
      c.fillRect(0, 0, W, HEADER);
      const pos = prof.interactive ? `${nav.index}/${nav.total}` : "";
      const pw = pos ? textWidth(pos, false) + 6 : 0;
      c.save();
      c.beginPath(); c.rect(28, 0, W - 28 - PAD - pw, HEADER); c.clip();
      drawRich(c, `*${card.title || ""}*`, 28, 4, 1000, ON);
      c.restore();
      if (pos) plain(c, pos, W - PAD - pw + 6, 4 + GLYPH_Y, ON, false);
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
    if (prof.back && actions.length && !actions.some((a) => a.type === "close")) {
      actions.push({ type: "back", label: "Zurück" });   // ohne Zurück-Taste; „Okay“ ersetzt es (Spec 052)
    }
    const open = view.actions && actions.length;
    if (open) {
      hits.length = 0; // Overlay ist modal: nur seine Einträge sind anklickbar
      overlay(c, actions, view.actions.focus || 0, hits);
    }

    // Fußzeile: links Status, rechts Hinweis auf die Aktionen
    c.fillStyle = "#fff"; c.fillRect(0, H - FOOTER, W, FOOTER);
    c.fillStyle = "#000"; c.fillRect(0, H - FOOTER, W, 1);
    const hint = open ? prof.open || HINT_OPEN : actions.length ? prof.hint || HINT : "";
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
    // Ohne Flächenfarbe 1 Bit; mit (R1) die nächste von Schwarz, Weiß und Flächenfarbe
    const pal = [[0, 0, 0], [255, 255, 255]];
    if (prof.fill) pal.push([1, 3, 5].map((k) => parseInt(prof.fill.slice(k, k + 2), 16)));
    for (let i = 0; i < d.length; i += 4) {
      let best = pal[0], bd = Infinity;
      if (pal.length === 2) best = d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114 < 140 ? pal[0] : pal[1];
      else for (const p of pal) {
        const e = (d[i] - p[0]) ** 2 + (d[i + 1] - p[1]) ** 2 + (d[i + 2] - p[2]) ** 2;
        if (e < bd) { bd = e; best = p; }
      }
      d[i] = best[0]; d[i + 1] = best[1]; d[i + 2] = best[2];
      d[i + 3] = 255;
    }
    c.putImageData(img, 0, 0);
  }

  // Größe eines Profils, z. B. für den Framebuffer der Web-UI
  function size(profile) { const p = profileOf(profile); return { name: p.name, W: p.W, H: p.H, interactive: p.interactive }; }

  // Farbvarianten des Profils picpak (Spec 021): Name gültig oder Standard
  function themeName(name) { return PP_THEMES[name] ? name : PP_DEFAULT_THEME; }

  return {
    draw, load, icon, checkbox, parseFnt, fitScale, actionsFor, overlayBox, dayRows, closingRows, isClosing, size, themeName,
    nowSentence,
    ready: () => !!assets,
    THEMES: Object.keys(PP_THEMES),
    TILE, W: DEFAULT.W, H: DEFAULT.H, HEADER, FOOTER, LINE, CONTENT: DEFAULT.H - HEADER - FOOTER,
  };
})();
