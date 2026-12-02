# Feature Specification: „Stand HH:MM“ in der Fußzeile des Bilderrahmens

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt; mit Spec 042 entsteht auch die Fußzeile aus der Tilemap.

**Feature Branch**: `picpak-stand` | **Created**: 2026-12-01 | **Status**: Gebaut

**Input**: Wunsch des Nutzers (über den Concierge, 01.12.): „In der Fußzeile rechts die Uhrzeit des Uploads anzeigen (z. B. ‚Stand 13:00‘), damit man sieht, wie alt das Bild ist. Links bleibt ‚+n weitere‘. Zeit = Zeitpunkt des Renderns für den Upload (Ortszeit), nicht der Karte. Gleiches gern auf R1 (falls Platz), Web/Playdate nicht nötig.“

## Annahmen

- **Nur das hochgeladene Bild** (pocket-frame-push und PicPak-Adapter des Kartenverteilers) trägt „Stand HH:MM“ rechts in der Fußzeile der Layout-Karten, Ortszeit (`POCKET_CONCIERGE_TZ`) des Uploads. Vorschau, Endpunkt `/internal/render/picpak` und Referenzbilder bleiben ohne Stempel (Parität mit der Web-Vorschau unverändert).
- **Hash ohne Stempel**: Die Änderungsprüfung (Spec 020/027/030) vergleicht das Bild ohne Uhrzeit; sonst gäbe es jede Stunde einen Upload, nur weil sich die Uhrzeit ändert. Der Stempel zeigt also die Zeit des letzten tatsächlichen Uploads.
- **R1** nicht: Die Creation zeigt die Karte live und aktualisiert sie sofort; ein Stand-Stempel hätte dort keine Aussage. Web und Playdate ebenso nicht.

## Requirements

- **FR-001**: `picpak.render_png(karte, theme, stamp)`; Stempel rechtsbündig in der Fußzeile, innerhalb der Nutzfläche.
- **FR-002**: Upload mit Stempel, Hash ohne Stempel, in `server/framepush.py` und `karten/pocket_karten/picpak_adapter.py`.

## Success Criteria

- **SC-001**: pytest: Stempel sichtbar, Rest des Bildes unverändert, Rand weiß; gleiche Karte zu späterer Uploadzeit löst keinen Upload aus.
