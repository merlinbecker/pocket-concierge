# Feature Specification: Transkription über den Rechte-Broker

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt, sobald der Nutzer den Zugang anlegt und `PDC_VOXTRAL_ZUGANG` setzt.

**Feature Branch**: `029-transkription-broker`

**Created**: 2026-12-01

**Status**: Gebaut (2026-12-01), wirkt erst, wenn der Nutzer den Zugang anlegt und `PDC_VOXTRAL_ZUGANG` setzt

**Input**: Auftrag des Nutzers (über den Concierge, 01.12.): Der Mistral-API-Key für Voxtral soll nicht mehr als `MISTRAL_API_KEY` in der Umgebung von pocket-server stehen, sondern im Rechte-Broker (Spec 005) als HTTP-Zugang für `api.mistral.ai` liegen. Der transkribierende Dienst bekommt das Recht per Freigabe; der Key ist nie im Klartext bei Agenten oder in Umgebung und Dateien des Dienstes. Der Nutzer trägt den Key auf `/broker/` ein.

## Überblick

Heute liest `server/stt.py` (Provider `voxtral`) den Key aus `MISTRAL_API_KEY` in `/etc/pocket-concierge/server.env` und schickt das Audio selbst an Mistral. Neu: Mit `PDC_VOXTRAL_ZUGANG=<name>` schickt pocket-server den fertigen Multipart-Request per `pocket-secret http <name> POST /v1/audio/transcriptions` an den Broker. Der Broker erkennt pocket-server an der cgroup als `dienst:pocket-server`, prüft Freigabe und Ziel-Bindung, setzt `Authorization: Bearer <key>` ein und gibt die bereinigte JSON-Antwort zurück. Ohne die Variable bleibt alles wie bisher.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Key nur im Broker (OpenBao), nie in Umgebung, Dateien, Logs oder Karten des Dienstes.
- Recht per Freigabe für die Identität des transkribierenden Dienstes; Fehlerwege wie `pocket-frame-push` (Spec 020).
- Eintragen auf `/broker/`, möglichst nur Key einfügen und Freigabe bestätigen.
- Audio geht nur an Mistral, wenn die Instanz es ausdrücklich konfiguriert (Verfassung, Prinzip VI).
- Ohne Zutun des Nutzers ändert sich nichts.

### Annahmen dieser Spec

- **Wo transkribiert wird:** nur in pocket-server (`stt.transcribe` in `finish_recording` für den Weg `inbox` und in `transcribe_for_queue` für `queue`). `pocket-eingang` bekommt fertigen Text (`transcript`), transkribiert selbst nicht. Identität daher `dienst:pocket-server`; keine neue Unit.
- **Provider:** Der Provider bleibt `voxtral` (er ist das Opt-in „Audio an Mistral“); der Weg hängt an `PDC_VOXTRAL_ZUGANG`. Ein eigener Provider `voxtral-broker` hätte dieselben Einstellungen (Modell, URL, Sprache) doppelt und ein zweites Opt-in-Wort gebraucht. Gesetzt: Broker-Weg, `MISTRAL_API_KEY` wird ignoriert (Warnung im Journal). Leer: alter Weg (veraltet, bleibt für Bestandsinstanzen).
- **Name des Zugangs:** frei, Vorschlag und Vorlage `mistral`.
- **Bindung:** Basis `https://api.mistral.ai`, Methode `POST`, Pfad `/v1/audio/transcriptions`, Kopfzeile `Authorization: Bearer {secret}`. Den Pfad nimmt pocket-server aus `PDC_VOXTRAL_URL` (nur der Pfadteil), Host und Schema kommen aus dem Zugang.
- **Multipart:** pocket-server baut den Body selbst (Felder `model`, `language`, `file` wie bisher) und schickt ihn mit `Content-Type: multipart/form-data; boundary=…` als Kopfzeile. Der Broker reicht Body und Kopfzeile unverändert durch (nicht verboten, nur `Authorization`, `Host`, `Cookie` u. Ä. sind es). Grenzen des Brokers: 20 MB Body (bei 16 kHz Mono etwa 10 Minuten), 60 s Zeitlimit, 5 MB Antwort, 60 Aufrufe je Minute und Freigabe. Größere Aufnahmen scheitern vor dem Aufruf mit einer Karte.
- **Fehlerwege:** HTTP-Fehler von Mistral → Karte „Transkription fehlgeschlagen (HTTP n)“; versiegelt (75) → Karte und einmal Hinweis an den Concierge; Rate-Limit (75 `rate_limited`) → Karte „zu viele Anfragen“; keine Freigabe (77 `no_grant`) → einmal `pocket-secret request <name> --dauer unbefristet`, einmal Hinweis an den Concierge, Karte „Freigabe fehlt“; andere 77 → Karte und Hinweis; Broker nicht erreichbar (69) → Karte. Anfrage und Hinweise merkt sich pocket-server in `PDC_DATA/stt-broker.json` (nur Name, Merker, nie Werte) und vergisst sie beim nächsten Erfolg. Auf Karten stehen nur eigene Texte und Statuscodes, nie der Key und nie Antworttext von Mistral oder Meldungen des Brokers.
- **Wiederholen:** Im Modus `queue` gelten Fehler außer „nicht eingerichtet“ als vorübergehend (Wiederaufnahme nach 2 Minuten, höchstens `max_attempts`); im Modus `inbox` sendet der Nutzer erneut (Knopf „Nochmal“). Kein eigener Backoff.
- **Seite `/broker/`:** Vorlage „Mistral (Voxtral-Transkription für pocket-server)“ im Formular für HTTP-Zugänge füllt Name, Basis-URL, Methode, Pfad und Kopfzeile; Häkchen „gleich freigeben für `dienst:pocket-server` (bis Widerruf)“ legt nach dem Speichern die Freigabe an. Der Wert bleibt ein Passwortfeld und wandert nie in den Formularentwurf (Spec 018, Nachtrag).
- **Host:** Neue Instanzen bekommen in `server.env` den Hinweis `#PDC_VOXTRAL_ZUGANG=mistral` statt `#MISTRAL_API_KEY=`. `setup-host.sh` meldet nur, wenn noch ein `MISTRAL_API_KEY` in `server.env` steht. `server.env` wird nie umgeschrieben.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Key nur im Broker (Priority: P1)

1. **Given** Zugang `mistral` mit Freigabe für `dienst:pocket-server` und `PDC_STT=voxtral`, `PDC_VOXTRAL_ZUGANG=mistral`, **When** der Nutzer spricht, **Then** kommt die Karte „Verstanden“ mit dem Text, und weder Umgebung noch Dateien noch Journal von pocket-server enthalten den Key.
2. **Given** dieselbe Einrichtung, **Then** kommt bei Mistral ein gültiger Multipart-Request an (Felder `model`, `language`, `file`, WAV unverändert).

### User Story 2 – Freigabe fehlt oder Tresor versiegelt (Priority: P1)

1. **Given** keine Freigabe, **When** die erste Aufnahme kommt, **Then** stellt pocket-server einmal eine Anfrage, der Concierge bekommt einmal einen Hinweis, die Karte sagt „Freigabe fehlt“. Weitere Aufnahmen stellen keine neue Anfrage.
2. **Given** versiegelter Tresor, **Then** Karte „wartet: Rechte-Broker versiegelt“ und ein Hinweis an den Concierge.

### User Story 3 – Eintragen auf /broker/ (Priority: P2)

1. **Given** die Seite `/broker/`, **When** der Nutzer die Vorlage „Mistral“ wählt, den Key einfügt und speichert, **Then** gibt es den Zugang mit der Bindung oben und eine Freigabe für `dienst:pocket-server` bis Widerruf.

### Edge Cases

- `PDC_VOXTRAL_ZUGANG` ungültig → „nicht eingerichtet“.
- `MISTRAL_API_KEY` und Zugang gesetzt → Zugang gilt, Warnung im Journal.
- Antwort kein JSON → „unlesbare Antwort“.
- Aufnahme über 20 MB → Karte „zu lang“, kein Aufruf.

## Requirements *(mandatory)*

- **FR-001**: Mit `PDC_VOXTRAL_ZUGANG` transkribiert `voxtral` über `pocket-secret http`; ohne sie unverändert.
- **FR-002**: Multipart-Body und `Content-Type` mit boundary gehen unverändert durch den Broker; Antwort-JSON (`text`) zurück.
- **FR-003**: Fehlerwege wie oben, je Zugang höchstens eine Anfrage und ein Hinweis je Fehlerart bis zum nächsten Erfolg.
- **FR-004**: Karten ohne Key, ohne Antworttext fremder Dienste und ohne Meldungen des Brokers.
- **FR-005**: Vorlage „Mistral“ auf `/broker/` mit optionaler Freigabe für `dienst:pocket-server`; Wert nie im Entwurf.
- **FR-006**: `/health` zeigt `stt_route` (`broker:<name>`, `umgebung`, `kein-key` oder leer), nie den Key.
- **FR-007**: Host ändert nichts an bestehenden Instanzen; nur Hinweise.

## Success Criteria

- **SC-001**: `pytest server/tests` (neu `test_stt_broker.py`), `pytest broker/tests` (neu: Ende-zu-Ende `stt.py → pocket-secret → role.sock → Broker → Attrappe`, Vorlage), `bash host/tests/test-broker.sh`, shellcheck grün.
- **SC-002**: Anleitung `docs/anleitung-transkription.md`; arc42 5, 6, 7, 8, 9 (ADR 67), 11 nachgezogen.

## Betroffene arc42-Kapitel

5 (Transkription), 6 (Ablauf 14), 7 (Schalter), 8 (Broker-Identitäten, Geheimnisse), 9 (ADR 67), 11 (Risiken).
