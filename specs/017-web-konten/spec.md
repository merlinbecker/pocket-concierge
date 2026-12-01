# Feature Specification: Weitere GitHub-Konten für die Webseite

> **Status:** umgesetzt · Stand 2026-12-01  
> Weitere GitHub-Konten gelten. Der Step-up beim Ändern im Broker entfällt ([Spec 034](../034-broker-ohne-stepup/spec.md)).

**Feature Branch**: `main`

**Created**: 2026-11-30

**Status**: Gebaut (2026-11-30). Nachtrag: Seit [Spec 018](../018-broker-oeffentlich/spec.md) ist `/broker/` auch von außen erreichbar, weiter nur für den Eigentümer (Ändern mit GitHub-Step-up des Brokers). Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md), Datenmodell: [data-model.md](data-model.md), Schnittstellen: [contracts/](contracts/).

**Input**: Wunsch des Nutzers vom 2026-11-30: „In der Broker-UI soll einstellbar sein, welche GitHub-Konten Zugang zur Webseite haben. Allowlist mit numerischen Konto-IDs; den Login zeigt die UI nur an und kann ihn beim Hinzufügen über `https://api.github.com/users/<login>` auflösen, entscheidend ist die ID. Hinzufügen und Entfernen nur mit Passkey-Step-up und mit Audit. (Später korrigiert: im Tailnet ohne Step-up, siehe Annahmen.) Änderungen wirken ohne Neustart. Beim Entfernen enden die Sitzungen dieses Kontos. Optional pro Konto die erlaubten Seiten (`/concierge/`, `/palast/` …): alle oder eine Auswahl; die Frontdoor bzw. der `auth_request`-Check prüft die Seite gegen die Sitzung. Das bisherige `PDC_GITHUB_ALLOWED_ID` wird abwärtskompatibel übernommen. Mindestens ein Konto muss bleiben. `/broker/` bleibt nur für den Eigentümer. Die 2FA-Pflicht gilt für alle Konten.“

Baut auf: Spec 005 (Rechte-Broker, Audit mit Hash-Kette, Auslieferung von Credential-Dateien), Spec 011 (Frontdoor, `auth_request`), Spec 015 (GitHub-Login, `ghauth.py`, `CredentialSource`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Ein weiteres Konto zulassen (Priority: P1)

Der Eigentümer öffnet `/broker/` im Tailnet, trägt im Abschnitt „Webseite: GitHub-Konten“ einen GitHub-Login ein, lässt ihn zur numerischen ID auflösen, wählt „alle Seiten“ oder einzelne Seiten und fügt hinzu. Ohne Neustart kann sich die Person mit diesem GitHub-Konto an der Webseite anmelden.

**Independent Test**: Broker-Test: Hinzufügen im Tailnet legt an, im Protokoll steht `webkonto-hinzugefügt`, die Kontenliste liegt im Spool für pocket-server. Server-Test: Kontenliste schreiben, Anmeldung mit der neuen ID gelingt ohne Neustart.

**Acceptance Scenarios**:

1. **Given** die Kontenliste enthält nur den Eigentümer, **When** der Eigentümer ein Konto per Login auflöst und hinzufügt, **Then** steht es mit ID und Login in der Liste, das Protokoll enthält den Eintrag, und pocket-server lässt das Konto beim nächsten Rückruf zu.
2. **Given** eine Anfrage außerhalb des Tailnets, **When** ein Konto hinzugefügt werden soll, **Then** gibt es `/broker/` nicht (404).
3. **Given** ein neues Konto ohne Zwei-Faktor-Anmeldung bei GitHub, **When** es sich anmeldet, **Then** wird es wie bisher abgelehnt (2FA-Pflicht gilt für alle Konten).

### User Story 2 – Konto entfernen, Sitzungen enden (Priority: P1)

Der Eigentümer entfernt ein Konto. Laufende Sitzungen dieses Kontos enden sofort, ohne Neustart von pocket-server; andere Sitzungen bleiben.

**Acceptance Scenarios**:

1. **Given** Konto B hat eine Sitzung, **When** der Eigentümer B entfernt, **Then** bekommt B bei der nächsten Anfrage 401, die Sitzung des Eigentümers bleibt gültig.
2. **Given** nur noch ein Konto (der Eigentümer), **When** er es entfernen will, **Then** lehnt der Broker ab („mindestens ein Konto, sonst Aussperren“).
3. **Given** das Eigentümer-Konto, **When** es entfernt werden soll, **Then** lehnt der Broker ab; erst ein anderes Konto zum Eigentümer machen.

### User Story 3 – Seiten je Konto (Priority: P2)

Für ein weiteres Konto wählt der Eigentümer statt „alle Seiten“ eine Auswahl, z. B. nur `palast`. Die Frontdoor lässt dieses Konto nur dort hinein; `/concierge/` und andere Seiten antworten mit 403, die Startseite zeigt nur erlaubte Seiten.

**Acceptance Scenarios**:

1. **Given** Konto B mit Seiten `[palast]`, **When** B `/palast/` öffnet, **Then** 200; **When** B `/concierge/` oder `/testseite/` öffnet, **Then** 403.
2. **Given** der Eigentümer ändert die Seiten von B, **Then** gilt die neue Auswahl ab der nächsten Anfrage von B.
3. **Given** eine Anfrage mit kodiertem oder verschleiertem Pfad (`/%62roker/`, `//broker/`, `/x/../broker/`), **Then** prüft der Check denselben Seitennamen, den nginx zum Zuordnen benutzt.

### User Story 4 – `/broker/` nur für den Eigentümer (Priority: P1)

Weitere Konten bekommen nie Zugriff auf `/broker/`, auch nicht mit „alle Seiten“. Zugang haben Sitzungen des Eigentümer-Kontos, Notzugangs-Sitzungen (lokal) und das Tailnet (Tailscale-Identität aus der Allowlist; dort gelten keine Konten). Öffentlich gibt es `/broker/` ohnehin nicht; die Prüfung ist zusätzliche Verteidigung.

**Acceptance Scenarios**:

1. **Given** Konto B mit „alle Seiten“ und eine gültige Sitzung im Tailnet, **When** B `/broker/` öffnet, **Then** 403 von der Frontdoor.
2. **Given** die Sitzung des Eigentümer-Kontos, **When** er `/broker/` öffnet, **Then** wie bisher (Tailscale-Login und Broker-Sitzung entscheiden weiter).

### User Story 5 – Übernahme ohne Bruch (Priority: P1)

Eine Instanz mit Spec 015 hat genau `PDC_GITHUB_ALLOWED_ID` im Dienst-Zugang `github-oauth`. Nach dem Update gilt dieses Konto weiter, ohne dass der Nutzer etwas tut; bestehende Sitzungen bleiben gültig. Öffnet der Eigentümer den neuen Abschnitt im Broker (Tresor entsperrt), übernimmt der Broker die ID als Eigentümer in die Kontenliste.

**Acceptance Scenarios**:

1. **Given** keine Kontenliste, aber `PDC_GITHUB_ALLOWED_ID`, **Then** verhält sich pocket-server genau wie in Spec 015 (eine ID, alle Seiten, Eigentümer).
2. **Given** eine bestehende GitHub-Sitzung aus Spec 015, **When** die Kontenliste mit derselben ID als Eigentümer erscheint, **Then** bleibt die Sitzung gültig.
3. **Given** der Broker sieht eine leere Kontenliste und den Dienst-Zugang `github-oauth` mit `PDC_GITHUB_ALLOWED_ID`, **Then** legt er diese ID als Eigentümer an (Protokoll `webkonto-übernommen`) und liefert die Liste aus.

### Edge Cases

- Kontenliste vorhanden, aber kaputt oder für andere lesbar: GitHub-Anmeldung aus (fail closed), Passwort und Notzugang wie bisher; `pocket-web-login check` nennt den Grund.
- Kontenliste fehlt und `PDC_GITHUB_ALLOWED_ID` fehlt: GitHub-Anmeldung aus.
- Kontenliste vorhanden: `PDC_GITHUB_ALLOWED_ID` wird nicht mehr ausgewertet (die UI weist darauf hin).
- Login lässt sich nicht auflösen (unbekannt, GitHub nicht erreichbar, Ratenlimit): Fehlermeldung; Hinzufügen per ID bleibt möglich.
- Dasselbe Konto zweimal: abgelehnt (Konflikt). Höchstens 50 Konten.
- Seitenname `broker` in der Auswahl: abgelehnt.
- `pocket-server` ist kein Auslieferungsziel (`PKB_DELIVER_TARGETS`): Änderungen werden abgelehnt, bevor sich etwas ändert.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Der Broker führt eine Liste der GitHub-Konten mit Zugang zur Webseite: numerische Konto-ID (entscheidend), Login (nur Anzeige), Eigentümer-Markierung, erlaubte Seiten („alle“ oder Auswahl von Seitennamen).
- **FR-002**: Hinzufügen, Entfernen, Seiten ändern und Eigentümer wechseln auf `/broker/` im Tailnet (Tailscale-Identität reicht, Korrektur vom 2026-11-30; `/broker/` gibt es öffentlich nicht, also keine öffentliche Änderung); jede Änderung erscheint im verketteten Protokoll des Brokers (Akteur `tailnet:<login>`) und als Hinweis an den Concierge (ohne Geheimnis).
- **FR-003**: Die Seite kann einen Login (oder eine ID) über die öffentliche GitHub-API auflösen (`GET /users/<login>` bzw. `/user/<id>`, ohne Token). Gespeichert und geprüft wird nur die ID.
- **FR-004**: Der Broker liefert die Liste als eigene Credential-Datei `github-accounts` an pocket-server aus (Spool, 0600, Dienstnutzer). Sie enthält keine Geheimnisse.
- **FR-005**: pocket-server liest die Liste bei Änderung neu (ohne Neustart). Eine kaputte oder zu offene Liste schaltet die GitHub-Anmeldung ab (fail closed).
- **FR-006**: Eine GitHub-Sitzung ist an ihr Konto gebunden. Fehlt das Konto in der aktuellen Liste, ist die Sitzung ungültig und wird gelöscht.
- **FR-007**: Die Frontdoor übergibt beim `auth_request` den Seitennamen der getroffenen `location` (`X-PDC-Site`); `/auth/check` prüft ihn und zusätzlich den aus `X-Original-URI` abgeleiteten Namen (dekodiert, normalisiert) gegen die Sitzung. Nicht erlaubt: 403.
- **FR-008**: pocket-server prüft `/concierge/` und seine API zusätzlich selbst; die Startseite zeigt nur erlaubte Seiten.
- **FR-009**: `/broker/` ist nur für den Eigentümer: Sitzungen des Eigentümer-Kontos, Notzugangs-Sitzungen und das Tailnet. Kein anderes Konto bekommt `/broker/`, auch nicht mit „alle Seiten“; `broker` lässt sich nicht als Seite auswählen. Die Tailscale-Allowlist des Brokers (`PKB_ALLOWED_LOGINS`) gilt unverändert zusätzlich.
- **FR-010**: Genau ein Konto ist Eigentümer, immer mit allen Seiten. Das erste Konto wird Eigentümer. Der Eigentümer lässt sich nicht entfernen; die Eigentümerschaft lässt sich auf ein anderes Konto übertragen.
- **FR-011**: Mindestens ein Konto bleibt: Das letzte Konto lässt sich nicht entfernen.
- **FR-012**: Abwärtskompatibel: Ohne Kontenliste gilt `PDC_GITHUB_ALLOWED_ID` als einziges Konto (Eigentümer, alle Seiten). Sitzungen aus Spec 015 bleiben gültig (gleiche Bindung je Konto). Der Broker übernimmt die ID beim ersten Anzeigen der Liste als Eigentümer.
- **FR-013**: Die 2FA-Pflicht (`PDC_GITHUB_REQUIRE_2FA`, Standard 1) gilt für alle Konten.
- **FR-014**: Öffentliches Repo: Tests und Doku nur mit Platzhaltern für Logins und IDs.

### Key Entities

- **Webkonto** (Broker, SQLite `web_accounts`): `id` (GitHub-Konto-ID), `login`, `owner`, `sites` (`*` oder JSON-Liste), `created`, `updated`.
- **Kontenliste** (Credential-Datei `github-accounts`, JSON): siehe [contracts/github-accounts.md](contracts/github-accounts.md).
- **GitHub-Sitzung** (pocket-server, `web_sessions`): Bindung `pw_tag = SHA-256("github:<id>")[:16]` wie in Spec 015, jetzt je Konto.

## Success Criteria *(mandatory)*

- **SC-001**: Ein Konto hinzufügen dauert unter einer Minute (Login eingeben, auflösen, hinzufügen) und wirkt ohne Neustart.
- **SC-002**: Nach dem Entfernen bekommt das Konto bei der nächsten Anfrage 401.
- **SC-003**: Kein Test findet einen Weg, mit einem Nicht-Eigentümer-Konto `/broker/` zu erreichen.
- **SC-004**: Bestehende Instanzen merken vom Update nichts (gleiche ID, gleiche Sitzungen).

## Annahmen

- **Letztes Konto immer geschützt**: Der Broker kennt den Anmeldemodus von pocket-server nicht (`server.env` ist nur für root lesbar). Darum gilt der Schutz „letztes Konto bleibt“ unabhängig vom Modus, also auch in `password` und `both`. Wer GitHub ganz abschalten will, schaltet den Modus um (`pocket-web-login`) oder löscht den Dienst-Zugang.
- **Eigentümer = ein Konto**: „die erste bzw. als Eigentümer markierte ID“ wird als genau ein Eigentümer-Konto umgesetzt. Mehrere Eigentümer sind nicht vorgesehen.
- **Kontenliste gewinnt**: Sobald die Liste ausgeliefert ist, wertet pocket-server `PDC_GITHUB_ALLOWED_ID` nicht mehr aus. Das Feld bleibt im Dienst-Zugang stehen und stört nicht. Wird die Liste gelöscht, gilt wieder nur diese ID.
- **Seitennamen**: Seiten sind die Namen unter der Frontdoor (`concierge` und die Namen aus `pocket-site`). Unbekannte, gültige Namen werden angenommen (eine Seite kann später entstehen). Die Startseite `/`, `/login` und `/auth/*` gelten für jede Sitzung.
- **Auflösen des Logins**: Der Broker fragt die öffentliche GitHub-API ohne Token (Ratenlimit 60 je Stunde und Adresse). Dafür braucht der Dienst `pocket-broker` ausgehendes HTTPS, das er schon für HTTP-Zugänge hat.
- **nginx**: `auth_request`-Unteranfragen sehen die Variablen der Hauptanfrage; `X-PDC-Site` kommt deshalb aus `set $pdc_site …` je `location`. Ohne neu erzeugte Frontdoor-Konfiguration (vor `pocket-update`) prüft `/auth/check` nur den Namen aus `X-Original-URI`.
- **Tailnet und Notzugang**: Im Tailnet gilt die Tailscale-Identität (alle Seiten, auch `/broker/`), Konten spielen dort keine Rolle. Der Notzugang (lokal) gehört dem Eigentümer. Ein Web-Passwort gibt es nicht mehr.
- **Änderungen nur im Tailnet**: Weil `/broker/` öffentlich nicht erreichbar ist, gibt es keinen öffentlichen Weg, Konten zu ändern; ein frischer GitHub-Step-up dafür ist deshalb nicht gebaut.

## Betroffene arc42-Kapitel

5 (Bausteine: Broker-Webkonten, `ghauth.AccountsFile`), 6 (Laufzeit: Konto hinzufügen/entfernen, Seitenprüfung), 8 (Querschnitt: Zugang, Seitenrechte), 9 (ADR: Kontenliste als eigene Credential-Datei, Seitenname aus der Frontdoor), 11 (Risiken), 12/13 nach Bedarf.
