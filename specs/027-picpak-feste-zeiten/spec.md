# Feature Specification: Bilderrahmen zu drei festen Zeiten

> **Status:** ersetzt durch Spec 030 · Stand 2026-12-01  
> Auch die stündlichen Zeiten aus Spec 030 sind überholt: Der Rahmen holt sein Bild selbst, wenn er aufwacht ([Spec 039](../039-karte-bei-abruf/spec.md)).

**Feature Branch**: `picpak-feste-zeiten`

**Created**: 2026-12-01

**Status**: Gebaut (2026-12-01), Zeiten ersetzt durch [Spec 030](../030-picpak-stuendlich/spec.md) (Fensterregel bleibt), Einspielen nach Okay des Nutzers (zusammen mit dem Nachtrag „nur Tageskarte“ zu Spec 020/023)

**Input**: Klarstellung des Nutzers (über den Concierge, 01.12.): „Nur Kartentyp Tageskarte bleibt richtig. Der Rahmen soll genau 3-mal am Tag aktualisiert werden, nicht bei jeder Änderung. Feste Upload-Zeiten, Vorgabe 05:30 (Tageswechsel), 12:00 und 17:00, konfigurierbar, dazwischen kein Upload. Zum Zeitpunkt jeweils die neueste Karte heute-T rendern. Die Tagesphase beim Rendern aus der Uploadzeit ableiten, wenn die Karte kein phase-Feld hat. Ein Fehlschlag darf nachgeholt werden (Backoff wie bisher), aber höchstens bis zum nächsten Termin. Im Kartenverteiler das PicPak-Aktualisierungsprofil entsprechend (langsam, 3 feste Zeiten).“

## Überblick

`pocket-frame-push` (Spec 020) lud bisher jede geänderte Tageskarte hoch (höchstens 1/min). Ab jetzt gibt es **Zeitfenster**: Jede Uploadzeit öffnet ein Fenster bis zur nächsten. In jedem Fenster lädt der Dienst höchstens einmal erfolgreich hoch, und zwar die neueste Tageskarte. Der Kartenverteiler (Spec 023) bekommt dasselbe Verhalten als Standardprofil für PicPak-Geräte.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Uploadzeiten 05:30, 12:00, 17:00, konfigurierbar; dazwischen kein Upload.
- Neueste Karte `heute-T` zur Uploadzeit; nur Tageskarte (Nachtrag 2026-12-01 zu Spec 020/023).
- Tagesphase aus der Uploadzeit, wenn die Karte keine eigene hat.
- Nachholen nach Fehlschlag mit Backoff, höchstens bis zur nächsten Uploadzeit.

### Annahmen dieser Spec

- **Konfiguration** `POCKET_CONCIERGE_FRAME_PUSH_TIMES` (Liste `HH:MM`, Komma oder Leerzeichen; Standard `05:30,12:00,17:00`). Ungültige Einträge werden übersprungen (Hinweis in `pocket-status`), ohne gültige gilt der Standard. Der Rahmentag wechselt weiter mit `POCKET_CONCIERGE_FRAME_PUSH_MORNING` (05:30).
- **Fenster**: von einer Uploadzeit bis zur nächsten (die letzte des Tages bis zur ersten des nächsten). Im Fenster: Gibt es noch keine Tageskarte, wartet der Dienst im Fenster weiter und lädt sie hoch, sobald sie kommt (z. B. die Tageskarte erst um 06:10). Stimmt das Bild schon (gleicher SHA-256), ist das Fenster ohne Upload erledigt. Ein erledigtes Fenster übersteht einen Neustart (Zustand `slot`).
- **Nach dem Einspielen** ist das laufende Fenster noch offen: Der Dienst lädt einmal das aktuelle Bild (mit abgeleiteter Phase), danach gelten die Zeiten.
- **Backoff** wie bisher, aber gekappt auf das Ende des Fensters; nur ein `Retry-After` (429) des Rahmendienstes gilt unverändert.
- **Phase**: Der Server vermerkt in geprüften Layout-Karten `day.phase_auto: true`, wenn der Agent keine `phase` geschickt hat. Beim Rendern für den Rahmen ersetzt `cards.phase_at(karte, uploadzeit)` dann die Phase (05:30 → morgen, 12:00 → mittag, 17:00 → abend). Eine Karte ohne eigene Phase ändert dadurch ihr Bild zu jeder Uploadzeit; das ist gewollt. Karten mit eigener `phase` bleiben, wie sie sind. Web und Playdate ignorieren das Feld.
- **Kartenverteiler**: Standardprofil für PicPak `{"art": "zeitplan", "zeiten": ["05:30", "12:00", "17:00"], "rotation": ["heute"], "takt_min": 0, "sofort_bei_abhaken": false}` (Bestandsgerät, neue Geräte); vorhandene PicPak-Geräte werden einmalig umgestellt (Meta `picpak_drei_zeiten`). Im Zeitplan ohne „sofort beim Abhaken“ gilt dieselbe Fensterregel wie oben (auch für neue Karten zwischen den Zeiten), mit Phase aus der Uploadzeit. Profile mit „sofort beim Abhaken“ und `live` verhalten sich wie bisher.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Drei Bilder am Tag (Priority: P1)

1. **Given** die Tageskarte ändert sich um 08:10 und 09:00, **Then** bleibt das Bild von 05:30 bis 12:00; um 12:00 kommt der letzte Stand.
2. **Given** um 05:30 gibt es noch keine Tageskarte, **When** sie um 06:10 kommt, **Then** lädt der Dienst sie sofort hoch, danach bis 12:00 nichts mehr.
3. **Given** ein Upload um 11:59:30 scheitert mit 500, **Then** liegt der nächste Versuch spätestens um 12:00 (neues Fenster).

### User Story 2 – Bild passt zur Tageszeit (Priority: P1)

1. **Given** eine Tageskarte ohne `phase`, **Then** zeigt das Bild um 05:30 die Phase morgen, um 12:00 mittag, um 17:00 abend.

### Edge Cases

- `POCKET_CONCIERGE_FRAME_PUSH_TIMES` leer oder ungültig → Standard und Hinweis.
- Neustart im erledigten Fenster → kein Upload bis zur nächsten Zeit.

## Requirements *(mandatory)*

- **FR-001**: Uploads nur in Zeitfenstern ab den Uploadzeiten, je Fenster höchstens ein erfolgreicher Upload.
- **FR-002**: Neueste Karte `heute-T` zum Zeitpunkt des Uploads; ohne Karte im Fenster weiter warten.
- **FR-003**: Phase aus der Uploadzeit für Karten ohne eigene Phase (`day.phase_auto`).
- **FR-004**: Backoff gekappt auf die nächste Uploadzeit (außer `Retry-After`).
- **FR-005**: Kartenverteiler: Standardprofil PicPak mit drei Zeiten, einmalige Umstellung, Fensterregel im strengen Zeitplan.
- **FR-006**: `pocket-status` zeigt als „nächster geplant“ die nächste Uploadzeit.

## Success Criteria

- **SC-001**: pytest grün (`server/tests/test_framepush.py`, `karten/tests/test_picpak.py`), Host-Tests grün.
- **SC-002**: Doku (Anleitungen, Vertrag Spec 020, Karten-DSL, arc42 5, 6, 9, 14) beschreibt die Regel.
