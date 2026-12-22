# Feature Specification: Schleifenbremse im Watcher

**Feature Branch**: `067-inhalte-sind-daten` (gemeinsamer PR mit Spec 067)
**Created**: 2026-12-22
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Befund der Sicherheitsprüfung (Spec 066, LLM10, Maßnahme 8): Antworten sich zwei Rollen gegenseitig, weckt jede Antwort über `pocket-watch` die andere Rolle. Gebremst wird das heute nur durch die Quota.

## Befund

1. `host/bin/pocket-watch` reagiert per `inotifywait` auf neue Dateien in den Inboxen und weckt die Rolle per `tmux send-keys`; dazu Takt (`NUDGE_INTERVAL`), Mindestabstand je Rolle (`NUDGE_MIN_GAP`, 120 s), Quota-Pause und Sparbetrieb. Zustand liegt in `~/.local/state/pocket-concierge/` (z. B. `paused-until`); `last_nudge` hält der Prozess im Speicher.
2. Jeder Auftrag trägt im Kopf `from:` (von `pocket-inbox --from`, Standard der Name des Arbeitsordners).
3. Nutzer-Eingaben kommen mit Absendern, die keine Rolle sind: `web` bzw. `PDC_DEVICE_NAME` (pocket-server), `eingang` (Eingangs-Queue), `karten` (Antworten auf Karten). System-Hinweise (Nachtwartung, Erinnerungen, Quota, Bilderrahmen, Transkription) schreibt der Concierge an sich selbst (`--from concierge`); der Broker als `broker`.
4. Die Unit lädt `/etc/pocket-concierge/pocket-concierge.env`.

## User Scenarios & Testing

### User Story 1 – Schleife wird gebremst (P1)

Zwei Rollen antworten sich in kurzer Folge. Nach N Weckvorgängen eines Paares im Fenster weckt der Watcher die Zielrolle dafür nicht mehr; die Aufträge bleiben in der Inbox. Journal und Concierge bekommen einmal einen Hinweis, `pocket-status` zeigt „Schleifenbremse aktiv: A→B“.

**Acceptance** (`bash host/tests/test-schleifenbremse.sh`, Attrappen für tmux, pocket-quota, systemctl): drei Weckvorgänge bei N = 3, der vierte nicht; Auftrag liegt noch; genau ein Hinweis im Journal und an den Concierge, auch nach weiteren Aufträgen; Status zeigt die Bremse ohne Inhalte.

### User Story 2 – Nutzer und andere Paare bleiben frei (P1)

Während ein Paar gebremst ist, weckt ein Auftrag vom Nutzer (`web`), aus dem Eingang, vom System (an sich selbst) oder von einem anderen Rollenpaar die Rolle wie gewohnt. Die Gegenrichtung hat ein eigenes Konto.

### User Story 3 – Nach dem Fenster geht es weiter (P1)

Läuft das Fenster ab, löst der Watcher die Bremse, schreibt das ins Journal und weckt die Rolle, wenn Aufträge liegen. `POCKET_LOOP_BRAKE_MAX=0` schaltet die Bremse ab.

### Edge Cases

- Watcher startet neu: Zustand liegt in Dateien; `last_nudge` beginnt bei 0, dann zählen alle liegenden Aufträge als neu (höchstens ein zusätzlicher Weckvorgang).
- Gebremst ist ein Paar an den Concierge: Der Hinweis an den Concierge weckt ihn einmal (Absender `watch`, nie gebremst); er sieht dabei auch die liegenden Aufträge. Gewollt: Er soll die Schleife sehen.
- Wecken scheitert (keine Sitzung): kein Weckvorgang gezählt.
- Quota-Pause: Wecken nach der Pause (`resume_after_pause`) läuft ohne Bremse; eine Pause dauert ohnehin länger als das Fenster.

## Requirements

- **FR-001**: Je Paar Absender→Empfänger, bei dem der Absender eine andere Rolle aus `POCKET_CONCIERGE_ROLES` ist, höchstens `POCKET_LOOP_BRAKE_MAX` (10) Weckvorgänge in `POCKET_LOOP_BRAKE_WINDOW` Sekunden (1800); konfigurierbar in `pocket-concierge.env`, 0 schaltet ab.
- **FR-002**: Maßgeblich sind die Aufträge, die seit dem letzten Wecken der Rolle angekommen sind. Geweckt wird, wenn einer davon von keinem Rollenpaar stammt (Nutzer, Geräte, Eingang, Kartenverteiler, Broker, System, an sich selbst) oder sein Paar unter der Grenze liegt; gezählt werden die Paare unter der Grenze, erst nach erfolgreichem Wecken.
- **FR-003**: Darüber wird nicht geweckt, Aufträge bleiben unverändert in der Inbox. Je Paar und Bremse einmal: Zeile im Journal und Auftrag `pocket-inbox --to concierge --from watch`.
- **FR-004**: Zustand in `~/.local/state/pocket-concierge/loop-brake` (`<epoch> <von> <an>`) und `loop-brake-active` (`<von> <an> <bis>`), jeweils atomar ersetzt (temporäre Datei im selben Ordner, `mv`).
- **FR-005**: Läuft das Fenster ab, wird die Bremse gelöst (Journal) und die Rolle geweckt, wenn Aufträge liegen; der Watcher wartet höchstens bis zu diesem Zeitpunkt.
- **FR-006**: `pocket-status` zeigt je aktivem Paar „Schleifenbremse aktiv: A→B“ mit der Zeit, ab der wieder geweckt wird; nur Rollennamen und Zeiten.
- **FR-007**: Tests im Stil von `host/tests`, shellcheck sauber; CI-Schritt.
- **FR-008**: Doku: `docs/rollen.md` (Sitzungen wecken), arc42 5, 8, 11, 14.

## Annahmen

1. **Gezählt werden Weckvorgänge, nicht Nachrichten**, wie im Auftrag beschrieben; der Mindestabstand von 120 s bleibt davor. Mit beiden gilt: höchstens 10 Weckvorgänge je Paar in 30 Minuten.
2. **„Vom Nutzer“ heißt: Absender ist keine andere Rolle.** Der Nutzer spricht direkt in einer Sitzung (kein Wecken nötig) oder über Web-UI und Geräte (`web`, Gerätename, `eingang`, `karten`). Ein Absender, der zugleich Name einer Rolle ist, gilt als Rolle.
3. **Absender sind nicht bezeugt.** Wer einen falschen Absender einträgt, umgeht die Bremse; sie schützt gegen Versehen, nicht gegen Absicht (Risiko „Absender nicht bezeugt“ bleibt offen). *Nachtrag Spec 069:* Mit dem öffentlichen Schlüssel zählt nur der vom Broker bezeugte Absender; Unbezeugtes bildet ein eigenes Paar `unbezeugt→<rolle>`.
4. **Gemischte Weckvorgänge** (gebremstes Paar plus freier Auftrag) wecken; die Rolle sieht dann die ganze Inbox. Das gebremste Paar wird dabei nicht gezählt.
5. Kein neues Werkzeug, keine neue Unit.

## Success Criteria

- **SC-001**: Eine Schleife zwischen zwei Rollen kostet höchstens N Weckvorgänge je Richtung und Fenster.
- **SC-002**: Keine Nachricht geht verloren, Nutzer-Eingaben werden nie verzögert.
- **SC-003**: Host-Tests und shellcheck grün.
