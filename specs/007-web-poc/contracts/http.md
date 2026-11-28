# Contract: HTTP-Schnittstelle des POC-Servers

Zugang (vor jedem Endpunkt, research.md Punkt 10):

1. Trägt die Anfrage `Tailscale-User-Login`: Wert muss in `PDC_ALLOWED_LOGINS` stehen, sonst 403. Gilt für alle Pfade, auch `/` und `/health`; `/internal/*` ist über `tailscale serve` nie erreichbar (403).
2. Ohne den Header: nur von 127.0.0.1/::1 und nur `/health` und `/internal/cards`; mit `PDC_ALLOW_LOCAL=1` alle Pfade. Sonst 403.
3. Leere Allowlist: Regel 1 ergibt immer 403.

Danach verlangen alle Geräte-Endpunkte `X-Token: <PDC_TOKEN>`; sonst 401.

| Methode und Pfad | Zweck | Neu/geändert |
| --- | --- | --- |
| `GET /` | Web-UI (statisch aus `server/web/`, ohne Token, aber mit Zugangsprüfung) | neu |
| `GET /health` | `{"ok":true,"agent":…,"stt":…,"access":"open"\|"closed"}` (ohne Token) | geändert |
| `PUT /rec/{id}/chunk/{n}` | Stück einer Aufnahme (≤ 64 KB) | – |
| `GET /rec/{id}` | vorhandene Stücke, Zustand | – |
| `POST /rec/{id}/done` | `{"rate":16000,"chunks":n,"format":"s16le"}`; `format` fehlt → 8 Bit wie Playdate (`signed` optional) | geändert |
| `POST /task-text` | Body: Text (UTF-8) → `{"job":…}` | – |
| `POST /interaction` | siehe data-model.md → `{"job":…}` bzw. `{"job":…,"already":true}` | geändert |
| `GET /inbox?since=&limit=` | Karten nach `seq` > since, max. 20 → `{"cards":[…],"next":…}` | – |
| `GET /events?since=` | `text/event-stream`; je Karte `id: <seq>`, `event: card`, `data: <Karte als JSON>`; alle 15 s `: ping` | neu |
| `POST /internal/cards?job=<id>` | nur localhost, `X-Card-Token`; Body: Karte, Liste von Karten, `{"cards":[…]}` oder Text → `{"ok":true,"cards":n,"repaired":[…]}` | neu |

## `POST /internal/cards`

- 403, wenn `PDC_CARD_TOKEN` leer ist, das Token nicht stimmt, der Client nicht 127.0.0.1/::1 ist oder `X-Forwarded-For`, `Forwarded`, `Tailscale-User-Login` oder `Tailscale-User-Name` gesetzt sind.
- 413 bei mehr als 64 KB.
- Sonst immer 200: Unbrauchbares wird zur Textkarte. `job` fehlt → Karten werden mit Job `concierge` abgelegt. Ein Job im Zustand `waiting` oder `running` wird `done`.

## Auftrag an den Concierge (Modus `concierge`)

`pocket-inbox --to concierge --from web -` mit diesem Text auf stdin:

```text
Eingabe vom Gerät „web“ (Job <id>, <Sprache|Text|Interaktion>):

<Inhalt>

Antworte mit Karten für das Gerät (Karten-DSL v1, docs/karten-dsl.md):
  pocket-card --job <id> <<'EOF'
  {"v":1,"title":"…","kind":"result","elements":[{"t":"text","s":"…"}],"choices":[{"label":"…","value":"…"}]}
  EOF
Kurz: pocket-card --job <id> --text "Antwort". Bitte immer antworten, auch wenn nur quittiert wird.
```
