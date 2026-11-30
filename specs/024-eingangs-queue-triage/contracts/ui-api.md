# Vertrag: UI `/eingang/`

Web-Socket `PQE_WEB_SOCKET` (Standard `/run/pocket-eingang/web.sock`). Die Frontdoor leitet `/eingang/` mit `auth_request` (Seite `eingang`, Zone `public`) weiter und setzt `X-PDC-Zone` (`tailnet`|`public`) und im Tailnet `Tailscale-User-Login`. Andere Zonenwerte: 404.

## Rechte

| Zone | Akteur | Lesen | Ändern |
| --- | --- | --- | --- |
| `tailnet` | `tailnet:<login>` | ja | ja |
| `public` | `web:public` | ja | ja, solange `PQE_UI_PUBLIC_WRITE` nicht `0` ist (sonst `403 {"error": "tailnet"}`) |

CSRF: verändernde Anfragen nur mit `X-PQE-CSRF` = Cookie `__Host-pqe` (zufällig, `SameSite=Strict`, gesetzt beim Laden der Seite) und gleicher Herkunft (`Sec-Fetch-Site`, `Origin`).

## Endpunkte (Präfix `/eingang/api`)

| Methode, Pfad | Body | Antwort |
| --- | --- | --- |
| `GET /uebersicht` | – | `{zone, akteur, schreiben, themen: [{name, titel, eintraege: [{id, seq, art, geraet, erstellt, zustand, park_grund, text, kurz, typ, dringend, ziel_rolle, einordnung, platz, warnung, notiz}]}], erledigt: [... letzte 20], quota: {modus, pause_bis, woche, fuenf_h, triage_24h}, ausgang: {offen, fragen, eintraege}}` |
| `GET /eintrag/<id>` | – | Eintrag mit Verlauf |
| `POST /aktion` | `{id, aktion, grund?, wert?, notiz?}` | `{ok}` |
| `POST /reorder` | `{id, vor?, nach?, platz?, thema?}` | `{ok}` |
| `POST /thema` | `{name, platz?}` | `{ok}` |
| `POST /merge` | `{ziel, ids}` | `{ok}` |
| `POST /ausgang/<id>` | `{status, notiz?}` | `{ok}` |

Seite: `index.html`, `app.js`, `style.css` (ohne Bibliotheken); Bereiche „Eingang“ (nach Thema, Ziehen zwischen Einträgen und Themen, Knöpfe ↑ ↓ dringend parken zusammenlegen wieder einreihen erledigt), „Quota“, „Ausgang“ (offene Fragen zuerst; Knöpfe besprochen, entschieden).
