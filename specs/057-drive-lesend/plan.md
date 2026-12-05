# Implementation Plan: Google Drive nur lesend

**Spec**: [spec.md](spec.md) · **Branch**: `057-drive-lesend`

## Bausteine

- `host/lib/pocket_drived.py` (neu, Standardbibliothek, `python3 -I`): `Config.from_env` (Schalter `POCKET_CONCIERGE_DRIVE_*`, Pfade `PKD_*`), `identity_from_cgroup`/`identify` wie `broker/pocket_broker/peer.py`, `allowed`, `norm_path`, `read_credential` (Credential-Datei des Brokers, Pflichtfelder), `rclone_env`/`rclone_argv` (Remote `drive` nur aus `RCLONE_CONFIG_DRIVE_*`, `--config ""`), `classify`/`clean` (Fehler ohne Token), Klasse `Drive` (`ls`, `stat`, `get` mit Streaming, Zeitlimit per Timer, Semaphore, `status.json`), `Server` (`ThreadingMixIn` + `UnixStreamServer`, Socket 0666, Identität je Verbindung).
- `host/lib/pocket_drive.py` (neu) und `host/bin/pocket-drive`: Client `ls|get|status`, Ziel nur im Home, temporäre Datei, Hardlink ohne `--force`, Exit-Codes wie `pocket-secret` (69, 75, 77) plus 78 für fehlenden Zugang.
- `host/lib/drive.sh` (neu): `drive_settings`, `rclone_install` (Version 1.76.0, SHA-256 je Architektur, zip per Python entpackt, `/usr/local/lib/rclone/<version>/rclone`, Link `/usr/local/bin/rclone`), `drive_user`, `drive_apply`, `drive_status`.
- `host/systemd/pocket-drived.service` (neu): `User=pocket-drive`, RuntimeDirectory, Schutzfunktionen wie beim Broker, `EnvironmentFile` pocket-concierge.env.
- `host/lib/broker.sh`: `broker_deliver_targets` (pocket-drived nur mit Schalter). `host/setup-host.sh`: Abschnitt 7b nach dem Broker. `host/bin/pocket-status`: Zeile „Drive“.
- `broker/pocket_broker/static/{index.html,app.js}`: Vorlage „Google Drive nur lesend“ (Name `google-drive`, Dienst `pocket-drived`, Credential `drive`, Felder `TOKEN`, `ROOT_FOLDER_ID`, `CLIENT_ID`, `CLIENT_SECRET`). Kein Code im Broker-Kern.
- CI: `host.yml` ruft `test-drive.sh`; `broker.yml` reagiert auch auf `host/lib/pocket_drived.py`.

## Warum Abruf statt Mount

Siehe ADR 83 (arc42 Kapitel 9). Kurz: Ein Mount wäre bequemer (`cp`), aber er bräuchte FUSE mit `allow_other`, zeigte allen Rollen dauernd die Fernablage, ließe Prozesse bei Netzausfall hängen und legte einen VFS-Cache auf Platte. Der Abruf ist ausdrücklich, protokolliert, je Rolle prüfbar und endet nach dem Zeitlimit.

## Verfassungs-Check

- I (öffentlich): keine IDs, Tokens oder Namen; Anleitung nur mit Platzhaltern. ✔
- IV (Host idempotent): `drive_apply` beliebig oft, rclone nur bei anderer Prüfsumme neu, Schalter aus = Dienst aus. ✔
- V (testbar): gefälschtes rclone, Attrappen für curl/systemctl/useradd, kein Netz. ✔
- VI (Broker): Zugangsdaten nur über den Broker, Rollen sehen sie nie. ✔
- VII/VIII: arc42 5, 6, 7, 8, 9, 11, 15 im selben PR, Diagramme als PlantUML-C4. ✔
