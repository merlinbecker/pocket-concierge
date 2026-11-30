# Schnittstelle: Karte als Bild (Profil picpak-400x300)

## Endpunkt

```
GET /internal/render/picpak?key=<Kartenschlüssel>
GET /internal/render/picpak-400x300?key=<Kartenschlüssel>
X-Card-Token: <PDC_CARD_TOKEN>
```

- Nur von 127.0.0.1 bzw. ::1, ohne Weiterleitungs-Kopfzeilen (wie `/internal/cards`); aus dem Tailnet 403, öffentlich 404.
- `key` optional, Muster `[A-Za-z0-9_.:-]{1,64}`; fehlt er, gilt `heute-<heutiges Datum, Ortszeit des Servers>`.
- Antwort 200: `image/png`, 400×300, 1 Bit (Graustufen, Bittiefe 1), `Cache-Control: no-store`, Kopfzeile `X-PDC-Card: <seq>`.
- 400 ungültiger Schlüssel, 403 Token oder Herkunft, 404 keine Karte mit diesem Schlüssel bzw. unbekanntes Profil, 503 Pillow fehlt.

## CLI

```
server/.venv/bin/python server/picpak.py --card <datei.json|-> -o <out.png> [--profile picpak-400x300]
server/.venv/bin/python server/picpak.py --update-fixtures
```

Die Karte wird wie bei `POST /internal/cards` geprüft (erste Karte der Sendung). Exit 0 bei Erfolg, 2 bei falschen Argumenten oder unlesbarer Datei.

## Upload zum Bilderrahmen (nicht Teil dieser Spec)

Kommt über den Rechte-Broker (Spec 005): Der Broker holt das PNG über den Endpunkt und schickt es per `PUT` mit `Authorization: Bearer <Token des Bilderrahmen-Dienstes>` an dessen Upload-Endpunkt. Token und Adresse liegen nur beim Broker, nie im Repo.
