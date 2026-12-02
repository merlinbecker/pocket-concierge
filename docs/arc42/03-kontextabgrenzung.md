# 3. Kontextabgrenzung

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-01.

## Fachlicher Kontext

Fachlich hat Pocket Concierge nur einen Gegenüber, den Nutzer. Er erreicht den Assistenten über vier Geräte, die sich stark unterscheiden. Der Browser kann alles, der Playdate und der Rabbit R1 nehmen Sprache auf und lassen To-dos abhaken, der Bilderrahmen zeigt nur an. Gemeinsam ist ihnen, dass sie dieselbe Tageskarte zeigen und Eingaben in dieselbe Eingangs-Queue legen.

Auf der anderen Seite stehen die Dienste, die der Assistent für seine Arbeit braucht: GitHub für Code-Projekte, eine Transkription für Sprache, der Dienst des Bilderrahmens und Anthropic als Anbieter der Modelle. Alles, was dafür ein Zugangsdatum braucht, geht über den Rechte-Broker. Die Rollen selbst kennen keine Schlüssel.

```plantuml
@startuml
!include C4_Context.puml
!include stil.puml
Person(n, "Nutzer")
System_Ext(web, "Browser", "Web-Oberfläche, alle Funktionen")
System_Ext(klein, "Playdate, Rabbit R1", "sprechen, abhaken")
System_Ext(rahmen, "Bilderrahmen", "zeigt nur an")
System(pc, "Pocket Concierge", "nimmt auf, ordnet, zeigt den Tag")
System_Ext(dienste, "Dienste mit Zugangsdaten", "GitHub, Transkription, Rahmen-Dienst")
Rel_D(n, web, "")
Rel_D(n, klein, "")
Rel_D(n, rahmen, "schaut hin")
Rel_D(web, pc, "")
Rel_D(klein, pc, "")
Rel_D(rahmen, pc, "holt sein Bild")
Rel_D(pc, dienste, "über den Broker")
@enduml
```

## Technischer Kontext

Technisch gibt es genau zwei Wege hinein, beide über Tailscale. Aus dem eigenen Tailnet bringt jede Anfrage eine Identität mit, die der Tailscale-Dienst bezeugt. Über Funnel kommt man aus dem Internet; dort zählt nur die Anmeldung mit GitHub, oder, für Geräte, ein eigener Geräteschlüssel. Für den Eigentümer macht es seit dem 01.12. keinen Unterschied mehr, auf welchem Weg er kommt: Mit GitHub angemeldet darf er von außen alles, was er auch im Tailnet darf (siehe [Kapitel 8](08-querschnittliche-konzepte.md#zugang-und-rechte)).

```plantuml
@startuml
!include C4_Context.puml
!include stil.puml
System_Ext(ts, "Tailscale", "Tailnet mit Identität, Funnel öffentlich")
System_Ext(ghl, "GitHub-Anmeldung", "einzige Anmeldung von außen")
System_Ext(feeder, "PikPakFeeder", "fragt beim Aufwachen des Rahmens")
System(pc, "Pocket Concierge", "ein Server ohne offenen Port")
System_Ext(anth, "Anthropic", "Claude-Modelle über das Abo")
System_Ext(stt, "Transkription", "lokal oder Voxtral")
System_Ext(gh, "GitHub", "Repos, API, Git")
Rel_D(ts, pc, "Browser und Geräte")
Rel_U(pc, ghl, "OAuth")
Rel_D(feeder, ts, "Bild-Abruf")
Rel_D(pc, anth, "Rollen, Triage")
Rel_D(pc, stt, "Audio, optional")
Rel_D(pc, gh, "über den Broker")
@enduml
```

Die Nachbarn im Einzelnen:

| Nachbar | Was fließt | Warum so |
| --- | --- | --- |
| Tailscale | Alle Anfragen von Browsern und Geräten | Kein offener Port, Identität ohne eigenes Passwort, Zugriff von allen eigenen Geräten. |
| GitHub-Anmeldung | Kurzer OAuth-Ablauf, danach nur die Konto-ID | Einziger Login von außen; der Server speichert kein Passwort und verwirft das Token sofort. |
| Anthropic | Prompts und Antworten der Rollen; die kurze Einordnung neuer Eingaben | Abo statt Abrechnung je Token, damit die Kosten planbar bleiben. |
| Transkription | Audio hin, Text zurück | Standard ist lokal; Audio geht nur an Mistral (Voxtral), wenn die Instanz das ausdrücklich so konfiguriert, und dann mit dem Schlüssel im Broker. |
| GitHub (Repos) | Code der Bau-Rolle | Ziel ist „Fähigkeit statt Geheimnis“: Werkzeuge der Rolle enden im Broker, der das Token einsetzt. Bis der Nutzer umstellt, arbeitet die Bau-Rolle noch mit eigenem Token. |
| PikPakFeeder und Bilderrahmen | Beim Aufwachen des Rahmens fragt der Feeder nach dem aktuellen Bild | Der Server braucht keinen Zeitplan, der Rahmen zeigt den Stand seiner Weckzeit. Der Abruf-Schlüssel öffnet nur dieses eine Bild. Umgestellt wird erst durch den Nutzer; bis dahin lädt ein Dienst das Bild zu festen Zeiten hoch. |
| Rabbit R1 und Playdate | Geräte-API mit Geräteschlüssel, Kopplung per Gerätecode | Beide können kein Tailscale; sie kommen über den öffentlichen Eingang, aber nur, wenn der Nutzer das mit zwei Schaltern erlaubt. |