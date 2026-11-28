# Research: Web-UI als erster Geräte-POC

## 1. Wer bearbeitet die Eingaben: eigenes `claude -p` oder der laufende Concierge?

- **Entscheidung**: Der laufende Concierge. Neuer Modus `PDC_AGENT=concierge`: Der Server legt jede Eingabe per `pocket-inbox --to concierge --from web` in dessen Inbox und wartet. Der Concierge antwortet mit `pocket-card`. Der Modus `claude` bleibt als Alternative, ist aber nicht Standard.
- **Begründung** (Entscheidung der koordinierenden Bau-Rolle):
  - Ein Gesprächspartner (ADR 15): Der Concierge kennt Gedächtnis, To-dos und Lagebild (`todos.md`, `lagebild.md`). Ein zweiter, headless gestarteter Agent hätte eigenen Kontext und würde dieselben Dateien parallel bearbeiten.
  - Quota (Verfassung VI): Der Watcher weckt den Concierge nur bei neuen Aufträgen und respektiert die Quota-Pause. Ein eigenes `claude -p` je Eingabe würde daran vorbei Quota verbrauchen und bei leerer Quota mit Fehlern enden.
  - Keine zweite Anmeldung: `claude -p` im Server-Dienst bräuchte eine eigene Sitzung bzw. Session-ID und liefe außerhalb der beobachteten tmux-Sitzungen.
  - Inbox-Protokoll bleibt das einzige Protokoll zwischen Komponenten (`docs/rollen.md`), bis die Eingangs-Queue (Spec 002) es ersetzt.
- **Preis**: Antwortzeit hängt am Watcher (ca. 20 s Sammeln plus Bearbeitung). Für den POC akzeptiert; die Statuskarte zeigt, dass der Auftrag angekommen ist.
- **Verworfen**: `claude -p` mit `--resume` (bestehender Code, s. o.); `tmux send-keys` direkt aus dem Server (umgeht Watcher, Quota-Pause und Inbox-Protokoll).

## 2. Wie kommen die Karten vom Concierge zurück?

- **Entscheidung**: Hilfsprogramm `host/bin/pocket-card`, das per `curl` an `POST /internal/cards?job=<id>` sendet. Eigenes Karten-Token `PDC_CARD_TOKEN`, das `setup-host.sh` einmal zufällig in `/etc/pocket-concierge/card.env` erzeugt (root:Pocket-Gruppe, 0640). `pocket-card` liest es aus der Umgebung oder dieser Datei; der Server bekommt es über `EnvironmentFile=`.
- **Begründung**: Der Concierge läuft in einer tmux-Sitzung ohne die Umgebung des Servers. Eine Datei mit nur Token und URL gibt ihm genau das Nötige; `server.env` mit dem Mistral-Key bleibt root vorbehalten. Der Body geht unverändert durch (JSON oder Text), damit `pocket-card` kein JSON in Bash bauen muss; der Server entscheidet, ob es Karten oder Text sind. Der Token geht über eine temporäre Header-Datei (`curl -H @datei`), damit er nicht in der Prozessliste steht.
- **Verworfen**: Spool-Verzeichnis, das der Server beobachtet (zweites Protokoll, schwer zu quittieren); Antwort per `pocket-inbox --to web` (es gibt keine Rolle `web`, und der Server müsste Dateien parsen).

## 3. Upload der Browser-Aufnahme: Chunk-Upload oder neuer Endpunkt?

- **Entscheidung**: Bestehender Chunk-Upload (`PUT /rec/{id}/chunk/{n}`, `POST /rec/{id}/done`) mit neuem Format `"format": "s16le"` in den Metadaten. Der Browser nimmt per `MediaRecorder` auf, dekodiert beim Loslassen mit `AudioContext.decodeAudioData`, rechnet auf 16 kHz mono 16 Bit herunter und lädt 32-KB-Stücke hoch.
- **Begründung**:
  - Ein Ingest-Weg für alle Geräte (Verfassung III, ADR 2): idempotent, fortsetzbar, dieselben Zustände.
  - Die Mistral-Doku nennt keine Liste unterstützter Formate und empfiehlt bei Problemen WAV. `MediaRecorder` liefert je nach Browser WebM/Opus oder MP4/AAC. Ohne `ffmpeg` auf dem Server ist PCM aus dem Browser der einfachste sichere Weg; faster-whisper und whisper.cpp nehmen dieselbe WAV.
  - 16 kHz × 2 Byte = 32 KB/s; 60 s ≈ 1,9 MB in 60 Stücken, unter `CHUNK_MAX` (64 KB) je Stück.
- **Verworfen**: Neuer Endpunkt `POST /audio` mit ganzer Datei (nicht fortsetzbar); WebM durchreichen (Format bei Mistral nicht zugesichert, für Whisper wäre `ffmpeg` nötig); Aufnahme per `AudioWorklet` (mehr Code, kein Vorteil für einen POC).

## 4. Karten-Endpunkt nur von localhost

- **Entscheidung**: `POST /internal/cards` nimmt nur Anfragen an, deren Client 127.0.0.1 oder ::1 ist, die keine Weiterleitungs-Kopfzeilen tragen (`X-Forwarded-For`, `Forwarded`, `Tailscale-User-Login`, `Tailscale-User-Name`) und den richtigen `X-Card-Token` haben. Ohne gesetztes `PDC_CARD_TOKEN` antwortet er immer 403.
- **Begründung**: `tailscale serve` gibt Anfragen aus dem Tailnet von 127.0.0.1 an den Server weiter. Laut Tailscale-Doku setzt es dabei `Tailscale-User-Login` und `Tailscale-User-Name` (nicht bei getaggten Geräten). Die Prüfung der Absenderadresse allein schützt also nicht; maßgeblich ist das Token, die Kopfzeilen sind eine zweite Hürde.
- **Verworfen**: zweiter uvicorn-Listener nur für den Karten-Endpunkt (zweiter Prozess oder Port, mehr Betrieb für wenig Gewinn).

## 5. Push: SSE, WebSocket oder Polling?

- **Entscheidung**: Server-Sent Events unter `GET /events?since=<seq>`; der Browser liest sie mit `fetch` und einem Stream-Reader (nicht mit `EventSource`), damit das Token im Header `X-Token` bleibt. Jedes Ereignis trägt `id: <seq>`; nach einem Abbruch verbindet die UI neu ab der letzten `seq`. Scheitert der Strom dreimal hintereinander, fragt sie alle 3 s `/inbox?since=` ab und versucht den Strom alle 60 s erneut.
- **Begründung**: SSE ist eine Richtung, reines HTTP, ohne Zusatzpaket in FastAPI (`StreamingResponse`) und geht durch `tailscale serve`. Der since-Cursor existiert schon und macht Fortsetzen trivial. WebSocket bräuchte ein Zusatzpaket für uvicorn und ein eigenes Protokoll; Rückkanal gibt es schon über HTTP. `EventSource` kann keine Header setzen, das Token stünde sonst in der URL und im Zugriffsprotokoll.
- **Umsetzung**: Der Strom fragt die Datenbank alle 0,5 s ab (eine indizierte Abfrage, ein Nutzer) und schickt alle 15 s einen Kommentar als Lebenszeichen. Vorgriff auf Spec 004 ohne Registry.

## 6. Voxtral: Endpunkt, Modell, Format

- **Quelle**: docs.mistral.ai, API-Referenz „Create Transcription“ und „File transcription“ (abgerufen am 2026-11-28).
- **Endpunkt**: `POST https://api.mistral.ai/v1/audio/transcriptions`, Kopfzeile `Authorization: Bearer $MISTRAL_API_KEY`, Multipart-Felder `model` (Pflicht), `file` (Datei), optional `language` (ISO-639-1, z. B. `de`). Antwort JSON mit Pflichtfeld `text` (dazu `model`, `language`, `segments`, `usage`).
- **Modell**: Die aktuellen Beispiele verwenden `voxtral-mini-transcribe-3` (Voxtral 3); die API-Referenz nennt noch `voxtral-mini-latest`. Standard im Server: `voxtral-mini-transcribe-3`, einstellbar über `PDC_VOXTRAL_MODEL`.
- **Hinweis aus der Doku**: `timestamp_granularities` und `language` schließen sich aus; wir senden nur `language`.
- **Fehler**: Zeitüberschreitung 60 s; HTTP-Fehler werden als „Transkription fehlgeschlagen (HTTP <Code>)“ gemeldet, ohne Antworttext, damit nie ein gespiegelter Key oder Inhalt in Karte oder Protokoll landet.
- **Bibliothek**: `httpx` statt SDK von Mistral, weil es klein ist, ohnehin für die Tests des TestClient gebraucht wird und sich mit `MockTransport` ohne Netz testen lässt.

## 7. 1-Bit-Darstellung im Browser

- **Entscheidung**: Canvas 400×240, alles mit Canvas-Primitiven gezeichnet, danach jedes Pixel per Schwellwert auf Schwarz oder Weiß gesetzt. Anzeige per CSS mit ganzzahligem Faktor (2× bzw. 1× auf schmalen Bildschirmen) und `image-rendering: pixelated`. Maße wie `playdate/source/renderer.lua` (Kopf 24, Fuß 20, Rand 8, Zeilen 18–20 px). Icons als 16×16-Bitmaps des Tilesets `std` im Code (8 Tiles, je 16 Zeilen à 16 Bit).
- **Begründung**: Echte 1 Bit ohne Font-Dateien und ohne Bibliothek; Schrift-Antialiasing verschwindet durch den Schwellwert (Spec 006, US 4, Szenario 3).
- **Später**: echte Playdate-Schrift als Bitmap-Font, Referenzbilder für den Beispielkatalog (Spec 006, FR-025).

## 8. Betrieb auf dem Host

- **Python-Umgebung**: `python3 -m venv server/.venv` im Checkout (`/opt/pocket-concierge`, gehört root), Paket `python3-venv` per apt. Neu installiert wird nur, wenn sich die Prüfsumme der Anforderungsdateien ändert (`.venv/.requirements.sha256`). `uv` (beim Benutzer unter `~/.local/bin`) wird für die Einrichtung durch root bewusst nicht verwendet: root soll kein vom Benutzer beschreibbares Programm ausführen. Lokal und in CI ist `uv` der bequeme Weg.
- **faster-whisper**: nur, wenn `server.env` `PDC_STT=faster-whisper` enthält.
- **Unit**: `pocket-server.service`, `User=@USER@`, `WorkingDirectory=@REPO_DIR@/server`, `uvicorn main:app --host 127.0.0.1 --port @SERVER_PORT@`, `EnvironmentFile=` für `server.env` und `card.env`, Daten unter `~/.local/share/pocket-concierge/server`. `pocket-update` startet den Dienst neu, damit neuer Code wirkt (anders als Rollen-Sitzungen kostet das nichts).
- **tailscale serve**: Hat `tailscale status --json` Einträge in `CertDomains`, dann `tailscale serve --bg --yes --https=443 http://127.0.0.1:<port>`. Sonst Warnung mit dem Weg zur Aktivierung (Admin-Konsole → DNS → HTTPS Certificates) und Versuch mit `--http=80`. Alles mit `timeout`, damit ein interaktiver Zustimmungsdialog von Tailscale die Einrichtung nicht anhält; Fehler sind nur Warnungen. Rückfall für das Mikrofon ohne HTTPS: SSH-Portweiterleitung auf `localhost` (der Browser behandelt `http://localhost` als sicheren Kontext).
- **Geräte-Token**: `setup-host.sh` legt `/etc/pocket-concierge/server.env` (root, 0600) einmal mit zufälligem `PDC_TOKEN`, `PDC_AGENT=concierge`, `PDC_STT=none` und auskommentiertem `MISTRAL_API_KEY` an. Danach fasst es die Datei nicht mehr an.

## 9. Tests

- **Entscheidung**: `server/tests/` mit pytest. Jede Testdatei startet den Server mit eigenem `PDC_DATA` in einem temporären Ordner und `PDC_WORKER=0`; der Worker-Schritt wird direkt aufgerufen (`process_next()`), damit Tests ohne Threads und Wartezeiten auskommen. Mistral über `httpx.MockTransport`, `pocket-inbox` als Shell-Attrappe über `PDC_INBOX_CMD`. Der SSE-Strom wird mit `once=1` (ein Durchgang, dann Ende) getestet.
- **Lokal**: `~/.local/bin/uv run --with fastapi --with httpx --with pytest pytest server/tests`; CI: `.github/workflows/server.yml`. JS-Syntax prüft CI mit `node --check`.

## 10. Zugang nur für den Nutzer (Zusatzanforderung)

- **Entscheidung**: Drei Schichten.
  1. **Netzwerk**: uvicorn lauscht nur an 127.0.0.1. Von außen gibt es nur `tailscale serve` (HTTPS, sonst HTTP im Tailnet). `setup-host.sh` richtet nie `tailscale funnel` ein; findet es in `tailscale serve status --json` unter `AllowFunnel` einen aktiven Eintrag für eine Adresse, deren Handler auf den Port des Servers zeigt, hält es `pocket-server` an, richtet keinen Serve-Eintrag ein und warnt deutlich.
  2. **Identität**: Eine Middleware verlangt für UI und alle Geräte-Endpunkte `Tailscale-User-Login` aus der Allowlist `PDC_ALLOWED_LOGINS` (kommagetrennt, Vergleich ohne Groß-/Kleinschreibung). Fehlender Header, fremder Login oder leere Allowlist ergeben 403. Leere Allowlist protokolliert der Server beim Start als Warnung und meldet sie in `/health` (`"access": "closed"`), was `pocket-status` anzeigt.
  3. **Geräte-Token**: `X-Token` wie bisher, zusätzlich.
- **Warum die Header vertrauenswürdig sind** (Tailscale-Doku „Tailscale Serve“, Abschnitt Identity headers, abgerufen 2026-11-28): Serve füllt `Tailscale-User-Login` mit dem Login der anfragenden Person und **entfernt gleichnamige Kopfzeilen eingehender Anfragen**, damit niemand sie fälschen kann. Für Funnel-Verkehr und getaggte Geräte setzt es sie nicht. Die Doku empfiehlt ausdrücklich, das Backend nur an localhost zu binden, weil sonst jeder, der den Dienst direkt erreicht, eigene Werte setzen könnte. Mit der Bindung an 127.0.0.1 erreicht den Server nur `tailscale serve` oder ein Prozess auf dem Host selbst; Letzterer hat ohnehin die Rechte des Pocket-Benutzers.
- **Lokale Ausnahme**: Von 127.0.0.1/::1 ohne Tailscale-Kopfzeilen sind nur `/internal/cards` (mit Karten-Token) und `/health` erreichbar. Für lokale Entwicklung und eine SSH-Weiterleitung gibt es `PDC_ALLOW_LOCAL=1`; auf dem Host ist es nicht gesetzt.
- **Werte mit Nicht-ASCII**: Serve kann Werte nach RFC 2047 kodieren; Logins sind E-Mail-artig (ASCII), deshalb vergleichen wir den Rohwert.
- **Verworfen bzw. später**: OAuth (z. B. GitHub) ist nicht Teil dieses Features. Es wird erst nötig, falls die UI je öffentlich erreichbar wird (Funnel, eigener Reverse Proxy); dann über einen OAuth-Proxy (z. B. oauth2-proxy) vor dem Server, der eine eigene Identitäts-Kopfzeile setzt, die der Server statt `Tailscale-User-Login` prüft.
