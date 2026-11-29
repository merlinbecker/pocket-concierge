# Research: Kartendarstellung

## 1. Overlay im Canvas oder als HTML?

- **Entscheidung**: im Canvas, vom Renderer gezeichnet.
- **Begründung**: Gleiches Aussehen im Playdate-Profil (1 Bit, Bitmapschrift), ein Renderer als Referenz (ADR 19), testbar in node.
- **Verworfen**: HTML-Liste über dem Canvas (anderer Stil, Systemschrift, auf dem Playdate nicht nachbaubar).

## 2. Skalierung

- **Entscheidung**: ganzzahlig, wenn höchstens 15 % kleiner, sonst stufenlos mit nächstem Nachbarn (plan.md, Entscheidung 2).
- **Verworfen**: immer ganzzahlig (bis 50 % kleiner); immer stufenlos (bei dpr 1 sichtbar ungleich breite Pixel, obwohl ganzzahlig fast gleich groß ginge); CSS `image-rendering: pixelated` mit krummen CSS-Größen (Browser runden unterschiedlich).

## 3. Breite der Leiste im Querformat

- **Entscheidung**: CSS `clamp(64px, calc(100vw - (100dvh - 16px) * 5 / 3 - 24px), 320px)`, kompakte Darstellung per Container Query unter 200 px.
- **Begründung**: Die Karte bekommt immer zuerst die volle Höhe; nur der Rest geht an die Leiste. Kein JavaScript fürs Layout.
- **Rückfall**: Browser ohne Container Queries zeigen die volle Leiste; ohne `dvh` gilt `vh`.

## 4. Abhaken direkt oder über Aktionen

- **Entscheidung**: über Aktionen (plan.md, Entscheidung 6).
- **Verworfen**: A hakt direkt ab und B öffnet Aktionen (B ist auf dem Playdate „zurück“, uneinheitlich); A hakt ab, Aktionen nur per Knopf (auf dem Playdate keine freie Taste).

## 5. Test ohne Browser

- **Entscheidung**: `node --test` mit vm-Kontext, Nachbildung von `document.createElement("canvas")`, `fetch` (liest `assets/`), `createImageBitmap` (Maße aus dem PNG-Kopf). Pixel bleiben leer, geprüft werden Layout, Treffer, Aktionen und Skalierung.
- **Begründung**: keine Abhängigkeit (kein `canvas`-Paket), läuft in der CI mit dem vorhandenen node.
