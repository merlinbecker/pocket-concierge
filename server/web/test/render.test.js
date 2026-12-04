// Tests für den Referenz-Renderer (server/web/render.js) ohne Browser (Spec 012).
// Eine kleine Canvas-Nachbildung zeichnet nichts, zählt aber Aufrufe; Schrift und Tiles kommen
// als echte Dateien aus assets/ (Breiten aus der .fnt, Maße aus dem PNG-Kopf, Pixel leer).
// Start: node --test server/web/test/render.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "..", "..", "..");

function fakeContext(log) {
  const noop = () => {};
  return {
    fillStyle: "#000", strokeStyle: "#000", lineWidth: 1, font: "", textAlign: "", textBaseline: "",
    imageSmoothingEnabled: true,
    save: noop, restore: noop, beginPath: noop, closePath: noop, moveTo: noop, arcTo: noop, clip: noop,
    rect: noop, fill: noop, stroke: noop, strokeRect: noop, fillText: noop, putImageData: noop,
    fillRect(x, y, w, h) { log.push(["fillRect", x, y, w, h]); },
    drawImage(...a) { log.push(["drawImage", ...a.slice(1)]); },   // sx, sy, w, h, dx, dy, w, h
    getImageData(x, y, w, h) { return { data: new Uint8ClampedArray(w * h * 4) }; },
    createImageData(w, h) { return { data: new Uint8ClampedArray(w * h * 4) }; },
  };
}

function fakeCanvas(log) {
  const ctx = fakeContext(log);
  return { width: 300, height: 150, getContext: () => ctx };
}

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { width: b.readUInt32BE(16), height: b.readUInt32BE(20) };
}

async function loadRender() {
  const log = [];
  const sandbox = {
    console,
    document: { createElement: () => fakeCanvas([]) },
    fetch: async (url) => {
      const file = path.join(ROOT, "assets", String(url).replace(/^gfx\//, ""));
      if (!fs.existsSync(file)) return { ok: false, status: 404 };
      return {
        ok: true, status: 200,
        text: async () => fs.readFileSync(file, "utf8"),
        blob: async () => ({ file }),
      };
    },
    createImageBitmap: async (blob) => pngSize(blob.file),
  };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "render.js"), "utf8"), sandbox);
  const Render = vm.runInContext("Render", sandbox);
  await Render.load();
  return { Render, log };
}

// Arrays aus dem vm-Kontext haben einen anderen Prototyp; für deepEqual in dieses Realm kopieren
const local = (x) => JSON.parse(JSON.stringify(x));

const nav = { index: 1, total: 1, info: "bereit" };
const todo = {
  id: 7, v: 1, title: "Heute", kind: "result",
  elements: [{ t: "checklist", items: [{ id: "t1", s: "Spülmaschine", done: false }, { id: "t2", s: "Müll", done: true }] }],
  choices: [{ label: "Später", value: "later" }, { label: "Mehr", value: "more" }],
};
const question = {
  id: 8, v: 1, title: "Frage", kind: "question",
  elements: [{ t: "text", s: "Deployen?" }],
  choices: [{ label: "Ja", value: "yes" }, { label: "Nein", value: "no" }],
};

test("Assets laden", async () => {
  const { Render } = await loadRender();
  assert.equal(Render.ready(), true);
});

test("choices erscheinen nicht im Inhalt", async () => {
  const { Render } = await loadRender();
  const out = Render.draw(fakeCanvas([]), question, { scroll: 0, focus: 0, actions: null }, nav);
  assert.equal(out.focusables.length, 0);
  assert.equal(out.hits.length, 0);
  assert.ok(out.contentHeight < 40, `Inhalt nur eine Textzeile, war ${out.contentHeight}`);
  assert.deepEqual(local(out.actions.map((a) => a.type)), ["choice", "choice"]);
  assert.deepEqual(local(out.actions.map((a) => a.label)), ["Ja", "Nein"]);
});

test("Checkliste: Abhaken zuerst, dann choices", async () => {
  const { Render } = await loadRender();
  const c = fakeCanvas([]);
  let out = Render.draw(c, todo, { scroll: 0, focus: 0, actions: null }, nav);
  assert.equal(out.actions.length, 3);
  assert.equal(out.actions[0].type, "item");
  assert.equal(out.actions[0].action, "check");
  assert.match(out.actions[0].label, /Abhaken: Spülmaschine/);
  out = Render.draw(c, todo, { scroll: 0, focus: 1, actions: null }, nav);
  assert.equal(out.actions[0].action, "uncheck");
  assert.match(out.actions[0].label, /^Wieder offen/);
  out = Render.draw(c, todo, { scroll: 0, focus: 0, actions: null, pending: { t1: "check" } }, nav);
  assert.equal(out.actions[0].action, "uncheck", "vorgemerkt gilt als erledigt");
  assert.equal(out.hits.filter((h) => h.focus !== undefined).length, 2);
});

test("Overlay: modal, Treffer innerhalb der Karte und über der Fußzeile", async () => {
  const { Render } = await loadRender();
  const out = Render.draw(fakeCanvas([]), todo, { scroll: 0, focus: 0, actions: { focus: 1 } }, nav);
  assert.equal(out.hits.length, 3);
  out.hits.forEach((h, i) => {
    assert.equal(h.action, i);
    assert.equal(h.focus, undefined);
    assert.ok(h.x >= 0 && h.x + h.w <= Render.W);
    assert.ok(h.y >= Render.HEADER && h.y + h.h <= Render.H - Render.FOOTER, `Zeile ${i} y=${h.y}`);
  });
  // fünf Einträge (Abhaken + vier choices) passen in den Inhaltsbereich
  const b = Render.overlayBox(5);
  assert.ok(b.y >= Render.HEADER && b.y + b.h <= Render.H - Render.FOOTER);
});

test("Karte ohne Aktionen: kein Overlay, keine Treffer", async () => {
  const { Render } = await loadRender();
  const status = { id: 9, v: 1, title: "Läuft", kind: "status", elements: [{ t: "text", s: "Arbeite daran" }] };
  const out = Render.draw(fakeCanvas([]), status, { scroll: 0, focus: 0, actions: { focus: 0 } }, nav);
  assert.equal(out.actions.length, 0);
  assert.equal(out.hits.length, 0);
});

test("Kaputte choices brechen nichts", async () => {
  const { Render } = await loadRender();
  const bad = { id: 10, v: 1, title: "x", elements: [], choices: [null, 3, { value: "v" }] };
  const out = Render.draw(fakeCanvas([]), bad, { scroll: 0, focus: 0, actions: { focus: 0 } }, nav);
  assert.deepEqual(local(out.actions.map((a) => a.label)), ["v"]);
});

test("fitScale: ganzzahlig, wenn höchstens 15 % kleiner, sonst stufenlos", async () => {
  const { Render } = await loadRender();
  assert.equal(Render.fitScale(920, 552, 1), 2);          // 2,3 → 2 (13 % kleiner)
  assert.equal(Render.fitScale(760, 456, 1), 1.9);        // 1,9 → 1 wäre 47 % kleiner
  assert.ok(Math.abs(Render.fitScale(374, 1000, 3) - 2.805) < 1e-9); // Handy hoch, dpr 3
  assert.equal(Render.fitScale(1000, 352, 3), 4);         // Handy quer: 4,4 → 4
  assert.equal(Render.fitScale(800, 480, 2), 4);          // exakt
  assert.equal(Render.fitScale(200, 120, 1), 0.5);        // kleiner als 400×240
  assert.equal(Render.fitScale(0, 100, 1), 0);
  for (let w = 100; w <= 3000; w += 37) {
    const k = Render.fitScale(w, w * 0.6, 1);
    const max = (w / 400);
    assert.ok(k <= max + 1e-9 && k >= max * 0.85 - 1e-9, `w=${w} k=${k}`);
  }
});

// ---------- Tageskarte und Ergebniskarte (Spec 013) ----------

const day = {
  id: 20, v: 1, layout: "day", title: "Heute", kind: "status", key: "heute-2026-12-02",
  day: {
    date: "2026-12-02", phase: "mittag", daytype: "arbeit", theme: "Umzug gut planen",
    week: [0, 2, 1, 0, 3, 0, 0],
    events: [{ time: "09:30", s: "Team-Runde" }, { time: "13:00", s: "Mittagessen" },
      { time: "Fr 18:00", s: "Ein sehr langer Termintext, der nicht in die Zeile passt" }],
    todos: [{ id: "t1", s: "Kartons besorgen", done: false }, { id: "t2", s: "Zählerstand ablesen", done: true },
      { id: "t3", s: "Nachsendeauftrag stellen", done: false }],
    more: 4,
    cal: { d: 2, wd: "MI", mon: "DEZ", days: [30, 1, 2, 3, 4, 5, 6], today: 2 },
  },
  elements: [{ t: "text", s: "Rückfall für ältere Clients" }],
};

// Zelle (1-basiert) aus den Quellkoordinaten eines drawImage auf das Tileset (8 Spalten à 16 px)
const cellAt = (sx, sy) => (sy / 16) * 8 + sx / 16 + 1;

function tileDraws(log) {
  // Tileset ist 128 breit; Schriften haben 8×16-Zellen und w = Glyphbreite ≤ 8
  return log.filter((l) => l[0] === "drawImage" && l[3] === 16 && l[4] === 16)
    .map(([, sx, sy, , , dx, dy]) => ({ cell: cellAt(sx, sy), dx, dy }));
}

test("Zellnummern im Renderer passen zu std.json", async () => {
  const { Render } = await loadRender();
  const meta = JSON.parse(fs.readFileSync(path.join(ROOT, "assets", "tilemap", "std.json"), "utf8"));
  const cell = Object.fromEntries(meta.tiles.map((t) => [t.name, t.cell]));
  const T = Render.TILE;
  assert.equal(T.PHASE.morgen, cell["phase-morning"]);
  assert.equal(T.PHASE.mittag, cell["phase-noon"]);
  assert.equal(T.PHASE.abend, cell["phase-evening"]);
  assert.equal(T.PHASE.nacht, cell["phase-night"]);
  assert.equal(T.HATCH, cell.hatch);
  assert.equal(T.SLANT, cell["slant-1"]);
  assert.equal(T.BOX_OPEN, cell["box-open"]);
  assert.equal(T.NOW, cell.now);
  const m = Object.fromEntries(meta.meta.map((x) => [x.name, x.cells]));
  for (let d = 0; d < 10; d++) {
    const n = T.DIGIT(d);
    assert.deepEqual(m[`digit-${d}`], [[n, n + 1], [n + 8, n + 9], [n + 16, n + 17]], `Ziffer ${d}`);
  }
});

test("Tageskarte: festes Layout mit Kopf, Ziffern, Schraffur und Phase", async () => {
  const { Render } = await loadRender();
  const log = [];
  const out = Render.draw(fakeCanvas(log), day, { scroll: 0, focus: 0, actions: null }, nav);
  const tiles = tileDraws(log);
  const at = (cell) => tiles.filter((t) => t.cell === cell);
  // einstellige Tageszahl „2“ zentriert bei (18, 6): Meta-Tile 2×3
  const two = Render.TILE.DIGIT(2);
  // Nachtrag 01.12.: immer zweistellig, „2“ → „02“
  assert.deepEqual(local(at(Render.TILE.DIGIT(0))), [{ cell: Render.TILE.DIGIT(0), dx: 6, dy: 6 }]);
  assert.deepEqual(local(at(two)), [{ cell: two, dx: 30, dy: 6 }]);
  assert.deepEqual(local(at(two + 17)), [{ cell: two + 17, dx: 46, dy: 38 }]);
  assert.equal(at(Render.TILE.HATCH).length, 25, "Schraffur über die ganze Breite");
  assert.ok(at(Render.TILE.HATCH).every((t) => t.dy === 60));
  assert.deepEqual(local(at(Render.TILE.PHASE.mittag)), [{ cell: 15, dx: 382, dy: 3 }]);
  for (let k = 0; k < 4; k++) assert.deepEqual(local(at(Render.TILE.SLANT + k).map((t) => [t.dx, t.dy])), [[96, k * 16]]);
  // keine Kopfzeile der generischen Karte: kein Kind-Icon bei (6, 4)
  assert.equal(tiles.filter((t) => t.dx === 6 && t.dy === 4).length, 0);
  // heute (Mittwoch) schwarz hinterlegt, erster Termin invertiert
  assert.ok(log.some((l) => l[0] === "fillRect" && l[1] === 116 + 2 * 24 && l[2] === 2 && l[3] === 22 && l[4] === 52));
  assert.ok(log.some((l) => l[0] === "fillRect" && l[1] === 4 && l[2] === 83 && l[3] === 392 && l[4] === 18));
  // Punkte: Di 2, Mi 1, Fr 3 → 6 Punkte 4×4
  assert.equal(log.filter((l) => l[0] === "fillRect" && l[2] === 44 && l[3] === 4 && l[4] === 4).length, 6);
  // alles innerhalb der Karte
  for (const l of log.filter((x) => x[0] === "drawImage")) {
    assert.ok(l[5] >= 0 && l[5] + l[7] <= Render.W && l[6] >= 0 && l[6] + l[8] <= Render.H, `drawImage ${l}`);
  }
  assert.equal(out.contentHeight, 0, "Tageskarte scrollt nicht");
});

test("Tageskarte: To-dos fokussierbar und abhakbar, Treffer innerhalb der Karte", async () => {
  const { Render } = await loadRender();
  let out = Render.draw(fakeCanvas([]), day, { scroll: 0, focus: 0, actions: null }, nav);
  assert.equal(out.focusables.length, 3);
  assert.deepEqual(local(out.actions.map((a) => a.type)), ["item"]);
  assert.match(out.actions[0].label, /Abhaken: Kartons besorgen/);
  const hits = out.hits.filter((h) => h.focus !== undefined);
  assert.equal(hits.length, 3);
  hits.forEach((h) => assert.ok(h.x >= 0 && h.x + h.w <= Render.W && h.y >= 64 && h.y + h.h <= Render.H - Render.FOOTER));
  out = Render.draw(fakeCanvas([]), day, { scroll: 0, focus: 1, actions: null }, nav);
  assert.equal(out.actions[0].action, "uncheck");
  out = Render.draw(fakeCanvas([]), day, { scroll: 0, focus: 0, actions: null, pending: { t1: "check" } }, nav);
  assert.equal(out.actions[0].action, "uncheck", "vorgemerkt gilt als erledigt");
  const log = [];
  Render.draw(fakeCanvas(log), day, { scroll: 0, focus: 0, actions: null, pending: { t1: "check" } }, nav);
  assert.ok(tileDraws(log).some((t) => t.cell === Render.TILE.BOX_PENDING), "vorgemerkt");
  // Overlay wie bei Spec 012
  out = Render.draw(fakeCanvas([]), day, { scroll: 0, focus: 0, actions: { focus: 0 } }, nav);
  assert.ok(out.hits.length === 1 && out.hits[0].action === 0);
});

test("Ergebniskarte: Erledigt und Verschoben, keine Fokusziele", async () => {
  const { Render } = await loadRender();
  const summary = {
    id: 21, v: 1, layout: "day-summary", title: "Abend", kind: "status",
    day: { ...day.day, phase: "abend", events: undefined, todos: undefined,
      done: [{ s: "Kartons besorgen" }, { s: "Zählerstand ablesen" }], postponed: [{ s: "Keller", to: "Do" }], more: 0 },
    choices: [{ label: "Abheften", value: "archive" }],
  };
  const log = [];
  const out = Render.draw(fakeCanvas(log), summary, { scroll: 0, focus: 0, actions: null }, nav);
  assert.equal(out.focusables.length, 0);
  assert.deepEqual(local(out.actions.map((a) => a.label)), ["Abheften"]);
  const tiles = tileDraws(log);
  assert.equal(tiles.filter((t) => t.cell === Render.TILE.BOX_DONE).length, 2);
  assert.equal(tiles.filter((t) => t.cell === Render.TILE.BOX_OPEN).length, 1);
  assert.ok(tiles.some((t) => t.cell === Render.TILE.PHASE.abend));
});

test("Layout-Karte ohne Daten oder Kalender zeichnet ohne Absturz", async () => {
  const { Render } = await loadRender();
  for (const card of [{ id: 1, v: 1, layout: "day" }, { id: 2, v: 1, layout: "day-summary", day: "x" },
    { id: 3, v: 1, layout: "day", day: { events: [null, 3, { s: "ok" }], todos: "x", week: "x", cal: { d: "x" } } }]) {
    const out = Render.draw(fakeCanvas([]), card, { scroll: 0, focus: 0, actions: null }, nav);
    assert.equal(out.contentHeight, 0);
  }
  // unbekanntes Layout: generische Karte mit Elementen
  const out = Render.draw(fakeCanvas([]), { id: 4, v: 1, layout: "woche", title: "x", elements: [{ t: "text", s: "a" }] },
    { scroll: 0, focus: 0, actions: null }, nav);
  assert.ok(out.contentHeight > 0);
});

// ---------- Profil picpak-400x300 und Parität mit dem Server-Renderer (Spec 014, Farben Spec 021) ----------
// Eine Canvas-Nachbildung mit echtem Pixelpuffer (nur, was das Profil braucht: ganzzahlige Rechtecke,
// 1-px-Rahmen, Bildkopien mit Ausschnitt, Clip-Rechteck). Bögen zeichnet sie nicht; würde das Profil
// sie nutzen, fehlten Pixel und der Vergleich mit den Referenzbildern schlüge fehl.

const zlib = require("node:zlib");
const FIXTURES = path.join(ROOT, "server", "tests", "fixtures", "picpak");

// PNG lesen: Graustufen (Farbtyp 0, Assets mit tRNS) oder Palette (Farbtyp 3, Referenzbilder), Bittiefe 1–8,
// ohne Interlace → {width, height, data: RGBA}
function decodePng(file) {
  const b = fs.readFileSync(file);
  let pos = 8, ihdr = null, trns = null, plte = null;
  const idat = [];
  while (pos < b.length) {
    const len = b.readUInt32BE(pos), type = b.toString("latin1", pos + 4, pos + 8);
    const body = b.subarray(pos + 8, pos + 8 + len);
    if (type === "IHDR") ihdr = { w: body.readUInt32BE(0), h: body.readUInt32BE(4), depth: body[8], color: body[9], il: body[12] };
    else if (type === "tRNS") trns = body;
    else if (type === "PLTE") plte = body;
    else if (type === "IDAT") idat.push(body);
    pos += 12 + len;
  }
  assert.ok(ihdr && [0, 3].includes(ihdr.color) && ihdr.depth <= 8 && ihdr.il === 0, `${file}: nur Graustufen oder Palette`);
  const d = ihdr.depth, max = (1 << d) - 1;
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = Math.ceil((ihdr.w * d) / 8);
  const rows = [];
  let prev = Buffer.alloc(stride);
  for (let y = 0; y < ihdr.h; y++) {
    const f = raw[y * (stride + 1)], line = Buffer.from(raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1)));
    for (let i = 0; i < stride; i++) {
      const a = i ? line[i - 1] : 0, up = prev[i], c = i ? prev[i - 1] : 0;
      if (f === 1) line[i] = (line[i] + a) & 255;
      else if (f === 2) line[i] = (line[i] + up) & 255;
      else if (f === 3) line[i] = (line[i] + ((a + up) >> 1)) & 255;
      else if (f === 4) {
        const p = a + up - c, pa = Math.abs(p - a), pb = Math.abs(p - up), pc = Math.abs(p - c);
        line[i] = (line[i] + (pa <= pb && pa <= pc ? a : pb <= pc ? up : c)) & 255;
      }
    }
    rows.push(line);
    prev = line;
  }
  const data = new Uint8ClampedArray(ihdr.w * ihdr.h * 4);
  for (let y = 0; y < ihdr.h; y++) {
    for (let x = 0; x < ihdr.w; x++) {
      const bit = x * d, v = (rows[y][bit >> 3] >> (8 - d - (bit & 7))) & max, i = (y * ihdr.w + x) * 4;
      if (ihdr.color === 3) {
        data[i] = plte[v * 3]; data[i + 1] = plte[v * 3 + 1]; data[i + 2] = plte[v * 3 + 2];
        data[i + 3] = trns && v < trns.length ? trns[v] : 255;
      } else {
        data[i] = data[i + 1] = data[i + 2] = Math.round((v * 255) / max);
        data[i + 3] = trns !== null && v === trns.readUInt16BE(0) ? 0 : 255;
      }
    }
  }
  return { width: ihdr.w, height: ihdr.h, data };
}

function rasterCanvas() {
  const cv = { width: 300, height: 150, buf: null };
  const pixels = () => {
    if (!cv.buf || cv.buf.w !== cv.width || cv.buf.h !== cv.height) {
      cv.buf = { w: cv.width, h: cv.height, data: new Uint8ClampedArray(cv.width * cv.height * 4) };
    }
    return cv.buf;
  };
  const COLORS = { "#000": [0, 0, 0], "#fff": [255, 255, 255], "#f00": [255, 0, 0], "#ff0": [255, 255, 0] };
  const rgb = (style) => COLORS[style] || COLORS["#000"];
  const ctx = {
    fillStyle: "#000", strokeStyle: "#000", lineWidth: 1, font: "", textAlign: "", textBaseline: "",
    imageSmoothingEnabled: true, stack: [], clipBox: null, path: null,
    save() { this.stack.push({ fillStyle: this.fillStyle, strokeStyle: this.strokeStyle, clipBox: this.clipBox }); },
    restore() { Object.assign(this, this.stack.pop()); },
    beginPath() { this.path = null; },
    rect(x, y, w, h) { this.path = [x, y, x + w, y + h]; },
    clip() {
      const p = this.path, c = this.clipBox || [0, 0, cv.width, cv.height];
      this.clipBox = [Math.max(c[0], p[0]), Math.max(c[1], p[1]), Math.min(c[2], p[2]), Math.min(c[3], p[3])];
    },
    closePath() {}, moveTo() {}, arcTo() {}, fill() {}, stroke() {}, fillText() {},
    put(x, y, v, a) {
      const b = pixels(), c = this.clipBox || [0, 0, b.w, b.h];
      if (x < Math.max(0, c[0]) || y < Math.max(0, c[1]) || x >= Math.min(b.w, c[2]) || y >= Math.min(b.h, c[3])) return;
      const i = (y * b.w + x) * 4;
      b.data[i] = v[0]; b.data[i + 1] = v[1]; b.data[i + 2] = v[2]; b.data[i + 3] = a === undefined ? 255 : a;
    },
    fillRect(x, y, w, h) {
      const v = rgb(this.fillStyle);
      for (let yy = Math.round(y); yy < Math.round(y + h); yy++) for (let xx = Math.round(x); xx < Math.round(x + w); xx++) this.put(xx, yy, v);
    },
    strokeRect(x, y, w, h) {
      const x0 = Math.floor(x), y0 = Math.floor(y), x1 = Math.floor(x + w), y1 = Math.floor(y + h), v = rgb(this.strokeStyle);
      for (let xx = x0; xx <= x1; xx++) { this.put(xx, y0, v); this.put(xx, y1, v); }
      for (let yy = y0; yy <= y1; yy++) { this.put(x0, yy, v); this.put(x1, yy, v); }
    },
    drawImage(src, ...a) {
      const s = src.buf ? { w: src.buf.w, data: src.buf.data } : { w: src.width, data: src.data };
      const [sx, sy, sw, sh, dx, dy] = a.length === 2 ? [0, 0, src.width, src.height, a[0], a[1]] : a;
      for (let y = 0; y < sh; y++) {
        for (let x = 0; x < sw; x++) {
          const i = ((sy + y) * s.w + sx + x) * 4;
          if (s.data[i + 3] > 0) this.put(dx + x, dy + y, [s.data[i], s.data[i + 1], s.data[i + 2]]);
        }
      }
    },
    createImageData(w, h) { return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }; },
    getImageData(x, y, w, h) {
      const b = pixels(), data = new Uint8ClampedArray(w * h * 4);
      for (let yy = 0; yy < h; yy++) data.set(b.data.subarray(((y + yy) * b.w + x) * 4, ((y + yy) * b.w + x + w) * 4), yy * w * 4);
      return { width: w, height: h, data };
    },
    putImageData(img, x, y) {
      const b = pixels();
      for (let yy = 0; yy < img.height; yy++) b.data.set(img.data.subarray(yy * img.width * 4, (yy + 1) * img.width * 4), ((y + yy) * b.w + x) * 4);
    },
  };
  cv.getContext = () => ctx;
  return cv;
}

async function loadRenderRaster() {
  const sandbox = {
    console,
    document: { createElement: () => rasterCanvas() },
    fetch: async (url) => {
      const file = path.join(ROOT, "assets", String(url).replace(/^gfx\//, ""));
      if (!fs.existsSync(file)) return { ok: false, status: 404 };
      return { ok: true, status: 200, text: async () => fs.readFileSync(file, "utf8"), blob: async () => ({ file }) };
    },
    createImageBitmap: async (blob) => decodePng(blob.file),
  };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "render.js"), "utf8"), sandbox);
  const Render = vm.runInContext("Render", sandbox);
  await Render.load();
  return Render;
}

function renderPicpak(Render, card, theme) {
  const cv = rasterCanvas();
  const size = Render.size("picpak");
  cv.width = size.W; cv.height = size.H;
  const out = Render.draw(cv, card, { scroll: 0, focus: 0, actions: { focus: 0 } }, { index: 1, total: 3, info: "bereit" }, "picpak", theme);
  return { out, img: cv.getContext("2d").getImageData(0, 0, size.W, size.H) };
}

test("picpak: Profilgröße, keine Aktionen, kein Fokus, keine Treffer", async () => {
  const { Render } = await loadRender();
  assert.deepEqual(local(Render.size("picpak")), { name: "picpak-400x300", W: 400, H: 300, interactive: false });
  assert.deepEqual(local(Render.size("unbekannt")), { name: "playdate-400x240", W: 400, H: 240, interactive: true });
  assert.equal(Render.fitScale(800, 600, 1, "picpak"), 2);
  for (const card of [day, todo, question]) {
    const out = Render.draw(fakeCanvas([]), card, { scroll: 0, focus: 0, actions: { focus: 0 } }, nav, "picpak");
    assert.equal(out.actions.length, 0);
    assert.equal(out.hits.length, 0);
    assert.equal(out.focusables.length, 0);
  }
  // danach zeichnet das Standardprofil wieder wie vorher
  assert.equal(Render.draw(fakeCanvas([]), day, { scroll: 0, focus: 0, actions: null }, nav).focusables.length, 3);
});

test("Zeilenregel der Layout-Karten: fest 3 + 3 (Spec 032)", async () => {
  const { Render } = await loadRender();
  const rows = (a, b) => local(Render.dayRows(a, b));
  assert.deepEqual(rows(5, 6), [3, 3]);
  assert.deepEqual(rows(1, 8), [1, 3]);
  assert.deepEqual(rows(0, 6), [0, 3]);
  assert.deepEqual(rows(2, 2), [2, 2]);
});

test("Gerade dran (Spec 032, Nachtrag 01.12.): picpak 2, R1 Kopf + 1, Web 400×240 eine Zeile; day.focus ohne Wirkung", async () => {
  const { Render } = await loadRender();
  const now = { ...day, day: { ...day.day, focus: "todos", now: [{ s: "Erstes Thema" }, { s: "Zweites Thema" }, { s: "Drittes" }] } };
  const texts = (log) => log.filter((l) => l[0] === "drawImage" && l[3] !== 16).length;
  const nowTiles = (log) => tileDraws(log).filter((t) => t.cell === Render.TILE.NOW);
  // Profil 400×240 (Web): ohne Abschnittskopf, alle Einträge in einer Zeile über der Fußzeile
  const a = [], b = [];
  const outA = Render.draw(fakeCanvas(a), now, { scroll: 0, focus: 0, actions: null }, nav);
  Render.draw(fakeCanvas(b), day, { scroll: 0, focus: 0, actions: null }, nav);
  assert.deepEqual(local(nowTiles(a)), [{ cell: Render.TILE.NOW, dx: 4, dy: 202 }]);
  assert.ok(202 + 16 <= Render.H - Render.FOOTER, "Zeile über der Fußzeile");
  assert.ok(texts(a) > texts(b), "Text von Gerade dran gezeichnet");
  assert.equal(outA.focusables.length, 3, "nicht fokussierbar");
  // R1: Abschnittskopf wie Termine und To-dos, darunter eine Zeile, über der Fußzeile
  const r = [];
  const out = Render.draw(fakeCanvas(r), now, { scroll: 0, focus: 0, actions: null }, nav, "r1");
  inR1(r);
  assert.deepEqual(local(nowTiles(r)), [{ cell: Render.TILE.NOW, dx: 4, dy: 224 }]);
  assert.ok(224 + 2 * 16 <= 282 - Render.FOOTER, "Kopf und Zeile über der Fußzeile");
  assert.equal(out.focusables.length, 3);
  const r0 = [];
  Render.draw(fakeCanvas(r0), day, { scroll: 0, focus: 0, actions: null }, nav, "r1");
  // Nachtrag 02.12.: ein Satz („Erstes Thema, Zweites Thema und Drittes“), an der Wortgrenze gekürzt
  const glyphs = texts(r) - texts(r0) - ("GERADE DRAN".length - 2);
  assert.ok(glyphs > "Erstes Thema".length && glyphs <= "Erstes Thema, Zweites Thema und Drittes".length, `${glyphs}`);
  assert.equal(r.filter((l) => l[0] === "fillRect" && l[3] === 4 && l[4] === 4).length, 0, "kein Aufzählungspunkt");
  // picpak: zwei Einträge, Icon bei y 213
  const p = [];
  Render.draw(fakeCanvas(p), now, { scroll: 0, focus: 0, actions: null }, nav, "picpak");
  assert.deepEqual(local(nowTiles(p)), [{ cell: Render.TILE.NOW, dx: 20, dy: 213 }]);
  // Abschluss (Spec 041): Gerade dran bleibt, in allen Profilen über der Fußzeile
  const closing = { ...now, day: { ...now.day, phase: "abend", done: [{ s: "a" }, { s: "b" }, { s: "c" }],
    postponed: [{ s: "d", to: "Do" }, { s: "e" }, { s: "f" }] } };
  for (const [profile, foot] of [[undefined, Render.H - Render.FOOTER], ["r1", 282 - Render.FOOTER], ["picpak", 264]]) {
    const s = [];
    Render.draw(fakeCanvas(s), closing, { scroll: 0, focus: 0, actions: null }, nav, profile);
    const t = local(nowTiles(s));
    assert.equal(t.length, 1, `Gerade dran im Abschluss (${profile || "web"})`);
    const rows = profile === "picpak" ? 3 : profile === "r1" ? 2 : 1;
    assert.ok(t[0].dy + rows * 16 <= foot, `über der Fußzeile (${profile || "web"}): ${t[0].dy}`);
  }
});

test("Gerade dran als ein Satz (Nachtrag 02.12.): Liste verbunden, kein Aufzählungszeichen", async () => {
  const { Render } = await loadRender();
  assert.equal(Render.nowSentence([{ s: "Kaffee" }, { s: "Mails" }, { s: "Planung." }]), "Kaffee, Mails und Planung.");
  assert.equal(Render.nowSentence([{ s: "Nur eins" }]), "Nur eins");
  assert.equal(Render.nowSentence("  Schon ein   Satz "), "Schon ein Satz");
  assert.equal(Render.nowSentence([{ s: "" }, "Text", null]), "Text");
  assert.equal(Render.nowSentence(undefined), "");
  // picpak: langer Satz über zwei Zeilen, ohne Punkt davor
  const long = { ...day, day: { ...day.day, now: [{ s: "Steuererklärung fertig machen" },
    { s: "Unterlagen für das Treffen sortieren" }, { s: "Rückruf beim Handwerker" }] } };
  const p = [];
  Render.draw(fakeCanvas(p), long, { scroll: 0, focus: 0, actions: null }, nav, "picpak");
  const ys = new Set(p.filter((l) => l[0] === "drawImage" && l[3] !== 16 && l[6] >= 213 + 16).map((l) => l[6]));
  assert.ok(ys.size >= 2, "zwei Zeilen unter GERADE DRAN");
  const dots = (log) => log.filter((l) => l[0] === "fillRect" && l[3] === 4 && l[4] === 4).length;
  const p0 = [];
  Render.draw(fakeCanvas(p0), day, { scroll: 0, focus: 0, actions: null }, nav, "picpak");
  assert.equal(dots(p), dots(p0), "kein Aufzählungspunkt");
});

test("Abschluss (Spec 041): Tageskarte in Phase abend mit done/postponed statt To-dos", async () => {
  const { Render } = await loadRender();
  const evening = { ...day, day: { ...day.day, phase: "abend" } };
  const tiles = (card, profile) => {
    const log = [];
    const out = Render.draw(fakeCanvas(log), card, { scroll: 0, focus: 0, actions: null }, nav, profile);
    return [out, tileDraws(log)];
  };
  // ohne done/postponed: Tagesansicht mit abhakbaren To-dos
  let [out] = tiles(evening);
  assert.equal(out.focusables.length, 3);
  // mit done (auch leer): Abschluss, keine To-dos, nächster Termin als eine Zeile mit Symbol
  const closing = { ...evening, day: { ...evening.day, done: [{ s: "a" }, { s: "b" }, { s: "c" }], postponed: [] } };
  let t;
  [out, t] = tiles(closing);
  assert.equal(out.focusables.length, 0);
  assert.equal(t.filter((x) => x.cell === Render.TILE.BOX_DONE).length, 2, "2 Erledigt (mit Termin)");
  assert.equal(t.filter((x) => x.cell === Render.TILE.BOX_OPEN).length, 0, "Nichts verschoben");
  // mittags zählt done nicht
  [out] = tiles({ ...closing, day: { ...closing.day, phase: "mittag" } });
  assert.equal(out.focusables.length, 3);
  // ohne Termine: kein Termin, je 3
  [out, t] = tiles({ ...closing, day: { ...closing.day, events: [] } });
  assert.equal(t.filter((x) => x.cell === Render.TILE.BOX_DONE).length, 3);
  assert.equal(JSON.stringify(local(Render.closingRows(5, 5, 5))), JSON.stringify([1, 2, 2]));
  assert.equal(JSON.stringify(local(Render.closingRows(0, 5, 1))), JSON.stringify([0, 3, 1]));
});

test("picpak: Web-Renderer trifft die Referenzbilder des Servers Pixel für Pixel (RGB, je Theme)", async () => {
  const Render = await loadRenderRaster();
  const names = fs.readdirSync(FIXTURES).filter((f) => f.endsWith(".json")).sort();
  assert.ok(names.length >= 3, "Referenzkarten fehlen");
  assert.deepEqual(local(Render.THEMES), ["rot", "gelb"]);
  for (const name of names) {
    const card = JSON.parse(fs.readFileSync(path.join(FIXTURES, name), "utf8"));
    for (const theme of Render.THEMES) {
      const ref = name.replace(/\.json$/, `-${theme}.png`);
      const want = decodePng(path.join(FIXTURES, ref));
      const { img } = renderPicpak(Render, card, theme);
      assert.equal(want.width, 400);
      assert.equal(want.height, 300);
      const diff = [];
      for (let i = 0; i < want.data.length; i += 4) {
        if (img.data[i] !== want.data[i] || img.data[i + 1] !== want.data[i + 1] || img.data[i + 2] !== want.data[i + 2]) {
          diff.push([(i / 4) % 400, Math.floor(i / 4 / 400)]);
        }
      }
      assert.equal(diff.length, 0, `${ref}: ${diff.length} Pixel weichen ab, erste ${JSON.stringify(diff.slice(0, 8))}`);
    }
  }
});

test("picpak: nur vier Farben, Rand 16 px weiß, unbekanntes Theme wie rot", async () => {
  const Render = await loadRenderRaster();
  const card = JSON.parse(fs.readFileSync(path.join(FIXTURES, "heute.json"), "utf8"));
  const allowed = new Set(["0,0,0", "255,255,255", "255,0,0", "255,255,0"]);
  for (const theme of Render.THEMES) {
    const { img } = renderPicpak(Render, card, theme);
    for (let i = 0; i < img.data.length; i += 4) {
      const x = (i / 4) % 400, y = Math.floor(i / 4 / 400), rgb = `${img.data[i]},${img.data[i + 1]},${img.data[i + 2]}`;
      assert.ok(allowed.has(rgb), `Farbe ${rgb} bei ${x},${y}`);
      if (x < 16 || x >= 384 || y < 16 || y >= 284) assert.equal(rgb, "255,255,255", `Rand bei ${x},${y}`);
    }
  }
  assert.equal(Render.themeName("lila"), "rot");
  assert.deepEqual(local(renderPicpak(Render, card, "lila").img.data), local(renderPicpak(Render, card, "rot").img.data));
});

// ---------- Profil r1-240x282 (Spec 028 B) ----------

const R1W = 240, R1H = 282;
// images = false: Text mit Clip (Titel, Overlay) darf in der Attrappe über den Rand laufen, die Canvas schneidet ab
const inR1 = (log, images = true) => {
  for (const l of log.filter((x) => images && x[0] === "drawImage")) {
    assert.ok(l[5] >= 0 && l[5] + l[7] <= R1W && l[6] >= 0 && l[6] + l[8] <= R1H, `drawImage außerhalb ${l}`);
  }
  for (const l of log.filter((x) => x[0] === "fillRect")) {
    assert.ok(l[1] >= 0 && l[1] + l[3] <= R1W && l[2] >= 0 && l[2] + l[4] <= R1H, `fillRect außerhalb ${l}`);
  }
};

test("r1: Profilgröße, Alias und Skalierung", async () => {
  const { Render } = await loadRender();
  assert.deepEqual(local(Render.size("r1")), { name: "r1-240x282", W: 240, H: 282, interactive: true });
  assert.deepEqual(local(Render.size("r1-240x282")), { name: "r1-240x282", W: 240, H: 282, interactive: true });
  assert.equal(Render.fitScale(240, 282, 1, "r1"), 1);
  assert.equal(Render.fitScale(480, 600, 1, "r1"), 2);
});

test("r1: Tageskarte hochkant, alles innerhalb von 240×282, To-dos fokussierbar", async () => {
  const { Render } = await loadRender();
  const log = [];
  const out = Render.draw(fakeCanvas(log), day, { scroll: 0, focus: 0, actions: null }, nav, "r1");
  inR1(log);
  const tiles = tileDraws(log);
  const at = (cell) => tiles.filter((t) => t.cell === cell);
  assert.equal(at(Render.TILE.HATCH).length, 15, "Schraffur über 240 px");
  assert.deepEqual(local(at(Render.TILE.PHASE.mittag)), [{ cell: 15, dx: 222, dy: 3 }]);
  // Woche als Zeile bei y 64, heute (Mittwoch) invertiert: Spalte 34 px
  assert.ok(log.some((l) => l[0] === "fillRect" && l[1] === 1 + 2 * 34 && l[2] === 64 && l[3] === 33 && l[4] === 18));
  // 3 Termine und 3 To-dos (zusammen höchstens 7 Zeilen)
  assert.equal(out.focusables.length, 3);
  const hits = out.hits.filter((h) => h.focus !== undefined);
  assert.equal(hits.length, 3);
  hits.forEach((h) => assert.ok(h.x >= 0 && h.x + h.w <= R1W && h.y >= 88 && h.y + h.h <= R1H - Render.FOOTER));
  // Aktionen: Abhaken, dann „Zurück“ (keine Zurück-Taste am R1)
  assert.deepEqual(local(out.actions.map((a) => a.type)), ["item", "back"]);
  assert.equal(out.actions[1].label, "Zurück");
});

test("r1: viele Einträge, fest 3 + 3", async () => {
  const { Render } = await loadRender();
  const many = { ...day, day: { ...day.day, focus: "todos",
    events: Array.from({ length: 7 }, (_, i) => ({ time: `${10 + i}:00`, s: `Termin ${i}` })),
    todos: Array.from({ length: 7 }, (_, i) => ({ id: `t${i}`, s: `Aufgabe ${i}` })) } };
  const log = [];
  const out = Render.draw(fakeCanvas(log), many, { scroll: 0, focus: 2, actions: null }, nav, "r1");
  inR1(log);
  assert.equal(out.focusables.length, 3, "Schwerpunkt ohne Wirkung");
});

test("r1: Overlay schmal, modal, mit Zurück; generische Karten passen", async () => {
  const { Render } = await loadRender();
  for (const card of [todo, question, null, { id: 9, v: 1, title: "Ein sehr langer Titel für eine schmale Karte", kind: "result",
    elements: [{ t: "text", s: "Ein langer Text, der auf 240 Pixel umbrechen muss, damit er auf den R1 passt." },
      { t: "kv", k: "Quota", val: "42 %" }, { t: "bar", value: 0.5, label: "Woche" }, { t: "sep" }] }]) {
    const log = [];
    const out = Render.draw(fakeCanvas(log), card, { scroll: 0, focus: 0, actions: { focus: 0 } }, nav, "r1");
    inR1(log, false);
    if (card && card.choices) {
      assert.equal(out.actions[out.actions.length - 1].type, "back");
      assert.ok(out.hits.length === out.actions.length && out.hits.every((h) => h.action !== undefined));
      out.hits.forEach((h) => assert.ok(h.x >= 0 && h.x + h.w <= R1W && h.y >= 0 && h.y + h.h <= R1H - Render.FOOTER));
    }
  }
  // Standardprofil danach unverändert: kein Zurück-Eintrag
  const out = Render.draw(fakeCanvas([]), question, { scroll: 0, focus: 0, actions: null }, nav);
  assert.deepEqual(local(out.actions.map((a) => a.type)), ["choice", "choice"]);
});

test("Spec 052: Auswahl mit action close („Okay“) ist ein Schließen-Eintrag, am R1 ohne extra Zurück", async () => {
  const { Render } = await loadRender();
  const receipt = { id: 5, v: 1, title: "Eingeordnet", kind: "status", elements: [{ t: "text", s: "Milch kaufen" }],
    choices: [{ label: "Okay", value: "close", action: "close" }, { label: "Dringend", value: "eingang:dringend" },
      { label: "Zurückziehen", value: "eingang:zurueckziehen" }] };
  for (const prof of [undefined, "r1"]) {
    const out = Render.draw(fakeCanvas([]), receipt, { scroll: 0, focus: 0, actions: null }, nav, prof);
    assert.deepEqual(local(out.actions.map((a) => a.type)), ["close", "choice", "choice"]);
    assert.equal(out.actions[0].label, "Okay");
  }
});

test("R1-Farbe (Nachtrag 01.12.): Flächen Leuchtorange, Schrift darauf Schwarz, Papier Weiß; andere Profile 1 Bit", async () => {
  const { Render } = await loadRender();
  const run = (profile) => {
    const log = [], ctx = fakeContext(log);
    let out = null;
    ctx.getImageData = (x, y, w, h) => {
      const data = new Uint8ClampedArray(w * h * 4);
      data.set([255, 255, 255, 255, 0, 0, 0, 255, 250, 80, 10, 255]);   // weiß, schwarz, fast orange
      return { data };
    };
    ctx.putImageData = (img) => { out = img.data; };
    Render.draw({ width: 300, height: 150, getContext: () => ctx }, null, {}, nav, profile);
    return Array.from(out.slice(0, 12));
  };
  assert.deepEqual(run("r1"), [255, 255, 255, 255, 0, 0, 0, 255, 255, 79, 0, 255]);
  assert.deepEqual(run(undefined), [255, 255, 255, 255, 0, 0, 0, 255, 0, 0, 0, 255]);
  // Kopfzeile einer gewöhnlichen Karte: Fläche in Orange
  const log = [];
  Render.draw(fakeCanvas(log), { id: 1, v: 1, title: "T", kind: "info", elements: [] }, {}, nav, "r1");
  assert.ok(log.some((l) => l[0] === "fillRect" && l[3] === 240 && l[4] === Render.HEADER), "Kopfzeile gezeichnet");
});
