# Tasks: Bilderrahmen zu drei festen Zeiten

**Input**: `specs/027-picpak-feste-zeiten/` (spec.md, plan.md)

- [x] T001 [US2] `server/cards.py`: `day.phase_auto`, `phase_at`
- [x] T002 [US1] `server/framepush.py`: `POCKET_CONCIERGE_FRAME_PUSH_TIMES`, `slot_bounds`, Fensterregel, Backoff-Kappung, Status
- [x] T003 [P] `server/tests/test_framepush.py`: Fenster, Nachholen, Phase, Konfiguration, Neustart
- [x] T004 [US1] `karten/pocket_karten/core.py`: `PICPAK_PROFILE`, einmalige Umstellung; `picpak_adapter.py`: Fensterregel, Phase, Kappung
- [x] T005 [P] `karten/tests/test_picpak.py`: drei Zeiten, Phase, Umstellung
- [x] T006 Doku: Anleitungen, Vertrag Spec 020, Karten-DSL, CLAUDE.md, arc42, Devlog
