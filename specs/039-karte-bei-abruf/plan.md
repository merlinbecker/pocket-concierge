# Implementation Plan: Karte bei Abruf prüfen

**Branch**: `039-karte-bei-abruf` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md) | **Vertrag**: [contracts/picpak-pull.md](contracts/picpak-pull.md)

## Summary

Zwei Repos, zwei Builder. **pocket-concierge**: eine Prüfung im Kartenverteiler (`Verteiler.check`), die `activate()` ersetzt und bei jeder Gerätemeldung läuft, dazu der Bild-Endpunkt für den Rahmen, Abruf-Schlüssel für PicPak-Geräte, Schalterwert `pull`, Frontdoor-Location. **PikPakFeeder**: externe Quelle je Rahmen und ein `FrameSource`, der beim Kontakt synchron abholt. Beide bauen gegen den Vertrag; keine Seite braucht die andere für ihre Tests.

## Technical Context

pocket-concierge: Python 3.11, FastAPI, SQLite, nginx-Generator; Tests `pytest -q karten/tests server/tests host/tests`, `bash host/tests/test-karten.sh`, `bash host/tests/test-frame-push.sh`. PikPakFeeder: PHP 8.5, MariaDB, Shared Hosting ohne Hintergrundprozesse; Tests PHPUnit (eigene `CLAUDE.md`, eigenes Spec Kit). HTTP-Client im Feeder: `curl`-Erweiterung (beim Hoster prüfen, sonst Streams mit `timeout`).

## Constitution Check (pocket-concierge)

- I Generisch: nur Platzhalter, Schlüssel nur in DBs. ✔
- II Dünner Client: Auffrischung auf dem Server, Clients unverändert. ✔
- III Robust: Prüfung wartet nie auf den Concierge; Fehler → bisherige Karte. ✔
- IV Host idempotent: Generator und `karten.sh`/`framepush.sh` erweitert, kein neuer Dienst. ✔
- V Testbar: feste Uhr, Attrappe `pocket-inbox`, Vertragstests ohne Feeder. ✔
- VI Sparsam: Concierge nur bei fehlendem Inhalt, je Anlass entprellt; kein Timer. ✔
- VII/VIII arc42 5, 6 (Sequenz „Rahmen meldet sich“ als PlantUML), 7, 8, 9 (ADR 73), 11, 13; DSL 1.8. ✔

## Entscheidungen

1. **Eine Prüfung, drei Auslöser.** `Verteiler.check(dev_id, now, eta=None) -> CheckResult` in neuem Modul `karten/pocket_karten/frische.py` (reine Funktionen: `refresh_day(card, now, tz) -> card`, `past_event(row, day, now, tz)`, `due_requests(...)`); `core.py` ruft sie und schreibt Fassung bzw. Anforderung. `activate()` wird zu einem dünnen Aufruf von `check()` (Rückgabe wie bisher: angeforderte Schlüssel), damit `pending_request` und vorhandene Tests weiterlaufen.
2. **Wiederverwendung**: `frame_day`, `refresh_rules` (Syntax um `@HH:MM` erweitert, `config.py`), Tabelle `anforderungen` (Schlüssel `heute-T`, `abend-T`, `heute-T#nachfuellen`; Pause je Anlass statt `REQUEST_PAUSE`), `cards.phase_at`, `cards._phase_now`, `cards.validate_card` für die abgeleitete Fassung, `_new_version(…, derived=True)` und `_distribute` wie beim Abhaken (`mark_item`), `picpak_adapter.choose/view/image/stamped` und `framepush.stamp_text`.
3. **SSE**: `app.stream` merkt sich die Zeit der letzten Prüfung und ruft `check` in der 15-s-Lebenszeichen-Runde höchstens alle 300 s (`run_in_threadpool`).
4. **Bild-Endpunkt** `GET /v1/geraet/picpak/bild` in `app.py` (nur pocket-server als Peer): Schlüssel → Gerät Art `picpak`, `touch(dev, eta)`, `check`, dann `PicpakAdapter.pull(dev, now, eta, if_none_match)` → `(status, etag, png, view)`. Speicher je Gerät für 30 s. pocket-server: Route `/geraet/v1/picpak/bild` in `main.py`, `Authorization: Bearer` → `X-PKK-Schluessel`, Weitergabe von `If-None-Match` und `X-Next-Poll-Eta`, Antwort binär durchreichen; Pfad in `PUBLIC_DEVICE_PATHS` (nur mit `PDC_PUBLIC_DEVICES=1`).
5. **Abschluss-Regel** in `picpak_adapter.view_for_pull(prof, now, eta)`: `abend`, wenn `now ≥ letzte Profilzeit` oder (`eta ≥ nächster Tageswechsel` und `_phase_now(now) == "abend"`), sonst `fp.slot_view` der Abrufzeit.
6. **Abruf-Schlüssel**: `core.issue_pull_key(actor, dev)` nur für `picpak`, setzt `schluessel_hash`; Audit `abruf-schluessel`. Web-API `POST /karten/api/geraete/{dev}/abrufschluessel` (CSRF, Eigentümer, in `RAISING`), Knopf in der Geräteansicht. `device_of` in `app.py` lehnt PicPak-Schlüssel für Inbox, Events, Interaktion ab (403).
7. **Schalter `pull`**: `config.py` akzeptiert `pull`; `deliver()` lädt nur bei `upload`. Host: `karten.sh`/`framepush.sh` schalten `pocket-frame-push` bei `upload` **und** `pull` aus; `pocket-status` zeigt den letzten Abruf je PicPak-Gerät und warnt nach 3 h ohne Abruf (nur zwischen erster und letzter Profilzeit).
8. **Frontdoor**: im öffentlichen Block bei `devices_public` `location = /geraet/v1/picpak/bild` mit `limit_except GET { deny all; }`, `limit_req zone=pdc_picpak burst=3 nodelay`, `client_max_body_size 1k`, vor der Regex-Sperre für `geraet`; neue `limit_req_zone … zone=pdc_picpak:1m rate=6r/m`.
9. **Feeder** (eigener Builder, eigene Spec `014-externe-quelle` nach dessen Spec Kit, verweist auf diesen Vertrag): Migration `007_pull_source.sql` (Tabelle `frame_pull_sources`: `frame_id` PK, `url`, `key_cipher`, `key_hint`, `upstream_etag`, `last_fetch_at`, `last_status`, `retry_after`, `created_at`); `PullFrameSource` als Dekorator vor `ModeFrameSource`: Modus `push` mit Quelle → abholen, Ergebnis über einen aus `PushEndpoint::storeLive` herausgelösten `LiveSlot`-Dienst schreiben (dieselbe `PushConverter`-Prüfung, `dither=none`), dann Live-Bild liefern. `FrameSource::currentFrame` bekommt die nächste Weckzeit als optionalen dritten Parameter (`FrameEndpoint` hat sie schon). Schlüssel mit `sodium_crypto_secretbox`, Schlüssel dafür `pull_secret` in `config.php` (fehlt er, ist die Funktion aus). Admin-UI: Abschnitt „Externe Quelle“ im Rahmen-Formular, Knopf „Quelle testen“.

## Verworfen

- **Timer oder Prüfung im Hintergrund**: widerspricht der Vorgabe des Nutzers.
- **Feeder holt asynchron vor** (Cron): Shared Hosting ohne Hintergrundprozesse; ein Cron-Aufruf von außen wäre wieder zeitgesteuert.
- **Wir pushen bei jeder Meldung** (Feeder meldet per Webhook): zwei Richtungen, Broker-Zugang bleibt nötig, Bild käme erst beim nächsten Kontakt an.
- **Rendern je Gerät statt abgeleiteter Fassung**: doppelte Logik je Profil, Vorschau und Verlauf zeigen etwas anderes als das Gerät.
- **Neues DSL-Feld `end`**: `HH:MM-HH:MM` reicht.
- **Broker für den Pull**: siehe spec.md Annahme 9.

## Betroffene Dateien

### pocket-concierge

- `karten/pocket_karten/frische.py` (neu), `core.py` (`check`, `activate`, `issue_pull_key`, Anforderungen je Anlass), `config.py` (`PKK_AUFFRISCHEN` mit `@HH:MM`, `PKK_TERMIN_DAUER_MIN`, Modus `pull`), `app.py` (Inbox/Events → `check`, SSE alle 300 s, `/v1/geraet/picpak/bild`, Abruf-Schlüssel, PicPak-Schlüssel nur für Bild), `picpak_adapter.py` (`pull`, `view_for_pull`, `deliver` nur bei `upload`), `static/` (Knopf Abruf-Schlüssel, Anzeige letzter Abruf)
- `server/main.py` (Route, öffentlicher Pfad), `server/cards.py` (`past_event` falls dort besser aufgehoben; sonst unverändert)
- `host/lib/frontdoor.py`, `host/lib/karten.sh`, `host/lib/framepush.sh`, Status in `host/bin/pocket-status` bzw. `karten/pocket_karten/cli.py`
- Tests: `karten/tests/test_frische.py` (neu), `karten/tests/test_picpak_pull.py` (neu), `server/tests/test_karten_weiche.py`, `server/tests/test_r1.py`, `host/tests/test_frontdoor_generator.py`, `host/tests/test-karten.sh`, `host/tests/test-frame-push.sh`
- Doku: `docs/karten-dsl.md` (1.8: Auslegung `time`, Auffrischung), `docs/anleitung-karten.md` (Umstellen auf Pull), `specs/020-bilderrahmen-upload/contracts/frame-push.md` (Hinweis auf Pull), `CLAUDE.md`, arc42 5, 6, 7, 8, 9 (ADR 73), 11, 13, Devlog

### PikPakFeeder (nur dort gebaut)

- `specs/014-externe-quelle/` (eigene Spec, Vertrag von hier übernehmen)
- `migrations/007_pull_source.sql`, `src/Db/PullSourceRepository.php`, `src/Device/PullFrameSource.php`, `src/Device/FrameSource.php` (+ Weckzeit), `src/Device/FrameEndpoint.php`, `src/Device/ModeFrameSource.php`, `src/Push/PushEndpoint.php` (→ `LiveSlot`), `src/Image/LiveSlot.php` (neu), `src/Pull/PullClient.php` (neu, curl), `src/Util/SecretBox.php` (neu), `src/Config.php`, `config/config.example.php` (`pull_secret`), `src/App.php`, `src/Admin/FrameController.php`, `templates/frames/…`
- Tests: `tests/…PullFrameSourceTest`, `PullClientTest` (lokaler Test-Server bzw. Attrappe), `FrameEndpointTest`
- Doku: arc42 3, 5, 6, 8, 9, 11; `docs/betrieb.md`; Vertrag Geräte-API unverändert

## Nachtrag 2026-12-02: Rollover und Sperre gegen Live-Daten

- **Rollover in `frische.py`** (`roll_day` rein, `valid_today` und `roll_forward` über den Verteiler), damit `core.py` nur wenige Zeilen ändert: `check` ruft `roll_forward` vor `refresh_today`, `_requests` prüft für `heute` die Gültigkeit statt der bloßen Existenz, `_ask` schickt Aufträge zur Tageskarte immer an den Concierge, `_karte_for` leert `vorgerollt`. Grund: Spec 042 ändert parallel `core.py`, `app.py` und den PicPak-Adapter; kleine, abgegrenzte Eingriffe lassen sich sauber zusammenführen.
- **Schema**: `karten.vorgerollt TEXT DEFAULT ''`, additiv in `store.py`.
- **Sperre**: `livesperre.py` gleich in `server/`, `karten/pocket_karten/`, `eingang/pocket_eingang/` (die Pakete laufen getrennt, ein Test prüft die Gleichheit). Aufrufe: pocket-server beim Laden (`PDC_DATA`, `PDC_KARTEN_SOCKET`) und vor jeder Verbindung zum Kartenverteiler bzw. zur Eingangs-Queue; Kartenverteiler und Eingangs-Queue im Store, beim Binden der Sockets, beim Lesen der Bestands-DB und am Antwort-Socket. Host: `pocket-card`, `pocket-inbox` (Exit 70).
- **Verworfen**: Markierung im Kartenkörper (ginge an alle Geräte und an den Vergleich in `_accept`); fremde `heute-T` beim Einliefern ablehnen (ändert den Vertrag von `pocket-card` für alle Rollen, eigener Schritt); Sperre über `$HOME` (die Fixtures biegen HOME um, darum die Passwortdatenbank).
- **arc42**: 6 (Ablauf 3), 8 (Karte bei Abruf, Tests ohne Live-Daten), 11 (Risiko: Testlauf schreibt in Live-Daten, behoben).
