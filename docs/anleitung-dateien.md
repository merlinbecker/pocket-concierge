# Anleitung: Dateien hochladen und herunterladen

> [Spec 058](../specs/058-dateien/spec.md). Seite `/concierge/dateien/` in pocket-server, Host-Teil `host/lib/dateien.sh`.

Auf der Seite „Dateien“ bringst du Dateien auf den Server, etwa große PDFs vom Handy, und holst dir Ergebnisse der Rollen ab. Alles liegt in einem Verzeichnis, das auch alle Rollen kennen. Die Seite öffnet nur der Eigentümer, im Tailnet und von außen nach der GitHub-Anmeldung.

## 1. Was nach `sudo pocket-update` da ist

| Teil | Zustand |
| --- | --- |
| Seite `/concierge/dateien/` | an; Link auf der Startseite und im Menü der Web-UI („Dateien“) |
| Ablage | `/srv/pocket-concierge/dateien` mit `eingang/` und `ergebnisse/` |
| Rechte | Eigentümer Agenten-Kennung, Gruppe `pocket-dateien`, Modus `2770` (setgid) |
| Grenze | 200 MB je Datei, mindestens 1 GB bleibt frei |
| Rollen | Variable `POCKET_FILES_DIR` (nach dem nächsten Neustart der Rolle) |
| `pocket-status` | Zeile „Dateien“ mit Pfad, Anzahl und freiem Platz |

Einstellungen in `/etc/pocket-concierge/pocket-concierge.env`, danach `sudo pocket-update`:

```bash
POCKET_CONCIERGE_FILES=1                                # 0 = Seite und Upload aus, Daten bleiben
POCKET_CONCIERGE_FILES_DIR=/srv/pocket-concierge/dateien
POCKET_CONCIERGE_FILES_MAX_MB=200                       # gilt für Frontdoor und pocket-server
```

Die Reserve stellt `PDC_FILES_MIN_FREE_MB` in `server.env` ein (Standard 1024).

## 2. Hochladen

1. Startseite → „Dateien“ (oder in der Web-UI Menü ☰ → „Dateien“).
2. Ordner wählen (oben die Brotkrumen, Ordner antippen) oder mit „Neuer Ordner“ anlegen.
3. „Hochladen“ oben rechts antippen (am Handy öffnet sich die Dateiauswahl, mehrere gehen) oder am PC Dateien auf die Liste ziehen.
4. Jede Datei bekommt einen Balken. Am Ende steht „n von m Dateien abgelegt“.

- Gibt es den Namen schon, heißt die neue Datei `name (2).pdf`. Überschrieben wird nie.
- Namen werden gesäubert: keine `/`, keine Steuerzeichen, kein Punkt am Anfang.
- Zu groß: Meldung „zu groß“ (413). Zu wenig Platz: „zu wenig freier Speicher“ (507).
- Bricht die Verbindung ab, bleibt nichts Halbes liegen. Einfach noch einmal hochladen.
- Nach jedem Vorgang bekommt der Concierge **einen** Hinweis in seine Inbox (Namen, Größen, Pfade). Er ordnet ihn ein oder gibt ihn an eine Rolle weiter; eine Karte gibt es dafür nicht.

## 3. Herunterladen und löschen

- Dateiname antippen: Der Browser lädt die Datei herunter. Abgebrochene Downloads großer Dateien kann der Browser fortsetzen (Teilabruf mit `Range`).
- Der Papierkorb rechts löscht und fragt vorher nach. Ordner lassen sich nur löschen, wenn sie leer sind.
- Neueste zuerst; Ordner stehen oben.

## 4. Für Rollen

```bash
ls "$POCKET_FILES_DIR"                                  # was der Nutzer hochgeladen hat
cp bericht.md "$POCKET_FILES_DIR/ergebnisse/"           # Ergebnis für den Nutzer ablegen
```

- Ergebnisse als Kopie nach `ergebnisse/`, gern mit Datum im Namen; nie eine vorhandene Datei überschreiben.
- Keine Symlinks und keine versteckten Dateien: Die Seite zeigt sie nicht.
- Keine Geheimnisse in die Ablage. Sie ist für den Eigentümer auch von außen sichtbar.
- Die Unterordner `eingang/` und `ergebnisse/` bleiben stabil. Später können weitere Geräte oder ein selbst betriebener Abgleichdienst daran andocken.

## 5. Prüfen und Fehler

- `pocket-status` → Zeile „Dateien“.
- Journal: `journalctl -u pocket-server | grep dateien:` zeigt jeden Upload, Download und jedes Löschen mit Pfad, Bytes und Zone (ohne Inhalte).
- Seite sagt „Ablage nicht eingerichtet“: `POCKET_CONCIERGE_FILES=0` oder das Verzeichnis fehlt → `sudo pocket-update`.
- Große Uploads brechen nur von außen ab: Die Grenzen von Tailscale Funnel für große Anfragen sind nicht dokumentiert. Im Tailnet versuchen oder die Grenze senken und melden (arc42 Kapitel 11).
- Eine Rolle sieht `POCKET_FILES_DIR` nicht: Sie wurde vor dem Update gestartet. `sudo systemctl restart pocket-role@<rolle>` oder bis zum nächsten nächtlichen Neustart warten; der Pfad ist ohnehin `/srv/pocket-concierge/dateien`.
