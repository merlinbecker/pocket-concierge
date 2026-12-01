# Fremdcode der Seite `/karten/`

Nur unverändert übernommene Dateien, lokal ausgeliefert (kein CDN zur Laufzeit). Spec 035.

## `qrcode.js` – QR Code Generator for JavaScript

| | |
| --- | --- |
| Projekt | qrcode-generator von Kazuhiko Arase |
| Version | 2.0.4 (npm, veröffentlicht 2025-08-07; Git-Tag `js2.0.4`, Commit `83b7e8fe3fddd3b0368dbafd6ce56995bd25e3c8`) |
| Lizenz | MIT, Text in [`LICENSE-qrcode-generator`](LICENSE-qrcode-generator) (aus dem Repo, Tag `js2.0.4`) |
| Datei | `dist/qrcode.js` aus dem npm-Paket, unverändert |
| Quelle | `https://registry.npmjs.org/qrcode-generator/-/qrcode-generator-2.0.4.tgz` |
| Paket | SHA-1 `e8b3f30922577eba52078aa9c0d5a2a74fe1fd94`, Integrität `sha512-mZSiP6RnbHl4xL2Ap5HfkjLnmxfKcPWpWe/c+5XxCuetEenqmNFf1FH/ftXPCtFG5/TDobjsjz6sSNL0Sr8Z9g==` (wie in der Registry angegeben, nachgerechnet) |
| SHA-256 `qrcode.js` | `79ec86f82856005b1c887905cfccfcfbec3821ca61c7fd5a952faa5f778f791c` (gleich mit `js/dist/qrcode.js` im GitHub-Repo, Tag `js2.0.4`) |

Prüfen: `sha256sum karten/pocket_karten/static/vendor/qrcode.js`. Der Test `karten/tests/js/r1qr.test.js` prüft den Hash ebenfalls und dekodiert das erzeugte Muster mit einem eigenen kleinen Leser (Formatinformation, Maske, Reed-Solomon-Prüfsummen).

Aktualisieren: neue Version per `curl` aus der Registry holen, Integrität gegen `https://registry.npmjs.org/qrcode-generator` prüfen, `dist/qrcode.js` hierher kopieren, Hash in dieser Datei und im Test anpassen.
