# Tasks: Karte bei Abruf prüfen

**Input**: `specs/039-karte-bei-abruf/` (spec.md, plan.md, contracts/picpak-pull.md)

**Tests**: ja (Verfassung V). Zwei Teile für zwei getrennte Builder; gemeinsame Grundlage ist nur der Vertrag. Teil B baut im Repo PikPakFeeder mit dessen eigenem Spec Kit.

## Teil A – pocket-concierge

### Phase A1: Prüfung beim Abruf (US1, US2)

- [x] A001 [US1] `karten/pocket_karten/frische.py`: `past_event` (FR-004, `HH:MM`, `HH:MM-HH:MM`, vor 05:30 = Folgetag, Dauer `PKK_TERMIN_DAUER_MIN`), `refresh_day` (Phase per `cards.phase_at`, Termine filtern, `day.now` nach 2 h); Tests `karten/tests/test_frische.py` mit fester Uhr
- [x] A002 [US1] `core.py`: `check(dev_id, now, eta)` legt bei geändertem Körper eine abgeleitete Fassung an (`_new_version(derived=True)`, `_distribute`, `_notify`), höchstens eine je Karte und Minute; `activate()` ruft `check`
- [x] A003 [US2] `config.py`: `PKK_AUFFRISCHEN` mit `@HH:MM` (Standard `heute=heute-{T},abend=abend-{T}@19:00`), `PKK_TERMIN_DAUER_MIN`; `core.py`: Anforderungen je Anlass (Morgen/Abend 1 je Tag, Nachfüllen `heute-T#nachfuellen` 1 je Stunde), `REQUEST_PAUSE` nur noch für Altfälle; Tests: simulierter Tag mit Abrufen alle 5 min → genau 1/1/≤1 je Stunde (SC-002)
- [x] A004 [US1] `app.py`: `/v1/geraet/inbox` prüft bei jedem Aufruf, `stream` beim Verbinden und in der Lebenszeichen-Runde höchstens alle 300 s; Tests in `karten/tests/test_app.py`
- [x] A005 [US1] Weg ohne Kartenverteiler unverändert (FR-007): Test in `server/tests/test_karten_weiche.py`

### Phase A2: Bild-Endpunkt (US3)

- [x] A006 [US3] `core.py` `issue_pull_key` (nur `picpak`), Web-API `POST /karten/api/geraete/{dev}/abrufschluessel` (CSRF, Eigentümer, `RAISING`), Knopf und Anzeige „letzter Abruf“ in `static/app.js`; PicPak-Schlüssel an Inbox/Events/Interaktion → 403
- [x] A007 [US3] `picpak_adapter.py`: `view_for_pull` (FR-022, Abschluss per Eta), `pull(dev, now, eta, inm)` mit ETag ohne Stempel, PNG mit Stempel, Speicher 30 s, Zustand `abgeholt`; `touch(dev, eta)`
- [x] A008 [US3] `app.py`: `GET /v1/geraet/picpak/bild` (200/204/304/401/429 nach Vertrag, `X-PKK-Ansicht`); Tests `karten/tests/test_picpak_pull.py` (Vertragstests, SC-003)
- [x] A009 [US3] `server/main.py`: Route `/geraet/v1/picpak/bild`, `Authorization: Bearer` → `X-PKK-Schluessel`, `If-None-Match`/`X-Next-Poll-Eta` durchreichen, binäre Antwort, 503 ohne Verteiler; Pfad öffentlich nur mit `PDC_PUBLIC_DEVICES=1`; Tests in `server/tests/test_r1.py` bzw. neu `server/tests/test_picpak_pull.py`
- [x] A010 [US3] `host/lib/frontdoor.py`: `location = /geraet/v1/picpak/bild` (nur GET, `pdc_picpak` 6/min, Burst 3) vor der `geraet`-Sperre, Zone nur mit Schalter; Tests `host/tests/test_frontdoor_generator.py`

### Phase A3: Umstellen (US4)

- [x] A011 [US4] `config.py`/`picpak_adapter.deliver`: Modus `pull` (kein Upload); `host/lib/karten.sh`, `host/lib/framepush.sh`: `pocket-frame-push` bei `upload` und `pull` aus; Tests `bash host/tests/test-karten.sh`, `bash host/tests/test-frame-push.sh`
- [x] A012 [US4] `pocket-status`: letzter Abruf je PicPak-Gerät, Warnung nach 3 h ohne Abruf im Tagesfenster

### Phase A4: Doku

- [x] A013 `docs/karten-dsl.md` 1.8 (Auslegung `time`, Auffrischung beim Abruf), `docs/anleitung-karten.md` (Abruf-Schlüssel, Umstellen, Rückweg), Hinweis in `specs/020-bilderrahmen-upload/contracts/frame-push.md`, `CLAUDE.md` (Abschnitte Kartenverteiler, Bilderrahmen)
- [x] A014 arc42 5, 6 (PlantUML-Sequenz „Rahmen meldet sich“), 7, 8, 9 (ADR 73: Karte bei Abruf, Pull statt Push), 11 (Risiko: Feeder hängt an unserem Timeout; Schlüssel im Feeder), 13; Devlog des Tages; `PLANTUML_JAR=… python3 tools/plantuml/pumldoc.py check`

### Phase A5: Nachtrag 2026-12-02 (Karte immer ausliefern, Sperre gegen Live-Daten)

- [x] A015 `livesperre.py` in `server/`, `karten/pocket_karten/`, `eingang/pocket_eingang/` (FR-036); Aufrufe in `server/main.py`, `server/eingang_client.py`, `store.py` und `serve.py` beider Dienste, `core._legacy_rows`, `core._forward_unix`; Tests `test_livesperre.py` je Testordner
- [x] A016 `host/bin/pocket-card`, `host/bin/pocket-inbox`: Abbruch unter pytest (Exit 70); `host/tests/test-pocket-card.sh` setzt die Variable zurück und prüft die Sperre
- [x] A017 `store.py`: Spalte `karten.vorgerollt`; `frische.py`: `roll_day`, `valid_today`, `roll_forward` (FR-030 bis FR-035); `core.py`: `check`, `_requests`, `_ask`, `_karte_for`
- [x] A018 Tests `karten/tests/test_rollover.py` (SC-005), Anpassung `test_frische.py` (gestrige Karte: heute vorgerollt)
- [x] A019 Doku: arc42 6, 8, 11; Devlog 2026-12-02; `CLAUDE.md` (Kartenverteiler)

## Teil B – PikPakFeeder (nur im Repo PikPakFeeder)

- [ ] B001 Eigene Spec `specs/014-externe-quelle/` nach dem Spec Kit des Feeders; Vertrag `contracts/picpak-pull.md` übernehmen (Quelle: pocket-concierge Spec 039)
- [ ] B002 `migrations/007_pull_source.sql`, `src/Db/PullSourceRepository.php`
- [ ] B003 `src/Util/SecretBox.php` (libsodium `secretbox`), `pull_secret` in `src/Config.php` und `config/config.example.php` (Platzhalter); ohne Wert ist die Funktion aus
- [ ] B004 `src/Image/LiveSlot.php` aus `PushEndpoint::storeLive` herauslösen (Push-API verhält sich unverändert, Tests grün)
- [ ] B005 `src/Pull/PullClient.php`: `https` only, keine Weiterleitungen, 2 s/4 s, höchstens 2 MB, `Authorization`, `If-None-Match`, `X-Next-Poll-Eta`, Ergebnisobjekt je Status; Tests gegen Attrappe
- [ ] B006 `src/Device/PullFrameSource.php` als Dekorator vor `ModeFrameSource` (nur Modus `push` mit Quelle), `FrameSource::currentFrame` mit optionaler Weckzeit, `FrameEndpoint` reicht sie durch; 200 → `PushConverter`-Prüfung + `LiveSlot`, sonst letztes Bild; `Retry-After` beachten; Tests (200, 304, 401, 429, Timeout, kaputtes PNG)
- [ ] B007 Admin-UI: Abschnitt „Externe Quelle“ im Rahmen (URL, Schlüssel einmal eingeben, Hinweis letzte 4 Zeichen, entfernen, „Quelle testen“, letzter Status), CSRF wie bestehende Formulare
- [ ] B008 Doku: arc42 3, 5, 6, 8, 9, 11, `docs/betrieb.md`; Log ohne Schlüssel

## Abhängigkeiten

- A015/A016 unabhängig; A017 → A018 → A019.
- A001 → A002 → A003/A004; A006 + A007 → A008 → A009 → A010; A011/A012 nach A008; A013/A014 zuletzt.
- Teil B hängt nur am Vertrag. Umstellen auf `pull` (US4) erst, wenn A und B eingespielt sind und „Quelle testen“ grün ist.
