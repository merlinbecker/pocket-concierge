# Architektur von Pocket Concierge nach arc42

> Ein Dokument je Kapitel, geschrieben für Architekten: Konzepte und das Warum, das Wie nur grob. Hintergrund: [Vision](../vision.md). Letzter Gesamtdurchgang: 2026-12-01.

## Wo fange ich an?

**In einer Viertelstunde das Ganze:** [Kapitel 1](01-einfuehrung-und-ziele.md) erklärt Zweck und Qualitätsziele, [Kapitel 4](04-loesungsstrategie.md) die Strategie auf einer Seite, [Kapitel 5](05-bausteinsicht.md) die Dienste in zwei Bildern.

**Wie aus einer Eingabe eine Karte wird:** [Kapitel 6](06-laufzeitsicht.md), Abläufe 1 bis 5, und [Kapitel 8](08-querschnittliche-konzepte.md) mit Tageskarte, Tilemap und „Karte bei Abruf“.

**Zugang, Rechte und Geheimnisse:** [Kapitel 8, Zugang und Rechte](08-querschnittliche-konzepte.md#zugang-und-rechte), dann [Kapitel 11](11-risiken.md) für das, was daran heute noch offen ist.

**Warum etwas so ist:** [Kapitel 9](09-architekturentscheidungen.md) mit den siebzehn prägenden Entscheidungen, alle übrigen im [Anhang](15-anhang.md#b-alle-architekturentscheidungen).

**Was der Nutzer noch entscheiden muss:** [Kapitel 13](13-offene-fragen.md).

**Ein Blick von außen:** das [Architektur-Review vom Dezember 2026](../architektur-review-2026-12.md) mit Gesamtbild, schief Gewachsenem, Sicherheit und Empfehlungen. Dazu die [Sicherheitsprüfung vom Dezember 2026](../sicherheitspruefung-2026-12.md) gegen die OWASP-Listen für Web- und LLM-Anwendungen (Spec 066).

**Markierungen:** „gebaut“ heißt im Repo und nach einem Update auf dem Server; „standardmäßig aus“ heißt, es wirkt erst nach einem Schalter des Nutzers; „im Bau“ beschreibt ein entschiedenes Zielbild, an dem gearbeitet wird.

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
| Anhang | [Schalter und alle Entscheidungen](15-anhang.md) |

## Pflege

Wird etwas gebaut oder entschieden, kommt es ins passende Kapitel, im selben Commit wie der Code. Geschrieben wird als Fließtext mit dem Warum; Details wie Endpunkte, Dateien und Variablen gehören in Specs und Anleitungen, nicht hierher. Wird ein Kapitel zu voll, kommt eine Tabelle in seinen Anhang. Neue Entscheidungen bekommen die nächste freie ADR-Nummer: ausführlich in Kapitel 9, wenn sie das System prägen, sonst als Zeile im Anhang. Diagramme nur als PlantUML mit C4 im Markdown, A4 hochkant, wenige Elemente; geprüft wird mit dem PlantUML-Prüfwerkzeug des Repos und in der CI „Docs“.
