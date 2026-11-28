# Implementation Plan: Nächtliches Wartungsfenster

**Branch**: `main` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-wartungsfenster/spec.md`

## Summary

Ein neues Host-Skript `pocket-maintenance` mit Unterbefehlen für Nachtwartung, Wartung (Update und Neustarts), Reboot-Prüfung und Verschiebung. Drei systemd-Timer lösen es aus. `pocket-run` merkt sich beim Start die laufende Version jeder Rolle; die Wartung vergleicht sie mit der installierten und startet nur veraltete, freie Rollen neu. Eine Verschiebung ist eine Zeitstempel-Datei im Zustandsordner des Pocket-Benutzers, die der Concierge ohne Root setzt und löscht.

## Technical Context

**Language/Version**: Bash 5 (wie die übrigen Host-Skripte)

**Primary Dependencies**: systemd (Timer, `systemctl`), tmux, GNU coreutils (`date -d`), `flock` (util-linux), vorhandene Skripte `pocket-inbox`, `pocket-run`, `pocket-status`

**Storage**: Dateien unter `~<pocket-user>/.local/state/pocket-concierge/`: `version-<rolle>`, `maintenance-postponed-until` (Epoch-Sekunden)

**Testing**: `host/tests/test-maintenance.sh` mit Attrappen für `claude`, `systemctl`, `tmux`, `pocket-inbox` über `PATH`; `shellcheck` in einem neuen CI-Workflow `host.yml` (noch offen, siehe research.md Nr. 7)

**Target Platform**: Ubuntu-Server mit systemd (anbieterunabhängig)

**Project Type**: Host-Werkzeuge (CLI und systemd-Units)

**Performance Goals**: keine besonderen; Wartung läuft höchstens ca. 1 Stunde (Wiederholungen)

**Constraints**: idempotente Einrichtung; keine Instanzdaten im Repo; Concierge braucht für die Verschiebung kein sudo; nie zwei Wartungsläufe gleichzeitig

**Scale/Scope**: eine Handvoll Rollen pro Host

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Zeiten über `/etc/pocket-concierge/`, keine Rollennamen außer dem festen `concierge`. ✅ |
| II. Dünner Client | nicht betroffen ✅ |
| III. Robust und asynchron | Nachtwartung über die Inbox; Fehler beim Update brechen den Ablauf nicht ab. ✅ |
| IV. Host idempotent | Units und apt-Schnipsel werden bei jedem `setup-host.sh` neu geschrieben; Änderungen über `sudo pocket-update`. ✅ |
| V. Testbar ohne echte Abhängigkeiten | Attrappen per `PATH`, alle Pfade über Umgebung überschreibbar. ✅ |
| VI. Sparsam | Neustart kostet keine Quota; Nachtwartung geht über den Watcher und respektiert die Quota-Pause. ✅ |

Ergebnis nach dem Entwurf unverändert: keine Verstöße.

## Project Structure

### Documentation (this feature)

```text
specs/001-wartungsfenster/
├── plan.md              # dieser Plan
├── research.md          # Entscheidungen zu den offenen Punkten
├── data-model.md        # Zustandsdateien
├── quickstart.md        # Ausprobieren und Testen
├── contracts/cli.md     # Befehlsschnittstelle von pocket-maintenance
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
host/
├── bin/
│   ├── pocket-maintenance     # neu
│   ├── pocket-run             # schreibt version-<rolle>
│   └── pocket-status          # zeigt Versionen, Wartung, Reboot, Verschiebung
├── systemd/
│   ├── pocket-nightly.service / .timer       # neu
│   ├── pocket-maintenance.service / .timer   # neu
│   └── pocket-reboot.service / .timer        # neu
├── tests/test-maintenance.sh  # neu
└── setup-host.sh              # Zeiten einsetzen, Timer aktivieren, apt-Schnipsel
.github/workflows/host.yml     # neu: shellcheck und Test
```

**Structure Decision**: Alles bleibt in `host/`, wie bei Watcher und Inbox. Ein Skript mit Unterbefehlen statt drei Skripten, damit Verschiebung, Beschäftigt-Prüfung und Sperre nur einmal existieren.

## Ablauf

- **`run` (Wartung, als root)**: Sperre holen → Verschiebung? dann Ende → als Benutzer `claude update` → installierte Version ermitteln → je laufender Rolle mit abweichender oder unbekannter Version: frei? dann `systemctl restart`, sonst merken → bis zu `MAINT_BUSY_RETRIES` Mal `MAINT_BUSY_DELAY` warten, vor jedem Durchgang erneut auf Verschiebung prüfen → übrig gebliebene Rollen ins Journal.
- **`reboot` (als root)**: Sperre holen (wartet auf laufende Wartung) → keine Reboot-Markierung oder Verschiebung? Ende → warten, bis keine Rolle arbeitet (gleiche Wiederholungen) → `systemctl reboot`, sonst auf nächste Nacht.
- **`nightly` (als Benutzer)**: `pocket-inbox --to concierge --from concierge "Nachtwartung: …"`. Absender ist der Concierge selbst, damit es keinen Antwortweg ins Leere gibt.
- **`--postpone <bis>` / `--resume` / `--status`**: als Benutzer oder root; root schreibt die Datei mit dem Besitzer des Pocket-Benutzers.

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
