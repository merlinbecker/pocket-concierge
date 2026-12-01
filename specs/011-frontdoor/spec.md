# Feature Specification: Frontdoor für mehrere Webseiten mit gemeinsamem Login

> **Status:** umgesetzt · Stand 2026-12-01  
> Die Frontdoor mit Unterpfaden und gemeinsamer Anmeldung gilt. Angemeldet wird nur über GitHub ([Spec 015](../015-frontdoor-github-login/spec.md)), das Passwort entfällt (ADR 50); Zonen aus Spec 018.

**Feature Branch**: `main` (kein eigener Branch, wie Spec 007 bis 010)

**Created**: 2026-11-29

**Status**: Umgesetzt (2026-11-29); im Betrieb zu prüfen: Frontdoor im Tailnet und über Funnel, erste Seite einer Rolle

**Input**: Wunsch des Nutzers: „Wir haben eine neue Rolle, und die hat auch eine Webseite. Das heißt, wir brauchen eine Art Frontdoor, über die wir mehrere Webseiten über Unterpfade erreichen können. Denk dir so ein Frontdoor-Konstrukt aus und stelle sicher, dass alle Webseiten über ein Passwort geschützt erreichbar sind, weil wir später vom ganzen Internet aus zugreifen wollen und nicht nur über Tailscale. Die Spec von damals musst du gegebenenfalls erweitern.“

## Überblick

Bisher gibt es genau eine Webseite: die Web-UI des Concierge (Spec 007, 008, 010). Sie ist im Tailnet über `tailscale serve` und auf Wunsch öffentlich über Tailscale Funnel erreichbar und mit Passwort geschützt. Künftig können Rollen bzw. Projekte eigene Webseiten bereitstellen, etwa den Build-Ordner einer Web-App oder einen kleinen lokalen Dienst.

Diese Spec führt eine **Frontdoor** ein: einen einzigen Eingang für Tailnet und Internet. Dahinter liegen mehrere Seiten unter Unterpfaden derselben Adresse. Ein gemeinsamer Login (Single Sign-on) schützt alle Seiten: einmal anmelden, alle Seiten nutzen, einmal abmelden, überall abgemeldet. Der Login ist derselbe wie in Spec 008 (Passwort, Sitzung, Bremse, CSRF); Spec 008 bekommt dazu einen Nachtrag.

| Pfad | Was | Schutz |
| --- | --- | --- |
| `/` | Startseite mit der Liste der Seiten | Sitzung |
| `/login` | gemeinsame Anmeldeseite | offen |
| `/concierge/` | die bestehende Web-UI | Sitzung |
| `/<name>/` | weitere Seiten per Konfiguration (statisches Verzeichnis oder lokaler Dienst) | Sitzung |
| Geräte-API (`/rec`, `/task-text`, `/interaction`, `/inbox`, `/events`, `/assets`) | Geräte wie der Playdate | nur Tailnet, Geräte-Token (unverändert) |
| `/internal/*`, `/health` | nur der Host selbst | nie über die Frontdoor |

## Clarifications

### Session 2026-11-29 (Vorgaben der koordinierenden Bau-Rolle, nicht neu zu fragen)

- Ein Eingang oder mehrere? → **Eine Frontdoor als einziger Eingang** für Tailnet (`tailscale serve`) und Internet (Funnel). `tailscale serve` und Funnel zeigen nur noch auf die Frontdoor.
- Wie werden Seiten erreicht? → Über **Unterpfade**: `/` Startseite, `/concierge/` Web-UI (Umzug von `/` bzw. `/web/`, alte Pfade leiten weiter), weitere Seiten unter `/<name>/`.
- Welche Arten von Seiten? → **Statisches Verzeichnis** (nur lesend, ohne Verzeichnisliste, ohne Dotfiles, optional mit Rückfall auf `index.html` für Single-Page-Apps) oder **lokaler Dienst** (`http://127.0.0.1:PORT`, auch mit Server-Sent Events und WebSocket).
- Wie werden Seiten angemeldet? → Je Seite eine Datei unter `/etc/pocket-concierge/sites.d/<name>.conf` (Name, Typ, Ziel, Titel, Zone) und ein Hilfsprogramm `pocket-site` (add, list, remove, check), das nur root ausführt. Die Frontdoor-Konfiguration entsteht daraus idempotent.
- Wie wird angemeldet? → **Ein gemeinsamer Login** auf Basis von Spec 008: dieselbe Passwortanmeldung, ein Sitzungs-Cookie für die ganze Frontdoor, Anmeldeseite `/login`, Abmelden gilt für alle Seiten. Jede Anfrage an eine Seite wird vor der Weiterleitung geprüft (fail-closed).
- Unterschied Internet und Tailnet? → Im Internet gilt nur Passwort plus Sitzung, im Tailnet zusätzlich die Allowlist wie in Spec 008. Die Zone hängt am Eingang (Listener), nicht an Kopfzeilen.
- Welche Seiten sind öffentlich? → Je Seite einstellbar: `public` (Internet und Tailnet) oder `tailnet-only`. Die Web-UI ist wie bisher in beiden Zonen erreichbar.
- Interne Endpunkte? → `/internal/*` und `/health` sind über die Frontdoor nie erreichbar; die Geräte-API höchstens im Tailnet, wie bisher.
- Technik? → Entscheidet der Plan (nginx, Caddy oder eine Python-Lösung); Vorschlag der koordinierenden Rolle: nginx mit `auth_request`.

### Session 2026-11-29, Nachtrag (Anforderungen der ersten statischen Seite, generisch)

- Wie wird ein Build-Ordner abgebildet? → **Ohne Präfix-Entfernen**: Die App ist für den Unterpfad gebaut (bei Vite `base: "/<name>/"`), `/<name>/assets/x.js` ist `<ordner>/assets/x.js`.
- SPA-Rückfall? → **Optional je Seite**; ohne Rückfall gibt es `index.html` nur für `/<name>/` selbst, sonst nur vorhandene Dateien (404).
- Zwischenspeicher? → Inhalte sind privat: **alle** Antworten statischer Seiten tragen `Cache-Control: private, no-cache`, `index.html` (und `/<name>/`) `no-store`. Keine Ausnahme ohne Login, auch nicht für Assets.
- Neu-Build? → Die Rolle ersetzt den Ordner jederzeit; die Frontdoor liefert ohne Reload den neuen Stand (kein Datei-Cache im Server).
- WebSocket? → Für statische Seiten nicht nötig; für lokale Dienste weiter unterstützt.

### Annahmen dieser Spec (vom Plan zu bestätigen)

- **Pfad = Name**: Eine Seite heißt wie ihr Unterpfad. `name=app` bedeutet `/app/`. Ein eigener Pfad neben dem Namen brächte nur eine zweite Stelle für Konflikte.
- **Standardzone `public`**: Alle Seiten sind ohnehin nur mit Passwort erreichbar; der Nutzer will ausdrücklich aus dem Internet zugreifen. Öffentlich wird eine Seite trotzdem nur, wenn der öffentliche Eingang (Funnel, Spec 008) eingeschaltet ist. Wer eine Seite nur im Tailnet will, wählt `tailnet-only`.
- **Erlaubte Wurzel für statische Seiten**: das Home des Pocket-Benutzers, ohne versteckte Ordner (Name mit Punkt) auf dem Weg dorthin; einstellbar auf dem Host.
- **Eine Herkunft für alle Seiten**: Alle Seiten teilen sich Adresse und Login. Eine Seite kann deshalb im Browser auf die anderen zugreifen (gleiche Herkunft). Seiten werden nur von Rollen dieser Instanz angemeldet und gelten als vertrauenswürdig; das ist ein Risiko, kein Fehler (siehe Risiken in arc42).
- **Lokale Dienste bekommen das Sitzungs-Cookie nicht**: Die Frontdoor entfernt ihre eigenen Cookies aus Anfragen an lokale Dienste.
- **Ein Cookie je Zone bleibt**: Wie in Spec 008 haben Tailnet und Internet getrennte Sitzungen (gleicher Name des Knotens, andere Ports). Innerhalb einer Zone gilt eine Sitzung für alle Seiten.
- **Geräte-API bleibt an der Wurzel**: Der Playdate und andere Geräte nutzen weiter dieselben Pfade ohne Präfix im Tailnet; sie brauchen kein Update.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Einmal anmelden, alle Seiten nutzen (Priority: P1)

Der Nutzer öffnet die Adresse der Frontdoor (im Tailnet oder öffentlich). Ohne Sitzung landet er auf `/login`, meldet sich mit dem Passwort aus Spec 008 an und sieht auf `/` die Liste der Seiten: die Web-UI des Concierge und die Webseiten der Rollen. Ein Klick öffnet die Seite unter ihrem Unterpfad, ohne zweiten Login. Ruft er eine Seite direkt auf (Lesezeichen), kommt er nach dem Login genau dorthin zurück.

**Why this priority**: Das ist der Kern des Wunsches: mehrere Webseiten hinter einem Passwort.

**Independent Test**: Frontdoor mit einer statischen Testseite und einem Test-Dienst: ohne Sitzung führen `/`, `/concierge/` und `/testseite/` zur Anmeldung; nach dem Login liefern alle drei Inhalte; die Startseite listet alle Seiten.

**Acceptance Scenarios**:

1. **Given** keine Sitzung, **When** der Nutzer `/testseite/` aufruft, **Then** wird er zu `/login` geleitet und nach dem Login zurück zu `/testseite/`.
2. **Given** eine Sitzung, **When** der Nutzer `/`, `/concierge/` und `/testseite/` öffnet, **Then** sieht er die Inhalte ohne weitere Anmeldung.
3. **Given** eine Sitzung, **When** der Nutzer auf einer Seite abmeldet, **Then** führen alle Seiten wieder zur Anmeldung.
4. **Given** keine Sitzung, **When** ein Skript einer Seite Daten abruft (keine Seitennavigation), **Then** bekommt es 401 statt einer Weiterleitung, damit die Seite das erkennen kann.
5. **Given** die Startseite, **When** der Nutzer sie über das Internet öffnet, **Then** listet sie nur die öffentlichen Seiten; im Tailnet alle.

---

### User Story 2 - Eine Rolle meldet ihre Webseite an (Priority: P1)

Eine Rolle hat eine statische Web-App gebaut (z. B. ein Build-Ordner `dist/` in ihrem Arbeitsverzeichnis) oder betreibt einen kleinen Dienst auf `127.0.0.1:PORT`. Sie bittet den Concierge bzw. den Nutzer, die Seite anzumelden. Mit `sudo pocket-site add <name> --static <ordner>` bzw. `--upstream http://127.0.0.1:PORT` ist die Seite sofort unter `/<name>/` erreichbar, geschützt durch den gemeinsamen Login.

**Why this priority**: Ohne Anmeldung keine weiteren Seiten.

**Independent Test**: `pocket-site` mit Attrappen für `systemctl` und `nginx` in einem Testverzeichnis: `add` legt die Datei an, erzeugt die Konfiguration, prüft sie und lädt die Frontdoor neu; `list` zeigt die Seite; `remove` entfernt sie; ungültige Angaben werden abgelehnt, ohne etwas zu ändern.

**Acceptance Scenarios**:

1. **Given** ein Build-Ordner im Home des Pocket-Benutzers, **When** root `pocket-site add app --static <ordner> --title "App"` ausführt, **Then** ist die Seite nach wenigen Sekunden unter `/app/` erreichbar und steht auf der Startseite.
2. **Given** ein Dienst auf `127.0.0.1:5173`, **When** root `pocket-site add dienst --upstream http://127.0.0.1:5173` ausführt, **Then** leitet die Frontdoor `/dienst/` dorthin weiter, auch Server-Sent Events und WebSocket.
3. **Given** eine angemeldete Seite, **When** root `pocket-site remove app` ausführt, **Then** ist `/app/` nicht mehr erreichbar (404) und verschwindet von der Startseite.
4. **Given** ungültige Angaben (Name mit Großbuchstaben, Punkt oder Schrägstrich, reservierter Name wie `concierge`, Ziel außerhalb der erlaubten Wurzel, Ziel in einem versteckten Ordner, fremder Rechner als Dienst, Port des Servers), **When** `pocket-site add` läuft, **Then** lehnt es mit verständlicher Meldung ab und ändert nichts.
5. **Given** kein root, **When** jemand `pocket-site add` aufruft, **Then** bricht es mit Hinweis auf `sudo` ab.
6. **Given** eine angemeldete Seite, **When** `pocket-site check` läuft, **Then** meldet es, ob alle Seiten gültig sind und die erzeugte Konfiguration die Prüfung besteht, ohne etwas zu ändern.

---

### User Story 3 - Nichts Internes wird öffentlich (Priority: P1)

Über den öffentlichen Eingang sind nur Login, Startseite, Web-UI und die öffentlichen Seiten erreichbar. Geräte-API, `/internal/*`, `/health`, die interne Prüfstelle der Frontdoor und Seiten mit Zone `tailnet-only` sind von außen nicht vorhanden, auch nicht mit Sitzung oder selbst gesetzten Kopfzeilen.

**Why this priority**: Mit mehreren Seiten wächst die Angriffsfläche; die Zonentrennung aus Spec 008 muss bleiben.

**Independent Test**: Anfragen an den öffentlichen Eingang mit allen internen und Geräte-Pfaden, mit gefälschtem `Tailscale-User-Login` und gefälschter Zonen-Kopfzeile: alle 404 bzw. ohne Sitzung 401.

**Acceptance Scenarios**:

1. **Given** der öffentliche Eingang, **When** jemand `/internal/cards`, `/health`, `/inbox` oder `/task-text` aufruft, **Then** ist die Antwort 404.
2. **Given** eine Seite mit Zone `tailnet-only`, **When** sie über den öffentlichen Eingang aufgerufen wird, **Then** ist die Antwort 404, auch mit Sitzung.
3. **Given** eine Anfrage mit selbst gesetzter Zonen-Kopfzeile oder `Tailscale-User-Login`, **When** sie über den öffentlichen Eingang kommt, **Then** ändert das nichts (Zone bleibt öffentlich, keine Identität).
4. **Given** ein Pfad mit `..`, kodierten Punkten, Dotfiles (`/.git/…`, `/.env`) oder einem Symlink nach draußen, **When** er an eine statische Seite geht, **Then** liefert die Frontdoor nichts außerhalb des Build-Ordners und keine Dotfiles (404).
5. **Given** ein lokaler Dienst hinter der Frontdoor, **When** der Browser mit Sitzung eine Anfrage schickt, **Then** bekommt der Dienst das Sitzungs-Cookie nicht.

---

### User Story 4 - Die Web-UI zieht nach `/concierge/` um (Priority: P2)

Die bestehende Web-UI liegt künftig unter `/concierge/`. Alte Lesezeichen (`/`, `/index.html`, `/login.html`, `/web/…`) führen weiter zum Ziel. Login, Push, Aufnahme, Karten und Grafiken (Spec 010) funktionieren wie bisher.

**Why this priority**: Nötig für die Unterpfade, aber für den Nutzer fast unsichtbar.

**Independent Test**: Bestehende Tests aus Spec 007, 008 und 010 laufen mit den neuen Pfaden grün; alte Pfade antworten mit einer Weiterleitung.

**Acceptance Scenarios**:

1. **Given** eine Sitzung, **When** der Nutzer `/concierge/` öffnet, **Then** funktioniert die Web-UI wie bisher (Text, Aufnahme, Push, Karten, Grafiken, Abmelden).
2. **Given** ein altes Lesezeichen `/index.html` oder `/web/gfx/…`, **When** es aufgerufen wird, **Then** leitet der Server auf den neuen Pfad weiter.
3. **Given** der Playdate im Tailnet, **When** er die Geräte-API wie bisher nutzt, **Then** funktioniert sie unverändert.

---

### User Story 5 - Einrichtung und Überblick auf dem Host (Priority: P2)

`sudo pocket-update` installiert und konfiguriert die Frontdoor idempotent, richtet `tailscale serve` und (wenn eingeschaltet) Funnel auf die Frontdoor aus und behält bei einer fehlerhaften Konfiguration die alte. `pocket-status` zeigt, ob die Frontdoor läuft, welche Seiten angemeldet sind und in welcher Zone.

**Why this priority**: Betrieb und Kontrolle.

**Independent Test**: Konfiguration aus Beispiel-Seiten erzeugen und mit `nginx -t` prüfen; mit einer kaputten Seite bleibt die alte Konfiguration aktiv.

**Acceptance Scenarios**:

1. **Given** ein frischer Host, **When** `setup-host.sh` läuft, **Then** läuft die Frontdoor, `tailscale serve` zeigt auf sie, und ein zweiter Lauf ändert nichts.
2. **Given** eine ungültige Seite in `sites.d`, **When** `setup-host.sh` läuft, **Then** wird sie übersprungen und gemeldet, die übrigen Seiten bleiben erreichbar.
3. **Given** eine erzeugte Konfiguration, die die Prüfung nicht besteht, **When** `setup-host.sh` oder `pocket-site` sie anwenden wollen, **Then** bleibt die alte Konfiguration aktiv, und es gibt eine deutliche Warnung.
4. **Given** Funnel eingeschaltet und ein Passwort gesetzt, **When** `setup-host.sh` läuft, **Then** zeigt Funnel nur auf den öffentlichen Eingang der Frontdoor.
5. **Given** eine laufende Frontdoor, **When** jemand `pocket-status` aufruft, **Then** sieht er „Frontdoor: aktiv“ und je Seite Name, Typ und Zone.

### Edge Cases

- **Passwort-Hash fehlt**: fail-closed wie in Spec 008. Keine Seite ist ohne Sitzung erreichbar, `/login` meldet „Zugang nicht eingerichtet“.
- **pocket-server läuft nicht**: Die Frontdoor kann keine Sitzung prüfen und lehnt jede Anfrage an eine Seite ab (Fehler statt Inhalt).
- **Frontdoor lässt sich nicht starten** (Paket fehlt, Konfiguration kaputt, erster Lauf): `tailscale serve` und Funnel zeigen dann wie bisher direkt auf pocket-server; die Web-UI bleibt erreichbar, weitere Seiten nicht. `setup-host.sh` und `pocket-status` melden das.
- **Build-Ordner fehlt oder ist leer** (Rolle baut gerade): Die Seite antwortet mit 404; `pocket-site check` meldet es. Fehlt der Ordner beim Erzeugen der Konfiguration, wird die Seite übersprungen.
- **Symlinks**: Ein Symlink im Ziel selbst wird aufgelöst und muss unterhalb der erlaubten Wurzel liegen; Symlinks innerhalb des Build-Ordners folgt die Frontdoor nicht.
- **Lokaler Dienst antwortet nicht**: 502 für diese Seite, die übrigen Seiten laufen weiter.
- **Name schon vergeben**: `pocket-site add` lehnt ab; Ersetzen nur mit ausdrücklichem `--replace`.
- **Reservierte Namen**: `concierge`, `login`, `logout`, `auth`, `api`, `web`, `internal`, `health`, die Pfade der Geräte-API und weitere interne Namen.
- **Mutierende Anfragen an lokale Dienste** (POST usw.): Nur aus derselben Herkunft (CSRF-Schutz wie Spec 008, über `Sec-Fetch-Site` und `Origin`).
- **Weiterleitung nach dem Login**: Nur auf Pfade derselben Adresse, nie auf fremde Seiten (kein offener Redirect).
- **Einbetten in fremde Seiten**: für alle Seiten verhindert.
- **Große Antworten, lange Verbindungen**: SSE und WebSocket werden nicht gepuffert und nicht nach kurzer Zeit getrennt.

## Requirements *(mandatory)*

### Functional Requirements

**Frontdoor und Pfade**

- **FR-001**: Es MUSS genau einen Eingang je Zone geben, die Frontdoor: einen für das Tailnet (Ziel von `tailscale serve`) und einen öffentlichen (Ziel von Funnel). Beide lauschen nur an 127.0.0.1.
- **FR-002**: Die Zone einer Anfrage MUSS am Eingang hängen, an dem sie ankam, nicht an Kopfzeilen. Die Frontdoor gibt die Zone in einer eigenen Kopfzeile an die Seiten weiter und überschreibt dabei eine gleichnamige Kopfzeile von außen.
- **FR-003**: `/` MUSS nach dem Login eine Startseite mit den Seiten der Zone zeigen (Titel und Link). `/login` MUSS die gemeinsame Anmeldeseite sein.
- **FR-004**: Die Web-UI MUSS unter `/concierge/` liegen; alle Pfade der UI sind relativ bzw. auf diesen Unterpfad bezogen. Alte Pfade (`/index.html`, `/login.html`, `/web/…` und die statischen Dateien der UI an der Wurzel) MÜSSEN auf die neuen weiterleiten.
- **FR-005**: Weitere Seiten MÜSSEN unter `/<name>/` liegen; `/<name>` ohne Schrägstrich leitet auf `/<name>/` weiter.
- **FR-006**: Eine statische Seite MUSS nur lesend sein (nur GET und HEAD), DARF keine Verzeichnislisten und keine Dotfiles ausliefern, DARF Symlinks innerhalb des Ordners nicht folgen und KANN unbekannte Pfade mit `index.html` beantworten (Single-Page-App, je Seite abschaltbar, Standard an). Ohne Rückfall gibt es `index.html` nur für `/<name>/`. Der Pfad unter `/<name>/` entspricht dem Pfad im Ordner (kein Präfix-Entfernen).
- **FR-006a**: Alle Antworten statischer Seiten MÜSSEN `Cache-Control: private, no-cache` tragen, `index.html` und `/<name>/` `no-store`; Antworten ohne Sitzung (Anmeldung, 401) `no-store`. Ein Neu-Build des Ordners MUSS ohne Neuladen der Frontdoor sichtbar sein.
- **FR-007**: Ein lokaler Dienst MUSS als `http://127.0.0.1:PORT` (oder `http://[::1]:PORT`) angegeben werden; die Frontdoor leitet unter `/<name>/` dorthin weiter, ohne Puffern, mit Unterstützung für SSE und WebSocket und mit langen Zeitlimits. Optional entfernt sie das Präfix `/<name>`.
- **FR-008**: Die Geräte-API MUSS im Tailnet unter den bisherigen Pfaden erreichbar bleiben (Geräte-Token, Allowlist); im öffentlichen Eingang DARF sie nicht erreichbar sein.
- **FR-009**: `/internal/*`, `/health` und die interne Prüfstelle der Frontdoor DÜRFEN über keinen Eingang der Frontdoor erreichbar sein.

**Login und Schutz**

- **FR-010**: Alle Seiten MÜSSEN durch den gemeinsamen Login aus Spec 008 geschützt sein. Jede Anfrage an eine Seite MUSS vor der Auslieferung bzw. Weiterleitung geprüft werden; ist die Prüfung nicht möglich, wird abgelehnt (fail-closed).
- **FR-011**: Ein Login MUSS für alle Seiten der Zone gelten (ein Cookie mit `Path=/`), Abmelden MUSS für alle Seiten der Zone gelten.
- **FR-012**: Im öffentlichen Eingang MÜSSEN Passwort und Sitzung genügen; im Tailnet MUSS zusätzlich die Allowlist gelten (403 sonst), wie in Spec 008.
- **FR-013**: Ohne Sitzung MÜSSEN Seitenaufrufe (Navigation) zu `/login` weiterleiten und danach zum ursprünglichen Pfad zurückführen; andere Anfragen bekommen 401. Die Rückleitung DARF nur auf Pfade derselben Adresse zeigen.
- **FR-014**: Verändernde Anfragen (alles außer GET, HEAD, OPTIONS) an lokale Dienste MÜSSEN aus derselben Herkunft kommen (`Sec-Fetch-Site`, `Origin`), sonst 403.
- **FR-015**: Lokale Dienste DÜRFEN die Sitzungs-Cookies der Frontdoor nicht erhalten. Im öffentlichen Eingang DÜRFEN sie keine Tailscale-Identität erhalten.
- **FR-016**: Die Frontdoor MUSS Sicherheits-Kopfzeilen setzen: `X-Content-Type-Options: nosniff`, `Referrer-Policy`, Schutz gegen Einbetten (`frame-ancestors`/`X-Frame-Options`) und im öffentlichen Eingang HSTS.
- **FR-017**: Protokolle der Frontdoor DÜRFEN keine Cookies, Passwörter, Query-Strings oder Kopfzeilen mit Geheimnissen enthalten.
- **FR-018**: Seiten mit Zone `tailnet-only` DÜRFEN im öffentlichen Eingang nicht vorhanden sein (404) und erscheinen dort nicht auf der Startseite.

**Konfiguration**

- **FR-019**: Seiten MÜSSEN in `/etc/pocket-concierge/sites.d/<name>.conf` beschrieben werden: Name, Typ (`static` oder `upstream`), Ziel, Titel, Zone (`public` oder `tailnet-only`, Standard `public`), für statische Seiten der SPA-Rückfall, für Dienste das Entfernen des Präfixes.
- **FR-020**: Namen MÜSSEN `[a-z0-9-]` sein (1 bis 32 Zeichen, nicht mit `-` beginnend oder endend), der Dateiname MUSS dem Namen entsprechen, reservierte Namen sind verboten.
- **FR-021**: Ziele statischer Seiten MÜSSEN nach Auflösen aller Symlinks ein Verzeichnis unterhalb der erlaubten Wurzel sein (Standard: Home des Pocket-Benutzers), DÜRFEN die Wurzel selbst nicht sein und DÜRFEN keinen versteckten Ordner auf dem Weg haben. Zeichen, die die Konfiguration verfälschen könnten, sind verboten.
- **FR-022**: Ziele lokaler Dienste DÜRFEN nur `127.0.0.1` bzw. `::1` mit einem Port von 1024 bis 65535 sein und DÜRFEN keine Ports von pocket-server oder der Frontdoor nutzen.
- **FR-023**: `pocket-site` MUSS `add`, `list`, `remove` und `check` bieten, nur als root laufen, ungültige Angaben ablehnen, ohne etwas zu ändern, und Änderungen sofort wirksam machen.
- **FR-024**: Die Frontdoor-Konfiguration MUSS vor dem Übernehmen geprüft werden; besteht sie die Prüfung nicht, bleibt die alte aktiv, mit Warnung.
- **FR-025**: Ungültige Seiten-Dateien MÜSSEN beim Erzeugen übersprungen und gemeldet werden; sie DÜRFEN die übrigen Seiten nicht verhindern.

**Host und Betrieb**

- **FR-026**: `setup-host.sh` MUSS die Frontdoor idempotent installieren und einrichten (Paket, Konfiguration, Dienst, Abhängigkeit zu pocket-server) und `tailscale serve` und Funnel auf die Frontdoor ausrichten. Die Regeln für Funnel aus Spec 008 bleiben: standardmäßig aus, nur mit Passwort-Hash, nur auf den öffentlichen Eingang.
- **FR-027**: Die Frontdoor DARF mit möglichst wenigen Rechten laufen: kein root, keine Schreibrechte außer für ihren Laufzeitordner.
- **FR-028**: Die Schutzprüfung aus Spec 007/008 MUSS auch die Frontdoor umfassen: Zeigt Funnel auf einen privaten Eingang (pocket-server oder Frontdoor), wird nichts eingerichtet und deutlich gewarnt.
- **FR-029**: `pocket-status` MUSS zeigen, ob die Frontdoor läuft, und die angemeldeten Seiten mit Typ und Zone.
- **FR-030**: Alles MUSS lokal ohne Tailscale und ohne Internet testbar sein; in CI wird die erzeugte Konfiguration mit dem echten Prüfwerkzeug der Frontdoor geprüft und ein kleiner Durchlauf mit Login, statischer Seite und lokalem Dienst gemacht (Prinzip V).
- **FR-031**: Im Repo DÜRFEN keine Namen von Rollen außer `concierge`, Hostnamen, Adressen oder Pfade einer Instanz stehen (Prinzip I).
- **FR-032** (Nachtrag 2026-11-29): Rollen, deren Webseiten gebaut werden müssen, brauchen eine Build-Laufzeit. `setup-host.sh` MUSS Node.js optional und idempotent bereitstellen (`POCKET_CONCIERGE_NODE_MAJOR`, offizielles Tarball, SHA256-Prüfung, nur im Home des Pocket-Benutzers), damit es einen Neuaufbau des Servers übersteht.

### Key Entities

- **Seite**: Name (= Unterpfad), Titel, Typ, Ziel, Zone, Optionen; beschrieben in einer Datei unter `sites.d`.
- **Zone**: `tailnet` oder `public`; bestimmt durch den Eingang der Frontdoor.
- **Frontdoor-Konfiguration**: aus allen gültigen Seiten erzeugt; dazu eine Liste der Seiten für die Startseite.
- **Sitzung**: wie Spec 008, jetzt gültig für alle Seiten einer Zone.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Eine neue statische Seite ist mit einem Befehl in unter einer Minute angemeldet und erreichbar.
- **SC-002**: Nach einem Login sind alle Seiten der Zone ohne weiteren Login erreichbar; nach dem Abmelden keine mehr (100 % der Tests).
- **SC-003**: In 100 % der Zugriffstests ohne Sitzung liefert keine Seite Inhalte (Weiterleitung zur Anmeldung oder 401).
- **SC-004**: In 100 % der Tests über den öffentlichen Eingang sind `/internal/*`, `/health`, die Geräte-API und `tailnet-only`-Seiten nicht erreichbar.
- **SC-005**: In 100 % der Traversal-Tests (`..`, kodiert, Dotfiles, Symlink nach draußen) wird keine Datei außerhalb des Build-Ordners ausgeliefert.
- **SC-006**: Ein zweiter Lauf von `setup-host.sh` ändert an Frontdoor, Serve und Funnel nichts.
- **SC-007**: Alle bestehenden Tests aus Spec 007, 008 und 010 laufen mit den neuen Pfaden grün.

## Assumptions

- Spec 008 (Login, Sitzung, Bremse, Eingänge 8000/8001, Funnel) und Spec 010 (Grafiken) sind umgesetzt; diese Spec baut darauf auf und ergänzt Spec 008 um einen Nachtrag.
- Die Web-Apps der Rollen lassen sich für einen Unterpfad bauen (bei Vite: Option `base`).
- Die Frontdoor läuft auf demselben Host wie pocket-server.
- Passkey, OAuth, mehrere Nutzer oder Rechte je Seite sind weiter nicht Teil des Vorhabens.

## Nicht Teil des Vorhabens

- Eigene Domains oder Subdomains je Seite (würde getrennte Herkünfte erlauben, braucht aber eigene Zertifikate und DNS).
- Rechte je Seite oder mehrere Nutzer.
- Seiten auf anderen Rechnern.
- Bauen der Web-Apps durch die Frontdoor.

## Betroffene arc42-Kapitel

| Kapitel | Was sich ändert |
| --- | --- |
| 3 Kontextabgrenzung | Webseiten von Rollen als neue Nachbarn hinter der Frontdoor |
| 5 Bausteinsicht | Frontdoor, `pocket-site`, Generator, Prüfstelle in pocket-server, Startseite |
| 6 Laufzeitsicht | Neues Szenario „Seite über die Frontdoor“ |
| 7 Verteilungssicht | Frontdoor-Ports, Serve und Funnel zeigen auf die Frontdoor |
| 8 Querschnittliche Konzepte | Sicherheit: gemeinsamer Login, Zonen am Listener, Cookies, Kopfzeilen, Pfade |
| 9 Architekturentscheidungen | Neue ADR „Frontdoor mit gemeinsamem Login“ |
| 11 Risiken | Gemeinsame Herkunft, Lesezugriff der Frontdoor im Home, Fehlkonfiguration |
| 12 Meilensteine | Meilenstein 2: Teilschritt Frontdoor |
| 13 Offene Fragen | Eigene Subdomains je Seite, Rechte je Seite |
