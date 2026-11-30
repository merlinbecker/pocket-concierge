# 14. Glossar

> Teil der [Architektur nach arc42](README.md). Alphabetisch; Stand 2026-11-30 (spät).

| Begriff | Bedeutung |
| --- | --- |
| Admin-Kennung | Mit H1: eigene Unix-Kennung des Menschen mit sudo; Voraussetzung und Rückweg der Härtung. |
| Akteur | Wer im Protokoll des Brokers etwas getan hat: `tailnet:<login>` (Nutzer im Tailnet), `github:<login>` (Eigentümer von außen nach Step-up, Spec 018), `rolle:<name>`, `dienst:<unit>`, `admin`, `broker`. |
| Allowlist (sudo) | Mit H1: wenige Befehle mit festen Argumenten, die die Agenten-Kennung ohne Rückfrage per sudo ausführen darf (`/etc/sudoers.d/60-pocket-agent`). |
| AppRole | Anmeldeverfahren von OpenBao für Dienste: `role_id` plus `secret_id` ergeben ein kurzlebiges Token mit fester Policy. Der Broker nutzt es nach dem Entsperren. |
| Architektur-Seite | Statische Seite `/architektur/` (Spec 019) mit Specs und arc42 aller Repos der Bau-Rollen, gebaut auf dem Server aus dem committeten Stand. |
| Bilderrahmen-Dienst | Externer Dienst, an den der Broker das Bild für einen E-Ink-Bilderrahmen hochlädt (Bearer-Token je Rahmen). |
| Broker (Rechte-Broker) | Dienst `pocket-broker`: einzige Stelle, über die Rollen Geheimnisse externer Dienste nutzen. Verwaltet Anfragen, Freigaben und Protokoll; führt Requests stellvertretend aus; mit H1 auch privilegierte Aktionen. |
| C4 | Modell für Architekturbilder in vier Ebenen (Kontext, Container, Komponente, Code); hier mit C4-PlantUML gezeichnet. |
| Concierge | Rolle, mit der der Nutzer spricht: nimmt an, ordnet, verteilt, pflegt Lagebild und To-dos und schickt Karten an die Geräte. |
| Dienst-Zugang | Geheimnis für einen Systemdienst (z. B. `github-oauth` für pocket-server), das der Broker als Credential-Datei 0600 nur an diesen Dienst ausliefert. Einziger Weg, auf dem Klartext den Broker verlässt. |
| Eigentümer | Das eine GitHub-Konto mit allen Seiten und `/broker/`; nicht entfernbar, übertragbar (Spec 017). |
| Einmal-Link | Kurz gültiger, nur einmal nutzbarer Link, den root am Terminal erzeugt (`pocket-web-login emergency`): Notzugang zur Web-UI, nur lokal über einen SSH-Tunnel, Sitzung 12 h. |
| Entsperren (Unseal) | OpenBao nach dem Start den Unseal-Schlüssel geben, damit es seine Daten entschlüsseln kann. Bei uns auf `/broker/` im Tailnet, von außen nach Step-up über GitHub, oder am Terminal. |
| Freigabe | Erlaubnis des Nutzers für genau eine Identität, ein Geheimnis, eine Nutzungsart und eine Dauer; jederzeit entziehbar. Bei privilegierten Aktionen: einmalig oder Zeitspanne für denselben Hash. |
| Frontdoor | Eigene nginx-Instanz vor allen Webseiten; fragt vor jeder Seite `/auth/check` (Spec 011). |
| Funnel | Tailscale-Funktion, die einen Port des Servers aus dem Internet erreichbar macht (nur 443, 8443, 10000, nur HTTPS). |
| Gemeinsamer Eingang | Serve und Funnel teilen sich Port 443; ein Verteiler der Frontdoor bestimmt die Zone aus den Kopfzeilen von `tailscaled` (Spec 015 Teil B, hinter Schalter). |
| Härtungsstufen H0, H1, H2 | H0: Rollen mit `sudo NOPASSWD:ALL` (Standard). H1: Rollen ohne allgemeines sudo, eigene Admin-Kennung (Spec 016, gebaut, Schalter `POCKET_CONCIERGE_HARDENING`, erst mit nicht fälschbarer Tailnet-Zone einschaltbar). H2: eigener Unix-Nutzer je Rolle (nicht geplant). |
| Hash-Kette | Form des Broker-Protokolls: Jeder Eintrag enthält den SHA-256 aus dem Hash des Vorgängers und seinem Inhalt; beim Kürzen nach 90 Tagen bleibt ein Anker. Veränderte oder gelöschte Einträge fallen auf. |
| HTTP-Zugang | Geheimnis mit gebundener Basis-URL, Methoden und Pfadmustern; der Broker setzt es in einen stellvertretenden Request ein („benutzen“). |
| Identität | Wer den Broker aufruft: `rolle:<name>` oder `dienst:<unit>`, erkannt an `SO_PEERCRED` und der cgroup des Prozesses. |
| Karten-DSL | JSON-Format der Karten, die der Concierge an Geräte schickt ([`karten-dsl.md`](../karten-dsl.md)). |
| Kartenprofil | Darstellung einer Karte für eine Geräteklasse, z. B. `playdate-400x240` oder `picpak-400x300` (Spec 014). |
| Kontenliste | Liste der GitHub-Konten mit Zugang zur Webseite, verwaltet im Broker, ausgeliefert als Datei `github-accounts` (Spec 017). |
| Layout-Karte | Karte mit festem Layout (`day`, `day-summary`), für die der Agent nur Daten liefert (Spec 013). |
| Login-Allowlist | `PDC_ALLOWED_LOGINS`: Tailscale-Logins, die im Tailnet Zugang haben; leere Liste sperrt alles. |
| Nutzungsart | „benutzen“ (Broker führt aus, Rolle sieht den Wert nie), „ausliefern“ (Credential-Datei an einen Systemdienst), „übergeben“ (Wert für einen Befehl, später), „lesen“ (nicht vorgesehen). |
| OAuth App | Bei GitHub registrierte Anwendung für „Mit GitHub anmelden“; liefert Client-ID und Client-Secret. |
| OpenBao | Quelloffener Tresor für Geheimnisse (Fork von HashiCorp Vault, MPL-2.0), bei uns nur lokal über einen Unix-Socket. |
| PKCE | Schutz des OAuth-Ablaufs: Der Server schickt einen Hash eines Zufallswerts mit und beweist beim Token-Tausch, dass er den Zufallswert kennt. |
| PlantUML | Werkzeug, das Diagramme aus Text erzeugt. Hier in der MIT-Variante, lokal mit Java und Graphviz; einzige erlaubte Diagrammform (Prinzip VIII). |
| Positivliste (`pocket-update`) | Pfade, deren Änderung mit H1 ohne Freigabe eingespielt wird: `docs/`, `specs/`, `server/web/`, `README.md`. |
| Privilegierte Aktion | Mit H1: Aufgabe, die root braucht; eine Rolle fragt sie mit `pocket-priv request` an, der Nutzer gibt sie auf `/broker/` frei, `pocket-privd` führt sie aus. |
| Probe-Anmeldung | Erste erfolgreiche GitHub-Anmeldung über die öffentliche Adresse; dauerhaft vermerkt (`/health` `web.github.probed`), Bedingung für den gemeinsamen Eingang auf 443. |
| Quota-Pause | Zustand nach einem Limit der Abo-Quota: kein Wecken bis zur Reset-Zeit (Spec 003). |
| Rolle | Claude-Code-Sitzung mit eigenem Arbeitsverzeichnis, eigener `CLAUDE.md` und Inbox (Concierge, Bauen, Wissen, Allgemein). |
| Seitenrechte | Welche Seiten der Frontdoor ein GitHub-Konto öffnen darf („alle“ oder Auswahl); geprüft in `/auth/check` (Spec 017). |
| Shamir-Siegel | Der Unseal-Schlüssel wird in Anteile zerlegt, eine Schwelle von Anteilen öffnet den Tresor (bei uns 1 von 1). |
| Spool | Ordner, in den der Broker Hinweise und auszuliefernde Dateien schreibt; ein root-Helfer stellt sie zu. |
| Step-up | Zusätzliche Bestätigung für ändernde Aktionen. Im Tailnet entfallen (ADR 47). Von außen (Spec 018, ADR 52): frische Zustimmung des Eigentümerkontos mit 2FA bei GitHub, die der Broker selbst prüft, 5 Minuten gültig. |
| Versiegelt | Zustand von OpenBao nach dem Start: Daten liegen verschlüsselt vor, nichts ist lesbar, bis entsperrt wird. |
| Watcher | `pocket-watch`: weckt Rollen bei neuen Aufträgen und respektiert die Quota-Pause. |
| Zone | Herkunft einer Web-Anfrage: „Tailnet“ (Tailscale-Identität aus der Allowlist, reicht als Zugang), „öffentlich“ (über Funnel oder ohne Identität, nur mit GitHub-Anmeldung) oder „lokal“ (direkt an pocket-server). Bestimmt, was erreichbar ist. |
| Zone einer Seite | Bewusst gesetztes Attribut einer Seite hinter der Frontdoor (Spec 018): `public` („auch von außen (GitHub-Login)“), `owner-only` („auch von außen (nur Eigentümer)“), `tailnet-only` („nur im Tailnet“). Keine Zone heißt „ohne Anmeldung“. |
| Zonenbindung, nicht fälschbare | Tailnet-Zone, die ein lokaler Prozess nicht nachahmen kann, weil `tailscale serve` auf einen Unix-Socket der Frontdoor zeigt (ADR 48, nicht gebaut). |
