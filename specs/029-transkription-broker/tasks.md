# Tasks: Transkription über den Rechte-Broker

**Input**: `specs/029-transkription-broker/` (spec.md, plan.md)

- [x] T001 Prüfen: Wo wird transkribiert (pocket-server, beide Weichen), geht Multipart durch den Broker (ja, ohne Änderung)
- [x] T002 [US1] `server/stt.py`: `PDC_VOXTRAL_ZUGANG`, `multipart`, `transcribe_voxtral_broker`, `broker_outcome`, Anfrage und Hinweis einmal, `route`
- [x] T003 [US1] `server/main.py`: `stt_route` in `/health`
- [x] T004 [P] `server/tests/test_stt_broker.py`: Format, Fehlerwege, einmal anfragen/melden, Größe, alter Weg, Karte
- [x] T005 [P] `broker/tests/test_e2e.py`: `stt.py` → `pocket-secret` → `role.sock` → Broker → Mistral-Attrappe (Multipart heil, Key nie beim Dienst)
- [x] T006 [US3] `/broker/`: Vorlage „Mistral“, Häkchen „gleich freigeben“; `broker/tests/test_web.py`
- [x] T007 Host: Vorlage `server.env`, Hinweis bei `MISTRAL_API_KEY`; shellcheck
- [x] T008 Doku: `docs/anleitung-transkription.md`, Anleitung Broker, `rollen.md`, `poc-setup.md`, `CLAUDE.md`, arc42 5, 6, 7, 8, 9, 11, Devlog
