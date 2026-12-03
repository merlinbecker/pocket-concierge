# Implementation Plan: Geräte zeigen nur die Tageskarte und die Quittung

**Branch**: `045-geraete-nur-tageskarte` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## Summary

Der Kartenverteiler filtert Fenster an Geräten auf eine Liste von Typen (`PKK_GERAETE_FENSTER`, Standard `eingang test`) und nimmt beim Start zurück, was nicht mehr zusteht. Neue Geräteaktion `close` und jede Auswahl auf einem Fenster schreiben „geschlossen“ je Gerät und Karte; `_distribute` hält spätere Fassungen dort zurück. Web, R1 und Playdate melden das Wegklicken.

## Technical Context

Python 3.11, SQLite (Kartenverteiler, pocket-server); JavaScript ohne Build (Web, R1); Lua (Playdate SDK 3.x). Tests: `pytest -q karten/tests`, getrennt `pytest -q server/tests`, `node --test server/web/test/*.test.js clients/r1/test/app.test.js`, `pytest -q playdate/tests`.

## Constitution Check

Client bleibt dumm (eine Aktion mehr, keine Logik), Konfiguration über Umgebung, keine persönlichen Daten, Tests ohne Live-Daten: erfüllt.

## Änderungen

- `karten/pocket_karten/config.py`: `device_overlays` aus `PKK_GERAETE_FENSTER`.
- `karten/pocket_karten/store.py`: Tabelle `geschlossen (karte, geraet, ts)`.
- `karten/pocket_karten/core.py`: `is_on` mit Filter, `_withdraw_all` beim Start, `close`, Aktion `close` in `interaction`, Auswahl schließt mit, `_distribute` mit Grund `geschlossen`.
- `karten/pocket_karten/aufbewahrung.py`: `geschlossen` mit der Karte aufräumen.
- `server/main.py`: `close` auf dem Bestandsweg.
- `server/web/app.js`, `clients/r1/app.js`: `sendClose` in `dismiss`.
- `playdate/source/view.lua`: `View.close` legt `close` in den Puffer; `pdxinfo` 0.5.2 (buildNumber 7).
