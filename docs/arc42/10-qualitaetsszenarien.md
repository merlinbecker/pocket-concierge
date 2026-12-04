# 10. Qualitätsszenarien

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-04.

Die Szenarien machen die Qualitätsziele aus [Kapitel 1](01-einfuehrung-und-ziele.md#qualitätsziele) prüfbar. Viele sind als Tests abgesichert; Szenarien zu Teilen hinter Schaltern gelten, sobald der Nutzer umgeschaltet hat.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Container(z1, "Ablegen geht immer", "Ziel 1 und 5", "Quittung ohne Modell, Puffer ohne Netz")
Container(z2, "Bedienbar ohne Sprache", "Ziel 2", "Abhaken, Fenster, Tasten")
Container(z3, "Kontrollierte Werkzeuge", "Ziel 3", "Broker, Zonen, Freigaben")
Container(z4, "Anpassbar", "Ziel 4", "neue Geräte, Rückweg")
Rel_D(z1, z2, "geht vor")
Rel_D(z2, z3, "geht vor")
Rel_D(z3, z4, "geht vor")
@enduml
```

Das Bild zeigt die Rangfolge der Ziele, nach der Konflikte entschieden werden. Die Abschnitte darunter folgen ihr.

## Ablegen geht immer, auch offline

Der Agent pausiert, weil die Quota leer ist, und der Nutzer spricht eine Idee ein. Am Gerät erscheint in unter zwei Sekunden die Quittung „abgelegt“; bearbeitet wird nach dem Reset. Reißt das WLAN beim fünften von zehn Stücken ab, setzt der Upload beim sechsten fort, ohne Duplikate. Ist die Eingangs-Queue kurz nicht erreichbar, nimmt der Server den alten Weg über die Inbox, und der Status warnt. Nach einem Neustart des Servers bleiben Queue und Verlauf erhalten.

Eine Erinnerung für neun Uhr kommt auch in der Quota-Pause spätestens zwei Minuten später als einfache Karte vom Server; „in einer Stunde“ wirkt sofort, ohne Modell. Ein Wochenlimit mit Reset in drei Tagen führt zu keinem einzigen Weckversuch; danach kommt ein dringender Auftrag vor jedem normalen dran.

## Bedienbar ohne Sprache

Der Nutzer hakt auf dem Playdate ab: Web und Bilderrahmen zeigen den Eintrag sofort als vorgemerkt, auch wenn der Concierge in der Pause ist; die bestätigte Karte ersetzt die Vormerkung später. Auf der Quittung einer Eingabe drückt er „Dringend“: Die Queue reiht sofort vor, ohne Concierge und ohne Quota. Abends zeigt jedes Gerät den Abschluss des Tages, ohne dass der Nutzer etwas anfragen muss. Im Zielbild der Tilemap hakt ein einziger Druck ab, ein zweiter macht es rückgängig.

## Kontrollierte Werkzeuge und Zugang

Eine Rolle lädt ein Bild zum Dienst des Bilderrahmens hoch; danach findet eine Suche nach dem Token in allem, was die Rolle erreicht, nichts. Entzieht der Nutzer eine Freigabe oder drückt „alles sperren“, scheitert der nächste Aufruf der Rolle, ohne dass etwas gesendet wird. Nach einem Neustart ist der Tresor versiegelt; Rollen bekommen sofort eine klare Meldung statt zu hängen, der Concierge bittet genau einmal ums Entsperren. Fällt der Broker aus, laufen alle Rollen weiter, nur der Zugriff auf Geheimnisse meldet „nicht erreichbar“.

Wer von außen ohne Anmeldung irgendeine Seite oder ein Asset abruft, bekommt nie Inhalt. Eine gefälschte Tailnet-Identität über Funnel wird vom Tailscale-Dienst gelöscht; die Anfrage gilt als öffentlich. Ein Gast mit Freigabe für eine Seite sieht auf der Startseite nur diese, und die Web-Oberfläche verweigert ihm den Zugang. Der Eigentümer gibt von unterwegs auf der Broker-Seite direkt frei, und im Protokoll steht er aus der Kontenliste des Brokers, nicht aus Angaben der Anfrage.

Eine Rolle will auf den Hauptzweig mergen: Der Broker hält an und fragt; nach der Freigabe geht genau dieser Merge, ein neuer Stand braucht eine neue Freigabe. Eine vertrauliche Karte erreicht kein Gerät mit Freigabe „offen“; senkt der Nutzer die Freigabe eines Geräts, verschwinden vertrauliche Karten dort sofort. Der Nutzer will H1 einschalten, aber die Tailnet-Zone ist noch nachahmbar: Die Prüfung nennt den Grund, und niemand wird ausgesperrt.

## Anpassbar und robust

Ein neues Gerät mit eigenem Profil braucht keine Änderung an Agent oder Queue. Liefert der Agent kaputtes JSON, sieht der Nutzer eine lesbare Textkarte. Schaltet der Nutzer einen neuen Weg zurück, geht der alte sofort wieder, ohne Datenverlust. Ein alter Playdate-Build ohne das neue Tile-Format bekommt weiter Karten im bisherigen Format, bis er aktualisiert ist.
