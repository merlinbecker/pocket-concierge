# Implementation Plan: Web zeigt beim Öffnen nur die Tageskarte

**Branch**: `051-web-nur-tageskarte` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## Summary

Die Web-UI zeigt Fenster nur noch, wenn sie zu einer Eingabe aus diesem Tab gehören (Kennungen von Aufnahme, Interaktion und `/task-text`), und speichert nur die Tageskarte. Der Kartenverteiler stellt Quittungen ohne Zielgerät nur an Bestandsgeräte zu; pocket-server merkt sich im Bestandsweg die Herkunft je Auftrag und liefert Karten eines Auftrags nur an dieselbe Herkunft.

## Technical Context

JavaScript ohne Build (Web), Python 3.11 mit SQLite (pocket-server, Kartenverteiler). Tests: `node --test server/web/test/*.test.js clients/r1/test/*.test.js`, `pytest -q karten/tests`, getrennt `pytest -q server/tests`.

## Constitution Check

Client bleibt dumm (eine Menge Kennungen, keine Darstellungslogik), keine neue Abhängigkeit, Konfiguration unverändert, keine persönlichen Daten, Tests ohne Live-Daten: erfüllt.

## Änderungen

- `server/web/app.js`: `mine` (Kennungen der Sitzung), `held` (zurückgehaltene Fenster), `ownWindow`, `remember`; Laden und Formatwechsel nur mit Tageskarte; `save()` speichert nur die Tageskarte; `sendText` merkt den `job`, `sendInteraction` und der Ausgangspuffer die IDs.
- `karten/pocket_karten/core.py`: `_distribute`: Typ `eingang` ohne Ziel nur an Geräte mit `bestand=1`.
- `server/main.py`: Spalte `jobs.herkunft`, gesetzt bei `/rec/{id}/done`, in `submit_input` und `handle_interaction`; `enqueue` behält sie; `/inbox` und `/events` des Bestandswegs filtern danach.
- Tests: `server/web/test/app.test.js`, `karten/tests/test_nur_tageskarte.py`, `server/tests/test_web_nur_tageskarte.py` (neu).
