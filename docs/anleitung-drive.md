# Anleitung: Google Drive nur lesend auf dem Server (Spec 057)

Rollen holen Dateien aus genau einem Ordner deines Google Drive auf den Server, zum Beispiel große PDFs für die Texterkennung. Die Google-Anbindungen in Claude laden nur bis etwa 10 MB, der Rechte-Broker gibt je Antwort höchstens 5 MB zurück; dieser Weg schafft standardmäßig bis 200 MB je Datei.

So funktioniert es: Ein kleiner Dienst `pocket-drived` läuft unter eigener Kennung und hat als Einziger die Zugangsdaten. Rollen rufen `pocket-drive ls` und `pocket-drive get`; der Dienst prüft, wer fragt, holt die Datei mit rclone und reicht sie durch. Der Zugriff ist nur lesend (`drive.readonly`) und nur auf den einen Ordner beschränkt. Es gibt keinen dauerhaft eingehängten Ordner, jede Abholung steht im Journal (Rolle, Pfad, Bytes).

Alle Werte unten sind Platzhalter. Trage echte IDs und Tokens nur auf `/broker/` ein, nie in Dateien, Chats oder Aufträge.

## 1. Google Cloud: eigene OAuth-App

Warum eine eigene App: rclone bringt eine gemeinsame Client-ID mit, die sich alle rclone-Nutzer weltweit teilen. Google drosselt sie stark; mit einer eigenen ID hast du dein eigenes Kontingent.

1. <https://console.cloud.google.com/> öffnen, oben **Projekt auswählen → Neues Projekt**, Name z. B. `pocket-drive`, anlegen und auswählen.
2. **APIs und Dienste → Bibliothek**, nach **Google Drive API** suchen, **Aktivieren**.
3. **Google Auth Platform** (früher „OAuth-Zustimmungsbildschirm“) öffnen und **Jetzt starten**:
   - App-Name z. B. `pocket-drive`, Support-E-Mail: deine Adresse.
   - Zielgruppe: **Extern**.
   - Kontaktdaten: deine Adresse. Bedingungen bestätigen, **Erstellen**.
4. Unter **Datenzugriff → Bereiche hinzufügen** den Bereich `.../auth/drive.readonly` wählen und speichern (rclone fragt ohnehin nur diesen an; so steht er auch im Zustimmungsbildschirm).
5. Unter **Zielgruppe → Veröffentlichungsstatus** auf **App veröffentlichen** klicken, sodass dort **In Produktion** steht.
   **Wichtig:** Im Modus „Testen“ verfallen die Refresh-Tokens nach 7 Tagen; danach meldet `pocket-drive` „invalid_grant“. Eine Prüfung durch Google brauchst du für die eigene Nutzung nicht.
6. Unter **Clients → Client erstellen**: Anwendungstyp **Desktop-App**, Name z. B. `pocket-drive`, **Erstellen**. Notiere **Client-ID** (`<client_id>`, endet auf `.apps.googleusercontent.com`) und **Clientschlüssel** (`<client_secret>`, beginnt meist mit `GOCSPX-`).

## 2. Auf deinem eigenen Rechner: Token holen

Der Server hat keinen Browser; das Token holst du einmal auf deinem Rechner.

1. rclone installieren: <https://rclone.org/install/> (z. B. `brew install rclone`, `winget install Rclone.Rclone` oder das zip von rclone.org). Eine aktuelle Version genügt.
2. Im Terminal (eine Zeile; unter Windows in PowerShell genauso):

   ```sh
   rclone authorize "drive" "<client_id>" "<client_secret>" --drive-scope drive.readonly
   ```

3. Es öffnet sich der Browser. Mit dem Google-Konto anmelden, dem das Drive gehört.
   Die Warnung **„Google hat diese App nicht überprüft“** ist hier normal: `drive.readonly` ist ein eingeschränkter Bereich, und die App ist deine eigene. Weiter über **Erweitert → Zu pocket-drive (unsicher)** und den Lesezugriff erlauben.
4. Im Terminal steht danach zwischen `Paste the following into your remote machine --->` und `<---End paste` eine Zeile JSON, etwa:

   ```text
   {"access_token":"<…>","token_type":"Bearer","refresh_token":"<…>","expiry":"<…>"}
   ```

   Diese ganze Zeile (von `{` bis `}`) ist `<token_json>`. Kopiere sie in die Zwischenablage, nicht in eine Datei.

## 3. Im Drive: den Ordner anlegen

1. In <https://drive.google.com/> einen Ordner anlegen, z. B. **Pocket Concierge**. Nur was darin (und in Unterordnern) liegt, sieht der Server.
2. Den Ordner öffnen. Die Adresse lautet `https://drive.google.com/drive/folders/<ordner_id>`; der Teil nach `folders/` (ohne `?…`) ist `<ordner_id>`.

## 4. Auf dem Server: einschalten

Nur nach Absprache, denn das spielt die aktuelle Fassung von Pocket Concierge ein.

1. In `/etc/pocket-concierge/pocket-concierge.env` eintragen:

   ```sh
   POCKET_CONCIERGE_DRIVE=1
   # optional:
   #POCKET_CONCIERGE_DRIVE_ROLES="<rolle> <rolle>"   # Standard: alle Rollen
   #POCKET_CONCIERGE_DRIVE_MAX_MB=200                # größte Datei
   #POCKET_CONCIERGE_DRIVE_TIMEOUT=600               # Sekunden je Abholung
   ```

2. `sudo pocket-update`. Das installiert rclone (festgelegte Version, Prüfsumme wird geprüft), legt die Kennung `pocket-drive` an, startet `pocket-drived` und macht `pocket-drived` beim Broker zum Auslieferungsziel.
3. `pocket-status` zeigt jetzt `Drive:   läuft, Zugang fehlt`.

## 5. Auf /broker/: den Dienst-Zugang anlegen

1. `/broker/` öffnen (im Tailnet oder von außen als Eigentümer), Tresor entsperrt.
2. **Dienst-Zugang anlegen** aufklappen, Vorlage **Google Drive nur lesend (pocket-drived, drive)** wählen. Dann steht dort:
   - Name: `google-drive`
   - Dienst: `pocket-drived` (fehlt er in der Liste, ist Schritt 4 noch nicht eingespielt; Seite neu laden)
   - Credential: `drive`
3. Die Felder füllen:

   | Feld | Wert |
   | --- | --- |
   | `TOKEN` | `<token_json>` aus Schritt 2, die ganze Zeile |
   | `ROOT_FOLDER_ID` | `<ordner_id>` aus Schritt 3 (Pflicht: ohne sie wäre das ganze Drive sichtbar) |
   | `CLIENT_ID` | `<client_id>` aus Schritt 1 |
   | `CLIENT_SECRET` | `<client_secret>` aus Schritt 1 |

   `CLIENT_ID` und `CLIENT_SECRET` gehören zusammen: Das Token aus Schritt 2 gilt nur mit dieser Client-ID.
4. **Speichern und ausliefern.** Der Broker legt die Werte in den Tresor und liefert sie als Datei nur an `pocket-drived` aus. Ein Neustart ist nicht nötig.

## 6. Prüfen

```sh
pocket-status                 # Drive:   läuft, Zugang ausgeliefert
sudo pocket-drive ls          # Inhalt des Ordners (root am Terminal darf nur auflisten)
```

In einer Rolle:

```sh
pocket-drive ls                                   # Ordner auflisten
pocket-drive ls Scans                             # Unterordner
pocket-drive get Scans/<datei>.pdf ~/eingang/     # holen, Name bleibt
pocket-drive get Scans/<datei>.pdf ~/x.pdf --force   # vorhandenes Ziel überschreiben
pocket-drive status
```

`get` schreibt nur ins eigene Home und überschreibt ohne `--force` nichts. Exit-Codes: 0 ok, 1 Fehler bei Drive (nicht gefunden, zu groß, Token abgelaufen, Abbruch), 2 Aufruf falsch, 69 Dienst nicht erreichbar, 75 später erneut (beschäftigt, Zeitlimit), 77 nicht erlaubt, 78 Zugang fehlt. Protokoll: `journalctl -u pocket-drived`.

## Wenn etwas nicht geht

| Meldung | Ursache und Abhilfe |
| --- | --- |
| `pocket-drived nicht erreichbar` | Schalter aus oder Dienst gestoppt: Schritt 4, `systemctl status pocket-drived` |
| `Kein Zugang: … nicht ausgeliefert` | Schritt 5 fehlt, oder der Tresor war bei der Auslieferung versiegelt: auf `/broker/` entsperren und den Zugang ersetzen |
| `Zugang unvollständig: …` | Feld fehlt oder falsch, etwa nur ein Teil des Token-JSON: Zugang auf `/broker/` ersetzen |
| `invalid_grant` | Token abgelaufen oder widerrufen. Meist stand die App auf „Testen“: Schritt 1.5, dann Schritt 2 wiederholen und den Zugang ersetzen |
| `Nicht gefunden` | Pfad prüfen (`pocket-drive ls`); bei allem: stimmt `<ordner_id>`? |
| `Datei zu groß` | `POCKET_CONCIERGE_DRIVE_MAX_MB` erhöhen und `sudo pocket-update` |
| Google-Dokumente fehlen in der Liste | Gewollt: geholt werden nur echte Dateien (PDF, Bilder, …), keine Docs/Sheets |

## Zugriff entziehen

- Sofort am Server: auf `/broker/` den Zugang `google-drive` löschen (die Datei bei `pocket-drived` verschwindet) oder `POCKET_CONCIERGE_DRIVE=0` und `sudo pocket-update`.
- Bei Google: <https://myaccount.google.com/permissions> → `pocket-drive` → Zugriff entfernen. Danach ist auch das Refresh-Token ungültig.

## Für Betreuer: rclone anheben

Version und SHA-256 stehen in `host/lib/drive.sh` (`RCLONE_DEFAULT_VERSION`, `RCLONE_DEFAULT_SHA256`). Beim Anheben `SHA256SUMS` der neuen Version von `https://downloads.rclone.org/v<version>/` laden, die Signatur mit dem Schlüssel von rclone prüfen (`https://rclone.org/KEYS`, Fingerabdruck `FBF7 37EC E9F8 AB18 604B D2AC 9393 5E02 FF3B 54FA`, `gpg --verify SHA256SUMS`) und die Zeilen für `linux-amd64.zip` und `linux-arm64.zip` eintragen. Eine abweichende Version ohne Änderung im Repo nur mit `POCKET_RCLONE_VERSION` und `POCKET_RCLONE_SHA256` in `pocket-concierge.env`.
