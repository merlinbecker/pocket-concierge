// Tests für den QR-Code des R1 auf /karten/ (Spec 035) ohne Browser und ohne neue Abhängigkeit:
// 1. Inhalt gleich mit tools/r1_qr.py (Python-Gegenprobe, Zeichen für Zeichen),
// 2. das Muster aus vendor/qrcode.js wird mit einem eigenen kleinen Leser dekodiert (Formatinformation mit
//    BCH-Prüfung, Maske, Zickzack, Blöcke, Reed-Solomon-Prüfsummen nachgerechnet, Byte-Modus) und ergibt
//    wieder genau den Text,
// 3. die Bibliothek ist unverändert (SHA-256 wie in vendor/README.md).
// Start: node --test karten/tests/js/r1qr.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const ROOT = path.resolve(__dirname, "..", "..", "..");
const STATIC = path.join(ROOT, "karten", "pocket_karten", "static");
const qrcode = require(path.join(STATIC, "vendor", "qrcode.js"));
const R1Qr = require(path.join(STATIC, "r1qr.js"))(qrcode);
const VENDOR_SHA256 = "79ec86f82856005b1c887905cfccfcfbec3821ca61c7fd5a952faa5f778f791c";

// Beispielwerte, keine echten: Host aus dem reservierten Bereich .invalid, Schlüssel im Format von new_key()
const KEY = "pkd_r1abcdef_" + "Ab3_-xYz".repeat(5) + "q9Z";
const URLS = ["https://geraet.example.invalid/r1/", "https://geraet.example.invalid:8443/r1"];

function python(url, key) {
  const r = spawnSync(process.env.PYTHON || "python3", [path.join(ROOT, "tools", "r1_qr.py"), "--json", "--url", url],
    { input: key + "\n", encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout.trim();
}

// ---------- kleiner QR-Leser (nur was der Test braucht: Versionen 1–13, Byte-Modus) ----------
const EC_L = { 1: [[1, 26, 19]], 2: [[1, 44, 34]], 3: [[1, 70, 55]], 4: [[1, 100, 80]], 5: [[1, 134, 108]],
  6: [[2, 86, 68]], 7: [[2, 98, 78]], 8: [[2, 121, 97]], 9: [[2, 146, 116]], 10: [[2, 86, 68], [2, 87, 69]],
  11: [[4, 101, 81]], 12: [[2, 116, 92], [2, 117, 93]], 13: [[4, 133, 107]] };
const ALIGN = { 1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
  9: [6, 26, 46], 10: [6, 28, 50], 11: [6, 30, 54], 12: [6, 32, 58], 13: [6, 34, 62] };
const MASKS = [(i, j) => (i + j) % 2 === 0, (i) => i % 2 === 0, (i, j) => j % 3 === 0, (i, j) => (i + j) % 3 === 0,
  (i, j) => (Math.floor(i / 2) + Math.floor(j / 3)) % 2 === 0, (i, j) => ((i * j) % 2) + ((i * j) % 3) === 0,
  (i, j) => (((i * j) % 2) + ((i * j) % 3)) % 2 === 0, (i, j) => (((i * j) % 3) + ((i + j) % 2)) % 2 === 0];

function bch(data, gen, deg) {
  let v = data << deg;
  for (let b = 30; b >= deg; b--) if (v & (1 << b)) v ^= gen << (b - deg);
  return (data << deg) | v;
}
const FORMATS = new Map(Array.from({ length: 32 }, (_, d) => [bch(d, 0x537, 10) ^ 0x5412, d]));

// GF(256) mit 0x11d, Reed-Solomon-Rest wie in ISO/IEC 18004
const EXP = [], LOG = [];
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 0x100) x ^= 0x11d; }
const mul = (a, b) => (a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0);
function rsRemainder(data, n) {
  let g = [1];
  for (let i = 0; i < n; i++) { const ng = new Array(g.length + 1).fill(0); g.forEach((c, k) => { ng[k] ^= c; ng[k + 1] ^= mul(c, EXP[i]); }); g = ng; }
  const r = new Array(n).fill(0);
  for (const b of data) { const f = b ^ r.shift(); r.push(0); for (let k = 0; k < n; k++) r[k] ^= mul(g[k + 1], f); }
  return r;
}

function decode(m) {
  const N = m.length, ver = (N - 17) / 4;
  assert.ok(Number.isInteger(ver) && EC_L[ver], `Version ${ver} unbekannt`);
  // Formatinformation (beide Kopien, Bit 0 zuerst)
  let f1 = 0, f2 = 0;
  for (let i = 0; i < 15; i++) {
    const r = i < 6 ? i : i < 8 ? i + 1 : N - 15 + i;
    const c = i < 8 ? N - 1 - i : i < 9 ? 15 - i : 14 - i;
    if (m[r][8]) f1 |= 1 << i;
    if (m[8][c]) f2 |= 1 << i;
  }
  assert.equal(f1, f2, "Formatinformation: Kopien verschieden");
  assert.ok(FORMATS.has(f1), "Formatinformation: BCH ungültig");
  const fmt = FORMATS.get(f1);
  assert.equal(fmt >> 3, 1, "Fehlerkorrektur nicht L");
  const mask = MASKS[fmt & 7];
  // Funktionsmuster
  const fn = Array.from({ length: N }, () => new Array(N).fill(false));
  const mark = (r0, c0, h, w) => { for (let r = r0; r < r0 + h; r++) for (let c = c0; c < c0 + w; c++) if (r >= 0 && c >= 0 && r < N && c < N) fn[r][c] = true; };
  mark(0, 0, 9, 9); mark(0, N - 8, 9, 8); mark(N - 8, 0, 8, 9);   // Finder, Trenner, Format, dunkles Modul
  for (const r of ALIGN[ver]) for (const c of ALIGN[ver]) if (!fn[r][c]) mark(r - 2, c - 2, 5, 5);   // nicht auf Findern
  mark(6, 0, 1, N); mark(0, 6, N, 1);   // Taktlinien
  if (ver >= 7) { mark(0, N - 11, 6, 3); mark(N - 11, 0, 3, 6); }
  // Zickzack von unten rechts
  const bits = [];
  let up = true;
  for (let col = N - 1; col > 0; col -= 2) {
    if (col === 6) col = 5;
    for (let k = 0; k < N; k++) {
      const r = up ? N - 1 - k : k;
      for (const c of [col, col - 1]) if (!fn[r][c]) bits.push(m[r][c] !== mask(r, c));
    }
    up = !up;
  }
  const blocks = EC_L[ver].flatMap(([cnt, total, data]) => Array.from({ length: cnt }, () => ({ total, data, d: [], e: [] })));
  const total = blocks.reduce((s, b) => s + b.total, 0);
  const words = [];
  for (let i = 0; i < total; i++) { let v = 0; for (let b = 0; b < 8; b++) v = (v << 1) | (bits[i * 8 + b] ? 1 : 0); words.push(v); }
  let p = 0;
  const maxD = Math.max(...blocks.map((b) => b.data)), ecn = blocks[0].total - blocks[0].data;
  for (let i = 0; i < maxD; i++) for (const b of blocks) if (i < b.data) b.d.push(words[p++]);
  for (let i = 0; i < ecn; i++) for (const b of blocks) b.e.push(words[p++]);
  for (const b of blocks) assert.deepEqual(b.e, rsRemainder(b.d, ecn), "Reed-Solomon-Prüfsumme falsch");
  // Datenstrom: Byte-Modus, Länge, Bytes, Ende
  const stream = blocks.flatMap((b) => b.d);
  let bit = 0;
  const read = (n) => { let v = 0; for (let k = 0; k < n; k++, bit++) v = (v << 1) | ((stream[bit >> 3] >> (7 - (bit & 7))) & 1); return v; };
  assert.equal(read(4), 0b0100, "nicht Byte-Modus");
  const len = read(ver < 10 ? 8 : 16);
  const bytes = Array.from({ length: len }, () => read(8));
  assert.equal(read(4), 0, "kein Abschluss");
  return Buffer.from(bytes).toString("utf8");
}

// ---------- Tests ----------
test("Inhalt gleich mit tools/r1_qr.py", () => {
  for (const url of URLS) {
    const js = R1Qr.text(url, KEY);
    assert.equal(js, python(url, KEY));
    const o = JSON.parse(js);
    assert.deepEqual(Object.keys(o), ["title", "url", "description", "iconUrl", "themeColor"]);
    assert.equal(o.url, "https://geraet.example.invalid" + (url.includes(":8443") ? ":8443" : "") + "/r1/#k=" + KEY);
  }
});

test("gleiche Ablehnungen wie tools/r1_qr.py", () => {
  assert.throws(() => R1Qr.payload("http://geraet.example.invalid/r1/", KEY), /https/);
  assert.throws(() => R1Qr.payload("https://geraet.example.invalid/r1/?x=1", KEY), /Query/);
  assert.throws(() => R1Qr.payload("https://geraet.example.invalid/r1/#k=1", KEY), /Fragment/);
  assert.throws(() => R1Qr.payload("kein url", KEY), /URL/);
  assert.throws(() => R1Qr.payload(URLS[0], "pkd_kurz"), /Geräteschlüssel/);
  assert.throws(() => R1Qr.payload(URLS[0], "ghp_" + "a".repeat(30)), /Geräteschlüssel/);
});

test("Muster dekodiert wieder zum Inhalt", () => {
  for (const url of URLS) {
    const data = R1Qr.text(url, KEY);
    const m = R1Qr.matrix(data);
    assert.equal(decode(m), data);
  }
  assert.equal(decode(R1Qr.matrix("Hi!")), "Hi!");
  assert.equal(R1Qr.matrix("Hi!").length, 21, "kurzer Text: Version 1");
  const umlaut = R1Qr.text(URLS[0], KEY, "Küche");
  assert.equal(decode(R1Qr.matrix(umlaut)), umlaut, "UTF-8 im Titel");
});

test("SVG über DOM-Attrappe mit Ruhezone, ohne Inline-Stil", () => {
  const made = [];
  const node = (name) => { const n = { name, attrs: {}, kids: [], setAttribute(k, v) { this.attrs[k] = String(v); }, append(...k) { this.kids.push(...k); } }; made.push(n); return n; };
  const doc = { createElementNS: (ns, name) => { assert.equal(ns, "http://www.w3.org/2000/svg"); return node(name); } };
  const data = R1Qr.text(URLS[0], KEY);
  const s = R1Qr.svg(doc, data);
  const n = R1Qr.matrix(data).length;
  assert.equal(s.attrs.viewBox, `0 0 ${n + 8} ${n + 8}`);
  assert.ok(made.every((x) => !("style" in x.attrs)));
  const dark = R1Qr.matrix(data).flat().filter(Boolean).length;
  assert.equal((s.kids[1].attrs.d.match(/M/g) || []).length, dark);
});

test("Bibliothek unverändert (SHA-256 wie in vendor/README.md)", () => {
  const buf = fs.readFileSync(path.join(STATIC, "vendor", "qrcode.js"));
  assert.equal(crypto.createHash("sha256").update(buf).digest("hex"), VENDOR_SHA256);
  assert.ok(fs.readFileSync(path.join(STATIC, "vendor", "README.md"), "utf8").includes(VENDOR_SHA256));
});

test("app.js legt den Schlüssel nirgends ab", () => {
  const src = fs.readFileSync(path.join(STATIC, "app.js"), "utf8") + fs.readFileSync(path.join(STATIC, "r1qr.js"), "utf8");
  for (const bad of ["localStorage", "sessionStorage", "indexedDB", "console.", "location.hash", "history.", "innerHTML"]) {
    assert.ok(!src.includes(bad), `${bad} in app.js/r1qr.js`);
  }
});
