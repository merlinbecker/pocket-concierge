# Befehl `pocket-web-login` (Spec 015, Teil B, zurückgestellt)

> Entwurf. Wird nach Spec 005 neu gefasst: Die Zugangsdaten liefert der Broker, `check` prüft dann die vom Broker bereitgestellte Credential-Datei statt einer per SSH angelegten.

Nur als root (außer `status`). Gibt nie Client-ID, Secret oder Konto-ID aus.

| Aufruf | Wirkung |
| --- | --- |
| `pocket-web-login status` | Modus, Datei (vorhanden, Eigentümer, Rechte, Variablen, ID numerisch), Drop-in, Adresse für den Rückruf, Stand laut Server (aktiver Modus, letzte GitHub-Anmeldung je Zone mit 2FA-Angabe, Sitzungen). |
| `pocket-web-login check` | Prüft die Datei (Exit 1 bei Fehler). Ist sie gültig und noch nicht übernommen, legt es das Drop-in an und startet pocket-server neu (Modus dann `both`, falls nicht anders gesetzt). |
| `pocket-web-login switch both` | Datei muss gültig sein; Drop-in, `PDC_WEB_LOGIN_MODE=both`, Neustart. |
| `pocket-web-login switch github [--force]` | Datei gültig und erfolgreiche GitHub-Anmeldung in den letzten 24 h (ohne `--force`); dann `PDC_WEB_LOGIN_MODE=github`, Passwort-Hash entfernt, Neustart; Passwort-Sitzungen enden. |
| `pocket-web-login switch password` | Nur mit gesetztem Passwort-Hash; `PDC_WEB_LOGIN_MODE=password`, Neustart; GitHub-Sitzungen enden. |
| `pocket-web-login emergency` | Einmal-Link (10 min, einmal, nur Tailnet/lokal), gespeichert nur als SHA-256. |
| `pocket-web-login logout-all` | alle Sitzungen beider Zonen beenden. |
