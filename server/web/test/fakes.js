// Attrappen für die Tile-Tests (Spec 042) ohne Browser: Canvas, das drawImage-Aufrufe mitschreibt und
// Bilddaten hält, ein kleiner PNG-Decoder (Graustufen mit tRNS, wie die Tilemap pocket) und fetch auf assets/.
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");

const ROOT = path.resolve(__dirname, "..", "..", "..");

// PNG → {width, height, data: RGBA}; nur ohne Interlace, Graustufen (Typ 0) oder RGBA (Typ 6), 8 Bit
// bzw. Graustufen mit 1/2/4 Bit. Reicht für assets/tilemap/pocket-table-8-16.png.
function decodePng(file) {
  const b = fs.readFileSync(file);
  let off = 8, w = 0, h = 0, depth = 0, type = 0, trns = null;
  const idat = [];
  while (off < b.length) {
    const len = b.readUInt32BE(off), kind = b.toString("ascii", off + 4, off + 8), d = b.subarray(off + 8, off + 8 + len);
    if (kind === "IHDR") { w = d.readUInt32BE(0); h = d.readUInt32BE(4); depth = d[8]; type = d[9]; }
    else if (kind === "tRNS") trns = d;
    else if (kind === "IDAT") idat.push(d);
    off += 12 + len;
  }
  const ch = { 0: 1, 6: 4 }[type];
  if (!ch) throw new Error(`PNG-Typ ${type} nicht unterstützt`);
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = Math.ceil((w * ch * depth) / 8), bpp = Math.max(1, (ch * depth) / 8);
  const rows = [];
  let prev = Buffer.alloc(stride);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (stride + 1)], line = Buffer.from(raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1)));
    for (let i = 0; i < stride; i++) {
      const a = i >= bpp ? line[i - bpp] : 0, up = prev[i], c = i >= bpp ? prev[i - bpp] : 0;
      let v = line[i];
      if (f === 1) v += a;
      else if (f === 2) v += up;
      else if (f === 3) v += (a + up) >> 1;
      else if (f === 4) { const p = a + up - c, pa = Math.abs(p - a), pb = Math.abs(p - up), pc = Math.abs(p - c); v += pa <= pb && pa <= pc ? a : pb <= pc ? up : c; }
      line[i] = v & 255;
    }
    rows.push(line); prev = line;
  }
  const data = new Uint8ClampedArray(w * h * 4);
  const max = (1 << depth) - 1, clear = trns ? trns.readUInt16BE(0) : -1;
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const o = (y * w + x) * 4;
      if (type === 6) { data.set(rows[y].subarray(x * 4, x * 4 + 4), o); continue; }
      const bit = x * depth, s = (rows[y][bit >> 3] >> (8 - depth - (bit & 7))) & max;
      const g = Math.round((s * 255) / max);
      data[o] = data[o + 1] = data[o + 2] = g;
      data[o + 3] = s === clear ? 0 : 255;
    }
  }
  return { width: w, height: h, data };
}

// Canvas-Attrappe: drawImage wird mitgeschrieben (mit dem Quell-Canvas als erstem Wert);
// putImageData bzw. drawImage eines Bitmaps füllen die Bilddaten, getImageData liest sie.
let serial = 0;
function fakeCanvas(log) {
  const cv = { id: ++serial, width: 300, height: 150, style: {}, image: null, listeners: {} };
  const noop = () => {};
  const ctx = {
    fillStyle: "#000", font: "", imageSmoothingEnabled: true,
    fillRect(...a) { if (log) log.push(["fillRect", ...a]); },
    fillText(...a) { if (log) log.push(["fillText", ...a]); },
    drawImage(src, ...a) {
      if (src && src.bitmap) { cv.image = src.bitmap; return; }
      if (log) log.push(["drawImage", src, ...a]);
    },
    getImageData(x, y, w, h) {
      if (cv.image && cv.image.width === w && cv.image.height === h) return { data: cv.image.data };
      return { data: new Uint8ClampedArray(w * h * 4) };
    },
    createImageData(w, h) { return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }; },
    putImageData(img) { cv.image = img; },
    save: noop, restore: noop,
  };
  cv.getContext = () => ctx;
  cv.addEventListener = (ev, fn) => { (cv.listeners[ev] = cv.listeners[ev] || []).push(fn); };
  cv.getBoundingClientRect = () => ({ left: 0, top: 0, width: cv.width, height: cv.height });
  cv.focus = noop;
  return cv;
}

// fetch für gfx/… (assets/), JSON und Bild; createImageBitmap dekodiert das PNG
function assetFetch(prefix) {
  return async (url) => {
    const rel = String(url).replace(prefix, "");
    const file = path.join(ROOT, "assets", rel.split("?")[0]);
    if (!fs.existsSync(file)) return { ok: false, status: 404 };
    return {
      ok: true, status: 200,
      text: async () => fs.readFileSync(file, "utf8"),
      json: async () => JSON.parse(fs.readFileSync(file, "utf8")),
      blob: async () => ({ file }),
    };
  };
}
async function createImageBitmap(blob) {
  const img = decodePng(blob.file);
  return { width: img.width, height: img.height, bitmap: img };
}

function golden(name) {
  return JSON.parse(fs.readFileSync(path.join(ROOT, "server", "tileraster", "tests", "golden", `${name}.json`), "utf8"));
}

module.exports = { ROOT, decodePng, fakeCanvas, assetFetch, createImageBitmap, golden };
