# Implementation Plan: Rechte-Broker öffentlich für den Eigentümer, Zonen der Seiten

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), Grundlagen [Spec 005](../005-rechte-broker/spec.md), [Spec 011](../011-frontdoor/spec.md), [Spec 015](../015-frontdoor-github-login/spec.md), [Spec 017](../017-web-konten/spec.md); der in `1d19866` entfernte Step-up (über pocket-server) dient als Vorlage für UI und Ablauf, nicht für die Prüfung.

## Summary

Die Frontdoor kennt eine dritte Zone `owner-only` und erzeugt für sie und für den Broker öffentliche `location`s mit `X-PDC-Site-Zone owner-only` an `/auth/check`. pocket-server lässt `owner-only` nur dem Eigentümer und zeigt auf der Startseite alle Seiten, Tailnet-only grau. Der Broker bekommt einen eigenen GitHub-Step-up (`stepup.py`): eigener OAuth-Ablauf mit PKCE, Rückruf unter `/auth/github/callback/broker`, Prüfung gegen die eigene Kontenliste. Die OAuth-Werte bekommt er als eigenes Credential über den Spool. Öffentlich verlangt das Tor in `web.py` für jede Änderung einen Step-up, im Tailnet nicht.

## Technical Context

**Language/Version**: Python 3.11+ (Broker, Server, Generator), JavaScript ohne Build, Bash

**Primary Dependencies**: keine neuen (httpx im Broker vorhanden)

**Storage**: Step-up und Abläufe nur im Speicher des Brokers; Credential `/etc/credstore.encrypted/pocket-broker.github-oauth`

**Testing**: pytest (`broker/tests/test_stepup.py`, `server/tests/test_zones.py`, `host/tests/test_frontdoor_generator.py`), `host/tests/frontdoor_integration.sh`, `host/tests/test-broker.sh`, shellcheck

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch | Platzhalter (`beispiel-eigner`, IDs 4242/5151, `knoten.example.invalid`). ✅ |
| II. Dünner Client | nicht berührt. ✅ |
| III. Robust | ohne Zugangsdaten nur Ansehen; alte Frontdoor-Konfiguration: `broker` bleibt fest owner-only. ✅ |
| IV. Host idempotent | Spool und Unit um ein Credential ergänzt, Generator-Schalter mit Standard. ✅ |
| V. Testbar | GitHub per `httpx.MockTransport`, nginx im Integrationstest. ✅ |
| VI. Sicher | Step-up im Broker selbst, PKCE, einmaliger state, 2FA, 5 min, Audit. ✅ |
| VII. arc42 | 5, 6, 7, 8, 9 (ADR 52), 11, 12, 13. ✅ |

## Entscheidungen

1. **Zone als Attribut, Tailnet-only grau** (ADR 52). Alternativen: (a) jede Nicht-Geräte-Seite öffentlich – verworfen, Upstream-Seiten können ungeschützte interne APIs sein; (b) Tailnet-only öffentlich ganz verstecken (bisher) – verworfen, der Nutzer will die Übersicht; (c) verlinken und erst beim Klick 404 – verworfen, irreführend.
2. **`owner-only` als Zone statt Sonderfall `broker`**: dieselbe Regel für den Broker und andere private Seiten. `X-PDC-Site-Zone` kommt aus der nginx-Konfiguration (nicht fälschbar, Kopfzeile wird in der Unteranfrage überschrieben). `broker` bleibt zusätzlich im Code owner-only (Verteidigung in der Tiefe, alte Konfiguration).
3. **Broker tauscht den Code selbst** statt H1-Vorbedingung: Aufwand gering (Code aus `ghauth.py` übertragbar), und die Prüfung hängt nicht an pocket-server. Alternativen: Bestätigung über pocket-server wie vor `1d19866` – verworfen (mit H1 fälschbar); Passkeys – vom Nutzer abgewählt.
4. **Rückruf** (Nachtrag 2026-11-30): dieselbe Callback-URL wie der Login, `/auth/github/callback`, `state` mit Präfix `brk.`. nginx: im öffentlichen Block `location = /auth/github/callback` mit `if ($arg_state ~ "^brk\.") { rewrite ^ /_pdc_broker_stepup last; }` (die sichere Form von `if`), sonst `proxy_pass` an pocket-server; `location = /_pdc_broker_stepup` ist `internal`, nur GET, `proxy_pass` auf `/broker/api/stepup/callback` am Broker-Socket, ohne `auth_request`. Vorher Unterpfad `/auth/github/callback/broker`: verworfen, weil GitHub Unterpfade nur mit *wildcard matching* der App annimmt.
5. **Ablauf-Cookie SameSite=Lax**: Die Broker-Sitzung (`__Host-pkb`, Strict) kommt beim Rücksprung von GitHub nicht mit. Das Ablauf-Cookie verweist serverseitig auf die Sitzung; der Rückruf antwortet mit einer kleinen Seite, die per `meta refresh` gleich-sitig zu `/broker/` zurückführt.
6. **Credential für den Broker**: beim Ausliefern von `pocket-server/github-oauth` zusätzlich `pocket-broker--github-oauth` in den Spool (nur Client-ID, Secret, erlaubte ID, Origin); `pocket-broker spool` verschlüsselt wie den AppRole-Zugang; Unit `ImportCredential=pocket-broker.github-oauth`. Im Speicher gilt die Kopie sofort; nach Neustart aus dem Credential; sonst bei entsperrtem Tresor aus OpenBao.
7. **Origin**: `PDC_WEB_ORIGIN` aus der Kopie, sonst aus `/etc/pocket-concierge/web-origin.env` (Unit liest die Datei zusätzlich).
8. **Alle öffentlichen Änderungen mit Step-up** (siehe Spec, Annahmen).
9. **Abschaltbar**: `POCKET_FRONTDOOR_BROKER_PUBLIC=0` → Generator `--broker-public 0` → wie bisher öffentlich 404.

## arc42-Abgleich

- 5: Broker `stepup.py`; Frontdoor-Zonen; Startseite.
- 6: Sequenz „öffentlicher Step-up“.
- 7: Credential `pocket-broker.github-oauth`, Unit.
- 8: Zugang und Rechte: Zonen-Tabelle mit `owner-only`, Broker öffentlich.
- 9: ADR 52.
- 11: Risiken R-Broker-öffentlich, technische Schuld „Frische ohne Passwortabfrage“.
- 12, 13: Meilenstein, offene Frage (Prompt zur erneuten Anmeldung bei GitHub).

## Project Structure

```text
host/lib/frontdoor.py            Zone owner-only, $pdc_site_zone, Broker öffentlich, Rückruf-location, --broker-public
host/lib/frontdoor.sh            POCKET_FRONTDOOR_BROKER_PUBLIC
host/bin/pocket-site             --zone public|owner-only|tailnet-only
host/bin/pocket-broker           Spool: pocket-broker--github-oauth
host/systemd/pocket-broker.service  ImportCredential, web-origin.env
server/main.py                   may_open mit owner-only, /auth/check X-PDC-Site-Zone, Startseite
server/web/style.css             graue Einträge
broker/pocket_broker/stepup.py   OAuth-Ablauf, Prüfung, Zugangsdaten
broker/pocket_broker/config.py   web_origin, stepup_seconds
broker/pocket_broker/core.py     Kopie beim Ausliefern, status.access
broker/pocket_broker/web.py      Tor öffentlich, Step-up-Endpunkte, Rückruf
broker/pocket_broker/static/*    Knopf „Mit GitHub bestätigen“
Tests, Doku, arc42, Devlog, Backlog
```

## Nachtrag 2026-11-30: Seite und Callback

- `web.py`: 403 `stepup` mit Objekt `stepup` (bereit, Grund, Start-Pfad, Sekunden); `draft.js` als zweite statische Datei.
- `static/draft.js` (neu, ohne Bibliotheken, auch in node testbar): Formularentwurf ohne geheime Felder in `sessionStorage`.
- `static/app.js`: Prüfung vor dem Absenden (`guard`), Hinweis mit Knopf oben (mitlaufend) und je Formular, Fehler am Formular, Wiederherstellen nach der Rückkehr, Meldung auch bei 401/403 ohne JSON.
- `stepup.py`: `CALLBACK_PATH = /auth/github/callback`, `state = brk.<Zufall>`.
- `host/lib/frontdoor.py`: Weiche nach `state` im öffentlichen Block, alter Unterpfad 404.
- Tests: `broker/tests/test_stepup.py` (403-Format, `redirect_uri`, `state`), `broker/tests/js/draft.test.js` (node, in der CI), Generator- und nginx-Integrationstest.

