// Tests für die Vorschau der Tageskarte auf /karten/ (Spec 043): reine Rechenfunktionen ohne Browser.
// Start: node --test karten/tests/js/tageskarte.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..", "..", "..");
const T = require(path.join(ROOT, "karten", "pocket_karten", "static", "tageskarte.js"));
const CELL = [8, 16];

test("Faktor ganzzahlig zwischen 1 und 3", () => {
  assert.equal(T.scaleFor(320), 1);       // Telefon: 1, Bild darf scrollen
  assert.equal(T.scaleFor(799), 1);
  assert.equal(T.scaleFor(800), 2);
  assert.equal(T.scaleFor(1068), 2);
  assert.equal(T.scaleFor(5000), 3);
  assert.equal(T.scaleFor(0), 1);
});

test("Zelle aus Pixeln, mit Faktor und Rand", () => {
  assert.deepEqual(T.cellAt(0, 0, 1, CELL, 50, 15), { x: 0, y: 0, i: 0 });
  assert.deepEqual(T.cellAt(15.9, 31.9, 2, CELL, 50, 15), { x: 0, y: 0, i: 0 });
  assert.deepEqual(T.cellAt(16, 32, 2, CELL, 50, 15), { x: 1, y: 1, i: 51 });
  assert.deepEqual(T.cellAt(399, 239, 1, CELL, 50, 15), { x: 49, y: 14, i: 749 });
  assert.equal(T.cellAt(400, 0, 1, CELL, 50, 15), null);
  assert.equal(T.cellAt(-1, 0, 1, CELL, 50, 15), null);
  assert.equal(T.cellAt(0, 16 * 17 * 3, 3, CELL, 46, 17), null);
});

test("Tile-ID zerlegt: Zellnummer, Stil, invertiert", () => {
  assert.deepEqual(T.split(0x1000 | 301), { tid: 0x1000 | 301, cell: 301, style: 1, inverted: true });
  assert.deepEqual(T.split(0x5000 | 7), { tid: 0x5000 | 7, cell: 7, style: 5, inverted: true });
  assert.deepEqual(T.split(0x2000 | 7), { tid: 0x2000 | 7, cell: 7, style: 2, inverted: false });
  assert.deepEqual(T.split(0), { tid: 0, cell: 0, style: 0, inverted: false });
});

test("Beschreibung nennt Spalte, Zeile, ID, Zelle, Stil und Zeichen bzw. Glyph", () => {
  const raster = { w: 3, h: 2, t: [0, 0x1000 | 301, 42, 0x1000, 0, 99] };
  const labels = { 42: { zeichen: "T", fett: true }, 301: { glyph: "rule-mid" } };
  assert.equal(T.describe(raster, 1, 0, labels),
    "Spalte 1, Zeile 0 (ab 0, Index 1) · ID 4397 (0x112D) · Zelle 301 · Stil 1 (invertiert) · Glyph rule-mid");
  assert.equal(T.describe(raster, 2, 0, labels),
    "Spalte 2, Zeile 0 (ab 0, Index 2) · ID 42 (0x002A) · Zelle 42 · Stil 0 · Zeichen „T“ fett");
  assert.match(T.describe(raster, 0, 1, labels), /Zelle 0 · Stil 1 \(invertiert\) · leer$/);
  assert.match(T.describe(raster, 2, 1, labels), /Zelle 99 · Stil 0$/);
});

// ---------- Tileset (Nachtrag 02.12.) ----------

// Kleinste DOM-Attrappe: genug für mountTileset (Elemente, Ereignisse, Klassen), ohne Browser
function fakeDoc() {
  function node(tag) {
    const n = { tag, style: {}, children: [], listeners: {}, className: "", hidden: false, textContent: "", value: "",
      classes: new Set(), clientWidth: 0,
      append(...c) { n.children.push(...c); }, replaceChildren(...c) { n.children = c; },
      addEventListener(t, f) { (n.listeners[t] = n.listeners[t] || []).push(f); },
      fire(t, ev = {}) { for (const f of n.listeners[t] || []) f(ev); },
      getBoundingClientRect() { return { left: 10, top: 20 }; } };
    n.classList = { toggle(c, on) { if (on) n.classes.add(c); else n.classes.delete(c); } };
    return n;
  }
  return { createElement: node, node };
}

test("mountTileset: Auswahl, Bildadresse, Gitter und Angabe beim Tippen", () => {
  const doc = fakeDoc();
  const box = doc.node("div");
  box.clientWidth = 360;                               // Telefon
  const ctl = { variant: doc.node("select"), style: doc.node("select"), grid: doc.node("input"),
    info: doc.node("p"), legend: doc.node("span") };
  ctl.grid.checked = true;
  const ts = T.mountTileset(doc, box, ctl);
  assert.ok(box.classes.has("raster-an"));
  ts.show({ zelle: [8, 16], spalten: 50, zeilen: 15, standard: "mono", bild: "tileset/bild",
    stile: { 0: "normal", 1: "invertiert" },
    varianten: [{ name: "mono", farben: { 0: ["#000000", "#FFFFFF"], 1: ["#FFFFFF", "#000000"] } },
      { name: "r1", farben: { 0: ["#000000", "#FF4F00"], 1: ["#FF4F00", "#000000"] } }],
    zeichen: { 3: { glyph: "check" } } }, "api/");
  assert.equal(ctl.variant.children.length, 2);
  assert.equal(ctl.style.children.map((o) => o.textContent).join(","), "0 normal,1 invertiert");
  const area = box.children[0], img = area.children[0], grid = area.children[1];
  assert.equal(img.src, "api/tileset/bild?variante=mono&stil=0");
  assert.equal(area.style.width, "800px");             // Faktor 2, Kasten scrollt
  assert.equal(grid.style.backgroundSize, "16px 32px");
  ctl.variant.value = "r1"; ctl.variant.fire("change");
  ctl.style.value = "1"; ctl.style.fire("change");
  assert.equal(img.src, "api/tileset/bild?variante=r1&stil=1");
  assert.equal(ctl.legend.textContent, "Tinte #FF4F00 auf Papier #000000");
  grid.fire("click", { clientX: 10 + 2 * 16 + 1, clientY: 20 + 5 });
  assert.equal(ctl.info.textContent, "Spalte 2, Zeile 0 (ab 0, Index 2) · ID 4099 (0x1003) · Zelle 3 · "
    + "Stil 1 (invertiert) · Glyph check · HansDither-Tile 2 links");
  ctl.grid.checked = false; ctl.grid.fire("change");
  assert.ok(!box.classes.has("raster-an"));
});

test("Tileset-Raster: Zelle n = Index + 1 im gewählten Stil", () => {
  const r = T.tilesetRaster(50, 15, 0);
  assert.equal(r.w, 50); assert.equal(r.h, 15); assert.equal(r.t.length, 750);
  assert.equal(r.t[0], 1); assert.equal(r.t[749], 750);
  assert.equal(T.tilesetRaster(50, 15, 1).t[2], 0x1000 | 3);
  assert.equal(T.tilesetRaster(50, 15, 7).t[51], 0x7000 | 52);
});

test("HansDither-Tile zur Zelle (2T − 1 links, 2T rechts)", () => {
  assert.deepEqual(T.hansTile(1), { tile: 1, side: "links" });
  assert.deepEqual(T.hansTile(2), { tile: 1, side: "rechts" });
  assert.deepEqual(T.hansTile(301), { tile: 151, side: "links" });
  assert.equal(T.hansTile(0), null);
});

test("Faktor des Tilesets mindestens 2, höchstens 3", () => {
  assert.equal(T.tilesetScale(320), 2);      // Telefon: Kasten scrollt, Tiles bleiben antippbar
  assert.equal(T.tilesetScale(1100), 2);
  assert.equal(T.tilesetScale(1300), 3);
  assert.equal(T.tilesetScale(9000), 3);
});

test("Tile im Tileset: cellAt und describe mit Stil, Glyph und Schrift", () => {
  const r = T.tilesetRaster(50, 15, 1);
  const c = T.cellAt(2 * 8 * 2 + 3, 5, 2, CELL, 50, 15);
  assert.deepEqual(c, { x: 2, y: 0, i: 2 });
  const labels = { 3: { glyph: "check" }, 501: { zeichen: "A", fett: true, schrift: "bold-inverted" },
    101: { zeichen: "A", fett: false, schrift: "regular" } };
  assert.equal(T.describe(r, c.x, c.y, labels),
    "Spalte 2, Zeile 0 (ab 0, Index 2) · ID 4099 (0x1003) · Zelle 3 · Stil 1 (invertiert) · Glyph check");
  assert.match(T.describe(r, 0, 10, labels), /Zelle 501 · Stil 1 \(invertiert\) · Zeichen „A“ fett \(Schrift bold-inverted\)$/);
  assert.match(T.describe(T.tilesetRaster(50, 15, 0), 0, 2, labels), /ID 101 \(0x0065\) · Zelle 101 · Stil 0 · Zeichen „A“$/);
});
