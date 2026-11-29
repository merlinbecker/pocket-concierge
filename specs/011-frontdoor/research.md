# Research: Frontdoor für mehrere Webseiten mit gemeinsamem Login

Quellen: nginx-Doku (`ngx_http_auth_request_module`, `ngx_http_core_module`: `alias`, `try_files`, `disable_symlinks`, `limit_except`; `ngx_http_proxy_module`; WebSocket-Proxy), Caddy-Doku (`forward_auth`, Installation), Ubuntu-Paketarchiv (noble: `nginx` 1.24 mit `--with-http_auth_request_module`, geprüft mit `nginx -V` am 2026-11-29), Spec 008 research.md.

## 1. Technik: nginx mit `auth_request`

- **Entscheidung**: nginx aus dem Ubuntu-Hauptarchiv als eigene Instanz `pocket-frontdoor` (eigene Konfigurationsdatei, eigener systemd-Dienst, läuft als Pocket-Benutzer). Vor jeder Seite prüft `auth_request` die Sitzung über einen internen Unterauftrag an pocket-server (`GET /auth/check`). Die Anmelde-Logik bleibt in `server/webauth.py`.
- **Begründung**:
  - Im Ubuntu-Hauptarchiv, Sicherheitsupdates über `unattended-upgrades`; das Modul `auth_request` ist im Ubuntu-Paket enthalten.
  - Erprobt für statische Dateien (`sendfile`, ETag, Range), für SSE (`proxy_buffering off`) und WebSocket (`Upgrade`/`Connection`).
  - Klare Prüfung vor der Auslieferung: Antwortet die Prüfstelle nicht mit 2xx, liefert nginx nichts aus (401/403 werden weitergegeben, alles andere wird 500). Das ist fail-closed ohne eigene Logik.
  - `nginx -t` prüft eine erzeugte Konfiguration vor dem Übernehmen; ein Reload per `SIGHUP` übernimmt sie ohne Verbindungsabbruch, und bei Fehlern behält nginx die alte.
- **Verworfen**:
  - **Caddy** (`forward_auth`): gut, aber nicht im Ubuntu-Hauptarchiv (eigene Paketquelle oder Binärdatei, eigene Updates). Automatisches HTTPS brauchen wir nicht, TLS endet bei Tailscale.
  - **Python-Reverse-Proxy in pocket-server**: keine neue Abhängigkeit, aber statische Dateien, Range, WebSocket-Weiterleitung und Pfadsicherheit müssten wir selbst bauen und pflegen. Jede Seite hinge am Python-Prozess; ein Fehler dort träfe alle Seiten. Mehr eigener sicherheitskritischer Code.
  - **Systemweites nginx** (`/etc/nginx/sites-enabled`): würde die Konfiguration mit anderen Nutzungen mischen, läuft als `www-data` (kein Lesezugriff auf das Home des Pocket-Benutzers) und öffnet mit der Standardseite Port 80 an allen Schnittstellen.

## 2. Eingänge und Zonen

- **Ports** (alle an 127.0.0.1):
  - pocket-server privat 8000, öffentlich 8001 (wie Spec 008)
  - Frontdoor Tailnet **8080** (`POCKET_CONCIERGE_FRONTDOOR_PORT`), öffentlich **8081** (Port + 1)
  - `tailscale serve` 443 → 8080, Funnel 8443 → 8081
- **Zone am Listener**: Jeder Listener der Frontdoor ist ein eigener `server`-Block mit fester Zone. Der öffentliche Block leitet an pocket-server **8001** weiter, der Tailnet-Block an **8000**, auch für die Prüfstelle. pocket-server erkennt den Eingang also weiter am eigenen Socket (Spec 008, research.md 1); keine Kopfzeile entscheidet.
- **Zonen-Kopfzeile**: Die Frontdoor setzt `X-PDC-Zone: public` bzw. `tailnet` für alle Weiterleitungen (`proxy_set_header` überschreibt einen Wert von außen). Seiten können sie lesen. pocket-server behandelt eine Anfrage mit `X-PDC-Zone: public` im Zweifel als öffentlich und zählt die Kopfzeile als Weiterleitung (nie „lokal“).
- **Identität**: Im öffentlichen Block setzt die Frontdoor `Tailscale-User-Login`, `-Name`, `-Profile-Pic` und `Tailscale-Headers-Info` auf leer (nginx sendet leere Kopfzeilen nicht). Schreibweisen mit `_` verwirft nginx ohnehin (`underscores_in_headers off`); pocket-server entfernt sie zusätzlich.
- **Host und Herkunft**: `Host` wird mit `$http_host` (mit Port, z. B. `:8443`) weitergegeben, damit die Herkunftsprüfung aus Spec 008 (Origin gegen Host) passt. `X-Forwarded-For` und `X-Forwarded-Proto` gibt die Frontdoor unverändert von Tailscale weiter (nicht ergänzt), damit die Quelle für die Bremse die Absenderadresse bleibt.
- **Rückfall**: Läuft die Frontdoor nicht (erster Lauf, Paket fehlt, Konfiguration kaputt), zeigen Serve und Funnel wie bisher direkt auf 8000 bzw. 8001. pocket-server kann alle eigenen Pfade selbst bedienen; nur die weiteren Seiten fehlen.

## 3. Pfade

- **pocket-server bedient**: `/` (Startseite), `/login`, `/auth/*` (`login`, `logout`, `session`, `check`, Dateien der Anmeldeseite), `/concierge/` (UI), `/concierge/api/*` (bisher `/web/*`), `/concierge/gfx/*` (bisher `/web/gfx/*`), Geräte-API wie bisher.
- **Weiterleitungen** (308, erhalten Methode und Body): `/web/login|logout|session` → `/auth/…`, `/web/gfx/…` → `/concierge/gfx/…`, `/web/…` → `/concierge/api/…`, `/index.html` → `/concierge/`, `/login.html` → `/login`, `/app.js`, `/render.js`, `/style.css` → `/concierge/…`, `/concierge` → `/concierge/`.
- **Frontdoor**: `/<name>/` für Seiten; alles andere an pocket-server; 404 an der Frontdoor für `/internal/`, `/health`, `/auth/check`, jeden Pfad mit einem Segment, das mit `.` beginnt, und im öffentlichen Block für die Geräte-API.
- **Warum `/concierge/api/` statt `/concierge/web/`**: kürzer und eindeutig; die alten Pfade leiten weiter.

## 4. Prüfstelle `/auth/check`

- nginx-Unteraufträge sind immer `GET` ohne Body; die Frontdoor gibt `X-Original-Method` und `X-Original-URI` mit. Die Kopfzeilen des Browsers (Cookie, Origin, Sec-Fetch-Site) gehen mit.
- Antwort: **204** mit gültiger Sitzung der Zone (und im Tailnet erlaubtem Login, wie Spec 008); **401** ohne Sitzung; **403** bei fremdem Login im Tailnet oder bei verändernder Original-Methode aus fremder Herkunft (`same_origin` aus Spec 008).
- Ohne Sitzung leitet die Frontdoor bei Seitennavigation (`GET` und `Accept` enthält `text/html`) per 302 auf `/login?next=<Pfad>` weiter, sonst 401. `login.js` folgt `next` nur, wenn es mit genau einem `/` beginnt und kein `\` enthält.
- Die Prüfstelle selbst ist über die Frontdoor nicht direkt erreichbar (`location = /auth/check { return 404; }`), nur als interner Unterauftrag.
- Last: ein kurzer Aufruf je Anfrage an eine Seite (SQLite-Lookup per Hash). Für einen Nutzer ohne Bedeutung; Zwischenspeichern (`proxy_cache`) wäre möglich, verlängert aber eine widerrufene Sitzung und bleibt deshalb aus.

## 5. Statische Seiten

- `location /<name>/ { alias <ziel>/; … }` mit Schrägstrich an beiden Enden (sonst Pfadausbruch über `/<name>..`).
- `disable_symlinks on from=$document_root`: Symlinks unterhalb des Ordners werden nicht verfolgt. Das Ziel selbst wird beim Erzeugen mit `realpath` aufgelöst und gegen die erlaubte Wurzel geprüft.
- `autoindex off`, `limit_except GET { deny all; }` (GET schließt HEAD ein), `try_files $uri $uri/ /<name>/index.html` (SPA) bzw. `=404`.
- Dotfiles: Regex-Location `~ /\.` → 404 auf Server-Ebene (Regex vor Präfix), damit `/.git`, `/.env` und `.well-known` nirgends ausgeliefert werden.
- nginx normalisiert `..` und kodierte Punkte vor der Zuordnung; ein Ausbruch über `alias` ist mit den Schrägstrichen nicht möglich.
- Ohne SPA-Rückfall: eigene Location `= /<name>/` mit `index index.html`; die Präfix-Location hat dann nur `try_files $uri =404`, sodass `index.html` nur für `/<name>/` gilt.
- Zwischenspeicher: `Cache-Control` über `map $uri`: `private, no-cache` für alles (Browser prüft per ETag neu, gemeinsame Zwischenspeicher speichern nicht), `no-store` für `index.html` und Pfade mit `/` am Ende. Mit `always` auch für 404. Die Anmelde-Weiterleitung und 401 tragen `no-store`.
- Neu-Build: kein `open_file_cache`; nginx öffnet jede Datei je Anfrage neu über den Pfad, ein ersetzter Ordner gilt sofort. Das Ziel wird beim Anmelden aufgelöst; ist es selbst ein Symlink, der später umgehängt wird, gilt der alte Ordner bis `pocket-site add … --replace` (**Annahme**: der Build-Ordner ist ein echtes Verzeichnis, wie bei Vite).

## 6. Lokale Dienste

- `proxy_pass http://127.0.0.1:<port>` (Pfad unverändert, Dienst muss den Unterpfad kennen) oder mit `STRIP=1` `proxy_pass http://127.0.0.1:<port>/` (Präfix entfernt).
- `proxy_http_version 1.1`, `Upgrade`/`Connection` über `map $http_upgrade`, `proxy_buffering off`, `proxy_request_buffering off`, `proxy_read_timeout`/`proxy_send_timeout` 1 h.
- **Cookies**: Die Frontdoor entfernt `__Host-pdc-pub`, `__Host-pdc-ts` und `__Host-pdc-local` aus der Kopfzeile `Cookie` (zwei verkettete `map` mit Regex), damit ein Dienst kein Sitzungsgeheimnis sieht. Andere Cookies des Dienstes bleiben.
- `X-Forwarded-Prefix: /<name>` für Dienste, die ihren Unterpfad wissen wollen.

## 7. Sicherheits-Kopfzeilen und Protokoll

- Für alle Antworten (in jeder Location, weil `add_header` sonst nicht vererbt wird): `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `X-Frame-Options: DENY`; für Seiten zusätzlich `Content-Security-Policy: frame-ancestors 'none'` (schränkt nur das Einbetten ein, nicht die App). Im öffentlichen Block `Strict-Transport-Security: max-age=31536000`. Gleichnamige Kopfzeilen der Dienste und von pocket-server blendet die Frontdoor aus (`proxy_hide_header`), damit es keine Doppelungen gibt. Die vollständige CSP von pocket-server bleibt.
- `server_tokens off`, `client_max_body_size 10m`.
- Protokoll: eigenes Format `zeit zone methode $uri status bytes`, ohne Query-String (`$uri` statt `$request_uri`), ohne Cookies, ohne Adressen; auf dem Host an syslog (Journal), in Tests in eine Datei. Fehler nach stderr (Journal).

## 8. Konfiguration der Seiten

- Datei `/etc/pocket-concierge/sites.d/<name>.conf`, Zeilen `SCHLÜSSEL=wert`, wird **nie** von der Shell eingelesen (`source`), sondern vom Generator geparst. Schlüssel: `NAME`, `TITLE`, `TYPE` (`static`|`upstream`), `TARGET`, `ZONE` (`public`|`tailnet-only`, Standard `public`), `SPA` (0/1, Standard 1), `STRIP` (0/1, Standard 0).
- Reservierte Namen: `concierge login logout auth api web internal health rec task-text interaction inbox events assets gfx static index`.
- Ziel statisch: absoluter Pfad, nur `[A-Za-z0-9._/@+-]`, `realpath` muss existieren, ein Verzeichnis sein, echt unterhalb der erlaubten Wurzel liegen (Standard: Home des Pocket-Benutzers, `POCKET_CONCIERGE_SITES_ROOT`), kein Pfadteil zwischen Wurzel und Ziel beginnt mit `.`.
- Ziel Dienst: `http://127.0.0.1:<port>` oder `http://[::1]:<port>`, optional mit `/` am Ende, Port 1024–65535, nicht 8000/8001/8080/8081 bzw. die eingestellten Ports.
- Titel: bis 60 Zeichen, Steuerzeichen entfernt; erscheint nur in `sites.json` und HTML-maskiert auf der Startseite, nie in der nginx-Konfiguration.
- Generator: `host/lib/frontdoor.py` (nur Standardbibliothek, `python3 -I`), schreibt `nginx.conf` und `sites.json`. Ungültige Dateien werden mit Meldung übersprungen (FR-025).
- **Annahme**: Ein fehlender Build-Ordner beim Erzeugen gilt als ungültig (übersprungen, gemeldet); `pocket-site add` verlangt ihn.

## 9. Host

- **Paket**: `nginx` (zieht `nginx-common`). Vor der Erstinstallation `systemctl mask nginx.service`, damit die Standardseite nie auf Port 80 startet. Ist nginx schon installiert und nur die Standardseite aktiv, wird `nginx.service` deaktiviert; sonst nur ein Hinweis.
- **Dienst** `pocket-frontdoor.service`: `User=<pocket>`, `RuntimeDirectory=pocket-frontdoor` (pid, Temp-Ordner), `ExecStartPre=nginx -t`, `ExecStart=nginx -e stderr -c /etc/pocket-concierge/frontdoor/nginx.conf -g 'daemon off;'`, `ExecReload=kill -HUP $MAINPID`, `ProtectSystem=strict`, `ProtectHome=read-only`, `NoNewPrivileges`, `PrivateTmp`. `After=`/`Wants=pocket-server.service`.
- **Anwenden** (`host/lib/frontdoor.sh`, `frontdoor_apply`, von `setup-host.sh` und `pocket-site` genutzt): in einen Temp-Ordner erzeugen → `nginx -t -c <temp>` (als Pocket-Benutzer mit eigenem Prefix) → bei Erfolg atomar nach `/etc/pocket-concierge/frontdoor/` verschieben → Dienst neu laden bzw. starten; bei Fehler alte Dateien behalten und warnen.
- **set -e-Falle**: keine Pipes in `$(…)` auf möglicherweise fehlende Dateien; Ausgaben des Generators über Temp-Dateien, Rückfälle mit `|| true`.
- **Funnel**: `funnel_unsafe` prüft beide privaten Ports (8000 und 8080). `setup_funnel` richtet 8443 → 8081 ein (bzw. 8001 im Rückfall). Ein alter Eintrag 8443 → 8001 wird ersetzt.
- **pocket-status**: `systemctl is-active pocket-frontdoor`, Seiten aus `sites.json` (Name, Typ, Zone, ohne Ziel).

## 10. Tests

- **pytest Server** (`server/tests/test_frontdoor.py`): `/auth/check` je Zone, ohne/mit Sitzung, fremder Login, CSRF bei verändernder Original-Methode, Zonen-Kopfzeile gefälscht; Startseite (Filter nach Zone, Maskierung); Weiterleitungen der alten Pfade; `/login`; `next`.
- **pytest Generator** (`host/tests/test_frontdoor_generator.py`): gültige Seiten, ungültige Namen, reservierte Namen, Dateiname ≠ Name, Traversal, Symlink nach draußen, Dotordner, Wurzel selbst, Upstream-Ziele, Ports, Zeichen für Konfig-Einschleusung, Zonen, erzeugte Konfiguration enthält bzw. enthält nicht die Seiten je Block. Wenn `nginx` vorhanden ist: `nginx -t` gegen die erzeugte Datei.
- **Shell** (`host/tests/test-pocket-site.sh`): Attrappen für `systemctl` und `nginx`, `POCKET_SITE_ALLOW_NONROOT=1` nur für Tests.
- **Integration in CI** (`host/tests/frontdoor_integration.sh`): nginx aus dem Runner, pocket-server mit `PDC_AGENT=echo`, Test-Dienst (`python -m http.server`), Login über die Frontdoor, statische Seite, Dienst, Abmelden, öffentliche Zone ohne `/internal` und ohne `tailnet-only`.
- Lokal ohne Root: nginx-Binärdatei per `apt-get download` + `dpkg -x` in einen Temp-Ordner (keine Installation).
