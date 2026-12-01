# Playdate-App „Pocket Concierge“

Dünner Client für Karten, Aktionen und Diktat (Lua, Playdate SDK 3.x). Alle Logik liegt auf dem Server; die App zeigt Karten nach der Karten-DSL (`docs/karten-dsl.md`), nimmt Sprache auf und lädt sie in Stücken hoch.

## Bauen: in der CI, nicht lokal

Der Workflow [`pdx-build.yml`](../.github/workflows/pdx-build.yml) baut die App bei jedem Push, der `playdate/` oder den Workflow ändert ([Spec 037](../specs/037-playdate-build-kopplung/spec.md)):

- Artefakt `PocketConcierge-<sha7>.pdx.zip` (Seite des Laufs unter *Artifacts*, 30 Tage) mit dem Ordner `Pocket Concierge.pdx/`.
- Bei einem Tag `playdate-v<version>` (z. B. `playdate-v0.3`) hängt dasselbe ZIP am Release zum Tag.
- Das SDK wird je Lauf von Panic geladen und per SHA-256 geprüft; es landet nie im Artefakt (SDK-Lizenz). PRs aus Forks bauen nicht.

Das Repo ist öffentlich, also auch das ZIP: Es enthält **keine Serveradresse und keinen Schlüssel**.

## Aufs Gerät und koppeln

Kurz: ZIP auf play.date/account/sideload hochladen, am Playdate unter Einstellungen → Spiele installieren, öffnen, Serveradresse eingeben, Code auf `/karten/` bestätigen. Ausführlich: [Anleitung Kartenverteiler, Abschnitt 6](../docs/anleitung-karten.md#6-playdate-installieren-und-koppeln-spec-037).

- **Serveradresse**: `host` oder `host:port`, Standard https (Port 443). Für den POC im LAN `http://` davor, z. B. `http://192.168.1.20:8000`. Ohne Pfad.
- **Kopplung**: Die App holt einen Code (`POST /geraet/v1/kopplung`), zeigt ihn groß und fragt im genannten Abstand nach (`/geraet/v1/kopplung/abholen`), bis du ihn auf `/karten/` bestätigt hast. Läuft der Code ab, kommt ein neuer.
- **Gespeichert** wird beides im Spielspeicher (`playdate.datastore`, Datei `settings`), sonst nirgends.
- **Systemmenü**: „Neu koppeln“ löscht Schlüssel und Karten und zeigt einen neuen Code; „Server ändern“ löscht auch die Adresse. Noch nicht gesendete Aufnahmen bleiben im Puffer.
- **Netzwerk**: Beim ersten Zugriff auf einen Server fragt der Playdate, ob die App ins Netz darf. Abgelehnt: In den Einstellungen des Geräts freigeben und in der App A drücken.
- **Erreichbarkeit**: Der Playdate kann kein Tailscale. Steht der Server im Netz, erreicht er ihn nur über den öffentlichen Eingang mit beiden Schaltern für Geräte von außen (`POCKET_FRONTDOOR_GERAETE_PUBLIC=1`, `PDC_PUBLIC_DEVICES=1`, ADR 66 und 72).

## Für Entwickler: `config.lua` (optional)

Wer selbst mit dem SDK baut, kann [`config.example.lua`](config.example.lua) nach `source/config.lua` kopieren (wird nie eingecheckt). `pdc` kompiliert sie, weil sie nicht importiert wird, zu einer eigenen `config.pdz`; `settings.lua` lädt sie beim Start mit `playdate.file.run` und `pcall`. Ihre Werte gehen vor dem Spielspeicher; mit `token` entfällt die Kopplung. Fehlt die Datei, startet die App normal. Die CI prüft beides: Build ohne `config.lua`, Wegwerf-Build mit `config.lua` (erzeugt `config.pdz`), und dass das Artefakt keine `config.pdz` enthält.

```bash
cp playdate/config.example.lua playdate/source/config.lua   # anpassen
pdc playdate/source "Pocket Concierge.pdx"
```

## Dateien

| Datei | Aufgabe |
| --- | --- |
| `source/main.lua` | Ablauf, Tasten, Kurbel, Systemmenü |
| `source/settings.lua` | Vorgaben, Spielspeicher, Adresse prüfen, Entwickler-Overlay |
| `source/pairing.lua` | Adresseingabe und Gerätecode-Kopplung |
| `source/net.lua` | eine HTTP-Anfrage gleichzeitig, Netzwerk-Erlaubnis, `401` |
| `source/inbox.lua`, `source/outbox.lua` | Karten abholen, Puffer für Aufnahmen und Interaktionen |
| `source/recorder.lua`, `source/renderer.lua` | Aufnahme, Karten zeichnen |

Netzwerk und Mikrofon gelten erst nach einem Test auf echter Hardware als bestätigt.
