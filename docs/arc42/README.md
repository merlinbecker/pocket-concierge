# Architektur von Pocket Concierge nach arc42

> Gesamtarchitektur, ein Dokument je Kapitel. Hintergrund und Betriebsmodi: [`vision.md`](../vision.md); erster Meilenstein war der Bootstrap in der Cloud ([`bootstrap.md`](../bootstrap.md)). Letzter Gesamtdurchgang: 2026-11-30.

## Wo fange ich an?

**In 15 Minuten das Ganze verstehen:**

1. [Kapitel 1](01-einfuehrung-und-ziele.md): wozu das Ganze, die fünf Qualitätsziele und der heutige Stand.
2. [Kapitel 4](04-loesungsstrategie.md): je Ziel der Ansatz, auf einer Seite.
3. [Kapitel 5, Ebene 2](05-bausteinsicht.md#ebene-2-container-stand-2026-11-30): ein Bild mit allen Diensten und eine Tabelle, was jeder tut und ob er an ist.
4. [Kapitel 7, Schalter](07-verteilungssicht.md#schalter-und-standardwerte): was gebaut, aber standardmäßig aus ist, und wer umschaltet.

**Zugang und Rechte genau** (Zonen, Anmeldung, Konten, Broker, GitHub, H1):

5. [Kapitel 8, „Zugang und Rechte“](08-querschnittliche-konzepte.md#zugang-und-rechte): das Konzept in fünf Sätzen, Status je Baustein, dann Zonen, Anmeldung, Konten, Broker, GitHub, Ersteinrichtung, H1, Umschalten und Restrisiken.
6. [Kapitel 6, Abläufe 9–13](06-laufzeitsicht.md#zugang-und-rechte): dieselben Themen als Sequenzen mit dem Warum.
7. [Kapitel 9, ADR 37–52, 58, 61](09-architekturentscheidungen.md#zugang-und-rechte-adr-3752): wie es zu jeder Entscheidung kam, auch zu den verworfenen (Passwort, Passkeys, Step-up über pocket-server); ADR 70 streicht den Step-up des Brokers von außen.
8. [Kapitel 11, priorisierte Übersicht](11-risiken.md#priorisierte-übersicht): was davon heute noch offen ist.

**Neue Dienste** (Kartenverteiler, Eingangs-Queue): Kapitel 5 (Bausteine), Kapitel 6 (Abläufe 3 und 4), Kapitel 8 (Konzepte), ADR 59–63.

**Nachschlagen:** [Kapitel 14](14-glossar.md) (Glossar), [Kapitel 9](09-architekturentscheidungen.md#übersicht) (alle ADRs mit Datum und Status), [Kapitel 12](12-meilensteine.md) (was erledigt ist), [Kapitel 13](13-offene-fragen.md) (was offen ist, zuerst die Entscheidungen des Nutzers).

**Markierungen überall:** „gebaut“ (im Repo, wirksam nach `sudo pocket-update`), „gebaut, standardmäßig aus“ (wirkt erst nach einem Schalter des Nutzers), „nicht gebaut“ bzw. „geplant“.

## Kapitel

| Kapitel | Inhalt |
| --- | --- |
| 1 | [Einführung und Ziele](01-einfuehrung-und-ziele.md) |
| 2 | [Randbedingungen](02-randbedingungen.md) |
| 3 | [Kontextabgrenzung](03-kontextabgrenzung.md) |
| 4 | [Lösungsstrategie](04-loesungsstrategie.md) |
| 5 | [Bausteinsicht](05-bausteinsicht.md) |
| 6 | [Laufzeitsicht](06-laufzeitsicht.md) |
| 7 | [Verteilungssicht](07-verteilungssicht.md) |
| 8 | [Querschnittliche Konzepte](08-querschnittliche-konzepte.md) |
| 9 | [Architekturentscheidungen](09-architekturentscheidungen.md) |
| 10 | [Qualitätsszenarien](10-qualitaetsszenarien.md) |
| 11 | [Risiken und technische Schulden](11-risiken.md) |
| 12 | [Meilensteine](12-meilensteine.md) |
| 13 | [Offene Fragen](13-offene-fragen.md) |
| 14 | [Glossar](14-glossar.md) |

## Pflege

Wird etwas gebaut oder entschieden, kommt es ins passende Kapitel: Bausteine nach 5, Abläufe nach 6, Schalter nach 7, Konzepte nach 8, Entscheidungen als ADR nach 9 (nächste freie Nummer, Status bei geänderten ADRs nachziehen), Risiken nach 11. Diagramme nur als PlantUML mit C4 im Markdown, A4 hochkant (Verfassung Prinzip VIII); prüfen mit `python3 tools/plantuml/pumldoc.py check`.
