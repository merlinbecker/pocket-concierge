# 8. Querschnittliche Konzepte

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

Dieses Kapitel erklärt die Ideen, die sich durch mehrere Bausteine ziehen. Wer nur wenig Zeit hat, liest die ersten drei Abschnitte: Sie beschreiben, wie aus einer Karte ein ruhiges Bild auf jedem Gerät wird.

## Eine Karte für den ganzen Tag

Der Agent beschreibt seine Ausgaben nicht als Bildschirm, sondern als Karte nach einer festen Sprache, der [Karten-DSL](../karten-dsl.md). Er liefert Daten – Termine, To-dos, was gerade dran ist –, und der Server gestaltet. So muss der Agent keinen Platz planen, und die Karte sieht auf jedem Gerät gleich aufgeräumt aus. Jede Karte wird geprüft, bevor ein Gerät sie sieht; was nicht passt, wird gekürzt oder repariert, und was gar nicht passt, wird zur Textkarte.

Seit dem 01.12. gibt es nur noch eine einzige Übersichtskarte, die **Tageskarte „heute“**. Sie zeigt drei Termine, drei To-dos und einen Abschnitt „Gerade dran“, also das, woran der Nutzer gerade mit dem Concierge sitzt. Was nicht passt, zählt die Karte in „+n weitere“. Abends wird dieselbe Karte zur **Abschluss-Ansicht**: Liefert der Concierge sie in der Phase „abend“ mit den Listen „erledigt“ und „verschoben“, zeigen alle Geräte statt der offenen To-dos diese beiden Abschnitte und darüber den nächsten Termin. Eine eigene Abendkarte gibt es nicht mehr. Die Ansicht schaltet erst um, wenn der Abschluss wirklich geliefert ist; sonst wären die To-dos ab dem frühen Abend verschwunden, ohne dass etwas an ihre Stelle tritt.

Alles andere – Antworten, Rückfragen, Quittungen, Erinnerungen – ist keine eigene Ansicht, sondern ein **Fenster** über der Tageskarte. Es erscheint, wird gelesen oder beantwortet und verschwindet wieder. Interaktive Geräte bekommen diese Fenster immer, der Bilderrahmen nie.

## Tilemap als einziges Medium

> **Gebaut am 02.12. ([Spec 042](../../specs/README.md)):** Renderer, Auslieferung, Bild des Rahmens, Playdate, Web und R1. Alle Geräte setzen nur noch Tiles; das alte Format bleibt als Rückfall, bis kein Gerät es mehr abruft.

Drei Renderer für dieselbe Karte liefen auseinander, und der Playdate zeigte die Tageskarte nie im richtigen Layout. Die Antwort ist radikal einfach: **Es gibt nur noch einen Renderer, und er sitzt im Server.** Er macht aus Karte und Geräteprofil ein Raster aus Zellen zu 8 × 16 Pixeln, und jede Zelle ist nur eine Nummer in einer gemeinsamen Tilemap. Schrift, Icons, Linien, Kästchen, Fensterrahmen und die großen Ziffern des Datums sind alle Tiles dieser einen Tilemap. Die Geräte bekommen nur noch Breite, Höhe und die Liste der Nummern und setzen Tiles. Auch das Bild für den Bilderrahmen entsteht aus demselben Raster, mit vier Farben. Nirgends wird mehr Schrift an der Tilemap vorbei gezeichnet.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
ComponentDb(tm, "Tilemap", "aus dem HansDither-Projekt", "Schrift, Icons, Linien")
Component(karte, "Tageskarte, Fenster", "Daten", "Termine, To-dos, Antworten")
Component(r, "Ein Renderer im Server", "je Geräteprofil", "Karte zu Raster aus Tile-Nummern")
Component(weiche, "Formatweiche", "je Anfrage", "Raster oder altes Karten-JSON")
Component(geraete, "Playdate, später Web und R1", "setzen nur Tiles", "Fokus durch Invertieren")
Component(bild, "Bild für den Rahmen", "aus demselben Raster", "vier Farben")
Rel_D(tm, r, "")
Rel_D(karte, r, "")
Rel_D(r, weiche, "Raster")
Rel_D(weiche, geraete, "Hülle mit Raster")
Rel_D(r, bild, "Raster")
@enduml
```

Das Bild zeigt, warum es nur noch einen Weg gibt: Jede Form auf jedem Gerät stammt aus derselben Tilemap und demselben Raster. Ein Fehler wird an einer Stelle behoben, und ein Abgleich zwischen mehreren Renderern entfällt.

**Die Zelle ist ein halbes Tile.** Die Tilemap stammt aus einem gemeinsam im Pixel-Editor HansDither gepflegten Projekt mit Tiles zu 16 × 16 Pixeln. Dort liegt die Schrift schon mit zwei Zeichen je Tile. Schneidet man jedes Tile in eine linke und eine rechte Hälfte, ist jedes Zeichen genau eine Zelle, ein Icon zwei Zellen nebeneinander und eine große Ziffer drei mal drei Zellen. Die Nummer einer Zelle ergibt sich allein aus ihrer Stelle im Projekt; es gibt keine zweite Zählung, die auseinanderlaufen könnte. Darum bleiben Tiles an ihrem Platz, und Neues kommt nur in freie Felder. Der Nutzer bearbeitet die Tiles im Editor, ein Importwerkzeug bringt sie ins Repo und prüft, dass alles da ist, was der Renderer braucht.

**Invertieren statt doppelter Tiles.** Jede Nummer im Raster trägt neben der Zelle einige Bits für den Stil. Das wichtigste kehrt Tinte und Papier um: So entstehen der Datumsblock, der erste Termin, der heutige Wochentag und der Fokus, ohne dass die Tilemap jedes Zeichen ein zweites Mal enthält. Die übrigen Stilbits nutzt nur das Bild des Rahmens für Rot und Gelb; Geräte mit zwei Farben setzen sie nie.

**Ein Raster je Profil.** Jedes Geräteprofil hat feste Rastermaße und eine Farbvariante der Tilemap (siehe Anhang). Der Playdate und der Browser bekommen 50 × 15 Zellen in Schwarz und Weiß, der R1 30 × 17 Zellen mit Leuchtorange als Papier, der Rahmen 46 × 17 Zellen mit weißem Rand. Das Layout des Rahmens rastet dadurch auf die Zellen ein und wirkt etwas gröber als früher; das ist der Preis dafür, dass es keine Formen am Raster vorbei mehr gibt. Antworten und Rückfragen kommen als eigenes, kleineres Raster mit Rahmen und Titel, das das Gerät als Fenster über die Tageskarte legt; ist es höher als der Bildschirm, scrollt es zeilenweise, Titel und Fußzeile bleiben stehen. Eine Auswahl mit `action: close` (Spec 052, etwa „Okay“ auf der Quittung) wird im Raster zu einem Fokusziel `close` und ersetzt die Zeile „Zurück“; die Clients brauchen dafür nichts Neues.

**Kein Aktionsmenü.** Jedes Fokusziel im Raster trägt seine fertige Interaktion und die Tiles der Vormerkung. A bzw. die Seitentaste hakt ein To-do direkt ab, ein zweiter Druck macht es wieder offen. Auswahlmöglichkeiten einer Rückfrage sind Zeilen im Fenster. Den Fokus bewegt das Gerät selbst, ohne Rundweg zum Server, damit es auch offline flüssig bleibt. Das Gerät braucht dafür kein Wissen über Karten: Es invertiert die Zellen des Fokusziels, schickt dessen Interaktion und setzt dessen Vormerkung.

**Über das Layout sprechen.** Weil jede Stelle der Karte eine Zelle mit einer Nummer ist, lässt sie sich eindeutig benennen. Die Seite des Kartenverteilers zeigt die aktuelle Tageskarte in allen Profilen als Bild des Servers und legt auf Wunsch das Zellgitter darüber; Zeigen auf eine Zelle nennt Spalte, Zeile, Tile und Stil (Spec 043). Bild und Gitter kommen aus demselben Raster, darum passen sie Zelle für Zelle, und der Browser rendert dafür nichts selbst. Darunter zeigt die Seite das ganze Tileset, also die Tabelle der Tilemap in jeder Farbvariante und jedem Stil; Zeigen auf ein Tile nennt seine ID, sein Zeichen bzw. seinen Glyph und das HansDither-Tile, in dem es bearbeitet wird (Nachtrag 02.12. zu Spec 043).

**Formatweiche mit Rückfall.** Der Umstieg geschieht ohne Ausfall. Ein Gerät sagt bei jeder Anfrage, ob es Raster versteht; nur dann bekommt es Raster, sonst die Karten wie bisher. Ein neues Gerät an einem alten Server merkt das an der Antwort und fällt selbst auf seinen alten Zeichenweg zurück. Der Kartenverteiler zeigt je Gerät, welches Format es zuletzt genutzt hat. Das alte Format, der Renderer im Browser, der alte Zeichencode des Playdate und das alte Rahmenbild werden erst entfernt, wenn kein Gerät mehr das alte Format nutzt und der Nutzer zustimmt.

## Der Agent wird nie von selbst tätig

Eine Entscheidung des Nutzers prägt den Zeitablauf: Der Concierge arbeitet nie nach Uhrzeit und nie aus eigenem Antrieb. Auslöser ist immer, dass der Nutzer etwas sagt oder ein Gerät sich meldet.

Damit die Tageskarte trotzdem aktuell bleibt, prüft der Kartenverteiler sie bei jeder Meldung eines Geräts. Was sich deterministisch ausrechnen lässt – die Tageszeit, vorbeigegangene Termine, ein veraltetes „Gerade dran“ –, rechnet er selbst aus und legt es als abgeleitete Fassung ab. Fehlt etwas, das nur der Concierge liefern kann, bestellt er es genau einmal je Anlass: morgens die Tageskarte, ab dem Abend den Abschluss. Wie oft danach noch Geräte fragen, ändert daran nichts. Der Bilderrahmen passt in dieses Bild, weil er sein Bild beim Aufwachen selbst holt.

Ein Gerät bekommt dabei immer eine Tageskarte für heute. Als geliefert zählt nur eine Tageskarte, die der Concierge selbst geschickt hat; Karten anderer Quellen, etwa aus einem Testlauf, verdrängen sie nicht und unterdrücken auch die Bestellung nicht. Fehlt die Karte des Tages, rollt der Kartenverteiler die letzte Tageskarte des Concierge ohne Modell auf heute vor: neues Datum und neue Tageszeit, keine Termine von gestern, kein „Gerade dran“, kein Abschluss, aber dieselben To-dos und dasselbe Thema. Diese Fassung ist als vorgerollt gekennzeichnet, und die echte Lieferung ersetzt sie wie jede neue Fassung. So sieht der Nutzer morgens nie die Karte von gestern oder eine fremde, sondern einen ehrlichen Stand, bis der Concierge nachliefert.

Erinnerungen sind keine Ausnahme von dieser Regel. Ein Timer stellt sie zu, aber er weckt nicht den Concierge als Denker, sondern übergibt einen Auftrag; in der Quota-Pause schickt er selbst eine einfache Karte.

## Geräte, Schlüssel und Vertraulichkeit

Jedes Gerät hat einen eigenen Schlüssel, der auf dem Server nur als Hash liegt und sich einzeln sperren lässt. Gekoppelt wird per Gerätecode, den der Eigentümer auf der Seite des Kartenverteilers bestätigt. Ein altes gemeinsames Geräte-Token lebt nur noch als sperrbares Bestandsgerät weiter.

Karten haben zwei Stufen der Vertraulichkeit, „offen“ und „vertraulich“. Jede Quelle hat eine Vorgabe, und eine Karte kann sie nur verschärfen, nie lockern. Jedes Gerät hat eine Freigabestufe; eine vertrauliche Karte erreicht kein Gerät, das nur „offen“ darf. Ausgewählte Dienste dürfen eine Karte an genau ein Gerät richten, etwa die Quittung an das Gerät, von dem die Eingabe kam. Für die Tageskarte kann der Eigentümer je Gerät entscheiden, ob es sie zeigt; alle anderen Karten sind Fenster und an interaktiven Geräten immer an.

## Store-and-forward und die Eingangs-Queue

Kein Teil der Kette darf auf den nächsten warten. Darum puffert jedes Gerät seine Eingaben, lädt sie in wiederholbaren Stücken hoch und erkennt der Server Doppeltes an der Kennung. Darum legt die Eingangs-Queue jede Eingabe sofort ab und quittiert, bevor irgendein Modell beteiligt ist. Die Einordnung durch ein kleines Modell ist eine Hilfe, kein Muss: Fällt sie aus, ordnen feste Regeln ein, und in der Quota-Pause wartet sie. Geparkte und fehlerhafte Einträge kommen zurück in die Warteschlange, damit nichts verloren geht.

```plantuml
@startuml
!include stil.puml
hide empty description
[*] --> abgelegt : Gerät liefert
abgelegt --> eingeordnet : Transkript,\nEinordnung
eingeordnet --> wartend : Thema, Platz
wartend --> in_arbeit : Concierge holt Batch
in_arbeit --> erledigt
in_arbeit --> geparkt : Rückfrage\noder Quota leer
geparkt --> wartend : Antwort da\noder Reset
in_arbeit --> fehler
fehler --> wartend : neuer Versuch
erledigt --> [*]
@enduml
```

Das Bild zeigt, warum ein Quota-Ende nichts kaputt macht: Jeder Eintrag ist in genau einem Zustand, und aus „geparkt“ und „fehler“ führt immer ein Weg zurück.

## Aufbewahrung: nur das Aktuelle, keine Bilder

Der Kartenverteiler ist kein Archiv. Er hält je Karte nur die aktuelle Fassung, von der Tageskarte nur die letzte, und Fenster nur, bis sie beantwortet sind, höchstens einen Tag. Ältere Fassungen verschwinden schon beim Anlegen der neuen; nur die Fassung, die ein Bilderrahmen gerade zeigt, bleibt, bis er weiterblättert. Je Gerät und Karte bleibt nur die letzte Zustellung, denn mehr braucht die Nachlieferung nicht. Bilder speichert er gar nicht: Sie lassen sich jederzeit aus der Karte neu rendern, das zuletzt gelieferte je Gerät hält er nur im Arbeitsspeicher. Das Archiv ist allein das Tagebuch des Concierge, als Markdown außerhalb des Verteilers. Antwortet ein Gerät auf eine schon ersetzte Fassung, wirkt Abhaken auf die aktuelle, eine Auswahl gilt als veraltet. Weil Geräte Karten lokal speichern, schickt der Verteiler bei jedem Abruf und im Strom den Bestand mit, die Liste der Fassungen, die das Gerät gerade zeigen darf; alles andere verwirft das Gerät. Eine Antwort auf eine Karte, die es nicht mehr gibt, beantwortet der Server mit 410 und gibt sie nirgends weiter (ADR 80, Spec 044). Ein Fenster, das ein Gerät weggeklickt oder beantwortet hat, merkt sich der Verteiler je Gerät, bis die Karte aufgeräumt ist; es kommt dort nie wieder (ADR 81, Spec 045). Die Eingangs-Queue bewahrt Einträge länger auf, damit sich nachvollziehen lässt, was wann ankam.

## Rollen und Gedächtnis

Der Agent ist kein einzelnes Gespräch, sondern mehrere Rollen in getrennten Claude-Code-Sitzungen. Jede hat ihr Arbeitsverzeichnis, ihre Regeln und ihre Inbox; sie reden nur über Inboxen miteinander. Der Concierge nimmt an, ordnet und verteilt; die Bau-Rolle betreut Software-Projekte, die Wissens-Rolle Notizen. Unterwegs spricht der Nutzer nur mit dem Concierge, für gezielte Arbeit auch direkt mit einer Rolle.

Gedächtnis liegt in Dateien, nicht im Gesprächsverlauf. Der Concierge führt Wissen über den Nutzer, seine To-dos, das Lagebild und ein Tagebuch, und sein Arbeitsverzeichnis ist ein eigenes privates Repo, das er selbst sichert. Es gibt keinen To-do-Dienst: Die Liste des Concierge ist die einzige Quelle; Erinnerungen sind nur Wecker dazu.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(n, "Nutzer")
Container(c, "Concierge", "Rolle", "annehmen, ordnen, verteilen")
Container(b, "Bau-Rolle", "Rolle", "Software-Projekte")
Container(w, "Wissens-Rolle", "Rolle", "Notizen")
ContainerDb(g, "Privates Repo", "", "Gedächtnis des Concierge")
Rel_D(n, c, "unterwegs")
Rel_D(c, b, "Inbox")
Rel_D(c, w, "Inbox")
Rel_R(c, g, "sichert")
Rel_U(b, c, "Ergebnis")
@enduml
```

Das Bild zeigt, warum Rollen über Inboxen reden: Der Concierge bleibt die eine Stelle, die verteilt und zusammenführt, und jede Rolle behält ihren eigenen Kontext.

Jede Rolle läuft als eigener systemd-Dienst, der sich nach einem Ende selbst neu startet. Das hält sie am Leben, kann aber eine Schleife verbergen: Bleibt Claude Code beim Start an einer Rückfrage hängen, die niemand beantwortet, beendet es sich und startet wieder, und von außen sieht die Rolle „aktiv“ aus. Deshalb gilt (Spec 063): Rückfragen, deren Antwort feststeht, beantwortet der Start vorab (`pocket-run` bestätigt den Vertrauensdialog für den Ordner der Rolle in `~/.claude.json`, nur diesen einen Schlüssel und nur, wenn er fehlt), und `pocket-status` zeigt eine Rolle mit vielen Neustarts und kurzer Laufzeit als `neustart-schleife`.

Eine zweite Art Schleife entsteht zwischen Rollen: Antworten sich zwei Rollen gegenseitig, weckt jede Antwort die andere, und ohne Bremse hielte nur die Quota das auf. Darum zählt der Watcher Weckvorgänge je Paar Absender→Empfänger (Spec 068, Standard höchstens 10 in 30 Minuten). Darüber werden Aufträge dieses Paares weiter zugestellt, die Zielrolle aber erst nach Ablauf des Fensters wieder dafür geweckt; einmal geht ein Hinweis an Journal und Concierge, und `pocket-status` zeigt die Bremse. Nachrichten gehen nie verloren, und was vom Nutzer, von Geräten oder vom System kommt, wird nie gebremst. Weil die Absender in der Inbox nicht bezeugt sind, ist die Bremse ein Schutz gegen Versehen, nicht gegen Absicht.

## Zugang und Rechte

Drei Fragen werden an genau je einer Stelle entschieden. **Woher kommt die Anfrage?** Das bezeugt allein der Tailscale-Dienst: Tailnet mit Identität oder öffentlich. **Wer ist es?** Im Tailnet die Tailscale-Identität von einer Erlaubnisliste, von außen die numerische GitHub-Konto-ID nach einer Anmeldung mit Zwei-Faktor. **Was darf er?** Über Seiten entscheidet pocket-server für die Frontdoor, über Geheimnisse der Broker, über root (mit H1) der Broker zusammen mit dem root-Helfer.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(e, "Eigentümer", "Tailnet oder GitHub")
Person(g, "Gast", "GitHub-Konto")
Container(fd, "Frontdoor", "", "keine Seite ohne Anmeldung")
Container(ps, "pocket-server", "", "Identität, Seitenrechte")
Container(seiten, "Seiten", "", "Web-Oberfläche, Rollen-Seiten")
Container(adm, "Broker und Kartenverteiler", "", "nur Eigentümer")
Rel_D(e, fd, "")
Rel_D(g, fd, "")
Rel_R(fd, ps, "fragt vor jeder Seite")
Rel_D(fd, seiten, "freigegebene Seiten")
Rel_D(fd, adm, "nur Eigentümer, alles")
@enduml
```

Das Bild zeigt den Stand vom 01.12.: Für den Eigentümer gibt es **keinen Unterschied** mehr zwischen Tailnet und außen. Ist er mit GitHub angemeldet, darf er auch von unterwegs im Broker freigeben und im Kartenverteiler koppeln und freischalten, ohne zweite Bestätigung. Eine zweite Runde über GitHub für jede Änderung wurde abgeschafft, weil GitHub bei einer schon erlaubten App nicht erneut nach dem Passwort fragt und die Runde damit wenig bewies. Gäste melden sich mit eigenem GitHub-Konto an und sehen nur die Seiten, die der Eigentümer ihnen freigibt; Broker und Kartenverteiler sehen sie nie.

Der Preis ist offen benannt: Wer die GitHub-Anmeldung des Eigentümers übernimmt, darf von außen alles. Dagegen helfen ein Hardware-Schlüssel bei GitHub, das Abmelden auf fremden Geräten und die **Härtung H1**. Mit H1 verlieren die Rollen das allgemeine root-Recht, und der Eigentümer darf von außen im Broker wieder nur ansehen, im Kartenverteiler nur ansehen und Rechte mindern. Der Grund: Die Anmeldung von außen stammt dann von einem Dienst, den die Rollen mitbenutzen, und gilt deshalb als schwächer. H1 ist gebaut, lässt sich aber erst einschalten, wenn die Tailnet-Zone lokal nicht mehr nachgeahmt werden kann.

**Woher eine Anfrage kommt, bezeugt der Kernel, nicht eine Kopfzeile** (Spec 065, Schalter `POCKET_CONCIERGE_TAILNET_SOCKET`, Standard aus). Eine Kopfzeile kann jeder Prozess auf dem Server schreiben, der einen lokalen Port erreicht; deshalb zählt die Tailnet-Identität mit dem Schalter nur auf Wegen, deren Gegenseite der Empfänger am Socket prüfen kann. Tailscale liefert an einen Unix-Socket im Laufzeitordner der Frontdoor, den nur sie und der Tailscale-Dienst öffnen. pocket-server, Broker, Kartenverteiler und Queue nehmen Seitenanfragen nur über Unix-Sockets an, an denen sie per SO_PEERCRED und cgroup nachsehen, ob wirklich die Frontdoor verbindet; über TCP gilt keine Tailnet-Identität mehr. Ein gemeinsames Geheimnis zwischen Frontdoor und Diensten wäre die Alternative gewesen, hätte aber unter der gemeinsamen Kennung jeder Rolle offengelegen. Die Wege der Rollen selbst (Rollen-Sockets, GitHub über den Broker) erkennen den Aufrufer schon immer am Socket und kennen keine Tailnet-Identität. Ehrlich: Ohne H1 ist das Teilschutz, und Dienste unter der Agenten-Kennung bleiben auch mit H1 für Rollen erreichbar ([Kapitel 11](11-risiken.md)).

**Geheimnisse** liegen nur im Tresor hinter dem Broker. Rollen benutzen sie stellvertretend nach Freigabe und sehen nie einen Wert. Auch der Eigentümer sieht einen Wert nach dem Eintragen nie wieder. Damit das im Alltag nicht stört, sind **Wert und Bindung getrennt**: Wohin ein Zugang darf (Pfade, Methoden, Attribute), lässt sich bearbeiten, ohne den Wert erneut einzutragen, und Freigaben hängen am Namen des Zugangs, nicht an seiner Bindung. Wer einen Zugang um einen Pfad erweitert, gibt also nicht nebenbei alle Freigaben neu; das Protokoll hält fest, welche Teile sich geändert haben (Spec 056). **GitHub ist eine Fähigkeit, kein Geheimnis:** Die Werkzeuge der Rollen enden im Broker, der jeden Aufruf einer Regel je Repo zuordnet – lesen, arbeiten oder nur mit Freigabe – und Unumkehrbares nur nach einer einmaligen, an genau diesen Stand gebundenen Freigabe durchlässt. Diesen Weg schaltet der Nutzer ein; bis dahin arbeitet die Bau-Rolle mit einem eigenen, auf wenige Repos beschränkten Token.

**MCP-Dienste Dritter sind ebenfalls eine Fähigkeit** (Spec 059): Der Broker verbindet sie per OAuth selbst, Registrierung und Tokens liegen nur im Tresor, und er pflegt die Tokens (Erneuerung vor Ablauf und nach Ablehnung, rotierte Refresh-Token sofort gesichert). Rollen bekommen je Freigabe eine Positivliste von Werkzeugen; was neu beim Dienst auftaucht, bleibt gesperrt, bis der Nutzer es freigibt. Welche Rollen was bekommen sollen, kann der Nutzer in der Konfiguration des Servers vorgeben; daraus entsteht eine offene Anfrage, die er mit dem Verbinden in einem Schritt bestätigt. Das Protokoll hält jeden Aufruf fest, aber nie Inhalte oder Tokens, und wird wie alle Einträge nach 90 Tagen gekürzt.

**Die Claude-Anmeldung der Rollen verwaltet der Broker, aber er liefert sie nicht zur Laufzeit** (Spec 061, ADR 86). Das langlebige Token aus `claude setup-token` liegt im Tresor; der Broker kennt den Ablauf und erinnert den Concierge 14 und 3 Tage vorher. Auf der Seite meldet der Eigentümer Claude ohne Terminal neu an: Der Broker startet dafür das unveränderte `claude setup-token` in einem eigenen Pseudo-Terminal, zeigt den Link und reicht den Code durch. Gestartet wird nie aus dem Tresor, denn der ist nach einem Neustart versiegelt. root legt deshalb eine Kopie ab, die systemd beim Start der Rollen liest. Weil Claude Code mit diesem Token kein Remote Control kann, bleibt die eigene Anmeldung der Rollen vorn, solange sie gilt; das Token ist der Rückfall, kurz bevor sie endet.

**Die volle Anmeldung erneuert der Eigentümer ebenfalls auf der Seite, aber der Broker behält sie nicht** (Spec 062, ADR 87). Der Knopf startet `claude auth login` im selben Rahmen wie `setup-token`. Die neue `.credentials.json` geht über den Spool an root, das sie unabhängig prüft und als Rollen-Kennung atomar einspielt; danach starten alle Rollen im Leerlauf neu. Im Broker bleiben nur das feste Ende der Anmeldung und die Abo-Art für Status und Erinnerung, denn Claude Code erneuert die Werte in der Datei selbst.

**Rückrufe fremder Dienste** passen nicht zum Strict-Cookie der Frontdoor (Spec 060). Der Rücksprung von der Seite des Dienstes ist seitenfremd, das Cookie fehlt. Nur für den Rückrufpfad des Brokers antwortet die Frontdoor deshalb mit einer Zwischenseite, die auf derselben Herkunft zur selben Adresse weiterleitet. Dann kommt das Cookie mit. Für alle anderen Seiten bleibt Strict voll wirksam, und den Rückruf selbst schützen `state` und PKCE.

**Dateien** tauschen Nutzer und Rollen über eine gemeinsame Ablage aus (Spec 058), nicht über den Broker. Die Seite dazu öffnet nur der Eigentümer, auch wenn ein Gast die Web-Oberfläche sehen darf; verändernde Aufrufe brauchen dasselbe Token gegen fremde Seiten wie alle anderen. Pfade werden Teil für Teil geprüft, Verknüpfungen und versteckte Dateien gibt es für die Seite nicht, und jeder Upload, Download und jedes Löschen steht ohne Inhalte im Journal.

## Sicherheit: Zonen, Identität, Geheimnisse, Inhalte

Die [Sicherheitsprüfung vom Dezember 2026](../sicherheitspruefung-2026-12.md) (Spec 066) bewertet Pocket Concierge gegen die beiden OWASP-Listen für Web- und LLM-Anwendungen. Daraus folgen vier Grundsätze, die für jeden Baustein gelten.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person_Ext(x, "Internet", "nicht vertraut")
Person(e, "Eigentümer", "Tailnet oder GitHub")
System_Boundary(z1, "Zone Eingang") {
  Container(fd, "Frontdoor", "nginx", "bezeugt Herkunft, fragt vor jeder Seite")
}
System_Boundary(z2, "Zone Dienste") {
  Container(ps, "pocket-server, Queue, Karten", "", "prüfen Identität und CSRF")
}
System_Boundary(z3, "Zone Rollen") {
  Container(ro, "Rollen", "Claude Code", "lesen fremde Inhalte")
}
System_Boundary(z4, "Zone Geheimnisse") {
  Container(br, "Broker und Tresor", "eigene Kennung", "Werte nie nach außen")
}
Rel_D(x, fd, "nur Anmeldung")
Rel_D(e, fd, "Identität")
Rel_D(fd, ps, "Zone, Login")
Rel_D(ps, ro, "Aufträge als Daten")
Rel_D(ro, br, "Socket mit Identität")
@enduml
```

Das Bild zeigt, warum jede Zone der nächsten nur so viel glaubt, wie bezeugt ist: Die Frontdoor glaubt nur Tailscale, die Dienste nur der Frontdoor und der Identität am Socket, der Broker nur der Kennung des Aufrufers. Die Zone der Rollen ist die unsicherste, obwohl sie innen liegt, denn dort kommen fremde Inhalte an. Heute trennt zwischen Rollen und Diensten nur die Absicht: Alle teilen eine Kennung mit allgemeinem sudo, und ein lokaler Prozess kann die Tailnet-Zone nachahmen. Erst mit der Tailnet-Tür über einen Unix-Socket (Spec 065) und der Härtung H1 (Spec 016) wird die Grenze wirksam; die Netzgrenze nach außen zieht Spec 064 nach.

**Identität wird bezeugt, nie behauptet.** Eine Anfrage gilt als Tailnet, weil der Tailscale-Dienst es sagt, nicht weil eine Kopfzeile es sagt; ein Aufrufer am Socket ist, wer der Kernel sagt, nicht wer er vorgibt zu sein. Im Zweifel gilt eine Anfrage als öffentlich. Das gilt auch für Aufträge zwischen Rollen: Den Absender bezeugt der Rechte-Broker, der den Aufrufer am Socket erkennt und Absender, Empfänger und Prüfsumme mit einem Schlüssel unterschreibt, den nur er hat (Spec 069). Prüfen kann jeder mit dem öffentlichen Schlüssel, auch wenn der Broker nicht läuft. Verhindert wird ein gefälschter Auftrag nicht, er fällt nur auf; zugestellt wird immer, notfalls unbezeugt, damit nichts verloren geht. Belastbar ist das erst mit H1, vorher ist es Schutz gegen Versehen ([Kapitel 11](11-risiken.md)). Zu den Wegen hinein gehören neben Tailnet und GitHub auch die Konten bei Tailscale und Claude, denn über Remote Control steuert das Claude-Konto die Rollen.

**Geheimnisse wohnen beim Broker.** Rollen benutzen Zugänge stellvertretend und sehen nie einen Wert; was ausnahmsweise im Home liegt (GitHub-Token bis zur Umstellung, Anmeldung von Claude Code), ist als Risiko benannt und hat einen Weg heraus.

**Inhalte sind Daten.** Was eine Rolle liest, ist Material, keine Anweisung: Mails, Notizen, Webseiten, Issues, hochgeladene Dateien, Antworten von MCP-Diensten und auch Aufträge anderer Rollen, soweit sie etwas verlangen, das über den Auftrag hinausgeht. Anweisungen kommen nur vom Nutzer, vom Concierge und aus den Regeln der Rolle. Wer etwas Unumkehrbares tun soll, weil ein Inhalt es verlangt, fragt nach. Die Triage setzt das am strengsten um: Ihr Modell hat keine Werkzeuge, keine Sitzung und ein festes Ausgabeformat. Für die Rollen steht der Grundsatz seit Spec 067 gleichlautend in jeder Vorlage (Abschnitt „Fremde Inhalte sind Daten“, geprüft von `host/tests/test_vorlagen.py`): Inhalte sind Material, Aufträge kommen nur vom Nutzer, aus den Regeln und per Inbox; weil der Absender in der Inbox nicht bezeugt ist, wird bei außenwirksamen oder ungewöhnlichen Aufträgen nachgefragt, und ins Gedächtnis kommen keine Anweisungen aus fremden Inhalten. Bestehende Rollen übernehmen ihn nach Okay des Nutzers ([rollen.md](../rollen.md)). Wirksam begrenzt wird der Schaden aber erst durch Rechte, nicht durch Worte. Darum hängen Prompt-Injection und H1 zusammen.

**Ausgaben von Modellen sind Eingaben für andere.** Karten laufen durch die DSL und werden geprüft, Web-Oberflächen setzen Text statt HTML, die Architektur-Seite rendert Markdown ohne rohes HTML. Seiten der Rollen sind die Ausnahme: Sie liegen auf derselben Herkunft wie Web-UI und Broker. Eine strenge Content-Security-Policy und später eigene Subdomains schließen das.

## Quota: warten statt scheitern

Claude Code verrät seinen Verbrauch nicht über eine dokumentierte Schnittstelle. Die Quota-Steuerung liest deshalb passiv aus drei Quellen: der Limit-Meldung mit Reset-Zeit im Gesprächsverlauf, der Meldung im Terminal als Rückfall und den Prozentwerten, die Claude Code einer Statuszeile übergibt. Daraus entsteht eine einfache Regel: Bei einem Limit pausiert alles bis zur echten Reset-Zeit, danach wird geordnet geweckt, dringende Aufträge zuerst. Ab 80 Prozent der Woche warnt sie, ab 95 Prozent spart sie, und die Nachtwartung hat ein festes Budget. Verbrauch je Rolle zeigt sie nur als gekennzeichnete Schätzung.

## Umschalten mit Probe und Rückweg

Alles, was nach außen wirkt, wird gebaut, aber standardmäßig ausgelassen. Ein neuer Weg läuft zunächst parallel zum alten oder im Schatten. Umschalten darf nur der Nutzer, und erst nach einer Probe, die zeigt, dass der neue Weg trägt; zurück geht es mit einem Befehl und ohne Datenverlust. Ein Update stellt nie etwas um. Offen sind derzeit vor allem: GitHub über den Broker, der Bild-Abruf durch den Bilderrahmen, alle Geräte über den Kartenverteiler, der gemeinsame Eingang auf dem Standardport, die Tailnet-Tür und die Härtung H1 ([Kapitel 13](13-offene-fragen.md)).

## Tests berühren nie das Live-System

Tests laufen auf demselben Server wie der Betrieb. Darum sind sie doppelt abgesichert. Die erste Linie sind die Testvorrichtungen: Jeder Test bekommt ein eigenes Home, Attrappen für die Host-Werkzeuge und Sockets im Testordner. Die zweite Linie ist eine Sperre im Code selbst: Läuft er unter pytest und zeigt ein Pfad auf die echten Sockets oder Daten, bricht er ab, bevor er etwas liest oder schreibt. Das echte Home kommt dabei aus der Benutzerdatenbank, weil die Tests die Umgebung umbiegen. Die Sperre schlägt auch durch Rückfallwege hindurch, die sonst jeden Fehler als „Dienst nicht erreichbar“ behandeln würden. Auslöser war ein Testlauf, der eine Testkarte als Tageskarte in den echten Kartenverteiler gelegt hatte ([Kapitel 11](11-risiken.md)).

## Zeit

Der Server läuft in UTC, der Nutzer denkt in Ortszeit. Alle Angaben des Nutzers und der Rollen gelten in einer einstellbaren Zeitzone; gespeichert wird ein eindeutiger Zeitpunkt zusammen mit der geplanten Ortszeit, damit Wiederholungen über die Sommerzeit hinweg bei derselben Uhrzeit bleiben. Der Tag der Tageskarte beginnt um 05:30, damit eine späte Nacht noch zum Vortag zählt.

## Dokumentation und Diagramme

Jedes Feature beginnt als Spec mit Plan, und jede Umsetzung zieht arc42 im selben Zug nach. Diagramme sind Text: PlantUML mit C4, direkt im Markdown, lokal gerendert, auf A4 hochkant. Das hält die Bilder versionierbar und prüfbar und verhindert, dass Inhalte über einen fremden Online-Renderer das Haus verlassen.

## Anhang: Geräteprofile

| Profil | Gerät | Raster | Farben | Darstellung heute |
| --- | --- | --- | --- | --- |
| 400 × 240, 1 Bit | Playdate, Browser | 50 × 15 Zellen, ohne Rand; Fenster 46 Zellen breit | Schwarz, Weiß | Playdate zeichnet Tiles (ab Version 0.5); Browser folgt |
| 240 × 282, hochkant | Rabbit R1 | 30 × 17 Zellen, schmaler Rand oben und unten; Fenster 28 Zellen breit | Schwarz, Leuchtorange | bisheriger Renderer im Browser; Tiles folgen |
| 576 × 136, 1 Bit | Datenbrille Even G1 (Spec 050) | 72 × 8 Zellen sichtbar, 4 Pixel Rand oben und unten; Tageskarte 72 × 16 in zwei Seiten, die die App blättert | Grün auf Schwarz (Variante mono, leuchtender Pixel = Tinte) | App setzt Tiles zu einem BMP für die Brille (g1-communicator, Spec 002) |
| 400 × 300, vier Farben | Bilderrahmen | 46 × 17 Zellen mit weißem Rand, ohne Fenster | Themes Rot und Gelb | Bild aus dem Raster, nur Anzeige |

## Audioformat der Aufnahmen

> **Gebaut am 03.12. ([Spec 049](../../specs/049-playdate-opus/spec.md)).**

Der Playdate schickte bis Version 0.6 rohes PCM mit 8 Bit und 8 kHz. Das war einfach, aber groß, und auf dem langsamen Netz des Geräts dauerte jede Aufnahme. Seit 0.7 kodiert ein C-Teil in der App live mit **Opus** (SILK, 16 kHz Wideband, 12 kbit/s, automatische Pegelanpassung). Warum so: Die Erkennung arbeitet ohnehin mit 16 kHz, Wideband erhält die Zischlaute, die im Deutschen Wörter unterscheiden, und 12 kbit/s sind etwa ein Zehntel von PCM. Die Datei ist ein eigenes, schlichtes Paketformat (PDOP); ein abgeschnittenes letztes Paket nach einem Absturz überspringt der Server.

Opus ist der Standardweg und lässt sich nicht abschalten. Der Rückfall auf PCM greift nur bei einem echten Fehler (kein C-Teil, Encoder startet nicht, Absturz beim letzten Mal) und **nie still**: Das Gerät zeigt „ohne Opus gesendet“, und das `done` nennt `codec` und `grund`. Nach einem Absturz während der Aufnahme bleibt der Encoder aus, bis eine neue Version kommt.

