# Anleitung: Anmeldung über GitHub einrichten

Diese Anleitung richtet die Anmeldung an den Webseiten von Pocket Concierge über das eigene GitHub-Konto ein ([Spec 015](../specs/015-frontdoor-github-login/spec.md)). Sie braucht kein Vorwissen. Rechne mit etwa 15 Minuten.

> **Stand:** Spec, noch nicht gebaut. Die Schritte 1 bis 4 kannst du schon vorbereiten; Schritt 5 und 6 gehen erst, wenn die neue Version eingespielt ist. Bis du in Schritt 6 umschaltest, gilt das bisherige Passwort weiter. Du kannst dich also nicht aussperren.

Platzhalter in spitzen Klammern ersetzt du durch deine Werte. Trage deine Werte nie in ein Repo, einen Chat oder eine Inbox ein.

| Platzhalter | Bedeutung | Beispiel für die Form |
| --- | --- | --- |
| `<maschine>` | Name des Servers in Tailscale | `mein-server` |
| `<tailnet>` | Name deines Tailnets (steht in der Tailscale-Admin-Konsole unter **DNS**) | `tail1234` |
| `<benutzer>` | Admin-Kennung auf dem Server | `admin` |
| `<dein-login>` | dein GitHub-Benutzername | |

## Was sich ändert

- **Eine Adresse für alles:** `https://<maschine>.<tailnet>.ts.net/`, ohne Port, im Tailnet und aus dem Internet. Der bisherige öffentliche Eingang mit `:8443` entfällt.
- **Anmelden mit GitHub** statt Passwort. Zugelassen ist genau dein Konto, erkannt an seiner Nummer (Konto-ID), nicht am Namen. Dein Konto muss die Zwei-Faktor-Anmeldung eingeschaltet haben.
- Der Passkey für den Rechte-Broker bleibt (Spec 005).

### Kurz zu Ports bei Tailscale Funnel

Funnel macht eine Adresse aus dem Internet erreichbar, aber nur auf den Ports **443, 8443 und 10000** und nur über HTTPS. Eine Adresse mit `https://` ohne Portangabe nutzt automatisch Port 443. **Port 80** (unverschlüsseltes `http://`) geht mit Funnel nicht. Deshalb läuft der öffentliche Eingang künftig auf 443, und Tailnet und Internet teilen sich dieselbe Adresse. Der Server erkennt trotzdem, ob eine Anfrage aus dem Tailnet oder aus dem Internet kommt: Tailscale kennzeichnet jede Anfrage, und diese Kennzeichen lassen sich von außen nicht fälschen ([research.md](../specs/015-frontdoor-github-login/research.md), Abschnitt 1).

## Schritt 1: Zwei-Faktor-Anmeldung bei GitHub prüfen

1. Bei GitHub anmelden, oben rechts auf dein Profilbild klicken, **Settings**.
2. Links **Password and authentication**.
3. Unter **Two-factor authentication** muss „Enabled“ stehen. Sonst dort einschalten.

## Schritt 2: OAuth App anlegen

1. Oben rechts Profilbild → **Settings** → ganz unten links **Developer settings** → **OAuth Apps** → **New OAuth App** (beim ersten Mal heißt der Knopf **Register a new application**). Direkt: <https://github.com/settings/applications/new>
2. Felder ausfüllen:

| Feld | Eintrag |
| --- | --- |
| **Application name** | `Pocket Concierge <maschine>` (frei wählbar, sehen nur du und GitHub) |
| **Homepage URL** | `https://<maschine>.<tailnet>.ts.net/` |
| **Application description** | leer lassen oder „Anmeldung an meinem Pocket Concierge“ |
| **Authorization callback URL** | `https://<maschine>.<tailnet>.ts.net/auth/github/callback` (genau so, ohne Port, ohne Schrägstrich am Ende) |
| **Enable Device Flow** | **aus** (kein Häkchen) |
| **Expire user access tokens** (falls angezeigt) | **an** lassen |

3. **Register application** klicken.

Eine weitere Rückruf-URL (**Add callback URL**) brauchst du nicht. Rechte (Scopes) stellst du bei einer OAuth App nicht in den Einstellungen ein; der Server fragt bei der Anmeldung nur `read:user` an, also Lesen deines Profils. Das ist nötig, damit GitHub verrät, ob die Zwei-Faktor-Anmeldung eingeschaltet ist. Ein Webhook gibt es bei OAuth Apps nicht. Der Server wirft den Zugangsschlüssel von GitHub sofort nach der Prüfung weg.

> Warum keine GitHub App? Beide würden funktionieren. Nur bei der OAuth App mit `read:user` ist dokumentiert, dass GitHub die Angabe zur Zwei-Faktor-Anmeldung liefert ([research.md](../specs/015-frontdoor-github-login/research.md), Abschnitt 2).

## Schritt 3: Client-ID und Client-Secret holen

Du bist jetzt auf der Seite der neuen App (sonst: **Developer settings** → **OAuth Apps** → deine App).

1. **Client ID** steht oben, beginnt meist mit `Ov23li`. Abschreiben bzw. kopieren.
2. Unter **Client secrets** auf **Generate a new client secret** klicken (GitHub fragt evtl. nach deinem Passwort bzw. zweitem Faktor).
3. Das Secret wird **nur jetzt einmal** vollständig angezeigt. Kopiere es direkt in Schritt 5 auf den Server oder kurz in deinen Passwortmanager. Nie in Chat, Mail, Inbox oder eine Datei auf dem Laptop.

Geht es verloren: neues Secret erzeugen, das alte löschen, Schritt 5 wiederholen.

## Schritt 4: Konto-ID ermitteln

Die Konto-ID ist eine Zahl, die sich nie ändert, auch wenn du deinen Benutzernamen änderst. Auf deinem Rechner:

```bash
curl -s https://api.github.com/users/<dein-login> | grep '"id"'
```

Oder im Browser `https://api.github.com/users/<dein-login>` öffnen und den Wert bei `"id":` ablesen (die erste Zeile mit `id`, nicht `node_id`). Mit GitHub CLI: `gh api user --jq .id`.

## Schritt 5: Werte auf dem Server eintragen (per SSH)

Melde dich über Tailscale per SSH am Server an:

```bash
ssh <benutzer>@<maschine>
```

Dann die Datei anlegen, die nur root lesen darf (Modus 0600), und mit `sudoedit` öffnen:

```bash
sudo install -m 600 -o root -g root /dev/null /etc/pocket-concierge/github-oauth.env
sudoedit /etc/pocket-concierge/github-oauth.env
```

Inhalt (drei Zeilen, ohne Anführungszeichen, ohne Leerzeichen um `=`):

```
PDC_GITHUB_CLIENT_ID=<client-id>
PDC_GITHUB_CLIENT_SECRET=<client-secret>
PDC_GITHUB_ALLOWED_ID=<konto-id>
```

Speichern und schließen. Prüfen, dass die Rechte stimmen (Ausgabe soll mit `-rw-------` und `root root` beginnen):

```bash
sudo ls -l /etc/pocket-concierge/github-oauth.env
```

Ist die neue Version schon eingespielt, übernimmt der Server die Datei nach `sudo pocket-update` bzw. einem Neustart des Servers (`sudo systemctl restart pocket-server`). Danach:

```bash
sudo pocket-web-login check
```

Es meldet, ob die Datei in Ordnung ist, ohne die Werte zu zeigen.

## Schritt 6: Ausprobieren, dann das Passwort abschalten

1. `https://<maschine>.<tailnet>.ts.net/` öffnen. Die Anmeldeseite zeigt jetzt **Mit GitHub anmelden** und weiterhin das Passwort.
2. **Mit GitHub anmelden** klicken, bei GitHub **Authorize** bestätigen. Du landest auf der Startseite.
3. Am besten einmal im Tailnet und einmal von einem Gerät ohne Tailscale (z. B. Handy im Mobilfunk) ausprobieren.
4. `sudo pocket-web-login check` zeigt die erfolgreiche Anmeldung und ob GitHub die Zwei-Faktor-Angabe geliefert hat.
5. Erst dann das Passwort abschalten:

```bash
sudo pocket-web-login switch github
```

Das geht nur, wenn in den letzten 24 Stunden eine GitHub-Anmeldung geklappt hat.

## Wenn etwas nicht klappt

| Meldung bzw. Lage | Was tun |
| --- | --- |
| GitHub meldet „redirect_uri is not associated with this application“ | Die Rückruf-URL in Schritt 2 stimmt nicht genau (Port, Schreibweise, Schrägstrich am Ende). |
| „Dieses Konto ist nicht freigegeben“ | Falsche Konto-ID in Schritt 5 oder im Browser ist ein anderes GitHub-Konto angemeldet. |
| „Bitte bei GitHub die Zwei-Faktor-Anmeldung einschalten“ | Schritt 1. |
| `check` meldet „2FA-Angabe fehlt“ | GitHub liefert das Feld nicht. Melde das; Lösung siehe Spec 015, „Offene Punkte“. |
| GitHub nicht erreichbar oder App kaputt, du kommst nicht mehr hinein | Notzugang: per SSH `sudo pocket-web-login emergency` ausführen. Es zeigt einen Link, der 10 Minuten einmal gilt, nur im Tailnet. |
| Zurück zum Passwort | `sudo pocket-web-password` setzt ein neues Passwort und schaltet beide Wege wieder an. |
| Secret versehentlich irgendwo eingefügt (Chat, Datei) | Bei GitHub unter **Client secrets** ein neues erzeugen, das alte löschen, Schritt 5 wiederholen. |

## Was im Repo steht und was nicht

Im Repo stehen nur Platzhalter. Client-ID, Client-Secret, Konto-ID, Tailnet- und Maschinenname liegen ausschließlich in `/etc/pocket-concierge/` auf deinem Server.
