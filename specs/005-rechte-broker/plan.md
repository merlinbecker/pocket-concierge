# Implementation Plan: Rechte-Broker (MVP)

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-rechte-broker/spec.md`, Recherche [research.md](research.md) (Abschnitte 9 bis 17), Vorgaben des Nutzers vom 2026-11-30 (spec.md, „Vorgaben für das MVP“).

## Summary

Ein eigener Dienst `pocket-broker` (Systemnutzer `pocket-broker`, FastAPI plus Standardbibliothek) steht vor einem selbst gehosteten **OpenBao** (Systemnutzer `openbao`, nur Unix-Socket, `pebbledb`, Shamir 1 von 1). Geheimniswerte liegen nur in OpenBao (KV v2 unter `pocket/`); Metadaten, Ziel-Bindung, Anfragen, Freigaben, Passkeys und ein verkettetes Protokoll in SQLite des Brokers.

- **Rollen** sprechen über `/run/pocket-broker/role.sock` (`pocket-secret request | list | status | http`). Der Broker erkennt sie per `SO_PEERCRED` und cgroup `pocket-role@<name>`, prüft die Freigabe, setzt das Token per Header-Schablone ein, führt den Request aus und gibt die bereinigte Antwort zurück.
- **Der Nutzer** bedient alles auf `/broker/` (Frontdoor, nur Tailnet): OpenBao initialisieren (Schlüssel einmal anzeigen), ersten Passkey im Einrichtungsmodus, Geheimnisse eintragen (nur schreibend), Anfragen freigeben, Freigaben entziehen, „Alles sperren“, entsperren, Protokoll.
- **Systemdienste** bekommen Dienst-Zugänge als Credential-Datei 0600 (z. B. `pocket-server/github-oauth` für Spec 015 Teil B) über einen root-Spool.
- **Hinweise** an den Concierge (Anfrage, versiegelt, entsperrt, erster Passkey) gehen ohne Geheimnisse über denselben Spool per `pocket-inbox`.
- `setup-host.sh` installiert alles idempotent; ohne weitere Konfiguration läuft der Broker, OpenBao ist installiert, aber uninitialisiert.

## Technical Context

**Language/Version**: Python 3.11+ (Broker, CLI), Bash 5 (Host), JavaScript ES2020 ohne Build (Seite)

**Primary Dependencies**: FastAPI, uvicorn, httpx (wie pocket-server), **neu**: `webauthn` (py_webauthn 3.x, BSD-3-Clause; bringt `cryptography`, `cbor2`, `pyOpenSSL`, `pyasn1`, `pyasn1-modules`), **OpenBao 2.7.3** (MPL-2.0, Binärdatei). `pocket-secret` nur Standardbibliothek.

**Storage**: OpenBao `pebbledb` (`/var/lib/openbao/data`), SQLite `/var/lib/pocket-broker/broker.db` (WAL, `secure_delete`), Spool `/var/lib/pocket-broker/{outbox,notify}`, Statusdatei `/run/pocket-broker/status.json`.

**Testing**: pytest mit Attrappen (OpenBao als `FakeVault`, WebAuthn gemockt, `httpx.MockTransport`, Bilderrahmen-Dienst als echter HTTP-Server auf 127.0.0.1, echter Rollen-Socket mit gemockter Erkennung); **echtes OpenBao** in der CI (Server-Modus mit der Host-Konfiguration, Binärdatei wie auf dem Host geprüft); Host-Tests in Bash mit Attrappen (`curl`, `systemctl`, `systemd-creds`, `runuser`, eigener GPG-Schlüssel); nginx-Integrationstest mit Broker hinter der Frontdoor; `systemd-analyze verify`; shellcheck.

**Target Platform**: Ubuntu 24.04 mit systemd ≥ 254 (`ImportCredential=`), amd64 oder arm64

**Project Type**: Dienst mit Web-Seite plus Host-Werkzeuge

**Performance Goals**: Proxy-Overhead vernachlässigbar gegen den Upload; Zeitlimit 60 s, Upload bis 20 MB, Antwort bis 5 MB

**Constraints**: kein Geheimniswert und kein Unseal-Schlüssel in Protokoll, Journal, SQLite, Spool-Hinweisen, Antworten an Rollen; fail-closed bei versiegelt, unbekannter Rolle, fehlender Freigabe

**Scale/Scope**: ein Nutzer, wenige Rollen, Dutzende Geheimnisse

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Keine Hostnamen, Logins, Rahmen-IDs im Repo. Logins kommen aus `server.env` in `broker.env`, Geheimnisse nur über die Seite. Tests mit `example.invalid`, Testtoken ohne echtes Präfix. Der externe Dienst heißt nur „Bilderrahmen-Dienst“. ✅ |
| II. Dünner Client | Nicht betroffen. ✅ |
| III. Robust | Broker-Ausfall: Rollen laufen weiter, `pocket-secret` endet mit 69; versiegelt: 75 und `--wait`; nie gepuffert. ✅ |
| IV. Host idempotent | `setup_broker` beliebig oft: Nutzer, Binärdatei (nur bei neuer Prüfsumme), Konfiguration (nur bei Änderung), Venv (nur bei geänderten Anforderungen); Download-Fehler halten das Setup nicht an; shellcheck sauber. ✅ |
| V. Testbar | Alles ohne echte Dienste und ohne root prüfbar; echtes OpenBao optional (CI). ✅ |
| VI. Sicher | Eigene Kennungen, Unix-Sockets, systemd-Härtung, Passkey-Step-up, Ziel-Bindung, Bereinigung, Hash-Kette. Neue Abhängigkeiten nur die in FR-036 genannten. ✅ |
| VII. arc42 aktuell | Kapitel 3, 5, 6, 7, 8, 9, 10, 11, 12, 13 im selben Zug. ✅ |

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 3 Kontext | OpenBao lokal; externe Dienste mit Geheimnis nur über den Broker (Bilderrahmen-Dienst) |
| 5 Bausteine | `broker/` (core, store, vault, proxy, peer, passkey, web, roleapi), `pocket-secret`, `pocket-broker`, `host/lib/broker.sh` |
| 6 Laufzeit | Einrichtung, Anfrage/Freigabe, stellvertretender Request, Neustart/Entsperren, Systemdienst-Freigabe |
| 7 Verteilung | `openbao.service`, `pocket-broker.service`, `pocket-broker-spool.path`, Sockets, Nutzer, `/broker/` in der Frontdoor |
| 8 Konzepte | Sicherheit: Rechte-Broker, Einrichtungsmodus, Step-up, Siegel, Grenze bis H1 |
| 9 ADR | ADR 37 und 38 auf „gebaut (MVP)“; neu ADR 41 (Einrichtung in der UI, Einrichtungsmodus für den ersten Passkey), ADR 42 (root-Spool für Hinweise und Systemdienst-Freigaben) |
| 10 Qualität | Token nie bei der Rolle, Entzug sofort, Broker-Ausfall |
| 11 Risiken | sudo bis H1, Einrichtungsfenster, Verlust des Unseal-Schlüssels |
| 12 Meilensteine | Rechte-Broker MVP gebaut |
| 13 Offene Fragen | Auto-Unseal, E4, Upload-Dienst für den Bilderrahmen, 015 Teil B |

## Entwurf

### 1. Prozesse, Kennungen, Sockets

```text
Browser ─HTTPS─▶ tailscale serve ─▶ Frontdoor (nginx, 127.0.0.1:8080, Tailnet-Zone)
                                      │ auth_request → pocket-server /auth/check (Sitzung, CSRF-Herkunft)
                                      └─ /broker/ ─▶ unix:/run/pocket-broker/web.sock ─┐
Rolle (pocket-role@x) ─ pocket-secret ─▶ unix:/run/pocket-broker/role.sock ────────────┤ pocket-broker (Nutzer pocket-broker)
                                                                                        │   SQLite /var/lib/pocket-broker
                                                                                        ├─▶ unix:/run/openbao/openbao.sock ─▶ OpenBao (Nutzer openbao, kein Netz)
                                                                                        └─▶ HTTPS zum gebundenen Ziel (Bilderrahmen-Dienst)
pocket-broker ─ Spool (outbox/, notify/) ─▶ pocket-broker-spool.path ─▶ pocket-broker spool (root)
      ├─ notify/*.txt → runuser <agent> pocket-inbox --to concierge --from broker
      ├─ outbox/pocket-broker--openbao-approle → systemd-creds encrypt → /etc/credstore.encrypted/
      └─ outbox/<dienst>--<name> → /etc/pocket-concierge/credentials/<dienst>/<name> (0600, Dienstnutzer)
```

- Der Public-Block der Frontdoor liefert `/broker` immer 404; `broker` ist ein reservierter Seitenname. Der Body bleibt im nginx-Speicher (`client_body_buffer_size 1m`).
- Beide Sockets 0666: Wer was darf, entscheidet der Broker (Rollen-Socket per `SO_PEERCRED`, Web-Socket per Frontdoor-Kopfzeilen und Passkey). Grenze bis H1 siehe spec.md.

### 2. Broker (`broker/pocket_broker/`)

- `core.Broker`: Regeln (Anfragen ≤ 10 offen, 7 Tage; Freigaben mit Ende; Sperre; Rate-Limit 60/min je Freigabe; Ziel-Bindung vor Tresorzugriff; Hinweise; Auslieferung; Siegel-Episoden je `boot_id`; Bremse beim Entsperren 5/15 min).
- `vault.OpenBao`: `sys/seal-status`, `sys/init`, `sys/unseal`, Einrichtung mit Root-Token (KV v2 `pocket/`, Audit `file`, AppRole, Policy nur `pocket/*`, Widerruf), AppRole-Login, KV lesen/schreiben/löschen; Token nur im Speicher, bei 403 einmal neu anmelden.
- `proxy`: Basis-URL nur `https` (Tests `http://127.0.0.1`), Muster mit `{attr}`, `*`, `**`; keine Weiterleitungen; verbotene Kopfzeilen; Bereinigung (Wert, URL- und Base64-Kodierung, Präfix-Muster), Kürzen ohne angeschnittenen Wert.
- `peer`: `SO_PEERCRED` → `/proc/<pid>/cgroup` → `rolle:<name>` | `dienst:<unit>` | `admin` | `nutzer:<uid>`; Startzeit vor/nach gegen PID-Wiederverwendung.
- `web`: Gate (Zone tailnet, Login-Allowlist, eigenes Cookie `__Host-pkb`, CSRF-Kopfzeile `X-PKB-CSRF`), Step-up 15 min je Broker-Sitzung, Passkeys (py_webauthn, Nutzerprüfung Pflicht, RP-ID beim ersten Passkey festgehalten).
- `roleapi`: `http.server` am Unix-Socket, eine Anfrage je Verbindung, keine Zugriffsprotokolle.
- `serve`: beide Sockets, Hintergrund alle 30 s (`tick`: Abläufe, Siegel-Hinweis, Statusdatei, tägliches Kürzen des Protokolls mit Anker).

### 3. Host

- `host/lib/broker.sh`: `broker_settings`, `openbao_install` (tar.gz, GPG-Signatur von `checksums.txt` mit Schlüssel aus dem Repo und festem Fingerabdruck, festgelegte SHA-256), `openbao_config`, `broker_env`, `broker_users`, `broker_venv`, `setup_broker`, `broker_status_line`.
- Units: `openbao.service` (Type=notify, `PrivateNetwork`, `RestrictAddressFamilies=AF_UNIX`, `MemorySwapMax=0`, `LimitCORE=0`, `ProtectSystem=strict` …), `pocket-broker.service` (`ImportCredential=pocket-broker.openbao-approle`, Härtung), `pocket-broker-spool.path/.service`.
- `host/bin/pocket-broker` (status, spool, lock, seal, passkey-reset, reset-vault), `host/bin/pocket-secret` (→ `host/lib/pocket_secret.py`), `pocket-status` mit Broker-Zeile.
- Frontdoor: `--broker-socket`, `/broker/` nur im Tailnet-Block, Eintrag „Rechte-Broker“ in `sites.json` für die Startseite.
- Schalter: `POCKET_CONCIERGE_BROKER` (Standard 1), `POCKET_OPENBAO_VERSION`/`_SHA256`, `POCKET_CONCIERGE_BROKER_SETUP_MODE`, `POCKET_CONCIERGE_BROKER_DELIVER`.

### 4. Was beim `pocket-update` passiert

1. Nutzer und Gruppe `pocket-broker`, Nutzer `openbao` (Mitglied von `pocket-broker`).
2. Download von OpenBao 2.7.3 (`tar.gz`, `checksums.txt`, `.gpgsig`) von GitHub, Prüfung, Installation nach `/usr/local/lib/openbao/2.7.3/bao`, Link `/usr/local/bin/bao`. Scheitert das: Warnung, Broker läuft ohne Tresor.
3. `/etc/openbao/openbao.hcl`, `/etc/pocket-concierge/broker.env`, Venv `broker/.venv`.
4. Dienste `openbao`, `pocket-broker`, `pocket-broker-spool.path` an; Frontdoor mit `/broker/` (Tailnet).
5. Kein TCP-Port neu; neue Sockets `/run/openbao/openbao.sock`, `/run/pocket-broker/{role,web}.sock`.

## Complexity Tracking

| Abweichung | Warum nötig | Einfachere Alternative verworfen, weil |
| --- | --- | --- |
| Zweiter HTTP-Server (Standardbibliothek) neben uvicorn | Identität hängt an der Verbindung (`SO_PEERCRED`), uvicorn reicht den Socket nicht durch | Rolle als Kopfzeile angeben lassen: fälschbar (FR-014) |
| root-Spool | Broker darf unter eigener Kennung keine Dateien für andere Nutzer schreiben; Inboxen gehören der Rollen-Kennung | Broker als root: widerspricht E1 |
