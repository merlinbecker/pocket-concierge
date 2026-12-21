# Implementation Plan: Rollenstart pflegen

**Branch**: `063-rollenstart-pflege` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

## Summary

Neues `host/lib/claude_trust.py` (Python ohne Zusatzpakete) setzt den Vertrauensschlüssel in `~/.claude.json` sicher; `pocket-run` ruft es vor dem Start. `pocket-status` liest je Rolle `NRestarts` und `ActiveEnterTimestamp` und meldet eine Schleife. Doku zu Rollen-Repos.

## Constitution Check

- I. Generisch und öffentlich: Beispiele nur mit Platzhaltern (`neue-rolle`), keine Werte aus der echten Datei. ✔
- IV. Host idempotent: keine neue Unit, keine Variable; das Skript ist ein No-op, wenn der Schlüssel gesetzt ist. ✔
- V. Testbar ohne echte Abhängigkeiten: eigenes HOME im temporären Ordner, nachgebautes `systemctl`, nie die echte `~/.claude.json`. ✔
- VII. arc42 im selben PR: Kapitel 8 (Rollen), 11 (Risiko Wettlauf). ✔

## Entscheidungen

1. **Python statt jq.** jq 1.6 rundet große Ganzzahlen; Python liest und schreibt sie genau. Ausgabe im Format von Claude Code (Einrückung 2, kein Zeilenende).
2. **Atomar ersetzen** über `mkstemp` im selben Ordner, `fchmod`/`fchown` wie das Original, `fsync`, `os.replace`.
3. **Zwei Schutzschichten gegen Wettläufe**: flock auf `~/.local/state/pocket-concierge/claude-json.lock` gegen gleichzeitige Rollenstarts; Fingerabdruck (Inode, Größe, mtime) vor dem Umbenennen gegen Sitzungen, die keine Sperre kennen. Eine Sperre, die Claude Code achtet, gibt es nicht dokumentiert.
4. **Schleife = viele Neustarts und kurze Laufzeit**, Schwellen fest (3, 300 s): Ein Umlauf dauert etwa 1,5 Minuten (Abbruch nach rund 55 s plus `RestartSec=30`).
5. **Anzeige**: Spalte DIENST `neustart-schleife (N×)`, dazu eine Warnzeile unter der Tabelle.

## Betroffene Dateien

`host/lib/claude_trust.py` (neu), `host/bin/pocket-run`, `host/bin/pocket-status`, `host/tests/{test-pocket-run.sh, test-maintenance.sh, test_claude_trust.py (neu)}`, `docs/rollen.md`, `docs/bootstrap.md`, arc42 8 und 11, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

- Keine neue Unit, keine Änderung an Units, keine neue Variable. `pocket-run` und `pocket-status` sind Symlinks ins Repo und wirken sofort.
- Laufende Rollen merken nichts; beim nächsten Start jeder Rolle prüft `pocket-run` einmal den Schlüssel (bei bestehenden Rollen ist er meist schon gesetzt, dann bleibt die Datei unberührt).
