# Feature Specification: Teilabruf von Datenpaketen

**Feature Branch**: `055-paket-teilabruf`

**Created**: 2026-12-04

**Status**: umgesetzt

**Input**: Befund vom Gerät (04.12.): Eine Playdate-App holt eine Datei von 12 608 Bytes über `/geraet/v1/paket/…`; der Server sendet sie ganz (200), am Gerät kommen nur 10 818 Bytes an, danach nichts mehr. Keine Antwort über ~10,8 KB kam je ganz an einer Playdate an. Wunsch: Die Paket-API liefert Teile per `Range` (206, Teile ≤ 8 KB), die App setzt sie zusammen und prüft die Länge (playdate-kern Spec 003, `Net.fetch`).

Betroffene arc42-Kapitel: 5 (Datenpakete).

## Entscheidungen

1. **Ein Bereich je Anfrage**: `Range: bytes=a-b`, `a-`, `-n`. Antwort 206 mit `Content-Range: bytes a-b/gesamt`, `Content-Length` des Teils, sonst dieselben Kopfzeilen wie 200 (ETag der ganzen Datei). HEAD mit Range: 206 ohne Körper.
2. **Reihenfolge**: Schlüssel, Art, Datei wie bisher; dann `If-None-Match` (304 geht vor), dann `Range`.
3. **`If-Range`**: nur starker ETag; passt er nicht, kommt die ganze Datei mit 200.
4. **Ungültig oder mehrere Bereiche**: ignoriert, 200 mit ganzer Datei (RFC 9110 erlaubt das). Start hinter dem Ende: 416 mit `Content-Range: bytes */gesamt`.
5. **`Accept-Ranges: bytes`** an jeder Antwort der Paket-API.
6. Frontdoor unverändert: nginx reicht `Range` und 206 durch (`proxy_buffering off`).

## Annahmen

- Die Bremse der Geräte-API (20 Anfragen/s) reicht: Eine Datei von 290 KB sind 37 Teile, die nacheinander über eine Verbindung gehen.

## Acceptance

`server/tests/test_pakete.py`: Teile ergeben die Datei, offene und End-Bereiche, HEAD mit Range, 304 vor Range, 416, mehrere Bereiche → 200, `If-Range` mit altem ETag → 200; `parse_range` einzeln.
