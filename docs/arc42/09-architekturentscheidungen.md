# 9. Architekturentscheidungen

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22.

Hier stehen die siebzehn Entscheidungen, die das System am stärksten prägen, dazu die am 05.12. zurückgenommene ADR 83 und die Oberflächen-Entscheidung ADR 88, jeweils mit Kontext, Entscheidung und Begründung. Alle Entscheidungen seit dem Start, auch ersetzte, stehen mit Datum, einem Satz und ihrem Status im [Anhang B](15-anhang.md#b-alle-architekturentscheidungen). Die Nummern sind dieselben wie in den Specs; eine neue Entscheidung bekommt die nächste freie Nummer.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Container(a, "Fundament", "ADR 12, 14, 20", "Abo, Rollen, Tailscale")
Container(b, "Eingang", "ADR 62", "Queue zuerst")
Container(c, "Karten", "ADR 59, 73, 76, 77, 78", "eine Tageskarte, bei Abruf geprüft")
Container(d, "Zugang", "ADR 45, 70, 41", "GitHub von außen, Eigentümer darf alles, H1")
Container(e, "Geheimnisse und Daten", "ADR 37, 58, 84", "Broker, GitHub als Fähigkeit, Ablage für Dateien")
Container(f, "Betrieb", "ADR 33", "Quota passiv")
Rel_D(a, b, "")
Rel_D(b, c, "")
Rel_D(a, d, "")
Rel_D(d, e, "")
Rel_D(a, f, "")
@enduml
```

Das Bild ordnet die Entscheidungen nach dem Teil des Systems, den sie formen. Das Fundament trägt alles andere.

## Fundament

### ADR 12 – Claude Code mit Abo

*2026-11-28 · gilt*

**Kontext:** Ein Assistent, der rund um die Uhr läuft, braucht ein Modell, dessen Kosten der Nutzer vorher kennt. **Entscheidung:** Der Agent ist Claude Code mit dem Abo des Nutzers, ohne Abrechnung je Token. **Begründung:** Die Kosten sind fest. Dafür gilt die Abo-Quota; ist sie leer, wird bis zum Reset gewartet, statt teuer weiterzuarbeiten (ADR 33). Verworfen wurde ein API-Schlüssel mit Abrechnung je Token.

### ADR 14 – Rollen als getrennte Sitzungen

*2026-11-28 · gilt*

**Kontext:** Bauen, Wissen pflegen und den Alltag ordnen brauchen unterschiedliche Regeln, Werkzeuge und Gedächtnisse. **Entscheidung:** Jede Rolle ist eine eigene Claude-Code-Sitzung mit eigenem Arbeitsverzeichnis und eigener Inbox; unterwegs spricht der Nutzer nur mit dem Concierge (ADR 15). **Begründung:** Saubere Trennung der Kontexte, jede Rolle einzeln ansprechbar und einzeln neu startbar. Ein Rollenwechsel innerhalb einer Sitzung hätte die Kontexte vermischt.

### ADR 20 – Zugang nur über Tailscale

*2026-11-28 · gilt*

**Kontext:** Der Server soll von allen Geräten des Nutzers erreichbar sein, ohne dass er Ports öffnet oder IP-Adressen pflegt. **Entscheidung:** Kein offener Port, kein SSH von außen; hinein nur über Tailscale, aus dem Tailnet oder über Funnel. **Begründung:** Tailscale liefert die Identität des Absenders gleich mit und löscht gefälschte Angaben von außen. Für den Notfall bleibt die Konsole des Hosters.

## Eingang

### ADR 62 – Eingangs-Queue als eigener Dienst mit Einordnung

*2026-11-30 · gilt; live seit 01.12., alle Geräteeingaben laufen darüber · präzisiert ADR 10*

**Kontext:** Eingaben sollen sofort sicher abgelegt sein, unabhängig von der Quota, und der Nutzer will sehen, wo sie liegen. **Entscheidung:** Ein eigener Dienst legt jede Eingabe ab, quittiert sofort am Herkunftsgerät, lässt ein kleines Modell ohne Werkzeuge Thema und Priorität vorschlagen und gibt dem Concierge Themen-Batches, nur wenn Quota da ist. Im selben Dienst liegt der Ausgang für Meldungen der Rollen. **Begründung:** Ablegen ist das oberste Qualitätsziel und darf an keinem Modell hängen. Die Einordnung ist eine Hilfe mit Regel-Rückfall, kein Pflichtschritt. Eine eigene Datenbank in einem eigenen Dienst war einfacher als eine fremde Nachrichtenqueue.

## Karten

### ADR 59 – Kartenverteiler als eigener Dienst

*2026-11-30 · gilt; läuft parallel zum alten Kartenweg, bis der Nutzer umstellt*

**Kontext:** Jedes Gerät mit dem gemeinsamen Token sah jede Karte, und Auswahl, Rendern und Abgleich lagen verstreut. **Entscheidung:** Ein eigener Dienst zwischen Rollen und Geräten nimmt Karten an, prüft sie, wählt je Gerät aus, rendert je Profil, stellt zu und gleicht beim Abhaken ab. Geräte bekommen eigene, sperrbare Schlüssel. **Begründung:** Eine Stelle entscheidet, wer was sieht. Der Dienst lässt sich einzeln härten, und Geräte bleiben dumm.

### ADR 73 – Karte bei Abruf prüfen, der Bilderrahmen holt sein Bild selbst

*2026-12-01 · gilt; der Bild-Abruf wirkt nach Umstellung durch den Nutzer · Entscheidung des Nutzers*

**Kontext:** Zwischen zwei Lieferungen veraltete die Tageskarte, und der Bilderrahmen bekam sein Bild nach einem Zeitplan, unabhängig davon, wann er aufwacht. Der Nutzer hat entschieden: Der Concierge wird nie von selbst oder nach Uhrzeit tätig. **Entscheidung:** Bei jeder Meldung eines Geräts prüft der Kartenverteiler die Tageskarte, frischt sie ohne Modell auf und bestellt Fehlendes genau einmal je Anlass beim Concierge. Der Bilderrahmen holt sein Bild beim Aufwachen über den PikPakFeeder ab, mit einem Schlüssel, der nur dieses Bild öffnet. **Begründung:** Die Karte stimmt, wenn jemand hinschaut, und der Leerlauf kostet nichts. Ein Timer für den Concierge (Spec 038) wurde verworfen.

### ADR 79 – Der Kartenverteiler hortet nichts

*2026-12-02 · gilt, ersetzt ADR 76 · Entscheidung des Nutzers*

**Kontext:** Nach ADR 76 hielt der Kartenverteiler jede Fassung sieben Tage. Eine oft erneuerte Karte wie die Quota-Karte sammelte so 71 Fassungen, obwohl jedes Gerät nur die letzte zeigt. **Entscheidung:** Je Karte bleibt nur die aktuelle Fassung; ältere fallen schon beim Anlegen der neuen weg, außer ein Bilderrahmen zeigt sie gerade. Von der Tageskarte bleibt nur die letzte, sie ist zugleich die Vorlage für das Vorrollen. Fenster gehen, sobald sie zugestellt und beantwortet sind, spätestens nach einem Tag. Je Gerät und Karte bleibt nur die letzte Zustellung. Ein Lauf alle 15 Minuten holt nach, was beim Anlegen geschützt war. **Begründung:** Geräte brauchen nur das Aktuelle, und der Verteiler ist kein Archiv; das ist allein das Tagebuch des Concierge. Antworten auf eine schon ersetzte Fassung bleiben möglich: Abhaken wirkt auf die aktuelle, eine Auswahl gilt als veraltet, weil die Frage so nicht mehr steht.

### ADR 76 – Karteninhalte sieben Tage, keine Bilder

*2026-12-01 · ersetzt durch ADR 79 · Entscheidung des Nutzers*

**Kontext:** Der Kartenverteiler hob jede Fassung und jedes Bild des Rahmens einen Monat auf. **Entscheidung:** Keine Bilder in der Datenbank, nur das zuletzt gelieferte je Gerät im Speicher; Karteninhalte und Zustellungen sieben Tage; was ein Gerät gerade zeigt, bleibt. **Begründung:** Bilder lassen sich jederzeit neu rendern, und nach einer Woche braucht niemand die Inhalte mehr. Das Archiv der Tageskarten führt der Concierge.

### ADR 77 – Nur noch die Tageskarte, Abschluss als Phase „abend“

*2026-12-01 · gilt · Entscheidung des Nutzers*

**Kontext:** Abends gab es eine zweite Übersicht, die Abendkarte. Sie brauchte überall eigene Regeln und zeigte weder den nächsten Termin noch „Gerade dran“. **Entscheidung:** Es gibt nur die Tageskarte „heute“. In der Phase „abend“ und mit geliefertem Abschluss zeigen alle Geräte statt der offenen To-dos Erledigtes und Verschobenes. Ab dem Abend bestellt der Kartenverteiler den Abschluss einmal je Tag. **Begründung:** Eine Karte statt zwei macht Matrix, Zeitplan und Aufträge einfacher, und der Abend behält, was dann noch zählt. Die Ansicht schaltet erst bei geliefertem Abschluss um, damit die To-dos nicht vorher verschwinden.

### ADR 78 – Die Tilemap ist das einzige Medium

*2026-12-01 · gebaut am 02.12. für Server, Bilderrahmen und Playdate, Web und R1 folgen ([Spec 042](../../specs/README.md)) · Entscheidung des Nutzers · ersetzt ADR 34 und die eigenen Renderer aus ADR 36 und 54*

**Kontext:** Drei Renderer zeichneten dieselbe Karte – im Browser, im Server für den Rahmen und auf dem Playdate mit Systemschrift – und liefen auseinander; der Playdate zeigte die Tageskarte nie im Layout. **Entscheidung:** Der Server rendert jede Karte je Geräteprofil zu einem Raster aus Tile-Nummern; Geräte setzen nur Tiles, und das Bild des Rahmens entsteht aus demselben Raster in vier Farben. Eine Zelle ist ein halbes Tile des gemeinsam im Pixel-Editor HansDither gepflegten Projekts, also genau ein Schriftzeichen; ihre Nummer folgt allein aus ihrer Stelle dort. Jedes Profil hat feste Rastermaße und eine Farbvariante. Invertiert wird über ein Stilbit, nicht über eigene Tiles. Fokusziele tragen ihre fertige Interaktion und ihre Vormerkung; ein Aktionsmenü gibt es nicht mehr, A hakt direkt ab. Eine Weiche je Anfrage liefert Raster nur an Geräte, die danach fragen; alle anderen bekommen das bisherige Format, und ein neues Gerät fällt an einem alten Server selbst zurück. **Begründung:** Ein Renderer statt drei, keine Schrift an der Tilemap vorbei, und die Übertragung wird so einfach, dass auch der Playdate die Tageskarte im richtigen Layout zeigt. Das halbe Tile als Zelle macht Schrift ohne Umrechnung setzbar und braucht keine zweite Nummerierung. Die Weiche erlaubt den Umstieg ohne Ausfall und ohne Schalter; das alte Format fällt erst weg, wenn kein Gerät es mehr nutzt und der Nutzer zustimmt. Verworfen wurden Zellen zu 16 × 16 (halb so viel Text je Zeile), ein Fokus auf dem Server (Rundweg je Kurbelrast, offline tot) und ein Bild auch für den R1 (größer, Fokus nur per Rundweg).

## Zugang

### ADR 45 – Tailnet ohne Web-Anmeldung, von außen nur GitHub

*2026-11-30 · gilt*

**Kontext:** Ein zweiter Login im Tailnet brachte wenig, und ein Passwort wäre ein eigenes Geheimnis mit Pflege gewesen. **Entscheidung:** Im Tailnet reicht die Tailscale-Identität von der Erlaubnisliste. Von außen gibt es nur die Anmeldung mit GitHub, mit Prüfung der Konto-ID und der Zwei-Faktor-Anmeldung; ohne gültige GitHub-Werte bleibt der öffentliche Eingang zu. Ein Passwort und Passkeys gibt es nicht (ADR 49, 50). **Begründung:** Kein Geheimnis auf dem Server, ein Faktor, den der Nutzer ohnehin pflegt.

### ADR 70 – Kein Step-up; der Eigentümer darf von außen alles

*2026-12-01 · gilt · Entscheidung des Nutzers · ADR 75 überträgt dasselbe auf den Kartenverteiler*

**Kontext:** Von außen verlangte der Broker für jede Änderung eine zweite Runde über GitHub. GitHub fragt bei einer schon erlaubten App aber nicht noch einmal nach dem Passwort; die Runde bewies wenig und kostete unterwegs Zeit. **Entscheidung:** Wer als Eigentümer angemeldet ist, darf im Broker und im Kartenverteiler von außen alles, ohne Unterschied zum Tailnet. Wer handelt, bestimmt der Broker aus seiner eigenen Kontenliste, nie aus Angaben der Anfrage. Mit H1 bleibt es von außen beim Ansehen bzw. Mindern. **Begründung:** Der Nutzer will unterwegs freigeben und Geräte koppeln. Das Restrisiko – eine gestohlene GitHub-Sitzung – ist benannt und mit Hardware-Schlüssel und H1 begrenzbar.

### ADR 41 – Härtung H1

*2026-11-30 · gebaut, standardmäßig aus · Vorbedingung ADR 48 nicht gebaut*

**Kontext:** Ohne Härtung hat jede Rolle allgemeines root-Recht; dann schützt kein Broker Geheimnisse wirklich vor ihr. **Entscheidung:** Mit H1 verlieren die Rollen das allgemeine root-Recht, der Mensch bekommt eine eigene Admin-Kennung, und root-Arbeit läuft nur noch als freigegebene Aktion aus einem Katalog, gebunden an eine Prüfsumme. Einschaltbar erst, wenn die Tailnet-Zone lokal nicht mehr nachgeahmt werden kann (ADR 48). **Begründung:** Erst damit trägt die Grenze um den Broker auch gegen eine verführte Rolle. Ein Rückweg bleibt, und nichts schaltet sich automatisch ein.

## Geheimnisse

### ADR 37 – Rechte-Broker vor OpenBao

*2026-11-30 · gilt · präzisiert ADR 9*

**Kontext:** Rollen brauchen Dienste mit Zugangsdaten, sollen die Werte aber nie sehen. **Entscheidung:** Ein eigener Dienst unter eigener Kennung steht vor dem Tresor OpenBao, der nur über einen lokalen Socket erreichbar ist und nach jedem Neustart versiegelt. Rollen bitten den Broker, Anfragen stellvertretend auszuführen; Freigaben und Protokoll liegen beim Broker. **Begründung:** Die einzige Variante, die mit H1 auch gegen eine kompromittierte Rolle schützt. OpenBao bringt Siegel, Audit und Richtlinien mit, statt eigene Kryptografie zu bauen. Verworfen wurden ein Modul in pocket-server, einfache verschlüsselte Dateien und ein externer Secret Manager.

### ADR 58 – GitHub nur über den Broker

*2026-11-30 · gebaut, wirkt nach Umstellung durch den Nutzer*

**Kontext:** Das GitHub-Token lag im gemeinsamen Home, war für jede Rolle und jede eingeschleuste Anweisung lesbar und galt für alles, was es darf. **Entscheidung:** Fähigkeit statt Geheimnis: Das Token liegt nur im Tresor. Die gewohnten Werkzeuge der Rollen enden im Broker, der jeden Aufruf einer Regel je Repo zuordnet und Unumkehrbares nur nach einer einmaligen, gebundenen Freigabe durchlässt. **Begründung:** Rollen arbeiten weiter wie gewohnt, aber nichts Unumkehrbares geschieht ohne den Nutzer, und es gibt nichts mehr zu stehlen.

### ADR 83 – Google Drive auf Abruf statt eingehängt

*2026-12-05 · zurückgenommen am selben Tag, ersetzt durch ADR 84 (Spec 057 zurückgebaut)*

**Kontext:** Rollen sollten große Dateien aus einem Drive-Ordner verarbeiten, die weder die Google-Anbindung in Claude (bis etwa 10 MB) noch der Broker (5 MB je Antwort) durchreichen. **Entscheidung damals:** kein Mount, sondern ein eigener Dienst unter eigener Kennung, der einzelne Dateien mit rclone nur auf Abruf holt. **Warum zurückgenommen:** Für einen dauerhaften Zugang braucht Google eine eigene OAuth-App „In Produktion“ mit Datenschutzerklärung; im Modus „Testen“ verfällt der Zugang nach sieben Tagen. Das war dem Nutzer für den Nutzen zu aufwendig. Große Dateien kommen jetzt über die Ablage auf den Server (ADR 84); Drive bleibt nur über die Anbindung der Sitzung des Concierge erreichbar, bis etwa 10 MB. Der Code ist entfernt, `setup-host.sh` räumt Reste auf schon aktualisierten Servern ab.

### ADR 84 – Ablage im Dateisystem statt Broker oder Drive

*2026-12-05 · gebaut (Spec 058), ersetzt ADR 83*

**Kontext:** Der Nutzer will große Dateien, etwa PDFs bis 200 MB, vom Rechner oder Handy auf den Server bringen und Ergebnisse der Rollen herunterladen. Der Broker reicht höchstens 5 MB je Antwort durch und ist für Geheimnisse gebaut, nicht für Daten; Google Drive ist ein fremder Speicher mit eigenem Zugang. **Entscheidung:** Ein festes Verzeichnis auf dem Server, das alle Rollen und die Web-Oberfläche teilen. Hochgeladen wird über eine Seite der Web-Oberfläche, nur für den Eigentümer, als ungepufferter Strom in eine versteckte Datei, die erst am Ende und nur unter einem freien Namen erscheint. Der Concierge bekommt einen Hinweis in seine Inbox. **Begründung:** Rollen brauchen kein neues Werkzeug, Anmeldung und Rechte gibt es schon, und es gibt keinen weiteren Zugang, der verloren gehen kann. Feste Unterordner für Eingang und Ergebnisse geben stabile Pfade, an die später weitere Geräte oder ein selbst betriebener Abgleichdienst andocken können, ohne dass sich an der Ablage etwas ändert. Der Preis: Die Ablage teilt sich die Platte mit dem Server; deshalb prüft der Upload den freien Platz und lässt eine Reserve.

### ADR 85 – MCP-Gateway im Broker mit stdio-Brücke

*2026-12-13 · gebaut (Spec 059)*

**Kontext:** Rollen sollen Daten aus Diensten Dritter lesen, die einen MCP-Server mit OAuth anbieten. Bisher hing so etwas an den Konnektoren eines Chat-Kontos; die müssen bei jedem Wechsel des Kontos neu verbunden werden und liegen außerhalb des Servers. Direkt in die Rollen eingebunden, läge das Token in deren Konfiguration. **Entscheidung:** Der Rechte-Broker verbindet den Dienst selbst (Discovery, dynamische Registrierung, PKCE, Rückruf über die Broker-Seite) und reicht MCP-Nachrichten weiter. Rollen sprechen ihn über eine stdio-Brücke `pocket-mcp <dienst>` an, die über den Rollen-Socket geht; `.mcp.json` enthält kein Geheimnis. Freigaben nennen erlaubte Werkzeuge, `login`/`logout`, Ressourcen und Prompts sind gesperrt. **Begründung:** Tresor, Rollenerkennung, Freigaben mit Dauer, Protokoll und Seite gibt es im Broker schon; ein eigener Dienst wäre ein zweiter Ort für Tokens. Am Unix-Socket ist die Rolle sicher erkennbar, bei TCP auf localhost nicht. stdio kann jeder MCP-Client. **Verworfen:** eigener Gateway-Dienst; HTTP-Endpunkt auf localhost für die Rollen; Kommandozeilenwerkzeug des Anbieters unter eigener Kennung (Token läge in einer Datei); Anmeldung über localhost als Normalweg (bleibt Notlösung). **Preis:** Jede Nachricht ist eine eigene Anfrage, Fortschrittsmeldungen des Dienstes gehen verloren; neue Freigaben wirken erst nach einem Neustart der Rolle, den root im Leerlauf auslöst.

### ADR 86 – Claude-Anmeldung im Broker, Start aus einer Kopie

*2026-12-14 · gebaut (Spec 061), überholt Spec 005 FR-004*

**Kontext:** Alle Rollen teilen die Anmeldung der Rollen-Kennung in `~/.claude/.credentials.json`. Sie endet nach einigen Wochen und lässt sich nur im Terminal mit `/login` erneuern. `claude setup-token` erzeugt ein Token für ein Jahr, das Claude Code über `CLAUDE_CODE_OAUTH_TOKEN` liest und das laut Doku vor der eigenen Anmeldung gilt. Spec 005 hatte dem Broker die Claude-Anmeldung verboten, ohne Begründung. **Entscheidung:** Der Broker verwaltet das Token (Tresor, Ablauf, Erinnerung, Seite) und kann es selbst holen, indem er das offizielle `claude setup-token` im Pseudo-Terminal startet. Nach jedem Eintragen schreibt root über den Spool eine Kopie (`EnvironmentFile=-`, root 0600, genau eine Variable), aus der Rollen und Eingangs-Queue starten. `pocket-run` behält die eigene Anmeldung samt Remote Control, solange sie länger als vier Tage gilt, und nimmt sonst das Token ohne Remote Control. Neu gestartet wird nur im Leerlauf. **Begründung:** Der Tresor ist nach jedem Reboot versiegelt; hinge der Start daran, liefe keine Rolle, bis jemand entsperrt. Die Kopie enthält nur, was die Rollen-Kennung über `.credentials.json` ohnehin hat. Den Inhalt baut root selbst, damit über den Spool keine andere Variable (etwa `ANTHROPIC_API_KEY`, die das Abo verdrängen würde) hineinkommt. Das Programm des Herstellers zu steuern ist robuster und zulässig, einen eigenen OAuth-Client für Claude Code nachzubauen nicht. **Verworfen:** Broker als Laufzeitquelle (versiegelt nach Reboot); `pocket-privd` für die Kopie (nur mit H1, Freigabe je Aktion); Token immer vorn (Remote Control fiele sofort weg); eigener OAuth-Ablauf statt `setup-token`. **Preis:** Die Ausgabe von `setup-token` ist nicht dokumentiert; ändert sie sich, scheitert die Anmeldung sichtbar und es bleibt das Einfügen von Hand. Läuft eine Rolle mit dem Token, fehlt ihr Remote Control, bis die eigene Anmeldung erneuert ist. Der Broker sieht `/home` nur als leeres tmpfs mit dem Ordner der Claude-Versionen.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
title Warum die Rollen nicht aus dem Tresor starten
Person(n, "Eigentümer", "Seite /broker/")
Container(b, "Rechte-Broker", "", "verwaltet, erinnert")
ContainerDb(t, "Tresor", "OpenBao", "nach Reboot versiegelt")
Container(s, "Spool", "root", "baut genau eine Zeile")
ContainerDb(k, "Kopie", "EnvironmentFile", "root 0600")
Container(r, "Rollen", "Claude Code", "starten immer")
Rel_D(n, b, "Claude neu anmelden")
Rel_R(b, t, "Token")
Rel_D(b, s, "Spool-Marke")
Rel_D(s, k, "schreibt")
Rel_D(k, r, "systemd liest beim Start")
@enduml
```

Das Bild zeigt den Grund für den Umweg: Der Tresor ist die Quelle der Wahrheit, die Kopie der Weg zum Start. Ist der Tresor versiegelt, fehlt nur das Erneuern, nicht der Start.

### ADR 87 – Volle Claude-Anmeldung über die Seite, root schreibt nur `.credentials.json`

*2026-12-21 · gebaut (Spec 062), ergänzt ADR 86*

**Kontext:** Das Token aus ADR 86 kann kein Remote Control. Die volle Anmeldung (`/login`, `claude auth login`) kann es, hat aber ein hartes Ende: Das Refresh-Token gilt etwa 30 Tage (`refreshTokenExpiresAt`), danach braucht es eine neue Anmeldung im Browser, bisher nur im Terminal. Die Anmeldung liegt in `~/.claude/.credentials.json`; das Zugangs-Token darin erneuert Claude Code alle paar Stunden selbst. **Entscheidung:** Der Knopf startet `claude auth login` im Rahmen von ADR 86. Der Broker liest danach die neue Datei aus seinem temporären Home, prüft sie und legt sie als Spool-Marke ab. root prüft unabhängig (nur bekannte Schlüssel und Felder, Typen, Ende in der Zukunft, Größe), legt die Rechte auf die Rollen-Kennung ab und ersetzt genau diese Datei atomar, mit einer Sicherung daneben; dann starten alle Rollen im Leerlauf neu. Der Broker behält nur Ende und Abo-Art. **Begründung:** Eine Kopie im Tresor wäre nach der ersten Erneuerung veraltet; zurückgespielt würde sie eine gültige Anmeldung durch eine ältere ersetzen. Die Datei im Home bleibt deshalb die einzige Quelle. Der Broker darf das Home nicht beschreiben (`ProtectHome=tmpfs`), und root soll dort so wenig wie möglich tun: eine Datei, aus einer geprüften und neu aufgebauten Struktur, ohne Rechte von root beim Schreiben, damit kein Symlink im Home root auf eine fremde Datei lenkt. `~/.claude.json` bleibt, weil laufende Sitzungen sie ständig schreiben und sie nur Anzeigedaten desselben Kontos enthält. Alle Rollen starten neu, weil eine laufende Sitzung das alte Refresh-Token im Speicher hält. **Verworfen:** Anmeldung im Tresor speichern und beim Start ausliefern; Broker schreibt selbst ins Home; `~/.claude.json` mit übernehmen; nur Rollen mit Token neu starten. **Preis:** Bis zum Neustart kann eine Sitzung die alte Anmeldung zurückschreiben; `pocket-status` zeigt deshalb das Ende aus der Datei selbst. Ändert Claude Code den Aufbau der Datei, scheitert die Anmeldung sichtbar, bis die Liste erweitert ist.

### ADR 88 – Broker-Seite nach Ant-Design-Mustern mit eigenem CSS, ohne Bibliothek

*2026-12-22 · gebaut (Spec 071)*

**Kontext:** Die Seite `/broker/` ist eine lange Seite ohne Navigation geworden; der Nutzer wünscht Übersicht, Menü und ein aufgeräumtes Aussehen wie Ant Design, auch auf dem Telefon. Ant Design selbst (antd) setzt React und eine Build-Kette voraus und erzeugt Stile zur Laufzeit (CSS-in-JS).

**Entscheidung:** Keine Bibliothek und keine Build-Kette. Übernommen werden nur die Muster (Farbe, Radius, 8-Pixel-Raster, Systemschrift, Menü links, Karte, Tabelle, Tag, Schalter, Formular) in eigenem CSS; Ansichten über Hash-Adressen mit einem kleinen Router in reinem JavaScript. Die Content-Security-Policy bleibt unverändert (`default-src 'self'`, keine Inline-Skripte oder -Stile), nichts kommt von fremden Servern.

**Begründung:** Die Seite bedient den Tresor. Jede fremde Abhängigkeit wäre Lieferkette an der empfindlichsten Stelle, CSS-in-JS hätte eine gelockerte CSP verlangt, und eine Build-Kette passt nicht zu „ohne Build, ohne Bibliotheken“ der übrigen Web-Oberflächen. Hash-Adressen brauchen keine neuen Routen am Server oder an der Frontdoor.

## Betrieb

### ADR 33 – Quota passiv aus drei Quellen

*2026-11-29 · gilt*

**Kontext:** Es gibt keine dokumentierte Verbrauchs-Schnittstelle; pauschales Warten verschenkt Quota oder erzeugt Fehlversuche. **Entscheidung:** Pause und Reset kommen aus der Limit-Meldung im Gesprächsverlauf, mit der Terminal-Meldung als Rückfall; echte Prozente aus der Statuszeile von Claude Code. Token-Zahlen gelten nur als gekennzeichnete Schätzung. **Begründung:** Genau, wo es geht, mit Rückfall, wo nichts dokumentiert ist. Die Statuszeile kostet keine Token, und niemand muss in laufende Sitzungen tippen.
