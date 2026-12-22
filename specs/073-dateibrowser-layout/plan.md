# Implementation Plan: Dateibrowser im Stil der Broker-Seite

**Branch**: `073-dateibrowser-layout` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Entscheidungen

1. **Eigenes CSS statt gemeinsamer Datei:** Broker und pocket-server sind getrennte Dienste mit eigenen Kennungen und eigenen statischen Dateien. Ein gemeinsames CSS hieße, die Broker-Seite umzubauen oder die Dienste zu koppeln. Übernommen sind nur die Farben, Abstände und Muster.
2. **Sortieren im Browser:** Die Liste kommt ohnehin vollständig; kein neuer Parameter am Server.
3. **Symbole als SVG aus dem Skript** statt Emoji: gleiches Aussehen auf allen Geräten, keine zusätzliche Datei.

## Constitution Check

- V. Testbar: Auslieferung und Schutz der neuen Datei, keine Inline-Stile (`test_dateien.py`). ✔
- VI. Sicher: Server und CSP unverändert. ✔
- VII. Doku im selben PR. ✔

## Betroffene Dateien

`server/web/dateien.{html,js,css}`, `server/web/style.css` (alte Regeln entfernt), `server/main.py` (eine Zeile), `server/tests/test_dateien.py`, Doku.

## Beim Einspielen (`sudo pocket-update`)

`pocket-server` startet wie bei jedem Update neu. Keine neue Einstellung, keine Änderung an der Ablage.
