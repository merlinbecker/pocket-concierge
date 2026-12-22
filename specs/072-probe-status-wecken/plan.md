# Implementation Plan: Probe ohne Fehlalarm, Status ohne Verzug, kein verlorenes Wecken

**Branch**: `072-probe-status-wecken` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Ursachen

1. Die Suche nach Token lief über den ganzen Temp-Ordner der Probe, also auch über den Klon.
2. Der Broker schrieb die Statusdatei nur im Takt (30 s); `pocket-github-mode` liest nur diese Datei.
3. `inotifywait` lief je Ereignis einmal und endete dann. Während der Sammelzeit (`NUDGE_DEBOUNCE`, 20 s) und des Weckens lauschte niemand. Der Takt weckt nur nach `NUDGE_INTERVAL`, gemessen am letzten Wecken der Rolle. Ein Auftrag innerhalb von `NUDGE_MIN_GAP` ging auf dieselbe Weise unter.

## Constitution Check

- I. Generisch und öffentlich: nur Platzhalter und erfundene Token. ✔
- V. Testbar: neuer Test mit echtem `inotifywait`; er scheitert mit dem alten Watcher. ✔
- VI. Sicher: Die Prüfung auf Token bleibt für alles, was die Probe selbst erzeugt; die Sperre greift früher. ✔

## Entscheidungen

1. **Dauerhaftes `inotifywait -m`** statt eines Aufrufs je Ereignis: Der Puffer hält, was während der Arbeit ankommt.
2. **Inboxen ansehen statt Ereignisse zählen:** Neu ist, was laut `ctime` (in Nanosekunden, gilt auch bei `mv`) jünger ist als der neueste Auftrag beim letzten Wecken. Sekunden reichten nicht: Ein Auftrag aus derselben Sekunde hätte doppelt geweckt. So schadet auch ein verlorenes Ereignis nur bis zum nächsten Takt.

## Betroffene Dateien

`host/bin/pocket-watch`, `host/lib/pocket_github.py`, `broker/pocket_broker/github/service.py`; Tests `host/tests/test-wecken.sh`, `broker/tests/test_github_core.py`, `test_github_gateway.py`; `.github/workflows/host.yml`; Doku `docs/rollen.md`, `docs/anleitung-github-broker.md`, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

`pocket-broker` und `pocket-watch` starten wie bei jedem Update neu. OpenBao und die Rollen-Sitzungen bleiben unberührt. Nach dem Start weckt der Watcher wie bisher Rollen, in deren Inbox Aufträge liegen. Keine neue Einstellung.
