# Feature Specification: Rückruf fremder Anmeldedienste trotz Strict-Cookie

**Feature Branch**: `060-rueckruf-seitenfremd`
**Created**: 2026-12-13
**Status**: gebaut (Einspielen mit `pocket-update` und neuer Versuch „Plaud verbinden“ stehen aus)
**Input**: Fehler aus Spec 059 beim ersten echten Verbinden. Der Dienst leitet nach der Zustimmung zurück auf `GET /broker/oauth/rueckruf?code=…&state=…`, die Frontdoor schickt mit 302 auf `/login`, nach der GitHub-Anmeldung landet der Nutzer auf `/broker/`, und es passiert nichts.

## Befund

1. Das Sitzungs-Cookie der Frontdoor ist `SameSite=Strict`. Der Rücksprung von der Seite des Dienstes ist eine seitenfremde Navigation, also schickt der Browser das Cookie nicht mit. `/auth/check` meldet 401, und `@pdc_login` leitet zur Anmeldung.
2. `@pdc_login` baute `next` aus `$request_uri` ohne Kodierung: `/login?next=/broker/oauth/rueckruf?code=X&state=Y`. Die Anmeldeseite liest `next` nur bis zum ersten `&`, also ging `state` verloren. `safe_next` ließ höchstens 512 Zeichen zu, ein langer `code` fiel damit ganz auf `/` zurück.

## User Scenarios & Testing

### User Story 1 – Rückruf mit Sitzung (P1)

Der Nutzer ist angemeldet, klickt im Broker auf „Verbinden“ und stimmt beim Dienst zu. Der Dienst leitet zurück, und der Broker sichert den Zugang.

**Acceptance**: Seitenfremde Navigation (`Sec-Fetch-Site: cross-site`) ohne Cookie auf `/broker/oauth/rueckruf` → 200, eine Zwischenseite auf derselben Herkunft mit Weiterleitung zur selben Adresse samt Query (wie `continue_page` nach dem GitHub-Login). Der zweite Aufruf ist gleicher Herkunft, das Strict-Cookie kommt mit.

### User Story 2 – Rückruf ohne Sitzung (P2)

Die Sitzung ist abgelaufen. Nach der Zwischenseite fehlt das Cookie weiter, also geht es zur Anmeldung. Danach landet der Nutzer wieder auf dem Rückruf, mit `code` und `state`.

**Acceptance**: `/login?next=` trägt die ganze Adresse kodiert. Nach dem GitHub-Login zeigt `continue_page` die volle Adresse.

### Edge Cases

- Andere Pfade, seitenfremd → wie bisher zur Anmeldung. Strict bleibt dort wirksam, es gibt keinen allgemeinen Zwischenschritt.
- Keine Navigation (API, POST) → 401 „Anmeldung noetig“ wie bisher.
- Fremde oder kaputte Adressen (`//host`, Backslash, Leerraum) → `safe_next` → `/`, ohne `next`.
- HTML in der Adresse → escaped.
- Öffentlicher Eingang ohne GitHub-Zugangsdaten → `/auth/weiter` offen wie `/login`.

## Requirements

- **FR-001**: `@pdc_login` der Frontdoor reicht an pocket-server `/auth/weiter` weiter, mit `X-Original-URI $request_uri` und ohne Körper.
- **FR-002**: `/auth/weiter` gibt die Zwischenseite nur bei Navigation, `Sec-Fetch-Site: cross-site` und einem Pfad aus `RELAY_PATHS` (heute nur `/broker/oauth/rueckruf`) aus.
- **FR-003**: Sonst gilt: Navigation → 302 `/login?next=<urlkodiert>`, alles andere → 401.
- **FR-004**: `safe_next` erlaubt bis zu 2048 Zeichen.
- **FR-005**: Antworten mit `Cache-Control: no-store`.

## Annahmen

- Browser ohne `Sec-Fetch-Site` (sehr alt) nehmen den Weg aus User Story 2. Sie melden sich erneut an und kommen dann trotzdem an.
- Die Zwischenseite schwächt Strict nur für den Rückrufpfad. Dessen Schutz ist `state` mit PKCE im Broker (Spec 059).
