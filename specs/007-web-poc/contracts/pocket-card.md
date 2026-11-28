# Contract: `pocket-card`

```text
pocket-card --job <id> [datei|-]      Karte(n) als JSON aus Datei oder stdin an den Server
pocket-card --job <id> --text "…"     kurze Antwort als Textkarte
pocket-card [--job <id>] --check      Server erreichbar? (GET /health)
```

- JSON: eine Karte, eine Liste von Karten oder `{"cards":[…]}`. Der Server prüft und repariert; Unbrauchbares wird zur Textkarte.
- Ohne `--job` gilt die Karte als Nachricht des Concierge von sich aus (z. B. Erinnerung).
- `<id>`: `[A-Za-z0-9_-]{1,40}`.

Umgebung: `PDC_CARD_TOKEN`, `PDC_URL` (Standard `http://127.0.0.1:8000`); fehlen sie, liest `pocket-card` sie aus `POCKET_CARD_ENV` (Standard `/etc/pocket-concierge/card.env`), ohne die Datei als Shell auszuführen.

Exit-Codes: `0` angenommen, `2` falsche Eingabe (fehlende Job-ID, leerer Inhalt, unbekannte Option), `1` Server nicht erreichbar oder abgelehnt (Token, Konfiguration).

Ausgabe (Beispiel):

```text
$ pocket-card --job a1b2c3 --text "Erledigt, steht auf der Liste."
Karte angenommen (1)
```
