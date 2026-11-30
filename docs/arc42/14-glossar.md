# 14. Glossar

> Teil der [Architektur nach arc42](README.md). Bisher nur Begriffe zu Rechte-Broker, Tresor, Anmeldung und Härtung (Specs 005, 015, 016); weitere Begriffe folgen beim nächsten Durchgang.

| Begriff | Bedeutung |
| --- | --- |
| AppRole | Anmeldeverfahren von OpenBao für Dienste: `role_id` plus `secret_id` ergeben ein kurzlebiges Token mit fester Policy. Der Broker nutzt es nach dem Entsperren. |
| Broker (Rechte-Broker) | Dienst `pocket-broker`: einzige Stelle, über die Rollen Geheimnisse externer Dienste nutzen. Verwaltet Anfragen, Freigaben und Protokoll; führt Requests stellvertretend aus. |
| Bilderrahmen-Dienst | Externer Dienst, an den der Broker das Bild für einen E-Ink-Bilderrahmen hochlädt (Bearer-Token je Rahmen). |
| Einmal-Link | Kurz gültiger, nur einmal nutzbarer Link, den root am Terminal erzeugt: Notzugang zur Frontdoor (Spec 015), nur lokal über einen SSH-Tunnel. |
| Einmal-Code (Einrichtungscode) | Mit H1: Code von `sudo pocket-broker setup-code` (Admin-Kennung, 15 Minuten), ohne den die einfache Bestätigung der Ersteinrichtung nicht geht. |
| Einfache Bestätigung | Step-up ohne zweiten Faktor für die Ersteinrichtung des Brokers, nur im Tailnet und nur solange pocket-server keine gültigen GitHub-Werte meldet; im Protokoll vermerkt (ADR 46). |
| Entsperren (Unseal) | OpenBao nach dem Start den Unseal-Schlüssel geben, damit es seine Daten entschlüsseln kann. Bei uns über `/broker/` nach Step-up über GitHub. |
| Freigabe | Erlaubnis des Nutzers für genau eine Identität, ein Geheimnis, eine Nutzungsart und eine Dauer; jederzeit entziehbar. |
| Funnel | Tailscale-Funktion, die einen Port des Servers aus dem Internet erreichbar macht (nur 443, 8443, 10000, nur HTTPS). |
| Härtungsstufen H0, H1, H2 | H0: Rollen mit `sudo NOPASSWD:ALL` (Standard). H1: Rollen ohne allgemeines sudo, eigene Admin-Kennung (Spec 016, gebaut, Schalter `POCKET_CONCIERGE_HARDENING`). H2: eigener Unix-Nutzer je Rolle (nicht geplant). |
| Identität | Wer den Broker aufruft: `rolle:<name>` oder `dienst:<unit>`, erkannt an der cgroup des Prozesses. |
| Nutzungsart | „benutzen“ (Broker führt aus, Rolle sieht den Wert nie), „übergeben“ (Wert für einen Befehl, später), „lesen“ (nicht vorgesehen). |
| OAuth App | Bei GitHub registrierte Anwendung für „Mit GitHub anmelden“; liefert Client-ID und Client-Secret. |
| OpenBao | Quelloffener Tresor für Geheimnisse (Fork von HashiCorp Vault, MPL-2.0), bei uns nur lokal über einen Unix-Socket. |
| Step-up über GitHub | Zusätzliche Bestätigung für ändernde Aktionen im Broker: frische GitHub-Anmeldung des Eigentümerkontos mit 2FA, höchstens 5 Minuten alt, vermittelt über pocket-server; gilt bis 5 Minuten nach der Anmeldung (ADR 46). Löst den Passkey-Step-up ab. |
| PKCE | Schutz des OAuth-Ablaufs: Der Server schickt einen Hash eines Zufallswerts mit und beweist beim Token-Tausch, dass er den Zufallswert kennt. |
| Privilegierte Aktion | Mit H1: Aufgabe, die root braucht und vom Nutzer nach Step-up über GitHub freigegeben wird (`pocket-priv request`); ausgeführt von `pocket-privd`. |
| Allowlist | Mit H1: wenige Befehle mit festen Argumenten, die die Agenten-Kennung ohne Rückfrage per sudo ausführen darf (`/etc/sudoers.d/60-pocket-agent`). |
| Admin-Kennung | Mit H1: eigene Unix-Kennung des Menschen mit sudo; Voraussetzung und Rückweg der Härtung. |
| Positivliste (`pocket-update`) | Pfade, deren Änderung ohne Freigabe eingespielt wird: `docs/`, `specs/`, `server/web/`, `README.md`. |
| Shamir-Siegel | Der Unseal-Schlüssel wird in Anteile zerlegt, eine Schwelle von Anteilen öffnet den Tresor (z. B. 1 von 1, 2 von 3). |
| Versiegelt | Zustand von OpenBao nach dem Start: Daten liegen verschlüsselt vor, nichts ist lesbar, bis entsperrt wird. |
| Zone | Herkunft einer Web-Anfrage: „Tailnet“ (mit Tailscale-Identität, die dort als Zugang reicht) oder „öffentlich“ (über Funnel oder ohne Identität, nur mit GitHub-Anmeldung). Bestimmt, was erreichbar ist. |
| Probe-Anmeldung | Erste erfolgreiche GitHub-Anmeldung über die öffentliche Adresse; dauerhaft vermerkt (`/health` `web.github.probed`), Bedingung für den gemeinsamen Eingang auf 443. |
