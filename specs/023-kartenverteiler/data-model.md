# Datenmodell: Kartenverteiler

**Spec**: [spec.md](spec.md) | **Datum**: 2026-11-30

SQLite (WAL) unter `PKK_DATA` (Standard `~/.local/share/pocket-concierge/karten/karten.db`). Zeiten in Sekunden seit 1970 (UTC). Nichts davon steht im Repo; Tests nutzen nur Platzhalter.

## Tabellen

### `quellen`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | TEXT PK | Identität aus `SO_PEERCRED` + cgroup: `rolle:<name>`, `dienst:<unit>`, `admin`, `nutzer:<uid>`, `karten:ui` (Testkarte) |
| `vorgabe` | TEXT | `offen` \| `vertraulich`; Standard `offen` für `rolle:concierge`, sonst `vertraulich` |
| `erstmals` | REAL | erste Karte |

### `typen`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `name` | TEXT PK | `[a-z0-9-]{1,32}`, z. B. `heute`, `abend`, `erinnerung`, `quota`, `antwort`, `test` |
| `quelle` | TEXT | wer ihn zuerst geliefert hat |
| `erstmals` | REAL | |

Neue Typen: Zeile anlegen, **keine** Matrix-Einträge (fehlender Eintrag = AUS). `test` ist eingebaut.

### `geraete`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | TEXT PK | `g` + 10 Zeichen Zufall (base32, klein) |
| `name` | TEXT | Anzeigename (≤ 40) |
| `art` | TEXT | `web`, `playdate`, `picpak` (MVP); später `eink`, `g1`, `r1` |
| `profil` | TEXT | `playdate-400x240` \| `picpak-400x300` (aus der Art, änderbar) |
| `interaktiv` | INTEGER | 1/0 (aus der Art) |
| `weg` | TEXT | `push-sse`, `pull`, `push-broker` |
| `freigabe` | TEXT | maximale Vertraulichkeit `offen` \| `vertraulich` |
| `zustand` | TEXT | `aktiv` \| `gesperrt` |
| `schluessel_hash` | TEXT | SHA-256 (hex) des Schlüssels; leer bei `push-broker` |
| `zugang` | TEXT | Name des Broker-Zugangs (nur `push-broker`) |
| `bestand` | INTEGER | 1 = aus der Migration (gemeinsames Token, „Web (Bestand)“) |
| `gaeste` | INTEGER | 1 = Web-Gerät für Gastkonten ohne Gerätecookie (offene Frage 2) |
| `aktualisierung` | TEXT (JSON) | Aktualisierungsprofil, siehe unten |
| `angelegt`, `zuletzt` | REAL | angelegt, zuletzt gesehen (Abruf, Strom, Interaktion, Upload) |
| `naechstes_wecken` | REAL | erwartetes nächstes Aufwachen (PicPak: `next_poll_eta` aus der Upload-Antwort; Abruf-Geräte: Schätzung aus dem Abstand der letzten Abrufe) |
| `letzte_zustellung` | REAL | |

Schlüssel: `pkd_<id>_<43 Zeichen base64url>` (256 Bit). Nur der Hash wird gespeichert.

**Aktualisierungsprofil** (`aktualisierung`):

```json
{"art": "live"}
{"art": "zeitplan", "zeiten": ["05:30", "12:00", "18:00"], "rotation": ["heute", "abend"],
 "takt_min": 0, "sofort_bei_abhaken": true}
```

- `live` (Standard für interaktive Geräte): Push sofort, solange verbunden; nicht verbunden → nichts gepusht, Abruf liefert den aktuellen Stand.
- `zeitplan` (Standard für PicPak): Uploads nur zu den Zeiten (Ortszeit `POCKET_CONCIERGE_TZ`), bei Abhaken einer gezeigten Karte (falls `sofort_bei_abhaken`) und, wenn `takt_min > 0`, zusätzlich alle `takt_min` Minuten frühestens zum nächsten Aufwachen des Rahmens. `rotation` = Kartentypen in Reihenfolge; an jedem Zeitpunkt die nächste Karte der Rotation, die es aktuell gibt (Datumsschlüssel nur am Rahmentag, Wechsel 05:30). Leere Rotation = neueste zugestellte Karte (Verhalten Spec 020).

**Präsenz** (berechnet, nicht gespeichert): `online` = SSE-Strom offen, oder letzter Abruf jünger als `PKK_ONLINE_S` (Standard 120 s), oder (Push-Broker) Zeitpunkt vor `naechstes_wecken` + 10 min nach einem erfolgreichen Upload. Wechsel offline → online löst **Aktivieren** aus.

### `matrix`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `typ` | TEXT | → `typen.name` |
| `geraet` | TEXT | → `geraete.id` |
| `an` | INTEGER | 1 = AN |

PK (`typ`, `geraet`). Fehlender Eintrag = AUS.

### `karten`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | INTEGER PK | stabile Karten-ID |
| `schluessel` | TEXT UNIQUE | Kartenschlüssel; ohne Angabe `kv-<id>` |
| `quelle`, `typ`, `thema` | TEXT | |
| `job` | TEXT | Job-Bezug (pocket-server) |
| `aktuell` | INTEGER | `seq` der aktuellen Fassung |

### `fassungen`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `seq` | INTEGER PK AUTOINCREMENT | globaler Cursor (Bestandskarten übernehmen ihre `seq`) |
| `karte` | INTEGER | → `karten.id` |
| `nummer` | INTEGER | Fassungsnummer je Karte (1, 2, …) |
| `body` | TEXT | geprüfte Karte (DSL-JSON) inkl. Vormerkungen (`done: true, pending: true`) |
| `vertraulichkeit` | TEXT | wirksam |
| `abgeleitet` | INTEGER | 1 = vom Kartenverteiler (Vormerkung), 0 = von der Quelle |
| `ts` | REAL | |

### `zustellungen`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `seq` | INTEGER | → `fassungen.seq` |
| `geraet` | TEXT | |
| `ergebnis` | TEXT | `zugestellt`, `zurueckgehalten`, `entfernt` (PicPak: bleibt `zugestellt`, `grund` = `schatten` bzw. `hochgeladen ok HTTP 200`) |
| `grund` | TEXT | `typ-aus`, `vertraulichkeit`, `gesperrt`, `neuer-typ`, HTTP-Ergebnis … |
| `bild` | TEXT | SHA-256 des PNG (PicPak) |
| `ts` | REAL | |

PK (`seq`, `geraet`). Abruf eines Geräts: `JOIN fassungen` mit `ergebnis='zugestellt' AND seq > cursor ORDER BY seq`.

### `bilder`

`sha` TEXT PK, `png` BLOB, `ts` REAL. Gelöscht, wenn keine Zustellung jünger als 30 Tage darauf zeigt.

### `interaktionen`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | TEXT PK | Kennung vom Gerät (`[A-Za-z0-9_-]{1,40}`) |
| `geraet`, `seq`, `aktion`, `eintrag`, `wert` | | `aktion` ∈ `choose`, `check`, `uncheck` |
| `ziel` | TEXT | Quelle, an die weitergegeben wurde |
| `ergebnis` | TEXT | `weitergegeben`, `schon-beantwortet`, `fehler:<art>` |
| `ts` | REAL | |

### `kopplungen`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | TEXT PK | |
| `code_hash` | TEXT | SHA-256 des Codes (8 Zeichen aus `23456789ABCDEFGHJKMNPQRSTUVWXYZ`) |
| `geheim_hash` | TEXT | SHA-256 des Abhol-Geheimnisses |
| `art` | TEXT | vom Gerät gemeldet |
| `zustand` | TEXT | `offen`, `bestaetigt`, `abgeholt`, `abgelaufen` |
| `geraet` | TEXT | nach Bestätigung |
| `schluessel` | TEXT | Klartext **nur** zwischen Bestätigung und Abholen (höchstens 10 min), danach geleert |
| `ablauf` | REAL | jetzt + 600 s |

### `anforderungen`

Nachfragen bei Quellen beim Aktivieren eines Geräts: `schluessel` TEXT PK, `quelle`, `geraet`, `ts`, `frist`. Höchstens eine je Schlüssel und 30 Minuten.

### `upload_zustand`

Je PicPak-Gerät als JSON, gleiche Felder wie `frame-push.json` (Spec 020): `hash`, `card`, `last_success`, `last_attempt`, `last_result`, `not_before`, `failures`, `wait`, `notified`, `requested`, `rotation_index`, `next_slot`.

### `protokoll`

| Feld | Typ | Bedeutung |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `ts` | REAL | |
| `akteur` | TEXT | `tailnet:<login>`, `github:eigentuemer`, `admin`, `karten`, Quelle |
| `ereignis` | TEXT | `start`, `geraet-angelegt`, `geraet-gesperrt`, `geraet-entsperrt`, `geraet-geaendert`, `geraet-entfernt`, `matrix`, `quelle-vorgabe`, `typ-neu`, `testkarte`, `kopplung`, `bestand-uebernommen`, `lockerung-ignoriert`, `geheimnis-abgelehnt` |
| `daten` | TEXT (JSON) | alt → neu, nie Schlüssel oder Karteninhalt |
| `prev`, `hash` | TEXT | `hash = SHA-256(prev ‖ kanonisches JSON(ts, akteur, ereignis, daten))`; Anker nach dem Aufräumen in `meta` |

### `meta`

`k` TEXT PK, `v` TEXT: `schema`, `bestand_uebernommen`, `protokoll_anker`, `aufgeraeumt`.

## Regeln

- **Wirksame Vertraulichkeit** = max(`quellen.vorgabe`, Angabe der Karte); Reihenfolge `offen` < `vertraulich`.
- **Zustellung** an Gerät g, wenn `g.zustand = aktiv` ∧ `matrix(typ, g) = an` ∧ Rang(wirksam) ≤ Rang(`g.freigabe`). Testkarten: nur Ziel-Gerät, ohne Matrix.
- **Neue Fassung** bei gleichem Schlüssel; Geräte, denen die vorige Fassung zugestellt war und die die neue nicht mehr bekommen dürfen, bekommen `entfernt` (SSE-Ereignis `entfernt`).
- **Aufbewahrung**: täglich Zustellungen, Interaktionen, Kopplungen, Anforderungen älter als 30 Tage löschen; dann Fassungen ohne Zustellung, die nicht aktuell sind, und Bilder ohne Verweis. Protokoll nach 90 Tagen mit Anker.

## Zustände

```plantuml
@startuml
!include stil.puml
hide empty description
[*] --> offen : Gerät startet\nKopplung
offen --> bestaetigt : Nutzer gibt\nCode ein
offen --> abgelaufen : 10 min
bestaetigt --> abgeholt : Gerät holt\nSchlüssel
bestaetigt --> abgelaufen : 10 min
abgeholt --> [*]
abgelaufen --> [*]
@enduml
```

Das Bild zeigt, warum ein Schlüssel nur kurz im Klartext existiert: nur zwischen Bestätigung und Abholen, höchstens 10 Minuten.
