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
    drawImage(...a) { log.push(["drawImage", ...a.slice(-4)]); },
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
