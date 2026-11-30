# 1. Einführung und Ziele

> Teil der [Architektur nach arc42](README.md).

**Pocket Concierge** ist ein persönlicher Always-on-Agent auf Basis von Claude Code. Er läuft auf einer eigenen VM und hält Ordnung in allem, was im Alltag anfällt. Bedient wird er von einem vollwertigen HTML-Dashboard und von sehr eingeschränkten Geräten: Handhelds, E-Ink-Displays, Smart Glasses.

## Anwendungsfälle

| Bereich | Beispiele |
| --- | --- |
| Ideen und Notizen | Gedanken per Sprache abladen, später geordnet wiederfinden |
| To-dos | Listen anlegen und nachführen, Erledigtes abhaken, Offenes erinnern |
| Erinnerungen und Kalender | Termine eintragen, an Fristen und Notizen erinnern |
| Mails | Zusammenfassen, Entwürfe vorbereiten, Wichtiges hervorheben |
| Lagebild | Was läuft gerade, was ist heute passiert, was steht morgen an |
| Kleine Code-Projekte | Private GitHub-Repos: Issues, kleine Änderungen, Pull Requests |

Nicht vorgesehen: dienstliche Daten, Mehrbenutzerbetrieb, Sprachausgabe. Weitere Personen gibt es höchstens als Gäste mit eigenem GitHub-Konto für einzelne Webseiten ([Spec 017](../../specs/017-web-konten/spec.md)).

## Qualitätsziele

| Priorität | Qualitätsziel | Messbar als |
| --- | --- | --- |
| 1 | Ablegen geht immer | Eingabe ist < 2 s nach Upload-Ende quittiert, auch wenn der Agent pausiert |
| 2 | Bedienbar ohne Sprache | Jede Ausgabe enthält auswählbare nächste Schritte |
| 3 | Kontrollierte Werkzeuge | Kein Token im Agenten; jeder Tool-Aufruf ist erlaubt, protokolliert und widerrufbar (heute erfüllt für Dienste über den Broker; GitHub erst nach der Umstellung, ADR 58) |
| 4 | Anpassbar | Neues Gerät, neues Tool oder neuer Anwendungsfall ohne Änderung am Kern |
| 5 | Offline-Robustheit der Clients | Keine Eingabe geht verloren; Upload setzt nach Abbruch fort |

## Stand (2026-11-30)

Gebaut und standardmäßig an: Concierge und Rollen, Web-UI im Playdate-Format, Quota-Management, Erinnerungen, Wartungsfenster, Frontdoor mit Anmeldung über die Tailnet-Identität, Rechte-Broker mit OpenBao, Architektur-Seite. Die GitHub-Anmeldung von außen wirkt, sobald der Nutzer die Werte der OAuth App im Broker einträgt. Gebaut, aber standardmäßig aus bzw. parallel zum Bestand: öffentlicher Eingang auf 443, Härtung H1, GitHub über den Broker, Kartenverteiler, Eingangs-Queue mit Triage, Bilderrahmen-Upload. Noch nicht gebaut: Playdate auf echter Hardware, Brille G1, Lagebild-Subagent, Broker als MCP-Server. Einzelheiten: [Kapitel 12](12-meilensteine.md), Schalter: [Kapitel 7](07-verteilungssicht.md#schalter-und-standardwerte).

## Stakeholder

| Rolle | Erwartung |
| --- | --- |
| Betreiber und Nutzer (eine Person) | Ein Assistent, der immer erreichbar ist und den eigenen Alltag kennt |
| Andere, die das Repo nutzen | Generischer Stack, den sie auf eigene Geräte und Anwendungsfälle zuschneiden |
