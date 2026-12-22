# Feature Specification: Probe ohne Fehlalarm, Status ohne Verzug, kein verlorenes Wecken

**Feature Branch**: `072-probe-status-wecken`
**Created**: 2026-12-22
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Drei Fehler aus dem Betrieb: (1) `pocket-github probe` wird rot, wenn das geklonte Repo erfundene Token in Testdateien enthält. (2) Nach einer roten Probe zeigt `pocket-github-mode` noch die frühere grüne an und würde umschalten. (3) Kommen Aufträge für mehrere Rollen fast gleichzeitig, weckt `pocket-watch` nur die erste.

## User Scenarios & Testing

### User Story 1 – Rot heißt rot, grün heißt grün (P1)

Eine Rolle prüft den Broker-Weg mit einem Repo, dessen Tests erfundene Token enthalten: Die Probe ist grün. Findet sich ein Token in den Ausgaben, in der Konfiguration der Probe oder in `.git` des Klons, ist sie rot.

**Acceptance**: `pytest -q broker/tests/test_github_core.py broker/tests/test_github_gateway.py`.

### User Story 2 – Eine rote Probe sperrt sofort (P1)

Meldet eine Rolle eine Probe, steht das Ergebnis in der Statusdatei, bevor die Rolle die Antwort bekommt. `pocket-github-mode broker` bricht nach einer roten Probe also sofort ab.

**Acceptance**: `test_probe_updates_status_file_at_once`; die Sperre selbst prüft `host/tests/test-github-mode.sh`.

### User Story 3 – Jeder Auftrag weckt seine Rolle (P1)

Drei Rollen bekommen innerhalb der Sammelzeit je einen Auftrag: Alle drei werden geweckt, jede einmal. Kommt ein Auftrag kurz nach dem Wecken derselben Rolle, wird sie nach `NUDGE_MIN_GAP` erneut geweckt, nicht erst nach `NUDGE_INTERVAL`.

**Acceptance**: `bash host/tests/test-wecken.sh` (echter Watcher, echtes `inotifywait`).

### Edge Cases

- **Liegengebliebene Aufträge ohne Neues** wecken weiter nur alle `NUDGE_INTERVAL` Sekunden.
- **Quota-Pause, Sparbetrieb, Schleifenbremse** gelten unverändert, auch für nachgeholtes Wecken.
- **`inotifywait` endet:** Hinweis im Journal, neuer Versuch nach 10 s, dabei werden die Inboxen durchgesehen.
- **Statusdatei nicht schreibbar:** Warnung im Journal; die Probe ist gespeichert, der Takt (30 s) holt es nach.

## Requirements

- **FR-001**: `leaks()` lässt den ausgecheckten Inhalt des Klons aus, nicht aber dessen `.git` (ohne Objekte), die Konfiguration der Probe und alle Ausgaben.
- **FR-002**: `record_probe` schreibt die Statusdatei sofort.
- **FR-003**: `pocket-watch` lauscht durchgehend (`inotifywait -m`). Ein Ereignis ist nur der Anlass; geweckt wird jede Rolle mit einem Auftrag, der seit ihrem letzten Wecken dazugekommen ist, dringende zuerst.
- **FR-004**: Wartet eine Rolle mit neuem Auftrag nur auf `NUDGE_MIN_GAP`, endet das Warten dann und nicht erst mit dem Takt.

## Annahmen

- Es gibt weiter ein Probe-Ergebnis für den ganzen Server: Das jüngste zählt, gleich von welcher Rolle. Eine spätere grüne Probe hebt eine rote auf.
