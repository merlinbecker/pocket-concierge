# Anleitung: Kartenverteiler

Der Kartenverteiler ([Spec 023](../specs/023-kartenverteiler/spec.md)) entscheidet, welche Karte auf welches Gerät darf, rendert sie je Gerät und stellt sie zu. Rollen liefern nur Karten; Geräte melden sich mit einem eigenen Schlüssel an. Nach dem Einspielen läuft er **parallel** zum bisherigen Weg: Playdate, Web-UI und Bilderrahmen verhalten sich wie vorher, bis du umschaltest.

## 1. Nach `sudo pocket-update`

`pocket-status` zeigt den Kartenverteiler, den PicPak-Modus und die Geräte. Beim ersten Start legt er Bestandsgeräte an:

- **Playdate (Bestand)**: gilt für das bisherige gemeinsame Token (`PDC_TOKEN`), gespeichert nur als Hash. Warnung, solange es aktiv ist.
- **Web (Bestand)**: angemeldete Browser des Eigentümers ohne eigenes Gerät.
- **PicPak `<zugang>`**: je Eintrag aus `POCKET_CONCIERGE_FRAME_PUSH`, nur Typ `heute` (Vorgabe: der Rahmen zeigt nur die Tageskarte, keine Rotation), Typen `heute` und `abend`, Aktualisierung „Zeitplan“ mit Start 05:30, stündlich 06:00–18:00 und Abschluss 19:00 (`abschluss: abend`: die Abendkarte nur zur letzten Zeit), ohne „sofort beim Abhaken“ (Spec 027, 030: dazwischen kein Upload, Phase der Ansicht); vorhandene PicPak-Geräte stellt der Dienst einmalig so um. Im Schatten (rendern ohne Upload).

## 2. Seite `/karten/`

Nur für den Eigentümer. Mit deiner GitHub-Anmeldung darfst du auch von außen alles, wie im Tailnet: koppeln, anlegen, einschalten, Freigabe erhöhen, entsperren ([Spec 040](../specs/040-karten-aufraeumen/spec.md), ADR 75). Nur mit Härtung H1 (`POCKET_CONCIERGE_HARDENING=1`) bleibt es von außen beim Ansehen und Mindern (Gerät sperren, Schalter aus, Freigabe senken); das Übrige dann im Tailnet. Schütze dein GitHub-Konto mit 2FA, am besten mit einem Hardware-Schlüssel: Wer deine Anmeldung übernimmt, könnte ein eigenes Gerät koppeln und vertrauliche Karten mitlesen.

- **Gerät anmelden**: (a) Das Gerät zeigt einen Code (Gerätecode-Kopplung, z. B. der Playdate, Abschnitt 6), du gibst ihn ein. (b) „Dieser Browser“: der Browser wird ein eigenes Web-Gerät (Schlüssel im Cookie). (c) Gerät mit Schlüssel: Der Schlüssel erscheint genau einmal, z. B. für eine Entwickler-`config.lua` des Playdate (`token = "pkd_…"`, `playdate/README.md`). Ein PicPak braucht statt Schlüssel den Namen seines Broker-Zugangs. Für den Rabbit R1 gibt es die Art „Rabbit R1“ (Profil `r1-240x282`); beim Anlegen zeigt die Seite gleich den QR-Code für die Creation, im Browser erzeugt (Spec 035); Koppeln steht in der [Anleitung R1](anleitung-r1.md).
- **Matrix**: nur noch `heute` (Tageskarte) und `abend` (Abendkarte) je Gerät; neue Geräte haben beide an, eine Vorlage „wie Gerät X“ überträgt nur diese zwei Schalter. Je Gerät die maximale Vertraulichkeit, je Quelle die Vorgabe.
- **Overlays** (eingeklappt, nur Anzeige): Alle anderen Karten, also `antwort`, `frage`, `eingang` (Quittungen, nur ans Herkunftsgerät, [Spec 025](../specs/025-quittung-am-geraet/spec.md)), `erinnerung`, `quota`, `test` und neue Typen einer Rolle, erscheinen bei Web, Playdate und R1 als Fenster über der Übersicht ([Spec 033](../specs/033-eine-ansicht/spec.md)) und sind dort immer an. Der Bilderrahmen bekommt sie nie. Ausschalten geht nicht mehr; ein Gerät, das gar nichts bekommen soll, sperrst du.
- **Verlauf**: 7 Tage je Gerät mit Vorschau, auch zurückgehaltene Karten mit Grund. Beim Bilderrahmen zeigt die Vorschau das zuletzt gelieferte Bild, ältere rendert sie aus der Fassung neu (ohne „Stand HH:MM“).
- **Aufbewahrung** (ADR 76): Der Kartenverteiler speichert keine Bilder. Fassungen und Zustellungen löscht er nach 7 Tagen, beim Start und dann alle 6 Stunden; es bleibt, was ein Gerät noch zeigt (je Gerät die letzte Tages- und Abendkarte, das Bild des Rahmens). Im Protokoll steht je Lauf `aufgeraeumt` mit den Zahlen. Ein Archiv der Tageskarten führt der Concierge.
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
pocket-card --job <id> --typ heute karte.json        # heute/abend: Geräte nach Matrix
pocket-card --job <id> --typ notiz --vertraulich -   # Overlay: alle interaktiven Geräte mit Freigabe „vertraulich“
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

## 6. Playdate installieren und koppeln (Spec 037)

Die App „Pocket Concierge“ baut eine GitHub Action ([`pdx-build.yml`](../.github/workflows/pdx-build.yml)); du brauchst kein SDK. Im Build stehen weder Serveradresse noch Schlüssel, beides gibst bzw. holst du am Gerät.

**Vorher**: Der Playdate kann kein Tailscale. Steht dein Server im Netz, erreicht der Playdate ihn nur über den öffentlichen Eingang: `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` in `/etc/pocket-concierge/pocket-concierge.env` und `PDC_PUBLIC_DEVICES=1` in `/etc/pocket-concierge/server.env`, dann `sudo pocket-update`. Damit sind von außen die Geräte-API (nur mit Geräteschlüssel) und die Gerätecode-Kopplung erreichbar ([ADR 66 und 72](arc42/09-architekturentscheidungen.md)); bestätigen kannst nur du auf `/karten/`.

1. **ZIP laden**: Auf GitHub unter *Actions → Playdate build* den neuesten Lauf öffnen und unter *Artifacts* `PocketConcierge-<sha7>.pdx.zip` herunterladen, oder beim Release `playdate-v…` den Anhang.
2. **Hochladen**: Auf [play.date/account/sideload](https://play.date/account/sideload/) mit deinem Playdate-Konto anmelden und das ZIP hochladen (nicht entpacken).
3. **Installieren und koppeln**: Am Playdate unter *Einstellungen → Spiele* die App installieren und öffnen. Sie fragt nach der **Serveradresse**: A drücken, `host` oder `host:port` eingeben (https ist Standard, z. B. Port 8443 des öffentlichen Eingangs; im LAN `http://192.168.1.20:8000`). Beim ersten Zugriff fragt der Playdate, ob die App ins Netz darf: erlauben. Dann zeigt die App groß einen **Code**. Auf `/karten/` **Gerät anmelden → Gerät zeigt einen Code**, Code eingeben, Name z. B. „Playdate“. Binnen weniger Sekunden holt die App ihren Schlüssel und zeigt die Karten. Abgelaufene Codes ersetzt sie selbst.

Danach:

4. In der **Matrix** sind beim neuen Gerät `heute` und `abend` schon an, Antworten, Fragen, Quittungen und Erinnerungen kommen als Overlays von selbst. Freigabe je nach Wunsch `offen` oder `vertraulich`.
5. **Prüfen**: Auf `/karten/` steht das Gerät nach dem ersten Abruf als online; die Tageskarte erscheint (auf dem Playdate als Rückfall-Ansicht: Datum und Phase, 3 Termine, 3 To-dos). ▲ ▼ oder die Kurbel (je gut 40° ein Schritt) wandern durch die To-dos, A öffnet „Aktionen“, A hakt ab, B schließt. Eine **Testkarte** an das Gerät zeigt, ob die Zustellung klappt.
6. **Gemeinsames Token sperren**, wenn kein anderes Gerät es mehr nutzt: erst `PDC_KARTEN_MODE=karten` (Abschnitt 3), dann auf `/karten/` „Playdate (Bestand)“ sperren. Im Modus `parallel` gilt `PDC_TOKEN` am Server weiter, unabhängig vom Bestandsgerät.

Sperren des Geräts auf `/karten/` wirkt binnen 5 s (`401`; der Playdate zeigt „Schlüssel ungültig“). Im **Systemmenü** der App (Menü-Taste) gibt es „Neu koppeln“ (neuer Code, Adresse bleibt) und „Server ändern“ (Adresse neu eingeben). Beides löscht Schlüssel und Karten auf dem Gerät; nicht gesendete Aufnahmen bleiben im Puffer.

| Anzeige am Playdate | Ursache |
| --- | --- |
| „Server kennt die Kopplung nicht (404)“ | Kopplung von außen nicht freigeschaltet (Schalter oben) oder falsche Adresse |
| „Zu viele Kopplungen (429)“ | Bremse: höchstens 5 offene bzw. 10 Kopplungen je Stunde; später erneut |
| „Keine Verbindung: …“ | Kein WLAN, Netzwerk nicht erlaubt (Einstellungen des Playdate) oder Server nicht erreichbar |
