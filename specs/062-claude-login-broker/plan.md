# Implementation Plan: Volle Claude-Anmeldung über den Rechte-Broker

**Branch**: `062-claude-login-broker` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

## Summary

Der Anmeldevorgang aus Spec 061 (`broker/pocket_broker/claudelogin.py`) bekommt die Art `login` (`claude auth login`). Nach dem Code liest der Broker die `.credentials.json` aus dem temporären `HOME`, prüft sie und legt sie als Spool-Marke `claude-anmeldung-voll` ab. root prüft im neuen `host/lib/claude_credentials.py` noch einmal, legt die Rechte ab und ersetzt `~/.claude/.credentials.json` der Rollen-Kennung atomar; danach `pocket-maintenance restart-idle --voll` für alle Rollen. Status und Erinnerungen wie Spec 061.

## Constitution Check

- I. Generisch und öffentlich: keine Rollennamen, Pfade nur mit Platzhaltern, nur erfundene Tokens in Tests. ✔
- IV. Host idempotent: keine neue Unit, keine neue Variable; `pocket-broker` ruft ein Skript aus `host/lib`. ✔
- V. Testbar ohne echte Abhängigkeiten: nachgebautes `claude` (gleiche Ausgaben wie 2.1.353, schreibt eine erfundene Datei), Host-Tests mit Attrappen und eigenem Home im temporären Ordner, keine echte Anmeldung. ✔
- VI. Externe Tools über den Broker: Anmeldung über die Seite des Brokers; root bleibt der einzige, der ins Home schreibt. ✔
- VII. arc42 im selben PR: Kapitel 8, 9 (ADR 87), 11, Anhang B. ✔

## Entscheidungen

1. **Kein Tresor.** Claude Code erneuert das Zugangs-Token alle paar Stunden und schreibt die Datei neu; eine Kopie im Broker wäre nach der ersten Erneuerung veraltet und beim Zurückspielen sogar schädlich. Die Datei im Home bleibt die Quelle; der Broker kennt nur das feste Ende (`refreshTokenExpiresAt`) und die Abo-Art.
2. **Doppelte Prüfung.** Der Broker prüft, damit der Nutzer einen Fehler sofort auf der Seite sieht. root prüft unabhängig, weil der Spool-Ordner dem Broker gehört und root ihm nicht trauen darf. Beide Prüfungen bauen das Objekt neu aus den erlaubten Feldern.
3. **Schreiben als Rollen-Kennung.** root liest nur die Marke, legt dann mit `setgroups([])`, `setgid`, `setuid` die Rechte ab und schreibt erst danach. Alle Zugriffe im Home gehen über Datei-Deskriptoren der Ordner mit `O_NOFOLLOW` (`openat`, `renameat`, `linkat`). So kann ein Symlink im Home root nie auf eine fremde Datei lenken.
4. **Sicherung als harter Link** `.credentials.json.vorher` im selben Ordner: kein Kopieren der Werte, gleiche Rechte (zusätzlich `fchmod 0600`), genau eine.
5. **Fremde Schlüssel bleiben.** Steht in der vorigen Datei mehr als `claudeAiOauth` und `trustedDeviceToken` (etwa Anmeldungen von MCP-Diensten), übernimmt root es unverändert.
6. **Neustart aller Rollen** (`restart-idle --voll`, eigene Unit `pocket-role-neustart-claude-voll`), nicht nur der Rollen mit Token: Eine laufende Sitzung hält das alte Refresh-Token im Speicher, das am alten Termin endet.
7. **`~/.claude.json` bleibt** (Spec, Annahme 1).
8. **Nebenbei:** `remove_file` im Spool folgt keinem Symlink mehr. `shred` überschreibt das Ziel eines Links; eine Marke als Symlink hätte root so eine beliebige Datei leeren lassen.

## Betroffene Dateien

`broker/pocket_broker/{claudelogin.py, core.py, web.py}`, `broker/pocket_broker/static/{index.html, claude.js}`, `broker/tests/{fake_claude.sh, test_claudelogin_voll.py (neu)}`, `host/lib/claude_credentials.py (neu)`, `host/bin/{pocket-broker, pocket-maintenance, pocket-status}`, `host/lib/broker.sh`, `host/tests/{test_claude_credentials.py (neu, läuft mit pytest host/tests), test-broker.sh, test-maintenance.sh}`, Doku (`docs/anleitung-claude-anmeldung.md`, arc42 8, 9, 11, 15, Devlog), `specs/README.md`, `CLAUDE.md`.

## Beim Einspielen (`sudo pocket-update`)

- Keine neue Unit, keine Änderung an Units, keine neue Umgebungsvariable. Neu ist nur Code (Broker, `pocket-broker`, `pocket-maintenance`, `pocket-status`, `host/lib/claude_credentials.py`); der Broker startet beim Update neu.
- Empfohlen vorher: `python3 -I host/lib/claude_credentials.py check ~/.claude/.credentials.json` (prüft die heutige Datei, gibt nur „in Ordnung“ mit Datum und Abo-Art aus).
- Danach auf `/broker/` „Claude neu anmelden (volle Anmeldung, mit Remote Control)“, dann `pocket-status`.
