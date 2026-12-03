// Tests für die R1-Creation (clients/r1/app.js, Spec 028 B) ohne Browser und ohne Gerät:
// Attrappen für DOM, fetch und die Ereignisse des R1 (sideClick, scrollUp/scrollDown, longPress…).
// Spec 042: mit Antwortkopf X-PDC-Format: tiles-1 zeichnet die Creation Tile-Raster (Golden-Raster aus
// server/tileraster/tests/golden), ohne ihn weiter mit render.js (Rückfall, alle älteren Tests hier).
// Start: node --test clients/r1/test/app.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ROOT = path.resolve(__dirname, "..", "..", "..");
const KEY = "pkd_r1test_abcdefghijklmnopqrstuvwxyz012345";
const { createImageBitmap: decodeBitmap, golden } = require(path.join(ROOT, "server", "web", "test", "fakes.js"));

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

// Hüllen wie vom Server (Vertrag § 3): Tageskarte als Basis, Rückfrage als Fenster
const base = { id: 7, key: "heute-2026-12-01", ansicht: "basis", r: golden("heute-r1-240x282") };
const frage = { id: 8, key: "frage-1", job: "j1", ansicht: "fenster", r: golden("frage-r1-240x282") };

async function start({ hash = "", stored = "", events, status = {}, net = { offline: false }, tiles = false, mic = null, bridge = false, config = null } = {}) {
  events = events || (tiles ? [base] : [day]);
  const headers = { get: (k) => (tiles && k.toLowerCase() === "x-pdc-format" ? "tiles-1" : null) };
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
  const pending = [];
  let wake = () => {};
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
    createImageBitmap: async (blob) => (blob.file.endsWith("pocket-table-8-16.png") ? decodeBitmap(blob) : pngSize(blob.file)),
    fetch: async (url, opts = {}) => {
      url = String(url);
      if (url.startsWith("gfx/")) {
        const file = path.join(ROOT, "assets", url.slice(4));
        return { ok: true, status: 200, text: async () => fs.readFileSync(file, "utf8"),
          json: async () => JSON.parse(fs.readFileSync(file, "utf8")), blob: async () => ({ file }) };
      }
      calls.push(["fetch", url, opts]);
      if (url === "config.json") {   // Spec 046: Schalter des Servers
        return { ok: !!config, status: config ? 200 : 404, json: async () => config || {} };
      }
      if (net.offline && url.startsWith("/rec/")) throw new TypeError("Failed to fetch");
      const st = status[url.split("?")[0]] || 200;
      if (url.startsWith("/events")) {
        let sent = false;
        const read = () => {
          if (!sent) { sent = true; return Promise.resolve({ value: Buffer.from(sse), done: false }); }
          if (pending.length) return Promise.resolve({ value: pending.shift(), done: false });
          return new Promise((res) => { wake = () => { wake = () => {}; res({ value: pending.shift(), done: false }); }; });
        };
        return { ok: st === 200, status: st, headers, body: { getReader: () => ({ read }) } };
      }
      return { ok: st === 200, status: st, headers, json: async () => ({ ok: true, have: [], job: url === "/task-text" ? "tj1" : "j" }) };
    },
  };
  // Mikrofon-Attrappe: 48 kHz, jeder Block 4096 Samples
  const audio = { proc: null };
  // mic: optional { wait: true } → getUserMedia hängt, bis der Test mic.open() aufruft (R1 öffnet das Mikrofon langsam)
  sandbox.navigator = { mediaDevices: { getUserMedia: () => (mic && mic.wait
    ? new Promise((res) => { mic.open = () => res({ getTracks: () => [{ stop() {} }] }); })
    : Promise.resolve({ getTracks: () => [{ stop() {} }] })) } };
  sandbox.AudioContext = class {
    constructor() { this.sampleRate = 48000; this.destination = {}; }
    createMediaStreamSource() { return { connect() {} }; }
    createScriptProcessor() { audio.proc = { connect() {}, disconnect() {} }; return audio.proc; }
    get state() { return this.resumed ? "running" : "suspended"; }
    resume() { if (mic && mic.hangResume) return new Promise(() => {}); this.resumed = true; audio.resumed = true; return Promise.resolve(); }
    close() {}
  };
  // Spec 046: Sprachbrücke von rabbitOS (Attrappe zeichnet postMessage auf)
  const voice = [];
  if (bridge) sandbox.CreationVoiceHandler = { postMessage: (m) => voice.push(m) };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "render.js"), "utf8"), sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", "tiles.js"), "utf8"), sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "clients", "r1", "app.js"), "utf8"), sandbox);
  const settle = async () => { for (let i = 0; i < 30; i++) await new Promise((r) => setImmediate(r)); };
  await settle();
  const fire = async (ev) => { now += 1000; for (const fn of winListeners[ev] || []) fn(); await settle(); };
  const key = async (k) => { now += 1000; for (const fn of docListeners.keydown || []) fn({ key: k, preventDefault() {} }); await settle(); };
  const speak = (blocks) => { for (let i = 0; i < blocks; i++) audio.proc.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(4096).fill(0.25) } }); };
  const toSse = (list) => list.map((c) => `id: ${c.id}\nevent: card\ndata: ${JSON.stringify(c)}\n\n`).join("");
  const push = async (list) => { pending.push(Buffer.from(toSse(list))); wake(); await settle(); };
  const pushBestand = async (ids) => { pending.push(Buffer.from(`event: bestand\ndata: ${JSON.stringify({ ids })}\n\n`)); wake(); await settle(); };
  const tick = (ms) => { now += ms; };
  const plugin = async (d) => { sandbox.onPluginMessage(d); await settle(); };
  return { calls, els, storage, fire, key, settle, speak, net, push, pushBestand, sandbox, tick, voice, plugin,
    fetches: () => calls.filter((c) => c[0] === "fetch") };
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

// ---------- Spec 042: Tile-Raster ----------

const posts = (app) => app.fetches().filter((c) => c[1] === "/interaction").map((c) => JSON.parse(c[2].body));

test("tiles-1: Kopf gesendet, Seitentaste schickt f[0].a der Tageskarte", async () => {
  const app = await start({ stored: KEY, tiles: true });
  const ev = app.fetches().find((c) => c[1].startsWith("/events"));
  assert.equal(ev[2].headers["X-PDC-Format"], "tiles-1");
  assert.equal(ev[2].headers["X-PDC-Profil"], "r1-240x282");
  assert.equal(app.fetches().filter((c) => c[1].startsWith("/events")).length, 1, "kein Neuverbinden");
  await app.fire("sideClick");
  const [body] = posts(app);
  assert.deepEqual({ ...body, id: undefined }, { action: "check", item: "t1", card: 7, id: undefined });
  assert.match(body.id, /^[0-9a-f]{12}$/);
  assert.equal(JSON.parse(app.storage.get("pdc.r1.t.since")), 7);
});

test("tiles-1: Rad läuft innerhalb der Ziele um und wechselt nie die Karte", async () => {
  const app = await start({ stored: KEY, tiles: true });
  await app.fire("scrollUp");     // vom ersten Ziel nach oben → letztes (t3)
  await app.fire("sideClick");
  await app.fire("scrollDown");   // → wieder das erste
  await app.fire("scrollDown");   // → t2
  await app.fire("sideClick");
  assert.deepEqual(posts(app).map((b) => [b.card, b.item, b.action]), [[7, "t3", "check"], [7, "t2", "uncheck"]]);
});

test("tiles-1: Fenster: Auswahl schickt choose und schließt, Zurück-Ziel und Escape melden close (Spec 045)", async () => {
  const app = await start({ stored: KEY, tiles: true, events: [base, frage] });
  await app.fire("scrollDown");   // „Morgen früh“
  await app.fire("sideClick");
  assert.deepEqual(posts(app).map((b) => [b.card, b.action, b.value]), [[8, "choose", "morgen"]]);
  await app.fire("sideClick");    // Fenster zu: jetzt die Tageskarte
  assert.equal(posts(app)[1].card, 7);
  await app.push([{ ...frage, id: 9 }]);
  await app.fire("scrollUp");     // vom ersten Ziel nach oben → „Zurück“ (close)
  await app.fire("sideClick");
  assert.deepEqual([posts(app)[2].card, posts(app)[2].action], [9, "close"], "Schließen geht an den Server");
  assert.equal(posts(app).length, 3, "nach der Auswahl kein extra close");
  await app.push([{ ...frage, id: 10 }]);
  await app.key("Escape");
  await app.fire("sideClick");
  assert.deepEqual([posts(app)[3].card, posts(app)[3].action], [10, "close"]);
  assert.equal(posts(app)[4].card, 7, "Escape hat das Fenster geschlossen");
});

test("tiles-1: Zurück beendet ein Diktat, auch bei offenem Fenster", async () => {
  const app = await start({ stored: KEY, tiles: true, events: [base, frage] });
  await app.fire("longPressStart");
  app.speak(24);
  await app.key("Escape");
  const done = app.fetches().find((c) => c[1].endsWith("/done"));
  assert.ok(done, "Diktat beendet und abgelegt");
  await app.fire("sideClick");    // Fenster ist noch offen: erste Auswahl
  assert.deepEqual(posts(app).map((b) => b.value), ["ja"]);
});

test("tiles-1: neue Fassung der Tageskarte hält den Fokus auf demselben To-do", async () => {
  const app = await start({ stored: KEY, tiles: true });
  await app.fire("scrollDown");   // t2
  const neu = { ...base, id: 11, r: { ...base.r, f: [base.r.f[1], base.r.f[0], base.r.f[2]] } };
  await app.push([neu]);
  await app.fire("sideClick");
  assert.deepEqual(posts(app).map((b) => [b.card, b.item]), [[11, "t2"]]);
});

test("ohne Antwortkopf: Rückfall auf render.js mit eigenem Speicher", async () => {
  const app = await start({ stored: KEY });
  const evs = app.fetches().filter((c) => c[1].startsWith("/events"));
  assert.equal(evs[0][2].headers["X-PDC-Format"], "tiles-1", "zuerst neues Format gefragt");
  assert.equal(JSON.parse(app.storage.get("pdc.r1.mode")), "alt");
  assert.equal(JSON.parse(app.storage.get("pdc.r1.since")), 5);
  assert.equal(app.storage.get("pdc.r1.t.cards"), undefined);
});

test("Spec 044: Bestand im Strom verwirft gelöschte Karten (tiles-1 und alt)", async () => {
  const app = await start({ stored: KEY, tiles: true, events: [base, frage] });
  await app.pushBestand([7]);
  assert.deepEqual(JSON.parse(app.storage.get("pdc.r1.t.cards")).map((c) => c.id), [7]);
  await app.fire("sideClick");    // Fenster weg: Seitentaste wirkt auf die Tageskarte
  assert.deepEqual(posts(app).map((b) => b.card), [7]);
  const alt = await start({ stored: KEY, events: [day, { id: 6, v: 1, title: "Frage", key: "f", elements: [] }] });
  await alt.pushBestand([6]);
  assert.deepEqual(JSON.parse(alt.storage.get("pdc.r1.cards")).map((c) => c.id), [6]);
});

test("Spec 044: 410 verwirft die Karte, keine Wiederholung", async () => {
  const app = await start({ stored: KEY, tiles: true, status: { "/interaction": 410 } });
  await app.fire("sideClick");
  assert.equal(posts(app).length, 1);
  assert.deepEqual(JSON.parse(app.storage.get("pdc.r1.t.cards")), []);
});

// ---------- Fix 03.12.: Diktat startet sichtbar und rastet ein ----------

const doneOf = (app) => app.fetches().find((c) => c[1].endsWith("/done"));

test("Fix 03.12.: Loslassen, bevor das Mikrofon offen ist: Diktat rastet ein, Klick beendet und speichert", async () => {
  const mic = { wait: true };
  const app = await start({ stored: KEY, tiles: true, mic });
  await app.fire("longPressStart");
  await app.fire("longPressEnd");             // R1-System schickt das Loslassen, bevor getUserMedia fertig ist
  mic.open();
  await app.settle();
  app.speak(24);
  assert.equal(doneOf(app), undefined, "läuft noch (eingerastet)");
  await app.fire("sideClick");                // Klick beendet
  const done = doneOf(app);
  assert.ok(done, "Diktat abgelegt und gesendet");
  const client = JSON.parse(done[2].body).client;
  assert.equal(client.latch, true);
  assert.equal(client.got_ms, 2048);
});

test("Fix 03.12.: sehr kurzer Druck rastet ein, zweiter langer Druck beendet", async () => {
  const app = await start({ stored: KEY, tiles: true });
  await app.fire("longPressStart");
  app.tick(-900);                             // longPressEnd nach 100 ms
  await app.fire("longPressEnd");
  app.speak(24);
  assert.equal(doneOf(app), undefined);
  await app.fire("longPressStart");
  assert.ok(doneOf(app), "zweiter langer Druck beendet und speichert");
});

test("Fix 03.12.: normaler langer Druck wie bisher: Loslassen beendet", async () => {
  const app = await start({ stored: KEY, tiles: true });
  await app.fire("longPressStart");
  app.speak(24);
  app.tick(1000);
  await app.fire("longPressEnd");
  const done = doneOf(app);
  assert.ok(done);
  assert.equal(JSON.parse(done[2].body).client.latch, false);
});

test("Fix 03.12.: hängender Start blockiert nicht: nach 6 s beginnt ein neuer langer Druck neu", async () => {
  const mic = { wait: true };
  const app = await start({ stored: KEY, tiles: true, mic });
  await app.fire("longPressStart");           // Mikrofon kommt nie (Wächter-Zeitgeber läuft hier nicht)
  app.tick(7000);
  const first = mic.open;
  await app.fire("longPressStart");
  assert.notEqual(mic.open, first, "neuer Versuch fragt das Mikrofon erneut an");
});

// ---------- Fix 03.12. (2): resume() hängt, Wächter über die ganze Startphase, Diagnose ----------

test("Fix 03.12. (2): hängendes AudioContext.resume() blockiert nicht, Diktat läuft und wird gesendet", async () => {
  const app = await start({ stored: KEY, tiles: true, mic: { hangResume: true } });
  await app.fire("longPressStart");
  await new Promise((r) => setTimeout(r, 600));   // RESUME_MS (echter Zeitgeber)
  await app.settle();
  app.speak(24);
  app.tick(1000);
  await app.fire("longPressEnd");
  const done = doneOf(app);
  assert.ok(done, "Aufnahme trotz hängendem resume() abgelegt");
  assert.equal(JSON.parse(done[2].body).client.state, "suspended");
});

test("Fix 03.12. (2): Mikrofon kommt nie: Wächter bricht nach 5 s mit Meldung ab und schickt Diagnose", async () => {
  const mic = { wait: true };
  const app = await start({ stored: KEY, tiles: true, mic });
  const timers = [];
  const real = app.sandbox.setTimeout;
  app.sandbox.setTimeout = (fn, ms) => { if (ms === 5000) { timers.push(fn); return 0; } return real(fn, ms); };
  await app.fire("longPressStart");
  assert.equal(timers.length, 1, "Wächter gesetzt");
  timers[0]();
  await app.settle();
  const diag = app.fetches().find((c) => c[1] === "/rec/diag");
  assert.ok(diag, "Diagnose an den Server");
  const body = JSON.parse(diag[2].body);
  assert.equal(body.why, "timeout");
  assert.equal(body.stage, "gum");
  assert.equal(diag[2].headers["X-Token"], KEY);
});

// ---------- Spec 046: Diktat über die Sprachbrücke von rabbitOS ----------

const texts = (app) => app.fetches().filter((c) => c[1] === "/task-text");
const gum = (app) => { let n = 0; const orig = app.sandbox.navigator.mediaDevices.getUserMedia;
  app.sandbox.navigator.mediaDevices.getUserMedia = (...a) => { n++; return orig(...a); }; return () => n; };

test("Spec 046: langer Druck startet und stoppt die Brücke, Text geht an /task-text, kein getUserMedia", async () => {
  const app = await start({ stored: KEY, tiles: true, bridge: true });
  const gums = gum(app);
  await app.fire("longPressStart");
  assert.deepEqual(app.voice, ["start"]);
  await app.plugin({ type: "sttStarted" });
  await app.fire("longPressEnd");
  assert.deepEqual(app.voice, ["start", "stop"]);
  await app.plugin(JSON.stringify({ type: "sttEnded", transcript: "  Milch kaufen  " }));
  const [post] = texts(app);
  assert.ok(post, "Text gesendet");
  assert.equal(post[2].body, "Milch kaufen");
  assert.equal(post[2].method, "POST");
  assert.equal(post[2].headers["X-Token"], KEY);
  assert.match(post[2].headers["Content-Type"], /^text\/plain/);
  assert.equal(gums(), 0, "getUserMedia nie aufgerufen");
  assert.equal(app.fetches().filter((c) => c[1].startsWith("/rec/") && c[1] !== "/rec/diag").length, 0, "kein Ton-Upload");
  await app.plugin({ type: "sttEnded", transcript: "Milch kaufen" });
  assert.equal(texts(app).length, 1, "doppeltes sttEnded ignoriert");
  // Nachtrag 046: Diagnose nennt den Weg, die Länge, nie den Text
  const diags = app.fetches().filter((c) => c[1] === "/rec/diag").map((c) => JSON.parse(c[2].body));
  assert.equal(diags.length, 1);
  assert.equal(diags[0].why, "stt_ok");
  assert.equal(diags[0].weg, "bruecke");
  assert.equal(diags[0].chars, 12);
  assert.ok(!JSON.stringify(diags[0]).includes("Milch"));
  assert.ok(Object.keys(diags[0]).length <= 8);
});

test("Spec 046: Nachricht in data als JSON-Text; Klick beendet das Zuhören; leerer Text sendet nichts", async () => {
  const app = await start({ stored: KEY, tiles: true, bridge: true });
  await app.fire("longPressStart");
  await app.fire("sideClick");                 // longPressEnd kommt nicht: Klick stoppt
  assert.deepEqual(app.voice, ["start", "stop"]);
  assert.equal(posts(app).length, 0, "Klick hat nichts abgehakt");
  await app.plugin({ data: JSON.stringify({ type: "sttEnded", transcript: "Termin morgen" }) });
  assert.deepEqual(texts(app).map((c) => c[2].body), ["Termin morgen"]);
  await app.fire("longPressStart");
  await app.fire("longPressEnd");
  await app.plugin({ type: "sttEnded", transcript: "   " });
  assert.equal(texts(app).length, 1, "leerer Text: nichts gesendet");
  await app.plugin("kein json");               // kaputte Nachricht: kein Absturz
});

test("Spec 046: keine Antwort binnen 12 s: Meldung und Diagnose stt_timeout", async () => {
  const app = await start({ stored: KEY, tiles: true, bridge: true });
  const timers = [];
  const real = app.sandbox.setTimeout;
  app.sandbox.setTimeout = (fn, ms) => { if (ms === 12000) { timers.push(fn); return 0; } return real(fn, ms); };
  await app.fire("longPressStart");
  app.tick(2000);
  await app.fire("longPressEnd");
  assert.equal(timers.length, 1, "Wächter gesetzt");
  timers[0]();
  await app.settle();
  const diag = app.fetches().find((c) => c[1] === "/rec/diag");
  assert.ok(diag, "Diagnose an den Server");
  const body = JSON.parse(diag[2].body);
  assert.equal(body.why, "stt_timeout");
  assert.equal(body.weg, "bruecke");
  assert.ok(Object.keys(body).length <= 8 && Object.keys(body).every((k) => /^[a-z_]+$/.test(k)));
  assert.ok(Object.values(body).every((v) => typeof v !== "boolean"));
  await app.plugin({ type: "sttEnded", transcript: "zu spät" });
  assert.equal(texts(app).length, 0, "spätes sttEnded nach Abbruch ignoriert");
  await app.fire("longPressStart");            // neuer Versuch geht wieder
  assert.deepEqual(app.voice, ["start", "stop", "start"]);
});

test("Spec 046: Schalter aus: langer Druck nimmt nichts auf", async () => {
  const app = await start({ stored: KEY, tiles: true, bridge: true, config: { stt: "aus" } });
  const gums = gum(app);
  assert.ok(app.fetches().some((c) => c[1] === "config.json"), "Schalter abgefragt");
  await app.fire("longPressStart");
  await app.fire("longPressEnd");
  assert.deepEqual(app.voice, []);
  assert.equal(gums(), 0);
  assert.equal(texts(app).length, 0);
});

test("Spec 046: ohne Brücke Rückfall auf getUserMedia (Ton-Upload wie bisher)", async () => {
  const app = await start({ stored: KEY, tiles: true, config: { stt: "rabbit" } });
  const gums = gum(app);
  await app.fire("longPressStart");
  app.speak(24);
  app.tick(1000);
  await app.fire("longPressEnd");
  assert.equal(gums(), 1);
  assert.ok(doneOf(app), "Aufnahme hochgeladen");
  assert.equal(texts(app).length, 0);
});
