# 4. Lösungsstrategie

> Teil der [Architektur nach arc42](README.md).

| Ziel | Ansatz |
| --- | --- |
| Ablegen geht immer | Eingangs-Queue vor allem anderen. Quittung, sobald gespeichert. Agent arbeitet asynchron in Batches. |
| Bedienbar ohne Sprache | Lagebild-Subagent erzeugt zu allem Cheat Sheets, nächste Schritte und Tagesthemen. |
| Viele, sehr unterschiedliche Geräte | Agent erzeugt eine **generische Ansicht**. Ausgabe-Adapter rendern sie pro Gerät. Geräte sind dumm. |
| Kontrollierte Werkzeuge | Rechte- und Tool-Broker als eigener Dienst unter eigener Kennung, Werte in OpenBao. Rollen benutzen Geheimnisse nur stellvertretend nach Freigabe; alles im verketteten Protokoll. Später auch MCP-Server des Agenten. |
| Sicherer Zugang ohne eigene Passwörter | Zwei Zonen mit nicht fälschbarer Erkennung von außen: im Tailnet reicht die Tailscale-Identität, öffentlich nur GitHub-OAuth mit Konto-ID und 2FA. Eine Frontdoor prüft vor jeder Seite und jedem Asset; keine Seite ist je ohne Anmeldung erreichbar. Jede Seite hat eine bewusst gesetzte Zone (`public` = auch von außen mit GitHub-Login, `owner-only` = auch von außen nur Eigentümer, `tailnet-only`). Den Rechte-Broker darf von außen nur der Eigentümer sehen, ändern nur nach einem eigenen GitHub-Step-up des Brokers (Spec 018). Härtung H1 nimmt den Rollen das allgemeine sudo, root-Aufgaben laufen als freigegebene, hash-gebundene Aktionen ([Kapitel 8](08-querschnittliche-konzepte.md#zugang-und-rechte)). |
| Anpassbar | Erweiterungspunkte statt fester Logik: Geräte-Adapter, Broker-Tools, Subagenten und Skills im privaten Workspace. |
| Architektur nachvollziehbar, für alle Repos gleich | Spec Kit und arc42 (ein Kapitel je Datei) in jedem Repo der Bau-Rolle; Diagramme nur als PlantUML mit C4-PlantUML im Markdown, A4 hochkant, Fokus auf das Warum, kein Mermaid, nur lokal gerendert (Verfassung Prinzip VIII). Eine statische Seite `/architektur/` zeigt Specs mit Phase und offenen Fragen und das arc42 aller Repos, gebaut auf dem Server aus dem committeten Stand (Spec 019, ADR 55, 56). |
| Im Rahmen der Quota | Ereignisgesteuert, Leerlauf ohne Modellaufrufe. Bei einem Limit Pause bis zur echten Reset-Zeit, danach geordnet wecken (dringend zuerst, unterbrochene Rollen mit Anstoß zum Weitermachen); Warnung ab 80 % der Woche, Sparbetrieb ab 95 %, Nachtwartung mit festem Budget; Verbrauch je Rolle und Auftrag als gekennzeichnete Schätzung (Spec 003). |
