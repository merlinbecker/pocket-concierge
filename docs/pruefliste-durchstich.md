# Prüfliste: Durchstich über die Web-Ansicht

Ziel: Text und Sprache aus `/concierge/` laufen einmal komplett durch: **Eingabe → (Transkription) → Eingangs-Queue und Triage → Concierge → Karte zurück** – bevor weitere Geräte (Playdate, R1) angeschlossen werden. Alle Geräte nutzen dieselben Eingänge von pocket-server (`/api/task-text`, `/api/rec/…`, `/api/interaction`), die über die Weiche `PDC_EINGANG_MODE` (`server/eingang_client.py`, `submit_input`) laufen; was im Web geht, geht später auf den Geräten gleich.

Voraussetzungen: [Anleitung Eingangs-Queue](anleitung-eingang.md), [Anleitung Transkription](anleitung-transkription.md).

## 0. Stand prüfen (ohne Wirkung)

- [ ] `pocket-status`: „Eingangs-Queue: Dienst active, Geräte-Eingänge inbox“, Broker „Tresor entsperrt“.
- [ ] `sudo pocket-eingang-mode status`: Probe grün.
- [ ] `curl -s http://127.0.0.1:8000/health`: `stt_route` zeigt `broker:<zugang>` (nach Einrichtung der Transkription), sonst ist nur Text prüfbar.
- [ ] Queue ohne Umleiten testen: `pocket-queue add "Test der Queue"`, nach ein paar Sekunden `pocket-queue list` und `/eingang/` ansehen (Thema und Triage gesetzt), danach `pocket-queue done <id>`.

## 1. Umschalten (nur der Nutzer)

- [ ] `sudo pocket-eingang-mode queue` (startet pocket-server neu; nur mit grüner Probe).
- [ ] `pocket-status`: „Geräte-Eingänge queue“.

## 2. Text aus der Web-Ansicht

- [ ] In `/concierge/` eine kurze Textfrage senden.
- [ ] Sofort: Quittungskarte „abgelegt unter Thema …, Platz n“ (nur im eigenen Browser, Spec 025).
- [ ] `/eingang/`: Eintrag mit Thema, Art, Dringlichkeit; nach der Triage Status „wartet“.
- [ ] Concierge bekommt den Hinweis von `eingang`, zieht den Batch (`pocket-queue claim`) und antwortet mit `pocket-card --job <id>`.
- [ ] Antwortkarte erscheint in `/concierge/`; Eintrag in `/eingang/` steht auf „erledigt“.

## 3. Sprache aus der Web-Ansicht

- [ ] Mikrofon in `/concierge/` freigeben, 3–5 Sekunden sprechen.
- [ ] Quittungskarte „wird transkribiert …“, danach Eintrag mit Text in `/eingang/`.
- [ ] Auf `/broker/` im Protokoll: `dienst:pocket-server nutzung <zugang> HTTP 200`.
- [ ] Antwortkarte wie bei 2.

## 4. Interaktion

- [ ] Auf einer Karte mit To-dos einen Eintrag abhaken bzw. eine Auswahl treffen.
- [ ] Eintrag der Art `interaktion` in `/eingang/`; der Concierge vermerkt ihn ohne neue Karte (oder schickt die Tageskarte neu).

## 5. Fehlerwege (kurz)

- [ ] Concierge in Quota-Pause: Eintrag bleibt in der Queue, Quittung kam trotzdem; nach der Pause wird er abgearbeitet.
- [ ] Transkription scheitert (z. B. Freigabe fehlt): Karte mit Grund, kein Absturz; Eintrag in der Queue mit Fehler, erneuter Versuch nach 2 Minuten.

## Rückweg

`sudo pocket-eingang-mode inbox` – neue Eingaben gehen wieder direkt an den Concierge; was in der Queue liegt, bleibt dort, bis der Concierge es abarbeitet.

## Danach

Erst wenn 2 bis 4 grün sind: Playdate (eigener Geräteschlüssel, Spec 028 A), dann Rabbit R1 (Spec 028 B) – beide über dieselben Eingänge, also automatisch über die Queue.
