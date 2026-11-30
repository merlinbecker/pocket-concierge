# Tasks: Automatischer Upload der Karten auf den Bilderrahmen

**Input**: `specs/020-bilderrahmen-upload/` (spec.md, plan.md, contracts/)

**Tests**: ja (Verfassung V): pytest mit Attrappen, Host-Test, shellcheck.

## Phase 1: Dienst (US1, US2, US3)

- [x] T001 [US1] [US2] `server/framepush.py`: Konfiguration, Rahmentag und Auswahl, Rendern mit Cache je `seq`, Hash-Vergleich, Rate 60 s
- [x] T002 [US3] `server/framepush.py`: Upload über `pocket-secret -v`, Auswertung (Status, `retry-after`, Fehlerart), Backoff, Hinweis einmal, eigene Anfrage bei `no_grant`, Journal ohne Geheimnisse
- [x] T003 [US4] `server/framepush.py`: Zustand atomar, `status`, `once`, `run`
- [x] T004 [P] `server/tests/test_framepush.py`: Auswahl und 05:30, Debounce/Rate, Hash-Gleichheit, 429, 5xx-Backoff, versiegelt, keine Freigabe, Konfiguration, Status

## Phase 2: Host (US4)

- [x] T005 `host/systemd/pocket-frame-push.service`
- [x] T006 `host/lib/framepush.sh`, `host/setup-host.sh` (Abschnitt 6c), `host/bin/pocket-status`
- [x] T007 [P] `host/tests/test-frame-push.sh`, `.github/workflows/host.yml`

## Phase 3: Doku

- [x] T008 `docs/anleitung-broker.md` (Abschnitt 7), `docs/karten-dsl.md`, `docs/rollen.md`, `CLAUDE.md`
- [x] T009 arc42 5, 6, 7, 8, 9 (ADR 53), 11, 12, 13
- [x] T010 Devlog 2026-11-30, Backlog

## Nachtrag 2026-11-30: Wartezeit nach Neustart und Freigabe (Bugfix, FR-012, FR-013)

- [x] T011 `server/framepush.py`: Beim Start Wartezeit verwerfen außer 429 (gedeckelt), neues Zustandsfeld `wait` (Fehlerart) und `probe_at`
- [x] T012 `server/framepush.py`: Nachfrage alle 60 s bei `no_grant` (`pocket-secret list`, Abschnitt „Freigaben“) bzw. versiegelt/`locked` (`pocket-secret status`), bei Erfolg sofort Upload; Hinweistexte angepasst
- [x] T013 `server/tests/test_framepush.py`: Neustart nach `no_grant` (auch alte Zustandsdatei), 429 übersteht Neustart samt Deckel, 60-s-Grenze nach Neustart, Freigabe bzw. Entsperren während des Wartens → Versuch ≤ 60 s, fremde Freigabe zählt nicht, keine Nachfrage bei 429
- [x] T014 `docs/anleitung-broker.md` (Abschnitt 7), Devlog 2026-11-30
