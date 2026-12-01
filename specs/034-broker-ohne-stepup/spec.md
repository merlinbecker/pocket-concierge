# Feature Specification: Rechte-Broker von außen ohne Step-up

> **Status:** umgesetzt · Stand 2026-12-01  
> Gilt: Der GitHub-Eigentümer darf im Broker von außen alles, wie im Tailnet.

**Feature Branch**: `034-broker-ohne-stepup`

**Created**: 2026-12-01

**Status**: Umgesetzt (2026-12-01)

**Input**: Entscheidung des Nutzers vom 01.12. (über den Concierge): Der zusätzliche GitHub-Step-up des Rechte-Brokers (Spec 018, 5 Minuten, Knopf „Mit GitHub bestätigen“) entfällt. Wer von außen mit GitHub angemeldet ist und die Prüfung „nur Eigentümer“ der Frontdoor besteht, bzw. im Tailnet die Tailscale-Identität hat, darf auf `/broker/` direkt ändern und freigeben. Das ersetzt die frühere Regel „frische GitHub-Bestätigung für Änderungen von außen“.

## Überblick

Seit Spec 018 durfte der Eigentümer den Broker von außen nur ansehen; jede Änderung brauchte einen eigenen OAuth-Ablauf des Brokers (PKCE, Rückruf über `/auth/github/callback` mit `state=brk.…`, 2FA-Prüfung, 5 Minuten gültig). In der Praxis war das ein zweiter GitHub-Durchlauf im selben Browser, bei erlaubter App ohne erneute Passworteingabe. Ab jetzt reicht von außen die GitHub-Sitzung des Eigentümers, die die Frontdoor ohnehin für `/broker/` verlangt (Seitenzone `owner-only`, Login mit 2FA bei pocket-server). Der Step-up-Code, die Weiche in der Frontdoor und die Kopie der OAuth-Werte im Broker fallen weg.

## Clarifications

### Vorgaben (nicht neu zu fragen)

- Frontdoor unverändert: `/broker/` öffentlich nur mit `X-PDC-Site-Zone: owner-only` an `/auth/check`; Gäste bekommen 403. Abschaltbar weiter mit `POCKET_FRONTDOOR_BROKER_PUBLIC=0` (dann nur Tailnet).
- Tailnet unverändert: Tailscale-Login aus `PKB_ALLOWED_LOGINS`, Akteur `tailnet:<login>`.
- CSRF-Token und Broker-Sitzung (`__Host-pkb`) bleiben; die Frontdoor prüft für verändernde Anfragen weiter die Herkunft.
- Step-up-Code, Rückruf-Weiche `brk.` in der Frontdoor, Einstellung `stepup_seconds`, Step-up-Hinweise und -Knöpfe sowie der Formularentwurf in `sessionStorage` entfallen. `/auth/github/callback` gehört wieder allein pocket-server.

### Annahmen dieser Spec

- **Akteur von außen** ohne neue Kopfzeile: Der Broker nimmt den Login des Eigentümers aus seiner eigenen Kontenliste (Spec 017), also `github:<login>` (nur `[a-z0-9-]`, höchstens 39 Zeichen), sonst `github:eigentuemer`. Begründung: Durch `owner-only` kommt nur der Eigentümer; die eigene Liste ist die Quelle, aus der pocket-server die Konten bekommt, und von außen nicht fälschbar. Der vorgeschlagene Weg über eine Kopfzeile `X-PDC-Actor` aus `/auth/check` (per `auth_request_set`) hätte pocket-server, Frontdoor und Broker geändert und eine neue Kopfzeile gebracht, die die Frontdoor leeren muss; er liefert keinen anderen Login. Eingehende Kopfzeilen wie `X-PDC-Actor` oder `Tailscale-User-Login` wertet der Broker in der Zone `public` nicht aus.
- **Mit Härtung H1** (`POCKET_CONCIERGE_HARDENING=1`, Standard aus) bleibt es von außen beim Ansehen: Die GitHub-Sitzung stellt pocket-server aus, dessen Kennung die Rollen teilen. Ohne Step-up wäre eine solche Sitzung mit H1 der einzige und für eine Rolle fälschbare Faktor (ADR 48). Ändern geht dann nur im Tailnet (403 `tailnet_only`). Ohne H1 ändert das nichts, weil Rollen ohnehin sudo haben.
- **Aufräumen auf dem Host**: Die Kopie der OAuth-Werte (`pocket-broker.github-oauth` im Credential-Speicher, enthielt das Client-Secret) entfernt `pocket-update` (`setup_broker`); der Spool nimmt keine neue Kopie mehr an und löscht Reste. `ImportCredential=pocket-broker.github-oauth` und `web-origin.env` fallen aus der Unit des Brokers.
- Der Spool verwirft eine neue Kopie mit Warnung (statt sie abzulegen), damit ein noch laufender alter Broker während des Updates nichts zurücklegt.
- Die frühere 403-Antwort `{"error": "stepup"}` gibt es nicht mehr.

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Unterwegs freigeben ohne zweiten Durchlauf (Priority: P1)

Der Nutzer ist von außen mit GitHub angemeldet (Eigentümer) und gibt auf `/broker/` eine offene Anfrage frei.

**Acceptance Scenarios**:

1. **Given** GitHub-Sitzung des Eigentümers, **When** er auf „Freigeben“ klickt, **Then** gilt die Freigabe sofort, ohne Weiterleitung zu GitHub; im Protokoll steht `github:<login>`.
2. **Given** dieselbe Sitzung, **When** er ein Geheimnis einträgt, **Then** wird es gespeichert; die Seite zeigt keinen Step-up-Hinweis und keinen Bestätigungsknopf.

### User Story 2 – Gäste und Fälschungen bleiben draußen (Priority: P1)

1. **Given** ein Gastkonto mit Seitenrechten für andere Seiten, **When** es `/broker/` ansieht oder ändert, **Then** antwortet die Frontdoor 403.
2. **Given** die Sitzung des Eigentümers, **When** die Anfrage gefälschte Kopfzeilen `X-PDC-Actor`, `X-PDC-Zone: tailnet` oder `Tailscale-User-Login` trägt, **Then** bleibt die Zone `public` und der Akteur der Eigentümer.
3. **Given** eine verändernde Anfrage ohne CSRF-Token oder mit fremder Herkunft, **Then** 403.

### User Story 3 – Tailnet unverändert (Priority: P1)

Im Tailnet gilt weiter die Tailscale-Identität, Akteur `tailnet:<login>`.

### User Story 4 – Mit H1 von außen nur ansehen (Priority: P2)

**Given** H1 ist an, **When** der Eigentümer von außen ändern will, **Then** 403 mit Hinweis „Ändern im Tailnet“; die Seite sagt das in der Statuszeile.

### Edge Cases

- Kontenliste leer (Rückfall `PDC_GITHUB_ALLOWED_ID` bei pocket-server): Akteur `github:eigentuemer`.
- Login des Eigentümers in der Liste mit ungültigen Zeichen: Akteur `github:eigentuemer`.
- Alter Rückruf `/auth/github/callback?state=brk.…`: geht an pocket-server (Login abgelaufen), nicht an den Broker.
- Alte Pfade `/broker/api/stepup/*`, `/broker/static/draft.js`: 404.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Der Broker MUSS in der Zone `public` verändernde Anfragen mit gültiger Broker-Sitzung und CSRF-Token ohne Step-up ausführen (außer mit H1, FR-005).
- **FR-002**: Akteur in der Zone `public` MUSS `github:<login>` des Eigentümers aus der eigenen Kontenliste sein, sonst `github:eigentuemer`; Kopfzeilen der Anfrage DÜRFEN den Akteur NICHT bestimmen.
- **FR-003**: Die Frontdoor DARF `/auth/github/callback` NICHT mehr an den Broker weiterleiten; die Seitenzone `owner-only` für `/broker/` bleibt.
- **FR-004**: Step-up-Endpunkte, -Einstellungen, -UI und die Kopie der OAuth-Werte MÜSSEN entfallen; Reste auf dem Host räumt `pocket-update` bzw. der Spool weg.
- **FR-005**: Mit H1 MUSS der Broker in der Zone `public` verändernde Anfragen mit 403 `tailnet_only` ablehnen (Auflösen eines Logins bleibt erlaubt).

## Success Criteria *(mandatory)*

- **SC-001**: Freigeben von außen in einem Klick, ohne Weiterleitung.
- **SC-002**: Tests: Ändern von außen ohne Step-up mit Akteur aus der Kontenliste; gefälschte Kopfzeilen ohne Wirkung; Gast an der Frontdoor 403; Tailnet unverändert; mit H1 nur ansehen.

## Betroffene arc42-Kapitel

5 (Bausteine Broker und Frontdoor), 6 (Laufzeit: Rückruf, Ändern von außen), 8 (Zugang und Rechte), 9 (ADR 70 ersetzt den Step-up-Teil von ADR 52), 11 (Risiken).
