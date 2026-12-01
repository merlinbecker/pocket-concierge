# Anleitung: Rechte-Broker einrichten und benutzen

Der Rechte-Broker ist der sichere Ort für Tokens und Passwörter von Pocket Concierge ([Spec 005](../specs/005-rechte-broker/spec.md)). Du trägst Geheimnisse auf einer eigenen Seite ein, Rollen bitten um Zugang, du gibst frei, und der Broker benutzt das Geheimnis stellvertretend, ohne dass eine Rolle es je sieht. Die Werte liegen verschlüsselt in **OpenBao**, einem Tresor auf deinem Server. Diese Anleitung braucht kein Vorwissen; die Einrichtung dauert etwa 15 Minuten.

Platzhalter in spitzen Klammern ersetzt du durch deine Werte. Trage deine Werte nie in ein Repo, einen Chat oder eine Inbox ein.

| Platzhalter | Bedeutung |
| --- | --- |
| `<maschine>` | Name des Servers in Tailscale |
| `<tailnet>` | Name deines Tailnets (Tailscale-Admin-Konsole, **DNS**) |
| `<benutzer>` | Admin-Kennung auf dem Server |
| `<rolle>` | Name einer Rolle, z. B. die Bau-Rolle |

Die Seite des Brokers: **`https://<maschine>.<tailnet>.ts.net/broker/`**. Im Tailnet für dich mit vollen Rechten; von außen (Funnel, [Spec 018](../specs/018-broker-oeffentlich/spec.md)) nur nach dem GitHub-Login mit dem Eigentümerkonto, und Ändern nur nach einer frischen Bestätigung über GitHub. Ohne Anmeldung ist sie nie erreichbar.

## Wer was darf

**Im Tailnet darfst du alles**, allein über deine Tailscale-Identität aus der Allowlist: ansehen, OpenBao einrichten, entsperren, Geheimnisse eintragen, freigeben, verlängern, Sperre aufheben, privilegierte Aktionen (mit H1). Eine zusätzliche Bestätigung gibt es nicht; der Tailscale-Login läuft selbst über GitHub. Im Protokoll steht als Akteur `tailnet:<dein-login>`. Passkeys gibt es nicht mehr (Entscheidung vom 2026-11-30); alte Passkeys entfernt der Broker beim ersten Start nach dem Update und vermerkt das im Protokoll.

**Von außen (ohne Tailscale)** gilt:

| Wer | Ansehen | Ändern |
| --- | --- | --- |
| Eigentümerkonto mit GitHub-Sitzung | ja (Zustand, Anfragen, Freigaben, Namen der Geheimnisse, Protokoll) | nur nach **Mit GitHub bestätigen** (höchstens 5 Minuten alt, Konto-ID des Eigentümers, Zwei-Faktor-Anmeldung bei GitHub) |
| Gastkonto (weitere GitHub-Konten aus Spec 017) | nein, `/broker/` erscheint nicht einmal auf der Startseite | nein |
| ohne Anmeldung | nein (Weiterleitung zur Anmeldung) | nein |

„Ändern“ heißt hier alles, was etwas verändert: Eintragen, Löschen, Freigeben, Ablehnen, Verlängern, Entziehen, Entsperren, Sperren und Sperre aufheben, privilegierte Aktionen, Kontenänderungen. Im Protokoll steht dann `github:<dein-login>`. Die Bestätigung prüft der Broker selbst bei GitHub (eigener Anmeldeablauf, nicht über pocket-server). Abschalten lässt sich der Zugang von außen mit `POCKET_FRONTDOOR_BROKER_PUBLIC=0` in `/etc/pocket-concierge/pocket-concierge.env` und `sudo pocket-update`; dann gibt es `/broker/` von außen nicht (404).

### Von außen ändern: Mit GitHub bestätigen

1. `https://<maschine>.<tailnet>.ts.net/` öffnen, mit GitHub anmelden, auf der Startseite **Rechte-Broker** („auch von außen (nur Eigentümer)“) wählen. Oben steht „Von außen, GitHub-Login (Eigentümer)“ und „Nur ansehen“.
2. **Mit GitHub bestätigen** klicken (oben in der mitlaufenden Leiste oder im Hinweis über jedem Formular). GitHub zeigt dein Konto (gegebenenfalls Anmeldung und zweiter Faktor) und schickt dich zurück. Oben steht „Bestätigt als <dein-login> (noch 5 min)“.
3. Innerhalb von 5 Minuten ändern. Danach wieder bestätigen.

Füllst du zuerst ein Formular aus (z. B. **HTTP-Zugang anlegen**) und klickst **Speichern** ohne gültige Bestätigung, schickt die Seite nichts ab. Stattdessen erscheint rot „Für diese Änderung bitte mit GitHub bestätigen“ mit Knopf, oben und am Formular. Die Seite merkt sich die sichtbaren Felder (Name, Basis-URL, Pfade, Kopfzeile, Attribute) nur in diesem Browser-Tab (sessionStorage, höchstens 15 Minuten). **Geheime Werte merkt sie sich nie**: Nach der Rückkehr von GitHub ist das Formular wieder ausgefüllt, nur das Feld **Wert (Token)** ist leer. Wert neu einfügen und **Speichern**. Läuft die Bestätigung zwischendurch ab, kommt derselbe Hinweis. Jeder andere Fehler steht ebenfalls oben in der Leiste und am Formular; nichts schlägt still fehl.

Die Bestätigung läuft über dieselbe Rückruf-URL wie die Anmeldung, `https://<maschine>.<tailnet>.ts.net/auth/github/callback`. In der OAuth-App steht also genau diese eine URL (siehe [anleitung-github-login.md](anleitung-github-login.md)). Die Frontdoor erkennt den Rückruf des Brokers am Präfix `brk.` im Parameter `state` und reicht nur ihn an den Broker weiter; den Code tauscht der Broker selbst.

Fehlt der Knopf und steht dort „Nur ansehen: GitHub-Zugangsdaten fehlen dem Broker“, hat der Broker noch keine eigene Kopie der GitHub-Werte. Das löst sich, sobald der Tresor einmal entsperrt ist (der Broker liest die Werte dann selbst) oder du den Dienst-Zugang `github-oauth` neu speicherst. Ist der Tresor versiegelt und die Kopie fehlt, entsperrst du einmal im Tailnet.

## Was du brauchst

- Ein Gerät im Tailnet mit einem Browser. Dein Tailscale-Login steht in der Allowlist (`PDC_ALLOWED_LOGINS` in `/etc/pocket-concierge/server.env`). Ein Web-Passwort gibt es nicht mehr.
- Einen **Passwortmanager** und **Papier und Stift** für den Unseal-Schlüssel.

## 1. Nach dem Update prüfen

Nach `sudo pocket-update` am Terminal:

```bash
pocket-broker status
```

Erwartet: „Broker: läuft, OpenBao active, Tresor nicht eingerichtet …“. Steht dort „OpenBao inactive“ oder „nicht erreichbar“, zeigt `journalctl -u openbao -n 50` den Grund (meist: Download fehlgeschlagen; `sudo pocket-update` erneut).

## 2. Seite öffnen

Im Tailnet `https://<maschine>.<tailnet>.ts.net/broker/` öffnen. Eine Anmeldung braucht es nicht; oben steht „Angemeldet über Tailscale: <dein-login>“.

## 3. OpenBao initialisieren und den Unseal-Schlüssel sichern

1. Unter **Einrichtung** auf **OpenBao initialisieren** klicken und die Rückfrage bestätigen.
2. Die Seite zeigt den **Unseal-Schlüssel** (eine lange Zeichenfolge, endet meist auf `=`). **Er erscheint genau einmal.** Der Server speichert ihn nicht.
3. Sichere ihn **jetzt** zweimal:
   - im **Passwortmanager** als neuen Eintrag „Pocket Concierge Broker Unseal“ (zum Einfügen nach jedem Neustart),
   - auf **Papier** (sorgfältig abschreiben, Groß- und Kleinschreibung beachten) und an einem sicheren Ort aufbewahren.
4. Den Schlüssel zur Kontrolle in das Feld darunter einfügen und **Gesichert** klicken. Die Seite vergleicht nur im Browser und löscht ihn dann aus der Anzeige.

Danach steht oben „Tresor: entsperrt“. Ohne diesen Schlüssel lässt sich der Tresor nach einem Neustart nicht mehr öffnen, und die Geheimnisse sind verloren. Es gibt bewusst keinen Ersatzschlüssel auf dem Server.

Als Nächstes, wenn du die Webseite auch aus dem Internet nutzen willst: die GitHub-Werte eintragen (Dienst-Zugang, Schritt 4 und [anleitung-github-login.md](anleitung-github-login.md)).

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

3. **Speichern**.

Der Wert ist ab jetzt **nicht mehr lesbar**, auch nicht für dich. Angezeigt werden nur Name, Ziel und die letzten vier Zeichen. Neues Token: dasselbe Formular mit „vorhandenes ersetzen“.

**Vorlage „Mistral (Voxtral)“** (Spec 029): füllt Name `mistral`, Basis-URL, `POST` und `/v1/audio/transcriptions`; du fügst nur den Key ein und lässt das Häkchen „gleich freigeben für `dienst:pocket-server`“ stehen. Danach transkribiert pocket-server über den Broker: [anleitung-transkription.md](anleitung-transkription.md).

### Dienst-Zugang (z. B. GitHub-Anmeldung für pocket-server)

Für Dienste des Servers, die Zugangsdaten selbst brauchen. Das ist der einzige Fall, in dem ein Wert den Broker verlässt: als Datei, die nur dieser Dienst lesen kann, nie an eine Rolle. Schritt für Schritt für GitHub: [anleitung-github-login.md](anleitung-github-login.md), Schritt 5.

### GitHub-Konten der Webseite

Wer sich aus dem Internet über GitHub anmelden darf und welche Seiten er sieht, stellst du im Abschnitt **Webseite: GitHub-Konten** ein: Login auflösen, Seiten wählen, hinzufügen; entfernen beendet die Sitzungen des Kontos sofort. Schritt für Schritt: [anleitung-github-login.md](anleitung-github-login.md), Abschnitt „Weitere Konten“.

## 5. Freigeben

Eine Rolle fragt an, z. B.:

```bash
pocket-secret request bilderrahmen-wohnzimmer --zweck "Tagesbild hochladen" --dauer 30d
```

Der Concierge bekommt einen Hinweis und sagt dir Bescheid. Auf `/broker/` unter **Offene Anfragen**:

- Dauer wählen (1 Stunde, 1 Tag, 7 Tage, 30 Tage, bis Widerruf) und **Freigeben**, oder
- **Ablehnen** (mit optionaler Begründung).

Direkt freigeben ohne Anfrage: **Aktive Freigaben** → „Freigabe direkt anlegen“ (`rolle:<rolle>`, Geheimnis, Dauer).

Jederzeit: **Entziehen** bei einer Freigabe oder oben **Alles sperren** (stoppt sofort jede Nutzung); „Sperre aufheben“ und „Verlängern“ ebenso direkt.

Die Rolle benutzt das Geheimnis dann so (sie sieht das Token nie):

```bash
pocket-secret http bilderrahmen-wohnzimmer PUT '/api/push/v1/frames/{frame_id}/image' \
  --data-file bild.png --header 'Content-Type: image/png'
```

## 6. Nach einem Neustart entsperren

Nach jedem Neustart des Servers (oder von OpenBao) ist der Tresor **versiegelt**. Rollen bekommen bis dahin „versiegelt“, nichts wird gesendet. Der Concierge schickt dir eine Karte **„Broker entsperren“**.

1. Im Tailnet `/broker/` öffnen (von außen: anmelden und erst **Mit GitHub bestätigen**).
2. Unter **Tresor entsperren** den Unseal-Schlüssel aus dem Passwortmanager einfügen, **Entsperren**.
3. Oben steht „Tresor: entsperrt“. Freigaben und Geheimnisse sind unverändert.

Der Broker reicht den Schlüssel direkt an OpenBao weiter und speichert oder protokolliert ihn nicht. Nach 5 falschen Versuchen in 15 Minuten pausiert das Entsperren 15 Minuten, und der Concierge bekommt einen Hinweis.

Am Terminal geht es auch: `sudo env BAO_ADDR=unix:///run/openbao/openbao.sock bao operator unseal`.

## 7. Automatischer Upload auf den Bilderrahmen

Der Dienst `pocket-frame-push` lädt die Tageskarte (nur diese, seit 2026-12-01) zu festen Zeiten (Standard: Start 05:30, stündlich 06:00–18:00, Abschluss 19:00 mit der Abendkarte; Spec 027, 030) von selbst auf einen E-Ink-Bilderrahmen (Spec 020). Er ist eine eigene systemd-Unit; der Broker erkennt ihn daran als **`dienst:pocket-frame-push`**, unabhängig von jeder Rolle. Er braucht deshalb eine eigene Freigabe.

1. HTTP-Zugang für den Bilderrahmen-Dienst eintragen (Abschnitt 4), z. B. Name `rahmen-beispiel`, Methode `PUT`, Pfadmuster `/api/push/v1/frames/{frame_id}/image`, Attribut `frame_id=<id-des-rahmens>`.
2. In `/etc/pocket-concierge/pocket-concierge.env` eintragen und einspielen:

```bash
POCKET_CONCIERGE_FRAME_PUSH=rahmen-beispiel                 # mehrere: "rahmen-a rahmen-b", leer = aus
# optional:
# POCKET_CONCIERGE_FRAME_PUSH_PROFILE=picpak-400x300       # einziges Profil; je Rahmen auch rahmen-a:picpak
# POCKET_CONCIERGE_FRAME_PUSH_PATH=/api/push/v1/frames/{frame_id}/image?dither=none
# POCKET_CONCIERGE_FRAME_PUSH_MORNING=05:30                # Wechsel auf den neuen Tag (Zeitzone POCKET_CONCIERGE_TZ)
# POCKET_CONCIERGE_FRAME_PUSH_TIMES=05:30,06:00-18:00/60,19:00   # Start, stündlich, Abschluss (Spec 030)
```

```bash
sudo pocket-update
```

3. Beim ersten Upload fehlt die Freigabe: Der Dienst stellt selbst **eine** Anfrage (`dienst:pocket-frame-push`, Geheimnis `rahmen-beispiel`), und der Concierge bekommt einen Hinweis. Auf `/broker/` unter **Offene Anfragen** freigeben, Dauer am besten **bis Widerruf**. Alternativ ohne Anfrage: **Aktive Freigaben** → „Freigabe direkt anlegen“ mit Identität `dienst:pocket-frame-push`, Geheimnis `rahmen-beispiel`, benutzen. Solange die Freigabe fehlt, fragt der Dienst jede Minute beim Broker nach (`pocket-secret list`, nur Namen, nie Geheimnisse) und lädt innerhalb einer Minute nach der Freigabe von selbst hoch. Ein Neustart (`sudo systemctl restart pocket-frame-push`) versucht sofort.
4. Prüfen: `pocket-status` (Zeile „Bilderrahmen“: letzter Upload, Ergebnis, nächster geplanter Zeitpunkt) und `journalctl -u pocket-frame-push`.

**Welche Karte gilt:** Ab 05:30 die neueste Karte des Tages, also morgens und tagsüber die Tageskarte (`heute-<Datum>`), abends die Abendkarte (`abend-<Datum>`), bis eine neuere Tageskarte kommt. Über Nacht bis 05:30 bleibt die Karte des Vortags stehen, auch wenn schon eine Tageskarte für den neuen Tag da ist. Gibt es um 05:30 noch keine Karte des neuen Tages, bleibt das alte Bild.

**Wann hochgeladen wird:** sobald sich das Bild ändert (Prüfsumme), höchstens einmal pro Minute je Rahmen; was innerhalb der Minute kommt, wird zum neuesten Stand zusammengefasst. Antwortet der Bilderrahmen-Dienst mit 429, wartet der Dienst die angegebene Zeit ab; bei 5xx oder Netzfehlern mit wachsendem Abstand bis 30 Minuten. Ist der Tresor versiegelt oder fehlt die Freigabe, gibt es **einen** Hinweis an den Concierge; danach fragt der Dienst still jede Minute beim Broker nach (`pocket-secret status` bzw. `list`) und lädt sofort hoch, sobald entsperrt bzw. freigegeben ist.

**Nach einem Neustart** des Dienstes (oder `sudo pocket-update`) gilt keine gespeicherte Wartezeit aus fehlender Freigabe, versiegeltem Tresor, Netz- oder Zielfehlern: Der erste Versuch kommt sofort. Nur ein `Retry-After` des Bilderrahmen-Dienstes (429) gilt weiter, höchstens bis zum gespeicherten Zeitpunkt, und die Grenze von einem Upload pro Minute bleibt. Im Journal stehen Zugang, Kartenschlüssel, Prüfsumme und Ergebnis, nie das Token oder Kartentexte.

**Ausschalten:** Zeile leeren, `sudo pocket-update`. Entziehen der Freigabe auf `/broker/` stoppt den Upload sofort.

## 8. Protokoll

Unten auf der Seite: jedes Ereignis (Anlegen, Anfragen, Freigaben, Nutzung mit Ziel und Ergebnis, Entsperren), jeweils mit Akteur (`tailnet:<login>`, `github:<login>` von außen, `rolle:<name>`, `dienst:<unit>` wie `dienst:pocket-frame-push`, `admin`, `broker`); Bestätigungen über GitHub stehen als Ereignis `step-up` (ok, abgelehnt mit Grund), filterbar nach Rolle, Geheimnis und Ereignis. „Verkettung: unverändert“ heißt, dass niemand Einträge verändert oder gelöscht hat. Werte stehen nie im Protokoll. `pocket-status` zeigt eine Zusammenfassung.

## 9. Notfall und Wiederherstellung

| Lage | Was tun |
| --- | --- |
| Verdacht, dass etwas missbraucht wird | `/broker/` → **Alles sperren**, oder am Terminal `sudo pocket-broker lock`. Zusätzlich den Tresor versiegeln: `sudo pocket-broker seal`. Danach Protokoll ansehen, betroffene Tokens beim Dienst neu erzeugen und im Broker ersetzen. |
| Token irgendwo im Klartext gesehen (Chat, Datei) | Gilt als kompromittiert: beim Dienst ein neues erzeugen, im Broker ersetzen, das alte beim Dienst widerrufen. |
| Kein Zugang zum Tailnet | Von außen anmelden, mit GitHub bestätigen und dort sperren. Sonst Tailscale wieder in Ordnung bringen (der Login läuft über GitHub). Am Terminal gehen `sudo pocket-broker lock` und `seal`. |
| GitHub-Konto des Eigentümers kompromittiert | Sofort `sudo pocket-broker lock` und `seal` am Terminal oder im Tailnet sperren; `POCKET_FRONTDOOR_BROKER_PUBLIC=0` und `sudo pocket-update`; bei GitHub Passwort und zweiten Faktor erneuern und die Autorisierung der OAuth-App widerrufen. |
| Unseal-Schlüssel nur noch auf Papier | Damit entsperren und neu in den Passwortmanager übertragen. |
| Unseal-Schlüssel ganz verloren | Die Geheimniswerte sind nicht wiederherstellbar (gewollt). `sudo pocket-broker reset-vault --yes` legt die alten Tresordaten beiseite und startet OpenBao leer. Dann Schritt 3 (neu initialisieren) und alle Tokens bei den Diensten neu erzeugen und eintragen. Freigaben und Protokoll im Broker bleiben. |
| Einrichtung meldet „unvollständig“ | Wie „Unseal-Schlüssel verloren“: `sudo pocket-broker reset-vault --yes`, dann neu initialisieren. |
| Server aus Sicherung wiederherstellen | Tresordaten liegen verschlüsselt in `/var/lib/openbao/data`, Broker-Daten in `/var/lib/pocket-broker`. Nach dem Zurückspielen und `sudo pocket-update` mit dem Unseal-Schlüssel entsperren. Ist der Server neu aufgesetzt, fehlt das verschlüsselte AppRole-Credential (`/etc/credstore.encrypted/`); dann wie „Unseal-Schlüssel verloren“ neu einrichten. |
| Broker abschalten | `POCKET_CONCIERGE_BROKER=0` in `/etc/pocket-concierge/pocket-concierge.env`, `sudo pocket-update`. Daten bleiben. |

## Sicherheit, ehrlich

- **Was der Broker schützt:** Geheimnisse liegen nicht mehr in Dateien oder Chats der Rollen, erscheinen nicht in Verläufen und gehen nur an das freigegebene Ziel. Eine Kopie der Platte oder ein Snapshot verrät ohne den Unseal-Schlüssel nichts.
- **Tailnet als einziger Faktor:** Wer im Tailnet mit einem Login aus der Allowlist ist, darf alles. Schütze deshalb dein Tailscale- bzw. GitHub-Konto (Zwei-Faktor-Anmeldung) und die Geräte im Tailnet.
- **Von außen: GitHub-Konto plus 2FA:** Von außen ist dein GitHub-Konto (mit Zwei-Faktor-Anmeldung) der einzige Schlüssel, zweimal geprüft (Anmeldung bei pocket-server und Bestätigung beim Broker). GitHub fragt bei einer schon erlaubten App nicht jedes Mal nach dem Passwort: Die Bestätigung beweist „das Eigentümerkonto hat gerade eben in diesem Browser bei GitHub zugestimmt“, nicht eine neue Passworteingabe. Wer deine GitHub-Sitzung im Browser übernimmt, könnte also bestätigen. Wer das nicht will, schaltet den Zugang von außen ab (`POCKET_FRONTDOOR_BROKER_PUBLIC=0`).
- **Was er (noch) nicht schützt:** Ohne Härtung H1 ([Spec 016](../specs/016-haertung-h1/spec.md)) hat die Kennung der Rollen `sudo` ohne Passwort und könnte den Speicher des entsperrten Brokers lesen. Außerdem kann ein Prozess auf dem Server die Kopfzeilen von Tailscale über `127.0.0.1` nachahmen und hätte dann dieselben Rechte wie du im Tailnet. Deshalb ist für H1 eine nicht fälschbare Zonenbindung Vorbedingung (`tailscale serve` auf einen Unix-Socket der Frontdoor; noch nicht gebaut, `sudo pocket-hardening check` meldet es).

## Für Neugierige

OpenBao läuft unter eigener Kennung `openbao`, nur über einen Unix-Socket (kein Netzwerkport, keine eigene Web-Oberfläche), mit Shamir-Siegel 1 von 1. Der Broker (`pocket-broker`, eigene Kennung) meldet sich per AppRole an; dessen Zugangsdaten liegen als verschlüsseltes systemd-Credential und nützen ohne Unseal-Schlüssel nichts. Installiert wird eine festgelegte Version, deren Signatur und Prüfsumme `setup-host.sh` bei jeder Installation prüft. Einzelheiten: [research.md](../specs/005-rechte-broker/research.md), Abschnitte 10 bis 17.
