# Implementation Plan: Tageskarte auf Playdate und Rabbit R1

**Branch**: `spec-028a-playdate` (Teil A), `spec-028b-r1` (Teil B) | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary (Teil A)

Der Playdate-Client (`playdate/source/`) übernimmt die Bedienung der Web-UI (Spec 012): `renderer.lua` zeichnet `checklist`, sammelt Fokusziele, berechnet die Aktionen wie `render.js` und zeichnet Overlay und Fußzeilenhinweis. `main.lua` führt Fokus, Overlay und Vormerkungen, die Kurbel rastet alle 40°. `outbox.lua` sendet `check`/`uncheck`, `inbox.lua` ersetzt Fassungen mit gleichem `key`. Server und Kartenverteiler bleiben unverändert.

## Constitution Check

- Dünner Client: Der Playdate zeigt die Rückfall-`elements` des Servers, keine eigene Tageslogik. ✔
- Testbar ohne echte Abhängigkeiten: Syntaxprüfung mit Lua 5.4 und Rauch-Test mit Attrappen; Hardware ausdrücklich offen. ✔
- Generisch: Schlüssel nur in `config.lua` (nicht eingecheckt), Beispiel mit Platzhalter. ✔
- arc42 im selben Commit: Kap. 5, 12, 13. ✔

## Entscheidungen

1. **Rückfall statt Layout im Lua-Renderer.** Das Layout „Heute“ braucht Meta-Tiles und Bitmapschrift aus `assets/`, die der Playdate-Client noch nicht lädt (offener Punkt seit Spec 010). Die Rückfall-`elements` zeigen dieselben Daten (3 + 3) und sind heute verfügbar. Verworfen: Layout jetzt nachbauen (ohne Hardware nicht prüfbar, zu groß für heute Abend).
2. **Rastung 40° mit eigenem Zähler** über `playdate.getCrankChange()` statt `playdate.getCrankTicks()` (CoreLibs/crank): Die Kurbel muss je nach Lage zwischen Rastung (Fokus) und stufenlosem Scrollen wechseln; ein eigener Zähler liest die Änderung genau einmal je Frame und setzt bei Richtungswechsel zurück. 40° (9 Schritte je Umdrehung) liegt in der gewünschten Spanne 30–45° und lässt zwei Einträge pro Vierteldrehung zu.
3. **A-Druck im Overlay nimmt nicht auf.** Sonst könnte ein langes Bestätigen eine Aufnahme starten.
4. **Fokus bleibt bei neuer Fassung.** Nach dem Abhaken kommt die Karte neu (gleicher `key`); ohne diese Regel spränge der Fokus auf den ersten Eintrag zurück und mehrere To-dos nacheinander abzuhaken wäre mühsam.

## Betroffene Dateien (Teil A)

`playdate/source/main.lua`, `renderer.lua`, `inbox.lua`, `outbox.lua`, `config.example.lua`, `docs/anleitung-karten.md`, `docs/karten-dsl.md`, arc42 5, 12, 13, Devlog.

## Summary (Teil B)

`server/web/render.js` bekommt das Profil `r1-240x282`: `W` wird je Profil gesetzt, die Tageskarte zeichnet mit `r1Head` einen schmalen Kopf und nutzt die Zeilenregel aus Spec 026 mit 7 Zeilen; das Overlay wird schmal und bekommt „Zurück“. `clients/r1/` ist die Creation (HTML, JS, CSS, ohne Build und Bibliotheken), die `render.js` mitbenutzt. pocket-server liefert sie unter `/r1/` aus und öffnet die Geräte-API öffentlich nur mit `PDC_PUBLIC_DEVICES=1` und nur für `pkd_…`; die Frontdoor reicht die Pfade nur mit `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` durch, gebremst. Der Kartenverteiler kennt die Art `r1`. `tools/r1_qr.py` erzeugt den QR-Inhalt.

## Constitution Check (Teil B)

- Dünner Client: Die Creation rendert die Karten-DSL mit dem Referenz-Renderer; Logik bleibt auf dem Server. ✔
- Store-and-forward: Diktat mit ID, Chunks, `GET /rec/{id}` zum Fortsetzen, Ablage in IndexedDB. ✔
- Generisch und öffentlich: keine Adresse, kein Schlüssel im Repo; QR nur lokal zur Laufzeit. ✔
- Sicher im Betrieb: Audio nur an den eigenen Server; öffentlicher Weg nur hinter zwei Schaltern des Nutzers, Standard aus. ✔
- Testbar ohne echte Abhängigkeiten: node-Tests mit Attrappen, pytest, `nginx -t`; Hardware offen. ✔
- arc42 im selben Commit: 5, 6, 7, 8, 9 (ADR 66), 11, 12, 13, 14. ✔

## Entscheidungen (Teil B)

5. **Creation im Repo pocket-concierge (`clients/r1/`)** statt eigenem Repo: Sie hängt an `render.js`, den Assets und der Geräte-API und muss mit ihnen gleich versioniert und mit `pocket-update` eingespielt werden; ein eigenes Repo bräuchte Kopien oder einen Build. Ausgeliefert von pocket-server, damit Seite und API dieselbe Herkunft haben (kein CORS, CSP `connect-src 'self'`). Verworfen: GitHub Pages (fremde Herkunft, CORS, Schlüssel ginge an eine zweite Domain); Auslieferung als Seite per `pocket-site` (Frontdoor-Seiten brauchen immer eine Anmeldung).
6. **Zugang nur mit Geräteschlüssel, zwei Schalter**: Der R1 kann kein Tailnet und keinen GitHub-Login. Der Geräteschlüssel des Kartenverteilers ist schon je Gerät, gehasht gespeichert und sperrbar; er reicht als einziger Nachweis. Zwei Schalter (Frontdoor und pocket-server), damit ein Fehler an einer Stelle die API nicht öffnet. Das gemeinsame Token gilt von außen nie (sonst wäre ein altes, schwer zu sperrendes Geheimnis im Internet gültig). Kopplung per Gerätecode bleibt im Tailnet (sonst könnte jeder anonym Kopplungsanfragen stellen).
7. **Schlüssel im URL-Fragment des QR-Codes**: Fragmente gehen nicht an den Server und nicht ins Protokoll; die Creation entfernt es sofort. Verworfen: Query-String (Protokolle, Referer), Gerätecode-Kopplung öffentlich (siehe 6), Eintippen auf dem R1 (mühsam; bleibt als Rückfall).
8. **PCM aus dem AudioContext statt MediaRecorder**: kein Codec- und Containerrisiko in der WebView, direkt `s16le`, wie der Server es annimmt. Verworfen: WAV im Browser bauen (unnötig, der Server nimmt Roh-PCM mit Rate).
9. **„Zurück“ als Eintrag im Overlay**: Der R1 hat keine zweite Taste; Doppelklick ist laut SDK zwei `sideClick` und damit zu nah an „bestätigen“.
10. **Bremse in der Frontdoor** (`limit_req`, 20/s, Spitze 40, gesamt, weil hinter Funnel alle Anfragen von 127.0.0.1 kommen): begrenzt Abfragen falscher Schlüssel gegen den Kartenverteiler.

## Betroffene Dateien (Teil B)

`server/web/render.js`, `server/web/test/render.test.js`, `clients/r1/` (neu, mit Tests), `server/main.py`, `server/tests/test_r1.py`, `karten/pocket_karten/core.py` und `static/`, `host/lib/frontdoor.py`, `host/lib/frontdoor.sh`, `host/tests/test_frontdoor_generator.py`, `tools/r1_qr.py`, `.github/workflows/server.yml`, `docs/anleitung-r1.md` (neu), `docs/anleitung-karten.md`, `docs/karten-dsl.md`, `CLAUDE.md`, arc42 5, 6, 7, 8, 9, 11, 12, 13, 14, Devlog.
