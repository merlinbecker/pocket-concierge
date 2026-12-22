# Implementation Plan: Schleifenbremse im Watcher

**Branch**: `067-inhalte-sind-daten` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

`pocket-watch` bekommt vier kleine Funktionen (`brake_allows`, `brake_record`, `brake_release`, `brake_next`) und prüft in `nudge` vor dem Wecken; `step` löst abgelaufene Bremsen, `wait_time` wartet höchstens bis zur nächsten Lösung. `pocket-status` liest `loop-brake-active`. Neuer Test `host/tests/test-schleifenbremse.sh`.

## Constitution Check

- I. Generisch und öffentlich: keine Rollennamen einer Instanz, Hinweise ohne Inhalte. ✔
- III. Robust: Nachrichten bleiben liegen, nichts wird gelöscht; Zustand atomar. ✔
- IV. Host idempotent, shellcheck sauber, keine neue Unit. ✔
- V. Testbar mit Attrappen (tmux, pocket-quota, systemctl), eigenes HOME. ✔
- VI. Sparsam: genau der Zweck. ✔
- VII. arc42 5, 8, 11, 14 im selben PR. ✔

## Entscheidungen

1. **Zeilenformat statt JSON**: Bash ohne jq, `awk` zum Zählen und Aufräumen; Dateien klein (höchstens N Zeilen je Paar).
2. **Neue Aufträge = mtime ≥ letztes Wecken** (`last_nudge` aus dem Prozess). Einfach, ohne Merkliste je Datei.
3. **Lösezeit = ältester Weckvorgang des Paares im Fenster + Fenster**; danach fällt er heraus und das Paar liegt unter der Grenze.
4. **Hinweis an den Concierge über `pocket-inbox --from watch`**: bestehender Weg, nie gebremst.
5. **Einstellungen in `pocket-concierge.env`** (lädt die Unit schon); Standard 10 / 1800.

## Betroffene Dateien

`host/bin/pocket-watch`, `host/bin/pocket-status`, `host/tests/test-schleifenbremse.sh` (neu), `.github/workflows/host.yml`, `docs/rollen.md`, arc42 5, 8, 11, 14, `specs/README.md`, `CLAUDE.md`, Devlog.

## Beim Einspielen (`sudo pocket-update`)

`pocket-watch` und `pocket-status` sind Symlinks ins Repo; der Watcher braucht einen Neustart, den `pocket-update` mit den Diensten macht. Keine neue Variable nötig, Standardwerte greifen.
