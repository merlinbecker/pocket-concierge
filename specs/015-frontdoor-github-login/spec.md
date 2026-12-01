# Feature Specification: Frontdoor-Anmeldung über GitHub und ein Eingang auf 443

> **Status:** umgesetzt · Stand 2026-12-01  
> Die GitHub-Anmeldung ist der einzige öffentliche Zugang, ohne Passwort (ADR 50). Teil B ist laut Status und `pocket-web-login` gebaut; die Kästchen in tasks.md sind nicht nachgezogen.

**Feature Branch**: `main`

**Created**: 2026-11-30

**Status**: Gebaut (2026-11-30). Teil A: OAuth-Ablauf, Anmeldemodi, Tests im Server. Teil B: Zugangsdaten aus dem Broker, `pocket-web-login`, Notzugang, gemeinsamer Eingang auf 443 hinter dem Schalter `POCKET_CONCIERGE_SERVER_FUNNEL_PORT=443` (nur im Modus `github`). Ohne Umschalten ändert sich nichts; Umsetzung siehe [plan.md](plan.md), „Teil B: Umsetzung“. Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md).

**Input**: Entscheidung des Nutzers vom 2026-11-30: „Die Frontdoor-Anmeldung (Spec 008/011, `server/webauth.py`, nginx `auth_request`) wird auf GitHub-Login umgebaut, für Tailnet und für den öffentlichen Eingang. Nur ein erlaubtes GitHub-Konto, geprüft über die numerische Konto-ID. 2FA-Prüfung. Das Master-Passwort entfällt, höchstens als lokaler Notzugang. Der Passkey als Step-up bleibt für den Broker. Client-ID und Client-Secret trägt der Nutzer einmal per SSH in eine root-eigene Datei ein, nie über Chat oder Inbox. Die Umstellung darf den Nutzer nicht aussperren.“ Nachtrag: „Die öffentliche Webseite soll ohne Port erreichbar sein, also Funnel auf 443: `https://<maschine>.<tailnet>.ts.net/` von überall. Dahinter wie bisher die Frontdoor, der Broker ist `/broker/`.“

Recherche mit Quellen: [research.md](research.md). Anleitung für den Nutzer: [`docs/anleitung-github-login.md`](../../docs/anleitung-github-login.md).

## Nachtrag vom 2026-11-30 (abends): Tailnet ohne Anmeldung, öffentlich nur GitHub, kein Web-Passwort

Entscheidung des Nutzers (er kam ohne Web-Passwort und ohne Passkey nicht mehr in den Broker). **Gilt vor allen älteren Aussagen dieser Spec**, insbesondere vor den Anmeldemodi `password|both|github`, dem Passwort-Login und „Notzugang im Tailnet“.

### Entscheidungen

- **N1 Tailnet ohne Web-Anmeldung.** Eine Tailscale-Identität aus `PDC_ALLOWED_LOGINS` reicht für alle Seiten der Frontdoor, auch `/broker/`. `auth_request` (`/auth/check`) antwortet in der Zone `tailnet` mit 204 ohne Web-Sitzung. Das CSRF-Token hängt an der Identität (HMAC mit einem Schlüssel in SQLite). Die Zonen-Erkennung bleibt: öffentlicher Socket, `Tailscale-Funnel-Request` oder `X-PDC-Zone: public` machen eine Anfrage immer öffentlich; Tailscale-Kopfzeilen von außen zählen nie.
- **N2 Öffentlich nur GitHub.** Das Web-Passwort (Spec 008) entfällt ganz: `/auth/login` antwortet 410, `PDC_WEB_PASSWORD_HASH` und `PDC_WEB_LOGIN_MODE` werden ignoriert (Warnung im Journal), alte Passwort-Sitzungen werden beim Start gelöscht, `argon2-cffi` entfällt. `pocket-web-password` ist abgekündigt (nur `--status`, `--logout-all`), `pocket-web-login switch` entfällt.
- **N3 Ohne GitHub-Werte ist der öffentliche Eingang zu.** 404 für alles außer `/login` („nicht eingerichtet“), `/auth/methods`, Skript und Stil der Anmeldeseite und `/auth/check` (401). Funnel darf dabei auf 8443 bleiben; so bleibt die Rückruf-Adresse stabil.
- **N4 Gemeinsamer Eingang auf 443** nur mit gültigen GitHub-Werten **und** einer vermerkten Probe-Anmeldung (erste erfolgreiche GitHub-Anmeldung mit 2FA, dauerhaft in SQLite, `/health` → `web.github.probed`). Ersetzt die Bedingung „Modus github“.
- **N5 Notzugang nur lokal.** `pocket-web-login emergency` gilt nur über einen SSH-Tunnel direkt auf pocket-server; im Tailnet braucht es ihn nicht, über die Frontdoor ist `/auth/emergency` immer 404.
- **N6 (aufgehoben durch die Korrektur in [Spec 005](../005-rechte-broker/spec.md): im Tailnet kein Step-up, Code entfernt) Bestätigung für den Broker (Step-up) über GitHub.** `/auth/github/start?stepup=<kennung>&next=/broker/` nutzt dieselbe OAuth App und dieselbe Rückruf-URL. Nach dem Rückruf zählt die Bestätigung nur für das Eigentümerkonto und nur mit `two_factor_authentication=true` (auch bei `PDC_GITHUB_REQUIRE_2FA=0`); pocket-server merkt sich nur den SHA-256 der Kennung, Konto und Zeit und schickt den Browser zurück auf `https://<host von PDC_WEB_ORIGIN>/broker/` (`PDC_BROKER_URL` überschreibt). Der Broker holt die Bestätigung einmalig über `GET /internal/github-stepup` (nur lokal) und lässt sie höchstens 5 Minuten ab der Anmeldung gelten. Einzelheiten: Erratum in [Spec 005](../005-rechte-broker/spec.md).

### Annahmen

- **Lokale Nachahmung:** Ein Prozess auf dem Server kann die Kopfzeilen von Tailscale über `127.0.0.1` nachahmen und so ohne Web-Sitzung lesen, die Web-UI bedienen und (seit der Korrektur) im Broker ändern. Für H1 ist deshalb `tailscale serve` auf einen Unix-Socket Vorbedingung. Das war mit einer Frontdoor-Sitzung schwerer, aber auch dort nicht ausgeschlossen (Risiko H1b in arc42 11). Änderungen im Broker brauchen weiter eine GitHub-Anmeldung des Eigentümers. Folgeschritt: `tailscale serve` auf einen Unix-Socket der Frontdoor, den nur tailscaled und nginx öffnen dürfen (arc42 13).
- **Frische:** GitHub fragt bei bestehender Browser-Sitzung nicht jedes Mal nach Passwort und zweitem Faktor. „Frisch“ heißt hier: eine neue OAuth-Autorisierung in den letzten 5 Minuten, nicht eine neue Eingabe des zweiten Faktors.
- **Sitzungen aus dem Tailnet:** Bestehende Tailnet-Cookies werden ignoriert, Abmelden im Tailnet hat keine Wirkung.

### Umsetzung (Nachtrag)

- [x] N-T1 `server/main.py`, `server/webauth.py`: Tailnet-Identität statt Sitzung, öffentlich nur GitHub, Eingang zu ohne GitHub, `/auth/login` 410, Notzugang lokal, Step-up-Kennung im Anmeldeversuch, `/internal/github-stepup`, Probe-Vermerk, `/health`
- [x] N-T2 `server/web/login.*`: nur „Mit GitHub anmelden“ bzw. „nicht eingerichtet“
- [x] N-T3 Tests: `server/tests/test_webauth.py` (neu gefasst), `test_github_login.py`, `test_emergency.py`, `test_frontdoor.py`, `test_gfx.py`
- [x] N-T4 Host: `pocket-web-login`, `pocket-web-password` (abgekündigt), `weblogin.sh`, `funnel.sh`, `setup-host.sh`, `pocket-status`; Tests `test-web-login.sh`, `test-web-password.sh`, `test-funnel.sh`, `frontdoor_integration.sh`
- [x] N-T5 Doku: Anleitungen (Broker, GitHub-Login, Härtung), `poc-setup.md`, `rollen.md`, arc42, Devlog

## Umplanung vom 2026-11-30 (Vorgabe des Nutzers, gilt vor dem Rest dieser Spec)

- **Reihenfolge:** Zuerst Spec 005 (Broker), danach der Rest von Spec 015.
- **Quelle der Zugangsdaten:** Client-ID, Client-Secret und erlaubte Konto-ID kommen später **aus dem Broker**, nicht aus einer Datei, die der Nutzer per SSH anlegt. pocket-server liest sie über eine austauschbare Schnittstelle aus einer **Credential-Datei** (`ghauth.CredentialSource`), die der Broker-Dienst bereitstellt (systemd-Credential `github-oauth` bzw. `PDC_GITHUB_CREDENTIAL_FILE`). Eine Anleitung zum Eintragen per SSH gibt es nicht mehr; FR-014 und FR-015 gelten sinngemäß für die vom Broker gelieferte Datei.
- **Port 443:** Der öffentliche Eingang wird erst **nach einer erfolgreichen Probe-Anmeldung** über GitHub auf 443 umgestellt. Bis dahin bleiben Funnel-Port (8443), Frontdoor-Listener (8080/8081) und Zonen unverändert; ein `pocket-update` ändert daran nichts.
- **Vorgaben:** GitHub-Sitzungen gelten **7 Tage** absolut (`PDC_WEB_GITHUB_SESSION_DAYS`). Fehlt die Angabe `two_factor_authentication`, wird die Anmeldung **immer** abgelehnt (auch mit `PDC_GITHUB_REQUIRE_2FA=0`, das nur ein ausdrückliches `false` zulässt).
- **Standardmodus `password`:** GitHub gilt nur, wenn `PDC_WEB_LOGIN_MODE` auf `both` oder `github` steht **und** gültige Zugangsdaten vorliegen. Die Modi heißen `password`, `both` (Alias `password+github`) und `github`.

### Teil A: gebaut

OAuth-Ablauf (`state`, PKCE S256, Vergleich der numerischen Konto-ID, 2FA-Prüfung, Token sofort widerrufen, Rückruf `/auth/github/callback`), Anmeldemodi, Anmeldeseite mit „Mit GitHub anmelden“, Bindung der Sitzungen an die Konto-ID, Protokoll erfolgreicher Anmeldungen je Zone, Bremse, Tests mit GitHub-Attrappe. Erfüllt FR-005 bis FR-013, FR-016, FR-017 (Modi), FR-019, FR-022, FR-023 sowie User Story 1, 2 und 6.1–6.2, 6.4.

### Teil B: zurückgestellt (nach Spec 005)

| Teil | Inhalt | Auslöser |
| --- | --- | --- |
| Quelle Broker | Broker-Dienst stellt die Credential-Datei `github-oauth` für pocket-server bereit (Format siehe `server/ghauth.py`), inkl. `PDC_WEB_ORIGIN` | Spec 005 gebaut |
| `pocket-web-login` | `status`, `check`, `switch github\|both\|password` (github nur nach gespeicherter erfolgreicher Anmeldung der letzten 24 h), `emergency` (Einmal-Link, nur Tailnet/lokal), `logout-all`; `pocket-web-password` schaltet `github` → `both` | Quelle Broker |
| Eingang auf 443 | Ein Frontdoor-Listener, Zone aus Kopfzeilen, Funnel 443 statt 8443, Prüfungen in `host/lib/funnel.sh`, Abbau von 8443/8081 (Entwurf in [plan.md](plan.md), Abschnitte 1 und 2) | nach erfolgreicher Probe-Anmeldung |
| Notzugang | `/auth/emergency` (User Story 5, FR-020) | mit `pocket-web-login` |

Bis Teil B steht, ist die Rückruf-URL die heutige öffentliche Adresse (mit `:8443`, falls Funnel darauf läuft) oder die Tailnet-Adresse; sie kommt aus `PDC_WEB_ORIGIN`, nie aus der Anfrage. GitHub erlaubt bis zu zehn Rückruf-URLs, die spätere Adresse ohne Port kann also schon mit eingetragen werden.

## Überblick

Heute gibt es zwei Adressen (Tailnet `https://<maschine>.<tailnet>.ts.net/`, öffentlich dieselbe mit `:8443`) und ein gemeinsames Passwort. Künftig gibt es **eine Adresse ohne Port** für alle Geräte, innerhalb und außerhalb des Tailnets, und die Anmeldung läuft über **GitHub**: Der Nutzer klickt „Mit GitHub anmelden“, bestätigt bei GitHub, und der Server lässt genau ein Konto herein.

Das Bild zeigt, warum eine Adresse für alle reicht: `tailscaled` bedient Serve und Funnel auf demselben Port und kennzeichnet die Herkunft; die Frontdoor wählt daraus die Zone, und im Zweifel gilt öffentlich.

```plantuml
@startuml
!include C4_Container.puml
!include stil.puml
Person(i, "Browser im Internet")
Person(t, "Gerät im Tailnet")
System_Ext(f, "Funnel-Relay")
Container(ts, "tailscaled :443", "", "ein Handler für Serve und Funnel")
Container(fd, "Frontdoor", "nginx", "Zone aus Kopfzeilen, im Zweifel öffentlich")
Container(p1, "pocket-server :8001", "", "Zone öffentlich")
Container(p0, "pocket-server :8000", "", "Zone Tailnet")
Container(b, "/broker/", "Spec 005")
System_Ext(gh, "GitHub", "OAuth")
Rel_D(i, f, "https://<maschine>.<tailnet>.ts.net/")
Rel_D(f, ts, "")
Rel_D(t, ts, "dieselbe Adresse")
Rel_D(ts, fd, "Funnel-Kennung oder Identität")
Rel_D(fd, p1, "öffentlich")
Rel_D(fd, p0, "Tailnet")
Rel_D(fd, b, "")
Rel_D(p1, gh, "Code, Token, GET /user")
Rel_D(p0, gh, "")
@enduml
```

## Clarifications

### Session 2026-11-30 (Vorgaben des Nutzers, nicht neu zu fragen)

- Anmeldung? → GitHub, genau ein erlaubtes Konto, Vergleich über die numerische Konto-ID, 2FA-Prüfung.
- Eingänge? → Eine Adresse ohne Port: Funnel und Serve teilen sich Port 443. Tailnet-Zone und öffentliche Zone bleiben getrennt; Geräte-API und Seiten „nur Tailnet“ bleiben nur aus dem Tailnet erreichbar.
- Passwort? → Entfällt. Höchstens lokaler Notzugang.
- Passkey? → Bleibt als Step-up im Broker (Spec 005), nicht Teil dieser Spec.
- Zugangsdaten der App? → Einmal per SSH in eine root-eigene Datei mit Modus 0600, an den Dienst per systemd `LoadCredential=`. Nie über Chat oder Inbox. **Abgelöst durch die Umplanung: Quelle ist der Broker.**
- Übergang? → Ohne Aussperren: Probe-Anmeldung vor dem Abschalten des Passworts, Rückfall dokumentiert.

### Entscheidungen dieser Spec (Annahmen, begründet in research.md)

- **App-Typ: OAuth App**, Scope `read:user`. GitHub dokumentiert das Feld `two_factor_authentication` von `GET /user` genau für OAuth-Tokens mit `read:user` oder `user`; für Tokens einer GitHub App ist es nicht dokumentiert. OAuth Apps können inzwischen ebenfalls bis zu 10 Rückruf-URLs und ablaufende Tokens; mit nur noch einem Eingang braucht es ohnehin nur eine. GitHub App bleibt Rückfall (research.md, Abschnitt 2).
- **Rückruf-Pfad:** `/auth/github/callback`, Start unter `/auth/github/start`.
- **Zonen-Erkennung:** in der Frontdoor aus den Kopfzeilen, die `tailscaled` setzt und eingehend immer löscht; ohne eindeutige Tailnet-Identität gilt „öffentlich“ (research.md, Abschnitt 1).
- **Notzugang:** kein Passwort mehr, sondern ein Einmal-Link, den `sudo pocket-web-login emergency` am Terminal erzeugt; nur im Tailnet bzw. über einen SSH-Tunnel nutzbar, nie öffentlich.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Mit GitHub anmelden (Priority: P1)

Der Nutzer öffnet `https://<maschine>.<tailnet>.ts.net/` (im Tailnet oder von einem Rechner ohne Tailscale), sieht die Anmeldeseite mit „Mit GitHub anmelden“, bestätigt bei GitHub (beim ersten Mal: App autorisieren) und landet auf der Startseite bzw. der Seite, die er wollte.

**Why this priority**: Kern der Umstellung; ersetzt das Passwort.

**Independent Test**: Mit einer GitHub-Attrappe (Autorisieren, Token-Tausch, `GET /user`, Widerruf): erlaubte ID mit 2FA kommt herein, das Token ist danach widerrufen, die Sitzung gilt für die Zone.

**Acceptance Scenarios**:

1. **Given** keine Sitzung, **When** der Nutzer eine Seite öffnet, **Then** leitet die Frontdoor zu `/login?next=…`, die Seite bietet „Mit GitHub anmelden“.
2. **Given** der Nutzer klickt darauf, **When** der Server zu GitHub weiterleitet, **Then** enthält die Weiterleitung `client_id`, die feste `redirect_uri`, `scope=read:user`, ein zufälliges `state` und `code_challenge` mit `S256`; `state`, PKCE-Verifier und `next` liegen nur serverseitig, gebunden an ein kurzlebiges Cookie (10 Minuten).
3. **Given** GitHub ruft `/auth/github/callback` mit `code` und `state`, **When** `state` passt, **Then** tauscht der Server den Code mit Client-Secret und Verifier gegen ein Token, ruft `GET /user` ab, **widerruft das Token sofort** und vergleicht `id` mit der erlaubten ID.
4. **Given** die ID passt und `two_factor_authentication` ist `true`, **When** die Prüfung endet, **Then** legt der Server eine Sitzung der Zone an (Cookie wie Spec 008/011) und leitet zu `next` (nur eigene Pfade).
5. **Given** `state` fehlt, passt nicht oder ist abgelaufen, **When** der Rückruf kommt, **Then** bricht der Server ab, ohne Code zu tauschen.

---

### User Story 2 - Fremde und unsichere Konten bleiben draußen (Priority: P1)

**Why this priority**: Sicherheit des einzigen Zugangs.

**Independent Test**: Attrappe liefert fremde ID, eigene ID ohne 2FA, eigene ID ohne das Feld, Fehler von GitHub: jeweils keine Sitzung, Protokolleintrag ohne Token.

**Acceptance Scenarios**:

1. **Given** ein anderes GitHub-Konto, **When** es sich anmeldet, **Then** gibt es keine Sitzung, die Seite sagt nur „Dieses Konto ist nicht freigegeben“ (ohne Hinweis auf das erlaubte Konto), das Protokoll vermerkt die fremde ID und den Login-Namen.
2. **Given** das erlaubte Konto mit `two_factor_authentication: false`, **When** es sich anmeldet, **Then** gibt es keine Sitzung, Hinweis „Bitte bei GitHub die Zwei-Faktor-Anmeldung einschalten“.
3. **Given** die Antwort enthält das Feld nicht, **When** `PDC_GITHUB_REQUIRE_2FA` nicht ausdrücklich auf `0` steht, **Then** wird abgelehnt (fail-closed), mit Hinweis auf die Anleitung.
4. **Given** GitHub ist nicht erreichbar oder antwortet mit Fehler, **When** sich der Nutzer anmelden will, **Then** gibt es eine verständliche Meldung; bestehende Sitzungen gelten weiter.
5. **Given** viele Anmeldeversuche, **When** von einer Quelle mehr als 10 Starts je Minute kommen, **Then** bremst der Server wie in Spec 008.

---

### User Story 3 - Eine Adresse ohne Port, Zonen bleiben getrennt (Priority: P1)

`tailscale serve` und `tailscale funnel` teilen sich Port 443 und zeigen auf **einen** Eingang der Frontdoor. Die Frontdoor erkennt die Zone aus den Kopfzeilen, die nur `tailscaled` setzen kann: Funnel-Anfragen tragen `Tailscale-Funnel-Request: ?1`, Anfragen aus dem Tailnet von Geräten mit Benutzer tragen `Tailscale-User-Login`. Alles andere gilt als öffentlich.

**Why this priority**: Gewünscht; Voraussetzung für eine einzige Rückruf-URL. Darf die Trennung der Zonen nicht schwächen.

**Independent Test**: nginx-Integrationstest mit gefälschten Kopfzeilen: öffentliche Anfrage mit zusätzlichem `Tailscale-User-Login` bleibt öffentlich (weil die Funnel-Kennung gesetzt ist); Anfrage ohne beide Kopfzeilen ist öffentlich; Geräte-API und Seiten „nur Tailnet“ antworten öffentlich mit 404.

**Acceptance Scenarios**:

1. **Given** eine Anfrage mit `Tailscale-Funnel-Request`, **When** die Frontdoor sie annimmt, **Then** ist die Zone „öffentlich“, egal welche anderen Kopfzeilen sie trägt.
2. **Given** eine Anfrage ohne Funnel-Kennung, mit nicht leerem `Tailscale-User-Login`, **When** die Frontdoor sie annimmt, **Then** ist die Zone „Tailnet“; pocket-server prüft den Login weiter gegen `PDC_ALLOWED_LOGINS`.
3. **Given** eine Anfrage ohne beide Kopfzeilen (getaggtes Gerät, lokaler Prozess, Fehlkonfiguration), **When** die Frontdoor sie annimmt, **Then** ist die Zone „öffentlich“.
4. **Given** Zone „öffentlich“, **When** jemand die Geräte-API, `/internal/*` oder eine Seite „nur Tailnet“ aufruft, **Then** antwortet die Frontdoor 404.
5. **Given** Kopfzeilen mit Unterstrich statt Bindestrich (`Tailscale_User_Login`), **When** sie ankommen, **Then** werden sie nicht ausgewertet.
6. **Given** die Umstellung, **When** `setup-host.sh` läuft, **Then** zeigt `tailscale funnel` auf Port 443 und ein vorhandener Funnel auf 8443 wird entfernt; `pocket-status` zeigt den Zustand.

---

### User Story 4 - Umstellung ohne Aussperren (Priority: P1)

Der Nutzer legt die OAuth App an, hinterlegt die Werte im Broker (Umplanung; früher: per SSH) und probiert die Anmeldung, **während das Passwort noch gilt**. Erst wenn eine GitHub-Anmeldung geklappt hat, schaltet er das Passwort ab.

**Why this priority**: Ausdrücklich gefordert.

**Independent Test**: Modus `password+github`: beide Wege gehen. `pocket-web-login switch github` ohne vorherige erfolgreiche GitHub-Anmeldung: abgelehnt. Danach mit erfolgreicher Anmeldung: Passwort-Login gibt 410, GitHub geht.

**Acceptance Scenarios**:

1. **Given** die neue Version ist eingespielt, **When** `github-oauth.env` fehlt, **Then** bleibt alles wie bisher (Modus `password`), die Anmeldeseite zeigt nur das Passwort.
2. **Given** die Datei ist gültig, **When** der Dienst startet, **Then** gilt Modus `password+github`: Die Anmeldeseite zeigt beide Wege.
3. **Given** Modus `password+github`, **When** `sudo pocket-web-login check` läuft, **Then** prüft es Datei (Eigentümer root, Modus 0600, Variablen vorhanden, ID numerisch), ohne Werte auszugeben, und zeigt die letzte erfolgreiche GitHub-Anmeldung je Zone samt 2FA-Angabe.
4. **Given** mindestens eine erfolgreiche GitHub-Anmeldung in den letzten 24 Stunden, **When** `sudo pocket-web-login switch github` läuft, **Then** wird der Passwort-Login abgeschaltet und der Hash entfernt; bestehende Passwort-Sitzungen enden.
5. **Given** keine erfolgreiche GitHub-Anmeldung, **When** `switch github` läuft, **Then** lehnt es ab (außer mit `--force`).
6. **Given** Modus `github`, **When** der Nutzer zurück will, **Then** setzt `sudo pocket-web-password` ein neues Passwort und schaltet auf `password+github` zurück.
7. **Given** Modus `github`, aber die Datei fehlt oder ist kaputt, **When** der Dienst startet, **Then** gibt es keinen stillen Rückfall auf das Passwort (fail-closed); die Anmeldeseite sagt „GitHub-Anmeldung nicht eingerichtet“, der Notzugang (User Story 5) geht.

---

### User Story 5 - Notzugang ohne Passwort (Priority: P2)

Ist GitHub nicht erreichbar oder die App kaputt, erzeugt der Nutzer per SSH am Server mit `sudo pocket-web-login emergency` einen Einmal-Link. Er gilt 10 Minuten, einmal, nur in der Tailnet-Zone oder über einen SSH-Tunnel zum lokalen Eingang, nie öffentlich.

**Why this priority**: Rückfall gegen Aussperren, ohne ein dauerhaftes Passwort zu behalten.

**Independent Test**: Link in der Tailnet-Zone: Sitzung (12 Stunden). Derselbe Link erneut: abgelehnt. Link in der öffentlichen Zone: 404. Link nach 10 Minuten: abgelehnt.

**Acceptance Scenarios**:

1. **Given** root am Terminal, **When** `pocket-web-login emergency` läuft, **Then** gibt es einen Link `https://<maschine>.<tailnet>.ts.net/auth/emergency?t=<einmalwert>` und die lokale Variante für `http://127.0.0.1:<port>/…`; gespeichert wird nur der SHA-256.
2. **Given** der Link, **When** er in der öffentlichen Zone aufgerufen wird, **Then** 404.
3. **Given** der Link wurde benutzt, **When** er erneut aufgerufen wird, **Then** abgelehnt; das Protokoll vermerkt beide Aufrufe.

---

### User Story 6 - Sitzungen und Abmelden (Priority: P2)

**Acceptance Scenarios**:

1. **Given** eine Sitzung über GitHub, **When** 7 Tage seit der Anmeldung vergangen sind, **Then** ist sie abgelaufen (absolut, nicht gleitend); ein neuer Login ist ein Klick, solange der Browser bei GitHub angemeldet ist.
2. **Given** der Nutzer meldet sich ab, **When** er auf „Abmelden“ klickt, **Then** endet die Sitzung der Zone; bei GitHub bleibt er angemeldet (Hinweis auf der Seite).
3. **Given** `sudo pocket-web-login logout-all`, **When** es läuft, **Then** enden alle Sitzungen beider Zonen.
4. **Given** die erlaubte ID wird geändert, **When** der Dienst neu startet, **Then** enden alle Sitzungen.

### Edge Cases

- **Konto umbenannt:** egal, verglichen wird die ID.
- **Mehrere GitHub-Konten im Browser:** GitHub fragt ggf. nach; ein falsches Konto wird abgelehnt, der Hinweis nennt „Bei GitHub abmelden oder Konto wechseln“.
- **Nutzer bricht bei GitHub ab** (`error=access_denied`): zurück zur Anmeldeseite mit Hinweis, kein Protokoll als Angriff.
- **Rückruf ohne passendes Start-Cookie** (Link geteilt, anderer Browser): abgelehnt.
- **Token-Widerruf scheitert:** Anmeldung gilt trotzdem; das Token wird im Speicher verworfen, Warnung im Journal (ohne Token).
- **Gerät im Tailnet ist getaggt** (keine Identität): Zone „öffentlich“; Seiten „nur Tailnet“ sind dann nicht erreichbar. Steht in der Anleitung.
- **Geräte mit Token** (Playdate, Bilderrahmen, Brille): unverändert über die Geräte-API im Tailnet; keine GitHub-Anmeldung.
- **Funnel abgeschaltet:** Die Adresse funktioniert nur im Tailnet; nichts sonst ändert sich.
- **Spec 008 „Absenderadresse bei Funnel“:** bleibt Grundlage der Bremse je Quelle.

## Requirements *(mandatory)*

### Functional Requirements

**Eingang und Zonen**

- **FR-001**: `tailscale serve` und `tailscale funnel` MÜSSEN auf Port 443 denselben Eingang der Frontdoor nutzen (ein lokaler Listener). Der bisherige öffentliche Listener (8081) und Funnel auf 8443 entfallen; der Funnel-Port bleibt als Einstellung (443, 8443, 10000), Standard 443.
- **FR-002**: Die Frontdoor MUSS die Zone allein aus `Tailscale-Funnel-Request` und `Tailscale-User-Login` bestimmen: Funnel-Kennung gesetzt → öffentlich; sonst Login nicht leer → Tailnet; sonst öffentlich. Sie MUSS die Zone an pocket-server weitergeben, indem sie je Zone an den passenden Socket proxyt (öffentlich 8001, Tailnet 8000), damit die Port-Erkennung aus Spec 008 gilt.
- **FR-003**: Für die öffentliche Zone MUSS die Frontdoor die Tailscale-Identitätskopfzeilen vor dem Weiterreichen entfernen und Geräte-API, `/internal/*`, `/health` und Seiten „nur Tailnet“ mit 404 beantworten (wie Spec 011).
- **FR-004**: nginx DARF Kopfzeilen mit Unterstrich nicht auswerten (`underscores_in_headers off`, Standard).

**GitHub-Anmeldung**

- **FR-005**: Die Anmeldung MUSS den Web-Application-Flow einer OAuth App nutzen: `GET /login/oauth/authorize` mit `client_id`, fester `redirect_uri` `https://<host>/auth/github/callback`, `scope=read:user`, `state` (mindestens 128 Bit Zufall) und PKCE (`code_challenge_method=S256`); Token-Tausch per `POST /login/oauth/access_token` mit `code_verifier`.
- **FR-006**: Der Host der `redirect_uri` MUSS aus der Konfiguration des Servers stammen (beim Setup aus dem MagicDNS-Namen ermittelt), nie aus der `Host`-Kopfzeile der Anfrage.
- **FR-007**: Der Server MUSS nach `GET /user` die numerische `id` mit `PDC_GITHUB_ALLOWED_ID` vergleichen; Login-Namen DÜRFEN nicht zur Zulassung dienen.
- **FR-008**: Der Server MUSS `two_factor_authentication == true` verlangen. Fehlt das Feld, MUSS er immer ablehnen. `PDC_GITHUB_REQUIRE_2FA=0` lässt nur ein ausdrückliches `false` zu (Umplanung 2026-11-30).
- **FR-009**: Der Server MUSS das GitHub-Token unmittelbar nach `GET /user` widerrufen (`DELETE /applications/{client_id}/token`) und DARF es nie speichern, protokollieren oder an den Browser geben. Das Client-Secret DARF nie in Antworten, Protokollen oder Fehlermeldungen erscheinen.
- **FR-010**: `state`, PKCE-Verifier und `next` MÜSSEN serverseitig liegen, an ein eigenes, kurzlebiges Cookie gebunden (`__Host-`, `Secure`, `HttpOnly`, `SameSite=Lax`, damit es den Rückruf von GitHub übersteht), höchstens 10 Minuten gültig und einmal verwendbar sein.
- **FR-011**: Nach Erfolg MUSS eine neue Sitzung der Zone entstehen (Sitzungs-ID neu, Cookie wie Spec 008/011, `SameSite=Strict`), Gültigkeit 7 Tage absolut (`PDC_WEB_GITHUB_SESSION_DAYS`, Standard 7).
- **FR-012**: Jeder Anmeldeversuch MUSS protokolliert werden: Zone, Quelle, Ergebnis, GitHub-ID und Login (nur bei Ablehnung des Kontos), 2FA-Angabe; nie Code, Token, Secret.
- **FR-013**: Die Bremse aus Spec 008 MUSS für `/auth/github/start` und `/auth/github/callback` gelten.

**Konfiguration**

- **FR-014**: Client-ID, Client-Secret und erlaubte ID MÜSSEN in `/etc/pocket-concierge/github-oauth.env` liegen (Eigentümer root, Modus 0600), mit den Variablen `PDC_GITHUB_CLIENT_ID`, `PDC_GITHUB_CLIENT_SECRET`, `PDC_GITHUB_ALLOWED_ID` und optional `PDC_GITHUB_REQUIRE_2FA`. pocket-server MUSS sie über `LoadCredential=` bekommen, nicht über `EnvironmentFile=`; `setup-host.sh` legt die Datei nie selbst mit Werten an und überschreibt sie nie.
- **FR-015**: Ist die Datei nicht root-eigen oder lesbar für andere, MUSS der Server sie ablehnen und `pocket-status` das melden.
- **FR-016**: Im Repo DÜRFEN nur Platzhalter stehen (Prinzip I).

**Übergang und Notzugang**

- **FR-017**: Anmeldemodi `password`, `password+github`, `github` (in `server.env`, gesetzt nur durch `pocket-web-login`). Ohne gültige GitHub-Datei gilt `password` (Bestand); mit gültiger Datei und ohne Umschalten `password+github`.
- **FR-018**: `pocket-web-login switch github` MUSS eine erfolgreiche GitHub-Anmeldung in den letzten 24 Stunden voraussetzen (sonst nur mit `--force`) und dann den Passwort-Hash entfernen und Passwort-Sitzungen beenden.
- **FR-019**: Im Modus `github` DARF es keinen automatischen Rückfall auf ein Passwort geben.
- **FR-020**: `pocket-web-login emergency` (nur root) MUSS einen Einmal-Link erzeugen: 10 Minuten, einmal, nur Tailnet-Zone oder lokaler Eingang, Sitzung 12 Stunden; gespeichert nur als SHA-256.
- **FR-021**: `pocket-status` MUSS Modus, Gültigkeit der Datei (ohne Werte), letzte erfolgreiche GitHub-Anmeldung je Zone und Funnel-Port zeigen.

**Abgrenzung**

- **FR-022**: Geräte-Token, Card-Token und Tailscale-Allowlist bleiben unverändert. Im Tailnet gilt weiterhin zusätzlich `PDC_ALLOWED_LOGINS`.
- **FR-023**: Neue Abhängigkeiten: keine (`httpx` und Standardbibliothek).

### Key Entities

- **GitHub-Konfiguration**: Client-ID, Client-Secret, erlaubte ID, 2FA-Pflicht; nur auf dem Server.
- **Anmeldeversuch**: Zufallswert `state`, PKCE-Verifier, Ziel `next`, Zone, Ablauf; einmal verwendbar.
- **Sitzung** (Spec 008): zusätzlich Herkunft (`github`, `password`, `emergency`).
- **Einmal-Link**: SHA-256, Ablauf, benutzt ja/nein.
- **Anmeldemodus**: `password`, `password+github`, `github`.

## Success Criteria *(mandatory)*

- **SC-001**: Mit gültigem Konto dauert die Anmeldung unter 10 Sekunden und zwei Klicks, wenn der Browser bei GitHub angemeldet ist.
- **SC-002**: 0 Sitzungen für fremde IDs, IDs ohne 2FA oder fehlerhaften `state` im Test.
- **SC-003**: Kein Token, Code oder Client-Secret in Journal, Protokoll, Datenbank oder Antworten (Suche nach Testwerten: 0 Treffer).
- **SC-004**: Im Integrationstest erreicht keine Anfrage mit Funnel-Kennung die Tailnet-Zone, egal welche anderen Kopfzeilen sie trägt.
- **SC-005**: Die Umstellung gelingt ohne Aussperren: In jedem Zustand der Umstellung gibt es mindestens einen funktionierenden Weg hinein (Passwort, GitHub oder Notzugang).

## Offene Punkte

- **Sitzungsdauer:** entschieden für GitHub-Sitzungen: 7 Tage in beiden Zonen. Passwort-Sitzungen behalten bis zum Umschalten ihre bisherige Dauer (`PDC_WEB_SESSION_DAYS`, Standard 30), damit ohne Konfiguration nichts anders wird (Annahme).
- **2FA-Feld:** entschieden: fehlt es, wird abgelehnt. Liefert GitHub es im Betrieb nicht, ist die Anmeldung über GitHub nicht nutzbar; dann neu entscheiden.
- **Broker als Quelle:** Wie der Broker die Credential-Datei bereitstellt (eigener Dienst, `LoadCredential=` aus seinem Laufzeitordner, Aktualisierung bei Rotation), legt Spec 005 im Plan fest. pocket-server liest die Datei bei jeder Änderung neu (mtime), ein Neustart ist nicht nötig.

## Assumptions

- Ein Nutzer, ein GitHub-Konto. Mehrere Konten bzw. Gäste sind nicht vorgesehen.
- Das Tailnet erlaubt Funnel bereits (Spec 008); Port 443 statt 8443 braucht keine weitere Freigabe in der Tailnet-Richtlinie.
- `tailscaled` löscht eingehende Identitäts- und Funnel-Kopfzeilen (auch Schreibweisen mit `_`) und setzt sie selbst (Quellcode `ipn/ipnlocal/serve.go`, Doku „Serve“); lokale Prozesse auf dem Server können die Frontdoor direkt ansprechen und Kopfzeilen fälschen, das ist dieselbe Grenze wie heute (H0, Spec 005/016).
- Der Broker (Spec 005) nutzt die Frontdoor-Sitzung nur zum Lesen; alles Verändernde verlangt seinen eigenen Passkey-Step-up.
- Der Passwort-Login aus Spec 008 bleibt im Code, bis der Modus `github` sich im Betrieb bewährt hat; ein späterer Aufräum-Schritt entfernt ihn.
- Teil A: Den Anmeldemodus setzt bis zum Bau von `pocket-web-login` nur der Mensch in `server.env` (`PDC_WEB_LOGIN_MODE`); Standard ist `password`. Ohne Zugangsdaten zeigt `both` nur das Passwort, `github` sperrt (kein stiller Rückfall, FR-019) – deshalb erst mit Notzugang (Teil B) auf `github` umschalten.
- Teil A: Den Anmeldeversuch bindet der Server an die Zone beim Start; ein Rückruf aus der anderen Zone wird abgelehnt. Nach dem Rückruf leitet eine kleine Seite (Meta-Refresh, gleiche Herkunft) zum Ziel weiter, weil das Sitzungs-Cookie mit `SameSite=Strict` nach einer Weiterleitungskette von github.com aus erst bei einer Navigation von der eigenen Seite mitkommt.

## Betroffene arc42-Kapitel

| Kapitel | Änderung (bei Umsetzung) |
| --- | --- |
| 03 Kontextabgrenzung | GitHub als Anmeldedienst |
| 05 Bausteinsicht | Login (`webauth.py` + GitHub), Anmeldeseite, Frontdoor mit einem Eingang, `pocket-web-login` |
| 06 Laufzeitsicht | Szenario „Anmeldung über GitHub“, Zonen-Erkennung auf 443, Notzugang |
| 07 Verteilungssicht | Funnel und Serve auf 443, ein Frontdoor-Listener, `github-oauth.env` |
| 08 Querschnitt | Sicherheit: Zonen aus Kopfzeilen, OAuth mit PKCE, Notzugang |
| 09 ADR | ADR 39 und 40 (diese Spec), ADR 29 und 32 teilweise abgelöst |
| 11 Risiken | Abhängigkeit von GitHub für die Anmeldung; Zonen aus Kopfzeilen |
| 13 Offene Fragen | 2FA-Feld, Sitzungsdauer |

Außerhalb von arc42: `docs/bootstrap.md` (Funnel 443, GitHub-Login statt Passwort), [`docs/anleitung-github-login.md`](../../docs/anleitung-github-login.md).
