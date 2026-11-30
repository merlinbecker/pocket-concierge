# Implementation Plan: Weitere GitHub-Konten für die Webseite

**Branch**: `main` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), Grundlagen [Spec 005](../005-rechte-broker/spec.md), [Spec 011](../011-frontdoor/spec.md), [Spec 015](../015-frontdoor-github-login/spec.md)

## Summary

Der Broker bekommt eine Tabelle `web_accounts` und einen Baustein `webaccounts.py` (Liste, Auflösen über die GitHub-API, Hinzufügen, Entfernen, Seiten, Eigentümer, Übernahme von `PDC_GITHUB_ALLOWED_ID`). Jede Änderung geht nur im Tailnet (Korrektur 2026-11-30: kein Step-up), steht im Protokoll und erzeugt über den vorhandenen Spool die Credential-Datei `github-accounts` für pocket-server. pocket-server liest sie über `ghauth.AccountsFile` bei Änderung neu und verknüpft sie mit der Konfiguration aus `github-oauth`. Sitzungen sind wie bisher über `pw_tag = SHA-256("github:<id>")[:16]` an ihr Konto gebunden, jetzt gegen die Menge der erlaubten Konten geprüft. Die Frontdoor setzt je `location` `$pdc_site` und reicht es beim `auth_request` als `X-PDC-Site` durch; `/auth/check` prüft diesen Namen und den aus `X-Original-URI` gegen das Konto der Sitzung, `broker` nur für den Eigentümer.

## Technical Context

**Language/Version**: Python 3.11+ (Broker, Server), JavaScript ohne Build (Broker-Seite), Bash (Host-Prüfung)

**Primary Dependencies**: keine neuen (httpx ist im Broker schon da)

**Storage**: Broker-SQLite (`web_accounts`), Credential-Datei `/etc/pocket-concierge/credentials/pocket-server/github-accounts` (JSON, 0600, Dienstnutzer)

**Testing**: pytest `broker/tests/test_webaccounts.py`, `server/tests/test_web_accounts.py`, Generator-Tests, `host/tests/frontdoor_integration.sh` (echtes nginx, GitHub-Sitzungen direkt in SQLite), `host/tests/test-web-login.sh`

**Constraints**: ohne Kontenliste byte-gleiches Verhalten zu Spec 015; keine echten Logins/IDs im Repo

## Constitution Check

| Prinzip | Bewertung |
| --- | --- |
| I. Generisch und öffentlich | Tests mit Platzhaltern (`beispiel-konto`, IDs 4242/5151). ✅ |
| II. Dünner Client | nicht berührt. ✅ |
| III. Robust | Kaputte Liste: fail closed nur für GitHub; Passwort und Notzugang bleiben. ✅ |
| IV. Host idempotent | Nur Generator und Prüfung in `weblogin.sh`; kein neuer Dienst. ✅ |
| V. Testbar | GitHub-API per `httpx.MockTransport`, nginx im Integrationstest. ✅ |
| VI. Sicher | nur Tailnet, Audit, `/broker/` nur Eigentümer, fail closed. ✅ |
| VII. arc42 | Kapitel 5, 6, 8, 9, 11, 12 im selben Zug. ✅ |

## Entscheidungen

1. **Eigene Credential-Datei statt Feld im Dienst-Zugang.** Die Kontenliste ist kein Geheimnis, ändert sich öfter und braucht keinen entsperrten Tresor. Sie liegt in der Broker-SQLite und geht über denselben Spool wie `github-oauth` (gleiche Rechte, gleicher Ordner). Alternative „Feld `PDC_GITHUB_ALLOWED_IDS` im Dienst-Zugang“: verworfen, weil jede Änderung OpenBao bräuchte und Seiten pro Konto nicht in `KEY=wert` passen.
2. **Bindung der Sitzung je Konto** mit demselben Tag wie Spec 015 (`github:<id>`): bestehende Sitzungen bleiben gültig, Entfernen macht genau die Sitzungen dieses Kontos ungültig. Beim Neu-Einlesen löscht pocket-server GitHub-Sitzungen ohne erlaubtes Konto.
3. **Seitenname aus der Frontdoor** (`X-PDC-Site` aus `set $pdc_site`) plus Name aus `X-Original-URI` (dekodiert, `posixpath.normpath`). Beide müssen erlaubt sein; eine gefälschte Kopfzeile kann so nur verbieten, nie erlauben.
4. **Eigentümer**: genau ein Konto, immer alle Seiten, nicht entfernbar, übertragbar. Damit ist das letzte Konto automatisch geschützt.
5. **Übernahme**: Der Broker liest beim Anzeigen einer leeren Liste das Feld `PDC_GITHUB_ALLOWED_ID` aus dem Dienst-Zugang `github-oauth` (nur bei entsperrtem Tresor) und legt es als Eigentümer an. pocket-server fällt ohne Liste auf dieses Feld zurück.
6. **Auflösen**: `GET https://api.github.com/users/<login>` bzw. `/user/<id>`, 10 s, ohne Token, nur `id` und `login` werden gelesen.

## arc42-Abgleich

- 5: Broker-Baustein `webaccounts.py`, Tabelle `web_accounts`; Server `ghauth.AccountsFile`, Seitenprüfung in `/auth/check`.
- 6: Szenario „Webkonto hinzufügen/entfernen“, Seitenprüfung beim `auth_request`.
- 8: Zugang und Sitzungen: Konten, Seitenrechte, Eigentümer.
- 9: ADR 43 (Kontenliste als eigene Credential-Datei, Bindung je Konto, Seitenname aus der Frontdoor).
- 11: Risiken (Ratenlimit der GitHub-API, Liste löschen fällt auf Einzel-ID zurück, alte Frontdoor-Konfiguration).
- 12: Meilenstein.

## Project Structure

```text
broker/pocket_broker/webaccounts.py   Liste, Auflösen, Änderungen, Übernahme, Auslieferung
broker/pocket_broker/store.py         Tabelle web_accounts
broker/pocket_broker/config.py        PKB_SITES_FILE
broker/pocket_broker/core.py          Broker.web_accounts
broker/pocket_broker/web.py           /api/web-accounts/*, Zustand
broker/pocket_broker/static/*         Abschnitt „Webseite: GitHub-Konten“
broker/tests/test_webaccounts.py
server/ghauth.py                      Account, AccountsFile, Verknüpfung in FileCredentialSource
server/webauth.py                     github_tags statt github_tag, Bindung je Konto
server/main.py                        Rückruf, /auth/check mit Seiten, Middleware, Startseite
server/tests/test_web_accounts.py
host/lib/frontdoor.py                 $pdc_site je location, X-PDC-Site
host/lib/weblogin.sh                  Prüfung: ALLOWED_ID oder Kontenliste
host/tests/*                          Generator, Integration, test-web-login
docs/…                                Anleitungen, arc42, Devlog, Backlog
```
