# Feature Specification: Playdate-Netz (Lesezeit, Netztest, Upload über TCP)

**Feature Branch**: `048-playdate-netz`

**Created**: 2026-12-03

**Status**: umgesetzt (Version 0.6.1, buildNumber 9), Hand-Probe auf echtem Gerät offen

**Input**: Befund vom Gerät mit 0.6.0 (Spec 047): Der Upload bleibt langsam, das Gerät zeigt „offline, neuer Versuch“. Dazu zwei Nachträge des Nutzers (03.12., über den Concierge): (1) „Das WLAN ist nicht langsam, warum braucht die Playdate so lange?“ Der Netztest soll das beantworten, Aufbau (Verbindung, TLS) getrennt von der Übertragung. (2) Eine gehaltene Verbindung für alle offenen Aufnahmen, Vorwärmen während der Aufnahme, `post_ms` in der Diagnose.

Baut auf Spec 028 (Store-and-forward), 037 (Kopplung, Einstellungen am Gerät), 042 (nur Tiles) und 047 (Keep-alive, Senden am Stück, Fenster „Senden“) auf. Betroffene arc42-Kapitel: 6 (Laufzeit: Upload), 8 (Konzepte: Netz des Playdate), 11 (Risiken: WLAN-Modul, TLS über TCP).

## Befund

Beobachtet am Gerät (0.6.0) und im Journal:

- **Nur ein alter Puffer-Eintrag lud hoch** (8-KB-Chunks aus 0.5.x). Jeder `PUT` von 8 KB brauchte 6–7 s; Chunks gingen 2–3 Mal, obwohl der Server jedes Mal 200 antwortete; Lücken bis 35 s; am Gerät „offline, neuer Versuch“. Der neue Weg (Spec 047, eine Anfrage) lief nie, weil der alte Eintrag die Schlange blockierte (FIFO). Im Journal stand kein `up_ms`.
- **Lesezeit eine Sekunde.** `net.lua` rief nie `setReadTimeout` auf. Laut Inside Playdate gilt für `http:read()` eine Vorgabe von **einer Sekunde** (Lua-API in Sekunden, C-API in Millisekunden), und der Abschluss-Callback kommt, „when all data has arrived or the request times out“. Kommt die Antwort des Servers später als 1 s nach dem Körper, endet die Anfrage mit Status 0. Die App hielt das für „offline“, verwarf die gehaltene Verbindung (neuer TLS-Aufbau) und schickte den Chunk noch einmal. Das passt zu „200 beim Server, trotzdem nochmal“.
- **WLAN schläft ein.** Die Pause der Outbox wuchs bis 60 s. Laut SDK (`playdate.network.setEnabled`) schaltet das Gerät das WLAN nach 30 s ohne Verkehr ab; der neue Aufbau zum Access Point „can take upwards of 10 seconds“. Lange Pausen machen also jeden Versuch noch teurer.

## Umfang

1. **Lesezeit**: `conn:setReadTimeout(30)` (nur wenn vorhanden). Der Wächter (60 s ohne Callback) bleibt. Status 0 ohne Fehlertext bleibt ein Fehlschlag. Gelesen wird nur, was `getBytesAvailable` meldet; ein `setRequestCallback` sammelt Daten schon während der Antwort (große Antworten hängen nicht am Lesepuffer).
2. **Pause und WLAN**: Pause höchstens 20 s; vor jedem neuen Versuch `playdate.network.setEnabled(true)` (`Net.wake`, höchstens alle 5 s). Inbox während wartender Aufnahmen höchstens alle 25 s (vorher 30 s); will eine Aufnahme gerade senden (keine Pause), fragt die Inbox gar nicht (Nachtrag: der Abruf darf den Upload nicht verzögern). Ein erzwungener Abruf (nach der Kopplung) geht immer.
3. **Alte Einträge**: Ab dem ersten fehlenden Chunk geht der ganze Rest als **ein** Chunk mit dem nächsten Index (über 512 KB in Stücken zu 512 KB); `done` meldet `chunks = next + 1`. Der Server setzt die Chunks nach Index sortiert zusammen und zählt die Dateien (`server/main.py`, `assemble`, `rec_done`); Test: 15 × 8 KB plus Rest ergibt die Datei byte-gleich. Die Lage jedes Chunks steht dann als `plan` im Eintrag (überlebt einen Neustart). Nicht zusammengelegt wird nach einem 413 (alter Server) und wenn der Server schon Chunks hinter der Lücke hat.
4. **Reihenfolge**: Interaktionen zuerst (untereinander in ihrer Reihenfolge), dann Aufnahmen, die **neueste** zuerst, ältere danach. Angefangene setzen nach dem Abgleich (`GET /rec/{id}`) fort.
5. **Messung**: Je Anfrage Bytes, ms, Status, Fehler. Je Aufnahme im `client` des `done` (höchstens 8 Schlüssel): `up_ms`, `kb`, `req`, `fails`, `kbps` (KB/s × 10), `conn_ms` (erste Anfrage dieses Laufs; bei TCP die Zeit bis `open`), `weg` (`http`, `tcp`, `tcp_http`), `post_ms` (Ende der Aufnahme bis Bestätigung, nur im selben App-Lauf). `chunks` steht im `done` selbst. Bei Fehlschlägen höchstens einmal je Minute `POST /rec/diag` `{why: "upload_fail", status, err, ms, kb, try, weg}`, gesendet, sobald wieder eine Anfrage durchging.
6. **Netztest** im Systemmenü (Fenster nur aus Tiles), nacheinander:
   - WLAN: Zeit bis zum Callback von `setEnabled(true)`.
   - HTTP Aufbau: gemerkte Verbindung verwerfen, `GET /rec/probe?n=0` auf frischer Verbindung (TCP, TLS, eine Runde; die HTTP-API meldet kein eigenes Connect-Ereignis).
   - HTTP hoch auf derselben warmen Verbindung: `PUT /rec/probe` mit 8, 32, 128 KB.
   - HTTP herunter: `GET /rec/probe?n=65536`.
   - TCP-API mit TLS: `PUT /rec/probe` mit 32 und 128 KB; Aufbau = Zeit bis zum `open`-Callback, Übertragung = `open` bis `getSentBytesPending() == 0`.
   - Am Gerät: WLAN-ms, Aufbau-ms (HTTP, TCP+TLS), KB/s je Größe und **netto** (HTTP: (128 − 8) KB / (ms128 − ms8), ohne den festen Aufwand je Anfrage; TCP: 128 KB / Sendezeit).
   - Diagnose in zwei Zeilen (je höchstens 8 Schlüssel): `{why: "netztest", http_conn, http_kbps, http128, down_kbps, tcp_conn, tcp_kbps, tcp128}` und `{why: "netztest2", wlan_ms, http8, http32, http_fix, tcp32, weg}`. KB/s × 10 als ganze Zahl, ms als ganze Zahl, −1 = gescheitert. pocket-server schreibt sie als „Netz-Diagnose“ ins Journal.
7. **Upload über die TCP-API** (Schalter, Standard HTTP): `nettcp.lua` baut die HTTP/1.1-Anfrage selbst (`PUT <pfad> HTTP/1.1`, `Host`, `X-Token`, `Content-Type: application/octet-stream`, `Content-Length`, `Connection: close`), schreibt den Körper in 4-KB-Blöcken (höchstens 8 KB stehen aus) und rechnet den Fortschritt aus `getSentBytesPending()`. Danach liest sie Statuszeile, Kopfzeilen und Körper (nach `Content-Length` oder bis der Server schließt; 30 s ohne Antwort = gescheitert) und ruft denselben Callback wie `Net.request`. Kommt `open` bzw. TLS nicht zustande, geht dieser Eintrag über HTTP (`weg = tcp_http`).
8. **Fenster „Senden“**: Über TCP echter Balken und „TCP 50 % · 130/259 KB“; über HTTP die Phasen aus Spec 047.
9. **Gehaltene Verbindung** (Nachtrag): Alle offenen Aufnahmen gehen nacheinander über dieselbe Keep-alive-Verbindung (neueste zuerst), ohne Neuaufbau dazwischen. Nach dem Leeren des Puffers bleibt sie bis zu 60 s offen (`Net.hold`), sonst 20 s; danach schließt `Net.update` sie aktiv (Akku). Die Frontdoor hält Verbindungen für `^/rec(/|$)` 90 s (`keepalive_timeout 90s`, nginx-Vorgabe wäre 75 s), also länger als die 60 s des Geräts.
10. **Vorwärmen** (Nachtrag): Beim Start der Aufnahme (B halten) baut die App die Verbindung im Hintergrund auf (`GET /rec/probe?n=0`) und wiederholt das während Aufnahme und Herunterrechnen alle 20 s, damit das WLAN nicht nach 30 s abschaltet und der Server die Verbindung hält. Nur wenn der eine Platz von `Net` frei ist, also nie während eines Uploads.
11. **Server**: `PUT /rec/probe` (liest und verwirft, höchstens 512 KB, sonst 413; `{"ok": true, "bytes": n}`), `GET /rec/probe?n=…` (n Null-Bytes, 0 bis 512 KB, sonst 400). Beide nur mit Geräteschlüssel wie die übrige Geräte-API, von außen über die Frontdoor-Location `/rec` (512 KB). `client_diag` erlaubt in Schlüsseln jetzt auch Ziffern nach dem ersten Zeichen (`http8`).
12. **Version** 0.6.1, buildNumber 9.

## Annahmen dieser Spec

- **Einheit der Lesezeit**: Inside Playdate nennt für `http:setReadTimeout` Sekunden (Lua), Vorgabe 1 s. Ob genau diese Lesezeit den Abbruch mit Status 0 auslöst (oder eine andere, nicht dokumentierte Zeit), sagt die Doku nicht ausdrücklich. **Hardware-Probe**: Mit 0.6.1 darf es kein „offline“ mehr geben, wenn der Server 200 liefert; im Journal kein doppelter Chunk.
- **Systemmenü**: Das SDK erlaubt höchstens **drei** eigene Einträge (`Neu koppeln`, `Server ändern`, `Netztest`). Ein Häkchen „Upload über TCP“ passt nicht mehr hinein. Deshalb schaltet **A im Ergebnis des Netztests** den Weg um („Weg HTTP · A: TCP · B: zu“), gespeichert im Spielspeicher (`settings.uploadTcp`, bleibt auch bei „Server ändern“ bis zum Löschen der Adresse). So entscheidet der Nutzer mit den Messwerten vor Augen.
- **TLS über die TCP-API** ist kaum dokumentiert: nur der Parameter `usessl` von `tcp.new`. Ob Zertifikatsprüfung und SNI wie bei `http` laufen, ob `write()` blockiert und ob `getSentBytesPending()` wirklich den Funkpuffer meint, zeigt erst die Hardware. Deshalb Standard HTTP, Rückfall auf HTTP bei gescheitertem Aufbau, und der Netztest misst beides.
- **Frontdoor und Funnel**: Vor der Frontdoor sitzt beim öffentlichen Eingang `tailscale funnel`; dessen eigene Leerlaufzeit ist nicht dokumentiert. Fällt die Verbindung dort früher, baut die App sie beim nächsten Senden neu auf (Hardware-Probe: `conn_ms` im `done`).
- **C-Tests**: Die Endpunkte `/rec/probe` sind schlichtes HTTP ohne Eigenheiten der Lua-App (nur `X-Token`, Körper roh, Antwort JSON bzw. Null-Bytes). Ein Netztest in C (eigene Spec, anderer Zweig) kann sie unverändert nutzen.

## Messplan

1. 0.6.1 aufs Gerät, im Systemmenü „Netztest“, Ergebnis abfotografieren; im Journal die zwei Zeilen „Netz-Diagnose … netztest“.
2. Eine Aufnahme von 30 s, Journal: `Aufnahme … Gerät meldet` mit `up_ms`, `kbps`, `conn_ms`, `post_ms`, `weg`.
3. Mit A auf TCP umschalten, Netztest und Aufnahme wiederholen; Fenster „Senden“ muss einen echten Balken zeigen.
4. Alter Puffer-Eintrag (falls noch vorhanden): Er muss als ein Chunk durchgehen (Frontdoor-Protokoll: ein `PUT …/chunk/N` mit großem Körper).

## Entscheidungsregel (Codec)

- Zeigt der Netztest **netto** etwa 1–2 KB/s auch für 128 KB in einer Anfrage, ist die Übertragung selbst der Engpass: Dann braucht es einen Codec (Opus in C, eigene Spec), weil nur weniger Bytes helfen.
- Ist netto deutlich höher und dominieren **Aufbau** (`http_conn`, `tcp_conn`, `wlan_ms`) oder der **feste Aufwand je Anfrage** (`http_fix`), hilft kein Codec. Dann zählen gehaltene Verbindung, Vorwärmen und eine Anfrage je Aufnahme (alles in dieser Spec).

## Bewertung (ehrlich)

- Die wahrscheinlichste Ursache der 6–7 s je 8 KB ist nicht die Funkstrecke, sondern die Kette aus 1-s-Lesezeit → Status 0 → Verbindung weg → neuer TLS-Aufbau → Chunk nochmal, verstärkt durch den alten 8-KB-Eintrag vorn in der Schlange. Das ist eine Vermutung aus Doku und Journal, keine Messung; der Netztest liefert die Zahlen.
- **Vorwärmen** spart den Aufbau nur, wenn er wirklich teuer ist (der Netztest zeigt es mit `http_conn` bzw. `tcp_conn`). Kosten: Akku, das Funkmodul bleibt während der ganzen Aufnahme an, höchstens etwa 2 min (Aufnahme bis 30 s plus Herunterrechnen, dann 60 s Halten). Risiko: Die Verbindung kann während der Aufnahme sterben; dann baut die App sie beim Senden neu auf, ohne Fehler am Gerät (der Ping ist ohne Callback-Folgen, Status 0 verwirft nur die Verbindung).
- Die TCP-API kann den Fortschritt ehrlich zeigen, ist aber am wenigsten dokumentiert. Bleibt sie auf Hardware unzuverlässig, bleibt HTTP der Standard und das Fenster zeigt Phasen.
- Netz aus C (eigener Zweig) ist die nächste Stufe, falls Lua selbst bremst; die Messwerte hier sind der Vergleich.

## Erfolgskriterien

- SC-001: Kein doppelter Chunk und kein „offline“ bei 200 vom Server (Journal, Hand-Probe).
- SC-002: Netztest zeigt Aufbau und netto für HTTP und TCP und schreibt zwei Diagnose-Zeilen.
- SC-003: Alte Einträge gehen in einer Anfrage, neue Aufnahmen vor alten.
- SC-004: Tests: `pytest -q playdate/tests`, `pytest -q server/tests/test_rec_netz.py`, `pytest -q host/tests/test_frontdoor_generator.py`.
