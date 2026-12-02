# Feature Specification: Bilderrahmen stündlich mit Start und Abschluss

> **Status:** ersetzt durch Spec 039 · Stand 2026-12-01  
> Statt Uploads nach Uhrzeit holt der Rahmen sein Bild beim Aufwachen ([Spec 039](../039-karte-bei-abruf/spec.md)); der Abschluss um 19:00 wird Phase `abend` der Tageskarte ([Spec 041](../041-nur-heute/spec.md)).

**Feature Branch**: `picpak-stuendlich`

**Created**: 2026-12-01

**Status**: Gebaut (2026-12-01), Zeiten vom Nutzer bestätigt; Einspielen nach Okay des Nutzers

**Input**: Nachtrag des Nutzers zur Tageskarte (über den Concierge, 01.12.), Teil B: „Statt 3 festen Zeiten tagsüber stündlich. Morgens Start (05:30, Ansicht morgen), dann stündlich bis abends (Ansicht mittag, das Zwischendrin), abends der Abschluss als letzte Aktualisierung (Ansicht abend = Abschluss des Tages, also erledigt/verschoben; dafür darf die Abendkarte abend-T als Abschluss-Ansicht derselben Kalenderkarte auf den Rahmen), über Nacht bis morgens kein Upload. 05:30 Start, stündlich zur vollen Stunde 06:00–18:00, Abschluss 19:00, konfigurierbar. Upload nur bei geändertem Bild (Hash) wie bisher. Kartenverteiler-Profil PicPak entsprechend.“ Zeiten am selben Tag vom Nutzer bestätigt.

## Überblick

Ersetzt die drei Zeiten aus [Spec 027](../027-picpak-feste-zeiten/spec.md) durch einen Tagestakt; die Fensterregel (je Fenster höchstens ein Upload, Nachholen bis zur nächsten Zeit) bleibt. Neu sind **Ansichten** je Uploadzeit und die **Abendkarte als Abschluss**, die den Nachtrag „nur Tageskarte“ (Spec 020 FR-014, Spec 023) für genau diese eine Zeit lockert.

## Annahmen dieser Spec

- **Zeiten** `POCKET_CONCIERGE_FRAME_PUSH_TIMES`, Standard `05:30,06:00-18:00/60,19:00`. Neu sind Reihen `HH:MM-HH:MM/Minuten` (beide Enden eingeschlossen, 5–1440 Minuten).
- **Ansicht**: erste Zeit des Tages = `morgen` (Start), letzte = `abend` (Abschluss), alle anderen = `mittag`. Eine Tageskarte ohne eigene Phase (`day.phase_auto`) bekommt die Phase der Ansicht (`cards.phase_at(karte, zeit, ansicht)`); deshalb ändert sich ihr Bild genau dreimal am Tag (05:30, 06:00, 19:00) – dazwischen nur, wenn sich die Karte ändert. „To-dos im Vordergrund“ am Morgen ist eine Frage des Layouts (Nachtrag Teil A) und nicht Teil dieser Spec.
- **Abschluss**: Zur letzten Zeit gilt die neueste Abendkarte `abend-T`, sonst die Tageskarte (mit Phase abend). Zu allen anderen Zeiten nie die Abendkarte.
- **Nacht**: Das letzte Fenster reicht bis zum Start am nächsten Morgen; nach dem Abschluss gibt es also nur noch Nachholversuche, keinen weiteren Upload.
- **Kartenverteiler**: Standardprofil PicPak `zeiten` = 05:30, 06:00 … 19:00 (15 Zeiten), `rotation` `["heute"]`, `abschluss: "abend"` (neues, optionales Feld: Kartentyp nur zur letzten Zeit), `sofort_bei_abhaken: false`; Matrix für PicPak `heute` und `abend`. Vorhandene PicPak-Geräte werden einmalig umgestellt (Meta `picpak_stuendlich`). Ein Profil darf bis zu 48 Zeiten haben (bisher 12). Die Seite `/karten/` fragt beim Bearbeiten nach dem Abschluss-Typ.
- **Hash-Regel** und alle Fehlerwege wie Spec 020/027.

## User Scenarios & Testing *(mandatory)*

1. **Given** die Tageskarte ändert sich um 08:10, **Then** kommt sie um 09:00 auf den Rahmen, nicht früher.
2. **Given** eine Abendkarte liegt ab 17:30 vor, **Then** bleibt tagsüber die Tageskarte, um 19:00 kommt die Abendkarte, danach bis 05:30 nichts.
3. **Given** eine Tageskarte ohne `phase`, **Then** Uploads um 05:30 (morgen), 06:00 (mittag) und 19:00 (abend), dazwischen keiner.

## Requirements *(mandatory)*

- **FR-001**: Uploadzeiten mit Reihen, Standard wie oben.
- **FR-002**: Ansicht je Uploadzeit, Phase aus der Ansicht für Karten ohne eigene Phase.
- **FR-003**: Abendkarte nur zur letzten Zeit (Abschluss), in `pocket-frame-push` und im PicPak-Adapter.
- **FR-004**: Kartenverteiler-Standardprofil und einmalige Umstellung wie oben.

## Success Criteria

- **SC-001**: pytest grün (`server/tests/test_framepush.py`, `karten/tests/test_picpak.py`), Host-Tests grün.
