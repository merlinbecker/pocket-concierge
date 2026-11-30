# Anleitung: Anmeldung über GitHub einrichten

Diese Anleitung richtet die Anmeldung an den Webseiten von Pocket Concierge über das eigene GitHub-Konto ein ([Spec 015](../specs/015-frontdoor-github-login/spec.md)). Sie braucht kein Vorwissen. Rechne mit etwa 15 Minuten.

> **Stand (2026-11-30, abends):** Der Server kann die Anmeldung über GitHub (Teil A der Spec), sie ist aber aus, bis du sie einschaltest. Die Zugangsdaten der App trägst du im **Rechte-Broker** ein ([Spec 005](../specs/005-rechte-broker/spec.md), gebaut), **nicht** per SSH in eine Datei. Schritte 1 bis 5 gehen jetzt. Der Broker legt die Werte als Datei ab, die nur pocket-server lesen kann; das Einschalten der Anmeldung (Schritt 6) kommt mit Teil B von Spec 015. Die Adresse ohne Port (Port 443) kommt erst nach einer erfolgreichen Probe-Anmeldung. Bis du umschaltest, gilt das bisherige Passwort weiter; du kannst dich also nicht aussperren.

Platzhalter in spitzen Klammern ersetzt du durch deine Werte. Trage deine Werte nie in ein Repo, einen Chat oder eine Inbox ein.

| Platzhalter | Bedeutung | Beispiel für die Form |
| --- | --- | --- |
| `<maschine>` | Name des Servers in Tailscale | `mein-server` |
| `<tailnet>` | Name deines Tailnets (steht in der Tailscale-Admin-Konsole unter **DNS**) | `tail1234` |
| `<benutzer>` | Admin-Kennung auf dem Server | `admin` |
| `<dein-login>` | dein GitHub-Benutzername | |

## Was sich ändert

- **Eine Adresse für alles (später):** `https://<maschine>.<tailnet>.ts.net/`, ohne Port, im Tailnet und aus dem Internet. Der bisherige öffentliche Eingang mit `:8443` entfällt, aber erst nach einer erfolgreichen Probe-Anmeldung.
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
| weitere Callback URL (**Add callback URL**), solange der öffentliche Eingang noch auf 8443 läuft | `https://<maschine>.<tailnet>.ts.net:8443/auth/github/callback` |
| **Enable Device Flow** | **aus** (kein Häkchen) |
| **Expire user access tokens** (falls angezeigt) | **an** lassen |

3. **Register application** klicken.

Die zweite Rückruf-URL mit `:8443` brauchst du nur für die Probe-Anmeldung über den heutigen öffentlichen Eingang; nach der Umstellung auf 443 kannst du sie löschen. Rechte (Scopes) stellst du bei einer OAuth App nicht in den Einstellungen ein; der Server fragt bei der Anmeldung nur `read:user` an, also Lesen deines Profils. Das ist nötig, damit GitHub verrät, ob die Zwei-Faktor-Anmeldung eingeschaltet ist. Ein Webhook gibt es bei OAuth Apps nicht. Der Server wirft den Zugangsschlüssel von GitHub sofort nach der Prüfung weg.

> Warum keine GitHub App? Beide würden funktionieren. Nur bei der OAuth App mit `read:user` ist dokumentiert, dass GitHub die Angabe zur Zwei-Faktor-Anmeldung liefert ([research.md](../specs/015-frontdoor-github-login/research.md), Abschnitt 2).

## Schritt 3: Client-ID und Client-Secret holen

Du bist jetzt auf der Seite der neuen App (sonst: **Developer settings** → **OAuth Apps** → deine App).

1. **Client ID** steht oben, beginnt meist mit `Ov23li`. Abschreiben bzw. kopieren.
2. Unter **Client secrets** auf **Generate a new client secret** klicken (GitHub fragt evtl. nach deinem Passwort bzw. zweitem Faktor).
3. Das Secret wird **nur jetzt einmal** vollständig angezeigt. Erzeuge es deshalb erst, wenn du es direkt in die Broker-Seite einfügen kannst (Schritt 5), oder lege es kurz in deinen Passwortmanager. Nie in Chat, Mail, Inbox oder eine Datei auf dem Laptop oder Server.

Geht es verloren: neues Secret erzeugen, das alte löschen, Schritt 5 wiederholen.

## Schritt 4: Konto-ID ermitteln

Die Konto-ID ist eine Zahl, die sich nie ändert, auch wenn du deinen Benutzernamen änderst. Auf deinem Rechner:

```bash
curl -s https://api.github.com/users/<dein-login> | grep '"id"'
```

Oder im Browser `https://api.github.com/users/<dein-login>` öffnen und den Wert bei `"id":` ablesen (die erste Zeile mit `id`, nicht `node_id`). Mit GitHub CLI: `gh api user --jq .id`.

## Schritt 5: Werte im Broker hinterlegen

Client-ID, Client-Secret und Konto-ID gibst du auf der Webseite des Brokers ein, nicht per SSH und nicht in eine Datei. Der Broker liefert sie nur an pocket-server aus; kein Agent sieht sie. Voraussetzung: Der Broker ist eingerichtet (Passkey angelegt, OpenBao initialisiert und entsperrt, [anleitung-broker.md](anleitung-broker.md) Schritte 1 bis 3).

1. Im Tailnet `https://<maschine>.<tailnet>.ts.net/broker/` öffnen.
2. **Geheimnisse** → **Dienst-Zugang anlegen** aufklappen.
3. Vorlage **GitHub-Anmeldung (pocket-server, github-oauth)** ist vorausgewählt: Name `github-oauth`, Dienst `pocket-server`, Credential `github-oauth`, drei Felder.
4. Werte eintragen:

| Feld | Wert |
| --- | --- |
| `PDC_GITHUB_CLIENT_ID` | Client ID aus Schritt 3 |
| `PDC_GITHUB_CLIENT_SECRET` | Client-Secret aus Schritt 3 (direkt aus GitHub bzw. dem Passwortmanager einfügen) |
| `PDC_GITHUB_ALLOWED_ID` | Konto-ID aus Schritt 4 (nur die Zahl) |

5. **Speichern und ausliefern** klicken und mit dem Passkey bestätigen.

Unter **Aktive Freigaben** steht danach `dienst:pocket-server`, `github-oauth`, „ausliefern“, „bis Widerruf“. Auf dem Server liegt jetzt `/etc/pocket-concierge/credentials/pocket-server/github-oauth` (nur für den Dienstnutzer lesbar). Prüfen am Terminal, ohne den Inhalt zu zeigen:

```bash
sudo ls -l /etc/pocket-concierge/credentials/pocket-server/
```

Werte ändern (z. B. neues Client-Secret): dasselbe Formular mit „vorhandenes ersetzen“; der Broker liefert sofort neu aus. **Entziehen** der Freigabe löscht die Datei auf dem Server.

## Schritt 6: Ausprobieren, dann umschalten

1. Anmeldung über GitHub einschalten, während das Passwort weiter gilt (Modus „beides“). Den Befehl dafür liefert der nächste Bauschritt; bis dahin übernimmt das die Bau-Rolle für dich.
2. Die Anmeldeseite zeigt jetzt **Mit GitHub anmelden** und weiterhin das Passwort.
3. **Mit GitHub anmelden** klicken, bei GitHub **Authorize** bestätigen. Du landest auf der Startseite.
4. Am besten einmal im Tailnet und einmal von einem Gerät ohne Tailscale (z. B. Handy im Mobilfunk) ausprobieren.
5. Erst wenn das geklappt hat: öffentlicher Eingang auf die Adresse ohne Port (443) und danach das Passwort abschalten. Beides geht nur nach einer erfolgreichen GitHub-Anmeldung in den letzten 24 Stunden.

## Wenn etwas nicht klappt

| Meldung bzw. Lage | Was tun |
| --- | --- |
| GitHub meldet „redirect_uri is not associated with this application“ | Die Rückruf-URL in Schritt 2 stimmt nicht genau (Port, Schreibweise, Schrägstrich am Ende). |
| „Dieses Konto ist nicht freigegeben“ | Falsche Konto-ID in Schritt 5 oder im Browser ist ein anderes GitHub-Konto angemeldet. |
| „Bitte bei GitHub die Zwei-Faktor-Anmeldung einschalten“ | Schritt 1. |
| „GitHub hat keine Angabe zur Zwei-Faktor-Anmeldung geliefert“ | GitHub liefert das Feld nicht; ohne diese Angabe lässt der Server niemanden herein. Melde das; Spec 015, „Offene Punkte“. |
| GitHub nicht erreichbar oder App kaputt | Solange das Passwort gilt: mit Passwort anmelden. Einen Notzugang per Einmal-Link gibt es, bevor das Passwort abgeschaltet werden kann. |
| Secret versehentlich irgendwo eingefügt (Chat, Datei) | Bei GitHub unter **Client secrets** ein neues erzeugen, das alte löschen, Schritt 5 wiederholen („vorhandenes ersetzen“). |
| Broker meldet „Tresor versiegelt“ | Erst entsperren ([anleitung-broker.md](anleitung-broker.md), Schritt 6). Die schon ausgelieferte Datei bleibt auch bei versiegeltem Tresor erhalten. |

## Was im Repo steht und was nicht

Im Repo stehen nur Platzhalter. Client-ID, Client-Secret und Konto-ID liegen ausschließlich im Broker auf deinem Server, Tailnet- und Maschinenname in `/etc/pocket-concierge/`.
