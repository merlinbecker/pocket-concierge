# Anleitung: Kartenverteiler

Der Kartenverteiler ([Spec 023](../specs/023-kartenverteiler/spec.md)) entscheidet, welche Karte auf welches Gerät darf, rendert sie je Gerät und stellt sie zu. Rollen liefern nur Karten; Geräte melden sich mit einem eigenen Schlüssel an. Nach dem Einspielen läuft er **parallel** zum bisherigen Weg: Playdate, Web-UI und Bilderrahmen verhalten sich wie vorher, bis du umschaltest.

## 1. Nach `sudo pocket-update`

`pocket-status` zeigt den Kartenverteiler, den PicPak-Modus und die Geräte. Beim ersten Start legt er Bestandsgeräte an:

- **Playdate (Bestand)**: gilt für das bisherige gemeinsame Token (`PDC_TOKEN`), gespeichert nur als Hash. Warnung, solange es aktiv ist.
- **Web (Bestand)**: angemeldete Browser des Eigentümers ohne eigenes Gerät.
- **PicPak `<zugang>`**: je Eintrag aus `POCKET_CONCIERGE_FRAME_PUSH`, nur Typ `heute` (Vorgabe: der Rahmen zeigt nur die Tageskarte, keine Rotation), Typen `heute` und `abend`, Aktualisierung „Zeitplan“ mit Start 05:30, stündlich 06:00–18:00 und Abschluss 19:00 (`abschluss: abend`: die Abendkarte nur zur letzten Zeit), ohne „sofort beim Abhaken“ (Spec 027, 030: dazwischen kein Upload, Phase der Ansicht); vorhandene PicPak-Geräte stellt der Dienst einmalig so um. Im Schatten (rendern ohne Upload).

## 2. Seite `/karten/`

Nur für den Eigentümer. Im Tailnet darfst du alles; von außen nur ansehen und Rechte mindern (Gerät sperren, Schalter aus, Freigabe senken).

- **Gerät anmelden**: (a) Das Gerät zeigt einen Code (Gerätecode-Kopplung, z. B. später der Playdate), du gibst ihn ein. (b) „Dieser Browser“: der Browser wird ein eigenes Web-Gerät (Schlüssel im Cookie). (c) Gerät mit Schlüssel: Der Schlüssel erscheint genau einmal, z. B. für `playdate/source/config.lua` (`token = "pkd_…"`). Ein PicPak braucht statt Schlüssel den Namen seines Broker-Zugangs. Für den Rabbit R1 gibt es die Art „Rabbit R1“ (Profil `r1-240x282`); beim Anlegen zeigt die Seite gleich den QR-Code für die Creation, im Browser erzeugt (Spec 035); Koppeln steht in der [Anleitung R1](anleitung-r1.md).
- **Matrix**: Kartentyp × Gerät. Neue Typen sind überall aus, neue Geräte auch (außer mit Vorlage „wie Gerät X“). Je Gerät die maximale Vertraulichkeit, je Quelle die Vorgabe. Ausnahme: Der Typ `eingang` (Quittungen der Eingangs-Queue) ist bei interaktiven Geräten (Web, Playdate) von Anfang an an, weil die Quittung nur an das Gerät geht, von dem die Eingabe kam, und dort die einzige Rückmeldung ist ([Spec 025](../specs/025-quittung-am-geraet/spec.md)). Schaltest du ihn bei einem Gerät aus, bekommt es keine Quittungen mehr.
- **Verlauf**: 30 Tage je Gerät mit Vorschau, auch zurückgehaltene Karten mit Grund.
- **Testkarte** an ein einzelnes Gerät.

## 3. Umschalten (nur durch dich)

| Schalter | Datei | Wirkung |
| --- | --- | --- |
| `PDC_KARTEN_MODE=karten` | `/etc/pocket-concierge/server.env` | alle Geräte über den Kartenverteiler; das gemeinsame Token gilt nur noch als „Playdate (Bestand)“ und lässt sich sperren |
| `POCKET_CONCIERGE_KARTEN_PICPAK=upload` | `/etc/pocket-concierge/pocket-concierge.env` | der Kartenverteiler lädt auf den Rahmen hoch (Identität `dienst:pocket-karten`, braucht eine Freigabe auf `/broker/`), `pocket-frame-push` wird abgeschaltet |
| `POCKET_CONCIERGE_KARTEN=0` | `/etc/pocket-concierge/pocket-concierge.env` | Kartenverteiler aus |

Danach jeweils `sudo pocket-update`. Empfohlene Reihenfolge: Playdate und Browser neu koppeln → Matrix prüfen → `PDC_KARTEN_MODE=karten` → „Playdate (Bestand)“ sperren → PicPak-Freigabe für `dienst:pocket-karten` erteilen → `POCKET_CONCIERGE_KARTEN_PICPAK=upload` → alte Freigabe von `dienst:pocket-frame-push` entziehen.

## 4. Für Rollen

```bash
pocket-card --job <id> --typ heute karte.json        # Typ bestimmt die Geräte (Matrix)
pocket-card --job <id> --typ notiz --vertraulich -   # nie auf Geräten mit Freigabe „offen“
```

Die Rolle erkennt der Kartenverteiler selbst. Antworten von Geräten (Auswahl, Abhaken) gehen an die Rolle, die die Karte geliefert hat: an den Concierge wie bisher als Auftrag, an andere Rollen per Inbox. Keine Zugangsdaten in Karten.

**Karte an genau ein Gerät** (Spec 025): `pocket-card --an-geraet <geräte-id>` geht nur an dieses Gerät (Matrix, Sperre und Freigabe gelten dort weiter). Erlaubt nur für Dienste aus `PKK_ZIEL_QUELLEN` (Standard `dienst:pocket-eingang dienst:pocket-server`), Rollen bekommen `403`. Unbekannte Geräte-ID: wie ohne Angabe. Im Verlauf steht bei den anderen Geräten „zurückgehalten: anderes-geraet“.

**Eigener Rückkanal** (Spec 025): Antworten auf Karten von Quellen aus `PKK_ANTWORT_ZIELE` (Standard `dienst:pocket-eingang=/run/pocket-eingang/rolle.sock`) gehen an deren Socket statt an den Concierge; dort darf jede neue Fassung einer Karte wieder beantwortet werden.

## 5. Am Server

```bash
cd ~/pocket-concierge/karten   # bzw. das Repo-Verzeichnis
../server/.venv/bin/python -m pocket_karten.cli status
../server/.venv/bin/python -m pocket_karten.cli geraet list
../server/.venv/bin/python -m pocket_karten.cli pruefen       # Protokollkette
```

## 6. Playdate mit eigenem Schlüssel (Spec 028 A)

Vorbereitete Schritte; erst ausführen, wenn du den Playdate neu koppeln willst. Server und Kartenverteiler können das schon, es ändert sich nur `config.lua` auf dem Gerät.

1. Auf `/karten/` (im Tailnet) **Gerät anmelden → Gerät mit Schlüssel**, Art `playdate`, Name z. B. „Playdate“. Der Schlüssel `pkd_…` erscheint genau einmal: sofort in `playdate/source/config.lua` eintragen (`token = "pkd_…"`; die Datei wird nicht eingecheckt). Server, Port und `ssl` bleiben wie bisher.
2. In der **Matrix** beim neuen Gerät mindestens `heute` einschalten (dazu z. B. `antwort`, `frage`, `erinnerung`; `eingang` ist bei interaktiven Geräten schon an). Freigabe je nach Wunsch `offen` oder `vertraulich`.
3. **Neu bauen und aufspielen**: `pdc playdate/source PocketConcierge.pdx` mit dem Playdate-SDK, dann per Sideload (Konto auf der Playdate-Webseite) oder per USB aus dem Simulator aufs Gerät. Die App heißt seit Spec 028 A „Pocket Concierge“ (`bundleID` `io.github.pocketconcierge.playdate`) und ist damit auf dem Gerät eine neue App: Die alte „Claude Client“ danach löschen; nicht hochgeladene Aufnahmen der alten App gehen dabei verloren, also vorher einmal mit Netz öffnen. Der Kartenverteiler liefert beim ersten Abruf die aktuellen Karten des Geräts.
4. **Prüfen**: Auf `/karten/` steht das Gerät nach dem ersten Abruf als online; die Tageskarte erscheint (auf dem Playdate als Rückfall-Ansicht: Datum und Phase, 3 Termine, 3 To-dos). ▲ ▼ oder die Kurbel (je gut 40° ein Schritt) wandern durch die To-dos, A öffnet „Aktionen“, A hakt ab, B schließt. Eine **Testkarte** an das Gerät zeigt, ob die Zustellung klappt.
5. **Gemeinsames Token sperren**, wenn kein anderes Gerät es mehr nutzt: erst `PDC_KARTEN_MODE=karten` (Abschnitt 3), dann auf `/karten/` „Playdate (Bestand)“ sperren. Im Modus `parallel` gilt `PDC_TOKEN` am Server weiter, unabhängig vom Bestandsgerät.

Sperren des neuen Geräts auf `/karten/` wirkt binnen 5 s (`401` am Playdate).
