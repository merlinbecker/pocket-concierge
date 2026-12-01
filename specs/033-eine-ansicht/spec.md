# Feature Specification: Eine Ansicht mit Interaktionsfenster

> **Status:** teilweise umgesetzt · Stand 2026-12-01  
> Eine Ansicht mit Fenster gilt und ist im Web gebaut; Playdate und R1 folgen mit dem Tile-Raster (Spec 042).

**Feature Branch**: `eine-ansicht`

**Created**: 2026-12-01

**Status**: Web gebaut; Playdate-App „Pocket Concierge“ und R1 folgen (gleiches Prinzip, sie haben das Overlay schon für Aktionen)

**Input**: Wunsch des Nutzers nach dem ersten Durchstich (über den Concierge, 01.12.): „Es gibt vorerst nur eine Karte, die Übersichtskarte (Tageskarte). Alte Karten raus aus der Ansicht. Quittungen, Antworten, Fragen, Fehler und Auswahl sind keine eigenen Karten zum Anklicken, sondern erscheinen in der Interaktionsschicht: ein Fenster über der Tageskarte, in dem man interagiert, danach ist man wieder auf der Karte. Nach dem Bestätigen springt die Ansicht wieder auf die einzige Karte. Alle anderen bisherigen Karten aus der Web-UI entfernen (Verlauf in /karten/ darf bleiben).“

## Annahmen

- **Übersichtskarte** = die neueste Layout-Karte (`layout: day` oder `day-summary`; die Abendkarte ist der Abschluss derselben Kalenderkarte). Ohne sie zeigt die Ansicht den Ladehinweis des Renderers.
- **Interaktionsfenster**: jede andere Karte, älteste zuerst, als Fenster mittig über der abgedunkelten Übersichtskarte (eigene Zeichenfläche, ohne Glättung, ca. 86 % der Größe). Fußzeile „n weitere · B schließen“. Ersetzt der Server eine Karte (gleicher Schlüssel, z. B. Quittung → Triage, Status → Antwort des Jobs), aktualisiert sich das Fenster.
- **Schließen**: B/Esc schließt erst offene Aktionen, dann das Fenster; eine Auswahl (`choices`) im Fenster sendet und schließt es. Abhaken in der Übersichtskarte bleibt wie bisher. Geschlossene Fenster verschwinden aus der Ansicht (nicht mehr erreichbar; die Inhalte hat der Concierge, der Verlauf bleibt im Kartenverteiler).
- **Alter Stapel**: beim ersten Laden der neuen Version wird der gespeicherte Kartenstapel bis auf die Übersichtskarte geleert (`pdc.oneview`). Blättern (◀ ▶, ← →) und die Liste „Letzte Karten“ entfallen.
- **Server und Kartenverteiler** bleiben unverändert; die Regel gilt nur in der Darstellung.

## Requirements

- **FR-001**: Web zeigt nur die Übersichtskarte; alle anderen Karten nacheinander im Interaktionsfenster darüber.
- **FR-002**: B bzw. eine Auswahl schließt das Fenster, danach Übersichtskarte (bzw. nächstes Fenster).
- **FR-003**: Alter Kartenstapel einmalig geleert, kein Blättern.
- **FR-004**: Playdate und R1 folgen mit demselben Prinzip (eigene Tasks, nach dem Durchstich).

## Success Criteria

- **SC-001**: Hand-Probe im Durchstich: Text senden → Fenster „Abgelegt“ → wird zur Antwort → B → Tageskarte; Frage mit Auswahl → wählen → Tageskarte.
