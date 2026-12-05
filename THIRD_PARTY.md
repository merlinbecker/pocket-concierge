# Fremde Teile und ihre Lizenzen

Eigener Code, Doku und Assets dieses Repos stehen unter der MIT-Lizenz (siehe [LICENSE](LICENSE)), auch die Tilemaps `pocket` und `std` unter `assets/tilemap/` und das HansDither-Projekt unter `assets/hansdither/`. Ausgenommen sind die folgenden Teile; ihre Hinweise bleiben erhalten.

| Teil | Ort | Lizenz | Hinweis |
| --- | --- | --- | --- |
| Bitmap-Schrift pocket-8x16 (aus Terminus abgeleitet) | `assets/fonts/` | SIL Open Font License 1.1 | [`assets/fonts/LICENSE-OFL.txt`](assets/fonts/LICENSE-OFL.txt); die Zeichen dieser Schrift in der Tilemap `pocket` bleiben unter OFL 1.1 |
| libopus 1.5.2 (im Playdate-Build, Quelltext lädt die CI) | Submodul `playdate/kern` | BSD-3-Clause | [`docs/third-party/libopus.md`](docs/third-party/libopus.md) |
| qrcode-generator | `karten/pocket_karten/static/vendor/` | MIT | [`LICENSE-qrcode-generator`](karten/pocket_karten/static/vendor/LICENSE-qrcode-generator) |
| rclone 1.76.0 (nur auf dem Server, mit `POCKET_CONCIERGE_DRIVE=1`; lädt `host/lib/drive.sh` mit Prüfsumme) | nicht im Repo, `/usr/local/lib/rclone/` | MIT | [`docs/third-party/rclone.md`](docs/third-party/rclone.md) |
| C4-PlantUML (nur Werkzeug für die Doku) | `tools/plantuml/c4/` | MIT | [`tools/plantuml/c4/LICENSE`](tools/plantuml/c4/LICENSE) |

Python-Abhängigkeiten (`server/requirements*.txt`, nicht im Repo) und Werkzeuge der CI (PlantUML in der MIT-Variante, Playdate SDK) werden nicht mit ausgeliefert. Alle genannten Lizenzen sind mit MIT verträglich.
