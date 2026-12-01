# Vertrag: Bild-Abruf PikPakFeeder → pocket-concierge (v1)

Gilt für beide Repos. pocket-concierge stellt den Endpunkt, der PikPakFeeder ruft ihn beim Kontakt eines Rahmens auf. Platzhalter: `<eingang>` = öffentlicher Eingang der Instanz (mit Port, falls nicht 443).

## Anfrage

```
GET https://<eingang>/geraet/v1/picpak/bild
Authorization: Bearer pkd_<Schlüssel>
If-None-Match: "<etag>"                    (optional, letztes erhaltenes ETag)
X-Next-Poll-Eta: 2026-12-02T13:35:00Z      (optional, nächste Weckzeit des Rahmens, ISO 8601 UTC)
User-Agent: PicPakFeeder/<version>
```

- Kein Körper, keine Query-Parameter. Der Schlüssel steht nie in der URL.
- `X-Next-Poll-Eta` = Zeitpunkt aus `NextWakeCalculator` (dieselbe Berechnung wie `X-Next-Wake-Seconds`), mit Pause.
- Timeouts im Feeder: Verbindung 2 s, gesamt 4 s. Keine Weiterleitungen folgen.

## Antworten

| Status | Kopfzeilen | Körper | Feeder tut |
| --- | --- | --- | --- |
| 200 | `Content-Type: image/png`, `ETag: "<sha256 hex>"`, `Cache-Control: no-store`, `X-PKK-Ansicht: morgen\|mittag\|abend` | PNG 400×300, nur Schwarz, Weiß, Rot, Gelb | Bild wie Push-Upload mit `dither=none` prüfen und in den Live-Bildplatz übernehmen; ETag merken |
| 304 | `ETag` | – | Live-Bildplatz unverändert |
| 204 | – | – | noch keine Karte: unverändert |
| 401 | `WWW-Authenticate: Bearer` | `{"error":"unauthorized"}` | unverändert; Status in der UI zeigen |
| 404 | – | – | Endpunkt aus (Schalter): unverändert |
| 429 | `Retry-After: <s>` | `{"error":"rate_limited"}` | unverändert; bis `Retry-After` nicht erneut fragen |
| 5xx, Timeout, Netzfehler, ungültiges Bild | – | – | unverändert (zuletzt geholtes Bild) |

Unverändert heißt immer: Der Rahmen bekommt das zuletzt geholte bzw. zuletzt per Push geladene Bild; seine Antwort (`ETag`, `X-Next-Wake-Seconds`) folgt den Regeln der Geräte-API des Feeders.

## Bedeutung

- **ETag** ist der SHA-256 des Bildes ohne Stempel „Stand HH:MM“. Gleiches ETag = gleicher Inhalt; der Stempel im Bild zeigt die Uhrzeit des letzten geänderten Bildes (Spec 036).
- **Ansicht**: aus der Abrufzeit; „abend“ (Abschluss mit Abendkarte), wenn jetzt ≥ Abschlusszeit oder wenn `X-Next-Poll-Eta` nach dem nächsten Tageswechsel (05:30) liegt und jetzt Phase „abend“ ist.
- Der Abruf zählt als Meldung des Rahmens: Der Server prüft dabei die Tageskarte und fordert fehlenden Inhalt höchstens einmal je Anlass beim Concierge an (spec.md FR-001 bis FR-005). Die Antwort wartet nie darauf.

## Grenzen

- pocket-concierge: höchstens 6 Anfragen je Minute und IP (Frontdoor), ein Rendern je Gerät und 30 s (innerhalb davon dieselbe Antwort).
- Feeder: höchstens ein Abruf je Rahmenkontakt; nach 429 erst nach `Retry-After`; nach Fehler frühestens beim nächsten Kontakt, mindestens 60 s Abstand.

## Konfiguration im Feeder (je Rahmen)

| Feld | Inhalt |
| --- | --- |
| URL | `https://<eingang>/geraet/v1/picpak/bild` (nur `https`) |
| Schlüssel | `pkd_…` vom Kartenverteiler (`/karten/`, „Abruf-Schlüssel ausstellen“); verschlüsselt in der DB, nur Hinweis auf die letzten 4 Zeichen sichtbar |
| Zustand (nur lesen) | letzter Abruf, Status, ETag-Anfang |

Ohne Quelle verhält sich der Rahmen wie bisher (Playlist bzw. Push).
