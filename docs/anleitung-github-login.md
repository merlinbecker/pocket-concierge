# Anleitung: Anmeldung über GitHub einrichten

Diese Anleitung richtet die Anmeldung an den Webseiten von Pocket Concierge über das eigene GitHub-Konto ein ([Spec 015](../specs/015-frontdoor-github-login/spec.md)). Sie braucht kein Vorwissen. Rechne mit etwa 15 Minuten.

> **Stand (2026-11-30, Nachtrag):** Ein Web-Passwort gibt es nicht mehr. **Im Tailnet** brauchst du keine Anmeldung: Deine Tailscale-Identität aus der Allowlist reicht für alle Seiten, auch `/broker/`. **Aus dem Internet** (Funnel) gilt nur die Anmeldung über GitHub; solange die GitHub-Werte fehlen, ist der öffentliche Eingang zu (404, die Anmeldeseite sagt „nicht eingerichtet“). Die Zugangsdaten der App trägst du im **Rechte-Broker** ein ([Spec 005](../specs/005-rechte-broker/spec.md)), **nicht** per SSH in eine Datei.

Platzhalter in spitzen Klammern ersetzt du durch deine Werte. Trage deine Werte nie in ein Repo, einen Chat oder eine Inbox ein.

| Platzhalter | Bedeutung | Beispiel für die Form |
| --- | --- | --- |
| `<maschine>` | Name des Servers in Tailscale | `mein-server` |
| `<tailnet>` | Name deines Tailnets (steht in der Tailscale-Admin-Konsole unter **DNS**) | `tail1234` |
| `<benutzer>` | Admin-Kennung auf dem Server | `admin` |
| `<dein-login>` | dein GitHub-Benutzername | |

## Was sich ändert

- **Eine Adresse für alles (später):** `https://<maschine>.<tailnet>.ts.net/`, ohne Port, im Tailnet und aus dem Internet. Der bisherige öffentliche Eingang mit `:8443` entfällt, aber erst nach einer erfolgreichen Probe-Anmeldung.
- **Aus dem Internet nur mit GitHub**, im Tailnet ohne Anmeldung. Zugelassen ist dein Konto, erkannt an seiner Nummer (Konto-ID), nicht am Namen; weitere Konten siehe „Weitere Konten“. Jedes Konto muss die Zwei-Faktor-Anmeldung eingeschaltet haben.
- **Der Broker** (`/broker/`): im Tailnet reicht die Tailscale-Identität, auch für Änderungen. Aus dem Internet ([Spec 018](../specs/018-broker-oeffentlich/spec.md)) nur für das Eigentümerkonto; mit der GitHub-Sitzung ansehen und seit 2026-12-01 auch direkt ändern, ohne zusätzliche Bestätigung ([Spec 034](../specs/034-broker-ohne-stepup/spec.md); mit Härtung H1 von außen nur ansehen). Gastkonten sehen den Broker nie. Passkeys gibt es nicht mehr.
- **Keine Seite ist je ohne Anmeldung erreichbar**, auch keine Bilder oder Skripte einer Seite: im Tailnet zählt die Tailscale-Identität, aus dem Internet der GitHub-Login. Die Startseite nennt das so: „auch von außen (GitHub-Login)“, „auch von außen (nur Eigentümer)“ und grau „nur im Tailnet“ (ohne Link).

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
| **Authorization callback URL** | `https://<maschine>.<tailnet>.ts.net:8443/auth/github/callback`, solange der öffentliche Eingang auf 8443 läuft (Standard); nach der Umstellung auf 443 `https://<maschine>.<tailnet>.ts.net/auth/github/callback`. Genau so, ohne Schrägstrich am Ende, genau **eine** URL. Einen Unterpfad oder eine zweite URL brauchst du nicht; der Rechte-Broker hat keinen eigenen Rückruf mehr. |
| **Enable Device Flow** | **aus** (kein Häkchen) |
| **Expire user access tokens** (falls angezeigt) | **an** lassen |

3. **Register application** klicken.

Rechte (Scopes) stellst du bei einer OAuth App nicht in den Einstellungen ein; der Server fragt bei der Anmeldung nur `read:user` an, also Lesen deines Profils. Das ist nötig, damit GitHub verrät, ob die Zwei-Faktor-Anmeldung eingeschaltet ist. Ein Webhook gibt es bei OAuth Apps nicht. Der Server wirft den Zugangsschlüssel von GitHub sofort nach der Prüfung weg.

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

Client-ID, Client-Secret und Konto-ID gibst du auf der Webseite des Brokers ein, nicht per SSH und nicht in eine Datei. Der Broker liefert sie nur an pocket-server aus; kein Agent sieht sie. Voraussetzung: OpenBao ist initialisiert und entsperrt ([anleitung-broker.md](anleitung-broker.md) Schritte 1 bis 3). 

1. Im Tailnet `https://<maschine>.<tailnet>.ts.net/broker/` öffnen.
2. Menü **Geheimnisse und Freigaben** → **Dienst-Zugang anlegen** aufklappen.
3. Vorlage **GitHub-Anmeldung (pocket-server, github-oauth)** ist vorausgewählt: Name `github-oauth`, Dienst `pocket-server`, Credential `github-oauth`, drei Felder.
4. Werte eintragen:

| Feld | Wert |
| --- | --- |
| `PDC_GITHUB_CLIENT_ID` | Client ID aus Schritt 3 |
| `PDC_GITHUB_CLIENT_SECRET` | Client-Secret aus Schritt 3 (direkt aus GitHub bzw. dem Passwortmanager einfügen) |
| `PDC_GITHUB_ALLOWED_ID` | Konto-ID aus Schritt 4 (nur die Zahl) |

5. **Speichern und ausliefern** klicken.

Unter **Aktive Freigaben** steht danach `dienst:pocket-server`, `github-oauth`, „ausliefern“, „bis Widerruf“. Auf dem Server liegt jetzt `/etc/pocket-concierge/credentials/pocket-server/github-oauth` (nur für den Dienstnutzer lesbar). Prüfen am Terminal, ohne den Inhalt zu zeigen:

```bash
sudo ls -l /etc/pocket-concierge/credentials/pocket-server/
```

Werte ändern (z. B. neues Client-Secret): dasselbe Formular mit „vorhandenes ersetzen“; der Broker liefert sofort neu aus. **Entziehen** der Freigabe löscht die Datei auf dem Server.

## Schritt 6: Zugangsdaten prüfen

pocket-server liest die Datei des Brokers ohne Neustart. Ab jetzt zeigt der öffentliche Eingang **Mit GitHub anmelden**. Prüfen auf dem Server (`ssh <benutzer>@<maschine>`):

```bash
sudo pocket-web-login status  # Zugangsdaten „vorhanden“, Rückruf-Basis https://<maschine>.<tailnet>.ts.net:8443
sudo pocket-web-login check   # meldet noch: Probe-Anmeldung fehlt
```

Die **Rückruf-Basis** ist die Adresse, an die GitHub nach der Anmeldung zurückschickt. Solange der öffentliche Eingang auf `:8443` läuft, ist sie `https://<maschine>.<tailnet>.ts.net:8443`. Sie muss zur Rückruf-URL aus Schritt 2 passen. `pocket-update` setzt sie selbst aus dem Namen in Tailscale (Datei `/etc/pocket-concierge/web-origin.env`).

## Schritt 7: Probe-Anmeldung

1. Im Browser `https://<maschine>.<tailnet>.ts.net:8443/login` öffnen (am besten vom Handy im Mobilfunk, ohne Tailscale). Die Seite zeigt nur **Mit GitHub anmelden**.
2. Klicken, bei GitHub **Authorize** bestätigen. Du landest auf der Startseite.
3. Prüfen:

   ```bash
   sudo pocket-web-login check
   ```

   Alles `ok`, am Ende „Bereit für den gemeinsamen Eingang auf 443“. Die Probe-Anmeldung bleibt dauerhaft vermerkt.

## Schritt 9: Eine Adresse ohne Port (443)

1. In `/etc/pocket-concierge/pocket-concierge.env` die Zeile ergänzen bzw. ändern:

   ```bash
   POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443
   ```

   (`POCKET_CONCIERGE_SERVER_FUNNEL=1` muss schon gesetzt sein.)
2. `sudo pocket-update`. Das richtet 443 nur ein, wenn die Zugangsdaten gültig sind und eine Probe-Anmeldung (Schritt 7) vermerkt ist; sonst sagt es, was fehlt, und lässt den Eingang auf `:8443`. Danach zeigen Tailnet und Funnel auf denselben Eingang; die Frontdoor erkennt an den Kennzeichen von Tailscale, ob eine Anfrage aus dem Tailnet oder dem Internet kommt. Der alte Eingang `:8443` wird abgebaut, die Rückruf-Basis wird `https://<maschine>.<tailnet>.ts.net`.
3. `sudo pocket-status` zeigt „Funnel: an, gemeinsamer Eingang …: https://<maschine>.<tailnet>.ts.net/“ und „öffentlich GitHub aktiv“.
4. Von außen prüfen (Handy im Mobilfunk oder ein Rechner ohne Tailscale):

   | Aufruf | Erwartung |
   | --- | --- |
   | `https://<maschine>.<tailnet>.ts.net/` | Anmeldeseite nur mit **Mit GitHub anmelden**; Anmeldung klappt |
   | `…/inbox`, `…/health`, `…/internal/cards`, `…/auth/emergency` | 404 |
   | `…/broker/` | ohne Anmeldung: Weiterleitung zur Anmeldung; mit dem Eigentümerkonto: Broker zum Ansehen |
   | `https://<maschine>.<tailnet>.ts.net:8443/` | nicht mehr erreichbar |

   Im Tailnet funktionieren unter derselben Adresse weiter Geräte-API, `/broker/` (ohne Bestätigung) und Seiten „nur im Tailnet“.
5. In der OAuth App (Schritt 2) die Rückruf-URL auf `https://<maschine>.<tailnet>.ts.net/auth/github/callback` (ohne Port) ändern.

Zurück auf `:8443`: die Zeile wieder entfernen (oder auf 8443 setzen) und `sudo pocket-update`.

## Weitere Konten

Weitere GitHub-Konten dürfen sich aus dem Internet an der Webseite anmelden, auf Wunsch nur an einzelnen Seiten ([Spec 017](../specs/017-web-konten/spec.md)). Verwaltet wird das im Rechte-Broker (im Tailnet oder von außen mit deinem Eigentümerkonto):

1. `https://<maschine>.<tailnet>.ts.net/broker/` öffnen, Menü **Tresor und Zugang**, Karte **Webseite: GitHub-Konten**. Beim ersten Öffnen übernimmt der Broker dein Konto aus `PDC_GITHUB_ALLOWED_ID` als **Eigentümer** (Tresor muss entsperrt sein).
2. Bei **GitHub-Login oder ID** den Login der Person eintragen und **Auflösen** klicken. Die Seite zeigt „<login> → ID <zahl>“; entscheidend ist die Zahl.
3. **alle Seiten** lassen oder abwählen und einzelne Seiten ankreuzen (z. B. nur `palast`).
4. **Hinzufügen**. Der Broker liefert die Liste als Datei `github-accounts` an pocket-server; sie gilt sofort, ohne Neustart. Das Protokoll und der Concierge vermerken die Änderung.

Danach meldet sich die Person über **Mit GitHub anmelden** an (mit Zwei-Faktor-Anmeldung, sonst wird sie abgelehnt). Sie sieht auf der Startseite nur ihre Seiten; andere Seiten antworten mit 403.

- **Seiten ändern:** in der Zeile des Kontos „alle“ bzw. die Häkchen setzen, **Seiten speichern**.
- **Entfernen:** **Entfernen**; laufende Sitzungen des Kontos enden sofort.
- **Eigentümer:** genau ein Konto, immer alle Seiten, als Einziges auch `/broker/` und andere Seiten der Zone „nur Eigentümer“. Übertragen mit **Zum Eigentümer machen**. Der Eigentümer und das letzte Konto lassen sich nicht entfernen, damit du dich nicht aussperrst.
- Sobald die Liste existiert, wertet pocket-server `PDC_GITHUB_ALLOWED_ID` nicht mehr aus.

## Notzugang

Falls GitHub ausfällt oder die App kaputt ist, gibt es einen Einmal-Link vom Terminal:

```bash
sudo pocket-web-login emergency
```

Er gilt 10 Minuten, nur einmal und nur **lokal** über einen SSH-Tunnel (der Befehl nennt ihn). Im Tailnet brauchst du ihn nicht, dort reicht die Tailscale-Identität. Die Sitzung gilt 12 Stunden. Den Link nicht weitergeben oder speichern; über die Frontdoor liefert `/auth/emergency` immer 404. Alle Sitzungen beenden: `sudo pocket-web-login logout-all`.

## Wenn etwas nicht klappt

| Meldung bzw. Lage | Was tun |
| --- | --- |
| GitHub meldet „redirect_uri is not associated with this application“ | Die Rückruf-URL in Schritt 2 stimmt nicht genau (Port, Schreibweise, Schrägstrich am Ende). Häufigster Fall: In der App steht noch `…:8443/auth/github/callback`, der Eingang läuft aber schon auf 443 (oder umgekehrt). Welche Adresse der Server nutzt, zeigt `sudo pocket-web-login status`. Login und Broker-Bestätigung nutzen dieselbe URL. |
| Broker: „Nur ansehen: GitHub-Zugangsdaten fehlen dem Broker“ | Tresor einmal entsperren oder den Dienst-Zugang `github-oauth` neu speichern; der Broker legt sich dann eine eigene Kopie an ([anleitung-broker.md](anleitung-broker.md)). |
| Broker: Bestätigung „ist nicht der Eigentümer“ | Im Browser ist bei GitHub ein anderes Konto angemeldet; GitHub zeigt die Kontoauswahl, dort das Eigentümerkonto wählen. |
| „Dieses Konto ist nicht freigegeben“ | Falsche Konto-ID in Schritt 5 oder im Browser ist ein anderes GitHub-Konto angemeldet. |
| „Bitte bei GitHub die Zwei-Faktor-Anmeldung einschalten“ | Schritt 1. |
| „GitHub hat keine Angabe zur Zwei-Faktor-Anmeldung geliefert“ | GitHub liefert das Feld nicht; ohne diese Angabe lässt der Server niemanden herein. Melde das; Spec 015, „Offene Punkte“. |
| GitHub nicht erreichbar oder App kaputt | Im Tailnet geht alles weiter (ohne Anmeldung); Änderungen im Broker warten auf GitHub. Lokal: `sudo pocket-web-login emergency`. |
| Öffentlich nur 404 bzw. „nicht eingerichtet“ | Die GitHub-Werte fehlen oder sind ungültig: `sudo pocket-web-login check`. |
| „Anmeldung abgelaufen“ direkt nach GitHub | Start und Rückruf liefen über verschiedene Adressen. Die Rückruf-Basis (`sudo pocket-web-login status`) und die URLs in Schritt 2 vergleichen; nach dem Wechsel auf 443 `sudo pocket-update` ausführen. |
| `pocket-update` meldet „Öffentlicher Eingang auf 443 verweigert“ | Zugangsdaten fehlen oder noch keine Probe-Anmeldung: Schritte 5 bis 7. |
| Secret versehentlich irgendwo eingefügt (Chat, Datei) | Bei GitHub unter **Client secrets** ein neues erzeugen, das alte löschen, Schritt 5 wiederholen („vorhandenes ersetzen“). |
| Broker meldet „Tresor versiegelt“ | Erst entsperren ([anleitung-broker.md](anleitung-broker.md), Schritt 6). Die schon ausgelieferte Datei bleibt auch bei versiegeltem Tresor erhalten. |

## Was im Repo steht und was nicht

Im Repo stehen nur Platzhalter. Client-ID, Client-Secret und Konto-ID liegen ausschließlich im Broker auf deinem Server, Tailnet- und Maschinenname in `/etc/pocket-concierge/`.
