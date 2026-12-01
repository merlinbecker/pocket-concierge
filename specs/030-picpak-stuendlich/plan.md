# Implementation Plan: Bilderrahmen stündlich mit Start und Abschluss

**Branch**: `picpak-stuendlich` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

`server/framepush.py`: `parse_times` (Reihen), `slot_view`, `select_card(…, closing)`, Rendern mit Ansicht. `server/cards.py`: `phase_at` nimmt eine Ansicht. Kartenverteiler: `PICPAK_PROFILE` mit 15 Zeiten und `abschluss`, `PICPAK_TYPES` `heute`, `abend`; Adapter wählt zur letzten Zeit den Abschluss-Typ und schließt ihn sonst aus; Fensterbeginn aus dem Profil statt aus dem geplanten Zeitpunkt (ein übersprungener Termin – etwa nach Ruhezustand – zählt so nicht als falsche Ansicht).

## Constitution Check

Client unverändert (Server rendert), keine persönlichen Werte, Außenwirkung erst mit `pocket-update` nach Okay. ✔

## Entscheidungen

1. **Ansicht aus der Position** in der Zeitliste (erste/letzte), nicht aus der Uhrzeit: So bleibt der Abschluss auch bei anderen Zeiten (z. B. 21:00) der Abschluss. Verworfen: Phase aus der Uhrzeit (18:00 wäre schon „abend“, der Abschluss nicht erkennbar).
2. **Abschluss als Profilfeld** `abschluss` im Kartenverteiler statt fester Regel, damit andere Rahmen andere Typen wählen können. Verworfen: Rotation `heute, abend` (wechselt bei jeder Zeit).
3. **Bis zu 48 Zeiten** je Profil, damit auch halbstündlich möglich ist.

## Betroffene Dateien

`server/framepush.py`, `server/cards.py`, `karten/pocket_karten/core.py`, `karten/pocket_karten/picpak_adapter.py`, `karten/pocket_karten/static/app.js`, Tests, Anleitungen, Vertrag Spec 020, CLAUDE.md, arc42 5, 6, 9, 12, 14, Devlog.
