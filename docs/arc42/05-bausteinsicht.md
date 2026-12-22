# 5. Bausteinsicht

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

Pocket Concierge besteht aus einer Handvoll kleiner Dienste auf einem Server. Jeder hält genau einen Zustand und hat eine Verantwortung. Sie sprechen über lokale Sockets miteinander, an denen der Empfänger nachprüft, welcher Prozess anfragt. Der Kontext mit Nutzer, Geräten und fremden Diensten steht in [Kapitel 3](03-kontextabgrenzung.md).

## Ebene 1: die Dienste im Überblick

Die Dienste lassen sich in zwei Stränge teilen. Der erste trägt Eingaben und Karten: vom Gerät über die Eingangs-Queue zum Concierge und als Tageskarte zurück. Der zweite schützt: Er entscheidet, wer hereinkommt, und verwahrt alles, was geheim ist. Beide Stränge treffen sich nur an zwei Stellen, an der Frontdoor und beim Broker.

### Strang 1: Eingaben und Karten

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(g, "Geräte", "Web, Playdate, R1, Bilderrahmen")
System_Boundary(s, "Server") {
  Container(ps, "pocket-server", "Python", "Gerätezugang, Upload, Transkription")
  Container(eq, "Eingangs-Queue", "Python, SQLite", "ablegen, quittieren, einordnen")
  Container(ro, "Concierge und Rollen", "Claude Code", "denken, ordnen, antworten")
  Container(kv, "Kartenverteiler", "Python, SQLite", "Tageskarte prüfen, rendern, zustellen")
}
Rel_D(g, ps, "Eingabe, Abruf")
Rel_D(ps, eq, "ablegen")
Rel_D(eq, ro, "Themen-Batch")
Rel_U(ro, kv, "Karte")
Rel_U(kv, ps, "Karte je Gerät")
@enduml
```

Das Bild zeigt, warum die Kette so lang ist: Jeder Schritt entkoppelt den nächsten. Das Gerät wartet nicht auf die Transkription, die Queue nicht auf den Agenten, der Agent nicht auf die Geräte. Ein Ausfall oder eine Quota-Pause in der Mitte hält vorne nichts auf.

### Strang 2: Zugang und Geheimnisse

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Nutzer", "Browser")
System_Boundary(s, "Server") {
  Container(fd, "Frontdoor", "nginx", "prüft vor jeder Seite")
  Container(ps, "pocket-server", "Python", "Anmeldung, Seitenrechte")
  Container(br, "Rechte-Broker", "Python, eigene Kennung", "Freigaben, stellvertretende Anfragen")
  ContainerDb(ob, "Tresor", "OpenBao, eigene Kennung", "Werte, versiegelt nach Neustart")
  Container(pv, "root-Helfer", "nur mit H1", "freigegebene root-Aktionen")
}
Rel_D(n, fd, "über Tailscale")
Rel_R(fd, ps, "darf die Anfrage durch?")
Rel_D(fd, br, "Broker-Seite")
Rel_D(br, ob, "")
Rel_D(br, pv, "")
@enduml
```

Das Bild zeigt, warum Geheimnisse und root-Rechte eigene Kennungen bekommen: Die Rollen laufen unter einer gemeinsamen Kennung und könnten alles lesen, was dieser Kennung gehört. Nur was unter einer anderen Kennung liegt und nur über einen Socket mit Identitätsprüfung erreichbar ist, bleibt auch vor einer verführten Rolle geschützt.

## Ebene 2: die Dienste im Einzelnen

### Geräte-Clients

Die Clients sind dünn. Sie nehmen Sprache, Text und Tasten auf, legen jede Eingabe zuerst in einen eigenen Ausgangspuffer und schicken sie im Hintergrund los. Angezeigt wird, was der Server liefert. Der Browser bekommt neue Karten per Push, Playdate und Bilderrahmen fragen ab. Der Rabbit R1 ist eine kleine Webseite in der WebView des Geräts, die der Server selbst ausliefert.

Der Playdate hat seit Version 0.7 einen kleinen Teil in C (Spec 049). Er nimmt das Mikrofon direkt ab, rechnet auf 16 kHz herunter, gleicht den Pegel an und kodiert live mit Opus; Lua steuert nur Start, Ende, Pegelbalken und Upload. Auf dem Server dekodiert der Baustein `opusdec` die Aufnahme mit der System-libopus zu WAV, bevor transkribiert wird. Fehlt der C-Teil oder scheitert er, nimmt die App wie bisher in Lua auf und sagt das sichtbar.

Seit Spec 053 besteht die Playdate-App aus zwei Bausteinen: einem **Kern** (`playdate/kern/`) mit allem, was eine Playdate-App zum Sprechen mit dem Server braucht (Kopplung per Gerätecode, gehaltene Verbindung, Sende-Puffer bis zur Bestätigung, Opus-Aufnahme, Netztest), und der **App** mit Anzeige und Bedienung. Der Kern kennt keine App: Namen, Pfade und Speichernamen bekommt er beim Start. So kann eine zweite Playdate-App denselben Kern nutzen, ohne dass sich etwas an dieser ändert.

Für eine solche zweite App liefert pocket-server seit Spec 054 **Datenpakete** aus: statische Dateien aus Ordnern, die nur die Serverkonfiguration nennt, an gekoppelte Geräte der Art `app`, mit Geräteschlüssel und ETag. Der Server kennt den Inhalt nicht; er reicht Dateien durch, die ein anderer Build auf dem Host ablegt. Seit Spec 055 auch in Teilen (`Range`, 206), weil die Playdate Antworten über etwa 10 KB nicht sicher ganz empfängt.

Gezeichnet wird nur noch mit Tiles aus der gemeinsamen Tilemap. Der Playdate setzt seit Version 0.5 die Tiles, die der Server ihm als Raster schickt, und invertiert für den Fokus; eigene Zeichenlogik hat er nicht mehr. Nur wenn ein Server das neue Format noch nicht kennt oder die Tilemap nicht lädt, zeichnet er wie bisher mit seinem alten Code. Der Bilderrahmen bekommt ein Bild, das der Server aus demselben Raster erzeugt. Web und R1 sind ebenso reine Tile-Setzer: Sie zeichnen dasselbe Raster in ein Canvas, der R1 in der Farbvariante Leuchtorange, und fallen nur ohne neues Format auf ihren alten Renderer zurück.

### Tilemap

Die Tilemap ist kein Dienst, aber ein eigener Baustein, von dem alle Darstellung abhängt. Sie enthält auf einem Bild Schrift in normal und fett, Icons, Kästchen, Linien, Fensterrahmen und die großen Ziffern des Datums. Ihre Quelle ist ein Projekt im Pixel-Editor HansDither, in dem der Nutzer die Tiles selbst bearbeitet. Ein Importwerkzeug bringt jede neue Fassung ins Repo und schreibt dazu eine Beschreibung, die jedem Namen seine Zellen zuordnet; Renderer und Clients lesen nur diese Beschreibung und kennen keine Nummern auswendig. Ein Prüfwerkzeug stellt sicher, dass alle Zeichen und Formen vorhanden sind, die der Renderer braucht. Der Playdate hat die Tilemap im Build, Web und R1 laden sie vom Server.

### Frontdoor

Die Frontdoor ist eine eigene nginx-Instanz vor allen Webseiten des Servers. Vor jeder Seite und jedem Asset fragt sie pocket-server, ob die Anfrage durch darf. Seiten der Rollen meldet man mit einer Zone an: für alle angemeldeten Konten, nur für den Eigentümer oder nur im Tailnet. nginx wurde gewählt, weil es statische Seiten, Push-Verbindungen und Proxys erprobt beherrscht und Sicherheitsupdates bekommt; die Anmeldelogik bleibt dadurch an einer Stelle.

### pocket-server

pocket-server ist der Ort, an dem Geräte und Browser ankommen. Er entscheidet über Anmeldung und Seitenrechte, nimmt Aufnahmen in Stücken entgegen, transkribiert sie und reicht Eingaben an die Eingangs-Queue weiter. Karten und Interaktionen leitet er an den Kartenverteiler. Er hält selbst so wenig Zustand wie möglich: Sitzungen und den alten Bestandsweg für Karten.

### Eingangs-Queue

Die Eingangs-Queue legt jede Eingabe sofort ab und quittiert sie am Herkunftsgerät. Ein kleines Modell ohne Werkzeuge ordnet danach Thema und Priorität zu; versagt es, greifen feste Regeln. Der Concierge holt sich Eingaben themenweise, dringende zuerst, und nur, wenn Quota da ist. Im selben Dienst liegt der Ausgang: Meldungen und Fragen der Rollen an den Nutzer. Eine eigene Seite zeigt, was wo liegt, und erlaubt umzuordnen, zu parken oder zusammenzulegen.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Container(ps, "pocket-server", "", "liefert Eingaben")
Container_Boundary(eq, "Eingangs-Queue") {
  Component(ablage, "Ablage", "", "speichern und quittieren in einem Schritt")
  Component(triage, "Einordnung", "kleines Modell, Regeln", "Thema, Priorität")
  Component(ordnung, "Ordnung", "", "Themen, Plätze, Batches")
  Component(aus, "Ausgang", "", "Meldungen und Fragen der Rollen")
}
Container(con, "Concierge", "", "holt Batches")
Rel_D(ps, ablage, "")
Rel_D(ablage, triage, "")
Rel_D(triage, ordnung, "")
Rel_D(con, ordnung, "nur mit Quota")
Rel_U(con, aus, "")
@enduml
```

Das Bild zeigt, warum Ablegen nie auf ein Modell wartet: Speichern und Quittieren sind ein Schritt; die Einordnung läuft danach und darf auch ganz ausfallen.

### Kartenverteiler

Der Kartenverteiler steht zwischen den Rollen und den Geräten. Er nimmt Karten an, prüft sie, merkt sich, woher sie kommen, und entscheidet je Gerät, ob es sie sehen darf (Vertraulichkeit, Sperre, Zielgerät). Er rendert je Geräteprofil, stellt zu und gleicht ab, wenn irgendwo abgehakt wird. Bei jeder Meldung eines Geräts frischt er die Tageskarte auf und bestellt Fehlendes beim Concierge. Geräte koppeln sich bei ihm mit einem Gerätecode und bekommen einen eigenen Schlüssel. Auf seiner Seite verwaltet der Eigentümer Geräte, Freigaben und den Verlauf. Ganz oben zeigt sie die aktuelle Tageskarte in allen drei Profilen, frisch aus der Tilemap gerendert und mit zuschaltbarem Zellgitter, damit Nutzer und Concierge über das Layout an einer benannten Stelle sprechen können (Spec 043); darunter das ganze Tileset der Tilemap je Farbvariante und Stil (Nachtrag 02.12.). Gespeichert wird dabei nichts, die Bilder des Tilesets hält der Dienst nur im Speicher.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Container(rolle, "Rollen", "", "liefern Karten")
Container_Boundary(kv, "Kartenverteiler") {
  Component(ein, "Einlieferung", "", "Quelle, Prüfung, Fassungen")
  Component(frisch, "Auffrischen", "ohne Modell", "Phase, vergangene Termine")
  Component(wahl, "Auswahl", "", "Vertraulichkeit, Sperre, Zielgerät")
  Component(raster, "Renderer", "Tile-Raster", "je Geräteprofil, Format je Gerät")
  Component(abgl, "Abgleich", "", "Vormerkung beim Abhaken")
}
Container(geraet, "Geräte", "über pocket-server", "melden sich, holen ab")
Rel_D(rolle, ein, "")
Rel_D(ein, frisch, "")
Rel_D(frisch, wahl, "")
Rel_D(wahl, raster, "")
Rel_D(raster, geraet, "")
Rel_U(geraet, abgl, "abhaken")
Rel_U(abgl, ein, "neue Fassung")
@enduml
```

Das Bild zeigt, warum Auswahl und Rendern getrennt sind: Ob ein Gerät eine Karte sehen darf, hängt nicht davon ab, wie sie gezeichnet wird. Der Renderer ist der einzige im ganzen System; er erzeugt das Tile-Raster für die interaktiven Geräte und daraus auch das Bild des Rahmens. Gerendert wird erst beim Abruf und je Fassung und Profil nur einmal; das Ergebnis hält der Dienst im Speicher. Welches Format ein Gerät zuletzt abgerufen hat, das neue Raster oder das alte Karten-JSON, merkt sich der Kartenverteiler und zeigt es auf seiner Seite. So sieht der Eigentümer, wann kein Gerät mehr das alte Format braucht.

Der Kartenverteiler hält je Karte nur die aktuelle Fassung, von der Tageskarte nur die letzte und Fenster bis zur Antwort, höchstens einen Tag; er speichert keine Bilder (ADR 79). Was ein Bilderrahmen gerade zeigt, bleibt, bis er weiterblättert.

### Concierge und Rollen

Der Agent läuft als mehrere Rollen, jede eine eigene Claude-Code-Sitzung mit eigenem Arbeitsverzeichnis, eigenen Regeln und eigener Inbox. Der Concierge ist der einzige Gesprächspartner unterwegs: Er nimmt an, ordnet, verteilt an Arbeitsrollen und liefert die Tageskarte. Arbeitsrollen gibt es als Typen – Bauen, Wissen, Allgemein –, ihre Namen wählt jede Instanz selbst. Rollen reden nur über Inboxen miteinander; ein Watcher weckt sie, wenn Arbeit da ist und die Quota es erlaubt.

### Rechte-Broker und Tresor

Der Broker ist die einzige Stelle, die Geheimnisse benutzen darf. Er läuft unter eigener Kennung vor dem Tresor OpenBao, der nur über einen lokalen Socket erreichbar ist und nach jedem Neustart versiegelt. Rollen und Dienste stellen Anfragen über einen Socket; der Broker erkennt sie am Prozess, prüft die Freigabe, setzt den Schlüssel ein und führt die Anfrage stellvertretend aus. Jede Entscheidung landet in einem Protokoll mit Hash-Kette.

Für GitHub hat der Broker zwei eigene Eingänge, einen für das GitHub-Werkzeug und einen für Git. Beide ordnen jeden Aufruf einer Regel zu – lesen, arbeiten oder nur mit Freigabe – und setzen das Token erst nach der Prüfung ein. Ein Push landet zunächst in einer Quarantäne neben einem Spiegel und geht erst weiter, wenn er die Regeln erfüllt.

### Claude-Anmeldung (im Broker)

Auch die Anmeldung der Rollen bei Claude verwaltet der Broker (Spec 061). Er hält das langlebige Token im Tresor, kennt den Ablauf, erinnert rechtzeitig und kann es über „Claude neu anmelden“ selbst holen, indem er das offizielle `claude setup-token` steuert. Gestartet wird aber aus einer Kopie, die root über den Spool ablegt, weil der Tresor nach einem Neustart versiegelt ist. Welche Anmeldung eine Rolle nutzt, entscheidet `pocket-run` beim Start: die eigene mit Remote Control, solange sie gilt, sonst das Token.

### MCP-Gateway (im Broker)

Dienste Dritter mit eigenem MCP-Server (Vorlage: ein Diktiergerät-Dienst) hängen nicht direkt an den Rollen, sondern am Broker (Spec 059). Der Broker meldet sich per OAuth selbst beim Dienst an und hält Registrierung und Tokens im Tresor. Rollen starten über ihre `.mcp.json` die kleine Brücke `pocket-mcp`, die jede Nachricht über den Rollen-Socket an den Broker reicht. Dort entscheidet die Freigabe der Rolle, welche Werkzeuge sie sieht und rufen darf.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Person(n, "Nutzer", "meldet sich einmal je Dienst an, gibt Werkzeuge frei")
Container_Boundary(s, "Server") {
  Component(ro, "Rolle", "Claude Code", ".mcp.json: pocket-mcp <dienst>")
  Component(bz, "pocket-mcp", "stdio-Brücke", "ohne Geheimnis, nur Standardbibliothek")
  Component(gw, "MCP-Gateway", "im Rechte-Broker", "Rolle erkennen, Werkzeuge filtern, Token einsetzen und erneuern, protokollieren")
  ComponentDb(ob, "Tresor", "OpenBao", "Registrierung, Access- und Refresh-Token")
}
System_Ext(d, "MCP-Dienst", "OAuth, Streamable HTTP")
Rel_D(ro, bz, "stdio")
Rel_D(bz, gw, "Unix-Socket")
Rel_R(gw, ob, "")
Rel_D(gw, d, "HTTPS mit Bearer")
Rel(n, gw, "/broker/: verbinden, freigeben")
@enduml
```

Das Bild zeigt, warum das Token nie bei der Rolle ankommt: Zwischen Rolle und Dienst liegt immer der Broker, und die Brücke kennt nur den Namen des Dienstes. Werkzeuge stehen als Positivliste in der Freigabe; `login` und `logout` sind fest gesperrt, Ressourcen und Prompts ebenso.

### Ablage für Dateien

Ein festes Verzeichnis auf dem Server, das die Web-Oberfläche und alle Rollen teilen (Spec 058). Der Nutzer lädt auf der Seite „Dateien“ hoch, auch große PDFs vom Handy, und lädt Ergebnisse der Rollen herunter; die Rollen lesen und schreiben dasselbe Verzeichnis mit gewöhnlichen Dateibefehlen. Es gibt keinen eigenen Dienst: pocket-server bedient die Seite, die Frontdoor lässt große Uploads ungepuffert durch.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Eigentümer", "Browser oder Handy")
Container(fd, "Frontdoor", "nginx", "Anmeldung, Grenze je Upload, kein Puffern")
Container(ps, "pocket-server", "Seite Dateien", "nur Eigentümer, Namen säubern, nie überschreiben")
ContainerDb(ab, "Ablage", "Verzeichnis", "gemeinsame Gruppe, setgid")
Container(ro, "Rollen", "Claude Code", "legen Ergebnisse ab")
Container(co, "Concierge", "", "bekommt einen Hinweis")
Rel_D(n, fd, "hochladen, herunterladen")
Rel_D(fd, ps, "Strom")
Rel_D(ps, ab, "temporäre Datei, dann Name")
Rel_U(ro, ab, "lesen, schreiben")
Rel_R(ps, co, "Inbox: Name, Größe, Pfad")
@enduml
```

Das Bild zeigt, warum es keinen neuen Dienst braucht: Die Ablage ist nur ein Verzeichnis, Anmeldung und Rechte kommen von der Web-Oberfläche, die es schon gibt, und die Rollen brauchen kein neues Werkzeug. Warum Dateisystem statt Broker oder Drive: ADR 84 in [Kapitel 9](09-architekturentscheidungen.md).

### root-Helfer (nur mit H1)

Mit der Härtung H1 verlieren die Rollen das allgemeine root-Recht. Was dann noch root braucht, beschreibt ein Katalog in einem kleinen root-Helfer. Er macht aus jeder Anfrage einen festen Befehl mit Prüfsumme; der Broker zeigt ihn dem Nutzer wörtlich, und ausgeführt wird nur, was genau so freigegeben wurde.

### Zeitgeber und Watcher

systemd-Timer erledigen, was keine Intelligenz braucht: Erinnerungen zustellen, die Quota beobachten, nachts warten und aktualisieren. Der Watcher ist die einzige Stelle, die in die Sitzungen der Rollen tippt; seine Schleifenbremse begrenzt, wie oft eine Rolle eine andere wecken kann (Spec 068), und glaubt dabei nur Absendern, die der Broker bezeugt hat (Spec 069). Einen Timer, der den Concierge weckt, gibt es bewusst nicht.

### Architektur-Seite

Ein Generator baut aus dem committeten Stand aller Bau-Repos eine statische Seite mit Specs und arc42, ohne Netz und mit lokal gerenderten Diagrammen. Er liest nur Git und schreibt nur die Ausgabe; mit dem Browser spricht allein die Frontdoor.

## Begriffe der Vision und was heute daraus wurde

Die [Vision](../vision.md) nennt die Bausteine nach ihrer Aufgabe. Die Tabelle ordnet sie den heutigen Diensten zu.

| Vision | Heute |
| --- | --- |
| Device-Gateway | Gerätezugang in pocket-server, Auswahl und Ausgabe im Kartenverteiler |
| Eingangs-Queue | eigener Dienst mit Einordnung durch ein kleines Modell |
| Intake-Agent | Transkription in pocket-server, Einordnung in der Eingangs-Queue |
| Main-Agent | Concierge und Rollen als getrennte Claude-Code-Sitzungen |
| Rechte- und Tool-Broker | Rechte-Broker vor OpenBao; Anbindung fremder MCP-Server noch nicht gebaut |
| Scheduler | systemd-Timer; der Concierge selbst wird nie zeitgesteuert geweckt |
| Lagebild-Subagent | nicht gebaut; das Lagebild führt der Concierge selbst |

## Anhang: Dienste und Stand

| Dienst | Verantwortung | Stand |
| --- | --- | --- |
| Frontdoor | Ein Eingang für alle Webseiten, Prüfung vor jeder Seite und jedem Asset | gebaut, an |
| pocket-server | Anmeldung, Seitenrechte, Geräte-API, Upload in Stücken, Transkription, Weichen zu Queue und Kartenverteiler | gebaut, an |
| Eingangs-Queue | Ablegen, Quittung am Herkunftsgerät, Einordnung, Themen-Batches, Ausgang, eigene Seite | gebaut, live seit 01.12.: alle Geräteeingaben laufen darüber |
| Kartenverteiler | Geräte und Schlüssel, Kopplung, Auswahl, Auffrischen bei Abruf, Rendern, Zustellen, Abgleich, eigene Seite | gebaut, an, parallel zum alten Kartenweg |
| Tile-Raster-Renderer | Ein Renderer für alle Profile, Raster aus Tile-Nummern, Rahmenbild aus dem Raster, Formatweiche je Anfrage | gebaut (Spec 042); Playdate und Rahmen nutzen ihn, Web und R1 folgen |
| Concierge und Rollen | Annehmen, ordnen, bauen, Wissen pflegen | gebaut |
| Rechte-Broker | Freigaben, stellvertretende Anfragen, Konten der Webseite, GitHub als Fähigkeit, privilegierte Aktionen, Protokoll | gebaut, an; GitHub-Weg nach Umstellung durch den Nutzer |
| Tresor (OpenBao) | Werte, versiegelt nach Neustart | gebaut, an |
| root-Helfer | Katalog freigegebener root-Aktionen | gebaut, wirkt nur mit H1 |
| Ablage für Dateien (pocket-server) | Hochladen, Herunterladen und Löschen auf der Seite „Dateien“, gemeinsames Verzeichnis mit den Rollen | gebaut, Standard an (Spec 058) |
| Upload-Dienst für den Bilderrahmen | Lädt die Tageskarte zu festen Zeiten über den Broker hoch | gebaut, Standard aus; entfällt mit dem Bild-Abruf |
| Zeitgeber und Watcher | Erinnerungen, Quota, Nachtwartung, Wecken der Rollen | gebaut |
| Architektur-Seite | Specs und arc42 aller Bau-Repos | gebaut, an |
