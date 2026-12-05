# Implementation Plan: Dateien in der Web-UI

**Spec**: [spec.md](spec.md) · **Branch**: `058-dateien`

## Bausteine

- `server/dateien.py` (neu, nur Standardbibliothek): `clean_name`, `resolve_dir`/`resolve_file` (Teile einzeln prüfen, keine Symlinks, `realpath` unter der Wurzel), `free_name` (Suffix), `Store` mit `list`, `begin_upload`/`finish_upload` (temporäre Datei, Hardlink, `0660`), `delete`, `mkdir`, `sweep` (alte `.part`), `notice_text`.
- `server/main.py`: Konfiguration `PDC_FILES_DIR`, `PDC_FILES_MAX_MB`, `PDC_FILES_MIN_FREE_MB`; Abhängigkeit `require_owner` (Sitzung, CSRF wie `require_session`, dazu Eigentümer); Endpunkte unter `/concierge/dateien/api/`; Seite und Skript in `WEB_FILES`/`WEB_PAGES`; Hinweis über `INBOX_CMD` im Hintergrund-Thread; Journal über Logger `pdc.dateien`; Startseite und Menü verlinken die Seite.
- `server/web/dateien.html`, `server/web/dateien.js` (neu): Liste, Drag&Drop, Auswahl, XHR mit Fortschritt, Löschen mit `confirm`, Ordner; Stil in `style.css`.
- `host/lib/frontdoor.py`: `--files-max-mb`; Location `= /concierge/dateien/api/hochladen` in beiden Zonen (Seite `concierge`, `auth_request`, Größe, `proxy_request_buffering off`, Zeitlimits); im gemeinsamen Eingang `client_max_body_size` auf die Grenze (die Zonen-Blöcke begrenzen selbst).
- `host/lib/dateien.sh` (neu): `files_settings`, `files_apply` (Gruppe, Mitgliedschaft, Verzeichnis `2770`, idempotent), `files_status`. `host/lib/frontdoor.sh`: Grenze an den Generator. `host/setup-host.sh`: Aufruf vor den Units, neue Platzhalter `@FILES_DIR@`, `@FILES_MAX_MB@`.
- `host/systemd/pocket-server.service`: `PDC_FILES_DIR`, `PDC_FILES_MAX_MB`; `host/systemd/pocket-role@.service`: `POCKET_FILES_DIR`.
- `host/templates/*/CLAUDE.md`: kurzer Abschnitt „Ablage für Dateien“ (gilt nur für neue Rollen).
- `server/requirements.txt`: `fastapi>=0.115` (Starlette mit `Range` in `FileResponse`), keine neue Abhängigkeit.

## Warum so

- **Dateisystem statt Broker/Drive** (ADR 84): Der Broker ist für Geheimnisse und kleine Antworten (5 MB) gebaut; Drive ist extern, nur lesend und aus. Eine gemeinsame Ablage auf dem Server ist das Einfachste, das Rollen ohne neues Werkzeug nutzen können (`ls`, `cp`).
- **Roher Strom statt Multipart:** keine neue Abhängigkeit, `Content-Length` ist die Dateigröße, Grenze und Speicherplatz lassen sich vor dem ersten Byte prüfen.
- **Hardlink statt `rename`:** `os.link` scheitert, wenn das Ziel existiert; so ist „nie überschreiben“ atomar, auch wenn eine Rolle gleichzeitig eine Datei gleichen Namens anlegt.

## Verfassungs-Check

- I (öffentlich): keine Namen, Hostnamen oder Inhalte; Pfad generisch. ✔
- III (robust): Upload-Abbruch hinterlässt nichts Sichtbares; Hinweis scheitert still ohne Folgen für die Ablage. ✔
- IV (Host idempotent): `files_apply` beliebig oft, `shellcheck`-sauber. ✔
- V (testbar): TestClient, Attrappe für `pocket-inbox`, kleine Grenze im Test, Host-Test mit Attrappen. ✔
- VI (sicher): nur Eigentümer, CSRF, keine Symlinks, Journal ohne Inhalte. ✔
- VII/VIII: arc42 5, 6, 7, 8, 9, 11, 12, 13 im selben PR, Diagramme als PlantUML-C4. ✔
