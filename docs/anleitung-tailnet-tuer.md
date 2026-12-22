# Anleitung: Tailnet-Tür nicht fälschbar (Spec 065)

Im Tailnet reicht deine Tailscale-Identität für alles, auch für Freigaben im Broker. Bisher reichte `tailscale serve` die Anfragen über einen lokalen TCP-Port an die Frontdoor weiter. Diesen Port kann jeder Prozess auf dem Server ansprechen, also auch jede Rolle. Mit dem Schalter dieser Anleitung kommt die Tailnet-Identität nur noch über einen Unix-Socket, den nur die Frontdoor und der Tailscale-Dienst erreichen. pocket-server, Broker, Kartenverteiler und Queue glauben die Identität dann nur noch, wenn die Anfrage nachweislich von der Frontdoor kommt.

Das ist die Vorbedingung für die Härtung H1 ([anleitung-haertung.md](anleitung-haertung.md)). Spec: [065](../specs/065-tailnet-tuer/spec.md).

## Was es bringt und was nicht

- **Mit H1:** Eine Rolle kann sich nicht mehr als du ausgeben, auch nicht im Broker.
- **Ohne H1 nur Teilschutz:** Rollen haben dann noch sudo und laufen unter derselben Kennung wie die Frontdoor. Wer es darauf anlegt, kommt also weiter an alles. Einschalten lohnt sich trotzdem vorher: So siehst du im Alltag, dass alles geht, bevor H1 dazukommt.
- **Bleibt auch mit H1:** pocket-server, Kartenverteiler, Queue und Rollen teilen eine Kennung. Eine Rolle kann deren Dateien lesen und in deren Laufzeitordnern etwas verändern. Der Broker ist davon nicht betroffen.
- **Seiten von Rollen** mit eigenem Dienst (`pocket-site add … --upstream http://127.0.0.1:<port>`) bekommen die Identität weiter über TCP. Wer dort Rechte an die Identität knüpft, muss wissen, dass andere Rollen den Port auch erreichen.

## Umschalten

1. Stand einspielen (der Schalter bleibt aus, nichts ändert sich):
   ```
   sudo pocket-update
   pocket-status            # Zeile „Tailnet-Tür: Port 127.0.0.1:8080, lokal nachahmbar …“
   ```
2. Schalter setzen, in `/etc/pocket-concierge/pocket-concierge.env`:
   ```
   POCKET_CONCIERGE_TAILNET_SOCKET=1
   ```
3. Einrichten:
   ```
   sudo pocket-update
   ```
   Das schreibt `/etc/pocket-concierge/tailnet-tuer.env`, startet pocket-server, Broker, Kartenverteiler und Queue neu, lädt die Frontdoor neu und stellt `tailscale serve` (im gemeinsamen Eingang auch Funnel) auf `unix:/run/pocket-frontdoor/tailscale.sock` um. Für einige Sekunden ist die Seite im Tailnet dabei nicht erreichbar.
4. Prüfen mit der Prüfliste unten.

`pocket-update` legt den Schalter nie selbst um, `pocket-site` auch nicht.

## Prüfliste nach dem Umschalten

Am Server:

- [ ] `pocket-status` zeigt „Tailnet-Tür: Unix-Socket …“ und „Tailnet: tailscale serve → Unix-Socket der Frontdoor“.
- [ ] `sudo tailscale serve status` zeigt für 443 das Ziel `unix:/run/pocket-frontdoor/tailscale.sock`; im gemeinsamen Eingang steht dort auch Funnel.
- [ ] `sudo journalctl -u pocket-server -u pocket-broker -u pocket-karten -u pocket-eingang --since -10min | grep abgewiesen` ist leer, solange du nur normal klickst. Steht dort die Frontdoor selbst als abgewiesen, stimmt die Identität nicht: Rückweg und melden.

Im Browser im Tailnet:

- [ ] Startseite und `/concierge/` ohne Anmeldung, Karte und Eingabe gehen.
- [ ] `/broker/` zeigt dich als Akteur `tailnet:<dein-login>`; eine harmlose Aktion (etwa die Liste neu laden) geht.
- [ ] `/karten/`, `/eingang/`, `/architektur/` und eine Seite einer Rolle öffnen.
- [ ] `/concierge/dateien/`: eine kleine Datei hochladen und wieder löschen.
- [ ] Die Adresse in der Adresszeile bleibt der Name des Servers (keine Umleitung auf `localhost`).

Von außen (Telefon ohne Tailscale, über Funnel), falls eingeschaltet:

- [ ] `/login` erscheint, die Anmeldung mit GitHub kommt zurück.
- [ ] Seiten mit Zone `public` und `/broker/` als Eigentümer.
- [ ] Geräte (Playdate, R1, Bilderrahmen), falls von außen eingeschaltet: eine Karte kommt an.

Geht ein Punkt nicht: Rückweg und den Punkt melden.

## Rückweg

```
# in /etc/pocket-concierge/pocket-concierge.env
POCKET_CONCIERGE_TAILNET_SOCKET=0
sudo pocket-update
```

Das stellt die Frontdoor, `tailscale serve` und Funnel zurück auf den Port, leert `tailnet-tuer.env` und startet die Dienste neu. Erreichst du die Seite im Tailnet gar nicht mehr, geht das per SSH am Server (Tailscale SSH oder normaler SSH-Zugang).

## Zusammen mit H1

`sudo pocket-hardening check` verlangt den Schalter und prüft, dass `tailscale serve` nur noch auf Unix-Sockets zeigt (einzige Ausnahme: Funnel auf den öffentlichen Eingang der Frontdoor). Erst dann lässt sich H1 einschalten. Mit H1 läuft die Frontdoor unter einer eigenen Kennung; erst dann können Rollen den Socket wirklich nicht mehr öffnen.

Seit Spec 065 spielt `pocket-update` mit H1 Änderungen an der Web-Oberfläche (`server/web/`) nicht mehr ohne Freigabe ein: Sie läuft auf derselben Adresse wie `/broker/`.
