# Research: Zugang von außen zur Web-UI

Quellen: Tailscale-KB (Funnel 1223, Serve 1312, CLI 1311/1242, HTTPS 1153, Stand der Spec) und der Quellcode von Tailscale (`ipn/ipnlocal/serve.go`, `ipn/serve.go`, `cmd/tailscale/cli/serve_v2.go`, Zweig `main`, gelesen am 2026-11-28).

## 1. Trennung der Eingänge: eigener Port, eigener Listener

- **Entscheidung**: Der Server-Prozess bindet zwei Sockets an 127.0.0.1: den privaten Port (`PDC_PORT`, Standard 8000) und, nur wenn Funnel eingeschaltet ist, den öffentlichen Port (`PDC_PUBLIC_PORT`, Standard privater Port + 1, also 8001). `tailscale serve` bleibt auf **443 → 8000** (Tailnet), `tailscale funnel` kommt auf **8443 → 8001** (öffentlich). Der Funnel-Port ist über `POCKET_CONCIERGE_SERVER_FUNNEL_PORT` auf 10000 umstellbar; 443 ist ausgeschlossen, weil dort Serve liegt.
- **Erkennung**: Die Middleware liest den lokalen Port aus `scope["server"]`. uvicorn füllt ihn mit der lokalen Adresse des Sockets (`get_local_addr(transport)`), nicht mit dem `Host`-Kopfzeilenwert; ein Client kann ihn nicht beeinflussen. Port = `PDC_PUBLIC_PORT` → Eingang „öffentlich“. Zusätzlich gilt jede Anfrage mit `Tailscale-Funnel-Request` als öffentlich, auch auf dem privaten Port (im Zweifel öffentlich, FR-003). Den Kopfzeilenwert setzt Tailscale nur bei Funnel und entfernt ihn sonst; ein Client kann sich damit höchstens selbst herabstufen.
- **Begründung**:
  - Laut Doku kann ein Port nicht gleichzeitig Serve und Funnel bedienen; `AllowFunnel` gilt je `host:port`, also für alle Pfade dieses Ports. Ein Funnel auf einem Pfad von 443 würde den ganzen Port 443 öffentlich machen, einschließlich Geräte-API. Ein eigener Port ist deshalb Pflicht.
  - Ein eigener lokaler Listener macht die Zonentrennung unabhängig von Kopfzeilen (FR-003): Selbst wenn Tailscale sein nicht dokumentiertes Header-Verhalten änderte, landet öffentlicher Verkehr immer am öffentlichen Socket, und der bedient nur die Web-UI-Zone.
  - Ein Prozess statt zwei: gemeinsame Datenbank, ein Worker, ein Dienst. `uvicorn.Server.run(sockets=[…])` unterstützt mehrere Sockets; ein kleiner Launcher `server/serve.py` bindet sie. `uvicorn main:app` bleibt für die Entwicklung nutzbar (nur privater Eingang).
- **Verworfen**: Funnel auf 443 mit `--set-path` (macht den ganzen Port öffentlich); Trennung nur über `Tailscale-Funnel-Request` (nicht dokumentiert, FR-003); zweiter Dienst für den öffentlichen Port (zweiter Worker, zweiter Prozess, mehr Betrieb).
- **Proxy-Kopfzeilen**: Der Launcher schaltet `proxy_headers` von uvicorn ab. Sonst würde uvicorn bei Verbindungen von 127.0.0.1 `scope["client"]` aus `X-Forwarded-For` überschreiben; der Server wertet die Kopfzeile selbst aus (Punkt 4).

## 2. Zonen und Pfade

- **Entscheidung**:
  - **Web-UI-Zone**: statische Dateien der UI (`/`, `/index.html`, `/app.js`, `/render.js`, `/style.css`, `/login.html`, `/login.js`) und alle Endpunkte unter `/web/` (`login`, `logout`, `session`, `task-text`, `rec/…`, `interaction`, `inbox`, `events`, `assets/…`). Über beide Eingänge erreichbar.
  - **Geräte-API**: die bisherigen Pfade ohne Präfix, wie in Spec 007 (Allowlist plus `X-Token`), nur über den privaten Eingang.
  - **Intern**: `/health`, `/internal/*` wie in Spec 007.
  - Über den öffentlichen Eingang ist jeder Pfad außerhalb der Web-UI-Zone **404** (FR-006), unabhängig von Sitzung, Token und Kopfzeilen.
- **Umsetzung**: Ein `APIRouter` mit den Handlern wird zweimal eingebunden: ohne Präfix mit der Abhängigkeit „Geräte-Token“, unter `/web` mit „Sitzung und CSRF“. So gibt es keine doppelten Handler, und die Geräte-API bleibt Byte für Byte gleich.
- **Ohne Sitzung** liefert die Web-UI-Zone nur `login.html` (für `/` und `/index.html`), `login.js`, `style.css` und `POST /web/login` (FR-032). `app.js`, `render.js` und alle `/web/*`-Daten verlangen eine Sitzung (401).

## 3. Passwort, Hash, Erzeugung

- **Hash**: argon2id mit `argon2.PasswordHasher()` und dessen Standardparametern (RFC 9106, niedriger Speicher: t=3, m=64 MiB, p=4). Gespeichert als `PDC_WEB_PASSWORD_HASH='$argon2id$v=19$…'` in `server.env`. Einfache Anführungszeichen, damit systemd (EnvironmentFile) und Shell den Wert unverändert lassen; der Server entfernt ein umschließendes Paar Anführungszeichen vorsorglich selbst. bcrypt wird nicht zusätzlich unterstützt (eine Abhängigkeit reicht).
- **Prüfung nacheinander**: Alle Passwortprüfungen laufen hinter einer Sperre (ein Thread zur Zeit). Vor und nach dem Warten auf die Sperre prüft der Server Quelle und Gesamtbremse erneut; parallele Versuche können den Speicher also nicht vervielfachen und die Bremse nicht umgehen.
- **Fail-closed**: Fehlt der Hash, beginnt er nicht mit `$argon2`, oder fehlt das Paket `argon2`, gibt es keinen Login (`503 Zugang nicht eingerichtet`), Warnung beim Start, `/health` meldet `web.password=false`.
- **Erzeugung**: 24 Zeichen aus `secrets.choice` über Groß- und Kleinbuchstaben und Ziffern (62 Zeichen, rund 143 Bit), zur Lesbarkeit in vier Sechsergruppen mit Bindestrich (27 Zeichen). Eine Wortliste ist nicht im Repo (Vorgabe erlaubt den Verzicht); Wörter wären eine spätere Option.
- **Eigenes Passwort**: `--own` liest zweimal ohne Echo (`read -rs`), verlangt mindestens 20 Zeichen und Gleichheit.
- **Kein Klartext außerhalb des Prozesses**: `pocket-web-password` übergibt das Passwort per `printf` (Bash-Builtin, keine Prozessliste) über stdin an `python -I webauth.py hash`, das nur den Hash ausgibt. Kein Argument, keine Umgebungsvariable, keine Datei.

## 4. Quelle der Fehlversuche

- **Befund aus dem Quellcode**: Bei Funnel übergibt das Ingress-Relay die Absenderadresse des Internet-Clients in `Tailscale-Ingress-Src`; `HandleIngressTCPConn` nutzt sie als `srcAddr` („represents the source AddrPort and not that of the ingressPeer“). `addProxyForwardedHeaders` setzt `X-Forwarded-For` mit `Header.Set` auf genau diese Adresse (überschreibt; der ReverseProxy mit `Rewrite` entfernt eingehende `X-Forwarded-*` ohnehin), `X-Forwarded-Host` auf den eingehenden Host und `X-Forwarded-Proto: https` bei TLS. Der `Host` bleibt erhalten (`r.Out.Host = r.In.Host`). Für Funnel setzt Tailscale `Tailscale-Funnel-Request: ?1` und keine Nutzer-Kopfzeilen; eingehende `Tailscale-User-*`, `Tailscale-Funnel-Request` und `Tailscale-Headers-Info` werden in allen Schreibweisen (auch mit `_`) entfernt.
- **Entscheidung**: Im öffentlichen Eingang ist die Quelle der **letzte** Eintrag von `X-Forwarded-For`, wenn er eine gültige IP ist; IPv6 wird auf das /64-Präfix gekürzt (ein Anschluss hat meist ein ganzes /64). Ist keine gültige Adresse da, zählen alle solchen Versuche als eine gemeinsame Quelle `pub:unbekannt`; zusammen mit der Gesamtbremse ist das genau der Rückfall „Gesamtbremse plus globale wachsende Sperre“ aus der Spec.
- **Verlässlichkeit**: Die Adresse stammt aus Tailscales Relay-Infrastruktur, nicht vom Client; ein Client kann sie nicht fälschen. Sie ist aber nicht in der KB dokumentiert. Fällt sie weg, greift automatisch der Rückfall; die Zonentrennung hängt nicht daran.
- **Tailnet**: Quelle ist der Login aus `Tailscale-User-Login` (`ts:<login>`), getrennt vom öffentlichen Eingang (FR-014). Lokal (Entwicklung): `local`.

## 5. Bremse

- **Je Quelle**: Fehlversuche der letzten 60 s werden gezählt. Der 5. Fehlversuch innerhalb einer Minute löst eine Sperre aus: Stufe 1 = 1 min, jede weitere Sperre doppelt so lang, höchstens 24 h (Stufe 12). Nach Ablauf der Sperre gibt es wieder bis zu 5 Versuche; der Zähler beginnt neu. Ein Erfolg setzt Stufe und Zähler zurück. **Annahme**: Bleibt eine Quelle nach dem Ende ihrer Sperre 24 h ohne Fehlversuch, fällt die Stufe ebenfalls auf 0. Damit schafft eine Quelle nach der ersten Sperre höchstens rund 60 Fehlversuche pro Tag (SC-004: ≤ 100).
- **Gesamtbremse**: Fehlversuche über den öffentlichen Eingang je Kalenderminute; ab 30 werden weitere öffentliche Login-Versuche bis zum Ende dieser Minute ohne Prüfung abgelehnt (FR-013). Tailnet und bestehende Sitzungen sind nie betroffen. Der Zeitpunkt der letzten Auslösung steht in `/health` (für `pocket-status`, FR-036).
- **Antwort**: `429 {"detail":"Zu viele Versuche, bitte später erneut"}` mit `Retry-After`, ohne Passwortprüfung (FR-015). Falsches Passwort: `401 {"detail":"Anmeldung fehlgeschlagen"}`.
- **Protokoll**: `WARNING Login fehlgeschlagen: eingang=öffentlich quelle=… versuche=n stufe=k`; Sperren und Gesamtbremse ebenfalls. Nie Passwort, Hash, Cookie oder CSRF-Token.
- **Speicher**: SQLite (`web_failures`, `web_locks`), damit ein Neustart keine Sperre aufhebt. Alte Fehlversuche (älter als 1 h) werden beim Schreiben gelöscht.
- **Aufheben**: `pocket-web-password --unlock` setzt `PDC_WEB_UNLOCK_AT=<jetzt>` und startet den Dienst neu; beim Start löscht der Server Fehlversuche und Sperren, wenn dieser Zeitpunkt neuer ist als der zuletzt angewandte (Tabelle `state`).

## 6. Sitzung, Cookie, CSRF

- **Sitzung**: 32 Byte aus `secrets.token_urlsafe`; gespeichert wird nur `sha256(geheimnis)`. Felder: Erstellzeit, Ablauf (fest, Standard 30 Tage, `PDC_WEB_SESSION_DAYS`), zuletzt genutzt, Eingang, Kennung des Passwort-Hashs (`sha256(hash)[:16]`). Eine Sitzung gilt nur am Eingang, an dem sie entstand, und nur für den Hash, mit dem sie entstand; ein neues Passwort macht sie also auch ohne Neustart ungültig.
- **Cookie**: je Eingang ein eigener Name, damit öffentliche und Tailnet-Sitzung im selben Browser nebeneinander bestehen (beide Eingänge haben denselben DNS-Namen, Cookies trennen nicht nach Port): `__Host-pdc-pub`, `__Host-pdc-ts`, `__Host-pdc-local`. Das Präfix `__Host-` erzwingt im Browser Secure, `Path=/` und kein `Domain` (FR-018). Attribute: `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=<Restlaufzeit>`. Bei jedem Login entsteht eine neue Kennung (FR-021).
- **Laufzeit geändert**: Beim Start kürzt der Server bestehende Sitzungen auf höchstens „jetzt + neue Laufzeit“ (Edge Case der Spec).
- **Widerruf**: Abmelden löscht genau diese Sitzung. „Alle beenden“: `PDC_WEB_SESSIONS_NOT_BEFORE=<jetzt>` in `server.env` und Neustart; der Server löscht beim Start alle älteren Sitzungen und lehnt sie auch zur Laufzeit ab. Offene Push-Verbindungen prüfen ihre Sitzung alle 2 s und enden bei Widerruf (FR-025), beim Neustart ohnehin.
- **Warum Widerruf über `server.env` statt direkt in der Datenbank**: Die Datenbank gehört dem Pocket-Benutzer; schreibt root hinein, können Dateien mit falschem Eigentümer entstehen. `server.env` verwaltet ohnehin root, und der Neustart trennt alle Verbindungen sofort.
- **CSRF** (FR-022), für jede verändernde Anfrage (`POST`, `PUT`, `PATCH`, `DELETE`) der Web-UI-Zone, einschließlich Login und Abmelden:
  1. `Sec-Fetch-Site` vorhanden → muss `same-origin` sein.
  2. `Origin` vorhanden → Host-Teil muss dem `Host` der Anfrage entsprechen (Tailscale lässt `Host` unverändert, Punkt 4).
  3. Kopfzeile `X-PDC-CSRF` Pflicht: beim Login der feste Wert `login` (eine eigene Kopfzeile erzwingt bei fremder Herkunft ein CORS-Preflight, das der Server nicht erlaubt; Formulare können sie nicht setzen), sonst das CSRF-Token der Sitzung `HMAC-SHA256(geheimnis, "csrf")`, das die UI über `GET /web/session` bekommt. Es wird nicht gespeichert, sondern bei jeder Anfrage aus dem Cookie abgeleitet.
- **Weitere Kopfzeilen der Web-UI-Zone** (FR-023): `Cache-Control: no-store`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`.
- **HTTPS**: Kommt ein Login über das Tailnet ohne `X-Forwarded-Proto: https` (Serve auf HTTP), lehnt der Server ihn mit 400 „HTTPS nötig“ ab; die Anmeldeseite sagt dasselbe, wenn `window.isSecureContext` fehlt. Lokal (`PDC_ALLOW_LOCAL=1`) behandeln Browser `http://localhost` als sicher; dort geht es.

## 7. Tailnet-Eingang

- Allowlist wie in Spec 007, dazu Sitzung (FR-027, FR-028): Login fehlt oder nicht freigegeben → 403, auch mit gültiger Sitzung. Erlaubter Login ohne Sitzung → Anmeldeseite.
- Die Geräte-API im Tailnet ist unverändert (Allowlist plus `X-Token`).
- Der Geräte-Token in der Web-UI entfällt (Abweichung von Spec 007, in der Spec festgehalten). Ein alter `pdc.token` im `localStorage` wird beim Start gelöscht.

## 8. Host

- **Schalter**: `POCKET_CONCIERGE_SERVER_FUNNEL=1` in `/etc/pocket-concierge/pocket-concierge.env` (Standard 0). Gewählt, weil dort schon `POCKET_CONCIERGE_SERVER`, `…_PORT` und `…_SERVE` stehen und `setup-host.sh` diese Datei liest; `server.env` ist die Konfiguration des Dienstes. Ports: `POCKET_CONCIERGE_SERVER_PUBLIC_PORT` (Standard privat + 1), `POCKET_CONCIERGE_SERVER_FUNNEL_PORT` (8443 oder 10000).
- **Unit**: `ExecStart=…/.venv/bin/python serve.py`, `Environment=PDC_PORT=@SERVER_PORT@`, `Environment=PDC_PUBLIC_PORT=@PUBLIC_PORT@` (leer, wenn Funnel aus: dann kein öffentlicher Socket).
- **Funnel einrichten** (nach `tailscale serve`), nur wenn alles stimmt: Schalter an, Hash in `server.env`, `CertDomains` vorhanden, Knotenfähigkeit `funnel` und `https` in `.Self.CapMap` (wie `ipn.NodeCanFunnel`). Dann `tailscale funnel --bg --yes --https=<funnel-port> http://127.0.0.1:<public-port>`. Ist genau dieser Eintrag schon da, passiert nichts (SC-008). Fehlt etwas, wird nichts Öffentliches eingerichtet, ein vorhandener Eintrag entfernt (`tailscale funnel --https=<port> off`) und die fehlende Voraussetzung genannt. Schalter aus → vorhandener Eintrag auf den öffentlichen Port wird entfernt.
- **Schutzprüfung** (FR-035, angepasst aus Spec 007): Gefährlich ist jeder Eintrag mit Funnel, dessen Handler auf den **privaten** Port zeigt (HTTP-Proxy oder TCP-Weiterleitung). Dann hält `setup-host.sh` den Dienst an und meldet es, wie bisher. Funnel auf den öffentlichen Port ist erlaubt.
- **set -e-Falle**: Alle neuen `$(…)`-Aufrufe mit Pipes haben einen Rückfall (`|| …`), Dateien werden nur gelesen, wenn sie da sind (`grep -s`, `[[ -r ]]`). Die bestehende `certs`-Zeile bekommt denselben Rückfall.
- **`pocket-web-password`**: Bash-Hülle, als root; Hash über `server/.venv/bin/python -I server/webauth.py hash`. Schreibt `server.env` atomar (Kopie, `mv`, 0600), ändert nur seine Zeilen und startet `pocket-server` mit `systemctl try-restart` neu (FR-011). Befehle siehe contracts/pocket-web-password.md.
- **Status**: `/health` bekommt `web` mit `password`, `public`, `sessions`, `locks`, `brake_last_hour` (keine Geheimnisse; erreichbar nur lokal und im Tailnet mit Allowlist). `pocket-status` zeigt das und den Funnel-Zustand aus `tailscale serve status --json` mit öffentlicher Adresse (nur Ausgabe im Terminal).

## 9. Tests

- **Server**: `TestClient(app, base_url="https://testserver:<port>")`; der Port in `base_url` landet in `scope["server"]` und wählt den Eingang. Quelle über `X-Forwarded-For`. Uhr: `main.WEB.now` per `monkeypatch`. Hash in den Tests mit niedrigen argon2-Parametern (schnell), Format identisch.
- **Host**: `host/tests/test-web-password.sh` mit Attrappen für `systemctl` und `curl`, einer Kopie von `server.env` und dem echten `webauth.py` (über `POCKET_WEB_PYTHON`, Standard `python3` mit argon2 aus der Testumgebung). `host/tests/test-funnel.sh` prüft die jq-Ausdrücke (gefährlich, eingerichtet, Fähigkeit) gegen Beispiel-JSON, ohne Tailscale. In CI installiert `host.yml` dafür `argon2-cffi`.
- **Lokal**: `server/.venv` (gitignored) mit `uv pip install -r requirements.txt -r requirements-dev.txt`.
