// Web-UI von Pocket Concierge: dünner Client für das Kartenprofil 400×240.
// Mit ?profile=picpak Vorschau im Profil picpak-400x300 (E-Ink-Bilderrahmen, Spec 014): ohne Aktionen;
// Farbvariante mit &theme=rot|gelb (Spec 021, ohne Angabe rot).
// Zeigt Karten, schickt Eingaben (Text, Sprache, Auswahl, Abhaken) und bekommt neue Karten per Push.
// Eine Ansicht (Spec 033): Es gibt nur die Übersichtskarte (Tageskarte, layout day; day-summary nur Altbestand, Spec 041).
// Alle anderen Karten (Quittung, Antwort, Frage, Fehler, Auswahl) erscheinen nacheinander im Interaktionsfenster
// über ihr; B bzw. eine Auswahl schließt das Fenster, danach ist man wieder auf der Übersichtskarte.
"use strict";

(() => {
  const MAX_CARDS = 30;
  const MAX_RECORD_MS = 60000;
  const CHUNK = 32 * 1024;
  const RATE = 16000;

  const $ = (id) => document.getElementById(id);
  const canvas = $("screen");
  // Gezeichnet wird in einen 400×240-Framebuffer (1 Bit). present() vergrößert ihn
  // pixelgenau in ganzen Gerätepixeln auf das sichtbare Canvas, ohne Glättung.
  const QUERY = new URLSearchParams(location.search);
  const PROFILE = Render.size(QUERY.get("profile") || "");
  const THEME = Render.themeName(QUERY.get("theme") || "");
  const fb = document.createElement("canvas");
  fb.width = PROFILE.W; fb.height = PROFILE.H;
  const fbw = document.createElement("canvas");      // Interaktionsfenster (Spec 033)
  fbw.width = PROFILE.W; fbw.height = PROFILE.H;
  const win = $("window");
  let devScale = 1;

  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (_) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) { /* privat oder voll */ } },
    del(k) { try { localStorage.removeItem(k); } catch (_) { /* egal */ } },
  };

  // Sitzung als HttpOnly-Cookie (Spec 008); das Geräte-Token aus Spec 007 entfällt in der Web-UI.
  store.del("pdc.token");
  const session = {
    get(k) { try { return sessionStorage.getItem(k) || ""; } catch (_) { return ""; } },
    set(k, v) { try { if (v) sessionStorage.setItem(k, v); else sessionStorage.removeItem(k); } catch (_) { /* egal */ } },
  };

  const state = {
    csrf: "",
    cards: store.get("pdc.cards", []),
    since: store.get("pdc.since", 0),
    index: 0,
    view: { scroll: 0, focus: 0, actions: null },   // actions: null oder {focus} = Overlay offen (Spec 012)
    pending: {},          // cardId -> {itemId: 'check'|'uncheck'}
    info: "",
    link: "offline",
    recording: null,
    layout: { hits: [], focusables: [], actions: [], contentHeight: 0 },
  };
  // Spec 033: einmalig den alten Kartenstapel leeren, nur die Übersichtskarte bleibt
  if (!store.get("pdc.oneview", false)) {
    state.cards = state.cards.filter(isBase).slice(-1);
    store.set("pdc.cards", state.cards);
    store.set("pdc.oneview", true);
  }
  state.index = state.cards.length;

  const rid = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ---------- Anzeige ----------

  function isBase(c) { return !!c && (c.layout === "day" || c.layout === "day-summary"); }
  function baseCard() { return state.cards.filter(isBase).slice(-1)[0] || null; }
  function windows() { return state.cards.filter((c) => !isBase(c)); }
  // Aktive Karte: das älteste offene Interaktionsfenster, sonst die Übersichtskarte
  function current() { return windows()[0] || baseCard(); }

  // Fenster schließen: Karte raus aus der Ansicht, zurück zur Übersichtskarte bzw. zum nächsten Fenster
  function dismiss(card) {
    if (!card || isBase(card)) return;
    delete state.pending[card.id];
    state.cards = state.cards.filter((c) => c !== card);
    store.set("pdc.cards", state.cards);
    show();
  }

  function footer() {
    if (state.recording) return `● Aufnahme ${((Date.now() - state.recording.t0) / 1000).toFixed(1)} s`;
    const out = outbox.status();
    if (out) return out;
    return state.info || { live: "bereit", poll: "bereit (Abfrage)", offline: "keine Verbindung" }[state.link];
  }

  function draw() {
    const base = baseCard(), open = windows(), top = open[0] || null;
    const card = top || base;
    const view = Object.assign({}, state.view, { pending: card ? state.pending[card.id] || {} : {} });
    if (top) {
      // Übersichtskarte ohne Fokus darunter, das Fenster obenauf mit eigener Fußzeile
      Render.draw(fb, base, { scroll: 0, focus: -1, actions: null, pending: {} }, { index: 1, total: 1, info: footer() },
        PROFILE.name, THEME);
      const more = open.length > 1 ? `${open.length - 1} weitere · ` : "";
      state.layout = Render.draw(fbw, top, view, { index: 1, total: 1, info: `${more}B schließen` }, PROFILE.name, THEME);
    } else {
      state.layout = Render.draw(fb, base, view, { index: 1, total: 1, info: footer() }, PROFILE.name, THEME);
    }
    if (state.view.actions && !state.layout.actions.length) state.view.actions = null;
    present();
    $("a").disabled = !state.layout.actions.length;
    $("b").disabled = !state.view.actions && !top;
    $("link").textContent = { live: "Push verbunden", poll: "Abfrage alle 3 s", offline: "offline" }[state.link];
  }

  function show() {
    state.view = { scroll: 0, focus: 0, actions: null };
    draw();
  }

  function setInfo(text, ms) {
    state.info = text;
    draw();
    if (ms) setTimeout(() => { if (state.info === text) { state.info = ""; draw(); } }, ms);
  }

  // Neue Karten einsortieren: gleicher Schlüssel ersetzt, Ergebnis ersetzt Statuskarten des Jobs.
  function addCards(list) {
    let added = 0;
    for (const card of list) {
      if (!card || typeof card.id !== "number") continue;
      state.since = Math.max(state.since, card.id);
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
    // nur die neueste Übersichtskarte behalten, offene Fenster höchstens MAX_CARDS
    const base = baseCard();
    state.cards = state.cards.filter((c) => !isBase(c) || c === base);
    const open = windows();
    if (open.length > MAX_CARDS) state.cards = state.cards.filter((c) => !open.slice(0, open.length - MAX_CARDS).includes(c));
    store.set("pdc.cards", state.cards);
    store.set("pdc.since", state.since);
    state.info = "";
    show();
  }

  // ---------- Server ----------

  async function api(method, path, body, extra) {
    const headers = Object.assign({ "X-PDC-CSRF": state.csrf }, extra || {});
    const r = await fetch(`api${path}`, { method, headers, body, credentials: "same-origin" });
    if (r.status === 401) { relogin(); throw new Error("401"); }
    if (r.status === 403) { setInfo("Kein Zugang (403)"); throw new Error("403"); }
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  }

  async function withRetry(fn, tries) {
    let delay = 1000;
    for (let i = 1; ; i++) {
      try { return await fn(); } catch (e) {
        if (i >= tries || e.message === "401" || e.message === "403" || /^HTTP 4/.test(e.message)) throw e;
        setInfo(`Netzfehler, neuer Versuch (${i}/${tries - 1})`);
        await sleep(delay);
        delay = Math.min(delay * 2, 8000);
      }
    }
  }

  // Push per Server-Sent Events über fetch, Rückfall auf Abfrage.
  let streamFails = 0;
  async function stream() {
    if (!state.csrf) return;
    try {
      const r = await fetch(`api/events?since=${state.since}`, { credentials: "same-origin" });
      if (r.status === 401) { relogin(); return; }
      if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
      state.link = "live"; streamFails = 0; draw();
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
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
        }
      }
      throw new Error("Strom beendet");
    } catch (_) {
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
    while (state.link === "poll" && state.csrf) {
      try {
        for (;;) {
          const res = await api("GET", `/inbox?since=${state.since}&limit=20`);
          addCards(res.cards);
          if (res.cards.length < 20) break;
        }
      } catch (_) { /* nächster Versuch */ }
      await sleep(3000);
    }
    polling = false;
  }

  // ---------- Eingaben ----------

  async function sendText(text) {
    setInfo("sende …");
    try {
      await withRetry(() => api("POST", "/task-text", text, { "Content-Type": "text/plain; charset=utf-8" }), 4);
      setInfo("gesendet", 4000);
    } catch (e) { setInfo(`nicht gesendet (${e.message})`); }
  }

  async function sendInteraction(payload, label) {
    payload.id = rid();              // gleiche Kennung bei jeder Wiederholung: idempotent
    setInfo(`sende: ${label}`);
    try {
      await withRetry(() => api("POST", "/interaction", JSON.stringify(payload), { "Content-Type": "application/json" }), 6);
      setInfo(`gesendet: ${label}`, 5000);
    } catch (e) { setInfo(`nicht gesendet (${e.message})`); }
  }

  // A bzw. Enter: Aktionen öffnen; im offenen Overlay die gewählte Aktion ausführen (Spec 012).
  function activate() {
    if (state.view.actions) { confirm(state.view.actions.focus); return; }
    if (!current() || !state.layout.actions.length) return;
    state.view.actions = { focus: 0 };
    draw();
  }

  // B bzw. Escape: Aktionen schließen, sonst das Interaktionsfenster (Spec 033)
  function back() {
    // Vorgabe des Nutzers 01.12.: Zurück beendet ein laufendes Diktat immer; die Aufnahme geht in den Puffer
    if (state.recording) { stopRecording(); return; }
    if (state.view.actions) { state.view.actions = null; draw(); return; }
    const top = windows()[0];
    if (top) dismiss(top);
  }

  function confirm(i) {
    const card = current();
    const a = state.layout.actions[i];
    state.view.actions = null;
    if (!card || !a) { draw(); return; }
    if (a.type === "choice") {
      sendInteraction({ card: card.id, action: "choose", value: a.choice.value }, a.choice.label);
      if (!isBase(card)) dismiss(card); else draw();   // Spec 033: nach der Auswahl zurück zur Übersichtskarte
    } else {
      const marks = state.pending[card.id] || (state.pending[card.id] = {});
      marks[a.item.id] = a.action;     // sofort „vorgemerkt“ (Spec 006, FR-016)
      draw();
      sendInteraction({ card: card.id, action: a.action, item: a.item.id }, a.action === "check" ? "vorgemerkt" : "wieder offen");
    }
  }

  function moveFocus(d) {
    if (state.view.actions) {
      const n = state.layout.actions.length;
      state.view.actions.focus = Math.max(0, Math.min(n - 1, state.view.actions.focus + d));
      draw();
      return;
    }
    const n = state.layout.focusables.length;
    if (!n) { scroll(d * 20); return; }
    state.view.focus = Math.max(0, Math.min(n - 1, state.view.focus + d));
    const hit = state.layout.hits.find((h) => h.focus === state.view.focus);
    if (!hit) scroll(d * 22);
    draw();
  }

  function page() { /* Spec 033: kein Blättern mehr, es gibt nur die Übersichtskarte */ }

  function scroll(dy) {
    const max = Math.max(0, state.layout.contentHeight - Render.CONTENT + 6);
    state.view.scroll = Math.max(0, Math.min(max, state.view.scroll + dy));
    draw();
  }

  // ---------- Aufnahme ----------

  function micAvailable() {
    return window.isSecureContext && navigator.mediaDevices && window.MediaRecorder;
  }

  async function startRecording() {
    if (state.recording || !state.csrf) return;
    if (!micAvailable()) { setInfo("Mikrofon braucht HTTPS. Texteingabe nutzen."); return; }
    try {
      const media = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(media);
      const parts = [];
      rec.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
      state.recording = { rec, media, parts, t0: Date.now() };
      state.recording.timer = setInterval(() => {
        draw();
        if (Date.now() - state.recording.t0 > MAX_RECORD_MS) stopRecording();
      }, 200);
      rec.start();
      $("rec").classList.add("on");
      draw();
    } catch (e) { setInfo("Kein Zugriff aufs Mikrofon"); }
  }

  function stopRecording() {
    const r = state.recording;
    if (!r) return;
    state.recording = null;
    clearInterval(r.timer);
    $("rec").classList.remove("on");
    const ms = Date.now() - r.t0;
    r.rec.onstop = () => {
      r.media.getTracks().forEach((t) => t.stop());
      if (ms < 500) { setInfo("Zu kurz. Taste halten und sprechen.", 4000); return; }
      enqueue(new Blob(r.parts, { type: r.rec.mimeType })).catch((e) => setInfo(`Aufnahme nicht gespeichert (${e.message})`));
    };
    r.rec.stop();
    draw();
  }

  // Aufnahme → 16 kHz mono 16 Bit (s16le), Upload über den Chunk-Ingest (fortsetzbar).
  async function toPcm(blob) {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    let decoded;
    try { decoded = await ctx.decodeAudioData(await blob.arrayBuffer()); } finally { ctx.close(); }
    const off = new OfflineAudioContext(1, Math.ceil(decoded.duration * RATE), RATE);
    const src = off.createBufferSource();
    src.buffer = decoded;
    src.connect(off.destination);
    src.start();
    const samples = (await off.startRendering()).getChannelData(0);
    const out = new DataView(new ArrayBuffer(samples.length * 2));
    for (let i = 0; i < samples.length; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      out.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Uint8Array(out.buffer);
  }

  // ---------- Ausgangspuffer für Aufnahmen (offline, im Hintergrund) ----------
  // Jede Aufnahme bekommt sofort ihre ID (Idempotenz beim Server: gleiche ID, gleiche Chunks, doppeltes „done“
  // wird ignoriert) und liegt als PCM in IndexedDB, bis sie ganz hochgeladen ist. Kein Netz oder Fehler beim
  // Senden: Neuversuch mit Backoff (2 s … 5 min) und sofort, wenn der Browser wieder online ist. Die Bedienung
  // blockiert nie; die Fußzeile zeigt „↑ 12/48 KB · 2 warten“. Ohne IndexedDB (privater Modus) nur im Speicher.
  const outbox = (() => {
    const DB = "pdc-ausgang", STORE = "aufnahmen";
    let db = null, mem = [], busy = false, timer = null, delay = 2000, progress = null, waiting = 0;

    function open() {
      if (db !== null) return Promise.resolve(db);
      return new Promise((resolve) => {
        try {
          const req = indexedDB.open(DB, 1);
          req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: "id" });
          req.onsuccess = () => { db = req.result; resolve(db); };
          req.onerror = () => { db = false; resolve(false); };
        } catch (_) { db = false; resolve(false); }
      });
    }
    function tx(mode, fn) {
      return open().then((d) => new Promise((resolve, reject) => {
        if (!d) { resolve(fn(null)); return; }
        const t = d.transaction(STORE, mode), store = t.objectStore(STORE);
        let out;
        t.oncomplete = () => resolve(out);
        t.onerror = () => reject(t.error);
        Promise.resolve(fn(store)).then((v) => { out = v; });
      }));
    }
    const req = (r) => new Promise((resolve, reject) => { r.onsuccess = () => resolve(r.result); r.onerror = () => reject(r.error); });

    async function all() {
      const d = await open();
      if (!d) return mem.slice();
      return new Promise((resolve, reject) => {
        const r = d.transaction(STORE).objectStore(STORE).getAll();
        r.onsuccess = () => resolve(r.result.sort((x, y) => x.t - y.t));
        r.onerror = () => reject(r.error);
      });
    }
    async function put(item) {
      if (!(await open())) { mem.push(item); return; }
      await tx("readwrite", (st) => req(st.put(item)));
    }
    async function drop(id) {
      if (!(await open())) { mem = mem.filter((x) => x.id !== id); return; }
      await tx("readwrite", (st) => req(st.delete(id)));
    }

    async function send(item) {
      const pcm = new Uint8Array(item.pcm), n = Math.ceil(pcm.length / CHUNK);
      const have = new Set((await api("GET", `/rec/${item.id}`)).have);
      let sent = [...have].reduce((sum, i) => sum + Math.min(CHUNK, pcm.length - i * CHUNK), 0);
      for (let i = 0; i < n; i++) {
        if (have.has(i)) continue;
        progress = { sent, total: pcm.length }; draw();
        const part = pcm.slice(i * CHUNK, (i + 1) * CHUNK);
        await api("PUT", `/rec/${item.id}/chunk/${i}`, part, { "Content-Type": "application/octet-stream" });
        sent += part.length;
      }
      progress = { sent: pcm.length, total: pcm.length }; draw();
      await api("POST", `/rec/${item.id}/done`, JSON.stringify({ rate: RATE, chunks: n, format: "s16le" }),
        { "Content-Type": "application/json" });
    }

    async function run() {
      if (busy || !state.csrf) return;
      busy = true;
      clearTimeout(timer); timer = null;
      try {
        for (;;) {
          const items = await all();
          waiting = items.length;
          if (!items.length) { delay = 2000; break; }
          try {
            await send(items[0]);
            await drop(items[0].id);
            delay = 2000;
            setInfo("Aufnahme abgelegt", 4000);
          } catch (e) {
            if (e.message === "401") break;                       // Anmeldung: relogin() läuft, Puffer bleibt
            if (/^HTTP 4/.test(e.message) && e.message !== "HTTP 409" && e.message !== "HTTP 429") {
              await drop(items[0].id);                            // vom Server abgelehnt: nicht endlos senden
              setInfo(`Aufnahme verworfen (${e.message})`, 6000);
              continue;
            }
            timer = setTimeout(run, delay);                       // offline bzw. Fehler: später erneut
            delay = Math.min(delay * 2, 300000);
            break;
          }
        }
      } finally {
        busy = false; progress = null;
        waiting = (await all().catch(() => [])).length;
        draw();
      }
    }

    window.addEventListener("online", () => { delay = 2000; run(); });
    return {
      async add(pcm) {
        await put({ id: rid(), t: Date.now(), pcm: pcm.buffer.slice(pcm.byteOffset, pcm.byteOffset + pcm.byteLength) });
        waiting += 1; draw();
        run();
      },
      run,
      status() {
        const kb = (b) => Math.ceil(b / 1024);
        const rest = progress ? waiting - 1 : waiting;
        const parts = [];
        if (progress) parts.push(`↑ ${kb(progress.sent)}/${kb(progress.total)} KB`);
        if (rest > 0) parts.push(`${rest} ${rest === 1 ? "wartet" : "warten"}`);
        return parts.join(" · ");
      },
    };
  })();

  async function enqueue(blob) {
    setInfo("verarbeite Aufnahme …");
    let pcm;
    try { pcm = await toPcm(blob); } catch (_) { setInfo("Aufnahmeformat nicht lesbar. Texteingabe nutzen."); return; }
    await outbox.add(pcm);
  }

  // ---------- Sitzung ----------

  // Sitzung abgelaufen oder widerrufen: Entwurf sichern, gemeinsame Anmeldeseite der Frontdoor (Spec 011).
  function relogin() {
    if (state.relogin) return;
    state.relogin = true;
    session.set("pdc.draft", $("text").value);
    location.replace(`/login?next=${encodeURI(location.pathname)}`);
  }

  async function startSession() {
    try {
      const r = await fetch("/auth/session", { credentials: "same-origin" });
      if (r.status === 401) { relogin(); return; }
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      state.csrf = (await r.json()).csrf;
      stream();
      outbox.run();          // Aufnahmen aus dem Puffer (auch von früheren Besuchen) nachsenden
    } catch (e) {
      setInfo(`keine Verbindung (${e.message})`);
      setTimeout(startSession, 5000);
    }
  }

  $("logout").addEventListener("click", async () => {
    try {
      await fetch("/auth/logout", { method: "POST", headers: { "X-PDC-CSRF": state.csrf }, credentials: "same-origin" });
    } catch (_) { /* Cookie verfällt ohnehin */ }
    for (const k of ["pdc.cards", "pdc.since"]) store.del(k);   // geteilter Rechner: nichts liegen lassen
    session.set("pdc.draft", "");
    state.relogin = true;
    location.replace("/login");
  });

  // ---------- Bedienung ----------

  $("text-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const t = $("text").value.trim();
    if (!t || !state.csrf) return;
    $("text").value = "";
    session.set("pdc.draft", "");
    sendText(t);
  });

  const recBtn = $("rec");
  // Erneut drücken beendet eine Aufnahme, deren Loslassen verloren ging (z. B. Finger vom Knopf gerutscht)
  recBtn.addEventListener("pointerdown", (e) => { e.preventDefault(); if (state.recording) stopRecording(); else startRecording(); });
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) recBtn.addEventListener(ev, stopRecording);
  if (!micAvailable()) $("mic-hint").hidden = false;

  const typing = () => ["INPUT", "TEXTAREA"].includes(document.activeElement && document.activeElement.tagName);

  // Menü (Spec 012): letzte Karten, Status, Hilfe, Abmelden
  const panel = $("panel");
  function menu(open) {
    panel.hidden = !open;
    $("menu").setAttribute("aria-expanded", String(open));
    if (open) $("panel-close").focus(); else canvas.focus({ preventScroll: true });
  }
  $("menu").addEventListener("click", () => menu(panel.hidden));
  $("panel-close").addEventListener("click", () => menu(false));

  // Texteingabe in der schmalen Leiste: als Leiste über der Karte einblenden
  function textBar(open) {
    document.body.classList.toggle("typing", open);
    if (open) $("text").focus(); else if (document.activeElement === $("text")) $("text").blur();
  }
  $("type").addEventListener("click", () => textBar(!document.body.classList.contains("typing")));
  $("text").addEventListener("keydown", (e) => { if (e.key === "Escape") textBar(false); });
  $("text-form").addEventListener("submit", () => textBar(false));

  document.addEventListener("keydown", (e) => {
    if (typing() || e.ctrlKey || e.metaKey || e.altKey) return;
    if (!panel.hidden) { if (e.key === "Escape") { e.preventDefault(); menu(false); } return; }
    const keys = {
      ArrowLeft: () => page(-1),
      ArrowRight: () => page(1),
      ArrowUp: () => moveFocus(-1),
      ArrowDown: () => moveFocus(1),
      Enter: activate,
      a: activate,
      A: activate,
      b: back,
      B: back,
      Escape: back,
      Backspace: back,
      t: () => textBar(true),
      PageUp: () => scroll(-60),
      PageDown: () => scroll(60),
      " ": () => { if (!e.repeat) startRecording(); },
    };
    if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
  });
  document.addEventListener("keyup", (e) => { if (e.key === " " && !typing()) stopRecording(); });

  canvas.addEventListener("wheel", (e) => { e.preventDefault(); scroll(e.deltaY > 0 ? 20 : -20); }, { passive: false });
  // Klick und Tippen: offenes Overlay → Eintrag wählen, daneben schließen;
  // sonst Checklistenpunkt fokussieren und Aktionen öffnen (abgehakt wird erst im Overlay).
  // Spec 033: Bei offenem Fenster zählen nur Klicks ins Fenster; ein Klick daneben schließt die Aktionen.
  canvas.addEventListener("click", (e) => { if (windows().length) { if (state.view.actions) back(); } else onClick(e, canvas); });
  win.addEventListener("click", (e) => onClick(e, win));
  function onClick(e, el) {
    const r = el.getBoundingClientRect();
    const x = (e.clientX - r.left - el.clientLeft) * (PROFILE.W / el.clientWidth);
    const y = (e.clientY - r.top - el.clientTop) * (PROFILE.H / el.clientHeight);
    const hit = state.layout.hits.find((h) => x >= h.x && x < h.x + h.w && y >= h.y && y < h.y + h.h);
    if (state.view.actions) {
      if (hit && hit.action !== undefined) confirm(hit.action); else back();
    } else if (hit && hit.focus !== undefined) {
      state.view.focus = hit.focus;
      draw();
      activate();
    }
  }
  for (const [id, fn] of [["prev", () => page(-1)], ["next", () => page(1)],
    ["up", () => moveFocus(-1)], ["down", () => moveFocus(1)], ["a", activate], ["b", back]]) {
    $(id).addEventListener("click", fn);
  }

  // ---------- Größe ----------

  const wrap = $("screen-wrap");
  // Canvas so groß wie möglich im Seitenverhältnis 5:3, ohne dass die Seite scrollt (Spec 012).
  // Vergrößert wird ohne Glättung (nächster Nachbar). Render.fitScale wählt ganzzahlige
  // Gerätepixel je Kartenpixel, wenn das höchstens 15 % Größe kostet, sonst stufenlos.
  function fitScreen() {
    const inset = 8; // Innenabstand von .screen-wrap (2 × 4 px) für Ring und Schatten
    const w = wrap.clientWidth - inset, h = wrap.clientHeight - inset;
    if (w <= 0 || h <= 0) return;
    const dpr = window.devicePixelRatio || 1;
    const k = Render.fitScale(w, h, dpr, PROFILE.name);
    if (!k) return;
    devScale = k;
    canvas.width = Math.max(1, Math.floor(PROFILE.W * k));
    canvas.height = Math.max(1, Math.floor(PROFILE.H * k));
    canvas.style.width = canvas.width / dpr + "px";
    canvas.style.height = canvas.height / dpr + "px";
    present();
  }
  function present() {
    const c = canvas.getContext("2d");
    c.imageSmoothingEnabled = false;
    c.drawImage(fb, 0, 0, canvas.width, canvas.height);
    const open = windows().length > 0;
    win.hidden = !open;
    canvas.classList.toggle("dim", open);
    if (!open) return;
    // Fenster etwas kleiner als die Karte, mittig darüber, ebenfalls ohne Glättung
    const dpr = window.devicePixelRatio || 1;
    const k = Render.fitScale(canvas.clientWidth * 0.86, canvas.clientHeight * 0.86, dpr, PROFILE.name) || devScale;
    const w = Math.max(1, Math.floor(PROFILE.W * k)), h = Math.max(1, Math.floor(PROFILE.H * k));
    if (win.width !== w || win.height !== h) { win.width = w; win.height = h; }
    win.style.width = w / dpr + "px";
    win.style.height = h / dpr + "px";
    const cw = win.getContext("2d");
    cw.imageSmoothingEnabled = false;
    cw.drawImage(fbw, 0, 0, w, h);
  }
  if (window.ResizeObserver) new ResizeObserver(fitScreen).observe(wrap);
  window.addEventListener("resize", fitScreen);
  window.addEventListener("orientationchange", fitScreen);

  // ---------- Start ----------

  if (!PROFILE.interactive) {
    $("profile").textContent = `Kartenprofil ${PROFILE.name}, Theme ${THEME} (Vorschau, ohne Aktionen)`;
    canvas.setAttribute("aria-label", `Karte im Profil ${PROFILE.name}`);
  }
  $("text").value = session.get("pdc.draft");
  $("text").addEventListener("input", () => session.set("pdc.draft", $("text").value));
  fitScreen();
  draw();
  // Tiles und Schrift (Spec 010); bis dahin zeigt das Display eine Lademeldung
  (function loadAssets() {
    Render.load().then(draw, () => { draw(); setTimeout(loadAssets, 5000); });
  })();
  startSession();
})();
