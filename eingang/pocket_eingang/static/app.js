// UI /eingang/ (Spec 024): Einträge nach Thema, Umordnen per Ziehen und Knöpfen, Quota, Ausgang. Ohne Bibliotheken.
(() => {
  "use strict";
  const API = "/eingang/api";
  const STATE = { received: "abgelegt", transcribed: "transkribiert", triaged: "eingeordnet", queued: "wartet",
    in_progress: "in Arbeit", done: "erledigt", parked: "geparkt", error: "Fehler" };
  const ART = { idee: "Idee", aufgabe: "Aufgabe", termin: "Termin", frage: "Frage" };
  const $ = (id) => document.getElementById(id);
  let data = null;
  let dragged = null;
  const marked = new Set();

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)__Host-pqe=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") e.className = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids.flat()) if (k !== null && k !== undefined) e.append(k.nodeType ? k : String(k));
    return e;
  }

  function when(ts) {
    if (!ts) return "–";
    const d = new Date(ts * 1000);
    return d.toLocaleString("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function info(text) { $("info").textContent = text || ""; }

  async function post(path, body) {
    const r = await fetch(API + path, { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-PQE-CSRF": csrf() }, body: JSON.stringify(body) });
    const out = await r.json().catch(() => ({}));
    if (!r.ok) { info(out.message || `Fehler ${r.status}`); throw new Error(out.error || r.status); }
    info("");
    await load();
    return out;
  }

  async function load() {
    const r = await fetch(API + "/uebersicht", { credentials: "same-origin" });
    if (r.status === 401) { location.href = "/login?next=/eingang/"; return; }
    if (!r.ok) { info(`Übersicht nicht ladbar (${r.status})`); return; }
    data = await r.json();
    draw();
  }

  function drawQuota(q) {
    const box = $("quota");
    box.replaceChildren();
    const mode = { normal: "normal", save: "Sparbetrieb (nur dringende)", paused: "Pause" }[q.modus] || q.modus;
    box.append(el("span", { class: q.modus === "paused" ? "pause" : "" }, "Quota: ", el("b", {}, mode)));
    if (q.pause_bis) box.append(el("span", { class: "pause" }, "bis ", el("b", {}, when(q.pause_bis))));
    if (q.woche !== null && q.woche !== undefined) box.append(el("span", {}, "Woche ", el("b", {}, `${q.woche} %`)));
    if (q.fuenf_h !== null && q.fuenf_h !== undefined) box.append(el("span", {}, "5 h ", el("b", {}, `${q.fuenf_h} %`)));
    const t = q.triage_24h || {};
    box.append(el("span", {}, "Triage 24 h: ", el("b", {}, `${t.aufrufe || 0} Aufrufe`), `, ${t.token || 0} Token`));
  }

  function button(label, title, fn, enabled = true) {
    return el("button", { type: "button", title, disabled: !(enabled && data.schreiben), onclick: fn }, label);
  }

  function entryNode(e, theme) {
    const waiting = e.zustand === "queued" || e.zustand === "triaged";
    const movable = ["received", "transcribed", "triaged", "queued", "parked"].includes(e.zustand);
    const li = el("li", { class: "eintrag", "data-id": e.id, draggable: movable && data.schreiben ? "true" : false });
    const pick = el("input", { type: "checkbox", title: "zum Zusammenlegen markieren", disabled: !data.schreiben,
      checked: marked.has(e.id), onchange: (ev) => { ev.target.checked ? marked.add(e.id) : marked.delete(e.id); } });
    li.append(el("div", { class: "kopf" }, pick,
      el("span", { class: "platz" }, e.platz ? `#${e.platz}` : ""),
      el("span", { class: `badge ${e.zustand}` }, STATE[e.zustand] || e.zustand),
      e.dringend ? el("span", { class: "badge dringend" }, "dringend") : null,
      e.typ ? el("span", { class: "badge" }, ART[e.typ] || e.typ) : null,
      e.park_grund ? el("span", { class: "badge" }, e.park_grund) : null,
      e.warnung ? el("span", { class: "badge warn", title: e.warnung }, "Geheimnis maskiert") : null,
      el("span", { class: "meta" }, `${e.geraet || "?"} · ${when(e.erstellt)} · ${e.art}` +
        (e.ziel_rolle ? ` · für ${e.ziel_rolle}` : "") + (e.einordnung ? ` · ${e.einordnung}` : ""))));
    if (e.kurz) li.append(el("strong", {}, e.kurz));
    li.append(el("div", { class: "text" }, e.text || (e.art === "sprache" ? "(wird transkribiert …)" : "")));
    if (e.notiz) li.append(el("div", { class: "meta" }, `Notiz: ${e.notiz}`));
    const k = el("div", { class: "knoepfe" });
    k.append(
      button("↑", "nach oben", () => post("/reorder", { id: e.id, platz: Math.max(1, (e.platz || 2) - 1) }), waiting),
      button("↓", "nach unten", () => post("/reorder", { id: e.id, platz: (e.platz || 0) + 1 }), waiting),
      button(e.dringend ? "normal" : "dringend", "Priorität", () =>
        post("/aktion", { id: e.id, aktion: "prio", wert: e.dringend ? "normal" : "dringend" }), e.zustand !== "done"),
      button("parken", "später bearbeiten", () => post("/aktion", { id: e.id, aktion: "park", grund: "spaeter" }),
        ["queued", "in_progress"].includes(e.zustand)),
      button("einreihen", "wieder einreihen", () => post("/aktion", { id: e.id, aktion: "requeue" }),
        ["parked", "error", "in_progress"].includes(e.zustand)),
      button("erledigt", "als erledigt markieren", () => post("/aktion", { id: e.id, aktion: "done" }),
        ["queued", "parked", "error", "in_progress"].includes(e.zustand)),
      button("zusammenlegen", "markierte Einträge hier hinein", () => {
        const ids = [...marked].filter((x) => x !== e.id);
        if (!ids.length) { info("Erst andere Einträge anhaken."); return; }
        post("/merge", { ziel: e.id, ids }).then(() => marked.clear());
      }, ["triaged", "queued", "parked"].includes(e.zustand)),
      el("button", { type: "button", onclick: () => detail(e.id) }, "Verlauf"));
    li.append(k);
    li.addEventListener("dragstart", (ev) => { dragged = e.id; ev.dataTransfer.effectAllowed = "move"; });
    li.addEventListener("dragover", (ev) => { if (dragged && dragged !== e.id) { ev.preventDefault(); li.classList.add("drop"); } });
    li.addEventListener("dragleave", () => li.classList.remove("drop"));
    li.addEventListener("drop", (ev) => {
      ev.preventDefault(); ev.stopPropagation(); li.classList.remove("drop");
      if (dragged && dragged !== e.id) post("/reorder", { id: dragged, vor: e.id, thema: theme });
      dragged = null;
    });
    return li;
  }

  function themeNode(t, index, count) {
    const box = el("section", { class: "thema", "data-thema": t.name });
    box.append(el("h3", {}, el("span", {}, t.titel || t.name, " ", el("small", { class: "meta" }, `(${t.eintraege.length})`)),
      el("span", { class: "knoepfe" },
        t.name ? button("↑", "Thema nach oben", () => post("/thema", { name: t.name, platz: index }), index > 1) : null,
        t.name ? button("↓", "Thema nach unten", () => post("/thema", { name: t.name, platz: index + 2 }), index < count) : null)));
    const ul = el("ul", { class: "liste" });
    for (const e of t.eintraege) ul.append(entryNode(e, t.name));
    box.append(ul);
    if (t.name) {
      box.addEventListener("dragover", (ev) => { if (dragged) { ev.preventDefault(); box.classList.add("drop"); } });
      box.addEventListener("dragleave", () => box.classList.remove("drop"));
      box.addEventListener("drop", (ev) => {
        ev.preventDefault(); box.classList.remove("drop");
        if (dragged) post("/reorder", { id: dragged, thema: t.name });
        dragged = null;
      });
    }
    return box;
  }

  function draw() {
    drawQuota(data.quota || {});
    const st = data.status.zustaende;
    const vorher = st.received + st.transcribed;
    $("zahl").textContent = `${st.queued} wartend, ${st.in_progress} in Arbeit, ${st.parked} geparkt` +
      (vorher ? `, ${vorher} vor der Einordnung` : "") + (st.error ? `, ${st.error} Fehler` : "") +
      (data.schreiben ? "" : " · nur lesen");
    const shown = data.themen.filter((t) => t.eintraege.length);
    const box = $("themen");
    box.replaceChildren(...shown.map((t) => themeNode(t, data.themen.indexOf(t), data.themen.length)));
    if (!shown.length) box.append(el("p", { class: "meta" }, "Nichts im Eingang."));
    $("erledigt").replaceChildren(...data.erledigt.map((e) => el("li", { class: "eintrag" },
      el("span", { class: "meta" }, `${when(e.seit)} · ${e.thema || "–"} · `), e.kurz || (e.text || "").slice(0, 80))));
    const a = data.ausgang;
    $("ausgang-zahl").textContent = `${a.offen} offen, ${a.fragen} Fragen`;
    $("ausgang").replaceChildren(...a.eintraege.map((o) => el("li", { class: "ausgang-eintrag" },
      el("div", { class: "kopf" }, el("span", { class: `badge ${o.status}` }, o.status),
        el("span", { class: "badge" }, o.art), el("span", { class: "meta" }, `${o.rolle} · ${when(o.erstellt)}` +
          (o.thema ? ` · ${o.thema}` : ""))),
      el("div", { class: "text" }, o.text),
      o.notiz ? el("div", { class: "meta" }, `Notiz: ${o.notiz}`) : null,
      el("div", { class: "knoepfe" },
        button("besprochen", "", () => post(`/ausgang/${o.id}`, { status: "besprochen" }), o.status === "offen"),
        button("entschieden", "", () => {
          const notiz = prompt("Entscheidung (optional):") || "";
          post(`/ausgang/${o.id}`, { status: "entschieden", notiz });
        }, o.status !== "entschieden"),
        button("wieder offen", "", () => post(`/ausgang/${o.id}`, { status: "offen" }), o.status !== "offen")))));
    if (!a.eintraege.length) $("ausgang").append(el("li", { class: "meta" }, "Nichts im Ausgang."));
  }

  async function detail(id) {
    const r = await fetch(`${API}/eintrag/${encodeURIComponent(id)}`, { credentials: "same-origin" });
    if (!r.ok) return;
    const e = await r.json();
    $("detail-inhalt").replaceChildren(el("h3", {}, `Eintrag ${e.id}`), el("p", { class: "text" }, e.text || ""),
      el("ol", {}, ...e.verlauf.map((v) => el("li", {}, `${when(v.ts)}: ${v.von || "–"} → ${v.nach}, ${v.grund} (${v.akteur})`))));
    $("detail").showModal();
  }

  load();
  setInterval(() => { if (!document.hidden && !dragged) load(); }, 15000);
})();
