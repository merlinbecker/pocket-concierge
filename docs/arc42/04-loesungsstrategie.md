# 4. Lösungsstrategie

> Teil der [Architektur nach arc42](README.md).

| Ziel | Ansatz |
| --- | --- |
| Ablegen geht immer | Eingangs-Queue vor allem anderen. Quittung, sobald gespeichert. Agent arbeitet asynchron in Batches. |
| Bedienbar ohne Sprache | Lagebild-Subagent erzeugt zu allem Cheat Sheets, nächste Schritte und Tagesthemen. |
| Viele, sehr unterschiedliche Geräte | Agent erzeugt eine **generische Ansicht**. Ausgabe-Adapter rendern sie pro Gerät. Geräte sind dumm. |
| Kontrollierte Werkzeuge | Rechte- und Tool-Broker als einziger MCP-Server des Agenten. Tokens nur dort. |
| Anpassbar | Erweiterungspunkte statt fester Logik: Geräte-Adapter, Broker-Tools, Subagenten und Skills im privaten Workspace. |
| Im Rahmen der Quota | Ereignisgesteuert, Leerlauf ohne Modellaufrufe, Nachtwartung mit festem Budget. |
