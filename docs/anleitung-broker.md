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

## Wie du bestätigst (Step-up)

Ansehen geht im Tailnet ohne Anmeldung: Deine Tailscale-Identität aus der Allowlist reicht. Alles, was Rechte erweitert oder den Tresor öffnet (OpenBao einrichten, entsperren, Geheimnis eintragen, freigeben, verlängern, Sperre aufheben, privilegierte Aktionen mit H1), braucht eine **Bestätigung**:

- **Über GitHub** (Normalfall): Oben **Über GitHub bestätigen**. Du meldest dich bei GitHub an (mit dem Eigentümerkonto, Zwei-Faktor-Anmeldung an), kommst zurück auf `/broker/`, und die Bestätigung gilt **5 Minuten** für beliebig viele Aktionen. Danach wieder über GitHub. Die GitHub-Werte liegen als Datei bei pocket-server, nicht nur im Tresor; deshalb geht das auch, wenn der Tresor nach einem Neustart versiegelt ist.
- **Einfach, nur bei der Ersteinrichtung**: Solange GitHub noch nicht eingerichtet ist, gibt es keinen zweiten Faktor. Dann bietet die Seite **Einfach bestätigen (ohne zweiten Faktor)** an, nur im Tailnet, rot markiert und im Protokoll vermerkt. Sobald die GitHub-Werte gelten, ist das automatisch zu. Mit Härtung H1 braucht die einfache Bestätigung zusätzlich einen Einmal-Code vom Terminal (`sudo pocket-broker setup-code`).

Passkeys gibt es nicht mehr (Entscheidung vom 2026-11-30); alte Passkeys entfernt der Broker beim ersten Start nach dem Update und vermerkt das im Protokoll.

## Was du brauchst

- Ein Gerät im Tailnet mit einem Browser. Dein Tailscale-Login steht in der Allowlist (`PDC_ALLOWED_LOGINS` in `/etc/pocket-concierge/server.env`). Ein Web-Passwort gibt es nicht mehr.
- Ein GitHub-Konto mit Zwei-Faktor-Anmeldung (für die Bestätigungen nach der Ersteinrichtung).
- Einen **Passwortmanager** und **Papier und Stift** für den Unseal-Schlüssel.

## 1. Nach dem Update prüfen

Nach `sudo pocket-update` am Terminal:

```bash
pocket-broker status
```

Erwartet: „Broker: läuft, OpenBao active, Tresor nicht eingerichtet …, Bestätigung einfach (GitHub fehlt) (Ersteinrichtung offen)“. Steht dort „OpenBao inactive“ oder „nicht erreichbar“, zeigt `journalctl -u openbao -n 50` den Grund (meist: Download fehlgeschlagen; `sudo pocket-update` erneut).

## 2. Ersteinrichtung: einfach bestätigen

1. Im Tailnet `https://<maschine>.<tailnet>.ts.net/broker/` öffnen. Eine Anmeldung braucht es nicht.
2. Unter **Einrichtung** steht der rote Hinweis zur Ersteinrichtung. **Einfach bestätigen (ohne zweiten Faktor)** klicken und die Rückfrage bestätigen. Oben steht dann „Bestätigt einfach, ohne zweiten Faktor (noch 5 min)“.

Mach die Schritte 2 bis 4 zügig hintereinander; nach 5 Minuten wieder einfach bestätigen.

## 3. OpenBao initialisieren und den Unseal-Schlüssel sichern

1. Unter **Einrichtung** auf **OpenBao initialisieren** klicken und bestätigen.
2. Die Seite zeigt den **Unseal-Schlüssel** (eine lange Zeichenfolge, endet meist auf `=`). **Er erscheint genau einmal.** Der Server speichert ihn nicht.
3. Sichere ihn **jetzt** zweimal:
   - im **Passwortmanager** als neuen Eintrag „Pocket Concierge Broker Unseal“ (zum Einfügen nach jedem Neustart),
   - auf **Papier** (sorgfältig abschreiben, Groß- und Kleinschreibung beachten) und an einem sicheren Ort aufbewahren.
4. Den Schlüssel zur Kontrolle in das Feld darunter einfügen und **Gesichert** klicken. Die Seite vergleicht nur im Browser und löscht ihn dann aus der Anzeige.

Danach steht oben „Tresor: entsperrt“. Ohne diesen Schlüssel lässt sich der Tresor nach einem Neustart nicht mehr öffnen, und die Geheimnisse sind verloren. Es gibt bewusst keinen Ersatzschlüssel auf dem Server.

Als Nächstes die GitHub-Werte eintragen (Dienst-Zugang, Schritt 4 und [anleitung-github-login.md](anleitung-github-login.md)). Danach ist die einfache Bestätigung zu, und jede Änderung läuft über GitHub.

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

3. **Speichern**. Meldet die Seite „Bitte zuerst über GitHub bestätigen“: oben **Über GitHub bestätigen**, danach noch einmal **Speichern**.

Der Wert ist ab jetzt **nicht mehr lesbar**, auch nicht für dich. Angezeigt werden nur Name, Ziel und die letzten vier Zeichen. Neues Token: dasselbe Formular mit „vorhandenes ersetzen“.

### Dienst-Zugang (z. B. GitHub-Anmeldung für pocket-server)

Für Dienste des Servers, die Zugangsdaten selbst brauchen. Das ist der einzige Fall, in dem ein Wert den Broker verlässt: als Datei, die nur dieser Dienst lesen kann, nie an eine Rolle. Schritt für Schritt für GitHub: [anleitung-github-login.md](anleitung-github-login.md), Schritt 5.

## 5. Freigeben

Eine Rolle fragt an, z. B.:

```bash
pocket-secret request bilderrahmen-wohnzimmer --zweck "Tagesbild hochladen" --dauer 30d
```

Der Concierge bekommt einen Hinweis und sagt dir Bescheid. Auf `/broker/` unter **Offene Anfragen**:

- Dauer wählen (1 Stunde, 1 Tag, 7 Tage, 30 Tage, bis Widerruf) und **Freigeben** (mit Bestätigung über GitHub), oder
- **Ablehnen** (ohne Bestätigung, mit optionaler Begründung).

Direkt freigeben ohne Anfrage: **Aktive Freigaben** → „Freigabe direkt anlegen“ (`rolle:<rolle>`, Geheimnis, Dauer).

Jederzeit ohne Bestätigung (weil es Rechte nur einschränkt): **Entziehen** bei einer Freigabe, **Ablehnen**, oder oben **Alles sperren** (stoppt sofort jede Nutzung). „Sperre aufheben“ und „Verlängern“ brauchen die Bestätigung über GitHub.

Die Rolle benutzt das Geheimnis dann so (sie sieht das Token nie):

```bash
pocket-secret http bilderrahmen-wohnzimmer PUT '/api/push/v1/frames/{frame_id}/image' \
  --data-file bild.png --header 'Content-Type: image/png'
```

## 6. Nach einem Neustart entsperren

Nach jedem Neustart des Servers (oder von OpenBao) ist der Tresor **versiegelt**. Rollen bekommen bis dahin „versiegelt“, nichts wird gesendet. Der Concierge schickt dir eine Karte **„Broker entsperren“**.

1. Im Tailnet `/broker/` öffnen, oben **Über GitHub bestätigen** (das geht auch bei versiegeltem Tresor, die GitHub-Werte liegen bei pocket-server).
2. Unter **Tresor entsperren** den Unseal-Schlüssel aus dem Passwortmanager einfügen, **Entsperren**.
3. Oben steht „Tresor: entsperrt“. Freigaben und Geheimnisse sind unverändert.

Der Broker reicht den Schlüssel direkt an OpenBao weiter und speichert oder protokolliert ihn nicht. Nach 5 falschen Versuchen in 15 Minuten pausiert das Entsperren 15 Minuten, und der Concierge bekommt einen Hinweis.

Am Terminal geht es auch: `sudo env BAO_ADDR=unix:///run/openbao/openbao.sock bao operator unseal`.

## 7. Protokoll

Unten auf der Seite: jedes Ereignis (Anlegen, Anfragen, Freigaben, Nutzung mit Ziel und Ergebnis, Entsperren, Bestätigungen mit Art: GitHub oder einfach), filterbar nach Rolle, Geheimnis und Ereignis. „Verkettung: unverändert“ heißt, dass niemand Einträge verändert oder gelöscht hat. Werte stehen nie im Protokoll. `pocket-status` zeigt eine Zusammenfassung.

## 8. Notfall und Wiederherstellung

| Lage | Was tun |
| --- | --- |
| Verdacht, dass etwas missbraucht wird | `/broker/` → **Alles sperren**, oder am Terminal `sudo pocket-broker lock`. Zusätzlich den Tresor versiegeln: `sudo pocket-broker seal`. Danach Protokoll ansehen, betroffene Tokens beim Dienst neu erzeugen und im Broker ersetzen. |
| Token irgendwo im Klartext gesehen (Chat, Datei) | Gilt als kompromittiert: beim Dienst ein neues erzeugen, im Broker ersetzen, das alte beim Dienst widerrufen. |
| GitHub-Konto gesperrt oder Zwei-Faktor verloren | Erst das GitHub-Konto wiederherstellen. Solange gibt es keine Bestätigung; Lesen, Entziehen und Sperren gehen weiter. Notfalls die Credential-Datei `/etc/pocket-concierge/credentials/pocket-server/github-oauth` am Terminal entfernen: Dann gilt wieder die Ersteinrichtung mit einfacher Bestätigung im Tailnet (öffentlich ist dann alles zu). |
| GitHub nicht erreichbar | Abwarten. Lesen, Entziehen und Sperren gehen ohne GitHub. |
| Unseal-Schlüssel nur noch auf Papier | Damit entsperren und neu in den Passwortmanager übertragen. |
| Unseal-Schlüssel ganz verloren | Die Geheimniswerte sind nicht wiederherstellbar (gewollt). `sudo pocket-broker reset-vault --yes` legt die alten Tresordaten beiseite und startet OpenBao leer. Dann Schritt 3 (neu initialisieren) und alle Tokens bei den Diensten neu erzeugen und eintragen. Freigaben und Protokoll im Broker bleiben. |
| Einrichtung meldet „unvollständig“ | Wie „Unseal-Schlüssel verloren“: `sudo pocket-broker reset-vault --yes`, dann neu initialisieren. |
| Server aus Sicherung wiederherstellen | Tresordaten liegen verschlüsselt in `/var/lib/openbao/data`, Broker-Daten in `/var/lib/pocket-broker`. Nach dem Zurückspielen und `sudo pocket-update` mit dem Unseal-Schlüssel entsperren. Ist der Server neu aufgesetzt, fehlt das verschlüsselte AppRole-Credential (`/etc/credstore.encrypted/`); dann wie „Unseal-Schlüssel verloren“ neu einrichten. |
| Broker abschalten | `POCKET_CONCIERGE_BROKER=0` in `/etc/pocket-concierge/pocket-concierge.env`, `sudo pocket-update`. Daten bleiben. |

## Sicherheit, ehrlich

- **Was der Broker schützt:** Geheimnisse liegen nicht mehr in Dateien oder Chats der Rollen, erscheinen nicht in Verläufen und gehen nur an das freigegebene Ziel. Eine Kopie der Platte oder ein Snapshot verrät ohne den Unseal-Schlüssel nichts.
- **Bestätigung über GitHub:** Nur das Eigentümerkonto mit Zwei-Faktor-Anmeldung, höchstens 5 Minuten alt. GitHub fragt bei einer bestehenden Anmeldung im Browser nicht jedes Mal nach Passwort und zweitem Faktor; die Bestätigung ist also „du bist gerade bei GitHub angemeldet“, nicht „du hast eben deinen Fingerabdruck gegeben“. Das ist schwächer als ein Passkey, dafür ohne zusätzliches Gerät.
- **Was er (noch) nicht schützt:** Bis zur Härtung H1 ([Spec 016](../specs/016-haertung-h1/spec.md)) hat die Kennung der Rollen `sudo` ohne Passwort. Eine Rolle mit Shell könnte damit den Speicher des laufenden, entsperrten Brokers lesen. Die Bestätigung über GitHub verhindert aber, dass sie Freigaben erteilt oder Geheimnisse einträgt, ohne dass du es merkst.
- **Tailnet ohne Anmeldung:** Ein Prozess auf dem Server selbst kann die Kopfzeilen von Tailscale nachahmen und die Seite ansehen. Ändern kann er ohne deine GitHub-Anmeldung nichts.
- **Ersteinrichtung:** Solange GitHub nicht eingerichtet ist, kann jeder im Tailnet (ohne H1 theoretisch auch ein lokaler Prozess) einfach bestätigen. Deshalb die Ersteinrichtung zügig abschließen. Mit H1 braucht sie den Einmal-Code vom Terminal.

## Für Neugierige

OpenBao läuft unter eigener Kennung `openbao`, nur über einen Unix-Socket (kein Netzwerkport, keine eigene Web-Oberfläche), mit Shamir-Siegel 1 von 1. Der Broker (`pocket-broker`, eigene Kennung) meldet sich per AppRole an; dessen Zugangsdaten liegen als verschlüsseltes systemd-Credential und nützen ohne Unseal-Schlüssel nichts. Installiert wird eine festgelegte Version, deren Signatur und Prüfsumme `setup-host.sh` bei jeder Installation prüft. Einzelheiten: [research.md](../specs/005-rechte-broker/research.md), Abschnitte 10 bis 17.
