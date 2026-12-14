# Implementation Plan: Claude-Anmeldung über den Rechte-Broker

**Branch**: `061-claude-anmeldung-broker` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

## Summary

Neues Modul `broker/pocket_broker/claudelogin.py` (`ClaudeLogin`): Token im Tresor unter dem reservierten Namen `claude-anmeldung`, Metadaten im Zustand des Brokers, Erinnerungen im `tick`, Status, Spool-Marke für root und ein Anmeldevorgang mit `claude setup-token` im Pseudo-Terminal. Die Seite bekommt den Bereich „Claude-Anmeldung“. Auf dem Host schreibt `pocket-broker spool` die geschützte Kopie und stößt den Neustart an; `pocket-run` wählt zwischen Abo-Anmeldung und Token; `pocket-maintenance` stellt Rollen vor dem Ende der Abo-Anmeldung um; `pocket-status` zeigt beides.

## Constitution Check

- I. Generisch und öffentlich: keine Rollennamen, Pfade nur mit Platzhaltern, Token nie in Dateien des Repos. ✔
- IV. Host idempotent: Unit-Änderung über `setup-host.sh` (Vorlagen), `broker.env` bekommt `PKB_CLAUDE_BIN` aus dem Home der Rollen-Kennung. ✔
- V. Testbar ohne echte Abhängigkeiten: nachgebautes `claude` (Shell-Skript mit denselben Ausgaben), Tresor-Attrappe, Host-Tests mit Attrappen für `systemd-run`, `systemctl`, `tmux`. Kein echtes `setup-token`. ✔
- VI. Externe Tools über den Broker: Die Anmeldung von Claude Code selbst war bisher ausgenommen (Spec 005 FR-004); die neue Regel steht in ADR 86. ✔
- VII. arc42 im selben PR: Kapitel 8 und 9 (ADR 86), dazu 5, 11. ✔

## Entscheidungen

1. **Geschützte Kopie über den bestehenden Spool, nicht über `pocket-privd`.** Der Broker läuft als `pocket-broker` und darf nicht nach `/etc` schreiben. Der Spool (root, `pocket-broker-spool.path`) liefert heute schon Credential-Dateien an Dienste aus (`outbox/<dienst>--<name>`) und startet Rollen im Leerlauf neu (`rolle-neustart--<rolle>`). `pocket-privd` gibt es nur mit H1 und verlangt eine Freigabe je Aktion; das passt nicht zu einem Vorgang, den der Nutzer auf der Seite schon bestätigt hat. Eine eigene Marke `claude-anmeldung` (ohne `--`) hält das Format der Datei bei root: Der Broker liefert nur das rohe Token, root prüft die Zeichen und baut die eine Zeile selbst. So kann niemand über den Spool weitere Variablen (etwa `ANTHROPIC_API_KEY`) einschleusen.
2. **Datei root:root 0600.** `EnvironmentFile=` liest systemd (PID 1) als root, bevor es die Kennung wechselt. Die Rollen-Kennung muss die Datei nicht lesen können; sie bekommt das Token nur in der Umgebung ihrer eigenen Sitzung.
3. **Neustart über `pocket-maintenance restart-idle --anmeldung`**, gestartet vom Spool als eigene Unit `pocket-role-neustart-claude` (wie Spec 059). `--anmeldung` filtert: nur Rollen mit Zustand `token` (sie brauchen das neue Token bzw. nach dem Löschen die Abo-Anmeldung) oder `login` mit Ende in der Frist. Rollen mit gültiger Abo-Anmeldung bleiben in Ruhe. Beschäftigt-Erkennung, Warten und Verzicht sind die der Nachtwartung; Quota-Pause und tmux bleiben unberührt (der Neustart beendet nur die Unit, `pocket-run` setzt mit `--continue` fort).
4. **Auswahl in `pocket-run`.** Laut Doku verliert eine Sitzung mit dem Token Remote Control. `pocket-run` fragt deshalb `claude auth status --json` ohne die Variable; gilt die Abo-Anmeldung noch länger als die Frist (Standard 4 Tage; zwischen frühem und spätem Ende liegen 3), startet die Rolle wie bisher. Sonst mit Token und ohne `--remote-control`. Scheitert die Abfrage, gilt das Token (die Rolle arbeitet, ohne Remote Control). Zustand in `auth-<rolle>` für Status und Nachtwartung.
5. **Anmeldevorgang mit `os.openpty()` und `subprocess.Popen`** (neue Sitzung, Pseudo-Terminal als stdin/stdout/stderr), gelesen von einem Thread des Brokers; nicht `pty.fork()`, weil der Broker Threads hat und `fork` ohne `exec` dann hängen kann. `setup-token` braucht ein TTY; Fenstergröße 400 Spalten, damit Link und Token nicht umbrechen. Umgebung: nur `HOME`, `CLAUDE_CONFIG_DIR` (beide im temporären Ordner unter `/var/lib/pocket-broker/claude-anmeldung-*`, 0700), `PATH=/usr/bin:/bin`, `TERM`, `LANG`, `BROWSER=/bin/false`, `DISABLE_AUTOUPDATER=1`, `DISABLE_TELEMETRY=1`. Link aus dem OSC-8-Ziel oder der Klartextzeile (nur `https://` auf `claude.ai`, `claude.com`, `anthropic.com`). Token-Muster `sk-ant-oat\d\d-[A-Za-z0-9_-]{20,}`. Nach dem Fund: Speichern, `SIGKILL` an die Prozessgruppe, Puffer überschreiben, Ordner löschen. Fehlertext ohne Escape-Folgen, gekürzt, Token-Muster ersetzt.
6. **Binary für den Broker.** Die Broker-Unit hat `ProtectHome=true`. Sie bekommt `ProtectHome=tmpfs` und `BindReadOnlyPaths=-@USER_HOME@/.local/share/claude/versions` (laut systemd-Doku die vorgesehene Kombination); `PKB_CLAUDE_BIN` zeigt auf diesen Ordner, der Broker nimmt die höchste Version. Kein Kopieren, keine weitere Installation; die Nachtwartung hält die Versionen aktuell.
7. **Ablauf** aus dem Vorgang: Zeitpunkt + 365 Tage; von Hand: Datum der Seite oder + 365 Tage.
8. **Erinnerungen** im `tick` des Brokers (alle 30 s), Stufen `14`, `3`, `0` in `claude_reminded`.
9. **Keine neue Abhängigkeit.** `os.openpty`, `subprocess`, `select`, `threading` gehören zu Python selbst.

## Betroffene Dateien

`broker/pocket_broker/{claudelogin.py (neu), core.py, config.py, web.py}`, `broker/pocket_broker/static/{index.html, claude.js (neu), app.js}`, `broker/tests/{test_claudelogin.py (neu), fake_claude.sh (neu)}`, `host/bin/{pocket-broker, pocket-run, pocket-maintenance, pocket-status}`, `host/lib/broker.sh`, `host/setup-host.sh`, `host/systemd/{pocket-role@.service, pocket-eingang.service, pocket-broker.service}`, `host/tests/{test-broker.sh, test-maintenance.sh, test-pocket-run.sh (neu)}`, `.github/workflows/host.yml`, Doku (`docs/anleitung-claude-anmeldung.md` neu, `docs/anleitung-broker.md`, `docs/vision.md`, arc42 5, 8, 9, 11, Devlog), `specs/005-rechte-broker/spec.md` (Hinweis), `specs/README.md`, `CLAUDE.md`.

## Beim Einspielen (`sudo pocket-update`)

- Units: `pocket-role@.service` und `pocket-eingang.service` mit `EnvironmentFile=-/etc/pocket-concierge/credentials/claude-anmeldung.env`; `pocket-broker.service` mit `ProtectHome=tmpfs` und Bind des Versionsordners.
- `broker.env`: `PKB_CLAUDE_BIN=<home>/.local/share/claude/versions`.
- Keine Datei mit Token entsteht beim Update; erst die Anmeldung auf `/broker/`.
- Einmalig von Hand: nichts. Danach auf `/broker/` „Claude neu anmelden“.
