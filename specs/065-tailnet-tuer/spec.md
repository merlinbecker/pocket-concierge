# Feature Specification: Tailnet-Tür nicht fälschbar

**Feature Branch**: `065-tailnet-tuer`
**Created**: 2026-12-22
**Status**: gebaut, Schalter standardmäßig aus (`POCKET_CONCIERGE_TAILNET_SOCKET=0`); Umschalten durch den Nutzer steht aus
**Input**: `tailscale serve` (und im gemeinsamen Eingang auch Funnel) reicht Anfragen an die Frontdoor auf `127.0.0.1:8080` weiter. Frontdoor, pocket-server und die Web-Sockets von Broker, Kartenverteiler und Queue glauben den Tailscale-Kopfzeilen bzw. der Kopfzeile `X-PDC-Zone`. Jeder lokale Prozess, also jede Rolle, kann diese Ports direkt ansprechen, die Kopfzeilen setzen und gilt dann als Eigentümer im Tailnet, bis hin zu Freigaben im Broker. Diese Lücke blockiert die Härtung H1 (Spec 016, gebaut, aus). Anleitung: [docs/anleitung-tailnet-tuer.md](../../docs/anleitung-tailnet-tuer.md).

## Befund

1. **`tailscale serve` und `tailscale funnel` können Unix-Sockets als Ziel** (`unix:/pfad`), laut `tailscale serve --help` und `tailscale funnel --help` der installierten Version 1.104 („Expose a service listening on a Unix socket (Linux/macOS/BSD only)“). Die Wissensseite zu `tailscale serve` erwähnt das nicht; maßgeblich sind Hilfe und Quelltext (`ipn/ipnlocal/serve.go`, BSD-3-Clause, gelesen, nicht übernommen).
2. **Was tailscaled an ein Unix-Ziel schickt:** Es löscht eingehende `Tailscale-User-Login`, `-User-Name`, `-User-Profile-Pic`, `-Funnel-Request`, `-Headers-Info` (alle Schreibweisen, auch mit `_`) und `Tailscale-App-Capabilities`. Bei Funnel setzt es nur `Tailscale-Funnel-Request: ?1` und keine Identität, im Tailnet die Identität (nicht für getaggte Knoten). Bei Unix-Zielen ist `Host` immer `localhost`; der echte Host steht in `X-Forwarded-Host`. `X-Forwarded-For` und `X-Forwarded-Proto` setzt es wie bisher.
3. **Wer ruft wen:** Rollen nutzen pocket-server über `127.0.0.1:8000` nur lokal ohne Weiterleitungs-Kopfzeilen (`pocket-card` → `/internal/cards`, `pocket-status` → `/health`, der Kartenverteiler → `/internal/karten/interaktion`). Niemand außer der Frontdoor braucht dort die Tailnet-Identität. Die Web-Sockets von Broker, Kartenverteiler und Queue nutzt nur die Frontdoor; ihre Rollen-Sockets, `gh.sock` und das Git-Gateway `127.0.0.1:7380` erkennen Aufrufer am Socket (SO_PEERCRED, cgroup bzw. `sock_diag`) und werten keine Tailscale-Kopfzeilen aus.
4. **Wächter gibt es schon:** Broker (mit H1), Kartenverteiler und Queue können am Web-Socket nur Verbindungen einer Identität zulassen (`*_WEB_PEER`, cgroup). Gesetzt wurde das bisher nur im Broker und nur mit H1.

## User Scenarios & Testing

### User Story 1 – Eine Rolle kann sich nicht als Eigentümer ausgeben (P1)

Mit eingeschaltetem Schalter zeigt `tailscale serve` auf einen Unix-Socket im Laufzeitordner der Frontdoor. Eine Rolle, die `127.0.0.1:8080`, `127.0.0.1:8000` oder einen Web-Socket mit gefälschten Kopfzeilen anspricht, bekommt keine Tailnet-Rechte.

**Acceptance** (`host/tests/frontdoor_integration.sh` mit echtem nginx und pocket-server, `server/tests/test_tailnet_tuer.py`, `broker/tests/test_priv.py`): über den Socket mit Identität → 200; `127.0.0.1:8080` lauscht nicht mehr; TCP an pocket-server mit `Tailscale-User-Login` (auch mit `X-PDC-Zone: tailnet`) → 403; lokale Aufrufe ohne Kopfzeilen (`/health`) wie bisher; der Socket von pocket-server schließt Verbindungen fremder Identitäten sofort; der Broker übernimmt `PKB_WEB_PEER` auch ohne H1.

### User Story 2 – Alles geht weiter wie vorher (P1)

Nach dem Umschalten funktionieren Tailnet, Funnel (getrennter und gemeinsamer Eingang), alle Seiten, Broker, Kartenverteiler, Queue, Geräte und Rückrufe wie vorher.

**Acceptance**: Integrationstest im getrennten und im gemeinsamen Eingang (Host aus `X-Forwarded-Host`, Funnel-Kennung → öffentlich, öffentlicher Eingang unverändert an TCP); `host/tests/test-funnel.sh` (Ziele `unix:…`, Umstellen und Rückweg im gemeinsamen Eingang, Funnel nie auf den Tailnet-Socket bei getrennten Eingängen); Prüfliste in der Anleitung für den echten Server.

### User Story 3 – Umschalten bewusst, Rückweg mit einem Befehl (P1)

Der Schalter steht in `/etc/pocket-concierge/pocket-concierge.env`, Standard 0. `pocket-update` stellt nie um, `pocket-site` auch nicht. `pocket-status` zeigt Schalter und Zustand.

**Acceptance** (`host/tests/test-pocket-site.sh`): Schalter 1 ohne `pocket-update` → `pocket-site` behält den Port; `tailnet-tuer.env` mit den fünf Werten, unverändert → kein Neustart; aktive Socket-Konfiguration bleibt bei `pocket-site`; Statuszeilen für alle Zustände; Schalter 0 → Datei ohne Werte.

### User Story 4 – H1 erkennt die Vorbedingung (P2)

`pocket-hardening check` verlangt Schalter 1 und einen `tailscale serve`, der nur auf Unix-Sockets zeigt (einzige Ausnahme: Funnel auf den öffentlichen Eingang der Frontdoor).

**Acceptance** (`host/tests/test-hardening.sh`): TCP-Ziel, Funnel auf den alten Tailnet-Port, ein zweiter Tailnet-Handler auf TCP oder Schalter 0 → Problem; gemeinsamer Eingang am Socket mit Funnel → in Ordnung.

### Edge Cases

- Funnel zeigt bei getrennten Eingängen auf den Tailnet-Socket → `setup-host.sh` stoppt wie bei einem privaten Port (`funnel_risky`); nginx beantwortet Anfragen mit Funnel-Kennung am Tailnet-Block mit 404; pocket-server wertet die Funnel-Kennung ohnehin als öffentlich.
- Schalter 1, aber die Frontdoor startet nicht → `tailscale serve` zeigt wie bisher direkt auf pocket-server, und pocket-server lässt die Tailnet-Identität über TCP nicht mehr zu: im Tailnet 403, bis die Frontdoor läuft oder der Schalter zurück auf 0 steht (`setup-host.sh` warnt). Bewusst fail-closed.
- Kurze Unterbrechung beim Umschalten: Die Frontdoor lädt neu, bevor `tailscale serve` umgestellt ist (Sekunden).
- Seiten von Rollen (`pocket-site --upstream http://127.0.0.1:<port>`) bekommen weiter `X-PDC-Zone` und die Tailscale-Identität über TCP. Dienste von Rollen gehören den Rollen; wer dort Identität prüft, muss das wissen (Anleitung).

## Requirements

- **FR-001**: `frontdoor.py --tailnet-socket <pfad>`: Der Tailnet-Eingang (getrennt: Tailnet-Block, gemeinsam: Verteiler) lauscht nur an diesem Unix-Socket, nicht mehr an `127.0.0.1:--port`. Kennzeichen `# pdc-tailnet: socket`.
- **FR-002**: Am Tailnet-Socket gilt als Host `X-Forwarded-Host`, falls gesetzt, sonst `Host`. Anfragen mit Funnel-Kennung am Tailnet-Block (getrennt) → 404; im gemeinsamen Eingang entscheidet wie bisher die Funnel-Kennung (→ öffentlich).
- **FR-003**: Öffentliche Zonen leeren alle Tailscale-Kopfzeilen einschließlich `Tailscale-App-Capabilities`.
- **FR-004**: `frontdoor.py --server-socket <pfad>`: Der Tailnet-Block spricht pocket-server über diesen Unix-Socket (upstream); der öffentliche Block bleibt an TCP `--server-public-port`.
- **FR-005**: pocket-server mit `PDC_FRONTDOOR_SOCKET`: lauscht zusätzlich dort (0666), nimmt nur Verbindungen der Identität `PDC_FRONTDOOR_PEER` (Standard `dienst:pocket-frontdoor`, SO_PEERCRED und cgroup) an und markiert sie. Tailnet ist dann nur, was markiert ankommt; dieselben Kopfzeilen über TCP ergeben „unbekannt“ (403). Ohne Variable wie bisher.
- **FR-006**: Broker: `PKB_WEB_PEER` gilt auch ohne H1; mit H1 nie leer. Kartenverteiler und Queue nutzen ihr vorhandenes `PKK_WEB_PEER` bzw. `PQE_WEB_PEER`.
- **FR-007**: Schalter `POCKET_CONCIERGE_TAILNET_SOCKET=0|1` (Standard 0). `setup-host.sh` schreibt `/etc/pocket-concierge/tailnet-tuer.env` (bei 1: `PDC_FRONTDOOR_SOCKET`, `PDC_FRONTDOOR_PEER`, `PKB_WEB_PEER`, `PKK_WEB_PEER`, `PQE_WEB_PEER`; bei 0 nur Kommentar), die vier Units lesen sie mit `EnvironmentFile=-`; bei Änderung startet es Broker, Kartenverteiler und Queue neu. pocket-server startet bei jedem Update ohnehin neu.
- **FR-008**: `pocket-site` übernimmt den Schalter nie, sondern den Zustand der aktiven Konfiguration (wie beim gemeinsamen Eingang).
- **FR-009**: `tailscale serve` zeigt bei laufender Frontdoor mit Kennzeichen auf `unix:<socket>`, im gemeinsamen Eingang auch Funnel. Alle Funnel-Prüfungen verstehen Ziele `unix:…`; ein Funnel auf den Tailnet-Socket ohne gemeinsamen Eingang gilt als gefährlich.
- **FR-010**: `pocket-status` zeigt den Zustand der Tailnet-Tür (Schalter, aktive Konfiguration, Ziel von `tailscale serve`, Hinweis „ohne H1 nur Teilschutz“).
- **FR-011**: `pocket-hardening check` verlangt Schalter 1 und nur Unix-Ziele (Ausnahme: Funnel auf den öffentlichen Eingang).
- **FR-012** (aus der parallelen Sicherheitsprüfung): `server/web/` gehört nicht mehr zur H1-Positivliste von `pocket-update`. Die Web-Oberfläche läuft auf derselben Herkunft wie `/broker/`; eine Änderung dort braucht dieselbe Freigabe wie Code (Nachtrag in Spec 016).

## Annahmen und Grenzen

1. **Ohne H1 ist das nur Teilschutz.** Solange die Rollen allgemeines sudo haben, kann eine Rolle als root alles umgehen (Socket öffnen, Konfiguration ändern, Tresor im Speicher lesen). Ohne H1 läuft die Frontdoor außerdem unter der Agenten-Kennung: Den Laufzeitordner mit dem Tailnet-Socket kann jede Rolle dann öffnen. Der Schalter lässt sich trotzdem vorher einschalten, um den neuen Weg im Alltag zu prüfen, bevor H1 kommt.
2. **Auch mit H1 bleibt eine Grenze**, weil pocket-server, Kartenverteiler, Queue und alle Rollen unter derselben Kennung laufen (Risiko 8 in arc42 Kapitel 11): Eine Rolle kann deren Dateien lesen, Sitzungen von pocket-server fälschen und deren Laufzeitordner verändern (etwa den Socket für die Frontdoor ersetzen und Anfragen der Web-Oberfläche mitlesen). Der Broker ist davon nicht betroffen: Er hat eine eigene Kennung, und sein Web-Socket nimmt nur Verbindungen aus der cgroup der Frontdoor an, in die kein Prozess ohne root wechseln kann. Abhilfe wären eigene Kennungen für diese Dienste (Kapitel 13).
3. **Socket-Rechte 0666 mit Wächter statt Gruppenrecht.** Die Web-Sockets bleiben 0666; wer verbinden darf, entscheidet der Dienst anhand der Identität des Prozesses (research.md, Abschnitt 2). Ein Gruppenrecht für die Frontdoor wäre unter gemeinsamer Kennung wirkungslos.
4. **Die Identität `dienst:pocket-frontdoor`** ergibt sich aus der cgroup der Unit `pocket-frontdoor.service`, mit und ohne H1. Prozesse ohne root können nicht in die cgroup eines Systemdienstes wechseln.
5. **tailscaled läuft als root** ohne Einschränkung der Rechte (Unit des Pakets) und erreicht den Laufzeitordner der Frontdoor (0700) deshalb immer.
6. **Version:** geprüft mit tailscale 1.104 (Hilfe und Quelltext). Ändert eine spätere Version die Kopfzeilen bei Unix-Zielen, zeigt das die Prüfliste der Anleitung sofort (Host, Identität).
7. Keine neuen Abhängigkeiten. `server/peer.py` ist eine Kopie aus Kartenverteiler und Queue (Zusammenführen ist ein eigener Schritt aus dem Architektur-Review).

## Success Criteria

- **SC-001**: Mit Schalter 1 bringt keine Anfrage eines lokalen Prozesses über TCP Tailnet-Rechte bei pocket-server, Broker, Kartenverteiler oder Queue.
- **SC-002**: Nach dem Umschalten bestehen alle Punkte der Prüfliste (Anleitung), auch Funnel.
- **SC-003**: Rückweg mit Schalter 0 und `sudo pocket-update` stellt den alten Zustand her.
- **SC-004**: `pocket-hardening check` meldet die Tailnet-Zone erst als „ok“, wenn sie es ist.
