# Implementation Plan: Bestandsabgleich und 410 für gelöschte Karten

**Branch**: `044-bestand-abgleich` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

Der Kartenverteiler hängt an jede Inbox-Antwort die Liste der gültigen Fassungen des Geräts (`bestand`) und schickt sie im SSE-Strom als Ereignis `bestand`. Interaktionen auf unbekannte oder gelöschte Fassungen ergeben 410; pocket-server tut dasselbe auf dem Bestandsweg und bei Quittungen ohne Eintrag in der Queue. Web, R1 und Playdate verwerfen, was nicht im Bestand steht, und bei 410 die betroffene Karte.

## Technical Context

Python 3.11, FastAPI, SQLite (Kartenverteiler, pocket-server); JavaScript ohne Build (Web, R1); Lua 5.4 (Playdate SDK 3.x). Tests: `pytest -q karten/tests`, getrennt `pytest -q server/tests`, `node --test server/web/test/*.test.js clients/r1/test/app.test.js`, `pytest -q playdate/tests` (lupa).

## Constitution Check

- I Generisch: keine Namen, Hosts oder echten Kartentitel; Testdaten fiktiv. ✔
- II Dünner Client: Der Server sagt, was gilt; Clients vergleichen nur IDs. ✔
- III Robust: Fehlt `bestand`, bleibt alles; kaputte Ereignisse werden ignoriert; der Playdate-Puffer blockiert nicht mehr an 4xx. ✔
- IV Host: kein neuer Dienst, keine Variable, keine Änderung an `host/`. `pocket-update` spielt Server, Kartenverteiler, Web und R1 ein; der Playdate braucht ein neues `.pdx`. ✔
- V Testbar: conftest-Isolation und `livesperre` unverändert, nur Testordner und Attrappen. ✔
- VI Sparsam: eine kleine SQL-Abfrage je Abruf bzw. Stromrunde, Ereignis nur bei Änderung. ✔
- VII/VIII: arc42 6, 8, 9 (ADR 80), 15; Vertrag `specs/023-kartenverteiler/contracts/geraete-api.md` und `specs/042-tilemap-raster/contracts/tile-raster.md` § 3. ✔

## Entscheidungen

1. **`Verteiler.bestand(dev_id)`** in `core.py`: `SELECT z.seq FROM zustellungen z JOIN fassungen f … WHERE z.geraet=? AND z.ergebnis='zugestellt'`; `Verteiler.inbox` hängt das Ergebnis an beide Rückgabewege an. pocket-server reicht Körper und SSE ohnehin unverändert durch.
2. **SSE** (`app.stream`): nach jeder Runde mit weniger als 20 Fassungen `bestand` aus der Inbox-Antwort mit dem zuletzt gesendeten vergleichen und bei Änderung senden; auch mit `once=1`.
3. **410** in `Verteiler.interaction`: `_superseded` gibt für unbekannte Nummern jetzt `{}` (gelöscht) statt `None`; `{}` → 410 `geloescht`, `None` (bestehende Karte, nie zugestellt) → 404, sonst wie Spec 040.
4. **pocket-server**: `/interaction` ohne Kartenverteiler prüft die Kartennummer vor `handle_interaction` (410, außer die Kennung ist schon ein Job). `eingang_client.Gone` (Unterklasse von `Unreachable`) für 404 `unbekannt`; `handle_interaction` fängt sie vor dem Rückfall und antwortet 410.
5. **Web/R1**: `applyBestand(ids)` und `forget(cards)` in `app.js`; Aufruf nach `addCards` in `poll` und für das Ereignis `bestand` im Strom; `sendInteraction` verwirft bei `HTTP 410`.
6. **Playdate**: `Inbox.applyBestand`, `Inbox.forget`, Rückruf `Inbox.onGone` (main.lua: `View.dirty`, im Altformat `show`); `Inbox.receive` gleicht nach dem Einsortieren ab; `outbox.lua` wertet den Status aus (410 verwerfen, dauerhafte 4xx herausnehmen). `pdxinfo` 0.5.1, buildNumber 6.
