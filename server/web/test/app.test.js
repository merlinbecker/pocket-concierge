// Tests für die Web-UI (server/web/app.js) mit Tile-Rastern (Spec 042) ohne Browser: Attrappen für DOM,
// Sitzung und Push-Strom. Geprüft wird die Bedienung (A/Enter, Klick, B/Escape) und der Rückfall auf
// render.js, wenn der Server den Antwortkopf X-PDC-Format nicht kennt. Start: node --test server/web/test/app.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { ROOT, fakeCanvas, assetFetch, createImageBitmap, golden } = require("./fakes");

const base = { id: 21, key: "heute-2026-12-01", ansicht: "basis", r: golden("heute-playdate-400x240") };
const frage = { id: 22, key: "frage-1", job: "j1", ansicht: "fenster", r: golden("frage-playdate-400x240") };

function element(tag) {
  const listeners = {};
  return {
    tagName: tag || "DIV", hidden: false, disabled: false, value: "", textContent: "", style: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    setAttribute() {}, focus() {}, blur() {}, listeners,
    addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
  };
}

async function start({ tiles = true, events = [base], search = "", bestand = null, interaction = 200, stored = null,
  job = "j1" } = {}) {
  const calls = [], storage = new Map(stored || []), docListeners = {}, log = [];
  const screen = Object.assign(fakeCanvas(null), { width: 400, height: 240, clientWidth: 400, clientHeight: 240, clientLeft: 0, clientTop: 0, classList: { toggle() {} } });
  const els = new Proxy({ screen, window: Object.assign(fakeCanvas(null), { classList: { toggle() {} } }),
    "screen-wrap": Object.assign(element(), { clientWidth: 408, clientHeight: 248 }), text: element("INPUT"), panel: Object.assign(element(), { hidden: true }) }, {
    get: (t, k) => (k in t ? t[k] : (t[k] = element())),
  });
  const headers = { get: (k) => (tiles && k.toLowerCase() === "x-pdc-format" ? "tiles-1" : null) };
  const sse = events.map((c) => `id: ${c.id}\nevent: card\ndata: ${JSON.stringify(c)}\n\n`).join("") +
    (bestand ? `event: bestand\ndata: ${JSON.stringify({ ids: bestand })}\n\n` : "");
  const gfx = assetFetch("gfx/");
  const sandbox = {
    console, URLSearchParams, TextDecoder, Uint8Array, Uint8ClampedArray, Math, JSON, Promise, Date,
    setTimeout: (fn, ms) => (ms && ms >= 1000 ? 0 : setTimeout(fn, ms)), clearTimeout: () => {}, setInterval: () => 0, clearInterval: () => {},
    crypto: { getRandomValues: (a) => { for (let i = 0; i < a.length; i++) a[i] = (i * 13 + 5) & 255; return a; } },
    localStorage: { getItem: (k) => (storage.has(k) ? storage.get(k) : null), setItem: (k, v) => storage.set(k, String(v)), removeItem: (k) => storage.delete(k) },
    sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    location: { search, pathname: "/concierge/", replace() {} },
    isSecureContext: false, devicePixelRatio: 1, navigator: {},
    addEventListener() {},
    document: {
      getElementById: (id) => els[id], activeElement: null, body: element("BODY"),
      createElement: () => fakeCanvas(log),
      addEventListener: (ev, fn) => { (docListeners[ev] = docListeners[ev] || []).push(fn); },
    },
    createImageBitmap,
    fetch: async (url, opts = {}) => {
      url = String(url);
      if (url.startsWith("gfx/tilemap/pocket")) return gfx(url, opts);
      if (url.startsWith("gfx/")) return { ok: false, status: 404 };
      calls.push([url, opts]);
      if (url === "/auth/session") return { ok: true, status: 200, json: async () => ({ csrf: "c" }) };
      if (url.startsWith("api/events")) {
        let sent = false;
        return { ok: true, status: 200, headers, body: { getReader: () => ({ read: () => (sent ? new Promise(() => {})
          : (sent = true, Promise.resolve({ value: Buffer.from(sse), done: false }))) }) } };
      }
      if (url === "api/task-text") return { ok: true, status: 200, headers, json: async () => ({ job }) };
      if (url === "api/interaction" && interaction !== 200) return { ok: false, status: interaction, headers, json: async () => ({}) };
      return { ok: true, status: 200, headers, json: async () => ({ ok: true }) };
    },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  for (const f of ["render.js", "tiles.js", "app.js"]) vm.runInContext(fs.readFileSync(path.join(ROOT, "server", "web", f), "utf8"), sandbox);
  const settle = async () => { for (let i = 0; i < 40; i++) await new Promise((r) => setImmediate(r)); };
  await settle();
  const key = async (k) => { for (const fn of docListeners.keydown || []) fn({ key: k, preventDefault() {} }); await settle(); };
  const click = async (x, y) => { for (const fn of screen.listeners.click || []) fn({ clientX: x, clientY: y }); await settle(); };
  const posts = () => calls.filter((c) => c[0] === "api/interaction").map((c) => JSON.parse(c[1].body));
  // Texteingabe im Formular absenden (Spec 051: macht job der Antwort zur eigenen Kennung)
  const type = async (t) => { els.text.value = t; for (const fn of els["text-form"].listeners.submit || []) fn({ preventDefault() {} }); await settle(); };
  return { calls, storage, key, click, posts, els, type };
}

test("Abruf mit X-PDC-Format: tiles-1; A schickt f[0].a mit Karte und ID", async () => {
  const app = await start();
  const ev = app.calls.find((c) => c[0].startsWith("api/events"));
  assert.equal(ev[1].headers["X-PDC-Format"], "tiles-1");
  assert.equal(ev[1].headers["X-PDC-Profil"], undefined, "Profil nur mit ?profile=");
  await app.key("a");
  await app.key("ArrowDown");
  await app.key("Enter");
  const [p1, p2] = app.posts();
  assert.deepEqual({ ...p1, id: 0 }, { action: "check", item: "t1", card: 21, id: 0 });
  assert.deepEqual([p2.action, p2.item], ["uncheck", "t2"]);
  assert.match(p1.id, /^[0-9a-f]{12}$/);
});

test("Klick auf ein Fokusziel sendet dessen Interaktion", async () => {
  const app = await start();
  const f = base.r.f[2];
  await app.click(200, f.y * 16 + 8);
  assert.deepEqual(app.posts().map((p) => p.item), ["t3"]);
  await app.click(200, 8);         // Kopf: kein Ziel
  assert.equal(app.posts().length, 1);
});

test("Fenster: Enter wählt und schließt, B schließt ohne Senden", async () => {
  const app = await start({ events: [base, frage] });
  await app.type("Frage von hier");
  await app.key("ArrowDown");
  await app.key("Enter");
  assert.deepEqual(app.posts().map((p) => [p.card, p.action, p.value]), [[22, "choose", "morgen"]]);
  await app.key("Enter");          // jetzt die Tageskarte
  assert.equal(app.posts()[1].card, 21);
});

test("B bzw. Escape schließt das Fenster", async () => {
  const app = await start({ events: [base, frage] });
  await app.type("Frage von hier");
  await app.key("Escape");
  await app.key("a");
  assert.deepEqual(app.posts().map((p) => [p.card, p.action]).slice(0, 1), [[22, "close"]]);   // Spec 045: an den Server
  assert.deepEqual(app.posts().slice(1).map((p) => p.card), [21]);
});

test("Vorschau ?profile=r1 schickt X-PDC-Profil", async () => {
  const app = await start({ search: "?profile=r1" });
  const ev = app.calls.find((c) => c[0].startsWith("api/events"));
  assert.equal(ev[1].headers["X-PDC-Profil"], "r1-240x282");
});

test("ohne Antwortkopf: Rückfall auf render.js (altes Format, eigener Speicher)", async () => {
  const day = { id: 5, v: 1, layout: "day", title: "Heute", key: "heute-x", day: { date: "2026-12-01", events: [], todos: [] }, elements: [] };
  const app = await start({ tiles: false, events: [day] });
  const evs = app.calls.filter((c) => c[0].startsWith("api/events"));
  assert.ok(evs.length >= 2, "nach dem Wechsel neu verbunden");
  assert.equal(JSON.parse(app.storage.get("pdc.mode")), "alt");
  assert.equal(JSON.parse(app.storage.get("pdc.since")), 5);
  assert.equal(app.storage.get("pdc.t.cards"), undefined);
});

test("Spec 044: Bestand im Strom verwirft Karten, die der Server nicht mehr hat", async () => {
  const app = await start({ events: [base, frage], bestand: [21] });
  const kept = JSON.parse(app.storage.get("pdc.t.cards")).map((c) => c.id);
  assert.deepEqual(kept, [21]);
  await app.key("a");                // Fenster ist weg: A wirkt auf die Tageskarte
  assert.deepEqual(app.posts().map((p) => p.card), [21]);
});

test("Spec 044: 410 auf eine Interaktion verwirft die Karte und wiederholt nicht", async () => {
  const app = await start({ events: [base], interaction: 410 });
  await app.key("a");
  assert.equal(app.posts().length, 1, "keine Wiederholung");
  assert.deepEqual(JSON.parse(app.storage.get("pdc.t.cards")), []);
});

test("Spec 051: Laden zeigt nur die Tageskarte, auch mit Fenstern im Speicher und im ersten Abruf", async () => {
  const alt = { id: 9, key: "eingang-alt", job: "alt", ansicht: "fenster", r: frage.r };
  const app = await start({ events: [base, frage], stored: [["pdc.t.cards", JSON.stringify([alt, base])]] });
  assert.deepEqual(JSON.parse(app.storage.get("pdc.t.cards")).map((c) => c.id), [21], "Speicher nur mit Tageskarte");
  await app.key("a");                // kein Fenster offen: A wirkt auf die Tageskarte
  assert.deepEqual(app.posts().map((p) => p.card), [21]);
  await app.key("Escape");           // nichts zu schließen
  assert.equal(app.posts().filter((p) => p.action === "close").length, 0, "kein close für den Rückstau");
});

test("Spec 051: Fenster einer eigenen Eingabe erscheint, fremdes nicht", async () => {
  const quittung = { id: 23, key: "eingang-t1", job: "t1", ansicht: "fenster", r: frage.r };
  const fremd = { id: 24, key: "eingang-pd", job: "pd", ansicht: "fenster", r: frage.r };
  // Quittung kommt vor der Antwort von /task-text an: zurückgehalten, dann gezeigt
  const app = await start({ events: [base, quittung, fremd], job: "t1" });
  await app.key("Escape");
  assert.deepEqual(app.posts().map((p) => p.action), [], "vor der Eingabe kein Fenster");
  await app.type("Hallo");
  await app.key("Escape");
  assert.deepEqual(app.posts().map((p) => [p.card, p.action]), [[23, "close"]]);
  await app.key("Escape");           // das fremde Fenster ist nie erschienen
  assert.equal(app.posts().length, 1);
  assert.deepEqual(JSON.parse(app.storage.get("pdc.t.cards")).map((c) => c.id), [21]);
});
