# Anleitung: Kartenverteiler

Der Kartenverteiler ([Spec 023](../specs/023-kartenverteiler/spec.md)) entscheidet, welche Karte auf welches Gerät darf, rendert sie je Gerät und stellt sie zu. Rollen liefern nur Karten; Geräte melden sich mit einem eigenen Schlüssel an. Nach dem Einspielen läuft er **parallel** zum bisherigen Weg: Playdate, Web-UI und Bilderrahmen verhalten sich wie vorher, bis du umschaltest.

## 1. Nach `sudo pocket-update`

`pocket-status` zeigt den Kartenverteiler, den PicPak-Modus und die Geräte. Beim ersten Start legt er Bestandsgeräte an:

- **Playdate (Bestand)**: gilt für das bisherige gemeinsame Token (`PDC_TOKEN`), gespeichert nur als Hash. Warnung, solange es aktiv ist.
- **Web (Bestand)**: angemeldete Browser des Eigentümers ohne eigenes Gerät.
- **PicPak `<zugang>`**: je Eintrag aus `POCKET_CONCIERGE_FRAME_PUSH`, Typen `heute` und `abend`, im Schatten (rendern ohne Upload).

## 2. Seite `/karten/`

Nur für den Eigentümer. Im Tailnet darfst du alles; von außen nur ansehen und Rechte mindern (Gerät sperren, Schalter aus, Freigabe senken).

- **Gerät anmelden**: (a) Das Gerät zeigt einen Code (Gerätecode-Kopplung, z. B. später der Playdate), du gibst ihn ein. (b) „Dieser Browser“: der Browser wird ein eigenes Web-Gerät (Schlüssel im Cookie). (c) Gerät mit Schlüssel: Der Schlüssel erscheint genau einmal, z. B. für `playdate/source/config.lua` (`token = "pkd_…"`). Ein PicPak braucht statt Schlüssel den Namen seines Broker-Zugangs.
- **Matrix**: Kartentyp × Gerät. Neue Typen sind überall aus, neue Geräte auch (außer mit Vorlage „wie Gerät X“). Je Gerät die maximale Vertraulichkeit, je Quelle die Vorgabe.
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

## 5. Am Server

```bash
cd ~/pocket-concierge/karten   # bzw. das Repo-Verzeichnis
../server/.venv/bin/python -m pocket_karten.cli status
../server/.venv/bin/python -m pocket_karten.cli geraet list
../server/.venv/bin/python -m pocket_karten.cli pruefen       # Protokollkette
```
