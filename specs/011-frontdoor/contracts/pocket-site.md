# Contract: `pocket-site`

Nur als root (`sudo`). Liest `/etc/pocket-concierge/pocket-concierge.env` für Benutzer und Ports.

```text
pocket-site add <name> --static <ordner> [--title <titel>] [--zone public|tailnet-only] [--no-spa] [--replace]
pocket-site add <name> --upstream http://127.0.0.1:<port> [--title <titel>] [--zone …] [--strip] [--replace]
pocket-site list
pocket-site remove <name>
pocket-site check
```

| Befehl | Wirkung | Exit |
| --- | --- | --- |
| `add` | prüft die Angaben (data-model.md), schreibt `sites.d/<name>.conf` (0644, root), wendet an (Konfiguration erzeugen, `nginx -t`, übernehmen, Frontdoor neu laden) | 0 ok; 2 ungültige Angaben (nichts geändert); 3 Name vergeben ohne `--replace`; 4 Konfiguration fehlerhaft (Seitendatei zurückgenommen, alte Konfiguration aktiv) |
| `list` | Tabelle: Name, Typ, Zone, Titel, Ziel, gültig/ungültig | 0 |
| `remove` | löscht `sites.d/<name>.conf`, wendet an | 0; 2 unbekannt |
| `check` | prüft alle Dateien und die erzeugte Konfiguration mit `nginx -t`, ändert nichts | 0 alles gültig; 1 sonst |

Umgebung (nur für Tests und Sonderfälle): `POCKET_SITES_DIR`, `POCKET_FRONTDOOR_DIR`, `POCKET_FRONTDOOR_NGINX`, `POCKET_FRONTDOOR_PYTHON`, `POCKET_SITE_ALLOW_NONROOT=1`.
