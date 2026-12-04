// R1-Creation von Pocket Concierge (Spec 028 B): dünner Client im Kartenprofil r1-240x282.
// Zeigt Karten des Kartenverteilers, schickt Auswahl, Abhaken und Diktat über dieselbe Geräte-API wie
// Playdate und Web (/inbox, /events, /interaction, /rec/…), angemeldet nur mit dem Geräteschlüssel pkd_…
// in der Kopfzeile X-Token (nie im Query-String). Bedienung über die Ereignisse des R1 (Creations SDK):
// Rad (scrollUp/scrollDown) = Einträge bzw. Auswahl im Overlay, am Rand der Karte nächste/vorige Karte;
// Seitentaste kurz (sideClick) = Aktionen öffnen bzw. bestätigen; lang (longPressStart/End) = Diktat.
// Spec 046: Diktat am R1 über die Sprachbrücke von rabbitOS (CreationVoiceHandler, Text statt Ton), Schalter
// PDC_R1_STT auf dem Server (/r1/config.json); getUserMedia nur noch als Rückfall ohne Brücke (Browser).
// Am Rechner: ↑ ↓ (Rad), Enter (Taste), Leertaste halten (Diktat), Escape (zurück), ← → (blättern).
// Spec 042: Abruf mit X-PDC-Format: tiles-1, gezeichnet werden nur Tile-Raster (tiles.js, Variante r1):
// Basis plus Fenster, das Rad läuft innerhalb der Fokusziele um, die Seitentaste schickt f[i].a,
// Zurück (Escape) beendet das Diktat bzw. schließt das Fenster. Ohne Antwortkopf weiter render.js (bis Paket G).
"use strict";

(() => {
  const PROFILE = "r1-240x282";
  const MAX_CARDS = 30;
  const MAX_RECORD_MS = 60000;
  const LATCH_MS = 1000;   // nur Rückfall getUserMedia: kürzer gehalten rastet das Diktat ein (Fix 03.12.)
  const RESUME_MS = 500;   // länger wartet das Diktat nicht auf AudioContext.resume() (Fix 03.12.)
  const STT_WAIT_MS = 12000;   // Spec 046: so lange nach „stop“ auf sttEnded warten
  const CHUNK = 32 * 1024;
  const RATE = 16000;
  const KEY_RE = /^pkd_[A-Za-z0-9_-]{8,200}$/;
  const KEY_NAME = "pdc.r1.key";

  const $ = (id) => document.getElementById(id);
  const canvas = $("screen");
  const size = Render.size(PROFILE);
  const TILES = "tiles-1";
  // X-PDC-Profil wirkt nur ohne Kartenverteiler; mit ihm gilt das Profil des Geräts (Art r1)
  const FORMAT_HEADERS = { "X-PDC-Format": TILES, "X-PDC-Profil": PROFILE };
  const IDLE = ["Taste halten und sprechen", "Rad: Einträge wählen"];
  const KEYS = { tiles: ["pdc.r1.t.cards", "pdc.r1.t.since"], alt: ["pdc.r1.cards", "pdc.r1.since"] };
  const startMode = (() => { try { return localStorage.getItem("pdc.r1.mode") === '"alt"' ? "alt" : "tiles"; } catch (_) { return "tiles"; } })();

  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (_) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) { /* voll oder gesperrt */ } },
    del(k) { try { localStorage.removeItem(k); } catch (_) { /* egal */ } },
  };

  // Geräteschlüssel: bevorzugt im verschlüsselten Speicher des R1 (creationStorage.secure, Base64),
  // sonst localStorage. Nie im Query-String, nie in Logs.
  const keyStore = {
    secure() { return window.creationStorage && window.creationStorage.secure; },
    async get() {
      try { const s = this.secure(); if (s) { const v = await s.getItem(KEY_NAME); if (v) return atob(v); } } catch (_) { /* weiter */ }
      return store.get(KEY_NAME, "");
    },
    async set(v) {
      try { const s = this.secure(); if (s) { await s.setItem(KEY_NAME, btoa(v)); store.del(KEY_NAME); return; } } catch (_) { /* weiter */ }
      store.set(KEY_NAME, v);
    },
    async del() {
      try { const s = this.secure(); if (s) await s.removeItem(KEY_NAME); } catch (_) { /* egal */ }
      store.del(KEY_NAME);
    },
  };

  const state = {
    key: "",
    mode: startMode,
    cards: store.get(KEYS[startMode][0], []),
    since: store.get(KEYS[startMode][1], 0),
    tv: { focus: 0, scroll: 0 },   // Fokus und Scrollen im aktiven Raster (lokal, Spec 042)
    tpend: {},                     // Hülle -> Vormerkungen [[x, y, id], …] bis zur neuen Fassung
    tlayout: null,
    index: 0,
    view: { scroll: 0, focus: 0, actions: null },
    pending: {},
    info: "",
    link: "offline",
    recording: null,
    voice: null,          // Spec 046: {t0, t1, phase: "listen"|"process", started} während die Sprachbrücke hört
    stt: "rabbit",        // Spec 046: Schalter des Servers (/r1/config.json): rabbit | aus
    upload: null,         // {sent, total} während ein Diktat hochgeladen wird
    waiting: 0,           // Diktate im Puffer
    layout: { hits: [], focusables: [], actions: [], contentHeight: 0 },
  };
  state.index = state.cards.length;

  const rid = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ---------- Anzeige ----------

  const tiles = () => state.mode === "tiles";
  const isBase = (c) => !!c && c.ansicht === "basis";
  const baseCard = () => state.cards.filter(isBase).slice(-1)[0] || null;
  const windows = () => state.cards.filter((c) => !isBase(c));
  function current() {
    if (tiles()) return windows()[0] || baseCard();
    return state.cards[state.index - 1] || null;
  }

  function footer() {
    if (state.voice) return voiceLines()[0] + (state.voice.phase === "listen" ? ` ${voiceLines()[1]}` : "");
    if (state.recording) {
      const r = state.recording, t = `● Diktat ${((Date.now() - r.t0) / 1000).toFixed(1)} s`;
      if (!r.ready) return r.ctx ? "● Diktat: Ton startet ..." : "● Diktat: Mikrofon öffnet ...";
      return r.latch ? `${t} · Klick beendet` : t;
    }
    const wait = state.waiting > (state.upload ? 1 : 0) ? `${state.waiting - (state.upload ? 1 : 0)} warten` : "";
    if (state.upload) return [`sende ${kb(state.upload.sent)}/${kb(state.upload.total)} KB`, wait].filter(Boolean).join(" · ");
    if (wait) return [state.info, wait].filter(Boolean).join(" · ");
    return state.info || { live: "bereit", poll: "bereit (Abfrage)", offline: "keine Verbindung" }[state.link];
  }

  // Ein Fehler beim Zeichnen darf keinen Tastendruck abbrechen (sonst hinge z. B. ein Diktat unsichtbar)
  function draw() {
    try { drawNow(); } catch (e) { if (window.console) console.error("Zeichnen gescheitert", e); }
  }

  function drawNow() {
    if (tiles()) { drawTiles(); return; }
    const card = current();
    const view = Object.assign({}, state.view, { pending: card ? state.pending[card.id] || {} : {} });
    state.layout = Render.draw(canvas, card, view, { index: state.index, total: state.cards.length, info: footer() }, PROFILE);
    if (state.view.actions && !state.layout.actions.length) state.view.actions = null;
  }

  function show(i) {
    state.index = Math.max(state.cards.length ? 1 : 0, Math.min(i, state.cards.length));
    state.view = { scroll: 0, focus: 0, actions: null };
    state.tv = { focus: 0, scroll: 0 };
    draw();
  }

  // ---------- Tile-Raster (Spec 042) ----------

  function drawTiles() {
    const base = baseCard(), open = windows(), top = open[0] || null;
    const more = open.length > 1 ? `${open.length - 1} weitere · ` : "";
    state.tlayout = Tiles.draw(canvas, {
      profile: PROFILE, variant: "r1",
      base: base ? base.r : Tiles.idle(PROFILE, IDLE),
      win: state.voice ? Tiles.panel(PROFILE, voiceLines()) : top ? top.r : null,
      focus: state.voice ? -1 : state.tv.focus, scroll: state.voice ? 0 : state.tv.scroll,
      pending: { base: base ? state.tpend[base.id] : null, win: top && !state.voice ? state.tpend[top.id] : null },
      status: more + footer().replace("●", "•"),
    });
  }

  // Spec 045: weggeklicktes Fenster dem Server melden, damit es nie wiederkommt (ohne Hinweis, ohne Wiederholung;
  // nach einer Auswahl schließt der Server es schon selbst)
  function sendClose(card) {
    if (!card || card.id == null) return;
    api("POST", "/interaction", JSON.stringify({ id: rid(), card: card.id, action: "close" }),
      { "Content-Type": "application/json" }).catch(() => {});
  }

  function dismiss(card, sent) {
    if (!card || isBase(card)) return;
    if (!sent) sendClose(card);
    delete state.tpend[card.id];
    state.cards = state.cards.filter((c) => c !== card);
    store.set(KEYS.tiles[0], state.cards);
    state.tv = { focus: 0, scroll: 0 };
    draw();
  }

  // Seitentaste kurz: Fokusziel ausführen; „Zurück“ im Fenster (close) schließt nur
  function activateTiles() {
    const card = current();
    const f = card && card.r && (card.r.f || [])[state.tv.focus];
    if (!f || !Tiles.shown(state.tlayout, state.tv.focus)) return;
    if (f.close) { dismiss(card); return; }
    if (!f.a) return;
    const a = f.a;
    const label = a.action === "check" ? "vorgemerkt" : a.action === "uncheck" ? "wieder offen" : String(a.value || a.action);
    sendInteraction(Object.assign({}, a, { card: card.id }), label);
    if (Array.isArray(f.p)) state.tpend[card.id] = (state.tpend[card.id] || []).concat(f.p);
    if (a.action === "choose" && !isBase(card)) dismiss(card, true); else draw();
  }

  // Rad: läuft innerhalb der Fokusziele um und wechselt nie die Karte; hohe Fenster scrollen dazwischen zeilenweise
  function wheelTiles(d) {
    const card = current();
    if (!card) return;
    state.tv = Tiles.step(PROFILE, card.r, state.tv.focus, state.tv.scroll, d, true, isBase(card));
    draw();
  }

  function keepFocus(before, target) {
    const card = current();
    if (!before || !card || before.key !== card.key || !card.r) { state.tv = { focus: 0, scroll: 0 }; return; }
    const f = card.r.f || [];
    const same = target && target.a ? f.findIndex((x) => x.a && x.a.item === target.a.item && x.a.value === target.a.value) : -1;
    state.tv.focus = same >= 0 ? same : Math.max(0, Math.min(f.length - 1, state.tv.focus));
    state.tv.scroll = Tiles.reveal(PROFILE, card.r, state.tv.focus, state.tv.scroll, isBase(card));
  }

  // Hüllen einsortieren (wie Web und Playdate): gleicher Schlüssel, gleicher Job oder neue Basis ersetzt
  function addEnvelopes(list) {
    const before = current();
    const target = before && before.r ? (before.r.f || [])[state.tv.focus] : null;
    let added = 0;
    for (const env of list) {
      if (!env || typeof env.id !== "number" || !env.r || !Array.isArray(env.r.t)) continue;
      state.since = Math.max(state.since, env.id);
      if (env.key && env.key.startsWith("eingang-")) { clearTimeout(acks[env.key.slice(8)]); delete acks[env.key.slice(8)]; }
      if (state.cards.some((c) => c.id === env.id)) continue;
      const basis = env.ansicht === "basis";
      const drop = (c) => (env.key && c.key === env.key) || (env.job && c.job === env.job) || (basis && isBase(c));
      for (const c of state.cards.filter(drop)) delete state.tpend[c.id];
      state.cards = state.cards.filter((c) => !drop(c));
      state.cards.push(env);
      added++;
    }
    store.set(KEYS.tiles[1], state.since);
    if (!added) return;
    const open = windows();
    if (open.length > MAX_CARDS) state.cards = state.cards.filter((c) => !open.slice(0, open.length - MAX_CARDS).includes(c));
    store.set(KEYS.tiles[0], state.cards);
    state.info = "";
    keepFocus(before, target);
    draw();
  }

  // Antwortkopf X-PDC-Format: tiles-1 = Hüllen, fehlt er = alter Server (render.js). true = neu holen.
  function setMode(headers) {
    const fmt = headers && headers.get ? headers.get("X-PDC-Format") : null;
    const mode = fmt === TILES ? "tiles" : "alt";
    if (mode === state.mode) return false;
    state.mode = mode;
    store.set("pdc.r1.mode", mode);
    state.cards = store.get(KEYS[mode][0], []);
    state.since = store.get(KEYS[mode][1], 0);
    state.tpend = {}; state.pending = {};
    if (mode === "alt") loadRender();
    show(state.cards.length);
    return true;
  }

  function setInfo(text, ms) {
    state.info = text;
    draw();
    if (ms) setTimeout(() => { if (state.info === text) { state.info = ""; draw(); } }, ms);
  }

  // Wie die Web-UI: gleicher Schlüssel ersetzt (neue Fassung), Ergebnis ersetzt Statuskarten des Jobs.
  // Ersetzt die neue Fassung die gerade gezeigte Karte, bleibt der Fokus.
  function addCards(list) {
    if (tiles()) { addEnvelopes(list); return; }
    let added = 0;
    const shown = current(), focus = state.view.focus;
    for (const card of list) {
      if (!card || typeof card.id !== "number") continue;
      state.since = Math.max(state.since, card.id);
      if (card.key && card.key.startsWith("eingang-")) { delete acks[card.key.slice(8)]; }
      if (state.cards.some((c) => c.id === card.id)) continue;
      if (card.kind === "status" && state.cards.some((c) => c.job === card.job && c.kind !== "status")) continue;
      const drop = (c) => (card.kind !== "status" && c.job === card.job && c.kind === "status") ||
        (card.key && c.key === card.key);
      for (const c of state.cards.filter(drop)) delete state.pending[c.id];
      state.cards = state.cards.filter((c) => !drop(c));
      state.cards.push(card);
      added++;
    }
    if (!added) return;
    state.cards = state.cards.slice(-MAX_CARDS);
    store.set(KEYS.alt[0], state.cards);
    store.set(KEYS.alt[1], state.since);
    state.info = "";
    show(state.cards.length);
    const now = current();
    if (shown && now && shown.key && now.key === shown.key) { state.view.focus = focus; draw(); }
  }

  // Spec 044: Bestand des Servers (gültige Fassungen dieses Geräts); alles andere verwerfen. Ohne Feld (alter
  // Server) bleibt alles, wie es ist.
  function applyBestand(ids) {
    if (!Array.isArray(ids)) return;
    const keep = new Set(ids);
    const gone = state.cards.filter((c) => !keep.has(c.id));
    if (gone.length) forget(gone);
  }

  function forget(gone) {
    const before = current();
    for (const c of gone) { delete state.pending[c.id]; delete state.tpend[c.id]; }
    state.cards = state.cards.filter((c) => !gone.includes(c));
    store.set(KEYS[state.mode][0], state.cards);
    if (tiles()) {
      if (current() !== before) state.tv = { focus: 0, scroll: 0 };
      draw();
      return;
    }
    const i = state.cards.indexOf(before);
    if (i >= 0) { state.index = i + 1; draw(); } else show(state.cards.length);
  }

  // ---------- Server ----------

  async function api(method, path, body, extra, raw) {
    const headers = Object.assign({ "X-Token": state.key }, extra || {});
    const r = await fetch(path, { method, headers, body, credentials: "omit", cache: "no-store", referrerPolicy: "no-referrer" });
    if (r.status === 401) { askKey("Schlüssel gesperrt oder ungültig."); throw new Error("401"); }
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return raw ? r : r.json();
  }

  async function withRetry(fn, tries) {
    let delay = 1000;
    for (let i = 1; ; i++) {
      try { return await fn(); } catch (e) {
        if (i >= tries || /^(401|403)$/.test(e.message) || /^HTTP 4/.test(e.message)) throw e;
        setInfo(`Netzfehler, Versuch ${i}/${tries - 1}`);
        await sleep(delay);
        delay = Math.min(delay * 2, 8000);
      }
    }
  }

  // Push per Server-Sent Events über fetch (Kopfzeile X-Token geht mit EventSource nicht), Rückfall auf Abfrage
  let streamFails = 0, streamGen = 0;
  async function stream() {
    if (!state.key) return;
    const gen = ++streamGen;
    try {
      const r = await fetch(`/events?since=${state.since}`, { headers: Object.assign({ "X-Token": state.key }, FORMAT_HEADERS), credentials: "omit", cache: "no-store" });
      if (r.status === 401) { askKey("Schlüssel gesperrt oder ungültig."); return; }
      if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
      if (setMode(r.headers)) {          // anderes Format als gedacht: mit dem passenden Cursor neu verbinden
        try { if (r.body.cancel) r.body.cancel(); } catch (_) { /* egal */ }
        if (gen === streamGen) setTimeout(stream, 0);
        return;
      }
      state.link = "live"; streamFails = 0; draw();
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done || gen !== streamGen) break;
        buf += dec.decode(value, { stream: true });
        let cut;
        while ((cut = buf.indexOf("\n\n")) >= 0) {
          const block = buf.slice(0, cut);
          buf = buf.slice(cut + 2);
          let event = "", data = "";
          for (const ln of block.split("\n")) {
            if (ln.startsWith("event: ")) event = ln.slice(7);
            else if (ln.startsWith("data: ")) data += ln.slice(6);
          }
          if (event === "card" && data) { try { addCards([JSON.parse(data)]); } catch (_) { /* kaputtes Ereignis */ } }
          if (event === "bestand" && data) { try { applyBestand(JSON.parse(data).ids); } catch (_) { /* kaputt */ } }
        }
      }
      throw new Error("Strom beendet");
    } catch (_) {
      if (gen !== streamGen || !state.key) return;
      streamFails++;
      if (streamFails >= 3) { state.link = "poll"; draw(); poll(); setTimeout(stream, 60000); return; }
      state.link = "offline"; draw();
      setTimeout(stream, 1000 * streamFails);
    }
  }

  let polling = false;
  async function poll() {
    if (polling) return;
    polling = true;
    while (state.link === "poll" && state.key) {
      try {
        for (;;) {
          const r = await api("GET", `/inbox?since=${state.since}&limit=20`, null, FORMAT_HEADERS, true);
          if (setMode(r.headers)) continue;
          const res = await r.json();
          addCards(res.cards);
          applyBestand(res.bestand);
          if (res.cards.length < 20) break;
        }
      } catch (_) { /* nächster Versuch */ }
      await sleep(3000);
    }
    polling = false;
  }

  // ---------- Eingaben ----------

  async function sendInteraction(payload, label) {
    payload.id = rid();              // gleiche Kennung bei jeder Wiederholung: idempotent
    setInfo(`sende: ${label}`);
    try {
      await withRetry(() => api("POST", "/interaction", JSON.stringify(payload), { "Content-Type": "application/json" }), 6);
      setInfo(`gesendet: ${label}`, 5000);
    } catch (e) {
      if (e.message === "HTTP 410") {   // Spec 044: Karte gibt es nicht mehr: verwerfen, nicht wiederholen
        forget(state.cards.filter((c) => c.id === payload.card));
        setInfo("Karte nicht mehr aktuell", 5000);
        return;
      }
      setInfo(`nicht gesendet (${e.message})`);
    }
  }

  // Seitentaste kurz: Aktionen öffnen bzw. im Overlay bestätigen (Spec 012)
  function activate() {
    if (tiles()) { activateTiles(); return; }
    if (state.view.actions) { confirm(state.view.actions.focus); return; }
    if (!current() || !state.layout.actions.length) return;
    state.view.actions = { focus: 0 };
    draw();
  }

  function back() {
    // Vorgabe des Nutzers 01.12.: Zurück beendet ein laufendes Diktat immer; was aufgenommen ist, bleibt im Puffer
    if (state.voice) { if (state.voice.phase === "listen") voiceStop(); return; }
    if (state.recording) { finishRecording(); return; }
    if (tiles()) { dismiss(windows()[0]); return; }
    if (!state.view.actions) return;
    state.view.actions = null;
    draw();
  }

  function confirm(i) {
    const card = current();
    const a = state.layout.actions[i];
    state.view.actions = null;
    if (!card || !a || a.type === "back") { draw(); return; }
    if (a.type === "close") { if (!isBase(card)) dismiss(card); else draw(); return; }   // Spec 052: „Okay“
    if (a.type === "choice") {
      draw();
      sendInteraction({ card: card.id, action: "choose", value: a.choice.value }, a.choice.label);
    } else {
      const marks = state.pending[card.id] || (state.pending[card.id] = {});
      marks[a.item.id] = a.action;     // sofort „vorgemerkt“ (Spec 006, FR-016)
      draw();
      sendInteraction({ card: card.id, action: a.action, item: a.item.id }, a.action === "check" ? "vorgemerkt" : "wieder offen");
    }
  }

  function maxScroll() { return Math.max(0, state.layout.contentHeight - (size.H - Render.HEADER - Render.FOOTER) + 6); }

  // Rad: im Overlay die Auswahl; sonst Fokus über die Einträge, dann den Rest der Karte scrollen,
  // am Rand die nächste (unten, neuere) bzw. vorige (oben, ältere) Karte.
  function wheel(d) {
    if (tiles()) { wheelTiles(d); return; }
    if (state.view.actions) {
      const n = state.layout.actions.length;
      state.view.actions.focus = Math.max(0, Math.min(n - 1, state.view.actions.focus + d));
      draw();
      return;
    }
    // Nachtrag 01.12.: Das Rad wechselt nie die Karte, es läuft innerhalb der Karte um (oben → unten).
    // Diktat nur per langem Druck; andere Karten kommen von selbst nach vorn.
    const n = state.layout.focusables.length;
    if (n) { state.view.focus = (((state.view.focus + d) % n) + n) % n; draw(); return; }
    const max = maxScroll(), s = state.view.scroll + d * 20;
    state.view.scroll = s < 0 ? (state.view.scroll > 0 ? 0 : max) : s > max ? (state.view.scroll < max ? max : 0) : s;
    draw();
  }

  function page(d) {
    if (tiles() || state.view.actions) return;   // Spec 033/042: es gibt nur Basis und Fenster
    const i = state.index + d;
    if (i < 1 || i > state.cards.length) return;
    show(i);
    if (d < 0) { state.view.focus = Math.max(0, state.layout.focusables.length - 1); draw(); }
  }

  // Quittung abwarten (Nachtrag 01.12.): kommt binnen ACK_MS keine Karte eingang-<id>, nur ein Hinweis;
  // die Aufnahme liegt dann schon beim Server, die Ansicht bleibt bedienbar.
  const ACK_MS = 20000;
  const acks = {};
  function awaitAck(id) {
    acks[id] = setTimeout(() => {
      if (!(id in acks)) return;
      delete acks[id];
      setInfo("Keine Quittung. Diktat liegt beim Server.", 6000);
    }, ACK_MS);
  }

  // ---------- Diktat über die Sprachbrücke von rabbitOS (Spec 046) ----------
  // Am R1 hält das System beim langen Druck das Mikrofon selbst (eigene Anzeige „Mikrofon bereit“), getUserMedia
  // kehrt dann nie zurück. Die WebView bietet dafür die undokumentierte Brücke CreationVoiceHandler: „start“ und
  // „stop“ steuern die Spracherkennung von rabbitOS (in der Cloud von Rabbit), das Ergebnis kommt als Text über
  // window.onPluginMessage ({type: "sttEnded", transcript}). Der Text geht wie eine getippte Eingabe an /task-text.

  function bridge() {
    let h = null;
    try { h = typeof CreationVoiceHandler !== "undefined" ? CreationVoiceHandler : window.CreationVoiceHandler; } catch (_) { h = null; }
    return h && typeof h.postMessage === "function" ? h : null;
  }

  function voiceLines() {
    const v = state.voice;
    if (!v) return [""];
    if (v.phase === "process") return ["verarbeite …", ""];
    return ["Ich höre zu …", `${Math.max(0, Math.floor((Date.now() - v.t0) / 1000))} s`];
  }

  function voiceStart(h) {
    if (state.voice) return;           // hört schon bzw. wartet noch auf den Text (höchstens STT_WAIT_MS)
    if (!state.key) { setInfo("Diktat: kein Geräteschlüssel", 4000); return; }
    const v = { t0: Date.now(), phase: "listen", started: 0 };
    state.voice = v;
    v.timer = setInterval(() => { if (state.voice === v) draw(); }, 500);
    try { h.postMessage("start"); } catch (_) {
      voiceEnd(v);
      setInfo("Spracherkennung nicht erreichbar", 4000);
      return;
    }
    draw();
  }

  // Loslassen, Klick oder Zurück: Brücke stoppen und auf den Text warten
  function voiceStop() {
    const v = state.voice;
    if (!v || v.phase !== "listen") return;
    v.phase = "process";
    v.t1 = Date.now();
    const h = bridge();
    try { if (h) h.postMessage("stop"); } catch (_) { /* Wächter meldet */ }
    v.guard = setTimeout(() => {
      if (state.voice !== v) return;
      voiceEnd(v);
      voiceDiag(v, "stt_timeout");
      setInfo("Keine Antwort von der Spracherkennung", 6000);
    }, STT_WAIT_MS);
    draw();
  }

  // Nachtrag 046: jede Runde über die Brücke hinterlässt eine Zeile im Journal (Weg, Zeiten, Länge des Texts, nie Inhalt)
  function voiceDiag(v, why, chars) {
    const d = { why, weg: "bruecke", stage: v.phase || "", ms: Date.now() - v.t0, held_ms: (v.t1 || Date.now()) - v.t0,
      started: v.started || 0 };
    if (chars !== undefined) d.chars = chars;
    api("POST", "/rec/diag", JSON.stringify(d), { "Content-Type": "application/json" }).catch(() => {});
  }

  function voiceEnd(v) {
    clearInterval(v.timer);
    clearTimeout(v.guard);
    if (state.voice === v) state.voice = null;
    draw();
  }

  // Nachricht der Brücke: Objekt oder JSON-Text, die Felder direkt oder in data (wieder Objekt oder JSON-Text)
  function pluginMessage(d) {
    const parse = (x) => { if (typeof x !== "string") return x; try { return JSON.parse(x); } catch (_) { return null; } };
    d = parse(d);
    if (!d || typeof d !== "object") return null;
    if (typeof d.type === "string") return d;
    const inner = parse(d.data);
    return inner && typeof inner === "object" && typeof inner.type === "string" ? inner : null;
  }

  function onPlugin(raw) {
    const m = pluginMessage(raw);
    const v = state.voice;
    if (!m || !v) return;              // ohne laufendes Diktat (z. B. doppeltes sttEnded): nichts tun
    if (m.type === "sttStarted" || m.type === "sttStart" || m.type === "recordingStarted") { v.started = 1; draw(); return; }
    if (m.type !== "sttEnded") return;
    voiceEnd(v);
    const text = String(m.transcript == null ? "" : m.transcript).trim();
    voiceDiag(v, text ? "stt_ok" : "stt_leer", text.length);
    if (!text) { setInfo("Nichts verstanden", 4000); return; }
    sendText(text);
  }
  window.onPluginMessage = onPlugin;

  // Wie eine getippte Eingabe (POST /task-text); die Quittung eingang-<job> kommt als Karte wie beim Diktat
  async function sendText(text) {
    setInfo(`sende: ${Tiles.fit(text, 20)}`);
    try {
      const res = await withRetry(() => api("POST", "/task-text", text, { "Content-Type": "text/plain; charset=utf-8" }), 4);
      if (res && typeof res.job === "string") awaitAck(res.job);
      setInfo("Diktat abgelegt", 4000);
    } catch (e) { setInfo(`nicht gesendet (${e.message})`); }
  }

  // Langer Druck bzw. Leertaste: Schalter aus → nichts; Brücke da → Sprachbrücke; sonst getUserMedia (Rückfall)
  function dictateStart() {
    if (state.stt === "aus") { setInfo("Diktat am R1 aus", 4000); return; }
    const h = bridge();
    if (h) voiceStart(h); else startRecording();
  }
  function dictateEnd() {
    if (state.voice) voiceStop(); else releaseRecording();
  }

  // Schalter des Servers (PDC_R1_STT); ohne Antwort bleibt „rabbit“
  async function loadConfig() {
    try {
      const r = await fetch("config.json", { credentials: "omit", cache: "no-store", referrerPolicy: "no-referrer" });
      if (!r.ok) return;
      const c = await r.json();
      if (c && (c.stt === "rabbit" || c.stt === "aus")) state.stt = c.stt;
    } catch (_) { /* Standard bleibt */ }
  }

  // ---------- Diktat per getUserMedia (Rückfall ohne Sprachbrücke) ----------
  // Mikrofon per getUserMedia (laut Creations SDK „standard mobile web technologies“), PCM direkt aus
  // dem AudioContext (ohne MediaRecorder/Codec), auf 16 kHz mono 16 Bit (s16le) heruntergerechnet.

  // Fix 03.12.: Jeder lange Druck gibt sichtbar Antwort. Kommt das Loslassen, bevor das Mikrofon offen ist oder
  // nach weniger als LATCH_MS (das R1-System meldet das Mikrofon dann selbst und schickt longPressEnd sofort),
  // rastet das Diktat ein und läuft weiter, bis ein Klick, Zurück oder ein weiterer langer Druck es beendet.
  async function startRecording() {
    const old = state.recording;
    if (old) {
      if (old.latch) { finishRecording(); return; }                          // eingerastet: langer Druck beendet
      if (!old.ready && Date.now() - old.t0 > 6000) cancelRecording();        // hängengebliebener Start
      else return;
    }
    if (!state.key) { setInfo("Diktat: kein Geräteschlüssel", 4000); return; }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { setInfo("Kein Mikrofon (HTTPS?)", 4000); return; }
    const rec = { t0: Date.now(), parts: [], latch: false, stage: "gum", ready: false };
    state.recording = rec;
    // Fix 03.12. (2): Wächter greift, solange die Aufnahme nicht wirklich läuft (nicht nur bis getUserMedia),
    // meldet die Stufe am Gerät und schickt eine Diagnose an den Server (POST /rec/diag).
    rec.guard = setTimeout(() => {
      if (state.recording !== rec || rec.ready) return;
      micDiag(rec, "timeout");
      cancelRecording(rec.stage === "gum" ? "Mikrofon antwortet nicht" : "Mikrofon liefert keinen Ton");
    }, 5000);
    draw();
    try {
      rec.media = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      rec.gum = Date.now() - rec.t0;
      if (state.recording !== rec) { rec.media.getTracks().forEach((t) => t.stop()); return; }   // inzwischen abgebrochen
      rec.stage = "ctx";
      rec.ctx = new (window.AudioContext || window.webkitAudioContext)();
      // Die Seitentaste ist keine Nutzergeste im Sinn des Browsers: ohne resume() bleibt der AudioContext
      // „suspended“ und liefert kaum Blöcke (Fund 01.12.: 0,6 s statt der gehaltenen Zeit). resume() kann am R1
      // aber auch nie zurückkehren (Fund 03.12.): höchstens RESUME_MS warten, dann ohne weiter.
      rec.stage = "resume";
      draw();
      if (rec.ctx.state === "suspended" && rec.ctx.resume) {
        await Promise.race([Promise.resolve().then(() => rec.ctx.resume()).catch(() => {}),
          new Promise((res) => setTimeout(res, RESUME_MS))]);
      }
      if (state.recording !== rec) return;
      rec.stage = "graph";
      const src = rec.ctx.createMediaStreamSource(rec.media);
      rec.proc = rec.ctx.createScriptProcessor(4096, 1, 1);
      rec.proc.onaudioprocess = (e) => { if (state.recording === rec) rec.parts.push(new Float32Array(e.inputBuffer.getChannelData(0))); };
      src.connect(rec.proc);
      rec.proc.connect(rec.ctx.destination);
      rec.t1 = Date.now();   // Ton läuft erst ab hier; eingerastet zählt die Zeit ab offenem Mikrofon
      rec.stage = "ready";
      rec.ready = true;
      rec.timer = setInterval(() => { draw(); if (Date.now() - rec.t0 > MAX_RECORD_MS) stopRecording(); }, 250);
      draw();
    } catch (e) {
      rec.err = (e && e.name) || "Error";
      micDiag(rec, "error");
      if (state.recording === rec) cancelRecording(rec.stage === "gum" ? `Kein Zugriff aufs Mikrofon (${rec.err})` : `Mikrofon gescheitert (${rec.stage})`);
    }
  }

  // Diagnose eines gescheiterten Starts an den Server (nur kleine Werte, ohne Ton); Fehler hier sind egal
  function micDiag(rec, why) {
    const d = { why, weg: "mikrofon", stage: rec.stage, ms: Date.now() - rec.t0, gum_ms: rec.gum || 0,
      ctx: rec.ctx ? String(rec.ctx.state).slice(0, 12) : "none", err: rec.err || "" };
    api("POST", "/rec/diag", JSON.stringify(d), { "Content-Type": "application/json" }).catch(() => {});
  }

  // Abbrechen ohne Ton (Mikrofon kam nie an); Mikrofon und Zeitgeber freigeben
  function cancelRecording(msg) {
    const rec = state.recording;
    if (!rec) return false;
    state.recording = null;
    clearTimeout(rec.guard);
    clearInterval(rec.timer);
    try { if (rec.proc) rec.proc.disconnect(); } catch (_) { /* egal */ }
    if (rec.media) rec.media.getTracks().forEach((t) => t.stop());
    if (rec.ctx) rec.ctx.close();
    setInfo(msg || "Diktat abgebrochen", 4000);
    draw();
    return true;
  }

  // Beenden, das immer wirkt: läuft die Aufnahme, wird sie gespeichert; hängt noch getUserMedia, wird abgebrochen
  function finishRecording() {
    const rec = state.recording;
    if (!rec) return;
    if (rec.ready) stopRecording(); else cancelRecording("Diktat abgebrochen");
    draw();
  }

  // Loslassen der Taste (longPressEnd bzw. Leertaste): zu früh → einrasten statt verwerfen
  function releaseRecording() {
    const rec = state.recording;
    if (!rec || rec.latch) return;
    if (!rec.ready || Date.now() - rec.t0 < LATCH_MS) { rec.latch = true; draw(); return; }
    stopRecording();
  }

  function stopRecording() {
    const rec = state.recording;
    if (!rec) return;
    if (!rec.ready) { rec.latch = true; return; }   // Mikrofon öffnet noch
    state.recording = null;
    clearTimeout(rec.guard);
    clearInterval(rec.timer);
    try { rec.proc.disconnect(); } catch (_) { /* egal */ }
    rec.media.getTracks().forEach((t) => t.stop());
    const rate = rec.ctx.sampleRate, ctxState = rec.ctx.state;
    rec.ctx.close();
    const held = Date.now() - (rec.t1 || rec.t0);   // ab offenem Mikrofon
    if (held < 600) { setInfo("Zu kurz. Taste halten und sprechen.", 4000); return; }
    let samples = 0;
    for (const p of rec.parts) samples += p.length;
    const got = Math.round(samples / rate * 1000);
    // Diagnose für den Server (meta.json): Abtastrate, Zustand des AudioContext, gehaltene und erhaltene Zeit
    const diag = { weg: "mikrofon", rate, state: String(ctxState).slice(0, 12), held_ms: held, got_ms: got, gum_ms: rec.gum || 0, latch: !!rec.latch };
    const sec = (ms) => (ms / 1000).toFixed(1).replace(".", ",");
    if (got < 400) { setInfo(`Mikrofon lieferte kaum Ton (${sec(got)} von ${sec(held)} s)`, 6000); return; }
    if (held > 1500 && got < held / 2) setInfo(`Nur ${sec(got)} von ${sec(held)} s aufgenommen`, 6000);
    const pcm = toPcm16k(rec.parts, rate);
    outboxAdd(pcm, diag).then(() => { state.waiting++; draw(); backoff = 2000; flushOutbox(); }).catch(() => setInfo("Aufnahme nicht gespeichert", 5000));
  }

  // Float32-Stücke mit beliebiger Rate → 16 kHz s16le (Mittelwert je Ausgabe-Sample als einfacher Tiefpass)
  function toPcm16k(parts, rate) {
    let total = 0;
    for (const p of parts) total += p.length;
    const all = new Float32Array(total);
    let o = 0;
    for (const p of parts) { all.set(p, o); o += p.length; }
    const ratio = rate / RATE, n = Math.floor(total / ratio);
    const out = new DataView(new ArrayBuffer(n * 2));
    for (let i = 0; i < n; i++) {
      const a = Math.floor(i * ratio), b = Math.max(a + 1, Math.floor((i + 1) * ratio));
      let sum = 0;
      for (let j = a; j < b && j < total; j++) sum += all[j];
      const s = Math.max(-1, Math.min(1, sum / (b - a)));
      out.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Uint8Array(out.buffer);
  }

  // Store-and-forward: Aufnahmen liegen in IndexedDB, bis der Server sie hat (Verfassung III).
  // Ohne IndexedDB nur im Speicher, solange die Creation offen ist.
  const memory = [];
  function db() {
    return new Promise((resolve) => {
      try {
        const req = indexedDB.open("pdc-r1", 1);
        req.onupgradeneeded = () => req.result.createObjectStore("outbox", { keyPath: "id" });
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch (_) { resolve(null); }
    });
  }
  async function tx(mode, fn) {
    const d = await db();
    if (!d) return fn(null);
    return new Promise((resolve, reject) => {
      const t = d.transaction("outbox", mode);
      const out = fn(t.objectStore("outbox"));
      t.oncomplete = () => { d.close(); resolve(out && out.result !== undefined ? out.result : out); };
      t.onerror = () => { d.close(); reject(t.error); };
    });
  }
  async function outboxAdd(pcm, diag) {
    const item = { id: rid(), pcm: pcm.buffer, ts: Date.now(), diag };
    const done = await tx("readwrite", (s) => (s ? s.put(item) : memory.push(item)));
    return done;
  }
  async function outboxAll() { const r = await tx("readonly", (s) => (s ? s.getAll() : null)); return r || memory.slice(); }
  async function outboxDel(id) {
    await tx("readwrite", (s) => {
      if (s) return s.delete(id);
      const i = memory.findIndex((m) => m.id === id);
      return i >= 0 ? memory.splice(i, 1) : null;
    });
  }

  // Puffer im Hintergrund leeren (Wunsch des Nutzers 01.12.): nie blockierend; ohne Netz bleibt die Aufnahme
  // im Puffer, Neuversuch mit Backoff (2 s bis 5 min) und sofort bei „online“. Fußzeile: „sende 12/48 KB ·
  // 2 warten“. Doppelte Uploads erkennt der Server an der ID (GET /rec/{id}: have, status; done idempotent).
  let flushing = false, backoff = 2000, retryTimer = 0;
  const kb = (b) => Math.ceil(b / 1024);
  async function flushOutbox() {
    if (flushing || !state.key) return;
    flushing = true;
    clearTimeout(retryTimer);
    try {
      let items = await outboxAll();
      state.waiting = items.length;
      for (const item of items) {
        const pcm = new Uint8Array(item.pcm);
        const n = Math.max(1, Math.ceil(pcm.length / CHUNK));
        const rec = await api("GET", `/rec/${item.id}`);
        if (!rec.status || rec.status === "uploading") {
          const have = new Set(rec.have || []);
          for (let i = 0; i < n; i++) {
            state.upload = { sent: Math.min(pcm.length, i * CHUNK), total: pcm.length };
            draw();
            if (have.has(i)) continue;
            await api("PUT", `/rec/${item.id}/chunk/${i}`, pcm.slice(i * CHUNK, (i + 1) * CHUNK), { "Content-Type": "application/octet-stream" });
          }
          state.upload = { sent: pcm.length, total: pcm.length };
          await api("POST", `/rec/${item.id}/done`, JSON.stringify({ rate: RATE, chunks: n, format: "s16le", ...(item.diag ? { client: item.diag } : {}) }), { "Content-Type": "application/json" });
        }
        await outboxDel(item.id);   // fertig oder schon beim Server (doppelt erkannt)
        awaitAck(item.id);
        state.upload = null;
        state.waiting = Math.max(0, state.waiting - 1);
        backoff = 2000;
        setInfo("Diktat abgelegt", 4000);
      }
      items = await outboxAll();     // während des Sendens neu aufgenommen?
      if (items.length) setTimeout(flushOutbox, 0);
    } catch (e) {
      state.upload = null;
      if (e.message !== "401") {
        setInfo(`offline, neuer Versuch in ${Math.round(backoff / 1000)} s`);
        retryTimer = setTimeout(flushOutbox, backoff);
        backoff = Math.min(backoff * 2, 300000);
      }
    } finally { flushing = false; draw(); }
  }

  // ---------- Schlüssel ----------

  function askKey(msg) {
    state.key = "";
    streamGen++;
    $("key-msg").textContent = msg || "";
    $("key-form").hidden = false;
  }

  async function useKey(k) {
    state.key = k;
    $("key-form").hidden = true;
    streamFails = 0;
    loadConfig();
    stream();
    flushOutbox();
  }

  $("key-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const k = $("key").value.trim();
    $("key").value = "";
    if (!KEY_RE.test(k)) { $("key-msg").textContent = "Das ist kein Geräteschlüssel (pkd_…)."; return; }
    await keyStore.set(k);
    useKey(k);
  });

  // Schlüssel aus dem URL-Fragment (#k=pkd_…, aus dem QR-Code) übernehmen und sofort aus der Adresse entfernen.
  // Das Fragment geht nie an den Server und in kein Protokoll.
  async function keyFromFragment() {
    const params = new URLSearchParams(location.hash.slice(1));
    const k = params.get("k") || "";
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
    if (KEY_RE.test(k)) { await keyStore.set(k); return k; }
    return "";
  }

  // ---------- Bedienung ----------

  // R1: Doppelklick löst zwei sideClick im Abstand von ~50 ms aus; nach einem langen Druck kein Klick
  let lastClick = 0, lastLong = 0;
  window.addEventListener("sideClick", () => {
    const now = Date.now();
    if (now - lastClick < 250 || now - lastLong < 500) return;
    lastClick = now;
    if (state.voice && state.voice.phase === "listen") { voiceStop(); return; }   // Spec 046: Klick beendet das Zuhören
    if (state.recording) { finishRecording(); return; }   // kommt longPressEnd nicht an, beendet ein Klick das Diktat
    activate();
  });
  window.addEventListener("scrollUp", () => wheel(-1));
  window.addEventListener("scrollDown", () => wheel(1));
  window.addEventListener("longPressStart", () => { lastLong = Date.now(); dictateStart(); });
  window.addEventListener("longPressEnd", () => { lastLong = Date.now(); dictateEnd(); });

  const typing = () => document.activeElement && document.activeElement.tagName === "INPUT";
  document.addEventListener("keydown", (e) => {
    if (typing() || e.ctrlKey || e.metaKey || e.altKey) return;
    const keys = {
      ArrowUp: () => wheel(-1), ArrowDown: () => wheel(1),
      ArrowLeft: () => page(-1), ArrowRight: () => page(1),
      Enter: activate, Escape: back, Backspace: back,
      " ": () => { if (!e.repeat) dictateStart(); },
    };
    if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
  });
  document.addEventListener("keyup", (e) => { if (e.key === " " && !typing()) dictateEnd(); });

  // Touch: Overlay-Eintrag wählen bzw. daneben schließen; Eintrag fokussieren und Aktionen öffnen
  canvas.addEventListener("click", (e) => {
    const r = canvas.getBoundingClientRect();
    const x = (e.clientX - r.left) * (size.W / r.width), y = (e.clientY - r.top) * (size.H / r.height);
    if (tiles()) {
      const i = Tiles.hit(state.tlayout, x, y);
      if (i >= 0) { state.tv.focus = i; activate(); }
      return;
    }
    const hit = state.layout.hits.find((h) => x >= h.x && x < h.x + h.w && y >= h.y && y < h.y + h.h);
    if (state.view.actions) {
      if (hit && hit.action !== undefined) confirm(hit.action); else back();
    } else if (hit && hit.focus !== undefined) {
      state.view.focus = hit.focus;
      draw();
      activate();
    }
  });

  // Auf dem R1 1:1, am Rechner ganzzahlig vergrößert (Spec 012)
  function fit() {
    const k = Math.max(1, Math.floor(Math.min(window.innerWidth / size.W, window.innerHeight / size.H)));
    canvas.style.width = `${size.W * k}px`;
    canvas.style.height = `${size.H * k}px`;
  }
  window.addEventListener("resize", fit);

  // ---------- Start ----------

  let renderLoading = false;
  function loadRender() {
    if (renderLoading) return;
    renderLoading = true;
    (function again() { Render.load("gfx/").then(draw, () => { draw(); setTimeout(again, 5000); }); })();
  }

  fit();
  draw();
  // Tilemap pocket (Spec 042); für alte Server dazu Tiles und Schrift von render.js
  (function loadTiles() { Tiles.load("gfx/").then(draw, () => { draw(); setTimeout(loadTiles, 5000); }); })();
  if (!tiles()) loadRender();
  (async () => {
    const k = (await keyFromFragment()) || (await keyStore.get());
    if (KEY_RE.test(k)) useKey(k); else askKey("");
  })();
  window.addEventListener("online", () => { flushOutbox(); });
})();
