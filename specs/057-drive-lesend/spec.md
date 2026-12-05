# Feature Specification: Google Drive nur lesend auf dem Server

> **Status:** zurückgebaut 2026-12-05, ersetzt durch [Spec 058](../058-dateien/spec.md)  
> Der Code (Dienst `pocket-drived`, `pocket-drive`, rclone, Broker-Vorlage, Tests, Anleitung) ist entfernt; `setup-host.sh` räumt Reste auf schon aktualisierten Servern ab. Grund: Ein dauerhafter Zugang bräuchte eine eigene Google-OAuth-App „In Produktion“ mit Datenschutzerklärung, das war dem Nutzer zu aufwendig. Drive bleibt nur über die Anbindung der Sitzung des Concierge (bis etwa 10 MB) erreichbar; große Dateien kommen über die Ablage aus Spec 058. Der Text unten bleibt als Geschichte.

**Feature Branch**: `057-drive-lesend`

**Created**: 2026-12-05

**Input**: Entscheidung des Nutzers (über den Concierge, 05.12.): Große PDFs (über 10 MB) aus einem Drive-Ordner sollen auf den Server kommen, damit Rollen sie dort verarbeiten (Texterkennung). Die Google-Anbindungen in Claude laden höchstens 10 bis 12 MB, der Rechte-Broker gibt je Antwort höchstens 5 MB zurück. Vorgaben: rclone als eigener Dienst unter eigener Kennung, Remote vom Typ `drive` mit Scope `drive.readonly`, beschränkt auf einen Ordner (`root_folder_id`); Zugangsdaten als Dienst-Zugang im Broker, als Credential-Datei an den Dienst ausgeliefert, nie im Klartext für Rollen lesbar; rclone-Konfiguration ohne Datei auf Platte; Token-Erneuerung von selbst; rclone mit festgelegter Version und SHA-256; Schalter in der Host-Konfiguration, Standard aus; `pocket-status` zeigt den Zustand.

## Überblick

Neuer Dienst `pocket-drived` unter der Systemkennung `pocket-drive`. Rollen rufen `pocket-drive ls [pfad]` und `pocket-drive get <pfad> [ziel]`; der Befehl spricht über den Unix-Socket `/run/pocket-drive/drive.sock` mit dem Dienst. Der Dienst erkennt die aufrufende Rolle am Prozess (`SO_PEERCRED`, cgroup), prüft Recht, Pfad und Größe, ruft `rclone lsjson` bzw. `rclone cat` ohne Shell auf und streamt den Inhalt über den Socket. Geschrieben wird beim Client, als aufrufende Rolle, nur in ihr Home. Die Zugangsdaten liegen im Tresor des Brokers und kommen als Credential-Datei nur bei `pocket-drive` an; rclone bekommt den Remote über Umgebungsvariablen und `--config ""`.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Nur lesend (`drive.readonly`), nur ein Ordner (`root_folder_id`), eigene Kennung, Zugang über den Broker, keine Konfigurationsdatei mit Token auf Platte.
- Abruf statt Mount (Entscheidung der Bau-Rolle im Auftrag, ADR 83): kein FUSE, kein `allow_other`, keine dauernd sichtbare Fernablage für alle Rollen, kein Hängen von Prozessen bei Netzausfall (`stat` auf einen toten Mount), kein VFS-Cache auf Platte; jede Abholung ist ausdrücklich, protokolliert und je Rolle prüfbar.
- Neue Abhängigkeit nur rclone (Binärdatei, MIT); Python nur Standardbibliothek.
- Ohne Zutun des Nutzers ändert sich nichts; `pocket-update` schaltet den Dienst nicht ein.

### Annahmen dieser Spec

- **Namen:** Dienst und Auslieferungsziel `pocket-drived` (Unit `pocket-drived.service`), Kennung `pocket-drive`, Befehl `pocket-drive`, Credential `drive`, Vorschlag für den Namen des Zugangs `google-drive`. Der Spool des Brokers ermittelt die Kennung aus `User=` der Unit und legt die Datei unter `/etc/pocket-concierge/credentials/pocket-drived/drive` (0600, Ordner 0700, Eigentümer `pocket-drive`) ab.
- **Felder des Dienst-Zugangs:** `TOKEN` (Token-JSON aus `rclone authorize`, eine Zeile), `ROOT_FOLDER_ID` (Pflicht; ohne sie wäre das ganze Drive sichtbar), optional `CLIENT_ID` und `CLIENT_SECRET` (nur zusammen). Die Feldregeln des Brokers (druckbar, bis 4096 Zeichen) passen für das Token-JSON; am Broker ändert sich dafür kein Code, nur die Vorlage „Google Drive nur lesend“ auf `/broker/`.
- **Auslieferungsziel:** `PKB_DELIVER_TARGETS` bekommt `pocket-drived`, solange `POCKET_CONCIERGE_DRIVE=1` ist (`broker_deliver_targets` in `host/lib/broker.sh`). Vorher lehnt der Broker den Zugang ab.
- **Token-Erneuerung:** Geprüft im Quelltext von rclone 1.76.0 (`fs/configmap.go`, `setConfigFile.Set`): Ein Remote aus Umgebungsvariablen wird nie in die Konfigurationsdatei geschrieben; den erneuerten Access-Token hält rclone nur im Speicher des Prozesses. Weil jede Abholung ein eigener rclone-Prozess ist, holt jeder Aufruf einmal einen frischen Access-Token mit dem Refresh-Token. Das genügt; eine Persistenz braucht es nicht. Google erneuert Refresh-Tokens nicht bei jedem Gebrauch, sie bleiben gültig, solange die OAuth-App „In Produktion“ ist (im Modus „Testen“ verfallen sie nach 7 Tagen) und der Nutzer den Zugriff nicht widerruft.
- **Keine Datei auf Platte:** `rclone --config ""` (ausprobiert mit 1.76.0: keine Datei, kein Zugriff auf `$HOME`), `HOME`, `TMPDIR` und `RCLONE_CACHE_DIR` im RuntimeDirectory `/run/pocket-drive` (tmpfs). Das Token steht nur in der Umgebung des rclone-Kindprozesses (`/proc/<pid>/environ` nur für die Kennung `pocket-drive` lesbar).
- **Protokoll am Socket:** eine Zeile JSON hinein (`op` = `ls`, `get`, `status`; `path`), eine Zeile JSON hinaus. Bei `get`: Kopfzeile mit `size` und `name`, dann genau `size` Bytes, dann eine Schlusszeile. Bricht die Verbindung vorher ab, verwirft der Client die halbe Datei.
- **Größe:** vor dem Holen `rclone lsjson --stat`; über `POCKET_CONCIERGE_DRIVE_MAX_MB` (Standard 200) wird gar nicht erst geholt. Wird die Datei während der Abholung größer, bricht der Dienst ab.
- **Zeit:** `POCKET_CONCIERGE_DRIVE_TIMEOUT` (Standard 600 s) je Abholung; `ls` höchstens 120 s. Danach beendet der Dienst rclone.
- **Gleichzeitigkeit:** höchstens zwei Abrufe zugleich, sonst „beschäftigt“ (Exit 75).
- **Rechte:** `POCKET_CONCIERGE_DRIVE_ROLES` (Leerzeichen-Liste, leer oder `alle` = alle Rollen, Standard). root am Terminal (`admin`) darf nur `ls` (Test aus der Anleitung mit `sudo pocket-drive ls`), andere Dienste und Shells (`nutzer:<uid>`) nichts; `status` dürfen alle bekannten Aufrufer.
- **Pfade:** relativ zum freigegebenen Ordner; leere Teile fallen weg, `.` und `..` sowie Steuerzeichen werden abgelehnt, höchstens 1024 Zeichen. Die eigentliche Grenze zieht `root_folder_id` bei Google; die Pfadprüfung ist die zweite Schicht.
- **Google-Dokumente:** `skip_gdocs` ist an; geholt werden nur echte Dateien (PDF, Bilder, …). Exporte von Docs/Sheets sind nicht Teil dieser Spec.
- **Ziel beim Client:** nur unterhalb des Home der aufrufenden Kennung (aus der Benutzerdatenbank, Symlinks aufgelöst). Erst eine versteckte Datei daneben, dann ohne `--force` per Hardlink (überschreibt nie), mit `--force` per `rename`. Ist das Ziel ein Ordner oder fehlt es, behält die Datei ihren Namen.
- **Protokoll der Abholungen:** im Journal von `pocket-drived` je Abholung Rolle, Pfad, Bytes, Ergebnis. `status.json` im RuntimeDirectory (für `pocket-status`) nennt Zustand des Zugangs, letzte Abholung (Zeit, Rolle, Bytes, ohne Pfad) und letzten Fehler; nie Token.
- **Fehlermeldungen:** Muster von Google-Token und -Secrets in Meldungen von rclone werden ersetzt. `invalid_grant` wird zu einem klaren Hinweis (Token neu holen, App auf „In Produktion“).
- **Installation:** offizielles zip von downloads.rclone.org, Version 1.76.0, SHA-256 für amd64 und arm64 fest im Skript (aus `SHA256SUMS`, dessen GPG-Signatur mit dem Schlüssel `FBF737ECE9F8AB18604BD2AC93935E02FF3B54FA` beim Festlegen geprüft wurde). Entpackt per Python-Standardbibliothek (kein `unzip`). Eine andere Version nur mit `POCKET_RCLONE_SHA256`. Ohne Schalter wird rclone nicht installiert.
- **Abweichung von der Vorgabe:** keine Socket-Aktivierung, sondern ein dauernd laufender kleiner Dienst (wie Eingangs-Queue und Kartenverteiler): So kann er den letzten Fehler halten, Gleichzeitigkeit begrenzen und `status.json` regelmäßig auffrischen. `copyto` ins RuntimeDirectory entfällt: `rclone cat` streamt direkt, die Datei liegt nie beim Dienst.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Großes PDF holen (Priority: P1)

1. **Given** Schalter an, Zugang ausgeliefert, im Drive-Ordner `Scans/vertrag.pdf` mit 40 MB, **When** eine Rolle `pocket-drive get Scans/vertrag.pdf ~/eingang/` ruft, **Then** liegt die Datei vollständig in `~/eingang/vertrag.pdf`, und das Journal nennt Rolle, Pfad und Bytes.
2. **Given** dieselbe Datei liegt schon im Ziel, **Then** bricht `get` ohne `--force` ab, bevor etwas geholt wird.

### User Story 2 – Grenzen (Priority: P1)

1. **Given** eine Datei über der Größengrenze, **Then** Abbruch vor dem Holen mit „zu groß“.
2. **Given** `..` im Pfad oder ein Ziel außerhalb des Home, **Then** Abbruch mit Exit 2, rclone wird nicht gerufen.
3. **Given** `POCKET_CONCIERGE_DRIVE_ROLES=wissen`, **When** eine andere Rolle ruft, **Then** Exit 77.

### User Story 3 – Einrichten und Zustand (Priority: P2)

1. **Given** Schalter an, kein Zugang, **When** `pocket-drive ls`, **Then** Exit 78 mit Verweis auf die Anleitung; `pocket-status` zeigt „Zugang fehlt“.
2. **Given** der Nutzer legt mit der Vorlage „Google Drive nur lesend“ den Zugang an, **Then** liefert der Broker ihn an `pocket-drived` aus, und `pocket-status` zeigt „Zugang ausgeliefert“ ohne Neustart.
3. **Given** das Refresh-Token ist abgelaufen, **Then** sagt die Meldung „invalid_grant“ mit dem Hinweis auf „In Produktion“, ohne Token.

### Edge Cases

- Netz weg während der Abholung → rclone bricht ab oder das Zeitlimit greift; der Client verwirft die halbe Datei, nichts hängt.
- Datei ändert sich während der Abholung → Abbruch.
- Ordner statt Datei, Google-Dokument → klare Meldung.
- Dienst aus → Exit 69 mit Hinweis auf den Schalter.

## Requirements *(mandatory)*

- **FR-001**: `pocket-drive ls|get|status` als Client, `pocket-drived` als Dienst unter `pocket-drive`, Socket mit Identitätsprüfung.
- **FR-002**: Nur `drive.readonly`, nur `root_folder_id`, ohne `ROOT_FOLDER_ID` kein Zugriff.
- **FR-003**: Zugangsdaten nur aus der Credential-Datei des Brokers; keine rclone-Konfigurationsdatei; nie in Journal, Status oder Antworten.
- **FR-004**: Pfadprüfung, Größen- und Zeitlimit, Ziel nur im Home, kein Überschreiben ohne `--force`, atomar.
- **FR-005**: Rechte je Rolle konfigurierbar (Standard alle), Protokoll jeder Abholung.
- **FR-006**: rclone mit festgelegter Version und SHA-256, nur mit Schalter.
- **FR-007**: Schalter `POCKET_CONCIERGE_DRIVE` (Standard 0); `pocket-status` zeigt Dienst, Zugang, letzte Abholung, letzten Fehler.
- **FR-008**: Vorlage „Google Drive nur lesend“ auf `/broker/`; Auslieferungsziel nur mit Schalter.

## Success Criteria

- **SC-001**: `pytest host/tests/test_drived.py` (gefälschtes rclone: Rollen, Pfade, Größe, ls/get, fehlender Zugang, Abbruch, Zeitlimit, Token-Maskierung), `pytest broker/tests` (Dienst-Zugang für `pocket-drived`, Datei von `pocket-drived` lesbar), `bash host/tests/test-drive.sh`, shellcheck grün.
- **SC-002**: Anleitung `docs/anleitung-drive.md`; arc42 5, 6, 7, 8, 9 (ADR 83), 11, 15 nachgezogen; Lizenz von rclone in `THIRD_PARTY.md`.

## Betroffene arc42-Kapitel

5 (Baustein pocket-drived), 6 (Ablauf 10 „PDF holen“), 7 (Kennung pocket-drive), 8 (Zugang und Rechte), 9 (ADR 83: Abruf statt Mount), 11 (Risiken), 15 (Schalter, ADR-Liste).
