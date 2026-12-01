# 12. Meilensteine

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-01.

Pocket Concierge ist in wenigen Tagen gewachsen, weil der Agent sich seit dem ersten Meilenstein selbst weiterbaut. Die Meilensteine folgen der Vision; was sie im Einzelnen umfassen, steht in den Specs ([Übersicht](../../specs/README.md)).

## Erreicht

Der **Bootstrap in der Cloud** steht: Ein Server mit Claude Code, Rollen und Fernsteuerung, angelegt mit Pulumi, und der Agent baut am eigenen Repo weiter. Die **Web-Oberfläche** dient als Simulator für die kleinen Geräte und zeigt die Tageskarte im Layout. **Betrieb und Zeitsteuerung** sind gebaut: nächtliche Wartung, Erinnerungen ohne Modell und eine Quota-Steuerung, die bei Limits pausiert und geordnet weitermacht.

**Zugang und Geheimnisse** sind gebaut: die Frontdoor mit Prüfung vor jeder Seite, die Anmeldung mit GitHub, Gäste mit Seitenrechten, der Rechte-Broker vor OpenBao und GitHub als Fähigkeit über den Broker. Ebenso **Eingang und Karten**: die Eingangs-Queue mit Einordnung und Quittung am Herkunftsgerät, über die seit dem 01.12. alle Geräteeingaben laufen, der Kartenverteiler mit Geräteschlüsseln, Kopplung, Vertraulichkeit und der Prüfung bei jedem Abruf, und seit dem 01.12. nur noch die eine Tageskarte mit Abschluss-Ansicht.

Für die **Geräte** ist der Bilderrahmen in Betrieb; der Bild-Abruf beim Aufwachen ist auf unserer Seite gebaut. Playdate-App (aus der CI, mit Kopplung per Gerätecode) und Rabbit R1 sind gebaut. Die **Architektur-Seite** zeigt Specs und arc42 aller Bau-Repos mit lokal gerenderten Diagrammen.

## In Arbeit

Die **Tilemap als einziges Medium** ([Spec 042](../../specs/README.md)): ein Renderer im Server, Geräte setzen nur Tiles, das Bild des Rahmens entsteht aus dem Raster, die Tilemap kommt aus dem HansDither-Projekt. Die ersten Pakete sind gebaut, die übrigen offen.

## Offen

Viel Gebautes wartet auf einen Schalter des Nutzers: GitHub über den Broker, der Bild-Abruf durch den Rahmen über den PikPakFeeder, alle Geräte über den Kartenverteiler, der gemeinsame Eingang auf dem Standardport. Die Härtung H1 braucht vorher die nicht fälschbare Tailnet-Zone. Playdate und R1 müssen sich auf echter Hardware beweisen. Nicht gebaut sind ein eigener Lagebild-Subagent, die Anbindung fremder MCP-Server über den Broker und der Status aus GitHub auf der Architektur-Seite.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Container(m1, "Bootstrap und Betrieb", "erreicht", "Server, Rollen, Wartung, Quota")
Container(m2, "Zugang und Geheimnisse", "erreicht", "Frontdoor, GitHub-Login, Broker")
Container(m3, "Eingang und Karten", "erreicht", "Queue, Kartenverteiler, eine Tageskarte")
Container(m4, "Tilemap als einziges Medium", "in Arbeit", "Spec 042")
Container(m5, "Umschalten und Härten", "offen", "Schalter des Nutzers, H1, Hardware-Tests")
Rel_D(m1, m2, "")
Rel_D(m2, m3, "")
Rel_D(m3, m4, "")
Rel_D(m4, m5, "")
@enduml
```

## Anhang: Überblick

| Meilenstein | Stand |
| --- | --- |
| Bootstrap in der Cloud | erreicht |
| Web-Simulator | gebaut |
| Playdate | App aus der CI gebaut, nicht auf Hardware erprobt; Tageskarte im Layout erst mit der Tilemap |
| Dashboard und Scheduler | Wartung und Erinnerungen gebaut; Lagebild-Subagent offen |
| Queue und Gerätewege | Queue live seit 01.12. für alle Geräteeingaben; Kartenverteiler und Karte bei Abruf gebaut, Kartenweg-Umstellung offen |
| Broker und Zugang | gebaut; GitHub-Umstellung, Zonenbindung und H1 offen |
| Weitere Geräte | Bilderrahmen in Betrieb, Bild-Abruf gebaut; Rabbit R1 gebaut, nicht auf Hardware erprobt |
| Tilemap als einziges Medium | in Arbeit |
| Architektur-Seite | gebaut; andere Repos und GitHub-Status offen |
