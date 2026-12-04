# Feature Specification: Datenpakete für gekoppelte Geräte

**Feature Branch**: `054-datenpakete`

**Created**: 2026-12-04

**Status**: umgesetzt (04.12.)

**Input**: Auftrag über den Concierge (04.12.): Eine weitere Playdate-App braucht statische Dateien vom Server, eine Weltkarte als JSON und viele kleine Texte, die ein anderes Repo auf demselben Host als Build-Ausgabe erzeugt. Sie nutzt die vorhandene Gerätecode-Kopplung und das Geräteverzeichnis des Kartenverteilers. Allgemein lösen: Pakete und Verzeichnisse stehen nur in der Konfiguration des Servers.

Baut auf Spec 023 (Kartenverteiler, Geräteschlüssel `pkd_…`), 028 B (Geräte von außen, ADR 66), 037 (Gerätecode-Kopplung, ADR 72), 039 (Bild-Abruf mit ETag) und 050 (neue Art im Kartenverteiler) auf. Betroffene arc42-Kapitel: 5 (Bausteine pocket-server), 8 (Konzept Geräte und Zonen).

## Überblick

Ein **Paket** ist ein Verzeichnis auf dem Host, das der Eigentümer in `server.env` unter einem Namen freigibt. Ein gekoppeltes Gerät holt daraus einzelne Dateien mit `GET /geraet/v1/paket/{name}/{pfad}` und seinem Geräteschlüssel. Der Server liefert nur reguläre Dateien aus dem Verzeichnis, mit starkem ETag, damit die App nur Geändertes neu lädt. Für solche Apps gibt es eine neue Geräte-Art `app`, die keine Karten bekommt.

## Annahmen dieser Spec

- **Ort:** Der Endpunkt sitzt in pocket-server (wie `/geraet/v1/picpak/bild`), nicht im Kartenverteiler. Der Schlüssel wird wie bei der übrigen Geräte-API über `/v1/intern/pruefen` beim Kartenverteiler geprüft (5 s im Speicher, Sperre wirkt binnen 5 s); die Antwort enthält die Art. Dateien liest pocket-server unter seiner Kennung.
- **Nachweis:** nur `X-Token: pkd_…` wie bei `/inbox` und `/rec`. Das gemeinsame Token `PDC_TOKEN` gilt nie, auch nicht im Tailnet; der Abruf-Schlüssel eines Bilderrahmens auch nicht (der Kartenverteiler lehnt ihn für die Geräte-API ab).
- **Reihenfolge der Fehler:** Funktion aus → 404; Schlüssel fehlt oder ungültig → 401; Art nicht erlaubt → 403; Paket oder Datei unbekannt → 404. Paketnamen erfährt so nur ein berechtigtes Gerät.
- **Endungen:** nur `.json`, `.txt`, `.png`, `.pdi`, `.bin`; alles andere gilt als nicht vorhanden (404). So landen Skripte, Quellen oder Notizen im Verzeichnis nie aus Versehen auf einem Gerät.
- **Größe:** höchstens 2 MB je Datei, größere gelten als nicht vorhanden (404). Kein Range, kein Verzeichnislisting; die App kennt ihre Dateien (z. B. aus einer Index-Datei im Paket).
- **Symlinks:** werden aufgelöst; das Ziel muss im (aufgelösten) Paketverzeichnis liegen und darf keinen versteckten Teil haben. Das Paketverzeichnis selbst darf ein Symlink sein (z. B. auf den neuesten Build).
- **ETag:** SHA-256 über den Inhalt (32 Hex-Zeichen), im Speicher je Datei gemerkt, solange mtime, Größe und Inode gleich sind; ein 304 braucht dann kein Lesen. `Cache-Control: no-cache`: das Gerät darf speichern, fragt aber jedes Mal mit `If-None-Match` nach.
- **Art `app`:** Profil `playdate-400x240`, nicht interaktiv, Zustellweg `pull`, Aktualisierung `live`. Nicht interaktiv heißt: nie Fenster, unabhängig von `PKK_GERAETE_FENSTER`. Beim Anlegen sind alle Schalter der Matrix aus, auch mit Vorlage; der Eigentümer kann `heute` bewusst einschalten. Die übrige Geräte-API (Inbox, Aufnahmen) bleibt mit dem Schlüssel erreichbar; die Inbox ist leer.
- **Erlaubte Arten:** `PDC_PAKETE_ARTEN` (Komma oder Leerzeichen), Standard `app`. So kann der Eigentümer auch dem Pocket-Concierge-Playdate Pakete erlauben, ohne Code zu ändern.
- **Protokoll:** je Anfrage höchstens eine Zeile auf Stufe debug (Paket, Pfad, Status); auf Stufe info nichts, Warnungen nur für ungültige Einträge in `PDC_PAKETE` (ohne Pfad).
- **Von außen:** mit denselben Schaltern wie die übrige Geräte-API (`POCKET_FRONTDOOR_GERAETE_PUBLIC=1`, `PDC_PUBLIC_DEVICES=1`); Frontdoor nur GET/HEAD, Körper höchstens 1 KB, Bremse `pdc_geraete` (20/s, Spitze 40). Im Tailnet über die allgemeine Weiterleitung wie `/inbox`.

## User Scenarios & Testing

### US1 – App holt ihre Daten (P1)

Die App fragt beim Start `welt/index.json` mit dem gemerkten ETag an. Hat sich nichts geändert, kommt 304 und sie nutzt ihren Speicher; sonst lädt sie die Datei und danach nur die Texte, deren ETag sich geändert hat.

**Abnahme:** (1) 200 mit `Content-Type` nach Endung, `ETag` (stark) und `Cache-Control: no-cache`. (2) Gleicher ETag in `If-None-Match` → 304 ohne Körper. (3) Geänderter Inhalt → neuer ETag, 200. (4) HEAD liefert Kopfzeilen und Länge ohne Körper.

### US2 – Eigentümer gibt ein Paket frei und koppelt die App (P1)

**Abnahme:** (1) Ohne `PDC_PAKETE` antwortet der Endpunkt 404. (2) `/karten/` bietet die Art „Weitere App (nur Datenpakete)“ in beiden Formularen an; die Gerätecode-Kopplung mit Art `app` legt ein nicht interaktives Gerät an. (3) Das Gerät bekommt keine Karte, keine Fenster und keine an das Gerät gerichtete Karte.

### US3 – Nichts außerhalb des Pakets (P1)

**Abnahme:** `..` (auch kodiert), absolute Pfade, versteckte Dateien, Symlinks nach draußen oder auf versteckte Dateien, Verzeichnisse, fremde Endungen und Dateien über 2 MB ergeben 404. Fehlender oder falscher Schlüssel 401, Art nicht erlaubt 403.

## Requirements

- **FR-001** Art `app` in `ARTS` (`playdate-400x240`, 0, `pull`, live); alle Matrix-Schalter beim Anlegen aus; Auswahl auf `/karten/` und Name in der Gerätetabelle.
- **FR-002** `PDC_PAKETE="name=/abs/dir;…"` (Name `[a-z0-9-]{1,32}`, absoluter Pfad, ungültige Einträge mit Warnung verworfen), `PDC_PAKETE_ARTEN` (Standard `app`); ohne gültiges Paket aus.
- **FR-003** `GET|HEAD /geraet/v1/paket/{name}/{pfad}` in pocket-server mit den Regeln oben (`server/pakete.py`).
- **FR-004** Öffentlich nur mit `PDC_PUBLIC_DEVICES=1` (Präfix in `PUBLIC_DEVICE_PREFIXES`); Frontdoor mit `location ^~ /geraet/v1/paket/` hinter `POCKET_FRONTDOOR_GERAETE_PUBLIC=1`.
- **FR-005** Vertrag `contracts/datenpakete.md` für App-Entwickler, Abschnitt 9 in `docs/anleitung-karten.md`.

## Success Criteria

- **SC-001** Alle bisherigen Tests unverändert grün.
- **SC-002** Keine Datei außerhalb eines freigegebenen Verzeichnisses ist über den Endpunkt lesbar (Tests mit Traversal und Symlinks).
- **SC-003** Ein unverändertes Paket kostet je Datei eine Anfrage mit 304 und ohne Lesen der Datei.
