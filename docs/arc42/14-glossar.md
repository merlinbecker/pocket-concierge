# 14. Glossar

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

| Begriff | Bedeutung |
| --- | --- |
| Abschluss-Ansicht | Die Tageskarte am Abend: Phase „abend“ mit den Listen „erledigt“ und „verschoben“, dazu der nächste Termin und „Gerade dran“. Ersetzt die frühere Abendkarte. |
| Abruf-Schlüssel | Geräteschlüssel des Bilderrahmens, mit dem der PikPakFeeder genau das Bild dieses Rahmens abholen darf, sonst nichts. |
| Admin-Kennung | Mit H1 die eigene Unix-Kennung des Menschen mit root-Recht; Voraussetzung und Rückweg der Härtung. |
| Akteur | Wer im Protokoll eines Dienstes etwas getan hat; beim Eigentümer von außen immer aus der Kontenliste des Brokers, nie aus Angaben der Anfrage. |
| Architektur-Seite | Statische Seite mit Specs und arc42 aller Bau-Repos, gebaut auf dem Server aus dem committeten Stand. |
| Ausgang | Teil der Eingangs-Queue für Meldungen und Fragen der Rollen an den Nutzer. |
| Batch | Gruppe von Eingaben zu einem Thema, die der Concierge auf einmal holt; Dringendes zuerst. |
| Bestandsgerät | Das frühere gemeinsame Geräte-Token, das im Kartenverteiler als sperrbares Gerät weiterlebt. |
| Bild-Abruf | Der Bilderrahmen holt sein Bild beim Aufwachen über den PikPakFeeder, statt es nach Zeitplan zu bekommen. |
| Broker (Rechte-Broker) | Dienst unter eigener Kennung, über den allein Rollen und Dienste Geheimnisse benutzen; verwaltet Anfragen, Freigaben und Protokoll. |
| C4 | Modell für Architekturbilder in den Ebenen Kontext, Container, Komponente und Code; hier mit C4-PlantUML gezeichnet. |
| Concierge | Die Rolle, mit der der Nutzer spricht: nimmt an, ordnet, verteilt und liefert die Tageskarte. |
| Creation | App des Rabbit R1: eine Webseite in seiner WebView, die der Server ausliefert. |
| Eigentümer | Das eine GitHub-Konto, das alles darf, auch Broker und Kartenverteiler; nicht entfernbar, übertragbar. |
| Eingangs-Queue | Dienst, der jede Eingabe sofort ablegt, quittiert, einordnen lässt und dem Concierge in Batches gibt. |
| Einordnung (Triage) | Vorschlag eines kleinen Modells ohne Werkzeuge für Thema, Art und Dringlichkeit einer Eingabe; mit Rückfall auf feste Regeln. |
| Entsperren | Dem Tresor nach einem Neustart den Schlüssel geben, damit er seine Daten lesen kann. |
| Fähigkeit statt Geheimnis | Grundsatz für GitHub: Rollen dürfen GitHub benutzen, besitzen aber kein Token; ihre Werkzeuge enden im Broker. |
| Fassung | Stand einer Karte; eine neue Fassung ersetzt die alte auf allen Geräten, Auffrischen und Abhaken erzeugen abgeleitete Fassungen. |
| Fenster | Darstellung jeder Karte außer der Tageskarte: erscheint über der Tageskarte und verschwindet nach Lesen oder Antwort. |
| Fokusziel | Stelle im Tile-Raster, die der Nutzer anwählen kann; trägt die fertige Interaktion und die Tiles der Vormerkung. |
| Freigabe | Erlaubnis des Nutzers für genau eine Identität, ein Geheimnis, eine Nutzungsart und eine Dauer; jederzeit entziehbar. |
| Frontdoor | Eigene nginx-Instanz vor allen Webseiten, die vor jeder Seite fragt, ob die Anfrage durch darf. |
| Funnel | Tailscale-Funktion, die den Server auf wenigen festen Ports aus dem Internet erreichbar macht. |
| Gerade dran | Abschnitt der Tageskarte mit dem, woran der Nutzer gerade mit dem Concierge arbeitet; nichts zum Abhaken. |
| Gerätecode | Kurzer Code, den ein Gerät beim Koppeln zeigt und den der Eigentümer auf der Seite des Kartenverteilers bestätigt. |
| Geräteprofil | Darstellung für eine Geräteklasse mit Größe, Farben und Bedienung, z. B. 400 × 240 in 1 Bit für Browser und Playdate. |
| Geräteschlüssel | Eigener Schlüssel je Gerät, auf dem Server nur als Hash gespeichert und einzeln sperrbar. |
| H0, H1 | Härtungsstufen: H0 (heute) Rollen mit allgemeinem root-Recht; H1 Rollen ohne, root nur über einen Katalog freigegebener Aktionen. |
| HansDither | Pixel-Editor, in dem der Nutzer die gemeinsame Tilemap pflegt; Quelle der Tilemap. |
| Hash-Kette | Form der Protokolle: Jeder Eintrag enthält einen Hash über seinen Vorgänger, sodass Lücken und Änderungen auffallen. |
| Identität | Welche Rolle oder welcher Dienst einen lokalen Socket aufruft, erkannt am Prozess, nie an Angaben der Anfrage. |
| Karten-DSL | Format der Karten, die der Agent liefert ([Beschreibung](../karten-dsl.md)). |
| Kartenverteiler | Dienst zwischen Rollen und Geräten: prüft, wählt je Gerät aus, rendert, stellt zu und gleicht ab. |
| Kontenliste | Liste der GitHub-Konten mit Zugang zur Webseite und ihren Seitenrechten, verwaltet im Broker. |
| OpenBao | Quelloffener Tresor für Geheimnisse, hier nur lokal über einen Socket erreichbar. |
| PicPak | E-Ink-Bilderrahmen mit 400 × 300 Pixeln in vier Farben. |
| PikPakFeeder | Vermittler, bei dem sich der Bilderrahmen meldet und der dann bei uns das aktuelle Bild abholt. |
| Playdate | Kleine Spielkonsole mit 1-Bit-Bildschirm, Kurbel und Mikrofon; App aus der CI, Kopplung per Gerätecode. |
| Probe-Anmeldung | Erste erfolgreiche GitHub-Anmeldung über die öffentliche Adresse; Bedingung für den gemeinsamen Eingang. |
| Quarantäne | Ablage beim Broker, in die ein Push zuerst kommt; erst nach der Prüfung geht er zu GitHub. |
| Quota-Pause | Zustand nach einem Limit der Abo-Quota: kein Wecken bis zur Reset-Zeit. |
| Rabbit R1 | Kleines Gerät mit Bildschirm, Scrollrad, Seitentaste und Mikrofon; zeigt die Tageskarte in Leuchtorange. |
| Rolle | Claude-Code-Sitzung mit eigenem Arbeitsverzeichnis, eigenen Regeln und eigener Inbox. |
| Schalter | Einstellung, mit der der Nutzer etwas Gebautes einschaltet ([Anhang A](15-anhang.md#a-schalter-und-standardwerte)). |
| Schattenbetrieb | Ein neuer Weg rechnet mit, ohne nach außen zu wirken. |
| Bezeugter Absender | Vom Rechte-Broker unterschriebene Angabe, wer einen Inbox-Auftrag abgelegt hat (Zeile `attest:`, Spec 069); prüfen mit `pocket-inbox verify`. |
| Schleifenbremse | Grenze des Watchers für Weckvorgänge je Rollenpaar im Zeitfenster (Spec 068); darüber bleiben Aufträge liegen, bis das Fenster abläuft. |
| Seitenzone | Bewusst gesetzte Sichtbarkeit einer Seite: für alle angemeldeten Konten, nur für den Eigentümer oder nur im Tailnet. |
| Spool | Ordner, in den der Broker Hinweise und auszuliefernde Dateien schreibt; ein root-Helfer stellt sie zu. |
| Step-up | Zusätzliche Bestätigung für ändernde Aktionen; im Tailnet und für den Eigentümer von außen abgeschafft. |
| Store-and-forward | Eingaben werden zuerst gespeichert und dann weitergereicht; jeder Schritt darf wiederholt werden. |
| Tageskarte | Die eine Übersichtskarte „heute“ mit Terminen, To-dos und „Gerade dran“, abends mit Abschluss-Ansicht. |
| Tailnet | Privates Netz der eigenen Geräte über Tailscale. |
| Tilemap | Bildtabelle mit allen Tiles: Schrift, Icons, Linien, Kästchen. Das einzige Darstellungsmittel. |
| Tile-Raster | Breite, Höhe und Liste von Tile-Nummern, die ein Gerät nur noch setzen muss, dazu Fokusziele. |
| Tresor | OpenBao; versiegelt nach jedem Neustart. |
| Vertraulichkeit | „offen“ oder „vertraulich“ je Karte und als Höchstwert je Gerät. |
| Vormerkung | Sofortige Anzeige „abgehakt, aber noch nicht bestätigt“ auf allen Geräten. |
| Watcher | Weckt Rollen bei neuen Aufträgen und respektiert die Quota-Pause; einzige Stelle, die in Sitzungen tippt. |
| Zone | Herkunft einer Anfrage: Tailnet mit Identität oder öffentlich; bezeugt allein vom Tailscale-Dienst. |
