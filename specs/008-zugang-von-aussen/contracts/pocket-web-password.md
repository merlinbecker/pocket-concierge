# Contract: `pocket-web-password`

Als root (`sudo`). Ändert nur die eigenen Zeilen in `/etc/pocket-concierge/server.env` und startet `pocket-server` neu, wenn er läuft (`systemctl try-restart`).

| Aufruf | Wirkung | Ausgabe |
| --- | --- | --- |
| `pocket-web-password` | neues Zufallspasswort (24 Zeichen, vier Sechsergruppen), Hash schreiben, alle Sitzungen beenden | das Passwort **einmal** auf stdout, Hinweis auf den Passwort-Manager |
| `pocket-web-password --own` | eigenes Passwort zweimal ohne Echo; mindestens 20 Zeichen; sonst Abbruch ohne Änderung | Bestätigung |
| `pocket-web-password --logout-all` | `PDC_WEB_SESSIONS_NOT_BEFORE=<jetzt>` | Bestätigung |
| `pocket-web-password --unlock` | `PDC_WEB_UNLOCK_AT=<jetzt>` | Bestätigung |
| `pocket-web-password --status` | nichts | Passwort gesetzt ja/nein, Sitzungen, Sperren (aus `/health`); geht auch ohne root (dann nur `/health`) |

- Exit 0 bei Erfolg, 1 bei Fehler (kein root, Passwort zu kurz oder ungleich, Python-Umgebung fehlt), 2 bei unbekannter Option.
- Neues Passwort setzt immer auch `PDC_WEB_SESSIONS_NOT_BEFORE` (FR-026).
- Nie Klartext in Dateien, Argumenten oder Umgebung: Übergabe an `webauth.py hash` über stdin.
- Umgebung für Tests: `POCKET_CONCIERGE_SERVER_ENV` (Pfad zu `server.env`), `POCKET_WEB_PYTHON` (Python mit argon2), `POCKET_CARD_ENV` (für die URL von `/health`), `POCKET_WEB_PASSWORD_ROOT_OK=1` (Root-Prüfung in Tests überspringen).
