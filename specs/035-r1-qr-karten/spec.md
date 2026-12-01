# Feature Specification: QR-Code für den R1 direkt auf /karten/

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt; der Scan am echten R1 ist offen.

**Feature Branch**: `035-r1-qr-karten`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01)

**Input**: Auftrag des Nutzers (01.12.): „Beim Anlegen eines Rabbit R1 auf `/karten/` den QR-Code für die Creation direkt auf der Seite zeigen, im Browser erzeugt, damit der Geräteschlüssel nie durch Agenten oder Terminal geht.“

## Überblick

Bisher erscheint der Geräteschlüssel `pkd_…` beim Anlegen genau einmal als Text; den QR-Code für die Creation baut der Nutzer danach auf seinem Rechner mit `tools/r1_qr.py` (Spec 028 B). Der Schlüssel muss dafür kopiert und in ein Terminal getippt werden. Ab jetzt zeigt `/karten/` bei Art **Rabbit R1** zusätzlich den fertigen QR-Code, gezeichnet im Browser aus Schlüssel und Adresse der Seite. Der Schlüssel verlässt den Browser dafür nicht.

Ergänzt Spec 023 (Seite `/karten/`) und Spec 028 B (Inhalt des QR-Codes, `research.md` Abschnitt 4). Betroffene arc42-Kapitel: 5 (Kartenverteiler), 8 (Kartenverteiler), 9 (ADR 71).

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Inhalt genau wie `tools/r1_qr.py`: JSON mit `title`, `url`, `description`, `iconUrl`, `themeColor` (in dieser Reihenfolge, ohne Leerzeichen), `url = https://<host>/r1/#k=pkd_…`, Fehlerkorrektur L, Byte-Modus.
- Host aus `location` im Browser, nie aus dem Repo.
- Erzeugt nur im Browser mit einer kleinen JS-Bibliothek, lokal ausgeliefert: kein CDN, kein Online-Generator.
- Nur für Art `r1`; andere Arten wie bisher.
- Der Schlüssel landet nicht in Browser-Speicher, Protokollen oder Adressen der Seite.
- Hinweis „mit dem R1 scannen, nicht fotografieren/teilen“, Knopf „ausblenden“.
- `tools/r1_qr.py` bleibt als Alternative.

### Annahmen dieser Spec

- **Bibliothek statt eigenem Encoder**: `qrcode-generator` 2.0.4 (Kazuhiko Arase, MIT), eine Datei ohne Abhängigkeiten, seit 2009 verbreitet. Ein eigener Encoder (Reed-Solomon, Masken, Versionen) wäre mehr ungeprüfter Code im Repo als die übernommene Datei. Sie liegt unverändert unter `karten/pocket_karten/static/vendor/` mit Herkunft und Hash; der Test dekodiert ihr Muster unabhängig.
- **Adresse editierbar**: `/karten/` läuft meist im Tailnet, der R1 erreicht die Creation aber über den öffentlichen Eingang, der noch auf `:8443` liegen kann (Kapitel 8, „Übergang 8443 → 443“). Vorbelegt ist `location.origin + "/r1/"`; ein Feld darunter erlaubt z. B. den Port anzupassen, der QR-Code folgt sofort. Die Adresse ist kein Geheimnis, wird aber auch nicht gespeichert.
- **Darstellung** als SVG über das DOM (Pfad und Attribute, kein `innerHTML`, kein Inline-Stil) mit Ruhezone von 4 Modulen auf weißem Grund, auch im dunklen Modus.
- **Schlüssel als Text bleibt** sichtbar (zum Eintippen am R1, falls der Scan nicht klappt); „ausblenden“ entfernt Text und QR-Code aus der Seite, ebenso jede neue Schlüssel-Meldung (Anlegen, Koppeln).
- **CSP bleibt**: `default-src 'self'; img-src 'self' data: blob:; …` erlaubt eigene Skripte und SVG im DOM. Nichts wird gelockert.
- Kopplung per Code (Formular „Code vom Gerät“) betrifft den R1 nicht: dort holt das Gerät den Schlüssel selbst ab.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – R1 anlegen und sofort scannen (Priority: P1)

Der Nutzer legt auf `/karten/` ein Gerät der Art „Rabbit R1“ an. Unter dem Schlüssel erscheint ein QR-Code mit Hinweis und Adressfeld. Er scannt ihn mit dem R1 und klickt „ausblenden“.

**Acceptance Scenarios**:

1. **Given** Art `r1`, **When** „Anlegen“, **Then** erscheinen Schlüssel und QR-Code; der dekodierte Inhalt ist zeichengleich mit `tools/r1_qr.py --json --url <adresse>`.
2. **Given** Art `playdate` oder `web`, **When** „Anlegen“, **Then** erscheint nur der Schlüssel wie bisher, kein QR-Code.
3. **Given** ein QR-Code ist sichtbar, **When** „ausblenden“, **Then** sind QR-Code und Schlüssel aus der Seite entfernt.
4. **Given** die Adresse ist ungültig (nicht https, mit Query oder Fragment), **Then** erscheint statt des QR-Codes die Fehlermeldung wie bei `r1_qr.py`.

### Edge Cases

- Seite neu geladen: Schlüssel und QR-Code sind weg (nur einmal sichtbar, wie bisher).
- Umlaute im Titel: UTF-8 im Byte-Modus (heute fester Titel „Pocket Concierge“).

## Requirements *(mandatory)*

- **FR-001**: `/karten/` zeigt nach dem Anlegen eines `r1` einen QR-Code mit dem Inhalt aus FR-002.
- **FR-002**: Inhalt und Prüfungen gleich `payload()` in `tools/r1_qr.py`.
- **FR-003**: Bibliothek und Code nur vom Kartenverteiler selbst (`/karten/qrcode.js`, `/karten/r1qr.js`), Herkunft und SHA-256 dokumentiert.
- **FR-004**: Der Schlüssel geht in keine Anfrage, keine Adresse, keinen Browser-Speicher und keine Konsole.
- **FR-005**: „ausblenden“ entfernt Schlüssel und QR-Code aus dem DOM.

## Success Criteria *(mandatory)*

- **SC-001**: node-Test: Inhalt zeichengleich mit `r1_qr.py` (Python-Gegenprobe), Muster dekodiert mit eigenem Leser (Format-BCH, Maske, Reed-Solomon) wieder zum Inhalt.
- **SC-002**: pytest: `qrcode.js` und `r1qr.js` werden mit der unveränderten CSP ausgeliefert, andere Dateien unter `vendor/` nicht.
- **SC-003**: Scan am echten R1 (offen, erst mit Gerät bestätigt).
