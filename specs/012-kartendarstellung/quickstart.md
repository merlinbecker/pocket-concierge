# Quickstart: Kartendarstellung prüfen

## Lokal

```bash
cd server && PDC_AGENT=echo PDC_ALLOW_LOCAL=1 uvicorn main:app --port 8000
# Browser: http://127.0.0.1:8000/concierge/
node --test server/web/test/render.test.js   # Renderer ohne Browser
python -m pytest -q server/tests
```

Eine Testkarte mit Checkliste und Auswahl schickt z. B. der Echo-Agent („Ich muss noch die Spülmaschine ausräumen“) oder `pocket-card` auf dem Host.

## Checkliste für den Gerätetest

Nach `sudo pocket-update` die Web-UI unter `/concierge/` öffnen und neu laden.

**Handy hoch**
- [ ] Karte oben in voller Breite, scharf, Bedienleiste unten, Seite scrollt nicht.
- [ ] Rahmen dünn und grau, kein schwarzer Kasten; im Dunkelmodus gut sichtbar.
- [ ] Keine Auswahlknöpfe auf der Karte; Fußzeile zeigt „A Aktionen“.
- [ ] „Aktionen“ öffnet das Overlay; Eintrag antippen sendet, Tippen daneben schließt.
- [ ] To-do-Karte: Punkt antippen öffnet Aktionen mit „Abhaken“; danach „vorgemerkt“ (Kästchen mit Haken, Uhr).
- [ ] ☰ öffnet das Menü mit letzten Karten, Status und Abmelden; Karte aus der Liste wählen schließt das Menü.
- [ ] Halten und sprechen, Textfeld und Senden funktionieren.

**Handy quer**
- [ ] Karte füllt die Höhe, Leiste schmal daneben (Symbole).
- [ ] „⌨“ blendet das Textfeld ein; Senden blendet es wieder aus.
- [ ] Drehen zurück ins Hochformat: Layout passt sich ohne Neuladen an.

**Laptop**
- [ ] Fenster vergrößern und verkleinern: Karte passt sich an, Pixel gleichmäßig, wo möglich.
- [ ] Tastatur: ← → blättern, ↑ ↓ Fokus, A oder Enter öffnet Aktionen, ↑ ↓ wählen, A bestätigt, B oder Escape schließt, T öffnet das Textfeld (bei schmaler Leiste hinter ⌨), Leertaste halten = sprechen.
- [ ] Statuskarte ohne Auswahl: Knopf „Aktionen“ ist aus.
