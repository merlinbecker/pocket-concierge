# Data Model: Architektur-UI

**Spec**: [spec.md](spec.md)

Alle Daten entstehen beim Bau aus Git-Ständen bzw. beim Sammeln; es gibt keine Datenbank.

## Repo

| Feld | Typ | Herkunft |
| --- | --- | --- |
| `key` | `[a-z0-9-]{1,64}` | Ordnername, bei Doppelung `<rolle>--<repo>` |
| `title` | Text | `architektur.conf`, sonst Ordnername |
| `role` | Rollenname | Scan (nur serverseitig, erscheint nicht im HTML) |
| `path` | Pfad | Scan; **nie** im HTML oder JSON der Seite |
| `github` | `owner/repo` oder leer | `git remote get-url origin` |
| `branch`, `commit`, `committed_at` | Text, SHA, ISO-Datum | `git` an `HEAD` |
| `has_speckit`, `has_arc42` | bool | Vorhandensein von `specs/` bzw. `docs/arc42/` |

## Spec

| Feld | Typ | Regel |
| --- | --- | --- |
| `number`, `slug` | `NNN`, Text | Ordnername `specs/NNN-slug` |
| `title` | Text | erste `#`-Überschrift ohne „Feature Specification:“ |
| `status_line` | Text | Zeile `**Status**:` |
| `phase` | `specify` \| `plan` \| `tasks` \| `implement` \| `done` \| `incomplete` | FR-011 |
| `progress` | `k/n` oder leer | Zählung `- [x]`/`- [ ]` in `tasks.md` |
| `open_questions` | Liste Text | FR-012 |
| `assumptions` | Liste (Frage, Antwort) | Clarifications mit `→ A:` |
| `why` | Text ≤ 200 Zeichen | erster Satz aus `**Input**`, sonst erster Absatz |
| `when` | Datum | Datum in der Status-Zeile, sonst letzter Commit im Ordner |

Übergänge der Phase ergeben sich nur aus Dateien; es gibt keinen gespeicherten Zustand.

## Kapitel

`file`, `order` (Dateiname), `number` (führende Zahl oder leer), `title` (erste Überschrift), `headings` (Liste mit Anker), `diagrams` (Liste Diagramm).

## Diagramm

| Feld | Werte |
| --- | --- |
| `source` | Pfad `.puml` oder Code-Block |
| `svg` | Pfad in der Ausgabe |
| `state` | `ok` \| `stale` (Prüfsumme passt nicht, kein Renderer) \| `error` (Render fehlgeschlagen) \| `mermaid` (nicht migriert) \| `oversize` (über 800 × 1200) |

## Aktivität (`<rolle>/.pocket/activity.json`)

Siehe [contracts/activity.md](contracts/activity.md). Felder: `id`, `repo`, `spec`, `phase`, `text` (≤ 120 Zeichen), `started`, `beat`.

## Status (`status.json`)

Siehe [contracts/status-json.md](contracts/status-json.md).
