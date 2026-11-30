# Implementation Plan: PicPak mit eigenem Layout, Innenabstand und vier Farben

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), Grundlage [Spec 014](../014-profil-picpak/spec.md), Upload [Spec 020](../020-bilderrahmen-upload/spec.md) (unverändert).

## Summary

`server/picpak.py` zeichnet auf ein Palettenbild (Pillow-Modus `P`, vier Einträge) statt auf ein 1-Bit-Bild; das Layout liegt in eigenen Konstanten mit Ursprung (16,16). Ein Theme ist eine Tabelle Rolle → Farbe (`THEMES["rot"]`, `THEMES["gelb"]`). render.js bekommt für das Profil einen eigenen Zeichenweg (`drawPicpak`) mit denselben Konstanten und Themes; statt des Schwellwerts setzt er jedes Pixel auf die nächste der vier Farben. Die Canvas merkt sich in Python jede Textstelle (Farbe, Rechteck im Clip); der Test prüft daran die erlaubten Kombinationen am fertigen Bild.

## Technical Context

**Language/Version**: Python 3.11+ mit Pillow (vorhanden), JavaScript ohne Build

**Primary Dependencies**: keine neuen

**Testing**: `pytest -q server/tests/test_picpak.py`, `node --test server/web/test/render.test.js` (PNG-Dekoder im Test lernt Farbtyp 3 und Bittiefen 1–8)

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch | Fixtures nur mit Beispieldaten; echte Karten nur in der Entwurfsseite außerhalb des Repos. ✅ |
| II. Dünner Client | Rahmen bekommt ein fertiges Bild. ✅ |
| III. Robust | Kaputte Karten und unbekannte Themes ohne Absturz. ✅ |
| IV. Host idempotent | Keine Host-Änderung; `PDC_PICPAK_THEME` optional in `server.env`. ✅ |
| V. Testbar | Paritätstest beider Renderer, Farb- und Randtests ohne Netz. ✅ |
| VI. Sparsam | Kein Mehraufwand im Betrieb. ✅ |
| VII. arc42 | 8 (Profil), 9 (ADR 54), 11 im selben Commit. ✅ |

## Entscheidungen

1. **Eigenes Layout statt Ableitung** (ADR 54): Die Rand- und Farbanforderungen gelten nur für den Rahmen. Ein eigener Zeichenweg hält Playdate/Web 400×240 unverändert. Gemeinsam bleiben Assets, Texthilfen (`fit`, `wrap`, `drawRich`) und Kartenlogik.
2. **Layout-Maße** (absolut, Nutzfläche x 16–384, y 16–284): Datumsblock 96×60 bei (16,16), Schrägkante bei x 112; Wochenleiste ab x 132 mit Zellbreite 22 (statt 24); rechte Spalte ab x 292, 92 breit (Stempel, Thema; Phasen-Tile bei x 368); Schraffur bei y 76 über 23 Tiles; erster Abschnitt y 82; Zeilenhöhe 18; Fußzeile Linie y 264, Text y 266. 82 + 2·18 (Köpfe) + 4 (Abstand) + 7·18 = 248 ≤ 264 → **7 Zeilen**. Elementkarten: Kopf 24 hoch bei (16,16), Inhalt ab y 46, Rand links 24, Breite 352, unten bei 284 abgeschnitten.
3. **Palettenbild** statt RGB: kleinste Datei, Farben exakt per Konstruktion; Pillow schreibt bei vier Einträgen 2 Bit je Pixel.
4. **Theme-Rollen**: `block`, `today`, `today_fg`, `stamp`, `hatch`, `icon`, `rule`, `next`, `next_fg`, `head`, `accent`. Textfarben stehen fest in den Rollen `*_fg` bzw. sind Schwarz/Weiß; ein Test prüft die Tabelle und jede Textstelle.
5. **Standard `rot`**: Die Farbe war der Wunsch des Nutzers; `gelb` als ruhigere Alternative. Konfiguration `PDC_PICPAK_THEME`.
6. **Web**: `Render.draw(..., "picpak", theme)`; app.js liest `?theme=`.

## Project Structure

```text
server/picpak.py                  Themes, Palette, eigenes Layout, --theme
server/main.py                    /internal/render/picpak?theme=
server/web/render.js              drawPicpak, Farb-Atlas, Quantisierung auf 4 Farben
server/web/app.js                 ?theme=
server/tests/test_picpak.py       Palette, Rand, Textfarben, Zeilenregel, Endpunkt
server/web/test/render.test.js    Paritätstest je Theme, PNG-Dekoder Farbtyp 3
server/tests/fixtures/picpak/     <karte>-<theme>.png neu
docs/karten-dsl.md, docs/arc42/08, 09, 11, docs/devlog
```
