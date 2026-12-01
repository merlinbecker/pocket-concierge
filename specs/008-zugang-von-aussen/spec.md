# Feature Specification: Zugang von außen zur Web-UI

> **Status:** umgesetzt, teils ersetzt durch Spec 015 · Stand 2026-12-01  
> Der öffentliche Eingang über Funnel gilt. Der Passwort-Login ist durch die GitHub-Anmeldung ersetzt ([Spec 015](../015-frontdoor-github-login/spec.md), ADR 50).

**Feature Branch**: `main` (kein eigener Branch, wie Spec 001 und 007)

**Created**: 2026-11-28

**Status**: Umgesetzt (2026-11-28); im Betrieb zu prüfen: Funnel vom Rechner, Absenderadresse im Protokoll, Mikrofon über Funnel

**Input**: Auftrag der koordinierenden Bau-Rolle: Der Nutzer kann auf seinem Mac kein Tailscale nutzen, nur auf dem Handy. Die Web-UI aus Spec 007 soll deshalb über Tailscale Funnel öffentlich per HTTPS erreichbar werden, und zwar nur die Web-UI. Anmeldung per langem Zufallspasswort für genau einen Nutzer, gespeichert nur als Hash, mit Bremse gegen Durchprobieren, sicherem Sitzungs-Cookie, CSRF-Schutz, Abmelden und Server-Befehlen zum Beenden aller Sitzungen und Neusetzen des Passworts. Passkey und OAuth sind nicht Teil des Vorhabens.

## Überblick

Spec 007 schützt die Web-UI über das Netz (nur `tailscale serve`, nie Funnel), über die Tailscale-Identität (Allowlist) und über ein Geräte-Token. Diese Spec öffnet einen zweiten, öffentlichen Weg: Ein eigener Funnel-Eingang führt ausschließlich zur Web-UI. Weil öffentlicher Verkehr keine Tailscale-Identität trägt, übernimmt dort ein Passwort-Login die Rolle der Identität. Damit es nur einen Ablauf gibt, gilt derselbe Login auch im Tailnet; dort bleibt die Tailscale-Identität eine zusätzliche Prüfung.

Drei Zonen, die sich nicht vermischen dürfen:

| Zone | Was | Erreichbar über | Schutz |
| --- | --- | --- | --- |
| Web-UI | Seiten der Web-UI und die Endpunkte, die nur die Web-UI nutzt (Eingabe, Aufnahme, Push, Abruf der Karten, Login, Abmelden) | Funnel (öffentlich) und `tailscale serve` (Tailnet) | Passwort-Login mit Sitzung; im Tailnet zusätzlich Allowlist |
| Geräte-API | Endpunkte für andere Geräte (Playdate, später G1, E-Ink; Spec 004) | nur `tailscale serve` (Tailnet) | Geräte-Token, Allowlist wie in Spec 007 |
| Intern | Karten-Endpunkt für `pocket-card`, Health | nur der Host selbst (127.0.0.1/::1) | Karten-Token wie in Spec 007 |

## Clarifications

### Session 2026-11-28 (Vorgaben der koordinierenden Bau-Rolle, nicht neu zu fragen)

- Wie kommt der Nutzer vom Mac ohne Tailscale an die Web-UI? → Über **Tailscale Funnel**, öffentlich unter HTTPS, und nur die Web-UI. Geräte-API und interne Endpunkte bleiben im Tailnet bzw. lokal. Ob die Trennung über einen eigenen Port oder einen eigenen Pfad läuft, entscheidet der Plan; diese Spec nennt die Anforderung (FR-001 bis FR-006).
- Wie meldet sich der Nutzer an? → **Passwort** für genau einen Nutzer: langes Zufallspasswort (Empfehlung 6 Wörter bzw. 24 Zeichen), erzeugt per Befehl. Gespeichert wird nur ein Hash (argon2 oder bcrypt) in `/etc/pocket-concierge/server.env`, nie im Klartext und nie im Repo (FR-007 bis FR-011).
- Schutz gegen Durchprobieren? → Wenige Versuche pro Minute, wachsende Sperre, Protokoll der Fehlversuche ohne das Passwort. Sperre je Quelle plus Gesamtbremse, ohne den echten Nutzer dauerhaft auszusperren (FR-012 bis FR-017).
- Sitzung? → Cookie mit HttpOnly, Secure und SameSite=Strict, Laufzeit einstellbar, Standard 30 Tage. Schutz gegen CSRF. Abmelden in der UI. Auf dem Server ein Befehl (z. B. `pocket-web-password`) für „alle Sitzungen beenden“ und „Passwort neu setzen“ (FR-018 bis FR-026).
- Gilt das Passwort auch im Tailnet (Handy)? → **Annahme: ja**, ein einheitlicher Login; die Tailscale-Identität (Allowlist aus Spec 007) bleibt im Tailnet eine zusätzliche Prüfung (FR-027, FR-028).
- Passkey (WebAuthn, Touch ID, Face ID)? → Späterer Schritt, nur Ausblick (siehe „Nicht Teil des Vorhabens“).
- OAuth? → Nicht Teil des Vorhabens.
- Voraussetzungen beim Nutzer? → HTTPS-Zertifikate im Tailnet aktiviert, Funnel in der Tailscale-Policy für diesen Knoten erlaubt (Attribut `funnel`), gegen die Tailscale-Doku geprüft (siehe Assumptions).
- Sicherheits-Randfälle? → Funnel-Verkehr trägt keine Identity-Header; gefälschte Header von außen dürfen nichts freischalten; fehlt der Passwort-Hash, ist der Zugang gesperrt (fail-closed) (FR-029 bis FR-033).

### Nachtrag 2026-11-29: Frontdoor ([Spec 011](../011-frontdoor/spec.md))

- Gilt der Login nur für die Web-UI? → **Nein, für alle Seiten der Frontdoor.** Vor pocket-server steht eine Frontdoor (nginx) als einziger Eingang für Tailnet und Funnel; sie prüft vor jeder Seite die Sitzung bei pocket-server (`/auth/check`). Das Cookie (`Path=/`) gilt damit für alle Seiten einer Zone; Abmelden beendet die Sitzung für alle Seiten. FR-018 („beschränkt auf genau die Adresse“) gilt weiter: eine Sitzung je Zone.
- Pfade? → Web-UI unter `/concierge/` (API `/concierge/api/*`, Grafiken `/concierge/gfx/*`), Anmeldung `/login`, Login-Endpunkte `/auth/login`, `/auth/logout`, `/auth/session`, Startseite `/`. Die bisherigen Pfade (`/`, `/index.html`, `/login.html`, `/web/*`) leiten weiter. Die Geräte-API bleibt an der Wurzel.
- Eingänge? → Unverändert am Socket von pocket-server erkannt (8000 privat, 8001 öffentlich). Die Frontdoor hat dafür zwei eigene Listener (8080 → 8000, 8081 → 8001); `tailscale serve` (443) und Funnel (8443) zeigen auf die Frontdoor. FR-001 bis FR-006 gelten sinngemäß für die Frontdoor: Über den öffentlichen Eingang sind nur Login, Startseite, Web-UI und öffentliche Seiten erreichbar.

### Annahmen dieser Spec zu offenen Punkten (vom Plan zu bestätigen)

- Der Passwort-Login **ersetzt in der Web-UI die Eingabe des Geräte-Tokens** aus Spec 007 (FR-005, FR-030 dort). Grund: Ein im Browser gespeichertes, für Skripte lesbares Token ist schwächer als ein HttpOnly-Cookie und wäre auf dem Mac eine zweite Eingabe ohne Mehrwert. Für die Geräte-API bleibt das Geräte-Token unverändert.
- Spec 007 verbietet Funnel ausdrücklich (FR-026 dort) und lässt `setup-host.sh` den Dienst anhalten, wenn Funnel aktiv ist. Diese Spec ändert das: Funnel ist erlaubt, aber nur für den eigenen Web-UI-Eingang und nur auf ausdrücklichen Wunsch (FR-034). Die Schutzprüfung aus Spec 007 bleibt für alle anderen Eingänge bestehen.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Vom Mac ohne Tailscale anmelden und die Web-UI nutzen (Priority: P1)

Der Nutzer öffnet auf dem Mac die öffentliche HTTPS-Adresse der Web-UI. Er sieht nur eine Anmeldeseite, gibt sein Passwort ein (aus dem Passwort-Manager) und landet in der Web-UI aus Spec 007: Text senden, sprechen, Karten sehen. Beim nächsten Besuch innerhalb der Sitzungslaufzeit ist er noch angemeldet.

**Why this priority**: Das ist der Zweck des Vorhabens. Ohne diesen Weg kann der Nutzer die Web-UI am Mac gar nicht nutzen.

**Independent Test**: Mit Attrappe für den Agenten (`PDC_AGENT=echo`) und gesetztem Hash: Anfrage an den Web-UI-Eingang ohne Sitzung wird zur Anmeldeseite geleitet; nach Login mit richtigem Passwort wird Text angenommen und die Karte über den Push-Kanal ausgeliefert; mit falschem Passwort gibt es keine Sitzung.

**Acceptance Scenarios**:

1. **Given** ein gesetzter Passwort-Hash und keine Sitzung, **When** der Nutzer die öffentliche Adresse öffnet, **Then** sieht er nur die Anmeldeseite, ohne Inhalte, Karten oder Hinweise auf Rollen oder Inhalte.
2. **Given** die Anmeldeseite, **When** der Nutzer das richtige Passwort eingibt, **Then** bekommt er eine Sitzung und sieht die Web-UI; Texteingabe, Aufnahme (Mikrofon, da HTTPS) und Push funktionieren wie in Spec 007.
3. **Given** eine bestehende Sitzung, **When** der Nutzer den Browser schließt und am nächsten Tag die Adresse wieder öffnet, **Then** ist er weiter angemeldet, solange die Sitzungslaufzeit nicht abgelaufen ist.
4. **Given** ein falsches Passwort, **When** der Nutzer es eingibt, **Then** sieht er „Anmeldung fehlgeschlagen“, ohne Hinweis, was falsch war, und es entsteht keine Sitzung.
5. **Given** eine Sitzung, deren Laufzeit abgelaufen ist, **When** die UI eine Anfrage stellt, **Then** wird sie abgelehnt und die UI zeigt wieder die Anmeldeseite, ohne dass eine angefangene Texteingabe verloren geht.

---

### User Story 2 - Nur die Web-UI ist öffentlich (Priority: P1)

Über den öffentlichen Eingang erreicht man ausschließlich die Web-UI. Geräte-API, Karten-Endpunkt für `pocket-card`, Health und alles Weitere sind von außen nicht erreichbar, auch nicht mit gültiger Sitzung und auch nicht mit selbst gesetzten Kopfzeilen.

**Why this priority**: Funnel macht den Dienst öffentlich. Ein Fehler in der Trennung würde interne Endpunkte dem Internet öffnen. Das ist das größte Risiko des Vorhabens.

**Independent Test**: Anfragen an den öffentlichen Eingang mit allen Pfaden der Geräte-API und der internen Zone, mit und ohne Sitzung, mit gefälschten Kopfzeilen (`Tailscale-User-Login`, Weiterleitungs-Kopfzeilen, Karten-Token): Alle werden abgelehnt bzw. sind nicht vorhanden.

**Acceptance Scenarios**:

1. **Given** der öffentliche Eingang ist aktiv, **When** jemand von außen einen Pfad der Geräte-API oder der internen Zone aufruft, **Then** bekommt er keine Antwort dieser Endpunkte (nicht gefunden bzw. abgelehnt), unabhängig von Sitzung, Token oder Kopfzeilen.
2. **Given** eine Anfrage über den öffentlichen Eingang mit selbst gesetztem `Tailscale-User-Login` eines erlaubten Kontos, **When** sie die Web-UI ohne Sitzung aufruft, **Then** wird sie wie jede Anfrage ohne Sitzung behandelt (Anmeldeseite); die Kopfzeile schaltet nichts frei.
3. **Given** der öffentliche Eingang ist aktiv, **When** ein Gerät aus dem Tailnet die Geräte-API wie bisher nutzt, **Then** funktioniert sie unverändert mit Geräte-Token und Allowlist.
4. **Given** der öffentliche Eingang ist aktiv, **When** `pocket-card` auf dem Host eine Karte schickt, **Then** wird sie wie bisher angenommen und erscheint auch in einer über Funnel geöffneten Web-UI.
5. **Given** die Konfiguration des Tailnet-Zugangs (Serve) für Geräte-API und Web-UI, **When** der öffentliche Eingang eingerichtet wird, **Then** bleiben diese Einträge privat; nichts außer dem Web-UI-Eingang wird öffentlich.

---

### User Story 3 - Durchprobieren wird gebremst, der echte Nutzer kommt trotzdem rein (Priority: P1)

Jemand im Internet findet die Adresse und probiert Passwörter durch, von einer oder von vielen Quellen. Der Server lässt je Quelle nur wenige Versuche pro Minute zu und sperrt die Quelle danach immer länger. Eine Gesamtbremse begrenzt zusätzlich die Fehlversuche über den öffentlichen Eingang insgesamt. Der echte Nutzer bleibt mit bestehender Sitzung unbeeinträchtigt, kann im Tailnet (Handy) weiter anmelden und schlimmstenfalls nach kurzer Wartezeit auch über den öffentlichen Eingang.

**Why this priority**: Ein öffentlicher Login ohne Bremse ist nicht vertretbar; eine Bremse, die den Nutzer aussperrt, macht das Vorhaben wertlos.

**Independent Test**: Mit simulierter Uhr und mehreren Quelladressen: Fehlversuche einer Quelle führen zu wachsender Sperre nur dieser Quelle; viele Quellen lösen die Gesamtbremse aus; eine bestehende Sitzung und ein Login aus dem Tailnet funktionieren in beiden Fällen weiter; das Protokoll enthält keine eingegebenen Passwörter.

**Acceptance Scenarios**:

1. **Given** eine Quelle mit 5 Fehlversuchen innerhalb einer Minute, **When** sie einen weiteren Versuch macht, **Then** wird er ohne Prüfung des Passworts abgelehnt mit „Zu viele Versuche, bitte später erneut“, und die Quelle ist für eine Minute gesperrt.
2. **Given** eine Quelle, die nach Ablauf der Sperre erneut scheitert, **When** die nächste Sperre greift, **Then** ist sie doppelt so lang wie die vorige, höchstens 24 Stunden.
3. **Given** eine gesperrte Quelle, **When** eine andere Quelle das richtige Passwort eingibt, **Then** wird sie angemeldet; die Sperre der ersten Quelle betrifft sie nicht.
4. **Given** über den öffentlichen Eingang mehr als 30 Fehlversuche innerhalb einer Minute aus beliebigen Quellen, **When** ein weiterer Versuch kommt, **Then** greift die Gesamtbremse bis zum Ende dieser Minute; bestehende Sitzungen und der Login im Tailnet bleiben davon unberührt.
5. **Given** ein Fehlversuch, **When** er protokolliert wird, **Then** enthält der Eintrag Zeit, Eingang (öffentlich oder Tailnet), Quelle und Sperrstufe, aber nie das eingegebene Passwort, den Hash oder ein Sitzungsgeheimnis.
6. **Given** eine Quelle ist gesperrt, **When** der Nutzer auf dem Server den Befehl zum Aufheben der Sperren ausführt, **Then** sind alle Sperren sofort aufgehoben.

---

### User Story 4 - Passwort einrichten und neu setzen, Sitzungen beenden (Priority: P2)

Auf dem Server erzeugt ein Befehl (z. B. `pocket-web-password`) ein langes Zufallspasswort, zeigt es genau einmal an und speichert nur den Hash. Derselbe Befehl kann das Passwort neu setzen und alle Sitzungen beenden, etwa wenn der Mac verloren geht. Der Nutzer erreicht den Befehl über den Concierge (Tailnet, Remote Control) oder direkt per SSH im Tailnet.

**Why this priority**: Ohne Einrichtung gibt es keinen Login; ohne Widerruf kein Notfallweg. Der Login selbst (Story 1) lässt sich aber auch mit einem von Hand gesetzten Hash testen.

**Independent Test**: Befehl in einer Testumgebung mit Attrappe für `systemctl` und einer Kopie von `server.env` ausführen: Es entsteht ein Hash, kein Klartext in Dateien oder Protokoll; nach „alle Sitzungen beenden“ wird jede vorher gültige Sitzung abgelehnt.

**Acceptance Scenarios**:

1. **Given** kein Passwort-Hash, **When** der Befehl „Passwort erzeugen“ läuft, **Then** zeigt er ein Passwort aus 6 Wörtern (oder 24 Zufallszeichen) genau einmal an, schreibt nur den Hash in `server.env` und der Server nutzt ihn ohne weiteren Handgriff.
2. **Given** ein bestehendes Passwort, **When** der Befehl „Passwort neu setzen“ läuft, **Then** gilt nur noch das neue Passwort, und alle bestehenden Sitzungen sind beendet.
3. **Given** mehrere aktive Sitzungen, **When** der Befehl „alle Sitzungen beenden“ läuft, **Then** wird jede dieser Sitzungen bei der nächsten Anfrage abgelehnt, und offene Push-Verbindungen werden innerhalb von 5 Sekunden getrennt.
4. **Given** der Nutzer möchte ein eigenes Passwort setzen, **When** es kürzer als 20 Zeichen ist, **Then** lehnt der Befehl es mit verständlicher Meldung ab.
5. **Given** der Befehl läuft ohne Root-Rechte, **When** er `server.env` ändern müsste, **Then** bricht er mit klarer Meldung ab, ohne etwas zu ändern.

---

### User Story 5 - Abmelden in der Web-UI (Priority: P2)

Der Nutzer meldet sich an einem fremden oder geteilten Rechner nach der Arbeit ab. Danach ist die Sitzung auch auf dem Server ungültig, nicht nur im Browser gelöscht.

**Why this priority**: Wichtig für die Hygiene, aber der Kernweg funktioniert ohne.

**Independent Test**: Login, Abmelden, dann das alte Sitzungs-Cookie erneut senden: Es wird abgelehnt.

**Acceptance Scenarios**:

1. **Given** eine Sitzung, **When** der Nutzer „Abmelden“ wählt, **Then** ist die Sitzung serverseitig beendet, das Cookie im Browser gelöscht, und die UI zeigt die Anmeldeseite.
2. **Given** ein abgemeldetes Sitzungs-Cookie, **When** es erneut gesendet wird, **Then** wird es abgelehnt.
3. **Given** zwei Sitzungen (Mac und Handy), **When** der Nutzer sich am Mac abmeldet, **Then** bleibt die Sitzung am Handy gültig.

---

### User Story 6 - Handy im Tailnet: ein Login, Identität als Zusatz (Priority: P2)

Das Handy hat Tailscale. Es öffnet die Web-UI wie bisher über die Tailnet-Adresse. Auch dort meldet sich der Nutzer einmal mit dem Passwort an; zusätzlich muss sein Tailscale-Konto in der Allowlist stehen.

**Why this priority**: Der bestehende Weg aus Spec 007 muss weiter funktionieren, mit demselben Login wie am Mac.

**Independent Test**: Anfragen über den Tailnet-Eingang mit erlaubtem Login und Sitzung (angenommen), mit erlaubtem Login ohne Sitzung (Anmeldeseite), mit fremdem Login und gültiger Sitzung (403).

**Acceptance Scenarios**:

1. **Given** ein erlaubtes Tailscale-Konto, **When** das Handy die Web-UI im Tailnet öffnet, **Then** erscheint die Anmeldeseite und nach dem Login die Web-UI.
2. **Given** eine gültige Sitzung, **When** die Anfrage im Tailnet von einem Konto außerhalb der Allowlist oder ohne Identität (getaggtes Gerät) kommt, **Then** antwortet der Server mit 403.
3. **Given** eine Sitzung, die über den öffentlichen Eingang entstanden ist, **When** derselbe Browser die Tailnet-Adresse nutzt, **Then** braucht er dort einen eigenen Login (andere Adresse, eigenes Cookie); das ist gewollt.

---

### User Story 7 - Funnel einrichten und Zustand sehen (Priority: P3)

`sudo pocket-update` richtet den öffentlichen Eingang ein, wenn er in der Konfiguration eingeschaltet ist, die Voraussetzungen erfüllt sind und ein Passwort-Hash existiert. Sonst richtet es nichts Öffentliches ein und sagt genau, was fehlt. `pocket-status` zeigt, ob der öffentliche Eingang aktiv ist, ob ein Passwort gesetzt ist, die Zahl aktiver Sitzungen und aktive Sperren.

**Why this priority**: Komfort und Kontrolle; die Kernfunktion ließe sich auch von Hand einrichten.

**Independent Test**: Mit Attrappe für `tailscale` (Funnel erlaubt bzw. verboten, HTTPS an bzw. aus) und mit bzw. ohne Hash `setup-host.sh` zweimal laufen lassen und Ausgabe sowie aufgerufene Befehle prüfen.

**Acceptance Scenarios**:

1. **Given** Funnel eingeschaltet, Voraussetzungen erfüllt und Hash gesetzt, **When** `setup-host.sh` läuft, **Then** ist genau der Web-UI-Eingang öffentlich, und ein zweiter Lauf ändert nichts.
2. **Given** Funnel eingeschaltet, aber kein Hash, **When** `setup-host.sh` läuft, **Then** wird nichts öffentlich, und die Meldung nennt den Befehl zum Erzeugen des Passworts.
3. **Given** Funnel eingeschaltet, aber das Attribut `funnel` fehlt in der Policy oder HTTPS ist nicht aktiviert, **When** `setup-host.sh` läuft, **Then** wird nichts öffentlich, der Tailnet-Zugang bleibt wie bisher, und die Meldung nennt die fehlende Voraussetzung.
4. **Given** Funnel ausgeschaltet (Standard), **When** `setup-host.sh` läuft, **Then** entfernt es einen früher eingerichteten öffentlichen Eingang.
5. **Given** der öffentliche Eingang ist aktiv, **When** jemand `pocket-status` abruft, **Then** sieht er „öffentlicher Zugang: aktiv“, „Passwort: gesetzt“, die Zahl der Sitzungen und aktive Sperren, aber nie Passwort, Hash oder Sitzungsgeheimnisse.

### Edge Cases

- **Passwort-Hash fehlt oder ist unlesbar**: fail-closed. Die Web-UI zeigt in beiden Eingängen nur „Zugang nicht eingerichtet“, es gibt keinen Login und keine Sitzung; Warnung beim Start im Protokoll und in `pocket-status`. Geräte-API und interne Zone laufen weiter.
- **Gefälschte Kopfzeilen**: `Tailscale-User-Login`, `Tailscale-Funnel-Request`, Weiterleitungs-Kopfzeilen oder Karten-Token, die ein Client selbst setzt, schalten über den öffentlichen Eingang nichts frei. Tailscale entfernt gleichnamige Identity-Kopfzeilen ohnehin; der Server verlässt sich trotzdem nicht darauf, sondern behandelt den öffentlichen Eingang immer als „ohne Identität“.
- **Funnel-Verkehr ohne Identity-Header**: Im öffentlichen Eingang gilt nur der Passwort-Login; die Allowlist wird dort nicht geprüft und kann dort auch nichts freischalten.
- **Echter Nutzer und Angreifer teilen sich eine Quelle** (z. B. öffentliches WLAN): Die Sperre trifft auch den Nutzer; Auswege sind eine bestehende Sitzung, der Login im Tailnet am Handy oder der Befehl zum Aufheben der Sperren über den Concierge.
- **Quelle nicht ermittelbar**: Dann zählen alle solchen Anfragen als eine gemeinsame Quelle, und die Gesamtbremse greift wie sonst.
- **Kein HTTPS im Tailnet**: Ohne HTTPS gibt es keine sichere Sitzung; die Anmeldung ist dann im Tailnet nicht möglich, und die UI sagt, dass HTTPS-Zertifikate nötig sind. Funnel setzt HTTPS ohnehin voraus. Ausnahme nur für lokale Entwicklung mit `PDC_ALLOW_LOCAL=1` (wie in Spec 007).
- **Anfrage einer fremden Website mit dem Cookie des Nutzers (CSRF)**: Zustandsändernde Anfragen (Text senden, Aufnahme, Auswahl, Abmelden, Login) aus fremder Herkunft werden abgelehnt, auch wenn ein Browser das Cookie doch mitschicken sollte.
- **Einbetten der Web-UI in eine fremde Seite**: wird verhindert.
- **Passwort-Änderung während offener Push-Verbindungen**: Alle Verbindungen werden getrennt; die UI zeigt die Anmeldeseite.
- **Server-Neustart**: Sitzungen bleiben gültig (gespeichert nur in nicht umkehrbarer Form), Sperren bleiben erhalten, damit ein Neustart keine Bremse aufhebt.
- **Sitzungslaufzeit geändert**: gilt für neue Sitzungen; bestehende behalten ihr Ablaufdatum, höchstens aber die neue Laufzeit ab jetzt.
- **Funnel wird am Tailscale-Admin-Panel oder per Policy entzogen**: Der öffentliche Eingang ist dann einfach nicht erreichbar; Tailnet und Server laufen weiter; `pocket-status` zeigt den Widerspruch beim nächsten Abruf.
- **Funnel auf einem Port, der Geräte-API oder interne Zone bedient**: Darf nie vorkommen; `setup-host.sh` prüft das wie in Spec 007, hält in diesem Fall den Dienst an und meldet es deutlich.
- **Bandbreite**: Funnel hat nicht einstellbare Bandbreitengrenzen; große Audio-Uploads können über den öffentlichen Eingang langsamer sein. Kein Fehlerfall, nur ein Hinweis.

## Requirements *(mandatory)*

### Functional Requirements

**Trennung der Zonen**

- **FR-001**: Der öffentliche Eingang (Funnel) DARF ausschließlich die Web-UI-Zone erreichen: Seiten der Web-UI, Login, Abmelden und die Endpunkte, die die Web-UI selbst nutzt.
- **FR-002**: Geräte-API und interne Zone (Karten-Endpunkt für `pocket-card`, Health) DÜRFEN über den öffentlichen Eingang nicht erreichbar sein, unabhängig von Sitzung, Token oder Kopfzeilen der Anfrage.
- **FR-003**: Die Trennung DARF NICHT allein auf Angaben beruhen, die ein Client selbst setzen kann. Ob eine Anfrage über den öffentlichen Eingang kam, MUSS der Server zuverlässig erkennen (z. B. eigener lokaler Eingang nur für Funnel oder eine von Tailscale gesetzte und vom Client nicht fälschbare Kennzeichnung); im Zweifel gilt eine Anfrage als öffentlich. Die Wahl trifft der Plan.
- **FR-004**: Der Server DARF weiterhin nur an 127.0.0.1/::1 lauschen; öffentlich erreichbar ist er nur über Funnel, im Tailnet nur über `tailscale serve`.
- **FR-005**: Die Tailnet-Einträge für Web-UI und Geräte-API MÜSSEN privat bleiben, wenn der öffentliche Eingang eingerichtet wird. Der öffentliche Eingang nutzt einen der von Funnel erlaubten Ports (443, 8443, 10000), der nichts außer der Web-UI-Zone bedient.
- **FR-006**: Alle Pfade, die nicht zur Web-UI-Zone gehören, MÜSSEN über den öffentlichen Eingang so beantwortet werden, als gäbe es sie nicht.

**Passwort**

- **FR-007**: Es MUSS genau ein Passwort für genau einen Nutzer geben.
- **FR-008**: Ein Befehl auf dem Server MUSS ein Zufallspasswort erzeugen können, standardmäßig 6 Wörter aus einer Wortliste (mindestens 2^12 Wörter je Position) oder wahlweise 24 Zufallszeichen, und es genau einmal anzeigen.
- **FR-009**: Gespeichert werden DARF nur ein Hash mit einem langsamen, gesalzenen Passwort-Hashverfahren (argon2id oder bcrypt) in `/etc/pocket-concierge/server.env` (nur für root lesbar). Das Passwort im Klartext DARF NIE in Dateien, Protokollen, Umgebungen anderer Prozesse, Inboxen oder im Repo stehen.
- **FR-010**: Ein selbst gewähltes Passwort MUSS mindestens 20 Zeichen lang sein, sonst lehnt der Befehl es ab.
- **FR-011**: Ein neuer Hash MUSS ohne weiteren Handgriff wirksam werden; der Befehl kümmert sich selbst darum.

**Bremse gegen Durchprobieren**

- **FR-012**: Je Quelle DÜRFEN höchstens 5 Fehlversuche pro Minute möglich sein; danach MUSS die Quelle gesperrt werden, zuerst für 1 Minute, bei jeder weiteren Sperre doppelt so lange, höchstens 24 Stunden. Ein erfolgreicher Login dieser Quelle setzt ihre Stufe zurück.
- **FR-013**: Zusätzlich MUSS eine Gesamtbremse die Fehlversuche über den öffentlichen Eingang auf höchstens 30 pro Minute begrenzen. Sie DARF nie länger als bis zum Ende der laufenden Minute greifen und DARF bestehende Sitzungen und den Login im Tailnet nicht betreffen.
- **FR-014**: Im Tailnet MUSS die Bremse je Tailscale-Konto bzw. Gerät gelten, getrennt vom öffentlichen Eingang.
- **FR-015**: Gesperrte Versuche MÜSSEN abgelehnt werden, ohne das Passwort zu prüfen; die Antwort DARF nichts über die Richtigkeit des Passworts verraten.
- **FR-016**: Jeder Fehlversuch und jede Sperre MÜSSEN protokolliert werden: Zeit, Eingang, Quelle, Sperrstufe. Das eingegebene Passwort, der Hash und Sitzungsgeheimnisse DÜRFEN NIE ins Protokoll.
- **FR-017**: Ein Befehl auf dem Server MUSS alle Sperren aufheben können.

**Sitzung und CSRF**

- **FR-018**: Nach erfolgreichem Login MUSS der Server eine Sitzung anlegen und ein Cookie mit HttpOnly, Secure und SameSite=Strict setzen, beschränkt auf genau die Adresse, unter der der Login stattfand.
- **FR-019**: Die Sitzungslaufzeit MUSS in `/etc/pocket-concierge/` einstellbar sein, Standard 30 Tage ab Login.
- **FR-020**: Sitzungen MÜSSEN serverseitig gültig sein und widerrufen werden können; der Server speichert Sitzungsgeheimnisse nur in nicht umkehrbarer Form. Sitzungen und Sperren MÜSSEN einen Neustart des Servers überstehen.
- **FR-021**: Beim Login MUSS eine neue Sitzungskennung entstehen; eine vorher vorhandene Kennung DARF NICHT weiterverwendet werden.
- **FR-022**: Zustandsändernde Anfragen der Web-UI-Zone (einschließlich Login und Abmelden) MÜSSEN gegen CSRF geschützt sein: Anfragen fremder Herkunft werden abgelehnt, zusätzlich zu SameSite=Strict.
- **FR-023**: Die Web-UI DARF nicht in fremde Seiten eingebettet werden können, und Antworten mit Inhalten DÜRFEN nicht in gemeinsamen Zwischenspeichern landen.
- **FR-024**: Die Web-UI MUSS „Abmelden“ anbieten; Abmelden beendet genau diese Sitzung serverseitig und löscht das Cookie.
- **FR-025**: Ein Befehl auf dem Server MUSS alle Sitzungen beenden; offene Push-Verbindungen dieser Sitzungen MÜSSEN innerhalb von 5 Sekunden getrennt werden.
- **FR-026**: „Passwort neu setzen“ MUSS alle Sitzungen beenden (wie FR-025).

**Tailnet**

- **FR-027**: Im Tailnet MUSS derselbe Passwort-Login gelten wie im öffentlichen Eingang.
- **FR-028**: Im Tailnet MUSS zusätzlich die Allowlist aus Spec 007 gelten (FR-027 bis FR-029 dort); fehlt die Identität oder passt sie nicht, gibt es 403, auch mit gültiger Sitzung.

**Sicherheits-Randfälle**

- **FR-029**: Im öffentlichen Eingang MÜSSEN Tailscale-Identity-Kopfzeilen ignoriert werden; sie DÜRFEN dort weder Login noch Allowlist ersetzen.
- **FR-030**: Kopfzeilen, die ein Client selbst setzt (Identität, Weiterleitung, Funnel-Kennzeichnung), DÜRFEN in keiner Zone etwas freischalten, was ohne sie verschlossen wäre.
- **FR-031**: Fehlt der Passwort-Hash oder ist er unlesbar, MUSS die Web-UI-Zone in beiden Eingängen gesperrt sein (fail-closed), mit Warnung beim Start und in `pocket-status`.
- **FR-032**: Die Web-UI-Zone DARF ohne Sitzung nichts außer Anmeldeseite und den dafür nötigen statischen Dateien ausliefern.
- **FR-033**: In der Web-UI ersetzt der Login die Eingabe des Geräte-Tokens aus Spec 007; die Geräte-API behält ihre Geräte-Tokens (Spec 004).

**Betrieb**

- **FR-034**: Der öffentliche Eingang MUSS ausdrücklich eingeschaltet werden (Konfiguration unter `/etc/pocket-concierge/`, Standard aus). `setup-host.sh` richtet ihn idempotent ein, wenn er eingeschaltet ist, HTTPS-Zertifikate aktiv sind, Funnel für den Knoten erlaubt ist und ein Hash existiert; sonst richtet es nichts Öffentliches ein und nennt, was fehlt. Ist er ausgeschaltet, entfernt es einen vorhandenen öffentlichen Eingang.
- **FR-035**: `setup-host.sh` MUSS weiterhin prüfen, dass Funnel nur auf den Web-UI-Eingang zeigt (Schutzprüfung aus Spec 007, FR-026 dort, angepasst), und sonst den Dienst anhalten und es deutlich melden.
- **FR-036**: `pocket-status` MUSS zeigen: öffentlicher Zugang aktiv oder nicht, Passwort gesetzt oder nicht, Zahl aktiver Sitzungen, aktive Sperren und ob die Gesamtbremse in der letzten Stunde gegriffen hat.
- **FR-037**: Alles MUSS lokal ohne echten Server, ohne Tailscale und ohne Internet testbar sein, mit Attrappen für `tailscale` und `systemctl` und einer simulierbaren Uhr (Prinzip V).
- **FR-038**: Im Repo DÜRFEN keine Passwörter, Hashes, Sitzungen, Hostnamen, Tailnet-Namen oder Adressen stehen (Prinzip I); Beispiele nutzen Platzhalter.

### Key Entities

- **Passwort-Hash**: Einziger gespeicherter Nachweis des Passworts; liegt in `server.env`, nur für root lesbar.
- **Sitzung**: Anmeldung eines Browsers an genau einer Adresse (öffentlich oder Tailnet); Erstellzeit, Ablaufzeit, zuletzt genutzt, Eingang; gespeichert nur in nicht umkehrbarer Form; einzeln (Abmelden) oder gesamt widerrufbar.
- **Quelle**: Wovon Fehlversuche gezählt werden; im öffentlichen Eingang die von Tailscale gemeldete Absenderadresse, im Tailnet Konto bzw. Gerät.
- **Sperre**: Zustand einer Quelle mit Stufe und Ablaufzeit; dazu die Gesamtbremse für den öffentlichen Eingang.
- **Eingang**: Öffentlich (Funnel) oder Tailnet (Serve); bestimmt, welche Zonen erreichbar sind und ob die Allowlist gilt.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Der Nutzer meldet sich am Mac ohne Tailscale in unter 30 Sekunden an (Passwort aus dem Passwort-Manager) und kann danach 30 Tage ohne erneuten Login arbeiten.
- **SC-002**: In 100 % der Zugriffstests über den öffentlichen Eingang (alle Pfade der Geräte-API und der internen Zone, mit und ohne Sitzung, mit gefälschten Kopfzeilen) wird kein Endpunkt außerhalb der Web-UI-Zone erreicht.
- **SC-003**: In 100 % der Tests ohne Passwort-Hash gibt es keinen Login und keine Inhalte der Web-UI.
- **SC-004**: Eine einzelne Quelle schafft höchstens 5 Fehlversuche pro Minute und nach der ersten Sperrstufe höchstens 100 Fehlversuche pro Tag; über alle Quellen zusammen höchstens 30 pro Minute.
- **SC-005**: Während einer Gesamtbremse oder einer Sperre fremder Quellen funktionieren bestehende Sitzungen und der Login im Tailnet in 100 % der Tests.
- **SC-006**: Nach „alle Sitzungen beenden“ oder „Passwort neu setzen“ wird jede alte Sitzung bei der nächsten Anfrage abgelehnt; offene Push-Verbindungen sind nach höchstens 5 Sekunden getrennt.
- **SC-007**: In Protokollen, `pocket-status`, Inboxen und Repo findet eine Suche nach dem Testpasswort und dem Hash 0 Treffer.
- **SC-008**: Ein zweiter Lauf von `setup-host.sh` ändert nichts an Funnel, Serve, Hash und Sitzungen.

## Assumptions

- **Tailscale-Doku, geprüft am 2026-11-28**:
  - Funnel (https://tailscale.com/kb/1223/funnel): braucht Tailscale ab 1.38.3, MagicDNS, aktivierte HTTPS-Zertifikate und das Knotenattribut `funnel` in der Tailnet-Policy, z. B. `"nodeAttrs": [{"target": ["autogroup:member"], "attr": ["funnel"]}]` (Ziel kann auf den Nutzer oder den Knoten eingeschränkt werden). Funnel lauscht nur auf den Ports **443, 8443 und 10000**, nur über TLS, nur unter dem DNS-Namen des Tailnets, mit nicht einstellbaren Bandbreitengrenzen. Die Relays entschlüsseln nicht; TLS endet auf dem Knoten, der die entschlüsselte Anfrage an den lokalen Dienst weitergibt. Derselbe Port kann nicht gleichzeitig für Serve und Funnel genutzt werden.
  - Serve (https://tailscale.com/kb/1312/serve): setzt `Tailscale-User-Login`, `Tailscale-User-Name` und `Tailscale-User-Profile-Pic` für Tailnet-Verkehr, nicht für getaggte Geräte; „Funnel traffic, which is publicly available, does not include identity headers.“ Gleichnamige Kopfzeilen eingehender Anfragen werden entfernt. Empfehlung: Backend nur an localhost binden. Ein Port ist entweder ganz privat (zuletzt `serve`) oder ganz öffentlich (zuletzt `funnel`).
  - CLI (https://tailscale.com/kb/1311/tailscale-funnel, https://tailscale.com/kb/1242/tailscale-serve): `--https=<port>`, `--set-path=<pfad>`, `--bg`, Abschalten mit `off`, Zustand mit `tailscale funnel status --json`.
  - Quellcode des Proxys (https://github.com/tailscale/tailscale/blob/main/ipn/ipnlocal/serve.go, nicht in der KB dokumentiert): Für Funnel-Verkehr setzt Tailscale `Tailscale-Funnel-Request: ?1` und keine Nutzer-Kopfzeilen; vom Client mitgeschickte `Tailscale-User-*`, `Tailscale-Funnel-Request` und `Tailscale-Headers-Info` werden in allen Schreibweisen entfernt. `X-Forwarded-For` wird mit der Absenderadresse überschrieben. Da das nicht in der offiziellen Doku steht, darf sich die Trennung der Zonen nicht allein darauf stützen (FR-003); ob die Absenderadresse bei Funnel die echte öffentliche Adresse ist, prüft der Plan, sonst greift der Rückfall aus den Edge Cases (eine gemeinsame Quelle plus Gesamtbremse).
  - HTTPS (https://tailscale.com/kb/1153/enabling-https): Zertifikate stehen in öffentlichen Certificate-Transparency-Logs, einschließlich des vollständigen DNS-Namens des Geräts. Der Gerätename darf also nichts Persönliches enthalten. Mit Funnel ist die Adresse zusätzlich öffentlich erreichbar; mit Scans und Login-Versuchen ist zu rechnen.
- **Stärke des Passworts**: 6 zufällige Wörter aus einer Liste von 7776 Wörtern ergeben rund 77 Bit, 24 Zufallszeichen aus 62 Zeichen rund 143 Bit. Zusammen mit FR-012 und FR-013 ist Durchprobieren aussichtslos; die Bremse schützt vor allem vor Last und Lärm im Protokoll.
- **Sitzungslaufzeit** fest ab Login (kein Verlängern bei Nutzung), damit ein gestohlenes Cookie spätestens nach der Laufzeit wertlos ist.
- **Ein Cookie je Adresse**: Öffentliche und Tailnet-Adresse haben getrennte Sitzungen; das ist gewollt und einfach.
- **Zugang zum Befehl**: `pocket-web-password` läuft mit Root-Rechten über `sudo`, so wie `pocket-update`. Der Concierge darf ihn nur auf ausdrücklichen Wunsch des Nutzers ausführen und gibt das neue Passwort nur direkt an den Nutzer weiter, nie in eine Inbox oder Datei.
- **Abhängigkeit zu Spec 007**: Diese Spec baut auf der Web-UI, dem Dienst `pocket-server`, `setup-host.sh` und der Allowlist aus Spec 007 auf und wird nach deren Umsetzung geplant.
- **Abhängigkeit zu Spec 004**: Geräte-Registry und Geräte-Tokens bleiben für die Geräte-API zuständig. Der Kopplungscode aus Spec 004 (FR-004 dort) setzt ein angemeldetes Dashboard voraus; diese Spec liefert diese Anmeldung, baut den Kopplungscode aber nicht.

## Nicht Teil des Vorhabens

- **Passkey** (WebAuthn mit Touch ID oder Face ID): Ausblick für einen späteren Schritt, etwa als zweiter Faktor oder Ersatz für das Passwort nach dem ersten Login. Die Sitzungslogik dieser Spec soll so gebaut sein, dass ein Passkey später nur eine weitere Anmeldeart ist.
- **OAuth** oder andere Identitätsanbieter.
- Mehrere Nutzer, Rollen oder Rechte innerhalb der Web-UI.
- Öffentlicher Zugang zur Geräte-API (Playdate, G1, E-Ink).
- Eigener Reverse Proxy oder eigene Domain statt Funnel.
- Passwort-Zurücksetzen über die Web-UI oder per E-Mail; Neusetzen geht nur auf dem Server.

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert |
| --- | --- |
| 3 Kontextabgrenzung | Tailscale Funnel als öffentlicher Eingang; Browser ohne Tailscale als neuer Nachbar |
| 5 Bausteinsicht | Server: Zonen Web-UI, Geräte-API, Intern; Bausteine Login, Sitzungen, Bremse; Befehl `pocket-web-password` |
| 6 Laufzeitsicht | Neues Szenario „Login über den öffentlichen Eingang mit Sperre und Gesamtbremse“; Web-UI-Szenarien mit Sitzung statt Geräte-Token |
| 7 Verteilungssicht | Zwei Eingänge: Funnel (öffentlich, nur Web-UI, Port 443/8443/10000) und Serve (Tailnet); Server weiterhin nur an 127.0.0.1 |
| 8 Querschnittliche Konzepte | Sicherheit: Passwort-Hash, Sitzungs-Cookie, CSRF, Bremse, fail-closed, Umgang mit Identity-Headern; „POC nur im LAN“ ersetzen |
| 9 Architekturentscheidungen | ADR 20 präzisieren; neue ADR „Web-UI öffentlich über Funnel mit Passwort-Login, nur die Web-UI“; Passkey als späterer Schritt |
| 11 Risiken | Öffentlich erreichbarer Login (Scans, Durchprobieren), DNS-Name in CT-Logs, Abhängigkeit von nicht dokumentiertem Header-Verhalten, Sperre des Nutzers in geteiltem Netz |
| 12 Meilensteine | Meilenstein 2 (Web-UI): Teilschritt „Zugang von außen“ |
| 13 Offene Fragen | Passkey als nächster Schritt; ob die Absenderadresse bei Funnel verlässlich ist (bis zur Klärung im Plan) |
