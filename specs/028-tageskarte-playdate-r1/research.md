# Research: Rabbit R1 als Kartengerät (Spec 028 B)

Quelle: Repo `rabbit-hmi-oss/creations-sdk` auf GitHub, Stand Commit `62ef8b37de` (2025-09-08), gelesen am 2026-12-01 über die GitHub-API (nur lesen). Das README sagt selbst „Soon“; es gibt noch kein vollständiges SDK, nur `plugin-demo/` (mit `reference/creation-triggers.md`) und `qr/` (Generator für die Installations-QR-Codes). Alles hier ist gegen diese Quelle geprüft, nicht gegen ein echtes Gerät.

## 1. Was ist eine Creation?

Eine Webseite, die rabbitOS in einer WebView öffnet. Vorgaben aus `plugin-demo/reference/creation-triggers.md`:

- Fläche **240×282 px hochkant** („All creations MUST fit neatly within a 240x282px portrait screen“).
- Schwache Hardware: wenige DOM-Operationen, CSS-Transitionen statt JS-Animationen.
- Eingespeiste JavaScript-Kanäle: `PluginMessageHandler` (Nachrichten an den rabbit-Server, optional mit dessen LLM), `closeWebView`, `TouchEventHandler`, `window.creationStorage` (`plain` und `secure`, Werte Base64, je Plugin getrennt), `window.creationSensors.accelerometer`.

**Entscheidung:** Wir nutzen nur die Hardware-Ereignisse und `creationStorage.secure`. `PluginMessageHandler` und das LLM von rabbit bleiben ungenutzt: Diktat und Antwort laufen über den eigenen Server (Verfassung VI: Audio nur an Dritte, wenn ausdrücklich konfiguriert).

## 2. Ereignisse (Hardware)

Laut `creation-triggers.md`, Abschnitt „Hardware Button Events“, alle als `window.addEventListener(…)`:

| Ereignis | Auslöser | Unsere Belegung |
| --- | --- | --- |
| `sideClick` | Seitentaste (PTT) kurz | Aktionen öffnen bzw. im Overlay bestätigen (wie A) |
| `longPressStart` / `longPressEnd` | Seitentaste lang | Diktat: aufnehmen, solange gedrückt |
| `scrollUp` / `scrollDown` | Scrollrad | Fokus über die Einträge bzw. Auswahl im Overlay; am Rand der Karte vorige/nächste Karte |

Hinweis der Quelle: „Double click triggers two sideClick events ~50ms apart“. Deshalb ignoriert die Creation einen zweiten `sideClick` binnen 250 ms und jeden `sideClick` binnen 500 ms nach einem langen Druck (unbekannt, ob das Gerät nach `longPressEnd` noch einen Klick meldet).

Es gibt **keine Zurück-Taste**. Das Overlay bekommt im Profil `r1-240x282` deshalb einen letzten Eintrag „Zurück“; Tippen neben das Overlay schließt es ebenfalls (Touchscreen).

## 3. Mikrofon

`creation-triggers.md`, Überblick: „we can use standard mobile web technologies to access the microphone, camera, and speaker“. Das ist der einzige Satz zum Mikrofon; es gibt **keine eigene SDK-API für Audio oder Spracherkennung** (die Demo nutzt das Mikrofon nicht; `PluginMessageHandler` schickt nur Text an das LLM von rabbit).

**Ergebnis:** Diktat über `navigator.mediaDevices.getUserMedia({audio})` in der WebView. Ob rabbitOS die Berechtigung ohne Rückfrage erteilt und ob sie bei einer Seite von einer fremden Domain gilt, ist ungeprüft (Hardware-Test, Verfassung V). Voraussetzung ist ein sicherer Kontext (HTTPS), den der öffentliche Eingang über Tailscale Funnel liefert.

**Format:** Der Server nimmt am Ende einer Aufnahme `format` `u8` (Playdate) oder `s16le` (Browser), Rate 4000–48000 Hz (`server/main.py`, `rec_done`). Die Creation liest PCM direkt aus dem AudioContext (`ScriptProcessorNode`, ohne `MediaRecorder` und ohne Codec, weil unklar ist, welche Container die WebView des R1 aufnimmt), rechnet auf **16 kHz mono s16le** herunter (Mittelwert je Ausgabe-Sample als einfacher Tiefpass) und lädt in Chunks zu 32 KiB hoch, wie die Web-UI. Kein WAV-Kopf nötig.

## 4. Installation per QR-Code

`qr/final/js/app.js`: Der QR-Code enthält ein **JSON-Objekt** (`JSON.stringify` des Formulars) mit den Feldern `title`, `url`, `description`, `iconUrl`, `themeColor` (Standard `#FE5000`), Fehlerkorrektur L, Modus Byte. Der R1 öffnet nach dem Scannen `url` als Creation. Zusätzlich kann der Generator die Formulardaten als URL-sicheres Base64 im Parameter `jsondata` seiner eigenen Seite teilen; das betrifft nur den Generator, nicht den R1.

**Entscheidung:** `tools/r1_qr.py` erzeugt genau dieses JSON mit `url = https://<host>/r1/#k=<geräteschlüssel>` und zeichnet es lokal mit `qrencode` (falls vorhanden). Der Schlüssel steht im **Fragment**: Browser schicken Fragmente nie an den Server, also auch nicht in Zugriffsprotokolle; die Creation übernimmt ihn in `creationStorage.secure` (sonst `localStorage`) und entfernt ihn sofort mit `history.replaceState` aus der Adresse. Der QR-Code ist damit selbst ein Geheimnis: nie mit dem Online-Generator von rabbit oder einem anderen Dienst zeichnen, nach dem Scannen nicht aufheben.

## 5. Erreichbarkeit

Die Creation lädt die Seite über das Internet; der R1 ist nicht im Tailnet (rabbitOS erlaubt keine eigene VPN-App, Annahme). Die Geräte-API war bisher nur im Tailnet (Spec 023; arc42 Kapitel 13, „Öffentliche Geräte-API?“). Teil B öffnet deshalb hinter zwei Schaltern einen schmalen öffentlichen Weg (ADR 66): `/r1/` (statisch) und die Geräte-API, nur mit Geräteschlüssel.

## 6. Offene Punkte (nur am Gerät prüfbar)

- Mikrofonfreigabe in der WebView, Abtastrate des AudioContext, Verhalten von `ScriptProcessorNode`.
- Ob `longPressEnd` zuverlässig kommt, wenn die Taste losgelassen wird, und ob danach ein `sideClick` folgt.
- Ob `fetch` mit lesbarem `ReadableStream` (SSE über fetch) in der WebView dauerhaft offen bleibt, wenn der Bildschirm ausgeht; sonst Rückfall auf Abfrage alle 3 s (eingebaut).
- Ob `creationStorage` auch für eine Creation von einer eigenen URL bereitsteht (sonst `localStorage`, eingebaut).
