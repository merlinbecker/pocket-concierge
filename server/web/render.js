// Referenz-Renderer der Karten-DSL v1 im Kartenprofil 400×240, 1 Bit (docs/karten-dsl.md).
// Maße und Aufteilung wie playdate/source/renderer.lua. Nach dem Zeichnen wird jedes Pixel
// per Schwellwert auf Schwarz oder Weiß gesetzt, damit die Ausgabe echt 1 Bit ist.
"use strict";

const Render = (() => {
  const W = 400, H = 240, HEADER = 24, FOOTER = 20, PAD = 8;
  const FONT = "DejaVu Sans, Verdana, Arial, sans-serif";
  const KIND_TILE = { status: 4, result: 2, question: 8, error: 3 };

  // Tileset „std“: 16×16-Tiles, mit Grafikprimitiven gezeichnet (wie im Playdate-POC).
  const TILES = {
    1: (c, x, y) => { c.fillRect(x + 7, y + 4, 2, 2); c.fillRect(x + 7, y + 7, 2, 6); },          // Info
    2: (c, x, y) => { line(c, x + 4, y + 8, x + 7, y + 11); line(c, x + 7, y + 11, x + 12, y + 5); }, // Häkchen
    3: (c, x, y) => { line(c, x + 5, y + 5, x + 11, y + 11); line(c, x + 11, y + 5, x + 5, y + 11); }, // Fehler
    4: (c, x, y) => { circle(c, x + 8, y + 8, 5); line(c, x + 8, y + 8, x + 8, y + 5); line(c, x + 8, y + 8, x + 10, y + 9); }, // Uhr
    5: (c, x, y) => { c.strokeRect(x + 5.5, y + 3.5, 6, 9); line(c, x + 7, y + 7, x + 10, y + 7); line(c, x + 7, y + 9, x + 10, y + 9); }, // Datei
    6: (c, x, y) => { circle(c, x + 6, y + 4, 1.5); circle(c, x + 6, y + 12, 1.5); circle(c, x + 11, y + 7, 1.5); line(c, x + 6, y + 5, x + 6, y + 11); line(c, x + 6, y + 10, x + 11, y + 8); }, // Git
    7: (c, x, y) => { circle(c, x + 8, y + 8, 5); line(c, x + 3, y + 8, x + 13, y + 8); c.beginPath(); c.ellipse(x + 8, y + 8, 2.5, 5, 0, 0, 2 * Math.PI); c.stroke(); }, // Web
    8: (c, x, y) => { c.beginPath(); c.arc(x + 8, y + 6, 2.5, Math.PI, 0.4 * Math.PI); c.stroke(); line(c, x + 8, y + 8.5, x + 8, y + 10); c.fillRect(x + 7, y + 11, 2, 2); }, // Frage
  };

  function line(c, x1, y1, x2, y2) { c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke(); }
  function circle(c, x, y, r) { c.beginPath(); c.arc(x, y, r, 0, 2 * Math.PI); c.stroke(); }
  function roundRect(c, x, y, w, h, r, fill) {
    c.beginPath();
    c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
    if (fill) c.fill(); else c.stroke();
  }

  function icon(c, tile, x, y, color) {
    c.save();
    c.strokeStyle = c.fillStyle = color;
    c.lineWidth = 1.5;
    roundRect(c, x + 0.5, y + 0.5, 15, 15, 3, false);
    (TILES[tile] || TILES[1])(c, x, y);
    c.restore();
  }

  // *fett* und _kursiv_ → Abschnitte mit Stil
  function runs(text) {
    const out = [];
    let style = { b: false, i: false }, buf = "";
    for (const ch of String(text)) {
      if (ch === "*" || ch === "_") {
        if (buf) out.push({ s: buf, b: style.b, i: style.i });
        buf = "";
        style = ch === "*" ? { b: !style.b, i: style.i } : { b: style.b, i: !style.i };
      } else buf += ch;
    }
    if (buf) out.push({ s: buf, b: style.b, i: style.i });
    return out;
  }

  function font(r, size) { return `${r.i ? "italic " : ""}${r.b ? "bold " : ""}${size || 14}px ${FONT}`; }

  // Zeichnet Text mit Umbruch in die Breite w; gibt die Zahl der Zeilen zurück.
  function drawRich(c, text, x, y, w, color, opts) {
    const o = opts || {};
    const lh = o.lineHeight || 18;
    const words = [];
    for (const r of runs(text)) {
      for (const part of r.s.split(/(\s+)/)) if (part) words.push({ s: part, b: r.b, i: r.i });
    }
    let cx = x, cy = y, lines = 1;
    c.fillStyle = c.strokeStyle = color;
    c.textBaseline = "top";
    for (const wd of words) {
      c.font = font(wd, o.size);
      const ww = c.measureText(wd.s).width;
      if (/^\s+$/.test(wd.s)) { if (cx > x) cx += ww; continue; }
      if (cx + ww > x + w && cx > x) { cx = x; cy += lh; lines++; }
      if (!o.measureOnly) {
        c.fillText(wd.s, cx, cy + 1);
        if (o.strike) c.fillRect(cx, cy + 9, ww, 1);
      }
      cx += ww;
    }
    return lines;
  }

  function textWidth(c, text, bold) { c.font = font({ b: bold }); return c.measureText(String(text)).width; }

  // card: Karte; view: {scroll, focus, pending:{itemId:'check'|'uncheck'}}; nav: {index,total,info}
  // Rückgabe: {hits:[{x,y,w,h,focus}], focusables:[...], contentHeight}
  function draw(canvas, card, view, nav) {
    const c = canvas.getContext("2d");
    c.save();
    c.fillStyle = "#fff";
    c.fillRect(0, 0, W, H);
    c.lineWidth = 1;
    const hits = [], focusables = [];
    let contentHeight = 0;

    if (!card) {
      c.fillStyle = "#000";
      c.textAlign = "center";
      c.textBaseline = "top";
      c.font = font({ b: true });
      c.fillText("Leertaste halten und sprechen", W / 2, 96);
      c.font = font({});
      c.fillText("oder unten Text eingeben", W / 2, 116);
      c.fillText(nav.info || "", W / 2, 140);
      c.textAlign = "left";
    } else {
      const top = HEADER, bottom = H - FOOTER;
      c.save();
      c.beginPath(); c.rect(0, top, W, bottom - top); c.clip();
      let y = top + 6 - (view.scroll || 0);
      const pending = view.pending || {};
      const visible = (yy, hh) => yy + hh > top && yy < bottom;
      const els = {
        text(e) {
          const n = drawRich(c, e.s || "", PAD, y, W - 2 * PAD, "#000");
          y += Math.max(n * 18, 18) + 2;
        },
        list(e) {
          (e.items || []).slice(0, 6).forEach((it) => {
            c.fillStyle = "#000";
            c.beginPath(); c.arc(PAD + 3, y + 9, 2, 0, 2 * Math.PI); c.fill();
            drawRich(c, String(it), PAD + 12, y, W - 2 * PAD - 12, "#000");
            y += 20;
          });
        },
        icon(e) { icon(c, e.tile, PAD, y, "#000"); y += 20; },
        bar(e) {
          const v = Math.max(0, Math.min(1, Number(e.value) || 0));
          if (e.label) { drawRich(c, e.label, PAD, y, W - 2 * PAD, "#000"); y += 18; }
          c.strokeStyle = "#000"; c.strokeRect(PAD + 0.5, y + 0.5, W - 2 * PAD - 1, 9);
          c.fillStyle = "#000"; c.fillRect(PAD + 2, y + 2, Math.floor((W - 2 * PAD - 4) * v), 6);
          y += 16;
        },
        kv(e) {
          drawRich(c, String(e.k || ""), PAD, y, W / 2, "#000");
          const val = String(e.val || "");
          const vw = textWidth(c, val, true);
          c.font = font({ b: true }); c.fillStyle = "#000"; c.fillText(val, W - PAD - vw, y + 1);
          y += 20;
        },
        sep() { c.fillStyle = "#000"; c.fillRect(PAD, y + 4, W - 2 * PAD, 1); y += 10; },
        checklist(e) {
          (e.items || []).slice(0, 6).forEach((it) => {
            const f = focusables.length;
            focusables.push({ type: "item", item: it });
            const focused = view.focus === f;
            const p = pending[it.id];
            const done = p ? p === "check" : !!it.done;
            if (focused) { c.fillStyle = "#000"; roundRect(c, PAD - 2, y, W - 2 * PAD + 4, 20, 4, true); }
            const fg = focused ? "#fff" : "#000";
            c.strokeStyle = c.fillStyle = fg;
            c.lineWidth = 1;
            c.strokeRect(PAD + 2.5, y + 4.5, 11, 11);
            if (done && !p) {
              c.fillRect(PAD + 2, y + 4, 12, 12);
              c.strokeStyle = focused ? "#000" : "#fff"; c.lineWidth = 2;
              line(c, PAD + 4, y + 10, PAD + 7, y + 13); line(c, PAD + 7, y + 13, PAD + 12, y + 7);
            } else if (p) {
              // vorgemerkt: Häkchen im leeren Kasten, Text durchgestrichen, Uhr-Markierung rechts
              c.lineWidth = 2;
              if (p === "check") { line(c, PAD + 4, y + 10, PAD + 7, y + 13); line(c, PAD + 7, y + 13, PAD + 12, y + 7); }
              c.lineWidth = 1;
              icon(c, 4, W - PAD - 18, y + 2, fg);
            }
            drawRich(c, it.s || "", PAD + 20, y + 1, W - 2 * PAD - 44, fg, { strike: done });
            if (visible(y, 20)) hits.push({ x: PAD - 2, y, w: W - 2 * PAD + 4, h: 20, focus: f });
            y += 22;
          });
        },
      };
      for (const e of card.elements || []) {
        const f = e && els[e.t];
        if (f) f(e); // unbekannte Typen überspringen
      }
      const choices = card.choices || [];
      if (choices.length) {
        y += 4;
        choices.forEach((ch) => {
          const f = focusables.length;
          focusables.push({ type: "choice", choice: ch });
          const focused = view.focus === f;
          c.fillStyle = c.strokeStyle = "#000";
          roundRect(c, PAD + 0.5, y + 0.5, W - 2 * PAD - 1, 19, 4, focused);
          drawRich(c, String(ch.label || ""), PAD + 8, y + 1, W - 2 * PAD - 16, focused ? "#fff" : "#000");
          if (visible(y, 20)) hits.push({ x: PAD, y, w: W - 2 * PAD, h: 20, focus: f });
          y += 24;
        });
      }
      contentHeight = y + (view.scroll || 0) - top;
      c.restore();

      // Kopfzeile
      c.fillStyle = "#000";
      c.fillRect(0, 0, W, HEADER);
      const pos = `${nav.index}/${nav.total}`;
      const pw = textWidth(c, pos, false);
      c.save();
      c.beginPath(); c.rect(28, 0, W - 28 - PAD - pw - 6, HEADER); c.clip();
      drawRich(c, `*${card.title || ""}*`, 28, 3, 1000, "#fff");
      c.restore();
      c.font = font({}); c.fillStyle = "#fff"; c.fillText(pos, W - PAD - pw, 4);
      c.fillStyle = "#fff";
      roundRect(c, 5, 3, 18, 18, 3, true);
      icon(c, KIND_TILE[card.kind] || 1, 6, 4, "#000");

      // Fußzeile
      c.fillStyle = "#fff"; c.fillRect(0, H - FOOTER, W, FOOTER);
      c.fillStyle = "#000"; c.fillRect(0, H - FOOTER, W, 1);
      c.save();
      c.beginPath(); c.rect(0, H - FOOTER, W, FOOTER); c.clip();
      drawRich(c, nav.info || "", PAD, H - FOOTER + 2, 1000, "#000");
      c.restore();
    }
    c.restore();
    threshold(c);
    return { hits, focusables, contentHeight };
  }

  function threshold(c) {
    const img = c.getImageData(0, 0, W, H);
    const d = img.data;
    for (let i = 0; i < d.length; i += 4) {
      const v = d[i] * 0.299 + d[i + 1] * 0.587 + d[i + 2] * 0.114 < 140 ? 0 : 255;
      d[i] = d[i + 1] = d[i + 2] = v;
      d[i + 3] = 255;
    }
    c.putImageData(img, 0, 0);
  }

  return { draw, W, H, HEADER, FOOTER, CONTENT: H - HEADER - FOOTER };
})();
