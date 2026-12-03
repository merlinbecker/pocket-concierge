# Implementation Plan: Geräteprofil Even Realities G1

**Branch**: `050-profil-g1` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)

## Summary

Ein neues Kartenprofil im Tile-Raster-Renderer mit eigener, kompakter Tageskarte über zwei Seiten, dazu die Art `g1` im Kartenverteiler und die Vorschau auf `/karten/`. Die Brille selbst bedient eine Begleit-App in einem eigenen Repo; hier entstehen nur die Server-Seite und die Doku des Gegenstücks.

## Technical Context

Python 3.11, `server/tileraster/` (nur Standardbibliothek, Pillow in `to_png`), FastAPI im Kartenverteiler, JavaScript ohne Build auf `/karten/`. Tests: `pytest -q server/tileraster/tests`, `pytest -q tools/tilemap/tests`, `pytest -q karten/tests`, `pytest -q server/tests`, `node --test karten/tests/js/*.test.js`.

## Constitution Check

- I Generisch: keine Namen, Hosts oder Schlüssel; Testdaten fiktiv. ✔
- II Dünner Client: Die App setzt nur Tiles und blättert; das Layout bleibt im Server. ✔
- III Robust: `render` wirft nie, auch nicht für G1 (`test_never_raises` läuft über alle Profile). ✔
- IV Host: keine neue Variable, kein neuer Dienst; `pocket-update` spielt den Code ein. ✔
- V Testbar: Golden-Dateien für alle Testkarten im Profil G1, eigene Tests für Seitenaufbau, Fenster, PNG, Art und Kopplung. ✔
- VI Sparsam: Raster wie bisher im LRU je `(seq, profil)`. ✔
- VII/VIII: Vertrag § 4 und Anleitung; keine Diagramme nötig. ✔

## Entscheidungen

1. **Profil** `Profile("g1-576x136", (576, 136), (72, 8), (0, 4), (72, 8, 0, 0), "mono", 2, True, back=True)`. Fenster über die volle Breite, weil Rand bei nur 8 Zeilen nichts bringt.
2. **Höhe der Tageskarte** aus `LAYOUT[profil]["h"]` (`day_height`); `render` legt das Basisraster damit an. Nur G1 hat `h`.
3. **`compact_day`** neben `day_card`: Kopfzeile (`compact_head`: Datum auf der Fläche, `slant-1`, Stempel, Thema, Phase), Satz „Gerade dran“ ohne Überschrift (`compact_now`, ohne Satz eine Schraffur), Termine über `event_row` mit `mark = "time"`, To-dos über `todo_row`, Woche über `week_row` (aus der R1-Zeile herausgelöst, R1 bleibt gleich), Fußzeile über `footer`. Abschluss: erster Termin, ERLEDIGT (4), Woche, VERSCHOBEN (5).
4. **PNG**: `to_png(..., full=False)`; mit `full` wächst nur die Höhe auf `2·Versatz + h·16`. Vorschau: `GET /karten/api/vorschau/<seq>?ganz=1`; `day_preview` setzt `bildschirm` auf diese Größe und hängt `&ganz=1` an, wenn das Raster höher ist als das Profil.
5. **Kartenverteiler**: `ARTS["g1"] = ("g1-576x136", 1, "push-sse", {"art": "live"})`; Kopplung und Anlegen nehmen die Art damit von selbst an. Auf `/karten/` Option „Even G1“ in beiden Auswahlen, Name in der Gerätetabelle, Hinweis beim Schlüssel.

## Dateien

| Datei | Änderung |
| --- | --- |
| `server/tileraster/grid.py` | Profil, Alias |
| `server/tileraster/day.py` | `LAYOUT`, `day_height`, `week_day`, `week_row`, `compact_*`, `event_row` mit `mark` |
| `server/tileraster/__init__.py`, `image.py`, `__main__.py` | Höhe der Basis, `full`, `--full` |
| `server/tileraster/tests/` | Tests, Golden-Dateien `*-g1-576x136.*` |
| `karten/pocket_karten/core.py`, `vorschau.py`, `app.py`, `static/index.html`, `static/app.js` | Art, Vorschau, Auswahl |
| `karten/tests/test_core.py`, `test_raster_weiche.py`, `test_tageskarte.py` | Tests |
| `specs/042-tilemap-raster/contracts/tile-raster.md`, `docs/anleitung-karten.md` | Profil, Gegenstück |
