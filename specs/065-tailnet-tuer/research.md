# Research: Tailnet-Tür nicht fälschbar

Stand 2026-12-22. Nur lesend geprüft; am Server wurde nichts umgestellt.

## 1. Kann `tailscale serve` auf einen Unix-Socket zeigen?

**Ja.** Installiert ist tailscale 1.104. `tailscale serve --help` und `tailscale funnel --help` nennen ausdrücklich „a Unix domain socket (e.g., unix:/tmp/myservice.sock)“ mit dem Beispiel `tailscale serve unix:/var/run/myservice.sock` („Linux/macOS/BSD only“). Funnel nutzt denselben Befehlspfad und dieselbe Konfiguration (`AllowFunnel` je Port). Die Wissensseite zu `tailscale serve` (kb 1242) erwähnt Unix-Ziele nicht und spricht noch von „only `http://127.0.0.1`“; sie ist an dieser Stelle älter als die Software.

Aus dem Quelltext (`ipn/ipnlocal/serve.go`, BSD-3-Clause, nur gelesen):

- Ziele mit `unix:` bleiben in der Konfiguration unverändert (`"Proxy": "unix:/pfad"` in `tailscale serve status --json`). tailscaled verbindet sich je Anfrage neu und verweigert nur seinen eigenen Socket.
- Vor jeder Weitergabe löscht tailscaled `Tailscale-User-Login`, `-User-Name`, `-User-Profile-Pic`, `-Funnel-Request` und `-Headers-Info` in allen Schreibweisen sowie `Tailscale-App-Capabilities`.
- Funnel: nur `Tailscale-Funnel-Request: ?1`, keine Identität. Tailnet: Identität aus `WhoIs`, nicht für getaggte Knoten.
- **Unterschied zu TCP:** Bei Unix-Zielen setzt tailscaled `Host: localhost`; der Host der Anfrage steht in `X-Forwarded-Host`. Die Frontdoor setzt den Host deshalb am Tailnet-Socket aus `X-Forwarded-Host` (nur tailscaled erreicht den Socket, die Kopfzeile ist dort echt).

Offen bis zum Umschalten am echten Server: dass Funnel auf `unix:` in dieser Version wirklich trägt. Die Prüfliste der Anleitung prüft genau das zuerst; der Rückweg ist ein Befehl.

## 2. Interne Dienste nur für die Frontdoor: Unix-Socket mit Wächter oder Geheimnis-Kopfzeile?

| | Unix-Socket, Wächter per SO_PEERCRED und cgroup | Geheimnis-Kopfzeile Frontdoor → Dienst |
| --- | --- | --- |
| Wer prüft | der Kernel bezeugt Prozess und cgroup; nicht fälschbar ohne root | der Dienst vergleicht einen Wert |
| Wo liegt etwas Geheimes | nirgends | in der nginx-Konfiguration und bei jedem Dienst |
| Unter gemeinsamer Kennung | wirkt: in die cgroup `pocket-frontdoor.service` kommt kein Prozess ohne root | wirkt nicht: pocket-server, Kartenverteiler und Queue laufen unter der Kennung der Rollen und müssten den Wert lesen können, also auch jede Rolle |
| Vorhanden | Broker, Kartenverteiler und Queue haben den Wächter schon (`*_WEB_PEER`) | neu in jedem Dienst |
| Rotation, Leck in Logs | entfällt | nötig |

**Entscheidung: Unix-Socket mit Wächter.** Er ist robuster, weil er nichts Geheimes braucht und auch unter gemeinsamer Kennung trägt. pocket-server bekommt einen zusätzlichen Socket `/run/pocket-server/frontdoor.sock` und denselben Wächter wie die anderen Dienste. Die Socket-Datei bleibt 0666 wie bei den anderen Diensten: Das Dateirecht kann unter gemeinsamer Kennung nichts unterscheiden, der Wächter schon. Fremde Verbindungen werden sofort geschlossen und im Journal vermerkt.

## 3. Was bleibt für Rollen erreichbar?

Unverändert und ohne Tailnet-Identität: der Rollen-Socket des Brokers (Identität per SO_PEERCRED), `gh.sock`, das Git-Gateway `127.0.0.1:7380` (Identität per `sock_diag`), die Rollen-Sockets von Kartenverteiler und Queue, pocket-server über `127.0.0.1:8000` für lokale Aufrufe ohne Weiterleitungs-Kopfzeilen (`/health`, `/internal/cards`, Notzugang per SSH-Tunnel). Keiner dieser Wege wertet Tailscale-Kopfzeilen aus.

## 4. Wem gehört der Tailnet-Socket?

`/run/pocket-frontdoor/tailscale.sock` im Laufzeitordner der Frontdoor (systemd `RuntimeDirectory`, 0700, Eigentümer die Kennung der Frontdoor). nginx legt den Socket selbst an. Erreichbar ist er für die Frontdoor und root, also tailscaled. Mit H1 läuft die Frontdoor unter `pocket-frontdoor`, dann kann keine Rolle den Ordner öffnen; ohne H1 unter der Agenten-Kennung, dann schon (Grenze in spec.md).

## 5. Öffentlicher und gemeinsamer Eingang

- **Getrennt:** Tailnet am Socket, öffentlich weiter an `127.0.0.1:8081` hinter Funnel. Der öffentliche Block leert alle Tailscale-Kopfzeilen und setzt `X-PDC-Zone: public`; ein lokaler Prozess erreicht dort nur, was auch von außen geht.
- **Gemeinsam (443):** Der Verteiler lauscht am Socket; `tailscale serve` und Funnel zeigen beide auf `unix:…`. Die Zone entscheidet wie bisher die Funnel-Kennung, die jetzt nur noch tailscaled setzen kann.
