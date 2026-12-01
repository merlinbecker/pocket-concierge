# 14. Glossar

> Teil der [Architektur nach arc42](README.md). Alphabetisch; Stand: Gesamtdurchgang 2026-11-30.

| Begriff | Bedeutung |
| --- | --- |
| Admin-Kennung | Mit H1: eigene Unix-Kennung des Menschen mit sudo; Voraussetzung und Rückweg der Härtung. |
| Akteur | Wer im Protokoll des Brokers etwas getan hat: `tailnet:<login>` (Nutzer im Tailnet), `github:<login>` (Eigentümer von außen, Login aus der Kontenliste des Brokers, Spec 018, 034), `rolle:<name>`, `dienst:<unit>`, `admin`, `broker`. |
| Aktualisierungsprofil | Wie oft ein Gerät neue Karten bekommt (Spec 023): `live` (Push, solange verbunden; Web, Playdate) oder `zeitplan` (feste Zeiten mit Rotation der Kartentypen; PicPak). |
| Allowlist (sudo) | Mit H1: wenige Befehle mit festen Argumenten, die die Agenten-Kennung ohne Rückfrage per sudo ausführen darf (`/etc/sudoers.d/60-pocket-agent`). |
| AppRole | Anmeldeverfahren von OpenBao für Dienste: `role_id` plus `secret_id` ergeben ein kurzlebiges Token mit fester Policy. Der Broker nutzt es nach dem Entsperren. |
| Arbeitskontext | Zweck, den eine Rolle beim GitHub-Broker für ihre Arbeit angibt (`pocket-github zweck`, 4 h); erscheint in Hinweisen und Protokoll. |
| Architektur-Seite | Statische Seite `/architektur/` (Spec 019) mit Specs und arc42 aller Repos der Bau-Rollen, gebaut auf dem Server aus dem committeten Stand. |
| Ausgang (Ausgangs-Queue) | Teil der Eingangs-Queue für Meldungen und Fragen der Rollen an den Nutzer (`pocket-ausgang`); der Concierge nennt nur eine Zeile (Spec 024). |
| Batch | Gruppe von Einträgen der Eingangs-Queue, die der Concierge mit `pocket-queue claim` auf einmal zieht: Dringendes zuerst, sonst ein Thema. |
| Bestandsgerät | Das frühere gemeinsame Geräte-Token `PDC_TOKEN`, das im Kartenverteiler als sperrbares Gerät „Playdate (Bestand)“ weiterlebt (Spec 023). |
| Bilderrahmen-Dienst | Externer Dienst, an den der Broker das Bild für einen E-Ink-Bilderrahmen hochlädt (Bearer-Token je Rahmen). |
| Broker (Rechte-Broker) | Dienst `pocket-broker` unter eigener Kennung: einzige Stelle, über die Rollen Geheimnisse externer Dienste nutzen. Verwaltet Anfragen, Freigaben, Dienst-Zugänge, Konten der Webseite und Protokoll; führt Requests stellvertretend aus; GitHub als Fähigkeit (Spec 022); mit H1 auch privilegierte Aktionen. |
| C4 | Modell für Architekturbilder in vier Ebenen (Kontext, Container, Komponente, Code); hier mit C4-PlantUML gezeichnet. |
| Callback-URL | Die eine Rückruf-Adresse der OAuth App, `<PDC_WEB_ORIGIN>/auth/github/callback`. Sie gehört allein dem Login bei pocket-server (bis Spec 034 teilte sie der Step-up des Brokers). |
| cgroup | Gruppe, in die systemd jeden Prozess einer Unit steckt; Broker, Kartenverteiler und Eingangs-Queue lesen daraus, welche Rolle oder welcher Dienst ruft. |
| Concierge | Rolle, mit der der Nutzer spricht: nimmt an, ordnet, verteilt, pflegt Lagebild und To-dos und schickt Karten an die Geräte. |
| Creation | App des Rabbit R1: eine Webseite, die rabbitOS in einer WebView öffnet (240×282, Rad und Seitentaste); hier `clients/r1/` unter `/r1/`, installiert per QR-Code (Spec 028 B). |
| Credential-Datei | Datei mit Zugangsdaten für genau einen Systemdienst (0600), vom root-Spool aus einem Dienst-Zugang des Brokers geschrieben, z. B. `github-oauth` für pocket-server. |
| Dienst-Zugang | Geheimnis für einen Systemdienst (z. B. `github-oauth` für pocket-server), das der Broker als Credential-Datei 0600 nur an diesen Dienst ausliefert. Einziger Weg, auf dem Klartext den Broker verlässt. |
| Eigentümer | Das eine GitHub-Konto mit allen Seiten und `/broker/`; nicht entfernbar, übertragbar (Spec 017). |
| Eingangs-Queue | Dienst `pocket-eingang` (Spec 024): legt jede Eingabe sofort ab und quittiert, ordnet sie per Triage ein und gibt sie dem Concierge in Themen-Batches. Gebaut; Geräte erst nach `pocket-eingang-mode queue`. |
| Einmal-Link | Kurz gültiger, nur einmal nutzbarer Link, den root am Terminal erzeugt (`pocket-web-login emergency`): Notzugang zur Web-UI, nur lokal über einen SSH-Tunnel, Sitzung 12 h. |
| Entsperren (Unseal) | OpenBao nach dem Start den Unseal-Schlüssel geben, damit es seine Daten entschlüsseln kann. Auf `/broker/` im Tailnet oder von außen mit dem Eigentümerkonto, oder am Terminal. |
| Fähigkeit statt Geheimnis | Grundsatz von Spec 022: Rollen dürfen GitHub benutzen, besitzen aber kein Token; `gh` und `git` enden im Broker, der jede Aktion prüft. |
| Fassung | Stand einer Karte mit gleichem Schlüssel im Kartenverteiler; eine neue Fassung ersetzt die alte auf allen Geräten, Abhaken erzeugt eine abgeleitete Fassung. |
| Freigabe | Erlaubnis des Nutzers für genau eine Identität, ein Geheimnis, eine Nutzungsart und eine Dauer; jederzeit entziehbar. Bei privilegierten Aktionen: einmalig oder Zeitspanne für denselben Hash. |
| Frische-Grenze | Wie alt ein Nachweis höchstens sein darf: Anmeldeversuch 10 Minuten, GitHub-Sitzung 7 Tage, Notzugang-Link 10 Minuten. |
| Frontdoor | Eigene nginx-Instanz vor allen Webseiten; fragt vor jeder Seite `/auth/check` (Spec 011). |
| Funnel | Tailscale-Funktion, die einen Port des Servers aus dem Internet erreichbar macht (nur 443, 8443, 10000, nur HTTPS). |
| Gemeinsamer Eingang | Serve und Funnel teilen sich Port 443; ein Verteiler der Frontdoor bestimmt die Zone aus den Kopfzeilen von `tailscaled` (Spec 015 Teil B, hinter Schalter). |
| Gerätecode (Kopplung) | Kurzer Code, den ein Gerät zeigt und der Nutzer auf `/karten/` bestätigt (nach RFC 8628); danach hat das Gerät einen eigenen Schlüssel. Browser koppeln per Cookie. |
| Geräteschlüssel | Eigener Schlüssel je Gerät `pkd_<id>_<256 Bit>`, beim Kartenverteiler nur als SHA-256 gespeichert, einzeln sperrbar (Spec 023). |
| Git-Gateway | Smart-HTTP-Endpunkt des Brokers auf `127.0.0.1:7380`, auf den `git` per `insteadOf` zeigt; prüft jeden Push in einer Quarantäne (Spec 022). |
| Härtungsstufen H0, H1, H2 | H0: Rollen mit `sudo NOPASSWD:ALL` (Standard). H1: Rollen ohne allgemeines sudo, eigene Admin-Kennung (Spec 016, gebaut, Schalter `POCKET_CONCIERGE_HARDENING`, erst mit nicht fälschbarer Tailnet-Zone einschaltbar). H2: eigener Unix-Nutzer je Rolle (nicht geplant). |
| Hash-Kette | Form des Broker-Protokolls: Jeder Eintrag enthält den SHA-256 aus dem Hash des Vorgängers und seinem Inhalt; beim Kürzen nach 90 Tagen bleibt ein Anker. Veränderte oder gelöschte Einträge fallen auf. |
| HTTP-Zugang | Geheimnis mit gebundener Basis-URL, Methoden und Pfadmustern; der Broker setzt es in einen stellvertretenden Request ein („benutzen“). |
| Identität | Wer einen Dienst über einen Unix-Socket aufruft: `rolle:<name>` oder `dienst:<unit>`, erkannt an `SO_PEERCRED` und der cgroup des Prozesses, nie an einer Angabe des Aufrufers. Gilt für Broker, Kartenverteiler und Eingangs-Queue. |
| Kanonische Aktion | Normalform eines GitHub-Aufrufs im Broker: Repo, Operation, Klasse und Bindung (SHA-256); daran hängen Regeln und Freigaben. |
| Karten-DSL | JSON-Format der Karten, die der Concierge an Geräte schickt ([`karten-dsl.md`](../karten-dsl.md)). |
| Kartenprofil | Darstellung einer Karte für eine Geräteklasse, z. B. `playdate-400x240`, `picpak-400x300` oder `r1-240x282` (Spec 014, 028). |
| Kartenverteiler | Dienst `pocket-karten` (Spec 023) zwischen Rollen und Geräten: Auswahl je Gerät (Matrix, Vertraulichkeit), Rendern je Profil, Zustellen, Abgleich beim Abhaken, Präsenz. Gebaut, parallel zum Bestand. |
| Kontenliste | Liste der GitHub-Konten mit Zugang zur Webseite, verwaltet im Broker, ausgeliefert als Datei `github-accounts` (Spec 017). |
| Layout-Karte | Karte mit festem Layout (`day`; `day-summary` nur noch als Altlast, Spec 041), für die der Agent nur Daten liefert (Spec 013). |
| Abschluss (Tageskarte) | Ansicht der Tageskarte am Abend: Phase `abend` mit `done`/`postponed`; zeigt nächsten Termin, Erledigt, Verschoben, Gerade dran. Ersetzt die Abendkarte (Spec 041). |
| Login-Allowlist | `PDC_ALLOWED_LOGINS`: Tailscale-Logins, die im Tailnet Zugang haben; leere Liste sperrt alles. |
| Matrix | Schalter je Kartentyp und Gerät im Kartenverteiler; neue Typen und Geräte sind zunächst AUS (Ausnahme: Typ `eingang` bei interaktiven Geräten). |
| Notzugang | Einmal-Link vom Terminal (`pocket-web-login emergency`), nur lokal über SSH-Tunnel direkt an pocket-server, Sitzung 12 h; ersetzt jedes Passwort. |
| Nutzungsart | „benutzen“ (Broker führt aus, Rolle sieht den Wert nie), „ausliefern“ (Credential-Datei an einen Systemdienst), „übergeben“ (Wert für einen Befehl, nicht gebaut), „lesen“ (nicht vorgesehen). |
| OAuth App | Bei GitHub registrierte Anwendung für „Mit GitHub anmelden“; liefert Client-ID und Client-Secret. |
| OpenBao | Quelloffener Tresor für Geheimnisse (Fork von HashiCorp Vault, MPL-2.0), bei uns nur lokal über einen Unix-Socket. |
| PicPak | E-Ink-Bilderrahmen, der sein Bild bei einem fremden Dienst abholt; Profil `picpak-400x300` (vier Farben, eigenes Layout). |
| PKCE | Schutz des OAuth-Ablaufs: Der Server schickt einen Hash eines Zufallswerts mit und beweist beim Token-Tausch, dass er den Zufallswert kennt. |
| PlantUML | Werkzeug, das Diagramme aus Text erzeugt. Hier in der MIT-Variante, lokal mit Java und Graphviz; einzige erlaubte Diagrammform (Prinzip VIII). |
| pocket-update | Einziger Weg, Host-Änderungen einzuspielen (`sudo pocket-update`); stellt keine Schalter um. Mit H1 außerhalb der Positivliste nur mit Freigabe, gebunden an den Commit. |
| Positivliste (`pocket-update`) | Pfade, deren Änderung mit H1 ohne Freigabe eingespielt wird: `docs/`, `specs/`, `server/web/`, `README.md`. |
| Präsenz | Ob ein Gerät verbunden ist (SSE offen, Abruf in den letzten 120 s, bekannter Weckplan); nicht verbundene Geräte bekommen nichts gepusht. |
| Privilegierte Aktion | Mit H1: Aufgabe, die root braucht; eine Rolle fragt sie mit `pocket-priv request` an, der Nutzer gibt sie auf `/broker/` frei, `pocket-privd` führt sie aus. |
| Probe-Anmeldung | Erste erfolgreiche GitHub-Anmeldung über die öffentliche Adresse; dauerhaft vermerkt (`/health` `web.github.probed`), Bedingung für den gemeinsamen Eingang auf 443. |
| Quarantäne (Push) | Ablage neben dem Spiegel des Brokers, in die ein Push zuerst kommt; erst nach der Entscheidung geht er zu GitHub. |
| Quota-Pause | Zustand nach einem Limit der Abo-Quota: kein Wecken bis zur Reset-Zeit (Spec 003). |
| R1 (Rabbit R1) | Kleines Gerät mit Bildschirm 240×282, Scrollrad, Seitentaste und Mikrofon; hier Kartengerät der Art `r1` mit eigenem Geräteschlüssel, erreichbar über die öffentliche Geräte-API (ADR 66). |
| Rahmentag | Tag des Bilderrahmens mit Wechsel um 05:30 Ortszeit; es gilt die neueste Karte `heute-T` (seit 2026-12-01 keine Abendkarte). |
| Uploadzeit, Zeitfenster | Feste Zeiten, zu denen der Bilderrahmen ein neues Bild bekommt (Standard: Start 05:30, stündlich 06:00–18:00, Abschluss 19:00); das Fenster reicht bis zur nächsten Zeit, darin höchstens ein Upload (Spec 027, 030). |
| Ansicht, Abschluss | Ansicht einer Uploadzeit des Bilderrahmens: erste Zeit `morgen`, letzte `abend` (Abschluss: Tageskarte in Phase abend, Spec 041), sonst `mittag` (Spec 030). |
| Rolle | Claude-Code-Sitzung mit eigenem Arbeitsverzeichnis, eigener `CLAUDE.md` und Inbox (Concierge, Bauen, Wissen, Allgemein). |
| Rotation | Nach der GitHub-Umstellung: neues PAT im Broker, altes bei GitHub widerrufen, `pocket-github-mode bestaetige-rotation` löscht die Sicherung. |
| Rückkanal | Antworten auf Karten bestimmter Quellen (z. B. Eingangs-Queue) gehen an deren Socket statt an den Concierge (Spec 025). |
| Sammelfenster | Wartezeit, in der die Eingangs-Queue Eingaben sammelt, bevor sie dem Concierge einen Hinweis schickt; Dringendes sofort. |
| Schalter | Konfigurationswert, mit dem der Nutzer etwas Gebautes einschaltet; Übersicht mit Standardwerten in Kapitel 7. |
| Schattenbetrieb | Ein neuer Weg rechnet mit, ohne zu wirken, z. B. der PicPak-Adapter rendert und vergleicht, lädt aber nicht hoch (`schatten`). |
| Seitenrechte | Welche Seiten der Frontdoor ein GitHub-Konto öffnen darf („alle“ oder Auswahl); geprüft in `/auth/check` (Spec 017). |
| Shamir-Siegel | Der Unseal-Schlüssel wird in Anteile zerlegt, eine Schwelle von Anteilen öffnet den Tresor (bei uns 1 von 1). |
| SO_PEERCRED | Linux-Funktion, mit der ein Dienst an einem Unix-Socket Prozess-ID, Nutzer und Gruppe des Aufrufers erfährt. |
| Sparbetrieb | Quota-Stufe ab 95 % der Woche: nur noch Rollen mit dringenden Aufträgen werden geweckt (Spec 003). |
| Spiegel | Kopie eines Repos beim Broker (`/var/lib/pocket-broker/git/`), gegen die Pushes geprüft werden. |
| Spool | Ordner, in den der Broker Hinweise und auszuliefernde Dateien schreibt; ein root-Helfer stellt sie zu. |
| Step-up | Zusätzliche Bestätigung für ändernde Aktionen. Im Tailnet entfallen (ADR 47). Von außen für den Broker entfallen seit 2026-12-01 (ADR 70; vorher Spec 018, ADR 52: frische Zustimmung bei GitHub, 5 Minuten). |
| Tailnet | Privates Netz der eigenen Geräte über Tailscale; im Tailnet reicht die Tailscale-Identität aus der Allowlist als Anmeldung. |
| Tailscale Serve | Tailscale-Funktion, die einen lokalen Dienst im Tailnet unter HTTPS anbietet und die Identitäts-Kopfzeilen setzt. |
| Triage | Einordnung einer Eingabe durch ein kleines Modell (Haiku, `claude -p` ohne Werkzeuge): Thema, Art, Dringlichkeit, Ziel-Rolle; mit Rückfall nach Regeln (Spec 024). |
| Versiegelt | Zustand von OpenBao nach dem Start: Daten liegen verschlüsselt vor, nichts ist lesbar, bis entsperrt wird. |
| Vertraulichkeit | `offen` oder `vertraulich` je Karte (Vorgabe je Quelle, die Karte verschärft nur) und als Höchstwert je Gerät (Spec 023). |
| Wartungsfenster | Nächtliche Zeiten für Nachtwartung (03:00), Update (04:30) und Reboot (05:00), verschiebbar durch den Concierge (Spec 001). |
| Watcher | `pocket-watch`: weckt Rollen bei neuen Aufträgen und respektiert die Quota-Pause. |
| Zielgerät | Gerät, an das eine Karte allein gehen soll (`an_geraet`); nur für ausgewählte Dienste, schränkt die Matrix nur ein (Spec 025). |
| Zone | Herkunft einer Web-Anfrage: „Tailnet“ (Tailscale-Identität aus der Allowlist, reicht als Zugang), „öffentlich“ (über Funnel oder ohne Identität, nur mit GitHub-Anmeldung) oder „lokal“ (direkt an pocket-server). Bestimmt, was erreichbar ist. |
| Zone einer Seite | Bewusst gesetztes Attribut einer Seite hinter der Frontdoor (Spec 018): `public` („auch von außen (GitHub-Login)“), `owner-only` („auch von außen (nur Eigentümer)“), `tailnet-only` („nur im Tailnet“). Keine Zone heißt „ohne Anmeldung“. |
| Zonenbindung, nicht fälschbare | Tailnet-Zone, die ein lokaler Prozess nicht nachahmen kann, weil `tailscale serve` auf einen Unix-Socket der Frontdoor zeigt (ADR 48, nicht gebaut). |
