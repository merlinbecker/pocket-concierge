# 11. Risiken und technische Schulden

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

Die Risiken sind nach Auswirkung und Wahrscheinlichkeit für den heutigen Betrieb geordnet, also ohne Härtung und mit den Schaltern auf ihren Standardwerten.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person_Ext(a, "Angreifer", "eingeschleuste Anweisung oder gestohlene Sitzung")
Container(ro, "Rollen", "Claude Code mit Shell", "heute mit allgemeinem root-Recht")
Container(fd, "Frontdoor", "", "Zone aus Angaben des Tailscale-Dienstes")
Container(br, "Rechte-Broker", "", "Eigentümer darf von außen alles")
ContainerDb(tok, "GitHub-Token", "im Home der Rollen", "bis zur Umstellung")
Rel_D(a, ro, "verführt")
Rel_D(a, fd, "mit fremder Sitzung")
Rel_D(ro, br, "liest mit root alles")
Rel_D(ro, tok, "liest")
Rel_D(fd, br, "")
@enduml
```

Das Bild zeigt die drei Wege, auf denen heute am meisten schiefgehen kann: eine verführte Rolle mit root-Recht, eine gestohlene Anmeldung des Eigentümers und das GitHub-Token, das noch im Home liegt. Die Sicherheitsprüfung vom Dezember (Spec 066) bestätigt diese Reihenfolge; ihre Ergänzungen stehen im Abschnitt „Aus der Sicherheitsprüfung“.

## Die wichtigsten Risiken

**1. Rollen haben heute allgemeines root-Recht.** Eine durch eingeschleuste Anweisungen verführte Rolle könnte alles lesen, auch den Speicher des Brokers und den entsperrten Tresor. Die Härtung H1 ist gebaut, lässt sich aber erst einschalten, wenn die Tailnet-Zone lokal nicht mehr nachgeahmt werden kann. Der Weg dahin ist gebaut (Spec 065, Schalter aus). Nächster Schritt: Tailnet-Tür umschalten, dann H1 einschalten.

**2. Die Tailnet-Zone ist lokal nachahmbar, bis der Nutzer umschaltet.** Solange Tailscale die Frontdoor über eine lokale TCP-Verbindung erreicht, könnte jeder lokale Prozess eine Anfrage mit Tailnet-Identität vortäuschen und hätte damit alle Rechte, auch im Broker. Die Abhilfe ist gebaut (Spec 065): Tailscale zeigt auf einen Unix-Socket der Frontdoor, pocket-server und die Web-Sockets der Dienste glauben die Identität nur noch, wenn die Anfrage nachweislich von der Frontdoor kommt. Ohne H1 ist das nur Teilschutz (Rollen haben sudo und dieselbe Kennung wie die Frontdoor); auch mit H1 bleiben Dienste unter der Agenten-Kennung angreifbar (Risiko 8), der Broker nicht.

**3. Das GitHub-Token liegt im Home aller Rollen, bis der Nutzer umstellt.** Jede Rolle und jede eingeschleuste Anweisung könnte es lesen und alles tun, was es darf. Der Weg über den Broker ist gebaut; es fehlen die Umstellung durch den Nutzer und danach die Erneuerung des Tokens.

**4. Ein Faktor je Weg.** Im Tailnet reicht die Tailscale-Identität, von außen die GitHub-Sitzung des Eigentümers. Seit dem 01.12. darf diese Sitzung im Broker und im Kartenverteiler alles: Wer sie übernimmt, könnte Geheimnisse freigeben, ein eigenes Gerät koppeln und vertrauliche Karten mitlesen. Das ist eine bewusste Entscheidung des Nutzers. Gegenmittel: Hardware-Schlüssel bei GitHub und Tailscale, Abmelden auf fremden Geräten, notfalls den Broker von außen abschalten; mit H1 bleibt es von außen beim Ansehen.

**5. Die Quota reicht nicht, oder die Abo-Bedingungen ändern sich.** Ein Wochenlimit legt alle Rollen für Tage still. Eingaben gehen nicht verloren, werden aber erst nach dem Reset bearbeitet. Pause und geordnetes Wecken sind gebaut; die Statistik zeigt, wo sich sparen lässt.

**6. Der Tresor-Schlüssel geht verloren.** Dann sind alle Geheimnisse weg. Die Wahrscheinlichkeit ist gering, die Auswirkung groß; eine Offline-Kopie des Schlüssels ist Pflicht.

**7. Undokumentierte Quellen ändern sich.** Die Limit-Meldung im Gesprächsverlauf, die Angaben von Tailscale bei Funnel und das Zwei-Faktor-Feld bei GitHub sind nicht oder nur halb dokumentiert. Ändert sich eines davon, brechen Pause, Bremse oder Anmeldung. Es gibt Rückfälle, und die Probe-Anmeldung prüft das GitHub-Feld.

**8. Dienste mit sensiblen Daten laufen unter der Agenten-Kennung.** pocket-server, Kartenverteiler und Eingangs-Queue teilen sich die Kennung der Rollen. Rollen könnten deshalb Sitzungen fälschen, vertrauliche Karten lesen und die Laufzeitordner dieser Dienste verändern, auch mit H1 und Tailnet-Tür. Eigene Kennungen für diese Dienste sind offen ([Kapitel 13](13-offene-fragen.md)).

**9. Die Tilemap ist auf dem Playdate noch nicht in der Hand erprobt.** Server, Rahmenbild und Playdate-App sind auf die Tilemap umgestellt, aber ob der Playdate die große Bildtabelle flüssig setzt und die Antwortköpfe des Servers zuverlässig liest, zeigt erst ein Test am echten Gerät. Bis dahin hält der Playdate seinen alten Zeichenweg als Rückfall, und die Formatweiche je Anfrage lässt alte Builds unverändert weiterlaufen. Das Layout des Rahmens hat sich mit dem Raster sichtbar verändert; ob es am echten Rahmen gut lesbar ist, prüft der Nutzer.

**10. MCP-Dienste Dritter ändern sich oder sperren eigene Clients.** Der erste Dienst bietet die Registrierung offen an, seine Bedingungen für eigene Clients sind aber nicht gefunden; Werkzeuge und Schema können sich ändern. Folge wären Ausfälle, keine Rechteausweitung: Unbekannte Werkzeuge sind gesperrt, und die Seite zeigt „neu verbinden“, wenn die Tokens nicht mehr gelten. Die Daten laufen beim Dienst ohnehin über dessen Server, egal welcher Client fragt.

## Aus der Sicherheitsprüfung (Spec 066)

Die [Sicherheitsprüfung vom Dezember 2026](../sicherheitspruefung-2026-12.md) hat die Liste gegen OWASP Top 10:2025 und die OWASP-Liste für LLM-Anwendungen gehalten. Von außen fand sie keine ausnutzbare Lücke. Sie bestätigt die Risiken 1 bis 4 und 8 und fügt diese hinzu bzw. bewertet sie neu:

| Risiko | Bewertung | Warum | Maßnahme |
| --- | --- | --- | --- |
| Eingeschleuste Anweisungen treffen auf volle Rechte (LLM01, LLM06) | hoch | Rollen lesen Mails, Notizen, Webseiten, Issues und Dateien; heute haben sie zugleich root und ein GitHub-Token | Spec 065, dann H1; GitHub über den Broker. Grundsatz „Inhalte sind Daten“ steht seit Spec 067 in allen Vorlagen (gilt für neue Rollen; bestehende übernehmen ihn nach Okay des Nutzers, `docs/rollen.md`) |
| Absender von Aufträgen zwischen Rollen ist nicht bezeugt | mittel → niedrig mit H1 | Der Absender steht im Auftrag selbst; unter einer gemeinsamen Kennung kann jeder Prozess jeden Absender angeben | **Gebaut (Spec 069):** Der Broker bezeugt den Absender (Identität am Socket, Unterschrift), `pocket-inbox verify`, der Watcher beim Wecken, die Schleifenbremse und die Vorlagen werten sie aus; Unbezeugtes gilt als fremder Inhalt. Ohne H1 nur Schutz gegen Versehen und Injektion ohne root |
| Das Claude-Konto ist ein Weg hinein | mittel | Über Remote Control steuert es die Rollen und damit heute eine Shell mit root | Hardware-Schlüssel für das Konto; H1 begrenzt den Schaden |
| Was auf `main` landet, läuft beim nächsten Update als root | mittel | Schreiben dürfen der Eigentümer und jede Rolle mit dem Token; mit H1 kommen Änderungen an der Web-Oberfläche ohne Freigabe auf den Server und laufen im Browser des Eigentümers | Regelsatz für `main`; Schreiben auf `main` nur mit Freigabe im Broker; Web-Oberfläche ist seit Spec 065 nicht mehr in der Positivliste; CSP folgt |
| Volle Claude-Anmeldung und Gesprächsverläufe aller Rollen unter einer Kennung (LLM02) | mittel | Jede Rolle kann Anmeldung und Verläufe jeder anderen lesen, also alles, was eine andere Rolle je gelesen hat | eigene Kennungen je Rolle (später) |
| Gedächtnis hält eine eingeschleuste Anweisung fest (LLM04) | mittel | Regeln und Notizen einer Rolle sind Dateien, die die Rolle selbst schreibt | Änderungen an Regeln und Gedächtnis in der Nachtwartung zusammenfassen |
| Schleife zwischen zwei Rollen verbraucht die Quota (LLM10) | gering (seit Spec 068) | Antworten wecken die andere Rolle; bis Spec 068 bremste nur die Quota | gebaut (Spec 068): Schleifenbremse je Rollenpaar im Watcher (Standard 10 Weckvorgänge in 30 Minuten), Hinweis an den Concierge, Anzeige in `pocket-status`; wirkt nach `pocket-update` |
| Lieferkette ohne Prüfung (A03, LLM03) | mittel | offene Versionen, kein Lock, keine Meldung über bekannte Lücken, Actions nur über Tags | ruff `S`/`BLE`, pip-audit, gitleaks, Dependabot, feste Versionen |
| SSH nur durch die Firewall abgeschirmt (A02) | mittel | Der Dienst lauscht auf allen Schnittstellen; ohne Firewall wäre er im Internet | Spec 064 |
| Keine strenge Content-Security-Policy (A02, LLM05) | mittel | Seiten der Rollen teilen die Herkunft mit Web-UI und Broker | CSP je Bereich, später eigene Subdomains |

**Technische Schuld aus der Prüfung:** Die vier kleinen CI-Werkzeuge aus dem Review fehlen noch. Der Grundsatz „Inhalte sind Daten“ steht seit Spec 067 in allen Vorlagen; bestehende Rollen haben ihn erst, wenn er dort übernommen ist.

## Technische Schulden

Die größte Schuld sind **doppelte Wege bis zum Umschalten**: Upload-Dienst und Bild-Abruf für den Rahmen, eigenes Token und GitHub über den Broker, gemeinsames Geräte-Token und Geräteschlüssel, altes Karten-JSON und Tile-Raster samt den alten Renderern in Browser und Playdate. Jeder Weg ist getestet, aber zwei Wege kosten Pflege. Nach jedem Umschalten wird der alte Weg zurückgebaut; bei der Eingangs-Queue bleibt der Weg über die Inbox nur noch als Rückfall.

Daneben gibt es **Altlasten**: Reste von Passwort-Anmeldung und Passkeys werden nur noch ignoriert bzw. beim Start gelöscht, ältere Specs enthalten überholte Abschnitte, und die Abendkarte wird noch als Altlieferung angenommen und in den Abschluss der Tageskarte umgewandelt. Der **Playdate-Client** und der **Rabbit R1** sind nie auf echter Hardware gelaufen.

## Anhang: weitere Risiken

| Risiko | Auswirkung | Gegenmaßnahme |
| --- | --- | --- |
| Geräte-API und Kopplung von außen (nach zwei Schaltern) | Fremde Schlüssel belasten den Dienst; viele anonyme Kopplungsstarts blockieren echte | nur eigene Geräteschlüssel, nie das alte Token; Bremsen in Frontdoor und Kartenverteiler; Schlüssel nur nach Bestätigung durch den Eigentümer |
| Schlüssel auf Playdate oder im QR-Code des R1 | Wer Gerät oder Bild hat, kann das Gerät nachahmen | je Gerät sperrbar, wirkt binnen Sekunden; QR nur im eigenen Browser gezeichnet |
| Öffentliche CI baut die Playdate-App | Adresse, Schlüssel oder das SDK landen im öffentlichen Archiv | Build ohne Konfiguration, Prüfung auf verbotene Inhalte, SDK nur temporär |
| Bild-Abruf durch den PikPakFeeder | Ist unser Server langsam, wird der Kontakt des Rahmens länger | knappes Zeitlimit im Feeder, Rückfall auf das letzte Bild, ein Rendern je Rahmen und halber Minute |
| Abruf-Schlüssel im Klartext beim Feeder | Wer den Feeder übernimmt, kann das Bild des Rahmens abrufen | Schlüssel öffnet nur dieses eine Bild, neu ausstellen ersetzt ihn sofort |
| Tests schreiben in Live-Daten (eingetreten 01.12., behoben) | Ein Testlauf ohne Isolation legte eine Testkarte als Tageskarte in den echten Kartenverteiler; die Geräte zeigten sie morgens, und der Concierge bekam keinen Auftrag | Testvorrichtungen mit eigenem Home und Attrappen, dazu eine Sperre im Code und in den Host-Werkzeugen unter pytest; als Tageskarte zählt nur die des Concierge, sonst wird vorgerollt und bestellt |
| Prüfung bei jedem Abruf | Ein eifriges Gerät erzeugt Last oder weckt den Concierge zu oft | Auffrischen ohne Modell, höchstens eine Fassung je Minute, Aufträge je Anlass entprellt |
| Abschluss hängt an der Lieferung | Liefert der Concierge abends keinen Abschluss, zeigt der Rahmen die offenen To-dos | Auftrag einmal je Tag, Altlieferungen werden umgewandelt |
| Fenster ohne Schalter | Jede Rolle erreicht mit einem neuen Kartentyp sofort alle interaktiven Geräte | Vertraulichkeit gilt weiter, Rahmen nie, Gerät ganz sperrbar |
| Aufbewahrung nur des Aktuellen | Ein Gerät, das länger offline war, bekommt alte Fenster nicht mehr; eine Auswahl auf einer ersetzten Fassung gilt als veraltet | Die aktuelle Fassung kommt immer nach, Abhaken wirkt auf sie; was der Rahmen zeigt, bleibt; Archiv ist das Tagebuch des Concierge |
| Altes gemeinsames Geräte-Token (Modus „parallel“) | Wer es kennt, sieht alle Karten des Bestandsstroms | Geräte neu koppeln, Bestandsgerät sperren, Kartenweg umstellen |
| Gemeinsame Herkunft aller Seiten | Eine fehlerhafte Seite einer Rolle könnte die Web-Oberfläche bedienen | nur eigene Seiten anmelden; eigene Subdomains später |
| Mikrofon und Push in der WebView des R1 ungeprüft | Diktat oder Push gehen nicht | Rückfall auf Abfrage, Test am Gerät |
| Diktat am R1 hängt an einer undokumentierten Brücke von rabbitOS (Spec 046) | Ein Update von rabbitOS bricht das Diktat; die Sprache erkennt Rabbit in seiner Cloud | Schalter `PDC_R1_STT=aus`, Diagnose bei Zeitüberschreitung im Journal, Rückfall auf Tippen bzw. Playdate |
| Upload der Playdate langsam (Handshake je Anfrage, Spec 047/048) | Aufnahme kommt erst Minuten nach dem Loslassen an | Lese-Timeout 30 s, gehaltene und vorgewärmte Verbindung, Aufnahme in einer Anfrage, Opus statt PCM (Spec 049), Dauer `up_ms` und Netztest im Journal |
| C-Teil des Playdate (Opus, Spec 049) stürzt ab oder ist zu langsam | App hängt oder startet neu, Aufnahme halb | Absturzmarke schaltet Opus bis zur nächsten Version ab, halbe Datei wird gerettet, Rückfall PCM sichtbar; Rechenzeit und Stack in der CI gemessen, auf dem Gerät noch offen |
| `libopus0` fehlt auf dem Host | Opus-Aufnahmen werden nicht transkribiert | `done` antwortet 415, Gerät behält die Aufnahme; `setup-host.sh` installiert das Paket, `/health` zeigt `opus` |
| Große Uploads über Funnel | Grenzen von Tailscale Funnel für große Anfragen sind nicht dokumentiert; ein Upload könnte vor der Frontdoor abbrechen | Test nach dem Einspielen mit einer großen Datei; Grenze per `POCKET_CONCIERGE_FILES_MAX_MB` senken; im Tailnet ist der Weg kürzer |
| Ablage füllt die Platte | Server, SQLite und Journal brauchen Platz | Upload prüft vorab den freien Platz und lässt 1 GB Reserve; `pocket-status` zeigt den freien Platz; aufräumen auf der Seite „Dateien“ |
| Rolle legt Verknüpfung in die Ablage | Ein Symlink könnte auf Dateien außerhalb zeigen | Die Seite zeigt und liefert keine Symlinks, prüft jeden Pfadteil; Rest-Risiko zwischen Prüfung und Öffnen, weil Rollen unter derselben Kennung laufen (H1b würde trennen) |
| Pixel-Editor als Quelle der Tilemap | Ein verschobenes Tile ändert die Nummern im Raster | Tiles bleiben an ihrem Platz, Neues nur in freie Felder; Importwerkzeug prüft |
| Playdate mit älterer Tilemap als der Server | Neue Zeichen erscheinen als leere Zellen | neue Tiles nur in freie Felder, ein verschobenes Tile erhöht die Formatversion |
| Rückfall auf das alte Format | Fehlt einem Gerät das neue Format, zeichnet es mit dem alten Renderer und sieht anders aus | Spalte „Format“ auf der Kartenseite zeigt es; Altformat entfällt erst, wenn kein Gerät es mehr abruft |
| Ausgabe von `claude setup-token` ändert sich (Spec 061) | Link oder Token werden nicht erkannt, „Claude neu anmelden“ scheitert | Muster eng gefasst, Fehlermeldung auf der Seite, Rückfall „Token von Hand eintragen“; Token wird nie geraten |
| Rollen laufen mit dem Token (Spec 061) | Kein Remote Control, solange die eigene Anmeldung der Rollen-Kennung abgelaufen ist | `pocket-status` zeigt je Rolle die Anmeldung; eigene Anmeldung mit `/login` erneuern, dann im Leerlauf neu starten |
| Laufende Sitzung schreibt die alte volle Anmeldung zurück (Spec 062) | Eine Rolle erneuert vor ihrem Neustart ihr Zugangs-Token mit dem alten Refresh-Token und überschreibt die neue Datei; die Anmeldung endet dann doch zum alten Termin | Alle Rollen starten im Leerlauf neu (höchstens etwa 1 Stunde Warten); `pocket-status` zeigt das Ende aus der Datei selbst; Sicherung `.credentials.json.vorher`; im Zweifel ein zweiter Klick |
| Aufbau von `.credentials.json` ändert sich (Spec 062) | Neue Felder werden abgelehnt, die volle Anmeldung scheitert sichtbar | Liste in Broker und `claude_credentials.py` erweitern; `check` prüft die heutige Datei ohne Werte; Rückfall Token (Spec 061) |
| Anmeldung mit einem anderen Konto (Spec 062) | `~/.claude.json` nennt weiter das alte Konto | root warnt im Journal; Anzeige, kein Zugriff; Datei bleibt bewusst unberührt |
| Statuszeile ohne Prozentwerte mit dem Token (Spec 061, Annahme) | Warnstufen 80/95 % der Quota fallen aus | Limit-Meldung und Terminal bleiben als Quellen; nach dem Einspielen prüfen |
| `pocket-run` schreibt `~/.claude.json`, während eine Sitzung sie schreibt (Spec 063) | Eine Änderung der Sitzung geht verloren, oder die Sitzung überschreibt den Vertrauensschlüssel | nur beim ersten Start einer Rolle; Sperre unter den Rollen, Prüfung kurz vor dem Umbenennen, sonst neuer Versuch; verloren gehen höchstens Zähl- und Anzeigedaten; fehlt der Schlüssel wieder, setzt ihn der nächste Start |
