// Web-UI von Pocket Concierge: dünner Client für das Kartenprofil 400×240.
// Mit ?profile=picpak Vorschau im Profil picpak-400x300 (E-Ink-Bilderrahmen, Spec 014): ohne Aktionen;
// Farbvariante mit &theme=rot|gelb (Spec 021, ohne Angabe rot).
// Zeigt Karten, schickt Eingaben (Text, Sprache, Auswahl, Abhaken) und bekommt neue Karten per Push.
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
  state.index = state.cards.length;

  const rid = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ---------- Anzeige ----------

  function current() { return state.cards[state.index - 1] || null; }

  function footer() {
    if (state.recording) return `● Aufnahme ${((Date.now() - state.recording.t0) / 1000).toFixed(1)} s`;
    return state.info || { live: "bereit", poll: "bereit (Abfrage)", offline: "keine Verbindung" }[state.link];
  }

  function draw() {
    const card = current();
    const view = Object.assign({}, state.view, { pending: card ? state.pending[card.id] || {} : {} });
    state.layout = Render.draw(fb, card, view, { index: state.index, total: state.cards.length, info: footer() }, PROFILE.name, THEME);
    if (state.view.actions && !state.layout.actions.length) state.view.actions = null;
    present();
    $("a").disabled = !state.layout.actions.length;
    $("b").disabled = !state.view.actions;
    const list = $("recent");
    list.textContent = "";
    state.cards.slice().reverse().forEach((c, i) => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = `${c.title || "?"}${c.kind === "status" ? " …" : ""}`;
      if (state.cards.length - i === state.index) b.setAttribute("aria-current", "true");
      b.addEventListener("click", () => { show(state.cards.length - i); menu(false); });
      li.appendChild(b);
      list.appendChild(li);
    });
    $("link").textContent = { live: "Push verbunden", poll: "Abfrage alle 3 s", offline: "offline" }[state.link];
  }

  function show(i) {
    state.index = Math.max(state.cards.length ? 1 : 0, Math.min(i, state.cards.length));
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
    state.cards = state.cards.slice(-MAX_CARDS);
    store.set("pdc.cards", state.cards);
    store.set("pdc.since", state.since);
    state.info = "";
    show(state.cards.length);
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

  // B bzw. Escape: Overlay schließen
  function back() {
    if (!state.view.actions) return;
    state.view.actions = null;
    draw();
  }

  function confirm(i) {
    const card = current();
    const a = state.layout.actions[i];
    state.view.actions = null;
    if (!card || !a) { draw(); return; }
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

  function page(d) { if (!state.view.actions) show(state.index + d); }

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
      upload(new Blob(r.parts, { type: r.rec.mimeType })).catch((e) => setInfo(`Upload fehlgeschlagen (${e.message})`));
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

  async function upload(blob) {
    setInfo("verarbeite Aufnahme …");
    let pcm;
    try { pcm = await toPcm(blob); } catch (_) { setInfo("Aufnahmeformat nicht lesbar. Texteingabe nutzen."); return; }
    const id = rid();
    const n = Math.ceil(pcm.length / CHUNK);
    await withRetry(async () => {
      const have = new Set((await api("GET", `/rec/${id}`)).have);
      for (let i = 0; i < n; i++) {
        if (have.has(i)) continue;
        setInfo(`lade hoch ${i + 1}/${n}`);
        await api("PUT", `/rec/${id}/chunk/${i}`, pcm.slice(i * CHUNK, (i + 1) * CHUNK), { "Content-Type": "application/octet-stream" });
      }
      await api("POST", `/rec/${id}/done`, JSON.stringify({ rate: RATE, chunks: n, format: "s16le" }), { "Content-Type": "application/json" });
    }, 5);
    setInfo("Aufnahme abgelegt", 4000);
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
  recBtn.addEventListener("pointerdown", (e) => { e.preventDefault(); startRecording(); });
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
  canvas.addEventListener("click", (e) => {
    const r = canvas.getBoundingClientRect();
    const x = (e.clientX - r.left - canvas.clientLeft) * (PROFILE.W / canvas.clientWidth);
    const y = (e.clientY - r.top - canvas.clientTop) * (PROFILE.H / canvas.clientHeight);
    const hit = state.layout.hits.find((h) => x >= h.x && x < h.x + h.w && y >= h.y && y < h.y + h.h);
    if (state.view.actions) {
      if (hit && hit.action !== undefined) confirm(hit.action); else back();
    } else if (hit && hit.focus !== undefined) {
      state.view.focus = hit.focus;
      draw();
      activate();
    }
  });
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
