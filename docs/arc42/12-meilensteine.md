# 12. Meilensteine

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-13.

Pocket Concierge ist in wenigen Tagen gewachsen, weil der Agent sich seit dem ersten Meilenstein selbst weiterbaut. Die Meilensteine folgen der Vision; was sie im Einzelnen umfassen, steht in den Specs ([Übersicht](../../specs/README.md)).

## Erreicht

Der **Bootstrap in der Cloud** steht: Ein Server mit Claude Code, Rollen und Fernsteuerung, angelegt mit Pulumi, und der Agent baut am eigenen Repo weiter. Die **Web-Oberfläche** dient als Simulator für die kleinen Geräte und zeigt die Tageskarte im Layout. **Betrieb und Zeitsteuerung** sind gebaut: nächtliche Wartung, Erinnerungen ohne Modell und eine Quota-Steuerung, die bei Limits pausiert und geordnet weitermacht.

**Zugang und Geheimnisse** sind gebaut: die Frontdoor mit Prüfung vor jeder Seite, die Anmeldung mit GitHub, Gäste mit Seitenrechten, der Rechte-Broker vor OpenBao und GitHub als Fähigkeit über den Broker. Ebenso **Eingang und Karten**: die Eingangs-Queue mit Einordnung und Quittung am Herkunftsgerät, über die seit dem 01.12. alle Geräteeingaben laufen, der Kartenverteiler mit Geräteschlüsseln, Kopplung, Vertraulichkeit und der Prüfung bei jedem Abruf, und seit dem 01.12. nur noch die eine Tageskarte mit Abschluss-Ansicht.

Die **Tilemap als einziges Medium** ([Spec 042](../../specs/README.md)) ist im Kern gebaut: ein Renderer im Server, das Bild des Rahmens aus dem Raster, die Formatweiche für alte Geräte und eine Playdate-App, die nur noch Tiles setzt und damit die Tageskarte erstmals im Layout zeigt. Die Tilemap kommt aus dem HansDither-Projekt des Nutzers.

Für die **Geräte** ist der Bilderrahmen in Betrieb; der Bild-Abruf beim Aufwachen ist auf unserer Seite gebaut. Playdate-App (aus der CI, mit Kopplung per Gerätecode) und Rabbit R1 sind gebaut. Die **Architektur-Seite** zeigt Specs und arc42 aller Bau-Repos mit lokal gerenderten Diagrammen. Seit dem 05.12. gibt es eine **Ablage für Dateien**: große Dateien vom Handy hochladen, Ergebnisse der Rollen herunterladen (Spec 058; der Test mit einer großen Datei über den öffentlichen Eingang steht nach dem Einspielen aus).

## In Arbeit

Web und R1 sind seit dem 02.12. reine Tile-Setzer wie der Playdate. Nach dem Playdate-Release 0.5 und der Probe an den Geräten und sobald kein Gerät mehr das alte Format abruft, werden alte Renderer und das alte Format mit Zustimmung des Nutzers entfernt.

## Offen

Viel Gebautes wartet auf einen Schalter des Nutzers: GitHub über den Broker, der Bild-Abruf durch den Rahmen über den PikPakFeeder, alle Geräte über den Kartenverteiler, der gemeinsame Eingang auf dem Standardport. Die Härtung H1 braucht vorher die nicht fälschbare Tailnet-Zone. Playdate und R1 müssen sich auf echter Hardware beweisen. Nicht gebaut sind ein eigener Lagebild-Subagent und der Status aus GitHub auf der Architektur-Seite. Die Anbindung fremder MCP-Server über den Broker ist seit dem 13.12. gebaut (Spec 059); es fehlen Einspielen und die erste Verbindung durch den Nutzer.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Container(m1, "Bootstrap und Betrieb", "erreicht", "Server, Rollen, Wartung, Quota")
Container(m2, "Zugang und Geheimnisse", "erreicht", "Frontdoor, GitHub-Login, Broker")
Container(m3, "Eingang und Karten", "erreicht", "Queue, Kartenverteiler, eine Tageskarte")
Container(m4, "Tilemap als einziges Medium", "im Kern gebaut", "Web und R1 folgen")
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
| Playdate | App aus der CI gebaut (Version 0.5 zeichnet Tiles), nicht auf Hardware erprobt |
| Dashboard und Scheduler | Wartung und Erinnerungen gebaut; Lagebild-Subagent offen |
| Queue und Gerätewege | Queue live seit 01.12. für alle Geräteeingaben; Kartenverteiler und Karte bei Abruf gebaut, Kartenweg-Umstellung offen |
| Broker und Zugang | gebaut; GitHub-Umstellung, Zonenbindung und H1 offen |
| Weitere Geräte | Bilderrahmen in Betrieb, Bild-Abruf gebaut; Rabbit R1 gebaut, nicht auf Hardware erprobt |
| Tilemap als einziges Medium | Server, Rahmen und Playdate gebaut; Web und R1 folgen; Abbau des alten Formats später |
| Architektur-Seite | gebaut; andere Repos und GitHub-Status offen |
| Ablage für Dateien | gebaut; Test mit großer Datei über den öffentlichen Eingang offen |
