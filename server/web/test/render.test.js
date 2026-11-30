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
  assert.deepEqual(local(at(two)), [{ cell: two, dx: 18, dy: 6 }]);
  assert.deepEqual(local(at(two + 17)), [{ cell: two + 17, dx: 34, dy: 38 }]);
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
