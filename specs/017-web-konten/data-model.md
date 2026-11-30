# Datenmodell: Weitere GitHub-Konten

## Broker: Tabelle `web_accounts`

| Spalte | Typ | Bedeutung |
| --- | --- | --- |
| `id` | INTEGER PRIMARY KEY | numerische GitHub-Konto-ID (entscheidend) |
| `login` | TEXT | Login zur Anzeige (kann veralten) |
| `owner` | INTEGER | 1 = Eigentümer (genau ein Konto) |
| `sites` | TEXT | `*` oder JSON-Liste von Seitennamen |
| `created`, `updated` | REAL | Zeitstempel |

Regeln: höchstens 50 Konten; Seitennamen `[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?`, nicht `broker`; Eigentümer immer `*`; erstes Konto wird Eigentümer; Eigentümer und letztes Konto nicht entfernbar.

Protokoll-Ereignisse (Akteur `tailnet:<login>` bzw. `broker`): `webkonto-hinzugefügt`, `webkonto-entfernt`, `webkonto-seiten`, `webkonto-eigentümer`, `webkonto-übernommen`; Ziel `github:<id>`, Detail Login und Seiten.

## Server: Sitzungen

`web_sessions.pw_tag` einer GitHub-Sitzung = `SHA-256("github:<id>")[:16]` (unverändert zu Spec 015). Gültig, solange ein Konto mit diesem Tag in der aktuellen Liste steht und der Modus GitHub erlaubt.

## Server: Konfiguration

`GitHubConfig.accounts`: Tupel aus `Account(id, login, owner, sites)`; `sites = None` heißt alle Seiten. Quelle: Kontenliste, sonst `PDC_GITHUB_ALLOWED_ID` als einziges Konto (Eigentümer, alle Seiten).
