# Research: Kartenprofil „picpak-400x300“

## 1. Rendern auf dem Server: Pillow oder render.js headless über node?

- **Entscheidung**: Python-Nachbau des Renderers für dieses Profil (`server/picpak.py`), Pillow nur zum Laden der Bildtabellen und zum Schreiben des 1-Bit-PNG. Parität über Referenzbilder, die beide Renderer exakt treffen müssen.
- **Begründung**:
  - `render.js` zeichnet auf ein Canvas. node hat kein Canvas; headless bräuchte es `node-canvas` (native Abhängigkeit mit Cairo) oder einen Browser (Chromium, Hunderte MB). Beides ist schwerer als Pillow und nicht freigegeben.
  - Eine eigene Canvas-Nachbildung in node ginge (die Tests haben schon eine), aber dann hinge der Dienst `pocket-server` an einer node-Laufzeit. Der Host richtet node nicht für den Server ein (es liegt nur im Home einzelner Rollen), `setup-host.sh` müsste es installieren, und jeder Abruf startete einen node-Prozess.
  - Das Profil nutzt nur ganzzahlige Rechtecke, Tiles und Glyphen aus Bitmaps, keine Bögen, keine Glättung. Das lässt sich in Python exakt nachbauen (rund 400 Zeilen), läuft im vorhandenen Prozess und ist schnell (wenige Millisekunden je Bild).
  - Pillow schreibt echte 1-Bit-PNGs (Modus `1`), ohne Dithering, wenn man direkt in Modus `1` zeichnet.
- **Preis**: Zwei Renderer für dasselbe Layout. Dagegen hilft der Paritätstest (Punkt 2); Risiko in arc42 Kapitel 11.
- **Verworfen**: node mit `node-canvas` (native Abhängigkeit, Cairo, Antialiasing beim Text muss abgeschaltet werden); Chromium headless (Größe, Startzeit, Angriffsfläche); Pillow `ImageDraw.text` mit TrueType-Schrift (andere Glyphen als die Bitmapschrift, Antialiasing).

## 2. Paritätstest

- **Entscheidung**: Referenzbilder unter `server/tests/fixtures/picpak/`: je Beispielkarte eine `.json` (so, wie der Server sie speichert, mit `day.cal`) und ein `.png` (400×300, 1 Bit). `pytest` rendert mit Python und vergleicht Pixel für Pixel. Der node-Test rendert dieselben Karten mit `render.js` auf einer pixelgenauen Canvas-Nachbildung (Rechtecke, Bildkopien mit Ausschnitt, Clip-Rechteck, Rahmen-Rechteck) und vergleicht ebenfalls mit dem PNG. Stimmen beide mit dem Referenzbild überein, stimmen sie miteinander überein.
- **Begründung**: Die CI hat Python und node in getrennten Schritten; ein gemeinsames Referenzbild braucht keinen Austausch zur Laufzeit. Pixelvergleich ist strenger als „gleiche Tile-Anordnung“ und findet auch Abweichungen bei Text, Kürzen und Umbruch.
- **Erneuern**: Ändert sich das Layout gewollt, schreibt `python3 server/picpak.py --update-fixtures` die PNGs neu; der node-Test zeigt dann, ob `render.js` mitgezogen wurde.
- **Grenzen**: Die Canvas-Nachbildung kennt keine Bögen (`arcTo`); das Profil nutzt sie nicht (kein Overlay, kein Fokus, Kopf-Icon mit eckigem Hintergrund). Würde das Profil sie doch aufrufen, fehlen Pixel und der Test schlägt fehl.

## 3. Nutzung der zusätzlichen 60 px

- **Entscheidung**: 9 statt 6 Listenzeilen in Tages- und Ergebniskarte, verteilt nach der Regel der Spec (zuerst je bis zu 3, dann freie Zeilen zuerst an die obere Liste, je höchstens 6). Rechnung: Kopf und Schraffur bis y 63, oberer Abschnitt ab y 66 (Kopfzeile 18 px), Zeilen à 18 px, 4 px Abstand, unterer Abschnitt (18 px Kopf), 9 Zeilen: 66 + 18 + 4 + 18 + 9 · 18 = 268; Fußzeile ab y 280.
- **Begründung**: Termine und To-dos sind der Kern der Tageskarte; der Rahmen wird aus der Entfernung gelesen, eine größere Schrift gibt es nicht (Spec 010). Feste 3 + 3 und darunter leerer Platz verschenken den Rahmen. Die Verteilung nach Bedarf füllt die Fläche auch an Tagen mit wenig Terminen.
- **Verworfen**: Festes 5 + 4 (verschenkt Zeilen bei wenigen Terminen); größere Zeilenhöhe (gleiche Information, nur luftiger); zusätzliche Wochenvorschau (braucht neue Daten vom Agenten).

## 4. Wie kommen mehr Einträge auf die Karte?

- **Entscheidung**: Der Server behält je Liste bis zu 6 Einträge (`MAX_DAY_KEEP`), `more` zählt nur den Rest. Jedes Profil zählt seine nicht gezeigten Einträge selbst dazu. DSL 1.4, `v` bleibt 1.
- **Begründung**: Die Karte bleibt eine Karte für alle Geräte (ein Schlüssel, ein Stand). Profile unterscheiden sich nur in der Darstellung.
- **Verträglichkeit**: Das Profil 400×240 im Web zeigt weiter 3 je Liste an fester Stelle und zählt den Rest; die Rückfall-`elements` (Playdate) ebenso. Eine ältere Web-UI aus dem Browser-Cache würde bis zum Neuladen bis zu 6 Zeilen zeichnen und `more` zu klein zeigen; die Web-UI wird mit `no-cache` ausgeliefert, das Risiko ist klein.

## 5. Schnittstelle

- **Entscheidung**: CLI im Server-Ordner (`server/picpak.py`, läuft mit dem venv des Servers) und lokaler Endpunkt `GET /internal/render/picpak` mit `X-Card-Token`. Kein eigenes Host-Skript in dieser Spec.
- **Begründung**: Der Broker (Spec 005) läuft lokal und kann den Endpunkt mit dem Card-Token abrufen, wie `pocket-card` Karten schickt; die CLI reicht für Tests und Handbetrieb. Ein Host-Skript `pocket-render` bräuchte `pocket-update` und lohnt erst mit dem Upload.
- **Profilname im Pfad**: `picpak` und `picpak-400x300` gelten beide.

## 6. Farben

- **Entscheidung**: Nur Schwarz und Weiß. Rot und Gelb als Option in arc42 13: dann ein Palette-PNG (2 Bit) mit fester Palette Schwarz, Weiß, Rot, Gelb und eine Hervorhebungsfarbe statt Invertieren (z. B. nächster Termin rot). Nicht gebaut.
