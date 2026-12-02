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
