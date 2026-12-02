# Vertrag: UI `/karten/` und UI-API

Web-Socket `PKK_WEB_SOCKET` (Standard `/run/pocket-karten/web.sock`). Die Frontdoor leitet `/karten/` mit `auth_request` und `X-PDC-Site-Zone owner-only` weiter (Generator `frontdoor.py --karten-socket`), setzt `X-PDC-Zone` (`tailnet`|`public`) und im Tailnet `Tailscale-User-Login`. Andere Zonenwerte: 404.

## Rechte

| Zone | Akteur | Lesen | rechte-mindernd | rechte-erweiternd |
| --- | --- | --- | --- | --- |
| `tailnet` | `tailnet:<login>` | ja | ja | ja |
| `public` (nur Eigentümer, von der Frontdoor geprüft) | `github:eigentuemer` | ja | ja | `403 {"error": "tailnet"}` |

- **rechte-mindernd**: Gerät sperren, entfernen, Schalter AUS, Freigabe auf `offen`, Vorgabe einer Quelle auf `vertraulich`, Gerät umbenennen, Aktualisierungsprofil.
- **rechte-erweiternd**: Gerät anlegen, Kopplung bestätigen, Browser koppeln, entsperren, Schalter AN, Freigabe auf `vertraulich`, Vorgabe auf `offen`, Testkarte.
- **CSRF**: verändernde Anfragen nur mit `X-PKK-CSRF` = Wert des Cookies `__Host-pkk` (zufällig, `SameSite=Strict`, gesetzt beim Laden der Seite) und gleicher Herkunft (`Sec-Fetch-Site`/`Origin`).

## Endpunkte (Präfix `/karten/api`)

| Methode, Pfad | Body | Antwort |
| --- | --- | --- |
| `GET /uebersicht` | – | `{zone, akteur, modus, geraete: [{id, name, art, profil, interaktiv, weg, freigabe, zustand, bestand, online, zuletzt, naechstes_wecken, letzte_zustellung, aktualisierung}], typen: [{name, quelle, erstmals}], quellen: [{id, vorgabe}], matrix: {"<typ>": {"<geraet>": true}}, kopplungen: n}` |
| `POST /geraete` | `{name, art, vorlage?, zugang?}` | `{geraet, schluessel?}` (Schlüssel einmal; PicPak mit `zugang` ohne Schlüssel) |
| `POST /geraete/<id>` | `{name?, freigabe?, zustand?, aktualisierung?}` | `{ok}` |
| `DELETE /geraete/<id>` | – | `{ok}` |
| `POST /kopplung` | `{code, name, art?, vorlage?}` | `{geraet}` |
| `POST /browser` | `{name}` | setzt `__Host-pdc-geraet` (`HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`), `{geraet}` |
| `POST /matrix` | `{typ, geraet, an}` | `{ok}` |
| `POST /quellen` | `{quelle, vorgabe}` | `{ok}` |
| `GET /verlauf/<geraet>?vor=<seq>&n=50` | – | `{eintraege: [{seq, ts, typ, quelle, vertraulichkeit, schluessel, ergebnis, grund, bild}], weiter}` |
| `GET /fassung/<seq>` | – | Karte (JSON) zur Vorschau mit `render.js` |
| `GET /bild/<sha>` | – | PNG (hochgeladenes bzw. im Schatten gerendertes Bild) |
| `GET /vorschau/<seq>?profil=picpak-400x300` | – | PNG, frisch gerendert |
| `GET /tageskarte` | – | Spec 043: `{tag, zelle: [8, 16], karte: null \| {seq, schluessel, quelle, vorgerollt, abgeleitet, ts, von_heute}, hinweis?, profile: [{profil, titel, variante, bildschirm, versatz, raster (wie to_wire), bild: "vorschau/<seq>?profil=…", zeichen: {"<zelle>": {zeichen, fett} \| {glyph}}}]}`; nur lesen, nichts gespeichert |
| `POST /test/<geraet>` | – | `{seq}`: Testkarte (Typ `test`, offen) nur an dieses Gerät |
| `GET /protokoll?n=100` | – | `{eintraege, kette: "unverändert" \| "gebrochen bei <id>"}` |

Fehler: `400` (Eingabe), `403 {"error": "tailnet" | "csrf"}`, `404`.

## Seite

`GET /karten/` liefert `index.html`, `app.js`, `style.css` (ohne Bibliotheken). Bereiche: Tageskarte (Spec 043: je Profil ein Bild, Schalter „Raster“), Geräte (online/offline, zuletzt gesehen, nächstes Aufwachen, letzte Zustellung, Bestandswarnung, Sperren, Testkarte), Gerät anmelden (Code bestätigen, Diesen Browser, PicPak mit Zugang, Schlüssel einmal), Matrix (Schalter, Freigabe je Gerät, Vorgabe je Quelle), Verlauf je Gerät mit Vorschau, Protokoll. Von außen sind rechte-erweiternde Knöpfe ausgegraut mit Hinweis „nur im Tailnet“.
