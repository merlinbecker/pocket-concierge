# Implementation Plan: Eine Ansicht mit Interaktionsfenster

**Spec**: [spec.md](spec.md)

Nur `server/web/` (app.js, index.html, style.css): zweite Zeichenfläche `#window` mittig über `#screen`, `current()` = ältestes Fenster oder Übersichtskarte, `dismiss()` entfernt die Karte aus dem Stapel, `back()` und `confirm()` schließen. Renderer unverändert (zeichnet beide Flächen). Verworfen: Fenster im Renderer selbst zeichnen (Änderung an `render.js`, das parallel für Spec 032 geändert wird; folgt mit Playdate/R1, falls nötig); Karten nur ausblenden statt entfernen (Nutzer wollte sie aus der Ansicht).
