# Implementation Plan: Quittung am Herkunftsgerät

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md); Wünsche W1, W3, W4 aus [Spec 024](../024-eingangs-queue-triage/spec.md), Abschnitt „Schnittstelle zu 023“. Aufgaben: [tasks.md](tasks.md).

## Summary

Drei kleine Erweiterungen an vorhandenen Bausteinen, keine neuen Dienste, keine neuen Abhängigkeiten:

1. **Kartenverteiler** (`karten/pocket_karten/`): Spalte `karten.ziel`, Parameter `an_geraet` beim Einliefern (nur `PKK_ZIEL_QUELLEN`), Auswahl mit Grund `anderes-geraet`, Standardtyp `eingang` (bei interaktiven Geräten AN), Rückkanal je Quelle (`PKK_ANTWORT_ZIELE`) über einen Unix-Socket mit `http.client`, „einmal beantwortet“ je Fassung für diese Quellen.
2. **pocket-server** (`server/main.py`, `server/eingang_client.py`): `karten_key_info` statt nur ja/nein, Gerät im Request-Scope (`pdc_geraet`, `pdc_geraet_id`), Geräte-ID an die Queue und an den Spiegel der Sofort-Quittung, Knöpfe `eingang:*` im Bestandsweg an die Queue.
3. **Eingangs-Queue** (`eingang/pocket_eingang/`): `meta.geraet_id`, Quittung mit `--typ eingang --an-geraet`, Knöpfe je Zustand, `POST /v1/karten/antwort` auf `rolle.sock`.
4. **`pocket-card`**: Option `--an-geraet <id>`, nur an den Kartenverteiler.

## Technical Context

**Language/Version**: Python 3.11+, Bash. **Dependencies**: keine neuen (Rückkanal mit `http.client` der Standardbibliothek). **Storage**: Spalte `ziel` in `karten.db` (beim Start nachgezogen), `meta.geraet_id` in `eingang.db` (JSON, ohne Schemaänderung). **Testing**: pytest in `karten/tests/test_ziel.py`, `eingang/tests/test_antwort.py`, `server/tests/test_quittung_geraet.py` (echter Kartenverteiler und echte Queue auf Unix-Sockets), `host/tests/test-karten.sh` (`pocket-card --an-geraet`).

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Gerätenamen und IDs nur als Platzhalter in Tests und Doku. ✅ |
| II. Dünner Client | Knöpfe sind normale `choices` der DSL; kein Client-Update. ✅ |
| III. Robust und asynchron | Unbekanntes Ziel und nicht erreichbare Queue fallen auf den heutigen Weg zurück; Antworten idempotent. ✅ |
| IV. Host idempotent | Keine Host-Änderung außer `pocket-card`; Schemaergänzung beim Start, beliebig oft. ✅ |
| V. Testbar | Attrappen für Befehle, echte Sockets im Test. ✅ |
| VI. Sparsam und sicher | Ziel nur für benannte Dienste; Identität am Socket aus cgroup, nie aus der Nutzlast; Matrix wird nur eingeschränkt. ✅ |
| VII. arc42 aktuell | Kapitel 5, 6, 8, 11, 13 im selben Push. ✅ |
| VIII. Diagramme | nur PlantUML im Markdown. ✅ |

## Ablauf: Knopf auf der Quittung

**Warum:** Der Knopf gehört der Queue, nicht dem Concierge: ein Druck auf „Parken“ soll keinen Auftrag und keine Quota kosten. Die neue Fassung geht wieder nur an das Gerät, von dem die Eingabe kam.

```plantuml
@startuml
!include stil.puml
autonumber
hide footbox
actor "Nutzer" as N
participant "Gerät" as G
participant "pocket-server" as S
participant "Kartenverteiler" as K
participant "Eingangs-Queue" as Q
N -> G : „Parken“
G -> S : POST /interaction (Geräteschlüssel)
S -> K : /v1/geraet/interaktion
K -> K : zugestellt? einmal je Fassung
K -> Q : POST /v1/karten/antwort\n(dienst:pocket-karten)
Q -> Q : parken (Akteur geraet:<name>)
Q -> K : pocket-card --typ eingang --an-geraet <id>
K -> G : neue Fassung „Geparkt“\nnur an dieses Gerät
note over S, Q
Bestandsweg ohne Kartenverteiler:
pocket-server gibt Knöpfe eingang:* selbst
an die Queue, sonst an den Concierge.
end note
@enduml
```

## Schalter

Keine neuen Schalter für den Nutzer. Neue Umgebungsvariablen mit Standardwerten (nur zum Anpassen): `PKK_ZIEL_QUELLEN`, `PKK_ANTWORT_ZIELE` (Kartenverteiler), `PQE_KARTEN_IDENTITY` (Queue). Wirksam wird alles erst mit `PDC_EINGANG_MODE=queue` (Nutzer); Karten am Gerät nur, wo der Kartenverteiler zustellt (Geräteschlüssel, Gerätecookie, Modus `karten`).

## Risiken

- Ein Gerät, dessen Ziel gesperrt ist, bekommt keine Quittung, und andere bekommen sie auch nicht. Gewollt (keine Ausweichzustellung von persönlichen Kurzfassungen).
- Unter derselben Unix-Kennung kann ein Prozess sich nicht als `dienst:pocket-karten` ausgeben (Identität aus der cgroup), aber eine Rolle kann über die Queue-UI dieselben Eingriffe ohnehin nicht machen; die Antwort-Schnittstelle erlaubt nur die fünf Knöpfe.
