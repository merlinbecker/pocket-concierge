# Implementation Plan: Kartendarstellung – bildschirmfüllend, dezenter Rahmen, Aktionen statt Knöpfen

**Branch**: `main` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/012-kartendarstellung/spec.md`

## Summary

Nur der Web-Client ändert sich (`server/web/index.html`, `style.css`, `app.js`, `render.js`), dazu Doku. Die App-Seite verliert ihre Kopfzeile; Karte und eine Bedienleiste teilen sich den Bildschirm: im Hochformat Karte oben in voller Breite, Leiste unten; im Querformat Karte in voller Höhe, Leiste daneben mit der Restbreite (mindestens 64 px, höchstens 320 px). Ist die Leiste schmal, zeigt sie nur Symbole, die Texteingabe liegt hinter dem Knopf „Text“. Letzte Karten, Status, Hilfe und Abmelden wandern in ein Menü (Panel über der Seite). Der Rahmen wird ein 1-px-Ring in Grau plus weicher Schatten.

Der Renderer zeichnet `choices` nicht mehr in den Inhalt. Er berechnet die **Aktionen** einer Karte (Abhaken für den fokussierten Checklistenpunkt, dann die `choices`), zeigt in der Fußzeile „A Aktionen“ und zeichnet bei `view.actions` ein Overlay im 1-Bit-Stil mit Trefferflächen. `app.js` steuert nur noch den Zustand (offen, Fokus) und sendet wie bisher. Die Skalierung wandert als reine Funktion `Render.fitScale` in den Renderer und wird in node getestet.

## Technical Context

**Language/Version**: JavaScript ES2020 ohne Build und ohne Bibliotheken, CSS (Container Queries, `dvh` mit `vh`-Rückfall)

**Primary Dependencies**: keine neuen

**Storage**: keine Änderung (`localStorage` für Karten wie bisher)

**Testing**: `node --test server/web/test/render.test.js` mit einer kleinen Canvas-Nachbildung (vm-Kontext, echte `.fnt`-Dateien, PNG-Maße aus dem IHDR), in CI als eigener Schritt; `pytest -q server/tests` bleibt grün; Gerätetest per Checkliste in [quickstart.md](quickstart.md)

**Target Platform**: aktuelle Browser auf Handy (iOS Safari, Android Chrome) und Laptop

**Project Type**: Web-Client (dünn) plus Doku

**Performance Goals**: Neuzeichnen unter 16 ms; Overlay ändert daran nichts

**Constraints**: keine Seitenscrolls (FR-031 aus Spec 007), 1 Bit im Inhalt, strenge CSP (keine Inline-Stile im Markup, keine Inline-Skripte)

**Scale/Scope**: vier Dateien der Web-UI, ein Test, Doku

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Keine Instanzdaten. ✅ |
| II. Dünner Client | Kartenformat unverändert; das Overlay ist generische Darstellung der vorhandenen `choices`, keine neue Logik im Client; Agent und Server unverändert. ✅ |
| III. Robust und asynchron | Interaktionen wie bisher idempotent mit Wiederholung. ✅ |
| IV. Host idempotent | nicht berührt. ✅ |
| V. Testbar | Renderer und Skalierung in node ohne Browser testbar; Gerätetest als Checkliste. ✅ |
| VI. Sparsam und sicher | keine neuen Abhängigkeiten. ✅ |
| VII. arc42 aktuell | Kapitel 5, 6, 8, 9 (ADR 34), 12, 13 im Umsetzungs-Commit. ✅ |

## arc42-Abgleich

| Kapitel | Änderung |
| --- | --- |
| 5 | Renderer: Aktionen, Overlay, Fußzeilenhinweis, `fitScale`; Steuerleiste: Leiste, Menü, Aktionen-Knopf; Playdate-Input: Mapping laut DSL-Doku (noch nicht umgesetzt) |
| 6 | Szenario C und F: „Aktionen öffnen, wählen“ bzw. „Punkt fokussieren, A, A“ |
| 8 | Generische Ansicht: `choices` erscheinen als Aktionen; Skalierungsregel |
| 9 | ADR 34 |
| 12 | Meilenstein 2: Darstellung überarbeitet; Meilenstein 3: Playdate-Renderer mit Aktionen |
| 13 | Playdate-Client auf Aktionen umstellen (B-Taste, A kurz/lang) |

## Entscheidungen

### 1. Warum war die Karte zu klein?

| Ursache | Verlust | Abhilfe |
| --- | --- | --- |
| `fitScreen` rundet bei `devicePixelRatio < 2` immer ab | bis knapp 50 % der Kantenlänge (z. B. Faktor 1,9 → 1) | 15-%-Regel (unten) |
| Bedienspalte 320 px im Querformat | am Handy quer etwa ein Drittel der Breite | Leiste mit Restbreite, mindestens 64 px |
| Kopfzeile der Seite, Padding 12 px, Tastenzeile, Tastenhilfe | etwa 100 px Höhe im Querformat | Kopfzeile ins Menü, Tasten in die Leiste, Hilfe ins Menü |
| Bedienung im Hochformat bis 45 % der Höhe, Liste der letzten Karten | Höhe (im Hochformat nicht begrenzend, aber unruhig) | Liste ins Menü |
| Rahmen 2 × 6 px | 12 px je Achse | Ring per `box-shadow`, 4 px Innenabstand |

### 2. Skalierung (FR-002)

`k = min(freieBreite / 400, freieHöhe / 240) × devicePixelRatio` Gerätepixel je Kartenpixel. Ganzzahlig `n = floor(k)`, wenn `n ≥ 1` und `n ≥ 0,85 · k`; sonst `k` stufenlos mit nächstem Nachbarn (Canvas in Gerätepixeln, `imageSmoothingEnabled = false`).

Begründung: Ganzzahlig sind alle Pixel gleich groß, das ist am schärfsten. Abrunden kostet aber bis zu 50 %; bis 15 % ist der Unterschied kaum sichtbar, die Schärfe schon. Darüber ist Größe wichtiger: Bei hohen Pixeldichten (Handys, dpr 3) unterscheiden sich stufenlos skalierte Pixel nur um ein Gerätepixel von etwa einem Drittel CSS-Pixel, das ist nicht sichtbar. Beispiele: Laptop dpr 1, Faktor 2,3 → 2 (13 % kleiner, ganzzahlig); dpr 1, Faktor 1,9 → 1,9 stufenlos; Handy hoch 390 CSS-px, dpr 3 → 2,8 → 2 wäre 29 % kleiner, also 2,8 stufenlos; Handy quer, Höhe 360 → 4,4 → 4 (9 %), ganzzahlig. Die Regel ersetzt die bisherige Unterscheidung nach `dpr < 2`.

### 3. Layout (FR-001, FR-003)

- Keine Kopfzeile in der App-Ansicht. Ein Menüknopf ☰ in der Leiste öffnet ein Panel (über der Seite, scrollt in sich): Titel, Verbindung, Profil, Abmelden, „Letzte Karten“, Tastenhilfe.
- **Hochformat**: Spalte; Karte oben in voller Breite (Rand 8 px), Leiste unten (Daumenreichweite): Steuerkreuz und A/B in einer Zeile, darunter „Halten und sprechen“, darunter Textfeld mit Senden und ☰.
- **Querformat**: Zeile; die Leiste bekommt `clamp(64px, 100vw − (100dvh − 16px) · 5/3 − 24px, 320px)`. Am Handy quer bleibt die Karte damit in voller Höhe. Per Container Query: unter 200 px Breite kompakt (Symbole, Textfeld hinter „⌨“, als Leiste über der Karte eingeblendet), sonst wie im Hochformat untereinander.
- Kein Seitenscroll: `body` hat `100dvh` und `overflow: hidden` wie bisher.

### 4. Rahmen (FR-004)

`canvas { border: 0; border-radius: 4px; box-shadow: 0 0 0 1px var(--frame), 0 2px 10px var(--shadow); }` mit `--frame` Hell `#c9c9c3`, Dunkel `#4a4a4a`, `--shadow` Hell `rgba(0,0,0,.14)`, Dunkel `rgba(0,0,0,.6)`. Fokus: Ring in `--muted`. Der Ring liegt außerhalb des Canvas; `.screen-wrap` hat 4 px Innenabstand, damit er nicht abgeschnitten wird.

### 5. Aktionen-Overlay (FR-005 bis FR-008)

- Renderer: `view.actions` ist `null` oder `{focus}`. Aktionen = `[Abhaken/Wieder offen für den fokussierten Checklistenpunkt] + choices`. Fußzeile rechts „A Aktionen“, wenn es Aktionen gibt.
- Overlay: Kasten x 24, Breite 352, unten bündig über der Fußzeile (Abstand 6), Höhe 26 + 22 je Eintrag (bei fünf Einträgen 136 px, passt in 196 px Inhalt). Weißer Grund, 1 px schwarzer Rand mit Radius 4, 2 px versetzter schwarzer Schatten, Titel „*Aktionen*“, Einträge als Zeilen à 20 px, fokussierter Eintrag invertiert; Text auf eine Zeile gekürzt. Fußzeile: „↑↓ wählen · A ok · B zurück“.
- Rückgabe: `{hits, focusables, actions, contentHeight}`; bei offenem Overlay sind `hits` nur die Einträge (`{action: i}`), der Inhalt ist nicht anklickbar.
- `app.js`: A/Enter öffnet bzw. bestätigt, ↑↓ bewegt im Overlay, B/Escape/Rücktaste schließt, ← → nur bei geschlossenem Overlay. Klick: Eintrag → bestätigen, außerhalb → schließen; geschlossen: Checklistenpunkt → Fokus und Overlay öffnen. Neue Karte oder Blättern schließt das Overlay.
- Der Playdate kann dasselbe Overlay mit denselben Maßen zeichnen (Rechtecke, Text, Invertieren), deshalb liegt es im Renderer und nicht als HTML über dem Canvas.

### 6. Checkliste: Abhaken über Aktionen

Entscheidung: **Abhaken läuft über Aktionen** (Fokus mit ↑↓, A öffnet, erster Eintrag „Abhaken“ ist vorgewählt, A bestätigt).

- A hat überall genau eine Bedeutung („Aktionen“). Direktes Abhaken per A wäre auf Karten mit Checkliste und `choices` (die Regel: jede Karte hat eine Auswahl, FR-011 aus Spec 006) mehrdeutig.
- Der Playdate hat nur A, B, Steuerkreuz und Kurbel; A lang ist Sprechen. Ein eigener Abhak-Knopf fehlt.
- Kein versehentliches Abhaken beim Tippen oder Wischen am Handy.
- Kosten: ein Tastendruck mehr (A, A), weil „Abhaken“ vorgewählt ist. „Vorgemerkt“ bleibt.

### 7. Playdate-Profil (Prüfung von Punkt 3)

Bisher (`playdate/source/main.lua`): A lang = sprechen, A kurz = gewählte Auswahl senden, ◀ ▶ blättern, ▲ ▼ Auswahl, Kurbel scrollt, B ungenutzt; der Lua-Renderer zeichnet `choices` als Knöpfe und kennt `checklist` nicht. Das Overlay passt gut:

| Taste | Overlay zu | Overlay offen |
| --- | --- | --- |
| A kurz | Aktionen öffnen (wenn vorhanden) | gewählte Aktion senden, schließen |
| A lang (ab 250 ms) | sprechen | sprechen (Overlay schließt) |
| B | – | schließen |
| ▲ ▼ | Fokus Checkliste, sonst scrollen | Auswahl |
| ◀ ▶ | blättern | – |
| Kurbel | scrollen | Auswahl (später, optional) |

Der Lua-Client wird hier nicht umgebaut (kein SDK und keine Hardware im Test, Verfassung V); bis dahin zeigt er `choices` wie bisher im Inhalt, das Format ist dasselbe. Offener Punkt in arc42 Kapitel 13 und Spec 006.

## Project Structure

```text
specs/012-kartendarstellung/   spec.md, plan.md, research.md, quickstart.md, tasks.md, checklists/requirements.md
server/web/index.html          Leiste, Menü-Panel, ohne Kopfzeile
server/web/style.css           Layout hoch/quer, Leiste, Panel, Rahmen
server/web/render.js           Aktionen, Overlay, Fußzeilenhinweis, fitScale
server/web/app.js              Zustand Overlay, Tasten, Klick, Menü, Skalierung
server/web/test/render.test.js node-Test mit Canvas-Nachbildung
.github/workflows/server.yml   Schritt „Renderer-Tests“
docs/karten-dsl.md, docs/arc42/{05,06,08,09,12,13}, specs/006, specs/007, docs/devlog/2026-11-29.md, docs/backlog/README.md
```

## Complexity Tracking

Keine Verstöße gegen die Verfassung.
