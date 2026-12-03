# Anleitung: Rabbit R1 als Kartengerät

Der Rabbit R1 zeigt die Karten des Kartenverteilers, vor allem die Tageskarte, als eigene **Creation** (eine Webseite, die rabbitOS öffnet) im Kartenprofil `r1-240x282` ([Spec 028](../specs/028-tageskarte-playdate-r1/spec.md) B, Recherche zum Creations SDK in [research.md](../specs/028-tageskarte-playdate-r1/research.md)). Mit dem Rad gehst du durch die To-dos, die Seitentaste öffnet die Aktionen und hakt ab, gedrückt halten diktiert.

> **Stand:** gebaut, nicht auf einem echten R1 erprobt. Ob die WebView des R1 das Mikrofon freigibt und wie sich Rad und Taste anfühlen, zeigt erst der Test am Gerät.

## Was du brauchst

- Den öffentlichen Eingang über Tailscale Funnel (wie für die Anmeldung mit GitHub, [Anleitung](anleitung-github-login.md)); der R1 ist nicht im Tailnet. Adresse im Folgenden `https://<maschine>.<tailnet>.ts.net[:8443]` – mit `:8443`, solange der öffentliche Eingang dort liegt.
- Den Kartenverteiler ([Anleitung](anleitung-karten.md)).
- Für den QR-Code nichts weiter: `/karten/` zeichnet ihn beim Anlegen selbst im Browser (Spec 035). Nur für den Weg über das Terminal brauchst du auf deinem Rechner `qrencode` (z. B. `apt install qrencode`). **Nie einen Online-Generator** (auch nicht den von rabbit): Der QR-Code enthält den Geräteschlüssel.

## 1. Öffentliche Geräte-API einschalten (nur durch dich)

Standard ist aus: Von außen gibt es weder `/r1/` noch die Geräte-API. Für den R1 brauchst du **beide** Schalter; jeder allein öffnet nichts ([ADR 66](arc42/15-anhang.md#b-alle-architekturentscheidungen)).

| Schalter | Datei | Wirkung |
| --- | --- | --- |
| `POCKET_FRONTDOOR_GERAETE_PUBLIC=1` | `/etc/pocket-concierge/pocket-concierge.env` | Frontdoor reicht `/r1/` und `/inbox`, `/events`, `/interaction`, `/task-text`, `/rec/…` von außen an pocket-server durch, gebremst (20 Anfragen/s); dazu seit Spec 037 die Gerätecode-Kopplung (`/geraet/v1/kopplung` mit 6 Anfragen/min, `/geraet/v1/kopplung/abholen`) für den Playdate ([ADR 72](arc42/09-architekturentscheidungen.md)); übrige `/geraet/…` und `/assets/…` bleiben 404 |
| `PDC_PUBLIC_DEVICES=1` | `/etc/pocket-concierge/server.env` | pocket-server nimmt diese Pfade von außen an, die Geräte-API **nur mit Geräteschlüssel `pkd_…`**; das gemeinsame Token (`PDC_TOKEN`) und Web-Sitzungen gelten dort nie |

Danach `sudo pocket-update` und `pocket-status`. Prüfen von einem Rechner außerhalb des Tailnets: `https://<maschine>.<tailnet>.ts.net[:8443]/r1/` zeigt die Schlüsseleingabe; `curl -s -o /dev/null -w '%{http_code}' https://…/inbox` liefert `401`.

Zurück: beide Werte auf `0` (oder Zeilen löschen), `sudo pocket-update`.

## 2. Gerät anlegen

1. Auf `/karten/` (im Tailnet) **Gerät mit Schlüssel**: Art **Rabbit R1**, Name z. B. „R1“. Profil `r1-240x282`, interaktiv, Push wie die Web-UI. Der Schlüssel `pkd_…` erscheint genau einmal, darunter gleich der QR-Code (Schritt 3); lass die Seite offen, bis der R1 gekoppelt ist.
2. **Matrix**: `heute` ist beim neuen R1 schon an (am Abend mit Abschluss, Spec 041); Antworten, Fragen, Erinnerungen und Quittungen kommen als Overlays von selbst (Spec 040). Freigabe `offen` oder `vertraulich`.

## 3. QR-Code erzeugen

**Weg A – direkt auf `/karten/` (empfohlen, [Spec 035](../specs/035-r1-qr-karten/spec.md)):** Nach dem Anlegen eines Rabbit R1 zeigt die Seite unter dem Schlüssel den QR-Code. Er entsteht nur in deinem Browser (Bibliothek `qrcode-generator`, vom Kartenverteiler selbst ausgeliefert, kein fremder Dienst); der Schlüssel geht dabei durch kein Terminal und keinen Agenten und wird nirgends gespeichert. Das Feld **Adresse der Creation** ist mit der Adresse der Seite vorbelegt (`https://<maschine>.<tailnet>.ts.net/r1/`). Liegt der öffentliche Eingang noch auf `:8443`, ergänze den Port dort; der QR-Code passt sich sofort an. Mit dem R1 scannen, nicht fotografieren oder teilen, danach **ausblenden**.

**Weg B – im Terminal mit `tools/r1_qr.py`:** Auf deinem Rechner im Repo (der Schlüssel wird abgefragt, nicht als Argument übergeben):

```bash
python3 tools/r1_qr.py --url https://<maschine>.<tailnet>.ts.net[:8443]/r1/
```

Beide Wege bauen denselben Inhalt wie der QR-Generator des Creations SDK (JSON mit `title`, `url`, `description`, `iconUrl`, `themeColor`, Fehlerkorrektur L); das Werkzeug und zeichnet ihn mit `qrencode` ins Terminal (`--png datei.png` für eine Bilddatei, `--json` nur das JSON). Der Schlüssel steht im Fragment der URL (`…/r1/#k=pkd_…`): Er geht nie an den Server und in kein Protokoll.

## 4. Koppeln

1. Den QR-Code mit dem R1 scannen (Kamera bzw. „Creation hinzufügen“ in rabbitOS). Der R1 öffnet die Creation; sie übernimmt den Schlüssel in den verschlüsselten Speicher des R1 (`creationStorage.secure`, sonst `localStorage`) und entfernt ihn sofort aus der Adresse.
2. Die Creation zeigt „bereit“ und die Karten. Auf `/karten/` ist der R1 jetzt verbunden; eine **Testkarte** an das Gerät prüft die Zustellung.
3. QR-Code auf `/karten/` ausblenden bzw. QR-Bild oder Terminalausgabe löschen.

Ohne QR-Code geht es auch: `/r1/` am R1 öffnen und den Schlüssel einmal eintippen.

## 5. Bedienung

| R1 | Rechner (Test) | Wirkung |
| --- | --- | --- |
| Rad | ↑ ↓ | Fokus über die To-dos; im Overlay die Auswahl. Kein Eintrag mehr: Rest der Karte, dann vorige (hoch) bzw. nächste Karte (runter) |
| Seitentaste kurz | Enter | Aktionen öffnen bzw. bestätigen; Abhaken ist also zweimal drücken (sofort „vorgemerkt“) |
| „Zurück“ im Overlay, Tippen daneben | Escape | Overlay schließen |
| Seitentaste halten | Leertaste halten | Diktat; beim Loslassen geht es an den Server, die Antwort kommt als Karte (am R1 als Text, siehe unten) |
| Eintrag antippen | Klick | Fokus und Aktionen |
| – | ← → | blättern |

Diktate gehen nie verloren, wenn das Netz fehlt: Sie warten auf dem Gerät (IndexedDB), bis der Server sie hat, und gehen im Hintergrund raus, sobald es wieder geht (Neuversuch mit wachsender Pause bis 5 Minuten, sofort wenn das Gerät wieder online meldet, beim nächsten Start ebenfalls). Die Fußzeile zeigt dabei z. B. „sende 12/48 KB · 2 warten“. Doppelt gesendete Aufnahmen erkennt der Server an ihrer ID.

### Diktat am R1 (Spec 046)

Am R1 erkennt rabbitOS die Sprache selbst: Beim Halten der Seitentaste zeigt die Creation ein Fenster „Ich höre zu …“ mit den Sekunden, nach dem Loslassen „verarbeite …“; der erkannte Text geht wie eine getippte Eingabe an den Server, die Quittung kommt als Karte. Ein Klick oder Zurück beendet das Zuhören ebenfalls. Kommt binnen 12 s kein Text, steht „Keine Antwort von der Spracherkennung“ da (Diagnose im Journal von pocket-server, `stt_timeout`); „Nichts verstanden“ heißt, das System hat keinen Text erkannt. Welcher Weg genutzt wurde, steht im Journal: `journalctl --user -u pocket-server | grep Diktat-Diagnose` zeigt je Diktat `weg: bruecke` (Spracherkennung von rabbitOS) oder `weg: mikrofon` (eigene Aufnahme, Rückfall ohne Brücke).

Dafür nutzt die Creation die Sprachbrücke `CreationVoiceHandler` von rabbitOS. Sie ist im Creations SDK **nicht dokumentiert** und kann mit einem Update von rabbitOS wegfallen; dann versucht die Creation wieder das Mikrofon direkt (am R1 meist erfolglos, mit Meldung nach 5 s). Der Ton geht dabei vom Gerät an die **Cloud von Rabbit**, nicht an deine Instanz. Willst du das nicht:

| Schalter | Datei | Wirkung |
| --- | --- | --- |
| `PDC_R1_STT=aus` | `/etc/pocket-concierge/server.env` | Langes Drücken zeigt „Diktat am R1 aus“ und nimmt nichts auf (Standard `rabbit`) |

Danach `sudo pocket-update`; die Creation liest den Wert beim nächsten Start aus `/r1/config.json`. Im Browser am Rechner gibt es die Brücke nicht: Dort nimmt die Leertaste weiter per Mikrofon auf und lädt den Ton hoch (mit `aus` ebenfalls nicht).

## 6. Sperren

Auf `/karten/` das Gerät **sperren**: binnen 5 s bekommt der R1 `401` und zeigt wieder die Schlüsseleingabe. Neu koppeln heißt: neues Gerät anlegen, neuer QR-Code.

## Am Rechner ausprobieren

Im Tailnet `https://<maschine>.<tailnet>.ts.net/r1/` öffnen, Schlüssel eines Test-Geräts eingeben. Die Seite zeigt 240×282 Pixel, ganzzahlig vergrößert; Tasten wie in der Tabelle. Das Mikrofon braucht HTTPS.
