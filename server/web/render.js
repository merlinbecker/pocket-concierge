// Referenz-Renderer der Karten-DSL v1 im Kartenprofil 400×240, 1 Bit (docs/karten-dsl.md).
// Maße und Aufteilung wie playdate/source/renderer.lua. Nach dem Zeichnen wird jedes Pixel
// per Schwellwert auf Schwarz oder Weiß gesetzt, damit die Ausgabe echt 1 Bit ist.
"use strict";

const Render = (() => {
  const W = 400, H = 240, HEADER = 24, FOOTER = 20, PAD = 8;
  const FONT = "DejaVu Sans, Verdana, Arial, sans-serif";
  const KIND_TILE = { status: 4, result: 2, question: 8, error: 3 };

  // Tileset „std“: echte 16×16-Bitmaps („#“ = Pixel gesetzt). Ids 1–8 laut docs/karten-dsl.md,
  // die Kästchen (box*) nutzt nur der Renderer selbst für checklist.
  const G = (rows) => rows.map((r) => r.padEnd(16, "."));
  const TILESET = {
    1: G([ // Info
      "", "", "", ".......##", ".......##", "", "......###", ".......##", ".......##",
      ".......##", ".......##", "......####"]),
    2: G([ // Häkchen
      "", "", "", "", "...........##", "..........##", ".........##", "........##",
      "...##..##", "....####", ".....##"]),
    3: G([ // Fehler
      "", "", "", "", "....##....##", ".....##..##", "......####", "......####",
      ".....##..##", "....##....##"]),
    4: G([ // Uhr
      "", "", "", ".....######", "....#......#", "...#...##...#", "...#...##...#", "...#...####.#",
      "...#........#", "...#........#", "....#......#", ".....######"]),
    5: G([ // Datei
      "", "", "", "....######", "....#....##", "....#....#.#", "....#....####", "....#.......#",
      "....#.####.#", "....#.......#", "....#.####.#", "....#.......#", "....#########"]),
    6: G([ // Git
      "", "", "....##......##", "...#..#....#..#", "....##......##", ".....#.......#",
      ".....#......#", ".....#.....#", ".....#...##", ".....#.##", "....###", "...#..#", "....##"]),
    7: G([ // Globus / Web
      "", "", "", ".....######", "....#..##..#", "...#..#..#..#", "...#..#..#..#", "...##########",
      "...#..#..#..#", "...#..#..#..#", "....#..##..#", ".....######"]),
    8: G([ // Frage
      "", "", "", "......####", ".....##..##", ".........##", "........##", ".......##",
      ".......##", "", ".......##", ".......##"]),
  };
  // Rahmen mit abgerundeten Ecken für die Icons
  const FRAME = G([
    "..############", ".#............#", "#..............#", "#..............#", "#..............#",
    "#..............#", "#..............#", "#..............#", "#..............#", "#..............#",
    "#..............#", "#..............#", "#..............#", "#..............#", ".#............#",
    "..############"]);
  const BOX = G([
    "", "", "..############", "..#..........#", "..#..........#", "..#..........#", "..#..........#",
    "..#..........#", "..#..........#", "..#..........#", "..#..........#", "..#..........#",
    "..#..........#", "..############"]);
  const BOX_FILL = G(["", "", ""].concat(Array(10).fill("...##########")));
  const CHECK = G([
    "", "", "", "", "", "...........#", "..........##", ".........##", "....#...##",
    "....##.##", ".....###", "......#"]);

  function bitmap(c, rows, x, y, color) {
    c.fillStyle = color;
    for (let j = 0; j < rows.length; j++) {
      const r = rows[j];
      for (let i = 0; i < 16; i++) if (r[i] === "#") c.fillRect(x + i, y + j, 1, 1);
    }
  }

  function line(c, x1, y1, x2, y2) { c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke(); }
  function roundRect(c, x, y, w, h, r, fill) {
    c.beginPath();
    c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
    if (fill) c.fill(); else c.stroke();
  }

  function icon(c, tile, x, y, color) {
    bitmap(c, FRAME, x, y, color);
    bitmap(c, TILESET[tile] || TILESET[1], x, y, color);
  }

  // Kästchen für checklist: offen, erledigt (gefüllt, Haken ausgespart) oder vorgemerkt (Haken im offenen Kasten)
  function checkbox(c, state, x, y, fg, bg) {
    bitmap(c, BOX, x, y, fg);
    if (state === "done") { bitmap(c, BOX_FILL, x, y, fg); bitmap(c, CHECK, x, y, bg); }
    else if (state === "pending") bitmap(c, CHECK, x, y, fg);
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
            c.fillRect(PAD + 2, y + 8, 4, 2); c.fillRect(PAD + 3, y + 7, 2, 4);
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
            const bg = focused ? "#000" : "#fff";
            checkbox(c, done && !p ? "done" : (p === "check" ? "pending" : "open"), PAD, y + 2, fg, bg);
            if (p) icon(c, 4, W - PAD - 18, y + 2, fg); // vorgemerkt: Uhr rechts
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

  return { draw, icon, checkbox, TILESET, W, H, HEADER, FOOTER, CONTENT: H - HEADER - FOOTER };
})();
