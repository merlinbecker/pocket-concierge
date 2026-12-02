# 1. Einführung und Ziele

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-02.

## Worum es geht

Pocket Concierge ist ein persönlicher Assistent, der rund um die Uhr auf einem eigenen kleinen Server läuft. Sein Kern ist Claude Code, angemeldet mit dem Abo des Nutzers. Der Assistent nimmt auf, was im Alltag anfällt – Gedanken, To-dos, Termine, kleine Programmieraufträge –, ordnet es und gibt dem Nutzer einen ruhigen Überblick über seinen Tag.

Das Besondere ist die Bedienung. Der Nutzer soll nicht vor einem Chatfenster sitzen müssen. Er spricht unterwegs etwas in ein kleines Gerät, hakt am Abend ein To-do mit der Kurbel ab oder wirft im Vorbeigehen einen Blick auf einen Bilderrahmen an der Wand. Unterstützt werden heute vier Geräte: der Browser, die Spielkonsole Playdate, der Rabbit R1 und ein E-Ink-Bilderrahmen (PicPak). Sie sind bewusst „dumm“: Sie nehmen Eingaben entgegen und zeigen an, was der Server ihnen schickt. Alle Logik liegt auf dem Server.

Auf allen Geräten gibt es dieselbe eine Karte: die Tageskarte „heute“ mit Terminen, To-dos und dem, woran der Nutzer gerade mit dem Concierge arbeitet. Abends zeigt dieselbe Karte den Abschluss des Tages. Alles andere – Antworten, Rückfragen, Quittungen – erscheint kurz als Fenster darüber und verschwindet wieder.

Das Repo ist öffentlich und generisch. Persönliche Inhalte, Namen und Zugangsdaten liegen nur auf dem Server und in privaten Repos. Wer das Projekt nutzt, schneidet es auf seine eigenen Geräte und Anwendungsfälle zu.

```plantuml
@startuml
!include C4_Context.puml
!include stil.puml
Person(n, "Nutzer", "eine Person, oft unterwegs")
System_Ext(geraete, "Geräte", "Web, Playdate, Rabbit R1, Bilderrahmen")
System(pc, "Pocket Concierge", "eigener Server, Claude Code mit Abo")
System_Ext(welt, "Dienste", "GitHub, Transkription, Bilderrahmen-Dienst")
Rel_D(n, geraete, "spricht, hakt ab, schaut hin")
Rel_D(geraete, pc, "Eingaben hin, Tageskarte zurück")
Rel_D(pc, welt, "nur über den Rechte-Broker")
@enduml
```

Das Bild zeigt die Grundidee: Der Nutzer berührt nur Geräte, die Geräte sprechen nur mit dem Server, und der Server erreicht fremde Dienste nur über eine Stelle, die die Zugangsdaten verwahrt.

## Anwendungsfälle

Im Mittelpunkt stehen Ideen und Notizen, die man per Sprache ablädt und später geordnet wiederfindet, To-dos mit Erinnerungen, Termine und das tägliche Lagebild: Was steht heute an, was ist erledigt, was wurde verschoben. Dazu kommen kleine Software-Projekte in eigenen GitHub-Repos, die eine eigene Rolle des Assistenten betreut. Nicht vorgesehen sind dienstliche Daten, ein Betrieb für mehrere Personen und Sprachausgabe. Weitere Menschen gibt es höchstens als Gäste mit eigenem GitHub-Konto, die einzelne Webseiten sehen dürfen.

## Qualitätsziele

Fünf Ziele prägen die Architektur. Ihre Reihenfolge entscheidet, wenn sie sich widersprechen.

| Rang | Ziel | Woran man es merkt |
| --- | --- | --- |
| 1 | **Ablegen geht immer** | Eine Eingabe ist kurz nach dem Hochladen quittiert, auch wenn der Agent gerade pausiert. |
| 2 | **Bedienbar ohne Sprache** | Jede Ansicht lässt sich mit wenigen Tasten bedienen; Abhaken und Auswählen gehen ohne ein Wort. |
| 3 | **Kontrollierte Werkzeuge** | Kein Zugangsdatum liegt beim Agenten; jeder Zugriff nach außen ist erlaubt, protokolliert und widerrufbar. |
| 4 | **Anpassbar** | Ein neues Gerät, ein neuer Dienst oder ein neuer Anwendungsfall braucht keine Änderung am Kern. |
| 5 | **Offline-robuste Geräte** | Ohne Netz geht keine Eingabe verloren; ein abgebrochener Upload setzt später fort. |

Das erste Ziel steht ganz oben, weil ein Assistent, dem man nicht jederzeit etwas zuwerfen kann, im Alltag nicht benutzt wird. Ziel 3 folgt daraus, dass ein Sprachmodell mit Shell-Zugang durch eingeschleuste Anweisungen verführbar ist: Was es nicht in der Hand hat, kann es auch nicht verraten.

## Stand

Der Server läuft seit dem Bootstrap in der Cloud, und der Assistent baut sich seitdem selbst weiter. Gebaut sind die Rollen mit dem Concierge, die Web-Oberfläche, Quota-Steuerung, Erinnerungen, Nachtwartung, die Frontdoor mit Anmeldung, der Rechte-Broker, der Kartenverteiler, die Eingangs-Queue und die Architektur-Seite. Seit dem 01.12. laufen alle Geräteeingaben – Text, Sprache und Interaktionen – über die Eingangs-Queue mit Quittung. Playdate und Rabbit R1 sind gebaut, aber noch nicht auf echter Hardware erprobt. Vieles mit Außenwirkung ist fertig, wartet aber auf einen Schalter des Nutzers: GitHub über den Broker, der Bild-Abruf durch den Bilderrahmen, die Härtung H1. Seit dem 02.12. ist die Tilemap das einzige Darstellungsmittel für Server, Bilderrahmen und Playdate; Web und R1 folgen ([Spec 042](../../specs/README.md)). Einzelheiten stehen in [Kapitel 12](12-meilensteine.md), offene Schalter in [Kapitel 13](13-offene-fragen.md).

## Stakeholder

| Wer | Erwartung |
| --- | --- |
| Nutzer, zugleich Betreiber und Architekt | Ein Assistent, der immer erreichbar ist, den eigenen Alltag kennt und dessen Aufbau er versteht und steuert. |
| Andere, die das Repo nutzen | Ein generischer Stack, den sie auf eigene Geräte und Anwendungsfälle zuschneiden können. |
