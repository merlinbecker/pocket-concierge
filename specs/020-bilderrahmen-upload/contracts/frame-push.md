# Vertrag: pocket-frame-push

> **Hinweis (Spec 039):** Der Rahmen kann sein Bild inzwischen auch selbst abholen: Der PikPakFeeder ruft beim Kontakt `GET /geraet/v1/picpak/bild` auf ([Vertrag](../../039-karte-bei-abruf/contracts/picpak-pull.md)). Mit `POCKET_CONCIERGE_KARTEN_PICPAK=pull` endet der Upload; bis dahin gilt dieser Vertrag unverändert.

## Konfiguration (`/etc/pocket-concierge/pocket-concierge.env`)

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `POCKET_CONCIERGE_FRAME_PUSH` | leer (aus) | Zugänge beim Broker, getrennt durch Leerzeichen oder Komma, je `zugang[:profil]` |
| `POCKET_CONCIERGE_FRAME_PUSH_PROFILE` | `picpak-400x300` | Profil für Einträge ohne `:profil` (einziges Profil: `picpak-400x300`, kurz `picpak`) |
| `POCKET_CONCIERGE_FRAME_PUSH_PATH` | `/api/push/v1/frames/{frame_id}/image?dither=none` | Pfad beim Bilderrahmen-Dienst; Platzhalter setzt der Broker ein |
| `POCKET_CONCIERGE_FRAME_PUSH_MORNING` | `05:30` | Wechsel des Rahmentags (HH:MM, Ortszeit) |
| `POCKET_CONCIERGE_FRAME_PUSH_TIMES` | `05:30,06:00-18:00/60,19:00` | Uploadzeiten (Spec 027, 030; `HH:MM` oder Reihe `HH:MM-HH:MM/Minuten`): je Fenster bis zur nächsten Zeit höchstens ein Upload; erste Zeit Start (morgen), letzte Abschluss (Abendkarte) |
| `POCKET_CONCIERGE_TZ` | `Europe/Berlin` | Zeitzone der Instanz (auch aus `remind.env`) |

Nur für Tests: `PDC_FRAME_PUSH_SECRET_CMD`, `PDC_FRAME_PUSH_INBOX_CMD`, `PDC_FRAME_PUSH_STATE`, `PDC_DATA`.

## Befehle

```text
framepush.py run       Dauerläufer (Unit)
framepush.py once      ein Durchlauf, z. B. zum Prüfen von Hand
framepush.py status    Zeilen für pocket-status
```

## Broker

- Identität: `dienst:pocket-frame-push` (cgroup `system.slice/pocket-frame-push.service`).
- Aufruf: `pocket-secret http <zugang> PUT '<pfad>' --data-file <png> --header 'Content-Type: image/png' -v -o <datei>`.
- Bei `no_grant`: einmal `pocket-secret request <zugang> --zweck "Karten automatisch auf den Bilderrahmen laden (pocket-frame-push)" --dauer unbefristet`.

## Zustand (`~/.local/state/pocket-concierge/frame-push.json`)

```json
{
  "version": 1,
  "render": {"seq": 123, "key": "heute-2026-12-01", "profile": "picpak-400x300", "hash": "<sha256>"},
  "frames": {
    "rahmen-beispiel": {
      "hash": "<sha256 des letzten Erfolgs>", "card": "heute-2026-12-01#123",
      "last_success": 1764570000.0, "last_attempt": 1764570000.0, "last_result": "ok HTTP 200",
      "not_before": 0, "failures": 0, "notified": null, "requested": false, "next": 1764652200.0
    }
  }
}
```

## Fehlerwege

| Ergebnis | Exit-Code | Wartezeit | Hinweis an den Concierge |
| --- | --- | --- | --- |
| HTTP 2xx | 0 | 60 s bis zum nächsten Upload | – (setzt Hinweis und Zähler zurück) |
| HTTP 429 | 1 | `Retry-After` (Standard 60 s, höchstens 1 h) | – |
| HTTP 5xx, `upstream`, `timeout`, Broker fehlt | 1, 69 | 60 s · 2ⁿ, höchstens 30 min | – |
| sonstige 4xx | 1 | 5 min · 2ⁿ, höchstens 1 h | – (401/403 meldet der Broker) |
| `rate_limited` des Brokers | 75 | 60 s | – |
| versiegelt, nicht bereit | 75 | 5 min | einmal |
| keine Freigabe, gesperrt, Bindung | 77 | 30 min | einmal (bei `no_grant` mit eigener Anfrage) |
| Aufruf falsch | 2 | 1 h | – |
