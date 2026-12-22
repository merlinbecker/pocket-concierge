# Feature Specification: Dateibrowser im Stil der Broker-Seite

**Feature Branch**: `073-dateibrowser-layout`
**Created**: 2026-12-22
**Status**: gebaut (Einspielen mit `pocket-update` steht aus)
**Input**: Wunsch des Nutzers: Das Layout der neuen Broker-Seite (Spec 071) auch für die Ablage `/concierge/dateien/` (Spec 058), in abgespeckter Form.

## User Scenarios & Testing

### User Story 1 – Schnell finden und herunterladen (P1)

Die Seite zeigt Kopfzeile, Pfad und Liste. Ordner stehen oben, darunter die Dateien, neueste zuerst; umschaltbar auf Name oder Größe. Ein Tipp auf die Zeile lädt die Datei herunter bzw. öffnet den Ordner. Am Telefon ist jeder Eintrag eine kompakte Zeile mit Größe und Datum unter dem Namen, am PC eine Tabelle mit Spalten.

### User Story 2 – Hochladen immer erreichbar (P1)

„Hochladen“ steht in der Kopfzeile, die beim Scrollen stehen bleibt. Am PC lassen sich Dateien auf die Karte ziehen. Fortschritt und Ergebnis stehen je Datei über der Liste.

### Edge Cases

- **Lange Namen ohne Leerzeichen** brechen um, die Seite läuft nicht seitlich über.
- **Fehler** (zu groß, Ordner nicht leer, teilweise hochgeladen) erscheinen rot, Erfolge grün.
- **Dunkler Modus** des Geräts gilt weiter, wie bei der übrigen Web-UI.

## Requirements

- **FR-001**: Alle Funktionen aus Spec 058 bleiben: Hochladen (Auswahl und Ziehen), Herunterladen, Löschen mit Rückfrage, Ordner anlegen und öffnen, freier Speicher, Grenze je Datei.
- **FR-002**: Anmeldung, Rechte, Pfadprüfung, Grenzen, Löschverhalten, Endpunkte und CSP bleiben unverändert. Am Server kommt nur die Datei `dateien.css` in die Liste der ausgelieferten Dateien, mit demselben Schutz wie die Seite.
- **FR-003**: Nichts von fremden Servern, keine Bibliothek, keine Inline-Stile oder -Skripte.

## Prüfung

`pytest -q server/tests/test_dateien.py`; Sichtprüfung im Browser mit Beispieldaten bei 360, 412 und 1280 px.
