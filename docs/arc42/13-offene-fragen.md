# 13. Offene Fragen

> Teil der [Architektur nach arc42](README.md). Stand: 2026-12-22. Geschlossene Fragen stehen am Ende mit Datum und Antwort.

## Entscheidungen, die nur der Nutzer treffen kann

Das meiste davon ist gebaut und wartet nur auf einen Schalter. Jeder Schalter hat eine Probe und einen Rückweg ([Kapitel 8](08-querschnittliche-konzepte.md#umschalten-mit-probe-und-rückweg)).

- **Wann umschalten?** GitHub über den Broker; der Bild-Abruf durch den Bilderrahmen, sobald im PikPakFeeder „Quelle testen“ grün ist; alle Geräte über den Kartenverteiler nach dem Neukoppeln; der gemeinsame Eingang auf dem Standardport.
- **Geräte von außen einschalten?** Rabbit R1 und Playdate erreichen den Server nur über den öffentlichen Eingang. Dafür müssen beide Schalter für Geräte von außen an sein; sie öffnen dann auch Kopplung und Bild-Abruf.
- **Wann das alte Kartenformat abschalten?** Erst wenn auf der Seite des Kartenverteilers kein Gerät mehr das alte Format zeigt; dann fallen auch die alten Renderer in Browser und Playdate weg.
- **Tilemap in HansDither hochladen:** Bis der Nutzer die neue Fassung des Projekts hochlädt, ist der Stand im Repo neuer als der im Editor.

## Zugang und Rechte

- **Tailnet-Tür umschalten:** gebaut (Spec 065), der Schalter `POCKET_CONCIERGE_TAILNET_SOCKET` wartet auf den Nutzer. Ob Funnel auf einen Unix-Socket in der installierten Version trägt, zeigt die Prüfliste beim Umschalten. Davon hängt H1 ab.
- **Eigene Kennungen für pocket-server, Kartenverteiler und Eingangs-Queue?** Damit wären Sitzungen, Kontenliste und vertrauliche Karten nicht mehr für Rollen lesbar.
- **Härtung H1 im Detail:** weitere Aktionen im Katalog; ein Passwort für die Admin-Kennung als Standard?
- **Seitenrechte für mehrere Menschen im Tailnet?** Heute darf jede Tailnet-Identität auf der Erlaubnisliste alles.
- **Gäste und Architektur-Seite:** Konten mit „alle Seiten“ sehen auch private Repos. Reicht die Seitenauswahl, oder braucht es „alle außer …“?
- **Zwei-Faktor-Feld bei GitHub:** Ob es im Betrieb zuverlässig geliefert wird, zeigt erst die Probe-Anmeldung auf dem Server.
- **Zweite Bestätigung von außen:** Für Broker und Kartenverteiler entfallen. Böte GitHub für OAuth Apps künftig ein erzwungenes erneutes Anmelden, wäre das eine bessere Grundlage. Gewünscht ist vielleicht ein eigener Schalter, der die Kartenseite von außen auch ohne H1 auf „nur mindern“ stellt.
- **Eigene Subdomains je Seite** statt Unterpfaden, damit Seiten getrennte Herkünfte haben?

## Broker und GitHub

- **Tresor:** Mehrere Schlüsselanteile oder automatisches Entsperren nur auf Wunsch; wie sichert man ihn im laufenden Betrieb?
- **Updates nach der GitHub-Umstellung:** Wie bekommt der Update-Befehl Lesezugriff auf private Instanz-Repos, wenn das Token nur noch im Broker liegt?
- **GitHub-Regeln:** Ab wann lohnt „frei nach grüner CI“ für den Hauptzweig, ab wann eine GitHub App als Token-Quelle?
- **Architektur-Seite:** Woher kommen „läuft“ und „Freigabe nötig“ aus GitHub?
- **MCP-Dienste (Spec 059):** Brauchen spätere Dienste Ressourcen, Prompts oder Fortschrittsmeldungen über das Gateway? Kommen Kalender und Mail später über eine eigene OAuth-App, oder bleiben sie bei den Konnektoren des Chat-Kontos?

## Karten und Geräte

- **Tilemap, offen in Spec 042:** Unterstreichen und Durchstreichen gibt es in der ersten Fassung nicht; ob sie als eigene Schriftblöcke kommen, entscheidet eine spätere Tilemap-Version.
- **Bilderrahmen:** Wie oft ruft der Rahmen tatsächlich ab, und reicht das Zeitlimit im Feeder am echten Gerät? Wann wird der alte Upload-Weg zurückgebaut?
- **Playdate und R1 auf echter Hardware:** Netzwerk, Mikrofon, Kurbel und Rad verhalten sich im Simulator anders. Erst der Test in der Hand zeigt, ob es sich gut anfühlt, und beim Playdate auch, ob er die Tilemap flüssig setzt.
- **Bilderrahmen im Raster:** Ist das eingerastete Layout am echten Rahmen gut lesbar, oder braucht die Tilemap Feinschliff?
- **Antwortzeit:** Reicht der Weg über Watcher und Inbox, oder braucht der Concierge für Geräte-Eingaben einen schnelleren Weckweg?
- **Weitere Geräte:** Eine Brille (Even Realities G1 über MentraOS) war früh als Gerät vorgesehen, ist aber nicht gebaut. Welches weitere Gerät kommt als Nächstes?
- **Eingangs-Queue:** Ziehen die Inboxen der Rollen später in die Queue? Soll die Einordnung Termine erkennen und Erinnerungen vorschlagen?

## Ablage für Dateien

- **Grenzen von Funnel:** Ob große Uploads über den öffentlichen Eingang ohne Abbruch durchgehen, zeigt erst der Test auf dem Server.
- **Weitere Geräte und Abgleich:** Welches Gerät oder welcher selbst betriebene Abgleichdienst dockt zuerst an die Ablage an, und braucht es dafür Umbenennen, Verschieben oder eine Kennung je Gerät?
- **Aufräumen:** Soll die Ablage alte Dateien selbst löschen (etwa nach 90 Tagen), oder bleibt das beim Nutzer?

## Betrieb und Quota

- **Verbrauchsquelle:** Bleibt die Limit-Meldung im Gesprächsverlauf stabil, kommt eine dokumentierte Schnittstelle?
- **Container:** Die Vision sah Container vor. Heute trennen Kennungen und Sockets. Braucht es Container noch?

## Geschlossen

| Frage | Geschlossen am | Antwort |
| --- | --- | --- |
| Eine oder zwei Übersichtskarten am Tag? | 2026-12-01 | nur die Tageskarte, Abschluss als Phase „abend“ (ADR 77) |
| Wie bekommen Geräte ihre Darstellung? | 2026-12-01 | als Raster aus Tile-Nummern, ein Renderer im Server (ADR 78, gebaut für Server, Rahmen und Playdate) |
| Aktionsmenü auf Playdate und R1? | 2026-12-01 | entfällt mit der Tilemap, A hakt direkt ab (ADR 78) |
| Wie wird die Tailnet-Zone nicht fälschbar? | 2026-12-22 | `tailscale serve` auf einen Unix-Socket der Frontdoor (Tailscale setzt dort dieselben Angaben, den Host in `X-Forwarded-Host`); interne Dienste nehmen nur die Frontdoor an, geprüft am Socket statt mit einem gemeinsamen Geheimnis (Spec 065) |
| Bilderrahmen: Upload nach Zeitplan oder Abruf beim Aufwachen? | 2026-12-01 | Abruf beim Aufwachen über den PikPakFeeder (ADR 73) |
| Darf der Concierge zeitgesteuert geweckt werden? | 2026-12-01 | nein, Auslöser ist immer ein Gerät oder der Nutzer (ADR 73, Spec 038 verworfen) |
| Zweite Bestätigung für Änderungen von außen? | 2026-12-01 | nein, der Eigentümer darf von außen alles; mit H1 nur ansehen bzw. mindern (ADR 70, 75) |
| Wie lange Karten und Bilder aufbewahren? | 2026-12-02 | nur das Aktuelle: je Karte die aktuelle Fassung, die letzte Tageskarte, Fenster bis zur Antwort (höchstens 24 h), Bilder gar nicht (ADR 79, ersetzt ADR 76 vom 01.12.) |
| Queue-Technik? | 2026-11-30 | eigene Datenbank in eigenem Dienst (ADR 62) |
| Passkeys? | 2026-11-30 | nein (ADR 49) |
| Bilderrahmen in Farbe? | 2026-11-30 | vier Farben, Themes Rot und Gelb (ADR 54) |
| Quittung an alle Geräte? | 2026-11-30 | nur am Herkunftsgerät (ADR 63) |
| Geräte ohne Tailscale? | 2026-12-01 | eigene Geräteschlüssel, Kopplung per Gerätecode, von außen hinter zwei Schaltern (ADR 66, 72) |
