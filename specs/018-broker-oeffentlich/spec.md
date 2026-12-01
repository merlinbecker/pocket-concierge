# Feature Specification: Rechte-Broker öffentlich für den Eigentümer, Zonen der Seiten auf der Startseite

> **Status:** umgesetzt, teils ersetzt durch Spec 034 · Stand 2026-12-01  
> Broker von außen und Seitenzonen gelten. Der eigene Step-up entfällt: Der Eigentümer darf von außen alles ([Spec 034](../034-broker-ohne-stepup/spec.md)).

**Feature Branch**: `main`

**Created**: 2026-11-30

**Status**: Gebaut (2026-11-30). Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md), Schnittstellen: [contracts/](contracts/).

> **Nachtrag 2026-12-01 ([Spec 034](../034-broker-ohne-stepup/spec.md), ADR 70):** Der Step-up (User Story 3, `contracts/stepup.md`, Rückruf mit `state=brk.…`, Formularentwurf) ist auf Entscheidung des Nutzers entfernt. Von außen ändert der Eigentümer direkt; mit H1 nur ansehen. Seitenzonen und `owner-only` gelten unverändert.

**Input**: Wunsch des Nutzers vom 2026-11-30: „Auf der Startseite der Frontdoor erscheint (nach der Anmeldung) auch der Rechte-Broker und weitere Seiten, die heute nur im Tailnet gehen; heute zeigt sie öffentlich nur die öffentlichen Seiten. `/broker/` wird über den öffentlichen Eingang hinter dem GitHub-Login erreichbar, aber nur für das Eigentümerkonto; Gastkonten aus Spec 017 sehen den Broker nie. Ansehen mit gültiger GitHub-Sitzung; Ändern braucht öffentlich eine frische GitHub-Anmeldung (höchstens 5 Minuten, Konto-ID des Eigentümers, `two_factor_authentication`). Akteur im Audit `github:<login>`. Im Tailnet bleibt alles wie jetzt. Tailnet-only-Seiten: entscheiden, ob freigeben oder grau „nur im Tailnet“. Geräte-API, `/internal`, `/health` und `/inbox` bleiben öffentlich 404; gefälschte Tailscale-Kopfzeilen bewirken nichts. Der Step-up soll gegen die bekannte H1-Schwäche abgesichert sein, am besten tauscht der Broker den OAuth-Code selbst.“

Baut auf: Spec 005 (Rechte-Broker), Spec 011 (Frontdoor), Spec 015 (GitHub-Login, gemeinsamer Eingang), Spec 016 (H1), Spec 017 (Konten mit Seitenrechten, `X-PDC-Site`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 – Startseite zeigt alle Seiten mit ihrer Zone (Priority: P1)

Nach der Anmeldung über GitHub (öffentlich) zeigt die Startseite alle Seiten, die das Konto sehen darf: öffentliche verlinkt, „nur Eigentümer“-Seiten (z. B. der Rechte-Broker) verlinkt für den Eigentümer, Tailnet-only-Seiten grau mit dem Hinweis „nur im Tailnet“ und ohne Link.

**Independent Test**: Server-Test mit `sites.json` (öffentlich, owner-only, tailnet-only) für Eigentümer, Gast und Tailnet; nginx-Integrationstest der Startseite.

**Acceptance Scenarios**:

1. **Given** der Eigentümer öffentlich angemeldet, **When** er `/` öffnet, **Then** sieht er Concierge, `/broker/` (verlinkt, „nur Eigentümer“), öffentliche Seiten (verlinkt) und Tailnet-only-Seiten grau ohne Link.
2. **Given** ein Gastkonto mit Seitenauswahl, **When** es `/` öffnet, **Then** sieht es nur seine erlaubten Seiten, nie `/broker/` und keine fremden Tailnet-only-Seiten.
3. **Given** eine Anfrage im Tailnet, **Then** sind alle Seiten verlinkt wie bisher.

### User Story 2 – Broker öffentlich ansehen (Priority: P1)

Der Eigentümer öffnet `/broker/` über den öffentlichen Eingang mit seiner GitHub-Sitzung und sieht Zustand, Anfragen, Freigaben, Geheimnisnamen und Protokoll.

**Acceptance Scenarios**:

1. **Given** eine GitHub-Sitzung des Eigentümers, **When** er öffentlich `/broker/api/state` abruft, **Then** 200.
2. **Given** eine GitHub-Sitzung eines Gastkontos (auch mit „alle Seiten“), **Then** 403 von der Frontdoor; die Startseite zeigt den Broker nicht.
3. **Given** keine Sitzung, **Then** Weiterleitung zur Anmeldung bzw. 401.

### User Story 3 – Öffentlich ändern nur mit frischem GitHub-Step-up (Priority: P1)

Will der Eigentümer öffentlich etwas ändern (Eintragen, Freigeben, Verlängern, Entsperren, Sperren, privilegierte Aktionen, Kontenänderungen), verlangt der Broker eine frische Bestätigung über GitHub. Der Broker startet dazu einen eigenen OAuth-Ablauf (eigener `state`, eigener PKCE-Verifier), GitHub ruft `/auth/github/callback/broker` zurück, der Broker tauscht den Code selbst und prüft Konto-ID (Eigentümer laut eigener Kontenliste) und `two_factor_authentication`. Danach gilt die Bestätigung 5 Minuten für diese Broker-Sitzung.

**Acceptance Scenarios**:

1. **Given** öffentlich ohne Step-up, **When** eine Änderung gesendet wird, **Then** 403 mit Fehlercode `stepup`.
2. **Given** ein erfolgreicher Step-up, **When** innerhalb von 5 Minuten geändert wird, **Then** 200, im Protokoll steht `github:<login>`.
3. **Given** ein Step-up älter als 5 Minuten, **Then** 403 `stepup`.
4. **Given** der Rückruf liefert ein anderes Konto als den Eigentümer oder eines ohne 2FA, **Then** kein Step-up, Protokolleintrag `step-up` mit Ergebnis „abgelehnt“.
5. **Given** ein Rückruf mit fremdem oder abgelaufenem `state`, ohne passendes Ablauf-Cookie oder ein zweites Mal, **Then** abgelehnt.

### User Story 4 – Tailnet unverändert (Priority: P1)

Im Tailnet gelten weiter volle Rechte über die Tailscale-Identität aus der Allowlist, ohne Step-up, Akteur `tailnet:<login>`.

### User Story 5 – Zone einer Seite bewusst setzen (Priority: P2)

`sudo pocket-site add <name> … --zone public|owner-only|tailnet-only` setzt die Zone. Owner-only-Seiten sind öffentlich hinter dem GitHub-Login erreichbar, aber nur für den Eigentümer.

### Edge Cases

- Broker kennt keine GitHub-Zugangsdaten (Dienst-Zugang `github-oauth` nie gespeichert oder Tresor versiegelt und keine eigene Kopie): Step-up nicht möglich, die Seite sagt es; Ansehen geht.
- Tresor versiegelt, eigene Kopie vorhanden: Step-up geht, danach Entsperren öffentlich möglich.
- Kontenliste ohne Eigentümer: Step-up abgelehnt.
- Öffentlicher Broker abgeschaltet (`POCKET_FRONTDOOR_BROKER_PUBLIC=0`): `/broker/` öffentlich 404 wie bisher.
- Alte Frontdoor-Konfiguration ohne `X-PDC-Site-Zone`: `broker` bleibt im Code fest „nur Eigentümer“.
- GitHub fragt bei bereits autorisierter App nicht neu nach dem Passwort; der Step-up beweist eine aktuelle GitHub-Browsersitzung des Eigentümerkontos, keine erneute Passworteingabe (siehe Annahmen, arc42 Kapitel 11).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Seiten haben eine Zone `public`, `owner-only` oder `tailnet-only` (Datei `ZONE=`, `pocket-site --zone`). Standard bleibt `public` (bestehende Seiten unverändert).
- **FR-002**: Die Frontdoor erzeugt öffentliche `location`s für `public` und `owner-only`, nie für `tailnet-only`. Für `owner-only` setzt sie `$pdc_site_zone owner-only` und reicht es beim `auth_request` als `X-PDC-Site-Zone` durch; pocket-server lässt dann nur Sitzungen des Eigentümers (bzw. Tailnet und Notzugang) zu.
- **FR-003**: Der Rechte-Broker steht in `sites.json` mit Zone `owner-only`. Öffentlich gibt es `/broker/` hinter dem GitHub-Login, abschaltbar mit `POCKET_FRONTDOOR_BROKER_PUBLIC=0`.
- **FR-004**: Die Startseite zeigt öffentlich alle Seiten, die das Konto öffnen darf; `tailnet-only` erscheint grau mit „nur im Tailnet“, ohne Link. Gäste sehen weder `/broker/` noch Seiten außerhalb ihrer Auswahl.
- **FR-005**: Broker öffentlich (`X-PDC-Zone: public`): Lesen ohne Step-up; jede verändernde Anfrage außer Auflösen eines Logins und Start des Step-ups braucht einen gültigen Step-up dieser Broker-Sitzung, sonst 403 `stepup`.
- **FR-006**: Step-up: Der Broker erzeugt `state` und PKCE-Verifier (S256), bindet beides an die Broker-Sitzung und ein eigenes Ablauf-Cookie `__Host-pkb-flow` (SameSite=Lax, 10 min), leitet zu GitHub mit `redirect_uri = <PDC_WEB_ORIGIN>/auth/github/callback/broker`, tauscht den Code selbst gegen ein Token, liest `GET /user`, widerruft das Token, und akzeptiert nur die Konto-ID des Eigentümers aus der eigenen Kontenliste (Rückfall `PDC_GITHUB_ALLOWED_ID`) mit `two_factor_authentication: true`. Gültig 5 Minuten ab Rückruf; `state` einmalig.
- **FR-007**: Die Zugangsdaten der OAuth-App bekommt der Broker selbst: Beim Ausliefern des Dienst-Zugangs `github-oauth` an pocket-server legt er eine Kopie (Client-ID, Client-Secret, erlaubte ID, Origin) als eigenes verschlüsseltes systemd-Credential `pocket-broker.github-oauth` über den Spool ab; bei entsperrtem Tresor liest er sie auch direkt. Er vertraut für den Step-up nicht pocket-server.
- **FR-008**: Im Protokoll steht für öffentliche Änderungen der Akteur `github:<login>` aus dem Step-up; Step-up-Versuche stehen als Ereignis `step-up`.
- **FR-009**: Im Tailnet unverändert: volle Rechte ohne Step-up, Akteur `tailnet:<login>`.
- **FR-010**: Öffentlich bleiben Geräte-API, `/internal`, `/health`, `/inbox`, `/auth/check`, `/auth/emergency` und `tailnet-only`-Seiten 404. Gefälschte `Tailscale-*`- und `X-PDC-*`-Kopfzeilen von außen ändern weder Zone noch Seite noch Seitenzone.
- **FR-011** (geändert im Nachtrag 2026-11-30): Der Rückruf kommt über dieselbe Callback-URL wie der Login (`/auth/github/callback`); `state` des Brokers beginnt mit `brk.`, und nur solche Rückrufe gehen im öffentlichen Zonen-Block an den Broker, ohne `auth_request` (die Strict-Cookies kommen beim Rücksprung von GitHub nicht mit); der Broker prüft selbst (Ablauf-Cookie, `state`, PKCE, Konto, 2FA).
- **FR-012**: Öffentliches Repo: nur Platzhalter.

### Key Entities

- **Seitenzone**: `public` | `owner-only` | `tailnet-only` (Seitendatei, `sites.json`).
- **Step-up** (nur im Speicher des Brokers, je Broker-Sitzung): `until`, `actor`.
- **Step-up-Ablauf** (nur im Speicher): Hash des Ablauf-Cookies → Sitzung, `state`, Verifier, Ablauf.
- **Credential `pocket-broker.github-oauth`**: Kopie der OAuth-Werte für den Broker.

## Success Criteria *(mandatory)*

- **SC-001**: Der Eigentümer kann den Broker unterwegs ohne Tailscale ansehen und nach einer Bestätigung über GitHub (unter einer Minute) ändern.
- **SC-002**: Kein Test findet einen Weg, öffentlich ohne frischen Step-up des Eigentümers zu ändern oder als Gast den Broker zu sehen.
- **SC-003**: Alle bestehenden Tests bleiben grün.

## Annahmen

- **Entscheidung zu Tailnet-only-Seiten**: Die Zone ist ein bewusst gesetztes Attribut. Eine Seite wird nicht automatisch öffentlich, nur weil sie keine Geräte-API ist: Rollen-Seiten können interne Dienste ohne eigene Anmeldung sein (Upstream mit eigener API), und „öffentlich“ heißt Internet. Öffentlich erscheinen Tailnet-only-Seiten grau mit „nur im Tailnet“. Umstellen geht mit `pocket-site add … --replace --zone public` (z. B. für eine bisher nur im Tailnet erreichbare Seite); das macht der Nutzer selbst. ADR 52.
- **Standard der Zone bleibt `public`**: bestehende Seitendateien ohne `ZONE=` ändern ihr Verhalten nicht.
- **Alle Änderungen öffentlich mit Step-up**, auch rechte-mindernde (Ablehnen, Entziehen, Sperren): einfacher und ohne zweite Quelle für den Akteur. Im Notfall dauert Sperren öffentlich einen GitHub-Rücksprung länger; im Tailnet und am Terminal (`pocket-broker`) geht es sofort.
- **Frische**: GitHub zeigt bei bereits autorisierter App und bestehender GitHub-Sitzung keine Anmeldemaske. Der Step-up belegt also „das Eigentümerkonto mit 2FA hat in diesem Browser gerade eben bei GitHub zugestimmt“, nicht eine neue Passworteingabe. `prompt=select_account` wird gesetzt, damit GitHub das Konto zeigt.
- **Rückruf-Pfad** (ersetzt im Nachtrag 2026-11-30): Ursprünglich `/auth/github/callback/broker` als Unterpfad. Laut GitHub-Doku („Authorizing OAuth apps“, Abschnitt Redirect URLs) gilt ein Unterpfad nur, wenn für die Callback-URL das *wildcard matching* an ist (Standard nur für Apps mit einer Callback-URL vor dem 3. August 2026); sonst muss die `redirect_uri` genau passen. Deshalb jetzt dieselbe URL wie der Login, Weiche über `state`.
- **Bestehende Instanzen**: Der Broker hat nach dem Update noch keine eigene Kopie. Beim ersten Bedarf liest er die Werte bei entsperrtem Tresor aus OpenBao und legt die Kopie ab; ebenso beim nächsten Speichern des Dienst-Zugangs.
- **H1**: Der Step-up hängt nicht an pocket-server (dessen Kennung die Rollen mit H1 teilen). Ein lokaler Prozess, der das Client-Secret kennt, kann ohne Zustimmung des Eigentümers bei GitHub keinen Code für dessen Konto erzeugen, und ein abgefangener Code passt nicht zum PKCE-Verifier des Brokers. Die bekannte Vorbedingung für H1 (nicht fälschbare Tailnet-Zone, `tailscale serve` auf Unix-Socket) bleibt für den Tailnet-Weg bestehen.

## Nachtrag vom 2026-11-30: alle Seiten mit Login auch von außen

**Vorgabe des Nutzers:** Alle Webseiten der Frontdoor sind für den angemeldeten Nutzer frei zugänglich, auch über den öffentlichen Eingang mit GitHub-Login. Keine Seite ist mehr standardmäßig „nur im Tailnet“.

- **FR-N1**: Standard für neue Seiten ist `public` (`pocket-site add` ohne `--zone`, Seitendatei ohne `ZONE=`). Geprüft: `host/bin/pocket-site` und `host/lib/frontdoor.py` setzen bereits `public`; keine Codeänderung nötig.
- **FR-N2**: `tailnet-only` bleibt technisch erhalten, als bewusste Ausnahme. Hilfe von `pocket-site`, Vorlagen und Doku formulieren es als „normalerweise nicht nötig“.
- **FR-N3**: Unverändert öffentlich 404: Geräte-API, `/internal/*`, `/health`, `/inbox` und die übrigen Server-Endpunkte (FR-010). `/broker/` bleibt `owner-only`.
- **Annahme**: Bestehende Seiten mit `ZONE=tailnet-only` stellt dieser Nachtrag nicht um; das macht der Nutzer bei Bedarf mit `sudo pocket-site zone <name> public`.
- **Tests**: Kein Test prüft den Standard mit einem anderen Erwartungswert; die bestehenden Tests bleiben unverändert grün.
- **arc42**: ADR 52 (Nachtrag), Kapitel 8 (Zonen), 11 (Risiko: größere Angriffsfläche), 13 (offene Frage zum Standard geschlossen).

## Betroffene arc42-Kapitel

5, 6 (Sequenz öffentlicher Step-up), 7 (Credential), 8 (Zugang und Rechte, Zonen), 9 (ADR 52), 11 (Risiken: Broker öffentlich, Angriffsfläche, GitHub-Konto als einziger Faktor plus 2FA), 12, 13.

## Nachtrag 2026-11-30: Step-up in der Seite sichtbar, eine Callback-URL

**Anlass**: Der Eigentümer legte von außen einen HTTP-Zugang an; gespeichert wurde nichts. Im Log der Frontdoor stand zweimal `POST /broker/api/secrets` 403 (108 Byte = genau die Antwort `{"error":"stepup",…}`), ein Step-up wurde nie gestartet. Die Seite zeigte die Meldung nur oben in der Leiste, weit weg vom Formular am Seitenende; der Knopf stand ebenfalls nur oben. Danach scheiterte der Step-up bei GitHub mit „redirect_uri is not associated“: In der OAuth-App stand noch die alte Callback-URL mit Port, und der Unterpfad hängt zusätzlich am *wildcard matching* der App.

- **FR-013**: Ohne gültigen Step-up sendet die Seite von außen keine Änderung ab. Sie zeigt vorher sichtbar „Für diese Änderung bitte mit GitHub bestätigen“ mit Knopf: in einer mitlaufenden Leiste oben und als Hinweis über jedem ändernden Formular. Grundlage ist `stepup` (Sekunden) aus `/broker/api/state`.
- **FR-014**: Die 403-Antwort ohne Step-up ist maschinenlesbar: `{"error": "stepup", "message": …, "stepup": {"required": true, "ready": bool, "problem": str, "start": "/broker/api/stepup/github", "seconds": 300}}`. Die Seite bietet damit denselben Weg an (läuft der Step-up zwischendurch ab).
- **FR-015**: Jede Fehlerantwort erscheint sichtbar in der mitlaufenden Leiste und am Formular, auch 401/403 ohne JSON. Nichts schlägt still fehl.
- **FR-016**: Vor dem Sprung zu GitHub merkt sich die Seite die Formularfelder in `sessionStorage` (nur dieser Tab, höchstens 15 Minuten, einmal lesbar) und füllt sie nach der Rückkehr wieder ein. Felder vom Typ `password`, `hidden`, `file` und mit `data-secret` werden nie gespeichert und nie eingesetzt; der Nutzer gibt den Wert neu ein.
- **FR-017**: Eine einzige Callback-URL in der OAuth-App: `<PDC_WEB_ORIGIN>/auth/github/callback`. Der Broker sendet diese `redirect_uri` mit `state = "brk." + Zufall`; pocket-server erzeugt `state` mit `token_urlsafe` (nie ein Punkt). Die Frontdoor leitet im öffentlichen Block nur `state=brk.…` intern (`/_pdc_broker_stepup`, `internal`, nur GET, ohne `auth_request`) an `/broker/api/stepup/callback`, alles andere wie bisher an pocket-server. Code-Tausch und PKCE-Verifier bleiben im Broker; pocket-server sieht den Rückruf nicht. Der alte Unterpfad antwortet öffentlich 404.

**Annahmen**: Im Tailnet-Block gibt es keine Weiche (ein `brk.`-Rückruf dort scheitert bei pocket-server an `state`, wie jeder fremde Rückruf). Ist der öffentliche Broker abgeschaltet, gibt es die Weiche ebenfalls nicht.

