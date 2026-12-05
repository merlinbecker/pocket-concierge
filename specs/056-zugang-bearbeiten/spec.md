# Feature Specification: HTTP-Zugang bearbeiten, ohne den Wert neu einzutragen

**Feature Branch**: `056-zugang-bearbeiten`

**Created**: 2026-12-05

**Status**: umgesetzt

**Input**: Wunsch des Nutzers (05.12., dringend): Ein vorhandener HTTP-Zugang im Broker soll zusätzlich einen weiteren Pfad bekommen (Beispiel: Zugang für die Transkription mit `POST /v1/audio/transcriptions` soll auch `POST /v1/ocr` für die Texterkennung erlauben). Heute geht das nur über „anlegen oder ersetzen“: Das Formular ist leer, alles muss neu eingetippt werden, und es sieht so aus, als müsse der Key erneut eingetragen werden.

Betroffene arc42-Kapitel: 8 (Geheimnisse).

## User Scenarios & Testing

### User Story 1 – Pfad ergänzen ohne Key (Priorität P1)

Der Eigentümer klickt auf `/broker/` beim Zugang auf „Bearbeiten“. Das Formular zeigt Basis-URL, Methoden, Pfadmuster und Attribute, das Wert-Feld bleibt leer. Er ergänzt eine Zeile `/v1/ocr` und speichert. Danach gehen Aufrufe an `/v1/ocr` mit dem alten Key durch; die Freigaben (z. B. für `dienst:pocket-server` und eine Rolle) gelten unverändert weiter.

**Acceptance**:
1. **Given** ein Zugang mit `POST /v1/audio/transcriptions` und zwei Freigaben, **When** der Eigentümer `/v1/ocr` ergänzt, **Then** geht `POST /v1/ocr` über den Proxy mit dem alten Key durch, die Freigaben sind dieselben (gleiche IDs, gleiche Laufzeit), und im Protokoll steht `geheimnis-geändert` mit „Pfadmuster; Wert unverändert“, ohne Key.
2. **Given** ein fremder Tailscale-Login, eine Anfrage ohne Sitzung oder CSRF-Token oder von außen mit Härtung H1, **When** bearbeitet werden soll, **Then** wird abgewiesen und nichts ändert sich.

### User Story 2 – Key tauschen, Bindung behalten (P2)

Im selben Formular lässt sich ein neuer Wert eintragen; leer heißt „alter Wert bleibt“.

### Edge Cases

- Unbekannter Name → 404; Dienst- und GitHub-Zugänge → 400 (dort weiter „ersetzen“).
- Ungültige Bindung (z. B. keine Pfade) → 400, nichts geändert. Bisher führte eine ungültige Bindung beim Ersetzen zu HTTP 500; das ist mit behoben.

## Requirements

- **FR-001**: `POST /broker/api/secrets/{name}/update` nimmt `base_url`, `methods`, `paths`, `attributes`, optional `header`, `redact_prefix`, `value`. Fehlende Felder bleiben unverändert; ein leerer oder fehlender Wert lässt den alten im Tresor.
- **FR-002**: Freigaben bleiben beim Bearbeiten und beim Ersetzen erhalten (sie hängen am Namen, nicht an der Zeile).
- **FR-003**: Rechte wie bei allen Änderungen auf `/broker/` (Tor in `web.py`: Zone, Login, Sitzung, CSRF, H1 von außen nur ansehen). Keine neue Rechteprüfung.
- **FR-004**: Protokoll `geheimnis-geändert` mit den Namen der geänderten Felder und „neuer Wert“/„Wert unverändert“, nie mit Werten.
- **FR-005**: Der Wert verlässt den Broker nie Richtung Seite; vorbelegt wird nur, was `/api/state` ohnehin zeigt.
- **FR-006**: „Ersetzen“ mit leerem Wert verhält sich wie bisher (alter Wert bleibt), lässt aber zusätzlich Kopfzeile und Präfix stehen, wenn sie fehlen. Neuer Zugang ohne Wert bleibt ein Fehler.
- **FR-007**: UI: Knopf „Bearbeiten“ je HTTP-Zugang; Name fest, Vorlage und „ersetzen“ ausgeblendet, „Abbrechen“ zurück zum Anlegen.

## Annahmen

- „Eigentümer“ heißt hier: wer auf `/broker/` ändern darf (Tailnet-Login aus der Allowlist oder der GitHub-Eigentümer von außen ohne H1). Rollen haben keinen Weg zum Ändern von Geheimnissen; daran ändert sich nichts.
- Die volle Kopfzeilen-Vorlage und das Token-Präfix zeigt die Seite weiterhin nicht (nur den Namen der Kopfzeile). Beim Bearbeiten bleiben sie deshalb leer und unverändert, solange nichts eingetragen wird. Ein Präfix lässt sich über die Seite nur ersetzen, nicht leeren (über die API mit `"redact_prefix": ""`).
- Bearbeiten nur für HTTP-Zugänge; Dienst-Zugänge haben keine Bindung, die man ohne Wert ändern würde.
- Ein eigener Endpunkt statt eines Schalters an `POST /api/secrets`, damit „Bearbeiten“ nie versehentlich einen neuen Zugang anlegt.

## Success Criteria

- Der Anwendungsfall aus Story 1 läuft als Test (`broker/tests/test_web.py`), alle Broker-Tests grün.
