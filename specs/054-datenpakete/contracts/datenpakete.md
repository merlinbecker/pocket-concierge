# Vertrag: Datenpakete für Apps (v1)

Für Entwickler einer App, die statische Dateien von einer Pocket-Concierge-Instanz holt (z. B. eine weitere Playdate-App). Platzhalter: `<eingang>` = Adresse der Instanz (öffentlicher Eingang mit Port, falls nicht 443, oder Adresse im Tailnet), `<paket>` und `<pfad>` = vom Eigentümer der Instanz vergebener Paketname und Dateipfad darin. Welche Pakete es gibt, legt nur die Instanz fest; im Code der App stehen höchstens Vorgaben, die der Nutzer ändern kann.

## 1. Koppeln

Wie die Gerätecode-Kopplung des Playdate (Spec 037, `specs/023-kartenverteiler/contracts/geraete-api.md`), mit Art `app`:

```
POST https://<eingang>/geraet/v1/kopplung            {"art": "app", "name": "<Name der App>"}
→ 200 {"kopplung": "<geheim>", "code": "ABCD2345", "ablauf": 600, "intervall": 5}
POST https://<eingang>/geraet/v1/kopplung/abholen    {"kopplung": "<geheim>"}   alle `intervall` Sekunden
→ 202 (wartet), 200 {"schluessel": "pkd_…", "geraet": "…", "name": "…"} (genau einmal), 410 (abgelaufen: neu starten)
```

Die App zeigt den Code; der Eigentümer bestätigt ihn auf `/karten/` mit der Art „Weitere App (nur Datenpakete)“. Den Schlüssel `pkd_…` speichert die App nur auf dem Gerät. Ein Gerät der Art `app` bekommt keine Karten.

## 2. Anfrage

```
GET  https://<eingang>/geraet/v1/paket/<paket>/<pfad>
HEAD https://<eingang>/geraet/v1/paket/<paket>/<pfad>
X-Token: pkd_<Schlüssel>
If-None-Match: "<etag>"          (optional, zuletzt erhaltener ETag dieser Datei)
Range: bytes=<a>-<b>             (optional, Spec 055: ein Bereich; auch <a>- und -<n>)
If-Range: "<etag>"               (optional, Spec 055: Bereich nur, wenn die Datei noch diese Fassung ist)
```

- `<paket>`: `[a-z0-9-]{1,32}`. `<pfad>`: relativ, Teile mit `/` getrennt, höchstens 16 Ebenen und 512 Zeichen; kein Teil leer oder mit `.` am Anfang. Sonderzeichen prozentkodiert.
- Endungen: `.json` (`application/json`), `.txt` (`text/plain; charset=utf-8`), `.png` (`image/png`), `.pdi` und `.bin` (`application/octet-stream`). Andere Endungen gibt es nicht.
- Kein Körper, keine Query-Parameter. Der Schlüssel steht nie in der URL. Keine Verzeichnislisten: die App kennt ihre Dateien (z. B. aus einer Index-Datei im Paket).

## 3. Antworten

| Status | Kopfzeilen | Körper | App tut |
| --- | --- | --- | --- |
| 200 | `Content-Type` nach Endung, `ETag: "<32 hex>"` (stark), `Cache-Control: no-cache`, `Content-Length` | Datei (bei HEAD leer) | Datei und ETag speichern |
| 206 | wie 200, dazu `Content-Range: bytes <a>-<b>/<gesamt>`; `Content-Length` des Teils | Teil der Datei | Teile zusammensetzen, Länge gegen `<gesamt>` prüfen |
| 304 | `ETag`, `Cache-Control: no-cache` | – | gespeicherte Fassung nutzen |
| 416 | `Content-Range: bytes */<gesamt>` | – | Bereich liegt hinter dem Ende |
| 401 | `WWW-Authenticate: X-Token` | `{"error":"unauthorized"}` | Schlüssel fehlt, ist falsch oder das Gerät gesperrt: neu koppeln anbieten |
| 403 | – | `{"error":"forbidden"}` | Art des Geräts darf keine Pakete holen (Einstellung der Instanz) |
| 404 | – | `{"error":"not_found"}` oder leer | Funktion aus, Paket oder Datei unbekannt, Datei zu groß: gespeicherte Fassung behalten |
| 429 | – | – | Bremse der Instanz: später erneut, nicht sofort wiederholen |
| 5xx, Timeout, Netzfehler | – | – | gespeicherte Fassung behalten, später erneut |

Reihenfolge der Prüfung: Funktion aus (404) → Schlüssel (401) → Art (403) → Paket und Datei (404).

## 4. Abgleich mit ETag

1. Erster Abruf: `GET` ohne `If-None-Match` → 200, Datei und `ETag` speichern.
2. Jeder weitere Abruf: `GET` mit `If-None-Match: <gespeicherter ETag>` → 304 (unverändert, kein Körper) oder 200 mit neuem Inhalt und neuem ETag.
3. Der ETag ist ein Hash über den Inhalt: gleicher Inhalt ergibt denselben ETag, auch nach einem neuen Build. `Cache-Control: no-cache` heißt: speichern erlaubt, vor Gebrauch nachfragen, wenn die App aktuell sein will.

Empfehlung: eine kleine Index-Datei (z. B. `index.json` mit Dateinamen und Versionen) zuerst abgleichen und nur bei 200 die übrigen Dateien prüfen. Eine gehaltene Verbindung (Keep-alive) spart bei vielen kleinen Dateien Zeit.

## 4a. Teilabruf (Spec 055)

Jede Antwort trägt `Accept-Ranges: bytes`. Mit `Range: bytes=a-b` kommt nur dieser Teil (206); `If-None-Match` geht vor (304). Mehrere Bereiche oder andere Einheiten werden ignoriert (200, ganze Datei). Passt `If-Range` nicht zum aktuellen ETag, kommt die ganze neue Datei mit 200. So kann ein Gerät, das große Antworten nicht sicher empfängt, eine Datei in kleinen Teilen über eine gehaltene Verbindung holen.

## 5. Grenzen

- Höchstens **2 MB** je Datei; größere liefert die Instanz nicht aus (404).
- Von außen gilt die Bremse der Geräte-API der Instanz (20 Anfragen je Sekunde, kurze Spitzen bis 40, für alle Geräte zusammen).
- Sperrt der Eigentümer das Gerät, gilt der Schlüssel binnen 5 s nicht mehr (401).
