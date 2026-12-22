# Anhang

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

Dieser Anhang sammelt Betriebsdetails und die vollständige Liste der Entscheidungen. Wie man einen Schalter tatsächlich umlegt, steht in den Anleitungen (zum Beispiel [Broker](../anleitung-broker.md), [Karten](../anleitung-karten.md), [Eingang](../anleitung-eingang.md), [Härtung](../anleitung-haertung.md)).

## A. Schalter und Standardwerte

Was gebaut, aber standardmäßig aus ist, schaltet nur der Nutzer um. Ein Update stellt nie etwas um.

| Schalter | Standard | Anderer Wert bewirkt |
| --- | --- | --- |
| Frontdoor | an | aus: Tailscale zeigt direkt auf pocket-server |
| Öffentlicher Eingang über Funnel | aus | an: Zugang aus dem Internet mit GitHub-Anmeldung; bleibt zu, solange keine gültigen GitHub-Werte da sind |
| Gemeinsamer Eingang auf dem Standardport | aus | an: Tailnet und Funnel teilen einen Port; nur nach erfolgreicher Probe-Anmeldung |
| Broker von außen | an | aus: die Broker-Seite ist von außen gar nicht erreichbar |
| Rechte-Broker und Tresor | an | aus: kein Broker, kein Tresor |
| GitHub über den Broker | direkt (eigenes Token der Bau-Rolle) | Broker: Rollen arbeiten ohne Token; nur nach grüner Probe, mit Rückweg |
| Härtung H1 | aus | an: Rollen ohne allgemeines root-Recht; derzeit nicht einschaltbar (ADR 48) |
| Netzgrenze (Spec 064) | aus | an: Firewall lässt eingehend nur das Tailnet und den UDP-Port von Tailscale zu, sshd ohne Root-Login und Passwort; `sudo pocket-netzgrenze an --probe 300` (mit Totmannschalter) oder `POCKET_CONCIERGE_NETZGRENZE=1` für neue Server; aus nur mit `sudo pocket-netzgrenze aus`, nie durch ein Update |
| Kartenverteiler | an | aus: kein Kartenverteiler |
| Kartenweg der Geräte | parallel (alter Weg und Kartenverteiler) | nur Kartenverteiler: alle Geräte mit eigenem Schlüssel, das alte Token nur noch als Bestandsgerät |
| Geräte von außen | aus | an (zwei Schalter, Frontdoor und pocket-server): Geräte-API, R1-Creation, Kopplung und Bild-Abruf von außen, nur mit Geräteschlüssel, gebremst |
| Bilderrahmen | Schatten (rendern ohne Upload) | Upload durch den Kartenverteiler, oder Bild-Abruf durch den Rahmen über den PikPakFeeder; in beiden Fällen entfällt der alte Upload-Dienst |
| Alter Upload-Dienst für den Rahmen | aus | an: lädt die Tageskarte zu festen Zeiten über den Broker hoch |
| Eingangs-Queue | an | aus: keine Eingangs-Queue |
| Weg der Geräte-Eingaben | Queue (Standard im Code: Inbox; auf dem Server seit 01.12. umgestellt) | Inbox: Eingaben direkt an den Concierge; die Queue fällt ohnehin auf die Inbox zurück, wenn sie fehlt |
| Einordnung durch ein kleines Modell | an | aus: nur Einordnung nach Regeln |
| Seite der Eingangs-Queue von außen | schreibbar | nur lesbar |
| Architektur-Seite | an | aus |
| Offene Anfrage „MCP-Dienst verbinden“ (Spec 059) | keine | `POCKET_CONCIERGE_MCP_VORSCHLAG="<dienst>:<rolle>[,…][:lesen]"`: nach dem Update liegt auf `/broker/` eine Anfrage mit vorbereiteten Freigaben; verbunden wird erst, wenn der Nutzer sie bestätigt |
| Ausnahmen im Sammel-Eintrag für Repos je Rolle (Spec 070) | keine | `POCKET_CONCIERGE_GITHUB_BULK_EXCLUDE="<owner>/<repo>[,…]"`: diese Repos sind auf `/broker/` beim Sammel-Eintrag nicht vorausgewählt (nur Vorauswahl, keine Sperre) |
| Ablage für Dateien | an | aus (`POCKET_CONCIERGE_FILES=0`): keine Seite „Dateien“, keine Upload-Location; das Verzeichnis bleibt |
| Transkription | keine | lokal oder Voxtral; Voxtral mit Schlüssel nur im Broker |
| Farbe des Bilderrahmens | Rot | Gelb |
| Altes Kartenformat für Geräte | an (jedes Gerät wählt je Anfrage) | aus: nur noch Raster; erst wenn kein Gerät es mehr nutzt und der Nutzer zustimmt, noch nicht gebaut |
| Zwei-Faktor-Pflicht bei GitHub | an | lockern: nur ein ausdrückliches „nein“ wird zugelassen, ein fehlendes Feld bleibt Ablehnung |

## B. Alle Architekturentscheidungen

Fünfzehn davon stehen ausführlich in [Kapitel 9](09-architekturentscheidungen.md). Die vollständigen Fassungen der übrigen stehen in den jeweiligen Specs ([Übersicht der Specs](../../specs/README.md)).

| Nr. | Titel | Datum | In einem Satz | Status |
| --- | --- | --- | --- | --- |
| 1 | Transkription lokal als Standard | 2026-11-26 | Audio verlässt den Server nur, wenn die Instanz es ausdrücklich so konfiguriert. | gilt |
| 2 | Upload in Stücken statt Streaming | 2026-11-26 | Aufnahmen mit eigener Kennung, nummerierte Stücke, wiederholbar und fortsetzbar. | gilt |
| 3 | Abfrage für Geräte ohne Push | 2026-11-26 | Playdate und Rahmen fragen ab, der Browser bekommt Push. | gilt |
| 4 | Deklarative Karten-DSL | 2026-11-26 | Ausgaben als geprüfte Karten, der Client rendert nur. | gilt; Darstellung über ADR 78 |
| 5 | Zuerst Bootstrap in der Cloud | 2026-11-28 | Erst ein laufender Agent auf dem Server, der den Rest selbst baut. | gilt |
| 6 | Downsampling in Lua | 2026-11-26 | Audio auf dem Playdate zunächst in Lua verkleinern, C nur bei Bedarf. | gilt |
| 7 | Transkription als austauschbarer Provider | 2026-11-28 | Keine, lokal oder Voxtral, wählbar je Instanz. | gilt; ergänzt durch 67 |
| 8 | Eigener Linux-Server mit Pulumi | 2026-11-28 | Kleiner Cloud-Server, Anbieter austauschbar, Host-Teil auf jedem Ubuntu. | gilt |
| 9 | Externe Tools nur über einen Broker | 2026-11-28 | Zugangsdaten liegen nie beim Agenten. | gilt; präzisiert durch 37, 58 |
| 10 | Eingangs-Queue vor dem Agenten | 2026-11-28 | Jede Eingabe zuerst in eine dauerhafte Queue, der Agent arbeitet in Batches. | gilt; präzisiert durch 62 |
| 11 | Generische Ansicht plus Geräte-Adapter | 2026-11-28 | Der Agent beschreibt geräteunabhängig, Adapter rendern je Gerät. | gilt; präzisiert durch 59 |
| 12 | Claude Code mit Abo | 2026-11-28 | Feste Kosten, Arbeit innerhalb der Quota. | gilt (Kapitel 9) |
| 13 | Fernsteuerung als Admin-Zugang | 2026-11-28 | Die Fernsteuerung von Claude Code bleibt Notzugang, unabhängig von eigenen Diensten. | gilt |
| 14 | Rollen als getrennte Sitzungen | 2026-11-28 | Je Rolle eine Sitzung mit eigenem Verzeichnis und eigener Inbox. | gilt (Kapitel 9) |
| 15 | Concierge als einziger Gesprächspartner | 2026-11-28 | Unterwegs spricht der Nutzer nur mit dem Concierge. | gilt |
| 16 | Wiederanlauf über systemd | 2026-11-28 | Rollen laufen als Dienste und setzen nach Neustart fort. | gilt |
| 17 | Persönliche Werte nur in GitHub-Secrets | 2026-11-28 | Repo und Workflow-Logs sind öffentlich. | gilt |
| 18 | Server nicht neu bauen | 2026-11-28 | Änderungen nur per Update-Befehl, Zustand bleibt erhalten. | gilt |
| 19 | Web-Simulator vor dem Playdate | 2026-11-28 | Karten zuerst im Browser in Playdate-Größe entwickeln. | gilt |
| 20 | Zugang nur über Tailscale | 2026-11-28 | Kein offener Port, kein SSH von außen. | gilt (Kapitel 9) |
| 21 | Rollentypen mit Vorlagen | 2026-11-28 | Typen und Vorlagen im Repo, Namen nur auf dem Server. | gilt |
| 22 | Bau-Rolle mit eigenem Token | 2026-11-28 | Lokaler Klon mit einem auf wenige Repos beschränkten Token. | gilt bis zur Umstellung; dann ersetzt durch 58 |
| 23 | Gedächtnis des Concierge als privates Repo | 2026-11-28 | Der Concierge sichert sein Verzeichnis selbst in ein privates Repo. | gilt |
| 24 | Nächtliches Wartungsfenster | 2026-11-28 | Updates und Neustarts nachts, nur im Leerlauf, verschiebbar. | gilt |
| 25 | Geräte-Eingaben über die Inbox des Concierge | 2026-11-28 | Der laufende Concierge bearbeitet Geräte-Eingaben über seine Inbox. | ersetzt durch 62 (seit 01.12. live); Inbox nur noch Rückfall |
| 26 | Voxtral als Provider | 2026-11-28 | Mistral-Transkription als günstige Option, ein Upload-Weg für alle Geräte. | gilt |
| 27 | Push an den Browser per SSE | 2026-11-28 | Eine Richtung reicht, Fortsetzen über einen Cursor. | gilt |
| 28 | Web-Oberfläche nur im Tailnet mit Erlaubnisliste | 2026-11-28 | Tailscale liefert die Identität. | geändert durch 45 |
| 29 | Passwort und Funnel für die Web-Oberfläche | 2026-11-28 | Öffentlicher Eingang mit Passwort. | ersetzt durch 39, 45, 50 |
| 30 | Erinnerungen ohne To-do-Dienst | 2026-11-28 | Die To-do-Liste des Concierge bleibt Quelle, ein Timer ist nur der Wecker. | gilt |
| 31 | Tiles und Schrift im Playdate-Format | 2026-11-28 | Grafik als Dateien, die der Playdate ohne Umwandlung lädt. | gilt; Quelle ist das HansDither-Projekt (78) |
| 32 | Frontdoor als eigene nginx-Instanz | 2026-11-29 | Ein Eingang mit Prüfung vor jeder Seite. | gilt; geändert durch 40, 45 |
| 33 | Quota passiv aus drei Quellen | 2026-11-29 | Limit-Meldung, Terminal, Statuszeile. | gilt (Kapitel 9) |
| 34 | Aktionen-Overlay statt Knöpfen | 2026-11-29 | A öffnet ein Menü für Auswahl und Abhaken. | ersetzt durch 78 |
| 35 | Feste Layouts als DSL-Form | 2026-11-30 | Der Agent liefert Daten, der Server gestaltet die Tageskarte. | gilt; Abendlayout seit 77 nur Altlast |
| 36 | Kartenprofil für den Bilderrahmen | 2026-11-30 | Der Server zeichnet das Bild für den Rahmen. | geändert durch 54 und 78 (Bild aus dem Raster) |
| 37 | Rechte-Broker vor OpenBao | 2026-11-30 | Geheimnisse nur im Tresor, Nutzung stellvertretend. | gilt (Kapitel 9) |
| 38 | Ein Schlüssel, versiegelt nach Neustart | 2026-11-30 | Der Tresor-Schlüssel liegt nie auf dem Server. | gilt; geändert durch 47 |
| 39 | Anmeldung über GitHub | 2026-11-30 | OAuth mit Konto-ID und Zwei-Faktor, Token sofort verworfen. | gilt; geändert durch 45, 47, 51 |
| 40 | Ein Eingang auf dem Standardport | 2026-11-30 | Tailnet und Funnel teilen einen Port, Zone aus Angaben des Tailscale-Dienstes. | gebaut, standardmäßig aus; geändert durch 45 |
| 41 | Härtung H1 | 2026-11-30 | Rollen ohne allgemeines root-Recht, root nur über Katalog. | gebaut, aus (Kapitel 9) |
| 42 | Einrichtung des Tresors im Browser | 2026-11-30 | Alles ohne SSH, Schlüssel genau einmal angezeigt. | gilt; Passkey-Teil ersetzt durch 47, 49 |
| 43 | Zustellung über einen root-Helfer | 2026-11-30 | Der Broker schreibt nur in seinen Spool, ein Helfer stellt zu. | gilt |
| 44 | Privilegierte Aktionen mit Katalog und Prüfsumme | 2026-11-30 | Freigegeben wird genau, was der Nutzer gesehen hat. | gilt, wirkt nur mit H1 |
| 45 | Tailnet ohne Web-Anmeldung, außen nur GitHub | 2026-11-30 | Kein Passwort, kein zweiter Login im Tailnet. | gilt (Kapitel 9) |
| 46 | Step-up über GitHub, bestätigt von pocket-server | 2026-11-30 | Zweite Bestätigung für Broker-Änderungen. | ersetzt durch 47 |
| 47 | Im Tailnet volle Rechte ohne Step-up | 2026-11-30 | Die Tailscale-Identität reicht für alles im Broker. | gilt |
| 48 | Nicht fälschbare Tailnet-Zone | 2026-11-30 | Tailscale soll auf einen lokalen Socket zeigen, den nur Berechtigte öffnen. | entschieden, nicht gebaut |
| 49 | Keine Passkeys | 2026-11-30 | Weder als Anmeldung noch als zweite Bestätigung. | gilt |
| 50 | Kein Web- oder Master-Passwort | 2026-11-30 | Notzugang nur lokal per Einmal-Link. | gilt |
| 51 | Konten-Erlaubnisliste im Broker | 2026-11-30 | Gäste mit GitHub-Konto und Seitenrechten, genau ein Eigentümer. | gilt; geändert durch 52 |
| 52 | Seitenzonen, Broker von außen | 2026-11-30 | Jede Seite hat eine Zone, der Broker ist von außen nur für den Eigentümer. | gilt; Step-up-Teil ersetzt durch 70 |
| 53 | Upload-Dienst für den Bilderrahmen | 2026-11-30 | Eigener Dienst lädt das Bild über den Broker hoch. | gilt bis zur Umstellung; dann ersetzt durch 59 bzw. 73 |
| 54 | Bilderrahmen mit eigenem Layout und vier Farben | 2026-11-30 | Weißer Rand, Schwarz, Weiß, Rot, Gelb. | gilt für die Farben; Layout aus dem Raster (78) |
| 55 | Architektur-Seite aus eigenem Generator | 2026-11-30 | Statische Seite aus dem committeten Stand, ohne Netz. | gilt |
| 56 | Diagramme nur als PlantUML C4 | 2026-11-30 | Text statt Bild, lokal gerendert, A4 hochkant. | gilt |
| 57 | Status der Architektur-Seite ohne Token | 2026-11-30 | Nur lokale Quellen für „läuft“ und „Freigabe nötig“. | gilt; GitHub-Teil offen |
| 58 | GitHub nur über den Broker | 2026-11-30 | Fähigkeit statt Geheimnis. | gebaut, wirkt nach Umstellung (Kapitel 9) |
| 59 | Kartenverteiler als eigener Dienst | 2026-11-30 | Eine Stelle entscheidet, welches Gerät was sieht. | gilt (Kapitel 9) |
| 60 | Matrix, Vertraulichkeit und Geräteschlüssel | 2026-11-30 | Zwei Stufen Vertraulichkeit, je Gerät ein sperrbarer Schlüssel. | gilt; Matrix geändert durch 74, 77 |
| 61 | Rechte auf der Seite des Kartenverteilers | 2026-11-30 | Von außen nur ansehen und mindern. | geändert durch 75 (gilt nur noch mit H1) |
| 62 | Eingangs-Queue als eigener Dienst | 2026-11-30 | Ablegen und Quittung sofort, Einordnung danach. | gilt (Kapitel 9) |
| 63 | Quittung nur am Herkunftsgerät | 2026-11-30 | Quittung an genau ein Gerät, Knöpfe direkt zurück zur Queue. | gilt |
| 64 | Rahmen mit acht Listenzeilen und Schwerpunkt | 2026-12-01 | Aufteilung je Tag wählbar. | ersetzt durch 69 |
| 65 | Rahmen zu drei festen Zeiten | 2026-12-01 | Drei Bilder am Tag. | ersetzt durch 68 |
| 66 | R1-Creation im Repo, von außen nur mit Geräteschlüssel | 2026-12-01 | Der Server liefert die Creation aus, Zugang von außen nur hinter zwei Schaltern. | gilt; geändert durch 72 |
| 67 | Voxtral-Schlüssel im Broker | 2026-12-01 | pocket-server baut die Anfrage, der Broker setzt den Schlüssel ein. | gilt |
| 68 | Rahmen stündlich mit Start und Abschluss | 2026-12-01 | Feste Uploadzeiten über den Tag. | gilt bis zur Umstellung auf den Bild-Abruf (73); Abschluss geändert durch 77 |
| 69 | Tageskarte fest 3 + 3 mit „Gerade dran“ | 2026-12-01 | Fester Überblick auf allen Geräten. | gilt |
| 70 | Kein Step-up für den Broker | 2026-12-01 | Der Eigentümer darf von außen alles. | gilt (Kapitel 9) |
| 71 | QR-Code des R1 im Browser | 2026-12-01 | Der Schlüssel geht durch kein Terminal und keinen Helfer. | gilt |
| 72 | Playdate-App aus der CI, Kopplung am Gerät | 2026-12-01 | Öffentlicher Build ohne Adresse und Schlüssel, Kopplung per Gerätecode. | gilt |
| 73 | Karte bei Abruf prüfen, Rahmen holt sein Bild | 2026-12-01 | Auslöser ist immer ein Gerät, nie eine Uhr. | gilt (Kapitel 9) |
| 74 | Matrix nur für die Tageskarte, alles andere Fenster | 2026-12-01 | Antworten und Fragen erreichen jedes interaktive Gerät, den Rahmen nie. | gilt; geändert durch 77 |
| 75 | Eigentümer darf auf der Kartenseite von außen alles | 2026-12-01 | Kein Unterschied mehr nach Zone, mit H1 nur mindern. | gilt |
| 76 | Karteninhalte sieben Tage, keine Bilder | 2026-12-01 | Bilder werden bei Bedarf neu gerendert. | ersetzt durch 79 |
| 77 | Nur noch die Tageskarte | 2026-12-01 | Abschluss als Phase „abend“ derselben Karte. | gilt (Kapitel 9) |
| 78 | Die Tilemap ist das einzige Medium | 2026-12-01 | Ein Renderer im Server, Geräte setzen nur Tiles, Rahmenbild aus dem Raster. | gebaut für Server, Rahmen und Playdate; Web und R1 folgen (Kapitel 9) |
| 79 | Der Kartenverteiler hortet nichts | 2026-12-02 | Je Karte nur die aktuelle Fassung, letzte Tageskarte, Fenster bis zur Antwort; Archiv ist das Tagebuch. | gilt (Kapitel 9), ersetzt 76 |
| 80 | Geräte gleichen ihren Bestand ab, gelöschte Karten sind 410 | 2026-12-02 | Abruf und Strom tragen die gültigen Fassungen, Geräte verwerfen den Rest; Antworten auf gelöschte Karten gehen nirgends hin. | gilt (Spec 044) |
| 81 | Geräte zeigen nur die Tageskarte und die Quittung | 2026-12-03 | Fenster an Geräten nur für die Typen aus einer Liste (Standard: Quittung); Schließen meldet das Gerät, danach kommt das Fenster dort nie wieder. | gilt (Spec 045) · Entscheidung des Nutzers |
| 82 | Diktat am R1 über die Spracherkennung von rabbitOS | 2026-12-03 | Langes Drücken startet die Erkennung des Systems, die Creation schickt nur den Text; Ton vom R1 kommt nicht mehr bei uns an. Abschaltbar. | gilt (Spec 046), Standard an bis Entscheidung des Nutzers |
| 83 | Google Drive auf Abruf statt eingehängt | 2026-12-05 | Ein eigener Dienst holt einzelne Dateien nur auf Abruf, nur lesend und aus einem Ordner; kein FUSE-Mount. | zurückgenommen 2026-12-05 (Spec 057 zurückgebaut), ersetzt durch 84 |
| 84 | Ablage im Dateisystem statt Broker oder Drive | 2026-12-05 | Ein gemeinsames Verzeichnis für Web-Oberfläche und Rollen, Upload als Strom nur für den Eigentümer, nie überschreiben; feste Unterordner für späteres Andocken. | gilt (Kapitel 9, Spec 058), ersetzt 83 |
| 87 | Volle Claude-Anmeldung über die Seite, root schreibt nur `.credentials.json` | 2026-12-21 | `claude auth login` über den Broker, root prüft und ersetzt die Datei der Rollen-Kennung atomar, der Broker behält nur das Ablaufdatum. | gilt (Kapitel 9, Spec 062) |
| 88 | Broker-Seite nach Ant-Design-Mustern mit eigenem CSS, ohne Bibliothek | 2026-12-22 | Übersicht, Menü und Ansichten über Hash-Adressen; eigenes CSS und reines JavaScript statt antd (keine React-/Build-Kette, keine Lieferkette am Tresor, CSP unverändert). | gilt (Kapitel 9, Spec 071) |
