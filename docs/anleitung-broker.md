# Anleitung: Rechte-Broker einrichten und benutzen

Der Rechte-Broker ist der sichere Ort für Tokens und Passwörter von Pocket Concierge ([Spec 005](../specs/005-rechte-broker/spec.md)). Du trägst Geheimnisse auf einer eigenen Seite ein, Rollen bitten um Zugang, du gibst frei, und der Broker benutzt das Geheimnis stellvertretend, ohne dass eine Rolle es je sieht. Die Werte liegen verschlüsselt in **OpenBao**, einem Tresor auf deinem Server. Diese Anleitung braucht kein Vorwissen; die Einrichtung dauert etwa 15 Minuten.

Platzhalter in spitzen Klammern ersetzt du durch deine Werte. Trage deine Werte nie in ein Repo, einen Chat oder eine Inbox ein.

| Platzhalter | Bedeutung |
| --- | --- |
| `<maschine>` | Name des Servers in Tailscale |
| `<tailnet>` | Name deines Tailnets (Tailscale-Admin-Konsole, **DNS**) |
| `<benutzer>` | Admin-Kennung auf dem Server |
| `<rolle>` | Name einer Rolle, z. B. die Bau-Rolle |

Die Seite des Brokers: **`https://<maschine>.<tailnet>.ts.net/broker/`**, nur im Tailnet. Aus dem Internet (Funnel) gibt es sie nicht.

## Was du brauchst

- Ein Gerät im Tailnet mit einem Browser, der Passkeys kann (aktuelle Versionen von Safari, Chrome, Firefox, Edge; iPhone, Android, Mac, Windows).
- Deinen Tailscale-Login in der Allowlist der Web-UI (`PDC_ALLOWED_LOGINS` in `/etc/pocket-concierge/server.env`) und das Passwort der Web-UI. Das hast du schon, wenn du die Web-UI im Tailnet nutzt.
- Einen **Passwortmanager** und **Papier und Stift** für den Unseal-Schlüssel.

## 1. Nach dem Update prüfen

Nach `sudo pocket-update` am Terminal:

```bash
pocket-broker status
```

Erwartet: „Broker: läuft, OpenBao active, Tresor nicht eingerichtet …, Passkeys 0 (Einrichtungsmodus offen)“. Steht dort „OpenBao inactive“ oder „nicht erreichbar“, zeigt `journalctl -u openbao -n 50` den Grund (meist: Download fehlgeschlagen; `sudo pocket-update` erneut).

## 2. Ersten Passkey anlegen

Mach das **gleich nach dem Update**: Solange es keinen Passkey gibt, ist der Einrichtungsmodus offen (Abschnitt „Sicherheit“).

1. Im Tailnet `https://<maschine>.<tailnet>.ts.net/broker/` öffnen. Ohne Anmeldung leitet die Seite zur Anmeldung der Web-UI weiter; danach zurück zu `/broker/`.
2. Unter **Einrichtung** einen Namen vergeben (z. B. „Handy“) und **Ersten Passkey anlegen** klicken.
3. Das Gerät fragt nach Fingerabdruck, Gesicht oder PIN. Bestätigen.
4. Die Seite meldet „Erster Passkey angelegt. Einrichtungsmodus ist jetzt zu.“ Der Concierge bekommt dazu einen Hinweis.

Tipp: Lege gleich einen **zweiten Passkey** auf einem anderen Gerät an (Abschnitt **Passkeys**, „Weiteren Passkey anlegen“; vorher mit dem ersten bestätigen). Dann sperrt dich ein verlorenes Handy nicht aus.

## 3. OpenBao initialisieren und den Unseal-Schlüssel sichern

1. Unter **Einrichtung** auf **OpenBao initialisieren** klicken und bestätigen. Hast du gerade den Passkey angelegt, gilt die Bestätigung noch; sonst fragt die Seite nach dem Passkey.
2. Die Seite zeigt den **Unseal-Schlüssel** (eine lange Zeichenfolge, endet meist auf `=`). **Er erscheint genau einmal.** Der Server speichert ihn nicht.
3. Sichere ihn **jetzt** zweimal:
   - im **Passwortmanager** als neuen Eintrag „Pocket Concierge Broker Unseal“ (zum Einfügen nach jedem Neustart),
   - auf **Papier** (sorgfältig abschreiben, Groß- und Kleinschreibung beachten) und an einem sicheren Ort aufbewahren.
4. Den Schlüssel zur Kontrolle in das Feld darunter einfügen und **Gesichert** klicken. Die Seite vergleicht nur im Browser und löscht ihn dann aus der Anzeige.

Danach steht oben „Tresor: entsperrt“. Ohne diesen Schlüssel lässt sich der Tresor nach einem Neustart nicht mehr öffnen, und die Geheimnisse sind verloren. Es gibt bewusst keinen Ersatzschlüssel auf dem Server.

## 4. Geheimnis eintragen

### HTTP-Zugang (z. B. Bilderrahmen-Dienst)

1. **Geheimnisse** → **HTTP-Zugang anlegen oder ersetzen** aufklappen.
2. Ausfüllen:

| Feld | Eintrag |
| --- | --- |
| Name | kurz, klein, z. B. `bilderrahmen-wohnzimmer` |
| Basis-URL | `https://<dienst>` (nur `https://`) |
| Methoden | z. B. `PUT` |
| Pfadmuster | z. B. `/api/push/v1/frames/{frame_id}/image` (eins je Zeile; `{name}` = Attribut, `*` = ein Pfadteil) |
| Kopfzeile | `Authorization: Bearer {secret}` (Standard) |
| Attribute | nicht geheime Werte, z. B. `frame_id=<id-des-rahmens>` |
| Token-Präfix (optional) | fester Anfang der Tokens des Dienstes; der Broker entfernt alles mit diesem Anfang aus Antworten |
| Wert | das Token |

3. **Speichern**. Fragt die Seite nach dem Passkey: bestätigen, sie speichert danach von selbst.

Der Wert ist ab jetzt **nicht mehr lesbar**, auch nicht für dich. Angezeigt werden nur Name, Ziel und die letzten vier Zeichen. Neues Token: dasselbe Formular mit „vorhandenes ersetzen“.

### Dienst-Zugang (z. B. GitHub-Anmeldung für pocket-server)

Für Dienste des Servers, die Zugangsdaten selbst brauchen. Das ist der einzige Fall, in dem ein Wert den Broker verlässt: als Datei, die nur dieser Dienst lesen kann, nie an eine Rolle. Schritt für Schritt für GitHub: [anleitung-github-login.md](anleitung-github-login.md), Schritt 5.

## 5. Freigeben

Eine Rolle fragt an, z. B.:

```bash
pocket-secret request bilderrahmen-wohnzimmer --zweck "Tagesbild hochladen" --dauer 30d
```

Der Concierge bekommt einen Hinweis und sagt dir Bescheid. Auf `/broker/` unter **Offene Anfragen**:

- Dauer wählen (1 Stunde, 1 Tag, 7 Tage, 30 Tage, bis Widerruf) und **Freigeben** (mit Passkey), oder
- **Ablehnen** (ohne Passkey, mit optionaler Begründung).

Direkt freigeben ohne Anfrage: **Aktive Freigaben** → „Freigabe direkt anlegen“ (`rolle:<rolle>`, Geheimnis, Dauer).

Jederzeit ohne Passkey: **Entziehen** bei einer Freigabe, oder oben **Alles sperren** (stoppt sofort jede Nutzung). „Sperre aufheben“ und „Verlängern“ brauchen den Passkey.

Die Rolle benutzt das Geheimnis dann so (sie sieht das Token nie):

```bash
pocket-secret http bilderrahmen-wohnzimmer PUT '/api/push/v1/frames/{frame_id}/image' \
  --data-file bild.png --header 'Content-Type: image/png'
```

## 6. Nach einem Neustart entsperren

Nach jedem Neustart des Servers (oder von OpenBao) ist der Tresor **versiegelt**. Rollen bekommen bis dahin „versiegelt“, nichts wird gesendet. Der Concierge schickt dir eine Karte **„Broker entsperren“**.

1. Im Tailnet `/broker/` öffnen, oben **Mit Passkey bestätigen**.
2. Unter **Tresor entsperren** den Unseal-Schlüssel aus dem Passwortmanager einfügen, **Entsperren**.
3. Oben steht „Tresor: entsperrt“. Freigaben und Geheimnisse sind unverändert.

Der Broker reicht den Schlüssel direkt an OpenBao weiter und speichert oder protokolliert ihn nicht. Nach 5 falschen Versuchen in 15 Minuten pausiert das Entsperren 15 Minuten, und der Concierge bekommt einen Hinweis.

Am Terminal geht es auch: `sudo env BAO_ADDR=unix:///run/openbao/openbao.sock bao operator unseal`.

## 7. Protokoll

Unten auf der Seite: jedes Ereignis (Anlegen, Anfragen, Freigaben, Nutzung mit Ziel und Ergebnis, Entsperren, Passkeys), filterbar nach Rolle, Geheimnis und Ereignis. „Verkettung: unverändert“ heißt, dass niemand Einträge verändert oder gelöscht hat. Werte stehen nie im Protokoll. `pocket-status` zeigt eine Zusammenfassung.

## 8. Notfall und Wiederherstellung

| Lage | Was tun |
| --- | --- |
| Verdacht, dass etwas missbraucht wird | `/broker/` → **Alles sperren**, oder am Terminal `sudo pocket-broker lock`. Zusätzlich den Tresor versiegeln: `sudo pocket-broker seal`. Danach Protokoll ansehen, betroffene Tokens beim Dienst neu erzeugen und im Broker ersetzen. |
| Token irgendwo im Klartext gesehen (Chat, Datei) | Gilt als kompromittiert: beim Dienst ein neues erzeugen, im Broker ersetzen, das alte beim Dienst widerrufen. |
| Ein Passkey verloren, ein zweiter vorhanden | Mit dem zweiten bestätigen und den verlorenen unter **Passkeys** entfernen. |
| Alle Passkeys verloren | Am Terminal `sudo pocket-broker passkey-reset`. Danach ist der Einrichtungsmodus offen: sofort einen neuen Passkey anlegen (Schritt 2). Geheimnisse und Freigaben bleiben. Mit Härtung H1 (als Admin-Kennung): danach `sudo pocket-broker setup-code` und den Code beim ersten Passkey eingeben ([Anleitung Härtung](anleitung-haertung.md)). |
| Unseal-Schlüssel nur noch auf Papier | Damit entsperren und neu in den Passwortmanager übertragen. |
| Unseal-Schlüssel ganz verloren | Die Geheimniswerte sind nicht wiederherstellbar (gewollt). `sudo pocket-broker reset-vault --yes` legt die alten Tresordaten beiseite und startet OpenBao leer. Dann Schritt 3 (neu initialisieren) und alle Tokens bei den Diensten neu erzeugen und eintragen. Freigaben und Protokoll im Broker bleiben. |
| Einrichtung meldet „unvollständig“ | Wie „Unseal-Schlüssel verloren“: `sudo pocket-broker reset-vault --yes`, dann neu initialisieren. |
| Server aus Sicherung wiederherstellen | Tresordaten liegen verschlüsselt in `/var/lib/openbao/data`, Broker-Daten in `/var/lib/pocket-broker`. Nach dem Zurückspielen und `sudo pocket-update` mit dem Unseal-Schlüssel entsperren. Ist der Server neu aufgesetzt, fehlt das verschlüsselte AppRole-Credential (`/etc/credstore.encrypted/`); dann wie „Unseal-Schlüssel verloren“ neu einrichten. |
| Broker abschalten | `POCKET_CONCIERGE_BROKER=0` in `/etc/pocket-concierge/pocket-concierge.env`, `sudo pocket-update`. Daten bleiben. |

## Sicherheit, ehrlich

- **Was der Broker schützt:** Geheimnisse liegen nicht mehr in Dateien oder Chats der Rollen, erscheinen nicht in Verläufen und gehen nur an das freigegebene Ziel. Eine Kopie der Platte oder ein Snapshot verrät ohne den Unseal-Schlüssel nichts.
- **Was er (noch) nicht schützt:** Bis zur Härtung H1 ([Spec 016](../specs/016-haertung-h1/spec.md)) hat die Kennung der Rollen `sudo` ohne Passwort. Eine Rolle mit Shell könnte damit den Speicher des laufenden, entsperrten Brokers lesen. Der Passkey verhindert aber, dass sie Freigaben erteilt oder Geheimnisse einträgt, ohne dass du es merkst.
- **Einrichtungsmodus:** Bis zum ersten Passkey kann jeder, der die Seite im Tailnet erreicht, den ersten Passkey anlegen; ohne H1 theoretisch auch ein lokaler Prozess (mit H1 nur mit Einmal-Code vom Terminal). Deshalb den ersten Passkey sofort anlegen und unter **Passkeys** prüfen, dass nur deine da sind. Wer das Fenster schließen will: `POCKET_CONCIERGE_BROKER_SETUP_MODE=0` und nur kurz zum Anlegen auf `1`.

## Für Neugierige

OpenBao läuft unter eigener Kennung `openbao`, nur über einen Unix-Socket (kein Netzwerkport, keine eigene Web-Oberfläche), mit Shamir-Siegel 1 von 1. Der Broker (`pocket-broker`, eigene Kennung) meldet sich per AppRole an; dessen Zugangsdaten liegen als verschlüsseltes systemd-Credential und nützen ohne Unseal-Schlüssel nichts. Installiert wird eine festgelegte Version, deren Signatur und Prüfsumme `setup-host.sh` bei jeder Installation prüft. Einzelheiten: [research.md](../specs/005-rechte-broker/research.md), Abschnitte 10 bis 17.
