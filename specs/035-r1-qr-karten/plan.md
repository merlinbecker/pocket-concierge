# Implementation Plan: QR-Code für den R1 direkt auf /karten/

**Branch**: `035-r1-qr-karten` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

Kleine Ergänzung der Seite `/karten/`: neue Datei `static/r1qr.js` (Inhalt wie `tools/r1_qr.py`, Matrix und SVG), unveränderte Bibliothek `static/vendor/qrcode.js`, Anzeige in `app.js`/`index.html`, zwei Einträge in `UI_FILES` (`app.py`). Kein neuer Endpunkt, keine Änderung an Frontdoor oder CSP.

## Technical Context

JavaScript ohne Build, Python 3.11 (FastAPI). Tests: pytest (`karten/tests`), `node --test karten/tests/js/r1qr.test.js` (ruft `python3 tools/r1_qr.py --json` als Gegenprobe). Neu zur Laufzeit nur die übernommene Datei `qrcode.js` (MIT), keine Paketverwaltung.

## Constitution Check

- Generisch: Host aus `location`, Beispiele mit `example.invalid`, keine Schlüssel im Repo. ✔
- Sicher: Schlüssel bleibt im Browser; kein CDN, kein Online-Generator; CSP unverändert. ✔
- Testbar ohne echte Abhängigkeiten: eigener kleiner QR-Leser im Test statt zbar o. Ä. ✔
- Architektur aktuell: arc42 5, 8, 9 (ADR 71) im selben Commit. ✔
- Diagramme: keine neuen.

## Entscheidungen

1. **Bibliothek** `qrcode-generator` 2.0.4: einmalig per `curl` aus der npm-Registry, Integrität (sha512) gegen die Registry geprüft, `dist/qrcode.js` gleich mit der Datei im GitHub-Tag `js2.0.4`. Verworfen: eigener Encoder (mehr eigener Code für Reed-Solomon und Masken), Bibliothek per CDN (ein fremder Dienst sähe, wann ein Gerät angelegt wird; CSP müsste gelockert werden), serverseitig zeichnen (Schlüssel und Bild gingen durch eine weitere Antwort, ohne Mehrwert).
2. **Auslieferung** über `UI_FILES` (`qrcode.js` → `vendor/qrcode.js`, `r1qr.js`): Whitelist, `vendor/README.md` und Lizenz bleiben 404.
3. **SVG über DOM** statt Canvas oder `data:`-Bild: skaliert scharf, kein `innerHTML`, kein Inline-Stil, passt zu `default-src 'self'`.
4. **Adresse editierbar** (siehe Spec), Fehler aus `payload()` erscheinen statt des Bildes.
5. **UTF-8** für den Byte-Modus (`stringToBytesFuncs['UTF-8']`), nur während der Erzeugung gesetzt.
