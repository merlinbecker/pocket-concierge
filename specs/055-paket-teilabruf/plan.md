# Implementation Plan: Teilabruf von Datenpaketen

`server/pakete.py`: `parse_range(header, size)` und `if_range_ok(header, etag)`. `server/main.py` (`geraet_paket`): nach der 304-Prüfung Range auswerten, 206/416 antworten; `PAKET_HEADERS` mit `Accept-Ranges`. Vertrag `specs/054-datenpakete/contracts/datenpakete.md` Abschnitt 4a. Kein Eingriff in Frontdoor oder Kartenverteiler.
