# 13. Offene Fragen

> Teil der [Architektur nach arc42](README.md). Stand: Gesamtdurchgang 2026-11-30. Geschlossene Fragen stehen am Ende mit Datum und Antwort.

## Entscheidungen, die nur der Nutzer treffen kann

- **Wann umschalten?** Geräte neu koppeln und `PDC_KARTEN_MODE=karten`; PicPak-Upload (`POCKET_CONCIERGE_KARTEN_PICPAK=upload`) oder besser Bild-Abruf durch den Rahmen (`pull`, Spec 039, nach Abruf-Schlüssel und „Quelle testen“ im PikPakFeeder); Geräte-Eingänge in die Queue (`pocket-eingang-mode queue`); GitHub über den Broker (`pocket-github-mode broker`); 443 statt 8443. Alles ist gebaut und hat einen Rückweg (Kapitel 8).
- **Öffentliche Geräte-API einschalten?** Seit Spec 028 B gebaut (ADR 66): `/r1/` und die Geräte-API von außen nur mit Geräteschlüssel, hinter `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` und `PDC_PUBLIC_DEVICES=1` (Standard aus). Nötig für den Rabbit R1, später auch für G1 über die Mentra-Cloud, und für den Playdate (kein Tailscale), sobald der Server im Netz steht; seit Spec 037 (ADR 72) öffnen dieselben Schalter auch die Gerätecode-Kopplung, damit die App aus der CI sich am Gerät koppeln kann. Empfehlung: einschalten, sobald R1 oder Playdate genutzt werden; danach die Kopplung am Gerät auf echter Hardware prüfen.
- **Seitenrechte auch für Tailnet-Logins?** Heute darf jeder Login aus `PDC_ALLOWED_LOGINS` alles, auch `/broker/`. Mehrere Menschen im Tailnet bräuchten Rechte je Login.
- **Gastkonten und Architektur-Seite:** Konten mit „alle Seiten“ sehen auch private Repos auf `/architektur/`. Reicht die Seitenauswahl, oder braucht es „alle außer …“?
- **sudo-Passwort für die Admin-Kennung** als Standard bei H1?

## Zugang und Rechte

- **Nicht fälschbare Tailnet-Zone (ADR 48, entschieden, nicht gebaut):** Setzt `tailscale serve` mit einem Ziel `unix:/pfad` dieselben Kopfzeilen (`Tailscale-User-Login`, Löschen von außen) wie mit TCP? Wo liegt der Socket, wem gehört er (nur `tailscaled` als root und die Frontdoor-Kennung), was passiert beim Reload von nginx? Muss der Funnel-Eingang ebenfalls auf einen Unix-Socket? Wie verhält sich der gemeinsame Eingang auf 443?
- **H1b: eigene Kennung für pocket-server?** Damit wären Sitzungen, Kontenliste und das Client-Secret der OAuth App nicht mehr für Rollen lesbar bzw. fälschbar. Gleiches gilt für Kartenverteiler und Eingangs-Queue (heute Agenten-Kennung).
- **Härtung H1, weitere Fragen:** weitere Aktionen im Katalog (Netzwerk, Logs ohne Unit, Dateien als Eingaben mit Hash); eigene AppRole für Dienste, sobald die Agenten-Kennung kein root mehr ist.
- **GitHub-Login:** Liefert `GET /user` mit `read:user` im Betrieb wirklich `two_factor_authentication`? Ohne das Feld wird abgelehnt; die Probe-Anmeldung auf dem Server steht aus.
- **Step-up von außen:** Für den Broker entfallen (ADR 70). Braucht es einen Step-up für `/karten/` und `/eingang/`? Bietet GitHub für OAuth Apps künftig ein „erneut anmelden“ (wie `max_age`/`prompt=login` bei OpenID Connect), wäre das die Grundlage.
- **Absenderadresse bei Funnel:** laut Quellcode verlässlich (`X-Forwarded-For` vom Relay), aber nicht dokumentiert; Rückfall siehe [Spec 008, research.md](../../specs/008-zugang-von-aussen/research.md) Punkt 4.
- **Eigene Subdomains je Seite** statt Unterpfaden, damit Seiten getrennte Herkünfte haben (Risiko „gemeinsame Herkunft“)? Bräuchte eigene Zertifikate und Namen außerhalb von Tailscale.

## Broker und GitHub

- **Broker:** Nutzungsart „lesen“ (Empfehlung: nicht anbieten); Shamir 2 von 3 auf Wunsch (`bao operator rotate-keys`); Auto-Unseal nur auf Wunsch; Online-Sicherung von OpenBao (`pebbledb` nur bei gestopptem Dienst oder Snapshot); Rotation der AppRole-`secret_id`; Versiegeln über die Seite.
- **`pocket-update` und private Instanz-Repos:** Wie bekommt `pocket-update` Lesezugriff, wenn das PAT nur noch im Broker liegt (Spec 022, A9)? Heute holt der root-eigene Klon ein öffentliches Repo ohne Token.
- **GitHub-Regeln:** Ab wann lohnt `frei-nach-ci` für Default-Branches (braucht Checks auf Feature-Branches), wann die GitHub App (Bot-Identität, Reviews durch den Nutzer, Phase 7)? Soll der Spiegel auch Abrufe beantworten (Cache)?
- **Architektur-Seite:** Woher kommen „Laufend“ und „Freigaben nötig“ aus GitHub (PRs, Deploys), und wie meldet die Bau-Rolle laufende Unteragenten (`pocket-activity`, Hooks)? Der Weg steht (Profil „nur lesen“, ADR 58), gebaut wird er in Spec 022, Phase 6.

## Eingang, Karten und Geräte

- **Eingangs-Queue, weiter offen:** Ziehen die Rollen-Inboxen später in die Queue (Spec 002, FR-023)? Soll die Triage Termine erkennen und an `pocket-remind` vorschlagen? Mit Annahmen entschieden und änderbar (Spec 024): 90 Tage Aufbewahrung, Geparktes nie automatisch; Triage auch im Sparbetrieb, nie bei Pause; kein Schattenbetrieb.
- **Kartenverteiler, mit Annahmen entschieden und änderbar (Spec 023):** Vorgabe-Vertraulichkeit Concierge `offen`, andere `vertraulich`; Gastkonten sehen keine Karten, außer über ein eigenes Web-Gerät; Antworten als Overlay an alle interaktiven Geräte (ADR 74), Quittungen nur am Herkunftsgerät (ADR 63); 7 Tage Aufbewahrung ohne Bilder (ADR 76). Offen: ein eigener Schalter, der `/karten/` von außen auch ohne H1 auf „nur mindern“ stellt, falls gewünscht.
- **Antwortzeit:** Reicht der Weg über Watcher und Inbox, oder braucht der Concierge einen schnelleren Weckweg für Geräte-Eingaben?
- **Geräte-Ausgaben:** Erzeugt der Concierge sie selbst oder über Subagenten (Lagebild, je Gerätetyp)? Im POC selbst (ADR 25).
- **MentraOS-Miniapp:** direkt an den Server, und Transkription von MentraOS oder eigenes Audio? Welches E-Ink-Display wird die Referenz für Abruf-Geräte?
- **Bilderrahmen:** Wie oft ruft der Rahmen tatsächlich ab (`next_poll_eta` bzw. `X-Next-Poll-Eta` beobachten)? Reicht der Timeout von 4 s im Feeder am echten Rahmen (Spec 039, SC-004: ein Tag mit `pull` ohne Lücke)? Wann den Push-Zugang im Broker und `pocket-frame-push` zurückbauen? Ersetzt `picpak-400x300` langfristig 400×240 im Web?
- **Playdate-Client:** auf `assets/` umstellen (vorher prüfen, ob der Compiler UTF-8 in der `.fnt` und 1-Bit-PNGs mit Transparenz übernimmt); Aktionen-Overlay und Kurbel im Overlay sind seit Spec 028 A gebaut (auf Hardware prüfen); Layout-Karten im Lua-Renderer (bis dahin Rückfall-`elements`; Meta-Tiles als `imagetable` oder eigene Bilder?); Idee des Nutzers: zwei Tilemaps „normal“ und „Overlay“ statt Invertieren, mit SDK und Hardware vergleichen.
- **Tageskarte:** Variante „Als Nächstes“, Countdown, Auswahlregel für To-dos sind bewusst nicht Teil von Spec 013.
- **Schrift:** weitere Größen (6×12, groß für Zahlen), Proportionalschrift?

## Betrieb und Quota

- **Verbrauchsquelle:** Bleibt der Limit-Eintrag im Verlauf (`quotaLimits.resetsAt`) stabil, kommt eine dokumentierte Schnittstelle? Wie sieht die Wochen-Meldung im Terminal genau aus? Taugt die Gewichtung der Token als Schätzung, lässt sie sich mit der Statuszeile kalibrieren?
- **Erinnerungen:** weitere Wiederholungsregeln (monatlich, Ausnahmen, Enddatum) bei Bedarf; externer To-do- oder Kalenderdienst später über den Broker?
- **Container (Zielbild V2 der Vision):** Heute trennen Kennungen, Unix-Sockets und systemd-Härtung. Braucht es Container noch, oder ist das Zielbild damit erreicht?

## Geschlossen

| Frage | Geschlossen am | Antwort |
| --- | --- | --- |
| Queue-Technik: SQLite oder NATS/Redis? | 2026-11-30 | SQLite in eigenem Dienst `pocket-eingang` (ADR 62) |
| Passkeys (WebAuthn) als Anmeldung oder Step-up? | 2026-11-30 | nein (ADR 49) |
| Step-up im Tailnet? | 2026-11-30 | nein, die Tailscale-Identität reicht (ADR 47) |
| Sitzungsdauer öffentlich | 2026-11-30 | 7 Tage fest für GitHub-Sitzungen (ADR 45) |
| Bilderrahmen: Upload über den Broker, wann und wie oft? | 2026-11-30 | eigene Unit bzw. PicPak-Adapter, nach neuer Karte und um 05:30, nur bei geändertem Hash, höchstens 1/min (ADR 53, 59) |
| Bilderrahmen: Upload nach Zeitplan oder Abruf beim Aufwachen? | 2026-12-01 | Abruf beim Aufwachen über den PikPakFeeder, Prüfung der Karte bei jeder Meldung eines Geräts (ADR 73); Upload bleibt bis zum Umstellen |
| Bilderrahmen in Farbe? | 2026-11-30 | vier Farben, Themes `rot` und `gelb`, eigenes Layout (ADR 54) |
| Standard-Zone neuer Seiten | 2026-11-30 | `public`, `tailnet-only` nur als Ausnahme (ADR 52, Nachtrag) |
| Budgets je Rolle? | 2026-11-29 | keine; nur Budget der Nachtwartung (Spec 003, FR-015) |
| Rechte je Seite für weitere Menschen | 2026-11-30 | für GitHub-Konten gelöst (ADR 51); für Tailnet-Logins weiter offen (oben) |
| Quittung an alle Geräte | 2026-11-30 | nur am Herkunftsgerät (ADR 63) |
| Step-up bzw. Tailnet-Pflicht für rechte-erweiternde Änderungen auf `/karten/`? | 2026-12-01 | nein, der Eigentümer darf von außen alles, mit H1 nur mindern (ADR 75) |
| Geräte ohne Tailscale: eigener Zugang? | 2026-11-30 (teilweise) | eigene Geräteschlüssel (ADR 60); öffentliche Geräte-API weiter offen (oben) |
