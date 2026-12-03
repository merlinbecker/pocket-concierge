// Tests für den Tile-Zeichner (server/web/tiles.js, Spec 042) ohne Browser: Golden-Raster aus
// server/tileraster/tests/golden werden gezeichnet, geprüft werden die drawImage-Aufrufe
// (Quelle in der Tilemap, Ziel, Atlas je Variante und Stil). Start: node --test server/web/test/tiles.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { ROOT, fakeCanvas, assetFetch, createImageBitmap, golden } = require("./fakes");

const MAP = JSON.parse(fs.readFileSync(path.join(ROOT, "assets", "tilemap", "pocket.json"), "utf8"));

async function loadTiles() {
  const sandbox = {
    console, Uint8Array, Uint8ClampedArray,
    document: { createElement: () => fakeCanvas(null) },
    fetch: assetFetch("gfx/"), createImageBitmap,
  };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "tiles.js"), "utf8"), sandbox);
  const Tiles = vm.runInContext("Tiles", sandbox);
  await Tiles.load("gfx/");
  return Tiles;
}

function src(id) {
  const n = id & 0x0FFF;
  return n ? [((n - 1) % 50) * 8, Math.floor((n - 1) / 50) * 16] : [8, 240];
}

// Zellen-Aufrufe (ohne den ersten: Hintergrund) als Map "dx,dy" → {atlas, sx, sy}
function cells(log) {
  const out = new Map();
  for (const [kind, atlas, sx, sy, sw, sh, dx, dy, dw, dh] of log.slice(1)) {
    assert.equal(kind, "drawImage");
    assert.deepEqual([sw, sh, dw, dh], [8, 16, 8, 16]);
    out.set(`${dx},${dy}`, { atlas, sx, sy });
  }
  return out;
}

function draw(Tiles, view) {
  const log = [];
  const cv = fakeCanvas(log);
  const layout = Tiles.draw(cv, view);
  return { log, layout, cells: cells(log) };
}

test("Tageskarte playdate: jede Zelle aus der Tabelle, Bit 12 = invertierter Atlas", async () => {
  const Tiles = await loadTiles();
  const r = golden("heute-playdate-400x240");
  const { log, cells: c } = draw(Tiles, { profile: "playdate-400x240", base: r, focus: -1 });
  // erster Aufruf: Papier über den ganzen Bildschirm
  assert.deepEqual(log[0].slice(1), [Tiles.atlas("mono", 0), 8, 240, 8, 16, 0, 0, 400, 240]);
  assert.equal(c.size, 50 * 15);
  r.t.forEach((id, i) => {
    const x = (i % 50) * 8, y = Math.floor(i / 50) * 16;
    const got = c.get(`${x},${y}`);
    assert.deepEqual([got.sx, got.sy], src(id), `Zelle ${i}`);
    assert.equal(got.atlas, Tiles.atlas("mono", (id >> 12) & 7), `Stil der Zelle ${i}`);
  });
});

test("Atlas: Tinte und Papier aus der Variante, Pixel aus dem PNG (r1: Schwarz auf Leuchtorange)", async () => {
  const Tiles = await loadTiles();
  const id = MAP.glyphs["rule-mid"][0][0];          // waagrechte Linie bei y 8
  const [sx, sy] = src(id);
  const px = (atlas, x, y) => Array.from(atlas.image.data.slice(((y * 400) + x) * 4, ((y * 400) + x) * 4 + 3));
  const a0 = Tiles.atlas("r1", 0), a1 = Tiles.atlas("r1", 1);
  assert.deepEqual(px(a0, sx + 3, sy + 8), [0, 0, 0], "Linie in Tinte");
  assert.deepEqual(px(a0, sx + 3, sy + 2), [255, 79, 0], "daneben Papier #FF4F00");
  assert.deepEqual(px(a1, sx + 3, sy + 8), [255, 79, 0], "invertiert");
  assert.deepEqual(px(a0, 8, 240), [255, 79, 0], "Papierzeile für Zell-ID 0");
  assert.deepEqual(px(Tiles.atlas("mono", 0), 8, 240), [255, 255, 255]);
});

test("Fokus lokal per XOR, Vormerkung p und Statusfeld st", async () => {
  const Tiles = await loadTiles();
  const r = golden("heute-playdate-400x240");
  const f = r.f[1];
  const status = "bereit";
  const { cells: c, layout } = draw(Tiles, { profile: "playdate-400x240", base: r, focus: 1,
    pending: { base: r.f[0].p }, status });
  for (let x = f.x; x < f.x + f.w; x++) {
    const id = r.t[f.y * 50 + x] ^ 0x1000;
    assert.equal(c.get(`${x * 8},${f.y * 16}`).atlas, Tiles.atlas("mono", (id >> 12) & 7));
  }
  for (const [x, y, id] of r.f[0].p) assert.deepEqual(Object.values(c.get(`${x * 8},${y * 16}`)).slice(1), src(id));
  const [sy, sx] = r.st;
  const chars = Array.from(MAP.chars);
  Array.from(status).forEach((ch, i) => {
    assert.deepEqual(Object.values(c.get(`${(sx + i) * 8},${sy * 16}`)).slice(1), src(MAP.fonts.regular + chars.indexOf(ch)));
  });
  assert.equal(layout.targets, 3);
  assert.equal(Tiles.hit(layout, 100, f.y * 16 + 3), 1, "Klick in die Zeile trifft das Ziel");
  assert.equal(Tiles.hit(layout, 100, 3), -1);
});

test("Fenster über der Basis: mittig in der Fensterfläche, Fokus nur im Fenster", async () => {
  const Tiles = await loadTiles();
  const base = golden("heute-playdate-400x240"), win = golden("frage-playdate-400x240");
  const { cells: c, layout } = draw(Tiles, { profile: "playdate-400x240", base, win, focus: 0 });
  // 46×10 in der Fläche 46×13 ab (2, 1): x 2, y 1 + 1
  assert.deepEqual([layout.x0, layout.y0], [2, 2]);
  assert.deepEqual(Object.values(c.get("16,32")).slice(1), src(win.t[0]));
  const f = win.f[0];
  const id = win.t[f.y * 46 + f.x] ^ 0x1000;
  assert.equal(c.get(`${(2 + f.x) * 8},${(2 + f.y) * 16}`).atlas, Tiles.atlas("mono", (id >> 12) & 7));
  // Basiszeile mit To-do 0 (unter dem Fenster nicht sichtbar) bleibt ohne Fokus: Zelle ganz links (x 0)
  assert.equal(c.get(`0,${base.f[0].y * 16}`).atlas, Tiles.atlas("mono", (base.t[base.f[0].y * 50] >> 12) & 7));
  assert.equal(layout.targets, 3);
  assert.equal(Tiles.hit(layout, (2 + 5) * 8, (2 + f.y) * 16 + 1), 0);
});

test("langes Fenster scrollt zeilenweise, fix-Zeilen bleiben stehen", async () => {
  const Tiles = await loadTiles();
  const win = golden("lang-playdate-400x240");
  const pl = Tiles.place(Tiles.profile("playdate-400x240"), win);
  assert.deepEqual([pl.y, pl.vis, pl.fixTop, pl.fixBot, pl.maxScroll], [1, 13, 2, 2, 30 - 4 - 9]);
  const s = Tiles.reveal("playdate-400x240", win, 0, 0);
  assert.equal(s, win.f[0].y - 2 - 9 + 1, "Fokusziel unten sichtbar");
  const { layout, cells: c } = draw(Tiles, { profile: "playdate-400x240", base: null, win, focus: 0, scroll: s });
  assert.deepEqual(Array.from(layout.rows), [0, 1, ...Array.from({ length: 9 }, (_, i) => 2 + s + i), 28, 29]);
  // Zeile 0 oben fest, letzte Zeile unten fest
  assert.deepEqual(Object.values(c.get("16,16")).slice(1), src(win.t[0]));
  assert.deepEqual(Object.values(c.get(`16,${13 * 16}`)).slice(1), src(win.t[29 * 46]));
  assert.equal(Tiles.hit(layout, 100, (1 + layout.rows.indexOf(win.f[0].y)) * 16 + 2), 0);
});

test("R1: Versatz 0,5, Variante r1, Fenster ab (1, 1)", async () => {
  const Tiles = await loadTiles();
  const base = golden("heute-r1-240x282"), win = golden("frage-r1-240x282");
  const { cells: c, layout, log } = draw(Tiles, { profile: "r1-240x282", base, win, focus: 3 });
  assert.deepEqual(log[0].slice(1), [Tiles.atlas("r1", 0), 8, 240, 8, 16, 0, 0, 240, 282]);
  assert.deepEqual(Object.values(c.get("0,5")).slice(1), src(base.t[0]));
  assert.equal(c.get("0,5").atlas, Tiles.atlas("r1", (base.t[0] >> 12) & 7));
  assert.deepEqual([layout.x0, layout.y0], [1, 2]);
  assert.equal(win.f[3].close, true, "Fokusziel „Zurück“");
  assert.equal(layout.targets, 4);
});

test("Text nur über die Schrift-Glyphs; Leerlauf mit Statusfeld; PicPak ohne Fenster", async () => {
  const Tiles = await loadTiles();
  const chars = Array.from(MAP.chars);
  assert.deepEqual(Array.from(Tiles.text("Aé", false)), [MAP.fonts.regular + chars.indexOf("A"), MAP.fonts.regular + chars.indexOf("e")]);
  assert.deepEqual(Array.from(Tiles.text("ł", true)), [MAP.fonts.bold + chars.indexOf("�")]);
  assert.equal(Tiles.fit("abcdef", 4), "abc…");
  const idle = Tiles.idle("r1-240x282", ["Taste halten und sprechen"]);
  assert.equal(idle.t.length, 30 * 17);
  assert.deepEqual(Array.from(idle.st), [16, 1, 28]);
  const win = golden("frage-picpak-400x300");
  const { cells: c, layout } = draw(Tiles, { profile: "picpak", variant: "picpak-gelb", base: null, win, focus: 0 });
  assert.deepEqual(Object.values(c.get("16,14")).slice(1), src(win.t[0]));
  assert.equal(layout.targets, 0, "Vorschau ohne Bedienung");
  assert.equal(Tiles.variantFor("picpak-400x300", "gelb"), "picpak-gelb");
  assert.equal(Tiles.variantFor("r1-240x282", ""), "r1");
});

test("ohne Tilemap nur der Ladehinweis", async () => {
  const sandbox = { console, document: { createElement: () => fakeCanvas(null) } };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "tiles.js"), "utf8"), sandbox);
  const Tiles = vm.runInContext("Tiles", sandbox);
  const log = [];
  Tiles.draw(fakeCanvas(log), { profile: "playdate-400x240", base: golden("heute-playdate-400x240") });
  assert.deepEqual(log.map((l) => l[0]), ["fillRect", "fillText"]);
  assert.equal(log[1][1], "Lade …");
});

// SC-002: Gezeichnet wird nur aus der Tilemap; Systemschrift und Formen nur im Ladehinweis von tiles.js
test("Grep: keine eigenen Zeichenbefehle in tiles.js und den Apps (SC-002)", () => {
  const banned = /\b(fillText|fillRect|strokeRect|arcTo|strokeText)\b/g;
  for (const rel of ["server/web/app.js", "clients/r1/app.js"]) {
    assert.deepEqual(fs.readFileSync(path.join(ROOT, rel), "utf8").match(banned), null, rel);
  }
  const src = fs.readFileSync(path.join(ROOT, "server", "web", "tiles.js"), "utf8");
  const lines = src.split("\n").filter((l) => l.match(banned) && !/^\s*\/\//.test(l));
  assert.equal(lines.length, 2, lines.join("\n"));
  assert.match(lines[0], /fillRect\(0, 0, p\.W, p\.H\)/);
  assert.match(lines[1], /fillText\("Lade …"/);
});

test("Schritt mit Rad bzw. Pfeil: erst sichtbare Ziele, dann zeilenweise scrollen, am R1 umlaufend", async () => {
  const Tiles = await loadTiles();
  const lang = golden("lang-playdate-400x240");
  let v = { focus: 0, scroll: 0 };
  const seen = [];
  for (let i = 0; i < 20; i++) { v = Tiles.step("playdate-400x240", lang, v.focus, v.scroll, 1, false); seen.push(v.scroll); }
  assert.equal(v.scroll, 17, "bis ans Ende, dann stehen bleiben");
  assert.deepEqual(seen.slice(0, 3), [1, 2, 3]);
  const heute = golden("heute-r1-240x282");
  assert.deepEqual({ ...Tiles.step("r1-240x282", heute, 0, 0, -1, true, true) }, { focus: 2, scroll: 0 });
  assert.deepEqual({ ...Tiles.step("r1-240x282", heute, 2, 0, 1, true, true) }, { focus: 0, scroll: 0 });
  assert.deepEqual({ ...Tiles.step("playdate-400x240", golden("heute-playdate-400x240"), 2, 0, 1, false, true) }, { focus: 2, scroll: 0 });
  const { layout } = draw(Tiles, { profile: "playdate-400x240", win: lang, focus: 0, scroll: 0 });
  assert.equal(Tiles.shown(layout, 0), false, "Ziel außerhalb: A wirkt nicht");
});

test("Spec 046: Hinweisfenster mit Rahmen und Text (Diktat am R1)", async () => {
  const Tiles = await loadTiles();
  const p = Tiles.panel("r1-240x282", ["Ich höre zu …", "3 s"]);
  assert.equal(p.w, 22);
  assert.equal(p.h, 4);
  assert.equal(p.t.length, 22 * 4);
  const g = (k) => MAP.glyphs[k][0][0];
  assert.deepEqual([p.t[0], p.t[21], p.t[3 * 22], p.t[4 * 22 - 1]], [g("frame-tl"), g("frame-tr"), g("frame-bl"), g("frame-br")]);
  assert.equal(p.t[1 * 22], g("frame-l"));
  const row = (y) => p.t.slice(y * 22, y * 22 + 22);
  assert.ok(row(1).includes(Tiles.text("I", true)[0]), "erste Zeile fett");
  assert.ok(row(2).includes(Tiles.text("3", false)[0]));
  const placed = Tiles.place(Tiles.profile("r1-240x282"), p);
  assert.ok(placed.x >= 1 && placed.y >= 1, "liegt in der Fensterfläche");
});
