# Vertrag: Rollen-API (Karten einliefern)

Unix-Socket `PKK_ROLE_SOCKET` (Standard `/run/pocket-karten/rolle.sock`, 0666). HTTP/1.1, eine Anfrage je Verbindung genügt. Die **Quelle** bestimmt der Kartenverteiler aus `SO_PEERCRED` + cgroup (wie Broker, Spec 005): `rolle:<name>`, `dienst:<unit>`, `admin`, `nutzer:<uid>`. Angaben des Aufrufers zur Quelle zählen nie.

## `pocket-card` (CLI, unverändert aufrufbar)

```text
pocket-card --job <id> [--typ <typ>] [--vertraulich] [--thema <thema>] [--an-geraet <id>] [datei|-]
pocket-card --job <id> --text "…"
pocket-card --check
```

- schickt wie bisher an pocket-server (`/internal/cards`, Karten-Token): Job-Status, Erinnerungs-Quittung, Bestandsgeräte im Modus `parallel`;
- **zusätzlich** an den Kartenverteiler (`POST /v1/karten`), wenn `rolle.sock` existiert; Fehler dort ändern den Exit-Code nicht im Modus `parallel` (nur Hinweis auf stderr), im Modus `karten` Exit-Code 69.

## `POST /v1/karten`

Query: `job` (optional, `[A-Za-z0-9_-]{1,40}`), `typ` (optional, `[a-z0-9-]{1,32}`), `vertraulichkeit` (`offen`|`vertraulich`, optional), `thema` (optional, ≤ 24), `an_geraet` (optional, Geräte-ID; nur Quellen aus `PKK_ZIEL_QUELLEN`, sonst `403 ziel`; [Spec 025](../../025-quittung-am-geraet/spec.md)). Mit `an_geraet` geht die Karte nur an dieses Gerät (Matrix gilt dort weiter, alle anderen `zurueckgehalten: anderes-geraet`); das Ziel gilt für alle weiteren Fassungen derselben Karte. Unbekanntes Gerät: wie ohne Angabe.

Body (≤ 64 KB), wie bisher `pocket-card`:

- eine Karte (JSON-Objekt), eine Liste, `{"cards": […]}`, `CARD:`-Zeilen oder Text (`Content-Type: text/plain`);
- je Karte optional `typ` und `vertraulichkeit` als zusätzliche Felder; sie gehen vor den Query-Angaben.

Antwort `200`:

```json
{"ok": true, "quelle": "rolle:concierge",
 "karten": [{"id": 17, "seq": 1234, "schluessel": "heute-2026-12-01", "typ": "heute", "vertraulichkeit": "offen",
             "zugestellt": ["g1abc"], "zurueckgehalten": {"g2def": "vertraulichkeit"}}],
 "repariert": ["title: gekürzt"]}
```

Fehler: `400 bad_request` (leer, zu groß), `422 geheimnis` (Token-Muster gefunden; Meldung ohne Wert), `503` (Datenbank). Hinweis `lockerung-ignoriert` steht nur im Protokoll.

**Typ-Ableitung** ohne Angabe: `layout: day` → `heute`, `day-summary` → `abend`, Schlüssel `remind-*` → `erinnerung`, `quota*` → `quota`, `eingang-*` → `eingang` (Spec 025), sonst `antwort`.

**Idempotenz**: gleiche Quelle, gleicher Schlüssel und gleicher Inhalt wie die aktuelle Fassung → keine neue Fassung (`"unveraendert": true`).

## `GET /v1/status`

`{"ok": true, "quelle": "<identität>", "geraete": n, "modus": {"geraete": "parallel", "picpak": "schatten"}}`

## Interne Endpunkte (nur `dienst:pocket-server`, Identität aus `PKK_SERVER_IDENTITY`)

Alle Anfragen eines Geräts kommen über pocket-server (Geräte-Zone, nur Tailnet) und tragen den Nachweis des Geräts:

- `X-PKK-Schluessel: <schlüssel>` (Gerätetoken aus `X-Token`), oder
- `X-PKK-Web: <wert des Cookies __Host-pdc-geraet>` und `X-PKK-Web-Rolle: eigentuemer|gast` (angemeldete Browser).

| Methode, Pfad | Zweck |
| --- | --- |
| `POST /v1/intern/pruefen` | Schlüssel gültig? → `{"geraet": "g…", "name": …, "art": …}` bzw. `401` (für Ingest; pocket-server speichert das Ergebnis ≤ 5 s) |
| `GET /v1/geraet/inbox?since=&limit=` | Abruf (Bestandsformat `{"cards": […], "next": n}`), siehe [geraete-api.md](geraete-api.md) |
| `GET /v1/geraet/events?since=` | SSE-Strom |
| `POST /v1/geraet/interaktion` | Interaktion (Bestandsformat von `/interaction`) |
| `POST /v1/geraet/kopplung`, `POST /v1/geraet/kopplung/abholen` | Gerätecode-Ablauf |

## Antwort an die Quelle (vom Kartenverteiler ausgehend)

| Quelle | Weg |
| --- | --- |
| `rolle:concierge`, `dienst:*`, `admin`, `nutzer:*` | `POST http://127.0.0.1:<PDC_PORT>/internal/karten/interaktion` (Karten-Token, nur lokal) → Job in pocket-server wie heute (`interaction_text`, Erinnerungswerte, Quota-Pause) |
| `rolle:<andere>` | `pocket-inbox --to <rolle> --from karten "<Interaktion mit Kartenbezug>"` |
| Quellen aus `PKK_ANTWORT_ZIELE` (Standard `dienst:pocket-eingang=/run/pocket-eingang/rolle.sock`, Spec 025) | `POST /v1/karten/antwort` an diesen Socket, Nutzlast `{id, action, item, value, card, geraet, geraet_id, quelle, typ}`; „einmal beantwortet“ gilt hier je Fassung |

Anforderung beim Aktivieren eines Geräts (fehlende aktuelle Karte): `pocket-inbox --to <rolle> --from karten "Bitte aktuelle Karte <schlüssel> liefern (pocket-card --typ <typ>) …"`, höchstens einmal je Schlüssel in 30 Minuten; nach `PKK_ANFORDERN_FRIST_S` (Standard 90 s) gilt die letzte vorhandene Karte.
