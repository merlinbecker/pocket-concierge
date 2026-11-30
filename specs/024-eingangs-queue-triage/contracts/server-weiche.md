# Vertrag: Weiche in pocket-server

`PDC_EINGANG_MODE` = `inbox` (Standard) | `queue`; `PDC_EINGANG_SOCKET` (Standard `/run/pocket-eingang/rolle.sock`).

| Eingang | `inbox` | `queue` |
| --- | --- | --- |
| `POST /task-text` | Job, Inbox (heute) | `submit_input(text)` → Antwort `{"job", "eingang": {"id", "zustand", "warnung"?}}`, Statuskarte „Abgelegt“ (Schlüssel `eingang-<id>`) |
| `POST /rec/<id>/done` | Transkription, dann Job | Eintrag `sprache` mit Verweis auf die Aufnahme, Statuskarte, dann Transkription im Hintergrund, Ergebnis per `/transkript` (Fehler ebenso; Fehlerkarte wie heute) |
| `POST /interaction` (nicht Erinnerung) | Job, Inbox | `submit_input(interaktion)` mit Kartenbezug (`thema` = `topic` der Karte), keine Karte |
| Erinnerungs-Knopf | ausführen, Job „nur nachziehen“ | ausführen, `submit_input(nachtrag)` |
| Queue nicht erreichbar | – | heutiger Weg, Warnung im Journal (`eingang: nicht erreichbar, heutiger Weg`) |

`submit_input` ist die einzige Stelle, an der pocket-server Eingaben anlegt (Wunsch W2 an Spec 023: auch `/internal/karten/interaktion`). Herkunftsgerät: `scope["pdc_geraet"]`, falls gesetzt (W3), sonst `web` (Web-UI) bzw. `geraet` (Geräte-Token).

Wiederaufnahme: Im Modus `queue` fragt der Worker von pocket-server alle 60 s `GET /v1/intern/offen` und transkribiert Aufnahmen erneut, die seit mindestens 120 s in `received` stehen und nicht gerade laufen.
