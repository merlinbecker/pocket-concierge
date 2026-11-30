# Tasks: Kartenverteiler

**Input**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md), [contracts/](contracts/)

**Tests**: ja (Prinzip V); jede Phase mit pytest bzw. Host-Test. Migration mit Außenwirkung nur als Schalter, Standard „parallel“/„schatten“.

Format: `[ID] [P?] [Story] Beschreibung`; [P] = parallel möglich.

## Phase 1: Kern und Migration (MVP, US1, US2, US3 teilweise)

- [x] T001 [US1] Paket `karten/pocket_karten/`: `config.py` (Umgebung `PKK_*`, Server-Verzeichnis für `cards.py`/`picpak.py`), `peer.py` (Kopie der Peer-Erkennung des Brokers; Zusammenführen später)
- [x] T002 [US1] `store.py`: Schema aus data-model.md (WAL, Lock), `meta`, Protokoll mit Hash-Kette und Prüfung
- [x] T003 [US1] `secrets_scan.py`: Token-Muster (GitHub, Bearer, private Schlüssel, Präfixe wie im Broker), Prüfung des Rohtexts
- [x] T004 [US1] `core.py`: Einliefern (Quelle, Typ-Ableitung, wirksame Vertraulichkeit, Fassungen, Idempotenz, Typ neu = AUS, Lockerung protokollieren), Auswahl je Gerät mit Grund, `entfernt` bei Rechte-Minderung bzw. vertraulicherer Fassung
- [x] T005 [US3] Registry: Geräte-Arten (web, playdate, picpak), Schlüssel `pkd_…` (nur SHA-256), Sperren/Entsperren/Entfernen, Matrix, Vorgaben je Quelle, Vorlagen
- [x] T006 [US2] Bestandsübernahme beim ersten Start: „Playdate (Bestand)“ aus Hash von `PDC_TOKEN`, „Web (Bestand)“, PicPak aus `POCKET_CONCIERGE_FRAME_PUSH`, Karten aus `pdc.db` (nur lesend, gleiche `seq`), Typen AN für Bestand; Cursor-Untergrenze aus `pdc.db`
- [x] T007 [US1] Geräte-Strom: Abruf (`inbox`-Format, Zukunfts-Cursor), SSE (`card`, `entfernt`, Trennen bei Sperre ≤ 5 s), Karten ohne `choices` für Anzeige-Geräte
- [x] T008 [US5] Interaktion: interaktiv, zugestellt, idempotent, erste Antwort gewinnt; Vormerkung als abgeleitete Fassung (`done`, `pending`); Antwortweg (Concierge/Dienste über pocket-server, andere Rollen per `pocket-inbox`)
- [x] T009 [US3] Kopplung: Gerätecode (Start, Bestätigen, Abholen), Browser-Gerät, Schlüssel einmal
- [x] T010 [US6] Aufbewahrung 30 Tage, Protokoll 90 Tage mit Anker
- [x] T011 [US1] `app.py`/`serve.py`: Rollen-Socket mit Identität je Verbindung (uvicorn-Protokoll), Web-Socket, Hintergrund-Takt; `cli.py` (`status`, `geraet`, `matrix`, `pruefen`)
- [x] T012 [P] [US1] Tests `karten/tests/`: Einliefern, Vertraulichkeit, Matrix, neue Typen, Geheimnisse, Schlüssel, Sperre, Abruf/SSE, Interaktion, Vormerkung, Kopplung, Bestand, Aufräumen, Kette
- [x] T013 [US2] pocket-server: Weiche `PDC_KARTEN_MODE` (`parallel` Standard, `karten`), Weiterleitung `/inbox`, `/events`, `/interaction` (Gerät und Web-UI), `/geraet/v1/kopplung*`, Schlüsselprüfung für Ingest (5 s), `POST /internal/karten/interaktion`; Tests `server/tests/test_karten_weiche.py`
- [x] T014 [US2] `pocket-card`: zusätzlich an `rolle.sock` (`--typ`, `--vertraulich`, `--thema`), Fehler dort im Modus `parallel` nur Hinweis
- [x] T015 [US2] Host: Unit `pocket-karten.service`, `host/lib/karten.sh` (an/aus `POCKET_CONCIERGE_KARTEN`, Status), `setup-host.sh`, `pocket-status`, Test `host/tests/test-karten.sh`; CI `karten.yml`

## Phase 2: UI `/karten/` (MVP, US3, US4, US6, US8)

- [x] T016 [US4] UI-API nach contracts/ui-api.md: Zonenregel (tailnet alles, außen nur rechte-mindernd), CSRF `__Host-pkk`, Akteur ins Protokoll
- [x] T017 [US3] Seite `/karten/` ohne Bibliotheken: Geräte (online/offline, zuletzt, nächstes Aufwachen, letzte Zustellung, Bestandswarnung), Anmelden (Code, Browser, PicPak-Zugang, Schlüssel einmal), Matrix mit Freigaben und Vorgaben, Verlauf mit Vorschau, Testkarte, Protokoll
- [x] T018 [US4] Frontdoor: `frontdoor.py --karten-socket` (Ort `/karten/` owner-only), `geraet` in der Geräte-Zone, `karten` reserviert; `sites.json`-Eintrag; Tests im Generator

## Phase 3: PicPak, Abgleich, Präsenz (MVP, US5, US8)

- [x] T019 [US5] PicPak-Adapter: Regeln aus Spec 020 (Rahmentag, 60 s, Hash, Fehlerwege, Hinweise, Anfrage, Neustart), Sammelzeit 5 s, Schalter `POCKET_CONCIERGE_KARTEN_PICPAK=schatten|upload`, Bild in `bilder`, `next_poll_eta` → nächstes Aufwachen
- [x] T020 [US8] Aktualisierungsprofile `live`/`zeitplan` (Zeiten, Rotation, Takt, sofort beim Abhaken), Präsenz, Aktivieren mit Anforderung fehlender Karten (Frist, Rückfall)
- [x] T021 [US8] Host: Schalter `POCKET_CONCIERGE_KARTEN_PICPAK` (bei `upload` `pocket-frame-push` aus), Status-Zeilen
- [x] T022 Doku: arc42 (3, 5, 6, 7, 8, 9, 11, 12, 13), `docs/karten-dsl.md` (1.5 `pending`), Anleitung, `CLAUDE.md`, Devlog, Kennzeichnung in Spec 004, 006, 020

## Später (nicht im MVP)

- [ ] T023 Step-up von außen wie beim Broker (offene Frage 3)
- [ ] T024 Playdate-Client: Kopplung mit Gerätecode
- [ ] T025 Adapter E-Ink mit Abruf, G1, Rabbit R1
