// Ablage für Dateien (Spec 058): Liste, Hochladen mit Fortschritt (roher Körper per XHR), Herunterladen,
// Löschen mit Rückfrage, einfache Ordner. Ohne Bibliothek, ohne Build.
"use strict";

(() => {
  const API = "api/";
  const $ = (id) => document.getElementById(id);
  const state = { csrf: "", folder: "", max: 0 };

  function folderFromHash() {
    const h = decodeURIComponent((location.hash || "").replace(/^#\/?/, ""));
    return h.split("/").filter((p) => p && p !== "." && p !== "..").join("/");
  }

  function size(n) {
    if (n < 1024) return `${n} B`;
    const units = ["KB", "MB", "GB"];
    let v = n / 1024, i = 0;
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
    return `${v.toFixed(1).replace(".", ",")} ${units[i]}`;
  }

  function when(ts) {
    return new Date(ts * 1000).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });
  }

  function say(text) { $("message").textContent = text || ""; }

  async function session() {
    const r = await fetch("/auth/session", { credentials: "same-origin" });
    if (r.status === 401) { location.replace(`/login?next=${encodeURIComponent(location.pathname)}`); return false; }
    if (!r.ok) { say("Sitzung nicht lesbar."); return false; }
    state.csrf = (await r.json()).csrf;
    return true;
  }

  async function post(path, body) {
    const r = await fetch(API + path, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-PDC-CSRF": state.csrf },
      body: JSON.stringify(body),
    });
    let data = {};
    try { data = await r.json(); } catch (_) { /* leer */ }
    if (!r.ok) throw new Error(data.detail || `Fehler ${r.status}`);
    return data;
  }

  function join(folder, name) { return folder ? `${folder}/${name}` : name; }

  function crumbs() {
    const nav = $("crumbs");
    nav.textContent = "";
    const parts = state.folder ? state.folder.split("/") : [];
    const link = (label, path) => {
      const a = document.createElement("a");
      a.href = `#/${path.split("/").map(encodeURIComponent).join("/")}`;
      a.textContent = label;
      return a;
    };
    nav.append(link("Ablage", ""));
    parts.forEach((p, i) => { nav.append(" / ", link(p, parts.slice(0, i + 1).join("/"))); });
  }

  async function load() {
    state.folder = folderFromHash();
    crumbs();
    const r = await fetch(`${API}liste?ordner=${encodeURIComponent(state.folder)}`, { credentials: "same-origin" });
    let data = {};
    try { data = await r.json(); } catch (_) { /* leer */ }
    if (r.status === 401) { location.replace(`/login?next=${encodeURIComponent(location.pathname)}`); return; }
    if (!r.ok) { say(data.detail || `Fehler ${r.status}`); render([]); return; }
    state.max = data.max;
    $("limit").textContent = `Bis ${data.max_mb} MB je Datei.`;
    $("space").textContent = `frei: ${size(data.frei)}`;
    render(data.eintraege || []);
  }

  function render(items) {
    const list = $("list");
    list.textContent = "";
    if (!items.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "Noch nichts hier.";
      list.append(li);
      return;
    }
    for (const it of items) {
      const li = document.createElement("li");
      const path = join(state.folder, it.name);
      const name = document.createElement("a");
      name.className = "name";
      name.textContent = it.typ === "ordner" ? `📁 ${it.name}` : it.name;
      if (it.typ === "ordner") {
        name.href = `#/${path.split("/").map(encodeURIComponent).join("/")}`;
      } else {
        name.href = `${API}datei?pfad=${encodeURIComponent(path)}`;
        name.setAttribute("download", it.name);
      }
      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = (it.typ === "ordner" ? "Ordner" : size(it.groesse)) + " · " + when(it.geaendert);
      const del = document.createElement("button");
      del.type = "button";
      del.className = "del";
      del.textContent = "Löschen";
      del.setAttribute("aria-label", `${it.name} löschen`);
      del.addEventListener("click", async () => {
        const what = it.typ === "ordner" ? `Ordner „${it.name}“ (nur wenn leer)` : `„${it.name}“`;
        if (!window.confirm(`${what} wirklich löschen?`)) return;
        try { await post("loeschen", { pfad: path }); say(`${it.name} gelöscht.`); } catch (e) { say(e.message); }
        load();
      });
      li.append(name, meta, del);
      list.append(li);
    }
  }

  function uploadOne(file, folder, row) {
    return new Promise((resolve) => {
      const bar = row.querySelector("progress");
      const info = row.querySelector(".info");
      if (state.max && file.size > state.max) {
        info.textContent = "zu groß";
        row.classList.add("bad");
        resolve(null);
        return;
      }
      const xhr = new XMLHttpRequest();
      xhr.open("PUT", `${API}hochladen?ordner=${encodeURIComponent(folder)}&name=${encodeURIComponent(file.name)}`);
      xhr.setRequestHeader("X-PDC-CSRF", state.csrf);
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.upload.onprogress = (ev) => {
        if (!ev.lengthComputable) return;
        bar.value = ev.loaded / ev.total;
        info.textContent = `${Math.floor((ev.loaded / ev.total) * 100)} %`;
      };
      xhr.onload = () => {
        let data = {};
        try { data = JSON.parse(xhr.responseText); } catch (_) { /* leer */ }
        if (xhr.status === 200) {
          bar.value = 1;
          info.textContent = data.name && data.name !== file.name ? `abgelegt als ${data.name}` : "abgelegt";
          row.classList.add("ok");
          resolve(data.pfad);
        } else {
          info.textContent = data.detail || (xhr.status === 413 ? "zu groß" : `Fehler ${xhr.status}`);
          row.classList.add("bad");
          resolve(null);
        }
      };
      xhr.onerror = () => { info.textContent = "Verbindung abgebrochen"; row.classList.add("bad"); resolve(null); };
      xhr.send(file);
    });
  }

  async function uploadAll(files) {
    if (!files.length || !state.csrf) return;
    const folder = state.folder;
    const box = $("uploads");
    box.textContent = "";
    const rows = Array.from(files).map((f) => {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = `${f.name} (${size(f.size)})`;
      const bar = document.createElement("progress");
      bar.max = 1;
      bar.value = 0;
      const info = document.createElement("span");
      info.className = "info";
      info.textContent = "wartet";
      li.append(name, bar, info);
      box.append(li);
      return li;
    });
    const done = [];
    for (let i = 0; i < files.length; i++) {   // nacheinander: schont Leitung und Platte
      const pfad = await uploadOne(files[i], folder, rows[i]);
      if (pfad) done.push(pfad);
    }
    say(`${done.length} von ${files.length} ${files.length === 1 ? "Datei" : "Dateien"} abgelegt.`);
    if (done.length) {
      try { await post("fertig", { pfade: done }); } catch (_) { /* Hinweis ist nur Bequemlichkeit */ }
    }
    load();
  }

  function wire() {
    const drop = $("drop");
    ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => {
      e.preventDefault(); drop.classList.add("over");
    }));
    ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => {
      e.preventDefault(); drop.classList.remove("over");
    }));
    drop.addEventListener("drop", (e) => uploadAll(Array.from(e.dataTransfer.files || [])));
    // Außerhalb der Fläche fallen gelassene Dateien nicht im Browser öffnen
    window.addEventListener("dragover", (e) => e.preventDefault());
    window.addEventListener("drop", (e) => e.preventDefault());
    $("pick").addEventListener("change", (e) => {
      const files = Array.from(e.target.files || []);
      e.target.value = "";
      uploadAll(files);
    });
    $("mkdir").addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = $("dirname").value.trim();
      if (!name) return;
      try { await post("ordner", { ordner: state.folder, name }); $("dirname").value = ""; say(""); } catch (err) {
        say(err.message);
      }
      load();
    });
    window.addEventListener("hashchange", load);
  }

  (async () => {
    wire();
    if (await session()) load();
  })();
})();
