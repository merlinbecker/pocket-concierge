# POC auf dem lokalen Rechner

Ziel: Ablauf „sprechen → Karte“ lokal ausprobieren, mit der Web-UI oder dem Playdate-Simulator. Betrieb auf dem Server: [`rollen.md`](rollen.md#web-ui-und-pocket-server).

## 1. Server

Voraussetzungen: Python 3.11+, für den echten Agenten Node.js und Claude Code (`claude` eingeloggt).

```bash
cd server
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt          # optional: -r requirements-whisper.txt für faster-whisper
cp .env.example .env   # Token setzen, PDC_ALLOW_LOCAL=1 für den Browser auf localhost
set -a; . ./.env; set +a
uvicorn main:app --host 127.0.0.1 --port 8000
```

Web-UI: `http://localhost:8000` (localhost gilt dem Browser als sicher, das Mikrofon geht). Beim ersten Transkribieren mit faster-whisper lädt es das Modell herunter (`small` ca. 500 MB). Mit `PDC_STT=voxtral` und `MISTRAL_API_KEY` geht das Audio an Mistral.

Tests ohne echte Dienste:

```bash
pip install -r requirements-dev.txt
pytest -q tests
```

## 2. Ohne Playdate testen

```bash
python3 tools/fake_playdate.py --token <TOKEN> --text "Hallo"
python3 tools/fake_playdate.py --token <TOKEN> --wav meine-aufnahme.wav --drop-after 2
python3 tools/fake_playdate.py --token <TOKEN> --choose again
```

`--drop-after` simuliert einen Verbindungsabbruch; der Upload muss danach fortgesetzt werden.

## 3. Echter Agent

Auf dem Server bearbeitet der laufende Concierge die Eingaben (`PDC_AGENT=concierge`, Auftrag per `pocket-inbox`, Antwort per `pocket-card`). Lokal ohne Concierge geht weiterhin der eigene Headless-Agent:

```bash
mkdir -p ~/assistant   # Arbeitsverzeichnis, gern mit eigener CLAUDE.md
PDC_AGENT=claude PDC_AGENT_DIR=~/assistant uvicorn main:app --host 127.0.0.1 --port 8000
```

Der Worker merkt sich die Session-ID und setzt sie mit `--resume` fort. Für eine frische Session den Eintrag `session` in der Tabelle `state` löschen.

Berechtigungen des Agenten über `~/assistant/.claude/settings.json` einschränken.

## 4. Playdate

> Seit Spec 007 nimmt der Server Geräte ohne Tailscale-Identität nur noch von localhost an (`PDC_ALLOW_LOCAL=1`). Ein Playdate im WLAN kann ihn deshalb nicht direkt erreichen; der Zugang für Geräte ohne Tailscale kommt mit dem Device-Gateway (Spec 004). Bis dahin den Playdate-Simulator auf demselben Rechner verwenden.

1. `playdate/source/config.example.lua` nach `config.lua` kopieren, IP des Rechners und Token eintragen.
2. Bauen: `pdc playdate/source build/ClaudeClient.pdx`
3. Im Simulator testen, dann per Sideload auf das Gerät.
4. Beim ersten Start fragt der Playdate, ob die App den Server kontaktieren darf.

Bedienung: A halten = sprechen, A tippen = Auswahl bestätigen, ◀ ▶ = Karten, ▲ ▼ = Auswahl, Kurbel = scrollen.

## 5. Auf Hardware prüfen

- [ ] Liefert `sample:save("….wav")` einen 44-Byte-Header? Sonst Offset in `recorder.lua` anpassen.
- [ ] 8-Bit-WAV unsigned oder signed? Bei verrauschtem Ergebnis `Config.signed = true`.
- [ ] Funktioniert `conn:query("PUT", …)` mit Binärdaten? Sonst Chunks per `POST` und Server-Route ergänzen.
- [ ] Wie lange dauert das Downsampling von 10 s Audio?
- [ ] Zeit vom Loslassen bis zur ersten Karte messen.
