// Architektur-Seite (Spec 019): Menü auf dem Telefon, Suche über suche.json, Status aus status.json.
// Ohne Bibliothek, ohne Inline-Skript (CSP script-src 'self'). Alle Texte nur über textContent, kein HTML aus Daten.
"use strict";
(function () {
  var root = document.body.getAttribute("data-root") || "";
  document.documentElement.className += " js";

  // ---------- Menü ----------
  var btn = document.getElementById("menu-btn");
  var nav = document.getElementById("nav");
  if (btn && nav) {
    btn.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // ---------- Suche ----------
  var results = document.getElementById("search-results");
  var input = document.querySelector(".search input");
  var params = new URLSearchParams(window.location.search);
  if (input && params.get("q")) input.value = params.get("q");

  function snippet(text, terms) {
    var low = text.toLowerCase();
    var pos = -1;
    for (var i = 0; i < terms.length && pos < 0; i++) pos = low.indexOf(terms[i]);
    var start = Math.max(0, pos - 80);
    return (start > 0 ? "…" : "") + text.slice(start, start + 220) + (start + 220 < text.length ? "…" : "");
  }

  function search(index, q) {
    var terms = q.toLowerCase().split(/\s+/).filter(function (t) { return t.length > 1; });
    if (!terms.length) return [];
    var hits = [];
    index.forEach(function (e) {
      var t = (e.t || "").toLowerCase(), x = (e.x || "").toLowerCase(), r = (e.r || "").toLowerCase();
      var score = 0;
      for (var i = 0; i < terms.length; i++) {
        var inT = t.indexOf(terms[i]) >= 0, inX = x.indexOf(terms[i]) >= 0, inR = r.indexOf(terms[i]) >= 0;
        if (!inT && !inX && !inR) return;
        score += (inT ? 10 : 0) + (inR ? 2 : 0) + (inX ? 1 : 0);
      }
      hits.push({ e: e, s: score });
    });
    hits.sort(function (a, b) { return b.s - a.s; });
    return hits.slice(0, 50).map(function (h) { return { e: h.e, terms: terms }; });
  }

  function showResults(index, q) {
    results.textContent = "";
    var hits = search(index, q);
    results.appendChild(el("p", "muted", hits.length ? hits.length + (hits.length === 50 ? "+" : "") + " Treffer für „" + q + "“" : "Keine Treffer für „" + q + "“"));
    var ul = el("ul", "results");
    hits.forEach(function (h) {
      var li = el("li");
      var a = el("a", "", h.e.t);
      a.href = root + h.e.u;
      li.appendChild(a);
      li.appendChild(el("div", "where", h.e.r));
      li.appendChild(el("div", "snip", snippet(h.e.x || "", h.terms)));
      ul.appendChild(li);
    });
    results.appendChild(ul);
  }

  if (results) {
    var q = (params.get("q") || "").trim();
    if (!q) {
      results.appendChild(el("p", "muted", "Suchbegriff oben eingeben."));
    } else {
      results.appendChild(el("p", "muted", "Suche …"));
      fetch(root + "suche.json", { cache: "no-cache" })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (index) { showResults(index, q); })
        .catch(function () { results.textContent = ""; results.appendChild(el("p", "note err", "Suchindex nicht ladbar.")); });
    }
  }

  // ---------- Status ----------
  var boxRun = document.getElementById("box-running");
  var boxApp = document.getElementById("box-approvals");

  function fill(box, items, empty, note) {
    var ul = box.querySelector(".items");
    ul.textContent = "";
    if (!items.length) ul.appendChild(el("li", "muted", empty));
    items.forEach(function (it) {
      var li = el("li");
      if (it.link && /^\/[a-z0-9\/_-]*$/.test(it.link)) {
        var a = el("a", "", it.text || it.kind);
        a.href = it.link;
        li.appendChild(a);
      } else {
        li.textContent = it.text || it.kind;
      }
      ul.appendChild(li);
    });
    box.querySelector(".src").textContent = note;
  }

  function loadStatus() {
    fetch(root + "status.json", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (s) {
        var src = s.sources || {};
        var notes = [];
        if (src.github && !src.github.ok) notes.push(src.github.problem);
        if (src.broker && !src.broker.ok) notes.push("Broker: " + src.broker.problem);
        var when = s.generated ? new Date(s.generated).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) : "";
        var note = "Stand " + when + (notes.length ? " · " + notes.join(" · ") : "");
        fill(boxRun, s.running || [], "Nichts läuft gerade (lokal).", note);
        fill(boxApp, s.approvals || [], "Keine Freigabe nötig (Broker).", note);
      })
      .catch(function () {
        fill(boxRun, [], "Status folgt", "status.json nicht ladbar");
        fill(boxApp, [], "Status folgt", "status.json nicht ladbar");
      });
  }
  if (boxRun && boxApp) {
    loadStatus();
    window.setInterval(loadStatus, 60000);
  }
})();
