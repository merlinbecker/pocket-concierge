# Anleitung: Transkription mit Voxtral über den Rechte-Broker

Pocket Concierge versteht Sprachaufnahmen mit einem austauschbaren Provider ([Spec 029](../specs/029-transkription-broker/spec.md)). Mit **Voxtral** von Mistral geht die Aufnahme an Mistral, und dafür braucht es einen API-Key. Dieser Key liegt nur im **Rechte-Broker** ([Anleitung](anleitung-broker.md)): pocket-server schickt die Aufnahme an den Broker, der Broker setzt den Key ein und gibt nur den erkannten Text zurück. Weder pocket-server noch eine Rolle sieht den Key. Dauer: etwa 10 Minuten.

Audio geht nur an Mistral, wenn du `PDC_STT=voxtral` setzt. Ohne diesen Schritt bleibt alles, wie es ist.

| Platzhalter | Bedeutung |
| --- | --- |
| `<maschine>.<tailnet>` | Name des Servers in Tailscale |

## Was du brauchst

- Den eingerichteten und entsperrten Rechte-Broker (Seite `https://<maschine>.<tailnet>.ts.net/broker/`).
- Ein Konto bei Mistral (La Plateforme) mit Zahlungsweg bzw. Guthaben für die API.
- Pocket Concierge mit Spec 029 eingespielt (`sudo pocket-update`).

## 1. Key bei Mistral holen

1. Bei Mistral anmelden, in der Konsole von **La Plateforme** den Bereich **API Keys** öffnen.
2. **Neuen Key erstellen**, Name z. B. „pocket-concierge-transkription“, Ablauf nach Wunsch.
3. Den Key kopieren. Er wird nur einmal angezeigt. Nicht speichern, nicht in Chat oder Inbox einfügen: Er kommt gleich direkt in den Broker.

## 2. Auf /broker/ eintragen und freigeben

1. `/broker/` öffnen → Menü **Geheimnisse und Freigaben** → **HTTP-Zugang anlegen oder ersetzen** aufklappen.
2. **Vorlage**: „Mistral (Voxtral-Transkription für pocket-server)“. Die Felder füllen sich:

| Feld | Eintrag |
| --- | --- |
| Name | `mistral` |
| Basis-URL | `https://api.mistral.ai` |
| Methoden | `POST` |
| Pfadmuster | `/v1/audio/transcriptions` |
| Kopfzeile | `Authorization: Bearer {secret}` |

3. Bei **Wert** den Key einfügen.
4. Häkchen **gleich freigeben für `dienst:pocket-server` (bis Widerruf)** stehen lassen.
5. **Speichern**. Unter **Aktive Freigaben** steht jetzt `dienst:pocket-server` · `mistral` · benutzen.

Ohne Häkchen geht es auch: Bei der ersten Aufnahme stellt pocket-server selbst **eine** Anfrage, und der Concierge bekommt einen Hinweis. Du gibst sie unter **Offene Anfragen** frei (Dauer **bis Widerruf**).

Die Freigabe gilt nur für diesen einen Pfad bei Mistral. Selbst wenn jemand pocket-server übernähme, könnte er mit dem Key nichts anderes tun als transkribieren.

## 3. Provider einschalten

```bash
sudoedit /etc/pocket-concierge/server.env
```

```bash
PDC_STT=voxtral
PDC_VOXTRAL_ZUGANG=mistral
# optional: PDC_LANG=de, PDC_VOXTRAL_MODEL=voxtral-mini-transcribe-3
```

Steht noch eine Zeile `MISTRAL_API_KEY=…` darin, **löschen**. Sie wird ab jetzt ignoriert, aber der Key lag dann im Klartext auf dem Server: Erstelle bei Mistral einen neuen Key, trage ihn auf `/broker/` ein (gleiches Formular, „vorhandenes ersetzen“) und lösche den alten bei Mistral.

```bash
sudo systemctl restart pocket-server
```

(`sudo pocket-update` startet pocket-server ebenfalls neu.)

## 4. Probe

1. Zustand ohne Key:

```bash
curl -s http://127.0.0.1:8000/health | python3 -m json.tool | grep stt
```

Erwartet: `"stt": "voxtral"` und `"stt_route": "broker:mistral"` (anderer Port, falls `POCKET_CONCIERGE_SERVER_PORT` gesetzt ist).

2. In der Web-UI (`/concierge/`) kurz sprechen. Erwartet: Karte **Verstanden** mit dem Text.
3. Auf `/broker/` unter **Protokoll**: `dienst:pocket-server` · `nutzung` · `mistral` · `HTTP 200`.

## Aufnahmen im Format Opus (Playdate ab 0.7)

Der Playdate schickt seine Aufnahmen ab Version 0.7 als Opus (16 kHz, Container PDOP, [Spec 049](../specs/049-playdate-opus/spec.md)). pocket-server wandelt sie vor der Transkription in ein WAV (16 Bit, 16 kHz, mono) um; jeder Provider bekommt also wie bisher ein WAV. Dafür braucht der Server die Bibliothek `libopus0`. `sudo pocket-update` installiert sie (`host/setup-host.sh`); `GET /health` zeigt `"opus": true`. Fehlt sie, lehnt pocket-server das `done` einer Opus-Aufnahme mit HTTP 415 ab und schreibt „Opus, aber libopus nicht gefunden“ ins Journal; der Playdate behält die Aufnahme und versucht es später wieder. Für die Entwicklung kann `PDC_LIBOPUS=/pfad/libopus.so.0` den Pfad vorgeben.

## Wenn es nicht klappt

| Karte | Ursache | Was tun |
| --- | --- | --- |
| „Freigabe für den Zugang fehlt“ | keine Freigabe für `dienst:pocket-server` | auf `/broker/` freigeben (Anfrage liegt schon da), dann neu sprechen |
| „wartet: Rechte-Broker versiegelt“ | Tresor nach einem Neustart zu | auf `/broker/` entsperren, neu sprechen |
| „Zugang nicht erlaubt (…)“ | Sperre aktiv, Name falsch oder Pfad/Methode passen nicht | Sperre aufheben; Name in `PDC_VOXTRAL_ZUGANG` und Bindung prüfen |
| „Transkription fehlgeschlagen (HTTP 401)“ | Key falsch, abgelaufen oder widerrufen | neuen Key eintragen („vorhandenes ersetzen“) |
| „HTTP 429“ bzw. „zu viele Anfragen“ | Limit bei Mistral bzw. im Broker | kurz warten |
| „Rechte-Broker nicht erreichbar“ | `pocket-broker` läuft nicht | `systemctl status pocket-broker` |
| „zu lang“ | Aufnahme über etwa 10 Minuten | kürzer sprechen |
| Playdate sendet nicht, Journal „Opus, aber libopus nicht gefunden“ | Paket `libopus0` fehlt | `sudo pocket-update` (bzw. `apt install libopus0`), Server neu starten |
| „Aufnahme nicht lesbar“ | Opus-Datei kaputt | Journal prüfen; Aufnahme neu sprechen |

Im Journal (`journalctl -u pocket-server`) stehen Zugang, Fehlerart und Exit-Code, nie der Key. Bei versiegeltem Tresor und fehlender Freigabe bekommt der Concierge je **einen** Hinweis, bis die nächste Transkription klappt.

## Zurück oder aus

- Ausschalten: `PDC_STT=none` (oder einen lokalen Provider) und `sudo systemctl restart pocket-server`. Ab dann geht kein Audio mehr an Mistral.
- Sofort stoppen ohne Server-Zugang: Freigabe auf `/broker/` entziehen oder **Alles sperren**.
- Der alte Weg (`MISTRAL_API_KEY` in `server.env`, ohne `PDC_VOXTRAL_ZUGANG`) funktioniert noch, ist aber veraltet.
