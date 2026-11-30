# Anleitung: Anmeldung über GitHub einrichten

Diese Anleitung richtet die Anmeldung an den Webseiten von Pocket Concierge über das eigene GitHub-Konto ein ([Spec 015](../specs/015-frontdoor-github-login/spec.md)). Sie braucht kein Vorwissen. Rechne mit etwa 15 Minuten.

> **Stand (2026-11-30, nachts):** Spec 015 ist gebaut (Teil A und B). Die Anmeldung über GitHub ist aus, bis du sie mit `pocket-web-login` einschaltest; der öffentliche Eingang bleibt auf `:8443`, bis du den Schalter für 443 setzt. Die Zugangsdaten der App trägst du im **Rechte-Broker** ein ([Spec 005](../specs/005-rechte-broker/spec.md)), **nicht** per SSH in eine Datei. Bis du auf `github` umschaltest, gilt das bisherige Passwort weiter; umschalten geht nur nach einer erfolgreichen Probe-Anmeldung und mit funktionierendem Notzugang, du kannst dich also nicht aussperren.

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

## Schritt 6: Server aktualisieren und Zugangsdaten prüfen

Alle Befehle auf dem Server, als Admin (`ssh <benutzer>@<maschine>`).

```bash
sudo pocket-update            # liest die Datei des Brokers, setzt die Adresse für den Rückruf; ändert sonst nichts
sudo pocket-web-login status  # Modus password, Zugangsdaten „vorhanden“, Rückruf-Basis https://<maschine>.<tailnet>.ts.net:8443
sudo pocket-web-login check   # meldet noch: Probe-Anmeldung fehlt
```

Die **Rückruf-Basis** ist die Adresse, an die GitHub nach der Anmeldung zurückschickt. Solange der öffentliche Eingang auf `:8443` läuft, ist sie `https://<maschine>.<tailnet>.ts.net:8443`; ohne Funnel die Tailnet-Adresse ohne Port. Sie muss zu einer Rückruf-URL aus Schritt 2 passen. `pocket-update` setzt sie selbst aus dem Namen in Tailscale (Datei `/etc/pocket-concierge/web-origin.env`).

## Schritt 7: Probe-Anmeldung über die heutige Adresse

1. Anmeldung über GitHub zusätzlich einschalten; das Passwort gilt weiter:

   ```bash
   sudo pocket-web-login switch both
   ```

2. Im Browser `https://<maschine>.<tailnet>.ts.net:8443/login` öffnen (am besten vom Handy im Mobilfunk, ohne Tailscale). Die Seite zeigt **Mit GitHub anmelden** und weiterhin das Passwort.
3. **Mit GitHub anmelden** klicken, bei GitHub **Authorize** bestätigen. Du landest auf der Startseite. Klickst du den Knopf auf der Tailnet-Adresse ohne Port, schickt dich der Server zuerst auf die Adresse mit `:8443`; die Anmeldung gilt dann dort.
4. Prüfen:

   ```bash
   sudo pocket-web-login check
   ```

   Alles `ok`, am Ende „Bereit für: sudo pocket-web-login switch github“. Der Notzugang braucht einen freigegebenen Tailscale-Login in `PDC_ALLOWED_LOGINS` (`/etc/pocket-concierge/server.env`).

## Schritt 8: Passwort abschalten (Modus github)

```bash
sudo pocket-web-login switch github
```

Geht nur, wenn in den letzten 24 Stunden eine Anmeldung über GitHub mit Zwei-Faktor-Anmeldung geklappt hat und der Notzugang nutzbar ist. Danach lehnt der Server Passwort-Anmeldungen ab; der Passwort-Hash bleibt gespeichert, zurück geht es mit `sudo pocket-web-login switch both`. Ein neues Passwort (`sudo pocket-web-password`) schaltet ebenfalls auf `both` zurück.

## Schritt 9: Eine Adresse ohne Port (443)

1. In `/etc/pocket-concierge/pocket-concierge.env` die Zeile ergänzen bzw. ändern:

   ```bash
   POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443
   ```

   (`POCKET_CONCIERGE_SERVER_FUNNEL=1` muss schon gesetzt sein.)
2. `sudo pocket-update`. Das richtet 443 nur ein, wenn der Modus `github` ist und die Zugangsdaten gültig sind; sonst sagt es, was fehlt, und lässt den Eingang auf `:8443`. Danach zeigen Tailnet und Funnel auf denselben Eingang; die Frontdoor erkennt an den Kennzeichen von Tailscale, ob eine Anfrage aus dem Tailnet oder dem Internet kommt. Der alte Eingang `:8443` wird abgebaut, die Rückruf-Basis wird `https://<maschine>.<tailnet>.ts.net`.
3. `sudo pocket-status` zeigt „Funnel: an, gemeinsamer Eingang …: https://<maschine>.<tailnet>.ts.net/“ und „Anmeldung github, GitHub aktiv“.
4. Von außen prüfen (Handy im Mobilfunk oder ein Rechner ohne Tailscale):

   | Aufruf | Erwartung |
   | --- | --- |
   | `https://<maschine>.<tailnet>.ts.net/` | Anmeldeseite nur mit **Mit GitHub anmelden**; Anmeldung klappt |
   | `…/inbox`, `…/health`, `…/internal/cards`, `…/broker/`, `…/auth/emergency` | 404 |
   | `https://<maschine>.<tailnet>.ts.net:8443/` | nicht mehr erreichbar |

   Im Tailnet funktionieren unter derselben Adresse weiter Geräte-API, `/broker/` und Seiten „nur Tailnet“.
5. In der OAuth App (Schritt 2) die Rückruf-URL mit `:8443` löschen.

Zurück auf `:8443`: die Zeile wieder entfernen (oder auf 8443 setzen) und `sudo pocket-update`.

## Notzugang

Falls GitHub ausfällt oder die App kaputt ist, gibt es einen Einmal-Link vom Terminal:

```bash
sudo pocket-web-login emergency
```

Er gilt 10 Minuten, nur einmal und nur im Tailnet (oder lokal über einen SSH-Tunnel, der Befehl nennt beide Wege). Die Sitzung gilt 12 Stunden, in jedem Modus. Den Link nicht weitergeben oder speichern; aus dem Internet liefert `/auth/emergency` immer 404. Alle Sitzungen beenden: `sudo pocket-web-login logout-all`.

## Wenn etwas nicht klappt

| Meldung bzw. Lage | Was tun |
| --- | --- |
| GitHub meldet „redirect_uri is not associated with this application“ | Die Rückruf-URL in Schritt 2 stimmt nicht genau (Port, Schreibweise, Schrägstrich am Ende). |
| „Dieses Konto ist nicht freigegeben“ | Falsche Konto-ID in Schritt 5 oder im Browser ist ein anderes GitHub-Konto angemeldet. |
| „Bitte bei GitHub die Zwei-Faktor-Anmeldung einschalten“ | Schritt 1. |
| „GitHub hat keine Angabe zur Zwei-Faktor-Anmeldung geliefert“ | GitHub liefert das Feld nicht; ohne diese Angabe lässt der Server niemanden herein. Melde das; Spec 015, „Offene Punkte“. |
| GitHub nicht erreichbar oder App kaputt | Im Modus `both` mit Passwort anmelden, sonst Notzugang: `sudo pocket-web-login emergency`. |
| „Anmeldung abgelaufen“ direkt nach GitHub | Start und Rückruf liefen über verschiedene Adressen. Die Rückruf-Basis (`sudo pocket-web-login status`) und die URLs in Schritt 2 vergleichen; nach dem Wechsel auf 443 `sudo pocket-update` ausführen. |
| `pocket-update` meldet „Öffentlicher Eingang auf 443 verweigert“ | Modus ist nicht `github` oder die Zugangsdaten fehlen: Schritte 6 bis 8. |
| Secret versehentlich irgendwo eingefügt (Chat, Datei) | Bei GitHub unter **Client secrets** ein neues erzeugen, das alte löschen, Schritt 5 wiederholen („vorhandenes ersetzen“). |
| Broker meldet „Tresor versiegelt“ | Erst entsperren ([anleitung-broker.md](anleitung-broker.md), Schritt 6). Die schon ausgelieferte Datei bleibt auch bei versiegeltem Tresor erhalten. |

## Was im Repo steht und was nicht

Im Repo stehen nur Platzhalter. Client-ID, Client-Secret und Konto-ID liegen ausschließlich im Broker auf deinem Server, Tailnet- und Maschinenname in `/etc/pocket-concierge/`.
