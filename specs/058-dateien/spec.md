# Feature Specification: Dateien in der Web-UI (Hochladen, Ablage, Herunterladen)

> **Status:** gebaut · Stand 2026-12-05  
> Wirkt nach `sudo pocket-update` (Standard an, `POCKET_CONCIERGE_FILES=0` schaltet ab). Anleitung: `docs/anleitung-dateien.md`.

**Feature Branch**: `058-dateien`

**Created**: 2026-12-05

**Input**: Entscheidung des Nutzers (über die Bau-Rolle, 05.12.): Große Dateien (PDFs bis etwa 200 MB) sollen vom Rechner oder Handy auf den Server kommen, und Ergebnisse der Rollen (z. B. Markdown) sollen sich dort herunterladen lassen. Eine Seite in der Web-UI des Concierge, nur für den Eigentümer, auch von außen erreichbar wie `/concierge/`. Ergänzung des Nutzers am selben Abend: Spec 057 (Google Drive über rclone) wird im selben PR zurückgebaut, und die Ablage soll so angelegt sein, dass später ein E-Ink-Tablet über einen selbst betriebenen Abgleichdienst andocken kann (nicht Teil dieser Spec).

## Überblick

Neue Seite `/concierge/dateien/` in pocket-server. Sie zeigt den Inhalt eines festen Ablageverzeichnisses auf dem Server (Standard `/srv/pocket-concierge/dateien`), nimmt Dateien per Drag&Drop oder Dateiauswahl entgegen (mehrere, mit Fortschrittsbalken), bietet jede Datei zum Herunterladen an und löscht nach Rückfrage. Einfache Unterordner lassen sich anlegen und öffnen. Alle Rollen lesen und schreiben dasselbe Verzeichnis (Umgebungsvariable `POCKET_FILES_DIR`), legen dort also auch Ergebnisse für den Nutzer ab. Nach einem Upload bekommt der Concierge einen kurzen Hinweis in seine Inbox: Dateiname, Größe, Pfad. Künftige Geräte und Dienste können dieselbe Ablage nutzen, ohne dass sich an ihr etwas ändert.

Der Upload läuft als roher Strom (`PUT`, Körper = Datei, kein Multipart): nginx puffert nicht (`proxy_request_buffering off`), pocket-server schreibt in Stücken in eine versteckte temporäre Datei im Zielordner und legt sie erst nach vollständigem Empfang per Hardlink unter dem endgültigen Namen ab. Kein Byte der Datei liegt als Ganzes im Speicher.

## User Scenarios & Testing

### US1 – PDF vom Handy hochladen (P1)

Der Nutzer öffnet unterwegs `/concierge/dateien/`, tippt auf „Dateien wählen“, wählt drei PDFs. Jede Datei bekommt einen Balken mit Prozent; nach dem letzten steht „3 Dateien abgelegt“. Der Concierge findet einen Hinweis mit den drei Namen, Größen und Pfaden in seiner Inbox.

**Akzeptanz:**
1. Datei bis zur Grenze (Standard 200 MB) kommt vollständig an, Prüfsumme gleich.
2. Größer als die Grenze: Abbruch mit 413, keine Reste im Ordner.
3. Gibt es den Namen schon, heißt die neue Datei `name (2).pdf`; nichts wird überschrieben.
4. Bricht die Verbindung ab, bleibt keine halbe Datei sichtbar.

### US2 – Ergebnis einer Rolle herunterladen (P1)

Eine Rolle legt `zusammenfassung.md` nach `$POCKET_FILES_DIR/` ab. Der Nutzer sieht sie oben in der Liste (neueste zuerst) und lädt sie herunter (`Content-Disposition: attachment`). Abgebrochene Downloads großer Dateien lassen sich fortsetzen (`Range`).

### US3 – Aufräumen (P2)

Der Nutzer löscht eine Datei; die Seite fragt vorher nach. Leere Ordner lassen sich ebenfalls löschen, volle nicht.

### US4 – Ordner (P3)

Der Nutzer legt „Scans“ an, wechselt hinein und lädt dorthin hoch. Eine Brotkrumenleiste führt zurück.

### Randfälle

- Ohne Anmeldung: Seite leitet zur Anmeldung, API antwortet 401.
- Angemeldet, aber nicht Eigentümer (weiteres GitHub-Konto mit Recht auf `concierge`): 403.
- Verändernde Anfrage ohne CSRF-Token oder von fremder Herkunft: 403.
- Pfade mit `..`, absolute Pfade, Steuerzeichen oder Symlinks: 400 bzw. 404, nie eine Datei außerhalb der Ablage.
- Freier Platz kleiner als Dateigröße plus Reserve: 507, bevor ein Byte geschrieben wird.
- Ablage nicht eingerichtet (`PDC_FILES_DIR` leer oder fehlt): Seite sagt das, API 503.

## Requirements

- **FR-001** Seite `/concierge/dateien/` (HTML und JS ohne Bibliothek, CSP wie die Web-UI), mobil bedienbar (große Schaltflächen, Dateiauswahl mit `multiple`), Drag&Drop am Desktop.
- **FR-002** Zugang nur für den Eigentümer: Sitzung der Web-UI (Tailnet-Identität, lokaler Notzugang oder GitHub-Eigentümerkonto); weitere GitHub-Konten nicht, auch wenn sie `/concierge/` öffnen dürfen. Von außen erreichbar wie `/concierge/`.
- **FR-003** Verändernde Aufrufe (`PUT`, `POST`) nur mit `X-PDC-CSRF` und gleicher Herkunft (`require_session` wie die übrige Web-UI).
- **FR-004** Upload `PUT /concierge/dateien/api/hochladen?ordner=…&name=…` mit der Datei als Körper; Grenze `PDC_FILES_MAX_MB` (Standard 200) vorab über `Content-Length` und während des Lesens; 413 bei Überschreitung.
- **FR-005** Streaming: temporäre Datei `.upload-<zufall>.part` im Zielordner, Stücke direkt auf Platte, nach Ende Hardlink auf den endgültigen Namen (überschreibt nie), dann die temporäre Datei entfernen. Abbruch und Fehler entfernen sie ebenfalls; Reste älter als 24 h räumt die Liste weg.
- **FR-006** Dateinamen säubern: Unicode NFC, Steuerzeichen und `/`, `\` ersetzt, führende Punkte und Leerzeichen entfernt, `.`/`..` unmöglich, höchstens 200 Bytes UTF-8 (Endung bleibt), leer wird `datei`. Bei Namensgleichheit Suffix ` (2)`, ` (3)` … vor der Endung.
- **FR-007** Speicherplatz: Mit `Content-Length` vorab prüfen, ob danach noch `PDC_FILES_MIN_FREE_MB` (Standard 1024) frei bleiben, sonst 507.
- **FR-008** Liste `GET /concierge/dateien/api/liste?ordner=…`: Ordner zuerst, dann Dateien, je neueste zuerst; Name, Größe, Änderungszeit; versteckte Einträge (Punkt am Anfang) und Symlinks erscheinen nicht. Dazu freier Platz und Grenze.
- **FR-009** Herunterladen `GET /concierge/dateien/api/datei?pfad=…`: `Content-Disposition: attachment` (UTF-8-Name), Streaming von Platte, `Range` (206/416), nur reguläre Dateien, keine Symlinks.
- **FR-010** Löschen `POST /concierge/dateien/api/loeschen` mit `{"pfad": …}`: Datei oder leerer Ordner; die Seite fragt vorher nach.
- **FR-011** Ordner `POST /concierge/dateien/api/ordner` mit `{"ordner": …, "name": …}`; Name wie FR-006, höchstens 8 Ebenen tief.
- **FR-012** Hinweis an den Concierge: Nach einem Vorgang (eine Auswahl bzw. ein Drop) schickt die Seite `POST /concierge/dateien/api/fertig` mit den abgelegten Namen; der Server prüft, dass sie existieren, und legt **einen** Auftrag per `pocket-inbox --to concierge` mit Name, Größe und Pfad je Datei ab.
- **FR-013** Journal je Upload, Download und Löschen: Aktion, Pfad relativ zur Ablage, Bytes, Zone (`tailnet`, `public`, `local`); keine Cookies, Kopfzeilen oder Inhalte.
- **FR-014** Ablage auf dem Host: `setup-host.sh` legt das Verzeichnis idempotent an (Eigentümer Agenten-Kennung, Gruppe `pocket-dateien`, Modus `2770`), nimmt die Agenten-Kennung in die Gruppe auf und gibt den Pfad an pocket-server (`PDC_FILES_DIR`) und die Rollen (`POCKET_FILES_DIR`) weiter.
- **FR-015** Frontdoor: eigene Location für den Upload mit `client_max_body_size` = Grenze, `proxy_request_buffering off` und langen Zeitlimits, in beiden Zonen und im gemeinsamen Eingang.
- **FR-016** Kein Broker-Geheimnis, keine neue Python-Abhängigkeit.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Ablage im Dateisystem, nicht über den Broker oder Drive (ADR 84).
- Nur der Eigentümer; auch von außen.
- Grenze 200 MB je Datei, einstellbar.

### Annahmen dieser Spec

- **Pfad der Seite:** `/concierge/dateien/` statt eines eigenen `/dateien/`. Grund: Die Seite gehört zur Web-UI, nutzt dieselbe Sitzung, dieselben CSRF-Token und dieselbe Location der Frontdoor (`auth_request` mit Seite `concierge`); eine eigene Seite hätte einen weiteren reservierten Namen und eine eigene Zone gebraucht. Nur der Upload bekommt eine eigene, genauere Location.
- **Eigentümer:** wie beim Kartenverteiler (`karten_target`): Sitzungen aus dem Tailnet und der lokale Notzugang gelten als Eigentümer, GitHub-Sitzungen nur mit dem Eigentümerkonto (`may_open(…, OWNER_ONLY)`).
- **Upload als roher Körper statt Multipart:** Der Browser schickt die Datei per `XMLHttpRequest` als Körper (`xhr.upload.onprogress` für den Balken). So braucht der Server kein `python-multipart` (nicht installiert) und kann `Content-Length` direkt mit der Grenze vergleichen. Name und Ordner stehen in der Query (URL-kodiert).
- **Mehrere Dateien:** nacheinander, nicht parallel (schont Leitung und Platte; ein Fehler betrifft nur eine Datei).
- **Hinweis gebündelt:** je Vorgang ein Auftrag über `fertig`. Schließt der Nutzer den Tab vor dem Ende, kommt für diesen Vorgang kein Hinweis; die Dateien liegen trotzdem in der Ablage. Das ist hinnehmbar, die Ablage ist die Wahrheit, der Hinweis nur Bequemlichkeit.
- **Weg des Hinweises:** `pocket-inbox --to concierge --from web` (wie `handoff_concierge` heute). pocket-server darf das schon und braucht keine neuen Rechte; die Eingangs-Queue nähme nur Eingaben von Geräten mit eigener Art an und hätte dafür eine neue Art und neue Regeln gebraucht. Der Hinweis ist kein Auftrag zum Handeln („nur zur Kenntnis, bei Bedarf einordnen“), der Concierge entscheidet selbst.
- **Kennungen bei H0 und H1:** Rollen (`pocket-role@.service`) und pocket-server (`pocket-server.service`) laufen in beiden Stufen unter derselben Agenten-Kennung (`POCKET_CONCIERGE_USER`); H1 nimmt ihr nur sudo und Gruppen wie `sudo`, `docker`, nicht `pocket-dateien`. Eigentümer des Verzeichnisses ist deshalb die Agenten-Kennung selbst, damit der Zugriff auch ohne Neuanmeldung (Gruppenzugehörigkeit gilt erst für neu gestartete Prozesse) sofort klappt. Die Gruppe `pocket-dateien` mit setgid ist für spätere eigene Kennungen da (H1b: pocket-server unter eigener Kennung, weitere Dienste): Sie bekommen nur die Gruppe und dürfen dann lesen, anlegen und löschen.
- **Modus der Dateien:** pocket-server legt hochgeladene Dateien mit `0660` an. Rollen schreiben mit ihrer üblichen umask (`022`), also `0644` mit Gruppe `pocket-dateien` (setgid): lesbar für die Gruppe, löschbar über die Schreibrechte am Ordner. Überschrieben wird in der Ablage nie, deshalb reicht das. Die Vorlage für neue Rollen nennt die Ablage und empfiehlt Kopien statt Verschieben aus dem Home.
- **Ordner:** einfache Unterordner mit Anlegen, Hineinwechseln und Löschen (nur leer). Kein Umbenennen, kein Verschieben (später, falls gewünscht).
- **Speicherreserve:** 1 GB (`PDC_FILES_MIN_FREE_MB`), damit eine volle Ablage nicht den Server (SQLite, Journal) stört. Ohne `Content-Length` (selten, chunked) prüft der Server nur die Reserve.
- **Zeitlimits:** nginx `client_body_timeout` 300 s (Pause zwischen zwei Paketen), `proxy_send_timeout`/`proxy_read_timeout` 3600 s. 200 MB brauchen bei 1 MBit/s etwa 27 Minuten.
- **Größe nur in nginx und pocket-server prüfbar:** Grenzen von `tailscale serve`/Funnel für große Körper sind nicht dokumentiert; das Risiko steht in arc42 Kapitel 11. Ein Test auf dem Server mit einer großen Datei folgt nach dem Einspielen.

## Nachtrag: Rückbau von Spec 057 und Ausblick (2026-12-05)

- **Rückbau:** Dienst `pocket-drived`, `pocket-drive`, `host/lib/drive.sh` (rclone), Unit, Broker-Vorlage „Google Drive nur lesend“ und Auslieferungsziel `pocket-drived`, Tests, CI-Schritt, `THIRD_PARTY.md`-Zeile, Anleitung und arc42-Stellen entfallen. ADR 83 bleibt als „zurückgenommen“ in Kapitel 9 und im Anhang. `setup-host.sh` entfernt auf schon aktualisierten Servern idempotent: Dienst und Unit, rclone aus `/usr/local/lib/rclone` samt Link, den Link `pocket-drive`, die ausgelieferte Credential-Datei unter `credentials/pocket-drived/`, die Kennung `pocket-drive` und `/run/pocket-drive` (`host/lib/rueckbau.sh`). Den Zugang im Tresor löscht der Nutzer auf `/broker/`; ausgeliefert wird er nicht mehr. Drive bleibt über die Anbindung der Sitzung des Concierge erreichbar (bis etwa 10 MB).
- **Ausblick (nicht gebaut):** Weitere Geräte, etwa ein Tablet über einen selbst betriebenen Abgleichdienst, sollen an die Ablage andocken können. Dafür ist sie schon jetzt so angelegt: feste Unterordner `eingang/` und `ergebnisse/` (legt `setup-host.sh` an), freie Unterordner darunter, stabile Pfade relativ zur Wurzel, keine Annahme „nur flach“, keine versteckten Verwaltungsdateien außer kurzlebigen `.upload-*.part`. Ein Abgleichdienst bräuchte später nur die Gruppe `pocket-dateien`.

## Success Criteria

- **SC-001** Eine 200-MB-Datei kommt vom Handy über den öffentlichen Eingang an, der Speicher von pocket-server wächst dabei nicht um die Dateigröße.
- **SC-002** Tests decken Streaming, 413, Namen, kein Überschreiben, Pfadausbruch, 401/Weiterleitung, 403 ohne CSRF, Download mit Range, Löschen und Hinweis ab; alle bestehenden Tests bleiben grün.

## Betroffene arc42-Kapitel

5 (Baustein „Ablage“), 6 (Ablauf 11 „Datei hochladen“), 7 (Verzeichnis, Gruppe), 8 (Zugang und Rechte), 9 (ADR 84 „Ablage im Dateisystem statt Broker oder Drive“), 11 (Risiken), 12 (Meilenstein), 13 (offene Fragen).
