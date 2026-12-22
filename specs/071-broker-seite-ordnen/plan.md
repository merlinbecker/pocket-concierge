# Implementation Plan: Broker-Seite neu ordnen

**Branch**: `071-broker-seite-ordnen` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

Die Seite bleibt eine einzige HTML-Datei ohne Build. Jeder bisherige Abschnitt wandert in eine Ansicht (`<section class="view" data-route="…">`); ein kleiner Router in `static/nav.js` zeigt je Hash-Adresse genau eine Ansicht, setzt den aktiven Menüpunkt, bildet alte Anker ab und klappt das Menü auf dem Telefon. Die Ids der Formulare und Tabellen bleiben, damit `app.js`, `github.js`, `mcp.js` und `claude.js` kaum Änderungen brauchen. Neu sind die Übersicht (`renderOverview`), die Ansicht „Anfragen“ (offene Repo-Anfragen zusätzlich), die Regeln als Schalter und das seitenweise Protokoll. `style.css` wird neu geschrieben nach den Mustern von Ant Design.

Serverseitig nur lesend: `Store.audit_entries` bekommt `before`, `area`, `identity`; `GET /broker/api/audit` reicht sie durch und liefert `next_before`. `GitHub.requests` bekommt `before` und `closed_only`; neu `GET /broker/api/github/requests`. `nav.js` kommt in die Liste der statischen Dateien.

## Constitution Check

- I. Generisch und öffentlich: nur erfundene Beispielwerte (Tests mit `owner/repo`, `rolle:bauen`); Bildschirmfotos nicht im Repo. ✔
- V. Testbar: Tests für Cursor, Bereich, Identität, Kompatibilität und Schutz der beiden lesenden Endpunkte; Sichtprüfung im Browser bei 360, 412 und 1280 Pixel. ✔
- VI. Sicher: CSP unverändert, keine Inline-Skripte oder -Stile, nichts von fremden Servern, keine neue Abhängigkeit; keine Änderung an Anmeldung, Rechten und bestehenden Endpunkten. ✔
- VII. Doku im selben PR: Anleitungen (Broker, GitHub über den Broker, GitHub-Login, Transkription), arc42 (Entscheidung, Anhang), specs/README, CLAUDE.md, Devlog. ✔

## Entscheidungen

1. **Eigenes CSS nach Ant Design statt antd**: antd braucht React und eine Build-Kette; das hieße Hunderte Pakete in der Lieferkette einer Seite, die den Tresor bedient, und Inline-Stile (CSS-in-JS), für die die CSP gelockert werden müsste. Übernommen werden nur die Muster: Design-Tokens (`#1677ff`, Radius 6, 8-Pixel-Raster, Systemschrift), Layout mit Menü links, Card, Table, Tag, Switch, Formular mit Beschriftung oben. Alles in `style.css` und reinem JavaScript; die CSP bleibt, wie sie ist.
2. **Hash-Adressen statt Pfade**: Der Server liefert weiter nur `/broker/`; keine neuen Routen, nichts an der Frontdoor. Zurück im Browser und Lesezeichen funktionieren trotzdem.
3. **Ids bleiben**: Die Module füllen weiter dieselben Elemente; der Umbau ist vor allem HTML, CSS und der Router. So bleibt das Risiko, eine Funktion zu verlieren, klein, und die Inventur ist prüfbar.
4. **Protokoll nicht im 30-Sekunden-Takt**: Beim Neuladen holt die Seite nur den Zustand und den Prüfstand der Verkettung (`audit?limit=1`); das Protokoll lädt beim Öffnen, Filtern und über „Neu laden“, damit „Weitere laden“ nicht zurückspringt.
5. **Tabellen werden Karten** über CSS (`data-label` je Zelle aus dem Tabellenkopf, gesetzt in `labelTables`), ohne zweite Darstellung im JavaScript.
6. **Regeln als Schalter**: zwei Zustände je Operation, wie die API (`arbeiten`/`freigabe`, Rückkehr zum Standard als `standard`). Feste Regeln ohne Schalter.
7. **„Für“ als Auswahl ohne Serveränderung** (Nachtrag): Der Zustand enthält schon alle Rollen (`roles` aus `PKB_ROLES`) und die Auslieferungsziele (`services`); dazu kommen Identitäten aus Repos, Freigaben, Anfragen und MCP-Vorschlägen. Ein neues Feld im Zustand war deshalb nicht nötig.
8. **Telefon-Liste für Repos**: zweite, kompakte Darstellung (`#gh-repos-list`, `details` je Repo) neben der Tabelle, umgeschaltet per CSS; beide aus denselben Steuerelementen (`ghRepoControls`).

## Betroffene Dateien

`broker/pocket_broker/store.py`, `web.py`, `github/service.py`, `static/index.html`, `static/style.css`, `static/app.js`, `static/github.js`, `static/mcp.js`, neu `static/nav.js`; Tests `broker/tests/test_web_protokoll.py`; Doku `docs/anleitung-broker.md`, `docs/anleitung-github-broker.md`, `docs/anleitung-github-login.md`, `docs/anleitung-transkription.md`, `docs/arc42/09-architekturentscheidungen.md`, `docs/arc42/15-anhang.md`, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

- `setup_broker` startet `pocket-broker` wie bei jedem Update neu (neuer Code, neue statische Dateien). OpenBao bleibt unberührt, der Tresor bleibt entsperrt; offene Anfragen und Freigaben liegen in der Datenbank und bleiben. Die Broker-Sitzung (CSRF) beginnt neu: offene Seiten einmal neu laden.
- Rollen merken davon nichts (Rollen-Socket, `gh.sock` und Git-Gateway unverändert; während des Neustarts kurz nicht erreichbar wie bei jedem Update).
- Mit H1 braucht das Update eine Freigabe (`broker/`).
