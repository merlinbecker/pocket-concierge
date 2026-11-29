# Implementation Plan: Quota-Management

**Branch**: `main` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-quota-management/spec.md` (geklärt 2026-11-28, ergänzt 2026-11-29)

## Summary

Ein neues Host-Werkzeug `pocket-quota` (Bash-Hülle in `host/bin/`, Logik in `host/lib/quota.py`, nur Python-Standardbibliothek) bündelt alles, was mit der Quota zu tun hat: Es liest passiv die Gesprächsverläufe (Limit-Einträge mit `resetsAt` und Token-Zahlen), die Terminal-Meldung als Rückfall und die Werte der Statuszeile von Claude Code (`rate_limits`), führt den Quota-Zustand (Pause, unterbrochene Rollen, Stufe, verschickte Warnungen, Nachtwartung) als Dateien im Zustandsordner und gibt Status, Statistik und Karte aus. Der Watcher `pocket-watch` bleibt der einzige, der in Sitzungen tippt: Er fragt `pocket-quota` nach Pause, Stufe und Weck-Reihenfolge, weckt nach dem Reset nacheinander (dringend zuerst, unterbrochene Rollen mit eigenem Anstoß) und bricht die Reihe bei einem neuen Limit ab. Ein Timer (`pocket-quota.timer`, alle 5 Minuten) prüft Stufen und Nachtwartungs-Budget, schickt Warnungen per `pocket-inbox` und hält die feste Karte `quota` per `pocket-card` aktuell, ohne Modell. Das Host-Setup trägt den Statuszeilen-Befehl `pocket-quota statusline` ein, wenn keine eigene Statuszeile gesetzt ist.

## Technical Context

**Language/Version**: Bash 5 (Watcher, Hüllen, Tests), Python 3.11+ nur Standardbibliothek (`host/lib/quota.py`)

**Primary Dependencies**: vorhandene `pocket-inbox`, `pocket-card`, `pocket-status`, `pocket-maintenance`, `pocket-watch`, `tmux`, `jq`; systemd-Timer; Claude Code (Verläufe, Statuszeile)

**Storage**: `~/.local/state/pocket-concierge/` — `paused-until` (wie bisher, Epoch; liest auch `pocket-remind`), neu `quota/state.json` (Pause mit Art, Auslöser, Quelle; unterbrochene Rollen; Warnungen je Woche; Nachtwartung; Fortsetzung nach Pause), `quota/scan.json` (Lesestand je Verlaufsdatei), `quota/rate-<rolle>.json` (Statuszeilen-Werte), `quota/card.sha256`; alles atomar per Umbenennen, mit Sperre (`flock`)

**Testing**: `host/tests/test_quota.py` (pytest, synthetische jsonl-Dateien und Auftragsdateien, Uhr per `POCKET_QUOTA_NOW`, Kartenprüfung mit `server/cards.py`); `host/tests/test-quota.sh` (Bash, Attrappen für `tmux`, `pocket-inbox`, `pocket-card`, `systemctl`; Watcher-Funktionen mit `POCKET_WATCH_LIB=1` eingebunden); angepasste `test-maintenance.sh`; CI `host.yml`

**Target Platform**: Ubuntu-Server mit systemd, Serverzeit UTC, Anzeige in `POCKET_CONCIERGE_TZ`

**Project Type**: Host-Werkzeug (CLI, Timer, Watcher)

**Performance Goals**: Erste Rolle spätestens 5 Minuten nach dem Reset wieder in Arbeit (Watcher wartet gezielt bis Pausenende statt im festen Takt); Einlesen der Verläufe inkrementell; Statuszeile unter 100 ms

**Constraints**: kein Modellaufruf, keine Quota (FR-020); nichts in Sitzungen tippen außer dem Wecken (FR-017); keine Inhalte aus Verläufen, Aufträgen oder Erinnerungen in Statistik, Journal, Karte oder Warnung; ohne sudo nutzbar; Einrichtung idempotent

**Scale/Scope**: ein Konto, bis etwa zehn Rollen, Verläufe bis einige hundert MB

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Schwellen, Abstände, Gewichte über `/etc/pocket-concierge/quota.env`; Testdaten synthetisch, keine Inhalte echter Verläufe im Repo. ✅ |
| II. Dünner Client | Quota-Karte ist eine normale DSL-Karte (`bar`, `kv`, `text`, `key`). ✅ |
| III. Robust und asynchron | Aufträge bleiben Dateien; Zustand atomar; Fortsetzung nach Pause übersteht Neustarts; unlesbare Einträge werden übersprungen, nie Absturz. ✅ |
| IV. Host idempotent | Units und Statuszeile über `setup-host.sh`, eigene Statuszeile bleibt unangetastet; `shellcheck`-sauber; Python liegt in `host/lib/` wie `frontdoor.py`. ✅ |
| V. Testbar ohne echte Abhängigkeiten | Uhr, Verläufe, tmux, Inbox, Karten-Endpunkt als Attrappen. ✅ |
| VI. Sparsam und sicher | Kern des Features: Pause bis zum echten Reset, Reihe mit Abbruch, Sparbetrieb, Budget; Erkennen und Status ohne Quota. ✅ |
| VII. Architektur aktuell | arc42 02, 04, 05, 06, 07, 08, 09 (ADR 33), 10, 11, 12, 13 im Umsetzungs-Commit. ✅ |

Ergebnis nach dem Entwurf unverändert: keine Verstöße.

## Project Structure

### Documentation (this feature)

```text
specs/003-quota-management/
├── spec.md              # Spec (ergänzt 2026-11-29)
├── plan.md              # dieser Plan
├── research.md          # Datenquellen, Entscheidungen, Annahmen
├── data-model.md        # Zustandsdateien, Auftragskopf, Statistik
├── contracts/cli.md     # Befehle von pocket-quota und Änderungen an pocket-inbox/-watch
├── quickstart.md        # Ausprobieren und Testen
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
host/
├── bin/
│   ├── pocket-quota               # neu: Hülle (als root → Pocket-Benutzer, außer status/stats/card)
│   ├── pocket-watch               # Pause aus quota, Reihe nach dem Reset, Anstoß, Sparbetrieb, Quittung während Pause
│   ├── pocket-inbox               # neu: --kind, Kopfzeile kind:
│   ├── pocket-status              # Quota-Zeilen aus pocket-quota status --short
│   ├── pocket-maintenance         # nightly: nicht bei Pause/Sparbetrieb, --kind nightly, Start fürs Budget
│   └── pocket-remind              # --kind remind
├── lib/quota.py                   # neu: Logik
├── systemd/pocket-quota.service / .timer   # neu
├── systemd/pocket-watch.service   # liest quota.env
├── templates/concierge/CLAUDE.md  # Abschnitt „Quota“
├── tests/test_quota.py            # neu (pytest)
├── tests/test-quota.sh            # neu (Bash, Watcher)
└── setup-host.sh                  # Timer, Statuszeile
.github/workflows/host.yml         # Test Quota
```

**Structure Decision**: Die Auswertung (JSON-Verläufe, Zeitfenster, Statistik, Karte) ist in Python deutlich klarer und testbarer als in Bash; sie liegt wie `frontdoor.py` unter `host/lib/` und braucht keine Pakete. Der Watcher bleibt Bash und ruft `pocket-quota` auf, damit es genau eine Stelle für den Quota-Zustand gibt.

## Ablauf

### Erkennen (FR-001 bis FR-006, FR-021)

1. `pocket-quota scan` (vom Watcher bei jedem Durchlauf, vom Timer alle 5 Minuten) liest neue Zeilen aller Verläufe `~/.claude/projects/<kodierter Rollenpfad>/**/*.jsonl` ab dem gespeicherten Lesestand. Ein Eintrag mit `apiError == "usage_limit_reached"` oder `error == "rate_limit"` und `isApiErrorMessage` gilt als Limit; Reset aus `quotaLimits.resetsAt` (oder `apiErrorParams.rate_limit_info.resetsAt`), Art aus `rateLimitType` (`five_hour` → Fünf-Stunden-Fenster, `seven_day*` → Wochenlimit). Fehlt die Zahl, wird der Text daneben wie die Terminal-Meldung gelesen.
2. Nach dem eigenen Wecken übergibt der Watcher zusätzlich die letzten 40 Zeilen des Terminals (`pocket-quota scan --role R --pane -`), mit der Zahl der Limit-Zeilen vor dem Wecken. Nur eine neu hinzugekommene Meldung zählt (alte Meldungen im Terminal lösen keine Pause aus).
3. Reset-Zeit: `resetsAt` + Sicherheitsabstand; sonst Text `resets <Zeit> (<Zone>)` bzw. `resets <Mon> <Tag>, <Zeit> (<Zone>)`, Uhrzeit ohne Datum = nächstes Vorkommen; unplausibel (Vergangenheit oder > 8 Tage) → pauschal. Die Pause wird nur verlängert; `paused-until` und `quota/state.json` werden gemeinsam geschrieben.
4. Jede Rolle mit Limit-Eintrag und ohne spätere Antwort (Eintrag mit `message.usage` und echtem Modell) gilt als unterbrochen (Zeitpunkt, Quelle). Eine spätere Antwort hebt die Markierung auf.

### Nach dem Reset (FR-007 bis FR-009, FR-022 bis FR-024)

Der Watcher wartet mit `inotifywait -t` höchstens bis zum Pausenende (+1 s), nicht den vollen Takt. Ist die Pause vorbei und in `state.json` noch nicht als „fortgesetzt“ vermerkt (übersteht Neustarts), läuft die Reihe:

1. `pocket-quota wake-plan --after-pause` holt quota-geparkte Aufträge (`park_reason: quota` im Kopf) aus `inbox/parked/` zurück, vermerkt die Pause als fortgesetzt und gibt die Reihe aus: je Zeile `rolle grund`, `grund` ∈ `dringend`, `unterbrochen`, `normal`. Sortierung: alle mit dringendem Auftrag (ältester zuerst), dann unterbrochene und normale nach Alter (Unterbrechung bzw. ältester Auftrag). Im Sparbetrieb nur `dringend`.
2. Für jede Zeile: wecken (bei `unterbrochen` und bei Rollen, die zusätzlich unterbrochen sind, mit dem Anstoß `CONTINUE_MESSAGE`), `pocket-quota woke R` (Markierung entfällt, Weckzeit vermerkt), nach `LIMIT_CHECK_DELAY` synchron auf ein neues Limit prüfen; Pause aktiv → Reihe abbrechen; sonst `POCKET_QUOTA_WAKE_GAP` warten.
3. Im normalen Betrieb weckt der Watcher wie bisher bei neuen Dateien und im Takt; neu: auch unterbrochene Rollen ohne Auftrag (Takt), und im Sparbetrieb nur Rollen mit dringendem Auftrag.

**Woran eine unterbrochene Aufgabe zu erkennen ist** (Entscheidung, research.md 4): Limit-Eintrag im Verlauf der Rolle (auch Unteragent) bzw. neue Limit-Meldung im Terminal, und danach keine Antwort. Offene Inbox-Dateien allein machen eine Rolle nicht „unterbrochen“; sie wird ohnehin geweckt. Der letzte Eintrag im Verlauf entscheidet über das Aufheben (Antwort nach dem Limit).

### Während der Pause

Neue Aufträge bleiben in `inbox/`. Für neue Dateien mit `from: web` schickt der Watcher per `pocket-quota ack-paused <datei>` eine Textkarte an den Job (Job-ID aus der Kopfzeile des Server-Auftrags), ohne Modell und nur einmal je Auftrag.

### Stufen, Warnung, Sparbetrieb (FR-012, FR-013, FR-029, FR-030)

`pocket-quota statusline` (Statuszeilen-Befehl aller Rollen) speichert `rate_limits.five_hour/seven_day` (`used_percentage`, `resets_at`) und den Zeitpunkt je Rolle und gibt eine kurze Zeile aus. `pocket-quota tick` nimmt den neuesten Stand aller Rollen. Wochen-Stand ≥ `POCKET_QUOTA_WARN` (80) → einmal je Woche (`resets_at`) Auftrag an den Concierge; ≥ `POCKET_QUOTA_SAVE` (95) → Sparbetrieb und einmal ein dringender Auftrag. Ist `resets_at` vorbei, gilt der Stand als unbekannt und der Sparbetrieb endet. Ohne Statuszeilen-Daten: Stufe „unbekannt“, keine Warnung.

### Nachtwartung (FR-014)

`pocket-maintenance nightly` fragt `pocket-quota nightly-allowed` (Exit 1 bei Pause oder Sparbetrieb → nur Protokoll), legt den Auftrag mit `--kind nightly` an und meldet ihn mit `pocket-quota nightly-start <datei>` (Wochen-Stand zu Beginn). `tick` prüft, solange die Datei in `inbox/` liegt: Anstieg ≥ `POCKET_QUOTA_NIGHTLY_BUDGET` Prozentpunkte (3) oder Dauer ≥ `POCKET_QUOTA_NIGHTLY_MAX_MINUTES` (45) → einmal ein dringender Auftrag „Nachtwartung jetzt abschließen, Liegengebliebenes in lagebild.md festhalten“. Den stellt der Watcher wie jeden Auftrag zu.

### Statistik, Status, Karte (FR-010, FR-011, FR-025 bis FR-028)

- Verbrauch je Antwort: einmal je `message.id` (letzter Eintrag), Gewicht nach research.md 6. Rolle aus dem Verzeichnis des Verlaufs.
- Zuordnung zu Aufträgen: Auftragsdateien der Rolle in `inbox/`, `inbox/done/`, `inbox/parked/`; Fenster `created` bis ctime (verschoben) bzw. jetzt (offen). Antwort im Fenster → Art des Auftrags; mehrere Fenster → der zuletzt begonnene; keins → `ohne Auftrag`.
- `stats`: je Rolle, je Art, je Tag (Ortszeit) und Rolle × Art, Anteile in Prozent, Hinweis „Schätzung“, `--json`, `--days N`.
- `status`: Pause, Stufe, Stand mit Quelle und Alter, unterbrochene Rollen, Anteile der letzten 24 Stunden; `--short` für `pocket-status`; `--json`.
- `card`: Titel „Quota“, Schlüssel `quota`, Thema `quota`; `kv` Pause bzw. Woche/5 h, je Rolle ein `bar` (Anteil der letzten 7 Tage), `text` größter Verbraucher (Rolle und Art). Höchstens 12 Elemente. `--send` per `pocket-card`; `tick` schickt nur bei geändertem Inhalt (Hash) und nur mit `POCKET_QUOTA_CARD=1`.

### Pause von Hand (FR-016)

`pocket-quota pause <bis>` (gleiche Regeln wie `pocket-maintenance --postpone`, Art „von Hand“; verlängert nur) und `pocket-quota resume` (hebt jede Pause auf; die Reihe läuft beim nächsten Watcher-Durchlauf).

## Complexity Tracking

| Abweichung | Warum nötig | Einfachere Alternative verworfen, weil |
| --- | --- | --- |
| Python statt Bash für `pocket-quota` | JSON-Verläufe mit Millionen Zeilen, Zeitfenster und Statistik | In Bash mit `jq` je Zeile zu langsam und schwer testbar; `host/lib/frontdoor.py` ist das Vorbild |
