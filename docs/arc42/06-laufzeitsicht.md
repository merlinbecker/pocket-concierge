# 6. Laufzeitsicht

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-13.

Dieses Kapitel zeigt die Abläufe, an denen sich die Architektur am besten erklären lässt. Jeder beginnt mit der Frage, warum er so abläuft und nicht einfacher. Die Bilder zeigen nur die Beteiligten, die für diese Frage zählen.

## Ablauf 1: Sprechen ohne Netz

Der Nutzer hält am Playdate eine Taste und spricht. Ob gerade Netz da ist, spielt keine Rolle: Die Aufnahme bekommt sofort eine eigene Kennung und landet im Ausgangspuffer des Geräts. Ein Hintergrundprozess schickt sie in nummerierten Stücken an den Server, älteste zuerst, und wartet bei Fehlern immer etwas länger. Kommt ein Stück doppelt an, überschreibt es sich selbst; kommt die Meldung „fertig“ doppelt, wird sie ignoriert. So kann der Upload jederzeit abbrechen und später genau dort weitermachen.

Seit Version 0.6 geht eine Aufnahme in einer einzigen Anfrage über eine gehaltene, vorgewärmte Verbindung, die neueste zuerst (Spec 047, 048). Seit 0.7 kodiert der C-Teil des Playdate schon während der Aufnahme mit Opus (Spec 049): zwei Minuten Sprechen sind rund 160 KB statt mehrerer Megabyte, Töne markieren Start, jede volle Minute und das Ende. Nach dem Upload meldet das `done` das Format `opus`; der Server dekodiert zu WAV und transkribiert. Fehlt dem Server libopus, antwortet er mit 415, und das Gerät behält die Aufnahme, bis er sie annimmt.

Sobald die Aufnahme vollständig ist, legt der Server sie in der Eingangs-Queue ab, und die Queue schickt eine Quittung an genau dieses Gerät. Erst danach wird transkribiert und eingeordnet. Der Concierge holt die Eingabe mit anderen zum selben Thema ab, wenn er Quota hat.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(g, "Gerät")
Container(s, "pocket-server")
Container(q, "Eingangs-Queue")
Container(c, "Concierge")
Rel(g, g, "Aufnahme in den Ausgangspuffer")
Rel(g, s, "Stücke, wiederholbar")
Rel(s, q, "ablegen")
Rel(q, g, "Quittung")
Rel(s, q, "Transkript nachreichen")
Rel(c, q, "Themen-Batch, nur mit Quota")
@enduml
```

Warum so: Ablegen geht immer (Qualitätsziel 1), und ohne Netz geht nichts verloren (Ziel 5). Die Quittung kommt vom Ablegen, nicht von der Bearbeitung; der Nutzer weiß also sofort, dass seine Eingabe sicher ist, auch wenn der Agent gerade pausiert. Dass sie nur am Herkunftsgerät erscheint, hält die anderen Geräte ruhig. Seit dem 01.12. ist das der Ist-Stand für alle Geräteeingaben, also Text, Sprache und Interaktionen; der direkte Weg zur Inbox des Concierge bleibt nur als Rückfall, falls die Queue nicht erreichbar ist.

## Ablauf 2: Vom Auftrag zur Tageskarte

Der Concierge arbeitet einen Batch ab und aktualisiert dabei seine Sicht auf den Tag. Als Ergebnis schickt er eine Tageskarte an den Kartenverteiler, oder eine Antwort, die als Fenster über der Tageskarte erscheint. Der Kartenverteiler prüft die Karte gegen die Karten-DSL, repariert, was sich reparieren lässt, und macht aus Unbrauchbarem eine Textkarte. Dann entscheidet er je Gerät, ob es die Karte sehen darf, und liefert sie aus: per Push an den Browser, beim nächsten Abruf an Playdate und R1, beim Aufwachen an den Bilderrahmen.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(c, "Concierge")
Container(k, "Kartenverteiler")
Container(w, "Browser")
Container(p, "Playdate, R1")
Rel(c, k, "Tageskarte")
Rel(k, k, "prüfen, je Gerät auswählen")
Rel(k, w, "Push")
Rel(p, k, "Abruf")
Rel(k, p, "neue Fassung")
@enduml
```

Warum so: Der Agent plant kein Layout und kennt keine Geräte. Er liefert Daten, und eine Stelle entscheidet über Darstellung und Sichtbarkeit.

Beim Ausliefern rendert der Kartenverteiler die Karte zu einem Raster aus Tile-Nummern für das Profil des Geräts. Welches Format ein Gerät bekommt, entscheidet es mit jeder Anfrage selbst: Ein neuer Client sagt, dass er Raster versteht, und bekommt dann statt der Karte nur noch eine schlanke Hülle mit dem Raster; die Antwort bestätigt das Format. Ein alter Client fragt nichts dergleichen und bekommt weiter die Karte wie bisher. Fehlt die Bestätigung in der Antwort, weiß ein neuer Client, dass der Server noch alt ist, und fällt selbst auf das alte Format zurück. Stellt der Server später um, holt der Client seinen ganzen Stapel einmal neu.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(g, "Gerät")
Container(k, "Kartenverteiler")
Rel(g, k, "Abruf: ich verstehe Raster")
Rel(k, k, "je Fassung und Profil einmal rendern")
Rel(k, g, "Hüllen mit Raster, Format bestätigt")
Rel(g, g, "ohne Bestätigung: altes Format")
@enduml
```

Warum so: Die Weiche je Anfrage braucht keinen Schalter und keine Liste der Geräte. Alte Playdate-Builds laufen ungestört weiter, neue nutzen sofort das Raster, und ein neuer Client verträgt auch einen alten Server. Der Kartenverteiler merkt sich das zuletzt genutzte Format je Gerät, damit der Eigentümer sieht, wann das alte Format abgeschaltet werden kann.

## Ablauf 3: Ein Gerät meldet sich, die Karte wird geprüft

Der Concierge wird nie nach Uhrzeit tätig. Trotzdem soll die Tageskarte mittags nicht mehr „Morgen“ zeigen und keinen Termin, der längst vorbei ist. Darum prüft der Kartenverteiler die Karte genau dann, wenn ein Gerät sich meldet: beim Abruf, beim Aufbau einer Push-Verbindung und danach höchstens alle paar Minuten, beim Aufwachen des Bilderrahmens.

Was sich ausrechnen lässt, rechnet er selbst aus, ohne Modell: die Tageszeit, welche Termine mit einer Uhrzeit vorbei sind, ob „Gerade dran“ nach zwei Stunden noch stimmt. Daraus entsteht eine abgeleitete Fassung der Karte, höchstens eine je Minute. Fehlt dagegen Inhalt, den nur der Concierge liefern kann – morgens die Tageskarte, ab dem Abend der Abschluss –, bestellt er ihn genau einmal je Anlass, egal wie oft danach noch Geräte fragen.

Fehlt die Tageskarte des Concierge, wartet das Gerät trotzdem nicht: Der Kartenverteiler rollt die letzte Tageskarte des Concierge auf heute vor, ohne die Termine von gestern, und liefert sie im selben Abruf aus, während die Bestellung beim Concierge parallel läuft. Eine Karte aus anderer Quelle unter demselben Namen zählt dabei nicht als geliefert.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(g, "Gerät")
Container(s, "pocket-server")
Container(k, "Kartenverteiler")
Container(c, "Concierge")
Rel(g, s, "meldet sich")
Rel(s, k, "weiter")
Rel(k, k, "auffrischen oder vorrollen, ohne Modell")
Rel(k, c, "nur wenn Inhalt fehlt, einmal je Anlass")
Rel(k, g, "aktuelle Fassung")
@enduml
```

Warum so: Im Leerlauf kostet der Assistent keine Quota, und die Karte stimmt immer dann, wenn jemand hinschaut. Ein Timer, der den Concierge regelmäßig weckt, wurde ausdrücklich verworfen.

## Ablauf 4: Der Bilderrahmen holt sein Bild

Der Bilderrahmen wacht selten auf, und wann, bestimmt er selbst. Beim Aufwachen meldet er sich beim PikPakFeeder, einem kleinen Vermittler, und der fragt in diesem Moment bei uns nach. Er schickt einen Abruf-Schlüssel, der nur dieses eine Bild öffnet, und die Zeit, zu der der Rahmen das nächste Mal aufwacht. Der Kartenverteiler prüft die Tageskarte wie in Ablauf 3, wählt die passende Ansicht – liegt die nächste Weckzeit nach dem Tageswechsel, zeigt er schon den Abschluss – und antwortet mit dem Bild oder mit „unverändert“. Sind wir nicht erreichbar, zeigt der Rahmen einfach sein letztes Bild.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(r, "Bilderrahmen")
Container(f, "PikPakFeeder")
Container(k, "Kartenverteiler", "über Frontdoor und pocket-server")
Container(c, "Concierge")
Rel(r, f, "wacht auf")
Rel(f, k, "Bild? mit Abruf-Schlüssel, nächste Weckzeit")
Rel(k, c, "nur wenn Inhalt fehlt")
Rel(k, f, "Bild oder unverändert")
Rel(f, r, "Bild bzw. das letzte")
@enduml
```

Warum so: Der Server braucht keinen Upload-Zeitplan und keinen Schlüssel beim Dienst des Rahmens mehr, und der Rahmen zeigt den Stand seiner eigenen Weckzeit. Unsere Seite ist gebaut; umgestellt wird erst, wenn der Nutzer im Feeder die Quelle erfolgreich getestet hat. Bis dahin lädt ein eigener Dienst das Bild zu festen Zeiten über den Broker hoch.

## Ablauf 5: Einmal abhaken, überall sichtbar

Der Nutzer wählt auf dem Playdate mit der Kurbel ein To-do und drückt A. Das Gerät zeigt das Kästchen sofort als „vorgemerkt“, auch ohne Netz: Jedes Fokusziel im Raster bringt die fertige Interaktion und die Tiles der Vormerkung schon mit, das Gerät muss nichts davon selbst wissen. Die Interaktion geht an den Kartenverteiler, der daraus sofort eine neue Fassung der Tageskarte mit der Vormerkung macht und sie an alle anderen Geräte liefert. Parallel geht die Interaktion an den Concierge, der sie bestätigt und sein Gedächtnis nachzieht. Die bestätigte Karte ersetzt danach die vorgemerkte.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(p, "Playdate")
Container(k, "Kartenverteiler")
Container(w, "Browser, Rahmen")
Container(c, "Concierge")
Rel(p, p, "Tiles der Vormerkung setzen")
Rel(p, k, "fertige Interaktion des Fokusziels")
Rel(k, w, "Fassung mit Vormerkung")
Rel(k, c, "Interaktion")
Rel(c, k, "bestätigte Karte")
Rel(k, p, "bestätigt")
@enduml
```

Warum so: Der Nutzer sieht die Wirkung sofort und überall, auch wenn der Concierge gerade in der Quota-Pause ist. Ein Aktionsmenü gibt es nicht mehr: A hakt das fokussierte To-do direkt ab, ein zweiter Druck macht es wieder offen. Ein Vertipper kostet damit einen Druck, ein Menü hätte jeden Haken einen Druck mehr gekostet. Den Fokus bewegt das Gerät selbst, ohne Rundweg zum Server; so bleibt die Kurbel auch offline flüssig. Web und R1 bekommen dasselbe Verhalten, sobald sie Raster zeichnen.

## Ablauf 6: Ein Gerät koppeln

Playdate und R1 können kein Tailscale und sich nicht mit GitHub anmelden. Sie bekommen deshalb einen eigenen Geräteschlüssel. Beim Playdate fragt die App beim ersten Start nach der Serveradresse und zeigt einen kurzen Gerätecode. Der Eigentümer gibt den Code auf der Seite des Kartenverteilers ein und bestätigt; danach holt sich die App ihren Schlüssel ab und speichert ihn auf dem Gerät. Für den R1 legt der Eigentümer das Gerät auf derselben Seite an und bekommt einen QR-Code, den sein Browser selbst zeichnet; der Schlüssel steckt in einem Teil der Adresse, der nie an einen Server geht.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(p, "Playdate")
Container(k, "Kartenverteiler")
Person(e, "Eigentümer", "Seite des Kartenverteilers")
Rel(p, k, "Kopplung starten")
Rel(k, p, "Gerätecode")
Rel(e, k, "Code eingeben, bestätigen")
Rel(p, k, "Schlüssel abholen")
Rel(k, p, "eigener Geräteschlüssel")
@enduml
```

Warum so: Die App kommt aus der öffentlichen CI und darf weder Adresse noch Schlüssel enthalten. Jeder Schlüssel gehört zu genau einem Gerät, liegt auf dem Server nur als Hash und lässt sich einzeln sperren. Von außen sind Kopplung und Geräte-API nur offen, wenn der Nutzer das mit zwei Schaltern erlaubt, und dann eng gebremst.

## Ablauf 7: Anmelden und Seitenrechte

Jede Anfrage eines Browsers trifft zuerst die Frontdoor, und die fragt vor jeder Seite pocket-server. Kommt die Anfrage aus dem Tailnet, reicht die vom Tailscale-Dienst bezeugte Identität, wenn sie auf der Erlaubnisliste steht. Kommt sie von außen, braucht sie eine Sitzung aus der GitHub-Anmeldung: Der Browser geht zu GitHub, pocket-server prüft Konto-ID und Zwei-Faktor-Anmeldung, verwirft das Token sofort und legt eine Sitzung an. Danach entscheiden die Seitenrechte des Kontos, ob die Seite geöffnet werden darf.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Person(b, "Browser")
Container(f, "Frontdoor")
Container(s, "pocket-server")
System_Ext(gh, "GitHub")
Rel(b, f, "Seite anfragen")
Rel(f, s, "darf die Anfrage durch?")
Rel(s, gh, "nur von außen: Anmeldung, Konto-ID, 2FA")
Rel(s, f, "ja, nein, zur Anmeldung")
Rel(f, b, "Seite oder Anmeldung")
@enduml
```

Warum so: Kein eigenes Passwort, keine Seite ohne Anmeldung, und die Zone kann eine Anfrage nicht selbst behaupten, weil die Identitätsangaben nur der Tailscale-Dienst setzt. Für den Eigentümer ist das Ergebnis auf beiden Wegen gleich: Er darf alles, auch im Broker und im Kartenverteiler. Gäste sehen nur die Seiten, die er ihnen freigibt.

## Ablauf 8: Ein Geheimnis benutzen, ohne es zu sehen

Eine Rolle braucht einen Dienst mit Zugangsdaten. Sie fragt beim Broker an; der legt eine Anfrage an und meldet sie dem Concierge, der den Nutzer bittet, auf der Broker-Seite freizugeben. Danach schickt die Rolle ihre Anfrage an den Broker, ohne Schlüssel. Der Broker erkennt die Rolle am Prozess, prüft Freigabe und Ziel, setzt den Schlüssel ein, führt die Anfrage aus und gibt die Antwort bereinigt zurück.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(r, "Rolle")
Container(b, "Rechte-Broker")
Person(n, "Nutzer", "Broker-Seite")
System_Ext(d, "Dienst")
Rel(r, b, "Zugang anfragen")
Rel(n, b, "freigeben")
Rel(r, b, "Anfrage ohne Schlüssel")
Rel(b, d, "mit Schlüssel")
Rel(b, r, "Antwort, bereinigt")
@enduml
```

Warum so: Was die Rolle nie in der Hand hatte, kann sie auch durch eine eingeschleuste Anweisung nicht verraten. Freigaben lassen sich entziehen, „alles sperren“ wirkt beim nächsten Aufruf, und jeder Schritt steht im Protokoll.

Nach demselben Muster laufen GitHub und die Transkription. Bei GitHub prüft der Broker zusätzlich jeden Aufruf gegen Regeln je Repo; Unumkehrbares wie ein Merge auf den Hauptzweig braucht eine einmalige Freigabe, die an genau diesen Stand gebunden ist. Bei der Transkription baut pocket-server die Anfrage an Mistral fertig, und der Broker setzt nur den Schlüssel ein. Mit der Härtung H1 läuft auch root-Arbeit so: Der root-Helfer macht aus der Anfrage einen festen Befehl mit Prüfsumme, und ausgeführt wird nur, was der Nutzer wörtlich gesehen hat.

## Ablauf 9: Quota-Pause und geordnet weitermachen

Läuft eine Rolle ins Limit, erkennt das die Quota-Steuerung an der Limit-Meldung mit Reset-Zeit. Bis dahin weckt der Watcher keine Rolle mehr; neue Eingaben werden trotzdem angenommen und quittiert. Nach dem Reset weckt er die Rollen nacheinander, dringende Aufträge zuerst, und gibt Rollen, die mitten in einer Aufgabe unterbrochen wurden, einen Anstoß zum Weitermachen. Kommt dabei ein neues Limit, hört er sofort auf.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(r, "Rolle")
Container(q, "Quota-Steuerung")
Container(w, "Watcher")
Rel(r, q, "Limit-Meldung mit Reset-Zeit")
Rel(w, q, "darf ich wecken?")
Rel(q, w, "nein, bis Reset")
Rel(w, r, "nach dem Reset: dringend zuerst, dann weitermachen")
@enduml
```

Warum so: Wecken während der Pause erzeugt nur Fehlversuche, pauschales Warten verschenkt Quota. Die echte Reset-Zeit ist die genaueste Quelle, die es gibt.

## Ablauf 10: Datei hochladen

Der Nutzer wählt am Handy drei PDFs auf der Seite „Dateien“. Die Seite schickt sie nacheinander, jede als eigene Anfrage mit der Datei als Inhalt, und zeigt je Datei einen Balken. Die Frontdoor prüft Anmeldung und Größe und reicht den Strom ungepuffert an pocket-server weiter. Der prüft, ob der Nutzer der Eigentümer ist, ob das Token gegen fremde Seiten stimmt und ob genug Platz frei ist, schreibt Stück für Stück in eine versteckte Datei im Zielordner und legt sie erst am Ende unter ihrem Namen ab, ohne eine vorhandene Datei zu überschreiben. Nach der letzten Datei bekommt der Concierge einen Hinweis.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Person(n, "Eigentümer")
Container(fd, "Frontdoor")
Container(ps, "pocket-server")
ContainerDb(ab, "Ablage")
Container(co, "Concierge")
Rel(n, fd, "Datei als Strom")
Rel(fd, ps, "angemeldet? zu groß?")
Rel(ps, ab, "Stücke in versteckte Datei")
Rel(ps, ab, "fertig: unter freiem Namen ablegen")
Rel(ps, n, "abgelegt als …")
Rel(n, ps, "Vorgang fertig")
Rel(ps, co, "ein Hinweis mit allen Dateien")
@enduml
```

Warum so: Eine 200-MB-Datei liegt nie am Stück im Speicher, weder in nginx noch im Server. Bricht die Verbindung ab, bleibt nur eine versteckte Datei, die sofort gelöscht wird. Der Name entsteht erst am Schluss und nur, wenn er frei ist; so kann auch eine Rolle, die gleichzeitig eine Datei gleichen Namens schreibt, nichts verlieren. Der Hinweis ist Bequemlichkeit: Fehlt er, liegen die Dateien trotzdem in der Ablage.

## Ablauf 11: Einen MCP-Dienst verbinden

Nach dem Einspielen liegt auf der Broker-Seite eine offene Anfrage „Dienst verbinden“ mit vorbereiteten Freigaben; die Vorgabe dafür steht nur in der Konfiguration des Servers. Der Nutzer klickt „Verbinden“. Der Broker liest die OAuth-Angaben des Dienstes, registriert sich als Client mit der Adresse der Broker-Seite als Rückleitung und schickt den Browser mit einem einmaligen Zufallswert und einer PKCE-Prüfsumme zur Anmeldung. Nach der Zustimmung kommt der Browser zur Broker-Seite zurück; der Broker tauscht den Code gegen Tokens, legt sie im Tresor ab und legt die bestätigten Freigaben an. Über den Spool startet root die betroffenen Rollen neu, sobald sie frei sind; beim Start trägt `pocket-mcp einrichten` den Dienst in ihre `.mcp.json` ein.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Person(n, "Nutzer", "Browser")
Container(b, "Rechte-Broker")
System_Ext(d, "MCP-Dienst")
Container(r, "Rolle")
Rel(n, b, "Anfrage bestätigen: verbinden")
Rel(b, d, "Metadaten lesen, sich registrieren")
Rel(b, n, "weiter zur Anmeldung (state, PKCE)")
Rel(n, d, "anmelden, zustimmen")
Rel(d, n, "zurück zur Broker-Seite mit Code")
Rel(n, b, "Rückruf mit Code und state")
Rel(b, d, "Code gegen Tokens tauschen")
Rel(b, r, "Freigabe; Neustart, sobald frei")
@enduml
```

Warum so: Der Rückruf läuft über den Browser des Nutzers, deshalb genügt die Adresse im Tailnet, und nach außen muss nichts offen sein. Der Zufallswert verhindert, dass jemand dem Broker fremde Codes unterschiebt; PKCE, dass ein abgefangener Code allein nützt. Die Freigaben entstehen erst nach dem gelungenen Tausch, damit nie eine Freigabe auf einen unverbundenen Dienst zeigt. Neu gestartet wird nur im Leerlauf, weil Claude Code die Liste seiner MCP-Server nur beim Start liest.

## Ablauf 12: Eine Rolle ruft ein Werkzeug

Claude Code in der Rolle schickt `tools/call list_files` an `pocket-mcp`. Die Brücke reicht die Nachricht an den Rollen-Socket. Der Broker erkennt die Rolle am Prozess, prüft Sperre, Freigabe und Werkzeug, erneuert das Token, falls es bald abläuft, und schickt die Nachricht mit dem Token an den Dienst. Die Antwort, als JSON oder als Ereignisstrom, liest er bis zur passenden Antwort, höchstens 20 MB, und gibt sie als eine Zeile zurück. Ins Protokoll kommen Rolle, Dienst, Werkzeug, gekürzte Argumente, Größe, Dauer und Ergebnis.

```plantuml
@startuml
!include C4_Sequence.puml
!include stil.puml
Container(r, "Rolle", "Claude Code")
Container(bz, "pocket-mcp")
Container(b, "MCP-Gateway", "im Broker")
ContainerDb(t, "Tresor")
System_Ext(d, "MCP-Dienst")
Rel(r, bz, "tools/call (stdio)")
Rel(bz, b, "Nachricht, ohne Token")
Rel(b, b, "Rolle, Freigabe, Werkzeug prüfen")
Rel(b, t, "Token lesen")
Rel(b, d, "Nachricht mit Bearer")
Rel(d, b, "Antwort (JSON oder SSE)")
Rel(b, r, "Antwort, bereinigt; Protokoll ohne Inhalt")
@enduml
```

Warum so: Ein nicht freigegebenes Werkzeug kommt beim Dienst nie an, auch nicht `logout`, das beim Dienst die ganze Freigabe widerrufen würde. Lehnt der Dienst das Token ab, erneuert der Broker es einmal und wiederholt; scheitert das endgültig, zeigt die Seite „neu verbinden“, und der Concierge bekommt einen Hinweis, statt dass Rollen still scheitern.

## Weitere Abläufe in Kürze

**Erinnerungen** laufen ohne Modell. Ein Timer prüft jede Minute, ob eine Erinnerung fällig ist, und gibt sie dem Concierge als dringenden Auftrag. Ist er in der Quota-Pause oder übernimmt er nicht rechtzeitig, schickt der Timer selbst eine einfache Karte. Antworten wie „in einer Stunde“ führt der Server sofort aus.

**Die Nachtwartung** aktualisiert nachts Claude Code und das System und startet den Server bei Bedarf neu. Eine Rolle wird nur neu gestartet, wenn sie im Leerlauf ist, und der Concierge kann alles verschieben. Nach einem Neustart ist der Tresor versiegelt; Rollen bekommen dann sofort eine klare Fehlermeldung statt zu hängen, und der Concierge bittet den Nutzer, ihn zu entsperren.

**Gelöschte Karten** verschwinden auch am Gerät. Geräte speichern ihre Karten lokal und holen sonst nur, was seit ihrem Cursor neu ist; dass der Verteiler eine Karte gelöscht hat, erführen sie so nie. Darum trägt jeder Abruf den Bestand, die Liste der Fassungen, die das Gerät gerade zeigen darf, und der Strom schickt ihn nach dem Verbinden und bei jeder Änderung, spätestens mit dem nächsten Lebenszeichen. Das Gerät wirft alles andere weg. Drückt jemand doch noch auf eine gelöschte Karte, etwa offline, antwortet der Server 410: Die Antwort geht weder an die Eingangs-Queue noch an den Concierge, das Gerät verwirft die Karte und versucht es nicht noch einmal (ADR 80).

**Weggeklickte Fenster** bleiben weg. Bis Spec 045 war Schließen rein lokal: Der Verteiler hielt das Fenster weiter für zugestellt und schickte es mit jeder neuen Fassung oder beim nächsten Abruf von vorn wieder. Jetzt meldet das Gerät `close`, eine Auswahl gilt genauso; der Verteiler nimmt das Fenster aus dem Bestand dieses Geräts und stellt dort keine spätere Fassung mehr zu. Vorerst bekommen Geräte außer der Tageskarte ohnehin nur die Quittung nach einer Aufnahme (ADR 81).

**Die Webansicht öffnet nur mit der Tageskarte** (Spec 051). Vorher holte ein Browser ohne Gerätekopplung die Karten direkt aus der Ablage des Servers, in der die Karten aller Geräte liegen, und spielte beim ersten Laden den ganzen Rückstau ab; dazu kamen Fenster, die der Browser selbst gespeichert hatte. Jetzt speichert die Seite nur die Tageskarte und zeigt ein Fenster nur, wenn es zu einer Eingabe aus genau diesem Tab gehört (Aufnahme, Text, Interaktion, erkannt am Auftrag). Eine Quittung ohne Zielgerät geht nur noch an Geräte auf dem alten Bestandsweg, und dort liefert der Server die Karten eines Auftrags nur an die Herkunft, von der er kam.

**Die Architektur-Seite** baut sich jede Minute neu, aber nur, wenn ein Repo einen neuen Commit hat, und nur aus dem committeten Stand.
