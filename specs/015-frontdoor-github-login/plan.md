# Implementation Plan: Frontdoor-Anmeldung über GitHub und ein Eingang auf 443

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/015-frontdoor-github-login/spec.md`, Recherche [research.md](research.md)

> **Umplanung 2026-11-30:** Gebaut ist nur **Teil A** (Abschnitt 3: OAuth-Ablauf, Modi, Tests; Quelle der Zugangsdaten als austauschbare Schnittstelle). Abschnitte 1, 2 und 4 (Eingang auf 443, Funnel, `pocket-web-login`, Drop-in) sind **Teil B** und zurückgestellt, bis Spec 005 den Broker liefert und eine Probe-Anmeldung geklappt hat. Die Zugangsdaten kommen dann aus dem Broker statt aus `/etc/pocket-concierge/github-oauth.env`; Abschnitt 4 wird entsprechend neu geplant. Siehe [spec.md](spec.md), „Umplanung“.

## Summary

Die Frontdoor (Spec 011) bekommt **einen** Listener (`127.0.0.1:8080`) statt zweier. `tailscale serve` und `tailscale funnel` zeigen beide auf Port 443 → 8080. nginx bestimmt die Zone allein aus den Kopfzeilen von `tailscaled` (`Tailscale-Funnel-Request` gesetzt → öffentlich; sonst `Tailscale-User-Login` nicht leer → Tailnet; sonst öffentlich), proxyt je Zone an den passenden Socket von pocket-server (8001 öffentlich, 8000 Tailnet) und sperrt für die öffentliche Zone Geräte-API und Seiten „nur Tailnet“ mit einer Sperre auf Server-Ebene (404). Der alte öffentliche Listener 8081 und Funnel auf 8443 entfallen; `setup-host.sh` räumt den alten Funnel-Eintrag ab. Die Funnel-Prüfungen (`host/lib/funnel.sh`) halten das Setup weiter an, wenn Funnel auf pocket-server zeigt oder auf eine Frontdoor ohne Zonen-Erkennung.

pocket-server bekommt die GitHub-Anmeldung (OAuth App, Web-Flow mit `state` und PKCE S256, Scope `read:user`) in einem neuen Modul `server/ghauth.py`; Zustand (Anmeldeversuche, erfolgreiche Anmeldungen, Einmal-Links) liegt in SQLite neben den Sitzungen aus Spec 008. Das Token wird nach `GET /user` sofort widerrufen. Konfiguration aus `/etc/pocket-concierge/github-oauth.env`, an den Dienst per systemd `LoadCredential=` in einem Drop-in, das `setup-host.sh` bzw. `pocket-web-login` nur anlegen, wenn die Datei existiert und gültig ist. **Ohne Datei bleibt alles wie heute** (Modus `password`).

Übergang mit drei Modi (`password`, `both`, `github`) über den neuen Befehl `pocket-web-login` (`status`, `check`, `switch`, `emergency`, `logout-all`). `switch github` nur nach einer gespeicherten erfolgreichen GitHub-Anmeldung der letzten 24 Stunden. Notzugang: Einmal-Link (10 Minuten, einmal, nur Tailnet oder lokal, Sitzung 12 Stunden).

## Technical Context

**Language/Version**: Python 3.11+ (Server, Generator), Bash 5, nginx 1.24, JavaScript ES2020 ohne Build

**Primary Dependencies**: FastAPI, uvicorn, httpx (schon vorhanden, bisher für Voxtral und Tests), argon2-cffi; keine neuen

**Storage**: SQLite (`web_sessions` + Spalte `origin`, neu `web_oauth`, `web_github_logins`, `web_emergency`); Dateien `/etc/pocket-concierge/github-oauth.env` (root, 0600), Drop-in `/etc/systemd/system/pocket-server.service.d/github-oauth.conf`

**Testing**: pytest mit `httpx.MockTransport` als GitHub-Attrappe (`server/tests/test_github_login.py`), Generator-Tests, nginx-Integrationstest mit gefälschten Kopfzeilen, Shell-Tests mit Attrappen für `tailscale` und `systemctl` (`test-funnel.sh`, neu `test-web-login.sh`)

**Target Platform**: Ubuntu-Server mit systemd ≥ 250 (`LoadCredential=`), Tailscale ≥ 1.80

**Project Type**: Web-Anwendung plus Host-Werkzeuge

**Performance Goals**: Anmeldung unter 10 s (drei Aufrufe an GitHub, je Zeitlimit 10 s)

**Constraints**: kein Token, Code oder Secret in Protokoll, DB oder Antworten; `redirect_uri` nie aus `Host`; fail-closed bei Zone und 2FA

**Scale/Scope**: ein Nutzer, ein GitHub-Konto

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Client-ID, Secret, Konto-ID, Maschinen- und Tailnet-Name nur in `/etc/pocket-concierge/`; Adresse für den Rückruf ermittelt `setup-host.sh` aus `tailscale status`. Tests mit `example.invalid`. ✅ |
| II. Dünner Client | Geräte unverändert (Token, nur Tailnet). ✅ |
| III. Robust | GitHub-Ausfall: verständliche Meldung, bestehende Sitzungen gelten; Notzugang. ✅ |
| IV. Host idempotent | Drop-in nur bei gültiger Datei, sonst entfernt; Funnel nur geändert, wenn nötig; alte Einträge abgebaut; shellcheck. ✅ |
| V. Testbar | GitHub per `MockTransport`, Tailscale per Attrappe mit Zustand, nginx echt in CI. ✅ |
| VI. Sicher | OAuth mit `state` + PKCE, Token sofort widerrufen, Secret per `LoadCredential`, Zonen fail-safe öffentlich, keine neue Abhängigkeit. ✅ |
| VII. arc42 aktuell | Kapitel 3, 5, 6, 7, 8, 9, 11, 12, 13 im selben Zug. ✅ |

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 3 Kontext | GitHub als Anmeldedienst (OAuth App) |
| 5 Bausteine | `ghauth.py`, Anmeldemodi in `webauth.py`, Anmeldeseite, ein Frontdoor-Listener, `pocket-web-login`, `host/lib/weblogin.sh` |
| 6 Laufzeit | Szenarien „Anmeldung über GitHub“, „Zone aus Kopfzeilen“, „Notzugang“ |
| 7 Verteilung | Serve und Funnel auf 443 → 8080; 8081 und Funnel 8443 entfallen; `github-oauth.env` per `LoadCredential` |
| 8 Konzepte | Sicherheit: Zonen aus Kopfzeilen, OAuth mit PKCE, Cookie-Trennung bei einer Adresse, Sitzungsdauer je Zone |
| 9 ADR | ADR 39 „Ein Eingang auf 443, Zone aus Kopfzeilen“, ADR 40 „GitHub-Login über OAuth App“; ADR 29 und 32 teilweise abgelöst |
| 11 Risiken | Abhängigkeit von GitHub; Zonen aus Kopfzeilen; lokale Prozesse |
| 12 Meilensteine | Teilschritt Spec 015 gebaut |
| 13 Offene Fragen | 2FA-Feld, Sitzungsdauer |

## Entwurf

### 1. Frontdoor (`host/lib/frontdoor.py`) – Teil B, zurückgestellt

```nginx
underscores_in_headers off;
map "$http_tailscale_funnel_request|$http_tailscale_user_login" $pdc_zone { default public; "~^\|.+" tailnet; }
map $pdc_zone $pdc_backend { tailnet 127.0.0.1:8000; default 127.0.0.1:8001; }
map $pdc_zone $pdc_ts_login { tailnet $http_tailscale_user_login; default ""; }   # ebenso Name, Profile-Pic
map $pdc_zone $pdc_hsts { public "max-age=31536000"; default ""; }
map "$pdc_zone:$uri" $pdc_deny { default 0; "~^public:/(rec|task-text|…|<tailnet-only-seiten>)(/|$)" 1; }
server { listen 127.0.0.1:8080; if ($pdc_deny) { return 404; } … }
```

- Ein `server`-Block; alles Zonenabhängige über Variablen (`proxy_pass http://$pdc_backend`, `X-PDC-Zone $pdc_zone`, Identitätskopfzeilen nur im Tailnet, HSTS nur öffentlich).
- Sperre auf Server-Ebene (Rewrite-Phase, vor der Wahl der `location`) auf der normalisierten `$uri`; zusätzlich bleiben `/internal`, `/health`, `/auth/check` und Punktdateien für alle Zonen 404.
- Kennzeichen in der erzeugten Datei: Kommentar `# pdc-entry: shared`. `funnel.sh` erlaubt Funnel auf die Frontdoor nur, wenn die aktive Konfiguration es trägt.
- `--public-port` entfällt; Generator-Ports: `--port`, `--server-port`, `--server-public-port`.

### 2. Eingänge (`host/lib/funnel.sh`, `setup-host.sh`) – Teil B, zurückgestellt

- `POCKET_CONCIERGE_SERVER_FUNNEL_PORT`: 443 (Standard), 8443, 10000.
- pocket-server bekommt den öffentlichen Socket (8001) immer (die öffentliche Zone gibt es jetzt auch ohne Funnel, z. B. für getaggte Geräte).
- Ablauf in `setup-host.sh`: `funnel_wanted` (Voraussetzungen, einmal) → `serve_tailnet` → `setup_funnel`.
  - Funnel gewünscht, Frontdoor aktiv, Port 443: `serve_tailnet` überspringt 443; `setup_funnel` setzt `tailscale funnel --bg --https=443 http://127.0.0.1:8080` (setzt Handler und Funnel zugleich), falls nicht schon so.
  - Sonst: `serve_tailnet` setzt 443 → Ziel nur, wenn Handler abweicht oder Funnel auf 443 an ist (`tailscale serve` schaltet Funnel auf dem Port ab).
  - Funnel auf 8443/10000: Ziel ist die Frontdoor (8080) bzw. ohne Frontdoor pocket-server 8001. Ohne Frontdoor ist 443 nicht möglich → Rückfall auf 8443 mit Warnung.
  - Alte Funnel-Einträge auf anderen Ports, die auf unsere Ports zeigen (8080, 8081, 8001), werden entfernt (`tailscale funnel --https=<p> off`).
- Prüfung vor allem anderen (`funnel_active`): Funnel auf pocket-server 8000 → Stopp (wie bisher); Funnel auf 8080, aber Frontdoor aus oder Konfiguration ohne `pdc-entry: shared` → Stopp.
- Voraussetzung für Funnel: Passwort-Hash **oder** gültige GitHub-Datei.

### 3. Server – Teil A, gebaut

- `server/ghauth.py`: Schnittstelle `CredentialSource` mit `FileCredentialSource` (Credential-Datei `$CREDENTIALS_DIRECTORY/github-oauth` bzw. `PDC_GITHUB_CREDENTIAL_FILE`; Format `SCHLÜSSEL=wert`, nie über die Shell; bei eigener Datei Prüfung „nicht für andere lesbar“; neu gelesen bei Änderung), `GitHubClient` (httpx, Transport für Tests austauschbar) mit `exchange()`, `user()`, `revoke()`, dazu `authorize_url()`, `pkce_pair()`. Später liefert der Broker die Datei.
- `webauth.py`: Modus (Standard `password`), Sitzungs-Herkunft (`origin`: `password`, `github`) und Bindung (`pw_tag` bzw. Tag der Konto-ID), Dauer: GitHub 7 Tage (`PDC_WEB_GITHUB_SESSION_DAYS`), Passwort unverändert (`PDC_WEB_SESSION_DAYS`, 30), Anmeldeversuche (`web_oauth`), Protokoll erfolgreicher Anmeldungen. Einmal-Links (`emergency`) kommen mit Teil B.
- `main.py`: `GET /auth/methods`, `GET /auth/github/start`, `GET /auth/github/callback` (Erfolg: kleine Weiterleitungsseite wegen `SameSite=Strict`); `POST /auth/login` im Modus `github` → 410; `next` serverseitig geprüft; `/health` → `web.mode`, `web.github`. Teil B: `GET /auth/emergency`, lokaler Eingang für die Web-Zone.

### 4. Werkzeuge – Teil B, zurückgestellt (Quelle wird der Broker statt Datei und Drop-in)

- `host/lib/weblogin.sh`: Datei prüfen (Eigentümer root, Modus ohne Gruppe/Andere, drei Variablen, ID numerisch), Drop-in schreiben/entfernen, Adresse ermitteln.
- `host/bin/pocket-web-login`: `status`, `check` (prüft und übernimmt), `switch github|both|password [--force]`, `emergency`, `logout-all`.
- `pocket-web-password`: im Modus `github` schaltet ein neues Passwort auf `both` zurück.
- `pocket-status`: Modus, GitHub, Funnel-Port und -Ziel.

## Complexity Tracking

Keine Abweichung von der Verfassung.

## Teil B: Umsetzung (neu gefasst 2026-11-30, nach Spec 005)

Gilt vor den Abschnitten 1, 2 und 4 oben, wo es abweicht.

### B1. Quelle und Adresse

- **Quelle:** Die Unit `pocket-server.service` setzt `PDC_GITHUB_CREDENTIAL_FILE=/etc/pocket-concierge/credentials/pocket-server/github-oauth`. Der Broker liefert die Datei (0600, Dienstnutzer, Ordner 0700). Kein `LoadCredential=`: systemd kopiert ein Credential nur beim Start, die Datei dagegen liest `FileCredentialSource(strict=True)` bei jeder Änderung neu (Austausch oder Widerruf im Broker gilt ohne Neustart), und die Prüfung „nicht für andere lesbar, Eigentümer root oder Dienst“ passt zur Lieferung des Brokers. Fehlt die Datei, bleibt alles wie heute.
- **Adresse für den Rückruf:** `setup-host.sh` schreibt `/etc/pocket-concierge/web-origin.env` (`PDC_WEB_ORIGIN=…`, root, 0644, von der Unit nach `server.env` gelesen) aus dem Tailscale-DNS-Namen des Knotens (`tailscale status --json`, `.Self.DNSName`) und dem **tatsächlich eingerichteten** öffentlichen Eingang: Funnel auf 8443 bzw. 10000 → `https://<knoten>:<port>`, gemeinsamer Eingang auf 443 oder kein Funnel → `https://<knoten>`. Ändert sich die Adresse, startet pocket-server neu. Vorrang hat `POCKET_CONCIERGE_WEB_ORIGIN` aus `pocket-concierge.env`. Nichts davon steht im Repo.
- **Rückruf-URLs:** Host und Port von `redirect_uri` müssen genau zu einer eingetragenen Rückruf-URL der OAuth App passen (bis zu 10, [research.md](research.md) Abschnitt 2). Vor der Umstellung braucht es `https://<knoten>:8443/auth/github/callback`, danach `https://<knoten>/auth/github/callback`; beide werden gleich zu Beginn eingetragen, die mit `:8443` nach der Umstellung gelöscht.
- **Start aus der anderen Zone:** Kommt `/auth/github/start` über denselben Knoten, aber einen anderen Port als `PDC_WEB_ORIGIN` (Tailnet-Adresse ohne Port, Rückruf auf `:8443`), leitet der Server auf `<origin>/auth/github/start` um. So landen Start und Rückruf in derselben Zone; der Rückruf prüft die Zone weiter streng. Andere Hosts werden nie umgeleitet.

### B2. `pocket-web-login` und Notzugang

- `host/lib/weblogin.sh`: `set_env` (aus `pocket-web-password` übernommen), Modus aus `server.env`, Prüfung der Credential-Datei ohne Werte (vorhanden, Eigentümer, Rechte ohne Gruppe/Andere, drei Schlüssel), Adresse.
- `pocket-web-login status | check | switch password|both|github [--force] | emergency | logout-all` (root außer `status`). Zustand der Anmeldungen liest das Werkzeug lokal aus `/health` (`web.github`: `ready`, `problem`, letzte Anmeldung je Zone mit 2FA, `emergency`).
  - `check`: Exit 0 nur, wenn die Datei gültig ist, der Server sie geladen hat und eine erfolgreiche GitHub-Anmeldung der letzten 24 Stunden protokolliert ist; sonst nennt es den nächsten Schritt.
  - `switch both`: Datei gültig. `switch github`: Datei gültig, erfolgreiche Anmeldung der letzten 24 Stunden **und** Notzugang nutzbar (Server meldet `emergency`, `PDC_ALLOWED_LOGINS` gesetzt, damit der Einmal-Link im Tailnet funktioniert). Der Passwort-Hash bleibt in `server.env` (gilt im Modus `github` nicht), damit `switch both` ohne neues Passwort zurückführt. `switch password|both` bei aktivem gemeinsamem Eingang (443) nur mit `--force`.
  - `emergency`: Einmalwert (256 Bit) nur als SHA-256 in `web_emergency` (als Dienstnutzer geschrieben), 10 Minuten, einmal, Ausgabe nur auf dem Terminal: `https://<knoten>/auth/emergency?t=…` (Tailnet) und lokal über einen SSH-Tunnel.
  - Jede Änderung: `PDC_WEB_LOGIN_MODE` in `server.env`, dann `systemctl try-restart pocket-server`.
- Server: `GET /auth/emergency?t=` nur Zone `tailnet` oder `local` (öffentlich 404, auch in der Frontdoor), Sitzung `origin=emergency`, 12 Stunden, unabhängig vom Modus. Die Web-Zone ist am lokalen Eingang (127.0.0.1 ohne Weiterleitungs-Kopfzeilen) erreichbar, Sitzung bleibt Pflicht.
- `pocket-web-password` schaltet im Modus `github` auf `both` zurück.

### B3. Gemeinsamer Eingang auf 443 (Schalter, Standard aus)

- **Schalter:** `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443` in `pocket-concierge.env` (zusammen mit `POCKET_CONCIERGE_SERVER_FUNNEL=1`). Standard bleibt 8443, ein `pocket-update` ändert ohne Schalter nichts.
- **Regel:** `setup-host.sh` richtet 443 nur ein, wenn Frontdoor aktiv, Anmeldemodus `github` und die Credential-Datei gültig ist. Sonst Warnung und weiter wie bisher (8443, getrennte Eingänge). Damit ist ein öffentlicher Eingang auf 443 mit Passwort ausgeschlossen; Rückweg auf 8443 durch Entfernen des Schalters oder Moduswechsel (`pocket-web-login switch both --force`, dann `pocket-update`).
- **Frontdoor (`frontdoor.py --entrance shared`):** Statt eines `server`-Blocks mit Variablen (Abschnitt 1) ein **Verteiler** auf `127.0.0.1:8080`, der die Zone aus den Kopfzeilen bestimmt (`map`: `Tailscale-Funnel-Request` gesetzt → öffentlich; sonst `Tailscale-User-Login` nicht leer → Tailnet; sonst öffentlich) und an die zwei bisherigen, unveränderten Zonen-Blöcke weiterreicht. Diese lauschen nur noch an Unix-Sockets im Laufzeitordner (0700) statt an 8080/8081. Vorteil: Sperren je Zone (`location`), Seiten, Broker und Kopfzeilen bleiben genau die getesteten; kein TCP-Port 8081 mehr, also kein Funnel-Ziel ohne Zonentrennung. Der Verteiler leert im öffentlichen Fall die Tailscale-Identität; nginx verwirft Kopfzeilen mit `_` (`underscores_in_headers off`, `ignore_invalid_headers on`). Kennzeichen `# pdc-entry: shared` in der erzeugten Datei; `pocket-site` übernimmt den aktiven Modus aus dieser Datei.
- **Funnel und Serve:** Bei 443 setzt `tailscale funnel --bg --https=443 http://127.0.0.1:8080` Handler und Funnel zugleich; `serve_tailnet` lässt einen vorhandenen Handler 443 → 8080 unverändert (ein `tailscale serve` auf 443 würde Funnel dort abschalten). Alte Funnel-Einträge auf anderen Ports, die auf unsere Ziele zeigen (8080, 8081, 8001), werden entfernt. Beim Rückweg wird Funnel 443 vor dem Neuerzeugen der Frontdoor abgeschaltet, damit 8080 nie mit Tailnet-Block öffentlich ist.
- **Sicherheitsprüfung (`funnel_risky`):** Stopp wie bisher, wenn Funnel auf pocket-server 8000 zeigt; Funnel auf 8080 nur erlaubt, wenn die aktive Frontdoor-Konfiguration das Kennzeichen trägt, sonst Stopp.
- **pocket-server:** öffentlicher Socket (8001) wie bisher, sobald Funnel an ist.
