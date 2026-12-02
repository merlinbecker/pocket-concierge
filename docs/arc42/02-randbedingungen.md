# 2. Randbedingungen

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-01.

Pocket Concierge entsteht unter wenigen, aber harten Vorgaben. Die meisten Entscheidungen in diesem Dokument lassen sich auf eine davon zurückführen.

## Eine Person, ein Server

Eine einzige Person betreibt und nutzt die Instanz, häufig nur vom Handy aus. Daraus folgt vieles: Es gibt genau ein GitHub-Konto, also keine Pflicht-Reviews durch Dritte; der Tresor hat genau einen Schlüssel; Umstellungen müssen mit einer Probe und einem Rückweg kommen, weil niemand sonst eingreifen kann. Alles läuft auf einem kleinen Linux-Server, standardmäßig in der Hetzner Cloud, angelegt mit Pulumi über einen GitHub-Workflow. Der Host-Teil ist anbieterunabhängig und läuft auf jedem Ubuntu-Server, auch auf einem Raspberry Pi. Einmal angelegt, wird der Server nie neu gebaut; Änderungen kommen mit einem Update-Befehl, damit Anmeldungen, Inboxen und der versiegelte Tresor erhalten bleiben.

## Claude Code mit Abo

Der Agent ist Claude Code, angemeldet mit dem Abo des Nutzers. Gearbeitet wird innerhalb der Abo-Quota mit einem Fünf-Stunden-Fenster und einem Wochenlimit; eine Abrechnung je Token gibt es bewusst nicht. Eine dokumentierte Schnittstelle für den Verbrauch fehlt. Verlässlich sind nur die Limit-Meldung mit Reset-Zeit und die Prozentwerte, die Claude Code an eine Statuszeile übergibt. Daraus folgt eine eigene, passive Quota-Steuerung ([Kapitel 8](08-querschnittliche-konzepte.md#quota-warten-statt-scheitern)).

## Öffentliches Repo

Das Repo ist öffentlich, ebenso die Logs seiner Workflows und alle Artefakte, die die CI baut. Persönliche Daten, Hostnamen, Rollennamen und Zugangsdaten gehören deshalb nie hinein. Persönliche Werte für die Provisionierung liegen als GitHub-Secrets vor, Geheimnisse im laufenden Betrieb nur im Tresor auf dem Server. Auch die App für den Playdate, die die CI baut, enthält weder Serveradresse noch Schlüssel.

## Zugang nur über Tailscale

Der Server hat keinen offenen Port und kein SSH von außen. Hinein kommt man nur über Tailscale: aus dem eigenen Tailnet oder, auf Wunsch, über Tailscale Funnel aus dem Internet. Funnel kennt nur wenige feste Ports und je Port nur einen Empfänger, und die Identitätsangaben setzt allein der Tailscale-Dienst. Von außen meldet man sich ausschließlich mit GitHub an, weil nur dort die Angabe zur Zwei-Faktor-Anmeldung dokumentiert ist. Ein eigenes Passwort gibt es nicht.

Grundsatz des Nutzers: Keine Seite hinter dem Eingang ist je ohne Anmeldung erreichbar, auch kein Skript, kein Bild und kein Stil. Einzige Ausnahmen sind die Anmeldeseite selbst und die Endpunkte, die Geräte mit ihrem eigenen Schlüssel ansprechen.

## Geräte mit engen Grenzen

Die Geräte setzen den Rahmen für die Darstellung:

- **Playdate:** 400 × 240 Pixel, 1 Bit, WLAN, Mikrofon, Kurbel. Netz nur bei geöffneter App, kein Push, kein Tailscale.
- **Rabbit R1:** Apps („Creations“) sind Webseiten in einer WebView, installiert per QR-Code; kein Tailscale, keine GitHub-Anmeldung.
- **PicPak (E-Ink-Bilderrahmen):** zeigt nur ein Bild 400 × 300 in vier Farben und wacht selten auf.
- **Browser:** voller Funktionsumfang, dient zugleich als Simulator für die kleinen Geräte.

## Dokumentation

Jedes Repo der Bau-Rolle arbeitet mit Spec Kit und führt seine Architektur als arc42, ein Kapitel je Datei. Diagramme entstehen nur als PlantUML mit C4-PlantUML direkt im Markdown, passen auf DIN A4 hochkant und werden nur lokal gerendert, nie über einen fremden Online-Dienst. Mermaid ist ausgeschlossen.

```plantuml
@startuml
!include C4_Context.puml
!include stil.puml
Person(n, "Nutzer", "eine Person, Handy, Geräte")
System_Ext(ts, "Tailscale", "Tailnet oder Funnel, einziger Weg hinein")
System(srv, "Ein Linux-Server", "kein offener Port, nie neu gebaut")
System_Ext(cc, "Claude Code", "Abo, Fünf-Stunden- und Wochenlimit")
System_Ext(gh, "Öffentliches Repo", "nur Generisches, keine Geheimnisse")
Rel_D(n, ts, "")
Rel_D(ts, srv, "")
Rel_D(srv, cc, "arbeitet in der Quota")
Rel_D(gh, srv, "Updates per Befehl")
@enduml
```
