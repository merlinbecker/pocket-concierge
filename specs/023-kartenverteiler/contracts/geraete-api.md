# Vertrag: Geräte-API je Zustellweg

Geräte sprechen nur mit pocket-server (Geräte-Zone, nur Tailnet; öffentlich 404). pocket-server reicht an den Kartenverteiler weiter (`rolle.sock`, siehe [rollen-api.md](rollen-api.md)). Damit bleiben alle Pfade der Geräte gleich.

## Weiche in pocket-server (Schalter `PDC_KARTEN_MODE`)

| Nachweis | `parallel` (Standard) | `karten` |
| --- | --- | --- |
| `X-Token` = `PDC_TOKEN` | wie heute (eigene Tabelle `cards`) | weitergereicht; gilt als Gerät „Playdate (Bestand)“, solange es aktiv ist |
| `X-Token` = `pkd_…` | weitergereicht | weitergereicht |
| Browser mit Cookie `__Host-pdc-geraet` | weitergereicht (`/concierge/api/inbox`, `events`, `interaction`) | weitergereicht |
| Browser ohne Gerätecookie | wie heute | Eigentümer → „Web (Bestand)“, Gast → Gerät „Web (Gäste)“, falls angelegt, sonst keine Karten |

Ingest (`/rec/*`, `/task-text`) bleibt in pocket-server; `pkd_…`-Schlüssel prüft pocket-server über `POST /v1/intern/pruefen` (Ergebnis ≤ 5 s im Speicher). Ist der Kartenverteiler nicht erreichbar: Weiterleitungen `503`, `PDC_TOKEN` im Modus `parallel` unverändert.

## Abruf (Playdate, `weg = pull`)

`GET /inbox?since=<seq>&limit=<1..20>` mit `X-Token`

```json
{"cards": [{"v": 1, "id": 1234, "key": "heute-2026-12-01", "job": "…", "ts": 1764570000, "title": "Heute", …}],
 "next": 1234, "bestand": [1201, 1234]}
```

- nur Karten, die diesem Gerät zugestellt wurden, in `seq`-Reihenfolge; `id` = `seq` der Fassung;
- neue Fassung derselben Karte = neue `id`, gleicher `key` (Client ersetzt);
- Cursor größer als der höchste eigene (Wechsel vom Bestandsstrom): die letzten 20 zugestellten Fassungen und `next` = höchster eigener Wert;
- `bestand` (Spec 044): aufsteigende `id`s aller Fassungen, die das Gerät gerade zeigen darf (zugestellt, nicht gelöscht, nicht zurückgehalten); der Client verwirft alles andere. Fehlt das Feld (alter Server, Bestandsweg ohne Kartenverteiler), bleibt alles;
- nicht interaktive Geräte bekommen Karten ohne `choices`;
- jeder Abruf setzt „zuletzt gesehen“; nach einer Pause > `PKK_ONLINE_S` (120 s) gilt das Gerät als neu aktiv (Aktivieren, siehe Rollen-API).

## Push per SSE (Web, `weg = push-sse`)

`GET /events?since=<seq>` (Gerät mit `X-Token`) bzw. `GET /concierge/api/events?since=` (Browser), `Last-Event-ID` gewinnt.

```text
retry: 3000

id: 1234
event: card
data: {…Karte wie beim Abruf…}

event: entfernt
data: {"key": "notiz-17", "id": 1200}

event: bestand
data: {"ids": [1201, 1234]}

: ping
```

- Ereignis `card` sofort (≤ 2 s) bei neuer Fassung oder Vormerkung;
- Ereignis `entfernt`, wenn eine aktuelle Karte dem Gerät nicht mehr zusteht (Typ AUS, Freigabe gesenkt, Fassung vertraulicher);
- Ereignis `bestand` (Spec 044) nach dem Aufholen und bei jeder Änderung, geprüft bei jeder neuen Fassung und jedem Lebenszeichen (15 s); ohne `id:`, der Cursor bleibt; Bedeutung wie `bestand` beim Abruf;
- gesperrtes Gerät: Strom endet binnen 5 s;
- offene Verbindung = Gerät online.

## Interaktion (interaktive Geräte)

`POST /interaction` bzw. `/concierge/api/interaction` (unverändertes Format):

```json
{"id": "<kennung vom gerät>", "card": 1234, "action": "check", "item": "t1"}
{"id": "<kennung>", "card": 1234, "action": "choose", "value": "ok"}
{"id": "<kennung>", "card": 1234, "action": "close"}
```

`close` (Spec 045): Fenster auf diesem Gerät weggeklickt. Der Verteiler nimmt die Karte dort aus dem Bestand und stellt keine spätere Fassung mehr an dieses Gerät zu; nichts geht weiter. Antwort `200 {"job": …, "geschlossen": true}`, auf die Tageskarte `400 basis`. Eine Auswahl (`choose`) auf einem Fenster schließt es ebenso. Fenster bekommen Geräte nur für die Typen aus `PKK_GERAETE_FENSTER` (Standard `eingang test`).

Antworten: `200 {"job": "<kennung>"}`, `200 {"job": …, "already": true}` (doppelt), `200 {"already": "beantwortet"}` (Auswahl schon beantwortet), `200 {…, "veraltet": true}` (Abhaken auf einer ersetzten Fassung wirkt auf die aktuelle, Spec 040), `409 veraltet` (Auswahl auf einer ersetzten Fassung), `410 geloescht` (Karte gelöscht oder unbekannt, Spec 044: nichts wird weitergegeben; der Client verwirft die Karte und wiederholt nicht), `403` (Gerät nicht interaktiv), `404` (bestehende Karte diesem Gerät nicht zugestellt), `401` (gesperrt, unbekannt). pocket-server antwortet auf dem Bestandsweg ohne Kartenverteiler ebenfalls 410, wenn die Kartennummer unbekannt ist oder die Eingangs-Queue den Eintrag einer Quittung nicht kennt.

## Kopplung mit Gerätecode (Geräte mit Anzeige)

```text
POST /geraet/v1/kopplung            {"art": "playdate", "name": "Playdate"}
  → 200 {"kopplung": "<geheim, 43 Zeichen>", "code": "KX7P2M4Q", "ablauf": 600, "intervall": 5}
POST /geraet/v1/kopplung/abholen    {"kopplung": "<geheim>"}
  → 202 {"zustand": "offen"} | 200 {"schluessel": "pkd_…", "geraet": "g…", "name": "…"} | 410 (abgelaufen, abgeholt)
```

Ohne Nachweis aufrufbar (nur Tailnet); höchstens 5 offene Kopplungen, 10 Starts je Stunde. Der Code wird auf `/karten/` bestätigt (UI-API).

## Push-Upload über den Broker (PicPak, `weg = push-broker`)

- Identität beim Broker `dienst:pocket-karten` (Unit `pocket-karten.service`); je Zugang eine Freigabe „benutzen“.
- Aufruf: `pocket-secret http <zugang> PUT '/api/push/v1/frames/{frame_id}/image?dither=none' --data-file <png> --header 'Content-Type: image/png' -v -o <antwort>` (Pfad `POCKET_CONCIERGE_FRAME_PUSH_PATH`).
- Antwort des Rahmendienstes: `next_poll_eta` → `naechstes_wecken` (Präsenz).
- Fehlerwege, Wartezeiten, Hinweise wie [Spec 020, contracts/frame-push.md](../../020-bilderrahmen-upload/contracts/frame-push.md); Neustart verwirft Wartezeiten außer `Retry-After`.
- Schalter `POCKET_CONCIERGE_KARTEN_PICPAK`: `schatten` (Standard: rendern, Hash und Verlauf, **kein** Upload; `pocket-frame-push` bleibt zuständig), `upload` (Adapter lädt hoch; `setup-host.sh` schaltet `pocket-frame-push` ab).

## Spätere Zustellwege (nicht im MVP)

| Art | Weg | Hinweis |
| --- | --- | --- |
| E-Ink mit Abruf | `GET /geraet/v1/bild` mit `X-Token`, `ETag` | Profil je Gerät |
| G1 | Brücken-App mit SSE oder MentraOS-App (Cloud) | über fremden Dienst nur `offen` |
| Rabbit R1 | Creation (Web-App) mit SSE | braucht öffentliche Geräte-API (nicht freigegeben) |
