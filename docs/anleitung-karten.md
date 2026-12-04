# Anleitung: Kartenverteiler

Der Kartenverteiler ([Spec 023](../specs/023-kartenverteiler/spec.md)) entscheidet, welche Karte auf welches Gerät darf, rendert sie je Gerät und stellt sie zu. Rollen liefern nur Karten; Geräte melden sich mit einem eigenen Schlüssel an. Nach dem Einspielen läuft er **parallel** zum bisherigen Weg: Playdate, Web-UI und Bilderrahmen verhalten sich wie vorher, bis du umschaltest.

## 1. Nach `sudo pocket-update`

`pocket-status` zeigt den Kartenverteiler, den PicPak-Modus und die Geräte. Beim ersten Start legt er Bestandsgeräte an:

- **Playdate (Bestand)**: gilt für das bisherige gemeinsame Token (`PDC_TOKEN`), gespeichert nur als Hash. Warnung, solange es aktiv ist.
- **Web (Bestand)**: angemeldete Browser des Eigentümers ohne eigenes Gerät.
- **PicPak `<zugang>`**: je Eintrag aus `POCKET_CONCIERGE_FRAME_PUSH`, nur Typ `heute` (Vorgabe: der Rahmen zeigt nur die Tageskarte, keine Rotation), Aktualisierung „Zeitplan“ mit Start 05:30, stündlich 06:00–18:00 und Abschluss 19:00 (`abschluss: heute`: zur letzten Zeit die Tageskarte in Phase abend, Spec 041), ohne „sofort beim Abhaken“ (Spec 027, 030: dazwischen kein Upload, Phase der Ansicht); vorhandene PicPak-Geräte stellt der Dienst einmalig so um. Im Schatten (rendern ohne Upload).

## 2. Seite `/karten/`

Nur für den Eigentümer. Mit deiner GitHub-Anmeldung darfst du auch von außen alles, wie im Tailnet: koppeln, anlegen, einschalten, Freigabe erhöhen, entsperren ([Spec 040](../specs/040-karten-aufraeumen/spec.md), ADR 75). Nur mit Härtung H1 (`POCKET_CONCIERGE_HARDENING=1`) bleibt es von außen beim Ansehen und Mindern (Gerät sperren, Schalter aus, Freigabe senken); das Übrige dann im Tailnet. Schütze dein GitHub-Konto mit 2FA, am besten mit einem Hardware-Schlüssel: Wer deine Anmeldung übernimmt, könnte ein eigenes Gerät koppeln und vertrauliche Karten mitlesen.

- **Tageskarte** (ganz oben, [Spec 043](../specs/043-tageskarte-vorschau/spec.md)): die aktuelle Tageskarte (`heute-T`, neueste Fassung; fehlt sie, die letzte mit Hinweis) so, wie der Server sie aus der Tilemap rendert, je Profil ein Bild: Playdate und Web (50×15), Rabbit R1 (30×17, orange) und PicPak (46×17, Farbe aus `PDC_PICPAK_THEME`), ganzzahlig vergrößert. Der Schalter **Raster** legt das Zellgitter (8×16) darüber; Zeigen oder Tippen auf eine Zelle nennt Spalte, Zeile, Tile-ID, Zelle, Stil (invertiert) und das Zeichen bzw. den Glyph. So könnt ihr, du und der Concierge, eine Stelle genau benennen. Die Ansicht bestellt nichts beim Concierge und speichert nichts; der Stempel „Stand HH:MM“ des Rahmens fehlt.
- **Tileset** (darunter, Nachtrag 02.12. zu Spec 043): alle 750 Zellen der Tilemap an ihrer Stelle in der Tabelle (50×15 zu 8×16), vom Server gerendert. Wähle die **Variante** (`mono`, `r1`, `picpak-rot`, `picpak-gelb`) und den **Stil** (normal, invertiert, Akzent, Akzentfläche, markiert, heute; bei `mono` und `r1` sehen die Stile 2–7 aus wie normal bzw. invertiert); daneben stehen Tinte und Papier des Stils. Der Schalter **Gitter** blendet das Zellgitter ein oder aus. Zeigen oder Tippen auf ein Tile nennt Spalte und Zeile in der Tabelle, die Tile-ID im gewählten Stil (dezimal und hex), die Zelle, den Stil, das Zeichen mit Schrift bzw. den Glyph-Namen und das HansDither-Tile (zum Bearbeiten). Das Bild ist mindestens doppelt vergrößert und liegt in einem eigenen Kasten, der am Telefon scrollt. Die Bilder hält der Dienst nur im Speicher, nichts auf Platte oder in der Datenbank.
- **Gerät anmelden**: (a) Das Gerät zeigt einen Code (Gerätecode-Kopplung, z. B. der Playdate, Abschnitt 6), du gibst ihn ein. (b) „Dieser Browser“: der Browser wird ein eigenes Web-Gerät (Schlüssel im Cookie). (c) Gerät mit Schlüssel: Der Schlüssel erscheint genau einmal, z. B. für eine Entwickler-`config.lua` des Playdate (`token = "pkd_…"`, `playdate/README.md`). Ein PicPak braucht statt Schlüssel den Namen seines Broker-Zugangs. Für die Brille G1 gibt es die Art „Even G1“ (Profil `g1-576x136`, Abschnitt 8). Für den Rabbit R1 gibt es die Art „Rabbit R1“ (Profil `r1-240x282`); beim Anlegen zeigt die Seite gleich den QR-Code für die Creation, im Browser erzeugt (Spec 035); Koppeln steht in der [Anleitung R1](anleitung-r1.md).
- **Matrix**: nur noch `heute` (Tageskarte, am Abend mit Abschluss) je Gerät; neue Geräte haben sie an, eine Vorlage „wie Gerät X“ überträgt nur diesen Schalter. Die Abendkarte (`abend`) gibt es seit [Spec 041](../specs/041-nur-heute/spec.md) nicht mehr: Beim ersten Start nach dem Einspielen entfernt der Dienst einmalig ihre Schalter, setzt den Abschluss der Rahmen auf `heute` und nimmt noch angezeigte Abendkarten von den Geräten; die alten Karten löscht das nächste Aufräumen. Je Gerät die maximale Vertraulichkeit, je Quelle die Vorgabe.
- **Overlays** (eingeklappt, nur Anzeige): Alle anderen Karten, also `antwort`, `frage`, `eingang` (Quittungen, nur ans Herkunftsgerät, [Spec 025](../specs/025-quittung-am-geraet/spec.md)), `erinnerung`, `quota`, `test` und neue Typen einer Rolle, erscheinen bei Web, Playdate und R1 als Fenster über der Übersicht ([Spec 033](../specs/033-eine-ansicht/spec.md)) und sind dort immer an. Der Bilderrahmen bekommt sie nie. Ausschalten geht nicht mehr; ein Gerät, das gar nichts bekommen soll, sperrst du.
- **Spalte „Format“** (Spec 042): welches Format das Gerät zuletzt abgerufen hat. `tiles-1` = Tile-Raster (z. B. Playdate ab Version 0.5), **`alt`** = bisheriges Karten-JSON (ältere Playdate-Builds, Web und R1 bis zu ihrer Umstellung), `–` = noch nie abgerufen, „Bild“ beim Bilderrahmen. Solange irgendwo `alt` steht, bleibt das alte Format an; abgeschaltet wird es erst, wenn kein Gerät mehr `alt` zeigt und du zustimmst.
- **Verlauf**: je Gerät, was es gerade hat (je Karte die letzte Zustellung), mit Vorschau, auch zurückgehaltene Karten mit Grund. Die Vorschau ist ein **Bild vom Server**, gerendert aus dem Tile-Raster im Profil des Geräts (wie es das Gerät mit Tiles zeigt); einen Renderer im Browser braucht die Seite nicht mehr. Beim Bilderrahmen zeigt die Vorschau das zuletzt gelieferte Bild, ältere rendert sie aus der Fassung neu (ohne „Stand HH:MM“).
- **Aufbewahrung** (ADR 79): Der Kartenverteiler hortet nichts und speichert keine Bilder. Je Karte bleibt nur die aktuelle Fassung (ältere gehen schon beim Anlegen der neuen), von der Tageskarte nur die letzte, Fenster bis sie zugestellt und beantwortet sind, höchstens 24 Stunden; je Gerät und Karte nur die letzte Zustellung. Was ein Bilderrahmen gerade zeigt, bleibt, bis er weiterblättert. Aufgeräumt wird beim Anlegen und alle 15 Minuten; im Protokoll steht je Lauf `aufgeraeumt` mit den Zahlen. Das Archiv ist allein das Tagebuch des Concierge.
- **Testkarte** an ein einzelnes Gerät.
- **Abruf-Schlüssel** (nur Bilderrahmen, nur im Tailnet): „Abruf-Schlüssel ausstellen“ zeigt einmal einen Schlüssel `pkd_…`, mit dem der PikPakFeeder das Bild des Rahmens abholt (Abschnitt 7). Neu ausstellen ersetzt den alten sofort, Sperren wirkt sofort. Die Zeile des Rahmens zeigt den letzten Abruf.

## 3. Umschalten (nur durch dich)

| Schalter | Datei | Wirkung |
| --- | --- | --- |
| `PDC_KARTEN_MODE=karten` | `/etc/pocket-concierge/server.env` | alle Geräte über den Kartenverteiler; das gemeinsame Token gilt nur noch als „Playdate (Bestand)“ und lässt sich sperren |
| `POCKET_CONCIERGE_KARTEN_PICPAK=upload` | `/etc/pocket-concierge/pocket-concierge.env` | der Kartenverteiler lädt auf den Rahmen hoch (Identität `dienst:pocket-karten`, braucht eine Freigabe auf `/broker/`), `pocket-frame-push` wird abgeschaltet |
| `POCKET_CONCIERGE_KARTEN_PICPAK=pull` | `/etc/pocket-concierge/pocket-concierge.env` | der Rahmen holt sein Bild selbst über den PikPakFeeder ab (Spec 039), kein Upload, `pocket-frame-push` aus (Abschnitt 7) |
| `POCKET_CONCIERGE_KARTEN=0` | `/etc/pocket-concierge/pocket-concierge.env` | Kartenverteiler aus |

Danach jeweils `sudo pocket-update`. Empfohlene Reihenfolge: Playdate und Browser neu koppeln → Matrix prüfen → `PDC_KARTEN_MODE=karten` → „Playdate (Bestand)“ sperren → PicPak-Freigabe für `dienst:pocket-karten` erteilen → `POCKET_CONCIERGE_KARTEN_PICPAK=upload` → alte Freigabe von `dienst:pocket-frame-push` entziehen.

### Karte bei Abruf (Spec 039)

Der Kartenverteiler prüft die Tageskarte, **wenn sich ein Gerät meldet** (Playdate holt `/inbox`, Web und R1 verbinden sich, der Rahmen holt sein Bild); einen Zeitplan dafür gibt es nicht. Phase, vergangene Termine und „Gerade dran“ rechnet er selbst nach; fehlt Inhalt, bekommt der Concierge **einen** Auftrag je Anlass: Tageskarte `heute-T` (einmal am Tag), „Abschluss für heute-T“ ab 19:00 (einmal am Tag, solange die Karte kein `done`/`postponed` trägt; Spec 041), „Termine nachfüllen“ (höchstens stündlich, wenn alle Termine vorbei sind, aber `more > 0`). Einstellbar mit `PKK_AUFFRISCHEN` (Standard `heute=heute-{T},abschluss=heute-{T}@19:00`; ein alter Eintrag `abend=abend-{T}@…` gilt als `abschluss=heute-{T}@…`; beim Rahmen mit Abschluss im Profil gilt die letzte Zeit seines Zeitplans) und `PKK_TERMIN_DAUER_MIN` (60).

## 4. Für Rollen

```bash
pocket-card --job <id> --typ heute karte.json        # Tageskarte (abends mit Abschluss): Geräte nach Matrix
pocket-card --job <id> --typ notiz --vertraulich -   # Overlay: alle interaktiven Geräte mit Freigabe „vertraulich“
```

Die Rolle erkennt der Kartenverteiler selbst. Antworten von Geräten (Auswahl, Abhaken) gehen an die Rolle, die die Karte geliefert hat: an den Concierge wie bisher als Auftrag, an andere Rollen per Inbox. Keine Zugangsdaten in Karten.

**Fenster an Geräten** (Spec 045): Interaktive Geräte bekommen außer der Tageskarte nur Fenster der Typen aus `PKK_GERAETE_FENSTER` (Standard `eingang test`: Quittung und Testkarte; `*` = alle). Weggeklickte oder beantwortete Fenster kommen auf diesem Gerät nie wieder.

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

4. In der **Matrix** ist beim neuen Gerät `heute` schon an, Antworten, Fragen, Quittungen und Erinnerungen kommen als Fenster von selbst. Freigabe je nach Wunsch `offen` oder `vertraulich`.
5. **Prüfen**: Auf `/karten/` steht das Gerät nach dem ersten Abruf als online, in der Spalte „Format“ mit `tiles-1`. Die Tageskarte erscheint im vollen Layout wie im Web: Datumsblock, Woche, 3 Termine, 3 To-dos, „Gerade dran“. ▲ ▼ oder die Kurbel wandern durch die To-dos (invertiert, läuft um), **A hakt direkt ab** (Kästchen sofort „vorgemerkt“), ein zweites A macht es wieder offen. Antworten und Fragen erscheinen als Fenster über der Tageskarte; ▲ ▼ wählt eine Antwortzeile, A sendet sie, B kurz schließt das Fenster. B halten startet ab App 0.6 die Aufnahme, B noch einmal beendet sie (Spec 047). Eine **Testkarte** an das Gerät zeigt, ob die Zustellung klappt.

**Version 0.5 zeichnet Tiles** (Spec 042): Die App setzt nur noch Tiles aus der Tilemap `pocket`, die im Build steckt. **Rückfall:** Antwortet der Server ohne Tile-Format (Server vor Spec 042), zeigt die App die Karten wie bis 0.4: Tageskarte als vereinfachte Liste, A öffnet „Aktionen“, A hakt ab. Nach `sudo pocket-update` auf dem Server holt die App ihren Stapel neu und zeichnet Tiles. Ältere Builds (bis 0.4) laufen unverändert weiter, bekommen aber nie Tiles: neues ZIP laden (Schritt 1) und Schritt 2 wiederholen.
6. **Gemeinsames Token sperren**, wenn kein anderes Gerät es mehr nutzt: erst `PDC_KARTEN_MODE=karten` (Abschnitt 3), dann auf `/karten/` „Playdate (Bestand)“ sperren. Im Modus `parallel` gilt `PDC_TOKEN` am Server weiter, unabhängig vom Bestandsgerät.

Sperren des Geräts auf `/karten/` wirkt binnen 5 s (`401`; der Playdate zeigt „Schlüssel ungültig“). Im **Systemmenü** der App (Menü-Taste) gibt es „Neu koppeln“ (neuer Code, Adresse bleibt) und „Server ändern“ (Adresse neu eingeben). Beides löscht Schlüssel und Karten auf dem Gerät; nicht gesendete Aufnahmen bleiben im Puffer.

| Anzeige am Playdate | Ursache |
| --- | --- |
| „Server kennt die Kopplung nicht (404)“ | Kopplung von außen nicht freigeschaltet (Schalter oben) oder falsche Adresse |
| „Zu viele Kopplungen (429)“ | Bremse: höchstens 5 offene bzw. 10 Kopplungen je Stunde; später erneut |
| „Keine Verbindung: …“ | Kein WLAN, Netzwerk nicht erlaubt (Einstellungen des Playdate) oder Server nicht erreichbar |

## 7. Bilderrahmen holt sein Bild selbst (Spec 039)

Statt nach Zeitplan hochzuladen, fragt der PikPakFeeder bei jedem Aufwachen des Rahmens `GET https://<eingang>/geraet/v1/picpak/bild` ab ([Vertrag](../specs/039-karte-bei-abruf/contracts/picpak-pull.md)). Umstellen ohne Ausfall:

1. Einspielen (`sudo pocket-update`). Standard bleibt `schatten`, `pocket-frame-push` lädt weiter hoch.
2. Geräte von außen erlauben, falls noch nicht geschehen: `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` (`pocket-concierge.env`) und `PDC_PUBLIC_DEVICES=1` (`server.env`), dann `sudo pocket-update`. Der Bild-Pfad ist danach von außen erreichbar, nur mit Abruf-Schlüssel, höchstens 6 Anfragen je Minute.
3. Auf `/karten/` (im Tailnet) beim Rahmen „Abruf-Schlüssel ausstellen“.
4. Im PikPakFeeder beim Rahmen unter „Externe Quelle“ die URL und den Schlüssel eintragen und „Quelle testen“: erwartet 200 oder 304 (204 heißt: noch keine Tageskarte).
5. Ab jetzt holt der Feeder bei jedem Kontakt ab; der Upload läuft parallel weiter, beide schreiben dasselbe Bild.
6. `POCKET_CONCIERGE_KARTEN_PICPAK=pull` setzen, `sudo pocket-update`: Upload aus, `pocket-frame-push` aus.
7. Optional: Push-Zugang des Rahmens im Broker und den Upload-Schlüssel im Feeder widerrufen.

**Rückweg:** alten Wert (`schatten` oder `upload`) setzen und `sudo pocket-update`; der Upload läuft sofort wieder. Die Quelle im Feeder kann bleiben.

**Was der Rahmen zeigt:** die Tageskarte in der Ansicht der Abrufzeit (erste Zeit des Zeitplans „morgen“, sonst „mittag“), ab der letzten Zeit (Standard 19:00) als Abschluss die Tageskarte in Phase abend (Spec 041); schläft der Rahmen danach bis zum nächsten Morgen (nächste Weckzeit nach 05:30), kommt der Abschluss schon ab 17 Uhr. Gleicher Inhalt → 304, der Rahmen behält sein Bild. `pocket-status` zeigt „letzter Abruf“ je Rahmen und warnt nach 3 h ohne Abruf zwischen erster und letzter Zeit.

## 8. Even Realities G1 (Spec 050)

Die Brille G1 bekommt Karten über eine eigene **Begleit-App auf dem Telefon** (eigenes Repo). Die App holt Hüllen mit Tile-Raster, setzt daraus ein Bild 576×136 in 1 Bit zusammen und schickt es per Bluetooth an die Brille. Der Server rendert dafür das Profil `g1-576x136`: 72×8 Zellen zu 8×16 sichtbar, Tageskarte zwei Seiten hoch.

**Koppeln:** Auf `/karten/` unter **Gerät anmelden** die Art „Even G1“ wählen: entweder mit dem Code, den die App zeigt (Gerätecode-Kopplung wie beim Playdate, Abschnitt 6), oder als „Gerät mit Schlüssel“; der Schlüssel `pkd_…` erscheint genau einmal und gehört in die App. Ist das Telefon nicht im Tailnet, gelten die Schalter für den öffentlichen Eingang aus Abschnitt 6. In der Matrix ist `heute` an, Fenster wie bei den anderen interaktiven Geräten (`PKK_GERAETE_FENSTER`).

**Was die Brille zeigt:** Seite 1 Datum, Stempel, Thema und Phase in einer Zeile, darunter „Gerade dran“ als ein Satz, drei Termine (beim nächsten ist die Uhrzeit hell hinterlegt) und drei To-dos. Seite 2 die Woche, weitere Termine und To-dos und die Statuszeile. Fragen und Antworten kommen als Fenster über die volle Breite mit einer Zeile „Zurück“. Die Vorschau „Tageskarte“ auf `/karten/` zeigt beide Seiten untereinander (in `mono`, also schwarz auf weiß statt grün auf schwarz).

### Gegenstück: was die G1-App tun muss

- **Abruf:** `GET /inbox?since=<seq>` oder `GET /events?since=<seq>&format=tiles-1` (SSE) mit `X-Token: pkd_…` und `X-PDC-Format: tiles-1`. Fehlt der Antwortkopf `X-PDC-Format: tiles-1`, ist der Server zu alt. Hüllen, `bestand`, Interaktion (`POST /interaction`, 410 = verwerfen) und Kopplung (`/geraet/v1/kopplung[/abholen]`) wie im Vertrag `specs/042-tilemap-raster/contracts/tile-raster.md` § 2 und § 3 und `specs/023-kartenverteiler/contracts/geraete-api.md`.
- **Profil:** kommt aus dem Geräteeintrag (`geraete.profil` = `g1-576x136`), die App schickt keins. Raster ist 72 Zellen breit; die App prüft `r.w == 72`.
- **Zeichnen:** Tilemap `assets/tilemap/pocket-table-8-16.png` mit `assets/tilemap/pocket.json` in die App übernehmen (Zelle `n` = Feld `n − 1` der Tabelle 50×15 zu 8×16, Vertrag § 1). Jede Zelle des Rasters an `(x·8, 4 + y·16)` setzen; gesetzte Pixel der Zelle **leuchten**, bei Bit 12 (`id & 0x1000`) ist die Zelle invertiert (Variante `mono`: Tinte = leuchtend, Papier = dunkel). Daraus ein BMP 576×136 in 1 Bit für die Brille.
- **Blättern:** 8 Zeilen sind sichtbar. Ist `r.h` größer (Tageskarte 16, lange Fenster), zeigt die App Seite für Seite (Zeilen 0–7, 8–15, …) und blättert mit links/rechts bzw. Wischen; bei Fenstern bleiben die Zeilen aus `fix` (`[oben, unten]`) stehen.
- **Fokus und Aktion:** Fokusziele `f` wie in § 2: Der fokussierte Bereich wird mit `id ^ 0x1000` gezeichnet, Tippen sendet `a` (bzw. `close`) und setzt die Vormerkung `p`. Die Fokusreihenfolge ist die von `f`; der Fokus liegt immer auf der gezeigten Seite.
- **Status:** eigener Text (z. B. „Offline“) nur über die Schrift-Glyphs aus `pocket.json` im Feld `st`.

## 9. Weitere App: Datenpakete (Spec 054)

Eine weitere Playdate-App (oder ein anderes Gerät) kann statische Dateien vom Server holen, etwa eine Karte als JSON und viele kleine Texte, die ein Build auf deinem Server erzeugt. Sie koppelt sich wie der Playdate per Gerätecode, bekommt aber **keine Karten**: Art „Weitere App (nur Datenpakete)“ (`app`), in der Matrix ist alles aus, Fenster gibt es nicht. Vertrag für Entwickler der App: [`specs/054-datenpakete/contracts/datenpakete.md`](../specs/054-datenpakete/contracts/datenpakete.md).

**Paket freigeben** (nur am Server, nie im Repo): in `/etc/pocket-concierge/server.env`

```bash
# Name ([a-z0-9-], höchstens 32 Zeichen) = absolutes Verzeichnis; mehrere mit ;
PDC_PAKETE="welt=/pfad/zum/build/ausgabe;texte=/pfad/zu/texten"
# Arten, die Pakete holen dürfen (Standard app)
#PDC_PAKETE_ARTEN=app
```

danach `sudo systemctl restart pocket-server`. Ohne `PDC_PAKETE` ist die Funktion aus (404). Ausgeliefert werden nur reguläre Dateien mit den Endungen `.json`, `.txt`, `.png`, `.pdi` und `.bin` bis 2 MB, die (auch nach Auflösen von Symlinks) im Verzeichnis liegen; versteckte Dateien und Ordner (`.…`) nie. Das Verzeichnis muss für die Kennung von pocket-server lesbar sein und darf selbst ein Symlink sein (z. B. auf den jeweils neuesten Build).

**Koppeln:** In der App den Gerätecode anzeigen lassen, auf `/karten/` unter **Gerät anmelden → Code vom Gerät** den Code eingeben und als Art „Weitere App (nur Datenpakete)“ wählen (die App fragt schon mit Art `app` an; was du hier wählst, gilt). Alternativ „Gerät mit Schlüssel oder Bilderrahmen“ mit dieser Art; der Schlüssel `pkd_…` erscheint genau einmal. Ist das Gerät nicht im Tailnet (der Playdate kann kein Tailscale), gelten die Schalter für den öffentlichen Eingang aus Abschnitt 6 (`POCKET_FRONTDOOR_GERAETE_PUBLIC=1`, `PDC_PUBLIC_DEVICES=1`, dann `sudo pocket-update`); danach ist `/geraet/v1/paket/` von außen erreichbar, nur GET und HEAD, nur mit Geräteschlüssel einer erlaubten Art und mit der Bremse der Geräte-API.

**Prüfen:** `curl -H "X-Token: pkd_…" https://<eingang>/geraet/v1/paket/welt/<datei>` liefert die Datei mit `ETag`; derselbe Aufruf mit `-H 'If-None-Match: "<etag>"'` liefert 304. 401 heißt Schlüssel fehlt, ist falsch oder gesperrt, 403 Art nicht in `PDC_PAKETE_ARTEN`, 404 Paket oder Datei unbekannt bzw. Funktion aus. Sperren des Geräts auf `/karten/` wirkt binnen 5 s.

