# Implementation Plan: Kartenprofil „picpak-400x300“

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/014-profil-picpak/spec.md`

## Summary

1. **Server-Prüfung** (`server/cards.py`): Layout-Karten behalten je Liste bis zu 6 Einträge; Rückfall-`elements` zeigen 3 und zählen den Rest. DSL 1.4.
2. **Web-Renderer** (`server/web/render.js`): Profile `playdate-400x240` (Standard, wie bisher) und `picpak-400x300` (reine Darstellung, 9 Listenzeilen, Höhe 300). `draw(canvas, card, view, nav, profile)`, `Render.size(profile)`.
3. **Server-Renderer** (`server/picpak.py`, neu): Nachbau des Profils `picpak-400x300` in Python; Pillow lädt Bildtabellen und schreibt das PNG (Modus `1`). CLI.
4. **Endpunkt** (`server/main.py`): `GET /internal/render/picpak[-400x300]`, lokal, Card-Token.
5. **Web-UI** (`server/web/app.js`): `?profile=picpak` → Framebuffer 400×300, Profil an den Renderer.
6. **Parität**: Referenzbilder `server/tests/fixtures/picpak/*.json|png`; pytest und node vergleichen pixelgenau.

## Technical Context

**Language/Version**: Python 3.11+, JavaScript ES2020 ohne Build

**Primary Dependencies**: neu `pillow>=11.0` (freigegeben)

**Testing**: `pytest -q server/tests` (neu `test_picpak.py`, angepasst `test_day_card.py`), `node --test server/web/test/render.test.js` (neu: Profil, Parität mit Canvas-Nachbildung)

**Constraints**: 400×300, 1 Bit, nur (0,0,0) und (255,255,255); Pixelgleichheit Web ↔ Server

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Externer Dienst nur „Bilderrahmen-Dienst“; Beispielkarten erfunden; kein Token, keine Adresse. ✅ |
| II. Dünner Client | Der Rahmen bekommt ein fertiges Bild; Daten und Kürzen bleiben auf dem Server. ✅ |
| III. Robust | Kaputte Karten → Textkarte bzw. Platzhalter; fehlendes Pillow → 503, Server läuft. ✅ |
| IV. Host | `setup-host.sh` installiert `requirements.txt` schon bei geänderter Prüfsumme; keine Host-Skripte geändert. ✅ |
| V. Testbar | pytest und node ohne Gerät, ohne Netz. ✅ |
| VI. Sparsam und sicher | Endpunkt nur lokal mit Token; Upload erst über den Broker. ✅ |
| VII. arc42 | Kapitel 5, 6, 7, 8, 9 (ADR 36), 11, 12, 13. ✅ |

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 5 | Renderer: Profile; neuer Baustein Server-Renderer `picpak.py`; Card-Service: 6 Einträge je Liste; Endpunkt |
| 6 | Szenario M: Tageskarte als Bild für den Bilderrahmen |
| 7 | Pillow im venv des Servers |
| 8 | Kartenprofile und Adapter, Parität durch Referenzbilder |
| 9 | ADR 36 |
| 11 | Risiko: zwei Renderer laufen auseinander |
| 12 | Meilenstein 7: Bild für E-Ink-Rahmen; Upload offen |
| 13 | Upload über den Broker, Rot und Gelb, Abrufzeitpunkt |

## Entscheidungen

### 1. Profile im Web-Renderer

```js
const PROFILES = {
  "playdate-400x240": { W: 400, H: 240, interactive: true,  rows: 6, max: 3, fixed: true },
  "picpak-400x300":   { W: 400, H: 300, interactive: false, rows: 9, max: 6, fixed: false },
};
```

`picpak` ist Kurzform. Unbekannte Profile → Standard. `H` ist im Renderer eine Variable, die `draw` aus dem Profil setzt; `Render.W`, `Render.H` bleiben die Werte des Standardprofils (bestehende Tests, App).

### 2. Zeilenregel (`dayRows`)

```
alloc(a, b, prof):            # a, b = Zahl der Einträge oben, unten
  x = min(a, 3), y = min(b, 3)
  if prof.fixed: return x, y  # 400×240: 3 + 3 an fester Stelle
  free = prof.rows - max(x, 1) - max(y, 1)
  dx = min(free, min(a, max) - x); x += dx; free -= dx
  y += min(free, min(b, max) - y)
  return x, y
```

Lage: oberer Abschnitt bei y 66, Zeilen ab 84. Unterer Abschnitt bei `66 + 18 + max(x,1)·18 + 4` (400×240 fest: 142). „+n weitere“ = `more` + (a − x) + (b − y).

### 3. Reine Darstellung

- Layout-Karten: kein Fokus, keine Trefferflächen, keine „vorgemerkt“-Marken, To-dos nur offen/erledigt (durchgestrichen). Fußzeile: Linie bei y 280, links „+n weitere“.
- Elementkarten: Kopf schwarz 24 px, Icon-Hintergrund weiß als Rechteck mit abgeschnittenen Ecken (zwei Rechtecke statt Bögen, damit es pixelgenau nachbaubar ist), Titel fett, ohne Seitenzahl. Inhalt y 24–299, abgeschnitten, ohne Scrollen und ohne Fußzeile. Checklisten ohne Fokus.
- Ohne Karte: „Keine Karte“ fett, mittig bei y 142.
- `draw` liefert `actions: []`, `hits: []`, `focusables: []`.

### 4. Server-Renderer

`server/picpak.py` bildet die Zeichenfunktionen von `render.js` nach (`clean`, `bare`, `fit`, `wrap`, `measure`, `drawText`, `drawRich`, `dayHead`, Abschnitte, Elemente). Zeichnen auf ein Bild im Modus `1` mit Clip-Rechteck: Rechtecke per `paste(Farbe, Box)`, Glyphen und Tiles per `paste(Farbe, Box, Maske)` mit der Zellmaske (gesetzt = deckend und dunkel, wie `sheet()` im Web). Rundung wie JavaScript (`floor(x + 0.5)`), `String()` und `Number()` werden für die vorkommenden Typen nachgebildet. Speichern als PNG Modus `1`.

Öffentliche Funktionen: `render(card) -> PIL.Image`, `render_png(card) -> bytes`, `main(argv)`.

### 5. Endpunkt

Neueste Karte per `json_extract(body, '$.key') = ?` (SQLite JSON1), `ORDER BY seq DESC LIMIT 1`. Pfade in `LOCAL_PATHS`, damit der lokale Zugang ohne `PDC_ALLOW_LOCAL` geht. Pillow wird erst im Endpunkt importiert.

### 6. Paritätstest in node

Canvas-Nachbildung mit echtem Pixelpuffer: `fillRect`, `strokeRect` (1-px-Rahmen), `drawImage` (ganzes Bild oder Ausschnitt, nur deckende Pixel), `getImageData`/`putImageData`/`createImageData`, `save`/`restore` mit Füllfarbe und Clip, `beginPath` + `rect` + `clip`. PNG-Leser für 1-Bit-Graustufen (mit `tRNS`) über `zlib`. Referenzkarten aus `server/tests/fixtures/picpak/`.

## Project Structure

```text
server/cards.py                        # 6 Einträge je Liste, Rückfall 3
server/picpak.py                       # Server-Renderer und CLI (neu)
server/main.py                         # GET /internal/render/picpak
server/requirements.txt                # pillow
server/web/render.js                   # Profile
server/web/app.js, index.html          # ?profile=picpak
server/tests/test_picpak.py            # neu
server/tests/test_day_card.py          # angepasst
server/tests/fixtures/picpak/*.json|png
server/web/test/render.test.js         # Profil, Parität
docs/karten-dsl.md, docs/arc42/*, host/templates/concierge/CLAUDE.md, docs/devlog/2026-11-30.md, docs/backlog/README.md
```
