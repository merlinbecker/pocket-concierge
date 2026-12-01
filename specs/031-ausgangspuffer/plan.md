# Implementation Plan: Ausgangspuffer für Aufnahmen (Web)

**Spec**: [spec.md](spec.md)

`server/web/app.js`: `outbox` (IndexedDB-Store, Worker `run()` mit Backoff, `status()` für die Fußzeile), `enqueue()` statt direktem `upload()`; Start beim Sitzungsbeginn und beim Ereignis `online`. Server unverändert, Test für Doppel-Upload in `server/tests/test_stt.py`. Verworfen: Service Worker mit Background Sync (nicht in allen Browsern, mehr Code); erst bei Fehlschlag puffern (zwei Wege statt einem).
