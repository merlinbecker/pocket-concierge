# Vertrag: Rollen-Socket `pocket-eingang`

Unix-Socket `PQE_ROLE_SOCKET` (0666), HTTP/1.1, JSON. Identität je Verbindung aus `SO_PEERCRED` + cgroup. Fehler: `{"error": "<code>", "message": "…"}` mit 400, 403, 404, 409 (Konflikt, Idempotenz), 423 (`quota`, nur `claim`).

| Recht | Identitäten |
| --- | --- |
| `ablegen` | `PQE_SERVER_IDENTITY` (Standard `dienst:pocket-server`), Steuern |
| `steuern` | `PQE_CONCIERGE` (Standard `rolle:concierge`), `admin`, `nutzer:*` |
| `ausgang-schreiben` | jede `rolle:*`, Steuern |

## Ablegen (pocket-server)

`POST /v1/eingaben` `{"id"?, "art": "text|sprache|interaktion|nachtrag|chat", "text"?, "audio"?, "geraet"?, "geraet_id"?, "meta"?, "thema"?, "dringend"?}` (`geraet_id`: Gerät beim Kartenverteiler, landet in `meta.geraet_id`, Spec 025)

→ `200 {"id", "seq", "zustand", "neu": true|false, "warnung"?: "geheimnis:<art>"}`; gleiche ID mit anderem Inhalt `409 konflikt`. `sprache` ohne Text steht in `received` bis zum Transkript.

`POST /v1/eingaben/<id>/transkript` `{"text"}` → `transcribed` bzw. `{"fehler": "…", "endgueltig": bool}` → Versuch +1, nach 3 bzw. `endgueltig` `error`.

`POST /v1/karten/antwort` (nur `PQE_KARTEN_IDENTITY`, Standard `dienst:pocket-karten`, und `dienst:pocket-server`; Spec 025) `{"id", "action": "choose", "value": "eingang:dringend|normal|parken|einreihen|zurueckziehen", "card": {"key": "eingang-<id>"}, "geraet"?}` → `200 {"ok", "id", "zustand", "grund"?}`; Akteur im Verlauf `geraet:<name>`; danach neue Quittung. Passt der Knopf nicht zum Zustand: `ok: false`, Karte mit aktuellem Stand. `400 antwort` bei fremden Werten oder Schlüsseln, `404` bei unbekanntem Eintrag.

`GET /v1/intern/offen` → `{"eintraege": [{"id", "audio", "versuche"}]}`: Sprache in `received` (Wiederaufnahme der Transkription).

## Steuern

| Methode, Pfad | Body | Antwort |
| --- | --- | --- |
| `GET /v1/status` | – | `{quelle, zustaende, themen, batch, quota, triage_offen}` (jede Identität; Zahlen nur mit Steuern) |
| `GET /v1/eingaben?zustand=&thema=&alle=` | – | `{eintraege: [...]}` in Reihenfolge |
| `GET /v1/eingaben/<id>` | – | Eintrag mit `verlauf`, `platz` |
| `GET /v1/naechste?max=&thema=` | – | `{eintraege}` |
| `POST /v1/claim` | `{max?, thema?}` | `{batch, eintraege}`; `423 quota` bei Pause |
| `POST /v1/eingaben/<id>/aktion` | `{aktion: done\|park\|requeue\|error\|prio\|note, grund?, wert?, notiz?}` | `{ok, zustand}` |
| `POST /v1/reorder` | `{id, vor?, nach?, platz?, thema?}` | `{ok}` |
| `POST /v1/themen` | `{name, platz?, titel?}` | `{ok}` |
| `POST /v1/merge` | `{ziel, ids}` | `{ok}` |
| `GET /v1/uebersicht` | – | wie UI-API |

## Ausgang

| Methode, Pfad | Body | Antwort |
| --- | --- | --- |
| `POST /v1/ausgang` | `{art, text, thema?, bezug?, rolle?}` | `{id}` |
| `GET /v1/ausgang?status=` | – | `{eintraege}` |
| `GET /v1/ausgang/kurz` | – | `{zeile}` |
| `GET /v1/ausgang/<id>` | – | Eintrag |
| `POST /v1/ausgang/<id>` | `{status, notiz?}` | `{ok}` |
| `POST /v1/ausgang/import` | `{text, ausfuehren, rolle?}` | `{erkannt: [...], neu: n, doppelt: n}` |
