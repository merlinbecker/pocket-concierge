# Implementation Plan: Bilderrahmen zu drei festen Zeiten

**Branch**: `picpak-feste-zeiten` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## Summary

`server/framepush.py` bekommt Uploadzeiten und Zeitfenster (`slot_bounds`, Zustand `slot`), rendert mit `cards.phase_at`, kappt den Backoff am Fensterende. `server/cards.py` vermerkt `day.phase_auto`. Der PicPak-Adapter des Kartenverteilers übernimmt die Fensterregel im strengen Zeitplan; das Standardprofil für PicPak wird „drei feste Zeiten“.

## Constitution Check

- Client so dumm wie möglich: Phase kommt vom Server, keine Client-Änderung. ✔
- Agent-Ausgaben validieren: `phase_auto` setzt nur der Server (bzw. bleibt bei erneuter Prüfung erhalten). ✔
- Generisch: Zeiten nur über Umgebung bzw. Profil, keine persönlichen Werte. ✔
- Außenwirkung: Verhalten des live laufenden Uploads ändert sich erst mit `pocket-update` nach Okay des Nutzers.

## Entscheidungen

1. **Fenster statt Zeitpunkt.** Ein exakter Zeitpunkt ginge bei Neustart, Tresorpause oder fehlender Karte verloren; das Fenster bis zur nächsten Zeit erlaubt Nachholen, ohne die Regel „dazwischen kein Upload“ (gemeint: keine weiteren Aktualisierungen) zu brechen. Verworfen: verpasste Zeit ganz auslassen (Rahmen zeigte bis zu 7 Stunden Altes).
2. **Phase über Marker.** Der Server füllt `phase` bei der Prüfung aus der Uhrzeit; ohne Marker wüsste der Rahmen nicht, ob die Phase vom Agenten kommt. Verworfen: Phase immer überschreiben (Agent könnte bewusst „nacht“ zeigen wollen).
3. **Rahmentag bleibt** an `…_MORNING` gebunden, unabhängig von den Uploadzeiten.

## Betroffene Dateien

`server/framepush.py`, `server/cards.py`, `karten/pocket_karten/core.py`, `karten/pocket_karten/picpak_adapter.py`, Tests, `docs/anleitung-broker.md`, `docs/anleitung-karten.md`, `docs/karten-dsl.md`, `specs/020-bilderrahmen-upload/contracts/frame-push.md`, `CLAUDE.md`, arc42 5, 6, 9, 14, Devlog.
