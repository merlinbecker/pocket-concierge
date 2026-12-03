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
# oder mit öffentlichem Eingang wie hinter Funnel: PDC_PORT=8000 PDC_PUBLIC_PORT=8001 python serve.py
```

Web-UI: `http://localhost:8000/concierge/` (localhost gilt dem Browser als sicher, das Mikrofon und das Secure-Cookie gehen). Ein Web-Passwort gibt es nicht mehr. Lokal ohne Sitzung leitet sie auf `/login`; eine Sitzung gibt der Notzugang: `python webauth.py emergency --db data/pdc.db` und `http://localhost:8000/auth/emergency?t=<wert>` öffnen. Danach zeigt `/` die Liste der Seiten. Auf `localhost:8001` verhält sie sich wie über Funnel: nur Web-UI mit GitHub-Anmeldung, alles andere 404 (ohne GitHub-Werte ist der Eingang ganz zu). Beim ersten Transkribieren mit faster-whisper lädt es das Modell herunter (`small` ca. 500 MB). Mit `PDC_STT=voxtral` und `MISTRAL_API_KEY` geht das Audio an Mistral (lokal zum Ausprobieren; auf dem Host liegt der Key im Rechte-Broker, `PDC_VOXTRAL_ZUGANG`, [anleitung-transkription.md](anleitung-transkription.md)).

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

Erinnerungen (Spec 009) lokal ausprobieren: `PDC_REMIND_CMD=$PWD/../host/bin/pocket-remind` setzen. Eine Karte mit den Werten `remind:<id>:<n>:<aktion>` (siehe `docs/karten-dsl.md`) wirkt dann ohne Agent; `bash host/tests/test-remind.sh` prüft den Timer mit Attrappen.

## 4. Playdate

> Seit Spec 007 nimmt der Server Geräte ohne Tailscale-Identität nur noch von localhost an (`PDC_ALLOW_LOCAL=1`). Ein Playdate im WLAN kann ihn deshalb nicht direkt erreichen; der Zugang für Geräte ohne Tailscale kommt mit dem Device-Gateway (Spec 004). Bis dahin den Playdate-Simulator auf demselben Rechner verwenden.

Für das echte Gerät baut die CI die App, gekoppelt wird am Gerät ([Anleitung Karten, Abschnitt 6](anleitung-karten.md#6-playdate-installieren-und-koppeln-spec-037)). Für den Simulator:

1. `playdate/config.example.lua` nach `playdate/source/config.lua` kopieren, IP des Rechners und Token eintragen (optional; ohne `token` koppelt die App per Code, ohne Datei fragt sie nach der Adresse).
2. Bauen: `pdc playdate/source "build/Pocket Concierge.pdx"`
3. Im Simulator testen.
4. Beim ersten Start fragt der Playdate, ob die App den Server kontaktieren darf.

Bedienung (ab App 0.6): B halten = Aufnahme starten, B noch einmal = beenden, B kurz = Fenster schließen, A = Auswahl bestätigen, ◀ ▶ = Karten, ▲ ▼ = Auswahl, Kurbel = scrollen.

## 5. Auf Hardware prüfen

- [ ] Liefert `sample:save("….wav")` einen 44-Byte-Header? Sonst Offset in `recorder.lua` anpassen.
- [ ] 8-Bit-WAV unsigned oder signed? Bei verrauschtem Ergebnis `Config.signed = true`.
- [ ] Funktioniert `conn:query("PUT", …)` mit Binärdaten? Sonst Chunks per `POST` und Server-Route ergänzen.
- [ ] Wie lange dauert das Downsampling von 10 s Audio?
- [ ] Zeit vom Loslassen bis zur ersten Karte messen.

## 6. Zugang von außen (Funnel)

Für einen Rechner ohne Tailscale: Nur die Web-UI und die öffentlichen Seiten der Frontdoor werden per HTTPS erreichbar, mit Anmeldung **nur über GitHub** ([Spec 008](../specs/008-zugang-von-aussen/spec.md), [Spec 015](../specs/015-frontdoor-github-login/spec.md) mit Nachtrag vom 2026-11-30). Ein Web-Passwort gibt es nicht mehr. Geräte-API und interne Endpunkte bleiben im Tailnet bzw. auf dem Server. Standardmäßig aus.

1. **Tailscale-Admin-Konsole:** Unter *DNS* die HTTPS-Zertifikate aktivieren (falls noch nicht). In der Tailnet-Policy Funnel für den Server erlauben, z. B.:

   ```json
   "nodeAttrs": [{"target": ["<dein-login>"], "attr": ["funnel"]}]
   ```

   Das Ziel lässt sich auf den Besitzer des Servers oder ein Tag einschränken. Hinweis: Der DNS-Name des Servers steht in öffentlichen Certificate-Transparency-Logs; er sollte nichts Persönliches enthalten.
2. **GitHub einrichten:** OAuth App anlegen und die Werte im Rechte-Broker hinterlegen; der Broker liefert sie als Datei an pocket-server. Schritt für Schritt: [anleitung-github-login.md](anleitung-github-login.md). Ohne gültige GitHub-Werte ist der öffentliche Eingang zu (404, `/login` zeigt „nicht eingerichtet“).
3. **Funnel einschalten:** in `/etc/pocket-concierge/pocket-concierge.env` die Zeile `POCKET_CONCIERGE_SERVER_FUNNEL=1` ergänzen (optional `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=10000` statt 8443).
4. **Einspielen:** `sudo pocket-update`. Fehlt HTTPS oder die Policy, richtet es nichts Öffentliches ein und sagt, was fehlt. Funnel steht auch ohne GitHub-Werte auf 8443 (stabile Rückruf-Adresse), pocket-server hält den Eingang dann zu.
5. **Prüfen:** `pocket-status` (als root, damit `tailscale serve status` lesbar ist) zeigt „Funnel: an, über die Frontdoor …: https://…:8443/“, den Stand der GitHub-Anmeldung, Sitzungen und die Seiten der Frontdoor mit Zone. Die Adresse vom Rechner aus öffnen, über GitHub anmelden (Probe-Anmeldung), dann `sudo pocket-web-login check`. `…:8443/health`, `…:8443/inbox` und `…:8443/internal/cards` müssen 404 liefern.

Im Alltag:

| Befehl | Zweck |
| --- | --- |
| `sudo pocket-web-login status` | Zugangsdaten, Rückruf-Adresse, letzte GitHub-Anmeldung, Probe-Anmeldung, Eingang |
| `sudo pocket-web-login check` | Zugangsdaten da? Probe-Anmeldung geklappt? (Bedingung für 443) |
| `sudo pocket-web-login logout-all` | Alle Sitzungen beenden (z. B. Rechner verloren) |
| `sudo pocket-web-login emergency` | Einmal-Link (10 Minuten), wenn GitHub ausfällt; nur lokal über einen SSH-Tunnel (`ssh -L 8000:127.0.0.1:8000 …`, dann `http://localhost:8000/auth/emergency?t=…`) |
| `POCKET_CONCIERGE_SERVER_FUNNEL=0` und `sudo pocket-update` | Öffentlichen Eingang wieder entfernen |

`pocket-web-password` ist abgekündigt (nur noch `--status` und `--logout-all`, leitet an `pocket-web-login` weiter).

Im Tailnet (Handy) gibt es keine Anmeldung: Eine Tailscale-Identität aus `PDC_ALLOWED_LOGINS` reicht für alle Seiten der Frontdoor, auch `/broker/`.

**Adresse ohne Port:** `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443` in `pocket-concierge.env`, `sudo pocket-update`: Tailnet und Internet teilen sich dann `https://<maschine>.<tailnet>.ts.net/`; die Frontdoor trennt die Zonen an den Kopfzeilen von Tailscale. Nur mit gültigen GitHub-Werten und vermerkter Probe-Anmeldung (`pocket-web-login check`), sonst verweigert `pocket-update` den Wechsel und bleibt bei `:8443`.

## 7. Frontdoor und weitere Webseiten

Seit [Spec 011](../specs/011-frontdoor/spec.md) steht vor pocket-server eine **Frontdoor** (eigene nginx-Instanz, `pocket-frontdoor.service`). Sie ist der einzige Eingang: `tailscale serve` (443 → 127.0.0.1:8080) und Funnel (8443 → 127.0.0.1:8081) zeigen auf sie. Dahinter liegen alle Webseiten unter Unterpfaden, geschützt durch denselben Zugang (Tailnet: Tailscale-Identität, öffentlich: GitHub):

| Pfad | Was |
| --- | --- |
| `/` | Startseite mit allen Seiten |
| `/login` | gemeinsame Anmeldung über GitHub (öffentlich), Abmelden gilt für alle Seiten |
| `/concierge/` | Web-UI des Concierge (früher `/`; alte Pfade leiten weiter) |
| `/broker/` | Rechte-Broker (Tailnet; von außen nur Eigentümer, Ändern mit GitHub-Bestätigung, [anleitung-broker.md](anleitung-broker.md)) |
| `/<name>/` | Seiten von Rollen bzw. Projekten |

`sudo pocket-update` installiert nginx (der Systemdienst `nginx.service` bleibt aus) und erzeugt die Konfiguration aus `/etc/pocket-concierge/sites.d/`. Eine Seite anmelden (Build-Ordner im Home des Pocket-Benutzers):

```bash
sudo pocket-site add app --static /home/<benutzer>/roles/<rolle>/<projekt>/dist --title "App"
sudo pocket-site add app --static …/dist --no-spa --replace    # ohne Rückfall auf index.html
sudo pocket-site add dienst --upstream http://127.0.0.1:5173 --zone tailnet-only   # Ausnahme: lokaler Dienst ohne eigene Anmeldung
sudo pocket-site list
sudo pocket-site check     # alles gültig? besteht die Konfiguration nginx -t?
sudo pocket-site remove app
```

Wichtig für statische Apps: Die Frontdoor entfernt den Präfix nicht, `/<name>/assets/x.js` ist `<ordner>/assets/x.js`. Die App muss deshalb für den Unterpfad gebaut sein; bei **Vite** in `vite.config.ts` `base: "/app/"` setzen (bzw. `vite build --base /app/`). Ein Neu-Build gilt sofort, ohne Neuladen der Frontdoor. Alle Antworten sind privat (`Cache-Control: private, no-cache`, `index.html` `no-store`).

Zonen: `public` (Standard: für den angemeldeten Nutzer auch von außen, im Internet nur, wenn Funnel an ist), `owner-only` (von außen nur der Eigentümer) oder `tailnet-only` (normalerweise nicht nötig, bewusste Ausnahme). Öffentlich liefert ohne GitHub-Anmeldung keine Seite etwas; im Tailnet entscheidet die Allowlist. Abschalten: `POCKET_CONCIERGE_FRONTDOOR=0` in `pocket-concierge.env`, dann zeigen Serve und Funnel wie früher direkt auf pocket-server.

## 8. Rechte-Broker (Geheimnisse und Freigaben)

Seit [Spec 005](../specs/005-rechte-broker/spec.md) richtet `sudo pocket-update` den **Rechte-Broker** ein (Standard, abschaltbar mit `POCKET_CONCIERGE_BROKER=0`): Systemnutzer `pocket-broker` und `openbao`, OpenBao als Tresor (festgelegte Version, Signatur und Prüfsumme geprüft, nur Unix-Socket, kein Netzwerkport) und die Dienste `openbao`, `pocket-broker`, `pocket-broker-spool.path`. Die Seite liegt unter `/broker/`, im Tailnet und von außen nur für das Eigentümerkonto (Spec 018). OpenBao bleibt uninitialisiert, bis du es dort einrichtest.

Einrichten (im Tailnet ohne Anmeldung: Initialisieren, Unseal-Schlüssel sichern, Geheimnisse, Freigaben, Entsperren nach Neustart, Notfall): **[anleitung-broker.md](anleitung-broker.md)**. Status: `pocket-broker status` bzw. `pocket-status`.

Für die Entwicklung ohne Server: `pytest -q broker/tests` (Attrappen für Tresor, GitHub-API und Bilderrahmen-Dienst; mit `PKB_TEST_BAO=/pfad/zu/bao` auch gegen ein echtes OpenBao) und `bash host/tests/test-broker.sh`.

## 9. Härtung H1 (Rollen ohne allgemeines sudo)

[Spec 016](../specs/016-haertung-h1/spec.md) ist gebaut, aber **standardmäßig aus** (`POCKET_CONCIERGE_HARDENING=0`); ein `sudo pocket-update` ändert damit nichts. Einschalten erst nach Vorbereitung: eigene Admin-Kennung anlegen (`sudo pocket-hardening prepare --admin <admin>`), damit per SSH anmelden und `sudo pocket-hardening confirm-admin`, Broker bestätigt über GitHub, `sudo pocket-hardening check`, dann `sudo pocket-hardening on`. Rückweg: `sudo pocket-hardening off`. Schritt für Schritt: **[anleitung-haertung.md](anleitung-haertung.md)**.

Für die Entwicklung: `bash host/tests/test-hardening.sh` (sudoers mit `visudo -c`, Wrapper, Vorbedingungen, `pocket-update`), `pytest -q host/tests/test_privd.py broker/tests/test_priv.py` (Katalog, Hash-Bindung, Freigaben, Helfer mit Attrappe).
