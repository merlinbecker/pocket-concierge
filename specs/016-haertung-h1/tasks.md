# Tasks: Härtung H1

**Input**: `specs/016-haertung-h1/` (spec.md, plan.md, research.md, data-model.md, contracts/, quickstart.md)

**Tests**: ja (Verfassung V): pytest mit Attrappen, Host-Tests mit `visudo -c`, shellcheck.

## Phase 1: Root-Helfer (US4)

- [x] T001 [US4] `host/lib/pocket_privd.py`: Parametertypen, Katalog, kanonische Form und Hash, Laufzeitprüfungen (root-eigene Programme und Units), Ausführung über `systemd-run` bzw. Runner-Attrappe, Bereinigung der Ausgabe, Socket-Protokoll mit `SO_PEERCRED`
- [x] T002 [P] [US4] `host/tests/test_privd.py`: Katalog, Metazeichen und Leerzeichen, Hash gleich bzw. abweichend, Klassen „nur einmalig“, raw, Bereinigung, Ausführung mit Attrappe (Umgebung, cwd, Zeitlimit, Ausgabegrenze), Protokoll über einen Socket
- [x] T003 [US4] `host/systemd/pocket-privd.socket`, `pocket-privd@.service`

## Phase 2: Broker (US4, US6)

- [x] T004 [US4] `broker/pocket_broker/priv.py`, `store.py` (Tabellen), `config.py` (`PKB_HARDENING`), Client für den Helfer
- [x] T005 [US4] `roleapi.py`: `/v1/priv/*`, `/v1/admin/setup-code`, Admin-Endpunkte mit H1 nur für `admin`
- [x] T006 [US4] [US6] `web.py`: Priv-Liste, Freigabe mit Passkey je Anfrage, Ablehnen, Entziehen; Einrichtungsmodus mit Code
- [x] T007 [US6] `serve.py`: Wächter für den Web-Socket (cgroup der Frontdoor); `peer.py`: Rollen nur unter `system.slice`
- [x] T008 [US4] `static/`: Abschnitt „Privilegierte Aktionen“ (argv wörtlich, Hash, Klasse, raw rot), Feld für den Einrichtungscode
- [x] T009 [P] [US4] [US6] `broker/tests/test_priv.py`

## Phase 3: Host (US1, US2, US3, US5)

- [x] T010 [US1] [US2] `host/lib/hardening.sh`: Einstellungen, Vorbedingungen, sudoers erzeugen und prüfen, Aktivieren, Rückweg, Positivliste
- [x] T011 [US2] [US5] `host/bin/pocket-hardening`: `status`, `check`, `prepare`, `confirm-admin`, `off`
- [x] T012 [US1] `host/bin/pocket-restart`
- [x] T013 [US3] `host/bin/pocket-update`: Positivliste, Anfrage, `--apply`
- [x] T014 [US4] `host/bin/pocket-priv`, `host/lib/pocket_priv.py`
- [x] T015 [US1] `host/bin/pocket-status`: Dateien der Rollen als Agent lesen, Zeile „Härtung“
- [x] T016 [US1] [US6] `host/setup-host.sh`, `host/lib/broker.sh`, `pocket-frontdoor.service`: Ablauf, Frontdoor-Kennung, `PKB_HARDENING`
- [x] T017 [P] `host/tests/test-hardening.sh`; CI: `visudo -c`, neue Tests, shellcheck

## Phase 4: Doku

- [x] T018 `docs/anleitung-haertung.md`
- [x] T019 arc42 5, 6, 7, 8, 9, 11, 12, 13; `docs/rollen.md`, `docs/poc-setup.md`, Vorlagen der Rollen, `CLAUDE.md`
- [x] T020 Devlog, Backlog
