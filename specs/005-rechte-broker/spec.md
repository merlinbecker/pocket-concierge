# Feature Specification: Rechte-Broker (Geheimnisse, Freigaben, stellvertretende Nutzung)

> **Status:** umgesetzt, teils ersetzt durch Spec 034 · Stand 2026-12-01  
> OpenBao, eigener Dienst und stellvertretende Nutzung gelten. Passkeys (ADR 49) und Step-up entfallen: Der GitHub-Eigentümer darf von außen alles wie im Tailnet ([Spec 034](../034-broker-ohne-stepup/spec.md)). FR-004 ist überholt durch [Spec 061](../061-claude-anmeldung-broker/spec.md) (Claude-Anmeldung im Broker, 2026-12-14).

**Feature Branch**: `005-broker-design`

**Created**: 2026-11-28 · **Neufassung**: 2026-11-30

**Status**: **MVP gebaut (2026-11-30)**, Plan: [plan.md](plan.md), Aufgaben: [tasks.md](tasks.md). Entscheidungen des Nutzers vom 2026-11-30 eingearbeitet (Abschnitt „Entscheidungen“): OpenBao als Speicher, eigener Dienst `pocket-broker` (Option 2), Anmeldung über die Frontdoor ([Spec 015](../015-frontdoor-github-login/spec.md)), Härtung H1 als eigenes Vorhaben ([Spec 016](../016-haertung-h1/spec.md)). Vorgaben für die Umsetzung (Einrichtung in der UI, Einrichtungsmodus für den ersten Passkey, Systemdienst-Freigaben) im Abschnitt „Session 2026-11-30, Vorgaben für das MVP“.

**Input**: `docs/vision.md` (3.7), ADR 9 und 22, Fassung dieser Spec vom 2026-11-28 und Wunsch des Nutzers vom 2026-11-30: „Der Broker wird der sichere Ort für Geheimnisse und Rechte. Anmeldung auf einer Frontdoor-Seite `/broker/` mit dem gemeinsamen Login. Dort hinterlege ich Tokens und Passwörter, später auch das GitHub-PAT und Zugangsdaten für MCP-Server Dritter. Rollen melden an, welche Geheimnisse oder Rechte sie brauchen, mit Zweck. Ich gebe frei oder lehne ab: welche Rolle, welches Geheimnis, lesen oder nur benutzen, wie lange. Jederzeit entziehbar. Geheimnisse erscheinen nie in Chats, Logs oder Inboxen; am besten nutzt die Rolle sie nur indirekt. Audit-Log für alles. Verschlüsselung im Ruhezustand, Verhalten nach Reboot durchdacht. Bedrohungsmodell ehrlich. Erster Anwendungsfall: Bilder an einen externen Bilderrahmen-Dienst hochladen, ohne das Token zu sehen.“

## Korrektur des Nutzers vom 2026-11-30 (spät): Tailnet darf alles, kein Step-up

Gilt vor dem Erratum darunter. **Im Tailnet volle Rechte inklusive Ändern** (Eintragen, Freigeben, Verlängern, Entsperren, privilegierte Aktionen) allein über die Tailscale-Identität aus der Allowlist, ohne zusätzlichen Step-up. Begründung des Nutzers: Der Tailscale-Login läuft selbst über GitHub. Im Protokoll steht der Akteur `tailnet:<login>` (vorher `nutzer`). `/broker/` bleibt nur im Tailnet erreichbar; damit gibt es öffentlich keine Rechteänderung, und der GitHub-Step-up samt einfacher Bestätigung und Einmal-Code (`setup-code`) entfällt (Code entfernt). Passkeys bleiben weg.

**Folge für H1:** Ein lokaler Prozess (jede Rolle) kann die Kopfzeilen von Tailscale über `127.0.0.1` nachahmen und hätte im Broker dieselben Rechte. Ohne H1 ändert das nichts (Rollen haben sudo). Mit H1 ist das das Hauptproblem; deshalb ist eine nicht fälschbare Zonenbindung (`tailscale serve` auf einen Unix-Socket der Frontdoor) **Vorbedingung für H1** (`hardening_zone_problems` in `host/lib/hardening.sh`, `pocket-hardening check`). Der früher erwogene Umbau des GitHub-Step-ups (Broker tauscht den OAuth-Code selbst) ist damit gegenstandslos und wird nicht gebaut.

## Erratum vom 2026-11-30 (abends): Step-up über GitHub statt Passkeys

Entscheidung des Nutzers: **keine Passkeys auf der Webseite**, auch nicht optional. Gilt vor allen älteren Aussagen dieser Spec zu Passkeys, WebAuthn, Einrichtungsmodus und `passkey-reset`.

- **Passkeys entfallen.** Code und Abhängigkeit `webauthn` (py_webauthn) sind entfernt; die Tabelle `passkeys` wird beim Start gelöscht (Protokoll `passkeys-entfallen`). `pocket-broker passkey-reset` entfällt.
- **Step-up = frische GitHub-Anmeldung** über pocket-server ([Spec 015, Nachtrag](../015-frontdoor-github-login/spec.md)): Eigentümerkonto, `two_factor_authentication=true`, höchstens 5 Minuten alt. Mit einer Bestätigung gehen mehrere Aktionen innerhalb dieser 5 Minuten. Bindungen bleiben (eine privilegierte Freigabe gilt nur für Anfrage, Hash, Art und Dauer); die Bestätigung hängt am frischen GitHub-Login statt an einer Passkey-Challenge.
- **Was einen Step-up braucht:** OpenBao einrichten, entsperren, Geheimnis eintragen oder löschen, freigeben, verlängern, Sperre aufheben, privilegierte Aktionen. **Ohne Step-up** (schränkt nur ein oder liest): Ansehen im Tailnet, Ablehnen, Entziehen, „Alles sperren“.
- **Unabhängig vom Tresor:** Die GitHub-Werte liegen als Credential-Datei bei pocket-server (nicht nur in OpenBao); Step-up und damit das Entsperren nach einem Neustart gehen auch bei versiegeltem Tresor. Geprüft im Test `test_unseal_while_sealed_via_github`.
- **Henne-Ei (Ersteinrichtung):** OpenBao einrichten, Unseal-Schlüssel sichern und die GitHub-Werte eintragen geht nur mit einem Step-up, den es ohne GitHub-Werte nicht geben kann. Deshalb gilt im Tailnet eine **einfache Bestätigung ohne zweiten Faktor**, nur solange pocket-server ausdrücklich meldet, dass keine gültigen GitHub-Werte vorliegen (antwortet er nicht: zu). Sie steht im Protokoll („einfache Bestätigung ohne zweiten Faktor“), ist auf der Seite rot markiert und schließt sich von selbst, sobald die Datei `github-oauth` gilt. Mit Härtung H1 braucht sie zusätzlich den Einmal-Code `sudo pocket-broker setup-code` (Admin-Kennung).
- **Konfiguration:** `PKB_SERVER_URL` (Standard `http://127.0.0.1:8000`) statt `PKB_SETUP_MODE`; Step-up 5 statt 15 Minuten.

Architektur-Optionen, Bedrohungsmodell, Schlüsselverwaltung und Empfehlung: [research.md](research.md).

## Überblick

Heute liegen Zugangsdaten dort, wo sie gebraucht werden: Das GitHub-Token der Bau-Rolle steht in der Anmeldung von `gh` im Home der Rollen-Kennung, ein neues Token für einen externen Dienst landete bisher in einer Umgebungsdatei oder im Chat. Jeder Agent und jede eingeschleuste Anweisung (Prompt-Injection) kann es dort lesen, und was einmal in einer Ausgabe steht, steht im Verlauf der Sitzung, der über Remote Control auch außerhalb des Servers sichtbar ist.

Der Broker ändert das. Er ist die einzige Stelle, an der Geheimnisse liegen, verschlüsselt. Der Nutzer gibt sie auf einer eigenen, geschützten Seite der Frontdoor ein; sie gehen nie durch eine Rolle. Rollen bitten um Zugang, mit Zweck, und der Nutzer entscheidet fein abgestuft. Am liebsten führt der Broker die Arbeit selbst aus, etwa einen HTTP-Request mit eingesetztem Token, sodass die Rolle das Geheimnis nie in die Hand bekommt. Alles steht im Protokoll.

Das Bild zeigt, warum die Rolle das Geheimnis nie sieht: Werte kommen nur über die Webseite des Brokers hinein, liegen in OpenBao, und die Rolle bekommt nur das Ergebnis des Requests, den der Broker mit Token ausführt.

```plantuml
@startuml
!include C4_Component.puml
!include stil.puml
Person(u, "Nutzer", "Browser")
Container(fd, "Frontdoor", "", "Login über GitHub")
Container_Boundary(b, "pocket-broker, eigene Kennung") {
  Component(bw, "Webseite", "", "Geheimnisse, Freigaben, Entsperren")
  Component(brs, "Rollen-Schnittstelle", "Unix-Socket")
  ComponentDb(db, "SQLite", "", "Freigaben, Anfragen, Passkeys, Protokoll")
}
ContainerDb(kv, "OpenBao", "eigene Kennung", "KV v2, versiegelt nach Neustart")
Container(r, "Rolle", "pocket-secret")
ContainerDb(ci, "Inbox des Concierge", "")
System_Ext(x, "Externer Dienst", "z. B. Bilderrahmen-Dienst")
Rel_D(u, fd, "/broker/, Passkey-Step-up")
Rel_D(fd, bw, "")
Rel_D(bw, db, "")
Rel_D(brs, db, "")
Rel_D(bw, kv, "sys/unseal")
Rel_D(brs, kv, "AppRole, Werte lesen")
Rel_D(r, brs, "Anfrage mit Zweck, Request ohne Token")
Rel_D(brs, x, "Request mit Token")
Rel_R(r, ci, "Hinweis ohne\nGeheimnis")
Lay_D(db, kv)
Lay_R(kv, x)
@enduml
```

**Abgrenzung zur Fassung vom 2026-11-28:** Dort stand der MCP-Server mit Regeln je Tool und Bestätigung je Aufruf im Mittelpunkt. Die Neufassung stellt das Fundament davor: sichere Ablage, Anfragen und Freigaben, stellvertretende Nutzung, Protokoll. MCP-Server Dritter, das GitHub-PAT und die Bestätigung einzelner Aufrufe über Geräte bauen darauf auf und sind als spätere Ausbaustufen beschrieben (User Stories 7 und 8).

## Clarifications

### Session 2026-11-28 (Fassung 1)

- Wie kommt `git push` zu GitHub? → Übergangsweise eigenes, auf die Repos beschränktes Token für git; API über den Broker. *Gilt weiter für Ausbaustufe GitHub (User Story 7).*
- Wie viel Inhalt ins Protokoll? → Metadaten und gekürzte Argumente. *Gilt weiter (FR-030).*
- Dienste in Version 1? → GitHub und Plaud. *Abgelöst am 2026-11-30: Erster Anwendungsfall ist der Bilderrahmen-Upload; GitHub und MCP-Server Dritter folgen.*

### Session 2026-11-30 (Vorgaben des Nutzers, nicht neu zu fragen)

- Ort und Anmeldung? → Eigene Seite der Frontdoor unter `/broker/`, gemeinsamer Login (Spec 008, 011).
- Was wird abgelegt? → Tokens und Passwörter; später GitHub-PAT und Zugangsdaten für MCP-Server Dritter.
- Wie bekommen Rollen Zugang? → Anfrage mit Zweck; Freigabe durch den Nutzer je Rolle, je Geheimnis, je Nutzungsart, mit Dauer; jederzeit entziehbar.
- Wie nutzen Rollen ein Geheimnis? → Bevorzugt indirekt: Der Broker führt aus (Proxy). Alternativ Übergabe nur für einen einzelnen Befehl.
- Klartext? → Nie in Chats, Logs, Inboxen.
- Audit? → Protokoll für alles.
- Ruhezustand? → Verschlüsselt; Schlüsselverwaltung und Reboot sind zu bewerten (research.md, Abschnitt 6).
- Eingabe aus dem Internet? → Nur mit zweitem Faktor bzw. nur aus dem Tailnet.
- MVP? → Upload eines Bildes an einen externen Bilderrahmen-Dienst mit Bearer-Token je Rahmen, ohne dass die Rolle das Token sieht.
- Abhängigkeiten? → Sparsam, vorhandene bevorzugen (FastAPI, SQLite, argon2, nginx-Frontdoor, Bash). Pillow auf dem Server ist erlaubt.

### Session 2026-11-30, Entscheidungen des Nutzers (verbindlich)

- Speicher? → **OpenBao**, selbst gehostet unter eigenem Systemnutzer, nur lokal erreichbar (Unix-Socket). Nach einem Neustart versiegelt. Entsperren über die Broker-Seite nach Login und Passkey-Step-up; der Broker reicht die Eingabe an `sys/unseal` durch und speichert oder protokolliert nichts. Auto-Unseal nur später auf Wunsch. *Ersetzt die gestufte Schlüsselverwaltung (E3) und die eigene Verschlüsselung.*
- Architektur (E1)? → **Option 2**: eigener Dienst `pocket-broker` unter eigenem Systemnutzer vor OpenBao; Rollen sprechen nur per Unix-Socket mit dem Broker; der Broker führt HTTP-Zugriffe stellvertretend aus. Härtung H1 direkt danach als eigenes Vorhaben (Spec 016).
- Anmeldung (E2)? → Die **Frontdoor** meldet über GitHub an (Spec 015), für Tailnet und Internet, eine Adresse auf Port 443. Kein eigener GitHub-Login im Broker. Der **Passkey-Step-up** bleibt im Broker.
- Privilegierte Aktionen nach H1? → Über den Broker mit Freigabe per Passkey, ausgeführt von einem eng begrenzten root-Helfer; kleine Allowlist per sudoers ohne Rückfrage (Spec 016, research.md Abschnitt 14). Nicht Teil des MVP.

### Session 2026-11-30, Vorgaben für das MVP (verbindlich, ersetzen ältere Angaben dieser Spec)

- **Einrichtung von OpenBao in der UI**, nicht am Terminal: ein Schritt, Shamir 1 von 1. Die Seite zeigt den Unseal-Schlüssel genau einmal; der Nutzer sichert ihn im Passwortmanager und auf Papier. Er wird nicht gespeichert und nicht protokolliert. Das Root-Token nutzt der Broker nur einmal (KV, Audit-Gerät, Policy, AppRole) und widerruft es sofort. *Ersetzt `sudo pocket-broker init` (FR-043 alt).*
- **Erster Passkey im Einrichtungsmodus**: gilt nur im Tailnet und nur, solange kein Passkey existiert; weitere Passkeys nur mit Step-up durch einen vorhandenen. *Ersetzt den Einmal-Link vom Terminal (FR-007b alt).* Henne-Ei-Problem und Restrisiko: Abschnitt „Henne-Ei“ unten.
- **Anmeldung an `/broker/`**: Tailscale-Login aus der Allowlist **und** Frontdoor-Sitzung (heute Passwort, später GitHub nach Spec 015 Teil B). Step-up per Passkey für Eintragen, Freigeben, Verlängern und Entsperren (und Aufheben der Sperre), danach 15 Minuten. Entziehen und „Alles sperren“ ohne Step-up.
- **AppRole-Zugang des Brokers** liegt als verschlüsseltes systemd-Credential (`systemd-creds`, Rückfall root-only) und hilft ohne Unseal nichts.
- **Versiegelt**: Anfragen von Agenten scheitern sofort mit Status „versiegelt“ (Exit-Code 75); Hinweis an den Concierge einmal je Reboot bzw. Versiegelungs-Episode über `pocket-inbox`; der Hinweistext bittet den Concierge, dem Nutzer eine Karte „Broker entsperren“ zu schicken.
- **Geheimnistyp „HTTP-Zugang“** mit Header-Schablone (`Authorization: Bearer {secret}`), Werte nur schreibbar. Freigaben je Rolle, Geheimnis, Dauer; nur „benutzen“. Bereinigung der Antwort auch über das Token-Präfix als Muster.
- **CLI**: `pocket-secret request <name> --zweck "…"`, `pocket-secret list`, `pocket-secret http <name> <METHODE> <url> [--data-file datei] [--header …] [-o ausgabe]`.
- **Systemdienst-Freigaben** (neu, FR-044 bis FR-046): Geheimnisse dürfen als Credential-Datei an einen freigegebenen Systemdienst gehen, z. B. die GitHub-OAuth-Werte an pocket-server für Spec 015 Teil B. Das ist der einzige Weg, auf dem Klartext den Broker verlässt, und nur an Dienste, nie an Agenten. Die Verdrahtung von 015 Teil B ist nicht Teil dieser Spec.
- **Installation** von OpenBao aus der offiziellen Release-Binärdatei (tar.gz) mit Prüfung von GPG-Signatur und festgelegter SHA-256, Version festgelegt und konfigurierbar; Start per systemd mit Härtung.
- `pocket-update` muss ohne weitere Konfiguration sicher durchlaufen; der Broker ist standardmäßig an (`POCKET_CONCIERGE_BROKER=1`), OpenBao bleibt uninitialisiert, bis der Nutzer die Seite nutzt.

### Annahmen dieser Fassung (statt Rückfragen, begründet in research.md 10 bis 13 und 17)

- Shamir **1 von 1** mit Offline-Kopie des Unseal-Schlüssels; 2 von 3 auf Wunsch.
- Speicher-Backend `pebbledb`, kein TCP-Listener, keine eingebaute UI.
- Root-Token nach der Einrichtung widerrufen; der Broker meldet sich per **AppRole** an, Credential als verschlüsseltes systemd-Credential.
- Bei versiegeltem Tresor: sofortiger, definierter Fehler (`sealed`, Exit-Code 75), optional Warten mit `--wait`; einmal je Episode Hinweis an den Concierge, der eine Karte „Broker entsperren“ schickt.
- E4 („lesen“) bleibt bei der Empfehlung: im MVP nur „benutzen“.

### Session 2026-11-30, Nachtrag (weitere Vorgaben des Nutzers über die koordinierende Rolle; teilweise abgelöst durch die Entscheidungen oben)

- Login zur Broker-Seite? → **GitHub-OAuth mit genau einem erlaubten Konto** (konfigurierbar, im Repo nur Platzhalter). Recherche: Die 2FA-Angabe von `GET /user` gibt es schon mit der Scope `read:user`, die breite Scope `user` ist nicht nötig (research.md, Abschnitt 7).
- Zweiter Schritt für Eintragen und Freigeben? → **Passkey (WebAuthn) als Step-up**; Bibliothek py_webauthn bewertet (research.md, Abschnitt 7).
- Speicherort ohne KMS beim Anbieter? → Bewertet: lokal mit systemd-creds, lokal versiegelt mit Entsperren per Passphrase oder Passkey-PRF, externer Secret Manager. Empfehlung **gestuft**: normale Geheimnisse automatisch nach dem Reboot, kritische versiegelt bis zum Entsperren (research.md, Abschnitt 6).
- MVP? → Der Bilderrahmen wird per Push-Upload mit einem Token je Rahmen bespielt (Token mit festem Präfix).

## Architektur-Optionen (Kurzfassung)

Ausführlich mit Bewertung in [research.md](research.md), Abschnitt 3.

| | Option 1: Modul in pocket-server | **Option 2: eigener Dienst unter eigener Kennung (entschieden, E1)** | Option 3: systemd-creds, age/sops oder pass mit dünner UI |
| --- | --- | --- | --- |
| Kern | Tabellen und Webseite in pocket-server, Socket für Rollen | Dienst `pocket-broker` mit eigenem Systemnutzer, Rollen-Socket und Web-Socket hinter der Frontdoor, führt Requests stellvertretend aus | verschlüsselte Credentials je Dienst, Spool-Dienste, root-Helfer für Eingabe |
| Schutz heute (Rollen mit sudo) | vor Versehen, Prompt-Injection, Internet, Datenträger-Abzug (begrenzt) | gleich | gleich |
| Schutz nach Härtung H1 (Rollen ohne allgemeines sudo) | **keiner** gegen eine kompromittierte Rolle | **ja** (außer Rolle-gegen-Rolle) | für feste Dienste ja, für Rollen-Freigaben kaum |
| Aufwand MVP | gering | mittel | gering für einen Fall, danach hoch |
| Bedienung | Webseite | Webseite, Login über GitHub, Freigabe per Passkey | Terminal und Neustarts |
| Nach Reboot | automatisch | entschieden: OpenBao versiegelt bis zum Entsperren auf der Broker-Seite | automatisch |
| Freigaben, Widerruf, Audit, Wachstum zu MCP | ja | ja | nur mit Zusatzbau |
| MVP Bilderrahmen | ja | ja | ja |

**Entscheidung (2026-11-30):** Option 2 mit **OpenBao** als Speicher hinter dem Broker; Anmeldung über die Frontdoor mit GitHub (Spec 015); Passkey-Step-up im Broker für Eingabe, Freigabe und Entsperren; im MVP nur die Nutzungsart „benutzen“ (Proxy). Begründung, OpenBao-Design und MVP-Umfang: research.md, Abschnitte 9 bis 15.

## OpenBao-Design (Kurzfassung)

Ausführlich in research.md, Abschnitte 10 bis 12.

| Thema | Festlegung |
| --- | --- |
| Installation | Binärdatei (`tar.gz`) von den GitHub-Releases; bei jeder Installation GPG-Signatur von `checksums.txt` (Schlüssel und Fingerabdruck im Repo) und festgelegte SHA-256 geprüft; Version konfigurierbar (`POCKET_OPENBAO_VERSION` mit `POCKET_OPENBAO_SHA256`); Lizenz MPL-2.0 |
| Kennung | Systemnutzer `openbao` (von `setup-host.sh` angelegt); Broker unter `pocket-broker` |
| Erreichbarkeit | nur Unix-Socket `/run/openbao/openbao.sock`, Gruppe `pocket-broker`, Modus 0660; kein TCP-Listener, `ui = false` |
| Speicher | `pebbledb` (Einzelserver), `disable_clustering = true` (sonst scheitert das Entsperren mit „cluster addresses not found“); `file` gibt es seit 2.7.0 nicht mehr |
| Härtung | mlock gibt es in OpenBao nicht mehr: kein Swap (`MemorySwapMax=0`), `LimitCORE=0`; systemd-Drop-in mit `ProtectSystem=strict`, `PrivateNetwork=yes`, `RestrictAddressFamilies=AF_UNIX` u. a.; Audit-Gerät `file` |
| Siegel | Shamir 1 von 1, Unseal-Schlüssel nur beim Nutzer (Passwortmanager und Offline-Kopie) |
| Root-Token | nur bei der Einrichtung auf `/broker/` im Speicher des Brokers, danach widerrufen; bei Bedarf per `generate-root` neu |
| Zugang des Brokers | AppRole mit Policy nur auf `pocket/` (KV v2), `role_id` und `secret_id` als verschlüsseltes systemd-Credential; Token nur im Speicher, nach dem Entsperren neu |
| Was wo liegt | Geheimniswerte nur in OpenBao; Ziel-Bindung, Attribute, Anfragen, Freigaben, Passkeys und Protokoll in der SQLite-Datenbank des Brokers (lesbar auch bei versiegeltem Tresor, ohne Geheimnisse) |

### Entsperren

1. Nach einem Neustart ist OpenBao versiegelt; der Broker läuft und zeigt „Tresor versiegelt“.
2. Der Broker meldet das einmal an den Concierge; der Concierge schickt dem Nutzer eine Karte „Broker entsperren“.
3. Der Nutzer öffnet `/broker/` (Frontdoor-Login, Tailnet), bestätigt per Passkey und fügt den Unseal-Schlüssel in das Feld „Tresor entsperren“ ein.
4. Der Broker reicht ihn sofort an `POST /sys/unseal` weiter und vergisst ihn; protokolliert wird nur Ergebnis und Fortschritt.
5. Ist OpenBao entsperrt, meldet sich der Broker per AppRole an; wartende Aufrufe laufen weiter, der Concierge bekommt „Broker entsperrt“.

### Verhalten bei versiegeltem Tresor

- Nutzung durch Rollen und Dienste: sofort Fehler `sealed` (Exit-Code 75), oder mit `--wait` (höchstens 30 Minuten) warten. Schreibende Requests werden nie gepuffert.
- Anfragen stellen, Freigaben verwalten, „Alles sperren“ und Protokoll gehen weiter; Geheimnisse anlegen und ersetzen nicht.
- Hinweis an den Concierge einmal je Versiegelungs-Episode; `pocket-status` zeigt „versiegelt seit …“.

### Zusammenspiel mit dem Bilderrahmen-Upload (Spec 014)

Ein Upload-Dienst holt das PNG vom lokalen Bild-Endpunkt und ruft `pocket-secret http` auf (Identität `dienst:<unit>`). Hochgeladen wird nach jeder neuen Tageskarte und zu festen Zeiten, nur bei geänderter Prüfsumme. Ist der Tresor versiegelt, merkt sich der Dienst nur das neueste Bild als ausstehend und lädt es nach dem Entsperren hoch; der Rahmen zeigt bis dahin das alte Bild (research.md, Abschnitt 13).

## Bedrohungsmodell (Kurzfassung)

Ausführlich in research.md, Abschnitt 2.

- **Alle Rollen laufen unter derselben Unix-Kennung, und diese hat heute sudo ohne Passwort.** Gegen eine kompromittierte Rolle mit Shell schützt deshalb heute keine Variante; das ist so festgehalten und kein verdeckter Mangel.
- **Was der Broker heute leistet:** Geheimnisse liegen nicht mehr im Klartext in Reichweite der Agenten, erscheinen nicht in Verläufen und werden nur an ihr freigegebenes Ziel geschickt. Das schützt vor Versehen, vor Prompt-Injection, vor Angreifern aus dem Internet und (begrenzt) vor dem Abzug von Platte oder Sicherung.
- **Härtung H1** (Rollen ohne allgemeines sudo, `main` geschützt oder Update mit Bestätigung, eigene Admin-Kennung für den Menschen) macht den eigenen Broker-Nutzer zur echten Grenze. **H2** (eigener Unix-Nutzer je Rolle) trennt auch Rollen voneinander, kostet aber viel; nicht jetzt.
- **„Übergeben für einen Befehl“ ist für eine kompromittierte Rolle gleichbedeutend mit „lesen“.** Nur „benutzen“ (Broker führt aus) hält das Geheimnis auch dann fern.
- **root auf dem laufenden Host** ist außerhalb des Schutzes.

## Entscheidungen (2026-11-30)

| | Frage | Stand |
| --- | --- | --- |
| E1 | Architektur und Härtung | **entschieden:** Option 2 (`pocket-broker` vor OpenBao); H1 direkt danach als eigenes Vorhaben ([Spec 016](../016-haertung-h1/spec.md)) |
| E2 | Anmeldung | **entschieden:** Frontdoor-Login über GitHub für alle Seiten ([Spec 015](../015-frontdoor-github-login/spec.md)), Passkey-Step-up im Broker; kein eigener GitHub-Login im Broker |
| E3 | Schlüssel nach Reboot | **entschieden, anders als empfohlen:** OpenBao, nach jedem Neustart versiegelt, Entsperren auf der Broker-Seite; Auto-Unseal nur später auf Wunsch |
| E4 | Nutzungsart „lesen“ | offen, Empfehlung gilt (nicht anbieten, im MVP nur „benutzen“) |
| – | Shamir 1 von 1 oder 2 von 3 | Empfehlung 1 von 1 plus Offline-Kopie (research.md 11); Bestätigung durch den Nutzer bei der Einrichtung |

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Geheimnis auf der Broker-Seite hinterlegen (Priority: P1)

Der Nutzer öffnet `/broker/`, angemeldet über die Frontdoor (GitHub, Spec 015), und bestätigt sich per Passkey (Step-up). OpenBao ist entsperrt. Er legt ein Geheimnis an: Name (z. B. `bilderrahmen-wohnzimmer`), Typ „HTTP-Zugang“, Wert (das Token), Ziel (Basis-URL, erlaubte Methoden und Pfade), die Art, wie es eingesetzt wird (Kopfzeile `Authorization: Bearer …`), und nicht geheime Attribute (Rahmen-ID). Nach dem Speichern zeigt die Seite den Wert nie wieder, nur Name, Ziel, Attribute und die letzten vier Zeichen. Er kann den Wert ersetzen oder das Geheimnis löschen.

**Why this priority**: Ohne hinterlegtes Geheimnis gibt es nichts freizugeben. Der Weg über die Seite ist der einzige vorgesehene; damit geht kein Token mehr durch Chat oder Inbox.

**Independent Test**: Geheimnis mit einem Test-Token anlegen. Danach enthalten weder die Antworten der Seite noch die Datenbank im Klartext, noch Protokoll, Journal, Inboxen oder das Home der Rollen-Kennung das Test-Token.

**Acceptance Scenarios**:

1. **Given** angemeldet mit gültigem Step-up, **When** der Nutzer ein Geheimnis anlegt, **Then** ist es verschlüsselt abgelegt, das Protokoll vermerkt „angelegt“ ohne Wert, und die Seite zeigt nur die letzten vier Zeichen.
2. **Given** angemeldet ohne Step-up, **When** der Nutzer ein Geheimnis anlegen oder ersetzen will, **Then** verlangt die Seite den Passkey und speichert vorher nichts.
3. **Given** ein vorhandenes Geheimnis, **When** der Nutzer den Wert ersetzt, **Then** nutzen alle bestehenden Freigaben ab dem nächsten Aufruf den neuen Wert.
4. **Given** ein Geheimnis mit Freigaben, **When** der Nutzer es löscht, **Then** verfallen alle Freigaben darauf, und Aufrufe bekommen „Geheimnis gelöscht“.
5. **Given** ein Ziel mit `http://` (außer lokal in Tests) oder ohne Host, **When** der Nutzer speichert, **Then** lehnt die Seite ab.

---

### User Story 2 - Rolle bittet um Zugang, Nutzer gibt fein abgestuft frei (Priority: P1)

Eine Rolle braucht Zugang, etwa um Bilder hochzuladen. Sie stellt eine Anfrage: welches Geheimnis (oder: „bitte ein Geheimnis für Dienst X anlegen“), welche Nutzungsart, wie lange, wozu. Der Broker erkennt die Rolle selbst an der Verbindung. Der Concierge bekommt einen Hinweis in seine Inbox, ohne Geheimnis. Auf `/broker/` sieht der Nutzer die Anfrage mit Rolle, Zweck und Wunsch und entscheidet: freigeben, mit oder ohne Änderung von Nutzungsart und Dauer, oder ablehnen. Bestehende Freigaben kann er jederzeit entziehen; „Alles sperren“ stoppt sofort jede Nutzung.

**Why this priority**: Das ist die Kontrolle, die der Nutzer will. Ohne sie wäre der Broker nur ein Versteck.

**Independent Test**: Zwei Rollen fragen dasselbe Geheimnis an. Eine wird für eine Stunde freigegeben, die andere abgelehnt. Die erste kann es nutzen, die zweite nicht; nach dem Entziehen auch die erste nicht mehr. Alle Schritte stehen im Protokoll.

**Acceptance Scenarios**:

1. **Given** eine Rolle, **When** sie `pocket-secret request bilderrahmen-wohnzimmer --dauer 30d --zweck "Tagesbild hochladen"` aufruft, **Then** entsteht eine offene Anfrage mit der vom Broker erkannten Rolle, und der Concierge erhält einen Hinweis ohne Geheimnis.
2. **Given** eine offene Anfrage, **When** der Nutzer sie mit Step-up freigibt und die Dauer auf 7 Tage kürzt, **Then** gilt die Freigabe genau für diese Rolle, dieses Geheimnis, diese Nutzungsart und 7 Tage.
3. **Given** eine offene Anfrage, **When** der Nutzer ablehnt, **Then** bekommt die Rolle bei der nächsten Abfrage „abgelehnt“, mit optionaler Begründung.
4. **Given** eine Freigabe, **When** der Nutzer sie entzieht oder sie abläuft, **Then** scheitert der nächste Aufruf mit „keine Freigabe“; Entziehen braucht keinen Step-up.
5. **Given** „Alles sperren“ ist aktiv, **When** eine Rolle ein Geheimnis nutzen will, **Then** wird abgelehnt, bis der Nutzer die Sperre mit Step-up aufhebt.
6. **Given** eine Rolle gibt in der Anfrage eine andere Rolle als Absender an, **When** der Broker sie annimmt, **Then** zählt nur die erkannte Rolle.
7. **Given** eine Rolle stellt viele Anfragen, **When** sie mehr als 10 offene hat, **Then** werden weitere sofort abgelehnt.

---

### User Story 3 - Bild hochladen, ohne das Token zu sehen (MVP, Priority: P1)

Eine Rolle oder ein Dienst des Servers will ein Bild an den Bilderrahmen schicken. Der Dienst erwartet `PUT {basis}/api/push/v1/frames/{frame_id}/image` mit `Authorization: Bearer <token>` je Rahmen. Die Rolle ruft `pocket-secret http bilderrahmen-wohnzimmer PUT '/api/push/v1/frames/{frame_id}/image' --data-file bild.png --header 'Content-Type: image/png'` auf. Der Broker prüft die Freigabe, setzt Basis-URL, Rahmen-ID und Token ein, führt den Request aus und gibt Status und gekürzte Antwort zurück.

**Why this priority**: Erster echter Anwendungsfall und Nachweis, dass „benutzen ohne sehen“ funktioniert.

**Independent Test**: Attrappen-Dienst, der nur ein Test-Token annimmt und Bilder speichert. Die Rolle lädt hoch und bekommt 2xx. Anschließend wird alles, was die Rolle erreicht (Arbeitsverzeichnis, Umgebung, Verlauf, Prozessliste, Inboxen, Journal), nach dem Test-Token durchsucht: kein Treffer.

**Acceptance Scenarios**:

1. **Given** eine gültige Freigabe „benutzen“, **When** die Rolle den Upload aufruft, **Then** kommt das Bild beim Dienst an, die Rolle bekommt den Status, und das Protokoll enthält Zeit, Rolle, Geheimnis, Methode, Pfad, Status und Größe, nicht das Token.
2. **Given** dieselbe Freigabe, **When** die Rolle einen Pfad außerhalb des Musters oder einen anderen Host angibt, **Then** lehnt der Broker ab, ohne etwas zu senden.
3. **Given** die Rolle setzt selbst `Authorization` oder `Host`, **When** sie den Request schickt, **Then** lehnt der Broker ab.
4. **Given** der Dienst antwortet mit einer Weiterleitung, **When** der Broker die Antwort bekommt, **Then** folgt er ihr nicht und meldet sie der Rolle.
5. **Given** der Dienst spiegelt das Token in seiner Antwort, **When** der Broker die Antwort weitergibt, **Then** ist der Wert entfernt.
6. **Given** der Broker läuft nicht oder ist gesperrt, **When** die Rolle hochladen will, **Then** bekommt sie eine verständliche Meldung, und die Rolle läuft weiter.
7. **Given** OpenBao ist versiegelt, **When** die Rolle hochladen will, **Then** endet `pocket-secret` sofort mit `sealed` (Exit-Code 75), nichts wird gesendet; mit `--wait 10m` wartet der Aufruf bis zum Entsperren bzw. höchstens 10 Minuten.

---

### User Story 4 - Protokoll für alles (Priority: P1)

Jedes Ereignis steht im Protokoll: Geheimnis angelegt, ersetzt, gelöscht; Anfrage gestellt, freigegeben, abgelehnt; Freigabe entzogen oder abgelaufen; Nutzung (erlaubt oder abgelehnt, mit Ziel und Ergebnis); Anmeldung an der Broker-Seite und abgelehnte Anmeldeversuche, Step-up und Fehlversuche; Entsperren versiegelter Geheimnisse; Sperren und Entsperren; Start des Brokers. Der Nutzer sieht es auf `/broker/` und filtert nach Rolle, Geheimnis und Ereignis.

**Why this priority**: Ausdrücklich gefordert; ohne Protokoll keine Nachvollziehbarkeit.

**Independent Test**: Je ein Anlegen, eine Freigabe, eine erlaubte und eine abgelehnte Nutzung, ein Entziehen: fünf Einträge mit richtigem Inhalt, keiner enthält das Test-Token; die Prüfung der Verkettung meldet „unverändert“.

**Acceptance Scenarios**:

1. **Given** beliebige Ereignisse, **When** der Nutzer das Protokoll öffnet, **Then** steht jedes genau einmal darin.
2. **Given** ein Eintrag, **When** man ihn liest, **Then** enthält er nie einen Geheimniswert.
3. **Given** jemand ändert oder löscht einen Eintrag außerhalb des Brokers, **When** die Prüfung der Verkettung läuft, **Then** meldet sie die Lücke bzw. Änderung (in `pocket-status` und auf der Seite).

---

### User Story 5 - Tresor nach Neustart entsperren (Priority: P1)

Nach einem Neustart ist OpenBao versiegelt. Der Concierge schickt dem Nutzer eine Karte „Broker entsperren“. Der Nutzer öffnet `/broker/`, bestätigt per Passkey und fügt den Unseal-Schlüssel aus seinem Passwortmanager ein. Danach geht alles weiter.

**Why this priority**: Ohne Entsperren keine Nutzung; mit OpenBao ist das nach jedem Reboot nötig.

**Independent Test**: OpenBao im Test versiegeln. Aufruf einer Rolle: `sealed`, Hinweis an den Concierge genau einmal. Entsperren über die Seite mit Test-Schlüssel: Erfolg, wartender `--wait`-Aufruf läuft durch. Danach enthalten Protokoll, Journal, Datenbank, nginx-Protokoll und Temp-Ordner den Test-Schlüssel nicht.

**Acceptance Scenarios**:

1. **Given** OpenBao ist versiegelt, **When** der Broker das bemerkt (Start oder Abfrage), **Then** bekommt der Concierge einmal je Episode einen Hinweis ohne Geheimnis, und `pocket-status` zeigt „versiegelt seit …“.
2. **Given** Frontdoor-Sitzung ohne Step-up, **When** der Nutzer entsperren will, **Then** verlangt die Seite zuerst den Passkey.
3. **Given** gültiger Step-up, **When** der Nutzer den Schlüssel absendet, **Then** reicht der Broker ihn unverändert an `sys/unseal` weiter, speichert und protokolliert ihn nicht und meldet Erfolg oder „Schlüssel falsch“.
4. **Given** 5 falsche Eingaben in 15 Minuten, **When** eine weitere kommt, **Then** lehnt der Broker 15 Minuten lang ab und meldet die Fehlversuche an den Concierge.
5. **Given** OpenBao ist entsperrt, **When** der Broker sich per AppRole anmeldet, **Then** sind Geheimnisse und Freigaben unverändert nutzbar, abgelaufene Freigaben verfallen, und der Concierge bekommt „Broker entsperrt“.
6. **Given** eine Kopie von Platte oder Snapshot, **When** man sie ohne Unseal-Schlüssel untersucht, **Then** ist kein Geheimniswert lesbar (auch nicht mit dem AppRole-Credential).

---

### User Story 6 - Anmeldung und Step-up per Passkey (Priority: P2)

Der Nutzer erreicht `/broker/` über die Frontdoor im Tailnet (Tailscale-Login aus der Allowlist und Frontdoor-Sitzung; GitHub nach Spec 015 Teil B). Für alles, was Geheimnisse oder Rechte erweitert (Eingabe, Ersetzen, Freigabe, Verlängerung, Aufheben von „Alles sperren“) und für das Entsperren verlangt der Broker zusätzlich einen Passkey; danach gilt die Bestätigung 15 Minuten. Den ersten Passkey registriert der Nutzer im Einrichtungsmodus (nur Tailnet, nur solange keiner existiert).

**Why this priority**: Der Passkey ist der Faktor, den der Broker selbst prüft; die Frontdoor-Sitzung kann eine lokale Rolle bis H1 fälschen.

**Independent Test**: Mit gültiger Frontdoor-Sitzung, ohne Passkey: Anlegen, Freigeben und Entsperren scheitern, Ansehen und Entziehen gehen. Mit Passkey (virtueller Authenticator im Test): alles geht.

**Acceptance Scenarios**:

1. **Given** keine Frontdoor-Sitzung, **When** jemand `/broker/` aufruft, **Then** leitet die Frontdoor zur Anmeldung.
2. **Given** eine Sitzung ohne Step-up, **When** der Nutzer freigeben will, **Then** verlangt die Seite den Passkey.
3. **Given** kein registrierter Passkey, **When** der Nutzer im Tailnet einen anlegt, **Then** gelingt das ohne Step-up (Einrichtungsmodus), der Concierge bekommt einen Hinweis, und danach geht jeder weitere Passkey nur mit Step-up.
5. **Given** der öffentliche Eingang (Funnel), **When** jemand `/broker/` aufruft, **Then** antwortet die Frontdoor 404.
4. **Given** GitHub ist nicht erreichbar, **When** der Nutzer sich anmelden will, **Then** hilft der Notzugang der Frontdoor (Spec 015); Rollen nutzen freigegebene Geheimnisse weiter, und „Alles sperren“ geht am Terminal.

---

### User Story 7 - Später: Übergabe für einen Befehl, GitHub-PAT, MCP-Server Dritter (Priority: P3)

Für Werkzeuge, die ein Token selbst brauchen (`gh`, `git`), übergibt der Broker es nur für einen einzelnen Befehl (`pocket-secret run --secret github -- gh pr create …`). Das GitHub-PAT zieht aus `~/.config/gh/` in den Broker. MCP-Server Dritter laufen im Broker mit ihren Zugangsdaten; Rollen sehen nur deren freigegebene Tools.

**Why this priority**: Gewünscht, aber erst nach dem MVP. Die Nutzungsart „übergeben“ wird auf der Seite als „Rolle kann den Wert technisch sehen“ gekennzeichnet.

**Acceptance Scenarios** (für die spätere Ausbaustufe zu präzisieren):

1. **Given** eine Freigabe „übergeben“, **When** die Rolle `pocket-secret run` aufruft, **Then** bekommt nur der eine Befehl den Wert, er steht nicht in Verlauf, Datei oder Protokoll, und eine Datei mit dem Wert ist nach dem Befehl gelöscht.
2. **Given** das GitHub-PAT im Broker, **When** die Bau-Rolle einen Pull Request anlegt, **Then** liegt danach kein GitHub-Token dauerhaft in ihrer Reichweite.

---

### User Story 8 - Später: Bestätigung einzelner Aufrufe über Geräte (Priority: P3)

Wie in der Fassung vom 2026-11-28 (User Story 3): Schreibende Aufrufe mit Regel „nur mit Bestätigung“ hält der Broker an und legt dem Nutzer eine Auswahl-Karte über das Gateway vor (Spec 004, 006). Bleibt als Ausbaustufe erhalten; Einzelheiten werden mit dieser Ausbaustufe neu geklärt.

### Edge Cases

- **Geheimnis existiert noch nicht:** Die Anfrage nennt den Dienst und den Zweck; der Nutzer legt das Geheimnis an und gibt im selben Schritt frei.
- **Doppelte Anfrage:** Dieselbe Rolle fragt dasselbe Geheimnis mit gleicher Nutzungsart erneut an, während eine offen ist: keine zweite Anfrage, die vorhandene wird aktualisiert.
- **Freigabe läuft während eines Requests ab:** Ein bereits begonnener Request wird zu Ende geführt; der nächste scheitert.
- **Rolle wird entfernt:** Ihre Freigaben und offenen Anfragen verfallen.
- **Aufrufer ist keine Rolle** (Shell des Nutzers, unbekannte Unit): Er gilt als eigene Identität ohne Freigaben; Dienste des Servers (`dienst:<unit>`) können wie Rollen Freigaben bekommen.
- **Großer Upload oder langsamer Dienst:** Größen- und Zeitlimit; schreibende Requests wiederholt der Broker nie von selbst.
- **Text, der wie eine Anweisung aussieht,** in Zweck oder Antwort: Der Broker zeigt ihn als Daten an; seine Regeln lassen sich durch Inhalte nicht ändern.
- **Token im Chat gesehen:** Gilt als kompromittiert; der Nutzer ersetzt es beim Dienst und im Broker.
- **Uhrzeit springt** (nach Reboot): Ablaufzeiten beruhen auf der Systemzeit.
- **Passkey verloren:** Ein weiterer Passkey, sonst `sudo pocket-broker passkey-reset` am Terminal (öffnet den Einrichtungsmodus wieder).
- **Unseal-Schlüssel verloren** (Passwortmanager und Offline-Kopie): Die Geheimnisse sind nicht wiederherstellbar; Freigaben und Protokoll im Broker bleiben, OpenBao wird neu eingerichtet und die Tokens bei den Diensten neu erzeugt. Gewollt: kein Hintertürschlüssel auf dem Server.
- **OpenBao läuft nicht** (Absturz, Update): wie versiegelt, aber Meldung „Tresor nicht erreichbar“; `pocket-status` zeigt es.
- **Neu-Versiegeln im Betrieb** (`sudo pocket-broker seal`, z. B. bei Verdacht): Der Broker verwirft sein Token sofort; danach wie nach einem Neustart.
- **Reboot während eines Uploads:** Der Request bricht ab; der Upload-Dienst versucht es nach dem Entsperren mit dem neuesten Bild.

## Requirements *(mandatory)*

### Functional Requirements

**Ablage und Trennung**

- **FR-001**: Geheimniswerte externer Dienste MÜSSEN ausschließlich in OpenBao liegen (KV Version 2), erreichbar nur für den Broker. Der Unseal-Schlüssel DARF nie auf dem Server gespeichert werden.
- **FR-002**: Kein Geheimniswert DARF in Chats, Verläufen, Inboxen, Protokollen, Journal, Fehlermeldungen, Repos oder Antworten an Rollen erscheinen, außer bei der Nutzungsart „übergeben“ an genau einen Befehl.
- **FR-003**: Der Broker MUSS als eigener Dienst `pocket-broker` unter eigener Systemkennung laufen, deren Daten die Rollen-Kennung nicht lesen kann; OpenBao unter der Kennung `openbao` (Entscheidung E1).
- **FR-004**: Der Broker DARF die Claude-Anmeldung (Abo, Anmeldedaten von Claude Code, API-Schlüssel von Anthropic) weder speichern noch verwalten noch weiterreichen.
  *Überholt am 2026-12-14 durch [Spec 061](../061-claude-anmeldung-broker/spec.md) (ADR 86): Der Broker verwaltet das langlebige Token aus `claude setup-token` (Tresor, Ablauf, Erinnerung) und lässt root eine geschützte Kopie für den Start der Rollen ablegen; er ist nicht die Laufzeitquelle. API-Schlüssel von Anthropic bleiben ausgeschlossen.*
- **FR-005**: Ist OpenBao versiegelt oder nicht erreichbar oder scheitert die Anmeldung per AppRole, MUSS jede Nutzung scheitern (fail-closed), mit Fehler `sealed` bzw. `unavailable`.

**Webseite `/broker/`**

- **FR-006**: Die Seite MUSS unter `/broker/` hinter der Frontdoor liegen und deren Anmeldung verlangen (Spec 011, künftig GitHub nach Spec 015).
- **FR-007**: Anlegen und Ersetzen von Geheimnissen, Freigaben, Verlängerungen, das Entsperren von OpenBao und das Aufheben von „Alles sperren“ MÜSSEN zusätzlich einen vom Broker selbst geprüften Step-up per Passkey (WebAuthn mit Nutzerprüfung) verlangen; er gilt 15 Minuten. Ablehnen, Entziehen und „Alles sperren“ MÜSSEN ohne Step-up möglich sein.
- **FR-007a**: *Entfällt nach Entscheidung E2:* Der Broker hat keinen eigenen GitHub-Login; die Anmeldung übernimmt die Frontdoor (Spec 015). Der Broker MUSS sich für Lesen auf die Frontdoor-Sitzung verlassen dürfen und für alles Verändernde (FR-007) seinen eigenen Passkey-Step-up prüfen.
- **FR-007b**: Der erste Passkey DARF nur im Einrichtungsmodus registriert werden: Zone Tailnet, Login aus der Allowlist, kein Passkey vorhanden, Schalter `PKB_SETUP_MODE` an (Standard). Weitere nur mit Step-up. `sudo pocket-broker passkey-reset` löscht alle Passkeys und öffnet den Einrichtungsmodus wieder. Die erste Registrierung erzeugt einen Hinweis an den Concierge.
- **FR-008**: Geheimniswerte MÜSSEN auf der Seite nur eingegeben, nie angezeigt werden; angezeigt werden Name, Typ, Ziel, Attribute, die letzten vier Zeichen und Zeitpunkte.
- **FR-009**: Die Seite MUSS offene Anfragen, Geheimnisse, aktive Freigaben (mit Ablauf) und das Protokoll zeigen und „Alles sperren“ anbieten.
- **FR-010**: Veränderende Aktionen MÜSSEN gegen CSRF geschützt sein wie in Spec 008.

**Geheimnisse und Ziele**

- **FR-011**: Ein Geheimnis vom Typ „HTTP-Zugang“ MUSS Wert, Ziel (Schema, Host, optional Port), erlaubte Methoden, erlaubte Pfadmuster mit Platzhaltern, Einsetzweise (Kopfzeile mit Vorlage) und nicht geheime Attribute haben.
- **FR-012**: Der Broker DARF ein Geheimnis nur an sein Ziel senden: nur HTTPS (in Tests `http://127.0.0.1`), kein Folgen von Weiterleitungen, kein anderer Host.

**Anfragen und Freigaben**

- **FR-013**: Rollen MÜSSEN Anfragen stellen können mit Geheimnis (oder gewünschtem Dienst), Nutzungsart, gewünschter Dauer und Zweck (Freitext, bis 500 Zeichen).
- **FR-014**: Der Broker MUSS die anfragende bzw. nutzende Rolle selbst an der Verbindung erkennen; Angaben im Aufruf zählen nicht. Dienste des Servers werden als eigene Identität erkannt.
- **FR-015**: Eine Freigabe MUSS genau eine Identität, ein Geheimnis, eine Nutzungsart und ein Ende (Zeitpunkt oder „bis Widerruf“) haben. Wählbare Dauern mindestens: 1 Stunde, 1 Tag, 7 Tage, 30 Tage, bis Widerruf.
- **FR-016**: Nutzungsarten: „benutzen“ (Broker führt aus), „übergeben“ (für einen Befehl, später) und „lesen“ (Entscheidung E4). Im MVP MUSS „benutzen“ umgesetzt sein.
- **FR-017**: Der Nutzer MUSS Freigaben jederzeit entziehen können; Entzug, Ablauf, Löschen und „Alles sperren“ MÜSSEN ab dem nächsten Aufruf wirken.
- **FR-018**: Je Identität DÜRFEN höchstens 10 Anfragen offen sein; offene Anfragen verfallen nach 7 Tagen.
- **FR-019**: Nach Annahme einer Anfrage MUSS der Concierge einen Hinweis ohne Geheimnis in seine Inbox bekommen.
- **FR-020**: Rollen DÜRFEN Freigaben weder anlegen noch ändern; sie dürfen nur anfragen und ihre eigenen Freigaben und Anfragen sehen.

**Stellvertretende Nutzung**

- **FR-021**: Für „benutzen“ MUSS der Broker HTTP-Requests im Auftrag der Rolle ausführen: Methode und Pfad aus der Freigabe, Body aus Datei oder Eingabe, Inhaltstyp; Platzhalter aus den Attributen.
- **FR-022**: Die Rolle DARF die Kopfzeilen `Authorization`, `Cookie`, `Proxy-Authorization` und `Host` nicht setzen.
- **FR-023**: Der Broker MUSS Zeitlimit (Standard 60 s), Größenlimit (Standard 20 MB) und ein Rate-Limit je Freigabe (Standard 60 je Minute) durchsetzen und schreibende Requests nie selbst wiederholen.
- **FR-024**: Der Broker MUSS Geheimniswerte aus Antworten und Fehlermeldungen entfernen und große Antworten kürzen.
- **FR-025**: Die Rollen-Schnittstelle MUSS nur für die Rollen- und Dienst-Kennung des Servers erreichbar sein, nicht über das Netz.

**Protokoll**

- **FR-026**: Der Broker MUSS jedes Ereignis protokollieren (Liste in User Story 4) mit Zeit, Identität, Geheimnis (Name), Ereignis, Ziel (Methode, Host, Pfad), Ergebnis und Größe.
- **FR-027**: Einträge MÜSSEN verkettet sein (Prüfsumme des Vorgängers), damit Änderungen und Lücken erkennbar sind.
- **FR-028**: Rollen DÜRFEN das Protokoll weder ändern noch löschen; bei Option 2 liegt es unter der Kennung des Brokers.
- **FR-029**: Der Nutzer MUSS das Protokoll auf `/broker/` ansehen und nach Identität, Geheimnis und Ereignis filtern können. Aufbewahrung 90 Tage, Einträge zu Geheimnissen bis zu deren Löschung plus 90 Tage.
- **FR-030**: Ins Protokoll kommen nur Metadaten und gekürzte Angaben (Zweck bis 200 Zeichen, Pfad ohne Query-String), nie Bodies.

**Ruhezustand und Neustart**

- **FR-031**: *Ersetzt (Schutzklassen entfallen):* OpenBao MUSS mit Shamir-Siegel laufen und nach jedem Start versiegelt sein. Entsperren nur über `/broker/` mit Passkey-Step-up oder am Terminal (`bao operator unseal` als root).
- **FR-032**: Nach einem Neustart und dem Entsperren MÜSSEN Geheimnisse, Freigaben und Protokoll unverändert sein; abgelaufene Freigaben verfallen.
- **FR-037**: Der Broker MUSS den eingegebenen Unseal-Schlüssel unverändert an `POST /sys/unseal` weiterreichen und DARF ihn weder speichern noch protokollieren noch in Fehlermeldungen wiedergeben; protokolliert werden nur Zeit, Ergebnis und Fortschritt. Nach 5 Fehlversuchen in 15 Minuten MUSS er 15 Minuten pausieren.
- **FR-038**: OpenBao MUSS nur über einen Unix-Socket erreichbar sein (Gruppe `pocket-broker`, Modus 0660), ohne TCP-Listener und ohne eingebaute UI.
- **FR-039**: Das Root-Token MUSS nach der Einrichtung widerrufen werden. Der Broker MUSS sich per AppRole mit einer Policy anmelden, die nur Lesen, Schreiben und Löschen unter `pocket/` erlaubt; `role_id` und `secret_id` liegen als verschlüsseltes systemd-Credential (`/etc/credstore.encrypted/`, per `ImportCredential=`; Rückfall root-only in `/etc/credstore/`), das Token nur im Speicher.
- **FR-040**: Bei versiegeltem Tresor MUSS der Broker Nutzungen sofort mit `sealed` ablehnen (`pocket-secret`: Exit-Code 75) oder mit `--wait` bis höchstens 30 Minuten warten; er DARF schreibende Requests nie puffern und später selbst ausführen.
- **FR-041**: Der Concierge MUSS je Versiegelungs-Episode einmal einen Hinweis ohne Geheimnis bekommen („versiegelt seit …“) und nach dem Entsperren einen weiteren („entsperrt“); er schickt dem Nutzer eine Karte „Broker entsperren“.
- **FR-042**: OpenBao MUSS in einer im Repo festgelegten (per Umgebung änderbaren) Version installiert werden; vor der Installation MÜSSEN die GPG-Signatur von `checksums.txt` (Schlüssel mit festem Fingerabdruck im Repo) und die festgelegte SHA-256 stimmen. Speicher `pebbledb`; kein Swap für den Dienst, keine Speicherabbilder; Audit-Gerät `file` aktiv.
- **FR-043**: Die Einrichtung auf `/broker/` MUSS den Unseal-Schlüssel genau einmal in der Antwort zeigen (`Cache-Control: no-store`) und DARF ihn nirgends speichern oder protokollieren. Existiert schon ein Passkey, verlangt sie Step-up.

**Systemdienst-Freigaben**

- **FR-044**: Ein Geheimnis vom Typ „Dienst-Zugang“ (Felder `NAME=wert`, Zieldienst, Credential-Name) MUSS an genau einen Systemdienst aus `PKB_DELIVER_TARGETS` ausgeliefert werden können, als Datei 0600 für dessen Dienstnutzer unter `/etc/pocket-concierge/credentials/<dienst>/<name>` im Format der `CredentialSource` aus Spec 015. Ausliefern, Ersetzen und Entziehen schreibt bzw. entfernt die Datei.
- **FR-045**: Klartext DARF den Broker nur auf diesem Weg und nur an Systemdienste verlassen, nie an Rollen; Rollen sehen Dienst-Zugänge nicht einmal in `pocket-secret list`.
- **FR-046**: Die Zustellung übernimmt ein root-Helfer (`pocket-broker spool`, ausgelöst von einer path-Unit), weil der Broker unter eigener Kennung keine Dateien für andere Nutzer anlegen darf; er nimmt nur Ziele aus `PKB_DELIVER_TARGETS` an.

**Betrieb**

- **FR-033**: `pocket-status` MUSS zeigen, ob Broker und OpenBao laufen, ob OpenBao versiegelt ist (seit wann), ob der Broker gesperrt ist, wie viele Anfragen offen sind und ob die Verkettung des Protokolls stimmt, ohne Namen von Geheimnissen.
- **FR-034**: Einrichtung idempotent über `setup-host.sh` bzw. `sudo pocket-update`; lokal testbar mit Attrappen-Dienst und ohne echte Geheimnisse (Prinzip V).
- **FR-035**: Instanzspezifisches (Geheimnisse, Namen, Ziele, Freigaben) DARF nicht ins Repo.
- **FR-036**: Neue Abhängigkeiten nur: OpenBao (Binärpaket, MPL-2.0) und `webauthn` (py_webauthn) mit seinen Abhängigkeiten. Alles andere aus dem vorhandenen Stack (FastAPI, `httpx`, Pillow) und der Standardbibliothek; eigene Verschlüsselung entfällt.

### Key Entities

- **Geheimnis**: Name, Typ (im MVP „HTTP-Zugang“), Wert (nur in OpenBao), Ziel, Methoden, Pfadmuster, Einsetzweise, Attribute, letzte vier Zeichen, Zeitpunkte. Verlässt den Broker nie (außer „übergeben“).
- **Identität**: Rolle (`rolle:<name>`) oder Dienst des Servers (`dienst:<unit>`), erkannt an der Verbindung.
- **Anfrage**: Identität, Geheimnis oder gewünschter Dienst, Nutzungsart, gewünschte Dauer, Zweck, Zustand (offen, freigegeben, abgelehnt, verfallen).
- **Freigabe**: Identität × Geheimnis × Nutzungsart mit Beginn, Ende, Zustand (aktiv, entzogen, abgelaufen), Bezug zur Anfrage.
- **Protokolleintrag**: Zeit, Identität, Ereignis, Geheimnis, Ziel, Ergebnis, Größe, Prüfsumme des Vorgängers.
- **Sperre**: globaler Zustand „Alles sperren“.
- **Tresor-Zustand**: OpenBao erreichbar, versiegelt (seit wann), Broker angemeldet; Episode für Hinweise.
- **Step-up**: Zeitpunkt des letzten Passkey-Step-up je Frontdoor-Sitzung.
- **Passkey**: öffentlicher Schlüssel, Zähler, Name.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Nach dem MVP findet eine Suche nach dem Test-Token in allem, was eine Rolle erreicht (Arbeitsverzeichnis, Umgebung, Verlauf, Inboxen, Journal, Prozessliste), 0 Treffer, auch nach einem erfolgreichen Upload.
- **SC-002**: 100 % der Ereignisse stehen im Protokoll; 0 Einträge enthalten einen Geheimniswert; die Prüfung der Verkettung erkennt jede nachträgliche Änderung im Test.
- **SC-003**: Der Nutzer legt ein Geheimnis an und gibt eine Anfrage frei in unter 3 Minuten, ohne eine Datei auf dem Server zu bearbeiten.
- **SC-004**: Entziehen und „Alles sperren“ wirken ab dem nächsten Aufruf, spätestens nach 5 Sekunden.
- **SC-005**: 0 Requests gehen an ein anderes Ziel als das freigegebene; im Test für fremden Host, fremden Pfad, Weiterleitung und gesetzte `Authorization` nachgewiesen.
- **SC-006**: Eine Kopie von Platte oder Snapshot ohne Unseal-Schlüssel enthält keinen lesbaren Geheimniswert; nach dem Entsperren über die Seite finden sich 0 Vorkommen des Test-Schlüssels in Protokoll, Journal, Datenbanken und Temp-Ordnern.
- **SC-007**: Fällt der Broker aus, laufen alle Rollen weiter; nur die Nutzung scheitert mit einer verständlichen Meldung.

## Assumptions

- Erster Anwendungsfall ist ein externer Bilderrahmen-Dienst mit Push-Endpunkt `PUT /api/push/v1/frames/{id}/image` und einem Bearer-Token je Rahmen. Basis-URL und Rahmen-ID sind nicht geheim, liegen aber als Attribute im Broker, damit sie nicht in Rollen-Dateien stehen. Je Rahmen ein Geheimnis.
- Es gelten die Entscheidungen vom 2026-11-30: Option 2, OpenBao, Frontdoor-Login über GitHub (Spec 015), Passkey-Step-up im Broker, nur „benutzen“ im MVP.
- Die Härtung H1 (Rollen ohne allgemeines sudo, privilegierte Aktionen über den Broker) ist nicht Teil dieser Spec, sondern folgt direkt danach ([Spec 016](../016-haertung-h1/spec.md)); bis dahin schützt der Broker nicht gegen eine kompromittierte Rolle (Bedrohungsmodell).
- Ein Nutzer, eine Instanz. Mehrere menschliche Nutzer mit eigenen Rechten sind nicht vorgesehen.
- Den ersten Passkey registriert der Nutzer im Einrichtungsmodus (Vorgabe des Nutzers, siehe „Henne-Ei“).
- Der Nutzer startet den Server selten neu (Wartung nur bei Bedarf, ADR 24); ein Entsperren nach jedem Neustart ist zumutbar. Auto-Unseal bleibt offener Punkt.
- Ein externer Secret Manager wird nicht genutzt: Ohne KMS beim Anbieter läge sein Zugangsschlüssel wieder auf dem Server (research.md, Abschnitt 6). OpenBao läuft lokal.
- Bildvorbereitung (Größe, Format) für den Bilderrahmen geschieht außerhalb des Brokers, z. B. mit Pillow; der Broker transportiert nur Bytes.
- Die Eingabe auf der Webseite läuft über HTTPS bis Tailscale; der Weg von Tailscale über die Frontdoor zum Broker bleibt auf dem Host.
- Die Bestätigung einzelner Aufrufe über Geräte (User Story 8) und der MCP-Endpunkt für Rollen kommen in späteren Ausbaustufen; die Fassung vom 2026-11-28 bleibt dafür die Vorlage (Git-Historie).
- „Selbst bauen oder bestehendes MCP-Gateway“ entscheidet der Plan der MCP-Ausbaustufe.

## Henne-Ei: der erste Passkey

Der Passkey schützt alles, was Rechte erweitert. Für den ersten Passkey gibt es aber noch keinen Passkey, der ihn bestätigen könnte. Gelöst wird das mit einem **Einrichtungsmodus**:

- Er gilt nur, solange **kein** Passkey existiert, nur über die Tailnet-Zone der Frontdoor (Tailscale-Login aus der Allowlist plus Frontdoor-Sitzung) und nur, wenn `PKB_SETUP_MODE=1` (Standard).
- Mit dem ersten Passkey schließt er sich; der Broker hält Host und Origin dieses Passkeys fest (Relying Party). Jeder weitere Passkey braucht Step-up durch einen vorhandenen.
- Die Einrichtung von OpenBao geht ohne Passkey nur, solange keiner existiert; die Seite schlägt die Reihenfolge Passkey → Initialisieren vor. Entsperren und Eintragen gehen nie ohne Passkey.
- Sicherheitsnetz: Der erste Passkey erzeugt einen Hinweis an den Concierge und einen Protokolleintrag. Steht dort ein Passkey, den der Nutzer nicht angelegt hat: `sudo pocket-broker passkey-reset`, dann neu anlegen.

**Restrisiko (ehrlich):** In der Zeit zwischen `pocket-update` und dem ersten Passkey kann jeder, der die Tailnet-Zone erreicht, den ersten Passkey anlegen. Das sind der Nutzer und, bis Härtung H1, auch ein lokaler Prozess unter der Kennung der Rollen, der die Kopfzeilen der Frontdoor fälschen kann. Deshalb: den ersten Passkey direkt nach dem Update anlegen und die Passkey-Liste prüfen; wer das Fenster ganz schließen will, setzt `POCKET_CONCIERGE_BROKER_SETUP_MODE=0` und öffnet es nur kurz.

## Grenze bis Härtung H1

Bis Spec 016 umgesetzt ist, hat die Kennung der Rollen **sudo ohne Passwort**. Damit kann eine kompromittierte Rolle den Speicher des Brokers (`/var/lib/pocket-broker`), das AppRole-Credential, ausgelieferte Credential-Dateien und den Speicher des laufenden, entsperrten OpenBao lesen. Der Broker schützt bis dahin vor Versehen, Prompt-Injection ohne Shell, Funnel und dem Abzug einer ruhenden Platte, **nicht** vor einer Rolle mit Shell und sudo. Dasselbe steht in arc42 Kapitel 8 und 11.

## Betroffene arc42-Kapitel

| Kapitel | Änderung (bei Umsetzung) |
| --- | --- |
| 03 Kontextabgrenzung | Externe Dienste mit Geheimnis nur über den Broker; erster Dienst Bilderrahmen |
| 05 Bausteinsicht | Broker als eigener Baustein: Webseite, Rollen-Schnittstelle, Ablage, Protokoll; `pocket-secret` |
| 06 Laufzeitsicht | Szenarien „Geheimnis anlegen“, „Anfrage und Freigabe“, „stellvertretender Request“, „Neustart“ |
| 07 Verteilungssicht | Dienste `pocket-broker` und `openbao` mit eigenen Kennungen, Sockets, `/broker/` in der Frontdoor, AppRole-Credential per systemd-creds |
| 08 Querschnittliche Konzepte | Sicherheit: Bedrohungsmodell, Härtungsstufen H0 bis H2, Nutzungsarten, Passkey-Step-up, Siegel und Entsperren |
| 09 Architekturentscheidungen | ADR 37 (Broker vor OpenBao), ADR 38 (Siegel und Entsperren); ADR 9 präzisiert; ADR 22 bleibt bis zur GitHub-Ausbaustufe |
| 10 Qualitätsszenarien | Token nie sichtbar, Entzug wirkt sofort, Broker-Ausfall |
| 11 Risiken | Rollen mit sudo ohne Passwort; Rolle-gegen-Rolle; Verlust des Schlüssels; Broker als Single Point of Failure |
| 12 Meilensteine | Ausbaustufe 6 in MVP, GitHub, MCP und Bestätigung je Aufruf teilen |
| 13 Offene Fragen | E4, Auto-Unseal, Shamir-Bestätigung, Weg des Hinweises an den Concierge |

Außerhalb von arc42 betroffen: `docs/rollen.md` (Zugänge der Rollen), `docs/bootstrap.md` (OpenBao-Einrichtung, Unseal-Schlüssel, Passkey-Einrichtung, Broker), die Vorlagen unter `host/templates/` (Hinweis auf `pocket-secret`, keine Tokens im Chat).
