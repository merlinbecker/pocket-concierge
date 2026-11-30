// Tests für den Formularentwurf der Broker-Seite (Spec 018, Nachtrag 2026-11-30) ohne Browser.
// Kern: Geheime Felder (type=password usw.) landen nie im Speicher und werden nie wieder eingesetzt.
// Start: node --test broker/tests/js/draft.test.js
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const STATIC = path.resolve(__dirname, "..", "..", "pocket_broker", "static");
const Draft = require(path.join(STATIC, "draft.js"));

function input(id, type, value, attrs) {
  const a = attrs || {};
  return { id, type, value, checked: false, hasAttribute: (n) => Object.prototype.hasOwnProperty.call(a, n) };
}

function form(id, inputs) {
  return { id, querySelectorAll: () => inputs };
}

function memoryStorage() {
  const items = new Map();
  return {
    items,
    setItem: (k, v) => items.set(k, String(v)),
    getItem: (k) => (items.has(k) ? items.get(k) : null),
    removeItem: (k) => items.delete(k),
  };
}

const TOKEN = "tok_GEHEIM_1234567890";

function httpForm() {
  const replace = input("http-replace", "checkbox", "on"); replace.checked = true;
  return form("form-http", [
    input("http-name", "text", "bilderrahmen"),
    input("http-base", "text", "https://frame.example"),
    input("http-paths", "textarea", "/api/x\n/api/y"),
    input("http-value", "password", TOKEN),
    input("extra-secret", "text", "auch-geheim", { "data-secret": "" }),
    input("", "text", "ohne-id"),
    input("csrf", "hidden", "csrf-wert"),
    replace,
  ]);
}

test("collect lässt geheime Felder aus", () => {
  const d = Draft.collect(httpForm(), { svcKeys: ["PDC_GITHUB_CLIENT_ID"] });
  assert.equal(d.form, "form-http");
  assert.deepEqual(d.fields, { "http-name": "bilderrahmen", "http-base": "https://frame.example",
    "http-paths": "/api/x\n/api/y", "http-replace": true });
  assert.ok(!JSON.stringify(d).includes(TOKEN));
});

test("save schreibt den Wert nie in den Speicher", () => {
  const st = memoryStorage();
  assert.ok(Draft.save(st, Draft.collect(httpForm()), 1000));
  const raw = st.getItem(Draft.KEY);
  assert.ok(raw.includes("bilderrahmen"));
  for (const bad of [TOKEN, "auch-geheim", "csrf-wert", "ohne-id"]) assert.ok(!raw.includes(bad), bad);
});

test("take liest einmal und verwirft Altes", () => {
  const st = memoryStorage();
  Draft.save(st, Draft.collect(httpForm()), 1000);
  assert.equal(Draft.take(st, 2000).fields["http-name"], "bilderrahmen");
  assert.equal(Draft.take(st, 2000), null);
  Draft.save(st, Draft.collect(httpForm()), 1000);
  assert.equal(Draft.take(st, 1000 + Draft.MAX_AGE_MS + 1), null);
  st.setItem(Draft.KEY, "{kaputt");
  assert.equal(Draft.take(st, 2000), null);
});

test("apply setzt Felder ein, geheime nie (auch bei manipuliertem Entwurf)", () => {
  const f = form("form-http", [input("http-name", "text", ""), input("http-value", "password", ""),
    input("http-replace", "checkbox", "on")]);
  Draft.apply(f, { form: "form-http", fields: { "http-name": "neu", "http-value": "eingeschleust", "http-replace": true } });
  const [name, value, replace] = f.querySelectorAll();
  assert.equal(name.value, "neu");
  assert.equal(value.value, "");
  assert.equal(replace.checked, true);
});

test("Speicherfehler (privates Fenster) bricht nichts", () => {
  const broken = { setItem() { throw new Error("voll"); }, getItem() { throw new Error("aus"); }, removeItem() {} };
  assert.equal(Draft.save(broken, { form: "x", fields: {} }), false);
  assert.equal(Draft.take(broken), null);
});

test("Seite: alle Felder für geheime Werte sind type=password", () => {
  const html = fs.readFileSync(path.join(STATIC, "index.html"), "utf8");
  for (const id of ["http-value", "unseal-key", "init-key-check"]) {
    const m = html.match(new RegExp(`<input id="${id}"[^>]*>`));
    assert.ok(m && /type="password"/.test(m[0]), id);
  }
  const app = fs.readFileSync(path.join(STATIC, "app.js"), "utf8");
  assert.match(app, /v\.type = "password"; v\.autocomplete = "new-password"; v\.placeholder = "Wert"; v\.className = "svc-val";/);
  // Kein eigener Zugriff auf den Speicher an draft.js vorbei
  assert.ok(!/localStorage/.test(app));
  assert.ok(!/sessionStorage\.(setItem|getItem)/.test(app));
});
