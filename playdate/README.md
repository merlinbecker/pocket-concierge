# Playdate-App „Pocket Concierge“

Dünner Client für Karten, Aktionen und Diktat (Lua, Playdate SDK 3.x). Alle Logik liegt auf dem Server; die App zeichnet nur Tile-Raster ([Spec 042](../specs/042-tilemap-raster/spec.md), [Vertrag](../specs/042-tilemap-raster/contracts/tile-raster.md)), nimmt Sprache auf und lädt sie in Stücken hoch.

## Tile-Raster (ab Version 0.5)

- Die App ruft `/inbox` mit `X-PDC-Format: tiles-1` ab und bekommt Hüllen `{id, key, job, ansicht, r}`. Sie zeichnet jedes Raster mit `gfx.tilemap` aus der Tilemap `pocket` (Zellen 8×16, Bit 12 = invertiert über eine zweite, beim Start invertierte Hälfte der Bildtabelle).
- **Ansicht**: Die Tageskarte ist die Basis, alle anderen Karten liegen als Fenster darüber, älteste zuerst (Spec 033).
- **Bedienung**: ▲ ▼ oder Kurbel wählen ein Fokusziel und laufen um, hohe Fenster scrollen zeilenweise. A hakt ab, macht wieder offen oder wählt; die Vormerkung erscheint sofort, auch offline. B kurz schließt das oberste Fenster.
- **Diktat (ab 0.6, [Spec 047](../specs/047-playdate-aufnahme/spec.md))**: B halten (0,4 s) startet die Aufnahme. Sie läuft nach dem Loslassen weiter; ein Fenster „Aufnahme“ zeigt Sekunden, Höchstdauer und einen Pegelbalken (nur Tiles der Tilemap). B noch einmal beendet sie und stellt sie in den Puffer; nach der Höchstdauer (30 s) endet sie von selbst. A nimmt nicht mehr auf.
- **Upload**: Die Aufnahme geht am Stück in einer Anfrage (`PUT /rec/{id}/chunk/0`, bis 512 KB, dann `done`) über eine wiederverwendete Verbindung (Keep-alive); alte Puffer-Einträge mit 8- oder 32-KB-Chunks laden wie gespeichert, ein alter Server mit 413 bekommt 32-KB-Chunks. Solange eine Aufnahme senden will, fragt die App nicht nach Karten, in der Pause nach einem Fehler höchstens alle 25 s. Datei und Eintrag bleiben auf dem Gerät, bis der Server das `done` bestätigt; Fehlschläge wiederholt die App mit wachsender Pause, auch nach einem Neustart, und beim Start rettet sie liegengebliebene Aufnahmen.
- **Fenster „Senden“**: Nach der Aufnahme zeigt dasselbe Fenster „verbinde …“, „sende 220 KB … 4 s“ (laufender Block, kein Prozentwert: das SDK meldet mit `getProgress` nur die Antwort), „warte auf Bestätigung …“ und „bestätigt“ bzw. „wird später gesendet“. Liefert `getProgress` auf dem Gerät doch einen Upload-Fortschritt, wird daraus ein echter Balken. B schließt das Fenster, gesendet wird weiter. Die Dauer geht als Diagnose `client` (`codec`, `grund`, `up_ms`, `req`, `kbps`, `conn_ms`, `weg`, `post_ms`; ab 0.7 ohne `kb` und `fails`) im `done` mit und steht im Journal von pocket-server.
- **Netz ab 0.6.1 ([Spec 048](../specs/048-playdate-netz/spec.md))**: Lesezeit 30 s statt der SDK-Vorgabe 1 s (sonst endete eine Anfrage mit Status 0, obwohl der Server 200 schickte). Pause nach Fehlern höchstens 20 s, vorher WLAN wieder an. Neueste Aufnahme zuerst; alte Puffer-Einträge mit 8-KB-Chunks schicken den ganzen Rest in einem Chunk. Alle offenen Aufnahmen gehen über eine gehaltene Verbindung, danach bleibt sie 60 s offen. Während der Aufnahme baut die App die Verbindung schon auf und hält sie warm (alle 20 s `GET /rec/probe?n=0`). Fehlschläge meldet sie höchstens einmal je Minute an `/rec/diag`.
- **Netztest** (Systemmenü): misst WLAN-Aufbau, HTTP-Aufbau auf frischer Verbindung, `PUT /rec/probe` mit 8, 32 und 128 KB auf der warmen Verbindung, `GET` 64 KB und die TCP-API mit 32 und 128 KB. Das Fenster zeigt Aufbau in ms und KB/s, auch netto ohne festen Aufwand je Anfrage; die Werte gehen als zwei Zeilen „Netz-Diagnose“ ins Journal.
- **Upload über TCP** (Standard aus): Im Ergebnis des Netztests schaltet A den Weg um (das Systemmenü erlaubt nur drei eigene Einträge). Über die TCP-API zeigt das Fenster „Senden“ einen echten Balken. TLS über die TCP-API ist kaum dokumentiert: erst nach einem Netztest auf dem Gerät nutzen; klappt der Aufbau nicht, geht die Aufnahme über HTTP.
- **Opus (ab 0.7, [Spec 049](../specs/049-playdate-opus/spec.md))**: Die App hat einen C-Teil (`kern/c/`, gemischtes Lua- und C-Projekt). Er nimmt über den Mikrofon-Callback des SDK auf, rechnet auf 16 kHz herunter, passt den Pegel an (AGC: Ziel −20 dBFS, höchstens +24 dB, Rauschsperre, weicher Limiter; der Balken zeigt den Pegel danach) und kodiert live mit Opus (SILK, Wideband, 12 kbit/s) nach `rec/<id>.raw` im Format PDOP. Höchstdauer 2 Minuten; Töne: Start mit B hoch, nach jeder Minute, Ende mit B tief, Schluss bei 2 Minuten tiefer und länger; dann endet die Aufnahme von selbst und geht wie bisher in einer Anfrage hoch (`done` mit `format: "opus"`, `rate: 16000`). 25 s sind etwa 33 KB, 2 Minuten etwa 160 KB.
- **Rückfall auf PCM** nur bei einem echten Fehler: C-Teil fehlt (`kein_c`), Encoder bzw. Mikrofon startet nicht (`init`), Encoder scheitert während der Aufnahme (`lauf`, der Rest steht als PCM-Pakete in derselben Datei) oder die Absturzmarke ist gesetzt (`crash`). Dann gilt der Weg von 0.6 (30 s), mit Normalisierung auf etwa −3 dBFS Spitze (höchstens ×8). Nie still: Das `done` trägt im `client` `codec` (`opus`/`pcm`) und bei pcm `grund`; das Fenster und die Statuszeile zeigen „ohne Opus gesendet“.
- **Absturzmarke**: Vor dem Start des Encoders steht die Aufnahme-ID im Datastore `opusrec`, nach sauberem Ende nicht mehr. Findet die App sie beim Start, schickt sie einmal `/rec/diag` mit `why: "crash"`, `stage: "opus"` (wartet offline im Datastore) und lässt den C-Encoder aus, bis sich Version oder buildNumber ändern. Die halbe Opus-Datei geht trotzdem hoch. Den Absturzbericht des Systems kann ein Spiel nicht lesen.
- **C-Netztest**: `Opus.netTest(bytes)` misst über die C-API (TCP) Aufbau und Übertragung eines `PUT /rec/probe` getrennt und meldet `/rec/diag` mit `why: "netztest_c"`, `c_conn`, `c_send`, `c_resp`, `c_kbps`, `c_bytes`, `c_status`. Der Netztest im Systemmenü ruft ihn als letzten Schritt auf (128 KB) und zeigt das Ergebnis mit an.
- **Eigener Text** (Status in der Fußzeile, Leerlauf, Kopplung) entsteht nur aus den Schrift-Glyphs der Tilemap.
- **Alter Server**: Antwortet der Server ohne den Kopf `X-PDC-Format: tiles-1`, zeigt die App die Karten wie bis 0.4 mit `renderer.lua` (Rückfall bis Paket G). Stellt der Server um, verwirft die App den Kartenstapel und holt ihn neu. Lädt die Tilemap nicht, zeigt die Kopplung ihren Code ebenfalls über `renderer.lua`.
- **Noch offen**: Die Hand-Probe auf echtem Gerät (Tageskarte, Abhaken mit Vormerkung, Fenster mit Auswahl; Spec 042, SC-005). Bis dahin gilt das Zeichnen mit `gfx.tilemap` und das Lesen der Antwortköpfe als ungeprüft.
- **Tilemap im Build**: Die CI kopiert `assets/tilemap/pocket-table-8-16.png` nach `source/images/` und `assets/tilemap/pocket.json` nach `source/`. Im Repo liegt keine Kopie unter `playdate/`.

## Bauen: in der CI, nicht lokal

Der Workflow [`pdx-build.yml`](../.github/workflows/pdx-build.yml) baut die App bei jedem Push, der `playdate/` oder den Workflow ändert ([Spec 037](../specs/037-playdate-build-kopplung/spec.md)):

- Artefakt `PocketConcierge-<sha7>.pdx.zip` (Seite des Laufs unter *Artifacts*, 30 Tage) mit dem Ordner `Pocket Concierge.pdx/`.
- Bei einem Tag `playdate-v<version>` (z. B. `playdate-v0.3`) hängt dasselbe ZIP am Release zum Tag.
- Das SDK wird je Lauf von Panic geladen und per SHA-256 geprüft; es landet nie im Artefakt (SDK-Lizenz). PRs aus Forks bauen nicht.
- **C-Teil** (ab 0.7): `make -C playdate/kern/c device-elf` mit `arm-none-eabi-gcc` und `C_API/buildsupport/common.mk` des SDK; die CI kopiert `build/pdex.elf` nach `source/`, `pdc` legt `pdex.bin` ins pdx. libopus 1.5.2 lädt die CI je Lauf als gepinntes Tarball (SHA-256 im Workflow) nach `kern/c/third_party/` (nicht im Repo); Lizenz (BSD-3-Clause): [docs/third-party/libopus.md](../docs/third-party/libopus.md). Der Job „Opus unter Linux“ baut denselben Kern mit gcc (`kern/c/test/`) und prüft ihn an einer deutschen Sprachprobe (espeak-ng): Dauer, Spektralmaß, Rechenzeit, Speicher. Größen und Messwerte stehen in der Zusammenfassung des Laufs.

Das Repo ist öffentlich, also auch das ZIP: Es enthält **keine Serveradresse und keinen Schlüssel**.

## Aufs Gerät und koppeln

Kurz: ZIP auf play.date/account/sideload hochladen, am Playdate unter Einstellungen → Spiele installieren, öffnen, Serveradresse eingeben, Code auf `/karten/` bestätigen. Ausführlich: [Anleitung Kartenverteiler, Abschnitt 6](../docs/anleitung-karten.md#6-playdate-installieren-und-koppeln-spec-037).

- **Serveradresse**: `host` oder `host:port`, Standard https (Port 443). Für den POC im LAN `http://` davor, z. B. `http://192.168.1.20:8000`. Ohne Pfad.
- **Kopplung**: Die App holt einen Code (`POST /geraet/v1/kopplung`), zeigt ihn groß und fragt im genannten Abstand nach (`/geraet/v1/kopplung/abholen`), bis du ihn auf `/karten/` bestätigt hast. Läuft der Code ab, kommt ein neuer.
- **Gespeichert** wird beides im Spielspeicher (`playdate.datastore`, Datei `settings`), sonst nirgends.
- **Systemmenü**: „Neu koppeln“ löscht Schlüssel und Karten und zeigt einen neuen Code; „Server ändern“ löscht auch die Adresse. Noch nicht gesendete Aufnahmen bleiben im Puffer. „Netztest“ misst die Verbindung (siehe oben).
- **Netzwerk**: Beim ersten Zugriff auf einen Server fragt der Playdate, ob die App ins Netz darf. Abgelehnt: In den Einstellungen des Geräts freigeben und in der App A drücken.
- **Erreichbarkeit**: Der Playdate kann kein Tailscale. Steht der Server im Netz, erreicht er ihn nur über den öffentlichen Eingang mit beiden Schaltern für Geräte von außen (`POCKET_FRONTDOOR_GERAETE_PUBLIC=1`, `PDC_PUBLIC_DEVICES=1`, ADR 66 und 72).

## Für Entwickler: `config.lua` (optional)

Wer selbst mit dem SDK baut, kann [`config.example.lua`](config.example.lua) nach `source/config.lua` kopieren (wird nie eingecheckt). `pdc` kompiliert sie, weil sie nicht importiert wird, zu einer eigenen `config.pdz`; `settings.lua` lädt sie beim Start mit `playdate.file.run` und `pcall`. Ihre Werte gehen vor dem Spielspeicher; mit `token` entfällt die Kopplung. Fehlt die Datei, startet die App normal. Die CI prüft beides: Build ohne `config.lua`, Wegwerf-Build mit `config.lua` (erzeugt `config.pdz`), und dass das Artefakt keine `config.pdz` enthält.

```bash
cp playdate/config.example.lua playdate/source/config.lua   # anpassen
mkdir -p playdate/source/images                              # Tilemap wie in der CI
cp assets/tilemap/pocket-table-8-16.png playdate/source/images/
cp assets/tilemap/pocket.json playdate/source/
pdc playdate/source "Pocket Concierge.pdx"
```

## Dateien

Seit Spec 053 liegen alle Teile ohne Bezug zur Darstellung im Kern `kern/` (eigene Beschreibung: [kern/README.md](kern/README.md)); eine zweite Playdate-App kann ihn mit eigener Konfiguration nutzen. Verhalten und Version (0.7.0) sind gleich geblieben.

Der Kern ist ein Git-Submodul: `playdate/kern` zeigt auf einen festen Commit des öffentlichen Repos [playdate-kern](https://github.com/merlinbecker/playdate-kern), das ihn mit eigener CI baut und testet. Beim Klonen mitholen, sonst ist `kern/` leer und `source/kern` zeigt ins Leere:

```bash
git clone --recursive https://github.com/merlinbecker/pocket-concierge.git
# in einem bestehenden Klon
git submodule update --init
```

Stand des Kerns anheben (bewusst, mit eigenem Commit; danach `pytest -q playdate/tests` und die CI „Playdate build“):

```bash
git -C playdate/kern fetch origin
git -C playdate/kern checkout <commit oder origin/main>
git add playdate/kern
git commit -m "Playdate-Kern auf <kurz-sha> angehoben"
```

Änderungen am Kern selbst entstehen im Repo playdate-kern (eigene Specs) und kommen erst über so einen Commit hierher.


| Datei | Aufgabe |
| --- | --- |
| `source/main.lua` | Ablauf, Tasten, Kurbel, Systemmenü |
| `source/kernsetup.lua` | Konfiguration des Kerns für diese App (`Kern.setup`: Texte, Endpunkte, Datastore, Haken) |
| `source/kern` | symbolischer Link auf `../kern/lua` (Import `kern/…`) |
| `kern/lua/settings.lua` | Vorgaben, Spielspeicher, Adresse prüfen, Entwickler-Overlay |
| `kern/lua/pairing.lua` | Adresseingabe und Gerätecode-Kopplung |
| `kern/lua/net.lua` | eine HTTP-Anfrage gleichzeitig, Verbindung mit Keep-alive wiederverwenden und halten, Lesezeit, Vorwärmen, Netzwerk-Erlaubnis, `401` |
| `kern/lua/nettcp.lua` | HTTP/1.1 über die TCP-API mit echtem Fortschritt (Upload über TCP, Netztest) |
| `kern/lua/netztest.lua` | Netztest aus dem Systemmenü, Diagnose an `/rec/diag` |
| `source/inbox.lua` | Karten abholen |
| `kern/lua/outbox.lua` | Puffer für Aufnahmen und Interaktionen |
| `source/tiles.lua` | Tilemap laden, Raster mit `gfx.tilemap` zeichnen, Text aus Schrift-Glyphs |
| `source/view.lua` | Basis plus Fenster, Fokus, Aktivieren mit Vormerkung, Scrollen |
| `kern/lua/recorder.lua` | Aufnahme (Opus über `opusrec`, sonst PCM), Pegel, Töne, Downsampling (Mittelwert je 5 Samples) |
| `kern/lua/opus.lua` | Opus nutzbar?, Absturzmarke, Berichte an `/rec/diag`, C-Netztest |
| `kern/c/opusrec_pd.c` | C-Teil: Lua-Tabelle `opusrec`, Mikrofon-Callback, Datei, C-Netztest |
| `kern/c/opusrec_core.c` | Ring, Tiefpass und 16 kHz, Opus-Encoder, Format PDOP (auch im Linux-Prüfstand `kern/c/test/`) |
| `source/renderer.lua` | Rückfall für alte Server (Karten-JSON, Systemschrift), entfällt mit Paket G |

## Tests

`pytest -q playdate/tests` lädt die Lua-Dateien headless in Lua 5.4 ([lupa](https://pypi.org/project/lupa/), ohne lupa nur die Grep-Prüfung) mit einer Attrappe der Playdate-API und zeichnet die Golden-Raster aus `server/tileraster/tests/golden/`. Die CI führt sie vor `pdc` aus. Gegen einen laufenden Server prüft `python3 tools/fake_playdate.py --format tiles-1 --text "Hallo"` die Hüllen.

Netzwerk und Mikrofon gelten erst nach einem Test auf echter Hardware als bestätigt.
