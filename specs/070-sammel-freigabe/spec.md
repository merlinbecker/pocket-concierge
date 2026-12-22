# Feature Specification: Sammel-Eintrag für Repos je Rolle

**Feature Branch**: `070-sammel-freigabe`
**Created**: 2026-12-22
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Wunsch des Nutzers: Auf `/broker/` (Bereich GitHub, „Repos je Rolle“) muss jedes Repo einer Rolle einzeln eingetragen werden. Bei vielen Repos im PAT ist das mühsam. Gewünscht ist ein Sammel-Eintrag: alle Repos aus dem PAT laden, auswählen, mit einem Profil und einer Regel auf einmal eintragen; einzelne Repos (privat) sollen standardmäßig ausgenommen sein.

## User Scenarios & Testing

### User Story 1 – Viele Repos auf einmal eintragen (P1)

Der Nutzer wählt auf `/broker/` eine Identität (`rolle:<name>` oder `dienst:<unit>`), lädt die Repos aus dem PAT und sieht eine Liste mit Häkchen. Vorausgewählt ist alles außer den ausgenommenen Repos. Mit „alle“/„keine“ und einzelnen Häkchen ändert er die Auswahl, wählt einmal Profil, Default-Branch-Regel und Workflow-Regel und trägt mit „Alle eintragen“ die Auswahl ein.

**Acceptance** (`pytest -q broker/tests/test_github_bulk.py`): je Repo eine Zeile in `github_repos` (bestätigt) und ein Protokolleintrag; die Antwort nennt je Repo `eingetragen`, `vorhanden` oder `fehler` mit Meldung.

### User Story 2 – Bestehendes bleibt unangetastet (P1)

Schon bestätigte Repos der Identität sind in der Liste markiert („schon bestätigt“) und werden auch serverseitig übersprungen (`vorhanden`), ihre Regeln bleiben. Offene Anfragen (`angefragt`) bestätigt der Sammel-Eintrag wie der Einzel-Eintrag.

### User Story 3 – Ausnahmen aus der Konfiguration (P2)

Repos in `POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE` (→ `PKB_GITHUB_BULK_EXCLUDE`, Komma-Liste `owner/repo`) sind in der Liste nicht vorausgewählt und als „ausgenommen“ markiert. Der Nutzer kann sie trotzdem anhaken; die Liste ist eine Vorauswahl, keine Sperre.

### Edge Cases

- **Mehr als 100 Repos im PAT:** Die Vorschläge folgen den Seiten von `/user/repos` (100 je Seite, höchstens 10 Seiten).
- **Ungültige Namen in der Liste:** je Repo `fehler`, die gültigen werden trotzdem eingetragen.
- **Ungültiges Profil oder ungültige Regel:** ganze Anfrage `bad_request`, nichts geschrieben.
- **Mehr als 200 Repos in einer Anfrage, leere Liste, ungültige Identität:** ganze Anfrage abgelehnt.
- **Doppelte Namen** in der Liste: einmal eingetragen, danach `vorhanden`.

## Requirements

- **FR-001**: `POST /broker/api/github/repos/bulk` mit `{identity, repos[], profile, default_rule, workflow_rule}` an der Web-App des Brokers, geschützt wie der Einzel-Eintrag (Zone, Tailscale-Login bzw. Eigentümer von außen, CSRF, mit H1 von außen nur ansehen). Kein Weg am Rollen-Socket.
- **FR-002**: Der Server prüft Identität und Regeln vor dem ersten Schreiben, dann jeden Namen einzeln (`normalize_repo`); höchstens 200 Repos je Anfrage.
- **FR-003**: Eingetragen wird je Repo über `add_repo` (gleiche Zeile, gleicher Protokolleintrag `github-repo-bestätigt`). Kein Platzhalter „alle Repos“: später angelegte Repos kommen nicht von selbst dazu.
- **FR-004**: Bestätigte Repos der Identität werden nicht überschrieben (`vorhanden`).
- **FR-005**: `GET /broker/api/github/suggestions` liefert zusätzlich `excluded` (die konfigurierten Ausnahmen, normalisiert) und folgt den Seiten von `/user/repos`.
- **FR-006**: Die Oberfläche ist mobil bedienbar: scrollbare Liste, große Tippflächen, Umbruch auf schmalen Bildschirmen; reines JavaScript ohne neue Abhängigkeit.

## Annahmen

- Ausnahmen sind private Werte des Servers und stehen nur in `pocket-concierge.env`, nie im Repo.
- Der Zustand „schon bestätigt“ kommt in der Oberfläche aus dem schon geladenen Zustand der Seite (`state.github.repos`); der Server prüft ihn beim Eintragen erneut.
