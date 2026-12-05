# Tasks: Google Drive nur lesend

- [x] T001 rclone 1.76.0 prüfen: SHA256SUMS mit GPG-Signatur, SHA-256 für amd64/arm64; Verhalten von `--config ""` und Token-Speicherung für Remotes aus der Umgebung (Quelltext `fs/configmap.go`)
- [x] T002 `host/lib/pocket_drived.py`: Identität, Rechte, Pfade, Credential, rclone ohne Shell, Streaming, Grenzen, Status
- [x] T003 `host/lib/pocket_drive.py` und `host/bin/pocket-drive`: `ls`, `get` (Home, atomar, `--force`), `status`, Exit-Codes
- [x] T004 `host/lib/drive.sh`, `host/systemd/pocket-drived.service`, `setup-host.sh` (7b), `pocket-status`, `broker_deliver_targets`
- [x] T005 Vorlage „Google Drive nur lesend“ auf `/broker/`
- [x] T006 Tests: `host/tests/test_drived.py` (gefälschtes rclone), `host/tests/test-drive.sh`, `broker/tests/test_core.py` (Dienst-Zugang für pocket-drived); CI-Schritte
- [x] T007 Doku: `docs/anleitung-drive.md`, `docs/rollen.md`, `docs/anleitung-broker.md`, `THIRD_PARTY.md` + `docs/third-party/rclone.md`, CLAUDE.md, specs/README.md, arc42 5, 6, 7, 8, 9 (ADR 83), 11, 15, Devlog 2026-12-05
- [ ] T008 Einspielen mit `sudo pocket-update` (nur nach Absprache), dann die Schritte der Anleitung durch den Nutzer; erster Test mit einem PDF über 10 MB
