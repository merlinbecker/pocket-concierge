// Seite /karten/ des Kartenverteilers (Spec 023, contracts/ui-api.md). Ohne Bibliotheken; alle Texte aus dem
// Server gehen über textContent in die Seite. Seit Spec 040 sind rechte-erweiternde Knöpfe nur mit H1 von außen aus.
"use strict";

(() => {
  const API = "api/";
  const $ = (id) => document.getElementById(id);
  const state = { data: null, selected: "", tailnet: false };

  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "on") for (const [ev, fn] of Object.entries(v)) n.addEventListener(ev, fn);
      else if (k === "class") n.className = v;
      else if (v === true) n.setAttribute(k, "");
      else if (v !== false && v != null) n.setAttribute(k, v);
    }
    for (const kid of kids.flat()) if (kid != null) n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return n;
  }

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)__Host-pkk=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  async function api(method, path, body) {
    const r = await fetch(API + path, {
      method, credentials: "same-origin",
      headers: Object.assign({ "Content-Type": "application/json" }, method === "GET" ? {} : { "X-PKK-CSRF": csrf() }),
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = r.headers.get("content-type")?.includes("json") ? await r.json() : null;
    if (!r.ok) throw new Error((data && (data.message || data.error)) || `HTTP ${r.status}`);
    return data;
  }

  async function act(fn) {
    try { await fn(); await load(); } catch (e) { alert(e.message); }
  }

  const fmt = (ts) => ts ? new Date(ts * 1000).toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "–";
  const ART = { web: "Web", playdate: "Playdate", r1: "Rabbit R1", g1: "Even G1", app: "Weitere App (nur Datenpakete)", picpak: "PicPak" };

  // ---------- Geräte ----------
  function devices() {
    const d = state.data, t = $("geraete");
    t.replaceChildren(el("tr", {}, ["Gerät", "Art", "Format", "Präsenz", "Zuletzt", "Nächstes Aufwachen", "Letzte Zustellung", "Freigabe", "Aktualisierung", ""].map((h) => el("th", {}, h))));
    for (const g of d.geraete) {
      const freigabe = el("select", { on: { change: (e) => act(() => api("POST", `geraete/${g.id}`, { freigabe: e.target.value })) } },
        ["offen", "vertraulich"].map((f) => el("option", { value: f, selected: f === g.freigabe }, f)));
      const upd = g.aktualisierung || {};
      const updText = upd.art === "zeitplan" ? `Zeitplan ${(upd.zeiten || []).join(", ")}; Rotation ${(upd.rotation || []).join(", ") || "neueste"}` : "live";
      const knoepfe = el("td", {},
        g.zustand === "aktiv"
          ? el("button", { on: { click: () => act(() => api("POST", `geraete/${g.id}`, { zustand: "gesperrt" })) } }, "Sperren")
          : el("button", { class: "erweitert", on: { click: () => act(() => api("POST", `geraete/${g.id}`, { zustand: "aktiv" })) } }, "Entsperren"),
        el("button", { class: "erweitert", on: { click: () => act(() => api("POST", `test/${g.id}`)) } }, "Testkarte"),
        el("button", { on: { click: () => { state.selected = g.id; history(); } } }, "Verlauf"),
        g.art === "picpak" ? el("button", { on: { click: () => editProfile(g) } }, "Zeitplan") : null,
        g.art === "picpak" ? el("button", { class: "erweitert", on: { click: () => pullKey(g) } }, g.abruf_schluessel ? "Abruf-Schlüssel neu" : "Abruf-Schlüssel ausstellen") : null,
        el("button", { on: { click: () => confirm(`„${g.name}“ entfernen?`) && act(() => api("DELETE", `geraete/${g.id}`)) } }, "Entfernen"));
      t.append(el("tr", {},
        el("td", {}, g.name, g.gemeinsames_token ? el("div", { class: "warn" }, "gemeinsames Token: neu koppeln, dann sperren") : null,
          g.gaeste ? el("div", { class: "leise" }, "für Gastkonten") : null, g.zustand !== "aktiv" ? el("div", { class: "warn" }, "gesperrt") : null),
        el("td", {}, ART[g.art] || g.art, g.zugang ? el("div", { class: "leise" }, g.zugang) : null,
          g.art === "picpak" ? el("div", { class: "leise" }, pullText(g)) : null),
        el("td", {}, formatText(g)),
        el("td", {}, el("span", { class: g.online ? "punkt an" : "punkt" }), g.online ? "online" : "offline"),
        el("td", {}, fmt(g.zuletzt)), el("td", {}, fmt(g.naechstes_wecken)), el("td", {}, fmt(g.letzte_zustellung)),
        el("td", {}, freigabe, g.art !== "picpak" && g.freigabe === "offen"
          ? el("div", { class: "warn" }, "offen: vertrauliche Karten (Antworten, Tageskarte) kommen hier nicht an") : null),
        el("td", { class: "leise" }, updText), knoepfe));
    }
    for (const sel of document.querySelectorAll("select.vorlage")) {
      sel.replaceChildren(el("option", { value: "" }, "alle Typen aus"), d.geraete.map((g) => el("option", { value: g.id }, `wie ${g.name}`)));
    }
  }

  // Spec 042: zuletzt genutztes Format je Gerät (alt = Karten-JSON, tiles-1 = Tile-Raster); der Rahmen holt ein Bild
  function formatText(g) {
    if (g.art === "picpak") return "Bild";
    if (g.format === "tiles-1") return "tiles-1";
    return g.format === "alt" ? el("span", { class: "warn" }, "alt") : el("span", { class: "leise" }, "–");
  }

  // Spec 039: Bild-Abruf durch den Rahmen (PikPakFeeder)
  function pullText(g) {
    const a = g.letzter_abruf || {};
    if (!g.abruf_schluessel) return "kein Abruf-Schlüssel";
    return a.ts ? `letzter Abruf ${fmt(a.ts)} (${a.status}, ${a.ansicht})` : "noch kein Abruf";
  }

  function pullKey(g) {
    const text = g.abruf_schluessel
      ? `Neuen Abruf-Schlüssel für „${g.name}“ ausstellen? Der alte gilt dann sofort nicht mehr.`
      : `Abruf-Schlüssel für „${g.name}“ ausstellen? Er wird nur einmal angezeigt.`;
    if (!confirm(text)) return;
    act(() => api("POST", `geraete/${g.id}/abrufschluessel`).then((r) =>
      showKey(`Abruf-Schlüssel für ${g.name} (nur jetzt sichtbar, im PikPakFeeder als Schlüssel der externen Quelle eintragen):`, r.schluessel)));
  }

  function editProfile(g) {
    const upd = g.aktualisierung || {};
    const zeiten = prompt("Zeiten (HH:MM, mit Komma; leer = live, jede Änderung)", (upd.zeiten || ["05:30", "12:00", "18:00"]).join(", "));
    if (zeiten === null) return;
    if (!zeiten.trim()) return act(() => api("POST", `geraete/${g.id}`, { aktualisierung: { art: "live" } }));
    const rotation = prompt("Rotation (Kartentypen in Reihenfolge, mit Komma)", (upd.rotation || ["heute"]).join(", "));
    if (rotation === null) return;
    const takt = prompt("Takt in Minuten zwischen den Zeiten (0 = nur zu den Zeiten)", String(upd.takt_min || 0));
    // Spec 030: Kartentyp nur zur letzten Zeit (Abschluss), leer = keiner
    const abschluss = prompt("Abschluss zur letzten Zeit (heute = Tageskarte in Phase abend; leer = keiner)", upd.abschluss || "");
    if (abschluss === null) return;
    const split = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);
    act(() => api("POST", `geraete/${g.id}`, { aktualisierung: { art: "zeitplan", zeiten: split(zeiten), rotation: split(rotation),
      takt_min: Number(takt) || 0, sofort_bei_abhaken: confirm("Beim Abhaken sofort neu laden?"),
      ...(abschluss.trim() ? { abschluss: abschluss.trim() } : {}) } }));
  }

  // ---------- Matrix und Quellen ----------
  function matrix() {
    const d = state.data, t = $("matrix");
    t.replaceChildren(el("tr", {}, el("th", {}, "Typ"), d.geraete.map((g) => el("th", { class: "mitte" }, g.name, el("div", { class: "leise" }, g.freigabe)))));
    for (const typ of d.typen) {
      t.append(el("tr", {}, el("td", {}, typ.name, el("div", { class: "leise" }, typ.quelle)),
        d.geraete.map((g) => {
          const on = !!(d.matrix[typ.name] || {})[g.id];
          const box = el("input", { type: "checkbox", checked: on, disabled: !state.tailnet && !on,
            on: { change: (e) => act(() => api("POST", "matrix", { typ: typ.name, geraet: g.id, an: e.target.checked })) } });
          return el("td", { class: "mitte" }, box);
        })));
    }
    // Spec 040: Overlays nur zur Anzeige (an bei interaktiven Geräten, aus beim Bilderrahmen)
    const interaktiv = d.geraete.filter((g) => g.interaktiv).map((g) => g.name);
    $("overlay-liste").textContent = `${(d.overlays || []).map((o) => o.name).join(", ") || "–"}: an bei ${interaktiv.join(", ") || "keinem Gerät"}`;
    const q = $("quellen");
    q.replaceChildren(el("tr", {}, el("th", {}, "Quelle"), el("th", {}, "Vorgabe")));
    for (const s of d.quellen) {
      q.append(el("tr", {}, el("td", {}, s.id), el("td", {}, el("select", {
        on: { change: (e) => act(() => api("POST", "quellen", { quelle: s.id, vorgabe: e.target.value })) } },
      ["offen", "vertraulich"].map((v) => el("option", { value: v, selected: v === s.vorgabe, disabled: !state.tailnet && v === "offen" && s.vorgabe !== "offen" }, v))))));
    }
  }

  // ---------- Verlauf mit Vorschau ----------
  async function history() {
    const g = state.data.geraete.find((x) => x.id === state.selected);
    if (!g) return;
    $("verlauf-name").textContent = `– ${g.name}, aktuell`;   // Nachtrag Spec 040: nur das Aktuelle
    const data = await api("GET", `verlauf/${g.id}?n=100`);
    const t = $("verlauf");
    t.replaceChildren(el("tr", {}, ["Zeit", "Typ", "Titel", "Quelle", "Vertraulichkeit", "Ergebnis"].map((h) => el("th", {}, h))));
    for (const e of data.eintraege) {
      const row = el("tr", { on: { click: () => { for (const r of t.querySelectorAll("tr")) r.classList.remove("gewaehlt"); row.classList.add("gewaehlt"); preview(g, e); } } },
        el("td", {}, fmt(e.ts)), el("td", {}, e.typ), el("td", {}, e.title || ""), el("td", { class: "leise" }, e.quelle),
        el("td", {}, e.vertraulichkeit), el("td", {}, e.ergebnis, e.grund ? el("div", { class: "leise" }, e.grund) : null,
          e.abgeleitet ? el("div", { class: "leise" }, "vorgemerkt") : null));
      t.append(row);
    }
  }

  // Spec 042: Vorschau jedes Profils als PNG aus dem Tile-Raster des Servers (kein Zeichnen im Browser)
  function preview(g, e) {
    const img = $("vorschau-bild");
    const fresh = `${API}vorschau/${e.seq}?profil=${encodeURIComponent(g.profil)}`;
    img.hidden = false;
    // Spec 040: Bild nur, solange es das zuletzt gelieferte ist (Speicher des Dienstes), sonst neu gerendert
    img.onerror = () => { img.onerror = null; img.src = fresh; };
    img.src = g.profil === "picpak-400x300" && e.bild ? `${API}bild/${e.bild}` : fresh;
  }

  // ---------- Tageskarte (Spec 043) ----------
  // Raster je Profil vom Server; Bilder aus vorschau/<seq>, neu geladen nur bei geänderter Fassung
  const tk = TagesVorschau.mount(document, $("tk-bilder"), $("tk-raster"));
  window.addEventListener("resize", () => tk.layout());

  async function dayCard() {
    const d = await api("GET", "tageskarte");
    const k = d.karte, h = $("tk-hinweis");
    h.hidden = !d.hinweis;
    h.textContent = d.hinweis || "";
    $("tk-karte").textContent = k ? `– ${k.schluessel}, Fassung ${k.seq} vom ${fmt(k.ts)}${k.vorgerollt ? `, vorgerollt aus ${k.vorgerollt}` : ""}${k.abgeleitet ? ", abgeleitet" : ""}, Quelle ${k.quelle}` : "";
    tk.show(d, API);
  }

  // ---------- Tileset (Nachtrag 02.12. zu Spec 043) ----------
  // Einmal beim Öffnen laden; das Bild wechselt nur mit Variante oder Stil
  const ts = TagesVorschau.mountTileset(document, $("ts-kasten"), { variant: $("ts-variante"), style: $("ts-stil"),
    grid: $("ts-gitter"), info: $("ts-angabe"), legend: $("ts-farben") });
  window.addEventListener("resize", () => ts.layout());
  api("GET", "tileset").then((d) => {
    $("ts-name").textContent = `– ${d.name}, Version ${d.version}, ${d.spalten}×${d.zeilen} Zellen zu ${d.zelle[0]}×${d.zelle[1]}`;
    ts.show(d, API);
  }).catch((e) => { const h = $("ts-hinweis"); h.hidden = false; h.textContent = `Tileset nicht ladbar: ${e.message}`; });

  // ---------- Protokoll ----------
  async function protocol() {
    const p = await api("GET", "protokoll?n=50");
    $("kette").textContent = `– Verkettung: ${p.kette}`;
    const t = $("protokoll");
    t.replaceChildren(el("tr", {}, ["Zeit", "Akteur", "Ereignis", "Daten"].map((h) => el("th", {}, h))));
    for (const e of p.eintraege) t.append(el("tr", {}, el("td", {}, fmt(e.ts)), el("td", {}, e.akteur), el("td", {}, e.ereignis),
      el("td", { class: "leise" }, JSON.stringify(e.daten))));
  }

  // ---------- Formulare ----------
  // Kasten oben fest eingeblendet (sticky) und ins Bild gescrollt, auch am Handy; Schlüssel getrennt vom Text.
  function showKey(text, key = "") {
    hideR1Qr();
    $("schluessel-text").textContent = text;
    const k = $("schluessel"); k.textContent = key; k.hidden = !key;
    $("schluessel-kopieren").hidden = !key;
    $("schluessel-kopiert").textContent = "";
    const box = $("schluessel-box"); box.hidden = false;
    box.scrollIntoView({ block: "start", behavior: "smooth" });
  }
  function hideKey() {
    $("schluessel-text").textContent = ""; $("schluessel").textContent = ""; $("schluessel").hidden = true;
    $("schluessel-kopiert").textContent = "";
    $("schluessel-box").hidden = true;
  }
  async function copyKey() {
    const k = $("schluessel"), msg = $("schluessel-kopiert");
    try { await navigator.clipboard.writeText(k.textContent); msg.textContent = "kopiert"; }
    catch {
      const r = document.createRange(); r.selectNodeContents(k);
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
      msg.textContent = document.execCommand && document.execCommand("copy") ? "kopiert" : "markiert – bitte selbst kopieren";
    }
  }
  $("schluessel-kopieren").addEventListener("click", copyKey);
  $("schluessel-aus").addEventListener("click", () => { hideR1Qr(); hideKey(); });

  function form(id, fn) {
    $(id).addEventListener("submit", (ev) => {
      ev.preventDefault();
      const data = Object.fromEntries(new FormData(ev.target).entries());
      act(async () => { await fn(data); ev.target.reset(); });
    });
  }

  form("f-code", (d) => api("POST", "kopplung", d).then((r) => showKey(`Gerät ${r.geraet} angemeldet. Es holt seinen Schlüssel jetzt selbst ab.`)));
  form("f-browser", (d) => api("POST", "browser", d).then((r) => showKey(`Dieser Browser ist jetzt das Gerät ${r.geraet}. Die Web-UI unter /concierge/ nutzt es nach dem Neuladen.`)));
  form("f-neu", (d) => api("POST", "geraete", Object.assign(d, { gaeste: !!d.gaeste })).then((r) => {
    if (r.schluessel && d.art === "r1") {
      showKey(`Schlüssel für ${r.geraet} (nur jetzt sichtbar; zum Eintippen am R1, falls der QR-Code nicht geht; den QR-Code zeigt der Kasten unter „Gerät anmelden“):`, r.schluessel);
      showR1Qr(r.schluessel);
    } else if (r.schluessel && d.art === "g1") {
      showKey(`Schlüssel für ${r.geraet} (nur jetzt sichtbar; in der G1-App eintragen):`, r.schluessel);
    } else if (r.schluessel && d.art === "app") {
      showKey(`Schlüssel für ${r.geraet} (nur jetzt sichtbar; in der App eintragen; gilt für Datenpakete, Karten sind aus):`, r.schluessel);
    } else showKey(r.schluessel
      ? `Schlüssel für ${r.geraet} (nur jetzt sichtbar, z. B. in config.lua als token eintragen):`
      : `PicPak ${r.geraet} angelegt. Der Kartenverteiler fragt beim Broker eine Freigabe für dienst:pocket-karten an, sobald hochgeladen werden soll.`, r.schluessel || "");
  }));

  // ---------- QR-Code für den Rabbit R1 (Spec 035) ----------
  // Der Schlüssel lebt nur in dieser Closure und im DOM, bis „ausblenden“ oder Neuladen; nie im
  // Browser-Speicher, in der Adresse, im Protokoll oder in einer Anfrage. Erzeugt wird lokal mit vendor/qrcode.js.
  let r1Key = "";
  function drawR1Qr() {
    const box = $("r1qr-bild"), err = $("r1qr-fehler");
    box.replaceChildren(); err.textContent = "";
    if (!r1Key) return;
    try { box.append(R1Qr.svg(document, R1Qr.text($("r1qr-url").value.trim(), r1Key))); }
    catch (e) { err.textContent = e.message; }
  }
  function showR1Qr(key) {
    r1Key = key;
    const url = $("r1qr-url");
    if (!url.value) url.value = `${location.origin}/r1/`;
    $("r1qr").hidden = false;
    drawR1Qr();
  }
  function hideR1Qr() {
    r1Key = "";
    $("r1qr-bild").replaceChildren();
    $("r1qr").hidden = true;
  }
  $("r1qr-url").addEventListener("input", drawR1Qr);
  $("r1qr-aus").addEventListener("click", () => {
    hideR1Qr();
    hideKey();
  });

  async function load() {
    state.data = await api("GET", "uebersicht");
    state.tailnet = state.data.erweitern !== false;   // Spec 040: alles erlaubt, außer mit H1 von außen
    $("wer").textContent = `Angemeldet als ${state.data.akteur} · PicPak: ${{ upload: "Upload", pull: "Abruf durch den Rahmen (kein Upload)" }[state.data.modus.picpak] || "Schatten (kein Upload)"}`;
    const h = $("hinweis");
    h.hidden = state.tailnet;
    h.textContent = state.tailnet ? "" : "Härtung H1: von außen nur ansehen und Rechte mindern (sperren, ausschalten). Anmelden, Einschalten und Freigaben erhöhen im Tailnet.";
    for (const b of document.querySelectorAll(".erweitert")) b.disabled = !state.tailnet;
    devices(); matrix();
    dayCard().catch((e) => { const h = $("tk-hinweis"); h.hidden = false; h.textContent = `Tageskarte nicht ladbar: ${e.message}`; });
    if (state.selected) history().catch(() => {});
    protocol().catch(() => {});
  }

  load().catch((e) => { $("wer").textContent = `Fehler: ${e.message}`; });
  setInterval(() => { if (!document.hidden) load().catch(() => {}); }, 30000);
})();
