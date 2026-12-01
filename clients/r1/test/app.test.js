// Tests für die R1-Creation (clients/r1/app.js, Spec 028 B) ohne Browser und ohne Gerät:
// Attrappen für DOM, fetch und die Ereignisse des R1 (sideClick, scrollUp/scrollDown, longPress…).
// Start: node --test clients/r1/test/app.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "..", "..", "..");
const KEY = "pkd_r1test_abcdefghijklmnopqrstuvwxyz012345";

function fakeCanvas() {
  const noop = () => {};
  const ctx = new Proxy({}, {
    get: (t, k) => (k in t ? t[k] : k === "getImageData" || k === "createImageData"
      ? (x, y, w, h) => ({ data: new Uint8ClampedArray((w || x) * (h || y) * 4) }) : noop),
    set: (t, k, v) => { t[k] = v; return true; },
  });
  const listeners = {};
  return {
    width: 240, height: 282, style: {}, getContext: () => ctx,
    addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 240, height: 282 }),
    focus: noop, listeners,
  };
}

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { width: b.readUInt32BE(16), height: b.readUInt32BE(20) };
}

const day = {
  id: 5, v: 1, layout: "day", title: "Heute", kind: "status", key: "heute-2026-12-01",
  day: { date: "2026-12-01", phase: "abend", events: [{ time: "18:00", s: "Training" }],
    todos: [{ id: "t1", s: "Brot kaufen", done: false }, { id: "t2", s: "Mail", done: true }], more: 0,
    cal: { d: 1, wd: "DI", mon: "DEZ", days: [30, 1, 2, 3, 4, 5, 6], today: 1 } },
  elements: [{ t: "text", s: "Rückfall" }],
};

async function start({ hash = "", stored = "", events = [day], status = {}, net = { offline: false } } = {}) {
  const calls = [];
  const winListeners = {}, docListeners = {};
  const els = {
    screen: fakeCanvas(),
    "key-form": { hidden: true, addEventListener: (ev, fn) => { els["key-form"].submit = fn; } },
    key: { value: "", tagName: "INPUT" },
    "key-msg": { textContent: "" },
  };
  const storage = new Map(stored ? [["pdc.r1.key", JSON.stringify(stored)]] : []);
  let now = 1_000_000;
  class FakeDate extends Date { static now() { return now; } }
  const sse = events.map((c) => `id: ${c.id}\nevent: card\ndata: ${JSON.stringify(c)}\n\n`).join("");
  const sandbox = {
    console, URLSearchParams, TextDecoder, Uint8Array, Float32Array, DataView, ArrayBuffer, Math, JSON, Promise,
    Date: FakeDate,
    setTimeout: (fn, ms) => (ms && ms >= 1000 ? 0 : setTimeout(fn, ms)), setInterval: () => 0, clearInterval: () => {}, clearTimeout: () => {},
    crypto: { getRandomValues: (a) => { for (let i = 0; i < a.length; i++) a[i] = (i * 37 + 11) & 255; return a; } },
    atob: (s) => Buffer.from(s, "base64").toString("binary"), btoa: (s) => Buffer.from(s, "binary").toString("base64"),
    localStorage: {
      getItem: (k) => (storage.has(k) ? storage.get(k) : null),
      setItem: (k, v) => storage.set(k, String(v)), removeItem: (k) => storage.delete(k),
    },
    location: { hash, pathname: "/r1/", search: "" },
    history: { replaceState: (s, t, url) => { sandbox.location.hash = ""; calls.push(["replaceState", url]); } },
    innerWidth: 240, innerHeight: 282,
    addEventListener: (ev, fn) => { (winListeners[ev] = winListeners[ev] || []).push(fn); },
    document: {
      getElementById: (id) => els[id],
      addEventListener: (ev, fn) => { (docListeners[ev] = docListeners[ev] || []).push(fn); },
      createElement: () => fakeCanvas(),
      activeElement: null,
    },
    createImageBitmap: async (blob) => pngSize(blob.file),
    fetch: async (url, opts = {}) => {
      url = String(url);
      if (url.startsWith("gfx/")) {
        const file = path.join(ROOT, "assets", url.slice(4));
        return { ok: true, status: 200, text: async () => fs.readFileSync(file, "utf8"), blob: async () => ({ file }) };
      }
      calls.push(["fetch", url, opts]);
      if (net.offline && url.startsWith("/rec/")) throw new TypeError("Failed to fetch");
      const st = status[url.split("?")[0]] || 200;
      if (url.startsWith("/events")) {
        let sent = false;
        return { ok: st === 200, status: st, body: { getReader: () => ({ read: () => (sent ? new Promise(() => {})
          : (sent = true, Promise.resolve({ value: Buffer.from(sse), done: false }))) }) } };
      }
      return { ok: st === 200, status: st, json: async () => ({ ok: true, have: [], job: "j" }) };
    },
  };
  // Mikrofon-Attrappe: 48 kHz, jeder Block 4096 Samples
  const audio = { proc: null };
  sandbox.navigator = { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [{ stop() {} }] }) } };
  sandbox.AudioContext = class {
    constructor() { this.sampleRate = 48000; this.destination = {}; }
    createMediaStreamSource() { return { connect() {} }; }
    createScriptProcessor() { audio.proc = { connect() {}, disconnect() {} }; return audio.proc; }
    get state() { return this.resumed ? "running" : "suspended"; }
    async resume() { this.resumed = true; audio.resumed = true; }
    close() {}
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "render.js"), "utf8"), sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "clients", "r1", "app.js"), "utf8"), sandbox);
  const settle = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setImmediate(r)); };
  await settle();
  const fire = async (ev) => { now += 1000; for (const fn of winListeners[ev] || []) fn(); await settle(); };
  const key = async (k) => { now += 1000; for (const fn of docListeners.keydown || []) fn({ key: k, preventDefault() {} }); await settle(); };
  const speak = (blocks) => { for (let i = 0; i < blocks; i++) audio.proc.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(4096).fill(0.25) } }); };
  return { calls, els, storage, fire, key, settle, speak, net, fetches: () => calls.filter((c) => c[0] === "fetch") };
}

test("Schlüssel aus dem Fragment: gespeichert, aus der Adresse entfernt, nur als Kopfzeile gesendet", async () => {
  const app = await start({ hash: `#k=${KEY}` });
  assert.ok(app.calls.some((c) => c[0] === "replaceState" && c[1] === "/r1/"), "Fragment entfernt");
  assert.equal(JSON.parse(app.storage.get("pdc.r1.key")), KEY);
  const ev = app.fetches().find((c) => c[1].startsWith("/events"));
  assert.ok(ev, "Push-Strom geöffnet");
  assert.equal(ev[2].headers["X-Token"], KEY);
  for (const c of app.fetches()) assert.ok(!c[1].includes(KEY), `Schlüssel nie in der URL: ${c[1]}`);
  assert.equal(app.els["key-form"].hidden, true);
});

test("ohne Schlüssel: Eingabe, kein Abruf", async () => {
  const app = await start();
  assert.equal(app.els["key-form"].hidden, false);
  assert.equal(app.fetches().length, 0);
  app.els.key.value = "kein-schluessel";
  await app.els["key-form"].submit({ preventDefault() {} });
  assert.match(app.els["key-msg"].textContent, /kein Geräteschlüssel/);
  app.els.key.value = KEY;
  await app.els["key-form"].submit({ preventDefault() {} });
  await app.settle();
  assert.equal(app.els["key-form"].hidden, true);
  assert.ok(app.fetches().some((c) => c[1].startsWith("/events")));
});

test("Seitentaste zweimal hakt den fokussierten To-do ab (gleiche API wie Web und Playdate)", async () => {
  const app = await start({ stored: KEY });
  await app.fire("sideClick");   // Aktionen öffnen
  await app.fire("sideClick");   // „Abhaken: Brot kaufen“ bestätigen
  const post = app.fetches().find((c) => c[1] === "/interaction");
  assert.ok(post, "Interaktion gesendet");
  const body = JSON.parse(post[2].body);
  assert.equal(body.card, 5);
  assert.equal(body.action, "check");
  assert.equal(body.item, "t1");
  assert.match(body.id, /^[0-9a-f]{12}$/);
  assert.equal(post[2].headers["X-Token"], KEY);
});

test("Rad wählt den nächsten Eintrag; „Zurück“ im Overlay sendet nichts", async () => {
  const app = await start({ stored: KEY });
  await app.fire("scrollDown");  // Fokus auf t2 (erledigt)
  await app.fire("sideClick");
  await app.fire("sideClick");
  let post = app.fetches().filter((c) => c[1] === "/interaction");
  assert.equal(JSON.parse(post[0][2].body).action, "uncheck");
  await app.fire("sideClick");   // Overlay öffnen: [Wieder offen, Zurück]
  await app.fire("scrollDown");  // Zurück
  await app.fire("sideClick");
  post = app.fetches().filter((c) => c[1] === "/interaction");
  assert.equal(post.length, 1, "Zurück schließt nur");
});

test("Desktop-Ersatz: Pfeile und Enter wie Rad und Taste", async () => {
  const app = await start({ stored: KEY });
  await app.key("ArrowDown");
  await app.key("ArrowUp");
  await app.key("Enter");
  await app.key("Enter");
  const post = app.fetches().find((c) => c[1] === "/interaction");
  assert.equal(JSON.parse(post[2].body).item, "t1");
});

test("gesperrter Schlüssel (401): Eingabe erscheint wieder", async () => {
  const app = await start({ stored: KEY, status: { "/events": 401 } });
  assert.equal(app.els["key-form"].hidden, false);
  assert.match(app.els["key-msg"].textContent, /gesperrt/);
});

test("Diktat offline: bleibt im Puffer, geht bei „online“ raus (16 kHz s16le, Chunks, done)", async () => {
  const net = { offline: true };
  const app = await start({ stored: KEY, net });
  await app.fire("longPressStart");
  app.speak(24);                       // 24 × 4096 Samples bei 48 kHz ≈ 2 s → 32768 Samples bei 16 kHz
  await app.fire("longPressEnd");
  // erster Versuch scheitert (kein Netz): Aufnahme bleibt im Puffer, kein Chunk ging raus
  assert.equal(app.fetches().filter((c) => c[1].startsWith("/rec/") && c[2].method === "PUT").length, 0);
  net.offline = false;
  await app.fire("online");
  const rec = app.fetches().filter((c) => c[1].startsWith("/rec/"));
  const puts = rec.filter((c) => c[2].method === "PUT");
  assert.equal(puts.length, 2, "65536 Byte in zwei Chunks zu 32 KiB");
  assert.ok(puts.every((c) => c[2].headers["X-Token"] === KEY));
  const done = rec.find((c) => c[1].endsWith("/done"));
  const body = JSON.parse(done[2].body);
  assert.deepEqual({ ...body, client: undefined }, { rate: 16000, chunks: 2, format: "s16le", client: undefined });
  assert.equal(body.client.rate, 48000);
  assert.equal(body.client.got_ms, 2048);   // 24 × 4096 Samples bei 48 kHz
  const ids = new Set(rec.map((c) => c[1].split("/")[2]));
  assert.equal(ids.size, 1, "eine Aufnahme-ID für alle Versuche");
});

test("Rad läuft oben um, statt die Karte zu wechseln (Nachtrag 01.12.)", async () => {
  const app = await start({ stored: KEY });
  await app.fire("scrollUp");    // vom ersten Eintrag nach oben → letzter Eintrag derselben Karte
  await app.fire("sideClick");
  await app.fire("sideClick");
  const post = app.fetches().filter((c) => c[1] === "/interaction");
  assert.equal(post.length, 1);
  const body = JSON.parse(post[0][2].body);
  assert.equal(body.card, 5, "dieselbe Karte");
  assert.equal(body.item, "t2");
});
