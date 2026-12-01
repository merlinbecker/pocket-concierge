# Feature Specification: Quittung am Herkunftsgerät

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt: Quittung nur am Herkunftsgerät, Antworten über den Rückkanal zur Queue.

**Feature Branch**: `main` (Spec-Ordner `specs/025-quittung-am-geraet`)

**Created**: 2026-11-30

**Status**: Gebaut (2026-11-30). Ohne Außenwirkung im heutigen Betrieb (`PDC_KARTEN_MODE=parallel`, `PDC_EINGANG_MODE=inbox`). Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md).

**Input**: Auftrag über den Concierge vom 2026-11-30: die Wünsche W1, W3 und W4 der Eingangs-Queue an den Kartenverteiler umsetzen (Abschnitt „Schnittstelle zu 023“ in [Spec 024](../024-eingangs-queue-triage/spec.md)). Eigene kleine Spec statt eines Nachtrags zu [Spec 023](../023-kartenverteiler/spec.md), weil sie drei Bausteine berührt (Kartenverteiler, Eingangs-Queue, pocket-server) und eigene Aufgaben hat; Spec 023 und 024 verweisen hierher.

Baut auf: [Spec 023](../023-kartenverteiler/spec.md) (Kartenverteiler, Matrix, Interaktion), [Spec 024](../024-eingangs-queue-triage/spec.md) (Eingangs-Queue, Quittung, Weiche in pocket-server).

## Überblick

Die Eingangs-Queue quittiert jede Eingabe sofort mit einer Karte („Abgelegt“, Schlüssel `eingang-<id>`). Bisher ging diese Karte an alle Geräte, für die der Typ `antwort` AN ist, das Herkunftsgerät war bei Text und Sprache nur „geraet“ oder „web“, und Knöpfe auf der Quittung hätten beim Concierge geendet. Diese Spec schließt die drei Lücken:

- **W1**: Karten können an genau ein Gerät gehen. Die Quittung geht nur an das Gerät, von dem die Eingabe kam. Neuer Kartentyp `eingang`, bei interaktiven Geräten von Anfang an AN.
- **W3**: pocket-server legt Name und ID des Geräts aus `/v1/intern/pruefen` im Request-Scope ab; die Queue speichert und zeigt das echte Gerät.
- **W4**: Antworten auf Karten der Quelle `dienst:pocket-eingang` gehen an die Queue. Die Quittung hat Knöpfe passend zum Zustand („Dringend“/„Normal“, „Parken“, „Einreihen“, „Zurückziehen“).

## Clarifications

### Session 2026-11-30 (Annahmen der Bau-Rolle, ohne Rückfrage)

- Wie wird das Zielgerät angegeben? → Als Geräte-ID des Kartenverteilers (`g…`), Feld `an_geraet` beim Einliefern (Query-Parameter, `pocket-card --an-geraet <id>`). Namen sind nicht eindeutig und änderbar.
- Wer darf ein Zielgerät angeben? → Nur Dienste aus `PKK_ZIEL_QUELLEN` (Standard `dienst:pocket-eingang dienst:pocket-server`). Rollen nicht: sie sollen Karten nach Matrix verteilen lassen, nicht einzelne Geräte ansteuern. Andere Quellen bekommen 403, das wird protokolliert.
- Gilt die Matrix am Zielgerät? → Ja. Sperre, Schalter des Typs und Freigabe für Vertraulichkeit gelten weiter; `an_geraet` schränkt nur ein, es erweitert nie.
- Gilt das Ziel für spätere Fassungen? → Ja. Das Ziel hängt an der Karte (Schlüssel). Spätere Fassungen ohne Angabe (z. B. „Verstanden“ nach der Transkription, abgeleitete Fassungen) bleiben beim selben Gerät. Eine neue Angabe ersetzt das Ziel.
- Unbekanntes oder fehlendes Herkunftsgerät? → Heutiger Weg: alle Geräte, für die der Typ AN ist. Ein unbekanntes Ziel wird protokolliert (`ziel-unbekannt`).
- Warum ist `eingang` bei interaktiven Geräten von Anfang an AN (Ausnahme von „neue Typen zunächst aus“)? → Die Regel schützt davor, dass eine Rolle mit einem neuen Typ unbemerkt Geräte flutet. Die Quittung ist dagegen die einzige Rückmeldung auf eine eigene Eingabe und geht ohnehin nur an das Gerät, von dem sie kam. Wäre sie AUS, sähe der Nutzer nach dem Umschalten auf `queue` keine Bestätigung mehr. Anzeige-Geräte (PicPak) bleiben AUS; dort gibt es keine Eingaben. Die Vorgabe gilt einmalig für vorhandene interaktive Geräte ohne Einstellung und für jedes neu angelegte interaktive Gerät; eine Vorlage oder ein späteres AUS des Nutzers hat Vorrang.
- Welchen Typ hat die Quittung? → `eingang`: abgeleitet aus dem Schlüssel `eingang-*`, die Queue gibt ihn zusätzlich mit (`--typ eingang`).
- Welche Knöpfe? → Wartend (`queued`): „Dringend“ bzw. „Normal“, „Parken“ (Grund `spaeter`), „Zurückziehen“ (erledigt mit Notiz „zurückgezogen am Gerät“). Geparkt oder Fehler: „Einreihen“, „Zurückziehen“. In Arbeit und erledigt: keine Knöpfe (der Concierge arbeitet bzw. es ist vorbei).
- Mehrere Antworten auf eine Karte? → Bei Karten mit eigenem Rückkanal gilt „einmal beantwortet“ je Fassung statt je Karte: nach jeder Antwort schickt die Queue eine neue Fassung mit neuen Knöpfen.
- Passt ein Knopf nicht mehr (inzwischen gezogen)? → Nichts ändern, Antwort `ok: false` mit Grund, und die Karte mit dem aktuellen Stand neu schicken.
- Wie kommt die Antwort zur Queue? → Kartenverteiler: direkt an `rolle.sock` der Queue (`POST /v1/karten/antwort`, Identität `dienst:pocket-karten`), Ziel je Quelle in `PKK_ANTWORT_ZIELE`. Bestandsweg (gemeinsames Token, Web-UI ohne Gerätecookie): pocket-server erkennt Knöpfe `eingang:*` auf Karten mit Schlüssel `eingang-*` und gibt sie an dieselbe Schnittstelle (Identität `dienst:pocket-server`). Ist die Queue nicht erreichbar, nimmt pocket-server den heutigen Weg (Interaktion an den Concierge).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Quittung nur dort, wo ich etwas eingegeben habe (Priority: P1)

Ich spreche am Playdate eine Aufgabe ein. Die Quittung erscheint am Playdate, nicht auf dem Laptop daneben.

**Independent Test**: Zwei Geräte beim Kartenverteiler, Eingabe mit dem Schlüssel des ersten; die Karte `eingang-<id>` ist beim ersten zugestellt, beim zweiten mit Grund `anderes-geraet` zurückgehalten.

**Acceptance Scenarios**:

1. **Given** zwei interaktive Geräte mit Typ `eingang` AN, **When** Gerät A eine Eingabe schickt, **Then** geht die Quittung nur an A.
2. **Given** das gemeinsame Token (kein bekanntes Gerät), **When** eine Eingabe kommt, **Then** geht die Quittung an alle Geräte mit Typ `eingang` AN.
3. **Given** der Nutzer hat `eingang` bei A ausgeschaltet, **When** A eine Eingabe schickt, **Then** bekommt A keine Quittung (Matrix gilt).

### User Story 2 – Echtes Gerät in der Queue (Priority: P1)

Auf `/eingang/` steht bei jeder Eingabe, von welchem Gerät sie kam („Playdate Küche“ statt „geraet“).

**Acceptance Scenarios**:

1. **Given** ein Geräteschlüssel `pkd_…` oder (Modus `karten`) das Bestandstoken, **When** Text oder Sprache kommt, **Then** speichert die Queue den Namen aus `/v1/intern/pruefen`.
2. **Given** ein Browser mit Gerätecookie, **When** er Text schickt, **Then** speichert die Queue den Namen dieses Web-Geräts.

### User Story 3 – Knöpfe auf der Quittung (Priority: P2)

Auf der Quittung drücke ich „Dringend“ oder „Parken“, ohne die Seite `/eingang/` zu öffnen.

**Acceptance Scenarios**:

1. **Given** ein wartender Eintrag, **When** ich „Dringend“ drücke, **Then** ist er dringend, die Karte zeigt „dringend“ und den Knopf „Normal“.
2. **Given** ein wartender Eintrag, **When** ich „Parken“ drücke, **Then** ist er geparkt und die Karte bietet „Einreihen“ und „Zurückziehen“.
3. **Given** der Concierge hat den Eintrag schon gezogen, **When** ich einen alten Knopf drücke, **Then** ändert sich nichts und die Karte zeigt „In Arbeit“ ohne Knöpfe.
4. **Given** die Queue ist nicht erreichbar, **When** ich einen Knopf drücke, **Then** geht die Auswahl wie heute an den Concierge.

### Edge Cases

- Zielgerät gelöscht oder unbekannt → alle Geräte mit Typ AN, Protokoll `ziel-unbekannt`.
- Zielgerät gesperrt → keine Zustellung (Grund `gesperrt`), keine Ausweichzustellung an andere.
- Rolle gibt `an_geraet` an → 403 `ziel`, Protokoll `ziel-abgelehnt`.
- Doppelter Knopfdruck (gleiche Interaktions-ID) → idempotent (Kartenverteiler bzw. Job-ID in pocket-server).
- Anzeige-Geräte bekommen nie `choices` (wie bisher).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Der Kartenverteiler MUSS beim Einliefern ein optionales Zielgerät `an_geraet` annehmen, nur von Quellen aus `PKK_ZIEL_QUELLEN`.
- **FR-002**: Eine Karte mit Ziel MUSS nur an dieses Gerät gehen; alle anderen Geräte bekommen `zurueckgehalten` mit Grund `anderes-geraet`, frühere Fassungen werden dort entfernt. Matrix, Sperre und Vertraulichkeit gelten am Zielgerät weiter.
- **FR-003**: Das Ziel MUSS an der Karte gespeichert werden und für spätere und abgeleitete Fassungen gelten.
- **FR-004**: Unbekanntes Ziel bzw. kein Ziel MUSS den heutigen Weg nehmen (alle Geräte mit Typ AN).
- **FR-005**: Typ `eingang` MUSS ein Standardtyp sein, abgeleitet aus dem Schlüssel `eingang-*`, und bei interaktiven Geräten AN (neue Geräte; einmalig vorhandene ohne Einstellung).
- **FR-006**: pocket-server MUSS Name und ID des Geräts aus `/v1/intern/pruefen` in `scope["pdc_geraet"]` bzw. `scope["pdc_geraet_id"]` ablegen (Geräteschlüssel; Browser mit Gerätecookie bei Eingaben).
- **FR-007**: pocket-server MUSS die Geräte-ID an die Queue geben (`geraet_id`) und seine eigene Sofort-Quittung mit `an_geraet` spiegeln.
- **FR-008**: Die Queue MUSS die Geräte-ID speichern (`meta.geraet_id`) und ihre Quittung mit `--typ eingang --an-geraet <id>` schicken.
- **FR-009**: Die Quittung MUSS Knöpfe passend zum Zustand tragen (siehe Clarifications).
- **FR-010**: Antworten auf Karten der Quellen in `PKK_ANTWORT_ZIELE` MUSS der Kartenverteiler an den Socket der Quelle geben (`POST /v1/karten/antwort`); bei diesen Karten gilt „einmal beantwortet“ je Fassung.
- **FR-011**: Die Queue MUSS `POST /v1/karten/antwort` nur für `dienst:pocket-karten` und `dienst:pocket-server` annehmen, den Eingriff mit Akteur `geraet:<name>` ausführen und die Karte neu schicken.
- **FR-012**: pocket-server MUSS Knöpfe `eingang:*` auf Karten `eingang-*` im Bestandsweg an die Queue geben, mit Rückfall auf den heutigen Weg.
- **FR-013**: Im heutigen Betrieb (`PDC_KARTEN_MODE=parallel`, `PDC_EINGANG_MODE=inbox`) DARF sich für Nutzer nichts ändern.

### Key Entities

- **Karte** (Kartenverteiler): neu `ziel` (Geräte-ID oder leer).
- **Eintrag** (Queue): `meta.geraet_id`.
- **Kartenantwort**: `{id, action, value, card: {key, id}, geraet, geraet_id}`.

## Success Criteria *(mandatory)*

- **SC-001**: Quittungen erscheinen nur am Herkunftsgerät (Test mit zwei Geräten).
- **SC-002**: `/eingang/` zeigt bei Eingaben über Geräteschlüssel den Gerätenamen.
- **SC-003**: Knöpfe auf der Quittung ändern den Eintrag ohne Auftrag an den Concierge.
- **SC-004**: Alle bestehenden Tests bleiben grün; im heutigen Modus keine sichtbare Änderung.

## Assumptions

- Im Modus `inbox` entstehen keine Quittungen, also wirkt W1 und W4 erst nach `sudo pocket-eingang-mode queue` (Nutzer).
- Im Modus `parallel` sehen nur Geräte mit eigenem Schlüssel bzw. Gerätecookie die Karten des Kartenverteilers; der Bestandsweg zeigt weiter alle Karten von pocket-server (dort gibt es kein Zielgerät). Knöpfe funktionieren auf beiden Wegen.
- Browser ohne Gerätecookie haben kein bekanntes Gerät (auch im Modus `karten`, wo sie als „Web (Bestand)“ zählen): ihre Quittung geht an alle Geräte mit `eingang` AN.
- Fehlerkarten der Transkription haben keinen Schlüssel und gehen wie bisher nach Matrix (Typ `antwort`).

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert |
| --- | --- |
| [5 Bausteinsicht](../../docs/arc42/05-bausteinsicht.md) | Rückkanal Kartenverteiler → Eingangs-Queue |
| [6 Laufzeitsicht](../../docs/arc42/06-laufzeitsicht.md) | Ablauf 13 (Quittung nur am Herkunftsgerät), neuer Ablauf „Knopf auf der Quittung“ |
| [8 Querschnittliche Konzepte](../../docs/arc42/08-querschnittliche-konzepte.md) | Zielgerät als Einschränkung der Matrix, Ausnahme für Typ `eingang` |
| [11 Risiken](../../docs/arc42/11-risiken.md) | Risiko „Quittung an alle Geräte“ gemindert |
| [13 Offene Fragen](../../docs/arc42/13-offene-fragen.md) | Frage 5 aus Spec 023 und W1/W4 aus Spec 024 entschieden |
